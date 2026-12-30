"""Rote Meldung mit Lösung: Der genannte Wert, um die genannte Zahl geändert, MUSS die
Meldung beseitigen. Jeder Test rechnet das an der Prüfung selbst nach."""
from copy import deepcopy

import pytest

from app.services import geometry_check as gc
from app.services import geometry_fix as fix
from app.services import ottoeject_motion as motion

LIMITS = {"x": 485, "y": 407, "z": 364}
COMPACT = {"num_racks": 1, "slots_per_rack": 6, "rack_type": "compact", "slot_height_mm": 16}


def compact(z=360, path=None, limits=LIMITS, **over):
    base = {"gripper": "magnet", "holder": "compact", "machine_limits": dict(limits), "compact_entry_mm": 200,
            "compact_path": motion._clean_compact_path(path or {}),
            "storage": {"slot_gap": -14, "y_engage": 340, "first_z_flat": z},
            "printer": {"eject": {"x": 425, "y": 340, "z": 20}, "load": {"x": 425, "y": 340, "z": 20}}, **over}
    g = motion.expand(motion.apply_rack_config(motion.merge_defaults(base), COMPACT))
    for blk in g["printers"]:
        blk["door"] = None
        blk["eject"]["x"] = blk["load"]["x"] = 425
    for nr, rack in g["rack_geo"].items():
        rack["x"] = 100 + 150 * (int(nr) - 1)
    return g


def original(z=10, limits=LIMITS, gripper="magnet", **over):
    base = {"gripper": gripper, "racks": 1, "storage_slots": 6, "magazine_slot": 0, "magazine": False,
            "machine_limits": dict(limits),
            "storage": {"slot_gap": 20, "y_engage": 335, "first_z_flat": z},
            "rack_geo": {"1": {"x": 100}},
            "printers": [{"id": "printer-1", "name": "Drucker A", "eject": {"x": 425, "y": 340, "z": 20},
                          "load": {"x": 425, "y": 340, "z": 20}}], **over}
    return motion.merge_defaults(base)


def red(g):
    check = fix.with_fixes(g, gc.check_geometry(g))
    return check["errors"]


def apply(g, step):
    """Die vorgeschlagene Änderung so eintragen, wie es der Nutzer täte."""
    h, ident, new = deepcopy(g), step["id"], step["new"]
    t = step["target"]
    if ident.startswith("rack_"):
        h["rack_geo"][str(t["rack"])][{"rack_x": "x", "rack_y": "y_engage", "rack_z": "first_z"}[ident]] = new
    elif ident.startswith("slot_trim_"):
        h["slot_trim"][f"{t['rack']}-{t['slot']}"][ident[-1]] = new
    elif ident in motion.COMPACT_PATH:
        h["compact_path"][ident] = new
    elif ident == "pitch":
        h["rack_geo"][str(t["rack"])]["slot_gap"] = new - motion.SLOT_Z_EXTRA
    elif t.get("printer"):
        point, axis = ident.rsplit("_", 1)
        h["printers"] = motion.printer_list(h)
        h["printers"][0][point][axis] = new
    else:
        h[ident] = new
    return h


def proven(g, p):
    """Jeder genannte Wert behebt genau diese Meldung und schafft keine neue."""
    before = {(q["code"], q.get("axis"), q.get("op")) for q in gc.check_geometry(g)["errors"]}
    steps = [p["fix"]["first"], *p["fix"]["more"]]
    for step in steps:
        after = gc.check_geometry(apply(g, step))["errors"]
        keys = {(q["code"], q.get("axis"), q.get("op")) for q in after}
        assert (p["code"], p.get("axis"), p.get("op")) not in keys, (step, after)
        assert keys <= before, (step, keys - before)
    return steps


def pick(errors, op, axis):
    return next(p for p in errors if p.get("op") == op and p.get("axis") == axis)


def test_obere_z_grenze_kompakt_nennt_zuerst_den_ablegehub():
    """Die Platte liegt auf Z 360 (innerhalb), erst der Hub von 5 mm führt auf 365."""
    g = compact(z=360)
    p = pick(red(g), "store", "z")
    assert p["value"] == 365 and p["limit"] == 364
    steps = proven(g, p)
    first = steps[0]
    assert (first["id"], first["value"], first["new"], first["delta"]) == ("store_high", 5, 4, -1)
    assert first["target"] == {"page": "kalibrierung", "stage": "fine", "row": "store_entry",
                               "rack": 1, "slot": 1, "printer": None}
    assert p["fix"]["target"] == first["target"]
    assert [s["id"] for s in steps][1] == "rack_z"
    assert "pitch" != first["id"]


def test_fach_sperren_nur_als_hinweis():
    p = pick(red(compact(z=360)), "store", "z")
    lock = next(h for h in p["fix"]["hints"] if h["code"] == "fix_lock_slot")
    assert lock["params"] == [1, 1]


def test_regal_selbst_zu_hoch_nennt_zuerst_die_regalhoehe():
    g = compact(z=366)
    p = pick(red(g), "grab", "z")
    steps = proven(g, p)
    assert (steps[0]["id"], steps[0]["delta"]) == ("rack_z", -2)
    assert steps[0]["what"] == {"template": "Höhe von Fach 1 in Regal {0}", "params": [1]}


def test_untere_z_grenze_kompakt_beim_loesen():
    """Unterstes Fach liegt auf Z 5, Lösen 8 mm darunter."""
    g = compact(z=85)
    p = pick(red(g), "store", "z")
    assert p["code"] == "axis_below_zero" and p["value"] == -3
    first = proven(g, p)[0]
    assert (first["id"], first["value"], first["delta"]) == ("store_release", 8, -3)


def test_fein_korrektur_eines_fachs():
    g = compact(z=350, slot_trim={"1-1": {"y": 0, "z": 5}})
    g["rack_geo"]["1"]["first_z"] = 355
    p = pick(red(g), "store", "z")
    steps = proven(g, p)
    assert steps[0]["id"] == "slot_trim_z" and steps[0]["delta"] == -1


def test_original_regal_obere_grenze():
    g = original(z=72, limits={"x": 485, "y": 407, "z": 340})
    errors = red(g)
    p = next(p for p in errors if p.get("axis") == "z" and p.get("rack") == 1)
    steps = proven(g, p)
    assert steps[0]["id"] in ("rack_z", "magnet_store_z_mm", "magnet_lift_mm")
    assert steps[0]["id"] != "pitch" and steps[0]["delta"] < 0
    # Der Fachabstand steht als Abstand von Fach zu Fach da (gespeichert 20 + 30), wie auf der Seite.
    assert [s["value"] for s in steps if s["id"] == "pitch"] == [50]


def test_x_grenze_am_regal():
    g = original(rack_geo={"1": {"x": 490}})
    p = pick(red(g), "store", "x")
    steps = proven(g, p)
    assert (steps[0]["id"], steps[0]["delta"]) == ("rack_x", -5)


def test_y_grenze_am_regal():
    g = original(limits={"x": 485, "y": 330, "z": 364})
    p = pick(red(g), "grab", "y")
    steps = proven(g, p)
    assert (steps[0]["id"], steps[0]["delta"]) == ("rack_y", -5)


def test_drucker_punkt():
    g = original()
    g["printers"][0]["load"]["y"] = 410
    p = pick(red(g), "place", "y")
    steps = proven(g, p)
    assert (steps[0]["id"], steps[0]["delta"]) == ("load_y", -3)
    assert steps[0]["what"]["params"] == ["Y", "Drucker A"]
    assert steps[0]["target"] == {"page": "kalibrierung", "stage": "fine", "row": "load",
                                  "rack": None, "slot": None, "printer": "printer-1"}


def test_eigener_gcode_wird_benannt_statt_geraten():
    g = original(gcode_override={"store": "G1 X100 Z900 F600"})
    p = pick(red(g), "store", "z")
    assert p["fix"]["first"] is None and p["fix"]["more"] == []
    assert p["fix"]["note"]["code"] == "fix_own_gcode"
    assert p["fix"]["target"] == {"page": "drucker", "section": "common"}


def test_eigener_gcode_mit_platzhalter_folgt_der_regalhoehe():
    g = original(z=60, gcode_override={"store": "G1 X{rack_x} Z{slot_z+100} F600"})
    p = pick(red(g), "store", "z")
    assert proven(g, p)[0]["id"] == "rack_z"


def test_relative_bewegung_springt_zum_gcode():
    g = original()
    g["printers"][0]["gcode_override"] = {"eject": "G91\nG1 Z5"}
    p = next(p for p in red(g) if p["code"] == "relative_move_unchecked")
    assert p["fix"]["target"] == {"page": "drucker", "section": "printer-1"}


def test_regal_zu_dicht_am_endschalter():
    g = original(gripper="standard", rack_geo={"1": {"x": 20}})
    p = next(p for p in red(g) if p["code"] == "rack_too_close_to_home")
    ids = {s["id"]: s["new"] for s in [p["fix"]["first"], *p["fix"]["more"]]}
    assert ids == {"rack_x": 30, "clamp_push_mm": 20}


def test_gelbe_hinweise_bleiben_und_nichts_wird_geaendert():
    g = compact(z=360)
    before = deepcopy(g)
    check = fix.with_fixes(g, gc.check_geometry(g))
    assert g == before
    assert all("fix" not in w for w in check["warnings"])


def test_abgelehnte_fahrt_bekommt_die_loesung(monkeypatch):
    """Die Meldung nach einer Fahrtaste (routers/calibration._check_script)."""
    pytest.importorskip("fastapi")
    from fastapi import HTTPException

    from app.routers import calibration as api
    from app.services import calibration as cal

    g = compact(z=366)
    where = {"rack": 1, "slot": 1, "printer": ""}

    def rebuild(h):
        return cal.goto_script(h, "rack", **where)

    with pytest.raises(HTTPException) as e:
        api._check_script(g, rebuild(g), "approach", where, rebuild)
    p = e.value.detail["problems"][0]
    assert (p["fix"]["first"]["id"], p["fix"]["first"]["delta"]) == ("rack_z", -2)


def test_uebersicht_liefert_die_loesung():
    from app.services import calibration as cal
    data = cal.overview(compact(z=360))
    assert any(p["fix"]["first"]["id"] == "store_high" for p in data["check"]["errors"] if p["op"] == "store")


def test_zwei_regale_der_vorschlag_gilt_dem_genannten_regal():
    """Beide Regale sind zu hoch: Die Meldung nennt eines, danach kommt das andere dran."""
    g = original(z=72, racks=2, limits={"x": 485, "y": 407, "z": 340},
                 rack_geo={"1": {"x": 100}, "2": {"x": 300}})
    p = next(p for p in red(g) if p.get("axis") == "z" and p["op"] == "store")
    step = next(s for s in [p["fix"]["first"], *p["fix"]["more"]] if s["id"] == "rack_z")
    nr = step["target"]["rack"]
    assert nr == p["rack"]
    left = gc.check_geometry(apply(g, step))["errors"]
    assert all(q.get("rack") != nr for q in left if q.get("op") == "store")
