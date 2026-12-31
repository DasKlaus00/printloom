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
        self.idle, self.db_error, self.db_write_error = "Ready", 0, False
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
                    if mr.db_error:
                        mr.db_error -= 1
                        return self._send(500, {"error": {"code": 500, "message": "kaputt"}})
                    key = parse_qs(url.query)["key"][0]
                    if not mr.database or key not in mr.items:
                        return self._send(404, {"error": {"code": 404, "message": "Not Found"}})
                    return self._send(200, {"result": {"namespace": "printloom", "key": key,
                                                       "value": mr.items[key]}})
                if url.path == "/printer/info":
                    return self._send(200, {"result": {"state": mr.state}})
                return self._send(200, {"result": {"status": {"toolhead": {
                    "position": [10, 10, 10, 0], "homed_axes": "xyz"}, "idle_timeout": {"state": mr.idle}}}})

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                body = json.loads(body) if body else None
                path = urlparse(self.path).path
                if path == "/server/database/item":
                    if not mr.database:
                        return self._send(404, {"error": {"code": 404, "message": "Not Found"}})
                    if mr.db_write_error:
                        return self._send(500, {"error": {"code": 500, "message": "kaputt"}})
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
    monkeypatch.setattr(arm_owner, "READ_PAUSE_S", 0)
    arm_owner._written.clear()
    arm_owner._down.clear()
    af._farm.pop("arm_check", None)
    monkeypatch.setattr(control, "_load_geometry", lambda: motion.merge_defaults(None))
    monkeypatch.setattr(control, "_rack_config", lambda: None)
    yield server
    server.server.shutdown()
    server.server.server_close()
    af._farm.pop("arm_check", None)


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
    for key in ("_returning", "_moving_plate", "_before_mark", "arm_check", "recovery"):
        af._farm.pop(key, None)
    yield mr
    af._farm.clear()
    af._farm.update(alt)


FAHRT = "M220 S100\nG1 X5 F600"


def _claim(mr, **kw):
    asyncio.run(arm_owner.require(mr.base, claim=True, **kw))


def test_kein_eintrag_erst_die_fahrt_traegt_ein(mr):
    asyncio.run(arm_owner.require(mr.base))
    assert asyncio.run(arm_owner.status(mr.base)) == {"state": "free", "foreign": False, "check": False}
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
                      "since": FREMD["since"], "farm_running": True, "check": False}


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
    assert asyncio.run(arm_owner.status(tot)) == {"state": "unknown", "foreign": False, "check": False}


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


def _schritt(**st):
    return af._run_step_checked(st, {"id": 1, "slot": "1-1", "fileName": "a.3mf"}, None, False, 1, 0, [], [])


G = {"type": "klipper_gcode", "value": "G1 X5 F600"}


async def _weiter():
    af._farm["paused"] = False


def _db(mr):
    return FakeDB(mr.server.server_port)


def test_wechsel_waehrend_die_farm_laeuft(farm):
    async def lauf():
        await _schritt(**G)
        assert len(farm.fahrten()) == 1 and farm.items["arm_owner"]["farm_running"] is True
        farm.items["arm_owner"] = {**FREMD, "last_mover": arm_owner.instance_id()}
        task = asyncio.create_task(_schritt(**G))
        await _bis(lambda: af._farm["paused"])
        assert af._farm["error_class"] == "arm_foreign" and len(farm.fahrten()) == 1
        await _weiter()                          # ohne Übernahme hält es wieder an
        await _bis(lambda: af._farm["paused"])
        assert len(farm.fahrten()) == 1
        await control.take_over_arm(_db(farm))    # der andere ist nie gefahren
        assert not af._farm.get("arm_check")
        await _weiter()
        await asyncio.wait_for(task, 10)
        assert len(farm.fahrten()) == 2
    asyncio.run(lauf())


def test_nach_der_haltepause_pruefen_die_tore_neu_und_das_skript_wird_neu_gebaut(farm, monkeypatch):
    tore, skripte = [], []

    async def tor(*a, **kw):
        tore.append(1)

    async def leer(*a, **kw):
        pass
    monkeypatch.setattr(af, "_saved_gate", leer)
    monkeypatch.setattr(af, "_require_plate", leer)
    monkeypatch.setattr(af, "_eject_room_gate", tor)

    def bauen(*a, **kw):
        skripte.append(f"M220 S100\nG1 X{len(skripte) + 1} F600")
        if len(skripte) == 1:                    # der Wechsel kommt erst NACH allen Toren
            farm.items["arm_owner"] = dict(FREMD)
        return skripte[-1]
    monkeypatch.setattr(motion, "build_op", bauen)
    af._farm["bed"] = "printed"

    async def lauf():
        task = asyncio.create_task(_schritt(type="app_op", value="eject"))
        await _bis(lambda: af._farm["paused"])
        # Nichts gesendet, Buchung wie vor der Fahrtmarke.
        assert farm.fahrten() == [] and af._farm["arm"]["holding"] == "none"
        assert af._farm["bed"] == "printed" and "_moving_plate" not in af._farm
        farm.items["arm_owner"] = {**FREMD, "instance": arm_owner.instance_id(), "session": arm_owner.SESSION,
                                   "last_mover": None}
        await _weiter()
        await asyncio.wait_for(task, 10)
    asyncio.run(lauf())
    assert len(tore) == 2 and len(skripte) == 2
    assert farm.fahrten() == ["G90\n" + skripte[1]]
    assert af._farm["arm"]["holding"] == "printed"


@pytest.mark.parametrize("schritt", [G, {"type": "gcode", "value": "G28"}])
def test_fuhr_der_andere_wird_erst_bestaetigt(farm, monkeypatch, schritt):
    """Auch Druckerschritte; der Merker steht am Arm, also auch nach Stopp und Neustart."""
    gesendet = []

    async def gcode(*a):
        gesendet.append(a)

    async def leer(*a, **kw):
        pass
    monkeypatch.setattr(af, "_do_bambu_gcode", gcode)
    monkeypatch.setattr(af, "_bed_move_gate", leer)
    farm.items["arm_owner"] = dict(FREMD)

    async def lauf():
        await control.take_over_arm(_db(farm))
        af._farm.pop("arm_check")                # wie nach einem verlorenen Vermerk
        task = asyncio.create_task(_schritt(**schritt))
        await _bis(lambda: af._farm["paused"])
        assert af._farm["error_class"] == "arm_unchecked" and af._farm["arm_check"]
        assert farm.fahrten() == [] and gesendet == []
        with pytest.raises(HTTPException):
            await af.pause_farm(af.PauseBody(paused=False))
        await control.confirm_arm_check()
        assert af._farm["error_class"] == "confirmed" and not af._farm.get("arm_check")
        af._farm["needs_home"] = False
        await _weiter()
        await asyncio.wait_for(task, 10)
    asyncio.run(lauf())
    assert len(farm.fahrten()) + len(gesendet) == 1


def test_ungeprueft_sperrt_start_und_handfahrten_und_uebersteht_neustart(farm, monkeypatch, tmp_path):
    monkeypatch.setattr(af, "STATE_PATH", str(tmp_path / "state.json"))
    af._farm["running"] = False
    farm.items["arm_owner"] = dict(FREMD)
    regal = []
    monkeypatch.setattr(af.rack_store, "save", lambda *a: regal.append(a))
    asyncio.run(control.take_over_arm(_db(farm)))
    assert af._farm["arm_check"] and asyncio.run(control.get_arm_owner(_db(farm)))["check"]
    for coro in (control.jog_ottoeject({"axis": "x", "delta": 1}, _db(farm)),
                 control.send_klipper_gcode({"gcode": "G28"}, _db(farm)),
                 control.run_ottoeject_op({"op": "park"}, _db(farm)),
                 control.execute_macro(MacroExecutionRequest(macro_name="OTTOEJECT_HOME"), _db(farm)),
                 af._start_farm(af.StartRequest(bambu_id=1, use_ams=False, poll_interval=5,
                                                min_print_minutes=1)),
                 af._refuse_foreign_arm()):
        with pytest.raises(HTTPException) as e:
            asyncio.run(coro)
        assert e.value.status_code == 409
    assert farm.fahrten() == [] and regal == []
    af._farm.pop("arm_check")                    # Neustart: aus der Zustandsdatei
    af._init_recovery()
    assert af._farm["arm_check"]
    asyncio.run(control.confirm_arm_check())
    asyncio.run(arm_owner.require(farm.base))


@pytest.mark.parametrize("weg", ["farm", "hand", "makro"])
def test_notaus_waehrend_der_pruefung_sendet_nichts(farm, monkeypatch, weg):
    echt = arm_owner.require

    async def spaet(base, **kw):
        await echt(base, **kw)
        if kw.get("moves"):
            control._estops += 1                 # Notaus zwischen Prüfung und Senden
    monkeypatch.setattr(arm_owner, "require", spaet)
    if weg != "farm":
        af._farm["running"] = False
    coro = {"farm": lambda: af._do_macro(FAHRT),
            "hand": lambda: control._fire_moonraker_script(f"{farm.base}/printer/gcode/script", "G1 X1"),
            "makro": lambda: control.execute_macro(MacroExecutionRequest(macro_name="PARK_OTTOEJECT"), _db(farm))}
    with pytest.raises((HTTPException, arm_owner.ArmRefused)):
        asyncio.run(coro[weg]())
    assert farm.fahrten() == []


def test_farmstart_waehrend_der_pruefung_sendet_keine_handfahrt(farm, monkeypatch):
    af._farm["running"] = False
    echt = arm_owner.require

    async def spaet(base, **kw):
        await echt(base, **kw)
        af._farm["running"] = True
    monkeypatch.setattr(arm_owner, "require", spaet)
    with pytest.raises(HTTPException):
        asyncio.run(control._fire_moonraker_script(f"{farm.base}/printer/gcode/script", "G1 X1"))
    assert farm.fahrten() == []


def test_ablehnung_ist_nie_optional_erledigt(monkeypatch):
    async def verpackt(*a, **kw):
        try:
            raise arm_owner.ArmUnreachable(arm_owner.NO_ANSWER)
        except arm_owner.ArmRefused:
            raise RuntimeError("Referenzfahrt fehlgeschlagen")
    monkeypatch.setattr(af, "_exec_step", verpackt)
    with pytest.raises(RuntimeError):
        asyncio.run(_schritt(optional=True, **G))


def test_datenbank_aus_haelt_an_und_sperrt_kein_fach(farm, monkeypatch):
    gesperrt = []
    monkeypatch.setattr(af, "_lock_store_slot", lambda *a, **kw: gesperrt.append(a))
    af._farm["arm"] = {"holding": "printed", "from": "", "job_id": 1}
    farm.db_error = 99

    async def lauf():
        af._mark_in_motion("store")
        task = asyncio.create_task(af._redo(lambda: af._drive_step("store", FAHRT, {"id": 1, "slot": "1-2"})))
        await _bis(lambda: af._farm["paused"])
        assert af._farm["error_class"] == "arm_unreachable" and "Datenbank" in af._farm["error"]
        assert not gesperrt and af._farm["arm"]["holding"] == "printed" and "_storing" not in af._farm
        af._farm["stopping"] = True
        with pytest.raises(RuntimeError, match="Gestoppt"):
            await asyncio.wait_for(task, 10)
    asyncio.run(lauf())
    assert farm.fahrten() == [] and not gesperrt


def test_ein_aussetzer_beim_lesen_haelt_nichts_an(mr):
    mr.db_error = 1
    _claim(mr, moves=True)
    assert asyncio.run(arm_owner.read(mr.base)).kind == "own"


def test_nur_das_auffrischen_scheitert_dann_wird_gefahren(mr, caplog):
    _claim(mr)
    mr.db_write_error = True
    _claim(mr, moves=True)
    assert any("not updated" in r.message for r in caplog.records)
    mr.items.clear()                             # ohne Eintrag dagegen fährt nichts
    with pytest.raises(arm_owner.ArmUnreachable):
        _claim(mr, moves=True)


def test_kopie_mit_gleicher_kennung(mr):
    _claim(mr, moves=True)
    eigener = dict(mr.items["arm_owner"])
    mr.items["arm_owner"] = {**eigener, "session": "b" * 32}       # die Kopie hat sich eingetragen
    with pytest.raises(arm_owner.ArmRefused, match="anderes"):
        _claim(mr, moves=True)
    assert asyncio.run(arm_owner.take_over(mr.base)) is True
    mr.items["arm_owner"] = {**eigener, "session": "b" * 32}
    arm_owner._written.clear()                                      # Neustart der einzigen Anlage
    _claim(mr, moves=True)
    assert mr.items["arm_owner"]["session"] == arm_owner.SESSION


def test_unlesbare_kennung_wird_nicht_ersetzt(monkeypatch, tmp_path):
    datei = tmp_path / "instance_id.json"
    datei.write_text("{kaputt", encoding="utf-8")
    monkeypatch.setattr(arm_owner, "ID_FILE", str(datei))
    with pytest.raises(arm_owner.ArmRefused):
        arm_owner.instance_id()
    assert datei.read_text(encoding="utf-8") == "{kaputt"


def test_uebernehmen_nicht_waehrend_der_arm_faehrt(mr):
    mr.items["arm_owner"], mr.idle = dict(FREMD), "Printing"
    with pytest.raises(HTTPException) as e:
        asyncio.run(control.take_over_arm(_db(mr)))
    assert e.value.status_code == 409 and mr.items["arm_owner"] == FREMD


def test_freigeben_bei_unlesbarem_besitzer_ohne_neustart(mr):
    mr.items["arm_owner"] = "kaputt"
    assert asyncio.run(control.resume_operations(_db(mr)))["success"]
    assert ("/printer/firmware_restart", None) not in mr.posts


def test_farm_merker_nur_ohne_neuen_lauf(mr):
    _claim(mr, farm_running=True)
    asyncio.run(arm_owner.farm_ended(mr.base, lambda: False))
    assert mr.items["arm_owner"]["farm_running"] is True
    asyncio.run(arm_owner.farm_ended(mr.base))
    assert mr.items["arm_owner"]["farm_running"] is False


def test_frist_laeuft_beim_pruefen_ab_kein_halt(monkeypatch):
    geprueft = []                    # die Frist läuft genau während der ersten Prüfung ab

    def problem(job):
        geprueft.append(1)
        return ("belegt", "x") if len(geprueft) == 1 else None

    async def warten():
        pass
    monkeypatch.setattr(af.rack_store, "holding", lambda: not geprueft)
    monkeypatch.setattr(af, "_assert_store_slot", lambda job: None)
    monkeypatch.setattr(af, "_store_problem", problem)
    monkeypatch.setattr(af, "_await_release", warten)

    async def halt(*a, **kw):
        raise AssertionError("Halt trotz Frist")
    monkeypatch.setattr(af, "_hold_until_resumed", halt)
    asyncio.run(af._store_gate({"slot": "1-1"}))


def test_abgelehnte_fachaenderung_beendet_die_frist_nicht(monkeypatch):
    from app.routers import rack_manager
    beendet = []
    monkeypatch.setattr(rack_manager.rack_store, "settle", lambda *a: beendet.append(a))
    rack_manager.rack_store.save(rack_manager.rack_store.load())
    with pytest.raises(HTTPException):
        rack_manager.update_slot("1-1", {"status": "printing", "empty_plate": True})
    assert beendet == []


def test_fehlerklasse_hat_karte():
    assert farm_help.CLASSES["arm_foreign"][2] == ("resume", "stop")
    assert "arm_foreign" not in farm_help.NO_LOOK          # eine KI setzt hier nicht fort


# ── Keine ungeschützte Sendestelle ───────────────────────────────────────────
def test_jede_sendestelle_am_arm_ist_geschuetzt():
    """Wer G-code an den Arm schickt, prüft vorher den Besitzer. `moonraker_printer` spricht
    nur mit Druckern (U1), nie mit dem Arm. `arm_accel` bekommt die Adresse von den Stellen hier,
    die vorher geprüft haben; wer es aufruft, zählt darum selbst als Sendestelle."""
    app = pathlib.Path(__file__).resolve().parents[1] / "app"
    stellen = []
    for datei in app.rglob("*.py"):
        if datei.name in ("moonraker_printer.py", "arm_accel.py"):
            continue
        quelle = datei.read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(quelle)):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            text = ast.get_source_segment(quelle, node)
            if "/printer/gcode/script\"" not in text and "arm_accel.restore" not in text:
                continue
            stellen.append(node.name)
            assert any(w in text for w in ("arm_owner.require(", "_assert_arm_ours(",
                                           "_fire_moonraker_script(f")), f"{datei.name}:{node.name}"
    assert {"_do_macro", "execute_macro", "_fire_moonraker_script", "jog_ottoeject"} <= set(stellen)


# ── Zweites Gegenlesen: Druck in der Pause vom Greifer, Stopp, Aufräumen ─────
def _druck_am_greifer(monkeypatch, holding="printed", status="printing", zyklus=("eject", "store")):
    """Laufende Farm, Job 1 hat Fach 1-2 reserviert; Buchungen am Regal nur im Speicher."""
    regal = {"num_racks": 1, "slots": {"1-2": {"status": "printing"}}}

    async def leer(*a, **kw):
        pass

    def buchen(slot, status, *a, **kw):
        regal["slots"][slot]["status"] = status

    def pruefen(job):
        if regal["slots"][job["slot"]]["status"] != "printing":
            raise RuntimeError("nicht reserviert")
    for name, ersatz in (("_saved_gate", leer), ("_rack_data", lambda: regal), ("_rack_update", buchen),
                         ("_assert_store_slot", pruefen), ("_store_problem", lambda job: None),
                         ("_book_op", lambda *a: None)):
        monkeypatch.setattr(af, name, ersatz)
    monkeypatch.setattr(motion, "build_op", lambda *a, **kw: FAHRT)
    monkeypatch.setattr(motion, "op_uses_gcode", lambda *a, **kw: False)
    af._farm.update(jobs=[{"id": 1, "status": status, "slot": "1-2", "fileName": "a.3mf"}], current_job_id=1,
                    arm={"holding": holding, "from": "1-1", "job_id": 1},
                    _cycle=[{"type": "app_op", "value": op} for op in zyklus])
    af._farm.pop("_print_taken", None)
    return regal


EINLAGERN = [{"type": "app_op", "value": "store"}, {"type": "macro", "value": "STORE_TO_RACK RACK=1 SLOT=2"}]


def _lagern(schritt):
    return af._run_step_checked(dict(schritt), af._farm["jobs"][0], None, False, 1, 0, [], [])


@pytest.mark.parametrize("schritt", EINLAGERN)
@pytest.mark.parametrize("weg", ["bestaetigt", "quittiert"])
def test_druck_vom_greifer_genommen_wird_nicht_eingelagert(farm, monkeypatch, schritt, weg):
    regal = _druck_am_greifer(monkeypatch)
    if weg == "bestaetigt":
        af._farm["arm_check"] = True

    async def lauf():
        if weg == "quittiert":
            af._farm["paused"] = True
        task = asyncio.create_task(_lagern(schritt))
        await _bis(lambda: af._farm["paused"])
        if weg == "bestaetigt":
            await control.confirm_arm_check()
        else:
            await af.dismiss_recovery({"bed_cleared": False})
        await _weiter()
        with pytest.raises(af._TakenByHand):
            await asyncio.wait_for(task, 10)
    asyncio.run(lauf())
    assert farm.fahrten() == [] and regal["slots"]["1-2"]["status"] == "locked"
    assert not af._farm.get("_restart_job")


def test_leere_platte_in_der_pause_abgenommen_beginnt_den_job_neu(farm, monkeypatch):
    regal = _druck_am_greifer(monkeypatch, holding="empty", status="running")
    af._farm.update(arm_check=True, paused=True)
    asyncio.run(control.confirm_arm_check())
    assert af._farm["_restart_job"] is True and regal["slots"]["1-2"]["status"] == "printing"


@pytest.mark.parametrize("schritt", EINLAGERN)
def test_ohne_gebuchten_druck_keine_einlagerfahrt(farm, monkeypatch, schritt):
    _druck_am_greifer(monkeypatch, holding="none")
    with pytest.raises(af._TakenByHand):
        asyncio.run(_lagern(schritt))
    assert farm.fahrten() == []


def test_zyklus_ohne_erkanntes_auswerfen_lagert_wie_bisher(farm, monkeypatch):
    _druck_am_greifer(monkeypatch, holding="none", zyklus=("store",))
    asyncio.run(_lagern(EINLAGERN[0]))
    assert len(farm.fahrten()) == 1


@pytest.mark.parametrize("tor", ["_await_release", "_store_gate"])
def test_stopp_waehrend_der_frist_haengt_nicht(farm, monkeypatch, tor):
    gefragt = []

    def frist():
        gefragt.append(1)
        assert len(gefragt) < 50, "dreht ohne Pause"
        return True
    monkeypatch.setattr(af.rack_store, "holding", frist)
    monkeypatch.setattr(af, "_assert_store_slot", lambda job: None)
    monkeypatch.setattr(af, "_store_problem", lambda job: ("belegt", "x"))
    af._farm["stopping"] = True
    coro = af._await_release() if tor == "_await_release" else af._store_gate({"id": 1, "slot": "1-2"})
    with pytest.raises(RuntimeError, match="Gestoppt"):
        asyncio.run(coro)


def test_parken_am_ende_darf_den_lauf_nicht_haengen_lassen(farm, monkeypatch):
    """Die Haltepause des Arms ist keine Exception; im Aufräumen bliebe sonst „läuft“ stehen."""
    async def fahrt(name, *a, **kw):
        raise af._ArmHeld("fremd", "arm_foreign")

    async def nichts(*a, **kw):
        return None
    geholt = []

    async def wahl(device, use_ams):
        geholt.append(1)
        if len(geholt) > 1:
            raise KeyError("intern")
        return af._farm["jobs"][0], False

    async def wartend():
        return af._farm["jobs"][0], False
    for name in ("_crash_gate", "_ensure_ams_ready", "_read_energy_kwh", "_foreign_print", "_full_report",
                 "_check_before_job", "_exec_sequence", "_notify", "_redo_gate"):
        if hasattr(af, name):
            monkeypatch.setattr(af, name, nichts)
    for name in ("_record_event", "_record_failure", "_record_completed", "_rack_update", "_release_reserved",
                 "_book_stored", "_record_success", "_record_duration", "_refresh_live_settings",
                 "_note_run", "_warn_risky_bed_moves"):
        monkeypatch.setattr(af, name, lambda *a, **kw: None)
    monkeypatch.setattr(af, "_job_filament_g", nichts)
    monkeypatch.setattr(af, "_do_macro", fahrt)
    monkeypatch.setattr(af, "_arm_gate", nichts)
    monkeypatch.setattr(af, "_pick_job", wahl)
    monkeypatch.setattr(af, "_read_sequences", lambda: None)
    monkeypatch.setattr(af, "_now_in_operating_window", lambda *a: True)
    monkeypatch.setattr(af, "_free_reserved_slots", lambda: [])
    monkeypatch.setitem(af._farm, "idle", False)
    af._farm["jobs"] = [{"id": i, "status": "pending", "fileName": "a.3mf", "slot": "1-0"} for i in (1, 2)]
    asyncio.run(asyncio.wait_for(af._run_farm(2, False, 1, 0, [], [{"type": "wait_print"}]), 10))
    assert af._farm["running"] is False and len(geholt) == 2


def test_nach_dem_stopp_faehrt_nur_das_gewollte(farm):
    af._farm["stopping"] = True
    with pytest.raises(RuntimeError, match="Gestoppt"):
        asyncio.run(af._do_macro(FAHRT))
    assert farm.fahrten() == []
    asyncio.run(af._do_macro(FAHRT, _after_stop=True))
    assert len(farm.fahrten()) == 1


def test_auswurf_tor_merkt_sich_die_frist_vor_der_pruefung(monkeypatch):
    geprueft = []

    def verloren(job):
        geprueft.append(1)
        return ("weg", "x") if len(geprueft) == 1 else None

    async def nichts(*a, **kw):
        pass

    async def halt(*a, **kw):
        raise AssertionError("Halt trotz Frist")
    monkeypatch.setattr(af.rack_store, "holding", lambda: not geprueft)
    for name, ersatz in (("_eject_gates", nichts), ("_await_release", nichts), ("_reservation_lost", verloren),
                         ("_store_problem", lambda job: None), ("_move_reservation", lambda *a: False),
                         ("_hold_until_resumed", halt)):
        monkeypatch.setattr(af, name, ersatz)
    asyncio.run(af._eject_room_gate({"slot": "1-1"}, None))


def test_ruecknahme_der_fahrtmarke_laesst_den_druckstart_stehen(farm):
    af._farm.update(arm={"holding": "printed", "from": "", "job_id": 1}, bed="empty")
    af._mark_in_motion("store")
    af._set_bed("printing")                      # nebenher in der ∥-Gruppe
    af._farm["_bed_load"] = {"job": 2, "mm": 10.0}
    af._undo_mark()
    assert af._farm["bed"] == "printing" and af._farm["_bed_load"] == {"job": 2, "mm": 10.0}
    assert af._farm["arm"]["holding"] == "printed"


def test_ruecknahme_beim_einlegen_gibt_das_bett_frei(farm):
    af._farm.update(arm={"holding": "empty", "from": "", "job_id": 1}, bed="empty")
    af._mark_in_motion("place")
    af._undo_mark()
    assert af._farm["bed"] == "empty"


def test_vorstart_prueft_nach_der_haltepause_ob_er_noch_darf(farm, monkeypatch):
    fahrten = []

    async def fahrt(name, *a, **kw):
        fahrten.append(name)
        raise af._ArmHeld("fremd", "arm_foreign")

    async def halt(held):
        af._farm["_prep_stop"] = True
        assert len(fahrten) < 3
    monkeypatch.setattr(af, "_do_macro", fahrt)
    monkeypatch.setattr(af, "_arm_hold", halt)
    af._farm["_prep_stop"] = False
    assert asyncio.run(af._prep_steps([{"type": "macro", "value": "OPEN_DOOR"}], "1-1", None)) is False
    assert len(fahrten) == 1


def test_pruefvermerk_laesst_den_unterbrochenen_lauf_stehen(farm, monkeypatch, tmp_path):
    monkeypatch.setattr(af, "STATE_PATH", str(tmp_path / "state.json"))
    monkeypatch.setattr(af, "_lock_reserved_slots", lambda: None)
    stand = {"running": True, "job_name": "a.3mf", "bed": "empty",
             "arm": {"holding": "printed", "from": "", "job_id": 1}}
    af.storage.write_json(af.STATE_PATH, stand)
    af._farm.update(running=False, recovery=dict(stand), arm=dict(stand["arm"]))
    af.need_arm_check()
    gespeichert = af.storage.read_json(af.STATE_PATH, {})
    assert gespeichert["running"] is True and gespeichert["job_name"] == "a.3mf" and gespeichert["arm_check"]
    asyncio.run(control.confirm_arm_check())
    gespeichert = af.storage.read_json(af.STATE_PATH, {})
    assert gespeichert["running"] is True and gespeichert["arm_check"] is False
    assert gespeichert["arm"]["holding"] == "none" == af._farm["recovery"]["arm"]["holding"]


def test_gescheiterter_start_nimmt_farm_laeuft_am_arm_zurueck(farm, monkeypatch):
    af._farm["running"] = False

    async def scheitert(req, adopt=None):
        await arm_owner.require(farm.base, claim=True, farm_running=True)
        raise HTTPException(409, "x")
    monkeypatch.setattr(af, "_start_farm", scheitert)

    async def lauf():
        with pytest.raises(HTTPException):
            await af.start_farm(af.StartRequest(bambu_id=1, use_ams=False, poll_interval=5, min_print_minutes=1))
        await asyncio.gather(*af._side_tasks)
    asyncio.run(lauf())
    assert farm.items["arm_owner"]["farm_running"] is False


def test_nicht_erreichbarer_arm_wird_einmal_gemeldet_und_seltener_gelesen(farm, monkeypatch, caplog):
    tot = "http://127.0.0.1:9"
    monkeypatch.setattr(arm_owner, "READ_PAUSE_S", 0)
    for _ in range(3):
        with pytest.raises(arm_owner.ArmUnreachable):
            asyncio.run(arm_owner.read(tot))
    assert sum("not reachable" in r.message for r in caplog.records) == 1
    gelesen = []

    async def lesen(base, **kw):
        gelesen.append(1)
        raise arm_owner.ArmUnreachable(arm_owner.NO_ANSWER)
    monkeypatch.setattr(arm_owner, "require", lesen)
    af._farm["idle"] = True
    for _ in range(5):
        asyncio.run(af._idle_arm_gate())
    assert len(gelesen) == 1


# ── Drittes Gegenlesen: Vermerk je Druck, geänderte Sequenz, Bestätigung kurz vor dem Senden ─
def test_vermerk_gilt_nicht_fuer_den_naechsten_druck_desselben_jobs(farm, monkeypatch):
    echt = af._book_op
    _druck_am_greifer(monkeypatch)
    af._farm["_print_taken"] = 1                 # voriger Versuch: von Hand abgenommen
    monkeypatch.setattr(af, "_set_bed", lambda *a: None)
    echt("eject", af._farm["jobs"][0], 1, 2)     # neu gedruckt und ausgeworfen
    asyncio.run(_lagern(EINLAGERN[0]))
    assert len(farm.fahrten()) == 1


@pytest.mark.parametrize("schritt", EINLAGERN)
def test_ohne_gebuchten_druck_gilt_der_greifer_als_unklar(farm, monkeypatch, schritt):
    """Niemand hat „leer“ bestätigt: Ein eigener G-code kann den Druck geholt haben."""
    _druck_am_greifer(monkeypatch, holding="none")
    with pytest.raises(af._TakenByHand, match="kein fertiger Druck gebucht"):
        asyncio.run(_lagern(schritt))
    assert af._farm["arm"]["holding"] == "unknown" and farm.fahrten() == []


@pytest.mark.parametrize("schritt", EINLAGERN)
def test_abgenommen_waehrend_die_datenbank_antwortet(farm, monkeypatch, schritt):
    regal = _druck_am_greifer(monkeypatch)
    echt, nimmt = arm_owner.require, []

    async def require(*a, **kw):
        await echt(*a, **kw)
        if af._farm.get("_storing") and not nimmt:
            nimmt.append(1)
            af._print_off_gripper((af._farm.get("arm") or {}).get("holding"))
            af._set_arm("none")
    monkeypatch.setattr(arm_owner, "require", require)
    with pytest.raises(af._TakenByHand):
        asyncio.run(_lagern(schritt))
    assert nimmt and farm.fahrten() == [] and not af._farm.get("_storing")
    assert regal["slots"]["1-2"]["status"] == "locked" and af._farm["arm"]["holding"] == "none"
