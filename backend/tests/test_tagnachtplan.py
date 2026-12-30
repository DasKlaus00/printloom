"""Vorhersage für eine nur gedachte Reihenfolge und die Spulenlage über die ganze Reihe."""
import asyncio

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af  # noqa: E402
from app.services import bambu_manager, farm_settings, print_file, rack_store, spool_check, storage  # noqa: E402
from farm_simulator import api, farm, jobs, regal  # noqa: E402,F401


def fach(i, typ="PLA", farbe="FF0000FF", remain=50, gewicht="1000"):
    return {"id": str(i), "tray_type": typ, "tray_color": farbe, "remain": remain, "tray_weight": gewicht}


def ams(*faecher):
    return {"ams": [{"id": "0", "tray": list(faecher)}]}


def braucht(gramm, typ="PLA", farbe="#FF0000", slot=1):
    return {"slot": slot, "type": typ, "color": farbe, "grams": gramm}


def druck(*usage, **kw):
    return {"usage": list(usage), "manual": [], **kw}


def lage(prints, raw, **kw):
    return [r["state"] for r in spool_check.queue(prints, raw, **kw)]


def test_was_fruehere_drucke_holen_fehlt_den_spaeteren():
    raw = ams(fach(0))                                                   # 500 g
    assert lage([druck(braucht(200)), druck(braucht(200)), druck(braucht(200))], raw) == ["ok", "ok", "short"]
    # genau aufgebraucht reicht noch
    assert lage([druck(braucht(300)), druck(braucht(200))], raw) == ["ok", "ok"]


def test_unbekannter_verbrauch_macht_die_folgenden_unbekannt():
    raw = ams(fach(0), fach(1, "PETG"))
    assert lage([druck(braucht(None)), druck(braucht(10)), druck(braucht(10, "PETG"))], raw) == ["unknown", "unknown", "ok"]
    # nichts über die Datei bekannt: Dann ist es jedes Fach
    assert lage([druck(), druck(braucht(10, "PETG"))], raw) == ["unknown", "unknown"]


def test_laufender_druck_zaehlt_nur_mit_seinem_rest():
    raw = ams(fach(0))
    assert lage([druck(braucht(400), share=0.25), druck(braucht(400))], raw) == ["ok", "ok"]
    assert lage([druck(braucht(400)), druck(braucht(400))], raw) == ["ok", "short"]


def test_zuordnung_von_hand_gilt_und_unpassende_ist_unbekannt():
    raw = ams(fach(0, remain=1), fach(1))
    assert lage([druck(braucht(100), manual=[1])], raw) == ["ok"]
    assert lage([druck(braucht(100), manual=[9])], raw) == ["unknown"]
    assert lage([druck(braucht(100), manual=[0, 1])], raw) == ["unknown"]


def test_fehlendes_material_und_leeres_ams():
    assert lage([druck(braucht(10, "ABS"))], ams(fach(0))) == ["no_material"]
    assert lage([druck(braucht(10))], {}) == ["unknown"]


def test_reihenfolge_ist_nur_gedacht(farm, monkeypatch):
    regal(farm)
    jobs(3)
    for j, h in zip(af._farm["jobs"], (20.0, 60.0, 20.0)):
        j["object_height_mm"] = h
    storage.write_json(af.SETTINGS_PATH, {**farm_settings.DEFAULTS, "use_ams": True})
    vorher = ([dict(j) for j in af._farm["jobs"]], rack_store.load())
    monkeypatch.setattr(print_file, "filament_usage", lambda *a, **k: [braucht(200)])
    monkeypatch.setattr(bambu_manager, "last_status", lambda d: {"print": {"ams": ams(fach(0))}})

    async def lauf():
        async with api() as c:
            normal = (await c.get("/api/autofarm/forecast")).json()
            anders = (await c.get("/api/autofarm/forecast", params={"order": "3,1", "spools": True})).json()
            schlecht = [(await c.get("/api/autofarm/forecast", params={"order": o})).status_code
                        for o in ("a", "1;2", "1,,2", "-1", "1," * 9 + "x")]
            fremd = (await c.get("/api/autofarm/forecast", params={"order": "99,2,2"})).json()
            return normal, anders, schlecht, fremd
    normal, anders, schlecht, fremd = asyncio.run(lauf())
    assert [j["id"] for j in normal["jobs"]] == [1, 2, 3] and "spools" not in normal
    assert [j["id"] for j in anders["jobs"]] == [3, 1, 2]                # was fehlt, kommt hinten dran
    assert [anders["spools"][i]["state"] for i in "312"] == ["ok", "ok", "short"]
    assert anders["spools"]["2"]["trays"] == ["A1"]
    assert schlecht == [422] * 5
    assert [j["id"] for j in fremd["jobs"]] == [2, 1, 3]
    assert ([dict(j) for j in af._farm["jobs"]], rack_store.load()) == vorher


def test_ohne_ams_nutzung_ist_die_spulenlage_unbekannt(farm, monkeypatch):
    regal(farm)
    jobs(1)
    monkeypatch.setattr(print_file, "filament_usage", lambda *a, **k: [braucht(200)])
    monkeypatch.setattr(bambu_manager, "last_status", lambda d: {"print": {"ams": ams(fach(0))}})
    assert af.get_forecast(spools=True)["spools"]["1"] == {"state": "unknown", "trays": []}
