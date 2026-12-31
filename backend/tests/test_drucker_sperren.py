"""Drucker-Befehle nur bei freiem Drucker: Bett-G-code, Kalibrierung, AMS, Direktdruck.

Bis v1.1.43 prüften diese Endpunkte höchstens den Cache-Status, und ein leerer Cache
ließ Kalibrierung und AMS durch. Ein Bett-G-code ging auch mitten in die Farm, und
nach einem Notaus fuhr das Bett weiter.
"""
import asyncio
import inspect

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402

from app.models.models import PrinterType  # noqa: E402
from app.routers import autofarm as af  # noqa: E402
from app.routers import bed_check, printer  # noqa: E402
from app.services import arm_owner, bambu_manager, mcp_access, printer_guard  # noqa: E402


class Drucker:
    id, name, device_type = 2, "X1C", PrinterType.BAMBU_LAB
    ip_address, serial_number, access_code = "10.0.0.5", "00M00A000000000", "12345678"

    def __init__(self, aktiv=True):
        self.is_active = aktiv


class FakeDB:
    def __init__(self, aktiv=True):
        self.geraete = [Drucker(aktiv)]

    def query(self, *a):
        db = self

        class Q:
            def filter(self, *a, **kw):
                return self

            def first(self):
                return db.geraete[0]

            def all(self):
                return list(db.geraete)
        return Q()


@pytest.fixture
def lage(monkeypatch):
    zustand = {"state": "FINISH"}

    def boom(*a, **kw):
        raise AssertionError("Befehl ging trotz Sperre an den Drucker")
    for name in ("send_gcode", "publish_command", "start_print"):
        monkeypatch.setattr(bambu_manager, name, boom)
    monkeypatch.setattr(printer_guard, "live_state", lambda device, **kw: zustand["state"])
    monkeypatch.setitem(af._farm, "running", False)
    monkeypatch.setitem(af._farm, "paused", False)
    # Echte Form: Die Farm kennt die ID ihres Druckers.
    monkeypatch.setitem(af._farm, "bambu_id", Drucker.id)
    monkeypatch.setitem(af._stress, "running", False)
    monkeypatch.setattr(af, "_stress_task", None)
    return zustand


BEFEHLE = [
    ("bett-gcode", lambda db: printer.send_gcode(2, "G28", db=db)),
    ("kalibrierung", lambda db: printer.calibrate_printer(2, {}, db=db)),
    ("ams-laden", lambda db: printer.ams_load_filament(2, {"tray": 0}, db=db)),
    ("ams-entladen", lambda db: printer.ams_unload_filament(2, db=db)),
    ("direktdruck", lambda db: printer.send_file_to_printer(2, 1, db=db)),
]
IDS = [n for n, _ in BEFEHLE]


def _abgelehnt(coro, wort):
    with pytest.raises(HTTPException) as e:
        asyncio.run(coro)
    assert e.value.status_code == 409, e.value.detail
    assert wort in e.value.detail


@pytest.mark.parametrize("name,aufruf", BEFEHLE, ids=IDS)
def test_nach_notaus(name, aufruf, lage):
    _abgelehnt(aufruf(FakeDB(aktiv=False)), "Notaus")


@pytest.mark.parametrize("name,aufruf", BEFEHLE, ids=IDS)
@pytest.mark.parametrize("pausiert", [False, True])
def test_bei_laufender_farm_auch_pausiert(name, aufruf, pausiert, lage, monkeypatch):
    if pausiert and name.startswith("ams"):
        pytest.skip("Filamentwechsel in der Farm-Pause ist erlaubt (eigener Test)")
    monkeypatch.setitem(af._farm, "running", True)
    monkeypatch.setitem(af._farm, "paused", pausiert)
    _abgelehnt(aufruf(FakeDB()), "Auto Farm")


def test_filamentwechsel_in_der_farm_pause(lage, monkeypatch):
    """Dafür pausiert man die Farm (Spule leer): AMS entladen geht dann."""
    monkeypatch.setitem(af._farm, "running", True)
    monkeypatch.setitem(af._farm, "paused", True)
    lage["state"] = "PAUSE"
    gesendet = []
    monkeypatch.setattr(bambu_manager, "publish_command", lambda d, cmd: gesendet.append(cmd) or True)
    asyncio.run(printer.ams_unload_filament(2, db=FakeDB()))
    assert gesendet


def test_zweiter_drucker_bleibt_bei_laufender_farm_bedienbar(lage, monkeypatch):
    monkeypatch.setitem(af._farm, "running", True)
    monkeypatch.setitem(af._farm, "bambu_id", 99)    # die Farm bedient einen anderen
    gesendet = []
    monkeypatch.setattr(bambu_manager, "send_gcode", lambda d, g: gesendet.append(g) or True)
    monkeypatch.setattr(bambu_manager, "last_status", lambda d: {})
    monkeypatch.setattr(printer.asyncio, "sleep", _sofort)
    asyncio.run(printer.send_gcode(2, "G28", db=FakeDB()))
    assert gesendet == ["G28"]


def test_stresstest_sperrt_auch_den_zweiten_drucker(lage, monkeypatch):
    monkeypatch.setitem(af._stress, "running", True)
    monkeypatch.setitem(af._farm, "bambu_id", 99)
    _abgelehnt(printer.send_gcode(2, "G28", db=FakeDB()), "Stresstest")


async def _sofort(_):
    return None


@pytest.mark.parametrize("name,aufruf", BEFEHLE, ids=IDS)
def test_drucker_druckt(name, aufruf, lage):
    lage["state"] = "RUNNING"
    _abgelehnt(aufruf(FakeDB()), "belegt")


@pytest.mark.parametrize("name,aufruf", BEFEHLE, ids=IDS)
def test_zustand_unbekannt(name, aufruf, lage):
    lage["state"] = None
    _abgelehnt(aufruf(FakeDB()), "unbekannt")


def test_filamentwechsel_in_der_pause_ist_erlaubt(lage, monkeypatch):
    lage["state"] = "PAUSE"
    gesendet = []
    monkeypatch.setattr(bambu_manager, "publish_command", lambda d, cmd: gesendet.append(cmd) or True)
    monkeypatch.setattr(bambu_manager, "last_status", lambda d: {})
    r = asyncio.run(printer.ams_unload_filament(2, db=FakeDB()))
    assert r["success"] and gesendet[0]["print"]["command"] == "unload_filament"


def test_kalibrierung_in_der_pause_nicht(lage):
    lage["state"] = "PAUSE"
    _abgelehnt(printer.calibrate_printer(2, {}, db=FakeDB()), "belegt")


# ── Zwei Printloom an einem Arm ─────────────────────────────────────────────

ARM = "http://arm.invalid:7125"


@pytest.fixture
def arm(lage, monkeypatch, _arm_datenbank):
    """OTTOeject eingerichtet; die Besitzer-Datenbank liegt im Speicher (conftest)."""
    monkeypatch.setattr(af, "_arm_base", lambda: ARM)
    alt = dict(af._farm)
    af._farm.pop("arm_check", None)
    af._farm.pop("recovery", None)
    yield _arm_datenbank
    af._farm.clear()
    af._farm.update(alt)


def _eintrag(wer, zuletzt):
    return {"instance": wer, "session": arm_owner.SESSION, "name": "anderer", "since": "2030-01-01T10:00:00+00:00",
            "farm_running": True, "last_mover": zuletzt}


@pytest.mark.parametrize("name,aufruf", BEFEHLE, ids=IDS)
def test_fremder_arm_sperrt_auch_den_drucker(name, aufruf, arm):
    """Der Arm des anderen Printloom kann im Drucker stehen, der Drucker meldet trotzdem FINISH."""
    arm[ARM] = _eintrag("f" * 32, "f" * 32)
    _abgelehnt(aufruf(FakeDB()), arm_owner.FOREIGN)


@pytest.mark.parametrize("name,aufruf", BEFEHLE, ids=IDS)
def test_unlesbarer_besitzer_sperrt_den_drucker(name, aufruf, arm):
    arm[ARM] = "kaputt"
    _abgelehnt(aufruf(FakeDB()), arm_owner.UNREADABLE)


@pytest.mark.parametrize("name,aufruf", BEFEHLE, ids=IDS)
def test_nach_uebernahme_erst_bestaetigen(name, aufruf, arm):
    arm[ARM] = _eintrag(arm_owner.instance_id(), "f" * 32)
    _abgelehnt(aufruf(FakeDB()), arm_owner.UNCHECKED)
    assert af._farm["arm_check"] is True
    arm[ARM] = _eintrag(arm_owner.instance_id(), arm_owner.instance_id())
    _abgelehnt(aufruf(FakeDB()), arm_owner.UNCHECKED)      # bis ein Mensch bestätigt


@pytest.mark.parametrize("besitzer", ["frei", "eigen", "offline"])
def test_eigener_oder_ausgeschalteter_arm_sperrt_nicht(besitzer, arm, monkeypatch):
    if besitzer == "eigen":
        arm[ARM] = _eintrag(arm_owner.instance_id(), arm_owner.instance_id())
    if besitzer == "offline":
        _offline(monkeypatch)
    vorher = dict(arm)
    gesendet = []
    monkeypatch.setattr(bambu_manager, "send_gcode", lambda d, g: gesendet.append(g) or True)
    monkeypatch.setattr(bambu_manager, "last_status", lambda d: {})
    monkeypatch.setattr(printer.asyncio, "sleep", _sofort)
    asyncio.run(printer.send_gcode(2, "G28", db=FakeDB()))
    assert gesendet == ["G28"] and arm == vorher           # nur gelesen, nichts eingetragen


def test_arm_ohne_antwort_sperrt_eine_ki(arm, monkeypatch):
    _offline(monkeypatch)
    with mcp_access.acting("write"), pytest.raises(HTTPException) as e:
        asyncio.run(af.assert_arm_not_foreign())
    assert e.value.detail == arm_owner.NO_ANSWER


def _offline(monkeypatch, art=arm_owner.ArmOffline):
    async def weg(*a, **kw):
        raise art(arm_owner.NO_ANSWER)
    monkeypatch.setattr(arm_owner, "_request", weg)
    monkeypatch.setattr(arm_owner, "READ_PAUSE_S", 0)


@pytest.mark.parametrize("name,aufruf", BEFEHLE, ids=IDS)
@pytest.mark.parametrize("was", ["notaus", "uebernahme", "rechte"])
def test_waehrend_der_abfragen_kommt_etwas_dazwischen(name, aufruf, was, lage, monkeypatch):
    """Die Abfragen dauern Sekunden. Was inzwischen geschah, zählt direkt vor dem Befehl."""
    monkeypatch.setitem(af._farm, "arm_check", False)
    dazwischen = {"jetzt": False}

    def status(device, **kw):
        dazwischen["jetzt"] = True
        if was == "uebernahme":
            af._farm["arm_check"] = True
        return "FINISH"
    monkeypatch.setattr(printer_guard, "live_state", status)
    monkeypatch.setattr(af, "_notaus_aktiv", lambda: was == "notaus" and dazwischen["jetzt"])
    if was != "rechte":
        return _abgelehnt(aufruf(FakeDB()), "Notaus" if was == "notaus" else arm_owner.UNCHECKED)
    monkeypatch.setattr(af, "refuse_ai_print", lambda *a: None)
    monkeypatch.setattr(mcp_access, "grant", lambda: None if dazwischen["jetzt"] else "write")

    async def ki():
        with mcp_access.acting("write"):
            await aufruf(FakeDB())
    _abgelehnt(ki(), "access was changed")


def test_nicht_lesbare_datenbank_ist_kein_freier_arm(lage, monkeypatch):
    def kaputt():
        raise SQLAlchemyError("weg")

    class Kaputt:
        def query(self, *a):
            kaputt()

        def close(self):
            pass
    monkeypatch.setattr(af, "SessionLocal", Kaputt)
    _abgelehnt(printer.send_gcode(2, "G28", db=FakeDB()), "Notaus")


def test_offene_bestaetigung_bleibt_ohne_ottoeject_erreichbar(lage, monkeypatch):
    from app.routers import control

    class OhneArm(FakeDB):
        def __init__(self):
            self.geraete = [None]
    monkeypatch.setitem(af._farm, "arm_check", True)
    assert asyncio.run(control.get_arm_owner(OhneArm())) == {"state": "none", "foreign": False, "check": True}


@pytest.mark.parametrize("fremd", [True, False])
def test_farm_fortsetzen_nur_mit_eigenem_arm(arm, monkeypatch, fremd):
    """„Fortsetzen“ schickt sofort „resume“ an den Drucker, in dem der fremde Arm stehen kann."""
    befehle = []

    async def cmd(was):
        befehle.append(was)
    monkeypatch.setattr(af, "_send_print_cmd", cmd)
    monkeypatch.setattr(af, "_assert_released", lambda: None)
    monkeypatch.setattr(af, "_persist_state", lambda: True)
    af._farm.update(running=True, paused=True, stopping=False, bed="empty")
    wer = "f" * 32 if fremd else arm_owner.instance_id()
    arm[ARM] = _eintrag(wer, wer)
    if fremd:
        _abgelehnt(af.pause_farm(af.PauseBody(paused=False)), arm_owner.FOREIGN)
        assert befehle == [] and af._farm["paused"] is True
    else:
        assert asyncio.run(af.pause_farm(af.PauseBody(paused=False)))["paused"] is False
        assert befehle == ["resume"]


@pytest.mark.parametrize("action,geht", [("resume", False), ("pause", True), ("cancel", True)])
def test_u1_anhalten_geht_immer_fortsetzen_nur_mit_eigenem_arm(arm, monkeypatch, action, geht):
    arm[ARM] = _eintrag("f" * 32, "f" * 32)
    gesendet = []

    async def senden(device, was):
        gesendet.append(was)
    monkeypatch.setattr(printer, "_need_moonraker", lambda *a: Drucker())
    monkeypatch.setattr(printer.moonraker_printer, "print_action", senden)
    if geht:
        asyncio.run(printer.moonraker_action(2, {"action": action}, db=FakeDB()))
        assert gesendet == [action]
    else:
        _abgelehnt(printer.moonraker_action(2, {"action": action}, db=FakeDB()), arm_owner.FOREIGN)
        assert gesendet == []


def test_farm_fragt_vor_jedem_druckstart_nach_dem_arm():
    """Zwischen Schrittbeginn und Startbefehl liegen Upload und Haltepausen. Quelltext-Prüfung:
    `_arm_gate` steht direkt vor der letzten Prüfung jeder Startstelle."""
    quelle = inspect.getsource(af)
    for was in ("Druck starten", "Homing starten"):
        teile = quelle.split(f'_assert_may_command_printer("{was}")')
        assert len(teile) == 3
        assert all("await _arm_gate()" in t.rstrip().splitlines()[-1] for t in teile[:-1]), was


def test_bestaetigen_geht_auch_bei_ausgeschaltetem_ottoeject(arm, monkeypatch):
    fremd = _eintrag(arm_owner.instance_id(), "f" * 32)
    arm[ARM] = fremd
    _abgelehnt(af.assert_arm_not_foreign(), arm_owner.UNCHECKED)
    monkeypatch.setattr(af, "_persist_state", lambda: True)
    with monkeypatch.context() as m:
        _offline(m)
        asyncio.run(af.arm_checked())
        asyncio.run(af.assert_arm_not_foreign())        # Drucker wieder nutzbar
    assert arm[ARM] == fremd
    _abgelehnt(af.assert_arm_not_foreign(), arm_owner.UNCHECKED)      # Arm wieder da: neu fragen


def test_bettpruefung_bricht_vor_dem_schritt_ab(arm, monkeypatch):
    arm[ARM] = _eintrag("f" * 32, "f" * 32)
    monkeypatch.setattr(bed_check, "_assert_still", lambda *a: None)
    _abgelehnt(bed_check._drive(Drucker(), [("G1 Z100", 1.0)], ()), arm_owner.FOREIGN)


def test_antwortet_die_datenbank_mit_fehler_gilt_der_arm_nicht_als_aus(arm, monkeypatch):
    _offline(monkeypatch, arm_owner.ArmUnreachable)
    for offen, aufruf in ((False, printer.send_gcode(2, "G28", db=FakeDB())), (True, af.arm_checked())):
        af._farm["arm_check"] = offen
        with pytest.raises(HTTPException) as e:
            asyncio.run(aufruf)
        assert e.value.status_code == 502 and e.value.detail == arm_owner.NO_ANSWER
    assert af._farm["arm_check"] is True


@pytest.mark.parametrize("was", ["uebernahme", "rechte"])
def test_fortsetzen_prueft_nach_der_abfrage_noch_einmal(arm, monkeypatch, was):
    lesen, rechte = arm_owner._request, {"grant": "write"}

    async def request(*a, **kw):
        if was == "uebernahme":
            af._farm["arm_check"] = True
        rechte["grant"] = None
        return await lesen(*a, **kw)
    monkeypatch.setattr(arm_owner, "_request", request)
    monkeypatch.setattr(mcp_access, "grant", lambda: rechte["grant"])
    monkeypatch.setattr(af, "_assert_released", lambda: None)
    monkeypatch.setattr(af, "_send_print_cmd", lambda *a: pytest.fail("gesendet"))
    af._farm.update(running=True, paused=True, stopping=False, bed="empty")

    async def ki():
        with mcp_access.acting("write"):
            await af.pause_farm(af.PauseBody(paused=False))
    _abgelehnt(ki(), arm_owner.UNCHECKED if was == "uebernahme" else "access was changed")
    assert af._farm["paused"] is True


def test_abgelehntes_ueberspringen_bleibt_nicht_vorgemerkt(arm, monkeypatch):
    arm[ARM] = _eintrag("f" * 32, "f" * 32)
    monkeypatch.setattr(af, "_error_help", lambda **kw: {"class": "ams_unmatched", "actions": ["skip_job"]})
    af._farm.update(running=True, paused=True, stopping=False)
    af._farm.pop("_skip_job", None)
    _abgelehnt(af.recovery_action(af.RecoveryActionBody(action="skip_job", error_class="ams_unmatched")),
               arm_owner.FOREIGN)
    assert not af._farm.get("_skip_job")
