"""Freie Fahrt mit leerem Magnet-Greifer, Sperre mit Platte.

Nutzerwunsch: Ohne Platte soll der Arm nicht erst ganz auf Y zurückfahren. Mit Platte darf er
nur am Ziel vor, als feste Sperre vor jeder Fahrt; unbekannt gilt wie „mit Platte“. Geprüft wird
am G-code, der wirklich an den Arm ginge (Leitung und Gerätesuche sind ersetzt, sonst nichts)."""
import asyncio
import copy
import functools
import re

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402

from app.routers import autofarm as af, calibration as api, control  # noqa: E402
from app.services import calibration as cal  # noqa: E402
from app.services import ottoeject_motion as motion  # noqa: E402
from app.services import rack_store, start_checks, storage  # noqa: E402

COMPACT = {"num_racks": 3, "slots_per_rack": 23, "rack_type": "compact", "slot_height_mm": 16}
ZURUECK = 25.0          # magnet_y_min_loaded_mm: weiter zurück geht es mit Platte nicht
VORNE_DRUCKER = 319 - 93    # Werks-Auswurf Y319, Auswerfen beginnt 93 mm davor


def run(fn):
    @functools.wraps(fn)
    def inner(*a, **k):
        return asyncio.run(fn(*a, **k))
    return inner


def magnet(**over):
    return motion.expand(motion.merge_defaults({"gripper": "magnet", **over}))


def klemm(**over):
    return motion.expand(motion.merge_defaults(over))


def y_bei_quer_und_hoch(script, start_y):
    """Die Y-Lage bei jeder Fahrt, die X oder Z ändert (Anfang und Ende der Zeile)."""
    y, out = float(start_y), []
    for zeile in script.splitlines():
        if not re.match(r"G[0-3]\b", zeile):
            continue
        w = {a: float(v) for a, v in re.findall(r"\b([XYZ])(-?\d+(?:\.\d+)?)", zeile)}
        neu = w.get("Y", y)
        if "X" in w or "Z" in w:
            out += [y, neu]
        y = neu
    return out


def hoechstes_y(script, start_y):
    y = [float(start_y)]
    y += [float(v) for z in script.splitlines() if re.match(r"G[0-3]\b", z)
          for v in re.findall(r"\bY(-?\d+(?:\.\d+)?)", z)]
    return max(y)


# ── travel_y: die Grenzen ────────────────────────────────────────────────────
@pytest.mark.parametrize("empty_y, erwartet", [
    (279.9, 279.9), (280, 280), (280.1, 280), (342, 280),      # nie weiter vorn als 280
    (90, 90), (25, 25), (10, 10), (0, 0),                      # nie nach vorn ziehen
    (-3, 0),                                                   # nie unter den Endschalter
    (None, ZURUECK), (float("nan"), ZURUECK), (float("inf"), ZURUECK), (float("-inf"), ZURUECK),
])
def test_travel_y_grenzen(empty_y, erwartet):
    assert motion.travel_y(magnet(), empty_y) == erwartet


@pytest.mark.parametrize("reise, erwartet", [(200, 200), (330, 280)])
def test_travel_y_eingestellte_reise_y_und_obergrenze(reise, erwartet):
    assert motion.travel_y(magnet(magnet_y_travel_mm=reise), 340) == erwartet


def test_travel_y_klemmgreifer_faehrt_immer_ganz_zurueck():
    g = klemm()
    assert motion.travel_y(g, 300) == motion.travel_y(g, None) == 5
    assert motion.safe_travel(g, 100, 50, 300) == motion.safe_travel(g, 100, 50)


# ── Ganzer Weg: leer bleibt vorn, mit Platte zuerst zurück ───────────────────
@pytest.mark.parametrize("start_y", [280, 226, 100, 25, 10])
@pytest.mark.parametrize("op", ["approach", "move_to_printer"])
def test_leer_kein_zurueckziehen_ueber_den_ganzen_weg(op, start_y):
    script = motion.build_op(magnet(), op, rack=1, slot=3, empty_y=start_y)
    vorn = VORNE_DRUCKER if op == "move_to_printer" else 280
    erwartet = min(start_y, vorn)
    assert y_bei_quer_und_hoch(script, start_y)[1:] == [erwartet] * (len(y_bei_quer_und_hoch(script, start_y)) - 1)
    assert y_bei_quer_und_hoch(script, start_y), "keine Fahrt in X/Z gefunden"


@pytest.mark.parametrize("op", ["approach", "move_to_printer"])
def test_mit_platte_oder_unbekannt_erst_ganz_zurueck(op):
    """Ohne `empty_y` (Platte dran oder unklar): vor jeder X-Fahrt steht der Arm hinten."""
    script = motion.build_op(magnet(), op, rack=1, slot=3)
    zeilen = [z for z in script.splitlines() if z.startswith("G1")]
    erste_x = next(i for i, z in enumerate(zeilen) if "X" in z)
    assert re.search(r"\bY25\b", " ".join(zeilen[:erste_x + 1]))
    y = 300.0
    for z in zeilen:
        m = re.search(r"\bY(-?[\d.]+)", z)
        y = float(m.group(1)) if m else y
        if "X" in z:
            assert y == ZURUECK, z


@pytest.mark.parametrize("op, extra", [("move_to_printer", {}), ("approach", {})])
def test_klemmgreifer_gcode_unveraendert_mit_leerem_arm(op, extra):
    g = klemm()
    assert motion.build_op(g, op, empty_y=250, **extra) == motion.build_op(g, op, **extra)


def test_offener_drucker_faehrt_weiter_ganz_zurueck():
    g = magnet(enclosed=False)
    assert motion.build_op(g, "move_to_printer", empty_y=250) == motion.build_op(g, "move_to_printer")


def test_bestandsanlage_ohne_angabe_faehrt_wie_bisher():
    script = motion.build_op(magnet(), "move_to_printer")
    assert [z for z in script.splitlines() if z.startswith("G1")] == ["G1 Z21 Y25 F3000", "G1 X442 F3000"]


# ── Wann gilt der Greifer als sicher leer? ───────────────────────────────────
@pytest.fixture
def stand(monkeypatch, tmp_path):
    monkeypatch.setattr(af, "STATE_PATH", str(tmp_path / "state.json"))
    for k, v in (("arm", {"holding": "none", "from": "", "job_id": None}), ("_hand_plate", False),
                 ("_arm_was_empty", False), ("_moving_plate", None), ("running", False), ("paused", False),
                 ("needs_home", False), ("bed", "empty"), ("recovery", None), ("hand_moved", False)):
        monkeypatch.setitem(af._farm, k, v)
    return af


@pytest.mark.parametrize("holding, hand, war_leer, sicher", [
    ("none", False, False, True), ("none", True, False, False), ("empty", False, False, False),
    ("printed", False, False, False), ("unknown", False, False, False), ("unknown", False, True, True),
    ("unknown", True, True, False), ("printed", False, True, False),
])
def test_unbekannt_gilt_wie_mit_platte(stand, holding, hand, war_leer, sicher):
    af._farm.update(arm={"holding": holding}, _hand_plate=hand, _arm_was_empty=war_leer)
    assert af.gripper_empty_known() is sicher


@pytest.mark.parametrize("davor, sicher", [("none", True), ("empty", False), ("printed", False),
                                           ("unknown", False)])
def test_nach_handfahrt_in_der_pause(stand, davor, sicher):
    """Für die Farm ist der Greifer danach „unbekannt“; frei bleibt die Handfahrt nur, wenn er
    davor sicher leer war."""
    af._farm["arm"] = {"holding": davor, "from": "", "job_id": None}
    af.note_pause_move()
    assert af._farm["arm"]["holding"] == "unknown"
    assert af.gripper_empty_known() is sicher
    af.note_pause_move()                                  # zweite Handfahrt
    assert af.gripper_empty_known() is sicher
    af._set_arm("unknown")                                # irgendein anderer Grund: Wissen weg
    assert af.gripper_empty_known() is False


# ── Farm: nur „Vor Drucker fahren“ wird frei, und nur sicher leer ────────────
def arm_an(monkeypatch, y=200.0, homed="xyz", fehler=None):
    class Arm:
        ip_address, port, is_active = "127.0.0.1", 7125, True

    class DB:
        def query(self, *a):
            return self

        def filter(self, *a):
            return self

        def first(self):
            return Arm()

        def close(self):
            pass

    async def toolhead(_k):
        if fehler:
            raise fehler
        return {"position": [50.0, y, 100.0, 0], "homed_axes": homed}
    async def steht(_k):
        return True
    monkeypatch.setattr(af, "SessionLocal", DB)
    monkeypatch.setattr(control, "_toolhead", toolhead)
    monkeypatch.setattr(control, "_arm_still", steht)


@run
async def test_farm_leerer_arm(stand, monkeypatch):
    arm_an(monkeypatch)
    g = magnet()
    assert await af._empty_arm_y("move_to_printer", g) == 200
    for op in ("eject", "place", "grab", "store", "open_door", None):
        assert await af._empty_arm_y(op, g) is None, op
    assert await af._empty_arm_y("move_to_printer", klemm()) is None


@pytest.mark.parametrize("feld, wert", [("needs_home", True), ("bed", "printing"), ("_hand_plate", True),
                                        ("arm", {"holding": "empty"}), ("arm", {"holding": "printed"}),
                                        ("arm", {"holding": "unknown"})])
@run
async def test_farm_zweifel_heisst_ganz_zurueck(stand, monkeypatch, feld, wert):
    arm_an(monkeypatch)
    monkeypatch.setitem(af._farm, feld, wert)
    assert await af._empty_arm_y("move_to_printer", magnet()) is None


@pytest.mark.parametrize("lage", [{"homed": "xz"}, {"homed": ""}, {"fehler": HTTPException(502, "weg")},
                                  {"y": None}])
@run
async def test_farm_lage_nicht_lesbar_heisst_ganz_zurueck(stand, monkeypatch, lage):
    arm_an(monkeypatch, **lage)
    assert await af._empty_arm_y("move_to_printer", magnet()) is None


# ── Tür: nie mit Platte ──────────────────────────────────────────────────────
@pytest.mark.parametrize("holding", ["empty", "printed", "unknown"])
@pytest.mark.parametrize("op", ["open_door", "close_door"])
@run
async def test_farm_tuer_tor_haelt_mit_platte(stand, monkeypatch, holding, op):
    gehalten = []

    async def halt(text, *a, **k):
        gehalten.append(k.get("cls"))
        raise asyncio.CancelledError
    monkeypatch.setattr(af, "_hold_until_resumed", halt)
    af._farm["arm"] = {"holding": holding}
    with pytest.raises(asyncio.CancelledError):
        await af._door_gate(op, magnet())
    assert gehalten == ["gripper_unknown" if holding == "unknown" else "gripper_full"]


@run
async def test_farm_tuer_tor_laesst_leer_und_bestandsanlagen_durch(stand, monkeypatch):
    async def halt(*a, **k):
        raise AssertionError("angehalten")
    monkeypatch.setattr(af, "_hold_until_resumed", halt)
    await af._door_gate("open_door", magnet())
    af._farm["arm"] = {"holding": "printed"}
    await af._door_gate("open_door", klemm())
    await af._door_gate("eject", magnet())
    await af._door_gate("open_door", magnet(printers=[{"id": "p", "enclosed": True,
                                                       "gcode_override": {"open_door": "G1 Y0"}}]))


def schritt(op):
    return {"type": "app_op", "value": op, "label": op}


@pytest.mark.parametrize("folge, befund", [
    (["grab", "open_door", "place"], "Tür öffnen"),
    (["grab", "close_door", "place"], "Tür schließen"),
    (["grab_magazine", "open_door"], "Tür öffnen"),
    (["eject", "close_door", "store"], "Tür schließen"),
    (["open_door", "grab", "place", "close_door"], None),
    (["eject", "store", "open_door"], None),
])
def test_start_lehnt_tuer_mit_platte_ab(folge, befund):
    seq = [schritt(o) for o in folge]
    for neu, weiter in ((seq, []), ([], seq)):
        assert start_checks.door_with_plate(neu, weiter, magnet(), None, af._macro_kind) == befund


def test_startpruefung_nur_fuer_magnet_und_drucker_mit_tuer():
    seq = [schritt("grab"), schritt("open_door")]
    assert start_checks.door_with_plate(seq, [], klemm(), None, af._macro_kind) is None
    ohne_tuer = magnet(printers=[{"id": "p", "enclosed": False, "door": None}])
    assert start_checks.door_with_plate(seq, [], ohne_tuer, None, af._macro_kind) is None


# ── Griff im Kompakt-Regal unter einer belegten Stelle ───────────────────────
def kompakt(**path):
    g = motion.apply_rack_config(motion.merge_defaults(
        {"gripper": "magnet", "holder": "compact", "storage": {"slot_gap": -14, "y_engage": 335},
         "compact_path": {"grab_out": path.get("grab_out", 0.0)}}), COMPACT)
    g = motion.expand(g)
    return cal.teach(g, "rack", {"x": 50, "y": 340, "z": 362}, rack=1, slot=1)


@pytest.mark.parametrize("hub, ok", [(12.0, True), (12.001, False), (15.0, False)])
def test_einzelgriff_hub_an_der_grenze(hub, ok):
    data = {**COMPACT, "slots": {"1-4": {"empty_plate": True, "status": "free"}}}
    text = start_checks.grab_problem(kompakt(grab_out=hub), data, "grab", 1, 5)
    assert (text is None) is ok, text
    assert start_checks.grab_problem(kompakt(grab_out=hub), data, "grab", 1, 7) is None    # darüber frei
    assert start_checks.grab_problem(kompakt(grab_out=hub), data, "grab", 1, 1) is None    # oberstes


# ── Die Sperre auf jedem Weg der Handbedienung ───────────────────────────────
@pytest.fixture
def anlage(stand, tmp_path, monkeypatch):
    monkeypatch.setattr(control, "GEOMETRY_PATH", str(tmp_path / "geo.json"))
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    with rack_store.edit() as d:
        rack_store.apply_config(d, COMPACT)
    st = {"pos": [500.0, 340.0, 100.0, 0], "homed": "xyz", "sent": []}

    class Arm:
        ip_address, port, is_active = "127.0.0.1", 7125, True

    class DB:
        def query(self, *a):
            return self

        def filter(self, *a):
            return self

        def first(self):
            return Arm()

        def all(self):
            return []

        def expire_all(self):
            pass

    async def objects(_k, _q):
        return {"toolhead": {"position": st["pos"], "homed_axes": st["homed"]},
                "idle_timeout": {"state": "Ready"}}

    async def fire(_url, script):
        st["sent"].append(script)
        return False

    async def frei(*a, **k):
        pass

    async def steht(_k):
        return True
    monkeypatch.setattr(af, "SessionLocal", lambda: DB())
    monkeypatch.setattr(DB, "close", lambda self: None, raising=False)
    monkeypatch.setattr(control, "_arm_still", steht)
    monkeypatch.setattr(control, "_arm_objects", objects)
    monkeypatch.setattr(control, "_fire_moonraker_script", fire)
    monkeypatch.setattr(control, "_assert_printer_free", frei)
    monkeypatch.setattr(af, "motion_owner", lambda *a, **k: None)
    st["db"] = DB()

    def geo(g=None):
        storage.write_json(control.GEOMETRY_PATH, g or {"gripper": "magnet", "storage": {"slot_gap": -14}})
    st["geo"] = geo
    geo()
    return st


PLATTE = [("hand", {"_hand_plate": True}), ("leer_im_greifer", {"arm": {"holding": "empty"}}),
          ("druck", {"arm": {"holding": "printed"}}), ("unbekannt", {"arm": {"holding": "unknown"}})]


def mit(lage):
    for k, v in lage.items():
        af._farm[k] = v


async def abgelehnt(aufruf, st):
    with pytest.raises(HTTPException) as e:
        await aufruf
    assert e.value.status_code == 409, e.value.detail
    assert not st["sent"]


@pytest.mark.parametrize("name, lage", PLATTE, ids=[p[0] for p in PLATTE])
@run
async def test_sperre_einzelaktion_makro_park_und_freier_gcode(anlage, name, lage):
    mit(lage)
    db = anlage["db"]
    for op in ("approach", "eject", "grab", "grab_magazine", "open_door", "close_door", "park"):
        await abgelehnt(control.run_ottoeject_op({"op": op}, db), anlage)
    for makro in ("PARK_OTTOEJECT", "OPEN_DOOR_X1C", "EJECT_FROM_P1S", "GRAB_FROM_SLOT_1"):
        if makro in control.VALID_MACROS:
            await abgelehnt(control.execute_macro(
                control.MacroExecutionRequest(macro_name=makro), db), anlage)
    for gcode in ("G1 Y91", "G90\nG1 X10 Y300 F3000", "g1y200", "G91\nG1 Y50", "PARK_OTTOEJECT",
                  "G92 Y0\nG1 Y50", "GRAB_FROM_SLOT_1"):
        with pytest.raises(HTTPException) as e:
            await control.send_klipper_gcode({"gcode": gcode}, db)
        assert e.value.status_code == 409, (gcode, e.value.detail)
    assert not anlage["sent"]


@run
async def test_sperre_laesst_den_weg_zurueck_und_zum_ziel(anlage):
    mit({"_hand_plate": True})
    db = anlage["db"]
    await control.send_klipper_gcode({"gcode": "G90\nG1 Y90"}, db)
    await control.send_klipper_gcode({"gcode": "G91\nG1 Y-40"}, db)
    r = await control.run_ottoeject_op({"op": "move_to_printer"}, db)
    zeilen = [z for z in r["script"].splitlines() if z.startswith("G1")]
    assert zeilen == ["G1 Z21 Y25 F3000", "G1 X942 F3000"], "mit Platte erst ganz zurück"
    assert len(anlage["sent"]) == 3


@run
async def test_freie_einzelaktion_ohne_platte(anlage):
    anlage["geo"](eingemessen())
    anlage["pos"] = [500.0, 200.0, 100.0, 0]
    r = await control.run_ottoeject_op({"op": "approach", "rack": 1, "slot": 3}, anlage["db"])
    assert "G1 Y200 F3000" in r["script"] and set(y_bei_quer_und_hoch(r["script"], 200)) == {200}


@run
async def test_einzelaktion_ohne_referenz_faehrt_ganz_zurueck(anlage):
    anlage["homed"] = "xz"
    r = await control.run_ottoeject_op({"op": "approach"}, anlage["db"])
    assert "G1 Y25 F3000" in r["script"]


@run
async def test_klemmgreifer_wird_nicht_gesperrt(anlage):
    anlage["geo"]({"storage": {"slot_gap": 25}})
    with rack_store.edit() as d:
        rack_store.apply_config(d, {"rack_type": "standard", "slots_per_rack": 6, "slot_height_mm": 55})
    mit({"_hand_plate": True, "arm": {"holding": "printed"}})
    await control.run_ottoeject_op({"op": "approach"}, anlage["db"])
    await control.send_klipper_gcode({"gcode": "G1 Y280"}, anlage["db"])
    assert len(anlage["sent"]) == 2


@pytest.mark.parametrize("name, lage", PLATTE, ids=[p[0] for p in PLATTE])
@run
async def test_sperre_pfeiltasten_grosse_schritte(anlage, name, lage):
    mit(lage)
    anlage["pos"] = [500.0, 50.0, 100.0, 0]
    await abgelehnt(control.jog_ottoeject({"axis": "y", "delta": 100}, anlage["db"]), anlage)
    await control.jog_ottoeject({"axis": "y", "delta": 40}, anlage["db"])     # bis 90 erlaubt
    assert anlage["sent"] == ["G90\nG1 Y90 F3000\nM400"]


@run
async def test_schritt_im_regal_merkt_vielleicht_platte(anlage):
    anlage["pos"] = [500.0, 340.0, 100.0, 0]
    r = await control.jog_ottoeject({"axis": "z", "delta": 2}, anlage["db"])
    assert r["hand_plate"] and not af.gripper_empty_known()


@pytest.mark.parametrize("name, lage", PLATTE, ids=[p[0] for p in PLATTE])
@run
async def test_sperre_anfahren_mit_platte_vor_dem_drucker(anlage, name, lage):
    """X weit weg vom Regal: Nichts setzt die Platte vorher ab."""
    mit(lage)
    anlage["pos"] = [1000.0, 340.0, 100.0, 0]
    for body in ({"key": "rack"}, {"key": "eject"}, {"key": "rack", "inside": True},
                 {"key": "door_open"}, {"key": "rack", "empty": True}):
        await abgelehnt(api.goto(body, anlage["db"]), anlage)
    r = await api.goto({"key": "move"}, anlage["db"])           # nur davor: erlaubt, aber hinten
    assert "G1 Y25 F3000" in r["script"] and hoechstes_y(r["script"], 0) == ZURUECK


@run
async def test_zurueckziehen_geht_immer_und_faehrt_nie_vor(anlage):
    mit({"_hand_plate": True, "arm": {"holding": "unknown"}})
    anlage["pos"] = [1000.0, 340.0, 100.0, 0]
    r = await api.retract(anlage["db"])
    assert [z for z in r["script"].splitlines() if z.startswith("G1")] == ["G1 Y25 F3000"]
    assert af._farm["_hand_plate"], "vor dem Drucker ist nichts abgesetzt"


def eingemessen():
    return cal.teach(kompakt(), "store_entry", {"x": 50, "y": 140, "z": 367}, rack=1, slot=1)


@run
async def test_anfahren_leer_bleibt_vorn(anlage):
    anlage["geo"](eingemessen())
    anlage["pos"] = [500.0, 200.0, 100.0, 0]
    r = await api.goto({"key": "rack", "rack": 1, "slot": 3}, anlage["db"])
    assert "G1 Y200 F3000" in r["script"] and "G1 Y25 " not in r["script"]
    assert set(y_bei_quer_und_hoch(r["script"], 200)[:4]) == {200}


@run
async def test_einzelschritt_holen_mit_platte_nicht_nach_vorn(anlage):
    """Arm hinten, Platte vielleicht dran: Schritt 1 des Holens führe auf Y280."""
    anlage["geo"](eingemessen())
    mit({"_hand_plate": True})
    anlage["pos"] = [50.0, 25.0, 100.0, 0]
    await abgelehnt(api.step({"op": "grab", "index": 0, "rack": 1, "slot": 3}, anlage["db"]), anlage)


@run
async def test_einzelschritt_holen_mit_platte_auch_aus_vorderer_lage(anlage):
    """Arm vorn (Y340, vor dem Drucker), Platte vielleicht dran: Das Script zieht erst auf Y25
    zurück und fährt dann wieder auf Y280 VOR, also quer durch die Anlage und mit Platte nach
    vorn. Der Vergleich mit der Lage vor dem Zurückziehen sieht das nicht."""
    anlage["geo"](eingemessen())
    mit({"_hand_plate": True})
    anlage["pos"] = [1000.0, 340.0, 100.0, 0]
    await abgelehnt(api.step({"op": "grab", "index": 0, "rack": 1, "slot": 3}, anlage["db"]), anlage)


@pytest.mark.parametrize("vorspann", ["MOVE_TO_PRINTER", "PLACE_ONTO_BAMBULAB_X_ONE_C"])
@run
async def test_erlaubtes_makro_oeffnet_die_sperre_nicht_fuer_eigene_fahrten(anlage, vorspann):
    """Eigener G-code: erst eine eigene Fahrt nach vorn, dann ein erlaubtes Makro. Das Makro in
    Zeile 2 darf die Prüfung der Zeile 1 nicht abschalten."""
    mit({"_hand_plate": True})
    await abgelehnt(control.send_klipper_gcode({"gcode": f"G1 X100 Y300\n{vorspann}"}, anlage["db"]), anlage)


@run
async def test_freier_gcode_ins_regal_macht_den_greifer_unklar(anlage):
    """Pfeiltasten und „Ganz hineinfahren“ merken eine mögliche Platte; freier G-code bis ins
    Fach (Y340) muss das auch, sonst gilt der Arm danach als sicher leer."""
    await control.send_klipper_gcode({"gcode": "G90\nG1 Y340 F600\nG1 Z110"}, anlage["db"])
    assert anlage["sent"] and not af.gripper_empty_known()


@run
async def test_zurueckziehen_ohne_eingemessene_hoehe_haelt_den_greifer_unklar(anlage):
    """Nicht eingemessenes Kompakt-Regal: Die Fachhöhe ist unbekannt, 5 mm Absenken beweisen
    nicht, dass die Platte liegen blieb (Arm z. B. 40 mm über der Auflage)."""
    mit({"_hand_plate": True})
    g = control._load_geometry()
    x = motion.slot_position(g, 1, 1)[0]
    assert cal.estimated_z(g, 1, 1) is not None
    anlage["pos"] = [x, 340.0, 200.0, 0]
    await api.retract(anlage["db"])
    assert not af.gripper_empty_known()


# ── Aus dem Gegenlesen: Verlassen des Fachs als eigene Fahrt ─────────────────
def im_fach(g, z_ueber=0.0, slot=3):
    x, _y, z, _ = motion.slot_position(g, 1, slot)
    return [x, 340.0, z + z_ueber, 0]


def test_abgesetzt_nur_wenn_bewiesen():
    g = eingemessen()
    x, _y, z, _ = motion.slot_position(g, 1, 3)
    assert cal.sets_down(g, {"x": x, "y": 340, "z": z})
    assert not cal.sets_down(g, {"x": x, "y": 25, "z": z})          # gar nicht im Fach
    offen = kompakt()
    offen = motion.expand(motion.apply_rack_config(motion.merge_defaults(
        {"gripper": "magnet", "holder": "compact", "storage": {"slot_gap": -14}}), COMPACT))
    x2, _y, z2, _ = motion.slot_position(offen, 1, 1)
    assert cal.estimated_z(offen, 1, 1) is not None
    assert not cal.sets_down(offen, {"x": x2, "y": 340, "z": 200})  # Höhe unbekannt


@run
async def test_anfahren_aus_dem_fach_faehrt_erst_heraus(anlage):
    g = eingemessen()
    anlage["geo"](g)
    anlage["pos"] = im_fach(g)
    mit({"_hand_plate": True})
    await api.goto({"key": "eject"}, anlage["db"])
    erst, dann = anlage["sent"]
    assert [z.split()[1][0] for z in erst.splitlines() if z.startswith("G1")] == ["Z", "Y"]
    assert "G1 Y25 F3000" in erst and "X" not in erst
    assert "X" in dann and not af._farm["_hand_plate"]


@run
async def test_faehrt_das_herausfahren_noch_bleibt_die_platte_vermerkt(anlage, monkeypatch):
    async def laeuft(_url, script):
        anlage["sent"].append(script)
        return True
    monkeypatch.setattr(control, "_fire_moonraker_script", laeuft)
    g = eingemessen()
    anlage["geo"](g)
    anlage["pos"] = im_fach(g)
    mit({"_hand_plate": True})
    await api.retract(anlage["db"])
    assert af._farm["_hand_plate"]


@pytest.mark.parametrize("holding, danach", [("unknown", True), ("printed", False), ("empty", False)])
@run
async def test_greifer_ist_leer_gilt_auch_bei_unbekannt(stand, holding, danach):
    mit({"_hand_plate": True, "arm": {"holding": holding}})
    await api.gripper_empty()
    assert af.gripper_empty_known() is danach


@run
async def test_einzelschritt_anheben_unter_einer_platte_wird_abgelehnt(anlage):
    g = eingemessen()
    g["compact_path"]["grab_out"] = 15.0
    anlage["geo"](g)
    with rack_store.edit() as d:
        d["slots"]["1-2"]["empty_plate"] = True
    anlage["pos"] = im_fach(g, -5.0)
    await abgelehnt(api.step({"op": "grab", "index": 4, "rack": 1, "slot": 3}, anlage["db"]), anlage)


# ── Jede Zeile zählt, unbekannte Befehle gelten als Fahrt nach vorn ──────────
@pytest.mark.parametrize("gcode", ["MEIN_MACRO", "G1 X10\nBED_MESH_CALIBRATE", "OTTOEJECT_HOME\nG1 Y300",
                                   "G28\nQUAD_GANTRY_LEVEL", "SET_KINEMATIC_POSITION Y=0\nG1 Y10"])
@run
async def test_unbekannte_und_nachfolgende_zeilen_mit_platte_abgelehnt(anlage, gcode):
    mit({"_hand_plate": True})
    await abgelehnt(control.send_klipper_gcode({"gcode": gcode}, anlage["db"]), anlage)


@run
async def test_harmlose_zeilen_bleiben_mit_platte_erlaubt(anlage):
    mit({"_hand_plate": True})
    await control.send_klipper_gcode(
        {"gcode": "M117 hallo\nG90\nM220 S100\nSET_VELOCITY_LIMIT ACCEL=500\nG1 X100 F3000\nM400"}, anlage["db"])
    assert len(anlage["sent"]) == 1


@pytest.mark.parametrize("delta, merkt", [(-5.0, False), (-60.0, False), (5.0, True)])
@run
async def test_pfeil_zurueck_mit_leerem_arm_merkt_keine_platte(anlage, delta, merkt):
    anlage["pos"] = [500.0, 293.0, 100.0, 0]
    r = await control.jog_ottoeject({"axis": "y", "delta": delta}, anlage["db"])
    assert r["hand_plate"] is merkt


# ── Farm, Stresstest, Trockenlauf mit einer von Hand geholten Platte ─────────
@pytest.mark.parametrize("greifer, gesperrt", [("magnet", True), ("standard", False)])
def test_start_mit_handplatte(stand, monkeypatch, greifer, gesperrt):
    monkeypatch.setattr(af, "_load_farm_geometry", lambda: motion.merge_defaults({"gripper": greifer}))
    af._farm["_hand_plate"] = True
    if gesperrt:
        with pytest.raises(HTTPException) as e:
            af.refuse_start_with_hand_plate()
        assert e.value.status_code == 409
    else:
        af.refuse_start_with_hand_plate()


@run
async def test_greif_tor_kennt_die_handplatte(stand, monkeypatch):
    gehalten = []

    async def halt(text, *a, **k):
        gehalten.append(k.get("cls"))
    monkeypatch.setattr(af, "_hold_until_resumed", halt)
    monkeypatch.setattr(af, "_load_farm_geometry", magnet)
    af._farm["_hand_plate"] = True
    await af._gripper_gate("Platte holen")
    assert gehalten == ["gripper_unknown"] and not af._farm.get("_hand_plate")


@pytest.mark.parametrize("holding, fehler", [("empty", af._RestartJob), ("printed", af._TakenByHand)])
@run
async def test_tuer_tor_abgenommene_platte_beendet_oder_wiederholt_den_job(stand, monkeypatch, holding, fehler):
    async def halt(*a, **k):
        pass
    monkeypatch.setattr(af, "_hold_until_resumed", halt)
    monkeypatch.setattr(af, "_load_farm_geometry", magnet)
    for k, v in (("_restart_job", False), ("stopping", False), ("running", True)):
        monkeypatch.setitem(af._farm, k, v)
    af._farm["arm"] = {"holding": holding, "from": "", "job_id": 1}
    with pytest.raises(fehler):
        await af._door_gate("open_door", magnet())
    assert af._farm["arm"]["holding"] == "none"


@run
async def test_zu_hoher_hub_haelt_die_farm_an_statt_den_job_zu_verwerfen(stand, monkeypatch):
    gehalten, texte = [], ["Regal 1: zu hoch", None]

    async def tor():
        return 1, 3

    async def halt(text, *a, **k):
        gehalten.append((text, k.get("cls")))

    async def greifer(_w):
        pass
    monkeypatch.setattr(af, "_magazine_gate", tor)
    monkeypatch.setattr(af, "_hold_until_resumed", halt)
    monkeypatch.setattr(af, "_gripper_gate", greifer)
    monkeypatch.setattr(af, "_load_farm_geometry", magnet)
    monkeypatch.setitem(af._farm, "geometry", None)
    monkeypatch.setattr(start_checks, "grab_problem", lambda *a: texte.pop(0))
    assert await af._grab_source(lambda g: True) == (1, 3)
    assert gehalten == [("Regal 1: zu hoch", "grab_lift")]


@pytest.mark.parametrize("folge, uebernommen", [
    (["grab", "open_door", "place"], False), (["open_door", "grab", "place"], True)])
def test_geaenderte_sequenz_mit_tuer_und_platte_wird_nicht_uebernommen(stand, monkeypatch, tmp_path,
                                                                       folge, uebernommen):
    monkeypatch.setattr(af, "SEQ_PATH", str(tmp_path / "seq.json"))
    storage.write_json(af.SEQ_PATH, {"schema_version": af.SEQ_SCHEMA_VERSION, "seq_new": [],
                                     "seq_next": [schritt(o) for o in folge]})
    monkeypatch.setitem(af._farm, "geometry", magnet())
    for k in ("_seq_door_logged", "_seq_homing_logged", "bambu_id"):
        monkeypatch.setitem(af._farm, k, None)
    assert (af._read_sequences() is not None) is uebernommen


def test_offener_drucker_und_vorstehendes_regal_begrenzen_die_freie_fahrt():
    g = motion.merge_defaults({"gripper": "magnet"})
    assert all(p["enclosed"] for p in motion.printer_list(g)) and motion.travel_y(g, 280) == 280
    vorn = copy.deepcopy(g)
    vorn["storage"]["y_engage"] = 300
    assert motion.travel_y(vorn, 280) == 300 - motion._magnet_y(vorn)[1]
    g["enclosed"] = False
    assert motion.travel_y(g, 280) == motion.travel_y(g, None) < 100


# ── Zweites Gegenlesen ───────────────────────────────────────────────────────
@run
async def test_von_hand_am_drucker_mit_tuer_ganz_zurueck(anlage):
    """Von Hand kann die Tür halb offen stehen. Hin zum Drucker und von ihm weg geht es ganz zurück,
    zwischen den Regalen bleibt der leere Arm vorn."""
    anlage["geo"](eingemessen())
    drucker = motion.printer_block(control._load_geometry())["eject"]["x"]
    anlage["pos"] = [50.0, 200.0, 100.0, 0]
    for script in ((await api.goto({"key": "eject"}, anlage["db"]))["script"],
                   (await control.run_ottoeject_op({"op": "move_to_printer"}, anlage["db"]))["script"]):
        assert re.search(r"\bY25\b", script) and "Y200" not in script
    assert "Y200" in (await control.run_ottoeject_op({"op": "approach", "rack": 1, "slot": 3}, anlage["db"]))["script"]
    af._farm["_hand_plate"] = False
    anlage["pos"] = [drucker, 200.0, 100.0, 0]
    r = await api.goto({"key": "rack", "rack": 1, "slot": 3}, anlage["db"])
    assert "G1 Y25 F3000" in r["script"] and "Y200" not in r["script"]


@run
async def test_moegliche_platte_ist_vor_der_fahrt_vermerkt(anlage, monkeypatch):
    """Bricht die Verbindung ab, fährt der Arm trotzdem ins Fach."""
    async def weg(_url, _script):
        raise HTTPException(502, "Verbindung weg")
    anlage["geo"](eingemessen())
    anlage["pos"] = [50.0, 200.0, 100.0, 0]
    monkeypatch.setattr(control, "_fire_moonraker_script", weg)
    for aufruf in (lambda: api.goto({"key": "rack", "rack": 1, "slot": 1, "inside": True}, anlage["db"]),
                   lambda: control.send_klipper_gcode({"gcode": "G1 Y340"}, anlage["db"])):
        af._farm["_hand_plate"] = False
        with pytest.raises(HTTPException) as e:
            await aufruf()
        assert e.value.status_code == 502 and not af.gripper_empty_known()


@pytest.mark.parametrize("gcode, beruehrt", [
    ("G1 Y340", True), ("G1 Y280", False), ("G1 Y280.1", True), ("G1 X10 Z5", False),
    ("G1 Y340 ; hinein\nSTORE_TO_RACK RACK=1 SLOT=1", False), ("STORE_TO_RACK RACK=1 SLOT=1\nG1 Y340", True),
    ("MOVE_TO_PRINTER\nG1 Y340", True), ("G91\nG1 Y60", True), ("G91\nG1 Y-60", False),
    ("G91\nSTORE_TO_RACK RACK=1 SLOT=1\nG1 Y60", True), ("G91\nG90\nG1 Y60", False),
    ("G92 Y0\nG1 Y60", True), ("; G1 Y340", False), ("G92 Y0\nG90\nG1 Y60", True),
    ("N10 G1 Y340", True), ("N10G1 Y340", True), ("n5 G91\nN6 G1 Y60", True), ("SET_GCODE_OFFSET Y=140\nG1 Y200", True),
    ("MEIN_MACRO", True), ("MEIN_MACRO\nSTORE_TO_RACK RACK=1 SLOT=1", False), ("M117 Hallo\nSET_VELOCITY_LIMIT", False),
    ("SET_GCODE_OFFSET Y=240 MOVE=1", True), ("SET_GCODE_OFFSET Z=0.1 MOVE=1", False), ("G2 X220 Y100 I60 J0", True), ("g3X220 Y100 I60 J0", True),
    ("N 10 G1 Y340", True), ("GET_POSITION\n# Notiz\nQUERY_ENDSTOPS", False), ("SAVE_GCODE_STATE", True),
])
def test_eigener_gcode_kann_eine_platte_beruehren(gcode, beruehrt):
    assert control._ends_touching(gcode, 100.0) is beruehrt


@pytest.mark.parametrize("gcode, y, beruehrt", [
    ("G1 Z110", 340.0, True), ("G1 Z110", None, True), ("G1 Z110", 280.0, False), ("G1 Y100", 340.0, False),
    ("G1 Y100\nG1 Z110", 340.0, False), ("G91\nG1 Y-20\nG1 Z5", 340.0, True), ("G91\nG1 Y-80\nG1 Z5", 340.0, False),
    ("G1 X100 Y200", 340.0, True), ("G28 Z\nG1 Z110", 340.0, True), ("G28\nG1 Z110", 340.0, False),
    ("G28 Y\nG1 Z110", 340.0, False), ("OTTOEJECT_HOME\nG1 X100", 340.0, False), ("G91\nG1 Y-80\nG1 Z5", None, True),
])
def test_eigener_gcode_wenn_der_arm_schon_im_fach_steht(gcode, y, beruehrt):
    assert control._ends_touching(gcode, y) is beruehrt


@run
async def test_ablegen_und_wieder_hinein_bucht_nicht_leer(anlage):
    storage.write_json(rack_store.SLOTS_PATH, {})          # Geräte-Macros gibt es nur am Original-Regal
    with rack_store.edit() as d:
        rack_store.apply_config(d, {"num_racks": 1, "slots_per_rack": 6})
    await control.send_klipper_gcode({"gcode": "STORE_TO_RACK RACK=1 SLOT=1\nG1 Y340"}, anlage["db"])
    assert anlage["sent"] and not af.gripper_empty_known()


@run
async def test_tuer_tor_nach_handfahrt_in_der_pause(stand, monkeypatch):
    """Ausgeworfen, pausiert, Pfeiltaste: Der Greifer steht auf „unbekannt“, der Druck wird
    abgenommen. Dann darf kein leeres Fach als fertig gebucht werden."""
    async def halt(*a, **k):
        pass
    monkeypatch.setattr(af, "_hold_until_resumed", halt)
    monkeypatch.setattr(af, "_load_farm_geometry", magnet)
    for k, v in (("_restart_job", False), ("stopping", False), ("running", True)):
        monkeypatch.setitem(af._farm, k, v)
    af._farm["arm"] = {"holding": "printed", "from": "", "job_id": 1}
    af.note_pause_move()
    assert af._farm["arm"]["holding"] == "unknown"
    with pytest.raises(af._TakenByHand):
        await af._door_gate("open_door", magnet())


@pytest.mark.parametrize("lage, unklar", [
    ({"arm": {"holding": "unknown"}}, True), ({"arm": {"holding": "unknown"}, "_arm_was_empty": True}, False),
    ({"arm": {"holding": "none"}}, False), ({"arm": {"holding": "printed"}}, False)])
@run
async def test_uebersicht_nennt_den_unklaren_greifer(anlage, lage, unklar):
    mit(lage)
    assert (await api.get_calibration())["gripper_unclear"] is unklar
    if unklar:
        await api.gripper_empty()
        assert (await api.get_calibration())["gripper_unclear"] is False


@run
async def test_stopp_holt_keine_platte_mehr(stand, monkeypatch):
    monkeypatch.setitem(af._farm, "stopping", True)
    with pytest.raises(RuntimeError, match="Gestoppt"):
        await af._magazine_gate()


@pytest.mark.parametrize("gcode", ["N10 G1 Y300", "N10G1 Y300", "N1 G91\nN2 G1 Y80", "SET_GCODE_OFFSET Y=250\nG1 Y50",
                                   "N 10 G1 Y300", "G2 X600 Y25 I250 J0"])
@run
async def test_zeilennummer_und_versatz_umgehen_die_sperre_nicht(anlage, gcode):
    mit({"_hand_plate": True})
    await abgelehnt(control.send_klipper_gcode({"gcode": gcode}, anlage["db"]), anlage)


@run
async def test_platte_waehrend_der_lageabfrage_sperrt_noch(anlage, monkeypatch):
    """Während die Lage gelesen wird, holt eine andere Fahrt eine Platte."""
    async def lage(_db):
        af._farm["_hand_plate"] = True
        return 100.0
    monkeypatch.setattr(control, "_arm_y", lage)
    await abgelehnt(control.send_klipper_gcode({"gcode": "G1 Y300"}, anlage["db"]), anlage)


@pytest.mark.parametrize("gcode, ok", [
    ("SET_GCODE_OFFSET Y=250", False), ("set_gcode_offset y = 0.5", False), ("SET_GCODE_OFFSET Y_ADJUST=5", False),
    ("N5 G92 Y0", False), ("G92Y0", False), ("G92", False), ("G92 F5", False), ("SET_KINEMATIC_POSITION X=0", False), ("SET_KINEMATIC_POSITION Y=0", False),
    ("SET_GCODE_OFFSET Y=0", True), ("SET_GCODE_OFFSET X=0 Y=0.0 Z=0", True), ("SET_GCODE_OFFSET Z=0.2", True),
    ("G92 E0", True), ("G92 X0", True), ("G1 Y50", True)])
@pytest.mark.parametrize("magnet", [True, False])
@run
async def test_y_nullpunkt_bleibt_beim_magnet_greifer_fest(anlage, monkeypatch, gcode, ok, magnet):
    """Der Versatz überdauert den Aufruf: Ein späteres „G1 Y50“ führe sonst auf 300."""
    monkeypatch.setattr(control, "_is_magnet", lambda: magnet)
    if ok or not magnet:
        await control.send_klipper_gcode({"gcode": gcode}, anlage["db"])
        assert len(anlage["sent"]) == 1
    else:
        await abgelehnt(control.send_klipper_gcode({"gcode": gcode}, anlage["db"]), anlage)


@pytest.mark.parametrize("trenner", ["\r", "\v", "\f", "\x1c", "\x85", "\u2028"])
@run
async def test_klipper_bekommt_dieselben_zeilen_wie_die_pruefung(anlage, trenner):
    await control.send_klipper_gcode({"gcode": f"G1 X5{trenner}M400"}, anlage["db"])
    assert anlage["sent"][0].splitlines() == ["G1 X5", "M400"] == anlage["sent"][0].split("\n")


def test_zeilennummern_zaehlen_in_der_achspruefung():
    from app.services import geometry_check as check
    assert check.script_coords("N10 G1 Y900\nN 20 G1X5") == [("y", 900.0), ("x", 5.0)]
    assert check.script_relative("N 1 G91\nN 2 G1 Y60") and not check.script_relative("N1 G90\nN2 G1 Y60")
