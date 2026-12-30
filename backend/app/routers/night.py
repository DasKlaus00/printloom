"""Vorschau vor der Nacht und Bericht am Morgen (services/night_plan.py). Nur GET, liest nur.

Fachwahl und Spulenlage kommen aus dem Forecast der Farm, hier wird nichts davon nachgebaut."""
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.routers import autofarm, control, files
from app.services import farm_history, farm_settings, night_plan, rack_store, storage
from app.services.farm_queue import ACTIVE
from app.services.timestamps import as_aware

router = APIRouter()


def _meta(file_id, db: Session) -> dict:
    try:
        return files.get_quick_meta(file_id, db)
    except HTTPException:           # Datei fehlt: Druckdauer bleibt unbekannt
        return {}


def _gate():
    """Betriebszeiten der gespeicherten Einstellungen, None = aus."""
    settings = farm_settings.read()
    sched = settings.get("operating_schedule")
    if not settings.get("operating_hours_enabled"):
        return None
    if not (isinstance(sched, list) and len(sched) == 7 and all(isinstance(d, dict) for d in sched)):
        return None
    try:
        tz = ZoneInfo(settings["timezone"]) if settings.get("timezone") else None
    except (KeyError, ValueError):  # unbekannte Zone: Serverzeit, wie die Farm
        tz = None
    return lambda at: night_plan.gate_start(at, sched, tz)


def _preview(status: dict, db: Session) -> dict:
    jobs = list(status.get("jobs") or [])
    predicted = autofarm.get_forecast(order=None, spools=True)
    hist = farm_history.read()
    seconds = {j.get("id"): night_plan.job_seconds(j, _meta(j.get("fileId"), db), hist) for j in jobs}
    now = datetime.now(timezone.utc)
    out = night_plan.plan(jobs, predicted, seconds, now, _gate())
    # Ohne lesbare Regal-Daten gibt es keine Vorhersage, nicht etwa „alles gut“.
    out["available"] = bool(out["rows"]) or not any(j.get("status") in ("pending", *ACTIVE) for j in jobs)
    out["now"] = now.isoformat(timespec="seconds")
    # Ohne den Zustand versprach die Vorschau eine Uhrzeit, obwohl die Farm stand.
    out["farm"] = night_plan.farm_state(status, control.notaus_aktiv(db))
    return out


@router.get("/night-plan")
async def get_night_plan(db: Session = Depends(get_db)):
    status = await autofarm.get_status(light=True)
    return await run_in_threadpool(_preview, status, db)


def _report(status: dict, seen, db: Session) -> dict:
    # Entnommenes gilt schon als heraus, auch in der Rückgängig-Frist. booked() schreibt nicht.
    rack = rack_store.booked(storage.read_json(rack_store.SLOTS_PATH, {}) or {})
    return night_plan.report(storage.read_json(autofarm.COMPLETED_PATH, []), list(status.get("jobs") or []),
                             status, rack.get("slots"), seen, datetime.now(timezone.utc),
                             estop=control.notaus_aktiv(db))


@router.get("/night-report")
async def get_night_report(since: Optional[str] = Query(None, max_length=40), db: Session = Depends(get_db)):
    """`since`: Zeitpunkt des letzten Ansehens (ISO mit Zone)."""
    seen = as_aware(since)
    if since and seen is None:
        raise HTTPException(422, "Zeitpunkt nicht lesbar")
    status = await autofarm.get_status(light=True)
    return await run_in_threadpool(_report, status, seen, db)
