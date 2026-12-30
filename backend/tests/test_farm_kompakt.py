"""Kompakt-Regale in der ganzen Farm: leere Platten von unten holen, Drucke unter die leeren Platten.

Aufbau wie an einer echten Anlage: 22 Fächer zu 16 mm, Fach 1 oben. Die Welt prüft bei jeder Fahrt
mit, was der Arm im engen Regal berühren würde (`eng`)."""
import asyncio
import json
import re

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af, control  # noqa: E402
from app.services import rack_logic, rack_store, start_checks, storage  # noqa: E402
from farm_simulator import api, bis, ende, farm, fertig, jobs, start  # noqa: E402,F401
from test_farm_laeuft_weiter import _echter_status, druckt, neustart  # noqa: E402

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
    """Direkt unter der Platte, die geholt wird, und unter dem Ablagefach liegt nichts; ein
    Druck braucht außerdem seine Höhe samt Zuschlag nach oben."""
    m = re.match(r"(Grab|Store) rack (\d+) slot (\d+)", name)
    if not m:
        return
    op, r, f = m[1], m[2], int(m[3])
    if f"{r}-{f + 1}" in w.faecher:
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


@pytest.mark.parametrize("altbestand", [False, True])
def test_nachlegen_waehrend_drucke_darunter_liegen(farm, altbestand):
    """Drucke in 5 und 7. Nachgelegt wird in 1 bis 3; 3 liegt dicht über dem Druck aus Fach 5."""
    aufbau(farm, 1, {1: range(1, 4)})
    dicht = []

    async def nachlegen(c, name):
        if len(fahrten(farm, "Grab")) == 3 and not dicht:
            assert [k for k, v in farm.faecher.items() if v == "druck"] == ["1-5", "1-7"]
            r = await c.put("/api/rack-manager/slots/1-3", json={"empty_plate": True})
            assert r.status_code == 400 and "dicht darunter" in r.text
            for f in (1, 2):
                r = await c.put(f"/api/rack-manager/slots/1-{f}", json={"empty_plate": True})
                assert r.status_code == 200, r.text
                farm.faecher[f"1-{f}"] = "leer"
            if altbestand:                      # trotzdem dort eingetragen
                d = rack_store.load()
                d["slots"]["1-3"]["empty_plate"] = True
                rack_store.save(d)
                farm.faecher["1-3"] = "leer"
            dicht.append((await c.get("/api/rack-manager/")).json()["magazine_count"])
    pausiert, grund = lauf(farm, 6, nachlegen)
    assert farm.verstoesse == [] and pausiert
    if altbestand:                              # an 3 kommt er nicht, 2 und 1 liegen direkt darüber
        assert dicht == [0] and "dicht über einem Druck" in grund
        assert fahrten(farm, "Grab") == ["1-3", "1-2", "1-1"] and len(farm.starts) == 3
    else:
        assert dicht == [2] and "Keine leeren Platten" in grund
        assert fahrten(farm, "Grab") == ["1-3", "1-2", "1-1", "1-2", "1-1"] and len(farm.starts) == 5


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


def leeres(regale=1, **platten):
    d = rack_store.default_data(regale, 6)
    rack_store.apply_config(d, {"num_racks": regale, "slots_per_rack": SPR, "slot_height_mm": PITCH,
                                "rack_type": "compact", "compact_clearance_mm": 8, "compact_top_open": True})
    for r, faecher in platten.items():
        for f in faecher:
            d["slots"][f"{r[1:]}-{f}"]["empty_plate"] = True
    return d


def test_unter_leere_platten_erst_wenn_sonst_nirgends_platz_ist():
    d = leeres(3, r1=range(1, 6))
    assert rack_logic.store_slot(d, 20) == rack_logic.compact_store_slot(d, 20) == "2-1"
    for r in (2, 3):
        d["slots"][f"{r}-{SPR}"].update(status="done", object_height_mm=20)
    assert rack_logic.store_slot(d, 20) == rack_logic.compact_store_slot(d, 20) == "1-8"


def test_gesperrtes_fach_unter_der_platte():
    d = leeres(r1=[2, 5])
    d["slots"]["1-6"]["status"] = "locked"
    assert rack_logic.plate_source(d) == (1, 2, False) and rack_logic.empty_plate_count(d) == 1
    assert rack_logic.compact_tight(d) == [(1, 5)]


# Der Druck (20 mm = 2 Fächer) soll nach Fach 10, belegt also 10 und 9. In 11 senkt sich der Magnet
# ab. Eine Platte in 8 stört das Einlagern nicht, der Arm holt sie nur nicht, solange der Druck liegt.
@pytest.mark.parametrize("fach, zu", [(7, None), (8, None), (9, "1-9"), (11, "1-11"), (12, None)])
def test_nachgelegt_zwischen_reservieren_und_einlagern(farm, fach, zu):
    aufbau(farm, 1, {1: [fach]})
    assert af._blocked_above({"slot": "1-10", "object_height_mm": 20.0}) == zu


def test_druck_direkt_ueber_dem_druck_stoert_nicht():
    d = leeres()
    d["slots"]["1-8"].update(status="done", object_height_mm=20)
    assert rack_logic.compact_store_blocked(d, 1, 10, 20) is None


def test_zuruecklegen_nicht_dicht_ueber_einen_druck(farm, monkeypatch):
    aufbau(farm, 1, {})
    d = rack_store.load()
    d["slots"]["1-10"].update(status="done", object_height_mm=20)
    rack_store.save(d)
    monkeypatch.setitem(af._farm, "running", False)
    monkeypatch.setitem(af._farm, "needs_home", False)
    for fach, geht in ((7, True), (8, False), (9, False)):
        monkeypatch.setitem(af._farm, "arm", {"holding": "empty", "from": f"1-{fach}"})
        assert (af._return_target()[0] == f"1-{fach}") is geht


def test_platte_verschwindet_waehrend_der_referenzfahrt(farm):
    """Nachgelegt, fortgesetzt, und während der Referenzfahrt nimmt jemand die Platte wieder heraus:
    Der Arm griffe sonst in Fach 1-1, wo nichts liegt."""
    aufbau(farm, 1, {})
    jobs(1)

    def marke(an):
        d = rack_store.load()
        d["slots"]["1-4"]["empty_plate"] = an
        rack_store.save(d)

    async def ablauf():
        async with api() as c:
            weg = []

            async def vor(name):
                if name == "OTTOEJECT_HOME" and rack_store.load()["slots"]["1-4"]["empty_plate"]:
                    marke(False)
                    weg.append(name)
            r = await start(c)
            assert r.status_code == 200, r.text
            assert await bis(lambda: af._farm["paused"], 30)
            marke(True)
            farm.vor_fahrt = vor
            assert (await c.post("/api/autofarm/pause", json={"paused": False})).status_code == 200
            assert await bis(lambda: weg and af._farm["paused"], 30)
            await ende(c)
    asyncio.run(asyncio.wait_for(ablauf(), 80))
    assert fahrten(farm, "Grab") == [] and farm.verstoesse == []


@pytest.mark.parametrize("hub, darueber, darf", [(14, True, False), (14, False, True), (5, True, True)])
def test_einzelner_griff_prueft_den_hub(farm, hub, darueber, darf):
    aufbau(farm, 1, {1: [4, 5] if darueber else [5]}, grab_out=hub)
    g, d = control._load_geometry(), rack_store.load()
    text = start_checks.grab_problem(control._motion.merge_defaults(g), d, "grab", 1, 5)
    assert (text is None) is darf

    async def griff():
        async with api() as c:
            return await c.post("/api/control/ottoeject/op", json={"op": "grab", "rack": 1, "slot": 5})
    r = asyncio.run(griff())
    assert (r.status_code == 409 and "hebt beim Holen zu hoch an" in r.text) is not darf, r.text


def test_feinkorrektur_eines_fachs_zaehlt_beim_hub(farm):
    aufbau(farm, 1, {1: [4, 5]}, grab_out=11)
    g, d = control._load_geometry(), rack_store.load()
    assert start_checks.grab_problem(g, d, "grab", 1, 5) is None
    g["slot_trim"] = {"1-4": {"z": -2}}
    if control._motion.slot_position(g, 1, 4)[2] == control._motion.slot_position(control._load_geometry(), 1, 4)[2]:
        pytest.fail("Schlüsselform der Feinkorrektur stimmt nicht")
    assert start_checks.grab_problem(g, d, "grab", 1, 5)


def test_stapel_ueber_einer_eingeklemmten_platte_bleibt_liegen():
    """Drei Drucke entnommen (Fächer 1 bis 3 gelten als leere Platten), in Fach 4 liegt noch einer:
    Platte 2 zu holen hieße, zwischen zwei Platten hineinzufahren."""
    d = leeres(3, r1=[1, 2, 3], r2=[1, 2])
    d["slots"]["1-4"].update(status="done", object_height_mm=5)
    assert sorted(rack_logic.compact_pickable(d)) == [(2, 1), (2, 2)] and rack_logic.plate_source(d)[:2] == (2, 2)
    assert sorted(rack_logic.compact_tight(d)) == [(1, 1), (1, 2), (1, 3)]


def test_anhaengen_unter_leeren_platten_erst_wenn_sonst_nirgends_platz_ist():
    """Ein Druck liegt schon unter den leeren Platten von Regal 1. Wird Regal 2 frei, geht der
    nächste dorthin; ist es voll, kommt er unter den ersten, aber nur mit bekannter Höhe."""
    d = leeres(2)
    for f in range(1, 6):
        d["slots"][f"1-{f}"]["empty_plate"] = True
    d["slots"]["1-8"].update(status="done", object_height_mm=20)
    assert rack_logic.store_slot(d, 20) == "2-1"
    d["slots"]["2-22"].update(status="done", object_height_mm=20)
    assert rack_logic.store_slot(d, 20) == "1-10"
    assert not rack_logic.store_slot(d, None)


def test_leere_platte_nicht_ueber_ein_gesperrtes_fach(farm):
    aufbau(farm, 1, {})
    d = rack_store.load()
    d["slots"]["1-10"]["status"] = "locked"
    assert rack_store.place_empty_plates(d, 9)[-1] == "1-11"        # 9 bleibt frei
    assert not d["slots"]["1-9"]["empty_plate"] and len(rack_logic.compact_pickable(d)) == 9
    d = rack_store.load()
    d["slots"]["1-10"]["status"] = "locked"
    rack_store.save(d)

    async def ablauf():
        async with api() as c:
            r = await c.put("/api/rack-manager/slots/1-9", json={"empty_plate": True})
            assert r.status_code == 400 and "darunter ist belegt" in r.text
            assert (await c.put("/api/rack-manager/slots/1-8", json={"empty_plate": True})).status_code == 200
    asyncio.run(ablauf())


def test_platz_unter_der_untersten_leeren_platte_bleibt_trotz_gesperrtem_fach():
    """Gesperrtes Fach zwischen leeren Platten: Anhängen darunter geht nicht (dort liegt eine
    leere Platte), unter der untersten ist aber Platz."""
    d = leeres(1)
    for f in (*range(1, 9), 11):
        d["slots"][f"1-{f}"]["empty_plate"] = True
    d["slots"]["1-10"]["status"] = "locked"
    assert rack_logic.store_slot(d, 20) == "1-14"


@pytest.mark.parametrize("weg", ["control", "lift", "in", "front"])
def test_handgriff_und_einmessen_sehen_die_platte_darunter(farm, monkeypatch, weg):
    """Von Hand wird nur die gewählte Platte geholt, die darunter bleibt liegen."""
    aufbau(farm, 1, {1: [5, 6]}, grab_out=5, grab_below=5)
    d = rack_store.load()
    d.update(compact_gripper_mm=12, compact_headroom_mm=80)
    rack_store.save(d)
    from app.routers import calibration as api_cal
    gefahren = []

    async def pos(_db):
        return {"x": 0.0, "y": 0.0, "z": 0.0}

    async def fahre(*a, **k):
        gefahren.append(a)
    monkeypatch.setattr(api_cal, "_arm_position", pos)
    monkeypatch.setattr(api_cal, "_run", fahre)
    monkeypatch.setattr(api_cal, "_check_script", lambda *a: None)
    monkeypatch.setattr(api_cal.cal, "sets_down", lambda *a: False)
    monkeypatch.setattr(api_cal.cal, "step_script", lambda *a, **k: ("G1", {"id": weg, "y": 0}))

    async def griff():
        async with api() as c:
            if weg == "control":
                return await c.post("/api/control/ottoeject/op", json={"op": "grab", "rack": 1, "slot": 5})
            return await c.post("/api/control/ottoeject/calibration/step", json={"op": "grab", "rack": 1, "slot": 5, "index": 1})
    r = asyncio.run(griff())
    assert r.status_code == 409 and "Fach 1-6" in r.text, r.text
    assert gefahren == [] and farm.fahrten == []


def test_nach_dem_umbuchen_faehrt_store_ins_neue_fach(farm, monkeypatch):
    aufbau(farm, 1, {1: range(1, 4)}, grab_out=5)
    alt, stand = [], {}
    echt = af._eject_gates

    async def davor(device):
        """Während des Drucks ist oben ein Druck dazugekommen: Die Reservierung passt nicht mehr."""
        await echt(device)
        if not alt:
            slot = af._farm["jobs"][0]["slot"]
            rack, fach = slot.split("-")
            with rack_store.edit() as d:
                d["slots"][f"{rack}-{int(fach) - 1}"].update(status="locked", object_height_mm=None)
            alt.append(slot)
    monkeypatch.setattr(af, "_eject_gates", davor)

    async def zwischen(c, name):
        if name.startswith("Removing") and not stand:
            stand["zustand"] = storage.read_json(af.STATE_PATH)["slot"]
            stand["liste"] = storage.read_json(af.QUEUE_PATH, {})
            stand["regal"] = {k: s["status"] for k, s in rack_store.load()["slots"].items()}
            stand["job"] = af._farm["jobs"][0]["slot"]
    assert lauf(farm, 1, zwischen) == (False, None)
    neu = stand["job"]
    assert neu != alt[0] and fahrten(farm, "Store") == [neu.replace("-", "-")]
    assert farm.verstoesse == []
    # Schon vor der Fahrt steht das neue Fach in allem, was einen Neustart überlebt.
    assert stand["zustand"] == neu and f'"{neu}"' in json.dumps(stand["liste"])
    assert (stand["regal"][neu], stand["regal"][alt[0]]) == ("printing", "free")
    assert rack_store.load()["slots"][neu]["status"] == "done"


def _reservierung_stoeren(monkeypatch):
    """Vor dem Auswerfen liegt oben ein Druck dazu: Die Farm muss umbuchen. → [altes Fach]"""
    alt, echt = [], af._eject_gates

    async def davor(device):
        await echt(device)
        if not alt:
            slot = next(j["slot"] for j in af._farm["jobs"] if j["status"] != "done")
            rack, fach = slot.split("-")
            with rack_store.edit() as d:
                d["slots"][f"{rack}-{int(fach) - 1}"].update(status="locked", object_height_mm=None)
            alt.append(slot)
    monkeypatch.setattr(af, "_eject_gates", davor)
    return alt


def test_neustart_nach_dem_umbuchen_kennt_das_neue_fach(farm, monkeypatch):
    aufbau(farm, 1, {1: range(1, 4)}, grab_out=5)
    alt = _reservierung_stoeren(monkeypatch)
    jobs(1)
    farm.hoehe = 20.0

    async def ablauf():
        haengt = asyncio.Event()

        async def vor(name):
            if name.startswith("Removing"):
                haengt.set()
                await asyncio.Event().wait()         # die Fahrt kommt nie zurück: Neustart
        farm.vor_fahrt = vor
        async with api() as c:
            assert (await start(c)).status_code == 200
            await asyncio.wait_for(haengt.wait(), 30)
            neu = af._farm["jobs"][0]["slot"]
            await neustart()
            return neu
    neu = asyncio.run(asyncio.wait_for(ablauf(), 60))
    slots = rack_store.load()["slots"]
    assert neu != alt[0] and af._farm["jobs"][0]["slot"] == neu
    assert af._farm["recovery"]["slot"] == neu
    assert (slots[neu]["status"], slots[alt[0]]["status"]) == ("printing", "free")


def test_uebernommener_druck_bucht_um_und_faehrt_ins_neue_fach(farm, monkeypatch):
    aufbau(farm, 1, {1: range(1, 4)}, grab_out=5)
    jobs(1)
    farm.hoehe = 20.0
    _echter_status(farm)

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(druckt(farm), 30)
            await neustart()
            alt = _reservierung_stoeren(monkeypatch)
            r = await c.post("/api/autofarm/recovery/adopt")
            assert r.status_code == 200, r.text
            farm.lange = False
            assert await bis(lambda: fahrten(farm, "Store") or af._farm["paused"], 30)
            neu = next(k for k, s in rack_store.load()["slots"].items()
                       if s["status"] in ("printing", "done"))
            await ende(c)
            return alt[0], neu
    alt, neu = asyncio.run(asyncio.wait_for(ablauf(), 60))
    assert neu != alt and fahrten(farm, "Store") == [neu]
