"""Belastungsprobe A: Abbruch, Neustart, Pause und Störung an jeder Stelle des Ablaufs."""
import asyncio
import os

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af  # noqa: E402
from app.services import rack_store, storage  # noqa: E402
import farm_simulator  # noqa: E402
from farm_simulator import api, bis, faecher, farm, fertig, jobs, regal, start  # noqa: E402,F401
from test_farm_laeuft_weiter import angehalten, druecke, karte, lauf, neustart, strategie, weiter  # noqa: E402

# Jede Stelle dauert Minuten: sonst jede dritte, alles mit PRINTLOOM_FULL_SWEEP=1.
SCHRITT = 1 if os.environ.get("PRINTLOOM_FULL_SWEEP") else 3
KLASSEN_HAND = ("confirm_both_empty", "confirm_gripper_empty", "confirm_bed_empty")


def raeume(farm):
    """Der Mensch nimmt von Hand alles aus Greifer und Drucker, sieht jedes gesperrte Fach nach."""
    if farm.drucker["state"] in ("RUNNING", "PREPARE", "PAUSE"):
        farm.drucker["state"] = "FAILED"
    farm.arm = farm.bett = None


def regal_nachsehen(farm):
    with rack_store.edit() as d:
        for k, s in d["slots"].items():
            if s["status"] == "locked":
                s["status"] = "done" if k in farm.faecher and farm.faecher[k] == "druck" else "free"
                s["empty_plate"] = farm.faecher.get(k) == "leer"
            elif s["empty_plate"] and farm.faecher.get(k) != "leer":
                s["empty_plate"] = False
        for r in (1, 2):
            if farm.magazin:
                d["magazine_counts"][r - 1] = farm.magazin[r]


def buchung_stimmt(farm):
    """Kein Fach, in dem etwas liegt, darf als frei gelten."""
    f = faecher()
    return [k for k in farm.faecher if f[k]["status"] in ("free", "ready") and not f[k]["empty_plate"]]


async def durch(c, farm, sek=8.0):
    """Bis alles gedruckt ist; hält die Farm an, macht der Mensch, was die Karte sagt."""
    for _ in range(12):
        await bis(lambda: fertig() or af._farm["paused"] or not af._farm["running"], sek)
        if not af._farm["paused"]:
            return
        h = await karte(c)
        a = next((x for x in KLASSEN_HAND if x in (h or {}).get("actions", [])), None)
        if a:
            raeume(farm)
            assert (await druecke(c, a)).status_code == 200
        regal_nachsehen(farm)
        r = await weiter(c)
        assert r.status_code == 200, (r.text, h)


@pytest.mark.parametrize("magazin", [True, False])
@pytest.mark.parametrize("wann", ["vor", "nach"])
@pytest.mark.parametrize("n", range(1, 11, SCHRITT))
def test_neustart_bei_jeder_fahrt(farm, magazin, wann, n):
    regal(farm, magazin)
    jobs(2)
    lage = {"i": 0, "tot": asyncio.Event()}
    fahre = farm.fahre

    async def vor(name):
        lage["i"] += 1
        if lage["i"] == n:
            if wann == "nach":
                fahre(name)
            lage["tot"].set()
            await asyncio.Event().wait()
    farm.vor_fahrt = vor

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(lage["tot"].is_set)
            await neustart()
            farm.vor_fahrt = None
            falsch = buchung_stimmt(farm)
            assert not falsch, f"belegt, gilt als frei: {falsch}"
            if af._farm["recovery"]:
                r = await start(c)
                assert (r.status_code == 409) == af._plate_left(), r.text
                if af._farm["running"]:
                    await farm_simulator.ende(c)
                raeume(farm)
                assert (await c.post("/api/autofarm/recovery/dismiss", json={})).status_code == 200
            regal_nachsehen(farm)
            await c.post("/api/autofarm/queue/reset-failed")
            r = await start(c)
            assert r.status_code == 200, r.text
            await durch(c, farm)
            assert fertig(), (af._farm["log"][:6], af._farm["error"])
            await farm_simulator.ende(c)
    lauf(ablauf())
    assert farm.verstoesse == [] and buchung_stimmt(farm) == []


@pytest.mark.parametrize("magazin", [True, False])
@pytest.mark.parametrize("art", ["abgelehnt", "weg_vorher", "weg_nachher", "haengt_vorher", "haengt_nachher"])
@pytest.mark.parametrize("n", range(1, 11, SCHRITT))
def test_stoerung_bei_jeder_fahrt(farm, magazin, art, n):
    regal(farm, magazin)
    jobs(2)
    z = {"i": 0}

    def stoer(name):
        z["i"] += 1
        return art if z["i"] == n else None
    farm.stoerung = stoer

    async def ablauf():
        async with api() as c:
            await start(c)
            await durch(c, farm)
            assert fertig(), (af._farm["log"][:6], af._farm["error"])
            assert buchung_stimmt(farm) == [], af._farm["log"][:15]
            await farm_simulator.ende(c)
    lauf(ablauf())
    assert farm.verstoesse == []


@pytest.mark.parametrize("ausgang", ["neustart", "stopp", "pause", "notaus"])
@pytest.mark.parametrize("n", range(1, 9, SCHRITT))
def test_plattentausch_nach_fehldruck_unterbrochen(farm, ausgang, n):
    """„Platte tauschen“ gedrückt, dann passiert bei der n-ten Fahrt danach etwas."""
    regal(farm)
    jobs(1)
    strategie(print_failed="pause")
    lage = {"scharf": False, "i": 0, "da": asyncio.Event(), "los": asyncio.Event()}

    def status(d):
        if len(farm.starts) == 1 and d["state"] == "RUNNING" and d["polls"] >= 2:
            d["state"] = "FAILED"
    farm.status_hook = status

    async def vor(name):
        if lage["scharf"]:
            lage["i"] += 1
            if lage["i"] == n:
                lage["da"].set()
                await lage["los"].wait()
    farm.vor_fahrt = vor

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(angehalten("print_failed"))
            lage["scharf"] = True
            assert (await druecke(c, "swap_plate")).status_code == 200
            assert await bis(lage["da"].is_set)
            if ausgang == "neustart":
                await neustart()
            elif ausgang == "stopp":
                await c.post("/api/autofarm/stop")
            elif ausgang == "notaus":
                await c.post("/api/control/emergency-stop")
            else:
                await c.post("/api/autofarm/pause", json={"paused": True})
            lage["scharf"] = False
            lage["los"].set()
            if ausgang == "pause":
                await asyncio.sleep(0.1)
                fahrten = len(farm.fahrten)
                for _ in range(40):
                    await asyncio.sleep(0.004)
                assert len(farm.fahrten) == fahrten, "fährt in der Pause"
                await weiter(c)
            else:
                assert await bis(lambda: not af._farm["running"])
                assert buchung_stimmt(farm) == [], af._farm["log"][:12]
                if ausgang == "notaus":
                    assert (await c.post("/api/control/resume")).json()["success"]
                raeume(farm)
                if af._plate_left() or af._farm["recovery"]:
                    await c.post("/api/autofarm/recovery/dismiss", json={})
                regal_nachsehen(farm)
                await c.post("/api/autofarm/queue/reset-failed")
                r = await start(c)
                assert r.status_code == 200, r.text
            await durch(c, farm)
            assert fertig(), (af._farm["log"][:6], af._farm["error"])
            assert any(j["status"] == "done" for j in af._farm["jobs"]), af._farm["jobs"]
            await farm_simulator.ende(c)
    lauf(ablauf())
    assert farm.verstoesse == [] and buchung_stimmt(farm) == []
