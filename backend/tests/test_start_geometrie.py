"""Farmstart prüft, was die Farm wirklich fahren wird.

- B2: Fehler in der Geometrie einer gefahrenen Operation (auch nur ein einzelnes Fach)
  verhindern den Start; Fehler in ungenutzten Operationen nicht.
- A1: „Tür schließen“ und später „Auswerfen“ ohne „Tür öffnen“ dazwischen.
"""
import asyncio

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402

from app.routers import autofarm as af  # noqa: E402
from app.services import ottoeject_motion as motion  # noqa: E402
from app.services import rack_store, start_checks, storage  # noqa: E402

WEIT = {"x": 5000, "y": 1000, "z": 2000}


def _schritt(typ, value="", **extra):
    return {"id": 1, "type": typ, "label": value or typ, "value": value, "seconds": 0, **extra}


def _op(value, **extra):
    return _schritt("app_op", value, **extra)


def _macro(value, **extra):
    return _schritt("macro", value, **extra)


# Form der mitgelieferten Sequenz (frontend/src/services/sequenceData.js)
NEU = [_op("open_door"), _op("grab_magazine"), _op("move_to_printer")]
ZYKLUS = [_op("open_door"), _op("grab_magazine"), _op("place"), _op("close_door", parallel=True),
          _schritt("send_file"), _schritt("wait_print"), _op("open_door"), _op("eject"), _op("store")]
OHNE_OEFFNEN = [s for i, s in enumerate(ZYKLUS) if i != 6]


@pytest.fixture
def anlage(tmp_path, monkeypatch):
    """Echte Dateien in einem Temp-Ordner; nur die Geräte-Abfragen sind ersetzt."""
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    monkeypatch.setattr(af, "GEOMETRY_PATH", str(tmp_path / "geometry.json"))
    monkeypatch.setattr(af, "SEQ_PATH", str(tmp_path / "seq.json"))
    monkeypatch.setattr(af, "SETTINGS_PATH", str(tmp_path / "settings.json"))
    data = rack_store.default_data(2, 6)
    data.update({"magazine_slot": 7, "magazine_counts": [4, 4]})
    rack_store.save(data)

    async def nichts(*a, **kw):
        return None
    for name in ("_assert_released", "_assert_moon_ready", "_assert_bed_width_known"):
        monkeypatch.setattr(af, name, lambda *a, **kw: None)
    for name in ("_assert_arm_idle_for_start", "_assert_printer_idle_for_start",
                 "_run_farm", "_run_stress_test"):
        monkeypatch.setattr(af, name, nichts)
    for key, val in {"running": False, "paused": False, "stopping": False, "bed": "empty",
                     "jobs": [], "log": [], "log_en": [], "geometry": None, "recovery": None,
                     "bambu_id": None, "_queue_broken": None,
                     "arm": {"holding": "none", "from": "", "job_id": None}}.items():
        monkeypatch.setitem(af._farm, key, val)
    monkeypatch.setitem(af._stress, "running", False)
    monkeypatch.setattr(af, "_stress_task", None)

    def speichere(geom=None, neu=NEU, zyklus=ZYKLUS):
        storage.write_json(af.GEOMETRY_PATH, {"machine_limits": WEIT, **(geom or {})})
        storage.write_json(af.SEQ_PATH, {"schema_version": af.SEQ_SCHEMA_VERSION,
                                         "seq_new": neu, "seq_next": zyklus})
    speichere()
    return speichere


def _start():
    return asyncio.run(af.start_farm(af.StartRequest(bambu_id=2)))


def _abgelehnt():
    with pytest.raises(HTTPException) as e:
        _start()
    assert e.value.status_code == 400
    return e.value.detail


def _z_grenze_unter_dem_obersten_fach():
    g = af._load_farm_geometry()
    oben = motion.slot_position(g, 1, 6)[2]
    return {**WEIT, "z": oben - 1}


def test_gute_geometrie_startet(anlage):
    assert _start()["success"]


def test_ein_unerreichbares_fach_verhindert_den_start(anlage):
    anlage(geom={"machine_limits": _z_grenze_unter_dem_obersten_fach()})
    text = _abgelehnt()
    assert "Fach" in text and "Achsgrenze" in text


def test_fehler_ohne_printloom_bewegung_sperrt_nicht(anlage):
    """Geräte-Macros: Die Tür-Vorlage mit Werten außerhalb der Achse fährt niemand."""
    zyklus = [_macro("OPEN_DOOR_BAMBU_X_ONE_C"), _macro("GRAB_FROM_RACK RACK={stack_rack}"),
              _schritt("send_file"), _schritt("wait_print"), _macro("EJECT_FROM_BAMBU_X_ONE_C")]
    anlage(geom={"machine_limits": {"x": 1, "y": 1, "z": 1}}, neu=[], zyklus=zyklus)
    assert _start()["success"]


def test_macro_mit_use_gcode_wird_geprueft(anlage):
    zyklus = [_macro("GRAB_FROM_RACK RACK={stack_rack}"), _schritt("send_file"), _schritt("wait_print"),
              _macro("EJECT_FROM_BAMBU_X_ONE_C")]
    anlage(geom={"use_gcode": {"eject": True}, "machine_limits": {**WEIT, "x": 5}}, neu=[], zyklus=zyklus)
    assert "Auswerfen" in _abgelehnt()


def test_unbenutzte_operation_sperrt_nicht(anlage):
    anlage(geom={"gcode_override": {"open_door": "G1 X99999"}},
           neu=[], zyklus=[_schritt("send_file"), _schritt("wait_print"), _op("eject"), _op("store")])
    assert _start()["success"]


def test_nur_der_drucker_dieses_starts_zaehlt(anlage):
    block = {"eject": {"x": 1000, "y": 300, "z": 20}, "load": {"x": 1000, "y": 300, "z": 20}}
    drucker = [{**block, "id": "p1", "device_id": 2},
               {**block, "id": "p2", "device_id": 3, "eject": {"x": 99999, "y": 300, "z": 20}}]
    anlage(geom={"printers": drucker})
    assert _start()["success"]


def test_kompakt_regal_prueft_greifen_und_ablegen_auch_bei_macros(anlage):
    data = rack_store.load()
    rack_store.apply_config(data, {"rack_type": "compact", "num_racks": 1, "slots_per_rack": 6,
                                   "slot_height_mm": 16})
    rack_store.save(data)
    zyklus = [_macro("GRAB_FROM_RACK RACK={stack_rack}"), _schritt("send_file"), _schritt("wait_print")]
    anlage(geom={"gripper": "magnet", "compact_entry_mm": 300, "storage": {"slot_gap": -14},
                 "machine_limits": {**WEIT, "z": 1}},
           neu=[], zyklus=zyklus)
    assert "Achsgrenze" in _abgelehnt()


def test_nicht_erzeugbare_bewegung_ist_nicht_in_ordnung(anlage, monkeypatch):
    def kaputt(*a, **kw):
        raise KeyError("x")
    monkeypatch.setattr(motion, "eject_from_printer", kaputt)
    assert "Auswerfen" in _abgelehnt() or "eject" in _abgelehnt()


def test_stresstest_prueft_vor_dem_ersten_zug(anlage):
    anlage(geom={"machine_limits": {**WEIT, "z": 1}})
    with pytest.raises(HTTPException) as e:
        asyncio.run(af.start_stress_test())
    assert e.value.status_code == 400 and af._stress["running"] is False


# ── A1: Tür zu beim Auswerfen ────────────────────────────────────────────────

def test_eingebauter_auswurf_hinter_geschlossener_tuer_wird_abgelehnt(anlage):
    anlage(zyklus=OHNE_OEFFNEN)
    assert "Tür öffnen" in _abgelehnt()


@pytest.mark.parametrize("zyklus", [
    [*OHNE_OEFFNEN[:6], _op("open_door", disabled=True), *OHNE_OEFFNEN[6:]],
    # ⏱ wirkt an Tür-Schritten nicht; die Liste gilt, auch in einer ∥-Gruppe
    [*OHNE_OEFFNEN[:6], _op("eject", prep=True), _op("open_door", parallel=True), _op("store")],
])
def test_deaktiviert_oder_zu_spaet_zaehlt_nicht(anlage, zyklus):
    anlage(zyklus=zyklus)
    assert "Tür öffnen" in _abgelehnt()


def test_oeffnen_in_paralleler_gruppe_vor_dem_auswurf_reicht(anlage):
    anlage(zyklus=[*OHNE_OEFFNEN[:6], _macro("PARK_OTTOEJECT"), _op("open_door", parallel=True),
                   _op("eject"), _op("store")])
    assert _start()["success"]


@pytest.mark.parametrize("eject, geom", [
    (_macro("EJECT_FROM_BAMBU_X_ONE_C"), {}),
    (_op("eject"), {"gcode_override": {"eject": "G1 X10 Y10 Z10"}}),
])
def test_auswurf_der_vielleicht_selbst_oeffnet_nur_warnung(anlage, eject, geom):
    anlage(geom=geom, zyklus=[*OHNE_OEFFNEN[:6], eject, _op("store")])
    assert _start()["success"]
    assert any("Tür" in zeile for zeile in af._farm["log"])


def test_ohne_tuer_kein_hinweis(anlage):
    offen = {"id": "p1", "device_id": 2, "enclosed": False,
             "eject": {"x": 1000, "y": 300, "z": 20}, "load": {"x": 1000, "y": 300, "z": 20}}
    anlage(geom={"printers": [offen]}, zyklus=OHNE_OEFFNEN)
    assert _start()["success"]
    assert not any("Tür" in zeile for zeile in af._farm["log"])


def test_nachgeladene_sequenz_mit_geschlossener_tuer_wird_nicht_uebernommen(anlage):
    anlage(zyklus=OHNE_OEFFNEN)
    af._farm["bambu_id"] = 2
    before = storage.read_json(af.SEQ_PATH, None)
    assert af._read_sequences() is None
    assert storage.read_json(af.SEQ_PATH, None) == before      # nie still ändern


# ── Bett referenzieren, solange der Druck darauf steht (30.12.2026) ─────────
G28 = _schritt("gcode", "G28")


def _mit(schritt, vor="eject"):
    i = max(n for n, s in enumerate(ZYKLUS) if s["value"] == vor)
    return [*ZYKLUS[:i], schritt, *ZYKLUS[i:]]


@pytest.mark.parametrize("schritt", [G28, _schritt("send_homing_file"), _schritt("gcode", "M400\nG28 Z")])
def test_kein_start_wenn_das_bett_unter_dem_druck_referenziert(anlage, schritt):
    anlage(zyklus=_mit(schritt))
    with pytest.raises(HTTPException) as e:
        _start()
    assert e.value.status_code == 400
    assert "Schritt 8 (" in e.value.detail and "G28" in e.value.detail


@pytest.mark.parametrize("zyklus", [
    _mit(G28, vor="store"), [G28, *ZYKLUS], _mit({**G28, "disabled": True}), _mit(_schritt("gcode", "G28 X Y")),
    # Unbekanntes Macro könnte ausgeworfen haben: nicht auf Verdacht aussperren
    [_schritt("wait_print"), _macro("MEIN_AUSWURF"), G28]])
def test_andere_bettfahrten_sperren_den_start_nicht(zyklus):
    assert start_checks.bed_homed_under_print(zyklus, af._macro_kind) is None


def test_im_lauf_geaenderte_sequenz_mit_g28_wird_nicht_uebernommen(anlage, monkeypatch):
    monkeypatch.setitem(af._farm, "_seq_homing_logged", False)
    assert af._read_sequences()["seq_next"] == ZYKLUS
    anlage(zyklus=_mit(G28))
    assert af._read_sequences() is None
    assert af._read_sequences() is None
    assert sum("referenziert das Druckbett" in str(z) for z in af._farm["log"]) == 1
