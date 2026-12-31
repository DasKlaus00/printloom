"""Vorschau vor der Nacht und Bericht am Morgen (services/night_plan.py)."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af  # noqa: E402
from app.services import forecast, night_plan, rack_store, storage  # noqa: E402

NOW = datetime(2026, 1, 10, 20, 0, tzinfo=timezone.utc)
H = 3600


def job(i, status="pending", **kw):
    return {"id": i, "fileId": i, "fileName": f"teil{i}.gcode.3mf", "status": status, "slot": "1-0",
            "object_height_mm": 20.0, "progress": 0, "remaining": 0, "plate": None, **kw}


def magazine(plates=4, slots=6):
    d = rack_store.default_data(1, slots)
    d["magazine_counts"] = [plates]
    return d


def plan(jobs, data, hours=1, spools=None, full="wait", seconds=None, **kw):
    predicted = forecast.plan(data, jobs, full=full)
    predicted["spools"] = spools or {}
    return night_plan.plan(jobs, predicted, seconds or {j["id"]: hours * H for j in jobs}, NOW, **kw)


def at(text):
    return datetime.fromisoformat(text)


def test_alles_passt():
    out = plan([job(1), job(2)], magazine())
    assert out["stop"] is None and out["unsure"] is None
    assert at(out["end"]) == NOW + timedelta(hours=2, seconds=2 * night_plan.CHANGEOVER_S)


def test_platten_zu_ende_haelt_vor_dem_naechsten_druck():
    out = plan([job(1), job(2)], magazine(plates=1))
    assert out["stop"] == {"id": 2, "kind": "no_plate", "continues": False, "trays": [],
                           "at": out["rows"][0]["end"]}
    assert out["rows"][1]["end"] is None


def test_volles_regal_nach_dem_druck_der_noch_laeuft():
    data = magazine()
    for key, entry in data["slots"].items():
        entry.update(status="done", object_height_mm=20.0)
    out = plan([job(1), job(2)], data)
    assert out["stop"]["kind"] == "no_slot" and out["stop"]["id"] == 1
    # Er druckt noch und wartet dann fertig im Drucker.
    assert out["stop"]["at"] == out["rows"][0]["end"] is not None


@pytest.mark.parametrize("full", ["defer", "skip"])
def test_volles_regal_farm_macht_weiter(full):
    data = magazine()
    for entry in data["slots"].values():
        entry.update(status="done", object_height_mm=20.0)
    out = plan([job(1)], data, full=full)
    assert out["stop"] == {"id": 1, "kind": "no_slot", "continues": True, "trays": [], "at": None}


def test_filament_reicht_nicht_und_unbekannte_restmenge():
    spools = {"1": {"state": "unknown", "trays": []}, "2": {"state": "short", "trays": ["A1"]}}
    out = plan([job(1), job(2)], magazine(), spools=spools)
    assert out["spool_unknown"] == 1
    assert out["stop"]["kind"] == "spool_short" and out["stop"]["trays"] == ["A1"]
    assert out["stop"]["at"] == out["rows"][0]["end"]


def test_unbekannte_dauer_macht_die_uhrzeit_unsicher():
    out = plan([job(1), job(2), job(3)], magazine(plates=2), seconds={1: H, 2: None, 3: H})
    assert out["unsure"] == {"id": 2, "reason": "duration"}
    assert out["rows"][0]["end"] and out["rows"][1]["end"] is None and out["end"] is None
    assert out["stop"]["kind"] == "no_plate" and out["stop"]["at"] is None


def test_unbekannte_hoehe_ist_kein_stillschweigendes_ok():
    out = plan([job(1, object_height_mm=None), job(2)], magazine())
    assert out["unsure"] == {"id": 1, "reason": "height"}
    assert out["rows"][1]["end"] is None


def test_laufender_druck_mit_restzeit_ohne_wechsel_davor():
    jobs = [job(1, "printing", remaining=30, progress=50, slot="1-1"), job(2)]
    data = magazine()
    data["slots"]["1-1"]["status"] = "printing"
    seconds = {j["id"]: night_plan.job_seconds(j, {"time_seconds": H}, {}) for j in jobs}
    out = plan(jobs, data, seconds=seconds)
    assert at(out["rows"][0]["end"]) == NOW + timedelta(minutes=30)
    assert at(out["end"]) == NOW + timedelta(minutes=90, seconds=night_plan.CHANGEOVER_S)


def test_dauer_platte_vor_historie_vor_slicer_und_laufend_nie_geschaetzt():
    meta = {"time_seconds": 100, "plate_times": {"2": 200}}
    hist = {"1": {"avg_min": 5}}
    assert night_plan.job_seconds(job(1, plate=2), meta, hist) == 200
    assert night_plan.job_seconds(job(1), meta, hist) == 300
    assert night_plan.job_seconds(job(1), meta, {}) == 100
    assert night_plan.job_seconds(job(1), {}, {}) is None
    assert night_plan.job_seconds(job(1, "printing"), meta, hist) is None
    assert night_plan.job_seconds(job(1, "printing", progress=100), meta, hist) == 0


NIGHT = [{"enabled": i != 5, "start": "22:00", "end": "06:00"} for i in range(7)]


@pytest.mark.parametrize("sched", [NIGHT, [{"enabled": True, "start": "08:00", "end": "17:30"}] * 7,
                                   [{"enabled": True, "start": "00:00", "end": "00:00"}] * 7])
def test_betriebszeit_wie_die_farm(sched, monkeypatch):
    monkeypatch.setitem(af._farm, "operating_hours_enabled", True)
    monkeypatch.setitem(af._farm, "operating_schedule", sched)
    local = datetime(2026, 3, 1, 0, 0)
    for step in range(7 * 24 * 4):
        now = local + timedelta(minutes=15 * step)
        assert night_plan._in_window(now, sched) == af._now_in_operating_window(now), now


def test_start_wartet_auf_die_betriebszeit_auch_ueber_die_zeitumstellung():
    tz = ZoneInfo("Europe/Berlin")
    sched = [{"enabled": True, "start": "06:00", "end": "07:00"}] * 7
    evening = datetime(2026, 3, 28, 20, 0, tzinfo=tz).astimezone(timezone.utc)   # Nacht zur Sommerzeit
    start = night_plan.gate_start(evening, sched, tz)
    assert start.astimezone(tz).hour == 6
    assert start - evening == timedelta(hours=9)
    assert night_plan.gate_start(evening, [{"enabled": False}] * 7, tz) is None


def test_bericht():
    ago = lambda h: (NOW - timedelta(hours=h)).isoformat()
    done = {"fileName": "a.3mf", "slot": "1-1", "status": "done", "ended_at": ago(2), "plate": None}
    completed = [done,
                 {**done, "fileName": "b.3mf", "slot": "1-2", "ended_at": ago(3)},
                 {**done, "fileName": "c.3mf", "slot": "1-0", "status": "error", "reason": "Druck fehlgeschlagen",
                  "ended_at": ago(4)},
                 {**done, "fileName": "alt.3mf", "ended_at": ago(20)}]
    slots = {"1-1": {"status": "done", "file_name": "a.3mf"}, "1-2": {"status": "free"}}
    jobs = [job(1, "error", reason="Abgebrochen"), job(2, deferred={"reason": "Regal voll"}), job(3)]
    farm = {"running": False, "stop_reason": "Notaus", "error": "x"}
    r = night_plan.report(completed, jobs, farm, slots, None, NOW)
    assert [(d["name"], d["there"]) for d in r["done"]] == [("a.3mf", True), ("b.3mf", False)]
    assert [(f["name"], f["slot"], f["reason"]) for f in r["failed"]] == [("c.3mf", None, "Druck fehlgeschlagen")]
    assert [(o["id"], o["status"], o["reason"]) for o in r["open"]] == [(1, "error", "Abgebrochen"),
                                                                        (2, "deferred", "Regal voll")]
    assert r["farm"] == {"state": "off", "stop_reason": "Notaus", "error": "x"} and r["pending"] == 2
    assert r["limited"] is True
    seen = night_plan.report(completed, [], {"running": True, "paused": True}, slots,
                             NOW - timedelta(hours=2, minutes=30), NOW)
    assert [d["name"] for d in seen["done"]] == ["a.3mf"] and not seen["failed"]
    assert seen["limited"] is False and seen["farm"]["state"] == "paused"


def test_endpunkte(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app.main import app
    client = TestClient(app)
    data = magazine(plates=1)
    rack_store.save(data)
    monkeypatch.setitem(af._farm, "jobs", [job(1), job(2)])
    before = open(rack_store.SLOTS_PATH, "rb").read()
    out = client.get("/api/autofarm/night-plan").json()
    assert out["available"] and out["stop"]["kind"] == "no_plate"
    assert out["unsure"] == {"id": 1, "reason": "duration"}      # Datei 1 gibt es nicht
    assert open(rack_store.SLOTS_PATH, "rb").read() == before
    assert client.get("/api/autofarm/night-report").json()["pending"] == 2
    for since in ("gestern", "0001-01-01T00:00", "0001-01-01T00:00+14:00", "9999-12-31T23:59-14:00"):
        assert client.get("/api/autofarm/night-report", params={"since": since}).status_code == 422, since


def test_harmloser_halt_verdeckt_den_stillstand_nicht():
    """Ein ausgelassener Druck vorne, dahinter gehen die Platten aus: Beides wird geliefert."""
    out = plan([job(1, object_height_mm=5000.0), job(2), job(3)], magazine(plates=1))
    assert out["stop"]["kind"] == "too_tall" and out["stop"]["continues"] is True
    assert out["halt"]["kind"] == "no_plate" and out["halt"]["id"] == 3
    assert plan([job(1)], magazine())["halt"] is None


@pytest.mark.parametrize("farm,estop,state", [
    ({"running": False}, False, "off"),
    ({"running": False, "stop_reason": "manual"}, False, "off"),
    ({"running": True, "paused": False}, False, "running"),
    ({"running": True, "paused": True}, False, "paused"),
    ({"running": True, "paused": True, "error_help": {"title": "Magazin leer"}}, False, "halted"),
    ({"running": True, "paused": False, "error": "Regal voll"}, False, "waiting"),
    ({"running": False, "error": "Druck fehlgeschlagen"}, False, "halted"),
    ({"running": False, "recovery": {"bed": "printing"}}, False, "halted"),
    ({"running": False, "stop_reason": "Notaus"}, False, "estop"),
    ({"running": True, "paused": False}, True, "estop"),
])
def test_zustand_der_farm(farm, estop, state):
    assert night_plan.farm_state(farm, estop)["state"] == state


def test_vorschau_nennt_den_zustand_der_farm(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    client = TestClient(app)
    rack_store.save(magazine())
    monkeypatch.setitem(af._farm, "jobs", [job(1)])
    for key in ("running", "paused", "error", "error_help", "error_class", "recovery", "stop_reason"):
        monkeypatch.setitem(af._farm, key, None)      # nichts vom Test davor
    assert client.get("/api/autofarm/night-plan").json()["farm"]["state"] == "off"
    for key, value in {"running": True, "paused": True, "error": "Magazin leer"}.items():
        monkeypatch.setitem(af._farm, key, value)
    farm = client.get("/api/autofarm/night-plan").json()["farm"]
    assert farm["state"] in ("paused", "halted") and farm["error"] == "Magazin leer"


def test_fehlgeschlagener_druck_steht_nicht_doppelt():
    ended = (NOW - timedelta(hours=1)).isoformat()
    completed = [{"fileName": "teil1.gcode.3mf", "jobId": 1, "slot": "1-0", "status": "error", "ended_at": ended}]
    jobs = [job(1, "error"), job(2, "error")]
    r = night_plan.report(completed, jobs, {"running": False}, {}, None, NOW)
    assert [(o["id"], o["listed"]) for o in r["open"]] == [(1, True), (2, False)]


def test_bericht_bei_notaus_auch_wenn_die_schleife_noch_laeuft():
    r = night_plan.report([], [], {"running": True}, {}, None, NOW, estop=True)
    assert r["farm"]["state"] == "off" and r["farm"]["stop_reason"] == "Notaus"


@pytest.mark.parametrize("farm", [
    {"running": False},
    {"running": True, "paused": False},
    {"running": True, "paused": True, "error_help": {"title": "Magazin leer"}},
])
def test_ausstehende_bestaetigung_haelt_die_farm(farm):
    out = night_plan.farm_state({**farm, "arm_check": True}, False)
    assert out["state"] == "halted" and out["title"] == "Ein anderes Printloom hat den Arm bewegt"
    assert night_plan.farm_state({**farm, "arm_check": True}, True)["state"] == "estop"


def test_bericht_entnommenes_liegt_nicht_mehr_da(monkeypatch, tmp_path):
    """Auch während der Rückgängig-Frist, und ohne dabei etwas zu schreiben."""
    from fastapi.testclient import TestClient
    from app.main import app
    data = magazine()
    data["slots"]["1-1"].update(status="done", file_name="a.3mf",
                                **{rack_store.TAKEN: {"token": "t", "magazine": False}})
    rack_store.save(data)
    path = str(tmp_path / "completed.json")
    storage.write_json(path, [{"status": "done", "fileName": "a.3mf", "slot": "1-1",
                               "ended_at": datetime.now(timezone.utc).isoformat()}])
    monkeypatch.setattr(af, "COMPLETED_PATH", path)
    before = open(rack_store.SLOTS_PATH, "rb").read()
    out = TestClient(app).get("/api/autofarm/night-report").json()
    assert [d["there"] for d in out["done"]] == [False]
    assert open(rack_store.SLOTS_PATH, "rb").read() == before
