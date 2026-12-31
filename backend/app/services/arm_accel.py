"""Vorübergehend erhöhte Beschleunigung des OTTOeject (schnellere Armfahrten).

Das Script setzt den alten Wert selbst zurück. Bricht Klipper es aber ab (Fehler,
Notaus), läuft die Zeile nicht mehr. Darum steht der alte Wert VOR dem Senden in einer
Datei: Sie übersteht auch einen Neustart der App, und vor der nächsten Fahrt wird zuerst
zurückgesetzt. SET_VELOCITY_LIMIT bewegt nichts.
"""
import logging
import math
import os
import re
import uuid

import httpx

from app.paths import db_path
from app.services import arm_owner, storage

logger = logging.getLogger(__name__)

PATH = db_path("ottoeject_accel.json")
TAG = "; printloom-accel"
_RAISE_RE = re.compile(r"(?m)^SET_VELOCITY_LIMIT ACCEL=([\d.]+) ; printloom-accel old=([\d.]+)\s*$")
NOT_RESTORED = "Die Beschleunigung des OTTOeject ist noch erhöht und ließ sich nicht zurücksetzen. Keine Fahrt, bis das gelingt: OTTOeject prüfen"
BROKEN_NOTE = "Der Merker zur erhöhten Beschleunigung des OTTOeject ist unlesbar. Keine Fahrt: Notaus auslösen und dann „Fortsetzen“, Klipper nimmt beim Neustart wieder den Wert aus seiner Konfiguration"
STILL_MOVING = "Der Arm fährt noch — gleich noch einmal. Die neue Fahrt wurde nicht gesendet"
TIMEOUT_S = 5.0


class NotRestored(RuntimeError):
    def __init__(self, message: str = NOT_RESTORED):
        super().__init__(message)


class BrokenNote(NotRestored):
    """Der alte Wert ist verloren: nur ein Neustart von Klipper stellt ihn sicher her."""
    def __init__(self):
        super().__init__(BROKEN_NOTE)


class StillMoving(NotRestored):
    """Klipper antwortet erst nach der laufenden Fahrt: nichts ist kaputt."""
    def __init__(self):
        super().__init__(STILL_MOVING)


def pending() -> bool:
    return os.path.exists(PATH)


def _clear(nr: str) -> None:
    """Nur den Merker entfernen, den `nr` bezeichnet: Zwischen Senden und Antwort kann eine
    andere Fahrt einen neuen geschrieben haben."""
    try:
        if storage.read_json(PATH, {}).get("nr") != nr:
            return
        os.remove(PATH)
    except FileNotFoundError:
        return
    except OSError as e:
        logger.warning(f"Acceleration note not removed, restoring again next move: {e}")


def _without_boost(script: str) -> str:
    return "\n".join(line for line in script.split("\n") if TAG not in line)


def prepare(script: str) -> tuple[str, str | None]:
    """Unmittelbar vor dem Senden → (Script, Merker-Nummer für done). Erhöht das Script die
    Beschleunigung, den alten Wert merken. Ein offener Merker wird nie überschrieben (sein
    Wert ist der echte, der neue womöglich schon der erhöhte): dann und wenn er sich nicht
    speichern lässt, fährt das Script ohne die Erhöhung."""
    m = _RAISE_RE.search(script)
    if not m:
        return script, None
    if pending():
        logger.warning("Acceleration note still open, moving without the increase")
        return _without_boost(script), None
    nr = uuid.uuid4().hex
    try:
        storage.write_json(PATH, {"old": float(m.group(2)), "new": float(m.group(1)), "nr": nr})
    except (OSError, ValueError) as e:
        logger.warning(f"Old acceleration not saved, moving without the increase: {e}")
        return _without_boost(script), None
    return script, nr


def done(nr: str | None) -> None:
    """Das Script ist ganz durchgelaufen, seine Rücksetz-Zeile also auch."""
    if nr:
        _clear(nr)


async def _current_accel(client, url: str) -> float | None:
    """max_accel, wie Klipper ihn gerade meldet. None = nicht lesbar."""
    try:
        r = await client.get(url.replace("/printer/gcode/script", "/printer/objects/query?toolhead"))
        v = r.json()["result"]["status"]["toolhead"]["max_accel"]
        return float(v) if r.status_code == 200 and math.isfinite(v) else None
    except (httpx.HTTPError, AttributeError, KeyError, TypeError, ValueError):
        return None


async def _script(client, url: str, script: str) -> None:
    r = await client.post(url, json={"script": script})
    if r.status_code != 200:
        raise ValueError(f"HTTP {r.status_code}")


async def restore(url: str) -> None:
    """Liegt ein Merker vor, den alten Wert setzen. Gelingt das nicht: NotRestored.
    Hat inzwischen jemand einen anderen Wert eingestellt, bleibt er; höher als der alte
    wird nie gesetzt. `url` ist /printer/gcode/script des OTTOeject."""
    if not pending():
        return
    try:
        note = storage.read_json_checked(PATH, {}, expect=dict)
        old = float(note["old"])
        if not (math.isfinite(old) and old > 0):
            raise ValueError(f"old={old}")
    except (storage.BrokenFile, KeyError, TypeError, ValueError, OverflowError) as e:
        logger.warning(f"OTTOeject acceleration note unreadable: {e}")
        raise BrokenNote() from e
    new = note.get("new")               # Merker ohne das Feld: unbekannt
    new = new if isinstance(new, (int, float)) else None
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
            current = await _current_accel(client, url)
            if current is not None and current != new:
                # Eine noch laufende Fahrt kann die Erhöhung erst vor sich haben:
                # M400 geht erst durch, wenn alles davor abgearbeitet ist.
                await _script(client, url, "M400")
                current = await _current_accel(client, url)
            keep = current is not None and (current <= old or (new is not None and current != new))
            if not keep:
                await _script(client, url, f"SET_VELOCITY_LIMIT ACCEL={old:g}")
    except httpx.ReadTimeout as e:
        raise StillMoving() from e
    except (httpx.HTTPError, ValueError, OSError) as e:
        logger.warning(f"OTTOeject acceleration not restored: {e}")
        raise NotRestored() from e
    _clear(note.get("nr"))


def note_snapshot() -> bytes | None:
    """Der Merker, wie er jetzt auf der Platte steht (auch ein unlesbarer)."""
    try:
        with open(PATH, "rb") as f:
            return f.read()
    except OSError:
        return None


def drop_after_restart(snapshot: bytes) -> None:
    """Nur nach einem BESTÄTIGTEN Neustart von Klipper: Der Wert aus der Konfiguration gilt
    wieder. Entfernt genau den Stand von vor dem Neustart, nie einen neueren Merker."""
    if note_snapshot() != snapshot:
        return
    try:
        os.remove(PATH)
    except OSError as e:
        logger.warning(f"Acceleration note not removed after restart: {e}")


async def restore_quietly(url: str) -> None:
    """Nach einer gescheiterten Fahrt gleich versuchen; der Merker bleibt sonst stehen. Einem
    fremden Arm oder bei unbekanntem Besitz wird nichts geschickt."""
    if not pending():
        return
    try:
        await arm_owner.require(url.rsplit("/printer/gcode/script", 1)[0])
        await restore(url)
    except (NotRestored, arm_owner.ArmRefused):
        logger.warning("Acceleration stays noted, restoring before the next move")
