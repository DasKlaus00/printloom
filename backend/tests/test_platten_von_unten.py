"""Kompakt-Regal: Leere Platten wahlweise von oben ab Fach 1 oder von unten ab dem letzten Fach
einlegen (compact_plates_start). Geholt wird immer die unterste."""
import random

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import autofarm as af
from app.services import rack_logic as rl, rack_store

client = TestClient(app)
SPR = 22


def regale(start="bottom", nr=3, **mehr):
    d = rack_store.default_data(nr, SPR)
    return rack_store.apply_config(d, {"num_racks": nr, "rack_type": "compact", "slots_per_rack": SPR, "slot_height_mm": 16,
                                       "compact_clearance_mm": 8, "compact_top_open": True, "compact_plates_start": start, **mehr})


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    monkeypatch.setitem(af._farm, "running", False)
    monkeypatch.setitem(af._stress, "running", False)
    rack_store.save(regale())
    return tmp_path / "rack_slots.json"


def einlegen(n, **plan):
    return client.post("/api/rack-manager/compact/empty-plates", json={"count": n, **plan})


def vorschau(n, **plan):
    return client.post("/api/rack-manager/compact/empty-plates/preview", json={"count": n, **plan})


def test_vorgabe_ist_oben():
    d = regale()
    del d["compact_plates_start"]
    assert rack_store.place_empty_plates(d, 3) == ["3-1", "3-2", "3-3"]


def test_von_unten_einlegen_und_von_unten_holen():
    d = regale()
    assert rack_store.place_empty_plates(d, 3) == ["3-22", "3-21", "3-20"]
    geholt = []
    while (q := rl.compact_plate_source(d)):
        geholt.append(q)
        d["slots"][f"{q[0]}-{q[1]}"]["empty_plate"] = False
    assert geholt == [(3, 22), (3, 21), (3, 20)]


def test_mehr_platten_als_faecher_gehen_im_regal_davor_unten_weiter():
    d = regale()
    marken = rack_store.place_empty_plates(d, SPR + 2)
    assert marken[:SPR] == [f"3-{f}" for f in range(SPR, 0, -1)] and marken[SPR:] == ["2-22", "2-21"]
    assert rl.compact_plate_source(d) == (3, 22)


def test_gesperrt_und_belegt_werden_uebersprungen():
    d = regale()
    d["slots"]["3-22"]["status"] = "off"
    assert rack_store.place_empty_plates(d, 2) == ["3-21", "3-20"]
    assert rl.compact_plate_source(d) == (3, 21)
    d = regale()
    d["slots"]["3-22"]["status"] = "locked"
    # Direkt über einem belegten Fach passt der Greifer nicht unter die Platte.
    assert rack_store.place_empty_plates(d, 2) == ["3-20", "3-19"]


def test_drucke_kommen_im_selben_regal_ueber_die_platten_mit_einem_fach_abstand():
    d = regale(nr=1)
    rack_store.place_empty_plates(d, 5)                  # 22 … 18
    assert rl.store_slot(d, 200) == "1-1"               # oben offen: beliebig hoch
    ziele = []
    while (z := rl.store_slot(d, 5)):
        d["slots"][z].update(status="done", object_height_mm=5.0)
        ziele.append(z)
    assert ziele == [f"1-{f}" for f in range(1, 17)]     # 17 bleibt frei
    assert rl.compact_plate_source(d) == (1, 22)


@pytest.mark.parametrize("nr", [1, 3])
def test_gemischter_betrieb_ueberlappt_nie(nr):
    """Holen, ablegen, entnehmen, nachlegen in zufälliger Folge: nie zwei Dinge an einem Ort, und
    unter jeder geholten Platte ist frei."""
    for keim in range(60):
        z = random.Random(keim)
        d = regale(nr=nr)
        rack_store.place_empty_plates(d, z.randint(1, 15))
        for _ in range(60):
            slots = d["slots"]
            was = z.choice(("holen", "ablegen", "ablegen", "entnehmen", "nachlegen"))
            if was == "holen" and (q := rl.compact_plate_source(d)):
                assert not rl.slot_has_plate(q[0], q[1] + 1, slots)
                assert f"{q[0]}-{q[1]}" not in rl.compact_covered(d, gap=1)
                slots[f"{q[0]}-{q[1]}"]["empty_plate"] = False
            elif was == "ablegen":
                h = float(z.choice((3, 12, 30, 60, 150)))
                ziel = rl.store_slot(d, h)
                if ziel:
                    r, f = map(int, ziel.split("-"))
                    assert rl.compact_store_blocked(d, r, f, h) is None
                    assert not rl.slot_has_plate(r, f, slots)
                    slots[ziel].update(status="done", object_height_mm=h)
            elif was == "entnehmen":
                fertig = [k for k, s in slots.items() if s["status"] == "done"]
                if fertig:
                    slots[z.choice(fertig)].update(status="free", object_height_mm=None)
            else:
                try:
                    rack_store.place_empty_plates(d, z.randint(1, 15))
                except ValueError:
                    pass
            for k in rl.compact_covered(d):
                assert not slots[k]["empty_plate"], (keim, k)


def test_umstellen_bucht_vorhandene_platten_nicht_um(api):
    client.put("/api/rack-manager/config", json={"compact_plates_start": "top"})
    assert einlegen(3).json()["empty_plates"] == ["3-1", "3-2", "3-3"]
    assert client.put("/api/rack-manager/config", json={"compact_plates_start": "bottom"}).status_code == 200
    r = client.get("/api/rack-manager/").json()
    assert r["compact_plates_start"] == "bottom" and sorted(r["empty_plates"]) == ["3-1", "3-2", "3-3"]
    assert r["next_plate"] == [3, 3]
    assert einlegen(3).json()["empty_plates"] == ["3-22", "3-21", "3-20"]


def test_vorschau_speichert_nichts_und_sagt_dasselbe_wie_das_einlegen(api):
    client.put("/api/rack-manager/slots/3-22", json={"status": "off"})
    vorher = api.read_bytes()
    marken = vorschau(4).json()["empty_plates"]
    assert vorschau(2, compact_plates_start="top", num_racks=2, slots_per_rack=20).json()["empty_plates"] == ["2-1", "2-2"]
    assert api.read_bytes() == vorher
    assert marken == einlegen(4).json()["empty_plates"] == ["3-21", "3-20", "3-19", "3-18"]


@pytest.mark.parametrize("plan, code", [({"compact_plates_start": "mitte"}, 400), ({"num_racks": "x"}, 400), ({"racks": 5}, 400)])
def test_unsinn_wird_abgelehnt(api, plan, code):
    assert vorschau(2, **plan).status_code == code
    assert vorschau(1000).status_code == 400 and vorschau(None).status_code == 400
    assert client.put("/api/rack-manager/config", json={"compact_plates_start": "mitte"}).status_code == 400


def test_nicht_waehrend_die_farm_laeuft(api, monkeypatch):
    monkeypatch.setitem(af._farm, "running", True)
    assert client.put("/api/rack-manager/config", json={"compact_plates_start": "top"}).status_code == 409


def test_verschieden_gebaute_regale(api):
    racks = {"1": {"rack_type": "standard", "slots_per_rack": 6, "slot_height_mm": 50, "magazine_slot": 7},
             "2": {"rack_type": "compact", "slots_per_rack": 20, "slot_height_mm": 16, "content": "prints"}}
    r = vorschau(3, racks=racks, num_racks=3, compact_plates_start="bottom")
    assert r.status_code == 200 and r.json()["empty_plates"] == ["3-22", "3-21", "3-20"]
    d = rack_store.apply_config(rack_store.load(), {"rack_overrides": racks})
    assert rl.compact_fill_order(d) == [(3, f) for f in range(22, 0, -1)]


def test_vorschau_rechnet_mit_dem_geplanten_aufbau(api):
    """Mehr Zugabe: Der Druck verdeckt mehr Fächer. Vorschau und Speichern nennen dieselben."""
    with rack_store.edit() as d:
        d["slots"]["3-20"].update(status="done", object_height_mm=24.0)
    plan = {"compact_clearance_mm": 30, "slot_height_mm": 16, "num_racks": 3, "slots_per_rack": SPR}
    heute, geplant = vorschau(6).json()["empty_plates"], vorschau(6, **plan).json()["empty_plates"]
    assert heute != geplant
    assert client.put("/api/rack-manager/config", json=plan).status_code == 200
    assert einlegen(6).json()["empty_plates"] == geplant


def test_profil_nimmt_die_wahl_mit(api):
    from app.services import profiles
    assert profiles._current_rack_config()["compact_plates_start"] == "bottom"
    assert profiles._apply_rack_config({"rack_type": "compact", "compact_plates_start": "top"}) is True
    assert rack_store.load()["compact_plates_start"] == "top"
    assert profiles._apply_rack_config({"rack_type": "compact", "num_racks": 3}) is True          # altes Profil ohne das Feld
    assert rack_store.load()["compact_plates_start"] == "top"
    assert profiles._apply_rack_config({"rack_type": "compact", "compact_plates_start": "mitte"}) is not True
    assert rack_store.load()["compact_plates_start"] == "top"
