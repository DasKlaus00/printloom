"""Kompakt-Regal: Platz vor dem Einlagern (W06).

Die Fachwahl rechnet mit dem, was der Arm wirklich fährt: Der eingelernte Ablauf kommt mit
store_high über das Fach, die eingestellte Zugabe kann kleiner sein. Direkt vor dem Auswerfen und
vor dem Einlagern wird noch einmal in Millimetern geprüft. Daten in der echten Form.
"""
import asyncio

import pytest

from app.services import forecast, rack_logic, rack_store, store_room
from app.services import ottoeject_motion as motion


def kompakt(nr=1, spr=21, top_open=True, **extra):
    data = rack_store.default_data(nr, spr)
    rack_store.apply_config(data, {"num_racks": nr, "slots_per_rack": spr, "slot_height_mm": 16,
                                   "rack_type": "compact", "compact_clearance_mm": 8,
                                   "compact_top_open": top_open, **extra})
    return data


def geometrie(high=13, in_=7, release=18, classic=False, **extra):
    path = None if classic else {"on": True, "store_high": high, "store_in": in_, "store_release": release,
                                 "grab_out": 5, "grab_below": 5}
    return motion.merge_defaults({
        "gripper": "magnet", "compact_entry_mm": 230, "compact_lift_mm": 11, "compact_path": path,
        "rack_geo": {str(r): {"x": 100 + r * 200, "y_engage": 340, "first_z": 340,
                              "slot_gap": 16 - motion.SLOT_Z_EXTRA} for r in (1, 2, 3)}, **extra})


def ablegen(data, slot, hoehe, status="done"):
    data["slots"][slot].update(status=status, object_height_mm=hoehe)


# ── Zugabe für die Fachwahl ─────────────────────────────────────────────────

def test_zugabe_ist_mindestens_hub_plus_platte_und_luft():
    data = kompakt()
    assert rack_logic.compact_new_clearance(store_room.planning(data, geometrie())) == 17       # 13 + 4
    assert rack_logic.compact_new_clearance(store_room.planning(data, geometrie(high=2, in_=9))) == 13
    assert rack_logic.compact_new_clearance(store_room.planning(data, geometrie(classic=True))) == 15
    assert rack_logic.compact_new_clearance(store_room.planning(data, geometrie(high=1, in_=0))) == 8
    assert rack_logic.compact_new_clearance(data) == 8
    assert data["compact_clearance_mm"] == 8 and "_room" not in data       # nichts umgeschrieben


def test_eigener_g_code_bleibt_wie_bisher():
    data = kompakt()
    geom = geometrie(gcode_override={"store": "G1 X1"})
    assert store_room.planning(data, geom) is data


def test_fachwahl_und_passt_noch_nutzen_die_wirksame_zugabe():
    data = kompakt(top_open=False)
    geplant = store_room.planning(data, geometrie())
    ablegen(data, "1-1", 4)
    geplant = store_room.planning(data, geometrie())
    # 20 mm: eingestellt 28 mm → 2 Fächer, gefahren 37 mm → 3 Fächer
    assert rack_logic.store_slot(data, 20) == "1-3"
    assert rack_logic.store_slot(geplant, 20) == "1-4"
    assert rack_logic.storable(0, geplant)["max_height_mm"] == 21 * 16 - 17


def test_liegende_drucke_reichen_nicht_weiter_als_vorher():
    data = kompakt()
    ablegen(data, "1-10", 8)          # 8 + 8 = 16 mm: nur sein eigenes Fach
    data["slots"]["1-8"]["empty_plate"] = True
    geplant = store_room.planning(data, geometrie())
    assert rack_logic.compact_covered(geplant) == rack_logic.compact_covered(data) == {}
    assert rack_logic.compact_pickable(geplant) == rack_logic.compact_pickable(data) == [(1, 8)]


def test_feinkorrektur_zaehlt_in_millimetern():
    data = kompakt()
    ablegen(data, "1-1", 4)
    assert rack_logic.store_slot(store_room.planning(data, geometrie()), 15) == "1-3"     # 32 mm, genau
    tief = geometrie(slot_trim={"1-1": {"z": -1}})
    assert rack_logic.store_slot(store_room.planning(data, tief), 15) == "1-4"


def test_vorschau_reicht_so_weit_wie_die_farm():
    geplant = store_room.planning(kompakt(), geometrie())
    plan = forecast.plan(geplant, [{"id": 1, "status": "pending", "object_height_mm": 20}], plate_ready=True)
    assert plan["jobs"][0]["covers"] == []                       # oberstes Fach: nichts darüber
    ablegen(geplant, "1-1", 4)
    plan = forecast.plan(geplant, [{"id": 1, "status": "pending", "object_height_mm": 20}], plate_ready=True)
    assert (plan["jobs"][0]["slot"], plan["jobs"][0]["covers"]) == ("1-4", ["1-3", "1-2"])


# ── Vor dem Auswerfen und Einlagern ─────────────────────────────────────────

@pytest.fixture
def farm(monkeypatch):
    pytest.importorskip("fastapi")
    from app.routers import autofarm as af
    data = kompakt()
    geom = [geometrie()]
    monkeypatch.setattr(af, "_rack_data", lambda: data)
    monkeypatch.setattr(af, "_load_farm_geometry", lambda: geom[0])
    monkeypatch.setitem(af._farm, "jobs", [])
    monkeypatch.setitem(af._farm, "running", False)
    # Hier geht es ums Anhalten. Das Umbuchen (schreibt ins Regal) prüft test_kompakt_wahl_tor.
    monkeypatch.setattr(af, "_move_reservation", lambda *a: False)
    return af, data, geom


def job(hoehe, slot="1-5"):
    return {"id": 1, "slot": slot, "object_height_mm": hoehe, "reserved_height_mm": hoehe}


def test_nahes_fach_darueber_haelt_an(farm):
    af, data, _ = farm
    ablegen(data, "1-5", 30, "printing")
    ablegen(data, "1-2", 4)                              # 48 mm darüber: 30 + 13 + 4 = 47
    assert af._store_problem(job(30)) is None
    assert "Fach 1-2 ist belegt" in af._store_problem(job(32))[0]


def test_millimeter_sehen_was_die_fachzahl_nicht_sieht(farm):
    af, data, geom = farm
    ablegen(data, "1-5", 30, "printing")
    ablegen(data, "1-2", 4)
    geom[0] = geometrie(slot_trim={"1-2": {"z": -2}})       # 46 mm statt 47
    assert af._store_problem(job(30))[0] == "Fach 1-2 ist zu nah darüber, um den Druck in Fach 1-5 zu legen"


@pytest.mark.parametrize("status", ["locked", "printing"])
def test_belegt_und_reserviert_zaehlen_als_darueber(farm, status):
    af, data, _ = farm
    ablegen(data, "1-5", 30, "printing")
    data["slots"]["1-2"].update(status=status)
    assert af._store_problem(job(32))


def test_unbekannte_hoehe_und_etwas_darueber(farm):
    af, data, _ = farm
    ablegen(data, "1-5", None, "printing")
    assert af._store_problem(job(0)) is None             # nichts darüber
    data["slots"]["1-1"]["empty_plate"] = True
    assert "Höhe des Drucks unbekannt" in af._store_problem(job(0))[0]


def test_eigener_g_code_haelt_nicht_neu_an(farm):
    af, data, geom = farm
    geom[0] = geometrie(gcode_override={"store": "G1 X1"})
    ablegen(data, "1-5", 32, "printing")
    ablegen(data, "1-2", 4)
    assert af._store_problem(job(32)) is None


@pytest.mark.parametrize("tor", ["_eject_room_gate", "_store_gate"])
def test_tor_haelt_und_prueft_nach_dem_fortsetzen_erneut(farm, monkeypatch, tor):
    af, data, _ = farm
    ablegen(data, "1-5", 32, "printing")
    ablegen(data, "1-2", 4)
    halte = []

    async def halten(text, push, *, cls):
        halte.append((cls, text))
        if len(halte) == 2:
            data["slots"]["1-2"].update(status="free", object_height_mm=None)

    async def frei(*a, **k):
        pass
    monkeypatch.setattr(af, "_hold_until_resumed", halten)
    monkeypatch.setattr(af, "_eject_gates", frei)
    monkeypatch.setitem(af._farm, "bed", "printed")
    args = (job(32), object()) if tor == "_eject_room_gate" else (job(32),)
    asyncio.run(getattr(af, tor)(*args))
    assert [c for c, _ in halte] == ["slot_blocked", "slot_blocked"]


def test_druck_in_der_pause_herausgenommen(farm, monkeypatch):
    af, data, _ = farm
    ablegen(data, "1-5", 32, "printing")
    ablegen(data, "1-2", 4)

    async def halten(*a, **k):
        af._farm["bed"] = "empty"

    async def frei(*a, **k):
        pass
    monkeypatch.setattr(af, "_hold_until_resumed", halten)
    monkeypatch.setattr(af, "_eject_gates", frei)
    monkeypatch.setitem(af._farm, "bed", "printed")
    with pytest.raises(af._TakenByHand):
        asyncio.run(af._eject_room_gate(job(32), object()))
