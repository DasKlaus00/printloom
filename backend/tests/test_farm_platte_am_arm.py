"""Zweite unabhängige Prüfung: nie mit Platte referenzieren, nichts leer buchen, während
der Arm fährt, und zu hohe Drucke ohne Endlosschleife."""
import asyncio

import pytest

pytest.importorskip("fastapi")

import httpx  # noqa: E402
from fastapi import HTTPException  # noqa: E402

from height_mock import nichts_messbar  # noqa: E402
from app.routers import autofarm as af  # noqa: E402
from app.services import bambu_manager, farm_help, printer_guard, rack_store, storage  # noqa: E402

LEER = {"holding": "empty", "from": "1-7", "job_id": 7}
DRUCK = {"holding": "printed", "from": "", "job_id": 7}


class Drucker:
    id, name, model = 2, "X1C", "x1c"
    ip_address, port, serial_number, access_code = "printer.invalid", 7125, "S", "C"


class DB:
    def query(self, *a):
        return self

    def filter(self, *a):
        return self

    def first(self):
        return Drucker()

    def close(self):
        pass


def _job(**kw):
    return {**af.JobIn(id=7, fileId=1, fileName="teil.3mf", slot="2-1").model_dump(),
            "status": "sending", "object_height_mm": 30.0, **kw}


@pytest.fixture
def lage(monkeypatch, tmp_path):
    """Echte _exec_step/_do_macro bis zur HTTP-Grenze. `antwort(script)` → (Status, Text)."""
    lage = {"sent": [], "antwort": lambda s: (200, "")}

    class Client:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json=None):
            script = json["script"].replace("G90\n", "").replace("M220 S100\n", "")
            lage["sent"].append(script)
            code, body = lage["antwort"](script)

            class R:
                status_code, text = code, body
            return R()

    class Mod:
        AsyncClient, ReadTimeout, HTTPError = Client, httpx.ReadTimeout, httpx.HTTPError

    async def push(*a, **kw):
        return None

    monkeypatch.setattr(af, "httpx", Mod)
    monkeypatch.setattr(af, "SessionLocal", DB)
    monkeypatch.setattr("app.routers.control.notaus_aktiv", lambda db: False)
    monkeypatch.setattr(af._motion, "build_op", lambda g, op, **kw: f"OP_{op.upper()}")
    monkeypatch.setattr(af._motion, "mirror_rack_params", lambda name, n: name)
    monkeypatch.setattr(af, "_load_farm_geometry", lambda: {})
    monkeypatch.setattr(af, "_farm_printer", lambda g=None: None)
    monkeypatch.setattr(af, "_notify", push)
    monkeypatch.setattr(printer_guard, "live_state", lambda d, **kw: "FINISH")
    monkeypatch.setattr(bambu_manager, "fresh_report", lambda d, *a, **kw: True)
    monkeypatch.setattr(bambu_manager, "steady", lambda d: False)
    monkeypatch.setattr(af, "STATE_PATH", str(tmp_path / "farm_state.json"))
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    monkeypatch.setattr(af, "_stress_task", None)
    monkeypatch.setitem(af._stress, "running", False)
    for key, val in {"running": True, "paused": False, "stopping": False, "bed": "empty",
                     "arm": dict(LEER), "log": [], "needs_home": False, "geometry": {},
                     "jobs": [_job()], "current_job_id": 7, "error": None, "error_class": None,
                     "_restart_job": False, "_moving_plate": None, "recovery": None}.items():
        monkeypatch.setitem(af._farm, key, val)
    return lage


def _schritt(op, job=None):
    return af._exec_step({"type": "app_op", "value": op, "label": op}, job or _job(), Drucker(),
                         True, 20, 0, [])


async def _bis_pause(coro):
    """Schritt starten, bis die Farm anhält → (Task, Karte)."""
    task = asyncio.create_task(coro)
    for _ in range(100):
        await asyncio.sleep(0.02)
        if af._farm["paused"] or task.done():
            break
    assert af._farm["paused"], "die Farm hätte anhalten müssen"
    return task, af._error_help(fresh=True)


async def _fortsetzen(task):
    af._farm["paused"] = False
    return await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 5)


# ── Referenzfahrt nur mit leerem Greifer ─────────────────────────────────────

@pytest.mark.parametrize("grund", ["merker", "klipper"])
def test_einlegen_referenziert_nicht_mit_platte(lage, grund):
    if grund == "merker":
        af._farm["needs_home"] = True
    else:
        lage["antwort"] = lambda s: (400, "Must home axis first: 1.0 2.0")

    async def lauf():
        task, karte = await _bis_pause(_schritt("place"))
        assert karte["class"] == "gripper_full" and "confirm_gripper_empty" in karte["actions"]
        # Die Fahrt gab es nicht: Greifer und Bett stehen wie vorher.
        assert af._farm["arm"]["holding"] == "empty" and af._farm["bed"] == "empty"
        return (await _fortsetzen(task))[0]
    ergebnis = asyncio.run(lauf())
    assert isinstance(ergebnis, af._RestartJob)
    assert "OTTOEJECT_HOME" not in lage["sent"]
    assert af._farm["needs_home"] is True and af._farm["arm"]["holding"] == "none"


def test_einlagern_referenziert_nicht_mit_fertigem_druck(lage, monkeypatch):
    gesperrt = []
    monkeypatch.setattr(af, "_lock_store_slot", lambda *a: gesperrt.append(a))
    monkeypatch.setattr(af, "_assert_store_slot", lambda job: None)
    af._farm["arm"] = dict(DRUCK)
    lage["antwort"] = lambda s: (400, "Must home axis first")

    async def lauf():
        task, _ = await _bis_pause(_schritt("store", _job(status="printing")))
        assert af._farm["arm"]["holding"] == "printed"
        return (await _fortsetzen(task))[0]
    ergebnis = asyncio.run(lauf())
    assert "nicht eingelagert" in str(ergebnis)
    assert "OTTOEJECT_HOME" not in lage["sent"]
    assert gesperrt == []            # nichts gefahren → Fach bleibt frei


def test_mit_leerem_greifer_heilt_sich_die_farm_weiter_selbst(lage):
    af._farm["arm"] = dict(af._ARM_EMPTY)
    antworten = [(400, "Must home axis first"), (200, ""), (200, "")]
    lage["antwort"] = lambda s: antworten.pop(0)
    asyncio.run(_schritt("open_door"))
    assert lage["sent"] == ["OP_OPEN_DOOR", "OTTOEJECT_HOME", "OP_OPEN_DOOR"]


def test_gescheiterte_referenzfahrt_gilt_nicht_als_erledigt(lage):
    af._farm.update(arm=dict(af._ARM_EMPTY), needs_home=True)
    lage["antwort"] = lambda s: (503, "")
    with pytest.raises(RuntimeError):
        asyncio.run(af._do_macro("OTTOEJECT_HOME"))
    assert af._farm["needs_home"] is True
    lage["antwort"] = lambda s: (200, "")
    asyncio.run(af._do_macro("OTTOEJECT_HOME"))
    assert af._farm["needs_home"] is False


# ── „Leer" nur buchen, wenn der Arm steht ────────────────────────────────────

def test_quittieren_bei_fahrender_farm_abgelehnt(lage):
    with pytest.raises(HTTPException) as e:
        asyncio.run(af.dismiss_recovery({"arm_cleared": True, "bed_cleared": True}))
    assert e.value.status_code == 409
    assert af._farm["arm"] == LEER and not af._farm["_restart_job"]


def test_stresstest_bietet_und_nimmt_keine_bestaetigung(lage, monkeypatch):
    af._farm.update(running=False, error_class="move_timeout", error="alt",
                    arm={"holding": "unknown", "from": "1-7", "job_id": None})
    assert af._error_help()["actions"]          # ohne Stresstest gibt es sie
    monkeypatch.setitem(af._stress, "running", True)
    assert af._error_help() is None
    for aufruf in (lambda: af.dismiss_recovery({}),
                   lambda: af.recovery_action(af.RecoveryActionBody(
                       action="confirm_gripper_empty", error_class="move_timeout"))):
        with pytest.raises(HTTPException) as e:
            asyncio.run(aufruf())
        assert e.value.status_code == 409
    assert af._farm["arm"]["holding"] == "unknown"


def test_nach_stopp_gilt_der_stresstest_bis_zur_letzten_fahrt(lage, monkeypatch):
    async def lauf():
        fahrt = asyncio.create_task(asyncio.sleep(0.05))
        monkeypatch.setattr(af, "_stress_task", fahrt)
        waehrend = af._stress_busy()
        await fahrt
        return waehrend, af._stress_busy()
    assert asyncio.run(lauf()) == (True, False)


# ── Druck von Hand entnommen ─────────────────────────────────────────────────

def test_kein_auswurf_aus_dem_geleerten_drucker(lage, monkeypatch):
    af._farm.update(arm=dict(af._ARM_EMPTY), bed="printed")

    async def tor(*a, **kw):
        af._farm["bed"] = "empty"          # während der Pause bestätigt
    monkeypatch.setattr(af, "_printer_gate", tor)
    with pytest.raises(RuntimeError, match="von Hand entnommen"):
        asyncio.run(_schritt("eject", _job(status="printing")))
    assert lage["sent"] == []


# ── Zu hoch für das Regal ────────────────────────────────────────────────────

@pytest.fixture
def regal(lage):
    data = rack_store.load()
    storage.write_json(rack_store.SLOTS_PATH, data)
    return data


def test_zu_hoch_haelt_nicht_schon_im_druck_an(regal):
    asyncio.run(asyncio.wait_for(af._assign_slot_while_printing(_job(slot="1-0"), 5000.0), 2))
    assert af._farm["paused"] is False
    assert af._farm["jobs"][0]["slot"] == "2-1"      # nichts zugewiesen


def test_zu_hoch_endet_nach_der_bestaetigung(regal):
    af._farm.update(arm=dict(af._ARM_EMPTY), bed="printed", jobs=[_job(status="printing")])

    async def lauf():
        task, karte = await _bis_pause(af._assign_slot_for_height(_job(slot="1-0"), 5000.0))
        assert karte["class"] == "too_tall" and "confirm_bed_empty" in karte["actions"]
        r = await af.recovery_action(af.RecoveryActionBody(action="confirm_bed_empty",
                                                           error_class="too_tall"))
        assert r["error_help"]["class"] == "confirmed"
        return (await _fortsetzen(task))[0]
    assert "von Hand entnommen" in str(asyncio.run(lauf()))


@pytest.mark.parametrize("cls", ["no_slot", "all_deferred"])
def test_pausiert_beim_warten_kann_man_fortsetzen(cls):
    ctx = {"running": True, "holding": "none", "bed": "empty"}
    assert "resume" in farm_help.help_for(cls, {**ctx, "paused": True})["actions"]
    assert "resume" not in farm_help.help_for(cls, {**ctx, "paused": False})["actions"]


# ── Ausdrückliche Referenzfahrt mit Platte ───────────────────────────────────

@pytest.mark.parametrize("arm", [LEER, DRUCK])
def test_auch_die_ausdrueckliche_referenzfahrt_faehrt_nicht_mit_platte(lage, arm):
    af._farm["arm"] = dict(arm)
    with pytest.raises(af._NotHomed):
        asyncio.run(af._do_macro("OTTOEJECT_HOME"))
    assert lage["sent"] == []


@pytest.mark.parametrize("wartend", [0, 1])
@pytest.mark.parametrize("arm", ["empty", "printed"])
def test_platte_am_arm_nach_gescheitertem_job_haelt_die_farm_an(lage, monkeypatch, arm, wartend):
    """Einlagern oder Vorstart gescheitert, der Arm hält die Platte noch. Bis v1.1.93 parkte
    die Farm bei leerer Warteschlange und referenzierte vor dem nächsten Job mit ihr."""
    laeufe = []

    async def sequenz(steps, job, *a, **kw):
        laeufe.append(job["id"])
        if len(laeufe) == 1:
            af._set_arm(arm, "1-3", job["id"])
            raise RuntimeError("Bewegung abgelehnt")

    async def nichts(*a, **kw):
        return None

    async def wahl(device, use_ams):
        offen = [j for j in af._farm["jobs"] if j["status"] == "pending"]
        return (offen[0] if offen else None), not offen
    monkeypatch.setattr(af, "_exec_sequence", sequenz)
    monkeypatch.setattr(af, "_pick_job", wahl)
    for name in ("_crash_gate", "_ensure_ams_ready", "_read_energy_kwh"):
        monkeypatch.setattr(af, name, nichts)
    for name in ("_record_event", "_record_failure", "_record_completed", "_rack_update", "_release_reserved"):
        monkeypatch.setattr(af, name, lambda *a, **kw: None)
    monkeypatch.setattr(af, "_measure_job", nichts_messbar)
    monkeypatch.setattr(af, "_read_sequences", lambda: None)
    monkeypatch.setattr(af, "_refresh_live_settings", lambda: None)
    monkeypatch.setattr(af, "_now_in_operating_window", lambda *a: True)
    monkeypatch.setattr(af, "QUEUE_PATH", str(af.STATE_PATH) + ".queue")
    monkeypatch.setitem(af._farm, "idle", False)
    af._farm.update(arm=dict(af._ARM_EMPTY),
                    jobs=[{**_job(id=i), "status": "pending"} for i in range(1, 2 + wartend)])

    async def lauf():
        task, karte = await _bis_pause(af._run_farm(2, True, 1, 0, [], [{"type": "wait_print"}]))
        assert karte["class"] == "gripper_full" and lage["sent"] == [] and laeufe == [1]
        af._farm.update(stopping=True, paused=False)
        await asyncio.wait_for(task, 5)
    asyncio.run(lauf())
    assert "OTTOEJECT_HOME" not in lage["sent"]


def test_quittieren_waehrend_der_arm_faehrt_abgelehnt(lage):
    af._farm["paused"] = True

    async def lauf():
        async with af._arm_lock:
            await af.dismiss_recovery({"arm_cleared": True})
    with pytest.raises(HTTPException) as e:
        asyncio.run(lauf())
    assert e.value.status_code == 409 and af._farm["arm"] == LEER


def test_von_hand_genommen_ist_ein_eigener_grund(lage, monkeypatch):
    """Die Bergung nach einem Druckfehler fragt dann nicht ein zweites Mal."""
    af._farm.update(arm=dict(af._ARM_EMPTY), bed="printed")

    async def tor(*a, **kw):
        af._farm["bed"] = "empty"
    monkeypatch.setattr(af, "_printer_gate", tor)
    with pytest.raises(af._TakenByHand):
        asyncio.run(_schritt("eject", _job(status="printing")))


@pytest.mark.parametrize("arm,op,neu", [(DRUCK, "store", False), (LEER, "move_to_printer", True)])
def test_nach_einer_handfahrt_in_der_pause_keine_referenzfahrt_mit_platte(lage, monkeypatch, arm, op, neu):
    """Die Handfahrt macht den Inhalt unsicher. Bis v1.1.93 vergaß die Farm dabei die Platte
    und referenzierte nach dem Fortsetzen mit ihr."""
    monkeypatch.setattr(af, "_assert_store_slot", lambda job: None)
    af._farm.update(arm=dict(arm), needs_home=True)
    af.gripper_uncertain()
    af.gripper_uncertain()                      # zweiter Tipp auf den Pfeil
    assert af._farm["arm"]["holding"] == "unknown"

    async def lauf():
        task, karte = await _bis_pause(_schritt(op, _job(status="printing")))
        assert karte["class"] == "gripper_full"
        return (await _fortsetzen(task))[0]
    ergebnis = asyncio.run(lauf())
    assert lage["sent"] == [] and af._farm["arm"]["holding"] == "none"
    assert isinstance(ergebnis, af._RestartJob if neu else af._TakenByHand)


def test_von_hand_genommen_gilt_auch_im_optionalen_schritt(monkeypatch):
    async def schritt(*a, **kw):
        raise af._TakenByHand("x")
    monkeypatch.setattr(af, "_exec_step", schritt)
    with pytest.raises(af._TakenByHand):
        asyncio.run(af._run_step_checked({"optional": True}, {}, None, True, 1, 0, [], []))


@pytest.mark.parametrize("home,erlaubt", [(0, True), (2, False), (3, True)])
def test_referenzfahrt_mit_platte_faellt_schon_beim_start_auf(home, erlaubt):
    seq = [{"type": "app_op", "value": "open_door"}, {"type": "app_op", "value": "eject"},
           {"type": "app_op", "value": "store"}]
    seq.insert(home, {"type": "macro", "value": "OTTOEJECT_HOME"})
    codes = [p["code"] for p in af._validate_sequences({"seq_new": [], "seq_next": seq})]
    assert ("seq_home_with_plate" not in codes) is erlaubt
