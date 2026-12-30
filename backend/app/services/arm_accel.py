"""Vorübergehend erhöhte Beschleunigung des OTTOeject (schnellere Armfahrten).

Das Script setzt den alten Wert selbst zurück. Bricht Klipper es aber ab (Fehler,
Notaus), läuft die Zeile nicht mehr. Darum steht der alte Wert VOR dem Senden in einer
Datei: Sie übersteht auch einen Neustart der App, und vor der nächsten Fahrt wird zuerst
zurückgesetzt. SET_VELOCITY_LIMIT bewegt nichts.
"""
import logging
import os
import re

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


def _clear() -> None:
    try:
        os.remove(PATH)
    except FileNotFoundError:
        return
    except OSError as e:
        logger.warning(f"Acceleration note not removed, restoring again next move: {e}")


def prepare(script: str) -> str:
    """Vor dem Senden. Erhöht das Script die Beschleunigung, den alten Wert merken. Lässt
    er sich nicht speichern, fährt das Script ohne die Erhöhung."""
    m = _RAISE_RE.search(script)
    if not m:
        return script
    try:
        storage.write_json(PATH, {"old": float(m.group(1))})
    except (OSError, ValueError) as e:
        logger.warning(f"Old acceleration not saved, moving without the increase: {e}")
        return "\n".join(line for line in script.split("\n") if TAG not in line)
    return script


def done(script: str) -> None:
    """Das Script ist ganz durchgelaufen, seine Rücksetz-Zeile also auch."""
    if _RAISE_RE.search(script):
        _clear()


async def restore(url: str) -> None:
    """Liegt ein Merker vor, den alten Wert setzen. Gelingt das nicht: NotRestored.
    `url` ist /printer/gcode/script des OTTOeject."""
    if not pending():
        return
    try:
        old = float(storage.read_json_checked(PATH, {}, expect=dict)["old"])
        if not old > 0:
            raise ValueError(f"old={old}")
        async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
            r = await client.post(url, json={"script": f"SET_VELOCITY_LIMIT ACCEL={old:g}"})
        if r.status_code != 200:
            raise ValueError(f"HTTP {r.status_code}")
    except (storage.BrokenFile, httpx.HTTPError, KeyError, TypeError, ValueError, OSError) as e:
        logger.warning(f"OTTOeject acceleration not restored: {e}")
        raise NotRestored() from e
    _clear()


async def restore_quietly(url: str) -> None:
    """Nach einer gescheiterten Fahrt gleich versuchen; der Merker bleibt sonst stehen."""
    try:
        await restore(url)
    except NotRestored:
        logger.warning("Acceleration stays noted, restoring before the next move")
