"""Regale umbauen: Bauart und Inhalt je Regal ändern, Regal-Datei und Geometrie gemeinsam.

Beide Dateien kennen den Fachabstand (Regal: Platz je Druck, Geometrie: Fahrweg). Wer nur
eine schreibt, lässt den Arm mit einem anderen Abstand fahren, als die Farm plant. Diese
Datei rechnet und schreibt; Prüfungen auf laufende Farm gehören in den Router.
"""
import copy
import logging

from app.services import geometry_store, rack_logic, rack_store
from app.services import ottoeject_motion as motion

logger = logging.getLogger(__name__)


def rebuilt_geometry(raw: dict | None, before: dict, after: dict) -> dict:
    """Geometrie nach dem Umbau. Nur Regale, deren Bauart oder Fachhöhe sich ändert, bekommen
    neue Werte; bei neuer Bauart verlieren sie Messung und Fach-Korrekturen (motion.expand)."""
    old = motion.expand(motion.apply_rack_config(motion.merge_defaults(raw), before))
    known = {r for r in motion.real_racks(old)}
    kind = {r: motion.is_compact(motion.for_rack(old, r)) for r in motion.rack_numbers(old)}
    g = motion.expand(motion.apply_rack_config(motion.merge_defaults(old), after))
    for r in motion.real_racks(g):
        height = rack_logic.slot_height_of(after, r)
        compact = rack_logic.is_compact(rack_logic.rack_cfg(after, r))
        new_kind = r not in known or kind[r] != compact
        if not new_kind and (not compact or height == rack_logic.slot_height_of(before, r)):
            continue        # Original: Fachhöhe (Platz) und Fahrweg sind zwei Werte
        default = motion.DEFAULT_GEOMETRY["storage"]
        # Kompakt: Die Fachhöhe IST der Fahrweg. Original: Vorgabe der Halterung bis zur Messung.
        gap = round(height - motion.SLOT_Z_EXTRA, 2) if compact else float(default["slot_gap"])
        block = {**g["rack_geo"][str(r)], "slot_gap": gap}
        if new_kind:
            # Fach 1 wechselt die Seite: Die alte Höhe wäre für ein Original-Regal die Decke.
            block["first_z"] = float(default["first_z_flat"])
        elif r not in g["remeasure"]:
            # Die Höhe von Fach 1 ist vom gemessenen Fach mit dem alten Abstand gerechnet.
            g["remeasure"] = sorted([*g["remeasure"], r])
        g["rack_geo"][str(r)] = block
        g["calibrated"].pop(f"pitch:{r}", None)
    return g


def _strictest_top_limit(data: dict) -> dict:
    """Wieder alle Regale gleich: Über dem obersten Fach gilt dann für alle die strengste Angabe
    („zu“ oder die kleinste Höhengrenze). Mit den Abweichungen verschwände sie sonst, und der
    nächste hohe Druck stieße an. Auch „Kein Regal“ zählt: Gleich heißt, es ist wieder eines."""
    views = [v for r in rack_logic.rack_numbers(data) if rack_logic.is_compact(v := rack_logic.rack_cfg(data, r))]
    limits = [v["compact_top_limit_mm"] for v in views if v.get("compact_top_limit_mm") is not None]
    out = {"compact_top_limit_mm": min(limits)} if limits else {}
    if any(not rack_logic.compact_top_open(v) for v in views):
        out["compact_top_open"] = False
    return out


def rebuild(overrides: dict, geometry_path: str, num_racks=None) -> dict:
    """`overrides` ist der ganze neue Stand (leer = wieder alle gleich). → Regal-Daten.
    Beide Dateien oder keine. RackShrinkConflict bei belegten Fächern, ValueError bei Unsinn."""
    saved = None
    try:
        with rack_store.edit() as data:
            before = copy.deepcopy(data)
            size = {} if num_racks is None else {"num_racks": num_racks}
            if not overrides:
                size.update(_strictest_top_limit(before))
            rack_store.apply_config(data, {"rack_overrides": overrides, **size})
            if not overrides:
                # Die strengste Angabe steht jetzt bei den gemeinsamen Werten. Gemerkte einzelne
                # machten die Regale später von selbst wieder verschieden.
                data.pop("compact_tops_kept", None)
            raw = geometry_store.load_raw(geometry_path)
            g = rebuilt_geometry(raw, before, data)
            if rack_logic.is_mixed(data) and rack_logic.any_compact(data) and motion.gripper_motion(g) != "magnet":
                raise ValueError("Verschieden gebaute Regale gehen nur mit dem Magnet-Greifer")
            saved = raw, geometry_store.save(g, geometry_store.revision(raw), geometry_path)
    except Exception:
        # Hat inzwischen jemand anderes die Geometrie gespeichert, bleibt dessen Stand (Conflict).
        if saved:
            geometry_store.save(saved[0] or {}, saved[1], geometry_path)
            logger.error("Rack rebuild: rack file not writable, geometry restored")
        raise
    return data
