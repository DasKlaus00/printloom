"""Profil und Backup nennen die Regal-Bauart (seit v1.1.94).

Bis v1.1.93 fehlte sie: Ein Profil vom Standard-Regal setzte ein Kompakt-Regal auf
50 mm je Fach, ein 40-mm-Druck belegte in der Planung ein Fach statt drei. Ein Backup
vom Kompakt-Regal wurde auf einer frischen Installation zum Standard-Regal."""
import copy
import json

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.routers import system  # noqa: E402
from app.services import geometry_store, profiles, rack_logic, rack_store  # noqa: E402
from app.services import ottoeject_motion as motion  # noqa: E402

client = TestClient(app)


@pytest.fixture(autouse=True)
def ablage(tmp_path, monkeypatch):
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    monkeypatch.setattr(geometry_store, "PATH", str(tmp_path / "geometry.json"))


def kompakt(platten=0, **mehr):
    d = rack_store.default_data(2, 6)
    rack_store.apply_config(d, {"rack_type": "compact", "slots_per_rack": 23, "slot_height_mm": 16,
                                "compact_clearance_mm": 9, "compact_top_open": True, **mehr})
    if platten:
        rack_store.place_empty_plates(d, platten)
    return d


def test_profil_nennt_immer_die_bauart():
    rack_store.save(rack_store.default_data())
    assert profiles._current_rack_config()["rack_type"] == "standard"
    rack_store.save(kompakt())
    cfg = profiles._current_rack_config()
    assert (cfg["rack_type"], cfg["compact_clearance_mm"], cfg["compact_top_open"]) == ("compact", 9, True)


@pytest.mark.parametrize("von, nach", [(kompakt, rack_store.default_data), (rack_store.default_data, kompakt)])
def test_profil_wechselt_die_bauart_nie(von, nach):
    """Halterung, Greifer und Positionen stehen nicht im Profil — der Arm führe falsch."""
    rack_store.save(von())
    cfg = profiles._current_rack_config()
    rack_store.save(nach())
    vorher = copy.deepcopy(rack_store.load())
    assert "Bauart" in profiles._apply_rack_config(cfg)
    assert rack_store.load() == vorher


def test_kompakt_profil_laesst_den_eigenen_fachabstand():
    rack_store.save(kompakt())
    assert profiles._apply_rack_config({"rack_type": "compact", "slot_height_mm": 20, "slots_per_rack": 20}) is True
    d = rack_store.load()
    assert (d["slot_height_mm"], d["slots_per_rack"]) == (16, 20)


def test_import_mit_regal_nicht_waehrend_die_farm_laeuft(monkeypatch):
    from app.routers import autofarm
    rack_store.save(rack_store.default_data())
    profil = {"schema": profiles.SCHEMA, "rack_config": {"slot_height_mm": 60}}
    monkeypatch.setitem(autofarm._farm, "running", True)
    assert client.post("/api/profiles/import", json=profil).status_code == 409
    assert rack_store.load()["slot_height_mm"] == 50
    monkeypatch.setitem(autofarm._farm, "running", False)
    assert client.post("/api/profiles/import", json=profil).status_code == 200


@pytest.mark.parametrize("felder", [
    {"slots_per_rack": 6, "slot_height_mm": 50, "magazine_slot": 7},
    {"slot_height_mm": 50, "magazine_slot": 0},
    {"slots_per_rack": 6},
])
def test_altes_standard_profil_laesst_kompakt_regal_in_ruhe(felder):
    rack_store.save(kompakt())
    vorher = copy.deepcopy(rack_store.load())
    grund = profiles._apply_rack_config(felder)
    assert isinstance(grund, str) and "Bauart" in grund
    assert rack_store.load() == vorher


def test_altes_kompakt_profil():
    felder = {"slots_per_rack": 24, "slot_height_mm": 16, "magazine_slot": 0}
    rack_store.save(kompakt())
    assert profiles._apply_rack_config(felder) is True
    assert rack_store.load()["slots_per_rack"] == 24
    rack_store.save(rack_store.default_data())
    assert "Bauart" in profiles._apply_rack_config(felder)


def test_backup_andere_bauart_nur_bei_leeren_faechern():
    standard = {"rack_type": "standard", "slots_per_rack": 6, "slot_height_mm": 50, "magazine_slot": 7}
    rack_store.save(kompakt(platten=3))
    vorher = copy.deepcopy(rack_store.load())
    assert "2-1" in profiles._apply_rack_config(standard, from_backup=True)
    assert rack_store.load() == vorher

    rack_store.save(kompakt())
    assert profiles._apply_rack_config(standard, from_backup=True) is True
    d = rack_store.load()
    assert not rack_logic.is_compact(d)
    assert d["magazine_counts"] == [0, 0]        # nicht aus alten Zählern erfunden


def test_gleiche_bauart_auch_mit_belegten_faechern():
    rack_store.save(kompakt(platten=3))
    assert profiles._apply_rack_config({"rack_type": "compact", "slot_height_mm": 16.2}) is True
    assert len(rack_logic.marked_empty_plates(rack_store.load())) == 3


def test_fachhoehe_groesser_als_der_fachabstand_des_arms(tmp_path):
    rack_store.save(rack_store.default_data())
    geo = {"storage": {"slot_gap": 25}, "rack_geo": {"2": {"slot_gap": 20}}}      # 55 und 50 mm
    (tmp_path / "geometry.json").write_text(json.dumps(geo), encoding="utf-8")
    vorher = copy.deepcopy(rack_store.load())
    grund = profiles._apply_rack_config({"rack_type": "standard", "slot_height_mm": 52})
    assert isinstance(grund, str) and "50 mm" in grund
    assert rack_store.load() == vorher
    # Mit nur einem Regal zählt der engere Abstand von Regal 2 nicht mehr.
    assert profiles._apply_rack_config({"num_racks": 1, "slot_height_mm": 52}) is True
    assert rack_store.load()["slot_height_mm"] == 52


@pytest.mark.parametrize("greifer", ["standard", "magnet"])
def test_ohne_magazin_ist_fach_7_ein_lagerfach(greifer):
    """Altes Magazin-Fach in der Geometrie: Bis v1.1.93 griff der Arm in Fach 7 ohne
    Anheben und verweigerte dort das Ablegen."""
    d = rack_store.default_data(1, 7)
    rack_store.apply_config(d, {"magazine_slot": 0})
    alt = motion.apply_rack_config(motion.merge_defaults({"gripper": greifer, "magazine_slot": 7, "magazine": True}), d)
    frisch = motion.apply_rack_config(motion.merge_defaults({"gripper": greifer, "magazine": False}), d)
    assert motion.magazine_slot(alt) == 0
    for op in ("grab", "store"):
        assert motion.build_op(alt, op, rack=1, slot=7) == motion.build_op(frisch, op, rack=1, slot=7)
    # Wieder mit Magazin
    rack_store.apply_config(d, {"slots_per_rack": 6, "magazine_slot": 7})
    assert motion.magazine_slot(motion.apply_rack_config(alt, d)) == 7


def test_leeres_profil_schreibt_nichts(tmp_path):
    assert profiles._apply_rack_config({"unbekannt": 1}) is False
    assert not (tmp_path / "rack.json").exists()


def test_kompakt_backup_auf_frischer_installation():
    sicherung = copy.deepcopy(kompakt(platten=3))
    system._dry_run_rack(sicherung)
    system._restore_rack_config(sicherung)
    d = rack_store.load()
    assert rack_logic.is_compact(d) and d["slots_per_rack"] == 23 and d["compact_top_open"] is True
    assert rack_logic.marked_empty_plates(d) == []


def test_altes_backup_ohne_bauart_ist_ein_standard_regal():
    sicherung = rack_store.default_data()
    assert "rack_type" not in sicherung
    rack_store.save(kompakt(platten=1))
    with pytest.raises(HTTPException):
        system._dry_run_rack(sicherung)
    rack_store.save(kompakt())
    system._dry_run_rack(sicherung)
    system._restore_rack_config(sicherung)
    d = rack_store.load()
    assert not rack_logic.is_compact(d) and d["magazine_slot"] == 7


def test_api_sagt_ob_der_regal_schritt_gespeichert_wurde():
    def gesetzt():
        return client.get("/api/rack-manager/").json()["compact_configured"]
    rack_store.save(rack_store.default_data())
    assert gesetzt() is False
    assert client.put("/api/rack-manager/config", json={"rack_type": "compact"}).status_code == 200
    assert gesetzt() is False
    assert client.put("/api/rack-manager/config", json={"compact_top_open": False}).status_code == 200
    assert gesetzt() is True
