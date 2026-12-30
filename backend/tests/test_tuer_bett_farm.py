"""„Tür öffnen“ ∥ Bett über den echten Farm-Weg (farm_simulator: echter _run_farm, echter
Vorstart). Schrittform wie in einer echten Anlage: Homen, Tür und „Vor Drucker fahren“ tragen ⏱;
die Tür darf nicht vorgezogen werden und bleibt deshalb nach dem Druckende stehen."""
import asyncio

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af  # noqa: E402
from app.services import printer_link, storage  # noqa: E402
from farm_simulator import NEW, NEXT, SCHLAF, _s, api, bis, ende, farm, fertig, jobs, regal, start  # noqa: E402,F401

VOR = NEXT[:NEXT.index(next(s for s in NEXT if s["type"] == "wait_print")) + 1]
ZYKLUS = VOR + [
    _s("macro", "OTTOeject homen", "OTTOEJECT_HOME", optional=True, prep=True),
    _s("app_op", "Tür öffnen", "open_door", prep=True),
    _s("app_op", "Vor Drucker fahren", "move_to_printer", optional=True, prep=True),
    _s("bambu_move", "Bambu Position Z200", z=200, feed=3000, parallel=False),
    _s("app_op", "Auswerfen", "eject"),
    _s("app_op", "Platte zurücklegen", "store")]


def _anlage(farm, monkeypatch, schalter=True, vorstart=True, bett_ok=True, kaputt=None, aendern=None):
    """→ Ereignisse ab dem Druckende bis zum Auswerfen."""
    regal(farm)
    jobs(1)
    storage.write_json(af.SEQ_PATH, {"schema_version": af.SEQ_SCHEMA_VERSION, "seq_new": NEW, "seq_next": ZYKLUS})
    settings = storage.read_json(af.SETTINGS_PATH, {})
    storage.write_json(af.SETTINGS_PATH, {**settings, "door_bed_parallel": schalter})
    log = []

    status = farm.status

    def melden():
        antwort = status()
        p = antwort["print"]
        if p["gcode_state"] == "RUNNING":
            if vorstart:
                p["mc_remaining_time"] = 1
            if aendern and not farm.geaendert:
                farm.geaendert = True
                storage.write_json(af.SEQ_PATH, {"schema_version": af.SEQ_SCHEMA_VERSION,
                                                 "seq_new": NEW, "seq_next": aendern})
        return antwort
    farm.status, farm.geaendert = melden, False

    async def vor_fahrt(name):
        if farm.drucker["state"] == "FINISH" or (vorstart and farm.starts):
            log.append(f"{name} beginnt")
            if "opening door" in name.lower():
                await SCHLAF(0.3)
            log.append(f"{name} fertig")
    farm.vor_fahrt = vor_fahrt
    if kaputt:
        farm.stoerung = lambda name: "abgelehnt" if kaputt in name.lower() else None

    def send_gcode(device, gcode):
        if not farm.starts:
            return True                  # Bett auf Übergabehöhe vor dem ersten Einlegen
        log.append("Bett gesendet")
        return bett_ok
    monkeypatch.setattr(printer_link, "send_gcode", send_gcode)
    echt = af._exec_step

    async def step(st, *a, **kw):
        await echt(st, *a, **kw)
        if st["type"] == "bambu_move" and farm.starts:
            log.append("Bett fertig")
    monkeypatch.setattr(af, "_exec_step", step)

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(lambda: fertig() or af._farm["paused"])
            await ende(c)
    asyncio.run(asyncio.wait_for(ablauf(), 40))
    return log


def _i(log, anfang, ende_):
    treffer = [i for i, z in enumerate(log) if anfang in z.lower() and z.endswith(ende_)]
    assert treffer, (anfang, ende_, log)
    return treffer[0]


def _tuer(log, ende_):
    treffer = [i for i, z in enumerate(log) if "opening door" in z.lower() and z.endswith(ende_)]
    assert treffer, log
    return treffer[-1]


def _gleichzeitig(log):
    assert log.index("Bett gesendet") < _tuer(log, "fertig"), log
    auswurf = next(i for i, z in enumerate(log) if "removing" in z.lower() and z.endswith("beginnt"))
    assert auswurf > _tuer(log, "fertig") and auswurf > log.index("Bett fertig"), log


def _nacheinander(log):
    assert _tuer(log, "fertig") < log.index("Bett gesendet"), log


@pytest.mark.parametrize("vorstart", [True, False])
def test_tuer_und_bett_gleichzeitig_mit_und_ohne_vorstart(farm, monkeypatch, vorstart):
    log = _anlage(farm, monkeypatch, vorstart=vorstart)
    _gleichzeitig(log)
    # „Vor Drucker fahren“ ist vor der Tür erledigt, ob vorgezogen oder am Druckende nachgeholt.
    vor_drucker = [i for i, z in enumerate(log) if "moving to" in z.lower()
                   and z.endswith("fertig")]
    assert vor_drucker and vor_drucker[0] < _tuer(log, "beginnt"), log
    assert any("Vorstart-Fallback" in z for z in af._farm["log"]) is not vorstart
    assert farm.verstoesse == [] and list(farm.faecher.values()).count("druck") == 1
    assert storage.read_json(af.SEQ_PATH, {})["seq_next"] == ZYKLUS


@pytest.mark.parametrize("vorstart", [True, False])
def test_schalter_aus_reihenfolge_wie_vorher(farm, monkeypatch, vorstart):
    log = _anlage(farm, monkeypatch, schalter=False, vorstart=vorstart)
    _nacheinander(log)
    assert not any("gleichzeitig" in z for z in af._farm["log"])
    assert farm.verstoesse == []


def test_abgebrochener_vorstart_bleibt_nacheinander(farm, monkeypatch):
    log = _anlage(farm, monkeypatch, kaputt="moving to")
    assert any("Warnung Vorstart" in z for z in af._farm["log"]), af._farm["log"]
    _nacheinander(log)


def test_waehrend_des_drucks_eingefuegter_schritt_wird_nicht_uebersprungen(farm, monkeypatch):
    bett = next(i for i, s in enumerate(ZYKLUS) if s["type"] == "bambu_move")
    neu = ZYKLUS[:bett] + [_s("delay", "Warten", seconds=1)] + ZYKLUS[bett:]
    log = _anlage(farm, monkeypatch, aendern=neu)
    _nacheinander(log)
    assert storage.read_json(af.SEQ_PATH, {})["seq_next"] == neu


def test_bett_scheitert_waehrend_die_tuer_faehrt(farm, monkeypatch):
    log = _anlage(farm, monkeypatch, bett_ok=False)
    assert log.index("Bett gesendet") < _tuer(log, "fertig")
    assert not any("removing" in z.lower() for z in log)
    assert af._farm["jobs"] == [] or af._farm["jobs"][0]["status"] == "error"
    assert farm.verstoesse == []
