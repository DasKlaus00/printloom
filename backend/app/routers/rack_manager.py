"""Regalverwaltung: Regal-Konfiguration, Fach-Zustände, Magazin-Bestand.

Gespeichert wird über app/services/rack_store.py (gemeinsam mit der Farm, unter
einer Sperre). Fach-IDs sind „Regal-Fach", z. B. "2-5".
"""
import logging
import math
import os
import secrets
import time
from contextlib import contextmanager

from typing import Annotated, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.models import UploadedFile
from app.services import forecast, plate_target, print_file, rack_logic, rack_setup, rack_store, storage, store_room
from app.services.rack_logic import DEFAULT_SLOT_TOLERANCE_MM, DEFAULT_STACKED_PCT


def _catch_up(request: Request) -> None:
    """Vor einer Handkorrektur: Buchungen der Farm nachholen, die noch nicht gespeichert
    werden konnten. Kämen sie erst danach, zählten sie doppelt."""
    if request.method == "GET":
        return
    from app.routers import autofarm
    try:
        autofarm._flush_rack()
    except Exception as e:
        raise HTTPException(507, f"Regal konnte nicht gespeichert werden ({e})")


router = APIRouter(dependencies=[Depends(_catch_up)])
logger = logging.getLogger(__name__)

STATUSES = {
    "free":     {"label": "Leer",     "color": "gray"},
    "ready":    {"label": "Bereit",   "color": "green"},
    "printing": {"label": "Druckt",   "color": "blue"},
    "done":     {"label": "Fertig",   "color": "amber"},
    "locked":   {"label": "Belegt",   "color": "red"},
    rack_logic.OFF: {"label": "Gesperrt", "color": "gray"},
}

_PLATE_PRESENT = rack_store.PLATE_PRESENT
# „Druckt" ist erst eine Reservierung, die Platte liegt noch im Drucker: Wird das Fach
# geleert, kommt keine leere Platte zurück. Bis v1.1.97 griff der Arm später ins Leere.
_PLATE_BACK = ("done", "occupied")


def _finite(slot):
    if not isinstance(slot, dict):
        return slot
    return {k: None if isinstance(v, float) and not math.isfinite(v) else v for k, v in slot.items()}


def _rack_view(data: dict, r: int) -> dict:
    """Bauart und Inhalt EINES Regals, fertig aufgelöst: Die Oberfläche rechnet nicht selbst
    aus, was abweicht."""
    view = rack_logic.rack_cfg(data, r)
    compact, mag = rack_logic.is_compact(view), rack_logic.magazine_slot_of(view)
    defs, slots = data["magazine_defaults"], rack_logic.slots_of(view, r)
    out = {"nr": r, "rack_type": rack_logic.COMPACT if compact else "standard",
           "content": rack_logic.content_of(view, r), "slots": slots,
           "slot_height_mm": rack_logic.slot_height_of(view, r), "magazine_slot": mag,
           "plates_total": 0 if not rack_logic.holds_empty_plates(data, r) else defs[r - 1] if mag else slots}
    if compact:
        out.update(compact_clearance_mm=rack_logic.compact_clearance(view),
                   compact_top_open=rack_logic.compact_top_open(view),
                   compact_top_limit_mm=view.get("compact_top_limit_mm"))
    return out


def _next_plate(data: dict) -> list | None:
    if rack_logic.empty_plate_count(data) <= 0:
        return None
    rack, slot, magazine = rack_logic.plate_source(data)
    return None if magazine else [rack, slot]


@router.get("/")
def get_all():
    real = rack_store.load()
    # Entnommenes zeigt das Regal sofort frei. Was die Farm als Nächstes täte (next_plate,
    # Zielfach), rechnet dagegen mit dem echten Stand: Dort ist das Fach bis zum Ende der
    # Frist noch belegt.
    data = rack_store.booked(real)
    nr, spr = data["num_racks"], data["slots_per_rack"]
    mag_counts, mag_defs = data["magazine_counts"], data["magazine_defaults"]
    # Ohne Magazin zählen die MARKIERTEN Fächer als Bestand (nicht die Zähler) —
    # so zeigt das Badge in der Farm-Ansicht in beiden Aufbauten dasselbe: wie
    # viele leere Platten noch bereitliegen.
    # Die Felder oben sind die gemeinsamen Werte; was je Regal gilt, steht in `racks`.
    mixed = rack_logic.is_mixed(data)
    shared = {k: v for k, v in data.items() if k != "rack_overrides"}
    racks = [_rack_view(data, r) for r in rack_logic.rack_numbers(data)]
    no_mag = rack_logic.magazine_slot_of(shared) <= 0
    empty_plates = [f"{r}-{s}" for r, s in rack_logic.marked_empty_plates(data)]
    lift, lift_space = rack_logic.compact_store_lift(store_room.planned(real))
    return {
        "config_revision":    rack_store.config_revision(data),
        # Grenzen der Eingaben (dieselben, mit denen apply_config klemmt).
        "limits":             rack_store.LIMITS,
        "num_racks":          nr,
        "slots_per_rack":     spr,
        "num_slots":          sum(r["slots"] for r in racks if r["content"] != rack_logic.CONTENT_NONE),
        "mixed":              mixed,
        "racks":              racks,
        "covered":            forecast.covered(data),
        "slot_height_mm":     data["slot_height_mm"],
        "slot_tolerance_mm":  data.get("slot_tolerance_mm", DEFAULT_SLOT_TOLERANCE_MM),
        "slot_stacked_pct":   data.get("slot_stacked_pct", DEFAULT_STACKED_PCT),
        "height_margin_pct":  data.get("height_margin_pct", 15.0),
        "stack_rack":         data.get("stack_rack", 1),
        "stack_slot":         data.get("stack_slot", rack_store.DEFAULT_MAGAZINE_SLOT),
        "magazine_slot":      data["magazine_slot"],
        "magazine_counts":    mag_counts,
        "magazine_count":     rack_logic.empty_plate_count(store_room.planned(data)) if mixed or rack_logic.is_compact(shared)
                              else len(empty_plates) if no_mag else max(0, sum(mag_counts)),
        # Fest konfigurierte Sollwerte + deren Summe (Badge-Nenner „X / magazine_total").
        "magazine_defaults":  mag_defs,
        "magazine_total":     sum(r["plates_total"] for r in racks) if mixed
                              else (nr * spr) if no_mag else max(0, sum(mag_defs)),
        # Ohne Magazin: welche Fächer halten eine leere Platte (Markierung des Nutzers).
        "empty_plates":       empty_plates,
        # Aus welchem Fach der Arm die nächste holt (None: keine einzeln liegende da)
        "next_plate":         _next_plate(store_room.planned(real)),
        # Nach „Entnommen“: wie viele leere Platten noch fehlen und wohin die nächste gehört.
        **plate_target.view(real),
        "max_plates":         data.get("max_plates", 4),
        # Bauart (seit v1.1.80) und die Kompakt-Werte; siehe rack_logic „Kompakt-Regal".
        "rack_type":          data.get("rack_type") or "standard",
        "compact_clearance_mm": rack_logic.compact_clearance(shared),
        "compact_top_open":   rack_logic.compact_top_open(shared),
        # Höchster Druck im obersten Fach (None = ohne Grenze), wie weit der Arm ihn beim Einlegen
        # anhebt und wie viel über seiner Höhe samt Platte und Luft frei sein muss (None = unbekannt).
        "compact_top_limit_mm": shared.get("compact_top_limit_mm"),
        # Ist „offen“ oder „zu“ wirklich eingetragen? Sonst ist das „zu“ oben nur der Rückfall.
        "compact_top_known":  "compact_top_open" in shared,
        # Eigene Angaben von Regalen, die es gerade nicht (als Kompakt-Regal) gibt: fürs Formular.
        "compact_tops_kept":  data.get("compact_tops_kept") or {},
        "compact_store_lift_mm": lift,
        "compact_store_space_mm": lift_space,
        "compact_plates_start": rack_logic.compact_plates_start(data),
        # Gemessen für freie Fächer zwischen Drucken; None = nicht eingetragen.
        "compact_gripper_mm": data.get("compact_gripper_mm"),
        "compact_headroom_mm": data.get("compact_headroom_mm"),
        # Schon im Schritt „Regal" gespeichert? Vorher sind die Werte oben nur Rückfälle,
        # und der Assistent zeigt seine eigenen Vorgaben.
        "compact_configured": rack_logic.is_compact(shared) and "compact_top_open" in data,
        # NaN/Unendlich aus älteren Ständen kann JSON nicht senden: als unbekannt zeigen.
        "slots":              {k: _finite(s) for k, s in data["slots"].items()},
        "statuses":           STATUSES,
    }


@router.post("/compact/empty-plates")
def compact_empty_plates(body: Optional[dict] = None):
    """Kompakt-Regal: „Ich habe N leere Platten eingelegt" → die Fächer in der festen
    Reihenfolge markieren (rack_logic.compact_fill_order). Nicht während
    Farm oder Stresstest: Die Farm greift gerade nach genau diesen Marken."""
    from app.routers import autofarm
    autofarm.ensure_idle("Auto Farm oder Stresstest läuft — leere Platten erst nach dem Stopp eintragen")
    try:
        with rack_store.edit() as data:
            marked = rack_store.place_empty_plates(data, (body or {}).get("count"))
            data["plates_open"] = 0      # der Bestand ist damit neu eingetragen
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"success": True, "empty_plates": marked, "count": len(marked)}


_PLAN_KEYS = ("num_racks", "slots_per_rack", "slot_height_mm", "compact_clearance_mm", "compact_top_open",
              "compact_top_limit_mm", "compact_plates_start")


@router.post("/compact/empty-plates/preview")
def compact_empty_plates_preview(body: Optional[dict] = None):
    """In welche Fächer kämen N leere Platten? Speichert den Plan nicht (vorgemerkte Buchungen der Farm
    holt `_catch_up` wie überall vorher nach). Der Assistent sagt damit, wohin die Platten gehören, auch
    wenn Fächer gesperrt oder belegt sind. Body: {count} und auf Wunsch der geplante Aufbau
    (_PLAN_KEYS), statt gemeinsamer Werte auch {racks: …}. Abstand und Zugabe gehören dazu: Sie
    bestimmen, welche Fächer ein Druck verdeckt."""
    body = body or {}
    plan = {k: body[k] for k in _PLAN_KEYS if k in body}
    if "racks" in body:
        plan["rack_overrides"] = body["racks"]
    else:
        plan["rack_type"] = rack_logic.COMPACT
    try:
        data = rack_store.apply_config(rack_store.load(), plan)
        marked = rack_store.place_empty_plates(data, body.get("count"))
    except rack_store.RackShrinkConflict as e:
        raise HTTPException(409, detail={"detail": str(e), "slots": e.slots})
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"empty_plates": marked, "count": len(marked)}


@router.put("/racks")
def update_racks(body: dict):
    """Bauart und Inhalt je Regal. Body: {"racks": {"3": {"rack_type": "compact", …,
    "content": "empty"}}} — der ganze Stand; ein Regal, das fehlt, ist wie die gemeinsamen
    Werte. Dazu auf Wunsch `num_racks`. Eine neue Bauart verlangt ein leeres Regal und danach neues Einmessen."""
    racks = (body or {}).get("racks")
    if not isinstance(racks, dict):
        raise HTTPException(400, "racks fehlt")
    from app.routers import autofarm, control
    # Auch bei pausierter Farm nicht: Der Zyklus hat Fach und Weg schon festgelegt.
    grund = autofarm.rebuild_owner()
    if grund:
        raise HTTPException(409, grund)
    nr = body.get("num_racks")
    if nr is not None and (isinstance(nr, bool) or not isinstance(nr, int)
                           or not rack_store.LIMITS["num_racks"][0] <= nr <= rack_store.LIMITS["num_racks"][1]):
        raise HTTPException(400, f"num_racks: keine gültige Zahl ({nr!r})")
    fremd = set(racks) - {str(r) for r in range(1, (nr or rack_store.load()["num_racks"]) + 1)}
    if fremd:
        raise HTTPException(400, f"Diese Regale gibt es nicht: {', '.join(sorted(map(str, fremd)))}")
    try:
        rack_setup.rebuild(racks, control.GEOMETRY_PATH, nr)
    except rack_store.RackShrinkConflict as e:
        raise HTTPException(409, detail={"detail": str(e), "slots": e.slots})
    except storage.Conflict:
        raise HTTPException(409, "Geometrie wurde an anderer Stelle geändert")
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"success": True, **{k: v for k, v in get_all().items() if k in ("mixed", "racks")}}


@router.put("/config")
def update_config(body: dict, if_match: Annotated[Optional[str], Header()] = None):
    """`If-Match` (= config_revision): nur auf den gelesenen Stand speichern. Ohne den Kopf wie
    bisher (ältere Seiten, Einrichtungsschritte)."""
    if "rack_overrides" in (body or {}):
        # Nur über /racks: Dort zieht die Geometrie mit.
        raise HTTPException(400, "Bauart je Regal über /racks ändern")
    # Aufbau (Regale, Fächer, Höhe, Magazin-Fach) nicht während Farm oder Stresstest:
    # Die Fachwahl des laufenden Jobs rechnet mit dem alten Raster.
    struktur = {"num_racks", "slots_per_rack", "slot_height_mm", "magazine_slot",
                "rack_type", "compact_clearance_mm", "compact_top_open", "compact_top_limit_mm",
                "compact_plates_start", *rack_store.MEASURES}
    if struktur & set(body or {}):
        from app.routers import autofarm
        autofarm.ensure_idle("Auto Farm oder Stresstest läuft — Regal-Aufbau erst nach dem Stopp ändern")
    try:
        with rack_store.edit() as data:
            # Vergleich und Schreiben unter derselben Sperre.
            current = rack_store.config_revision(data)
            if if_match and if_match.strip().strip('"') != current:
                raise HTTPException(409, {"error": "REGAL_GEAENDERT", "revision": current})
            rack_store.apply_config(data, body)
    except rack_store.RackShrinkConflict as e:
        raise HTTPException(409, detail={"detail": str(e), "slots": e.slots})
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {
        "success":           True,
        "config_revision":   rack_store.config_revision(data),
        "num_racks":         data["num_racks"],
        "slots_per_rack":    data["slots_per_rack"],
        "num_slots":         len(data["slots"]),
        "slot_height_mm":    data["slot_height_mm"],
        "height_margin_pct": data.get("height_margin_pct", 15.0),
    }


@router.post("/magazine/refill")
def refill_magazine(body: Optional[dict] = None):
    """Magazin-Bestand zurücksetzen, OHNE das Regal-Layout anzufassen.
    Ohne Body wird jedes Rack auf seinen fest konfigurierten Sollwert
    (`magazine_defaults`) zurückgesetzt — genau die „Ursprungszahl", die in den
    Einstellungen festgelegt wurde. Mit {"value": N} werden alle Racks auf N gesetzt."""
    body = body or {}
    with rack_store.edit() as data:
        nr = data["num_racks"]
        if body.get("value") is not None:
            try:
                counts = rack_store._counts([body["value"]] * nr, "value")
            except ValueError as e:
                raise HTTPException(400, str(e))
        else:
            counts = list(data["magazine_defaults"])
        data["magazine_counts"] = counts
        rack_store.forget_magazine_credit(data)
        rack_store.no_plates_without_magazine(data)
        counts = data["magazine_counts"]
    return {"success": True, "magazine_counts": counts, "magazine_count": sum(counts)}


@router.post("/magazine/take")
def take_from_magazine(body: Optional[dict] = None):
    """Eine Platte aus dem Magazin EINES Regals entnehmen (Zähler −1). Wird vom
    Drucker-Tab nach einem manuellen „Aus Magazin holen" gerufen, damit der Bestand
    stimmt. Body: {"rack": N} (1-basiert)."""
    body = body or {}
    try:
        rack = int(body.get("rack", 1))
    except OverflowError:
        raise HTTPException(400, "Ungültiges Regal")
    except (TypeError, ValueError):
        rack = 1
    with rack_store.edit() as data:
        nr = data["num_racks"]
        if not (1 <= rack <= nr):
            raise HTTPException(400, f"Ungültiges Regal {rack} (1–{nr})")
        counts = data["magazine_counts"]
        if counts[rack - 1] <= 0:
            raise HTTPException(400, f"Magazin R{rack} ist leer")
        counts[rack - 1] -= 1
    return {"success": True, "rack": rack, "magazine_counts": counts,
            "magazine_count": sum(counts)}


@router.put("/magazine/{rack}")
def set_magazine(rack: int, body: dict):
    """Bestand EINES Magazins setzen. Body: {"count": N}. Über PUT /config schickte die
    Oberfläche alle Regale aus ihrer Kopie zurück: Hatte die Farm inzwischen eine Platte
    entnommen, stand sie wieder im Zähler."""
    try:
        with rack_store.edit() as data:
            counts = rack_store.set_magazine_count(data, rack, (body or {}).get("count"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"success": True, "rack": rack, "magazine_counts": counts,
            "magazine_count": sum(counts)}


# Weit über dem Fahrweg des Arms; alles darüber ist ein Tippfehler.
MAX_OBJECT_HEIGHT_MM = 1000.0


def _check_slot_body(body: dict) -> None:
    """Die Farm rechnet mit diesen Werten mitten im Druck: Unsinn nicht erst annehmen."""
    if "status" in body and not (isinstance(body["status"], str)
                                 and body["status"] in (*STATUSES, "occupied")):
        raise HTTPException(422, f"Unbekannter Fach-Status {body['status']!r}")
    h = body.get("object_height_mm")
    if h is not None and (isinstance(h, bool) or not isinstance(h, (int, float))
                          or not 0 <= h <= MAX_OBJECT_HEIGHT_MM):      # auch NaN und Unendlich
        raise HTTPException(422, f"Höhe muss eine Zahl von 0 bis {MAX_OBJECT_HEIGHT_MM:g} mm sein "
                                 f"({h!r})")
    for field in ("note", "file_name", "file_id"):
        v = body.get(field)
        if v is None or (field == "file_id" and isinstance(v, int)):
            continue
        # Ein halbes Zeichen (einzelnes Surrogat) ließe sich speichern, aber nie wieder ausgeben:
        # Die ganze Regalseite antwortete danach mit 500.
        if not isinstance(v, str) or any("\ud800" <= c <= "\udfff" for c in v):
            raise HTTPException(422, f"{field}: kein gültiger Text")


def _assert_drivable(ids: list) -> None:
    """Freigeben während die Farm läuft: Der Start hat gesperrte Fächer nicht geprüft. Gefragt wird
    bei jedem Fach, das nicht schon frei ist, denn auch ein belegtes kann vorher gesperrt gewesen sein."""
    from app.routers import autofarm
    slots = rack_store.load()["slots"]
    for k in ids:
        if k in slots and slots[k].get("status") not in ("free", "ready"):
            autofarm.assert_slot_drivable(k)


@router.put("/slots/{slot_id}")
def update_slot(slot_id: str, body: dict):
    _check_slot_body(body)
    if body.get("status") in ("free", "ready"):
        _assert_drivable([slot_id])
    with rack_store.edit() as data:
        if slot_id not in data["slots"]:
            raise HTTPException(404, f"Slot {slot_id} nicht gefunden")
        rack = int(slot_id.split("-")[0])
        if rack_logic.content_of(data, rack) == rack_logic.CONTENT_NONE and body.get("status", "free") != "free":
            raise HTTPException(400, f"An Platz {rack} steht kein Regal")
        # Geprüft wird das Fach, wie der Mensch es sieht. Die Frist zum Rückgängig endet erst,
        # wenn nichts mehr ablehnt.
        checked = rack_store.settled_copy(data, slot_id)
        slot = checked["slots"][slot_id]
        old_status = slot.get("status")
        if body.get("status") == rack_logic.OFF:
            # Ein gesperrtes Fach gilt als leer: Drucke dürfen hineinragen. Von „Belegt" her hat
            # jemand nachgesehen; einen Druck oder eine leere Platte erst herausnehmen.
            if slot.get("empty_plate"):
                raise HTTPException(400, f"Fach {slot_id}: Dort liegt eine leere Platte — erst herausnehmen, dann sperren")
            if old_status in _PLATE_PRESENT:
                raise HTTPException(400, f"Fach {slot_id} ist belegt oder für einen Druck reserviert — sperren geht nur "
                                         "bei einem leeren Fach")
        if "empty_plate" in body:
            try:
                want = rack_store._flag(body["empty_plate"], "empty_plate")
            except ValueError as e:
                raise HTTPException(422, str(e))
            if want:
                after = {**slot, **({"status": body["status"]} if "status" in body else {})}
                problem = plate_target.plate_problem(
                    {**checked, "slots": {**checked["slots"], slot_id: after}}, slot_id)
                if problem:
                    raise HTTPException(400, problem)
        token = rack_store.settle(data, slot_id)
        slot = data["slots"][slot_id]
        for field in ("status", "file_id", "file_name", "object_height_mm", "note"):
            if field in body:
                slot[field] = body[field]
        view, mixed = rack_logic.rack_cfg(data, rack), rack_logic.is_mixed(data)
        no_mag, supply = rack_logic.magazine_slot_of(view) <= 0, rack_logic.holds_empty_plates(data, rack)
        if "empty_plate" in body:
            # „Hier liegt eine leere Platte" — nur ohne Magazin sinnvoll, sonst käme der
            # Nachschub aus zwei Quellen. Ein Fach mit Druck drin kann keine leere Platte
            # halten, deshalb nur auf freien Fächern setzbar.
            if want:
                if not slot.get("empty_plate") and plate_target.open_count(data):
                    # Von Hand eingetragen: Diese Platte fehlt nicht mehr. Sonst bäte Printloom
                    # noch einmal darum, und „Liegt drin“ buchte eine, die es nicht gibt.
                    data["plates_open"] = plate_target.open_count(data) - 1
            slot["empty_plate"] = want
        # Eine Platte aus dem Regal nehmen räumt das Fach ganz — sonst bleibt die alte
        # Objekthöhe stehen und erzeugt eine „Geister"-Platte über dem leeren Fach.
        if slot.get("status") == "free" and old_status in _PLATE_PRESENT:
            slot.update({"file_id": None, "file_name": None,
                         "object_height_mm": None, "note": ""})
            if old_status not in _PLATE_BACK:
                pass
            elif no_mag and rack_logic.is_compact(view):
                # Kompakt-Regal: Druck samt Platte ist heraus. Eine Leerplatte trüge hier
                # niemand ein, der Arm griffe ins Leere.
                if "empty_plate" not in body:
                    slot["empty_plate"] = False
                    _count_open(data)
            elif no_mag:
                # Ohne Magazin bleibt die Platte im Regal: Druck abnehmen, dieselbe
                # Platte zurücklegen — das Fach hält wieder eine LEERE Platte.
                if "empty_plate" not in body:
                    slot["empty_plate"] = supply
            elif not mixed:
                # Bei verschieden gebauten Regalen kann die Platte aus einem anderen Regal
                # stammen: Den Bestand trägt der Mensch ein, sonst griffe der Arm ins Leere.
                rack_store.refill_one(data, slot_id)
        # Leer heißt leer: Bis v1.1.104 blieb beim Entsperren die Druckhöhe stehen und sperrte die
        # leeren Platten darüber.
        if slot.get("status") in rack_store.EMPTY:
            slot.update(file_id=None, file_name=None, object_height_mm=None)
            if old_status in ("locked", rack_logic.OFF) and "note" not in body or slot["status"] == rack_logic.OFF:
                slot["note"] = ""
        # Ein Fach, in dem etwas liegt/gedruckt wird, hält keine leere Platte mehr.
        if slot.get("status") in _PLATE_PRESENT or slot.get("status") == "locked":
            slot["empty_plate"] = False
    rack_store.end_hold(token)
    return {"success": True, "slot": slot}


@router.post("/slots/clear")
def clear_slots(body: Optional[dict] = None):
    """Mehrere Fächer in EINEM Schritt räumen.
    Body: {"slot_ids": [...]} oder {"status": "done"} (Standard) für alle Fächer in
    diesem Zustand. "only_status" zu slot_ids: Fächer, die inzwischen einen anderen
    Zustand haben (Farm hat neu belegt), bleiben unberührt."""
    body = body or {}
    only = body.get("only_status")
    ids = body.get("slot_ids")
    if ids is None:
        only = only or body.get("status", "done")
        ids = [k for k, s in rack_store.load()["slots"].items() if s.get("status") == only]
    if not isinstance(ids, list) or not all(isinstance(k, str) for k in ids):
        raise HTTPException(422, "slot_ids: keine Liste von Fächern")
    if only is not None and only not in (*STATUSES, "occupied"):
        raise HTTPException(422, "only_status: unbekannter Zustand")
    slots = rack_store.load()["slots"]
    _assert_drivable([k for k in ids if only is None or (slots.get(k) or {}).get("status") == only])
    with rack_store.edit() as data:
        slots = data["slots"]
        cleared = 0
        touched_racks = set()
        mixed = rack_logic.is_mixed(data)
        for k in ids:
            # Gerade Entnommenes ist für den Menschen schon frei: hier nichts anfassen,
            # sonst ginge sein Rückgängig verloren.
            if k not in slots or rack_store.TAKEN in slots[k]:
                continue
            prev = slots[k].get("status")
            if only is not None and prev != only:
                continue
            slots[k].update({"status": "free", "file_id": None,
                             "file_name": None, "object_height_mm": None, "note": ""})
            cleared += 1
            if prev in _PLATE_BACK:
                rack = int(k.split("-")[0])
                view = rack_logic.rack_cfg(data, rack)
                if rack_logic.magazine_slot_of(view) <= 0:
                    # Wie „Entnommen“: Die Platten sind laut Hinweis wirklich heraus. Eine
                    # Marke hier schickte den Arm nach einer Platte, die niemand einlegte.
                    slots[k]["empty_plate"] = False
                    _count_open(data)
                elif not mixed:              # sonst wie in update_slot: keine Gutschrift
                    rack_store.refill_one(data, k)
                    touched_racks.add(k.split("-")[0])
        # Ist ein Regal nach dem Entnehmen KOMPLETT leer, steht sein Magazin exakt auf
        # der Sollzahl — „alle entnehmen" landet so verlässlich wieder dort.
        defs, counts = data["magazine_defaults"], data["magazine_counts"]
        for r in touched_racks:
            idx = int(r) - 1
            if not (0 <= idx < len(counts)) or idx >= len(defs):
                continue
            if not any(kk.split("-")[0] == r and ss.get("status") in _PLATE_PRESENT
                       for kk, ss in slots.items()):
                counts[idx] = int(defs[idx])
    return {"success": True, "cleared": cleared, "slots": slots}


# ── Entnommen, Rückgängig, leere Platte nachlegen ────────────────────────────
TAKEN_UNDO_S = 10
_UNDO_GRACE_S = 3               # Netzweg und Uhr der Oberfläche
_undo = rack_store.HOLDS        # Kennung → Ablauf der Frist
_ARM_MOVING = "Der OTTOeject fährt gerade — einen Moment warten"
_UNDO_TOO_LATE = "Rückgängig geht nur kurz nach der Entnahme. Liegt der Druck noch im Fach: Zeigt das Regal es als frei, markiere es als belegt, sonst pausiere die Farm und nimm ihn heraus."
_UNDO_REBUILT = "Der Regal-Aufbau wurde inzwischen geändert, nichts zurückgenommen. Liegt der Druck noch im Regal, markiere nach Ablauf das Fach als belegt, in dem er jetzt liegt."


@contextmanager
def _saved_or_507():
    """Wie rack_store.edit(), aber ein voller Datenträger wird als solcher gemeldet."""
    try:
        with rack_store.edit() as data:
            yield data
    except OSError as e:
        raise HTTPException(507, f"Regal konnte nicht gespeichert werden ({e})")


def _count_open(data: dict) -> int:
    """Eine Platte mehr ist nachzulegen → um wie viel der Zähler wirklich stieg."""
    before = plate_target.open_count(data)
    data["plates_open"] = min(before + 1, len(plate_target.places(data)))
    return data["plates_open"] - before


@router.post("/slots/{slot_id}/taken")
def slot_taken(slot_id: str):
    """„Entnommen“: Der fertige Druck ist samt Platte aus dem Fach. Ohne Magazin wird KEINE leere
    Platte eingetragen, nur gezählt, dass eine fehlt (POST /plates/placed). Für die Farm bleibt
    das Fach bis zum Ende der Frist belegt (rack_store.TAKEN). Die Antwort trägt die Kennung
    zum Zurücknehmen."""
    from app.routers import autofarm
    _assert_drivable([slot_id])
    token = secrets.token_hex(8)
    try:
        with _saved_or_507() as data:
            slot = data["slots"].get(slot_id)
            if slot is None:
                raise HTTPException(404, f"Slot {slot_id} nicht gefunden")
            if autofarm._farm.get("_storing") == slot_id:
                raise HTTPException(409, f"Der Arm lagert gerade in Fach {slot_id} ein — erst danach entnehmen")
            if slot.get("status") not in _PLATE_BACK or rack_store.TAKEN in slot:
                raise HTTPException(409, f"Fach {slot_id}: Dort liegt kein fertiger Druck — nichts zu entnehmen")
            view = rack_logic.rack_cfg(data, int(slot_id.split("-")[0]))
            no_mag = rack_logic.magazine_slot_of(view) <= 0
            counted = _count_open(data) if no_mag else 0
            now = time.monotonic()
            for old in [k for k, until in _undo.items() if until <= now]:
                _undo.pop(old, None)
            # Vor dem Speichern: Wer danach liest, muss die Frist schon kennen.
            _undo[token] = now + TAKEN_UNDO_S + _UNDO_GRACE_S
            slot[rack_store.TAKEN] = {"token": token, "counted": counted,
                                      "magazine": not no_mag and not rack_logic.is_mixed(data),
                                      "shape": rack_store.shape(data, int(slot_id.split("-")[0]))}
            rest = plate_target.view(data)
    except HTTPException:
        _undo.pop(token, None)       # nicht gespeichert heißt: nichts entnommen, keine Frist
        raise
    return {"success": True, "slot": slot_id, "undo": {"token": token, "seconds": TAKEN_UNDO_S}, **rest}


@router.post("/slots/{slot_id}/taken/undo")
def slot_taken_undo(slot_id: str, body: dict):
    """Entnahme zurücknehmen, solange die Frist läuft. Bis dahin hat niemand mit einem freien
    Fach gerechnet, es ist also nur die Marke zu entfernen."""
    token = str((body or {}).get("token") or "")
    with _saved_or_507() as data:
        slot = data["slots"].get(slot_id) or {}
        mark = slot.get(rack_store.TAKEN)
        # Abgelaufene Fristen hat das Laden eben gebucht, dann fehlt die Marke.
        if not mark or mark.get("token") != token or slot.get("status") not in _PLATE_BACK:
            raise HTTPException(409, _UNDO_TOO_LATE)
        if not rack_store.same_shape(data, slot_id, mark):
            raise HTTPException(409, _UNDO_REBUILT)        # die Frist läuft weiter
        del slot[rack_store.TAKEN]
        if mark.get("counted"):
            data["plates_open"] = max(0, plate_target.open_count(data) - mark["counted"])
    _undo.pop(token, None)
    return {"success": True, "slot": slot_id}


@router.post("/plates/placed")
def plate_placed(body: dict):
    """„Liegt drin“: Die leere Platte liegt im genannten Zielfach. Nicht während einer Armfahrt —
    die Taste schützt aber nicht vor einer, die danach beginnt."""
    from app.routers import autofarm
    slot_id = str((body or {}).get("slot") or "")
    with rack_store.edit() as data:
        if autofarm.arm_moving():
            raise HTTPException(409, _ARM_MOVING)
        n = plate_target.open_count(data)
        if not n:
            raise HTTPException(409, "Es ist keine leere Platte mehr einzulegen")
        if not slot_id or plate_target.target(data) != slot_id:
            raise HTTPException(409, "Das Zielfach hat sich geändert — bitte neu ansehen")
        data["slots"][slot_id]["empty_plate"] = True
        data["plates_open"] = n - 1
        rest = plate_target.view(data)
    return {"success": True, "slot": slot_id, **rest}


@router.post("/plates/skip")
def plates_skip():
    """„Nicht einlegen“: Die offenen Platten werden nicht mehr erbeten."""
    with rack_store.edit() as data:
        data["plates_open"] = 0
    return {"success": True, "plates_open": 0, "plate_target": None}


@router.post("/analyze/{file_id}")
def analyze_file(file_id: int, plate: int | None = None, db: Session = Depends(get_db)):
    """Druckhöhe einer .gcode/.3mf (bei Multi-Plate: dieser Platte) für die Fachwahl."""
    f = db.query(UploadedFile).filter(UploadedFile.id == file_id).first()
    if not f:
        raise HTTPException(404, "Datei nicht gefunden")
    if f.file_type not in (".gcode", ".3mf"):
        raise HTTPException(400, "Nur .gcode und .3mf-Dateien können analysiert werden")
    if not os.path.exists(f.file_path):
        raise HTTPException(404, "Datei nicht auf Disk gefunden")
    result = print_file.object_height(f.file_path, f.file_type, plate,
                                      rack_store.load().get("height_margin_pct", 15.0))
    return {
        "success":            True,
        "file_id":            file_id,
        "file_name":          f.original_filename,
        "max_z_mm":           result["max_z_mm"],
        "layer_count":        result.get("layer_count", 0),
        "layer_height_mm":    result.get("layer_height_mm", 0.0),
        "computed_height_mm": result["computed_height_mm"],
        "source":             result.get("source", "unknown"),
    }
