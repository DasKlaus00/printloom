"""Wartungszähler: wie viel Arm und Drucker seit der letzten Wartung geleistet haben.

Gezählt werden Plattenfahrten des Arms (Holen, Einlegen, Auswerfen, Einlagern) und
Druckstunden. Ab wann eine Wartung fällig ist, legt der Nutzer fest: Printloom kennt keine
Herstellervorgabe für jede Anlage und erfindet keine. Ohne Wert wird nur gezählt.
"""
from __future__ import annotations

import logging
import math
import threading

from app.paths import db_path
from app.services import storage
from app.services.timestamps import now_iso

logger = logging.getLogger(__name__)

PATH = db_path("maintenance.json")
UNITS = ("moves", "hours")
ITEMS_MAX = 20
NAME_MAX = 60
EVERY_MAX = 1_000_000

_lock = threading.RLock()


def default_data() -> dict:
    return {"moves": 0, "hours": 0.0, "items": [
        {"id": 1, "name": "OTTOeject", "unit": "moves", "every": None, "at": 0, "done_at": None},
        {"id": 2, "name": "Drucker", "unit": "hours", "every": None, "at": 0, "done_at": None}]}


def _number(v, lo=0.0) -> float:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= lo else 0.0


def _load() -> dict:
    """Streng: Eine kaputte Datei wird nie durch Nullen ersetzt (storage.BrokenFile)."""
    data = storage.read_json_checked(PATH, None, expect=dict)
    return default_data() if data is None else check(data)


def check(data: dict) -> dict:
    """Inhalt prüfen und in Form bringen. BrokenFile, wenn ein Zähler keiner ist."""
    if not isinstance(data.get("items") or [], list):
        raise storage.BrokenFile(PATH, "items is not a list")
    for key in UNITS:
        if key in data and _number(data[key], -1) != data[key] or isinstance(data.get(key), bool):
            raise storage.BrokenFile(PATH, f"{key} is not a number")
    items = [i for i in data.get("items") or [] if isinstance(i, dict) and i.get("unit") in UNITS]
    return {"moves": int(_number(data.get("moves"))), "hours": _number(data.get("hours")), "items": items}


def count(moves: int = 0, hours: float = 0.0) -> list:
    """Dazuzählen → Einträge, die damit gerade fällig geworden sind. Wirft nie: Ein Zähler
    hält keine Farm an."""
    try:
        with _lock:
            data = _load()
            before = {i["id"] for i in view(data)["items"] if i["due"]}
            data["moves"] += max(0, int(moves))
            data["hours"] = round(data["hours"] + _number(hours), 3)
            storage.write_json(PATH, data)
            return [i for i in view(data)["items"] if i["due"] and i["id"] not in before]
    except Exception as e:
        logger.warning(f"Maintenance counter not updated: {type(e).__name__}: {e}")
        return []


def view(data: dict | None = None) -> dict:
    """Für die Oberfläche: je Eintrag, was seit der Wartung dazukam und was noch bleibt."""
    data = data or _load()
    items = []
    for i in data["items"]:
        used = max(0.0, data[i["unit"]] - _number(i.get("at")))
        every = _number(i.get("every"), 1) or None
        items.append({"id": i.get("id"), "name": str(i.get("name") or ""), "unit": i["unit"], "every": every,
                      "used": round(used, 1), "left": round(every - used, 1) if every else None,
                      "due": bool(every and used >= every), "done_at": i.get("done_at")})
    return {"moves": data["moves"], "hours": round(data["hours"], 1), "items": items,
            "due": sum(1 for i in items if i["due"])}


def save_items(wanted: list) -> dict:
    """Name, Einheit und Abstand der Einträge speichern. Was schon gezählt wurde, bleibt; ein
    neuer Eintrag beginnt jetzt bei null. ValueError mit einem Text für die Oberfläche."""
    if len(wanted) > ITEMS_MAX:
        raise ValueError("Höchstens {0} Einträge".format(ITEMS_MAX))
    with _lock:
        data = _load()
        old = {i.get("id"): i for i in data["items"]}
        next_id = max([k for k in old if isinstance(k, int)] + [0]) + 1
        out, seen = [], set()
        for w in wanted:
            name = str(w.get("name") or "").strip()
            every, unit = w.get("every"), w.get("unit")
            if not name or len(name) > NAME_MAX:
                raise ValueError("Name fehlt oder ist länger als {0} Zeichen".format(NAME_MAX))
            if any("\ud800" <= c <= "\udfff" for c in name):   # halbes Emoji: nicht auslieferbar
                raise ValueError("Der Name enthält ein ungültiges Zeichen")
            if unit not in UNITS:
                raise ValueError(f"{name}: unbekannte Einheit")
            if every is not None and not 1 <= _number(every) <= EVERY_MAX:
                raise ValueError("{0}: Der Abstand muss zwischen 1 und {1} liegen".format(name, EVERY_MAX))
            prev = old.get(w.get("id"))
            if prev is None or prev["unit"] != unit or w.get("id") in seen:
                prev = {"id": next_id, "at": data[unit], "done_at": None}
                next_id += 1
            seen.add(prev["id"])
            out.append({"id": prev["id"], "name": name, "unit": unit, "every": every,
                        "at": prev.get("at", 0), "done_at": prev.get("done_at")})
        data["items"] = out
        storage.write_json(PATH, data)
        return view(data)


def done(item_id: int) -> dict:
    """Gewartet: Der Eintrag beginnt wieder bei null. KeyError = gibt es nicht."""
    with _lock:
        data = _load()
        item = next((i for i in data["items"] if i.get("id") == item_id), None)
        if item is None:
            raise KeyError(item_id)
        item["at"], item["done_at"] = data[item["unit"]], now_iso()
        storage.write_json(PATH, data)
        return view(data)
