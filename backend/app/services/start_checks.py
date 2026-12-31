"""Prüfungen vor dem ersten Schritt eines Farm- oder Stresstest-Starts.

Geprüft wird nur, was wirklich gefahren wird: Ein Fehler in einer ungenutzten
Vorlage (z. B. Tür bei Geräte-Macros) darf eine laufende Anlage nicht aussperren.
Und unlesbar heißt nicht in Ordnung: Was sich nicht erzeugen oder prüfen lässt,
ist ein Fehler.
"""
import math

from app.services import end_height, geometry_check, rack_logic, stress_test, store_room
from app.services import ottoeject_motion as motion

# Fach-Fahrten, die Werte des Regals brauchen
_RACK_OPS = ("grab", "grab_magazine", "store")


def step_op(step: dict, kind_of):
    t, v = step.get("type"), str(step.get("value") or "")
    if t == "app_op":
        return motion.canon_op(v)
    return motion.canon_op(kind_of(v)) if t == "macro" and kind_of(v) else None


def driven_ops(steps: list, geom: dict, printer, kind_of) -> set:
    """Operationen, die die Farm aus diesen Schritten als Printloom-G-code fährt.
    `steps` sind die aktiven Schritte, `kind_of` erkennt die Art eines Geräte-Macros."""
    ops = set()
    for st in steps:
        op = step_op(st, kind_of)
        if op and (st.get("type") == "app_op" or motion.op_uses_gcode(geom, op, printer)):
            ops.add(op)
    if motion.only_gcode(geom):     # Greifen und Ablegen fahren dort immer als G-code
        ops |= {"grab", "store"}
    return ops


def calls_for(ops: set, geom: dict) -> list:
    """(op, Regal, Fach) für JEDES Fach, das die Farm vergeben oder anfahren kann. Gesperrte
    fährt sie nicht an; wird eines im Lauf freigegeben, prüft rack_manager es dort.

    Bewusst alle statt nur der gerade freien: Ein unerreichbares Fach fiele sonst
    erst mit der fertigen Platte im Greifer auf."""
    source, target, calls = [], [], []
    off = set(geom.get("off_slots") or [])
    for r in motion.real_racks(geom):
        view, content = motion.for_rack(geom, r), motion.content_of(geom, r)
        mag = motion.magazine_slot(view)
        stock = [s for s in range(1, int(view.get("storage_slots") or 0) + 1)
                 if s != mag and f"{r}-{s}" not in off]
        if content != rack_logic.CONTENT_PRINTS:
            # ohne Magazin liegen die leeren Platten in den Lagerfächern
            source += [(None, r, mag)] if mag > 0 else [("grab", r, s) for s in stock]
        if content != rack_logic.CONTENT_EMPTY:
            target += [(r, s) for s in stock]
    for op in sorted(ops):
        if op in ("grab", "grab_magazine"):
            calls += [(fixed or op, r, s) for fixed, r, s in source]
        elif op == "store":
            calls += [(op, r, s) for r, s in target]
        else:
            calls.append((op, 1, 1))
    return calls


def _count_variants(geom: dict, op: str) -> list:
    """Beim Klemm-Greifer hängt die Magazin-Höhe vom Füllstand ab: eine und volle
    Belegung prüfen, damit nicht der zufällige Bestand beim Start entscheidet."""
    if op not in ("grab", "grab_magazine") or not any(
            motion.magazine_slot(motion.for_rack(geom, r)) > 0 for r in motion.real_racks(geom)):
        return [geom]
    from app.services import rack_store
    data = rack_store.load()
    full = max([1, *data.get("magazine_counts", []), *data.get("magazine_defaults", [])])
    n = len(motion.rack_numbers(geom))
    return [{**geom, "magazine_counts": [c] * n} for c in (1, full)]


def motion_problems(geom: dict, calls: list, printer) -> list:
    """Meldungen (Text) zu allen Fahrten, die nicht gefahren werden können. Je
    Operation und Achse nur die erste, sonst wären es hunderte."""
    found = {}
    for op, rack, slot in calls:
        for g in _count_variants(geom, op):
            try:
                script = motion.build_op(g, op, rack=rack, slot=slot, check=False, printer=printer)
                problems = geometry_check.check_script(script, g, op, rack, slot, printer)
            except Exception as e:     # nicht erzeugbar = nicht in Ordnung
                found.setdefault((op, None), f"„{op}“ (Regal {rack}, Fach {slot}) "
                                             f"ist nicht erzeugbar: {e}")
                continue
            for p in problems:
                if p.get("severity") == "error":
                    found.setdefault((op, p.get("axis") or p.get("code")), p["message"])
    return list(found.values())


def structure_problems(geom: dict, ops: set, printer) -> list:
    """Strukturfehler der Geometrie, die eine gefahrene Operation betreffen."""
    pb = motion.printer_block(geom, printer)
    builtin_rack = any(op in ops and not motion.op_override(geom, op) for op in _RACK_OPS)
    out = []
    for p in geometry_check.check_geometry(geom).get("errors") or []:
        code = p.get("code")
        if p.get("op"):
            continue            # Achsfehler: motion_problems prüft die echten Fahrten
        if code in ("rack_too_close_to_home", "printer_too_close_to_limit"):
            continue            # trifft nur die eingebaute Bewegung, siehe Achsprüfung
        if code == "printers_same_x":
            if pb.get("name") not in p.get("params", []) or not ops & set(motion.PRINTER_OPS):
                continue
        elif not str(code).startswith("compact_") and not builtin_rack:
            continue
        out.append(p["message"])
    return out


PLATE_AND_AIR_MM = rack_logic.PLATE_AND_AIR_MM


def _gap_above(geom: dict, rack: int, slot=None) -> float:
    """Abstand zum Fach darüber samt Feinkorrektur einzelner Fächer; ohne `slot` der kleinste."""
    n = int(motion.for_rack(geom, rack).get("storage_slots") or 1)
    z = [motion.slot_position(geom, rack, s)[2] for s in range(1, n + 1)]
    gaps = [a - b for a, b in zip(z, z[1:])]
    if slot is not None:
        return gaps[int(slot) - 2] if 2 <= int(slot) <= n else math.inf
    return min(gaps, default=math.inf)


def grab_problem(geom: dict, data: dict, op: str, rack, slot, removable=None):
    """Vor einem einzelnen Griff im Kompakt-Regal: Stößt die Platte beim Anheben an die darüber,
    oder passt der Greifer nicht darunter? → Text oder None. `removable` wie bei
    rack_logic.compact_grip_problem: Die Farm holt die Platten darunter vorher (None), von Hand
    und beim Einmessen bleiben sie liegen (leere Menge)."""
    rack, slot = int(rack), int(slot)
    if op not in ("grab", "grab_magazine") or not rack_logic.is_compact(rack_logic.rack_cfg(data, rack)) or motion.op_override(geom, op):
        return None
    if rack_logic.slot_has_plate(rack, slot - 1, (data or {}).get("slots") or {}) \
            and not fits_under_plate(geom, rack, "grab", slot):
        return lift_text(rack)
    view = rack_logic.rack_cfg(store_room.planning(data, geom), rack)
    other = rack_logic.compact_grip_problem(view, rack, slot, removable)
    return store_room.grip_text(f"{rack}-{slot}", other) if other else None


def store_problem(geom: dict, data: dict, op: str, rack, slot):
    """Vor einem einzelnen Ablegen im Kompakt-Regal: Passt die Platte mit dem Hub unter die
    darüber, und ist darunter Platz für den Greifer, der sich beim Lösen absenkt? Dieselbe Regel
    wie in der Farm (nie direkt über etwas Liegendes). → Text oder None."""
    rack, slot = int(rack), int(slot)
    if op != "store" or not rack_logic.is_compact(rack_logic.rack_cfg(data, rack)) or motion.op_override(geom, op):
        return None
    if rack_logic.slot_has_plate(rack, slot - 1, (data or {}).get("slots") or {}) \
            and not fits_under_plate(geom, rack, "store", slot):
        return STORE_LIFT.format(rack)
    if rack_logic.slot_has_plate(rack, slot + 1, (data or {}).get("slots") or {}):
        return STORE_BELOW.format(f"{rack}-{slot}")
    view = rack_logic.rack_cfg(store_room.planning(data, geom), rack)
    if rack_logic.compact_gap_values(view):         # gemessen: Millimeter wie in der Farm
        problem = rack_logic.compact_room_problem(view, rack, slot, rack_logic.PLATE_MM)
        return store_room.room_text(problem, f"{rack}-{slot}") if problem else None
    below = rack_logic.compact_covered(data, gap=1).get(f"{rack}-{slot}")
    return STORE_COVERED.format(f"{rack}-{slot}", below[0]) if below else None


STORE_BELOW = ("Fach {0}: Das Fach darunter ist belegt, der Greifer passt nicht dazwischen — "
               "ein höheres Fach nehmen")
STORE_COVERED = ("Fach {0}: Bis dicht darunter reicht der Druck aus Fach {1}, der Greifer passt nicht "
                 "dazwischen — ein höheres Fach nehmen")
STORE_LIFT = ("Regal {0}: Der Arm hebt beim Ablegen zu hoch an, die Platte stieße an die darüber "
              "(Kalibrierung, Ablegen)")


def lift_text(r: int) -> str:
    return (f"Regal {r}: Der Arm hebt beim Holen zu hoch an, die Platte stieße an die "
            "darüber (Kalibrierung, „Platte aufnehmen“)")


def fits_under_plate(geom: dict, rack: int, op: str, slot=None) -> bool:
    """Bleibt beim Holen oder Ablegen Luft, wenn im Fach darüber eine Platte liegt?"""
    lift = motion.compact_moves(geom)["grab" if op == "grab" else "hub"]
    return lift + PLATE_AND_AIR_MM <= round(_gap_above(geom, rack, slot), 3)


def lift_problems(geom: dict, data: dict, ops: set = None) -> list:
    """Geholt wird die unterste leere Platte, über ihr liegt die nächste. Ein zu großer Hub
    drückte sie dagegen."""
    if ops is not None and not ops & {"grab", "grab_magazine"}:
        return []
    out = []
    for r in motion.real_racks(geom):
        view = rack_logic.rack_cfg(data, r)
        if not rack_logic.is_compact(view) or motion.content_of(geom, r) == rack_logic.CONTENT_PRINTS:
            continue
        if not fits_under_plate(geom, r, "grab"):
            out.append(lift_text(r))
    return out


def rack_problems(geom: dict, data: dict, ops: set = None) -> list:
    """Verschieden gebaute Regale: Was die Achsprüfung nicht sehen kann. `ops`: was gefahren
    wird (None = auch Regale). Fahren Geräte-Makros, zählen unsere Regal-Werte nicht.

    Eine Verwechslung der Bauart bleibt oft innerhalb der Achsen (eine Original-Ablage fährt
    am Kompakt-Regal zwei Platten zu hoch ein). Darum muss hier alles belegt sein."""
    if not rack_logic.is_mixed(data):
        if ops is not None and not ops & {"grab", "grab_magazine", "store"}:
            return []
        # Auch lauter gleiche Regale: Nach einem Umbau gelten die alten Werte nicht mehr.
        out = [f"Regal {r} ist noch nicht eingemessen (Kalibrierung)"
               for r in motion.real_racks(geom) if r in (geom.get("remeasure") or [])]
        # Regal-Datei und Geometrie werden nacheinander gespeichert: Bricht es dazwischen ab,
        # plante die Farm mit einem anderen Abstand, als der Arm fährt.
        wrong = next((p for r in motion.real_racks(geom) if (p := _pitch_problem(geom, data, r))), None)
        return out or ([wrong] if wrong else lift_problems(geom, data, ops))
    out = []
    if motion.gripper_motion(geom) != "magnet":
        out.append("Verschieden gebaute Regale gehen nur mit dem Magnet-Greifer")
    if not geometry_check.limits_known(geometry_check.limits_from(geom)):
        out.append("Achsgrenzen unbekannt — im Drucker-Tab „Grenzen vom Gerät holen“")
    racks = motion.real_racks(geom)
    if not any(rack_logic.takes_prints(data, r) for r in racks):
        out.append("Kein Regal nimmt Drucke auf")
    if not any(rack_logic.holds_empty_plates(data, r) for r in racks):
        out.append("In keinem Regal liegen leere Platten")
    store_z = motion._magnet_z(geom)[1]
    for r in racks:
        if f"rack:{r}" not in (geom.get("calibrated") or {}) or r in (geom.get("remeasure") or []):
            out.append(f"Regal {r} ist noch nicht eingemessen (Kalibrierung)")
            continue
        driven = _driven_pitch(geom, r)
        if not rack_logic.is_compact(rack_logic.rack_cfg(data, r)) and driven < store_z + 4:
            out.append(f"Regal {r}: Fachabstand {driven:g} mm ist zu klein für ein Original-Regal, "
                       f"die Platte fährt {store_z:g} mm über dem Fach ein")
        wrong = _pitch_problem(geom, data, r)
        if wrong:
            out.append(wrong)
    return out or lift_problems(geom, data, ops)


def _driven_pitch(geom: dict, r: int) -> float:
    return motion.rack_block(geom, r)["slot_gap"] + motion.SLOT_Z_EXTRA


def _pitch_problem(geom: dict, data: dict, r: int):
    """Passt der geplante Platz je Fach zu dem Abstand, den der Arm fährt? Kompakt genau;
    beim Original-Regal darf der Arm weiter fahren als geplant, nie enger."""
    planned, driven = rack_logic.slot_height_of(data, r), _driven_pitch(geom, r)
    compact = rack_logic.is_compact(rack_logic.rack_cfg(data, r))
    if planned <= driven + 0.5 and (not compact or planned >= driven - 0.5):
        return None
    return (f"Regal {r}: Der Platz je Fach ist mit {planned:g} mm eingetragen, "
            f"der Arm fährt aber {driven:g} mm von Fach zu Fach")


def door_at_eject(seq_new: list, seq_next: list, geom: dict, printer, kind_of):
    """Wird hinter „Tür schließen“ ohne „Tür öffnen“ ausgeworfen?

    → "block" (eingebauter Auswurf, der Zusammenstoß ist sicher), "warn" (Macro oder
    eigener G-code öffnet womöglich selbst) oder None. Die aktiven Schritte werden in
    Listenreihenfolge durchlaufen: Arm-Schritte laufen auch in ∥-Gruppen so, und an
    Tür und Auswurf wirkt ⏱ nicht. Der Zyklus zählt zweimal (Zustand vom Vor-Job)."""
    pb = motion.printer_block(geom, printer)
    if not pb.get("enclosed"):
        return None
    closed = unsure = False
    result = None
    for st in [*seq_new, *seq_next, *seq_next]:
        t = st.get("type")
        op = step_op(st, kind_of)
        ours = bool(op) and (t == "app_op" or motion.op_uses_gcode(geom, op, printer))
        override = ours and bool(motion.op_override(geom, op, printer))
        maybe = bool((st.get("condition") or {}).get("check"))
        if op in ("close_door", "open_door"):
            if ours and not override and not pb.get("door"):
                continue        # ohne Tür-Positionen bewegt die Printloom-Op nichts
            if op == "close_door":
                closed, unsure = True, maybe
            elif maybe:
                unsure = True
            else:
                closed = False
        elif op == "eject" and closed:
            if ours and not override and not unsure:
                return "block"
            result = "warn"
        elif closed and (t == "klipper_gcode" or (t == "macro" and not op and str(
                st.get("value") or "").strip().upper() not in ("OTTOEJECT_HOME", "PARK_OTTOEJECT"))):
            unsure = True       # könnte die Tür öffnen
    return result


def door_with_plate(seq_new: list, seq_next: list, geom: dict, printer, kind_of):
    """Der erste Schritt, der die Tür mit einer Platte am Magnet-Greifer bewegt (sein Name), sonst
    None. Geprüft wird die eingebaute Bewegung. Hinter einem unbekannten Macro oder eigenem
    G-code ist offen, was der Greifer hält: Dann entscheidet das Tor vor der Fahrt."""
    if motion.gripper_motion(geom) != "magnet" or not motion.printer_block(geom, printer).get("door"):
        return None
    for steps in (seq_new, seq_next):
        holds = False
        for st in steps:
            t, op = st.get("type"), step_op(st, kind_of)
            if (st.get("condition") or {}).get("check"):
                if op in ("grab", "grab_magazine", "eject"):
                    holds = False
                    continue
            if op in ("grab", "grab_magazine", "eject"):
                holds = True
            elif op in ("place", "load", "store") or t == "klipper_gcode" or (t == "macro" and not op and str(
                    st.get("value") or "").strip().upper() not in ("OTTOEJECT_HOME", "PARK_OTTOEJECT")):
                holds = False
            elif holds and op in ("open_door", "close_door") \
                    and (t == "app_op" or motion.op_uses_gcode(geom, op, printer)) \
                    and not motion.op_override(geom, op, printer):
                return "Tür öffnen" if op == "open_door" else "Tür schließen"
    return None


def bed_homed_under_print(cycle: list, kind_of):
    """Der erste Schritt, der das Bett referenziert, solange der fertige Druck darauf steht,
    als (Nummer im Editor, Schritt), sonst None. `cycle` mit abgeschalteten Schritten, damit
    die Nummer stimmt.

    G28 hebt das Bett bis zur Düse, der Druck führe dagegen. Hinter einem unbekannten Macro
    oder eigenem Arm-G-code endet die Suche: Es könnte ausgeworfen haben, und auf Verdacht
    darf eine laufende Anlage nicht ausgesperrt werden (dafür bleibt die Warnung im Log)."""
    printed = False
    for nr, st in enumerate(cycle or [], 1):
        if st.get("disabled"):
            continue
        t, op = st.get("type"), step_op(st, kind_of)
        if t == "wait_print":
            printed = True
        elif printed and end_height.homes_bed(st):
            return nr, st
        elif printed and (op == "eject" or t == "klipper_gcode" or (t == "macro" and not op and str(
                st.get("value") or "").strip().upper() not in ("OTTOEJECT_HOME", "PARK_OTTOEJECT"))):
            return None
    return None


def stress_calls(geom: dict, printer, moves: list, include_printer: bool) -> list:
    """Alle Fahrten des geplanten Stresstests."""
    around = stress_test.printer_ops(geom, printer) if include_printer else ()
    calls = []
    if include_printer and stress_test.has_door(geom, printer):
        calls += [("open_door", 1, 1), ("close_door", 1, 1)]
    for m in moves:
        if "to_rack" not in m:
            continue
        calls.append(("grab_magazine" if m.get("from_magazine") else "grab",
                      m["from_rack"], m["from_slot"]))
        calls += [(op, 1, 1) for op in around]
        calls.append(("store", m["to_rack"], m["to_slot"]))
    return calls
