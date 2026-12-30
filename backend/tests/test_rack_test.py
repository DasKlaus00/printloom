"""„Greifen testen“ direkt am Fach (/control/ottoeject/rack-test).

Ein Tipp aufs Fach ohne neue Auswahl, darum strenger als die Kalibrierung: nur bei stehender
Farm (auch eine Pause zählt nicht), nur aus einem Fach mit eingetragener leerer Platte, nur mit
sicher leerem Greifer. Zurückgelegt wird nur dorthin, woher die Platte eben kam."""
import asyncio
import functools

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402

from app.routers import autofarm, control  # noqa: E402
from app.services import ottoeject_motion as motion, rack_store, storage  # noqa: E402

RACK = {"num_racks": 2, "slots_per_rack": 23, "rack_type": "compact", "slot_height_mm": 16}


def run(fn):
    @functools.wraps(fn)
    def inner(*a, **k):
        return asyncio.run(fn(*a, **k))
    return inner


class Arm:
    ip_address, port, is_active = "arm.invalid", 7125, True


class Db:
    def __init__(self, arm):
        self.arm = arm

    def query(self, *_a):
        return self

    def filter(self, *_a):
        return self

    def first(self):
        return self.arm


@pytest.fixture
def anlage(tmp_path, monkeypatch):
    monkeypatch.setattr(control, "GEOMETRY_PATH", str(tmp_path / "geo.json"))
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    with rack_store.edit() as d:
        rack_store.apply_config(d, RACK)
        d.setdefault("slots", {})["2-23"] = {"status": "free", "empty_plate": True}
    storage.write_json(control.GEOMETRY_PATH, {
        "gripper": "magnet", "holder": "compact", "compact_entry_mm": 200,
        "storage": {"slot_gap": -14, "y_engage": 335, "first_z_flat": 362},
        "limits": {"x": [0, 1000], "y": [0, 400], "z": [0, 400]}})
    st = {"pos": [50.0, 5.0, 362.0, 0], "sent": [], "owner": None, "arm": Arm()}

    async def objects(_klipper, _query):
        return {"toolhead": {"position": st["pos"], "homed_axes": "xyz"}, "idle_timeout": {"state": "Ready"}}

    async def fire(_url, script):
        st["sent"].append(script)
        return False
    monkeypatch.setattr(control, "_arm_objects", objects)
    monkeypatch.setattr(control, "_fire_moonraker_script", fire)
    monkeypatch.setattr(control, "_klipper", lambda *_a, **_k: st["arm"])
    monkeypatch.setattr(autofarm, "motion_owner", lambda *a, **k: st["owner"])
    monkeypatch.setattr(control, "_rack_test_from", None)
    for key, value in (("_hand_plate", False), ("arm", {"holding": "none"}),
                       ("running", False), ("paused", False)):
        monkeypatch.setitem(autofarm._farm, key, value)
    st["db"] = Db(st["arm"])
    return st


async def fahre(st, op="grab", rack=2, slot=23):
    return await control.run_rack_test({"op": op, "rack": rack, "slot": slot}, st["db"])


def stand(st, rack=2, slot=23):
    return control.rack_test_state(rack, slot, st["db"])


async def abgelehnt(st, text, **kw):
    with pytest.raises(HTTPException) as e:
        await fahre(st, **kw)
    assert e.value.status_code == 409 and e.value.detail == text
    assert not st["sent"]


@run
async def test_greift_und_legt_in_dasselbe_fach_zurueck(anlage):
    assert stand(anlage) == {"grab": None, "store": control.RACK_TEST_NOT_HELD, "held": False}
    await fahre(anlage)
    assert autofarm._farm["_hand_plate"] and len(anlage["sent"]) == 1
    assert stand(anlage)["held"] and stand(anlage)["store"] is None
    assert stand(anlage)["grab"] == autofarm.GRIPPER_BY_HAND
    await fahre(anlage, "store")
    assert not autofarm._farm["_hand_plate"] and len(anlage["sent"]) == 2
    assert not stand(anlage)["held"]
    # Die Buchhaltung bleibt: Die Platte liegt wieder, wo sie eingetragen ist.
    assert rack_store.load()["slots"]["2-23"]["empty_plate"]


@pytest.mark.parametrize("paused", [False, True])
@run
async def test_farm_laeuft_oder_ist_pausiert(anlage, paused):
    autofarm._farm.update(running=True, paused=paused)
    assert stand(anlage)["grab"] == control.RACK_TEST_FARM
    await abgelehnt(anlage, control.RACK_TEST_FARM)


@run
async def test_nur_aus_einem_fach_mit_leerer_platte(anlage):
    await abgelehnt(anlage, control.RACK_TEST_NO_PLATE, slot=22)
    with rack_store.edit() as d:
        d["slots"]["2-23"]["status"] = "done"
    await abgelehnt(anlage, control.RACK_TEST_BUSY_SLOT)


@pytest.mark.parametrize("rack, slot", [(3, 1), (2, 24), (2, -1)])
@run
async def test_fach_das_es_nicht_gibt(anlage, rack, slot):
    await abgelehnt(anlage, control.RACK_TEST_NO_SLOT, rack=rack, slot=slot)


@run
async def test_greifer_nicht_sicher_leer(anlage):
    autofarm._farm["arm"] = {"holding": "unknown"}
    await abgelehnt(anlage, autofarm.GRIPPER_UNCLEAR)


@run
async def test_notaus_und_anderer_ablauf(anlage):
    anlage["owner"] = "Stresstest läuft — erst stoppen"
    await abgelehnt(anlage, anlage["owner"])
    anlage["arm"].is_active = False
    await abgelehnt(anlage, control.NOTAUS_AKTIV)


@run
async def test_umgebautes_regal_erst_einmessen(anlage):
    g = storage.read_json(control.GEOMETRY_PATH)
    storage.write_json(control.GEOMETRY_PATH, {**g, "remeasure": [2]})
    await abgelehnt(anlage, control.RACK_TEST_REMEASURE)


@run
async def test_zu_wenig_platz_zur_platte_darueber(anlage, monkeypatch):
    with rack_store.edit() as d:
        d["slots"]["2-22"] = {"status": "free", "empty_plate": True}
    monkeypatch.setattr(control.start_checks, "fits_under_plate", lambda *a, **k: False)
    assert "zu hoch an" in stand(anlage)["grab"]
    with pytest.raises(HTTPException):
        await fahre(anlage)
    assert not anlage["sent"]


@run
async def test_zuruecklegen_nur_nach_dem_eigenen_griff(anlage):
    autofarm._farm["_hand_plate"] = True          # anderswo gegriffen: Herkunft unbekannt
    await abgelehnt(anlage, control.RACK_TEST_NOT_HELD, op="store")


@run
async def test_zuruecklegen_nicht_nach_anderer_fahrt(anlage):
    await fahre(anlage)
    autofarm.hand_move()
    assert stand(anlage)["store"] == control.RACK_TEST_MOVED
    with pytest.raises(HTTPException):
        await fahre(anlage, "store")
    assert len(anlage["sent"]) == 1


@run
async def test_steckt_der_arm_noch_im_fach_faehrt_er_erst_heraus(anlage):
    anlage["pos"][1] = 340.0
    await fahre(anlage)
    assert len(anlage["sent"]) == 2 and "G1 X" not in anlage["sent"][0]


@pytest.mark.parametrize("body", [{"op": "eject", "rack": 2, "slot": 23}, {"op": "grab", "rack": "x", "slot": 1},
                                  {"op": "grab", "rack": True, "slot": 1}, {}])
@run
async def test_ungueltige_eingaben(anlage, body):
    with pytest.raises(HTTPException) as e:
        await control.run_rack_test(body, anlage["db"])
    assert 400 <= e.value.status_code < 500 and not anlage["sent"]


@run
async def test_abfrage_hat_keine_nebenwirkung(anlage):
    vorher = rack_store.load()
    stand(anlage)
    assert rack_store.load() == vorher and not anlage["sent"] and not autofarm._farm["_hand_plate"]
    assert motion.real_racks(motion.merge_defaults(storage.read_json(control.GEOMETRY_PATH)))
