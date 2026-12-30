"""Belastungsprobe A: Betriebszeit über Mitternacht und Zeitumstellung, Höhengrenze genau am Rand."""
from datetime import datetime, timedelta

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af  # noqa: E402


@pytest.mark.parametrize("von,bis_", [("22:00", "06:00"), ("06:00", "22:00"), ("23:59", "00:01"), ("00:00", "00:01"),
                                      ("02:00", "03:00"), ("02:30", "02:31"), ("00:00", "23:59")])
@pytest.mark.parametrize("tag", [datetime(2026, 12, 31), datetime(2027, 3, 27), datetime(2027, 10, 30),
                                 datetime(2028, 2, 28)])
def test_fenster_und_naechster_start_passen_zusammen(monkeypatch, von, bis_, tag):
    plan = [{"enabled": i % 2 == 0, "start": von, "end": bis_} for i in range(7)]
    monkeypatch.setitem(af._farm, "operating_hours_enabled", True)
    monkeypatch.setitem(af._farm, "operating_schedule", plan)
    for m in range(0, 3 * 24 * 60, 7):
        jetzt = tag + timedelta(minutes=m)
        monkeypatch.setattr(af, "_local_now", lambda: jetzt)
        if af._now_in_operating_window(jetzt):
            continue
        n = af._next_operating_start()
        assert n and n > jetzt and af._now_in_operating_window(n), (jetzt, n)
        z = jetzt
        while z < n:                                  # davor darf kein früheres Fenster liegen
            assert not af._now_in_operating_window(z), (jetzt, n, z)
            z += timedelta(minutes=13)


@pytest.mark.parametrize("hoehe,hand", [(199.0, False), (200.0, False), (200.01, True), (201.0, True), (0, False)])
def test_hoehengrenze_genau_am_rand(monkeypatch, hoehe, hand):
    monkeypatch.setitem(af._farm, "_cycle", [{"type": "wait_print"}, {"type": "bambu_move", "z": 200},
                                             {"type": "app_op", "value": "eject"}])
    grenze = af.end_limit_mm(af._farm["_cycle"])
    job = {"object_height_mm": hoehe, "height_mm": hoehe}
    print(grenze, af._print_height(job))
    assert af._needs_hand(job) is hand, (grenze, af._print_height(job))
