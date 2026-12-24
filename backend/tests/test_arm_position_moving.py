"""Einmessen: Die Position sagt dazu, ob Klipper noch fährt — sonst würde bei langen
Fahrten eine Zwischenposition als Messwert übernommen."""
import asyncio

import pytest

from app.routers import control


class _Antwort:
    def __init__(self, status):
        self._status = status

    def json(self):
        # Form wie Moonraker: /printer/objects/query
        return {"result": {"eventtime": 1.0, "status": self._status}}


@pytest.mark.parametrize("idle, erwartet", [
    ({"state": "Printing", "printing_time": 3.2}, True),
    ({"state": "Ready", "printing_time": 0.0}, False),
    ({"state": "Idle", "printing_time": 0.0}, False),
    (None, None),                      # fehlt → unbekannt, nicht „steht“
])
def test_position_meldet_ob_der_arm_faehrt(monkeypatch, idle, erwartet):
    status = {"toolhead": {"position": [10.123, 20.0, 30.0, 0.0], "homed_axes": "xyz"}}
    if idle:
        status["idle_timeout"] = idle

    async def get(_klipper, _pfad):
        return _Antwort(status)

    monkeypatch.setattr(control, "_moonraker_get", get)
    monkeypatch.setattr(control, "_klipper", lambda db: object())
    r = asyncio.run(control.get_klipper_position(db=None))
    assert r["moving"] is erwartet
    assert (r["x"], r["homed_axes"]) == (10.12, "xyz")
