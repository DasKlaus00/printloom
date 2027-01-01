"""Kompakt-Regal: was die Fachwahl über den Weg des Arms wissen muss, und warum kein Fach frei ist.

rack_logic kennt nur die Regal-Daten. Wie hoch der Arm beim Einlegen wirklich kommt und wo die
Fächer in Millimetern liegen, steht in der Geometrie. `planning` hängt beides als `_room` an eine
KOPIE der Regal-Daten, für Fachwahl, Vorschau und die Prüfungen vor der Fahrt. Diese Kopie wird nie
gespeichert. Ohne FastAPI, liest und schreibt nichts.
"""
import logging
import math

from app.services import forecast, geometry_check, geometry_store, rack_logic, storage
from app.services import ottoeject_motion as motion

logger = logging.getLogger(__name__)


def planning(data: dict, geom: dict) -> dict:
    """Regal-Daten samt `_room`. Unverändert, wenn es kein Kompakt-Regal gibt oder das Einlegen mit
    eigenem G-code fährt: Dann kennt niemand den Hub, und es gilt, was eingestellt ist."""
    if not data or not rack_logic.any_compact(data) or motion.op_override(geom, "store"):
        return data
    try:
        # Bauart und Fachzahl gelten so, wie sie in DIESEN Regal-Daten stehen.
        geom = dict(geom)
        motion.apply_rack_config(geom, data)
        rest = {}
        for r in rack_logic.rack_numbers(data):
            if not rack_logic.is_compact(rack_logic.rack_cfg(data, r)):
                continue
            rest[r] = {s: motion.slot_position(geom, r, s)[2]
                       for s in range(1, rack_logic.slots_of(data, r) + 1)}
        return {**data, "_room": {**motion.compact_moves(geom), "rest": rest}}
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        logger.warning(f"Compact rack heights not readable from the geometry: {e}")
        return data


def planned(data: dict) -> dict:
    """`planning` mit der gespeicherten Geometrie, für Stellen ohne eigene (leere Platten im
    Regal). Nur lesen. Ist sie unlesbar, bleibt es bei den Regeln in ganzen Fächern."""
    if not data or "_room" in data or not rack_logic.any_compact(data):
        return data
    try:
        geom = motion.merge_defaults(geometry_store.load_raw())
    except (storage.BrokenFile, OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        logger.warning(f"Compact rack heights not readable, geometry unreadable: {e}")
        return data
    return planning(data, geom)


def grip_text(slot: str, other: str) -> str:
    """Meldung zu rack_logic.compact_grip_problem (Regal, Handfahrt, Farm)."""
    if other == "top":
        return f"Über Fach 1 ist nicht genug frei, um die Platte aus Fach {slot} anzuheben"
    return (f"Fach {slot}: Was in Fach {other} liegt, reicht zu weit herauf, der Greifer passt nicht "
            "unter die leere Platte")


def room_text(problem: tuple, slot: str) -> str:
    """Meldung zu rack_logic.compact_room_problem vor dem Auswerfen und Einlagern. Die Sätze
    übersetzt die Oberfläche über ihre Muster (faultHelp.trFarmText)."""
    code, other = problem
    return {
        "above": f"Fach {other} ist zu nah darüber, um den Druck in Fach {slot} zu legen",
        "above_unknown": f"Höhe des Drucks unbekannt und Fach {other} darüber ist belegt — "
                         f"nicht in Fach {slot} gelegt",
        "top": f"Über Fach 1 ist nicht genug frei, um den Druck in Fach {slot} zu legen",
        "top_unknown": f"Höhe des Drucks unbekannt — nicht in Fach {slot} gelegt",
        "floor": f"So tief kann der Arm beim Lösen nicht absenken (Fach {slot})",
        "below": f"Fach {other} darunter reicht zu weit herauf, der Greifer käme beim Lösen in "
                 f"Fach {slot} dagegen",
        "top_limit": f"Fach {slot}: Hier passen höchstens {other} mm, sonst stößt der Druck über dem obersten Fach an",
        "top_limit_unknown": "Höhe des Drucks unbekannt, und über dem obersten Fach ist nur begrenzt Platz — "
                             f"nicht in Fach {slot} gelegt",
        "below_unknown": f"Was in Fach {other} liegt, hat keine bekannte Höhe — nicht in Fach {slot} gelegt",
    }[code]


# ── Warum ist kein Fach frei? ────────────────────────────────────────────────

def _free_run(data: dict, rack: int, taken: set) -> list:
    """Die längste Folge freier Fächer eines Regals (Fachnummern aufsteigend)."""
    view = rack_logic.rack_cfg(data, rack)
    slots = data.get("slots") or {}
    # Wohin ein liegender Druck ragt, ist nicht frei.
    reserved = rack_logic.reserved_source_slots(data) | set(forecast.covered(data))
    best, run = [], []
    for s in range(1, rack_logic.slots_of(view, rack) + 1):
        key = f"{rack}-{s}"
        entry = slots.get(key) or {}
        free = key not in taken and key not in reserved and not entry.get("empty_plate") \
            and entry.get("status", "free") in ("free", "ready")
        run = run + [s] if free else []
        if len(run) > len(best):
            best = run
    return best


def _numbers(run: list) -> str:
    return f"{run[0]}–{run[-1]}" if len(run) > 2 else ", ".join(map(str, run))


def rack_reasons(data: dict, height_mm: float, taken: set, real_mm=None) -> list:
    """Je Regal, das Drucke aufnimmt, ein Satz als Vorlage mit Werten (geometry_check.problem):
    benötigte Fächer am Stück und was frei ist."""
    out = []

    def say(code, template, *params):
        out.append(geometry_check.problem(code, "warning", template, params))

    for r in rack_logic.rack_numbers(data):
        if not rack_logic.takes_prints(data, r):
            continue
        view = rack_logic.rack_cfg(data, r)
        if all(rack_logic.is_off(data.get("slots"), r, s)
               for s in range(1, rack_logic.slots_of(view, r) + 1)):
            say("rack_off", "Regal {0}: gesperrt", r)
            continue
        fit = rack_logic.storable(height_mm, view, real_mm)
        if not fit["ok"]:
            say("too_tall", "Regal {0}: zu hoch, hier passen höchstens {1} mm", r, math.floor(fit["max_height_mm"] + 1e-6))
            continue
        if rack_logic.is_compact(view):
            need = rack_logic.compact_span(height_mm, view, new=True)
        else:
            need = rack_logic.slots_needed(height_mm, rack_logic.slot_height_of(view, r),
                                           rack_logic.tolerance_of(data))
        run = _free_run(data, r, taken)
        if rack_logic.is_compact(view) and rack_logic.only_top_limit_blocks(view, r, height_mm, taken):
            say("top_limit", "Regal {0}: Über dem obersten Fach ist nur Platz für {1} mm. So tief, wie der "
                             "Druck liegen müsste, ist kein Fach frei", r, round(rack_logic.compact_top_space(view), 1))
        elif not run:
            say("none_free", "Regal {0}: Braucht {1} Fächer am Stück, frei ist keines", r, need)
        elif len(run) == 1 and need > 1:
            say("one_free", "Regal {0}: Braucht {1} Fächer am Stück, frei ist 1 (Fach {2})", r, need, run[0])
        elif len(run) < need:
            say("too_few", "Regal {0}: Braucht {1} Fächer am Stück, frei sind {2} (Fach {3})",
                r, need, len(run), _numbers(run))
        else:
            # Platz wäre genug, eine Regel verbietet ihn (nur angehängt, Platte darüber, Greifer).
            template = "Regal {0}: Braucht {1} Fächer am Stück. Frei ist Fach {2}, dort darf der Druck aber nicht hin (Abstand zu dem, was darüber oder darunter liegt)"
            say("unusable", template, r, need, _numbers(run))
    return out


def _takeable(data: dict, height_mm: float, taken: set, real_mm=None):
    """Ein fertiger Druck im Kompakt-Regal, dessen Entnahme wirklich Platz schafft → {slot,
    file_name} oder None. Nur Kompakt: Beim Magazin-Regal zählte die Entnahme eine Platte gut."""
    done = []
    for key, s in (data.get("slots") or {}).items():
        if not isinstance(s, dict) or s.get("status") != "done":
            continue
        rack, fach = (int(x) for x in key.split("-"))
        if rack <= rack_logic.rack_count(data) and rack_logic.is_compact(rack_logic.rack_cfg(data, rack)):
            done.append((rack, -fach, key))
    for _, _, key in sorted(done):
        entry = data["slots"][key]
        after = {**data, "slots": {**data["slots"], key: {**entry, "status": "free", "empty_plate": False,
                                                          "object_height_mm": None}}}
        if rack_logic.store_slot(after, height_mm, taken, real_mm=real_mm):
            return {"slot": key, "file_name": entry.get("file_name") or ""}
    return None


def full_help(data: dict, height_mm: float, taken: set, waiting: list = (), real_mm=None) -> dict:
    """„Kein Fach frei“ erklärt: {height_mm, racks, take, swap}. `waiting`: [(Job-Nummer, Höhe, Höhe
    ohne Zuschlag)] der anderen wartenden Drucke; swap nennt den ersten, der jetzt passt."""
    swap = next((job for job, h, real in waiting
                 if h and h > 0 and rack_logic.store_slot(data, h, taken, real_mm=real)), None)
    return {"height_mm": round(float(height_mm), 1), "racks": rack_reasons(data, height_mm, taken, real_mm),
            "take": _takeable(data, height_mm, taken, real_mm), "swap": swap}
