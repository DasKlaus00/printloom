"""Festgehaltenes Verhalten der Regale, erzeugt VOR dem Mischen verschiedener Bauarten.

Eine Anlage mit einer einzigen Bauart fährt danach Zeichen für Zeichen dasselbe und wählt
dieselben Fächer. `fixtures/regal_golden.json` deshalb nie neu erzeugen, nur weil dieser Test
rot ist: Rot heißt, dass sich eine Bewegung oder eine Fachwahl für bestehende Anlagen ändert.

Einmal bewusst geändert (v1.1.104, nur Kompakt-Regal, jede Abweichung gegen den alten Code
verglichen): Leere Platten holt der Arm von unten, Drucke dürfen mit einem freien Fach unter die
leeren Platten, und die Absenktiefe wird im untersten Fach nicht mehr auf Z 0 gekürzt.

Ein zweites Mal bewusst geändert (nur die Fachwahl der beiden Kompakt-Aufbauten): Die Zugabe über
einem neuen Druck ist mindestens Hub + 4 mm, hier 9 statt 8. Geprüft: Der alte Code mit Zugabe 9
wählt genau dieselben Fächer. Die Bewegungen sind unverändert.
"""
import copy
import hashlib
import json
import pathlib

import pytest

from app.services import ottoeject_motion as m
from app.services import rack_logic, rack_store

DATEI = pathlib.Path(__file__).parent / "fixtures" / "regal_golden.json"
HOEHEN = (0, 40, 71, 170, 235)
MAGNET = {"gripper": "magnet", "racks": 3,
          "storage": {"x_unclamp": 43, "y_engage": 342, "first_z_flat": 15, "slot_gap": 25,
                      "y_pullback_limit": 5, "rack_x_gap": 289.5}}
KOMPAKT = {**MAGNET, "compact_entry_mm": 120,
           "storage": {**MAGNET["storage"], "first_z_flat": 358, "slot_gap": -14}}
KLEMME = {"racks": 3, "storage": {"x_unclamp": 26, "y_engage": 335, "first_z_flat": 7, "slot_gap": 25,
                                  "y_pullback_limit": 5, "rack_x_gap": 312},
          "rack_x_trim": {"2": -1}, "rack_z_trim": {"3": 0.5}}
ORIGINAL = {"num_racks": 3, "slots_per_rack": 6, "slot_height_mm": 55, "magazine_slot": 7}
AUFBAUTEN = {
    "original_klemme": (KLEMME, ORIGINAL),
    "original_magnet": (MAGNET, ORIGINAL),
    "ohne_magazin": (MAGNET, {**ORIGINAL, "slots_per_rack": 7, "magazine_slot": 0}),
    "kompakt_klassisch": (KOMPAKT, {"num_racks": 3, "slots_per_rack": 23, "slot_height_mm": 16,
                                    "rack_type": "compact", "compact_clearance_mm": 8, "compact_top_open": True}),
    "kompakt_eingelernt": ({**KOMPAKT, "compact_path": {"on": True, "store_high": 13, "store_in": 8},
                            "slot_trim": {"2-5": {"y": 1, "z": 0.4}}},
                           {"num_racks": 3, "slots_per_rack": 23, "slot_height_mm": 16,
                            "rack_type": "compact", "compact_clearance_mm": 8, "compact_top_open": False}),
}


def regal(name, platten):
    cfg = AUFBAUTEN[name][1]
    d = rack_store.default_data(cfg["num_racks"], cfg["slots_per_rack"])
    rack_store.apply_config(d, dict(cfg))
    if rack_logic.is_compact(d):
        rack_store.place_empty_plates(d, {"voll": 30, "halb": 9, "leer": 0}[platten])
    elif d["magazine_slot"]:
        d["magazine_counts"] = {"voll": [4, 4, 4], "halb": [0, 2, 4], "leer": [0, 0, 0]}[platten]
    else:
        for key in {"voll": ["3-1", "3-2", "3-3", "2-6", "2-7"], "halb": ["1-3", "2-7"], "leer": []}[platten]:
            d["slots"][key]["empty_plate"] = True
    return d


def bewegungen(name):
    out = {}
    for platten in ("voll", "halb"):
        d = regal(name, platten)
        g = m.apply_rack_config(m.merge_defaults(copy.deepcopy(AUFBAUTEN[name][0])), d)
        for op in ("grab", "grab_magazine", "store", "approach"):
            if op == "grab_magazine" and not d["magazine_slot"]:
                continue
            for r in (1, 2, 3):
                texte = [m.build_op(g, op, r, s, check=False) for s in range(1, d["slots_per_rack"] + 1)]
                out[f"{platten} {op} {r}"] = {
                    "erstes": texte[0].splitlines(), "letztes": texte[-1].splitlines(),
                    "alle": hashlib.sha256("\n--\n".join(texte).encode()).hexdigest()}
            out[f"{platten} vorlage {op}"] = m.op_template(g, op).splitlines()
        voll = m.expand(copy.deepcopy(g))
        out[f"{platten} regale"] = {k: voll[k] for k in ("rack_geo", "slot_trim", "remeasure", "calibrated")}
        out[f"{platten} gcode"] = {op: m.op_uses_gcode(g, op) for op in ("grab", "grab_magazine", "store", "eject")}
    return out


def faecher(name, suche):
    """Fachwahl für jede Höhe, dann das Regal mit gemischten Höhen füllen, bis nichts mehr passt."""
    out = {}
    for platten in ("voll", "halb", "leer"):
        d = regal(name, platten)
        out[platten] = {
            "bestand": rack_logic.empty_plate_count(d), "quelle": list(rack_logic.plate_source(d)),
            "gesperrt": sorted(rack_logic.reserved_source_slots(d)),
            "passt": {str(h): rack_logic.storable(h, d) for h in HOEHEN},
            "leeres_regal": {str(h): suche(h, d) for h in HOEHEN}}
        folge = []
        for i in range(80):
            h = (40, 12, 71, 25, 170, 8, 235)[i % 7]
            ziel = suche(h, d)
            folge.append([h, ziel])
            if ziel:
                d["slots"][ziel].update(status="done", object_height_mm=h)
        out[platten]["folge"] = folge
        out[platten]["ragt_hinein"] = sorted(rack_logic.compact_covered(d)) if rack_logic.is_compact(d) else []
    return out


@pytest.fixture
def suche(monkeypatch):
    pytest.importorskip("fastapi")
    from app.routers import autofarm
    monkeypatch.setitem(autofarm._farm, "jobs", [])
    return lambda h, d: autofarm._find_slot_for_height(h, data=d)


@pytest.mark.parametrize("name", AUFBAUTEN)
def test_bewegungen_wie_vor_dem_mischen(name):
    soll = json.loads(DATEI.read_text(encoding="utf-8"))[name]["bewegungen"]
    ist = json.loads(json.dumps(bewegungen(name)))
    for key, wert in soll.items():
        assert ist[key] == wert, key
    assert ist.keys() == soll.keys()


@pytest.mark.parametrize("name", AUFBAUTEN)
def test_fachwahl_wie_vor_dem_mischen(name, suche):
    soll = json.loads(DATEI.read_text(encoding="utf-8"))[name]["faecher"]
    ist = json.loads(json.dumps(faecher(name, suche)))
    assert ist == soll


def test_ohne_abweichung_kein_neuer_schluessel():
    for name in AUFBAUTEN:
        assert "rack_overrides" not in regal(name, "voll")
