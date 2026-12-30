"""Kompakt-Regal (seit v1.1.80): 16 mm Fachabstand, kein Magazin.

Vorgabe sind 23 Fächer (365 mm Z-Weg). Die Beispiele rechnen mit einem Regal mit 24:
Solche Regale gibt es, sie müssen weiter funktionieren.

So ist es festgelegt (18.11.2026):
- FACH 1 IST OBEN, die Nummern zählen nach unten (seit v1.1.81).
- Leere Platten liegen in Regal 3 (bei 18 Platten in den Fächern 1–18, also oben);
  gegriffen wird die oberste, sie wird mit dem Magnet-Greifer angehoben und herausgezogen.
- Fertige Drucke füllen Regal 1 von OBEN (Fach 1) nach unten, dann Regal 2 …
- Abgelegt wird waagerecht: Vorderkante an den Regaleingang, auf Fachhöhe hineinschieben.
  Ein Druck braucht nur seine Höhe plus eine kleine Zugabe.
- Über dem obersten Fach ist es offen.
Alle Daten in der echten Form (rack_store.default_data + apply_config).
"""
import pytest

from app.services import geometry_check, rack_logic, rack_store
from app.services import ottoeject_motion as motion


def kompakt(nr=3, spr=24, top_open=True, clearance=8, platten=0):
    data = rack_store.default_data(nr, spr)
    rack_store.apply_config(data, {"num_racks": nr, "slots_per_rack": spr, "slot_height_mm": 16,
                                   "rack_type": "compact", "compact_clearance_mm": clearance,
                                   "compact_top_open": top_open})
    if platten:
        rack_store.place_empty_plates(data, platten)
    return data


def ablegen(data, slot, hoehe):
    s = data["slots"][slot]
    s["status"], s["object_height_mm"] = "done", hoehe


# ── Konfiguration ───────────────────────────────────────────────────────────

def test_kompakt_hat_kein_magazin_und_behaelt_24_faecher():
    data = kompakt()
    assert data["rack_type"] == "compact"
    assert data["magazine_slot"] == 0
    assert data["slots_per_rack"] == 24 and "3-24" in data["slots"]


def test_ohne_fachzahl_gilt_die_vorgabe_23():
    data = kompakt()
    del data["slots_per_rack"]
    assert rack_logic.DEFAULT_COMPACT_SLOTS == 23
    assert max(s for _, s in rack_logic.compact_fill_order(data)) == 23


@pytest.mark.parametrize("spr", [20, 24, 40])
def test_gespeichertes_regal_behaelt_beim_laden_seine_fachzahl(tmp_path, monkeypatch, spr):
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    data = kompakt(spr=spr, platten=18)
    ablegen(data, f"1-{spr}", 8)
    rack_store.save(data)
    geladen = rack_store.load()
    assert geladen["slots_per_rack"] == spr and len(geladen["slots"]) == 3 * spr
    assert geladen["slots"][f"1-{spr}"]["status"] == "done"


def test_unbekannte_bauart_wird_abgelehnt():
    with pytest.raises(ValueError):
        rack_store.apply_config(rack_store.default_data(), {"rack_type": "turm"})


def test_oben_offen_ist_ohne_angabe_nein():
    data = rack_store.default_data(3, 24)
    data["rack_type"] = "compact"
    assert rack_logic.compact_top_open(data) is False


def test_belegung_eines_drucks():
    data = kompakt()
    assert rack_logic.compact_span(8, data) == 1     # (8 + 8) / 16 = 1 Fach
    assert rack_logic.compact_span(24, data) == 2    # genau 2, nicht durch Rundung 3
    assert rack_logic.compact_span(30, data) == 3    # 38 / 16 → 3
    assert rack_logic.compact_span(0, data) == 1


# ── Leere Platten ───────────────────────────────────────────────────────────

def test_18_platten_liegen_in_regal_3_faecher_1_bis_18():
    data = kompakt(platten=18)
    assert [f"{r}-{s}" for r, s in rack_logic.marked_empty_plates(data)] == \
        [f"3-{s}" for s in range(18, 0, -1)]


def test_mehr_platten_als_ein_regal_gehen_in_regal_2():
    data = kompakt()
    marked = rack_store.place_empty_plates(data, 30)
    assert marked[:24] == [f"3-{s}" for s in range(1, 25)]
    assert marked[24:] == [f"2-{s}" for s in range(1, 7)]


def test_zu_viele_platten_werden_abgelehnt():
    with pytest.raises(ValueError):
        rack_store.place_empty_plates(kompakt(nr=1), 25)


def test_neu_eintragen_ersetzt_die_alten_marken():
    data = kompakt(platten=18)
    rack_store.place_empty_plates(data, 5)
    assert rack_logic.empty_plate_count(data) == 5


def test_gegriffen_wird_die_unterste_leere_platte_aus_regal_3():
    data = kompakt()
    rack_store.place_empty_plates(data, 30)          # Regal 3 voll, Regal 2 Fächer 1–6
    griffe = []
    while (quelle := rack_logic.compact_plate_source(data)):
        griffe.append(quelle)
        data["slots"]["{}-{}".format(*quelle)]["empty_plate"] = False
    assert griffe == [(3, f) for f in range(24, 0, -1)] + [(2, f) for f in range(6, 0, -1)]


# ── Ablage ──────────────────────────────────────────────────────────────────

def test_erster_druck_kommt_ganz_oben_in_regal_1():
    assert rack_logic.compact_store_slot(kompakt(platten=18), 30) == "1-1"


def test_naechste_drucke_haengen_darunter_an_mit_platz_fuer_ihre_hoehe():
    data = kompakt(platten=18)
    ablegen(data, "1-1", 30)
    # Der NEUE Druck (30 mm) braucht 3 Fächer bis zur Platte darüber: Fach 1 + 3 = 4.
    assert rack_logic.compact_store_slot(data, 30) == "1-4"
    # Ein flacher Druck (8 mm) braucht nur ein Fach: direkt darunter.
    assert rack_logic.compact_store_slot(data, 8) == "1-2"


def test_keine_luecke_wird_nachgefuellt():
    data = kompakt()
    ablegen(data, "1-1", 30)
    ablegen(data, "1-4", 60)         # über Fach 4 ist die Lücke 2–3 frei, bleibt aber leer
    assert rack_logic.compact_store_slot(data, 8) == "1-5"


def test_reservierte_faecher_anderer_jobs_zaehlen_als_druck():
    data = kompakt()
    assert rack_logic.compact_store_slot(data, 8, {"1-1"}) == "1-2"


def test_ist_regal_1_voll_geht_es_in_regal_2():
    data = kompakt()
    ablegen(data, "1-23", 8)         # unterster Druck in Regal 1 bei Fach 23
    assert rack_logic.compact_store_slot(data, 30) == "2-1"    # 23 + 3 > 24
    assert rack_logic.compact_store_slot(data, 8) == "1-24"


def test_oben_zu_muss_der_erste_druck_in_die_faecher_passen():
    data = kompakt(top_open=False)
    assert rack_logic.compact_store_slot(data, 30) == "1-3"    # 1–3 frei, ragt nicht hinaus


def test_unter_die_leeren_platten_mit_einem_freien_fach():
    data = kompakt(nr=1, platten=20)          # ein Regal: Fächer 1–20 (oben) leer belegt
    assert rack_logic.compact_store_slot(data, 8) == "1-22"       # Fach 21 bleibt frei
    assert rack_logic.compact_store_slot(data, 24) == "1-23"      # zwei Fächer hoch: 22 und 23
    assert rack_logic.compact_store_slot(data, 40) == "1-24"
    assert rack_logic.compact_store_slot(data, 41) is None
    assert rack_logic.compact_store_slot(data, 0) is None         # Höhe unbekannt: nie darunter
    assert rack_logic.compact_store_slot(data, None) is None


def test_druck_unter_leeren_platten_greifen_naechster_druck_und_nachlegen():
    data = kompakt(nr=1, platten=12)
    assert rack_logic.compact_store_slot(data, 24) == "1-15"      # frei: 13, der Druck braucht 14 und 15
    ablegen(data, "1-15", 24)
    assert rack_logic.compact_plate_source(data) == (1, 12)
    data["slots"]["1-12"]["empty_plate"] = False
    assert rack_logic.compact_store_slot(data, 8) == "1-16"       # weiter unter dem letzten Druck
    ablegen(data, "1-16", 8)
    # Nachlegen: 14 ist vom Druck belegt, 13 bleibt als Luft für den Greifer frei.
    assert rack_store.place_empty_plates(data, 12) == [f"1-{f}" for f in range(1, 13)]
    assert rack_logic.compact_plate_source(data) == (1, 12)


def test_platte_dicht_ueber_einem_druck_holt_er_nicht():
    data = kompakt(nr=1, platten=5)
    ablegen(data, "1-6", 8)                   # von Hand direkt unter die leere Platte in Fach 5
    # An 5 kommt er nicht, und 1 bis 4 liegen ohne Luft darüber: Gegriffen wird nur von unten.
    assert rack_logic.compact_plate_source(data) is None and rack_logic.empty_plate_count(data) == 0
    data["slots"]["1-3"]["empty_plate"] = False
    assert rack_logic.compact_plate_source(data) == (1, 2) and rack_logic.empty_plate_count(data) == 2


def test_zwischen_druck_und_leerer_platte_bleibt_ein_fach_frei():
    data = kompakt(nr=1, platten=20)
    for f in range(1, 19):                    # die oberen 18 leeren Platten sind geholt
        data["slots"][f"1-{f}"]["empty_plate"] = False
    for f in range(1, 18):                    # Drucke hängen sich von oben an …
        assert rack_logic.compact_store_slot(data, 8) == f"1-{f}"
        ablegen(data, f"1-{f}", 8)
    # … bis Fach 17: Fach 18 läge direkt über der leeren Platte in Fach 19.
    # Weiter geht es unter den leeren Platten, wieder mit einem freien Fach.
    assert rack_logic.compact_store_slot(data, 8) == "1-22"
    assert rack_logic.compact_store_slot(data, 0) is None


def test_nie_auf_eine_leere_platte():
    data = kompakt(nr=1, platten=24)
    assert rack_logic.compact_store_slot(data, 8) is None


def test_storable_oben_offen_und_zu():
    assert rack_logic.storable(500, kompakt()) == {"ok": True, "slots_needed": 32,
                                                    "max_height_mm": None}
    zu = rack_logic.storable(500, kompakt(top_open=False))
    assert zu["ok"] is False and zu["max_height_mm"] == 24 * 16 - 8


# ── Farm-Fachsuche ──────────────────────────────────────────────────────────

def test_farm_waehlt_ueber_die_kompakt_regeln(monkeypatch):
    pytest.importorskip("fastapi")
    from app.routers import autofarm as af
    data = kompakt(platten=18)
    ablegen(data, "1-1", 30)
    monkeypatch.setattr(af, "_rack_data", lambda: data)
    monkeypatch.setitem(af._farm, "jobs", [{"id": 7, "slot": "1-4", "status": "running"}])
    # Fach 1-4 hält ein laufender Job → nächster Druck darunter. Die Farm rechnet mit dem, was der
    # Arm fährt: Hub 5 mm samt Platte und Luft sind 9 mm Zugabe (eingestellt: 8). Ein 8-mm-Druck
    # passt damit nicht mehr in ein Fach, ein 7-mm-Druck schon.
    assert af._find_slot_for_height(7, exclude_job_id=1) == "1-5"
    assert af._find_slot_for_height(8, exclude_job_id=1) == "1-6"


# ── Bewegung ────────────────────────────────────────────────────────────────

def geometrie(gripper="magnet", entry=230.0):
    g = motion.merge_defaults({
        "gripper": gripper, "compact_entry_mm": entry, "compact_lift_mm": 5,
        "rack_geo": {str(r): {"x": 100 + r * 200, "y_engage": 340, "first_z": 400,
                              "slot_gap": 16 - motion.SLOT_Z_EXTRA} for r in (1, 2, 3)},
    })
    data = kompakt()
    return motion.apply_rack_config(g, data)


def test_kompakt_faehrt_immer_printloom_gcode():
    g = geometrie()
    assert motion.is_compact(g)
    assert motion.op_uses_gcode(g, "grab") and motion.op_uses_gcode(g, "store")
    assert motion.magazine_slot(g) == 0


def test_fach_1_ist_oben():
    g = geometrie()
    assert motion.slot_position(g, 1, 1)[2] == 400            # first_z = Fach 1 (oben)
    assert motion.slot_position(g, 1, 24)[2] == 400 - 23 * 16  # unterstes Fach


def test_holen_auf_fachhoehe_mit_kleinem_hub():
    g = geometrie()
    z3 = 400 - 2 * 16                     # Fach 3 (von oben)
    gc = motion.build_op(g, "grab", rack=3, slot=3, check=False)
    assert f"G1 Z{z3} F1000" in gc        # auf Fachhöhe unter die Platte
    assert "G1 Y340 F600" in gc           # ganz unter die Platte
    assert f"G1 Z{z3 + 5} F600" in gc     # nur 5 mm anheben


def test_ablegen_vorderkante_an_den_eingang_dann_hineinschieben():
    g = geometrie()
    z = 400                               # Fach 1 (oben)
    lines = [l for l in motion.build_op(g, "store", rack=1, slot=1, check=False).splitlines()
             if l.startswith("G1")]
    y_eingang = 340 - 230
    assert f"Z{z + 5}" in lines[0]                         # quer auf Tragehöhe
    assert lines[1].startswith(f"G1 Y{y_eingang} ")        # Vorderkante am Eingang
    assert lines[2].startswith(f"G1 Z{z} ")                # auflegen, Arm auf Fachhöhe
    assert lines[3].startswith("G1 Y338 ")                 # hineinschieben (y_back 2)
    assert lines[4].startswith(f"G1 Z{z - 5} ")            # absenken → Magnet löst
    # Vorher nie über die Tragehöhe hinaus (bei 16 mm Abstand läge dort die Platte darüber)
    zs = [float(p[1:]) for l in lines for p in l.split() if p.startswith("Z")]
    assert max(zs) == z + 5


def test_ohne_einlege_punkt_keine_ablage():
    with pytest.raises(ValueError, match="Einlege-Punkt"):
        motion.build_op(geometrie(entry=None), "store", rack=1, slot=24, check=False)


def test_klemm_greifer_faehrt_nicht_still_eine_andere_bewegung():
    with pytest.raises(ValueError, match="Magnet-Greifer"):
        motion.build_op(geometrie(gripper="standard"), "grab", rack=3, slot=1, check=False)


def test_pruefung_meldet_fehlende_voraussetzungen():
    codes = {p["code"] for p in geometry_check.check_geometry(geometrie(gripper="standard",
                                                                          entry=None))["errors"]}
    assert {"compact_needs_magnet", "compact_entry_missing"} <= codes


def test_standard_regal_bleibt_unveraendert():
    g = motion.apply_rack_config(motion.merge_defaults({"gripper": "magnet"}),
                                 rack_store.default_data())
    assert not motion.is_compact(g)
    assert motion.op_uses_gcode(g, "grab") is False      # Standard: Geräte-Macro


# ── Endpunkte ───────────────────────────────────────────────────────────────

@pytest.fixture
def api(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from app.main import app
    from app.routers import autofarm
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    rack_store.ensure_file()
    monkeypatch.setitem(autofarm._farm, "running", False)
    monkeypatch.setitem(autofarm._stress, "running", False)
    return TestClient(app), autofarm


def test_einrichten_ueber_die_api(api):
    client, _ = api
    r = client.put("/api/rack-manager/config", json={
        "num_racks": 3, "slots_per_rack": 24, "slot_height_mm": 16, "rack_type": "compact",
        "compact_clearance_mm": 8, "compact_top_open": True})
    assert r.status_code == 200, r.text
    r = client.post("/api/rack-manager/compact/empty-plates", json={"count": 18})
    assert r.status_code == 200, r.text
    d = client.get("/api/rack-manager/").json()
    assert d["rack_type"] == "compact" and d["magazine_slot"] == 0
    assert d["compact_top_open"] is True and d["magazine_count"] == 18
    assert sorted(d["empty_plates"]) == sorted(f"3-{s}" for s in range(1, 19))


def test_leere_platten_nicht_waehrend_die_farm_laeuft(api, monkeypatch):
    client, autofarm = api
    client.put("/api/rack-manager/config", json={"slots_per_rack": 24, "rack_type": "compact"})
    monkeypatch.setitem(autofarm._farm, "running", True)
    assert client.post("/api/rack-manager/compact/empty-plates", json={"count": 3}).status_code == 409
    assert client.put("/api/rack-manager/config", json={"rack_type": "standard"}).status_code == 409


def test_leere_platten_nur_beim_kompakt_regal(api):
    client, _ = api
    assert client.post("/api/rack-manager/compact/empty-plates", json={"count": 3}).status_code == 400


def test_kein_stresstest_beim_kompakt_regal(api):
    client, autofarm = api
    client.put("/api/rack-manager/config", json={"slots_per_rack": 24, "rack_type": "compact"})
    assert client.get("/api/autofarm/stress-test/plan").status_code == 400
    r = client.post("/api/autofarm/stress-test", json={})
    assert r.status_code == 409 and "Kompakt-Regal" in r.text


def test_altes_formular_loescht_beim_kompakt_regal_keine_leerplatten():
    data = kompakt(platten=18)
    rack_store.apply_config(data, {"magazine_slot": 7, "slot_tolerance_mm": 20})
    assert data["magazine_slot"] == 0
    assert rack_logic.empty_plate_count(data) == 18


def test_zurueck_auf_standard_geht():
    data = kompakt()
    rack_store.apply_config(data, {"rack_type": "standard", "slots_per_rack": 6, "magazine_slot": 7})
    assert not rack_logic.is_compact(data) and data["magazine_slot"] == 7


# ── Gleiche Fälle wie compactRack.test.js, je Fachzahl ──────────────────────

FACHZAHLEN = [20, 23, 24, 40]


@pytest.mark.parametrize("spr", FACHZAHLEN)
def test_fachwahl_am_letzten_fach_und_bei_vollem_regal(spr):
    data = kompakt(spr=spr)
    assert rack_logic.compact_store_slot(data, 8) == "1-1"
    ablegen(data, f"1-{spr - 1}", 8)
    assert rack_logic.compact_store_slot(data, 8) == f"1-{spr}"
    assert rack_logic.compact_store_slot(data, 30) == "2-1"
    ablegen(data, f"1-{spr}", 8)
    assert rack_logic.compact_store_slot(data, 8) == "2-1"
    eins = kompakt(nr=1, spr=spr)
    ablegen(eins, f"1-{spr}", 8)
    assert rack_logic.compact_store_slot(eins, 8) is None


@pytest.mark.parametrize("spr", FACHZAHLEN)
def test_auffuellen_bis_das_regal_voll_ist(spr):
    data = kompakt(nr=1, spr=spr)
    for fach in range(1, spr + 1):
        assert rack_logic.compact_store_slot(data, 8) == f"1-{fach}"
        ablegen(data, f"1-{fach}", 8)
    assert rack_logic.compact_store_slot(data, 8) is None


@pytest.mark.parametrize("spr", FACHZAHLEN)
def test_oben_zu_hoechster_druck_je_fachzahl(spr):
    data = kompakt(spr=spr, top_open=False)
    assert rack_logic.compact_store_slot(data, spr * 16 - 8) == f"1-{spr}"
    assert rack_logic.compact_store_slot(data, spr * 16 - 7) is None
    assert rack_logic.compact_storable(spr * 16 - 8, data)["max_height_mm"] == spr * 16 - 8


@pytest.mark.parametrize("spr", FACHZAHLEN)
def test_plattenquelle_je_fachzahl(spr):
    data = kompakt(spr=spr, platten=spr + 1)          # Regal 3 voll, eine in Regal 2
    assert rack_logic.plate_source(data) == (3, spr, False)
    for fach in range(1, spr + 1):
        data["slots"][f"3-{fach}"]["empty_plate"] = False
    assert rack_logic.plate_source(data) == (2, 1, False)


def test_fach_23_liegt_22_abstaende_unter_fach_1():
    g = motion.apply_rack_config(geometrie(), kompakt(spr=23))
    z = 400 - 22 * 16
    assert motion.slot_position(g, 1, 23)[2] == z
    assert f"G1 Z{z} F1000" in motion.build_op(g, "grab", rack=3, slot=23, check=False)
    assert f"Z{z + 5}" in motion.build_op(g, "store", rack=1, slot=23, check=False)


# ── Verkleinern 24 → 23 über die API ────────────────────────────────────────

@pytest.mark.parametrize("fach, inhalt", [
    ("1-24", {"status": "done", "object_height_mm": 8}),
    ("3-24", {"empty_plate": True}),
])
def test_verkleinern_ueber_belegtes_fach_24_gibt_409_und_loescht_nichts(api, fach, inhalt):
    client, _ = api
    assert client.put("/api/rack-manager/config", json={
        "num_racks": 3, "slots_per_rack": 24, "slot_height_mm": 16,
        "rack_type": "compact"}).status_code == 200
    with rack_store.edit() as data:
        data["slots"][fach].update(inhalt)
    vorher = rack_store.load()
    r = client.put("/api/rack-manager/config", json={"slots_per_rack": 23})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["slots"] == [fach]
    nachher = rack_store.load()
    assert nachher == vorher
    assert nachher["slots_per_rack"] == 24 and len(nachher["slots"]) == 72


def test_verkleinern_mit_leerem_fach_24_geht(api):
    client, _ = api
    client.put("/api/rack-manager/config", json={"slots_per_rack": 24, "rack_type": "compact"})
    r = client.put("/api/rack-manager/config", json={"slots_per_rack": 23})
    assert r.status_code == 200, r.text
    assert r.json()["slots_per_rack"] == 23 and "1-24" not in rack_store.load()["slots"]
