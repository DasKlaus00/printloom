"""Profile — Sequenzen, Regal-Aufbau und Farm-Einstellungen als ein teilbares
JSON-Objekt (``om4d-profile/1``), und so ein Objekt wieder einspielen.

Sicherheit: Ein Import führt NIE G-code aus. Er schreibt nur dieselben
Konfig-Dateien, die die App ohnehin benutzt — nach Prüfung:
  * sequences   — nur Schritt-Arten, die der Ablauf kennt (sequence_steps), nur
                  bekannte Felder; ausgeführt wird erst, wenn der Nutzer die Farm
                  startet (und sich die Schritte vorher ansehen kann).
  * rack_config — nur Aufbau-Werte, geklemmt (dieselbe Funktion wie die
                  Regalverwaltung), nie die Belegung der Fächer.
  * settings    — über das Farm-Schema geprüft und mit den vorhandenen
                  Einstellungen ZUSAMMENGEFÜHRT.

Bewusst NICHT im Profil: die Positionen aus dem Drucker-Tab. Sie hängen davon ab,
wo Schiene, Regale und Drucker genau stehen — fremde Werte würden den Arm an die
falsche Stelle fahren. Die stehen im Backup. Ältere Profile enthalten noch eine
„Kalibrierung" (`macro_config`, Werte alter Geräte-Makros); seit dem Drucker-Tab
bewirkte sie nichts mehr und wird beim Import übergangen.
"""
import copy
import re
from typing import Optional

from app.services import (farm_settings, geometry_store, ottoeject_motion, rack_logic,
                          rack_store, storage)
from app.services.sequence_steps import sanitize_step as _sanitize_step

SCHEMA = "om4d-profile/1"

DOOR_BED_OFF = "„Bett senken, während die Tür aufgeht“ ist ausgeschaltet — in der Konfiguration einschalten"

# Regal-AUFBAU (nicht die Belegung). magazine_slot sagt, ob es überhaupt ein Magazin
# gibt — fehlte bis v1.1.34, ein Profil ließ also offen, wie gegriffen wird.
_RACK_CONFIG_KEYS = ("num_racks", "slots_per_rack", "slot_height_mm", "slot_tolerance_mm",
                     "slot_stacked_pct", "stack_rack", "stack_slot", "magazine_slot",
                     "magazine_defaults", "max_plates", "height_margin_pct",
                     # Bauart: fehlte bis v1.1.93. Ein Profil vom Standard-Regal setzte ein
                     # Kompakt-Regal auf 50 mm je Fach, und die Farm plante für einen
                     # 40-mm-Druck ein Fach statt drei.
                     "rack_type", "compact_clearance_mm", "compact_top_open", "compact_top_limit_mm",
                     "compact_plates_start",
                     "rack_overrides")

# Darunter kann es kein Standard-Regal sein: Dessen Halter allein sind 30 mm hoch
# (ottoeject_motion.SLOT_Z_EXTRA). Nur zum Einordnen von Profilen ohne Bauart.
_COMPACT_MAX_SLOT_HEIGHT = 30


def _seq_path() -> str:
    from app.routers import autofarm
    return autofarm.SEQ_PATH


def _schema_version() -> str:
    from app.routers import autofarm
    return autofarm.SEQ_SCHEMA_VERSION


# ── Aktuellen Stand lesen ───────────────────────────────────────────────────

def _current_sequences() -> dict:
    # Streng: Ein Profil aus einer kaputten Datei trüge leere Werte auf andere Anlagen.
    data = storage.read_json_checked(_seq_path(), {}, expect=dict)
    return {"seq_new": data.get("seq_new", []), "seq_next": data.get("seq_next", [])}


def _current_rack_config() -> dict:
    data = rack_store.load()
    out = {k: data[k] for k in _RACK_CONFIG_KEYS if k in data}
    # Immer nennen: Ein nie umgestelltes Standard-Regal hat das Feld nicht in der Datei.
    out["rack_type"] = data.get("rack_type") or "standard"
    return out


_SAFE_URL = re.compile(r"^https?://", re.IGNORECASE)


def clean_components(components) -> list:
    """Komponenten eines Profils: nur Objekte, ein Link nur mit http(s). Ein
    importiertes Profil mit „javascript:"-Link lief bis v1.1.62 beim Klick als Code."""
    out = []
    for c in components or []:
        if not isinstance(c, dict):
            continue
        c = dict(c)
        if c.get("url") and not _SAFE_URL.match(str(c["url"]).strip()):
            c.pop("url")
        out.append(c)
    return out


def build_profile(name: str, printer_model: str, description: str,
                  components: Optional[list]) -> dict:
    """Den aktuellen Stand als teilbares Profil."""
    return {
        "schema":        SCHEMA,
        "name":          name,
        "printer_model": printer_model,
        "description":   description,
        "components":    clean_components(components),
        "sequences":     _current_sequences(),
        "rack_config":   _current_rack_config(),
        "settings":      storage.read_json_checked(farm_settings.PATH, dict(farm_settings.DEFAULTS),
                                                   expect=dict),
    }


# ── Einspielen ──────────────────────────────────────────────────────────────

def _apply_sequences(incoming) -> bool:
    if not isinstance(incoming, dict):
        return False
    seq_new = [san for s in (incoming.get("seq_new") or []) if (san := _sanitize_step(s))]
    seq_next = [san for s in (incoming.get("seq_next") or []) if (san := _sanitize_step(s))]
    if not seq_new and not seq_next:
        return False
    storage.write_json(_seq_path(), {"seq_new": seq_new, "seq_next": seq_next,
                                     "schema_version": _schema_version()})
    return True


def _apply_settings(incoming, hints: Optional[list] = None) -> bool:
    if not isinstance(incoming, dict):
        return False
    from app.routers.autofarm import SettingsPayload
    try:
        validated = SettingsPayload(**{
            k: v for k, v in incoming.items() if k in SettingsPayload.model_fields
        }).model_dump(exclude_unset=True)
    except Exception:
        return False
    if not validated:
        return False
    # Gleichzeitiges Fahren schaltet nur ein Mensch an dieser Anlage ein, nie ein Profil.
    door_bed = bool(validated.get("door_bed_parallel"))
    if door_bed:
        validated["door_bed_parallel"] = False
    # Zusammenführen: Was das Profil nicht nennt (z. B. weil es aus einer älteren
    # Version stammt), bleibt, wie es ist — statt auf die Vorgabe zurückzufallen.
    # Streng: Eine kaputte Einstellungs-Datei nicht mit dem Profil zusammenmischen.
    current = farm_settings.read_checked()
    if farm_settings.problems(validated, current):
        return False
    current.update(validated)
    storage.write_json(farm_settings.PATH, current)
    if door_bed and hints is not None:
        hints.append(DOOR_BED_OFF)
    return True


def _looks_compact(body: dict) -> bool:
    try:
        height = float(body.get("slot_height_mm") or 0)
        return 0 < height <= _COMPACT_MAX_SLOT_HEIGHT and not int(body.get("magazine_slot") or 0)
    except (TypeError, ValueError):
        return False


def _arm_pitch(racks: int):
    """Kleinster Fachabstand (mm), den der Arm fährt. None ohne gespeicherte Geometrie:
    Dann fahren die Geräte-Makros, und ihr Abstand ist hier unbekannt."""
    raw = geometry_store.load_raw()
    if raw is None:
        return None
    g = ottoeject_motion.merge_defaults(raw)
    return min(ottoeject_motion.rack_block(g, r)["slot_gap"] for r in range(1, racks + 1)) \
        + ottoeject_motion.SLOT_Z_EXTRA


def _keep_marks(body: dict, current: dict, compact_new: bool) -> None:
    """Mit Magazin zählt der Stapel, markierte Leerplatten fielen weg. Im Assistenten ist das
    eine bewusste Umstellung; hier lägen die Platten noch da, und der Arm legte darauf ab."""
    marks = rack_logic.marked_empty_plates(current)
    if marks and not compact_new and rack_store._number(
            {"magazine_slot": 0, **body}, "magazine_slot", int) > 0:
        raise rack_store.RackShrinkConflict([f"{r}-{s}" for r, s in marks])


def _keep_top_limits(body: dict, current: dict) -> dict:
    """Nennt ein Backup für ein Kompakt-Regal keine Höhengrenze über dem obersten Fach (es ist älter
    als die Grenze), bleibt die vorhandene: Der Halter ist noch da. Eine genannte gilt, auch `null`."""
    key = "compact_top_limit_mm"
    try:
        planned = rack_store.apply_config(copy.deepcopy(current), body)
    except (TypeError, ValueError):
        return body                 # denselben Grund meldet gleich das Übernehmen
    named = body.get("rack_overrides") or {}
    keep = {}
    now = rack_store.compact_racks(current)
    for r in rack_store.compact_racks(planned):
        new = rack_logic.top_limit_value(rack_logic.rack_cfg(planned, int(r)))
        # Bisher kein Kompakt-Regal: Dann steht die Grenze höchstens noch beim gemeinsamen Wert
        # („Alle Regale gleich“ trägt dort die strengste ein).
        limit = rack_logic.top_limit_value(rack_logic.rack_cfg(current, int(r)) if r in now
                                            else {**current, "rack_overrides": {}})
        # Ohne Angabe im Backup gälte sonst der gemeinsame Wert dieser Anlage, auch ein lockerer.
        if limit is not None and key not in (named.get(r) or {}) \
                and (new is None or (new > limit and key not in body)):
            keep[r] = {**(named.get(r) or {}), key: limit}
    return {**body, "rack_overrides": {**named, **keep}} if keep else body


def rack_body(incoming: dict, current: dict, *, from_backup: bool = False) -> dict:
    """Regal-Aufbau aus Profil oder Backup als Eingabe für rack_store.apply_config (_rack_body)."""
    body = _rack_body(incoming, current, from_backup=from_backup)
    return _keep_top_limits(body, current) if from_backup and body else body


def _rack_body(incoming: dict, current: dict, *, from_backup: bool) -> dict:
    """Regal-Aufbau aus Profil oder Backup als Eingabe für rack_store.apply_config.
    ValueError, wenn er nicht sicher zum vorhandenen Regal passt.

    Ein PROFIL bringt keine Positionen mit. Deshalb wechselt es die Bauart nie, und beim
    Kompakt-Regal bleibt der eigene Fachabstand: Die Farm plante sonst mit einem anderen
    Abstand, als der Arm fährt. Ein BACKUP bringt die Geometrie mit und darf beides."""
    # Die gemessenen Maße sind Werte DIESER Anlage: aus dem eigenen Backup ja, aus einem Profil nie.
    keys = _RACK_CONFIG_KEYS + ((*rack_store.MEASURES, "compact_tops_kept") if from_backup else ())
    body = {k: incoming[k] for k in keys if incoming.get(k) is not None}
    if not body:
        return {}
    if not from_backup:
        # Die Höhengrenze über dem obersten Fach darf ein Profil setzen und verschärfen, nie lockern:
        # Was dort im Weg ist, steht an DIESER Anlage.
        limit, now = (rack_store._measure(d.get("compact_top_limit_mm"), "compact_top_limit_mm") for d in (body, current))
        if limit is not None and now is not None and limit > now:
            del body["compact_top_limit_mm"]
        # Auch eine Original-Anlage kann ein „zu“ eingetragen haben: Es gilt, sobald dort wieder ein
        # Kompakt-Regal steht.
        if ("compact_top_open" in current or current.get("rack_type") == rack_logic.COMPACT) \
                and not current.get("compact_top_open"):
            body.pop("compact_top_open", None)           # „zu“ ist die strengste Angabe
    own = current.get("rack_overrides") or {}
    if not from_backup and (own or body.get("rack_overrides")):
        if (body.get("rack_overrides") or {}) != own:
            raise ValueError("Welches Regal wie gebaut ist, ändert ein Profil nicht. "
                             "Zuerst im Setup-Assistenten einrichten.")
        # Dieselbe Anlage: Maße und Bauart bleiben, wie sie eingemessen sind.
        return {k: v for k, v in body.items() if k not in ("rack_overrides", "rack_type", "num_racks",
                                                           "slots_per_rack", "slot_height_mm", "magazine_slot")}
    if from_backup and (own or body.get("rack_overrides")):
        body.setdefault("rack_type", "standard")
        body.setdefault("rack_overrides", {})        # sonst bliebe die Anlage gemischt
        # Wo bisher kein Magazin war, hat niemand den Bestand gezählt. Belegte Regale, deren
        # Bauart wechselt, lehnt apply_config ab.
        counts = list(current.get("magazine_counts") or [])
        body["magazine_counts"] = [
            counts[r - 1] if r <= min(len(counts), rack_logic.rack_count(current))
            and rack_logic.magazine_slot_of(rack_logic.rack_cfg(current, r)) else 0
            for r in range(1, rack_store.LIMITS["num_racks"][1] + 1)]
        return body
    compact_now = rack_logic.is_compact(current)
    if not from_backup:
        if body.get("rack_type"):
            compact_new = rack_logic.is_compact(body)
        elif compact_now or "slot_height_mm" in body:
            compact_new = _looks_compact(body)       # Profil bis v1.1.93: nannte die Bauart nie
        else:
            compact_new = compact_now
        if compact_new != compact_now:
            raise ValueError(
                "Das Profil passt nicht zur Regal-Bauart dieser Anlage ("
                + ("Kompakt-Regal" if compact_now else "Standard-Regal")
                + "). Andere Bauart zuerst im Setup-Assistenten einrichten.")
        if compact_now:
            body.pop("slot_height_mm", None)
        elif "slot_height_mm" in body:
            planned = rack_store.apply_config({**current}, {
                k: body[k] for k in ("num_racks", "slot_height_mm") if k in body})
            # Nur was sich verschärft: Ein eigenes, unverändertes Profil (55 mm Fach,
            # Abstand 54,8) muss sich wieder einspielen lassen.
            height_now = current.get("slot_height_mm")
            changed = (height_now is None or planned["slot_height_mm"] > float(height_now)
                       or planned["num_racks"] != current.get("num_racks"))
            pitch = _arm_pitch(planned["num_racks"]) if changed else None
            if pitch is not None and planned["slot_height_mm"] > pitch:
                raise ValueError(
                    f"Die Fachhöhe im Profil ({planned['slot_height_mm']:g} mm) ist größer als der "
                    f"Fachabstand des Arms ({pitch:g} mm). Fachabstand zuerst im Setup-Assistenten "
                    "einstellen.")
        _keep_marks(body, current, compact_new)
        return body

    # Das Backup enthält die Regal-Datei selbst: Ohne Bauart ist es ein Standard-Regal.
    body.setdefault("rack_type", "standard")
    compact_new = rack_logic.is_compact(body)
    _keep_marks(body, current, compact_new)
    if compact_new != compact_now:
        belegt = sorted(k for k, s in (current.get("slots") or {}).items() if rack_store._slot_in_use(s))
        if belegt:
            # Andere Bauart = anderer Fachabstand und andere Zählrichtung: Dieselbe
            # Fachnummer meint danach eine andere Stelle.
            raise ValueError("Andere Regal-Bauart, aber es sind noch Fächer belegt: " + ", ".join(belegt[:8]))
        if not compact_new:
            # Der Bestand kommt nicht aus dem Backup; beim Kompakt-Regal zählte ihn niemand.
            body["magazine_counts"] = [0] * rack_store.LIMITS["num_racks"][1]
    return body


def _apply_rack_config(incoming, *, from_backup: bool = False):
    """→ True, False (nichts dabei) oder der Grund als Text."""
    if not isinstance(incoming, dict) or all(incoming.get(k) is None for k in _RACK_CONFIG_KEYS):
        return False
    try:
        with rack_store.edit() as data:
            rack_store.apply_config(data, rack_body(incoming, data, from_backup=from_backup))
    except (TypeError, ValueError) as e:
        # Grund statt nur False (u. a. RackShrinkConflict: belegte Fächer fielen weg).
        return str(e)
    return True


def apply_profile(profile: dict) -> dict:
    """Profil prüfen und einspielen. → welche Abschnitte übernommen wurden (True/False);
    unter "_errors" der Grund je Abschnitt, der abgelehnt wurde, unter "_hints", was
    bewusst ausgeschaltet blieb."""
    hints: list = []
    rack = _apply_rack_config(profile.get("rack_config"))
    out = {
        "sequences":   _apply_sequences(profile.get("sequences")),
        "rack_config": rack is True,
        "settings":    _apply_settings(profile.get("settings"), hints),
    }
    if isinstance(rack, str):
        out["_errors"] = {"rack_config": rack}
    if hints:
        out["_hints"] = hints
    return out


# ── Lokale Profil-Bibliothek (db/profiles.json) ─────────────────────────────

def _lib_path() -> str:
    from app.paths import DB_DIR
    DB_DIR.mkdir(parents=True, exist_ok=True)
    return str(DB_DIR / "profiles.json")


def list_local() -> list:
    # Streng: Speichern und Löschen schreiben diese Liste zurück.
    return storage.read_json_checked(_lib_path(), [], expect=list)


def save_local(profile: dict) -> list:
    profile = {**profile, "components": clean_components(profile.get("components"))}
    name = profile.get("name", "Unbenannt")
    lib = [p for p in list_local() if p.get("name") != name] + [profile]
    storage.write_json(_lib_path(), lib)
    return lib


def delete_local(name: str) -> list:
    lib = [p for p in list_local() if p.get("name") != name]
    storage.write_json(_lib_path(), lib)
    return lib
