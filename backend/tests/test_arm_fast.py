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


def test_gehaeuse_ohne_tuer_block_erst_vor_die_front():
    g = m.merge_defaults(magnet(**ALL_ON))
    g["printers"][0].pop("door")
    at = {"x": 1067.0, "y": 300.0, "accel": 100.0}
    assert approach(g, at)[0] == "G1 Y250 F4000"
    assert approach(g, {**at, "x": 293.0, "y": 100.0})[0].startswith("G1 X543 Y280 Z")   # am Regal wie gehabt
    off = m.merge_defaults(magnet(accel=True, accel_value=400))
    off["printers"][0].pop("door")
    assert not any("SET_VELOCITY" in ln for ln in grab(off, {**at, "y": 100.0}))


def test_handfahrt_nimmt_fast_aus_dem_gespeicherten_stand(monkeypatch):
    monkeypatch.setattr(control, "_rack_config", lambda: None)
    for stored in ({"fetch": True}, {}):
        monkeypatch.setattr(control, "_load_geometry", lambda: m.merge_defaults({"fast": stored}))
        geom = control._geometry_from_request({"geometry": magnet(**(ALL_ON if not stored else {}))})
        assert m.clean_fast(geom["fast"]) == m.clean_fast(stored)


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
    ("open_door", {"G1 X720 Y280 F4000"}),
    ("close_door", {"G1 X1065 Y0 F4000", "G1 X815 Y119 F4000"}),
])
def test_tuer_nur_der_vorschub_freier_abschnitte(op, geaendert):
    neu = m.build_op(magnet(door=True), op, check=False).split("\n")
    alt = GOLDEN[f"magnet {op} -"]
    assert _ohne_f(neu) == _ohne_f(alt)                 # derselbe Weg
    assert {a for a, b in zip(neu, alt) if a != b} == geaendert
    assert next(ln for ln in neu if ln.startswith("G1 Z")) == "G1 Z85 F1000"   # Arm womöglich im Drucker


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
    d = SimpleNamespace(scripts=[], antworten=[], notaus=False, merker=[], accel=[])

    class Client:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url):
            # Moonrakers Antwortform; ohne Eintrag nicht lesbar
            if not d.accel:
                return SimpleNamespace(status_code=503, json=lambda: {})
            v = d.accel.pop(0)
            body = {"result": {"status": {"toolhead": {"max_accel": v}}}}
            return SimpleNamespace(status_code=200, json=lambda: body)

        async def post(self, url, json=None):
            d.scripts.append(json["script"])
            d.merker.append(arm_accel.pending())
            a = d.antworten.pop(0) if d.antworten else 200
            if callable(a):
                a = a()
            if isinstance(a, BaseException):
                raise a
            return SimpleNamespace(status_code=a, text="boom", json=lambda: {"error": {"message": "boom"}})

    klipper = SimpleNamespace(ip_address="127.0.0.1", port=1, device_type=PrinterType.KLIPPER, is_active=True)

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

    async def steht(klipper):
        return True

    monkeypatch.setattr(control, "_arm_still", steht)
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


def test_sicherung_schaltet_tuer_und_bett_nie_ein():
    value, note = system._prepare_section("settings", {"door_bed_parallel": True, "poll_interval": 9})
    assert value == {"door_bed_parallel": False, "poll_interval": 9}
    assert "Bett senken" in note
    assert system._prepare_section("settings", {"door_bed_parallel": False})[1] is None


def test_profil_schaltet_tuer_und_bett_nie_ein(tmp_path, monkeypatch):
    from app.services import farm_settings, profiles
    monkeypatch.setattr(farm_settings, "PATH", str(tmp_path / "settings.json"))
    out = profiles.apply_profile({"settings": {"door_bed_parallel": True, "poll_interval": 9}})
    saved = farm_settings.read_checked()
    assert saved["door_bed_parallel"] is False and saved["poll_interval"] == 9
    assert out["_hints"] == [profiles.DOOR_BED_OFF]
    assert "_hints" not in profiles.apply_profile({"settings": {"poll_interval": 9}})


# ── Offener Merker: der erhöhte Wert ist nie der alte ───────────────────────

def _merker():
    return json.loads(Path(arm_accel.PATH).read_text("utf-8"))


RAISED = SCRIPT.replace("ACCEL=400 ; printloom-accel old=100", "ACCEL=600 ; printloom-accel old=400")


def test_offener_merker_wird_nie_ueberschrieben(geraet):
    arm_accel.prepare(SCRIPT)
    out, nr = arm_accel.prepare(RAISED)
    assert _merker()["old"] == 100 and nr is None
    assert "SET_VELOCITY" not in out and "G1 X1" in out


def test_antwort_einer_frueheren_fahrt_loescht_den_neueren_merker_nicht(geraet):
    _, erste = arm_accel.prepare(SCRIPT)
    Path(arm_accel.PATH).unlink()                       # inzwischen zurückgesetzt
    arm_accel.prepare(SCRIPT)                           # nächste Fahrt
    arm_accel.done(erste)
    assert arm_accel.pending()


@pytest.fixture
def lage(geraet, monkeypatch):
    """Sicher leerer Arm; das Gerät in Moonrakers Antwortform."""
    z = SimpleNamespace(tempo=0.0, m400=200, gesendet=[], dabei=None, konfig=400.0)

    async def objects(klipper, query):
        if z.dabei:
            z.dabei()
        return {"configfile": {"settings": {"printer": {"max_accel": z.konfig}}},
                "toolhead": {"homed_axes": "xyz", "position": [293.0, 100.0, 70.0, 0.0], "max_accel": 400.0},
                "motion_report": {"live_position": [293.0, 100.0, 70.0, 0.0], "live_velocity": z.tempo,
                                  "live_extruder_velocity": 0.0}}

    async def post(self, url, json=None):
        z.gesendet.append(json["script"])
        if isinstance(z.m400, BaseException):
            raise z.m400
        return SimpleNamespace(status_code=z.m400)

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setattr(control, "_arm_objects", objects)
    monkeypatch.setattr(af, "gripper_empty_known", lambda: True)
    return z


def _arm(fast=ALL_ON):
    return asyncio.run(af._empty_arm("grab", m.merge_defaults(magnet(**fast))))


def test_stehender_arm_wird_gelesen(lage):
    assert _arm() == {"x": 293.0, "y": 100.0, "accel": 400.0}
    assert lage.gesendet == ["M400"]


def test_bei_offenem_merker_gilt_der_gelesene_wert_nicht_als_alter(lage):
    arm_accel.prepare(SCRIPT)
    assert _arm()["accel"] is None


@pytest.mark.parametrize("aendern", [
    {"tempo": 66.0}, {"tempo": None}, {"m400": 400}, {"m400": httpx.ReadTimeout("läuft")}])
def test_arm_der_nicht_sicher_steht_hat_keine_lage(lage, aendern):
    for k, v in aendern.items():
        setattr(lage, k, v)
    assert _arm() is None
    assert asyncio.run(af._empty_arm_y("move_to_printer", m.merge_defaults(magnet(**ALL_ON)))) is None


@pytest.mark.parametrize("was", ["handfahrt", "needs_home", "greifer"])
def test_aenderung_waehrend_des_lesens_verwirft_die_lage(lage, monkeypatch, was):
    def dabei():
        if was == "handfahrt":
            monkeypatch.setattr(af, "_hand_moves", af._hand_moves + 1)
        elif was == "needs_home":
            monkeypatch.setitem(af._farm, "needs_home", True)
        else:
            monkeypatch.setattr(af, "gripper_empty_known", lambda: False)

    lage.dabei = dabei
    assert _arm() is None


def test_handfahrt_und_farm_lesen_ueber_dieselbe_funktion(lage, monkeypatch):
    monkeypatch.setitem(af._farm, "needs_home", True)
    assert _arm() is None and not lage.gesendet
    assert not hasattr(control, "_empty_arm")           # keine zweite Fassung


# ── Nach dem Warten aufs Zurücksetzen erneut prüfen ─────────────────────────

def _waehrend_reset(geraet, was, monkeypatch):
    """Der erste Aufruf ist das Zurücksetzen; währenddessen ändert sich etwas."""
    def antwort():
        if was == "notaus":
            geraet.notaus = True
        elif was == "besitz":
            monkeypatch.setitem(af._farm, "_returning", True)
        else:
            monkeypatch.setattr(af, "_hand_moves", af._hand_moves + 1)
        return 200

    arm_accel.prepare(SCRIPT)
    geraet.antworten = [antwort]


def _macro():
    klipper_url = "http://127.0.0.1:1"
    request = SimpleNamespace(macro_name=sorted(control.VALID_MACROS - control.BAMBU_PRINTER_MACROS
                                                - control.OLD_RACK_MACROS)[0])
    return klipper_url, request


@pytest.mark.parametrize("was", ["notaus", "besitz", "hand"])
@pytest.mark.parametrize("weg", ["farm", "hand", "macro"])
def test_nach_dem_zuruecksetzen_wird_neu_geprueft(geraet, monkeypatch, weg, was):
    monkeypatch.setattr(af, "motion_owner",
                        lambda **kw: "belegt" if af._farm.get("_returning") else None)
    monkeypatch.setattr(control, "_klipper",
                        lambda *a, **k: SimpleNamespace(ip_address="127.0.0.1", port=1))
    monkeypatch.setattr(control, "_assert_free_way", lambda *a, **k: None)
    monkeypatch.setattr(control, "_load_geometry", lambda: m.merge_defaults({}))
    monkeypatch.setattr(af, "hand_plate", lambda *a, **k: None)
    monkeypatch.setitem(af._farm, "_returning", False)
    _waehrend_reset(geraet, was, monkeypatch)
    with pytest.raises((RuntimeError, control.HTTPException)):
        if weg == "farm":
            fahre("G1 X5 F600")
        elif weg == "hand":
            _hand("G1 X5 F600")
        else:
            asyncio.run(control.execute_macro(_macro()[1], db=None))
    assert geraet.scripts == [RESET]                    # zurückgesetzt, aber keine Fahrt


def test_handfahrt_waehrend_eine_position_verrechnet_wird_wird_abgelehnt(lage, monkeypatch, tmp_path):
    """Zwischen Lesen und Senden bewegt jemand den Arm: Das Script gilt nicht mehr."""
    gesendet = []

    async def senden(*a, **k):
        gesendet.append(a)

    monkeypatch.setattr(control, "_assert_free_way",
                        lambda *a, **k: monkeypatch.setattr(af, "_hand_moves", af._hand_moves + 1))
    monkeypatch.setattr(control, "_send_script", senden)
    monkeypatch.setattr(control, "_geometry_from_request", lambda r: m.merge_defaults(magnet(**ALL_ON)))
    monkeypatch.setattr(control, "_rack_config", lambda: None)
    monkeypatch.setattr(control.start_checks, "grab_problem", lambda *a, **k: None)
    monkeypatch.setattr(control, "_klipper", lambda *a, **k: SimpleNamespace(is_active=True))
    with pytest.raises(control.HTTPException) as e:
        asyncio.run(control.run_ottoeject_op({"op": "grab", "rack": 1, "slot": 2}, db=None))
    assert e.value.detail == control.ARM_MOVED and not gesendet



# ── Aus = altes Lesen ───────────────────────────────────────────────────────

@pytest.mark.parametrize("fast", [{}, {"door": True}])
def test_ohne_holen_und_beschleunigen_wird_wie_vorher_gelesen(lage, monkeypatch, fast):
    """Kein M400, kein motion_report: auch ein fahrender Arm wird wie bisher gelesen."""
    lage.tempo = 66.0
    gefragt = []

    async def toolhead(klipper):
        gefragt.append(1)
        return {"homed_axes": "xyz", "position": [293.0, 100.0, 70.0, 0.0]}

    monkeypatch.setattr(control, "_toolhead", toolhead)
    monkeypatch.setattr(control, "_klipper", lambda *a, **k: SimpleNamespace(is_active=True))
    g = m.merge_defaults(magnet(**fast))
    assert asyncio.run(af._empty_arm_y("move_to_printer", g)) == 100.0
    assert asyncio.run(control._empty_y(None, "approach", g)) == 100.0
    assert not lage.gesendet and len(gefragt) == 2


@pytest.mark.parametrize("tempi,erwartet", [([66.0, 0.0], True), ([66.0, 66.0, 0.0], False)])
def test_bei_tempo_wird_genau_einmal_nachgelesen(lage, monkeypatch, tempi, erwartet):
    rest = list(tempi)

    async def objects(klipper, query):
        if query == "motion_report":
            return {"motion_report": {"live_velocity": rest.pop(0)}}
        return {"configfile": {"settings": {"printer": {"max_accel": 400.0}}},
                "toolhead": {"homed_axes": "xyz", "position": [293.0, 100.0, 70.0, 0.0], "max_accel": 400.0}}

    monkeypatch.setattr(control, "_arm_objects", objects)
    assert (_arm() is not None) is erwartet
    assert len(tempi) - len(rest) == 2


# ── Merker: unlesbar, fremder Wert, laufende Fahrt ──────────────────────────

URL = "http://127.0.0.1:1/printer/gcode/script"


@pytest.mark.parametrize("inhalt", ["{kaputt", "{}", '{"old": 0}', '{"old": "x"}', "[1]", "",
                                    '{"old": 1', '{"old": null, "nr": "x"}', '{"old": 1' + "0" * 400 + "}"])
def test_unlesbarer_merker_meldet_den_ausweg_und_bleibt(geraet, inhalt):
    Path(arm_accel.PATH).write_text(inhalt, "utf-8")
    with pytest.raises(arm_accel.BrokenNote, match="Fortsetzen"):
        asyncio.run(arm_accel.restore(URL))
    assert arm_accel.pending() and not geraet.scripts


@pytest.mark.parametrize("gemeldet,gesendet", [
    ([400.0], [RESET]),                    # unsere Erhöhung
    ([100.0, 100.0], ["M400"]),            # schon zurück
    ([50.0, 50.0], ["M400"]),              # kleiner: bleibt
    ([900.0, 900.0], ["M400"]),            # anderer Wert von Hand: nie überschreiben
    ([100.0, 400.0], ["M400", RESET]),     # Fahrt lief noch, danach erhöht
])
def test_fremden_wert_nicht_ueberschreiben(geraet, gemeldet, gesendet):
    arm_accel.prepare(SCRIPT)
    geraet.accel = list(gemeldet)
    asyncio.run(arm_accel.restore(URL))
    assert geraet.scripts == gesendet and not arm_accel.pending()


@pytest.mark.parametrize("gemeldet,gesendet", [([400.0, 400.0], ["M400", RESET]), ([80.0, 80.0], ["M400"])])
def test_alter_merker_ohne_neuen_wert(geraet, gemeldet, gesendet):
    Path(arm_accel.PATH).write_text('{"old": 100, "nr": "a"}', "utf-8")
    geraet.accel = list(gemeldet)
    asyncio.run(arm_accel.restore(URL))
    assert geraet.scripts == gesendet and not arm_accel.pending()


def test_laufende_fahrt_bucht_nichts(geraet, monkeypatch):
    arm_accel.prepare(SCRIPT)
    geraet.antworten = [httpx.ReadTimeout("läuft")]
    gebucht = []
    monkeypatch.setattr(af, "motion_owner", lambda **kw: None)
    monkeypatch.setattr(control, "_klipper",
                        lambda *a, **k: SimpleNamespace(ip_address="127.0.0.1", port=1))
    for name in ("hand_plate", "hand_store", "set_hand_plate"):
        monkeypatch.setattr(af, name, lambda *a, _n=name, **k: gebucht.append(_n))
    with pytest.raises(control.HTTPException) as e:
        asyncio.run(control._send_script(None, "G1 X5 F600", "store", "1-1", True, True))
    assert e.value.status_code == 409 and e.value.detail == arm_accel.STILL_MOVING
    assert not gebucht and geraet.scripts == [RESET] and arm_accel.pending()


@pytest.mark.parametrize("zustand,wert,geloescht", [
    ("ready", 100.0, True), ("ready", 400.0, False), ("startup", 100.0, False)])
def test_fortsetzen_loescht_den_merker_nur_nach_bestaetigtem_neustart(monkeypatch, zustand, wert, geloescht):
    from app.services.moonraker import MoonrakerAPI
    Path(arm_accel.PATH).write_text("{kaputt", "utf-8")
    arm = SimpleNamespace(name="arm", is_active=False)

    class DB:
        def query(self, *a):
            return self

        def filter(self, *a):
            return self

        def all(self):
            return [arm]

        def add(self, d):
            pass

        def commit(self):
            pass

    async def restart(self):
        return True

    async def get(klipper, path):
        return SimpleNamespace(json=lambda: {"result": {"state": zustand}})

    async def objects(klipper, query):
        return {"toolhead": {"max_accel": wert}, "configfile": {"settings": {"printer": {"max_accel": 100.0}}}}


    monkeypatch.setattr(MoonrakerAPI, "__init__", lambda self, d: None)
    monkeypatch.setattr(MoonrakerAPI, "firmware_restart", restart)
    monkeypatch.setattr(control, "_moonraker_get", get)
    monkeypatch.setattr(control, "_arm_objects", objects)
    monkeypatch.setattr(control, "_RESTART_WAIT_S", 0.03)
    monkeypatch.setattr(control, "_RESTART_POLL_S", 0.01)
    try:
        assert asyncio.run(control.resume_operations(db=DB()))["success"]
        assert arm_accel.pending() is not geloescht and arm.is_active
    finally:
        Path(arm_accel.PATH).unlink(missing_ok=True)


@pytest.mark.parametrize("fast,gewarnt", [({}, False), ({"door": True}, False), ({"fetch": True}, True)])
def test_trockenlauf_sagt_wenn_gefahren_anders_werden_kann(monkeypatch, fast, gewarnt):
    monkeypatch.setattr(af, "_load_farm_geometry", lambda: m.merge_defaults(magnet(**fast)))
    out = asyncio.run(af.dry_run({"which": "both"}))
    assert any(w["code"] == "fast_path" for w in out["warnings"]) is gewarnt


@pytest.mark.parametrize("konfig,erwartet", [(100.0, 100.0), (500.0, 400.0), (None, None)])
def test_alter_wert_nie_ueber_der_klipper_konfiguration(lage, konfig, erwartet):
    """Fehlt der Merker, während noch 400 anliegen, darf 400 nicht als alter Wert gelten."""
    lage.konfig = konfig
    assert _arm()["accel"] == erwartet


# ── Gemischte Regale (Zufallstest B-1, B-1b) ────────────────────────────────

GEMISCHT = {"num_racks": 2, "slots_per_rack": 6, "magazine_slot": 7, "rack_type": "standard",
            "rack_overrides": {"2": {"rack_type": "compact", "slots_per_rack": 20, "magazine_slot": 0}}}


def _gemischt(**fast):
    g = m.merge_defaults(magnet(**fast))
    g["rack_geo"] = {**g["rack_geo"], "2": {**g["rack_geo"]["2"], "first_z": 345, "slot_gap": -14}}
    return m.apply_rack_config(g, GEMISCHT)


@pytest.mark.parametrize("fast", [{"fetch": True}, {"accel": True, "accel_value": 400}])
@pytest.mark.parametrize("rack", [1, 2])
def test_holen_bei_gemischten_regalen(fast, rack):
    g = _gemischt(**fast)
    assert "G1 " in m.build_op(g, "grab", rack=rack, slot=2, empty_arm={**ARM, "y": 100.0})


@pytest.mark.parametrize("rack", [1, 2])
def test_fach_anfahren_bei_gemischten_regalen(rack):
    assert "G1 Y100 " in m.build_op(_gemischt(), "approach", rack=rack, slot=2, empty_y=100.0)


def test_bei_gemischten_regalen_zaehlt_das_vorderste_fach_aller_regale():
    g = _gemischt(fetch=True)
    g["rack_geo"]["2"]["y_engage"] = 200                  # Regal 2 steht weiter vorn
    halt = m.slot_position(g, 2, 1)[1] - m._magnet_y(g)[1]
    out = m.build_op(g, "grab", rack=1, slot=2, check=False, empty_arm=ARM).split("\n")
    assert next(ln for ln in moves(out) if " Z" in ln).split()[2] == f"Y{m._n(halt)}"


# ── Wartezeit der Bettfahrt (B-5) ───────────────────────────────────────────

@pytest.mark.parametrize("feed,sekunden", [(3000, 8.12), (600, 28.6), (300, 54.2), (60, 259.0)])
def test_bettfahrt_wartet_so_lange_wie_sie_dauert(monkeypatch, feed, sekunden):
    gewartet, echt = [], asyncio.sleep

    async def schlaf(s):
        gewartet.append(s)
        await echt(0)

    async def nichts(*a, **k):
        return None

    monkeypatch.setattr(asyncio, "sleep", schlaf)
    monkeypatch.setattr(af, "_bed_move_gate", nichts)
    monkeypatch.setattr(af, "_assert_may_command_printer", lambda w: None)
    monkeypatch.setattr(af.printer_link, "send_gcode", lambda d, g: True)
    monkeypatch.setitem(af._farm, "stopping", False)
    monkeypatch.setitem(af._farm, "paused", False)
    asyncio.run(af._exec_step({"type": "bambu_move", "z": 200, "feed": feed}, {"id": 1, "slot": "1-1"},
                              SimpleNamespace(id=2), False, 1, 0, []))
    assert sekunden <= sum(s for s in gewartet if s == 0.5) < sekunden + 0.6


# ── Defekte Schrittdauer (B-6) ──────────────────────────────────────────────

@pytest.mark.parametrize("feld,wert", [("value", []), ("value", {}), ("seconds", 10**400),
                                       ("seconds", float("nan")), ("extra", float("nan"))])
def test_defekte_schrittdauer_bricht_nichts(feld, wert):
    from app.services import step_times
    s = {"type": "app_op", "value": "eject", "label": "A", "start_s": 0, "seconds": 5, "wait_s": 0, feld: wert}
    record = {"total_s": 5, "wait_s": 0, "complete": True, "steps": [s]}
    Path(step_times.PATH).parent.mkdir(parents=True, exist_ok=True)
    Path(step_times.PATH).write_text(json.dumps({"changes": [record], "last": record}), "utf-8")
    try:
        json.dumps(step_times.summary(), allow_nan=False)
        step_times._save({**record, "steps": []})
        assert json.loads(Path(step_times.PATH).read_text("utf-8"))["last"]["steps"] == []
    finally:
        Path(step_times.PATH).unlink(missing_ok=True)


@pytest.mark.parametrize("vorn", [1, 2])
@pytest.mark.parametrize("rack", [1, 2])
@pytest.mark.parametrize("y", [0.0, 100.0, 340.0])
def test_querfahrt_bei_gemischten_regalen_stoesst_nirgends_an(vorn, rack, y):
    """Die Querfahrt liegt vor JEDEM Regal. Anfahren zieht dafür nie nach vorn, Holen in einem
    Zug endet vor dem vordersten Regal und damit nie weiter vorn als vor dem Zielfach allein."""
    g = _gemischt(fetch=True)
    g["rack_geo"][str(vorn)]["y_engage"] = 200
    g["rack_geo"][str(3 - vorn)]["y_engage"] = 330
    clear = m._magnet_y(g)[1]
    frei = min(m.slot_position(g, r, 1)[1] - clear for r in m.real_racks(g))
    assert frei == 200 - clear
    anfahrt = m.build_op(g, "approach", rack=rack, slot=2, check=False, empty_y=y).split("\n")
    assert moves(anfahrt)[0] == f"G1 Y{m._n(min(y, frei))} F3000"
    holen = m.build_op(g, "grab", rack=rack, slot=2, check=False, empty_arm={**ARM, "y": y}).split("\n")
    assert next(ln for ln in moves(holen) if " Z" in ln).split()[2] == f"Y{m._n(frei)}"
