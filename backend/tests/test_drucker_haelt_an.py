"""Hält der Drucker selbst an (Spule leer, Pause am Gerät), meldet sich die Farm einmal, wartet
mit und macht weiter, sobald er weiterdruckt."""
import asyncio

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af  # noqa: E402
from farm_simulator import SCHLAF, api as http, bis, ende, farm, jobs, regal, start  # noqa: E402,F401


def test_eine_meldung_je_pause(farm, monkeypatch, tmp_path):
    monkeypatch.setattr(af, "HMS_PATH", str(tmp_path / "hms.json"))
    monkeypatch.setattr(af, "SELF_PAUSE_S", 0.0)
    lage = {"state": "PAUSE", "polls": 0}

    def status(d):
        if d["state"] in ("PREPARE", "RUNNING", "PAUSE"):
            d["state"] = lage["state"]
            lage["polls"] += 1
            return {"gcode_state": d["state"], "mc_percent": 40, "mc_remaining_time": 30,
                    "total_layer_num": 100, "subtask_name": d["name"], "hms": []}
    farm.status_hook = status

    def gemeldet():
        return sum("hat angehalten" in z for z in af._farm["log"])

    async def lauf():
        async with http() as c:
            regal(farm)
            jobs(1)
            assert (await start(c)).status_code == 200
            assert await bis(lambda: gemeldet() == 1)
            stand = lage["polls"]
            assert await bis(lambda: lage["polls"] > stand + 5)
            assert gemeldet() == 1 and not af._farm["paused"]           # nur einmal, Farm wartet mit
            assert sum("hat angehalten" in str(p) for p in farm.push) == 1
            lage["state"] = "RUNNING"
            stand = lage["polls"]
            assert await bis(lambda: lage["polls"] > stand + 3)
            lage["state"] = "PAUSE"                                     # neue Pause, neue Meldung
            assert await bis(lambda: gemeldet() == 2)
            await c.post("/api/autofarm/pause", json={"paused": True})
            stand = lage["polls"]
            for _ in range(60):                                         # die Schleife muss die Pause sehen
                await SCHLAF(0.003)
            assert lage["polls"] <= stand + 2          # höchstens die laufende Runde
            await c.post("/api/autofarm/pause", json={"paused": False})
            assert await bis(lambda: gemeldet() == 3)                   # Fortsetzen half nicht
            farm.status_hook = None                                     # druckt fertig
            farm.drucker["state"] = "RUNNING"
            assert await bis(lambda: af._farm["completed_jobs"] >= 1 if "completed_jobs" in af._farm
                             else "1-1" in farm.faecher)
            assert not farm.verstoesse
            await ende(c)
    asyncio.run(lauf())
