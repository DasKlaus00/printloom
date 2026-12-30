"""Anlagen und Fahrten, deren G-code festgehalten ist (fixtures/arm_fast_golden.json,
aufgenommen vor den schnelleren Armfahrten)."""
from app.services import ottoeject_motion as m

RACKS = {"1": {"x": 543, "y_engage": 342, "first_z": 15, "slot_gap": 25},
         "2": {"x": 293, "y_engage": 342, "first_z": 15, "slot_gap": 25}}
BASE = {"racks": 2, "storage_slots": 6, "rack_geo": RACKS,
        "printers": [{"id": "printer-1", "name": "P", "enclosed": True,
                      "eject": {"x": 1067, "y": 343, "z": 20}, "load": {"x": 1067, "y": 343, "z": 20},
                      "door": {"open": {"x": 720, "y": 280, "z": 85, "d": 356.6},
                               "close": {"x": 1065, "y": 0, "z": 85, "d": 356.6}}}]}
COMPACT = {**BASE, "gripper": "magnet", "rack_type": "compact", "magazine": False,
           "compact_entry_mm": 150,
           "rack_geo": {k: {**v, "first_z": 345, "slot_gap": 0} for k, v in RACKS.items()}}

GEOMETRIES = {
    "clamp": BASE,
    "magnet": {**BASE, "gripper": "magnet"},
    "compact": COMPACT,
    "compact_path": {**COMPACT, "compact_path": {"on": True}},
}
CALLS = [("grab", {"rack": 1, "slot": 1}), ("grab", {"rack": 2, "slot": 3}),
         ("grab_magazine", {"rack": 1}), ("store", {"rack": 2, "slot": 3}),
         ("open_door", {}), ("close_door", {}), ("eject", {}), ("place", {}),
         ("move_to_printer", {}), ("approach", {"rack": 1, "slot": 2}),
         # Mit bekanntem Y des leeren Arms (kürzeres Zurückziehen)
         ("move_to_printer", {"empty_y": 100}), ("approach", {"rack": 1, "slot": 2, "empty_y": 100}),
         ("approach", {"rack": 1, "slot": 2, "empty_y": 300})]


def scripts(extra=None) -> dict:
    out = {}
    for name, geom in GEOMETRIES.items():
        for op, kw in CALLS:
            if op == "grab_magazine" and geom.get("rack_type") == "compact":
                continue
            key = f"{name} {op} {kw.get('rack', '')}-{kw.get('slot', '')}"
            if "empty_y" in kw:
                key += f" y{kw['empty_y']}"
            out[key] = m.build_op({**geom, **(extra or {})}, op, check=False, **kw).split("\n")
    return out
