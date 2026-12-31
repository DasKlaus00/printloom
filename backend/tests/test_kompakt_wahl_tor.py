"""Kompakt-Regal: Fachwahl und Tore prüfen dasselbe; der Griff rechnet mit dem Greifer.

Was die Wahl nimmt, lehnt kein Tor ab. Passt ein reserviertes Fach nicht mehr und liegt der Druck
noch im Drucker, bucht das Auswurf-Tor um. Daten in der echten Form.
"""
import asyncio
import random
import time

import pytest

from app.services import (compact_dry_run, farm_help, geometry_store, plate_target, rack_logic,
                          rack_store, start_checks, storage, store_room)
from app.services import ottoeject_motion as motion

from test_kompakt_hoehe import ablegen, geometrie, job, kompakt


def regal(greifer=5, frei=80, **kw):
    return kompakt(compact_gripper_mm=greifer, compact_headroom_mm=frei, **kw)


@pytest.fixture
def farm(monkeypatch, tmp_path):
    """Regal und Geometrie in einem eigenen Ordner, wie auf der Anlage aus Dateien gelesen."""
    pytest.importorskip("fastapi")
    from app.routers import autofarm as af
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    monkeypatch.setattr(geometry_store, "PATH", str(tmp_path / "geometry.json"))

    def los(data, geom, **stand):
        rack_store.save(data)
        storage.write_json(geometry_store.PATH, geom)
        monkeypatch.setattr(af, "_rack_data", rack_store.load)
        monkeypatch.setattr(af, "_load_farm_geometry", lambda: geom)
        for k, v in {"jobs": [], "running": False, "bed": "printed", "geometry": geom,
                     "current_job_id": 1, "_cycle": [{"type": "app_op", "value": "store"}], **stand}.items():
            monkeypatch.setitem(af._farm, k, v)
        return af
    return los


def reserviert(af, data, slot, hoehe):
    ablegen(data, slot, hoehe, "printing")
    rack_store.save(data)
    eintrag = {**job(hoehe, slot), "status": "printing", "fileName": "teil.3mf"}
    af._farm["jobs"] = [eintrag]
    return eintrag


# ── Wahl und Tor ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("zugabe, geom, hoehe, belegt", [
    (18, dict(high=13), 30.5, {"1-1": 4}),                                   # 3 Fächer nach mm, 4 nach Zugabe
    (12, dict(high=5, in_=0, release=8), 21, {"1-1": 4, "1-5": 1, "1-10": 1}),
    (8, dict(high=13, slot_trim={"1-3": {"z": -1}}), 16, {"1-1": 4, "1-5": 1, "1-10": 1}),
])
def test_gewaehltes_fach_laesst_das_tor_durch(farm, zugabe, geom, hoehe, belegt):
    data = regal(compact_clearance_mm=zugabe)
    for slot, h in belegt.items():
        ablegen(data, slot, h)
    af = farm(data, geometrie(**geom))
    slot = af._find_slot_for_height(hoehe, exclude_job_id=1)
    assert slot
    assert af._store_problem(reserviert(af, data, slot, hoehe)) is None, slot


def test_zufall_nichts_gewaehlt_was_das_tor_ablehnt(farm):
    rng = random.Random(7)
    gewaehlt = 0
    for _ in range(600):
        spr = rng.choice([8, 16, 21])
        data = kompakt(spr=spr, top_open=rng.random() < .6, compact_clearance_mm=rng.choice([0, 8, 12, 20]))
        if rng.random() < .7:
            data.update(compact_gripper_mm=rng.choice([3, 8, 14]), compact_headroom_mm=rng.choice([10, 60, 200]))
        for s in range(1, spr + 1):
            wurf = rng.random()
            if wurf < .2:
                ablegen(data, f"1-{s}", round(rng.uniform(1, 40), 1))
            elif wurf < .28:
                data["slots"][f"1-{s}"]["empty_plate"] = True
            elif wurf < .31:
                data["slots"][f"1-{s}"]["status"] = rng.choice(["off", "locked"])
        geom = geometrie(high=rng.choice([2, 5, 13]), in_=rng.choice([0, 7]), release=rng.choice([8, 18]),
                         slot_trim={f"1-{rng.randint(1, spr)}": {"z": rng.choice([-2, -1, 1, 2])}})
        geplant = store_room.planning(data, geom)
        hoehe = round(rng.uniform(1, 70), 1)
        slot = rack_logic.store_slot(geplant, hoehe, upcoming=[20, 5] if rng.random() < .1 else ())
        if not slot:
            continue
        gewaehlt += 1
        rack, fach = (int(x) for x in slot.split("-"))
        assert rack_logic.store_blocker(rack_logic.rack_cfg(geplant, rack), rack, fach, hoehe) is None
    assert gewaehlt > 150


def test_gemischt_mit_massen_und_leerplatte(farm):
    data = regal(nr=2)
    data["rack_overrides"] = {"2": {"content": "prints"}}
    data["slots"]["1-1"]["empty_plate"] = True
    ablegen(data, "1-10", 4)
    ablegen(data, "2-10", 4)
    af = farm(data, geometrie())
    assert af._find_slot_for_height(4, exclude_job_id=1)
    assert af._forecast([{"id": 2, "status": "pending", "object_height_mm": 4}])["jobs"][0]["slot"]


@pytest.mark.parametrize("greifer", [5, None])
@pytest.mark.parametrize("status, hoehe", [("done", 60), ("locked", None), ("occupied", None)])
def test_tor_sieht_was_von_weiter_unten_herauf_reicht(farm, status, hoehe, greifer):
    data = regal(greifer=greifer)
    af = farm(data, geometrie())
    eintrag = reserviert(af, data, "1-1", 10)
    assert af._store_problem(eintrag) is None
    ablegen(data, "1-4", hoehe, status)                       # während des Drucks von Hand
    rack_store.save(data)
    assert af._store_problem(eintrag)


# ── Umbuchen vor dem Auswerfen ──────────────────────────────────────────────

def _tor(af, monkeypatch, eintrag, beim_halt=None):
    halte = []

    async def halten(text, push, *, cls):
        halte.append((cls, text))
        assert len(halte) < 5, halte
        if beim_halt:
            beim_halt()

    async def frei(*a, **k):
        pass
    monkeypatch.setattr(af, "_hold_until_resumed", halten)
    monkeypatch.setattr(af, "_eject_gates", frei)
    asyncio.run(af._eject_room_gate(eintrag, object()))
    return halte


def test_auswurf_tor_bucht_auf_ein_passendes_fach_um(farm, monkeypatch):
    data = kompakt()
    ablegen(data, "1-1", 4)
    af = farm(data, geometrie())
    eintrag = reserviert(af, data, "1-3", 20)                 # mit kleinerer Zugabe reserviert: braucht heute 3 Fächer
    assert af._store_problem(eintrag)
    assert _tor(af, monkeypatch, eintrag) == []
    slots = rack_store.load()["slots"]
    neu = eintrag["slot"]
    assert neu != "1-3" and slots["1-3"]["status"] == "free" and slots["1-3"]["object_height_mm"] is None
    assert (slots[neu]["status"], slots[neu]["object_height_mm"], slots[neu]["file_name"]) == ("printing", 20, "teil.3mf")
    assert af._store_problem(eintrag) is None


def test_ohne_passendes_fach_haelt_es_und_laesst_die_reservierung(farm, monkeypatch):
    data = kompakt(spr=3, top_open=False)
    ablegen(data, "1-1", 4)
    af = farm(data, geometrie())
    eintrag = reserviert(af, data, "1-3", 20)

    def raeumen():
        ablegen(data, "1-1", None, "free")
        rack_store.save(data)
    halte = _tor(af, monkeypatch, eintrag, raeumen)
    assert [c for c, _ in halte] == ["slot_blocked"]
    assert rack_store.load()["slots"]["1-3"]["status"] == "printing"


@pytest.mark.parametrize("aendern", ["free", "done", "locked", "occupied"])
def test_geaenderte_reservierung_wird_vor_dem_auswerfen_erkannt(farm, monkeypatch, aendern):
    data = kompakt()
    af = farm(data, geometrie())
    eintrag = reserviert(af, data, "1-1", 10)
    data["slots"]["1-1"].update(status=aendern, object_height_mm=None if aendern == "free" else 10)
    rack_store.save(data)
    halte = _tor(af, monkeypatch, eintrag)
    # Ein von Hand geänderter Eintrag (dort liegt womöglich ein Druck): erst nachsehen lassen.
    assert [c for c, _ in halte] == ([] if aendern == "free" else ["slot_blocked"])
    slots = rack_store.load()["slots"]
    assert slots[eintrag["slot"]]["status"] == "printing"
    if aendern == "free":
        assert eintrag["slot"] == "1-1"                       # leer und passend: neu reserviert
    else:
        assert eintrag["slot"] != "1-1" and slots["1-1"]["status"] == aendern   # Eintrag von Hand bleibt


def test_geaenderte_reservierung_ohne_ersatz_haelt(farm, monkeypatch):
    data = kompakt(spr=2, top_open=False)
    ablegen(data, "1-2", 4)
    af = farm(data, geometrie())
    eintrag = reserviert(af, data, "1-1", 10)
    ablegen(data, "1-1", 10, "done")
    rack_store.save(data)

    def herausnehmen():
        af._farm["bed"] = "empty"
    with pytest.raises(af._TakenByHand):
        _tor(af, monkeypatch, eintrag, herausnehmen)


def test_zyklus_ohne_einlagern_prueft_keine_reservierung(farm, monkeypatch):
    data = kompakt()
    af = farm(data, geometrie(), _cycle=[{"type": "app_op", "value": "eject"}])
    eintrag = {**job(10, "1-1"), "status": "printing"}        # Fach nicht reserviert
    assert _tor(af, monkeypatch, eintrag) == []
    assert eintrag["slot"] == "1-1"


@pytest.mark.parametrize("bett, greifer, angeboten", [
    ("printed", "none", True), ("printing", "none", True), ("empty", "none", False),
    ("empty", "printed", False), ("printed", "printed", False), ("plate", "none", False)])
def test_bett_leer_nur_solange_der_druck_im_drucker_liegt(bett, greifer, angeboten):
    hilfe = farm_help.help_for("slot_blocked", {"running": True, "paused": True, "bed": bett, "holding": greifer})
    assert ("confirm_bed_empty" in hilfe["actions"]) is angeboten
    assert farm_help.after_confirm("slot_blocked", "none", "empty") == "confirmed"


# ── Greifer beim Holen ──────────────────────────────────────────────────────

def _leerplatte_ueber_druck(greifer):
    """Platte in 1-1, 23 mm Druck 48 mm darunter: 24 mm frei, der Greifer braucht 5 mm samt Dicke."""
    data = regal(greifer=greifer)
    data["slots"]["1-1"]["empty_plate"] = True
    ablegen(data, "1-4", 23)
    return data


@pytest.mark.parametrize("greifer, geht", [(10, True), (20, False), (None, True)])
def test_holen_rechnet_mit_der_greiferdicke(farm, greifer, geht):
    data = _leerplatte_ueber_druck(greifer)
    geom = geometrie()
    af = farm(data, geom)
    assert rack_logic.compact_pickable(store_room.planning(data, geom)) == ([(1, 1)] if geht else [])
    assert (start_checks.grab_problem(geom, data, "grab", 1, 1) is None) is geht
    assert (plate_target.plate_problem(data, "1-1") is None) is geht
    assert (af._magazine_count(rack_store.load()) == 1) is geht


def test_neue_platte_nicht_wo_der_greifer_nicht_hinkommt(farm):
    data = _leerplatte_ueber_druck(20)
    data["slots"]["1-1"]["empty_plate"] = False
    farm(data, geometrie())
    assert rack_store.place_empty_plates(data, 1) != ["1-1"]


@pytest.mark.parametrize("status", ["locked", "occupied"])
def test_belegt_ohne_hoehe_gilt_fuer_den_greifer_nach_oben_offen(status):
    data = regal()
    data["slots"]["1-1"]["empty_plate"] = True
    data["slots"]["1-3"].update(status=status)
    assert rack_logic.compact_pickable(data) == []            # auch ohne Geometrie (Bestandsanzeige)
    assert rack_logic.compact_pickable(store_room.planning(data, geometrie())) == []


def test_platte_in_fach_1_stoesst_oben_nicht_an(farm):
    data = regal(frei=5)                                      # Hub beim Holen 5 mm plus 1 mm Platte
    data["slots"]["1-1"]["empty_plate"] = True
    geom = geometrie()
    farm(data, geom)
    assert "anzuheben" in start_checks.grab_problem(geom, data, "grab", 1, 1)
    assert rack_logic.compact_pickable(store_room.planning(data, geom)) == []


def test_zielfach_sperrt_den_reservierten_druck_nicht(farm):
    data = regal(spr=16, greifer=12)
    data["slot_height_mm"] = 14
    geom = geometrie(high=5, in_=0, release=18,
                     rack_geo={"1": {"x": 300, "y_engage": 340, "first_z": 340, "slot_gap": -16}})
    af = farm(data, geom)
    eintrag = reserviert(af, data, af._find_slot_for_height(3, exclude_job_id=1), 3)
    ziel = plate_target.target(rack_store.load())
    assert ziel
    data["slots"][ziel]["empty_plate"] = True
    rack_store.save(data)
    assert af._store_problem(eintrag) is None, ziel


# ── Ablegen: Trockenlauf und Handfahrt ──────────────────────────────────────

def test_trockenlauf_plant_wie_die_farm(farm):
    data = kompakt()
    ablegen(data, "1-4", 4)
    data["slots"]["1-6"]["empty_plate"] = True
    geplant = store_room.planning(data, geometrie())
    _quelle, ziel = compact_dry_run.plan_slots(geplant)
    assert ziel
    rack, fach = (int(x) for x in ziel.split("-"))
    assert rack_logic.store_blocker(rack_logic.rack_cfg(geplant, rack), rack, fach, rack_logic.PLATE_MM) is None


def test_ablegen_unter_einer_platte_braucht_platz_fuer_den_hub():
    data = kompakt()
    data["slots"]["1-2"]["empty_plate"] = True

    def pruefen(fach, **kw):
        geom = motion.apply_rack_config(geometrie(**kw), data)
        return start_checks.store_problem(geom, data, "store", 1, fach)
    assert pruefen(3, high=13) == start_checks.STORE_LIFT.format(1)
    assert pruefen(3, high=5) is None
    assert pruefen(5, high=13) is None


@pytest.mark.parametrize("inhalt", [{"empty_plate": True}, {"status": "blocked"},
                                    {"status": "done", "object_height_mm": 5}])
def test_handfahrt_legt_nicht_direkt_ueber_etwas_liegendes(inhalt):
    """Beim Lösen senkt sich der Greifer unter die Fachhöhe und träfe, was darunter liegt."""
    data = kompakt()
    data["slots"]["1-8"].update(inhalt)
    geom = motion.apply_rack_config(geometrie(), data)
    assert start_checks.store_problem(geom, data, "store", 1, 7) == start_checks.STORE_BELOW.format("1-7")
    assert start_checks.store_problem(geom, data, "store", 1, 5) is None


def test_handfahrt_legt_nicht_in_einen_hohen_druck_von_unten():
    data = kompakt()
    data["slots"]["1-9"].update({"status": "done", "object_height_mm": 20})
    geom = motion.apply_rack_config(geometrie(), data)
    assert start_checks.store_problem(geom, data, "store", 1, 7) == start_checks.STORE_COVERED.format("1-7", "1-9")


def test_von_hand_eingelagert_und_bett_leer_bestaetigt_bucht_nicht_um(farm, monkeypatch):
    data = kompakt()
    af = farm(data, geometrie())
    eintrag = reserviert(af, data, "1-1", 10)
    ablegen(data, "1-1", 10, "done")
    rack_store.save(data)
    with pytest.raises(af._TakenByHand):
        _tor(af, monkeypatch, eintrag, lambda: af._farm.update(bed="empty"))
    assert eintrag["slot"] == "1-1"
    assert [k for k, s in rack_store.load()["slots"].items() if s["status"] != "free"] == ["1-1"]


def test_umbuchen_wartet_die_entnahme_frist_ab_und_speichert(farm, monkeypatch):
    """Während des Drucker-Tors drückt jemand „Entnommen“: Erst nach der Frist wird umgebucht."""
    data = kompakt()
    ablegen(data, "1-1", 4)
    af = farm(data, geometrie())
    eintrag = reserviert(af, data, "1-3", 20)                 # braucht heute 3 Fächer
    ablauf = []

    async def frist():
        ablauf.append(("frist", eintrag["slot"]))
        rack_store.HOLDS.pop("1-9", None)

    async def gespeichert():
        ablauf.append(("gespeichert", eintrag["slot"]))

    async def drucker_tor(device):
        if not ablauf:
            monkeypatch.setitem(rack_store.HOLDS, "1-9", time.monotonic() + 100)

    async def halten(*a, **k):
        raise AssertionError(a)
    monkeypatch.setattr(af, "_await_release", frist)
    monkeypatch.setattr(af, "_saved_gate", gespeichert)
    monkeypatch.setattr(af, "_eject_gates", drucker_tor)
    monkeypatch.setattr(af, "_hold_until_resumed", halten)
    asyncio.run(af._eject_room_gate(eintrag, object()))
    assert eintrag["slot"] != "1-3"
    assert ablauf == [("frist", "1-3"), ("gespeichert", eintrag["slot"])]


# ── Handgriff und Einmessen: keine Platte darunter wird vorher geholt ───────

def _zwei_platten(greifer=12):
    data = regal(greifer=greifer)
    for k in ("1-5", "1-6"):
        data["slots"][k]["empty_plate"] = True
    return data


@pytest.mark.parametrize("greifer, geht", [(12, False), (None, True)])
def test_handgriff_sieht_die_platte_direkt_darunter(greifer, geht):
    data, geom = _zwei_platten(greifer), geometrie()
    assert start_checks.grab_problem(geom, data, "grab", 1, 5) is None           # Farm holt 1-6 zuerst
    text = start_checks.grab_problem(geom, data, "grab", 1, 5, removable=set())
    assert (text is None) is geht and (geht or "Fach 1-6" in text)


# ── Leere Platten knapp unter dem Deckel ────────────────────────────────────

def _platte_oben():
    data = regal(frei=5)
    data["slots"]["1-1"]["empty_plate"] = True
    return data


def test_grund_oben_wird_so_genannt(farm):
    af = farm(_platte_oben(), geometrie())
    assert af._tight_top() == store_room.grip_text("1-1", "top")


def test_grund_oben_nicht_wenn_ein_druck_im_weg_ist(farm):
    af = farm(_leerplatte_ueber_druck(20), geometrie())
    assert af._tight_top() is None


@pytest.mark.parametrize("bett, angeboten", [("printed", True), ("empty", False)])
def test_hinweis_nennt_den_ausweg_nur_mit_knopf(bett, angeboten):
    hilfe = farm_help.help_for("slot_blocked", {"running": True, "paused": True, "bed": bett, "holding": "none"})
    assert ("Druck herausnehmen und bestätigen" in hilfe["fix"]) is angeboten


def test_zielfach_liest_die_geometrie_nur_einmal(farm, monkeypatch):
    data = kompakt()
    ablegen(data, "1-1", 4)
    farm(data, geometrie())
    lesen = []
    echt = geometry_store.load_raw
    monkeypatch.setattr(geometry_store, "load_raw", lambda: lesen.append(1) or echt())
    assert plate_target.target(rack_store.load())
    assert len(lesen) == 1
