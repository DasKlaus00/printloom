"""Farm-Einstellungen (`farm_settings.json`) — Vorgaben und Lesen.

Eigenes Modul, weil nicht nur die Farm sie braucht: der Direktdruck liest
„nur exakte Farbe", Profile und Backup schreiben sie. Bis v1.1.34 holten sich
diese Stellen Pfad und Vorgaben aus dem Farm-Router.
"""
import math
import re
from zoneinfo import ZoneInfo

from app.paths import db_path
from app.services import storage

PATH = db_path("farm_settings.json")

# Was die Farm bei welchem Fehler tut, wenn der Nutzer nichts gewählt hat. EINE
# Quelle für Farm (autofarm._estrat) und Oberfläche (GET /autofarm/settings).
ERROR_DEFAULTS = {
    "hms":             "pause",
    "print_failed":    "eject",
    # Bis v1.1.44 „skip": Der nächste Job startete, während der Drucker den alten
    # weiterdruckte (die Verbindung fehlte nur), und der Arm fuhr in den laufenden
    # Druck. Ein verlorener Kontakt heißt nicht, dass der Drucker frei ist.
    "connection_lost": "pause",
    "progress_stall":  "pause",
    "no_slot":         "pause",
    "ams_unmatched":   "pause",
    # Hängende Bewegung: Der Arm steht an unbekannter Stelle, evtl. mit Platte.
    # Einfach weiterfahren wäre die schlechteste Option.
    "move_timeout":    "pause",
    # Datei ragt in die Bahn des OTTOeject (oder ist nicht prüfbar): unbeaufsichtigt
    # nicht drucken. Bis v1.1.59 gab es nur das „!" in der Bibliothek.
    "crash_risk":      "skip",
    # Die eigene Kamera-Erkennung des Druckers (hms.CAMERA_CODES). Versuch, ab Werk aus:
    # Sie hält auch lockeres Infill für einen Fehldruck.
    "camera_warning":  "ignore",
}

# Nur hier darf „defer" (zurückstellen) gewählt werden: Beides steht fest, bevor sich
# etwas bewegt.
DEFERRABLE = ("ams_unmatched", "no_slot")

DEFAULTS = {"poll_interval": 20, "min_print_minutes": 0, "use_ams": True,
            "hms_ignore": ["0C00-0100-0001-0004"],
            # Energie & Kosten (Roadmap 3.1/3.2/3.4) — reine Zahlen, keine Geheimnisse
            "power_price_eur_kwh":   0.30,
            "machine_rate_eur_h":    0.0,
            "filament_price_eur_kg": 20.0,
            "idle_off_min":          0,    # 0 = Auto-Abschaltung aus
            # Zeitlimit EINER OTTOeject-Bewegung (s) — danach gilt sie als
            # hängend (Phase 3.3). Ein Griff über mehrere Regale darf dauern.
            "move_timeout_s":        180,
            # Watchdog (Roadmap 1.1/1.7)
            "conn_alarm":            True,  # Push bei wiederholtem Verbindungsverlust (1.1)
            "progress_stall_min":    0,     # 0 = aus; sonst Pause bei N min ohne Fortschritt (1.7)
            # Fehlerstrategie (Roadmap 1.3) — {error_key: action}; leer = Defaults
            "error_strategy":        {},
            # Wiederholungen bei FAILED vor der gewählten Aktion. Vorgabe 0: Ein
            # zweiter Versuch auf derselben Platte geht nur, solange noch nichts
            # gedruckt wurde (das prüft die Farm selbst).
            "failed_retries":        0,
            # Höchster Druck, den der Arm noch holt (end_height): Das Bett fährt danach auf
            # seine Auswurfhöhe. Höhere Drucke bleiben im Drucker, bis sie jemand herausnimmt.
            "end_z_mm":              200,
            # Zeitzone des Nutzers (IANA, z. B. "Europe/Berlin") — der Container
            # läuft i. d. R. in UTC; die Betriebszeiten müssen aber in der lokalen
            # Zeit des Nutzers ausgewertet werden. Frontend liefert sie automatisch.
            "timezone": "",
            # Betriebszeiten (Roadmap 2.5) — neue Jobs nur im Zeitfenster starten
            "operating_hours_enabled": False,
            # Pro Wochentag (Index 0=Mo … 6=So) ein eigenes Fenster.
            "operating_schedule": [
                {"enabled": True, "start": "22:00", "end": "06:00"} for _ in range(7)
            ],
            # Legacy-Felder (vor v1.0.59) — nur noch für Migration alter Configs:
            "operating_start":         "22:00",
            "operating_end":           "06:00",
            "operating_days":          [0, 1, 2, 3, 4, 5, 6],  # 0=Mo … 6=So
            # „Nur exakte Farbe" (1.4): True → es wird NICHT auf eine nur
            # ähnliche Ersatzfarbe ausgewichen. Ohne exakten Treffer pausiert
            # die Farm (manuelle AMS-Zuordnung), statt falsch zu drucken.
            "exact_color_only":        False,
            # Nach dem Druck „Tür öffnen“ und die Bettfahrt daneben gleichzeitig fahren.
            "door_bed_parallel":       False}


# Erlaubte Aktionen je Fehler: die der Einstellungs-Seite, dazu ältere, die noch in
# gespeicherten Ständen und Profilen stehen können (connection_lost „skip").
ERROR_ACTIONS = {
    "hms":             ("pause", "skip", "stop", "ignore"),
    "print_failed":    ("eject", "skip", "pause", "stop"),
    "connection_lost": ("pause", "stop", "skip"),
    "progress_stall":  ("pause", "skip", "stop"),
    "no_slot":         ("pause", "defer", "stop", "skip"),
    "ams_unmatched":   ("pause", "defer", "skip", "stop"),
    "crash_risk":      ("skip", "pause", "stop", "ignore"),
    "move_timeout":    ("pause", "skip", "stop"),
    # Nur warnen oder anhalten: Auf einen bloßen Verdacht hin wird nie abgebrochen,
    # ausgeworfen oder der nächste Job begonnen.
    "camera_warning":  ("ignore", "warn", "pause"),
}

# Zahlenfelder mit (kleinster, größter) Wert
_RANGES = {
    "poll_interval":         (1, 3600),
    "min_print_minutes":     (0, 100000),
    "idle_off_min":          (0, 100000),
    "move_timeout_s":        (30, 900),       # dieselben Grenzen wie in der Farm
    "progress_stall_min":    (0, 100000),
    "failed_retries":        (0, 20),
    "end_z_mm":              (50, 350),
    "power_price_eur_kwh":   (0, 100000),
    "machine_rate_eur_h":    (0, 100000),
    "filament_price_eur_kg": (0, 100000),
}
_HHMM = re.compile(r"([01]?\d|2[0-3]):[0-5]\d")


def _time_ok(value) -> bool:
    return isinstance(value, str) and bool(_HHMM.fullmatch(value))


def _zone_ok(value) -> bool:
    if value == "":
        return True
    try:
        ZoneInfo(value)
    except (KeyError, ValueError, TypeError, OSError):
        return False
    return True


def problems(sent: dict, current: dict) -> list:
    """Was an neuen Werten nicht stimmt (Text, leer = in Ordnung). Geprüft wird nur, was
    sich gegenüber dem gespeicherten Stand ändert: Die Oberfläche schickt Altwerte mit
    zurück, und die dürfen das Speichern nicht dauerhaft sperren."""
    out = []
    changed = {k: v for k, v in sent.items() if k not in current or current[k] != v}
    for key, (lo, hi) in _RANGES.items():
        if key in changed:
            v = changed[key]
            if (isinstance(v, bool) or not isinstance(v, (int, float))
                    or not math.isfinite(v) or not lo <= v <= hi):
                out.append(f"{key}: {v!r} liegt nicht zwischen {lo} und {hi}")
    if "error_strategy" in changed:
        old = current.get("error_strategy") if isinstance(current.get("error_strategy"), dict) else {}
        for key, action in changed["error_strategy"].items():
            if old.get(key) != action and action not in ERROR_ACTIONS.get(key, ()):
                out.append(f"Fehlerstrategie {key}: unbekannt oder hier nicht möglich ({action!r})")
    if "timezone" in changed and not _zone_ok(changed["timezone"]):
        out.append(f"Unbekannte Zeitzone {changed['timezone']!r}")
    for key in ("operating_start", "operating_end"):
        if key in changed and not _time_ok(changed[key]):
            out.append(f"{key}: Uhrzeit als HH:MM angeben ({changed[key]!r})")
    if "operating_days" in changed and not all(0 <= d <= 6 for d in changed["operating_days"]):
        out.append("operating_days: nur 0 (Montag) bis 6 (Sonntag)")
    plan = changed.get("operating_schedule")
    if plan:
        old = current.get("operating_schedule")
        old = old if isinstance(old, list) else []
        if len(plan) != 7:
            out.append(f"Betriebszeiten: 7 Wochentage erwartet, {len(plan)} erhalten")
        for i, day in enumerate(plan):
            if i < len(old) and old[i] == day:
                continue
            if not (_time_ok(day.get("start")) and _time_ok(day.get("end"))):
                out.append(f"Betriebszeiten Tag {i + 1}: Uhrzeit als HH:MM angeben")
    return out


def read() -> dict:
    """Tolerant (Direktdruck, Anzeige): kaputt → Vorgaben."""
    data = storage.read_json(PATH, None)
    return data if isinstance(data, dict) else dict(DEFAULTS)


def read_checked() -> dict:
    """Streng (vor dem Schreiben): kaputt → storage.BrokenFile."""
    return {**DEFAULTS, **storage.read_json_checked(PATH, {}, expect=dict)}
