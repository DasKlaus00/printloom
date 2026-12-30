"""Unabhängige Abnahme: gemischte Regale und Vorhersage GET /api/autofarm/forecast.

Kriterien: K1 Vorhersage = tatsächliches Ablagefach und Plattenquelle, K2 „none" wird nie
benutzt, K3 hohe Drucke sperren Nachbarfächer, K4 Umbau über PUT /racks, K5 Vorhersage ändert
nichts, K6 einheitliche Anlagen unverändert.

Die physische Prüfung (`physik`) rechnet bewusst selbst und benutzt rack_logic nicht.
"""
import asyncio
import copy
import json
import math
import os
import pathlib
import random
import re
import subprocess
import types
from typing import Optional

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af, control  # noqa: E402
from app.services import forecast, rack_logic, rack_store, storage  # noqa: E402
from app.services import ottoeject_motion as motion  # noqa: E402
from farm_simulator import NEW, NEXT, _s, api, bis, ende, farm, fertig, jobs, start  # noqa: E402,F401

KOMPAKT = {"rack_type": "compact", "slots_per_rack": 23, "slot_height_mm": 16, "magazine_slot": 0,
           "compact_clearance_mm": 8, "compact_top_open": True}
MAG = {"rack_type": "standard", "slots_per_rack": 6, "slot_height_mm": 50, "magazine_slot": 7}
LOSE = {**MAG, "magazine_slot": 0}


def lauf(coro, zeit=90):
    return asyncio.run(asyncio.wait_for(coro, zeit))


def ruf(method, path, **kw):
    async def ein():
        async with api() as c:
            return await c.request(method, f"/api/rack-manager{path}", **kw)
    return lauf(ein())


# ── Anlagen ─────────────────────────────────────────────────────────────────

def bau(regale, magazin=None, marken=()):
    """regale: [(Bauart-Dict, Inhalt)] → Regal-Daten."""
    d = rack_store.default_data(len(regale), 6)
    over = {str(i + 1): {**art, "content": inhalt} for i, (art, inhalt) in enumerate(regale)}
    body = {"rack_overrides": over}
    if magazin is not None:
        body["magazine_counts"] = list(magazin)
    rack_store.apply_config(d, body)
    for k in marken:
        d["slots"][k]["empty_plate"] = True
    d["empty_plates_migrated"] = True
    return d


def geometrie(data):
    n = data["num_racks"]
    geo = {}
    for r in range(1, n + 1):
        kompakt = rack_logic.is_compact(rack_logic.rack_cfg(data, r))
        geo[str(r)] = {"x": 43 + 289.5 * (n - r), "y_engage": 342,
                       "first_z": 358 if kompakt else 15, "slot_gap": -14 if kompakt else 25}
    return {"gripper": "magnet", "racks": n, "machine_limits": {"x": 1600, "y": 350, "z": 400},
            "compact_entry_mm": 120, "rack_geo": geo,
            "storage": {"x_unclamp": 43, "y_engage": 342, "first_z_flat": 15, "slot_gap": 25,
                        "y_pullback_limit": 5, "rack_x_gap": 289.5},
            "calibrated": {f"rack:{r}": {"at": "x", "slot": 1} for r in range(1, n + 1)}}


def zufall(seed):
    """Zufällige, physisch gültige Anlage mit 2–4 Regalen und teilweise belegten Fächern."""
    rng = random.Random(seed)
    n = rng.randint(2, 4)
    while True:
        arten = [rng.choice(["mag", "lose", "kompakt"]) for _ in range(n)]
        inhalte = [rng.choice(["both", "both", "empty", "prints", "none"]) for _ in range(n)]
        if any(i in ("both", "prints") for i in inhalte) and any(i in ("both", "empty") for i in inhalte):
            break
    regale = []
    for art, inhalt in zip(arten, inhalte):
        if art == "kompakt":
            shape = {**KOMPAKT, "slots_per_rack": rng.choice([8, 14, 23]), "compact_top_open": rng.random() < 0.5}
        else:
            shape = MAG if art == "mag" else LOSE
        regale.append((shape, inhalt))
    d = bau(regale, magazin=[rng.choice([0, 0, 1, 2, 4]) for _ in range(n)])
    for r in range(1, n + 1):
        view = rack_logic.rack_cfg(d, r)
        if not rack_logic.holds_empty_plates(d, r) or view["magazine_slot"]:
            continue
        spr = view["slots_per_rack"]
        if rack_logic.is_compact(view):
            for f in range(1, rng.randint(0, spr // 2) + 1):
                d["slots"][f"{r}-{f}"]["empty_plate"] = True
        else:
            for f in rng.sample(range(1, spr + 1), rng.randint(0, 3)):
                d["slots"][f"{r}-{f}"]["empty_plate"] = True
    frei = [k for k, x in d["slots"].items() if x["status"] == "free" and not x["empty_plate"]]
    if frei and rng.random() < 0.3:
        d["slots"][rng.choice(frei)]["status"] = "locked"
    for _ in range(rng.randint(0, 3)):            # teilweise belegt, mit den Regeln der Farm abgelegt
        h = rng.choice([10.0, 40.0, 90.0])
        ziel = rack_logic.store_slot(d, h)
        if ziel:
            d["slots"][ziel].update(status="done", object_height_mm=h)
    return rng, d


def physik(data):
    """Eigene Rechnung: Ragt irgendein abgelegter Druck in eine Platte, ein anderes Teil,
    das Magazin oder ein Regal, das es nicht gibt? → Liste der Verstöße."""
    over = data.get("rack_overrides", {})
    fehler = []
    for key, s in data["slots"].items():
        if s["status"] not in ("done", "printing"):
            continue
        r, f = (int(x) for x in key.split("-"))
        cfg = {"rack_type": "standard", "slots_per_rack": data["slots_per_rack"],
               "slot_height_mm": data["slot_height_mm"], "magazine_slot": data["magazine_slot"],
               "content": "both", **over.get(str(r), {})}
        if cfg["content"] == "none":
            fehler.append(f"{key}: an Platz {r} steht kein Regal")
            continue
        h, spr = float(s["object_height_mm"] or 0), cfg["slots_per_rack"]

        def belegt(n):
            x = data["slots"].get(f"{r}-{n}")
            return bool(x) and (x["empty_plate"] or x["status"] not in ("free", "ready"))

        if cfg["rack_type"] == "compact":
            need = max(1, math.ceil((h + cfg.get("compact_clearance_mm", 8)) / cfg["slot_height_mm"]))
            fehler += [f"{key} ({h} mm) ragt in {r}-{g}" for g in range(max(1, f - need + 1), f) if belegt(g)]
            if f - need + 1 < 1 and not (cfg.get("compact_top_open") and f == 1):
                fehler.append(f"{key} ({h} mm) ragt oben aus dem Regal")
        else:
            sh, mag = cfg["slot_height_mm"], cfg["magazine_slot"]
            need = max(1, math.ceil((h - 20) / sh))
            if f + need - 1 > spr:
                fehler.append(f"{key} ({h} mm) braucht Fach über {spr}")
            fehler += [f"{key} ({h} mm) ragt in {r}-{f + i}" for i in range(1, need) if belegt(f + i)]
            if ((mag and f + need == mag) or belegt(f + need)) and h > (need - 1) * sh + sh * 0.5:
                fehler.append(f"{key} ({h} mm): Platte darüber in {r}-{f + need}, zu wenig Luft")
    return fehler


def plaetze_ohne_regal(data):
    return {int(r) for r, o in data.get("rack_overrides", {}).items() if o.get("content") == "none"}


def jobliste(rng, hoehen, n=8):
    return [{"id": i, "status": "pending", "slot": "1-0", "object_height_mm": rng.choice(hoehen)}
            for i in range(1, n + 1)]


# ── K1/K2/K3: Zufallsanlagen gegen die Auswahl- und Buchungsfunktionen der Farm ─

@pytest.mark.parametrize("block", range(3))
def test_k1_zufall_vorhersage_wie_farmfunktionen(farm, block):
    """150 Anlagen: forecast.plan gegen _plate_source/_take_plate/_find_slot_for_height."""
    abweichungen = []
    for seed in range(block * 50, block * 50 + 50):
        rng, d = zufall(seed)
        assert physik(d) == [], f"seed {seed}: Vorbelegung ungültig"
        liste = jobliste(rng, [5.0, 20.0, 24.0, 25.0, 70.0, 71.0, 120.0, 180.0, 350.0, 900.0])
        rack_store.save(d)
        d = rack_store.load()
        vorher = copy.deepcopy(d)
        plan = forecast.plan(af._planned(d), liste)      # wie GET /forecast: samt Hub und Höhen
        assert d == vorher, f"seed {seed}: plan() hat die Daten verändert"
        leer = plaetze_ohne_regal(d)
        af._farm.pop("_plate_ready", None)
        for job, row in zip(liste, plan["jobs"]):
            h, data = job["object_height_mm"], rack_store.load()
            if not rack_logic.storable(h, af._planned(data))["ok"]:
                soll = ("too_tall", None, None)
                ist = (row["reason"], row["slot"], row["source"])
                if ist != soll:
                    abweichungen.append((seed, job["id"], "zu hoch", ist))
                    break
                continue
            if rack_logic.empty_plate_count(data) <= 0:
                if row["plate"] or row["source"]:
                    abweichungen.append((seed, job["id"], "keine Platte", row))
                break
            r, s, _ = af._plate_source(data)
            af._take_plate(r, s)
            ziel = af._find_slot_for_height(h, exclude_job_id=job["id"])
            if (row["source"], row["slot"]) != (f"{r}-{s}", ziel):
                abweichungen.append((seed, job["id"], (f"{r}-{s}", ziel), (row["source"], row["slot"])))
                break
            assert r not in leer, f"seed {seed}: Griff an Platz ohne Regal {r}"
            if ziel is None:
                break
            assert int(ziel.split("-")[0]) not in leer, f"seed {seed}: Ablage an Platz ohne Regal {ziel}"
            assert not {int(k.split('-')[0]) for k in row["covers"]} & leer
            rack_store.update_slot(ziel, "done", object_height_mm=h)
            assert physik(rack_store.load()) == [], f"seed {seed}, Job {job['id']}, Höhe {h}"
    assert abweichungen == []


# ── K1/K2: Zufallsanlagen gegen den echten Farm-Zyklus ──────────────────────

def welt_aus(w, d):
    n = d["num_racks"]
    w.magazin = {r: d["magazine_counts"][r - 1] for r in range(1, n + 1)
                 if rack_logic.magazine_slot_of(rack_logic.rack_cfg(d, r))}
    w.kompakt = {r for r in range(1, n + 1) if r not in w.magazin}
    w.faecher = {k: ("leer" if s["empty_plate"] else "druck") for k, s in d["slots"].items()
                 if s["empty_plate"] or s["status"] == "done"}
    w.druckt = 3


def messung(monkeypatch, hoehen):
    async def messen(job):
        h = hoehen[job["id"]]
        return {} if h is None else {"object_height_mm": h, "layerHeightMm": 0.2,
                                     "print_height_mm": h, "height_exact": True}
    monkeypatch.setattr(af, "_measure_job", messen)


def gefahren(fahrten, wort):
    return ["-".join(m.groups()) for n in fahrten if (m := re.match(wort + r".*rack (\d+) slot (\d+)", n))]


def warteschlange(hoehen):
    jobs(len(hoehen))
    for j, h in zip(af._farm["jobs"], hoehen):
        j["object_height_mm"], j["layerHeightMm"] = h, 0.2


def fahre_farm(w, monkeypatch, d, hoehen, bei_fahrt=None):
    """→ (Vorhersage vor dem Start, [(Index der nächsten Fahrt, Fahrt, Vorhersage)])"""
    rack_store.save(d)
    storage.write_json(control.GEOMETRY_PATH, geometrie(d))
    welt_aus(w, d)
    warteschlange(hoehen)
    messung(monkeypatch, {i + 1: h for i, h in enumerate(hoehen)})
    bilder = []

    async def ablauf():
        async with api() as c:
            erst = (await c.get("/api/autofarm/forecast")).json()

            async def hook(name):
                bilder.append((len(w.fahrten), name, af.get_forecast()))
                if bei_fahrt:
                    bei_fahrt(name)
            w.vor_fahrt = hook
            r = await start(c)
            assert r.status_code == 200, r.text
            # „Regal voll" pausiert nicht: Der Druck wartet im Drucker.
            assert await bis(lambda: fertig() or af._farm["paused"] or af._farm.get("error_class") == "no_slot",
                             30), af._farm["log"][:6]
            ganz = fertig()          # VOR dem Stopp: Der setzt wartende Jobs auf „Fehler"
            await ende(c)
            return erst, ganz
    erst, ganz = lauf(ablauf())
    w.ganz = ganz
    return erst, bilder


# Auswahl aus 1000–1039: gemischte Bauarten, „none", Regal voll (1007), Platten aus (1039).
SEEDS = [1002, 1007, 1015, 1031, 1039]


@pytest.mark.parametrize("seed", SEEDS)
def test_k1_echte_farm_faehrt_die_vorhersage(farm, monkeypatch, seed):
    """Vorhersage vor dem Start und vor JEDER Armfahrt gegen das, was danach gefahren wird."""
    rng, d = zufall(seed)
    hoehen = [rng.choice([5.0, 20.0, 40.0, 70.0, 71.0, 120.0, 180.0]) for _ in range(6)]
    leer = plaetze_ohne_regal(d)
    erst, bilder = fahre_farm(farm, monkeypatch, d, hoehen)
    assert farm.verstoesse == []
    for name in farm.fahrten:
        m = re.search(r"rack (\d+)", name)
        assert not (m and int(m.group(1)) in leer), f"Fahrt zu Platz ohne Regal: {name}"
    assert physik(rack_store.load()) == []
    for i, name, plan in [(0, "vor dem Start", erst), *bilder]:
        # Ab der ersten fehlenden Platte gilt die Vorhersage erst nach dem Nachfüllen.
        zeilen = plan["jobs"]
        bis_hier = next((k for k, j in enumerate(zeilen) if not j["plate"]), len(zeilen))
        for wort, feld in (("Store", "slot"), ("Grab", "source")):
            soll = [j[feld] for j in zeilen[:bis_hier] if j[feld]]
            ist = gefahren(farm.fahrten[i:], wort)
            assert soll == ist, f"seed {seed}, {feld}, Vorhersage {name!r} (Fahrt {i}): {soll} != {ist}"
    if farm.ganz:
        assert erst["missing_plates"] == erst["no_slot"] == 0, erst


def test_k1_unbekannte_hoehe_verbraucht_keine_platte(farm, monkeypatch):
    """Die Farm lässt einen Job ohne Höhe aus, BEVOR sie eine Platte holt."""
    d = bau([(LOSE, "both"), (MAG, "both")], magazin=[0, 0], marken=("1-1", "1-2"))
    erst, _ = fahre_farm(farm, monkeypatch, d, [None, 20.0])
    assert farm.verstoesse == []
    assert erst["jobs"][0]["reason"] == "height_unknown"
    assert gefahren(farm.fahrten, "Grab") == ["1-2"], af._farm["error"]
    assert erst["jobs"][1]["source"] == "1-2", erst["jobs"]
    assert erst["jobs"][0]["source"] is None


def test_k1_unbekannte_hoehe_meldet_keine_fehlende_platte(farm):
    d = bau([(MAG, "both"), (MAG, "prints")], magazin=[1, 0])
    p = forecast.plan(d, [{"id": 1, "status": "pending", "object_height_mm": None},
                          {"id": 2, "status": "pending", "object_height_mm": 20.0}])
    assert p["missing_plates"] == 0 and p["jobs"][1]["source"] == "1-7", p


@pytest.mark.parametrize("vorrat", [1, 3])
def test_k1_druck_wartet_im_drucker_auf_ein_fach(farm, monkeypatch, vorrat):
    """Regal voll: Die Platte des Jobs liegt schon im Drucker, die Vorhersage darf für ihn
    keine zweite holen."""
    d = bau([(MAG, "both"), (MAG, "none")], magazin=[vorrat, 0])
    for f in range(1, 7):
        d["slots"][f"1-{f}"].update(status="done", object_height_mm=10.0)
    rack_store.save(d)
    storage.write_json(control.GEOMETRY_PATH, geometrie(d))
    welt_aus(farm, d)
    warteschlange([20.0] if vorrat == 1 else [20.0, 20.0])
    messung(monkeypatch, {1: 20.0, 2: 20.0})

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(lambda: af._farm.get("error_class") == "no_slot", 20), af._farm["log"][:6]
            plan = (await c.get("/api/autofarm/forecast")).json()
            bett, anzahl = af._farm["bed"], len(farm.fahrten)
            await ende(c)
            return plan, bett, anzahl
    plan, bett, _ = lauf(ablauf())
    assert gefahren(farm.fahrten, "Grab") == ["1-7"]
    erste = plan["jobs"][0]
    assert erste["source"] is None and plan["missing_plates"] == 0, (bett, plan)


def test_k1_wartender_hoher_druck_braucht_keine_zweite_platte(farm, monkeypatch):
    """Druck wird von Hand entnommen und liegt fertig im Drucker: Seine Platte ist verbraucht."""
    d = bau([(MAG, "both"), (MAG, "prints")], magazin=[1, 0])
    rack_store.save(d)
    storage.write_json(control.GEOMETRY_PATH, geometrie(d))
    welt_aus(farm, d)
    warteschlange([250.0])               # höher als der Arm holt (200 mm)
    messung(monkeypatch, {1: 250.0})

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(lambda: af._farm.get("bed") == "printed" and af._farm["paused"], 10), \
                af._farm["log"][:6]
            plan = (await c.get("/api/autofarm/forecast")).json()
            await ende(c)
            return plan
    plan = lauf(ablauf())
    assert gefahren(farm.fahrten, "Grab") == ["1-7"]
    assert plan["jobs"][0]["source"] is None and plan["missing_plates"] == 0, plan


def test_k1_park_schritt_nach_dem_einlagern(farm, monkeypatch):
    """Eigener Zyklus mit Schritt nach „store": Der fertige Job darf nicht neu geplant werden."""
    storage.write_json(af.SEQ_PATH, {"schema_version": af.SEQ_SCHEMA_VERSION, "seq_new": NEW,
                                     "seq_next": NEXT + [_s("macro", "Parken", "PARK_OTTOEJECT")]})
    d = bau([(MAG, "both"), (MAG, "prints")], magazin=[4, 0])
    _, bilder = fahre_farm(farm, monkeypatch, d, [20.0, 20.0])
    i = next(k for k, n in enumerate(farm.fahrten) if n.startswith("Store"))
    nach = next(p for idx, name, p in bilder if idx == i + 1)
    # Der eingelagerte behält sein Fach, der nächste bekommt das danach gefahrene.
    assert [j["slot"] for j in nach["jobs"]] == gefahren(farm.fahrten, "Store"), nach
    assert nach["jobs"][0]["source"] is None


def test_k1_vorhersage_zwischen_einlagern_und_job_fertig(farm, monkeypatch):
    """Standard-Zyklus: Zwischen Einlagern und „done" liest die Farm die Steckdose (await)."""
    bilder = []

    async def energie(*a, **k):
        if gefahren(farm.fahrten, "Store"):
            bilder.append((len(farm.fahrten), af.get_forecast()))
    monkeypatch.setattr(af, "_read_energy_kwh", energie)
    d = bau([(MAG, "both"), (MAG, "prints")], magazin=[4, 0])
    fahre_farm(farm, monkeypatch, d, [20.0, 20.0])
    _, plan = bilder[0]
    assert [j["slot"] for j in plan["jobs"]] == gefahren(farm.fahrten, "Store"), plan
    assert plan["jobs"][0]["source"] is None


def test_k1_zurueckstellen_bei_vollem_regal(farm, monkeypatch):
    """Strategie „defer": Der zu große Job rückt ans Ende, der kleine passt."""
    storage.write_json(af.SETTINGS_PATH, {**storage.read_json(af.SETTINGS_PATH, {}),
                                          "error_strategy": {"no_slot": "defer"}})
    d = bau([(MAG, "both"), (MAG, "none")], magazin=[4, 0])
    for f in range(1, 6):
        d["slots"][f"1-{f}"].update(status="done", object_height_mm=10.0)
    rack_store.save(d)
    storage.write_json(control.GEOMETRY_PATH, geometrie(d))
    welt_aus(farm, d)
    warteschlange([150.0, 20.0])
    messung(monkeypatch, {1: 150.0, 2: 20.0})

    async def ablauf():
        async with api() as c:
            plan = (await c.get("/api/autofarm/forecast")).json()
            assert (await start(c)).status_code == 200
            assert await bis(lambda: af._farm.get("error_class") == "all_deferred", 20), af._farm["log"][:6]
            await ende(c)
            return plan
    plan = lauf(ablauf())
    assert [(j["slot"], j["source"], j["reason"]) for j in plan["jobs"]] == \
        [(None, None, "rack_full"), ("1-6", "1-7", None)]
    assert gefahren(farm.fahrten, "Store") == ["1-6"] and gefahren(farm.fahrten, "Grab") == ["1-7"]


# ── K2: Platz ohne Regal ────────────────────────────────────────────────────

def anlage_mit_luecke():
    d = bau([(MAG, "both"), (MAG, "none"), (KOMPAKT, "none"), (MAG, "both")], magazin=[1, 4, 4, 1])
    rack_store.save(d)
    storage.write_json(control.GEOMETRY_PATH, geometrie(d))
    return d


@pytest.mark.parametrize("method,path,body", [
    ("POST", "/magazine/take", {"rack": 2}), ("PUT", "/magazine/2", {"count": 3}),
    ("PUT", "/slots/2-1", {"empty_plate": True}), ("PUT", "/slots/3-1", {"empty_plate": True}),
    ("PUT", "/slots/2-1", {"status": "done", "object_height_mm": 20}),
    ("PUT", "/slots/2-1", {"status": "printing"}),
])
def test_k2_von_hand_nichts_auf_platz_ohne_regal(farm, method, path, body):
    anlage_mit_luecke()
    vorher = rack_store.load()
    r = ruf(method, path, json=body)
    assert 400 <= r.status_code < 500, (r.status_code, r.text)
    assert rack_store.load() == vorher


def test_k2_auffuellen_und_leerplatten_meiden_den_platz(farm):
    anlage_mit_luecke()
    assert ruf("POST", "/magazine/refill", json={"value": 5}).status_code == 200
    assert rack_store.load()["magazine_counts"] == [5, 0, 0, 5]
    assert ruf("POST", "/compact/empty-plates", json={"count": 3}).status_code == 400


@pytest.mark.parametrize("op", ["grab", "store", "grab_magazine", "approach"])
def test_k2_bewegung_zu_platz_ohne_regal_wird_abgelehnt(farm, op):
    anlage_mit_luecke()
    with pytest.raises(ValueError):
        motion.build_op(control._load_geometry(), op, rack=2, slot=1)


def test_k2_alles_leer_nennt_keinen_platz_ohne_regal(farm):
    d = bau([(MAG, "none"), (MAG, "prints"), (MAG, "empty")], magazin=[0, 0, 0])
    assert rack_logic.plate_source(d)[0] == 3
    d = bau([(MAG, "none"), (MAG, "prints")], magazin=[0, 0])
    assert rack_logic.plate_source(d)[0] != 1, rack_logic.plate_source(d)


# ── K3: Höhen ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("h,faecher", [(8.0, 1), (8.1, 2), (24.0, 2), (24.1, 3), (100.0, 7)])
def test_k3_kompakt_sperrt_faecher_darueber(farm, h, faecher):
    d = bau([(KOMPAKT, "prints"), (MAG, "empty")], magazin=[0, 4])
    d["slots"]["1-9"].update(status="done", object_height_mm=8.0)
    ziel = rack_logic.store_slot(d, h)
    assert ziel == f"1-{9 + faecher}"            # nur anhängen: darunter, mit der eigenen Höhe darüber
    d["slots"][ziel].update(status="done", object_height_mm=h)
    assert forecast.covers(d, ziel, h) == [f"1-{9 + faecher - i}" for i in range(1, faecher)]
    assert physik(d) == []


@pytest.mark.parametrize("h,erwartet,darueber", [
    (25.0, "1-1", "1-2"), (25.1, "1-1", "1-3"), (70.0, "1-1", "1-3"), (70.1, "1-1", "1-3"),
    (75.0, "1-1", "1-3"), (120.0, "1-1", "1-4"), (121.0, "1-1", "1-4"),
])
def test_k3_original_nach_abstand(farm, h, erwartet, darueber):
    d = bau([(MAG, "prints"), (KOMPAKT, "empty")])
    ziel = rack_logic.store_slot(d, h)
    assert ziel == erwartet
    d["slots"][ziel].update(status="done", object_height_mm=h)
    assert rack_logic.store_slot(d, 20.0) == darueber


def test_k3_original_unter_dem_magazin_und_zu_hoch(farm):
    d = bau([(MAG, "both"), (KOMPAKT, "empty")], magazin=[4, 0])
    assert rack_logic.storable(275.0, d)["ok"] and rack_logic.store_slot(d, 275.0) == "1-1"
    assert not rack_logic.storable(276.0, d)["ok"] and rack_logic.store_slot(d, 276.0) is None


# ── K4: Umbau ───────────────────────────────────────────────────────────────

def dateien():
    return [pathlib.Path(p).read_bytes() for p in (rack_store.SLOTS_PATH, control.GEOMETRY_PATH)]


def stand(regale=None, **kw):
    d = bau(regale or [(MAG, "both"), (LOSE, "both"), (KOMPAKT, "both")], **kw)
    rack_store.save(d)
    storage.write_json(control.GEOMETRY_PATH, geometrie(d))
    return d


BELEGT = [{"status": "done"}, {"status": "printing"}, {"status": "locked"}, {"empty_plate": True},
          {"status": "locked", "object_height_mm": 30.0}]


@pytest.mark.parametrize("inhalt", BELEGT, ids=lambda x: str(x))
@pytest.mark.parametrize("wie", ["bauart", "none", "weniger_faecher", "weniger_regale"])
def test_k4_belegtes_fach_wird_nicht_wegkonfiguriert(farm, inhalt, wie):
    d = stand()
    d["slots"]["3-20"].update(inhalt)
    rack_store.save(d)
    alle = {"1": {**MAG, "content": "both"}, "2": {**LOSE, "content": "both"}, "3": {**KOMPAKT, "content": "both"}}
    num = None
    if wie == "bauart":
        alle["3"] = {**MAG, "content": "both"}
    elif wie == "none":
        alle["3"]["content"] = "none"
    elif wie == "weniger_faecher":
        alle["3"]["slots_per_rack"] = 12
    else:
        alle.pop("3")
        num = 2
    vorher = dateien()
    r = ruf("PUT", "/racks", json={"racks": alle, **({"num_racks": num} if num else {})})
    assert r.status_code == 409 and r.json()["detail"]["slots"] == ["3-20"], r.text
    assert dateien() == vorher


def test_k4_uebrige_hoehe_im_freien_fach_haelt_den_umbau_nicht_auf(farm):
    """Bis v1.1.104 galt „frei, aber mit Höhe" als belegt. Die Höhe war nur vom Entsperren übrig."""
    d = stand()
    d["slots"]["3-20"].update(status="free", object_height_mm=30.0)
    rack_store.save(d)
    alle = {"1": {**MAG, "content": "both"}, "2": {**LOSE, "content": "both"},
            "3": {**KOMPAKT, "content": "both", "slots_per_rack": 12}}
    r = ruf("PUT", "/racks", json={"racks": alle})
    assert r.status_code == 200 and "3-20" not in rack_store.load()["slots"], r.text


def test_k4_magazin_einschalten_verliert_keine_leerplatten_marken(farm):
    """Original-Regal ohne Magazin mit markierten Platten → Magazin an: ablehnen oder behalten."""
    d = stand([(LOSE, "both"), (KOMPAKT, "both")], marken=("1-1", "1-2", "1-3"))
    vorher = dateien()
    r = ruf("PUT", "/racks", json={"racks": {"1": {**MAG, "content": "both"}, "2": {**KOMPAKT, "content": "both"}}})
    nachher = rack_store.load()
    behalten = [k for k, s in nachher["slots"].items() if s["empty_plate"]]
    assert (400 <= r.status_code < 500 and dateien() == vorher) or behalten == ["1-1", "1-2", "1-3"], \
        (r.status_code, behalten, nachher["magazine_counts"], d["magazine_counts"])


@pytest.mark.parametrize("inhalt", ["prints", "none"])
def test_k4_ohne_leere_platten_im_regal_zaehlt_kein_stapel(farm, inhalt):
    """Absicht: Wer „Drucke“ oder „Kein Regal“ einstellt, sagt damit, dass dort keine leeren
    Platten liegen. Ein aufgehobener Zähler ließe den Arm später ins leere Magazin greifen."""
    stand([(MAG, "both"), (KOMPAKT, "both")], magazin=[3, 0])
    for jetzt in (inhalt, "both"):
        r = ruf("PUT", "/racks", json={"racks": {"1": {**MAG, "content": jetzt}, "2": {**KOMPAKT, "content": "both"}}})
        assert r.status_code == 200, r.text
        assert rack_store.load()["magazine_counts"][0] == 0


@pytest.mark.parametrize("zustand", ["laeuft", "pausiert", "stress", "start_unterwegs"])
def test_k4_nicht_waehrend_arm_oder_farm_belegt(farm, monkeypatch, zustand):
    stand()
    if zustand in ("laeuft", "pausiert"):
        monkeypatch.setitem(af._farm, "running", True)
        monkeypatch.setitem(af._farm, "paused", zustand == "pausiert")
    elif zustand == "stress":
        monkeypatch.setitem(af._stress, "running", True)
    else:
        monkeypatch.setattr(af, "_start_pending", True)
    vorher = dateien()
    r = ruf("PUT", "/racks", json={"racks": {}})
    assert r.status_code == 409 and dateien() == vorher, (r.status_code, r.text[:200])


UNSINN = [
    '', 'null', '[]', '"x"', '{}', '{"racks": null}', '{"racks": 1}', '{"racks": "abc"}',
    '{"racks": {"0": {}}}', '{"racks": {"-1": {}}}', '{"racks": {"01": {}}}', '{"racks": {"1": []}}',
    '{"racks": {"1": "compact"}}', '{"racks": {"1": {"rack_type": 5}}}', '{"racks": {"1": {"content": ["none"]}}}',
    '{"racks": {"1": {"content": {"a": 1}}}}', '{"racks": {"1": {"slots_per_rack": "abc"}}}',
    '{"racks": {"1": {"slots_per_rack": null}}}', '{"racks": {"1": {"slots_per_rack": []}}}',
    '{"racks": {"1": {"slots_per_rack": 1e999}}}', '{"racks": {"1": {"slots_per_rack": "inf"}}}',
    '{"racks": {"1": {"magazine_slot": "inf"}}}', '{"racks": {"1": {"slot_height_mm": "x"}}}',
    '{"racks": {"1": {"slot_height_mm": 1' + "0" * 400 + '}}}',
    '{"racks": {"1": {"magazine_slot": 3}}}', '{"racks": {}, "num_racks": "3"}',
    '{"racks": {}, "num_racks": true}', '{"racks": {}, "num_racks": 2.5}', '{"racks": {}, "num_racks": 11}',
    '{"racks": {}, "num_racks": 1e999}',
]


@pytest.mark.parametrize("roh", UNSINN, ids=lambda x: x[:60])
def test_k4_ungueltige_eingaben_4xx_nie_500(farm, roh):
    stand()
    vorher = dateien()
    try:
        r = ruf("PUT", "/racks", content=roh.encode(), headers={"content-type": "application/json"})
    except Exception as e:             # der ASGI-Transport reicht einen Serverfehler durch
        pytest.fail(f"500: {type(e).__name__}: {e}")
    assert 400 <= r.status_code < 500, (r.status_code, r.text[:200])
    assert dateien() == vorher


@pytest.mark.parametrize("feld,wert", [("slot_height_mm", "NaN"), ("slot_height_mm", float("nan"))])
def test_k4_nan_fachhoehe(farm, feld, wert):
    stand()
    vorher = dateien()
    roh = json.dumps({"racks": {"1": {**MAG, feld: wert}}}).encode()
    r = ruf("PUT", "/racks", content=roh, headers={"content-type": "application/json"})
    assert (400 <= r.status_code < 500 and dateien() == vorher), (r.status_code, rack_store.load().get("rack_overrides"))


def test_k4_text_false_oeffnet_das_regal_nicht(farm):
    stand()
    alle = {"1": {**MAG, "content": "both"}, "2": {**LOSE, "content": "both"},
            "3": {**KOMPAKT, "content": "both", "compact_top_open": "false"}}
    r = ruf("PUT", "/racks", json={"racks": alle})
    assert 400 <= r.status_code < 500 or \
        rack_store.load()["rack_overrides"]["3"]["compact_top_open"] is False, \
        rack_store.load()["rack_overrides"]["3"]


def test_k4_ohne_magnet_greifer_abgelehnt(farm):
    stand([(MAG, "both"), (MAG, "both")])
    g = storage.read_json(control.GEOMETRY_PATH, {})
    storage.write_json(control.GEOMETRY_PATH, {**g, "gripper": "clamp"})
    vorher = dateien()
    r = ruf("PUT", "/racks", json={"racks": {"2": {**KOMPAKT, "content": "both"}}})
    assert r.status_code == 400 and dateien() == vorher


# ── K5: Vorhersage liest nur ────────────────────────────────────────────────

def abbild(tmp):
    return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp.iterdir() if p.is_file()}


def hole():
    async def ein():
        async with api() as c:
            return await c.get("/api/autofarm/forecast")
    return lauf(ein())


@pytest.mark.parametrize("fall", ["gemischt", "altes_format", "ohne_migration", "ohne_datei", "laeuft"])
def test_k5_vorhersage_aendert_nichts(farm, monkeypatch, fall):
    if fall == "gemischt":
        stand(magazin=[2, 0, 0], marken=("2-1", "3-1"))
    elif fall == "altes_format":
        storage.write_json(rack_store.SLOTS_PATH, {"rows": 1, "cols": 6, "slots": {}})
    elif fall == "ohne_migration":
        storage.write_json(rack_store.SLOTS_PATH, {"num_racks": 2, "slots_per_rack": 6, "magazine_slot": 0,
                                                   "magazine_counts": [2, 0]})
    elif fall == "laeuft":
        stand(magazin=[2, 0, 0])
        monkeypatch.setitem(af._farm, "running", True)
        monkeypatch.setitem(af._farm, "bed", "printing")
    warteschlange([20.0, 150.0, 900.0])
    zustand = copy.deepcopy(af._farm)
    vorher = abbild(farm.tmp)
    r = hole()
    assert r.status_code == 200, r.text
    assert hole().json() == r.json()
    assert abbild(farm.tmp) == vorher
    assert af._farm == zustand and farm.fahrten == [] and farm.cmds == []


def test_k5_kaputte_regaldatei_bleibt_und_gibt_keinen_absturz(farm):
    pathlib.Path(rack_store.SLOTS_PATH).write_text("{kaputt", encoding="utf-8")
    vorher = abbild(farm.tmp)
    try:
        r = hole()
    except storage.BrokenFile:
        pytest.fail("BrokenFile ungefangen")
    assert r.status_code != 200 and r.status_code != 500, r.text
    assert abbild(farm.tmp) == vorher


# ── K6: einheitliche Anlagen wie vor dem Umbau ──────────────────────────────

VOR_DEM_MISCHEN = "95e6fd2"


def alte_logik():
    quelle = subprocess.run(
        ["git", "show", f"{VOR_DEM_MISCHEN}:backend/app/services/rack_logic.py"],
        cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), capture_output=True)
    if quelle.returncode != 0:
        pytest.skip("Alter Stand nicht lesbar (kein Git)")
    modul = types.ModuleType("rack_logic_alt")
    exec(compile(quelle.stdout.decode("utf-8"), "rack_logic_alt", "exec"), modul.__dict__)
    return modul


def alte_fachwahl(alt):
    router = subprocess.run(["git", "show", f"{VOR_DEM_MISCHEN}:backend/app/routers/autofarm.py"],
                            cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            capture_output=True, check=True).stdout.decode("utf-8")
    text = router[router.index("def _find_slot_for_height("):router.index("def _halt(")]
    raum = {"Optional": Optional, "_rack_logic": alt, "_farm": {"jobs": []},
            "_slot_tolerance": alt.tolerance_of, "_stacked_pct": alt.stacked_pct_of,
            "_slots_needed": lambda h, sh, tol: alt.slots_needed(h, sh, tol),
            "_reserved_source_slots": alt.reserved_source_slots,
            "_is_blocked_from_below": alt.is_blocked_from_below, "_SlotLookupError": RuntimeError}
    exec(compile(text, "autofarm_alt", "exec"), raum)

    def waehle(data, hoehe, taken):
        raum["_farm"]["jobs"] = [{"id": i, "status": "pending", "slot": k} for i, k in enumerate(taken)]
        return raum["_find_slot_for_height"](hoehe, data=data)
    return waehle


def unterste_leere(d):
    """Gegenrechnung ohne rack_logic: höchstes Regal, größte Fachnummer, nie dicht über einem Druck → (Platte, Anzahl)."""
    leer, druck = [], []
    for key, s in d["slots"].items():
        r, f = map(int, key.split("-"))
        if s["status"] == "done":
            h = s.get("object_height_mm")
            druck.append((r, f, f - math.ceil((h + 8) / 16) + 1 if h else 1))
        elif s["status"] == "locked":
            druck.append((r, f, f))
        elif s.get("empty_plate") and s["status"] == "free":
            leer.append((r, f))
    eng = {(r, f) for r, f in leer for dr, df, oben in druck if dr == r and oben - 1 <= f < df}
    holbar = []
    for r, f in sorted(leer, reverse=True):            # über einer eingeklemmten liegt keine greifbare
        if (r, f) not in eng and ((r, f + 1) not in leer or (r, f + 1) in holbar):
            holbar.append((r, f))
    return max(holbar, default=(1, 1)), len(holbar)


def test_k6_einheitliche_anlagen_waehlen_wie_vorher():
    alt = alte_logik()
    waehle = alte_fachwahl(alt)
    for seed in range(1500):
        rng = random.Random(seed)
        n, kompakt, mag = rng.randint(1, 4), rng.random() < 0.34, rng.random() < 0.5
        d = rack_store.default_data(n, 6)
        cfg = {"slot_height_mm": rng.choice([45, 50, 55])}
        if kompakt:
            cfg = {"rack_type": "compact", "slots_per_rack": rng.choice([10, 23]), "slot_height_mm": 16,
                   "compact_top_open": rng.random() < 0.5}
        elif not mag:
            cfg["magazine_slot"] = 0
        rack_store.apply_config(d, cfg)
        assert "rack_overrides" not in d
        d["magazine_counts"] = [rng.choice([0, 1, 4]) for _ in range(n)]
        for s in d["slots"].values():
            x = rng.random()
            if x < 0.15:
                s.update(status="done", object_height_mm=rng.choice([None, 10, 60, 130]))
            elif x < 0.3 and (kompakt or not mag):
                s["empty_plate"] = True
            elif x < 0.35:
                s["status"] = "locked"
        h = rng.choice([0, 5, 40, 71, 170, 300, 900])
        taken = set(rng.sample(sorted(d["slots"]), min(2, len(d["slots"])))) | {"1-0"}
        neu, frueher = rack_logic.store_slot(d, h, taken), waehle(d, h, taken)
        if kompakt and neu != frueher:         # seit v1.1.104: unter die leeren Platten, aber zuletzt
            def darunter(key):
                r, f = map(int, key.split("-"))
                return any(d["slots"][f"{r}-{o}"].get("empty_plate") and d["slots"][f"{r}-{o}"]["status"] == "free"
                           for o in range(1, f))
            assert frueher is None or darunter(frueher), (seed, neu, frueher)
            if neu is None:
                assert not h, f"seed {seed}: {frueher} ging, jetzt kein Fach für {h} mm"
            else:
                r, unten = map(int, neu.split("-"))
                oben = unten - math.ceil((h + 8) / 16) + 1
                belegt = [f for f in range(1, d["slots_per_rack"] + 1)
                          if d["slots"][f"{r}-{f}"]["status"] != "free" or f"{r}-{f}" in taken
                          or d["slots"][f"{r}-{f}"].get("empty_plate")]
                if darunter(neu):
                    leer = d["slots"][f"{r}-{max(belegt)}"]
                    leer = leer["status"] == "free" and bool(leer.get("empty_plate")) and f"{r}-{max(belegt)}" not in taken
                    assert h and max(belegt) == oben - (2 if leer else 1), (seed, neu)
                else:
                    assert not {f for f in belegt if oben <= f <= unten + 1}, (seed, neu)
        else:
            assert neu == frueher, f"seed {seed}: Fachwahl {neu} != {frueher} bei {h} mm"
        for name, args in (("plate_source", (d,)), ("storable", (h, d)),
                           ("empty_plate_count", (d,)), ("reserved_source_slots", (d,)),
                           ("free_slots_for_empty_plate", (d,))):
            neu, frueher = getattr(rack_logic, name)(*args), getattr(alt, name)(*args)
            if kompakt and name in ("plate_source", "empty_plate_count"):
                platte, anzahl = unterste_leere(d)
                frueher = (*platte, False) if name == "plate_source" else anzahl
            assert neu == frueher, f"seed {seed}: {name} {neu} != {frueher}"
