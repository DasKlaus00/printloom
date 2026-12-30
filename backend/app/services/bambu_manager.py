"""Persistente MQTT-Verbindungen zu den Bambu-Druckern — EINE pro Gerät.

Warum: Bisher öffnete fast jede Aktion (jeder /status-Poll, jeder Kamera-Licht-Aufruf,
jeder Farm-Schritt) eine EIGENE kurzlebige `BambuLabMQTT().connect()/disconnect()`.
Der X1C erlaubt nur wenige gleichzeitige MQTT-Verbindungen → die Clients warfen sich
gegenseitig raus („verliert dauernd die Verbindung"), und die blockierenden connect()
(bis ~8 s) liefen alle über den gemeinsamen Default-ThreadPool → der lief voll
(„App hängt").

Dieser Manager hält je Drucker GENAU EINE langlebige Verbindung (paho Auto-Reconnect)
und einen laufend aktualisierten Status-Cache. Alle Status-Abfragen lesen den Cache
(kein Connect pro Request); alle Befehle publishen über dieselbe Verbindung. Blockierende
Arbeit läuft in einem eigenen, kleinen Pool, damit ein Verbindungs-Sturm die
Request-Verarbeitung nicht mehr aushungern kann.
"""
from __future__ import annotations
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

logger = logging.getLogger(__name__)

# Eigener, kleiner Pool NUR für blockierende MQTT-/FTP-Arbeit — getrennt vom Default-
# Executor der Requests. So kann ein Connect-Sturm die App nicht mehr blockieren.
executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="bambu")

_clients: dict = {}                 # key -> BambuLabMQTT (persistent)
_registry_lock = threading.Lock()

# Optionaler Client-Factory-Override (für lokale Tests ohne paho-Abhängigkeit).
_FACTORY = None


def _make(device):
    if _FACTORY is not None:
        return _FACTORY(device)
    from app.services.bambu_mqtt import BambuLabMQTT
    return BambuLabMQTT(device)


def _key(device):
    return (getattr(device, "id", None)
            or getattr(device, "serial_number", None)
            or getattr(device, "ip_address", None))


# Alles, was in die Verbindung eingeht. Die Seriennummer steckt im Abo-Topic: Ohne sie
# im Vergleich kam nach einer Korrektur bis zum Neustart kein Status mehr.
_LINK_FIELDS = ("ip_address", "access_code", "serial_number", "mqtt_port", "use_tls")


def _signature(device) -> tuple:
    return tuple(getattr(device, f, None) for f in _LINK_FIELDS)


def get_client(device):
    """Den persistenten Client für dieses Gerät holen (bei Bedarf anlegen, noch NICHT
    verbinden). Ändern sich die Verbindungsdaten, wird die alte Verbindung verworfen."""
    k = _key(device)
    with _registry_lock:
        c = _clients.get(k)
        if c is not None:
            # Gemerkter Stand statt c.device: Dasselbe Objekt kann inzwischen
            # geändert worden sein, dann sähe der Vergleich keinen Unterschied.
            if (getattr(c, "_signature", None) or _signature(c.device)) != _signature(device):
                try:
                    c.disconnect()
                except Exception as e:
                    logger.warning(f"Old MQTT connection not closed: {e}")
                c = None
        if c is None:
            c = _make(device)
            c._signature = _signature(device)
            _clients[k] = c
        else:
            c.device = device
        return c


# Nach einem GESCHEITERTEN Connect so lange keinen neuen Versuch starten, sondern sofort
# False (→ Cache/offline) liefern. Ohne Backoff versuchte JEDER Status-Poll bei Drucker
# aus/unerreichbar einen vollen ~6-s-Connect — seriell hinter dem Lock, auf nur 4 Workern:
# die Warteschlange wuchs schneller als sie abgearbeitet wurde, Status-Requests hingen
# minutenlang, hielten dabei DB-Sessions → der SQLite-Pool lief voll → die GANZE App hing
# („Seite lädt ewig", nur Neustart half).
_FAIL_BACKOFF_S = 20.0


def _in_backoff(c) -> bool:
    return time.monotonic() - getattr(c, "_last_fail", 0.0) < _FAIL_BACKOFF_S


def ensure(device, wait_timeout: float = 6.0) -> bool:
    """Sicherstellen, dass die dauerhafte Verbindung steht. Reused eine bestehende
    Verbindung; verbindet nur beim ersten Mal (danach hält paho sie per Auto-Reconnect).
    Nach einem Fehlschlag greift ein Backoff: Aufrufer bekommen sofort False statt
    sich hinter einem aussichtslosen Connect zu stauen."""
    c = get_client(device)
    if c.connected:
        return True
    if _in_backoff(c):
        return False
    # Bounded warten statt unbegrenzt: hängt ein Connect fest, stauen sich Aufrufer
    # hier nicht mehr endlos, sondern geben nach wait_timeout auf.
    if not c._connect_lock.acquire(timeout=max(wait_timeout, 0.1)):
        return c.connected
    try:
        if c.connected:
            return True
        if _in_backoff(c):
            return False
        if getattr(c, "_started", False):
            # paho reconnectet im Hintergrund — KEINEN zweiten Client bauen, nur kurz warten.
            deadline = time.monotonic() + min(wait_timeout, 3.0)
            while time.monotonic() < deadline and not c.connected:
                time.sleep(0.2)
            if not c.connected:
                c._last_fail = time.monotonic()
            return c.connected
        ok = c.connect(wait_timeout=wait_timeout)
        if not ok:
            c._last_fail = time.monotonic()
        return ok
    finally:
        c._connect_lock.release()


def is_connected(device) -> bool:
    c = _clients.get(_key(device))
    return bool(c and c.connected)


def last_status(device) -> Optional[dict]:
    """Letztes (gemergtes) Roh-Telegramm aus dem Cache — OHNE zu verbinden."""
    c = _clients.get(_key(device))
    return c.get_last_message() if c else None


def status_age(device) -> Optional[float]:
    """Sekunden seit dem letzten Telegramm des Druckers, None = noch keins."""
    c = _clients.get(_key(device))
    ts = getattr(c, "last_message_ts", None) if c else None
    return None if ts is None else time.monotonic() - ts


def steady(device) -> bool:
    """Zeigt der Cache den Drucker, wie er ist? Verbunden, und seit dem Verbinden kam ein
    Vollreport. Danach meldet der Drucker jede Änderung von selbst."""
    c = _clients.get(_key(device))
    return bool(c and c.connected and getattr(c, "synced", False))


def connection_no(device) -> tuple:
    """Kennung der jetzigen Verbindung. Bleibt sie gleich, war der Drucker nicht aus."""
    c = _clients.get(_key(device))
    return id(c), getattr(c, "connects", 0)


def fresh_report(device, wait_s: float = 5.0) -> bool:
    """Jetzt einen Vollreport holen und abwarten. False = keiner gekommen. Blockiert."""
    if not ensure(device):
        return False
    c, since = get_client(device), time.monotonic()
    seen = getattr(c, "full_reports", 0)
    if not c.request_status():
        return False
    while not (steady(device) and c.full_reports != seen):
        if time.monotonic() - since >= wait_s:
            return False
        time.sleep(0.1)
    return True


# Älter als das ist ein Telegramm nicht mehr „jetzt": Der Drucker gilt als nicht da.
STATUS_FRESH_S = 60.0


def is_fresh(device) -> bool:
    """Verbindung steht UND das letzte Telegramm ist höchstens STATUS_FRESH_S alt."""
    age = status_age(device)
    return is_connected(device) and age is not None and age <= STATUS_FRESH_S


def _has_ams(raw: dict) -> bool:
    return bool((((raw or {}).get("print", {}) or {}).get("ams", {}) or {}).get("ams"))


# pushall-Dedupe: die Farm-Wait-Loops fragen sonst über Stunden alle ~2 s einen
# Vollreport an. Der X1C pusht Zustandsänderungen von selbst als Deltas (der Cache
# merged sie) — das Dauerfeuer ist unnötige Last auf der einen Verbindung und
# provoziert Abbrüche. Häufigere Aufrufe sind daher no-ops (Cache ist ohnehin frisch).
_PUSHALL_MIN_INTERVAL_S = 5.0


def request_pushall(device) -> bool:
    """Vollreport anfordern (füllt AMS/Status). Nutzt die persistente Verbindung;
    höchstens alle _PUSHALL_MIN_INTERVAL_S wirklich gesendet."""
    if not ensure(device):
        return False
    c = get_client(device)
    now = time.monotonic()
    if now - getattr(c, "_pushall_ts", 0.0) < _PUSHALL_MIN_INTERVAL_S:
        return True
    c._pushall_ts = now
    return c.request_status()


def fetch_status(device, want_ams: bool = True, max_wait: float = 4.0) -> Optional[dict]:
    """Frischen Status liefern, ohne je eine zweite Verbindung zu öffnen.
    Normalfall: die persistente Verbindung hat laufend Deltas → Cache ist frisch, kein
    Warten. Nur wenn noch nichts (oder kein AMS) da oder der Cache alt ist, einmal
    pushall + kurz warten."""
    if not ensure(device):
        return last_status(device)   # evtl. veralteter Cache statt gar nichts
    c = get_client(device)
    raw = c.get_last_message()

    def _alt() -> bool:
        # Ein stiller Drucker (idle) soll nicht als „weg" gelten: erst nachfragen.
        age = status_age(device)
        return age is None or age > STATUS_FRESH_S / 2

    if raw is None or _alt() or (want_ams and not _has_ams(raw)):
        # Warte-Dedupe: liefert der Drucker dauerhaft kein AMS (z. B. keins verbaut),
        # würde sonst JEDER Poll hier max_wait Sekunden einen Worker blockieren.
        now = time.monotonic()
        if now - getattr(c, "_pushall_wait_ts", 0.0) >= 15.0:
            c._pushall_wait_ts = now
            c.request_status()
            deadline = time.monotonic() + max_wait
            while time.monotonic() < deadline:
                time.sleep(0.3)
                raw = c.get_last_message()
                if raw and not _alt() and (not want_ams or _has_ams(raw)):
                    break
    return c.get_last_message()


async def fresh_ams(device, attempts: int = 2, wait_s: float = 3.0) -> dict:
    """AMS-Block nach einem frisch angeforderten Vollreport — {} wenn nicht lesbar.

    Bis v1.1.34 stand das dreimal da, jedes Mal etwas anders (Direktdruck: 8 × 0,5 s
    warten, Farm: zweimal fest 3 s). Jetzt: Vollreport anfordern, mindestens eine
    Sekunde auf die Antwort warten, danach zurück, sobald ein AMS im Cache steht."""
    import asyncio
    loop = asyncio.get_running_loop()
    if not await loop.run_in_executor(executor, ensure, device):
        return {}
    ams: dict = {}
    for _ in range(max(1, attempts)):
        await loop.run_in_executor(executor, request_pushall, device)
        start = loop.time()
        while True:
            await asyncio.sleep(0.5)
            ams = (((last_status(device) or {}).get("print") or {}).get("ams") or {})
            waited = loop.time() - start
            if ams.get("ams") and waited >= 1.0:
                return ams
            if waited >= wait_s:
                break
    return ams


def set_chamber_light(device, on: bool = True) -> bool:
    if not ensure(device):
        return False
    return get_client(device).set_chamber_light(on)


def publish_command(device, command: dict) -> bool:
    """Beliebigen MQTT-Befehl über die persistente Verbindung publishen
    (z. B. AMS-Befehle wie ams_change_filament/unload_filament/ams_get_rfid)."""
    if not ensure(device):
        return False
    return get_client(device).publish_command(command)


def send_gcode(device, gcode: str, reconnect: bool = True) -> bool:
    """reconnect=False: nur, solange der Cache stimmt (steady). Sonst ginge eine Fahrt nach
    einem Abriss in einen Druck, der inzwischen am Display gestartet wurde."""
    if not (ensure(device) if reconnect else steady(device)):
        return False
    return get_client(device).send_gcode(gcode)


def print_command(device, cmd: str) -> bool:
    """pause / resume / stop über die persistente Verbindung."""
    if not ensure(device):
        return False
    return get_client(device)._print_cmd(cmd)


def start_print(device, remote_filename: str, use_ams: bool = True,
                ams_mapping: list = None, plate_param: str = None) -> bool:
    if not ensure(device):
        return False
    return get_client(device).start_print(remote_filename, use_ams=use_ams,
                                          ams_mapping=ams_mapping, plate_param=plate_param)


def drop(device) -> None:
    """Verbindung eines Geräts schließen und aus der Registry entfernen."""
    k = _key(device)
    with _registry_lock:
        c = _clients.pop(k, None)
    if c:
        try:
            c.disconnect()
        except Exception:
            pass
