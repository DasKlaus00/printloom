"""Was Printloom einmal am Tag von selbst erledigt: die Sicherung und der Morgenbericht.

Die Sicherung ist dasselbe Backup wie auf der System-Seite, ohne Zugangsdaten, und bleibt auf
diesem Rechner (`db/auto-backups/`). Sie ist ab Werk an. Der Bericht geht als Web-Push über
den Push-Dienst des Browsers ins Internet und ist deshalb ab Werk aus.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
from datetime import datetime, timedelta

from app.paths import db_path
from app.services import storage
from app.services.timestamps import as_aware

logger = logging.getLogger(__name__)

SETTINGS_PATH = db_path("nightly.json")
STATE_PATH = db_path("nightly_state.json")
BACKUP_DIR = db_path("auto-backups")

DEFAULTS = {"backup_enabled": True, "backup_time": "03:00", "backup_keep": 14,
            "report_enabled": False, "report_time": "07:00"}
KEEP_RANGE = (2, 90)
TICK_S = 60
# War Printloom morgens aus, kommt der Bericht noch bis so viele Stunden später. Abends
# wäre er keiner mehr.
REPORT_LATE_H = 4

_HHMM = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
_DAILY = re.compile(r"printloom-(\d{4}-\d{2}-\d{2})\.json")
_ANY = re.compile(r"printloom-\d{4}-\d{2}-\d{2}(?:(-vor-zurueckholen|-von-hand)-\d{6})?\.json")
BEFORE, BY_HAND = "-vor-zurueckholen", "-von-hand"
# Stände von direkt vor einem Zurückholen und die von Hand gesicherten. Sie ersetzen nie die
# Sicherung der Nacht: Wer nach einer Fehleinstellung sichert, braucht gerade die.
KEEP = {BEFORE: 5, BY_HAND: 10}

_task: asyncio.Task | None = None


# ── Einstellungen ────────────────────────────────────────────────────────────

def _valid(key: str, value) -> bool:
    default = DEFAULTS[key]
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int):
        return isinstance(value, int) and not isinstance(value, bool) and KEEP_RANGE[0] <= value <= KEEP_RANGE[1]
    return isinstance(value, str) and bool(_HHMM.fullmatch(value))


def settings() -> dict:
    """Gespeicherte Werte; ein unbrauchbarer fällt auf die Vorgabe zurück."""
    data = storage.read_json(SETTINGS_PATH, {})
    data = data if isinstance(data, dict) else {}
    return {k: data[k] if k in data and _valid(k, data[k]) else v for k, v in DEFAULTS.items()}


def save_settings(changes: dict) -> dict:
    """ValueError mit dem Namen des Felds, wenn etwas nicht stimmt; dann bleibt alles, wie es war."""
    for key, value in changes.items():
        if key not in DEFAULTS or not _valid(key, value):
            raise ValueError(key)
    storage.read_json_checked(SETTINGS_PATH, {}, expect=dict)      # kaputt: nicht überschreiben
    out = {**settings(), **changes}
    storage.write_json(SETTINGS_PATH, out)
    return out


# ── Sicherung ────────────────────────────────────────────────────────────────

def backups() -> list:
    """Vorhandene Sicherungen, neueste zuerst: {name, date, before_restore, by_hand, size, saved_at}."""
    out = []
    try:
        names = os.listdir(BACKUP_DIR)
    except (FileNotFoundError, NotADirectoryError):
        return []
    for name in names:
        m = _ANY.fullmatch(name)
        if not m:
            continue
        try:
            st = os.stat(os.path.join(BACKUP_DIR, name))
        except OSError:
            continue
        out.append({"name": name, "date": name[10:20], "before_restore": m[1] == BEFORE, "by_hand": m[1] == BY_HAND,
                    "size": st.st_size, "saved_at": datetime.fromtimestamp(st.st_mtime).astimezone()
                    .isoformat(timespec="seconds")})
    return sorted(out, key=lambda b: (b["saved_at"], b["name"]), reverse=True)


def read_backup(name: str) -> dict:
    """KeyError = gibt es nicht (nur eigene Dateinamen, kein Pfad von außen)."""
    if not isinstance(name, str) or not _ANY.fullmatch(name):
        raise KeyError(name)
    path = os.path.join(BACKUP_DIR, name)
    if not os.path.isfile(path):
        raise KeyError(name)
    return storage.read_json_checked(path, None, expect=dict)


def _keep_days() -> int:
    """Wie viele tägliche Sicherungen bleiben. Ist die Einstellung unlesbar, so viele wie
    erlaubt: Auf Verdacht wird keine Sicherung gelöscht."""
    try:
        data = storage.read_json_checked(SETTINGS_PATH, {}, expect=dict)
    except storage.BrokenFile as e:
        logger.warning(f"Backup settings unreadable, keeping all allowed backups: {e}")
        return KEEP_RANGE[1]
    keep = data.get("backup_keep", DEFAULTS["backup_keep"])
    return keep if _valid("backup_keep", keep) else KEEP_RANGE[1]


def _prune(keep: int, fresh: str, wanted: str = "") -> None:
    """Nur eigene Dateien, und erst, nachdem die neue (`fresh`) geschrieben ist. Die bleibt
    immer: Ging die Uhr einmal vor, wäre sie sonst nach Datum die älteste und fiele sofort.
    Ebenso `wanted`, die gerade zurückgeholt wird."""
    kinds = {None: keep, **KEEP}
    all_, old = [b for b in backups() if b["name"] != fresh], []
    for kind, n in kinds.items():
        same = [b for b in all_ if _ANY.fullmatch(b["name"])[1] == kind]
        if kind is None:
            same.sort(key=lambda b: b["date"], reverse=True)
        old += same[n - (_ANY.fullmatch(fresh)[1] == kind):]
    for b in old:
        if b["name"] == wanted:
            continue
        try:
            os.remove(os.path.join(BACKUP_DIR, b["name"]))
        except OSError as e:
            logger.warning(f"Old automatic backup not removed ({b['name']}): {e}")


def write_backup(now: datetime, kind: str = "", wanted: str = "") -> str:
    """Den jetzigen Stand sichern → Dateiname. Wirft, wenn eine Datendatei unlesbar ist
    (HTTPException aus system._build_backup): Dann bleibt der letzte gute Stand der neueste."""
    from app.routers import system
    data = system._build_backup(False, None)
    name = f"printloom-{now:%Y-%m-%d}" + (f"{kind}-{now:%H%M%S}" if kind else "") + ".json"
    storage.write_json(os.path.join(BACKUP_DIR, name), data)
    _prune(_keep_days(), name, wanted)
    return name


def _at(now: datetime, hhmm: str) -> datetime:
    return now.replace(hour=int(hhmm[:2]), minute=int(hhmm[3:]), second=0, microsecond=0)


def backup_due(now: datetime, conf: dict) -> datetime | None:
    """Welcher Tag noch gesichert werden muss. War Printloom zur eingestellten Zeit aus, wird
    nachgeholt; am nächsten Morgen als Sicherung von gestern, damit die von heute Abend bleibt."""
    if not conf["backup_enabled"]:
        return None
    late = now < _at(now, conf["backup_time"])
    day = now - timedelta(days=1) if late else now
    days = [day, now] if late else [day]
    done = any(os.path.exists(os.path.join(BACKUP_DIR, f"printloom-{d:%Y-%m-%d}.json")) for d in days)
    return None if done else day


# ── Morgenbericht ────────────────────────────────────────────────────────────

def report_due(now: datetime, conf: dict, last_date: str) -> bool:
    at = _at(now, conf["report_time"])
    return bool(conf["report_enabled"]) and last_date != f"{now:%Y-%m-%d}" \
        and at <= now < at + timedelta(hours=REPORT_LATE_H)


def _duration(minutes: float) -> str:
    m = int(round(minutes))
    return f"{m // 60} h {m % 60:02d} min" if m >= 60 else f"{m} min"


def report_text(items: list, since: datetime, farm: dict, rack: dict | None) -> str:
    """Die erste Zeile ist die Überschrift der Meldung. Was nicht bekannt ist, steht nicht da."""
    from app.services import rack_logic
    fresh = [i for i in items if isinstance(i, dict)
             and (as_aware(i.get("ended_at")) or since) > since]
    done = [i for i in fresh if i.get("status") == "done"]
    failed = [i for i in fresh if i.get("status") != "done"]
    head = f"{len(done)} {'Druck' if len(done) == 1 else 'Drucke'} fertig" if done else "Kein Druck fertig geworden"
    lines = [f"☀ Printloom — {head}" + (f", {len(failed)} fehlgeschlagen" if failed else "")]
    minutes = sum(float(i.get("duration_min") or 0) for i in done)
    if minutes:
        lines.append(f"Druckzeit der letzten 24 Stunden: {_duration(minutes)}")
    if failed:
        lines.append("Fehlgeschlagen: " + ", ".join(str(i.get("fileName") or "?") for i in failed[:3])
                     + (" …" if len(failed) > 3 else ""))
    waiting = sum(1 for j in farm.get("jobs") or [] if j.get("status") == "pending")
    if farm.get("paused"):
        lines.append("⏸ Die Farm ist pausiert" + (f": {farm['error']}" if farm.get("error") else ""))
    elif farm.get("running"):
        lines.append(f"Die Farm läuft, {waiting} {'Auftrag wartet' if waiting == 1 else 'Aufträge warten'}")
    else:
        lines.append(f"Die Farm steht, {waiting} {'Auftrag wartet' if waiting == 1 else 'Aufträge warten'}")
    if rack:
        slots = (rack.get("slots") or {}).values()
        full = sum(1 for s in slots if s.get("status") == "done")
        lines.append(f"Im Regal: {full} {'fertiger Druck' if full == 1 else 'fertige Drucke'}, "
                     f"{rack_logic.empty_plate_count(rack)} leere Platten")
    return "\n".join(lines)


async def send_report(now_utc: datetime) -> str:
    from app.routers import autofarm
    from app.services import rack_store
    try:
        rack = rack_store.load() if rack_store.exists() else None
    except storage.BrokenFile as e:
        logger.warning(f"Morning report without rack data: {e}")
        rack = None
    items = storage.read_json(autofarm.COMPLETED_PATH, [])
    text = report_text(items if isinstance(items, list) else [], now_utc - timedelta(hours=24),
                       autofarm._farm, rack)
    await autofarm._notify(text)
    return text


# ── Takt ─────────────────────────────────────────────────────────────────────

_failed_on = ""                  # Tag, an dem die Sicherung schon scheiterte (einmal melden)


async def tick(now: datetime, now_utc: datetime) -> None:
    """Einmal je Minute. `now` ist die Ortszeit des Nutzers (naiv)."""
    global _failed_on
    conf, today = settings(), f"{now:%Y-%m-%d}"
    day = backup_due(now, conf)
    if day:
        try:
            name = await asyncio.to_thread(write_backup, day)
            _failed_on = ""
            logger.info(f"Automatic backup written: {name}")
        except Exception as e:
            if _failed_on != today:            # jede Minute neu versuchen, aber nur einmal melden
                _failed_on = today
                reason = getattr(e, "detail", None) or e
                logger.warning(f"Automatic backup failed: {reason}")
                from app.routers import autofarm
                await autofarm._notify(f"⚠ Printloom — Sicherung nicht erstellt\n{reason}")
    state = storage.read_json(STATE_PATH, {})
    state = state if isinstance(state, dict) else {}
    if report_due(now, conf, str(state.get("last_report", ""))):
        # Erst merken, dann senden: Lieber einmal kein Bericht als jede Minute einer.
        storage.write_json(STATE_PATH, {**state, "last_report": today})
        await send_report(now_utc)


async def _loop() -> None:
    from datetime import timezone
    from app.routers import autofarm
    while True:
        await asyncio.sleep(TICK_S)
        try:
            await tick(autofarm._now_in_tz(autofarm._user_tz()), datetime.now(timezone.utc))
        except Exception as e:
            logger.warning(f"nightly tick failed: {type(e).__name__}: {e}")


def start() -> None:
    """Einmal beim App-Start (main.py). Idempotent."""
    global _task
    if _task is None or _task.done():
        _task = asyncio.create_task(_loop())
