"""„Tür öffnen“ und Bett senken gleichzeitig (Schalter „door_bed_parallel“, ab Werk aus).

Echte `_exec_sequence`/`_exec_step` bis zur HTTP-Grenze des Arms und bis `send_gcode` des
Druckers. Geprüft wird die Reihenfolge der Ereignisse, nicht die Uhr.

Dazu die Regel für jede ∥-Gruppe: Eine begonnene Arm-Fahrt wird zu Ende abgewartet und
gebucht, auch wenn daneben etwas scheitert.
"""
import asyncio
import types

import httpx
import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af  # noqa: E402
from app.services import end_height, farm_settings, printer_guard, printer_link  # noqa: E402


class Arm:
    device_type = None
    ip_address, port, name = "127.0.0.1", 7125, "OTTOeject"
    is_active = True


class FakeDB:
    def query(self, *a):
        class Q:
            def filter(self, *a, **kw):
                return self

            def first(self):
                return Arm()

            def all(self):
                return [Arm()]
        return Q()

    def close(self):
        pass


class Drucker:
    id, name, device_type = 2, "X1C", None
    ip_address, serial_number, access_code = "127.0.0.1", "PLATZHALTER", "PLATZHALTER"


def _job():
    return af.JobIn(id=7, fileId=3, fileName="teil.3mf", slot="2-3").model_dump()


@pytest.fixture
def anlage(monkeypatch, tmp_path):
    lage = {"events": [], "dauer": {}, "fehler": set(), "haengt": set(), "bett_ok": True,
            "bericht": True}
    echt_sleep = asyncio.sleep

    async def schnell(s, *a):
        await echt_sleep(s / 100)
    monkeypatch.setattr(af, "asyncio", types.SimpleNamespace(
        **{n: getattr(asyncio, n) for n in asyncio.__all__ if n != "sleep"}, sleep=schnell))

    class Client:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json=None):
            name = json["script"].replace("G90\n", "").replace("M220 S100\n", "")
            lage["events"].append(f"{name} beginnt")
            await echt_sleep(lage["dauer"].get(name, 0.05))
            if name in lage["haengt"]:
                raise httpx.ReadTimeout("hängt")
            lage["events"].append(f"{name} fertig")

            class R:
                status_code, text = (400, "nein") if name in lage["fehler"] else (200, "")
            return R()

    class Mod:
        AsyncClient = Client
        ReadTimeout = httpx.ReadTimeout
        HTTPError = httpx.HTTPError

    def send_gcode(device, gcode):
        lage["events"].append("Bett gesendet")
        return lage["bett_ok"]

    async def bericht(device):
        ok, lage["bericht"] = lage["bericht"], True
        return ok

    async def nichts(*a, **kw):
        return None

    echt_step = af._exec_step

    async def step(st, *a, **kw):
        if st["type"] == "wait_print":
            return
        await echt_step(st, *a, **kw)
        if st["type"] == "bambu_move":
            lage["events"].append("Bett fertig")

    monkeypatch.setattr(af, "_exec_step", step)
    monkeypatch.setattr(af, "httpx", Mod)
    monkeypatch.setattr(af, "SessionLocal", lambda: FakeDB())
    monkeypatch.setattr(af._motion, "build_op", lambda g, op, **kw: f"OP_{op.upper()}")
    monkeypatch.setattr(af._motion, "mirror_rack_params", lambda name, n: name)
    monkeypatch.setattr(af, "_load_farm_geometry", lambda: {})
    monkeypatch.setattr(af, "_farm_printer", lambda g=None: None)
    monkeypatch.setattr(af, "_has_door", lambda: True)
    monkeypatch.setattr(printer_guard, "live_state", lambda d, **kw: "FINISH")
    monkeypatch.setattr(printer_link, "send_gcode", send_gcode)
    monkeypatch.setattr(af, "_assert_may_command_printer", lambda what: None)
    monkeypatch.setattr(af, "_full_report", bericht)
    monkeypatch.setattr(af, "_reference_lost", lambda d: False)
    monkeypatch.setattr(af, "_notify", nichts)
    monkeypatch.setattr(af, "_photo_of_error", lambda: None)
    monkeypatch.setattr(af, "STATE_PATH", str(tmp_path / "farm_state.json"))
    monkeypatch.setattr(af, "SETTINGS_PATH", str(tmp_path / "farm_settings.json"))
    for key, val in {"running": True, "paused": False, "stopping": False, "stop_reason": None,
                     "bed": "printed", "_bed_load": None, "arm": dict(af._ARM_EMPTY), "log": [],
                     "log_en": [], "needs_home": False, "geometry": {}, "jobs": [_job()],
                     "error": None, "error_class": None, "door_bed_parallel": True,
                     "_door_shut": True, "_settings_mtime": None, "_prep_incomplete": False}.items():
        monkeypatch.setitem(af._farm, key, val)
    return lage


DRUCK = {"type": "wait_print", "label": "Auf Druckende warten"}
TUER = {"type": "app_op", "value": "open_door", "label": "Tür öffnen"}
BETT = {"type": "bambu_move", "z": 200, "feed": 3000, "label": "Bambu Position Z200"}
DANACH = {"type": "klipper_gcode", "value": "DANACH", "label": "Danach"}
TUER_OP = "OP_OPEN_DOOR"


def _lauf(schritte):
    return asyncio.run(af._exec_sequence(schritte, _job(), Drucker(), False, 1, 0, []))


def _vor(lage, a, b):
    return lage["events"].index(a) < lage["events"].index(b)


@pytest.mark.parametrize("folge", [[DRUCK, TUER, BETT, DANACH], [DRUCK, BETT, TUER, DANACH]])
def test_beides_laeuft_gleichzeitig_und_danach_erst_wenn_beide_fertig(anlage, folge):
    anlage["dauer"][TUER_OP] = 0.3
    vorher = [dict(s) for s in folge]
    _lauf(folge)
    assert _vor(anlage, "Bett gesendet", f"{TUER_OP} fertig")
    assert _vor(anlage, f"{TUER_OP} fertig", "DANACH beginnt")
    assert _vor(anlage, "Bett fertig", "DANACH beginnt")
    assert folge == vorher                      # die Sequenz selbst bleibt, wie sie ist
    assert af._farm["_door_shut"] is False


def test_aus_faehrt_wie_bisher_nacheinander(anlage, monkeypatch):
    monkeypatch.setitem(af._farm, "door_bed_parallel", False)
    anlage["dauer"][TUER_OP] = 0.2
    _lauf([DRUCK, TUER, BETT, DANACH])
    assert _vor(anlage, f"{TUER_OP} fertig", "Bett gesendet")
    assert not any("gleichzeitig" in z for z in af._farm["log"])


def test_vor_dem_druckende_nie(anlage):
    anlage["dauer"][TUER_OP] = 0.2
    _lauf([TUER, BETT, DRUCK])
    assert _vor(anlage, f"{TUER_OP} fertig", "Bett gesendet")


@pytest.mark.parametrize("folge", [
    [DRUCK, TUER, DANACH, BETT],
    [DRUCK, TUER, BETT, {**DANACH, "parallel": True}],       # Bettfahrt hat schon Nachbarn
    [DRUCK, TUER, {**BETT, "z": 50}],                        # hebt womöglich das Bett
    [DRUCK, TUER, {**BETT, "condition": {"check": "bed_below", "value": 40}}],
])
def test_nicht_gruppiert(anlage, folge):
    gruppen = af._group_steps(folge)
    assert not any(af._door_bed_pair(a, b) for a, b in zip(gruppen, gruppen[1:]))


@pytest.mark.parametrize("gcode, senkt", [
    ("G1 Z200 F3000", True), ("G90\nG1 Z220 F600 ; runter", True), ("g0 z200", True),
    ("G28", False), ("G28 Z", False), ("G91\nG1 Z200", False), ("G1 Z200\nG28", False),
    ("G1 X10 Z200", False), ("G1 Z50", False), ("G1 Z200\nG1 Z10", False), ("M400", False),
    ("G1 Z-200", False), ("", False),
])
def test_bettfahrt_per_gcode_laeuft_immer_nacheinander(gcode, senkt):
    """„Fertig“ heißt dort nur gesendet: nie paaren, auch wenn die Zeilen nur senken."""
    step = {"type": "gcode", "value": gcode}
    assert not end_height.only_lowers_bed(step)
    assert not af._door_bed_pair([TUER], [step])


def test_nur_der_wartende_bettschritt_zaehlt():
    assert end_height.only_lowers_bed({"type": "bambu_move", "z": 200})


def test_homing_und_kaputter_wert_zaehlen_nicht():
    assert not end_height.only_lowers_bed({"type": "send_homing_file"})
    assert not end_height.only_lowers_bed({"type": "bambu_move", "z": "abc"})


def test_geraete_macro_tuer_zaehlt_auch():
    assert af._door_bed_pair([{"type": "macro", "value": "OPEN_DOOR_X1C"}], [BETT])
    assert not af._door_bed_pair([{"type": "macro", "value": "CLOSE_DOOR_X1C"}], [BETT])


def test_waehrend_des_drucks_geaenderte_sequenz(anlage, monkeypatch):
    anlage["dauer"][TUER_OP] = 0.3
    monkeypatch.setattr(af, "_fresh_cycle_tail", lambda started: [BETT, TUER, DANACH])
    asyncio.run(af._exec_sequence([DRUCK, DANACH], _job(), Drucker(), False, 1, 0, [],
                                  started_with=[DRUCK, DANACH]))
    assert _vor(anlage, "Bett gesendet", f"{TUER_OP} fertig")


# ── Fehler, während das andere noch fährt ─────────────────────────────────────

def test_bett_scheitert_tuer_wird_zu_ende_gefahren_und_gebucht(anlage):
    anlage["dauer"][TUER_OP] = 0.3
    anlage["bett_ok"] = False
    with pytest.raises(RuntimeError, match="Z-Bewegung"):
        _lauf([DRUCK, TUER, BETT, DANACH])
    assert f"{TUER_OP} fertig" in anlage["events"]
    assert af._farm["_door_shut"] is False      # gebucht: Tür ist offen
    assert "DANACH beginnt" not in anlage["events"]


def test_nach_dem_fehler_beginnt_kein_weiterer_arm_schritt(anlage, monkeypatch):
    """Gilt für jede ∥-Gruppe, auch eine im Editor gesetzte."""
    monkeypatch.setitem(af._farm, "door_bed_parallel", False)
    anlage["dauer"][TUER_OP] = 0.3
    anlage["bett_ok"] = False
    with pytest.raises(RuntimeError, match="Z-Bewegung"):
        _lauf([TUER, {**BETT, "parallel": True}, {**DANACH, "parallel": True}])
    assert f"{TUER_OP} fertig" in anlage["events"]
    assert "DANACH beginnt" not in anlage["events"]


def test_tuer_optional_scheitert_bett_faehrt_zu_ende(anlage):
    anlage["fehler"].add(TUER_OP)
    _lauf([DRUCK, {**TUER, "optional": True}, BETT, DANACH])
    assert _vor(anlage, "Bett fertig", "DANACH beginnt")


def test_tuer_scheitert_naechster_schritt_beginnt_nicht(anlage):
    anlage["fehler"].add(TUER_OP)
    with pytest.raises(RuntimeError, match="fehlgeschlagen"):
        _lauf([DRUCK, TUER, BETT, DANACH])
    assert "DANACH beginnt" not in anlage["events"]
    assert anlage["events"].count("Bett gesendet") <= 1


@pytest.mark.parametrize("haengt", [False, True])
def test_beide_scheitern_der_arm_zaehlt_keiner_geht_verloren(anlage, haengt):
    anlage["dauer"][TUER_OP] = 0.3
    anlage["bett_ok"] = False
    (anlage["haengt"] if haengt else anlage["fehler"]).add(TUER_OP)
    with pytest.raises(RuntimeError) as e:
        _lauf([DRUCK, TUER, BETT])
    assert isinstance(e.value, af._MoveTimeout) is haengt
    assert "Z-Bewegung" not in str(e.value)
    assert any("Z-Bewegung" in z for z in af._farm["log"])
    assert af._farm["needs_home"] is haengt


def test_bett_haelt_an_tuer_faehrt_einmal(anlage):
    anlage["dauer"][TUER_OP] = 0.2
    anlage["bericht"] = False           # Drucker meldet sich nicht: _bed_move_gate pausiert

    async def lauf():
        task = asyncio.ensure_future(af._exec_sequence(
            [DRUCK, TUER, BETT, DANACH], _job(), Drucker(), False, 1, 0, []))
        await asyncio.sleep(0.5)
        assert af._farm["paused"] and f"{TUER_OP} fertig" in anlage["events"]
        assert "Bett gesendet" not in anlage["events"] and "DANACH beginnt" not in anlage["events"]
        af._farm["paused"] = False
        await task
    asyncio.run(lauf())
    assert anlage["events"].count(f"{TUER_OP} beginnt") == 1
    assert anlage["events"].count("Bett gesendet") == 1
    assert _vor(anlage, "Bett fertig", "DANACH beginnt")


def _mittendrin(anlage, aktion):
    anlage["dauer"][TUER_OP] = 0.5

    async def lauf():
        task = asyncio.ensure_future(af._exec_sequence(
            [DRUCK, TUER, BETT, DANACH], _job(), Drucker(), False, 1, 0, []))
        while "Bett gesendet" not in anlage["events"]:
            await asyncio.sleep(0.01)
        aktion()
        await task
    asyncio.run(lauf())


def test_stopp_mittendrin(anlage):
    def stopp():
        af._farm.update(stopping=True, stop_reason="manual")
    with pytest.raises(RuntimeError, match="Gestoppt"):
        _mittendrin(anlage, stopp)
    assert f"{TUER_OP} fertig" in anlage["events"] and af._farm["_door_shut"] is False
    assert "DANACH beginnt" not in anlage["events"]


def test_notaus_mittendrin_wartet_nicht(anlage):
    with pytest.raises(RuntimeError, match="Gestoppt"):
        _mittendrin(anlage, lambda: af.halt_all("Notaus"))
    assert f"{TUER_OP} fertig" not in anlage["events"]
    assert "DANACH beginnt" not in anlage["events"]


def test_pause_mittendrin_naechster_schritt_wartet(anlage):
    anlage["dauer"][TUER_OP] = 0.2

    async def lauf():
        task = asyncio.ensure_future(af._exec_sequence(
            [DRUCK, TUER, BETT, DANACH], _job(), Drucker(), False, 1, 0, []))
        while "Bett gesendet" not in anlage["events"]:
            await asyncio.sleep(0.01)
        af._farm["paused"] = True
        await asyncio.sleep(0.5)
        assert f"{TUER_OP} fertig" in anlage["events"] and "DANACH beginnt" not in anlage["events"]
        af._farm["paused"] = False
        await task
    asyncio.run(lauf())
    assert anlage["events"].count(f"{TUER_OP} beginnt") == 1


# ── Einstellung ───────────────────────────────────────────────────────────────

def test_ab_werk_und_nach_update_aus():
    assert farm_settings.DEFAULTS["door_bed_parallel"] is False
    assert af.SettingsPayload().door_bed_parallel is False
    for alt in ({}, {"door_bed_parallel": None}, {"door_bed_parallel": "false"}):
        assert af._live_settings(alt)["door_bed_parallel"] is False
    assert af._live_settings({"door_bed_parallel": True})["door_bed_parallel"] is True
