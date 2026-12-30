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


def _homes_z(line: str) -> bool:
    """G28 ohne Achsen oder mit Z, in jeder Reihenfolge."""
    m = re.match(r'\s*G28(?!\d)(.*)', line.split(";", 1)[0], re.IGNORECASE)
    axes = set(re.findall(r'[XYZ]', m.group(1).upper())) if m else {"X"}
    return not axes or "Z" in axes


def homes_bed(step: dict) -> bool:
    """Referenziert dieser Schritt das Bett? G28 ohne Achsen oder mit Z hebt es bis zur Düse."""
    return step.get("type") == "send_homing_file" or (step.get("type") == "gcode" and any(
        _homes_z(z) for z in str(step.get("value") or "").splitlines()))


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


_ONLY_Z = re.compile(r'G90|G0*[01](?:\s*[ZF]\d*\.?\d+)+')


def only_lowers_bed(step: dict) -> bool:
    """Senkt dieser Schritt eindeutig nur das Bett? Verlangt wird mindestens die übliche
    Übergabehöhe (DEFAULT_MM): Wo das Bett nach dem Druck steht, weiß niemand, ein kleineres
    Ziel kann es heben. Referenzieren, relative Fahrten, andere Achsen und jede sonstige Zeile
    zählen nicht."""
    t = step.get("type")
    if t == "gcode":
        lines = [z.split(";", 1)[0].strip().upper() for z in str(step.get("value") or "").splitlines()]
        if not all(_ONLY_Z.fullmatch(z) for z in lines if z):
            return False
    elif t != "bambu_move":
        return False
    try:
        target = bed_target(step)
    except (TypeError, ValueError):
        return False             # der Schritt selbst meldet den ungültigen Wert
    return target is not None and target >= DEFAULT_MM


def risky_after_print(cycle: list) -> bool:
    """Fährt der Zyklus das Bett, solange der Druck noch darauf steht, auf eine Art, deren Höhe
    niemand prüfen kann? Referenzieren hebt es bis zur Düse, relative Fahrten (G91) nennen kein Ziel."""
    after = False
    for s in cycle or []:
        if s.get("disabled"):
            continue
        t = s.get("type")
        if t == "wait_print":
            after = True
        elif after and str(s.get("value") or "").strip().lower().startswith("eject"):
            return False
        elif after and (homes_bed(s) or (t == "gcode" and _relative_z(s.get("value")))):
            return True
    return False


def _relative_z(gcode) -> bool:
    relative = False
    for line in str(gcode or "").splitlines():
        code = line.split(";", 1)[0].upper()
        if "G90" in code or "G91" in code:
            relative = "G91" in code
        if relative and _MOVE.match(code) and _Z.search(code):
            return True
    return False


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
