"""Zugang für KI-Programme (MCP): Betriebsart und Zugangsschlüssel (seit v1.1.94).

Printloom hat keine eigene Anmeldung. Für KI-Programme gibt es trotzdem einen Schlüssel:
Sie handeln selbständig, und wer sie einrichtet, soll das bewusst tun und mit einem
Klick wieder beenden können. Vorgabe ist „aus“.

Gespeichert wird nur der Hash. Der Schlüssel selbst ist genau einmal zu sehen, beim
Erzeugen. Eine kaputte Datei heißt BrokenFile (503), nie „offen“.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
from typing import Optional

from app.paths import DB_DIR
from app.services import storage
from app.services.timestamps import now_iso

# off = kein Zugriff, read = nur lesen, control = lesen und steuern
MODES = ("off", "read", "control")
KEY_PREFIX = "plk_"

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


def public() -> dict:
    """Für die Oberfläche: nie der Schlüssel und nie sein Hash."""
    data = _load()
    m = data.get("mode")

    def text(key: str) -> str:
        v = data.get(key)
        return v if isinstance(v, str) and v.isascii() else ""
    return {"mode": m if m in MODES else "off", "has_key": bool(data.get("token_hash")),
            "key_end": text("key_end"), "created_at": text("created_at") or None}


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
    Schlüssel: So merkt ein laufender Vorgang, dass sie inzwischen entzogen wurde."""
    data = _load()
    return (data.get("token_hash") or None) if data.get("mode") == "control" else None
