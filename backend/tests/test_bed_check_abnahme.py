"""Abnahme der Druckbett-Prüfung (v1.1.101): Lücken neben test_bed_check.py."""
import json
from types import SimpleNamespace

import pytest

pytest.importorskip("fastapi")

from app.models.models import SystemConfig                    # noqa: E402
from app.routers import autofarm, bed_check as router         # noqa: E402
from app.services import bed_check, device_settings           # noqa: E402
from test_bed_check import JA, JPEG, _check, _text, fake      # noqa: E402,F401
from test_mcp import _rights, _tool, access, client, db       # noqa: E402,F401


def test_im_leerlauf_licht_vor_bild_und_beide_bilder(client, fake, monkeypatch):      # noqa: F811
    """IDLE nach eigenem Druck: runter, parken, hoch, Licht, Bild; Antwort mit beiden Bildern."""
    import base64
    ablauf = []
    fake.p["gcode_state"] = "IDLE"
    monkeypatch.setattr(router.bambu_manager, "send_gcode", lambda d, g, **k: ablauf.append(g) or True)
    monkeypatch.setattr(router.bambu_manager, "set_chamber_light",
                        lambda d, on: ablauf.append(("licht", on)) or True)
    monkeypatch.setattr(router.camera, "single_frame", lambda *a, **k: ablauf.append("bild") or JPEG)
    r = _check(client, fake)
    info = r["structuredContent"]
    assert ablauf[0].startswith("G90\nG1 Z250 ") and ablauf[1] == bed_check.PARK
    assert ablauf[-3].startswith("G90\nG1 Z120 ") and ablauf[-2:] == [("licht", True), "bild"]
    assert info["moved"] and info["check_id"] and info["expires_in_seconds"] == 120
    bilder = [base64.b64decode(c["data"]) for c in r["content"] if c["type"] == "image"]
    assert bilder == [JPEG, b"\xff\xd8\xffleer"]


@pytest.mark.parametrize("sekunden, gilt", [(119, True), (121, False)])
def test_pruef_id_grenze_zwei_minuten(client, fake, monkeypatch, sekunden, gilt):      # noqa: F811
    uhr = {"t": 1000.0}
    monkeypatch.setattr(router, "time", SimpleNamespace(monotonic=lambda: uhr["t"]))
    cid = _check(client, fake)["structuredContent"]["check_id"]
    uhr["t"] += sekunden
    r = _tool(client, fake.key, "confirm_bed_empty", check_id=cid, **JA)
    assert r["isError"] is not gilt, _text(r)
    assert autofarm._farm["bed"] == ("plate" if gilt else "printing")


def test_recht_zwischen_bild_und_bestaetigung_entzogen(client, fake):      # noqa: F811
    cid = _check(client, fake)["structuredContent"]["check_id"]
    _rights(client, bed="none")
    assert _tool(client, fake.key, "confirm_bed_empty", check_id=cid, **JA)["isError"]
    assert autofarm._farm["bed"] == "printing" and bed_check.log_entries() == []


def test_kamera_dieses_druckers_aus(client, db, fake):      # noqa: F811
    db.add(SystemConfig(key=device_settings.key(1), value=json.dumps({"camera_enabled": False})))
    db.commit()
    r = _tool(client, fake.key, "check_bed")
    assert r["isError"] and "Kamera" in _text(r) and fake.gcode == [] and fake.fotos == 0
