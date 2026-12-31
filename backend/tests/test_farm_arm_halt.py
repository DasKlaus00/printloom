"""Vor der Fahrt aufgehalten (Beschleunigung nicht zurückgesetzt, Arm anderweitig belegt):
Gesendet wurde nichts, also darf daraus weder ein Fehlschlag noch ein Erfolg werden."""
import asyncio
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi import HTTPException  # noqa: E402

from app.routers import autofarm as af  # noqa: E402
from app.routers import control  # noqa: E402
from app.services import arm_accel, arm_owner, farm_help  # noqa: E402
from app.services import ottoeject_motion as motion  # noqa: E402
from test_arm_owner import FAHRT, G, FakeDB, _bis, _schritt, _weiter, farm, mr  # noqa: E402,F401

JOB = {"id": 1, "slot": "1-2"}


@pytest.fixture(autouse=True)
def merker(monkeypatch):
    Path(arm_accel.PATH).unlink(missing_ok=True)
    monkeypatch.setattr(af, "ACCEL_STILL_PAUSE_S", 0, raising=False)
    yield
    Path(arm_accel.PATH).unlink(missing_ok=True)


def kaputt():
    Path(arm_accel.PATH).write_text("{kaputt", "utf-8")


def offen():
    arm_accel.prepare("SET_VELOCITY_LIMIT ACCEL=400 ; printloom-accel old=100")


def scheitert(monkeypatch, fehler, mal=10_000, dabei=None):
    rest, rufe = [mal], []

    async def restore(url):
        rufe.append(url)
        if dabei:
            dabei()
        if rest[0]:
            rest[0] -= 1
            raise fehler()
        Path(arm_accel.PATH).unlink(missing_ok=True)

    monkeypatch.setattr(arm_accel, "restore", restore)
    offen()
    return rufe


async def _haelt(task):
    await _bis(lambda: af._farm["paused"] or task.done())
    assert not task.done(), task.exception() or "Schritt gilt als erledigt"


@pytest.mark.parametrize("fehler,cls,text", [
    (arm_accel.NotRestored, "arm_accel", arm_accel.NOT_RESTORED),
    (arm_accel.BrokenNote, "arm_accel_broken", arm_accel.BROKEN_NOTE),
    (arm_accel.StillMoving, "arm_busy", arm_accel.STILL_MOVING),
])
def test_optionales_tuer_oeffnen_gilt_nicht_als_erledigt(farm, monkeypatch, fehler, cls, text):
    scheitert(monkeypatch, fehler)

    async def lauf():
        task = asyncio.create_task(_schritt(optional=True, label="Tür öffnen", **G))
        await _haelt(task)
        assert af._farm["error_class"] == cls and af._farm["error"] == text
        assert "resume" in farm_help.help_for(cls, {"running": True, "paused": True})["actions"]
        assert farm.fahrten() == []
        Path(arm_accel.PATH).unlink()                     # behoben
        await _weiter()
        await asyncio.wait_for(task, 10)
    asyncio.run(lauf())
    assert len(farm.fahrten()) == 1


def test_halt_vor_dem_homen_laesst_den_fertigen_druck_liegen(farm, monkeypatch):
    async def leer(*a, **kw):
        pass
    for name in ("_saved_gate", "_require_plate", "_eject_room_gate"):
        monkeypatch.setattr(af, name, leer)
    monkeypatch.setattr(motion, "build_op", lambda *a, **kw: FAHRT)
    af._farm.update(bed="printed", needs_home=True)
    kaputt()

    async def lauf():
        task = asyncio.create_task(_schritt(type="app_op", value="eject"))
        await _haelt(task)
        assert farm.fahrten() == [] and af._farm["needs_home"] is True
        assert af._farm["bed"] == "printed" and af._farm["arm"]["holding"] == "none"
        assert "_moving_plate" not in af._farm
        Path(arm_accel.PATH).unlink()
        await _weiter()
        await asyncio.wait_for(task, 10)
    asyncio.run(lauf())
    fahrten = farm.fahrten()
    assert len(fahrten) == 2 and "OTTOEJECT_HOME" in fahrten[0] and "G1 X5" in fahrten[1]


def test_einlagern_sperrt_das_fach_nicht(farm, monkeypatch):
    gesperrt = []
    monkeypatch.setattr(af, "_lock_store_slot", lambda *a, **kw: gesperrt.append(a))
    af._farm["arm"] = {"holding": "printed", "from": "", "job_id": 1}
    kaputt()

    async def lauf():
        af._mark_in_motion("store")
        task = asyncio.create_task(af._redo(lambda: af._drive_step("store", FAHRT, JOB)))
        await _haelt(task)
        assert not gesperrt and af._farm["arm"]["holding"] == "printed" and "_storing" not in af._farm
        # Der Ausweg aus dem Halt: Notaus, dann „Betrieb fortsetzen“.
        await control.emergency_stop(FakeDB(farm.server.server_port))
        with pytest.raises(RuntimeError, match="Gestoppt"):
            await asyncio.wait_for(task, 10)

        async def bestaetigt(klipper):
            return True
        monkeypatch.setattr(control, "_restarted_with_config", bestaetigt)
        assert (await control.resume_operations(FakeDB(farm.server.server_port)))["success"]
    asyncio.run(lauf())
    assert farm.fahrten() == [] and not gesperrt and not arm_accel.pending()
    assert af._farm["arm"]["holding"] == "printed"


def test_arm_noch_unterwegs_wird_abgewartet(farm, monkeypatch):
    rufe = scheitert(monkeypatch, arm_accel.StillMoving, mal=3)
    asyncio.run(_schritt(**G))
    assert len(rufe) == 4 and len(farm.fahrten()) == 1 and not af._farm["paused"]


def test_arm_noch_unterwegs_wird_begrenzt_abgewartet(farm, monkeypatch):
    rufe = scheitert(monkeypatch, arm_accel.StillMoving)

    async def lauf():
        task = asyncio.create_task(_schritt(**G))
        await _haelt(task)
        assert len(rufe) == af.ACCEL_STILL_TRIES
        task.cancel()
    asyncio.run(lauf())


@pytest.mark.parametrize("was", ["stopp", "notaus"])
def test_beim_abwarten_gelten_stopp_und_notaus(farm, monkeypatch, was):
    def dabei():
        if was == "stopp":
            af._farm["stopping"] = True
        else:
            control._estops += 1

    rufe = scheitert(monkeypatch, arm_accel.StillMoving, dabei=dabei)
    with pytest.raises(RuntimeError, match="Gestoppt"):
        asyncio.run(_schritt(**G))
    assert len(rufe) == 1 and farm.fahrten() == []


def test_inzwischen_belegt_haelt_an(farm, monkeypatch):
    def dabei():
        af._hand_moves += 1

    scheitert(monkeypatch, arm_accel.NotRestored, mal=0, dabei=dabei)

    async def lauf():
        task = asyncio.create_task(_schritt(optional=True, **G))
        await _haelt(task)
        assert af._farm["error_class"] == "arm_busy" and af._farm["error"] == af.ARM_TAKEN
        assert farm.fahrten() == []
        task.cancel()
    asyncio.run(lauf())


def test_ausserhalb_der_farm_ist_es_eine_ablehnung(farm, monkeypatch):
    af._farm["running"] = False
    scheitert(monkeypatch, arm_accel.NotRestored)
    with pytest.raises(arm_owner.ArmRefused) as e:
        asyncio.run(af._do_macro(FAHRT))
    assert e.value.status == 502 and str(e.value) == arm_accel.NOT_RESTORED


# ── Handfahrt mit verrechneter Lage ─────────────────────────────────────────

def _zweites_fenster(monkeypatch):
    """Nach allen Prüfungen, während der Frage nach dem Arm-Besitz: eine zweite Handfahrt."""
    echt = arm_owner.require

    async def require(base, **kw):
        await echt(base, **kw)
        if kw.get("claim"):
            af.hand_move()

    monkeypatch.setattr(arm_owner, "require", require)


@pytest.fixture
def hand(farm, monkeypatch):
    af._farm["running"] = False
    monkeypatch.setitem(af._farm, "_hand_plate", False)
    monkeypatch.setattr(af, "_persist_state", lambda: True)
    monkeypatch.setattr(control.start_checks, "grab_problem", lambda *a, **k: None)
    monkeypatch.setattr(control, "_load_geometry", lambda: motion.merge_defaults({"gripper": "magnet"}))

    async def lage(*a):
        return {"x": 293.0, "y": 100.0, "accel": None}
    monkeypatch.setattr(af, "_empty_arm", lage)

    async def tief(*a):               # der Arm steckt im Fach: Auch ein Pfeil-Schritt kann berühren
        return {"position": [10, 340, 10, 0], "homed_axes": "xyz"}
    monkeypatch.setattr(control, "_toolhead", tief)
    monkeypatch.setattr(control, "_toolhead_at_rest", tief)
    return farm


def _op(mr):
    return control.run_ottoeject_op({"op": "grab", "rack": 1, "slot": 2}, FakeDB(mr.server.server_port))


def _jog(mr):
    return control.jog_ottoeject({"axis": "x", "delta": 1}, FakeDB(mr.server.server_port))


@pytest.mark.parametrize("weg", [_op, _jog])
def test_zweite_handfahrt_nach_der_pruefung_sendet_und_bucht_nichts(hand, monkeypatch, weg):
    _zweites_fenster(monkeypatch)
    with pytest.raises(HTTPException) as e:
        asyncio.run(weg(hand))
    assert e.value.status_code == 409 and e.value.detail == control.ARM_MOVED
    assert hand.fahrten() == [] and not af._farm.get("_hand_plate")


@pytest.mark.parametrize("weg", [_op, _jog])
def test_ohne_zweite_handfahrt_wird_gesendet_und_gebucht(hand, weg):
    asyncio.run(weg(hand))
    assert len(hand.fahrten()) == 1 and af._farm["_hand_plate"] is True


def test_send_script_nimmt_den_gelesenen_stand(hand, monkeypatch):
    db = FakeDB(hand.server.server_port)
    stand = af.hand_moves()
    asyncio.run(control._send_script(db, FAHRT, read_at=stand))          # eigene Fahrt zählt mit
    with pytest.raises(HTTPException) as e:
        asyncio.run(control._send_script(db, FAHRT, "grab", read_at=stand))
    assert e.value.detail == control.ARM_MOVED
    assert len(hand.fahrten()) == 1 and not af._farm.get("_hand_plate")


# ── Zurücksetzen nur am eigenen Arm ─────────────────────────────────────────

@pytest.mark.parametrize("fehler", [arm_owner.ArmRefused, arm_owner.ArmUnreachable])
def test_nach_gescheiterter_fahrt_nichts_an_einen_fremden_arm(farm, monkeypatch, fehler):
    async def require(base, **kw):
        raise fehler("fremd")

    monkeypatch.setattr(arm_owner, "require", require)
    offen()
    asyncio.run(arm_accel.restore_quietly(f"{farm.base}/printer/gcode/script"))
    assert farm.fahrten() == [] and arm_accel.pending()


def test_unbekannter_besitz_setzt_vor_der_handfahrt_nichts_zurueck(farm, monkeypatch):
    async def require(base, **kw):
        raise arm_owner.ArmUnreachable(arm_owner.NO_ANSWER)

    monkeypatch.setattr(arm_owner, "require", require)
    monkeypatch.setattr(af, "motion_owner", lambda **kw: None)
    offen()
    with pytest.raises(HTTPException) as e:
        asyncio.run(control._reset_accel_first(FakeDB(farm.server.server_port)))
    assert e.value.status_code == 502
    assert farm.fahrten() == [] and arm_accel.pending()


# ── Bettfahrt neben dem Arm, Vorstart ───────────────────────────────────────

def test_bettfahrt_wartet_eine_inzwischen_ausgeloeste_pause_ab(farm, monkeypatch):
    gesendet = []

    async def tor(*a, **kw):
        if not gesendet and not af._farm.get("_einmal"):
            af._farm["_einmal"] = af._farm["paused"] = True      # der Arm hält gerade an

    async def fahrt(*a, **kw):
        pass

    monkeypatch.setattr(af, "_bed_move_gate", tor)
    monkeypatch.setattr(af, "_do_macro", fahrt)
    monkeypatch.setattr(af, "_assert_may_command_printer", lambda *a: None)
    monkeypatch.setattr(af.printer_link, "send_gcode", lambda d, g: gesendet.append(g) or True)

    async def lauf():
        task = asyncio.create_task(af._run_group([G, {"type": "bambu_move", "z": 200}], JOB, None,
                                                 False, 1, 0, [], []))
        await asyncio.sleep(0.8)
        assert gesendet == []
        await _weiter()
        await _bis(lambda: gesendet)
        task.cancel()
    asyncio.run(lauf())
    assert len(gesendet) == 1


def test_unbekannte_op_im_vorstart_macht_ihn_unvollstaendig(farm):
    steps = [{"type": "app_op", "value": "gibtsnicht"}]
    assert asyncio.run(af._prep_steps(steps, "1-1", None)) is False


@pytest.mark.parametrize("grund", [None, "camera_warning", "bed_unknown"])
@pytest.mark.parametrize("wann", ["beim Warten", "nach dem Zurücksetzen"])
def test_pause_waehrend_des_wartens_haelt_die_fahrt_auf(farm, monkeypatch, wann, grund):
    """Nach „Pause“ steht vielleicht jemand am Arm: Er darf nicht losfahren, sobald Klipper ruht.
    Hat etwas anderes angehalten, bleibt dessen Grund auf der Karte stehen."""
    gedrueckt = []
    monkeypatch.setitem(af._farm, "error_class", None)

    def dabei():
        if not gedrueckt:
            gedrueckt.append(1)
            if grund:
                af._halt(grund, "Grund", pause=True)
            af._farm["paused"] = True
    scheitert(monkeypatch, arm_accel.StillMoving, mal=1 if wann == "beim Warten" else 0, dabei=dabei)

    async def lauf():
        task = asyncio.create_task(_schritt(**G))
        await _bis(lambda: gedrueckt or task.done())
        await asyncio.sleep(0.05)
        assert not task.done() and af._farm["paused"] and farm.fahrten() == []
        assert af._farm.get("error_class") == grund
        await _weiter()
        await asyncio.wait_for(task, 10)
    asyncio.run(lauf())
    assert len(farm.fahrten()) == 1


def test_abgenommener_druck_waehrend_der_referenzfahrt_bleibt_von_hand(farm, monkeypatch):
    af._farm.update(needs_home=True)
    echt = af._do_macro

    async def fahrt(name, *a, **kw):
        if "OTTOEJECT_HOME" in name:
            raise af._TakenByHand("Druck von Hand vom Greifer genommen — nicht eingelagert")
        return await echt(name, *a, **kw)
    monkeypatch.setattr(af, "_do_macro", fahrt)
    with pytest.raises(af._TakenByHand):
        asyncio.run(echt(FAHRT))
    assert af._farm["needs_home"] is True and farm.fahrten() == []
