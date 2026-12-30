"""Ganze Farm im Testprozess: echter _run_farm, echte Endpunkte, echte Dateien (tmp_path). Fake sind
nur Arm (HTTP-Grenze) und Drucker. `Welt` führt mit, wo die Platten WIRKLICH liegen."""
import asyncio
import json
import os
import re

import httpx
import pytest

pytest.importorskip("fastapi")

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.db.database import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.models import Base, Device, PrinterType, UploadedFile  # noqa: E402
from app.routers import autofarm as af, control  # noqa: E402
from app.services import (bambu_manager as bm, farm_history, farm_settings, geometry_store,  # noqa: E402
                          rack_store, storage)

SCHLAF = asyncio.sleep


def _s(t, label, value="", seconds=0, **kw):
    return {"type": t, "label": label, "value": value, "seconds": seconds, **kw}


NEW = [_s("macro", "OTTOeject homen", "OTTOEJECT_HOME"), _s("app_op", "Tür öffnen", "open_door")]
NEXT = [_s("app_op", "Holen", "grab_magazine"), _s("app_op", "Platte einlegen", "place"),
        _s("app_op", "Tür schließen", "close_door"), _s("send_file", "Druckdatei senden"),
        _s("macro", "Parken", "PARK_OTTOEJECT"), _s("wait_print", "Warten"),
        _s("macro", "OTTOeject homen", "OTTOEJECT_HOME"), _s("app_op", "Tür öffnen", "open_door"),
        _s("app_op", "Auswerfen", "eject"),
        _s("app_op", "Platte zurücklegen", "store")]


class Welt:
    """Wo die Platten wirklich sind. verstoss = Zusammenstoß oder Griff ins Leere."""

    def __init__(self):
        self.arm, self.bett, self.faecher, self.magazin = None, None, {}, {}
        self.drucker = {"state": "IDLE", "polls": 0, "name": ""}
        self.druckt = 3                      # Abfragen bis FINISH
        self.verstoesse, self.fahrten, self.starts, self.cmds = [], [], [], []
        self.notaus, self.referenziert = False, True
        self.vor_fahrt = None                # async (name) -> None
        self.push = []
        self.status_hook = None
        self.stoerung, self.verbunden = None, True
        self.kompakt = set()                 # Regale ohne Magazin: Fach 7 ist dort ein gewöhnliches Fach

    def nein(self, text):
        self.verstoesse.append(f"{text} (nach {self.fahrten[-3:]})")

    def fahre(self, name):
        self.fahrten.append(name)
        if name == "OTTOEJECT_HOME" and self.arm:
            self.nein(f"Referenzfahrt mit {self.arm} am Greifer")
        m = re.match(r"Grab (?:magazine )?rack (\d+) slot (\d+)", name)
        if m:
            r, f = m.groups()
            if self.arm:
                self.nein(f"Griff mit {self.arm} am Greifer")
            if int(f) == 7 and int(r) not in self.kompakt:
                if self.magazin.get(int(r), 0) <= 0:
                    return self.nein(f"Griff ins leere Magazin R{r}")
                self.magazin[int(r)] -= 1
            else:
                inhalt = self.faecher.pop(f"{r}-{f}", None)
                if inhalt != "leer":
                    return self.nein(f"Griff in Fach {r}-{f} mit Inhalt {inhalt}")
            self.arm = "leer"
        elif name.startswith("Moving build plate"):
            self._am_drucker(name)
            if self.arm != "leer":
                self.nein(f"Einlegen mit {self.arm} am Greifer")
            if self.bett:
                self.nein(f"Einlegen auf {self.bett}")
            self.bett, self.arm = self.arm or self.bett, None
        elif name.startswith("Removing build plate"):
            self._am_drucker(name)
            if self.arm:
                self.nein(f"Auswerfen mit {self.arm} am Greifer")
            if self.bett != "druck":
                self.nein(f"Auswerfen von {self.bett}")
            self.arm, self.bett = self.bett, None
        elif name.startswith("Store rack"):
            r, f = re.match(r"Store rack (\d+) slot (\d+)", name).groups()
            belegt = [k for k in self.reicht(r, int(f)) if k in self.faecher]
            if belegt:
                self.nein(f"Einlagern in {r}-{f}, belegt: {belegt}")
            if self.arm:
                self.faecher[f"{r}-{f}"] = self.arm
            self.arm = None

    boeden = 1
    verbindung = (0, 1)          # neue Nummer = Drucker war weg

    def reicht(self, r, f):
        return [f"{r}-{f + i}" for i in range(self.boeden)]

    def _am_drucker(self, name):
        if self.drucker["state"] in ("RUNNING", "PREPARE", "PAUSE"):
            self.nein(f"{name} im laufenden Druck ({self.drucker['state']})")

    def start(self, name):
        if not self.bett:
            self.nein("Druck auf das blanke Bett")
        elif self.bett == "druck":
            self.nein("Druck auf einen fertigen Druck")
        self.bett = "druck"
        self.drucker = {"state": "PREPARE", "polls": 0, "name": name}
        self.starts.append(name)
        return True

    def cmd(self, cmd):
        self.cmds.append(cmd)
        d = self.drucker
        if cmd == "stop" and d["state"] in ("RUNNING", "PREPARE", "PAUSE"):
            d["state"] = "FAILED"
        elif cmd == "pause" and d["state"] in ("RUNNING", "PREPARE"):
            d["state"] = "PAUSE"
        elif cmd == "resume" and d["state"] == "PAUSE":
            d["state"] = "RUNNING"
        return True

    def status(self):
        d = self.drucker
        if self.status_hook:
            eigen = self.status_hook(d)
            if eigen is not None:
                return {"print": eigen}
        if d["state"] in ("PREPARE", "RUNNING"):
            d["polls"] += 1
            d["state"] = "RUNNING" if d["polls"] <= self.druckt else "FINISH"
        lauf = d["state"] in ("RUNNING", "PAUSE")
        return {"print": {"gcode_state": d["state"], "mc_percent": 50 if lauf else 100,
                          "mc_remaining_time": 30 if lauf else 0, "total_layer_num": 100,
                          "subtask_name": d["name"], "bed_temper": 25.0, "hms": [], "home_flag": 7}}


def _name(script):
    m = re.search(r"^M117 (.*)$", script, re.M)
    return m.group(1).strip() if m else \
        [z for z in script.split("\n") if z and not z.startswith(("G90", "M220"))][0]


@pytest.fixture
def farm(monkeypatch, tmp_path):
    w = Welt()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    pfad = tmp_path / "teil.gcode"
    pfad.write_text("G1 Z0.2\nG1 X100 Y100 E1\nG1 Z20\nG1 X100 Y100 E2\n")
    db = Session()
    db.add(Device(id=1, name="X1C", device_type=PrinterType.BAMBU_LAB, model="x1c", ip_address="127.0.0.1",
                  port=8883, serial_number="00M00A000000000", access_code="12345678", is_active=True))
    db.add(Device(id=2, name="Arm", device_type=PrinterType.KLIPPER, ip_address="127.0.0.1", port=1,
                  is_active=True))
    db.add(UploadedFile(id=1, filename="teil.gcode", original_filename="teil.gcode", file_path=str(pfad),
                        file_type=".gcode", file_size=10))
    db.commit()
    db.close()

    def sitzung():
        s = Session()
        try:
            yield s
        finally:
            s.close()
    app.dependency_overrides[get_db] = sitzung
    monkeypatch.setattr(af, "SessionLocal", Session)
    from app.routers import files
    w.crash_echt = files.crash_result
    monkeypatch.setattr(files, "crash_result", lambda *a, **k: {"crash_risk": False})
    for name in ("SEQ_PATH", "QUEUE_PATH", "LOG_PATH", "STATS_PATH", "TIMELINE_PATH", "COMPLETED_PATH",
                 "STATE_PATH", "HMS_PATH", "SETTINGS_PATH"):
        monkeypatch.setattr(af, name, str(tmp_path / f"{name.lower()}.json"))
    monkeypatch.setattr(farm_settings, "PATH", af.SETTINGS_PATH)
    monkeypatch.setattr(farm_history, "PATH", str(tmp_path / "hist.json"))
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    for mod in (af, control, geometry_store):
        ziel = "PATH" if mod is geometry_store else "GEOMETRY_PATH"
        monkeypatch.setattr(mod, ziel, str(tmp_path / "geo.json"))

    async def moon(request):
        pfad_ = request.url.path
        if pfad_ == "/printer/emergency_stop":
            w.notaus = True
            return httpx.Response(200, json={"result": "ok"})
        if pfad_ == "/printer/firmware_restart":
            w.notaus = False
            w.referenziert = False
            return httpx.Response(200, json={"result": "ok"})
        if request.method == "GET":
            return httpx.Response(200, json={"result": {"status": {"idle_timeout": {"state": "Ready"}}}})
        name = _name(json.loads(request.content)["script"])
        if w.vor_fahrt:
            await w.vor_fahrt(name)
        if w.notaus:
            return httpx.Response(400, json={"error": {"code": 400, "message": "Klipper state: shutdown"}})
        if name == "OTTOEJECT_HOME":
            w.referenziert = True
        elif not w.referenziert:
            return httpx.Response(400, json={"error": {"code": 400, "message": "Must home axis first"}})
        stoer = w.stoerung(name) if w.stoerung else None
        if stoer == "abgelehnt":
            return httpx.Response(400, json={"error": {"code": 400, "message": "Move out of range"}})
        if stoer == "weg_vorher":
            raise httpx.ConnectError("Verbindung weg", request=request)
        if stoer == "haengt_vorher":
            raise httpx.ReadTimeout("keine Antwort", request=request)
        w.fahre(name)
        if stoer == "weg_nachher":
            raise httpx.ReadError("Verbindung getrennt", request=request)
        if stoer == "haengt_nachher":
            raise httpx.ReadTimeout("keine Antwort", request=request)
        await SCHLAF(0.002)
        return httpx.Response(200, json={"result": "ok"})

    echt = httpx.AsyncClient

    class Client(echt):
        def __init__(self, *a, **kw):
            if "transport" not in kw:
                kw["transport"] = httpx.MockTransport(moon)
            super().__init__(*a, **kw)
    monkeypatch.setattr(httpx, "AsyncClient", Client)

    async def kurz(t=0, *a):
        await SCHLAF(min(float(t or 0), 0.004))
    monkeypatch.setattr(asyncio, "sleep", kurz)
    monkeypatch.setattr(af, "GATE_GRACE_S", 0.02)
    monkeypatch.setattr(af, "FINISH_GRACE_S", 0.02)

    async def nichts(*a, **kw):
        return None

    async def push(text, *a, **kw):
        w.push.append(text)

    async def ams(*a, **kw):
        return {}
    monkeypatch.setattr(af, "_notify", push)
    monkeypatch.setattr(af, "capture_snapshot", nichts)
    monkeypatch.setattr(af, "BambuFTP", type("F", (), {"__init__": lambda s, *a: None,
                                                       "upload_file": lambda s, p, n: os.path.exists(p)}))
    monkeypatch.setattr(bm, "ensure", lambda *a, **k: w.verbunden)
    monkeypatch.setattr(bm, "is_connected", lambda d: w.verbunden)
    monkeypatch.setattr(bm, "request_pushall", lambda d: True)
    monkeypatch.setattr(bm, "fresh_report", lambda d, *a, **k: w.verbunden)
    monkeypatch.setattr(bm, "steady", lambda d: w.verbunden)
    monkeypatch.setattr(bm, "connection_no", lambda d: w.verbindung)
    monkeypatch.setattr(bm, "status_age", lambda d: 0.1)
    monkeypatch.setattr(bm, "last_status", lambda d: w.status())
    monkeypatch.setattr(bm, "start_print", lambda d, n, **k: w.verbunden and w.start(n))
    monkeypatch.setattr(bm, "print_command", lambda d, c: w.cmd(c))
    monkeypatch.setattr(bm, "fresh_ams", ams)
    monkeypatch.setattr(af, "_arm_lock", asyncio.Lock())
    monkeypatch.setattr(af, "_arm_holder", None)
    monkeypatch.setattr(af, "_stress_task", None)
    monkeypatch.setattr(af, "_start_pending", False)
    for key, val in {"running": False, "paused": False, "stopping": False, "idle": False, "paused_by": None,
                     "log": [], "log_en": [], "error": None, "error_class": None, "bed": "empty", "jobs": [],
                     "needs_home": False, "stop_reason": None, "recovery": None, "current_job_id": None,
                     "geometry": None, "arm": dict(af._ARM_EMPTY), "_queue_next_id": 1}.items():
        monkeypatch.setitem(af._farm, key, val)
    for key in ("_plate_ready", "_restart_job", "_moving_plate", "_storing", "_queue_broken", "_status_cache",
                "_returning", "_settings_mtime", "_sent_print", "_resume_due", "_rack_todo", "_parked_idle", "_maintenance",
                "_known_run", "_other_beds", "_hand_plate", "_arm_was_empty", "_own_files", "_run_device", "_z_homed_on", "_printer_held"):
        af._farm.pop(key, None)
    storage.write_json(af.SEQ_PATH, {"schema_version": af.SEQ_SCHEMA_VERSION, "seq_new": NEW, "seq_next": NEXT})
    storage.write_json(af.SETTINGS_PATH, {**farm_settings.DEFAULTS, "use_ams": False, "poll_interval": 1,
                                          "conn_alarm": False})
    w.pfad, w.Session, w.tmp = pfad, Session, tmp_path
    yield w
    app.dependency_overrides.pop(get_db, None)


def regal(w, magazin=True, hoehe=50):
    d = rack_store.default_data(2, 6)
    d["slot_height_mm"] = hoehe
    if magazin:
        d.update(magazine_defaults=[4, 4], magazine_counts=[4, 4])
        w.magazin = {1: 4, 2: 4}
    else:
        d.update(magazine_slot=0, magazine_counts=[0, 0], empty_plates_migrated=True)
        for k in ("2-1", "2-2", "2-3"):
            d["slots"][k]["empty_plate"] = True
            w.faecher[k] = "leer"
    rack_store.save(d)
    if hoehe > 55:       # der Arm muss so weit fahren, wie geplant wird, sonst startet nichts
        geo = storage.read_json(af.GEOMETRY_PATH, {}) or {}
        storage.write_json(af.GEOMETRY_PATH, {**geo, "storage": {**(geo.get("storage") or {}), "slot_gap": hoehe - 30}})


def faecher():
    return {k: v for k, v in rack_store.load()["slots"].items()}


def jobs(n, hoehe=20.0):
    af._farm["jobs"] = [{**af.JobIn(id=i, fileId=1, fileName="teil.gcode", slot="1-0").model_dump(),
                         "object_height_mm": hoehe, "layerHeightMm": hoehe / 100} for i in range(1, n + 1)]
    af._farm["_queue_next_id"] = n + 1


def api():
    # Echter Transport der App; der gepatchte Client darüber.
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1", timeout=20)


async def start(c, by="user"):
    return await c.post("/api/autofarm/start", json={"bambu_id": 1, "use_ams": False, "poll_interval": 1,
                                                     "by": by})


async def bis(bedingung, sek=8.0):
    ende = asyncio.get_running_loop().time() + sek
    while asyncio.get_running_loop().time() < ende:
        if bedingung():
            return True
        await SCHLAF(0.003)
    return False


async def ende(c):
    if af._farm["running"]:
        await c.post("/api/autofarm/stop")
        assert await bis(lambda: not af._farm["running"], 5), "Farm beendet sich nicht"


def fertig():
    return not any(j["status"] in ("pending",) + ("running", "sending", "printing") for j in af._farm["jobs"])
