"""Trockenlauf Kompakt-Regal: /api/autofarm/dry-run/start|next|stop|status.

Nicht zu verwechseln mit POST /api/autofarm/dry-run (Sequenz-Probe, sendet nichts).
Hier fährt der Arm: Schritt für Schritt, mit halbem Tempo. Ablauf und Zustand
stehen in services/compact_dry_run.py.

Vor JEDER Bewegung wird alles neu geprüft, nicht nur beim Start. Gebucht wird erst
nach gelungener Fahrt; während der Fahrt gilt der Greifer als unbekannt, damit auch
ein Neustart mittendrin nichts Falsches behauptet.
"""
import asyncio
import logging
from typing import Optional

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StrictInt

from app.models.models import Device, PrinterType
from app.routers import autofarm, control
from app.services import arm_owner
from app.services import (compact_dry_run as dry, geometry_check, printer_guard, printer_link,
                          rack_logic, rack_store, start_checks, storage)
from app.services import ottoeject_motion as motion
from app.services.compact_dry_run import reason

router = APIRouter()
logger = logging.getLogger(__name__)

LOCK_NOTE = "Trockenlauf: Ablegen abgebrochen — Fach nachsehen"
PLATE_NOTE = "Trockenlauf: leere Platte liegt hier — bitte herausnehmen"


class StartBody(BaseModel):
    device_id: Optional[int] = None


class NextBody(BaseModel):
    step: StrictInt


def _status() -> dict:
    """Stand des Laufs. Ist die Platte aus dem Zielfach genommen (oder das Fach anders
    belegt), verschwindet der Hinweis und kommt nicht wieder. Ist das Regal nicht
    lesbar, bleibt er stehen."""
    run = dry.peek()
    if run is not None and run.state == "done" and not run.cleaned and rack_store.exists():
        try:
            # Nur lesen: rack_store.load() würde dabei migrieren und speichern.
            data = storage.read_json_checked(rack_store.SLOTS_PATH, None)
            rack_store.release_expired(data)        # „Entnommen“, noch nicht zurückgespeichert
            slot = (data.get("slots") or {}).get(run.target) or {}
        except storage.BrokenFile as e:
            logger.warning(f"Dry run: rack not readable: {e}")
        else:
            run.cleaned = not (slot.get("note") == PLATE_NOTE
                               or slot.get("status") == "free" and slot.get("empty_plate"))
    return dry.status()


def _refused(title: str, reasons: list, code: int = 409) -> HTTPException:
    return HTTPException(code, detail={"detail": title, "reasons": reasons,
                                       "status": _status()})


def _device(device_id: Optional[int]):
    """Der Drucker, vor den gefahren wird (ohne Angabe der der Farm), von der Sitzung
    gelöst."""
    db = autofarm.SessionLocal()
    try:
        if device_id is None:
            device = autofarm.farm_device(db)
        else:
            device = db.query(Device).filter(
                Device.id == device_id,
                Device.device_type.in_(printer_link.FARM_PRINTER_TYPES)).first()
        if device is None or device.device_type not in printer_link.FARM_PRINTER_TYPES:
            return None
        _ = (device.id, device.name, device.serial_number, device.ip_address,
             device.access_code, device.device_type)
        db.expunge(device)
        return device
    finally:
        db.close()


def _klipper_url() -> Optional[str]:
    db = autofarm.SessionLocal()
    try:
        k = db.query(Device).filter(Device.device_type == PrinterType.KLIPPER).first()
        return f"http://{k.ip_address}:{k.port}" if k else None
    finally:
        db.close()


async def _klipper_state(url: str) -> Optional[str]:
    """`state` aus /printer/info, None = nicht erreichbar oder unlesbar."""
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{url}/printer/info")
        if r.status_code != 200:
            return None
        return (r.json().get("result") or {}).get("state")
    except (httpx.HTTPError, ValueError, AttributeError) as e:
        logger.info(f"Dry run: Klipper state not readable: {e}")
        return None


def _printer_count() -> int:
    db = autofarm.SessionLocal()
    try:
        return db.query(Device).filter(
            Device.device_type.in_(printer_link.FARM_PRINTER_TYPES)).count()
    finally:
        db.close()


def _block_for(geom: dict, device) -> tuple:
    """→ (Block-ID, Gründe). Der Rückfall „erster Block" gilt nur, solange kein Block
    einem Gerät zugeordnet ist (wie beim Farm-Start)."""
    blocks = motion.printer_list(geom)
    own = autofarm._farm_printer_of(blocks, device.id)
    if own is None and _printer_count() > 1 and all(b.get("device_id") is None for b in blocks):
        # Der erste Block könnte zu dem anderen Drucker gehören.
        return blocks[0]["id"], [reason(
            "printer_unassigned", "Mehrere Drucker eingerichtet, aber keinem Positionen "
                                  "zugeordnet — im Drucker-Tab beim Block den Drucker wählen.")]
    if printer_link.is_moonraker(device):
        probleme = autofarm.moon_start_problems(geom, own, [], device.id)
        return own or blocks[0]["id"], [reason("printer_positions", p) for p in probleme]
    if own is None and any(b.get("device_id") is not None for b in blocks):
        return blocks[0]["id"], [reason(
            "printer_positions", "Für diesen Drucker sind im Drucker-Tab noch keine "
                                 "Positionen hinterlegt.")]
    return own or blocks[0]["id"], []


def _scripts(geom: dict, source: str, target: str, block_id: str) -> tuple:
    """G-code aller drei Schritte mit Achsprüfung → ({op: script}, Gründe). Immer alle:
    Sonst fiele ein unmögliches Ablegen erst mit der Platte im Greifer auf."""
    scripts, reasons = {}, []
    src = [int(x) for x in source.split("-")]
    dst = [int(x) for x in target.split("-")]
    calls = {"grab": {"rack": src[0], "slot": src[1]},
             "move_to_printer": {"printer": block_id},
             "store": {"rack": dst[0], "slot": dst[1]}}
    for op, args in calls.items():
        try:
            scripts[op] = motion.build_op(geom, op, **args)
        except geometry_check.GeometryError as e:
            reasons += e.problems
        except ValueError as e:
            reasons.append(reason("motion", str(e)))
    return scripts, reasons


async def _check(run: Optional[dry.Run], device_id: Optional[int]) -> tuple:
    """Alle Voraussetzungen der nächsten Bewegung → (Gründe, Kontext). `run=None`
    beim Start."""
    reasons, ctx = [], {}
    step = run.done + 1 if run else 1
    if not rack_store.exists():
        return [reason("rack_missing", "Regal nicht eingerichtet (Setup-Assistent)")], ctx
    if not rack_logic.any_compact(rack_store.load()):
        return [reason("not_compact", "Den Trockenlauf gibt es nur für das Kompakt-Regal")], ctx

    # 1. Geräteabfragen. Währenddessen kann sich alles ändern (Notaus, Greifer,
    # Positionen, Regal), deshalb wird lokal erst danach geprüft.
    url = _klipper_url()
    state, manual = None, None
    if url:
        state = await _klipper_state(url)
        if state == "ready":
            try:
                await autofarm._assert_arm_idle_for_start()     # Handfahrt läuft noch
            except HTTPException as e:
                manual = str(e.detail)
    asked = _device(run.device_id if run else device_id)
    zustand = None
    if asked is not None:
        loop = asyncio.get_running_loop()
        zustand = await loop.run_in_executor(printer_link.executor, printer_guard.live_state, asked)

    foreign = None
    if url:
        try:
            await arm_owner.require(url)
        except arm_owner.ArmUnreachable:
            pass                          # „antwortet nicht“ nennt schon der Klipper-Zustand
        except arm_owner.ArmRefused as e:
            foreign = str(e)

    # 2. Ab hier kein await mehr bis zur Fahrt.
    if not rack_logic.any_compact(rack_store.load()):
        return [reason("not_compact", "Den Trockenlauf gibt es nur für das Kompakt-Regal")], ctx
    if autofarm._notaus_aktiv():
        reasons.append(reason("emergency_stop", control.NOTAUS_AKTIV))
    if autofarm._farm.get("arm_check"):
        foreign = arm_owner.UNCHECKED
    if foreign:
        reasons.append(reason("arm_foreign", foreign))
    wartung = autofarm.maintenance_reason()
    if wartung:
        reasons.append(reason("maintenance", "{0} — bitte warten", [wartung]))
    if autofarm._farm.get("running"):
        reasons.append(reason("farm_running", "Auto Farm läuft — erst stoppen"))
    task = autofarm._stress_task
    if autofarm._stress.get("running") or (task is not None and not task.done()):
        reasons.append(reason("stress_running", "Stresstest läuft — erst stoppen"))
    if autofarm._arm_lock.locked():
        reasons.append(reason("arm_busy", "OTTOeject fährt gerade ({0})",
                              [autofarm._arm_holder or "?"]))
    if not url:
        reasons.append(reason("klipper_missing", "Klipper / OTTOeject nicht konfiguriert"))
    elif state is None:
        reasons.append(reason("klipper_unreachable", "OTTOeject nicht erreichbar"))
    elif state != "ready":
        reasons.append(reason("klipper_not_ready",
                              "Klipper am OTTOeject ist nicht bereit (Zustand: {0})", [state]))
    elif manual:
        reasons.append(reason("manual_move", manual))

    arm = autofarm._farm.get("arm") or {}
    if step == 1:
        if arm.get("holding", "none") == "none" and autofarm._hand_plate_on_magnet():
            reasons.append(reason("gripper_by_hand", autofarm.GRIPPER_BY_HAND))
        elif arm.get("holding", "none") != "none":
            reasons.append(reason("gripper_not_empty", "Der Greifer ist nicht sicher leer — "
                                                       "nachsehen und im Hinweis bestätigen"))
    else:
        if arm.get("holding") != "empty" or arm.get("from") != run.source:
            reasons.append(reason(
                "gripper_changed", "Laut Printloom hält der Greifer nicht mehr die leere Platte "
                                   "aus Fach {0} — Trockenlauf beenden und nachsehen", [run.source]))
        if autofarm._farm.get("needs_home"):
            reasons.append(reason(
                "position_unknown", "Die Position des OTTOeject ist unbekannt, und mit Platte im "
                                    "Greifer wird nicht referenziert — Trockenlauf beenden und "
                                    "nachsehen"))

    geom = autofarm._load_farm_geometry()
    if motion.gripper_motion(geom) != "magnet":
        reasons.append(reason("needs_magnet", motion.COMPACT_NEEDS_MAGNET))
    if not geometry_check.limits_known(geometry_check.limits_from(geom)):
        reasons.append(reason("limits_unknown", "Achsgrenzen unbekannt — im Setup-Assistenten "
                                                "„Grenzen vom Gerät holen“"))

    device = _device(run.device_id if run else device_id)
    block_id = None
    if device is None or asked is None:
        reasons.append(reason("printer_missing", "Kein Drucker eingerichtet"))
    else:
        block_id, probleme = _block_for(geom, device)
        reasons += probleme
        if run and block_id != run.block_id:
            reasons.append(reason("plan_changed", "Der Regal-Bestand oder die Positionen haben "
                                                  "sich geändert — Trockenlauf beenden und neu "
                                                  "starten"))
        if device.id != asked.id:      # gefragt wurde ein anderer Drucker
            reasons.append(reason("plan_changed", "Der Regal-Bestand oder die Positionen haben "
                                                  "sich geändert — Trockenlauf beenden und neu "
                                                  "starten"))
        belegt = printer_guard.busy_reason(zustand)
        if belegt:
            reasons.append(reason("printer_not_free", belegt))

    data = autofarm._planned(rack_store.load())      # wie die Farm, samt Hub und Millimetern
    if step == 1:
        source, target = dry.plan_slots(data)
    else:
        source, target = dry.plan_slots(data, run.source)
    if motion.compact_entry(geom) is None and (target is None or rack_logic.is_compact(
            rack_logic.rack_cfg(data, int(target.split("-")[0])))):
        reasons.append(reason("entry_missing", motion.COMPACT_ENTRY_MISSING))
    reasons += [reason("rack_not_ready", p) for p in start_checks.rack_problems(geom, data)]
    if source is None:
        reasons.append(reason("no_plate", "Keine leere Platte im Regal markiert"))
    elif target is None:
        reasons.append(reason("no_target", "Kein freies Fach für die Platte"))
    if target:
        rack, fach = target.split("-")
        text = start_checks.store_problem(geom, data, "store", rack, fach)
        if text == start_checks.STORE_LIFT.format(rack):
            reasons.append(reason("rack_not_ready", start_checks.STORE_LIFT, [int(rack)]))
        elif text:
            reasons.append(reason("rack_not_ready", text))
    if run and (source, target) != (run.source, run.target):
        reasons.append(reason("plan_changed", "Der Regal-Bestand oder die Positionen haben sich "
                                              "geändert — Trockenlauf beenden und neu starten"))

    if source and target and block_id is not None:
        scripts, probleme = _scripts(geom, source, target, block_id)
        reasons += probleme
        ctx["scripts"] = scripts
    ctx.update({"geom": geom, "device": device, "block_id": block_id,
                "source": source, "target": target})
    # Ein Grund nur einmal (z. B. Einlege-Punkt aus Prüfung und Bewegungsbau).
    unique = {}
    for r in reasons:
        unique.setdefault(r["message"], r)
    return list(unique.values()), ctx


def _on_end(run: dry.Run) -> None:
    """Ende mit Platte am Arm: Hinweis stehen lassen und den Handgriff anbieten."""
    holding = (autofarm._farm.get("arm") or {}).get("holding", "none")
    if holding != "none":
        if holding == "empty":
            autofarm._offer_gripper_help()
        if not autofarm._farm.get("error_class"):
            # Unbekannter Inhalt, oder Position unbekannt (dann ohne Zurücklegen).
            autofarm._halt("gripper_full" if holding == "empty" else "gripper_unknown")
        autofarm._farm["recovery"] = autofarm._load_recovery()
    autofarm._log(f"🧪 Trockenlauf beendet ({run.state})", en=f"🧪 Dry run ended ({run.state})")


@router.post("/dry-run/start")
async def start(body: Optional[StartBody] = None):
    body = body or StartBody()
    # Dieselbe Sperre wie Farm- und Stresstest-Start: Nur einer prüft und beginnt.
    with autofarm._exclusive_start():
        reasons, ctx = await _check(None, body.device_id)
        if reasons:
            raise _refused("Trockenlauf nicht möglich", reasons)
        block = motion.printer_block(ctx["geom"], ctx["block_id"])
        dry.start(ctx["source"], ctx["target"], ctx["device"].id, ctx["block_id"],
                  block["name"], _on_end)
        autofarm._clear_error()    # sonst bliebe die Klasse eines früheren Laufs stehen
    autofarm._log(f"🧪 Trockenlauf bereit: Fach {ctx['source']} → Drucker → Fach {ctx['target']}",
                  en=f"🧪 Dry run ready: slot {ctx['source']} → printer → slot {ctx['target']}")
    return _status()


def _lock_target(slot: str) -> dict:
    """Zielfach vor dem Ablegen sperren: Bleibt die Fahrt hängen oder startet die App
    neu, gilt es nie als frei. → vorheriger Eintrag."""
    with rack_store.edit() as data:
        before = dict(data["slots"][slot])
        data["slots"][slot].update({"status": "locked", "note": LOCK_NOTE})
    return before


def _restore_slot(slot: str, entry: dict) -> None:
    with rack_store.edit() as data:
        data["slots"][slot] = entry


def _book(run: dry.Run, op: str, before: dict, target_before: Optional[dict]) -> None:
    """Nach gelungener Fahrt. Erst das Regal, dann der Greifer: Scheitert das
    Schreiben, bleibt der Greifer „unbekannt"."""
    if op == "grab":
        with rack_store.edit() as data:
            data["slots"][run.source]["empty_plate"] = False
        autofarm._set_arm("empty", run.source)
    elif op == "move_to_printer":
        autofarm._set_arm(before.get("holding", "empty"), run.source)
    else:
        with rack_store.edit() as data:
            # Unter einem Magazin oder in einem Regal nur für Drucke gibt es keine Marke für
            # leere Platten: Dort gilt das Fach als belegt, bis jemand sie herausnimmt.
            rack = int(run.target.split("-")[0])
            keeps = rack_logic.holds_empty_plates(data, rack) \
                and not rack_logic.magazine_slot_of(rack_logic.rack_cfg(data, rack))
            data["slots"][run.target] = {**target_before, "status": "free" if keeps else "done",
                                         "empty_plate": keeps, "note": "" if keeps else PLATE_NOTE,
                                         "file_id": None, "file_name": None,
                                         "object_height_mm": None}
        autofarm._set_arm("none")


async def _restore_speed(normal: str) -> None:
    """Nach einer gescheiterten Fahrt das normale Tempo setzen (keine Bewegung). Klappt
    es nicht, setzt jede Printloom-Bewegung ihr Tempo selbst."""
    url = _klipper_url()
    if not url:
        return
    try:
        await control._fire_moonraker_script(f"{url}/printer/gcode/script", normal)
    except HTTPException as e:
        logger.warning(f"Dry run: normal speed not restored: {e.detail}")


def _must_home(error: Exception) -> bool:
    return isinstance(error, autofarm._NotHomed) or "must home axis first" in str(error).lower()


async def _move(script: str) -> None:
    """Eine Fahrt: nie selbst referenzieren, doppeltes Zeitlimit bei halbem Tempo."""
    await autofarm._do_macro(script, _recover=False, _home=False, _time_factor=2)


async def _home(run: dry.Run, normal: str) -> None:
    """Referenzfahrt als eigene Fahrt (nur vor dem Greifen, Greifer leer). Wurde
    währenddessen gestoppt, wird nicht mehr gegriffen."""
    await _move(dry.half_speed(f"{normal}\nOTTOEJECT_HOME", normal))
    if run.requested:
        dry.release(run)
        raise _refused("Trockenlauf beendet", [run.end_reason])


async def _drive(run: dry.Run, ctx: dict) -> None:
    """Die Fahrt des nächsten Schritts samt Buchung."""
    op = dry.OPS[run.done]
    normal = motion.speed_line(ctx["geom"])
    script = dry.half_speed(ctx["scripts"][op], normal)
    before = dict(autofarm._farm.get("arm") or {})
    target_before = None
    run.state = "moving"

    def undo() -> None:
        """Es hat sich nichts bewegt: Greifer und Zielfach wie vorher."""
        autofarm._set_arm(before.get("holding", "none"), before.get("from", ""))
        if target_before is not None:
            _restore_slot(run.target, target_before)

    try:
        if op == "grab" and autofarm._farm.get("needs_home"):
            await _home(run, normal)
        target_before = _lock_target(run.target) if op == "store" else None
        autofarm._set_arm("unknown", run.source)
        try:
            await _move(script)
        except RuntimeError as e:
            if op != "grab" or not _must_home(e):
                raise
            # Motoren nach Leerlauf aus: referenzieren und genau einmal neu greifen.
            undo()
            await _home(run, normal)
            autofarm._set_arm("unknown", run.source)
            await _move(script)
        _book(run, op, before, target_before)
    except asyncio.CancelledError:
        autofarm.mark_position_unknown("Trockenlauf")
        dry.end(run, "failed", reason("cancelled", "Die Bewegung wurde abgebrochen — Greifer und "
                                                   "Fächer nachsehen"))
        raise
    except HTTPException:
        raise
    except Exception as e:
        if isinstance(e, RuntimeError) and str(e) == "Gestoppt":
            # Notaus-Sperre vor dem Senden: Nichts hat sich bewegt.
            undo()
            why = reason("emergency_stop", control.NOTAUS_AKTIV)
            dry.end(run, "aborted", why)
            raise _refused("Trockenlauf abgebrochen", [why])
        if isinstance(e, arm_owner.ArmRefused):
            # Vor dem Senden abgelehnt: Nichts hat sich bewegt.
            undo()
            why = reason("arm_foreign", str(e))
            dry.end(run, "aborted", why)
            raise _refused("Trockenlauf abgebrochen", [why])
        logger.warning(f"Dry run step {run.done + 1} failed: {e}")
        autofarm.mark_position_unknown("Trockenlauf")
        if _must_home(e):
            undo()
            why = reason("not_homed", "Der OTTOeject war nicht referenziert — es hat sich nichts "
                                      "bewegt. Trockenlauf beendet, Greifer nachsehen")
            await _restore_speed(normal)
            dry.end(run, "aborted", why)
            raise _refused("Trockenlauf abgebrochen", [why])
        if isinstance(e, autofarm._MoveTimeout):
            why = reason("move_timeout", "Die Bewegung hängt (keine Rückmeldung) — OTTOeject, "
                                         "Greifer und Fächer nachsehen")
        else:
            why = reason("move_failed", "Bewegung fehlgeschlagen ({0}) — Greifer und Fächer "
                                        "nachsehen", [str(e).replace(script, "G-code")[:200]])
        await _restore_speed(normal)
        dry.end(run, "failed", why)
        raise _refused("Bewegung fehlgeschlagen", [why], 502)


@router.post("/dry-run/next")
async def next_step(body: NextBody):
    try:
        run = dry.claim(body.step)
    except dry.StepRefused as e:
        raise _refused("Schritt nicht angenommen", [e.why])
    try:
        reasons, ctx = await _check(run, None)
        if run.requested:
            # Während der Prüfung gestoppt: nicht mehr losfahren.
            dry.release(run)
            raise _refused("Trockenlauf beendet", [run.end_reason])
        if reasons:
            raise _refused("Schritt nicht möglich", reasons)
        await _drive(run, ctx)
        dry.completed(run)
    finally:
        if run.busy:
            dry.release(run)
    return _status()


@router.post("/dry-run/stop")
async def stop():
    """Beenden. Eine laufende Bewegung wird nicht unterbrochen; danach fährt nichts
    mehr."""
    pending = dry.request_end("stopped", reason("stopped", "Trockenlauf gestoppt"))
    return {**_status(), "success": True, "pending": pending}


@router.get("/dry-run/status")
async def status():
    return _status()
