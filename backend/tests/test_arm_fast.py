"""Schnellere Armfahrten (geometry.fast): Holen in einem Zug, höhere Beschleunigung des
leeren Arms, kürzere Türfahrten. Ab Werk aus, und dann ist der G-code der alte."""
import asyncio
import json
import re
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

import arm_fast_cases as cases
from app.models.models import PrinterType
from app.routers import autofarm as af
from app.routers import control, system
from app.services import arm_accel
from app.services import ottoeject_motion as m

GOLDEN = json.loads((Path(__file__).parent / "fixtures" / "arm_fast_golden.json").read_text("utf-8"))
ALL_ON = {"fetch": True, "accel": True, "accel_value": 400, "door": True}
ARM = {"x": 293.0, "y": 300.0, "accel": 100.0}


def magnet(**fast):
    return {**cases.GEOMETRIES["magnet"], "fast": fast}


def grab(g, arm=ARM, rack=1, slot=2):
    return m.build_op(g, "grab", rack=rack, slot=slot, check=False, empty_arm=arm).split("\n")


def moves(lines):
    return [ln for ln in lines if ln.startswith("G1 ")]


def approach(g, arm=ARM, **kw):
    """Die Fahrten bis vor das Fach."""
    out = moves(grab(g, arm, **kw))
    return out[:next(i for i, ln in enumerate(out) if ln.endswith("F600")) - 1]


def walk(lines, x, y):
    """(Start-X, Start-Y, Ziel-X, Ziel-Y) jeder Fahrt."""
    for ln in lines:
        ziel = {a: float(v) for a, v in re.findall(r"\b([XY])(-?[\d.]+)", ln)}
        nx, ny = ziel.get("X", x), ziel.get("Y", y)
        yield x, y, nx, ny
        x, y = nx, ny


# ── Aus = unverändert ───────────────────────────────────────────────────────

@pytest.mark.parametrize("fast", [None, {}, {"fetch": False, "accel": False, "door": False},
                                  {"fetch": "true", "accel": 1, "door": "on", "accel_value": 400},
                                  "alles"])
def test_ohne_schalter_ist_der_gcode_zeile_fuer_zeile_wie_vorher(fast):
    assert cases.scripts({"fast": fast}) == GOLDEN


@pytest.mark.parametrize("name", list(cases.GEOMETRIES))
def test_bekannte_armlage_aendert_ohne_schalter_nichts(name):
    out = grab({**cases.GEOMETRIES[name], "fast": {"accel_value": 400}}, rack=1, slot=1)
    assert out == GOLDEN[f"{name} grab 1-1"]


def test_alte_und_neue_daten_sind_aus():
    assert m.expand({})["fast"] == {"fetch": False, "accel": False, "accel_value": None, "door": False}
    assert m.expand({"fast": None})["fast"]["fetch"] is False


@pytest.mark.parametrize("wert", [None, 0, 49, 1001, "400", True, float("nan")])
def test_beschleunigung_ausserhalb_der_grenzen_ist_keine(wert):
    assert m.clean_fast({"accel": True, "accel_value": wert})["accel_value"] is None
    assert not any("SET_VELOCITY" in ln for ln in grab(magnet(accel=True, accel_value=wert)))


# ── Holen in einem Zug ──────────────────────────────────────────────────────

@pytest.mark.parametrize("name", ["magnet", "compact", "compact_path"])
def test_holen_zieht_erst_zurueck_und_faehrt_dann_gemeinsam(name):
    g = {**cases.GEOMETRIES[name], "fast": {"fetch": True}}
    out = approach(g, {"x": 293.0, "y": 300.0, "accel": None}, rack=1, slot=1)
    assert out[0] == "G1 Y280 F4000"
    assert re.fullmatch(r"G1 X543 Y280 Z[\d.]+ F4000", out[1]) and len(out) == 2
    # Ab „vor dem Fach“ wie bisher
    neu, alt = grab(g, rack=1, slot=1), GOLDEN[f"{name} grab 1-1"]
    rest = lambda ls: ls[ls.index(next(ln for ln in ls if ln.endswith("F600"))) - 2:]
    assert rest(neu) == rest(alt)


def test_arm_vor_dem_regal_faehrt_nicht_erst_zurueck():
    out = approach(magnet(fetch=True), {"x": 293.0, "y": 100.0, "accel": None})
    assert len(out) == 1 and out[0].startswith("G1 X543 Y280 Z")


def test_neben_der_tuer_erst_zurueck_vor_die_front_dann_nur_x_weg():
    # Scharnier 720+355=1075, Radius 356.6, Abstand 55 → 663.4; Front 343−93 = 250
    out = approach(magnet(fetch=True), {"x": 1067.0, "y": 300.0, "accel": None})
    assert out[0] == "G1 Y250 F4000" and len(out) == 3
    assert re.fullmatch(r"G1 X663\.\d+ F4000", out[1])
    assert out[2].startswith("G1 X543 Y280 Z")


def test_nach_dem_oeffnen_steht_der_arm_bei_y0_neben_der_tuer():
    out = approach(magnet(fetch=True), {"x": 1020.0, "y": 0.0, "accel": None})
    assert out[0].startswith("G1 X663") and len(out) == 2


@pytest.mark.parametrize("x", [0, 293, 543, 700, 806, 900, 1020, 1067, 1200])
@pytest.mark.parametrize("y", [0, 25, 226, 250, 279, 280, 297, 343])
def test_quer_faehrt_der_arm_nie_vor_y280_und_nie_tiefer_in_den_drucker(x, y):
    g = magnet(fetch=True)
    before_door = m.beside_door(m.merge_defaults(g), x)
    for x0, y0, x1, y1 in walk(approach(g, {"x": float(x), "y": float(y), "accel": None}), x, y):
        assert y1 <= max(y0, 280)                       # nie weiter nach vorn als frei
        if x1 != x0:
            assert y0 <= 280 and y1 <= 280              # quer nur auf freier Linie
            if before_door and x0 > 805:
                assert x1 < x0 and y0 <= 250            # an der Tür: weg von ihr, vor der Front


def _weg(change):
    g = m.merge_defaults(magnet(fetch=True))
    change(g)
    return approach(g)


ALT = ["G1 X543 Y280 F4000", "G1 Z70 F1000"]


def test_klemm_greifer_faehrt_den_alten_weg():
    out = moves(grab({**cases.GEOMETRIES["clamp"], "fast": ALL_ON}, rack=1, slot=2))
    assert out[:2] == moves(m.build_op(cases.GEOMETRIES["clamp"], "grab", rack=1, slot=2,
                                       check=False).split("\n"))[:2]


def test_ohne_armlage_der_alte_weg():
    assert approach(magnet(fetch=True), None) == ALT


def test_drucker_ohne_gehaeuse_der_alte_weg():
    assert _weg(lambda g: g["printers"][0].update(enclosed=False)) == ALT


def test_neben_der_tuer_ohne_herleitbaren_abstand_der_alte_weg():
    arm = {"x": 1067.0, "y": 100.0, "accel": 100.0}
    for change in (lambda p: p["door"]["open"].update(x=0, d=400),       # Abstand < 0
                   lambda p: p["eject"].update(x=400)):                  # Regal jenseits des Druckers
        g = m.merge_defaults(magnet(**ALL_ON))
        change(g["printers"][0])
        at = {**arm, "x": float(g["printers"][0]["eject"]["x"])}
        assert m.beside_door(g, at["x"])
        assert approach(g, at) == ALT
        assert not any("SET_VELOCITY" in ln for ln in grab(g, at))


@pytest.mark.parametrize("lage", [
    {}, {"homed_axes": "xy", "position": [1, 2, 3]}, {"homed_axes": "xyz"},
    {"homed_axes": "xyz", "position": [float("nan"), 2, 3]}, {"homed_axes": "xyz", "position": ["a", 2]},
])
def test_unbekannte_lage(lage):
    assert m.arm_from_toolhead(lage) is None


def test_lage_aus_klipper():
    th = {"homed_axes": "xyz", "position": [12.5, 40, 3, 0], "max_accel": 3000}
    assert m.arm_from_toolhead(th) == {"x": 12.5, "y": 40.0, "accel": 3000.0}
    assert m.arm_from_toolhead({**th, "max_accel": None})["accel"] is None


def test_eigener_gcode_bleibt_unberuehrt():
    g = {**magnet(**ALL_ON), "gcode_override": {"grab": "G1 X{rack_x} F100"}}
    assert grab(g) == ["G90", "M220 S100", "G1 X543 F100", "M400"]


def test_magazin_griff_bleibt():
    g = {**magnet(**ALL_ON), "magazine": True}
    a = m.build_op(g, "grab_magazine", rack=1, check=False, empty_arm=ARM).split("\n")
    assert a == GOLDEN["magnet grab_magazine 1-"]


def test_achspruefung_laeuft_ueber_den_neuen_weg():
    g = {**magnet(fetch=True), "machine_limits": {"x": 500, "y": 400, "z": 400}}
    with pytest.raises(ValueError):
        m.build_op(g, "grab", rack=1, slot=2, empty_arm=ARM)


# ── Beschleunigung ──────────────────────────────────────────────────────────

def test_beschleunigung_nur_um_die_reisefahrt():
    out = grab(magnet(**ALL_ON), {"x": 1067.0, "y": 300.0, "accel": 100.0})
    i = out.index("SET_VELOCITY_LIMIT ACCEL=400 ; printloom-accel old=100")
    assert out[i + 1].startswith("G1 X543 Y280 Z") and out[i + 2] == "M400"
    assert out[i + 3] == "SET_VELOCITY_LIMIT ACCEL=100 ; printloom-accel-reset"
    assert sum("SET_VELOCITY" in ln for ln in out) == 2
    assert moves(out[:i]) == ["G1 Y250 F4000", moves(out[:i])[1]]      # ohne: Rückzug und Tür


def test_beschleunigung_ohne_gemeinsamen_zug_nur_bei_freiem_start():
    g = magnet(accel=True, accel_value=400)
    frei = grab(g, {"x": 293.0, "y": 100.0, "accel": 100.0})
    assert frei[frei.index("G1 X543 Y280 F4000") - 1].startswith("SET_VELOCITY_LIMIT ACCEL=400")
    for arm in ({"x": 293.0, "y": 300.0, "accel": 100.0},      # im Fach
                {"x": 1020.0, "y": 0.0, "accel": 100.0}):      # an der Tür
        assert not any("SET_VELOCITY" in ln for ln in grab(g, arm))


@pytest.mark.parametrize("alt", [None, 400.0, 3000.0])
def test_beschleunigung_nie_ohne_alten_wert_und_nie_langsamer(alt):
    assert not any("SET_VELOCITY" in ln for ln in grab(magnet(**ALL_ON), {**ARM, "accel": alt}))


@pytest.mark.parametrize("name", ["magnet", "compact", "compact_path"])
def test_beschleunigung_auch_am_kompakt_regal(name):
    out = grab({**cases.GEOMETRIES[name], "fast": ALL_ON}, rack=1, slot=1)
    assert sum("SET_VELOCITY" in ln for ln in out) == 2


@pytest.mark.parametrize("op", ["store", "eject", "place", "move_to_printer", "open_door", "close_door"])
def test_andere_fahrten_beschleunigen_nie(op):
    out = m.build_op(magnet(**ALL_ON), op, rack=1, slot=2, check=False, empty_arm=ARM)
    assert "SET_VELOCITY" not in out


# ── Tür ─────────────────────────────────────────────────────────────────────

def _ohne_f(lines):
    return [re.sub(r" F\d+$", "", ln) for ln in lines]


@pytest.mark.parametrize("op,geaendert", [
    ("open_door", {"G1 Z85 F3000", "G1 X720 Y280 F4000"}),
    ("close_door", {"G1 Z85 F3000", "G1 X1065 Y0 F4000", "G1 X815 Y119 F4000"}),
])
def test_tuer_nur_der_vorschub_freier_abschnitte(op, geaendert):
    neu = m.build_op(magnet(door=True), op, check=False).split("\n")
    alt = GOLDEN[f"magnet {op} -"]
    assert _ohne_f(neu) == _ohne_f(alt)                 # derselbe Weg
    assert {a for a, b in zip(neu, alt) if a != b} == geaendert


def test_tuer_mit_klemm_greifer_unveraendert():
    g = {**cases.GEOMETRIES["clamp"], "fast": ALL_ON}
    for op in ("open_door", "close_door"):
        assert m.build_op(g, op, check=False).split("\n") == GOLDEN[f"clamp {op} -"]


# ── Zurücksetzen ────────────────────────────────────────────────────────────

SCRIPT = ("SET_VELOCITY_LIMIT ACCEL=400 ; printloom-accel old=100\nG1 X1 F4000\nM400\n"
          "SET_VELOCITY_LIMIT ACCEL=100 ; printloom-accel-reset")
RESET = "SET_VELOCITY_LIMIT ACCEL=100"


@pytest.fixture
def geraet(monkeypatch):
    """Nachgestelltes Moonraker: `antworten` je Aufruf (Status oder Ausnahme), sonst 200."""
    d = SimpleNamespace(scripts=[], antworten=[], notaus=False, merker=[])

    class Client:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json=None):
            d.scripts.append(json["script"])
            d.merker.append(arm_accel.pending())
            a = d.antworten.pop(0) if d.antworten else 200
            if callable(a):
                a = a()
            if isinstance(a, BaseException):
                raise a
            return SimpleNamespace(status_code=a, text="boom", json=lambda: {"error": {"message": "boom"}})

    klipper = SimpleNamespace(ip_address="127.0.0.1", port=1, device_type=PrinterType.KLIPPER)

    class Query:
        def filter(self, *a):
            return self

        def first(self):
            return klipper

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    monkeypatch.setattr(af, "SessionLocal", lambda: SimpleNamespace(query=lambda *a: Query(), close=lambda: None))
    monkeypatch.setattr(control, "notaus_aktiv", lambda db: d.notaus)
    monkeypatch.setattr(af, "_load_farm_geometry", lambda: m.merge_defaults({}))
    monkeypatch.setitem(af._farm, "needs_home", False)
    monkeypatch.setitem(af._farm, "_restart_job", False)
    monkeypatch.setattr(af, "_persist_state", lambda: True)
    Path(arm_accel.PATH).unlink(missing_ok=True)
    yield d
    Path(arm_accel.PATH).unlink(missing_ok=True)


def fahre(script=SCRIPT):
    asyncio.run(af._do_macro(script))


def test_gelungene_fahrt_hinterlaesst_keinen_merker(geraet):
    fahre()
    assert geraet.merker == [True]                     # vor dem Senden gemerkt
    assert not arm_accel.pending() and len(geraet.scripts) == 1


@pytest.mark.parametrize("fehler,erwartet", [
    (400, RuntimeError), (httpx.ReadTimeout("t"), RuntimeError),
    (httpx.ConnectError("c"), RuntimeError), (asyncio.CancelledError(), asyncio.CancelledError),
])
def test_nach_jedem_abbruch_wird_zurueckgesetzt(geraet, fehler, erwartet):
    geraet.antworten = [fehler]
    with pytest.raises(erwartet):
        fahre()
    assert geraet.scripts[1] == RESET and not arm_accel.pending()


def test_nach_neustart_zuerst_zuruecksetzen(geraet):
    arm_accel.prepare(SCRIPT)                           # App starb während der Fahrt
    fahre("G1 X5 F600")
    assert geraet.scripts[0] == RESET and "G1 X5" in geraet.scripts[1]
    assert not arm_accel.pending()


@pytest.mark.parametrize("antwort", [400, httpx.ConnectError("c")])
def test_ohne_zuruecksetzen_keine_fahrt(geraet, antwort):
    arm_accel.prepare(SCRIPT)
    geraet.antworten = [antwort, antwort]
    with pytest.raises(RuntimeError, match="Beschleunigung"):
        fahre("G1 X5 F600")
    assert geraet.scripts == [RESET] and arm_accel.pending()


def test_im_notaus_wird_nichts_gesendet_der_merker_bleibt(geraet):
    def post_dann_notaus():
        geraet.notaus = True
        return httpx.ReadTimeout("t")

    geraet.antworten = [post_dann_notaus]
    with pytest.raises(RuntimeError):
        fahre()
    assert len(geraet.scripts) == 1 and arm_accel.pending()
    with pytest.raises(RuntimeError, match="Gestoppt"):
        fahre("G1 X5 F600")
    assert len(geraet.scripts) == 1


def test_merker_nicht_speicherbar_faehrt_ohne_erhoehung(geraet, monkeypatch):
    def voll(*a):
        raise OSError("voll")

    monkeypatch.setattr(arm_accel.storage, "write_json", voll)
    fahre()
    assert "SET_VELOCITY" not in geraet.scripts[0] and "G1 X1" in geraet.scripts[0]


def test_eigenes_set_velocity_limit_bleibt_unberuehrt(geraet):
    fahre("SET_VELOCITY_LIMIT ACCEL=900\nG1 X1 F600")
    assert not arm_accel.pending() and "ACCEL=900" in geraet.scripts[0]


def _hand(script=SCRIPT):
    return asyncio.run(control._fire_moonraker_script("http://127.0.0.1:1/printer/gcode/script", script))


def test_handfahrt_setzt_bei_fehler_zurueck(geraet):
    geraet.antworten = [400]
    with pytest.raises(Exception, match="boom"):
        _hand()
    assert geraet.scripts[1] == RESET and not arm_accel.pending()


def test_handfahrt_die_noch_laeuft_behaelt_den_merker(geraet):
    geraet.antworten = [httpx.ReadTimeout("t")]
    assert _hand() is True and arm_accel.pending()
    assert _hand("G1 X5") is False
    assert geraet.scripts[1] == RESET and not arm_accel.pending()


# ── Wann die Lage gelesen wird ──────────────────────────────────────────────

@pytest.mark.parametrize("aendern,erwartet", [
    (None, True), ("aus", False), ("leer_unbekannt", False), ("needs_home", False), ("andere_op", False),
])
def test_farm_liest_die_lage_nur_bei_sicher_leerem_referenziertem_arm(geraet, monkeypatch, aendern, erwartet):
    gefragt = []

    async def toolhead(klipper):
        gefragt.append(1)
        return {"homed_axes": "xyz", "position": [1, 2, 3, 0], "max_accel": 100}

    monkeypatch.setattr(control, "_toolhead", toolhead)
    monkeypatch.setattr(af, "gripper_empty_known", lambda: aendern != "leer_unbekannt")
    monkeypatch.setitem(af._farm, "needs_home", aendern == "needs_home")
    g = m.merge_defaults(magnet(fetch=aendern != "aus"))
    arm = asyncio.run(af._empty_arm("store" if aendern == "andere_op" else "grab", g))
    assert (arm is not None) is erwartet and bool(gefragt) is erwartet


# ── Speichern und Sicherung ─────────────────────────────────────────────────

def test_sicherung_schaltet_nie_ein():
    value, note = system._prepare_section("geometry", {"fast": dict(ALL_ON)})
    assert value["fast"] == {"fetch": False, "accel": False, "accel_value": 400.0, "door": False}
    assert "Schnellere Armfahrten" in note
    assert system._prepare_section("geometry", {"racks": 1}) == ({"racks": 1}, None)


def test_speichern_lehnt_werte_ausserhalb_ab(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    monkeypatch.setattr(control, "GEOMETRY_PATH", str(tmp_path / "g.json"))
    client = TestClient(app)
    rev = client.get("/api/control/ottoeject/geometry").json()["revision"]
    head = {"If-Match": rev, "Sec-Printloom-Client": "test"}
    zu_hoch = {"fast": {"accel": True, "accel_value": 5000}}
    assert client.put("/api/control/ottoeject/geometry", json=zu_hoch, headers=head).status_code == 422
    r = client.put("/api/control/ottoeject/geometry", json={"fast": {"fetch": True}}, headers=head)
    assert r.status_code == 200
    assert client.get("/api/control/ottoeject/geometry").json()["geometry"]["fast"]["fetch"] is True
