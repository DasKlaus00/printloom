"""Unabhängige Abnahme von aae47e8. Rot heißt hier: Befund, nicht kaputter Test."""
import asyncio
import copy
from datetime import datetime, timedelta, timezone

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402

from app.routers import autofarm as af, calibration as api, control, system  # noqa: E402
from app.services import (farm_settings, maintenance, nightly, ottoeject_motion as motion,  # noqa: E402
                          profiles, rack_logic, rack_store, storage)
from farm_simulator import api as http, bis, ende, farm, fertig, jobs, regal, start  # noqa: E402,F401

SPAGHETTI = {"attr": 0x0C000300, "code": 0x00030008}


# ── 1: Sicherung mit Magazin und markierte leere Platten ─────────────────────

@pytest.fixture
def regalordner(monkeypatch, tmp_path):
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))


def marken():
    return rack_logic.marked_empty_plates(rack_store.load())


def lege(aufbau):
    d = rack_store.default_data(3, 6)
    rack_store.apply_config(d, {"magazine_slot": 0})
    if aufbau == "gemischt":
        rack_store.apply_config(d, {"rack_overrides": {"3": {"rack_type": "compact", "slots_per_rack": 20}}})
    d["slots"]["1-2"]["empty_plate"] = True
    d["empty_plates_migrated"] = True
    rack_store.save(d)
    assert marken() == [(1, 2)]


def sicherung(art):
    d = rack_store.default_data(3, 6)
    if art == "gemischt":
        rack_store.apply_config(d, {"rack_overrides": {"3": {"rack_type": "compact", "slots_per_rack": 20}}})
    if art == "ohne_magazine_slot":
        for k in ("magazine_slot", "rack_type"):
            d.pop(k, None)
    if art == "text":
        d["magazine_slot"] = "7"
    if art == "nur_overrides":
        d = {"num_racks": 3, "slots_per_rack": 6, "rack_overrides": {"1": {"magazine_slot": 8}}}
    if art == "flach":
        d = {"rows": 1, "cols": 6, "slots": {}}
    return d


@pytest.mark.parametrize("heute", ["gleich", "gemischt"])
@pytest.mark.parametrize("art", ["magazin", "gemischt", "ohne_magazine_slot", "text", "nur_overrides", "flach"])
def test_sicherung_loescht_keine_marken(regalordner, heute, art):
    lege(heute)
    try:
        asyncio.run(system._import_backup({"schema": "printloom-backup/1", "rack_slots": sicherung(art)}))
    except HTTPException as e:
        assert e.status_code in (400, 409)
    assert marken() == [(1, 2)]


# ── 2: Schnelltest und Handgriffe ────────────────────────────────────────────

COMPACT = {"rack_type": "compact", "slots_per_rack": 23, "slot_height_mm": 16, "num_racks": 3}


@pytest.fixture
def arm(tmp_path, monkeypatch):
    """Echte Endpunkte und echtes _send_script; ersetzt sind nur Leitung und Gerätesuche."""
    monkeypatch.setattr(control, "GEOMETRY_PATH", str(tmp_path / "geo.json"))
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    with rack_store.edit() as d:
        rack_store.apply_config(d, COMPACT)
    storage.write_json(control.GEOMETRY_PATH, {"gripper": "magnet", "storage": {"slot_gap": -14}})
    st = {"pos": [50.0, 340.0, 362.0, 0], "sent": [], "ablehnen": False}

    async def objects(_k, _q):
        return {"toolhead": {"position": st["pos"], "homed_axes": "xyz"}, "idle_timeout": {"state": "Ready"}}

    async def feuer(_url, script, expect=None, book=None):
        if book:
            book()
        if st["ablehnen"]:
            raise HTTPException(502, "abgelehnt")
        st["sent"].append(script)
        return False

    async def frei(*a, **k):
        return None

    class Arm:
        ip_address, port, is_active = "arm.invalid", 7125, True
    monkeypatch.setattr(control, "_arm_objects", objects)
    monkeypatch.setattr(control, "_fire_moonraker_script", feuer)
    monkeypatch.setattr(control, "_assert_printer_free", frei)
    monkeypatch.setattr(control, "_klipper", lambda *a, **k: Arm())
    monkeypatch.setattr(af, "motion_owner", lambda *a, **k: None)
    monkeypatch.setattr(af, "hand_move", lambda: None)
    monkeypatch.setitem(af._farm, "arm", {"holding": "none"})
    monkeypatch.setitem(af._farm, "_hand_plate", False)
    return st


def original_regale():
    """Die alten Geräte-Makros nimmt die Steuerung nur bei gleichen Original-Regalen an."""
    storage.write_json(rack_store.SLOTS_PATH, rack_store.default_data(3, 6))


def gesperrt():
    try:
        api._assert_gripper_empty()
    except HTTPException:
        return True
    return False


def test_ablegen_vor_dem_einlege_punkt_gibt_den_schnelltest_nicht_frei(arm):
    """Einlern-Ablauf: gegriffen, dann „Ablegen“ Schritt 1 (nur davor tragen). Die Platte hängt noch."""
    async def lauf():
        await api.teach({"key": "rack", "rack": 1, "slot": 1}, None)
        g = control._load_geometry()
        assert motion.compact_entry(g) is None
        for i in range(len(motion.compact_waypoints(g, "grab", 1, 1))):
            w = motion.compact_waypoints(g, "grab", 1, 1)[i]
            await api.step({"op": "grab", "index": i, "rack": 1, "slot": 1}, None)
            arm["pos"] = [w["x"], w["y"], w["z"] if w["z"] is not None else arm["pos"][2], 0]
        assert gesperrt()
        await api.step({"op": "store", "index": 0, "rack": 1, "slot": 1}, None)
        assert gesperrt(), "Arm trägt die Platte nur vor das Regal, Sperre ist trotzdem weg"
    asyncio.run(lauf())


@pytest.mark.parametrize("script, haelt", [
    ("STORE_TO_RACK RACK=1 SLOT=2\nGRAB_FROM_RACK RACK=1 SLOT=3", True),
    ("GRAB_FROM_RACK RACK=1 SLOT=2\nSTORE_TO_RACK RACK=1 SLOT=3", False)])
def test_reihenfolge_im_eigenen_gcode(arm, script, haelt):
    original_regale()
    asyncio.run(control.send_klipper_gcode({"gcode": script}, None))
    assert gesperrt() is haelt


@pytest.mark.parametrize("op, haelt", [("grab", True), ("eject", True), ("grab_magazine", True),
                                       ("store", False), ("place", False), ("load", False)])
def test_alle_ops_ueber_ottoeject_op(arm, monkeypatch, op, haelt):
    monkeypatch.setattr(motion, "build_op", lambda *a, **k: "G90\nG1 Y10")
    monkeypatch.setitem(af._farm, "_hand_plate", not haelt)
    asyncio.run(control.run_ottoeject_op({"op": op}, None))
    assert gesperrt() is haelt


def test_abgelehnter_griff_laesst_sich_wieder_freigeben(arm):
    original_regale()
    arm["ablehnen"] = True
    with pytest.raises(HTTPException):
        asyncio.run(control.send_klipper_gcode({"gcode": "GRAB_FROM_RACK RACK=1 SLOT=1"}, None))
    assert gesperrt()                       # Klipper lehnt erst nach dem Senden ab: vorsichtig gesperrt
    asyncio.run(api.gripper_empty())
    assert not gesperrt()


def test_bestaetigung_der_farm_hebt_die_handsperre(arm, monkeypatch):
    monkeypatch.setattr(af, "_persist_state", lambda: True)
    monkeypatch.setitem(af._farm, "_hand_plate", True)
    af._set_arm("none")
    assert not gesperrt()


# ── 3: Eigene Sicherung setzt „nie eingestellt“ zurück ───────────────────────

@pytest.fixture
def ablage(monkeypatch, tmp_path):
    echt = system._backup_files()
    liste = [(str(tmp_path / f"{key}.json"), key) for _, key in echt]
    monkeypatch.setattr(system, "_backup_files", lambda: liste)
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    monkeypatch.setattr(system, "_restore_rack_config", lambda d: None)
    monkeypatch.setattr(maintenance, "PATH", str(tmp_path / "maintenance.json"))
    return {key: pfad for pfad, key in liste}


def zurueck(exact, ablage, key, wert, default_sections):
    storage.write_json(ablage[key], wert)
    body = {"schema": "printloom-backup/1", "exported_at": "x"}
    if default_sections is not None:
        body["default_sections"] = default_sections
    asyncio.run(system._import_backup(body, exact=exact))
    return storage.read_json(ablage[key], None)


@pytest.mark.parametrize("key, wert", [
    ("camera_settings", {"disabled": False}), ("dashboard_layout", {"items": ["x"]}),
    ("dashboard_layout_home", {"items": ["x"]})])
def test_abschnitte_ohne_vorgabenregel_gehen_auch_zurueck(ablage, key, wert):
    assert zurueck(True, ablage, key, wert, [key]) != wert


@pytest.mark.parametrize("key, wert", [
    ("settings", {"use_ams": False}), ("filaments", [{"id": 1}]), ("profiles", [{"name": "a"}]),
    ("nightly", {"backup_time": "05:00"})])
def test_vorgaben_nur_bei_eigener_neuer_sicherung(ablage, key, wert):
    assert zurueck(False, ablage, key, wert, [key]) == wert         # von Hand hochgeladen
    assert zurueck(True, ablage, key, wert, None) == wert           # ältere Sicherung
    assert zurueck(True, ablage, key, wert, [key]) != wert


@pytest.mark.parametrize("key, wert", [
    ("geometry", {"gripper": "magnet"}), ("rack_slots", {"num_racks": 2}), ("maintenance", {"moves": 5})])
def test_geometrie_regal_wartung_nie(ablage, key, wert):
    assert zurueck(True, ablage, key, wert, [key]) == wert


# ── 6: Kamera-Warnung ────────────────────────────────────────────────────────

def stelle_ein(action):
    storage.write_json(af.SETTINGS_PATH, {**farm_settings.DEFAULTS, "use_ams": False, "poll_interval": 1,
                                          "error_strategy": {"camera_warning": action}})


def haengt_im_druck(farm, rem=30):
    def status(d):
        if d["state"] in ("PREPARE", "RUNNING", "PAUSE"):
            d["state"] = "PAUSE" if d["state"] == "PAUSE" else "RUNNING"
            return {"gcode_state": d["state"], "mc_percent": 50, "mc_remaining_time": rem,
                    "total_layer_num": 100, "subtask_name": d["name"], "hms": [SPAGHETTI]}
    farm.status_hook = status


def test_vorstart_faehrt_nach_kamera_halt_nicht(farm, monkeypatch, tmp_path):
    """Meldung in der letzten Minute: Der ⏱-Schritt darf in der Pause nicht fahren."""
    monkeypatch.setattr(af, "HMS_PATH", str(tmp_path / "hms.json"))
    haengt_im_druck(farm, rem=1)

    async def lauf():
        async with http() as c:
            regal(farm)
            jobs(1)
            stelle_ein("pause")
            seq = storage.read_json(af.SEQ_PATH, {})
            seq["seq_next"].insert(5, {"type": "macro", "label": "Vorstart", "value": "PARK_OTTOEJECT",
                                       "seconds": 0, "prep": True})
            storage.write_json(af.SEQ_PATH, seq)
            assert (await start(c)).status_code == 200
            assert await bis(lambda: af._farm["paused"])
            assert await bis(lambda: any("Vorstart-Sequenz" in z for z in af._farm["log"]))   # er lief wirklich an
            fahrten = len(farm.fahrten)
            await asyncio.sleep(0.2)
            for _ in range(100):
                await asyncio.sleep(0.004)
            assert len(farm.fahrten) == fahrten, farm.fahrten[fahrten:]
            assert (await start(c)).status_code == 409
            ki = await c.post("/api/autofarm/pause", json={"paused": False, "by": "ai"})
            assert ki.status_code == 409
            await ende(c)
    asyncio.run(lauf())


def test_schwerer_fehler_und_kamera_in_derselben_meldung(farm, monkeypatch, tmp_path):
    monkeypatch.setattr(af, "HMS_PATH", str(tmp_path / "hms.json"))
    schwer = {"attr": 0x03000100, "code": 0x00010001}
    assert af.hms.severe_entries([schwer])

    def status(d):
        if d["state"] in ("PREPARE", "RUNNING", "PAUSE"):
            d["state"] = "PAUSE" if d["state"] == "PAUSE" else "RUNNING"
            return {"gcode_state": d["state"], "mc_percent": 50, "mc_remaining_time": 30,
                    "total_layer_num": 100, "subtask_name": d["name"], "hms": [schwer, SPAGHETTI]}
    farm.status_hook = status

    async def lauf():
        async with http() as c:
            regal(farm)
            jobs(1)
            stelle_ein("pause")
            assert (await start(c)).status_code == 200
            assert await bis(lambda: af._farm["paused"])
            await asyncio.sleep(0.1)
            assert af._farm["error_class"] == "hms"
            await ende(c)
    asyncio.run(lauf())


def test_neustart_waehrend_der_kamera_pause_weiss_von_der_pause(farm, monkeypatch, tmp_path):
    monkeypatch.setattr(af, "HMS_PATH", str(tmp_path / "hms.json"))
    haengt_im_druck(farm)

    async def lauf():
        async with http() as c:
            regal(farm)
            jobs(1)
            stelle_ein("pause")
            assert (await start(c)).status_code == 200
            assert await bis(lambda: af._farm["paused"] and farm.cmds == ["pause"])
            await asyncio.sleep(0.1)
            gemerkt = storage.read_json(af.STATE_PATH, {})
            await ende(c)
            assert gemerkt.get("paused") is True, f"gespeichert: paused={gemerkt.get('paused')}"
    asyncio.run(lauf())


# ── 7: nachgeholte Sicherung ─────────────────────────────────────────────────

@pytest.mark.parametrize("zeit", ["03:00", "22:00", "23:59"])
def test_jeden_abend_bleibt_die_eigene_sicherung(monkeypatch, tmp_path, zeit):
    monkeypatch.setattr(nightly, "BACKUP_DIR", str(tmp_path / "auto"))
    monkeypatch.setattr(nightly, "SETTINGS_PATH", str(tmp_path / "n.json"))
    monkeypatch.setattr(nightly, "STATE_PATH", str(tmp_path / "s.json"))
    monkeypatch.setattr(system, "_build_backup", lambda *a: {"schema": "x"})
    nightly.save_settings({"backup_time": zeit})
    tag = datetime(2027, 1, 5)
    utc = tag.replace(tzinfo=timezone.utc)
    for stunde in (8, 9):                       # morgens nach dem Einschalten
        asyncio.run(nightly.tick(tag.replace(hour=stunde), utc))
    asyncio.run(nightly.tick(tag.replace(hour=23, minute=59), utc))
    asyncio.run(nightly.tick((tag + timedelta(days=1)).replace(hour=8), utc))
    daten = sorted(b["date"] for b in nightly.backups())
    soll_gestern = [] if zeit == "03:00" else ["2027-01-04"]
    assert daten == sorted(soll_gestern + ["2027-01-05"] + (["2027-01-06"] if zeit == "03:00" else []))


# ── 8: Handgriff und Marken, ergänzt nach der Abnahme ────────────────────────

@pytest.mark.parametrize("bett", ["empty", "plate"])
def test_platte_am_greifer_uebersteht_neustart(monkeypatch, tmp_path, bett):
    monkeypatch.setattr(af, "STATE_PATH", str(tmp_path / "state.json"))
    for k, v in (("recovery", None), ("running", False), ("_hand_plate", False), ("hand_moved", False),
                 ("needs_home", False), ("bed", bett), ("arm", dict(af._ARM_EMPTY)), ("paused_by", None),
                 ("bed_print", None), ("plate_after", None)):
        monkeypatch.setitem(af._farm, k, v)
    af.hand_plate(["grab"])
    af._farm["_hand_plate"] = False
    af._init_recovery()
    assert gesperrt()
    af._farm["recovery"] = None
    asyncio.run(api.gripper_empty())
    af._init_recovery()
    assert not gesperrt()


@pytest.mark.parametrize("magazin, bleibt", [(7, False), (0, True), (None, True)])
def test_profil_loescht_keine_marken(regalordner, magazin, bleibt):
    lege("gleich")
    body = {"num_racks": 3, **({} if magazin is None else {"magazine_slot": magazin})}
    if bleibt:
        profiles.rack_body(body, rack_store.load())
    else:
        with pytest.raises(rack_store.RackShrinkConflict):
            profiles.rack_body(body, rack_store.load())
