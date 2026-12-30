"""Wie lange dauert ein Plattenwechsel, Schritt für Schritt?

Ein Wechsel reicht vom Druckende bis zum nächsten Druckstart. Gemessen wird mit der
monotonen Uhr. Zeit, in der die Farm pausiert oder auf Arbeit wartet, wird getrennt
ausgewiesen und zählt nicht in den Schnitt.

Nur Anzeige: Kein Fehler hier darf die Farm aufhalten, deshalb fängt jeder Aufruf alles ab.
"""
import asyncio
import functools
import logging
import time
from contextlib import contextmanager

from app.paths import db_path
from app.services import storage
from app.services.timestamps import now_iso

logger = logging.getLogger(__name__)

PATH = db_path("step_times.json")
KEEP = 10                 # so viele abgeschlossene Wechsel bilden den Schnitt
TICK_S = 0.5              # wie fein Pausen erkannt werden

_clock = time.monotonic
_change = None            # der laufende Wechsel oder None


def _safe(fn):
    @functools.wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as e:
            logger.warning(f"step times: {fn.__name__} failed: {e}")
            return None
    return run


class _Change:
    def __init__(self, waiting):
        self.probe = waiting
        self.start = self.last = _clock()
        self.waiting = bool(waiting())
        self.wait = 0.0
        self.end = None           # Zeitpunkt des nächsten Druckstarts
        self.steps = []
        self.open = []
        self.task = asyncio.get_running_loop().create_task(self._tick())

    async def _tick(self):
        while True:
            await asyncio.sleep(TICK_S)
            _safe(self.advance)()

    def advance(self) -> float:
        now = _clock()
        if self.waiting:
            if self.end is None:
                self.wait += now - self.last
            for rec in self.open:
                rec["wait_s"] += now - self.last
        self.last = now
        self.waiting = bool(self.probe())
        return now

    def record(self, complete: bool) -> dict:
        now = self.advance()
        for rec in self.open:
            rec["seconds"] = now - self.start - rec["start_s"]
        total = (self.end if self.end is not None else now) - self.start
        return {"at": now_iso(), "complete": complete, "total_s": round(total, 1),
                "wait_s": round(self.wait, 1),
                "steps": [{**r, **{k: round(r[k], 1) for k in ("start_s", "seconds", "wait_s")}}
                          for r in self.steps]}


def reset() -> None:
    """Den laufenden Wechsel ohne Spur verwerfen (neuer Farmlauf)."""
    global _change
    if _change is not None:
        _safe(_change.task.cancel)()
    _change = None


def _finish(complete: bool) -> None:
    change = _change
    if change is None:
        return
    try:
        if change.steps:
            _save(change.record(complete))
    finally:
        reset()


@_safe
def begin(waiting) -> None:
    """Der Druck ist zu Ende. `waiting()` sagt, ob die Farm gerade auf jemanden wartet."""
    global _change
    _finish(False)
    _change = _Change(waiting)


@contextmanager
def step(st: dict):
    """Die Dauer eines Schritts festhalten. Verlässt ihn ein Fehler, ist der Wechsel
    abgebrochen."""
    change, rec = _change, None
    if change is not None:
        rec = _safe(_open)(change, st)
    ok = False
    try:
        yield
        ok = True
    finally:
        if rec is not None and change is _change:
            _safe(_close_step)(change, rec)
            if not ok:
                abort()


def _open(change, st: dict) -> dict:
    now = change.advance()
    kind = str(st.get("type") or "?")
    rec = {"type": kind, "value": str(st.get("value") or "")[:80], "label": str(st.get("label") or kind)[:80],
           "start_s": now - change.start, "seconds": 0.0, "wait_s": 0.0}
    change.steps.append(rec)
    change.open.append(rec)
    return rec


def _close_step(change, rec: dict) -> None:
    now = change.advance()
    rec["seconds"] = now - change.start - rec["start_s"]
    change.open.remove(rec)


@_safe
def print_started() -> None:
    if _change is not None and _change.end is None:
        _change.end = _change.advance()


@_safe
def close() -> None:
    """Am Ende jeder Schrittgruppe: Ist der nächste Druck gestartet, ist der Wechsel fertig."""
    if _change is not None and _change.end is not None:
        _finish(True)


@_safe
def abort() -> None:
    """Abgebrochen (Fehler, Stopp): anzeigen ja, in den Schnitt nein. Ist der nächste Druck
    schon gestartet, war der Wechsel selbst vollständig."""
    if _change is not None:
        _finish(_change.end is not None)


def _number(v) -> bool:
    # Obergrenze statt isfinite: eine 400-stellige Zahl ließe sich nicht einmal prüfen.
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1e12


def _valid(record) -> bool:
    return (isinstance(record, dict) and _number(record.get("total_s")) and _number(record.get("wait_s"))
            and isinstance(record.get("steps"), list)
            and all(isinstance(s, dict) and isinstance(s.get("type"), str) and isinstance(s.get("label"), str)
                    and isinstance(s.get("value", ""), str)
                    and all(_number(s.get(k)) for k in ("start_s", "seconds", "wait_s"))
                    for s in record["steps"]))


def _read() -> tuple:
    """(abgeschlossene Wechsel, letzter Wechsel). Eine defekte Datei gilt als leer."""
    data = storage.finite(storage.read_json(PATH, {}))   # NaN ließe sich nicht verschicken
    data = data if isinstance(data, dict) else {}
    changes = data.get("changes")
    changes = [c for c in changes if _valid(c)] if isinstance(changes, list) else []
    last = data.get("last")
    return changes[-KEEP:], last if _valid(last) else None


def _save(record: dict) -> None:
    changes, _last = _read()
    if record["complete"]:
        changes = [*changes, record][-KEEP:]
    storage.write_json(PATH, {"changes": changes, "last": record})


def _by_step(record: dict) -> dict:
    """Derselbe Schritt kann zweimal vorkommen (Referenzfahrt): mitzählen, der wievielte."""
    seen, out = {}, {}
    for s in record["steps"]:
        key = (s["type"], s.get("value"), s["label"])
        seen[key] = seen.get(key, 0) + 1
        out[(*key, seen[key])] = s
    return out


def _mean(values: list):
    return round(sum(values) / len(values), 1) if values else None


def summary() -> dict:
    """Nur lesen. Dauern im Schnitt ohne Wartezeit; None = noch nichts gemessen."""
    changes, last = _read()
    per_step: dict = {}
    for c in changes:
        for key, s in _by_step(c).items():
            per_step.setdefault(key, []).append(max(0.0, s["seconds"] - s["wait_s"]))
    if last is not None:
        steps = [{**s, "average_s": _mean(per_step.get(key, [])), "average_n": len(per_step.get(key, []))}
                 for key, s in _by_step(last).items()]
        last = {**last, "steps": steps}
    return {"last": last, "count": len(changes),
            "average_total_s": _mean([max(0.0, c["total_s"] - c["wait_s"]) for c in changes])}
