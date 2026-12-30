"""Dauer je Schritt eines Plattenwechsels (Druckende bis nächster Druckstart).

Die Uhr ist gestellt: Jeder Schritt „dauert“, was der Test vorgibt. Ausgeführt wird die echte
`_exec_sequence` samt `_run_step_checked`; nur `_exec_step` ist ersetzt.
"""
import asyncio
import json

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af  # noqa: E402
from app.services import storage, step_times  # noqa: E402

_ECHTER_SCHRITT = af._exec_step


@pytest.fixture
def uhr(monkeypatch, tmp_path):
    zeit = {"t": 1000.0, "pause": {}, "fehler": set()}
    monkeypatch.setattr(step_times, "_clock", lambda: zeit["t"])
    monkeypatch.setattr(step_times, "PATH", str(tmp_path / "step_times.json"))
    monkeypatch.setattr(step_times, "_change", None)

    async def exec_step(st, *a, **kw):
        label = st.get("label")
        if st.get("type") == "wait_print":
            step_times.begin(af._waiting_for_people)     # wie der echte Schritt am Druckende
            return
        if label in zeit["pause"]:           # erst Pause, dann die eigentliche Arbeit
            af._farm["paused"] = True
            step_times._change.advance()
            zeit["t"] += zeit["pause"][label]
            af._farm["paused"] = False
            step_times._change.advance()
        zeit["t"] += st.get("seconds", 0)
        if label in zeit["fehler"]:
            raise RuntimeError("nein")

    monkeypatch.setattr(af, "_exec_step", exec_step)
    monkeypatch.setattr(af, "_persist_state", lambda: True)
    monkeypatch.setattr(af, "SETTINGS_PATH", str(tmp_path / "farm_settings.json"))
    for key, val in {"running": True, "paused": False, "stopping": False, "idle": False, "log": [],
                     "log_en": [], "_deferred_waiting": False, "_waits_for_window": False,
                     "door_bed_parallel": False}.items():
        monkeypatch.setitem(af._farm, key, val)
    return zeit


def _s(typ, label, sekunden=0, **kw):
    return {"type": typ, "label": label, "seconds": sekunden, **kw}


DRUCK = _s("wait_print", "Druckende", 3600)
AUSWERFEN = _s("app_op", "Auswerfen", 30, value="eject")
LAGERN = _s("app_op", "Zurücklegen", 40, value="store")
SENDEN = _s("send_file", "Senden", 20)


def _lauf(*folgen):
    async def los():
        for folge in folgen:
            await af._exec_sequence(folge, {"id": 1}, None, False, 1, 0, [])
    asyncio.run(los())


def _wechsel(extra=()):
    """Ende des einen Jobs und Anfang des nächsten — wie in der Farm zwei Sequenz-Läufe."""
    _lauf([DRUCK, AUSWERFEN, LAGERN], [*extra, SENDEN, DRUCK])


def test_vom_druckende_bis_zum_naechsten_start(uhr):
    _wechsel()
    s = step_times.summary()
    assert s["count"] == 1 and s["last"]["complete"] is True
    assert [(x["label"], x["start_s"], x["seconds"]) for x in s["last"]["steps"]] == [
        ("Auswerfen", 0, 30), ("Zurücklegen", 30, 40), ("Senden", 70, 20)]
    assert s["last"]["total_s"] == 90 and s["average_total_s"] == 90


def test_parallele_schritte_einzeln_mit_startversatz(uhr):
    _lauf([DRUCK, AUSWERFEN, SENDEN, {**_s("app_op", "Parken", 5), "parallel": True}])
    steps = {x["label"]: x for x in step_times.summary()["last"]["steps"]}
    assert set(steps) == {"Auswerfen", "Senden", "Parken"}
    assert steps["Senden"]["start_s"] >= 30 and steps["Parken"]["start_s"] >= 30


def test_pause_zaehlt_nicht_in_den_schnitt(uhr):
    uhr["pause"]["Auswerfen"] = 500
    _wechsel()
    s = step_times.summary()
    erster = s["last"]["steps"][0]
    assert erster["seconds"] == 530 and erster["wait_s"] == 500 and erster["average_s"] == 30
    assert s["last"]["total_s"] == 590 and s["last"]["wait_s"] == 500
    assert s["average_total_s"] == 90


def test_leere_warteschlange_ist_wartezeit(uhr):
    async def los():
        await af._exec_sequence([DRUCK, AUSWERFEN], {"id": 1}, None, False, 1, 0, [])
        af._farm["idle"] = True
        step_times._change.advance()
        uhr["t"] += 7200
        af._farm["idle"] = False
        step_times._change.advance()
        await af._exec_sequence([SENDEN], {"id": 2}, None, False, 1, 0, [])
    asyncio.run(los())
    last = step_times.summary()["last"]
    assert last["wait_s"] == 7200 and step_times.summary()["average_total_s"] == 50


@pytest.mark.parametrize("fehler", ["Auswerfen", "Senden"])
def test_abgebrochene_wechsel_nicht_in_den_schnitt(uhr, fehler):
    _wechsel()
    uhr["fehler"].add(fehler)
    with pytest.raises(RuntimeError):
        _wechsel()
    s = step_times.summary()
    assert s["count"] == 1 and s["average_total_s"] == 90
    assert s["last"]["complete"] is False


def test_optionaler_fehler_bricht_nicht_ab(uhr):
    uhr["fehler"].add("Auswerfen")
    _lauf([DRUCK, {**AUSWERFEN, "optional": True}, SENDEN])
    assert step_times.summary()["count"] == 1


def test_nur_die_letzten_zehn(uhr):
    for _ in range(13):
        _wechsel()
    s = step_times.summary()
    assert s["count"] == 10 and len(json.loads(open(step_times.PATH, encoding="utf-8").read())["changes"]) == 10
    assert s["last"]["steps"][0]["average_n"] == 10


def test_gleicher_schritt_zweimal_bleibt_getrennt(uhr):
    home = _s("macro", "Homen", 10, value="OTTOEJECT_HOME")
    _lauf([DRUCK, home, AUSWERFEN, {**home, "seconds": 2}, SENDEN])
    werte = [x["average_s"] for x in step_times.summary()["last"]["steps"] if x["label"] == "Homen"]
    assert werte == [10, 2]


def test_ohne_druckende_wird_nichts_gemessen(uhr):
    _lauf([AUSWERFEN, SENDEN])
    assert step_times.summary() == {"last": None, "count": 0, "average_total_s": None}


@pytest.mark.parametrize("inhalt", ["{kaputt", "[1, 2]", '{"changes": [{"total_s": "x"}], "last": 5}'])
def test_defekte_datei_stoert_nicht(uhr, inhalt):
    with open(step_times.PATH, "w", encoding="utf-8") as f:
        f.write(inhalt)
    assert step_times.summary()["last"] is None
    _wechsel()
    assert step_times.summary()["count"] == 1


def test_schreibfehler_haelt_die_farm_nicht_an(uhr, monkeypatch):
    def voll(*a, **kw):
        raise OSError("Platte voll")
    monkeypatch.setattr(storage, "write_json", voll)
    _wechsel()
    assert step_times.summary()["count"] == 0      # nichts gespeichert, kein Fehler nach außen


def test_endpunkt_liest_nur(uhr):
    import os
    antwort = asyncio.run(af.get_step_times())
    assert antwort["last"] is None and not os.path.exists(step_times.PATH)


def test_nachgeholter_vorstart_zaehlt_zum_wechsel(uhr, monkeypatch):
    """Der Wechsel beginnt am Druckende, nicht erst nach dem nachgeholten Vorstart."""
    echt = _ECHTER_SCHRITT

    async def gewartet(*a, **kw):
        return False

    async def vorstart(*a, **kw):
        uhr["t"] += 45
    monkeypatch.setattr(af, "_wait_print", gewartet)
    monkeypatch.setattr(af, "_run_prep", vorstart)
    ersatz = af._exec_step

    async def schritt(st, *a, **kw):
        await (echt if st["type"] == "wait_print" else ersatz)(st, *a, **kw)
    monkeypatch.setattr(af, "_exec_step", schritt)

    async def los():
        job = {"id": 1, "slot": "1-1", "fileName": "teil.gcode"}
        await af._exec_sequence([DRUCK], job, None, False, 1, 0, [{"type": "delay"}])
        await af._exec_sequence([SENDEN], job, None, False, 1, 0, [])
    asyncio.run(los())
    assert step_times.summary()["last"]["total_s"] == 65
