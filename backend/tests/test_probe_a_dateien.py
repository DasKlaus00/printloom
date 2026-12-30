"""Belastungsprobe A: beschädigte Zustands- und Warteschlangendatei beim Start der App."""
import json

import pytest

pytest.importorskip("fastapi")

from fastapi.encoders import jsonable_encoder  # noqa: E402
from app.routers import autofarm as af  # noqa: E402
from app.services import rack_store, storage  # noqa: E402
from farm_simulator import farm, jobs, regal  # noqa: E402,F401

VOLL = {"running": True, "paused": True, "current_job_id": 1, "job_name": "teil", "slot": "1-1", "step_idx": 3,
        "step_total": 9, "step_label": "x", "waits_for_print": True, "bed_job_id": 1,
        "arm": {"holding": "printed", "from": "1-7", "job_id": 1}, "bed": "printing",
        "bed_print": {"name": "teil.3mf", "height_mm": 20.0, "device_id": 1, "sent_at": 1.0, "clean": True},
        "plate_after": None, "needs_home": True, "hand_moved": False, "hand_plate": False, "paused_by": "user",
        "bambu_id": 1, "storing": "1-1", "saved_at": "2026-12-30T01:00:00+01:00"}
MUELL = [None, [], {}, "", "x", 0, -1, 1.5, True, [1]]


def hoch():
    for k in ("_storing", "_bed_job", "_bed_load"):
        af._farm.pop(k, None)
    af._farm.update(recovery=None, bed="empty", arm=dict(af._ARM_EMPTY), needs_home=False, bed_print=None,
                    paused_by=None)
    af.reload_queue()
    af._init_recovery()
    af._lock_interrupted_store()


@pytest.mark.parametrize("feld", list(VOLL))
def test_jedes_feld_des_zustands_beschaedigt(farm, feld):
    import asyncio
    regal(farm)
    for wert in MUELL:
        storage.write_json(af.STATE_PATH, {**VOLL, feld: wert})
        hoch()
        assert af._farm["recovery"], (feld, wert)
        if feld == "arm" and wert not in (None, {}, [], "", 0):
            assert af._farm["arm"]["holding"] != "none", wert
        json.dumps(jsonable_encoder(af._public_status()), allow_nan=False)
        asyncio.run(af.get_recovery())


def test_halbe_zustandsdatei_an_jeder_stelle(farm):
    regal(farm)
    text = json.dumps(VOLL)
    for n in range(0, len(text), 7):
        open(af.STATE_PATH, "w").write(text[:n])
        hoch()
        assert af._farm["recovery"] and af._plate_left(), text[:n][-20:]


@pytest.mark.parametrize("inhalt", ["[]", "null", "0", "\"x\"", "\x00\x00\x00"])
def test_zustandsdatei_vom_falschen_typ(farm, inhalt):
    regal(farm)
    open(af.STATE_PATH, "w").write(inhalt)
    hoch()
    assert af._farm["recovery"] and af._plate_left()


@pytest.mark.parametrize("inhalt", [
    {"jobs": 5}, {"jobs": "x"}, {"jobs": {"a": 1}}, {"jobs": [1, None, []]}, {"jobs": None},
    {"jobs": [{"id": 1, "fileId": 1, "status": "pending", "progress": 1e999}]},
    {"jobs": [{"id": 1e999, "fileId": 1, "status": "pending"}]},
    {"jobs": [{"id": 1, "fileId": 1, "status": []}]}, {"jobs": [{"id": 1, "slot": 7, "status": "printing"}]},
    {"jobs": [], "next_id": 1e999}])
def test_warteschlange_beschaedigt_die_app_startet_trotzdem(farm, inhalt):
    regal(farm)
    open(af.QUEUE_PATH, "w").write(json.dumps(inhalt))
    hoch()
    json.dumps(af._farm["jobs"], allow_nan=False)
