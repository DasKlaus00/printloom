"""Unabhängige Abnahme: Sicherung bei Nacht, Zurückholen, Wartungszähler, Fehlerfoto."""
import asyncio
import errno
import json
import os
import threading
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
import pytest

pytest.importorskip("fastapi")

from app.main import app  # noqa: E402
from app.models.models import Device  # noqa: E402
from app.routers import autofarm as af, filaments, printer, project, system  # noqa: E402
from app.services import (ams_match, device_settings, farm_settings, maintenance, nightly,  # noqa: E402
                          rack_store, storage)
from farm_simulator import api, bis, ende, farm, jobs, regal, start  # noqa: E402,F401

ECHTES_FOTO = printer.capture_snapshot
JPEG = b"\xff\xd8\xff\xe0abc\xff\xd9"
TAG = datetime(2026, 12, 30, 3, 1)


@pytest.fixture(autouse=True)
def dateien(monkeypatch, tmp_path):
    for mod, name, datei in ((maintenance, "PATH", "maintenance.json"), (nightly, "SETTINGS_PATH", "n.json"),
                             (nightly, "STATE_PATH", "ns.json"), (nightly, "BACKUP_DIR", "auto"),
                             (filaments, "CUSTOM_PATH", "fil.json"), (project, "PROJECT_PATH", "proj.json"),
                             (ams_match, "FILE_AMSMAP_PATH", "amsmap.json")):
        monkeypatch.setattr(mod, name, str(tmp_path / datei))
    monkeypatch.setattr(nightly, "_failed_on", "")
    monkeypatch.setitem(af._farm, "_error_photos", {})
    monkeypatch.setitem(af._farm, "error_photo", None)


@pytest.fixture
def anlage(farm, monkeypatch):
    monkeypatch.setattr(system, "SessionLocal", farm.Session)
    monkeypatch.setattr(printer, "SessionLocal", farm.Session)
    regal(farm)
    return farm


@pytest.fixture
def push(monkeypatch):
    texte = []

    async def notify(text):
        texte.append(text)
    monkeypatch.setattr(af, "_notify", notify)
    return texte


def ruf(method, path, **kw):
    async def eins():
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as c:
            return await c.request(method, path, **kw)
    return asyncio.run(eins())


def tick(now):
    asyncio.run(nightly.tick(now, now.replace(tzinfo=timezone.utc)))


def namen():
    return sorted(b["name"] for b in nightly.backups())


def stand(**kw):
    storage.write_json(farm_settings.PATH, {**farm_settings.DEFAULTS, **kw})


# ── 1: genau einmal am Tag ───────────────────────────────────────────────────

@pytest.mark.parametrize("zeit", ["02:30", "03:00"])
@pytest.mark.parametrize("tag", [datetime(2026, 3, 29), datetime(2026, 10, 25)])
def test_zeitumstellung_genau_eine_sicherung(monkeypatch, push, tag, zeit):
    nightly.save_settings({"backup_time": zeit})
    tick(tag - timedelta(hours=1))                   # gestern Abend gesichert
    assert namen() == [f"printloom-{tag - timedelta(days=1):%Y-%m-%d}.json"]
    geschrieben = []
    monkeypatch.setattr(system, "_build_backup", lambda *a: geschrieben.append(1) or {"schema": "x"})
    utc = (tag - timedelta(hours=2)).replace(tzinfo=timezone.utc)
    for m in range(0, 8 * 60, 5):
        lokal = (utc + timedelta(minutes=m)).astimezone(ZoneInfo("Europe/Berlin")).replace(tzinfo=None)
        if lokal.date() == tag.date():
            tick(lokal)
    assert len(geschrieben) == 1


def test_uhrzeit_am_selben_tag_geaendert_und_uhr_zurueck(push):
    tick(TAG)
    nightly.save_settings({"backup_time": "12:00"})
    tick(TAG.replace(hour=12, minute=1))
    tick(TAG.replace(hour=1))                       # Uhr springt am selben Tag zurück
    assert namen() == ["printloom-2026-12-30.json"]


def test_nach_falsch_vorgehender_uhr_bleibt_die_neue_sicherung_erhalten(push):
    """Die Uhr stand in der Zukunft und wurde berichtigt: Die neue Sicherung darf nicht sofort fallen."""
    nightly.save_settings({"backup_keep": 2})
    tick(datetime(2031, 1, 1, 4))
    tick(datetime(2031, 1, 2, 4))
    tick(TAG)
    assert "printloom-2026-12-30.json" in namen(), f"gleich wieder gelöscht: {namen()}"


# ── 2: Datenträger voll, nicht beschreibbar, unlesbare Datei ─────────────────

@pytest.mark.parametrize("stelle", ["fsync", "replace"])
def test_voller_datentraeger_keine_halbe_sicherung_eine_meldung(monkeypatch, push, stelle):
    tick(TAG)
    alt = open(os.path.join(nightly.BACKUP_DIR, namen()[0]), "rb").read()

    def voll(*a, **k):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(storage.os, stelle, voll)
    morgen = TAG + timedelta(days=1)
    for i in range(3):
        tick(morgen + timedelta(minutes=i))
    assert os.listdir(nightly.BACKUP_DIR) == ["printloom-2026-12-30.json"]     # auch keine .tmp
    assert open(os.path.join(nightly.BACKUP_DIR, namen()[0]), "rb").read() == alt
    assert len(push) == 1 and "No space" in push[0]


def test_ordner_nicht_beschreibbar_meldet_einmal(push):
    open(nightly.BACKUP_DIR, "w").close()           # an der Stelle des Ordners liegt eine Datei
    tick(TAG)
    tick(TAG + timedelta(minutes=1))
    assert len(push) == 1


def test_unlesbare_datendatei_echte_sicherung(anlage):
    stand()
    tick(TAG)
    with open(rack_store.SLOTS_PATH, "w") as f:
        f.write('{"slots": {')
    tick(TAG + timedelta(days=1))
    tick(TAG + timedelta(days=1, minutes=1))
    assert namen() == ["printloom-2026-12-30.json"]
    assert len(anlage.push) == 1 and "rack_slots" in anlage.push[0]


# ── 3: Aufbewahrung ──────────────────────────────────────────────────────────

def test_aufbewahrung_fasst_nur_eigene_dateien_an(push):
    nightly.save_settings({"backup_keep": 2})
    os.makedirs(nightly.BACKUP_DIR)
    fremde = ["printloom-2000-01-01.json.bak", "printloom-2000-01-01 (1).json", "Printloom-2000-01-01.JSON",
              "printloom-backup.json", "urlaub.jpg"]
    for n in fremde:
        open(os.path.join(nightly.BACKUP_DIR, n), "w").close()
    for i in range(4):
        tick(TAG + timedelta(days=i))
    for i in range(9):
        nightly.write_backup(TAG + timedelta(days=3, seconds=i), nightly.BEFORE)
    da = os.listdir(nightly.BACKUP_DIR)
    assert set(fremde) <= set(da)
    assert [n for n in namen() if "vor" not in n] == ["printloom-2027-01-01.json", "printloom-2027-01-02.json"]
    assert len([n for n in namen() if "vor" in n]) == nightly.KEEP[nightly.BEFORE]


# ── 4: Zurückholen ───────────────────────────────────────────────────────────

def sichern():
    r = ruf("POST", "/api/system/nightly/backup")
    assert r.status_code == 200, r.text
    return r.json()["backups"][0]["name"]


def zurueck(name):
    return ruf("POST", f"/api/system/nightly/backups/{name}/restore")


def test_zurueck_und_wieder_vor_warteschlange_und_regal_bleiben(anlage):
    stand(failed_retries=1)
    alt = sichern()
    stand(failed_retries=3)
    jobs(2)
    vorher_jobs = json.dumps(af._farm["jobs"], sort_keys=True, default=str)
    with rack_store.edit() as d:
        d["magazine_counts"] = [1, 2]
        d["slots"]["1-2"]["status"] = "done"
    r = zurueck(alt)
    assert r.status_code == 200, r.text
    assert storage.read_json(farm_settings.PATH, {})["failed_retries"] == 1
    assert zurueck(r.json()["before"]).status_code == 200
    assert storage.read_json(farm_settings.PATH, {})["failed_retries"] == 3
    assert json.dumps(af._farm["jobs"], sort_keys=True, default=str) == vorher_jobs
    d = rack_store.load()
    assert d["magazine_counts"] == [1, 2] and d["slots"]["1-2"]["status"] == "done"


def test_leere_liste_in_der_sicherung_wird_auch_zurueckgeholt(anlage):
    """Stand danach = Sicherung: In der Sicherung gab es kein eigenes Filament."""
    storage.write_json(filaments.CUSTOM_PATH, [])
    alt = sichern()
    storage.write_json(filaments.CUSTOM_PATH, [{"id": "f1", "material": "PLA", "color": "FF0000"}])
    assert zurueck(alt).status_code == 200
    assert storage.read_json(filaments.CUSTOM_PATH, None) == []


def test_damals_noch_nie_gespeichert_heisst_vorgabe(anlage):
    """Wer heute erstmals etwas verstellt und gestern zurückholt, bekommt die Vorgaben wieder."""
    if os.path.exists(farm_settings.PATH):
        os.remove(farm_settings.PATH)
    alt = sichern()
    stand(failed_retries=7)
    assert zurueck(alt).status_code == 200
    assert storage.read_json(farm_settings.PATH, {}) == farm_settings.DEFAULTS


@pytest.mark.parametrize("lage", ["running", "paused", "startet"])
def test_waehrend_farm_oder_start_409_und_nichts_geaendert(anlage, monkeypatch, lage):
    stand(failed_retries=1)
    alt = sichern()
    stand(failed_retries=3)
    if lage == "startet":
        monkeypatch.setattr(af, "_start_pending", True)
    else:
        monkeypatch.setitem(af._farm, "running", True)
        monkeypatch.setitem(af._farm, "paused", lage == "paused")
    r = zurueck(alt)
    assert r.status_code == 409, r.text
    assert storage.read_json(farm_settings.PATH, {})["failed_retries"] == 3
    assert namen() == [alt]


@pytest.mark.parametrize("inhalt", [b"", b'{"schema": "printloom-backup/3", "settings": {', b"[]", b"null",
                                    b"\xff\xfe\x00", b'{"a": 1}',
                                    b'{"schema": "printloom-backup/3", "settings": {"failed_retries": 1}, '
                                    b'"rack_slots": []}', b'{"schema": "printloom-backup/3", "settings": {"failed_retries": 1}, "rack_slots": [1]}'])
def test_kaputte_sicherung_aendert_nichts(anlage, inhalt):
    stand(failed_retries=3)
    alt = sichern()
    with open(os.path.join(nightly.BACKUP_DIR, alt), "wb") as f:
        f.write(inhalt)
    r = zurueck(alt)
    assert 400 <= r.status_code < 500, (r.status_code, r.text)
    assert storage.read_json(farm_settings.PATH, {})["failed_retries"] == 3


def test_abgelehntes_regal_laesst_alles_wie_es_war(anlage):
    """Die Sicherung kennt 6 Fächer je Regal, inzwischen sind es 8 und das achte ist belegt."""
    stand(failed_retries=1)
    alt = sichern()
    stand(failed_retries=3)
    d = rack_store.default_data(2, 8)
    d["slot_height_mm"] = 50
    d["slots"]["1-8"]["status"] = "done"
    rack_store.save(d)
    r = zurueck(alt)
    assert r.status_code == 409, r.text
    assert storage.read_json(farm_settings.PATH, {})["failed_retries"] == 3, "halb eingespielt trotz 409"


# ── 5: Namen in der URL ──────────────────────────────────────────────────────

BOESE = ["..%2Frack_slots.json", "%2e%2e%2f%2e%2e%2fprintloom.db", "..%5Crack_slots.json", "%252e%252e%252f",
         "C:%5CWindows%5Cwin.ini", "%2Fetc%2Fpasswd", "%5C%5Cserver%5Cx", "CON", "NUL",
         "printloom-2026-12-30.json%00", "printloom-2026-12-30.json%00.jpg", "printloom-2026-12-30.json::$DATA",
         "snap_1_20261230_030000.jpg%00", "snap_1_20261230_030000.jpg.", "%0A", "a" * 300]


@pytest.mark.parametrize("basis", ["/api/system/nightly/backups/", "/api/printer/snapshots/"])
def test_kein_name_fuehrt_aus_dem_ordner(anlage, basis):
    sichern()
    for n in BOESE:
        r = ruf("GET", basis + n)
        ok = r.status_code in (404, 405) or (r.status_code == 200 and "text/html" in r.headers["content-type"])
        assert ok, (n, r.status_code, r.text[:200])
    for n in BOESE[:9]:
        assert ruf("POST", f"/api/system/nightly/backups/{n}/restore").status_code in (404, 405), n


# ── 6: Zugangsdaten ──────────────────────────────────────────────────────────

GEHEIM = ["GEHEIMCODE99", "pwGEHEIM", "tokGEHEIM"]


def test_keine_zugangsdaten_in_sicherung_oder_meldung(anlage):
    db = anlage.Session()
    db.get(Device, 1).access_code = GEHEIM[0]
    device_settings.put(db, 1, {"webcam_url": f"http://nutzer:{GEHEIM[1]}@127.0.0.1/snap",
                                 "api_key": GEHEIM[2]})
    db.commit()
    db.close()
    alt = sichern()
    text = open(os.path.join(nightly.BACKUP_DIR, alt), encoding="utf-8").read()
    assert not [g for g in GEHEIM if g in text]
    assert zurueck(alt).status_code == 200
    db = anlage.Session()
    assert db.get(Device, 1).access_code == GEHEIM[0]                  # Zurückholen nimmt nichts weg
    assert GEHEIM[2] == device_settings.get(db, 1).get("api_key")
    db.close()
    with open(rack_store.SLOTS_PATH, "w") as f:
        f.write("{" + GEHEIM[0])
    tick(TAG + timedelta(days=400))
    assert not [g for g in GEHEIM for p in anlage.push if g in p]


# ── 7: Wartung ───────────────────────────────────────────────────────────────

def test_grenze_genau_auf_und_ueber_dem_abstand():
    maintenance.save_items([{"name": "A", "unit": "moves", "every": 4},
                            {"name": "B", "unit": "hours", "every": 1}])
    assert maintenance.count(moves=3, hours=0.9) == []
    assert [i["name"] for i in maintenance.count(moves=1, hours=0.1)] == ["A", "B"]
    assert maintenance.count(moves=1, hours=0.1) == []
    assert [i["left"] for i in maintenance.view()["items"]] == [-1.0, -0.1]


def test_gleichzeitig_zaehlen_und_quittieren_verliert_nichts():
    maintenance.save_items([{"name": "A", "unit": "moves", "every": 4}])
    nr = maintenance.view()["items"][0]["id"]

    def zaehlen():
        for _ in range(15):
            maintenance.count(moves=1, hours=0.1)
            maintenance.done(nr)
            maintenance.view()
    t = [threading.Thread(target=zaehlen) for _ in range(5)]
    [x.start() for x in t]
    [x.join() for x in t]
    v = maintenance.view()
    assert (v["moves"], v["hours"]) == (75, 7.5)


@pytest.mark.parametrize("inhalt", ['{"moves": 12', "[]", "null", ""])
def test_kaputte_zaehlerdatei_bleibt_und_wird_gemeldet(inhalt):
    with open(maintenance.PATH, "w") as f:
        f.write(inhalt)
    assert maintenance.count(moves=1) == []
    for m, p, kw in (("GET", "", {}), ("PUT", "", {"json": {"items": []}}), ("POST", "/1/done", {})):
        assert ruf(m, "/api/system/maintenance" + p, **kw).status_code == 503
    assert open(maintenance.PATH).read() == inhalt


def test_falscher_werttyp_wird_nicht_still_zu_null():
    """Gültiges JSON, aber der Zählerstand ist unbrauchbar: nicht mit 0 überschreiben."""
    with open(maintenance.PATH, "w") as f:
        json.dump({"moves": "5000", "hours": 800, "items": []}, f)
    maintenance.count(moves=1)
    assert storage.read_json(maintenance.PATH, {})["moves"] != 1, "5000 Fahrten still durch 1 ersetzt"
    # Unter Datenspeicher steht sie dann auch als kaputt, sonst ließe sie sich nicht zurücksetzen.
    assert system._file_state(maintenance.PATH, "maintenance")["broken"]


ITEM = '{"items": [{"name": "A", "unit": "moves", "every": %s}]}'


@pytest.mark.parametrize("body", [
    "", "null", "[]", '{"items": 5}', '{"items": [null]}', ITEM % "0", ITEM % "-1", ITEM % "1e400",
    ITEM % '"x"', ITEM % "1000001", '{"items": [{"name": "A", "unit": "km"}]}',
    json.dumps({"items": [{"name": "x" * 61, "unit": "moves"}]}),
    json.dumps({"items": [{"name": "a", "unit": "moves"}] * 21})])
def test_unsinn_gibt_4xx(body):
    r = ruf("PUT", "/api/system/maintenance", content=body, headers={"content-type": "application/json"})
    assert 400 <= r.status_code < 500, (r.status_code, r.text[:200])


@pytest.mark.parametrize("body", [ITEM % "NaN", '{"items": NaN}', ITEM % "Infinity",
                                  '{"items": [{"name": "\\ud800", "unit": "moves"}]}'])
def test_sonderwerte_geben_4xx_statt_500(body):
    r = ruf("PUT", "/api/system/maintenance", content=body, headers={"content-type": "application/json"})
    assert 400 <= r.status_code < 500, (r.status_code, r.text[:200])
    assert ruf("GET", "/api/system/maintenance").status_code == 200       # nichts vergiftet


@pytest.mark.parametrize("pfad", ["abc/done", "1.5/done", "99999999999999999999/done", "-1/done"])
def test_unsinnige_nummer(pfad):
    assert 400 <= ruf("POST", "/api/system/maintenance/" + pfad).status_code < 500


# ── 8: Fehlerfoto ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("art", ["haengt", "wirft", "langsam"])
def test_kamera_haelt_die_farm_nicht_auf_und_foto_beim_richtigen_auftrag(anlage, monkeypatch, tmp_path, art):
    async def holen(url, client=None):
        if art == "wirft":
            raise OSError("Kamera weg")
        if art == "haengt":
            await asyncio.Event().wait()
        await frei.wait()
        return JPEG
    monkeypatch.setattr(af, "capture_snapshot", ECHTES_FOTO)
    monkeypatch.setattr(printer, "_fetch_webcam_jpeg", holen)
    monkeypatch.setattr(printer, "_get_webcam_url", lambda *a: "http://127.0.0.1:1/bild")
    monkeypatch.setattr(printer, "SNAP_DIR", tmp_path / "bilder")
    storage.write_json(af.SETTINGS_PATH, {**farm_settings.DEFAULTS, "use_ams": False, "poll_interval": 1,
                                          "conn_alarm": False, "failed_retries": 0,
                                          "error_strategy": {"print_failed": "skip"}})

    def status(d):
        if d["state"] in ("PREPARE", "RUNNING") and len(anlage.starts) == 1:
            d["polls"] += 1
            if d["polls"] > 2:
                return {"gcode_state": "FAILED", "mc_percent": 40, "layer_num": 3}
    anlage.status_hook = status
    frei = None

    async def lauf():
        nonlocal frei
        frei = asyncio.Event()
        async with api() as c:
            jobs(1)
            assert (await start(c)).status_code == 200
            assert await bis(lambda: af._farm["jobs"][0]["status"] == "error", 4)
            frei.set()
            if art == "langsam":
                assert await bis(lambda: storage.read_json(af.COMPLETED_PATH, [{}])[0].get("photo"), 3)
            await ende(c)
            for t in list(af._side_tasks):
                t.cancel()
    asyncio.run(lauf())
    eintrag = storage.read_json(af.COMPLETED_PATH, [])[0]
    assert eintrag["jobId"] == 1 and eintrag["status"] != "done"
    assert bool(eintrag["photo"]) == (art == "langsam")


def test_spaetes_foto_findet_seinen_auftrag_auch_wenn_schon_ein_weiterer_verbucht_ist(monkeypatch, tmp_path):
    monkeypatch.setattr(af, "COMPLETED_PATH", str(tmp_path / "done.json"))
    monkeypatch.setitem(af._farm, "bambu_id", 1)
    monkeypatch.setitem(af._farm, "current_job_id", 7)

    async def lauf():
        frei = asyncio.Event()

        async def bild(device_id, prefix="snap"):
            await frei.wait()
            return "err_1_20261230_030000.jpg"
        monkeypatch.setattr(af, "capture_snapshot", bild)
        af._photo_of_error()
        af._record_completed({"id": 7, "fileName": "a.3mf"}, "error", None, None, 0)
        af._record_completed({"id": 8, "fileName": "b.3mf"}, "done", None, None, 0)
        frei.set()
        await asyncio.gather(*af._side_tasks)
    asyncio.run(lauf())
    nach_id = {i["jobId"]: i["photo"] for i in storage.read_json(af.COMPLETED_PATH, [])}
    assert nach_id == {8: None, 7: "err_1_20261230_030000.jpg"}
