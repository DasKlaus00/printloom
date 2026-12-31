"""Druckbett-Prüfung (KI-Zugriff): Bett ansehen lassen und als frei bestätigen.

Ein Mensch legt Prüfhöhe und Referenzbild fest (/photo, /reference). Eine KI prüft (/check)
und bestätigt (/confirm), wenn der Nutzer ihr den Bereich „bed“ freigegeben hat; ab Werk
ist er gesperrt (mcp_access.OPT_IN).

Bestätigt wird „eine leere Platte liegt im Drucker“, nicht „Bett leer“: Das hieße für die
Farm, dass keine Platte liegt, und der Arm legte die nächste darauf.
"""
from __future__ import annotations

import asyncio
import logging
import secrets
import time
from contextlib import contextmanager
from functools import partial
from types import SimpleNamespace
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.models import Device
from app.routers import autofarm, printer
from app.services import (appsettings, bambu_manager, bed_check, camera, device_settings,
                          mcp_access, printer_guard)
from app.services.credentials import scrub

router = APIRouter()
logger = logging.getLogger("printloom.bed_check")

CHECK_TTL_S = 120
SETTLE_S = 4.0                   # Licht an, Bild scharf, Verzug des Kamerastroms
_checks: dict = {}               # Prüf-ID → {"until", "stamp", "image", …}
_moving_until = 0.0              # so lange kann der zuletzt gesendete Schritt noch fahren
_photo: Optional[dict] = None    # letztes Foto eines Menschen, das er als Referenz speichern kann


# ── Sperren ──────────────────────────────────────────────────────────────────

def _only_ai() -> None:
    if not mcp_access.is_acting():
        raise HTTPException(403, "Nur für KI-Programme. In Printloom das Druckbett auf der Seite Auto Farm bestätigen")
    if not mcp_access.allows(mcp_access.rights(), "bed", "write"):
        raise HTTPException(403, "Die KI darf das Druckbett nicht freigeben (Printloom: KI-Zugriff)")


def _only_human() -> None:
    if mcp_access.is_acting():
        raise HTTPException(403, "Prüfhöhe und Referenzbild legt nur ein Mensch fest")


async def _device(db: Session):
    dev = (await autofarm.get_farm_printer()).get("device_id")
    d = db.query(Device).filter(Device.id == dev).first() if dev is not None else None
    if d is None or not bed_check.supported(d.model):
        raise HTTPException(409, "Die Druckbett-Prüfung gibt es nur für Bambu Lab X1, X1C und X1E")
    if appsettings.camera_disabled():
        raise HTTPException(503, appsettings.CAMERA_DISABLED_TEXT)
    if not printer._camera_enabled(db, d.id):
        raise HTTPException(503, printer.CAMERA_OFF_FOR_DEVICE)
    # Vom Session gelöst: Die Prüfung dauert, und die Freigabe vergleicht später noch damit.
    return SimpleNamespace(**{c.key: getattr(d, c.key) for c in Device.__table__.columns}), \
        device_settings.get(db, d.id)


def _status(device) -> dict:
    raw = bambu_manager.last_status(device)
    return raw if isinstance(raw, dict) and isinstance(raw.get("print"), dict) else {}


def _state(device) -> str:
    return str((_status(device).get("print") or {}).get("gcode_state") or "").upper()


def _stamp(device) -> tuple:
    """Alles, was sich zwischen Bild und Bestätigung nicht ändern darf."""
    p = _status(device).get("print") or {}
    farm = autofarm._farm
    return (*(repr(p.get(k)) for k in ("gcode_state", "subtask_name", "task_id", "subtask_id",
                                      "gcode_start_time", "print_error", "home_flag")),
            autofarm.bed_changes(), autofarm.hand_moves(), farm.get("bed"), repr(farm.get("arm")),
            bool(farm.get("running")), bool(farm.get("needs_home")), farm.get("paused_by"),
            farm.get("error_class"), autofarm._notaus_aktiv(),
            mcp_access.allows(mcp_access.rights(), "bed", "write"))


def _assert_still(device, before: Optional[tuple] = None) -> None:
    """Vor jedem Schritt, ohne await: Notaus, Druckstart am Display, entzogenes Recht. Mit
    `before` auch alles, worauf die Fahrt beruht (letzter Druck, Referenz, Buchung)."""
    if autofarm._notaus_aktiv():
        from app.routers.control import NOTAUS_AKTIV
        raise HTTPException(409, NOTAUS_AKTIV)
    if _state(device) not in bed_check.STATES:
        raise HTTPException(409, "Der Drucker ist nicht mehr frei — Prüfung abgebrochen")
    if not bambu_manager.steady(device):
        raise HTTPException(409, "Verbindung zum Drucker unterbrochen — Prüfung abgebrochen")
    mcp_access.check_acting()
    if before is not None and _stamp(device) != before:
        raise HTTPException(409, "Während der Prüfung hat sich etwas geändert — neu prüfen")


async def _assert_live(device) -> None:
    """Zustand aus einem eben geholten Vollreport. Ein Teil-Telegramm nach dem Verbinden macht
    den Cache nur scheinbar frisch: Er zeigt dann noch den Druck von vor dem Abriss."""
    fresh = await asyncio.get_running_loop().run_in_executor(
        bambu_manager.executor, bambu_manager.fresh_report, device)
    state = _state(device) if fresh else None
    if state not in bed_check.STATES:
        raise HTTPException(409, printer_guard.busy_reason(state) or
                            f"Drucker meldet {state} — das Druckbett nur im Leerlauf oder nach fertigem Druck prüfen")


@contextmanager
def _occupied():
    """Solange belegt: keine Farm, kein Stresstest, keine Handfahrt, kein Direktdruck. Bricht
    die Prüfung mitten in einem Schritt ab, bis das Bett sicher steht."""
    autofarm._farm["_bed_check"] = True
    try:
        yield
    finally:
        if _moving_until > time.monotonic():
            autofarm._farm["_bed_check"] = _moving_until
        else:
            autofarm._farm.pop("_bed_check", None)


async def _assert_free(db: Session, device, ai: bool) -> None:
    """Alle Sperren. Nach dem letzten await folgt nur noch Prüfen, dann belegt der Aufrufer."""
    (autofarm.refuse_ai_bed if ai else autofarm.assert_arm_clear)()
    await printer._assert_printer_may_move(db, device)
    await _assert_live(device)
    await autofarm._assert_arm_idle_for_start(strict=True)
    await autofarm.assert_arm_not_foreign()
    # Auch eine Farm, die gerade einen anderen Drucker fährt: Der Arm ist dann unterwegs.
    grund = autofarm.motion_owner(include_paused=True)
    if grund:
        raise HTTPException(409, grund)
    if printer._direct_until.get(device.id, 0.0) > time.monotonic():
        raise HTTPException(409, "An diesen Drucker wird gerade eine Datei gesendet — einen Moment warten")
    if printer.moved_recently(device.id):
        raise HTTPException(409, "Der Drucker wurde eben bewegt oder kalibriert — zwei Minuten warten")
    (autofarm.refuse_ai_bed if ai else autofarm.assert_arm_clear)()
    _assert_still(device)


# ── Fahrt und Bild ───────────────────────────────────────────────────────────

async def _drive(device, steps: list, before: tuple) -> None:
    global _moving_until
    loop = asyncio.get_running_loop()
    for gcode, wait_s in steps:
        await autofarm.assert_arm_not_foreign()
        _assert_still(device, before)
        logger.info("Bed check move: " + gcode.replace("\n", " | "))
        # 5 s für die Quittung: Auch ohne sie kann der Befehl angekommen sein.
        _moving_until = time.monotonic() + 5.0 + wait_s
        if not await loop.run_in_executor(bambu_manager.executor, partial(
                bambu_manager.send_gcode, device, gcode, reconnect=False)):
            raise HTTPException(502, "Der Drucker hat die Bettfahrt nicht angenommen — Prüfung abgebrochen")
        await asyncio.sleep(wait_s)
        _moving_until = 0.0
    await _assert_live(device)
    _assert_still(device, before)


async def _picture(device, settings: dict) -> bytes:
    loop = asyncio.get_running_loop()
    if not await loop.run_in_executor(bambu_manager.executor, bambu_manager.set_chamber_light, device, True):
        raise HTTPException(502, "Das Licht im Drucker ließ sich nicht einschalten — kein verlässliches Bild")
    await asyncio.sleep(SETTLE_S)
    try:
        img = await loop.run_in_executor(camera.executor, lambda: camera.single_frame(device, settings, fresh=True))
    except Exception as e:
        raise HTTPException(502, f"Kamera nicht erreichbar: {scrub(e)}")
    if not img or not img.startswith(b"\xff\xd8\xff"):
        raise HTTPException(502, "Kein Kamerabild empfangen")
    return img


def _save(device, img: bytes) -> str:
    try:
        return bed_check.save_image(device.id, img)
    except OSError as e:
        raise HTTPException(507, f"Bild konnte nicht gespeichert werden ({type(e).__name__})")


def forget() -> None:
    """Zugang oder Rechte geändert: Offene Prüfung und Freigabe enden und leben nicht wieder auf."""
    _checks.clear()
    autofarm._farm.pop("_bed_release", None)


# ── KI: prüfen und bestätigen ────────────────────────────────────────────────

def _planned(device, ref: Optional[dict]) -> tuple:
    """→ (Schritte oder None, Grund ohne Fahrt)."""
    max_z = bed_check.last_height(autofarm._farm.get("bed_print"), device.id, _status(device))
    if ref is None or ref.get("device_id") != device.id:
        steps, grund = bed_check.plan(bed_check.SIM_HEIGHT_MM, max_z)
        logger.info("Bed check, simulation only: " + (grund or "; ".join(
            g.replace("\n", " | ") for g, _ in steps)))
        return None, "Prüfhöhe und Referenzbild sind noch nicht festgelegt (Printloom: KI-Zugriff) — die Fahrt wurde nur berechnet"
    if not bed_check.homed(_status(device)):
        return None, "Der Drucker ist nicht referenziert, die Betthöhe ist unbekannt — das Bett bleibt stehen"
    return bed_check.plan(ref["height_mm"], max_z)


@router.post("/check")
async def check_bed(db: Session = Depends(get_db)):
    _only_ai()
    device, settings = await _device(db)
    with autofarm._exclusive_start():
        await _assert_free(db, device, ai=True)
        with _occupied():
            ref = bed_check.reference()
            before = _stamp(device)          # die Grundlage der Fahrt, ab hier darf sich nichts ändern
            steps, grund = _planned(device, ref)
            autofarm._log("🔍 KI prüft das Druckbett" + ("" if steps else f" (ohne Fahrt: {grund})"),
                          en="🔍 AI checks the print bed" + ("" if steps else " (bed is not moved)"))
            if steps:
                await _drive(device, steps, before)
            img = await _picture(device, settings)
            await _assert_live(device)
            _assert_still(device, before)
            name = _save(device, img)
            out = {"moved": bool(steps), "image": name, "reference": None, "check_id": None, "reason": grund}
            if steps:
                check_id = secrets.token_urlsafe(16)
                _checks.clear()                  # nur die letzte Prüfung zählt
                _checks[check_id] = {"until": time.monotonic() + CHECK_TTL_S, "stamp": before, "image": name,
                                     "reference": ref["image"], "height_mm": ref["height_mm"], "device": device}
                out.update(reference=ref["image"], check_id=check_id, expires_in_seconds=CHECK_TTL_S)
            return out


class ConfirmBody(BaseModel):
    check_id: str
    whole_plate_visible: bool
    plate_in_place: bool
    plate_is_empty: bool


@router.post("/confirm")
async def confirm_bed(body: ConfirmBody, db: Session = Depends(get_db)):
    _only_ai()
    check = _checks.pop(body.check_id, None)      # sofort weg: eine Prüfung, eine Bestätigung
    if check is None or check["until"] < time.monotonic():
        raise HTTPException(409, "Prüf-ID unbekannt, benutzt oder älter als 2 Minuten — neu prüfen")
    if not (body.whole_plate_visible and body.plate_in_place and body.plate_is_empty):
        raise HTTPException(409, "Nicht bestätigt: Nur wenn die ganze Platte sichtbar, richtig eingelegt und "
                                 "eindeutig leer ist. Der Nutzer muss nachsehen")
    device = check["device"]
    if (await _device(db))[0].id != device.id:
        raise HTTPException(409, "Die Farm nutzt inzwischen einen anderen Drucker — neu prüfen")
    with autofarm._exclusive_start():
        await _assert_free(db, device, ai=True)
        # Ab hier kein await mehr.
        if check["until"] < time.monotonic():
            raise HTTPException(409, "Prüf-ID älter als 2 Minuten — neu prüfen")
        if _stamp(device) != check["stamp"]:
            raise HTTPException(409, "Seit dem Bild hat sich der Zustand geändert — neu prüfen")
        try:
            bed_check.add_log({"by": "ai", "text": "von KI bestätigt", "image": check["image"],
                               "reference": check["reference"], "height_mm": check["height_mm"]})
        except OSError as e:
            raise HTTPException(507, f"Protokoll konnte nicht gespeichert werden ({type(e).__name__}) — nicht bestätigt")
        try:
            autofarm.confirm_plate_by_ai(device.id, lambda: _stamp(device))
        except HTTPException:
            try:
                bed_check.drop_log(check["image"])        # nichts bestätigt, also kein Eintrag
            except OSError as e:
                logger.error(f"Bed check log entry of a failed confirmation stays: {type(e).__name__}")
            raise
    return {"success": True, "bed": "plate", "valid_minutes": autofarm.AI_BED_RELEASE_S // 60}


# ── Mensch: Prüfhöhe und Referenzbild ────────────────────────────────────────

def _public() -> dict:
    ref = bed_check.reference()
    return {"reference": ref, "log": bed_check.log_entries(),
            "min_height_mm": bed_check.MIN_HEIGHT_MM, "max_height_mm": bed_check.BED_DOWN_MM}


@router.get("")
def get_bed_check():
    return _public()


class PhotoBody(BaseModel):
    height_mm: int
    plate_is_empty: bool         # steht so an der Taste; einen Druck vom Display kennt Printloom nicht


@router.post("/photo")
async def take_photo(body: PhotoBody, db: Session = Depends(get_db)):
    """Bett auf eine Höhe fahren und fotografieren. Der Nutzer steht davor und bestätigt
    durch Halten der Taste, dass nur die leere Platte liegt."""
    global _photo
    _only_human()
    device, settings = await _device(db)
    if (autofarm._farm.get("bed") or "empty") not in ("empty", "plate"):
        raise HTTPException(409, "Laut Printloom liegt noch ein Druck auf dem Bett — erst entnehmen und bestätigen")
    if not body.plate_is_empty:
        raise HTTPException(400, "Nur mit leerer Platte im Drucker")
    steps, grund = bed_check.plan(body.height_mm, 0.0)
    if grund:
        raise HTTPException(400, grund)
    bed_check.load()                 # unlesbare Ablage vor der Fahrt melden, nicht danach
    with autofarm._exclusive_start():
        await _assert_free(db, device, ai=False)
        if not bed_check.homed(_status(device)):
            raise HTTPException(409, "Der Drucker ist nicht referenziert — erst am Drucker referenzieren (Home)")
        with _occupied():
            _checks.clear()
            await _drive(device, steps, _stamp(device))
            name = _save(device, await _picture(device, settings))
            _photo = {"image": name, "height_mm": body.height_mm, "device_id": device.id}
    return _photo


class ReferenceBody(BaseModel):
    image: str


@router.post("/reference")
def save_reference(body: ReferenceBody):
    """Das eben aufgenommene Foto als Referenz speichern; seine Höhe wird die Prüfhöhe."""
    _only_human()
    if not _photo or _photo["image"] != body.image:
        raise HTTPException(409, "Dieses Foto ist nicht mehr das letzte — neu aufnehmen")
    try:
        bed_check.set_reference(**_photo)
    except OSError as e:
        raise HTTPException(507, f"Referenz konnte nicht gespeichert werden ({type(e).__name__})")
    _checks.clear()
    return _public()


@router.get("/image/{name}")
def get_image(name: str):
    f = bed_check.image_dir() / name if bed_check.IMAGE_NAME.fullmatch(name) else None
    if f is None or not f.is_file():
        raise HTTPException(404, "Bild nicht gefunden")
    return FileResponse(str(f), media_type="image/jpeg", headers={"Cache-Control": "no-store"})
