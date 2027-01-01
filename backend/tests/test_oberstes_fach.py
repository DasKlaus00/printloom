"""Kompakt-Regal: größte Druckhöhe über dem obersten Fach (compact_top_limit_mm).

Querhalter über Fach 1 lassen dort nur eine bestimmte Druckhöhe zu, jedes Fach tiefer den
Fachabstand mehr. Die Grenze meint die Höhe des Drucks und wirkt ohne die gemessenen Maße aus W01.
"""
import asyncio

import pytest

from app.routers import autofarm as af
from app.routers import rack_manager, slicer
from app.services import forecast, profiles, rack_logic, rack_store, storage, store_room
from test_kompakt_hoehe import ablegen, geometrie, kompakt


def mit_grenze(mm=70, **extra):
    return kompakt(compact_top_limit_mm=mm, **extra)


# ── Fachwahl ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("hoehe, fach", [
    (1, "1-1"), (69.9, "1-1"), (70, "1-1"), (70.1, "1-2"), (86, "1-2"), (86.1, "1-3"), (102, "1-3"),
    (102.1, "1-4"), (138.4, "1-6")])
@pytest.mark.parametrize("plane", [lambda d: d, lambda d: store_room.planning(d, geometrie())])
def test_zu_hohe_drucke_gehen_tiefer(hoehe, fach, plane):
    data = plane(mit_grenze())
    assert rack_logic.store_slot(data, hoehe) == fach
    rack, nr = (int(x) for x in fach.split("-"))
    assert rack_logic.store_blocker(data, rack, nr, hoehe) is None          # Wahl und Tor einig


def test_tor_nennt_den_platz():
    data = mit_grenze()
    assert rack_logic.store_blocker(data, 1, 2, 86) is None
    assert rack_logic.store_blocker(data, 1, 2, 86.1) == ("top_limit", "86")
    assert "höchstens 86 mm" in store_room.room_text(("top_limit", "86"), "1-2")


def test_gemeldeter_platz_ist_abgerundet():
    assert rack_logic.store_blocker(mit_grenze(70.06), 1, 1, 70.1) == ("top_limit", "70")
    assert rack_logic.store_blocker(mit_grenze(70.3), 1, 1, 71) == ("top_limit", "70.3")


def test_unbekannte_hoehe_ist_nicht_flach():
    for h in (None, 0, "x"):
        assert rack_logic.store_blocker(mit_grenze(), 1, 5, h) == ("top_limit_unknown", None)
    assert rack_logic.store_blocker(kompakt(), 1, 5, None) is None          # ohne Grenze wie bisher


def test_feinkorrektur_zaehlt():
    data = store_room.planning(mit_grenze(), geometrie(slot_trim={"1-2": {"z": 2}}))
    assert rack_logic.store_slot(data, 84) == "1-2"          # Fach 2 liegt nur 14 mm tiefer
    assert rack_logic.store_slot(data, 85) == "1-3"


def test_bewiesene_hoehe_ohne_zuschlag():
    job = {"print_height_mm": 65, "height_exact": True, "object_height_mm": 84.5}
    real = rack_logic.real_height(job, 84.5)
    assert real == 65 and rack_logic.store_slot(mit_grenze(), 84.5, real_mm=real) == "1-1"
    assert rack_logic.real_height({**job, "height_exact": False}, 84.5) == 84.5
    assert rack_logic.real_height({**job, "print_height_mm": None}, 84.5) == 84.5
    assert rack_logic.store_slot(mit_grenze(), 84.5) == "1-2"


def test_gesperrte_faecher_und_leere_platten_oben():
    data = mit_grenze()
    data["slots"]["1-1"]["status"] = rack_logic.OFF
    assert rack_logic.store_slot(data, 70) == "1-2"
    assert rack_logic.store_slot(data, 87) == "1-3"
    data = mit_grenze()
    for f in (1, 2):
        data["slots"][f"1-{f}"]["empty_plate"] = True
    fach = int(rack_logic.store_slot(data, 100).split("-")[1])
    assert 70 + (fach - 1) * 16 >= 100 and fach > 3


def test_unter_einem_druck_gilt_der_abstand_zu_ihm():
    data = mit_grenze()
    ablegen(data, "1-1", 60)
    assert rack_logic.store_slot(data, 20) == rack_logic.store_slot({**data, "compact_top_limit_mm": None}, 20)


def test_regal_1_und_2_gesperrt_wie_an_der_anlage():
    data = kompakt(nr=3, compact_top_limit_mm=70)
    for r in (1, 2):
        for f in range(1, 22):
            data["slots"][f"{r}-{f}"]["status"] = rack_logic.OFF
    assert rack_logic.store_slot(data, 179.9, real_mm=138.4) == "3-6"
    assert rack_logic.store_slot(data, 179.9) == "3-8"
    for f in range(4, 22):
        data["slots"][f"3-{f}"]["empty_plate"] = True
    assert rack_logic.store_slot(data, 179.9, real_mm=138.4) is None
    gruende = store_room.rack_reasons(data, 179.9, set(), 138.4)
    assert [g["code"] for g in gruende] == ["rack_off", "rack_off", "top_limit"]


# ── Größte Höhe, W01, zu ────────────────────────────────────────────────────

def test_hoechste_druckhoehe():
    data = mit_grenze()
    assert rack_logic.storable(0, data)["max_height_mm"] == 70 + 20 * 16
    assert rack_logic.storable(390, data)["ok"] and not rack_logic.storable(390.1, data)["ok"]
    assert rack_logic.storable(500, data, real_mm=390)["ok"]
    assert rack_logic.store_slot(data, 390) == "1-21" and rack_logic.store_slot(data, 390.1) is None
    data["slots"]["1-21"]["status"] = rack_logic.OFF
    assert rack_logic.storable(0, data)["max_height_mm"] == 70 + 19 * 16
    for f in range(1, 22):                # alles gesperrt: nicht zu hoch, nur kein Fach frei
        data["slots"][f"1-{f}"]["status"] = rack_logic.OFF
    assert rack_logic.storable(390, data)["ok"]


@pytest.mark.parametrize("headroom, hoechste", [(60, 43), (87, 70), (200, 70)])
def test_mit_beiden_massen_gilt_die_strengere(headroom, hoechste):
    data = store_room.planning(mit_grenze(compact_gripper_mm=5, compact_headroom_mm=headroom), geometrie())
    assert rack_logic.store_blocker(data, 1, 1, hoechste) is None             # Hub 13 + Platte und Luft 4
    assert rack_logic.store_blocker(data, 1, 1, hoechste + 0.5)[0] in ("top", "top_limit")
    ohne = {**data, "compact_top_limit_mm": None}
    assert rack_logic.storable(0, data)["max_height_mm"] <= rack_logic.storable(0, ohne)["max_height_mm"]


def test_zu_bleibt_die_strengere_regel():
    zu = kompakt(top_open=False)
    for h in (4, 30, 70, 200, 320, 400):
        for wert in (70, None):
            probe = {**zu, "compact_top_limit_mm": wert}
            assert rack_logic.store_slot(probe, h) == rack_logic.store_slot(zu, h)
            assert rack_logic.storable(h, probe) == rack_logic.storable(h, zu)


def test_ohne_wert_wie_bisher_und_unlesbar_nicht_offen():
    data = kompakt()
    assert "compact_top_limit_mm" not in data
    assert rack_logic.store_slot(data, 300) == "1-1" and rack_logic.storable(300, data)["max_height_mm"] is None
    for kaputt in ("viel", float("inf"), -5, True):
        assert rack_logic.store_slot({**data, "compact_top_limit_mm": kaputt}, 10) == "1-2"


# ── Speichern ───────────────────────────────────────────────────────────────

def test_speichern_loeschen_ablehnen():
    data = kompakt()
    rack_store.apply_config(data, {"compact_top_limit_mm": "70,5"})
    assert data["compact_top_limit_mm"] == 70.5
    rack_store.apply_config(data, {"slots_per_rack": 20})
    assert data["compact_top_limit_mm"] == 70.5
    for falsch in (0, -1, 1001, "viel", float("nan"), True, [70]):
        with pytest.raises(ValueError, match="compact_top_limit_mm"):
            rack_store.apply_config(dict(data), {"compact_top_limit_mm": falsch})
    rack_store.apply_config(data, {"compact_top_limit_mm": None})
    assert "compact_top_limit_mm" not in data


def gemischt(**regale):
    data = kompakt(nr=3, compact_top_limit_mm=70)
    rack_store.apply_config(data, {"rack_overrides": regale})
    return data


def test_je_regal():
    data = gemischt(**{"1": {"rack_type": "compact", "compact_top_open": True, "compact_top_limit_mm": 40},
                       "2": {"rack_type": "compact", "compact_top_open": True, "compact_top_limit_mm": None},
                       "3": {"rack_type": "compact", "content": "empty"}})
    limit = [rack_logic.compact_top_limit(rack_logic.rack_cfg(data, r)) for r in (1, 2, 3)]
    assert limit == [40, None, 70]
    assert rack_logic.storable(0, data)["max_height_mm"] is None
    rack_store.apply_config(data, {"num_racks": 3})             # noch einmal speichern ändert nichts
    assert [rack_logic.compact_top_limit(rack_logic.rack_cfg(data, r)) for r in (1, 2, 3)] == limit
    assert rack_logic.store_slot(data, 50) == "1-2"
    with pytest.raises(ValueError, match="compact_top_limit_mm"):
        gemischt(**{"1": {"rack_type": "compact", "compact_top_limit_mm": 0}})


def test_original_regal_daneben_bleibt_unberuehrt():
    data = gemischt(**{"1": {"rack_type": "standard", "slots_per_rack": 6, "slot_height_mm": 50, "magazine_slot": 7}})
    assert rack_logic.store_slot(data, 60).startswith("1-")
    assert rack_logic.store_slot(data, 300, taken={"1-1"}).startswith("2-")


def test_profil_nimmt_den_wert_mit(tmp_path, monkeypatch):
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    storage.write_json(rack_store.SLOTS_PATH, mit_grenze())
    assert profiles._current_rack_config()["compact_top_limit_mm"] == 70
    antwort = rack_manager.get_all()
    assert antwort["compact_top_limit_mm"] == antwort["racks"][0]["compact_top_limit_mm"] == 70
    assert antwort["limits"]["compact_top_limit_mm"] == (1.0, 1000.0)
    assert antwort["compact_store_lift_mm"] is None or antwort["compact_store_lift_mm"] >= 0


def test_hub_und_platz_am_feld():
    assert rack_logic.compact_store_lift(store_room.planning(mit_grenze(), geometrie())) == (13, 17)
    assert rack_logic.compact_store_lift(mit_grenze()) == (None, None)


def test_bedeutung_an_einer_stelle(monkeypatch):
    """Soll der Hub in der Grenze stecken, ändert _top_reach Wahl, Tor, Höchstwert und Meldung."""
    monkeypatch.setattr(rack_logic, "_top_reach", lambda h, d: float(h or 0) + 13)
    data = mit_grenze()
    assert rack_logic.store_slot(data, 57) == "1-1" and rack_logic.store_slot(data, 57.1) == "1-2"
    assert rack_logic.store_blocker(data, 1, 1, 58) == ("top_limit", "57")
    assert rack_logic.storable(0, data)["max_height_mm"] == 57 + 320


def test_fremdes_profil_lockert_nie():
    eigen = mit_grenze()
    for wert, gilt in ((200, 70), (40, 40), (None, 70)):
        fremd = {"rack_type": "compact", "compact_top_open": True, "compact_top_limit_mm": wert}
        data = mit_grenze()
        rack_store.apply_config(data, profiles.rack_body(fremd, eigen))
        assert data["compact_top_limit_mm"] == gilt
    data = mit_grenze()                                  # das eigene Backup stellt genau wieder her
    rack_store.apply_config(data, profiles.rack_body({"rack_type": "compact", "compact_top_limit_mm": 200}, eigen,
                                                     from_backup=True))
    assert data["compact_top_limit_mm"] == 200


def test_fremdes_profil_oeffnet_ein_geschlossenes_regal_nicht():
    fremd = {"rack_type": "compact", "compact_top_open": True, "compact_top_limit_mm": 200}
    data = kompakt(top_open=False)
    rack_store.apply_config(data, profiles.rack_body(fremd, kompakt(top_open=False)))
    assert data["compact_top_open"] is False
    data = kompakt(nr=3, top_open=False)
    rack_store.apply_config(data, {"rack_overrides": {"1": {"rack_type": "compact", "slots_per_rack": 15}}})
    body = profiles.rack_body({**fremd, "rack_overrides": data["rack_overrides"]}, data)
    assert "compact_top_open" not in body
    assert profiles.rack_body(fremd, kompakt(top_open=False), from_backup=True)["compact_top_open"] is True


def test_alte_gemischte_anlage_bekommt_keinen_neuen_schluessel():
    data = kompakt(nr=2)
    rack_store.apply_config(data, {"rack_overrides": {
        "1": {"rack_type": "standard", "slots_per_rack": 6, "slot_height_mm": 50, "magazine_slot": 7},
        "2": {"rack_type": "compact", "slots_per_rack": 20}}})
    assert "compact_top_limit_mm" not in str(data)


def test_wieder_alle_gleich_behaelt_die_kleinste_grenze(tmp_path, monkeypatch):
    from app.services import rack_setup
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    data = kompakt(nr=3)
    rack_store.apply_config(data, {"rack_overrides": {
        str(r): {"rack_type": "compact", "compact_top_limit_mm": mm} for r, mm in ((1, 80), (2, 70))}})
    storage.write_json(rack_store.SLOTS_PATH, data)
    geo = tmp_path / "geo.json"
    storage.write_json(str(geo), geometrie())
    neu = rack_setup.rebuild({}, str(geo))
    assert not rack_logic.is_mixed(neu) and neu["compact_top_limit_mm"] == 70


@pytest.mark.parametrize("eigen, gilt", [
    ({"compact_top_open": False}, {"compact_top_open": False}),                       # „zu“ ist die strengste Angabe
    ({"compact_top_limit_mm": 70, "content": "none"}, {"compact_top_limit_mm": 70}),  # „Kein Regal“ wird wieder eines
])
def test_wieder_alle_gleich_nimmt_die_strengste_angabe(tmp_path, monkeypatch, eigen, gilt):
    from app.services import rack_setup
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    data = kompakt(nr=3)
    rack_store.apply_config(data, {"rack_overrides": {"2": {"rack_type": "compact", **eigen}}})
    storage.write_json(rack_store.SLOTS_PATH, data)
    storage.write_json(str(tmp_path / "geo.json"), geometrie())
    neu = rack_setup.rebuild({}, str(tmp_path / "geo.json"))
    assert not rack_logic.is_mixed(neu) and gilt.items() <= neu.items()
    assert "compact_tops_kept" not in neu


# ── Die eigene Angabe eines Regals geht nicht still verloren ────────────────

def grenzen(data):
    return [rack_logic.compact_top_limit(rack_logic.rack_cfg(data, r)) for r in rack_logic.rack_numbers(data)]


STANDARD = {"rack_type": "standard", "slots_per_rack": 6, "slot_height_mm": 50, "magazine_slot": 7}


def eigene(**regale):
    """Gemeinsam ohne Grenze, einzelne Regale mit eigener."""
    data = kompakt(nr=3)
    rack_store.apply_config(data, {"rack_overrides": regale})
    return data


@pytest.mark.parametrize("regal", [{"rack_type": "compact"}, {"rack_type": "compact", "slots_per_rack": 20}])
def test_weniger_und_wieder_mehr_regale(regal):
    data = eigene(**{"3": {**regal, "compact_top_limit_mm": 70}})
    rack_store.apply_config(data, {"num_racks": 2})
    assert grenzen(data) == [None, None] and not rack_logic.is_mixed(data)
    data = storage.json.loads(storage.json.dumps(data))             # übersteht Datei und Laden
    rack_store._normalize(data)
    rack_store.apply_config(data, {"slot_tolerance_mm": 5})         # etwas anderes speichern
    rack_store.apply_config(data, {"num_racks": 3})
    assert grenzen(data) == [None, None, 70]
    assert "compact_tops_kept" not in data


def test_zurueckgekommenes_regal_bleibt_oben_zu():
    data = eigene(**{"3": {"rack_type": "compact", "compact_top_open": False}})
    rack_store.apply_config(data, {"num_racks": 2})
    rack_store.apply_config(data, {"num_racks": 3})
    assert rack_logic.compact_top_open(rack_logic.rack_cfg(data, 3)) is False


def test_ausdrueckliche_angabe_geht_vor():
    data = eigene(**{"3": {"rack_type": "compact", "compact_top_limit_mm": 70}})
    rack_store.apply_config(data, {"num_racks": 2})
    rack_store.apply_config(data, {"num_racks": 3, "rack_overrides": {
        "3": {"rack_type": "compact", "compact_top_open": True, "compact_top_limit_mm": None}}})
    assert grenzen(data) == [None] * 3 and "compact_tops_kept" not in data


def test_original_und_wieder_kompakt():
    data = eigene(**{"3": {"rack_type": "compact", "compact_top_limit_mm": 70}})
    rack_store.apply_config(data, {"rack_overrides": {"3": STANDARD}})
    assert data["compact_tops_kept"] == {"3": {"compact_top_limit_mm": 70}}
    rack_store.apply_config(data, {"rack_overrides": {"3": {"rack_type": "compact"}}})
    assert grenzen(data) == [None, None, 70]


@pytest.mark.parametrize("gemerkt, gemeinsam, gilt", [(70, 40, 40), (40, 70, 40)])
def test_gemerktes_lockert_einen_strengeren_gemeinsamen_wert_nie(gemerkt, gemeinsam, gilt):
    wieder_da = {"num_racks": 3, "compact_top_limit_mm": gemeinsam}
    backup = {**wieder_da, "rack_type": "compact", "compact_top_open": True}
    for body in (lambda d: wieder_da, lambda d: profiles.rack_body(backup, d, from_backup=True)):
        data = eigene(**{"3": {"rack_type": "compact", "compact_top_limit_mm": gemerkt}})
        rack_store.apply_config(data, {"num_racks": 2})
        rack_store.apply_config(data, body(data))
        assert grenzen(data) == [gemeinsam, gemeinsam, gilt]


def test_eigenes_zu_ueberlebt_das_angleichen():
    data = eigene(**{"1": {"rack_type": "compact", "compact_top_open": False}, "3": STANDARD})
    rack_store.apply_config(data, {"compact_top_open": False})
    rack_store._normalize(data)
    rack_store.apply_config(data, {"compact_top_open": True})
    assert [rack_logic.compact_top_open(rack_logic.rack_cfg(data, r)) for r in (1, 2)] == [False, True]


def test_sind_alle_gleich_gilt_nur_noch_der_gemeinsame_wert():
    data = eigene(**{"1": {"rack_type": "compact", "compact_top_limit_mm": 70}})
    rack_store.apply_config(data, {"compact_top_limit_mm": 70})
    assert not rack_logic.is_mixed(data)            # das Formular zeigt ab jetzt EINEN Wert für alle
    rack_store.apply_config(data, {"compact_top_limit_mm": 200})
    assert grenzen(data) == [200] * 3


@pytest.mark.parametrize("vorher, danach, kept", [
    ({"3": STANDARD}, [70, 70, 70], None),                                    # wird mit gleich
    ({"2": {"rack_type": "compact", "slots_per_rack": 20}}, [None, None], {"3": {"compact_top_limit_mm": 70}})])
def test_wieder_alle_gleich_kennt_gemerktes(tmp_path, monkeypatch, vorher, danach, kept):
    from app.services import rack_setup
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    data = eigene(**{"3": {"rack_type": "compact", "compact_top_limit_mm": 70}})
    rack_store.apply_config(data, {"num_racks": len(danach), "rack_overrides": vorher})
    assert data["compact_tops_kept"] == {"3": {"compact_top_limit_mm": 70}}
    storage.write_json(rack_store.SLOTS_PATH, data)
    storage.write_json(str(tmp_path / "geo.json"), geometrie())
    neu = rack_setup.rebuild({}, str(tmp_path / "geo.json"))
    assert not rack_logic.is_mixed(neu) and grenzen(neu) == danach
    assert neu.get("compact_tops_kept") == kept


def test_wieder_alle_gleich_lockert_den_gemeinsamen_wert_nicht(tmp_path, monkeypatch):
    from app.services import rack_setup
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    data = mit_grenze(80, nr=1)
    rack_store.apply_config(data, {"rack_overrides": {"1": {"rack_type": "compact", "compact_top_limit_mm": 90}}})
    storage.write_json(rack_store.SLOTS_PATH, data)
    storage.write_json(str(tmp_path / "geo.json"), geometrie())
    assert rack_setup.rebuild({}, str(tmp_path / "geo.json"))["compact_top_limit_mm"] == 80


@pytest.mark.parametrize("kaputt", [[], "x", {"3": 5}, {"3": {"compact_top_limit_mm": "x"}}, {"x": {}}, {"11": {}},
                                     {"3": {"compact_top_open": "false"}}])
def test_kaputt_gemerktes_wird_gemeldet(kaputt):
    with pytest.raises(ValueError, match="compact_to"):
        rack_store._normalize({**kompakt(), "compact_tops_kept": kaputt})


def test_zu_uebersteht_lauter_original_regale(tmp_path, monkeypatch):
    """Der Assistent belegt ein neues Kompakt-Regal mit dem, was hier gemeldet wird."""
    from app.services import rack_setup
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    data = rack_store.load()
    assert rack_manager.get_all()["compact_top_known"] is False          # nie eingerichtet
    rack_store.apply_config(data, {"num_racks": 3, "rack_overrides": {"3": {"rack_type": "compact", "compact_top_open": False}}})
    storage.write_json(rack_store.SLOTS_PATH, data)
    storage.write_json(str(tmp_path / "geo.json"), geometrie())
    rack_setup.rebuild({}, str(tmp_path / "geo.json"))
    antwort = rack_manager.get_all()
    assert antwort["rack_type"] == "standard" and not antwort["mixed"]
    assert antwort["compact_top_known"] is True and antwort["compact_top_open"] is False
    fremd = {"rack_type": "standard", "compact_top_open": True}
    assert "compact_top_open" not in profiles.rack_body(fremd, rack_store.load())


def test_gemerktes_und_backup_das_strengere_gilt():
    data = {**kompakt(nr=2), "compact_tops_kept": {"3": {"compact_top_limit_mm": 70}, "4": {"compact_top_open": False}}}
    rack_store.apply_config(data, {"compact_tops_kept": {"3": {"compact_top_limit_mm": 90}, "4": {"compact_top_limit_mm": 50}}})
    assert data["compact_tops_kept"] == {"3": {"compact_top_limit_mm": 70},
                                         "4": {"compact_top_limit_mm": 50, "compact_top_open": False}}


def test_backup_bringt_gemerktes_mit():
    quelle = eigene(**{"3": {"rack_type": "compact", "compact_top_limit_mm": 70}})
    rack_store.apply_config(quelle, {"num_racks": 2})
    neu = kompakt(nr=2)
    rack_store.apply_config(neu, profiles.rack_body(quelle, neu, from_backup=True))
    rack_store.apply_config(neu, {"num_racks": 3})
    assert grenzen(neu) == [None, None, 70]


def test_gemeinsamer_wert_gleicht_sich_an_und_wieder_weg():
    data = eigene(**{"1": {"rack_type": "compact", "compact_top_limit_mm": 70}, "3": STANDARD})
    rack_store.apply_config(data, {"compact_top_limit_mm": 70})
    rack_store._normalize(data)
    rack_store.apply_config(data, {"compact_top_limit_mm": 200})
    assert grenzen(data)[:2] == [70, 200]


@pytest.mark.parametrize("backup", [
    {"num_racks": 3, "rack_type": "compact", "compact_top_open": True},                       # lauter gleiche
    {"num_racks": 3, "rack_type": "compact", "compact_top_open": True,
     "rack_overrides": {"1": {"slots_per_rack": 20}}},                                        # Abweichung ohne Grenze
    {"num_racks": 3, "rack_overrides": {                                                      # andere gemeinsame Bauart
        str(r): {"rack_type": "compact", "slots_per_rack": 23, "slot_height_mm": 16, "compact_top_open": True}
        for r in (1, 2, 3)}}])
def test_aelteres_backup_nimmt_die_grenze_nicht_weg(backup):
    for data in (eigene(**{"1": {"rack_type": "compact", "compact_top_limit_mm": 70}}), mit_grenze(70, nr=3)):
        vorher = grenzen(data)
        rack_store.apply_config(data, profiles.rack_body(backup, data, from_backup=True))
        assert grenzen(data) == vorher


def test_aelteres_backup_laesst_die_eigene_neben_einer_gemeinsamen_grenze():
    data = mit_grenze(80, nr=3)
    rack_store.apply_config(data, {"rack_overrides": {"3": {"rack_type": "compact", "compact_top_limit_mm": 70}}})
    backup = {"num_racks": 3, "rack_type": "compact", "compact_top_open": True}
    rack_store.apply_config(data, profiles.rack_body(backup, data, from_backup=True))
    assert grenzen(data) == [80, 80, 70]


def test_aelteres_backup_macht_ein_original_regal_kompakt(tmp_path, monkeypatch):
    """„Alle Regale gleich“ zu Original trägt die Grenze beim gemeinsamen Wert ein. Ein älteres
    gemischtes Backup nennt sie nicht, der Halter ist aber noch da."""
    from app.services import rack_setup
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    regal = {"rack_type": "compact", "slots_per_rack": 20, "compact_top_open": True}
    alt = {"rack_type": "standard", "num_racks": 3, "rack_overrides": {"3": regal}}
    data = rack_store.load()
    rack_store.apply_config(data, {**alt, "rack_overrides": {"3": {**regal, "compact_top_limit_mm": 70}}})
    storage.write_json(rack_store.SLOTS_PATH, data)
    storage.write_json(str(tmp_path / "geo.json"), geometrie())
    data = rack_setup.rebuild({}, str(tmp_path / "geo.json"))
    assert data["rack_type"] == "standard" and data["compact_top_limit_mm"] == 70
    rack_store.apply_config(data, profiles.rack_body(alt, data, from_backup=True))
    assert grenzen(data)[2] == 70
    # Nennt das Backup ausdrücklich eine andere, gilt sie.
    data = {**rack_store.load(), "rack_type": "standard", "compact_top_limit_mm": 70}
    neu = {**alt, "rack_overrides": {"3": {**regal, "compact_top_limit_mm": 90}}}
    rack_store.apply_config(data, profiles.rack_body(neu, data, from_backup=True))
    assert grenzen(data)[2] == 90


def test_aelteres_backup_an_gemischter_anlage():
    """Regal 3 ist hier Original, im Backup Kompakt: Für es gilt die gemeinsame Grenze."""
    data = mit_grenze(70, nr=3)
    rack_store.apply_config(data, {"rack_overrides": {"3": STANDARD}})
    kompakt_regal = {"rack_type": "compact", "slots_per_rack": 23, "slot_height_mm": 16, "compact_top_open": True}
    backup = {"num_racks": 3, "rack_type": "standard", "rack_overrides": {str(r): kompakt_regal for r in (1, 2, 3)}}
    rack_store.apply_config(data, profiles.rack_body(backup, data, from_backup=True))
    assert grenzen(data) == [70, 70, 70]


def test_backup_mit_grenze_stellt_genau_her():
    quelle = eigene(**{"1": {"rack_type": "compact", "compact_top_limit_mm": 90}})
    data = eigene(**{"1": {"rack_type": "compact", "compact_top_limit_mm": 70}})
    rack_store.apply_config(data, profiles.rack_body(quelle, data, from_backup=True))
    assert grenzen(data) == [90, None, None]


def test_backup_und_profil_mit_weniger_regalen():
    data = eigene(**{"3": {"rack_type": "compact", "compact_top_limit_mm": 70}})
    body = profiles.rack_body({"num_racks": 2, "rack_type": "compact"}, data, from_backup=True)
    rack_store.apply_config(data, body)
    rack_store.apply_config(data, {"num_racks": 3})
    assert grenzen(data) == [None, None, 70]


# ── Farm ────────────────────────────────────────────────────────────────────

@pytest.fixture
def farm(tmp_path, monkeypatch):
    data = mit_grenze()
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    storage.write_json(rack_store.SLOTS_PATH, data)
    monkeypatch.setattr(af, "_rack_data", lambda *a, **k: rack_store.load())
    monkeypatch.setattr(af, "_planned", lambda d: store_room.planning(d, geometrie()) if d else d)
    monkeypatch.setattr(af, "_taken_slots", lambda *a: set())
    return data


def test_tor_vor_dem_einlagern_rechnet_wie_die_wahl(farm):
    job = {"id": 1, "slot": "1-1", "object_height_mm": 84.5, "reserved_height_mm": 84.5,
           "print_height_mm": 65.0, "height_exact": True}
    assert af._store_problem(job) is None
    assert "höchstens 70 mm" in af._store_problem({**job, "height_exact": False})[0]
    assert "Höhe des Drucks unbekannt" in af._store_problem({"id": 1, "slot": "1-1"})[0]
    assert af._find_slot_for_height(84.5, real_mm=65.0) == "1-1"
    assert af._find_slot_for_height(84.5) == "1-2"


def test_vorschau_rechnet_wie_die_farm(farm):
    jobs = [{"id": 1, "status": "pending", "object_height_mm": 179.9, "print_height_mm": 138.4, "height_exact": True}]
    daten = {**farm, "slots": {**farm["slots"], "1-21": {**farm["slots"]["1-21"], "empty_plate": True}}}
    assert forecast.plan(daten, jobs)["jobs"][0]["slot"] == "1-6"


def test_ablegen_von_hand(farm, monkeypatch):
    from fastapi import HTTPException
    gesperrt = []
    monkeypatch.setattr(af, "_lock_hand_slot", lambda slot, h=None: gesperrt.append(slot))
    monkeypatch.setitem(af._farm, "arm", {"holding": "printed", "job_id": 1})
    monkeypatch.setitem(af._farm, "jobs", [{"id": 1, "object_height_mm": 100.0, "print_height_mm": 80.0,
                                            "height_exact": True}])
    with pytest.raises(HTTPException) as e:
        af.hand_store(["1-2", "1-1"])
    assert e.value.status_code == 409 and gesperrt == []
    af.hand_store(["1-2"])
    assert gesperrt == ["1-2"]
    monkeypatch.setitem(af._farm, "jobs", [])            # Höhe unbekannt: so hoch, wie der Arm holt
    with pytest.raises(HTTPException, match="Höhe des Drucks unbekannt"):
        af.hand_store(["1-2"])
    af.hand_store(["1-21"])                              # tief genug auch dafür


def test_ablegen_von_hand_sperrt_im_fach_nur(farm, monkeypatch):
    """Lösen und Herausfahren: Der Arm steckt schon im Fach und muss heraus."""
    gesperrt = []
    monkeypatch.setattr(af, "_lock_hand_slot", lambda slot, h=None: gesperrt.append(slot))
    monkeypatch.setitem(af._farm, "arm", {"holding": "unknown"})
    monkeypatch.setitem(af._farm, "jobs", [])
    af.hand_store(["1-1"], inside=True)
    assert gesperrt == ["1-1"]


def test_info_fuer_den_slicer(farm, monkeypatch):
    from app.db.database import init_db
    init_db()
    monkeypatch.setattr(slicer, "_planned", lambda d: store_room.planning(d, geometrie()))
    assert slicer.info()["limits"]["rack"]["max_height_mm"] == 390
