"""Funde der unabhängigen Prüfung: kein Einlegen ohne Platte, Handfahrten, Status, Meldungen."""
import asyncio

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402

from height_mock import nichts_messbar  # noqa: E402
from app.routers import autofarm as af  # noqa: E402
from app.routers import control  # noqa: E402
from app.services import rack_store, storage  # noqa: E402

_ECHTES_SLEEP = asyncio.sleep
_ECHTES_MAKRO = af._do_macro


class Geraet:
    id, name, model = 2, "X1C", "x1c"
    ip_address, port, serial_number, access_code = "printer.invalid", 7125, "SERIAL", "CODE"
    is_active = True


class DB:
    def query(self, *a):
        class Q:
            def filter(self, *a):
                return self

            def first(self):
                return Geraet()
        return Q()

    def close(self):
        pass


def _job(i=1, **kw):
    return af.JobIn(id=i, fileId=i, fileName=f"teil{i}.3mf", slot="1-0", **kw).model_dump()


@pytest.fixture(autouse=True)
def lage(monkeypatch, tmp_path):
    lage = {"push": [], "sent": [], "fehler": None}
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    for name, datei in (("STATE_PATH", "state.json"), ("QUEUE_PATH", "queue.json"),
                        ("GEOMETRY_PATH", "geometry.json"), ("SEQ_PATH", "sequences.json")):
        monkeypatch.setattr(af, name, str(tmp_path / datei))
    storage.write_json(af.GEOMETRY_PATH, {"use_gcode": {"store": True}})

    async def notify(msg):
        lage["push"].append(msg)

    async def makro(script, _recover=True):
        lage["sent"].append((script, _recover))
        if lage["fehler"]:
            raise lage["fehler"]

    async def arm_frei():
        return None
    monkeypatch.setattr(af, "_notify", notify)
    monkeypatch.setattr(af, "_do_macro", makro)
    monkeypatch.setattr(af, "_assert_arm_idle_for_start", arm_frei)
    monkeypatch.setattr(af, "_notaus_aktiv", lambda: False)
    monkeypatch.setattr(af, "_notaus_silent", lambda: False)
    monkeypatch.setattr(af, "_target_cache", None)
    for key, val in {"running": False, "paused": False, "stopping": False, "idle": False,
                     "log": [], "log_en": [], "error": None, "error_class": None, "jobs": [],
                     "bed": "empty", "needs_home": False, "recovery": None, "geometry": None,
                     "current_job_id": None, "_queue_broken": None, "_plate_ready": False,
                     "_returning": False, "_restart_job": False, "_storing": None,
                     "error_strategy": {}, "exact_color_only": False, "use_ams": True,
                     "stop_reason": None, "_parked_idle": False,
                     "arm": {"holding": "none", "from": "", "job_id": None}}.items():
        monkeypatch.setitem(af._farm, key, val)
    data = rack_store.default_data(1, 6)
    data.update({"slot_height_mm": 50, "magazine_slot": 0, "empty_plates_migrated": True})
    rack_store.save(data)
    return lage


def _greifer(holding, herkunft="1-2"):
    af._farm["arm"] = {"holding": holding, "from": herkunft, "job_id": 1}


def _pausiert(cls, status="running", **kw):
    af._farm.update(running=True, paused=True, current_job_id=1, error_class=cls,
                    jobs=[{**_job(), "status": status}], **kw)


def _aktion(action):
    hilfe = af._error_help()
    return asyncio.run(af.recovery_action(
        af.RecoveryActionBody(action=action, error_class=hilfe["class"])))


# ── 1: nie ohne Platte einlegen ──
@pytest.mark.parametrize("cls", ["bed_unknown", "printer_busy"])
def test_beide_platten_bestaetigt_der_job_beginnt_neu(cls):
    _greifer("empty")
    _pausiert(cls, bed="plate", _plate_ready=True)
    _aktion("confirm_both_empty")
    assert af._farm["_restart_job"] is True and not af._farm.get("_plate_ready")
    with pytest.raises(af._RestartJob):
        af._mark_in_motion("place")


def test_drucker_belegt_bietet_auch_den_greifer_an():
    _greifer("empty")
    _pausiert("printer_busy")
    assert "confirm_gripper_empty" in af._error_help()["actions"]


def test_bett_bestaetigt_nach_dem_einlegen_sendet_nicht_aufs_blanke_bett():
    _pausiert("bed_unknown", status="sending", bed="plate")
    _aktion("confirm_bed_empty")
    with pytest.raises(af._RestartJob):
        af._assert_may_command_printer("Druck starten")


def test_bett_vom_vorjob_bestaetigt_die_geholte_platte_bleibt():
    _greifer("empty")
    _pausiert("bed_unknown", bed="plate")
    _aktion("confirm_bed_empty")
    assert not af._farm["_restart_job"]


def test_quittieren_waehrend_der_pause_beginnt_den_job_neu():
    _greifer("empty")
    _pausiert("printer_busy", bed="plate")
    asyncio.run(af.dismiss_recovery({}))
    assert af._farm["_restart_job"] is True


@pytest.mark.parametrize("holding", ["none", "unknown", "printed"])
@pytest.mark.parametrize("op", ["place", "load"])
def test_einlegen_ohne_leere_platte_haelt_an(lage, holding, op):
    _greifer(holding)
    af._farm["running"] = True

    async def ablauf():
        task = asyncio.ensure_future(af._require_plate(op))
        await _ECHTES_SLEEP(0.05)
        assert af._farm["paused"] and af._farm["error_class"] == "gripper_empty"
        af._farm["paused"] = False
        with pytest.raises(af._RestartJob):
            await task
    asyncio.run(ablauf())
    assert lage["sent"] == []


def test_einlegen_mit_leerer_platte_geht_durch():
    _greifer("empty")
    asyncio.run(af._require_plate("place"))
    assert not af._farm["paused"]


# ── 2/3: Zurücklegen ──
def test_laufende_handfahrt_verhindert_das_zuruecklegen(lage, monkeypatch):
    _greifer("empty")
    af._farm["error_class"] = "gripper_full"

    async def faehrt():
        raise HTTPException(409, "OTTOeject fährt gerade (Handfahrt)")
    monkeypatch.setattr(af, "_assert_arm_idle_for_start", faehrt)
    with pytest.raises(HTTPException) as e:
        _aktion("return_plate")
    assert e.value.status_code == 409 and lage["sent"] == []


def test_nicht_referenziert_bewegt_nichts_und_referenziert_nicht(lage):
    _greifer("empty")
    af._farm["error_class"] = "gripper_full"
    lage["fehler"] = RuntimeError("Store fehlgeschlagen: Must home axis first: 0.000")
    with pytest.raises(HTTPException) as e:
        _aktion("return_plate")
    assert e.value.status_code == 409 and "nichts bewegt" in e.value.detail
    assert lage["sent"][0][1] is False and len(lage["sent"]) == 1
    assert af._farm["arm"]["holding"] == "empty"
    assert rack_store.load()["slots"]["1-2"]["status"] == "free"


@pytest.mark.parametrize("greift, erwartet", [(True, "unknown"), (False, "empty")])
def test_handfahrt_bei_gestoppter_farm(greift, erwartet):
    _greifer("empty")
    control._klipper(DB(), bewegt=True, greift=greift)
    assert af._farm["arm"]["holding"] == erwartet


def test_nur_x_und_z_aendern_den_greifer_nicht():
    assert control._only_xz("G90\nG1 X10 F600\nG1 Z5\nM400")
    assert control._only_xz("G91\nG1 Z-0.1 F1000\nG90")      # Z-Knöpfe in Steuerung.jsx
    assert control._only_xz("g1x10z-5.5f600 ; Y egal\n\nM220 S50\nG0 X.5")
    assert not control._only_xz("G1 Y10") and not control._only_xz("PARK_OTTOEJECT")


@pytest.mark.parametrize("zeile", ["G1 X10Y50", "G1X10Y50", "G1 X10 y50", "G1 X10 Y 50", "N12 G1 Y50",
                                   "G90 G1 Y50", "G28", "G10", "G1 X{y}", "G2 X1 Z1", "M400 Y1"])
def test_versteckte_y_fahrt_gilt_nicht_als_harmlos(zeile):
    assert not control._only_xz("G90\n" + zeile)


# ── 4/8: AMS nicht lesbar ──
def _mit_datei(monkeypatch, ams):
    gelesen = []

    async def lesen(device):
        gelesen.append(1)
        return ams["wert"]
    monkeypatch.setattr(af, "_read_live_ams", lesen)
    monkeypatch.setattr(af, "_job_file", lambda job: ("teil", ".3mf"))
    monkeypatch.setattr(af.print_file, "read_filament_info",
                        lambda *a, **kw: (["PETG"], ["#000000"]))
    monkeypatch.setattr(af.ams_match, "file_map", lambda file_id: "")
    af._farm["error_strategy"] = {"ams_unmatched": "defer"}
    return gelesen


def _ams(typ):
    return {"ams": [{"id": "0", "tray": [{"id": "0", "tray_type": typ,
                                          "tray_color": "000000FF", "remain": 80}]}]}


def test_aussetzer_hebt_das_zurueckstellen_nicht_auf(monkeypatch):
    ams = {"wert": _ams("PLA")}
    gelesen = _mit_datei(monkeypatch, ams)
    af._farm.update(running=True, jobs=[_job(1), _job(2)])
    assert asyncio.run(af._pick_job(Geraet(), True)) == (None, False)
    assert len(gelesen) == 1                                  # einmal je Durchgang
    ams["wert"] = {}                                          # nicht lesbar
    assert asyncio.run(af._pick_job(Geraet(), True)) == (None, False)
    assert all(j["deferred"]["class"] == "ams_unmatched" for j in af._farm["jobs"])


def test_nie_zurueckgestellt_und_nicht_lesbar_wird_genommen(monkeypatch):
    _mit_datei(monkeypatch, {"wert": {}})
    af._farm.update(running=True, jobs=[_job(1)])
    assert asyncio.run(af._pick_job(Geraet(), True))[0]["id"] == 1


# ── 7 und Notaus: Status ──
def test_status_rechnet_hoechstens_alle_anderthalb_sekunden(monkeypatch):
    _greifer("empty")
    af._farm["error_class"] = "gripper_full"
    gerechnet = []
    monkeypatch.setattr(af, "_return_target", lambda quiet=False: gerechnet.append(quiet) or ("1-2", None))
    for _ in range(3):
        af._public_status()
    assert gerechnet == [True]
    _aktion("confirm_gripper_empty")
    assert False in gerechnet                                  # die Aktion prüft frisch


@pytest.mark.parametrize("holding, bed, cls, aktion", [
    ("unknown", "empty", "gripper_unknown", "confirm_gripper_empty"),
    ("empty", "empty", "gripper_full", "confirm_gripper_empty"),
    ("none", "plate", "bed_unknown", "confirm_bed_empty")])
def test_nach_dem_notaus_gibt_es_den_handgriff(monkeypatch, holding, bed, cls, aktion):
    monkeypatch.setattr(af, "_notaus_aktiv", lambda: True)
    monkeypatch.setattr(af, "_notaus_silent", lambda: True)
    _greifer(holding)
    af._farm.update(bed=bed, needs_home=True)
    hilfe = af._error_help()
    assert hilfe["class"] == cls and aktion in hilfe["actions"]
    assert "return_plate" not in hilfe["actions"]
    assert _aktion(aktion)["error_help"] is None


# ── Meldungen der OTTOeject ──
@pytest.mark.parametrize("status, body, erwartet", [
    (503, "{}", "OTTOeject nicht erreichbar (HTTP 503)"),
    (502, "<html>Bad Gateway</html>", "OTTOeject nicht erreichbar (HTTP 502)"),
    (400, '{"error": {"code": 400, "message": "{\'error\': \'WebRequestError\', '
          '\'message\': \'Move out of range: 0.0 0.0 900.0\'}"}}', "Move out of range: 0.0 0.0 900.0"),
    (400, '{"error": {"code": 400, "message": "Printer is shutdown"}}', "Klipper ist angehalten")])
def test_meldung_ist_eine_zeile_ohne_skript(monkeypatch, caplog, status, body, erwartet):
    class Antwort:
        status_code, text = status, body

    class Klipper:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json):
            return Antwort()
    monkeypatch.setattr(af, "_do_macro", _ECHTES_MAKRO)
    monkeypatch.setattr(af, "SessionLocal", DB)
    monkeypatch.setattr(control, "notaus_aktiv", lambda db: False)
    monkeypatch.setattr(af.httpx, "AsyncClient", Klipper)
    with pytest.raises(RuntimeError) as e:
        asyncio.run(af._do_macro("G90\nM117 Moving build plate …\nG1 Z900"))
    assert str(e.value) == f"Moving build plate fehlgeschlagen: {erwartet}"
    assert "G1 Z900" in caplog.text                            # ganzes Skript im Support-Log


# ── 5/6/9 und Job-Grund: ganzer Lauf ──
def _lauf(monkeypatch, sequenz, **ersetzt):
    takte = []

    async def schlaf(_):
        takte.append(1)
        if len(takte) > 200:
            af._farm["stopping"] = True
        await _ECHTES_SLEEP(0)

    async def nichts(*a, **kw):
        return None

    async def naechster(device, use_ams):
        offen = [j for j in af._farm["jobs"] if j["status"] == "pending"]
        return (offen[0] if offen else None), not offen
    monkeypatch.setattr(af, "SessionLocal", DB)
    monkeypatch.setattr(af, "_exec_sequence", sequenz)
    monkeypatch.setattr(af, "_pick_job", ersetzt.get("wahl", naechster))
    monkeypatch.setattr(af, "_crash_gate", nichts)
    monkeypatch.setattr(af, "_ensure_ams_ready", nichts)
    monkeypatch.setattr(af, "_measure_job", nichts_messbar)
    monkeypatch.setattr(af, "_read_energy_kwh", nichts)
    monkeypatch.setattr(af, "_read_sequences", lambda: None)
    monkeypatch.setattr(af, "_refresh_live_settings", lambda: None)
    monkeypatch.setattr(af, "_now_in_operating_window", lambda *a: True)
    for name in ("_record_event", "_record_failure", "_record_completed"):
        monkeypatch.setattr(af, name, lambda *a, **kw: None)
    monkeypatch.setattr(af, "_read_config", lambda path, default: {})
    monkeypatch.setattr(af.asyncio, "sleep", schlaf)
    af._farm["running"] = True
    asyncio.run(af._run_farm(2, True, 1, 0, [], [{"type": "wait_print"}]))


def test_fehlgeschlagener_job_hat_einen_grund(monkeypatch):
    async def sequenz(steps, job, *a, **kw):
        af._farm["jobs"][0]["x"] = 1
        raise RuntimeError("Moving build plate fehlgeschlagen: OTTOeject nicht erreichbar (HTTP 503)")
    grund = []
    monkeypatch.setattr(af, "_jobs_changed",
                        lambda *a, **kw: grund.extend(j.get("reason") for j in af._farm["jobs"]))
    af._farm["jobs"] = [_job(1, object_height_mm=20)]
    _lauf(monkeypatch, sequenz)
    assert any(g and "HTTP 503" in g for g in grund)


def test_stopp_beim_warten_loescht_die_meldung(monkeypatch):
    async def keiner(device, use_ams):
        af._farm["jobs"][0]["deferred"] = {"class": "no_slot", "reason": "voll", "at": "x"}
        return None, False

    async def sequenz(*a, **kw):
        pytest.fail("darf nicht fahren")
    af._farm["jobs"] = [_job(1)]
    _lauf(monkeypatch, sequenz, wahl=keiner)
    assert af._farm["error"] is None and af._farm["error_class"] is None


def test_offener_neustart_verhindert_das_parken_nicht(lage, monkeypatch):
    async def sequenz(steps, job, *a, **kw):
        if len(af._farm["jobs"]) == 2 and job["id"] == 2:
            af._farm.update(_restart_job=True, stopping=True)
            raise RuntimeError("Gestoppt")

    async def makro(script, _recover=True, **kw):
        af._check_restart()
        lage["sent"].append((script, _recover))
    monkeypatch.setattr(af, "_do_macro", makro)
    monkeypatch.setattr(af, "_job_filament_g", lambda job: _ECHTES_SLEEP(0))
    for name in ("_record_success", "_record_duration", "_rack_update"):
        monkeypatch.setattr(af, name, lambda *a, **kw: None)
    af._farm["jobs"] = [_job(1, object_height_mm=20), _job(2, object_height_mm=20)]
    _lauf(monkeypatch, sequenz)
    assert lage["sent"][-1][0] == "PARK_OTTOEJECT"


def test_countdown_bleibt_faellig_bis_ein_job_startet(monkeypatch):
    wahlen, countdowns = [], []

    async def wahl(device, use_ams):
        wahlen.append(1)
        offen = [j for j in af._farm["jobs"] if j["status"] == "pending"]
        if len(wahlen) == 2:                      # zweite Wahl nach dem Countdown scheitert
            return None, True
        return (offen[0] if offen else None), not offen

    async def countdown(*a):
        countdowns.append(1)
        return True

    async def sequenz(*a, **kw):
        af._farm["stopping"] = True
        raise RuntimeError("Gestoppt")
    monkeypatch.setattr(af, "_prestart_countdown", countdown)
    af._farm.update(idle=True, jobs=[_job(1, object_height_mm=20)])
    _lauf(monkeypatch, sequenz, wahl=wahl)
    assert len(countdowns) == 2


# ── Start ohne je gespeicherte Sequenz ──
def test_nie_gespeicherte_sequenz_nennt_den_weg(monkeypatch):
    monkeypatch.setattr(af, "_assert_released", lambda: None)
    monkeypatch.setitem(af._stress, "running", False)
    monkeypatch.setattr(af, "_stress_task", None)
    with pytest.raises(HTTPException) as e:
        asyncio.run(af.start_farm(af.StartRequest(bambu_id=2, jobs=[])))
    assert e.value.status_code == 400 and e.value.detail.startswith("Noch keine Sequenz gespeichert")
