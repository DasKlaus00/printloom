"""
AutoFarm backend executor
=========================
Continuous-mode farm: runs as a persistent background loop.
New jobs can be enqueued at any time via POST /enqueue.
The loop idles when the queue is empty and picks up new jobs automatically.
"""
import asyncio
import contextvars
import json
import logging
import math
import os
import re
import threading
import time as _time
from contextlib import contextmanager
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Annotated, List, Literal, Optional

import httpx
from fastapi import APIRouter, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict, StrictBool, field_validator
from sqlalchemy.exc import SQLAlchemyError

from app.db.database import SessionLocal
from app.models.models import Device, PrinterType, UploadedFile
from app.paths import db_path
from app.routers.printer import capture_snapshot, publish_live_status
from app.services import ams_match, arm_owner, bambu_manager, device_settings, farm_queue, farm_settings, hms
from app.services import mcp_access, moonraker_printer, printer_link, printer_models
from app.services.timestamps import aware_iso, as_aware, as_aware_iso, now_iso
from app.services.farm_history import read as _read_history, record as _record_duration
from app.services.homing_3mf import build_homing_3mf as _build_homing_3mf
from app.services.homing_3mf import homing_gcode_klipper as _homing_gcode_klipper
from app.services import (bed_check, crash_check, end_height, farm_help, forecast, maintenance, print_file,
                          printer_guard, rack_store, spool_check, storage)
from app.services import geometry_check as _geometry_check
from app.services import ottoeject_motion as _motion
from app.services import rack_logic as _rack_logic
from app.services import arm_accel, sequence_steps, start_checks, step_times, store_room
from app.services import stress_test as _stress_service
from app.services.bambu_ftp import BambuFTP
from app.services.rack_logic import (
    slots_needed as _slots_needed_base,
    is_blocked_from_below as _is_blocked_base,
    DEFAULT_SLOT_TOLERANCE_MM,
)

logger = logging.getLogger(__name__)
router = APIRouter()

# Regal-Zustand: app/services/rack_store.py (gemeinsam mit der Regalverwaltung).
SEQ_PATH      = db_path("farm_sequences.json")
SETTINGS_PATH = farm_settings.PATH
QUEUE_PATH    = farm_queue.PATH      # eine Quelle (services/farm_queue.py)
LOG_PATH      = db_path("farm_log.txt")
STATS_PATH    = db_path("farm_stats.json")
TIMELINE_PATH = db_path("farm_timeline.json")
COMPLETED_PATH = db_path("farm_completed.json")   # Historie: abgeschlossene Druck-Jobs
STATE_PATH    = db_path("farm_state.json")        # Laufzustand — überlebt den Neustart
HMS_PATH      = db_path("farm_hms.json")          # Drucker-Fehler mit Zeitstempel
TIMELINE_MAX  = 1000  # keep the most recent N events
COMPLETED_MAX = 2000  # keep the most recent N completed jobs (Historie)
HMS_MAX       = 300   # keep the most recent N printer errors (HMS-Historie)

SEQ_SCHEMA_VERSION = "5.0.0"  # bump when default sequences change structurally

HOMING_3MF_PATH = db_path("printloom_homing.3mf")
from app.services import geometry_store as _geometry_store  # noqa: E402
GEOMETRY_PATH = _geometry_store.PATH  # Drucker-Geometrie (Drucker-Tab), eine Quelle

_DEFAULT_SETTINGS = farm_settings.DEFAULTS

def _read_config(path: str, default):
    """Tolerant: für den laufenden Zyklus (Einstellungen je Schritt). Eine kaputte
    Datei darf eine laufende Farm nicht mitten in einer Bewegung anhalten."""
    return storage.read_json(path, default)


def _read_checked(path: str, default, expect=dict):
    """Streng: für Endpunkte und den Start. Kaputt → storage.BrokenFile (main.py
    antwortet 503 DATEI_UNLESBAR), nie still die Vorgabe."""
    return storage.read_json_checked(path, default, expect=expect)

def _write_config(path: str, data):
    storage.write_json(path, data)

# ── Module-level state ───────────────────────────────────────
_farm: dict = {
    "running":          False,
    "stopping":         False,
    "paused":           False,
    "paused_by":        None,   # "user" | "ai": wer pausiert hat (die Farm selbst: None)
    "idle":             False,  # Warteschlange leer → wartet auf neue Jobs (kein Auto-Stop)
    "start_countdown":  0,      # Sekunden bis zum Start des nächsten Jobs (Header-Anzeige)
    "current_job_id":   None,
    "current_job_idx":  -1,
    "seq_step_idx":     0,
    "seq_step_total":   0,
    "seq_step_label":   "",
    "log":              [],
    "log_en":           [],     # dieselben Zeilen englisch (Oberfläche in anderen Sprachen)
    "jobs":             [],
    "error":            None,
    "error_class":      None,  # Fehlerklasse zum Anhalten (services/farm_help.py)
    "error_photo":      None,  # Druckraum-Foto dazu (Dateiname unter /printer/snapshots/)
    "started_at":       None,
    "stop_reason":      None,  # "completed" | "manual" | None
    "_last_gcode_time": None,  # loop.time() when last Bambu gcode step was sent
    # Was hält der Greifer? (Phase 3.2) — nach einem Abbruch die einzige Info darüber,
    # ob noch eine Platte am Arm hängt. Wird mitgesichert (farm_state.json).
    "arm":              {"holding": "none", "from": "", "job_id": None},
    # Was liegt auf dem Druckbett? (BED_STATES) Bis v1.1.44 wusste die Farm das nicht
    # und legte nach einem übersprungenen oder fehlgeschlagenen Job eine Platte auf
    # die alte. Gebucht von _book_op, _do_send_file und _wait_print.
    "bed":              "empty",
    # Zuletzt von Printloom gestarteter Druck: {"name", "height_mm", "device_id", "sent_at",
    # "clean"} (note_bed_print). Höhe None = unbekannt. Danach richtet sich, wie hoch die
    # Druckbett-Prüfung das Bett fahren darf.
    "bed_print":        None,
    # Der letzte Druck, bevor zuletzt eine leere Platte in den Drucker kam (bed_check.run_id).
    # Keine Uhrzeit: Die Uhren von Server und Drucker können auseinandergehen oder springen.
    "plate_after":      None,
    # Nach Notaus/Abbruch ist die Position unbekannt → vor der nächsten Bewegung homen.
    "needs_home":       False,
    # Von Hand gefahren: Klipper kennt die Position, Printloom nicht, ob der Arm im Drucker
    # steht. Zählt nur für den Direktdruck durch eine KI; die Farm referenziert deshalb nicht.
    "hand_moved":       False,
    # Unterbrochener Lauf aus einer früheren Sitzung (wird beim Import gefüllt).
    "recovery":         None,
    "_current_job_name": "",
    "_current_job_slot": "",
}
_task: Optional[asyncio.Task] = None


# ── Utilities ────────────────────────────────────────────────
def _read_stats() -> dict:
    return storage.read_json(STATS_PATH, {
        "total_jobs": 0, "successful_jobs": 0, "failed_jobs": 0,
        "total_print_min": 0, "total_kwh": 0.0, "total_filament_g": 0.0,
        "errors": {}, "since": None})


def _write_stats(data: dict):
    try:
        storage.write_json(STATS_PATH, data)
    except Exception as e:
        logger.warning(f"stats write failed: {e}")


def _record_success(print_min: int = 0, kwh: float = 0.0, filament_g=None):
    s = _read_stats()
    s["total_jobs"]      = s.get("total_jobs", 0) + 1
    s["successful_jobs"] = s.get("successful_jobs", 0) + 1
    s["total_print_min"] = s.get("total_print_min", 0) + max(0, print_min)
    s["total_kwh"]       = round(s.get("total_kwh", 0.0) + max(0.0, kwh), 4)
    # Filament nur addieren, wenn die Datei es hergibt. None (Fremdformat/alter
    # Slicer) NICHT als 0 verbuchen — sonst sähe die Materialkostenzeile wie eine
    # vollständige Rechnung aus, obwohl Jobs darin fehlen. Deshalb zählt
    # `filament_jobs` mit, wie viele Jobs überhaupt beitragen konnten.
    if filament_g:
        s["total_filament_g"] = round(s.get("total_filament_g", 0.0) + max(0.0, float(filament_g)), 2)
        s["filament_jobs"]    = s.get("filament_jobs", 0) + 1
    if not s.get("since"):
        s["since"] = now_iso()
    _write_stats(s)


# Einstellungen, die eine LAUFENDE Farm nachzieht. Bewusst nur
# ENTSCHEIDUNGSGRUNDLAGEN (was tun wir bei Fehler X, wann darf gedruckt werden) —
# Laufzeit-Zustand wie Jobs, Greifer-Inhalt oder Fach-Belegung bleibt unberührt.
# Den mitten im Lauf zu ersetzen wäre kein Nachziehen, sondern ein Neustart.
def _int_setting(s: dict, key: str) -> int:
    """Gespeicherter Zeitwert; Unsinn aus älteren Ständen → Vorgabe statt Absturz."""
    default = farm_settings.DEFAULTS[key]
    value = s.get(key, default)
    try:
        return int(value or 0)
    except (TypeError, ValueError, OverflowError):
        logger.warning(f"farm_settings.json: invalid {key} {value!r} — using {default}")
        return int(default)


def _dict_setting(s: dict, key: str) -> dict:
    return dict(s[key]) if isinstance(s.get(key), dict) else {}


def _live_settings(s: dict) -> dict:
    return {
        "hms_ignore":              {hms.normalize_code(c) for c in (s.get("hms_ignore") or [])},
        "conn_alarm":              bool(s.get("conn_alarm", True)),
        "progress_stall_min":      _int_setting(s, "progress_stall_min"),
        "error_strategy":          _dict_setting(s, "error_strategy"),
        "failed_retries":          max(0, _int_setting(s, "failed_retries")),
        "end_z_mm":                _int_setting(s, "end_z_mm") or int(end_height.DEFAULT_MM),
        "operating_hours_enabled": bool(s.get("operating_hours_enabled", False)),
        "move_timeout_s":          _int_setting(s, "move_timeout_s") or 180,
        "operating_schedule":      _operating_schedule(s),
        "operating_tz":            str(s.get("timezone", "") or ""),
        "exact_color_only":        bool(s.get("exact_color_only", False)),
        # Nur ein ausdrückliches Ja: Stände ohne den Schlüssel fahren wie bisher nacheinander.
        "door_bed_parallel":       s.get("door_bed_parallel") is True,
        # Bis v1.1.33 kamen diese drei nur über den Start-Aufruf herein und blieben
        # für den GANZEN Lauf eingefroren — „AMS verwenden" auszuschalten wirkte erst
        # nach Stopp und Neustart der Farm.
        "use_ams":                 bool(s.get("use_ams", True)),
        "poll_interval":           max(1, _int_setting(s, "poll_interval") or 20),
        "min_print_minutes":       max(0, _int_setting(s, "min_print_minutes")),
    }


def _refresh_live_settings() -> None:
    """Geänderte Einstellungen in den laufenden Lauf übernehmen.

    Bis v1.1.18 war alles davon beim Start eingefroren: wer im Dauerbetrieb die
    Fehlerstrategie, die Betriebszeiten oder die HMS-Liste änderte, bekam
    „Gespeichert." zu sehen — wirksam wurde es erst beim nächsten Start der Farm,
    und das stand nirgends. Genau ein Wert (idle_off_min) wurde live gelesen.

    Neu geparst wird nur, wenn sich die Datei geändert hat — sonst läge hier ein
    JSON-Lesevorgang je Schleifendurchlauf.

    Seit v1.1.34 auch WÄHREND des Drucks: aufgerufen wird in jedem Abfragezyklus
    der Druck-Warteschleife und vor jedem Sequenzschritt. Vorher nur oben in der
    Farm-Schleife — also zwischen zwei Jobs. Wer während eines vierstündigen Drucks
    die Fehlerstrategie umstellte, bekam sie für genau diesen Druck nicht.
    """
    try:
        mtime = os.path.getmtime(SETTINGS_PATH)
    except OSError:
        return
    if _farm.get("_settings_mtime") == mtime:
        return
    _farm["_settings_mtime"] = mtime
    try:
        neu = _live_settings({**_DEFAULT_SETTINGS, **storage.read_json_checked(SETTINGS_PATH, {})})
    except (storage.BrokenFile, TypeError, ValueError, AttributeError) as e:
        # Bis v1.1.97 galten dann still die Vorgaben: keine Betriebszeiten, andere Strategie.
        _log(f"⚠ Einstellungen unlesbar, die bisherigen gelten weiter: {e}",
             en=f'⚠ Settings unreadable, the previous ones stay in effect: "{e}"')
        return
    _farm.update(neu)


def _live(key: str, fallback):
    """Wert aus den nachgezogenen Einstellungen, sonst der Startwert des Laufs.
    Der Rückfall greift nur, wenn die Einstellungsdatei nie gelesen wurde (Tests,
    beschädigte Datei) — dann gilt, was beim Start übergeben wurde."""
    v = _farm.get(key)
    return fallback if v is None else v


async def _job_filament_g(job: dict):
    """Filamentverbrauch (g) des gedruckten Jobs — plattengenau aus der Datei.

    Erst am Druckende gelesen und nicht beim Einreihen: das kostet EINEN Header-Lesevorgang
    nach einem Druck, der Stunden gelaufen ist, und gilt dafür für JEDEN Weg in die
    Warteschlange (Bibliothek, Projekt, Planer) statt nur für einen.
    """
    try:
        db = SessionLocal()
        try:
            f = db.query(UploadedFile).filter(UploadedFile.id == job.get("fileId")).first()
            path, ftype = (f.file_path, f.file_type) if f else (None, None)
        finally:
            db.close()
        if not path or not os.path.exists(path):
            return None
        return await asyncio.get_running_loop().run_in_executor(
            None, print_file.filament_grams, path, ftype, job.get("plate"))
    except Exception as e:
        logger.warning(f"filament grams for job failed: {e}")
        return None


def _record_failure(error_msg: str = ""):
    step_times.abort()               # auch ein Fehler zwischen zwei Schritten bricht den Wechsel ab
    s = _read_stats()
    s["total_jobs"]  = s.get("total_jobs", 0) + 1
    s["failed_jobs"] = s.get("failed_jobs", 0) + 1
    if error_msg:
        errs = s.get("errors", {})
        key  = error_msg[:70]
        errs[key] = errs.get(key, 0) + 1
        s["errors"] = errs
    if not s.get("since"):
        s["since"] = now_iso()
    _write_stats(s)


# ── Smart-Plug-Anbindung (Roadmap 3.1/3.2) ───────────────────────────────────
def _device_settings(device_id: int) -> dict:
    return device_settings.read(device_id)


async def _read_energy_kwh(device_id: int):
    """Kumulierter Energiezähler der Steckdose (kWh) oder None, wenn nicht konfiguriert."""
    from app.services import power
    s = _device_settings(device_id)
    if not power.plug_configured(s):
        return None
    return (await power.read_power(s)).get("energy_kwh")


async def _idle_shutdown_after(device_id: int, minutes: int):
    """Wartet `minutes` und schaltet die Steckdose ab, sofern die Farm bis dahin
    nicht wieder läuft. Abgekoppelte Task am Ende eines Farm-Laufs (3.2)."""
    from app.services import power
    try:
        await asyncio.sleep(max(1, minutes) * 60)
        if _farm["running"]:
            return  # Farm wieder aktiv → nicht abschalten
        s = _device_settings(device_id)
        if not power.plug_configured(s):
            return
        # Die Farm kann aus sein und der Drucker trotzdem drucken (Direktdruck, Druck am
        # Gerät). Nur bei nachweislich freiem Drucker schalten; unbekannt ist nicht frei.
        grund = await _printer_busy_for_shutdown(device_id)
        if grund:
            _log(f"⏻ Auto-Abschaltung ausgelassen: {grund}", en=f'⏻ Auto power-off skipped: printer busy or state unknown ("{grund}")')
            return
        if _farm["running"]:
            return  # während der Abfrage neu gestartet
        if await power.set_plug(s, False):
            _log(f"⏻ Auto-Abschaltung: Steckdose nach {minutes} min Leerlauf ausgeschaltet", en=f"⏻ Auto power-off: smart plug switched off after {minutes} min idle")
    except asyncio.CancelledError:
        pass
    except Exception as e:
        logger.warning(f"idle shutdown failed: {e}")


async def _printer_busy_for_shutdown(device_id: int) -> Optional[str]:
    """None = Drucker frisch gefragt frei, sonst der Grund gegen das Ausschalten."""
    db = SessionLocal()
    try:
        device = db.query(Device).filter(
            Device.id == device_id, Device.device_type.in_(printer_link.FARM_PRINTER_TYPES)).first()
        if device:
            _ = (device.serial_number, device.ip_address, device.access_code, device.id)
            db.expunge(device)
    finally:
        db.close()
    if not device:
        return printer_guard.UNKNOWN
    loop = asyncio.get_running_loop()
    state = await loop.run_in_executor(printer_link.executor, printer_guard.live_state, device)
    return printer_guard.busy_reason(state)


def _record_event(etype: str, job: str = "", detail: str = ""):
    """Append a printer-utilization event ({ts,type,job,detail}) for the timeline.
    Types: farm_start, farm_stop, print_start, print_done, error, eject."""
    if etype == "error":
        _photo_of_error()
    try:
        events = storage.read_json(TIMELINE_PATH, [])
        events.append({
            "ts":     now_iso(),
            "type":   etype,
            "job":    job or "",
            "detail": detail or "",
        })
        if len(events) > TIMELINE_MAX:
            events = events[-TIMELINE_MAX:]
        storage.write_json(TIMELINE_PATH, events)
    except Exception as e:
        logger.warning(f"timeline write failed: {e}")


# ── Laufzustand sichern (Phase 3.1/3.2) ──────────────────────────────────────
# `_farm` lag bisher NUR im Speicher. Ein Neustart — auch der durch das eigene
# In-App-Update! — ließ den Drucker weiterdrucken, während die Farm einfach weg
# war: kein Auswurf, kein Einlagern, und niemand wusste, ob eine Platte im
# Greifer hing. Deshalb wird der Zustand bei jedem Schritt mitgeschrieben.
#
# WICHTIG: Nach einem Neustart wird NICHT automatisch weitergefahren. Der Arm
# steht an unbekannter Stelle, evtl. mit Platte — das muss ein Mensch bestätigen.
# Printloom meldet nur, was unterbrochen wurde (siehe /recovery).

# Was der Greifer hält: "none" | "empty" (leere Platte) | "printed" (fertiger Druck)
_ARM_EMPTY = {"holding": "none", "from": "", "job_id": None}
# Was hält der Greifer? none = nichts · empty = leere Platte · printed = fertiger
# Druck · unknown = niemand weiß es (Handfahrt in der Pause, unbekannter Wert):
# nachsehen. Unbekannt ist nicht leer.
ARM_STATES = ("none", "empty", "printed", "unknown")
# empty = frei · plate = leere Platte eingelegt · printing = Druck gestartet ·
# printed = fertiger Druck liegt noch im Drucker
BED_STATES = ("empty", "plate", "printing", "printed")
_BED_TEXT = {"plate": "eine leere Platte", "printing": "eine Platte mit (laufendem oder "
             "abgebrochenem) Druck", "printed": "eine fertig gedruckte Platte"}


STATE_UNSAVED = "Farm-Zustand konnte nicht gespeichert werden — ist der Datenträger voll?"


def _bed_job():
    """Auftrag, dessen Druck laut Buchung im Drucker liegt; None bei Direktdruck. Nach einem
    Neustart ist nur noch die Nummer bekannt (_bed_job), nicht mehr die Höhe (_bed_load)."""
    return (_farm.get("_bed_load") or {}).get("job") or _farm.get("_bed_job")


def _persist_state() -> bool:
    """Aktuellen Laufzustand wegschreiben (billig: kleine Datei, atomar). False: nicht
    gespeichert; vor der nächsten Fahrt hält _saved_gate die Farm dann an."""
    try:
        storage.write_json(STATE_PATH, {
            "running":        bool(_farm.get("running")),
            "paused":         bool(_farm.get("paused")),
            "current_job_id": _farm.get("current_job_id"),
            "job_name":       _farm.get("_current_job_name") or "",
            "slot":           _farm.get("_current_job_slot") or "",
            "step_idx":       _farm.get("seq_step_idx"),
            "step_total":     _farm.get("seq_step_total"),
            "step_label":     _farm.get("seq_step_label") or "",
            "waits_for_print": bool(_farm.get("_waits_for_print")),
            "bed_job_id":     _bed_job(),
            "arm":            _farm.get("arm") or dict(_ARM_EMPTY),
            "bed":            _farm.get("bed") or "empty",
            "bed_print":      _farm.get("bed_print"),
            "plate_after":    _farm.get("plate_after"),
            "other_beds":     _clean_ids(_farm.get("_other_beds")),
            "needs_home":     bool(_farm.get("needs_home")),
            "hand_moved":     bool(_farm.get("hand_moved")),
            "hand_plate":     bool(_farm.get("_hand_plate")),
            "arm_check":      bool(_farm.get("arm_check")),
            "paused_by":      _farm.get("paused_by"),
            "bambu_id":       _farm.get("bambu_id"),
            "storing":        _farm.get("_storing"),   # Fach, in das gerade eingelagert wird
            "saved_at":       now_iso(),
        })
    except Exception as e:
        logger.warning(f"farm state persist failed: {e}")
        return False
    return True


def _clear_state():
    """Sauberes Ende → nichts mehr zu bergen."""
    try:
        # Das Bett bleibt, wie es ist: Auch nach einem sauberen Ende kann dort die
        # nächste leere Platte liegen.
        storage.write_json(STATE_PATH, {"running": False, "arm": dict(_ARM_EMPTY),
                                        "bed": _farm.get("bed") or "empty",
                                        "bed_print": _farm.get("bed_print"),
                                        "bed_job_id": _bed_job(),
                                        "plate_after": _farm.get("plate_after"),
                                        "other_beds": _clean_ids(_farm.get("_other_beds")),
                                        "paused_by": _farm.get("paused_by"),
                                        "storing": _farm.get("_storing"),
                                        "hand_moved": bool(_farm.get("hand_moved")),
                                        "hand_plate": bool(_farm.get("_hand_plate")),
                                        "needs_home": bool(_farm.get("needs_home")),
                                        "arm_check": bool(_farm.get("arm_check"))})
    except Exception as e:
        logger.warning(f"farm state clear failed: {e}")


def _clean_bed_print(s: dict) -> None:
    """Beschädigte Angaben zum letzten Druck gelten als unbekannt (auch NaN: Damit ließe sich
    der Status nicht mehr als JSON ausgeben)."""
    after = s.get("plate_after")
    s["bed_print"] = bed_check.valid_booking(s.get("bed_print"))
    s["plate_after"] = after if isinstance(after, list) and len(after) == 3 and bed_check.run_id(
        after[0], {"print": {"subtask_name": after[1], "gcode_start_time": after[2]}}) == after else None


def _load_recovery() -> dict | None:
    """Beim Start prüfen, ob ein Lauf unterbrochen wurde. Gibt den Zustand zurück,
    wenn beim letzten Speichern noch etwas lief (oder der Arm etwas hielt)."""
    try:
        s = storage.read_json_checked(STATE_PATH, {})
    except storage.BrokenFile as e:
        # Unbekannt ist nicht leer. Bis v1.1.97 galten Greifer und Bett dann als frei, und
        # die Farm legte nach dem Start eine neue Platte auf einen fertigen Druck.
        logger.error(f"farm state unreadable: {e}")
        return {"running": True, "arm": {**_ARM_EMPTY, "holding": "unknown"}, "bed": "printing",
                "needs_home": True}
    arm = s.get("arm") or dict(_ARM_EMPTY)
    if not isinstance(arm, dict) or arm.get("holding", "none") not in ARM_STATES:
        arm = {**_ARM_EMPTY, "holding": "unknown"}
    s["arm"] = arm
    if (s.get("bed") or "empty") not in BED_STATES:
        s["bed"] = "printing"
    _clean_bed_print(s)
    if (not s.get("running") and arm.get("holding", "none") == "none"
            and (s.get("bed") or "empty") == "empty" and not s.get("storing")):
        return None
    return s


def _set_bed(state: str) -> bool:
    """Druckbett-Merker setzen und mitschreiben. False: nicht gespeichert."""
    if state not in BED_STATES:
        raise ValueError(f"Unbekannter Bett-Zustand {state!r}")
    global _bed_changes
    _bed_changes += 1
    _farm.pop("_bed_release", None)      # eine Freigabe durch die KI gilt nur bis hier
    _farm["bed"] = state
    if state in ("empty", "plate"):
        _farm.pop("_bed_load", None)
    if state != "printed":
        _farm.pop("_bed_job", None)      # leer oder ein neuer Druck: der alte zählt nicht mehr
    if state == "empty":
        _note_run()
    return _persist_state()


_BED_MARKS = ("bed", "bed_print", "plate_after", "_bed_load", "_bed_job")


def bed_marks() -> dict:
    """Alles, was über das Druckbett gebucht ist, für `restore_bed`."""
    return {k: _farm.get(k) for k in _BED_MARKS}


def _clean_ids(v) -> list:
    return [i for i in v if isinstance(i, int) and not isinstance(i, bool)] if isinstance(v, list) else []


def _bed_owner():
    """In welchem Drucker liegt, was gebucht ist? None: nicht bekannt."""
    if _farm.get("bed") == "plate":
        after = _farm.get("plate_after")
        return after[0] if isinstance(after, list) and after else None
    return (_farm.get("bed_print") or {}).get("device_id")


def _unknown_print(device_id) -> Optional[dict]:
    """Buchung für einen Druck, von dem nur der Drucker bekannt ist."""
    return None if device_id is None else {"name": "", "height_mm": None, "device_id": device_id,
                                           "sent_at": _time.time(), "clean": False, "direct": False}


def counts_for_other_printer(device_id: int) -> bool:
    """Gilt die Buchung am Druckbett gerade einem anderen Drucker? Dem der laufenden Farm, oder
    dem eines unterbrochenen Laufs, dessen Druck sich noch übernehmen lässt, oder dem, in dem
    noch etwas liegt. Sonst nähme „Druckbett ist leer“ dort den Druck hier für erledigt."""
    if _farm.get("running"):
        return _farm.get("bambu_id") not in (None, device_id)
    if (_farm.get("bed") or "empty") != "empty" and _bed_owner() not in (None, device_id):
        return True
    rec = _farm.get("recovery")
    return bool(isinstance(rec, dict) and rec.get("running") and rec.get("waits_for_print")
                and _farm.get("bed") == "printing" and rec.get("bambu_id") not in (None, device_id))


def note_other_bed(device_id: int, belegt: bool = True) -> bool:
    """Direktdruck auf einem Drucker, den die Buchung nicht meint: getrennt merken, bis die Farm
    dort startet. In die Datei wird nur dieser Vermerk geschrieben, der unterbrochene Lauf darin
    muss einen weiteren Neustart überstehen. False: nicht gespeichert."""
    ids = [i for i in _clean_ids(_farm.get("_other_beds")) if i != device_id] + ([device_id] if belegt else [])
    try:
        state = storage.read_json_checked(STATE_PATH, {})
        storage.write_json(STATE_PATH, {**state, "other_beds": ids})
    except (storage.BrokenFile, OSError, TypeError, ValueError) as e:
        logger.warning(f"other bed not saved: {e}")
        return False
    _farm["_other_beds"] = ids
    return True


def restore_bed(marks: dict) -> bool:
    """Eine Buchung am Bett ganz zurücknehmen. Nur `bed` zurückzusetzen genügt nicht: Der
    Vermerk, wessen Druck dort liegt, wäre weg, und sein Fach gälte nach dem Ablegen als frei."""
    global _bed_changes
    _bed_changes += 1
    _farm.pop("_bed_release", None)
    _farm.update(marks)
    return _persist_state()


def _book_print(job: dict) -> None:
    """Auf dem Bett liegt jetzt der Druck dieses Jobs. Höhe und Job stehen getrennt vom
    laufenden Job: Bleibt der Druck liegen (Job übersprungen), misst sonst der nächste Job
    die Bettfahrt an seiner eigenen Höhe."""
    alt = (_farm.get("_bed_load") or {}).get("mm") or 0.0
    _farm["_bed_load"] = {"job": job.get("id"), "mm": max(alt, _print_height(job))}
    _set_bed("printing")


_bed_changes = 0


def bed_changes() -> int:
    """Zahl der Buchungen am Druckbett: So fällt auch auf, was hin und zurück gebucht wurde."""
    return _bed_changes


def _note_plate(device_id) -> None:
    """Eben kam eine leere Platte in den Drucker, oder die KI hat sie gesehen. Nur dann
    aufrufen, nie beim Zurückbuchen."""
    dev = SimpleNamespace(id=device_id)
    _farm["plate_after"] = (bed_check.run_id(device_id, bambu_manager.last_status(dev))
                            if device_id is not None and bambu_manager.steady(dev) else None)


def note_bed_print(device, name: str, height_mm: Optional[float], direct: bool = False) -> None:
    """Vor dem Startbefehl: was gleich gedruckt wird. Lag laut Buchung noch ein Druck auf dem
    Bett, zählt der höhere von beiden, und eine unbekannte Höhe bleibt unbekannt.

    `clean`: War das Bett davor nachweislich frei? Ein Druck vom Display wird nie gebucht;
    war er der letzte, ist „empty“ kein Beweis, und „plate“ nur, wenn die Platte erst nach
    seinem Start eingelegt oder gesehen wurde.
    `direct`: ohne Auftrag der Farm. Der Druck davor zählt dann nicht mehr als der im Drucker."""
    ohne_auftrag = direct
    # Nur ein Status, der sicher den letzten Druck zeigt (nach einem Abriss sonst den davor).
    alt = _farm.get("bed_print")
    status = bambu_manager.last_status(device) if bambu_manager.steady(device) else None
    bed, unser = _farm.get("bed") or "empty", bed_check.is_our_run(alt, device.id, status)
    clean = unser or (
        bed == "plate" and _farm.get("plate_after") is not None
        and bed_check.run_id(device.id, status) == _farm["plate_after"])
    if bed in ("printing", "printed"):
        # Unbestätigt kann dort noch der Druck der Farm liegen (oder im anderen Drucker).
        direct = direct and bool((alt or {}).get("direct"))
        vorher = bed_check.last_height(alt, device.id, status)
        height_mm = max(height_mm, vorher) if height_mm and vorher else None
    _farm["bed_print"] = {"name": name, "height_mm": height_mm, "device_id": device.id,
                          "sent_at": _time.time(), "clean": clean, "direct": direct}
    if ohne_auftrag:
        _farm["_bed_load"] = _farm["_bed_job"] = None


def _set_arm(holding: str, from_slot: str = "", job_id=None):
    """Greifer-Zustand mitschreiben — nach einem Abbruch ist das die einzige
    Information darüber, ob noch eine Platte am Arm hängt."""
    if holding not in ARM_STATES:
        # Bis v1.1.46 buchte der Stresstest „full"; der Hinweis nach einem Abbruch
        # sagte dann „Der Greifer war leer". Unbekannte Werte sind „unbekannt".
        logger.warning(f"Unknown gripper state {holding!r} — stored as 'unknown'")
        holding = "unknown"
    _farm["arm"] = {"holding": holding, "from": from_slot or "", "job_id": job_id}
    _farm.pop("_moving_plate", None)
    _farm.pop("_arm_was_empty", None)
    if holding == "none":
        _farm.pop("_hand_plate", None)
    _persist_state()


def _settle_after_run() -> None:
    """Ende eines Farm-Laufs (Stopp, Fehler, Ende): Platte nicht vergessen.

    Bis v1.1.46 setzte jedes Ende den Greifer auf „leer" und löschte den Zustand:
    Nach einem Stopp mit Platte am Arm wusste niemand mehr davon, und der nächste
    Start griff mit voller Hand. Jetzt bleibt es stehen, und der Hinweis erscheint
    sofort (nicht erst nach einem Neustart). `running` ist hier schon False."""
    if _plate_left():
        _persist_state()
        _farm["recovery"] = _load_recovery()
        _offer_gripper_help()
        _log("✋ Laut letztem Stand liegt noch eine Platte im Greifer oder Drucker — "
             "vor dem nächsten Start im Hinweis bestätigen", en="✋ According to the last state a plate is still in the gripper or printer — confirm it in the notice before the next start")
    else:
        _clear_state()           # sauberes Ende → nichts zu bergen
    _farm["_current_job_name"] = ""
    _farm["_current_job_slot"] = ""


def _offer_gripper_help() -> None:
    """Gestoppt mit Platte im Greifer: den Handgriff dazu anbieten. Nach Hänger oder
    Notaus (needs_home) bleibt die Ursache stehen, dort fährt nichts auf Knopfdruck."""
    holding = (_farm.get("arm") or {}).get("holding")
    if holding not in ("empty", "printed") or _farm.get("needs_home"):
        return
    entry = farm_help.CLASSES.get(_farm.get("error_class") or "")
    if not entry or "return_plate" not in entry[2]:
        _halt("gripper_full")


def _plate_left() -> bool:
    """Liegt laut letztem Stand noch irgendwo eine Platte (Greifer oder Druckbett)?"""
    holding = (_farm.get("arm") or {}).get("holding", "none")
    return holding not in ("none", "", None) or (_farm.get("bed") or "empty") != "empty"


def mark_position_unknown(reason: str = ""):
    """Von außen aufrufbar (Notaus): Die Ist-Position des Arms gilt als unbekannt —
    vor der nächsten Bewegung wird referenziert."""
    _farm["needs_home"] = True
    _persist_state()
    if reason:
        _log(f"⌂ {reason}: Position des OTTOeject gilt als unbekannt — "
             f"vor der nächsten Bewegung wird referenziert.", en=f'⌂ "{reason}": OTTOeject position counts as unknown — it homes before the next move.')


def gripper_uncertain() -> None:
    """Greifer auf „unknown" buchen, aber merken, welche Platte er zuletzt sicher hielt:
    Mit ihr am Arm darf keine Referenzfahrt folgen (_carries_plate). _set_arm löscht den
    Merker, sobald der Inhalt wieder feststeht."""
    arm, before = dict(_farm.get("arm") or {}), _farm.get("_moving_plate")
    if arm.get("holding") in ("empty", "printed"):
        before = {"arm": arm, "bed": _farm.get("bed") or "empty"}
    _set_arm("unknown", arm.get("from", ""), arm.get("job_id"))
    if before:
        _farm["_moving_plate"] = before


def halt_all(reason: str = "Notaus") -> list:
    """Jeden Ablauf in Printloom anhalten, der den Arm bewegen könnte.

    Für den Notaus: Klipper hält die Motoren selbst an (M112), aber danach darf
    nichts in Printloom einfach weitermachen. Ohne das hier lief die Farm nach dem
    Neustart von Klipper weiter, als wäre nichts gewesen — und weil der Notaus die
    Position als unbekannt markiert, hätte sie sogar zuerst eine Referenzfahrt
    gemacht und dann den nächsten Griff.

    Bewusst KEIN Senden an den Drucker hier: das macht der Aufrufer, damit diese
    Funktion ohne Netzwerk sofort zurückkehrt. → Liste der angehaltenen Abläufe."""
    angehalten = []
    if _farm.get("running"):
        _farm["stopping"] = True
        _farm["paused"] = False      # sonst wartet die Schleife ewig in der Pause
        _farm["stop_reason"] = reason
        angehalten.append("farm")
    if _stress.get("running"):
        _stress["running"] = False
        angehalten.append("stress_test")
    if _stress_task is not None and not _stress_task.done():
        _stress_task.cancel()
    from app.services import compact_dry_run
    if compact_dry_run.active():
        compact_dry_run.abort(reason)
        angehalten.append("dry_run")
    _log(f"🛑 {reason}: " +(", ".join(angehalten) + " angehalten" if angehalten
                            else "kein laufender Ablauf"), en=f'🛑 {reason}: ' + (', '.join(angehalten) + ' stopped' if angehalten else 'nothing was running'))
    return angehalten


def _record_hms(code: str, severity: str, text: str, action: str = ""):
    """Drucker-Fehler in die durchsuchbare Historie schreiben (neueste zuerst).
    Bisher tauchten HMS-Codes nur im Live-Log auf und waren nach einem Neustart weg —
    genau dann, wenn man wissen will, ob ein Fehler schon einmal auftrat."""
    try:
        items = storage.read_json(HMS_PATH, [])
        if not isinstance(items, list):
            items = []
        items.insert(0, {
            "ts":       now_iso(),
            "code":     code,
            "severity": severity,
            "text":     text or "",
            "action":   action or "",
            "job":      _farm.get("_current_job_name") or "",
        })
        storage.write_json(HMS_PATH, items[:HMS_MAX])
    except Exception as e:
        logger.warning(f"hms history write failed: {e}")


def _load_bed_print(s: dict) -> None:
    _clean_bed_print(s)
    _farm["bed_print"], _farm["plate_after"] = s["bed_print"], s["plate_after"]
    _farm["_other_beds"] = _clean_ids(s.get("other_beds"))


def _init_recovery():
    """Beim Start des Backends prüfen, ob ein Lauf unterbrochen wurde (Neustart,
    Update, Absturz). Das Ergebnis landet in _farm["recovery"] und wird der UI
    gemeldet — fortgesetzt wird NICHTS von allein: der Arm steht an unbekannter
    Stelle und hält womöglich eine Platte."""
    saved = storage.read_json(STATE_PATH, {})
    if isinstance(saved, dict) and saved.get("arm_check"):
        _farm["arm_check"] = True
    rec = _load_recovery()
    if not rec:
        # Auch ohne Platte: Nach einem Hänger ist die Lage des Arms weiter unbekannt, und
        # die Pause eines Menschen darf eine KI nicht über einen Neustart umgehen.
        s = storage.read_json(STATE_PATH, {}) or {}
        _load_bed_print(s)
        _farm["needs_home"] = bool(s.get("needs_home"))
        _farm["hand_moved"] = bool(s.get("hand_moved"))
        _farm["_hand_plate"] = bool(s.get("hand_plate"))
        _farm["paused_by"] = "user" if s.get("paused_by") == "user" else None
        return
    if rec.get("paused_by") == "user":
        _farm["paused_by"] = "user"
    _farm["recovery"] = rec
    _farm["_hand_plate"] = bool(rec.get("hand_plate"))
    _farm["_bed_job"] = rec.get("bed_job_id")
    _farm["arm"] = rec.get("arm") or dict(_ARM_EMPTY)
    _farm["bed"] = rec.get("bed") or "empty"
    _load_bed_print(rec)
    _farm["needs_home"] = True      # Position nach dem Abbruch unbekannt
    logger.warning("Interrupted farm run found: %s (step: %s)",
                   rec.get("job_name") or "?", rec.get("step_label") or "?")


_init_recovery()


# ── Foto bei jedem Fehler ────────────────────────────────────────────────────
_side_tasks: set = set()         # asyncio hält Tasks nur schwach


def _photo_of_error() -> None:
    """Druckraum-Foto zum Fehler. Läuft nebenher und hält nichts auf. Je Druck eines, das
    erste: Danach räumt die Farm womöglich schon auf."""
    device_id, job_id = _farm.get("bambu_id"), _farm.get("current_job_id")
    photos = _farm.setdefault("_error_photos", {})
    # Schon eines, aber es ging inzwischen weiter und das hier ist ein neuer Fehler: ein Bild
    # nur für die Meldung. Beim Druck bleibt das erste.
    again = photos.get(job_id) is not None and _farm.get("error") and not _farm.get("error_photo")
    if not device_id or (job_id in photos and not again) or _farm.get("_card_photo"):
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    if again:
        _farm["_card_photo"] = True
        task = loop.create_task(_take_card_photo(device_id))
    else:
        photos[job_id] = None                   # vergeben, das Bild kommt gleich
        task = loop.create_task(_take_error_photo(device_id, job_id, photos))
    _side_tasks.add(task)
    task.add_done_callback(_side_tasks.discard)


async def _error_snapshot(device_id: int) -> Optional[str]:
    try:
        return await asyncio.wait_for(capture_snapshot(device_id, prefix="err"), 20)
    except Exception as e:                      # auch das Zeitlimit: dann eben ohne Bild
        logger.info(f"No photo of the error: {type(e).__name__}")
        return None


async def _take_card_photo(device_id: int) -> None:
    try:
        name = await _error_snapshot(device_id)
        if name and _farm.get("error"):
            _farm["error_photo"] = name
    finally:
        _farm["_card_photo"] = False


async def _take_error_photo(device_id: int, job_id, photos: dict) -> None:
    name = await _error_snapshot(device_id)
    if not name:
        if photos.get(job_id, "") is None:
            photos.pop(job_id)                  # der nächste Fehler versucht es wieder
        return
    if job_id is None:
        photos.pop(None, None)                  # ohne Druck gibt es keine Historie dazu
    elif photos.get(job_id, "") is None:
        photos[job_id] = name
    if _farm.get("error") or _farm.get("error_class"):
        _farm["error_photo"] = name
    _add_photo_to_history(job_id, name)
    _log("📷 Foto zum Fehler gespeichert", en="📷 Photo of the error saved")


def _add_photo_to_history(job_id, name: str) -> None:
    """War der Druck schneller verbucht als fotografiert, das Bild nachtragen."""
    items = storage.read_json(COMPLETED_PATH, [])
    # Neueste zuerst. Nur die jüngsten: Nummern beginnen nach dem Leeren der Liste neu.
    recent = items[:5] if isinstance(items, list) else []
    entry = next((i for i in recent if isinstance(i, dict) and i.get("jobId") == job_id), {})
    if job_id is not None and entry and entry.get("status") != "done" and not entry.get("photo"):
        entry["photo"] = name
        storage.write_json(COMPLETED_PATH, items)


# ── Wartungszähler ───────────────────────────────────────────────────────────

def _count_work(moves: int = 0, hours: float = 0.0) -> None:
    """Plattenfahrten und Druckstunden zählen; wird dadurch eine Wartung fällig, melden."""
    for item in maintenance.count(moves=moves, hours=hours):
        _log(f"🔧 Wartung fällig: {item['name']}", en=f"🔧 Maintenance due: {item['name']}")
        try:
            task = asyncio.get_running_loop().create_task(
                _notify(f"🔧 Printloom — Wartung fällig\n{item['name']}"))
        except RuntimeError:
            continue
        _side_tasks.add(task)
        task.add_done_callback(_side_tasks.discard)


def _record_completed(job: dict, status: str, started_at, ended_at,
                      duration_min: float, reason: str = ""):
    """Einen abgeschlossenen Job in die Historie schreiben (neueste zuerst).
    status: 'done' | 'error' | 'ejected'. Enthält Datum + Anfang/Ende-Uhrzeit."""
    _count_work(hours=(duration_min or 0) / 60.0)
    photo = (_farm.get("_error_photos") or {}).pop(job.get("id"), None)
    try:
        items = storage.read_json(COMPLETED_PATH, [])
        if not isinstance(items, list):
            items = []
        # Der Zyklus rechnet mit naiver Serverzeit; gespeichert wird mit Offset.
        s_iso = aware_iso(started_at) if isinstance(started_at, datetime) else (started_at or "")
        e_iso = aware_iso(ended_at) if isinstance(ended_at, datetime) else (ended_at or "")
        items.insert(0, {
            "fileId":     job.get("fileId"),
            "fileName":   job.get("fileName", ""),
            "plate":      job.get("plate"),
            "plateTotal": job.get("plateTotal"),
            "plateName":  job.get("plateName") or "",
            "slot":       job.get("slot"),
            "status":     status,
            "reason":     reason or "",
            "started_at": s_iso,
            "ended_at":   e_iso,
            "duration_min": round(float(duration_min), 1) if duration_min else None,
            "jobId":      job.get("id"),
            "photo":      photo if status != "done" else None,
        })
        if len(items) > COMPLETED_MAX:
            items = items[:COMPLETED_MAX]
        storage.write_json(COMPLETED_PATH, items)
    except Exception as e:
        logger.warning(f"completed-history write failed: {e}")


_farm_log = logging.getLogger("printloom.farm")   # → Support-Log (englisch)
FARM_LOG_LINES = 200


def _log(msg: str, en: str):
    """Eine Zeile ins Farm-Log: `msg` deutsch (Oberfläche, farm.log), `en` englisch
    (Support-Log und Oberfläche in anderen Sprachen). Seit v1.1.90 Pflicht — der Test
    test_support_log prüft, dass jeder Aufruf `en` mitgibt."""
    # Uhrzeit in der Zeitzone des Nutzers (Einstellung „timezone", sonst Serverzeit).
    # Bis v1.1.71 Serverzeit — im Docker meist UTC, im Sommer zwei Stunden daneben.
    now = _now_in_tz(_user_tz())
    ts  = now.strftime("%H:%M:%S")
    day = now.strftime("%Y-%m-%d")
    entry = f"{ts} — {msg}"
    for key, line in (("log", entry), ("log_en", f"{ts} — {en}")):
        _farm.setdefault(key, []).insert(0, line)
        if len(_farm[key]) > FARM_LOG_LINES:
            _farm[key] = _farm[key][:FARM_LOG_LINES]
    _farm_log.info(en)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"{day} {entry}\n")
    except OSError as e:
        # Das Live-Log oben hat den Eintrag; nur die Datei fehlt.
        logger.debug(f"farm.log not writable: {e}")


# ── Warteschlange: immer geladen, jede Änderung sofort in der Datei (seit v1.1.58) ──
# Bis v1.1.57 hielt die Farm die Liste nur während des Laufs im Speicher, die
# Auto-Farm-Seite speicherte ihre eigene Kopie, und ein Neustart oder Update mitten
# im Druck meldete den gedruckten Job danach wieder als „wartet". Jetzt gibt es EINE
# Liste (_farm["jobs"]), die Regeln stehen in services/farm_queue.py.
QUEUE_PROGRESS_SAVE_S = 60      # reine Fortschritts-Meldungen höchstens so oft schreiben
_PROGRESS_KEYS = {"progress", "remaining", "estimatedMinutes", "snapshot"}


def reload_queue() -> None:
    """Liste aus der Datei laden (beim Start der App und nach „Datei zurücksetzen").
    Was mitten im Ablauf war, wird ein Fehler mit Grund (recover_after_restart)."""
    try:
        jobs, nid = farm_queue.load(QUEUE_PATH)
    except storage.BrokenFile as e:
        # Nie über die kaputte Datei schreiben: Die Liste bleibt leer und gesperrt,
        # bis sie unter System → Datenspeicher zurückgesetzt ist.
        logger.error(f"Queue unreadable: {e}")
        _farm["jobs"], _farm["_queue_next_id"], _farm["_queue_broken"] = [], 1, str(e)
        return
    _farm.pop("_queue_broken", None)
    recovered = farm_queue.recover_after_restart(jobs)
    _farm["jobs"], _farm["_queue_next_id"] = recovered, nid
    if recovered != jobs:
        logger.warning("Queue after restart: interrupted jobs marked as error")
        _jobs_changed()


def _assert_queue_ok() -> None:
    """Kaputte Datei → 503 DATEI_UNLESBAR (main.py), statt still eine leere Liste."""
    if _farm.get("_queue_broken"):
        raise storage.BrokenFile(QUEUE_PATH, _farm["_queue_broken"].split(": ", 1)[-1])


def _jobs_changed(progress_only: bool = False) -> None:
    """Liste speichern. Reine Fortschritts-Meldungen (alle paar Sekunden) gedrosselt."""
    now = _time.monotonic()
    if progress_only and now - _farm.get("_queue_saved_at", float("-inf")) < QUEUE_PROGRESS_SAVE_S:
        return
    if _farm.get("_queue_broken"):
        return          # siehe reload_queue: die kaputte Datei bleibt, wie sie ist
    nid = farm_queue.next_id(_farm["jobs"], _farm.get("_queue_next_id"))
    _farm["_queue_next_id"] = nid
    try:
        farm_queue.save(_farm["jobs"], nid, QUEUE_PATH)
        _farm["_queue_saved_at"] = now
    except OSError as e:
        # Nicht still: Die Farm läuft weiter, aber nach einem Neustart fehlte die Änderung.
        logger.error(f"Queue not saved: {e}")


def _queue_etag() -> str:
    return storage.etag(_farm["jobs"])


def _queue_reply(**extra) -> dict:
    return {"success": True, "jobs": _farm["jobs"], **extra}


def _set_job(job_id: int, updates: dict):
    for j in _farm["jobs"]:
        if j["id"] == job_id:
            j.update(updates)
            _jobs_changed(progress_only=set(updates) <= _PROGRESS_KEYS)
            return


reload_queue()


def _book_stored(slot: str, file_name: str = None) -> None:
    """Fach am Ende des Zyklus als fertig buchen. Das Ablegen hat es schon getan; hat seither
    jemand das Fach geräumt, bleibt es leer. Nur ein unbekanntes Macro bucht nichts."""
    if ((_rack_data().get("slots") or {}).get(slot) or {}).get("status") == "printing":
        _rack_update(slot, "done", file_name)


def _rack_update(slot: str, status: str, file_name: str = None, object_height_mm: float = None,
                 empty_plate: bool = None):
    """Fach-Zustand schreiben. `empty_plate` nur mitgeben, wenn sich die Markierung
    „hier liegt eine leere Platte" wirklich ändert (Aufbau ohne Magazin) — sonst
    bleibt sie, wie sie ist."""
    try:
        _rack_write(lambda: rack_store.update_slot(slot, status, file_name, object_height_mm, empty_plate))
    except Exception as e:
        # Bis v1.1.47 nur eine Warnung: Dann stimmte der Fach-Zustand nicht, und die
        # nächste Ablage ging in ein belegtes Fach. Jetzt hält die Farm an.
        logger.error(f"rack slot update failed: {e}")
        _pause_for_file(f"Fach {slot} konnte nicht gespeichert werden ({e})")


_rack_todo_lock = threading.RLock()


def _rack_write(change) -> None:
    """Eine Buchung im Regal schreiben. Scheitert das Schreiben (Datenträger voll, Datei
    gesperrt), bleibt sie vorgemerkt und wird nachgeholt. Bis v1.1.97 ging sie verloren:
    Der Arm griff später ins Leere oder lagerte auf eine liegende Platte ein."""
    with _rack_todo_lock:
        _farm["_rack_todo"] = [*(_farm.get("_rack_todo") or []), change]
        _flush_rack()


def _flush_rack() -> None:
    """Vorgemerkte Regal-Buchungen der Reihe nach nachholen."""
    with _rack_todo_lock:
        todo = _farm.get("_rack_todo") or []
        while todo:
            try:
                todo[0]()
            except (OSError, storage.BrokenFile):
                raise                      # bleibt vorgemerkt
            except Exception:
                todo.pop(0)                # unerfüllbar (z. B. Fach gibt es nicht mehr)
                raise
            todo.pop(0)


def _clear_storing() -> None:
    """Den Vermerk „wird gerade eingelagert" erst löschen, wenn das Fach gebucht ist: Startet
    die App vorher neu, sperrt sie das Fach, statt es beim Stopp als frei zu melden."""
    if not _farm.get("_rack_todo"):
        _farm.pop("_storing", None)


async def _saved_gate() -> None:
    """Vor jeder Arm-Operation: Nichts bewegt sich, solange Regal oder Laufzustand nicht gespeichert
    sind. Nach einem Absturz wüsste sonst niemand, wo die Platten liegen."""
    while True:
        try:
            _flush_rack()
            _clear_storing()
            if _persist_state():
                return
            reason = STATE_UNSAVED
        except Exception as e:
            reason = f"Regal konnte nicht gespeichert werden ({e})"
        await _hold_for_file(reason)


def _tell_ghosts() -> None:
    """Aufgeräumte Fächer im Farm-Log nennen: Eine Höhe verschwindet nicht still."""
    if rack_store.GHOSTS:
        faecher = ", ".join(rack_store.GHOSTS)
        rack_store.GHOSTS.clear()
        _log(f"🧹 Alte Druckhöhe in freien Fächern entfernt: {faecher}. Bitte nachsehen, ob sie wirklich leer sind.",
             en=f"🧹 Removed a leftover print height from free slots: {faecher}. Please check that they are really empty.")


def _rack_data() -> dict:
    """Regal-Zustand ({} ohne Regal-Datei) — für Platten-Quelle und Fachwahl."""
    try:
        data = rack_store.load() if rack_store.exists() else {}
        _tell_ghosts()
        return data
    except storage.BrokenFile as e:
        # Bis v1.1.47 still {}: Die Farm hielt das Regal für leer und wählte Fächer,
        # in denen Platten liegen. Jetzt: anhalten und melden.
        _pause_for_file(str(e))
        return {}


async def _hold_for_file(reason: str) -> None:
    """Kaputte Datendatei mitten im Lauf: pausieren, melden, auf „Fortsetzen" warten.
    Außerhalb der Farm (Stresstest) gibt es kein Fortsetzen → Fehler."""
    if not _farm.get("running"):
        raise RuntimeError(reason)
    _pause_for_file(reason)
    await _notify(f"🛑 Printloom — Datei unlesbar\n{reason}" + _handgriff("file_broken"))
    while _farm["paused"] and not _farm["stopping"]:
        await asyncio.sleep(0.5)
    if _farm["stopping"]:
        raise RuntimeError("Gestoppt")
    _clear_error()


def _pause_for_file(reason: str) -> None:
    """Farm anhalten, weil eine Datendatei nicht stimmt (nur wenn sie läuft)."""
    _log(f"🛑 {reason} — Farm pausiert (System → Datenspeicher)", en=f'🛑 "{reason}" — farm paused (System → Data storage)')
    if _farm.get("running") and not _farm.get("paused"):
        _halt("file_broken", f"{reason} — System → Datenspeicher prüfen, dann fortsetzen",
              pause=True)


# Dünne Wrapper um die reine Platten-Quellen-Logik (app/services/rack_logic.py):
# lesen nur slots.json nach, die Entscheidungen selbst stehen dort — dieselben
# Funktionen nutzt der Rack Manager, damit Farm und UI nie auseinanderlaufen.
def _magazine_slot_cfg(data: dict = None) -> int:
    """Konfiguriertes Magazin-Fach; 0 = KEIN Magazin (Platten liegen in den normalen
    Fächern und werden von dort gegriffen — Setup-Assistent „7. Fach = normales Fach")."""
    return _rack_logic.magazine_slot_of(_rack_data() if data is None else data)


def _grab_op(op: str, rack, slot, data: dict = None) -> str:
    """Magazin-Griff nur am Magazin DES Regals, aus dem gegriffen wird: Er greift flach,
    für einen Stapel. Eine Platte im Lagerfach braucht den normalen Fach-Griff."""
    data = _rack_data() if data is None else data
    if op == "grab_magazine" and not _rack_logic.source_is_magazine(data, int(rack), slot):
        return "grab"
    return op


def _planned(data: dict) -> dict:
    """Regal-Daten für Fachwahl und Prüfungen vor der Fahrt, samt dem, was der Arm im
    Kompakt-Regal wirklich fährt (services/store_room.py). Nie speichern."""
    if not data or not _rack_logic.any_compact(data):
        return data
    try:
        geom = (_farm.get("geometry") if _farm.get("running") else None) or _load_farm_geometry()
    except (storage.BrokenFile, OSError, ValueError, TypeError, KeyError) as e:
        logger.warning(f"Rack planning without geometry: {e}")
        return data
    return store_room.planning(data, geom)


def _levels(data: dict, slot, height_mm: float) -> int:
    """Wie viele Fächer dieses Regals belegt ein Druck dieser Höhe?"""
    view = _rack_logic.rack_cfg(_planned(data), int(str(slot).split("-")[0]))
    if _rack_logic.is_compact(view):
        return _rack_logic.compact_span(height_mm, view, new=True)
    return _slots_needed(height_mm, float(view.get("slot_height_mm") or 50))


def _plate_source(data: dict = None) -> tuple:
    """Woher kommt die NÄCHSTE leere Platte? → (rack, slot, from_magazine).
    Siehe rack_logic.plate_source (mit/ohne Magazin, je Bauart eigene Reihenfolge)."""
    return _rack_logic.plate_source(_planned(_rack_data() if data is None else data))


def _reserved_source_slots(data: dict) -> set:
    """Fächer, in denen (ohne Magazin) noch LEERE Platten für den Nachschub liegen.
    Die dürfen NICHT als Ablageziel vergeben werden — sonst legt der Arm einen
    fertigen Druck auf eine bereits belegte Position (Kollision)."""
    return _rack_logic.reserved_source_slots(data)


def _magazine_count(d: Optional[dict] = None) -> int:
    """Wie viele LEERE Platten stehen bereit? Mit Magazin die Summe der Zähler, ohne
    Magazin die Zahl der als bestückt markierten Fächer (rack_logic)."""
    d = _rack_data() if d is None else d
    if not d:
        # Bis v1.1.48 hier 4: Ohne Regal-Daten griff die Farm in ein Magazin, von dem
        # sie nichts wusste. 0 heißt: Magazin-Tor parkt und fragt nach.
        _log("⚠ Keine Regal-Daten — Magazin-Bestand gilt als 0", en="⚠ No rack data — magazine stock counts as 0")
        return 0
    if d.get("magazine_counts") or _rack_logic.uses_marks(d):
        return max(0, _rack_logic.empty_plate_count(_planned(d)))
    # Alt: max_plates minus belegte Fächer
    occupied = sum(1 for s in d.get("slots", {}).values()
                   if s.get("status") in ("done", "printing"))
    return max(0, int(d.get("max_plates", 4)) - occupied)


def _slot_tolerance(data: dict = None) -> float:
    """Konfigurierte Fächer-Toleranz (mm) aus der Regal-Config; Default 20.
    Wird `data` (bereits geladener Regal-Zustand) übergeben, wird nicht neu gelesen."""
    return _rack_logic.tolerance_of(_rack_data() if data is None else data)


def _stacked_pct(data: dict = None) -> float:
    """Nutzbarer Anteil der Fachhöhe, wenn im Fach darüber schon eine Platte liegt."""
    return _rack_logic.stacked_pct_of(_rack_data() if data is None else data)


# Dünne Wrapper um die reine Logik (app/services/rack_logic.py): ziehen die
# konfigurierte Toleranz, sofern keine explizit übergeben wird.
def _slots_needed(height_mm: float, slot_h: float, tol: float = None) -> int:
    if tol is None:
        tol = _slot_tolerance()
    return _slots_needed_base(height_mm, slot_h, tol)


class _SlotLookupError(RuntimeError):
    """Die Fachsuche selbst ist gescheitert (kaputte Daten) — nicht „kein Platz"."""


def _taken_slots(exclude_job_id: int = None) -> set:
    """Fächer, die andere Jobs beanspruchen; das eigene zählt nicht gegen sich selbst."""
    return {j["slot"] for j in _farm.get("jobs", [])
            if j.get("status") not in ("done", "error")
            and j.get("slot")
            and j.get("id") != exclude_job_id}


def _upcoming_heights(job_id: int) -> list:
    """Höhen der wartenden Drucke in der Reihenfolge der Warteschlange, ab diesem Job."""
    jobs = [j for j in _farm.get("jobs", []) if j.get("id") != job_id]
    return forecast.heights_after(jobs, end_limit_mm(_farm.get("_cycle")), _print_height)


def _find_slot_for_height(height_mm: float, exclude_job_id: int = None,
                          data: Optional[dict] = None, real_mm: Optional[float] = None) -> Optional[str]:
    """`real_mm`: Höhe ohne Zuschlag (rack_logic.real_height) für die Grenze über dem obersten Fach."""
    try:
        data = _planned(_rack_data() if data is None else data)
        if not data:
            return None
        upcoming = _upcoming_heights(exclude_job_id) if exclude_job_id is not None else ()
        return _rack_logic.store_slot(data, height_mm, _taken_slots(exclude_job_id), upcoming, real_mm)
    except (TypeError, ValueError, KeyError, AttributeError) as e:
        # Kaputte Fachdaten sind kein „Regal voll": Der echte Grund geht an den Nutzer.
        raise _SlotLookupError(f"Fachsuche fehlgeschlagen ({e})") from e


def _halt(cls: str, error: Optional[str] = None, *, pause: bool = False, stop: bool = False) -> None:
    """EINE Stelle, die die Farm anhält: immer mit Fehlerklasse (farm_help), damit die
    Seite den Handgriff zeigen kann. Ein Wächter-Test verbietet andere Stellen."""
    if cls not in farm_help.CLASSES:
        raise ValueError(f"Unbekannte Fehlerklasse {cls!r}")
    # „Regal voll" kann mitten in eine Pause fallen, in der jemand nachsehen soll. Der
    # strengere Grund bleibt stehen, sonst verschwände sein Handgriff von der Karte.
    if not (cls in farm_help.NO_LOOK and _needs_look()):
        _farm["error_class"] = cls
        if error is not None:
            _farm["error"] = error
    if pause:
        _farm["paused"] = True
    if stop:
        _farm["stopping"] = True
    if cls not in farm_help.NO_LOOK:
        _photo_of_error()


def _needs_look() -> bool:
    """Pausiert die Farm gerade, weil ein Mensch etwas ansehen muss?"""
    cls = _farm.get("error_class")
    return bool(_farm.get("paused") and cls and cls not in farm_help.NO_LOOK)


def _refuse_ai(what: str, magazin: bool = True, bett_offen: bool = False) -> None:
    """Eine KI sieht die Anlage nicht: Sie hebt weder die Pause eines Menschen auf noch
    einen Halt, nach dem jemand nachsehen muss. Hier und nicht im Werkzeug, damit zwischen
    Prüfen und Handeln nichts passieren kann.
    `bett_offen`: Dass nur noch das Druckbett ungeklärt ist, hält hier nicht auf."""
    if _farm.get("paused_by") == "user":
        raise HTTPException(409, f"{what} abgelehnt: Ein Mensch hat die Farm pausiert — "
                                 "nur er macht in Printloom weiter")
    if _farm.get("recovery") and not (bett_offen and _only_bed_open()):
        raise HTTPException(409, f"{what} abgelehnt: Ein Lauf wurde unterbrochen — erst muss jemand "
                                 "nachsehen und den Hinweis in Printloom bestätigen")
    if _farm.get("paused") and _farm.get("needs_home"):
        raise HTTPException(409, f"{what} abgelehnt: Der Arm wurde von Hand bewegt oder seine Position "
                                 "ist unbekannt — in Printloom nachsehen und fortsetzen")
    help_ = _error_help(fresh=True)
    cls = help_["class"] if help_ else _farm.get("error_class")
    if magazin and cls == "magazine_empty" and _magazine_count() <= 0:
        raise HTTPException(409, f"{what} abgelehnt: " + (
            # Ohne Fachnummer: Das Regal kann der Nutzer für die KI gesperrt haben.
            "Die übrigen leeren Platten liegen dicht über einem Druck oder belegten Fach, der Arm kommt nicht heran"
            if _rack_logic.compact_tight(_planned(_rack_data())) else "Es sind noch keine leeren Platten eingetragen"))
    if cls == "bed_unknown" and bett_offen and not _farm.get("running"):
        # Die Karte zeigt „Druckbett“ auch dann, wenn die Farm aus einem anderen Grund steht.
        cls = _farm.get("error_class")
        cls = None if cls == "bed_unknown" else cls
        help_ = _help_for_class(cls, True)
    if cls and cls not in farm_help.NO_LOOK:
        # Nie der rohe Fehlertext: Er kann nennen, was der Nutzer für die KI gesperrt hat.
        grund = f"{help_['title']}. {help_['fix']}" if help_ else f"Grund: {cls}"
        raise HTTPException(409, f"{what} abgelehnt: Erst muss jemand an der Anlage nachsehen und "
                                 f"in Printloom weitermachen. {grund}")
    if _farm.get("paused") and not cls and _farm.get("paused_by") != "ai":
        raise HTTPException(409, f"{what} abgelehnt: Grund der Pause unbekannt — in Printloom nachsehen")


AI_PRINT = "Direktdruck"
AI_PRINT_REFUSED = f"{AI_PRINT} abgelehnt: "      # nur feste Sätze ohne Druckerdaten, siehe _refuse_ai


def _has_arm() -> bool:
    db = SessionLocal()
    try:
        return db.query(Device).filter(Device.device_type == PrinterType.KLIPPER).first() is not None
    finally:
        db.close()


_hand_moves = 0


def hand_moves() -> int:
    """Zahl der Handfahrten: Wer auf „Home“ wartet, sieht daran, ob eine weitere dazukam."""
    return _hand_moves


def hand_move() -> None:
    """Eine Handfahrt außerhalb eines Laufs beginnt."""
    global _hand_moves
    _hand_moves += 1
    if _farm.get("running") or _farm.get("hand_moved"):
        return
    _farm["hand_moved"] = True
    if not _farm.get("recovery"):       # sonst ginge die Meldung verloren, siehe homed_by_hand
        _persist_state()


def homed_by_hand(stand: int) -> None:
    """„Home“ in der Steuerung ist durchgelaufen: Die Position ist wieder bekannt, wie nach
    der Referenzfahrt der Farm. In einer Pause nicht, dort referenziert die Farm selbst.
    Auch nicht vor dem Bestätigen eines unterbrochenen Laufs: Das Speichern schriebe
    „läuft nicht“, und nach dem nächsten Neustart wäre die Meldung weg.
    `stand`: hand_moves() beim Senden. Kam seither eine Fahrt dazu, zählt „Home“ nicht mehr."""
    if stand != _hand_moves:
        return
    if ((_farm.get("needs_home") or _farm.get("hand_moved")) and not _farm.get("recovery")
            and not _farm.get("running") and not _notaus_aktiv()):
        _farm["needs_home"] = _farm["hand_moved"] = False
        _persist_state()


def refuse_ai_print(device_id=None) -> None:
    """Direktdruck durch eine KI: dieselben Sperren wie beim Start der Farm, dazu bekannte
    Lage von Arm und Bett. Nach einem Stopp oder Notaus kann der Arm noch im Drucker stehen."""
    if not mcp_access.is_acting():
        return
    frei = bed_released(device_id)
    _refuse_ai(AI_PRINT, magazin=False, bett_offen=frei)
    if _plate_left() and not frei:
        raise HTTPException(409, AI_PRINT_REFUSED + "Auf dem Druckbett oder am Greifer liegt noch eine Platte — erst "
                                 "muss jemand nachsehen und das in Printloom bestätigen")
    if (_farm.get("needs_home") or _farm.get("hand_moved")) and _has_arm():
        if _farm.get("recovery"):
            raise HTTPException(409, AI_PRINT_REFUSED + ACK_THEN_HOME)
        raise HTTPException(409, AI_PRINT_REFUSED + "Die Lage des Arms ist nicht geklärt — erst muss jemand an der "
                                 "Anlage nachsehen und den OTTOeject referenzieren (Steuerung → Home)")


AI_BED = "Druckbett-Prüfung"
AI_BED_RELEASE_S = 600           # so lange darf eine KI nach ihrer Bestätigung direkt drucken


def _only_bed_open() -> bool:
    """Ist vom letzten Stand nur das Druckbett offen (fertiger Direktdruck, Ende der Farm)?
    Ein mitten in der Bewegung unterbrochener Lauf ist es nicht."""
    rec = _farm.get("recovery")
    return (isinstance(rec, dict) and not rec.get("running") and not rec.get("storing")
            and isinstance(rec.get("arm"), dict) and rec["arm"].get("holding") == "none"
            and rec.get("bed") in BED_STATES)


ACK_THEN_HOME = ("Die Lage des Arms ist nicht geklärt — erst muss jemand an der Anlage nachsehen, den Hinweis "
                 "auf der Seite Auto Farm bestätigen und den OTTOeject referenzieren (Steuerung → Home)")


def refuse_ai_bed() -> None:
    """Darf eine KI das Druckbett prüfen oder bestätigen? Nur, wenn sonst nichts offen ist:
    Greifer leer, Lage des Arms bekannt, keine Störung, keine Pause eines Menschen."""
    _refuse_ai(AI_BED, magazin=False, bett_offen=True)
    assert_arm_clear()


def assert_arm_clear() -> None:
    """Vor einer Bettfahrt, auch eines Menschen: Steht der Arm im Drucker, träfe ihn das Bett."""
    if (_farm.get("arm") or {}).get("holding", "none") != "none":
        raise HTTPException(409, f"{AI_BED} abgelehnt: Der Greifer ist laut Printloom nicht leer — erst muss "
                                 "jemand nachsehen und das in Printloom bestätigen")
    if (_farm.get("needs_home") or _farm.get("hand_moved")) and _has_arm():
        if _farm.get("recovery"):
            raise HTTPException(409, f"{AI_BED} abgelehnt: {ACK_THEN_HOME}")
        raise HTTPException(409, f"{AI_BED} abgelehnt: Die Lage des Arms ist nicht geklärt — erst muss jemand an "
                                 "der Anlage nachsehen und den OTTOeject referenzieren (Steuerung → Home)")


def confirm_plate_by_ai(device_id, stamp) -> None:
    """Eine KI hat gesehen: leere Platte im Drucker. Gebucht als „plate“, nicht „empty“ —
    sonst legte der Arm beim nächsten Farmstart eine zweite Platte darauf. Frei ist damit
    nur der Direktdruck, und nur solange `stamp()` denselben Zustand liefert."""
    vorher = bed_marks()
    _note_plate(device_id)
    if _set_bed("plate") is False:           # einmal speichern: Danach gilt es, oder es gilt nicht
        restore_bed(vorher)
        raise HTTPException(507, STATE_UNSAVED)
    _farm["recovery"] = _load_recovery()
    _farm["_bed_release"] = {"device_id": device_id, "until": _time.monotonic() + AI_BED_RELEASE_S, "stamp": stamp, "was": stamp()}
    _log("✓ von KI bestätigt — eine leere Platte liegt im Drucker (Bild unter KI-Zugriff)",
         en="✓ confirmed by AI — an empty plate is in the printer (picture under AI access)")


def bed_released(device_id=None) -> bool:
    """Gilt die Bestätigung der KI noch? Jede Buchung am Bett, jede Handfahrt, jeder andere
    Druckerzustand und ein entzogenes Recht beenden sie."""
    rel = _farm.get("_bed_release")
    if rel and device_id is not None and rel["device_id"] != device_id:
        return False
    return bool(rel and _farm.get("bed") == "plate" and _time.monotonic() < rel["until"]
                and bambu_manager.steady(SimpleNamespace(id=rel["device_id"]))
                and rel["stamp"]() == rel["was"])


def _stop_propagated() -> None:
    """„Gestoppt" kommt von unten (Stopp, Notaus, Strategie): Die Klasse steht schon."""
    _farm["stopping"] = True


def _report_error(msg: str) -> None:
    """Meldung, die die Farm NICHT anhält (Job-Fehler, Betriebszeit): ohne Handgriff."""
    if _needs_look():
        return
    _farm["error"] = msg
    _farm["error_class"] = None


def _clear_error() -> None:
    """Es geht weiter: Meldung und Klasse zusammen löschen."""
    _farm["error"] = None
    _farm["error_class"] = None
    _farm["error_photo"] = None


def _handgriff(cls: str) -> str:
    """Zeile für den Push-Text: was jetzt zu tun ist."""
    return "\n" + farm_help.CLASSES[cls][1]


class _RestartJob(RuntimeError):
    """Der Greifer wurde per „Platte zurücklegen" geleert: Der laufende Job darf nicht
    mit dem nächsten Schritt weitermachen (er führe ohne Platte), er beginnt neu."""


def _check_restart() -> None:
    """Vor jeder Fahrt und jedem Druckerbefehl der Farm."""
    if _farm.get("_restart_job") and _farm.get("running"):
        raise _RestartJob("Platte wurde zurückgelegt — der Job beginnt neu")


async def _wait_while_paused() -> None:
    while _farm["paused"] and not _farm["stopping"]:
        await asyncio.sleep(0.5)
    if _farm["stopping"]:
        raise RuntimeError("Gestoppt")
    _clear_error()


def _too_tall(height_mm: float, real_mm: Optional[float] = None) -> bool:
    """Passt der Druck in kein Fach dieses Regals, auch nicht in ein leeres?"""
    data = _planned(_rack_data()) if height_mm and height_mm > 0 else {}
    return bool(data) and not _rack_logic.storable(height_mm, data, real_mm)["ok"]


class _TakenByHand(RuntimeError):
    """Jemand hat den Druck in der Pause selbst herausgenommen: nichts mehr einzulagern."""


def _saved_cycle(fallback: Optional[list] = None) -> list:
    """Der gespeicherte Zyklus, nur gelesen (auch für GET); unlesbar: der des Laufs."""
    d = storage.read_json(SEQ_PATH, None)
    steps = d.get("seq_next") if isinstance(d, dict) else None
    return steps if isinstance(steps, list) and steps else (fallback or [])


def end_limit_mm(cycle: Optional[list] = None) -> float:
    """Bis zu welcher Druckhöhe holt der Arm die Platte? (end_height.limit_mm)"""
    setting = {**_DEFAULT_SETTINGS, **farm_settings.read()}.get("end_z_mm")
    # Ein Zyklus, der während des Drucks geändert wurde, gilt ab dem Druckende: der
    # strengere von beiden.
    limits = [end_height.limit_mm(setting, _saved_cycle(cycle))]
    if cycle:
        limits.append(end_height.limit_mm(setting, cycle))
    return min(limits)


def _print_height(job: Optional[dict]) -> float:
    """Höhe des Drucks auf dem Bett: bewiesen ohne, geschätzt mit Zuschlag."""
    job = job or {}
    mm, fach = float(job.get("print_height_mm") or 0.0), float(job.get("object_height_mm") or 0.0)
    return mm if mm and job.get("height_exact") else max(mm, fach)


def _needs_hand(job: dict) -> bool:
    return _print_height(job) > end_limit_mm(_farm.get("_cycle"))


class _FinishedByHand(_TakenByHand):
    """Der Druck ist fertig und wurde von Hand herausgenommen: kein Fehler, kein Fach."""


async def _hold_tall_print(job: dict) -> None:
    """Zu hoch für die Auswurfstellung: nichts fahren, warten, bis das Bett frei gemeldet ist."""
    text = (f"{_print_height(job):.0f} mm hoch, der Arm holt höchstens "
            f"{end_limit_mm(_farm.get('_cycle')):.0f} mm")
    while (_farm.get("bed") or "empty") != "empty":
        await _hold_until_resumed(text, f"✋ Printloom — Druck von Hand entnehmen\n{job.get('fileName', '')}\n{text}",
                                  cls="too_tall_end")


def _reference_lost(device) -> bool:
    """War der Drucker aus, während der Druck auf dem Bett steht? Dann weiß er nicht mehr, wo das
    Bett ist, und „Z200“ führe irgendwohin. Zwei Zeichen zusammen: Z meldet er nicht mehr als
    referenziert, und die Verbindung ist eine andere als beim Drucken. Nur eines davon wäre ein
    Fehlalarm (Motoren stromlos, kurzer Netzabriss)."""
    if printer_link.is_moonraker(device):
        return False
    flag = ((printer_link.last_status(device) or {}).get("print") or {}).get("home_flag")
    if not isinstance(flag, int) or isinstance(flag, bool) or flag & 4:
        return False
    seen = _farm.get("_z_homed_on")
    if seen is None:
        return flag != 0          # nie referenziert gesehen: 0 kann „meldet er nicht“ heißen
    return seen != bambu_manager.connection_no(device)


async def _hold_lost_reference(job: dict) -> None:
    """Referenzieren geht mit einem Druck auf dem Bett nicht: Jemand muss ihn herausnehmen."""
    _farm["_bed_off"] = True         # vor der nächsten Platte neu referenzieren
    while (_farm.get("bed") or "empty") != "empty":
        await _hold_until_resumed(
            "Der Drucker war aus und weiß nicht mehr, wo sein Bett steht — den Druck von Hand herausnehmen",
            f"✋ Printloom — Druck von Hand entnehmen\n{job.get('fileName', '')}\n"
            "Der Drucker war aus und weiß nicht mehr, wo sein Bett steht.", cls="bed_lost")


async def _bed_move_gate(step: dict, job: dict, device: Device, what: str) -> None:
    """Letzte Sperre vor jeder Bettfahrt: Liegt ein Druck auf dem Bett, der höher ist als
    das Ziel, drückte ihn die Fahrt in den Druckkopf. Liegt dort noch der Druck eines
    früheren Jobs, fährt das Bett gar nicht (G28 hebt es bis an die Düse)."""
    target = end_height.bed_target(step)
    if target is None and not end_height.homes_bed(step):
        return
    if (_farm.get("bed") or "empty") not in ("printing", "printed"):
        if await _foreign_print(device) is not False:
            await _printer_gate(device, what)          # fremd: bucht und hält an, unbekannt: wartet
        return
    if (_farm.get("_bed_load") or {}).get("job") not in (None, job.get("id")):
        await _printer_gate(device, what, need_bed_empty=True)
        return
    if target is None:
        return
    while not await _full_report(device):
        await _hold_until_resumed(
            f"{what}: {printer_guard.UNKNOWN} — Drucker prüfen, dann fortsetzen",
            f"⏸ Printloom — {what} angehalten\n{printer_guard.UNKNOWN}", cls="printer_busy")
        if (_farm.get("bed") or "empty") == "empty":
            raise _TakenByHand("Druck von Hand entnommen — nicht eingelagert")
    if _reference_lost(device):
        await _hold_lost_reference(job)
        raise _TakenByHand("Druck von Hand entnommen — nicht eingelagert")
    if _print_height(job) > min(target, end_limit_mm(_farm.get("_cycle"))):
        _log(f"🛑 {what}: {_print_height(job):.0f} mm hoher Druck auf dem Bett — keine Fahrt",
             en=f"🛑 {what}: a print {_print_height(job):.0f} mm tall is on the bed — no move")
        await _hold_tall_print(job)
        raise _TakenByHand("Druck von Hand entnommen — nicht eingelagert")


def _handover_steps(cycle: list) -> list:
    """Die Schritte, mit denen der Zyklus das Bett nach dem Druck auf Übergabehöhe bringt
    (samt Warten), bis zum Auswerfen. Leer = dieser Zyklus bewegt das Bett nicht."""
    steps = [s for s in cycle or [] if not s.get("disabled")]
    wait = next((i for i, s in enumerate(steps) if s.get("type") == "wait_print"), None)
    found = []
    for s in steps[wait + 1:] if wait is not None else []:
        if start_checks.step_op(s, _macro_kind) == "eject":
            break
        if end_height.bed_target(s) is not None:
            found.append({**s, "nowait": False, "prep": False, "parallel": False})
        elif found and s.get("type") in ("wait_bambu_idle", "delay"):
            found.append(s)              # G-code meldet kein Ende: die Wartezeit gehört dazu
    if any(s.get("type") == "gcode" for s in found):
        # … und hat der Zyklus keine, weil dort ein anderer Schritt genug Zeit lässt, dann diese.
        # Schon Gewartetes zählt mit.
        found.append({"type": "wait_bambu_idle", "label": "Bett auf Übergabehöhe", "seconds": 50})
    return found


async def _bed_to_handover(job: dict, device: Device) -> None:
    """Vor dem Einlegen (das Bett ist leer): Beim Start der Farm ist die Lage des Betts
    unbekannt, und nach einem Druck, den jemand von Hand herausgenommen hat, steht das Bett noch, wo der Druck endete. Der Arm legte die Platte
    daneben oder rammte das Bett."""
    if _farm.get("_door_shut"):
        # Der Teil des Zyklus, der die Tür nach dem Druck öffnet, ist dann entfallen. Mit einer
        # Platte am Greifer kann der Arm sie nicht öffnen.
        await _hold_until_resumed("Die Tür des Druckers ist laut Printloom zu",
                                  "⏸ Printloom — Tür des Druckers öffnen", cls="door_shut")
        _farm["_door_shut"] = False
        await _printer_gate(device, "Platte einlegen", need_bed_empty=True)
    if not _farm.get("_bed_off"):
        return
    steps = _handover_steps(_farm.get("_cycle"))
    if steps and not printer_link.is_moonraker(device) and not bed_check.homed(printer_link.last_status(device)):
        # Ohne Referenz führe „Z200“ irgendwohin (Drucker war aus, während jemand wartete).
        if steps[0].get("type") != "send_homing_file":
            steps = [{"type": "send_homing_file", "label": "Homing (G28+Z200)", "seconds": 180}, *steps]
    if steps:
        _log("↕ Bett auf Übergabehöhe fahren — seine Lage ist nicht bekannt",
             en="↕ Moving the bed to handover height — its position is not known")
    for s in steps:
        await _exec_step(s, job, device, False, 1, 0, [])
    if steps:
        _farm["_bed_off"] = False
        # Pause, Stopp und Druckerzustand noch einmal: Die Fahrt dauert bis zu einer Minute.
        await _printer_gate(device, "Platte einlegen", need_bed_empty=True)


async def _await_release() -> None:
    """Gerade entnommen: Die wenigen Sekunden, in denen das noch zurückgenommen werden kann,
    abwarten, bevor die Farm deswegen anhält oder einen Job zurückstellt."""
    while rack_store.holding() and not _farm.get("stopping"):
        await asyncio.sleep(0.5)
    if _farm.get("stopping"):       # sonst drehten die Tore ohne Pause und führen danach los
        raise RuntimeError("Gestoppt")


async def _assign_slot_while_printing(job: dict, height_mm: float) -> bool:
    """Fach schon im Druck reservieren. Ist er zu hoch, wird erst am Druckende angehalten:
    Vorher gibt es nichts, was jemand herausnehmen könnte. → False: noch kein Fach frei,
    später wieder versuchen. Gewartet wird hier nie: Bis v1.1.102 sah bei vollem Regal
    niemand mehr nach dem Druck."""
    if _needs_hand(job):
        _log("✋ Kein Fach reserviert — dieser Druck wird von Hand entnommen",
             en="✋ No slot reserved — this print is removed by hand")
        return True
    if _too_tall(height_mm, _rack_logic.real_height(job, height_mm)):
        _log(f"⚠ Objekt {height_mm:.0f}mm zu hoch für das Regal — Farm hält nach dem Druck an",
             en=f"⚠ Object {height_mm:.0f}mm too tall for the rack — the farm stops after the print")
        return True
    return await _assign_slot_for_height(job, height_mm, wait=False)


async def _assign_slot_for_height(job: dict, height_mm: float, wait: bool = True) -> bool:
    if not (height_mm and height_mm > 0):
        # Unbekannt ist nicht 0 mm: Ohne Höhe gäbe es ein Fach, das zu niedrig ist.
        raise RuntimeError("Höhe des Objekts unbekannt — kein Fach wählbar")
    while not _farm["stopping"]:
        held = rack_store.holding()     # vor dem Lesen: Läuft die Frist dazwischen ab, kein Halt
        data = _rack_data()
        if not data:
            # Bis v1.1.48 still zurück: Der Job behielt „1-0" und legte in Fach 0 ab.
            if _farm.get("paused"):        # _rack_data hat angehalten (Datei unlesbar)
                await _wait_while_paused()
                continue
            raise RuntimeError("Keine Regal-Daten — kein Fach zuweisbar")
        # Was maximal in EIN Regal passt (rack_logic.storable). Ohne diese Grenze
        # würde ein zu hohes Objekt endlos auf ein Fach warten, das es nie geben
        # kann („Regal voll", obwohl das Regal leer ist).
        real_mm = _rack_logic.real_height(job, height_mm)
        fit = _rack_logic.storable(height_mm, _planned(data), real_mm)
        rack_max = fit["max_height_mm"]
        if not fit["ok"]:
            _log(f"⚠ Objekt {height_mm:.0f}mm zu hoch (max {rack_max:.0f}mm/Rack) — Farm pausiert", en=f"⚠ Object {height_mm:.0f}mm too tall (max {rack_max:.0f}mm/rack) — farm paused")
            _halt("too_tall", f"{height_mm:.0f} mm ist zu hoch für das Regal", pause=True)
            await _wait_while_paused()
            if (_farm.get("bed") or "empty") == "empty":      # auf der Karte bestätigt
                raise RuntimeError("Druck von Hand entnommen — nicht eingelagert")
            continue

        try:
            new_slot = _find_slot_for_height(height_mm, exclude_job_id=job.get("id"), real_mm=real_mm)
        except _SlotLookupError as e:
            _log(f"🛑 {e} — Farm pausiert (Regal im Rack Manager prüfen)", en=f'🛑 "{e}" — farm paused (check the rack in the Rack Manager)')
            _halt("file_broken", f"{e} — Regal prüfen, dann fortsetzen", pause=True)
            await _wait_while_paused()
            continue
        if new_slot is None and held:
            # Das eben Entnommene ist gleich frei: weder Halt noch Strategie.
            if not wait:
                return False
            await _await_release()
            continue
        if new_slot is None:
            # Solange der Druck läuft, entscheidet die Strategie noch nichts: Bis zum Druckende
            # kann Platz sein, und ein aufgegebener Job ließe ihn unbeaufsichtigt weiterlaufen.
            action = _estrat("no_slot") if wait else "pause"
            if action == "stop":
                _log(f"⚠ Kein freies Fach für {height_mm:.0f}mm — Farm wird gestoppt (Strategie)", en=f"⚠ No free slot for {height_mm:.0f}mm — farm stops (strategy)")
                _halt("no_slot", stop=True)
                raise RuntimeError("Gestoppt")
            if action == "skip":
                _log(f"⚠ Kein freies Fach für {height_mm:.0f}mm — Job übersprungen (Strategie)", en=f"⚠ No free slot for {height_mm:.0f}mm — job skipped (strategy)")
                raise RuntimeError(f"Kein freies Fach für {height_mm:.0f}mm")
            # Standard: Regal voll → die fertige Platte WARTET IM DRUCKER, bis genug
            # zusammenhängende Fächer übereinander frei sind. Sobald Platz da ist,
            # geht es automatisch weiter — KEIN manuelles Fortsetzen nötig.
            boeden = fit["slots_needed"]
            # Für die Fehlerkarte: Sie sagt je Regal, was fehlt, und was hilft (_full_help).
            _farm["_no_slot_wait"] = {"job": job.get("id"), "height": height_mm, "real": real_mm}
            if not _farm.get("_no_slot_logged"):
                _log(f"📦 Regal voll — {height_mm:.0f}mm braucht {boeden} freie Fächer übereinander. "
                     f"Druck wartet im Drucker, bis Platz frei ist…", en=f"📦 Rack full — {height_mm:.0f}mm needs {boeden} free slots stacked. "
                     f"The print waits in the printer until there is space…")
                _farm["_no_slot_logged"] = True
            _halt("no_slot", f"Regal voll — {boeden} freie Fächer übereinander nötig "
                             f"({height_mm:.0f}mm). Platz schaffen — der Druck wartet im Drucker.")
            if not wait:
                return False
            # Pause respektieren, aber NICHT selbst pausieren (auto-weiter sobald Platz).
            while _farm["paused"] and not _farm["stopping"]:
                await asyncio.sleep(0.5)
            if _farm["stopping"]:
                raise RuntimeError("Gestoppt")
            await asyncio.sleep(5)
            continue

        # Reset old placeholder slot if GRAB_FROM_RACK wrongly set it to 'printing'
        old_slot = job.get("slot")
        if old_slot and old_slot != new_slot:
            try:
                if data.get("slots", {}).get(str(old_slot), {}).get("status") == "printing":
                    _rack_update(old_slot, "free")
                    _log(f"♻ Platzhalter-Fach {old_slot} freigegeben", en=f"♻ Placeholder slot {old_slot} released")
            except Exception:
                pass

        # Platz gefunden → falls zuvor „Regal voll" gewartet wurde, Banner aufräumen.
        if _farm.get("_no_slot_logged"):
            _farm.pop("_no_slot_logged", None)
            if _farm.get("error_class") == "no_slot":
                _clear_error()
            _log("✓ Platz im Regal frei geworden — fahre fort", en="✓ Space in the rack became free — continuing")

        # Reserve actual slot as 'printing' + store height for clearance blocking
        _rack_update(new_slot, "printing", job.get("fileName", ""), object_height_mm=height_mm)
        _set_job(job["id"], {"slot": new_slot, "object_height_mm": height_mm, "reserved_height_mm": height_mm})
        if _farm.get("current_job_id") == job.get("id"):
            _farm["_current_job_slot"] = new_slot
            _persist_state()
        boeden = _levels(data, new_slot, height_mm)
        _log(f"📏 Objekt {height_mm:.0f}mm → Fach {new_slot} reserviert ({boeden} {'Boden' if boeden == 1 else 'Böden'})", en=f"📏 Object {height_mm:.0f}mm → slot {new_slot} reserved ({boeden} {'level' if boeden == 1 else 'levels'})")
        return True
    raise RuntimeError("Gestoppt")


async def _notify(msg: str):
    """Web-Push an alle abonnierten Browser — erste Zeile = Titel, Rest = Text.

    Bis v1.1.34 ging dieselbe Meldung zusätzlich an Telegram, falls irgendwann einmal
    ein Bot eingerichtet worden war. Die Einstellung dafür war seit v0.5.4 aus der
    Oberfläche verschwunden — gesendet wurde trotzdem, unsichtbar und nicht
    abschaltbar. Das widersprach der Regel, dass Printloom nichts ungefragt nach
    außen schickt; Web-Push abonniert jeder Browser selbst. Nie blockierend."""
    try:
        from app.services import push
        lines = [ln for ln in msg.strip().split("\n") if ln.strip()]
        title = lines[0] if lines else "Printloom"
        body = "\n".join(lines[1:])
        await asyncio.get_running_loop().run_in_executor(
            None, lambda: push.send_to_all(title, body, "/"))
    except Exception:
        pass


async def _send_print_cmd(cmd: str):
    """Pause/Resume/Stop an den Drucker der Farm senden (best effort), damit die
    Farm-Bedienung ihn direkt mitsteuert. Über die persistente MQTT-Verbindung."""
    bid = _farm.get("bambu_id")
    if not bid:
        return
    db = SessionLocal()
    try:
        device = db.query(Device).filter(
            Device.id == bid, Device.device_type.in_(printer_link.FARM_PRINTER_TYPES)).first()
    finally:
        db.close()
    if not device:
        return
    if cmd not in ("pause", "resume", "stop"):
        return
    loop = asyncio.get_running_loop()
    try:
        ok = await loop.run_in_executor(printer_link.executor, printer_link.print_command, device, cmd)
        if ok:
            _log(f"⏯ Drucker: {cmd} gesendet", en=f"⏯ Printer: {cmd} sent")
            if cmd == "resume" and _notaus_aktiv():
                # Das Senden kann Sekunden dauern. Kam der Notaus dazwischen, hatte er seine
                # Pause schon geschickt, und „Fortsetzen" hob sie wieder auf.
                _log("🛑 Notaus während des Fortsetzens — Drucker wird wieder angehalten",
                     en="🛑 Emergency stop while resuming — the printer is paused again")
                await loop.run_in_executor(printer_link.executor, printer_link.print_command, device, "pause")
        else:
            _log(f"⚠ Drucker-{cmd}: keine Verbindung zum Drucker", en=f"⚠ Printer {cmd}: no connection to the printer")
    except Exception as e:
        _log(f"⚠ Drucker-{cmd} fehlgeschlagen: {e}", en=f'⚠ Printer {cmd} failed: "{e}"')


# ── Step implementations ─────────────────────────────────────
# ── Der OTTOeject ist EINE geteilte Ressource (Phase 4.6) ────────────────────
# Mehrere Drucker können gleichzeitig drucken — der Arm kann immer nur an EINER
# Station sein. Jede Bewegung läuft deshalb durch diese Sperre. Bei einem einzigen
# Drucker ändert das nichts (die Sperre ist nie umkämpft); bei zweien verhindert
# sie den Fall, der sonst sicher kommt: zwei Drucker werden gleichzeitig fertig,
# beide schicken den Arm los.
_arm_lock = asyncio.Lock()
_arm_holder: Optional[str] = None      # wer den Arm gerade hat (für die Anzeige)
_arm_waiting: list = []                # wer wartet (Reihenfolge = Warteschlange)


# Läuft gerade eine Arm-Fahrt der Arm-Kette einer ∥-Gruppe? Nur _run_group setzt das.
_arm_drive: contextvars.ContextVar = contextvars.ContextVar("arm_drive", default=None)
# Läuft dieser Schritt in einer ∥-Gruppe neben Arm-Schritten?
_beside_arm: contextvars.ContextVar = contextvars.ContextVar("beside_arm", default=False)


class arm_access:
    """`async with arm_access("printer-1", "Auswerfen"):` — belegt den Arm.

    Reentrant über eine Ebene hinaus wird bewusst NICHT unterstützt: verschachtelte
    Bewegungen gibt es nicht, und ein stiller Reentrant würde die Sperre wertlos
    machen."""

    def __init__(self, who: str = "", what: str = ""):
        self.who, self.what = who or "farm", what or ""

    async def __aenter__(self):
        global _arm_holder
        if _arm_lock.locked() and _arm_holder != self.who:
            _arm_waiting.append(self.who)
            _log(f"⏳ {self.who} wartet auf den OTTOeject (belegt von {_arm_holder})", en=f"⏳ {self.who} waits for the OTTOeject (held by {_arm_holder})")
        await _arm_lock.acquire()
        self._drive = _arm_drive.get()
        if self._drive is not None:
            self._drive["busy"] += 1          # ab hier gilt die Fahrt als begonnen
        if self.who in _arm_waiting:
            _arm_waiting.remove(self.who)
        _arm_holder = self.who
        return self

    async def __aexit__(self, *exc):
        global _arm_holder
        if self._drive is not None:
            self._drive["busy"] -= 1
        _arm_holder = None
        _arm_lock.release()
        return False


def arm_status() -> dict:
    return {"busy": _arm_lock.locked(), "holder": _arm_holder, "waiting": list(_arm_waiting)}


# Wartung (Update, Backup einspielen): sperrt Start, Stresstest und Handfahrten. Läuft
# von selbst ab: Bricht etwa der Windows-Installer ab, bliebe die Farm sonst bis zum
# nächsten Neustart gesperrt.
MAINTENANCE_MAX_S = 600


def set_maintenance(what: str) -> None:
    _farm["_maintenance"] = what
    _farm["_maintenance_until"] = _time.monotonic() + MAINTENANCE_MAX_S


def clear_maintenance() -> None:
    _farm.pop("_maintenance", None)
    _farm.pop("_maintenance_until", None)


def maintenance_reason() -> Optional[str]:
    what = _farm.get("_maintenance")
    if what and _time.monotonic() > _farm.get("_maintenance_until", 0.0):
        clear_maintenance()
        return None
    return what or None


BED_CHECK_BUSY = "Das Druckbett wird gerade geprüft — bitte warten"


def _bed_check_busy() -> bool:
    """`_bed_check` ist True, nach einem Abbruch die Zeit, zu der das Bett sicher steht."""
    v = _farm.get("_bed_check")
    return v is True or bool(v and _time.monotonic() < v)


def arm_moving() -> bool:
    """Fährt der Arm gerade, oder hält ein Ablauf zwischen zwei Fahrten womöglich eine Platte?
    Anders als motion_owner sagt eine laufende Farm, die nur auf den Drucker wartet, hier Nein."""
    from app.services import compact_dry_run
    return bool(_arm_lock.locked() or _stress_busy() or compact_dry_run.active()
                or _farm.get("_returning") or _bed_check_busy())


def motion_owner(include_paused: bool = False, ignore_farm: bool = False) -> Optional[str]:
    """Wer bewegt den Arm gerade? None = niemand, eine Handfahrt darf los.

    Bis v1.1.43 konnten Farm, Stresstest und Handfahrten (Joggen, G-code, Drucker-Tab)
    den Arm gleichzeitig ansteuern; Handfahrten gingen an arm_access vorbei. Eine
    PAUSIERTE Farm gibt den Arm für Handfahrten frei (dafür pausiert man), aber nicht
    den Drucker: Dort kann der Arm noch im Bauraum stehen (include_paused=True)."""
    if _farm.get("_returning"):
        return "Eine Platte wird gerade zurückgelegt — bitte warten"
    if _bed_check_busy():
        return BED_CHECK_BUSY
    if maintenance_reason():
        return f"{maintenance_reason()} — bitte warten"
    if _stress.get("running") or (_stress_task is not None and not _stress_task.done()):
        return "Stresstest läuft — erst stoppen"
    # Auch zwischen zwei Freigaben: Der Trockenlauf hält dann womöglich eine Platte.
    from app.services import compact_dry_run
    if compact_dry_run.active():
        return compact_dry_run.OWNER
    if ignore_farm:
        return None
    if _farm.get("running") and (include_paused or not _farm.get("paused")):
        return ("Auto Farm läuft — erst stoppen" if include_paused
                else "Auto Farm läuft — erst pausieren oder stoppen")
    if _arm_lock.locked():
        return f"OTTOeject fährt gerade ({_arm_holder or '?'})"
    return None


class _MoveTimeout(RuntimeError):
    """Eine OTTOeject-Bewegung hat nicht innerhalb des Zeitlimits geantwortet.
    Eigener Typ, damit die Fehlerstrategie „move_timeout" darauf reagieren kann —
    ein hängender Arm ist etwas anderes als ein abgelehnter Befehl."""


def _move_timeout() -> float:
    """Zeitlimit für EINE Bewegung (s). Ein Griff über mehrere Regale darf lange
    dauern, deshalb großzügig und einstellbar."""
    try:
        v = float(_farm.get("move_timeout_s")
                  or _read_config(SETTINGS_PATH, _DEFAULT_SETTINGS).get("move_timeout_s", 180))
    except (TypeError, ValueError):
        v = 180.0
    return max(30.0, min(900.0, v))


def _move_name(script: str) -> str:
    """Kurzname einer Fahrt für Meldungen: M117-Text, sonst die erste Befehlszeile."""
    lines = [line.strip() for line in script.split("\n") if line.strip()]
    for line in lines:
        if line.upper().startswith("M117 "):
            return line[5:].rstrip(" .…")[:60]
    moves = [line for line in lines if not line.upper().startswith(("G90", "M220", "M400"))]
    return (moves or lines or ["Bewegung"])[0][:60]


def _klipper_reason(status: int, body: str) -> str:
    """Ablehnung von Moonraker/Klipper als ein Satz. Moonraker antwortet mit
    {"error": {"code", "message"}}, message ist teils selbst wieder ein solches Objekt."""
    try:
        data = json.loads(body)
        error = data.get("error") if isinstance(data, dict) else None
        msg = (error.get("message") if isinstance(error, dict) else error) or ""
    except ValueError:
        msg = body
    msg = str(msg)
    inner = re.search(r"""['"]message['"]\s*:\s*(['"])(.*?)\1""", msg, re.S)
    msg = " ".join((inner.group(2) if inner else msg).replace("\\n", " ").split())
    if "shutdown" in msg.lower() or "emergency stop" in msg.lower():
        return "Klipper ist angehalten"
    if not msg or msg.startswith(("<", "{")):
        return f"OTTOeject nicht erreichbar (HTTP {status})"
    return msg[:160]


NO_HOMING_WITH_PLATE = "Nicht referenziert, und im Greifer hängt eine Platte — abnehmen, dann weiter"


def _carries_plate() -> bool:
    """Hängt laut Buchung eine Platte am Arm? Die Referenzfahrt führte dann mit ihr durch
    unbekanntes Gelände. Kurz vor Einlegen und Einlagern steht der Greifer schon auf
    „unknown"; was er davor hielt, steht in `_moving_plate` (_mark_in_motion)."""
    return ((_farm.get("arm") or {}).get("holding") in ("empty", "printed")
            or bool(_farm.get("_moving_plate")))


ARM_ACTIVE = "Auto Farm läuft — erst pausieren oder stoppen"


def need_arm_check() -> None:
    """Zuletzt fuhr ein anderes Printloom: Greifer, Bett und Regal sind nur noch gebucht, nicht
    gesehen. Gebucht wird nichts um; bis ein Mensch bestätigt (arm_checked), fährt nichts."""
    if _farm.get("arm_check"):
        return
    _farm["arm_check"] = True
    if _farm.get("recovery"):
        _farm["needs_home"] = True
        _patch_state(arm_check=True, needs_home=True)
    else:
        mark_position_unknown("Arm übernommen")
    _log("⚠ Ein anderes Printloom hat den Arm bewegt — Greifer, Druckbett und Regal ansehen und bestätigen",
         en="⚠ Another Printloom has moved the arm — check gripper, print bed and rack and confirm")


def arm_taken_over(stale: bool) -> None:
    """Der Arm wurde hierher geholt. `stale`: Zwischendurch ist eine andere Installation gefahren."""
    _log("✓ Dieses Printloom steuert jetzt den Arm", en="✓ This Printloom now controls the arm")
    if stale:
        need_arm_check()


async def arm_checked() -> None:
    """Ein Mensch bestätigt: Greifer leer, Bett und Regal wie eingetragen."""
    if _farm.get("running") and not _farm.get("paused"):
        raise HTTPException(409, ARM_ACTIVE)
    if _stress_busy() or _arm_lock.locked():
        raise HTTPException(409, "Der OTTOeject fährt gerade — einen Moment warten")
    base = _arm_base()
    if base:
        try:
            await arm_owner.confirm(base, bool(_farm.get("running")))
        except arm_owner.ArmOffline:
            # OTTOeject aus: Er fährt nicht, der Drucker soll aber nutzbar bleiben. Am Arm steht weiter,
            # dass zuletzt ein anderer fuhr; ist er wieder da, wird vor der nächsten Fahrt neu gefragt.
            logger.warning("Arm check confirmed locally only, Moonraker does not answer")
        except arm_owner.ArmRefused as e:
            raise HTTPException(e.status, str(e))
    _farm.pop("arm_check", None)
    holding, bed = (_farm.get("arm") or {}).get("holding", "none"), _farm.get("bed")
    _print_off_gripper(holding)
    if _farm.get("recovery"):
        _farm["arm"] = dict(_ARM_EMPTY)
        for key in ("_moving_plate", "_arm_was_empty", "_hand_plate"):
            _farm.pop(key, None)
        _farm["recovery"] = {**_farm["recovery"], "arm": dict(_ARM_EMPTY), "hand_plate": False}
        _patch_state(arm=dict(_ARM_EMPTY), hand_plate=False, arm_check=False)
    else:
        _set_arm("none")
    _note_plates_removed(holding, bed)
    if _farm.get("error_class") == "arm_unchecked":
        _farm["error_class"], _farm["error"] = "confirmed", None
    _log("✓ Bestätigt — Greifer leer, Druckbett und Regal wie eingetragen",
         en="✓ Confirmed — gripper empty, print bed and rack as entered")


def _arm_base() -> Optional[str]:
    db = SessionLocal()
    try:
        klipper = db.query(Device).filter(Device.device_type == PrinterType.KLIPPER).first()
    except SQLAlchemyError as e:
        # Kein Grund, die Farm zu beenden: Jede Sendestelle liest das Gerät selbst und prüft.
        logger.warning(f"Arm device not readable: {type(e).__name__}")
        return None
    else:
        # Ohne Port gibt es keine Adresse, an der etwas stehen könnte.
        port = getattr(klipper, "port", None)
        return f"http://{klipper.ip_address}:{port}" if port else None
    finally:
        db.close()


class _ArmHeld(BaseException):
    """Der Arm darf gerade nicht fahren, und die Farm läuft: nichts gesendet. Gehalten wird erst,
    nachdem die Buchungen zurückgenommen sind; danach läuft der ganze Schritt neu, mit allen
    Prüfungen und neu gebautem Skript. Bewusst keine Exception: Kein „except Exception“ (optionale
    Schritte, Vorstart, Fach sperren) darf sie als Fehlschlag oder Erfolg verbuchen."""

    def __init__(self, reason: str, cls: str):
        super().__init__(reason)
        self.cls = cls


class _ArmBlocked(arm_owner.ArmRefused):
    """Vor dem Senden aufgehalten, ohne dass der Arm einem anderen gehört (Beschleunigung,
    anderweitig belegt). Als Ablehnung behandelt: kein Fehlschlag, nichts „erledigt“."""

    def __init__(self, reason: str, cls: str, status: int = 409):
        super().__init__(reason)
        self.cls, self.status = cls, status


def _farm_drives() -> bool:
    return bool(_farm.get("running")) and not _farm.get("_returning")


def _arm_refusal(e: Exception) -> BaseException:
    """Was aus einer Ablehnung wird: in der laufenden Farm eine Haltepause."""
    if isinstance(e, arm_owner.ArmUnchecked):
        need_arm_check()
    if not _farm_drives() or str(e) == "Gestoppt":
        return e
    if _farm["stopping"]:
        return arm_owner.ArmRefused("Gestoppt")
    cls = (e.cls if isinstance(e, _ArmBlocked) else
           "arm_unreachable" if isinstance(e, arm_owner.ArmUnreachable) else
           "arm_unchecked" if isinstance(e, arm_owner.ArmUnchecked) else "arm_foreign")
    return _ArmHeld(str(e), cls)


async def _arm_gate(moves: bool = False) -> None:
    """Darf der Arm von hier fahren? Sendet und bucht nichts. Außerhalb der Farm: ArmRefused,
    in der Farm _ArmHeld. `moves`: Es folgt unmittelbar eine Fahrt, ohne Antwort fährt dann
    nichts. Sonst hält nur ein fremder oder ungeprüfter Arm an (auch der Drucker soll dann
    nichts bewegen)."""
    base = _arm_base()
    try:
        if _farm.get("arm_check"):
            raise arm_owner.ArmUnchecked(arm_owner.UNCHECKED)
        if base:
            await arm_owner.require(base, claim=moves, moves=moves, farm_running=_farm_drives())
    except arm_owner.ArmUnreachable as e:
        if not moves:
            _farm["_arm_read_after"] = _time.monotonic() + IDLE_UNREACHABLE_S
            return
        raise _arm_refusal(e) from e
    except arm_owner.ArmRefused as e:
        raise _arm_refusal(e) from e


async def assert_arm_not_foreign() -> None:
    """Vor Druck, Bettfahrt und Filamentwechsel von Hand: Steuert ein anderes Printloom den Arm,
    kann er im Drucker stehen, ohne dass es hier jemand weiß. Kommt keine Verbindung zustande
    (OTTOeject ausgeschaltet), entscheidet ein Mensch wie bisher selbst, eine KI darf es nicht."""
    if _farm.get("arm_check"):
        raise HTTPException(409, arm_owner.UNCHECKED)
    base = _arm_base()
    if not base:         # kein OTTOeject; ist die Datenbank nicht lesbar, sperrt danach _notaus_aktiv
        return
    try:
        await arm_owner.require(base)
    except arm_owner.ArmOffline as e:
        if mcp_access.is_acting():
            raise HTTPException(e.status, str(e))
    except arm_owner.ArmRefused as e:
        if isinstance(e, arm_owner.ArmUnchecked):
            need_arm_check()
        raise HTTPException(e.status, str(e))
    if _farm.get("arm_check"):              # während der Abfrage dazugekommen
        raise HTTPException(409, arm_owner.UNCHECKED)


# So lange liest die Farm im Leerlauf nach einem Ausfall nicht erneut.
IDLE_UNREACHABLE_S = 30.0


async def _idle_arm_gate() -> None:
    """Die Armsperre am Anfang der Job-Schleife. Sie läuft im Leerlauf alle zwei Sekunden."""
    if _farm.get("idle") and _time.monotonic() < _farm.get("_arm_read_after", 0.0):
        return
    await _redo(_arm_gate)


async def _arm_hold(held: _ArmHeld) -> None:
    if _farm["paused"] or held.cls == PAUSED:
        # Schon angehalten (von Hand, Kamera, Druckbett …): Dieser Grund bleibt auf der Karte.
        # Besteht das Hindernis am Arm danach noch, hält die Wiederholung mit ihrem eigenen Grund.
        await _sleep_while_paused()
        if _farm["stopping"]:
            raise RuntimeError("Gestoppt")
        return
    await _hold_until_resumed(str(held), f"⏸ Printloom — {held}", cls=held.cls)


async def _redo(action):
    """Eine Aktion ausführen; hält der Arm sie auf, warten und sie ganz wiederholen."""
    while True:
        try:
            return await action()
        except _ArmHeld as held:
            await _arm_hold(held)


_MARKED = ("arm", "bed", "_moving_plate", "_arm_was_empty", "_hand_plate", "_bed_load", "_bed_job")


def _undo_mark() -> None:
    """Es wurde nichts gesendet: die Fahrtmarke (_mark_in_motion) samt Buchungen zurücknehmen."""
    before = _farm.pop("_before_mark", None)
    if before is None:
        return
    for key in _MARKED:
        # Das Bett nur, wenn diese Fahrt es gebucht hat: In der ∥-Gruppe kann nebenher ein Druck
        # gestartet worden sein, der sonst vergessen wäre.
        if key in ("bed", "_bed_load", "_bed_job") and not (
                before.get("_sets_bed") and _farm.get("bed") == "plate"):
            continue
        if key in before:
            _farm[key] = before[key]
        else:
            _farm.pop(key, None)
    _persist_state()


class _NotHomed(RuntimeError):
    """Vor der Fahrt wäre eine Referenzfahrt nötig, die hier nicht sein darf.
    Gesendet wurde nichts."""


ARM_TAKEN = "Der OTTOeject wurde inzwischen anderweitig belegt — es wurde nichts gesendet"


def _recheck_before_send(name: str, owner: Optional[str], moves: int) -> None:
    """Nach dem Warten aufs Zurücksetzen der Beschleunigung: Gilt noch, was vorher geprüft
    war? Frische Datenbank-Sitzung, kein await bis zum Senden."""
    db = SessionLocal()
    try:
        _stop_on_emergency(name, db)
    finally:
        db.close()
    # Ohne die Farm selbst und ohne die Arm-Sperre: Beide hält der Aufrufer.
    if motion_owner(ignore_farm=True) not in (None, owner) or hand_moves() != moves:
        raise _ArmBlocked(ARM_TAKEN, "arm_busy")
    _check_restart()


# Eine noch laufende Fahrt ist nach Sekunden bis einer Minute durch: so lange warten, dann halten.
ACCEL_STILL_TRIES, ACCEL_STILL_PAUSE_S = 12, 2.0


PAUSED = "paused"                # keine Fehlerklasse: Die Farm steht schon, siehe _arm_hold


def _refuse_paused() -> None:
    """Während des Wartens angehalten: Dann steht vielleicht jemand am Arm. Nichts senden;
    der Schritt läuft nach dem Fortsetzen neu."""
    if _farm_drives() and _farm.get("paused"):
        raise _ArmBlocked(arm_accel.STILL_MOVING, PAUSED)


async def _restore_accel(url: str, estops: int, after_stop: bool) -> None:
    """Die liegengebliebene Beschleunigung vor einer Fahrt der Farm zurücksetzen. Gelingt das
    nicht, ist nichts gefahren: _ArmBlocked."""
    from app.routers import control as _control
    for left in range(ACCEL_STILL_TRIES - 1, -1, -1):
        try:
            return await arm_accel.restore(url)
        except arm_accel.StillMoving as e:
            if not left:
                raise _ArmBlocked(str(e), "arm_busy") from e
        except arm_accel.BrokenNote as e:
            raise _ArmBlocked(str(e), "arm_accel_broken", 502) from e
        except arm_accel.NotRestored as e:
            raise _ArmBlocked(str(e), "arm_accel", 502) from e
        await asyncio.sleep(ACCEL_STILL_PAUSE_S)
        if _control.estop_count() != estops or _notaus_silent() or (
                _farm.get("running") and _farm.get("stopping") and not after_stop):
            raise arm_owner.ArmRefused("Gestoppt")
        _check_restart()
        _refuse_paused()
        # Während des Wartens kann der Arm den Besitzer gewechselt haben.
        await arm_owner.require(url.rsplit("/printer/gcode/script", 1)[0], claim=True, moves=True,
                                farm_running=bool(_farm.get("running")))


def _stop_on_emergency(name: str, db) -> None:
    from app.routers import control as _control
    if _control.notaus_aktiv(db):
        _log(f"⛔ {name[:40]}: Notaus aktiv — keine Bewegung bis „Betrieb fortsetzen“", en=f'⛔ {name[:40]}: emergency stop active — no movement until "Resume operation"')
        raise RuntimeError("Gestoppt")


def _refuse_taken_store() -> None:
    """Unmittelbar vor dem Senden: Während der Prüfungen kann jemand pausiert, den Druck vom
    Greifer genommen und das bestätigt haben."""
    if (_farm.get("running") and _farm.get("_storing") and not _farm.get("_returning")
            and _farm.get("_print_taken") is not None
            and _farm["_print_taken"] == _farm.get("current_job_id")):
        raise _TakenByHand("Druck von Hand vom Greifer genommen — nicht eingelagert")


async def _do_macro(name: str, _recover: bool = True, _home: bool = True,
                    _time_factor: float = 1.0, _after_stop: bool = False):
    """`_after_stop`: in der gestoppten Farm trotzdem fahren (nur das Parken am Ende).
    `_home=False`: nie selbst referenzieren (der Aufrufer fährt das als eigene
    Fahrt). `_time_factor` streckt das Zeitlimit bei verringertem Tempo."""
    _check_restart()
    from app.routers import control as _control
    estops = _control.estop_count()
    name = "\n".join(name.splitlines())       # Zeilen wie in den Prüfungen (control.send_klipper_gcode)
    db = SessionLocal()
    try:
        klipper = db.query(Device).filter(Device.device_type == PrinterType.KLIPPER).first()
        if not klipper:
            raise RuntimeError("Klipper nicht konfiguriert")
        url = f"http://{klipper.ip_address}:{klipper.port}/printer/gcode/script"
        # Notaus-Sperre: Hier geht jede Bewegung der Farm, des Stresstests und der
        # Sequenzen durch. Bis v1.1.42 prüfte nur der manuelle Makro-Endpunkt die
        # Sperre; nach dem Notaus parkte die Farm im finally noch, der Stresstest
        # schloss die Tür. „Gestoppt" behandeln _exec_sequence und _run_farm schon als
        # Stopp, auch bei optionalen Schritten. Eine Quelle: control.notaus_aktiv.
        _stop_on_emergency(name, db)
    finally:
        db.close()

    # Vor allem anderen: Ein fremdes Printloom am Arm, dann wird auch nichts gebucht.
    await _arm_gate(moves=True)

    # Auch eine ausdrückliche Referenzfahrt (Sequenz, nach dem Leerlauf) nie mit Platte.
    if "OTTOEJECT_HOME" in name.upper() and _carries_plate():
        raise _NotHomed(NO_HOMING_WITH_PLATE)

    # Nach Notaus / hängender Bewegung ist die Ist-Position unbekannt. Dann VOR der
    # nächsten Bewegung referenzieren — sonst fährt der erste Move von einer falschen
    # Annahme aus los (Phase 3.7). Homing selbst räumt das Flag ab.
    if _farm.get("needs_home") and "OTTOEJECT_HOME" not in name.upper():
        if not _home:
            raise _NotHomed("Der OTTOeject ist nicht referenziert")
        if _carries_plate():
            raise _NotHomed(NO_HOMING_WITH_PLATE)
        _log("⌂ Position unbekannt (Notaus/Abbruch) — referenziere zuerst…", en="⌂ Position unknown (emergency stop/abort) — homing first…")
        _farm["needs_home"] = False
        try:
            await _do_macro("OTTOEJECT_HOME", _recover=False, _after_stop=_after_stop)
        except (_ArmHeld, arm_owner.ArmRefused, _TakenByHand, _RestartJob):
            _farm["needs_home"] = True      # nichts gefahren
            raise
        except Exception as e:
            _farm["needs_home"] = True
            raise RuntimeError(f"Referenzfahrt vor der Bewegung fehlgeschlagen: {e}")
        _persist_state()
        # Der Notaus kann während der Referenzfahrt gedrückt worden sein.
        db = SessionLocal()
        try:
            _stop_on_emergency(name, db)
        finally:
            db.close()

    # Geräte-Macros zählen Regal 1 = am Homing-Punkt (rechts), Printloom R1 = am
    # Drucker → RACK=-Nummern erst hier beim Senden spiegeln (mirror_rack_params).
    # Spiegeln (Geräte zählen Regal 1 am Homing-Punkt). Scheitert das, ginge das
    # ungespiegelte Macro ans falsche Regal (bis v1.1.48 still so) → anhalten.
    try:
        send = _motion.mirror_rack_params(name, rack_store.load().get("num_racks"))
    except storage.BrokenFile:
        raise
    except Exception as e:
        _log(f"⚠ RACK=-Spiegelung fehlgeschlagen ({e})", en=f'⚠ RACK= mirroring failed ("{e}")')
        raise RuntimeError(f"{name[:40]}: Regal-Zählung nicht spiegelbar ({e})") from e
    if send != name:
        _log(f"↔ Geräte-Zählung (Regal 1 = Homing rechts): {send}", en=f"↔ Device numbering (rack 1 = homing side right): {send}")

    # Absolute Positionierung erzwingen: Die Geräte-Macros (EJECT_FROM…/GRAB_FROM_RACK…)
    # setzen selbst KEIN G90 — steht der OTTOeject nach Homing/Jog relativ (G91), fahren
    # ihre internen G1-Moves als Offset ab Ist-Position → out of range / falsches Z.
    # G90 vor JEDEM Send (idempotent, kein Doppel-G90 wenn schon vorhanden).
    if not send.lstrip().upper().startswith("G90"):
        send = "G90\n" + send

    # M220 bleibt in Klipper stehen. App-G-code bringt seine Zeile mit; Geräte-Makros
    # liefen sonst nach „Auswerfen mit 300 %" mit 300 % weiter.
    if not any(line.lstrip().upper().startswith("M220") for line in send.split("\n")[:2]):
        head, _, rest = send.partition("\n")
        body = rest if head.strip().upper() == "G90" else send
        send = f"G90\n{_motion.speed_line(_load_farm_geometry())}\n{body}"

    # Moonraker antwortet erst, wenn die Bewegung DURCH ist. Bleibt sie hängen
    # (Riemen rutscht, Endschalter prellt, Klipper wartet auf etwas), lief die Farm
    # bisher in einen nackten httpx-Timeout und meldete „Network Error" — ohne den
    # Arm zu parken. Jetzt: klare Meldung, damit die Fehlerstrategie „move_timeout"
    # greifen kann (Phase 3.3).
    limit = _move_timeout() * _time_factor
    try:
        # Der Arm ist eine geteilte Ressource: nur EINE Bewegung zur Zeit, egal
        # wie viele Drucker laufen (Phase 4.6).
        async with arm_access(_farm.get("printer_module") or "farm", name[:40]):
            async def still_ours() -> None:
                await arm_owner.require(url.rsplit("/printer/gcode/script", 1)[0], claim=True, moves=True,
                                        farm_running=bool(_farm.get("running")))

            # Noch einmal: Während des Wartens auf den Arm kann er gewechselt haben.
            await still_ours()
            # Schnellere Armfahrten: eine liegengebliebene Beschleunigung zuerst zurück
            # (sonst keine Fahrt), nach jedem Ausgang dieser Fahrt wieder (arm_accel).
            waited = arm_accel.pending()
            if waited:
                owner, moves = motion_owner(ignore_farm=True), hand_moves()
                await _restore_accel(url, estops, _after_stop)
                await still_ours()
            try:
                async with httpx.AsyncClient(timeout=limit) as client:
                    # Ab hier kein await mehr bis zum Senden: Notaus oder Stopp während der
                    # Prüfungen oben gelten noch.
                    if _control.estop_count() != estops or (
                            _farm.get("running") and _farm.get("stopping") and not _after_stop):
                        raise arm_owner.ArmRefused("Gestoppt")
                    if waited:
                        _recheck_before_send(name, owner, moves)
                        _refuse_paused()
                    _refuse_taken_store()
                    send, note = arm_accel.prepare(send)
                    r = await client.post(url, json={"script": send})
                if r.status_code == 200:
                    arm_accel.done(note)
            finally:
                if arm_accel.pending() and not _notaus_silent():
                    await arm_accel.restore_quietly(url)
    except arm_owner.ArmRefused as e:
        raise _arm_refusal(e) from e
    except httpx.ReadTimeout:
        # Position unbekannt → vor der nächsten Bewegung referenzieren. Hier und nur
        # hier: Bis v1.1.45 setzte das nur die Farm-Schleife, ein Hänger im Vorstart
        # oder in einem optionalen Schritt ließ das Flag aus.
        _farm["needs_home"] = True
        _persist_state()
        logger.warning(f"OTTOeject move without answer, script:\n{send}")
        raise _MoveTimeout(f"{_move_name(name)}: keine Rückmeldung nach {int(limit)} s — Bewegung hängt")
    except httpx.HTTPError as e:
        logger.warning(f"OTTOeject not reachable ({e}), script:\n{send}")
        raise RuntimeError(f"{_move_name(name)}: OTTOeject nicht erreichbar ({type(e).__name__})")
    if r.status_code == 200:
        # Erst jetzt: Kam die Referenzfahrt nie an, ist die Position weiter unbekannt.
        if "OTTOEJECT_HOME" in name.upper():
            _farm["needs_home"] = _farm["hand_moved"] = False
        return

    body = r.text or ""
    # OTTOeject-Steppermotoren schalten nach Leerlauf (Klipper idle_timeout, Standard
    # 10 Min) ab und verlieren dabei das Homing. Der nächste Bewegungsbefehl — z. B.
    # GRAB_FROM_RACK beim ersten Job nach einer Wartephase (leere Warteschlange,
    # Magazin-Auffüllen, Regal voll) — wird dann mit „Must home axis first" abgelehnt.
    # In dem Fall einmal automatisch homen und den Befehl wiederholen → selbstheilend,
    # kein abgebrochener Job. (OTTOEJECT_HOME selbst niemals rekursiv wiederholen.)
    if (_recover and "must home axis first" in body.lower()
            and "OTTOEJECT_HOME" not in name.upper()):
        if _carries_plate():
            _farm["needs_home"] = True
            _persist_state()
            raise _NotHomed(NO_HOMING_WITH_PLATE)
        _log("⚠ OTTOeject war nicht referenziert (Motoren nach Leerlauf aus) — homen und erneut versuchen…", en="⚠ OTTOeject was not homed (motors off after idle) — homing and retrying…")
        await _do_macro("OTTOEJECT_HOME", _recover=False, _after_stop=_after_stop)
        await _do_macro(name, _recover=False, _after_stop=_after_stop)
        return
    # Das ganze Skript nur ins Support-Log; die Meldung bleibt eine Zeile.
    logger.warning(f"OTTOeject move rejected (HTTP {r.status_code}): {body[:2000]}\nscript:\n{send}")
    raise RuntimeError(f"{_move_name(name)} fehlgeschlagen: {_klipper_reason(r.status_code, body)}")


async def _do_bambu_gcode(gcode: str, device: Device):
    _assert_may_command_printer("Drucker-G-code")
    loop = asyncio.get_running_loop()
    # Bambu: über die persistente Verbindung; U1: Moonraker, kehrt nach der Ausführung zurück.
    sent = await loop.run_in_executor(printer_link.executor, printer_link.send_gcode, device, gcode)
    await asyncio.sleep(1)
    if not sent:
        raise RuntimeError(f"GCode fehlgeschlagen: {gcode[:40]}")


def _job_manual_map(job: dict) -> str:
    """Manuelle AMS-Zuordnung eines Jobs: zuerst der Job selbst, sonst die pro Datei
    im Browser gespeicherte Zuordnung."""
    return (job.get("amsMap") or "").strip() or ams_match.file_map(job.get("fileId"))


# Wartezeit vor dem 2. und 3. Versuch, eine Datei zum Drucker zu übertragen.
SEND_WAITS_S = (10.0, 30.0)


class _SendFailed(RuntimeError):
    """Übertragung oder Startbefehl kam beim Drucker nicht an; gedruckt wird nichts."""


class _StartUnconfirmed(_SendFailed):
    """Der Startbefehl ging raus, die Bestätigung fehlt: Der Druck kann trotzdem laufen."""

    def __init__(self, name: str):
        super().__init__("Druckstart kam beim Drucker nicht an")
        self.name = name


async def _with_send_retries(attempt, before_resume=None):
    """Einen Sendeversuch wiederholen. Bis v1.1.102 beendete ein einziger Netzfehler den Job,
    während seine leere Platte schon im Drucker lag; der nächste Job blieb daran hängen.
    Scheitern alle Versuche, wartet die Farm: Danach geht es mit derselben Platte weiter."""
    while True:
        for wait in (*SEND_WAITS_S, None):
            try:
                return await attempt()
            except _SendFailed as e:
                reason = str(e)
            if wait is None:
                break
            _log(f"⚠ {reason} — neuer Versuch in {wait:.0f} s", en=f'⚠ "{reason}" — trying again in {wait:.0f} s')
            for _ in range(int(wait * 2)):
                if _farm["stopping"]:
                    break
                await asyncio.sleep(0.5)
            await _sleep_while_paused()
            if _farm["stopping"]:
                raise RuntimeError("Gestoppt")
        if _estrat("connection_lost") == "stop" and _farm.get("running"):
            _halt("send_failed", reason, stop=True)
            await _notify(f"🛑 Printloom — Datei nicht übertragen, Farm gestoppt\n{reason}")
            raise RuntimeError("Gestoppt")
        await _hold_until_resumed(reason, f"⏸ Printloom — Datei nicht übertragen\n{reason}",
                                  cls="send_failed")
        if before_resume is not None:
            await before_resume()


async def _started_anyway(device, name: str) -> bool:
    """Der Startbefehl wurde nicht bestätigt: Druckt der Drucker die Datei trotzdem? Dann
    darf sie nicht ein zweites Mal gesendet werden."""
    loop = asyncio.get_running_loop()
    state = await loop.run_in_executor(printer_link.executor, printer_guard.live_state, device)
    p = (printer_link.last_status(device) or {}).get("print") or {}
    return state in printer_guard.BUSY_STATES and p.get("subtask_name") == name


async def _start_outcome(device, name: str, before: Optional[list] = None) -> Optional[bool]:
    """Was wurde aus einem unbestätigten Start? True = begonnen (auch schon beendet), False =
    nachweislich nicht, None = der Drucker antwortet nicht. Unklar gilt als begonnen: Dann fragt
    _wait_print nach („Start nicht gesehen“), statt auf einen fertigen Druck zu drucken.

    before: Kennung des letzten Drucks von vor dem Senden (bed_check.run_id)."""
    loop = asyncio.get_running_loop()
    # Nach einem Abriss mischt schon das erste kleine Telegramm frische Werte in den alten
    # Stand. Erst ein ganzer Bericht sagt, welche Datei der Drucker jetzt meldet.
    if not printer_link.is_moonraker(device) and not await loop.run_in_executor(
            bambu_manager.executor, bambu_manager.fresh_report, device):
        return None
    # Nur ein Status von NACH dem Startbefehl zählt; seither sind mindestens 10 s vergangen.
    state = await loop.run_in_executor(
        printer_link.executor, lambda: printer_guard.live_state(device, max_age_s=5.0))
    if not state:
        return None
    status = printer_link.last_status(device) or {}
    p = status.get("print") or {}
    if p.get("subtask_name") != name:
        return False
    if state in printer_guard.BUSY_STATES:
        return True
    # Derselbe Dateiname, fertig oder gescheitert: Nur wenn der Drucker noch genau den Lauf von
    # vor dem Senden meldet, ist nichts gestartet. Die Uhr des Druckers zählt hier nicht, sie
    # geht ohne Internet oft falsch.
    return before is None or bed_check.run_id(device.id, status) != before


async def _do_send_file(job: dict, device: Device, use_ams: bool, book_bed: bool = True,
                        check_filament: bool = False):
    """Druckdatei des Jobs senden und starten, bei Netzfehlern mit Wiederholung."""
    (_farm.get("_error_photos") or {}).pop(job.get("id"), None)     # neuer Versuch, neues Foto
    unsure: dict = {}             # {"name", "bed", "before"}: Der letzte Start blieb ohne Bestätigung
    recheck = check_filament

    async def attempt():
        nonlocal recheck
        if unsure:
            began = await _start_outcome(device, unsure["name"], unsure["before"])
            if began is None:
                raise _StartUnconfirmed(unsure["name"])
            if began:
                _log("✓ Der Druck wurde doch gestartet", en="✓ The print did start after all")
                return
            _set_bed(unsure["bed"])
            unsure.clear()
        if recheck:
            # Während der Pause kann jemand eine Spule getauscht haben. Ein Drucker, der nicht
            # antwortet, hat aber kein falsches Filament: Das bleibt ein Netzfehler.
            if not await asyncio.get_running_loop().run_in_executor(
                    printer_link.executor, printer_guard.live_state, device):
                raise _SendFailed("Drucker nicht erreichbar")
            await _ensure_ams_ready(job, device, use_ams)
            recheck = False
        before = bed_check.run_id(device.id, printer_link.last_status(device))
        try:
            await _send_file_once(job, device, use_ams, book_bed)
        except _StartUnconfirmed as e:
            if book_bed:
                unsure.update(name=e.name, bed=_farm.get("bed") or "empty", before=before)
                _book_print(job)
            raise

    async def resumed():
        nonlocal recheck
        recheck = book_bed
    await _with_send_retries(attempt, resumed)


async def _send_file_once(job: dict, device: Device, use_ams: bool, book_bed: bool = True):
    """Druckdatei des Jobs hochladen und starten. AMS-Zuordnung: manuell (Job/Datei)
    oder Live-Abgleich; ob überhaupt gedruckt werden DARF, hat _ensure_ams_ready
    vorher geprüft."""
    loop = asyncio.get_running_loop()
    db = SessionLocal()
    try:
        file = db.query(UploadedFile).filter(UploadedFile.id == job["fileId"]).first()
    finally:
        db.close()
    if not file:
        raise RuntimeError(f"Datei {job['fileId']} nicht gefunden")
    if printer_link.is_moonraker(device):
        await _do_send_file_moonraker(job, device, file, book_bed)
        return

    print_name = print_file.make_print_name(file.original_filename, file.file_type)
    if not await loop.run_in_executor(bambu_manager.executor, bambu_manager.ensure, device):
        raise _SendFailed("Drucker nicht erreichbar")
    # Nie eine Datei in einen laufenden Druck starten. FAILED gilt als frei, der
    # Wiederholungs-Versuch nach einem Druckfehler geht also durch.
    await _printer_gate(device, "Datei senden")

    ams_mapping: list = []
    ams_map_str = _job_manual_map(job)   # Job-Map oder pro-Datei im Browser gewählt
    if not use_ams:
        _log("AMS deaktiviert", en="AMS disabled")
    elif ams_map_str:
        ams_mapping = ams_match.parse_manual(ams_map_str)
        if ams_mapping:
            _log(f"AMS-Mapping: {ams_mapping} (manuell)", en=f"AMS mapping: {ams_mapping} (manual)")
        else:
            _log(f"⚠ AMS-Mapping '{ams_map_str}' ungültig — Auto-Matching", en=f"⚠ AMS mapping '{ams_map_str}' invalid — auto matching")
    if use_ams and not ams_mapping:
        _log("AMS-Status abfragen…", en="Reading AMS status…")
        ams_raw = await bambu_manager.fresh_ams(device)
        fil_types, fil_colors = await loop.run_in_executor(
            None, print_file.read_filament_info, file.file_path, file.file_type, job.get("plate"))
        _log(f"Filamente in Datei: {list(zip(fil_types, fil_colors))}", en=f"Filaments in file: {list(zip(fil_types, fil_colors))}")
        if ams_raw.get("ams"):
            ams_mapping = ams_match.match_live(fil_types, fil_colors, ams_raw)
            _log(f"AMS-Match (Live): {ams_mapping}", en=f"AMS match (live): {ams_mapping}")
        else:
            _log("⚠ Kein Live-AMS — Fallback aus Datei", en="⚠ No live AMS — fallback from file")
            ams_mapping = await loop.run_in_executor(
                None, print_file.file_ams_mapping, file.file_path, file.file_type, None)
            _log(f"AMS-Mapping (Datei): {ams_mapping}", en=f"AMS mapping (file): {ams_mapping}")

    if use_ams and ams_mapping:
        # Auf Slicer-Slot-Positionen heben: druckt die Datei z. B. nur mit
        # Filament 3, erwartet der Drucker [-1, -1, Fach]. No-op bei Filamenten 1..n.
        expanded = await loop.run_in_executor(
            None, ams_match.expand_to_slots, ams_mapping, file.file_path, file.file_type, job.get("plate"))
        if expanded != ams_mapping:
            _log(f"AMS-Mapping auf Slicer-Slots gehoben (unbenutzte = -1): {expanded}", en=f"AMS mapping lifted to slicer slots (unused = -1): {expanded}")
            ams_mapping = expanded

    # Multi-Plate: gewählte Platte als Einzel-Platten-.3mf — der Drucker parst sonst
    # das GESAMTE Projekt und hängt minutenlang in „Vorbereitung 100 %".
    upload_path, repack_tmp, plate_param, note = await loop.run_in_executor(
        None, print_file.upload_plan, file.file_path, file.file_type, job.get("plate"))
    if note:
        note_en = getattr(note, "en", note)
        _log(("📦 " if repack_tmp else "⚠ ") + note, en=("📦 " if repack_tmp else "⚠ ") + note_en)

    ftp = BambuFTP(device.ip_address, device.access_code)
    try:
        up = await loop.run_in_executor(bambu_manager.executor, ftp.upload_file, upload_path, print_name)
    finally:
        if repack_tmp:
            try:
                os.remove(repack_tmp)
            except OSError:
                pass
    if not up:
        raise _SendFailed("Übertragung zum Drucker fehlgeschlagen")
    _log(f"Plate-GCode: {plate_param or 'n/a'}", en=f"Plate G-code: {plate_param or 'n/a'}")

    height = await loop.run_in_executor(None, bed_check.file_height, file.file_path, file.file_type, job.get("plate"))
    await asyncio.sleep(5)
    # Kam während des Uploads Stopp oder Notaus, geht kein Druckstart mehr raus.
    await _arm_gate()        # während Upload und Haltepausen kann ein anderes Printloom den Arm geholt haben
    _assert_may_command_printer("Druck starten")
    if book_bed:
        _note_sent_print(job, device, print_name, height)
    else:
        _farm.setdefault("_own_files", []).append(print_name)
    ok = await loop.run_in_executor(
        bambu_manager.executor,
        lambda: bambu_manager.start_print(device, print_name, use_ams=use_ams,
                                          ams_mapping=ams_mapping, plate_param=plate_param))
    await asyncio.sleep(2)
    if not ok and not await _started_anyway(device, print_name):
        raise _StartUnconfirmed(print_name)
    # Ab jetzt liegt ein Druck auf dem Bett (bis v1.1.54 nie gebucht: Hinweise nach
    # Skip oder Neustart sagten „leere Platte", obwohl ein Druck darauf lag).
    if book_bed:
        _book_print(job)
    _log(f"'{file.original_filename}' gestartet (AMS: {ams_mapping})", en=f"'{file.original_filename}' started (AMS: {ams_mapping})")


def moon_file_problem(device, path: str, file_type: str, plate=None) -> Optional[str]:
    """Kann ein Moonraker-Drucker (Snapmaker U1) diese Datei drucken? None = ja, sonst
    der Grund. Synchron (liest die Datei) — aus async-Code im Executor aufrufen.

    Geprüft wird zweierlei: Es gibt G-code (eine .3mf nur mit geslicter Platte), und er
    ist für DIESES Modell gesliced. Ein G-code für den Bambu bringt anderen Start-Code,
    eine andere Bettgröße und keine Kopfwechsel mit; den druckt Printloom auf dem U1 nicht."""
    ft = (file_type or "").lower()
    if ft not in (".gcode", ".3mf"):
        return moonraker_printer.ONLY_GCODE
    if ft == ".3mf":
        try:
            import zipfile
            with zipfile.ZipFile(path) as zf:
                if not print_file.first_gcode(zf.namelist(), plate):
                    return print_file.NO_GCODE_IN_3MF
        except (OSError, zipfile.BadZipFile) as e:
            return f"Datei nicht lesbar ({e})"
    return printer_models.sliced_for_problem(getattr(device, "model", None),
                                             print_file.sliced_for(path, ft, plate))


async def _do_send_file_moonraker(job: dict, device: Device, file, book_bed: bool = True):
    """Druckdatei an einen Drucker mit Moonraker (Snapmaker U1): G-code hochladen und
    starten. Ein AMS-Mapping gibt es dort nicht — der G-code ruft seine Köpfe selbst
    auf; ob das Filament passt, hat _ensure_tools_ready vorher geprüft."""
    loop = asyncio.get_running_loop()
    # Nie eine Datei in einen laufenden Druck starten (wie beim Bambu).
    await _printer_gate(device, "Datei senden")
    problem = await loop.run_in_executor(None, moon_file_problem, device, file.file_path,
                                         file.file_type, job.get("plate"))
    if problem:
        raise RuntimeError(problem)
    try:
        path, tmp = await loop.run_in_executor(None, print_file.gcode_for_moonraker,
                                               file.file_path, file.file_type, job.get("plate"))
    except ValueError as e:
        raise RuntimeError(str(e))
    name = print_file.moon_print_name(file.original_filename)
    try:
        remote = await moonraker_printer.upload(device, path, name)
    except (httpx.HTTPError, PermissionError, OSError) as e:
        logger.warning(f"Upload to the printer failed ({type(e).__name__}: {e})")
        raise _SendFailed("Übertragung zum Drucker fehlgeschlagen")
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except OSError as e:
                logger.warning(f"Temp G-code {tmp} not deleted: {e}")
    if tmp:
        _log(f"📦 G-code aus der .3mf ausgepackt (Platte {job.get('plate') or 'erste'})", en=f"📦 G-code unpacked from the .3mf (plate {job.get('plate') or 'first'})")
    # Kam während des Uploads Stopp oder Notaus, geht kein Druckstart mehr raus.
    await _arm_gate()        # während Upload und Haltepausen kann ein anderes Printloom den Arm geholt haben
    _assert_may_command_printer("Druck starten")
    if book_bed:
        _note_sent_print(job, device, remote)
    else:
        _farm.setdefault("_own_files", []).append(remote)
    try:
        await moonraker_printer.start_print(device, remote)
    except (httpx.HTTPError, PermissionError) as e:
        logger.warning(f"Print start not confirmed ({type(e).__name__}: {e})")
        if not await _started_anyway(device, remote):
            raise _StartUnconfirmed(remote)
    if book_bed:
        _book_print(job)
    _log(f"'{file.original_filename}' gestartet (auf dem Drucker: {remote})", en=f"'{file.original_filename}' started (on the printer: {remote})")


def _stack_vars_lazy(value) -> tuple:
    """Quelle der leeren Platte, aber nur Pflicht, wo ein Schritt sie wirklich nennt
    ({stack_rack}/{stack_slot}). Greifen holt sie ohnehin frisch über das Magazin-Tor.
    So hält ein fehlender Regal-Stand nur die Schritte an, die ihn brauchen."""
    try:
        return _stack_vars()
    except RuntimeError:
        if "{stack_" in str(value or ""):
            raise
        return "", ""


def _subst(value, rack_num: str, slot_num: str, stack_rack: str, stack_slot: str) -> str:
    """Platzhalter eines Schritts füllen: {rack}/{slot} = Ziel-Fach des Jobs,
    {stack_rack}/{stack_slot} = Quelle der nächsten leeren Platte."""
    return (str(value or "").replace("{rack}", rack_num).replace("{slot}", slot_num)
            .replace("{stack_rack}", stack_rack).replace("{stack_slot}", stack_slot))


def _slot_vars(slot: str) -> tuple[str, str]:
    """Parse 'rack-slot' composite ID into (rack_num, slot_num) strings."""
    parts = str(slot).split("-")
    return (parts[0], parts[1]) if len(parts) == 2 else ("1", str(slot))


def _stack_vars(d: Optional[dict] = None) -> tuple[str, str]:
    """Return (stack_rack, stack_slot) — Quelle der nächsten LEEREN Platte.

    Mit Magazin: erstes Regal mit Bestand > 0, Fach = Magazin-Fach (z. B. 7).
    Ohne Magazin: erstes Regal mit Bestand > 0, Fach = Bestand (oberste noch
    belegte Position) — siehe _plate_source. Alle leer → R1 als neutraler
    Fallback (vorher das LETZTE Regal: ein vor der Leer-Pause aufgelöster Griff
    fuhr dann nach dem Auffüllen zu R3, obwohl nur R1 Platten hatte)."""
    try:
        d = _rack_data() if d is None else d
        if d:
            # Sobald es einen Bestand gibt — Zähler ODER markierte Fächer — entscheidet
            # die Platten-Quelle. Nur ohne beides bleibt der alte feste stack_slot.
            if d.get("magazine_counts") or _rack_logic.uses_marks(d):
                rack, slot, _ = _plate_source(d)
                return str(rack), str(slot)
            mag_slot = str(_magazine_slot_cfg(d) or 1)
            return str(d.get("stack_rack", "1")), str(d.get("stack_slot", mag_slot))
    except (TypeError, ValueError, KeyError, AttributeError) as e:
        _log(f"⚠ Quelle der leeren Platte nicht bestimmbar: {e}", en=f'⚠ Source of the empty plate not determinable: "{e}"')
        raise RuntimeError(f"Quelle der leeren Platte nicht bestimmbar ({e})") from e
    # Bis v1.1.48 hier still „Regal 1, Fach 7": ein Griff an eine geratene Stelle.
    raise RuntimeError("Keine Regal-Daten — Quelle der leeren Platte unbekannt")


# Wie lange ein Tor wartet, bevor es die Farm pausiert: Nach einer Bett-Fahrt per
# G-code oder am Ende der Homing-Datei meldet der Drucker kurz noch „RUNNING".
GATE_GRACE_S = 60.0


async def _hold_until_resumed(error: str, push: str, *, cls: str) -> None:
    """Farm pausieren, Grund anzeigen, einmal Push, auf „Fortsetzen" warten.
    Außerhalb der Farm (Stresstest) gibt es kein „Fortsetzen": dann Fehler statt
    Pause (bis v1.1.54 wartete der Stresstest dort endlos, und alle Handfahrten
    blieben gesperrt)."""
    if not _farm.get("running"):
        raise RuntimeError(error)
    _halt(cls, error, pause=True)
    _log(f"⏸ {error}", en=f'⏸ Paused: "{error}"')
    _persist_state()
    await _notify(push + _handgriff(cls))
    while _farm["paused"] and not _farm["stopping"]:
        await asyncio.sleep(0.5)
    if _farm["stopping"]:
        raise RuntimeError("Gestoppt")
    _clear_error()


NO_RUN = "none"                  # der Drucker antwortet, nennt aber keinen letzten Druck


def _current_run(device):
    """Kennung des letzten Drucks, NO_RUN oder None (Stand des Druckers nicht sicher bekannt)."""
    if printer_link.is_moonraker(device):
        m = (printer_link.last_status(device) or {}).get("moonraker")
        if not isinstance(m, dict):
            return None
        return [device.id, m["subtask_name"], m.get("total_seconds")] if m.get("subtask_name") else NO_RUN
    if not bambu_manager.steady(device):
        return None
    return bed_check.run_id(device.id, printer_link.last_status(device)) or NO_RUN


def _note_run() -> None:
    """Den letzten Druck des Druckers als bekannt merken: Er ist von der Farm, oder jemand hat
    das Druckbett danach als leer bestätigt."""
    device = _farm.get("_run_device")
    if device is None or not _farm.get("running"):
        return
    run = _current_run(device)
    if run is not None:           # sonst gilt der vorige weiter: lieber einmal zu viel nachfragen
        _farm["_known_run"] = (run, bambu_manager.connection_no(device))
        # Ab jetzt ist dieser Druck an seiner Startzeit bekannt. Dieselbe Datei, später noch
        # einmal am Display gestartet, ist ein fremder Druck.
        if run != NO_RUN and run[1] in (_farm.get("_own_files") or ()):
            _farm["_own_files"].remove(run[1])


async def _full_report(device) -> bool:
    """Stand des Druckers von jetzt. Nach einem Abriss mischt das erste kleine Telegramm neue
    Werte in den alten Stand; erst ein ganzer Bericht zählt."""
    loop = asyncio.get_running_loop()
    if printer_link.is_moonraker(device):
        return bool(await loop.run_in_executor(printer_link.executor, printer_guard.live_state, device))
    for _ in range(3):
        if await loop.run_in_executor(bambu_manager.executor, bambu_manager.fresh_report, device):
            return True
        await asyncio.sleep(3)
    return False


async def _foreign_print(device) -> Optional[bool]:
    """Hat inzwischen jemand am Gerät oder aus dem Slicer gedruckt? Das bucht niemand, und der
    Arm legte die nächste Platte auf diesen Druck (bis v1.1.102). None: nicht feststellbar."""
    known = _farm.get("_known_run")
    if not _farm.get("running") or known is None:      # kein Farmlauf
        return False
    if not await _full_report(device):
        return None
    run, conn = _current_run(device), bambu_manager.connection_no(device)
    if run is None:
        return None
    before, before_conn = known
    # Nennt der Drucker keinen Druck mehr, beweist das nur nach einem Neustart nichts. Beim U1
    # ist ein Neustart nicht zu erkennen, dort wird gefragt.
    same = run == before or (run == NO_RUN and conn == before_conn and not printer_link.is_moonraker(device))
    if same or (run != NO_RUN and run[1] in (HOMING_NAME, *(_farm.get("_own_files") or ()))):
        _farm["_known_run"] = (run, conn)
        return False
    return True


def _book_foreign_print() -> None:
    _log("⚠ Am Drucker lief inzwischen vielleicht ein Druck, den Printloom nicht gestartet hat — das "
         "Druckbett gilt als belegt", en="⚠ Meanwhile the printer may have run a print that Printloom did "
                                         "not start — the print bed counts as occupied")
    _farm["_bed_load"] = _farm["_bed_job"] = None
    _farm["bed_print"] = _unknown_print(_farm.get("bambu_id"))
    _farm["_bed_off"] = True             # dieser Druck hat das Bett bewegt
    _set_bed("printed")


async def _printer_gate(device, what: str, need_bed_empty: bool = False) -> None:
    """Bevor der Arm in den Drucker fährt oder eine Datei startet: Drucker frisch
    gefragt frei (printer_guard) und, beim Einlegen, das Druckbett leer.

    Bis v1.1.44 fuhr die Farm blind: nach „Verbindung verloren → überspringen" in
    den laufenden Druck, nach einem übersprungenen Job mit der neuen Platte auf die
    alte. Jetzt pausiert sie und sagt, warum. War nur der Bett-Merker der Grund, gilt
    das Bett nach dem Fortsetzen als leer (der Nutzer wurde ausdrücklich gefragt).

    Ein fremder Druck zählt vor JEDER Aktion, nicht nur beim Einlegen: Das Homing hebt das Bett
    bis an die Düse, und auf die schon eingelegte Platte druckte der Job obendrauf. Lag eine
    Platte im Drucker, geht sie mit dem fremden Druck heraus, der Job beginnt neu."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + GATE_GRACE_S
    plate_gone = False
    while True:
        if _farm["stopping"]:
            raise RuntimeError("Gestoppt")
        state = await loop.run_in_executor(printer_link.executor, printer_guard.live_state, device)
        busy = printer_guard.busy_reason(state)
        bed = _farm.get("bed") or "empty"
        bed_busy = need_bed_empty and bed != "empty"
        if not busy and not bed_busy and bed in ("empty", "plate"):
            foreign = await _foreign_print(device)
            if foreign is None:
                busy = printer_guard.UNKNOWN
            elif foreign:
                plate_gone = plate_gone or bed == "plate"      # beim zweiten Halt ist es schon „empty“
                _book_foreign_print()
                bed = "printed"
                bed_busy = need_bed_empty = True
        if not busy and not bed_busy:
            # Hat der Nutzer während der Wartezeit pausiert, erst seine Pause abwarten.
            if _farm.get("paused") and _farm.get("running"):
                await _wait_while_paused()
                continue
            if plate_gone:
                raise _RestartJob("Platte von Hand entnommen — der Job beginnt neu")
            return
        if busy and not bed_busy and loop.time() < deadline:
            await asyncio.sleep(3)
            continue
        gruende = [g for g in (busy, bed_busy and f"auf dem Druckbett liegt laut Printloom noch "
                                                 f"{_BED_TEXT.get(bed, bed)}") if g]
        grund = "; ".join(gruende)
        await _hold_until_resumed(
            f"{what}: {grund} — Drucker prüfen bzw. Platte entnehmen, dann fortsetzen",
            f"⏸ Printloom — {what} angehalten\n{grund}",
            cls="bed_unknown" if bed_busy else "printer_busy")
        # Nur wenn der Merker der EINZIGE Grund war: War der Drucker auch belegt, hat
        # „Fortsetzen" nichts über das Bett gesagt — der Druck kann danach fertig liegen.
        if bed_busy and not busy:
            _set_bed("empty")
            _log("✓ Fortgesetzt — Druckbett gilt als leer", en="✓ Resumed — print bed counts as empty")
        deadline = loop.time() + GATE_GRACE_S


async def _gripper_gate(what: str) -> None:
    """Bevor der Greifer eine Platte holt: Er muss leer sein. Hält er laut Printloom
    noch eine (abgebrochener Job, Fehler beim Einlegen), pausieren statt zuzugreifen."""
    holding = (_farm.get("arm") or {}).get("holding", "none")
    if holding in ("none", "", None):
        if not _hand_plate_on_magnet():
            return
        holding = "unknown"
    text = {"empty": "eine leere Platte", "printed": "eine fertige Platte"}.get(
        holding, "vielleicht eine Platte (Inhalt unbekannt)")
    await _hold_until_resumed(
        f"{what}: Der Greifer hält laut Printloom noch {text} — abnehmen, dann fortsetzen",
        f"⏸ Printloom — {what} angehalten\nGreifer hält noch {text}",
        cls="gripper_unknown" if holding == "unknown" else "gripper_full")
    _set_arm("none")
    _log("✓ Fortgesetzt — Greifer gilt als leer", en="✓ Resumed — gripper counts as empty")


async def _eject_gates(device) -> None:
    """Vor dem Auswerfen. Nimmt jemand den Druck während der Pause heraus und bestätigt das,
    gibt es nichts mehr auszuwerfen: sonst buchte die Farm ein leeres Fach als fertig."""
    await _await_release()
    before = _farm.get("bed") or "empty"
    await _printer_gate(device, "Auswerfen")
    await _gripper_gate("Auswerfen")
    if before != "empty" and (_farm.get("bed") or "empty") == "empty":
        raise _TakenByHand("Druck von Hand entnommen — nicht eingelagert")


async def _require_plate(op: Optional[str]) -> None:
    """Vor dem Einlegen: Laut Buchung hängt eine leere Platte im Greifer. Sonst führe
    der Arm „nichts" ein, und der Druck liefe auf das blanke Heizbett."""
    if op not in ("place", "load"):
        return
    if (_farm.get("arm") or {}).get("holding") == "empty":
        return
    await _hold_until_resumed(
        "Einlegen angehalten: Im Greifer ist laut Printloom keine leere Platte — Greifer prüfen "
        "und eine Platte abnehmen, dann fortsetzen (der Job beginnt neu)",
        "⏸ Printloom — Einlegen angehalten", cls="gripper_empty")
    _set_arm("none")
    _farm.pop("_plate_ready", None)
    _farm["_restart_job"] = True
    _check_restart()


def _tight_top() -> Optional[str]:
    """Kommt der Arm an die restlichen leeren Platten nur deshalb nicht, weil sie angehoben oben
    anstießen? → Meldung dazu, sonst None (dann ist etwas darunter im Weg)."""
    data = _planned(_rack_data())
    tight = _rack_logic.compact_tight(data)
    if not tight or any(_rack_logic.compact_grip_problem(_rack_logic.rack_cfg(data, r), r, s, set()) != "top"
                        for r, s in tight):
        return None
    return store_room.grip_text("{}-{}".format(*max(tight)), "top")


def _note_plates_removed(holding_before, bed_before) -> None:
    """Der Nutzer hat während der Pause Platten als entnommen bestätigt. War der Job
    noch nicht gedruckt, beginnt er neu statt mit dem nächsten Schritt weiterzumachen."""
    if not _farm.get("running"):
        return
    if _farm.get("current_job_id") is not None and _farm.get("_print_taken") == _farm["current_job_id"]:
        return          # der fertige Druck: kein zweites Mal drucken
    status = next((j.get("status") for j in _farm["jobs"]
                   if j.get("id") == _farm.get("current_job_id")), None)
    if status not in ("running", "sending"):
        return
    holding = (_farm.get("arm") or {}).get("holding", "none")
    if holding != "none":
        return
    if holding_before != "none" or (bed_before == "plate" and _farm.get("bed") == "empty"):
        _farm["_restart_job"] = True
        _farm.pop("_plate_ready", None)


async def _wait_for_plates(with_mag: bool) -> None:
    """Farm pausieren, bis jemand fortsetzt. Ob jetzt Platten da sind, prüft der Aufrufer."""
    _halt("magazine_empty",
          _tight_top() or
          "Die übrigen leeren Platten liegen dicht über einem Druck oder einem belegten Fach, der Greifer "
          "passt nicht darunter — das Fach räumen oder leere Platten nachlegen, dann fortsetzen"
          if _rack_logic.compact_tight(_planned(_rack_data())) else
          "Magazin leer — Platten auffüllen, Zähler anpassen, dann fortsetzen"
          if with_mag else
          "Keine leeren Platten in den Fächern — einlegen und im Regal-Panel "
          "als bestückt markieren, dann fortsetzen", pause=True)
    await _wait_while_paused()


async def _magazine_gate() -> tuple:
    """Vor einem Griff: Magazin leer → OTTOeject PARKEN, Farm pausieren und auf
    Auffüllen + Fortsetzen warten; danach neu HOMEN. Gibt das DANN aktive Magazin
    (stack_rack, stack_slot) zurück — nach dem Auffüllen kann ein ANDERES Regal
    aktiv sein als vor der Pause (der vorab aufgelöste Wert schickte den Arm
    sonst z. B. zu R3, obwohl nur R1 aufgefüllt wurde)."""
    was_empty = homed = waited = False
    while True:
        if _farm.get("stopping"):       # auch nach der Referenzfahrt: keine Platte mehr holen
            raise RuntimeError("Gestoppt")
        held = rack_store.holding()
        data = _rack_data()
        # Bestand und Quelle aus demselben Lesen: Während der Pause oder der Referenzfahrt kann
        # die letzte Platte verschwunden sein, und ohne Bestand nennt die Quelle nur einen Platzhalter.
        if _magazine_count(data) > 0:
            if _farm["paused"]:         # Eine Pause des Nutzers gilt vor dem Griff.
                await _wait_while_paused()
                waited = True
                continue
            if waited:                  # In der Pause kann jemand von Hand eine Platte geholt haben.
                waited = False
                await _gripper_gate("Platte holen")
                continue
            if was_empty and not homed:
                _log("📦 Nachschub da — Referenzfahrt vor dem Griff…", en="📦 Plates refilled — homing before the grab…")
                await _do_macro("OTTOEJECT_HOME")
                homed = True
                continue
            return _stack_vars(data)
        if held:                        # die Platte (oder der Platz darüber) kommt gleich frei
            await _await_release()
            continue
        with_mag, tight = _plate_source(data)[2], bool(_rack_logic.compact_tight(_planned(data)))
        if was_empty:
            # Fortgesetzt, ohne etwas einzutragen: Bis v1.1.102 galt der Job dann als Fehler.
            _log("📦 Weiter kein Bestand eingetragen — die Farm wartet", en="📦 Still no stock entered — the farm keeps waiting")
            await _wait_for_plates(with_mag)
            waited = True
            continue
        was_empty = True
        oben = _tight_top() if tight else None
        _log(f"📦 {oben} — OTTOeject parkt." if oben else
             "📦 Die übrigen leeren Platten liegen dicht über einem Druck oder belegten Fach — OTTOeject parkt."
             if tight else
             "📦 Magazin leer — OTTOeject parkt. Platten auffüllen, Magazin-Zähler setzen, dann fortsetzen."
             if with_mag else
             "📦 Keine leeren Platten mehr in den Fächern — OTTOeject parkt. Platten einlegen, "
             "die Fächer im Regal-Panel mit ▭ als bestückt markieren, dann fortsetzen.",
             en="📦 Not enough room above slot 1 to lift the remaining empty plates — OTTOeject parks."
             if oben else
             "📦 The remaining empty plates sit right above a print or an occupied slot — OTTOeject parks."
             if tight else
             "📦 Magazine empty — OTTOeject parks. Refill plates, set the magazine counter, then resume."
             if with_mag else
             "📦 No empty plates left in the slots — OTTOeject parks. Insert plates, mark the slots "
             "as stocked with ▭ in the rack panel, then resume.")
        try:
            await _do_macro("PARK_OTTOEJECT")
        except Exception as e:
            _log(f"⚠ Parken fehlgeschlagen ({e}) — pausiere trotzdem", en=f'⚠ Parking failed ("{e}") — pausing anyway')
        await _wait_for_plates(with_mag)
        waited = True


async def _grab_source(builtin) -> tuple:
    """Platte und Platz für den Griff → (Regal, Fach). Der Hub kann seit dem Start neu eingelernt
    sein: Drückte er die Platte gegen die darüber, wartet die Farm. `builtin(geom)`: Fährt die
    eingebaute Bewegung? Ein Geräte-Macro kennt den Hub nicht."""
    while True:
        rack, slot = await _magazine_gate()
        geom = _farm.get("geometry") or _load_farm_geometry()
        text = builtin(geom) and start_checks.grab_problem(geom, _rack_data(), "grab", rack, slot)
        if not text:
            return rack, slot
        await _hold_until_resumed(text, f"⏸ Printloom — OTTOeject angehalten\n{text}",
                                  cls="grip_blocked" if text.startswith(("Fach ", "Über Fach 1 ")) else "grab_lift")
        _farm["geometry"] = _load_farm_geometry()        # sie wurde in der Pause geändert
        await _gripper_gate("Platte holen")


def _decrement_magazine(rack: int = None, slot: int = None):
    """Eine leere Platte ist entnommen — Bestand nachziehen.

    MIT Magazin: Zähler des aktiven Regals (erster mit Zähler > 0) −1.
    OHNE Magazin: die Markierung des Fachs löschen, aus dem gegriffen wurde. Ohne
    Angabe wird das Fach genommen, das die Quelle gerade meldet — also genau das
    eben gegriffene (der Bestand ist noch unverändert)."""
    if not rack_store.exists():
        return
    try:
        _rack_write(lambda: _take_plate(rack, slot))
    except Exception as e:
        logger.error(f"_decrement_magazine failed: {e}")
        _pause_for_file(f"Bestand der leeren Platten konnte nicht gespeichert werden ({e})")


def _take_plate(rack, slot) -> None:
    meldung = meldung_en = None
    with rack_store.edit() as d:
        if _rack_logic.is_mixed(d):
            if rack in (None, "") or slot in (None, ""):
                rack, slot, _ = _plate_source(d)
            stack = _rack_logic.source_is_magazine(d, int(rack), slot)
        else:
            stack = _rack_logic.magazine_slot_of(d) > 0
        if not stack:
            if rack is None or slot is None:
                rack, slot, _ = _plate_source(d)
            key = f"{int(rack)}-{int(slot)}"
            s = (d.get("slots") or {}).get(key)
            if isinstance(s, dict) and s.get("empty_plate"):
                s["empty_plate"] = False
                left = _rack_logic.empty_plate_count(_planned(d))
                meldung = f"📥 Leerplatte aus Fach {key} entnommen — {left} verbleibend"
                meldung_en = f"📥 Empty plate taken from slot {key} — {left} left"
        else:
            counts = d.get("magazine_counts") or []
            # Das Regal, aus dem gegriffen wurde — nicht „das erste mit Bestand": Wird
            # während des Griffs ein früheres Regal aufgefüllt, zählte sonst das falsche.
            if rack not in (None, ""):
                i = int(rack) - 1
            else:
                i = next((n for n, c in enumerate(counts) if int(c) > 0), -1)
            if 0 <= i < len(counts) and int(counts[i]) > 0:
                counts[i] = int(counts[i]) - 1
                meldung = f"📦 Magazin R{i+1}: {counts[i]} Platten verbleibend"
                meldung_en = f"📦 Magazine R{i+1}: {counts[i]} plates left"
            elif rack not in (None, ""):
                meldung = f"⚠ Magazin R{rack} stand schon auf 0 — Zähler im Rack Manager prüfen"
                meldung_en = f"⚠ Magazine R{rack} was already at 0 — check the counter in the Rack Manager"
    if meldung:
        _log(meldung, en=meldung_en)


async def _read_live_ams(device: Device) -> dict:
    """Live-AMS des Druckers ({} wenn nicht lesbar)."""
    return await bambu_manager.fresh_ams(device)


async def _read_live_print(device: Device, max_age: float = 8.0) -> dict:
    """Live printer `print` status dict, cached briefly so conditional steps don't
    each hammer the printer. Returns {} if unavailable."""
    loop = asyncio.get_running_loop()
    cache = _farm.get("_status_cache")
    if cache and (loop.time() - cache["t"]) < max_age:
        return cache["data"]
    # Persistente Verbindung (Bambu) bzw. frische HTTP-Abfrage (U1) — printer_link.
    connected = await loop.run_in_executor(printer_link.executor, printer_link.ensure, device)
    if not connected:
        return (cache or {}).get("data", {})
    for _ in range(2):
        await loop.run_in_executor(printer_link.executor, printer_link.request_pushall, device)
        await asyncio.sleep(0.2 if printer_link.is_moonraker(device) else 2.0)
        raw = printer_link.last_status(device)
        p = (raw or {}).get("print", {})
        if p:
            _farm["_status_cache"] = {"t": loop.time(), "data": p}
            return p
    return (cache or {}).get("data", {})


# Sequence-condition fields → live MQTT status keys.
_COND_FIELDS = {
    "nozzle_temp":  "nozzle_temper",
    "bed_temp":     "bed_temper",
    "chamber_temp": "chamber_temper",
    "gcode_state":  "gcode_state",
}


async def _eval_condition(cond: dict, device: Device) -> tuple:
    """Evaluate a step's condition against live printer status → (passed, text).
    Fail-open: if status can't be read, returns True so a farm step is never blocked
    purely by a momentary status-read failure."""
    check = (cond.get("check") or "").strip()
    op    = (cond.get("op") or "==").strip()
    raw_v = cond.get("value")
    field = _COND_FIELDS.get(check)
    if not field:
        return True, f"unbekannte Bedingung '{check}'"
    p = await _read_live_print(device)
    if not p or field not in p:
        return True, f"{check} nicht lesbar (fail-open)"
    cur = p.get(field)
    if check == "gcode_state":
        cur_s, val_s = str(cur).upper(), str(raw_v).upper()
        passed = (cur_s != val_s) if op == "!=" else (cur_s == val_s)
        return passed, f"{check}={cur_s} {op} {val_s}"
    try:
        cur_n, val_n = float(cur), float(raw_v)
    except (TypeError, ValueError):
        return True, f"{check} nicht numerisch (fail-open)"
    passed = {
        "<":  cur_n <  val_n, "<=": cur_n <= val_n,
        ">":  cur_n >  val_n, ">=": cur_n >= val_n,
        "==": cur_n == val_n, "!=": cur_n != val_n,
    }.get(op, False)
    return passed, f"{check}={cur_n:g} {op} {val_n:g}"


COOL_POLL_S = 20.0          # Abstand zwischen zwei Temperatur-Abfragen


def _num_or(v, default: float) -> float:
    """Zahl aus einem Schritt-Feld; leer/unlesbar → Vorgabe. Ein leer gelassenes
    Eingabefeld darf nie als 0 durchgehen: 0 °C waere ein Ziel, das nie kommt."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return f if f > 0 else default


COOL_DEFAULT_C = 30.0       # gemessen: ab hier greift der Magnet zuverlaessig
COOL_DEFAULT_S = 1800       # Zeitlimit eines Abkuehl-Schritts (30 min)


async def _await_bed_cool(device: Device, ziel: float = COOL_DEFAULT_C,
                          timeout_s: float = COOL_DEFAULT_S,
                          label: str = "Abkühlen") -> None:
    """Warten, bis die Druckplatte unter `ziel` °C liegt.

    Wozu: Die Magnete des neuen Greifers halten eine WARME Platte nicht — erst um
    die 30 °C reicht die Haftkraft. Fährt der Arm vorher los, bleibt die Platte im
    Drucker liegen und er kommt LEER zurück. Auffallen würde das nicht: der Greifer
    kann nicht fühlen, ob etwas dranhängt, der Zyklus liefe weiter, als wäre nichts.

    Steht als eigener Sequenz-Schritt VOR dem Auswerfen — dort, wo man ihn sieht
    und verschieben kann. Als unsichtbare Automatik hätte niemand verstanden,
    warum die Farm nach dem Druck erst einmal nichts tut.

    Läuft das Zeitlimit ab, geht es TROTZDEM weiter (fail-open) und die Meldung
    sagt, mit welcher Temperatur. Ein Zyklus, der ewig steht, wäre schlimmer —
    und ob es an der Platte oder am Thermometer lag, weiß hier niemand.
    """
    loop = asyncio.get_running_loop()
    start = loop.time()
    gemeldet = False
    while True:
        if _farm["stopping"]:
            raise RuntimeError("Gestoppt")
        p = await _read_live_print(device, max_age=COOL_POLL_S / 2)
        roh = (p or {}).get("bed_temper")
        try:
            ist = float(roh)
        except (TypeError, ValueError):
            # Ohne Messwert nicht blockieren: dieselbe Fail-open-Regel wie bei den
            # Schritt-Bedingungen — ein Lesefehler darf keinen Zyklus anhalten.
            _log(f"❄ {label}: Bett-Temperatur nicht lesbar — es geht ohne Warten weiter", en=f"❄ {label}: bed temperature not readable — continuing without waiting")
            return
        if ist <= ziel:
            _log(f"❄ {label}: Bett auf {ist:.0f} °C — weiter" if gemeldet
                 else f"❄ {label}: Bett schon auf {ist:.0f} °C — kein Warten nötig", en=f"❄ {label}: bed at {ist:.0f} °C — continuing" if gemeldet
                 else f"❄ {label}: bed already at {ist:.0f} °C — no wait needed")
            return
        if timeout_s and (loop.time() - start) >= timeout_s:
            _log(f"❄ ⚠ {label}: nach {timeout_s / 60:g} min noch {ist:.0f} °C "
                 f"(Ziel {ziel:.0f} °C) — es geht trotzdem weiter. Der Magnet könnte "
                 f"die Platte liegen lassen.", en=f"❄ ⚠ {label}: after {timeout_s / 60:g} min still {ist:.0f} °C "
                 f"(target {ziel:.0f} °C) — continuing anyway. The magnet might "
                 f"leave the plate behind.")
            return
        if not gemeldet:
            _log(f"❄ {label}: Bett {ist:.0f} °C — warte auf {ziel:.0f} °C "
                 f"(der Magnet hält eine warme Platte nicht)", en=f"❄ {label}: bed {ist:.0f} °C — waiting for {ziel:.0f} °C "
                 f"(the magnet does not hold a warm plate)")
            gemeldet = True
        _farm["seq_step_label"] = f"{label} — Bett {ist:.0f} °C / Ziel {ziel:.0f} °C"
        await asyncio.sleep(COOL_POLL_S)


async def _wait_bambu_finish(device: Device, label: str = "Bewegung", timeout: float = 180.0):
    """Wait until the printer reports the one-shot move/homing print as done
    (gcode_state FINISH/IDLE) → confirms the bed is truly in position.

    Uses ONE persistent MQTT connection for the whole wait (the X1C limits
    concurrent connections, so reconnecting every poll was flaky and could stall
    silently until timeout). Logs progress every few seconds so it never *looks*
    frozen. Fail-safe: returns after `timeout` instead of hanging; raises only on
    farm stop."""
    if printer_link.is_moonraker(device):
        await _wait_moon_homing(device, label, timeout)
        return
    loop = asyncio.get_running_loop()
    start = loop.time()
    seen_running = False
    last_log = -999.0
    # Über die EINE persistente Verbindung (bambu_manager) warten — einmal sicherstellen,
    # danach nur den laufend aktualisierten Cache lesen (paho reconnectet selbst).
    await loop.run_in_executor(bambu_manager.executor, bambu_manager.ensure, device)
    while not _farm["stopping"]:
        while _farm["paused"] and not _farm["stopping"]:
            await asyncio.sleep(0.5)
        if _farm["stopping"]:
            raise RuntimeError("Gestoppt")

        elapsed = loop.time() - start
        if elapsed > timeout:
            _log(f"⚠ {label}: FINISH-Timeout ({timeout:.0f}s) — fahre fort", en=f"⚠ {label}: FINISH timeout ({timeout:.0f}s) — continuing")
            return

        if not bambu_manager.is_connected(device):
            if elapsed - last_log >= 5:
                _log(f"… {label}: warte auf Drucker-Verbindung ({elapsed:.0f}s)", en=f"… {label}: waiting for the printer connection ({elapsed:.0f}s)")
                last_log = elapsed
            await loop.run_in_executor(bambu_manager.executor, bambu_manager.ensure, device)
            await asyncio.sleep(3)
            continue

        # Nudge a fresh full-status push, then read the latest pushed report.
        try:
            await loop.run_in_executor(bambu_manager.executor, bambu_manager.request_pushall, device)
        except Exception:
            pass
        await asyncio.sleep(2)
        raw = bambu_manager.last_status(device) or {}
        state = raw.get("print", {}).get("gcode_state", "")

        if state in ("RUNNING", "PREPARE", "SLICING", "PAUSE"):
            seen_running = True

        if elapsed - last_log >= 5:
            _log(f"… {label}: warte auf FINISH (Status: {state or '—'}, {elapsed:.0f}s)", en=f"… {label}: waiting for FINISH (state: {state or '—'}, {elapsed:.0f}s)")
            last_log = elapsed

        # A homing/move-only .3mf has no real print body, so the X1C marks it
        # FAILED at the end even though the motion (incl. M400) completed. Once
        # we've seen it RUN, treat FAILED as "movement done" — the bed IS in
        # position. We deliberately do NOT send a stop/clear here: that could
        # move the bed back off Z200, and a new print starts fine from FAILED.
        if state == "FAILED" and seen_running:
            _log(f"✓ {label} — Bewegung abgeschlossen (Bambu wertet den reinen "
                 f"Homing/Move-Druck als FAILED — harmlos, Position erreicht)", en=f"✓ {label} — move done (Bambu reports a pure "
                 f"homing/move print as FAILED — harmless, position reached)")
            return

        # Done once we see FINISH/IDLE — either after having seen it run, or
        # after a short settle for very fast moves that skipped RUNNING.
        if state in ("FINISH", "IDLE") and (seen_running or elapsed > 12):
            _log(f"✓ {label} — Position erreicht (FINISH)", en=f"✓ {label} — position reached (FINISH)")
            return

        await asyncio.sleep(1)
    raise RuntimeError("Gestoppt")


# Zeitlimit des Homings am U1 (G28 + Bett auf Ladeposition). Moonraker antwortet erst,
# wenn es fertig ist; G28 mit Z-Fahrt dauert knapp eine Minute — das Limit lässt Luft.
MOON_HOMING_TIMEOUT_S = 300.0


async def _wait_moon_homing(device: Device, label: str, timeout: float) -> None:
    """U1: Das Homing läuft als G-code im Executor (_start_homing_print), und Moonraker
    antwortet erst, wenn es ausgeführt ist. Hier wird auf genau diese Antwort gewartet —
    mit Stopp, Pause und Zeitlimit. Ohne laufendes Homing (Schritt einzeln genutzt):
    warten, bis der Drucker keinen G-code mehr abarbeitet.

    Zeitlimit wie beim Bambu: weiter mit Hinweis. Sicher bleibt das, weil vor jedem
    Hineinfahren _printer_gate den Drucker frisch fragt — ein noch laufendes Homing
    meldet er als belegt (PREPARE), und die Farm hält an."""
    loop = asyncio.get_running_loop()
    start = loop.time()
    fut = _farm.pop("_moon_homing", None)
    last_log = -999.0
    while True:
        while _farm["paused"] and not _farm["stopping"]:
            await asyncio.sleep(0.5)
        if _farm["stopping"]:
            raise RuntimeError("Gestoppt")
        elapsed = loop.time() - start
        if fut is not None:
            if fut.done():
                exc = fut.exception()
                if exc is not None:
                    raise RuntimeError(f"{label} am Drucker fehlgeschlagen: {exc}")
                _log(f"✓ {label} — Position erreicht", en=f"✓ {label} — position reached")
                return
        else:
            state = await loop.run_in_executor(printer_link.executor, printer_guard.live_state, device)
            if state and state not in ("PREPARE", "RUNNING"):
                _log(f"✓ {label} — Drucker bereit ({state})", en=f"✓ {label} — printer ready ({state})")
                return
        if elapsed > timeout:
            _log(f"⚠ {label}: Zeitlimit ({timeout:.0f}s) — fahre fort, das Drucker-Tor prüft vor dem Hineinfahren", en=f"⚠ {label}: time limit ({timeout:.0f}s) — continuing, the printer gate checks before moving in")
            return
        if elapsed - last_log >= 10:
            _log(f"… {label}: läuft ({elapsed:.0f}s)", en=f"… {label}: running ({elapsed:.0f}s)")
            last_log = elapsed
        await asyncio.sleep(0.5 if fut is not None else 3)


async def _filament_unmatched(job: dict, what: str, desc: str, missing: list, notified: bool) -> bool:
    """Filament passt nicht zur Datei: Strategie „ams_unmatched" (stop/skip/pause). Nach
    dem Fortsetzen zurück, dann prüft der Aufrufer neu. → ob schon gemeldet wurde.
    Eine Stelle für AMS (Bambu) und Köpfe (U1)."""
    _log(f"⚠ {what}-Abgleich für {job['fileName']}: {desc} — manuelle Festlegung notwendig", en=f'⚠ {what} match for {job["fileName"]}: "{desc}" — needs a manual assignment')
    _set_job(job["id"], {"needs_ams": True, "ams_missing": missing})
    action = _estrat("ams_unmatched")
    if action == "stop":
        _log(f"⚠ {what}-Abgleich fehlt — Farm wird gestoppt (Strategie)", en=f"⚠ {what} match missing — farm stops (strategy)")
        _halt("ams_unmatched", stop=True)
        raise RuntimeError("Gestoppt")
    if action == "skip":
        _log(f"⚠ {what}-Abgleich fehlt — Job übersprungen (Strategie): {desc}", en=f'⚠ {what} match missing — job skipped (strategy): "{desc}"')
        await _notify(f"⚠ Printloom — {what} passt nicht, Job übersprungen\n{job['fileName']}\n{desc}")
        raise RuntimeError(f"{what}-Abgleich fehlgeschlagen — {desc}")
    _halt("ams_unmatched", f"Manuelle {what}-Festlegung notwendig für {job['fileName']} — {desc}",
          pause=True)
    if not notified:
        await _notify(f"⚠ Printloom — {what}-Festlegung nötig\n{job['fileName']}\n{desc}"
                      + _handgriff("ams_unmatched"))
        notified = True
    while _farm["paused"] and not _farm["stopping"]:
        await asyncio.sleep(0.5)
    if _farm["stopping"]:
        raise RuntimeError("Gestoppt")
    _clear_error()
    if _farm.pop("_skip_job", False):
        raise RuntimeError("Job übersprungen")
    return notified


def _job_file(job: dict) -> tuple:
    """(Pfad, Typ) der Druckdatei eines Jobs, (None, None) ohne Datei."""
    db = SessionLocal()
    try:
        file = db.query(UploadedFile).filter(UploadedFile.id == job["fileId"]).first()
        return (file.file_path, file.file_type) if file else (None, None)
    finally:
        db.close()


async def _tools_check(device: Device, usage, cache: Optional[dict] = None) -> tuple:
    """U1-Köpfe gegen die Datei → (lesbar, missing, unknown)."""
    loop = asyncio.get_running_loop()
    cache = {} if cache is None else cache
    if "tools" not in cache:
        cache["tools"] = await loop.run_in_executor(printer_link.executor, printer_link.moon_tools, device)
    tools = cache["tools"]
    if not tools:
        return False, [{"type": "", "color": "", "reason": "Köpfe des Druckers nicht lesbar"}], []
    missing, unknown = ams_match.check_tools(usage, tools, _farm.get("exact_color_only", False))
    return True, missing, unknown


async def _ams_check(job: dict, device: Device, types: list, colors: list,
                     cache: Optional[dict] = None) -> tuple:
    """AMS gegen die Datei → (lesbar, missing, desc). Leeres missing = druckbar."""
    cache = {} if cache is None else cache
    if "ams" not in cache:
        cache["ams"] = await _read_live_ams(device)
    ams_raw = cache["ams"]
    readable = bool(ams_match.slots_from_raw(ams_raw))
    manual = _job_manual_map(job)
    if manual:
        # Manuelle Zuordnung (Job oder pro-Datei im Browser) — vertrauen, ABER
        # niemals materialübergreifend: das Material muss zur Datei passen.
        bad = ams_match.material_mismatch(types, manual, ams_raw)
        if not bad:
            return readable, [], ""
        desc = f"manuelle Zuordnung kreuzt Material ({bad}) — bitte korrigieren"
        return readable, [{"type": "", "color": "", "reason": desc}], desc
    _, missing = ams_match.match_confident(types, colors, ams_raw, _farm.get("exact_color_only", False))
    desc = ", ".join(
        (f"{m['type'] or '?'} {m['color'] or ''}".strip() + f" ({m['reason']})")
        for m in missing
    )
    return readable, missing, desc


async def _ensure_tools_ready(job: dict, device: Device, use_ams: bool):
    """U1: Passt das Filament in den Köpfen zur Datei? Filament N druckt Kopf T(N-1)
    (ams_match.check_tools). Gleiche Strategie wie beim AMS. Meldet ein Kopf kein
    Filament, lässt sich nichts prüfen — dann ein Hinweis im Log, gedruckt wird trotzdem
    (unbekannt ist nicht falsch; falsches Material blockiert dagegen immer)."""
    if not use_ams:
        return
    loop = asyncio.get_running_loop()
    fpath, ftype = _job_file(job)
    if not fpath:
        return
    usage = await loop.run_in_executor(None, print_file.filament_usage, fpath, ftype, job.get("plate"))
    if not usage:
        _log("ℹ Filamente der Datei nicht lesbar — kein Abgleich mit den Köpfen", en="ℹ Filaments of the file not readable — no check against the toolheads")
        return
    notified = False
    while not _farm["stopping"]:
        _, missing, unknown = await _tools_check(device, usage)
        if not missing:
            if unknown:
                _log(f"ℹ Filament an {', '.join(unknown)} meldet der Drucker nicht — nicht geprüft", en=f"ℹ The printer reports no filament at {', '.join(unknown)} — not checked")
            _set_job(job["id"], {"needs_ams": False, "ams_missing": []})
            _clear_error()
            return
        desc = ", ".join(m["reason"] for m in missing)
        notified = await _filament_unmatched(job, "Filament", desc, missing, notified)
    raise RuntimeError("Gestoppt")


async def _ensure_ams_ready(job: dict, device: Device, use_ams: bool):
    """Block (pause the farm) until the job's filaments confidently match the live
    AMS, or the user has set a manual mapping. Guarantees a file whose filaments
    don't match what's loaded is never printed unattended ('manuelle Festlegung')."""
    if printer_link.is_moonraker(device):
        await _ensure_tools_ready(job, device, use_ams)
        return
    if not use_ams:
        return

    loop = asyncio.get_running_loop()
    fpath, ftype = _job_file(job)
    if not fpath:
        return
    types, colors = await loop.run_in_executor(None, print_file.read_filament_info, fpath, ftype, job.get("plate"))
    if not types or all(not t for t in types):
        return  # no filament info in file (older format) → cannot validate

    notified = False
    while not _farm["stopping"]:
        _, missing, desc = await _ams_check(job, device, types, colors)
        if not missing:
            _set_job(job["id"], {"needs_ams": False, "ams_missing": []})
            _clear_error()
            return
        # nach dem Fortsetzen erneut prüfen (Nutzer hat ggf. neu zugeordnet/getauscht)
        notified = await _filament_unmatched(job, "AMS", desc, missing, notified)
    raise RuntimeError("Gestoppt")


# ── Fehlerstrategie (Roadmap 1.3) ────────────────────────────────────────────
# Pro Fehlerart eine Aktion: 'pause' (warten), 'skip' (Job als Fehler, nächster),
# 'stop' (Farm anhalten), 'ignore' (weiterlaufen), 'eject' (nur print_failed:
# fehlgeschlagene Platte bergen — Z200 → Tür auf → Auswurf → Einlagern — dann weiter
# mit dem nächsten Job). print_failed-Default ist 'eject', weil 'skip' die kaputte
# Platte im Drucker lässt und der nächste Zyklus blind darauf laden würde (Kollision).
# Vorgaben stehen in farm_settings (eine Quelle für Farm und Oberfläche).
_ERROR_DEFAULTS = farm_settings.ERROR_DEFAULTS


def _estrat(key: str) -> str:
    action = (_farm.get("error_strategy") or {}).get(key) or _ERROR_DEFAULTS.get(key, "pause")
    if action == "defer" and key not in farm_settings.DEFERRABLE:
        return "pause"      # z. B. aus einem Profil: nie als „weitermachen" verstehen
    if key == "connection_lost" and action == "skip":
        # Die Einstellungen speichern das ganze Objekt samt alter Vorgabe „skip";
        # eine geänderte Vorgabe erreichte diese Nutzer sonst nie. Überspringen hieße:
        # nächster Job, während der Drucker den alten weiterdruckt.
        if not _farm.get("_conn_skip_logged"):
            _farm["_conn_skip_logged"] = True
            _log("⚠ „Verbindung verloren → überspringen“ gibt es nicht mehr: Der Druck "
                 "läuft am Gerät weiter. Die Farm pausiert stattdessen.", en="⚠ \"Connection lost → skip\" no longer exists: the print "
                 "keeps running on the machine. The farm pauses instead.")
        return "pause"
    return action


class _EjectRecovered(RuntimeError):
    """FAILED-Druck, dessen Platte per 'eject'-Strategie geborgen (ausgeworfen +
    eingelagert) wurde. Signalisiert der Hauptschleife: Job als Fehler werten, aber das
    Fach als BELEGT lassen (die Platte liegt jetzt darin) und mit dem nächsten Job
    weitermachen (der lädt automatisch eine frische Platte und startet)."""


class _PlateSwapped(RuntimeError):
    """Der Fehldruck liegt im Regal, die Platte ist getauscht: Der Job beginnt neu."""


def _eject_recovery_steps(seq_next: list) -> list:
    """Bergungs-Sequenz für die aktuelle (fehlgeschlagene) Platte = alle Schritte NACH
    dem wait_print-Schritt des Zyklus (Z200 → homen → auswerfen → einlagern), mit einem
    vorangestellten „Tür öffnen" (falls der Zyklus eine Tür-Op nutzt), damit die Platte
    erreichbar ist, obwohl der Druck mit geschlossener Tür fehlschlug. Nutzt die eigenen
    Makros/App-Ops aus seq_next (respektiert die Drucker-Geometrie). prep/parallel werden
    entfernt → alles läuft inline & sequenziell (sicher bei der Bergung)."""
    steps = seq_next or []
    wp = next((i for i, s in enumerate(steps) if s.get("type") == "wait_print"), None)
    tail = steps[wp + 1:] if wp is not None else []

    def _is_open_door(s: dict) -> bool:
        t = s.get("type")
        v = str(s.get("value", "")).upper()
        return (t == "macro" and "OPEN_DOOR" in v) or (t == "app_op" and s.get("value") == "open_door")

    recovery: list = []
    door = next((s for s in steps if _is_open_door(s)), None)
    if door and not (tail and _is_open_door(tail[0])):
        recovery.append({**door, "prep": False, "parallel": False, "optional": True})
    for s in tail:
        recovery.append({**s, "prep": False, "parallel": False})
    return recovery


# ── Betriebszeiten (Roadmap 2.5) ─────────────────────────────
def _now_in_tz(tz: str) -> datetime:
    """Jetzt (naiv) in der IANA-Zeitzone `tz`; ohne oder mit ungültiger Zone Serverzeit."""
    if tz:
        try:
            from zoneinfo import ZoneInfo
            return datetime.now(ZoneInfo(tz)).replace(tzinfo=None)
        except Exception as e:   # ungültiger Name oder fehlende tzdata
            logger.debug(f"Time zone {tz!r} unknown, using server time: {e}")
    return datetime.now()


def _local_now() -> datetime:
    """Aktuelle Zeit in der Zeitzone des Nutzers. Der Container läuft meist in UTC;
    ohne diese Korrektur würden die Betriebszeiten gegen UTC geprüft (Bug: Farm
    startet erst Stunden später). Fällt ohne/ungültige TZ auf die Containerzeit zurück."""
    return _now_in_tz(_farm.get("operating_tz"))


_USER_TZ = {"mtime": None, "tz": ""}


def _user_tz() -> str:
    """Zeitzone aus den Farm-Einstellungen, auch wenn die Farm nicht läuft (Farm-Log).
    Neu gelesen wird nur, wenn sich die Datei geändert hat."""
    try:
        mtime = os.path.getmtime(SETTINGS_PATH)
    except OSError:
        return _farm.get("operating_tz") or ""
    if _USER_TZ["mtime"] != mtime:
        tz = _read_config(SETTINGS_PATH, _DEFAULT_SETTINGS).get("timezone", "") or ""
        _USER_TZ.update(mtime=mtime, tz=str(tz))
    return _USER_TZ["tz"]


def _parse_hhmm(s: str) -> int:
    """'HH:MM' → Minuten seit Mitternacht; ungültig → 0."""
    try:
        h, m = str(s).split(":")
        return (int(h) % 24) * 60 + (int(m) % 60)
    except Exception:
        return 0


def _norm_day(d) -> dict:
    """Einen Wochentag-Eintrag normalisieren: {enabled, start, end}."""
    d = d if isinstance(d, dict) else {}
    return {
        "enabled": bool(d.get("enabled", True)),
        "start":   str(d.get("start", "22:00")),
        "end":     str(d.get("end", "06:00")),
    }


def _operating_schedule(settings: dict) -> list:
    """7-Tage-Plan (Index 0=Mo … 6=So) aus den Settings ziehen. Fehlt der neue
    `operating_schedule`, wird er aus den Legacy-Feldern (operating_days +
    operating_start/end) migriert."""
    sched = settings.get("operating_schedule")
    if isinstance(sched, list) and len(sched) == 7:
        return [_norm_day(d) for d in sched]
    days  = settings.get("operating_days")
    days  = days if isinstance(days, list) and days else [0, 1, 2, 3, 4, 5, 6]
    start = str(settings.get("operating_start", "22:00"))
    end   = str(settings.get("operating_end", "06:00"))
    return [{"enabled": (i in days), "start": start, "end": end} for i in range(7)]


def _now_in_operating_window(now: datetime = None) -> bool:
    """True, wenn Betriebszeiten aus sind ODER die aktuelle Zeit im Fenster des
    jeweiligen Wochentags liegt. Über-Nacht-Fenster (Start > Ende, z. B. 22:00–
    06:00) gehören abends zum Start-Tag; der Morgenteil zum Vortag.
    `now` ist optional (für Tests); sonst die aktuelle Zeit."""
    if not _farm.get("operating_hours_enabled"):
        return True
    sched = _farm.get("operating_schedule")
    if not (isinstance(sched, list) and len(sched) == 7):
        return True
    if now is None:
        now = _local_now()
    wd   = now.weekday()           # 0=Mo … 6=So
    mins = now.hour * 60 + now.minute
    # Heutiges Fenster
    d = sched[wd]
    if d.get("enabled"):
        s, e = _parse_hhmm(d.get("start", "0:0")), _parse_hhmm(d.get("end", "0:0"))
        if s == e:
            return True                       # Null-Fenster → ganzer Tag frei
        if s < e:
            if s <= mins < e:
                return True
        elif mins >= s:                       # Über Nacht: Abendteil = heute
            return True
    # Morgenteil eines Über-Nacht-Fensters vom Vortag
    dy = sched[(wd - 1) % 7]
    if dy.get("enabled"):
        sy, ey = _parse_hhmm(dy.get("start", "0:0")), _parse_hhmm(dy.get("end", "0:0"))
        if sy > ey and mins < ey:
            return True
    return False


_WD_ABBR = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]

def _next_operating_start() -> Optional[datetime]:
    """Nächster Zeitpunkt, an dem ein Fenster beginnt (oder None)."""
    sched = _farm.get("operating_schedule")
    if not (isinstance(sched, list) and len(sched) == 7):
        return None
    now = _local_now()
    for ahead in range(0, 8):
        wd = (now.weekday() + ahead) % 7
        d  = sched[wd]
        if not d.get("enabled"):
            continue
        s    = _parse_hhmm(d.get("start", "0:0"))
        if s == _parse_hhmm(d.get("end", "0:0")):
            s = 0                    # Start = Ende: der ganze Tag
        cand = datetime.combine((now + timedelta(days=ahead)).date(), datetime.min.time()) + timedelta(minutes=s)
        if cand > now:
            return cand
    return None


async def _wait_operating_window():
    """Blockiert den START eines neuen Jobs bis zum Beginn des Zeitfensters.
    Ein bereits laufender Druck wird NICHT unterbrochen — nur der Start gated."""
    if _now_in_operating_window():
        return
    shown = None
    _farm["_waits_for_window"] = True
    try:
        while not _farm["stopping"] and not _now_in_operating_window():
            nxt = _next_operating_start()
            when = f"{_WD_ABBR[nxt.weekday()]} {nxt:%H:%M}" if nxt else "nächstem Zeitfenster"
            if when != shown:
                shown = when
                msg = f"Außerhalb der Betriebszeit — Start ab {when}"
                _log(f"🕒 {msg}", en=f"🕒 Outside operating hours — start from {when}")
                _report_error(msg)
            await asyncio.sleep(5)
            _refresh_live_settings()     # Zeiten geändert oder ausgeschaltet
    finally:
        _farm["_waits_for_window"] = False
        if (_farm.get("error") or "").startswith("Außerhalb der Betriebszeit"):
            _clear_error()
    if not _farm["stopping"]:
        _log("🕒 Betriebszeit aktiv — fahre fort", en="🕒 Inside operating hours — continuing")


# ── Start-Countdown nach Leerlauf ────────────────────────────
PRESTART_COUNTDOWN_SEC = 15

async def _prestart_countdown(seconds: int = PRESTART_COUNTDOWN_SEC) -> bool:
    """Kurzer Countdown vor dem Start des nächsten Jobs NACH einer Leerlaufphase
    (im Header sichtbar via _farm['start_countdown']). Pause friert den Countdown
    ein. Rückgabe True = abgelaufen → starten; False = abgebrochen (gestoppt oder
    letzter Job aus der Warteschlange entfernt)."""
    _log(f"⏳ Nächster Job startet in {seconds}s…", en=f"⏳ Next job starts in {seconds}s…")
    remaining = seconds
    while remaining > 0 and not _farm["stopping"]:
        while _farm["paused"] and not _farm["stopping"]:
            _farm["start_countdown"] = remaining
            await asyncio.sleep(0.5)
        if _farm["stopping"]:
            break
        if not any(j["status"] == "pending" for j in _farm["jobs"]):
            _log("⏳ Countdown abgebrochen — kein Job mehr in der Warteschlange", en="⏳ Countdown cancelled — no job left in the queue")
            break
        _farm["start_countdown"] = remaining
        await asyncio.sleep(1.0)
        remaining -= 1
    _farm["start_countdown"] = 0
    return remaining <= 0 and not _farm["stopping"]


async def _handle_hms(hms_list: list):
    """On new fatal/serious printer HMS codes (deduped per print): pause + notify,
    UNLESS the code is on the soft-list — then only log + notify, never stop the
    farm (harmless AMS-side notices like 0C00-0100-0001-0004)."""
    severe = hms.severe_entries(hms_list)
    if not severe:
        return
    soft = _farm.get("hms_ignore") or hms.HMS_SOFT_DEFAULT
    seen = _farm.setdefault("_hms_seen", set())
    for cs, sev, text in severe:
        if cs in seen:
            continue
        seen.add(cs)
        action = _estrat("hms")
        if action == "ignore" or hms.normalize_code(cs) in soft:
            why = "Soft-Liste" if hms.normalize_code(cs) in soft else "Strategie: ignorieren"
            _log(f"ℹ HMS {sev} (ignoriert, {why}): {cs} — {text}", en=f'ℹ HMS {sev} (ignored, {why}): {cs} — "{text}"')
            _record_hms(cs, sev, text, f"ignoriert ({why})")
            await _notify(f"ℹ Printloom — Drucker-Hinweis (unkritisch)\nHMS {cs} ({sev})\n{text}")
            continue
        _record_failure(f"HMS {cs}")
        _record_event("error", "", f"HMS {cs} ({sev})")
        _record_hms(cs, sev, text, action)
        if action == "stop":
            _log(f"🛑 HMS {sev}: {cs} — Farm wird gestoppt (Strategie)", en=f"🛑 HMS {sev}: {cs} — farm stops (strategy)")
            _halt("hms", stop=True)
            await _notify(f"🛑 Printloom — Drucker-Fehler, Farm gestoppt\nHMS {cs} ({sev})\n{text}"
                          + _handgriff("hms"))
            return
        if action == "skip":
            _log(f"🛑 HMS {sev}: {cs} — Job wird übersprungen (Strategie)", en=f"🛑 HMS {sev}: {cs} — job is skipped (strategy)")
            await _notify(f"🛑 Printloom — Drucker-Fehler, Job übersprungen\nHMS {cs} ({sev})\n{text}")
            # Ohne Stopp druckte der Drucker weiter, während die Farm den nächsten Job beginnt.
            await _stop_print_for_skip()
            raise RuntimeError(f"HMS {cs}: {text}")
        sev_de = hms.HMS_SEVERITY_DE.get(sev, sev)
        _log(f"🛑 HMS {sev}: {cs} — {text} ({hms.wiki_url(cs)})", en=f'🛑 HMS {sev}: {cs} — "{text}" ({hms.wiki_url(cs)})')
        # Code im Unterstrich-Format lassen → das Frontend macht daraus einen
        # klickbaren Bambu-Wiki-Link mit der genauen Beschreibung.
        _halt("hms", f"Drucker-Fehler HMS {cs} ({sev_de}) — {text} "
                     f"Code antippen für die Bambu-Wiki-Seite, beheben, dann fortsetzen.", pause=True)
        await _notify(f"🛑 Printloom — Drucker-Fehler\nHMS {cs} ({sev_de})\n{text}\n{hms.wiki_url(cs)}"
                      + _handgriff("hms"))


CAMERA_REARM_S = 600      # so lange muss eine Kamera-Meldung weg sein, bevor sie neu zählt


async def _handle_camera_warning(hms_list: list, state: str) -> None:
    """Der Drucker vermutet mit seiner Kamera einen Fehldruck: je nach Einstellung nichts,
    warnen oder Farm und Drucker anhalten. Bewegt nie etwas und gibt nichts frei."""
    if state not in ("RUNNING", "PAUSE") or _farm["paused"] or _farm["stopping"]:
        return                  # nach dem Druck kann die Meldung noch stehen
    action = _estrat("camera_warning")
    if action not in ("warn", "pause"):
        return
    now = asyncio.get_running_loop().time()
    # Code → None (steht noch an) oder seit wann er weg ist. Ein Fehlalarm soll sich nicht
    # wiederholen, ein späterer echter Fehldruck aber wieder auffallen.
    seen = _farm.setdefault("_camera_seen", {})
    present = dict(hms.camera_entries(hms_list))
    for cs in seen:
        if cs not in present and seen[cs] is None:
            seen[cs] = now
    ignored = _farm.get("hms_ignore") or ()
    new = []
    for cs, text in present.items():
        fresh = cs not in seen or (seen[cs] is not None and now - seen[cs] >= CAMERA_REARM_S)
        seen[cs] = None
        if fresh and hms.normalize_code(cs) not in ignored:
            new.append((cs, text))
    if not new:
        return
    cs, text = new[-1]
    for code, what in new:
        _record_hms(code, "common", what, action)
    name = _farm.get("_current_job_name") or ""
    if action == "warn":
        _log(f"📷 Möglicher Fehldruck: {text} ({cs}) — der Druck läuft weiter",
             en=f"📷 Possible failed print: camera message {cs} — the print goes on")
        await _notify(f"📷 Printloom — Möglicher Fehldruck\n{name}\n{text}\nDer Druck läuft weiter.")
        return
    _log(f"📷 Möglicher Fehldruck: {text} ({cs}) — Farm und Drucker halten an",
         en=f"📷 Possible failed print: camera message {cs} — farm and printer pause")
    _record_event("error", name, f"HMS {cs}")
    _halt("camera_warning", text, pause=True)
    if state != "PAUSE":        # der Drucker hält je nach Einstellung schon selbst an
        await _send_print_cmd("pause")
    await _notify(f"📷 Printloom — Möglicher Fehldruck, angehalten\n{name}\n{text}"
                  + _handgriff("camera_warning"))


async def _sleep_while_paused() -> None:
    """Nur warten: anders als _wait_while_paused bleibt ein Hinweis-Banner stehen."""
    while _farm["paused"] and not _farm["stopping"]:
        await asyncio.sleep(0.5)


async def _end_prep(task: Optional[asyncio.Task]) -> None:
    """Vorstart beenden: Eine begonnene Fahrt läuft zu Ende, danach kommt keine mehr."""
    if task is None:
        return
    _farm["_prep_stop"] = True
    while not task.done() and _farm.get("_prep_moves"):
        await asyncio.sleep(0.2)
    if not task.done():
        task.cancel()
        _log("⚡ Vorstart abgebrochen", en="⚡ Pre-start cancelled")
    result = (await asyncio.gather(task, return_exceptions=True))[0]
    if isinstance(result, _MoveTimeout):
        raise result


async def _run_prep(steps: list, slot: str, device: Device):
    _farm["_prep_stop"] = _farm["_prep_moves"] = False
    _farm["_prep_incomplete"] = True      # bis alle Schritte ohne Fehler durch sind
    try:
        _farm["_prep_incomplete"] = not await _prep_steps(steps, slot, device)
    finally:
        _farm["_prep_moves"] = False


async def _prep_steps(steps: list, slot: str, device: Device) -> bool:
    """→ True, wenn jeder Schritt ohne Fehler lief."""
    complete = True
    rack_num, slot_num = _slot_vars(slot)
    # Vorstart greift nie (prep_allowed): Quelle nur, falls ein Schritt sie nennt.
    stack_rack, stack_slot = _stack_vars_lazy(" ".join(str(st.get("value") or "") for st in steps))
    for step in steps:
        # Vor JEDEM Schritt: In der Pause sind Handfahrten erlaubt, der Vorstart darf
        # den Arm dann nicht losschicken.
        _farm["_prep_moves"] = False
        await _sleep_while_paused()
        if _farm["stopping"] or _farm.get("_prep_stop"):
            return False
        val = _subst(step.get("value"), rack_num, slot_num, stack_rack, stack_slot)

        async def one():
            nonlocal complete
            if _farm["stopping"] or _farm.get("_prep_stop"):    # auch nach einer Haltepause
                complete = False
                return
            t = step.get("type", "")
            _farm["_prep_moves"] = t != "delay"
            if t == "macro":
                _log(f"▶ {val}", en=f"▶ {val}")
                await _do_macro(val)
            elif t in ("klipper_gcode",):
                _assert_klipper_gcode_ok(val)
                _log(f"▶ {step.get('label', val[:30])}", en=f"▶ {step.get('label', val[:30])}")
                await _do_macro(val)   # Klipper HTTP blocks until movement complete
            elif t == "app_op":
                # Printloom-Op auch im Vorstart (z. B. move_to_printer ⏱) — wie im
                # normalen app_op-Zweig, aber ohne Magazin-/Fach-Buchhaltung (Vorstart
                # positioniert nur; Griffe gehören nicht in die Vorpositionierung).
                op = (val or "").strip().lower()
                if op in _motion.APP_OP_KEYS:
                    rk, sl = (int(stack_rack), int(stack_slot)) if op in ("grab", "grab_magazine") else \
                             (int(rack_num), int(slot_num)) if op == "store" else (1, 1)
                    geom = _farm.get("geometry") or _load_farm_geometry()
                    _log(f"▶ Printloom-Op: {op}", en=f"▶ Printloom op: {op}")
                    await _do_macro(_motion.build_op(geom, op, rack=rk, slot=sl,
                                                     printer=_farm_printer(geom)))
                else:
                    complete = False
                    _log(f"Warnung Vorstart: unbekannte Printloom-Op {op!r}", en=f"Warning pre-start: unknown Printloom op {op!r}")
            elif t == "gcode":
                await _arm_gate()
                await _do_bambu_gcode(val, device)
            elif t == "delay":
                await asyncio.sleep(float(step.get("seconds", 0)))

        try:
            await _redo(one)
        except _MoveTimeout:
            # Eine hängende Vorstart-Fahrt ist kein Warnfall: Der Arm steht an
            # unbekannter Stelle. Keine weiteren Fahrten; _wait_print wirft das am
            # Druckende weiter, damit die Strategie „Bewegung hängt" greift.
            _log("⏱ Vorstart-Bewegung hängt — keine weiteren Vorstart-Fahrten", en="⏱ Pre-start move hangs — no further pre-start moves")
            raise
        except Exception as e:
            complete = False
            _log(f"Warnung Vorstart: {e}", en=f'Warning pre-start: "{e}"')
    _log("⚡ Vorstart fertig.", en="⚡ Pre-start done.")
    return complete


async def _stop_print_for_skip() -> None:
    """Einen Druck, den die Farm überspringt, am Drucker auch abbrechen."""
    await _send_print_cmd("stop")
    _log("⏹ Druck am Drucker abgebrochen — Platte vor dem nächsten Job entnehmen", en="⏹ Print cancelled on the printer — remove the plate before the next job")


# So lange muss ein FINISH ohne gesehenen Druckstart stehen bleiben, bevor die Farm
# darüber urteilt (der Drucker braucht nach dem Startbefehl einen Moment).
FINISH_GRACE_S = 60.0
SELF_PAUSE_S = 120.0      # so lange darf der Drucker selbst pausieren, bevor die Farm sich meldet


def _note_sent_print(job: dict, device, name: str, height_mm: Optional[float] = None) -> None:
    """Vor dem Startbefehl merken, was gesendet wird und was der Drucker davor meldete."""
    note_bed_print(device, name, height_mm)
    # Vor dem Start speichern: Nach einem Neustart gälte sonst die Höhe des vorigen Drucks.
    if _persist_state() is False:
        raise RuntimeError(STATE_UNSAVED)
    raw = printer_link.last_status(device) or {}
    _farm["_sent_print"] = {"job_id": job.get("id"), "name": name,
                            "before": (raw.get("print") or {}).get("subtask_name")}


def _finish_is_ours(job: dict, report: dict) -> bool:
    """Gehört das FINISH nachweislich zum eben gesendeten Druck? Nur wenn der Drucker
    jetzt dessen Namen meldet und davor nachweislich einen anderen hatte — bei zweimal
    derselben Datei beweist der Name nichts."""
    sent = _farm.get("_sent_print") or {}
    return (sent.get("job_id") == job.get("id") and sent.get("before") is not None
            and sent["before"] != sent.get("name")
            and report.get("subtask_name") == sent.get("name"))


async def _hold_failed_plate(job: dict, used: bool, can_swap: bool) -> str:
    """Nach einem Fehldruck anhalten, bis entschieden ist, was mit der Platte geschieht.
    → „clean“ (darauf neu drucken), „swap“ (der Arm tauscht sie), „removed“ (von Hand weg).
    Bis v1.1.102 druckte „Fortsetzen“ ohne Nachfrage auf die Reste."""
    _log("🔴 Druck fehlgeschlagen — pausiert (Strategie)", en="🔴 Print failed — paused (strategy)")
    if _needs_hand(job):
        can_swap = False
    _farm["_failed_plate"] = {"ask": used, "can_swap": can_swap, "choice": None}
    try:
        _halt("print_failed", "Druck fehlgeschlagen — wählen, was mit der Platte geschieht" if used
              else "Druck fehlgeschlagen — prüfen, dann fortsetzen (neuer Versuch)", pause=True)
        await _notify(f"🔴 Printloom — Druck fehlgeschlagen, pausiert\n{job['fileName']}"
                      + _handgriff("print_failed"))
        await _wait_while_paused()
        choice = _farm["_failed_plate"]["choice"]
    finally:
        _farm.pop("_failed_plate", None)
    if (_farm.get("bed") or "empty") == "empty":
        return "removed"
    if choice == "swap":
        return "swap"
    if used:
        # Vom Nutzer angesehen und für sauber erklärt: wie eine eben eingelegte leere Platte.
        _note_plate(_farm.get("bambu_id"))
        _set_bed("plate")
        _log("✓ Bestätigt — die Platte ist sauber", en="✓ Confirmed — the plate is clean")
    return "clean"


def _must_choose_plate() -> bool:
    """Wartet die Farm auf die Entscheidung über die Platte eines Fehldrucks?"""
    p = _farm.get("_failed_plate")
    return bool(p and p["ask"] and not p["choice"] and (_farm.get("bed") or "empty") != "empty")


async def _recover_failed_plate(job: dict, device: Device, poll_sec: int, min_min: int,
                                fail_steps: list) -> bool:
    """Fehlgeschlagene Platte bergen: Z200, Tür öffnen, auswerfen, einlagern. Ohne das lüde
    der nächste Zyklus blind auf die alte Platte. False: jemand hat sie herausgenommen."""
    if _needs_hand(job):
        await _hold_tall_print(job)
        return False
    _log("🔴 Druck fehlgeschlagen — Auswurf-Sequenz (Platte bergen)…", en="🔴 Print failed — eject sequence (recovering the plate)…")
    # Bergung nach der JETZT gespeicherten Sequenz — wurde während des Drucks etwa ein
    # Abkühl-Schritt eingefügt, gilt er auch hier.
    now = _read_sequences()
    steps = (_eject_recovery_steps(now["seq_next"]) if now else None) or fail_steps
    # Ohne Fach (FAILED vor der ersten Restzeit-Meldung) würde das Einlagern abbrechen:
    # erst ein Fach suchen, wie bei FINISH.
    if job.get("slot") in (None, "", "1-0"):
        await _assign_slot_for_height(job, job.get("object_height_mm") or 0.0)
    try:
        await _exec_sequence(steps, job, device, False, poll_sec, min_min, [], [])
    except (_MoveTimeout, _RestartJob):
        # Arm hängt: nicht als „Auswurf misslungen" verbuchen, die Farm hat dafür eine
        # eigene Pause mit Neu-Homen (bis v1.1.54 hier verschluckt).
        raise
    except _TakenByHand:
        return False              # schon bestätigt: nicht ein zweites Mal danach fragen
    except Exception as e:
        if isinstance(e, RuntimeError) and str(e) == "Gestoppt":
            raise
        # Auswurf misslungen → NICHT blind weiterfahren (Kollisionsgefahr) → pausieren.
        _log(f"🛑 Auswurf-Sequenz fehlgeschlagen: {e} — pausiert", en=f'🛑 Eject sequence failed: "{e}" — paused')
        _halt("eject_failed", f"Auswurf nach Druckfehler misslungen ({e}) — Platte "
                              "manuell entnehmen, dann fortsetzen", pause=True)
        await _notify(f"🛑 Printloom — Auswurf misslungen\n{job['fileName']}\n{e}"
                      + _handgriff("eject_failed"))
        await _wait_while_paused()
        # „Fortsetzen" heißt hier: Platte ist von Hand entnommen. Sonst stünde Greifer/Bett
        # weiter auf „unbekannt" bzw. „Druck", und das nächste Tor hielte die Farm grundlos
        # noch einmal an.
        _set_arm("none")
        _set_bed("empty")
        _log("✓ Fortgesetzt — Platte gilt als entnommen", en="✓ Resumed — plate counts as removed")
        return False
    return True


async def _wait_print(job: dict, device: Device, poll_sec: int, min_min: int,
                       prep_steps: list, fail_steps: list = []) -> bool:
    _set_job(job["id"], {"status": "printing"})
    _record_event("print_start", job.get("fileName", ""), f"Fach {job.get('slot', '')}")
    _log(f"Warte auf Druckende (Poll alle {poll_sec}s)…", en=f"Waiting for the print to finish (poll every {poll_sec}s)…")
    _farm["_hms_seen"] = set()  # reset HMS dedupe per print
    _farm["_camera_seen"] = {}
    _farm["_z_homed_on"] = None

    loop = asyncio.get_running_loop()
    prep_started = False
    idle_lost, lost = 0, False   # Drucker mitten im Druck im Leerlauf (Neustart, Stromausfall)
    confirmed = False       # der Nutzer hat den Druck nach einer Pause bestätigt
    prep_task: Optional[asyncio.Task] = None
    # Übernommen nach einem Neustart: Dass es unser Druck ist und er begonnen hat, ist
    # bewiesen (_adoptable).
    adopted = _farm.pop("_adopted_job", None) == job.get("id")
    was_running = adopted
    started = adopted            # seit dem Senden als laufend gesehen
    unproven_since = None        # erstes FINISH ohne gesehenen Start
    unproven_polls = 0
    max_pct = 0
    first_run = True
    seek_mm: Optional[float] = None      # Höhe, für die noch kein Fach frei war
    fail_count = 0
    reconn_fails = 0
    retries = 0
    idle_grace = 0  # consecutive IDLE polls before giving up (grace for slow print start)
    # Watchdog (1.1 Verbindung / 1.7 Fortschritt)
    conn_alarm   = bool(_farm.get("conn_alarm", True))
    stall_min    = int(_farm.get("progress_stall_min", 0) or 0)
    conn_alarmed = False
    last_pct_seen   = -1
    last_rem_seen   = 10**9
    last_progress_t = loop.time()
    stall_notified  = False
    self_paused_at, self_pause_told = None, False

    def new_attempt() -> None:
        """Neu gesendet: Nichts vom alten Versuch darf über den neuen urteilen. Sonst gälte er
        bei der ersten Abfrage als fertig, gescheitert oder unterbrochen."""
        nonlocal was_running, started, confirmed, lost, unproven_since, unproven_polls, idle_lost
        nonlocal max_pct, fail_count, idle_grace, last_pct_seen, last_rem_seen, last_progress_t, stall_notified
        was_running = started = confirmed = lost = stall_notified = False
        unproven_since, unproven_polls, idle_lost = None, 0, 0
        max_pct, fail_count, idle_grace = 0, 0, 0
        last_pct_seen, last_rem_seen, last_progress_t = -1, 10**9, loop.time()
        # Was der Drucker noch vom alten Versuch anzeigt, ist gemeldet. Alles andere zählt neu.
        rest = ((printer_link.last_status(device) or {}).get("print") or {}).get("hms") or []
        _farm["_hms_seen"] = {cs for cs, _, _ in hms.severe_entries(rest)}
        _farm["_camera_seen"] = {cs: None for cs, _ in hms.camera_entries(rest)}

    async def send_again() -> None:
        """Dieselbe Platte, neuer Versuch. In der Pause davor kann jemand eine Spule getauscht
        haben: Das Filament wird deshalb neu geprüft."""
        nonlocal prep_started, prep_task
        prep_started, prep_task = False, None        # der Vorstart gehört zum neuen Druckende
        use_ams = bool(_live("use_ams", True))
        _set_job(job["id"], {"status": "sending", "progress": 0, "remaining": 0})
        # Hält der Arm das Senden auf, wird nur gesendet, nicht das ganze Warten wiederholt.
        await _redo(lambda: _do_send_file(job, device, use_ams, check_filament=True))
        _set_job(job["id"], {"status": "printing"})
        new_attempt()
        _farm["_waits_for_print"] = True             # der Arm steht wieder: übernehmbar
        _persist_state()

    try:
        # Status kommt aus der EINEN persistenten Verbindung (bambu_manager); sie wird
        # hier nie geschlossen — auch nicht bei einem Abriss (paho verbindet selbst neu).
        while not _farm["stopping"]:
            if _farm["paused"]:
                while _farm["paused"] and not _farm["stopping"]:
                    await asyncio.sleep(0.5)
                # Nach manuellem Fortsetzen den Fortschritts-Watchdog neu scharf stellen.
                last_progress_t = loop.time()
                stall_notified = False
                self_paused_at, self_pause_told = None, False
            if _farm["stopping"]:
                break

            # Einstellungen, die WÄHREND des Drucks geändert werden, gelten ab dem
            # nächsten Abfragezyklus. Bis v1.1.33 wurden Takt, Mindestdruckzeit und
            # beide Watchdog-Werte einmal zu Beginn in lokale Variablen kopiert und
            # blieben für den ganzen Druck stehen.
            _refresh_live_settings()
            poll_sec   = max(1, int(_live("poll_interval", poll_sec)))
            min_min    = max(0, int(_live("min_print_minutes", min_min)))
            conn_alarm = bool(_live("conn_alarm", conn_alarm))
            stall_min  = int(_live("progress_stall_min", stall_min) or 0)

            await asyncio.sleep(poll_sec)
            if _farm["stopping"]:
                break

            try:
                # Bambu: über die EINE persistente Verbindung lesen — kein Connect/
                # Disconnect pro Poll über die gesamte Druckdauer. U1: frische HTTP-Abfrage.
                if not await loop.run_in_executor(printer_link.executor, printer_link.ensure, device):
                    raise ConnectionError("Drucker nicht erreichbar")
                await loop.run_in_executor(printer_link.executor, printer_link.request_pushall, device)
                await asyncio.sleep(1.5)
                conn = bambu_manager.connection_no(device)     # VOR dem Stand: im Zweifel die ältere
                raw = printer_link.last_status(device)

                if not raw:
                    raise ConnectionError("Keine Antwort vom Drucker")

                # Live-Status für die Steuerung/Dashboard cachen → die teilen sich die
                # persistente Verbindung der Farm, statt eine eigene aufzubauen. Der U1
                # hat seinen eigenen Status-Weg (routers/printer.py, Moonraker).
                if not printer_link.is_moonraker(device):
                    publish_live_status(raw, getattr(device, "id", None))

                _note_run()
                p = raw.get("print", {})
                state = p.get("gcode_state", "IDLE")
                pct   = p.get("mc_percent", 0)
                rem   = p.get("mc_remaining_time", 0)

                _set_job(job["id"], {"progress": pct, "remaining": rem})
                _log(f"Drucker: {state}  {pct}%{f'  ~{rem} min' if rem > 0 else ''}", en=f"Printer: {state}  {pct}%{f'  ~{rem} min' if rem > 0 else ''}")
                reconn_fails = 0
                conn_alarmed = False
                await _handle_hms(p.get("hms", []) or [])
                await _handle_camera_warning(p.get("hms", []) or [], state)

                # Der Drucker hält selbst an (Spule leer, Pause am Gerät). Die Farm wartet mit,
                # sagte das aber bis v1.1.102 niemandem: Nachts stand sie bis zum Morgen.
                if state == "PAUSE" and not _farm["paused"]:
                    last_progress_t = loop.time()       # sonst meldet der Wächter danach „Stillstand"
                    if self_paused_at is None:
                        self_paused_at = loop.time()
                    elif not self_pause_told and loop.time() - self_paused_at >= SELF_PAUSE_S:
                        self_pause_told = True
                        _log(f"⏸ Der Drucker hat angehalten ({pct}%) — am Drucker nachsehen. Die Farm macht "
                             "weiter, sobald er weiterdruckt",
                             en=f"⏸ The printer has paused ({pct}%) — check the printer. The farm continues as "
                                "soon as it prints again")
                        _record_event("error", job.get("fileName", ""), f"Drucker hat angehalten @ {pct}%")
                        await _notify(f"⏸ Printloom — Drucker hat angehalten\n{job.get('fileName', '')}\n"
                                      f"Der Druck steht bei {pct}% (z. B. Spule leer). Am Drucker nachsehen und "
                                      "dort fortsetzen; die Farm macht dann weiter.")
                elif state != "PAUSE":
                    self_paused_at, self_pause_told = None, False

                # Am U1 heißt PREPARE nur „Klipper arbeitet G-code ab", auch ohne Druck
                # (farm_print_status) — das beweist keinen Start.
                if state in printer_guard.BUSY_STATES and not (
                        state == "PREPARE" and printer_link.is_moonraker(device)):
                    started = True
                    unproven_since, unproven_polls = None, 0

                # FINISH oder FAILED ohne je gesehenen Lauf kann noch vom Druck davor stammen
                # (Start angenommen, aber nicht begonnen) — dann würfe der Arm die leere Platte
                # aus, womöglich während der Druck gerade anläuft. FAILED meldet der X1C auch
                # nach jeder reinen Homing-Datei; bis v1.1.97 war nur FINISH abgesichert.
                if state in ("FINISH", "FAILED") and not started:
                    if unproven_since is None:
                        unproven_since = loop.time()
                    unproven_polls += 1
                    if unproven_polls < 3 or loop.time() - unproven_since < FINISH_GRACE_S:
                        _log(f"⚠ {state} ohne gesehenen Druckstart — warte…",
                             en=f"⚠ {state} without a seen print start — waiting…")
                        continue
                    if not _finish_is_ours(job, p):
                        await _hold_until_resumed(
                            f"Der Drucker meldet {state}, ein Start dieses Drucks wurde aber nicht gesehen. "
                            + ("Am Drucker prüfen: Ist der Druck fertig, fortsetzen (die Platte wird "
                               "ausgeworfen). " if state == "FINISH" else
                               "Am Drucker prüfen: Ist der Druck gescheitert, fortsetzen (weiter wie "
                               "bei „Druck fehlgeschlagen“ eingestellt). ")
                            + "Wurde nicht gedruckt, die Farm stoppen",
                            f"⏸ Printloom — Druckstart nicht bestätigt\n{job.get('fileName', '')}",
                            cls="print_not_started")
                        # Während der Pause fragt niemand den Drucker ab: Der Druck kann angelaufen
                        # und gescheitert sein. Das Bett gilt deshalb nicht mehr als leer.
                        started = confirmed = True
                        continue
                    started = True              # kurzer Druck, am Namen erkannt

                if state == "RUNNING":
                    was_running = True
                    # Nach einem Abriss steht im Cache noch der Stand von davor (steady).
                    if isinstance(p.get("home_flag"), int) and p["home_flag"] & 4 and bambu_manager.steady(device):
                        _farm["_z_homed_on"] = conn
                    fail_count = 0
                    idle_grace = 0
                    if pct > max_pct:
                        max_pct = pct

                    # ── Fortschritts-Watchdog (1.7) — kein mc_percent-Fortschritt während
                    # RUNNING deutet auf Verstopfung/Extrusions-/Vorschubfehler hin. Greift
                    # erst wenn der Druck wirklich läuft (pct > 0), nicht beim Aufheizen. ──
                    progressed = pct > last_pct_seen or (rem > 0 and rem < last_rem_seen)
                    if progressed:
                        last_pct_seen = max(last_pct_seen, pct)
                        last_rem_seen = rem if rem > 0 else last_rem_seen
                        last_progress_t = loop.time()
                        stall_notified = False
                    elif stall_min > 0 and pct > 0 and not stall_notified \
                            and (loop.time() - last_progress_t) >= stall_min * 60:
                        stall_notified = True
                        _record_event("error", job.get("fileName", ""), f"Stillstand {stall_min}min @ {pct}%")
                        action = _estrat("progress_stall")
                        await _notify(f"🛑 Printloom — Stillstand erkannt\n{job.get('fileName','')}\n"
                                      f"Kein Fortschritt seit {stall_min} min bei {pct}% — mögliche Verstopfung"
                                      + ("" if action == "skip" else _handgriff("progress_stall")))
                        if action == "stop":
                            _log(f"🛑 Watchdog: Stillstand bei {pct}% — Farm wird gestoppt (Strategie)", en=f"🛑 Watchdog: stalled at {pct}% — farm stops (strategy)")
                            _halt("progress_stall", stop=True)
                        elif action == "skip":
                            _log(f"🛑 Watchdog: Stillstand bei {pct}% — Job übersprungen (Strategie)", en=f"🛑 Watchdog: stalled at {pct}% — job skipped (strategy)")
                            # Ohne Stopp druckte der Drucker weiter, während die Farm schon
                            # den nächsten Job vorbereitete. Das Bett bleibt „printing":
                            # Das Einlege-Tor hält den nächsten Job an, bis die Platte raus ist.
                            await _stop_print_for_skip()
                            raise RuntimeError(f"Stillstand seit {stall_min} min bei {pct}% — mögliche Verstopfung")
                        else:
                            _log(f"🛑 Watchdog: kein Druckfortschritt seit {stall_min} min bei {pct}% — pausiert", en=f"🛑 Watchdog: no print progress for {stall_min} min at {pct}% — paused")
                            _halt("progress_stall",
                                  f"Kein Druckfortschritt seit {stall_min} min ({pct}%) — "
                                  "Düse/Filament prüfen (mögliche Verstopfung), dann fortsetzen", pause=True)
                    if seek_mm is not None and await _assign_slot_while_printing(job, seek_mm):
                        seek_mm = None
                    if first_run and rem > 0:
                        total_layers = p.get("total_layer_num", 0)
                        layer_h      = job.get("layerHeightMm", 0.0)
                        unassigned   = job.get("slot", "1-1") == "1-0"
                        if total_layers > 0 and layer_h > 0:
                            first_run = False
                            # Derselbe Zuschlag wie beim Einreihen (#52): bis v1.1.48 ohne.
                            # Nie unter die Höhe aus der Datei: Bei variabler Schichthöhe ist
                            # Schichtzahl × nominale Höhe zu klein.
                            # Ist die Höhe bewiesen, zählt nur sie: Bei nacheinander gedruckten
                            # Teilen meldet der Drucker die Schichten aller Teile zusammen.
                            actual_h  = float(job.get("object_height_mm") or 0.0)
                            if not (job.get("height_exact") and actual_h > 0):
                                actual_h = max(actual_h, print_file.with_margin(
                                    total_layers * layer_h, (_rack_data() or {}).get("height_margin_pct", 15.0)))
                            _set_job(job["id"], {"estimatedMinutes": rem, "object_height_mm": actual_h})
                            if min_min > 0 and rem < min_min and not adopted:
                                await _stop_print_for_skip()
                                raise RuntimeError(
                                    f"Druckzeit {rem} min < Mindestdruckzeit {min_min} min — abgebrochen"
                                )
                            if unassigned:
                                # Rack was full at planning time — find a real slot now
                                if not await _assign_slot_while_printing(job, actual_h):
                                    seek_mm = actual_h
                            else:
                                # Use pre-planned slot — just update height
                                _rack_update(job["slot"], "printing", job.get("fileName", ""), object_height_mm=actual_h)
                                boeden = _levels(_rack_data(), job["slot"], actual_h)
                                _log(f"📏 Fach {job['slot']}: {actual_h:.0f}mm ({boeden} {'Boden' if boeden == 1 else 'Böden'})", en=f"📏 Slot {job['slot']}: {actual_h:.0f}mm ({boeden} {'level' if boeden == 1 else 'levels'})")
                        elif total_layers == 0 and rem > 0:
                            # total_layer_num not yet available — wait for next poll
                            pass
                        else:
                            # No layer height data — use pre-planned height from queue analysis
                            first_run = False
                            _set_job(job["id"], {"estimatedMinutes": rem})
                            if min_min > 0 and rem < min_min and not adopted:
                                await _stop_print_for_skip()
                                raise RuntimeError(
                                    f"Druckzeit {rem} min < Mindestdruckzeit {min_min} min — abgebrochen"
                                )
                            # Steht seit dem Job-Beginn fest (nie geraten); 1 mm gab es bis v1.1.48.
                            pre_h = job.get("object_height_mm") or 0.0
                            if unassigned:
                                if not await _assign_slot_while_printing(job, pre_h):
                                    seek_mm = pre_h
                            elif job.get("object_height_mm"):
                                _rack_update(job["slot"], "printing", job.get("fileName", ""), object_height_mm=pre_h)
                                _log(f"📏 Fach {job['slot']}: {pre_h:.0f}mm (aus Planung)", en=f"📏 Slot {job['slot']}: {pre_h:.0f}mm (from planning)")
                else:
                    if state != "FAILED":
                        fail_count = 0

                if not prep_started and state == "RUNNING" and rem > 0 and rem <= 1 \
                        and not _needs_hand(job):
                    prep_started = True
                    # Ab hier fährt der Arm neben dem Druck: nach einem Neustart nicht übernehmen.
                    _farm["_waits_for_print"] = False
                    _persist_state()
                    _log("⚡ ~1 min — Vorstart-Sequenz…", en="⚡ ~1 min — pre-start sequence…")
                    prep_task = asyncio.create_task(_run_prep(prep_steps, job["slot"], device))

                # Nur ein vollständiger Druck: Bis v1.1.97 reichten 90 %, und nach einem
                # Neustart des Druckers warf der Arm einen unfertigen Druck aus.
                idle_done = state == "IDLE" and was_running and (max_pct >= 100 or pct >= 99)
                if state == "IDLE" and was_running and not idle_done:
                    if lost:                # nach der Pause weiter im Leerlauf: gescheitert
                        state, fail_count = "FAILED", 1      # nach drei Abfragen und Pause gewiss
                    else:
                        idle_lost += 1
                        if idle_lost >= 3:
                            await _hold_until_resumed(
                                f"Der Drucker ist im Leerlauf, der Druck war erst bei {max_pct} %",
                                f"⏸ Printloom — Druck unterbrochen\n{job.get('fileName', '')}",
                                cls="print_lost")
                            lost = True
                        continue
                elif state in printer_guard.BUSY_STATES:
                    idle_lost, lost = 0, False
                if state == "FINISH" or idle_done:
                    if state != "FINISH":
                        _log(f"Druck fertig erkannt ({state} {pct}%, max {max_pct}%)", en=f"Print end detected ({state} {pct}%, max {max_pct}%)")
                    _set_bed("printed")
                    if _needs_hand(job):
                        # Auch kein Bild der Kamera abwarten: Der Druck bleibt ja liegen.
                        await _hold_tall_print(job)
                        raise _FinishedByHand("Druck fertig und von Hand entnommen")
                    # Spätestens jetzt ein Fach: Ein kurzer Druck ohne Restzeit-Meldung kam
                    # bis v1.1.48 mit „1-0" hier an, und der Arm legte in Fach 0 ab. Ohne
                    # freies Fach wartet die Platte im Drucker (wie bei „Regal voll").
                    if job.get("slot") in (None, "", "1-0"):
                        await _assign_slot_for_height(job, job.get("object_height_mm") or 0.0)
                    # Festes Zeitlimit: Eine Kamera, die nicht antwortet, hielt bis v1.1.44
                    # die ganze Farm an (der Auswurf wartete auf den Schnappschuss).
                    try:
                        snap = await asyncio.wait_for(capture_snapshot(device.id), 20)
                    except asyncio.TimeoutError:
                        snap = None
                        _log("📷 Snapshot übersprungen (Zeitlimit)", en="📷 Snapshot skipped (time limit)")
                    if snap:
                        _set_job(job["id"], {"snapshot": snap})
                        _log("📷 Snapshot gespeichert", en="📷 Snapshot saved")
                    if prep_task:
                        if not prep_task.done():
                            _log("Warte auf Vorstart-Sequenz…", en="Waiting for the pre-start sequence…")
                        try:
                            await prep_task
                        except _MoveTimeout:
                            raise
                        except Exception as e:
                            _log(f"Warnung Vorstart: {e}", en=f'Warning pre-start: "{e}"')
                    return prep_started

                if state == "FAILED":
                    fail_count += 1
                    if fail_count < 2:
                        _log(f"⚠ FAILED ({fail_count}/2) — warte…", en=f"⚠ FAILED ({fail_count}/2) — waiting…")
                        continue
                    # Der Vorstart führe sonst weiter, während der Arm die Platte birgt.
                    await _end_prep(prep_task)
                    max_retries = int(_farm.get("failed_retries",
                                                farm_settings.DEFAULTS["failed_retries"]) or 0)
                    # Nur wiederholen, solange noch nichts gedruckt wurde: Sonst druckt der
                    # zweite Versuch auf den Resten des ersten (Düse rammt das Teil).
                    # Zwischen zwei Abfragen kann der ganze Druck liegen: Auch was der Drucker
                    # beim Scheitern meldet, zählt als gedruckt.
                    printed = was_running or max_pct > 0 or confirmed or pct > 0 \
                        or (p.get("layer_num") or 0) > 0
                    if retries < max_retries and printed:
                        _log("⚠ Wiederholung übersprungen — die Platte ist nicht mehr leer", en="⚠ Retry skipped — the plate is no longer empty")
                        retries = max_retries
                    if retries < max_retries:
                        retries += 1
                        _log(f"⚠ Retry {retries}/{max_retries}…", en=f"⚠ Retry {retries}/{max_retries}…")
                        await send_again()
                        continue
                    _photo_of_error()        # jetzt, bevor der Arm die Platte holt
                    action = _estrat("print_failed")
                    if action == "stop":
                        _log("🔴 Druck fehlgeschlagen — Farm wird gestoppt (Strategie)", en="🔴 Print failed — farm stops (strategy)")
                        _halt("print_failed", stop=True)
                        await _notify(f"🔴 Printloom — Druck fehlgeschlagen, Farm gestoppt\n{job['fileName']}"
                                      + _handgriff("print_failed"))
                        raise RuntimeError("Gestoppt")
                    if action == "pause":
                        choice = await _hold_failed_plate(job, printed or started, bool(fail_steps))
                        if choice == "removed":
                            raise _RestartJob("Platte von Hand entnommen — der Job beginnt neu")
                        if choice == "swap":
                            if not await _recover_failed_plate(job, device, poll_sec, min_min, fail_steps):
                                raise _RestartJob("Platte von Hand entnommen — der Job beginnt neu")
                            raise _PlateSwapped("Fehldruck ausgeworfen & eingelagert — der Job beginnt neu")
                        # Saubere Platte: erneut senden und weiter beobachten.
                        retries = 0
                        fail_count = 0
                        await send_again()
                        continue
                    if action == "eject" and fail_steps:
                        await _notify(f"🔴 Printloom — Druck fehlgeschlagen\n{job['fileName']}\n"
                                      + ("Platte bleibt im Drucker, der Druck ist zu hoch." if _needs_hand(job)
                                         else "Platte wird ausgeworfen & eingelagert, dann weiter."))
                        if not await _recover_failed_plate(job, device, poll_sec, min_min, fail_steps):
                            raise RuntimeError("Druck fehlgeschlagen (FAILED) — Platte von Hand entnommen")
                        raise _EjectRecovered(
                            "Druck fehlgeschlagen (FAILED) — Platte ausgeworfen & eingelagert")
                    # skip: Job als Fehler markieren, nächster Job. ACHTUNG: die fehlgeschlagene
                    # Platte bleibt im Drucker — der nächste Zyklus lädt darauf. Nur wählen, wenn
                    # die Platte manuell entnommen wird. Sichere Alternative: 'eject'.
                    raise RuntimeError("Druck fehlgeschlagen (FAILED)")

                # Nach der Bestätigung auch mit altem Fortschritt: Tippt der Nutzer den Fehler am
                # Drucker weg, wartete die Schleife sonst ohne Ende und ohne Meldung.
                if state == "IDLE" and (pct == 0 or confirmed) and not was_running:
                    idle_grace += 1
                    if idle_grace >= 3:
                        raise RuntimeError("Drucker dauerhaft IDLE — abgebrochen")
                    _log(f"⚠ Drucker noch IDLE — warte auf Druckstart ({idle_grace}/3)…", en=f"⚠ Printer still IDLE — waiting for the print to start ({idle_grace}/3)…")

            except RuntimeError:
                raise
            except Exception as e:
                reconn_fails += 1
                if reconn_fails >= 5:
                    action = _estrat("connection_lost")
                    if action == "stop":
                        _log("⚠ Verbindung dauerhaft unterbrochen — Farm wird gestoppt (Strategie)", en="⚠ Connection lost for good — farm stops (strategy)")
                        _halt("connection_lost", stop=True)
                        raise RuntimeError("Gestoppt")
                    if action == "pause":
                        _log("⚠ Verbindung dauerhaft unterbrochen — pausiert (Strategie)", en="⚠ Connection lost for good — paused (strategy)")
                        _halt("connection_lost", "Verbindung zum Drucker verloren — prüfen, dann fortsetzen",
                              pause=True)
                        while _farm["paused"] and not _farm["stopping"]:
                            await asyncio.sleep(0.5)
                        if _farm["stopping"]:
                            raise RuntimeError("Gestoppt")
                        _clear_error()
                        reconn_fails = 0
                        conn_alarmed = False
                        continue
                    # skip (Default): Job als Fehler markieren, nächster Job
                    raise RuntimeError(f"Verbindung dauerhaft unterbrochen ({reconn_fails}×)")
                # Verbindungs-Watchdog (1.1): einmaliger Alarm, sobald der Reconnect
                # mehrfach scheitert — der Druck läuft am Gerät weiter, nur die Brücke fehlt.
                if conn_alarm and reconn_fails >= 3 and not conn_alarmed:
                    conn_alarmed = True
                    await _notify("⚠ Printloom — Verbindung zum Drucker verloren\n"
                                  f"{job.get('fileName','')}\nReconnect läuft — Drucker/Netzwerk prüfen")
                _log(f"⚠ Verbindung unterbrochen ({reconn_fails}/5: {e}) — retry…", en=f'⚠ Connection interrupted ({reconn_fails}/5: "{e}") — retry…')

        raise RuntimeError("Gestoppt")
    finally:
        # Endet das Warten (Stopp, Fehler, Druckende), endet auch der Vorstart: Bis
        # v1.1.45 fuhr er nach einem Stopp weiter (N39). gather statt await: Das
        # CancelledError des Vorstarts landet im Ergebnis, ein Abbruch der Farm selbst
        # geht weiter nach oben.
        if prep_task is not None and not prep_task.done():
            prep_task.cancel()
            await asyncio.gather(prep_task, return_exceptions=True)
            _log("⚡ Vorstart abgebrochen", en="⚡ Pre-start cancelled")


# ── OTTOeject-Geometrie (opt-in: Farm sendet App-G-code statt Geräte-Macro) ──
def _load_farm_geometry() -> dict:
    """Gespeicherte Drucker-Geometrie (Drucker-Tab) lesen, Defaults aufgefüllt.
    Regalzahl/Fächer/Magazin-Fach global aus der Rack-Konfiguration überlagern.
    Ohne Datei → Defaults ohne use_gcode → Farm fährt wie bisher die Geräte-Macros."""
    # Streng: Bei kaputter Datei fiele die Farm still auf die Geräte-Macros zurück
    # (andere Bewegung als eingemessen). → BrokenFile, die Farm pausiert.
    g = _motion.merge_defaults(storage.read_json_checked(GEOMETRY_PATH, None, expect=dict))
    rack = None
    try:
        rack = rack_store.load()
        _motion.apply_rack_config(g, rack)
    except storage.BrokenFile:
        # Sonst führe die Farm mit Regalzahl/Fächern aus den Vorgaben statt der eigenen.
        raise
    except (OSError, ValueError, TypeError, KeyError) as e:
        if _rack_logic.is_mixed(rack):
            raise         # ohne Bauart je Regal führe der Arm alle wie Regal 1
        logger.warning(f"Rack configuration not applicable to the geometry: {e}")
    # Seit v1.1.8 gibt es keine zweite X-Quelle mehr: das Farm-Layout wird aus
    # genau dieser Geometrie abgeleitet, statt sie zu überlagern. Damit fahren
    # Test-Knopf (Drucker-Tab) und Farm garantiert dieselben Positionen.
    _motion.apply_layout(g, None)
    # Migration: die Einlege-Op hieß früher „load", jetzt „place" (Alias). Alte
    # Opt-in-/Override-Einträge übernehmen, damit eine aktivierte Einlege-Position
    # nicht still auf das Geräte-Macro zurückfällt.
    for key in ("use_gcode", "gcode_override"):
        d = g.get(key)
        if isinstance(d, dict) and d.get("load") is not None and d.get("place") is None:
            d["place"] = d["load"]
    return g


def _farm_printer(geom: dict = None):
    """Welcher Drucker-Block gehört zum laufenden Gerät (seit v1.1.9 mehrere möglich)?

    Der Zyklus bedient GENAU EINEN Drucker (den aus dem Start-Aufruf). Steht in der
    Geometrie ein Block mit genau dieser Geräte-ID, fährt die Farm dessen Positionen —
    sonst den ersten. Ohne diese Zuordnung würde ein zweiter Drucker die Koordinaten
    des ersten fahren, und das ist ein Crash, kein Schönheitsfehler."""
    try:
        geom = geom or _farm.get("geometry") or _load_farm_geometry()
        return _farm_printer_of(_motion.printer_list(geom), _farm.get("bambu_id"))
    except storage.BrokenFile:
        raise
    except Exception as e:
        # None hieße stillschweigend „erster Drucker" — bei zweien der falsche.
        raise RuntimeError(f"Drucker-Geometrie nicht lesbar ({e})") from e


def farm_printer_id() -> Optional[int]:
    """Geräte-ID des Druckers, den die Farm bedient: im Lauf der gestartete, sonst
    der des Drucker-Blocks, den sie fahren würde. None = keinem Gerät zugeordnet.
    Für das OrcaSlicer-Plugin (Spulen-Check, Geräte-Tab, Übersicht): Bis v1.1.54
    zeigte es den ersten Bambu der Datenbank, bei zwei Druckern womöglich den falschen."""
    if _farm.get("running") and _farm.get("bambu_id") is not None:
        return int(_farm["bambu_id"])
    try:
        geom = _load_farm_geometry()
        block = _motion.printer_block(geom, _farm_printer(geom)) or {}
    except (storage.BrokenFile, RuntimeError) as e:
        logger.warning(f"Farm printer not determinable: {e}")
        return None
    did = block.get("device_id")
    return int(did) if did is not None else None


def farm_device(db, bambu_only: bool = False):
    """Das Gerät der Farm (farm_printer_id), sonst der erste Bambu. Eine Stelle für
    Crash-Check (Bettbreite), OrcaSlicer-Plugin und Bibliothek. Seit v1.1.87 kann es
    ein Snapmaker U1 sein; das OrcaSlicer-Plugin spricht nur Bambu (bambu_only)."""
    types = (PrinterType.BAMBU_LAB,) if bambu_only else printer_link.FARM_PRINTER_TYPES
    q = db.query(Device).filter(Device.device_type.in_(types))
    fid = farm_printer_id()
    if fid is not None:
        d = q.filter(Device.id == fid).first()
        if d is not None:
            return d
        logger.warning(f"Farm printer {fid} not in the device list — taking the first one")
    return q.filter(Device.device_type == PrinterType.BAMBU_LAB).first() or q.first()


async def _crash_gate(job: dict, device) -> None:
    """Vor dem ersten Schritt eines Jobs: Ragt der Druck in die Bahn des OTTOeject?
    Riskant oder nicht prüfbar → Strategie „crash_risk" (Vorgabe: nicht drucken). Es
    hat sich noch nichts bewegt. Bis v1.1.59 druckte die Farm jede Datei; das „!"
    stand nur in der Bibliothek."""
    from app.routers import files as _files
    loop = asyncio.get_running_loop()
    res = await loop.run_in_executor(None, _files.crash_result, job.get("fileId"),
                                     job.get("plate"), crash_check.x_max_for(device))
    if res.get("crash_risk") is False and not res.get("unknown"):
        return
    grund = ("Kollisionsgefahr für den OTTOeject" if res.get("crash_risk")
             else f"Kollisions-Check nicht möglich ({res.get('error') or 'kein G-code'})")
    action = _estrat("crash_risk")
    if action == "ignore":
        _log(f"⚠ {job['fileName']}: {grund} — wird trotzdem gedruckt (Strategie „ignorieren“)", en=f'⚠ {job["fileName"]}: "{grund}" — printed anyway (strategy "ignore")')
        return
    if action == "stop":
        _log(f"🛑 {job['fileName']}: {grund} — Farm wird gestoppt (Strategie)", en=f'🛑 {job["fileName"]}: "{grund}" — farm stops (strategy)')
        _halt("crash_risk", stop=True)
        raise RuntimeError("Gestoppt")
    if action == "pause":
        await _hold_until_resumed(
            f"{job['fileName']}: {grund} — Datei prüfen; nach „Fortsetzen“ wird sie gedruckt",
            f"⏸ Printloom — {grund}\n{job['fileName']}", cls="crash_risk")
        if _farm.pop("_skip_job", False):
            raise RuntimeError("Job übersprungen")
        return
    await _notify(f"⚠ Printloom — nicht gedruckt\n{job['fileName']}\n{grund}")
    raise RuntimeError(f"Nicht gedruckt: {grund}")


def _assert_overrides_absolute() -> None:
    """Eigener G-code je Op (Drucker-Tab) mit G91/G92 lässt sich nicht prüfen; build_op
    lehnt ihn zur Laufzeit ab. Darum schon beim Start, nicht mitten im Zyklus."""
    try:
        errors = _geometry_check.check_geometry(_load_farm_geometry()).get("errors") or []
    except (storage.BrokenFile, RuntimeError, ValueError) as e:
        logger.warning(f"Geometry check at start not possible: {e}")
        return
    rel = [e for e in errors if e.get("code") == "relative_move_unchecked"]
    if rel:
        raise HTTPException(400, "Eigener G-code nicht prüfbar: " + "; ".join(e["message"] for e in rel[:3]))


def _refuse_geometry(messages: list) -> None:
    mehr = f" (und {len(messages) - 3} weitere)" if len(messages) > 3 else ""
    raise HTTPException(400, "Geometrie nicht fahrbar — im Drucker-Tab oder in der Regal-Konfiguration "
                             "korrigieren: " + "; ".join(messages[:3]) + mehr)


def _assert_drivable(bambu_id, seq_data: dict) -> Optional[str]:
    """Start nur, wenn alles fahrbar ist, was die Farm als Printloom-G-code fahren
    wird. Bis v1.1.101 fiel z. B. ein zu hohes Fach erst mit der fertigen Platte im
    Greifer auf. → Warnung zur Tür für das Log (nach dem Leeren des Logs), sonst None."""
    steps_new = _filter_disabled(seq_data.get("seq_new") or [])
    steps_next = _filter_disabled(seq_data.get("seq_next") or [])
    try:
        geom = _load_farm_geometry()
        printer = _farm_printer_of(_motion.printer_list(geom), bambu_id)
        ops = start_checks.driven_ops(steps_new + steps_next, geom, printer, _macro_kind)
        problems = start_checks.rack_problems(geom, rack_store.load(), ops)
        if ops and not problems:
            # Erst die echten Fahrten: Sie benennen auch eine Bewegung, die sich gar
            # nicht erzeugen lässt; die Strukturprüfung ergänzt, was keine Achse zeigt.
            problems = (start_checks.motion_problems(geom, start_checks.calls_for(ops, geom), printer)
                        or start_checks.structure_problems(geom, ops, printer))
        door = start_checks.door_at_eject(steps_new, steps_next, geom, printer, _macro_kind)
    except storage.BrokenFile:
        raise
    except Exception as e:
        logger.exception("Geometry check at start failed")
        raise HTTPException(400, f"Geometrie nicht prüfbar — Drucker-Tab prüfen ({e})")
    if problems:
        _refuse_geometry(problems)
    with_plate = start_checks.door_with_plate(steps_new, steps_next, geom, printer, _macro_kind)
    if with_plate:
        raise HTTPException(400, "In der Sequenz bewegt der Arm die Tür, während eine Platte am Greifer hängt — er "
                                 "stieße damit an. Den Tür-Schritt im Sequenz-Editor vor das Holen oder hinter das "
                                 "Ablegen der Platte schieben.")
    if door == "block":
        raise HTTPException(400, "Die Tür ist beim Auswerfen noch geschlossen — der Arm führe dagegen. "
                                 "Im Sequenz-Editor vor „Auswerfen“ den Schritt „Tür öffnen“ ergänzen.")
    return door


def _assert_compact_entry() -> None:
    """Kompakt-Regal ohne Einlege-Punkt: Das Ablegen scheiterte erst nach dem Auswerfen,
    mit der Platte im Greifer. Darum schon beim Start."""
    geom = _load_farm_geometry()
    stores = any(_motion.is_compact(_motion.for_rack(geom, r)) for r in _motion.real_racks(geom)
                 if _motion.content_of(geom, r) != _rack_logic.CONTENT_EMPTY)
    if stores and _motion.compact_entry(geom) is None:
        raise HTTPException(400, "Kompakt-Regal: Der Einlege-Punkt ist noch nicht eingemessen. "
                                 "Auf der Seite „Kalibrierung“ setzen, dann erneut starten.")


def _assert_bed_width_known(bambu_id, settings: dict) -> None:
    """Ohne Bettbreite ist jede Datei „nicht geprüft", und mit der Vorgabe „nicht
    drucken" erklärte die Farm in Sekunden die ganze Warteschlange zum Fehler."""
    strategie = (settings.get("error_strategy") or {}).get("crash_risk") or _ERROR_DEFAULTS["crash_risk"]
    if strategie == "ignore":
        return
    db = SessionLocal()
    try:
        device = db.query(Device).filter(Device.id == bambu_id).first()
    finally:
        db.close()
    if device is not None and crash_check.x_max_for(device) is None:
        raise HTTPException(400, "Druckermodell unbekannt — ohne Bettbreite prüft Printloom keine "
                                 "Kollisionszone. Modell unter Konfiguration → Geräte eintragen.")


def _assert_printer_geometry(bambu_id) -> None:
    """Start verweigern, wenn für DIESES Gerät kein Drucker-Block existiert und die
    Farm App-G-code fahren soll.

    Ohne diese Prüfung greift der Rückfall „erster Drucker" — der ist richtig, solange
    die Geometrie nur einen (noch keinem Gerät zugeordneten) Block hat. Sobald aber
    Blöcke MIT Geräte-Zuordnung existieren und keiner passt, ist das kein Rückfall
    mehr, sondern ein Griff an die falsche Maschine."""
    try:
        geom = _load_farm_geometry()
        blocks = _motion.printer_list(geom)
        assigned = [p for p in blocks if p.get("device_id") is not None]
        if not assigned or _farm_printer_of(blocks, bambu_id):
            return
        used = [o for o in _motion.PRINTER_OPS if _motion.op_uses_gcode(geom, o)]
        if not used:
            return          # Farm fährt hier ohnehin die Geräte-Macros
    except HTTPException:
        raise
    except Exception:
        return              # Prüfung darf den Start nie an sich selbst scheitern lassen
    raise HTTPException(
        400,
        "Für diesen Drucker sind im Drucker-Tab noch keine Positionen hinterlegt. "
        "Bitte dort den Abschnitt dieses Druckers einmessen und testen — sonst würde "
        "die Farm die Positionen eines anderen Druckers fahren.")


def moon_start_problems(geom: dict, block_id, steps: list, device_id=None) -> list:
    """Was hindert die Farm, einen Snapmaker U1 zu fahren? → Liste von Gründen.

    1. Er braucht einen EIGENEN Drucker-Block (block_id). Der Rückfall „erster Block"
       ist für ihn nie richtig: Die Vorlage dort stammt vom Bambu, der Arm führe in den
       U1 wie in einen X1C.
    2. Seine Positionen sind am Gerät eingemessen und bestätigt (`confirmed_for` = dieses
       Gerät). Ein neuer Block startet mit verschobenen Werten des Nachbarn — die wären
       ohne Bestätigung nicht von eingemessenen zu unterscheiden.
    3. Kein Sequenz-Schritt darf ein Geräte-Macro an den Drucker schicken, das nicht als
       Printloom-G-code läuft: Die Macros im OTTOeject kennen nur Bambu-Positionen."""
    if block_id is None:
        return ["Für den Snapmaker U1 sind im Drucker-Tab noch keine eigenen Positionen "
                "eingemessen. Dort den Abschnitt des U1 einmessen und testen — sonst führe der "
                "Arm die Positionen eines anderen Druckers."]
    block = _motion.printer_block(geom, block_id) or {}
    if device_id is not None and block.get("confirmed_for") != device_id:
        return ["Die Positionen des Snapmaker U1 sind noch nicht bestätigt. Im Drucker-Tab im "
                "Abschnitt des U1 alle Positionen einmessen, mit „Test“ anfahren und dann "
                "„Eingemessen und getestet“ drücken."]
    out, seen = [], set()
    for st in steps or []:
        if not isinstance(st, dict) or st.get("type") != "macro" or st.get("disabled"):
            continue
        kind = _macro_kind(str(st.get("value") or ""))
        if kind in _motion.PRINTER_OPS and kind not in seen and not _motion.op_uses_gcode(geom, kind, block_id):
            seen.add(kind)
            out.append(f"Sequenz-Schritt „{st.get('label') or st.get('value')}“ fährt ein Geräte-Macro "
                       f"({kind}) — am U1 nur mit Printloom-Positionen. Im Drucker-Tab für den U1 "
                       f"„{kind}“ auf Printloom-G-code stellen oder den Schritt als Printloom-Op anlegen.")
    return out


def _assert_moon_ready(bambu_id, seq_data: dict) -> None:
    """Start mit einem U1 nur mit eigenen Positionen und ohne Bambu-Macros (siehe
    moon_start_problems). Für einen Bambu ändert sich nichts."""
    db = SessionLocal()
    try:
        device = db.query(Device).filter(Device.id == bambu_id).first()
        moon = bool(device and printer_link.is_moonraker(device))
    finally:
        db.close()
    if not moon:
        return
    try:
        geom = _load_farm_geometry()
    except storage.BrokenFile:
        raise
    block = _farm_printer_of(_motion.printer_list(geom), bambu_id)
    steps = list(seq_data.get("seq_new") or []) + list(seq_data.get("seq_next") or [])
    problems = moon_start_problems(geom, block, steps, device_id=int(bambu_id))
    if problems:
        raise HTTPException(400, " ".join(problems[:3]))


def _farm_printer_of(blocks, bambu_id):
    if bambu_id is None:
        return None
    for p in blocks:
        if p.get("device_id") is not None and int(p["device_id"]) == int(bambu_id):
            return p["id"]
    return None


def _assert_klipper_gcode_ok(script: str) -> None:
    """Eigener G-code eines Schritts vor dem Senden durch die Achsprüfung — wie jede
    Printloom-Op in build_op. Bis v1.1.59 ging er ungeprüft an Klipper (auch relativ,
    mit G91, wo sich das Ziel gar nicht prüfen lässt)."""
    geom = _farm.get("geometry") or _load_farm_geometry()
    errors = [p for p in _geometry_check.check_script(script, geom, "klipper_gcode")
              if p.get("severity") == "error"]
    if errors:
        raise _geometry_check.GeometryError(errors)


def hand_plate(kinds, done: bool = False) -> None:
    """Handfahrten buchen keine Platte, aber wer gerade von Hand gegriffen hat, hat wohl eine
    am Arm. Vor der Fahrt (`done=False`) zählt Greifen, danach Ablegen. Was mit einzelnen
    Schritten der Tasten geschieht, weiß Printloom nicht."""
    greift, legt = {"grab", "grab_magazine", "eject"}, {"store", "place"}
    kinds = [k for k in kinds if k in greift | legt]
    if not done and greift & set(kinds):
        set_hand_plate(True)
        if ("eject" in kinds and _farm.get("bed") in ("printing", "printed")
                and (_farm.get("arm") or {}).get("holding", "none") == "none"):
            # Der Druck kommt aus dem Drucker an den Greifer: Bestätigt jemand danach das Bett
            # als leer, wüsste sonst niemand mehr von ihm.
            _set_arm("unknown", "", _bed_job())
    elif done and kinds and kinds[-1] in legt:       # die Reihenfolge im G-code entscheidet
        set_hand_plate(False)


STORE_NEEDS_SLOT = ("Am Greifer kann ein Druck hängen, und der Befehl nennt kein Fach — bitte RACK= und SLOT= "
                    "angeben, damit das Fach als belegt gilt")


def hand_store(slots, inside: bool = False) -> None:
    """Vor einem Ablegen von Hand: Kann der Druck eines Farmlaufs am Greifer hängen, wird das
    Zielfach gesperrt. Die Farm weiß nichts von der Ablage und hielte es später für frei, ob
    nach einem Absturz, einem Stopp oder in der Pause. Beim Einmessen mit leeren Platten
    ändert sich nichts. `slots` leer: Ziel unbekannt, dann fährt der Arm nicht. `inside`: Der Arm
    steckt schon im Fach (Lösen, Herausfahren); dann nur sperren, sonst säße er dort fest."""
    # Liegt laut Buchung ein Druck der Farm im Drucker, kann er auch mit den Pfeiltasten an den
    # Greifer gekommen sein. Nur ein ausdrücklich gebuchter Direktdruck sperrt nichts: Der Arm
    # holt ihn nie. Ist unbekannt, wessen Druck dort liegt (alter Stand), wird gesperrt.
    farmdruck = (_farm.get("bed") in ("printing", "printed")
                 and (_bed_job() or not (_farm.get("bed_print") or {}).get("direct")))
    if (_farm.get("arm") or {}).get("holding", "none") not in ("printed", "unknown") and not farmdruck:
        return
    if not slots:
        raise HTTPException(409, STORE_NEEDS_SLOT)
    # Unlesbar heißt hier: gar nicht erst fahren (503), statt ohne Sperre abzulegen.
    data = rack_store.load() if rack_store.exists() else {}
    faecher = data.get("slots") or {}
    # Erst alle Ziele prüfen, dann sperren: Wird abgelehnt, hat sich auch im Regal nichts geändert.
    planned = _planned(data) if data else {}
    for slot in (s for s in slots if s in faecher and not inside):
        rack, fach = (int(x) for x in slot.split("-"))
        view = _rack_logic.rack_cfg(planned, rack)
        problem = _rack_logic.compact_top_problem(view, rack, fach, _hand_print_height()) \
            if _rack_logic.is_compact(view) else None
        if problem:
            if not _known_hand_height():     # abgelehnt wegen der angenommenen größten Höhe: so sagen
                problem = "top_limit_unknown", None
            raise HTTPException(409, store_room.room_text(problem, slot))
    for slot in slots:
        fach = faecher.get(slot)
        if not fach or fach.get("status") in ("done", "occupied"):
            continue
        # Auch ein schon gesperrtes: Der Druck ragt in die Fächer darüber.
        hoch, bisher = _hand_print_height(), float(fach.get("object_height_mm") or 0.0)
        if fach.get("status") != "locked" or hoch > bisher:
            _lock_hand_slot(slot, max(bisher, hoch))
    if _farm.get("_rack_todo"):         # Sperre nicht geschrieben: nicht ablegen
        raise HTTPException(507, "Das Zielfach konnte nicht als belegt gespeichert werden (Regal nicht gespeichert) — "
                                 "es hat sich nichts bewegt")


def _hand_print_height() -> float:
    """Wie hoch kann der Druck am Greifer sein? Er ragt in die Fächer darüber. Unbekannt ist
    nicht null: dann so hoch, wie der Arm höchstens holt."""
    mm = _known_hand_height()
    return mm if mm > 0 else max(end_limit_mm(), float((_farm.get("bed_print") or {}).get("height_mm") or 0.0))


def _known_hand_height() -> float:
    """Höhe des Drucks am Greifer, 0 = unbekannt."""
    load = _farm.get("_bed_load") or {}
    job_id = (_farm.get("arm") or {}).get("job_id") or _bed_job()
    job = next((j for j in _farm.get("jobs") or [] if j.get("id") == job_id), None) if job_id else None
    # Nur Angaben zu genau diesem Auftrag; die Höhe eines anderen Drucks wäre womöglich zu klein.
    return max(_print_height(job), float(load.get("mm") or 0.0) if job_id and load.get("job") == job_id else 0.0)


def _lock_hand_slot(slot: str, height_mm=None) -> None:
    _rack_update(slot, "locked", object_height_mm=height_mm)
    _log(f"🔒 Fach {slot} gilt als belegt — dort kann ein von Hand abgelegter Druck liegen. Fach prüfen und im "
         "Rack Manager freigeben",
         en=f"🔒 Slot {slot} counts as occupied — a print stored by hand may be in it. Check the slot and release it in "
            "the Rack Manager")


def gripper_empty_known() -> bool:
    """Hängt sicher nichts am Greifer? Unbekannt zählt wie „mit Platte“."""
    if _farm.get("_hand_plate"):
        return False
    holding = (_farm.get("arm") or {}).get("holding", "none")
    return holding == "none" or (holding == "unknown" and bool(_farm.get("_arm_was_empty")))


def note_pause_move() -> None:
    """Handfahrt in der Pause: Für die Farm ist der Greifer danach „unbekannt“, ihr Greif-Tor
    fragt nach. War er davor sicher leer, bleibt das für weitere Handfahrten bekannt; ein Griff
    von Hand setzt eigens _hand_plate."""
    empty = gripper_empty_known()
    gripper_uncertain()
    if empty:
        _farm["_arm_was_empty"] = True


GRIPPER_UNCLEAR = ("Am Greifer hängt eine Platte oder es ist unklar, ob er leer ist. Erst auf der Auto-Farm-Seite "
                   "klären, dann testen.")
GRIPPER_BY_HAND = ("Am Greifer kann eine Platte hängen, damit fährt der Arm nur zum Ablegen, zum Einlegen oder "
                   "zurück. Nachsehen: Ist der Greifer leer, auf der Seite Kalibrierung „Greifer ist leer“ "
                   "tippen, sonst erst ablegen oder abnehmen.")


def _hand_plate_on_magnet() -> bool:
    """Hat jemand von Hand eine Platte geholt und nicht abgelegt? Nur beim Magnet-Greifer."""
    return bool(_farm.get("_hand_plate")) and _motion.gripper_motion(_load_farm_geometry()) == "magnet"


def refuse_start_with_hand_plate() -> None:
    if _hand_plate_on_magnet():
        raise HTTPException(409, GRIPPER_BY_HAND)


def refuse_forward_with_plate() -> None:
    """Sperre vor jeder Handfahrt, die den Arm nach vorn bringt: Mit einer Platte darf er das
    nur am Ziel (Ablegen, Einlegen)."""
    if not gripper_empty_known():
        raise HTTPException(409, GRIPPER_BY_HAND if _farm.get("_hand_plate") else GRIPPER_UNCLEAR)


def set_hand_plate(holds: bool) -> None:
    if bool(_farm.get("_hand_plate")) == holds:
        return
    _farm["_hand_plate"] = holds
    if not _farm.get("recovery"):
        _persist_state()
        return
    _patch_state(hand_plate=holds)


def _patch_state(**fields) -> None:
    """Bei offenem unterbrochenem Lauf: ganz gespeichert ginge die Meldung verloren (siehe
    homed_by_hand), also nur diese Felder nachziehen."""
    try:
        state = storage.read_json_checked(STATE_PATH, None, expect=dict)
        if state:
            storage.write_json(STATE_PATH, {**state, **fields})
    except (OSError, storage.BrokenFile) as e:
        logger.warning(f"farm state field not saved: {e}")


def _macro_kind(val: str) -> Optional[str]:
    """Welche Arm-Operation ist dieses Geräte-Macro? (grab/store/eject/place/…), sonst None."""
    v = (val or "").strip().upper()
    if "GRAB_FROM_RACK" in v or v.startswith("GRAB_FROM_SLOT_"):
        return "grab"
    if "STORE_TO_RACK" in v or v.startswith("STORE_TO_SLOT_"):
        return "store"
    if v.startswith("OPEN_DOOR"):
        return "open_door"
    if v.startswith("CLOSE_DOOR"):
        return "close_door"
    if v.startswith("MOVE_TO_PRINTER"):
        return "move_to_printer"
    if v.startswith("EJECT_FROM"):
        return "eject"
    if v.startswith("PLACE_ONTO") or v.startswith("LOAD_ONTO"):
        return "place"   # place ist die kanonische Op; „load" ist nur ein Alias
    return None


def _macro_to_op(val: str, rack_num: str, slot_num: str, stack_rack: str, stack_slot: str):
    """Bekanntes Farm-Macro → (op, rack, slot) für ottoeject_motion.build_op, sonst None.
    Nur diese Operationen können opt-in als Printloom-G-code laufen; OTTOEJECT_HOME und
    PARK_OTTOEJECT bleiben immer Geräte-Macros."""
    kind = _macro_kind(val)
    if kind == "grab":
        return ("grab", int(stack_rack), int(stack_slot))
    if kind == "store":
        return ("store", int(rack_num), int(slot_num))
    return (kind, 1, 1) if kind else None


def _release_reserved(slot) -> None:
    """Ein Fach nach einem Job-Fehler freigeben — aber nur, wenn es für den Druck
    reserviert war („printing"). Bis v1.1.64 gab die Farm jedes Fach des Jobs frei,
    auch eines, in dem schon eine Platte lag; der nächste Job legte dann darauf ab."""
    slot = str(slot or "")
    if slot in ("", "1-0"):
        return
    status = ((_rack_data() or {}).get("slots") or {}).get(slot, {}).get("status")
    if status == "printing":
        _rack_update(slot, "free")
    elif status not in (None, "free"):
        _log(f"⚠ Fach {slot} bleibt „{status}“ (war nicht für diesen Job reserviert)", en=f'⚠ Slot {slot} stays "{status}" (was not reserved for this job)')


def _assert_store_slot(job: dict) -> None:
    """Vor dem Einlagern: Hat der Job ein echtes Fach? Bis v1.1.48 legte der Arm auch
    nach „1-0" (Platzhalter ohne Fach) ab. Dann lieber: Platte bleibt im Greifer, der
    Job endet als Fehler, das Greif-Tor hält den nächsten an."""
    slot = str(job.get("slot") or "")
    data = _rack_data() or {}
    if slot in ("", "1-0") or slot not in (data.get("slots") or {}):
        raise RuntimeError(f"Kein gültiges Ablagefach ({slot or 'keins'}) — Platte bleibt im Greifer")
    rack, fach = (int(x) for x in slot.split("-"))
    if _rack_logic.source_is_magazine(data, rack, fach):
        raise RuntimeError(f"Fach {slot} ist das Magazin — Platte bleibt im Greifer")
    if not _rack_logic.takes_prints(data, rack):
        raise RuntimeError(f"Regal {rack} nimmt keine Drucke auf — Platte bleibt im Greifer")
    status = (data.get("slots") or {}).get(slot, {}).get("status")
    if status != "printing":
        # Nur in ein Fach, das für genau diesen Druck reserviert ist.
        raise RuntimeError(f"Fach {slot} ist nicht reserviert („{status}“) — Platte bleibt im Greifer")


def _store_blocker(job: dict) -> Optional[tuple]:
    """rack_logic.store_blocker für das reservierte Fach: dieselbe Prüfung wie bei der Fachwahl,
    mit dem, was jetzt im Regal liegt. Reserviert wird bei Druckbeginn, und bis zum Einlagern kann
    jemand dort eine Platte ablegen (bis v1.1.97 lagerte der Arm trotzdem ein)."""
    data = _planned(_rack_data() or {})
    try:
        rack, fach = (int(x) for x in str(job.get("slot")).split("-"))
    except ValueError:
        return None
    if f"{rack}-{fach}" not in (data.get("slots") or {}):
        return None
    # Die Höhe, mit der das Fach gewählt wurde: Eine spätere, gröbere Schätzung sperrte sonst
    # ein Fach, das passt. Ohne bekannte Höhe darf im Kompakt-Regal nichts darüber liegen.
    height = job.get("reserved_height_mm") or job.get("object_height_mm")
    return _rack_logic.store_blocker(_rack_logic.rack_cfg(data, rack), rack, fach, height,
                                     _taken_slots(job.get("id")), _rack_logic.real_height(job, height))


def _blocked_above(job: dict) -> Optional[str]:
    """Das Fach, in dem etwas liegt, wo der Druck Platz braucht → Fach-ID oder None."""
    problem = _store_blocker(job)
    return problem[1] if problem and problem[0] == "blocked" else None


def _store_problem(job: dict) -> Optional[tuple]:
    """Warum der Arm den Druck jetzt nicht in sein Fach legen darf → (Meldung, Push) oder None."""
    problem = _store_blocker(job)
    if not problem:
        return None
    if problem[0] == "blocked":
        blocked = problem[1]
        return (f"Fach {blocked} ist belegt, der Arm braucht den Platz, um den Druck in Fach {job.get('slot')} zu legen",
                f"⏸ Printloom — Kein Platz am Ablagefach\nFach {blocked}")
    text = store_room.room_text(problem, job.get("slot"))
    return text, f"⏸ Printloom — Kein Platz am Ablagefach\n{text}"


async def _store_gate(job: dict) -> None:
    """Vor dem Einlagern: eigenes Fach reserviert und genug Platz darum?"""
    while True:
        if _farm.get("stopping"):
            raise RuntimeError("Gestoppt")
        if job.get("id") is not None and _farm.get("_print_taken") == job["id"]:
            _require_print("store", job)
        held = rack_store.holding()
        _assert_store_slot(job)
        problem = _store_problem(job)
        if not problem:
            return
        if held:
            await _await_release()
            continue
        await _hold_until_resumed(problem[0], problem[1], cls="slot_blocked")


def _reservation_lost(job: dict) -> Optional[tuple]:
    """Vor dem Auswerfen schon die Frage des Einlager-Tors (_assert_store_slot): Ist das Fach noch
    für diesen Druck reserviert? Sonst stünde der Arm mit ihm da. Nur für den laufenden Job eines
    Zyklus, der einlagert: Ohne Einlagern braucht es kein Fach."""
    if _farm.get("current_job_id") != job.get("id") or not any(
            start_checks.step_op(s, _macro_kind) == "store" for s in _filter_disabled(_farm.get("_cycle") or [])):
        return None
    try:
        _assert_store_slot(job)
    except RuntimeError:
        slot = str(job.get("slot") or "")
        text = ("Für diesen Druck ist kein Fach reserviert — nicht ausgeworfen" if slot in ("", "1-0")
                else f"Fach {slot} ist nicht mehr für diesen Druck reserviert — nicht ausgeworfen")
        return text, f"⏸ Printloom — Kein Platz am Ablagefach\n{text}"
    return None


def _move_reservation(job: dict, why: str) -> bool:
    """Der Druck liegt noch im Drucker, sein Fach passt nicht mehr: ein neues suchen und die
    Reservierung in EINEM Schreibvorgang umbuchen. False: keins passt oder nicht möglich."""
    height = job.get("reserved_height_mm") or job.get("object_height_mm")
    if not height or (_farm.get("bed") or "empty") == "empty":
        return False
    old, job_id = str(job.get("slot") or ""), job.get("id")
    try:
        _flush_rack()
        if not rack_store.exists():
            return False
        with rack_store.edit() as data:
            taken = _taken_slots(job_id)
            slots = data.get("slots") or {}
            entry = slots.get(old)
            # Nur die eigene Reservierung freigeben, nie einen Eintrag, den jemand geändert hat.
            own = bool(entry) and entry.get("status") == "printing" and old not in taken
            freed = {"status": "free", "object_height_mm": None, "file_id": None, "file_name": None}
            probe = {**data, "slots": {**slots, old: {**entry, **freed}}} if own else data
            new = _rack_logic.store_slot(_planned(probe), height, taken, _upcoming_heights(job_id),
                                         _rack_logic.real_height(job, height))
            if not new or (new == old and own):
                return False
            if own:
                entry.update(freed)
            slots[new].update(status="printing", file_name=job.get("fileName", ""), object_height_mm=height)
    except (storage.BrokenFile, OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        logger.warning(f"Moving the slot reservation failed: {e}")
        return False
    job.update(slot=new, reserved_height_mm=height)
    _set_job(job_id, {"slot": new, "reserved_height_mm": height})
    if _farm.get("current_job_id") == job_id:
        _farm["_current_job_slot"] = new
    _persist_state()
    _log(f"↪ Fach {old} passt nicht mehr ({why}) — Druck auf Fach {new} umgebucht",
         en=f'↪ Slot {old} no longer fits ("{why}") — the print was moved to slot {new}')
    return True


def _slot_changed_by_hand(job: dict) -> bool:
    """Steht im reservierten Fach inzwischen ein Eintrag, den die Farm nicht gemacht hat? Dann
    kann dort ein von Hand eingelagerter Druck liegen, und erst muss jemand nachsehen."""
    entry = ((_rack_data() or {}).get("slots") or {}).get(str(job.get("slot") or ""))
    return bool(entry) and entry.get("status", "free") not in ("free", "ready", "printing")


async def _eject_room_gate(job: dict, device) -> None:
    """Vor dem Auswerfen auch schon die Prüfungen fürs Einlagern: Solange die Platte im Drucker
    liegt, steht der Arm nicht mit ihr da, und die Farm kann noch ein anderes Fach nehmen. Von
    selbst bucht sie nur um, wenn das eigene Fach noch reserviert oder leer ist, sonst erst nach
    „Fortsetzen“: Ein von Hand eingelagerter Druck bliebe sonst unbemerkt."""
    moved = looked = False
    while True:
        await _eject_gates(device)
        held = rack_store.holding()     # vor dem Prüfen: Läuft die Frist dabei ab, kein Halt
        problem = _reservation_lost(job) or _store_problem(job)
        if not problem:
            return
        if held:                        # wie beim Einlager-Tor: erst die Frist abwarten
            await _await_release()
            continue
        if not moved and (looked or not _slot_changed_by_hand(job)) and _move_reservation(job, problem[0]):
            moved, looked = True, False      # einmal je Halt: Die neue Wahl wird gleich noch geprüft
            await _saved_gate()
            continue
        await _hold_until_resumed(problem[0], problem[1], cls="slot_blocked")
        moved, looked = False, True
        if (_farm.get("bed") or "empty") == "empty":
            raise _TakenByHand("Druck von Hand entnommen — nicht eingelagert")


def _mark_in_motion(op: Optional[str]) -> None:
    """Vor einer Fahrt mit Platte: Was der Greifer hält, ist unterwegs unbekannt.
    Bricht die Fahrt ab (Hänger, Klipper-Fehler, Notaus), steht so „unknown" statt
    des alten Stands; das Greif-Tor und der Hinweis nach dem Stopp fragen dann nach.
    Nach Erfolg bucht _book_op den neuen Stand (bis v1.1.54 blieb der alte stehen)."""
    _check_restart()
    _farm.pop("_before_mark", None)
    if op in ("grab", "grab_magazine", "store", "eject", "place", "load"):
        _farm["_before_mark"] = {k: dict(_farm[k]) if isinstance(_farm[k], dict) else _farm[k]
                                 for k in _MARKED if k in _farm}
        _farm["_before_mark"]["_sets_bed"] = op in ("place", "load")
        gripper_uncertain()
    if op in ("place", "load"):
        # Liegt die Platte nach einem Abbruch schon halb im Drucker, gilt das Bett als belegt.
        _set_bed("plate")


DOOR_WITH_PLATE = "Der Arm soll die Tür bewegen, hält aber noch eine Platte — abnehmen, dann fortsetzen"


async def _door_gate(op: Optional[str], geom: dict) -> None:
    """Die Tür bewegt der Arm mit weit vorgefahrenem Greifer. Mit einer Platte daran stieße er
    gegen Regal, Drucker oder Z-Turm. Gilt für den Magnet-Greifer und die eingebaute Bewegung."""
    if op in ("open_door", "close_door") and _motion.gripper_motion(geom) == "magnet" \
            and not _motion.op_override(geom, op, _farm_printer(geom)):
        arm = _farm.get("arm") or {}
        # Nach einer Handfahrt in der Pause steht dort „unknown“, die Platte steht in _moving_plate.
        before = ({"arm": dict(arm), "bed": _farm.get("bed") or "empty"}
                  if arm.get("holding") in ("empty", "printed") else
                  _farm.get("_moving_plate") if arm.get("holding") == "unknown" else None)
        if before:
            # Nimmt sie jemand ab, gibt es nichts mehr einzulegen oder einzulagern.
            await _plate_off_by_hand(op, before, DOOR_WITH_PLATE)
        await _gripper_gate("Tür öffnen" if op == "open_door" else "Tür schließen")


async def _standing_toolhead(with_config: bool = False) -> Optional[dict]:
    """Klippers `toolhead` des OTTOeject, aber nur wenn der Arm SICHER steht (kein Script
    mehr unterwegs, siehe control._arm_still) und währenddessen keine Handfahrt dazukam.
    Sonst None = unbekannt."""
    from app.routers import control
    db = SessionLocal()
    try:
        klipper = db.query(Device).filter(Device.device_type == PrinterType.KLIPPER).first()
        if not klipper or not klipper.is_active:      # Notaus: nichts an das Gerät senden
            return None
        moves = hand_moves()
        if not await control._arm_still(klipper):
            return None
        th = await control._toolhead(klipper)
        if with_config:
            th = {**th, "configured_accel": await control._configured_accel(klipper)}
        return th if hand_moves() == moves else None
    except HTTPException as e:
        logger.info(f"Arm position not readable, measured path: {e.detail}")
        return None
    finally:
        db.close()


async def _empty_arm(op: Optional[str], geom: dict) -> Optional[dict]:
    """Lage des sicher leeren, referenzierten, stehenden Arms vor dem Holen einer Platte
    (schnellere Armfahrten), sonst None: Dann fährt er den gemessenen Weg. EINE Funktion für
    Farm und Handfahrt."""
    def clear() -> bool:
        return not _farm.get("needs_home") and gripper_empty_known()

    if not _motion.wants_arm(geom, op) or not clear():
        return None
    # Bei offenem Merker liest sich die erhöhte Beschleunigung wie der alte Wert. Vorher UND
    # nachher fragen: Er kann während des Lesens entstehen oder verschwinden.
    raised = arm_accel.pending()
    f = _motion.clean_fast(geom.get("fast"))
    boost = f["accel"] and f["accel_value"] is not None
    th = await _standing_toolhead(with_config=boost) or {}
    arm = _motion.arm_from_toolhead(th)
    if arm and boost:
        # Liegt noch eine Erhöhung an und fehlt ihr Merker, gälte sie sonst als alter Wert:
        # Zurückgesetzt wird nie höher als auf den Wert aus Klippers Konfiguration.
        limit = th.get("configured_accel")
        arm["accel"] = min(arm["accel"], limit) if arm["accel"] and limit else None
    if arm is None or not clear():
        return None
    if raised or arm_accel.pending():
        arm["accel"] = None
    return arm


async def _empty_arm_y(op: Optional[str], geom: dict) -> Optional[float]:
    """Y des sicher leeren Arms vor „Vor Drucker fahren“, sonst None (dann ganz zurück). Eine
    nicht lesbare oder nicht referenzierte Lage ist unbekannt. Mit schnelleren Armfahrten
    muss der Arm außerdem sicher stehen (_standing_toolhead)."""
    def clear() -> bool:
        return not (_farm.get("needs_home") or _farm.get("bed") == "printing"
                    or not gripper_empty_known())

    if op not in ("move_to_printer", "move") or _motion.gripper_motion(geom) != "magnet" or not clear():
        return None
    from app.routers import control
    db = None
    try:
        if _motion.reads_arm_strictly(geom):
            th = await _standing_toolhead()
            if not th or not clear():
                return None
        else:
            db = SessionLocal()
            klipper = db.query(Device).filter(Device.device_type == PrinterType.KLIPPER).first()
            if not klipper:
                return None
            th = await control._toolhead(klipper)
        if "y" not in str(th.get("homed_axes") or "").lower():
            return None
        return float(th["position"][1])
    except (HTTPException, KeyError, IndexError, TypeError, ValueError) as e:
        logger.info(f"Arm position not readable, full pullback: {e}")
        return None
    finally:
        if db is not None:
            db.close()


def _has_door() -> bool:
    geom = _farm.get("geometry") or _load_farm_geometry()
    return _stress_service.has_door(geom, _farm_printer(geom))


def _cycle_shuts_door(cycle: list) -> bool:
    """Ist die Tür während des Drucks zu? (für einen Druck, den ein früherer Lauf begann)"""
    shut = False
    for s in _filter_disabled(cycle):
        if s.get("type") == "wait_print":
            break
        op = start_checks.step_op(s, _macro_kind)
        shut = op == "close_door" if op in ("open_door", "close_door") else shut
    return shut and _has_door()


def _cycle_opens_door_first(cycle: list) -> bool:
    """Öffnet der nächste Zyklus die Tür selbst, bevor er die Platte einlegt?"""
    for s in _filter_disabled(cycle):
        op = start_checks.step_op(s, _macro_kind)
        if op in ("place", "load"):
            break
        if op == "open_door":
            return True
    return False


def _door_note() -> Optional[str]:
    """Was mit der Tür geschehen soll, wenn jemand den Druck von Hand herausnimmt."""
    try:
        if not _has_door():
            return None
    except (storage.BrokenFile, ValueError, RuntimeError) as e:      # die Karte selbst muss erscheinen
        logger.warning(f"Door note not possible, geometry unreadable: {e}")
        return None
    return farm_help.NOTE_DOOR_CLOSE if _cycle_opens_door_first(_farm.get("_cycle") or []) \
        else farm_help.NOTE_DOOR_OPEN


def _book_op(op: Optional[str], job: dict, rack=None, slot=None) -> None:
    """EINE Stelle, die nach einer Arm-Operation Greifer, Druckbett und Fächer bucht,
    egal ob sie als Geräte-Macro oder als Printloom-Op lief. Bis v1.1.44 buchte der
    Macro-Weg Auswerfen und Einlegen gar nicht."""
    if op in ("grab", "grab_magazine", "place", "load", "eject", "store"):
        _count_work(moves=1)
    if op in ("open_door", "close_door"):
        _farm["_door_shut"] = op == "close_door" and _has_door()
    elif op in ("grab", "grab_magazine"):
        _after_grab(job, rack, slot)
    elif op == "store":
        _after_store(job)
    elif op == "eject":
        # Fertige Platte kommt aus dem Drucker → sie hängt jetzt am Arm, das Bett ist frei.
        _farm["_door_shut"] = False          # der Arm kam hindurch, egal wer sie geöffnet hat
        _set_arm("printed", "", job.get("id"))
        _farm.pop("_print_taken", None)
        _set_bed("empty")
    elif op in ("place", "load"):
        # Leere Platte ist im Drucker abgesetzt → Arm frei, auf dem Bett liegt sie.
        _set_arm("none")
        _note_plate(_farm.get("bambu_id"))
        _set_bed("plate")


HOMING_NAME = "printloom_homing.3mf"


async def _start_homing_print(device: Device) -> None:
    """Homing starten, bei Netzfehlern mit Wiederholung (_with_send_retries)."""
    await _with_send_retries(lambda: _start_homing_once(device))


async def _start_homing_once(device: Device) -> None:
    """Homing-.3mf hochladen und starten (G28 + Bett auf Z200). Wartet NICHT auf
    das Ende — dafür ist `_wait_bambu_finish` da.

    Die Datei wird bei jedem Senden frisch erzeugt (deterministischer Inhalt), damit
    G-code-Änderungen (z. B. schnelleres Z200) sofort wirken, ohne dass jemand in den
    Einstellungen „Erstellen" drückt. Eine alte Datei ist der Rückfall.

    Eigene Funktion, weil ausser dem Sequenzschritt auch der Stresstest das Bett auf
    Z200 braucht — zwei Kopien wuerden beim naechsten Umbau auseinanderlaufen.

    U1 (Moonraker): kein Druckauftrag, sondern derselbe G-code direkt
    (homing_gcode_klipper). Er läuft im Executor; _wait_bambu_finish wartet auf ihn."""
    if printer_link.is_moonraker(device):
        await _printer_gate(device, "Homing senden")
        await _arm_gate()
        _assert_may_command_printer("Homing starten")
        _log("[↑] Homing an den Drucker (G28 + Bett auf Ladeposition)…", en="[↑] Homing on the printer (G28 + bed to loading position)…")
        loop = asyncio.get_running_loop()
        _farm["_moon_homing"] = loop.run_in_executor(
            printer_link.executor, printer_link.run_gcode, device, _homing_gcode_klipper(),
            MOON_HOMING_TIMEOUT_S)
        return
    try:
        with open(HOMING_3MF_PATH, "wb") as f:
            f.write(_build_homing_3mf())
    except Exception as e:
        if not os.path.exists(HOMING_3MF_PATH):
            raise RuntimeError(f"Homing-Datei konnte nicht erstellt werden: {e}")
        logger.warning(f"Homing file not renewable ({e}) — using the existing one")
    homing_name = HOMING_NAME
    loop = asyncio.get_running_loop()
    # Die Homing-Datei ist ein Druckauftrag: Sie würde einen laufenden Druck ersetzen.
    await _printer_gate(device, "Homing senden")
    _log("[↑] Homing senden (G28+Z200)…", en="[↑] Sending homing (G28+Z200)…")
    ftp = BambuFTP(device.ip_address, device.access_code)
    up = await loop.run_in_executor(bambu_manager.executor, ftp.upload_file, HOMING_3MF_PATH, homing_name)
    if not up:
        raise _SendFailed("Übertragung zum Drucker fehlgeschlagen")
    # Über die persistente Verbindung (bambu_manager) starten — kein eigener Connect.
    connected = await loop.run_in_executor(bambu_manager.executor, bambu_manager.ensure, device)
    if not connected:
        raise _SendFailed("Drucker nicht erreichbar")
    await asyncio.sleep(5)
    await _arm_gate()
    _assert_may_command_printer("Homing starten")
    ok = await loop.run_in_executor(
        bambu_manager.executor,
        lambda: bambu_manager.start_print(device, homing_name, use_ams=False, ams_mapping=[], plate_param="")
    )
    await asyncio.sleep(2)
    if not ok and not await _started_anyway(device, homing_name):
        raise _SendFailed("Druckstart kam beim Drucker nicht an")


def _after_grab(job: dict, rack, slot) -> None:
    """Leere Platte ist gegriffen: Bestand nachziehen, Greifer und Ziel-Fach buchen."""
    _decrement_magazine(rack, slot)
    _set_arm("empty", f"{rack}-{slot}", job.get("id"))
    if job.get("slot") and job["slot"] != "1-0":
        _rack_update(job["slot"], "printing", job["fileName"])
    if _farm.get("_in_first_start"):
        _farm["_plate_ready"] = True   # Zyklus-Griff des ersten Jobs überspringen


def _after_store(job: dict) -> None:
    """Fertige Platte liegt im Fach: Fach als fertig, Greifer leer."""
    _rack_update(job["slot"], "done", object_height_mm=job.get("object_height_mm"))
    _clear_storing()
    _set_arm("none")


def _plate_ready_skip() -> bool:
    """First Start hat die Platte schon geholt (wartet vor dem Drucker) → der
    Zyklus-Griff des ersten Jobs entfällt, sonst würde doppelt gegriffen. Die
    Buchhaltung lief bereits beim Griff im First Start."""
    if not _farm.get("_in_first_start") and _farm.pop("_plate_ready", False):
        _log("⏭ Platte schon im Greifer (im First Start geholt) — Griff übersprungen", en="⏭ Plate already in the gripper (fetched during first start) — grab skipped")
        return True
    return False


def _lock_store_slot(slot: str, height_mm=None) -> None:
    """Einlagern abgebrochen: Die Platte kann schon (halb) im Fach liegen. Gesperrt wählt
    keine Fachsuche dieses Fach, und das Aufräumen beim Stopp gibt es nicht frei."""
    _rack_update(slot, "locked", object_height_mm=height_mm)
    _log(f"🔒 Fach {slot} gilt als belegt — beim Einlagern abgebrochen. Fach prüfen und im Rack Manager freigeben",
         en=f"🔒 Slot {slot} counts as occupied — storing was aborted. Check the slot and release it in the Rack Manager")


async def _drive_step(op: Optional[str], script: str, job: dict) -> None:
    """Eine Arm-Fahrt eines Schritts; bricht „Einlagern" ab, wird das Ziel-Fach gesperrt
    und in der Meldung genannt."""
    if op == "store":
        # Stürzt die App jetzt ab, sperrt der nächste Start dieses Fach.
        _farm["_storing"] = job.get("slot")
        _persist_state()
    undone = False
    try:
        await _do_macro(script)
    except (_RestartJob, _TakenByHand):
        _farm.pop("_storing", None)      # nichts gesendet
        raise
    except _NotHomed as e:
        _farm.pop("_storing", None)      # nichts gefahren: Die Platte hängt noch am Arm
        before = _farm.get("_moving_plate")
        if not before:
            raise
        await _plate_off_by_hand(op, before, str(e))
    except (_ArmHeld, arm_owner.ArmRefused):
        _farm.pop("_storing", None)      # nichts gesendet: Fach frei lassen, Buchung wie vorher
        undone = True
        _undo_mark()
        raise
    except (Exception, asyncio.CancelledError) as e:
        if op != "store":
            raise
        slot = job.get("slot")
        _lock_store_slot(slot, job.get("object_height_mm"))
        _clear_storing()
        _persist_state()
        hinweis = f"{e} — Fach {slot} gilt als belegt, bitte prüfen"
        if isinstance(e, _MoveTimeout):
            raise _MoveTimeout(hinweis) from e
        if isinstance(e, RuntimeError) and str(e) != "Gestoppt":
            raise RuntimeError(hinweis) from e
        raise
    finally:
        if not undone:
            _farm.pop("_moving_plate", None)


async def _plate_off_by_hand(op: Optional[str], before: dict, reason: str) -> None:
    """Der Arm hält eine Platte, müsste aber erst referenzieren. Bis v1.1.93 tat er das mit
    der Platte; jetzt nimmt sie jemand ab. Kehrt nie zurück: Die leere Platte lässt den Job
    neu beginnen, ein fertiger Druck beendet ihn."""
    arm = before["arm"]
    _set_arm(arm["holding"], arm.get("from", ""), arm.get("job_id"))
    _set_bed(before["bed"])
    await _hold_until_resumed(reason, f"⏸ Printloom — OTTOeject angehalten\n{reason}",
                              cls="gripper_full")
    _set_arm("none")
    if op in ("place", "load") or arm["holding"] == "empty":
        _farm.pop("_plate_ready", None)
        _farm["_restart_job"] = True
        _check_restart()
    raise _TakenByHand("Druck von Hand vom Greifer genommen — nicht eingelagert")


def _lock_interrupted_store() -> None:
    """Die App ist mitten im Einlagern beendet worden: Die Platte kann (halb) im Fach
    liegen. Es bleibt gesperrt, bis jemand nachgesehen hat, statt still als „printing"
    stehen zu bleiben und beim nächsten Stopp als frei zu gelten."""
    rec = _farm.get("recovery")
    slot = str((rec or {}).get("storing") or "")
    if not slot:
        return
    try:
        status = (rack_store.load().get("slots") or {}).get(slot, {}).get("status")
        if status not in (None, "done", "locked"):
            _lock_store_slot(slot)
            status = "locked"
        if status == "locked":
            rec["slot_hint"] = (f"Fach {slot} gilt als belegt: Beim Neustart lief das Einlagern. "
                                "Fach prüfen und im Rack Manager freigeben.")
        if _farm.get("_rack_todo"):
            _farm["_storing"] = slot        # Sperre noch nicht gespeichert: Vermerk behalten
            return
        state = storage.read_json(STATE_PATH, None)
        if isinstance(state, dict) and state.pop("storing", None) is not None:
            storage.write_json(STATE_PATH, state)
    except Exception as e:
        # Der Vermerk bleibt stehen; Quittieren, Farmstart und der nächste Start versuchen es wieder.
        _farm["_storing"] = slot
        logger.error(f"interrupted store: slot {slot} not locked: {e}")


_lock_interrupted_store()


def _name_ghosts() -> None:
    try:
        if rack_store.exists():
            rack_store.load()
    except Exception as e:
        logger.warning(f"rack not readable at start: {e}")       # die Farm meldet es selbst
    _tell_ghosts()


_name_ghosts()


async def _exec_step(step: dict, job: dict, device: Device, use_ams: bool,
                      poll_sec: int, min_min: int, prep_steps: list, fail_steps: list = []):
    # Gilt auch in ∥-Gruppen: Dort kam die Pause bis hierher zwischen zwei Arm-Schritten
    # nicht an.
    if step.get("type") in sequence_steps.ARM_STEP_TYPES:
        await _sleep_while_paused()
    # Auch Befehle an den Drucker bewegen Bett und Kopf, in denen der fremde Arm stecken kann.
    if _farm.get("running") and step.get("type") not in ("delay", "wait_print", "wait_cool",
                                                         "wait_bambu_idle", "wait_homing"):
        await _arm_gate()               # hält _run_step_checked bzw. der Aufrufer an
    if _farm["stopping"]:
        raise RuntimeError("Gestoppt")

    # Conditional step (5.3): skip when its printer-status condition is not met.
    cond = step.get("condition")
    if cond and cond.get("check"):
        passed, text = await _eval_condition(cond, device)
        if not passed:
            _log(f"⏭ Bedingung nicht erfüllt ({text}) — '{step.get('label', step.get('type', '?'))}' übersprungen", en=f"⏭ Condition not met (\"{text}\") — '{step.get('label', step.get('type', '?'))}' skipped")
            return
        _log(f"✓ Bedingung erfüllt ({text})", en=f'✓ Condition met ("{text}")')

    rack_num, slot_num = _slot_vars(job["slot"])
    stack_rack, stack_slot = _stack_vars_lazy(step.get("value"))
    val = _subst(step.get("value"), rack_num, slot_num, stack_rack, stack_slot)
    t = step.get("type", "")

    if t == "gcode":
        await _bed_move_gate(step, job, device, "Drucker-G-code")
        _log(f"[GCode] {step.get('label', val[:40])}", en=f"[GCode] {step.get('label', val[:40])}")
        await _do_bambu_gcode(val, device)
        if end_height.bed_target(step) is not None:
            _farm["_bed_off"] = False
        # Record when this gcode was sent so wait_bambu_idle can compute elapsed time
        _farm["_last_gcode_time"] = asyncio.get_running_loop().time()

    elif t == "klipper_gcode":
        _assert_klipper_gcode_ok(val)
        label = step.get("label") or val.replace("\n", " · ")[:40]
        _log(f"[Klipper] {label}", en=f"[Klipper] {label}")
        await _do_macro(val)   # Klipper HTTP blocks until movement is complete
        _farm["_door_shut"] = False          # eigener G-code kann sie geöffnet haben: unbekannt
        _log(f"✓ {label} — Position erreicht", en=f"✓ {label} — position reached")

    elif t == "wait_bambu_idle":
        # gcode_state ändert sich bei manuellen Befehlen (G28) nicht zuverlässig.
        # Stattdessen: Mindestdauer seit dem letzten Bambu-gcode-Schritt abwarten.
        # Die Zeit der vorherigen Schritte (OTTOeject home/open/grab) wird abgezogen
        # → so wird nur die wirklich noch fehlende Zeit gewartet.
        label = step.get("label") or "Warte Z200"
        min_duration = max(5, int(step.get("seconds") or 50))
        loop = asyncio.get_running_loop()

        gcode_time = _farm.get("_last_gcode_time")
        if gcode_time is not None:
            elapsed = loop.time() - gcode_time
            remaining = max(0.0, min_duration - elapsed)
            _log(f"[⏳] {label} — G28 vor {elapsed:.0f}s gesendet, noch {remaining:.0f}s…", en=f"[⏳] {label} — G28 sent {elapsed:.0f}s ago, {remaining:.0f}s left…")
        else:
            remaining = float(min_duration)
            _log(f"[⏳] {label} — {remaining:.0f}s warten…", en=f"[⏳] {label} — waiting {remaining:.0f}s…")

        interval = 0.5
        waited = 0.0
        while waited < remaining and not _farm["stopping"]:
            await asyncio.sleep(interval)
            waited += interval

        _log(f"✓ {label} — Z200 erreicht", en=f"✓ {label} — Z200 reached")

    elif t == "macro":
        kind = _macro_kind(val)
        await _saved_gate()
        if kind == "grab":
            if _plate_ready_skip():
                return
            await _gripper_gate("Platte holen")
            # Magazin-Gate: leer → parken/pausieren, nach Auffüllen homen. Liefert das
            # DANN aktive Magazin → Macro-String mit den FRISCHEN Werten neu aufbauen
            # (der vorab substituierte fuhr sonst zum vor der Pause gemerkten Regal).
            stack_rack, stack_slot = await _grab_source(
                lambda g: _motion.op_uses_gcode(g, "grab", _farm_printer(g)))
            val = _subst(step.get("value"), rack_num, slot_num, stack_rack, stack_slot)
        elif kind == "place":
            await _printer_gate(device, "Platte einlegen", need_bed_empty=True)
            await _bed_to_handover(job, device)
        elif kind == "eject":
            await _eject_room_gate(job, device)
        elif kind == "store":
            await _store_gate(job)
        # Opt-in: bekannte Drucker-/Regal-Macros können als Printloom-G-code laufen
        # (geometry.use_gcode[op] = true). Standard aus → Geräte-Macro wie bisher.
        # Die Magazin-/Fach-Buchhaltung unten prüft weiter val (Macro-Name, unverändert).
        send_val, op_used, op_map = val, None, None
        try:
            op_map = _macro_to_op(val, rack_num, slot_num, stack_rack, stack_slot)
            if op_map:
                geom = _farm.get("geometry") or _load_farm_geometry()
                if _motion.op_uses_gcode(geom, op_map[0], _farm_printer(geom)):
                    op_used = op_map[0]
                    send_val = _motion.build_op(geom, op_used, rack=op_map[1], slot=op_map[2],
                                                printer=_farm_printer(geom),
                                                empty_y=await _empty_arm_y(op_used, geom),
                                                empty_arm=await _empty_arm(op_used, geom))
        except Exception as e:
            # Bis v1.1.48 fuhr dann still das Geräte-Macro: eine ANDERE Bewegung als die
            # eingemessene. Nur wenn diese Op gar keinen Printloom-G-code nutzt, ist das
            # Macro richtig; sonst anhalten.
            uses = False
            try:
                g2 = _farm.get("geometry") or _load_farm_geometry()
                uses = bool(op_map and _motion.op_uses_gcode(g2, op_map[0], _farm_printer(g2)))
            except Exception as e2:
                logger.warning(f"use_gcode not checkable: {e2}")
                uses = True
            if uses:
                _log(f"⚠ Printloom-G-code für {val!r} nicht erzeugbar: {e}", en=f'⚠ Printloom G-code for {val!r} could not be built: "{e}"')
                raise RuntimeError(f"Bewegung {val!r} nicht erzeugbar ({e}) — Geometrie prüfen")
            send_val, op_used = val, None
            logger.warning(f"use_gcode evaluation failed ({e}) — device macro {val!r}")
        if op_used is None and kind in _motion.PRINTER_OPS and printer_link.is_moonraker(device):
            # Die Geräte-Macros des OTTOeject kennen nur die Positionen des Bambu. Beim
            # Start schon geprüft (_assert_moon_ready); hier die letzte Sperre.
            raise RuntimeError(f"Geräte-Macro {val!r} am Snapmaker U1 — dort nur eingemessene "
                               f"Printloom-Positionen (Drucker-Tab)")
        _log(f"▶ {val}" + (f"  →  Printloom-G-code ({op_used})" if op_used else ""), en=f"▶ {val}" + (f"  →  Printloom G-code ({op_used})" if op_used else ""))
        if op_used:
            await _door_gate(op_used, _farm.get("geometry") or _load_farm_geometry())
        _require_print(kind, job)
        await _require_plate(kind)
        _mark_in_motion(kind)
        await _drive_step(kind, send_val, job)
        _book_op(kind, job, stack_rack, stack_slot)
        if kind is None and (val.split() or [""])[0].upper() not in sequence_steps.PREP_MACROS:
            _farm["_door_shut"] = False      # unbekanntes Macro: kann sie geöffnet haben

    elif t == "app_op":
        # Printloom-eigene Operation (Drucker-Tab-Geometrie → G-code), frei in Sequenzen
        # nutzbar wie ein Macro — aber IMMER als Printloom-G-code (unabhängig vom
        # farmweiten use_gcode-Opt-in). value = Op-Key (open_door/close_door/
        # move_to_printer/eject/place/grab/store).
        op = (val or "").strip().lower()
        if op not in _motion.APP_OP_KEYS:
            raise RuntimeError(f"Unbekannte Printloom-Op: {op!r}")
        # grab UND grab_magazine zählen als Greifen (Magazin-Check + Zähler dekrementieren).
        is_grab, is_store = op in ("grab", "grab_magazine"), op == "store"
        await _saved_gate()
        if is_grab and _plate_ready_skip():
            return
        if op in ("place", "load"):
            await _printer_gate(device, "Platte einlegen", need_bed_empty=True)
            await _bed_to_handover(job, device)
        elif op == "eject":
            await _eject_room_gate(job, device)
        elif is_store:
            await _store_gate(job)
        if is_grab:
            # Erst NACH _plate_ready_skip: Dort hält der Greifer die Platte zu Recht.
            await _gripper_gate("Platte holen")
            # Magazin-Gate: leer → parken/pausieren, nach Auffüllen homen. Liefert das
            # DANN aktive Magazin (kann nach dem Auffüllen ein anderes Regal sein).
            stack_rack, stack_slot = await _grab_source(lambda g: True)
            # Ohne Magazin (Setup: „alle Fächer = Lagerfächer") liegen die leeren
            # Platten in normalen Fächern → NORMALER Fach-Griff statt Magazin-Griff
            # (grab_magazine greift flach/NOLIFT für einen Stapel, das passt hier nicht).
            wanted, op = op, _grab_op(op, stack_rack, stack_slot)
            if op != wanted:
                _log("📥 Leere Platte liegt in einem Lagerfach — normaler Griff statt Magazin-Griff", en="📥 The empty plate is in a storage slot — normal grab instead of the magazine grab")
        rk, sl = (int(stack_rack), int(stack_slot)) if is_grab else \
                 (int(rack_num), int(slot_num)) if is_store else (1, 1)
        geom = _farm.get("geometry") or _load_farm_geometry()
        await _door_gate(op, geom)
        script = _motion.build_op(geom, op, rack=rk, slot=sl, printer=_farm_printer(geom),
                                  empty_y=await _empty_arm_y(op, geom),
                                  empty_arm=await _empty_arm(op, geom))
        _log(f"▶ Printloom-Op: {op}" + (f" (Regal {rk} Fach {sl})" if (is_grab or is_store) else ""), en=f"▶ Printloom op: {op}" + (f" (rack {rk} slot {sl})" if (is_grab or is_store) else ""))
        _require_print(op, job)
        await _require_plate(op)
        _mark_in_motion(op)
        await _drive_step(op, script, job)   # Klipper HTTP blocks until movement is complete
        # Gegriffenes Fach ausdrücklich mitgeben — ohne Magazin wird genau dessen
        # Markierung gelöscht (nicht „das nächstbeste" Fach).
        _book_op(op, job, rk, sl)

    elif t == "delay":
        secs = int(step.get("seconds", 0))
        _log(f"⏱ {step.get('label', '')} — {secs}s…", en=f"⏱ {step.get('label', '')} — {secs}s…")
        for _ in range(secs):
            if _farm["stopping"]:
                raise RuntimeError("Gestoppt")
            await asyncio.sleep(1)

    elif t == "wait_cool":
        # Abkuehlen lassen, bevor der Magnet-Greifer zupackt. Gehoert VOR den
        # Auswurf: eine warme Platte haelt der Magnet nicht, und der Arm kaeme
        # leer zurueck, ohne dass es auffaellt.
        ziel = _num_or(step.get("value"), COOL_DEFAULT_C)
        grenze = _num_or(step.get("seconds"), COOL_DEFAULT_S)
        await _await_bed_cool(device, ziel, grenze,
                              label=step.get("label") or "Abkühlen")

    elif t == "send_homing_file":
        await _bed_move_gate(step, job, device, "Homing senden")
        await _start_homing_print(device)
        _farm["_bed_off"] = False
        timeout = float(step.get("seconds") or 180)
        if step.get("nowait"):
            # Nicht blockieren: der Drucker homet im Hintergrund, das OTTOeject kann
            # währenddessen schon Tür öffnen / Platte holen / vor den Drucker fahren.
            # Der Monitor-Task läuft ab JETZT mit (sieht RUNNING→FAILED/FINISH sicher,
            # auch wenn das Homing vor dem Warteschritt fertig wird); der Schritt
            # „Auf Z200 warten" (wait_homing) holt das Ergebnis später ab.
            _farm["_homing_task"] = asyncio.create_task(
                _wait_bambu_finish(device, label="Homing (G28+Z200)", timeout=timeout))
            _log("✓ Homing gesendet — läuft im Hintergrund (OTTOeject arbeitet parallel weiter)", en="✓ Homing sent — runs in the background (OTTOeject keeps working in parallel)")
        else:
            _log("✓ Homing gesendet — warte auf FINISH…", en="✓ Homing sent — waiting for FINISH…")
            # Position-confirmed: wait until the printer reports the homing print done.
            await _wait_bambu_finish(device, label="Homing (G28+Z200)", timeout=timeout)

    elif t == "wait_homing":
        # Wartet auf das Ende des mit „nowait" gestarteten Homing-Drucks (Z200 erreicht).
        # Der Monitor-Task lief seit dem Senden mit — hier nur noch das Ergebnis abholen.
        label = step.get("label") or "Auf Z200 warten"
        task = _farm.pop("_homing_task", None)
        if task is not None:
            _log(f"[⏳] {label} — Homing läuft noch…" if not task.done() else f"[⏳] {label}…", en=f"[⏳] {label} — homing still running…" if not task.done() else f"[⏳] {label}…")
            await task
        else:
            # Ohne vorheriges nowait-Homing (Schritt einzeln verwendet): direkt warten.
            await _wait_bambu_finish(device, label=label, timeout=float(step.get("seconds") or 180))

    elif t == "bambu_move":
        # Raw-G-code Z move: send G1 Z{z} directly to the (idle) printer instead of
        # a one-shot .3mf "print". A .3mf triggers the Bambu's full print-prep
        # (home/level, ~2 min) BEFORE the move runs — far too slow, and it tripped
        # the FINISH timeout so the eject ran before the bed was in position. Raw
        # gcode_line executes immediately; since it gives no gcode_state feedback we
        # can't poll FINISH, so we wait a short computed settle instead.
        await _bed_move_gate(step, job, device, "Bett-Fahrt")
        # Läuft die Bettfahrt neben dem Arm, kann er die Farm inzwischen angehalten haben.
        while _beside_arm.get() and _farm["paused"]:
            await _sleep_while_paused()
            if _farm["stopping"]:
                raise RuntimeError("Gestoppt")
            await _bed_move_gate(step, job, device, "Bett-Fahrt")    # in der Pause kann sich alles geändert haben
        z    = int(step.get("z", 200) or 200)
        feed = int(step.get("feed", 3000) or 3000)
        loop = asyncio.get_running_loop()
        _log(f"[↑] Bambu Position Z{z} (F{feed}) per G-Code…", en=f"[↑] Bambu position Z{z} (F{feed}) via G-code…")
        # Über die persistente Verbindung (bambu_manager) senden — kein eigener Connect.
        _assert_may_command_printer("Bett-Fahrt")
        ok = await loop.run_in_executor(printer_link.executor, printer_link.send_gcode, device, f"G90\nG1 Z{z} F{feed}")
        if not ok:
            raise RuntimeError("Z-Bewegung (G-Code) fehlgeschlagen")
        _farm["_bed_off"] = False
        # Wo das Bett steht, ist unbekannt: ganzer Weg durch den Vorschub plus Puffer, z. B.
        # F3000 → ~8 s. Nach oben nicht gekappt: Bei F300 dauert die Fahrt fast eine Minute,
        # und danach greift der Arm in den Drucker. Stopp und Notaus brechen das Warten ab.
        wait_s = max(5.0, max(256.0, abs(z)) / max(1.0, feed / 60.0) + 3.0)
        _log(f"… Z{z}: G-Code gesendet, warte {wait_s:.0f}s bis Position erreicht…", en=f"… Z{z}: G-code sent, waiting {wait_s:.0f}s until the position is reached…")
        waited = 0.0
        while waited < wait_s and not _farm["stopping"]:
            await asyncio.sleep(0.5)
            waited += 0.5
        if _farm["stopping"]:
            raise RuntimeError("Gestoppt")
        _log(f"✓ Z{z} — Position erreicht (G-Code + {wait_s:.0f}s)", en=f"✓ Z{z} — position reached (G-code + {wait_s:.0f}s)")

    elif t == "send_file":
        _set_job(job["id"], {"status": "sending"})
        # „AMS verwenden" gilt so, wie es JETZT eingestellt ist — nicht wie beim Start.
        use_ams = bool(_live("use_ams", use_ams))
        # Block printing until filaments confidently match the live AMS (or manual map set).
        await _ensure_ams_ready(job, device, use_ams)
        _log(f"[↑] Datei senden: {job['fileName']}", en=f"[↑] Sending file: {job['fileName']}")
        _farm["_bed_off"] = True         # ab jetzt fährt der Druck das Bett, wohin er will
        await _do_send_file(job, device, use_ams)

    elif t == "send_file_fixed":
        # Sends a specific file from the library (e.g. homing .3mf) instead of the job file.
        # Use value field = file ID (integer).
        fixed_id = int((step.get("value") or "0").strip() or "0")
        if not fixed_id:
            raise RuntimeError("send_file_fixed: keine Datei-ID angegeben (value = Datei-ID)")
        db = SessionLocal()
        try:
            fixed_file = db.query(UploadedFile).filter(UploadedFile.id == fixed_id).first()
            if not fixed_file:
                raise RuntimeError(f"Datei ID {fixed_id} nicht gefunden")
            fixed_job = {
                "id":       job["id"],
                "fileId":   fixed_id,
                "fileName": fixed_file.original_filename,
                "slot":     job["slot"],
                "amsMap":   "",
            }
            _log(f"[↑] Feste Datei senden: {fixed_file.original_filename} (ID {fixed_id})", en=f"[↑] Sending fixed file: {fixed_file.original_filename} (ID {fixed_id})")
            # AMS aus; eine Hilfsdatei (Homing o. Ä.) bucht keinen Druck aufs Bett — sonst
            # hielte das Einlege-Tor vor jedem Einlegen an (bis v1.1.64).
            await _do_send_file(fixed_job, device, False, book_bed=False)
        finally:
            db.close()

    elif t == "wait_print":
        _log("[⏳] Warte auf Druckende…", en="[⏳] Waiting for the print to finish…")
        _farm["_prep_incomplete"] = False
        prep_started = await _wait_print(job, device, poll_sec, min_min, prep_steps, fail_steps)
        if _farm.get("running"):
            step_times.begin(_waiting_for_people)    # vor dem nachgeholten Vorstart
        if not prep_started and prep_steps:
            _log("Vorstart-Fallback…", en="Pre-start fallback…")
            await _run_prep(prep_steps, job["slot"], device)
        _log(f"✓ Druck fertig: {job['fileName']}", en=f"✓ Print done: {job['fileName']}")

    elif t == "wait_print_failed":
        label = step.get("label") or "Warte auf Druckfehler"
        _log(f"[✗] {label} — warte auf FAILED…", en=f"[✗] {label} — waiting for FAILED…")
        loop = asyncio.get_running_loop()
        while not _farm["stopping"]:
            while _farm["paused"] and not _farm["stopping"]:
                await asyncio.sleep(0.5)
            if _farm["stopping"]:
                raise RuntimeError("Gestoppt")
            await asyncio.sleep(poll_sec)
            if _farm["stopping"]:
                raise RuntimeError("Gestoppt")
            try:
                # Persistente Verbindung (Bambu) bzw. HTTP (U1) — printer_link.
                if not await loop.run_in_executor(printer_link.executor, printer_link.ensure, device):
                    raise ConnectionError("Drucker nicht erreichbar")
                await loop.run_in_executor(printer_link.executor, printer_link.request_pushall, device)
                await asyncio.sleep(1.5)
                raw = printer_link.last_status(device)
                if not raw:
                    raise ConnectionError("Keine Antwort vom Drucker")
                p = raw.get("print", {})
                state = p.get("gcode_state", "IDLE")
                pct   = p.get("mc_percent", 0)
                _log(f"Drucker: {state}  {pct}%", en=f"Printer: {state}  {pct}%")
                if state == "FAILED":
                    _log(f"✓ {label} — Drucker FAILED {pct}% erkannt — weiter", en=f"✓ {label} — printer FAILED {pct}% detected — continuing")
                    break
            except RuntimeError:
                raise
            except Exception as e:
                _log(f"⚠ Verbindungsfehler: {e}", en=f'⚠ Connection error: "{e}"')

    elif t == "wait_pause":
        label = step.get("label") or "Warte auf PAUSE"
        timeout_sec = max(30, int(step.get("seconds") or 120))
        _log(f"[⏸] {label} — warte auf PAUSE (Timeout {timeout_sec}s)…", en=f"[⏸] {label} — waiting for PAUSE (timeout {timeout_sec}s)…")
        loop = asyncio.get_running_loop()
        elapsed = 0.0
        conn_fails = 0
        while not _farm["stopping"]:
            while _farm["paused"] and not _farm["stopping"]:
                await asyncio.sleep(0.5)
            if _farm["stopping"]:
                raise RuntimeError("Gestoppt")
            await asyncio.sleep(poll_sec)
            elapsed += poll_sec
            if elapsed > timeout_sec:
                raise RuntimeError(
                    f"{label} — Timeout nach {timeout_sec}s — Drucker nie auf PAUSE — "
                    f"Crash-Schutz: Platte NICHT eingelegt"
                )
            try:
                # Persistente Verbindung (Bambu) bzw. HTTP (U1) — printer_link.
                if not await loop.run_in_executor(printer_link.executor, printer_link.ensure, device):
                    conn_fails += 1
                    if conn_fails >= 5:
                        raise RuntimeError(f"{label} — Drucker dauerhaft nicht erreichbar")
                    _log(f"⚠ Drucker nicht erreichbar ({conn_fails}/5)…", en=f"⚠ Printer not reachable ({conn_fails}/5)…")
                    continue
                await loop.run_in_executor(printer_link.executor, printer_link.request_pushall, device)
                await asyncio.sleep(1.5)
                raw = printer_link.last_status(device)
                conn_fails = 0
                if not raw:
                    continue
                p     = raw.get("print", {})
                state = p.get("gcode_state", "IDLE")
                pct   = p.get("mc_percent", 0)
                _log(f"Drucker: {state}  {pct}%", en=f"Printer: {state}  {pct}%")
                if state == "PAUSE":
                    _log(f"✓ {label} — Drucker auf PAUSE (Z200) — Platte einlegen", en=f"✓ {label} — printer on PAUSE (Z200) — insert the plate")
                    break
                if state == "FAILED":
                    raise RuntimeError(
                        f"{label} — FAILED — Crash-Schutz: Platte NICHT einlegen — abgebrochen"
                    )
                if state == "FINISH":
                    raise RuntimeError(
                        f"{label} — Unerwartet FINISH (M400 U1 ignoriert?) — Crash-Schutz aktiv"
                    )
                if state == "IDLE" and elapsed >= max(poll_sec * 3, 15):
                    raise RuntimeError(
                        f"{label} — Drucker dauerhaft IDLE (Homing nicht gestartet?) — abgebrochen"
                    )
            except RuntimeError:
                raise
            except Exception as e:
                conn_fails += 1
                _log(f"⚠ Verbindungsfehler: {e}", en=f'⚠ Connection error: "{e}"')

    elif t == "clear_error":
        label = step.get("label") or "Fehler quittieren"
        _log(f"[⚠] {label}…", en=f"[⚠] {label}…")
        loop = asyncio.get_running_loop()
        if printer_link.is_moonraker(device):
            # Klipper braucht kein Quittieren: Aus „error" startet der nächste Druck.
            _log(f"✓ {label} — am Snapmaker nicht nötig", en=f"✓ {label} — not needed on the Snapmaker")
            return
        # Persistente Verbindung (bambu_manager); clear_error = stop-Befehl (FAILED → IDLE).
        if not await loop.run_in_executor(bambu_manager.executor, bambu_manager.ensure, device):
            raise RuntimeError("MQTT nicht erreichbar für clear_error")
        ok = await loop.run_in_executor(bambu_manager.executor, bambu_manager.print_command, device, "stop")
        await asyncio.sleep(2)
        _log(f"{'✓' if ok else '⚠'} {label}{'​' if ok else ' — Befehl nicht bestätigt'}", en=f"{'✓' if ok else '⚠'} {label}{'' if ok else ' — command not confirmed'}")

    else:
        # Bis v1.1.45 nur geloggt und übersprungen: Ein Tippfehler im Typ ließ so etwa
        # das Auswerfen aus, und der nächste Schritt fuhr trotzdem.
        raise RuntimeError(f"Unbekannter Schritt '{t}'")


def _filter_disabled(steps: list) -> list:
    """
    Remove disabled steps and fix parallel flags.
    If a group-anchor (parallel=False step) was disabled, the steps that were
    parallel to it must NOT become parallel with the previous group — they start
    a new sequential group instead.
    """
    result = []
    current_group_has_enabled = False  # does the CURRENT parallel group have any active step?

    for step in steps:
        disabled    = step.get("disabled", False)
        is_parallel = step.get("parallel",  False)

        if not is_parallel:
            # This step starts a NEW parallel group
            current_group_has_enabled = not disabled
            if not disabled:
                result.append(step)
        else:
            # This step continues the current parallel group
            if not disabled:
                if current_group_has_enabled:
                    # Group has an enabled anchor → keep parallel
                    result.append(step)
                else:
                    # Group's anchor was all disabled → demote to sequential
                    result.append({**step, "parallel": False})
                    current_group_has_enabled = True

    return result


# Schritte, die nie vorgezogen werden (Begründung in sequence_steps).
_PREP_FORBIDDEN = sequence_steps.PREP_FORBIDDEN


def _split_prep(steps: list) -> tuple:
    """Zyklus in (normal, prep) teilen. `prep` = Schritte mit ⏱, die vor dem Druckende
    laufen dürfen (sequence_steps.prep_allowed); sie fehlen dann im normalen Ablauf,
    damit sie nicht doppelt laufen. Ein ⏱ an einem anderen Schritt bleibt wirkungslos:
    Der Schritt läuft an seiner Stelle nach dem Druckende (einmal je Lauf geloggt)."""
    normal, prep = [], []
    warned = _farm.setdefault("_prep_warned", set())
    for s in steps:
        if s.get("prep") and not s.get("disabled"):
            if sequence_steps.prep_allowed(s):
                prep.append(s)
                continue
            label = s.get("label") or s.get("type") or "?"
            if label not in warned:
                warned.add(label)
                _log(f"⏱ bei „{label}“ ignoriert — läuft nach dem Druckende", en=f'⏱ ignored at "{label}" — runs after the print ends')
        normal.append(s)
    return normal, prep


def _handover_trim(steps: list) -> list:
    """Übergabe First Start → Zyklus (nur Job 1, wenn `_plate_ready` gesetzt ist):
    der First Start hat die Platte schon geholt und steht damit vor dem Drucker —
    der Zyklus startet direkt HINTER seinem ersten Griff-Schritt. Auch die Schritte
    DAVOR (z. B. „Tür öffnen") entfallen: die Tür ist bereits offen, und der Arm
    dürfte die Tür-Fahrt nicht mit der Platte im Greifer ausführen.

    Sicherheits-Fallbacks (dann greift der Einzel-Skip im Griff-Schritt selbst):
    kein Griff vorhanden · Griff steckt in einer ∥-Gruppe · vor dem Griff liegt
    ein Datei-/Warteschritt (send_file/wait_print …), der nicht entfallen darf."""
    def _is_grab(s):
        if s.get("disabled"):
            return False
        t, v = s.get("type"), str(s.get("value") or "")
        if t == "macro":
            vu = v.upper()
            return "GRAB_FROM_RACK" in vu or vu.strip().startswith("GRAB_FROM_SLOT_")
        return t == "app_op" and v.strip().lower() in ("grab", "grab_magazine")

    blockers = {"wait_print", "send_file", "send_homing_file", "send_file_fixed"}
    for i, s in enumerate(steps):
        if not _is_grab(s):
            continue
        in_group = s.get("parallel") or (i + 1 < len(steps) and steps[i + 1].get("parallel"))
        if in_group or any(x.get("type") in blockers for x in steps[:i]):
            return steps
        _farm.pop("_plate_ready", None)
        skipped = [x.get("label", x.get("type", "?")) for x in steps[:i + 1] if not x.get("disabled")]
        _log("⏭ Übergabe vom First Start (Platte schon im Greifer) — übersprungen: " + " · ".join(skipped), en="⏭ Handover from first start (plate already in the gripper) — skipped: " + " · ".join(skipped))
        return steps[i + 1:]
    return steps


def _group_steps(steps: list) -> list:
    """Schritte zu Gruppen bündeln: ein Schritt mit `parallel` läuft zusammen mit dem
    vorigen. → [[step, …], …]"""
    groups: list = []
    for step in steps:
        if step.get("parallel") and groups:
            groups[-1].append(step)
        else:
            groups.append([step])
    return groups


def _read_sequences() -> Optional[dict]:
    """Die JETZT gespeicherten Sequenzen — oder None, wenn sie nicht taugen.

    None heißt: weiterfahren, womit der Lauf ohnehin unterwegs ist. Das gilt bei
    veraltetem Schema (das Starten verweigert so etwas, ein Nachladen darf es nicht
    durch die Hintertür hereinlassen) und bei einem leeren Zyklus — eine leere Liste
    ist eher ein halbfertiger Speichervorgang als ein Wunsch."""
    try:
        d = _read_checked(SEQ_PATH, {})
    except storage.BrokenFile as e:
        if not _farm.get("_seq_broken_logged"):
            _farm["_seq_broken_logged"] = True
            _log(f"⚠ {e} — fahre mit der Sequenz weiter, mit der dieser Lauf begann", en=f'⚠ "{e}" — continuing with the sequence this run started with')
        return None
    if not isinstance(d, dict) or d.get("schema_version") != SEQ_SCHEMA_VERSION:
        return None
    seq_next = d.get("seq_next") or []
    if not seq_next:
        return None
    seq_new = d.get("seq_new") or []
    homed = start_checks.bed_homed_under_print(seq_next, _macro_kind)
    if homed:
        if not _farm.get("_seq_homing_logged"):
            _farm["_seq_homing_logged"] = True
            _log(f"⚠ Geänderte Sequenz nicht übernommen: Schritt {homed[0]} referenziert das Druckbett (G28), "
                 "während der Druck noch darauf steht — der Lauf fährt die bisherige Fassung weiter",
                 en=f"⚠ Changed sequence not applied: step {homed[0]} homes the bed (G28) while the print is "
                    "still on it — this run keeps the previous version")
        return None
    # Dieselbe Tür-Prüfung wie beim Start: Eine im Lauf geänderte Sequenz darf den Arm
    # nicht gegen die geschlossene Tür schicken.
    door = with_plate = None
    steps_new, steps_next = _filter_disabled(seq_new), _filter_disabled(seq_next)
    if any(start_checks.step_op(s, _macro_kind) in ("open_door", "close_door") for s in steps_new + steps_next):
        try:
            geom = _farm.get("geometry") or _load_farm_geometry()
            printer = _farm_printer_of(_motion.printer_list(geom), _farm.get("bambu_id"))
            door = start_checks.door_at_eject(steps_new, steps_next, geom, printer, _macro_kind)
            with_plate = start_checks.door_with_plate(steps_new, steps_next, geom, printer, _macro_kind)
        except Exception as e:
            logger.warning(f"Door check of the reloaded sequence not possible: {e}")
            door = "block"
    if with_plate:
        if not _farm.get("_seq_door_logged"):
            _farm["_seq_door_logged"] = True
            _log("⚠ Geänderte Sequenz nicht übernommen: Der Arm bewegt darin die Tür, während eine Platte am "
                 "Greifer hängt — der Lauf fährt die bisherige Fassung weiter",
                 en="⚠ Changed sequence not applied: the arm moves the door in it while a plate hangs on the "
                    "gripper — this run keeps the previous version")
        return None
    if door == "block":
        if not _farm.get("_seq_door_logged"):
            _farm["_seq_door_logged"] = True
            _log("⚠ Geänderte Sequenz nicht übernommen: Vor „Auswerfen“ fehlt „Tür öffnen“ (oder die "
                 "Geometrie ist nicht lesbar) — der Lauf fährt die bisherige Fassung weiter",
                 en='⚠ Changed sequence not applied: "Open door" is missing before "Eject" (or the '
                    'geometry is unreadable) — this run keeps the previous version')
        return None
    return {"seq_new": seq_new, "seq_next": seq_next}


def _fresh_cycle_tail(started_with: list) -> Optional[list]:
    """Nach dem Druckende: der Rest des Zyklus aus der JETZT gespeicherten Sequenz.

    Wofür: Wer während eines Drucks im Sequenz-Editor etwas ändert — etwa den Schritt
    „Auf Abkühlung warten" vor das Auswerfen setzt —, will das für GENAU diesen
    Druck. Bis v1.1.33 galt eine Sequenz-Änderung erst nach Stopp und Neustart der
    ganzen Farm.

    Ersetzt wird nur, was hinter `wait_print` steht. Alles davor ist schon passiert,
    und ein Arm, der mitten im Zyklus eine andere Schrittliste untergeschoben bekommt,
    wüsste nicht mehr, was er in der Hand hat. Nach dem Druckende ist die Lage
    dagegen eindeutig: Platte liegt im Drucker, Arm steht bereit.

    → neue Schrittliste, oder None (nichts geändert / nicht eindeutig zuordenbar)."""
    neu = _read_sequences()
    if neu is None or neu["seq_next"] == started_with:
        return None
    normal, _prep = _split_prep(neu["seq_next"])
    normal = _filter_disabled(normal)
    wps = [i for i, s in enumerate(normal) if s.get("type") == "wait_print"]
    if len(wps) != 1:
        _log("↻ Sequenz wurde während des Drucks geändert, aber ohne eindeutiges "
             "„Auf Druckende warten“ — der Rest dieses Zyklus läuft nach der alten "
             "Fassung, ab dem nächsten Job gilt die neue.", en="↻ The sequence was changed during the print, but without a unique "
             "\"Wait for print end\" step — the rest of this cycle runs on the old "
             "version, the new one applies from the next job.")
        return None
    _farm["_cycle"] = neu["seq_next"]      # danach fragen die Tore, was der Zyklus noch tut
    return normal[wps[0] + 1:]


async def _run_step_checked(st: dict, job: dict, device: Device, use_ams: bool, poll_sec: int,
                            min_min: int, prep_steps: list, fail_steps: list) -> None:
    """Einen Schritt ausführen; was „optional" darf, entscheidet hier EINE Regel.

    - „Gestoppt" und eine hängende Bewegung (_MoveTimeout) sind nie optional: Bis
      v1.1.45 galt ein Hänger in „Tür öffnen" (optional) als erledigt, und der Arm
      fuhr von der unbekannten Stelle zum Greifen.
    - Ungültige Werte (Zahl erwartet, Geometrie kaputt) beenden den JOB als Fehler.
      Bis v1.1.45 liefen sie als ValueError an der Job-Behandlung vorbei und beendeten
      die ganze Farm."""
    label = st.get("label") or st.get("type") or "?"
    done = False
    with step_times.step(st):
        try:
            await _redo(lambda: _exec_step(st, job, device, use_ams, poll_sec, min_min, prep_steps, fail_steps))
            done = True
        except (_MoveTimeout, _RestartJob, _TakenByHand, _EjectRecovered, _PlateSwapped,
                asyncio.CancelledError):
            raise
        except RuntimeError as e:
            # Eine Ablehnung am Arm, auch verpackt, ist nie „erledigt“: Gefahren ist nichts.
            refused = any(isinstance(x, arm_owner.ArmRefused) for x in (e, e.__cause__, e.__context__))
            if str(e) == "Gestoppt" or refused or not st.get("optional"):
                raise
            _log(f"⚠ '{label}' fehlgeschlagen (optional) — als fertig gewertet", en=f"⚠ '{label}' failed (optional) — counted as done")
        except (ValueError, TypeError, KeyError) as e:
            raise RuntimeError(f"Schritt '{label}': ungültiger Wert ({e})") from e
    if done and st.get("type") == "send_file":
        step_times.print_started()


def _waiting_for_people() -> bool:
    """Pause, leere Warteschlange, zurückgestellte Jobs, Betriebszeit: keine Zeit des Wechsels."""
    return any(_farm.get(k) for k in ("paused", "idle", "_deferred_waiting", "_waits_for_window"))


async def _run_group(group: list, job: dict, device: Device, use_ams: bool, poll_sec: int,
                     min_min: int, prep_steps: list, fail_steps: list) -> None:
    """Eine ∥-Gruppe. Arm-Schritte laufen als EINE Kette in Listenreihenfolge (es gibt
    nur einen Arm), alles andere daneben. Beim ersten Fehler werden die übrigen
    abgebrochen, bevor der Fehler weitergeht. Eine begonnene Arm-Fahrt aber wird zu Ende
    abgewartet und gebucht: Der Abbruch hielte nur das Warten an, der Arm führe weiter,
    und niemand wüsste danach, ob die Tür offen ist. Weitere Arm-Schritte beginnen nicht.

    Bis v1.1.45 liefen alle per gather: „Platte einlegen ∥ Tür schließen" kam in
    beliebiger Reihenfolge an den Arm (mit Referenzfahrt auch „Tür zu" vor dem
    Einlegen), und schlug das Einlegen fehl, schloss die Tür trotzdem."""
    arm = [s for s in group if s.get("type") in sequence_steps.ARM_STEP_TYPES]
    rest = [s for s in group if s.get("type") not in sequence_steps.ARM_STEP_TYPES]
    drive = {"busy": 0, "stop": False}

    def label(s):
        return s.get("label") or s.get("type") or "?"

    async def arm_chain():
        _arm_drive.set(drive)
        for s in arm:
            if drive["stop"]:
                return
            drive["label"] = label(s)
            await _run_step_checked(s, job, device, use_ams, poll_sec, min_min, prep_steps, fail_steps)

    arm_task = asyncio.ensure_future(arm_chain()) if arm else None
    beside = _beside_arm.set(bool(arm))        # gilt für die hier gestarteten Aufgaben
    names = {asyncio.ensure_future(_run_step_checked(s, job, device, use_ams, poll_sec, min_min,
                                                     prep_steps, fail_steps)): label(s) for s in rest}
    _beside_arm.reset(beside)
    tasks = ([arm_task] if arm else []) + list(names)
    try:
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_EXCEPTION)
        failed = next((t for t in done if not t.cancelled() and t.exception() is not None), None)
        if failed is None:
            return
        drive["stop"] = True
        for t in pending:
            if t is not arm_task:
                t.cancel()
        if arm_task in pending and drive["busy"]:
            _log(f"⚠ „{names.get(failed, drive.get('label'))}“ abgebrochen: {failed.exception()} — die begonnene "
                 "Fahrt des OTTOeject wird noch abgewartet",
                 en=f'⚠ "{names.get(failed, drive.get("label"))}" aborted: "{failed.exception()}" — waiting '
                    'for the OTTOeject move that already started')
            # Nach dem Notaus fährt nichts mehr: nicht warten. Eine hängende Fahrt
            # endet an ihrem Zeitlimit.
            while not arm_task.done() and drive["busy"] and _farm.get("stop_reason") != "Notaus":
                await asyncio.wait([arm_task], timeout=0.2)
        if arm_task is not None and not arm_task.done():
            arm_task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    except asyncio.CancelledError:
        for t in tasks:
            t.cancel()
        raise
    # Scheitern beide, zählt der Fehler des Arms (er sagt, wo Arm und Platte stehen).
    errors = [t for t in tasks if not t.cancelled() and t.exception() is not None]
    main = arm_task if arm_task in errors else failed
    for t in errors:
        if t is not main:
            name = names.get(t, drive.get("label"))
            _log(f"⚠ Auch „{name}“ ist fehlgeschlagen: {t.exception()}",
                 en=f'⚠ "{name}" failed as well: "{t.exception()}"')
    raise main.exception()


def _door_bed_pair(first: list, second: list) -> bool:
    """Dürfen diese zwei aufeinanderfolgenden Gruppen zusammen laufen? Nur je EIN Schritt:
    „Tür öffnen“ und eine Fahrt, die das Bett sicher senkt. Ein Schritt mit Bedingung bleibt
    für sich, sie wird am Stand VOR ihm ausgewertet."""
    if len(first) != 1 or len(second) != 1:
        return False
    a, b = first[0], second[0]
    if any((s.get("condition") or {}).get("check") for s in (a, b)):
        return False
    for door, bed in ((a, b), (b, a)):
        if start_checks.step_op(door, _macro_kind) == "open_door" and end_height.only_lowers_bed(bed):
            return True
    return False


async def _exec_sequence(steps: list, job: dict, device: Device, use_ams: bool,
                          poll_sec: int, min_min: int, prep_steps: list, fail_steps: list = [],
                          started_with: Optional[list] = None):
    """Eine Schrittfolge abarbeiten.

    `started_with` = die Zyklus-Sequenz, mit der dieser Job begann. Nur der Zyklus
    gibt sie mit — dann darf nach dem Druckende der Rest durch eine inzwischen
    gespeicherte Fassung ersetzt werden (siehe _fresh_cycle_tail)."""
    steps = _filter_disabled(steps)
    groups = _group_steps(steps)

    gi = 0
    after_print = False
    while gi < len(groups):
        if _farm["stopping"]:
            raise RuntimeError("Gestoppt")
        while _farm["paused"] and not _farm["stopping"]:
            await asyncio.sleep(0.5)

        # Vor JEDEM Schritt frisch: Einstellungen und Drucker-Geometrie. Bis v1.1.33
        # wurde die Geometrie einmal zu Beginn des Jobs geladen — eine Position, die
        # man während des Drucks im Drucker-Tab nachjustierte, galt für das Auswerfen
        # NACH genau diesem Druck nicht. Zwei kleine Dateien je Schritt; ein Schritt
        # dauert Sekunden bis Stunden.
        _refresh_live_settings()
        try:
            _farm["geometry"] = _load_farm_geometry()
        except storage.BrokenFile as e:
            # Noch hat sich in diesem Schritt nichts bewegt: anhalten, nach dem
            # Fortsetzen genau diesen Schritt neu laden. Bis v1.1.54 ging der Fehler an
            # _run_farm, das den ganzen Job neu begann oder ihn nach dem Druckstart als
            # „Bewegung hing" verwarf (der fertige Druck blieb ungebucht im Drucker).
            await _hold_for_file(str(e))
            continue
        except Exception as e:
            logger.warning(f"Geometry not loaded: {e}")
            _farm["geometry"] = None

        # Erst hier, mit frischen Einstellungen: Gruppiert wird nur zur Laufzeit, die
        # gespeicherte Sequenz bleibt wie sie ist.
        # Die Gruppen enthalten nur noch, was wirklich ansteht (Vorgezogenes hat _split_prep
        # herausgenommen). Lief der Vorstart nicht fehlerfrei, bleibt es nacheinander.
        if after_print and _farm.get("door_bed_parallel") and not _farm.get("_prep_incomplete") \
                and gi + 1 < len(groups) and _door_bed_pair(groups[gi], groups[gi + 1]):
            groups[gi:gi + 2] = [groups[gi] + groups[gi + 1]]
            _log("⇉ Tür öffnen und Bett senken laufen gleichzeitig",
                 en="⇉ Opening the door and lowering the bed at the same time")
        group = groups[gi]
        label = " + ".join(s.get("label", s.get("type", "?")) for s in group)
        total = len(groups)
        _farm["seq_step_idx"] = gi
        _farm["seq_step_total"] = total
        _farm["seq_step_label"] = label
        # Nur an dieser Stelle steht der Arm leer neben einem laufenden Druck (_adoptable),
        # bis der Vorstart beginnt.
        _farm["_waits_for_print"] = any(s.get("type") == "wait_print" for s in group)
        # Bei JEDEM Schritt mitschreiben: bricht die App hier ab, weiß man danach
        # genau, wo es aufgehört hat (Phase 3.1).
        _persist_state()
        _log(f"▸ {label}", en=f"▸ {label}")

        if len(group) == 1:
            await _run_step_checked(group[0], job, device, use_ams, poll_sec, min_min,
                                    prep_steps, fail_steps)
        else:
            await _run_group(group, job, device, use_ams, poll_sec, min_min, prep_steps, fail_steps)

        step_times.close()
        after_print = after_print or any(s.get("type") == "wait_print" for s in group)

        # Druck ist durch → wurde die Sequenz in der Zwischenzeit geändert, läuft der
        # Rest dieses Zyklus schon nach der neuen Fassung.
        if started_with is not None and any(s.get("type") == "wait_print" for s in group):
            tail = _fresh_cycle_tail(started_with)
            if tail is not None:
                groups = groups[:gi + 1] + _group_steps(tail)
                _log("↻ Sequenz wurde während des Drucks geändert — der Rest dieses "
                     "Zyklus läuft bereits nach der neuen Fassung.", en="↻ The sequence was changed during the print — the rest of this "
                     "cycle already runs on the new version.")
        gi += 1

    _farm["seq_step_idx"] = 0
    _farm["seq_step_total"] = 0
    _farm["seq_step_label"] = ""
    _farm["_waits_for_print"] = False


# ── Slot availability check ──────────────────────────────────
async def _wait_for_slot(slot: str, poll_sec: int):
    """Block until rack slot is free or ready. Raises RuntimeError on stop."""
    while not _farm["stopping"]:
        data = _rack_data()
        if data:
            status = data.get("slots", {}).get(str(slot), {}).get("status", "free")
            if status in ("free", "ready"):
                return
            _log(f"⏳ Fach {slot} ist '{status}' — warte auf Freigabe…", en=f"⏳ Slot {slot} is '{status}' — waiting for release…")
        while _farm["paused"] and not _farm["stopping"]:
            await asyncio.sleep(0.5)
        if _farm["stopping"]:
            raise RuntimeError("Gestoppt")
        await asyncio.sleep(poll_sec)
    raise RuntimeError("Gestoppt")


# ── Zurückstellen statt anhalten (Aktion „defer") ────────────────────────────
DEFER_RECHECK_S = 30.0


def _rack_after_grab(data: dict) -> dict:
    """Ohne Magazin wird das Fach der nächsten Leerplatte durch den Griff frei, bevor
    ein Ablagefach gewählt wird. Ohne diese Vorausschau wartete ein fast volles Regal
    für immer, obwohl der Ablauf selbst Platz schafft."""
    if _farm.get("_plate_ready") or _rack_logic.empty_plate_count(_planned(data)) <= 0:
        return data
    rack, slot, magazine = _plate_source(data)
    key = f"{rack}-{slot}"
    slots = dict(data.get("slots") or {})
    if magazine or not (slots.get(key) or {}).get("empty_plate"):
        return data
    slots[key] = {**(slots.get(key) or {}), "empty_plate": False}
    return {**data, "slots": slots}


async def _defer_reason(job: dict, device: Device, use_ams: bool,
                        cache: Optional[dict] = None) -> Optional[tuple]:
    """(Klasse, Grund), wenn dieser Job jetzt nicht drucken kann und die Strategie
    „zurückstellen" gewählt ist. Unbekannt (AMS nicht lesbar, Höhe unbekannt) ist kein
    Grund: Dann entscheidet der bisherige Weg mit seinen Toren. Ist der Job aber schon
    wegen des Filaments zurückgestellt, bleibt er es, bis das Gegenteil gelesen ist —
    sonst führe die Farm bei jedem Verbindungsaussetzer los."""
    old = job.get("deferred") or {}
    keep = (old["class"], old.get("reason")) if old.get("class") == "ams_unmatched" else None
    try:
        if _estrat("ams_unmatched") == "defer" and use_ams:
            fpath, ftype = _job_file(job)
            loop = asyncio.get_running_loop()
            if fpath and printer_link.is_moonraker(device):
                usage = await loop.run_in_executor(None, print_file.filament_usage, fpath, ftype, job.get("plate"))
                if usage:
                    readable, missing, _ = await _tools_check(device, usage, cache)
                    if not readable and keep:
                        return keep
                    if readable and missing:
                        return "ams_unmatched", ", ".join(m["reason"] for m in missing)
            elif fpath:
                types, colors = await loop.run_in_executor(None, print_file.read_filament_info, fpath, ftype, job.get("plate"))
                if types and any(types):
                    readable, missing, desc = await _ams_check(job, device, types, colors, cache)
                    if not readable and keep:
                        return keep
                    if readable and missing:
                        return "ams_unmatched", desc
        if _estrat("no_slot") == "defer" and _print_height(job) <= end_limit_mm():
            height = job.get("object_height_mm") or (await _job_height(job))[0]
            await _await_release()
            data = _rack_data() if height else {}
            if data:
                real = _rack_logic.real_height(job, height)
                if not _rack_logic.storable(height, _planned(data), real)["ok"]:
                    return "no_slot", f"{height:.0f} mm ist zu hoch für das Regal"
                if _find_slot_for_height(height, exclude_job_id=job.get("id"),
                                         data=_rack_after_grab(data), real_mm=real) is None:
                    return "no_slot", f"kein freies Fach für {height:.0f} mm"
    except Exception as e:
        if str(e) == "Gestoppt":
            return None                 # der Aufrufer prüft den Stopp selbst
        # Nicht prüfbar = unbekannt; der Job wird genommen und die Tore entscheiden.
        _log(f"⚠ Zurückstellen nicht prüfbar für {job.get('fileName')}: {e}", en=f'⚠ Cannot check whether to defer {job.get("fileName")}: "{e}"')
        return keep if _estrat("ams_unmatched") == "defer" and use_ams else None
    return None


def _queue_signature() -> list:
    return [(j.get("id"), j.get("status"), j.get("amsMap"), j.get("fileId"), j.get("plate"))
            for j in _farm["jobs"] if j.get("status") == "pending"]


async def _pick_job(device: Device, use_ams: bool) -> tuple:
    """Nächsten druckbaren Job wählen, bevor sich etwas bewegt → (Job | None,
    unterbrochen). Jeder wartende Job wird höchstens einmal geprüft; was nicht geht,
    rückt in unveränderter Reihenfolge ans Ende."""
    before = _queue_signature()
    chosen, deferred = None, []
    live: dict = {}          # AMS bzw. Köpfe: je Durchgang nur einmal lesen
    for job in [j for j in _farm["jobs"] if j.get("status") == "pending"]:
        reason = await _defer_reason(job, device, bool(_live("use_ams", use_ams)), live)
        if _farm["stopping"] or _farm["paused"] or _queue_signature() != before:
            return None, True       # Lage hat sich geändert → von vorn
        if reason is None:
            chosen = job
            break
        deferred.append((job, reason))
    changed = False
    for job, (cls, text) in deferred:
        old = job.get("deferred") or {}
        if (old.get("class"), old.get("reason")) != (cls, text):
            job["deferred"] = {"class": cls, "reason": text, "at": now_iso()}
            changed = True
            _log(f"⏭ {job.get('fileName')} zurückgestellt: {text}", en=f'⏭ {job.get("fileName")} deferred: "{text}"')
    if deferred:
        moved = [j for j, _ in deferred]
        order = [j for j in _farm["jobs"] if not any(j is m for m in moved)] + moved
        if any(a is not b for a, b in zip(order, _farm["jobs"])):
            _farm["jobs"] = order
            changed = True
    if chosen is not None and chosen.pop("deferred", None) is not None:
        changed = True
    if changed:
        _jobs_changed()
    return chosen, False


async def _wait_deferred() -> None:
    """Alle wartenden Jobs sind zurückgestellt: nichts bewegen, einmal melden, nach
    DEFER_RECHECK_S neu prüfen. Pause, Stopp, Notaus und geänderte Jobs wecken sofort."""
    pending = [j for j in _farm["jobs"] if j.get("status") == "pending"]
    reasons = "; ".join(f"{j.get('fileName')} ({(j.get('deferred') or {}).get('reason', '?')})"
                        for j in pending[:5]) + (" …" if len(pending) > 5 else "")
    head = "1 Job wartet" if len(pending) == 1 else f"{len(pending)} Jobs warten"
    _halt("all_deferred", f"{head}: {reasons}")
    if not _farm.get("_deferred_waiting"):
        _farm["_deferred_waiting"] = True
        _log(f"⏳ {head}: {reasons}", en=f'⏳ Jobs waiting ({len(pending)}): "{reasons}"')
        await _notify(f"⏳ Printloom — {head}\n{reasons}" + _handgriff("all_deferred"))
    signature = _queue_signature()
    for _ in range(int(DEFER_RECHECK_S / 0.5)):
        if _farm["stopping"] or _farm["paused"] or _queue_signature() != signature:
            return
        await asyncio.sleep(0.5)


def _end_deferred_wait() -> bool:
    """Warten auf druckbare Jobs beenden → ob gewartet wurde."""
    waited = bool(_farm.pop("_deferred_waiting", False))
    if _farm.get("error_class") == "all_deferred":
        _clear_error()
    return waited


async def _check_before_job(job: dict, device: Device, use_ams: bool, cycle: list) -> None:
    """Alles, was vor der ersten Bewegung eines Jobs feststehen muss: Höhe, Kollision, Filament."""
    # Höhe VOR jeder Bewegung: Ohne Höhe gibt es kein passendes Fach. Bis
    # v1.1.48 galt dann 1 mm (ein Fach), und ein hohes Teil landete in einem
    # zu niedrigen Fach. Noch hat sich nichts bewegt → Job-Fehler, weiter.
    # Immer neu gemessen: In der Warteschlange stehen auch Höhen aus älteren
    # Versionen, und die Datei kann sich seit dem Einreihen geändert haben.
    measured = {k: v for k, v in (await _measure_job(job)).items() if v or k == "height_exact"}
    if measured:
        _set_job(job["id"], measured)
    elif not (job.get("object_height_mm") or 0) > 0:
        await _notify(f"❌ Printloom — Höhe nicht ermittelbar\n{job['fileName']}")
        raise RuntimeError("Höhe nicht ermittelbar — nicht gedruckt")
    height = job.get("object_height_mm") or 0
    limit = end_limit_mm(cycle)
    by_hand = _print_height(job) > limit      # kommt in kein Fach
    if not by_hand and _too_tall(height, _rack_logic.real_height(job, height)):
        await _notify(f"❌ Printloom — zu hoch für das Regal\n{job['fileName']}")
        raise RuntimeError(f"{height:.0f} mm ist zu hoch für das Regal — nicht gedruckt")
    await _crash_gate(job, device)
    if by_hand:
        # Kein Fehler, aber die Farm bleibt danach stehen: vorher sagen.
        _log(f"⚠ {_print_height(job):.0f} mm hoch, der Arm holt höchstens {limit:.0f} mm — "
             "nach dem Druck wartet die Farm, bis jemand ihn herausnimmt",
             en=f"⚠ {_print_height(job):.0f} mm tall, the arm takes at most {limit:.0f} mm — "
                "after the print the farm waits until someone removes it")
        await _notify(f"⚠ Printloom — Druck muss von Hand entnommen werden\n{job['fileName']}\n"
                      f"{_print_height(job):.0f} mm hoch, der Arm holt höchstens {limit:.0f} mm. "
                      "Die Farm wartet nach dem Druck.")
    # Filament VOR dem Griff prüfen: Bis v1.1.102 fiel es erst auf, wenn die leere
    # Platte schon im Drucker lag, und der Job ließ sich nicht mehr überspringen.
    # Vor dem Senden wird noch einmal geprüft.
    await _ensure_ams_ready(job, device, bool(_live("use_ams", use_ams)))


# ── Main farm coroutine (continuous loop) ────────────────────
def _warn_risky_bed_moves(cycle: list) -> None:
    if end_height.risky_after_print(cycle):
        _log("⚠ Der Zyklus referenziert das Bett oder fährt es relativ (G91), solange der Druck darauf "
             "steht. Diese Fahrten prüft Printloom nicht auf die Druckhöhe",
             en="⚠ The cycle homes the bed or moves it relatively (G91) while the print is still on it. "
                "Printloom does not check these moves against the print height")


def _release_farm_flag() -> None:
    base = _arm_base()
    if base:
        task = asyncio.create_task(arm_owner.farm_ended(base, lambda: not _farm.get("running")))
        _side_tasks.add(task)
        task.add_done_callback(_side_tasks.discard)


async def _run_farm(bambu_id: int, use_ams: bool, poll_sec: int, min_min: int,
                     seq_new: list, seq_next: list, adopt=None):
    """`adopt`: ID eines Jobs, dessen Druck nach einem Neustart von Printloom noch läuft."""
    db = SessionLocal()
    try:
        device = db.query(Device).filter(
            Device.id == bambu_id,
            Device.device_type.in_(printer_link.FARM_PRINTER_TYPES),
        ).first()
        if not device:
            raise RuntimeError("Drucker der Farm nicht gefunden")
    finally:
        db.close()

    completed = 0
    aborted = False          # Task abgebrochen (Force-Reset)
    cur_slot: Optional[str] = None
    # Nach einem übernommenen Druck geht es mit dem Rest des Zyklus weiter, wie zwischen zwei Jobs.
    first_start_done = adopt is not None
    _farm["_bed_off"] = True      # Bettlage unbekannt, bis eine Bettfahrt lief (_bed_to_handover)
    _farm["_door_shut"] = adopt is not None and _cycle_shuts_door(seq_next)
    # Reste aus einem früheren Lauf entsorgen (Greifer-Merker, Homing-Monitor).
    _farm.pop("_plate_ready", None)
    _farm["_in_first_start"] = False
    _old_task = _farm.pop("_homing_task", None)
    if _old_task is not None:
        _old_task.cancel()
    _farm.pop("_moon_homing", None)   # Homing-Antwort eines früheren Laufs (U1)
    for key in ("_deferred_waiting", "_skip_job", "_restart_job", "_storing", "_resume_due",
                "_moving_plate", "_known_run", "_printer_held", "_z_homed_on", "_before_mark",
                "_print_taken", "_arm_read_after"):
        _farm.pop(key, None)
    for job in _farm["jobs"]:
        job.pop("deferred", None)     # dieser Lauf prüft neu

    _farm["_run_device"], _farm["_own_files"] = device, []
    step_times.reset()
    # Bis der Drucker den letzten Druck sicher nennt, ist jeder unbekannt: lieber einmal nachfragen.
    _farm["_known_run"] = (None, None)
    try:
        if adopt is None:
            await _full_report(device)
            _note_run()           # der Start verlangt ein leeres Bett: was davor lief, zählt nicht
        _log("═══ Auto Farm aktiv — wartet auf Jobs ═══", en="═══ Auto Farm active — waiting for jobs ═══")
        if adopt is None and _has_door() and not _cycle_opens_door_first([*seq_new, *seq_next]):
            _log("ℹ Keine Sequenz öffnet die Tür des Druckers vor dem ersten Einlegen — sie muss offen sein",
                 en="ℹ No sequence opens the printer door before the first load — it has to be open")
        _warn_risky_bed_moves(seq_next)

        while not _farm["stopping"]:
            # Geänderte Einstellungen übernehmen (nur bei geänderter Datei).
            _refresh_live_settings()
            # Sequenzen ebenso: bis v1.1.33 galten sie für den GANZEN Lauf so, wie sie
            # beim Start gespeichert waren — eine Änderung im Sequenz-Editor wirkte erst
            # nach Stopp und Neustart der Farm. Jetzt ab dem nächsten Job (und für den
            # laufenden ab dem Druckende, siehe _fresh_cycle_tail).
            _neu = _read_sequences()
            if _neu is not None and (_neu["seq_next"] != seq_next or _neu["seq_new"] != seq_new):
                seq_new, seq_next = _neu["seq_new"], _neu["seq_next"]
                _log("↻ Sequenzen neu geladen — gelten ab diesem Job", en="↻ Sequences reloaded — they apply from this job")
                _warn_risky_bed_moves(seq_next)

            # Respect pause
            while _farm["paused"] and not _farm["stopping"]:
                await asyncio.sleep(0.5)
            if _farm["stopping"]:
                break

            # Hier gehört nichts in den Greifer. Hängt nach einem gescheiterten Job noch
            # etwas daran (oder ist es unbekannt), erst klären, bevor überhaupt etwas fährt:
            # Als Nächstes käme Parken oder die Referenzfahrt.
            try:
                await _idle_arm_gate()
                await _gripper_gate("Nächster Job")
            except RuntimeError:
                break
            # Reste des gescheiterten Jobs: Sie verhinderten Parken und Referenzfahrt.
            _farm.pop("_restart_job", None)
            _farm.pop("_plate_ready", None)

            # Find next pending job
            pending = [j for j in _farm["jobs"] if j["status"] == "pending"]
            if not pending and adopt is None:
                _end_deferred_wait()
                # KEIN Auto-Stop mehr: leere Warteschlange → Leerlauf, bis ein neuer
                # Job kommt (oder manuell gestoppt / per Update neugestartet wird).
                if not _farm["idle"]:
                    _farm["idle"] = True
                    # Nur parken, wenn schon einmal gehomt wurde (First Start lief) — sonst
                    # ist die Maschine ungehomt und PARK wäre unsicher.
                    if first_start_done:
                        _log("⏸ Warteschlange leer — OTTOeject parkt, warte auf neue Jobs…", en="⏸ Queue empty — OTTOeject parks, waiting for new jobs…")
                        # Arm PARKEN, statt vor dem Regal stehen zu bleiben. Beim nächsten
                        # Job wird neu gehomt: Klipper schaltet in der Wartezeit die Motoren
                        # per idle_timeout ab → Referenz geht verloren.
                        try:
                            await _redo(lambda: _do_macro("PARK_OTTOEJECT"))
                        except Exception as e:
                            _log(f"⚠ Parken beim Leerlauf fehlgeschlagen: {e}", en=f'⚠ Parking on idle failed: "{e}"')
                        _farm["_parked_idle"] = True   # → nächster Job homt zuerst
                    else:
                        _log("⏸ Warteschlange leer — warte auf neue Jobs…", en="⏸ Queue empty — waiting for new jobs…")
                _farm["current_job_id"] = None
                _farm["current_job_idx"] = -1
                _farm["_current_job_name"] = ""
                _farm["_current_job_slot"] = ""
                await asyncio.sleep(2)
                continue

            # 2.5 Betriebszeiten: einen NEUEN Job nur im Zeitfenster starten.
            # Außerhalb wird gewartet; danach zurück an den Schleifenanfang, damit
            # Pause/Stop/Queue erneut geprüft werden.
            adopting = adopt is not None
            if not adopting and not _now_in_operating_window():
                await _wait_operating_window()
                continue
            # Erst wählen (ohne Bewegung), dann ggf. Countdown und Referenzfahrt.
            if adopting:
                job, interrupted = next((j for j in _farm["jobs"] if j["id"] == adopt), None), True
                adopt = None
            else:
                job, interrupted = await _pick_job(device, use_ams)
            if job is None:
                if not interrupted:
                    await _wait_deferred()
                continue
            # Gemerkt, bis ein Job wirklich startet: Kommt die zweite Wahl nicht zustande,
            # folgen Countdown und Referenzfahrt beim nächsten Durchlauf.
            waited = _end_deferred_wait() or bool(_farm.get("_resume_due"))
            _farm["_resume_due"] = waited
            # Aus dem Leerlauf heraus: 15-Sekunden-Countdown vor dem nächsten Job
            # (im Header sichtbar). Direkt aufeinanderfolgende Jobs (idle == False)
            # starten ohne Extra-Countdown — der Auswurf-Zyklus liegt dazwischen.
            if (_farm["idle"] or waited) and not adopting:
                if not await _prestart_countdown():
                    continue   # gestoppt oder Job entfernt → Schleife neu bewerten
                # Während des Countdowns kann der Nutzer die Reihenfolge ändern
                # (Drag/↑↓ → /jobs/reorder) oder eine Spule wechseln. Darum neu wählen,
                # noch vor der Referenzfahrt.
                job, interrupted = await _pick_job(device, use_ams)
                if job is None:
                    if not interrupted:
                        await _wait_deferred()
                    continue
                _farm["idle"] = False
                _farm.pop("_resume_due", None)
                # Nach dem Leerlauf zuerst REFERENZFAHRT: Klipper kann in der Wartezeit
                # per idle_timeout die Motoren abgeschaltet haben (verlorene Referenz).
                # Danach läuft der Zyklus normal weiter.
                parked = _farm.pop("_parked_idle", False)
                if (parked or waited) and first_start_done:
                    _log("↑ Referenzfahrt nach Leerlauf (OTTOeject homen)…", en="↑ Homing after idle (OTTOeject)…")
                    try:
                        await _redo(lambda: _do_macro("OTTOEJECT_HOME"))
                    except Exception as e:
                        _log(f"⚠ Homing nach Leerlauf fehlgeschlagen: {e}", en=f'⚠ Homing after idle failed: "{e}"')
            try:
                # Noch vor dem Griff ins Regal. Vor dem Einlegen wird noch einmal geprüft.
                if not adopting and await _foreign_print(device):
                    _book_foreign_print()
                    await _printer_gate(device, "Nächster Job", need_bed_empty=True)
                    # Das kann Stunden gedauert haben: neu wählen, neu referenzieren.
                    _farm["_resume_due"] = True
                    continue
            except RuntimeError:
                break                    # gestoppt
            # Find the index in the full jobs list for UI compat
            for idx, j in enumerate(_farm["jobs"]):
                if j["id"] == job["id"]:
                    _farm["current_job_idx"] = idx
                    break

            _farm["current_job_id"] = job["id"]
            _farm.pop("_restart_job", None)
            _farm.pop("_print_taken", None)     # galt dem vorigen Druck dieses Jobs
            cur_slot = job["slot"]
            _log(f"── Job: {job['fileName']} ──", en=f"── Job: {job['fileName']} ──")

            # Name und Fach stehen im gesicherten Zustand: Bricht die App ab, sagt der
            # Hinweis danach, welcher Job wo stand (bis v1.1.46 immer leer).
            _farm["_current_job_name"] = job.get("fileName") or ""
            _farm["_current_job_slot"] = job.get("slot") or ""
            # Immer ohne Fach beginnen: Das Fach wählt die Farm live während des Drucks.
            # Ein altes Fach am Job (nach „↺ Reset", Neustart, Bergung) zeigte bis
            # v1.1.64 womöglich auf ein inzwischen belegtes Fach — dort hätte der Arm
            # die fertige Platte abgelegt.
            if adopting:
                cur_slot = job.get("slot") or "1-0"
                fach = (_rack_data().get("slots") or {}).get(cur_slot) or {}
                if fach.get("status") != "printing" or fach.get("empty_plate"):
                    cur_slot = "1-0"      # inzwischen anders belegt: neu wählen
                _farm["_bed_load"] = {"job": job["id"], "mm": _print_height(job)}
                _set_job(job["id"], {"status": "printing", "slot": cur_slot, "reason": ""})
                _farm["_adopted_job"] = job["id"]
                _log(f"↻ Laufender Druck übernommen: {job['fileName']}", en=f"↻ Took over the running print: {job['fileName']}")
            else:
                _set_job(job["id"], {"status": "running", "slot": "1-0"})
                cur_slot = "1-0"
            job_started_at = datetime.now()   # wall-clock for the per-file history (B.2)
            if adopting:
                job_started_at = datetime.fromtimestamp(_farm["bed_print"]["sent_at"])
            job_start_kwh  = await _read_energy_kwh(bambu_id)   # plug energy counter (3.1)

            try:
                if not adopting:
                    await _check_before_job(job, device, use_ams, seq_next)
                # First Start runs exactly ONCE before the first job's cycle
                # (one-time homing + Z200). `seq_new` = First Start, `seq_next` = cycle.
                _farm["_cycle"] = seq_next           # auch ein Einlegen im First Start braucht ihn
                if not first_start_done:
                    if _filter_disabled(seq_new):
                        _log("▶ First Start (einmaliges Homing)…", en="▶ First start (one-time homing)…")
                        _farm["_in_first_start"] = True
                        try:
                            await _exec_sequence(seq_new, job, device, use_ams, poll_sec, min_min, [], [])
                        finally:
                            _farm["_in_first_start"] = False
                    first_start_done = True

                # The recurring cycle runs for EVERY job. Steps flagged `prep` are
                # pulled out and handed to _wait_print so they fire ~1 min before
                # the print ends (pre-positioning) instead of in their normal slot.
                cycle_normal, cycle_prep = _split_prep(seq_next)
                if adopting:
                    cycle_normal = _filter_disabled(cycle_normal)
                    at = next(i for i, s in enumerate(cycle_normal) if s.get("type") == "wait_print")
                    cycle_normal = cycle_normal[at:]
                # Übergabe: hat der First Start die Platte schon geholt, startet Job 1
                # direkt hinter dem Zyklus-Griff (inkl. „Tür öffnen" davor — Tür ist
                # offen, Arm steht mit Platte vor dem Drucker).
                if _farm.get("_plate_ready"):
                    cycle_normal = _handover_trim(cycle_normal)
                # Bergungs-Sequenz für die 'eject'-Strategie bei Druckfehler (Z200 → Tür →
                # Auswurf → Einlagern der fehlgeschlagenen Platte). Bei Erfolg ungenutzt.
                eject_recovery = _eject_recovery_steps(seq_next)
                by_hand = False
                try:
                    await _exec_sequence(cycle_normal, job, device, use_ams, poll_sec, min_min,
                                         cycle_prep, eject_recovery, started_with=seq_next)
                except _FinishedByHand:
                    by_hand = True       # fertig, liegt aber in keinem Fach
                    if job.get("slot") not in (None, "", "1-0"):
                        _release_reserved(job["slot"])
                    _set_job(job["id"], {"slot": "1-0", "by_hand": True})
                finally:
                    _farm["_waits_for_print"] = False
                completed += 1
                actual_min = (datetime.now() - job_started_at).total_seconds() / 60.0
                end_kwh  = await _read_energy_kwh(bambu_id)
                used_kwh = 0.0
                if job_start_kwh is not None and end_kwh is not None and end_kwh >= job_start_kwh:
                    used_kwh = round(end_kwh - job_start_kwh, 4)
                _set_job(job["id"], {"status": "done"})
                if not by_hand:
                    _book_stored(job["slot"])
                # Projekt-Fortschritt abhaken (Job trägt tag "proj:<itemId>").
                tag = job.get("tag") or ""
                # Bei Mehr-Platten-Dateien ist ein Stück erst mit seiner letzten Platte
                # fertig; bis v1.1.64 zählte jede Platte als ein ganzes Stück.
                letzte = not job.get("plateTotal") or job.get("plate") == job.get("plateTotal")
                if tag.startswith("proj:") and letzte:
                    try:
                        from app.routers import project
                        project.mark_item_printed(tag[5:])
                    except Exception as e:
                        logger.warning(f"project mark done failed: {e}")
                used_g = await _job_filament_g(job)
                _record_success(round(actual_min) or job.get("estimatedMinutes") or 0,
                                used_kwh, used_g)
                if not adopting:      # sonst fehlte der Strom vor dem Neustart in der Schätzung
                    _record_duration(job.get("fileId"), actual_min, used_kwh)
                where = "von Hand entnommen" if by_hand else f"Fach {job['slot']}"
                _record_event("print_done", job.get("fileName", ""), where)
                _record_completed(job, "done", job_started_at, datetime.now(), actual_min)
                cur_slot = None
                _farm["current_job_id"] = None
                _log(f"✓ Fertig: {job['fileName']}", en=f"✓ Done: {job['fileName']}")
                await _notify(
                    f"✅ Printloom — Druck fertig\n{job['fileName']}\n{where}"
                )

            except _EjectRecovered as e:
                # Druckfehler, dessen Platte geborgen (ausgeworfen + eingelagert) wurde →
                # Fach bleibt BELEGT (Platte liegt drin), nächster Job lädt eine frische
                # Platte und startet. Kein blockierender Fehlerzustand.
                msg = str(e)
                _log(f"🔴 {msg}", en=f'🔴 "{msg}"')
                _record_failure(msg)
                _record_event("error", job.get("fileName", ""), msg[:70])
                _record_completed(job, "ejected", job_started_at, datetime.now(),
                                  (datetime.now() - job_started_at).total_seconds() / 60.0, msg[:120])
                _set_job(job["id"], {"status": "error", "reason": msg[:200]})
                _book_stored(job["slot"], job.get("fileName", ""))
                cur_slot = None
                _farm["current_job_id"] = None
                _clear_error()
                await _notify(f"➡️ Printloom — weiter nach Druckfehler\n{job['fileName']}\n"
                              "Platte eingelagert, nächster Job startet.")

            except _PlateSwapped as e:
                _log(f"↻ {e}", en="↻ Failed print ejected & stored — the job starts over")
                _record_failure("Druck fehlgeschlagen (FAILED)")
                _record_completed(job, "ejected", job_started_at, datetime.now(),
                                  (datetime.now() - job_started_at).total_seconds() / 60.0, str(e))
                _book_stored(job["slot"], job.get("fileName", ""))
                _set_job(job["id"], {"status": "pending", "slot": "1-0", "progress": 0, "remaining": 0})
                cur_slot = None
                _farm["current_job_id"] = None
                _clear_error()

            except storage.BrokenFile as e:
                # Eine Datendatei (Regal, Geometrie, …) ist unlesbar. Kein Job-Fehler und
                # kein Farm-Ende: anhalten, melden, nach dem Fortsetzen derselbe Job.
                _pause_for_file(str(e))
                await _notify(f"🛑 Printloom — Datei unlesbar\n{e}" + _handgriff("file_broken"))
                while _farm["paused"] and not _farm["stopping"]:
                    await asyncio.sleep(0.5)
                if _farm["stopping"]:
                    break
                _clear_error()
                _resume_after_move_timeout(job, cur_slot, job_started_at,
                                           "Datei war mitten im Druckablauf unlesbar — Platte prüfen")
                cur_slot = None
                continue

            except _MoveTimeout as e:
                # Hängende Bewegung (Phase 3.3): Der Arm steht an unbekannter Stelle,
                # evtl. mit Platte. Weiterfahren wäre die schlechteste Option — also
                # Position als unbekannt markieren (erzwingt Referenzfahrt) und nach
                # der eingestellten Strategie reagieren.
                msg = str(e)
                action = _estrat("move_timeout")
                _log(f"⏱ {msg} — Strategie: {action}", en=f'⏱ "{msg}" — strategy: {action}')
                _record_failure(msg)
                _record_event("error", job.get("fileName", ""), msg[:70])
                push = f"⏱ Printloom — Bewegung hängt\n{job['fileName']}\n{msg}"
                if action in ("stop", "pause"):
                    await _notify(push + _handgriff("move_timeout"))
                if action == "stop":
                    _halt("move_timeout", msg, stop=True)
                    break
                if action == "pause":
                    _halt("move_timeout", f"{msg} — OTTOeject prüfen, dann fortsetzen "
                                          f"(es wird zuerst referenziert)", pause=True)
                    while _farm["paused"] and not _farm["stopping"]:
                        await asyncio.sleep(0.5)
                    if _farm["stopping"]:
                        break
                    _clear_error()
                    _resume_after_move_timeout(job, cur_slot, job_started_at)
                    cur_slot = None
                    continue
                # skip/ignore → Job als Fehler werten und weitermachen
                _record_completed(job, "error", job_started_at, datetime.now(),
                                  (datetime.now() - job_started_at).total_seconds() / 60.0, msg[:120])
                _set_job(job["id"], {"status": "error", "reason": msg[:200]})
                if cur_slot:
                    _release_reserved(job["slot"])
                cur_slot = None
                _farm["current_job_id"] = None
                # Auch beim Überspringen nicht von selbst weiterfahren: Nach einem Hänger
                # weiß niemand, wo Arm und Platte stehen.
                try:
                    await _hold_until_resumed(
                        f"{msg} — Job übersprungen. OTTOeject prüfen und eine Platte von Hand "
                        f"abnehmen, dann fortsetzen", push, cls="move_timeout")
                except RuntimeError:
                    break

            except _RestartJob as e:
                _farm.pop("_restart_job", None)
                _farm.pop("_plate_ready", None)
                _left = _farm.pop("_homing_task", None)
                if _left is not None:
                    _left.cancel()
                _set_job(job["id"], {"status": "pending", "progress": 0, "remaining": 0})
                if job.get("slot") not in (None, "", "1-0"):
                    _release_reserved(job["slot"])
                cur_slot = None
                _farm["current_job_id"] = None
                _clear_error()
                _log(f"↻ {e}", en="↻ The plate was removed or put back — the job starts over")

            except RuntimeError as e:
                msg = str(e)
                if msg == "Gestoppt":
                    _stop_propagated()
                    break
                _log(f"FEHLER: {msg}", en=f'ERROR: "{msg}"')
                _record_failure(msg)
                _record_event("error", job.get("fileName", ""), msg[:70])
                _record_completed(job, "error", job_started_at, datetime.now(),
                                  (datetime.now() - job_started_at).total_seconds() / 60.0, msg[:120])
                _set_job(job["id"], {"status": "error", "reason": msg[:200]})
                if cur_slot:
                    _release_reserved(job["slot"])
                cur_slot = None
                _farm["current_job_id"] = None
                _report_error(msg)
                await _notify(f"❌ Printloom — Job fehlgeschlagen\n{job['fileName']}\n{msg}")
                # Continue loop — pick up next pending job

    except asyncio.CancelledError:
        aborted = True
        raise

    except Exception as e:
        _halt("internal_error", str(e))
        _log(f"FEHLER (unhandled, {type(e).__name__}): {e}", en=f'ERROR (unhandled, {type(e).__name__}): "{e}"')
        for j in _farm["jobs"]:
            if j["status"] in ("running", "sending", "printing"):
                j["status"] = "error"
                j["reason"] = str(e)[:200] or type(e).__name__
        if cur_slot:
            _release_reserved(job["slot"])      # vor dem Auswerfen kann umgebucht worden sein

    finally:
        step_times.abort()      # ohne folgenden Druck zählt der Wechsel nicht in den Schnitt
        # Zuerst: Ein offener Neustart-Vermerk würde sonst auch das Parken verhindern.
        _farm.pop("_restart_job", None)
        # Nie abgeholten Homing-Monitor (nowait ohne wait_homing / Abbruch) beenden.
        _left_task = _farm.pop("_homing_task", None)
        if _left_task is not None:
            _left_task.cancel()
        if completed > 0 and _farm.get("stop_reason") == "Notaus":
            # Nach dem Notaus bewegt sich nichts mehr, auch kein Aufräumen.
            _log("Abschluss: nach Notaus kein Parken", en="Finish: no parking after emergency stop")
        elif completed > 0 and (aborted or _farm.get("needs_home")
                                or (_farm.get("arm") or {}).get("holding") == "unknown"):
            # Nach Hänger oder Abbruch kann der Arm noch im Drucker stecken. Parken würde
            # erst referenzieren und dann losfahren — ohne dass jemand nachgesehen hat.
            _log("Abschluss: kein Parken — Lage des OTTOeject unbekannt, bitte nachsehen",
                 en="Finish: no parking — OTTOeject position unknown, please check")
        elif completed > 0:
            _log("Abschluss: OTTOeject parken…", en="Finish: parking the OTTOeject…")
            try:
                await _do_macro("PARK_OTTOEJECT", _after_stop=True)
            except (_ArmHeld, Exception) as e:      # im Aufräumen wird nicht gehalten
                _log(f"Warnung PARK_OTTOEJECT: {e}", en=f'Warning PARK_OTTOEJECT: "{e}"')

        # Reset any slots still reserved as 'printing' — plate was grabbed, farm
        # stopped before store. Diese Fächer haben normalerweise noch KEINE
        # physische Platte (die liegt im Drucker). Wir loggen sie aber, damit der
        # Nutzer prüfen kann, falls der Stopp ausnahmsweise mitten im Einlagern kam.
        try:
            freed = _free_reserved_slots()
            if freed:
                _log(f"⚠ Reservierte Fächer beim Stopp freigegeben: {', '.join(freed)} "
                     f"— falls dort doch eine Platte liegt, im Rack Manager prüfen", en=f"⚠ Reserved slots released on stop: {', '.join(freed)} "
                     f"— if a plate is there after all, check in the Rack Manager")
        except Exception as e:
            _log(f"⚠ Fächer beim Stopp nicht freigegeben ({e}) — Regal prüfen",
                 en=f'⚠ Slots not released on stop ("{e}") — check the rack')

        # Fertige fallen weg, was mitten im Ablauf war, wird Fehler „Abgebrochen".
        # Bis v1.1.57 fiel ein laufender Job beim Stopp ganz aus der Liste.
        _farm["jobs"] = farm_queue.finalize_after_stop(_farm["jobs"])
        _jobs_changed()

        _farm["running"] = False
        _farm["stopping"] = False
        _farm["paused"] = False
        _farm["idle"] = False
        _farm["start_countdown"] = 0
        _farm["current_job_id"] = None
        _farm["current_job_idx"] = -1
        _farm["seq_step_idx"] = 0
        _farm["seq_step_total"] = 0
        _farm["seq_step_label"] = ""
        _farm["_last_gcode_time"] = None
        _farm.pop("_restart_job", None)
        if _farm.get("error_class") in ("all_deferred", "no_slot"):
            _clear_error()           # die Farm wartet nicht mehr
        # stop_reason intentionally kept — frontend reads it once after running→False
        _settle_after_run()
        _record_event("farm_stop", "", _farm.get("stop_reason") or "")
        _log("═══ Auto Farm beendet ═══", en="═══ Auto Farm finished ═══")
        _release_farm_flag()         # nebenher: Der Stopp wartet nicht auf das Netz

        # Auto-Abschaltung (3.2): nach Leerlauf die Steckdose abschalten, sofern
        # konfiguriert und die Farm regulär (nicht manuell) durchgelaufen ist.
        try:
            idle_min = int(_read_config(SETTINGS_PATH, _DEFAULT_SETTINGS).get("idle_off_min", 0) or 0)
            if idle_min > 0 and completed > 0 and _device_settings(bambu_id).get("plug_type", "none") != "none":
                _log(f"⏻ Auto-Abschaltung in {idle_min} min geplant (sofern kein neuer Job startet)", en=f"⏻ Auto power-off scheduled in {idle_min} min (unless a new job starts)")
                asyncio.create_task(_idle_shutdown_after(bambu_id, idle_min))
        except Exception as e:
            logger.warning(f"idle shutdown scheduling failed: {e}")


# ── Pydantic schemas ─────────────────────────────────────────
class JobIn(BaseModel):
    id: int
    fileId: int
    fileName: str
    slot: str
    status: str = "pending"
    progress: int = 0
    remaining: int = 0
    estimatedMinutes: Optional[int] = None
    amsMap: Optional[str] = None
    layerHeightMm: float = 0.0
    object_height_mm: Optional[float] = None
    plate: Optional[int] = None
    plateTotal: Optional[int] = None   # Gesamt-Plattenzahl der Multi-Plate-.3mf (für „Platte 3/13")
    plateName: Optional[str] = None    # Slicer-Plattenname (plater_name) — Anzeige statt „Platte N"
    tag: Optional[str] = None   # z. B. "proj:<itemId>" → Projekt-Fortschritt (Abhaken)


class EnqueueRequest(BaseModel):
    id: Optional[int] = None   # None = der Server vergibt die nächste freie ID
    fileId: int
    fileName: str
    slot: str
    amsMap: Optional[str] = None
    layerHeightMm: float = 0.0
    object_height_mm: Optional[float] = None
    plate: Optional[int] = None
    plateTotal: Optional[int] = None   # Gesamt-Plattenzahl der Multi-Plate-.3mf (für „Platte 3/13")
    plateName: Optional[str] = None    # Slicer-Plattenname (plater_name)
    tag: Optional[str] = None   # z. B. "proj:<itemId>"


class StartRequest(BaseModel):
    bambu_id: int
    use_ams: bool = True
    poll_interval: int = 20
    min_print_minutes: int = 0
    # Seit v1.1.58 optional: Die Farm nimmt ihre eigene Liste. Eine ältere Seite
    # (Browser-Cache) schickt ihre noch; unbekannte Jobs daraus werden angehängt.
    jobs: List[JobIn] = []
    by: Literal["user", "ai"] = "user"


class ReorderPayload(BaseModel):
    job_ids: List[int] = []


class SequencesPayload(BaseModel):
    # Unbekannte Felder sind ein Fehler: Die Bibliothek schickte bis v1.1.57 ein Feld
    # „sequences", das hier still wegfiel, und meldete trotzdem „übernommen".
    model_config = ConfigDict(extra="forbid")
    seq_new:  List[dict] = []
    seq_next: List[dict] = []

class SettingsPayload(BaseModel):
    poll_interval:     int  = 20
    min_print_minutes: int  = 0
    use_ams:           bool = True
    hms_ignore:        List[str] = ["0C00-0100-0001-0004"]
    power_price_eur_kwh:   float = 0.30
    machine_rate_eur_h:    float = 0.0
    filament_price_eur_kg: float = 20.0
    idle_off_min:          int   = 0
    move_timeout_s:        int   = 180
    conn_alarm:            bool  = True
    progress_stall_min:    int   = 0
    error_strategy:        dict  = {}
    failed_retries:        int   = farm_settings.DEFAULTS["failed_retries"]
    end_z_mm:              int   = farm_settings.DEFAULTS["end_z_mm"]
    timezone:                str  = ""         # IANA-TZ des Nutzers (z. B. "Europe/Berlin")
    operating_hours_enabled: bool = False
    operating_schedule:      List[dict] = []   # 7 Einträge [{enabled,start,end}], Index 0=Mo
    exact_color_only:        bool = False      # nur exakte Farbe drucken, sonst pausieren
    door_bed_parallel:       bool = False      # Bett senken, während die Tür aufgeht
    # Legacy (vor v1.0.59) — weiterhin akzeptiert für alte Clients/Backups:
    operating_start:         str  = "22:00"
    operating_end:           str  = "06:00"
    operating_days:          List[int] = [0, 1, 2, 3, 4, 5, 6]

    @field_validator("poll_interval", "min_print_minutes", "power_price_eur_kwh", "machine_rate_eur_h",
                     "filament_price_eur_kg", "idle_off_min", "move_timeout_s", "progress_stall_min",
                     "failed_retries", "end_z_mm", mode="before")
    @classmethod
    def _kein_bool(cls, v):
        if isinstance(v, bool):         # pydantic machte aus True sonst eine 1
            raise ValueError("Zahl erwartet, kein Ja/Nein")
        return v

class QueuePayload(BaseModel):
    jobs: List[dict] = []


# ── Endpoints ────────────────────────────────────────────────
def _assert_released() -> None:
    """Nach einem Notaus startet nichts, bis „Betrieb fortsetzen" gedrückt wurde."""
    from app.routers.control import assert_released
    db = SessionLocal()
    try:
        assert_released(db)
    finally:
        db.close()


def _resume_after_move_timeout(job: dict, cur_slot, job_started_at,
                               fehler: str = "Bewegung hing nach dem Druckstart — Platte prüfen") -> None:
    """Nach „Bewegung hängt → pausieren" und Fortsetzen: Was wird aus dem Job?

    Bis v1.1.44 blieb er „running" stehen, und die Farm nahm den nächsten.
    - Druck noch nicht gestartet (running): derselbe Job beginnt neu. Liegt noch
      etwas im Greifer oder Drucker, halten ihn die Tore an.
    - Druck lief schon (sending/printing): Fehler, kein automatischer Nachdruck."""
    status = next((j.get("status") for j in _farm["jobs"] if j.get("id") == job["id"]), None)
    if status == "running":
        _set_job(job["id"], {"status": "pending", "progress": 0, "remaining": 0})
        _log("↻ Fortgesetzt — der Job beginnt neu", en="↻ Resumed — the job starts over")
    else:
        slot = str(job.get("slot") or "")
        if ((_rack_data() or {}).get("slots") or {}).get(slot, {}).get("status") == "locked":
            fehler = f"{fehler} (Fach {slot} gilt als belegt)"
        _log(f"🔴 {fehler}", en=f'🔴 "{fehler}"')
        _record_completed(job, "error", job_started_at, datetime.now(),
                          (datetime.now() - job_started_at).total_seconds() / 60.0, fehler)
        _set_job(job["id"], {"status": "error", "reason": fehler})
        if cur_slot:
            _release_reserved(job["slot"])
    _farm["current_job_id"] = None


def _validate_sequences(seq_data: dict) -> list:
    """Was an den gespeicherten Sequenzen kaputt ist → Liste von Problemen
    (geometry_check.problem: Vorlage + Werte, übersetzbar). Leer = startklar.

    Bis v1.1.45 startete die Farm auch mit leerem Zyklus oder einem Zyklus ohne
    „Druckdatei senden": Sie lief los und beendete jeden Job als „fertig", oder ein
    unbekannter Schritt fiel erst mitten im Lauf auf."""
    problems = []
    for name in ("seq_new", "seq_next"):
        for st in _filter_disabled(seq_data.get(name) or []):
            label = st.get("label") or st.get("type") or "?"
            t = st.get("type")
            if t not in sequence_steps.STEP_TYPES:
                problems.append(_geometry_check.problem("seq_unknown_type", "error",
                                  "Unbekannte Schritt-Art „{0}“ in „{1}“", [str(t), label]))
                continue
            for field in ("seconds", "z", "feed"):
                v = st.get(field)
                if v in (None, ""):
                    continue
                try:
                    float(v)
                except (TypeError, ValueError):
                    problems.append(_geometry_check.problem("seq_not_a_number", "error",
                                      "Schritt „{0}“: {1} ist keine Zahl ({2})", [label, field, str(v)]))
            if t == "app_op" and str(st.get("value") or "").strip().lower() not in _motion.APP_OP_KEYS:
                problems.append(_geometry_check.problem("seq_unknown_op", "error",
                                  "Schritt „{0}“: unbekannte Printloom-Op „{1}“",
                                  [label, str(st.get("value") or "")]))
    # Mit Platte am Arm lehnt _do_macro die Referenzfahrt ab. Das soll vor dem Start
    # auffallen, nicht nach dem ersten Druck.
    for name in ("seq_new", "seq_next"):
        haelt = False
        for st in _filter_disabled(seq_data.get(name) or []):
            if st.get("prep"):
                continue
            val = str(st.get("value") or "")
            op = val.strip().lower() if st.get("type") == "app_op" else \
                _macro_kind(val) if st.get("type") == "macro" else None
            if op in ("grab", "grab_magazine", "eject"):
                haelt = True
            elif op in ("place", "load", "store"):
                haelt = False
            elif haelt and st.get("type") in ("macro", "klipper_gcode") and "OTTOEJECT_HOME" in val.upper():
                problems.append(_geometry_check.problem("seq_home_with_plate", "error",
                                  "Schritt „{0}“ referenziert mit einer Platte am Greifer — vor das Greifen "
                                  "oder hinter das Ablegen setzen", [st.get("label") or "OTTOEJECT_HOME"]))
    # Das Tor vor dem Einlegen verlangt einen gebuchten Griff (_require_plate). Kennt Printloom
    # keinen Schritt als Griff, hielte die Farm bei jedem Job an, ohne die Ursache zu nennen.
    schritte = [st for name in ("seq_new", "seq_next") for st in _filter_disabled(seq_data.get(name) or [])]
    ops = [str(st.get("value") or "").strip().lower() if st.get("type") == "app_op"
           else _macro_kind(str(st.get("value") or "")) if st.get("type") == "macro" else None
           for st in schritte]
    if any(op in ("place", "load") for op in ops) and not any(op in ("grab", "grab_magazine") for op in ops):
        einlegen = next(st for st, op in zip(schritte, ops) if op in ("place", "load"))
        problems.append(_geometry_check.problem("seq_place_without_grab", "error",
                          "Schritt „{0}“ legt eine Platte ein, aber kein Schritt holt sie erkennbar — zum Greifen "
                          "„Aus Magazin holen“ oder ein Macro GRAB_FROM_RACK oder GRAB_FROM_SLOT_… verwenden",
                          [einlegen.get("label") or str(einlegen.get("value") or "")]))
    cycle = _filter_disabled(seq_data.get("seq_next") or [])
    waits = sum(1 for s in cycle if s.get("type") == "wait_print")
    if waits != 1:
        problems.append(_geometry_check.problem("seq_wait_print", "error",
                          "Der Zyklus braucht genau einen Schritt „Auf Druckende warten“ (gefunden: {0})",
                          [str(waits)]))
    if not any(s.get("type") == "send_file" for s in cycle):
        problems.append(_geometry_check.problem("seq_no_send", "error",
                          "Der Zyklus sendet keine Druckdatei (Schritt „Druckdatei senden“ fehlt)"))
    homed = start_checks.bed_homed_under_print(seq_data.get("seq_next"), _macro_kind)
    if homed:
        problems.append(_geometry_check.problem("seq_bed_homed_under_print", "error",
                          "Zyklus, Schritt {0} („{1}“) referenziert das Druckbett (G28), während der fertige Druck "
                          "noch darauf steht. Der Druck würde gegen die Düse fahren. Im Sequenz-Editor hinter "
                          "„Auswerfen“ schieben oder löschen", [homed[0], homed[1].get("label") or "G28"]))
    # Eigener G-code: dieselbe Achsprüfung wie zur Laufzeit, aber VOR dem Lauf. Bis
    # v1.1.64 fiel ein Schritt mit G91 erst nach dem Einlagern auf, mitten im Zyklus.
    scripts = [st for name in ("seq_new", "seq_next")
               for st in _filter_disabled(seq_data.get(name) or [])
               if st.get("type") == "klipper_gcode"]
    if scripts:
        try:
            geom = _load_farm_geometry()
        except (storage.BrokenFile, RuntimeError, ValueError) as e:
            logger.warning(f"Geometry for the sequence check not readable: {e}")
            geom = None
        for st in scripts if geom else []:
            problems += [p for p in _geometry_check.check_script(str(st.get("value") or ""), geom,
                                                                 "klipper_gcode")
                         if p.get("severity") == "error"]
    return problems


async def _assert_arm_idle_for_start(strict: bool = False) -> None:
    """Start nur, wenn der OTTOeject gerade nichts ausführt. Handfahrten (Drucker-Tab,
    Joggen, Makro) laufen an arm_access vorbei; ein Start währenddessen reihte den
    ersten Griff hinter die Handfahrt ein, und er begann an deren Endposition. Klipper
    meldet „Printing", solange es G-code abarbeitet. Nicht erreichbar: nicht sperren,
    die erste Bewegung meldet den Fehler selbst. `strict`: Ohne Antwort wird gesperrt, für
    Bettfahrten — sie merken nichts von einem Arm im Drucker."""
    db = SessionLocal()
    try:
        klipper = db.query(Device).filter(Device.device_type == PrinterType.KLIPPER).first()
        url = f"http://{klipper.ip_address}:{klipper.port}/printer/objects/query?idle_timeout" if klipper else None
    finally:
        db.close()
    if not url:
        return
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(url)
        state = (((r.json().get("result") or {}).get("status") or {}).get("idle_timeout") or {}).get("state")
    except (httpx.HTTPError, ValueError, AttributeError) as e:
        logger.info(f"Klipper state before start not readable: {e}")
        state = None
    if strict and not state:
        raise HTTPException(409, "OTTOeject antwortet nicht — ob der Arm steht, ist unbekannt")
    if state == "Printing":
        raise HTTPException(409, "OTTOeject fährt gerade (Handfahrt) — warten, bis die Bewegung fertig ist")


async def _assert_printer_idle_for_start(bambu_id) -> None:
    """Start nur, wenn der Drucker frisch gefragt frei ist. Bis v1.1.44 startete die
    Farm auch mitten in einen laufenden Druck: Die Homing-Datei ersetzte ihn, oder
    der Arm fuhr hinein."""
    db = SessionLocal()
    try:
        device = db.query(Device).filter(
            Device.id == bambu_id, Device.device_type.in_(printer_link.FARM_PRINTER_TYPES)).first()
        if device:
            _ = (device.serial_number, device.ip_address, device.access_code, device.id)
            db.expunge(device)
    finally:
        db.close()
    if not device:
        return   # _run_farm meldet das fehlende Gerät selbst
    loop = asyncio.get_running_loop()
    state = await loop.run_in_executor(printer_link.executor, printer_guard.live_state, device)
    grund = printer_guard.busy_reason(state)
    if grund:
        raise HTTPException(409, f"{grund} — erst laufenden Druck beenden bzw. Drucker prüfen")


_start_pending = False
START_PENDING = "Ein Start wird gerade geprüft — einen Moment warten"


@contextmanager
def _exclusive_start():
    """Farm- und Stresstest-Start prüfen, warten auf Geräte und setzen erst dann
    „läuft". Ohne diese Sperre kamen zwei Starts durch und teilten sich den Arm.
    Ein Merker statt asyncio.Lock: zwischen Prüfen und Setzen liegt kein await."""
    global _start_pending
    if _start_pending:
        raise HTTPException(409, START_PENDING)
    from app.services import compact_dry_run
    if compact_dry_run.active():
        raise HTTPException(409, compact_dry_run.OWNER)
    if _bed_check_busy():            # abgebrochene Prüfung: Das Bett fährt vielleicht noch
        raise HTTPException(409, BED_CHECK_BUSY)
    _start_pending = True
    try:
        yield
    finally:
        _start_pending = False


@router.post("/start")
async def start_farm(req: StartRequest):
    with _exclusive_start():
        return await _start_or_release(req)


async def _start_or_release(req: StartRequest, adopt=None):
    """Scheitert der Start nach dem Eintrag am Arm, „Farm läuft“ dort zurücknehmen."""
    try:
        return await (_start_farm(req) if adopt is None else _start_farm(req, adopt))
    except BaseException:
        _release_farm_flag()
        raise


async def _start_farm(req: StartRequest, adopt=None):
    """`adopt`: Job eines laufenden Drucks, den _adoptable gerade geprüft hat."""
    global _task
    if _farm["running"]:
        raise HTTPException(409, "Auto Farm läuft bereits")
    if req.by == "ai":
        _refuse_ai("Start")
    if maintenance_reason():
        raise HTTPException(409, f"{maintenance_reason()} — bitte warten")
    _assert_released()
    if _farm.get("arm_check"):
        raise HTTPException(409, arm_owner.UNCHECKED)
    if _stress.get("running") or (_stress_task is not None and not _stress_task.done()):
        raise HTTPException(409, "Stresstest läuft — erst stoppen")

    # Validate sequences BEFORE touching farm state
    # Streng: Eine kaputte Sequenz-, Einstellungs- oder Regal-Datei verweigert den
    # Start (503 DATEI_UNLESBAR), statt still mit Vorgaben zu fahren.
    seq_data = _read_checked(SEQ_PATH, {"seq_new": [], "seq_next": []})
    if not rack_store.exists():
        raise HTTPException(400, "Regal nicht eingerichtet (Setup-Assistent)")
    rack_store.load()
    # Noch nie gespeichert ist nicht „veraltet“: Der Hinweis auf eine ältere Version führte
    # auf einer frischen Installation in die Irre.
    if not seq_data.get("schema_version") and not seq_data.get("seq_new") and not seq_data.get("seq_next"):
        raise HTTPException(400, "Noch keine Sequenz gespeichert — Setup-Assistent abschließen oder den Sequenz-Editor einmal öffnen und speichern")
    saved_ver = seq_data.get("schema_version", "—")
    if saved_ver != SEQ_SCHEMA_VERSION:
        raise HTTPException(
            400,
            f"Sequenzen aus einer älteren Version (Schema {saved_ver} ≠ {SEQ_SCHEMA_VERSION}) — "
            f"im Sequenz-Editor prüfen und übernehmen, dann erneut starten."
        )
    seq_problems = _validate_sequences(seq_data)
    if seq_problems:
        raise HTTPException(400, "Sequenz nicht startklar: " + "; ".join(p["message"] for p in seq_problems))

    _settings = {**_DEFAULT_SETTINGS, **_read_checked(SETTINGS_PATH, {})}

    # Fährt die Farm App-G-code, muss sie den Block DIESES Druckers haben. Seit
    # v1.1.9 gibt es mehrere; ein Gerät ohne eigenen Block würde sonst still die
    # Koordinaten des ersten Druckers fahren — also gegen den falschen Drucker.
    _assert_printer_geometry(req.bambu_id)
    _assert_moon_ready(req.bambu_id, seq_data)
    _assert_compact_entry()
    door_warning = _assert_drivable(req.bambu_id, seq_data)
    _assert_overrides_absolute()
    _assert_bed_width_known(req.bambu_id, _settings)
    if adopt is None and not _plate_left() and req.bambu_id in _clean_ids(_farm.get("_other_beds")):
        # Hier lief ein Direktdruck, während die Buchung einem anderen Drucker galt.
        _farm["_other_beds"].remove(req.bambu_id)
        _farm["_bed_load"] = _farm["_bed_job"] = None
        _farm["bed_print"] = _unknown_print(req.bambu_id)
        if not _set_bed("printed"):
            raise HTTPException(507, STATE_UNSAVED)
    if adopt is None and _plate_left():
        # Bis v1.1.46 setzte der Start Greifer und Bett einfach auf leer.
        _farm["recovery"] = _load_recovery() or _farm.get("recovery")
        raise HTTPException(409, "Laut letztem Stand liegt noch eine Platte im Greifer oder "
                                 "Drucker — nachsehen und im Hinweis bestätigen")
    refuse_start_with_hand_plate()
    try:
        _lock_open_storing()
    except Exception as e:
        raise HTTPException(507, f"Regal konnte nicht gespeichert werden ({e})")
    if not _persist_state():
        raise HTTPException(507, STATE_UNSAVED)
    await _assert_arm_idle_for_start()
    if adopt is None:
        await _assert_printer_idle_for_start(req.bambu_id)
    elif not await _adoptable(fresh=True):       # der Druck kann inzwischen beendet oder ersetzt sein
        raise HTTPException(409, NOT_ADOPTABLE)
    _assert_queue_ok()
    # Eintragen schon beim Start: Sonst nähme ein zweites Printloom den Arm, während diese
    # Farm noch auf den ersten Job wartet. Ohne Antwort meldet sich die erste Fahrt selbst.
    base = _arm_base()
    if base:
        try:
            await arm_owner.require(base, claim=True, farm_running=True)
        except arm_owner.ArmUnreachable as e:
            logger.info(f"Arm owner before start not readable: {type(e).__name__}")
        except arm_owner.ArmRefused as e:
            if isinstance(e, arm_owner.ArmUnchecked):
                need_arm_check()
            raise HTTPException(e.status, str(e))
    mcp_access.check_acting()        # die Geräte zu fragen dauert Sekunden; ab hier kein await mehr
    if adopt is None and _plate_left():
        raise HTTPException(409, "Inzwischen läuft ein Direktdruck, oder im Greifer oder Drucker liegt "
                                 "eine Platte — nachsehen, dann neu starten")
    known = {j["id"] for j in _farm["jobs"]}
    fremd = [{**farm_queue.normalize_job(j.model_dump()), "id": None} for j in req.jobs
             if j.id not in known and j.status == "pending"]
    if fremd:
        _farm["jobs"], _farm["_queue_next_id"] = farm_queue.with_ids(
            _farm["jobs"] + fremd, farm_queue.next_id(_farm["jobs"], _farm.get("_queue_next_id")))
        _jobs_changed()

    was_paused = bool((_farm.get("recovery") or {}).get("paused"))
    _farm.update({
        "running":         True,
        "stopping":        False,
        "paused":          False,
        "paused_by":       None,
        "idle":            False,
        "start_countdown": 0,
        "bambu_id":        req.bambu_id,   # für Pause/Resume/Stop-Befehle an den X1C
        "error":           None,
        "error_class":     None,
        "error_photo":     None,
        "stop_reason":     None,
        "current_job_id":  None,
        "current_job_idx": -1,
        "seq_step_idx":    0,
        "seq_step_total":  0,
        "seq_step_label":  "",
        "started_at":      now_iso(),
        "log":             [],
        "log_en":          [],
        # Startwerte über dieselbe Funktion, die sie später nachzieht — sonst laufen
        # Schnappschuss und Nachziehen mit der Zeit auseinander (siehe _live_settings).
        **_live_settings(_settings),
        # Greifer und Druckbett bleiben, wie sie sind (Start nur, wenn beide leer
        # bestätigt sind, siehe oben). Ein quittierter Hinweis ist damit erledigt.
        "recovery":           None,
    })
    _farm.pop("_conn_skip_logged", None)
    _farm.pop("_prep_warned", None)
    _farm.pop("_seq_broken_logged", None)
    _farm.pop("_seq_door_logged", None)
    _farm.pop("_seq_homing_logged", None)
    if door_warning:
        _log("⚠ Die Sequenz schließt die Tür und wirft aus, ohne „Tür öffnen“ dazwischen — prüfen, "
             "ob das Auswurf-Macro bzw. der eigene G-code die Tür selbst öffnet",
             en='⚠ The sequence closes the door and ejects without "Open door" in between — check '
                'that the eject macro or your own G-code opens the door itself')

    _farm.pop("_no_slot_logged", None)   # „Regal voll"-Log-Dedup nicht über Läufe schleppen
    _farm.pop("_no_slot_wait", None)
    _farm.pop("_settings_mtime", None)   # nächster Durchlauf liest die Einstellungen frisch
    if adopt is not None and was_paused:
        _farm.update(paused=True, paused_by="user")      # auch der Drucker steht dann noch
    job_count = len([j for j in _farm["jobs"] if j.get("status") == "pending"])
    _record_event("farm_start", "", f"{job_count} Jobs")

    _task = asyncio.create_task(_run_farm(
        bambu_id=req.bambu_id,
        use_ams=req.use_ams,
        poll_sec=req.poll_interval,
        min_min=req.min_print_minutes,
        seq_new=seq_data.get("seq_new", []),
        seq_next=seq_data.get("seq_next", []),
        adopt=adopt,
    ))

    return {"success": True, "message": "Auto Farm gestartet", "job_count": job_count}


async def _job_height(job: dict) -> tuple:
    """(Höhe mit Zuschlag, Schichthöhe) aus der Datei des Jobs, plattengenau.
    (0.0, 0.0), wenn nichts ermittelbar ist."""
    m = await _measure_job(job)
    return m.get("object_height_mm", 0.0), m.get("layerHeightMm", 0.0)


async def _measure_job(job: dict) -> dict:
    """Höhenangaben aus der Datei des Jobs, plattengenau, als Felder des Jobs ({} = nicht
    ermittelbar). Eine Stelle für Einreihen und Job-Beginn."""
    db = SessionLocal()
    try:
        f = db.query(UploadedFile).filter(UploadedFile.id == job.get("fileId")).first()
        path, ftype = (f.file_path, f.file_type) if f else (None, None)
    finally:
        db.close()
    if not path or not os.path.exists(path) or ftype not in (".3mf", ".gcode"):
        return {}
    margin = (_rack_data() or {}).get("height_margin_pct", 15.0)
    result = await asyncio.get_running_loop().run_in_executor(
        None, print_file.object_height, path, ftype, job.get("plate"), margin)
    lh = result["layer_height_mm"] if result.get("layer_count", 0) > 0 and result.get("layer_height_mm", 0) > 0 else 0.0
    if not result.get("computed_height_mm"):
        return {}
    return {"object_height_mm": float(result["computed_height_mm"]), "layerHeightMm": float(lh),
            "print_height_mm": float(result["print_height_mm"]), "height_exact": bool(result["exact"])}


async def _assert_fits_farm_printer(file_id, plate) -> None:
    """Eine Datei, die der Drucker der Farm nicht drucken kann, gar nicht erst einreihen.
    Nötig ist das bisher nur beim Snapmaker U1 (G-code, für ihn gesliced, siehe
    moon_file_problem) — sonst stünde der Job in der Warteschlange und scheiterte erst,
    wenn schon eine leere Platte im Drucker liegt."""
    from types import SimpleNamespace
    db = SessionLocal()
    try:
        dev = farm_device(db)
        moon = dev is not None and printer_link.is_moonraker(dev)
        model = getattr(dev, "model", None)
        f = db.query(UploadedFile).filter(UploadedFile.id == file_id).first() if moon else None
        path, ftype = (f.file_path, f.file_type) if f else (None, None)
    finally:
        db.close()
    if not moon or not path:
        return
    problem = await asyncio.get_running_loop().run_in_executor(
        None, moon_file_problem, SimpleNamespace(model=model), path, ftype, plate)
    if problem:
        raise HTTPException(400, f"Nicht für den Farm-Drucker: {problem}")


async def _assert_plate_exists(file_id, plate) -> None:
    """Eine Platte, die es in der Datei nicht gibt, gar nicht erst einreihen. Ist die
    Datei nicht lesbar, bleibt es beim bisherigen Weg (Ablehnung vor der Bewegung)."""
    if plate is None:
        return
    db = SessionLocal()
    try:
        f = db.query(UploadedFile).filter(UploadedFile.id == file_id).first()
        path, ftype = (f.file_path, f.file_type) if f else (None, None)
    finally:
        db.close()
    if not path or not os.path.exists(path):
        return
    if ftype == ".3mf":
        plates = await asyncio.get_running_loop().run_in_executor(None, print_file.list_plates, path)
    else:
        plates = [1]
    if plates and plate not in plates:
        raise HTTPException(422, f"Platte {plate} gibt es in dieser Datei nicht (vorhanden: "
                                 f"{', '.join(str(p) for p in plates)})")


async def _prepare_job(job: EnqueueRequest) -> dict:
    """Job-Eintrag vorbereiten: Höhe aus der Datei (await). Angehängt wird getrennt
    (_append_jobs, ohne await), damit nichts zwischen Prüfen und Anhängen passiert."""
    await _assert_plate_exists(job.fileId, job.plate)
    await _assert_fits_farm_printer(job.fileId, job.plate)
    # Analyze height server-side so runtime slot assignment has clearance data.
    # The slot is forced to "1-0" so the print picks a real free slot at start time
    # based on the LIVE rack state (handles slots freed while the farm is running).
    layer_h = job.layerHeightMm or 0.0
    obj_h   = job.object_height_mm
    measured: dict = {}
    try:
        measured = await _measure_job({"fileId": job.fileId, "plate": job.plate})
        obj_h = measured.get("object_height_mm") or obj_h
        layer_h = measured.get("layerHeightMm") or layer_h
    except (OSError, ValueError) as e:
        logger.warning(f"enqueue height analysis failed for file {job.fileId}: {e}")
    return {
        "id":               job.id,
        "fileId":           job.fileId,
        "fileName":         job.fileName,
        "slot":             "1-0",  # sentinel → real slot chosen at print start
        "status":           "pending",
        "progress":         0,
        "remaining":        0,
        "estimatedMinutes": None,
        "amsMap":           job.amsMap or "",
        "layerHeightMm":    layer_h,
        "object_height_mm": obj_h,
        **{k: measured[k] for k in ("print_height_mm", "height_exact") if k in measured},
        "plate":            job.plate,
        "plateTotal":       job.plateTotal,
        "plateName":        job.plateName or "",
        "tag":              job.tag or "",
    }


def _append_jobs(prepared: list) -> list:
    """Vorbereitete Jobs anhängen und speichern — synchron, ohne await, also ohne
    Lücke zwischen ID-Vergabe und Anhängen. IDs vergibt NUR der Server (eine ID vom
    Client wird ignoriert): Bis v1.1.57 zählte jede Seite selbst, und zwei Geräte
    vergaben dieselbe. Läuft die Farm nicht, gilt dieselbe Liste. → IDs."""
    _assert_queue_ok()
    mcp_access.check_acting()        # hier, weil das Vorbereiten davor Sekunden dauern kann
    nid = farm_queue.next_id(_farm["jobs"], _farm.get("_queue_next_id"))
    ids = []
    for pj in prepared:
        pj = {**farm_queue.normalize_job(pj), "id": nid}
        nid += 1
        _farm["jobs"].append(pj)
        ids.append(pj["id"])
        platte = f" (Platte {pj.get('plate')})" if pj.get("plate") else ""
        _log(f"[+] {pj['fileName']}{platte} → Fach wird bei Ausführung zugewiesen", en=f"[+] {pj['fileName']}{platte} → slot is assigned when it runs")
    _farm["_queue_next_id"] = nid
    _jobs_changed()
    return ids


@router.post("/enqueue")
async def enqueue_job(job: EnqueueRequest):
    """Einen Job einreihen (alte Schnittstelle; die Seite nutzt POST /queue/jobs)."""
    # Eindeutige ID: Prüfen und anhängen ohne await dazwischen (_append_jobs). Bis
    # v1.1.48 lag die Höhen-Analyse dazwischen, und zwei gleichzeitige Aufrufe (Plugin
    # und Bibliothek) legten zwei Jobs mit derselben ID an.
    prepared = await _prepare_job(job)
    ids = _append_jobs([prepared])
    return {"success": True, "id": ids[0]}


async def add_library_jobs(file_id: int, file_name: str, units: list) -> list:
    """Jobs für eine Bibliotheksdatei anlegen, wie „+ Warteschlange" in der Bibliothek:
    läuft die Farm, in ihre Warteschlange (Höhe ermittelt _prepare_job), sonst in die
    gespeicherte. `units` = [(plate, plate_total, plate_name), …], je Eintrag ein Job.
    → die neuen Job-IDs.

    Ganz oder gar nicht: Erst werden ALLE Platten vorbereitet, dann in einem Schritt
    angehängt. Bis v1.1.54 landete bei einem Fehler in Platte 2 schon Platte 1 in der
    Farm, und ein erneutes Senden druckte sie doppelt.

    Für das OrcaSlicer-Plugin. Die Bibliothek macht dasselbe noch im Browser
    (FileLibrary.jsx) — die Jobs sehen in beiden Fällen gleich aus."""
    prepared = [await _prepare_job(EnqueueRequest(
        id=None, fileId=file_id, fileName=file_name, slot="1-0", amsMap="",
        plate=plate, plateTotal=total, plateName=name)) for plate, total, name in units]
    return _append_jobs(prepared)


@router.put("/jobs/reorder")
async def reorder_jobs(payload: ReorderPayload):
    """Wartende Jobs umsortieren (mit und ohne laufende Farm)."""
    _assert_queue_ok()
    # Fehlt der Seite ein wartender Job (eben aus dem OrcaSlicer gekommen), bleibt er
    # hinten stehen; bis v1.1.56 fiel er beim Umsortieren aus der Liste.
    _farm["jobs"] = farm_queue.reorder(_farm["jobs"], payload.job_ids)
    for j in _farm["jobs"]:
        j.pop("deferred", None)
    new_pending = [j for j in _farm["jobs"] if j.get("status") == "pending"]
    # Sichtbar bestätigen — so lässt sich im Farm-Log prüfen, dass eine Umsortierung
    # bei der LAUFENDEN Farm angekommen ist (und nicht nur in der UI).
    order = " → ".join(
        (j.get("fileName", "?") + (f" P{j['plate']}" if j.get("plate") else "")) for j in new_pending[:5])
    _log(f"↕ Warteschlange umsortiert: {order}" + (" …" if len(new_pending) > 5 else ""), en=f"↕ Queue reordered: {order}" + (" …" if len(new_pending) > 5 else ""))
    _jobs_changed()
    return _queue_reply()


class JobAmsPayload(BaseModel):
    amsMap: str = ""


@router.put("/job/{job_id}/ams")
async def set_job_ams(job_id: int, payload: JobAmsPayload):
    """Manuelle AMS-Zuordnung eines Jobs. Hebt die Sperre „Manuelle AMS-Festlegung"
    auf, damit ein pausierter Job nach der Zuordnung weiterlaufen kann."""
    _assert_queue_ok()
    found = False
    for j in _farm["jobs"]:
        if j["id"] == job_id:
            j["amsMap"] = (payload.amsMap or "").strip()
            j["needs_ams"] = False
            j.pop("deferred", None)
            found = True
            break
    if not found:
        raise HTTPException(404, "Job nicht in der Warteschlange")
    _jobs_changed()
    return _queue_reply()


@router.delete("/jobs/{job_id}")
async def remove_job_from_farm(job_id: int):
    """Wartenden, fehlerhaften oder fertigen Job entfernen (mit und ohne Lauf)."""
    _assert_queue_ok()
    job = next((j for j in _farm["jobs"] if j["id"] == job_id), None)
    try:
        _farm["jobs"] = farm_queue.remove(_farm["jobs"], job_id)
    except KeyError:
        raise HTTPException(404, "Job nicht gefunden")
    except ValueError:
        raise HTTPException(400, "Laufende Jobs können nicht entfernt werden")
    _log(f"[-] {job['fileName']} entfernt", en=f"[-] {job['fileName']} removed")
    _jobs_changed()
    return _queue_reply()


# ── Einzel-Endpunkte der Warteschlange (seit v1.1.58) ────────────────────────
# Die Seiten ändern nur noch einzelne Jobs; die ganze Liste schreibt nur der Server.

class QueueAddBody(BaseModel):
    fileId: int
    plate: Optional[int] = None      # None = alle Platten der Datei, je eine
    count: int = 1                   # Wiederholungen je Platte
    amsMap: str = ""
    tag: str = ""                    # z. B. "proj:<itemId>" (Projekt-Fortschritt)


class QueuePatchBody(BaseModel):
    amsMap: Optional[str] = None
    retry: bool = False              # Fehler → wieder „wartet"


@router.post("/queue/jobs")
async def add_queue_jobs(body: QueueAddBody):
    """Eine Datei (alle oder eine Platte, × count) einreihen. Name und Platten kommen
    vom Server: Bis v1.1.57 teilte jede Seite selbst auf und schrieb die ganze Liste."""
    _assert_queue_ok()
    if not 1 <= body.count <= 50:
        raise HTTPException(422, "Anzahl 1 bis 50")
    db = SessionLocal()
    try:
        f = db.query(UploadedFile).filter(UploadedFile.id == body.fileId).first()
        name, path, ftype = (f.original_filename, f.file_path, f.file_type) if f else (None, None, None)
    finally:
        db.close()
    if not name:
        raise HTTPException(404, "Datei nicht gefunden")
    loop = asyncio.get_running_loop()
    units = await loop.run_in_executor(None, print_file.print_units, path, ftype)
    if body.plate is not None:
        units = [u for u in units if u[0] == body.plate] or [(body.plate, None, None)]
    prepared = [await _prepare_job(EnqueueRequest(
        id=None, fileId=body.fileId, fileName=name, slot="1-0", amsMap=body.amsMap,
        plate=plate, plateTotal=total, plateName=pname, tag=body.tag or None))
        for plate, total, pname in units for _ in range(body.count)]
    ids = _append_jobs(prepared)
    return _queue_reply(ids=ids)


@router.delete("/queue/jobs/{job_id}")
async def delete_queue_job(job_id: int):
    return await remove_job_from_farm(job_id)


@router.put("/queue/order")
async def set_queue_order(payload: ReorderPayload):
    return await reorder_jobs(payload)


@router.patch("/queue/jobs/{job_id}")
async def patch_queue_job(job_id: int, body: QueuePatchBody):
    """AMS-Zuordnung setzen und/oder einen fehlgeschlagenen Job wiederholen."""
    _assert_queue_ok()
    job = next((j for j in _farm["jobs"] if j["id"] == job_id), None)
    if job is None:
        raise HTTPException(404, "Job nicht in der Warteschlange")
    if body.retry:
        if job.get("status") != "error":
            # Fertige nie: Die Farm druckte sie sonst ein zweites Mal.
            raise HTTPException(409, "Nur fehlgeschlagene Jobs lassen sich wiederholen")
        job.update({"status": "pending", "progress": 0, "remaining": 0, "reason": "",
                    "slot": "1-0"})
    if body.amsMap is not None:
        job["amsMap"] = body.amsMap.strip()
        job["needs_ams"] = False
    job.pop("deferred", None)
    _jobs_changed()
    return _queue_reply()


@router.post("/queue/reset-failed")
async def reset_failed_jobs():
    """Alle fehlgeschlagenen Jobs wieder auf „wartet" — fertige bleiben fertig."""
    _assert_queue_ok()
    _farm["jobs"] = farm_queue.reset_failed(_farm["jobs"])
    _jobs_changed()
    return _queue_reply()


_TARGET_TTL_S = 1.5
_target_cache: Optional[tuple] = None          # (Zeit, Lage, Ergebnis) für die Statusabfrage


def _return_target(quiet: bool = False) -> tuple:
    """Darf der Arm die leere Platte aus dem Greifer zurücklegen? → (Fach, None) oder
    (None, Hinweistext, warum es von Hand gehen muss). Liest nur (GET /status)."""
    nein = (None, farm_help.NOTE_MANUAL)
    arm = _farm.get("arm") or {}
    slot = str(arm.get("from") or "")
    if arm.get("holding") != "empty" or not slot or _farm.get("needs_home"):
        return nein
    if _farm.get("running"):
        if not _farm.get("paused"):
            return nein
        status = next((j.get("status") for j in _farm["jobs"]
                       if j.get("id") == _farm.get("current_job_id")), None)
        if status in ("sending", "printing"):
            return nein
    if not rack_store.exists():
        return nein
    # Nur lesen: _rack_data() pausiert bei Fehlern, rack_store.load() kann migrieren.
    data = storage.read_json_checked(rack_store.SLOTS_PATH, None, expect=dict)
    if not isinstance(data, dict):
        return nein
    rack_store._normalize(data)
    rack, fach = (int(x) for x in slot.split("-"))
    here = _rack_logic.rack_cfg(data, rack)
    if _rack_logic.source_is_magazine(data, rack, fach):
        return None, farm_help.NOTE_MAGAZINE
    compact = _rack_logic.is_compact(here)
    if not compact and not _rack_logic.uses_marks(data):
        return nein                           # ohne Marken wüsste keiner, dass dort etwas liegt
    slots = data.get("slots") or {}
    target = slots.get(slot)
    if not isinstance(target, dict) or target.get("status", "free") not in ("free", "ready") \
            or target.get("empty_plate"):
        return nein
    if any(j.get("slot") == slot and j.get("status") not in ("done", "error")
           and j.get("id") != _farm.get("current_job_id") for j in _farm["jobs"]):
        return nein
    geom = _load_farm_geometry()
    printer = _farm_printer(geom)
    if not _motion.op_uses_gcode(geom, "store", printer):
        sequences = storage.read_json(SEQ_PATH, None) or {}
        if not any(st.get("type") == "app_op" and str(st.get("value") or "").strip().lower() == "store"
                   for st in _filter_disabled(sequences.get("seq_next") or [])):
            return nein
    if compact:
        below = f"{rack}-{fach + 1}"
        if _motion.compact_entry(geom) is None or slot in _rack_logic.compact_covered(data, gap=1):
            return nein
        # Der Magnet senkt sich beim Lösen unter die Fachhöhe: darunter muss frei sein.
        if below in slots and _rack_logic._compact_state(here, rack, fach + 1, None) in _rack_logic._TAKEN:
            return nein
        if (_rack_logic._compact_state(here, rack, fach - 1, None) in _rack_logic._TAKEN
                and not start_checks.fits_under_plate(geom, rack, "store", fach)):
            return nein
    elif _is_blocked_base(rack, fach, slots, float(here.get("slot_height_mm", 50)),
                          _slot_tolerance(data), _stacked_pct(data)):
        return nein
    if motion_owner() or (_notaus_silent() if quiet else _notaus_aktiv()):
        return nein
    return slot, None


def _notaus_silent() -> bool:
    """Wie _notaus_aktiv, aber ohne Log-Zeile (Statusabfrage). Unlesbar = Notaus."""
    from app.routers import control as _control
    db = SessionLocal()
    try:
        return _control.notaus_aktiv(db)
    except Exception:
        return True
    finally:
        db.close()


def _cached_return_target(fresh: bool) -> tuple:
    global _target_cache
    try:                                   # eine Änderung am Regal gilt sofort
        regal = (rack_store.SLOTS_PATH, os.stat(rack_store.SLOTS_PATH).st_mtime_ns)
    except OSError:
        regal = None
    lage = (repr(_farm.get("arm")), _farm.get("bed"), _farm.get("running"), _farm.get("paused"),
            _farm.get("needs_home"), regal)
    now = _time.monotonic()
    if not fresh and _target_cache and _target_cache[1] == lage and now - _target_cache[0] < _TARGET_TTL_S:
        return _target_cache[2]
    try:
        result = _return_target(quiet=not fresh)
    except Exception as e:
        # Im Zweifel kein Knopf; der Status selbst darf daran nicht scheitern.
        logger.debug(f"return target not determinable: {e}")
        result = (None, farm_help.NOTE_MANUAL)
    _target_cache = (now, lage, result)
    return result


def _idle_help_class() -> Optional[str]:
    """Gestoppt, und laut Buchung liegt noch eine Platte: welcher Handgriff passt."""
    from app.services import compact_dry_run
    if _farm.get("running") or _stress.get("running") or compact_dry_run.active():
        return None
    holding = (_farm.get("arm") or {}).get("holding", "none")
    if holding == "unknown":
        return "gripper_unknown"
    if holding in ("empty", "printed"):
        return "gripper_full"
    return "bed_unknown" if (_farm.get("bed") or "empty") != "empty" else None


def _stress_busy() -> bool:
    """Auch nach „Stopp" noch wahr, bis die letzte Fahrt zu Ende ist."""
    return bool(_stress.get("running") or (_stress_task is not None and not _stress_task.done()))


def rebuild_owner() -> Optional[str]:
    """Wie motion_owner, dazu ein Start, der gerade geprüft wird: Er rechnet schon mit den
    Regalen, wie sie jetzt sind. Nicht in motion_owner, weil Starts sie selbst fragen."""
    return motion_owner(include_paused=True) or (START_PENDING if _start_pending else None)


def assert_slot_drivable(slot: str) -> None:
    """Ein gesperrtes Fach wird freigegeben, während die Farm läuft oder startet: Der Start hat
    es nicht geprüft. Käme der Arm nicht hin, fiele das sonst erst mit der Platte am Greifer auf.
    Geprüft wird wie beim Start: nur, was die Farm mit diesem Fach wirklich vorhat."""
    if not (_farm.get("running") or _start_pending):
        return
    ziel = tuple(int(x) for x in slot.split("-"))
    geom = {**_load_farm_geometry(), "off_slots": []}
    printer = _farm_printer(geom)
    seq = _read_checked(SEQ_PATH, {"seq_new": [], "seq_next": []})
    steps = _filter_disabled(seq.get("seq_new") or []) + _filter_disabled(seq.get("seq_next") or [])
    ops = start_checks.driven_ops(steps, geom, printer, _macro_kind) & {"grab", "grab_magazine", "store"}
    if start_checks.motion_problems(geom, [c for c in start_checks.calls_for(ops, geom) if c[1:] == ziel], printer):
        raise HTTPException(409, f"Fach {slot} ist für den Arm nicht erreichbar — erst die Farm stoppen und "
                                 "das Regal neu einmessen")


def ensure_idle(message: str) -> None:
    """409, solange etwas den Arm belegt (Farm auch in Pause, Stresstest, Trockenlauf,
    Zurücklegen, Handfahrt): Es bucht in das Regal, wie es beim Start war."""
    owner = rebuild_owner()
    if owner:
        raise HTTPException(409, message if _farm.get("running") or _stress_busy() else owner)


def _error_help(fresh: bool = False) -> Optional[dict]:
    if _stress_busy():
        return None              # der Arm fährt: keine Bestätigung, kein Zurücklegen
    cls = _farm.get("error_class")
    if _farm.get("running") and _farm.get("paused"):
        cls = farm_help.after_confirm(cls, (_farm.get("arm") or {}).get("holding", "none"),
                                      _farm.get("bed") or "empty")
    help_ = _help_for_class(cls, fresh)
    if help_ and any(a.startswith(("confirm_", "return_")) for a in help_["actions"]):
        return help_
    idle = _idle_help_class()
    return _help_for_class(idle, fresh) if idle else help_


def _help_for_class(cls: Optional[str], fresh: bool) -> Optional[dict]:
    entry = farm_help.CLASSES.get(cls or "")
    if not entry:
        return None
    arm = _farm.get("arm") or {}
    context = {"running": _farm.get("running"), "paused": _farm.get("paused"),
               "holding": arm.get("holding", "none"), "bed": _farm.get("bed") or "empty",
               "returning": bool(_farm.get("_returning")), "choose_plate": _must_choose_plate(),
               "can_swap": bool((_farm.get("_failed_plate") or {}).get("can_swap"))}
    if context["holding"] == "empty" and "return_plate" in entry[2] and not context["returning"]:
        slot, note = _cached_return_target(fresh)
        context["can_return"], context["note"] = slot is not None, note
    # Fremder Druck auf der schon eingelegten Platte: Der Zyklus hatte die Tür eben geschlossen.
    if (cls in farm_help.BY_HAND or (cls == "bed_unknown" and _farm.get("_door_shut"))) and context["bed"] != "empty":
        context["door_note"] = _door_note()
    return farm_help.help_for(cls, context)


def _free_reserved_slots() -> list:
    """Alle nur reservierten Fächer („printing") freigeben → ihre Nummern."""
    freed = []
    _flush_rack()
    _clear_storing()         # erst nachholen, sonst gilt eine liegende Platte als frei
    if rack_store.exists():
        with rack_store.edit() as data:
            for key, slot_data in data.get("slots", {}).items():
                if slot_data.get("status") == "printing":
                    slot_data.update(status="free", object_height_mm=None, file_id=None, file_name=None)
                    freed.append(key)
    return freed


def _print_off_gripper(holding: str) -> None:
    """Jemand bestätigt den Greifer als leer. Hing dort ein fertiger Druck, kann er im
    reservierten Fach liegen. Mit einer leeren Platte im Drucker war es sicher keiner.
    In der laufenden Farm darf sein Einlagern dann nicht mehr fahren (_require_print)."""
    if _farm.get("running"):
        job = next((j for j in _farm.get("jobs") or [] if j.get("id") == _farm.get("current_job_id")), None)
        before = ((_farm.get("_moving_plate") or {}).get("arm") or {}).get("holding")
        # Unbekannt ist nicht leer: Nach dem Druckstart greift der Job keine leere Platte mehr.
        if job and (_farm.get("arm") or {}).get("job_id") == job.get("id") and (
                holding == "printed"
                or holding == "unknown" and job.get("status") == "printing" and before != "empty"):
            _farm["_print_taken"] = job["id"]
            _lock_taken_slot(job)
    elif holding in ("printed", "unknown") and _farm.get("bed") != "plate":
        _lock_reserved_slots()


def _lock_taken_slot(job: dict) -> None:
    slot = str(job.get("slot") or "")
    if ((_rack_data() or {}).get("slots") or {}).get(slot, {}).get("status") == "printing":
        _lock_hand_slot(slot, job.get("object_height_mm"))


NO_PRINT_ON_GRIPPER = "Am Greifer ist kein fertiger Druck gebucht — nicht eingelagert. Greifer ansehen"


def _require_print(op: Optional[str], job: dict) -> None:
    """Vor jedem Einlagern der Farm: Hängt laut Buchung der fertige Druck am Greifer? Sonst
    führe der Arm leer ins Fach, oder in den Druck, den jemand dort von Hand abgelegt hat.
    Ein Zyklus ohne erkanntes Auswerfen (eigener G-code) bucht den Druck nie an den Greifer."""
    if op != "store":
        return
    if job.get("id") is None or _farm.get("_print_taken") != job["id"]:
        if not any(start_checks.step_op(s, _macro_kind) == "eject"
                   for s in _filter_disabled(_farm.get("_cycle") or [])):
            return
        holding = (_farm.get("arm") or {}).get("holding")
        if holding == "unknown":
            holding = ((_farm.get("_moving_plate") or {}).get("arm") or {}).get("holding")
        if holding == "printed":
            return
        # Niemand hat bestätigt, dass der Greifer leer ist: Das Greif-Tor fragt vor der nächsten Fahrt.
        gripper_uncertain()
        _lock_taken_slot(job)
        raise _TakenByHand(NO_PRINT_ON_GRIPPER)
    _lock_taken_slot(job)
    raise _TakenByHand("Druck von Hand vom Greifer genommen — nicht eingelagert")


def _lock_reserved_slots() -> None:
    """Ein fertiger Druck des unterbrochenen Laufs ist von Hand vom Greifer gekommen. Wohin,
    weiß Printloom nicht; am ehesten ins reservierte Fach. Es bleibt gesperrt, bis jemand
    nachgesehen hat."""
    for slot, data in ((_rack_data() or {}).get("slots") or {}).items():
        if data.get("status") == "printing":
            _lock_hand_slot(slot, data.get("object_height_mm"))


def _lock_open_storing() -> None:
    """Lief beim Neustart das Einlagern und ließ sich das Fach da nicht sperren: nachholen.
    Erst die vorgemerkten Buchungen, sie können sagen, dass die Platte schon liegt."""
    _flush_rack()
    slot = str(_farm.get("_storing") or "")
    fach = (rack_store.load().get("slots") or {}).get(slot) if slot and rack_store.exists() else None
    # Auch „free": So steht das Fach beim Zurücklegen und im Stresstest da. Mit Marke ist das
    # Zurücklegen schon fertig gebucht.
    if fach and fach.get("status") not in ("done", "locked") and not fach.get("empty_plate"):
        _lock_store_slot(slot, fach.get("object_height_mm"))
        _flush_rack()                    # scheitert das Schreiben, bleibt der Vermerk
    _clear_storing()


def _end_recovery() -> list:
    """Der unterbrochene Lauf ist erledigt: Greifer und Drucker sind bestätigt leer. Das für
    ihn reservierte Fach galt bis v1.1.102 weiter als belegt, bis zum nächsten Stopp. Lief beim
    Neustart gerade das Einlagern, ist es gesperrt und bleibt es."""
    rec = _farm.get("recovery")
    if not rec:
        return []
    try:
        _lock_open_storing()
        freed = _free_reserved_slots()
        if freed:
            _log(f"♻ Für den unterbrochenen Lauf reservierte Fächer wieder frei: {', '.join(freed)}",
                 en=f"♻ Slots reserved for the interrupted run are free again: {', '.join(freed)}")
        return freed
    except Exception as e:
        _log(f"⚠ Reservierte Fächer nicht freigegeben ({e}) — Regal prüfen",
             en=f'⚠ Reserved slots not released ("{e}") — check the rack')
        return []
    finally:
        _farm["recovery"] = None


def _after_handgriff() -> list:
    """Nach Bestätigung oder Zurücklegen bei gestoppter Farm: Hinweis nachziehen."""
    if _farm.get("running"):
        return []
    if _plate_left():
        _persist_state()
        _farm["recovery"] = _load_recovery() if _farm.get("recovery") else None
        return []
    freed = _end_recovery()
    _clear_state()
    _clear_error()
    return freed


async def _refuse_foreign_arm() -> None:
    """Vor Abläufen von Hand, bevor etwas gebucht wird. Nicht erreichbar: Die Fahrt meldet es."""
    if _farm.get("arm_check"):
        raise HTTPException(409, arm_owner.UNCHECKED)
    base = _arm_base()
    if base:
        try:
            await arm_owner.require(base)
        except arm_owner.ArmUnreachable as e:
            logger.info(f"Arm owner not readable: {type(e).__name__}")
        except arm_owner.ArmRefused as e:
            if isinstance(e, arm_owner.ArmUnchecked):
                need_arm_check()
            raise HTTPException(e.status, str(e))


async def _return_plate() -> list:
    """Die leere Platte aus dem Greifer in ihr Herkunftsfach legen. Gebucht wird erst
    nach gelungener Fahrt."""
    with _exclusive_start():          # kein Start während der Fahrt, keine zweite Fahrt
        slot, note = _return_target()
        if slot is None:
            raise HTTPException(409, note)
        # Eine laufende Handfahrt geht an motion_owner vorbei; danach die Lage neu prüfen.
        await _assert_arm_idle_for_start()
        await _refuse_foreign_arm()
        slot, note = _return_target()
        if slot is None:
            raise HTTPException(409, note)
        rack, fach = (int(x) for x in slot.split("-"))
        job_id = (_farm.get("arm") or {}).get("job_id")
        try:
            geom = _load_farm_geometry()
            script = _motion.build_op(geom, "store", rack=rack, slot=fach, printer=_farm_printer(geom))
        except ValueError as e:
            raise HTTPException(409, str(e))
        _farm["_returning"] = True
        moved = True
        try:
            _set_arm("unknown", slot, job_id)
            _farm["_storing"] = slot
            _persist_state()
            _log(f"↩ Leere Platte wird zurück in Fach {slot} gelegt…",
                 en=f"↩ Putting the empty plate back into slot {slot}…")
            try:
                # Nie mit Platte im Greifer referenzieren: Ablehnung statt Selbstheilung.
                await _do_macro(script, _recover=False)
            except arm_owner.ArmRefused as e:      # nichts gesendet
                moved = False
                _set_arm("empty", slot, job_id)
                raise HTTPException(e.status, str(e))
            except RuntimeError as e:
                if "must home axis first" in str(e).lower():
                    moved = False
                    _set_arm("empty", slot, job_id)
                    raise HTTPException(409, "OTTOeject ist nicht referenziert — es hat sich nichts "
                                             "bewegt. " + farm_help.NOTE_MANUAL)
                if str(e) == "Gestoppt":          # Notaus-Sperre: nichts gesendet
                    moved = False
                    _set_arm("empty", slot, job_id)
                    raise HTTPException(409, "Notaus aktiv — es hat sich nichts bewegt")
                _lock_store_slot(slot)
                raise HTTPException(502, f"{e} — Fach {slot} gilt als belegt, bitte prüfen")
            except BaseException:
                _lock_store_slot(slot)
                raise
            _set_arm("none")
            _rack_update(slot, "free", empty_plate=True)
            _log(f"✓ Leere Platte liegt wieder in Fach {slot}",
                 en=f"✓ Empty plate is back in slot {slot}")
        finally:
            if moved:
                _clear_storing()
            else:
                _farm.pop("_storing", None)
            _farm.pop("_returning", None)
            if moved and _farm.get("running"):
                _farm["_restart_job"] = True      # der Job hält die Platte nicht mehr
            _persist_state()
    return _after_handgriff()


class RecoveryActionBody(BaseModel):
    action: str
    error_class: str


@router.post("/recovery-action")
async def recovery_action(body: RecoveryActionBody):
    """Einen Knopf aus error_help ausführen. Nur was gerade angeboten wird, sonst 409
    (veraltete Seite). Bestätigungen buchen nur, sie fahren nichts."""
    help_ = _error_help(fresh=True)
    if not help_ or help_["class"] != body.error_class or body.action not in help_["actions"]:
        raise HTTPException(409, "Diese Aktion wird gerade nicht angeboten — Seite neu laden")
    action, freed = body.action, []
    if action == "resume":
        await pause_farm(PauseBody(paused=False))
    elif action == "stop":
        await stop_farm()
    elif action == "skip_job":
        _farm["_skip_job"] = True
        try:
            await pause_farm(PauseBody(paused=False))
        except HTTPException:
            _farm.pop("_skip_job", None)                 # abgelehnt: später nicht doch überspringen
            raise
    elif action in ("plate_clean", "swap_plate"):
        _farm["_failed_plate"]["choice"] = "clean" if action == "plate_clean" else "swap"
        try:
            await pause_farm(PauseBody(paused=False))
        except HTTPException:
            _farm["_failed_plate"]["choice"] = None      # z. B. Notaus: später neu wählen
            raise
    elif action == "return_plate":
        freed = await _return_plate()
    elif action.startswith("confirm_"):
        holding, bed = (_farm.get("arm") or {}).get("holding", "none"), _farm.get("bed")
        if action in ("confirm_gripper_empty", "confirm_both_empty"):
            _print_off_gripper(holding)
            _set_arm("none")
            _log("✓ Bestätigt — der Greifer ist leer", en="✓ Confirmed — the gripper is empty")
        if action in ("confirm_bed_empty", "confirm_both_empty"):
            _set_bed("empty")
            if help_["note"] in (farm_help.NOTE_DOOR_OPEN, farm_help.NOTE_DOOR_CLOSE):
                # Die Karte hat gesagt, wie die Tür danach stehen soll.
                _farm["_door_shut"] = help_["note"] == farm_help.NOTE_DOOR_CLOSE
            _log("✓ Bestätigt — das Druckbett ist leer", en="✓ Confirmed — the print bed is empty")
        _note_plates_removed(holding, bed)
        freed = _after_handgriff()
    # open_*/refill_magazine öffnet nur die Seite.
    return {"success": True, "action": action, "paused": _farm.get("paused"),
            "error_help": _error_help(), "freed_slots": freed}


def _public_status() -> dict:
    """Farm-Zustand für Seite und WebSocket: ohne interne _-Felder, mit den
    abgeleiteten Angaben."""
    data = {k: v for k, v in _farm.items()
            if not k.startswith("_") and k not in _WS_SKIP_KEYS}
    data["deferred_count"] = sum(1 for j in _farm["jobs"]
                                 if j.get("status") == "pending" and j.get("deferred"))
    data["error_help"] = _error_help()
    data["arm_moving"] = arm_moving()      # sperrt „Liegt drin“ am Regal
    data["full_help"] = _full_help()
    try:
        data["bed_released"] = bed_released()
    except storage.BrokenFile as e:        # eine kaputte Rechte-Datei hält die Anzeige nicht auf
        logger.warning(f"bed release not readable: {e}")
        data["bed_released"] = False
    return data


@router.get("/status")
async def get_status(light: bool = False):
    # `light=1` lässt das Aktivitäts-Log (bis 200 Einträge) weg — Dashboard,
    # Mobile-View, Datei-Bibliothek & ETA-Hook brauchen es nicht und pollen oft.
    # Wie beim WS: interne _-Felder (Sets) und den Geometrie-Cache nicht ausliefern.
    data = _public_status()
    if light:
        data.pop("log", None)
        data.pop("log_en", None)
    return data


def _spool_forecast(jobs: list) -> dict:
    """{Job: Spulenlage} für diese Reihenfolge, nach dem, was der Drucker zuletzt gemeldet hat."""
    db = SessionLocal()
    try:
        device = farm_device(db)
        ams = {}
        if device is not None and not printer_link.is_moonraker(device) and farm_settings.read().get("use_ams", True):
            ams = ((bambu_manager.last_status(device) or {}).get("print") or {}).get("ams") or {}
    finally:
        db.close()
    prints = []
    for job in jobs:
        path, ftype = _job_file(job)
        running = job.get("status") in farm_queue.ACTIVE
        done = min(100.0, max(0.0, float(job.get("progress") or 0))) if running else 0.0
        prints.append({"usage": print_file.filament_usage(path, ftype, job.get("plate")) if path else [],
                       "manual": ams_match.parse_manual(_job_manual_map(job)), "share": 1 - done / 100})
    exact = bool(farm_settings.read().get("exact_color_only", False))
    return {str(j["id"]): {"state": r["state"], "trays": [i["label"] for i in r["items"] if i["status"] == "short"]}
            for j, r in zip(jobs, spool_check.queue(prints, ams, exact))}


@router.get("/forecast")
def get_forecast(order: Annotated[Optional[str], Query(pattern=r"^\d{1,12}(,\d{1,12})*$", max_length=20000)] = None,
                 spools: bool = False):
    """Voraussichtliches Fach je Job der Warteschlange (services/forecast.py). Liest nur.

    `order`: Job-Nummern in einer nur gedachten Reihenfolge, die Warteschlange bleibt, wie sie
    ist. `spools`: auch sagen, ob das Filament im AMS reicht (liest jede Datei)."""
    jobs = list(_farm["jobs"])
    if order:
        jobs = farm_queue.reorder(jobs, [int(i) for i in order.split(",")])
    out = _forecast(jobs)
    if spools:
        known = {r["id"] for r in out["jobs"]}
        out["spools"] = _spool_forecast([j for j in jobs if j.get("id") in known])
    return out


def _forecast(jobs: list) -> dict:
    data = storage.read_json_checked(rack_store.SLOTS_PATH, None, expect=dict)
    if not isinstance(data, dict):
        return {"jobs": [], "missing_plates": 0, "no_slot": 0, "full": None}
    rack_store._normalize(data)
    # Steht die Farm, gilt beim nächsten Start die gespeicherte Strategie, nicht die des letzten Laufs.
    saved = _dict_setting({**_DEFAULT_SETTINGS, **farm_settings.read()}, "error_strategy")
    full = _estrat("no_slot") if _farm.get("running") else saved.get("no_slot") or _ERROR_DEFAULTS["no_slot"]
    held, bed = (_farm.get("arm") or {}).get("holding"), _farm.get("bed")
    # Ein fertiger Druck, der noch auf sein Fach wartet, hat seine Platte schon.
    waits = "printed" in (held, bed) and any(j.get("status") in farm_queue.ACTIVE for j in jobs)
    ready = bool(_farm.get("_plate_ready") or held == "empty"
                 or _farm.get("running") and (bed in ("plate", "printing") or waits))
    data = _planned(data)
    limit = end_limit_mm(_farm.get("_cycle"))
    out = forecast.plan(data, jobs, plate_ready=ready, limit_mm=limit, full=full, height_of=_print_height)
    out["full_help"] = _forecast_full_help(data, jobs, out["jobs"], limit)
    return out


def _drop_taken_advice(help_: dict, data: dict) -> None:
    """Den eben entnommenen Druck nicht noch einmal zum Entnehmen anbieten."""
    take = help_.get("take")
    if take and rack_store.TAKEN in (data["slots"].get(take["slot"]) or {}):
        help_["take"] = None


def _forecast_full_help(data: dict, jobs: list, rows: list, limit_mm: float) -> Optional[dict]:
    """Warum der nächste Druck kein Fach bekommt. Nur für den ERSTEN der Warteschlange: Bei
    späteren liegt bis dahin anderes im Regal."""
    waiting = [j for j in jobs if j.get("status") in (*farm_queue.ACTIVE, "pending")]
    if not waiting or not rows or rows[0].get("reason") != forecast.FULL:
        return None
    job = waiting[0]
    # Tauschen geht nur, solange dieser Druck noch nicht im Drucker ist.
    others = [(j["id"], h := float(j.get("object_height_mm") or 0), _rack_logic.real_height(j, h)) for j in waiting[1:]
              if job.get("status") == "pending" and j.get("status") == "pending" and not j.get("deferred")
              and _print_height(j) <= limit_mm]
    height = float(job.get("object_height_mm") or 0)
    help_ = store_room.full_help(data, height, set(), others, _rack_logic.real_height(job, height))
    _drop_taken_advice(help_, data)
    return {**help_, "job": job.get("id")}


def _full_help() -> Optional[dict]:
    """Zur Fehlerkarte „Regal voll“: je Regal, was fehlt, und welche Entnahme hilft. Liest nur."""
    wait = _farm.get("_no_slot_wait")
    if _farm.get("error_class") != "no_slot" or not wait:
        return None
    try:
        data = storage.read_json_checked(rack_store.SLOTS_PATH, None, expect=dict)
        if not isinstance(data, dict):
            return None
        rack_store._normalize(data)
        help_ = store_room.full_help(_planned(data), wait["height"], _taken_slots(wait["job"]),
                                     real_mm=wait.get("real"))
        _drop_taken_advice(help_, data)
    except (storage.BrokenFile, OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        logger.warning(f"Reason for the full rack not readable: {e}")
        return None
    return {**help_, "job": wait["job"]}


# ── P6: WebSocket-Live-Kanal ─────────────────────────────────
# Statt dass jeder Client den Status pollt, pusht der Server Änderungen.
# Ein einziger Broadcaster-Task vergleicht den serialisierten Farm-Status im
# 1-s-Takt mit dem zuletzt gesendeten und schickt nur bei Änderung. Läuft nur,
# solange Clients verbunden sind. Frontend fällt bei Abriss auf HTTP-Poll zurück.
_ws_clients: set = set()
_ws_task: Optional[asyncio.Task] = None
_ws_last_payload: Optional[str] = None


_WS_LOG_LIMIT = 80   # nur die jüngsten N Log-Zeilen über den WS pushen (Panel zeigt Aktuelles; das volle Log gibt es als Download)


# Nicht über den WS pushen: "geometry" ist der komplette Drucker-Geometrie-Speicher
# (inkl. gcode_override-Texte) — nur intern für den Sequenz-Runner gecacht, für die
# UI irrelevant und unnötig groß im 1-s-Vergleich + jedem Push.
_WS_SKIP_KEYS = {"geometry"}


def _ws_snapshot() -> str:
    """Farm-Status als JSON — interne Underscore-Felder (z. B. Sets) ausgeblendet,
    Log auf die jüngsten Zeilen gekappt (kleinere Push-Pakete)."""
    data = _public_status()
    for key in ("log", "log_en"):
        log = data.get(key)
        if isinstance(log, list) and len(log) > _WS_LOG_LIMIT:
            data[key] = log[:_WS_LOG_LIMIT]   # Log ist neueste-zuerst → erste N = aktuellste
    return json.dumps(data, default=str, ensure_ascii=False)


def _ws_drop(ws):
    """Client aus dem Verteiler nehmen und best-effort schließen (eigener Task,
    damit auch ein hängendes close() den Broadcaster nicht aufhält)."""
    _ws_clients.discard(ws)
    async def _close():
        try:
            await asyncio.wait_for(ws.close(), timeout=2.0)
        except Exception:
            pass
    try:
        asyncio.get_running_loop().create_task(_close())
    except Exception:
        pass


async def _ws_broadcaster():
    global _ws_task, _ws_last_payload
    try:
        while _ws_clients:
            payload = _ws_snapshot()
            if payload != _ws_last_payload:
                _ws_last_payload = payload
                for ws in list(_ws_clients):
                    # Send-Timeout: ein halbtoter Client (eingeschlafenes Handy/Tab,
                    # gestalltes TCP) blockierte sonst den EINEN Broadcaster — alle
                    # anderen Clients bekamen nichts mehr und die UI wirkte
                    # eingefroren, obwohl das Backend normal lief.
                    try:
                        await asyncio.wait_for(ws.send_text(payload), timeout=3.0)
                    except Exception:
                        _ws_drop(ws)
            await asyncio.sleep(1.0)
    finally:
        _ws_task = None
        # Rennen schließen: Verbindet sich ein Client GENAU zwischen der leeren
        # `while`-Prüfung und diesem finally, sah farm_ws den Task noch als laufend
        # und startete keinen neuen — der Client hätte nur den Erst-Snapshot bekommen
        # und die Farm-Ansicht wäre eingefroren geblieben (bis zum Neuverbinden).
        if _ws_clients:
            _ws_task = asyncio.create_task(_ws_broadcaster())


@router.websocket("/ws")
async def farm_ws(ws: WebSocket):
    global _ws_task
    await ws.accept()
    _ws_clients.add(ws)
    try:
        await ws.send_text(_ws_snapshot())            # Initial-Snapshot sofort
        if _ws_task is None or _ws_task.done():        # Broadcaster bei Bedarf starten
            _ws_task = asyncio.create_task(_ws_broadcaster())
        while True:                                    # offen halten, nur Disconnect erkennen
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        _ws_clients.discard(ws)


class StopBody(BaseModel):
    by: Literal["user", "ai"] = "user"


@router.post("/stop")
async def stop_farm(body: Optional[StopBody] = None):
    if not _farm["running"]:
        raise HTTPException(400, "Auto Farm läuft nicht")
    # Stoppt eine KI, bleibt die Pause eines Menschen vermerkt: Stoppen und neu starten
    # wäre sonst der Umweg um sie.
    if body is None or body.by == "user":
        _farm["paused_by"] = None
    _farm["stopping"] = True
    _farm["paused"] = False
    _farm["stop_reason"] = "manual"
    await _send_print_cmd("stop")   # X1C-Druck ebenfalls abbrechen
    return {"success": True}


def _refuse_during_dry_run() -> None:
    """Greifer und Position gehören dem Trockenlauf, bis er beendet ist."""
    from app.services import compact_dry_run
    if compact_dry_run.active():
        raise HTTPException(409, compact_dry_run.OWNER)


@router.post("/force-reset")
async def force_reset():
    """Force-reset all farm state. Use when farm is stuck and Stop has no effect."""
    global _task
    _refuse_during_dry_run()
    if _task and not _task.done():
        _task.cancel()
    _farm.update({
        "running":          False,
        "stopping":         False,
        "paused":           False,
        "paused_by":        None,
        "idle":             False,
        "start_countdown":  0,
        "error":            None,
        "error_class":      None,
        "error_photo":      None,
        "stop_reason":      None,
        "current_job_id":   None,
        "current_job_idx":  -1,
        "seq_step_idx":     0,
        "seq_step_total":   0,
        "seq_step_label":   "",
        "started_at":       None,
        "_last_gcode_time": None,
        "_plate_ready": False,
        "needs_home":       True,   # Position nach dem Force-Reset unbekannt
        "_in_first_start": False,
    })
    _task = None
    # Greifer und Druckbett bleiben (bis v1.1.46 auf „leer" gesetzt): Ein Reset
    # ändert nichts daran, was physisch im Greifer oder Drucker liegt.
    _persist_state()
    _farm["recovery"] = _load_recovery() if _plate_left() else None
    _log("⚠ Farm-State force-reset" + (" — Platte laut letztem Stand noch im Greifer/Drucker"
                                       if _plate_left() else ""), en="⚠ Farm state force-reset" + (" — according to the last state a plate is still in the gripper/printer"
                                       if _plate_left() else ""))
    return {"success": True}


# ── Stresstest: die Magazine leerräumen ──────────────────────────────────────
# Platte aus Magazin 1 holen, in ein GEWÜRFELTES freies Fach legen, wiederholen,
# bis alle Magazine leer sind. Die zufälligen Ziele ergeben lauter unterschiedlich
# lange Wege statt derselben Strecke im Kreis — das ist der Punkt. Der PLAN steht
# in app/services/stress_test.py (reine Rechnung, ohne Bewegung); hier wird er
# nur abgefahren.

_stress_task: Optional[asyncio.Task] = None
_stress = {"running": False, "done": 0, "total": 0, "step": "",
           "error": None, "started_at": None, "include_printer": False}


def _stress_geometry() -> dict:
    return _farm.get("geometry") or _load_farm_geometry()


def _magazine_take(rack: int) -> None:
    """Zähler GENAU dieses Magazins um eins senken. Bewusst nicht
    _decrement_magazine(): das nimmt „das erste Regal mit Bestand" und würde beim
    Stresstest von der geplanten Reihenfolge abweichen können."""
    if not rack_store.exists():
        return
    rest = None
    try:
        with rack_store.edit() as d:
            counts = d.get("magazine_counts") or []
            i = int(rack) - 1
            if 0 <= i < len(counts):
                counts[i] = max(0, int(counts[i]) - 1)
                rest = counts[i]
    except Exception as e:
        logger.warning(f"stress magazine take failed: {e}")
    if rest is not None:
        _log(f"📦 Magazin R{rack}: {rest} Platten verbleibend", en=f"📦 Magazine R{rack}: {rest} plates left")


def _stress_bambu(device_id=None) -> Device:
    """Bambu-Gerät für den Drucker-Umweg.

    EINE Quelle: gefahren werden die Positionen des Drucker-Blocks aus der
    Geometrie (`_farm_printer`) — also muss auch das Gerät DIESER Block bestimmen.
    Ein zweiter Weg („das erste Gerät in der Datenbank") könnte auf eine andere
    Maschine zeigen als die Koordinaten, und das ist ein Crash, kein
    Schönheitsfehler. Nur wenn der Block keinem Gerät zugeordnet ist, greift der
    Rückfall auf das einzige vorhandene."""
    db = SessionLocal()
    try:
        q = db.query(Device).filter(Device.device_type.in_(printer_link.FARM_PRINTER_TYPES))
        if device_id is None:
            # _farm_printer liefert die ID des Drucker-Blocks (z. B. "p1"), nicht den
            # Block selbst — bis v1.1.36 stand hier ein `.get()` auf diese ID, und der
            # Start mit Drucker endete in HTTP 500, sobald die Farm einmal gelaufen war.
            # Derselbe Block, den _run_stress_test fährt (ohne Zuordnung: der erste).
            geom = _stress_geometry()
            try:
                block = _motion.printer_block(geom, _farm_printer(geom)) or {}
            except Exception:
                block = {}
            device_id = block.get("device_id")
        if device_id is not None:
            d = q.filter(Device.id == int(device_id)).first()
            if not d:
                raise HTTPException(
                    400, "Der Drucker aus der Geometrie ist nicht mehr eingerichtet — "
                         "bitte im Drucker-Tab zuordnen.")
            return d
        alle = q.all()
        if not alle:
            raise HTTPException(400, "Kein Drucker eingerichtet — "
                                     "ohne Drucker geht der Umweg nicht.")
        if len(alle) > 1:
            raise HTTPException(
                400, "Mehrere Drucker eingerichtet, aber die Positionen im Drucker-Tab "
                     "sind keinem zugeordnet. Ohne Zuordnung wüsste der Test nicht, "
                     "welche Maschine zu den Koordinaten gehört.")
        return alle[0]
    finally:
        db.close()


def _assert_may_command_printer(what: str) -> None:
    """Direkt vor jedem Druckerbefehl der Farm (Druck starten, G-code): nach Notaus
    oder Stopp nichts mehr absetzen. halt_all setzt nur „stopping"; ein Upload, der
    gerade lief, startete bis v1.1.44 danach trotzdem den Druck (Bett homet, der Arm
    steht womöglich noch im Bauraum). Die Sperre in _do_macro deckt nur Klipper ab."""
    _check_restart()
    if _notaus_aktiv() or (_farm.get("running") and _farm.get("stopping")):
        _log(f"⛔ {what}: Stopp/Notaus — nicht gesendet", en=f"⛔ {what}: stop/emergency stop — not sent")
        raise RuntimeError("Gestoppt")


def _notaus_aktiv() -> bool:
    """Notaus-Sperre aus der Datenbank (control.notaus_aktiv), mit eigener Sitzung.
    Unbekannt ist nicht „frei": Kann die DB nicht gelesen werden, gilt der Notaus."""
    from app.routers import control as _control
    db = SessionLocal()
    try:
        return _control.notaus_aktiv(db)
    except Exception as e:
        _log(f"Notaus-Zustand nicht lesbar ({e}) — behandle als Notaus", en=f'Emergency stop state not readable ("{e}") — treated as emergency stop')
        return True
    finally:
        db.close()


def _stress_slot(key: str) -> dict:
    fach = (_rack_data().get("slots") or {}).get(key)
    if not fach:            # unlesbar oder umgebaut: nicht als frei annehmen
        raise RuntimeError(f"Regal nicht lesbar oder Fach {key} fehlt — angehalten")
    return fach


def _stress_target_free(key: str) -> bool:
    """Der Plan stammt vom Start; inzwischen kann jemand das Fach gesperrt oder belegt haben."""
    fach = _stress_slot(key)
    return fach.get("status", "free") in ("free", "ready") and not fach.get("empty_plate")


async def _run_stress_test(moves: list, include_printer: bool = False,
                           device: Optional[Device] = None):
    """Jede Platte einzeln: aus dem Magazin greifen, hinfahren, ablegen, buchen.

    Nach JEDEM Schritt wird gebucht statt erst am Ende — bricht der Test ab
    (Stopp, Fehler, Stromausfall), stimmen Magazin-Bestand und Fach-Belegung
    trotzdem mit der Wirklichkeit überein. Sonst wüsste danach niemand, wo die
    Platten liegen.

    Mit `include_printer` macht jede Platte unterwegs den Umweg über den Drucker:
    auflegen, wieder herunternehmen, dann erst ins Fach. Das Bett fährt EINMAL zu
    Beginn auf Z200 und bleibt dort, eine Tür geht einmal auf und am Ende zu —
    pro Platte homen und Tür klappern wäre nur Verschleiß ohne Erkenntnis."""
    geom = _stress_geometry()
    printer = _farm_printer(geom)
    tuer = include_printer and _stress_service.has_door(geom, printer)
    tuer_offen = False        # nur schliessen, was wir auch geoeffnet haben
    umweg = _stress_service.printer_ops(geom, printer) if include_printer else ()
    _stress.update({"running": True, "done": 0, "total": len(moves), "error": None,
                    "step": "", "started_at": now_iso(),
                    "include_printer": bool(include_printer)})
    _log(f"🏋 Stresstest: {len(moves)} Platte(n) aus den Magazinen verteilen"
         + (" — mit Umweg über den Drucker" if include_printer else ""), en=f"🏋 Stress test: distributing {len(moves)} plate(s) from the magazines"
         + (" — via the printer" if include_printer else ""))
    try:
        if include_printer:
            # Erst das Bett auf Z200, DANN die Tür: solange das Bett fährt, hat der
            # Arm im Gehäuse nichts zu suchen.
            _stress["step"] = "Drucker auf Z200"
            _log("🏋 Drucker homen (G28 + Bett auf Z200)…", en="🏋 Homing the printer (G28 + bed to Z200)…")
            await _start_homing_print(device)
            await _wait_bambu_finish(device, label="Homing (G28+Z200)", timeout=300)
            if tuer:
                _stress["step"] = "Tür öffnen"
                await _do_macro(_motion.build_op(geom, "open_door", printer=printer))
                tuer_offen = True
        ausgelassen = 0
        for i, m in enumerate(moves):
            if not _stress["running"]:
                _log("🏋 Stresstest abgebrochen", en="🏋 Stress test aborted")
                break
            _stress["step"] = f"{m['from']} → {m['to']}"
            _stress["done"] = i
            _log(f"🏋 {i + 1}/{len(moves)}: {m['from']} → {m['to']}", en=f"🏋 {i + 1}/{len(moves)}: {m['from']} → {m['to']}")

            if not _stress_target_free(m["to"]) or not (
                    m.get("from_magazine") or _stress_slot(m["from"]).get("empty_plate")):
                _log(f"🏋 Ausgelassen: {m['from']} oder {m['to']} wurde inzwischen gesperrt oder geändert",
                     en=f"🏋 Skipped: {m['from']} or {m['to']} was locked or changed in the meantime")
                ausgelassen += 1
                continue

            # Aus dem Stapel wird FLACH gegriffen (grab_magazine, ohne Anheben);
            # eine einzeln liegende Leerplatte dagegen normal.
            griff = "grab_magazine" if m.get("from_magazine") else "grab"
            _mark_in_motion(griff)
            await _stress_drive(_motion.build_op(geom, griff, rack=m["from_rack"],
                                                 slot=m["from_slot"], printer=printer))
            if m.get("from_magazine"):
                _magazine_take(m["from_rack"])
            else:
                _rack_update(m["from"], "free", empty_plate=False)
            _set_arm("empty", m["from"])

            for op in umweg:
                _stress["step"] = f"{m['from']} → Drucker ({op})"
                _log(f"🏋 … {op} am Drucker", en=f"🏋 … {op} at the printer")
                _mark_in_motion(op)
                await _stress_drive(_motion.build_op(geom, op, printer=printer))
                # Zwischen Auflegen und Herunternehmen liegt die Platte WIRKLICH auf
                # dem Bett — den Arm so lange als leer führen, sonst sucht eine
                # Bergung nach einer Platte, die nicht am Greifer hängt. Das Bett
                # wird mitgebucht (bis v1.1.54 nicht: Ein Abbruch dazwischen ließ eine
                # Platte im Drucker, von der die nächste Farm nichts wusste).
                _set_arm("none" if op in ("place", "load") else "empty",
                         "" if op in ("place", "load") else m["from"])
                _set_bed("plate" if op in ("place", "load") else "empty")
            _stress["step"] = f"{m['from']} → {m['to']}"

            if not _stress_target_free(m["to"]):
                raise RuntimeError(f"Fach {m['to']} wurde inzwischen gesperrt oder belegt — die Platte hängt noch am Greifer")
            _mark_in_motion("store")
            _farm["_storing"] = m["to"]
            _persist_state()
            try:
                await _do_macro(_motion.build_op(geom, "store", rack=m["to_rack"],
                                                 slot=m["to_slot"], printer=printer))
            except arm_owner.ArmRefused:        # nichts gesendet: Fach nicht sperren
                _farm.pop("_storing", None)
                _undo_mark()
                raise
            except (Exception, asyncio.CancelledError):
                _lock_store_slot(m["to"])
                _clear_storing()
                _persist_state()
                raise
            # Im Fach liegt jetzt eine Platte — als belegt buchen, sonst plant die
            # Farm dort einen Druck hinein. „Stresstest" in der Notiz sagt, warum.
            _rack_update(m["to"], "done", file_name="Stresstest",
                         empty_plate=not _magazine_slot_cfg())
            _clear_storing()
            _set_arm("none")
            _count_work(moves=2 + len(umweg))
            _flush_rack()        # nicht gespeichert → Stresstest endet hier mit dem Grund
            _stress["done"] = i + 1
        else:
            if ausgelassen:
                _log(f"🏋 Stresstest abgeschlossen — {ausgelassen} von {len(moves)} Platten ausgelassen, sie liegen noch am alten Platz",
                     en=f"🏋 Stress test finished — {ausgelassen} of {len(moves)} plates skipped, they are still in their old place")
            else:
                _log("🏋 Stresstest abgeschlossen — Magazine leer, Platten verteilt", en="🏋 Stress test finished — magazines empty, plates distributed")
    except Exception as e:
        _stress["error"] = str(e)
        _log(f"🏋 ⚠ Stresstest abgebrochen: {e}", en=f'🏋 ⚠ Stress test aborted: "{e}"')
    finally:
        if tuer_offen and _notaus_aktiv():
            # Nach dem Notaus bewegt sich nichts mehr; die Tür schließt man von Hand.
            _log("🏋 Tür bleibt offen (Notaus)", en="🏋 Door stays open (emergency stop)")
        elif tuer_offen and (_farm.get("needs_home")
                             or (_farm.get("arm") or {}).get("holding", "none") != "none"):
            # Der Arm steht nach dem Fehler irgendwo, womöglich im Drucker oder mit Platte.
            _log("🏋 Tür bleibt offen — Lage des OTTOeject oder Greifer unklar, bitte nachsehen",
                 en="🏋 Door stays open — OTTOeject position or gripper unclear, please check")
        elif tuer_offen:
            # Auch nach Abbruch oder Fehler: eine offene Tür ist ein offener Drucker.
            # Aber nur, wenn sie wirklich offen ist — „Tür zu" auf eine geschlossene
            # Tür zu fahren heisst, mit dem Arm dagegen zu druecken.
            try:
                _stress["step"] = "Tür schließen"
                await _do_macro(_motion.build_op(geom, "close_door", printer=printer))
            except Exception as e:
                _log(f"🏋 ⚠ Tür schließen fehlgeschlagen: {e}", en=f'🏋 ⚠ Closing the door failed: "{e}"')
        _stress["running"] = False
        _stress["step"] = ""


async def _stress_drive(script: str) -> None:
    try:
        await _do_macro(script)
    except arm_owner.ArmRefused:
        _undo_mark()
        raise


STRESS_NOT_COMPACT = "Den Stresstest gibt es für das Kompakt-Regal nicht — er legt Platten in zufällige Fächer, und bei 16 mm Abstand träfe der Magnet beim Lösen die Platte darunter"


STRESS_NOT_MIXED = "Den Stresstest gibt es nur, wenn alle Regale gleich gebaut sind"


def _no_stress_reason(data: dict) -> Optional[str]:
    if _rack_logic.is_mixed(data):
        return STRESS_NOT_MIXED
    return STRESS_NOT_COMPACT if _rack_logic.is_compact(data) else None


def _stress_plan(seed=None, include_printer: bool = False) -> dict:
    data = _rack_data()
    if _no_stress_reason(data):
        raise ValueError(_no_stress_reason(data))
    geom = _stress_geometry()
    return _stress_service.plan(_rack_data(), geom, seed=seed,
                                printer=_farm_printer(geom),
                                include_printer=include_printer)


class StressStartBody(BaseModel):
    include_printer: bool = False
    device_id: Optional[int] = None


@router.get("/stress-test/plan")
async def stress_test_plan(include_printer: bool = False):
    """Vorschau: wie viele Platten, wohin, wie lange? Bewegt nichts.

    Die Ziele sind gewürfelt, die Vorschau zeigt also EINE mögliche Verteilung —
    gefahren wird die, die beim Start ausgewürfelt und zurückgegeben wird."""
    try:
        return {**_stress_plan(include_printer=include_printer),
                "running": _stress["running"]}
    except Exception as e:
        raise HTTPException(400, f"Stresstest-Plan nicht möglich: {e}")


@router.post("/stress-test")
async def start_stress_test(body: Optional[StressStartBody] = None):
    with _exclusive_start():
        return await _start_stress_test(body)


async def _start_stress_test(body: Optional[StressStartBody]):
    global _stress_task
    body = body or StressStartBody()
    if _farm["running"]:
        raise HTTPException(400, "Auto Farm läuft — Stresstest nicht möglich")
    if _stress["running"]:
        raise HTTPException(409, "Stresstest läuft bereits")
    # Gerät VOR dem Plan holen: fehlt der Drucker, soll der Test gar nicht erst
    # starten statt mitten im Lauf auf halber Strecke stehenzubleiben.
    _assert_released()
    if maintenance_reason():
        raise HTTPException(409, f"{maintenance_reason()} — bitte warten")
    # Nicht während einer Handfahrt (der erste Griff begänne an deren Endposition).
    await _assert_arm_idle_for_start()
    await _refuse_foreign_arm()
    if _plate_left():
        _farm["recovery"] = _load_recovery() or _farm.get("recovery")
        raise HTTPException(409, "Laut letztem Stand liegt noch eine Platte im Greifer oder "
                                 "Drucker — nachsehen und im Hinweis bestätigen")
    refuse_start_with_hand_plate()
    nein = _no_stress_reason(_rack_data())
    if nein:
        raise HTTPException(409, nein)
    device = _stress_bambu(body.device_id) if body.include_printer else None
    if device is not None:
        # Am U1 auch im Test nur eingemessene, bestätigte Positionen (wie beim Farm-Start).
        _assert_moon_ready(device.id, {})
        await _assert_printer_idle_for_start(device.id)
    plan = _stress_plan(include_printer=body.include_printer)
    if not plan["plate_count"]:
        raise HTTPException(400, "Die Magazine sind leer — nichts zu verteilen.")
    if not plan["moves"]:
        raise HTTPException(400, "Kein freies Fach für die Platten — erst Fächer räumen.")
    try:
        geom = _stress_geometry()
        printer = _farm_printer(geom)
        problems = start_checks.rack_problems(geom, _rack_data()) or start_checks.motion_problems(
            geom, start_checks.stress_calls(geom, printer, plan["moves"], body.include_printer), printer)
    except storage.BrokenFile:
        raise
    except Exception as e:
        logger.exception("Geometry check before the stress test failed")
        raise HTTPException(400, f"Geometrie nicht prüfbar — Drucker-Tab prüfen ({e})")
    if problems:
        _refuse_geometry(problems)
    _clear_error()                     # Karte des letzten Farm-Laufs
    _stress["running"] = True          # schon jetzt, nicht erst wenn die Task anläuft
    _stress_task = asyncio.create_task(
        _run_stress_test(plan["moves"], body.include_printer, device))
    return {"success": True, **plan}


@router.post("/stress-test/stop")
async def stop_stress_test():
    """Anhalten. Die laufende Bewegung wird NICHT unterbrochen — sie zu Ende fahren
    zu lassen ist sicherer, als den Arm mit einer Platte im Griff stehen zu lassen."""
    _stress["running"] = False
    return {"success": True}


@router.get("/stress-test/status")
async def stress_test_status():
    return dict(_stress)


class PauseBody(BaseModel):
    paused: Optional[StrictBool] = None
    by: Literal["user", "ai"] = "user"


async def _printer_was_paused() -> bool:
    """Steht der Drucker der Farm schon? Frisch gefragt; keine Antwort gilt als ja: Dann hebt
    eine KI die Pause nicht auf."""
    db = SessionLocal()
    try:
        device = db.query(Device).filter(Device.id == _farm.get("bambu_id")).first()
        if device is not None:
            _ = (device.serial_number, device.ip_address, device.access_code, device.device_type)
            db.expunge(device)
    finally:
        db.close()
    if device is None:
        return True
    state = await asyncio.get_running_loop().run_in_executor(
        printer_link.executor, lambda: printer_guard.live_state(device, max_age_s=5.0))
    return state in (None, "PAUSE")


@router.post("/pause")
async def pause_farm(body: Optional[PauseBody] = None):
    """Mit {"paused": true|false} den Zielzustand setzen: Eine veraltete Anzeige kann eine
    selbst pausierte Farm so nicht fortsetzen. Ohne Angabe umschalten (ältere Seiten)."""
    if not _farm["running"]:
        raise HTTPException(400, "Auto Farm läuft nicht")
    by = body.by if body else "user"
    ziel = not _farm["paused"] if body is None or body.paused is None else body.paused
    if ziel and by == "user":
        _farm["paused_by"] = "user"       # auch über einer Pause der KI
    if ziel == _farm["paused"]:
        return {"success": True, "paused": ziel}
    if not ziel:
        await assert_arm_not_foreign()        # „Fortsetzen“ bewegt sofort den Drucker
        if not _farm["running"]:
            raise HTTPException(400, "Auto Farm läuft nicht")
        if not _farm["paused"]:
            return {"success": True, "paused": False}
        if by == "ai":
            _refuse_ai("Fortsetzen")
        _assert_released()
        if _farm.get("arm_check"):
            raise HTTPException(409, arm_owner.UNCHECKED)
    if not ziel and _must_choose_plate():
        raise HTTPException(409, "Erst auf der Karte wählen: Ist die Platte sauber, oder soll sie getauscht werden?")
    if not ziel and _farm.get("_returning"):
        raise HTTPException(409, "Eine Platte wird gerade zurückgelegt — bitte warten")
    if not ziel and by == "ai" and _farm.get("_printer_held"):
        raise HTTPException(409, "Fortsetzen abgelehnt: Der Drucker stand schon vor dieser Pause — "
                                 "am Drucker nachsehen und dort oder in Printloom fortsetzen")
    if not ziel:
        mcp_access.check_acting()             # die Abfrage oben dauert: Rechte können inzwischen weg sein
    # Wer den Drucker angehalten hat (ein Mensch am Gerät, eine leere Spule), weiß hier niemand.
    # Nur die KI braucht das. Bis die Antwort da ist, gilt „ja“; die Farm pausiert sofort.
    _farm["_printer_held"] = ziel and by == "ai"
    _farm["paused"] = ziel
    _farm["paused_by"] = by if ziel else None
    if ziel and by == "ai":
        held = await _printer_was_paused()     # vor dem Pausebefehl, danach steht er ja
        if not (_farm["running"] and _farm["paused"]):
            return {"success": True, "paused": bool(_farm["paused"])}     # inzwischen fortgesetzt oder beendet
        _farm["_printer_held"] = held
    if _farm["paused"]:
        await _send_print_cmd("pause")     # X1C-Druck pausieren
    else:
        # Beim Fortsetzen den Fehler-Banner löschen — sonst bleibt z. B. eine
        # HMS-Meldung hängen, obwohl der Nutzer sie behoben hat und weiterläuft.
        _clear_error()
        await _send_print_cmd("resume")    # X1C-Druck fortsetzen
    _persist_state()                       # ein Neustart soll wissen, dass etwas lief
    return {"success": True, "paused": _farm["paused"]}


def _assigned_device_name() -> Optional[str]:
    """Name des Geräts, das die Farm bedient (farm_device) — für einen Block, der noch
    den Vorgabenamen trägt (vor dem ersten Speichern der Geometrie, auch beim U1)."""
    db = SessionLocal()
    try:
        device = farm_device(db)
        return device.name if device else None
    finally:
        db.close()


def _printer_pool() -> list:
    """Drucker aus dem Layout mit allem, was die Verteilung braucht: Auslastung,
    freie Fächer in den zugeordneten Regalen, Bauraumhöhe aus dem Modell."""
    from app.services import farm_layout
    try:
        lay = farm_layout.load()
    except Exception as e:
        logger.warning(f"Farm layout not derivable: {e}")
        return []
    if not lay.get("modules"):
        return []

    data = _rack_data()
    slots = data.get("slots") or {}
    reserved = _rack_logic.reserved_source_slots(data)
    taken = {j.get("slot") for j in _farm.get("jobs", [])
             if j.get("status") not in ("done", "error") and j.get("slot")}

    default_name = _motion.DEFAULT_GEOMETRY["printer_name"]
    out = []
    for m in farm_layout.printers(lay):
        racks = farm_layout.racks_for_printer(lay, m["id"])
        legacy = {r.get("legacy_rack") for r in racks if r.get("legacy_rack")}
        free = 0
        for key, s in slots.items():
            try:
                r = int(str(key).split("-")[0])
            except (ValueError, IndexError):
                continue
            if not _rack_logic.takes_prints(data, r):
                continue
            if legacy and r not in legacy:
                continue
            if s.get("status", "free") in ("free", "ready") and key not in reserved and key not in taken:
                free += 1
        cur = _farm.get("current_printer_module")
        out.append({
            "id": m["id"], "device_id": m.get("device_id"),
            "name": _assigned_device_name() or m["name"] if m["name"] == default_name else m["name"],
            "enabled": m.get("enabled", True), "online": True,
            "busy": bool(_farm.get("running")) and (cur is None or cur == m["id"]),
            "queue_len": len([j for j in _farm.get("jobs", [])
                              if j.get("status") == "pending"
                              and (j.get("printer") or m["id"]) == m["id"]]),
            "free_slots": free,
            "max_height_mm": None,   # Bauraumhöhe je Modell: noch nicht hinterlegt
            "model": m.get("model") or "",
            # Ein Platz ohne Regal gehört niemandem.
            "racks": sorted(r for r in legacy if _rack_logic.content_of(data, r) != _rack_logic.CONTENT_NONE),
        })
    return out


@router.get("/farm-printer")
async def get_farm_printer():
    """Welches Gerät fährt die Farm? Für die Oberfläche (Start, Kamera, Hinweise):
    Bis v1.1.86 nahm sie „den ersten Bambu" — mit einem Snapmaker U1 als Farm-Drucker
    der falsche. Im Lauf der gestartete, sonst der des Drucker-Blocks."""
    db = SessionLocal()
    try:
        d = farm_device(db)
        if d is None:
            return {"device_id": None, "device_type": None, "name": None, "model": None}
        return {"device_id": d.id, "device_type": getattr(d.device_type, "value", d.device_type),
                "name": d.name, "model": d.model}
    finally:
        db.close()


@router.get("/printers")
async def farm_printers():
    """Übersicht über die Drucker der Farm (Phase 4.7) — inkl. Arm-Status.
    Ohne Layout eine leere Liste: dann läuft alles wie bisher mit einem Drucker."""
    return {"printers": _printer_pool(), "arm": arm_status(),
            "current": _farm.get("current_printer_module")}


@router.post("/dispatch")
async def dispatch_queue(body: Optional[dict] = None):
    """Warteschlange auf die Drucker verteilen (Vorschau oder übernehmen).

    Body: {apply?: bool} — ohne `apply` wird nur gezeigt, wer wohin ginge.
    Feste Zuweisungen des Nutzers bleiben unangetastet."""
    from app.services import job_dispatch
    body = body or {}
    pool = _printer_pool()
    if not pool:
        raise HTTPException(400, "Kein Farm-Layout eingerichtet — es gibt nur einen Drucker")

    jobs = [j for j in _farm.get("jobs", []) if j.get("status") == "pending"]
    plan = job_dispatch.distribute(pool, jobs)

    if body.get("apply"):
        by_id = {j.get("id"): j for j in jobs}
        for jid, pid in plan.items():
            if pid and jid in by_id:
                by_id[jid]["printer"] = pid
        _jobs_changed()
        _log(f"⇉ Warteschlange verteilt: {len([p for p in plan.values() if p])} Job(s) zugewiesen", en=f"⇉ Queue distributed: {len([p for p in plan.values() if p])} job(s) assigned")

    return {
        "success": True,
        "plan": [{"job_id": jid, "printer": pid} for jid, pid in plan.items()],
        "printers": pool,
        "unassigned": [jid for jid, pid in plan.items() if not pid],
        "applied": bool(body.get("apply")),
    }


def _bed_printer_name(rec: dict) -> str:
    """Bei mehreren Druckern: in welchem liegt die Platte? Sonst sieht jemand im falschen nach."""
    if (rec.get("bed") or "empty") == "empty":
        return ""
    wo = (rec.get("bed_print") or {}).get("device_id") or rec.get("bambu_id")
    db = SessionLocal()
    try:
        alle = {d.id: d.name for d in db.query(Device).filter(Device.is_active == True).all()  # noqa: E712
                if d.device_type in (PrinterType.BAMBU_LAB, PrinterType.MOONRAKER)}
    finally:
        db.close()
    return alle.get(wo) or "" if len(alle) > 1 else ""


@router.get("/recovery")
async def get_recovery():
    """Wurde ein Lauf durch einen Neustart unterbrochen? (Phase 3.1)

    Bewusst NUR eine Meldung, kein automatisches Weiterfahren: der Arm steht an
    unbekannter Stelle und hält womöglich eine Platte. Das muss ein Mensch ansehen."""
    rec = _farm.get("recovery")
    if not rec:
        return {"pending": False}
    arm = rec.get("arm") or {}
    holding = arm.get("holding", "none")
    hint = {
        "none":    "Der Greifer war leer",
        "empty":   "Im Greifer hängt eine LEERE Platte" + (f" (aus Fach {arm.get('from')})" if arm.get("from") else ""),
        "printed": "Im Greifer hängt eine Platte mit einem FERTIGEN Druck",
    }.get(holding, "Greifer-Inhalt unbekannt — bitte nachsehen")
    bed = rec.get("bed") or "empty"
    return {
        "pending": True,
        "printer": _bed_printer_name(rec),
        "interrupted": bool(rec.get("running")),
        "bed": bed,
        "bed_hint": ("Druckbett leer" if bed == "empty"
                     else f"Auf dem Druckbett liegt laut Printloom {_BED_TEXT.get(bed, 'etwas')}"),
        "job": rec.get("job_name") or "",
        "slot": rec.get("slot") or "",
        "step": rec.get("step_label") or "",
        "step_idx": rec.get("step_idx"),
        "step_total": rec.get("step_total"),
        "arm": arm,
        "arm_hint": hint,
        "slot_hint": rec.get("slot_hint"),
        "can_adopt": await _adoptable() is not None,
        "saved_at": as_aware_iso(rec.get("saved_at")),
        "advice": ("Erst nachsehen: Steht eine Platte im Greifer oder im Drucker? "
                   "Danach hier bestätigen — die Farm referenziert vor der nächsten "
                   "Bewegung selbst."),
    }


NOT_ADOPTABLE = ("Der Druck lässt sich nicht übernehmen: Der Drucker meldet nicht (mehr) den Druck, "
                 "den Printloom gestartet hat")


async def _adoptable(fresh: bool = False) -> Optional[dict]:
    """Läuft der Druck des unterbrochenen Laufs noch, und kann die Farm ihn weiterführen?
    → der Job, sonst None. Nur wenn alles feststeht: Der Lauf wartete auf das Druckende, der
    Greifer war leer, und der Drucker meldet genau den Druck, den Printloom gestartet hat."""
    rec = _farm.get("recovery")
    if (not isinstance(rec, dict) or not rec.get("running") or not rec.get("waits_for_print")
            or rec.get("storing") or _farm.get("running") or _farm.get("bed") != "printing"
            or (_farm.get("arm") or {}).get("holding", "none") != "none"):
        return None
    job = next((j for j in _farm["jobs"] if j.get("id") == rec.get("current_job_id")), None)
    booked = _farm.get("bed_print")
    if (job is None or not booked or booked.get("device_id") != rec.get("bambu_id")
            or rec.get("bed_job_id") != job.get("id")):
        return None
    db = SessionLocal()
    try:
        device = db.query(Device).filter(
            Device.id == rec["bambu_id"], Device.device_type.in_(printer_link.FARM_PRINTER_TYPES)).first()
        if device is None:
            return None
        _ = (device.serial_number, device.ip_address, device.access_code, device.id)
        db.expunge(device)
    finally:
        db.close()
    if fresh:
        state = await asyncio.get_running_loop().run_in_executor(
            printer_link.executor, printer_guard.live_state, device)
        if not state:
            return None
    status = printer_link.last_status(device) or {}
    state = str((status.get("print") or {}).get("gcode_state") or "").upper()
    if state not in printer_guard.BUSY_STATES and state not in ("FINISH", "FAILED"):
        return None
    return job if bed_check.is_our_run(booked, device.id, status) else None


@router.post("/recovery/adopt")
async def adopt_print():
    """Nach einem Neustart von Printloom: den laufenden Druck weiterführen, auf sein Ende
    warten, auswerfen und mit der Warteschlange weitermachen. Nur auf Knopfdruck."""
    with _exclusive_start():
        job = await _adoptable(fresh=True)
        if job is None:
            raise HTTPException(409, NOT_ADOPTABLE)
        s = {**_DEFAULT_SETTINGS, **_read_checked(SETTINGS_PATH, {})}
        return await _start_or_release(StartRequest(
            bambu_id=_farm["recovery"]["bambu_id"], use_ams=s["use_ams"], poll_interval=s["poll_interval"],
            min_print_minutes=s["min_print_minutes"]), adopt=job["id"])


@router.post("/recovery/dismiss")
async def dismiss_recovery(body: Optional[dict] = None):
    """Hinweis quittieren. `arm_cleared` = Greifer ist leer, `bed_cleared` = Druckbett
    ist leer (beides vom Nutzer bestätigt, Vorgabe True). Gelöscht wird nur, was
    bestätigt ist; bleibt etwas übrig, bleibt der Hinweis stehen. Bis v1.1.46 löschte
    „Nur quittieren (Platte hängt noch)" trotzdem alles."""
    if _farm.get("_returning"):
        raise HTTPException(409, "Eine Platte wird gerade zurückgelegt — bitte warten")
    _refuse_during_dry_run()
    # Veraltete Seite: „leer" zu buchen, während der Arm fährt, ließe ihn mit voller
    # Hand zugreifen. In der Pause ist die Bestätigung dagegen genau richtig.
    if _stress_busy():
        raise HTTPException(409, "Stresstest läuft — erst stoppen")
    if _farm.get("running") and not _farm.get("paused"):
        raise HTTPException(409, "Auto Farm läuft — erst pausieren oder stoppen")
    if _arm_lock.locked():
        raise HTTPException(409, "Der OTTOeject fährt gerade — einen Moment warten")
    body = body or {}
    holding, bed = (_farm.get("arm") or {}).get("holding", "none"), _farm.get("bed")
    if body.get("arm_cleared", True):
        _print_off_gripper(holding)
        _farm["arm"] = dict(_ARM_EMPTY)
        _farm.pop("_moving_plate", None)
        _farm.pop("_hand_plate", None)
    if body.get("bed_cleared", True):
        _farm["bed"] = "empty"
        _farm.pop("_bed_job", None)
        _farm.pop("_bed_load", None)      # sonst erbt der nächste Direktdruck diese Höhe
        _note_run()
    _note_plates_removed(holding, bed)
    # Position gilt nach einem Abbruch immer als unbekannt → vor der nächsten
    # Bewegung wird referenziert.
    _farm["needs_home"] = True
    if _plate_left():
        _persist_state()
        _farm["recovery"] = _load_recovery()
        _log("↩ Hinweis quittiert — laut letztem Stand liegt noch eine Platte im Greifer/Drucker.", en="↩ Notice acknowledged — according to the last state a plate is still in the gripper/printer.")
        return {"success": True, "pending": True}
    freed = _end_recovery()
    _clear_state()
    _log("↩ Unterbrochener Lauf quittiert — vor der nächsten Bewegung wird referenziert.", en="↩ Interrupted run acknowledged — the arm homes before the next move.")
    return {"success": True, "pending": False, "freed_slots": freed}


@router.get("/hms-history")
async def get_hms_history(limit: int = 100):
    """Aufgetretene Drucker-Fehler mit Zeitstempel (neueste zuerst)."""
    items = storage.read_json(HMS_PATH, [])
    if not isinstance(items, list):
        items = []
    out = [{**it, "ts": as_aware_iso(it.get("ts"))} if isinstance(it, dict) else it
           for it in items[:max(1, min(HMS_MAX, limit))]]
    return {"items": out, "total": len(items)}


@router.delete("/hms-history")
async def clear_hms_history():
    storage.write_json(HMS_PATH, [])
    return {"success": True}


@router.post("/dry-run")
async def dry_run(payload: Optional[dict] = None):
    """Trockenlauf: die Sequenz durchspielen, OHNE etwas zu senden.

    Zeigt Schritt für Schritt, was passieren WÜRDE — welches Macro, welcher
    Printloom-G-code, welches Regal/Fach, und ob eine Bewegung aus der Achse fahren
    würde. Gedacht als letzter Blick vor dem ersten echten Lauf: bisher musste man
    den Arm dafür wirklich losschicken.

    Body: {which?: "seq_new"|"seq_next"|"both", height_mm?: Objekthöhe für die
           Fachwahl (Standard 40)}
    """
    payload = payload or {}
    which = str(payload.get("which") or "both")
    try:
        height = max(0.0, float(payload.get("height_mm", 40)))
        if not math.isfinite(height):
            raise ValueError(height)
    except (TypeError, ValueError, OverflowError):
        height = 40.0

    seq_data = _read_checked(SEQ_PATH, {"seq_new": [], "seq_next": []})
    geom = _load_farm_geometry()
    rack_data = _rack_data()
    check = _geometry_check.check_geometry(geom)

    # Simulierte Ausgangslage: Fach für die Objekthöhe + Quelle der leeren Platte.
    # Wie in der Farm: Der Griff macht sein Fach frei, bevor das Ablagefach gewählt wird.
    target_slot = _find_slot_for_height(height, data=_rack_after_grab(rack_data) if rack_data else None) or ""
    rack_num, slot_num = _slot_vars(target_slot or "1-1")
    src_rack, src_slot, from_mag = _plate_source(rack_data)
    stack_rack, stack_slot = str(src_rack), str(src_slot)
    plates = _rack_logic.empty_plate_count(_planned(rack_data))

    def _walk(steps: list, name: str) -> list:
        out = []
        for i, step in enumerate(_filter_disabled(steps or [])):
            t = step.get("type", "")
            val = _subst(step.get("value"), rack_num, slot_num, stack_rack, stack_slot)
            # target_rack/target_slot getrennt mitliefern: die Oberfläche baut daraus
            # den Text in der eingestellten Sprache. `target`/`note` bleiben als
            # fertiger deutscher Text für Logs und ältere Clients.
            entry = {"seq": name, "index": i, "type": t,
                     "label": step.get("label") or val[:60], "value": val,
                     "target": "", "target_rack": None, "target_slot": None,
                     "script": "", "problems": [], "note": ""}

            op, rack, slot = None, 1, 1
            if t == "app_op":
                op = (val or "").strip().lower()
                if op in ("grab", "grab_magazine"):
                    rack, slot = src_rack, src_slot
                    # Ohne Magazin wird der Magazin-Griff zum normalen Fach-Griff.
                    if _grab_op(op, rack, slot, rack_data) != op:
                        op = "grab"
                        entry["note"] = "kein Magazin — greift aus dem Lagerfach"   # tr-Schlüssel
                elif op == "store":
                    rack, slot = int(rack_num), int(slot_num)
            elif t == "macro":
                mapped = _macro_to_op(val, rack_num, slot_num, stack_rack, stack_slot)
                if mapped and _motion.op_uses_gcode(geom, mapped[0], _farm_printer(geom)):
                    op, rack, slot = mapped
                    entry["note"] = "läuft als Printloom-G-code (use_gcode)"
                elif mapped:
                    entry["note"] = "Geräte-Macro (Printloom-G-code nicht aktiviert)"

            if op:
                if op in ("grab", "grab_magazine", "store", "approach"):
                    entry["target"] = f"R{rack} Fach {slot}"
                    entry["target_rack"], entry["target_slot"] = rack, slot
                try:
                    pid = _farm_printer(geom)
                    entry["script"] = _motion.build_op(geom, op, rack=rack, slot=slot,
                                                       check=False, printer=pid)
                    entry["problems"] = _geometry_check.check_script(
                        entry["script"], geom, op, rack, slot, pid)
                except ValueError as e:
                    entry["problems"] = [{"severity": "error", "message": str(e)}]
            elif t == "klipper_gcode":
                entry["script"] = val
                entry["problems"] = _geometry_check.check_script(val, geom, "klipper_gcode")
            elif t == "delay":
                entry["target"] = f"{step.get('seconds', 0)} s"
            out.append(entry)
        return out

    steps = []
    if which in ("seq_new", "both"):
        steps += _walk(seq_data.get("seq_new"), "seq_new")
    if which in ("seq_next", "both"):
        steps += _walk(seq_data.get("seq_next"), "seq_next")

    problems = [p for s in steps for p in s["problems"]]
    # Dieselbe Prüfung wie beim Start: Was den Start verweigern würde, steht als Fehler.
    problems += [p for p in _validate_sequences(seq_data) if p not in problems]
    # Warnungen als Vorlage + Werte (siehe geometry_check.problem) — sonst blieben
    # sie in jeder Sprache deutsch.
    warnings = []
    if not target_slot:
        warnings.append(_geometry_check.problem(
            "no_free_slot", "warning",
            "Kein freies Fach für ein {0} mm hohes Objekt — die Farm würde hier nach der "
            "eingestellten Fehlerstrategie reagieren.", [f"{height:.0f}"]))
    if plates <= 0:
        warnings.append(_geometry_check.problem(
            "no_plates", "warning",
            "Keine leeren Platten gemeldet — der Griff würde ins Magazin-Gate laufen "
            "(parken + pausieren)."))
    # Die Vorschau kennt die Lage des Arms nicht und baut darum immer den gemessenen Weg.
    if _motion.reads_arm_strictly(geom):
        warnings.append(_geometry_check.problem(
            "fast_path", "warning",
            "Schnellere Armfahrten sind an: Diese Vorschau zeigt den gemessenen Weg. Beim Fahren "
            "kann er je nach Lage des Arms abweichen."))
    if not steps:
        warnings.append(_geometry_check.problem(
            "no_steps", "warning", "Keine aktiven Schritte in der Sequenz."))

    return {
        "success": True,
        "steps": steps,
        "start": {"target_slot": target_slot, "source": f"R{src_rack} Fach {src_slot}",
                  "source_rack": src_rack, "source_slot": src_slot,
                  "from_magazine": from_mag, "plates_available": plates,
                  "height_mm": height},
        "geometry_check": check,
        "warnings": warnings,
        "errors": [p for p in problems if p.get("severity") == "error"],
    }


@router.get("/sequences")
async def get_sequences(response: Response):
    """Die gespeicherten Sequenzen, IMMER mit Inhalt. Bis v1.1.57 kamen bei altem
    Schema leere Listen, und der Editor ersetzte die eigenen Abläufe still durch den
    Standard. Jetzt: `outdated` + alte Schema-Nummer, der Editor fragt.
    `exists: false` = es gibt noch keine Datei (nur dann darf der Editor den Standard
    von sich aus speichern). `revision` (auch als ETag) für das Speichern."""
    exists = os.path.exists(SEQ_PATH)
    data = _read_checked(SEQ_PATH, {})
    rev = storage.etag(data)
    response.headers["ETag"] = f'"{rev}"'
    return {"seq_new": data.get("seq_new") or [], "seq_next": data.get("seq_next") or [],
            "schema_version": data.get("schema_version"), "exists": exists,
            "outdated": exists and data.get("schema_version") != SEQ_SCHEMA_VERSION,
            "revision": rev}


def _sequence_problems(data: dict) -> list:
    """Speicher-Prüfung: unbekannte Arten (auch deaktivierte — sonst fielen sie beim
    nächsten Laden still weg) und dieselben Regeln wie der Start (_validate_sequences)."""
    problems = []
    for name in ("seq_new", "seq_next"):
        for st in data.get(name) or []:
            if sequence_steps.sanitize_step(st) is None and st.get("disabled"):
                label = st.get("label") or st.get("type") or "?"
                problems.append(_geometry_check.problem("seq_unknown_type", "error",
                                  "Unbekannte Schritt-Art „{0}“ in „{1}“",
                                  [str(st.get("type")), label]))
    return problems + _validate_sequences(data)


@router.put("/sequences")
async def save_sequences(payload: SequencesPayload, request: Request):
    """Speichern nur auf den gelesenen Stand (If-Match = revision) und nur, was die
    Farm fahren könnte. Bis v1.1.57 speicherte der Editor jeden Zwischenstand, auch
    bei laufender Farm, auch einen Zyklus ohne „Druckdatei senden", und ein zweiter
    Tab überschrieb den ersten still."""
    current = _read_checked(SEQ_PATH, {})        # kaputte Datei nicht still überschreiben
    rev = storage.etag(current)
    sent = (request.headers.get("if-match") or "").strip('"')
    if not sent:
        raise HTTPException(428, "Revision fehlt (If-Match) — Seite neu laden")
    if sent != rev:
        raise HTTPException(409, {"error": "SEQUENZ_GEAENDERT", "revision": rev,
                                  "message": "Sequenzen wurden inzwischen woanders geändert — neu laden"})
    data = payload.model_dump()
    problems = _sequence_problems(data)
    if problems:
        raise HTTPException(400, {"error": "SEQUENZ_UNGUELTIG", "problems": problems,
                                  "message": "Nicht gespeichert: " + "; ".join(p["message"] for p in problems)})
    data = {name: [sequence_steps.sanitize_step(s) for s in data[name]]
            for name in ("seq_new", "seq_next")}
    data["schema_version"] = SEQ_SCHEMA_VERSION
    _write_config(SEQ_PATH, data)
    return {"success": True, "revision": storage.etag(data)}

@router.get("/step-times")
async def get_step_times():
    """Dauer je Schritt des letzten Plattenwechsels und der Schnitt der letzten zehn."""
    return step_times.summary()

@router.get("/settings")
async def get_settings():
    s = {**_DEFAULT_SETTINGS, **_read_checked(SETTINGS_PATH, {})}
    # Immer einen normalisierten 7-Tage-Plan mitliefern (migriert alte Configs),
    # damit das Frontend nicht selbst migrieren muss.
    s["operating_schedule"] = _operating_schedule(s)
    # Vorgaben der Fehlerstrategie aus EINER Quelle; die Oberfläche hatte eine eigene
    # Kopie, die mit der Zeit auseinanderlief.
    s["error_strategy_defaults"] = dict(farm_settings.ERROR_DEFAULTS)
    s["end_limit_mm"] = end_limit_mm()      # gilt wirklich: Einstellung und Bettfahrten der Sequenz
    return s

@router.put("/settings")
async def save_settings(payload: SettingsPayload):
    # Merge statt Überschreiben: nur die tatsächlich gesendeten Felder ändern,
    # der Rest bleibt erhalten. Sonst setzt das Speichern eines Teilbereichs
    # (z. B. Farm-Einstellungen) die anderen (Preise, Fehlerstrategie,
    # Betriebszeiten) auf Default zurück.
    # Streng: Bei kaputter Datei mischte das Speichern die Eingabe bis v1.1.47 in die
    # Vorgaben und schrieb das zurück; alle anderen Einstellungen waren weg.
    current = {**_DEFAULT_SETTINGS, **_read_checked(SETTINGS_PATH, {})}
    sent = payload.model_dump(exclude_unset=True)
    bad = sorted(k for k, v in (sent.get("error_strategy") or {}).items()
                 if v == "defer" and k not in farm_settings.DEFERRABLE)
    if bad:
        raise HTTPException(400, "„Zurückstellen“ gibt es nur für Filament passt nicht und "
                                 f"Regal voll, nicht für: {', '.join(bad)}")
    problems = farm_settings.problems(sent, current)
    if problems:
        raise HTTPException(422, "Nicht gespeichert: " + "; ".join(problems))
    current.update(sent)
    _write_config(SETTINGS_PATH, current)
    return {"success": True}

@router.get("/queue")
async def get_queue(response: Response):
    """Die eine Warteschlange (mit und ohne Lauf), ETag für PUT /queue."""
    _assert_queue_ok()
    response.headers["ETag"] = f'"{_queue_etag()}"'
    return _farm["jobs"]


@router.put("/queue")
async def save_queue(payload: QueuePayload, request: Request):
    """Ganze Liste ersetzen — nur noch mit If-Match auf den gelesenen Stand und nie
    während des Laufs. Bis v1.1.57 schrieb die Auto-Farm-Seite so alle 800 ms ihre
    Kopie zurück und löschte, was inzwischen anderswo eingereiht war. Eine ältere
    Seite im Browser-Cache schickt kein If-Match und bekommt 409."""
    _assert_queue_ok()
    if _farm["running"]:
        raise HTTPException(409, "Farm läuft — die Warteschlange ändern nur noch einzelne Aktionen")
    if (request.headers.get("if-match") or "").strip('"') != _queue_etag():
        raise HTTPException(409, "Warteschlange inzwischen geändert — Seite neu laden")
    jobs = [farm_queue.normalize_job(j) for j in payload.jobs if isinstance(j, dict)]
    _farm["jobs"], _farm["_queue_next_id"] = farm_queue.with_ids(
        jobs, farm_queue.next_id(_farm["jobs"], _farm.get("_queue_next_id")))
    _jobs_changed()
    return _queue_reply()


@router.post("/homing_file/setup")
async def setup_homing_file():
    """Generate the homing .3mf and store it in /app/db/ (not visible in file library)."""
    data = _build_homing_3mf()
    with open(HOMING_3MF_PATH, "wb") as f:
        f.write(data)
    logger.info(f"[farm] Homing file created: {HOMING_3MF_PATH}")
    return {"success": True, "filename": "Printloom Homing.3mf"}


@router.get("/homing_file/info")
async def get_homing_file_info():
    configured = os.path.exists(HOMING_3MF_PATH)
    return {"configured": configured, "filename": "Printloom Homing.3mf" if configured else None}


@router.post("/clear_log")
async def clear_log():
    _farm["log"] = []
    _farm["log_en"] = []
    return {"success": True}


@router.get("/log/download")
async def download_log():
    """Download persisted log file as text."""
    from fastapi.responses import FileResponse, PlainTextResponse
    if not os.path.exists(LOG_PATH):
        return PlainTextResponse("Kein Log vorhanden.\n", media_type="text/plain")
    return FileResponse(LOG_PATH, filename="printloom_log.txt", media_type="text/plain")


@router.get("/file_filaments/{file_id}")
async def get_file_filaments(file_id: int, plate: Optional[int] = None):
    """Return the filament types and colors a print USES — immer aus der Datei
    gelesen (Material+Farbe), plattengenau bei Multi-Plate-.3mf."""
    db = SessionLocal()
    try:
        f = db.query(UploadedFile).filter(UploadedFile.id == file_id).first()
        if not f:
            raise HTTPException(404, "Datei nicht gefunden")
        if not os.path.exists(f.file_path):
            raise HTTPException(404, "Datei nicht auf Disk")
        types, colors = print_file.read_filament_info(f.file_path, f.file_type, plate)
        return {"filaments": [{"type": t, "color": c} for t, c in zip(types, colors)],
                "ams_map": ams_match.file_map(file_id)}
    finally:
        db.close()


class FileAmsPayload(BaseModel):
    ams_map: str = ""   # "gid,gid" je Datei-Filament; leer = wieder Auto


@router.put("/file_ams/{file_id}")
async def set_file_ams(file_id: int, payload: FileAmsPayload):
    """Pro Datei manuell gewählte AMS-Slots speichern (im Datei-Browser). Wird beim
    Druck verwendet; leer = wieder automatisches Matching (material-/farbgenau)."""
    ams_match.save_file_map(file_id, payload.ams_map)
    return {"success": True, "ams_map": ams_match.file_map(file_id)}


@router.get("/stats")
async def get_stats():
    s = _read_stats()
    if s.get("since"):
        s = {**s, "since": as_aware_iso(s["since"])}
    return s


@router.delete("/stats")
async def reset_stats():
    try:
        if os.path.exists(STATS_PATH):
            os.remove(STATS_PATH)
    except Exception:
        pass
    return {"success": True}


@router.get("/history")
async def get_history():
    """Per-file measured durations (avg of recent real runs) for the history-based
    ETA. Keyed by file id: { "<id>": {"avg_min": x, "n": k, "samples": [...]} }."""
    return _read_history()


@router.get("/timeline")
async def get_timeline(hours: int = 24):
    """Recent printer-utilization events for the usage timeline (default last 24h)."""
    events = storage.read_json(TIMELINE_PATH, [])
    # Beide Seiten mit Zone vergleichen: Bestand ist naiv (Serverzeit), neue Einträge
    # tragen einen Offset — naiv gegen aware wäre ein TypeError (HTTP 500).
    now = datetime.now().astimezone()
    cutoff = now - timedelta(hours=max(1, hours))
    recent = []
    for e in events:
        ts = as_aware(e.get("ts")) if isinstance(e, dict) else None
        if ts is not None and ts >= cutoff:
            recent.append({**e, "ts": ts.isoformat(timespec="seconds")})
    return {"events": recent, "now": now.isoformat(timespec="seconds"), "hours": hours}


@router.delete("/timeline")
async def reset_timeline():
    try:
        if os.path.exists(TIMELINE_PATH):
            os.remove(TIMELINE_PATH)
    except Exception:
        pass
    return {"success": True}


@router.get("/completed")
async def get_completed(limit: int = 500):
    """Historie abgeschlossener Druck-Jobs (neueste zuerst): Modell, Platte, Fach,
    Datum, Anfangs-/End-Uhrzeit, Dauer, Status (done/error/ejected)."""
    items = storage.read_json(COMPLETED_PATH, [])
    if not isinstance(items, list):
        items = []
    out = [{**it, "started_at": as_aware_iso(it.get("started_at")), "ended_at": as_aware_iso(it.get("ended_at"))}
           if isinstance(it, dict) else it
           for it in items[:max(1, min(limit, COMPLETED_MAX))]]
    return {"items": out, "total": len(items)}


@router.delete("/completed")
async def clear_completed():
    try:
        if os.path.exists(COMPLETED_PATH):
            os.remove(COMPLETED_PATH)
    except Exception:
        pass
    return {"success": True}
