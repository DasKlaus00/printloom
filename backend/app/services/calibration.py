"""Kalibrierung: EINE Rechenstelle für alles, was eingemessen wird (seit v1.1.102).

Bis v1.1.101 rechneten Setup-Assistent, Drucker-Tab und Kompakt-Einmessen jeder für sich
im Browser aus, was die Armposition bedeutet, und schrieben die ganze Geometrie zurück.
Ein Wert konnte dabei „übernommen“ aussehen und trotzdem nicht gefahren werden: eigener
G-code darüber, ein Regal-Versatz obendrauf, eine alte Kopie auf einer anderen Seite.

Hier gilt: Der Server kennt die echte Armposition (routers/calibration.py liest sie),
rechnet alle Versätze heraus und liefert nach dem Speichern zurück, wohin der Arm jetzt
wirklich fährt. Diese Datei rechnet nur, sie liest und schreibt nichts.

Punkte (`key`):
  rack                 Regal: X, Tiefe, Höhe, gemessen an einem beliebigen Fach
  pitch                Fachabstand aus einem zweiten Fach desselben Regals
  slot                 Feinkorrektur genau eines Fachs (Tiefe, Höhe)
  grab_in … store_release   der Ablauf am Kompakt-Regal, einmal für alle Regale
  eject, load, move, door_open, door_close   Drucker
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone

from app.services import geometry_check, geometry_fix
from app.services import ottoeject_motion as motion
from app.services.geometry_check import problem

# Punkt → (Operation, Fahrpunkt aus compact_waypoints, Achsen, die er festlegt)
PATH_POINTS = {
    "grab_in":       ("grab", "in", ("y", "z")),
    "grab_lift":     ("grab", "lift", ("z",)),
    "store_entry":   ("store", "entry", ("y", "z")),
    "store_level":   ("store", "level", ("z",)),
    "store_push":    ("store", "push", ("y",)),
    "store_release": ("store", "release", ("z",)),
}
PRINTER_POINTS = {"eject": "eject", "load": "load", "move": "move",
                  "door_open": "open", "door_close": "close"}
RACK_POINTS = ("rack", "pitch", "slot")
KEYS = (*RACK_POINTS, *PATH_POINTS, *PRINTER_POINTS)

STEP_TOL_MM = 0.5        # so genau muss der Arm auf dem vorigen Punkt stehen
RACK_X_TOL_MM = 30.0     # so nah an der Regal-Mitte steckt der Arm in DIESEM Regal
STEP_Z_MAX_MM = 30.0     # höchster Hub, solange der Arm im Fach steckt
TRAVEL_Y_MM = 280.0      # Reise-Y: davor ist der leere Arm frei von den Regalen
NEVER_INSIDE_Y_MM = 100.0   # so weit zurück steckt der Arm in keinem Regal und keinem Drucker
LOADED_ABOVE_MM = 3.0    # so weit über der Auflage gehört eine Platte am Greifer noch zu diesem Fach
SAME_RACK_X_MM = 30.0    # näher beieinander stehen keine zwei Regale


class CalibrationError(ValueError):
    """Abgelehnt, mit einer übersetzbaren Vorlage (siehe geometry_check.problem)."""

    def __init__(self, p: dict):
        self.problem = p
        super().__init__(p["message"])


def _r(v) -> float:
    return round(float(v), 2)


_S = motion.DEFAULT_GEOMETRY["storage"]
FACTORY = (float(_S["y_engage"]), float(_S["first_z_flat"]))      # Vorgabe, nie gemessen


def pitch_of(g: dict, rack: int = 1) -> float:
    return motion.rack_block(g, rack)["slot_gap"] + motion.SLOT_Z_EXTRA


def _compact(g: dict, rack: int) -> bool:
    return motion.is_compact(motion.for_rack(g, rack))


def _sign(g: dict, rack: int) -> int:
    return -1 if _compact(g, rack) else 1       # Kompakt: Fach 1 oben


def _trim(g: dict, rack: int, slot: int) -> dict:
    t = (g.get("slot_trim") or {}).get(f"{rack}-{slot}") or {}
    return {a: motion._num(t.get(a)) for a in ("y", "z")}


def _slots(g: dict, rack: int) -> int:
    return max(1, int(motion._num(motion.for_rack(g, rack).get("storage_slots"), 1)))


def mark(g: dict, key: str, rack: int = 1, printer: str = "") -> str:
    """Name der Marke „eingemessen am …“ in `calibrated`."""
    if key == "rack":
        return f"rack:{rack}"
    if key in PATH_POINTS:
        return f"path:{key}"
    if key in PRINTER_POINTS:
        return f"printer:{motion.printer_block(g, printer or None)['id']}:{key}"
    if key == "pitch" and motion.is_mixed(g):
        return f"pitch:{rack}"           # verschieden gebaute Regale: jedes hat seinen Abstand
    return key


def is_calibrated(g: dict, key: str, rack: int = 1, printer: str = "") -> bool:
    return mark(g, key, rack, printer) in (g.get("calibrated") or {})


def _ref_slot(g: dict, rack: int) -> int:
    """An welchem Fach wurde das Regal eingemessen? Dessen Höhe bleibt fest, wenn der
    Fachabstand neu gemessen wird."""
    m = (g.get("calibrated") or {}).get(f"rack:{rack}")
    try:
        return max(1, int(m["slot"]))
    except (TypeError, KeyError, ValueError):
        return 1


def check_slot(g: dict, rack: int, slot: int) -> None:
    if rack not in motion.real_racks(g):
        raise CalibrationError(problem("no_such_rack", "error", "Regal {0} gibt es nicht", [rack]))
    top = max(_slots(g, rack), motion.magazine_slot(motion.for_rack(g, rack)))
    if not 1 <= slot <= top:
        raise CalibrationError(problem("no_such_slot", "error",
                                       "Regal {0} hat kein Fach {1}", [rack, slot]))


def check_printer(g: dict, printer: str) -> None:
    """Kein Rückfall auf den ersten Drucker: Der Block kann inzwischen gelöscht sein."""
    if printer and printer not in {p["id"] for p in motion.printer_list(g)}:
        raise CalibrationError(problem("no_such_printer", "error",
                                       "Diesen Drucker gibt es nicht mehr. Seite neu laden."))


def _waypoint(g: dict, key: str, rack: int, slot: int) -> dict | None:
    op, pid, _axes = PATH_POINTS[key]
    return next((w for w in motion.compact_waypoints(g, op, rack, slot) if w["id"] == pid), None)


def target(g: dict, key: str, rack: int = 1, slot: int = 1, printer: str = "") -> dict | None:
    """Wohin der Arm mit den GESPEICHERTEN Werten fährt. None = noch kein Wert."""
    if key in RACK_POINTS:
        x, y, z, _ = motion.slot_position(g, rack, slot)
        return {"x": _r(x), "y": _r(y), "z": _r(z)}
    if key in PATH_POINTS:
        w = _waypoint(g, key, rack, slot)
        return None if w is None else {a: _r(w[a]) for a in ("x", "y", "z")}
    pb = motion.printer_block(g, printer or None)
    node = (pb.get("door") or {}).get(PRINTER_POINTS[key]) if key.startswith("door_") \
        else pb.get(PRINTER_POINTS[key])
    return None if not node else {a: _r(node.get(a, 0)) for a in ("x", "y", "z")}


# ── Übernehmen ───────────────────────────────────────────────────────────────
def _near_rack(g: dict, rack: int, pos: dict) -> None:
    x = motion.slot_position(g, rack, 1)[0]
    if abs(pos["x"] - x) > 5:
        raise CalibrationError(problem(
            "not_at_rack", "error",
            "Der Arm steht bei X {0}, Regal {1} steht bei X {2}. Erst vor dieses Regal fahren.",
            [f"{pos['x']:g}", rack, f"{x:g}"]))


def _assert_inside(y: float, front: float) -> None:
    """„Davor fahren“ oder „Arm zurückziehen“ und gleich übernehmen speicherte sonst den
    Platz VOR dem Fach, und jede spätere Fahrt griffe ins Leere."""
    if y < NEVER_INSIDE_Y_MM or abs(y - front) < 1.0:
        raise CalibrationError(problem(
            "still_in_front", "error",
            "Der Arm steht noch davor. Erst ganz hineinfahren, dann übernehmen."))


def _teach_rack(g: dict, rack: int, slot: int, pos: dict, measured: bool) -> None:
    done = g["calibrated"]
    if measured:
        y_in = motion.slot_position(g, rack, slot)[1]
        _assert_inside(pos["y"], min(TRAVEL_Y_MM, y_in - motion._magnet_y(g)[1]))
    for r in motion.rack_numbers(g):
        if r != rack and f"rack:{r}" in done and abs(motion.rack_x(g, r) - pos["x"]) < SAME_RACK_X_MM:
            raise CalibrationError(problem(
                "same_place", "error",
                "An dieser Stelle (X {0}) steht schon Regal {1}. Bist du vor dem richtigen Regal?",
                [f"{pos['x']:g}", r]))
    if _compact(g, rack) and g.get("compact_path") is None and motion.compact_entry(g) is None \
            and not (any(_compact(g, int(k[5:])) for k in done if k.startswith("rack:"))
                     if motion.is_mixed(g) else done):
        # Neu eingerichtetes Kompakt-Regal: gleich der eingelernte Ablauf. Wer schon
        # eingemessen hatte, bleibt auf „Klassisch“, bis er selbst umschaltet.
        g["compact_path"] = motion._clean_compact_path({})
    t = _trim(g, rack, slot)
    z_trim = motion._num((g.get("rack_z_trim") or {}).get(str(rack)))
    new = {"y_engage": _r(pos["y"] - t["y"]),
           "first_z": _r(pos["z"] - z_trim - t["z"] - _sign(g, rack) * (slot - 1) * pitch_of(g, rack))}
    if measured:                         # Nachstellen ist keine Messung
        g["remeasure"] = [r for r in g.get("remeasure") or [] if r != rack]
    rg = g["rack_geo"]
    for r in motion.rack_numbers(g):
        if r == rack:
            rg[str(r)] = {**(rg.get(str(r)) or {}), "x": _r(pos["x"]), **new}
            continue
        # Regale, die noch auf der Werksvorgabe stehen, ziehen mit: ein besserer Startwert.
        # Alles andere bleibt unberührt. Anlagen von vor v1.1.102 haben keine Marken, auch
        # wenn dort jedes Regal gemessen ist, und oft tragen alle Regale dieselben Werte.
        b = motion.rack_block(g, r)
        # Nur bei gleicher Bauart: Fach 1 ist beim Kompakt-Regal oben, beim Original unten.
        if measured and _compact(g, r) == _compact(g, rack) and f"rack:{r}" not in done and (b["y_engage"], b["first_z"]) == FACTORY:
            rg[str(r)] = {**(rg.get(str(r)) or {}), **new}


def pitch_mixed(g: dict) -> bool:
    return len({_r(pitch_of(g, r)) for r in motion.real_racks(g)}) > 1


def _set_pitch(g: dict, p: float, rack: int, group_of: dict | None = None) -> None:
    """Neuer Fachabstand für alle Regale mit demselben Abstand wie `rack`; ein anders
    gebautes Regal behält seinen. Das Fach, an dem ein Regal gemessen wurde,
    behält seine Höhe — verschoben wird der Rest.

    `group_of`: Stand, nach dem „derselbe Abstand“ bestimmt wird. Beim gesammelten Speichern
    der Stand davor, sonst zöge ein gerade angeglichenes Regal bei der nächsten Änderung mit."""
    group_of = group_of or g
    lo, hi = (8.0, 60.0) if _compact(g, rack) else (motion.SLOT_Z_EXTRA + 1.0, 200.0)
    if not lo <= p <= hi:
        raise CalibrationError(problem(
            "pitch_implausible", "error",
            "Daraus ergäbe sich ein Fachabstand von {0} mm, das kann nicht stimmen. Erst das "
            "Regal einmessen, dann ein weit entferntes Fach desselben Regals.", [f"{p:.1f}"]))
    p, was, mixed = _r(p), _r(pitch_of(group_of, rack)), pitch_mixed(group_of)
    for r in motion.rack_numbers(g):
        if _r(pitch_of(group_of, r)) != was or _compact(g, r) != _compact(g, rack):
            continue
        b, ref = motion.rack_block(g, r), _ref_slot(g, r)
        first = b["first_z"] + _sign(g, r) * (ref - 1) * (pitch_of(g, r) - p)
        g["rack_geo"][str(r)] = {**(g["rack_geo"].get(str(r)) or {}),
                                 "first_z": _r(first), "slot_gap": _r(p - motion.SLOT_Z_EXTRA)}
    if not mixed and not motion.is_mixed(g):
        g["storage"] = {**(g.get("storage") or {}), "slot_gap": _r(p - motion.SLOT_Z_EXTRA)}


def _teach_pitch(g: dict, rack: int, slot: int, pos: dict) -> None:
    ref = _ref_slot(g, rack)
    if slot == ref:
        raise CalibrationError(problem(
            "pitch_same_slot", "error",
            "Fach {0} ist das Fach, an dem das Regal eingemessen wurde. Für den Abstand ein "
            "anderes nehmen, am besten das am weitesten entfernte.", [slot]))
    z = pos["z"] - _trim(g, rack, slot)["z"]
    z_ref = motion.slot_position(g, rack, ref)[2] - _trim(g, rack, ref)["z"]
    _set_pitch(g, (z - z_ref) * _sign(g, rack) / (slot - ref), rack)


def _teach_slot(g: dict, rack: int, slot: int, pos: dict) -> None:
    _near_rack(g, rack, pos)
    _x, y, z, _ = motion.slot_position(g, rack, slot)
    old = _trim(g, rack, slot)
    new = {"y": _r(pos["y"] - (y - old["y"])), "z": _r(pos["z"] - (z - old["z"]))}
    for a, limit in motion.SLOT_TRIM_MAX.items():
        if abs(new[a]) > limit:
            raise CalibrationError(problem(
                "slot_trim_too_big", "error",
                "Das wären {0} mm Abweichung in {1}, erlaubt sind {2} mm für ein einzelnes Fach. "
                "Dann stimmt das Regal oder der Fachabstand nicht.",
                [f"{new[a]:g}", a.upper(), f"{limit:g}"]))
    trims = dict(g.get("slot_trim") or {})
    trims.pop(f"{rack}-{slot}", None)
    if new["y"] or new["z"]:
        trims[f"{rack}-{slot}"] = new
    g["slot_trim"] = trims


def _teach_path(g: dict, key: str, rack: int, slot: int, pos: dict) -> None:
    if not _compact(g, rack):
        raise CalibrationError(problem("path_only_compact", "error",
                                       "Diesen Ablauf gibt es nur beim Kompakt-Regal"))
    _near_rack(g, rack, pos)
    _x, y_in, rest, _ = motion.slot_position(g, rack, slot)
    # Eine Anlage mit eingemessenem Einlege-Punkt fährt „Klassisch“, bis der Mensch umschaltet.
    # Hier werden nur die Werte gesammelt.
    path = motion._clean_compact_path(g.get("compact_path") or {"on": motion.compact_entry(g) is None})
    up, back = _r(pos["z"] - rest), _r(y_in - pos["y"])

    def put(name: str, value: float) -> None:
        _d, lo, hi = motion.COMPACT_PATH[name]
        if not lo <= value <= hi:
            raise CalibrationError(problem(
                "path_out_of_range", "error",
                "Dieser Punkt läge {0} mm neben der aufliegenden Platte, möglich sind {1} bis {2} mm. "
                "Steht der Arm am richtigen Fach, und ist das Regal eingemessen?",
                [f"{value:g}", f"{lo:g}", f"{hi:g}"]))
        path[name] = value

    if key == "grab_in":
        put("grab_below", -up)
        if abs(back) > 0.05:
            # Wie tief der Arm hineinfährt, gehört zum Regal, nicht zum Ablauf.
            if abs(back) > 30:
                raise CalibrationError(problem(
                    "not_inside", "error",
                    "Der Arm steht {0} mm vor der eingemessenen Tiefe. Erst ganz hineinfahren.",
                    [f"{back:g}"]))
            b = motion.rack_block(g, rack)
            g["rack_geo"][str(rack)] = {**(g["rack_geo"].get(str(rack)) or {}),
                                        "y_engage": _r(b["y_engage"] - back)}
    elif key == "grab_lift":
        put("grab_out", up)
    elif key == "store_entry":
        if back < 5:
            raise CalibrationError(problem(
                "entry_too_deep", "error",
                "Der Einlege-Punkt muss vor dem Fach liegen, hier steckt der Arm schon fast ganz "
                "drin ({0} mm).", [f"{back:g}"]))
        put("store_high", up)
        g["compact_entry_mm"] = back
    elif key == "store_level":
        put("store_in", up)
    elif key == "store_push":
        put("store_back", back)
    else:
        put("store_release", -up)
    g["compact_path"] = path


def _teach_printer(g: dict, key: str, printer: str, pos: dict, measured: bool) -> None:
    old = target(g, key, printer=printer)
    if measured and old and key in ("eject", "load"):
        _assert_inside(pos["y"], max(0, old["y"] - motion.MAGNET_EJECT_APPROACH_Y_MM))
    want = motion.printer_block(g, printer or None)["id"]
    for i, blk in enumerate(g["printers"]):
        if blk["id"] != want:
            continue
        blk = deepcopy(blk)
        point = {a: _r(pos[a]) for a in ("x", "y", "z")}
        if key.startswith("door_"):
            kind = PRINTER_POINTS[key]
            door = blk.get("door") or {}
            d = (door.get(kind) or {}).get("d") or motion.DEFAULT_GEOMETRY["printer"]["door"][kind]["d"]
            blk["door"] = {**door, kind: {**point, "d": d}}
        else:
            blk[PRINTER_POINTS[key]] = point
        blk["confirmed_for"] = None      # geänderte Positionen neu bestätigen (Snapmaker U1)
        g["printers"][i] = blk


def teach(g: dict, key: str, pos: dict, rack: int = 1, slot: int = 1, printer: str = "",
          now: str = "", measured: bool = True) -> dict:
    """Aus der Armposition `pos` die neue Geometrie rechnen (Kopie). `g` muss die volle
    Form haben (motion.expand). `measured=False` = nur nachgestellt, nicht gemessen."""
    if key not in KEYS:
        raise CalibrationError(problem("unknown_point", "error", "Unbekannter Messpunkt"))
    g = deepcopy(g)
    g["calibrated"] = dict(g.get("calibrated") or {})
    if key not in PRINTER_POINTS:
        check_slot(g, rack, slot)
    check_printer(g, printer)
    if key == "rack":
        _teach_rack(g, rack, slot, pos, measured)
    elif key == "pitch":
        _near_rack(g, rack, pos)
        _teach_pitch(g, rack, slot, pos)
    elif key == "slot":
        _teach_slot(g, rack, slot, pos)
    elif key in PATH_POINTS:
        _teach_path(g, key, rack, slot, pos)
    else:
        _teach_printer(g, key, printer, pos, measured)
    if key != "slot":
        at = now or datetime.now(timezone.utc).isoformat()
        g["calibrated"][mark(g, key, rack, printer)] = {
            "at": at, **({"slot": slot} if key == "rack" else {}),
            # Regalwerte gelten nur für diese Bauart (motion.expand räumt sonst auf).
            **({} if key in PRINTER_POINTS else {"compact": _compact(g, rack)})}
    return g


def nudge(g: dict, key: str, axis: str, delta: float, rack: int = 1, slot: int = 1,
          printer: str = "", group_of: dict | None = None) -> dict:
    """Feinjustierung: gespeicherten Punkt um `delta` verschieben, ohne dass der Arm dort
    steht. Rechnet über denselben Weg wie `teach`."""
    if key == "pitch":
        check_slot(g, rack, slot)
        if axis != "z":
            raise CalibrationError(problem("axis_no_effect", "error",
                                           "In dieser Richtung gibt es an diesem Punkt nichts zu verstellen"))
        g = deepcopy(g)
        g["calibrated"] = dict(g.get("calibrated") or {})
        _set_pitch(g, pitch_of(g, rack) + delta, rack, group_of)
        return g
    check_printer(g, printer)
    if key not in PRINTER_POINTS:
        check_slot(g, rack, slot)
    if key == "rack":
        slot = _ref_slot(g, rack)
    pos = target(g, key, rack, slot, printer) if key in KEYS else None
    if pos is None:
        raise CalibrationError(problem("not_taught", "error",
                                       "Dieser Punkt ist noch nicht eingemessen"))
    before = (g.get("calibrated") or {}).get(mark(g, key, rack, printer))
    out = teach(g, key, {**pos, axis: pos[axis] + delta}, rack, slot, printer, measured=False)
    if {**out, "calibrated": 0} == {**g, "calibrated": 0}:
        raise CalibrationError(problem("axis_no_effect", "error",
                                       "In dieser Richtung gibt es an diesem Punkt nichts zu verstellen"))
    # Verschieben ist kein Einmessen: die Marke bleibt, wie sie war.
    if before is None:
        out["calibrated"].pop(mark(g, key, rack, printer), None)
    else:
        out["calibrated"][mark(g, key, rack, printer)] = before
    return out


# ── Fahren ───────────────────────────────────────────────────────────────────
HEAD = ["G90", "M220 S100"]


def estimated_z(g: dict, rack: int, slot: int) -> float | None:
    """Geschätzte Höhe eines Fachs, solange das Kompakt-Regal nicht eingemessen ist.

    Die Vorgabe (7 mm) stammt vom Original-Regal, wo Fach 1 UNTEN ist. Bis v1.1.101 fuhr
    „Fach 1 (oben) anfahren“ deshalb nach unten."""
    if not _compact(g, rack) or is_calibrated(g, "rack", rack):
        return None
    if motion.slot_position(g, rack, _slots(g, rack))[2] >= 0:
        return None
    p = motion._clean_compact_path(g.get("compact_path") or {})
    z = (_slots(g, rack) - slot) * pitch_of(g, rack) + max(p["store_release"], p["grab_below"]) + 3
    top = geometry_check.limits_from(g).get("z")
    return _r(min(z, top - 10) if top else z)


def _needs_teach(g: dict, rack: int, slot: int) -> bool:
    return estimated_z(g, rack, slot) is not None or rack in (g.get("remeasure") or [])


def leave_slot(g: dict, pos: dict) -> list[str]:
    return _leave(g, pos)[0]


def sets_down(g: dict, pos: dict) -> bool:
    """Liegt die Platte nach leave_slot sicher im Fach? Nur, wenn der Magnet weit genug unter die
    Auflage kommt (nicht auf Z 0 gekürzt, nicht zu knapp eingelernt) und deren Höhe bekannt ist."""
    return _leave(g, pos)[1]


def _leave(g: dict, pos: dict) -> tuple:
    """Steckt der Arm im Kompakt-Regal, erst unter die Platte absenken.

    Beim Einmessen berührt der Greifer die Platte von unten, dann hält der Magnet sie.
    Ohne dieses Absenken nahm der Arm sie beim nächsten Anfahren mit und stieß sie gegen
    den Halter (Simulation, 29.12.2026). Abgesenkt wird nur so weit, wie der Arm auch beim
    Holen unter der Platte hineinfährt: Dort ist sicher Platz bis zum Fach darunter."""
    if not motion.any_compact(g) or motion.gripper_motion(g) != "magnet" or pos["y"] <= TRAVEL_Y_MM:
        return [], False
    rack = min(motion.real_racks(g), key=lambda r: abs(motion.slot_position(g, r, 1)[0] - pos["x"]))
    if not _compact(g, rack):
        return [], False
    if abs(motion.slot_position(g, rack, 1)[0] - pos["x"]) > RACK_X_TOL_MM:
        return [], False                        # vor dem Drucker
    p = motion._clean_compact_path(g.get("compact_path") or {})
    if estimated_z(g, rack, 1) is None:
        z, tief = pos["z"], p["grab_below"]
        rests = [motion.slot_position(g, rack, s)[2] for s in range(1, _slots(g, rack) + 1)]
        unten = max((r for r in rests if r - tief <= z), default=None)
        if unten is None:
            return [], False                    # unter dem untersten Fach
        oben = min((r for r in rests if r > unten), default=None)
        if z > unten + LOADED_ABOVE_MM:
            # Zwischen zwei Fächern: angehoben mit Platte, oder gelöst und leer? Absenken träfe
            # leer die Platte darunter, herausfahren nähme eine angehobene mit. Eindeutig sind
            # nur die beiden eingelernten Stellen, sonst entscheidet der Mensch.
            angehoben = z <= unten + (max(p["grab_out"], p["store_in"]) + .5 if oben is not None else 10)
            geloest = oben is not None and z >= oben - p["store_release"] - 1
            if angehoben == geloest:
                raise CalibrationError(problem(
                    "between_slots", "error",
                    "Der Arm steht zwischen zwei Fächern, eine Platte könnte noch am Greifer hängen. "
                    "Erst mit Z in kleinen Schritten knapp unter die Platte fahren, dann zurückziehen."))
            if geloest:
                return [], False
        low = unten - tief
        frei = unten - max(0.0, low)
    else:
        low, frei = pos["z"] - p["grab_below"], 0.0      # Fachhöhe unbekannt: von hier aus
    low = max(0.0, low)
    if low >= pos["z"] - .05:
        return [], False
    return ([f"G1 Z{motion._n(low)} F300", "M400"],
            frei >= min(p["store_release"], motion.MAGNET_RELEASE_MM) > 0)


def retract_script(g: dict, pos: dict) -> str:
    """Den Arm gerade aus Fach oder Drucker zurückziehen, eine Platte bleibt liegen."""
    return "\n".join([*HEAD, *leave_slot(g, pos), motion.safe_travel(g, 0, 0)[0], "M400"])


def goto_script(g: dict, key: str, rack: int = 1, slot: int = 1, printer: str = "",
                inside: bool = False, empty_y=None) -> str:
    """Anfahren: erst zurück, dann quer und hoch, dann gerade vor — nie schräg.
    `empty_y`: Y des sicher leeren Arms, dann nur so weit zurück wie nötig (motion.travel_y).
    `inside` = bis auf den gespeicherten Punkt, sonst nur davor."""
    if key in PATH_POINTS:
        raise CalibrationError(problem("path_by_step", "error",
                                       "Den Ablauf bitte Schritt für Schritt fahren"))
    if key in RACK_POINTS:
        check_slot(g, rack, slot)
        x, y_in, z, _ = motion.slot_position(g, rack, slot)
        mag = motion.magazine_slot(motion.for_rack(g, rack))
        if mag > 0 and slot == mag:
            z += motion.magazine_z_offset(g, rack)
        guess = estimated_z(g, rack, slot)
        z = guess if guess is not None else z
        _travel, clear, _back = motion._magnet_y(g)
        front = min(TRAVEL_Y_MM, y_in - clear)
        if not inside:
            return "\n".join([*HEAD, *motion.safe_travel(g, x, z, empty_y, front), f"G1 Y{motion._n(front)} F3000", "M400"])
        if _needs_teach(g, rack, slot):
            raise CalibrationError(problem("rack_not_taught", "error",
                                           "Regal {0} ist noch nicht eingemessen", [rack]))
        low = z
        if _compact(g, rack):
            low = z - motion._clean_compact_path(g.get("compact_path") or {})["grab_below"]
        return "\n".join([*HEAD, *motion.safe_travel(g, x, low, empty_y, front), f"G1 Y{motion._n(front)} F3000", "M400",
                          f"G1 Y{motion._n(y_in)} F600", "M400", f"G1 Z{motion._n(z)} F300", "M400"])
    check_printer(g, printer)
    pos = target(g, key, printer=printer)
    if pos is None and key.startswith("door_"):
        # Ohne Punkt bleibt der Arm zurückgezogen: Die Tür kann zu sein.
        pos = target(g, "eject", printer=printer)
        return "\n".join([*HEAD, *motion.safe_travel(g, pos["x"], pos["z"])])
    if pos is None:
        # Noch kein eigener Punkt: vor die Auswurf-Position, von dort aus justieren.
        pos, inside = target(g, "eject", printer=printer), False
    # Am Drucker mit Tür geht es ganz zurück: Sie kann halb offen stehen, der Arm führe von der
    # Seite dagegen. In der Farm bewegt nur der Arm die Tür, dort gilt das nicht.
    front = max(0, target(g, "eject", printer=printer)["y"] - motion.MAGNET_EJECT_APPROACH_Y_MM)
    block = motion.printer_block(g, printer or None)
    if key.startswith("door_") or not block.get("enclosed") or block.get("door"):
        empty_y = None
    lines = [*HEAD, *motion.safe_travel(g, pos["x"], pos["z"], empty_y, front)]
    if key == "move":
        return "\n".join(lines)
    if key.startswith("door_"):
        return "\n".join([*lines, f"G1 Y{motion._n(pos['y'])} F2000", "M400"])
    lines += [f"G1 Y{motion._n(max(0, pos['y'] - motion.MAGNET_EJECT_APPROACH_Y_MM))} F3000", "M400"]
    if inside:
        lines += [f"G1 Y{motion._n(pos['y'])} F1000", "M400"]
    return "\n".join(lines)


def step_script(g: dict, op: str, rack: int, slot: int, index: int, pos: dict,
                empty: bool = False) -> tuple[str, dict]:
    """EIN Schritt des eingelernten Ablaufs → (G-code, Fahrpunkt).

    Gefahren wird nur, wenn der Arm auf den übrigen Achsen schon am Punkt steht. So kann
    ein ausgelassener Schritt nie eine schräge oder zu hohe Fahrt im Fach ergeben, und
    ein Schritt lässt sich nach dem Nachstellen beliebig wiederholen."""
    check_slot(g, rack, slot)
    if not _compact(g, rack):
        raise CalibrationError(problem("path_only_compact", "error",
                                       "Diesen Ablauf gibt es nur beim Kompakt-Regal"))
    if op not in ("grab", "store"):
        raise CalibrationError(problem("unknown_point", "error", "Unbekannter Messpunkt"))
    motion._assert_compact_gripper(g)
    if _needs_teach(g, rack, slot):
        raise CalibrationError(problem("rack_not_taught", "error",
                                       "Regal {0} ist noch nicht eingemessen", [rack]))
    points = motion.compact_waypoints(g, op, rack, slot)
    if not 0 <= index < len(points):
        raise CalibrationError(problem("entry_first", "error",
                                       "Erst den Einlege-Punkt einmessen, dann geht es weiter"))
    w = points[index]
    if index == 0:
        empty = empty and not motion.beside_door(g, pos["x"])
        z = w["z"] if w["z"] is not None else points[1]["z"]
        return "\n".join([*HEAD, *leave_slot(g, pos), *motion.safe_travel(g, w["x"], z, pos["y"] if empty and op == "grab" else None, w["y"]),
                          f"G1 Y{motion._n(w['y'])} F3000", "M400"]), w
    off = [a.upper() for a in ("x", "y", "z")
           if a not in w["axes"] and w[a] is not None and abs(pos[a] - w[a]) > STEP_TOL_MM]
    if off:
        raise CalibrationError(problem(
            "step_order", "error",
            "Der Arm steht nicht dort, wo dieser Schritt beginnt ({0}). Die Position erst "
            "übernehmen oder den Schritt davor noch einmal fahren.", [", ".join(off)]))
    if "z" in w["axes"] and pos["y"] > TRAVEL_Y_MM and abs(pos["z"] - w["z"]) > STEP_Z_MAX_MM:
        raise CalibrationError(problem(
            "step_too_high", "error",
            "Von hier wären es {0} mm in der Höhe, während der Arm im Fach steckt. Erst "
            "zurückziehen.", [f"{abs(pos['z'] - w['z']):.0f}"]))
    ziel = " ".join(f"{a.upper()}{motion._n(w[a])}" for a in ("x", "y", "z") if a in w["axes"])
    return "\n".join([*HEAD, f"G1 {ziel} F{w['f']}", "M400"]), w


# ── Übersicht ────────────────────────────────────────────────────────────────
def warnings(g: dict) -> list[dict]:
    """Was gespeichert ist, aber nicht so gefahren wird, wie man es erwartet."""
    out = []
    blocks = motion.printer_list(g)
    for op in motion.APP_OPS:
        for pb in (blocks if op["key"] in motion.PRINTER_OPS else [None]):
            if str(motion.op_override(g, op["key"], pb["id"] if pb else None) or "").strip():
                out.append(problem(
                    "own_gcode", "warning",
                    "„{0}“ fährt deinen eigenen G-code aus dem Drucker-Tab. Eingemessene Werte "
                    "wirken dort nur über Platzhalter.", [op["label_de"]]))
                break
    # Ab Werk hebt der eingelernte Ablauf nur bis zur Auflage: Wer etwas zu tief eingemessen hat,
    # holt nichts, und niemand merkt es vor dem Druck.
    if any(_compact(g, r) for r in motion.real_racks(g)) and motion.compact_path(g) and "path:grab_lift" not in (g.get("calibrated") or {}):
        out.append(problem(
            "lift_not_taught", "warning",
            "Der Schritt „Platte aufnehmen“ ist noch nicht eingemessen. Hebt der Arm zu wenig an, bleibt "
            "die Platte liegen, und der Druck beginnt ohne Druckplatte."))
    return out


def overview(g: dict, rack: int = 1, slot: int = 1) -> dict:
    """Alles, was die Kalibrier-Seite zeigt — aus den gespeicherten Werten gerechnet."""
    done = g.get("calibrated") or {}
    rack = min(max(1, rack), len(motion.rack_numbers(g)))
    here = motion.for_rack(g, rack)
    compact, mixed = motion.is_compact(here), motion.is_mixed(g)
    racks = []
    for r in motion.rack_numbers(g):
        ref = _ref_slot(g, r)
        racks.append({"nr": r, "slot": ref, "calibrated": done.get(f"rack:{r}"),
                      "estimated": _needs_teach(g, r, ref),
                      "pos": target(g, "rack", r, ref), "first": target(g, "rack", r, 1),
                      "pitch": _r(pitch_of(g, r)),
                      **({"compact": _compact(g, r), "slots": _slots(g, r), "content": motion.content_of(g, r),
                          "pitch_calibrated": done.get(mark(g, "pitch", r)),
                          "magazine_slot": motion.magazine_slot(motion.for_rack(g, r))} if mixed else {})})
    printers = []
    for pb in motion.printer_list(g):
        ops = [o["key"] for o in motion.APP_OPS if o["key"] in motion.PRINTER_OPS]
        printers.append({
            "id": pb["id"], "name": pb["name"], "enclosed": pb["enclosed"], "door": bool(pb.get("door")),
            "confirmed_for": pb.get("confirmed_for"), "device_id": pb.get("device_id"),
            "use": {o: motion.op_uses_gcode(g, o, pb["id"]) for o in ops},
            "points": {k: {"pos": target(g, k, printer=pb["id"]),
                           "calibrated": done.get(f"printer:{pb['id']}:{k}")} for k in PRINTER_POINTS}})
    data = {
        "compact": compact, "gripper": motion.gripper_motion(g), "slots": _slots(g, rack), "mixed": mixed,
        "magazine_slot": motion.magazine_slot(here), "pitch": _r(pitch_of(g, rack)), "pitch_mixed": pitch_mixed(g),
        "pitch_calibrated": done.get(mark(g, "pitch", rack)), "racks": racks, "printers": printers,
        "slot_trim": g.get("slot_trim") or {},
        "use": {o: motion.op_uses_gcode(g, o) for o in ("grab", "grab_magazine", "store")},
        "warnings": warnings(g), "check": geometry_fix.with_fixes(g, geometry_check.check_geometry(g)),
    }
    with_path = [r["nr"] for r in racks if r.get("compact", compact) and r.get("content") != "none"]
    if with_path:
        # Der Ablauf gilt für alle Kompakt-Regale: Ist gerade ein Original-Regal gewählt,
        # steht er am ersten Kompakt-Regal gerechnet.
        rack = rack if rack in with_path else with_path[0]
        slot = min(max(1, slot), _slots(g, rack))
        path = motion._clean_compact_path(g.get("compact_path") or {})
        data["path"] = {
            "on": motion.compact_path(g) is not None, "entry": motion.compact_entry(g),
            "values": {k: v for k, v in path.items() if k != "on"},
            "calibrated": {k: done.get(f"path:{k}") for k in PATH_POINTS},
            "rest": target(g, "rack", rack, slot),
            "steps": {op: [{k: w[k] for k in ("id", "x", "y", "z")}
                           for w in motion.compact_waypoints(g, op, rack, slot)]
                      for op in ("grab", "store")}}
    return data
