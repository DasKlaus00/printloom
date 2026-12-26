"""KI prüft das Druckbett und gibt es frei (seit v1.1.101).

Der Drucker ist ein Fake: Er sammelt den G-code, statt zu fahren. Sperren, Rechte und
Buchungen laufen über die echten Endpunkte."""
import asyncio
import json
import time

import pytest

pytest.importorskip("fastapi")

from app.models.models import Device, PrinterType          # noqa: E402
from app.routers import autofarm, bed_check as router, printer      # noqa: E402
from app.services import appsettings, bed_check, printer_guard      # noqa: E402
from test_mcp import SAFE, _arm, _file, _key, _rights, _tool, access, client, db   # noqa: E402,F401

JA = {"whole_plate_visible": True, "plate_in_place": True, "plate_is_empty": True}
JPEG = b"\xff\xd8\xffbild"


def _buchung(**neu):
    return {"name": "a.gcode", "height_mm": 40.0, "device_id": 1, "sent_at": time.time() - 3605, "clean": True, **neu}


class Fake:
    """Drucker nach fertigem Direktdruck „a“, 40 mm hoch, Achsen referenziert."""

    def __init__(self):
        self.p = {"gcode_state": "FINISH", "subtask_name": "a.gcode", "home_flag": -8 | 7,
                  "gcode_start_time": str(int(time.time()) - 3600)}
        self.gcode, self.nach, self.bild, self.fotos = [], {}, JPEG, 0
        self.gestartet = []
        self.verbunden = True

    def send(self, device, gcode, reconnect=True):
        assert reconnect is False, "nach einem Abriss nie blind weiterfahren"
        self.gcode.append(gcode)
        tun = self.nach.get(len(self.gcode))
        if tun:
            tun()
        return True

    def foto(self, *a, fresh=False):
        assert fresh, "ein zwischengespeichertes Bild zeigt vielleicht die alte Betthöhe"
        self.fotos += 1
        if isinstance(self.bild, Exception):
            raise self.bild
        return self.bild

    @property
    def z(self):
        return [int(g.split("Z")[1].split()[0]) for g in self.gcode if "Z" in g]


@pytest.fixture
def fake(client, db, monkeypatch, tmp_path):      # noqa: F811
    f = Fake()
    echt = asyncio.sleep
    monkeypatch.setattr(router.asyncio, "sleep", lambda s, *a: echt(0))
    monkeypatch.setattr(bed_check, "store_file", lambda: str(tmp_path / "bed_check.json"))
    monkeypatch.setattr(bed_check, "image_dir", lambda: tmp_path / "bed")
    monkeypatch.setattr(autofarm, "STATE_PATH", str(tmp_path / "farm_state.json"))
    bm = router.bambu_manager
    monkeypatch.setattr(bm, "last_status", lambda d: {"print": dict(f.p)})
    monkeypatch.setattr(bm, "send_gcode", f.send)
    monkeypatch.setattr(bm, "set_chamber_light", lambda d, on: True)
    monkeypatch.setattr(bm, "ensure", lambda *a, **k: True)
    monkeypatch.setattr(bm, "steady", lambda d: f.verbunden)
    monkeypatch.setattr(bm, "fresh_report", lambda d: f.verbunden)
    monkeypatch.setattr(printer, "_moved_at", {})
    monkeypatch.setattr(router, "_moving_until", 0.0)
    monkeypatch.setattr(bm, "start_print", lambda *a, **k: f.gestartet.append(1) or True)
    monkeypatch.setattr(printer_guard, "live_state", lambda d: f.p["gcode_state"])
    monkeypatch.setattr(router.camera, "single_frame", f.foto)
    monkeypatch.setattr(appsettings, "camera_disabled", lambda: False)
    monkeypatch.setattr(printer, "_direct_until", {})
    monkeypatch.setattr(router, "_checks", {})
    monkeypatch.setattr(router, "_photo", None)
    for k, v in {"bed_print": _buchung(), "plate_after": None, "stopping": False, "_bed_check": None}.items():
        monkeypatch.setitem(autofarm._farm, k, v)
    autofarm._farm.pop("_bed_check")                 # nur vorgemerkt, damit es nach dem Test weg ist
    autofarm._set_bed("printing")
    autofarm._farm["recovery"] = autofarm._load_recovery()
    monkeypatch.setitem(autofarm._farm, "_bed_release", None)
    ref = bed_check.save_image(1, b"\xff\xd8\xffleer")
    bed_check.set_reference(ref, 120, 1)
    f.key = _key()
    _rights(client, bed="write", print="write")
    return f


def _check(client, f):      # noqa: F811
    r = _tool(client, f.key, "check_bed")
    assert not r["isError"], r["content"][0]["text"]
    return r


def _text(r):
    return r["content"][0]["text"]


# ── Rechnen ──────────────────────────────────────────────────────────────────

def test_fahrt_erst_runter_dann_parken_dann_hoch():
    steps, grund = bed_check.plan(120, 100)
    code = [g for g, _ in steps]
    assert grund is None and "Z250" in code[0] and code[1] == bed_check.PARK
    hoch = [int(g.split("Z")[1].split()[0]) for g in code[2:]]
    assert hoch == sorted(hoch, reverse=True) and hoch[-1] == 120
    assert all(g.startswith("G90") and "G28" not in g for g in code)
    # Die Wartezeit reicht für den Weg: 15 mm/s.
    assert steps[0][1] >= 250 / 15 and sum(s for _, s in steps[2:]) >= 130 / 15


@pytest.mark.parametrize("hoehe, max_z, geht", [
    (120, 100.0, True), (120, 100.1, False), (120, None, False), (250, 230, True), (250, 231, False),
    (29, 0, False), (251, 0, False), (30, 0, True)])
def test_abstand_zum_letzten_druck(hoehe, max_z, geht):
    steps, grund = bed_check.plan(hoehe, max_z)
    assert bool(steps) is geht and bool(grund) is not geht


@pytest.mark.parametrize("flag, ja", [(7, True), (-8 | 7, True), (6, False), (0, False),
                                      (None, False), (True, False), ("7", False)])
def test_referenziert_nur_mit_allen_drei_achsen(flag, ja):
    assert bed_check.homed({"print": {"home_flag": flag}}) is ja
    assert bed_check.homed(None) is False


def _status(start, name="Halter.3mf", state="FINISH"):
    return {"print": {"subtask_name": name, "gcode_start_time": start, "gcode_state": state}}


def test_hoehe_nur_fuer_genau_diesen_lauf():
    b = {"name": "Halter.3mf", "height_mm": 12.5, "device_id": 1, "sent_at": 1000.0, "clean": True}
    assert bed_check.last_height(b, 1, _status("1030")) == 12.5
    assert bed_check.last_height({**b, "clean": False}, 1, _status("1030")) == 12.5
    assert bed_check.last_height({**b, "clean": False}, 1, _status("1030", state="IDLE")) is None
    for buchung, dev, status in (
            (b, 1, _status("1030", "Halter")), (b, 1, _status("1030", "")), (b, 2, _status("1030")),
            (b, 1, _status("1121")), (b, 1, _status("879")), (b, 1, _status(None)), (b, 1, _status("")),
            (None, 1, _status("1030")), ({**b, "height_mm": None}, 1, _status("1030")),
            ({**b, "height_mm": 0}, 1, _status("1030")), (b, 1, None)):
        assert bed_check.last_height(buchung, dev, status) is None


def _schichten(bis, von=0, zeile="G1 Z{z} F600"):
    return "".join(f";LAYER_CHANGE\n{zeile.format(z=z)}\nG1 X100 Y100 E1\n" for z in range(von, bis + 1, 10))


@pytest.mark.parametrize("text, hoehe", [
    ("; max_z_height: 50.00\n" + _schichten(50) + "G1 Z150\n", 50.0),            # Endfahrt ohne Material
    ("; max_z_height: 10.00\n" + _schichten(200), 200.0),                        # Kopf stimmt nicht
    ("; max_z_height: 10.00\n" + _schichten(200, zeile="N10 G1Z{z}F600"), 200.0),
    ("; max_z_height: 10\n; max_z_height: 200\n", 200.0),
    ("; max_z_height: 50\nG91\nG1 Z300\nG90\n" + _schichten(50), 50.0),
    ("; max_z_height: 10\nG91\nG1 Z50\nG90\nG1 X1 Y1 E1\n", None),               # Höhe der Bahn unklar
    ("; max_z_height: 10\nG1 Z5\nG92 Z0\nG1 X1 Y1 E1\n", None),
    ("; max_z_height: 10\nG92 E0\nM73 P9\n" + _schichten(10), 10.0),
    (_schichten(20) + ";END gcode for filament\n" + _schichten(200, 30), None),   # ohne Slicer-Angabe: unbekannt
    ("; print height: 5\n" + _schichten(200), None), ("; total layer number: 9\n; layer_height: 0.2\n", None),
    ("; max_z_height: 1.2.3\n", None), ("; max_z_height: 0\n", None), ("; max_z_height: nan\n", None),
    ("; max_z_height: " + "9" * 400 + "\n", None), ("", None)])
def test_nur_die_hoehe_des_slicers_gilt(tmp_path, text, hoehe):
    f = tmp_path / "a.gcode"
    f.write_text(text)
    assert bed_check.file_height(str(f), ".gcode") == hoehe


def test_hoehe_genau_der_gedruckten_platte(tmp_path):
    import zipfile
    f = tmp_path / "a.3mf"
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("Metadata/plate_1.gcode", "; max_z_height: 10.00\n")
        z.writestr("Metadata/plate_2.gcode", _schichten(200))
        z.writestr("Metadata/plate_3.gcode", "; max_z_height: 30.00\n")
        z.writestr("Metadata/plate_4.gcode", "; max_z_height: 30.00\n" + _schichten(200))      # Kopf stimmt nicht
    assert [bed_check.file_height(str(f), ".3mf", p) for p in (None, 1, 2, 3, 4)] == [10, 10, None, 30, 200]
    f.write_bytes(b"PK kaputt")
    assert bed_check.file_height(str(f), ".3mf") is None


NAN = float("nan")


@pytest.mark.parametrize("neu", [{"sent_at": NAN}, {"sent_at": float("inf")}, {"sent_at": "x"}, {"height_mm": NAN}, {"name": 5},
                                 {"height_mm": 10 ** 400}, {"height_mm": "5"}, {"clean": "false"}, {"device_id": "1"}])
def test_kaputte_buchung_ist_unbekannt(neu):
    b = {"name": "a", "height_mm": 12.5, "device_id": 1, "sent_at": 1000.0, "clean": True}
    assert bed_check.valid_booking(b) == b and bed_check.valid_booking({**b, **neu}) is None
    assert bed_check.last_height({**b, **neu}, 1, _status("1030", "a", "IDLE")) is None
    assert bed_check.last_height(b, 1, _status("nan", "a")) is None
    assert bed_check.plan(120, NAN)[0] is None and bed_check.plan(120, -5)[0] is None


@pytest.fixture
def anzeige(monkeypatch):
    """Was der Drucker meldet; steady=False: seit dem Verbinden kam noch kein Vollreport."""
    m = {"s": None, "steady": True}
    monkeypatch.setattr(autofarm.bambu_manager, "last_status", lambda d: m["s"])
    monkeypatch.setattr(autofarm.bambu_manager, "steady", lambda d: m["steady"])
    for k in ("bed_print", "plate_after"):
        monkeypatch.setitem(autofarm._farm, k, None)
    return m


def test_buchung_vor_dem_druck(monkeypatch, anzeige):
    from types import SimpleNamespace
    dev = SimpleNamespace(id=1)

    def drucke(bett, hoehe, fremd=False):
        monkeypatch.setitem(autofarm._farm, "bed", bett)
        if fremd:
            anzeige["s"] = _status(str(time.time()), "fremd")
        autofarm.note_bed_print(dev, "x.3mf", hoehe)
        anzeige["s"] = _status(str(time.time()), "x.3mf")
        return autofarm._farm["bed_print"]["height_mm"], autofarm._farm["bed_print"]["clean"]
    assert drucke("empty", 80.0) == (80.0, False)              # was davor lag, weiß niemand
    assert drucke("printed", 10.0) == (80.0, True)             # beide liegen noch: der höhere zählt
    assert drucke("empty", 10.0) == (10.0, True)               # von einem Menschen als leer bestätigt
    assert drucke("empty", 10.0, fremd=True) == (10.0, False)
    assert drucke("printed", 10.0, fremd=True) == (None, False)
    assert drucke("printed", 10.0) == (None, True)
    anzeige["steady"] = False                                  # Status von vor einem Abriss
    assert drucke("empty", 10.0) == (10.0, False)


@pytest.mark.parametrize("fall, frei", [("nichts", True), ("fremder druck", False), ("startzeit 0", False),
                                        ("nicht sicher", False), ("andere uhr", True)])
def test_eingelegte_platte_ist_nur_bis_zum_naechsten_druck_frei(monkeypatch, anzeige, fall, frei):
    from types import SimpleNamespace
    monkeypatch.setitem(autofarm._farm, "bed", "plate")
    monkeypatch.setitem(autofarm._farm, "bambu_id", 1)
    anzeige["s"] = _status("0" if fall == "startzeit 0" else "5000", "davor")
    autofarm._note_plate(1)
    if fall == "fremder druck":
        anzeige["s"] = _status("5300", "davor")                # derselbe Name, später gestartet
    elif fall == "nicht sicher":
        anzeige["steady"] = False
    elif fall == "andere uhr":
        monkeypatch.setattr(autofarm._time, "time", lambda: 4000.0)
    autofarm.note_bed_print(SimpleNamespace(id=1), "x.3mf", 10.0)
    assert autofarm._farm["bed_print"]["clean"] is frei


def test_platte_nur_nach_einlegen_und_uebersteht_neustart(monkeypatch, tmp_path, anzeige):
    monkeypatch.setattr(autofarm, "STATE_PATH", str(tmp_path / "s.json"))
    for k in ("bed", "arm", "recovery", "needs_home"):
        monkeypatch.setitem(autofarm._farm, k, autofarm._farm.get(k))
    monkeypatch.setitem(autofarm._farm, "bambu_id", 1)
    anzeige["s"] = _status("5000", "davor")
    autofarm._set_bed("plate")                      # Zurückbuchen beweist nichts
    assert autofarm._farm["plate_after"] is None
    autofarm._book_op("place", {"id": 1})
    davor = autofarm._farm["plate_after"]
    assert davor == [1, "davor", 5000.0]
    for schreiben in (autofarm._persist_state, autofarm._clear_state):
        for bett in ("plate", "empty"):             # mit und ohne Hinweis nach dem Neustart
            for gespeichert, geladen in ((davor, davor), ([1, "a", NAN], None), ("x", None)):
                autofarm._farm.update(bed=bett, plate_after=gespeichert, bed_print=_buchung(sent_at=NAN))
                schreiben()
                autofarm._init_recovery()
                assert autofarm._farm["plate_after"] == geladen and autofarm._farm["bed_print"] is None


def test_fremder_druck_auf_bestaetigter_platte_haelt_das_bett_unten(client, fake):      # noqa: F811
    """KI bestätigt, jemand druckt hoch vom Display, dann ein abgebrochener Start aus Printloom."""
    from types import SimpleNamespace
    cid = _check(client, fake)["structuredContent"]["check_id"]
    _tool(client, fake.key, "confirm_bed_empty", check_id=cid, **JA)
    assert autofarm._farm["bed"] == "plate" and autofarm._farm["plate_after"]
    fake.p.update(subtask_name="hoch", gcode_start_time=str(int(time.time()) + 5))
    autofarm.note_bed_print(SimpleNamespace(id=1), "klein.gcode", 20.0)
    autofarm._set_bed("printing")
    fake.p.update(subtask_name="klein.gcode", gcode_state="IDLE", gcode_start_time=str(int(time.time())))
    fake.gcode.clear()
    out = _check(client, fake)["structuredContent"]
    assert fake.gcode == [] and not out.get("check_id")


# ── Verbindung, Grundlage und Sperren während der Fahrt ──────────────────────

@pytest.mark.parametrize("neu", [{"home_flag": 0}, {"subtask_name": "hoch"}, {"gcode_start_time": "1"}])
def test_aendert_sich_die_grundlage_haelt_das_bett(client, fake, neu):      # noqa: F811
    fake.nach[2] = lambda: fake.p.update(neu)
    assert _tool(client, fake.key, "check_bed")["isError"]
    assert len(fake.gcode) == 2 and not router._checks and fake.fotos == 0


def test_abriss_mitten_in_der_fahrt(client, fake):      # noqa: F811
    fake.nach[3] = lambda: setattr(fake, "verbunden", False)
    assert _tool(client, fake.key, "check_bed")["isError"] and len(fake.gcode) == 3 and not router._checks


def test_vollreport_erst_nach_dem_verbinden():
    """Ein Teil-Telegramm macht den Cache von vor dem Abriss nicht wieder gültig."""
    from types import SimpleNamespace
    from app.services import bambu_manager as bm
    from app.services.bambu_mqtt import BambuLabMQTT
    dev = SimpleNamespace(id=991, name="x", serial_number="s", ip_address="127.0.0.1")
    c = BambuLabMQTT(dev)
    voll = {"print": {"gcode_state": "FINISH", "subtask_name": "a", "home_flag": 7}}
    c.client = SimpleNamespace(subscribe=lambda t: None, publish=lambda *a, **k: None)
    c.publish_command = lambda cmd: True

    def telegramm(d):
        c._on_message(None, None, SimpleNamespace(payload=json.dumps(d).encode()))
    bm._clients[991] = c
    try:
        c._on_connect(c.client, None, None, 0)
        assert not bm.steady(dev)
        telegramm(voll)
        assert bm.steady(dev)
        assert not bm.fresh_report(dev, wait_s=0.2)              # alter Report zählt nicht als Antwort
        c._on_disconnect(None, None, 0)
        assert not bm.steady(dev) and not bm.send_gcode(dev, "G1 Z100", reconnect=False)
        c._on_connect(c.client, None, None, 0)
        telegramm({"print": {"wifi_signal": "-50dBm"}})
        assert not bm.steady(dev) and not bm.send_gcode(dev, "G1 Z100", reconnect=False)
        c.publish_command = lambda cmd: telegramm(voll) or True
        assert bm.fresh_report(dev, wait_s=1) and bm.steady(dev)
    finally:
        bm._clients.pop(991, None)


def test_ohne_quittung_bleibt_gesperrt_bis_das_bett_steht(client, fake, monkeypatch):      # noqa: F811
    monkeypatch.setattr(router.bambu_manager, "send_gcode", lambda d, g, **k: False)
    assert _tool(client, fake.key, "check_bed")["isError"]
    assert "geprüft" in autofarm.motion_owner()
    for pfad in ("/api/autofarm/start", "/api/autofarm/stress-test"):
        r = client.post(pfad, json={"bambu_id": 1, "jobs": []})
        assert r.status_code == 409 and "geprüft" in r.json()["detail"], pfad
    monkeypatch.setitem(autofarm._farm, "_bed_check", time.monotonic() - 1)
    assert autofarm.motion_owner() is None


@pytest.mark.parametrize("pfad", ["/api/printer/gcode/1?gcode=G28", "/api/printer/calibrate/1", "/api/printer/ams/1/unload"])
def test_nicht_direkt_nach_einem_fahrbefehl(client, fake, monkeypatch, pfad):      # noqa: F811
    bm = router.bambu_manager
    monkeypatch.setattr(bm, "publish_command", lambda d, c: True)
    with monkeypatch.context() as m:
        m.setattr(bm, "send_gcode", lambda d, g: True)
        assert client.post(pfad).status_code == 200
    r = _tool(client, fake.key, "check_bed")
    assert r["isError"] and "eben bewegt" in _text(r) and fake.gcode == []
    printer._moved_at[1] -= printer.MOVE_SETTLE_S
    assert not _tool(client, fake.key, "check_bed")["isError"]


@pytest.mark.parametrize("was", ["recht", "modus", "schluessel"])
def test_freigabe_lebt_nach_einem_entzug_nicht_wieder_auf(client, fake, was):      # noqa: F811
    from app.services import mcp_access
    cid = _check(client, fake)["structuredContent"]["check_id"]
    _tool(client, fake.key, "confirm_bed_empty", check_id=cid, **JA)
    assert autofarm.bed_released(1)
    fake.verbunden = False                              # der Status könnte veraltet sein
    assert not autofarm.bed_released(1)
    fake.verbunden = True
    if was == "recht":
        _rights(client, bed="none", print="write")
        _rights(client, bed="write", print="write")
    elif was == "modus":
        for mode in ("read", "control"):
            assert client.put("/api/system/ai-access", json={"mode": mode}).status_code == 200
    else:
        assert client.post("/api/system/ai-access/key").status_code == 200
    assert mcp_access.allows(mcp_access.rights(), "bed", "write") and not autofarm.bed_released(1)


def test_anderer_farmdrucker_macht_die_pruefung_ungueltig(client, fake, monkeypatch):      # noqa: F811
    from types import SimpleNamespace
    cid = _check(client, fake)["structuredContent"]["check_id"]

    async def anderer(db):
        return SimpleNamespace(id=2), {}
    monkeypatch.setattr(router, "_device", anderer)
    assert _tool(client, fake.key, "confirm_bed_empty", check_id=cid, **JA)["isError"]
    assert autofarm._farm["bed"] == "printing"


def test_kaputte_ablage(client, fake):      # noqa: F811
    d = bed_check.load()
    bed_check.storage.write_json(bed_check.store_file(), {**d, "log": [1, {}, {"image": ["x"]}, {"image": "a", "at": ""}]})
    assert [e["image"] for e in bed_check.log_entries()] == ["a"] and _check(client, fake)["structuredContent"]["check_id"]
    with open(bed_check.store_file(), "w") as f:
        f.write("{")
    fake.gcode.clear()
    autofarm._set_bed("plate")
    r = client.post("/api/bed-check/photo", json={"height_mm": 150, "plate_is_empty": True})
    assert r.status_code == 503 and fake.gcode == []                  # vor der Fahrt, nicht danach
    assert "bed_check" in str(client.get("/api/system/data-files").json())


def test_beschaedigte_hoehe_haelt_den_status_nicht_auf(client, fake):      # noqa: F811
    autofarm._farm["bed_print"] = _buchung(height_mm=NAN)
    autofarm._persist_state()
    autofarm._init_recovery()
    assert autofarm._farm["recovery"] and client.get("/api/autofarm/status").status_code == 200


def test_ansehen_aendert_nichts(client, fake):      # noqa: F811
    bild = bed_check.reference()["image"]
    vorher = open(bed_check.store_file(), "rb").read()
    assert client.get("/api/bed-check").status_code == client.get(f"/api/bed-check/image/{bild}").status_code == 200
    assert open(bed_check.store_file(), "rb").read() == vorher and fake.gcode == [] and fake.fotos == 0


def test_farm_speichert_die_hoehe_vor_dem_start(monkeypatch, tmp_path):
    from types import SimpleNamespace
    monkeypatch.setattr(autofarm, "STATE_PATH", str(tmp_path / "s.json"))
    monkeypatch.setitem(autofarm._farm, "bed_print", None)
    monkeypatch.setitem(autofarm._farm, "bed", "plate")
    autofarm._note_sent_print({"id": 1}, SimpleNamespace(id=1), "n.3mf", 200.0)
    assert json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))["bed_print"]["height_mm"] == 200.0
    monkeypatch.setattr(autofarm, "_persist_state", lambda: False)
    with pytest.raises(RuntimeError):
        autofarm._note_sent_print({"id": 1}, SimpleNamespace(id=1), "n.3mf", 200.0)


def test_kein_haltegrund_wird_vom_druckbett_verdeckt(client, fake, monkeypatch):      # noqa: F811
    from fastapi import HTTPException
    from app.services import farm_help
    for cls in farm_help.CLASSES:
        monkeypatch.setitem(autofarm._farm, "error_class", cls)
        if cls == "bed_unknown" or cls in farm_help.NO_LOOK:
            autofarm.refuse_ai_bed()
        else:
            with pytest.raises(HTTPException):
                autofarm.refuse_ai_bed()


def test_referenzfoto_nicht_bei_unklarem_arm(client, db, fake, monkeypatch):      # noqa: F811
    _arm(db)
    monkeypatch.setattr(autofarm, "_assert_arm_idle_for_start", _nichts)
    autofarm._set_bed("plate")
    for k, v in (("hand_moved", True), ("needs_home", True), ("arm", {"holding": "unknown"})):
        with monkeypatch.context() as m:
            m.setitem(autofarm._farm, k, v)
            r = client.post("/api/bed-check/photo", json={"height_mm": 150, "plate_is_empty": True})
            assert r.status_code == 409 and fake.gcode == []
    assert client.post("/api/bed-check/photo", json={"height_mm": 150, "plate_is_empty": False}).status_code == 400


def test_freigabe_gilt_nur_fuer_diesen_drucker_und_haelt_den_status_nicht_auf(client, fake, monkeypatch):      # noqa: F811
    cid = _check(client, fake)["structuredContent"]["check_id"]
    _tool(client, fake.key, "confirm_bed_empty", check_id=cid, **JA)
    assert autofarm.bed_released(1) and not autofarm.bed_released(2)

    def kaputt():
        raise bed_check.storage.BrokenFile("x", "kein JSON")
    autofarm._farm["_bed_release"]["stamp"] = kaputt
    assert client.get("/api/autofarm/status").json()["bed_released"] is False


def test_gescheiterte_buchung_hinterlaesst_kein_protokoll(client, fake, monkeypatch):      # noqa: F811
    cid = _check(client, fake)["structuredContent"]["check_id"]
    monkeypatch.setattr(autofarm, "_persist_state", lambda: False)
    assert _tool(client, fake.key, "confirm_bed_empty", check_id=cid, **JA)["isError"]
    assert bed_check.log_entries() == [] and autofarm._farm["bed"] == "printing" and not autofarm.bed_released()


# ── Ablauf ───────────────────────────────────────────────────────────────────

def test_pruefen_bestaetigen_drucken(client, db, fake, monkeypatch, tmp_path):      # noqa: F811
    r = _check(client, fake)
    info = r["structuredContent"]
    assert info["moved"] and info["check_id"] and fake.z[0] == 250 and fake.z[-1] == 120
    assert [c["type"] for c in r["content"]] == ["text", "text", "image", "text", "image"]
    monkeypatch.chdir(tmp_path)
    (tmp_path / "b.gcode").write_text("; max_z_height: 60.00\n" + SAFE)
    fid = _file(db, "b.gcode")
    assert _tool(client, fake.key, "print_now", file_id=fid, bed_is_empty=True)["isError"]
    r = _tool(client, fake.key, "confirm_bed_empty", check_id=info["check_id"], **JA)
    assert not r["isError"], _text(r)
    # „plate“, nicht „empty“: Sonst legte die Farm eine zweite Platte darauf.
    assert autofarm._farm["bed"] == "plate"
    log = client.get("/api/bed-check").json()["log"]
    assert log[0]["text"] == "von KI bestätigt" and log[0]["at"] and log[0]["by"] == "ai"
    assert client.get(f"/api/bed-check/image/{log[0]['image']}").content == JPEG
    assert any("von KI bestätigt" in z for z in autofarm._farm["log"])
    assert _tool(client, fake.key, "start_farm")["isError"]

    # Direktdruck geht jetzt, und die Warteschlange bleibt liegen.
    class FTP:
        def __init__(self, *a): pass
        def upload_file(self, *a): return True
    monkeypatch.setattr(printer, "BambuFTP", FTP)
    monkeypatch.setattr(printer.print_file, "upload_plan", lambda *a: ("b.gcode", None, None, None))
    job = {"id": 7, "fileId": 1, "fileName": "warten", "status": "pending"}
    monkeypatch.setitem(autofarm._farm, "jobs", [job])
    task = autofarm._task
    r = _tool(client, fake.key, "print_now", file_id=fid, use_ams=False, bed_is_empty=True)
    assert not r["isError"], _text(r)
    assert fake.gestartet == [1]
    assert autofarm._farm["running"] is False and autofarm._task is task
    assert autofarm._farm["jobs"][0]["status"] == "pending"
    assert autofarm._farm["bed"] == "printing" and not autofarm.bed_released()
    assert autofarm._farm["bed_print"]["name"].startswith("b") and autofarm._farm["bed_print"]["height_mm"] == 60


def test_schalter_ist_ab_werk_aus_und_sperrt_auch_den_server(client, db, fake):      # noqa: F811
    _rights(client, bed="none")
    for name, args in (("check_bed", {}), ("confirm_bed_empty", {"check_id": "x", **JA})):
        r = _tool(client, fake.key, name, **args)
        assert r["isError"] and "not allowed" in _text(r)
    from app.services import mcp_access
    with mcp_access.acting(mcp_access.grant()):
        with pytest.raises(router.HTTPException) as e:
            router._only_ai()
    assert e.value.status_code == 403
    assert client.post("/api/bed-check/check").status_code == 403           # ohne KI-Zugang gar nicht
    assert fake.gcode == [] and fake.fotos == 0


def test_kein_werkzeug_aendert_rechte_oder_referenz():
    import inspect
    from app.services import mcp_tools
    src = inspect.getsource(mcp_tools)
    assert "/ai-access" not in src and "/bed-check/photo" not in src and "/bed-check/reference" not in src


@pytest.mark.parametrize("zustand", ["RUNNING", "PREPARE", "PAUSE", "FAILED", None])
def test_nur_im_leerlauf_oder_nach_fertigem_druck(client, fake, zustand):      # noqa: F811
    fake.p["gcode_state"] = zustand
    assert _tool(client, fake.key, "check_bed")["isError"] and fake.gcode == [] and fake.fotos == 0


@pytest.mark.parametrize("lage", [
    {"arm": {"holding": "printed"}}, {"arm": {"holding": "unknown"}}, {"needs_home": True}, {"hand_moved": True},
    {"paused_by": "user"}, {"error_class": "eject_failed"}, {"running": True}, {"running": True, "paused": True},
    {"_returning": True}, {"recovery": {"running": True, "arm": {"holding": "none"}, "bed": "printing"}},
    {"recovery": {"arm": {"holding": "none"}, "bed": "printing", "storing": "1-2"}}, {"recovery": {"x": 1}}])
def test_ungeklaerte_anlage_bleibt_sache_des_menschen(client, db, fake, monkeypatch, lage):      # noqa: F811
    _arm(db)
    monkeypatch.setattr(autofarm, "_assert_arm_idle_for_start", _nichts)
    for k, v in lage.items():
        monkeypatch.setitem(autofarm._farm, k, v)
    assert _tool(client, fake.key, "check_bed")["isError"] and fake.gcode == [] and fake.fotos == 0


async def _nichts(*a, **k):
    return None


@pytest.mark.parametrize("antwort, text", [(None, "antwortet nicht"), ("Printing", "fährt gerade"), ("Idle", None)])
def test_arm_muss_nachweislich_stehen(client, db, fake, monkeypatch, antwort, text):      # noqa: F811
    _arm(db)
    import httpx

    class Moon:
        def __init__(self, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False

        async def get(self, url):
            if antwort is None:
                raise httpx.ConnectError("aus")
            return httpx.Response(200, json={"result": {"status": {"idle_timeout": {"state": antwort}}}})
    monkeypatch.setattr(autofarm, "httpx", type("H", (), {"AsyncClient": Moon, "HTTPError": httpx.HTTPError}))
    r = _tool(client, fake.key, "check_bed")
    if text:
        assert r["isError"] and text in _text(r) and fake.gcode == []
    else:
        assert not r["isError"] and fake.gcode


def test_notaus_vorher_und_mitten_in_der_fahrt(client, db, fake, monkeypatch):      # noqa: F811
    notaus = {"an": True}
    monkeypatch.setattr(autofarm, "_notaus_aktiv", lambda: notaus["an"])
    assert _tool(client, fake.key, "check_bed")["isError"] and fake.gcode == []
    notaus["an"] = False
    fake.nach[3] = lambda: notaus.update(an=True)            # nach der ersten Etappe aufwärts
    r = _tool(client, fake.key, "check_bed")
    assert r["isError"] and len(fake.gcode) == 3 and fake.z[-1] == 220 and fake.fotos == 0
    assert "_bed_check" not in autofarm._farm and not autofarm._start_pending


def test_druckstart_am_display_bricht_die_fahrt_ab(client, fake):      # noqa: F811
    fake.nach[2] = lambda: fake.p.update(gcode_state="PREPARE")
    assert _tool(client, fake.key, "check_bed")["isError"] and len(fake.gcode) == 2 and fake.fotos == 0


def test_waehrend_der_pruefung_faehrt_sonst_nichts(client, db, fake):      # noqa: F811
    gesehen = []
    fake.nach[1] = lambda: gesehen.append((autofarm.motion_owner(), autofarm.motion_owner(ignore_farm=True),
                                           autofarm._start_pending))
    _check(client, fake)
    assert all(gesehen[0]) and "geprüft" in gesehen[0][0] and autofarm.motion_owner() is None


@pytest.mark.parametrize("fall", ["hoehe", "zu_hoch", "display", "gleicher name", "abgebrochen", "referenz", "home"])
def test_ohne_sichere_fahrt_nur_ein_foto_ohne_pruef_id(client, fake, fall):      # noqa: F811
    if fall == "hoehe":
        autofarm._farm["bed_print"] = _buchung(height_mm=None)
    elif fall == "zu_hoch":
        autofarm._farm["bed_print"] = _buchung(height_mm=101.0)
    elif fall == "display":
        fake.p["subtask_name"] = "vom Display"
    elif fall == "gleicher name":                    # dieselbe Datei später aus dem Slicer, jetzt höher
        fake.p["gcode_start_time"] = str(int(time.time()) - 600)
    elif fall == "abgebrochen":                      # darunter kann noch ein fremder Druck liegen
        autofarm._farm["bed_print"] = _buchung(clean=False)
        fake.p["gcode_state"] = "IDLE"
    elif fall == "referenz":
        bed_check.storage.write_json(bed_check.store_file(), {})
    else:
        fake.p["home_flag"] = 3
    r = _check(client, fake)
    info = r["structuredContent"]
    assert fake.gcode == [] and fake.fotos == 1 and not info["moved"] and not info["check_id"] and info["reason"]
    assert router._checks == {}


def test_kamera_aus(client, fake, monkeypatch):      # noqa: F811
    fake.bild = ConnectionError("rtsps://bblp:12345678@10.0.0.5/live")
    r = _tool(client, fake.key, "check_bed")
    assert r["isError"] and "12345678" not in json.dumps(r) and router._checks == {}
    fake.bild = b"<html>"
    assert _tool(client, fake.key, "check_bed")["isError"]
    fake.gcode.clear()
    monkeypatch.setattr(appsettings, "camera_disabled", lambda: True)
    assert _tool(client, fake.key, "check_bed")["isError"] and fake.gcode == []      # gar nicht erst fahren


def test_licht_aus_ist_kein_bild(client, fake, monkeypatch):      # noqa: F811
    monkeypatch.setattr(router.bambu_manager, "set_chamber_light", lambda d, on: False)
    assert "Licht" in _text(_tool(client, fake.key, "check_bed")) and fake.fotos == 0


def test_pruef_id_gilt_einmal_und_zwei_minuten(client, fake):      # noqa: F811
    cid = _check(client, fake)["structuredContent"]["check_id"]
    router._checks[cid]["until"] = router.time.monotonic() - 1
    assert "2 Minuten" in _text(_tool(client, fake.key, "confirm_bed_empty", check_id=cid, **JA))
    alt = _check(client, fake)["structuredContent"]["check_id"]
    neu = _check(client, fake)["structuredContent"]["check_id"]
    assert _tool(client, fake.key, "confirm_bed_empty", check_id=alt, **JA)["isError"]
    assert not _tool(client, fake.key, "confirm_bed_empty", check_id=neu, **JA)["isError"]
    assert _tool(client, fake.key, "confirm_bed_empty", check_id=neu, **JA)["isError"]


@pytest.mark.parametrize("nein", list(JA))
def test_im_zweifel_nicht_bestaetigt_und_id_verbraucht(client, fake, nein):      # noqa: F811
    cid = _check(client, fake)["structuredContent"]["check_id"]
    assert _tool(client, fake.key, "confirm_bed_empty", check_id=cid, **{**JA, nein: False})["isError"]
    assert _tool(client, fake.key, "confirm_bed_empty", check_id=cid, **JA)["isError"]
    assert autofarm._farm["bed"] == "printing" and bed_check.log_entries() == []


AENDERUNGEN = {
    "druckt": lambda f: f.p.update(gcode_state="RUNNING"),
    "leerlauf": lambda f: f.p.update(gcode_state="IDLE"),
    "anderer druck": lambda f: f.p.update(gcode_start_time="1766700000"),
    "fehler": lambda f: f.p.update(print_error=5),
    "achsen": lambda f: f.p.update(home_flag=0),
    "bett hin und her": lambda f: (autofarm._set_bed("empty"), autofarm._set_bed("printing")),
    "handfahrt": lambda f: (autofarm.hand_move(), autofarm._farm.update(hand_moved=False)),
}


@pytest.mark.parametrize("was", list(AENDERUNGEN))
@pytest.mark.parametrize("wann", ["vor der Bestätigung", "nach der Bestätigung"])
def test_zustandswechsel_macht_ungueltig(client, fake, was, wann):      # noqa: F811
    cid = _check(client, fake)["structuredContent"]["check_id"]
    if wann.startswith("vor"):
        AENDERUNGEN[was](fake)
        assert _tool(client, fake.key, "confirm_bed_empty", check_id=cid, **JA)["isError"]
        assert autofarm._farm["bed"] == "printing" and bed_check.log_entries() == []
    else:
        assert not _tool(client, fake.key, "confirm_bed_empty", check_id=cid, **JA)["isError"]
        assert autofarm.bed_released()
        AENDERUNGEN[was](fake)
        assert not autofarm.bed_released()


def test_freigabe_laeuft_ab_und_endet_mit_dem_recht(client, db, fake):      # noqa: F811
    cid = _check(client, fake)["structuredContent"]["check_id"]
    _tool(client, fake.key, "confirm_bed_empty", check_id=cid, **JA)
    assert autofarm.bed_released()
    _rights(client, bed="none")
    assert not autofarm.bed_released()
    assert _tool(client, fake.key, "print_now", file_id=_file(db, "b.gcode"), bed_is_empty=True)["isError"]
    _rights(client, bed="write")
    assert not autofarm.bed_released()                  # lebt nicht wieder auf
    fake.gcode.clear()
    autofarm._farm["bed_print"] = _buchung()
    cid = _check(client, fake)["structuredContent"]["check_id"]
    assert not _tool(client, fake.key, "confirm_bed_empty", check_id=cid, **JA)["isError"] and autofarm.bed_released()
    autofarm._farm["_bed_release"]["until"] = 0
    assert not autofarm.bed_released()


def test_ohne_protokoll_keine_bestaetigung(client, fake, monkeypatch):      # noqa: F811
    cid = _check(client, fake)["structuredContent"]["check_id"]

    def voll(*a, **k):
        raise OSError("voll")
    monkeypatch.setattr(bed_check, "add_log", voll)
    assert _tool(client, fake.key, "confirm_bed_empty", check_id=cid, **JA)["isError"]
    assert autofarm._farm["bed"] == "printing"


def test_neustart_vergisst_freigabe_aber_nicht_die_hoehe(client, fake):      # noqa: F811
    cid = _check(client, fake)["structuredContent"]["check_id"]
    _tool(client, fake.key, "confirm_bed_empty", check_id=cid, **JA)
    autofarm._farm.pop("_bed_release")
    autofarm._farm.update(bed_print=None, bed="empty")
    autofarm._init_recovery()
    assert autofarm._farm["bed_print"]["height_mm"] == 40.0 and autofarm._farm["bed"] == "plate"
    assert not autofarm.bed_released()


# ── Mensch: Prüfhöhe und Referenz ────────────────────────────────────────────

def test_referenz_aufnehmen(client, fake):      # noqa: F811
    fuer = "/api/bed-check/photo"
    assert client.post(fuer, json={"height_mm": 150}).status_code == 422
    r = client.post("/api/bed-check/photo", json={"height_mm": 150, "plate_is_empty": True})
    assert r.status_code == 409 and fake.gcode == []                 # laut Buchung liegt ein Druck
    autofarm._set_bed("plate")
    assert client.post("/api/bed-check/photo", json={"height_mm": 20, "plate_is_empty": True}).status_code == 400
    fake.p["home_flag"] = 0
    assert client.post("/api/bed-check/photo", json={"height_mm": 150, "plate_is_empty": True}).status_code == 409 and fake.gcode == []
    fake.p["home_flag"] = 7
    foto = client.post("/api/bed-check/photo", json={"height_mm": 150, "plate_is_empty": True}).json()
    assert fake.z[-1] == 150
    assert client.post("/api/bed-check/reference", json={"image": "bed_1_0000000000000000.jpg"}).status_code == 409
    ref = client.post("/api/bed-check/reference", json={"image": foto["image"]}).json()["reference"]
    assert ref["height_mm"] == 150 and ref["image"] == foto["image"]


def test_bild_nur_mit_eigenem_namen(client, fake):      # noqa: F811
    for name in ("bed_check.json", "..%2Fbed_check.json", "bed_1_zz.jpg"):
        assert client.get(f"/api/bed-check/image/{name}").status_code == 404


def test_nur_fuer_den_x1(client, db, fake):      # noqa: F811
    db.query(Device).filter(Device.device_type == PrinterType.BAMBU_LAB).update({"model": "p1s"})
    db.commit()
    assert "nur für Bambu" in _text(_tool(client, fake.key, "check_bed")) and fake.gcode == []


def test_frisches_bild_aus_laufender_ansicht():
    import threading
    from app.services import camera_hub
    hub = camera_hub.FrameHub(("t", "ip", "c"), None)
    hub.frame, hub.frame_id = b"alt", 5

    def neu():
        with hub.cond:
            hub.frame, hub.frame_id = b"neu", 6
            hub.cond.notify_all()
    assert hub.latest_frame() == b"alt"
    threading.Timer(0.1, neu).start()
    assert hub.latest_frame(fresh=True) == b"neu"
    hub.dead = True
    with pytest.raises(ConnectionError):
        hub.latest_frame(fresh=True)
