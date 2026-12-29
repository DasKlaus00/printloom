"""Wie hoch darf ein Druck sein, damit der Arm ihn holen kann?

Nach dem Druck fährt das Bett auf eine feste Höhe (Vorgabe Z200), dort holt der Arm die
Platte. Ist der Druck höher, drückt diese Fahrt ihn gegen den Druckkopf. Bis v1.1.102
prüfte das niemand. Gedruckt werden darf er trotzdem; die Farm fährt danach nichts und
wartet, bis ihn jemand herausnimmt.
"""
import re
from typing import Optional

from app.services import homing_3mf

DEFAULT_MM = 200.0

_MOVE = re.compile(r'^\s*G0*[01](?!\d)', re.IGNORECASE)
_Z = re.compile(r'Z(-?\d*\.?\d+)', re.IGNORECASE)


def _lowest_z(gcode: str) -> Optional[float]:
    """Kleinstes absolut angefahrenes Z. Relative Fahrten (G91) nennen keine Höhe."""
    absolute, found = True, []
    for line in str(gcode or "").splitlines():
        code = line.split(";", 1)[0].upper()
        if "G90" in code or "G91" in code:
            absolute = "G90" in code
        m = _Z.search(code) if absolute and _MOVE.match(code) else None
        if m:
            found.append(float(m.group(1)))
    return min(found) if found else None


HOMING_Z = _lowest_z(homing_3mf.homing_gcode_klipper())


def bed_target(step: dict) -> Optional[float]:
    """Auf welches Z fährt dieser Schritt das Bett? None = er bewegt es nicht (bekannt)."""
    t = step.get("type")
    if t == "bambu_move":
        return float(int(step.get("z", 200) or 200))       # wie autofarm._exec_step
    if t == "send_homing_file":
        return HOMING_Z
    if t == "gcode":
        return _lowest_z(step.get("value"))
    return None


def limit_mm(setting, cycle: list) -> float:
    """Größte Druckhöhe, bei der die Farm die Platte selbst holt: die eingestellte Grenze,
    aber nie mehr, als die Bettfahrten nach dem Druck wirklich Platz lassen."""
    steps = [s for s in cycle or [] if not s.get("disabled")]
    wait = next((i for i, s in enumerate(steps) if s.get("type") == "wait_print"), None)
    targets = [bed_target(s) for s in (steps[wait + 1:] if wait is not None else [])]
    try:
        base = float(setting)
    except (TypeError, ValueError):
        base = DEFAULT_MM
    if not base > 0:
        base = DEFAULT_MM
    return min([base] + [z for z in targets if z is not None])
