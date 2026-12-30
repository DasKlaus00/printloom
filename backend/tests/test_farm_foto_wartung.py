"""Foto bei jedem Fehler, Wartungszähler in der Farm, Endpunkte für Sicherung und Wartung."""
import asyncio

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af, printer, system  # noqa: E402
from app.services import farm_settings, maintenance, nightly, rack_store, storage  # noqa: E402
from farm_simulator import api, bis, ende, farm, fertig, jobs, regal, start  # noqa: E402,F401


@pytest.fixture(autouse=True)
def dateien(monkeypatch, tmp_path):
    monkeypatch.setattr(maintenance, "PATH", str(tmp_path / "maintenance.json"))
    monkeypatch.setattr(nightly, "SETTINGS_PATH", str(tmp_path / "nightly.json"))
    monkeypatch.setattr(nightly, "BACKUP_DIR", str(tmp_path / "auto"))
    monkeypatch.setitem(af._farm, "_error_photos", {})
    monkeypatch.setitem(af._farm, "error_photo", None)


def kamera(monkeypatch, lage):
    async def bild(device_id, prefix="snap"):
        if prefix == "err":
            lage.append(device_id)
            if lage[0] == "haengt":
                await asyncio.Event().wait()
            return f"err_{device_id}_20261230_03000{len(lage)}.jpg"
    monkeypatch.setattr(af, "capture_snapshot", bild)


def _strategie(name):
    storage.write_json(af.SETTINGS_PATH, {**farm_settings.DEFAULTS, "use_ams": False, "poll_interval": 1,
                                          "conn_alarm": False, "failed_retries": 0,
                                          "error_strategy": {"print_failed": name}})


def _scheitert(w):
    w.status_hook = lambda d: {"gcode_state": "FAILED", "mc_percent": 40, "layer_num": 3} \
        if d["state"] in ("PREPARE", "RUNNING") and d["polls"] >= 0 and d.update(polls=d["polls"] + 1) is None \
        and d["polls"] > 2 else None


def test_fehldruck_bekommt_ein_foto_in_karte_und_historie(farm, monkeypatch):
    fotos = []
    kamera(monkeypatch, fotos)

    async def lauf():
        async with api() as c:
            regal(farm)
            jobs(1)
            _strategie("pause")
            _scheitert(farm)
            assert (await start(c)).status_code == 200
            assert await bis(lambda: af._farm.get("error_photo"))
            assert af._farm["error_class"] == "print_failed"
            stand = (await c.get("/api/autofarm/status")).json()
            assert stand["error_photo"] == "err_1_20261230_030001.jpg"
            await ende(c)
    asyncio.run(lauf())
    assert fotos == [1]                      # je Druck eines


def test_haengende_kamera_haelt_die_farm_nicht_auf(farm, monkeypatch):
    lage = ["haengt"]
    kamera(monkeypatch, lage)

    async def lauf():
        async with api() as c:
            regal(farm)
            jobs(1)
            _strategie("skip")
            _scheitert(farm)
            await start(c)
            assert await bis(lambda: af._farm["jobs"][0]["status"] == "error")
            await ende(c)
    asyncio.run(lauf())


def test_spaetes_foto_wird_in_der_historie_nachgetragen(monkeypatch, tmp_path):
    monkeypatch.setattr(af, "COMPLETED_PATH", str(tmp_path / "done.json"))
    monkeypatch.setitem(af._farm, "bambu_id", 1)
    monkeypatch.setitem(af._farm, "current_job_id", 7)
    kamera(monkeypatch, [])

    async def lauf():
        af._photo_of_error()
        af._record_completed({"id": 7, "fileName": "a.3mf"}, "error", None, None, 30)
        assert storage.read_json(af.COMPLETED_PATH, [])[0]["photo"] is None
        await asyncio.gather(*af._side_tasks)
    asyncio.run(lauf())
    assert storage.read_json(af.COMPLETED_PATH, [])[0]["photo"].startswith("err_1_")
    assert maintenance.view()["hours"] == 0.5


def test_fehlerfotos_sind_begrenzt_und_abrufbar(monkeypatch, tmp_path):
    monkeypatch.setattr(printer, "SNAP_DIR", tmp_path)
    monkeypatch.setattr(printer, "ERROR_PHOTOS_MAX", 2)
    for i in range(4):
        (tmp_path / f"err_1_20261230_03000{i}.jpg").write_bytes(b"x")
    (tmp_path / "snap_1_20261230_030000.jpg").write_bytes(b"x")
    printer._prune_error_photos()
    assert len(list(tmp_path.glob("err_*"))) == 2 and len(list(tmp_path.glob("snap_*"))) == 1
    assert printer._SNAP_NAME.fullmatch("err_1_20261230_030000.jpg")


def test_ein_druck_sind_vier_plattenfahrten_und_faellig_wird_gemeldet(farm):
    maintenance.save_items([{"id": 1, "name": "Arm schmieren", "unit": "moves", "every": 4}])

    async def lauf():
        async with api() as c:
            regal(farm)
            jobs(2)
            await start(c)
            assert await bis(fertig)
            await ende(c)
    asyncio.run(lauf())
    # Danach holt die Farm keine Platte mehr: Zwei Drucke sind genau acht Fahrten.
    assert maintenance.view()["moves"] == 8
    assert sum("Arm schmieren" in p for p in farm.push) == 1


def ruf(method, path, **kw):
    async def eins():
        async with api() as c:
            return await c.request(method, "/api/system" + path, **kw)
    return asyncio.run(eins())


def test_zurueckholen_sichert_erst_den_jetzigen_stand(farm, monkeypatch):
    regal(farm)
    storage.write_json(farm_settings.PATH, {**farm_settings.DEFAULTS, "failed_retries": 1})
    r = ruf("POST", "/nightly/backup")
    assert r.status_code == 200, r.text
    alt = r.json()["backups"][0]["name"]
    storage.write_json(farm_settings.PATH, {**farm_settings.DEFAULTS, "failed_retries": 3})
    maintenance.count(moves=5)
    belegt = rack_store.load()
    belegt["slots"]["1-1"]["status"] = "done"
    rack_store.save(belegt)

    r = ruf("POST", f"/nightly/backups/{alt}/restore")
    assert r.status_code == 200, r.text
    assert storage.read_json(farm_settings.PATH, {})["failed_retries"] == 1
    assert nightly.read_backup(r.json()["before"])["settings"]["failed_retries"] == 3
    assert rack_store.load()["slots"]["1-1"]["status"] == "done"      # Belegung bleibt
    assert maintenance.view()["moves"] == 5                           # Zähler läuft nie zurück


def test_zurueckholen_nur_bei_stillstand(farm, monkeypatch):
    regal(farm)
    name = ruf("POST", "/nightly/backup").json()["backups"][0]["name"]
    monkeypatch.setitem(af._farm, "running", True)
    assert ruf("POST", f"/nightly/backups/{name}/restore").status_code == 409
    assert len(nightly.backups()) == 1


def test_unlesbare_oder_fehlende_sicherung(farm):
    assert ruf("GET", "/nightly/backups/printloom-2020-01-01.json").status_code == 404
    assert ruf("POST", "/nightly/backups/..%2Frack.json/restore").status_code in (404, 405)
    regal(farm)
    name = ruf("POST", "/nightly/backup").json()["backups"][0]["name"]
    with open(f"{nightly.BACKUP_DIR}/{name}", "w") as f:
        f.write("{kaputt")
    assert ruf("POST", f"/nightly/backups/{name}/restore").status_code == 409


def test_einstellungen_und_wartung_ueber_die_schnittstelle(farm):
    assert ruf("PUT", "/nightly", json={"backup_time": "25:00"}).status_code == 400
    assert ruf("PUT", "/nightly", json={"report_enabled": True}).json()["settings"]["report_enabled"] is True
    assert ruf("GET", "/maintenance").json()["due"] == 0
    r = ruf("PUT", "/maintenance", json={"items": [{"name": "Riemen", "unit": "hours", "every": 100}]})
    assert r.status_code == 200
    nr = r.json()["items"][0]["id"]
    assert ruf("PUT", "/maintenance", json={"items": [{"name": "", "unit": "hours"}]}).status_code == 400
    assert ruf("POST", f"/maintenance/{nr}/done").json()["items"][0]["done_at"]
    assert ruf("POST", "/maintenance/99/done").status_code == 404


def test_zweiter_fehler_im_selben_druck_bekommt_ein_eigenes_bild(monkeypatch):
    """Nach dem Fortsetzen zeigt die Meldung ein neues Bild; beim Druck bleibt das erste."""
    fotos = []
    kamera(monkeypatch, fotos)
    for k, v in {"bambu_id": 1, "current_job_id": 7, "error": "Pause", "_card_photo": False}.items():
        monkeypatch.setitem(af._farm, k, v)

    async def lauf():
        af._photo_of_error()
        af._photo_of_error()
        await asyncio.gather(*af._side_tasks)
        erstes = af._farm["error_photo"]
        af._photo_of_error()                         # derselbe Fehler: kein zweites
        assert len(fotos) == 1 and erstes
        af._clear_error()
        af._photo_of_error()                         # ohne Fehler keines
        assert len(fotos) == 1
        af._farm["error"] = "Druck fehlgeschlagen"
        af._photo_of_error()
        await asyncio.gather(*af._side_tasks)
        assert len(fotos) == 2 and af._farm["error_photo"] != erstes
        assert af._farm["_error_photos"][7] == erstes
    asyncio.run(lauf())
