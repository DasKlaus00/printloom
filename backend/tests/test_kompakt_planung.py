"""Kompakt-Regal: Drucke gemeinsam planen (W02). Die Reihenfolge der Warteschlange bleibt, gewählt
wird nur das Fach. Nur mit den gemessenen Maßen (W01)."""
import random

import pytest

from app.services import forecast, rack_logic

from test_kompakt_hoehe import ablegen
from test_kompakt_luecken import planen, regal


def zwei_loecher(**kw):
    """Frei: Fächer 1–5 und 10–12, sonst liegen flache Drucke."""
    data = regal(frei=70, **kw)
    for s in (*range(6, 10), *range(13, 22)):
        ablegen(data, f"1-{s}", 4)
    return data


def test_das_fach_laesst_platz_fuer_den_naechsten():
    data = planen(zwei_loecher())
    assert rack_logic.store_slot(data, 4) == "1-1"                  # ohne Warteschlange wie bisher
    ziel = rack_logic.store_slot(data, 4, upcoming=[49])
    assert ziel != "1-1"
    ablegen(data, ziel, 4)
    assert rack_logic.store_slot(data, 49)


def test_bei_gleichstand_wie_bisher():
    data = planen(zwei_loecher())
    assert rack_logic.store_slot(data, 4, upcoming=[500]) == "1-1"


def test_ohne_masse_wird_nicht_vorausgeplant():
    data = planen(regal(greifer=None, frei=None))
    assert rack_logic.store_slot(data, 4, upcoming=[300, 300]) == rack_logic.store_slot(data, 4) == "1-1"


def test_warteschlange_nur_wartende_mit_bekannter_hoehe():
    jobs = [{"status": "pending", "object_height_mm": h} for h in (10, 0, 20, 30, 40, 50, 60, 70, 80)]
    jobs[2]["deferred"] = {"class": "no_slot"}
    jobs.insert(0, {"status": "done", "object_height_mm": 5})
    assert forecast.heights_after(jobs) == [10, 30, 40, 50, 60, 70]
    assert forecast.heights_after(jobs, limit_mm=45, height_of=lambda j: j["object_height_mm"]) == [10, 30, 40]


def test_reservierte_faecher_bleiben():
    data = planen(zwei_loecher())
    assert rack_logic.store_slot(data, 4, {"1-11", "1-4"}, upcoming=[49]) not in ("1-11", "1-4")


def pruefen(data, fach, h):
    """Die Regeln von W06 und W01 noch einmal unabhängig gerechnet (Fach 1 oben, 16 mm)."""
    z = lambda f: 340 - (f - 1) * 16
    belegt = {int(k.split("-")[1]): s for k, s in data["slots"].items()
              if s.get("empty_plate") or s.get("status") not in ("free", "ready", "off")}
    assert fach not in belegt and data["slots"][f"1-{fach}"]["status"] == "free"
    darueber = [f for f in belegt if f < fach]
    decke = z(max(darueber)) if darueber else z(1) + data["compact_headroom_mm"]
    assert decke - z(fach) >= h + 13 + 4
    assert z(fach) - 18 >= 0
    for f, s in belegt.items():
        if f > fach:
            assert z(f) + 1 + (s.get("object_height_mm") or 0) <= z(fach) - 18 - data["compact_gripper_mm"] - 2


@pytest.mark.parametrize("seed", range(150))
def test_zufall_das_gewaehlte_fach_haelt_alle_regeln(seed):
    rng = random.Random(seed)
    data = regal(greifer=rng.choice([3, 8, 15]), frei=rng.choice([0, 40, 90, 200]))
    for s in range(1, 22):
        w = rng.random()
        if w < 0.2:
            ablegen(data, f"1-{s}", rng.choice([4, 10, 25]))
        elif w < 0.26:
            data["slots"][f"1-{s}"]["empty_plate"] = True
        elif w < 0.29:
            data["slots"][f"1-{s}"]["status"] = "off"
    data = planen(data)
    h = rng.choice([4, 12, 30, 49, 90])
    ziel = rack_logic.store_slot(data, h, upcoming=[rng.choice([4, 30, 49, 90]) for _ in range(rng.randint(0, 8))])
    if ziel:
        pruefen(data, int(ziel.split("-")[1]), h)
        assert rack_logic.compact_room_problem(data, 1, int(ziel.split("-")[1]), h) is None


def test_volle_suche_bleibt_schnell():
    import time
    data = planen(regal(nr=3, spr=40))
    start = time.perf_counter()
    rack_logic.store_slot(data, 4, upcoming=[30] * 20)
    assert time.perf_counter() - start < 3
