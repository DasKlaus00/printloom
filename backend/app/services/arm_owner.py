"""Nur EIN Printloom steuert den Arm (PC und Server dürfen ihn nie beide bewegen).

Wer steuert, steht am Arm selbst: in der Moonraker-Datenbank (`/server/database/item`,
Namensraum `printloom`). Nur dort sehen beide Installationen dasselbe. Ein fremder
Eintrag sperrt jede Bewegung; gewechselt wird nur bewusst („hier übernehmen“). Es gibt
keinen Verfall: Ein stiller Wechsel wäre genau der Fall, den die Sperre verhindern soll.

Bewusst ohne Zwischenspeicher: Vor jeder Bewegung wird frisch gelesen.

Ein Drucker mit Moonraker (Snapmaker U1) ist nie der Arm; die Aufrufer geben nur die
Adresse des Geräts vom Typ `klipper` hierher.
"""
from __future__ import annotations

import logging
import platform
import uuid
from dataclasses import dataclass
from typing import Optional

import httpx

from app.paths import db_path
from app.services import storage
from app.services.timestamps import now_iso

logger = logging.getLogger(__name__)

NAMESPACE, KEY = "printloom", "arm_owner"
ITEM = "/server/database/item"
# Kurz: Moonraker steht im Heimnetz und antwortet auch während einer Fahrt sofort.
TIMEOUT = httpx.Timeout(5.0, connect=3.0)

FOREIGN = "Ein anderes Printloom steuert den Arm. Hier ist nur Zusehen möglich — erst den Arm übernehmen."
UNREADABLE = "Wer den Arm steuert, ist nicht lesbar. Es fährt nichts — erst den Arm übernehmen."
NO_DATABASE = "Dieser Moonraker hat keine Datenbank — wer den Arm steuert, lässt sich dort nicht hinterlegen."

# Bewusst NICHT in Backup oder Profil: Zwei Installationen mit derselben Kennung hielten
# sich beide für den Besitzer.
ID_FILE = db_path("instance_id.json")


class ArmRefused(RuntimeError):
    """Der Arm darf von hier nicht bewegt werden. Gesendet wurde nichts."""
    status = 409


class ArmUnreachable(ArmRefused):
    """Moonraker antwortet nicht: Wer steuert, ist unbekannt, also fährt nichts."""
    status = 502


@dataclass
class Owner:
    kind: str                       # free | own | foreign | unreadable
    entry: Optional[dict] = None


_unsupported_told: set = set()
_memory_id: dict = {}


def instance_id(create: bool = True) -> Optional[str]:
    """Kennung dieser Installation. `create=False`: nur lesen (GET ohne Nebenwirkung)."""
    data = storage.read_json(ID_FILE, None)
    value = data.get("id") if isinstance(data, dict) else None
    if isinstance(value, str) and value:
        return value
    if not create:
        return _memory_id.get(ID_FILE)
    if ID_FILE not in _memory_id:
        _memory_id[ID_FILE] = uuid.uuid4().hex
    try:
        storage.write_json(ID_FILE, {"id": _memory_id[ID_FILE]})
    except Exception as e:
        # Dann gilt sie bis zum Neustart; danach ist der eigene Eintrag fremd (sichere Seite).
        logger.warning(f"Instance id not saved: {type(e).__name__}")
    return _memory_id[ID_FILE]


def instance_name() -> str:
    """Nur für die Anzeige am anderen Printloom, nie in Logs."""
    return (platform.node() or "Printloom")[:60]


async def _request(method: str, base: str, body: Optional[dict] = None) -> tuple:
    """→ (Status, Antwort als JSON oder None). Die einzige Stelle, die mit der
    Datenbank spricht."""
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            if method == "GET":
                r = await client.get(f"{base}{ITEM}", params={"namespace": NAMESPACE, "key": KEY})
            else:
                r = await client.post(f"{base}{ITEM}", json=body)
    except Exception as e:
        raise ArmUnreachable(f"Verbindung zu Moonraker fehlgeschlagen: {type(e).__name__}") from e
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, None


async def read(base: str) -> Owner:
    """Wer steuert den Arm? Liest nur."""
    status, data = await _request("GET", base)
    if status == 404:                   # kein Schlüssel oder keine Datenbank: erst das Schreiben zeigt es
        return Owner("free")
    if status != 200:
        raise ArmUnreachable(f"Moonraker: HTTP {status}")
    try:
        value = data["result"]["value"]
        owner = value["instance"]
        if not isinstance(owner, str) or not owner:
            raise ValueError("instance")
    except (KeyError, TypeError, ValueError):
        return Owner("unreadable")      # nie als frei werten
    return Owner("own" if owner == instance_id(create=False) else "foreign", value)


async def _write(base: str, value: dict) -> bool:
    """Eintrag schreiben und zur Kontrolle zurücklesen. False: Moonraker ohne Datenbank."""
    status, _data = await _request("POST", base, {"namespace": NAMESPACE, "key": KEY, "value": value})
    if status == 404:
        if base not in _unsupported_told:
            _unsupported_told.add(base)
            logger.warning("Moonraker has no database: cannot record which Printloom controls the arm")
        return False
    if status != 200:
        raise ArmUnreachable(f"Moonraker: HTTP {status}")
    back = await read(base)
    if back.kind != "own":
        raise ArmRefused(FOREIGN if back.kind == "foreign" else UNREADABLE)
    return True


def _entry(previous: Optional[dict], farm_running: bool) -> dict:
    previous = previous or {}
    return {"instance": instance_id(), "name": instance_name(),
            "since": previous.get("since") or now_iso(), "farm_running": bool(farm_running),
            "last_mover": previous.get("last_mover")}


async def require(base: str, *, claim: bool = False, moves: bool = False,
                  farm_running: bool = False) -> None:
    """Wirft ArmRefused, wenn der Arm von hier nicht bewegt werden darf.

    `claim`: Es soll wirklich bewegt werden (oder die Farm startet), dann trägt sich
    diese Installation ein. `moves`: Es folgt unmittelbar eine Fahrt; wer zuletzt
    gefahren ist, entscheidet nach einem Wechsel, ob die Buchung noch gilt."""
    owner = await read(base)
    if owner.kind == "foreign":
        raise ArmRefused(FOREIGN)
    if owner.kind == "unreadable":
        raise ArmRefused(UNREADABLE)
    if not claim:
        return
    value = _entry(owner.entry, farm_running)
    if moves:
        value["last_mover"] = value["instance"]
    if owner.kind == "free":
        await _write(base, value)
    elif (moves and owner.entry.get("last_mover") != value["instance"]) \
            or bool(owner.entry.get("farm_running")) != value["farm_running"]:
        await _write(base, value)


async def take_over(base: str, farm_running: bool = False) -> bool:
    """Bewusster Wechsel hierher. → True, wenn zuletzt eine andere Installation gefahren
    ist: Dann stimmt die eigene Buchung über Arm und Greifer nicht mehr sicher."""
    owner = await read(base)
    previous = owner.entry if isinstance(owner.entry, dict) else {}
    value = _entry({"last_mover": previous.get("last_mover")}, farm_running)
    if not await _write(base, value):
        raise ArmRefused(NO_DATABASE)
    last = previous.get("last_mover")
    # Unlesbar: Wer gefahren ist, weiß niemand.
    return owner.kind == "unreadable" or bool(last and last != value["instance"])


async def farm_ended(base: str) -> None:
    """„Farm läuft“ zurücknehmen, sonst warnt das andere Printloom grundlos."""
    try:
        owner = await read(base)
        if owner.kind == "own" and owner.entry.get("farm_running"):
            await _write(base, _entry(owner.entry, False))
    except ArmRefused as e:
        logger.warning(f"Farm flag at the arm not cleared: {type(e).__name__}")


async def status(base: str) -> dict:
    """Für die Oberfläche. Liest nur."""
    try:
        owner = await read(base)
    except ArmUnreachable:
        return {"state": "unknown", "foreign": False}
    entry = owner.entry if isinstance(owner.entry, dict) else {}
    out = {"state": owner.kind, "foreign": owner.kind in ("foreign", "unreadable")}
    if owner.kind == "foreign":
        out.update(name=str(entry.get("name") or "")[:60], since=str(entry.get("since") or "")[:40],
                   farm_running=bool(entry.get("farm_running")))
    return out
