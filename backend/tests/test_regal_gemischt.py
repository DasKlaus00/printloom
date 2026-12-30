"""Original- und Kompakt-Regal in einer Anlage: Quelle der Leerplatten, Ablage, Speichern.

Testanlage (`fixtures/regal_gemischt.json`, auch vom Frontend-Test gelesen): Regal 1 Original mit
Magazin (4 Platten), an Platz 2 steht keines, Regal 3 Kompakt mit 18 leeren Platten."""
import copy
import json
import pathlib

import pytest

from app.services import calibration as cal
from app.services import geometry_check, geometry_store, start_checks, storage
from app.services import ottoeject_motion as m
from app.services import rack_logic as rl
from app.services import rack_store as rs

FIXTURE = json.loads((pathlib.Path(__file__).parent / "fixtures" / "regal_gemischt.json").read_text(encoding="utf-8"))
KOMPAKT = {"rack_type": "compact", "slots_per_rack": 23, "slot_height_mm": 16,
           "compact_clearance_mm": 8, "compact_top_open": True}


@pytest.fixture
def anlage():
    return copy.deepcopy(FIXTURE["regal"])


def lege(d, fach, hoehe):
    d["slots"][fach].update(status="done", object_height_mm=hoehe)


def setze(d, **je_regal):
    rs.apply_config(d, {"rack_overrides": {**d.get("rack_overrides", {}),
                                           **{k[1:]: v for k, v in je_regal.items()}}})


# ── Sicht je Regal ──────────────────────────────────────────────────────────

def test_jedes_regal_hat_seine_werte(anlage):
    assert [rl.slots_of(anlage, r) for r in (1, 2, 3)] == [6, 6, 23]
    assert [rl.is_compact(rl.rack_cfg(anlage, r)) for r in (1, 2, 3)] == [False, False, True]
    assert [rl.magazine_slot_of(rl.rack_cfg(anlage, r)) for r in (1, 3)] == [7, 0]
    assert [rl.content_of(anlage, r) for r in (1, 2, 3)] == ["both", "none", "empty"]
    assert rl.any_compact(anlage) and rl.is_mixed(anlage)


@pytest.mark.parametrize("frage", [rl.is_compact, rl.magazine_slot_of, rl.compact_pitch,
                                   rl.compact_clearance, rl.compact_top_open])
def test_ohne_regal_gibt_es_keine_antwort(anlage, frage):
    """Eine vergessene Stelle muss stehen bleiben, nicht die Bauart von Regal 1 annehmen."""
    with pytest.raises(ValueError):
        frage(anlage)


def test_sicht_auf_ein_regal_beantwortet_kein_anderes(anlage):
    with pytest.raises(ValueError):
        rl.rack_cfg(rl.rack_cfg(anlage, 1), 3)


# ── Leere Platten ───────────────────────────────────────────────────────────

def test_erst_kompakt_von_unten_dann_das_magazin(anlage):
    assert rl.empty_plate_count(anlage) == 22
    griffe = []
    while rl.empty_plate_count(anlage):
        r, s, magazin = rl.plate_source(anlage)
        griffe.append((r, s, magazin))
        if magazin:
            assert rl.source_is_magazine(anlage, r, s)
            anlage["magazine_counts"][r - 1] -= 1
        else:
            assert not rl.source_is_magazine(anlage, r, s)
            anlage["slots"][f"{r}-{s}"]["empty_plate"] = False
    assert griffe == [(3, s, False) for s in range(18, 0, -1)] + [(1, 7, True)] * 4
    assert rl.plate_source(anlage) == (1, 7, True)       # leer: neutral, der Bestand entscheidet


def test_platten_in_einem_regal_nur_fuer_drucke_holt_der_arm_nicht(anlage):
    setze(anlage, r3={**KOMPAKT, "content": "prints"})
    assert rl.empty_plate_count(anlage) == 4
    assert rl.plate_source(anlage) == (1, 7, True)
    assert "3-1" in rl.reserved_source_slots(anlage)     # sie liegen trotzdem dort


def test_original_regal_ohne_magazin_kommt_zuletzt(anlage):
    setze(anlage, r2={"magazine_slot": 0, "content": "both"})
    anlage["slots"]["2-4"]["empty_plate"] = True
    assert rl.empty_plate_count(anlage) == 23
    for s in range(1, 19):
        anlage["slots"][f"3-{s}"]["empty_plate"] = False
    assert rl.plate_source(anlage) == (1, 7, True)
    anlage["magazine_counts"] = [0, 0, 0]
    assert rl.plate_source(anlage) == (2, 4, False)


def test_zuruecklegen_nur_wo_leere_platten_hingehoeren(anlage):
    assert rl.free_slots_for_empty_plate(anlage) == [(3, s) for s in range(19, 24)]


# ── Ablage ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("hoehe", [0, 40, 71, 200])
def test_drucke_kommen_in_regal_1(anlage, hoehe):
    assert rl.store_slot(anlage, hoehe) == "1-1"


def test_regal_1_voll_dann_ist_schluss(anlage):
    """Nie ins fehlende Regal 2 und nie zu den leeren Platten in Regal 3."""
    for s in range(1, 7):
        assert rl.store_slot(anlage, 20) == f"1-{s}"
        lege(anlage, f"1-{s}", 20)
    assert rl.store_slot(anlage, 20) is None


def test_je_regal_gelten_die_regeln_seiner_bauart(anlage):
    setze(anlage, r1={"content": "empty"}, r3={**KOMPAKT, "content": "both"})
    assert rl.store_slot(anlage, 8) == "3-20"        # unter den leeren Platten, 19 bleibt frei
    assert rl.store_slot(anlage, 0) is None
    for s in range(1, 19):
        anlage["slots"][f"3-{s}"]["empty_plate"] = False
    assert rl.store_slot(anlage, 170) == "3-1"       # oben offen
    lege(anlage, "3-1", 170)
    assert rl.store_slot(anlage, 24) == "3-3"        # 24 + 8 = zwei Fächer zu 16 mm
    assert rl.store_slot(anlage, 24, {"3-5", "1-0"}) == "3-7"


def test_passt_ein_druck(anlage):
    assert rl.storable(271, anlage) == {"ok": True, "slots_needed": 6, "max_height_mm": 275.0}
    assert rl.storable(290, anlage)["ok"] is False
    setze(anlage, r3={**KOMPAKT, "content": "both"})
    assert rl.storable(290, anlage) == {"ok": True, "slots_needed": 19, "max_height_mm": None}
    setze(anlage, r1={"content": "empty"}, r3={**KOMPAKT, "content": "empty"})
    assert rl.storable(10, anlage)["ok"] is False and rl.store_slot(anlage, 10) is None


def test_hineinragen_gibt_es_nur_im_kompakt_regal(anlage):
    lege(anlage, "1-3", 90)
    lege(anlage, "3-22", 40)
    assert sorted(rl.compact_covered(anlage)) == ["3-20", "3-21"]


# ── Speichern und Laden ─────────────────────────────────────────────────────

@pytest.fixture
def datei(tmp_path, monkeypatch):
    p = tmp_path / "rack_slots.json"
    monkeypatch.setattr(rs, "SLOTS_PATH", str(p))
    return p


def test_rundlauf_behaelt_alle_faecher(anlage, datei):
    lege(anlage, "3-23", 12)
    rs.save(anlage)
    geladen = rs.load()
    assert geladen == anlage
    assert len(geladen["slots"]) == 6 + 6 + 23 and geladen["slots"]["3-23"]["status"] == "done"


@pytest.mark.parametrize("kaputt", ["x", [1], {"3": "x"}, {"3": {"rack_type": "turm"}},
                                    {"3": {**KOMPAKT, "slots_per_rack": "viele"}}, {"3": {"content": "alles"}}])
def test_unlesbare_abweichung_ist_eine_kaputte_datei(anlage, datei, kaputt):
    """Sonst fielen beim Laden die Fächer 3-7 bis 3-23 weg, und mit ihnen, was dort liegt."""
    anlage["rack_overrides"] = kaputt
    storage.write_json(str(datei), anlage)
    vorher = datei.read_bytes()
    with pytest.raises(storage.BrokenFile):
        rs.load()
    assert datei.read_bytes() == vorher


def test_einstellungen_speichern_laesst_die_marken_stehen(anlage):
    """Das Formular der Einstellungen schickt das Magazin-Fach bei jedem Speichern mit."""
    rs.apply_config(anlage, {"num_racks": 3, "slots_per_rack": 6, "slot_height_mm": 50, "magazine_slot": 7,
                             "slot_tolerance_mm": 12, "magazine_defaults": [4, 4, 4]})
    assert anlage == {**copy.deepcopy(FIXTURE["regal"]), "slot_tolerance_mm": 12.0}


def test_wieder_gleiche_regale_hinterlassen_keine_spur():
    vorher = rs.apply_config(rs.default_data(3, 6), {"magazine_slot": 7})
    d = copy.deepcopy(vorher)
    setze(d, r3=KOMPAKT, r2={"content": "none"})
    assert rl.is_mixed(d)
    rs.apply_config(d, {"rack_overrides": {}, "magazine_counts": [4, 4, 4]})
    assert d == vorher


def test_gleiche_werte_sind_keine_abweichung():
    d = rs.default_data(3, 6)
    setze(d, r1={"rack_type": "standard", "slots_per_rack": 6, "slot_height_mm": 50, "content": "both"})
    assert "rack_overrides" not in d


def test_andere_bauart_behaelt_alle_masse(anlage):
    """Heute zufällig gleiche Maße: Eine Änderung der gemeinsamen zieht das Regal nicht mit."""
    rs.apply_config(anlage, {"slot_height_mm": 16})
    rs.apply_config(anlage, {"slot_height_mm": 55})
    assert rl.slot_height_of(anlage, 3) == 16 and rl.slot_height_of(anlage, 1) == 55


@pytest.mark.parametrize("aenderung,faecher", [
    ({"3": {"content": "none"}}, [f"3-{s}" for s in range(1, 19)]),
    ({"3": {**KOMPAKT, "content": "none"}}, [f"3-{s}" for s in range(1, 19)]),
    ({"1": KOMPAKT, "3": {**KOMPAKT, "content": "empty"}}, ["1-2"]),
    ({}, [f"3-{s}" for s in range(1, 19)])])
def test_umbau_nur_mit_leerem_regal(anlage, aenderung, faecher):
    lege(anlage, "1-2", 30)
    with pytest.raises(rs.RackShrinkConflict) as e:
        rs.apply_config(anlage, {"rack_overrides": aenderung})
    assert e.value.slots == sorted(faecher)


def test_gemeinsame_bauart_nicht_an_den_regalen_vorbei(anlage):
    with pytest.raises(ValueError, match="je Regal"):
        rs.apply_config(anlage, {"rack_type": "compact"})
    rs.apply_config(copy.deepcopy(FIXTURE["regal"]), {"rack_type": "standard"})


def test_magazin_ueber_den_faechern_gilt_je_regal(anlage):
    with pytest.raises(ValueError, match="magazine_slot"):
        setze(anlage, r1={"magazine_slot": 4})


def test_bestand_nur_wo_ein_magazin_ist(anlage):
    rs.apply_config(anlage, {"magazine_counts": [3, 3, 3]})
    assert anlage["magazine_counts"] == [3, 0, 0]        # an Platz 2 steht kein Regal
    with pytest.raises(ValueError, match="kein Magazin"):
        rs.set_magazine_count(anlage, 3, 2)
    assert rs.set_magazine_count(anlage, 1, 2) == [2, 0, 0]


def test_einlegen_nach_reihenfolge_nur_im_kompakt_regal(anlage):
    assert rs.place_empty_plates(anlage, 20) == [f"3-{s}" for s in range(1, 21)]
    with pytest.raises(ValueError, match="Nur 23 freie"):
        rs.place_empty_plates(anlage, 24)
    setze(anlage, r3={**KOMPAKT, "content": "prints"})
    with pytest.raises(ValueError):
        rs.place_empty_plates(anlage, 1)


def test_weniger_regale_nimmt_die_abweichung_mit(anlage):
    for s in anlage["slots"].values():
        s["empty_plate"] = False
    rs.apply_config(anlage, {"num_racks": 2})
    assert list(anlage["rack_overrides"]) == ["2"]


# ── Bewegung ────────────────────────────────────────────────────────────────

def geo(regal, **rest):
    """Eingemessene Geometrie, wie sie Farm und Kalibrierung laden."""
    g = {**copy.deepcopy(FIXTURE["geometrie"]), "compact_entry_mm": 120, **rest}
    g.setdefault("calibrated", {f"rack:{r}": {"at": "x", "slot": 1} for r in (1, 3)})
    return m.expand(m.apply_rack_config(m.merge_defaults(g), regal))


def nur(anlage, r):
    """Eine Anlage, in der ALLE Regale so gebaut sind wie Regal r der gemischten."""
    d = rs.default_data(3, 6)
    rs.apply_config(d, {k: v for k, v in rl.rack_cfg(anlage, r).items()
                        if k in ("rack_type", "slots_per_rack", "slot_height_mm", "magazine_slot",
                                 "compact_clearance_mm", "compact_top_open")})
    d["magazine_counts"] = [4, 0, 0]
    return d


@pytest.mark.parametrize("path", [None, {"on": True}])
def test_jedes_regal_faehrt_wie_in_einer_anlage_seiner_bauart(anlage, path):
    g = geo(anlage, compact_path=path)
    kompakt, original = geo(nur(anlage, 3), compact_path=path), geo(nur(anlage, 1), compact_path=path)
    for s in range(1, 24):
        for op in ("grab", "store"):
            assert m.build_op(g, op, 3, s, check=False) == m.build_op(kompakt, op, 3, s, check=False)
    for s in range(1, 7):
        for op in ("grab", "store", "approach"):
            assert m.build_op(g, op, 1, s) == m.build_op(original, op, 1, s)
    assert m.build_op(g, "grab_magazine", 1, 7) == m.build_op(original, "grab_magazine", 1, 7)
    assert m.slot_position(g, 3, 23)[2] == 6 and m.slot_position(g, 1, 7)[2] == 345


@pytest.mark.parametrize("op,r,s,grund", [
    ("store", 2, 1, "kein Regal"), ("approach", 2, 1, "kein Regal"), ("grab", 4, 1, "gibt es nicht"),
    ("grab_magazine", 3, 1, "kein Magazin"), ("store", 1, 7, "Ablagefach"), ("store", 3, 24, "Ablagefach")])
def test_was_es_an_diesem_regal_nicht_gibt(anlage, op, r, s, grund):
    with pytest.raises(ValueError, match=grund):
        m.build_op(geo(anlage), op, r, s)


def test_eigener_gcode_fuehre_beide_bauarten_gleich(anlage):
    g = geo(anlage, gcode_override={"store": "G1 X{rack_x} Z{slot_z}"})
    with pytest.raises(ValueError, match="Eigener G-code"):
        m.build_op(g, "store", 1, 1)
    m.build_op(g, "grab", 3, 1)


def test_ohne_sicht_faehrt_nichts(anlage):
    g = geo(anlage)
    for frage in (m.is_compact, m.magazine_slot):
        with pytest.raises(ValueError):
            frage(g)
    assert m.op_uses_gcode(g, "grab_magazine") and m.op_uses_gcode(g, "store")


def test_umbau_eines_regals_laesst_die_anderen_stehen():
    vorher = m.expand(m.apply_rack_config(m.merge_defaults(
        {**FIXTURE["geometrie"], "slot_trim": {"1-2": {"z": 1}, "3-2": {"z": 1}},
         "calibrated": {f"rack:{r}": {"at": "x", "slot": 1, "compact": False} for r in (1, 2, 3)}}),
        rs.default_data(3, 6)))
    assert vorher["built_compact"] is False and "built_racks" not in vorher
    g = m.expand(m.apply_rack_config(vorher, copy.deepcopy(FIXTURE["regal"])))
    assert list(g["slot_trim"]) == ["1-2"] and list(g["calibrated"]) == ["rack:1"]
    assert g["remeasure"] == [2, 3]
    with pytest.raises(ValueError, match="noch nicht eingemessen"):
        m.build_op(g, "grab", 3, 1)
    m.build_op(g, "approach", 3, 1)
    m.build_op(g, "store", 1, 1)
    # gespeichert und wieder geladen: bleibt so
    assert m.expand(m.apply_rack_config(m.merge_defaults(g), copy.deepcopy(FIXTURE["regal"])))["remeasure"] == [2, 3]


def test_die_bauart_steht_nie_in_der_geometrie_datei(anlage, tmp_path):
    p = str(tmp_path / "g.json")
    geometry_store.save(geo(anlage), geometry_store.revision(geometry_store.load_raw(p)), p)
    assert "rack_cfg" not in geometry_store.load_raw(p)
    assert "rack_cfg" not in m.apply_rack_config({"rack_cfg": {"1": {}}}, rs.default_data(3, 6))


# ── Prüfung vor dem Start ───────────────────────────────────────────────────

def test_fertig_eingemessene_anlage_darf_starten(anlage):
    g = geo(anlage, compact_entry_mm=None)      # Regal 3 hat nur leere Platten: kein Einlege-Punkt nötig
    assert start_checks.rack_problems(g, anlage) == []
    calls = start_checks.calls_for({"grab", "store"}, g)
    assert calls == [("grab", 1, 7)] + [("grab", 3, s) for s in range(1, 24)] + [("store", 1, s) for s in range(1, 7)]
    assert start_checks.motion_problems(g, calls, None) == []
    assert not [p for p in geometry_check.check_geometry(g)["errors"] if p["code"].startswith("compact")]
    setze(anlage, r3={**KOMPAKT, "content": "both"})
    codes = [p["code"] for p in geometry_check.check_geometry(geo(anlage, compact_entry_mm=None))["errors"]]
    assert "compact_entry_missing" in codes


@pytest.mark.parametrize("aenderung,grund", [
    ({"gripper": "standard"}, "Magnet-Greifer"), ({"machine_limits": {}}, "Achsgrenzen"),
    ({"machine_limits": {"x": 1150, "y": 350}}, "Achsgrenzen"),
    ({"calibrated": {"rack:1": {"at": "x"}}}, "Regal 3 ist noch nicht"),
    ({"calibrated": {"rack:1": {"at": "x"}, "rack:3": {"at": "x", "compact": False}}}, "Regal 3 ist noch nicht"),
    ({"remeasure": [1]}, "Regal 1 ist noch nicht"),
    ({"rack_geo": {**FIXTURE["geometrie"]["rack_geo"], "3": {"x": 43, "first_z": 358, "slot_gap": -13}}}, "17 mm"),
    ({"rack_geo": {**FIXTURE["geometrie"]["rack_geo"], "1": {"x": 622, "first_z": 15, "slot_gap": -14}}}, "zu klein")])
def test_start_gesperrt_bis_alles_belegt_ist(anlage, aenderung, grund):
    assert any(grund in p for p in start_checks.rack_problems(geo(anlage, **aenderung), anlage))


@pytest.mark.parametrize("inhalt,grund", [("prints", "leere Platten"), ("empty", "Drucke")])
def test_start_braucht_quelle_und_ziel(anlage, inhalt, grund):
    setze(anlage, r1={"content": inhalt}, r3={**KOMPAKT, "content": inhalt})
    assert any(grund in p for p in start_checks.rack_problems(geo(anlage), anlage))


def test_lauter_gleiche_regale_nur_nach_einem_umbau():
    d = rs.default_data(3, 6)
    g = m.expand(m.apply_rack_config(m.merge_defaults({}), d))
    assert start_checks.rack_problems(g, d) == []
    assert start_checks.rack_problems({**g, "remeasure": [2]}, d) == ["Regal 2 ist noch nicht eingemessen (Kalibrierung)"]
    # Fahren Geräte-Makros die Regale, zählen unsere Werte nicht.
    assert start_checks.rack_problems({**g, "remeasure": [2]}, d, {"eject", "place"}) == []
    assert start_checks.rack_problems({**g, "remeasure": [2]}, d, {"store"})


# Unterschiedliche Original-Regale: Das Geräte-Makro kennt nur eine Bauform.
def test_auch_ohne_kompakt_regal_faehrt_eine_mischanlage_nur_eigenen_gcode():
    d = rs.default_data(2, 6)
    g = m.expand(m.apply_rack_config(m.merge_defaults({"use_gcode": {"grab": False, "store": False}}), d))
    assert not m.op_uses_gcode(g, "store") and not rl.only_gcode(d)
    rs.apply_config(d, {"rack_overrides": {"2": {"magazine_slot": 0}}})
    g = m.expand(m.apply_rack_config(m.merge_defaults({"use_gcode": {"grab": False, "store": False}}), d))
    assert rl.only_gcode(d) and not rl.any_compact(d)
    assert all(m.op_uses_gcode(g, op) for op in ("grab", "grab_magazine", "store"))
    assert start_checks.driven_ops([], g, None, lambda _v: None) == {"grab", "store"}


def test_neues_magazin_ueber_markierten_platten_verliert_sie_nicht():
    d = rs.default_data(2, 6)
    rs.apply_config(d, {"magazine_slot": 0})
    d["slots"]["1-3"]["empty_plate"] = True
    with pytest.raises(rs.RackShrinkConflict) as e:
        rs.apply_config(copy.deepcopy(d), {"rack_overrides": {"1": {"magazine_slot": 7}, "2": KOMPAKT}})
    assert "1-3" in str(e.value.args)
    d["slots"]["1-3"]["empty_plate"] = False
    rs.apply_config(d, {"rack_overrides": {"1": {"magazine_slot": 7}, "2": KOMPAKT}})


# ── Einmessen ───────────────────────────────────────────────────────────────

def test_einmessen_aendert_nur_dieses_regal(anlage):
    g = geo(anlage)
    n = cal.teach(g, "rack", {"x": 44, "y": 341, "z": 325}, rack=3, slot=3)
    assert n["rack_geo"]["1"] == g["rack_geo"]["1"] and n["rack_geo"]["3"]["first_z"] == 357
    n = cal.teach(g, "rack", {"x": 620, "y": 341, "z": 71}, rack=1, slot=2)
    assert n["rack_geo"]["3"] == g["rack_geo"]["3"] and n["rack_geo"]["1"]["first_z"] == 16


def test_werksvorgabe_zieht_nur_regale_gleicher_bauart_mit(anlage):
    y, z = cal.FACTORY
    g = geo(anlage, calibrated={}, rack_geo={"1": {"x": 622, "y_engage": y, "first_z": z, "slot_gap": 25},
                                             "3": {"x": 43, "y_engage": y, "first_z": z, "slot_gap": -14}})
    n = cal.teach(g, "rack", {"x": 43, "y": 342, "z": 358}, rack=3, slot=1)
    assert n["rack_geo"]["1"]["first_z"] == z


def test_fachabstand_gehoert_dem_regal(anlage):
    g = geo(anlage)
    n = cal.teach(g, "pitch", {"x": 43, "y": 342, "z": 358 - 22 * 16.2}, rack=3, slot=23)
    assert cal.pitch_of(n, 3) == pytest.approx(16.2) and cal.pitch_of(n, 1) == 55
    assert "pitch:3" in n["calibrated"] and cal.overview(n, 1)["pitch_calibrated"] is None
    assert cal.overview(n, 3)["pitch_calibrated"]


def test_uebersicht_zeigt_das_gewaehlte_regal(anlage):
    g = geo(anlage)
    eins, drei = cal.overview(g, 1), cal.overview(g, 3)
    assert (eins["compact"], eins["slots"], eins["magazine_slot"]) == (False, 6, 7)
    assert (drei["compact"], drei["slots"], drei["magazine_slot"]) == (True, 23, 0) and drei["path"]
    assert [r["content"] for r in drei["racks"]] == ["both", "none", "empty"]
    # Der Ablauf gilt am Kompakt-Regal, auch wenn gerade das Original-Regal gewählt ist.
    assert eins["path"]["steps"] == drei["path"]["steps"] and eins["path"]["rest"] == drei["path"]["rest"]
    assert [r["pitch"] for r in drei["racks"]][0] != drei["pitch"] == drei["racks"][2]["pitch"]


def test_an_den_leeren_platz_faehrt_die_kalibrierung_nicht(anlage):
    with pytest.raises(cal.CalibrationError):
        cal.goto_script(geo(anlage), "rack", rack=2, slot=1)
    assert "Z15" in cal.goto_script(geo(anlage), "rack", rack=1, slot=1, inside=True)


def test_arm_im_original_regal_senkt_beim_zurueckziehen_nicht_ab(anlage):
    g = geo(anlage)
    assert cal.leave_slot(g, {"x": 622, "y": 342, "z": 15}) == []
    assert cal.leave_slot(g, {"x": 43, "y": 342, "z": 358}) == ["G1 Z353 F300", "M400"]
