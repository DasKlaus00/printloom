"""Kalibrierung: Anfahren, Übernehmen, Schritt für Schritt, Feinjustieren (seit v1.1.102).

Die Oberfläche schickt nur, WELCHER Punkt gemeint ist. Die Armposition liest der Server
selbst vom Gerät, rechnet um (services/calibration.py), speichert und antwortet mit dem
Stand, der ab jetzt gefahren wird. Damit gibt es keine zweite Rechenstelle im Browser und
keine alte Kopie, die einen Wert wieder überschreibt.
"""
import json
import logging
import math

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.routers import control
from app.services import calibration as cal
from app.services import geometry_check, geometry_fix, geometry_store, rack_store, start_checks, storage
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
    except (TypeError, ValueError, OverflowError):
        raise HTTPException(422, f"{key}: keine Zahl")
    if isinstance(v, bool) or not math.isfinite(f) or f != int(f):
        raise HTTPException(422, f"{key}: keine ganze Zahl")
    return int(f)


def _where(request: dict) -> dict:
    return {"rack": _int(request, "rack"), "slot": _int(request, "slot"),
            "printer": str(request.get("printer") or "")}


def _file_revision() -> str:
    return geometry_store.revision(geometry_store.load_raw(control.GEOMETRY_PATH))


def _revision(g: dict) -> str:
    """Stand, auf dem die Werte der Seite beruhen: Geometrie-Datei UND was die Regal-Datei
    zum Rechnen beiträgt. Magazin-Zähler (zählt die Farm laufend) und gesperrte
    Fächer verschieben keinen eingemessenen Wert."""
    stand = [geometry_store.load_raw(control.GEOMETRY_PATH),
             {k: v for k, v in g.items() if k not in ("magazine_counts", "off_slots")}]
    # 362 und 362.0 sind derselbe Wert: je nach Schreiber steht das eine oder das andere da.
    return storage.etag(json.loads(json.dumps(stand), parse_int=float))


def _overview(rack: int = 1, slot: int = 1) -> dict:
    from app.routers import autofarm
    g = control._load_geometry()
    unclear = ((autofarm._farm.get("arm") or {}).get("holding") == "unknown"
               and not autofarm.gripper_empty_known() and motion.gripper_motion(g) == "magnet")
    return {"success": True, "hand_plate": bool(autofarm._farm.get("_hand_plate")),
            "gripper_unclear": unclear,      # sperrt Fahrten genauso, lösbar mit „Greifer ist leer“
            "revision": _revision(g),
            # der Drucker-Tab vergleicht mit dem Stand der Datei
            "geometry_revision": _file_revision(),
            **cal.overview(g, rack, slot)}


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


def _check_script(g: dict, script: str, op: str, w: dict, rebuild=None) -> None:
    """`rebuild(geometrie)` baut dieselbe Fahrt neu: Damit rechnet geometry_fix nach, ob ein
    geänderter Wert die Ablehnung wirklich behebt. Ohne ihn zählt die ganze Operation."""
    def refused(h: dict, text: str) -> list:
        return [p for p in geometry_check.check_script(text, h, op, w["rack"], w["slot"], w["printer"] or None)
                if p.get("severity") == "error"]

    errors = refused(g, script)
    if errors:
        geometry_fix.add_fixes(g, errors, local=(lambda h: refused(h, rebuild(h))) if rebuild else None)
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
        raise HTTPException(409, autofarm.GRIPPER_UNCLEAR)
    autofarm.refuse_forward_with_plate()


async def _leave_first(db: Session, g: dict, pos: dict, read_at: int, empty: bool = False) -> tuple:
    """Steckt der Arm im Fach: erst die Platte absetzen und gerade herausfahren, als eigene Fahrt.
    Dann steht fest, dass der Greifer leer ist, bevor die lange Fahrt beginnt.
    → (Lage danach, Handfahrten-Stand dazu)"""
    from app.routers import autofarm
    lowered = cal.leave_slot(g, pos)
    if not lowered:
        return pos, read_at
    frei = empty and not motion.beside_door(g, pos["x"])
    down, back = cal.sets_down(g, pos), motion.travel_y(g, pos["y"] if frei else None)
    running = await _run(db, "\n".join([*cal.HEAD, *lowered, f"G1 Y{motion._n(back)} F3000", "M400"]),
                         read_at=read_at)
    # Nur die eigene Fahrt übernehmen: Eine fremde dazwischen lehnt die nächste weiter ab.
    read_at = min(autofarm.hand_moves(), read_at + 1)
    if down and not running:
        autofarm.set_hand_plate(False)
    return {**pos, "y": back, "z": float(lowered[0].split()[1][1:])}, read_at


async def _run(db: Session, script: str, kind: str | None = None, slot: str | None = None,
               stores: bool = False, touches: bool = False, read_at: int | None = None,
               inside: bool = False) -> bool:
    _script, running = await control._send_script(db, script, kind, slot, stores, touches,
                                                  read_at=read_at, inside=inside)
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
    from app.routers import autofarm
    g = control._load_geometry()
    magnet, inside = motion.gripper_motion(g) == "magnet", request.get("inside") is True
    read_at = autofarm.hand_moves()
    pos = await _arm_position(db)
    empty = magnet and autofarm.gripper_empty_known()
    try:
        frei = empty and not motion.beside_door(g, pos["x"])
        script = cal.goto_script(g, key, inside=inside, empty_y=pos["y"] if frei else None, **w)
    except cal.CalibrationError as e:
        raise _refuse(e.problem)
    _check_script(g, script, "approach" if key in cal.RACK_POINTS else "move_to_printer", w,
                  lambda h: cal.goto_script(h, key, inside=inside, empty_y=pos["y"] if frei else None, **w))
    if key in cal.PRINTER_POINTS and key != "move":
        block = motion.printer_block(g, w["printer"] or None)
        await control._assert_printer_free(db, block.get("device_id"), zuordnen=True)
    # Erst nach der Prüfung davorsetzen: Sie gilt dem Ziel, nicht dem Verlassen des Fachs.
    try:
        lowered, down = cal.leave_slot(g, pos), cal.sets_down(g, pos)
    except cal.CalibrationError as e:
        raise _refuse(e.problem)
    if request.get("empty") is True:
        _assert_gripper_empty()          # während der Abfragen kann sich das geändert haben
    if empty or (magnet and key != "move" and not down):
        autofarm.refuse_forward_with_plate()       # auch, wenn sich der Stand inzwischen geändert hat
    _, read_at = await _leave_first(db, g, pos, read_at, empty)
    running = await _run(db, script, touches=inside and magnet, read_at=read_at)  # dort berührt der Greifer die Platte
    script = "\n".join([*cal.HEAD, *lowered, script])
    return {"success": True, "script": script, "running": running}


@router.post("/retract")
async def retract(db: Session = Depends(get_db)):
    """Arm gerade aus Fach oder Drucker zurückziehen; eine Platte bleibt im Fach liegen."""
    from app.routers import autofarm
    read_at = autofarm.hand_moves()
    pos = await _arm_position(db)
    g = control._load_geometry()
    try:
        script, down = cal.retract_script(g, pos), cal.sets_down(g, pos)
    except cal.CalibrationError as e:
        raise _refuse(e.problem)
    running = await _run(db, script, read_at=read_at)
    if down and not running:
        autofarm.set_hand_plate(False)
    return {"success": True, "script": script, "running": running}


@router.post("/step")
async def step(request: dict, db: Session = Depends(get_db)):
    """Einen Schritt des Kompakt-Ablaufs fahren. Body: {op, index, rack, slot}"""
    w, index, op = _where(request), _int(request, "index", 0), str(request.get("op") or "")
    from app.routers import autofarm
    g = control._load_geometry()
    read_at = autofarm.hand_moves()
    pos = await _arm_position(db)
    empty = autofarm.gripper_empty_known()
    try:
        script, point = cal.step_script(g, op, w["rack"], w["slot"], index, pos, empty=empty)
        down = index == 0 and cal.sets_down(g, pos)
    except cal.CalibrationError as e:
        raise _refuse(e.problem)
    except ValueError as e:
        raise HTTPException(400, str(e))
    _check_script(g, script, op, w)
    # Zum Holen fährt nur der leere Arm vor. Der erste Schritt fährt zurück, quer und dann vor,
    # auch wenn der Arm gerade weiter vorn steht.
    if op == "grab" and not down and point["id"] in ("travel", "front", "in") \
            and (index == 0 or empty or point["y"] > pos["y"] + cal.STEP_TOL_MM):
        autofarm.refuse_forward_with_plate()
    # Schon vor dem Vorfahren: Unter der Platte steckt der Greifer bereits bei „front“ und „in“.
    if op == "grab" and point["id"] in ("front", "in", "lift"):
        text = start_checks.grab_problem(g, control._rack_config(), op, w["rack"], w["slot"], removable=set())
        if text:
            raise HTTPException(409, text)
    # Lösen und Herausfahren bleiben frei, sonst säße der Arm im Fach fest.
    if op == "store" and point["id"] not in ("release", "leave"):
        text = start_checks.store_problem(g, control._rack_config(), op, w["rack"], w["slot"])
        if text:
            raise HTTPException(409, text)
    # Beim Ablegen ist die Platte erst nach dem Herausfahren vom Greifer. Der letzte Schritt
    # allein genügt nicht: Vor dem Einlernen des Einlege-Punkts endet der Ablauf vor dem Regal.
    if index == 0:
        danach, read_at = await _leave_first(db, g, pos, read_at, empty and op == "grab")
        ganz, script = script, cal.step_script(g, op, w["rack"], w["slot"], 0, danach, empty=empty)[0]
    takes = op == "grab" and point["id"] in ("lift", "out")
    running = await _run(db, script, op if takes or point["id"] == "leave" else None,
                         f"{w['rack']}-{w['slot']}", stores=op == "store" and point["id"] != "carry",
                         read_at=read_at, inside=op == "store" and point["id"] in ("release", "leave"))
    return {"success": True, "script": ganz if index == 0 else script, "running": running, "step": point["id"]}


@router.post("/gripper-empty")
async def gripper_empty():
    """Jemand hat nachgesehen: Von der Handfahrt hängt nichts mehr am Greifer. Ändert nichts
    an dem, was die Farm über Greifer und Bett weiß: Ihr Greif-Tor fragt weiter nach."""
    from app.routers import autofarm
    autofarm.set_hand_plate(False)
    if (autofarm._farm.get("arm") or {}).get("holding") == "unknown":
        autofarm._farm["_arm_was_empty"] = True          # für weitere Handfahrten in der Pause
    return {"success": True}


@router.post("/teach")
async def teach(request: dict, db: Session = Depends(get_db)):
    """Die Position, an der der Arm JETZT steht, für diesen Punkt übernehmen."""
    key, w = str(request.get("key") or ""), _where(request)
    _assert_idle()
    pos = await _arm_position(db)
    _assert_idle()                       # während der Abfrage kann die Farm gestartet sein
    return _apply(lambda g: cal.teach(g, key, pos, **w), key, w, {"arm": pos})


NUDGE_ALL_MAX = 100      # so viele verschiedene Werte verstellt niemand in einem Durchgang


def _nudge_input(request: dict) -> tuple[str, str, float, dict]:
    """Eine Verschiebung prüfen, einzeln wie gesammelt → (key, axis, delta, wo)."""
    key, w = str(request.get("key") or ""), _where(request)
    axis = str(request.get("axis") or "").lower()
    try:
        delta = float(request.get("delta"))
    except (TypeError, ValueError, OverflowError):
        raise HTTPException(400, "Kein gültiger Weg (delta)")
    if axis not in ("x", "y", "z") or not math.isfinite(delta) or not 0 < abs(delta) <= 10:
        raise HTTPException(400, "Kein gültiger Weg (delta)")
    return key, axis, delta, w


@router.post("/nudge")
async def nudge(request: dict):
    """Gespeicherten Punkt ohne Armfahrt verschieben. Body: {key, axis, delta, rack?, slot?}"""
    key, axis, delta, w = _nudge_input(request)
    _assert_idle()
    return _apply(lambda g: cal.nudge(g, key, axis, delta, **w), key, w, {})


def _at(index: int, e: HTTPException) -> HTTPException:
    """Dieselbe Ablehnung, mit der Nummer der Änderung (ab 0)."""
    detail = e.detail if isinstance(e.detail, dict) else {"message": e.detail}
    return HTTPException(e.status_code, detail={**detail, "index": index})


def _value_id(g: dict, key: str, axis: str, w: dict) -> tuple:
    """Welcher gespeicherte Wert wird verschoben? Zweimal derselbe in einer Liste umginge die
    Grenze je Änderung."""
    if key == "rack":
        return key, w["rack"], axis
    if key == "slot":
        return key, w["rack"], w["slot"], axis
    if key == "pitch":
        cfg = motion.for_rack(g, w["rack"])
        return key, motion.is_compact(cfg), round(cal.pitch_of(g, w["rack"]), 2)
    if key in cal.PRINTER_POINTS:
        return key, motion.printer_block(g, w["printer"] or None)["id"], axis
    return key, axis


@router.post("/nudge-all")
async def nudge_all(request: dict):
    """Gesammelte Feinjustierung: alles oder nichts.
    Body: {revision, changes: [{key, axis, delta, rack?, slot?, printer?}], rack?, slot?}
    `rack`/`slot` oben: was die Seite gerade zeigt, dafür gilt die Antwort."""
    view = _where(request)
    revision, changes = request.get("revision"), request.get("changes")
    if not isinstance(revision, str) or not revision:
        raise HTTPException(400, "Der Stand (revision) fehlt")
    if not isinstance(changes, list) or not changes:
        raise HTTPException(400, "Keine Änderungen angegeben")
    if len(changes) > NUDGE_ALL_MAX:
        raise HTTPException(400, "Zu viele Änderungen auf einmal")
    parsed = []
    for i, c in enumerate(changes):
        try:
            if not isinstance(c, dict):
                raise HTTPException(400, "Eine Änderung hat die falsche Form")
            parsed.append(_nudge_input(c))
        except HTTPException as e:
            raise _at(i, e)
    _assert_idle()

    def change(g: dict) -> dict:
        # Auch beim zweiten Anlauf von _store geprüft: nie auf einen fremden Stand rechnen.
        if _revision(g) != revision:
            raise _refuse(problem("stale_revision", "error",
                                  "Der gespeicherte Stand hat sich inzwischen geändert. Die neu geladenen "
                                  "Werte prüfen und noch einmal speichern."))
        start, seen = g, set()
        for i, (key, axis, delta, w) in enumerate(parsed):
            try:
                value = _value_id(start, key, axis, w)
                if value in seen:
                    raise cal.CalibrationError(problem("duplicate_change", "error",
                                                       "Derselbe Wert steht zweimal in der Liste"))
                seen.add(value)
                g = cal.nudge(g, key, axis, delta, group_of=start, **w)
            except cal.CalibrationError as e:
                raise _at(i, _refuse(e.problem))
        return g

    if any(p[0] == "pitch" for p in parsed):
        _store_pitch(change)
    else:
        _store(change)
    logger.info(f"Calibration: {len(parsed)} collected changes saved")
    return _overview(view["rack"], view["slot"])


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
