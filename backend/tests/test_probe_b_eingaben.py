"""Belastungsprobe B: Eingaben am Regal, Fehlerfoto bei vollem Speicher. Rot heißt: Befund."""
import asyncio
import json
import os

import pytest

pytest.importorskip("fastapi")

from app.routers import printer  # noqa: E402
from app.services import rack_logic, rack_store  # noqa: E402
from farm_simulator import farm  # noqa: E402,F401
from test_abnahme_nachts import JPEG, anlage, dateien, ruf  # noqa: E402,F401

KOPF = {"content-type": "application/json"}


@pytest.fixture
def lose(anlage):
    d = rack_store.default_data(2, 6)
    rack_store.apply_config(d, {"magazine_slot": 0})
    rack_store.save(d)
    return anlage


@pytest.mark.parametrize("wert", ['"false"', '"nein"', "[0]", "0.0001", '{"a": 1}'])
def test_marke_leere_platte_nimmt_nur_ja_oder_nein(lose, wert):
    """bool("false") ist Ja: Danach greift der Arm in ein leeres Fach."""
    r = ruf("PUT", "/api/rack-manager/slots/1-1", content=b'{"empty_plate": %s}' % wert.encode(), headers=KOPF)
    d = rack_store.load()
    assert 400 <= r.status_code < 500 or not d["slots"]["1-1"]["empty_plate"], \
        (r.status_code, "Quelle der nächsten Platte:", rack_logic.plate_source(d))


@pytest.mark.parametrize("feld", ["note", "file_name"])
def test_halbes_emoji_im_fach_legt_die_regalseite_nicht_lahm(anlage, feld):
    ruf("PUT", "/api/rack-manager/slots/1-1", content=json.dumps({feld: "Vase \ud83d"}).encode(), headers=KOPF)
    r = ruf("GET", "/api/rack-manager/")
    assert r.status_code == 200, f"GET /rack-manager/ antwortet jetzt dauerhaft {r.status_code}"


@pytest.mark.parametrize("roh", ['{"value": "abc"}', '{"value": [1]}', '{"value": 1e400}', '{"value": NaN}'])
def test_magazin_auffuellen_ohne_500(anlage, roh):
    r = ruf("POST", "/api/rack-manager/magazine/refill", content=roh.encode(), headers=KOPF)
    assert r.status_code < 500, r.status_code


def test_magazin_auffuellen_klemmt_wie_die_anderen_wege(anlage):
    ruf("POST", "/api/rack-manager/magazine/refill", json={"value": 10 ** 9})
    assert max(rack_store.load()["magazine_counts"]) <= rack_store.LIMITS["magazine_count"][1], \
        rack_store.load()["magazine_counts"]


@pytest.mark.parametrize("roh", ['{"slot_ids": 5}', '{"slot_ids": [[1]]}', '{"slot_ids": [{"a": 1}]}'])
def test_faecher_raeumen_ohne_500(anlage, roh):
    r = ruf("POST", "/api/rack-manager/slots/clear", content=roh.encode(), headers=KOPF)
    assert r.status_code < 500, r.status_code


@pytest.mark.parametrize("pfad,roh", [
    ("/api/rack-manager/magazine/take", '{"rack": 1e400}'),
    ("/api/rack-manager/slots/1-1", '{"object_height_mm": 1%s}' % ("0" * 400)),
    ("/api/control/ottoeject/preview", '{"op": 5}'),
    ("/api/control/ottoeject/preview", '{"op": "grab", "rack": "abc"}'),
    ("/api/control/ottoeject/preview", '{"op": "grab", "geometry": "x"}'),
    ("/api/control/ottoeject/op", '{"op": "grab", "rack": [1]}'),
    ("/api/control/ottoeject/geometry/check", '{"geometry": "x"}'),
    ("/api/control/ottoeject/calibration/goto", '{"key": "rack", "rack": 1%s}' % ("0" * 400)),
])
def test_unsinn_gibt_4xx(anlage, pfad, roh):
    r = ruf("PUT" if "/slots/" in pfad else "POST", pfad, content=roh.encode(), headers=KOPF)
    assert 400 <= r.status_code < 500, r.status_code


@pytest.mark.parametrize("roh", ['{"count": 1e400}', '{"count": -1}', '{"count": "x"}'])
def test_leere_platten_eintragen_ohne_500(anlage, roh):
    d = rack_store.default_data(2, 6)
    rack_store.apply_config(d, {"rack_type": "compact", "slots_per_rack": 23, "slot_height_mm": 16})
    rack_store.save(d)
    r = ruf("POST", "/api/rack-manager/compact/empty-plates", content=roh.encode(), headers=KOPF)
    assert 400 <= r.status_code < 500, r.status_code


def test_fehlerfoto_bei_vollem_speicher_hinterlaesst_nichts_halbes(anlage, monkeypatch, tmp_path):
    """Speicher voll mitten im Schreiben: keine halbe Bilddatei, und alte Fotos über der Grenze fallen weg."""
    ordner = tmp_path / "bilder"
    ordner.mkdir()
    for i in range(5):
        (ordner / f"err_1_20260101_00000{i}.jpg").write_bytes(JPEG)
    monkeypatch.setattr(printer, "SNAP_DIR", ordner)
    monkeypatch.setattr(printer, "ERROR_PHOTOS_MAX", 3)
    monkeypatch.setattr(printer, "_get_webcam_url", lambda *a: "http://127.0.0.1:1/bild")

    async def holen(url, client=None):
        return JPEG * 1000
    monkeypatch.setattr(printer, "_fetch_webcam_jpeg", holen)

    def halb(self, data):
        with open(self, "wb") as f:
            f.write(data[:500])
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(type(ordner), "write_bytes", halb)
    name = asyncio.run(printer.capture_snapshot(1, prefix="err"))
    da = sorted(os.listdir(ordner))
    assert name is None and not [n for n in da if not n.startswith("err_1_20260101")], da
