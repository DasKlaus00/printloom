"""Trockenlauf für das Kompakt-Regal: Ablauf und Zustand, ohne Geräte und Dateien.

Eine leere Platte aus der echten Quelle holen, vor den Drucker fahren, in ein
freies Fach von Regal 1 legen. Jede Bewegung braucht eine eigene Freigabe. Gesendet
und gebucht wird in routers/dry_run.py; hier steht nur, was gilt:

  • höchstens eine Fahrt zur Zeit, und nur der nächste Schritt wird angenommen
  • 9 Minuten ohne Freigabe: Ende ohne Bewegung (nach 10 schaltet Klipper die Motoren ab)
  • Abbruch während einer Fahrt wirkt erst, wenn sie zurück ist. Bis dahin gilt der
    Arm als belegt.

Der Zustand liegt bewusst nur im Speicher: Nach einem Neustart fährt nichts weiter.
Was im Greifer hängt, steht in farm_state.json.
"""
from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass
from typing import Callable, Optional

from app.services import rack_logic
from app.services.geometry_check import problem

OWNER = "Trockenlauf läuft — erst beenden"
RELEASE_TIMEOUT_S = 9 * 60     # unter Klippers idle_timeout (10 min)
TOTAL_STEPS = 3
OPS = ("grab", "move_to_printer", "store")

_clock = time.monotonic      # in Tests ersetzbar


def reason(code: str, template: str, params=()) -> dict:
    """Ein Grund als Vorlage + Werte (wie geometry_check), damit die Oberfläche ihn
    einzeln anzeigen und übersetzen kann."""
    return problem(code, "error", template, params)


class StepRefused(Exception):
    """Diese Freigabe gilt nicht (kein Lauf, Fahrt unterwegs, falsche Nummer)."""

    def __init__(self, why: dict):
        super().__init__(why["message"])
        self.why = why


@dataclass
class Run:
    source: str                              # Fach der leeren Platte, „3-1"
    target: str                              # Zielfach in Regal 1
    device_id: Optional[int]
    block_id: str
    printer_name: str
    on_end: Optional[Callable] = None
    done: int = 0
    busy: bool = False
    state: str = "waiting"                   # waiting|moving|done|stopped|expired|failed|aborted
    requested: Optional[tuple] = None        # (state, Grund) während einer Fahrt angefordert
    end_reason: Optional[dict] = None
    deadline: float = 0.0
    cleaned: bool = False                    # Platte nach dem Lauf aus dem Zielfach genommen
    timer: Optional[asyncio.TimerHandle] = None

    @property
    def ended(self) -> bool:
        return self.state not in ("waiting", "moving")


_run: Optional[Run] = None


def reset() -> None:
    global _run
    if _run is not None:
        _cancel_timer(_run)
    _run = None


def _cancel_timer(run: Run) -> None:
    if run.timer is not None:
        run.timer.cancel()
        run.timer = None


def _arm_timer(run: Run) -> None:
    """Die Frist läuft von selbst ab, auch wenn niemand fragt."""
    _cancel_timer(run)
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:            # ohne Ereignisschleife greift current()
        return
    run.timer = loop.call_later(max(0.0, run.deadline - _clock()) + 0.05, _expire, run)


def _expire(run: Run) -> None:
    run.timer = None
    if run is not _run or run.ended or run.busy:
        return                      # während einer Fahrt stellt release() neu
    if _clock() > run.deadline:
        end(run, "expired", reason("expired", "{0} Minuten ohne Freigabe — Trockenlauf beendet, "
                                              "der Arm fährt nicht weiter",
                                   [int(RELEASE_TIMEOUT_S // 60)]))
    else:
        _arm_timer(run)


def start(source: str, target: str, device_id, block_id: str, printer_name: str,
          on_end: Optional[Callable] = None) -> Run:
    global _run
    if active():
        raise StepRefused(reason("already_running", OWNER))
    _run = Run(source, target, device_id, block_id, printer_name, on_end,
               deadline=_clock() + RELEASE_TIMEOUT_S)
    _arm_timer(_run)
    return _run


def peek() -> Optional[Run]:
    """Der letzte Lauf, ohne etwas zu ändern (für Status-Abfragen)."""
    return _run


def current() -> Optional[Run]:
    """Vor jeder Entscheidung: eine abgelaufene Frist gilt, auch wenn der Timer noch
    nicht dran war."""
    if _run is not None:
        if not _run.ended and not _run.busy and _clock() > _run.deadline:
            _expire(_run)
    return _run


def active() -> bool:
    run = current()
    return run is not None and not run.ended


def end(run: Run, state: str, why: Optional[dict] = None) -> None:
    if run.ended:
        return
    run.state, run.end_reason, run.busy = state, why, False
    _cancel_timer(run)
    if run.on_end:
        run.on_end(run)


def request_end(state: str, why: dict) -> bool:
    """Stopp oder Notaus. → True, wenn noch eine Fahrt läuft und das Ende erst danach
    wirkt."""
    run = current()
    if run is None or run.ended:
        return False
    if run.busy:
        run.requested = run.requested or (state, why)
        return True
    end(run, state, why)
    return False


def abort(source: str = "Notaus") -> None:
    request_end("aborted", reason("aborted", "{0}: Trockenlauf abgebrochen", [source]))


def claim(step) -> Run:
    """Die Freigabe für Schritt `step` annehmen. Ohne await zwischen Prüfen und
    Setzen: Zwei gleichzeitige Freigaben ergeben genau eine Fahrt."""
    run = current()
    if run is None or run.ended:
        raise StepRefused(reason("not_running", "Kein Trockenlauf aktiv"))
    if run.busy:
        raise StepRefused(reason("busy", "Dieser Schritt wird gerade ausgeführt"))
    if step != run.done + 1:
        raise StepRefused(reason("wrong_step", "Falscher Schritt — als Nächstes kommt Schritt {0}",
                                 [run.done + 1]))
    run.busy = True
    return run


def release(run: Run) -> None:
    """Freigabe zurückgeben, ohne dass etwas fuhr (Voraussetzung fehlt)."""
    run.busy = False
    if not run.ended:
        run.state = "waiting"
        if run.requested:
            end(run, *run.requested)
        else:
            _arm_timer(run)


def completed(run: Run) -> None:
    """Die Fahrt ist gelungen und gebucht."""
    run.done += 1
    run.deadline = _clock() + RELEASE_TIMEOUT_S
    run.busy = False
    if run.done >= TOTAL_STEPS:
        end(run, "done")
        return
    release(run)


# ── Plan aus dem Regal-Bestand ──────────────────────────────────────────────
def plan_slots(data: dict, source: Optional[str] = None) -> tuple:
    """→ (Quelle, Ziel) als „Regal-Fach", None = es gibt keins.

    Quelle wie in der Farm (compact_plate_source), Ziel wie ein Druck von Plattendicke,
    aber nur in Regal 1 (bei verschieden gebauten Regalen: wo auch die Farm ablegt). `source` nennt die schon gegriffene Platte: Dann wird nur
    das Ziel neu gerechnet."""
    if source is None:
        src = rack_logic.compact_plate_source(data)
        if not src:
            return None, None
        source = f"{src[0]}-{src[1]}"
    slots = dict((data or {}).get("slots") or {})
    slots[source] = {**(slots.get(source) or {}), "empty_plate": False}
    after = {**data, "slots": slots}
    if rack_logic.is_mixed(data):
        return source, rack_logic.store_slot(after, rack_logic.PLATE_MM)
    target = rack_logic.compact_store_slot({**after, "num_racks": 1}, rack_logic.PLATE_MM)
    return source, target


def step_texts(run: Run) -> list:
    """Die drei Schritte als Text (Vorlage + Werte) mit ihrem Ziel."""
    src_r, src_s = run.source.split("-")
    dst_r, dst_s = run.target.split("-")
    texts = (
        (reason("grab", "Leere Platte aus Regal {0} Fach {1} holen", [src_r, src_s]), run.source),
        (reason("move_to_printer", "Mit der Platte vor den Drucker „{0}“ fahren",
                [run.printer_name]), None),
        (reason("store", "Leere Platte in Regal {0} Fach {1} ablegen", [dst_r, dst_s]), run.target),
    )
    out = []
    for i, ((text, target), op) in enumerate(zip(texts, OPS), start=1):
        out.append({"step": i, "op": op, "target": target, "done": i <= run.done,
                    "text": {k: text[k] for k in ("template", "params", "message")}})
    return out


def _after_hint(run: Run) -> tuple:
    """→ (Hinweis, abzuräumendes Fach) nach dem Ende, sonst (None, None)."""
    if run.state == "done" and not run.cleaned:
        return (reason("cleanup", "Die leere Platte aus Regal {0} Fach {1} nehmen — sonst druckt "
                                  "die Farm nicht in dieses Regal", run.target.split("-")),
                run.target)
    if run.state == "failed" and run.done == 0:
        # Gebucht ist nichts: Die Platte kann im Fach, verschoben oder am Arm sein.
        return (reason("check_source", "Regal {0} Fach {1} nachsehen — das Greifen der leeren "
                                       "Platte ist gescheitert", run.source.split("-")), None)
    return None, None


def status() -> dict:
    run = peek()
    if run is None:
        return {"active": False, "busy": False, "state": "idle", "step": None,
                "total": TOTAL_STEPS, "steps": [], "source": None, "target": None,
                "end_reason": None, "stop_requested": False, "expires_in_s": None,
                "hint": None, "cleanup_slot": None}
    offen = not run.ended
    hint, cleanup_slot = _after_hint(run)
    return {
        "hint": hint,
        "cleanup_slot": cleanup_slot,
        "active": offen,
        "busy": run.busy,
        "state": "moving" if offen and run.busy else run.state,
        "step": run.done + 1 if offen else None,
        "total": TOTAL_STEPS,
        "steps": step_texts(run),
        "source": run.source,
        "target": run.target,
        "end_reason": run.end_reason,
        "stop_requested": bool(run.requested),
        "expires_in_s": max(0, int(run.deadline - _clock())) if offen and not run.busy else None,
    }


# ── Halbe Geschwindigkeit ───────────────────────────────────────────────────
_M220_RE = re.compile(r"(?im)^(\s*M220(?!\d)[^;\n]*?S)\s*(\d+(?:\.\d+)?)")


def half_speed(script: str, restore: str) -> str:
    """Jede M220-Angabe halbieren (auch die aus eigenem G-code) und danach `restore`
    anhängen: das normale Tempo im selben Script, damit kein halbes weiterwirkt."""
    halved = _M220_RE.sub(lambda m: f"{m.group(1)}{max(1, round(float(m.group(2)) / 2))}", script)
    return f"{halved}\n{restore}"
