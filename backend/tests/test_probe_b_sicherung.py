"""Belastungsprobe B: tägliche Sicherung, Zurückholen, Morgenbericht. Rot heißt: Befund."""
import asyncio
import os
from datetime import timedelta

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af, control  # noqa: E402
from app.services import nightly, rack_store, storage  # noqa: E402
from farm_simulator import api, bis, ende, farm, fertig, jobs, start  # noqa: E402,F401
from test_abnahme_gemischt import KOMPAKT, MAG, bau, geometrie  # noqa: E402
from test_abnahme_nachts import TAG, anlage, dateien, namen, push, ruf, sichern, stand, tick, zurueck  # noqa: E402,F401


def test_abgelehntes_zurueckholen_loescht_keine_sicherung(anlage):
    """Fünf Stände „vor dem Zurückholen" liegen da. Der älteste wird gewählt und wegen eines belegten
    Fachs abgelehnt (409). Es wurde nichts eingespielt, also darf auch nichts weg sein."""
    stand(failed_retries=1)
    for i in range(nightly.KEEP[nightly.BEFORE]):
        name = nightly.write_backup(TAG + timedelta(seconds=i), nightly.BEFORE)
        os.utime(os.path.join(nightly.BACKUP_DIR, name), (1_700_000_000 + i, 1_700_000_000 + i))
    gewaehlt = min(namen())
    d = rack_store.default_data(2, 8)
    d["slots"]["1-8"]["status"] = "done"            # inzwischen 8 Fächer, das achte belegt
    rack_store.save(d)
    r = zurueck(gewaehlt)
    assert r.status_code == 409, r.text
    assert gewaehlt in namen(), f"abgelehnt, und die gewählte Sicherung ist gelöscht: {namen()}"


def test_wiederholtes_abgelehntes_zurueckholen_verdraengt_alle_guten_staende(anlage):
    stand(failed_retries=1)
    gut = []
    for i in range(nightly.KEEP[nightly.BEFORE]):
        gut.append(nightly.write_backup(TAG + timedelta(seconds=i), nightly.BEFORE))
        os.utime(os.path.join(nightly.BACKUP_DIR, gut[-1]), (1_700_000_000 + i, 1_700_000_000 + i))
    d = rack_store.default_data(2, 8)
    d["slots"]["1-8"]["status"] = "done"
    rack_store.save(d)
    codes = []
    for i, name in enumerate(gut):
        af_now = TAG + timedelta(hours=1, seconds=i)
        nightly_now = af._now_in_tz
        af._now_in_tz = lambda tz, t=af_now: t
        try:
            codes.append(zurueck(name).status_code)
        finally:
            af._now_in_tz = nightly_now
    assert [n for n in gut if n in namen()] == gut, (codes, namen())


def test_kaputte_einstellung_loescht_keine_aufbewahrten_sicherungen(push):
    """60 Tage aufheben; dann wird nightly.json unlesbar. Die nächste Sicherung rechnet mit der
    Vorgabe 14 und löscht 46 Stände."""
    nightly.save_settings({"backup_keep": 60})
    for i in range(60):
        tick(TAG + timedelta(days=i))
    assert len(namen()) == 60
    with open(nightly.SETTINGS_PATH, "w") as f:
        f.write('{"backup_keep": 6')
    tick(TAG + timedelta(days=60))
    assert len(namen()) >= 60, f"nur noch {len(namen())} Sicherungen übrig"


@pytest.mark.parametrize("weg", ["GET /backup", "GET /nightly/backups/<name>"])
def test_backup_mit_nan_aus_altem_stand_laesst_sich_herunterladen(anlage, weg):
    """Ältere Stände konnten NaN als Höhe speichern; die Regalseite kommt damit zurecht."""
    d = rack_store.load()
    d["slots"]["1-2"].update(status="done", object_height_mm=float("nan"))
    rack_store.save(d)
    assert ruf("GET", "/api/rack-manager/").status_code == 200
    alt = sichern()
    r = ruf("GET", "/api/system/backup" if weg == "GET /backup" else f"/api/system/nightly/backups/{alt}")
    assert r.status_code == 200, (r.status_code, r.text[:200])


def leeres_backup(rack, **kw):
    return {"schema": "printloom-backup/3", "exported_at": "2026-12-01T10:00:00", "rack_slots": rack, **kw}


def test_zurueckholen_mit_mehr_regalen_erfindet_keine_platten(anlage):
    """Jetzt ein Regal, in der Sicherung drei. Wie viele Platten in den neuen Magazinen liegen, weiß
    niemand: 0 (so macht es das Einspielen auf einer frischen Anlage auch)."""
    jetzt = rack_store.default_data(1, 6)
    jetzt["magazine_counts"] = [0]
    rack_store.save(jetzt)
    r = ruf("POST", "/api/system/backup/restore", json=leeres_backup(rack_store.default_data(3, 6)))
    assert r.status_code == 200, r.text
    assert rack_store.load()["magazine_counts"] == [0, 0, 0], rack_store.load()["magazine_counts"]


def test_farm_greift_nach_dem_zurueckholen_nicht_ins_leere(anlage):
    """Die Folge, mit der echten Farm: Kein Magazin enthält eine Platte, und niemand hat eine eingetragen."""
    jetzt = rack_store.default_data(1, 6)
    jetzt["magazine_counts"] = [0]
    rack_store.save(jetzt)
    storage.write_json(control.GEOMETRY_PATH, geometrie(jetzt))
    drei = rack_store.default_data(3, 6)
    r = ruf("POST", "/api/system/backup/restore", json=leeres_backup(drei, geometry=geometrie(drei)))
    assert r.status_code == 200, r.text
    anlage.magazin = {1: 0, 2: 0, 3: 0}

    async def lauf():
        async with api() as c:
            jobs(1)
            assert (await start(c)).status_code == 200
            assert await bis(lambda: fertig() or af._farm["paused"] or anlage.verstoesse, 10)
            await ende(c)
    asyncio.run(lauf())
    assert anlage.verstoesse == [], anlage.verstoesse


def test_zurueckholen_mit_magazin_erfindet_keine_platten(anlage):
    """Jetzt ohne Magazin (alle Fächer lagern), in der Sicherung mit."""
    jetzt = rack_store.default_data(2, 6)
    rack_store.apply_config(jetzt, {"magazine_slot": 0})
    rack_store.save(jetzt)
    assert rack_store.load() and ruf("GET", "/api/rack-manager/").json()["magazine_count"] == 0
    r = ruf("POST", "/api/system/backup/restore", json=leeres_backup(rack_store.default_data(2, 6)))
    assert r.status_code == 200, r.text
    assert ruf("GET", "/api/rack-manager/").json()["magazine_count"] == 0, rack_store.load()["magazine_counts"]


def test_abbruch_zwischen_regal_und_geometrie(anlage, monkeypatch):
    """Zurückholen einer gemischten Anlage; beim Schreiben der Geometrie ist der Datenträger voll.
    rack_setup.rebuild verspricht „beide Dateien oder keine“, sonst fährt der Arm anders als geplant."""
    d = bau([(MAG, "both"), (KOMPAKT, "both")], magazin=[2, 0])
    rack_store.save(d)
    storage.write_json(control.GEOMETRY_PATH, geometrie(d))
    alt = sichern()
    jetzt = rack_store.default_data(2, 6)
    rack_store.save(jetzt)
    storage.write_json(control.GEOMETRY_PATH, geometrie(jetzt))
    echt = storage.write_json

    def voll(path, data):
        if path == control.GEOMETRY_PATH:
            raise OSError(28, "No space left on device")
        return echt(path, data)
    monkeypatch.setattr(storage, "write_json", voll)
    r = zurueck(alt)
    assert r.status_code >= 400
    geo = storage.read_json(control.GEOMETRY_PATH, {})
    gemischt = bool(rack_store.load().get("rack_overrides"))
    neue_geo = geo["rack_geo"]["2"]["slot_gap"] == -14
    assert gemischt == neue_geo, "Regal-Datei aus der Sicherung, Geometrie von vorher"


def test_magazin_einschalten_im_setup_erfindet_keine_platten(anlage):
    """Dasselbe über Setup → Regal (PUT /config ohne Bestand): Bisher zählte niemand einen Stapel."""
    jetzt = rack_store.default_data(2, 6)
    rack_store.apply_config(jetzt, {"magazine_slot": 0})
    rack_store.save(jetzt)
    r = ruf("PUT", "/api/rack-manager/config", json={"num_racks": 2, "slots_per_rack": 6, "slot_height_mm": 50,
                                                     "magazine_slot": 7})
    assert r.status_code == 200, r.text
    assert ruf("GET", "/api/rack-manager/").json()["magazine_count"] == 0, rack_store.load()["magazine_counts"]


@pytest.mark.parametrize("teil", ['"devices": 5', '"device_settings": "x"', '"device_settings": [1]'])
def test_falscher_geraete_abschnitt_wird_abgelehnt(anlage, teil):
    r = ruf("POST", "/api/system/backup/restore", content=('{"schema": "printloom-backup/3", %s}' % teil).encode(),
            headers={"content-type": "application/json"})
    assert 400 <= r.status_code < 500, (r.status_code, r.text[:200])


@pytest.mark.parametrize("abschnitt", [{"storage": 5}, {"racks": "x"}, {"printer": 5}])
def test_unbrauchbare_geometrie_im_backup_wird_abgelehnt(anlage, abschnitt):
    r = ruf("POST", "/api/system/backup/restore", json={"schema": "printloom-backup/3", "geometry": abschnitt})
    assert 400 <= r.status_code < 500, (r.status_code, r.text[:200])


def test_unbrauchbarer_zaehler_im_backup_wird_abgelehnt(anlage):
    """Ohne Prüfung geschrieben, danach antwortet die Wartungsseite 503 und zählt nichts mehr."""
    r = ruf("POST", "/api/system/backup/restore", json={"schema": "printloom-backup/3", "maintenance": {"moves": "x"}})
    danach = ruf("GET", "/api/system/maintenance").status_code
    assert danach == 200, (r.status_code, r.json(), danach)
