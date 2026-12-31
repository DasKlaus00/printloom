"""Funde der Bestandsprüfung vom 23.12.2026 zu Bewegung und Regal.

Jeder Test beschreibt eine Lage, in der der Arm falsch gefahren wäre oder ein Wert
verloren ging. Alle Geräte sind Attrappen; gesendet wird nirgendwohin.
"""
import asyncio
import json

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi import HTTPException  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.main import app  # noqa: E402
from app.models.models import Base, Device, PrinterType  # noqa: E402
from app.routers import autofarm as af  # noqa: E402
from app.routers import control, rack_manager  # noqa: E402
from app.schemas.schemas import MacroExecutionRequest  # noqa: E402
from app.services import geometry_check, printer_guard, rack_logic, rack_store, storage  # noqa: E402
from app.services import ottoeject_motion as motion  # noqa: E402

client = TestClient(app)


@pytest.fixture(autouse=True)
def umgebung(tmp_path, monkeypatch):
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    monkeypatch.setattr(control, "GEOMETRY_PATH", str(tmp_path / "geometry.json"))
    monkeypatch.setitem(af._farm, "running", False)
    monkeypatch.setitem(af._farm, "paused", False)
    monkeypatch.setitem(af._stress, "running", False)
    monkeypatch.setattr(af, "_stress_task", None)


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    session.add_all([
        Device(id=1, name="OTTOeject", device_type=PrinterType.KLIPPER,
               ip_address="127.0.0.1", port=7125),
        Device(id=2, name="Testdrucker", device_type=PrinterType.BAMBU_LAB,
               ip_address="127.0.0.1", port=8883),
    ])
    session.commit()
    yield session
    session.close()


@pytest.fixture
def gesendet(monkeypatch):
    """Alles, was an Klipper ginge."""
    scripts = []

    async def fire(url, script, expect=None, book=None):
        if book:
            book()
        scripts.append(script)
        return False

    class Antwort:
        status_code, text = 200, ""

    class Client:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json):
            scripts.append(json["script"])
            return Antwort()

    monkeypatch.setattr(control, "_fire_moonraker_script", fire)
    monkeypatch.setattr(control.httpx, "AsyncClient", Client)
    return scripts


def drucker_status(monkeypatch, state):
    monkeypatch.setattr(printer_guard, "live_state", lambda device, *a, **kw: state)


def kompakt_regal(nr=1, spr=24):
    with rack_store.edit() as data:
        rack_store.apply_config(data, {"num_racks": nr, "slots_per_rack": spr,
                                       "slot_height_mm": 16, "rack_type": "compact",
                                       "compact_clearance_mm": 8, "compact_top_open": True})


def druck_ins_fach(slot, hoehe, status="done"):
    with rack_store.edit() as data:
        data["slots"][slot]["status"] = status
        data["slots"][slot]["object_height_mm"] = hoehe


# ── B1: Speichern löscht keine Felder, die der Client nicht kennt ───────────
def _geometrie_datei(inhalt):
    storage.write_json(control.GEOMETRY_PATH, inhalt)
    return control._geometry_store.revision(control._geometry_store.load_raw(control.GEOMETRY_PATH))


def _speichern(body, rev):
    r = client.put("/api/control/ottoeject/geometry", json=body, headers={"If-Match": rev})
    assert r.status_code == 200, r.text
    with open(control.GEOMETRY_PATH, encoding="utf-8") as f:
        return json.load(f)


def test_fehlende_felder_bleiben_beim_speichern():
    rev = _geometrie_datei({"compact_entry_mm": 230, "compact_lift_mm": 7, "holder": "compact",
                            "rack_z_trim": {"1": 2}, "gripper": "magnet", "gripper_motion": "magnet"})
    neu = _speichern({"gripper": "magnet", "speed_factor": 120}, rev)
    assert neu["compact_entry_mm"] == 230 and neu["compact_lift_mm"] == 7
    assert neu["holder"] == "compact" and neu["rack_z_trim"] == {"1": 2}
    assert neu["gripper_motion"] == "magnet" and neu["speed_factor"] == 120


def test_ausdrueckliches_null_loescht():
    rev = _geometrie_datei({"compact_entry_mm": 230})
    assert _speichern({"compact_entry_mm": None}, rev)["compact_entry_mm"] is None


def test_anderer_greifer_uebernimmt_keine_alte_greif_art():
    rev = _geometrie_datei({"gripper": "magnet", "gripper_motion": "magnet"})
    neu = _speichern({"gripper": "standard"}, rev)
    assert motion.gripper_motion(neu) == "clamp"


# ── B2: das Tempo wirkt nicht in die nächste Operation ──────────────────────
def test_jede_operation_setzt_ihr_tempo():
    g = motion.merge_defaults({"speed_factors": {"eject": 300}})
    assert "M220 S300" in motion.build_op(g, "eject")
    assert "M220 S100" in motion.build_op(g, "store").splitlines()


# ── B3/B4: Geräte-Makros der Steuerung ──────────────────────────────────────
@pytest.mark.parametrize("makro", ["GRAB_FROM_SLOT_1", "STORE_TO_SLOT_6",
                                   "TEST_STORAGE_RACK_CONFIGURATION"])
def test_kompakt_regal_faehrt_keine_alten_makros(makro, db, gesendet):
    kompakt_regal()
    with pytest.raises(HTTPException) as e:
        asyncio.run(control.execute_macro(MacroExecutionRequest(macro_name=makro), db))
    assert e.value.status_code == 409 and "Original-Regale" in e.value.detail
    assert gesendet == []


def test_makro_geht_absolut_und_mit_globalem_tempo_raus(db, gesendet):
    r = asyncio.run(control.execute_macro(MacroExecutionRequest(macro_name="STORE_TO_SLOT_1"), db))
    assert r.success
    assert gesendet == ["G90\nM220 S100\nSTORE_TO_SLOT_1"]


# ── B5: keine leere Platte in einem Fach, in das ein Druck ragt ─────────────
def test_leerplatten_nicht_ueber_einem_druck():
    kompakt_regal()
    druck_ins_fach("1-6", 60)          # belegt die Fächer 2–6
    with rack_store.edit() as data:
        marked = rack_store.place_empty_plates(data, 6)
    assert not {"1-2", "1-3", "1-4", "1-5", "1-6"} & set(marked)
    assert marked == ["1-7", "1-8", "1-9", "1-10", "1-11", "1-12"]      # 1-1 liegt dicht über dem Druck


def test_leerplatte_von_hand_nicht_ueber_einem_druck():
    kompakt_regal()
    druck_ins_fach("1-6", 60)
    with pytest.raises(HTTPException) as e:
        rack_manager.update_slot("1-3", {"empty_plate": True})
    assert e.value.status_code == 400 and "1-6" in e.value.detail
    assert rack_store.load()["slots"]["1-3"]["empty_plate"] is False
    assert rack_manager.update_slot("1-7", {"empty_plate": True})["success"]


def test_unbekannte_druckhoehe_sperrt_alles_darueber():
    kompakt_regal()
    druck_ins_fach("1-6", None)
    assert set(rack_logic.compact_covered(rack_store.load())) == {f"1-{s}" for s in range(1, 6)}
    with pytest.raises(ValueError, match="unbekannt in Fach 1-6"):
        with rack_store.edit() as data:
            rack_store.place_empty_plates(data, 24)


# ── B6: zusammengeschriebener G-code wird geprüft ───────────────────────────
@pytest.mark.parametrize("zeile", ["G1 X100Y900", "G1Y900", "G1 Y+900", "G0X100Y900.5F3000"])
def test_alle_schreibweisen_ueber_der_grenze(zeile):
    g = motion.merge_defaults({"machine_limits": {"x": 485, "y": 340, "z": 365}})
    codes = [(p["code"], p.get("axis")) for p in geometry_check.check_script(zeile, g, "klipper_gcode")]
    assert ("axis_above_limit", "y") in codes


def test_zusammengeschrieben_relativ_und_ohne_null():
    assert geometry_check.script_relative("G91\nG1Z10")
    assert geometry_check.script_relative("G92X0")
    assert geometry_check.script_coords("G1 X.5") == [("x", 0.5)]


# ── B7: ein zweiter Drucker erbt nicht den G-code des ersten ────────────────
def test_globaler_override_gilt_nicht_neben_drucker_bloecken():
    g = motion.merge_defaults({
        "gcode_override": {"eject": "G1 X111 F3000"},
        "printers": [{"id": "printer-1", "gcode_override": {"eject": "G1 X111 F3000"}},
                     {"id": "printer-2", "eject": {"x": 222, "y": 319, "z": 21},
                      "gcode_override": {}}]})
    assert "X111" in motion.build_op(g, "eject", printer="printer-1")
    zweiter = motion.build_op(g, "eject", printer="printer-2")
    assert "X111" not in zweiter and "X222" in zweiter


def test_globaler_override_gilt_ohne_drucker_bloecke():
    g = motion.merge_defaults({"gcode_override": {"eject": "G1 X111 F3000"}})
    assert "X111" in motion.build_op(g, "eject")


# ── B8: kaputte Regal-Datei → nichts senden ─────────────────────────────────
def test_kaputtes_regal_sendet_nichts(db, gesendet):
    with open(rack_store.SLOTS_PATH, "w", encoding="utf-8") as f:
        f.write("{kaputt")
    for aufruf in (control.run_ottoeject_op({"op": "park"}, db),
                   control.send_klipper_gcode({"gcode": "GRAB_FROM_RACK RACK=1 SLOT=1"}, db),
                   control.execute_macro(MacroExecutionRequest(macro_name="STORE_TO_SLOT_1"), db)):
        with pytest.raises(storage.BrokenFile):
            asyncio.run(aufruf)
    assert gesendet == []


def test_gescheiterte_spiegelung_sendet_nichts(db, gesendet, monkeypatch):
    monkeypatch.setattr(control._motion, "mirror_rack_params",
                        lambda *a: (_ for _ in ()).throw(RuntimeError("kaputt")))
    with pytest.raises(RuntimeError):
        asyncio.run(control.send_klipper_gcode({"gcode": "G28"}, db))
    assert gesendet == []


# ── B9: keine Handfahrt in einen Drucker, der nicht frei ist ────────────────
def _in_den_drucker(db):
    return [control.run_ottoeject_op({"op": "eject"}, db),
            control.run_ottoeject_op({"op": "place"}, db),
            control.run_ottoeject_op({"op": "load"}, db),
            control.execute_macro(
                MacroExecutionRequest(macro_name="EJECT_FROM_BAMBULAB_X_ONE_C"), db)]


@pytest.mark.parametrize("state,wort", [("RUNNING", "belegt"), ("PAUSE", "belegt"),
                                        (None, "unbekannt")])
def test_handfahrt_bei_belegtem_oder_unbekanntem_drucker(state, wort, db, gesendet, monkeypatch):
    drucker_status(monkeypatch, state)
    for aufruf in _in_den_drucker(db):
        with pytest.raises(HTTPException) as e:
            asyncio.run(aufruf)
        assert e.value.status_code == 409 and wort in e.value.detail
    assert gesendet == []


def test_handfahrt_bei_freiem_drucker(db, gesendet, monkeypatch):
    drucker_status(monkeypatch, "FINISH")
    for aufruf in _in_den_drucker(db):
        asyncio.run(aufruf)
    assert len(gesendet) == 4


def test_notaus_waehrend_der_druckerabfrage(db, gesendet, monkeypatch):
    andere = sessionmaker(bind=db.get_bind())

    def status(device, *a, **kw):
        s = andere()
        s.query(Device).update({Device.is_active: False})
        s.commit()
        s.close()
        return "IDLE"
    monkeypatch.setattr(printer_guard, "live_state", status)
    with pytest.raises(HTTPException) as e:
        asyncio.run(control.run_ottoeject_op({"op": "eject"}, db))
    assert "Notaus" in e.value.detail and gesendet == []


def test_regal_bewegung_fragt_den_drucker_nicht(db, gesendet, monkeypatch):
    drucker_status(monkeypatch, "RUNNING")
    asyncio.run(control.run_ottoeject_op({"op": "park"}, db))
    assert len(gesendet) == 1


# ── B10: die Achsmeldung nennt den richtigen Drucker ────────────────────────
def test_achsfehler_nennt_den_zweiten_drucker():
    g = motion.merge_defaults({
        "machine_limits": {"x": 485, "y": 340, "z": 365},
        "printers": [{"id": "printer-1", "name": "Erster"},
                     {"id": "printer-2", "name": "Zweiter",
                      "eject": {"x": 900, "y": 319, "z": 21}}]})
    with pytest.raises(geometry_check.GeometryError) as e:
        motion.build_op(g, "eject", printer="printer-2")
    assert "Zweiter" in str(e.value) and "Erster" not in str(e.value)


# ── F6: Bestand EINES Magazins setzen ───────────────────────────────────────
def test_ein_magazin_setzen_laesst_die_anderen():
    with rack_store.edit() as data:
        data["magazine_counts"] = [4, 4, 4]
    with rack_store.edit() as data:          # die Farm entnimmt aus Regal 1
        data["magazine_counts"][0] = 3
    r = client.put("/api/rack-manager/magazine/2", json={"count": 1})
    assert r.status_code == 200
    assert r.json() == {"success": True, "rack": 2, "magazine_counts": [3, 1, 4],
                        "magazine_count": 8}
    assert rack_store.load()["magazine_counts"] == [3, 1, 4]


def test_ein_magazin_setzen_prueft_die_eingaben():
    for body in ({}, {"count": None}, {"count": "viel"}, {"count": True}):
        assert client.put("/api/rack-manager/magazine/1", json=body).status_code == 400
    for rack in (0, 4):
        assert client.put(f"/api/rack-manager/magazine/{rack}", json={"count": 1}).status_code == 400
    # Außerhalb der Grenzen wird geklemmt wie bei PUT /config.
    assert client.put("/api/rack-manager/magazine/1", json={"count": -3}).json()["magazine_counts"][0] == 0
    assert client.put("/api/rack-manager/magazine/1", json={"count": 999}).json()["magazine_counts"][0] == 200
