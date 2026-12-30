"""Belastungsprobe B: Regal-Datei und Geometrie laufen auseinander. Rot heißt: Befund."""
import asyncio

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af, control  # noqa: E402
from app.services import ottoeject_motion as motion, rack_logic, rack_store, storage  # noqa: E402
from farm_simulator import api, ende, farm, jobs, start  # noqa: E402,F401
from test_abnahme_gemischt import geometrie  # noqa: E402
from test_abnahme_nachts import anlage, dateien, ruf, sichern, zurueck  # noqa: E402,F401

KOMPAKT = {"rack_type": "compact", "slots_per_rack": 15, "compact_top_open": True, "compact_clearance_mm": 8}


def kompakt(abstand):
    """Einheitliche Kompakt-Anlage, beide Dateien mit demselben Fachabstand."""
    d = rack_store.default_data(2, 6)
    rack_store.apply_config(d, {**KOMPAKT, "slot_height_mm": abstand})
    d["slots"]["2-1"]["empty_plate"] = True
    g = geometrie(d)
    for b in g["rack_geo"].values():
        b["slot_gap"] = abstand - motion.SLOT_Z_EXTRA
    return d, g


def schreibe(d, g):
    rack_store.save(d)
    storage.write_json(control.GEOMETRY_PATH, g)


def abstaende():
    geplant = rack_logic.slot_height_of(rack_store.load(), 1)
    gefahren = motion.rack_block(af._load_farm_geometry(), 1)["slot_gap"] + motion.SLOT_Z_EXTRA
    return geplant, gefahren


def start_erlaubt():
    async def ein():
        async with api() as c:
            jobs(1, 30.0)
            r = await start(c)
            await ende(c)
            return r
    return asyncio.run(ein())


def test_kontrolle_gleiche_abstaende_starten(anlage):
    schreibe(*kompakt(20))
    assert start_erlaubt().status_code == 200


def test_halb_gespeicherter_fachabstand_sperrt_den_start(anlage):
    """Setup → Regal schickt erst PUT /config, dann die Geometrie. Bricht es dazwischen ab (Browser zu,
    WLAN weg), plant die Farm mit 20 mm je Fach, der Arm fährt aber 16. Ein 52-mm-Druck bekommt
    3 Fächer: 60 mm geplant, 48 mm gefahren. Er stößt an die Platte darüber."""
    schreibe(*kompakt(16))
    r = ruf("PUT", "/api/rack-manager/config", json={**KOMPAKT, "slot_height_mm": 20})
    assert r.status_code == 200, r.text
    assert abstaende() == (20.0, 16.0)
    r = start_erlaubt()
    assert r.status_code == 400, f"Start mit geplant/gefahren {abstaende()} mm: {r.status_code}"


def test_abgebrochenes_zurueckholen_sperrt_den_start(anlage, monkeypatch):
    """Zurückholen schreibt erst das Regal, dann die Geometrie. Datenträger voll dazwischen."""
    schreibe(*kompakt(20))
    alt = sichern()
    schreibe(*kompakt(16))
    echt = storage.write_json

    def voll(path, data):
        if path == control.GEOMETRY_PATH:
            raise OSError(28, "No space left on device")
        return echt(path, data)
    monkeypatch.setattr(storage, "write_json", voll)
    assert zurueck(alt).status_code == 500
    monkeypatch.setattr(storage, "write_json", echt)
    if abstaende()[0] == abstaende()[1]:
        return                                      # beide oder keine: auch gut
    r = start_erlaubt()
    assert r.status_code == 400, f"Start mit geplant/gefahren {abstaende()} mm: {r.status_code}"


def test_alter_magazinzaehler_lebt_beim_umbau_nicht_auf():
    d = rack_store.default_data(3, 6)
    d.update(magazine_defaults=[4, 4, 4], magazine_counts=[4, 4, 4])
    rack_store.apply_config(d, {"rack_type": "compact", "slot_height_mm": 16})
    d["magazine_counts"] = [4, 4, 4]                  # Anlagen aus älteren Versionen behielten den Wert
    ueber = {"1": {"rack_type": "standard", "slots": 6, "slot_height_mm": 55, "content": "both"}}
    rack_store.apply_config(d, {"rack_overrides": ueber})
    assert rack_logic.magazine_slot_of(rack_logic.rack_cfg(d, 1)), d["rack_overrides"]
    assert d["magazine_counts"][0] == 0
