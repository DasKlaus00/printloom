"""Vorschau vor der Nacht und Bericht am Morgen. Reine Funktionen: lesen und schreiben nichts.

Fach und leere Platte je Job sagt `forecast.plan` voraus, das Filament `spool_check`. Hier kommt
nur die Uhr dazu und die erste Stelle, an der es klemmt. Zeiten sind absolute Zeitpunkte mit
Zone, gerechnet wird in UTC (sonst ginge eine Nacht mit Zeitumstellung eine Stunde daneben).
"""
from datetime import datetime, time, timedelta, timezone

from app.services import forecast
from app.services.farm_queue import ACTIVE
from app.services.timestamps import as_aware

CHANGEOVER_S = 180          # Plattenwechsel je wartendem Job, wie useQueueEta in der Oberfläche
REPORT_MAX_H = 16


def job_seconds(job: dict, meta: dict, hist: dict):
    """Reine Druckzeit in Sekunden, None = unbekannt. Reihenfolge wie jobPrintSec in der
    Oberfläche. Beim laufenden Druck zählt nur die Restzeit des Druckers: Eine Schätzung
    wüsste nicht, wie viel schon gedruckt ist."""
    if job.get("status") == "printing":
        left = job.get("remaining") or 0
        if left > 0:
            return left * 60
        return 0 if (job.get("progress") or 0) >= 100 else None
    plate = job.get("plate")
    if plate is not None:
        times = (meta or {}).get("plate_times") or {}
        sec = times.get(str(plate)) or times.get(plate)
        if sec:
            return sec
    avg = ((hist or {}).get(str(job.get("fileId"))) or {}).get("avg_min")
    if avg:
        return round(avg * 60)
    return (meta or {}).get("time_seconds") or None


def _minutes(text) -> int:
    try:
        h, m = str(text).split(":")
        return (int(h) % 24) * 60 + (int(m) % 60)
    except ValueError:
        return 0


def _in_window(local: datetime, sched: list) -> bool:
    """Dieselbe Regel wie _now_in_operating_window der Farm (Test vergleicht beide)."""
    minute, day = local.hour * 60 + local.minute, local.weekday()
    d = sched[day]
    if d.get("enabled"):
        s, e = _minutes(d.get("start")), _minutes(d.get("end"))
        if s == e or (s < e and s <= minute < e) or (s > e and minute >= s):
            return True
    y = sched[day - 1]
    s, e = _minutes(y.get("start")), _minutes(y.get("end"))
    return bool(y.get("enabled") and s > e and minute < e)


def gate_start(at: datetime, sched: list, tz=None):
    """Frühester Druckstart ab `at` (mit Zone) nach den Betriebszeiten; None = nie.
    `tz`: Zone des Nutzers, ohne Angabe die des Servers."""
    local = at.astimezone(tz)
    if _in_window(local, sched):
        return at
    for ahead in range(8):
        day = local.date() + timedelta(days=ahead)
        d = sched[day.weekday()]
        if not d.get("enabled"):
            continue
        s = _minutes(d.get("start"))
        if s == _minutes(d.get("end")):
            s = 0
        start = datetime.combine(day, time(s // 60, s % 60), tzinfo=tz)
        start = (start if tz else start.astimezone()).astimezone(timezone.utc)
        if start > at:
            return start
    return None


def _iso(value):
    return value.astimezone(timezone.utc).isoformat(timespec="seconds") if value else None


def plan(jobs: list, predicted: dict, seconds: dict, now: datetime, gate=None) -> dict:
    """→ {"rows": [{id, sec, end, unsure}], "stop", "halt", "unsure", "spool_unknown", "end", "waits"}

    `jobs`: Warteschlange in Druckreihenfolge. `predicted`: Antwort von GET /autofarm/forecast
    mit spools=1. `seconds`: {Job-Nummer: Sekunden oder None}. `gate`: verschiebt einen Start
    in die Betriebszeit (None = keine Betriebszeiten).

    stop = {id, kind, at, continues, trays}: die erste Stelle, an der es klemmt. kind: no_slot,
    no_plate, no_material, spool_short, too_tall, by_hand. `at` = bis dahin läuft es (None =
    schon beim ersten Druck oder Uhrzeit unbekannt). `continues`: Die Farm macht mit dem
    nächsten Job weiter. `halt` hat dieselbe Form und ist die erste Stelle ohne `continues`: Ein
    ausgelassener Druck davor darf den echten Stillstand nicht verdecken. `end` ist None, sobald
    die Uhrzeit nicht mehr stimmen kann."""
    by_id = {r["id"]: r for r in predicted.get("jobs") or []}
    spools = predicted.get("spools") or {}
    full = predicted.get("full")
    clock = now.astimezone(timezone.utc)
    out = {"rows": [], "stop": None, "halt": None, "unsure": None, "spool_unknown": None, "end": None, "waits": False}
    last_end, halted, printed = None, False, 0

    def stop(job_id, kind, at, continues=False, trays=()):
        found = {"id": job_id, "kind": kind, "at": _iso(at), "continues": continues, "trays": list(trays)}
        out["stop"] = out["stop"] or found
        if not continues:
            out["halt"] = out["halt"] or found

    def unsure(job_id, reason):
        if out["unsure"] is None:
            out["unsure"] = {"id": job_id, "reason": reason}

    for job in jobs:
        row = by_id.get(job.get("id"))
        if row is None:
            continue
        jid, active = row["id"], job.get("status") in ACTIVE
        reason = row.get("reason")
        spool = spools.get(str(jid)) or {}
        before = clock if active and not printed else last_end
        if out["unsure"]:
            before = None
        entry = {"id": jid, "sec": None, "end": None, "unsure": False}
        out["rows"].append(entry)
        if halted or reason == forecast.LATER:
            halted = True
            continue
        if spool.get("state") == "unknown" and out["spool_unknown"] is None:
            out["spool_unknown"] = jid
        # Was vor diesem Druck fehlt.
        if reason == forecast.TOO_TALL:
            stop(jid, "too_tall", before, continues=True)
            continue
        if reason == forecast.NO_HEIGHT:            # die Farm lässt ihn aus
            unsure(jid, "height")
            entry["unsure"] = True
            continue
        if reason == forecast.FULL and full in ("defer", "skip"):
            stop(jid, "no_slot", before, continues=True)
            continue
        if not row.get("plate") and not active:
            stop(jid, "no_plate", before)
            halted = True
            continue
        if spool.get("state") == "no_material":
            stop(jid, "no_material", before)
            halted = True
            continue
        if spool.get("state") == "short":
            stop(jid, "spool_short", before, trays=spool.get("trays") or ())
        # Der Druck selbst.
        sec = seconds.get(jid)
        start = clock
        if not active:
            start = clock + timedelta(seconds=CHANGEOVER_S)
            if gate:
                gated = gate(start)
                if gated is None:
                    unsure(jid, "hours")
                else:
                    out["waits"] = out["waits"] or gated > start
                    start = gated
        if sec is None:
            unsure(jid, "duration")
        else:
            entry["sec"] = sec
            clock = start + timedelta(seconds=sec)
        printed += 1
        entry["unsure"] = out["unsure"] is not None
        last_end = None if entry["unsure"] else clock
        entry["end"] = _iso(last_end)
        # Was nach diesem Druck fehlt: Er wartet fertig im Drucker.
        if reason in (forecast.FULL, forecast.BY_HAND):
            stop(jid, "no_slot" if reason == forecast.FULL else "by_hand", last_end)
            halted = True
    out["end"] = _iso(last_end)
    return out


def _slot(value):
    text = str(value or "")
    return text if text and not text.endswith("-0") else None      # „1-0" = noch kein Fach


def _there(slots: dict, slot, name):
    """Liegt der Druck noch in seinem Fach? None = lässt sich nicht sagen."""
    entry = (slots or {}).get(slot) if slot else None
    if not isinstance(entry, dict):
        return None
    if entry.get("status") == "done" and entry.get("file_name") == name:
        return True
    return False if entry.get("status") in ("free", "ready") else None


def farm_state(farm: dict, estop: bool) -> dict:
    """Ob die Farm gerade arbeitet → {state, title, error}. state: off, running, paused, halted
    (Fehlerhalt oder offener Hinweis), waiting, estop. `title` ist ein fester deutscher Satz der
    Fehlerkarte, `error` der Meldungstext der Farm; was fehlt, bleibt None."""
    help_ = farm.get("error_help") or {}
    title, error = help_.get("title"), farm.get("error")
    # Nach dem Notaus bleibt der Grund stehen, auch wenn der Betrieb schon wieder freigegeben ist.
    if estop or (not farm.get("running") and farm.get("stop_reason") == "Notaus"):
        state = "estop"
    elif not farm.get("running"):
        if not title and farm.get("recovery"):
            title = "Der letzte Lauf wurde unterbrochen"
        state = "halted" if title or error else "off"
    elif farm.get("paused"):
        state = "halted" if help_ else "paused"
    else:
        state = "waiting" if help_ or error else "running"
    # Nach einer Übernahme fährt bis zur Bestätigung nichts, ob die Farm läuft oder nicht.
    if state != "estop" and farm.get("arm_check"):
        state, title = "halted", "Ein anderes Printloom hat den Arm bewegt"
    return {"state": state, "title": title, "error": error}


def report(completed: list, jobs: list, farm: dict, slots: dict, since, now: datetime,
           estop: bool = False) -> dict:
    """Was seit `since` fertig oder fehlgeschlagen ist, höchstens die letzten 16 Stunden.
    `completed`: Historie (farm_completed.json), neueste zuerst. `farm`: Status der Farm."""
    earliest = now - timedelta(hours=REPORT_MAX_H)
    since = max(since, earliest) if since else earliest
    done, failed, failed_ids = [], [], set()
    for item in completed if isinstance(completed, list) else []:
        if not isinstance(item, dict):
            continue
        ended = as_aware(item.get("ended_at"))
        if ended is None or ended <= since:
            continue
        slot, name = _slot(item.get("slot")), item.get("fileName") or ""
        row = {"name": name, "plate": item.get("plate"), "plateTotal": item.get("plateTotal"),
               "ended_at": _iso(ended), "slot": slot}
        if item.get("status") == "done":
            done.append({**row, "there": _there(slots, slot, name)})
        else:
            failed.append({**row, "status": item.get("status"), "reason": item.get("reason") or ""})
            failed_ids.add((item.get("jobId"), name))
    open_jobs = []
    for job in jobs:
        deferred = job.get("deferred") if job.get("status") == "pending" else None
        if job.get("status") != "error" and not deferred:
            continue
        open_jobs.append({"id": job.get("id"), "name": job.get("fileName") or "",
                          "plate": job.get("plate"), "plateTotal": job.get("plateTotal"),
                          "status": "deferred" if deferred else "error",
                          # Schon unter den Fehlschlägen genannt: Die Oberfläche zeigt ihn dann nur
                          # dort. In der Liste bleibt er, sonst käme die geschlossene Karte wieder.
                          "listed": not deferred and (job.get("id"), job.get("fileName") or "") in failed_ids,
                          "reason": (deferred.get("reason") if deferred else job.get("reason")) or ""})
    if estop or not farm.get("running"):
        state, reason = "off", "Notaus" if estop else farm.get("stop_reason")
    else:
        state = "paused" if farm.get("paused") else "waiting" if farm.get("error") else "running"
        reason = None
    return {"since": _iso(since), "now": _iso(now), "limited": since == earliest,
            "done": done, "failed": failed, "open": open_jobs,
            "farm": {"state": state, "stop_reason": reason, "error": farm.get("error")},
            "pending": sum(j.get("status") == "pending" for j in jobs)}
