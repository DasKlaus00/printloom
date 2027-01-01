"""OTTOeject steuern: Notaus, Makros, G-code, Einmessen, Geometrie.

Alles, was den Arm bewegt, geht über `_klipper(db, bewegt=True)` — dort sitzt die
Notaus-Sperre. Bis v1.1.34 beachtete nur der Makro-Knopf einen ausgelösten Notaus;
Joggen, G-code und die Drucker-Tab-Bewegungen fuhren trotzdem los.
"""
import asyncio
from typing import Optional
import logging
import math
import re
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Header, Response
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.models import Device, PrinterType
from app.schemas.schemas import MacroExecutionRequest, MacroExecutionResponse
from app.services import arm_owner
from app.services import geometry_check as _geometry_check
from app.services import ottoeject_motion as _motion
from app.services import forecast as _forecast
from app.services import arm_accel, printer_guard, printer_link, rack_logic, rack_store, start_checks
from app.services import storage as _storage

logger = logging.getLogger(__name__)

router = APIRouter()

# Eine Quelle: geometry_store.PATH (Alias, damit Tests den Pfad weiter setzen können).
from app.services import geometry_store as _geometry_store  # noqa: E402
GEOMETRY_PATH = _geometry_store.PATH

NOTAUS_AKTIV = ("Notaus aktiv — erst „Betrieb fortsetzen“ (Steuerung), dann wieder bewegen.")

# Geräte-Makros, die der Steuerungs-Tab direkt auslösen darf.
VALID_MACROS = {
    "GRAB_FROM_SLOT_1", "GRAB_FROM_SLOT_2", "GRAB_FROM_SLOT_3",
    "GRAB_FROM_SLOT_4", "GRAB_FROM_SLOT_5", "GRAB_FROM_SLOT_6",
    "STORE_TO_SLOT_1", "STORE_TO_SLOT_2", "STORE_TO_SLOT_3",
    "STORE_TO_SLOT_4", "STORE_TO_SLOT_5", "STORE_TO_SLOT_6",
    "OPEN_DOOR_BAMBU_X_ONE_C", "CLOSE_DOOR_BAMBU_X_ONE_C",
    "EJECT_FROM_BAMBULAB_X_ONE_C", "LOAD_ONTO_BAMBULAB_X_ONE_C",
    "OTTOEJECT_HOME", "PARK_OTTOEJECT", "TEST_STORAGE_RACK_CONFIGURATION"
}

# Drucker-Macros mit den Positionen eines Bambu X1C (im OTTOeject hinterlegt). Ohne
# Bambu-Drucker fährt der Arm damit an eine Stelle, an der kein solcher Drucker steht —
# beim Snapmaker U1 in dessen Rahmen. Die Farm sperrte sie für den U1 seit v1.1.87,
# die Steuerung erst seit v1.1.89.
BAMBU_PRINTER_MACROS = {"OPEN_DOOR_BAMBU_X_ONE_C", "CLOSE_DOOR_BAMBU_X_ONE_C",
                        "EJECT_FROM_BAMBULAB_X_ONE_C", "LOAD_ONTO_BAMBULAB_X_ONE_C"}
NO_BAMBU_FOR_MACRO = ("Makro {0} fährt die Positionen eines Bambu-Druckers, es ist aber keiner "
                      "eingerichtet. Für den Snapmaker U1 die Positionen im Drucker-Tab einmessen "
                      "und dort testen.")

# Geräte-Makros mit den Fachhöhen des Original-Regals. Beim Kompakt-Regal führen sie
# mitten in die Platte darüber (siehe ottoeject_motion.op_uses_gcode).
OLD_RACK_MACROS = {m for m in VALID_MACROS
                   if m.startswith(("GRAB_FROM_SLOT_", "STORE_TO_SLOT_"))
                   } | {"TEST_STORAGE_RACK_CONFIGURATION"}
# Operationen, bei denen der Arm in den Drucker oder an seine Tür greift. „move_to_printer"
# fehlt mit Absicht: Es endet zurückgezogen (y_pullback_limit) vor dem Drucker, und die
# Farm fährt es als Vorstart, während noch gedruckt wird (autofarm._wait_print).
PRINTER_TOUCHING_KINDS = ("eject", "place", "open_door", "close_door")
ASSIGN_DEVICE_HINT = "Gerät im Drucker-Tab zuordnen, dann zählt nur dieser Drucker."

NO_OLD_RACK_MACRO = ("Makro {0} kennt nur lauter gleiche Original-Regale — Platten im "
                     "Drucker-Tab holen und ablegen.")


# ── Klipper / Moonraker ──────────────────────────────────────────────────────
_NUM = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)"
# Ganze Zeile ohne Leerzeichen: Klipper liest auch „G1 X10Y50" als Y-Fahrt.
_XZ_LINE = re.compile(rf"(?:G9[01]|M400|M220S{_NUM}|G[01](?:[XZF]{_NUM})*)?", re.IGNORECASE | re.ASCII)


def _only_xz(script: str) -> bool:
    """Reine X-/Z-Schritte? Alles andere (Makros, Y, Homing, nicht Lesbares) kann
    ändern, was der Greifer hält."""
    return all(_XZ_LINE.fullmatch("".join(line.split(";", 1)[0].split()))
               for line in script.splitlines())


# Zeilen ohne Fahrt, z. B. der Tempo-Knopf im Drucker-Tab.
_STILL_LINE = re.compile(rf"(?:G9[01]|M400|M220S{_NUM})?", re.IGNORECASE | re.ASCII)


def _move_lines(script: str) -> list:
    lines = ("".join(line.split(";", 1)[0].split()) for line in script.splitlines())
    return [line for line in lines if not _STILL_LINE.fullmatch(line)]


def _moves(script: str) -> bool:
    return bool(_move_lines(script))


def _klipper(db: Session, bewegt: bool = False, greift: bool = True, faehrt: bool = True,
             bucht: bool = True) -> Device:
    """Der OTTOeject. `bewegt=True` für alles, was den Arm fahren lässt: dann ist
    ein ausgelöster Notaus ein Grund abzulehnen (409) — auch wenn Klipper selbst
    den Notaus gar nicht bestätigt hat. `bucht=False`: nur prüfen, es wird noch nichts gesendet."""
    klipper = db.query(Device).filter(Device.device_type == PrinterType.KLIPPER).first()
    if not klipper:
        raise HTTPException(400, "Klipper / OTTOeject nicht konfiguriert")
    if bewegt and not klipper.is_active:
        raise HTTPException(409, NOTAUS_AKTIV)
    if bewegt:
        from app.routers import autofarm
        if faehrt and autofarm._farm.get("arm_check"):
            raise HTTPException(409, arm_owner.UNCHECKED)
        # Nur einer bewegt den Arm: Farm und Stresstest gehen über arm_access,
        # Handfahrten hier vorbei. Darum hier fragen, wer den Arm gerade hat.
        from app.routers import autofarm
        grund = autofarm.motion_owner()
        if grund:
            raise HTTPException(409, grund)
        if not bucht:
            return klipper
        if autofarm._farm.get("running") and autofarm._farm.get("paused"):
            # Eine Handfahrt in der Pause verschiebt den Arm: Die Farm referenziert
            # vor ihrer nächsten Bewegung, statt von der alten Position auszugehen.
            autofarm.mark_position_unknown("Handfahrt während Pause")
            # Und ob die Hand eine Platte geholt oder abgelegt hat, weiß Printloom
            # nicht: Greifer „unbekannt", das Greif-Tor fragt vor dem nächsten Griff.
            autofarm.note_pause_move()
        elif greift and not autofarm._farm.get("running"):
            # Gestoppt mit Platte: Nach der Handfahrt stimmt „leer aus Fach X" nicht mehr
            # sicher, „Zurücklegen" darf darauf nicht fahren.
            arm = autofarm._farm.get("arm") or {}
            if arm.get("holding", "none") not in ("none", "unknown"):
                autofarm._set_arm("unknown", arm.get("from", ""), arm.get("job_id"))
        if faehrt:
            autofarm.hand_move()
    return klipper


async def _assert_printer_free(db: Session, device_id=None,
                               types=printer_link.FARM_PRINTER_TYPES,
                               zuordnen: bool = False) -> None:
    """Handfahrt IN den Drucker (Auswerfen, Einlegen, Bambu-Makros) nur, wenn er laut
    FRISCHEM Status frei ist; unbekannt ist nicht frei (printer_guard). Bis v1.1.93
    fuhr der Arm auch in einen laufenden Direktdruck. Ohne `device_id` (Block keinem
    Gerät zugeordnet) muss jeder Drucker der Typen frei sein: Welcher an der Stelle
    steht, ist dann unbekannt. Die Farm ruft das nicht, sie hat ihr eigenes Tor.
    `zuordnen`: Die Operation gehört zu einem Drucker-Block; ohne passendes Gerät sagt
    die Ablehnung, wie man es zuordnet.

    Danach muss der Aufrufer `_klipper(db, bewegt=True)` rufen: Während des Wartens
    kann ein Notaus oder ein Farm-Start gekommen sein."""
    from app.routers import autofarm
    # Notaus und belegter Arm zuerst: Sonst stünde hier der Druckerzustand als Grund.
    if not _klipper(db).is_active:
        raise HTTPException(409, NOTAUS_AKTIV)
    grund = autofarm.motion_owner()
    if grund:
        raise HTTPException(409, grund)
    devices = db.query(Device).filter(Device.device_type.in_(types)).all()
    assigned = [d for d in devices if device_id is not None and str(d.id) == str(device_id)]
    devices = assigned or devices
    loop = asyncio.get_running_loop()
    for device in devices:
        state = await loop.run_in_executor(printer_link.executor, printer_guard.live_state, device)
        grund = printer_guard.busy_reason(state)
        if grund:
            text = f"{device.name}: {grund}"
            if zuordnen and not assigned:
                text = f"{text}. {ASSIGN_DEVICE_HINT}"
            raise HTTPException(409, text)
    db.expire_all()      # sonst sähe die Sitzung einen neuen Notaus nicht


def _base(klipper: Device) -> str:
    return f"http://{klipper.ip_address}:{klipper.port}"


_estops = 0      # Notaus-Zähler dieses Programmlaufs: Ein Senden, das vorher begann, entfällt


def estop_count() -> int:
    return _estops


def _assert_still_allowed(estops: int, script: str) -> None:
    """Unmittelbar vor dem Senden, ohne await danach: Notaus oder ein inzwischen gestarteter
    Ablauf während der Prüfungen davor."""
    if not _moves(script):
        return
    if _estops != estops:
        raise HTTPException(409, NOTAUS_AKTIV)
    from app.routers import autofarm
    grund = autofarm.motion_owner()
    if grund:
        raise HTTPException(409, grund)


async def _assert_arm_ours(base: str, claim: bool = False, lenient: bool = False) -> None:
    """Nur EIN Printloom steuert den Arm (services/arm_owner). `claim`: unmittelbar vor dem
    Senden. `lenient`: Vorab-Prüfung vor der eigenen Buchung; ist Moonraker nicht
    erreichbar, meldet das der eigentliche Zugriff."""
    from app.routers import autofarm
    try:
        await arm_owner.require(base, claim=claim, moves=claim,
                                farm_running=bool(autofarm._farm.get("running")))
    except arm_owner.ArmUnreachable as e:
        if not lenient:
            raise HTTPException(e.status, str(e))
    except arm_owner.ArmRefused as e:
        if isinstance(e, arm_owner.ArmUnchecked):
            autofarm.need_arm_check()
        raise HTTPException(e.status, str(e))


async def _assert_arm_ours_early(db: Session) -> None:
    """Vor der Buchung einer Handfahrt. Ohne eingerichteten Arm meldet das `_klipper`."""
    try:
        klipper = _klipper(db)
    except HTTPException:
        return
    await _assert_arm_ours(_base(klipper), lenient=True)


def _moonraker_reason(r) -> str:
    """Warum Moonraker abgelehnt hat — als ein Satz. Moonraker antwortet mit
    {"error": {"code", "message"}}; bis v1.1.65 stand die ganze Antwort (JSON) in der
    Meldung. Die volle Antwort geht ins Log."""
    logger.warning(f"Moonraker answers {r.status_code}: {r.text[:2000]}")
    try:
        msg = ((r.json() or {}).get("error") or {}).get("message")
    except ValueError:
        msg = None
    text = str(msg or r.text or f"HTTP {r.status_code}").strip()
    return text if len(text) <= 200 else text[:197] + "…"


async def _moonraker_get(klipper: Device, path: str, timeout: float = 5.0):
    """GET an Moonraker → Response. Nicht erreichbar / Fehlerstatus → 502 mit Grund."""
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.get(f"{_base(klipper)}{path}")
    except Exception as e:
        raise HTTPException(502, f"Verbindung zu Moonraker fehlgeschlagen: {e}")
    if r.status_code == 404:
        raise HTTPException(404, "Nicht gefunden")
    if r.status_code != 200:
        raise HTTPException(502, f"Moonraker: {_moonraker_reason(r)}")
    return r


async def _arm_objects(klipper: Device, query: str) -> dict:
    r = await _moonraker_get(klipper, f"/printer/objects/query?{query}")
    try:
        return r.json().get("result", {}).get("status", {}) or {}
    except Exception as e:
        raise HTTPException(502, f"Unerwartete Antwort von Moonraker: {e}")


async def _toolhead(klipper: Device) -> dict:
    """Klipper-Objekt `toolhead` (Position, referenzierte Achsen, Achsgrenzen)."""
    return (await _arm_objects(klipper, "toolhead")).get("toolhead") or {}


ARM_STILL_MOVING = "Der Arm fährt noch. Kurz warten, bis er steht."
# Klipper meldet nach einer Fahrt noch rund eine halbe Sekunde „Printing“: beim schnellen Tippen
# kurz nachfragen statt abzulehnen.
REST_TRIES, REST_PAUSE_S = 6, 0.3


class _ArmMoving(Exception):
    """Der Arm steht nicht, oder Klipper sagt nichts dazu."""


async def _toolhead_at_rest(klipper: Device) -> dict:
    """`toolhead`, aber nur im Stillstand. Mitten in einer Fahrt gelesen wäre das Ziel eines
    kleinen Schritts eine Stelle, an der der Arm nach der Fahrt längst nicht mehr ist."""
    for left in range(REST_TRIES - 1, -1, -1):
        objects = await _arm_objects(klipper, "toolhead&idle_timeout")
        state = (objects.get("idle_timeout") or {}).get("state")
        if state and state != "Printing":
            return objects.get("toolhead") or {}
        if left:
            await asyncio.sleep(REST_PAUSE_S)
    raise _ArmMoving()


# Moonraker's /printer/gcode/script blocks until the G-code has FULLY executed. For a
# manual trigger/test that is fragile: a real grab/eject/place move runs 20-60 s — longer
# than any sane HTTP timeout, and longer than a reverse proxy (or the vite dev proxy) in
# front of Printloom will hold the connection open. The socket gets reset before a result
# arrives → the browser shows "Network Error". For a trigger we only need Klipper to ACCEPT
# and START the move; once it is running, that is success. So we wait a short window: the
# move finishes fast → report done; it is still moving when the window elapses → report
# started (it keeps running on the machine). Only a fast rejection (unknown macro, not
# homed) or an unreachable host is a real error.
_MOONRAKER_TRIGGER_TIMEOUT = httpx.Timeout(connect=5.0, read=10.0, write=10.0, pool=5.0)


def _force_absolute(script: str) -> str:
    """G90 (absolute Positionierung) VOR jedem Klipper-Script erzwingen. Der OTTOeject
    kann nach Homing/manuellem Jog relativ (G91) stehen; auch die Geräte-Macros
    (EJECT_FROM…/GRAB_FROM_RACK…) setzen selbst kein G90 → ihre internen G1-Moves liefen
    dann als Offset ab Ist-Position und fahren aus dem Bereich. Idempotent (kein Doppel-G90,
    falls das Script — z. B. aus build_op — bereits mit G90 beginnt)."""
    s = (script or "").lstrip()
    return script if s.upper().startswith("G90") else "G90\n" + script


_STILL_TIMEOUT_S = 5.0
_STILL_RECHECK_S = 0.3         # motion_report kann aus einem Zwischenspeicher kommen
ARM_MOVED = "Der Arm wurde inzwischen von Hand bewegt — es wurde nichts gesendet, bitte noch einmal"


async def _arm_still(klipper: Device) -> bool:
    """Steht der Arm sicher? Eine Fahrt „läuft noch“, wenn die Antwort auf sie nicht
    abgewartet wurde; dann ist die gemeldete Position mitten aus ihr. M400 geht in Klipper
    erst durch, wenn jedes Script davor abgearbeitet ist und der Arm steht (es bewegt
    nichts); zusätzlich muss motion_report Tempo 0 melden. Alles andere heißt nein, auch ein
    Arm, den ein anderes Printloom steuert: Dem wird nichts geschickt."""
    try:
        await arm_owner.require(_base(klipper))
        async with httpx.AsyncClient(timeout=_STILL_TIMEOUT_S) as client:
            r = await client.post(f"{_base(klipper)}/printer/gcode/script", json={"script": "M400"})
        if r.status_code != 200:
            return False
        for again in (True, False):
            v = (await _arm_objects(klipper, "motion_report"))["motion_report"]["live_velocity"]
            if abs(float(v)) < 0.001:
                return True
            if again:           # genau einmal nachlesen
                await asyncio.sleep(_STILL_RECHECK_S)
        return False
    except (arm_owner.ArmRefused, HTTPException, httpx.HTTPError, AttributeError, KeyError, TypeError, ValueError):
        return False


def _before_restore() -> Optional[tuple]:
    """Liegt eine Beschleunigung zum Zurücksetzen bereit: (Arm-Besitzer, Handfahrten) vor dem
    Warten darauf, sonst None (dann wird nicht gewartet)."""
    from app.routers import autofarm
    return (autofarm.motion_owner(), autofarm.hand_moves()) if arm_accel.pending() else None


def _recheck_before_send(before: Optional[tuple]) -> None:
    """Nach dem Warten: Notaus (frische Sitzung), Arm-Besitz und Handfahrten noch wie bei der
    Prüfung des Aufrufers? Kein await bis zum Senden."""
    if before is None:
        return
    from app.routers import autofarm
    if autofarm._notaus_silent():
        raise HTTPException(409, NOTAUS_AKTIV)
    owner = autofarm.motion_owner()
    if owner and owner != before[0]:
        raise HTTPException(409, owner)
    if autofarm.hand_moves() != before[1]:
        raise HTTPException(409, ARM_MOVED)


async def _reset_accel_first(db: Session) -> None:
    """Eine liegengebliebene Beschleunigung zurücksetzen, BEVOR eine Handfahrt prüft und bucht:
    Scheitert es, ist nichts vermerkt. Danach prüft der Aufrufer wie immer, unmittelbar vor
    dem Senden."""
    if not arm_accel.pending():
        return
    from app.routers import autofarm
    if autofarm._notaus_silent() or autofarm.motion_owner():
        return                              # die Prüfungen danach lehnen ab
    try:
        klipper = _klipper(db)
    except HTTPException:
        return
    before = _before_restore()
    await _assert_arm_ours(_base(klipper))       # bei unbekanntem Besitz nichts schicken
    try:
        await arm_accel.restore(f"{_base(klipper)}/printer/gcode/script")
    except arm_accel.NotRestored as e:
        raise HTTPException(409 if isinstance(e, arm_accel.StillMoving) else 502, str(e))
    _recheck_before_send(before)


async def _fire_moonraker_script(url: str, script: str, expect: Optional[int] = None,
                                 book=None) -> bool:
    """POST a G-code script to Moonraker and wait briefly. Returns True if the move is
    still running when the wait window elapsed, False if it already finished. Raises
    HTTPException on a real failure (Klipper rejected it, or the host is unreachable).

    `expect`: So muss autofarm.hand_moves() beim Senden stehen, sonst kam eine andere Handfahrt
    dazwischen. `book`: zählt und bucht die Fahrt unmittelbar vor dem Senden (ohne await)."""
    script = _force_absolute(script)
    estops = _estops
    base = url.rsplit("/printer/gcode/script", 1)[0]
    await _assert_arm_ours(base, claim=_moves(script))
    before = _before_restore()
    try:
        await arm_accel.restore(url)           # liegengebliebene Beschleunigung zuerst zurück
    except arm_accel.NotRestored as e:
        raise HTTPException(409 if isinstance(e, arm_accel.StillMoving) else 502, str(e))
    if before is not None:                     # während des Wartens kann er gewechselt haben
        await _assert_arm_ours(base, claim=_moves(script))
    try:
        async with httpx.AsyncClient(timeout=_MOONRAKER_TRIGGER_TIMEOUT) as client:
            _assert_still_allowed(estops, script)
            _recheck_before_send(before)
            if expect is not None:
                from app.routers import autofarm
                if autofarm.hand_moves() != expect:
                    raise HTTPException(409, ARM_MOVED)
            if book:
                book()
            script, note = arm_accel.prepare(script)
            r = await client.post(url, json={"script": script})
        if r.status_code != 200:
            await arm_accel.restore_quietly(url)
            raise HTTPException(502, f"Moonraker: {_moonraker_reason(r)}")
        arm_accel.done(note)
        return False
    except httpx.ReadTimeout:
        # Connected + command sent, but the move is still running → treat as started.
        return True
    except (HTTPException, _storage.BrokenFile):     # auch aus der Buchung: nichts gesendet
        raise
    except asyncio.CancelledError:
        await arm_accel.restore_quietly(url)
        raise
    except Exception as e:
        await arm_accel.restore_quietly(url)
        raise HTTPException(502, f"Verbindung zu Moonraker fehlgeschlagen: {e}")


def _store_slots(script: str) -> list:
    """Zielfächer der Ablege-Macros in einem Script, gezählt wie in Printloom (vor dem Spiegeln).
    Ohne RACK= nimmt das Gerät sein Regal 1. Das zählt vom Homing-Punkt, in Printloom ist es das
    letzte; sicher ist das nicht, darum gelten beide. Nennt ein Ablegen kein Fach, ist das Ziel
    des ganzen Scripts unbekannt: leer."""
    from app.routers import autofarm
    last = int(_rack_config().get("num_racks") or 1)
    out = []
    for line in str(script or "").upper().splitlines():
        line = line.split(";", 1)[0]
        if any(autofarm._macro_kind(n) == "store" for n in _command_names(line)):
            rack, slot = re.search(r"\bRACK\s*=\s*(\d+)", line), re.search(r"\bSLOT\s*=\s*(\d+)", line)
            alt = re.search(r"STORE_TO_SLOT_(\d+)", line)       # altes Makro: nur Regal 1
            if not (slot or alt):
                return []
            for r in ([int(rack.group(1))] if rack else sorted({1, last})):
                out.append(f"{r}-{int((slot or alt).group(1))}")
    return out


# Mit einer Platte am Magnet-Greifer erlaubt: Dort fährt der Arm erst am Ziel vor oder gar nicht.
LOADED_KINDS = ("store", "place", "load", "move_to_printer", "move", "home", "speed")


def _is_magnet() -> bool:
    return _motion.gripper_motion(_load_geometry()) == "magnet"


# Zeilen, die mit einer Platte unbedenklich sind (Fahrten prüft Y). Alles andere kann vorfahren,
# auch ein Bogen (G2/G3): Er reicht weiter nach vorn als sein Endpunkt.
_LOADED_LINE = re.compile(r"G[014]|G2[18]|G9[01]|M\d+|OTTOEJECT_HOME|FIRMWARE_RESTART|RESTART|RESPOND|STATUS|"
                          r"GET_POSITION|QUERY_ENDSTOPS|HELP|#.*|"
                          r"SET_(?!KINEMATIC_POSITION|GCODE_OFFSET)\w+")


def _ends_touching(script: str, y=None) -> bool:
    """Kann der Magnet nach diesem G-code eine Platte berührt haben? Im Fach oder Drucker genügt
    das (wie beim Jog), auch wenn der Arm dort schon steht (`y`, None = unbekannt) und nur hoch
    oder quer fährt. Ein Ablegen macht den Greifer leer, danach zählen nur die Zeilen dahinter.
    Wohin eine relative Fahrt oder eine mit verschobenem Nullpunkt führt, ist unbekannt: Jede
    nach vorn zählt. Auch ein unbekannter Befehl zählt: Er kann überallhin fahren."""
    from app.routers import autofarm
    check = _geometry_check
    touched = relative = shifted = False
    for line in str(script or "").splitlines():
        code, names = check.code_of(line), _command_names(line)
        if any(autofarm._macro_kind(n) in ("store", "place") for n in names):
            touched, y = False, JOG_FREE_Y_MM
        elif any(n in ("OTTOEJECT_HOME", "PARK_OTTOEJECT") for n in names) \
                or "G28" in names and ("Y" in code.upper() or not re.search(r"[XZ]", code.upper())):
            y = 0.0
        elif check._SETPOS_RE.match(code) or "SET_GCODE_OFFSET" in names:
            if "MOVE" in code.upper() and ("Y" in code.upper() or y is None or y > JOG_FREE_Y_MM):
                touched = True                   # MOVE=1 fährt den Versatz sofort
            shifted, y = True, None              # G90 hebt das nicht auf
        elif re.match(r"\s*G[23](?![\d.])", code, re.IGNORECASE):      # auch „G2X220“
            touched, y = True, None
        elif check._REL_RE.match(code):
            relative = True
        elif check._ABS_RE.match(code):
            relative = False
        elif check._MOVE_RE.match(code):
            ziel = [(a.lower(), float(v)) for a, v in check._COORD_RE.findall(code)]
            davor = y
            for v in (v for a, v in ziel if a == "y"):
                touched = touched or v > (0 if relative or shifted else JOG_FREE_Y_MM)
                y = None if shifted or (relative and y is None) else y + v if relative else v
            if any(a != "y" for a, _v in ziel) and any(v is None or v > JOG_FREE_Y_MM for v in (davor, y)):
                touched = True
        elif any(not autofarm._macro_kind(n) and not _LOADED_LINE.fullmatch(n) for n in names):
            touched, y = True, None
    return touched


async def _arm_y(db: Session):
    """Y des Arms oder None (nicht lesbar, nicht referenziert)."""
    try:
        th = await _toolhead(_klipper(db))
        return float(th["position"][1]) if "y" in str(th.get("homed_axes") or "").lower() else None
    except (HTTPException, KeyError, IndexError, TypeError, ValueError):
        return None


def _assert_free_way(kinds, script: str = "") -> None:
    """Hält der Magnet-Greifer (vielleicht) eine Platte, fährt er von Hand nur zum Ablegen, zum
    Einlegen oder zurück. `script`: eigener G-code oder Macro. Dort zählt jede Zeile, auch Y nach
    einer erlaubten Operation, und ein unbekannter Befehl gilt als Fahrt nach vorn."""
    from app.routers import autofarm
    if autofarm.gripper_empty_known() or not _is_magnet():
        return
    if any(k not in LOADED_KINDS for k in kinds if k):
        autofarm.refuse_forward_with_plate()
    if any(not autofarm._macro_kind(n) and not _LOADED_LINE.fullmatch(n) for n in _command_names(script)):
        autofarm.refuse_forward_with_plate()
    if (any(a == "y" and v > JOG_LOADED_Y_MM for a, v in _geometry_check.script_coords(script))
            or _geometry_check.script_relative(script) and re.search(r"Y\s*\+?[.\d]", script, re.IGNORECASE)):
        autofarm.refuse_forward_with_plate()


async def _send_script(db: Session, script: str, kind: Optional[str] = None,
                       slot: Optional[str] = None, stores: bool = False, touches: bool = False,
                       read_at: Optional[int] = None, inside: bool = False) -> tuple:
    """Script an den OTTOeject (Notaus-Sperre, RACK=-Spiegelung) → (gesendet, läuft).
    `kind`, `slot`: Operation und Fach dahinter, wenn der G-code sie nicht selbst nennt.
    `stores`: Die Platte ragt schon ins Fach, ist aber noch nicht abgelegt (Einzelschritt).
    `inside`: Der Arm steckt dabei schon im Fach (autofarm.hand_store).
    `touches`: Der Magnet kann am Ende eine Platte berühren. Vermerkt wird das vor dem Senden:
    Bricht die Verbindung ab, fährt der Arm trotzdem.
    `read_at`: autofarm.hand_moves() beim Lesen der Armlage, mit der das Script rechnet. Kam
    seither eine andere Handfahrt dazu, wird weder gesendet noch gebucht (409). Ohne Angabe gilt
    der Stand beim Aufruf: Holt ein zweites Gerät während der Abfragen eine Platte, fährt dieses
    Script nicht hinterher."""
    from app.routers import autofarm
    if read_at is None and _moves(script):
        read_at = autofarm.hand_moves()
    await _assert_arm_ours_early(db)
    await _reset_accel_first(db)
    if read_at is not None and autofarm.hand_moves() != read_at:
        raise HTTPException(409, ARM_MOVED)
    klipper = _klipper(db, bewegt=True, faehrt=_moves(script), bucht=False)
    kinds = [kind, *(autofarm._macro_kind(name) for name in _command_names(script))]
    own = script                                 # vor dem Spiegeln: Printlooms Fach-Zählung

    def book() -> None:
        # Zählen, buchen und senden in einem Zug: Sonst sähe ein zweites Gerät die Fahrt schon
        # gezählt, den Greifer aber noch leer.
        _klipper(db, bewegt=True, greift=not _only_xz(own), faehrt=_moves(own))
        autofarm.hand_plate(kinds)
        if touches:
            autofarm.set_hand_plate(True)
        if stores or "store" in kinds:
            autofarm.hand_store([slot] if slot else _store_slots(own), inside)

    script = _mirror_for_device(script)
    running = await _fire_moonraker_script(f"{_base(klipper)}/printer/gcode/script", script,
                                           expect=read_at, book=book)
    if not running and not touches:      # fährt er noch, kann das Ablegen noch scheitern
        autofarm.hand_plate(kinds, done=True)
    # Support-Log: was der Arm von Hand bekam (G-code enthält keine Geheimnisse).
    lines = [ln.strip() for ln in script.splitlines() if ln.strip()]
    logger.info(f"OTTOeject script sent ({len(lines)} lines, still running={running}): "
                + " ⏎ ".join(lines)[:600])
    return script, running


# ── Makros ───────────────────────────────────────────────────────────────────
@router.post("/macro", response_model=MacroExecutionResponse)
async def execute_macro(request: MacroExecutionRequest, db: Session = Depends(get_db)):
    """Ein Geräte-Makro ausführen und auf das Ende warten (Homing, Parken …)."""
    if request.macro_name not in VALID_MACROS:
        # Ohne die lange Liste: Sie stand bis v1.1.65 englisch im Hinweis der Steuerung.
        raise HTTPException(400, f"Makro {request.macro_name} ist für die Steuerung nicht freigegeben")
    if (request.macro_name in BAMBU_PRINTER_MACROS
            and db.query(Device).filter(Device.device_type == PrinterType.BAMBU_LAB).first() is None):
        raise HTTPException(409, NO_BAMBU_FOR_MACRO.format(request.macro_name))
    if request.macro_name in OLD_RACK_MACROS and rack_logic.only_gcode(_rack_config()):
        raise HTTPException(409, NO_OLD_RACK_MACRO.format(request.macro_name))
    if request.macro_name in BAMBU_PRINTER_MACROS:
        await _assert_printer_free(db, types=(PrinterType.BAMBU_LAB,))
    from app.routers import autofarm
    await _assert_arm_ours_early(db)
    await _reset_accel_first(db)
    kinds = [autofarm._macro_kind(request.macro_name)]
    _assert_free_way(kinds, request.macro_name)
    klipper = _klipper(db, bewegt=True, bucht=False)
    read_at = autofarm.hand_moves()
    # Wie jedes Script absolut (G90), und mit dem globalen Vorschub: Das Makro setzt
    # beides nicht selbst und führe sonst relativ bzw. im Tempo der letzten Operation.
    script = _force_absolute(f"{_motion.speed_line(_load_geometry())}\n{request.macro_name}")
    logger.info(f"Device macro {request.macro_name} requested (manual control)")

    def antwort(ok: bool, msg: str):
        (logger.info if ok else logger.warning)(
            f"Device macro {request.macro_name}: {'done' if ok else 'failed'} — \"{msg}\"")
        return MacroExecutionResponse(success=ok, macro_name=request.macro_name,
                                      message=msg, timestamp=datetime.now(timezone.utc))
    estops = _estops
    before = _before_restore()

    async def still_ours() -> None:
        await arm_owner.require(_base(klipper), claim=True, moves=True,
                                farm_running=bool(autofarm._farm.get("running")))
    try:
        await still_ours()
        await arm_accel.restore(f"{_base(klipper)}/printer/gcode/script")
        if before is not None:                 # während des Wartens kann er gewechselt haben
            await still_ours()
        async with httpx.AsyncClient(timeout=120.0) as client:
            _assert_still_allowed(estops, script)
            _recheck_before_send(before)
            if autofarm.hand_moves() != read_at:
                raise HTTPException(409, ARM_MOVED)
            _klipper(db, bewegt=True)          # zählen, buchen und senden in einem Zug
            stand = autofarm.hand_moves()
            autofarm.hand_plate(kinds)
            if "store" in kinds:
                autofarm.hand_store(_store_slots(request.macro_name))
            response = await client.post(f"{_base(klipper)}/printer/gcode/script",
                                         json={"script": script})
    except arm_owner.ArmUnreachable as e:
        return antwort(False, f"Moonraker nicht erreichbar: {e}")
    except arm_owner.ArmRefused as e:
        if isinstance(e, arm_owner.ArmUnchecked):
            autofarm.need_arm_check()
        raise HTTPException(e.status, str(e))
    except arm_accel.NotRestored as e:
        return antwort(False, str(e))
    except (HTTPException, _storage.BrokenFile):     # auch aus der Buchung: nichts gesendet
        raise
    except Exception as e:
        return antwort(False, f"Moonraker nicht erreichbar: {e}")
    if response.status_code == 200:
        autofarm.hand_plate(kinds, done=True)
        if request.macro_name == "OTTOEJECT_HOME":
            autofarm.homed_by_hand(stand)
        return antwort(True, f"Makro {request.macro_name} ausgeführt")
    return antwort(False, f"Makro {request.macro_name} abgelehnt: {_moonraker_reason(response)}")


@router.get("/app-ops")
async def list_app_ops():
    """Printloom-eigene Operationen (Drucker-Tab-Geometrie → G-code), die in Sequenzen
    als app_op-Schritt frei nutzbar sind — wie Geräte-Macros, aber immer App-G-code."""
    return {"ops": _motion.APP_OPS}


# ── Notaus ───────────────────────────────────────────────────────────────────
PRINTER_PAUSE_TIMEOUT_S = 8.0   # je Drucker — ein toter Drucker darf den Notaus nicht aufhalten


def _klipper_estop_start(db: Session) -> tuple:
    """M112 an jeden OTTOeject losschicken, ohne zu warten → (Geräte, Tasks).
    Die Tasks laufen beim nächsten Warten los, gleichzeitig, mit kurzem Zeitlimit."""
    from app.services.moonraker import MoonrakerAPI
    arme = db.query(Device).filter(Device.device_type == PrinterType.KLIPPER).all()
    return arme, [asyncio.ensure_future(MoonrakerAPI(d).emergency_stop()) for d in arme]


async def _klipper_estop_result(arme: list, tasks: list) -> list:
    ergebnisse = await asyncio.gather(*tasks, return_exceptions=True)
    return [{"name": d.name, "ok": r is True} for d, r in zip(arme, ergebnisse)]


async def _pause_printers(db: Session) -> list:
    """Jeden Bambu-Drucker pausieren — PAUSE, nicht Abbruch: eine Pause lässt sich
    fortsetzen, ein abgebrochener Druck nicht. Bei einem Drucker, der gerade nicht
    druckt, ist die Pause wirkungslos und schadet nicht."""
    from app.services import bambu_manager
    loop = asyncio.get_running_loop()
    drucker = db.query(Device).filter(Device.device_type == PrinterType.BAMBU_LAB).all()

    async def eins(d):
        try:
            return await asyncio.wait_for(
                loop.run_in_executor(bambu_manager.executor,
                                     bambu_manager.print_command, d, "pause"),
                timeout=PRINTER_PAUSE_TIMEOUT_S)
        except Exception:
            return False

    # Moonraker-Drucker (Snapmaker U1): ebenfalls PAUSE — aber nur, wenn er druckt;
    # Klipper meldet eine Pause ohne laufenden Druck als Fehler.
    from app.services import moonraker_printer
    moon = db.query(Device).filter(Device.device_type == PrinterType.MOONRAKER).all()

    async def eins_moon(d):
        try:
            s = await asyncio.wait_for(moonraker_printer.state(d), timeout=PRINTER_PAUSE_TIMEOUT_S)
            if s.get("print_state") != "printing":
                return True                       # nichts zu pausieren
            await asyncio.wait_for(moonraker_printer.print_action(d, "pause"),
                                   timeout=PRINTER_PAUSE_TIMEOUT_S)
            return True
        except Exception as e:
            logger.warning(f"Emergency stop: {d.name} not paused: {type(e).__name__}")
            return False

    ergebnisse = await asyncio.gather(*(eins(d) for d in drucker),
                                      *(eins_moon(d) for d in moon))
    return [{"name": d.name, "ok": bool(r)} for d, r in zip(list(drucker) + list(moon), ergebnisse)]


def notaus_aktiv(db: Session) -> bool:
    """Steht ein Notaus an? Merkmal: gesperrte Geräte (bis „Betrieb fortsetzen")."""
    geraete = db.query(Device).all()
    return bool(geraete) and any(not d.is_active for d in geraete)


def assert_released(db: Session) -> None:
    """Für Abläufe, die den Arm oder einen Drucker in Gang setzen (Farm, Stresstest,
    Direktdruck): bei aktivem Notaus ablehnen."""
    if notaus_aktiv(db):
        raise HTTPException(409, NOTAUS_AKTIV)


@router.post("/emergency-stop")
async def emergency_stop(db: Session = Depends(get_db)):
    """NOTAUS — Bewegung SOFORT anhalten.

    Bis v1.1.33 setzte dieser Endpunkt nur `is_active = False` in der Datenbank. Das
    beachtete ausschließlich der manuelle Makro-Endpunkt: Farm, Stresstest, Joggen
    und Einlernen fuhren weiter. Schlimmer noch: weil der Notaus die Position als
    unbekannt markierte, fuhr die nächste Farm-Bewegung erst eine Referenzfahrt und
    machte dann einfach weiter. Ein Notaus, der nicht anhält.

    Reihenfolge ist Absicht: ZUERST der Arm (M112 schaltet in Klipper die Motoren
    ab), dann alles andere. Jeder Schritt ist für sich abgesichert — scheitert einer,
    laufen die übrigen trotzdem. Die Antwort sagt genau, was gegriffen hat; nie ein
    500 und nie „aktiviert", wenn der Arm nicht angehalten wurde.
    """
    # 1. Arm anhalten — das Einzige, was in den ersten Millisekunden zählt. M112 geht
    # sofort los (sleep(0) lässt die Anfrage starten), gewartet wird erst nach der
    # Sperre: Bis v1.1.44 liefen Farm und Stresstest bis zu 5 s (Klipper-Timeout)
    # ohne Sperre weiter, gerade wenn Klipper nicht antwortet.
    global _estops
    _estops += 1
    logger.warning("EMERGENCY STOP triggered")
    try:
        arm_geraete, estops = _klipper_estop_start(db)
    except Exception as e:
        logger.error(f"Emergency stop: Klipper not reachable: {e}")
        arm_geraete, estops = [], []
    await asyncio.sleep(0)

    # 2. Printloom-Abläufe anhalten, damit nach dem Klipper-Neustart nichts weiterfährt.
    angehalten = []
    try:
        from app.routers import autofarm
        angehalten = autofarm.halt_all("Notaus")
        # Nach einem Notaus steht der Arm irgendwo — vor der nächsten Bewegung MUSS
        # referenziert werden (Phase 3.7).
        autofarm.mark_position_unknown("Notaus")
    except Exception as e:
        logger.warning(f"Emergency stop: runs not stopped: {e}")

    # 3. Geräte sperren — hält jede Bewegung bis „Fortsetzen" zurück. VOR dem ersten
    # await: Dort kommen Farm und Stresstest zum Zug und laufen in ihren finally
    # (parken, Tür schließen). Bis v1.1.42 stand die Sperre erst nach der Drucker-
    # Pause, und dieses Aufräumen fuhr noch los. Klipper nimmt im Fall „ARM NICHT
    # ANGEHALTEN" weiter Befehle an; dann hält nur diese Sperre (_do_macro) den Arm.
    try:
        for device in db.query(Device).all():
            device.is_active = False
            db.add(device)
        db.commit()
    except Exception as e:
        logger.warning(f"Emergency stop: devices not locked: {e}")

    try:
        arme = await _klipper_estop_result(arm_geraete, estops)
    except Exception as e:
        logger.error(f"Emergency stop: Klipper not reachable: {e}")
        arme = []
    arm_ok = bool(arme) and all(a["ok"] for a in arme)

    # 4. Drucker pausieren.
    try:
        drucker = await _pause_printers(db)
    except Exception as e:
        logger.warning(f"Emergency stop: printer not paused: {e}")
        drucker = []

    if not arme:
        meldung = "Kein OTTOeject eingerichtet — es gab keinen Arm anzuhalten."
    elif arm_ok:
        meldung = "Arm angehalten (Klipper-Notaus)."
    else:
        meldung = ("ARM NICHT ANGEHALTEN — Klipper hat den Notaus nicht bestätigt. "
                   "Strom des OTTOeject trennen!")
    return {
        "success": arm_ok or not arme,
        "arm_stopped": arm_ok,
        "arms": arme,
        "printers": drucker,
        "halted": angehalten,
        "message": meldung,
    }


async def _runs_for_other(klipper: Device) -> bool:
    """Arbeitet dieser Arm womöglich gerade für ein anderes Printloom? Auch ein unlesbarer
    Besitzer zählt; nur ein nicht „bereiter“ Klipper wird dann neu gestartet."""
    try:
        try:
            kind = (await arm_owner.read(_base(klipper))).kind
        except arm_owner.ArmRefused:
            kind = "unreadable"
        if kind not in ("foreign", "unreadable"):
            return False
        info = await _moonraker_get(klipper, "/printer/info")
        return (info.json().get("result") or {}).get("state") == "ready"
    except (HTTPException, ValueError, AttributeError):
        return False


async def _configured_accel(klipper: Device) -> Optional[float]:
    """max_accel aus Klippers Konfiguration. None = nicht lesbar."""
    try:
        cfg = (await _arm_objects(klipper, "configfile"))["configfile"]["settings"]["printer"]
        v = float(cfg["max_accel"])
        return v if math.isfinite(v) and v > 0 else None
    except (HTTPException, KeyError, TypeError, ValueError) as e:
        logger.info(f"Configured acceleration not readable: {e}")
        return None


_RESTART_WAIT_S = 30.0
_RESTART_POLL_S = 1.0


async def _restarted_with_config(klipper: Device) -> bool:
    """Ist Klipper wieder „ready“ und steht max_accel auf dem Wert seiner Konfiguration?"""
    for _ in range(int(_RESTART_WAIT_S / _RESTART_POLL_S)):
        try:
            info = (await _moonraker_get(klipper, "/printer/info")).json()["result"]
            if info["state"] == "ready":
                configured = await _configured_accel(klipper)
                if configured is not None and float((await _toolhead(klipper))["max_accel"]) == configured:
                    return True
        except (HTTPException, AttributeError, KeyError, TypeError, ValueError) as e:
            logger.info(f"Klipper not ready after restart yet: {e}")
        await asyncio.sleep(_RESTART_POLL_S)
    return False


@router.post("/resume")
async def resume_operations(db: Session = Depends(get_db)):
    """Nach dem Notaus wieder freigeben.

    Klipper steht nach M112 im Zustand „shutdown" und nimmt bis zum Firmware-Neustart
    keinen Befehl an — ohne diesen Schritt bliebe der Arm nach „Fortsetzen" trotzdem
    stumm. Die Farm startet NICHT von selbst wieder: wer nach einem Notaus weitermacht,
    soll das bewusst tun. Die erste Bewegung referenziert automatisch (needs_home)."""
    logger.warning("Resume after emergency stop requested (firmware restart of the arm)")
    from app.services.moonraker import MoonrakerAPI
    arme = db.query(Device).filter(Device.device_type == PrinterType.KLIPPER).all()

    async def neustart(d):
        # Läuft Klipper schon wieder und steuert ihn ein anderes Printloom, risse der
        # Neustart dessen Fahrt ab. Dann wird hier nur freigegeben.
        if await _runs_for_other(d):
            return True
        return await MoonrakerAPI(d).firmware_restart()

    neu = await asyncio.gather(*(neustart(d) for d in arme), return_exceptions=True)
    fehlgeschlagen = [d.name for d, r in zip(arme, neu) if r is not True]

    # Nur freigeben, wenn jeder Arm neu gestartet ist. Bis v1.1.42 gab Printloom auch
    # nach einem gescheiterten Neustart frei: Die Oberfläche zeigte „frei", der Arm
    # stand noch im Notaus-Zustand von Klipper, und die nächste Bewegung scheiterte
    # mitten im Ablauf. Gesperrt bleiben heißt: erneut versuchen.
    if fehlgeschlagen:
        return {
            "success": False,
            "restarted": [d.name for d, r in zip(arme, neu) if r is True],
            "failed": fehlgeschlagen,
            "message": (f"Klipper-Neustart fehlgeschlagen: {', '.join(fehlgeschlagen)} — "
                        "Geräte bleiben gesperrt, erneut versuchen. Ist der OTTOeject "
                        "absichtlich vom Strom getrennt, erst wieder einschalten."),
        }

    for device in db.query(Device).all():
        device.is_active = True
        db.add(device)
    db.commit()
    # Erst nach der Freigabe: Das Warten darf einen neuen Notaus nicht überschreiben.
    note = arm_accel.note_snapshot()
    if note is not None and arme:
        if all(await asyncio.gather(*(_restarted_with_config(d) for d in arme))):
            arm_accel.drop_after_restart(note)
        else:
            logger.warning("Restart not confirmed, acceleration note stays")
    return {
        "success": True,
        "restarted": [d.name for d in arme],
        "failed": [],
        "message": ("Betrieb freigegeben — die Farm startet nicht von selbst, die erste "
                    "Bewegung referenziert."),
    }


@router.get("/emergency-state")
async def emergency_state(db: Session = Depends(get_db)):
    """Ist ein Notaus aktiv? Steht in der Datenbank — sonst wüsste die Oberfläche nach
    dem Neuladen der Seite nichts davon, und „Fortsetzen" bliebe ausgegraut."""
    return {"active": notaus_aktiv(db)}


# ── Wer steuert den Arm ──────────────────────────────────────────────────────
@router.get("/arm-owner")
async def get_arm_owner(db: Session = Depends(get_db)):
    """Steuert ein anderes Printloom den Arm? Liest nur."""
    klipper = db.query(Device).filter(Device.device_type == PrinterType.KLIPPER).first()
    from app.routers import autofarm
    if not klipper:         # Gerät gelöscht: Eine offene Bestätigung sperrt weiter und muss erreichbar bleiben
        return {"state": "none", "foreign": False, "check": bool(autofarm._farm.get("arm_check"))}
    out = await arm_owner.status(_base(klipper))
    out["check"] = bool(autofarm._farm.get("arm_check")) or out["check"]
    return out


TAKE_OVER_STILL_MOVING = "Der Arm fährt gerade. Erst übernehmen, wenn er stillsteht."


@router.post("/arm-owner/check")
async def confirm_arm_check():
    """Bestätigt: Greifer leer, Druckbett und Regal wie eingetragen. Bewegt nichts."""
    from app.routers import autofarm
    await autofarm.arm_checked()
    return {"success": True}


@router.post("/arm-owner/take-over")
async def take_over_arm(db: Session = Depends(get_db)):
    """Den Arm bewusst hierher holen. Bewegt nichts."""
    from app.routers import autofarm
    klipper = _klipper(db)
    try:
        state = (await _arm_objects(klipper, "idle_timeout")).get("idle_timeout") or {}
    except HTTPException:
        state = {}                      # nicht erreichbar: Das Übernehmen selbst meldet es
    if state.get("state") == "Printing":
        raise HTTPException(409, TAKE_OVER_STILL_MOVING)
    try:
        stale = await arm_owner.take_over(_base(klipper), bool(autofarm._farm.get("running")))
    except arm_owner.ArmRefused as e:
        raise HTTPException(e.status, str(e))
    autofarm.arm_taken_over(stale)
    return {"success": True, "check_gripper": stale}


# ── Klipper direkt ───────────────────────────────────────────────────────────
NO_Y_SHIFT = ("Dieser Befehl verschiebt den Y-Nullpunkt des Arms. Danach stimmen die Sperren für den "
              "Magnet-Greifer nicht mehr. Er wird nicht gesendet.")


def _command_names(script: str) -> list:
    """Der Befehlsname jeder Zeile, wie Klipper ihn liest: groß, ohne Kommentar und
    Zeilennummer. Interne Macros (führender Unterstrich) zählen wie die äußeren."""
    names = []
    for line in str(script or "").splitlines():
        words = _geometry_check.code_of(line).upper().split()
        if words:
            names.append(words[0].lstrip("_"))
    return names


# Ganze Zeile ohne Leerzeichen. G92 ohne Achse setzt alle; SET_KINEMATIC_POSITION kann auch
# ohne Y eine unbekannte Lage als referenziert ausgeben.
_Y_SHIFT = re.compile(r"G92(?![\d.])(?:.*Y|(?!.*[XZE]))|SET_KINEMATIC_POSITION|"
                      r"SET_GCODE_OFFSET.*Y(?!=[+-]?0*\.?0*(?:[A-Z]|$))")


def _shifts_y(script: str) -> bool:
    """Verschiebt eine Zeile den Y-Nullpunkt? Das gilt über den Aufruf hinaus: Ein späteres
    „G1 Y50“ führe woanders hin, als jede Prüfung rechnet. Zurück auf 0 bleibt bei
    leerem Greifer erlaubt."""
    return any(_Y_SHIFT.match("".join(_geometry_check.code_of(line).upper().split()))
               for line in str(script or "").splitlines())


async def _guard_gcode_macros(db: Session, script: str) -> None:
    """Dieselben Sperren wie beim Makro-Knopf, auch wenn ein Geräte-Macro als G-code
    kommt (Sequenz-Editor, Eingabezeile): sonst führte dieser Weg an ihnen vorbei."""
    from app.routers import autofarm
    kinds = [(name, autofarm._macro_kind(name)) for name in _command_names(script)]
    old = [name for name, kind in kinds
           if kind in ("grab", "store") or name == "TEST_STORAGE_RACK_CONFIGURATION"]
    if old and rack_logic.only_gcode(_rack_config()):
        raise HTTPException(409, NO_OLD_RACK_MACRO.format(old[0]))
    touching = [name for name, kind in kinds if kind in PRINTER_TOUCHING_KINDS]
    if not touching:
        return
    bambu = [name for name in touching if "BAMBU" in name]
    if bambu and db.query(Device).filter(Device.device_type == PrinterType.BAMBU_LAB).first() is None:
        raise HTTPException(409, NO_BAMBU_FOR_MACRO.format(bambu[0]))
    types = ((PrinterType.BAMBU_LAB,) if len(bambu) == len(touching)
             else printer_link.FARM_PRINTER_TYPES)
    await _assert_printer_free(db, types=types)


@router.post("/klipper/gcode")
async def send_klipper_gcode(request: dict, db: Session = Depends(get_db)):
    """Send raw GCode to Klipper via Moonraker (Z move, jog, single-step test). Returns as
    soon as the move has started — never holds the request open for the whole physical
    motion (see _fire_moonraker_script). RACK=-Nummern werden in die Geräte-Zählung
    gespiegelt (Printloom R1 = am Drucker, Geräte-Macro Regal 1 = am Homing-Punkt)."""
    # Zeilen wie in den Prüfungen: Python trennt auch an \r, \v oder U+2028, Klipper nur an \n.
    # Sonst läse er dort eine einzige, andere Fahrt als die geprüften.
    gcode = "\n".join(request.get("gcode", "").splitlines()).strip()
    if not gcode:
        raise HTTPException(400, "Kein GCode angegeben")
    from app.routers import autofarm
    y = await _arm_y(db) if _is_magnet() and _moves(gcode) else JOG_FREE_Y_MM
    # Erst nach dem Lesen der Lage: Bis dahin kann ein Druck starten oder eine andere Fahrt
    # eine Platte geholt haben.
    await _guard_gcode_macros(db, gcode)
    _assert_free_way([autofarm._macro_kind(n) for n in _command_names(gcode)], gcode)
    if _is_magnet() and _shifts_y(gcode):
        raise HTTPException(409, NO_Y_SHIFT)
    touches = _is_magnet() and _moves(gcode) and _ends_touching(gcode, y)
    gcode, running = await _send_script(db, gcode, touches=touches)
    return {"success": True, "gcode": gcode, "running": running}


@router.get("/klipper/position")
async def get_klipper_position(db: Session = Depends(get_db)):
    """Aktuelle Werkzeugposition aus Moonraker. `moving`: arbeitet Klipper noch an einer
    Fahrt? (null = unbekannt). Nötig, weil Fahrten nach der Antwort weiterlaufen."""
    objects = await _arm_objects(_klipper(db), "toolhead&idle_timeout")
    th = objects.get("toolhead") or {}
    state = (objects.get("idle_timeout") or {}).get("state")
    pos = th.get("position", [0, 0, 0, 0])
    return {"success": True, "x": round(pos[0], 2), "y": round(pos[1], 2),
            "z": round(pos[2], 2), "homed_axes": th.get("homed_axes", ""),
            "moving": None if not state else state == "Printing"}


@router.get("/klipper/info")
async def get_klipper_info(db: Session = Depends(get_db)):
    """Zustand der Klipper-Firmware (Moonraker /printer/info)."""
    r = await _moonraker_get(_klipper(db), "/printer/info")
    data = r.json().get("result", {})
    state = data.get("state", "unknown")
    return {"success": True, "state": state, "state_message": data.get("state_message", ""),
            "ready": state == "ready", "software_version": data.get("software_version", "")}


@router.get("/klipper/configs")
async def list_klipper_configs(db: Session = Depends(get_db)):
    """.cfg-Dateien im Konfig-Ordner von Moonraker."""
    r = await _moonraker_get(_klipper(db), "/server/files/list?root=config")
    files = [
        {"filename": f["filename"], "size": f.get("size", 0), "modified": f.get("modified", 0)}
        for f in r.json().get("result", [])
        if isinstance(f, dict) and f.get("filename", "").endswith(".cfg")
    ]
    return {"files": sorted(files, key=lambda x: x["filename"])}


@router.get("/klipper/config/{filename:path}")
async def read_klipper_config(filename: str, db: Session = Depends(get_db)):
    """Eine .cfg aus dem Konfig-Ordner lesen (nur lesend)."""
    if not filename.endswith(".cfg"):
        raise HTTPException(400, "Nur .cfg Dateien erlaubt")
    try:
        r = await _moonraker_get(_klipper(db), f"/server/files/config/{filename}", timeout=10.0)
    except HTTPException as e:
        if e.status_code == 404:
            raise HTTPException(404, f"Datei '{filename}' nicht gefunden")
        raise
    return {"filename": filename, "content": r.text}


@router.get("/status")
async def get_control_status(db: Session = Depends(get_db)):
    """Übersicht der eingerichteten Geräte."""
    devices = db.query(Device).all()
    return {
        "total_devices": len(devices),
        "active_devices": sum(1 for d in devices if d.is_active),
        "devices": [{"id": d.id, "name": d.name, "type": d.device_type.value,
                     "is_active": d.is_active, "ip_address": d.ip_address}
                    for d in devices],
    }


# ── OTTOeject-Geometrie: Printloom kennt ALLE Koordinaten (Single Source) ────
# Statt Klipper-Macros erzeugt Printloom die G-code-Sequenzen aus dieser Geometrie.
def _rack_config() -> dict | None:
    """Globale Rack-Konfiguration — eine Quelle für Regalzahl / Fächer / Magazin-Fach.
    Kaputte Datei → storage.BrokenFile (503): Mit Vorgaben führe der Arm an das falsche
    Regal und beim Kompakt-Regal die Bewegung des Originals."""
    return rack_store.load()


def _mirror_for_device(script: str) -> str:
    """RACK=-Nummern für das Gerät spiegeln: Printloom zählt R1 = Regal am Drucker,
    die Klipper-Macros auf dem OTTOeject zählen Regal 1 = am Homing-Punkt (rechts).
    Übersetzung passiert IMMER erst beim Senden — Anzeige bleibt Printloom-Zählung.
    Scheitert sie, wird nichts gesendet: Ungespiegelt träfe RACK= das falsche Regal."""
    return _motion.mirror_rack_params(script, (_rack_config() or {}).get("num_racks"))


def _load_geometry() -> dict:
    """Gespeicherte Geometrie — die EINZIGE Quelle für alle X-Positionen, in der vollen
    Form (ein Block je Drucker/Regal, absolute Werte): so liest die Oberfläche genau
    die Zahlen, die auch gefahren werden."""
    g = _motion.merge_defaults(_storage.read_json_checked(GEOMETRY_PATH, None, expect=dict))
    g = _motion.apply_rack_config(g, _rack_config())
    return _motion.expand(_motion.apply_layout(g, None))


def _whole(request: dict, key: str, default: int = 1) -> int:
    """Ganze Zahl aus dem Request; leer oder 0 = Vorgabe, alles andere 422."""
    v = request.get(key, default) or default
    try:
        n = int(v)
        float(n)                 # riesige Zahlen scheiterten erst beim Rechnen
        return n
    except (TypeError, ValueError, OverflowError):
        raise HTTPException(422, f"{key}: keine ganze Zahl")


def _geometry_from_request(request: dict) -> dict:
    """Geometrie aus dem Request (Vorschau/Test mit ungespeicherten Werten) ODER die
    gespeicherte — in beiden Fällen Regalzahl/Fächer/Magazin global überlagern."""
    geom = request.get("geometry")
    if geom is None:
        return _load_geometry()
    if not isinstance(geom, dict):
        raise HTTPException(422, "geometry: falsche Form")
    # Die schnelleren Armfahrten nie aus der Anfrage: Eine offene Seite mit altem oder noch
    # nicht gespeichertem Stand schaltet sie nicht ein.
    geom = {**geom, "fast": _load_geometry().get("fast")}
    return _motion.apply_layout(_motion.apply_rack_config(geom, _rack_config()), None)


@router.get("/ottoeject/geometry")
async def get_ottoeject_geometry(response: Response):
    """Gespeicherte Geometrie (mit Defaults aufgefüllt) und ihre Revision. Beim
    Speichern muss die Revision als If-Match zurückkommen."""
    rev = _geometry_store.revision(_geometry_store.load_raw(GEOMETRY_PATH))
    response.headers["ETag"] = rev
    return {"success": True, "geometry": _load_geometry(), "revision": rev}


@router.put("/ottoeject/geometry")
async def put_ottoeject_geometry(geometry: dict, if_match: Optional[str] = Header(None)):
    """Geometrie speichern (Printloom merkt sich alle Positionen).

    Gespeichert wird IMMER — der Nutzer soll zwischendurch abspeichern können. Die
    Antwort enthält aber das Prüfergebnis (`check`), damit die UI unplausible Werte
    sofort zeigt, statt sie stillschweigend zu übernehmen. Gesendet wird eine
    fehlerhafte Bewegung ohnehin nicht (siehe /ottoeject/op).

    Felder, die im Body FEHLEN, bleiben erhalten; ein ausdrückliches null löscht."""
    # Zuerst: Ist die Datei überhaupt lesbar? (BrokenFile → 503, nicht still überschreiben)
    stored = _geometry_store.load_raw(GEOMETRY_PATH) or {}
    # Die Prüfung in der Antwort braucht das Regal. Ist dessen Datei kaputt, vorher
    # abbrechen statt zu speichern und dann mit Fehler zu antworten.
    _rack_config()
    if not if_match:
        # Ohne Revision kein Speichern: Sonst schriebe eine alte Kopie über neuere Werte.
        raise HTTPException(428, "Revision fehlt (If-Match) — Geometrie erst laden")
    fast = geometry.get("fast")
    if (isinstance(fast, dict) and fast.get("accel_value") is not None
            and _motion.clean_fast(fast)["accel_value"] is None):
        raise HTTPException(422, "Beschleunigung: nur Werte von 50 bis 1000 mm/s²")
    bad = _geometry_store.invalid_positions(geometry)
    if bad:
        raise HTTPException(422, detail={"detail": "Positionsfelder ohne Zahl", "fields": bad})
    # Keine Seite kennt alle Felder: Der Drucker-Tab löschte bis v1.1.93 schon beim
    # Öffnen den Einlege-Punkt des Kompakt-Regals, weil er ihn nicht mitschickt.
    if "gripper" in geometry and geometry["gripper"] != stored.get("gripper"):
        # Anderer Greifer: Die alte Übersteuerung der Greif-Art gehört nicht zu ihm.
        stored = {k: v for k, v in stored.items() if k != "gripper_motion"}
    merged = _motion.merge_defaults({**stored, **geometry})
    try:
        rev = _geometry_store.save(merged, if_match.strip().strip('"'), GEOMETRY_PATH)
    except _storage.Conflict as e:
        raise HTTPException(409, detail={"detail": "Geometrie wurde an anderer Stelle geändert",
                                         "revision": e.current_etag, "geometry": _load_geometry()})
    return {"success": True, "geometry": merged, "revision": rev,
            "check": _geometry_check.check_geometry(_load_geometry())}


@router.post("/ottoeject/geometry/check")
async def check_ottoeject_geometry(request: Optional[dict] = None):
    """Geometrie prüfen, ohne zu speichern (Vorschau beim Einstellen).
    Body: {geometry?} — ohne Angabe wird die gespeicherte geprüft."""
    geom = _geometry_from_request(request or {})
    return {"success": True, "check": _geometry_check.check_geometry(geom)}


@router.get("/ottoeject/limits")
async def get_ottoeject_limits(db: Session = Depends(get_db)):
    """Achsgrenzen vom Gerät lesen (Klipper `toolhead.axis_maximum`).

    Damit muss niemand raten, wie weit seine X-Schiene reicht: einmal holen, in der
    Geometrie speichern — danach wird jede Bewegung vor dem Senden dagegen geprüft."""
    limits = _geometry_check.limits_from_toolhead(await _toolhead(_klipper(db)))
    if not limits:
        raise HTTPException(502, "Moonraker hat keine Achsgrenzen gemeldet "
                                 "(toolhead.axis_maximum fehlt)")
    return {"success": True, "limits": limits, "standard": _geometry_check.STANDARD_LIMITS}


JOG_NEAR_MM = 10.0        # größere Schritte nur mit freiem Arm
JOG_FREE_Y_MM = 280.0     # Reise-Y: bis hier steht der LEERE Arm vor Regal und Drucker
# Eine Platte am Greifer ragt rund 250 mm voraus und liegt schon ab etwa Y 90 im Fach. Ob
# eine dranhängt, weiß der Server nicht: Quer und hoch gilt darum immer die engere Grenze.
JOG_LOADED_Y_MM = 90.0
JOG_BIG_NEEDS_ROOM = ("Mit so großen Schritten nur seitlich oder in der Höhe fahren, wenn der Arm "
                      "zurückgezogen ist (Y bis 90). Erst Y zurück oder höchstens 10 mm wählen.")
JOG_BIG_FORWARD = "Ab Y 280 geht es in Regal oder Drucker, dort höchstens 10 mm je Schritt."
JOG_BIG_LOADED = "Mit Platte am Greifer ab Y 90 höchstens 10 mm je Schritt."


@router.post("/ottoeject/jog")
async def jog_ottoeject(request: dict, db: Session = Depends(get_db)):
    """Einmessen: den Arm um einen kleinen Weg verfahren und die neue Position melden.

    Body: {axis: "x"|"y"|"z", delta: mm, feed?: mm/min, loaded?: Platte am Greifer}

    Der Weg wird VORHER gegen die Achsgrenzen geprüft (sofern bekannt) und gegen 0 —
    beim Einmessen tippt man sich sonst schnell aus der Achse, und Klipper bricht dann
    mitten in der Bewegung ab. Gesendet wird absolut (Zielposition), nicht relativ:
    G91 würde nach einem Fehlschlag auf einer unbekannten Ist-Position aufsetzen.
    """
    axis = str(request.get("axis", "")).strip().lower()
    if axis not in ("x", "y", "z"):
        raise HTTPException(400, "Achse muss x, y oder z sein")
    try:
        delta = float(request.get("delta"))
    except (TypeError, ValueError):
        raise HTTPException(400, "Kein gültiger Weg (delta)")
    if not math.isfinite(delta):         # NaN besteht jeden Größenvergleich
        raise HTTPException(400, "Kein gültiger Weg (delta)")
    if delta == 0:
        raise HTTPException(400, "Weg ist 0")
    if abs(delta) > 100:
        raise HTTPException(400, "Einzelschritt beim Einmessen ist auf 100 mm begrenzt")

    from app.routers import autofarm
    await _assert_arm_ours_early(db)
    await _reset_accel_first(db)
    magnet = _is_magnet()
    loaded = bool(request.get("loaded")) or (magnet and not autofarm.gripper_empty_known())
    # Gebucht wird erst unmittelbar vor dem Senden: Ein abgelehnter Schritt ist keine Handfahrt.
    klipper = _klipper(db, bewegt=True, bucht=False)

    # Ist-Position lesen — ohne sie wüssten wir das Ziel nicht und könnten es nicht prüfen.
    read_at = autofarm.hand_moves()
    try:
        th = await _toolhead_at_rest(klipper)
    except _ArmMoving:
        raise HTTPException(409, ARM_STILL_MOVING)
    except HTTPException as e:
        raise HTTPException(502, f"Position nicht lesbar: {e.detail}")
    pos = th.get("position") or []
    homed = str(th.get("homed_axes", "")).lower()
    if axis not in homed:
        raise HTTPException(400, f"Achse {axis.upper()} ist nicht referenziert — erst homen")
    try:
        current = float(pos[{"x": 0, "y": 1, "z": 2}[axis]])
    except (IndexError, TypeError, ValueError):
        raise HTTPException(502, "Position nicht lesbar (unerwartete Antwort)")

    if not math.isfinite(current):
        raise HTTPException(502, "Position nicht lesbar (unerwartete Antwort)")
    target = round(current + delta, 3)
    limits = _geometry_check.limits_from(_load_geometry())
    if target < 0:
        raise HTTPException(400, f"{axis.upper()} {target:g} mm läge unter dem Endschalter (0 mm)")
    if limits.get(axis) is not None and target > limits[axis]:
        raise HTTPException(400, f"{axis.upper()} {target:g} mm läge über der Achsgrenze "
                                 f"{limits[axis]:g} mm")

    if abs(delta) > JOG_NEAR_MM:
        # Große Schritte sind zum Hinfahren da. Steckt der Arm im Regal oder im Drucker,
        # träfe ein Tipp mit falscher Schrittweite gegen das nächste Fach oder die Wand.
        try:
            y_now = float(pos[1])
            if not math.isfinite(y_now):
                raise ValueError("nicht endlich")
        except (IndexError, TypeError, ValueError):
            raise HTTPException(502, "Position nicht lesbar (unerwartete Antwort)")
        if "y" not in homed:
            raise HTTPException(400, "Achse Y ist nicht referenziert — erst homen")
        if axis != "y" and y_now > JOG_LOADED_Y_MM:
            raise HTTPException(409, JOG_BIG_NEEDS_ROOM)
        if axis == "y" and target > JOG_FREE_Y_MM and target > current:
            raise HTTPException(409, JOG_BIG_FORWARD)
        if axis == "y" and loaded and target > JOG_LOADED_Y_MM and target > current:
            raise HTTPException(409, JOG_BIG_LOADED)
    schnell = 3000 if abs(delta) > JOG_NEAR_MM else 1500
    try:
        feed = max(60, min(6000, int(request.get("feed") or schnell)))
    except (TypeError, ValueError, OverflowError):
        feed = schnell
    script = f"G90\nG1 {axis.upper()}{target:g} F{feed}\nM400"
    # Noch einmal prüfen und zählen: Während der Positionsabfrage kann die Farm gestartet, der
    # Notaus ausgelöst oder „Home“ losgeschickt worden sein.
    db.expire_all()
    leer = magnet and autofarm.gripper_empty_known()
    if autofarm.hand_moves() != read_at:
        raise HTTPException(409, ARM_MOVED)        # das Ziel rechnet mit der alten Lage
    if (magnet and not leer and not loaded and axis == "y" and abs(delta) > JOG_NEAR_MM
            and target > JOG_LOADED_Y_MM and target > current):
        raise HTTPException(409, JOG_BIG_LOADED)
    klipper = _klipper(db, bewegt=True, bucht=False)
    # Im Fach oder Drucker genügt eine Berührung, dann hält der Magnet eine Platte. Fährt der
    # leere Arm nur gerade zurück (so steht er nach jedem Ablegen), berührt er nichts mehr.
    touched = magnet and not (leer and axis == "y" and delta < 0) \
        and not _in_front(pos, homed, target if axis == "y" else None)

    def book() -> None:                            # zählen, buchen und senden in einem Zug
        _klipper(db, bewegt=True, greift=axis == "y")
        if touched:
            autofarm.set_hand_plate(True)
    running = await _fire_moonraker_script(f"{_base(klipper)}/printer/gcode/script", script,
                                           expect=read_at, book=book)
    return {"success": True, "axis": axis, "from": round(current, 3), "to": target,
            "running": running, "hand_plate": bool(autofarm._farm.get("_hand_plate"))}


def _in_front(pos: list, homed: str, target_y) -> bool:
    """Bleibt der Arm bei diesem Schritt vor Regal und Drucker? Unbekannt heißt nein."""
    try:
        y = float(pos[1])
    except (IndexError, TypeError, ValueError):
        return False
    return "y" in homed and y <= JOG_FREE_Y_MM and (target_y is None or target_y <= JOG_FREE_Y_MM)


async def _empty_y(db: Session, op: str, geom: dict, printer=None):
    """Y des Arms für „Vor Drucker fahren“ und „Fach anfahren“, wenn er sicher leer ist, sonst
    None: Dann zieht er sich erst ganz zurück."""
    from app.routers import autofarm
    if op.lower() not in ("move_to_printer", "move", "approach") or not autofarm.gripper_empty_known() \
            or _motion.gripper_motion(geom) != "magnet":
        return None
    try:
        klipper = _klipper(db)
        # Nur mit schnelleren Armfahrten: erst sicher stehen. Sonst das Lesen wie vorher.
        if _motion.reads_arm_strictly(geom) and (not klipper.is_active or not await _arm_still(klipper)):
            return None
        th = await _toolhead(klipper)
        homed = str(th.get("homed_axes") or "").lower()
        x, y = (float(v) for v in th["position"][:2])
        g = _motion.merge_defaults(geom)
        if "x" not in homed or "y" not in homed or _motion.beside_door(g, x):
            return None
        # Zum Drucker mit Tür: Sie kann von Hand halb geöffnet sein.
        if _motion.canon_op(op) == "move_to_printer" and _motion.printer_block(g, printer).get("door"):
            return None
        return y
    except (HTTPException, KeyError, IndexError, TypeError, ValueError):
        return None


# ── „Greifen testen“ direkt am Fach (Seite „Regal“, Auto Farm) ─────────────────
# Ein Tipp aufs Fach ohne neue Auswahl: darum strenger als der Test in der Kalibrierung.
# Nur bei STEHENDER Farm (auch eine Pause zählt nicht), nur eine eingetragene leere Platte,
# nur mit sicher leerem Greifer. Gefahren wird danach über run_ottoeject_op mit allen Prüfungen.
RACK_TEST_FARM = ("Die Auto Farm läuft oder ist pausiert. Am Fach geht „Greifen testen“ erst, "
                  "wenn sie gestoppt ist.")
RACK_TEST_NO_PLATE = "In diesem Fach ist keine leere Platte eingetragen."
RACK_TEST_BUSY_SLOT = "Das Fach ist belegt, gesperrt oder von einem Druck verdeckt."
RACK_TEST_REMEASURE = "Dieses Regal ist noch nicht eingemessen (Kalibrierung)"
RACK_TEST_NOT_HELD = "Zurücklegen geht hier nur direkt nach dem Greifen aus diesem Fach."
RACK_TEST_MOVED = ("Seit dem Griff wurde der Arm anders bewegt. Die Platte in der Kalibrierung ablegen "
                   "oder abnehmen.")
RACK_TEST_NO_LIFT = "Beim Ablegen stieße die Platte an die darüber (Kalibrierung, „Ablegen“)"
RACK_TEST_BELOW = ("Direkt darunter liegt etwas, die Platte ließe sich nicht zurücklegen. "
                   "Mit der untersten leeren Platte testen.")
RACK_TEST_NO_SLOT = "Dieses Fach gibt es nicht."
RACK_TEST_STILL = "Der Arm fährt noch. Kurz warten, bis er steht."
# Der letzte Griff oder das letzte Zurücklegen: key, op, state (pending = gesendet, aber noch
# nicht bestätigt · held · unsure), moves (hand_moves() samt dieser Fahrt), end (Soll-Endlage).
# Nur im Speicher: Nach einem Neustart ist die Herkunft unbekannt, dann wird nicht automatisch
# zurückgelegt.
_rack_test: Optional[dict] = None
_rack_test_busy = False      # Vormerkung: zwischen Prüfung und Senden liegen Abfragen


def _rack_test_end(script: str) -> Optional[dict]:
    """Wo steht der Arm, wenn das Script ganz durchlief? None = nicht vorhersagbar (relative
    Fahrt, Macro oder eigener Befehl ohne Fahrt danach auf allen drei Achsen)."""
    if _geometry_check.script_relative(script):
        return None
    end = {}
    for line in _move_lines(script):
        if re.fullmatch(rf"G[01](?:[XYZF]{_NUM})+", line, re.IGNORECASE):
            end.update((a.lower(), float(v)) for a, v in _geometry_check._COORD_RE.findall(line))
        elif not line.upper().startswith("M117"):      # nur Text fürs Display
            end.clear()
    return end if len(end) == 3 else None


def _rack_test_problem(db: Session, op: str, rack: int, slot: int) -> Optional[str]:
    """Warum darf am Fach nicht gefahren werden? → Text oder None. Ohne Nebenwirkung."""
    from app.routers import autofarm
    klipper = db.query(Device).filter(Device.device_type == PrinterType.KLIPPER).first()
    if not klipper:
        return "Klipper / OTTOeject nicht konfiguriert"
    if not klipper.is_active:
        return NOTAUS_AKTIV
    if autofarm._farm.get("running"):
        return RACK_TEST_FARM
    # Sonst bietet die Oberfläche die Fahrt an, und erst das Senden lehnt ab.
    if autofarm._farm.get("arm_check"):
        return arm_owner.UNCHECKED
    reason = autofarm.motion_owner()
    if reason:
        return reason
    geom = _motion.merge_defaults(_load_geometry())
    data = _rack_config() or {}
    view = rack_logic.rack_cfg(data, rack)
    if rack not in _motion.real_racks(geom) or not 1 <= slot <= int(view.get("slots_per_rack") or 0):
        return RACK_TEST_NO_SLOT
    if rack in (geom.get("remeasure") or []):
        return RACK_TEST_REMEASURE
    key = f"{rack}-{slot}"
    entry = (data.get("slots") or {}).get(key) or {}
    if op == "store":
        last = _rack_test or {}
        if (not autofarm._farm.get("_hand_plate") or last.get("key") != key
                or (last.get("op"), last.get("state")) != ("grab", "held")):
            return RACK_TEST_NOT_HELD
        if last["moves"] != autofarm.hand_moves():
            return RACK_TEST_MOVED
    elif not autofarm.gripper_empty_known():
        return autofarm.GRIPPER_BY_HAND if autofarm._farm.get("_hand_plate") else autofarm.GRIPPER_UNCLEAR
    if not entry.get("empty_plate"):
        return RACK_TEST_NO_PLATE
    if entry.get("status", "free") not in ("free", "ready") or key in _forecast.covered(data):
        return RACK_TEST_BUSY_SLOT
    if op == "grab":
        problem = start_checks.grab_problem(geom, data, "grab", rack, slot, removable=set())
        if problem:
            return problem
    # Auch vor dem Griff: Sonst hinge die Platte am Arm und ließe sich nicht zurücklegen.
    problem = start_checks.store_problem(geom, data, "store", rack, slot)
    if problem == start_checks.STORE_LIFT.format(rack):
        return RACK_TEST_NO_LIFT
    if problem:
        return RACK_TEST_BELOW
    try:                     # Einlege-Punkt fehlt, oder die Fahrt verließe die Achse
        _motion.build_op(geom, "store", rack=rack, slot=slot)
    except (_geometry_check.GeometryError, ValueError) as e:
        return str(e)
    return None


@router.get("/ottoeject/rack-test")
def rack_test_state(rack: int, slot: int, db: Session = Depends(get_db)):
    """Was geht an diesem Fach? `grab`/`store`: Grund der Sperre oder null. `held`: Die Platte
    aus diesem Fach hängt am Greifer. `pending`: Fahrt noch nicht bestätigt (POST confirm).
    `unsure`: Die Fahrt ließ sich nicht bestätigen, jemand muss nachsehen."""
    from app.routers import autofarm
    last = _rack_test or {}
    state = (last.get("state") if last.get("key") == f"{rack}-{slot}"
             and autofarm._farm.get("_hand_plate") else None)
    return {"grab": _rack_test_problem(db, "grab", rack, slot),
            "store": _rack_test_problem(db, "store", rack, slot),
            "held": state == "held", "pending": state == "pending", "unsure": state == "unsure"}


async def _confirm_rack_test(db: Session, key: str) -> dict:
    """Nach einer Fahrt, die länger dauerte als die Antwort: Ging sie wirklich zu Ende? Erst
    dann gilt die Platte als geholt oder abgelegt. Stillstand allein genügt nicht, nach einem
    Abbruch steht der Arm auch. Was sich nicht belegen lässt, bleibt „vielleicht belegt“."""
    global _rack_test
    from app.routers import autofarm
    last = _rack_test
    if not last or last["key"] != key or last["state"] == "unsure":
        return {"success": True, "confirmed": False, "unknown": True}
    if last["state"] == "held":
        return {"success": True, "confirmed": True, "op": "grab"}
    waiting = {"success": True, "confirmed": False, "moving": True}
    if _rack_test_busy:          # die Fahrt wird gerade erst gesendet
        return waiting
    try:
        objects = await _arm_objects(_klipper(db), "toolhead&idle_timeout&webhooks")
    except HTTPException as e:
        logger.warning(f"Rack test not confirmed, arm not readable: {e.detail}")
        objects = {}
    if _rack_test is not last or last["state"] != "pending":     # ein zweiter Aufruf war schneller
        return await _confirm_rack_test(db, key)
    db.expire_all()
    klipper = db.query(Device).filter(Device.device_type == PrinterType.KLIPPER).first()
    toolhead = objects.get("toolhead") or {}
    idle = (objects.get("idle_timeout") or {}).get("state")
    ok = (bool(klipper and klipper.is_active) and not autofarm._farm.get("running")
          and not autofarm.motion_owner() and last["moves"] == autofarm.hand_moves()
          and (objects.get("webhooks") or {}).get("state") == "ready"
          and all(a in str(toolhead.get("homed_axes") or "").lower() for a in "xyz"))
    if ok and idle == "Printing":
        return waiting
    try:
        ok = ok and idle in ("Ready", "Idle") and bool(last["end"]) and all(
            abs(float(toolhead["position"]["xyz".index(a)]) - v) <= 0.5 for a, v in last["end"].items())
    except (KeyError, IndexError, TypeError, ValueError):
        ok = False
    if not ok:
        last["state"] = "unsure"
        logger.warning(f"Rack test {last['op']} {key}: end of the move not confirmed")
        return {"success": True, "confirmed": False, "unknown": True}
    op = last["op"]
    if op == "store":
        autofarm.hand_plate(["store"], done=True)
        _rack_test = None
    else:
        last["state"] = "held"
    return {"success": True, "confirmed": True, "op": op}


@router.post("/ottoeject/rack-test")
async def run_rack_test(request: dict, db: Session = Depends(get_db)):
    """Body: {op: grab|store|confirm, rack, slot}. store = die eben geholte Platte zurücklegen,
    confirm = nach dem Ende einer laufenden Fahrt buchen (bewegt nichts)."""
    global _rack_test, _rack_test_busy
    from app.routers import autofarm, calibration
    op = str(request.get("op") or "")
    # Ein fehlendes Fach darf nicht zu Fach 1 werden (_whole nähme die Vorgabe).
    for name in ("rack", "slot"):
        if not request.get(name) or isinstance(request.get(name), bool):
            raise HTTPException(422, f"{name}: keine ganze Zahl")
    rack, slot = _whole(request, "rack"), _whole(request, "slot")
    if op == "confirm":
        return await _confirm_rack_test(db, f"{rack}-{slot}")
    if op not in ("grab", "store"):
        raise HTTPException(400, "Keine Operation angegeben")
    problem = _rack_test_problem(db, op, rack, slot)
    if problem:
        raise HTTPException(409, problem)
    if _rack_test_busy:
        raise HTTPException(409, RACK_TEST_STILL)
    _rack_test_busy = True
    try:
        # Fährt noch eine Handfahrt, würde der Test hinten angehängt.
        moves = autofarm.hand_moves()
        y = (await calibration._arm_position(db))["y"]

        def check_again():       # während jeder Abfrage kann sich alles geändert haben
            if autofarm.hand_moves() != moves:
                raise HTTPException(409, RACK_TEST_STILL)
            db.expire_all()      # sonst sähe die Sitzung einen neuen Notaus nicht
            text = _rack_test_problem(db, op, rack, slot)
            if text:
                raise HTTPException(409, text)

        check_again()
        # Steht der Arm vom Einmessen noch im Fach oder Drucker, zuerst gerade heraus
        # (wie „Greifen testen“ in der Kalibrierung).
        if op == "grab" and y > 280:
            if (await calibration.retract(db))["running"]:
                raise HTTPException(409, "Arm fährt noch — warten, bis er steht")
            moves += 1           # das Herausfahren selbst
            check_again()
        # Ab hier keine Abfrage mehr bis zum Senden. Der Stand VOR dem Senden zählt: Eine fremde
        # Fahrt während des Wartens auf die Antwort fiele sonst nicht auf.
        before, stand = _rack_test, autofarm.hand_moves() + 1
        last = _rack_test = {"key": f"{rack}-{slot}", "op": op, "state": "pending",
                             "moves": stand, "end": None}
        try:
            result = await run_ottoeject_op({"op": op, "rack": rack, "slot": slot}, db)
        except Exception:
            if autofarm.hand_moves() < stand:    # gezählt wird erst beim Senden
                _rack_test = before              # nichts gesendet: alles wie vorher
            else:
                last["state"] = "unsure"         # der Arm fährt womöglich trotzdem
            raise
        last["end"] = _rack_test_end(result["script"])
        if not result["running"]:                # Klipper hat das ganze Script quittiert
            if op == "grab":
                last["state"] = "held"
            else:
                _rack_test = None
        return result
    finally:
        _rack_test_busy = False


@router.post("/ottoeject/op")
async def run_ottoeject_op(request: dict, db: Session = Depends(get_db)):
    """Eine OTTOeject-Bewegung aus der gespeicherten Geometrie erzeugen und live senden.

    Body: {op: grab|store|eject|load|open_door|close_door|approach|park|home,
           rack?, slot?, printer?, nolift?, geometry?, force?}
    `geometry` optional = Vorschau/Test mit ungespeicherten Werten (sonst gespeicherte).
    `printer` = id des Druckers bei Drucker-Operationen (ohne Angabe: der erste).
    `force` = Achsprüfung übergehen (nur für den bewussten Ausnahmefall).
    """
    op = str(request.get("op") or "").strip()
    if not op:
        raise HTTPException(400, "Keine Operation angegeben")
    rack, slot = _whole(request, "rack"), _whole(request, "slot")
    geom = _geometry_from_request(request)
    _assert_free_way([_motion.canon_op(op)])
    if _motion.canon_op(op) in ("grab", "grab_magazine"):
        text = start_checks.grab_problem(_motion.merge_defaults(geom), _rack_config(), _motion.canon_op(op), rack, slot, removable=set())
        if text:
            raise HTTPException(409, text)
    elif _motion.canon_op(op) == "store" and rack and slot:
        text = start_checks.store_problem(_motion.merge_defaults(geom), _rack_config(), "store", rack, slot)
        if text:
            raise HTTPException(409, text)
    from app.routers import autofarm
    moves = autofarm.hand_moves()
    empty_y = await _empty_y(db, op, geom, request.get("printer"))
    empty_arm = await autofarm._empty_arm(_motion.canon_op(op), _motion.merge_defaults(geom))
    try:
        script = _motion.build_op(
            geom, op,
            rack=rack,
            slot=slot,
            nolift=request.get("nolift"),
            check=not request.get("force"),
            printer=request.get("printer"),
            empty_y=empty_y,
            empty_arm=empty_arm,
        )
    except (_geometry_check.GeometryError, ValueError) as e:
        # Bewegung würde die Achse verlassen → NICHT senden. Klipper würde sie mitten
        # im Ablauf abbrechen; hier kommt stattdessen eine Meldung mit Achse und Wert.
        raise HTTPException(400, str(e))
    logger.info(f"OTTOeject op {op!r} requested (rack={request.get('rack')}, slot={request.get('slot')}, "
                f"printer={request.get('printer')}, force={bool(request.get('force'))}, "
                f"unsaved geometry={'geometry' in request})")
    if _motion.canon_op(op) in PRINTER_TOUCHING_KINDS:
        block = _motion.printer_block(_motion.merge_defaults(geom), request.get("printer"))
        await _assert_printer_free(db, block.get("device_id"), zuordnen=True)
    # Falls ein gcode_override ein Geräte-Macro mit RACK=… aufruft: Nummer spiegeln.
    from app.routers import autofarm
    _assert_free_way([_motion.canon_op(op)])           # während der Abfragen kann sich das geändert haben
    used = empty_arm is not None or empty_y is not None
    if used and autofarm.hand_moves() != moves:
        raise HTTPException(409, ARM_MOVED)            # das Script rechnet mit der alten Lage
    stand = autofarm.hand_moves() + 1                  # _send_script zählt diese Fahrt mit
    script, running = await _send_script(
        db, script, _motion.canon_op(op),
        f"{rack}-{slot}", read_at=moves if used else None)
    # Eine selbst geschriebene Referenzfahrt darf danach weiterfahren, auch in den Drucker.
    if not running and [z.upper() for z in _move_lines(script)] == ["OTTOEJECT_HOME"]:
        autofarm.homed_by_hand(stand)
    return {"success": True, "op": op, "script": script, "running": running}


@router.post("/ottoeject/preview")
async def preview_ottoeject_op(request: dict):
    """Nur die G-code-Sequenz zeigen (ohne zu senden) — für die Anzeige."""
    op = str(request.get("op") or "").strip()
    if not op:
        raise HTTPException(400, "Keine Operation angegeben")
    geom = _geometry_from_request(request)
    rack, slot = _whole(request, "rack"), _whole(request, "slot")
    printer = request.get("printer")
    # `template` = die eingebaute Bewegung MIT Platzhaltern statt fertiger
    # Koordinaten — Startpunkt zum Bearbeiten, der über alle Regale/Fächer gilt.
    if request.get("template"):
        try:
            return {"success": True, "op": op, "template": True,
                    "script": _motion.op_template(geom, op, rack=rack, slot=slot)}
        except ValueError as e:
            raise HTTPException(400, str(e))
    try:
        # Vorschau prüft NICHT (check=False): sie soll auch unplausiblen G-code zeigen
        # können — die Probleme kommen daneben als `problems` mit.
        script = _motion.build_op(geom, op, rack=rack, slot=slot,
                                  nolift=request.get("nolift"), check=False,
                                  printer=printer)
    except ValueError as e:
        raise HTTPException(400, str(e))
    # Mit gespiegelten RACK=-Nummern wie beim Senden. Die Lage des Arms fließt hier nicht ein:
    # Mit schnelleren Armfahrten kann die gesendete Anfahrt von dieser abweichen.
    # Geprüft wird der eben gebaute G-code (das Spiegeln ändert nur RACK=-Nummern,
    # keine Koordinaten) — kein zweiter Aufbau nötig.
    return {"success": True, "op": op, "script": _mirror_for_device(script),
            "problems": _geometry_check.check_script(script, geom, op, rack, slot, printer)}
