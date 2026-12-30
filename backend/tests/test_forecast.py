"""Vorhersage je Job: dieselben Fächer und Quellen, die die Farm danach wirklich anfährt."""
import asyncio
import copy
import re

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af  # noqa: E402
from app.services import forecast, rack_store  # noqa: E402
from farm_simulator import api, bis, ende, farm, fertig, jobs, regal, start  # noqa: E402,F401
from test_farm_gemischt import aufbau  # noqa: E402

KOMPAKT = {"rack_type": "compact", "slots_per_rack": 23, "slot_height_mm": 16, "compact_clearance_mm": 8,
           "compact_top_open": True}


def job(i, hoehe=20.0, **kw):
    return {"id": i, "status": "pending", "slot": "1-0", "object_height_mm": hoehe, **kw}


def original(regale=1, magazin=(4,)):
    d = rack_store.default_data(regale, 6)
    d["magazine_counts"] = list(magazin)
    return d


def ziele(p):
    return [j["slot"] or j["reason"] for j in p["jobs"]]


@pytest.mark.parametrize("anlage", ["magazin", "ohne_magazin", "gemischt", "kompakt"])
def test_die_farm_faehrt_die_vorhergesagten_faecher_an(farm, anlage):
    if anlage == "gemischt":
        aufbau(farm)
    elif anlage == "kompakt":
        d = rack_store.default_data(3, 6)
        rack_store.apply_config(d, KOMPAKT)
        rack_store.place_empty_plates(d, 18)
        rack_store.save(d)
        aufbau_geo(farm)
        farm.kompakt = {1, 2, 3}
        farm.faecher = {f"3-{f}": "leer" for f in range(1, 19)}
        farm.magazin = {}
    else:
        regal(farm, magazin=anlage == "magazin")
    jobs(3)
    for j, hoehe in zip(af._farm["jobs"], (20.0, 40.0, 30.0)):
        j["object_height_mm"] = hoehe

    async def ablauf():
        async with api() as c:
            vorher = rack_store.load()
            plan = (await c.get("/api/autofarm/forecast")).json()
            assert rack_store.load() == vorher
            # Die Farm misst jede Datei neu; die Testdatei ist immer gleich hoch.
            echt = {j["id"]: j["object_height_mm"] for j in af._farm["jobs"]}

            async def messen(job_):
                return {"object_height_mm": echt[job_["id"]], "layerHeightMm": 0.2,
                        "print_height_mm": echt[job_["id"]], "height_exact": True}
            af_messen, af._measure_job = af._measure_job, messen
            try:
                assert (await start(c)).status_code == 200
                assert await bis(lambda: fertig() or af._farm["paused"], 20)
                assert not af._farm["paused"], af._farm["error"]
                await ende(c)
            finally:
                af._measure_job = af_messen
            return plan
    plan = asyncio.run(asyncio.wait_for(ablauf(), 60))
    assert farm.verstoesse == []

    def gefahren(wort):
        return ["-".join(m.groups()) for n in farm.fahrten
                if (m := re.match(wort + r".*rack (\d+) slot (\d+)", n))]
    assert [j["slot"] for j in plan["jobs"]] == gefahren("Store")
    assert [j["source"] for j in plan["jobs"]] == gefahren("Grab")
    assert plan["missing_plates"] == plan["no_slot"] == 0


def aufbau_geo(w):
    from app.routers import control
    from app.services import storage
    storage.write_json(control.GEOMETRY_PATH, {
        "gripper": "magnet", "racks": 3, "machine_limits": {"x": 1150, "y": 350, "z": 400},
        "compact_entry_mm": 120, "calibrated": {f"rack:{r}": {"at": "x"} for r in (1, 2, 3)},
        "storage": {"first_z_flat": 358, "slot_gap": -14, "y_engage": 335},
        "rack_geo": {str(r): {"x": 43 + 289.5 * (3 - r), "first_z": 358, "slot_gap": -14} for r in (1, 2, 3)}})


def test_hoher_druck_ragt_in_die_faecher_darueber():
    p = forecast.plan(original(), [job(1, 150.0), job(2, 20.0)])
    assert p["jobs"][0]["slot"] == "1-1" and p["jobs"][0]["covers"] == ["1-2", "1-3"]
    assert p["jobs"][1]["slot"] == "1-5"      # Fach 4: zu wenig Luft über 150 mm


def test_voll_wartet_und_danach_ist_offen():
    d = original(magazin=(9,))
    p = forecast.plan(d, [job(i, 100.0) for i in range(1, 6)])
    assert ziele(p) == ["1-1", "1-4", "rack_full", "after_full", "after_full"] and p["no_slot"] == 3
    p = forecast.plan(d, [job(1, 200.0), job(2, 200.0), job(3, 20.0)], full="defer")
    assert ziele(p)[1:] == ["rack_full", "1-6"]


def test_zu_hoch_braucht_keine_platte_und_von_hand_kein_fach():
    d = original(magazin=(2,))
    p = forecast.plan(d, [job(1, 900.0), job(2, 180.0), job(3)], limit_mm=140,
                      height_of=lambda j: j["object_height_mm"])
    assert ziele(p) == ["by_hand", "by_hand", "1-1"]
    p = forecast.plan(d, [job(1, 900.0), job(2), job(3)])
    assert ziele(p) == ["too_tall", "1-1", "1-2"] and p["missing_plates"] == 0


def test_platten_reichen_nicht():
    p = forecast.plan(original(magazin=(1,)), [job(1), job(2), job(3)])
    assert [j["plate"] for j in p["jobs"]] == [True, False, False] and p["missing_plates"] == 2
    p = forecast.plan(original(magazin=(1,)), [job(1), job(2)], plate_ready=True)
    assert p["missing_plates"] == 0 and p["jobs"][0]["source"] is None


def test_laufender_druck_behaelt_sein_fach():
    d = original()
    d["slots"]["1-3"].update(status="printing", object_height_mm=80.0)
    vorher = copy.deepcopy(d)
    p = forecast.plan(d, [job(1, 80.0, status="done", slot="1-1"), job(2, 80.0, status="printing", slot="1-3"), job(3)],
                      plate_ready=True)
    assert [(j["id"], j["slot"]) for j in p["jobs"]] == [(2, "1-3"), (3, "1-1")]
    assert p["jobs"][0]["covers"] == ["1-4"] and p["jobs"][1]["source"] == "1-7"
    assert d == vorher


def test_unbekannte_hoehe_ist_nicht_flach():
    p = forecast.plan(original(), [job(1, None), job(2)])
    assert ziele(p) == ["height_unknown", "1-1"]


def test_ueberragte_faecher_je_bauart():
    d = original()
    d["slots"]["1-1"].update(status="done", object_height_mm=150.0)
    d["slots"]["1-5"].update(status="free", object_height_mm=150.0)
    assert forecast.covered(d) == {"1-2": "1-1", "1-3": "1-1"}
    k = rack_store.default_data(1, 6)
    rack_store.apply_config(k, KOMPAKT)
    k["slots"]["1-5"].update(status="done", object_height_mm=40.0)      # Fach 1 ist oben
    assert forecast.covered(k) == {"1-4": "1-5", "1-3": "1-5"}


def test_ohne_regal_datei_leer(farm):
    assert af.get_forecast()["jobs"] == []


def test_unlesbare_hoehe_sperrt_alles_darueber_und_leeres_fach_stuerzt_nicht_ab():
    d = original()
    d["slots"]["1-2"].update(status="done", object_height_mm="kaputt")
    d["slots"]["1-1"] = None
    assert set(forecast.covered(d)) == {"1-3", "1-4", "1-5", "1-6"}
    assert forecast.covers(d, "1-2", 0.0) == []


def test_die_antwort_nennt_die_strategie():
    assert forecast.plan(original(), [job(1)], full="stop")["full"] == "stop"
