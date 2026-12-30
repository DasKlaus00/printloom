"""Nur EIN Printloom steuert den Arm (services/arm_owner).

PC und Server dürfen nie beide den OTTOeject bewegen: Wer steuert, steht in der
Moonraker-Datenbank am Arm. Hier läuft ein gefälschter Moonraker mit echter
Antwortform auf 127.0.0.1.
"""
import ast
import asyncio
import json
import pathlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi import HTTPException  # noqa: E402

from app.db.database import init_db  # noqa: E402
from app.routers import autofarm as af  # noqa: E402
from app.routers import control, system  # noqa: E402
from app.schemas.schemas import MacroExecutionRequest  # noqa: E402
from app.services import arm_owner, farm_help  # noqa: E402
from app.services import ottoeject_motion as motion  # noqa: E402

ECHT = arm_owner._request          # conftest ersetzt sie je Test durch eine im Speicher
FREMD = {"instance": "f" * 32, "name": "anderer-rechner", "since": "2030-01-01T10:00:00+00:00",
         "farm_running": True, "last_mover": "f" * 32}


class Moonraker:
    def __init__(self):
        self.items, self.posts, self.database, self.state = {}, [], True, "ready"
        mr = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body):
                raw = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                url = urlparse(self.path)
                if url.path == "/server/database/item":
                    key = parse_qs(url.query)["key"][0]
                    if not mr.database or key not in mr.items:
                        return self._send(404, {"error": {"code": 404, "message": "Not Found"}})
                    return self._send(200, {"result": {"namespace": "printloom", "key": key,
                                                       "value": mr.items[key]}})
                if url.path == "/printer/info":
                    return self._send(200, {"result": {"state": mr.state}})
                return self._send(200, {"result": {"status": {"toolhead": {
                    "position": [10, 10, 10, 0], "homed_axes": "xyz"}}}})

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                body = json.loads(body) if body else None
                path = urlparse(self.path).path
                if path == "/server/database/item":
                    if not mr.database:
                        return self._send(404, {"error": {"code": 404, "message": "Not Found"}})
                    mr.items[body["key"]] = body["value"]
                    return self._send(200, {"result": body})
                mr.posts.append((path, body))
                return self._send(200, {"result": "ok"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def fahrten(self):
        return [b["script"] for p, b in self.posts if p == "/printer/gcode/script"]


class Geraet:
    device_type = None
    ip_address = "127.0.0.1"
    name = "OTTOeject"
    is_active = True

    def __init__(self, port):
        self.port = port


class FakeDB:
    def __init__(self, port):
        self.geraet = Geraet(port)

    def query(self, *a):
        return self

    def filter(self, *a, **kw):
        return self

    def first(self):
        return self.geraet

    def all(self):
        return [self.geraet]

    def add(self, *a):
        pass

    def commit(self):
        pass

    def expire_all(self):
        pass

    def close(self):
        pass


@pytest.fixture
def mr(monkeypatch):
    server = Moonraker()
    monkeypatch.setattr(arm_owner, "_request", ECHT)
    monkeypatch.setattr(control, "_load_geometry", lambda: motion.merge_defaults(None))
    monkeypatch.setattr(control, "_rack_config", lambda: None)
    yield server
    server.server.shutdown()
    server.server.server_close()


@pytest.fixture
def farm(mr, monkeypatch):
    """Laufende Farm am gefälschten Arm."""
    alt = dict(af._farm)
    port = mr.server.server_port
    monkeypatch.setattr(af, "SessionLocal", lambda: FakeDB(port))
    monkeypatch.setattr(af, "_photo_of_error", lambda: None)

    async def push(*a, **kw):
        pass
    monkeypatch.setattr(af, "_notify", push)
    af._farm.update(running=True, paused=False, stopping=False, needs_home=False,
                    arm={"holding": "none", "from": "", "job_id": None}, bed="empty")
    for key in ("_returning", "_moving_plate", "_arm_moved_by_other"):
        af._farm.pop(key, None)
    yield mr
    af._farm.clear()
    af._farm.update(alt)


FAHRT = "M220 S100\nG1 X5 F600"


def _claim(mr, **kw):
    asyncio.run(arm_owner.require(mr.base, claim=True, **kw))


def test_kein_eintrag_erst_die_fahrt_traegt_ein(mr):
    asyncio.run(arm_owner.require(mr.base))
    assert asyncio.run(arm_owner.status(mr.base)) == {"state": "free", "foreign": False}
    assert mr.items == {}                                      # Lesen schreibt nie
    _claim(mr, moves=True)
    eintrag = mr.items["arm_owner"]
    assert eintrag["instance"] == arm_owner.instance_id() == eintrag["last_mover"]
    assert eintrag["name"] and eintrag["since"]
    assert asyncio.run(arm_owner.read(mr.base)).kind == "own"


def test_fremder_eintrag_lehnt_jede_handfahrt_ab(mr):
    mr.items["arm_owner"] = dict(FREMD)
    db = FakeDB(mr.server.server_port)
    for coro in (control.jog_ottoeject({"axis": "x", "delta": 1}, db),
                 control.send_klipper_gcode({"gcode": "G1 X1"}, db),
                 control.send_klipper_gcode({"gcode": "FIRMWARE_RESTART"}, db),
                 control.run_ottoeject_op({"op": "park"}, db),
                 control.execute_macro(MacroExecutionRequest(macro_name="OTTOEJECT_HOME"), db),
                 control._fire_moonraker_script(f"{mr.base}/printer/gcode/script", "G28")):
        with pytest.raises(HTTPException) as e:
            asyncio.run(coro)
        assert e.value.status_code == 409 and e.value.detail == arm_owner.FOREIGN
    assert mr.fahrten() == []
    assert mr.items["arm_owner"] == FREMD
    status = asyncio.run(control.get_arm_owner(db))
    assert status == {"state": "foreign", "foreign": True, "name": "anderer-rechner",
                      "since": FREMD["since"], "farm_running": True}


def test_notaus_geht_trotz_fremdem_eintrag(mr):
    mr.items["arm_owner"] = dict(FREMD)
    out = asyncio.run(control.emergency_stop(FakeDB(mr.server.server_port)))
    assert out["arm_stopped"] is True
    assert ("/printer/emergency_stop", None) in mr.posts


@pytest.mark.parametrize("klipper,neustart", [("ready", False), ("shutdown", True)])
def test_freigeben_reisst_dem_anderen_keine_fahrt_ab(mr, klipper, neustart):
    mr.items["arm_owner"], mr.state = dict(FREMD), klipper
    assert asyncio.run(control.resume_operations(FakeDB(mr.server.server_port)))["success"]
    assert (("/printer/firmware_restart", None) in mr.posts) is neustart


def test_keine_antwort_heisst_nicht_fahren(monkeypatch):
    monkeypatch.setattr(arm_owner, "_request", ECHT)
    tot = "http://127.0.0.1:9"
    with pytest.raises(arm_owner.ArmUnreachable):
        asyncio.run(arm_owner.require(tot, claim=True, moves=True))
    with pytest.raises(HTTPException) as e:
        asyncio.run(control._fire_moonraker_script(f"{tot}/printer/gcode/script", "G1 X1"))
    assert e.value.status_code == 502
    assert asyncio.run(arm_owner.status(tot)) == {"state": "unknown", "foreign": False}


def test_ohne_datenbank_wie_bisher(mr, caplog):
    mr.database = False
    for _ in range(2):
        asyncio.run(control._fire_moonraker_script(f"{mr.base}/printer/gcode/script", "G1 X1"))
    assert len(mr.fahrten()) == 2
    assert sum("no database" in r.message for r in caplog.records) == 1
    with pytest.raises(arm_owner.ArmRefused):
        asyncio.run(arm_owner.take_over(mr.base))


@pytest.mark.parametrize("wert", ["kaputt", {}, {"instance": ""}, {"instance": 5}, None])
def test_kaputter_eintrag_ist_nicht_frei(mr, wert):
    mr.items["arm_owner"] = wert
    with pytest.raises(arm_owner.ArmRefused):
        _claim(mr, moves=True)
    assert mr.items["arm_owner"] == wert
    assert asyncio.run(arm_owner.status(mr.base))["foreign"] is True
    assert asyncio.run(arm_owner.take_over(mr.base)) is True      # wer gefahren ist, weiß niemand
    assert asyncio.run(arm_owner.read(mr.base)).kind == "own"


def test_uebernehmen(mr):
    mr.items["arm_owner"] = dict(FREMD)
    assert asyncio.run(arm_owner.take_over(mr.base)) is True
    assert mr.items["arm_owner"]["instance"] == arm_owner.instance_id()
    mr.items["arm_owner"] = {**FREMD, "last_mover": arm_owner.instance_id()}
    assert asyncio.run(arm_owner.take_over(mr.base)) is False      # der andere ist nie gefahren


def test_neustart_behaelt_die_kennung():
    erste = arm_owner.instance_id()
    arm_owner._memory_id.clear()
    assert arm_owner.instance_id(create=False) == erste


def test_kennung_nicht_im_backup():
    init_db()
    assert all(pathlib.Path(path) != pathlib.Path(arm_owner.ID_FILE) for path, _ in system._backup_files())
    assert arm_owner.instance_id() not in json.dumps(asyncio.run(system.export_backup()), default=str)


# ── Laufende Farm ────────────────────────────────────────────────────────────
async def _bis(bedingung):
    for _ in range(400):
        if bedingung():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("Zustand nicht erreicht")


def test_wechsel_waehrend_die_farm_laeuft(farm):
    async def lauf():
        await af._do_macro(FAHRT)
        assert len(farm.fahrten()) == 1 and farm.items["arm_owner"]["farm_running"] is True
        farm.items["arm_owner"] = {**FREMD, "last_mover": arm_owner.instance_id()}
        task = asyncio.create_task(af._do_macro(FAHRT))
        await _bis(lambda: af._farm["paused"])
        assert af._farm["error_class"] == "arm_foreign" and len(farm.fahrten()) == 1
        # Fortsetzen ohne Übernahme hält wieder an.
        af._farm["paused"] = False
        await _bis(lambda: af._farm["paused"])
        assert len(farm.fahrten()) == 1
        await control.take_over_arm(FakeDB(farm.server.server_port))
        af._farm["paused"] = False
        await asyncio.wait_for(task, 10)
        assert len(farm.fahrten()) == 2
    asyncio.run(lauf())


def test_stopp_waehrend_des_wartens_sendet_nichts(farm):
    farm.items["arm_owner"] = dict(FREMD)
    af._farm["arm"] = {"holding": "printed", "from": "", "job_id": 1}

    async def lauf():
        task = asyncio.create_task(af._do_macro(FAHRT))
        await _bis(lambda: af._farm["paused"])
        af._farm["stopping"] = True
        with pytest.raises(arm_owner.ArmRefused, match="Gestoppt"):
            await asyncio.wait_for(task, 10)
    asyncio.run(lauf())
    assert farm.fahrten() == [] and af._farm["arm"]["holding"] == "printed"


def test_einlagern_abgelehnt_sperrt_kein_fach(farm, monkeypatch):
    farm.items["arm_owner"] = dict(FREMD)
    af._farm["running"] = False
    af._farm["arm"] = {"holding": "unknown", "from": "", "job_id": 1}
    af._farm["_moving_plate"] = {"arm": {"holding": "printed", "from": "", "job_id": 1}, "bed": "empty"}
    gesperrt = []
    monkeypatch.setattr(af, "_lock_store_slot", lambda *a, **kw: gesperrt.append(a))
    with pytest.raises(arm_owner.ArmRefused):
        asyncio.run(af._drive_step("store", FAHRT, {"id": 1, "slot": "1-2"}))
    assert not gesperrt and af._farm["arm"]["holding"] == "printed" and "_storing" not in af._farm


def test_fuhr_der_andere_wird_vor_der_fahrt_der_greifer_geprueft(farm):
    farm.items["arm_owner"] = dict(FREMD)

    async def lauf():
        await control.take_over_arm(FakeDB(farm.server.server_port))
        assert af._farm["needs_home"] is True
        af._farm["needs_home"] = False               # Referenzfahrt ist hier nicht das Thema
        task = asyncio.create_task(af._do_macro(FAHRT))
        await _bis(lambda: af._farm["paused"])
        assert af._farm["error_class"] == "gripper_unknown" and farm.fahrten() == []
        af._farm["paused"] = False
        await asyncio.wait_for(task, 10)
    asyncio.run(lauf())
    assert len(farm.fahrten()) == 1


def test_uebernahme_im_stand_fragt_nach_dem_greifer(farm):
    farm.items["arm_owner"] = dict(FREMD)
    af._farm["running"] = False
    asyncio.run(control.take_over_arm(FakeDB(farm.server.server_port)))
    assert af._farm["arm"]["holding"] == "unknown" and af._farm["needs_home"] is True
    assert af._farm["recovery"]["arm"]["holding"] == "unknown"


def test_druckerschritt_haelt_bei_fremdem_arm(farm, monkeypatch):
    farm.items["arm_owner"] = dict(FREMD)
    gesendet = []

    async def gcode(*a):
        gesendet.append(a)
    monkeypatch.setattr(af, "_do_bambu_gcode", gcode)

    async def lauf():
        task = asyncio.create_task(af._exec_step({"type": "gcode", "value": "G28"}, {"slot": "1-1"},
                                                 None, False, 1, 0, []))
        await _bis(lambda: af._farm["paused"])
        af._farm["stopping"] = True
        with pytest.raises(RuntimeError):
            await asyncio.wait_for(task, 10)
    asyncio.run(lauf())
    assert gesendet == []


def test_fehlerklasse_hat_karte():
    assert farm_help.CLASSES["arm_foreign"][2] == ("resume", "stop")
    assert "arm_foreign" not in farm_help.NO_LOOK          # eine KI setzt hier nicht fort


# ── Keine ungeschützte Sendestelle ───────────────────────────────────────────
def test_jede_sendestelle_am_arm_ist_geschuetzt():
    """Wer G-code an den Arm schickt, prüft vorher den Besitzer. `moonraker_printer` spricht
    nur mit Druckern (U1), nie mit dem Arm."""
    app = pathlib.Path(__file__).resolve().parents[1] / "app"
    stellen = []
    for datei in app.rglob("*.py"):
        if datei.name == "moonraker_printer.py":
            continue
        quelle = datei.read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(quelle)):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            text = ast.get_source_segment(quelle, node)
            if "/printer/gcode/script\"" not in text:
                continue
            stellen.append(node.name)
            assert any(w in text for w in ("arm_owner.require(", "_assert_arm_ours(",
                                           "_fire_moonraker_script(f")), f"{datei.name}:{node.name}"
    assert {"_do_macro", "execute_macro", "_fire_moonraker_script", "jog_ottoeject"} <= set(stellen)
