"""Regal-Zustand (`rack_slots.json`) — EINE Stelle zum Lesen und Schreiben.

Was drinsteht: Regal- und Fachzahl, Fachhöhe, Magazin-Fach und -Bestand, und je
Fach der Zustand (frei / druckt / fertig / gesperrt, Objekthöhe, Leerplatten-Marke).

Warum ein eigenes Modul: Bis v1.1.34 lasen und schrieben die Regalverwaltung
(Oberfläche) und die Farm die Datei unabhängig voneinander — die Farm an acht
Stellen roh mit `open()`, ohne die Normalisierung der Regalverwaltung. Jede
Änderung war „lesen, ändern, schreiben"; liefen zwei davon gleichzeitig (der
Nutzer räumt ein Fach, während die Farm ein anderes reserviert), gewann die
zweite und die erste war verloren. Das hier serialisiert solche Änderungen über
eine Sperre (`edit()`), und alle sehen dieselbe, normalisierte Fassung.
"""
from __future__ import annotations

import copy
import logging
import math
import os
import threading
import time
from contextlib import contextmanager
from typing import Optional

from app.paths import db_path
from app.services import rack_logic, storage
from app.services.rack_logic import DEFAULT_SLOT_TOLERANCE_MM, DEFAULT_STACKED_PCT

logger = logging.getLogger(__name__)

SLOTS_PATH = db_path("rack_slots.json")

DEFAULT_NUM_RACKS = 3
DEFAULT_SLOTS_PER_RACK = 6
DEFAULT_SLOT_H = 50
DEFAULT_MAGAZINE_SLOT = 7
# Fest konfigurierte Platten pro Magazin (je Rack) — die „Sollzahl". `magazine_counts`
# ist der LIVE-Bestand (sinkt beim Drucken, steigt beim Entnehmen), `magazine_defaults`
# ist der in den Einstellungen fest gesetzte Ausgangswert, auf den ein Reset zurückgeht
# und der die Magazin-Obergrenze (Badge-Nenner + Auffüll-Deckel) bildet.
DEFAULT_MAGAZINE_DEFAULT = 4

# Reentrant: load() speichert bei einer Migration selbst — innerhalb von edit().
_lock = threading.RLock()


EMPTY = ("free", "ready", rack_logic.OFF)        # hier liegt nichts


PLATE_PRESENT = ("done", "printing", "occupied")   # hier liegt physisch eine Platte

# ── Frist nach „Entnommen“ ───────────────────────────────────────────────────
# Solange „Rückgängig“ gilt, bleibt der Eintrag des Fachs unverändert und trägt nur die Marke
# TAKEN. So sehen ALLE, die eine Fahrt planen, das Fach samt Druckhöhe weiter als belegt, ohne
# selbst danach zu fragen. War das Halten ein Versehen, ist noch nichts dorthin unterwegs.
TAKEN = "taken"
# Kennung → Ablauf (time.monotonic). Nur im Speicher: Nach einem Neustart gilt die Entnahme,
# und es gibt kein Rückgängig mehr.
HOLDS: dict = {}


def holding() -> bool:
    """Läuft noch eine Frist? Die Farm wartet sie ab, statt deswegen anzuhalten."""
    now = time.monotonic()
    return any(until > now for until in list(HOLDS.values()))


def refill_one(data: dict, slot_id: str):
    """Eine aus dem Regal genommene Platte wandert oben ins Magazin ihres Regals.
    AUFRUFEN, NACHDEM das Fach auf frei steht. Gedeckelt auf den Sollwert dieses
    Magazins minus der noch im Regal liegenden Platten — der Bestand kann nie über
    die „Ursprungszahl" steigen."""
    try:
        rack = int(str(slot_id).split("-")[0])
    except ValueError:
        rack = 1
    counts = data.get("magazine_counts") or []
    idx = rack - 1
    if not (0 <= idx < len(counts)):
        return
    defs = data.get("magazine_defaults") or []
    default = int(defs[idx]) if idx < len(defs) else DEFAULT_MAGAZINE_DEFAULT
    occupied = sum(1 for k, s in (data.get("slots") or {}).items()
                   if k.split("-")[0] == str(rack) and s.get("status") in PLATE_PRESENT)
    counts[idx] = min(max(0, default - occupied), int(counts[idx]) + 1)


def shape(data: dict, rack: int) -> list:
    """Woran die Fach-Nummern und das Magazin eines Regals hängen. Ändert sich das, meint
    dieselbe Nummer nicht mehr denselben Platz (Kompakt zählt von oben, Original von unten)."""
    view = rack_logic.rack_cfg(data, rack)
    return [int(data["num_racks"]), rack_logic.is_compact(view), rack_logic.slots_of(data, rack),
            float(rack_logic.slot_height_of(data, rack)), rack_logic.magazine_slot_of(view)]


def same_shape(data: dict, key: str, mark: dict) -> bool:
    return mark.get("shape") == shape(data, int(key.split("-")[0]))


def _finish_taken(data: dict, key: str) -> None:
    """Die vorgemerkte Entnahme buchen: Fach leer, mit Magazin die Platte gutschreiben."""
    slot = data["slots"][key]
    mark = slot.pop(TAKEN, None)
    slot.update(status="free", file_id=None, file_name=None, object_height_mm=None, note="",
                empty_plate=False)
    # Nach einem Umbau zählt niemand mehr mit: lieber eine Platte zu wenig als eine erfundene.
    if isinstance(mark, dict) and mark.get("magazine") and same_shape(data, key, mark):
        refill_one(data, key)


def _marked(data: dict) -> list:
    return [k for k, s in (data.get("slots") or {}).items() if isinstance(s, dict) and TAKEN in s]


def release_expired(data: dict) -> None:
    """Abgelaufene Fristen buchen. Die EINE Stelle, die über Ablauf entscheidet: Freigabe für
    die Farm und „zu spät für Rückgängig“ fallen so immer zusammen."""
    now = time.monotonic()
    for key in _marked(data):
        mark = data["slots"][key][TAKEN]
        token = mark.get("token") if isinstance(mark, dict) else None
        if HOLDS.get(token, now) <= now:
            _finish_taken(data, key)


def settle(data: dict, key: str) -> Optional[str]:
    """Jemand bucht dieses Fach neu: Die Entnahme gilt ab sofort, kein Rückgängig mehr.
    → Kennung der Frist. Sie endet erst nach dem Speichern (`end_hold`): Scheitert das, steht die
    Vormerkung noch in der Datei und bliebe ohne Frist kein Rückgängig mehr übrig."""
    slot = (data.get("slots") or {}).get(key)
    if isinstance(slot, dict) and TAKEN in slot:
        mark = slot[TAKEN]
        _finish_taken(data, key)
        if isinstance(mark, dict):
            return mark.get("token")
    return None


def end_hold(token: Optional[str]) -> None:
    HOLDS.pop(token, None)


def settled_copy(data: dict, key: str) -> dict:
    """Wie `settle`, aber nur zum Prüfen: eine Kopie, die Frist läuft weiter."""
    shown = copy.deepcopy(data)
    if TAKEN in (shown.get("slots") or {}).get(key, {}):
        _finish_taken(shown, key)
    return shown


def booked(data: dict) -> dict:
    """Das Regal, wie der Mensch es sieht: Entnommenes ist schon frei. Nur zum Anzeigen,
    nie für eine Fahrt und nie zum Speichern."""
    shown = copy.deepcopy(data)
    for key in _marked(shown):
        _finish_taken(shown, key)
    return shown


def forget_magazine_credit(data: dict, rack: int = None) -> None:
    """Der Magazin-Bestand wird von Hand gezählt: Die entnommene Platte ist darin schon
    enthalten, sonst zählte sie nach der Frist doppelt."""
    for key in _marked(data):
        mark = data["slots"][key][TAKEN]
        if isinstance(mark, dict) and (rack is None or key.split("-")[0] == str(rack)):
            mark["magazine"] = False


def default_slot() -> dict:
    # `empty_plate`: In diesem Fach liegt eine LEERE Druckplatte als Nachschub.
    # Nur im Aufbau OHNE Magazin („alle Fächer = Lagerfächer") relevant — dort
    # markiert der Nutzer selbst, welche Fächer bestückt sind. Das Fach zählt
    # dann als physisch belegt, obwohl der Status „free" ist.
    return {"status": "free", "file_id": None, "file_name": None,
            "object_height_mm": None, "note": "", "empty_plate": False}


def default_data(num_racks=DEFAULT_NUM_RACKS, slots_per_rack=DEFAULT_SLOTS_PER_RACK) -> dict:
    return {
        "num_racks":         num_racks,
        "slots_per_rack":    slots_per_rack,
        "slot_height_mm":    DEFAULT_SLOT_H,
        "slot_tolerance_mm": DEFAULT_SLOT_TOLERANCE_MM,
        "slot_stacked_pct":  DEFAULT_STACKED_PCT,
        "stack_rack":        1,
        "stack_slot":        DEFAULT_MAGAZINE_SLOT,
        "magazine_slot":     DEFAULT_MAGAZINE_SLOT,
        "magazine_defaults": [DEFAULT_MAGAZINE_DEFAULT] * num_racks,
        "magazine_counts":   [DEFAULT_MAGAZINE_DEFAULT] * num_racks,
        "max_plates":        4,
        "slots": {f"{r}-{s}": default_slot()
                  for r in range(1, num_racks + 1) for s in range(1, slots_per_rack + 1)},
    }


def _migrate_empty_plates(data: dict) -> bool:
    """Aufbau OHNE Magazin: aus dem alten Zähler einmalig Fach-Markierungen machen.

    Bis v1.0.162 war nur bekannt, WIE VIELE leere Platten in einem Regal liegen —
    welche Fächer das sind, wurde geraten („die untersten n"). Seit v1.0.163 steht
    es am Fach (`empty_plate`). Damit ein bestehender Aufbau nach dem Update nicht
    plötzlich „keine Platten" meldet, wird die alte Annahme einmal übernommen.
    Danach ist der Nutzer die Quelle der Wahrheit — es wird nie wieder überschrieben.
    Der Merker `empty_plates_migrated` MUSS mitgespeichert werden, sonst würden die
    Markierungen nach dem Griff der letzten Platte erneut gesetzt (Endlos-Nachschub).
    Rückgabe: True, wenn sich etwas geändert hat (Aufrufer speichert dann).
    """
    if rack_logic.is_mixed(data):
        # Hier galten die Marken von Anfang an; aus Zählern wird nichts erfunden.
        changed = not data.get("empty_plates_migrated")
        data["empty_plates_migrated"] = True
        return changed
    if rack_logic.magazine_slot_of(data) > 0:
        return False
    if data.get("empty_plates_migrated") or rack_logic.marked_empty_plates(data):
        return False
    slots = data.get("slots") or {}
    spr = int(data.get("slots_per_rack", DEFAULT_SLOTS_PER_RACK))
    for i, cnt in enumerate(data.get("magazine_counts") or []):
        try:
            cnt = max(0, min(spr, int(cnt)))
        except (TypeError, ValueError):
            continue
        for s in range(1, cnt + 1):
            slot = slots.get(f"{i + 1}-{s}")
            # Nur wirklich freie Fächer markieren — wo ein Druck liegt, liegt
            # keine leere Platte.
            if isinstance(slot, dict) and slot.get("status", "free") == "free":
                slot["empty_plate"] = True
    data["empty_plates_migrated"] = True
    return True


def _normalize(data: dict, ghosts: list = None) -> bool:
    """Fehlende Fächer/Felder ergänzen, Überzähliges kappen. → True, wenn sich etwas
    geändert hat, das gespeichert werden muss (Migrationen)."""
    changed = False
    # Altes flaches Format (rows/cols) → Mehrregal-Format.
    if "rows" in data and "num_racks" not in data:
        old_slots = data.get("slots", {})
        sp_rack = int(data.get("cols", DEFAULT_SLOTS_PER_RACK))
        data["num_racks"] = 1
        data["slots_per_rack"] = sp_rack
        data["slots"] = {f"1-{s}": old_slots.get(str(s), default_slot())
                         for s in range(1, sp_rack + 1)}
        for key in ("rows", "cols"):
            data.pop(key, None)
        changed = True

    nr = int(data.get("num_racks", DEFAULT_NUM_RACKS))
    spr = int(data.get("slots_per_rack", DEFAULT_SLOTS_PER_RACK))
    data["num_racks"], data["slots_per_rack"] = nr, spr
    data.setdefault("slot_height_mm", DEFAULT_SLOT_H)
    data.setdefault("magazine_slot", DEFAULT_MAGAZINE_SLOT)
    if "rack_overrides" in data:
        # Vor dem Fachraster: Ohne die Fachzahl je Regal fielen beim Laden belegte Fächer weg.
        # Unlesbar heißt deshalb kaputte Datei (ValueError), nie „keine Abweichung".
        _set_overrides(data, data["rack_overrides"])
    if "compact_tops_kept" in data:
        data["compact_tops_kept"] = _kept_tops(data["compact_tops_kept"])
    valid = _slot_ids(data)
    slots = data.get("slots") if isinstance(data.get("slots"), dict) else {}
    for k in valid:
        slots.setdefault(k, default_slot())
    data["slots"] = {k: v for k, v in slots.items() if k in valid}
    found = _drop_ghosts(data["slots"])
    if ghosts is not None:
        ghosts += found
    changed = changed or bool(found)
    data.setdefault("max_plates", 4)
    data.pop("magazine_count", None)  # wird berechnet, nicht gespeichert
    # Soll-Platten je Magazin. Bestehende Installationen ohne dieses Feld erben
    # `max_plates` als Ausgangswert — der Nutzer setzt seine echte Zahl danach.
    seed = int(data.get("max_plates", DEFAULT_MAGAZINE_DEFAULT)) or DEFAULT_MAGAZINE_DEFAULT
    defs = data.get("magazine_defaults")
    defs = [_count(c, seed) for c in defs] if isinstance(defs, list) else []
    data["magazine_defaults"] = (defs + [seed] * nr)[:nr]
    # Live-Bestand je Rack; bei geänderter Rack-Zahl auf die Sollwerte auffüllen.
    if not isinstance(data.get("magazine_counts"), list):
        data["magazine_counts"] = list(data["magazine_defaults"])
    else:
        # Ein ungültiger Bestand (null, Text) zählt als 0: Die Farm meldet dann
        # „Magazin leer", statt ins Leere zu greifen oder abzustürzen (bis v1.1.47
        # machte ein einziges null die ganze Regal-Datei „unlesbar").
        counts = [_count(c, 0) for c in data["magazine_counts"]]
        counts += [data["magazine_defaults"][i] for i in range(len(counts), nr)]
        data["magazine_counts"] = counts[:nr]
    no_plates_without_magazine(data)
    if _migrate_empty_plates(data):
        changed = True
    # Kein `changed`: Lesen schreibt nicht. Die Marke bleibt in der Datei, bis ohnehin
    # gespeichert wird, und wird bis dahin bei jedem Lesen gleich gebucht.
    release_expired(data)
    return changed


GHOSTS: list = []       # seit dem Start aufgeräumte Fächer, autofarm nennt sie im Farm-Log


def _drop_ghosts(slots: dict) -> list:
    """Ein freies Fach hat keinen Druck und keine Höhe. Bis v1.1.104 blieb sie beim Entsperren
    stehen und sperrte die leeren Platten darüber, obwohl das Fach leer angezeigt wurde.

    Automatisch, weil sie nichts schützt: „Frei" heißt, jemand hat das Fach freigegeben, und die
    Farm legt dort schon ab. Fehlt der Status, bleibt der Eintrag, wie er ist."""
    found = []
    for key, s in slots.items():
        if isinstance(s, dict) and s.get("status") in EMPTY and s.get("object_height_mm") is not None:
            if s["object_height_mm"]:       # 0 ist keine Höhe, nur aufräumen
                found.append(key)
            s.update(object_height_mm=None, file_id=None, file_name=None)
    return found


def _count(value, fallback: int) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        logger.warning(f"rack_slots.json: invalid plate count {value!r} — using {fallback}")
        return fallback


def load() -> dict:
    """Normalisierter Regal-Zustand. Ohne Datei: die Vorgabe. Mit kaputter Datei:
    storage.BrokenFile. Bis v1.1.47 kam dann still ein Standard-Regal zurück, und
    das nächste Speichern (jede Fach-Änderung der Farm) überschrieb die echte
    Belegung damit: Platten lagen im Regal, das Regal galt als leer."""
    with _lock:
        if not os.path.exists(SLOTS_PATH):
            return default_data()
        data = storage.read_json_checked(SLOTS_PATH, None, expect=dict)
        if not isinstance(data.get("slots", {}), (dict, type(None))):
            raise storage.BrokenFile(SLOTS_PATH, "Fächer unlesbar")       # nie still „alles frei"
        ghosts = []
        try:
            changed = _normalize(data, ghosts)
        except (TypeError, ValueError, AttributeError, OverflowError) as e:
            raise storage.BrokenFile(SLOTS_PATH, f"Aufbau unlesbar ({e})")
        kaputt = [k for k, s in data["slots"].items() if s is not None and not isinstance(s, dict)]
        if kaputt:
            raise storage.BrokenFile(SLOTS_PATH, f"Fach {kaputt[0]} unlesbar")
        if changed:
            save(data)
        if ghosts:              # erst nach dem Speichern melden: Vorher stünden sie noch in der Datei
            logger.warning(f"rack_slots.json: height left over in free slots, removed: {', '.join(ghosts)}")
            GHOSTS.extend(k for k in ghosts if k not in GHOSTS)
        return data


def save(data: dict) -> None:
    """Schreibfehler gehen an den Aufrufer: Ein still verlorenes Speichern hieße,
    die nächste Ablage geht in ein Fach, das schon belegt ist."""
    with _lock:
        storage.write_json(SLOTS_PATH, data)


def ensure_file() -> None:
    """Fehlt die Regal-Datei, einmal die Vorgabe anlegen: Dann sehen Oberfläche und
    Farm dasselbe Regal (vorher zeigte load() ein Standard-Regal, die Farm {})."""
    with _lock:
        if not os.path.exists(SLOTS_PATH):
            storage.write_json(SLOTS_PATH, default_data())


def reset_broken() -> str:
    """Kaputte Regal-Datei sichern und durch die Vorgabe ersetzen (nur auf ausdrückliche
    Anweisung, System → Datenspeicher). → Pfad der Sicherungskopie."""
    with _lock:
        backup = storage.backup_broken(SLOTS_PATH)
        storage.write_json(SLOTS_PATH, default_data())
        return backup


def exists() -> bool:
    return os.path.exists(SLOTS_PATH)


@contextmanager
def edit():
    """`with rack_store.edit() as data:` — lesen, ändern, schreiben als EIN Schritt.
    Niemand sonst kann dazwischen schreiben."""
    with _lock:
        data = load()
        yield data
        save(data)


# Grenzen der Regal-Eingaben — EINE Quelle: apply_config klemmt damit, und die
# Oberfläche bekommt sie über GET /api/rack-manager/ (limits) für ihre Formulare.
LIMITS = {
    "num_racks":         (1, 10),
    # Bis 40: Das Kompakt-Regal hat 23 Fächer, eigene Bauten auch mehr (bis v1.1.79 war bei 20 Schluss).
    "slots_per_rack":    (1, 40),
    "compact_clearance_mm": (0.0, 60.0),
    # Zwei gemessene Maße für freie Fächer zwischen Drucken (rack_logic.compact_gap_values).
    "compact_gripper_mm": (0.5, 200.0),
    "compact_headroom_mm": (0.0, 1000.0),
    # Höchster Druck im obersten Fach, wenn oben offen ist (rack_logic.compact_top_limit).
    "compact_top_limit_mm": (1.0, 1000.0),
    "slot_height_mm":    (1.0, 500.0),
    "slot_tolerance_mm": (0.0, 100.0),
    "slot_stacked_pct":  (0.0, 100.0),
    "height_margin_pct": (0.0, 100.0),
    "max_plates":        (1, 200),
    "magazine_count":    (0, 200),
}


class RackShrinkConflict(ValueError):
    """Verkleinern würde Fächer löschen, in denen etwas liegt."""

    def __init__(self, slots: list):
        super().__init__("Belegte Fächer würden wegfallen: " + ", ".join(slots))
        self.slots = slots


def _number(body: dict, key: str, cast=float):
    """Zahl aus der Eingabe, geklemmt auf LIMITS. Leer oder Text → ValueError mit
    Feldname (bis v1.1.49 ein int()-Absturz, oder aus „" wurde 0)."""
    v = body.get(key)
    if isinstance(v, str):
        v = v.strip().replace(",", ".")
    try:
        n = float(v)
        if not math.isfinite(n):
            raise ValueError(v)
        n = cast(n)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{key}: keine Zahl ({body.get(key)!r})")
    lo, hi = LIMITS.get(key, (None, None))
    if lo is not None:
        n = max(cast(lo), min(cast(hi), n))
    return n


MEASURES = ("compact_gripper_mm", "compact_headroom_mm")


# Was die Regal-Formulare schreiben. Bestand und Fächer gehören nicht dazu: Sie ändern sich
# laufend durch die Farm, ein Formular bliebe sonst nie speicherbar.
_CONFIG_KEYS = ("num_racks", "slots_per_rack", "slot_height_mm", "slot_tolerance_mm", "slot_stacked_pct",
                "height_margin_pct", "magazine_slot", "magazine_defaults", "max_plates", "stack_rack",
                "stack_slot", "rack_type", "rack_overrides", "compact_clearance_mm", "compact_top_open",
                "compact_top_limit_mm", "compact_plates_start", *MEASURES)


def config_revision(data: dict) -> str:
    """Stand der Regal-Einstellungen, für das Speichern mit If-Match."""
    return storage.etag({k: data.get(k) for k in _CONFIG_KEYS})


def _set_measure(data: dict, body: dict, key: str) -> None:
    """Ein gemessenes Maß speichern; leer löscht es (unbekannt)."""
    n = _measure(body.get(key), key)
    if n is None:
        data.pop(key, None)
    else:
        data[key] = n


def _measure(value, key: str) -> float | None:
    """Ein Maß prüfen; leer → None. Ohne Klemmen: Aus 250 mm Greiferdicke 200 zu machen, hieße
    weniger Abstand, als gemessen wurde."""
    if value in (None, ""):
        return None
    lo, hi = LIMITS[key]
    try:
        n = float(value.strip().replace(",", ".") if isinstance(value, str) else value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{key}: keine Zahl ({value!r})")
    if isinstance(value, bool) or not lo <= n <= hi:       # auch NaN
        raise ValueError(f"{key}: keine Zahl von {lo:g} bis {hi:g} ({value!r})")
    return n


def _flag(value, key: str) -> bool:
    """Ja oder Nein. bool("false") wäre Ja und hieße hier: oben ist Platz."""
    if not isinstance(value, bool):
        raise ValueError(f"{key}: weder ja noch nein ({value!r})")
    return value


def _counts(values: list, key: str) -> list:
    """Platten-Zahlen je Magazin; ein leeres oder ungültiges Feld → ValueError."""
    out = []
    for i, v in enumerate(values):
        try:
            out.append(_number({"magazine_count": v}, "magazine_count", int))
        except ValueError:
            raise ValueError(f"{key}[{i + 1}]: keine Zahl ({v!r})")
    return out


def _slot_ids(data: dict) -> set:
    return {f"{r}-{s}" for r in rack_logic.rack_numbers(data)
            for s in range(1, rack_logic.slots_of(data, r) + 1)}


def has_magazine(data: dict, rack: int) -> bool:
    return (rack_logic.magazine_slot_of(rack_logic.rack_cfg(data, rack)) > 0
            and rack_logic.holds_empty_plates(data, rack))


def no_plates_without_magazine(data: dict) -> None:
    """Verschieden gebaute Regale: Wo kein Magazin ist oder der Arm keine leeren Platten holen
    soll, zählt auch kein Stapel."""
    if rack_logic.is_mixed(data):
        data["magazine_counts"] = [
            c if has_magazine(data, i + 1) else 0
            for i, c in enumerate(data["magazine_counts"])]


def _own_shape(base: dict, raw) -> dict:
    """Bauart und Inhalt EINES Regals: geprüft, geklemmt, vollständig ausgeschrieben."""
    if not isinstance(raw, dict):
        raise ValueError(f"rack_overrides: unlesbar ({raw!r})")
    kind = str(raw.get("rack_type") or base.get("rack_type") or "standard").strip().lower()
    if kind not in ("standard", rack_logic.COMPACT):
        raise ValueError(f"rack_type: unbekannte Bauart ({raw.get('rack_type')!r})")
    content = raw.get("content") or rack_logic.CONTENT_BOTH
    if content not in rack_logic.CONTENTS:
        raise ValueError(f"content: unbekannt ({raw.get('content')!r})")
    compact = kind == rack_logic.COMPACT
    fallback = {"slots_per_rack": rack_logic.DEFAULT_COMPACT_SLOTS,
                "slot_height_mm": rack_logic.DEFAULT_COMPACT_PITCH_MM} if compact else \
        {"slots_per_rack": DEFAULT_SLOTS_PER_RACK, "slot_height_mm": DEFAULT_SLOT_H,
         "magazine_slot": DEFAULT_MAGAZINE_SLOT}
    same = rack_logic.is_compact(base) == compact
    v = {**fallback, **({k: base[k] for k in _SHAPE if k in base} if same else {}),
         **{k: raw[k] for k in _SHAPE if k in raw}}
    out = {"rack_type": kind, "content": content,
           "slots_per_rack": _number(v, "slots_per_rack", int),
           "slot_height_mm": _number(v, "slot_height_mm"),
           "magazine_slot": 0 if compact else max(0, _number(v, "magazine_slot", int))}
    if compact:
        v.setdefault("compact_clearance_mm", rack_logic.DEFAULT_COMPACT_CLEARANCE_MM)
        out["compact_clearance_mm"] = _number(v, "compact_clearance_mm")
        # Ohne Angabe zu: unbekannt ist nicht offen.
        out["compact_top_open"] = _flag(v.get("compact_top_open", False), "compact_top_open")
        # Immer nennen, auch None: Sonst erbte ein Regal ohne Grenze die der anderen.
        out["compact_top_limit_mm"] = _measure(v.get("compact_top_limit_mm"), "compact_top_limit_mm")
    elif 0 < out["magazine_slot"] <= out["slots_per_rack"]:
        raise ValueError(f"magazine_slot: Das Magazin-Fach ({out['magazine_slot']}) muss über den "
                         f"Lagerfächern liegen (> {out['slots_per_rack']}) oder 0 sein (kein Magazin)")
    return out


# Was je Regal abweichen darf. Toleranz, Stapel-Anteil und Höhenzuschlag gelten überall gleich.
_SHAPE = ("slots_per_rack", "slot_height_mm", "magazine_slot", "compact_clearance_mm", "compact_top_open",
          "compact_top_limit_mm")


def _set_overrides(data: dict, raw) -> None:
    """`rack_overrides` prüfen und nur echte Abweichungen behalten. Ohne eine verschwindet der
    Schlüssel, die Datei sieht dann aus wie bei lauter gleichen Regalen."""
    if not isinstance(raw, dict):
        raise ValueError(f"rack_overrides: unlesbar ({raw!r})")
    base = {k: v for k, v in data.items() if k != "rack_overrides"}
    shared = {"rack_type": "standard", "content": rack_logic.CONTENT_BOTH, **base}
    out, tops = {}, {}
    for r in rack_logic.rack_numbers(base):
        if raw.get(str(r)) is None:
            continue
        own = _own_shape(base, raw[str(r)])
        if own.get("compact_top_limit_mm", 0) is None and shared.get("compact_top_limit_mm") is None:
            del own["compact_top_limit_mm"]      # sonst änderte das Laden alter Stände die Datei
        diff = {k: v for k, v in own.items() if shared.get(k) != v}
        # Andere Bauart: alle Maße behalten. Sonst zöge eine spätere Änderung der gemeinsamen
        # Werte das Regal bei dem Maß mit, das heute zufällig gleich ist.
        if diff:
            out[str(r)] = own if "rack_type" in diff else diff
        if own["rack_type"] == rack_logic.COMPACT:
            tops[str(r)] = {k: v for k, v in _top_of(own).items() if k in raw[str(r)]}
    # Eine eigene Höhengrenze oder ein eigenes „zu“ bleibt stehen, auch wenn der gemeinsame Wert
    # gerade gleich ist: Sonst höbe dessen nächste Änderung sie auf, und ein hoher Druck stieße an.
    # Weicht gar nichts mehr ab, sind die Regale gleich, und es gibt nur noch den gemeinsamen Wert.
    if out:
        for r, top in tops.items():
            if top:
                out[r] = {**out.get(r, {}), **top}
    data.pop("rack_overrides", None)
    if out:
        data["rack_overrides"] = out


def _top_of(own: dict) -> dict:
    """Was über dem obersten Fach im Weg ist: Grenze und „zu“. Leer = nichts."""
    out = {}
    if own.get("compact_top_limit_mm") is not None:
        out["compact_top_limit_mm"] = own["compact_top_limit_mm"]
    if own.get("compact_top_open") is False:
        out["compact_top_open"] = False
    return out


def _kept_tops(raw) -> dict:
    """`compact_tops_kept` prüfen: Regalnummer → _top_of. Unlesbar heißt kaputte Datei (ValueError),
    nie „nichts im Weg“."""
    if raw is None:
        return {}
    numbers = {str(n) for n in range(1, LIMITS["num_racks"][1] + 1)}
    if not isinstance(raw, dict) or not all(r in numbers and isinstance(t, dict) for r, t in raw.items()):
        raise ValueError(f"compact_tops_kept: unlesbar ({raw!r})")
    return {r: _top_of({
        "compact_top_limit_mm": _measure(t.get("compact_top_limit_mm"), "compact_top_limit_mm"),
        "compact_top_open": _flag(t.get("compact_top_open", True), "compact_top_open")}) for r, t in raw.items()}


def _stricter(a: dict, b: dict) -> dict:
    """Zwei _top_of zusammen: „zu“ gewinnt, sonst die kleinere Grenze."""
    limits = [t["compact_top_limit_mm"] for t in (a, b) if "compact_top_limit_mm" in t]
    return {**a, **b, **({"compact_top_limit_mm": min(limits)} if limits else {})}


def _bring_back(data: dict, back: dict, named: dict) -> None:
    """Gemerkte Angaben (r → _top_of) zurückgekommener Regale wieder eintragen. Nur was strenger ist
    als der gemeinsame Wert; was in `named` für das Regal ausdrücklich steht, geht vor."""
    own = dict(data.get("rack_overrides") or {})
    for r, top in back.items():
        view, said, add = rack_logic.rack_cfg(data, int(r)), named.get(r) or {}, {}
        now, limit = rack_logic.top_limit_value(view), top.get("compact_top_limit_mm")
        if limit is not None and "compact_top_limit_mm" not in said and (now is None or limit < now):
            add["compact_top_limit_mm"] = limit
        if "compact_top_open" in top and "compact_top_open" not in said and rack_logic.compact_top_open(view):
            add["compact_top_open"] = False
        if add:
            own[r] = {**own.get(r, {}), **add}
    _set_overrides(data, own)


def compact_racks(data: dict) -> set:
    """Regalnummern (Text), die es gibt und die Kompakt-Regale sind."""
    return {str(r) for r in rack_logic.rack_numbers(data)
            if rack_logic.is_compact(rack_logic.rack_cfg(data, r))}


def _slot_in_use(s) -> bool:
    if not isinstance(s, dict):
        return False
    return (s.get("status", "free") not in EMPTY or bool(s.get("empty_plate"))
            or bool(s.get("object_height_mm")))


def set_magazine_count(data: dict, rack: int, count) -> list:
    """Bestand EINES Magazins setzen, die übrigen bleiben, wie sie gerade sind.
    Geprüft und geklemmt wie in apply_config. → alle Bestände."""
    nr = int(data["num_racks"])
    if not 1 <= rack <= nr:
        raise ValueError(f"Ungültiges Regal {rack} (1–{nr})")
    if rack_logic.is_mixed(data) and not has_magazine(data, rack):
        raise ValueError(f"Regal {rack} hat kein Magazin")
    if isinstance(count, bool):
        raise ValueError(f"count: keine Zahl ({count!r})")
    try:
        n = _number({"magazine_count": count}, "magazine_count", int)
    except (ValueError, OverflowError):
        raise ValueError(f"count: keine Zahl ({count!r})")
    data["magazine_counts"][rack - 1] = n
    forget_magazine_credit(data, rack)
    return data["magazine_counts"]


def apply_config(data: dict, body: dict) -> dict:
    """Regal-Einstellungen aus `body` übernehmen (geklemmt) und das Fach-Raster
    nachziehen. Dieselbe Funktion für die Regalverwaltung und den Profil-Import —
    vorher hatte der Import eine eigene, kürzere Fassung, die u. a. das Magazin-Fach
    nicht kannte: ein Profil sagte also nicht, ob es überhaupt ein Magazin gibt.

    Seit v1.1.50:
    - Verkleinern über belegte Fächer → RackShrinkConflict (bis dahin wurden sie still
      gelöscht: Die Platte lag noch im Regal, Printloom wusste nichts mehr davon).
    - Ungültige Zahl → ValueError mit Feldname.
    - Das Magazin-Fach muss über den Lagerfächern liegen (sonst wäre es Ablageziel).
    - Eine neue Sollzahl setzt den Live-Bestand NICHT zurück; das tut nur
      `reset_counts: true` (bzw. „Magazin auffüllen"). Sinkt sie darunter, wird gekappt.

    `rack_overrides` macht einzelne Regale anders (rack_logic „Verschieden gebaute Regale").
    Die übrigen Felder sind die gemeinsamen Werte."""
    was_mixed = rack_logic.is_mixed(data)
    before = {r: rack_logic.is_compact(rack_logic.rack_cfg(data, r)) for r in rack_logic.rack_numbers(data)}
    had_magazine = {r for r in rack_logic.rack_numbers(data)
                    if rack_logic.magazine_slot_of(rack_logic.rack_cfg(data, r))}
    overrides = body.get("rack_overrides", data.get("rack_overrides")) or {}
    # Fällt ein Regal weg oder wird es ein Original-Regal, merkt sich Printloom seine eigene
    # Höhengrenze. Kommt es als Kompakt-Regal zurück, gilt sie wieder (der Halter ist ja noch da).
    had_compact = compact_racks(data)
    kept = _kept_tops(data.get("compact_tops_kept"))
    for r, top in _kept_tops(body.get("compact_tops_kept")).items():       # aus einem Backup
        kept[r] = _stricter(kept.get(r, {}), top)
    kept = {**kept, **{r: top for r, own in (data.get("rack_overrides") or {}).items() if (top := _top_of(own))}}
    data.pop("rack_overrides", None)       # bis zum Schluss geht es um die gemeinsamen Werte
    if "num_racks" in body:
        data["num_racks"] = _number(body, "num_racks", int)
    if "slots_per_rack" in body:
        data["slots_per_rack"] = _number(body, "slots_per_rack", int)
    if "slot_height_mm" in body:
        data["slot_height_mm"] = _number(body, "slot_height_mm")
    if "slot_tolerance_mm" in body:
        data["slot_tolerance_mm"] = _number(body, "slot_tolerance_mm")
    if "slot_stacked_pct" in body:
        data["slot_stacked_pct"] = _number(body, "slot_stacked_pct")
    if "stack_rack" in body:
        data["stack_rack"] = max(1, _number(body, "stack_rack", int))
    if "stack_slot" in body:
        data["stack_slot"] = max(1, _number(body, "stack_slot", int))
    if "max_plates" in body:
        data["max_plates"] = _number(body, "max_plates", int)
    if "height_margin_pct" in body:
        data["height_margin_pct"] = _number(body, "height_margin_pct")
    # Bauart (seit v1.1.80): „standard" oder „compact" (dichte Halterung, kein Magazin,
    # siehe rack_logic „Kompakt-Regal"). Die EINE Quelle dafür — die Geometrie
    # übernimmt sie über ottoeject_motion.apply_rack_config.
    if "rack_type" in body:
        rt = str(body.get("rack_type") or "standard").strip().lower()
        if rt not in ("standard", rack_logic.COMPACT):
            raise ValueError(f"rack_type: unbekannte Bauart ({body.get('rack_type')!r})")
        if overrides and "rack_overrides" not in body and \
                (rt == rack_logic.COMPACT) != rack_logic.is_compact(data):
            raise ValueError("rack_type: Die Regale sind verschieden gebaut — die Bauart je Regal ändern")
        if rt == rack_logic.COMPACT and not rack_logic.is_compact(data):
            data["empty_plates_migrated"] = True     # nichts aus Magazin-Zählern erfinden
        data["rack_type"] = rt
    if rack_logic.is_compact(data):
        # Kein Magazin: Die leeren Platten liegen in den Fächern (compact_fill_order).
        # Auch wenn ein altes Formular ein Magazin-Fach mitschickt — dessen Zweig unten
        # würde sonst alle Leerplatten-Marken löschen.
        body = {k: v for k, v in body.items() if k != "magazine_slot"}
        data["magazine_slot"] = 0
        data["stack_slot"] = 1
    if "compact_clearance_mm" in body:
        data["compact_clearance_mm"] = _number(body, "compact_clearance_mm")
    if "compact_top_open" in body:
        data["compact_top_open"] = _flag(body.get("compact_top_open"), "compact_top_open")
    for key in ("compact_top_limit_mm", *MEASURES):
        if key in body:
            _set_measure(data, body, key)
    if "compact_plates_start" in body:
        # Nur für das nächste Einlegen. Vorhandene Marken bleiben: Dort liegen die Platten.
        if body["compact_plates_start"] not in (rack_logic.PLATES_TOP, rack_logic.PLATES_BOTTOM):
            raise ValueError(f"compact_plates_start: unbekannt ({body['compact_plates_start']!r})")
        data["compact_plates_start"] = body["compact_plates_start"]
    if "magazine_slot" in body:
        # 0 = KEIN Magazin (alle Fächer lagern; leere Platten werden manuell eingelegt).
        data["magazine_slot"] = max(0, _number(body, "magazine_slot", int))
        if data["magazine_slot"]:
            data["stack_slot"] = data["magazine_slot"]  # keep in sync
            # Mit Magazin gibt es keine Fach-Markierungen (der Nachschub kommt aus dem
            # Stapel) — alte Markierungen löschen, damit sie nicht als „Platte liegt
            # hier" hängen bleiben und Ablageplätze blockieren. Bei verschieden gebauten
            # Regalen nur dort, wo ein Magazin ist (weiter unten); waren sie es bisher,
            # liegen dort echte Platten, und die Prüfung unten lehnt ab.
            if not overrides and not was_mixed:
                for s in (data.get("slots") or {}).values():
                    if isinstance(s, dict):
                        s["empty_plate"] = False
                data.pop("empty_plates_migrated", None)
        else:
            # Frisch auf „alle Fächer = Lagerfächer" umgestellt: NICHTS aus dem
            # Magazin-Zähler erfinden. Der Nutzer markiert selbst, wo Platten liegen.
            data["empty_plates_migrated"] = True
    # Sollwerte je Magazin. Bis v1.1.49 setzte jede neue Sollzahl auch den Live-Bestand
    # („frisch bestückt") — wer nur die Zahl korrigierte, hatte danach einen Bestand,
    # der nicht stimmt, und der Arm griff ins leere Magazin.
    if isinstance(body.get("magazine_defaults"), list):
        data["magazine_defaults"] = _counts(body["magazine_defaults"], "magazine_defaults")
    if isinstance(body.get("magazine_counts"), list):
        data["magazine_counts"] = _counts(body["magazine_counts"], "magazine_counts")
    if body.get("reset_counts") is True:
        data["magazine_counts"] = list(data.get("magazine_defaults") or [])
    if isinstance(body.get("magazine_counts"), list) or body.get("reset_counts") is True:
        forget_magazine_credit(data)

    nr = int(data.get("num_racks", DEFAULT_NUM_RACKS))
    spr = int(data.get("slots_per_rack", DEFAULT_SLOTS_PER_RACK))
    mag = int(data.get("magazine_slot") or 0)
    if mag and mag <= spr:
        raise ValueError(f"magazine_slot: Das Magazin-Fach ({mag}) muss über den Lagerfächern "
                         f"liegen (> {spr}) oder 0 sein (kein Magazin)")
    _set_overrides(data, overrides)
    back = {r: top for r, top in kept.items() if r in compact_racks(data) - had_compact}
    if back:
        _bring_back(data, back, overrides)
    kept = {r: top for r, top in kept.items() if r not in compact_racks(data)}
    data.pop("compact_tops_kept", None)
    if kept:
        data["compact_tops_kept"] = kept
    existing = data.get("slots", {})
    valid = _slot_ids(data)
    weg = {k for k, s in existing.items() if _slot_in_use(s) and k not in valid}
    if was_mixed or overrides:
        # Andere Bauart zählt andersherum, und „kein Regal" hat keine Fächer: Was dort noch
        # eingetragen ist, läge danach im falschen oder in gar keinem Fach.
        changed = {r for r in rack_logic.rack_numbers(data)
                   if rack_logic.content_of(data, r) == rack_logic.CONTENT_NONE
                   or before.get(r, False) != rack_logic.is_compact(rack_logic.rack_cfg(data, r))}
        weg |= {k for k, s in existing.items() if _slot_in_use(s) and int(k.split("-")[0]) in changed}
        # Unter einem neuen Magazin zählt der Stapel, nicht das Fach: Die Marke fiele weg,
        # die Platte läge aber noch da, und der Arm legte darauf ab.
        with_magazine = {r for r in rack_logic.rack_numbers(data)
                         if rack_logic.magazine_slot_of(rack_logic.rack_cfg(data, r))}
        weg |= {k for k, s in existing.items()
                if isinstance(s, dict) and s.get("empty_plate") and int(k.split("-")[0]) in with_magazine}
    if weg:
        raise RackShrinkConflict(sorted(weg))
    data["slots"] = {f"{r}-{s}": existing.get(f"{r}-{s}", default_slot())
                     for r in rack_logic.rack_numbers(data)
                     for s in range(1, rack_logic.slots_of(data, r) + 1)}
    for k in rack_logic.off_slots(data):
        r = int(k.split("-")[0])
        # Umgebaut: Die Fächer zählen jetzt andersherum, „Fach 1 gesperrt" träfe das falsche.
        if r in before and before[r] != rack_logic.is_compact(rack_logic.rack_cfg(data, r)):
            data["slots"][k] = default_slot()
    if rack_logic.is_mixed(data):
        data["empty_plates_migrated"] = True
        for r in rack_logic.rack_numbers(data):
            if rack_logic.magazine_slot_of(rack_logic.rack_cfg(data, r)):
                for s in range(1, rack_logic.slots_of(data, r) + 1):
                    data["slots"][f"{r}-{s}"]["empty_plate"] = False
    elif was_mixed and mag:
        data.pop("empty_plates_migrated", None)      # wieder lauter gleiche Regale mit Magazin
    # Magazin-Arrays an die (evtl. neue) Rack-Zahl anpassen.
    defs = [max(0, int(c)) for c in data.get("magazine_defaults", [])]
    defs = (defs + [DEFAULT_MAGAZINE_DEFAULT] * nr)[:nr]
    data["magazine_defaults"] = defs
    cnts = [max(0, int(c)) for c in data.get("magazine_counts", [])]
    # Neues Magazin: 0, nicht die Sollzahl. Bis v1.1.102 galten nie eingelegte Platten als
    # vorhanden, und der Arm griff ins Leere.
    cnts = (cnts + [0] * nr)[:nr]
    if not isinstance(body.get("magazine_counts"), list) and body.get("reset_counts") is not True:
        # Auch ein alter Zähler von vor einem Umbau zählt nicht: Niemand hat nachgesehen.
        cnts = [c if r in had_magazine or not rack_logic.magazine_slot_of(rack_logic.rack_cfg(data, r)) else 0
                for r, c in enumerate(cnts, 1)]
    # Sinkt in DIESER Eingabe die Sollzahl, wird der Bestand darauf gekappt. Sonst
    # bleibt er, wie er ist — auch über der Sollzahl, wenn der Nutzer ihn so
    # eingetragen hat (ein stilles Kappen wäre wieder eine Änderung ohne Auftrag).
    if isinstance(body.get("magazine_defaults"), list) and not isinstance(body.get("magazine_counts"), list):
        cnts = [min(c, defs[i]) for i, c in enumerate(cnts)]
    data["magazine_counts"] = cnts
    no_plates_without_magazine(data)
    return data


def place_empty_plates(data: dict, count: int) -> list:
    """Kompakt-Regal: „Ich habe `count` leere Platten eingelegt." Markiert genau so
    viele Fächer in der Einlege-Reihenfolge (rack_logic.compact_fill_order) und löscht alle anderen Leerplatten-Marken.
    Fächer mit einem Druck werden übersprungen, ebenso alle, in die ein Druck von
    unten hineinragt (rack_logic.compact_covered) — dort liegt keine leere Platte.
    → markierte Fächer als ["3-1", …]. Zu viele Platten → ValueError."""
    order = rack_logic.compact_fill_order(data) if rack_logic.any_compact(data) else []
    if not order:
        raise ValueError("Leere Platten nach Reihenfolge einlegen gibt es nur beim Kompakt-Regal")
    try:
        count = int(count)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"count: keine Zahl ({count!r})")
    if count < 0:
        raise ValueError("count: darf nicht negativ sein")
    slots = data.get("slots") or {}
    for r, s in order:
        if isinstance(slots.get(f"{r}-{s}"), dict):
            slots[f"{r}-{s}"]["empty_plate"] = False
    covered = rack_logic.compact_covered(data, gap=1)
    # Erst hier: store_room liest selbst wieder Regal-nahe Module, das Regal bleibt sonst unabhängig.
    from app.services import store_room
    planned = store_room.planned(data)
    marked = []
    for r, s in order:
        if len(marked) >= count:
            break
        slot = slots.get(f"{r}-{s}")
        if not isinstance(slot, dict) or slot.get("status", "free") not in ("free", "ready") \
                or slot.get("object_height_mm") or f"{r}-{s}" in covered \
                or rack_logic.compact_below_taken(data, r, s) \
                or rack_logic.compact_grip_problem(rack_logic.rack_cfg(planned, r), r, s):
            continue
        slot["empty_plate"] = True
        marked.append(f"{r}-{s}")
    if len(marked) < count:
        unbekannt = sorted({src for src, height in covered.values() if height is None})
        hinweis = (f" (Druckhöhe unbekannt in Fach {', '.join(unbekannt)} — die Fächer darüber "
                   "bleiben frei)" if unbekannt else "")
        raise ValueError(f"Nur {len(marked)} freie Fächer für {count} leere Platten{hinweis}")
    data["empty_plates_migrated"] = True
    return marked


def update_slot(slot: str, status: str, file_name: str = None,
                object_height_mm: float = None, empty_plate: bool = None) -> bool:
    """Fach-Zustand setzen (Farm). `empty_plate` nur mitgeben, wenn sich die Marke
    „hier liegt eine leere Platte" wirklich ändert. → False, wenn es das Fach nicht
    gibt oder noch gar keine Regal-Datei existiert (dann schreibt die Farm nichts)."""
    if not exists():
        return False
    with edit() as data:
        s = data["slots"].get(str(slot))
        if s is None:
            return False
        token = settle(data, str(slot))
        s["status"] = status
        if file_name is not None:
            s["file_name"] = file_name
        if object_height_mm is not None:
            s["object_height_mm"] = object_height_mm
        if status in EMPTY:
            s.update(object_height_mm=None, file_id=None, file_name=None)
        if empty_plate is not None:
            s["empty_plate"] = bool(empty_plate)
    end_hold(token)
    return True
