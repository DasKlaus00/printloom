"""Fehlerklasse → was los ist, der Handgriff und die erlaubten Knöpfe.

Rein (keine Dateien, keine Geräte): Welche Lage vorliegt, gibt der Aufrufer als
`context` mit. Die Klasse setzt die Stelle, die die Farm anhält (autofarm._halt) —
sie wird nie aus dem Fehlertext geraten. Titel und Handgriff sind feste Sätze ohne
Platzhalter, damit die Oberfläche sie übersetzen kann.
"""
from __future__ import annotations

from typing import Optional

# Feste Kennungen; POST /autofarm/recovery-action nimmt nur angebotene davon an.
ACTIONS = ("resume", "confirm_gripper_empty", "confirm_bed_empty", "confirm_both_empty",
           "return_plate", "refill_magazine", "open_rack", "open_ams", "open_files",
           "open_drucker", "skip_job", "plate_clean", "swap_plate", "stop")

_RESUME_STOP = ("resume", "stop")

# Klasse → (Titel, Handgriff, Aktionen in Anzeige-Reihenfolge)
CLASSES = {
    "hms": (
        "Drucker meldet einen Fehler",
        "Die Meldung am Drucker beheben, dann fortsetzen.",
        _RESUME_STOP),
    "camera_warning": (
        "Möglicher Fehldruck",
        "Im Drucker nachsehen. Sieht der Druck gut aus, fortsetzen. Sonst die Farm stoppen: Das "
        "bricht auch den Druck ab.",
        ("open_drucker",) + _RESUME_STOP),
    "print_failed": (
        "Druck fehlgeschlagen",
        "Drucker und Platte prüfen, dann wählen: auf derselben Platte neu drucken oder die Platte "
        "tauschen. Liegen noch Reste darauf, stößt der Druckkopf dagegen.",
        ("plate_clean", "swap_plate", "confirm_bed_empty") + _RESUME_STOP),
    "eject_failed": (
        "Auswurf misslungen",
        "Die Platte von Hand aus Drucker und Greifer nehmen, dann fortsetzen.",
        ("confirm_both_empty", "confirm_gripper_empty", "confirm_bed_empty") + _RESUME_STOP),
    "connection_lost": (
        "Verbindung zum Drucker verloren",
        "Strom und Netzwerk des Druckers prüfen, dann fortsetzen.",
        ("open_drucker",) + _RESUME_STOP),
    "send_failed": (
        "Datei nicht zum Drucker übertragen",
        "Strom, Netzwerk und Speicherkarte des Druckers prüfen, dann fortsetzen: Printloom sendet "
        "erneut. Eine schon eingelegte leere Platte bleibt liegen.",
        ("open_drucker",) + _RESUME_STOP),
    "progress_stall": (
        "Kein Druckfortschritt",
        "Düse und Filament prüfen, dann fortsetzen.",
        _RESUME_STOP),
    "no_slot": (
        "Regal voll",
        "Fertige Platten aus dem Regal nehmen. Die Farm macht dann von selbst weiter.",
        ("open_rack",) + _RESUME_STOP),
    "ams_unmatched": (
        "Filament passt nicht zur Datei",
        "Passende Spule einlegen oder die Zuordnung ändern, dann fortsetzen.",
        ("open_ams", "resume", "skip_job", "stop")),
    "move_timeout": (
        "Bewegung des OTTOeject hängt",
        "OTTOeject prüfen und eine Platte von Hand abnehmen, dann fortsetzen.",
        ("confirm_both_empty", "confirm_gripper_empty", "confirm_bed_empty") + _RESUME_STOP),
    "crash_risk": (
        "Kollisionsgefahr durch die Druckdatei",
        "Datei prüfen. Fortsetzen druckt sie trotzdem.",
        ("open_files", "resume", "skip_job", "stop")),
    "gripper_unknown": (
        "Greifer-Inhalt unbekannt",
        "Am Greifer nachsehen und eine Platte abnehmen, dann bestätigen und fortsetzen.",
        ("confirm_gripper_empty", "confirm_both_empty") + _RESUME_STOP),
    "gripper_full": (
        "Im Greifer hängt eine Platte",
        "Die Platte zurücklegen lassen oder von Hand abnehmen und bestätigen.",
        ("return_plate", "confirm_gripper_empty", "confirm_both_empty") + _RESUME_STOP),
    "gripper_empty": (
        "Keine Platte im Greifer",
        "Es wird nichts eingelegt. Greifer und Drucker prüfen, Platten abnehmen, dann fortsetzen: "
        "Der Job beginnt neu.",
        ("open_drucker", "confirm_bed_empty") + _RESUME_STOP),
    "bed_unknown": (
        "Druckbett nicht als leer bekannt",
        "Die Platte aus dem Drucker nehmen, dann bestätigen und fortsetzen.",
        ("confirm_bed_empty", "confirm_both_empty", "return_plate") + _RESUME_STOP),
    "magazine_empty": (
        "Keine leeren Platten mehr",
        "Leere Platten einlegen und den Bestand im Regal eintragen, dann fortsetzen.",
        ("refill_magazine", "open_rack") + _RESUME_STOP),
    "too_tall": (
        "Druck ist zu hoch für das Regal",
        "Den Druck von Hand aus dem Drucker nehmen, dann bestätigen und fortsetzen.",
        ("confirm_bed_empty", "open_files") + _RESUME_STOP),
    "too_tall_end": (
        "Druck ist zu hoch zum Auswerfen",
        "Der Arm kann diesen Druck nicht holen, es fährt nichts. Den Druck von Hand aus dem Drucker "
        "nehmen, dann bestätigen und fortsetzen.",
        # Kein „Fortsetzen“: Solange der Druck auf dem Bett steht, hielte die Farm nur wieder an.
        ("confirm_bed_empty", "stop")),
    "bed_lost": (
        "Drucker kennt die Lage des Betts nicht",
        "Der Drucker war aus, während der Druck auf dem Bett stand. Es fährt nichts. Den Druck von Hand "
        "herausnehmen, dann bestätigen und fortsetzen.",
        ("confirm_bed_empty", "stop")),
    "door_shut": (
        "Tür des Druckers ist zu",
        "Die Tür von Hand öffnen und offen lassen, dann fortsetzen: Der Arm legt gleich eine Platte ein.",
        _RESUME_STOP),
    "file_broken": (
        "Datendatei oder Regal-Daten unlesbar",
        "Unter System → Datenspeicher und im Regal prüfen, dann fortsetzen.",
        ("open_rack",) + _RESUME_STOP),
    "printer_busy": (
        "Drucker ist nicht frei",
        "Am Drucker prüfen, ob noch ein Druck läuft oder ein Fehler ansteht, dann fortsetzen.",
        ("open_drucker", "return_plate", "confirm_gripper_empty", "confirm_bed_empty",
         "confirm_both_empty") + _RESUME_STOP),
    "print_not_started": (
        "Druckstart nicht bestätigt",
        "Am Drucker nachsehen: Ist der Druck fertig oder gescheitert, fortsetzen. Wurde nicht gedruckt, die Farm stoppen.",
        _RESUME_STOP),
    "print_lost": (
        "Druck unterbrochen",
        "Am Drucker nachsehen: Läuft der Druck weiter oder ist er abgebrochen, fortsetzen. "
        "Nach einem Abbruch geht es weiter wie bei „Druck fehlgeschlagen“ eingestellt.",
        _RESUME_STOP),
    "slot_blocked": (
        "Kein Platz am Ablagefach",
        "Das genannte Fach räumen und im Regal auf leer stellen, dann fortsetzen.",
        ("confirm_bed_empty", "open_rack") + _RESUME_STOP),
    "grip_blocked": (
        "Kein Platz für den Greifer",
        "Das genannte Fach räumen und im Regal auf leer stellen, dann fortsetzen.",
        ("open_rack",) + _RESUME_STOP),
    "grab_lift": (
        "Der Arm hebt beim Holen zu hoch an",
        "In der Kalibrierung „Platte aufnehmen“ niedriger einlernen, dann fortsetzen.",
        _RESUME_STOP),
    "all_deferred": (
        "Alle Jobs warten",
        "Passende Spule einlegen oder Fächer räumen. Die Farm prüft alle 30 Sekunden neu.",
        ("open_ams", "open_rack") + _RESUME_STOP),
    "confirmed": (
        "Bestätigt",
        "Der Stand ist eingetragen. Jetzt fortsetzen.",
        _RESUME_STOP),
    "arm_foreign": (
        "Ein anderes Printloom steuert den Arm",
        "Dort die Farm stoppen oder den Arm hier übernehmen, dann fortsetzen. Bis dahin fährt von hier nichts.",
        _RESUME_STOP),
    "arm_unchecked": (
        "Ein anderes Printloom hat den Arm bewegt",
        "Greifer, Druckbett und Regal ansehen und oben bestätigen, dann fortsetzen.",
        ("open_rack",) + _RESUME_STOP),
    "arm_unreachable": (
        "Moonraker-Datenbank antwortet nicht",
        "OTTOeject und Netzwerk prüfen, dann fortsetzen. Ohne die Datenbank ist unbekannt, wer den Arm steuert.",
        _RESUME_STOP),
    "arm_busy": (
        "OTTOeject ist belegt",
        "Warten, bis der Arm steht und nichts anderes ihn bewegt, dann fortsetzen.",
        _RESUME_STOP),
    "arm_accel": (
        "Beschleunigung des OTTOeject noch erhöht",
        "OTTOeject und Netzwerk prüfen, dann fortsetzen.",
        _RESUME_STOP),
    "arm_accel_broken": (
        "Beschleunigung des OTTOeject noch erhöht",
        "Notaus auslösen, dann „Betrieb fortsetzen“ und die Farm neu starten.",
        _RESUME_STOP),
    "internal_error": (
        "Unerwarteter Fehler in der Farm",
        "Arm, Drucker und Regal prüfen, dann die Farm neu starten.",
        ()),
}

# Klassen, bei denen der Handgriff nichts mit Platte, Arm oder Druckbild zu tun hat. Überall
# sonst ist „Fortsetzen“ die Bestätigung, dass jemand nachgesehen hat (die Farm bucht danach
# z. B. den Greifer leer): Das darf nur ein Mensch. Neue Klassen gelten als gesperrt.
NO_LOOK = frozenset({"no_slot", "ams_unmatched", "all_deferred", "magazine_empty"})

# Wenn der Greifer eine leere Platte hält, die der Arm nicht zurücklegen darf.
NOTE_MAGAZINE = ("Der Arm legt nicht auf den Magazin-Stapel zurück: Die leere Platte von Hand vom "
                 "Greifer nehmen, auf den Stapel legen, den Bestand im Regal eintragen und bestätigen.")
NOTE_MANUAL = ("Zurücklegen ist hier nicht möglich: Die leere Platte von Hand vom Greifer nehmen, "
               "ins Regal legen und dort als leere Platte markieren, dann bestätigen.")

# Nimmt jemand den Druck von Hand heraus, entfällt der Teil des Zyklus, der die Tür öffnet.
NOTE_DOOR_OPEN = "Nimmst du den Druck heraus, die Tür des Druckers offen lassen: Der Arm legt dort die nächste Platte ein."
NOTE_DOOR_CLOSE = "Nimmst du den Druck heraus, die Tür des Druckers wieder schließen: Der Arm öffnet sie selbst."
# Kein Platz am Fach, der Druck liegt noch im Drucker: der zweite Ausweg, nur mit dem Knopf.
SLOT_BLOCKED_TAKE = ("Das genannte Fach räumen und im Regal auf leer stellen, dann fortsetzen. "
                     "Oder den Druck herausnehmen und bestätigen.")

BY_HAND = frozenset({"too_tall_end", "bed_lost", "print_failed", "slot_blocked"})

_MOVES = ("confirm_gripper_empty", "confirm_bed_empty", "confirm_both_empty", "return_plate")


def after_confirm(cls: Optional[str], holding: str, bed: str) -> Optional[str]:
    """Ist der Handgriff bestätigt, darf die Karte ihn nicht weiter verlangen."""
    if cls in ("gripper_unknown", "gripper_full") and holding == "none":
        return "confirmed"
    if cls in ("bed_unknown", "too_tall", "too_tall_end", "bed_lost", "print_failed", "slot_blocked") \
            and bed == "empty":
        return "confirmed"
    return cls


def help_for(cls: Optional[str], context: Optional[dict] = None) -> Optional[dict]:
    """→ {class, title, fix, note, actions} oder None ohne bekannte Klasse.

    context: running, paused, holding, bed, can_return, note, returning, door_note, choose_plate (nach
    einem Fehldruck muss jemand über die Platte entscheiden), can_swap. Fehlende
    Angaben gelten als „nicht erfüllt": Dann gibt es den Knopf nicht."""
    entry = CLASSES.get(cls or "")
    if not entry:
        return None
    title, fix, actions = entry
    ctx = context or {}
    running, paused = bool(ctx.get("running")), bool(ctx.get("paused"))
    holding, bed = ctx.get("holding"), ctx.get("bed")
    gripper = holding not in (None, "", "none")
    plate_on_bed = bed not in (None, "", "empty")
    out = []
    for a in actions:
        if ctx.get("returning") and a != "stop":
            continue                                   # der Arm fährt gerade
        if a in ("resume", "skip_job") and not (running and paused):
            continue
        if a == "resume" and ctx.get("choose_plate"):
            continue                                   # erst wählen, was mit der Platte ist
        if a in ("plate_clean", "swap_plate") and not (running and paused and ctx.get("choose_plate")):
            continue
        if a == "swap_plate" and not ctx.get("can_swap"):
            continue
        if a == "stop" and not running:
            continue
        if a in _MOVES and running and not paused:
            continue                                   # die Farm kann gerade fahren
        if a == "confirm_gripper_empty" and not gripper:
            continue
        if a == "confirm_bed_empty" and not plate_on_bed:
            continue
        # Kein Platz am Fach: „Druck ist heraus“ nur, solange er wirklich im Drucker liegt.
        if a == "confirm_bed_empty" and cls == "slot_blocked" \
                and (bed not in ("printing", "printed") or holding not in (None, "", "none")):
            continue
        if a == "confirm_both_empty" and not (gripper and plate_on_bed):
            continue
        if a == "return_plate" and not ctx.get("can_return"):
            continue
        # Überspringen nur, wenn nirgends eine Platte liegt.
        if a == "skip_job" and (holding != "none" or bed != "empty"):
            continue
        out.append(a)
    if cls == "slot_blocked" and "confirm_bed_empty" in out:
        fix = SLOT_BLOCKED_TAKE
    note = ctx.get("note") if "return_plate" in actions else None
    if ctx.get("door_note") and "confirm_bed_empty" in out:
        note = ctx["door_note"]
    return {"class": cls, "title": title, "fix": fix, "note": note, "actions": out}
