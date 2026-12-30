"""Original- und Kompakt-Regal zusammen: ganze Farm gegen die simulierte Anlage und der Umbau
über PUT /racks. Anlage wie in `fixtures/regal_gemischt.json`."""
import asyncio
import copy
import json
import pathlib

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402

from app.routers import autofarm as af, control, system  # noqa: E402
from app.services import geometry_store, profiles, rack_logic, rack_setup, rack_store, storage  # noqa: E402
from app.services import ottoeject_motion as motion  # noqa: E402
from farm_simulator import NEW, NEXT, api, bis, ende, faecher, farm, fertig, jobs, start  # noqa: E402,F401

FIXTURE = json.loads((pathlib.Path(__file__).parent / "fixtures" / "regal_gemischt.json").read_text(encoding="utf-8"))
KOMPAKT = {"rack_type": "compact", "slots_per_rack": 23, "slot_height_mm": 16, "magazine_slot": 0,
           "compact_clearance_mm": 8, "compact_top_open": True, "content": "empty"}


def lauf(coro):
    return asyncio.run(asyncio.wait_for(coro, 90))


def aufbau(w, marken=18, magazin=4, **geo):
    d = copy.deepcopy(FIXTURE["regal"])
    d["magazine_counts"] = [magazin, 0, 0]
    for f in range(1, 24):
        d["slots"][f"3-{f}"]["empty_plate"] = f <= marken
    rack_store.save(d)
    g = {**copy.deepcopy(FIXTURE["geometrie"]), **geo}
    g.setdefault("calibrated", {f"rack:{r}": {"at": "x", "slot": 1} for r in (1, 3)})
    storage.write_json(control.GEOMETRY_PATH, g)
    w.magazin, w.kompakt = {1: magazin}, {3}
    w.faecher = {f"3-{f}": "leer" for f in range(1, marken + 1)}
    w.druckt = 1


async def raeume(c, w, regal="1"):
    """Jemand nimmt die fertigen Drucke heraus und trägt es ein."""
    weg = [k for k, v in w.faecher.items() if v == "druck" and k.startswith(f"{regal}-")]
    for k in weg:
        w.faecher.pop(k)
    if weg:
        assert (await c.post("/api/rack-manager/slots/clear", json={"slot_ids": weg})).status_code == 200


def griffe(w):
    return [n.split("Grab ")[1].split("(")[0].replace("magazine ", "").strip(" .") for n in w.fahrten if n.startswith("Grab")]


@pytest.mark.parametrize("schritt", ["app_op", "macro"])
def test_19_drucke_erst_kompakt_dann_magazin(farm, schritt):
    aufbau(farm)
    if schritt == "macro":        # ältere Sequenzen rufen die Makros mit Platzhaltern auf
        alt = {"grab_magazine": "GRAB_FROM_RACK RACK={STACK_RACK} SLOT={STACK_SLOT}",
               "store": "STORE_TO_RACK RACK={RACK} SLOT={SLOT}"}
        nxt = [{**s, "type": "macro", "value": alt[s["value"]]} if s["value"] in alt else s for s in NEXT]
        storage.write_json(af.SEQ_PATH, {"schema_version": af.SEQ_SCHEMA_VERSION, "seq_new": NEW, "seq_next": nxt})
    jobs(19)

    async def ablauf():
        async with api() as c:
            async def leeren(name):
                if name.startswith("Moving build plate"):
                    await raeume(c, farm)
            farm.vor_fahrt = leeren
            r = await start(c)
            assert r.status_code == 200, r.text
            assert await bis(lambda: fertig() or af._farm["paused"], 60)
            assert not af._farm["paused"], af._farm["error"]
            await ende(c)
    lauf(ablauf())
    assert farm.verstoesse == [] and len(farm.starts) == 19
    assert griffe(farm) == [f"rack 3 slot {f}" for f in range(18, 0, -1)] + ["rack 1 slot 7"]
    data = rack_store.load()
    assert data["magazine_counts"] == [3, 0, 0] and farm.magazin == {1: 3}
    assert not any(s["empty_plate"] for s in data["slots"].values())
    assert all(n.startswith("Store rack 1 ") for n in farm.fahrten if n.startswith("Store"))


@pytest.mark.parametrize("nachschub", ["kompakt", "magazin"])
def test_alles_leer_wartet_und_holt_aus_der_neuen_quelle(farm, nachschub):
    aufbau(farm, marken=1, magazin=0)
    jobs(2)

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(lambda: af._farm["paused"])
            assert len(farm.starts) == 1
            if nachschub == "kompakt":
                farm.faecher["3-4"] = "leer"
                r = await c.put("/api/rack-manager/slots/3-4", json={"empty_plate": True})
            else:
                farm.magazin[1] = 2
                r = await c.put("/api/rack-manager/magazine/1", json={"count": 2})
            assert r.status_code == 200, r.text
            assert (await c.post("/api/autofarm/pause", json={"paused": False})).status_code == 200
            assert await bis(lambda: fertig() or af._farm["paused"])
            assert not af._farm["paused"], af._farm["error"]
            await ende(c)
    lauf(ablauf())
    assert farm.verstoesse == [] and len(farm.starts) == 2
    assert griffe(farm)[-1] == ("rack 3 slot 4" if nachschub == "kompakt" else "rack 1 slot 7")


def test_regal_1_voll_dann_wartet_die_farm(farm):
    aufbau(farm)
    jobs(7)

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(lambda: len(farm.starts) == 7 or af._farm["paused"], 20)
            await bis(lambda: af._farm["paused"], 1)
            assert sum(k.startswith("1-") for k in farm.faecher) == 6
            await raeume(c, farm)
            if af._farm["paused"]:
                assert (await c.post("/api/autofarm/pause", json={"paused": False})).status_code == 200
            assert await bis(fertig, 20), af._farm["error"]
            await ende(c)
    lauf(ablauf())
    assert farm.verstoesse == [] and len(farm.starts) == 7
    assert not any(v == "druck" for k, v in farm.faecher.items() if k.startswith("3-"))


@pytest.mark.parametrize("quelle,darunter,geht", [("3-5", False, True), ("3-5", True, False), ("1-7", False, False)])
def test_leere_platte_zuruecklegen(farm, monkeypatch, quelle, darunter, geht):
    aufbau(farm, marken=0, compact_entry_mm=120)
    if darunter:
        with rack_store.edit() as d:
            d["slots"]["3-6"]["empty_plate"] = True
    monkeypatch.setitem(af._farm, "arm", {**af._ARM_EMPTY, "holding": "empty", "from": quelle})
    ziel, grund = af._return_target()
    assert (ziel == quelle) is geht and (grund is None) is geht


def test_nicht_eingemessenes_regal_sperrt_den_start(farm):
    aufbau(farm, calibrated={"rack:1": {"at": "x", "slot": 1}})
    jobs(1)

    async def ablauf():
        async with api() as c:
            r = await start(c)
            assert r.status_code in (400, 409) and "Regal 3" in r.text
    lauf(ablauf())
    assert farm.fahrten == []


# ── Umbau über PUT /racks ───────────────────────────────────────────────────

def ruf(method, path, **kw):
    async def ein():
        async with api() as c:
            return await c.request(method, f"/api/rack-manager{path}", **kw)
    return lauf(ein())


def original(w, **slots):
    d = rack_store.default_data(3, 6)
    for k, v in slots.items():
        d["slots"][k.replace("_", "-")].update(v)
    rack_store.save(d)
    storage.write_json(control.GEOMETRY_PATH, {
        "gripper": "magnet", "racks": 3, "machine_limits": {"x": 1150, "y": 350, "z": 365},
        "rack_geo": {str(r): {"x": 43 + 289.5 * (3 - r), "first_z": 15 + r, "slot_gap": 20} for r in (1, 2, 3)},
        "slot_trim": {"1-2": {"dz": 1}, "3-2": {"dz": 2}},
        "calibrated": {f"rack:{r}": {"at": "x", "slot": 1} for r in (1, 2, 3)}})


def test_umbau_zieht_die_geometrie_mit(farm):
    original(farm)
    r = ruf("PUT", "/racks", json={"racks": {"2": {"content": "none"}, "3": KOMPAKT}})
    assert r.status_code == 200, r.text
    data, g = rack_store.load(), control._load_geometry()
    assert [(x["nr"], x["rack_type"], x["content"], x["slots"]) for x in r.json()["racks"]] == [
        (1, "standard", "both", 6), (2, "standard", "none", 6), (3, "compact", "empty", 23)]
    assert rack_logic.is_mixed(data) and g["rack_geo"]["3"]["slot_gap"] == -14
    assert g["rack_geo"]["1"]["first_z"] == 16 and g["rack_geo"]["1"]["slot_gap"] == 20
    assert 3 in g["remeasure"] and 1 not in g["remeasure"]
    assert set(g["slot_trim"]) == {"1-2"}
    rest = ruf("GET", "/").json()
    assert rest["mixed"] and rest["num_slots"] == 29
    assert "rack_cfg" not in storage.read_json(control.GEOMETRY_PATH, {})


def test_umbau_hin_und_zurueck_verlangt_neues_einmessen(farm):
    original(farm)
    for racks in ({"3": KOMPAKT}, {}):
        assert ruf("PUT", "/racks", json={"racks": racks}).status_code == 200
    data, g = rack_store.load(), control._load_geometry()
    assert "rack_overrides" not in data and set(data["slots"]) == {f"{r}-{s}" for r in (1, 2, 3) for s in range(1, 7)}
    assert g["remeasure"] == [3] and g["rack_geo"]["3"]["slot_gap"] == 25
    assert g["rack_geo"]["3"]["first_z"] == motion.DEFAULT_GEOMETRY["storage"]["first_z_flat"]


def test_regal_dazu_und_umbau_in_einem_schritt(farm):
    original(farm)
    r = ruf("PUT", "/racks", json={"num_racks": 4, "racks": {"4": KOMPAKT}})
    assert r.status_code == 200, r.text
    assert [x["rack_type"] for x in r.json()["racks"]] == ["standard"] * 3 + ["compact"]
    g = control._load_geometry()
    assert g["rack_geo"]["4"]["slot_gap"] == -14 and g["rack_geo"]["1"]["slot_gap"] == 20
    assert ruf("PUT", "/racks", json={"num_racks": 3, "racks": {"4": KOMPAKT}}).status_code == 400
    assert ruf("PUT", "/racks", json={"num_racks": 0, "racks": {}}).status_code == 400


def test_andere_fachhoehe_am_original_regal_laesst_den_fahrweg(farm):
    original(farm)
    assert ruf("PUT", "/racks", json={"racks": {"3": KOMPAKT, "2": {"slot_height_mm": 45}}}).status_code == 200
    assert control._load_geometry()["rack_geo"]["2"]["slot_gap"] == 20


def test_umbau_mit_belegtem_regal_aendert_nichts(farm):
    original(farm, **{"3_2": {"status": "done"}})
    vorher = [pathlib.Path(p).read_bytes() for p in (rack_store.SLOTS_PATH, control.GEOMETRY_PATH)]
    r = ruf("PUT", "/racks", json={"racks": {"3": KOMPAKT}})
    assert r.status_code == 409 and r.json()["detail"]["slots"] == ["3-2"]
    assert [pathlib.Path(p).read_bytes() for p in (rack_store.SLOTS_PATH, control.GEOMETRY_PATH)] == vorher


@pytest.mark.parametrize("racks", [None, [], {"9": {"content": "none"}}, {"3": {"rack_type": "rund"}}, {"x": {}},
                                   {"3": {"content": "egal"}}, {"3": 5}])
def test_unsinn_wird_abgelehnt(farm, racks):
    original(farm)
    vorher = pathlib.Path(rack_store.SLOTS_PATH).read_bytes()
    assert ruf("PUT", "/racks", json={"racks": racks}).status_code == 400
    assert pathlib.Path(rack_store.SLOTS_PATH).read_bytes() == vorher
    assert ruf("PUT", "/config", json={"rack_overrides": {}}).status_code == 400


@pytest.mark.parametrize("pausiert", [False, True])
def test_umbau_nicht_im_laufenden_betrieb(farm, monkeypatch, pausiert):
    original(farm)
    monkeypatch.setitem(af._farm, "paused", pausiert)
    monkeypatch.setitem(af._farm, "running", True)
    assert ruf("PUT", "/racks", json={"racks": {"3": KOMPAKT}}).status_code == 409


def test_schreibfehler_im_regal_nimmt_die_geometrie_zurueck(farm, monkeypatch):
    original(farm)
    vorher, echt = control._load_geometry(), storage._write_unlocked

    def schreiben(path, data, *a, **kw):
        if str(path) == rack_store.SLOTS_PATH:
            raise OSError(28, "No space left on device")
        return echt(path, data, *a, **kw)
    monkeypatch.setattr(storage, "_write_unlocked", schreiben)
    with pytest.raises(OSError):
        rack_setup.rebuild({"3": KOMPAKT}, control.GEOMETRY_PATH)
    monkeypatch.setattr(storage, "_write_unlocked", echt)
    assert not rack_logic.is_mixed(rack_store.load())
    assert control._load_geometry()["rack_geo"] == vorher["rack_geo"]
    assert control._load_geometry()["calibrated"] == vorher["calibrated"]


# ── Regal-Panel ─────────────────────────────────────────────────────────────

def test_entnehmen_bucht_keine_platte_ins_magazin(farm):
    aufbau(farm)
    with rack_store.edit() as d:
        for k in ("1-1", "1-2"):
            d["slots"][k]["status"] = "done"
    assert ruf("PUT", "/slots/1-1", json={"status": "free"}).status_code == 200
    assert ruf("POST", "/slots/clear", json={}).json()["cleared"] == 1
    assert rack_store.load()["magazine_counts"] == [4, 0, 0]


def test_leere_platte_nur_wo_sie_hingehoert(farm):
    aufbau(farm)
    assert ruf("PUT", "/slots/3-20", json={"empty_plate": True}).status_code == 200
    assert ruf("PUT", "/slots/1-1", json={"empty_plate": True}).status_code == 400
    assert ruf("PUT", "/magazine/3", json={"count": 2}).status_code in (400, 409)
    ruf("POST", "/magazine/refill", json={})
    assert rack_store.load()["magazine_counts"][1:] == [0, 0]


# ── Profil und Sicherung ────────────────────────────────────────────────────

def test_profil_aendert_die_bauart_der_regale_nicht(farm):
    aufbau(farm)
    vorher = rack_store.load()
    eigen = profiles._current_rack_config()
    assert profiles._apply_rack_config({**eigen, "slot_tolerance_mm": 18}) is True
    nachher = rack_store.load()
    assert nachher["slot_tolerance_mm"] == 18 and nachher["slots"] == vorher["slots"]
    assert nachher["rack_overrides"] == vorher["rack_overrides"]
    fremd = {k: v for k, v in eigen.items() if k != "rack_overrides"}
    assert "Setup-Assistenten" in profiles._apply_rack_config(fremd)
    rack_store.save(rack_store.default_data(3, 6))
    assert "Setup-Assistenten" in profiles._apply_rack_config(eigen)
    assert not rack_logic.is_mixed(rack_store.load())


def test_sicherung_bringt_die_bauart_mit(farm):
    aufbau(farm)
    sicherung = copy.deepcopy(rack_store.load())
    leer = rack_store.default_data(3, 6)
    leer["magazine_counts"] = [2, 3, 1]
    rack_store.save(leer)
    assert profiles._apply_rack_config(sicherung, from_backup=True) is True
    data = rack_store.load()
    assert data["rack_overrides"] == sicherung["rack_overrides"]
    assert data["magazine_counts"] == [2, 0, 0]
    assert not any(s["empty_plate"] for s in data["slots"].values())      # wo Platten liegen, weiß die Sicherung nicht
    # alte Sicherung ohne den Schlüssel: wieder lauter gleiche Regale
    alt = {k: v for k, v in rack_store.default_data(3, 6).items() if k != "magazine_counts"}
    assert profiles._apply_rack_config(alt, from_backup=True) is True
    assert not rack_logic.is_mixed(rack_store.load()) and rack_store.load()["magazine_counts"] == [2, 0, 0]


def test_sicherung_loescht_keine_marken_leerer_platten(farm):
    """Gestern lauter Original-Regale, heute steht an Platz 3 ein Kompakt-Regal voller Platten."""
    aufbau(farm)
    vorher = copy.deepcopy(rack_store.load())
    alt = rack_store.default_data(3, 6)
    with pytest.raises(rack_store.RackShrinkConflict):
        rack_store.apply_config(copy.deepcopy(vorher), profiles.rack_body(alt, vorher, from_backup=True))
    with pytest.raises(HTTPException) as e:
        system._dry_run_rack(alt)
    assert e.value.status_code == 409
    assert rack_store.load() == vorher


def test_sicherung_mit_magazin_loescht_keine_marken_bei_gleichen_regalen(farm):
    """Heute „alle Fächer lagern“ mit markierten Platten, gestern noch mit Magazin."""
    heute = rack_store.default_data(3, 6)
    rack_store.apply_config(heute, {"magazine_slot": 0})
    heute["slots"]["1-2"]["empty_plate"] = True
    rack_store.save(heute)
    vorher, gestern = copy.deepcopy(rack_store.load()), rack_store.default_data(3, 6)
    assert gestern["magazine_slot"]
    with pytest.raises(HTTPException) as e:
        system._dry_run_rack(gestern)
    assert e.value.status_code == 409 and "1-2" in e.value.detail and rack_store.load() == vorher
    # Ohne Marken geht es, und im Assistenten bleibt es eine bewusste Umstellung.
    ohne = copy.deepcopy(vorher)
    ohne["slots"]["1-2"]["empty_plate"] = False
    rack_store.apply_config(ohne, profiles.rack_body(gestern, ohne, from_backup=True))
    assert ohne["magazine_slot"] == gestern["magazine_slot"]
    rack_store.apply_config(vorher, {"magazine_slot": 7})


def test_drucker_uebersicht_nennt_nur_regale_die_dastehen(farm):
    original(farm)
    assert ruf("PUT", "/racks", json={"racks": {"2": {"content": "none"}, "3": KOMPAKT}}).status_code == 200
    assert [p["racks"] for p in af._printer_pool()] == [[1, 3]]


def test_anderer_abstand_am_kompakt_regal_verlangt_neues_einmessen(farm):
    aufbau(farm, marken=0)
    vorher = ruf("GET", "/").json()["racks"]
    racks = {str(r["nr"]): {"rack_type": r["rack_type"], "content": r["content"], "slots_per_rack": r["slots"],
                            "slot_height_mm": r["slot_height_mm"], "magazine_slot": r["magazine_slot"]} for r in vorher}
    assert ruf("PUT", "/racks", json={"racks": racks}).status_code == 200
    assert control._load_geometry()["remeasure"] == [2]        # an Platz 2 steht keines
    racks["3"]["slot_height_mm"] = 17
    assert ruf("PUT", "/racks", json={"racks": racks}).status_code == 200
    assert control._load_geometry()["remeasure"] == [2, 3]


def test_layout_kennt_kein_magazin_im_kompakt_regal_und_kein_leeres_regal(farm):
    from app.services import farm_layout
    aufbau(farm)
    lay = farm_layout.from_geometry(control._load_geometry(), rack_store.load())
    assert {m["legacy_rack"]: m["magazine_slot"] for m in lay["modules"] if m["type"] == "rack"} == {1: 7, 3: 0}
