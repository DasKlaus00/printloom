"""Gesammelte Feinjustierung: alles oder nichts, und nur auf dem Stand, den die Seite zeigt."""
import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402

from app.routers import calibration as api, control  # noqa: E402
from app.services import calibration as cal  # noqa: E402
from app.services import rack_store, storage  # noqa: E402
from test_calibration import anlage, geo, run  # noqa: E402,F401


def c(key, axis, delta, **over):
    return {"key": key, "axis": axis, "delta": delta, "rack": 1, "slot": 1, **over}


async def setup():
    return await api.teach({"key": "rack", "rack": 1, "slot": 1}, None)


def raw():
    return storage.read_json_checked(control.GEOMETRY_PATH, None)


async def refused(body, status):
    before, rack = raw(), rack_store.load()
    with pytest.raises(HTTPException) as e:
        await api.nudge_all(body)
    assert e.value.status_code == status
    assert raw() == before and rack_store.load() == rack, "nichts darf gespeichert sein"
    return e.value.detail


@run
async def test_alles_wird_gespeichert_wie_einzeln(anlage):
    r = await setup()
    start_geo, start_rack = raw(), rack_store.load()
    changes = [c("rack", "z", 0.5), c("slot", "y", -0.3, slot=4), c("grab_lift", "z", 1), c("pitch", "z", 0.2)]
    done = await api.nudge_all({"revision": r["revision"], "changes": changes})
    together = raw()
    assert done["revision"] != r["revision"]
    assert done["racks"][0]["pos"]["z"] == 362.5 and done["pitch"] == 16.2
    assert rack_store.load()["slot_height_mm"] == 16.2

    storage.write_json(control.GEOMETRY_PATH, start_geo)
    rack_store.save(start_rack)
    for one in changes:
        await api.nudge(one)
    single = raw()
    for g in (together, single):
        g.pop("calibrated")          # trägt Uhrzeiten
    assert together == single


@run
async def test_eine_ungueltige_aenderung_verwirft_alle(anlage):
    r = await setup()
    d = await refused({"revision": r["revision"], "changes": [c("rack", "z", 1), c("eject", "q", 1)]}, 400)
    assert d["index"] == 1
    d = await refused({"revision": r["revision"],
                       "changes": [c("rack", "z", 1), c("slot", "z", 9, slot=2)]}, 409)
    assert d["index"] == 1 and d["problems"][0]["code"] == "slot_trim_too_big"
    d = await refused({"revision": r["revision"],
                       "changes": [c("pitch", "z", 0.1), c("store_push", "y", 1)]}, 409)
    assert d["index"] == 1


@pytest.mark.parametrize("delta", [float("nan"), float("inf"), 0, 10.5, "x", None])
@run
async def test_grenzen_wie_beim_einzelnen(anlage, delta):
    r = await setup()
    d = await refused({"revision": r["revision"], "changes": [c("rack", "z", delta)]}, 400)
    assert d["index"] == 0
    with pytest.raises(HTTPException):
        await api.nudge(c("rack", "z", delta))


@pytest.mark.parametrize("changes", [None, [], "x", [c("rack", "z", 1)] * (api.NUDGE_ALL_MAX + 1), [1]])
@run
async def test_falsche_listen(anlage, changes):
    r = await setup()
    await refused({"revision": r["revision"], "changes": changes}, 400)


@run
async def test_fremder_stand_wird_nicht_ueberschrieben(anlage):
    r = await setup()
    await api.nudge(c("rack", "x", 1))
    d = await refused({"revision": r["revision"], "changes": [c("rack", "z", 1)]}, 409)
    assert d["problems"][0]["code"] == "stale_revision"
    await refused({"changes": [c("rack", "z", 1)]}, 400)


@run
async def test_revision_folgt_dem_regal_nicht_dem_bestand(anlage):
    first = (await setup())["revision"]
    with rack_store.edit() as d:
        d["magazine_counts"] = [3, 0, 0]
    assert api._overview()["revision"] == first
    with rack_store.edit() as d:
        rack_store.apply_config(d, {"num_racks": 2})
    assert api._overview()["revision"] != first


@run
async def test_nicht_waehrend_der_arm_vergeben_ist(anlage):
    r = await setup()
    anlage["owner"] = "Farm läuft"
    await refused({"revision": r["revision"], "changes": [c("rack", "z", 1)]}, 409)


def test_abstandsgruppen_nach_dem_stand_davor():
    """Gleicht die erste Änderung ein Regal an das andere an, zieht die zweite es nicht mit."""
    g = geo(rack_geo={"1": {"x": 50, "first_z": 362, "y_engage": 340, "slot_gap": -14},
                      "2": {"x": 300, "first_z": 362, "y_engage": 340, "slot_gap": -13.9}})
    a = cal.nudge(g, "pitch", "z", 0.1, rack=1, group_of=g)
    b = cal.nudge(a, "pitch", "z", 0.1, rack=2, group_of=g)
    assert cal.pitch_of(b, 1) == pytest.approx(16.1)
    assert cal.pitch_of(b, 2) == pytest.approx(16.2)


@run
async def test_antwort_verloren_zweiter_versuch_verschiebt_nicht_nochmal(anlage):
    r = await setup()
    body = {"revision": r["revision"], "changes": [c("rack", "z", 2)]}
    await api.nudge_all(body)
    d = await refused(body, 409)
    assert d["problems"][0]["code"] == "stale_revision"
    assert api._overview()["racks"][0]["pos"]["z"] == 364


@pytest.mark.parametrize("zweimal", [
    [c("rack", "z", 6), c("rack", "z", 6)],
    [c("grab_lift", "z", 1), c("grab_lift", "z", 1, rack=2, slot=3)],
    [c("pitch", "z", 0.1), c("pitch", "z", 0.1, rack=2)],
])
@run
async def test_doppelte_werte_werden_abgelehnt(anlage, zweimal):
    r = await setup()
    d = await refused({"revision": r["revision"], "changes": zweimal}, 409)
    assert d["index"] == 1 and d["problems"][0]["code"] == "duplicate_change"


@pytest.mark.parametrize("change", [c("pitch", "x", 0.1), c("pitch", "z", 0.1, rack=9), c("pitch", "z", 0.1, slot=99)])
@run
async def test_fachabstand_nur_z_und_nur_an_einem_regal(anlage, change):
    r = await setup()
    await refused({"revision": r["revision"], "changes": [change]}, 409)
    with pytest.raises(HTTPException):
        await api.nudge(change)


@run
async def test_antwort_gilt_fuer_das_gewaehlte_fach(anlage):
    r = await setup()
    done = await api.nudge_all({"revision": r["revision"], "changes": [c("rack", "z", 1)], "rack": 1, "slot": 5})
    assert done["path"]["rest"]["z"] == 363 - 4 * 16


@run
async def test_ganze_und_kommazahl_sind_derselbe_stand(anlage):
    await setup()
    g = raw()
    g["compact_entry_mm"] = 190
    storage.write_json(control.GEOMETRY_PATH, g)
    first = api._overview()["revision"]
    storage.write_json(control.GEOMETRY_PATH, {**g, "compact_entry_mm": 190.0})
    assert api._overview()["revision"] == first
