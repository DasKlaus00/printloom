"""Zurückstellen statt anhalten (Phase 3, Aktion „defer")."""
import asyncio

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402

from app.routers import autofarm as af  # noqa: E402
from app.services import farm_queue, rack_store  # noqa: E402

_ECHTES_SLEEP = asyncio.sleep


class Drucker:
    id, name, model = 2, "X1C", "x1c"
    ip_address, serial_number, access_code = "10.0.0.5", "00M00A000000000", "12345678"


def _ams(*typen):
    # Form eines echten X1C-AMS-Telegramms (nur die gelesenen Felder)
    return {"ams": [{"id": "0", "tray": [
        {"id": str(i), "tray_type": t, "tray_color": "000000FF", "remain": 80}
        for i, t in enumerate(typen)]}]}


def _job(i, **kw):
    return af.JobIn(id=i, fileId=i, fileName=f"teil{i}.3mf", slot="1-0", **kw).model_dump()


@pytest.fixture(autouse=True)
def lage(monkeypatch, tmp_path):
    """Datei N braucht das Material lage["material"][N]; AMS = lage["ams"]."""
    lage = {"material": {}, "ams": _ams("PLA"), "push": []}
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    monkeypatch.setattr(af, "STATE_PATH", str(tmp_path / "farm_state.json"))
    monkeypatch.setattr(af, "QUEUE_PATH", str(tmp_path / "queue.json"))

    async def ams(device):
        return lage["ams"]

    async def notify(msg):
        lage["push"].append(msg)
    monkeypatch.setattr(af, "_read_live_ams", ams)
    monkeypatch.setattr(af, "_notify", notify)
    monkeypatch.setattr(af, "_job_file", lambda job: (str(job["fileId"]), ".3mf"))
    monkeypatch.setattr(af.print_file, "read_filament_info",
                        lambda path, ftype, plate=None: ([lage["material"].get(int(path), "PLA")], ["#000000"]))
    monkeypatch.setattr(af.ams_match, "file_map", lambda file_id: "")
    for key, val in {"running": True, "paused": False, "stopping": False, "idle": False,
                     "log": [], "log_en": [], "error": None, "error_class": None, "jobs": [],
                     "bed": "empty", "_queue_broken": None, "_plate_ready": False,
                     "_deferred_waiting": False, "exact_color_only": False, "use_ams": True,
                     "error_strategy": {"ams_unmatched": "defer", "no_slot": "defer"},
                     "arm": {"holding": "none", "from": "", "job_id": None}}.items():
        monkeypatch.setitem(af._farm, key, val)
    data = rack_store.default_data(1, 6)
    data.update({"slot_height_mm": 50, "magazine_slot": 7, "magazine_counts": [2]})
    rack_store.save(data)
    return lage


def _waehle():
    return asyncio.run(af._pick_job(Drucker(), True))


def _ids():
    return [j["id"] for j in af._farm["jobs"]]


def test_unpassendes_filament_rueckt_ans_ende(lage):
    lage["material"] = {1: "PETG", 2: "ABS"}
    af._farm["jobs"] = [_job(1), _job(2), _job(3, object_height_mm=20)]
    job, unterbrochen = _waehle()
    assert job["id"] == 3 and not unterbrochen
    assert _ids() == [3, 1, 2]
    d = af._farm["jobs"][1]["deferred"]
    assert d["class"] == "ams_unmatched" and d["reason"] and d["at"]
    assert af._public_status()["deferred_count"] == 2


def test_alle_zurueckgestellt_behaelt_die_reihenfolge(lage):
    lage["material"] = {1: "PETG", 2: "ABS"}
    af._farm["jobs"] = [_job(1), _job(2)]
    assert _waehle() == (None, False)
    assert _ids() == [1, 2]


def test_nach_dem_spulenwechsel_wird_der_grund_entfernt(lage):
    lage["material"] = {1: "PETG"}
    af._farm["jobs"] = [_job(1, object_height_mm=20)]
    _waehle()
    lage["ams"] = _ams("PETG")
    job, _ = _waehle()
    assert job["id"] == 1 and "deferred" not in job


def test_ams_nicht_lesbar_stellt_nicht_zurueck(lage):
    lage["material"] = {1: "PETG"}
    lage["ams"] = {}
    af._farm["jobs"] = [_job(1)]
    job, _ = _waehle()
    assert job["id"] == 1 and "deferred" not in job


def test_vorgabe_pause_stellt_nicht_zurueck(lage):
    lage["material"] = {1: "PETG"}
    af._farm["error_strategy"] = {}
    af._farm["jobs"] = [_job(1)]
    assert _waehle()[0]["id"] == 1


def _voll():
    for s in range(1, 7):
        rack_store.update_slot(f"1-{s}", "done", "x", 30.0)


def test_kein_fach_und_zu_hoch_haben_eigene_gruende(lage):
    data = rack_store.load()
    data["slot_height_mm"] = 20
    rack_store.save(data)
    _voll()
    af._farm["jobs"] = [_job(1, object_height_mm=30), _job(2, object_height_mm=190)]
    assert _waehle() == (None, False)
    gruende = [j["deferred"]["reason"] for j in af._farm["jobs"]]
    assert "kein freies Fach" in gruende[0] and "zu hoch" in gruende[1]


def test_was_von_hand_entnommen_wird_wartet_nicht_auf_ein_fach(lage):
    _voll()
    af._farm["jobs"] = [_job(1, object_height_mm=900)]
    assert _waehle()[0]["id"] == 1


def test_unbekannte_hoehe_stellt_nicht_zurueck(lage, monkeypatch):
    _voll()

    async def unbekannt(job):
        return 0.0, 0.0
    monkeypatch.setattr(af, "_job_height", unbekannt)
    af._farm["jobs"] = [_job(1)]
    assert _waehle()[0]["id"] == 1


def test_fach_der_naechsten_leerplatte_zaehlt_als_frei(lage):
    """Ohne Magazin macht erst der Griff das Fach frei."""
    data = rack_store.load()
    data.update({"magazine_slot": 0, "magazine_counts": [], "empty_plates_migrated": True})
    rack_store.save(data)
    for s in range(1, 6):
        rack_store.update_slot(f"1-{s}", "done", "x", 20.0)
    rack_store.update_slot("1-6", "free", empty_plate=True)
    af._farm["jobs"] = [_job(1, object_height_mm=20)]
    assert _waehle()[0]["id"] == 1


def test_warten_meldet_einmal_und_wacht_bei_neuem_job_auf(lage, monkeypatch):
    takte = []

    async def schlaf(_):
        takte.append(1)
        if len(takte) == 3 and not lage["push"][1:] and len(af._farm["jobs"]) == 1:
            af._farm["jobs"] = af._farm["jobs"] + [_job(9)]
        await _ECHTES_SLEEP(0)
    monkeypatch.setattr(af.asyncio, "sleep", schlaf)
    af._farm["jobs"] = [{**_job(1), "deferred": {"class": "no_slot", "reason": "voll", "at": "x"}}]
    asyncio.run(af._wait_deferred())
    assert len(takte) == 3 and len(lage["push"]) == 1
    assert af._farm["error_class"] == "all_deferred" and "1 Job wartet" in af._farm["error"]
    takte.clear()
    asyncio.run(af._wait_deferred())
    assert len(lage["push"]) == 1 and len(takte) == 60        # 30 s, keine zweite Meldung
    assert af._end_deferred_wait() is True and af._farm["error_class"] is None


@pytest.mark.parametrize("feld", ["paused", "stopping"])
def test_pause_und_stopp_wecken_sofort(feld, monkeypatch):
    af._farm[feld] = True
    asyncio.run(asyncio.wait_for(af._wait_deferred(), 1))


def test_farm_lauf_bewegt_nichts_solange_alle_warten(lage, monkeypatch):
    lage["material"] = {1: "PETG"}
    bewegt, takte = [], []

    class DB:
        def query(self, *a):
            class Q:
                def filter(self, *a, **kw):
                    return self

                def first(self):
                    return Drucker()
            return Q()

        def close(self):
            pass

    async def bewegung(*a, **kw):
        bewegt.append(a)

    async def schlaf(_):
        takte.append(1)
        if len(takte) > 130:
            af._farm["stopping"] = True
        await _ECHTES_SLEEP(0)
    monkeypatch.setattr(af, "SessionLocal", DB)
    monkeypatch.setattr(af, "_do_macro", bewegung)
    monkeypatch.setattr(af, "_exec_sequence", bewegung)
    monkeypatch.setattr(af, "_read_sequences", lambda: None)
    monkeypatch.setattr(af, "_refresh_live_settings", lambda: None)
    monkeypatch.setattr(af, "_now_in_operating_window", lambda *a: True)
    monkeypatch.setattr(af, "_record_event", lambda *a, **kw: None)
    monkeypatch.setattr(af, "_read_config", lambda path, default: {})
    monkeypatch.setattr(af.asyncio, "sleep", schlaf)
    af._farm["jobs"] = [_job(1, object_height_mm=20)]
    asyncio.run(af._run_farm(2, True, 1, 0, [{"type": "wait_print"}], [{"type": "wait_print"}]))
    assert bewegt == [] and len(lage["push"]) == 1


def test_bearbeiten_und_umsortieren_loescht_den_grund(lage):
    mark = {"class": "no_slot", "reason": "voll", "at": "x"}
    af._farm["jobs"] = [{**_job(1), "deferred": dict(mark)}, {**_job(2), "deferred": dict(mark)}]
    asyncio.run(af.patch_queue_job(1, af.QueuePatchBody(amsMap="0")))
    assert "deferred" not in af._farm["jobs"][0]
    asyncio.run(af.reorder_jobs(af.ReorderPayload(job_ids=[2, 1])))
    assert not any("deferred" in j for j in af._farm["jobs"])


def test_gespeicherte_warteschlange_mit_grund_ueberlebt_den_neustart(tmp_path):
    pfad = str(tmp_path / "q.json")
    mark = {"class": "no_slot", "reason": "voll", "at": "x"}
    farm_queue.save([{**_job(1), "deferred": mark}, {**_job(2), "deferred": "kaputt"}], 3, pfad)
    jobs, _ = farm_queue.load(pfad)
    jobs = farm_queue.recover_after_restart(jobs)
    assert jobs[0]["status"] == "pending" and jobs[0]["deferred"] == mark
    assert "deferred" not in jobs[1]


@pytest.mark.parametrize("key, erlaubt", [("no_slot", True), ("ams_unmatched", True), ("hms", False)])
def test_defer_nur_fuer_filament_und_fach_speicherbar(key, erlaubt, monkeypatch, tmp_path):
    monkeypatch.setattr(af, "SETTINGS_PATH", str(tmp_path / "settings.json"))
    body = af.SettingsPayload(error_strategy={key: "defer"})
    if erlaubt:
        assert asyncio.run(af.save_settings(body))["success"]
    else:
        with pytest.raises(HTTPException) as e:
            asyncio.run(af.save_settings(body))
        assert e.value.status_code == 400
        af._farm["error_strategy"] = {key: "defer"}
        assert af._estrat(key) == "pause"
