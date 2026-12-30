"""Funde der Bestandsprüfung Farm-Zyklus (23.12.2026).

Je Fund ein Test, der ohne die Korrektur fehlschlägt: doppelter Start, Bett-Tor,
Fahrten nach Hänger/Abbruch und in der Pause, Pause-Zielzustand, Fach beim
abgebrochenen Einlagern, altes FINISH, Magazin-Zähler, Auto-Abschaltung,
HMS „überspringen", Kompakt-Regal ohne Einlege-Punkt, Höhe aus der Datei.
"""
import asyncio

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi import HTTPException  # noqa: E402

from height_mock import nichts_messbar  # noqa: E402
from app.routers import autofarm as af  # noqa: E402
from app.services import power, rack_store  # noqa: E402

_ECHTES_SLEEP = asyncio.sleep


class Drucker:
    id, name = 2, "X1C"
    ip_address, serial_number, access_code = "10.0.0.5", "00M00A000000000", "12345678"


class DB:
    """Sitzung mit genau einem Drucker (echte Form: nur die gelesenen Felder)."""

    def query(self, *a):
        class Q:
            def filter(self, *a, **kw):
                return self

            def first(self):
                return Drucker()
        return Q()

    def expunge(self, obj):
        pass

    def close(self):
        pass


def _job(**kw):
    kw.setdefault("id", 7)
    kw.setdefault("slot", "1-0")
    return af.JobIn(fileId=3, fileName="teil.3mf", **kw).model_dump()


@pytest.fixture(autouse=True)
def stand(monkeypatch, tmp_path):
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    monkeypatch.setattr(af, "STATE_PATH", str(tmp_path / "farm_state.json"))
    monkeypatch.setattr(af, "QUEUE_PATH", str(tmp_path / "queue.json"))
    monkeypatch.setattr(af, "_notaus_aktiv", lambda: False)
    monkeypatch.setattr(af, "_record_event", lambda *a, **kw: None)

    async def nichts(*a, **kw):
        return None
    monkeypatch.setattr(af, "_notify", nichts)
    for key, val in {"running": False, "paused": False, "stopping": False, "idle": False,
                     "log": [], "log_en": [], "error": None, "bed": "empty", "jobs": [],
                     "needs_home": False, "stop_reason": None, "recovery": None,
                     "_queue_broken": None, "_sent_print": None, "geometry": None,
                     "arm": {"holding": "none", "from": "", "job_id": None}}.items():
        monkeypatch.setitem(af._farm, key, val)
    for key, val in {"running": False}.items():
        monkeypatch.setitem(af._stress, key, val)
    monkeypatch.setattr(af, "_stress_task", None)


@pytest.fixture
def schnell(monkeypatch):
    async def sleep(_=0, *a):
        await _ECHTES_SLEEP(0)
    monkeypatch.setattr(af.asyncio, "sleep", sleep)


def _regal(**extra):
    data = rack_store.default_data(2, 6)
    data.update({"slot_height_mm": 50, "magazine_slot": 7, "magazine_counts": [1, 2]})
    data.update(extra)
    rack_store.save(data)


# ── 1: nur ein Start ────────────────────────────────────────────────────────

@pytest.fixture
def start(monkeypatch):
    _regal()
    monkeypatch.setattr(af, "_read_checked", lambda path, default, expect=dict: {
        **default, "schema_version": af.SEQ_SCHEMA_VERSION,
        "seq_new": [], "seq_next": [{"type": "send_file"}, {"type": "wait_print"}]})
    for name in ("_assert_released", "_assert_printer_geometry", "_assert_moon_ready",
                 "_assert_overrides_absolute", "_assert_compact_entry", "_assert_bed_width_known"):
        monkeypatch.setattr(af, name, lambda *a, **kw: None, raising=False)

    async def langsam(*a, **kw):
        await _ECHTES_SLEEP(0.02)

    async def nichts(*a, **kw):
        return None
    monkeypatch.setattr(af, "_assert_arm_idle_for_start", langsam)
    monkeypatch.setattr(af, "_assert_printer_idle_for_start", langsam)
    monkeypatch.setattr(af, "_run_farm", nichts)
    monkeypatch.setattr(af, "_run_stress_test", nichts)
    monkeypatch.setattr(af, "_stress_plan", lambda **kw: {"plate_count": 1, "moves": [{}]})


def _codes(*starts):
    async def lauf():
        return await asyncio.gather(*[s() for s in starts], return_exceptions=True)
    return sorted(e.status_code if isinstance(e, HTTPException) else 200
                  for e in asyncio.run(lauf()))


def _farm_start():
    return af.start_farm(af.StartRequest(bambu_id=2))


def test_zwei_farm_starts_nur_einer_kommt_durch(start):
    assert _codes(_farm_start, _farm_start) == [200, 409]


def test_farm_und_stresstest_gleichzeitig_nur_einer(start):
    assert _codes(_farm_start, af.start_stress_test) == [200, 409]


def test_stresstest_gilt_sofort_als_laufend(start):
    async def lauf():
        await af.start_stress_test()
        return af._stress["running"]
    assert asyncio.run(lauf()) is True


# ── 2: Bett-Merker ──────────────────────────────────────────────────────────

def test_bett_bleibt_belegt_wenn_der_drucker_noch_druckte(monkeypatch, schnell):
    lage = {"state": "RUNNING"}
    pausen = []

    async def halten(error, push, **kw):
        pausen.append(error)
        if len(pausen) == 1:
            lage["state"] = "FINISH"          # Fortsetzen, danach ist der Druck fertig
        else:
            raise RuntimeError("Gestoppt")
    monkeypatch.setattr(af.printer_guard, "live_state", lambda d: lage["state"])
    monkeypatch.setattr(af, "_hold_until_resumed", halten)
    af._farm["bed"] = "printing"
    with pytest.raises(RuntimeError, match="Gestoppt"):
        asyncio.run(af._printer_gate(Drucker(), "Platte einlegen", need_bed_empty=True))
    assert len(pausen) == 2 and af._farm["bed"] == "printing"


# ── 3: keine Fahrt nach Hänger oder Force-Reset ─────────────────────────────

@pytest.fixture
def lauf(monkeypatch, schnell):
    _regal()
    makros = []

    async def makro(name, _recover=True):
        makros.append(name)

    async def nichts(*a, **kw):
        return None
    monkeypatch.setattr(af, "SessionLocal", DB)
    monkeypatch.setattr(af, "_do_macro", makro)
    monkeypatch.setattr(af, "_read_sequences", lambda: None)
    monkeypatch.setattr(af, "_refresh_live_settings", lambda: None)
    monkeypatch.setattr(af, "_now_in_operating_window", lambda *a: True)
    monkeypatch.setattr(af, "_crash_gate", nichts)
    monkeypatch.setattr(af, "_ensure_ams_ready", nichts)
    monkeypatch.setattr(af, "_measure_job", nichts_messbar)
    monkeypatch.setattr(af, "_read_energy_kwh", nichts)
    monkeypatch.setattr(af, "_job_filament_g", nichts)
    monkeypatch.setattr(af, "_estrat", lambda key: "stop")
    for name in ("_record_success", "_record_failure", "_record_duration", "_record_completed"):
        monkeypatch.setattr(af, name, lambda *a, **kw: None)
    monkeypatch.setattr(af, "_read_config", lambda path, default: {})
    af._farm["running"] = True
    af._farm["jobs"] = [_job(id=1, object_height_mm=20), _job(id=2, object_height_mm=20)]
    return makros


def _farm_lauf():
    return af._run_farm(2, False, 1, 0, [], [{"type": "wait_print"}])


def test_nach_haenger_mit_stop_parkt_nichts(lauf, monkeypatch):
    async def sequenz(steps, job, *a, **kw):
        if job["id"] == 2:
            af._farm["needs_home"] = True
            raise af._MoveTimeout("Bewegung hängt")
    monkeypatch.setattr(af, "_exec_sequence", sequenz)
    asyncio.run(_farm_lauf())
    assert lauf == []


def test_nach_force_reset_parkt_nichts(lauf, monkeypatch):
    haengt = []

    async def sequenz(steps, job, *a, **kw):
        if job["id"] == 2:
            haengt.append(True)
            await asyncio.Event().wait()
    monkeypatch.setattr(af, "_exec_sequence", sequenz)

    async def ablauf():
        task = asyncio.create_task(_farm_lauf())
        while not haengt:
            await _ECHTES_SLEEP(0)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    asyncio.run(ablauf())
    assert lauf == []


# ── 4: in der Pause fährt nichts ────────────────────────────────────────────

def _pausiert_dann_weiter(coro_fn, makros):
    """Startet in der Pause; gibt zurück, was in der Pause schon gefahren wurde."""
    async def ablauf():
        task = asyncio.create_task(coro_fn())
        for _ in range(50):
            await _ECHTES_SLEEP(0)
        in_pause = list(makros)
        af._farm["paused"] = False
        await asyncio.wait_for(task, 5)
        return in_pause
    return asyncio.run(ablauf())


def test_vorstart_wartet_in_der_pause(monkeypatch, schnell):
    makros = []

    async def makro(name, _recover=True):
        makros.append(name)
    monkeypatch.setattr(af, "_do_macro", makro)
    af._farm.update({"running": True, "paused": True})
    in_pause = _pausiert_dann_weiter(
        lambda: af._run_prep([{"type": "macro", "value": "OTTOEJECT_HOME"}], "1-1", Drucker()), makros)
    assert in_pause == [] and makros == ["OTTOEJECT_HOME"]


def test_arm_kette_in_parallelgruppe_wartet_in_der_pause(monkeypatch, schnell):
    makros = []

    async def makro(name, _recover=True):
        makros.append(name)
        if name == "G1 X1":
            af._farm["paused"] = True          # Pause zwischen zwei Arm-Schritten
    monkeypatch.setattr(af, "_do_macro", makro)
    monkeypatch.setattr(af, "_assert_klipper_gcode_ok", lambda s: None)
    af._farm["running"] = True
    gruppe = [{"type": "klipper_gcode", "value": "G1 X1"},
              {"type": "klipper_gcode", "value": "G1 X2", "parallel": True}]
    in_pause = _pausiert_dann_weiter(
        lambda: af._run_group(gruppe, _job(slot="1-1"), Drucker(), False, 1, 0, [], []), makros)
    assert in_pause == ["G1 X1"] and makros == ["G1 X1", "G1 X2"]


# ── 5: Pause mit Zielzustand ────────────────────────────────────────────────

def test_pause_setzt_den_zielzustand(monkeypatch):
    befehle = []

    async def senden(cmd):
        befehle.append(cmd)
    monkeypatch.setattr(af, "_send_print_cmd", senden)
    af._farm.update({"running": True, "paused": True, "error": "Bett belegt"})
    r = asyncio.run(af.pause_farm(af.PauseBody(paused=True)))
    assert r["paused"] is True and befehle == [] and af._farm["error"] == "Bett belegt"
    assert asyncio.run(af.pause_farm(af.PauseBody(paused=False)))["paused"] is False
    assert befehle == ["resume"]
    assert asyncio.run(af.pause_farm())["paused"] is True      # ohne Body: umschalten
    assert befehle == ["resume", "pause"]


def test_pause_ueber_http_mit_und_ohne_body(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    async def senden(cmd):
        return None
    monkeypatch.setattr(af, "_send_print_cmd", senden)
    app = FastAPI()
    app.include_router(af.router, prefix="/api/autofarm")
    client = TestClient(app)
    af._farm.update({"running": True, "paused": False})
    for body, erwartet in (({"paused": True}, True), ({"paused": True}, True), (None, False)):
        r = client.post("/api/autofarm/pause", json=body) if body else client.post("/api/autofarm/pause")
        assert r.json()["paused"] is erwartet
    assert client.post("/api/autofarm/pause", json={"paused": "nein"}).status_code == 422


# ── 6: abgebrochenes Einlagern sperrt das Fach ──────────────────────────────

@pytest.mark.parametrize("fehler", [af._MoveTimeout("store: hängt"),
                                    RuntimeError("store fehlgeschlagen")])
def test_abbruch_beim_einlagern_sperrt_das_fach(monkeypatch, fehler):
    _regal(magazine_counts=[0, 0])
    rack_store.update_slot("1-1", "printing", "teil.3mf", 30.0)

    async def makro(name, _recover=True):
        raise fehler
    monkeypatch.setattr(af, "_do_macro", makro)
    job = _job(slot="1-1", object_height_mm=30.0)
    with pytest.raises(type(fehler), match="1-1"):
        asyncio.run(af._drive_step("store", "G1", job))
    assert rack_store.load()["slots"]["1-1"]["status"] == "locked"
    af._release_reserved("1-1")                                  # Job-Fehler gibt nicht frei
    assert rack_store.load()["slots"]["1-1"]["status"] == "locked"
    assert af._find_slot_for_height(30.0) not in (None, "1-1")


def test_schritt_einlagern_bei_haenger_sperrt_das_fach(monkeypatch):
    _regal(magazine_counts=[0, 0])
    rack_store.update_slot("1-1", "printing", "teil.3mf", 30.0)

    async def makro(name, _recover=True):
        raise af._MoveTimeout("store: hängt")
    monkeypatch.setattr(af, "_do_macro", makro)
    monkeypatch.setattr(af, "_farm_printer", lambda geom=None: None)
    monkeypatch.setattr(af._motion, "build_op", lambda *a, **kw: "G1 X1")
    af._farm["geometry"] = {"rack_type": "standard"}
    with pytest.raises(af._MoveTimeout):
        asyncio.run(af._exec_step({"type": "app_op", "value": "store"},
                                  _job(slot="1-1"), Drucker(), False, 1, 0, []))
    assert rack_store.load()["slots"]["1-1"]["status"] == "locked"


# ── 7: altes FINISH ─────────────────────────────────────────────────────────

def _report(state, name="teil.3mf", pct=100, rem=0, layers=0):
    return {"print": {"gcode_state": state, "mc_percent": pct, "mc_remaining_time": rem,
                      "total_layer_num": layers, "subtask_name": name, "hms": []}}


@pytest.fixture
def warten(monkeypatch, schnell):
    lage = {"reports": [], "pausen": []}

    def last_status(device):
        if len(lage["reports"]) > 1:
            return lage["reports"].pop(0)
        return lage["reports"][0]

    async def halten(error, push, **kw):
        lage["pausen"].append(error)
        raise RuntimeError("Gestoppt")

    async def nichts(*a, **kw):
        return None
    monkeypatch.setattr(af, "FINISH_GRACE_S", 0.0, raising=False)
    monkeypatch.setattr(af.bambu_manager, "ensure", lambda d, **kw: True)
    monkeypatch.setattr(af.bambu_manager, "request_pushall", lambda d: True)
    monkeypatch.setattr(af.bambu_manager, "last_status", last_status)
    monkeypatch.setattr(af, "_hold_until_resumed", halten)
    monkeypatch.setattr(af, "capture_snapshot", nichts)
    monkeypatch.setattr(af, "_handle_hms", nichts)
    monkeypatch.setattr(af, "publish_live_status", lambda raw, did=None: None)
    monkeypatch.setattr(af, "_refresh_live_settings", lambda: None)
    monkeypatch.setattr(af, "_live", lambda key, fallback: fallback)
    af._farm["running"] = True
    return lage


def _warte(job):
    af._farm["jobs"] = [job]
    return asyncio.run(af._wait_print(job, Drucker(), 1, 0, []))


@pytest.mark.parametrize("vorher", ["teil.3mf", None])
def test_nur_finish_nach_dem_senden_pausiert(warten, vorher):
    warten["reports"] = [_report("FINISH")]
    af._farm["_sent_print"] = {"job_id": 7, "name": "teil.3mf", "before": vorher}
    with pytest.raises(RuntimeError, match="Gestoppt"):
        _warte(_job(slot="1-1"))
    assert len(warten["pausen"]) == 1 and af._farm["bed"] == "empty"


@pytest.mark.parametrize("vorher", ["teil.3mf", None])
def test_altes_failed_wirft_keine_leere_platte_aus(warten, monkeypatch, vorher):
    """FAILED meldet der X1C nach jeder reinen Homing-Datei. Bis v1.1.97 galt es nach zwei
    Abfragen als Fehler des neuen Drucks, und der Arm fuhr zum Bergen in den Drucker."""
    bergung = []

    async def seq(*a, **kw):
        bergung.append(1)
    monkeypatch.setattr(af, "_exec_sequence", seq)
    monkeypatch.setattr(af, "_estrat", lambda key: "eject")
    warten["reports"] = [_report("FAILED")]
    af._farm["_sent_print"] = {"job_id": 7, "name": "teil.3mf", "before": vorher}
    af._farm["jobs"] = [_job(slot="1-1")]
    with pytest.raises(RuntimeError, match="Gestoppt"):
        asyncio.run(af._wait_print(af._farm["jobs"][0], Drucker(), 1, 0, [], [{"type": "macro"}]))
    assert len(warten["pausen"]) == 1 and "FAILED" in warten["pausen"][0] and not bergung


@pytest.mark.parametrize("danach, meldung", [
    ([("FAILED", 0)], "FAILED"),        # in der Pause angelaufen und gescheitert: Reste auf dem Bett
    ([("IDLE", 40)], "IDLE")])          # Fehler am Drucker weggetippt, alter Fortschritt bleibt
def test_nach_bestaetigter_pause_weder_neuer_versuch_noch_endlos_warten(warten, monkeypatch, danach, meldung):
    gesendet, pausen = [], []

    async def senden(*a, **kw):
        gesendet.append(1)

    async def bestaetigt(*a, **kw):
        pausen.append(1)
        warten["reports"] = [_report(s, pct=p) for s, p in danach]
    monkeypatch.setattr(af, "_do_send_file", senden)
    monkeypatch.setattr(af, "_hold_until_resumed", bestaetigt)
    monkeypatch.setattr(af, "_estrat", lambda key: "skip")
    monkeypatch.setitem(af._farm, "failed_retries", 1)
    warten["reports"] = [_report("FAILED")]
    af._farm["_sent_print"] = {"job_id": 7, "name": "teil.3mf", "before": "teil.3mf"}
    af._farm["jobs"] = [_job(slot="1-1")]

    async def lauf():
        await asyncio.wait_for(af._wait_print(af._farm["jobs"][0], Drucker(), 1, 0, [], []), 20)
    with pytest.raises(RuntimeError, match=meldung):
        asyncio.run(lauf())
    assert pausen == [1] and gesendet == []


def test_druck_der_nach_altem_failed_anlaeuft_wird_normal_fertig(warten):
    warten["reports"] = [_report("FAILED"), _report("FAILED"), _report("PREPARE", pct=0),
                         _report("RUNNING", pct=50, rem=5), _report("FINISH")]
    af._farm["_sent_print"] = {"job_id": 7, "name": "teil.3mf", "before": "teil.3mf"}
    _warte(_job(slot="1-1"))
    assert warten["pausen"] == [] and af._farm["bed"] == "printed"


@pytest.mark.parametrize("davor, reports", [
    ("davor.3mf", [("FAILED", 0)]),                          # am Namen erkannt
    ("teil.3mf", [("RUNNING", 5), ("FAILED", 5)]),           # Lauf gesehen
])
def test_echter_druckfehler_wird_weiter_geborgen(warten, monkeypatch, davor, reports):
    bergung = []

    async def seq(*a, **kw):
        bergung.append(1)
    monkeypatch.setattr(af, "_exec_sequence", seq)
    monkeypatch.setattr(af, "_estrat", lambda key: "eject")
    warten["reports"] = [_report(s, pct=p) for s, p in reports]
    af._farm["_sent_print"] = {"job_id": 7, "name": "teil.3mf", "before": davor}
    af._farm["jobs"] = [_job(slot="1-1")]
    with pytest.raises(RuntimeError, match="FAILED"):
        asyncio.run(af._wait_print(af._farm["jobs"][0], Drucker(), 1, 0, [], [{"type": "macro"}]))
    assert bergung == [1] and warten["pausen"] == []


@pytest.mark.parametrize("griff, ok", [
    ({"type": "macro", "value": "MEIN_GRIFF"}, False),
    ({"type": "klipper_gcode", "value": "G1 X10 F600"}, False),
    ({"type": "macro", "value": "GRAB_FROM_SLOT_3"}, True),
    ({"type": "app_op", "value": "grab_magazine"}, True)])
def test_einlegen_ohne_erkannten_griff_startet_nicht(griff, ok):
    zyklus = [griff, {"type": "macro", "value": "PLACE_ONTO_BAMBU"}, {"type": "send_file"}, {"type": "wait_print"}]
    codes = [p["code"] for p in af._validate_sequences({"seq_new": [], "seq_next": zyklus})]
    assert ("seq_place_without_grab" not in codes) is ok


def test_sehr_kurzer_druck_wird_am_namen_erkannt(warten):
    warten["reports"] = [_report("FINISH")]
    af._farm["_sent_print"] = {"job_id": 7, "name": "teil.3mf", "before": "davor.3mf"}
    _warte(_job(slot="1-1"))
    assert warten["pausen"] == [] and af._farm["bed"] == "printed"


# ── 8: das richtige Magazin ─────────────────────────────────────────────────

def test_magazin_zaehlt_das_gegriffene_regal():
    _regal()
    af._decrement_magazine("2", "7")
    assert rack_store.load()["magazine_counts"] == [1, 1]


# ── 9: Auto-Abschaltung ─────────────────────────────────────────────────────

@pytest.mark.parametrize("state, schaltet", [("RUNNING", False), (None, False), ("FINISH", True)])
def test_abschaltung_nur_bei_freiem_drucker(monkeypatch, schnell, state, schaltet):
    geschaltet = []

    async def set_plug(s, on):
        geschaltet.append(on)
        return True
    monkeypatch.setattr(af, "SessionLocal", DB)
    monkeypatch.setattr(af, "_device_settings", lambda did: {"plug_type": "shelly"})
    monkeypatch.setattr(power, "plug_configured", lambda s: True)
    monkeypatch.setattr(power, "set_plug", set_plug)
    monkeypatch.setattr(af.printer_guard, "live_state", lambda d: state)
    asyncio.run(af._idle_shutdown_after(2, 1))
    assert geschaltet == ([False] if schaltet else [])


# ── 10: HMS „überspringen" ──────────────────────────────────────────────────

def test_hms_skip_bricht_den_druck_ab(monkeypatch):
    befehle = []

    async def senden(cmd):
        befehle.append(cmd)
    monkeypatch.setattr(af, "_send_print_cmd", senden)
    monkeypatch.setattr(af, "_estrat", lambda key: "skip")
    monkeypatch.setattr(af, "_record_failure", lambda *a: None)
    monkeypatch.setattr(af, "_record_hms", lambda *a: None)
    monkeypatch.setattr(af.hms, "severe_entries", lambda l: [("0300_0100_0002_0001", "fatal", "Achse")])
    monkeypatch.setitem(af._farm, "_hms_seen", set())
    monkeypatch.setitem(af._farm, "hms_ignore", [])
    with pytest.raises(RuntimeError, match="HMS"):
        asyncio.run(af._handle_hms([{}]))
    assert befehle == ["stop"]


# ── Kompakt-Regal ohne Einlege-Punkt ────────────────────────────────────────

@pytest.mark.parametrize("punkt, gesperrt", [(None, True), (230, False)])
def test_kompakt_ohne_einlege_punkt_startet_nicht(monkeypatch, punkt, gesperrt):
    monkeypatch.setattr(af, "_load_farm_geometry",
                        lambda: {"rack_type": "compact", "compact_entry_mm": punkt})
    if not gesperrt:
        return af._assert_compact_entry()
    with pytest.raises(HTTPException) as e:
        af._assert_compact_entry()
    assert e.value.status_code == 400 and "Kalibrierung" in e.value.detail


def test_start_prueft_den_einlege_punkt(start, monkeypatch):
    def fehlt():
        raise HTTPException(400, "Einlege-Punkt")
    monkeypatch.setattr(af, "_assert_compact_entry", fehlt)
    assert _codes(_farm_start) == [400]


# ── Höhe nie unter der Dateihöhe ────────────────────────────────────────────

def test_hoehe_beim_druck_nie_unter_der_dateihoehe(warten, monkeypatch):
    belegt = []
    monkeypatch.setattr(af, "_rack_update",
                        lambda slot, status, name=None, object_height_mm=None, empty_plate=None:
                        belegt.append(object_height_mm))
    _regal()
    # 357 Schichten × 0,2 mm = 71 mm, die Datei sagt (variable Schichten) 115 mm.
    warten["reports"] = [_report("RUNNING", pct=1, rem=90, layers=357), _report("FINISH")]
    job = _job(slot="1-1", layerHeightMm=0.2, object_height_mm=115.0)
    _warte(job)
    assert job["object_height_mm"] == 115.0 and belegt == [115.0]


def test_gcode_am_u1_beweist_keinen_druckstart(warten, monkeypatch):
    # U1: „complete" + laufender G-code meldet PREPARE, obwohl kein Druck begonnen hat.
    reports = [_report("PREPARE"), _report("FINISH")]
    monkeypatch.setattr(af.printer_link, "is_moonraker", lambda d: True)
    monkeypatch.setattr(af.printer_link, "ensure", lambda d, **kw: True)
    monkeypatch.setattr(af.printer_link, "request_pushall", lambda d: True)
    monkeypatch.setattr(af.printer_link, "last_status",
                        lambda d: reports.pop(0) if len(reports) > 1 else reports[0])
    with pytest.raises(RuntimeError, match="Gestoppt"):
        _warte(_job(slot="1-1"))
    assert len(warten["pausen"]) == 1
