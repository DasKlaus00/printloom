"""Wohin kommen die nächsten Drucke, und woher holt der Arm die leeren Platten?

Spielt die Warteschlange auf einer Kopie der Regal-Daten durch, mit denselben Regeln wie die
Farm (rack_logic). Reihenfolge wie im Zyklus: erst die leere Platte holen, dann das Fach wählen.
Eine Vorhersage: Nimmt jemand Platten heraus oder ändert die Reihenfolge, stimmt sie nicht mehr
und wird neu gerechnet. Rechnet nur, liest und schreibt nichts.
"""
import copy

from app.services import rack_logic
from app.services.farm_queue import ACTIVE

# Warum ein Job kein Fach bekommt. Die Oberfläche übersetzt.
FULL = "rack_full"            # Druck wartet im Drucker, bis Platz ist
LATER = "after_full"          # erst danach entscheidet sich, wohin
TOO_TALL = "too_tall"         # passt in kein Regal, wird nicht gedruckt
BY_HAND = "by_hand"           # der Arm holt ihn nicht
NO_HEIGHT = "height_unknown"


def covers(data: dict, slot: str, height_mm, new: bool = False) -> list:
    """Fächer über `slot`, in die ein Druck dieser Höhe hineinragt. `new`: Er wird erst
    eingelegt (rack_logic.compact_new_clearance)."""
    rack, s = (int(x) for x in str(slot).split("-"))
    view = rack_logic.rack_cfg(data, rack)
    if height_mm is None:       # unlesbar: Wie weit er reicht, weiß niemand
        above = range(1, s) if rack_logic.is_compact(view) else range(s + 1, rack_logic.slots_of(data, rack) + 1)
        return [k for k in (f"{rack}-{i}" for i in above) if k in (data.get("slots") or {})]
    if height_mm <= 0:
        return []
    if rack_logic.is_compact(view):
        keys = [f"{rack}-{s - i}" for i in range(1, rack_logic.compact_span(height_mm, view, new))]
    else:
        n = rack_logic.slots_needed(height_mm, float(view.get("slot_height_mm") or 50),
                                    rack_logic.tolerance_of(data))
        keys = [f"{rack}-{s + i}" for i in range(1, n)]
    return [k for k in keys if k in (data.get("slots") or {})]


def covered(data: dict) -> dict:
    """{Fach: Fach des Drucks, der hineinragt} für alles, was im Regal liegt, gedruckt wird oder
    dort liegen kann. Beim Kompakt-Regal dieselbe Rechnung, nach der Platten und Drucke ihren
    Platz bekommen: Bis v1.1.104 fehlten hier belegte Fächer, das Regal sah darüber leer aus."""
    out = {k: v[0] for k, v in rack_logic.compact_covered(data).items()} if rack_logic.any_compact(data) else {}
    for key, s in (data.get("slots") or {}).items():
        if not isinstance(s, dict) or s.get("status", "free") in ("free", "ready", rack_logic.OFF):
            continue
        if not rack_logic.is_compact(rack_logic.rack_cfg(data, int(key.split("-")[0]))):
            for k in covers(data, key, rack_logic.stored_height(s.get("object_height_mm"))):
                out.setdefault(k, key)
    return out


def heights_after(jobs: list, limit_mm: float = None, height_of=None) -> list:
    """Höhen der wartenden Drucke, die ins Regal kommen, in ihrer Reihenfolge, für die gemeinsame
    Fachwahl. Ohne bekannte Höhe, zurückgestellt oder nur von Hand zu entnehmen: nicht dabei."""
    out = []
    for job in jobs:
        h = float(job.get("object_height_mm") or 0)
        by_hand = limit_mm is not None and height_of is not None and height_of(job) > limit_mm
        if job.get("status") == "pending" and not job.get("deferred") and h > 0 and not by_hand:
            out.append(h)
    return out[:rack_logic.PLAN_PRINTS]


def _take_plate(data: dict) -> dict:
    """Die nächste leere Platte aus der Kopie nehmen → {source, magazine, plate}."""
    if rack_logic.empty_plate_count(data) <= 0:
        return {"plate": False, "source": None, "magazine": False}
    rack, slot, magazine = rack_logic.plate_source(data)
    key = f"{rack}-{slot}"
    entry = data["slots"].get(key)
    if not magazine and isinstance(entry, dict) and entry.get("empty_plate"):
        entry["empty_plate"] = False
    else:
        data["magazine_counts"][rack - 1] -= 1
    return {"plate": True, "source": key, "magazine": bool(magazine)}


def plan(data: dict, jobs: list, *, plate_ready: bool = False, limit_mm: float = None,
         full: str = "wait", height_of=None) -> dict:
    """→ {"jobs": [{id, slot, covers, plate, source, magazine, reason}], "missing_plates", "no_slot", "full"}

    `plate_ready`: Für den ersten Job liegt schon eine leere Platte im Greifer oder Drucker.
    `full`: was die Farm bei vollem Regal tut (Strategie). „defer" und „skip" machen mit dem
    nächsten Job weiter, sonst wartet dieser Druck im Drucker und alles danach auch.
    `height_of`: Höhe des Drucks auf dem Bett, gemessen an `limit_mm` (was der Arm holt)."""
    data = copy.deepcopy(data)
    out, waiting = [], False
    for index, job in enumerate(jobs):
        status = job.get("status")
        slot = str(job.get("slot") or "")
        if status not in (*ACTIVE, "pending"):
            continue
        # „done“: schon eingelagert, der Job wird erst nach den restlichen Schritten fertig gemeldet.
        if status in ACTIVE and (data["slots"].get(slot) or {}).get("status") in ("printing", "done"):
            plate_ready = False
            out.append({"id": job.get("id"), "slot": slot, "covers": covers(data, slot, rack_logic.stored_height(job.get("object_height_mm")), new=True),
                        "plate": True, "source": None, "magazine": False, "reason": None})
            continue
        height = float(job.get("object_height_mm") or 0)
        row = {"id": job.get("id"), "slot": None, "covers": [], "plate": True, "source": None,
               "magazine": False, "reason": None}
        out.append(row)
        by_hand = limit_mm is not None and height_of is not None and height_of(job) > limit_mm
        if waiting:
            row["reason"] = LATER
            continue
        real = rack_logic.real_height(job, height)
        if height > 0 and not by_hand and not rack_logic.storable(height, data, real)["ok"]:
            row["reason"] = TOO_TALL           # die Farm lässt ihn aus, bevor sie etwas holt
            continue
        if height <= 0 and not by_hand:
            row["reason"] = NO_HEIGHT          # ebenso
            continue
        before = (copy.deepcopy(data), plate_ready) if full == "defer" else None
        if plate_ready:
            plate_ready = False
        else:
            row.update(_take_plate(data))
        if by_hand:
            row["reason"] = BY_HAND
            continue
        target = rack_logic.store_slot(data, height, upcoming=heights_after(jobs[index + 1:], limit_mm, height_of),
                                       real_mm=real)
        if target is None:
            row["reason"] = FULL
            if full == "defer":
                data, plate_ready = before
                row.update(plate=True, source=None, magazine=False)
            waiting = full not in ("defer", "skip")
            continue
        row.update(slot=target, covers=covers(data, target, height, new=True))
        data["slots"][target].update(status="done", object_height_mm=height)
    return {"jobs": out, "missing_plates": sum(not r["plate"] for r in out),
            "no_slot": sum(r["reason"] in (FULL, LATER) for r in out), "full": full}
