"""Trockenlauf Kompakt-Regal: Schritt für Schritt, nur mit Freigabe.

Arm und Drucker sind Attrappen; „gefahren" wird in eine Liste.
"""
import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi import HTTPException  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from conftest import api_routes  # noqa: E402
from app.main import app  # noqa: E402
from app.models.models import Base, Device, PrinterType  # noqa: E402
from app.routers import autofarm as af  # noqa: E402
from app.routers import control, dry_run, profiles, rack_manager, system  # noqa: E402
from app.services import compact_dry_run as dry  # noqa: E402
from app.services import printer_guard, rack_store, storage  # noqa: E402


class Welt:
    """Was die Attrappen melden und was beim Arm ankam."""

    def __init__(self):
        self.klipper, self.drucker = "ready", "IDLE"
        self.fahrten, self.extra = [], []
        self.waehrend = None          # läuft während der Fahrt (async)


@pytest.fixture
def welt(tmp_path, monkeypatch):
    w = Welt()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    s.add_all([
        Device(id=1, name="OTTOeject", device_type=PrinterType.KLIPPER,
               ip_address="127.0.0.1", port=7125),
        Device(id=2, name="Testdrucker", device_type=PrinterType.BAMBU_LAB,
               ip_address="127.0.0.1", port=8883),
    ])
    s.commit()
    s.close()
    w.Session = Session

    monkeypatch.setattr(af, "SessionLocal", Session)
    monkeypatch.setattr(af, "STATE_PATH", str(tmp_path / "farm_state.json"))
    monkeypatch.setattr(af, "GEOMETRY_PATH", str(tmp_path / "geometry.json"))
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    for key, value in {"running": False, "paused": False, "needs_home": False, "bed": "empty",
                       "arm": {"holding": "none", "from": "", "job_id": None},
                       "recovery": None, "error_class": None, "jobs": []}.items():
        monkeypatch.setitem(af._farm, key, value)
    monkeypatch.setitem(af._stress, "running", False)
    monkeypatch.setattr(af, "_stress_task", None)

    storage.write_json(af.GEOMETRY_PATH, {
        "gripper": "magnet", "compact_entry_mm": 200,
        "machine_limits": {"x": 1000, "y": 400, "z": 400},
        "storage": {"first_z_flat": 320, "slot_gap": -14, "y_engage": 335}})
    with rack_store.edit() as data:
        rack_store.apply_config(data, {"num_racks": 3, "slots_per_rack": 20, "slot_height_mm": 16,
                                       "rack_type": "compact", "compact_top_open": True})
        rack_store.place_empty_plates(data, 3)

    async def klipper_state(url):
        return w.klipper

    async def arm_idle():
        return None

    async def do_macro(script, _recover=True, **kw):
        w.fahrten.append(script)
        if w.waehrend:
            await w.waehrend()

    async def fire(url, script):
        w.extra.append(script)
        return False

    monkeypatch.setattr(dry_run, "_klipper_state", klipper_state)
    monkeypatch.setattr(af, "_assert_arm_idle_for_start", arm_idle)
    monkeypatch.setattr(af, "_do_macro", do_macro)
    monkeypatch.setattr(control, "_fire_moonraker_script", fire)
    monkeypatch.setattr(printer_guard, "live_state", lambda device, *a, **kw: w.drucker)
    dry.reset()
    yield w
    dry.reset()


_ECHTES_MAKRO = af._do_macro


def start():
    return asyncio.run(dry_run.start(None))


def weiter(step):
    return asyncio.run(dry_run.next_step(dry_run.NextBody(step=step)))


def stopp():
    return asyncio.run(dry_run.stop())


def fach(key):
    return rack_store.load()["slots"][key]


def arm():
    return (af._farm["arm"]["holding"], af._farm["arm"]["from"])


def codes(error):
    return [r["code"] for r in error.detail["reasons"]]


def abgelehnt(coro_oder_aufruf, code=409):
    with pytest.raises(HTTPException) as e:
        coro_oder_aufruf()
    assert e.value.status_code == code, e.value.detail
    return e.value


# ── Ablauf ──────────────────────────────────────────────────────────────────
def test_ganzer_lauf_bucht_regal_und_greifer(welt):
    plan = start()
    assert (plan["source"], plan["target"], plan["step"]) == ("3-3", "1-1", 1)
    assert [s["op"] for s in plan["steps"]] == ["grab", "move_to_printer", "store"]
    assert welt.fahrten == []                       # der Start bewegt nichts

    assert weiter(1)["step"] == 2
    assert arm() == ("empty", "3-3") and fach("3-3")["empty_plate"] is False
    assert weiter(2)["step"] == 3
    assert arm() == ("empty", "3-3")
    ende = weiter(3)
    assert (ende["state"], ende["active"], ende["step"]) == ("done", False, None)
    assert arm() == ("none", "")
    assert fach("1-1")["empty_plate"] is True and fach("1-1")["status"] == "free"
    assert len(welt.fahrten) == 3
    assert af.motion_owner() is None and af._farm["error_class"] is None


def test_halbes_tempo_und_danach_wieder_normal(welt):
    g = storage.read_json(af.GEOMETRY_PATH, None)
    storage.write_json(af.GEOMETRY_PATH, {**g, "speed_factor": 160})
    start()
    weiter(1)
    zeilen = welt.fahrten[0].splitlines()
    assert "M220 S80" in zeilen and zeilen[-1] == "M220 S160"
    assert zeilen.count("M220 S160") == 1


def test_eigenes_m220_wird_auch_halbiert():
    s = dry.half_speed("G90\nM220 S200\nm220s90 ; schnell\nG1 X1 F600", "M220 S100")
    assert s.splitlines() == ["G90", "M220 S100", "m220s45 ; schnell", "G1 X1 F600", "M220 S100"]


# ── Voraussetzungen ─────────────────────────────────────────────────────────
def test_jeder_grund_einzeln(welt):
    welt.klipper, welt.drucker = "shutdown", "RUNNING"
    af._farm["arm"] = {"holding": "unknown", "from": "", "job_id": None}
    g = storage.read_json(af.GEOMETRY_PATH, None)
    storage.write_json(af.GEOMETRY_PATH, {**g, "compact_entry_mm": None, "machine_limits": {}})
    e = abgelehnt(start)
    assert {"klipper_not_ready", "printer_not_free", "gripper_not_empty", "entry_missing",
            "limits_unknown"} <= set(codes(e))
    assert all(r["template"] and r["message"] for r in e.detail["reasons"])
    assert welt.fahrten == [] and not dry.active()


def test_nur_beim_kompakt_regal(welt):
    with rack_store.edit() as data:
        data["rack_type"] = "standard"
    assert codes(abgelehnt(start)) == ["not_compact"]


def test_keine_platte_und_achsgrenze(welt):
    with rack_store.edit() as data:
        rack_store.place_empty_plates(data, 0)
    assert "no_plate" in codes(abgelehnt(start))
    with rack_store.edit() as data:
        rack_store.place_empty_plates(data, 1)
    g = storage.read_json(af.GEOMETRY_PATH, None)
    storage.write_json(af.GEOMETRY_PATH, {**g, "machine_limits": {"x": 1000, "y": 400, "z": 100}})
    assert "axis_above_limit" in codes(abgelehnt(start))


@pytest.mark.parametrize("stoerung,code", [
    (lambda w: setattr(w, "drucker", "RUNNING"), "printer_not_free"),
    (lambda w: setattr(w, "drucker", None), "printer_not_free"),
    (lambda w: setattr(w, "klipper", "shutdown"), "klipper_not_ready"),
    (lambda w: setattr(w, "klipper", None), "klipper_unreachable"),
    (lambda w: af._farm.__setitem__("needs_home", True), "position_unknown"),
    (lambda w: af._farm.__setitem__("arm", {"holding": "none", "from": ""}), "gripper_changed"),
])
def test_vor_jeder_fahrt_neu_geprueft(welt, stoerung, code):
    start()
    weiter(1)
    stoerung(welt)
    assert code in codes(abgelehnt(lambda: weiter(2)))
    assert len(welt.fahrten) == 1 and dry.active()


def test_zielfach_inzwischen_belegt(welt):
    start()
    weiter(1)
    weiter(2)
    with rack_store.edit() as data:
        data["slots"]["1-1"].update({"status": "locked"})
    assert "plan_changed" in codes(abgelehnt(lambda: weiter(3)))
    assert len(welt.fahrten) == 2 and arm() == ("empty", "3-3")


# ── Freigaben ───────────────────────────────────────────────────────────────
def test_falsche_nummer(welt):
    start()
    for nummer in (0, 2, 3):
        assert codes(abgelehnt(lambda: weiter(nummer))) == ["wrong_step"]
    assert welt.fahrten == []


def test_zwei_freigaben_zugleich_ergeben_eine_fahrt(welt):
    async def lauf():
        await dry_run.start(None)
        return await asyncio.gather(dry_run.next_step(dry_run.NextBody(step=1)),
                                    dry_run.next_step(dry_run.NextBody(step=1)),
                                    return_exceptions=True)
    a, b = asyncio.run(lauf())
    fehler = [r for r in (a, b) if isinstance(r, HTTPException)]
    assert len(fehler) == 1 and codes(fehler[0]) == ["busy"]
    assert len(welt.fahrten) == 1


def test_zwei_starts_zugleich(welt):
    async def lauf():
        return await asyncio.gather(dry_run.start(None), dry_run.start(None),
                                    return_exceptions=True)
    ergebnisse = asyncio.run(lauf())
    assert sum(isinstance(r, HTTPException) and r.status_code == 409 for r in ergebnisse) == 1


# ── Gegenseitige Sperre ─────────────────────────────────────────────────────
def test_alle_anderen_wege_sind_gesperrt(welt):
    start()
    weiter(1)                                        # wartet, Platte im Greifer
    assert af.motion_owner() == dry.OWNER
    assert af.motion_owner(include_paused=True) == dry.OWNER
    assert af.motion_owner(ignore_farm=True) == dry.OWNER       # Direktdruck, 2. Drucker
    db = welt.Session()
    for aufruf in (lambda: asyncio.run(control.send_klipper_gcode({"gcode": "G28"}, db)),
                   lambda: asyncio.run(control.run_ottoeject_op({"op": "park"}, db)),
                   lambda: asyncio.run(af.start_farm(af.StartRequest(bambu_id=2, jobs=[]))),
                   lambda: asyncio.run(af.start_stress_test(af.StressStartBody())),
                   start):
        assert abgelehnt(aufruf).detail == dry.OWNER
    db.close()
    assert len(welt.fahrten) == 1 and welt.extra == []


def test_start_bei_laufender_farm(welt):
    af._farm["running"] = True
    assert "farm_running" in codes(abgelehnt(start))
    af._farm["running"], af._stress["running"] = False, True
    assert "stress_running" in codes(abgelehnt(start))


# ── Abbruch und Fehler ──────────────────────────────────────────────────────
def test_stopp_mit_platte_behaelt_die_herkunft(welt):
    start()
    weiter(1)
    r = stopp()
    assert (r["state"], r["pending"]) == ("stopped", False)
    assert arm() == ("empty", "3-3")
    assert af._farm["error_class"] == "gripper_full"
    assert af._farm["recovery"]["arm"]["holding"] == "empty"
    assert af.motion_owner() is None
    assert codes(abgelehnt(lambda: weiter(2))) == ["not_running"]


def test_stopp_waehrend_der_fahrt(welt):
    antworten = []

    async def waehrend():
        antworten.append(await dry_run.stop())
        assert af.motion_owner() == dry.OWNER        # die Fahrt läuft noch
    welt.waehrend = waehrend
    start()
    r = weiter(1)
    assert antworten[0]["pending"] is True
    assert r["state"] == "stopped" and arm() == ("empty", "3-3")
    assert len(welt.fahrten) == 1


def test_waehrend_der_fahrt_ist_der_greifer_auch_auf_platte_unbekannt(welt):
    """Startet die App mittendrin neu, liest sie genau diese Datei."""
    stand = []

    async def waehrend():
        with open(af.STATE_PATH, encoding="utf-8") as f:
            stand.append(json.load(f)["arm"])
    welt.waehrend = waehrend
    start()
    weiter(1)
    assert stand[0]["holding"] == "unknown" and stand[0]["from"] == "3-3"
    with open(af.STATE_PATH, encoding="utf-8") as f:
        assert json.load(f)["arm"]["holding"] == "empty"


@pytest.mark.parametrize("fehler", [af._MoveTimeout("hängt"), RuntimeError("Move out of range")])
def test_gescheiterte_ablage(welt, fehler):
    start()
    weiter(1)
    weiter(2)

    async def waehrend():
        assert fach("1-1")["status"] == "locked"
        raise fehler
    welt.waehrend = waehrend
    e = abgelehnt(lambda: weiter(3), 502)
    assert codes(e)[0] in ("move_timeout", "move_failed")
    assert arm()[0] == "unknown" and af._farm["needs_home"] is True
    assert fach("1-1")["status"] == "locked" and fach("1-1")["empty_plate"] is False
    assert welt.extra == ["M220 S100"]               # normales Tempo, keine Bewegung
    assert af._farm["error_class"] == "gripper_unknown"
    assert not dry.active() and len(welt.fahrten) == 3


def test_gescheitertes_tempo_zuruecksetzen_stoert_nicht(welt, monkeypatch):
    async def weg(url, script):
        raise HTTPException(502, "weg")
    monkeypatch.setattr(control, "_fire_moonraker_script", weg)

    async def waehrend():
        raise RuntimeError("abgelehnt")
    welt.waehrend = waehrend
    start()
    assert codes(abgelehnt(lambda: weiter(1), 502)) == ["move_failed"]
    assert not dry.active()


def test_notaus_sperre_vor_dem_senden_aendert_nichts(welt):
    async def waehrend():
        raise RuntimeError("Gestoppt")
    start()
    weiter(1)
    weiter(2)
    welt.waehrend = waehrend
    abgelehnt(lambda: weiter(3))
    assert arm() == ("empty", "3-3") and fach("1-1")["status"] == "free"
    assert dry.status()["state"] == "aborted"


def test_notaus_bricht_den_wartenden_lauf_ab(welt):
    start()
    weiter(1)
    assert "dry_run" in af.halt_all("Notaus")
    assert dry.status()["state"] == "aborted" and arm() == ("empty", "3-3")
    assert af.motion_owner() is None
    abgelehnt(lambda: weiter(2))


def test_9_minuten_ohne_freigabe(welt, monkeypatch):
    jetzt = [1000.0]
    monkeypatch.setattr(dry, "_clock", lambda: jetzt[0])
    start()
    weiter(1)
    jetzt[0] += dry.RELEASE_TIMEOUT_S - 1
    assert af.motion_owner() == dry.OWNER
    jetzt[0] += 2
    assert af.motion_owner() is None
    assert dry.active() is False and dry.status()["state"] == "expired" and len(welt.fahrten) == 1
    assert arm() == ("empty", "3-3") and af._farm["error_class"] == "gripper_full"


# ── Über HTTP ───────────────────────────────────────────────────────────────
def test_pfade_und_die_alte_sequenz_probe(welt):
    client = TestClient(app)
    assert client.get("/api/autofarm/dry-run/status").json()["state"] == "idle"
    r = client.post("/api/autofarm/dry-run/start")
    assert r.status_code == 200, r.text
    r = client.post("/api/autofarm/dry-run/next", json={"step": 2})
    assert r.status_code == 409 and r.json()["detail"]["reasons"][0]["params"] == [1]
    assert client.post("/api/autofarm/dry-run/next", json={"step": "1"}).status_code == 422
    assert client.post("/api/autofarm/dry-run/stop").json()["state"] == "stopped"
    assert "/api/autofarm/dry-run" in api_routes(app)


# ── Zusammenspiel mit „Platte zurücklegen" (recovery-action) ────────────────
def test_nach_dem_stopp_wird_zuruecklegen_angeboten_und_faehrt(welt):
    with rack_store.edit() as data:
        rack_store.place_empty_plates(data, 1)       # darunter ist frei
    start()
    weiter(1)
    stopp()
    assert "return_plate" in af._error_help()["actions"]
    asyncio.run(af.recovery_action(af.RecoveryActionBody(action="return_plate",
                                                         error_class="gripper_full")))
    assert arm() == ("none", "") and fach("3-1")["empty_plate"] is True
    assert len(welt.fahrten) == 2 and "Store rack 3 slot 1" in welt.fahrten[1]


def test_mit_platte_darunter_nur_der_handgriff(welt):
    """Jemand legt inzwischen eine Platte unter das Quellfach: dorthin legt der Arm nicht zurück."""
    start()
    weiter(1)
    with rack_store.edit() as data:
        data["slots"]["3-4"]["empty_plate"] = True
    stopp()
    hilfe = af._error_help()
    assert hilfe["class"] == "gripper_full" and hilfe["note"]
    assert "return_plate" not in hilfe["actions"]
    assert "confirm_gripper_empty" in hilfe["actions"]


def test_bei_unbekannter_position_nur_der_handgriff(welt):
    with rack_store.edit() as data:
        rack_store.place_empty_plates(data, 1)
    start()
    weiter(1)
    af.mark_position_unknown("Test")
    stopp()
    hilfe = af._error_help()
    assert hilfe["class"] == "gripper_full" and "return_plate" not in hilfe["actions"]


def test_waehrend_des_trockenlaufs_wird_nichts_zurueckgelegt(welt):
    start()
    weiter(1)
    abgelehnt(lambda: asyncio.run(af._return_plate()))
    assert len(welt.fahrten) == 1


# ── Hinweise nach dem Ende ──────────────────────────────────────────────────
def test_frist_liegt_unter_klippers_leerlauf_und_nennt_die_zahl(welt, monkeypatch):
    jetzt = [1000.0]
    monkeypatch.setattr(dry, "_clock", lambda: jetzt[0])
    start()
    jetzt[0] += 9 * 60 + 1
    assert dry.active() is False
    grund = dry.status()["end_reason"]
    assert dry.RELEASE_TIMEOUT_S == 9 * 60
    assert grund["template"].startswith("{0} Minuten ohne Freigabe") and grund["params"] == [9]
    assert grund["message"].startswith("9 Minuten")


def lauf_zu_ende():
    start()
    weiter(1)
    weiter(2)
    return weiter(3)


def stand():
    return asyncio.run(dry_run.status())


def test_nach_gelungenem_lauf_das_zielfach_abraeumen(welt):
    ende = lauf_zu_ende()
    assert ende["cleanup_slot"] == "1-1" == stand()["cleanup_slot"]
    assert ende["hint"]["params"] == ["1", "1"] and "Regal 1 Fach 1 nehmen" in ende["hint"]["message"]

    rack_manager.update_slot("1-1", {"empty_plate": False})     # der Weg der Oberfläche
    assert (stand()["cleanup_slot"], stand()["hint"]) == (None, None)
    with rack_store.edit() as data:                             # später liegt dort wieder eine
        data["slots"]["1-1"]["empty_plate"] = True
    assert stand()["cleanup_slot"] is None


def test_anders_belegtes_zielfach_braucht_kein_abraeumen(welt):
    lauf_zu_ende()
    rack_manager.update_slot("1-1", {"status": "occupied"})
    assert stand()["cleanup_slot"] is None


def test_gescheitertes_greifen_nennt_das_quellfach(welt):
    async def fehler():
        raise RuntimeError("Endstop")

    welt.waehrend = fehler
    start()
    abgelehnt(lambda: weiter(1), 502)
    s = stand()
    assert s["hint"]["code"] == "check_source" and s["hint"]["params"] == ["3", "3"]
    assert s["cleanup_slot"] is None and fach("3-3")["empty_plate"] is True


def test_ohne_ende_kein_hinweis(welt):
    assert (stand()["hint"], stand()["cleanup_slot"]) == (None, None)
    assert start()["hint"] is None
    assert stopp()["hint"] is None


# ── Mit dem echten _do_macro gegen einen nachgestellten Moonraker ───────────
class Moonraker:
    """HTTP auf 127.0.0.1. `antwort(script)` → None (angenommen) oder Fehlertext."""

    def __init__(self):
        self.scripts, self.antwort = [], lambda script: None
        ich = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                script = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["script"]
                ich.scripts.append(script)
                fehler = ich.antwort(script)
                body = json.dumps({"error": {"message": fehler}} if fehler else {"result": "ok"})
                self.send_response(400 if fehler else 200)
                self.end_headers()
                self.wfile.write(body.encode())

            def log_message(self, *a):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def arten(self):
        return ["home" if "OTTOEJECT_HOME" in x else
                "tempo" if "G1 " not in x else "fahrt" for x in self.scripts]


@pytest.fixture
def mr(welt, monkeypatch):
    m = Moonraker()
    s = welt.Session()
    s.get(Device, 1).port = m.server.server_address[1]
    s.commit()
    s.close()
    monkeypatch.setattr(af, "_do_macro", _ECHTES_MAKRO)

    async def fire(url, script):
        m.scripts.append(script)
        return False

    monkeypatch.setattr(control, "_fire_moonraker_script", fire)
    m.welt = welt
    yield m
    m.server.shutdown()
    m.server.server_close()


def notaus(welt):
    s = welt.Session()
    s.get(Device, 1).is_active = False
    s.commit()
    s.close()


@pytest.mark.parametrize("wie", ["stopp", "notaus"])
def test_ende_waehrend_der_referenzfahrt_greift_nicht(mr, wie):
    def antwort(script):
        if "OTTOEJECT_HOME" in script:
            if wie == "stopp":
                dry.request_end("stopped", dry.reason("stopped", "Trockenlauf gestoppt"))
            else:
                notaus(mr.welt)
                dry.abort("Notaus")

    mr.antwort = antwort
    start()
    af._farm["needs_home"] = True
    abgelehnt(lambda: weiter(1))
    assert mr.arten().count("home") == 1 and "fahrt" not in mr.arten()
    assert arm()[0] == "none" and fach("3-3")["empty_plate"] is True
    assert dry.status()["active"] is False


def test_referenzfahrt_ist_eine_eigene_fahrt_mit_halbem_tempo(mr):
    start()
    af._farm["needs_home"] = True
    weiter(1)
    assert mr.arten() == ["home", "fahrt"]
    home = mr.scripts[0]
    assert home.index("M220 S50") < home.index("OTTOEJECT_HOME") < home.index("M220 S100")


def test_notaus_nach_dem_homing_stoppt_auch_die_farm(mr):
    def antwort(script):
        if "OTTOEJECT_HOME" in script:
            notaus(mr.welt)

    mr.antwort = antwort
    af._farm["needs_home"] = True
    with pytest.raises(RuntimeError, match="Gestoppt"):
        asyncio.run(af._do_macro("G1 X10 F600"))
    assert mr.arten() == ["home"]


@pytest.mark.parametrize("greifer", ["empty", "printed"])
def test_mit_platte_im_greifer_wird_nie_referenziert(mr, greifer):
    af._farm["needs_home"] = True
    af._farm["arm"] = {"holding": greifer, "from": "3-1", "job_id": None}
    with pytest.raises(RuntimeError, match="Nicht referenziert"):
        asyncio.run(af._do_macro("G1 X10 F600"))
    assert mr.scripts == [] and af._farm["needs_home"] is True


def test_must_home_beim_greifen_referenziert_und_versucht_es_einmal_neu(mr):
    mr.antwort = lambda script: ("Must home axis first"
                                 if "G1 " in script and len(mr.scripts) == 1 else None)
    start()
    assert weiter(1)["step"] == 2
    assert mr.arten() == ["fahrt", "home", "fahrt"] and arm() == ("empty", "3-3")


@pytest.mark.parametrize("schritt", [2, 3])
def test_must_home_mit_platte_bucht_zurueck(mr, schritt):
    start()
    for i in range(1, schritt):
        weiter(i)
    mr.scripts.clear()
    mr.antwort = lambda script: "Must home axis first" if "G1 " in script else None
    ziel = dict(fach("1-1"))
    fehler = abgelehnt(lambda: weiter(schritt))
    assert codes(fehler) == ["not_homed"]
    assert mr.arten() == ["fahrt", "tempo"] and "M220 S100" in mr.scripts[1]
    assert arm() == ("empty", "3-3") and fach("1-1") == ziel
    assert af._farm["needs_home"] is True and dry.status()["active"] is False
    assert af._farm["error_class"] == "gripper_full"


def test_doppeltes_zeitlimit_bei_halbem_tempo(mr, monkeypatch):
    limits, echt = [], af.httpx.AsyncClient

    def client(*a, **kw):
        limits.append(kw.get("timeout"))
        return echt(*a, **kw)

    monkeypatch.setattr(af.httpx, "AsyncClient", client)
    start()
    af._farm["needs_home"] = True
    weiter(1)
    assert limits == [2 * af._move_timeout()] * 2


def test_notaus_waehrend_der_fahrt(mr):
    def antwort(script):
        notaus(mr.welt)
        dry.abort("Notaus")

    mr.antwort = antwort
    start()
    weiter(1)
    assert dry.status()["state"] == "aborted" and len(mr.scripts) == 1


# ── Prüfungen erst nach den Geräteabfragen ──────────────────────────────────
def _waehrend_der_abfrage(monkeypatch, welt, aktion):
    def live(device, *a, **kw):
        aktion()
        return welt.drucker

    monkeypatch.setattr(printer_guard, "live_state", live)


@pytest.mark.parametrize("aktion,code", [
    (lambda w: notaus(w), "emergency_stop"),
    (lambda w: af._farm.update(arm={"holding": "unknown", "from": "", "job_id": None}),
     "gripper_not_empty"),
    (lambda w: storage.write_json(af.GEOMETRY_PATH, {"gripper": "lift"}), "needs_magnet"),
])
def test_aenderung_waehrend_der_startpruefung(welt, monkeypatch, aktion, code):
    _waehrend_der_abfrage(monkeypatch, welt, lambda: aktion(welt))
    assert code in codes(abgelehnt(start))
    assert dry.status()["active"] is False


def test_unbekannte_position_waehrend_der_pruefung(welt, monkeypatch):
    start()
    weiter(1)
    _waehrend_der_abfrage(monkeypatch, welt, lambda: af.mark_position_unknown("Test"))
    assert "position_unknown" in codes(abgelehnt(lambda: weiter(2)))
    assert len(welt.fahrten) == 1


@pytest.mark.parametrize("aufruf", [lambda: af.force_reset(), lambda: af.dismiss_recovery({})])
def test_zuruecksetzen_waehrend_des_trockenlaufs(welt, aufruf):
    start()
    weiter(1)
    fehler = abgelehnt(lambda: asyncio.run(aufruf()))
    assert fehler.detail == dry.OWNER and arm() == ("empty", "3-3")


@pytest.mark.parametrize("aufruf", [
    lambda: rack_manager.compact_empty_plates({"count": 1}),
    lambda: rack_manager.update_config({"num_racks": 4}),
    lambda: asyncio.run(profiles.import_profile(
        {"schema": "om4d-profile/1", "rack_config": {"num_racks": 4}})),
    lambda: asyncio.run(system.reset_data_file("rack_slots")),
])
def test_regal_und_datei_sind_gesperrt(welt, aufruf):
    start()
    vorher = rack_store.load()
    assert abgelehnt(aufruf).detail == dry.OWNER
    assert rack_store.load() == vorher


def test_regal_bleibt_gesperrt_bis_die_letzte_stresstest_fahrt_steht(welt, monkeypatch):
    class Laeuft:
        def done(self):
            return False
    monkeypatch.setattr(af, "_stress_task", Laeuft())    # „Stopp" gedrückt, der Arm fährt noch
    assert abgelehnt(lambda: rack_manager.update_config({"num_racks": 4})).status_code == 409


def test_regal_bleibt_gesperrt_waehrend_eine_platte_zurueckgelegt_wird(welt, monkeypatch):
    monkeypatch.setitem(af._farm, "_returning", True)
    assert "zurückgelegt" in abgelehnt(lambda: rack_manager.update_config({"num_racks": 4})).detail


def test_zwei_drucker_ohne_zuordnung(welt):
    s = welt.Session()
    s.add(Device(id=3, name="Zweiter", device_type=PrinterType.BAMBU_LAB,
                 ip_address="127.0.0.1", port=8883))
    s.commit()
    s.close()
    fehler = abgelehnt(start)
    assert "printer_unassigned" in codes(fehler) and welt.fahrten == []


def test_status_liest_nur(welt, monkeypatch):
    start()
    weiter(1)
    monkeypatch.setattr(dry, "_clock", lambda: 10 ** 9)
    vorher = (dry.peek().state, af._farm.get("error_class"))
    assert stand()["state"] == "waiting" and stand()["expires_in_s"] == 0
    assert (dry.peek().state, af._farm.get("error_class")) == vorher


def test_status_schreibt_das_regal_nicht(welt, monkeypatch):
    lauf_zu_ende()
    monkeypatch.setattr(rack_store, "save", lambda data: pytest.fail("GET hat gespeichert"))
    monkeypatch.setattr(rack_store, "load", lambda: pytest.fail("GET hat migriert"))
    assert stand()["cleanup_slot"] == "1-1"


def test_frist_endet_per_timer_ohne_abfrage(welt, monkeypatch):
    monkeypatch.setattr(dry, "RELEASE_TIMEOUT_S", 0.2)

    async def ablauf():
        await dry_run.start(None)
        await dry_run.next_step(dry_run.NextBody(step=1))
        await asyncio.sleep(0.6)
        return dry.peek().state

    assert asyncio.run(ablauf()) == "expired"
    assert af._farm["error_class"] == "gripper_full" and len(welt.fahrten) == 1


def test_abgebrochene_anfrage_behauptet_nichts(welt):
    async def ablauf():
        await dry_run.start(None)
        welt.waehrend = lambda: asyncio.sleep(30)
        t = asyncio.create_task(dry_run.next_step(dry_run.NextBody(step=1)))
        while not welt.fahrten:
            await asyncio.sleep(0.01)
        t.cancel()
        with pytest.raises(asyncio.CancelledError):
            await t

    asyncio.run(ablauf())
    assert arm()[0] == "unknown" and af._farm["needs_home"] is True
    assert dry.status()["state"] == "failed" and fach("3-3")["empty_plate"] is True



def test_stopp_vor_dem_senden_ist_kein_fremder_arm(welt):
    async def waehrend():
        raise dry_run.arm_owner.ArmRefused("Gestoppt")
    start()
    weiter(1)
    weiter(2)
    welt.waehrend = waehrend
    assert codes(abgelehnt(lambda: weiter(3))) == ["emergency_stop"]
