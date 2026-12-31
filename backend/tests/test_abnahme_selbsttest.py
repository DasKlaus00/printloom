"""Unabhängige Abnahme von 6caba1b. Rot heißt hier: Befund, nicht kaputter Test."""
import asyncio

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402

from app.routers import autofarm as af, calibration as api, control, system  # noqa: E402
from app.services import profiles, rack_logic, rack_store, storage  # noqa: E402

COMPACT = {"rack_type": "compact", "slots_per_rack": 23, "slot_height_mm": 16, "num_racks": 3}


@pytest.fixture(autouse=True)
def stand(tmp_path, monkeypatch):
    monkeypatch.setattr(af, "STATE_PATH", str(tmp_path / "state.json"))
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    for k, v in (("recovery", None), ("running", False), ("paused", False), ("paused_by", None),
                 ("arm", dict(af._ARM_EMPTY)), ("bed", "empty"), ("bed_print", None),
                 ("plate_after", None), ("needs_home", False), ("hand_moved", False),
                 ("_hand_plate", False), ("_storing", None), ("_rack_todo", None),
                 ("error_class", None), ("log", []), ("log_en", [])):
        monkeypatch.setitem(af._farm, k, v)
    return tmp_path


def gesperrt():
    try:
        api._assert_gripper_empty()
    except HTTPException:
        return True
    return False


@pytest.fixture
def leitung(tmp_path, monkeypatch):
    """Echtes _send_script; ersetzt sind nur Leitung und Gerätesuche."""
    monkeypatch.setattr(control, "GEOMETRY_PATH", str(tmp_path / "geo.json"))
    with rack_store.edit() as d:
        rack_store.apply_config(d, COMPACT)
    st = {"laeuft_noch": False}

    async def feuer(_url, _script, expect=None, book=None):
        if book:
            book()
        return st["laeuft_noch"]

    class Arm:
        ip_address, port, is_active = "arm.invalid", 7125, True
    monkeypatch.setattr(control, "_fire_moonraker_script", feuer)
    monkeypatch.setattr(control, "_klipper", lambda *a, **k: Arm())
    monkeypatch.setattr(af, "motion_owner", lambda *a, **k: None)
    monkeypatch.setattr(af, "hand_move", lambda: None)
    return st


def neustart():
    af._farm.update(recovery=None, _hand_plate=False, arm=dict(af._ARM_EMPTY), bed="empty",
                    needs_home=False, _storing=None)
    af._init_recovery()


# ── 1: Handgriff und Schnelltest ─────────────────────────────────────────────

def test_handgriff_bei_offenem_hinweis_uebersteht_den_neustart(leitung):
    """Lauf im Druck unterbrochen (Platte im Drucker, Greifer leer). Vor dem Quittieren wird
    von Hand eine Platte gegriffen, dann startet die App neu."""
    storage.write_json(af.STATE_PATH, {"running": True, "arm": dict(af._ARM_EMPTY), "bed": "printing"})
    neustart()
    assert af._farm["recovery"]
    asyncio.run(control._send_script(None, "GRAB_FROM_RACK RACK=1 SLOT=1"))
    assert gesperrt()
    neustart()
    assert gesperrt(), "Vermerk wurde bei offenem Hinweis nie gespeichert"


def test_ablegen_das_noch_faehrt_hebt_die_sperre_nicht_auf(leitung):
    """Moonraker antwortet nach 10 s nicht: Die Fahrt läuft noch und kann noch scheitern."""
    asyncio.run(control._send_script(None, "G1 Y10", "grab"))
    leitung["laeuft_noch"] = True
    asyncio.run(control._send_script(None, "G1 Y10", "store"))
    assert gesperrt(), "Sperre weg, obwohl das Ablegen noch nicht fertig ist"


# ── 2: Reserviertes Fach nach einem Absturz ──────────────────────────────────

def regal(**faecher):
    d = rack_store.default_data(1, 6)
    for key, status in faecher.items():
        d["slots"][key.replace("f", "1-")].update(status=status, object_height_mm=20)
    rack_store.save(d)


def status(fach):
    return rack_store.load()["slots"][fach]["status"]


def quittieren():
    return asyncio.run(af.dismiss_recovery({"arm_cleared": True, "bed_cleared": True}))


def test_offene_buchung_wird_vor_dem_freigeben_geschrieben():
    regal(f1="printing", f2="printing")
    af._farm["recovery"] = {"running": True}
    af._farm["_rack_todo"] = [lambda: rack_store.update_slot("1-1", "done", object_height_mm=20)]
    assert quittieren()["freed_slots"] == ["1-2"]
    assert status("1-1") == "done"


def test_solange_die_buchung_nicht_schreibbar_ist_wird_nichts_frei():
    regal(f1="printing")
    af._farm["recovery"] = {"running": True}

    def voll():
        raise OSError("Datenträger voll")
    af._farm["_rack_todo"] = [voll]
    assert quittieren()["freed_slots"] == []
    assert status("1-1") == "printing"


def test_einlagern_ohne_gelungene_sperre_wird_nicht_frei(monkeypatch):
    """Beim Start war die Regal-Datei kurz unlesbar (Sperre gescheitert), danach wieder lesbar."""
    regal(f1="printing")
    storage.write_json(af.STATE_PATH, {"running": True, "arm": dict(af._ARM_EMPTY),
                                       "bed": "empty", "storing": "1-1"})
    neustart()
    echt = rack_store.load

    def kaputt():
        raise storage.BrokenFile(rack_store.SLOTS_PATH, "gerade gesperrt")
    monkeypatch.setattr(rack_store, "load", kaputt)
    af._lock_interrupted_store()
    monkeypatch.setattr(rack_store, "load", echt)
    assert status("1-1") == "printing"
    quittieren()
    assert status("1-1") != "free", "Platte liegt vielleicht im Fach, Fach gilt als frei"


def test_von_hand_eingelagerter_druck_bleibt_sichtbar(leitung):
    """Absturz mit fertigem Druck am Greifer. Ein Mensch legt ihn mit „Ablegen“ aus der
    Steuerung ins reservierte Fach und bestätigt dann: Greifer und Drucker sind leer."""
    with rack_store.edit() as d:
        d["slots"]["1-2"].update(status="printing", object_height_mm=20)
    storage.write_json(af.STATE_PATH, {"running": True, "bed": "empty",
                                       "arm": {"holding": "printed", "from": "1-9", "job_id": 1}})
    neustart()
    asyncio.run(control._send_script(None, "STORE_TO_RACK RACK=1 SLOT=2"))
    quittieren()
    assert status("1-2") != "free", "Im Fach liegt ein fertiger Druck"


# ── 3: Profil und Sicherung gegen markierte leere Platten ────────────────────

def marken_legen():
    d = rack_store.default_data(3, 6)
    rack_store.apply_config(d, {"magazine_slot": 0})
    d["slots"]["1-2"]["empty_plate"] = True
    d["empty_plates_migrated"] = True
    rack_store.save(d)


def test_gemischte_sicherung_mit_magazin_loescht_keine_marken():
    marken_legen()
    quelle = rack_store.default_data(3, 6)
    rack_store.apply_config(quelle, {"magazine_slot": 7, "rack_overrides": {
        "3": {"rack_type": "compact", "slots_per_rack": 20}}})
    try:
        asyncio.run(system._import_backup({"schema": "printloom-backup/1", "rack_slots": quelle}))
    except HTTPException as e:
        assert e.status_code in (400, 409)
    assert rack_logic.marked_empty_plates(rack_store.load()) == [(1, 2)]


def test_unschaedliches_profil_geht_durch():
    marken_legen()
    assert profiles._apply_rack_config({"num_racks": 3, "slots_per_rack": 6, "magazine_slot": 0}) is True
    assert rack_logic.marked_empty_plates(rack_store.load()) == [(1, 2)]


# ── 4: Kamera-Schalter und Dashboard ─────────────────────────────────────────

@pytest.mark.parametrize("key, vorgabe", [("camera_settings", {"disabled": True}),
                                          ("dashboard_layout", {}), ("dashboard_layout_home", {})])
def test_kaputte_ansichtsdatei_laesst_sich_zuruecksetzen(stand, monkeypatch, key, vorgabe):
    pfad = stand / f"{key}.json"
    pfad.write_text("{kaputt", encoding="utf-8")
    monkeypatch.setattr(system, "_data_files", lambda: [(str(pfad), key)])
    monkeypatch.setattr(af, "ensure_idle", lambda *_: None)
    asyncio.run(system.reset_data_file(key))
    assert storage.read_json(str(pfad), None) == vorgabe
