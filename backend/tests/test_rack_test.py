"""„Greifen testen“ direkt am Fach (/control/ottoeject/rack-test).

Ein Tipp aufs Fach ohne neue Auswahl, darum strenger als die Kalibrierung: nur bei stehender
Farm (auch eine Pause zählt nicht), nur aus einem Fach mit eingetragener leerer Platte, nur mit
sicher leerem Greifer. Zurückgelegt wird nur dorthin, woher die Platte eben kam."""
import asyncio
import functools
import re

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402

from app.routers import autofarm, control  # noqa: E402
from app.services import arm_owner, ottoeject_motion as motion, rack_store, storage  # noqa: E402

RACK = {"num_racks": 2, "slots_per_rack": 23, "rack_type": "compact", "slot_height_mm": 16}


def run(fn):
    @functools.wraps(fn)
    def inner(*a, **k):
        return asyncio.run(fn(*a, **k))
    return inner


class Arm:
    ip_address, port, is_active = "arm.invalid", 7125, True


class Db:
    def __init__(self, arm):
        self.arm = arm

    def query(self, *_a):
        return self

    def filter(self, *_a):
        return self

    def expire_all(self):
        pass

    def first(self):
        return self.arm


@pytest.fixture
def anlage(tmp_path, monkeypatch):
    monkeypatch.setattr(control, "GEOMETRY_PATH", str(tmp_path / "geo.json"))
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    with rack_store.edit() as d:
        rack_store.apply_config(d, RACK)
        d.setdefault("slots", {})["2-23"] = {"status": "free", "empty_plate": True}
    storage.write_json(control.GEOMETRY_PATH, {
        "gripper": "magnet", "holder": "compact", "compact_entry_mm": 200,
        "storage": {"slot_gap": -14, "y_engage": 335, "first_z_flat": 362},
        "limits": {"x": [0, 1000], "y": [0, 400], "z": [0, 400]}})
    # `running`: Die Fahrt dauert länger als die Antwort. `idle`, `homed`, `webhooks`: was Klipper meldet.
    st = {"pos": [50.0, 5.0, 362.0, 0], "sent": [], "owner": None, "arm": Arm(), "running": False,
          "idle": "Ready", "homed": "xyz", "webhooks": "ready", "during_read": None, "during_send": None}

    async def objects(_klipper, _query):
        await asyncio.sleep(0)               # wie eine echte Abfrage: andere kommen dazwischen
        hook, st["during_read"] = st["during_read"], None
        if hook:
            hook()
        return {"toolhead": {"position": list(st["pos"]), "homed_axes": st["homed"]},
                "idle_timeout": {"state": st["idle"]},
                "webhooks": {"state": st["webhooks"], "state_message": "Printer is ready"}}

    async def fire(_url, script, expect=None, book=None):
        if book:
            book()
        st["sent"].append(script)
        hook, st["during_send"] = st["during_send"], None
        if hook:
            hook()
        return st["running"]
    monkeypatch.setattr(control, "_arm_objects", objects)
    monkeypatch.setattr(control, "_fire_moonraker_script", fire)
    monkeypatch.setattr(autofarm, "motion_owner", lambda *a, **k: st["owner"])
    monkeypatch.setattr(control, "_rack_test", None)
    monkeypatch.setattr(control, "_rack_test_busy", False)
    monkeypatch.setattr(autofarm, "_persist_state", lambda: True)
    for key, value in (("_hand_plate", False), ("arm", {"holding": "none"}),
                       ("running", False), ("paused", False), ("hand_moved", False), ("recovery", None)):
        monkeypatch.setitem(autofarm._farm, key, value)
    st["db"] = Db(st["arm"])
    return st


async def fahre(st, op="grab", rack=2, slot=23):
    return await control.run_rack_test({"op": op, "rack": rack, "slot": slot}, st["db"])


def stand(st, rack=2, slot=23):
    return control.rack_test_state(rack, slot, st["db"])


async def abgelehnt(st, text, **kw):
    with pytest.raises(HTTPException) as e:
        await fahre(st, **kw)
    assert e.value.status_code == 409 and e.value.detail == text
    assert not st["sent"]


@run
async def test_greift_und_legt_in_dasselbe_fach_zurueck(anlage):
    assert stand(anlage) == {"grab": None, "store": control.RACK_TEST_NOT_HELD, "held": False,
                             "pending": False, "unsure": False}
    await fahre(anlage)
    assert autofarm._farm["_hand_plate"] and len(anlage["sent"]) == 1
    assert stand(anlage)["held"] and stand(anlage)["store"] is None
    assert stand(anlage)["grab"] == autofarm.GRIPPER_BY_HAND
    await fahre(anlage, "store")
    assert not autofarm._farm["_hand_plate"] and len(anlage["sent"]) == 2
    assert not stand(anlage)["held"]
    # Die Buchhaltung bleibt: Die Platte liegt wieder, wo sie eingetragen ist.
    assert rack_store.load()["slots"]["2-23"]["empty_plate"]


@pytest.mark.parametrize("paused", [False, True])
@run
async def test_farm_laeuft_oder_ist_pausiert(anlage, paused):
    autofarm._farm.update(running=True, paused=paused)
    assert stand(anlage)["grab"] == control.RACK_TEST_FARM
    await abgelehnt(anlage, control.RACK_TEST_FARM)


@run
async def test_nur_aus_einem_fach_mit_leerer_platte(anlage):
    await abgelehnt(anlage, control.RACK_TEST_NO_PLATE, slot=22)
    with rack_store.edit() as d:
        d["slots"]["2-23"]["status"] = "done"
    await abgelehnt(anlage, control.RACK_TEST_BUSY_SLOT)


@pytest.mark.parametrize("rack, slot", [(3, 1), (2, 24), (2, -1)])
@run
async def test_fach_das_es_nicht_gibt(anlage, rack, slot):
    await abgelehnt(anlage, control.RACK_TEST_NO_SLOT, rack=rack, slot=slot)


@run
async def test_greifer_nicht_sicher_leer(anlage):
    autofarm._farm["arm"] = {"holding": "unknown"}
    await abgelehnt(anlage, autofarm.GRIPPER_UNCLEAR)


@run
async def test_bestaetigung_nach_uebernahme_steht_aus(anlage, monkeypatch):
    monkeypatch.setitem(autofarm._farm, "arm_check", True)
    assert stand(anlage)["grab"] == arm_owner.UNCHECKED
    assert stand(anlage)["store"] == arm_owner.UNCHECKED
    await abgelehnt(anlage, arm_owner.UNCHECKED)


@run
async def test_notaus_und_anderer_ablauf(anlage):
    anlage["owner"] = "Stresstest läuft — erst stoppen"
    await abgelehnt(anlage, anlage["owner"])
    anlage["arm"].is_active = False
    await abgelehnt(anlage, control.NOTAUS_AKTIV)


@run
async def test_umgebautes_regal_erst_einmessen(anlage):
    g = storage.read_json(control.GEOMETRY_PATH)
    storage.write_json(control.GEOMETRY_PATH, {**g, "remeasure": [2]})
    await abgelehnt(anlage, control.RACK_TEST_REMEASURE)


@run
async def test_zu_wenig_platz_zur_platte_darueber(anlage, monkeypatch):
    with rack_store.edit() as d:
        d["slots"]["2-22"] = {"status": "free", "empty_plate": True}
    monkeypatch.setattr(control.start_checks, "fits_under_plate", lambda *a, **k: False)
    assert "zu hoch an" in stand(anlage)["grab"]
    with pytest.raises(HTTPException):
        await fahre(anlage)
    assert not anlage["sent"]


@run
async def test_nicht_greifen_was_sich_nicht_zuruecklegen_laesst(anlage):
    with rack_store.edit() as d:
        d["slots"]["2-22"] = {"status": "free", "empty_plate": True}
    assert stand(anlage, slot=22)["grab"] == control.RACK_TEST_BELOW      # 2-23 liegt direkt darunter
    await abgelehnt(anlage, control.RACK_TEST_BELOW, slot=22)
    assert stand(anlage)["grab"] is None                                  # die unterste geht


@run
async def test_zuruecklegen_nur_nach_dem_eigenen_griff(anlage):
    autofarm._farm["_hand_plate"] = True          # anderswo gegriffen: Herkunft unbekannt
    await abgelehnt(anlage, control.RACK_TEST_NOT_HELD, op="store")


@run
async def test_zuruecklegen_nicht_nach_anderer_fahrt(anlage):
    await fahre(anlage)
    autofarm.hand_move()
    assert stand(anlage)["store"] == control.RACK_TEST_MOVED
    with pytest.raises(HTTPException):
        await fahre(anlage, "store")
    assert len(anlage["sent"]) == 1


@run
async def test_steckt_der_arm_noch_im_fach_faehrt_er_erst_heraus(anlage):
    anlage["pos"][1] = 340.0
    await fahre(anlage)
    assert len(anlage["sent"]) == 2 and "G1 X" not in anlage["sent"][0]


@pytest.mark.parametrize("body", [{"op": "eject", "rack": 2, "slot": 23}, {"op": "grab", "rack": "x", "slot": 1},
                                  {"op": "grab", "rack": True, "slot": 1}, {}])
@run
async def test_ungueltige_eingaben(anlage, body):
    with pytest.raises(HTTPException) as e:
        await control.run_rack_test(body, anlage["db"])
    assert 400 <= e.value.status_code < 500 and not anlage["sent"]


@run
async def test_abfrage_hat_keine_nebenwirkung(anlage):
    vorher = rack_store.load()
    stand(anlage)
    assert rack_store.load() == vorher and not anlage["sent"] and not autofarm._farm["_hand_plate"]
    assert motion.real_racks(motion.merge_defaults(storage.read_json(control.GEOMETRY_PATH)))


# ── Fahrten, die länger dauern als die Antwort ────────────────────────────────
def endlage(st):
    """Der Arm steht dort, wo das zuletzt gesendete Script endet."""
    end = control._rack_test_end(st["sent"][-1])
    st["pos"] = [end["x"], end["y"], end["z"], 0]


async def bestaetige(st, rack=2, slot=23):
    return await control.run_rack_test({"op": "confirm", "rack": rack, "slot": slot}, st["db"])


async def geholt_und_zurueck_unterwegs(st):
    await fahre(st)
    endlage(st)
    st["running"] = True
    await fahre(st, "store")


@run
async def test_laufende_fahrt_wird_erst_nach_ihrem_ende_gebucht(anlage):
    anlage["running"] = True
    assert (await fahre(anlage))["running"]
    assert stand(anlage)["pending"] and not stand(anlage)["held"]
    anlage["idle"] = "Printing"
    assert (await bestaetige(anlage))["moving"]
    anlage["idle"] = "Ready"
    endlage(anlage)
    assert await bestaetige(anlage) == {"success": True, "confirmed": True, "op": "grab"}
    assert stand(anlage)["held"] and stand(anlage)["store"] is None
    await fahre(anlage, "store")
    assert autofarm._farm["_hand_plate"]                    # noch unterwegs
    endlage(anlage)
    assert (await bestaetige(anlage))["confirmed"]
    assert not autofarm._farm["_hand_plate"] and stand(anlage)["grab"] is None
    assert len(anlage["sent"]) == 2                          # Bestätigen bewegt nichts


@pytest.mark.parametrize("fall", ["abbruch", "klipper_aus", "referenz_weg", "notaus", "handfahrt",
                                  "farm", "nicht_lesbar"])
@run
async def test_unbelegtes_ende_bleibt_vielleicht_belegt(anlage, monkeypatch, fall):
    await geholt_und_zurueck_unterwegs(anlage)
    endlage(anlage)
    if fall == "abbruch":
        anlage["pos"][1] += 40.0                              # steht noch im Fach
    elif fall == "klipper_aus":
        anlage["webhooks"] = "shutdown"
    elif fall == "referenz_weg":
        anlage["homed"] = ""
    elif fall == "notaus":
        anlage["arm"].is_active = False
    elif fall == "handfahrt":
        autofarm.hand_move()
    elif fall == "farm":
        autofarm._farm["running"] = True
    else:
        async def weg(*_a):
            raise HTTPException(502, "Verbindung zu Moonraker fehlgeschlagen")
        monkeypatch.setattr(control, "_arm_objects", weg)
    assert (await bestaetige(anlage))["unknown"]
    assert autofarm._farm["_hand_plate"]
    state = stand(anlage)
    assert state["unsure"] and not state["held"] and not state["pending"] and state["store"]
    autofarm.set_hand_plate(False)                            # „Greifer ist leer“
    assert not stand(anlage)["unsure"]


@run
async def test_abgebrochener_griff_ist_nicht_geholt(anlage):
    anlage["running"] = True
    await fahre(anlage)                                       # Arm steht noch am Ausgangspunkt
    assert (await bestaetige(anlage))["unknown"]
    assert stand(anlage)["unsure"] and stand(anlage)["store"] == control.RACK_TEST_NOT_HELD


@run
async def test_verbindung_bricht_beim_senden_ab(anlage, monkeypatch):
    async def weg(*_a, expect=None, book=None):
        book()                                    # wie beim echten Senden: erst buchen
        control._posts += 1
        raise HTTPException(502, "Verbindung zu Moonraker fehlgeschlagen")
    monkeypatch.setattr(control, "_fire_moonraker_script", weg)
    with pytest.raises(HTTPException):
        await fahre(anlage)
    assert autofarm._farm["_hand_plate"] and stand(anlage)["unsure"]


@pytest.mark.parametrize("feld, wert", [("idle", "Printing"), ("idle", None), ("homed", "")])
@run
async def test_bei_laufender_fahrt_oder_ohne_referenz_wird_nichts_angehaengt(anlage, feld, wert):
    anlage[feld] = wert
    with pytest.raises(HTTPException) as e:
        await fahre(anlage)
    assert e.value.status_code == 409 and not anlage["sent"]


@run
async def test_zwei_aufrufe_zugleich_fahren_nur_einmal(anlage):
    # Klemm-Greifer mit Original-Regal (das Kompakt-Regal verlangt den Magneten).
    with rack_store.edit() as d:
        d["slots"].pop("2-23")                 # sonst fiele beim Umbau ein belegtes Fach weg
        rack_store.apply_config(d, {"num_racks": 2, "slots_per_rack": 6, "rack_type": "standard"})
        d["slots"]["2-3"] = {"status": "free", "empty_plate": True}
    storage.write_json(control.GEOMETRY_PATH, {"gripper": "clamp",
                                               "limits": {"x": [0, 1000], "y": [0, 400], "z": [0, 900]}})
    ergebnisse = await asyncio.gather(fahre(anlage, slot=3), fahre(anlage, slot=3), return_exceptions=True)
    assert len(anlage["sent"]) == 1, ergebnisse
    assert sum(isinstance(r, HTTPException) and r.status_code == 409 for r in ergebnisse) == 1


@pytest.mark.parametrize("fall", ["farm_pausiert", "notaus", "handfahrt"])
@run
async def test_waehrend_der_positionsabfrage_geaendert(anlage, fall):
    anlage["during_read"] = {
        "farm_pausiert": lambda: autofarm._farm.update(running=True, paused=True),
        "notaus": lambda: setattr(anlage["arm"], "is_active", False),
        "handfahrt": autofarm.hand_move}[fall]
    with pytest.raises(HTTPException) as e:
        await fahre(anlage)
    assert e.value.status_code == 409 and not anlage["sent"]


@run
async def test_fremde_fahrt_waehrend_des_sendens_sperrt_das_zuruecklegen(anlage):
    anlage["during_send"] = autofarm.hand_move
    await fahre(anlage)
    assert stand(anlage)["store"] == control.RACK_TEST_MOVED


@pytest.mark.parametrize("body", [{"op": "grab"}, {"op": "grab", "rack": 2}, {"op": "grab", "slot": 23},
                                  {"op": "grab", "rack": 0, "slot": 23}, {"op": "confirm", "rack": 2, "slot": None},
                                  {"op": "grab", "rack": True, "slot": 23}])
@run
async def test_regal_und_fach_ausdruecklich(anlage, body):
    with rack_store.edit() as d:
        d["slots"]["1-1"] = {"status": "free", "empty_plate": True}
    with pytest.raises(HTTPException) as e:
        await control.run_rack_test(body, anlage["db"])
    assert e.value.status_code == 422 and not anlage["sent"]


@run
async def test_nach_greifer_ist_leer_gilt_nichts_mehr_als_gehalten(anlage):
    await fahre(anlage)
    autofarm.set_hand_plate(False)
    assert not stand(anlage)["held"]


@run
async def test_vor_dem_senden_abgelehnt_bleibt_die_platte_ruecklegbar(anlage, monkeypatch):
    """WLAN weg bei der letzten Besitzabfrage: Es fuhr nichts, „Platte zurücklegen“ geht weiter."""
    await fahre(anlage)
    echt = control._fire_moonraker_script

    async def abgelehnt_(*_a, **_kw):
        raise HTTPException(502, "Arm nicht erreichbar")
    monkeypatch.setattr(control, "_fire_moonraker_script", abgelehnt_)
    for _ in range(2):
        with pytest.raises(HTTPException):
            await fahre(anlage, "store")
        assert stand(anlage)["held"] and stand(anlage)["store"] is None

    async def fremde_fahrt(*_a, **_kw):
        autofarm.hand_move()
        raise HTTPException(409, control.ARM_MOVED)
    monkeypatch.setattr(control, "_fire_moonraker_script", fremde_fahrt)
    with pytest.raises(HTTPException):
        await fahre(anlage, "store")
    assert stand(anlage)["store"] == control.RACK_TEST_MOVED
    monkeypatch.setattr(control, "_fire_moonraker_script", echt)


@pytest.mark.parametrize("aendern", [{"compact_entry_mm": None}, {"compact_path": {"on": True}, "z": 6}])
@run
async def test_nicht_greifen_wenn_das_ablegen_nicht_fahrbar_ist(anlage, aendern):
    """Einlege-Punkt fehlt oder das unterste Fach liegt so tief, dass nur das Lösen unter 0 führe."""
    geo = {**storage.read_json(control.GEOMETRY_PATH, {}), **aendern}
    tief = geo.pop("z", None)
    storage.write_json(control.GEOMETRY_PATH, geo)
    if tief is not None:                     # Fachhöhe = tiefster Punkt beim Holen + 5 mm
        holen = motion.build_op(control._load_geometry(), "grab", rack=2, slot=23)
        fach = min(float(v) for v in re.findall(r"Z(-?[\d.]+)", holen)) + 5
        geo["storage"]["first_z_flat"] += tief - fach
        storage.write_json(control.GEOMETRY_PATH, geo)
    motion.build_op(control._load_geometry(), "grab", rack=2, slot=23)       # Holen allein ginge
    grund = stand(anlage)["grab"]
    assert grund and grund != control.RACK_TEST_BELOW
    await abgelehnt(anlage, grund)
