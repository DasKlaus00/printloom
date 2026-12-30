"""Eingaben an den Endpunkten (Fach, Farm-Einstellungen, Platte) und alter Unsinn im Speicher."""
import asyncio
import math
import zipfile

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402

from height_mock import masse  # noqa: E402
from app.db import database  # noqa: E402
from app.routers import autofarm as af  # noqa: E402
from app.routers import rack_manager as rm  # noqa: E402
from app.services import farm_settings, rack_logic, rack_store, storage  # noqa: E402


@pytest.fixture(autouse=True)
def regal(tmp_path, monkeypatch):
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    monkeypatch.setattr(af, "SETTINGS_PATH", str(tmp_path / "settings.json"))
    monkeypatch.setattr(farm_settings, "PATH", str(tmp_path / "settings.json"))
    monkeypatch.setitem(af._farm, "jobs", [])
    data = rack_store.default_data(1, 6)
    data["slot_height_mm"] = 50
    rack_store.save(data)


@pytest.mark.parametrize("body", [
    {"status": "kaputt"}, {"status": None}, {"status": 3},
    {"object_height_mm": "40"}, {"object_height_mm": -1}, {"object_height_mm": True},
    {"object_height_mm": math.nan}, {"object_height_mm": math.inf}, {"object_height_mm": 100000},
])
def test_fach_lehnt_unsinn_ab(body):
    with pytest.raises(HTTPException) as e:
        rm.update_slot("1-1", body)
    assert e.value.status_code == 422
    assert rack_store.load()["slots"]["1-1"] == rack_store.default_slot()


@pytest.mark.parametrize("body", [
    {"status": "occupied"}, {"status": "locked"}, {"object_height_mm": 40}, {"object_height_mm": None},
])
def test_fach_nimmt_gueltiges(body):
    assert rm.update_slot("1-1", body)["success"]


@pytest.mark.parametrize("wert", ["hoch", -5, math.nan, math.inf, True, [1]])
def test_gespeicherter_unsinn_blockiert_und_bricht_nicht_ab(wert):
    data = rack_store.load()
    data["slots"]["1-2"].update(status="done", object_height_mm=wert)
    rack_store.save(data)
    # Unbekannte Höhe: alles darüber gilt als belegt, darunter bleibt nutzbar.
    assert af._find_slot_for_height(20) == "1-1"   # 1-2 belegt: höchstens 25 mm
    data = rack_store.load()
    data["slots"]["1-1"].update(status="locked")
    rack_store.save(data)
    assert af._find_slot_for_height(20) is None


def test_gespeicherter_unsinn_im_kompakt_regal_deckt_alles_darueber():
    data = {"rack_type": "compact", "slots_per_rack": 6, "slot_height_mm": 16,
            "slots": {"1-4": {"status": "done", "object_height_mm": "hoch"}}}
    assert set(rack_logic.compact_covered(data)) == {"1-1", "1-2", "1-3"}


def test_regal_mit_nan_bleibt_anzeigbar():
    data = rack_store.load()
    data["slots"]["1-2"].update(status="done", object_height_mm=math.nan)
    rack_store.save(data)
    assert rm.get_all()["slots"]["1-2"]["object_height_mm"] is None


def _speichern(**felder):
    return asyncio.run(af.save_settings(af.SettingsPayload(**felder)))


@pytest.mark.parametrize("felder", [
    {"poll_interval": 0}, {"poll_interval": -5}, {"min_print_minutes": -1}, {"move_timeout_s": 5},
    {"idle_off_min": -1}, {"progress_stall_min": -1}, {"failed_retries": -1},
    {"power_price_eur_kwh": math.nan}, {"machine_rate_eur_h": -1},
    {"error_strategy": {"hms": "weiter"}}, {"error_strategy": {"gibtsnicht": "pause"}},
    {"error_strategy": {"connection_lost": "eject"}},
    {"timezone": "Mond/Krater"}, {"timezone": "../x"},
    {"operating_start": "25:00"}, {"operating_days": [7]},
    {"operating_schedule": [{"enabled": True, "start": "8 Uhr", "end": "06:00"}] * 7},
    {"operating_schedule": [{"enabled": True, "start": "08:00", "end": "06:00"}] * 3},
])
def test_einstellungen_lehnen_unsinn_ab(felder):
    with pytest.raises(HTTPException) as e:
        _speichern(**felder)
    assert e.value.status_code == 422
    assert storage.read_json(af.SETTINGS_PATH, None) is None


def test_kein_bool_als_zahl():
    with pytest.raises(ValueError):
        af.SettingsPayload(poll_interval=True)


def test_gueltige_einstellungen():
    assert _speichern(poll_interval=30, timezone="Europe/Berlin",
                      error_strategy={"connection_lost": "skip", "no_slot": "defer"},
                      operating_schedule=[{"enabled": True, "start": "22:00", "end": "06:00"}] * 7)["success"]


def test_alte_werte_bleiben_ladbar_und_speicherbar():
    alt = {"poll_interval": "schnell", "move_timeout_s": [1], "timezone": "Mond/Krater",
           "error_strategy": {"alt": "weg"}, "operating_schedule": ["x"] * 7, "failed_retries": "x"}
    storage.write_json(af.SETTINGS_PATH, alt)
    assert asyncio.run(af.get_settings())["timezone"] == "Mond/Krater"
    live = af._live_settings({**af._DEFAULT_SETTINGS, **alt})
    assert live["poll_interval"] == 20 and live["move_timeout_s"] == 180
    # Unveränderte Altwerte schickt die Oberfläche mit zurück: das darf nicht sperren.
    assert _speichern(timezone="Mond/Krater", error_strategy={"alt": "weg"}, use_ams=False)["success"]


def test_profil_mit_unsinn_wird_nicht_uebernommen():
    from app.services import profiles
    assert profiles._apply_settings({"poll_interval": -1}) is False


@pytest.fixture
def datei(tmp_path, monkeypatch):
    p = tmp_path / "teile.gcode.3mf"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("Metadata/plate_1.gcode", "G1 Z10\n")
        z.writestr("Metadata/plate_2.gcode", "G1 Z10\n")

    class Zeile:
        id, file_type, original_filename, file_path = 3, ".3mf", p.name, str(p)

    class DB:
        def query(self, *a):
            class Q:
                def filter(self, *a, **kw):
                    return self

                def first(self):
                    return Zeile()
            return Q()

        def close(self):
            pass

    async def passt(*a):
        return None

    async def hoehe(job):
        return 30.0, 0.2
    monkeypatch.setattr(af, "SessionLocal", DB)
    monkeypatch.setattr(database, "SessionLocal", DB)
    monkeypatch.setattr(af, "_assert_fits_farm_printer", passt)
    monkeypatch.setattr(af, "_measure_job", masse(hoehe))


def _einreihen(plate):
    return asyncio.run(af._prepare_job(af.EnqueueRequest(fileId=3, fileName="teile", slot="1-0",
                                                         plate=plate)))


@pytest.mark.parametrize("plate", [77, 0, -1])
def test_platte_die_es_nicht_gibt(datei, plate):
    with pytest.raises(HTTPException) as e:
        _einreihen(plate)
    assert e.value.status_code == 422


@pytest.mark.parametrize("plate", [None, 1, 2])
def test_vorhandene_platte(datei, plate):
    assert _einreihen(plate)["plate"] == plate
