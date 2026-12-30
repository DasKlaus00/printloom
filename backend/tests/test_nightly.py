"""Tägliche Sicherung und Morgenbericht."""
import asyncio
import os
from datetime import datetime, timedelta, timezone

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402

from app.routers import autofarm as af, system  # noqa: E402
from app.services import nightly, rack_store, storage  # noqa: E402

NACHT = datetime(2026, 12, 30, 3, 1)
UTC = datetime(2026, 12, 30, 6, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def ordner(monkeypatch, tmp_path):
    lage = {"push": [], "stand": {"schema": system.BACKUP_SCHEMA, "exported_at": "x", "settings": {"n": 1}}}
    monkeypatch.setattr(nightly, "SETTINGS_PATH", str(tmp_path / "nightly.json"))
    monkeypatch.setattr(nightly, "STATE_PATH", str(tmp_path / "nightly_state.json"))
    monkeypatch.setattr(nightly, "BACKUP_DIR", str(tmp_path / "auto"))
    monkeypatch.setattr(nightly, "_failed_on", "")
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    monkeypatch.setattr(af, "COMPLETED_PATH", str(tmp_path / "done.json"))

    def bauen(secrets, password):
        assert secrets is False                 # nie Zugangsdaten in der automatischen Sicherung
        if isinstance(lage["stand"], Exception):
            raise lage["stand"]
        return lage["stand"]

    async def notify(text):
        lage["push"].append(text)
    monkeypatch.setattr(system, "_build_backup", bauen)
    monkeypatch.setattr(af, "_notify", notify)
    for k, v in {"jobs": [], "running": False, "paused": False, "error": None}.items():
        monkeypatch.setitem(af._farm, k, v)
    return lage


def tick(now=NACHT):
    asyncio.run(nightly.tick(now, UTC))


def test_sichert_einmal_am_tag_und_holt_verpasstes_nach():
    tick(NACHT - timedelta(days=1))                  # gestern gesichert
    gestern = [b["name"] for b in nightly.backups()]
    tick(NACHT.replace(hour=2))
    assert [b["name"] for b in nightly.backups()] == gestern
    tick()
    tick()
    assert sorted(b["name"] for b in nightly.backups()) == [*gestern, "printloom-2026-12-30.json"]
    tick(datetime(2026, 12, 31, 18, 0))            # um 3 Uhr war Printloom aus
    assert len(nightly.backups()) == 3


def test_alte_sicherungen_gehen_fremde_dateien_bleiben():
    nightly.save_settings({"backup_keep": 3})
    os.makedirs(nightly.BACKUP_DIR)
    fremd = os.path.join(nightly.BACKUP_DIR, "wichtig.json")
    open(fremd, "w").close()
    for i in range(6):
        tick(NACHT + timedelta(days=i))
    assert sorted(b["date"] for b in nightly.backups()) == ["2027-01-02", "2027-01-03", "2027-01-04"]
    assert os.path.exists(fremd)


def test_gescheiterte_sicherung_laesst_den_letzten_stand_und_meldet_einmal(ordner):
    tick()
    ordner["stand"] = HTTPException(409, "Backup nicht erstellt — unlesbare Datei(en): rack_slots.json")
    morgen = NACHT + timedelta(days=1)
    tick(morgen)
    tick(morgen + timedelta(minutes=1))
    assert len(ordner["push"]) == 1 and "rack_slots.json" in ordner["push"][0]
    assert [b["date"] for b in nightly.backups()] == ["2026-12-30"]
    ordner["stand"] = {"schema": system.BACKUP_SCHEMA}
    tick(morgen + timedelta(minutes=2))
    assert len(nightly.backups()) == 2


def test_ausgeschaltet_sichert_nichts():
    nightly.save_settings({"backup_enabled": False})
    tick()
    assert nightly.backups() == []


@pytest.mark.parametrize("name", ["../rack.json", "wichtig.json", "printloom-2026-12-30.json/..", "", None,
                                  "printloom-2026-12-29.json"])
def test_nur_eigene_vorhandene_namen_sind_lesbar(name):
    tick()
    with pytest.raises(KeyError):
        nightly.read_backup(name)


@pytest.mark.parametrize("aenderung", [{"backup_time": "3:00"}, {"backup_time": "24:00"}, {"backup_keep": 0},
                                       {"backup_keep": True}, {"report_enabled": 1}, {"x": 1},
                                       {"report_time": None}])
def test_unsinnige_einstellung_wird_abgelehnt(aenderung):
    with pytest.raises(ValueError):
        nightly.save_settings({"backup_keep": 5, **aenderung})
    assert nightly.settings() == nightly.DEFAULTS


def test_kaputte_werte_in_der_datei_werden_zur_vorgabe():
    storage.write_json(nightly.SETTINGS_PATH, {"backup_time": 7, "backup_keep": 30})
    assert nightly.settings() == {**nightly.DEFAULTS, "backup_keep": 30}


# ── Morgenbericht ────────────────────────────────────────────────────────────

def _fertig(stunden_her, status="done", **kw):
    return {"fileName": "teil.3mf", "status": status, "duration_min": 95.0,
            "ended_at": (UTC - timedelta(hours=stunden_her)).isoformat(), **kw}


def test_bericht_nur_wenn_gewuenscht_und_einmal(ordner):
    nightly.save_settings({"backup_enabled": False})
    morgens = datetime(2026, 12, 30, 7, 0)
    tick(morgens)
    assert ordner["push"] == []                    # ab Werk aus
    nightly.save_settings({"report_enabled": True})
    tick(morgens - timedelta(minutes=1))
    tick(morgens + timedelta(hours=5))             # zu spät für einen Morgenbericht
    assert ordner["push"] == []
    tick(morgens + timedelta(hours=1))
    tick(morgens + timedelta(hours=1, minutes=1))
    assert len(ordner["push"]) == 1


def test_bericht_nennt_was_in_der_nacht_war():
    data = rack_store.default_data(1, 6)
    data["slots"]["1-1"]["status"] = data["slots"]["1-2"]["status"] = "done"
    data["magazine_counts"] = [3]
    items = [_fertig(1), _fertig(5), _fertig(2, "error", fileName="kaputt.3mf"), _fertig(30), "Müll"]
    text = nightly.report_text(items, UTC - timedelta(hours=24),
                               {"running": True, "jobs": [{"status": "pending"}]}, data)
    kopf, *rest = text.split("\n")
    assert kopf == "☀ Printloom — 2 Drucke fertig, 1 fehlgeschlagen"
    assert rest == ["Druckzeit der letzten 24 Stunden: 3 h 10 min", "Fehlgeschlagen: kaputt.3mf",
                    "Die Farm läuft, 1 Auftrag wartet", "Im Regal: 2 fertige Drucke, 3 leere Platten"]


def test_bericht_nennt_warum_die_farm_wartet():
    text = nightly.report_text([], UTC, {"running": True, "paused": True, "error": "Magazin leer", "jobs": []}, None)
    assert text == "☀ Printloom — Kein Druck fertig geworden\n⏸ Die Farm ist pausiert: Magazin leer"


def test_bericht_geht_auch_mit_unlesbarem_regal(ordner):
    with open(rack_store.SLOTS_PATH, "w") as f:
        f.write("{kaputt")
    asyncio.run(nightly.send_report(UTC))
    assert "Im Regal" not in ordner["push"][0]


def test_spaete_uhrzeit_wird_am_naechsten_morgen_nachgeholt():
    """22:00 eingestellt, der Rechner ist abends immer aus."""
    nightly.save_settings({"backup_time": "22:00"})
    tick(NACHT.replace(hour=8))
    tick(NACHT.replace(hour=8, minute=1))
    gestern = f"{NACHT - timedelta(days=1):%Y-%m-%d}"
    assert [b["date"] for b in nightly.backups()] == [gestern]
    tick(NACHT.replace(hour=22, minute=1))           # die von heute Abend entfällt deshalb nicht
    assert sorted(b["date"] for b in nightly.backups()) == [gestern, f"{NACHT:%Y-%m-%d}"]


def test_von_hand_ersetzt_die_sicherung_der_nacht_nicht():
    tick(NACHT)
    nachts = nightly.backups()[0]["name"]
    for i in range(12):
        nightly.write_backup(NACHT.replace(hour=9, second=i), nightly.BY_HAND)
    alle = nightly.backups()
    assert nachts in [b["name"] for b in alle]
    assert sum(b["by_hand"] for b in alle) == nightly.KEEP[nightly.BY_HAND]
    assert not any(b["before_restore"] for b in alle)
