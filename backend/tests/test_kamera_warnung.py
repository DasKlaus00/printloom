"""Möglicher Fehldruck laut Kamera des Druckers (Versuch, ab Werk aus)."""
import asyncio

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af  # noqa: E402
from app.services import farm_help, farm_settings, hms, storage  # noqa: E402
from farm_simulator import api, bis, ende, farm, fertig, jobs, regal, start  # noqa: E402,F401

# Echte Form aus dem MQTT-Telegramm: 0C00_0300_0003_0008 und 0C00_0300_0003_0007
SPAGHETTI = {"attr": 0x0C000300, "code": 0x00030008}
SCHICHT = {"attr": 0x0C000300, "code": 0x00030007}
ANDERE = {"attr": 0x07007000, "code": 0x00030004}


@pytest.fixture
def lage(monkeypatch, tmp_path):
    lage = {"push": [], "cmd": [], "foto": 0}

    async def push(msg):
        lage["push"].append(msg)

    async def cmd(c):
        lage["cmd"].append(c)

    def foto():
        lage["foto"] += 1
    monkeypatch.setattr(af, "HMS_PATH", str(tmp_path / "hms.json"))
    monkeypatch.setattr(af, "_notify", push)
    monkeypatch.setattr(af, "_send_print_cmd", cmd)
    monkeypatch.setattr(af, "_photo_of_error", foto)
    monkeypatch.setattr(af, "_record_event", lambda *a: None)
    for k, v in {"running": True, "paused": False, "stopping": False, "error": None,
                 "error_class": None, "hms_ignore": set(), "_camera_seen": {},
                 "error_strategy": {}, "_current_job_name": "teil.3mf"}.items():
        monkeypatch.setitem(af._farm, k, v)
    return lage


def melde(*eintraege, state="RUNNING"):
    asyncio.run(af._handle_camera_warning(list(eintraege), state))


def stelle(action):
    af._farm["error_strategy"] = {"camera_warning": action}


def test_codes_werden_erkannt_und_kaputte_uebersprungen():
    codes = [c for c, _ in hms.camera_entries([None, {}, {"attr": "x"}, ANDERE, SCHICHT, SPAGHETTI])]
    assert codes == ["0C00_0300_0003_0007", "0C00_0300_0003_0008"]
    assert hms.camera_entries(None) == [] and hms.severe_entries([SPAGHETTI]) == []


def test_ab_werk_passiert_nichts(lage):
    assert farm_settings.ERROR_DEFAULTS["camera_warning"] == "ignore"
    melde(SPAGHETTI)
    assert not af._farm["paused"] and not lage["push"] and not lage["cmd"]


def test_warnen_haelt_nichts_an_und_wiederholt_sich_nicht(lage):
    stelle("warn")
    for _ in range(3):
        melde(SPAGHETTI)
    assert len(lage["push"]) == 1 and "läuft weiter" in lage["push"][0]
    assert not af._farm["paused"] and not lage["cmd"] and af._farm["error"] is None
    assert [i["code"] for i in storage.read_json(af.HMS_PATH, [])] == ["0C00_0300_0003_0008"]


def test_anhalten_pausiert_farm_und_drucker(lage):
    stelle("pause")
    melde(SCHICHT, SPAGHETTI)
    assert af._farm["paused"] and af._farm["error_class"] == "camera_warning"
    assert lage["cmd"] == ["pause"] and lage["foto"] == 1 and len(lage["push"]) == 1
    # Nach „Fortsetzen“ steht die Meldung noch an: nicht gleich wieder anhalten.
    af._farm["paused"] = False
    melde(SCHICHT, SPAGHETTI)
    assert not af._farm["paused"] and lage["cmd"] == ["pause"]


def test_drucker_haelt_schon_selbst(lage):
    stelle("pause")
    melde(SPAGHETTI, state="PAUSE")
    assert af._farm["paused"] and lage["cmd"] == []


@pytest.mark.parametrize("weg, erneut", [(30, False), (af.CAMERA_REARM_S + 1, True)])
def test_spaeterer_fehldruck_faellt_wieder_auf(lage, weg, erneut):
    stelle("warn")
    melde(SPAGHETTI)
    melde()
    af._farm["_camera_seen"]["0C00_0300_0003_0008"] -= weg
    melde(SPAGHETTI)
    assert len(lage["push"]) == (2 if erneut else 1)


@pytest.mark.parametrize("state", ["FINISH", "IDLE", "FAILED", "PREPARE"])
def test_nur_waehrend_des_drucks(lage, state):
    stelle("pause")
    melde(SPAGHETTI, state=state)
    assert not af._farm["paused"] and not lage["push"]


def test_ignorierter_code_und_schwerer_fehler_gehen_vor(lage):
    stelle("pause")
    af._farm["hms_ignore"] = {"0C00030000030008"}
    melde(SPAGHETTI)
    assert not af._farm["paused"]
    af._farm.update(hms_ignore=set(), _camera_seen={}, paused=True, error_class="hms", error="Achse")
    melde(SPAGHETTI)
    assert af._farm["error"] == "Achse" and af._farm["error_class"] == "hms"


def test_nie_mehr_als_anhalten(lage):
    assert farm_settings.ERROR_ACTIONS["camera_warning"] == ("ignore", "warn", "pause")
    assert farm_settings.problems({"error_strategy": {"camera_warning": "eject"}}, {})
    assert not farm_settings.problems({"error_strategy": {"camera_warning": "warn"}}, {})
    stelle("eject")         # z. B. aus einem fremden Profil
    melde(SPAGHETTI)
    assert not af._farm["paused"] and not lage["cmd"]
    # „Fortsetzen“ heißt hier „ich habe nachgesehen“: keine KI.
    assert "camera_warning" not in farm_help.NO_LOOK


@pytest.mark.parametrize("action", ["ignore", "warn", "pause"])
def test_ganzer_lauf(farm, monkeypatch, tmp_path, action):
    """Die Meldung kommt mitten im Druck: Bei „anhalten“ steht der Druck, und nach
    „Fortsetzen“ läuft derselbe Druck zu Ende und wird normal ausgeworfen."""
    monkeypatch.setattr(af, "HMS_PATH", str(tmp_path / "hms.json"))
    farm.druckt = 6

    def status(d):
        if d["state"] == "RUNNING":
            d["polls"] += 1
            if d["polls"] <= farm.druckt:
                return {"gcode_state": "RUNNING", "mc_percent": 50, "mc_remaining_time": 30,
                        "total_layer_num": 100, "subtask_name": d["name"], "hms": [SPAGHETTI]}
            d["state"] = "FINISH"
    farm.status_hook = status

    async def lauf():
        async with api() as c:
            regal(farm)
            jobs(1)
            storage.write_json(af.SETTINGS_PATH, {**farm_settings.DEFAULTS, "use_ams": False, "poll_interval": 1,
                                                  "error_strategy": {"camera_warning": action}})
            assert (await start(c)).status_code == 200
            if action == "pause":
                assert await bis(lambda: af._farm["paused"])
                assert await bis(lambda: farm.cmds == ["pause"])
                assert farm.drucker["state"] == "PAUSE" and af._farm["error_class"] == "camera_warning"
                fahrten = len(farm.fahrten)
                await asyncio.sleep(0.05)
                assert len(farm.fahrten) == fahrten
                assert (await c.post("/api/autofarm/pause", json={"paused": False})).status_code == 200
            assert await bis(fertig)
            assert not farm.verstoesse and len(farm.starts) == 1
            assert farm.cmds == (["pause", "resume"] if action == "pause" else [])
            assert any("Fehldruck" in t for t in farm.push) is (action != "ignore")
            await ende(c)
    asyncio.run(lauf())
