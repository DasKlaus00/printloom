"""Zu einer roten Meldung der Geometrie-Prüfung: welcher Wert ist schuld, und um wie viel?

„Z 365 über der Grenze 364“ sagt nicht, was zu tun ist. Hier wird nicht geraten, sondern
probiert: Für jeden in Frage kommenden Einstellwert rechnet dieses Modul die Änderung auf
einer KOPIE der Geometrie nach. Genannt wird ein Wert nur, wenn die Meldung damit
verschwindet und nirgends eine neue oder schlimmere dazukommt. Gespeichert wird nichts.

Die Reihenfolge ist die Wahrscheinlichkeit: Liegt schon die aufliegende Platte außerhalb der
Achse, stimmt das Regal nicht. Liegt sie innerhalb, ist es ein Weg, der von dort aus rechnet
(Ablegehub, Lösen …). Der Fachabstand ist gemessen und steht deshalb nie vorn.
"""
from __future__ import annotations

import math
from copy import deepcopy

from app.services import geometry_check as gc
from app.services import ottoeject_motion as motion
from app.services.geometry_check import problem

MAX_SOLVED = 12         # so viele Meldungen bekommen einen Vorschlag, bei mehr ist alles schief
MAX_SHOWN = 3           # der wahrscheinlichste Wert und zwei Alternativen

# Ablauf am Kompakt-Regal: Wert → (Name, Zeile unter „Feinjustieren“)
_PATH = {
    "store_high": ("Ablegehub beim Vorfahren (alle Regale)", "store_entry"),
    "store_release": ("Ablegen: Absenken zum Lösen (alle Regale)", "store_release"),
    "grab_below": ("Nehmen: Tiefe unter der Platte (alle Regale)", "grab_in"),
    "grab_out": ("Nehmen: Anheben beim Herausziehen (alle Regale)", "grab_lift"),
    "store_in": ("Ablegen: Höhe beim Hineinschieben (alle Regale)", "store_level"),
    "store_back": ("Ablegen: Abstand bis ganz drin (alle Regale)", "store_push"),
}

# Werte unter „Drucker & Regale → Greifer & Platte“: Wert → (Name, Vorgabe, Achse)
_MAGNET = {
    "magnet_store_z_mm": ("Einfahrhöhe beim Ablegen (Greifer & Platte)", motion.MAGNET_STORE_Z_MM, "z"),
    "magnet_lift_mm": ("Anheben beim Greifen (Greifer & Platte)", motion.MAGNET_LIFT_MM, "z"),
    "magnet_release_mm": ("Ablöse-Tiefe (Greifer & Platte)", motion.MAGNET_RELEASE_MM, "z"),
    "magnet_mag_lift_mm": ("Anheben am Magazin (Greifer & Platte)", motion.MAGNET_MAG_LIFT_MM, "z"),
    "magnet_y_clear_mm": ("Y-Vorposition (Greifer & Platte)", motion.MAGNET_Y_CLEAR_MM, "y"),
    "magnet_mag_y_clear_mm": ("Y-Vorposition Magazin (Greifer & Platte)", motion.MAGNET_MAG_Y_CLEAR_MM, "y"),
    "magnet_y_travel_mm": ("Reise-Y (Greifer & Platte)", motion.MAGNET_Y_TRAVEL_MM, "y"),
    "magnet_store_x_mm": ("X-Versatz beim Ablegen (Greifer & Platte)", 0.0, "x"),
}
_CLAMP = "Andruck-Weg (Greifer & Platte)"

_POINTS = {
    "eject": "{0} der Auswurf-Position von „{1}“",
    "load": "{0} der Einlege-Position von „{1}“",
    "move": "{0} der Warteposition vor „{1}“",
    "door_open": "{0} des Punkts „Tür öffnen“ von „{1}“",
    "door_close": "{0} des Punkts „Tür schließen“ von „{1}“",
}
_OP_POINTS = {"eject": ("eject",), "place": ("load",), "move_to_printer": ("move", "eject"),
              "open_door": ("door_open",), "close_door": ("door_close", "door_open")}


def _text(template: str, *params) -> dict:
    return {"template": template, "params": list(params)}


def _page(stage: str, row: str = "", rack=None, slot=None, printer=None) -> dict:
    """Sprungziel auf der Kalibrierungsseite."""
    return {"page": "kalibrierung", "stage": stage, "row": row,
            "rack": rack, "slot": slot, "printer": printer}


def _drucker(section: str) -> dict:
    return {"page": "drucker", "section": section}


class _Knob:
    """Ein Einstellwert: lesen, auf einer Kopie ändern, und wohin man dafür springt."""

    def __init__(self, ident, what, value, change, target, lo=-math.inf, hi=math.inf,
                 offset=False, measured=False, divisor=1):
        self.ident, self.what, self.value, self.change, self.target = ident, what, value, change, target
        self.lo, self.hi, self.offset, self.measured, self.divisor = lo, hi, offset, measured, divisor


def _set(*path):
    """Schreiber für einen Wert unter `path` in der Geometrie."""
    def change(h: dict, v: float) -> None:
        node = h
        for key in path[:-1]:
            node[key] = dict(node.get(key) or {})
            node = node[key]
        node[path[-1]] = v
    return change


def _rack_knobs(g: dict, axis: str, rack: int, slot: int) -> list:
    view = motion.for_rack(g, rack)
    compact, magnet = motion.is_compact(view), motion.gripper_motion(g) == "magnet"
    block = motion.rack_block(g, rack)
    here = _page("fine", "rack", rack, slot)
    name = {"x": _text("X-Position von Regal {0}", rack),
            "y": _text("Tiefe Y von Regal {0}", rack),
            "z": _text("Höhe von Fach 1 in Regal {0}", rack)}[axis]
    key = {"x": "x", "y": "y_engage", "z": "first_z"}[axis]
    out = [_Knob(f"rack_{axis}", name, block[key], _set("rack_geo", str(rack), key), here)]

    trim = motion._num(((g.get("slot_trim") or {}).get(f"{rack}-{slot}") or {}).get(axis))
    if axis in motion.SLOT_TRIM_MAX and trim:
        limit = motion.SLOT_TRIM_MAX[axis]
        out.append(_Knob(f"slot_trim_{axis}", _text("Fein-Korrektur {0} von Fach {1} in Regal {2}", axis.upper(), slot, rack),
                         trim, _set("slot_trim", f"{rack}-{slot}", axis),
                         _page("fine", "slot", rack, slot), -limit, limit))

    if compact and g.get("compact_path") is not None and motion.compact_path(g):
        path = motion.compact_path(g)
        for ident, (label, row) in _PATH.items():
            _d, lo, hi = motion.COMPACT_PATH[ident]
            out.append(_Knob(ident, _text(label), path[ident], _set("compact_path", ident),
                             _page("fine", row, rack, slot), lo, hi, offset=True))
    if compact and axis == "y" and motion.compact_entry(g) is not None:
        out.append(_Knob("compact_entry_mm", _text("Ablegen: Einlege-Weg vor dem Fach (alle Regale)"),
                         motion.compact_entry(g), _set("compact_entry_mm"),
                         _page("fine", "store_entry", rack, slot), 0.1, offset=True))
    if magnet:
        for ident, (label, default, own_axis) in _MAGNET.items():
            if own_axis == axis:
                out.append(_Knob(ident, _text(label), motion._num(g.get(ident), default), _set(ident),
                                 _drucker("common"), -math.inf if axis == "x" else 0.0, offset=True))
    elif axis == "x":
        out.append(_Knob("clamp_push_mm", _text(_CLAMP), motion._clamp_push(g), _set("clamp_push_mm"),
                         _drucker("common"), 0.0, offset=True))
    if axis == "z" and slot > 1:
        # Als Abstand von Fach zu Fach, wie die Seite ihn zeigt; gespeichert ist er ohne den Zuschlag.
        def change(h, v):
            _set("rack_geo", str(rack), "slot_gap")(h, round(v - motion.SLOT_Z_EXTRA, 3))

        out.append(_Knob("pitch", _text("Fachabstand von Regal {0} (gemessener Wert)", rack),
                         block["slot_gap"] + motion.SLOT_Z_EXTRA, change,
                         _page("fine", "pitch", rack, slot), 0.0, offset=True, measured=True, divisor=slot - 1))
    return out


def _printer_knobs(g: dict, op: str, axis: str, printer) -> list:
    blocks = motion.printer_list(g)
    pb = motion.printer_block(g, printer)
    index = next(i for i, b in enumerate(blocks) if b["id"] == pb["id"])
    door = pb.get("door") or {}
    out = []
    for point in _OP_POINTS.get(op, ()):
        node = door.get(point[5:]) if point.startswith("door_") else pb.get(point)
        if not node:
            continue

        def change(h, v, point=point):
            # Ausgeschrieben, damit auch der Alt-Block mit EINEM Drucker änderbar ist.
            h["printers"] = motion.printer_list(h)
            blk = h["printers"][index]
            if point.startswith("door_"):
                blk["door"] = {**blk["door"], point[5:]: {**blk["door"][point[5:]], axis: v}}
            else:
                blk[point] = {**blk[point], axis: v}

        out.append(_Knob(f"{point}_{axis}", _text(_POINTS[point], axis.upper(), pb["name"]),
                         motion._num(node.get(axis)), change, _page("fine", point, printer=pb["id"])))
    if axis == "x" and op in ("eject", "place") and motion.gripper_motion(g) != "magnet":
        out.append(_Knob("clamp_push_mm", _text(_CLAMP), motion._clamp_push(g), _set("clamp_push_mm"),
                         _drucker("common"), 0.0, offset=True))
    return out


def _excess(p: dict) -> float:
    """Um wie viel liegt das Ziel außerhalb? 0 bei Meldungen ohne Achswert."""
    if p.get("code") == "axis_above_limit":
        return p["value"] - p["limit"]
    if p.get("code") == "axis_below_zero":
        return -p["value"]
    return 0.0


def _instance(p: dict) -> tuple:
    return tuple(p.get(k) for k in ("code", "axis", "op", "printer", "rack", "slot"))


def _errors(problems: list) -> dict:
    out = {}
    for p in problems:
        if p.get("severity") == "error":
            out[_instance(p)] = max(_excess(p), out.get(_instance(p), 0.0))
    return out


class _Solver:
    def __init__(self, g: dict, local):
        self.g, self.local, self._before = g, local, None

    def before(self) -> dict:
        if self._before is None:
            self._before = _errors(gc.all_problems(self.g, cap=10_000))
        return self._before

    def gone(self, h: dict, p: dict) -> bool:
        """Ist genau diese Meldung weg, ohne dass woanders etwas schlechter wird?"""
        try:
            if self.local is not None:
                left = self.local(h)
            elif p.get("op"):
                # Alle geprüften Fächer dieses Regals, sonst „behebt“ eine Fein-Korrektur
                # nur das eine Fach, das gerade in der Meldung steht.
                left = [q for q in gc.all_problems(h, cap=10_000)
                        if (q.get("op"), q.get("rack"), q.get("printer")) == (p.get("op"), p.get("rack"), p.get("printer"))]
            else:
                left = [q for q in gc._structure_problems(h)
                        if (q.get("rack"), q.get("printer")) == (p.get("rack"), p.get("printer"))]
        except ValueError:
            return False            # mit diesem Wert lässt sich die Fahrt gar nicht bauen
        if any(q.get("code") == p.get("code") and q.get("axis") == p.get("axis") for q in left):
            return False
        before = self.before()
        return all(key in before and excess <= before[key] + 1e-6
                   for key, excess in _errors(gc.all_problems(h, cap=10_000)).items())

    def solve(self, p: dict, knob: _Knob, need: float) -> dict | None:
        """Kleinste Änderung dieses Werts, die die Meldung behebt. Die Richtung ergibt sich
        aus dem Nachrechnen: Bei „Absenken“ oder „Einlege-Weg“ ist sie umgekehrt."""
        need /= knob.divisor
        sizes = dict.fromkeys((math.ceil(need * 100 - 1e-6) / 100, math.ceil(need * 10 - 1e-6) / 10))
        for size in sizes:
            for delta in (-size, size):
                new = round(knob.value + delta, 3)
                if size <= 0 or not knob.lo <= new <= knob.hi:
                    continue
                h = deepcopy(self.g)
                knob.change(h, new)
                if self.gone(h, p):
                    return {"id": knob.ident, "what": knob.what, "value": round(knob.value, 3), "new": new,
                            "delta": round(new - knob.value, 3), "target": knob.target}
        return None


def _lock_hint(solver: _Solver, p: dict) -> dict | None:
    """„Fach sperren“ nur nennen, wenn die Meldung damit wirklich verschwindet."""
    rack, slot = p.get("rack"), p.get("slot")
    if not slot or slot == motion.magazine_slot(motion.for_rack(solver.g, rack)):
        return None
    h = deepcopy(solver.g)
    h["off_slots"] = [*(h.get("off_slots") or []), f"{rack}-{slot}"]
    if not solver.gone(h, p):
        return None
    return problem("fix_lock_slot", "hint",
                   "Oder Fach {0} in Regal {1} sperren, dann fährt die Farm es nicht an.", [slot, rack])


def _ordered(g: dict, p: dict, knobs: list) -> list:
    """Wahrscheinlichsten Wert zuerst (siehe Modulkopf)."""
    axis, rack = p["axis"], p.get("rack")
    if rack:
        x, y, z, _ = motion.slot_position(g, rack, p["slot"])
        rest = {"x": x, "y": y, "z": z}[axis]
    else:
        points = [k for k in knobs if not k.offset]
        rest = points[0].value if points else None
    top = gc.limits_from(g).get(axis)
    offset_first = rest is not None and rest >= 0 and (top is None or rest <= top)

    def rank(k: _Knob):
        if k.measured:
            return 3
        if k.ident.startswith("slot_trim"):
            return -1       # sie hat allein gereicht: Nur dieses eine Fach liegt daneben
        return 0 if k.offset == offset_first else 1
    return sorted(knobs, key=rank)


def _gcode(g: dict, p: dict) -> dict | None:
    """Wo der eigene G-code dieser Operation steht (None = es gibt keinen)."""
    op = p.get("op")
    if not op or op in ("approach", "park") or not motion.op_override(g, op, p.get("printer")):
        return None
    if op in motion.PRINTER_OPS:
        return _drucker(motion.printer_block(g, p.get("printer"))["id"])
    return _drucker("common")


def _axis_fix(solver: _Solver, p: dict) -> dict:
    g, op, axis = solver.g, p.get("op"), p["axis"]
    rack = p.get("rack")
    if rack:
        knobs = _rack_knobs(g, axis, rack, p["slot"])
        spot = _page("fine", "rack", rack, p["slot"])
    else:
        knobs = _printer_knobs(g, op, axis, p.get("printer"))
        spot = knobs[0].target if knobs else _page("test")
    found, measured = [], []
    for knob in _ordered(g, p, knobs):
        if len(found) >= MAX_SHOWN:
            break
        step = solver.solve(p, knob, _excess(p))
        if step:
            (measured if knob.measured else found).append(step)
    # Der gemessene Fachabstand ist höchstens Alternative, nie der erste Vorschlag.
    if found:
        found = (found + measured)[:MAX_SHOWN]
    hints = []
    lock = _lock_hint(solver, p) if rack else None
    if lock:
        hints.append(lock)
    if p["code"] == "axis_above_limit":
        hints.append(problem("fix_check_limit", "hint",
                             "Passt die Achsgrenze {0} {1} mm nicht zum Gerät, sie unter Drucker & Regale "
                             "neu vom Gerät holen.", [axis.upper(), f"{p['limit']:g}"]))
    gcode = _gcode(g, p)
    note = None
    if not found:
        note = (problem("fix_own_gcode", "hint",
                        "Das Ziel steht in deinem eigenen G-code, kein Einstellwert ändert es. Dort anpassen.")
                if gcode else
                problem("fix_unknown", "hint",
                        "Kein einzelner Wert behebt das. Die Werte an dieser Stelle prüfen."))
    target = found[0]["target"] if found else gcode or spot
    return {"first": found[0] if found else None, "more": found[1:], "hints": hints,
            "note": note, "target": target}


def _structure_fix(solver: _Solver, p: dict) -> dict | None:
    """Meldungen, die für sich schon unmöglich sind. Nur wo eine Zahl ehrlich folgt, eine Zahl."""
    g, code, rack, printer = solver.g, p.get("code"), p.get("rack"), p.get("printer")
    push = motion._clamp_push(g)
    knobs, need, note, target = [], 0.0, None, None
    if code == "rack_too_close_to_home" and rack:
        need = push - motion.rack_x(g, rack)
        knobs = [k for k in _rack_knobs(g, "x", rack, 1) if k.ident in ("rack_x", "clamp_push_mm")]
        target = _page("fine", "rack", rack, 1)
    elif code == "printer_too_close_to_limit":
        limit = gc.limits_from(g).get("x")
        need = motion._num((motion.printer_block(g, printer).get("eject") or {}).get("x")) + push - limit
        knobs = _printer_knobs(g, "eject", "x", printer)
        target = _page("fine", "eject", printer=printer)
    elif code == "y_engage_behind_pullback" and rack:
        pull = motion._num((g.get("storage") or {}).get("y_pullback_limit"))
        need = pull - motion.rack_block(g, rack)["y_engage"] + 0.1
        knobs = [k for k in _rack_knobs(g, "y", rack, 1) if k.ident == "rack_y"]
        target = _page("fine", "rack", rack, 1)
    elif code == "no_rack_gap" and rack:
        note, target = "Eines der beiden Regale neu einmessen.", _page("fine", "rack", rack, 1)
    elif code == "printers_same_x":
        note, target = "Die Auswurf-Position eines der beiden Drucker neu einmessen.", \
            _page("fine", "eject", printer=printer)
    elif code == "no_slot_step" and rack:
        note, target = "Den Fachabstand neu messen.", _page("racks", "pitch", rack)
    elif code == "compact_entry_missing":
        note, target = "Den Einlege-Punkt einmessen.", _page("store", "entry")
    elif code == "compact_needs_magnet":
        note, target = "Im Setup-Assistenten den Magnet-Greifer wählen.", {"page": "setup"}
    else:
        return None
    found = [s for s in (solver.solve(p, k, need) for k in knobs) if s]
    if not found and not note:
        note = "Kein einzelner Wert behebt das. Die Werte an dieser Stelle prüfen."
    return {"first": found[0] if found else None, "more": found[1:], "hints": [],
            "note": problem("fix_note", "hint", note) if note and not found else None,
            "target": found[0]["target"] if found else target}


def add_fixes(g: dict, errors: list, local=None) -> list:
    """Jeder roten Meldung `fix` anhängen: {first, more, hints, note, target}.

    `first`/`more`: {id, what, value, new, delta, target}. `local(geometrie)` prüft, ob eine
    abgelehnte Einzelfahrt mit geänderten Werten durchginge; ohne sie zählt die Operation."""
    g = motion.merge_defaults(g or {})
    solver = _Solver(g, local)
    for n, p in enumerate(errors):
        if n >= MAX_SOLVED:
            break
        if p.get("code") in ("axis_above_limit", "axis_below_zero"):
            p["fix"] = _axis_fix(solver, p)
        elif p.get("code") == "relative_move_unchecked":
            p["fix"] = {"first": None, "more": [], "hints": [],
                        "note": problem("fix_note", "hint",
                                        "Den eigenen G-code auf absolute Werte (G90) umschreiben."),
                        "target": _gcode(g, p) or _drucker("common")}
        else:
            fix = _structure_fix(solver, p)
            if fix:
                p["fix"] = fix
    return errors


def with_fixes(g: dict, check: dict) -> dict:
    """Ergebnis von check_geometry, an den Fehlern um die Vorschläge ergänzt."""
    add_fixes(g, check["errors"])
    return check
