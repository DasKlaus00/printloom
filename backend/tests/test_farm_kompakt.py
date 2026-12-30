"""Kompakt-Regale in der ganzen Farm: leere Platten von unten holen, Drucke unter die leeren Platten.

Aufbau wie an einer echten Anlage: 22 Fächer zu 16 mm, Fach 1 oben. Die Welt prüft bei jeder Fahrt
mit, was der Arm im engen Regal berühren würde (`eng`)."""
import asyncio
import re

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af, control  # noqa: E402
from app.services import rack_logic, rack_store, start_checks, storage  # noqa: E402
from farm_simulator import api, bis, ende, farm, fertig, jobs, start  # noqa: E402,F401

SPR, PITCH = 22, 16


def aufbau(w, regale, platten, **path):
    d = rack_store.default_data(3, 6)
    rack_store.apply_config(d, {"num_racks": regale, "slots_per_rack": SPR, "slot_height_mm": PITCH,
                                "rack_type": "compact", "compact_clearance_mm": 8, "compact_top_open": True})
    for r in platten:
        for f in platten[r]:
            d["slots"][f"{r}-{f}"]["empty_plate"] = True
            w.faecher[f"{r}-{f}"] = "leer"
    rack_store.save(d)
    storage.write_json(control.GEOMETRY_PATH, {
        "gripper": "magnet", "racks": regale, "compact_entry_mm": 120, "compact_path": {"on": True, **path},
        "machine_limits": {"x": 1150, "y": 400, "z": 380},
        "storage": {"x_unclamp": 43, "y_engage": 342, "first_z_flat": 350, "slot_gap": -14, "rack_x_gap": 289.5},
        "calibrated": {f"rack:{r}": {"at": "x", "slot": 1, "compact": True} for r in range(1, regale + 1)},
        "use_gcode": {op: True for op in ("grab", "store", "place", "eject", "open_door", "close_door")}})
    w.kompakt, w.druckt, w.hoehe = set(range(1, regale + 1)), 1, 20.0


def eng(w, name):
    """Unter der Platte, die geholt wird, liegt kein Druck, unter dem Ablagefach gar nichts; ein
    Druck braucht außerdem seine Höhe samt Zuschlag nach oben."""
    m = re.match(r"(Grab|Store) rack (\d+) slot (\d+)", name)
    if not m:
        return
    op, r, f = m[1], m[2], int(m[3])
    # Eine leere Platte direkt unter der geholten ist erlaubt: So griff die Farm bis v1.1.103 immer.
    if w.faecher.get(f"{r}-{f + 1}", "leer" if op == "Grab" else None) not in (("leer",) if op == "Grab" else (None,)):
        w.nein(f"{name}: direkt darunter liegt {w.faecher[f'{r}-{f + 1}']}")
    if op == "Grab":
        for tiefer in range(f + 1, SPR + 1):
            if w.faecher.get(f"{r}-{tiefer}") == "druck":
                if tiefer - rack_logic.compact_span(w.hoehe, {"slot_height_mm": PITCH, "compact_clearance_mm": 8,
                                                              "rack_type": "compact"}) <= f:
                    w.nein(f"{name}: Druck aus {r}-{tiefer} reicht bis dicht darunter")
                break
    elif w.arm == "druck":
        span = -(-int(w.hoehe + 8) // PITCH)
        belegt = [k for k in (f"{r}-{f - i}" for i in range(1, span)) if k in w.faecher]
        if belegt:
            w.nein(f"{name}: {belegt} im Weg")


def fahrten(w, was):
    return [m[1] + "-" + m[2] for n in w.fahrten if (m := re.match(was + r" rack (\d+) slot (\d+)", n))]


def lauf(w, n, zwischen=None, hoehe=20.0):
    jobs(n, hoehe)
    w.hoehe = hoehe

    async def ablauf():
        async with api() as c:
            async def vor(name):
                eng(w, name)
                if zwischen:
                    await zwischen(c, name)
            w.vor_fahrt = vor
            r = await start(c)
            assert r.status_code == 200, r.text
            assert await bis(lambda: fertig() or af._farm["paused"], 60)
            stand = af._farm["paused"], af._farm["error"]
            await ende(c)
            return stand
    return asyncio.run(asyncio.wait_for(ablauf(), 90))


def test_platten_von_unten_drucke_von_oben(farm):
    aufbau(farm, 3, {3: range(1, 13)})
    assert lauf(farm, 12) == (False, None)
    assert farm.verstoesse == []
    assert fahrten(farm, "Grab") == [f"3-{f}" for f in range(12, 0, -1)]
    assert fahrten(farm, "Store")[:3] == ["1-1", "1-3", "1-5"]


def test_druck_unter_leere_platten_greifen_und_weiter_ablegen(farm):
    aufbau(farm, 1, {1: range(1, 11)})
    assert lauf(farm, 5) == (False, None)
    assert farm.verstoesse == []
    assert fahrten(farm, "Grab") == ["1-10", "1-9", "1-8", "1-7", "1-6"]
    # Fach 10 ist geholt, 9 die unterste leere, 10 bleibt frei, der Druck braucht 11 und 12
    assert fahrten(farm, "Store") == ["1-12", "1-14", "1-16", "1-18", "1-20"]


def test_nachlegen_waehrend_drucke_darunter_liegen(farm):
    """Drucke in 5 und 7. Nachgelegt wird in 1 bis 3; 3 liegt dicht über dem Druck aus Fach 5."""
    aufbau(farm, 1, {1: range(1, 4)})
    dicht = []

    async def nachlegen(c, name):
        if len(fahrten(farm, "Grab")) == 3 and not dicht:
            assert [k for k, v in farm.faecher.items() if v == "druck"] == ["1-5", "1-7"]
            for f in (1, 2, 3):
                r = await c.put(f"/api/rack-manager/slots/1-{f}", json={"empty_plate": True})
                assert r.status_code == 200, r.text
                farm.faecher[f"1-{f}"] = "leer"
            dicht.append((await c.get("/api/rack-manager/")).json()["magazine_count"])
    pausiert, grund = lauf(farm, 6, nachlegen)
    assert farm.verstoesse == [] and dicht == [2]
    # 2 und 1 holt er noch, an die in Fach 3 geht er nicht, sondern hält an und sagt warum.
    assert fahrten(farm, "Grab") == ["1-3", "1-2", "1-1", "1-2", "1-1"] and len(farm.starts) == 5
    assert pausiert and "dicht über einem Druck" in grund


def test_platte_ueber_einem_druck_geht_wieder_wenn_er_weg_ist():
    d = rack_store.default_data(1, 6)
    rack_store.apply_config(d, {"num_racks": 1, "slots_per_rack": SPR, "slot_height_mm": PITCH,
                                "rack_type": "compact", "compact_clearance_mm": 8, "compact_top_open": True})
    d["slots"]["1-3"]["empty_plate"] = True
    d["slots"]["1-5"].update(status="done", object_height_mm=20)
    assert rack_logic.empty_plate_count(d) == 0 and rack_logic.compact_plate_source(d) is None
    d["slots"]["1-5"].update(status="free", object_height_mm=None)
    assert rack_logic.plate_source(d) == (1, 3, False)


def test_druck_ohne_hoehe_kommt_nicht_unter_leere_platten(farm):
    aufbau(farm, 1, {1: range(1, 11)})
    d = rack_store.load()
    assert rack_logic.store_slot(d, 0) is None
    assert rack_logic.store_slot(d, 20) == "1-13"


@pytest.mark.parametrize("hub, darf", [(5, True), (12, True), (12.5, False)])
def test_zu_grosser_hub_unter_der_naechsten_platte_startet_nicht(farm, hub, darf):
    aufbau(farm, 1, {1: range(1, 11)}, grab_out=hub)
    jobs(1)

    async def ablauf():
        async with api() as c:
            r = await start(c)
            if r.status_code == 200:
                await bis(lambda: fertig() or af._farm["paused"], 30)
                await ende(c)
            return r
    r = asyncio.run(asyncio.wait_for(ablauf(), 60))
    assert (r.status_code == 200) is darf, r.text
    assert darf or "hebt beim Holen zu hoch an" in r.text


def test_api_nennt_die_naechste_platte(farm):
    aufbau(farm, 3, {3: range(1, 13), 2: range(1, 3)})

    async def frage():
        async with api() as c:
            return (await c.get("/api/rack-manager/")).json()["next_plate"]
    assert asyncio.run(frage()) == [3, 12]
    aufbau(farm, 3, {})
    assert asyncio.run(frage()) is None


def test_pruefung_gilt_nur_wo_leere_platten_liegen(farm):
    aufbau(farm, 1, {1: [1]}, grab_out=14)
    g, d = control._load_geometry(), rack_store.load()
    assert start_checks.lift_problems(g, d) and start_checks.lift_problems(g, d, {"store"}) == []
