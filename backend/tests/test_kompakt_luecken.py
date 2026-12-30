"""Kompakt-Regal: freie Fächer oberhalb von Drucken nutzen (W01).

Nur mit zwei gemessenen Maßen: Greiferdicke unter der Magnetfläche und freie Höhe über Fach 1.
Beispiel: 21 Fächer à 16 mm, Hub 13/7, Lösen 18. Daten in der echten Form.
"""
import pytest

from app.services import profiles, rack_logic, rack_store, store_room

from test_kompakt_hoehe import ablegen, geometrie, kompakt


def regal(greifer=5, frei=80, **kw):
    return kompakt(compact_gripper_mm=greifer, compact_headroom_mm=frei, **kw)


def planen(data, geom=None):
    return store_room.planning(data, geom or geometrie())


def beispiel(**kw):
    """Flacher Druck in Fach 3, darunter voll."""
    data = regal(**kw)
    for s in range(3, 22):
        ablegen(data, f"1-{s}", 4)
    return data


def test_hoher_druck_passt_in_fach_1_nie_in_fach_2():
    data = planen(beispiel())
    assert rack_logic.store_slot(data, 49) == "1-1"
    assert rack_logic.compact_room_problem(data, 1, 2, 49) == ("below", "1-3")    # Arm 2 mm unter Fach 3
    assert rack_logic.compact_room_problem(data, 1, 1, 49) is None


def test_freie_hoehe_ueber_fach_1_begrenzt():
    assert rack_logic.store_slot(planen(beispiel(frei=66)), 49) == "1-1"       # 49 + 13 + 4
    assert rack_logic.store_slot(planen(beispiel(frei=65)), 49) is None


@pytest.mark.parametrize("greifer, frei", [(None, 80), (5, None), (None, None)])
def test_ohne_beide_masse_bleibt_alles_beim_alten(greifer, frei):
    data = beispiel(greifer=greifer, frei=frei)
    assert rack_logic.compact_gap_values(planen(data)) is None
    assert rack_logic.store_slot(planen(data), 49) is None


def test_eigener_g_code_nutzt_keine_luecken():
    assert rack_logic.store_slot(planen(beispiel(), geometrie(gcode_override={"store": "G1"})), 4) is None


def test_erst_unter_den_untersten_dann_luecken():
    data = regal()
    ablegen(data, "1-3", 4)
    ablegen(data, "1-10", 4)
    assert rack_logic.store_slot(planen(data), 4) == "1-12"
    for s in range(12, 22):
        ablegen(data, f"1-{s}", 4)
    assert rack_logic.store_slot(planen(data), 4) == "1-1"


def test_auch_ueber_alle_regale_erst_anhaengen():
    data = regal(nr=2)
    ablegen(data, "1-21", 4)
    assert rack_logic.store_slot(planen(data), 4) == "2-1"


@pytest.mark.parametrize("status, hoehe", [("done", None), ("locked", None), ("printing", 0)])
def test_unbekannte_hoehe_darunter_gilt_als_belegt(status, hoehe):
    data = beispiel()
    data["slots"]["1-3"].update(status=status, object_height_mm=hoehe)
    assert rack_logic.compact_room_problem(planen(data), 1, 1, 4) == ("below_unknown", "1-3")


def test_hoher_druck_darunter_wird_gesehen():
    """Was von unten hineinragt, sah compact_store_blocked nicht."""
    data = regal()
    ablegen(data, "1-10", 60)
    ablegen(data, "1-5", 4, "printing")
    assert rack_logic.compact_store_blocked(planen(data), 1, 5, 4) is None
    assert rack_logic.compact_room_problem(planen(data), 1, 5, 4) == ("below", "1-10")


def test_loesen_unter_null():
    data = regal()
    geom = geometrie()
    for r in geom["rack_geo"].values():
        r["first_z"] = 20 * 16 + 17                       # unterstes Fach 17 mm, gelöst wird 18 tiefer
    assert rack_logic.compact_room_problem(planen(data, geom), 1, 21, 4) == ("floor", None)


def test_gesperrte_und_reservierte_faecher_bleiben():
    data = beispiel()
    data["slots"]["1-1"]["status"] = "off"
    assert rack_logic.store_slot(planen(data), 49) is None
    data["slots"]["1-1"]["status"] = "free"
    assert rack_logic.store_slot(planen(data), 49, {"1-1"}) is None


def test_leere_platten_bleiben_greifbar():
    data = beispiel()
    for s in range(3, 22):
        data["slots"][f"1-{s}"].update(status="free", object_height_mm=None, empty_plate=True)
    geplant = planen(data)
    vorher = rack_logic.compact_pickable(geplant)
    ziel = rack_logic.store_slot(geplant, 4)
    if ziel:
        ablegen(geplant, ziel, 4)
        assert set(vorher) <= set(rack_logic.compact_pickable(geplant))
    # Direkt über einer Platte liegt nie ein Druck: Sie muss angehoben werden können.
    assert ziel != "1-2"


def test_greifer_passt_unter_die_platte_darueber():
    data = regal(greifer=40)
    data["slots"]["1-1"]["empty_plate"] = True
    for s in range(8, 22):
        ablegen(data, f"1-{s}", 4)
    for ziel in rack_logic._gap_slots(planen(data), 1, 4, set()):
        assert (ziel - 1) * 16 >= 1 + 4 + 5 + 40 + 2


def test_freie_hoehe_gilt_auch_beim_anhaengen():
    assert rack_logic.store_slot(planen(regal(frei=80)), 49) == "1-1"
    geplant = planen(regal(frei=30))
    ziel = rack_logic.store_slot(geplant, 49)
    assert ziel == "1-4"                                  # 48 mm tiefer + 30 = 78 >= 66
    assert rack_logic.storable(49, geplant)["max_height_mm"] == 30 + 20 * 16 - 17
    assert not rack_logic.storable(400, geplant)["ok"]


def test_gemischte_anlage_nur_das_kompakt_regal():
    data = regal(nr=2)
    rack_store.apply_config(data, {"rack_overrides": {"2": {"rack_type": "standard", "slots_per_rack": 2,
                                                            "slot_height_mm": 50, "magazine_slot": 3}}})
    for s in range(3, 22):
        ablegen(data, f"1-{s}", 4)
    for s in (1, 2):
        ablegen(data, f"2-{s}", 30)
    assert rack_logic.store_slot(planen(data), 49) == "1-1"


# ── Speichern, Profil, Backup ───────────────────────────────────────────────

def test_masse_speichern_und_wieder_leeren():
    data = regal(greifer="12,5", frei=0)
    assert (data["compact_gripper_mm"], data["compact_headroom_mm"]) == (12.5, 0)
    rack_store.apply_config(data, {"compact_gripper_mm": None, "compact_headroom_mm": ""})
    assert not {"compact_gripper_mm", "compact_headroom_mm"} & set(data)


@pytest.mark.parametrize("key, value", [("compact_gripper_mm", 0), ("compact_gripper_mm", 250),
                                        ("compact_gripper_mm", True), ("compact_headroom_mm", -1),
                                        ("compact_headroom_mm", "viel"), ("compact_headroom_mm", float("nan"))])
def test_unsinn_wird_abgelehnt_nicht_geklemmt(key, value):
    with pytest.raises(ValueError):
        rack_store.apply_config(kompakt(), {key: value})


def test_profil_bringt_keine_masse_mit_das_backup_schon():
    fremd = {"rack_type": "compact", "compact_gripper_mm": 1, "compact_headroom_mm": 900}
    assert "compact_gripper_mm" not in profiles._RACK_CONFIG_KEYS
    assert not {"compact_gripper_mm", "compact_headroom_mm"} & set(profiles.rack_body(fremd, regal()))
    body = profiles.rack_body(fremd, regal(), from_backup=True)
    assert body["compact_headroom_mm"] == 900
