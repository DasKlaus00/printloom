"""Ein Fach sperren sperrt nur dieses Fach, und ein freigegebenes Fach ist wirklich leer.

„off" = gesperrt, leer, nicht benutzen. „locked" = belegt, hier kann etwas liegen (auch die Farm
sperrt so). Ausgangsfehler bis v1.1.104: Unter einem gesperrten letzten Fach war kein Platz mehr,
das ganze Kompakt-Regal nahm nichts an. Und beim Entsperren blieb die Druckhöhe stehen."""
import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import autofarm as af
from app.services import forecast, geometry_check, rack_logic as rl, rack_store, start_checks
from app.services import ottoeject_motion as motion

client = TestClient(app)
SPR = 22
KOMPAKT = {"num_racks": 3, "rack_type": "compact", "slots_per_rack": SPR, "slot_height_mm": 16,
           "compact_clearance_mm": 8, "compact_top_open": True}


def kompakt(**mehr):
    d = rack_store.default_data(3, SPR)
    rack_store.apply_config(d, {**KOMPAKT, **mehr})
    return d


def original(magazin=7, spr=6):
    d = rack_store.default_data(1, spr)
    rack_store.apply_config(d, {"num_racks": 1, "slots_per_rack": spr, "slot_height_mm": 50, "magazine_slot": magazin})
    return d


def setze(d, status, *faecher, **mehr):
    for f in faecher:
        d["slots"][f].update(status=status, **mehr)
    return d


@pytest.fixture
def regal(tmp_path, monkeypatch):
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    monkeypatch.setitem(af._farm, "running", False)
    monkeypatch.setitem(af._stress, "running", False)
    rack_store.GHOSTS.clear()
    rack_store.save(kompakt())
    yield tmp_path / "rack_slots.json"
    rack_store.GHOSTS.clear()


def put(fach, **body):
    return client.put(f"/api/rack-manager/slots/{fach}", json=body)


# ── Kompakt-Regal: Ziel für Drucke ───────────────────────────────────────────
def test_letztes_fach_gesperrt_laesst_den_rest_laufen():
    d = setze(kompakt(), "off", "1-22")
    assert rl.store_slot(d, 20) == "1-1"
    # Belegt heißt weiter: darüber wird nichts mehr eingelagert.
    assert rl.store_slot(setze(kompakt(), "locked", "1-22"), 20) == "2-1"


@pytest.mark.parametrize("zu, ziele", [
    (["1-1"], ["1-2", "1-4", "1-6"]),
    (["1-4"], ["1-1", "1-3", "1-5"]),
    (["1-3"], ["1-1", "1-4", "1-6"]),          # Ziel gesperrt: eins tiefer
    (["1-3", "1-4"], ["1-1", "1-5", "1-7"]),
])
def test_drucke_ueberspringen_nur_das_gesperrte_fach(zu, ziele):
    d = setze(kompakt(), "off", *zu)
    for ziel in ziele:
        assert rl.store_slot(d, 24) == ziel        # 24 mm + 8 mm Zugabe = 2 Fächer
        setze(d, "done", ziel, object_height_mm=24.0)


def test_gesperrtes_fach_ist_nie_ein_ziel():
    """Kein Druck landet in einem gesperrten Fach und keiner überlappt einen anderen."""
    for zu in range(1, SPR + 1):
        d = setze(kompakt(num_racks=1), "off", f"1-{zu}")
        belegt = set()
        while (ziel := rl.store_slot(d, 24)):
            f = int(ziel.split("-")[1])
            assert f != zu
            neu = {x for x in (f, f - 1) if x >= 1}
            assert not neu & belegt
            belegt |= neu
            setze(d, "done", ziel, object_height_mm=24.0)
        assert len(belegt) >= SPR - 3


def test_hoher_druck_ragt_in_das_gesperrte_fach():
    d = setze(kompakt(), "off", "1-1", "1-3")
    assert rl.store_slot(d, 150) == "1-2"          # oben offen
    setze(d, "done", "1-2", object_height_mm=150.0)
    assert rl.store_slot(d, 24) == "1-4"           # ragt in das gesperrte Fach 3
    assert rl.compact_store_blocked(d, 1, 4, 24) is None


def test_letztes_benutztes_fach_bleibt_erreichbar():
    d = setze(kompakt(num_racks=1), "off", "1-22")
    setze(d, "done", "1-20", object_height_mm=5.0)
    assert rl.store_slot(d, 5) == "1-21"
    setze(d, "done", "1-21", object_height_mm=5.0)
    assert rl.store_slot(d, 5) is None


def test_oben_zu_rechnet_mit_dem_tiefsten_benutzten_fach():
    d = setze(kompakt(num_racks=1, compact_top_open=False), "off", "1-22")
    grenze = 21 * 16 - 8
    assert rl.storable(grenze, d)["ok"] and not rl.storable(grenze + 1, d)["ok"]
    assert rl.store_slot(d, grenze) == "1-21"


@pytest.mark.parametrize("d", [kompakt(num_racks=1), kompakt(num_racks=1, compact_top_open=False), original()])
def test_alle_gesperrt_heisst_kein_platz_nicht_zu_hoch(d):
    """„Zu hoch" machte aus jedem Job der Warteschlange einen Fehler; so wartet die Farm."""
    setze(d, "off", *d["slots"])
    assert rl.storable(10, d)["ok"]
    assert rl.store_slot(d, 10) is None if rl.is_compact(d) else True


# ── Leere Platten ────────────────────────────────────────────────────────────
def test_leere_platte_ueber_gesperrtem_fach_wird_geholt():
    d = setze(kompakt(), "off", "3-4", "3-22")
    assert rack_store.place_empty_plates(d, 5) == ["3-1", "3-2", "3-3", "3-5", "3-6"]
    geholt = []
    while (src := rl.compact_plate_source(d)):
        geholt.append(src[1])
        d["slots"][f"3-{src[1]}"]["empty_plate"] = False
    assert geholt == [6, 5, 3, 2, 1]


def test_unter_leere_platten_nur_in_benutzte_faecher():
    d = kompakt(num_racks=1)
    rack_store.place_empty_plates(d, 3)
    assert rl.store_slot(d, 10) == "1-6"           # ein Fach Abstand, zwei Fächer hoch
    assert rl.store_slot(setze(d, "off", "1-6"), 10) == "1-7"


# ── Original-Regal ───────────────────────────────────────────────────────────
def test_original_regal_ueberspringt_und_laesst_hineinragen():
    d = setze(original(), "off", "1-1", "1-3")
    assert rl.store_slot(d, 40) == "1-2"
    assert rl.store_slot(d, 100) == "1-2"          # ragt in Fach 3, dort ist Luft
    assert not rl.slot_has_plate(1, 3, d["slots"], 7)
    assert rl.store_slot(setze(original(), "locked", "1-2"), 100) == "1-3"


def test_original_hoechste_hoehe_ohne_das_erste_fach():
    voll, zu = rl.storable(1, original()), rl.storable(1, setze(original(), "off", "1-1"))
    assert zu["max_height_mm"] == voll["max_height_mm"] - 50


# ── Prüfung vor dem Start ────────────────────────────────────────────────────
def test_start_beanstandet_ein_gesperrtes_fach_nicht():
    def geo(d):
        g = motion.apply_rack_config(motion.merge_defaults({"gripper": "magnet"}), d)
        g["limits"] = {"x": 900.0, "y": 340.0, "z": 365.0}
        g["compact_entry_mm"] = 60
        g["rack_geo"] = {str(r): {"x": 200.0 * r, "y_engage": 330.0, "first_z": 335.0, "slot_gap": -14.0} for r in (1, 2, 3)}
        return motion.expand(g)

    def tief(g):        # Fach 22 läge bei Z −1
        return start_checks.motion_problems(g, start_checks.calls_for({"store", "grab"}, g), None)

    assert tief(geo(kompakt()))
    zu = geo(setze(kompakt(), "off", "1-22", "2-22", "3-22"))
    assert not tief(zu)
    assert {s for _o, _r, s in start_checks.calls_for({"store"}, zu)} == set(range(1, 22))
    z = [p for p in geometry_check.check_geometry(zu)["errors"] if p.get("axis") == "z"]
    assert not z and [p for p in geometry_check.check_geometry(geo(kompakt()))["errors"] if p.get("axis") == "z"]
    # Nur ein Regal gesperrt: Die anderen werden weiter geprüft.
    assert tief(geo(setze(kompakt(), "off", "1-22")))


def test_freigeben_im_lauf_prueft_den_weg(regal, monkeypatch):
    assert put("1-22", status="off").status_code == 200
    monkeypatch.setitem(af._farm, "running", True)
    monkeypatch.setattr(af, "_read_checked", lambda *_: {"seq_next": [{"type": "app_op", "op": "store"}]})
    gefragt = []

    def probleme(_g, calls, _p):
        gefragt.extend(calls)
        return ["Z zu tief"]
    monkeypatch.setattr(start_checks, "motion_problems", probleme)
    r = put("1-22", status="free")
    assert r.status_code == 409 and "1-22" in r.json()["detail"]
    assert gefragt == [("grab", 1, 22), ("store", 1, 22)]
    assert rack_store.load()["slots"]["1-22"]["status"] == "off"
    # Über „belegt" und beim gesammelten Räumen gilt dasselbe.
    assert client.post("/api/rack-manager/slots/clear", json={"slot_ids": ["1-22"]}).status_code == 409
    assert put("1-22", status="locked").status_code == 200
    assert put("1-22", status="free").status_code == 409
    # … auch über den Umweg „fertig" und mit leerem only_status.
    assert put("1-22", status="done").status_code == 200
    assert put("1-22", status="free").status_code == 409
    for body in ({"slot_ids": ["1-22"], "only_status": "done"}, {}, {"status": "done"}):
        assert client.post("/api/rack-manager/slots/clear", json=body).status_code == 409
    assert client.post("/api/rack-manager/slots/clear", json={"slot_ids": ["1-22"], "only_status": ""}).status_code == 422
    # Auch solange der Start noch die Geräte fragt.
    monkeypatch.setitem(af._farm, "running", False)
    monkeypatch.setattr(af, "_start_pending", True)
    assert put("1-22", status="free").status_code == 409
    monkeypatch.setattr(start_checks, "motion_problems", lambda *_: [])
    assert put("1-22", status="free").status_code == 200


def test_freigeben_prueft_nur_was_die_farm_dort_vorhat(regal, monkeypatch):
    """Regal nur für leere Platten: Dort wird nie abgelegt, ein fehlender Einlege-Punkt stört nicht."""
    assert put("3-22", status="off").status_code == 200
    d = rack_store.load()
    d["rack_overrides"] = {"3": {"content": "empty"}}
    rack_store.save(d)
    monkeypatch.setitem(af._farm, "running", True)
    gefragt = []
    monkeypatch.setattr(start_checks, "motion_problems", lambda _g, calls, _p: gefragt.extend(calls) or [])
    monkeypatch.setattr(af, "_read_checked", lambda *_: {"seq_next": []})
    assert put("3-22", status="free").status_code == 200
    assert gefragt == [("grab", 3, 22)]


# ── Stresstest: Der Plan stammt vom Start ────────────────────────────────────
@pytest.mark.parametrize("wann", ["vorher", "am Greifer"])
def test_stresstest_legt_nicht_in_ein_gesperrtes_fach(regal, monkeypatch, wann):
    rack_store.save(original())
    if wann == "vorher":
        assert put("1-4", status="off").status_code == 200
    fahrten = []

    async def macro(op, *_a, **_k):
        fahrten.append(op)
        if op.startswith("grab"):
            assert put("1-4", status="off").status_code == 200
    monkeypatch.setattr(af, "_do_macro", macro)
    monkeypatch.setattr(motion, "build_op", lambda _g, op, **_: op)
    monkeypatch.setattr(af, "_stress_geometry", lambda: {})
    monkeypatch.setattr(af, "_farm_printer", lambda *_: None)
    for k in ("arm", "bed", "_storing"):
        monkeypatch.setitem(af._farm, k, af._farm.get(k))
    zug = {"from": "1-7", "to": "1-4", "from_rack": 1, "from_slot": 7, "to_rack": 1, "to_slot": 4, "from_magazine": True}
    asyncio.run(af._run_stress_test([zug]))
    assert fahrten == ([] if wann == "vorher" else ["grab_magazine"])
    assert rack_store.load()["slots"]["1-4"]["status"] == "off"
    assert af._farm["arm"]["holding"] == ("none" if wann == "vorher" else "empty")
    assert bool(af._stress["error"]) == (wann != "vorher")


def test_stresstest_ohne_lesbares_regal_nimmt_kein_fach_als_frei_an(monkeypatch):
    monkeypatch.setattr(af, "_rack_data", dict)
    with pytest.raises(RuntimeError):
        af._stress_target_free("1-4")


# ── Gesperrte Fächer sind kein Messwert ──────────────────────────────────────
def test_sperren_aendert_weder_geometrie_datei_noch_kalibrierstand(tmp_path):
    from app.routers import calibration
    from app.services import geometry_store
    pfad = str(tmp_path / "g.json")
    geometry_store.save({"x": 1, "off_slots": ["1-1"]}, geometry_store.revision(None), pfad)
    assert "off_slots" not in json.loads((tmp_path / "g.json").read_text(encoding="utf-8"))
    assert calibration._revision({"a": 1, "off_slots": []}) == calibration._revision({"a": 1, "off_slots": ["1-1"]})


# ── Sperren und Freigeben ────────────────────────────────────────────────────
def test_sperren_nur_bei_leerem_fach(regal):
    with rack_store.edit() as d:
        d["slots"]["3-1"]["empty_plate"] = True
        setze(d, "done", "1-1", object_height_mm=20.0)
        setze(d, "printing", "1-3", object_height_mm=20.0)
    for fach in ("3-1", "1-1", "1-3"):
        vorher = rack_store.load()["slots"][fach]
        assert put(fach, status="off").status_code == 400
        assert rack_store.load()["slots"][fach] == vorher
    assert put("1-5", status="off", empty_plate=True).status_code == 400


def test_belegt_wird_erst_auf_wunsch_zu_gesperrt(regal):
    with rack_store.edit() as d:
        setze(d, "locked", "1-10", object_height_mm=200.0, file_name="teil.3mf", note="Ablage abgebrochen")
    assert rack_store.load()["slots"]["1-10"]["status"] == "locked"       # alte Sperren bleiben „belegt"
    assert put("1-10", status="off").status_code == 200
    assert rack_store.load()["slots"]["1-10"] == {**rack_store.default_slot(), "status": "off"}


def test_farm_sperre_gewinnt_gegen_gesperrt(regal):
    put("1-4", status="off")
    af._lock_hand_slot("1-4", 80.0)
    fach = rack_store.load()["slots"]["1-4"]
    assert fach["status"] == "locked" and fach["object_height_mm"] == 80.0


def test_umbau_nimmt_die_sperre_nicht_ans_falsche_ende_mit():
    d = setze(kompakt(num_racks=1), "off", "1-1")
    rack_store.apply_config(d, {"slots_per_rack": 20})
    assert d["slots"]["1-1"]["status"] == "off"
    rack_store.apply_config(d, {"rack_type": "standard", "slots_per_rack": 6})
    assert not rl.off_slots(d)


def test_gesperrt_steht_kleineren_regalen_nicht_im_weg():
    d = setze(kompakt(num_racks=1), "off", "1-22")
    rack_store.apply_config(d, {"slots_per_rack": 20})
    assert not rl.off_slots(d)


# ── Geister-Höhen ────────────────────────────────────────────────────────────
MARKEN = [f"3-{f}" for f in (1, *range(3, 8), 9)]
GEISTER = ["3-2", "3-8", "3-15", "3-18"]


@pytest.mark.parametrize("weg", [{"status": "free", "file_name": None}, {"status": "free"}, {"status": "ready"}, {"status": "off"}])
def test_entsperren_raeumt_die_hoehe_und_gibt_die_leeren_platten_frei(regal, weg):
    with rack_store.edit() as d:
        for k in MARKEN:
            d["slots"][k]["empty_plate"] = True
    for k in GEISTER:
        af._lock_hand_slot(k, 200.0)
    r = client.get("/api/rack-manager/").json()
    assert r["next_plate"] is None
    assert r["covered"]["3-5"] in GEISTER          # die Anzeige sagt, warum
    for k in GEISTER:
        assert put(k, **weg).status_code == 200
    r = client.get("/api/rack-manager/").json()
    assert r["next_plate"] == [3, 9] and r["covered"] == {}
    assert r["empty_plates"] == sorted(MARKEN, key=lambda k: -int(k.split("-")[1]))
    for k in GEISTER:
        assert r["slots"][k]["object_height_mm"] is None and r["slots"][k]["file_name"] is None
    if weg["status"] == "free":
        assert put("3-8", empty_plate=True).status_code == 200


def test_alte_hoehen_in_freien_faechern_verschwinden_beim_laden_mit_logzeile(regal, monkeypatch):
    d = kompakt()
    for k in MARKEN:
        d["slots"][k]["empty_plate"] = True
    for k in GEISTER:
        d["slots"][k].update(object_height_mm=200, file_name="alt.3mf")
    setze(d, "locked", "1-9", object_height_mm=200.0)
    setze(d, "done", "1-20", object_height_mm=30.0)
    regal.write_text(json.dumps(d), encoding="utf-8")
    zeilen = []
    monkeypatch.setattr(af, "_log", lambda de, en=None, **_: zeilen.append((de, en)))
    af._name_ghosts()
    neu = json.loads(regal.read_text(encoding="utf-8"))
    assert all(neu["slots"][k]["object_height_mm"] is None for k in GEISTER)
    assert neu["slots"]["1-9"]["object_height_mm"] == 200.0 and neu["slots"]["1-20"]["object_height_mm"] == 30.0
    assert [k for k, s in neu["slots"].items() if s["empty_plate"]] == MARKEN
    assert len(zeilen) == 1 and all(k in zeilen[0][0] and k in zeilen[0][1] for k in GEISTER)
    af._name_ghosts()
    assert len(zeilen) == 1


def test_fehlender_status_ist_nicht_frei(regal):
    """Unbekannt ist nicht leer: Diese Höhe bleibt."""
    d = kompakt()
    d["slots"]["1-5"] = {"object_height_mm": 60.0}
    regal.write_text(json.dumps(d), encoding="utf-8")
    assert rack_store.load()["slots"]["1-5"]["object_height_mm"] == 60.0


# ── Anzeige und Rechnung ─────────────────────────────────────────────────────
@pytest.mark.parametrize("status, hoehe", [("locked", 60.0), ("done", 60.0), ("occupied", 60.0), ("printing", 60.0), ("done", None)])
def test_anzeige_zeigt_was_die_rechnung_sperrt(status, hoehe):
    d = setze(kompakt(), status, "3-10", object_height_mm=hoehe)
    assert set(forecast.covered(d)) == set(rl.compact_covered(d)) != set()


def test_anzeige_im_original_regal_auch_bei_belegt():
    d = setze(original(), "locked", "1-1", object_height_mm=100.0)
    assert forecast.covered(d) == {"1-2": "1-1"}
    assert forecast.covered(setze(original(), "off", "1-1")) == {}
