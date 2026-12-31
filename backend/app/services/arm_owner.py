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

import asyncio
import logging
import os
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
# Kurz: Moonraker steht im Heimnetz und antwortet auch während einer Fahrt sofort. Gelesen wird
# höchstens READ_TRIES-mal, zusammen wenige Sekunden.
TIMEOUT = httpx.Timeout(2.0)
READ_TRIES, READ_PAUSE_S = 3, 0.3

FOREIGN = "Ein anderes Printloom steuert den Arm. Hier ist nur Zusehen möglich — erst den Arm übernehmen."
UNREADABLE = "Wer den Arm steuert, ist nicht lesbar. Es fährt nichts — erst den Arm übernehmen."
NO_ANSWER = "Die Moonraker-Datenbank antwortet nicht: Wer den Arm steuert, ist unbekannt. Es fährt nichts."
UNCHECKED = "Ein anderes Printloom hat den Arm bewegt. Greifer, Druckbett und Regal ansehen und bestätigen — bis dahin fährt von hier nichts."
BAD_ID = "Die Kennung dieser Installation ist nicht lesbar. Die Datei instance_id.json im Datenordner prüfen oder löschen."
NO_DATABASE = "Dieser Moonraker hat keine Datenbank — wer den Arm steuert, lässt sich dort nicht hinterlegen."

# Je Programmstart neu: Zwei Installationen mit derselben Kennung (kopierter Datenordner, geklonte
# VM) unterscheidet nur das. Grenze: Eine Kopie, die in diesem Programmlauf noch nie geschrieben
# hat, hält den Eintrag für ihren eigenen (sonst sperrte jeder normale Neustart die Anlage).
SESSION = uuid.uuid4().hex
UNKNOWN_MOVER = "unknown"

# Bewusst NICHT in Backup oder Profil: Zwei Installationen mit derselben Kennung hielten
# sich beide für den Besitzer.
ID_FILE = db_path("instance_id.json")


class ArmRefused(RuntimeError):
    """Der Arm darf von hier nicht bewegt werden. Gesendet wurde nichts."""
    status = 409


class ArmUnreachable(ArmRefused):
    """Moonraker antwortet nicht: Wer steuert, ist unbekannt, also fährt nichts."""
    status = 502


class ArmOffline(ArmUnreachable):
    """Gar keine Verbindung: Der OTTOeject ist aus. Ein Fehler oder Zeitlimit zählt nicht dazu,
    dann läuft er womöglich und gehört einem anderen."""


class ArmUnchecked(ArmRefused):
    """Der Arm gehört wieder hierher, aber zuletzt fuhr ein anderer: erst nachsehen."""


@dataclass
class Owner:
    kind: str                       # free | own | foreign | unreadable
    entry: Optional[dict] = None


_unsupported_told: set = set()
_down: set = set()              # nicht erreichbar, schon gemeldet
_memory_id: dict = {}
_written: set = set()           # Arme, an denen DIESER Programmlauf schon geschrieben hat


def instance_id(create: bool = True) -> Optional[str]:
    """Kennung dieser Installation, nach dem ersten Lesen im Speicher. `create=False`: nichts
    anlegen (GET ohne Nebenwirkung). Eine vorhandene, unlesbare Datei wird nie ersetzt."""
    if ID_FILE in _memory_id:
        return _memory_id[ID_FILE]
    if os.path.exists(ID_FILE):
        try:
            data = storage.read_json_checked(ID_FILE, None)
            value = data.get("id")
            if not isinstance(value, str) or not value:
                raise ValueError("id")
        except Exception as e:
            logger.warning(f"Instance id not readable: {type(e).__name__}")
            raise ArmRefused(BAD_ID) from e
        _memory_id[ID_FILE] = value
        return value
    if not create:
        return None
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
        if base not in _down:       # nur beim Wechsel melden, sonst läuft das Log voll
            _down.add(base)
            logger.warning(f"Moonraker database not reachable: {type(e).__name__}")
        offline = isinstance(e, (httpx.ConnectError, httpx.ConnectTimeout))
        raise (ArmOffline if offline else ArmUnreachable)(NO_ANSWER) from e
    if base in _down:
        _down.discard(base)
        logger.info("Moonraker database answers again")
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, None


async def _get(base: str) -> tuple:
    """Lesen mit kurzer Wiederholung: Ein einzelner Aussetzer soll nichts anhalten."""
    for attempt in range(1, READ_TRIES + 1):
        try:
            status, data = await _request("GET", base)
            if status in (200, 404):
                return status, data
            logger.warning(f"Moonraker database answers HTTP {status}")
        except ArmUnreachable:
            if attempt == READ_TRIES:
                raise
        if attempt < READ_TRIES:
            await asyncio.sleep(READ_PAUSE_S)
    raise ArmUnreachable(NO_ANSWER)


def _cloned(entry: dict) -> bool:
    """Eigene Kennung, aber ein fremder Programmlauf, obwohl dieser hier schon geschrieben
    hat: eine zweite Installation mit derselben Kennung. Nach einem Neustart hat dieser
    Lauf noch nichts geschrieben, dann ist der Eintrag der eigene."""
    return entry.get("session") != SESSION


async def read(base: str) -> Owner:
    """Wer steuert den Arm? Liest nur."""
    status, data = await _get(base)
    if status == 404:                   # kein Schlüssel oder keine Datenbank: erst das Schreiben zeigt es
        return Owner("free")
    try:
        value = data["result"]["value"]
        owner = value["instance"]
        if not isinstance(owner, str) or not owner:
            raise ValueError("instance")
    except (KeyError, TypeError, ValueError):
        return Owner("unreadable")      # nie als frei werten
    own = owner == instance_id(create=False) and not (base in _written and _cloned(value))
    return Owner("own" if own else "foreign", value)


def stale(owner: Owner) -> bool:
    """Eigener Arm, aber zuletzt fuhr ein anderer. Steht am Arm, übersteht also Stopp,
    Neustart und ein gescheitertes Zurücklesen beim Übernehmen."""
    if owner.kind != "own":
        return False
    return owner.entry.get("last_mover") not in (None, owner.entry.get("instance"))


async def _write(base: str, value: dict) -> bool:
    """Eintrag schreiben und zur Kontrolle zurücklesen. False: Moonraker ohne Datenbank."""
    status, _data = await _request("POST", base, {"namespace": NAMESPACE, "key": KEY, "value": value})
    if status == 404:
        if base not in _unsupported_told:
            _unsupported_told.add(base)
            logger.warning("Moonraker has no database: cannot record which Printloom controls the arm")
        return False
    if status != 200:
        logger.warning(f"Moonraker database answers HTTP {status} on write")
        raise ArmUnreachable(NO_ANSWER)
    _written.add(base)
    back = await read(base)
    if back.kind != "own":
        raise ArmRefused(FOREIGN if back.kind == "foreign" else UNREADABLE)
    return True


def _entry(previous: Optional[dict], farm_running: bool) -> dict:
    previous = previous or {}
    return {"instance": instance_id(), "session": SESSION, "name": instance_name(),
            "since": previous.get("since") or now_iso(), "farm_running": bool(farm_running),
            "last_mover": previous.get("last_mover")}


def _check(owner: Owner) -> None:
    if owner.kind == "foreign":
        raise ArmRefused(FOREIGN)
    if owner.kind == "unreadable":
        raise ArmRefused(UNREADABLE)


async def require(base: str, *, claim: bool = False, moves: bool = False,
                  farm_running: bool = False) -> None:
    """Wirft ArmRefused, wenn der Arm von hier nicht bewegt werden darf.

    `claim`: Es soll wirklich bewegt werden (oder die Farm startet), dann trägt sich
    diese Installation ein. `moves`: Es folgt unmittelbar eine Fahrt; wer zuletzt
    gefahren ist, entscheidet nach einem Wechsel, ob die Buchung noch gilt."""
    owner = await read(base)
    _check(owner)
    if stale(owner):
        raise ArmUnchecked(UNCHECKED)
    if not claim:
        return
    value = _entry(owner.entry, farm_running)
    if moves:
        value["last_mover"] = value["instance"]
    if owner.kind == "free":
        # Moonraker schreibt nicht atomar: Zwei erste Einträge zugleich fängt das Zurücklesen nur
        # ab, wenn das fremde Schreiben davor liegt.
        await _write(base, value)
        return
    if all(owner.entry.get(k) == value[k] for k in ("session", "farm_running", "last_mover")):
        return
    try:
        await _write(base, value)
    except ArmUnreachable:
        # Gelesen ist: Der Arm gehört hierher. Nur das Auffrischen ging nicht.
        logger.warning("Arm owner entry not updated, moving on the entry read just before")


async def take_over(base: str, farm_running: bool = False) -> bool:
    """Bewusster Wechsel hierher. → True, wenn zuletzt eine andere Installation gefahren
    ist: Dann stimmt die eigene Buchung über Arm, Bett und Regal nicht mehr sicher."""
    owner = await read(base)
    previous = owner.entry if isinstance(owner.entry, dict) else {}
    me = instance_id()
    last = previous.get("last_mover")
    # Unlesbar, oder die Kopie mit derselben Kennung war dran: Wer gefahren ist, weiß niemand.
    if owner.kind == "unreadable" or (owner.kind == "foreign" and previous.get("instance") == me):
        last = UNKNOWN_MOVER
    value = _entry({"last_mover": last}, farm_running)
    if not await _write(base, value):
        raise ArmRefused(NO_DATABASE)
    return bool(last and last != me)


async def confirm(base: str, farm_running: bool = False) -> None:
    """Ein Mensch hat Greifer, Bett und Regal angesehen: Die eigene Buchung gilt wieder."""
    owner = await read(base)
    _check(owner)
    if owner.kind == "own":
        value = _entry(owner.entry, farm_running)
        value["last_mover"] = value["instance"]
        await _write(base, value)


async def farm_ended(base: str, still_stopped=lambda: True) -> None:
    """„Farm läuft“ zurücknehmen, sonst warnt das andere Printloom grundlos."""
    try:
        owner = await read(base)
        if owner.kind == "own" and owner.entry.get("farm_running") and still_stopped():
            await _write(base, _entry(owner.entry, False))
    except ArmRefused as e:
        logger.warning(f"Farm flag at the arm not cleared: {type(e).__name__}")


async def status(base: str) -> dict:
    """Für die Oberfläche. Liest nur."""
    try:
        owner = await read(base)
    except ArmUnreachable:
        return {"state": "unknown", "foreign": False, "check": False}
    except ArmRefused:                  # eigene Kennung unlesbar
        return {"state": "unreadable", "foreign": True, "check": False}
    entry = owner.entry if isinstance(owner.entry, dict) else {}
    out = {"state": owner.kind, "foreign": owner.kind in ("foreign", "unreadable"), "check": stale(owner)}
    if owner.kind == "foreign":
        out.update(name=str(entry.get("name") or "")[:60], since=str(entry.get("since") or "")[:40],
                   farm_running=bool(entry.get("farm_running")))
    return out
