"""Unabhängige Abnahme „von Hand abgelegte Drucke“ (Arbeitsbaum nach 5044ba0). Rot heißt: Befund.

Die Vorgaben 1 bis 5 stehen an den Abschnitten. Ein fälschlich freies Fach ist eine Kollision."""
import asyncio
import copy

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af, calibration as api, control  # noqa: E402
from app.services import calibration as cal, rack_logic, rack_store, storage  # noqa: E402
from farm_simulator import SCHLAF, api as http, bis, ende, farm, jobs, regal, start  # noqa: E402,F401


@pytest.fixture
def stand(farm, monkeypatch):
    """Simulator-Farm plus alle Merker, die hand_store und der Neustart lesen."""
    for k, v in (("_hand_plate", False), ("_bed_load", None), ("bed_print", None), ("plate_after", None),
                 ("hand_moved", False), ("_storing", None), ("_rack_todo", None), ("_cycle", None),
                 ("_waits_for_print", False)):
        monkeypatch.setitem(af._farm, k, v)
    regal(farm)
    return farm


def neustart(jobliste=None):
    """Prozess neu: nur die Dateien bleiben."""
    af._farm.update(recovery=None, _hand_plate=False, arm=dict(af._ARM_EMPTY), bed="empty", needs_home=False,
                    _storing=None, _rack_todo=None, bed_print=None, plate_after=None, running=False,
                    paused=False, paused_by=None, stopping=False)
    af._farm.pop("_bed_load", None)
    af._farm.pop("_bed_job", None)
    if jobliste is not None:
        af._farm["jobs"] = copy.deepcopy(jobliste)
    af._init_recovery()
    af._lock_interrupted_store()


def status(fach):
    return rack_store.load()["slots"][fach]["status"]


def gesperrte():
    return {k for k, s in rack_store.load()["slots"].items() if s["status"] == "locked"}


def belegte_ziele(hoehe=20.0):
    """Alle Fächer, die die Fachwahl nacheinander noch vergäbe (samt Böden darüber)."""
    data, belegt = rack_store.load(), set()
    while (ziel := rack_logic.store_slot(data, hoehe)):
        data["slots"][ziel].update(status="done", object_height_mm=hoehe)
        belegt.add(ziel)
    return belegt


WEGE = ["taste", "einzelschritt", "makro", "eigener_gcode"]


async def ablegen(weg, c, monkeypatch, fach=2):
    if weg == "taste":
        return await c.post("/api/control/ottoeject/op", json={"op": "store", "rack": 1, "slot": fach})
    if weg == "makro":
        return await c.post("/api/control/macro", json={"macro_name": f"STORE_TO_SLOT_{fach}"})
    if weg == "eigener_gcode":
        return await c.post("/api/control/klipper/gcode",
                            json={"gcode": f"G90\nSTORE_TO_RACK RACK=1 SLOT={fach}"})

    # Einzelschritt der Kompakt-Kalibrierung: nur Lageabfrage und Punktrechnung sind ersetzt.
    async def lage(_db):
        return {"x": 0, "y": 0, "z": 0}
    monkeypatch.setattr(api, "_arm_position", lage)
    monkeypatch.setattr(cal, "step_script", lambda *a, **k: ("G1 Y10", {"id": "push"}))
    monkeypatch.setattr(api, "_check_script", lambda *a: None)
    return await c.post("/api/control/ottoeject/calibration/step",
                        json={"op": "store", "index": 1, "rack": 1, "slot": fach})


# ── 1: Ablegen von Hand über jeden Weg, hoher Druck ──────────────────────────
@pytest.mark.parametrize("weg", WEGE)
def test_1_jeder_weg_sperrt_ziel_und_boeden_darueber(stand, monkeypatch, weg):
    jobs(1, hoehe=130.0)
    af._farm["arm"] = {"holding": "printed", "from": "", "job_id": 1}

    async def lauf():
        async with http() as c:
            r = await ablegen(weg, c, monkeypatch)
            assert r.status_code == 200, r.text
    asyncio.run(lauf())
    assert status("1-2") == "locked"
    assert rack_store.load()["slots"]["1-2"]["object_height_mm"] == 130
    # 130 mm in 50er-Fächern ragt von 1-2 bis 1-4
    assert not belegte_ziele() & {"1-2", "1-3", "1-4"}


def test_1_kompaktregal_hoher_druck(stand):
    with rack_store.edit() as d:
        rack_store.apply_config(d, {"rack_type": "compact", "slots_per_rack": 23, "slot_height_mm": 16,
                                    "num_racks": 1, "magazine_slot": 0})
    jobs(1, hoehe=100.0)
    af._farm["arm"] = {"holding": "printed", "from": "", "job_id": 1}
    af.hand_store(["1-10"])
    data = rack_store.load()
    assert data["slots"]["1-10"]["status"] == "locked"
    assert {f"1-{n}" for n in range(4, 10)} <= set(rack_logic.compact_covered(data))
    assert not belegte_ziele() & {f"1-{n}" for n in range(4, 11)}


def test_1_befund_bereits_gesperrtes_fach_bekommt_die_hoehe_nicht(stand):
    """Fach ist schon gesperrt (ohne Höhe), jemand legt trotzdem den 130-mm-Druck hinein."""
    jobs(1, hoehe=130.0)
    with rack_store.edit() as d:
        d["slots"]["1-2"]["status"] = "locked"
    af._farm["arm"] = {"holding": "printed", "from": "", "job_id": 1}
    af.hand_store(["1-2"])
    assert not belegte_ziele() & {"1-3", "1-4"}, "Druck ragt hinein, Fächer darüber gelten als frei"


def test_1_befund_vermerk_farmdruck_geht_nach_neustart_verloren(stand, monkeypatch):
    """Absturz im Druck, Neustart, „Greifer ist leer“ getippt. Danach holt jemand den Druck mit
    den Pfeiltasten aus dem Drucker und legt ihn mit „Ablegen“ ab."""
    jobs(1, hoehe=40.0)
    storage.write_json(af.STATE_PATH, {"running": True, "arm": dict(af._ARM_EMPTY), "bed": "printing",
                                       "bed_job_id": 1})
    neustart()

    async def lauf():
        await af.dismiss_recovery({"arm_cleared": True, "bed_cleared": False})
        async with http() as c:
            r = await ablegen("taste", c, monkeypatch)
            assert r.status_code == 200, r.text
    asyncio.run(lauf())
    assert af._farm["bed"] == "printing"
    assert status("1-2") == "locked", "Farmdruck von Hand abgelegt, Fach gilt als frei"


# ── 1 und 3: Absturz bei jeder Fahrt eines echten Farmlaufs ──────────────────
def aufzeichnen(welt, magazin):
    """Ein Lauf mit zwei Jobs und einer Pause; vor jeder Fahrt und im Druck wird der Stand
    der Dateien festgehalten."""
    regal(welt, magazin=magazin)
    bilder = []

    def bild(name, arm):
        bilder.append({"name": name, "arm": arm, "state": storage.read_json(af.STATE_PATH, {}),
                       "rack": rack_store.load(), "jobs": copy.deepcopy(af._farm["jobs"])})

    async def vor(name):
        bild(name, welt.arm)
    welt.vor_fahrt = vor

    async def lauf():
        async with http() as c:
            jobs(2)
            assert (await start(c)).status_code == 200
            assert await bis(lambda: welt.drucker["state"] == "RUNNING")
            bild("Druck läuft", welt.arm)
            assert (await c.post("/api/autofarm/pause", json={"paused": True})).status_code == 200
            for _ in range(20):
                await SCHLAF(0.003)
            assert (await c.post("/api/autofarm/pause", json={"paused": False})).status_code == 200
            assert await bis(lambda: sum(j["status"] == "done" for j in af._farm["jobs"]) == 2, 20)
            await ende(c)
    asyncio.run(lauf())
    welt.vor_fahrt = None
    return bilder


def herstellen(b):
    rack_store.save(copy.deepcopy(b["rack"]))
    storage.write_json(af.STATE_PATH, b["state"])
    neustart(b["jobs"])


BEIDES = {"arm_cleared": True, "bed_cleared": True}


@pytest.mark.parametrize("magazin", [True, False])
def test_2_ganzer_lauf_mit_pause_sperrt_nichts(stand, magazin):
    bilder = aufzeichnen(stand, magazin)
    assert any(b["name"].startswith("Store rack") for b in bilder)
    assert not gesperrte() and not stand.verstoesse, stand.verstoesse
    assert [k for k, s in rack_store.load()["slots"].items() if s["status"] == "done"] == ["1-1", "1-2"]


@pytest.mark.parametrize("magazin", [True, False])
def test_3_absturz_ohne_druck_am_greifer_gibt_das_fach_frei(stand, magazin):
    falsch, geprueft = [], 0
    for b in aufzeichnen(stand, magazin):
        if b["arm"] == "druck" or b["name"].startswith(("Store rack", "Removing")):
            continue
        herstellen(b)
        if not af._farm.get("recovery"):
            continue
        davor = gesperrte()
        asyncio.run(af.dismiss_recovery(BEIDES))
        geprueft += 1
        rest = [k for k, s in rack_store.load()["slots"].items() if s["status"] == "printing"]
        if rest or gesperrte() - davor:
            falsch.append((b["name"], b["state"].get("arm", {}).get("holding"), rest, sorted(gesperrte() - davor)))
    assert geprueft >= 4
    assert not falsch, f"(Fahrt, Greifer laut Stand, noch reserviert, neu gesperrt): {falsch}"


@pytest.mark.parametrize("magazin", [True, False])
def test_1_absturz_beim_einlagern_dann_woanders_abgelegt(stand, monkeypatch, magazin):
    bild = next(b for b in aufzeichnen(stand, magazin) if b["name"].startswith("Store rack 1 slot 1"))
    herstellen(bild)
    assert status("1-1") == "locked"

    async def lauf():
        async with http() as c:
            r = await ablegen("eigener_gcode", c, monkeypatch, fach=5)
            assert r.status_code == 200, r.text
        await af.dismiss_recovery(BEIDES)
    asyncio.run(lauf())
    assert {"1-1", "1-5"} <= gesperrte()


# ── 2: Einmessen mit leerer Platte ───────────────────────────────────────────
@pytest.mark.parametrize("weg", WEGE)
def test_2_einmessen_ohne_druck_sperrt_nichts(stand, monkeypatch, weg):
    async def lauf():
        async with http() as c:
            r = await ablegen(weg, c, monkeypatch)
            assert r.status_code == 200, r.text
    asyncio.run(lauf())
    assert not gesperrte()


def test_2_liegt_ein_farmdruck_im_drucker_wird_vorsichtshalber_gesperrt(stand, monkeypatch):
    """Farm gestoppt, ihr Druck liegt noch im Drucker, der Greifer ist leer: Einmessen mit
    einer leeren Platte. Printloom kann sie nicht von dem Druck unterscheiden, den jemand mit den
    Pfeiltasten geholt hat. Eine Sperre zu viel löst man im Rack Manager, ein Fach zu wenig
    wäre ein Zusammenstoß."""
    jobs(1)
    af._farm.update(bed="printing", _bed_load={"job": 1, "mm": 20.0})

    async def lauf():
        async with http() as c:
            r = await ablegen("taste", c, monkeypatch)
            assert r.status_code == 200, r.text
    asyncio.run(lauf())
    assert gesperrte() == {"1-2"}


# ── 4: Der Drucker hält selbst an ────────────────────────────────────────────
def test_4_lange_pause_eine_meldung_kein_falscher_stillstand(stand, monkeypatch):
    """Echte Schwellen (SELF_PAUSE_S, Wächter 5 min); die Zeit der Schleife wird vorgespult."""
    storage.write_json(af.SETTINGS_PATH, {**storage.read_json(af.SETTINGS_PATH, {}), "progress_stall_min": 5})
    lage = {"state": "RUNNING", "polls": 0}

    def druckerstatus(d):
        if d["state"] in ("PREPARE", "RUNNING", "PAUSE"):
            d["state"] = lage["state"]
            lage["polls"] += 1
            return {"gcode_state": d["state"], "mc_percent": 40, "mc_remaining_time": 30,
                    "total_layer_num": 100, "subtask_name": d["name"], "hms": []}
    stand.status_hook = druckerstatus

    def pausen():
        return sum("hat angehalten" in z for z in af._farm["log"])

    def stillstand():
        return sum("Stillstand erkannt" in str(p) for p in stand.push)

    async def abfragen(n=4):
        ziel = lage["polls"] + n
        assert await bis(lambda: lage["polls"] >= ziel)

    async def lauf():
        loop = asyncio.get_running_loop()
        echt, versatz = loop.time, [0.0]
        monkeypatch.setattr(loop, "time", lambda: echt() + versatz[0])

        async def vor(sekunden):
            versatz[0] += sekunden
            await abfragen()
        async with http() as c:
            jobs(1)
            assert (await start(c)).status_code == 200
            await abfragen()
            for runde in (1, 2):
                lage["state"] = "PAUSE"
                await abfragen()
                await vor(af.SELF_PAUSE_S - 30)
                assert pausen() == runde - 1, "zu früh gemeldet"
                await vor(40)
                assert pausen() == runde
                await vor(8 * 3600)                     # über Nacht
                assert pausen() == runde and stillstand() == 0 and not af._farm["paused"]
                lage["state"] = "RUNNING"               # gleicher Prozentstand
                await abfragen()
                await vor(4 * 60)
                assert stillstand() == 0 and not af._farm["paused"], "Wächter löst nach der Pause falsch aus"
            assert sum("hat angehalten" in str(p) for p in stand.push) == 2
            versatz[0] += 2 * 60                        # Gegenprobe: der Wächter lebt noch (und pausiert)
            assert await bis(lambda: stillstand() == 1)
            await ende(c)
    asyncio.run(lauf())


# ── 5: „Platte am Greifer“ übersteht den Neustart ────────────────────────────
def blockiert():
    return bool(af._farm.get("_hand_plate"))


@pytest.mark.parametrize("hinweis_offen", [False, True])
@pytest.mark.parametrize("befehl", ["GRAB_FROM_RACK RACK=1 SLOT=1", "EJECT_FROM_BAMBULAB_X_ONE_C"])
def test_5_vermerk_uebersteht_zwei_neustarts(stand, hinweis_offen, befehl):
    if hinweis_offen:
        storage.write_json(af.STATE_PATH, {"running": True, "arm": dict(af._ARM_EMPTY), "bed": "printing"})
    neustart()
    assert bool(af._farm.get("recovery")) == hinweis_offen

    async def lauf():
        async with http() as c:
            r = await c.post("/api/control/klipper/gcode", json={"gcode": befehl})
            assert r.status_code == 200, r.text
    asyncio.run(lauf())
    for _ in range(2):
        neustart()
        assert blockiert()
    if hinweis_offen:
        assert af._farm["recovery"], "Absturz-Hinweis verloren"
    asyncio.run(api.gripper_empty())
    neustart()
    assert not blockiert()
