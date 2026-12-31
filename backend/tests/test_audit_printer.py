"""Funde C1–C10 (ohne C4) aus der Prüfung vom 23.12.2026: Druckertreiber und Kamera.

Geräte sind Fake-Server auf 127.0.0.1 in der echten Antwortform (Moonraker
`{"result": …}`, MQTT 3.1.1, MJPEG), nie echte Drucker.
"""
import asyncio
import json
import socket
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("paho.mqtt.client")

from fastapi import HTTPException  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.models.models import Base  # noqa: E402
from app.models.models import Device, PrinterType, UploadedFile  # noqa: E402
from app.routers import autofarm as af, control, printer  # noqa: E402
from app.services import (ams_match, bambu_manager, bambu_mqtt, camera_hub,  # noqa: E402
                          moonraker_printer as mp, printer_guard, printer_link, profiles)
from test_snapmaker_u1 import OBJECTS, u1_status  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0bild\xff\xd9"


def run(coro):
    return asyncio.run(coro)


# ── Fake-Server ─────────────────────────────────────────────────────────────
def _serve(handler):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture
def moonraker():
    state = {"status": u1_status("complete"), "posts": [], "on_upload": None, "delay": {},
             "status_code": {}}
    state["status"]["idle_timeout"] = {"state": "Ready"}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _answer(self, result):
            body = json.dumps({"result": result}).encode()
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except OSError:          # Aufrufer hat aufgegeben (Zeitlimit)
                pass

        def do_GET(self):
            self._answer({"objects": OBJECTS})

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            path = self.path.split("?")[0]
            time.sleep(state["delay"].get(path, 0))
            if path == "/printer/objects/query":
                return self._answer({"status": state["status"]})
            state["posts"].append(path)
            if path in state["status_code"]:
                self.send_response(state["status_code"][path])
                self.send_header("Content-Length", "0")
                return self.end_headers()
            if path == "/server/files/upload":
                if state["on_upload"]:
                    state["on_upload"]()
                return self._answer({"item": {"path": "teil.gcode"}})
            return self._answer("ok")

    srv = _serve(H)
    state["port"] = srv.server_address[1]
    mp._objects_cache.clear()
    printer_link._moon.clear()
    yield state
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def lage(tmp_path, monkeypatch):
    """Datenbank als Datei (die zweite Sitzung schreibt aus einem anderen Thread),
    Farm aus, Buchungen nur im Speicher."""
    engine = create_engine(f"sqlite:///{(tmp_path / 't.db').as_posix()}",
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    maker = sessionmaker(bind=engine)
    db = maker()
    monkeypatch.setattr(af, "SessionLocal", maker)
    monkeypatch.setattr(af, "_persist_state", lambda: True)
    for key, value in (("running", False), ("paused", False), ("bambu_id", None),
                       ("bed", "empty"), ("recovery", None)):
        monkeypatch.setitem(af._farm, key, value)
    yield db, maker
    db.close()
    engine.dispose()


def _u1(db, port, tmp_path):
    d = Device(name="U1", device_type=PrinterType.MOONRAKER, model="u1",
               ip_address="127.0.0.1", port=port)
    pfad = tmp_path / "teil.gcode"
    pfad.write_text("G28\n")
    f = UploadedFile(filename="teil.gcode", original_filename="teil.gcode", file_type=".gcode",
                     file_path=str(pfad), file_size=4)
    db.add_all([d, f])
    db.commit()
    return d, f


def _notaus(maker):
    def ausloesen():
        s = maker()
        s.query(Device).update({Device.is_active: False})
        s.commit()
        s.close()
    return ausloesen


U1_WEGE = [("upload", lambda db, d, f: printer.send_file_to_printer(d.id, f.id, db=db)),
           ("datei", lambda db, d, f: printer.moonraker_print(d.id, {"filename": "teil.gcode"}, db=db))]


# ── C1 ──────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("weg", [w[1] for w in U1_WEGE], ids=[w[0] for w in U1_WEGE])
def test_u1_direktdruck_nicht_in_die_laufende_farm(lage, moonraker, tmp_path, monkeypatch, weg):
    db, _ = lage
    d, f = _u1(db, moonraker["port"], tmp_path)
    monkeypatch.setitem(af._farm, "running", True)
    monkeypatch.setitem(af._farm, "bambu_id", d.id)
    with pytest.raises(HTTPException) as e:
        run(weg(db, d, f))
    assert e.value.status_code == 409
    assert moonraker["posts"] == []


@pytest.mark.parametrize("weg", [w[1] for w in U1_WEGE], ids=[w[0] for w in U1_WEGE])
def test_u1_direktdruck_bucht_das_bett(lage, moonraker, tmp_path, weg):
    db, _ = lage
    d, f = _u1(db, moonraker["port"], tmp_path)
    run(weg(db, d, f))
    assert "/printer/print/start" in moonraker["posts"]
    assert af._farm["bed"] == "printing"


# ── C2 ──────────────────────────────────────────────────────────────────────
def test_notaus_waehrend_u1_upload_startet_nicht(lage, moonraker, tmp_path):
    db, maker = lage
    d, f = _u1(db, moonraker["port"], tmp_path)
    moonraker["on_upload"] = _notaus(maker)
    with pytest.raises(HTTPException) as e:
        run(printer.send_file_to_printer(d.id, f.id, db=db))
    assert e.value.status_code == 409
    assert moonraker["posts"] == ["/server/files/upload"]
    assert af._farm["bed"] == "empty"


@pytest.mark.parametrize("was", ["notaus", "farm"])
def test_bambu_druckstart_prueft_nach_dem_upload_erneut(lage, tmp_path, monkeypatch, was):
    db, maker = lage
    d = Device(name="X1C", device_type=PrinterType.BAMBU_LAB, model="x1c",
               ip_address="127.0.0.1", port=8883, access_code="00000000", serial_number="TEST")
    pfad = tmp_path / "teil.gcode"
    pfad.write_text("G28\n")
    f = UploadedFile(filename="teil.gcode", original_filename="teil.gcode", file_type=".gcode",
                     file_path=str(pfad), file_size=4)
    db.add_all([d, f])
    db.commit()
    gestartet = []

    class FTP:
        def __init__(self, *a):
            pass

        def upload_file(self, *a):
            if was == "notaus":
                _notaus(maker)()
            else:
                # Wie ein Farmstart: läuft, und zwar mit diesem Drucker.
                monkeypatch.setitem(af._farm, "running", True)
                monkeypatch.setitem(af._farm, "bambu_id", d.id)
            return True

    async def sofort(_):
        return None
    monkeypatch.setattr(printer, "BambuFTP", FTP)
    monkeypatch.setattr(printer.asyncio, "sleep", sofort)
    monkeypatch.setattr(printer_guard, "live_state", lambda device, **kw: "FINISH")
    monkeypatch.setattr(bambu_manager, "ensure", lambda device, **kw: True)
    monkeypatch.setattr(bambu_manager, "start_print", lambda *a, **kw: gestartet.append(1) or True)
    with pytest.raises(HTTPException) as e:
        run(printer.send_file_to_printer(d.id, f.id, use_ams=False, db=db))
    assert e.value.status_code == 409 and gestartet == []


def test_u1_upload_hat_ein_zeitlimit(moonraker, tmp_path, monkeypatch):
    monkeypatch.setattr(mp, "UPLOAD_TIMEOUT_S", 0.3, raising=False)
    moonraker["delay"]["/server/files/upload"] = 1.5
    pfad = tmp_path / "teil.gcode"
    pfad.write_text("G28\n")
    d = Device(id=1, ip_address="127.0.0.1", port=moonraker["port"])
    with pytest.raises(mp.httpx.ReadTimeout):
        run(mp.upload(d, str(pfad), "teil.gcode"))


# ── C3 ──────────────────────────────────────────────────────────────────────
FREMD = [("PLA", "PLA-CF"), ("PLA", "PLA-S"), ("PA", "PPA-CF"), ("PP", "PPS-CF"),
         ("PA-CF", "PA"), ("PLA", "Support For PLA")]


def _ams(typ):
    return {"ams": [{"id": "0", "tray": [{"id": "0", "tray_type": typ, "tray_color": "000000FF"}]}]}


@pytest.mark.parametrize("a,b", FREMD)
def test_verwandte_namen_sind_nicht_dasselbe_material(a, b):
    for datei, fach in ((a, b), (b, a)):
        _, missing = ams_match.match_confident([datei], ["#000000"], _ams(fach))
        assert missing and missing[0]["reason"] == "kein passendes Material im AMS"
        assert ams_match.material_mismatch([datei], "0", _ams(fach))


@pytest.mark.parametrize("name,basis", [("PLA Basic", "PLA"), ("PLA Matte", "PLA"), ("Generic PLA", "PLA"),
                                        ("Bambu PLA Basic", "PLA"), ("PLA+", "PLA"), ("PETG HF", "PETG")])
def test_handelsnamen_bleiben_grundmaterial(name, basis):
    for datei, fach in ((name, basis), (basis, name)):
        mapping, missing = ams_match.match_confident([datei], ["#000000"], _ams(fach))
        assert (mapping, missing) == ([0], [])
        assert ams_match.material_mismatch([datei], "0", _ams(fach)) == ""


# ── C5 ──────────────────────────────────────────────────────────────────────
@pytest.fixture
def mjpeg():
    stop = threading.Event()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.end_headers()
            part = b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + JPEG + b"\r\n"
            try:
                while not stop.is_set():
                    self.wfile.write(part)
                    time.sleep(0.02)
            except OSError:
                pass

    srv = _serve(H)
    yield f"http://127.0.0.1:{srv.server_address[1]}/stream"
    stop.set()
    srv.shutdown()
    srv.server_close()


def test_schnappschuss_aus_endlosem_stream_ist_ein_bild(mjpeg, monkeypatch, tmp_path):
    monkeypatch.setattr(printer, "_get_webcam_url", lambda db, i: mjpeg)
    monkeypatch.setattr(printer, "SNAP_DIR", tmp_path)

    async def lauf():
        return await asyncio.wait_for(printer.take_snapshot(1, db=None), 5)
    res = run(lauf())
    assert (tmp_path / res["filename"]).read_bytes() == JPEG


# ── C6 ──────────────────────────────────────────────────────────────────────
class Cache:
    """Persistenter Client, wie der Manager ihn sieht."""
    def __init__(self, device):
        self.device = device
        self.connected = True
        self.abgetrennt = False
        self._connect_lock = threading.Lock()
        self._started = True
        self.last_message_ts = time.monotonic()
        self.raw = {"print": {"gcode_state": "RUNNING", "mc_percent": 42, "subtask_name": "teil",
                              "ams": {"ams": [{"id": "0", "tray": []}]}}}

    def get_last_message(self):
        return self.raw

    def request_status(self):
        return True

    def disconnect(self):
        self.abgetrennt = True


@pytest.fixture
def manager(monkeypatch):
    monkeypatch.setattr(bambu_manager, "_FACTORY", Cache)
    monkeypatch.setattr(bambu_manager, "_clients", {})


def _x1c(db, **kw):
    d = Device(name="X1C", device_type=PrinterType.BAMBU_LAB, model="x1c", ip_address="127.0.0.1",
               port=8883, access_code="00000000", serial_number="ALT", **kw)
    db.add(d)
    db.commit()
    return d


@pytest.mark.parametrize("fall", ["getrennt", "verstummt"])
def test_ausgeschalteter_bambu_ist_nicht_online(lage, manager, monkeypatch, fall):
    db, _ = lage
    d = _x1c(db)
    c = bambu_manager.get_client(d)
    monkeypatch.setattr(printer, "_append_history", lambda entry: None)
    online = run(printer.get_printer_status(d.id, db=db))
    assert online["online"] is True and online["gcode_state"] == "RUNNING"
    if fall == "getrennt":
        c.connected = False
        c._last_fail = time.monotonic()
    else:
        c.last_message_ts -= 3600
        c._pushall_wait_ts = time.monotonic()
    s = run(printer.get_printer_status(d.id, db=db))
    assert s["online"] is False and s["status"] == "offline"
    assert s["gcode_state"] == "OFFLINE" and s["last_gcode_state"] == "RUNNING"
    assert s["is_printing"] is False and s["progress"] is None
    assert set(online) <= set(s)                      # kein Feld entfällt
    assert run(printer.get_printer_settings(d.id, db=db))["online"] is False


def test_alter_cache_wird_erst_nachgefragt(lage, manager):
    db, _ = lage
    d = _x1c(db)
    c = bambu_manager.get_client(d)
    c.last_message_ts -= 3600

    def antwort():
        c.last_message_ts = time.monotonic()
        return True
    c.request_status = antwort
    bambu_manager.fetch_status(d, max_wait=1.0)
    assert bambu_manager.is_fresh(d)


# ── C7 ──────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("feld,wert", [("serial_number", "NEU"), ("mqtt_port", 1884), ("use_tls", False)])
def test_geaenderte_verbindungsdaten_bauen_neu_auf(lage, manager, feld, wert):
    db, _ = lage
    d = _x1c(db)
    alt = bambu_manager.get_client(d)
    setattr(d, feld, wert)                             # dasselbe Objekt, geändert
    neu = bambu_manager.get_client(d)
    assert alt.abgetrennt and neu is not alt
    assert bambu_manager.get_client(d) is neu


# ── C8 ──────────────────────────────────────────────────────────────────────
def test_u1_homing_meldet_laeuft_noch(lage, moonraker, tmp_path, monkeypatch):
    db, _ = lage
    d, _f = _u1(db, moonraker["port"], tmp_path)
    monkeypatch.setattr(mp, "RUN_GCODE_TIMEOUT_S", 0.3, raising=False)
    monkeypatch.setattr(mp, "TIMEOUT_S", 5.0)
    echt = mp._post

    async def kurz(device, path, json=None, timeout=5.0):
        # Ohne die Korrektur stünde hier das feste 15-s-Limit: gleich kurz halten.
        return await echt(device, path, json=json, timeout=0.3 if "gcode" in path else timeout)
    monkeypatch.setattr(mp, "_post", kurz)
    moonraker["delay"]["/printer/gcode/script"] = 1.0
    res = run(printer.send_gcode(d.id, "G28", db=db))
    assert res["success"] is True and res["running"] is True


# ── C9 ──────────────────────────────────────────────────────────────────────
class Bilder(camera_hub.Producer):
    def __init__(self):
        self.zu = threading.Event()

    def open(self):
        pass

    def read(self, on_frame):
        while not self.zu.is_set() and on_frame(JPEG) is not False:
            time.sleep(0.02)

    def close(self):
        self.zu.set()


def test_geloeschtes_geraet_beendet_den_echten_hub(monkeypatch):
    monkeypatch.setattr(camera_hub, "_hubs", {})
    quelle = Bilder()
    hub = camera_hub.get_hub(("rtsp", "127.0.0.1", "0"), lambda: quelle, 2.0)
    bilder = hub.frames_iter()
    assert next(bilder) == JPEG
    try:
        assert camera_hub.drop_for_device("127.0.0.1", "0") == 1
        assert quelle.zu.is_set() and camera_hub._hubs == {}
        with pytest.raises(ConnectionError):
            for _ in range(5):
                next(bilder)
    finally:
        quelle.close()


# ── C10 ─────────────────────────────────────────────────────────────────────
class Broker:
    """Kleinster MQTT-3.1.1-Gegenpart: bestätigt PUBLISH nur, solange `ack` gilt."""
    def __init__(self):
        self.ack = True
        self.empfangen = []
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            conn, _ = self.sock.accept()
            f = conn.makefile("rb")
            while True:
                kopf = f.read(1)
                if not kopf:
                    return
                laenge, faktor = 0, 1
                while True:
                    b = f.read(1)[0]
                    laenge += (b & 127) * faktor
                    faktor *= 128
                    if b < 128:
                        break
                daten = f.read(laenge)
                typ = kopf[0] >> 4
                if typ == 1:                                        # CONNECT
                    conn.sendall(b"\x20\x02\x00\x00")
                elif typ == 8:                                      # SUBSCRIBE
                    conn.sendall(b"\x90\x03" + daten[:2] + b"\x01")
                elif typ == 3 and kopf[0] & 6:                      # PUBLISH mit QoS 1
                    n = struct.unpack("!H", daten[:2])[0]
                    self.empfangen.append(daten[4 + n:])
                    if self.ack:
                        conn.sendall(b"\x40\x02" + daten[2 + n:4 + n])
                elif typ == 12:                                     # PINGREQ
                    conn.sendall(b"\xd0\x00")
        except (OSError, IndexError):
            pass


def test_unbestaetigte_befehle_belegen_keine_sendeplaetze(monkeypatch):
    broker = Broker()
    warten = bambu_mqtt.mqtt.MQTTMessageInfo.wait_for_publish
    monkeypatch.setattr(bambu_mqtt.mqtt.MQTTMessageInfo, "wait_for_publish",
                        lambda self, timeout=None: warten(self, 0.2))
    d = Device(id=1, name="X1C", serial_number="TEST", ip_address="127.0.0.1", mqtt_port=broker.port,
               use_tls=False, access_code="00000000")
    c = bambu_mqtt.BambuLabMQTT(d)
    try:
        assert c.connect()
        broker.ack = False
        for _ in range(21):
            assert c.publish_command({"print": {"command": "pause"}}) is False
        broker.ack = True
        assert c.publish_command({"print": {"command": "stop"}}) is True
        assert b"stop" in broker.empfangen[-1]
    finally:
        c.disconnect()
        broker.sock.close()


# ── Nachprüfung: Handfahrten per G-code und /op ─────────────────────────────
@pytest.fixture
def arm(lage, monkeypatch):
    """OTTOeject plus X1C; gesendete Scripts werden nur mitgeschrieben."""
    db, _ = lage
    x1c = Device(name="X1C links", device_type=PrinterType.BAMBU_LAB, model="x1c",
                 ip_address="127.0.0.1", port=8883)
    db.add_all([Device(name="Arm", device_type=PrinterType.KLIPPER, ip_address="127.0.0.1",
                       port=7125), x1c])
    db.commit()
    welt = {"state": "RUNNING", "sent": [], "compact": False}

    async def fire(url, script, expect=None, book=None):
        if book:
            book()
        welt["sent"].append(script)
        return False
    monkeypatch.setattr(control, "_fire_moonraker_script", fire)
    monkeypatch.setattr(control, "_mirror_for_device", lambda script: script)
    monkeypatch.setattr(control.rack_logic, "is_compact", lambda cfg: welt["compact"])
    monkeypatch.setattr(printer_guard, "live_state", lambda d, **kw: welt["state"])
    return db, welt


def _gcode(db, text):
    return run(control.send_klipper_gcode({"gcode": text}, db))


@pytest.mark.parametrize("text", [
    "EJECT_FROM_BAMBULAB_X_ONE_C", "  load_onto_bambulab_x_one_c ; einlegen",
    "G90\nM400\nOPEN_DOOR_BAMBU_X_ONE_C", "N12 Close_Door_Bambu_X_One_C",
    "G28\r\n\tPLACE_ONTO_PRINTER X=1", "_EJECT_FROM_PRINTER"])
def test_drucker_makro_als_gcode_nicht_in_den_druck(arm, text):
    db, welt = arm
    with pytest.raises(HTTPException) as e:
        _gcode(db, text)
    assert e.value.status_code == 409 and "X1C links" in e.value.detail
    assert control.ASSIGN_DEVICE_HINT not in e.value.detail     # ein Macro kennt keinen Block
    assert welt["sent"] == []


@pytest.mark.parametrize("text", ["G1 X10 F600", "; EJECT_FROM_BAMBULAB_X_ONE_C\nM400",
                                  "OTTOEJECT_HOME", "GRAB_FROM_SLOT_1"])
def test_harmloser_gcode_geht_auch_beim_druck(arm, text):
    db, welt = arm
    assert _gcode(db, text)["success"] is True
    assert len(welt["sent"]) == 1


def test_drucker_makro_bei_freiem_drucker(arm):
    db, welt = arm
    welt["state"] = "FINISH"
    assert _gcode(db, "EJECT_FROM_BAMBULAB_X_ONE_C")["success"] is True


@pytest.mark.parametrize("text", ["GRAB_FROM_SLOT_2", "m400\nstore_to_slot_1",
                                  "_GRAB_FROM_RACK RACK=1 SLOT=2",
                                  "TEST_STORAGE_RACK_CONFIGURATION"])
def test_alte_regal_makros_als_gcode_beim_kompakt_regal(arm, text):
    db, welt = arm
    welt["compact"] = True
    with pytest.raises(HTTPException) as e:
        _gcode(db, text)
    assert e.value.status_code == 409 and "Original-Regale" in e.value.detail and welt["sent"] == []


@pytest.mark.parametrize("op", ["open_door", "close_door", "eject"])
def test_op_an_der_tuer_nur_bei_freiem_drucker(arm, op):
    db, welt = arm
    with pytest.raises(HTTPException) as e:
        run(control.run_ottoeject_op({"op": op}, db))
    assert e.value.status_code == 409 and welt["sent"] == []
    assert "X1C links" in e.value.detail and control.ASSIGN_DEVICE_HINT in e.value.detail


def test_vor_den_drucker_fahren_geht_beim_druck(arm):
    db, welt = arm
    assert run(control.run_ottoeject_op({"op": "move_to_printer"}, db))["success"] is True
    assert len(welt["sent"]) == 1


# ── Nachprüfung: Bett-Buchung ───────────────────────────────────────────────
def test_verspaetete_startantwort_laesst_das_bett_gebucht(lage, moonraker, tmp_path, monkeypatch):
    db, _ = lage
    d, _f = _u1(db, moonraker["port"], tmp_path)
    echt = mp._post

    async def kurz(device, path, json=None, timeout=5.0):
        return await echt(device, path, json=json, timeout=0.3 if "start" in path else timeout)
    monkeypatch.setattr(mp, "_post", kurz)
    moonraker["delay"]["/printer/print/start"] = 1.0
    with pytest.raises(HTTPException):
        run(printer.moonraker_print(d.id, {"filename": "teil.gcode"}, db=db))
    assert af._farm["bed"] == "printing"


@pytest.mark.parametrize("weg", [w[1] for w in U1_WEGE], ids=[w[0] for w in U1_WEGE])
def test_abgelehnter_start_nimmt_die_buchung_zurueck(lage, moonraker, tmp_path, weg):
    db, _ = lage
    d, f = _u1(db, moonraker["port"], tmp_path)
    moonraker["status_code"]["/printer/print/start"] = 400
    with pytest.raises(HTTPException):
        run(weg(db, d, f))
    assert "/printer/print/start" in moonraker["posts"] and af._farm["bed"] == "empty"


@pytest.mark.parametrize("laeuft,bett", [(False, "printing"), (True, "empty")])
def test_direktdruck_auf_zweitem_drucker(lage, moonraker, tmp_path, monkeypatch, laeuft, bett):
    db, _ = lage
    db.add(Device(name="X1C", device_type=PrinterType.BAMBU_LAB, model="x1c",
                  ip_address="127.0.0.1", port=8883))
    db.commit()
    d, _f = _u1(db, moonraker["port"], tmp_path)
    assert d.id == 2
    monkeypatch.setitem(af._farm, "bambu_id", 1)
    monkeypatch.setitem(af._farm, "running", laeuft)
    run(printer.moonraker_print(d.id, {"filename": "teil.gcode"}, db=db))
    assert af._farm["bed"] == bett


def test_bambu_ohne_quittung_bleibt_gebucht(lage, tmp_path, monkeypatch):
    db, _ = lage
    d = _x1c(db)
    pfad = tmp_path / "teil.gcode"
    pfad.write_text("G28\n")
    f = UploadedFile(filename="teil.gcode", original_filename="teil.gcode", file_type=".gcode",
                     file_path=str(pfad), file_size=4)
    db.add(f)
    db.commit()
    bett_beim_start = []

    class FTP:
        def __init__(self, *a):
            pass

        def upload_file(self, *a):
            return True

    async def sofort(_):
        return None
    monkeypatch.setattr(printer, "BambuFTP", FTP)
    monkeypatch.setattr(printer.asyncio, "sleep", sofort)
    monkeypatch.setattr(printer_guard, "live_state", lambda device, **kw: "FINISH")
    monkeypatch.setattr(bambu_manager, "ensure", lambda device, **kw: True)
    monkeypatch.setattr(bambu_manager, "start_print",
                        lambda *a, **kw: bett_beim_start.append(af._farm["bed"]) or False)
    with pytest.raises(HTTPException):
        run(printer.send_file_to_printer(d.id, f.id, use_ams=False, db=db))
    assert bett_beim_start == ["printing"] and af._farm["bed"] == "printing"


# ── Nachprüfung: eigenes Profil wieder einspielen ───────────────────────────
@pytest.fixture
def abstand(monkeypatch):
    monkeypatch.setattr(profiles, "_arm_pitch", lambda racks: 54.8)


def _regal(**kw):
    return {"num_racks": 2, "slots_per_rack": 6, "slot_height_mm": 55, **kw}


def test_eigenes_unveraendertes_profil_wird_angenommen(abstand):
    assert profiles.rack_body(_regal(), _regal())["slot_height_mm"] == 55
    assert profiles.rack_body(_regal(slot_height_mm=50), _regal())["slot_height_mm"] == 50


@pytest.mark.parametrize("neu", [{"slot_height_mm": 56}, {"num_racks": 3}])
def test_groesser_oder_andere_regalzahl_wird_geprueft(abstand, neu):
    with pytest.raises(ValueError, match="Fachabstand"):
        profiles.rack_body(_regal(**neu), _regal())
