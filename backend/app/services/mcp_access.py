"""Zugang für KI-Programme (MCP): Betriebsart, Zugangsschlüssel (seit v1.1.94), Rechte (v1.1.96).

Printloom hat keine eigene Anmeldung. Für KI-Programme gibt es trotzdem einen Schlüssel:
Sie handeln selbständig, und wer sie einrichtet, soll das bewusst tun und mit einem
Klick wieder beenden können. Vorgabe ist „aus“.

Gespeichert wird nur der Hash. Der Schlüssel selbst ist genau einmal zu sehen, beim
Erzeugen. Eine kaputte Datei heißt BrokenFile (503), nie „offen“.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Optional

from fastapi import HTTPException

from app.paths import DB_DIR
from app.services import storage
from app.services.timestamps import now_iso

# off = kein Zugriff, read = nur lesen, control = lesen und steuern
MODES = ("off", "read", "control")
KEY_PREFIX = "plk_"

# Rechte je Bereich, in der Reihenfolge der Tabelle. write schließt read ein, wo es beides
# gibt. Die Betriebsart ist die Obergrenze: Bei „read“ gilt kein write.
# Texte dazu: frontend/src/services/aiRights.js (aiRights.test.js gleicht die Kennungen ab).
LEVELS = ("none", "read", "write")
AREAS = {
    "status":  ("none", "read"),
    "halt":    ("none", "write"),
    "start":   ("none", "write"),
    "print":   ("none", "write"),
    "bed":     ("none", "write"),
    "queue":   ("none", "read", "write"),
    "files":   ("none", "read", "write"),
    "upload":  ("none", "write"),
    "printer": ("none", "read"),
    "camera":  ("none", "read"),
    "rack":    ("none", "read"),
    "history": ("none", "read"),
    "log":     ("none", "read"),
}

_lock = threading.Lock()      # lesen, ändern und schreiben als ein Schritt


def access_file() -> str:
    return str(DB_DIR / "mcp_access.json")


def _load() -> dict:
    return storage.read_json_checked(access_file(), {}, expect=dict) or {}


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def mode() -> str:
    m = _load().get("mode")
    return m if m in MODES else "off"


# Nur mit ausdrücklicher Freigabe, auch ohne eingestellte Rechte: Ein Druck ohne Farm setzt
# voraus, dass jemand das Druckbett angesehen hat. Mit „bed“ darf das eine KI sein.
OPT_IN = ("print", "bed")


def _rights(data: dict) -> dict:
    # Nie eingestellt: alles, was die Betriebsart erlaubt (so war es bis v1.1.95). Einmal
    # eingestellt gilt nur noch Ausdrückliches: Ein Bereich, den ein Update neu bringt, und
    # ein unlesbarer Wert sind gesperrt.
    if "rights" not in data:
        return {a: "none" if a in OPT_IN else levels[-1] for a, levels in AREAS.items()}
    stored = data["rights"] if isinstance(data["rights"], dict) else {}
    return {a: stored.get(a) if stored.get(a) in levels else "none" for a, levels in AREAS.items()}


def rights() -> dict:
    return _rights(_load())


def allows(have: dict, area: str, level: str) -> bool:
    return LEVELS.index(have[area]) >= LEVELS.index(level)


def set_rights(changes: dict) -> dict:
    """Nur die genannten Bereiche ändern: Zwei schnelle Klicks überschreiben sich so nicht."""
    for area, level in changes.items():
        if level not in AREAS.get(area, ()):
            raise ValueError("Unbekanntes Recht")
    with _lock:
        data = _load()
        data["rights"] = {**_rights(data), **changes}
        storage.write_json(access_file(), data)
    return public()


def public() -> dict:
    """Für die Oberfläche: nie der Schlüssel und nie sein Hash."""
    data = _load()
    m = data.get("mode")

    def text(key: str) -> str:
        v = data.get(key)
        return v if isinstance(v, str) and v.isascii() else ""
    return {"mode": m if m in MODES else "off", "has_key": bool(data.get("token_hash")),
            "key_end": text("key_end"), "created_at": text("created_at") or None,
            "rights": [{"area": a, "level": level, "levels": list(AREAS[a])}
                       for a, level in _rights(data).items()]}


def set_mode(value: str) -> dict:
    if value not in MODES:
        raise ValueError("Unbekannte Betriebsart")
    with _lock:
        data = _load()
        data["mode"] = value
        storage.write_json(access_file(), data)
    return public()


def new_key() -> str:
    """Neuen Schlüssel erzeugen; der alte gilt ab sofort nicht mehr."""
    key = KEY_PREFIX + secrets.token_urlsafe(32)
    with _lock:
        data = _load()
        # Feldname mit „token“: So erkennt ihn credentials.is_secret_key als Geheimnis.
        data.update({"token_hash": _hash(key), "key_end": key[-4:], "created_at": now_iso()})
        storage.write_json(access_file(), data)
    return key


def key_ok(key: Optional[str]) -> bool:
    stored = _load().get("token_hash")
    if not key or not isinstance(stored, str) or not stored:
        return False
    return hmac.compare_digest(stored.encode("utf-8", "replace"), _hash(key).encode("ascii"))


def grant() -> Optional[str]:
    """Kennung der gültigen Freigabe zum Steuern, sonst None. Sie ändert sich mit dem
    Schlüssel und den Rechten: So merkt ein laufender Vorgang, dass sie inzwischen
    entzogen wurde."""
    data = _load()
    if data.get("mode") != "control" or not data.get("token_hash"):
        return None
    return f"{data['token_hash']} {json.dumps(_rights(data), sort_keys=True)}"


class Revoked(HTTPException):
    """Die Freigabe, unter der ein Vorgang begann, gilt nicht mehr."""


# Freigabe des laufenden KI-Vorgangs; None = kein KI-Zugriff (Oberfläche, Slicer-Plugin).
# Gilt nur innerhalb einer Anfrage: Startet die KI die Farm, erbt deren Task den Wert, der
# Farm-Lauf selbst darf check_acting deshalb nie aufrufen.
_acting: ContextVar[Optional[str]] = ContextVar("mcp_acting", default=None)


@contextmanager
def acting(granted: Optional[str]):
    token = _acting.set(granted)
    try:
        yield
    finally:
        _acting.reset(token)


def is_acting() -> bool:
    """Kommt der laufende Aufruf von einer KI?"""
    return _acting.get() is not None


def check_acting() -> None:
    """Unmittelbar vor der Wirkung aufrufen, ohne await dazwischen."""
    granted = _acting.get()
    if granted is not None and grant() != granted:
        raise Revoked(409, "AI access was changed meanwhile, nothing was changed")
