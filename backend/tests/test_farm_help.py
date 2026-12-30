"""Fehlermeldungen mit Handgriff (Phase 5) und was nach Hänger oder Absturz gilt."""
import ast
import asyncio

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402

from height_mock import nichts_messbar  # noqa: E402
from app.routers import autofarm as af  # noqa: E402
from app.services import farm_help, farm_layout, rack_store, storage  # noqa: E402

_ECHTES_SLEEP = asyncio.sleep
_ECHTES_MAKRO = af._do_macro


class Geraet:
    id, name, model = 2, "Werkbank U1", "u1"
    ip_address, port, serial_number, access_code = "printer.invalid", 7125, "SERIAL", "CODE"


class DB:
    def query(self, *a):
        class Q:
            def filter(self, *a):
                return self

            def first(self):
                return Geraet()
        return Q()

    def expunge(self, obj):
        pass

    def close(self):
        pass


def _job(i, **kw):
    return af.JobIn(id=i, fileId=i, fileName=f"teil{i}.3mf", slot="1-0", **kw).model_dump()


@pytest.fixture(autouse=True)
def lage(monkeypatch, tmp_path):
    """Kompletter Aufbau ohne Magazin: 1 Regal, 6 Fächer, „Einlagern" als App-G-code."""
    lage = {"push": [], "sent": [], "fehler": None, "notaus": False}
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    monkeypatch.setattr(af, "STATE_PATH", str(tmp_path / "farm_state.json"))
    monkeypatch.setattr(af, "QUEUE_PATH", str(tmp_path / "queue.json"))
    monkeypatch.setattr(af, "GEOMETRY_PATH", str(tmp_path / "geometry.json"))
    storage.write_json(af.GEOMETRY_PATH, {"use_gcode": {"store": True}})

    async def notify(msg):
        lage["push"].append(msg)

    async def makro(script, _recover=True):
        lage["sent"].append(script)
        if lage["fehler"]:
            raise lage["fehler"]
    monkeypatch.setattr(af, "_notify", notify)
    monkeypatch.setattr(af, "_do_macro", makro)
    monkeypatch.setattr(af, "_notaus_aktiv", lambda: lage["notaus"])
    for key, val in {"running": False, "paused": False, "stopping": False, "idle": False,
                     "log": [], "log_en": [], "error": None, "error_class": None, "jobs": [],
                     "bed": "empty", "needs_home": False, "recovery": None, "geometry": None,
                     "current_job_id": None, "_queue_broken": None, "_plate_ready": False,
                     "_returning": False, "_restart_job": False, "_skip_job": False,
                     "_storing": None, "error_strategy": {},
                     "arm": {"holding": "none", "from": "", "job_id": None}}.items():
        monkeypatch.setitem(af._farm, key, val)
    data = rack_store.default_data(1, 6)
    data.update({"slot_height_mm": 50, "magazine_slot": 0, "empty_plates_migrated": True})
    rack_store.save(data)

    async def arm_frei():
        return None
    monkeypatch.setattr(af, "_assert_arm_idle_for_start", arm_frei)
    monkeypatch.setattr(af, "_notaus_silent", lambda: lage["notaus"])
    monkeypatch.setattr(af, "_target_cache", None)
    return lage


def _leere_platte(herkunft="1-2", cls="gripper_full"):
    af._farm["arm"] = {"holding": "empty", "from": herkunft, "job_id": 1}
    af._farm["error_class"] = cls


def _aktion(action, cls=None):
    body = af.RecoveryActionBody(action=action, error_class=cls or af._farm["error_class"])
    return asyncio.run(af.recovery_action(body))


def _abgelehnt(action, cls=None, code=409):
    with pytest.raises(HTTPException) as e:
        _aktion(action, cls)
    assert e.value.status_code == code
    return e.value.detail


def _fach(slot):
    return rack_store.load()["slots"][slot]


# ── Wächter ──
def test_angehalten_wird_nur_an_den_benannten_stellen():
    """Eine neue Stelle, die die Farm ohne Fehlerklasse anhält, fällt hier auf."""
    erlaubt = {"_halt", "_stop_propagated", "_report_error", "halt_all", "stop_farm", "pause_farm"}
    baum = ast.parse(open(af.__file__, encoding="utf-8").read())
    funde = []

    def besuche(knoten, funktion):
        for kind in ast.iter_child_nodes(knoten):
            name = kind.name if isinstance(kind, (ast.FunctionDef, ast.AsyncFunctionDef)) else funktion
            if isinstance(kind, ast.Assign):
                harmlos = isinstance(kind.value, ast.Constant) and kind.value.value in (False, None)
                for ziel in kind.targets:
                    if (isinstance(ziel, ast.Subscript) and getattr(ziel.value, "id", "") == "_farm"
                            and getattr(ziel.slice, "value", "") in ("paused", "stopping", "error")
                            and not harmlos and name not in erlaubt):
                        funde.append((name, kind.lineno))
            if isinstance(kind, ast.Call) and getattr(kind.func, "id", "") == "_halt":
                if isinstance(kind.args[0], ast.Constant):
                    assert kind.args[0].value in farm_help.CLASSES, kind.lineno
            if isinstance(kind, ast.Call) and getattr(kind.func, "id", "") == "_hold_until_resumed":
                assert any(k.arg == "cls" for k in kind.keywords), kind.lineno
            besuche(kind, name)

    besuche(baum, "<modul>")
    assert funde == []


def test_jede_klasse_hat_titel_handgriff_und_bekannte_aktionen():
    for cls, (titel, fix, aktionen) in farm_help.CLASSES.items():
        assert titel and fix and set(aktionen) <= set(farm_help.ACTIONS), cls
    with pytest.raises(ValueError):
        af._halt("gibt_es_nicht")


def test_ohne_klasse_kein_handgriff():
    assert farm_help.help_for(None) is None and farm_help.help_for("x") is None
    assert af._public_status()["error_help"] is None


def test_laufende_farm_bekommt_keine_bestaetigungen():
    ctx = {"running": True, "paused": False, "holding": "empty", "bed": "plate", "can_return": True}
    assert farm_help.help_for("eject_failed", ctx)["actions"] == ["stop"]


def test_halt_nennt_den_handgriff_im_push_und_raeumt_auf(lage):
    af._farm["running"] = True

    async def ablauf():
        task = asyncio.ensure_future(af._hold_until_resumed("Text", "Push", cls="printer_busy"))
        await _ECHTES_SLEEP(0.05)
        hilfe = af._public_status()["error_help"]
        assert hilfe["class"] == "printer_busy" and "resume" in hilfe["actions"]
        await af.recovery_action(af.RecoveryActionBody(action="resume", error_class="printer_busy"))
        await task
    asyncio.run(ablauf())
    assert lage["push"] == ["Push\n" + farm_help.CLASSES["printer_busy"][1]]
    assert af._farm["error_class"] is None and af._farm["error"] is None


# ── Aktionen ──
def test_veraltete_seite_bekommt_409():
    _abgelehnt("resume", "hms")                       # gar keine Meldung offen
    af._farm["error_class"] = "gripper_unknown"
    _abgelehnt("confirm_gripper_empty", "hms")        # andere Klasse
    _abgelehnt("return_plate")                        # nicht angeboten


def test_bestaetigung_bei_gestoppter_farm_bucht_und_faehrt_nicht(lage):
    _leere_platte()
    af._farm["bed"] = "plate"
    af._farm["recovery"] = {"arm": dict(af._farm["arm"])}
    antwort = _aktion("confirm_both_empty")
    assert antwort["success"] and antwort["error_help"] is None
    assert af._farm["arm"]["holding"] == "none" and af._farm["bed"] == "empty"
    assert af._farm["recovery"] is None and lage["sent"] == []


def test_bestaetigung_setzt_nicht_fort():
    af._farm.update(running=True, paused=True)
    af._farm["bed"] = "plate"
    af._farm["error_class"] = "bed_unknown"
    assert _aktion("confirm_bed_empty")["paused"] is True
    assert af._farm["bed"] == "empty" and af._farm["error_class"] == "bed_unknown"


def test_ueberspringen_nach_kollisionswarnung(monkeypatch):
    from app.routers import files
    monkeypatch.setattr(files, "crash_result", lambda *a: {"crash_risk": True})
    af._farm["running"] = True
    af._farm["error_strategy"] = {"crash_risk": "pause"}

    async def ablauf():
        task = asyncio.ensure_future(af._crash_gate(_job(1), Geraet()))
        for _ in range(250):                 # der Check läuft im Executor
            await _ECHTES_SLEEP(0.02)
            if af._farm["paused"]:
                break
        await af.recovery_action(af.RecoveryActionBody(action="skip_job", error_class="crash_risk"))
        with pytest.raises(RuntimeError, match="übersprungen"):
            await task
    asyncio.run(ablauf())


# ── Platte zurücklegen ──
def test_zuruecklegen_faehrt_und_bucht_erst_danach(lage):
    _leere_platte()
    assert "return_plate" in af._error_help()["actions"]
    antwort = _aktion("return_plate")
    assert len(lage["sent"]) == 1 and "Store rack 1 slot 2" in lage["sent"][0]
    assert _fach("1-2")["empty_plate"] is True and _fach("1-2")["status"] == "free"
    assert af._farm["arm"]["holding"] == "none" and antwort["success"]
    assert not af._farm.get("_returning") and not af._farm.get("_restart_job")


def test_misslungene_fahrt_sperrt_das_fach(lage):
    _leere_platte()
    lage["fehler"] = af._MoveTimeout("hängt")
    assert "gilt als belegt" in _abgelehnt("return_plate", code=502)
    assert _fach("1-2")["status"] == "locked" and not _fach("1-2")["empty_plate"]
    assert af._farm["arm"]["holding"] == "unknown"
    assert "return_plate" not in af._error_help()["actions"]


def test_notaus_sperre_beim_senden_aendert_nichts(lage):
    _leere_platte()
    lage["fehler"] = RuntimeError("Gestoppt")
    _abgelehnt("return_plate")
    assert af._farm["arm"] == {"holding": "empty", "from": "1-2", "job_id": 1}
    assert _fach("1-2")["status"] == "free"


@pytest.mark.parametrize("fall", ["notaus", "needs_home", "belegt", "gesperrt", "druckt",
                                  "laeuft", "ohne_gcode", "magazin", "unbekannt"])
def test_zuruecklegen_wird_nicht_angeboten(lage, monkeypatch, fall):
    _leere_platte()
    if fall == "notaus":
        lage["notaus"] = True
    elif fall == "needs_home":
        af._farm["needs_home"] = True
    elif fall == "belegt":
        rack_store.update_slot("1-2", "done")
    elif fall == "gesperrt":
        rack_store.update_slot("1-2", "locked")
    elif fall == "druckt":
        af._farm.update(running=True, paused=True, current_job_id=1,
                        jobs=[{**_job(1), "status": "printing"}])
    elif fall == "laeuft":
        af._farm.update(running=True, paused=False)
    elif fall == "ohne_gcode":
        storage.write_json(af.GEOMETRY_PATH, {})
        monkeypatch.setattr(af, "_read_sequences", lambda: None)     # auch kein app_op
    elif fall == "magazin":
        with rack_store.edit() as data:
            data["magazine_slot"] = 7
        af._farm["arm"]["from"] = "1-7"
    elif fall == "unbekannt":
        af._farm["arm"]["holding"] = "unknown"
    assert "return_plate" not in af._error_help()["actions"]
    _abgelehnt("return_plate")
    assert lage["sent"] == []
    if fall == "magazin":
        assert af._error_help()["note"] == farm_help.NOTE_MAGAZINE


# ── Nach dem Zurücklegen beginnt der Job neu ──
def test_nach_dem_zuruecklegen_faehrt_kein_schritt_ohne_platte(lage, monkeypatch):
    af._farm.update(running=True, paused=True, current_job_id=1,
                    jobs=[{**_job(1), "status": "running"}])
    _leere_platte(cls="printer_busy")
    _aktion("return_plate")
    assert af._farm["_restart_job"] is True
    with pytest.raises(af._RestartJob):
        af._mark_in_motion("place")
    with pytest.raises(af._RestartJob):
        af._assert_may_command_printer("Druck")

    async def schritt(*a):
        af._check_restart()
    monkeypatch.setattr(af, "_exec_step", schritt)
    with pytest.raises(af._RestartJob):       # auch „optional" schluckt das nicht
        asyncio.run(af._run_step_checked({"type": "app_op", "optional": True}, _job(1),
                                         Geraet(), True, 1, 0, [], []))


def _lauf(monkeypatch, sequenz, takte_max=60):
    takte = []

    async def schlaf(_):
        takte.append(1)
        if len(takte) > takte_max:
            af._farm["stopping"] = True
        await _ECHTES_SLEEP(0)

    async def nichts(*a, **kw):
        return None
    monkeypatch.setattr(af, "SessionLocal", DB)
    monkeypatch.setattr(af, "_exec_sequence", sequenz)
    monkeypatch.setattr(af, "_pick_job", _naechster)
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


async def _naechster(device, use_ams):
    offen = [j for j in af._farm["jobs"] if j["status"] == "pending"]
    return (offen[0] if offen else None), not offen


def test_haenger_mit_ueberspringen_faehrt_nicht_von_selbst_weiter(lage, monkeypatch):
    gestartet = []

    async def sequenz(steps, job, *a, **kw):
        gestartet.append(job["id"])
        raise af._MoveTimeout("Fahrt hängt")
    af._farm["error_strategy"] = {"move_timeout": "skip"}
    af._farm["jobs"] = [_job(1, object_height_mm=20), _job(2, object_height_mm=20)]
    _lauf(monkeypatch, sequenz)
    assert gestartet == [1]
    assert af._farm["error_class"] == "move_timeout"
    assert lage["push"][-1].endswith(farm_help.CLASSES["move_timeout"][1])


def test_neustart_des_jobs_nach_dem_zuruecklegen(lage, monkeypatch):
    gestartet = []

    async def sequenz(steps, job, *a, **kw):
        gestartet.append(job["id"])
        if len(gestartet) == 1:
            af._farm["_restart_job"] = True
            af._check_restart()
        af._farm["stopping"] = True
        raise RuntimeError("Gestoppt")
    af._farm["jobs"] = [_job(1, object_height_mm=20)]
    _lauf(monkeypatch, sequenz)
    assert gestartet == [1, 1] and not af._farm.get("_restart_job")


# ── Absturz mitten im Einlagern ──
def test_einlagern_steht_im_gesicherten_zustand(lage, monkeypatch):
    gesehen = []

    async def makro(script):
        gesehen.append(storage.read_json(af.STATE_PATH, {}).get("storing"))
    monkeypatch.setattr(af, "_do_macro", makro)
    asyncio.run(af._drive_step("store", "x", {"slot": "1-3"}))
    assert gesehen == ["1-3"]
    af._after_store({"slot": "1-3"})
    assert storage.read_json(af.STATE_PATH, {}).get("storing") is None


def test_unterbrochenes_einlagern_sperrt_das_fach(lage):
    rack_store.update_slot("1-3", "printing")
    storage.write_json(af.STATE_PATH, {"running": True, "storing": "1-3"})
    af._farm["recovery"] = storage.read_json(af.STATE_PATH, None)
    af._lock_interrupted_store()
    assert _fach("1-3")["status"] == "locked"
    assert "1-3" in asyncio.run(af.get_recovery())["slot_hint"]
    assert "storing" not in storage.read_json(af.STATE_PATH, {})


# ── Gestoppt mit Platte ──
def test_stopp_mit_platte_bietet_den_handgriff_an():
    _leere_platte(cls=None)
    af._settle_after_run()
    assert af._farm["error_class"] == "gripper_full"
    af._farm.update(error_class="move_timeout", needs_home=True)
    af._settle_after_run()
    assert af._farm["error_class"] == "move_timeout"


# ── Tempo und Druckername ──
def test_geraete_makro_bekommt_das_eingestellte_tempo(monkeypatch):
    """Ohne M220 liefe ein Makro nach „Auswerfen 300 %" mit 300 % weiter."""
    from app.routers import control
    gesendet = []

    class Antwort:
        status_code = 200

    class Klipper:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json):
            gesendet.append(json["script"])
            return Antwort()
    monkeypatch.setattr(af, "_do_macro", _ECHTES_MAKRO)
    monkeypatch.setattr(af, "SessionLocal", DB)
    monkeypatch.setattr(control, "notaus_aktiv", lambda db: False)
    monkeypatch.setattr(af.httpx, "AsyncClient", Klipper)
    storage.write_json(af.GEOMETRY_PATH, {"speed_factor": 80})
    asyncio.run(af._do_macro("PARK_OTTOEJECT"))
    asyncio.run(af._do_macro("G90\nM220 S50\nG1 X1"))        # App-G-code behält seins
    assert gesendet == ["G90\nM220 S80\nPARK_OTTOEJECT", "G90\nM220 S50\nG1 X1"]
    # Klipper trennt nur an \n: gesendet werden die Zeilen, die die Prüfungen sehen.
    asyncio.run(af._do_macro("G90\u2028M220 S50\rG1 X1"))
    assert gesendet[-1] == "G90\nM220 S50\nG1 X1"


@pytest.mark.parametrize("geometrie, name", [({}, "Werkbank U1"),
                                             ({"printer_name": "Eigener Name"}, "Eigener Name")])
def test_vorgabename_weicht_dem_geraetenamen(monkeypatch, geometrie, name):
    monkeypatch.setattr(farm_layout, "load",
                        lambda: farm_layout.from_geometry(geometrie, rack_store.load(), []))
    monkeypatch.setattr(af, "SessionLocal", DB)
    monkeypatch.setattr(af, "farm_device", lambda db: Geraet())
    assert [p["name"] for p in af._printer_pool()] == [name]


@pytest.mark.parametrize("cls,holding,bed,erwartet", [
    ("gripper_unknown", "unknown", "printed", "gripper_unknown"),
    ("gripper_unknown", "none", "printed", "confirmed"),
    ("gripper_full", "none", "empty", "confirmed"),
    ("bed_unknown", "empty", "unknown", "bed_unknown"),
    ("bed_unknown", "empty", "empty", "confirmed"),
])
def test_bestaetigter_handgriff_wird_nicht_weiter_verlangt(monkeypatch, cls, holding, bed, erwartet):
    for key, value in {"running": True, "paused": True, "error_class": cls, "bed": bed,
                       "arm": {"holding": holding, "from": "", "job_id": None}}.items():
        monkeypatch.setitem(af._farm, key, value)
    help_ = af._error_help()
    assert help_["class"] == erwartet
    if erwartet == "confirmed":
        assert help_["actions"] == ["resume", "stop"]
