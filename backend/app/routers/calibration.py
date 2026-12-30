"""Kalibrierung: Anfahren, Übernehmen, Schritt für Schritt, Feinjustieren (seit v1.1.102).

Die Oberfläche schickt nur, WELCHER Punkt gemeint ist. Die Armposition liest der Server
selbst vom Gerät, rechnet um (services/calibration.py), speichert und antwortet mit dem
Stand, der ab jetzt gefahren wird. Damit gibt es keine zweite Rechenstelle im Browser und
keine alte Kopie, die einen Wert wieder überschreibt.
"""
import logging
import math

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.routers import control
from app.services import calibration as cal
from app.services import geometry_check, geometry_store, rack_store, storage
from app.services import ottoeject_motion as motion
from app.services.geometry_check import problem

logger = logging.getLogger(__name__)
router = APIRouter()


def _refuse(p: dict, status: int = 409) -> HTTPException:
    return HTTPException(status, detail={"message": p["message"], "problems": [p]})


def _int(request: dict, key: str, default: int = 1) -> int:
    v = request.get(key, default)
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise HTTPException(422, f"{key}: keine Zahl")
    if isinstance(v, bool) or not math.isfinite(f) or f != int(f):
        raise HTTPException(422, f"{key}: keine ganze Zahl")
    return int(f)


def _where(request: dict) -> dict:
    return {"rack": _int(request, "rack"), "slot": _int(request, "slot"),
            "printer": str(request.get("printer") or "")}


def _overview(rack: int = 1, slot: int = 1) -> dict:
    from app.routers import autofarm
    return {"success": True, "hand_plate": bool(autofarm._farm.get("_hand_plate")),
            "revision": geometry_store.revision(geometry_store.load_raw(control.GEOMETRY_PATH)),
            **cal.overview(control._load_geometry(), rack, slot)}


def _store(change, merken: dict | None = None) -> dict:
    """Lesen, ändern, schreiben. Kam jemand dazwischen, einmal auf dem neuen Stand neu
    rechnen — nie eine alte Kopie zurückschreiben. `merken` bekommt den Stand davor und die
    geschriebene Revision (zum Zurücknehmen)."""
    for versuch in range(2):
        davor = geometry_store.load_raw(control.GEOMETRY_PATH)
        rev = geometry_store.revision(davor)
        neu = change(control._load_geometry())
        try:
            rev = geometry_store.save(motion.merge_defaults(neu), rev, control.GEOMETRY_PATH)
            if merken is not None:
                merken.update(davor=davor, rev=rev)
            return neu
        except storage.Conflict:
            if versuch:
                raise HTTPException(409, "Geometrie wurde an anderer Stelle geändert")
    raise AssertionError("unreachable")


def _check_script(g: dict, script: str, op: str, w: dict) -> None:
    errors = [p for p in geometry_check.check_script(script, g, op, w["rack"], w["slot"], w["printer"] or None)
              if p.get("severity") == "error"]
    if errors:
        raise HTTPException(400, detail={"message": errors[0]["message"], "problems": errors})


async def _arm_position(db: Session) -> dict:
    """Echte Position, nur wenn sie etwas bedeutet: referenziert und im Stillstand."""
    objects = await control._arm_objects(control._klipper(db), "toolhead&idle_timeout")
    th = objects.get("toolhead") or {}
    if any(a not in str(th.get("homed_axes") or "").lower() for a in "xyz"):
        raise _refuse(problem("not_homed", "error", "Der Arm ist nicht referenziert. Erst die Referenzfahrt machen."))
    state = (objects.get("idle_timeout") or {}).get("state")
    if state == "Printing":
        raise _refuse(problem("arm_moving", "error", "Der Arm fährt noch. Kurz warten, bis er steht."))
    if not state:
        raise _refuse(problem("arm_unknown", "error", "Unklar, ob der Arm steht. Nichts übernommen."))
    try:
        x, y, z = (float(v) for v in th["position"][:3])
        if not all(math.isfinite(v) for v in (x, y, z)):
            raise ValueError("nicht endlich")
    except (KeyError, TypeError, ValueError):
        raise HTTPException(502, "Position nicht lesbar (unerwartete Antwort)")
    return {"x": x, "y": y, "z": z}


def _assert_idle() -> None:
    """Positionen nie ändern, während Farm, Stresstest oder Trockenlauf damit fahren."""
    from app.routers import autofarm
    grund = autofarm.motion_owner()
    if grund:
        raise HTTPException(409, grund)


def _assert_gripper_empty() -> None:
    from app.routers import autofarm
    grund = autofarm.motion_owner(include_paused=True)
    if grund:
        raise HTTPException(409, grund)
    if (autofarm._farm.get("arm") or {}).get("holding", "none") != "none":
        raise HTTPException(409, "Am Greifer hängt eine Platte oder es ist unklar, ob er leer ist. "
                                 "Erst auf der Auto-Farm-Seite klären, dann testen.")
    if autofarm._farm.get("_hand_plate"):
        raise HTTPException(409, "Zuletzt wurde von Hand eine Platte gegriffen. Nachsehen: Ist der Greifer "
                                 "leer, „Greifer ist leer“ tippen, sonst erst ablegen oder abnehmen.")


async def _run(db: Session, script: str, kind: str | None = None, slot: str | None = None) -> bool:
    _script, running = await control._send_script(db, script, kind, slot)
    return running


@router.get("")
async def get_calibration(rack: int = 1, slot: int = 1):
    return _overview(rack, slot)


@router.post("/goto")
async def goto(request: dict, db: Session = Depends(get_db)):
    """Punkt anfahren. Body: {key, rack?, slot?, printer?, inside?, empty?}

    `empty`: nur mit leerem Greifer (Schnelltest). Der Halt vor dem Regal ist für den leeren
    Arm bemessen; eine Platte daran steckte schon im Fach."""
    key, w = str(request.get("key") or ""), _where(request)
    if key not in cal.KEYS:
        raise HTTPException(400, "Unbekannter Messpunkt")
    if request.get("empty") is True:
        _assert_gripper_empty()
    g = control._load_geometry()
    pos = await _arm_position(db)
    try:
        script = cal.goto_script(g, key, inside=request.get("inside") is True, **w)
    except cal.CalibrationError as e:
        raise _refuse(e.problem)
    _check_script(g, script, "approach" if key in cal.RACK_POINTS else "move_to_printer", w)
    if key in cal.PRINTER_POINTS and key != "move":
        block = motion.printer_block(g, w["printer"] or None)
        await control._assert_printer_free(db, block.get("device_id"), zuordnen=True)
    # Erst nach der Prüfung davorsetzen: Sie gilt dem Ziel, nicht dem Verlassen des Fachs.
    try:
        script = "\n".join([*cal.HEAD, *cal.leave_slot(g, pos), script])
    except cal.CalibrationError as e:
        raise _refuse(e.problem)
    if request.get("empty") is True:
        _assert_gripper_empty()          # während der Abfragen kann sich das geändert haben
    running = await _run(db, script)
    return {"success": True, "script": script, "running": running}


@router.post("/retract")
async def retract(db: Session = Depends(get_db)):
    """Arm gerade aus Fach oder Drucker zurückziehen; eine Platte bleibt im Fach liegen."""
    pos = await _arm_position(db)
    try:
        script = cal.retract_script(control._load_geometry(), pos)
    except cal.CalibrationError as e:
        raise _refuse(e.problem)
    running = await _run(db, script)
    return {"success": True, "script": script, "running": running}


@router.post("/step")
async def step(request: dict, db: Session = Depends(get_db)):
    """Einen Schritt des Kompakt-Ablaufs fahren. Body: {op, index, rack, slot}"""
    w, index, op = _where(request), _int(request, "index", 0), str(request.get("op") or "")
    g = control._load_geometry()
    pos = await _arm_position(db)
    try:
        script, point = cal.step_script(g, op, w["rack"], w["slot"], index, pos)
    except cal.CalibrationError as e:
        raise _refuse(e.problem)
    except ValueError as e:
        raise HTTPException(400, str(e))
    _check_script(g, script, op, w)
    if op == "store" and point["id"] != "carry":     # ab hier ragt die Platte ins Fach
        from app.routers import autofarm
        autofarm.hand_store([f"{w['rack']}-{w['slot']}"])
    # Beim Ablegen ist die Platte erst nach dem Herausfahren vom Greifer. Der letzte Schritt
    # allein genügt nicht: Vor dem Einlernen des Einlege-Punkts endet der Ablauf vor dem Regal.
    running = await _run(db, script, op if op == "grab" or point["id"] == "leave" else None,
                         f"{w['rack']}-{w['slot']}")
    return {"success": True, "script": script, "running": running, "step": point["id"]}


@router.post("/gripper-empty")
async def gripper_empty():
    """Jemand hat nachgesehen: Von der Handfahrt hängt nichts mehr am Greifer. Ändert nichts
    an dem, was die Farm über Greifer und Bett weiß."""
    from app.routers import autofarm
    autofarm.set_hand_plate(False)
    return {"success": True}


@router.post("/teach")
async def teach(request: dict, db: Session = Depends(get_db)):
    """Die Position, an der der Arm JETZT steht, für diesen Punkt übernehmen."""
    key, w = str(request.get("key") or ""), _where(request)
    _assert_idle()
    pos = await _arm_position(db)
    _assert_idle()                       # während der Abfrage kann die Farm gestartet sein
    return _apply(lambda g: cal.teach(g, key, pos, **w), key, w, {"arm": pos})


@router.post("/nudge")
async def nudge(request: dict):
    """Gespeicherten Punkt ohne Armfahrt verschieben. Body: {key, axis, delta, rack?, slot?}"""
    key, w = str(request.get("key") or ""), _where(request)
    axis = str(request.get("axis") or "").lower()
    try:
        delta = float(request.get("delta"))
    except (TypeError, ValueError):
        raise HTTPException(400, "Kein gültiger Weg (delta)")
    if axis not in ("x", "y", "z") or not math.isfinite(delta) or not 0 < abs(delta) <= 10:
        raise HTTPException(400, "Kein gültiger Weg (delta)")
    _assert_idle()
    return _apply(lambda g: cal.nudge(g, key, axis, delta, **w), key, w, {})


def _store_pitch(change) -> None:
    merken: dict = {}
    try:
        with rack_store.edit() as rack:
            g = _store(change, merken)
            if motion.is_mixed(g):
                # Jedes Kompakt-Regal bekommt seinen gemessenen Abstand; die Original-Regale
                # planen weiter mit ihrer Fachhöhe.
                rack_store.apply_config(rack, {"rack_overrides": {
                    **rack["rack_overrides"],
                    **{str(r): {**(rack["rack_overrides"].get(str(r)) or {}), "slot_height_mm": cal.pitch_of(g, r)}
                       for r in motion.real_racks(g) if motion.is_compact(motion.for_rack(g, r))}}})
            elif motion.is_compact(g):
                # Bei verschieden gebauten Regalen zählt der kleinste Abstand: Die Platzplanung
                # kennt nur einen, und zu wenig Platz wäre ein Zusammenstoß.
                enge = min(cal.pitch_of(g, r) for r in motion.rack_numbers(g))
                rack_store.apply_config(rack, {"slot_height_mm": enge})
    except Exception:
        # Beide oder keine: Sonst rechnen Arm und Platzberechnung mit verschiedenen Abständen.
        # Hat inzwischen jemand anderes gespeichert, bleibt dessen Stand (Conflict).
        if merken:
            geometry_store.save(merken["davor"] or {}, merken["rev"], control.GEOMETRY_PATH)
            logger.error("Slot pitch: rack file not writable, geometry restored")
        raise


def _apply(change, key: str, w: dict, extra: dict) -> dict:
    try:
        if key == "pitch":
            # Zwei Dateien: Die Regal-Konfiguration kennt den Abstand auch (Platz je Druck).
            # Erst rechnen lassen, dann beide schreiben; unter der Regal-Sperre, damit nicht
            # ein zweites Speichern dazwischengerät.
            _store_pitch(change)
        else:
            _store(change)
    except cal.CalibrationError as e:
        raise _refuse(e.problem)
    now = cal.target(control._load_geometry(), key, **w)
    logger.info(f"Calibration {key} rack={w['rack']} slot={w['slot']} printer={w['printer']!r} -> {now}")
    return {**_overview(w["rack"], w["slot"]), "saved": {"key": key, "pos": now, **extra}}


@router.post("/path")
async def switch_path(request: dict):
    """Eingelernter Ablauf an oder „Klassisch“. Die Werte bleiben in beiden Fällen."""
    on = request.get("on")
    if not isinstance(on, bool):
        raise HTTPException(400, "on fehlt")
    _assert_idle()
    _store(lambda g: {**g, "compact_path": {**(g.get("compact_path") or {}), "on": on}})
    return _overview()


@router.post("/use")
async def use_positions(request: dict):
    """Fährt die Farm diese Operationen mit den eingemessenen Werten (statt mit den Makros
    der OTTOeject)? Body: {ops: [...], on, printer?}"""
    on, ops = request.get("on"), request.get("ops")
    if not isinstance(on, bool) or not isinstance(ops, list) or not ops \
            or any(not isinstance(o, str) or o not in motion.APP_OP_KEYS for o in ops):
        raise HTTPException(400, "Keine Operation angegeben")
    _assert_idle()
    try:
        cal.check_printer(control._load_geometry(), str(request.get("printer") or ""))
    except cal.CalibrationError as e:
        raise _refuse(e.problem)

    def change(g: dict) -> dict:
        want = motion.printer_block(g, str(request.get("printer") or "") or None)["id"]
        mine = {o: on for o in ops if o in motion.PRINTER_OPS}
        g["use_gcode"] = {**(g.get("use_gcode") or {}), **{o: on for o in ops if o not in motion.PRINTER_OPS}}
        for blk in g["printers"]:
            if blk["id"] == want:
                blk["use_gcode"] = {**(blk.get("use_gcode") or {}), **mine}
        return g

    _store(change)
    return _overview()
