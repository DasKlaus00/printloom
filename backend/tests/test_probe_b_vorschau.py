"""Belastungsprobe B: Vorschau gegen das, was die Farm wirklich fährt. Rot heißt: Befund."""
import random
import re

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af, control  # noqa: E402
from app.services import rack_store, storage  # noqa: E402
from farm_simulator import farm, jobs  # noqa: E402,F401
from test_abnahme_gemischt import (KOMPAKT, LOSE, MAG, bau, fahre_farm, gefahren, geometrie, physik,  # noqa: E402
                                   zufall)
from test_abnahme_nachts import ruf  # noqa: E402


def loses_regal():
    """Alle Fächer lagern, ohne Magazin: Fächer 1–5 mit Drucken, in Fach 6 die letzte leere Platte."""
    d = rack_store.default_data(1, 6)
    rack_store.apply_config(d, {"magazine_slot": 0})
    for f in range(1, 6):
        d["slots"][f"1-{f}"].update(status="done", object_height_mm=20.0)
    d["slots"]["1-6"]["empty_plate"] = True
    return d


def test_ablaufvorschau_nennt_das_fach_der_farm(farm, monkeypatch):
    """„Ablauf ansehen“ (POST /autofarm/dry-run) gegen die Vorhersage und die echte Farm."""
    d = loses_regal()
    erst, _ = fahre_farm(farm, monkeypatch, d, [20.0])
    assert gefahren(farm.fahrten, "Store") == ["1-6"] and erst["jobs"][0]["slot"] == "1-6"
    af._farm["jobs"] = []
    rack_store.save(d)
    v = ruf("POST", "/api/autofarm/dry-run", json={"height_mm": 20}).json()
    assert v["start"]["target_slot"] == "1-6", \
        (v["start"]["target_slot"], [w["message"] for w in v["warnings"]])


def test_ablaufvorschau_kompakt_nennt_das_fach_der_farm(farm, monkeypatch):
    d = bau([({**KOMPAKT, "slots_per_rack": 8}, "both"), (MAG, "none")])
    d["slots"]["1-1"]["empty_plate"] = d["slots"]["1-2"]["empty_plate"] = True
    erst, _ = fahre_farm(farm, monkeypatch, d, [5.0])
    echt = gefahren(farm.fahrten, "Store")
    af._farm["jobs"] = []
    rack_store.save(d)
    v = ruf("POST", "/api/autofarm/dry-run", json={"height_mm": 5}).json()
    assert [v["start"]["target_slot"]] == (echt or [""]), (erst, echt, v["start"])


@pytest.mark.parametrize("wert", ["1e400", "Infinity", '"inf"', '"nan"', "NaN", "-5", "null", "[]"])
def test_ablaufvorschau_hoehe_ohne_500(farm, wert):
    rack_store.save(loses_regal())
    r = ruf("POST", "/api/autofarm/dry-run", content=b'{"height_mm": %s}' % wert.encode(),
            headers={"content-type": "application/json"})
    assert r.status_code < 500, (r.status_code, r.text[:200])


@pytest.mark.parametrize("block", range(6))
def test_zufallsanlagen_fahren_die_vorhersage(farm, monkeypatch, block):
    """Echter Farmlauf, neue Zufallsanlagen (nicht die der Abnahme)."""
    seed = 7000 + block
    rng, d = zufall(seed)
    hoehen = [rng.choice([5.0, 20.0, 40.0, 70.0, 71.0, 120.0, 180.0]) for _ in range(6)]
    fahre_farm(farm, monkeypatch, d, hoehen)
    assert farm.verstoesse == [] and physik(rack_store.load()) == []
