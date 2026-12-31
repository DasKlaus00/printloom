"""Kalibrierung (v1.1.102): Was der Nutzer einmisst, muss die Farm danach auch fahren.

Geprüft wird deshalb immer am Ende der Kette, am G-code von build_op, nicht nur am
gespeicherten Feld. Der Anlass (Rückmeldung vom 29.12.2026): „Werte kommen nicht an, Arm fährt
falsch an, Reihenfolge unklar.“"""
import asyncio
import functools
import re

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402

from app.routers import autofarm, calibration as api, control  # noqa: E402
from app.services import calibration as cal  # noqa: E402
from app.services import geometry_check, rack_store, storage  # noqa: E402
from app.services import ottoeject_motion as motion  # noqa: E402

def run(fn):
    @functools.wraps(fn)
    def inner(*a, **k):
        return asyncio.run(fn(*a, **k))
    return inner


COMPACT = {"num_racks": 3, "slots_per_rack": 23, "rack_type": "compact", "slot_height_mm": 16}


def geo(rack=None, **over):
    base = {"gripper": "magnet", "holder": "compact",
            "storage": {"slot_gap": -14, "y_engage": 335, "first_z_flat": 7}, **over}
    return motion.expand(motion.apply_rack_config(motion.merge_defaults(base), rack or COMPACT))


def taught():
    """Regal 1 am obersten Fach eingemessen: Platte liegt auf Z 362, Fach 23 auf Z 10."""
    return cal.teach(geo(), "rack", {"x": 50, "y": 340, "z": 362}, rack=1, slot=1)


def moves(script):
    return [ln for ln in script.splitlines() if ln.startswith("G1")]


def coords(line):
    return {a.lower(): float(v) for a, v in re.findall(r"([XYZ])(-?[\d.]+)", line)}


# ── Der Ablauf, wie er am echten Regal gefahren wurde (Platte liegt auf Z 10) ────────
def test_nehmen_wie_beschrieben():
    g = taught()
    zs = [coords(m) for m in moves(motion.build_op(g, "grab", rack=1, slot=23, check=False))]
    assert [c for c in zs if "z" in c] == [{"z": 5}, {"z": 10}]     # Z5 hinein, Z10 heben
    assert zs[-1] == {"y": 25}                                       # nur zurück, keine Höhe


def test_ablegen_wie_beschrieben():
    g = cal.teach(taught(), "store_entry", {"x": 50, "y": 140, "z": 15}, rack=1, slot=23)
    m = [coords(x) for x in moves(motion.build_op(g, "store", rack=1, slot=23, check=False))]
    assert m == [{"x": 50, "y": 25, "z": 15}, {"y": 140}, {"z": 10}, {"y": 338}, {"z": 2}, {"y": 298}]


def test_ablauf_faehrt_nie_schraeg_im_fach():
    g = cal.teach(taught(), "store_entry", {"x": 50, "y": 140, "z": 15}, rack=1, slot=23)
    for op in ("grab", "store"):
        for m in moves(motion.build_op(g, op, rack=1, slot=5, check=False))[1:]:
            assert len(coords(m)) == 1, m


def test_fuer_alle_regale_und_faecher():
    g = cal.teach(taught(), "store_entry", {"x": 50, "y": 140, "z": 15}, rack=1, slot=23)
    g = cal.teach(g, "store_level", {"x": 50, "y": 140, "z": 11}, rack=1, slot=23)
    g = cal.teach(g, "rack", {"x": 300, "y": 338, "z": 360}, rack=2, slot=1)
    assert cal.target(g, "store_release", 2, 4)["z"] == 360 - 3 * 16 - 8
    g["compact_entry_mm"] = 200
    assert cal.target(g, "store_level", 2, 4) == {"x": 300, "y": 138, "z": 360 - 48 + 1}


# ── Übernehmen: gefahren wird genau die Armposition ─────────────────────────
@pytest.mark.parametrize("slot", [1, 9, 23])
@pytest.mark.parametrize("extra", [{}, {"rack_z_trim": {"1": 1.5}}, {"slot_trim": {"1-9": {"y": 1, "z": 0.4}}}])
def test_regal_an_beliebigem_fach(slot, extra):
    pos = {"x": 51.5, "y": 339, "z": 200.5}
    g = cal.teach(geo(**extra), "rack", pos, rack=1, slot=slot)
    assert cal.target(g, "rack", 1, slot) == pos


def test_original_regal_an_beliebigem_fach():
    std = {"num_racks": 2, "slots_per_rack": 6, "rack_type": "standard", "magazine_slot": 7}
    g = motion.expand(motion.apply_rack_config(motion.merge_defaults({}), std))
    vorher = motion.build_op(g, "grab", rack=2, slot=3)
    pos = {"x": 60, "y": 330, "z": 120}
    g = cal.teach(g, "rack", pos, rack=1, slot=3)
    assert cal.target(g, "rack", 1, 3) == pos
    assert cal.target(g, "rack", 1, 1)["z"] == 120 - 2 * 55     # Fach 1 liegt unten
    assert g["compact_path"] is None                            # Kompakt-Ablauf bleibt weg
    assert motion.build_op(g, "grab", rack=2, slot=3) != vorher  # uneingemessen: zieht mit


def test_andere_regale_nur_solange_uneingemessen():
    g = taught()
    assert cal.target(g, "rack", 3, 1)["z"] == 362
    g = cal.teach(g, "rack", {"x": 550, "y": 338, "z": 360}, rack=3, slot=1)
    g = cal.teach(g, "rack", {"x": 50, "y": 341, "z": 355}, rack=1, slot=1)
    assert cal.target(g, "rack", 3, 1) == {"x": 550, "y": 338, "z": 360}
    assert cal.target(g, "rack", 2, 1)["z"] == 362        # einmal von der Vorgabe geholt, dann fest


def test_eigene_werte_ohne_marke_bleiben():
    """Anlage aus v1.1.101: eingemessen, aber ohne Marken. Nichts davon überschreiben."""
    g = geo(rack_geo={"1": {"x": 50, "first_z": 360, "y_engage": 340},
                      "2": {"x": 300, "first_z": 357, "y_engage": 339}}, compact_entry_mm=180)
    n = cal.teach(g, "rack", {"x": 51, "y": 340, "z": 361}, rack=1, slot=1)
    assert cal.target(n, "rack", 2, 1) == {"x": 300, "y": 339, "z": 357}
    assert motion.compact_path(n) is None, "wer eingemessen hatte, bleibt auf Klassisch"


def test_falsches_regal_faellt_auf():
    with pytest.raises(cal.CalibrationError, match="steht schon Regal 1"):
        cal.teach(taught(), "rack", {"x": 52, "y": 340, "z": 362}, rack=2, slot=1)


def test_fachabstand_haelt_das_gemessene_fach_fest():
    g = cal.teach(geo(), "rack", {"x": 50, "y": 340, "z": 200}, rack=1, slot=11)
    g = cal.teach(g, "pitch", {"x": 50, "y": 340, "z": 200 - 12 * 15.9}, rack=1, slot=23)
    assert cal.pitch_of(g) == 15.9
    assert cal.target(g, "rack", 1, 11)["z"] == 200
    assert cal.target(g, "rack", 1, 23)["z"] == pytest.approx(9.2)
    with pytest.raises(cal.CalibrationError):
        cal.teach(g, "pitch", {"x": 50, "y": 340, "z": 200}, rack=1, slot=11)
    with pytest.raises(cal.CalibrationError):
        cal.teach(g, "pitch", {"x": 50, "y": 340, "z": 199}, rack=1, slot=23)


def test_einzelnes_fach():
    g = cal.teach(taught(), "slot", {"x": 50, "y": 340.5, "z": 346.4}, rack=1, slot=2)
    assert g["slot_trim"] == {"1-2": {"y": 0.5, "z": 0.4}}
    assert cal.target(g, "rack", 1, 3)["z"] == 330            # Nachbarfach unverändert
    with pytest.raises(cal.CalibrationError):
        cal.teach(g, "slot", {"x": 50, "y": 340, "z": 330}, rack=1, slot=2)
    with pytest.raises(cal.CalibrationError, match="Erst vor dieses Regal"):
        cal.teach(g, "slot", {"x": 300, "y": 340, "z": 346}, rack=1, slot=2)
    assert cal.teach(g, "slot", {"x": 50, "y": 340, "z": 346}, rack=1, slot=2)["slot_trim"] == {}


@pytest.mark.parametrize("key", [k for k in cal.PATH_POINTS])
def test_ablauf_punkt_wird_genau_so_gefahren(key):
    g = taught()
    g["compact_entry_mm"] = 190.0
    vor = cal.target(g, key, 1, 12)
    pos = {**vor, **{a: vor[a] + (1.5 if a == "z" else -1) for a in cal.PATH_POINTS[key][2]}}
    nach = cal.target(cal.teach(g, key, pos, rack=1, slot=12), key, 1, 12)
    assert nach == pytest.approx(pos)


def test_ablauf_unsinn_wird_abgelehnt_statt_geklemmt():
    with pytest.raises(cal.CalibrationError):
        cal.teach(taught(), "store_release", {"x": 50, "y": 338, "z": 362}, rack=1, slot=3)
    with pytest.raises(cal.CalibrationError):
        cal.teach(taught(), "store_entry", {"x": 50, "y": 339, "z": 365}, rack=1, slot=1)


def test_drucker_und_tuer():
    g = geo(printers=[{"id": "a", "eject": {"x": 900, "y": 340, "z": 20}, "confirmed_for": 3},
                      {"id": "b", "eject": {"x": 1500, "y": 340, "z": 20}}])
    n = cal.teach(g, "eject", {"x": 1501, "y": 341, "z": 21}, printer="b")
    assert cal.target(n, "eject", printer="b") == {"x": 1501, "y": 341, "z": 21}
    assert cal.target(n, "eject", printer="a") == {"x": 900, "y": 340, "z": 20}
    n = cal.teach(n, "door_open", {"x": 800, "y": 280, "z": 85}, printer="a")
    blk = motion.printer_block(n, "a")
    assert blk["door"]["open"] == {"x": 800, "y": 280, "z": 85, "d": 370}
    assert blk["confirmed_for"] is None


# ── Bestand: eingemessen vor v1.1.102, also ohne Marken ─────────────────────
def bestand():
    """Alle Regale gleich eingemessen, Einlege-Punkt vorhanden: die Farm fährt „Klassisch“."""
    return geo(rack_geo={str(r): {"x": x, "first_z": 362, "y_engage": 340}
                         for r, x in ((1, 50), (2, 300), (3, 550))}, compact_entry_mm=180)


def _farm(g, *racks):
    return [motion.build_op(g, op, rack=r, slot=5, check=False) for r in racks for op in ("grab", "store")]


@pytest.mark.parametrize("key", list(cal.PATH_POINTS))
def test_bestand_ablauf_einmessen_schaltet_nicht_um(key):
    g = bestand()
    pos = {"x": 50, "y": {"store_entry": 160, "store_push": 338}.get(key, 340),
           "z": {"grab_in": 357, "grab_lift": 362, "store_entry": 367, "store_level": 362,
                 "store_push": 362, "store_release": 354}[key]}
    n = cal.teach(g, key, pos, rack=1, slot=1)
    assert motion.compact_path(n) is None and n["compact_path"]["on"] is False
    if key != "store_entry":            # der Einlege-Punkt gehört beiden Abläufen
        assert _farm(n, 1, 2, 3) == _farm(g, 1, 2, 3)


def test_bestand_gleiche_werte_ziehen_nicht_mit():
    g = bestand()
    n = cal.teach(g, "rack", {"x": 50, "y": 338, "z": 355}, rack=1, slot=1)
    assert _farm(n, 2, 3) == _farm(g, 2, 3)
    assert _farm(n, 1) != _farm(g, 1)


def test_nachstellen_verschiebt_nur_das_eigene_regal():
    g = geo(compact_entry_mm=180)
    assert _farm(cal.nudge(g, "rack", "z", 1, rack=1, slot=1), 2, 3) == _farm(g, 2, 3)


def test_fachabstand_nur_fuer_gleich_gebaute_regale():
    g = bestand()
    g["rack_geo"]["3"]["slot_gap"] = 25 - motion.SLOT_Z_EXTRA
    assert cal.pitch_mixed(g)
    for n in (cal.nudge(g, "pitch", "z", 0.5, rack=1),
              cal.teach(g, "pitch", {"x": 50, "y": 340, "z": 362 - 22 * 16.5}, rack=1, slot=23)):
        assert [cal.pitch_of(n, r) for r in (1, 2, 3)] == [16.5, 16.5, 25]
        assert _farm(n, 3) == _farm(g, 3)
    n = cal.nudge(g, "pitch", "z", 0.5, rack=3)
    assert [cal.pitch_of(n, r) for r in (1, 2, 3)] == [16, 16, 25.5]


def test_zuruck_kennt_bestand_ohne_marken():
    g = bestand()
    assert _zurueck(g) == _zurueck(taught())
    assert len(_zurueck(g, z=354)) == 1            # gelöst: nicht weiter Richtung Fach 2


def test_noch_davor_wird_nicht_uebernommen():
    g = taught()
    with pytest.raises(cal.CalibrationError, match="steht noch davor"):
        cal.teach(g, "rack", {"x": 50, "y": 280, "z": 362}, rack=1, slot=1)
    with pytest.raises(cal.CalibrationError, match="steht noch davor"):      # nach „Arm zurückziehen“
        cal.teach(g, "rack", {"x": 50, "y": 25, "z": 362}, rack=1, slot=1)
    davor = coords(moves(cal.goto_script(g, "eject"))[-1])["y"]
    ziel = cal.target(g, "eject")
    with pytest.raises(cal.CalibrationError, match="steht noch davor"):
        cal.teach(g, "eject", {**ziel, "y": davor})
    assert cal.nudge(g, "eject", "y", -1)


@pytest.mark.parametrize("tun", [
    lambda g: cal.teach(g, "eject", {"x": 900, "y": 340, "z": 20}, printer="weg"),
    lambda g: cal.nudge(g, "eject", "z", 1, printer="weg"),
    lambda g: cal.goto_script(g, "eject", printer="weg")])
def test_geloeschter_drucker_trifft_nicht_den_ersten(tun):
    with pytest.raises(cal.CalibrationError, match="gibt es nicht mehr"):
        tun(taught())


def test_vorlage_fuer_eigenen_gcode_ohne_fachkorrektur():
    g = taught()
    ohne = motion.op_template(g, "grab")
    g["slot_trim"] = {f"1-{s}": {"y": 1, "z": 2} for s in (1, 2, 3)}
    assert motion.op_template(g, "grab") == ohne


def test_loesen_am_untersten_fach_nachstellen():
    """Fach 23 auf Z 5: gefahren wird Z 0, gespeichert sind 8 mm. Ein Schritt ändert 0,5."""
    g = cal.teach({**taught(), "compact_entry_mm": 250}, "rack", {"x": 50, "y": 340, "z": 357}, rack=1, slot=1)
    n = cal.nudge(g, "store_release", "z", 0.5, rack=1, slot=23)
    assert n["compact_path"]["store_release"] == g["compact_path"]["store_release"] - 0.5


def test_tuer_ohne_punkt_bleibt_zurueckgezogen():
    g = taught()
    for b in g["printers"]:
        b["door"] = {}
    if cal.target(g, "door_open") is None:
        assert all("y" not in coords(m) or coords(m)["y"] <= 25
                   for m in moves(cal.goto_script(g, "door_open")))


# ── Feinjustierung ──────────────────────────────────────────────────────────
def test_nachstellen_ohne_armfahrt():
    g = taught()
    n = cal.nudge(g, "rack", "z", 0.1, rack=1, slot=17)
    assert cal.target(n, "rack", 1, 17)["z"] == pytest.approx(362 - 16 * 16 + 0.1)
    assert n["calibrated"] == g["calibrated"]
    n = cal.nudge(g, "slot", "z", -0.5, rack=1, slot=4)
    assert n["slot_trim"] == {"1-4": {"y": 0, "z": -0.5}}
    n = cal.nudge(g, "grab_lift", "z", 0.5, rack=1, slot=4)
    assert n["compact_path"]["grab_out"] == 0.5 and "path:grab_lift" not in n["calibrated"]
    n = cal.nudge(g, "pitch", "z", 0.1)
    assert cal.pitch_of(n) == 16.1 and cal.target(n, "rack", 1, 1)["z"] == 362
    with pytest.raises(cal.CalibrationError):
        cal.nudge(g, "store_entry", "y", 1)


# ── Anfahren ────────────────────────────────────────────────────────────────
def test_kompakt_ohne_messung_faehrt_nach_oben():
    g = geo()
    m = [coords(x) for x in moves(cal.goto_script(g, "rack", 1, 1))]
    assert m[1]["z"] > 340, "Fach 1 ist oben"
    assert [x for x in coords(moves(cal.goto_script(geo(machine_limits={"z": 350}), "rack", 1, 1))[1]).items()
            if x[0] == "z"] == [("z", 340)]
    with pytest.raises(cal.CalibrationError):
        cal.goto_script(g, "rack", 1, 1, inside=True)


@pytest.mark.parametrize("key", ["rack", "slot", "eject", "load", "door_open", "door_close", "move"])
def test_anfahren_erst_zurueck_dann_quer_dann_vor(key):
    m = [coords(x) for x in moves(cal.goto_script(taught(), key, 1, 3))]
    assert set(m[0]) == {"y"} and m[0]["y"] <= 25
    assert set(m[1]) == {"x", "z"}
    assert all(len(c) == 1 for c in m[2:])


def test_auswerfen_anfahren_geht_wirklich_hin():
    g = taught()
    ziel = cal.target(g, "eject")
    assert coords(moves(cal.goto_script(g, "eject"))[-1])["y"] == ziel["y"] - 93
    assert coords(moves(cal.goto_script(g, "eject", inside=True))[-1])["y"] == ziel["y"]


# ── Schritt für Schritt ─────────────────────────────────────────────────────
def test_schritte_ergeben_den_ganzen_ablauf():
    g = taught()
    g["compact_entry_mm"] = 190.0
    for op in ("grab", "store"):
        pos, n = {"x": 0, "y": 0, "z": 0}, len(motion.compact_waypoints(g, op, 1, 12))
        for i in range(n):
            script, w = cal.step_script(g, op, 1, 12, i, pos)
            for m in moves(script):
                pos.update(coords(m))
            assert all(w[a] is None or pos[a] == w[a] for a in "xyz")
        letzte = motion.compact_waypoints(g, op, 1, 12)[-1]
        assert pos == {a: letzte[a] for a in "xyz"}


def test_schritt_auslassen_wird_verweigert():
    g = taught()
    g["compact_entry_mm"] = 190.0
    p = {w["id"]: w for w in motion.compact_waypoints(g, "store", 1, 12)}
    with pytest.raises(cal.CalibrationError):      # vom Eingang direkt hineinschieben, zu hoch
        cal.step_script(g, "store", 1, 12, 3, {a: p["entry"][a] for a in "xyz"})
    with pytest.raises(cal.CalibrationError):      # im Fach 100 mm hoch
        cal.step_script(g, "store", 1, 12, 4, {**{a: p["push"][a] for a in "xyz"}, "z": p["push"]["z"] + 100})
    with pytest.raises(cal.CalibrationError):      # ohne Einlege-Punkt gibt es keinen zweiten Schritt
        cal.step_script(taught(), "store", 1, 12, 1, {"x": 50, "y": 25, "z": 191})


# ── Über die API: lesen, speichern, zurücklesen ─────────────────────────────
def _zurueck(g, **pos):
    return [coords(x) for x in moves(cal.retract_script(g, {"x": 50, "y": 340, "z": 362, **pos}))]


@pytest.mark.parametrize("z, tief", [
    (362, 357),      # berührt die Platte in Fach 1: unter sie absenken
    (362.5, 357),    # aufgenommen
    (357, None),     # schon darunter
    (354, None),     # gelöst: nicht weiter Richtung Fach 2
    (346, 341),      # Fach 2
])
def test_zuruck_laesst_die_platte_im_kompakt_fach(z, tief):
    m = _zurueck(taught(), z=z)
    assert m[-1] == {"y": 25.0, **{k: v for k, v in m[-1].items() if k == "f"}}
    assert [x.get("z") for x in m[:-1]] == ([] if tief is None else [tief])


@pytest.mark.parametrize("hub", [0, 5, 7])
def test_zuruck_entscheidet_nie_auf_gut_glueck(hub):
    """Fach 1 auf 362, Fach 2 auf 346. In jeder Höhe: auf die Platte darunter wird nur
    abgesenkt, wenn der Arm sie laut eingelerntem Hub selbst trägt."""
    g = taught()
    g["compact_path"]["grab_out"] = hub
    assert _zurueck(g, z=354) == _zurueck(taught(), z=354), "gelöst unter Fach 1: gerade heraus"
    for z in (346, 348, 349):
        assert _zurueck(g, z=z)[0]["z"] == 341
    if hub == 5:
        assert _zurueck(g, z=351)[0]["z"] == 341
    for z in (352, 351) if hub == 0 else (352,) if hub == 5 else ():
        with pytest.raises(cal.CalibrationError, match="zwischen zwei Fächern"):
            _zurueck(g, z=z)
    assert _zurueck(g, z=370)[0]["z"] == 357           # über Fach 1 kommt nichts mehr
    assert len(_zurueck(g, z=1)) == 1                  # unter dem untersten Fach


def test_umbau_verlangt_neue_messung():
    """Kompakt → Original → Kompakt: alte Höhen und Fachkorrekturen gelten nicht mehr."""
    g = cal.nudge(taught(), "slot", "z", 1, rack=1, slot=3)
    std = {"num_racks": 2, "slots_per_rack": 6, "rack_type": "standard", "magazine_slot": 7}
    n = motion.expand(motion.apply_rack_config(motion.merge_defaults(g), std))
    assert n["slot_trim"] == {} and n["calibrated"] == {} and n["remeasure"] == [1, 2]
    n = motion.expand(motion.merge_defaults(n))        # gespeichert und wieder gelesen
    for r in (1, 2):
        with pytest.raises(cal.CalibrationError, match="nicht eingemessen"):
            cal.goto_script(n, "rack", r, 1, inside=True)
    assert cal.nudge(n, "rack", "z", 0.1, rack=1, slot=1)["remeasure"] == [1, 2]
    n = cal.teach(n, "rack", {"x": 50, "y": 340, "z": 7}, rack=1, slot=1)
    assert cal.goto_script(n, "rack", 1, 1, inside=True) and n["remeasure"] == [2]


@pytest.mark.parametrize("kaputt", [None, [], "x", {"rack:1": None, "1-2": 3}])
def test_unlesbare_marken_brechen_das_laden_nicht_ab(kaputt):
    g = {**motion.merge_defaults({}), "calibrated": kaputt, "slot_trim": kaputt, "remeasure": None}
    n = motion.expand(motion.apply_rack_config(g, COMPACT))
    assert n["calibrated"] == n["slot_trim"] == {} and motion.slot_position(n, 1, 2)


def test_wegfallendes_regal_nimmt_seine_fachkorrektur_mit():
    g = cal.nudge(taught(), "slot", "z", 1, rack=3, slot=3)
    n = motion.expand(motion.apply_rack_config(motion.merge_defaults(g), {**COMPACT, "num_racks": 2}))
    assert n["slot_trim"] == {} and g["slot_trim"]


@pytest.mark.parametrize("oben, tief, ablegen, holen", [
    (358.9, -1.1, False, True),      # Fach 23 auf Z 6,9: zum Lösen 8 mm tiefer, zum Holen nur 5 mm
    (360, 0.0, True, True), (355, -5.0, False, False)])
def test_unterstes_fach_wird_nie_gekuerzt_angefahren(oben, tief, ablegen, holen):
    """Gekürzt auf Z 0 löste der Magnet nicht: Reicht der Weg nicht, wird vor der Fahrt abgelehnt."""
    g = cal.teach({**taught(), "compact_entry_mm": 250}, "rack", {"x": 50, "y": 340, "z": oben}, rack=1, slot=1)
    w = {p["id"]: p for p in motion.compact_waypoints(g, "store", 1, 23)}
    assert w["release"]["z"] == pytest.approx(tief)
    motion.build_op(g, "store", 1, 22)
    for op, geht in (("store", ablegen), ("grab", holen)):
        if geht:
            motion.build_op(g, op, 1, 23)
        else:
            with pytest.raises(ValueError, match="unter den Endschalter"):
                motion.build_op(g, op, 1, 23)


def test_zuruck_ohne_absenken_ausserhalb_des_fachs():
    assert len(_zurueck(taught(), y=200)) == 1          # Platte schon vor dem Regal
    assert len(_zurueck(taught(), x=900)) == 1          # am Drucker
    assert len(_zurueck(geo({"num_racks": 1, "slots_per_rack": 6, "rack_type": "standard"}))) == 1


def test_erster_schritt_setzt_die_platte_erst_ab():
    g = taught()
    m = [coords(x) for x in moves(cal.step_script(g, "grab", 1, 1, 0, {"x": 50, "y": 340, "z": 362})[0])]
    assert m[0]["z"] == 357 and m[1]["y"] == 25


@pytest.fixture
def anlage(tmp_path, monkeypatch):
    monkeypatch.setattr(control, "GEOMETRY_PATH", str(tmp_path / "geo.json"))
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    with rack_store.edit() as d:
        rack_store.apply_config(d, COMPACT)
    storage.write_json(control.GEOMETRY_PATH, {"gripper": "magnet", "storage": {"slot_gap": -14}})
    st = {"pos": [50.0, 340.0, 362.0, 0], "homed": "xyz", "state": "Ready", "sent": []}

    async def objects(_k, _q):
        return {"toolhead": {"position": st["pos"], "homed_axes": st["homed"]},
                "idle_timeout": {"state": st["state"]}}

    async def send(_db, script, _kind=None, *_rest, **_kw):
        st["sent"].append(script)
        return script, False

    async def free(*_a, **_k):
        st["checked"] = True
    monkeypatch.setattr(control, "_arm_objects", objects)
    monkeypatch.setattr(control, "_send_script", send)
    monkeypatch.setattr(control, "_assert_printer_free", free)
    monkeypatch.setattr(control, "_klipper", lambda *_a, **_k: None)
    monkeypatch.setattr(autofarm, "motion_owner", lambda *a, **k: st.get("owner"))
    # Der Greifer-Merker sperrt Fahrten nach vorn: Er darf nicht in den nächsten Test wandern.
    monkeypatch.setitem(autofarm._farm, "_hand_plate", False)
    monkeypatch.setitem(autofarm._farm, "arm", {"holding": "none"})
    return st


@run
async def test_api_uebernehmen_kommt_beim_fahren_an(anlage):
    r = await api.teach({"key": "rack", "rack": 1, "slot": 1}, None)
    assert r["saved"]["pos"] == {"x": 50, "y": 340, "z": 362}
    assert r["racks"][0]["calibrated"] and r["path"]["on"]
    script = motion.build_op(control._load_geometry(), "grab", rack=1, slot=1, check=False)
    assert "G1 Z362 " in script and "G1 Y340 " in script
    assert motion.op_uses_gcode(control._load_geometry(), "grab")


@run
async def test_api_fachabstand_steht_in_beiden_dateien(anlage):
    await api.teach({"key": "rack", "rack": 1, "slot": 1}, None)
    anlage["pos"] = [50.0, 340.0, 362 - 22 * 15.8, 0]
    r = await api.teach({"key": "pitch", "rack": 1, "slot": 23}, None)
    assert r["pitch"] == 15.8 and rack_store.load()["slot_height_mm"] == 15.8


@run
async def test_api_fachabstand_gemischt_plant_mit_dem_kleinsten(anlage):
    storage.write_json(control.GEOMETRY_PATH, {"gripper": "magnet", "storage": {"slot_gap": -14},
                                               "rack_geo": {"1": {"slot_gap": 25 - motion.SLOT_Z_EXTRA}}})
    r = await api.nudge({"key": "pitch", "axis": "z", "delta": 0.5, "rack": 3})
    assert r["pitch"] == 16.5 and r["pitch_mixed"]
    assert rack_store.load()["slot_height_mm"] == 16.5


@pytest.mark.parametrize("over", [{"homed": "xy"}, {"state": "Printing"}, {"state": None},
                                  {"owner": "Auto Farm läuft"}])
@run
async def test_api_uebernimmt_nichts_unklares(anlage, over):
    vorher = storage.read_json(control.GEOMETRY_PATH)
    anlage.update(over)
    with pytest.raises(HTTPException) as e:
        await api.teach({"key": "rack"}, None)
    assert e.value.status_code == 409
    assert storage.read_json(control.GEOMETRY_PATH) == vorher


@pytest.mark.parametrize("body", [{"key": "rack", "rack": "x"}, {"key": "rack", "slot": 1.5},
                                  {"key": "rack", "slot": 99}, {"key": "rack", "rack": 9},
                                  {"key": "quatsch"}, {"key": "rack", "rack": True}])
@run
async def test_api_ungueltige_eingaben(anlage, body):
    with pytest.raises(HTTPException) as e:
        await api.teach(body, None)
    assert 400 <= e.value.status_code < 500


@pytest.mark.parametrize("delta", [0, 50, float("nan"), float("inf"), "x", None])
@run
async def test_api_nachstellen_grenzen(anlage, delta):
    with pytest.raises(HTTPException) as e:
        await api.nudge({"key": "rack", "axis": "z", "delta": delta})
    assert e.value.status_code == 400


@run
async def test_api_in_den_drucker_nur_wenn_frei(anlage):
    await api.goto({"key": "rack"}, None)
    assert "checked" not in anlage
    await api.goto({"key": "eject", "inside": True}, None)
    # Der Arm steht im Fach: Erst fährt er mit einer eigenen Fahrt heraus, dann zum Ziel.
    assert anlage["checked"] and len(anlage["sent"]) == 4
    assert all("G1 X" not in s for s in anlage["sent"][::2])


ECHTER_BESITZER = __import__("app.routers.autofarm", fromlist=["x"]).motion_owner


@pytest.mark.parametrize("lage", ["printed", "empty", "unknown", "pausiert"])
@run
async def test_schnelltest_nur_mit_leerem_greifer(anlage, monkeypatch, lage):
    """Der Halt vor dem Regal gilt dem leeren Arm: Eine Platte daran steckte schon im Fach."""
    from app.routers import autofarm as af
    if lage == "pausiert":
        monkeypatch.setattr(af, "motion_owner", ECHTER_BESITZER)      # die Anlage oben ersetzt ihn
        monkeypatch.setitem(af._farm, "running", True)
        monkeypatch.setitem(af._farm, "paused", True)
    else:
        monkeypatch.setitem(af._farm, "arm", {"holding": lage})
    with pytest.raises(HTTPException) as e:
        await api.goto({"key": "rack", "empty": True}, None)
    assert e.value.status_code == 409 and not anlage["sent"]
    monkeypatch.setitem(af._farm, "running", False)
    monkeypatch.setitem(af._farm, "paused", False)
    monkeypatch.setitem(af._farm, "arm", {"holding": "none"})
    await api.goto({"key": "rack", "empty": True}, None)
    assert len(anlage["sent"]) == 2                  # aus dem Fach heraus, dann vor das Regal


@pytest.fixture
def moonraker(monkeypatch):
    """Handfahrten bis zum HTTP-Aufruf: echtes _send_script, nur die Leitung ist ersetzt."""
    class Arm:
        ip_address, port, is_active = "arm.invalid", 7125, True

    async def feuer(url, script, expect=None, book=None):
        if book:
            book()
        return False
    monkeypatch.setattr(control, "_klipper", lambda db, **kw: Arm())
    monkeypatch.setattr(control, "_fire_moonraker_script", feuer)
    monkeypatch.setitem(autofarm._farm, "arm", {"holding": "none"})
    monkeypatch.setitem(autofarm._farm, "_hand_plate", False)


@pytest.mark.parametrize("script, kind, davor, danach", [
    ("G1 Y10", "grab", False, True), ("G1 Y10", "eject", False, True), ("G1 Y10", "grab_magazine", False, True),
    ("GRAB_FROM_RACK RACK=1 SLOT=2", None, False, True), ("G1 Y10", "store", True, False),
    ("STORE_TO_RACK RACK=1 SLOT=2", None, True, False), ("G1 X10", None, True, True), ("G1 X10", None, False, False)])
@run
async def test_von_hand_gegriffen_wird_gemerkt(moonraker, script, kind, davor, danach):
    autofarm._farm["_hand_plate"] = davor
    await control._send_script(None, script, kind)
    assert bool(autofarm._farm.get("_hand_plate")) is danach


@run
async def test_schnelltest_nach_griff_von_hand_erst_nach_bestaetigung(anlage, monkeypatch):
    monkeypatch.setitem(autofarm._farm, "arm", {"holding": "none"})
    monkeypatch.setitem(autofarm._farm, "_hand_plate", True)
    assert (await api.get_calibration())["hand_plate"] is True
    with pytest.raises(HTTPException) as e:
        await api.goto({"key": "rack", "empty": True}, None)
    assert e.value.status_code == 409 and not anlage["sent"]
    # Seit der festen Sperre auch das gewöhnliche Anfahren: Es endet vorn, vor dem Regal.
    with pytest.raises(HTTPException) as e:
        await api.goto({"key": "rack"}, None)
    assert e.value.status_code == 409 and not anlage["sent"]
    await api.retract(None)                          # zurück geht immer
    assert len(anlage["sent"]) == 1
    await api.gripper_empty()
    anlage["pos"][1] = 5.0
    await api.goto({"key": "rack", "empty": True}, None)
    assert len(anlage["sent"]) == 2


@run
async def test_ablegen_in_schritten_gilt_erst_nach_dem_letzten(anlage, monkeypatch):
    g, kinds = control._load_geometry(), []
    if not motion.is_compact(g):
        pytest.skip("nur Kompakt-Regal")
    ids, gesperrt = ["carry", "drop", "leave"], []
    monkeypatch.setattr(cal, "step_script", lambda *a, **k: ("G1 Y10", {"id": ids[a[4]], "y": 10}))

    async def senden(db, script, kind=None, slot=None, stores=False, touches=False, **_kw):
        if stores:
            gesperrt.append([slot])
        kinds.append(kind)
        return script, False
    monkeypatch.setattr(control, "_send_script", senden)
    anlage["pos"][1] = 5.0                          # vor dem Regal, sonst führe er erst heraus
    for i in range(3):
        await api.step({"op": "store", "index": i, "rack": 1, "slot": 1}, None)
    assert gesperrt == [["1-1"], ["1-1"]]           # schon, sobald die Platte ins Fach ragt
    # Gegriffen ist erst ab dem Anheben: Die Schritte davor melden nichts, der Arm ist noch leer.
    ids[:] = ["in", "lift", "out"]
    for i in range(3):
        await api.step({"op": "grab", "index": i, "rack": 1, "slot": 1}, None)
    assert kinds == [None, None, "store", None, "grab", "grab"]


@run
async def test_ablegen_in_schritten_nicht_direkt_ueber_etwas_liegendes(anlage, monkeypatch):
    if not motion.is_compact(control._load_geometry()):
        pytest.skip("nur Kompakt-Regal")
    monkeypatch.setattr(control, "_rack_config", lambda: {
        **COMPACT, "slots": {"1-6": {"status": "free", "empty_plate": True}}})
    schritt = {"id": "carry"}
    monkeypatch.setattr(cal, "step_script", lambda *a, **k: ("G1 Y10", {**schritt, "y": 10}))
    anlage["pos"][1] = 5.0
    for schritt["id"] in ("carry", "entry", "level", "push"):
        with pytest.raises(HTTPException) as e:
            await api.step({"op": "store", "index": 1, "rack": 1, "slot": 5}, None)
        assert e.value.status_code == 409 and "Fach darunter ist belegt" in e.value.detail
    assert not anlage["sent"]
    for schritt["id"] in ("release", "leave"):          # der Arm muss wieder heraus
        await api.step({"op": "store", "index": 5, "rack": 1, "slot": 5}, None)
    assert len(anlage["sent"]) == 2


@run
async def test_api_achse_ohne_wirkung(anlage):
    await api.teach({"key": "rack"}, None)
    with pytest.raises(HTTPException) as e:
        await api.nudge({"key": "grab_lift", "axis": "y", "delta": 1})
    assert e.value.status_code == 409


@run
async def test_api_ausserhalb_der_achse_wird_nicht_gesendet(anlage):
    storage.write_json(control.GEOMETRY_PATH, {"gripper": "magnet", "storage": {"slot_gap": -14},
                                               "machine_limits": {"x": 100, "y": 345, "z": 400}})
    with pytest.raises(HTTPException) as e:
        await api.goto({"key": "eject"}, None)
    assert e.value.status_code == 400 and not anlage["sent"]


@run
async def test_api_klassisch_und_zurueck_behaelt_werte(anlage):
    await api.teach({"key": "rack"}, None)
    await api.nudge({"key": "grab_lift", "axis": "z", "delta": 1})
    r = await api.switch_path({"on": False})
    assert not r["path"]["on"] and motion.compact_path(control._load_geometry()) is None
    r = await api.switch_path({"on": True})
    assert r["path"]["values"]["grab_out"] == 1


@run
async def test_api_farm_nutzt_die_werte(anlage):
    r = await api.use_positions({"ops": ["eject", "place"], "on": True})
    assert r["printers"][0]["use"]["eject"] and not r["printers"][0]["use"]["open_door"]
    assert motion.op_uses_gcode(control._load_geometry(), "eject")
    with pytest.raises(HTTPException):
        await api.use_positions({"ops": ["quatsch"], "on": True})


def test_warnungen():
    g = taught()
    g["compact_path"]["store_high"] = 14
    codes = [p["code"] for p in geometry_check.check_geometry(g)["warnings"]]
    assert "compact_high_near_plate" in codes
    g["gcode_override"] = {"grab": "G1 X1"}
    assert [w["code"] for w in cal.warnings(g)] == ["own_gcode", "lift_not_taught"]


def test_ohne_eingemessenes_anheben_gibt_es_einen_hinweis():
    """In der Simulation holte der Arm nichts, weil das Regal 0,5 mm zu tief eingemessen war."""
    g = taught()
    assert [w["code"] for w in cal.warnings(g)] == ["lift_not_taught"]
    g["calibrated"]["path:grab_lift"] = {"at": "x"}
    assert cal.warnings(g) == []
    g["calibrated"].pop("path:grab_lift")
    g["compact_path"]["on"] = False              # „Klassisch“ hebt immer an
    assert cal.warnings(g) == []


@pytest.mark.parametrize("path", [{"store_high": float("inf")}, {"store_high": "x"}, {"store_high": -5}, [], "x"])
def test_kaputter_ablauf_in_der_datei(path):
    p = motion.compact_path(geo(compact_path=path))
    assert p is None or all(lo <= p[k] <= hi for k, (_d, lo, hi) in motion.COMPACT_PATH.items())
