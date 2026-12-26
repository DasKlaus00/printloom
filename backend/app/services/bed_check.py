"""Druckbett-Prüfung für KI-Programme: Fahrt berechnen, Prüfhöhe, Referenzbild, Protokoll.

Hier wird nur gerechnet und gespeichert; Sperren, Fahrt und Freigabe: routers/bed_check.py.

Z ist beim X1 der Abstand zwischen Düse und Bett. „Hoch“ (kleineres Z) ist die gefährliche
Richtung: Dort stößt ein liegengebliebener Druck an Kopf und Führungen.
"""
from __future__ import annotations

import logging
import math
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Optional

from app.paths import DB_DIR, UPLOADS_DIR
from app.services import print_file, printer_models, storage
from app.services.timestamps import now_iso

logger = logging.getLogger("printloom.bed_check")

GAP_MM = 20              # so weit bleibt die Düse mindestens über der Höhe des letzten Drucks
BED_DOWN_MM = 250        # „ganz unten“; das Ende der Achse liegt bei 256
MIN_HEIGHT_MM = 30
FEED = 900               # mm/min, also 15 mm/s: Vielleicht greift gerade jemand hinein
STEP_MM = 30             # aufwärts in Etappen, damit ein Notaus dazwischen noch wirkt
SIM_HEIGHT_MM = 200      # Beispielhöhe der Simulation, solange keine Prüfhöhe festgelegt ist
# Ablage hinten, wie im Druckende der X1-Profile von Bambu.
PARK = "G90\nG1 X65 Y245 F12000\nG1 Y265 F3000"
MODELS = ("x1c", "x1", "x1e")
STATES = ("IDLE", "FINISH")
START_WINDOW_S = 120     # so nah liegen Senden und gemeldete Startzeit desselben Drucks beieinander
LOG_MAX = 50
KEEP_UNUSED_S = 24 * 3600
IMAGE_NAME = re.compile(r"bed_\d+_[0-9a-f]{16}\.jpg")


def store_file() -> str:
    return str(DB_DIR / "bed_check.json")


def image_dir() -> Path:
    return UPLOADS_DIR / "bed_check"


# ── Fahrt ────────────────────────────────────────────────────────────────────

def supported(model) -> bool:
    return printer_models.normalize(model) in MODELS


def homed(status: Optional[dict]) -> bool:
    """Alle drei Achsen referenziert? Bit 0 bis 2 von home_flag (Bambu Studio, DevAxis.h).
    0 oder fehlend gilt dort als referenziert, hier als unbekannt: Dann fährt nichts."""
    flag = ((status or {}).get("print") or {}).get("home_flag")
    return isinstance(flag, int) and not isinstance(flag, bool) and flag & 7 == 7


def _seconds(mm: float) -> float:
    return mm / (FEED / 60.0)


def plan(height_mm: int, max_z_mm: Optional[float]) -> tuple:
    """→ (Schritte, None) oder (None, Grund). Schritt = (G-code, Wartezeit in s).

    Erst ganz nach unten, dann den Kopf parken, dann hoch: So streift der Kopf beim Parken
    keinen hohen Druck. Der Drucker meldet kein Ende einer Fahrt, deshalb feste Zeiten."""
    if max_z_mm is None or not max_z_mm >= 0:            # auch NaN
        return None, "Die Höhe des letzten Drucks ist unbekannt — das Bett bleibt stehen"
    if not MIN_HEIGHT_MM <= height_mm <= BED_DOWN_MM:
        return None, f"Prüfhöhe nur von {MIN_HEIGHT_MM} bis {BED_DOWN_MM} mm"
    if height_mm < max_z_mm + GAP_MM:
        return None, (f"Der letzte Druck war {max_z_mm:g} mm hoch — für die Prüfhöhe {height_mm} mm "
                      f"zu hoch (Abstand {GAP_MM} mm)")
    steps = [(f"G90\nG1 Z{BED_DOWN_MM} F{FEED}", _seconds(BED_DOWN_MM) + 3), (PARK, 6.0)]
    z = BED_DOWN_MM
    while z > height_mm:
        to = max(height_mm, z - STEP_MM)
        steps.append((f"G90\nG1 Z{to} F{FEED}", _seconds(z - to) + 0.5))
        z = to
    return steps, None


def file_height(path: str, file_type: str, plate=None) -> Optional[float]:
    """Höhe des gesendeten Drucks ohne Zuschlag, None = nicht sicher ermittelbar. Synchron."""
    try:
        return print_file.slicer_height(path, file_type, plate)
    except Exception as e:
        logger.warning(f"Print height not readable: {type(e).__name__}")
        return None


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 1e12      # NaN: nein


def valid_booking(b) -> Optional[dict]:
    """Gespeicherte Buchung, None wenn ein Feld nicht stimmt: Dann ist die Höhe unbekannt."""
    ok = (isinstance(b, dict) and isinstance(b.get("name"), str) and _number(b.get("device_id"))
          and _number(b.get("sent_at")) and isinstance(b.get("clean"), bool)
          and (b.get("height_mm") is None or _number(b["height_mm"])))
    return b if ok else None


def run_id(device_id, status: Optional[dict]) -> Optional[list]:
    """Kennung des letzten gemeldeten Drucks, None = unbekannt (auch Startzeit 0)."""
    p = (status or {}).get("print") or {}
    try:
        start = float(p["gcode_start_time"])
    except (KeyError, TypeError, ValueError):
        return None
    name = p.get("subtask_name")
    return [device_id, name, start] if isinstance(name, str) and math.isfinite(start) and start > 0 else None


def is_our_run(booked: Optional[dict], device_id: int, status: Optional[dict]) -> bool:
    """Ist der letzte Druck des Druckers der, den Printloom gebucht hat? Der Name allein
    beweist nichts: Dieselbe Datei kann, inzwischen höher, aus dem Slicer oder vom Display
    gedruckt worden sein. Darum muss auch die Startzeit zum Senden passen."""
    p = (status or {}).get("print") or {}
    if not isinstance(booked, dict) or booked.get("device_id") != device_id \
            or not booked.get("name") or p.get("subtask_name") != booked["name"]:
        return False
    try:
        off = float(p["gcode_start_time"]) - float(booked["sent_at"])
    except (KeyError, TypeError, ValueError):
        return False
    if not abs(off) <= START_WINDOW_S:                   # so herum fällt auch NaN heraus
        logger.info(f"Bed check: same file name, but started {off:.0f} s away from Printloom's start")
        return False
    return True


def last_height(booked: Optional[dict], device_id: int, status: Optional[dict]) -> Optional[float]:
    """Höhe dessen, was höchstens auf dem Bett liegt, None = unbekannt.

    War das Bett vor dem Druck nicht nachweislich frei („clean“), gilt sie nur nach FINISH:
    Ein abgebrochener Start sagt nichts über den Druck, der vielleicht noch darunter liegt."""
    if not is_our_run(booked, device_id, status):
        return None
    if booked.get("clean") is not True and status["print"].get("gcode_state") != "FINISH":
        return None
    h = booked.get("height_mm")
    return float(h) if _number(h) and h > 0 else None


# ── Ablage ───────────────────────────────────────────────────────────────────

_write_lock = threading.Lock()      # Referenz (Threadpool) und Protokoll (Ereignisschleife)


def load() -> dict:
    return storage.read_json_checked(store_file(), {}, expect=dict) or {}


def reference() -> Optional[dict]:
    ref = load().get("reference")
    if not isinstance(ref, dict) or not IMAGE_NAME.fullmatch(str(ref.get("image"))) \
            or not isinstance(ref.get("height_mm"), int):
        return None
    return ref if (image_dir() / ref["image"]).is_file() else None


def set_reference(image: str, height_mm: int, device_id: int) -> None:
    with _write_lock:
        storage.write_json(store_file(), {**load(), "reference": {
            "image": image, "height_mm": height_mm, "device_id": device_id, "at": now_iso()}})


def log_entries() -> list:
    items = load().get("log")
    return [e for e in items if isinstance(e, dict) and isinstance(e.get("image"), str)] \
        if isinstance(items, list) else []


def add_log(entry: dict) -> None:
    """Neueste zuerst. Wirft, wenn nicht gespeichert: Ohne Protokoll keine Bestätigung."""
    with _write_lock:
        storage.write_json(store_file(), {**load(), "log": [{"at": now_iso(), **entry}, *log_entries()][:LOG_MAX]})


def drop_log(image: str) -> None:
    with _write_lock:
        storage.write_json(store_file(), {**load(), "log": [e for e in log_entries() if e["image"] != image]})


def save_image(device_id: int, data: bytes) -> str:
    folder = image_dir()
    folder.mkdir(parents=True, exist_ok=True)
    _tidy(folder)
    name = f"bed_{device_id}_{secrets.token_hex(8)}.jpg"
    (folder / name).write_bytes(data)
    return name


def _tidy(folder: Path) -> None:
    """Eigene Bilder löschen, die weder Referenz noch Protokoll braucht und die alt sind."""
    used = {(reference() or {}).get("image")} | {e.get("image") for e in log_entries()}
    for f in folder.iterdir():
        try:
            if IMAGE_NAME.fullmatch(f.name) and f.name not in used \
                    and time.time() - f.stat().st_mtime > KEEP_UNUSED_S:
                os.remove(f)
        except OSError as e:
            logger.info(f"Old bed picture not deleted: {type(e).__name__}")
