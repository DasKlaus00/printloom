"""Wohin gehört die leere Platte nach einer Entnahme?

Ohne Magazin trägt Printloom nach „Entnommen“ keine Leerplatte von selbst ein: Sonst griffe der
Arm nach einer Platte, die niemand eingelegt hat. Stattdessen zählen die offenen Platten mit
(`plates_open` in den Regal-Daten), und hier steht das Fach, in das die nächste gehört.

Die Prüfregeln für eine Leerplatte stehen nur hier (`plate_problem`), auch PUT /slots fragt sie.
Rechnet nur und schreibt nichts. Für die Millimeter liest es die Geometrie (store_room.planned).
"""
from app.services import forecast, rack_logic, store_room


def plate_problem(data: dict, slot_id: str) -> str | None:
    """Warum in diesem Fach keine leere Platte liegen kann, oder None."""
    return _plate_problem(store_room.planned(data), slot_id)


def _plate_problem(data: dict, slot_id: str) -> str | None:
    """plate_problem mit schon ergänzten Regal-Daten (store_room.planned liest die Geometrie)."""
    rack, fach = (int(x) for x in slot_id.split("-"))
    view = rack_logic.rack_cfg(data, rack)
    if rack_logic.magazine_slot_of(view) > 0:
        return "Leerplatten-Markierung gibt es nur im Aufbau ohne Magazin (alle Fächer = Lagerfächer)"
    if not rack_logic.holds_empty_plates(data, rack):
        return f"Regal {rack} ist nicht für leere Platten vorgesehen (Setup → Regal)"
    if data["slots"][slot_id].get("status", "free") != "free":
        return f"Fach {slot_id} ist nicht frei — dort liegt keine leere Platte"
    if not rack_logic.is_compact(view):
        return None
    below = rack_logic.compact_covered(data, gap=1).get(slot_id)
    if below and slot_id not in rack_logic.compact_covered(data):
        return (f"Fach {slot_id}: Bis dicht darunter reicht der Druck aus Fach {below[0]}, der Greifer "
                "passt nicht dazwischen — ein höheres Fach nehmen")
    if below:
        grund = "dessen Höhe unbekannt ist" if below[1] is None else f"der {below[1]:g} mm hoch ist"
        return f"Fach {slot_id}: Darunter liegt in Fach {below[0]} ein Druck, {grund} — dort liegt keine leere Platte"
    if rack_logic.compact_below_taken(data, rack, fach):
        return (f"Fach {slot_id}: Das Fach darunter ist belegt, der Greifer passt nicht dazwischen — "
                "ein höheres Fach nehmen")
    other = rack_logic.compact_grip_problem(view, rack, fach, set(rack_logic.compact_pickable(data)))
    return store_room.grip_text(slot_id, other) if other else None


def places(data: dict) -> list:
    """Fächer, in die leere Platten eingelegt werden, in dieser Reihenfolge. Leer: Die Anlage
    holt nur aus Magazinen, dann gibt es weder Zielfach noch offene Platten."""
    def supply(r):
        return (rack_logic.holds_empty_plates(data, r)
                and rack_logic.magazine_slot_of(rack_logic.rack_cfg(data, r)) <= 0)

    order = [(r, s) for r, s in rack_logic.compact_fill_order(data) if supply(r)]
    if rack_logic.is_mixed(data):
        # compact_fill_order nennt dort nur Kompakt-Regale; Original-Regale ohne Magazin folgen.
        order += [(r, s) for r in reversed(rack_logic.rack_numbers(data))
                  if supply(r) and not rack_logic.is_compact(rack_logic.rack_cfg(data, r))
                  for s in range(1, rack_logic.slots_of(data, r) + 1)]
    return order


def open_count(data: dict) -> int:
    """Offene (noch einzulegende) Platten. Alte Daten ohne den Zähler: 0. Nie mehr, als es
    Fächer für leere Platten gibt."""
    try:
        n = int(data.get("plates_open", 0))
    except (TypeError, ValueError, OverflowError):
        return 0
    return max(0, min(n, len(places(data))))


def _in_the_way(data: dict, rack: int, fach: int) -> bool:
    """Nähme eine Platte hier einem reservierten Druck den Platz zum Einlagern?"""
    view = rack_logic.rack_cfg(data, rack)
    for key, slot in data["slots"].items():
        r, s = (int(x) for x in key.split("-"))
        if r != rack or slot.get("status") != "printing":
            continue
        height = rack_logic.stored_height(slot.get("object_height_mm"))
        if rack_logic.is_compact(view):
            # Dieselbe Prüfung, die die Farm vor dem Einlagern stellt, mit der Platte am Platz.
            probe = {**data, "slots": {**data["slots"],
                                       f"{rack}-{fach}": {**data["slots"][f"{rack}-{fach}"], "empty_plate": True}}}
            after = rack_logic.store_blocker(rack_logic.rack_cfg(probe, rack), rack, s, height)
            if after and after != rack_logic.store_blocker(view, rack, s, height):
                return True
        elif height:
            # Eine Platte direkt über dem Druck lässt ihm nur den Stapel-Anteil.
            slot_h, tol = rack_logic.slot_height_of(data, rack), rack_logic.tolerance_of(data)
            needed = rack_logic.slots_needed(height, slot_h, tol)
            if fach == s + needed and not rack_logic.fits_below(height, needed, True, slot_h, tol,
                                                                rack_logic.stacked_pct_of(data)):
                return True
    return False


def target(data: dict) -> str | None:
    """Fach für die nächste leere Platte oder None: keins frei, ohne Prüfung zu verletzen."""
    data = store_room.planned(data)      # einmal, nicht je Kandidat
    covered = forecast.covered(data)
    for r, s in places(data):
        key = f"{r}-{s}"
        slot = data["slots"].get(key)
        if (slot is None or slot.get("empty_plate") or key in covered
                or _plate_problem(data, key) or _in_the_way(data, r, s)):
            continue
        return key
    return None


def view(data: dict) -> dict:
    """Die beiden Felder für GET /rack-manager/."""
    n = open_count(data)
    return {"plates_open": n, "plate_target": target(data) if n else None}
