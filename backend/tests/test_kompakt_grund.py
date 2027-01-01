"""Kompakt-Regal: sagen, warum kein Fach frei ist, und was hilft (W03)."""
import pytest

from app.services import rack_logic, rack_store, store_room

from test_kompakt_hoehe import ablegen, geometrie, job, kompakt
from test_kompakt_luecken import planen


def voll_bis_auf(*frei, **kw):
    data = kompakt(**kw)
    for s in range(1, 22):
        if s not in frei:
            ablegen(data, f"1-{s}", 4)
    return data


def saetze(data, hoehe, taken=frozenset()):
    return [r["message"] for r in store_room.rack_reasons(data, hoehe, set(taken))]


def test_braucht_und_frei_sind():
    data = planen(voll_bis_auf(8, 9))
    assert saetze(data, 40) == ["Regal 1: Braucht 4 Fächer am Stück, frei sind 2 (Fach 8, 9)"]
    assert saetze(planen(voll_bis_auf(8)), 40) == ["Regal 1: Braucht 4 Fächer am Stück, frei ist 1 (Fach 8)"]
    assert saetze(planen(voll_bis_auf()), 4) == ["Regal 1: Braucht 2 Fächer am Stück, frei ist keines"]


def test_wohin_ein_druck_ragt_ist_nicht_frei():
    data = voll_bis_auf(8, 9)
    ablegen(data, "1-10", 30)                             # 30 + 8 mm: ragt in Fach 9 und 8
    assert saetze(planen(data), 40) == ["Regal 1: Braucht 4 Fächer am Stück, frei ist keines"]


def test_frei_aber_nicht_nutzbar():
    data = planen(voll_bis_auf(3, 4, 5, 6))
    assert rack_logic.store_slot(data, 4) is None
    assert saetze(data, 4)[0].startswith("Regal 1: Braucht 2 Fächer am Stück. Frei ist Fach 3–6")


def test_gesperrt_und_zu_hoch_je_regal():
    data = kompakt(nr=2, top_open=False)
    for s in range(1, 22):
        data["slots"][f"1-{s}"]["status"] = "off"
    reasons = store_room.rack_reasons(planen(data), 400, set())
    assert [r["code"] for r in reasons] == ["rack_off", "too_tall"]
    assert reasons[1]["template"] == "Regal {0}: zu hoch, hier passen höchstens {1} mm"
    assert reasons[1]["params"] == [2, 21 * 16 - 17]


def test_original_regal():
    data = rack_store.default_data(1, 6)
    for s in range(1, 6):
        ablegen(data, f"1-{s}", 20)
    assert saetze(data, 120) == ["Regal 1: Braucht 2 Fächer am Stück, frei ist 1 (Fach 6)"]
    assert store_room.full_help(data, 120, set())["take"] is None


def test_entnahme_nur_wenn_sie_wirklich_platz_schafft():
    data = planen(voll_bis_auf(21))
    hilfe = store_room.full_help(data, 4, set())
    assert hilfe["take"]["slot"] == "1-20"
    data["slots"]["1-20"].update(status="free", object_height_mm=None)
    assert rack_logic.store_slot(data, 4) == "1-21"
    # Kein einzelner Druck schafft Platz: dann auch kein Vorschlag.
    assert store_room.full_help(planen(voll_bis_auf()), 4, set())["take"] is None


def test_tauschen_nennt_den_ersten_der_passt():
    data = planen(voll_bis_auf(20, 21))
    assert store_room.full_help(data, 90, set(), [(2, 0, 0), (3, 80, 80), (4, 4, 4), (5, 4, 4)])["swap"] == 4
    assert store_room.full_help(data, 90, set(), [(3, 80, 80)])["swap"] is None


@pytest.fixture
def farm(monkeypatch, tmp_path):
    pytest.importorskip("fastapi")
    from app.routers import autofarm as af
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    monkeypatch.setattr(af, "_load_farm_geometry", geometrie)
    rack_store.save(voll_bis_auf(20, 21))
    monkeypatch.setitem(af._farm, "running", False)
    monkeypatch.setitem(af._farm, "jobs", [
        {"id": 1, "status": "pending", "object_height_mm": 90, "slot": "1-0"},
        {"id": 2, "status": "pending", "object_height_mm": 4, "slot": "1-0"}])
    return af


def test_vorschau_erklaert_den_ersten_job_und_liest_nur(farm):
    vorher = open(rack_store.SLOTS_PATH, "rb").read()
    hilfe = farm._forecast(list(farm._farm["jobs"]))["full_help"]
    assert (hilfe["job"], hilfe["swap"]) == (1, 2)
    assert hilfe["racks"][0]["message"].startswith("Regal 1: Braucht 7 Fächer am Stück, frei sind 2")
    assert open(rack_store.SLOTS_PATH, "rb").read() == vorher


def test_status_erklaert_den_wartenden_druck(farm, monkeypatch):
    monkeypatch.setitem(farm._farm, "error_class", "no_slot")
    monkeypatch.setitem(farm._farm, "_no_slot_wait", {"job": 1, "height": 90})
    hilfe = farm._public_status()["full_help"]
    assert hilfe["job"] == 1 and hilfe["swap"] is None          # er ist schon im Drucker
    assert "_no_slot_wait" not in farm._public_status()
    monkeypatch.setitem(farm._farm, "error_class", None)
    assert farm._public_status()["full_help"] is None
