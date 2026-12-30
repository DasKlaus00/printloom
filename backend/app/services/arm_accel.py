"""Vorübergehend erhöhte Beschleunigung des OTTOeject (schnellere Armfahrten).

Das Script setzt den alten Wert selbst zurück. Bricht Klipper es aber ab (Fehler,
Notaus), läuft die Zeile nicht mehr. Darum steht der alte Wert VOR dem Senden in einer
Datei: Sie übersteht auch einen Neustart der App, und vor der nächsten Fahrt wird zuerst
zurückgesetzt. SET_VELOCITY_LIMIT bewegt nichts.
"""
import logging
import os
import re
import uuid

import httpx

from app.paths import db_path
from app.services import storage

logger = logging.getLogger(__name__)

PATH = db_path("ottoeject_accel.json")
TAG = "; printloom-accel"
_RAISE_RE = re.compile(r"(?m)^SET_VELOCITY_LIMIT ACCEL=[\d.]+ ; printloom-accel old=([\d.]+)\s*$")
NOT_RESTORED = "Die Beschleunigung des OTTOeject ist noch erhöht und ließ sich nicht zurücksetzen. Keine Fahrt, bis das gelingt: OTTOeject prüfen"
TIMEOUT_S = 5.0


class NotRestored(RuntimeError):
    def __init__(self):
        super().__init__(NOT_RESTORED)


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
        storage.write_json(PATH, {"old": float(m.group(1)), "nr": nr})
    except (OSError, ValueError) as e:
        logger.warning(f"Old acceleration not saved, moving without the increase: {e}")
        return _without_boost(script), None
    return script, nr


def done(nr: str | None) -> None:
    """Das Script ist ganz durchgelaufen, seine Rücksetz-Zeile also auch."""
    if nr:
        _clear(nr)


async def restore(url: str) -> None:
    """Liegt ein Merker vor, den alten Wert setzen. Gelingt das nicht: NotRestored.
    `url` ist /printer/gcode/script des OTTOeject."""
    if not pending():
        return
    try:
        note = storage.read_json_checked(PATH, {}, expect=dict)
        old = float(note["old"])
        if not old > 0:
            raise ValueError(f"old={old}")
        async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
            r = await client.post(url, json={"script": f"SET_VELOCITY_LIMIT ACCEL={old:g}"})
        if r.status_code != 200:
            raise ValueError(f"HTTP {r.status_code}")
    except (storage.BrokenFile, httpx.HTTPError, KeyError, TypeError, ValueError, OSError) as e:
        logger.warning(f"OTTOeject acceleration not restored: {e}")
        raise NotRestored() from e
    _clear(note.get("nr"))


async def restore_quietly(url: str) -> None:
    """Nach einer gescheiterten Fahrt gleich versuchen; der Merker bleibt sonst stehen."""
    try:
        await restore(url)
    except NotRestored:
        logger.warning("Acceleration stays noted, restoring before the next move")
