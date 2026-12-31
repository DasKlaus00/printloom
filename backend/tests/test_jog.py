"""Einmess-Jog: der Arm darf beim Justieren NIE aus der Achse fahren.

Der Assistent verfährt in kleinen Schritten, während der Nutzer hinsieht. Genau
dabei tippt man sich schnell aus dem Bereich — und ein von Klipper mitten in der
Bewegung abgelehnter Move ist beim Einmessen besonders unangenehm (Arm steht
irgendwo, Position unklar). Deshalb wird JEDER Schritt vorher gerechnet und
geprüft, statt ihn blind zu senden."""
import asyncio

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi import HTTPException  # noqa: E402

from app.routers import control  # noqa: E402


class FakeKlipper:
    device_type = None
    ip_address = "127.0.0.1"
    port = 7125
    is_active = True


class FakeQuery:
    def __init__(self, result):
        self._r = result

    def filter(self, *a, **kw):
        return self

    def first(self):
        return self._r


class FakeDB:
    def expire_all(self): pass

    def __init__(self, device=FakeKlipper()):
        self._d = device

    def query(self, *a, **kw):
        return FakeQuery(self._d)


SENT = []


def _fake_httpx(position=(100.0, 100.0, 100.0), homed="xyz", idle=("Ready",)):
    """Moonraker-Ersatz: liefert eine Ist-Position und merkt sich gesendete Scripts.
    `idle`: was Klipper der Reihe nach über den Stillstand meldet (das Letzte bleibt)."""
    idle = list(idle)

    class Resp:
        status_code = 200
        text = ""

        def json(self):
            return {"result": {"status": {"toolhead": {
                "position": list(position) + [0.0], "homed_axes": homed},
                "idle_timeout": {"state": idle.pop(0) if len(idle) > 1 else idle[0]}}}}

    class Client:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, **kw):
            return Resp()

        async def post(self, url, json=None, **kw):
            SENT.append((json or {}).get("script", ""))
            return Resp()

    class Mod:
        AsyncClient = Client
        Timeout = control.httpx.Timeout
        ReadTimeout = control.httpx.ReadTimeout

    return Mod


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path):
    SENT.clear()
    monkeypatch.setattr(control, "GEOMETRY_PATH", str(tmp_path / "geom.json"))
    yield


def _jog(**body):
    return asyncio.run(control.jog_ottoeject(body, db=FakeDB()))


def _limits(monkeypatch, limits):
    """Geometrie mit gesetzten Achsgrenzen unterschieben."""
    monkeypatch.setattr(control, "_load_geometry",
                        lambda: control._motion.merge_defaults({"machine_limits": limits}))


# ── Eingaben ─────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("body", [
    {"axis": "q", "delta": 1}, {"axis": "", "delta": 1},
    {"axis": "x", "delta": "abc"}, {"axis": "x", "delta": 0},
])
def test_unsinnige_eingabe_wird_abgelehnt(body):
    with pytest.raises(HTTPException):
        _jog(**body)


def test_grosser_einzelschritt_wird_abgelehnt():
    """Beim Einmessen justiert man in Millimetern — 500 mm auf einen Schlag ist
    immer ein Tippfehler."""
    with pytest.raises(HTTPException) as e:
        _jog(axis="x", delta=500)
    assert "100" in str(e.value.detail)


# ── Achsgrenzen ──────────────────────────────────────────────────────────────
def test_unter_null_wird_abgelehnt(monkeypatch):
    monkeypatch.setattr(control, "httpx", _fake_httpx(position=(3.0, 100.0, 100.0)))
    with pytest.raises(HTTPException) as e:
        _jog(axis="x", delta=-10)
    assert "Endschalter" in str(e.value.detail)
    assert SENT == []          # nichts gesendet


def test_ueber_der_achsgrenze_wird_abgelehnt(monkeypatch):
    monkeypatch.setattr(control, "httpx", _fake_httpx(position=(480.0, 100.0, 100.0)))
    _limits(monkeypatch, {"x": 485, "y": 340, "z": 365})
    with pytest.raises(HTTPException) as e:
        _jog(axis="x", delta=10)
    assert "485" in str(e.value.detail)
    assert SENT == []


def test_ohne_bekannte_grenze_nur_untergrenze(monkeypatch):
    """Grenzen unbekannt → nach oben wird nicht blockiert (verlängerte Schiene)."""
    monkeypatch.setattr(control, "httpx", _fake_httpx(position=(900.0, 100.0, 100.0)))
    r = _jog(axis="x", delta=10)
    assert r["to"] == 910.0 and SENT


def test_nicht_referenzierte_achse(monkeypatch):
    monkeypatch.setattr(control, "httpx", _fake_httpx(homed="xy"))
    with pytest.raises(HTTPException) as e:
        _jog(axis="z", delta=1)
    assert "referenziert" in str(e.value.detail)


# ── Gesendeter G-code ────────────────────────────────────────────────────────
def test_faehrt_absolut_nicht_relativ(monkeypatch):
    """G91 würde nach einem Fehlschlag auf einer unbekannten Ist-Position
    aufsetzen — deshalb immer G90 + Zielkoordinate."""
    monkeypatch.setattr(control, "httpx", _fake_httpx(position=(100.0, 200.0, 50.0)))
    r = _jog(axis="y", delta=-0.5)
    assert r["from"] == 200.0 and r["to"] == 199.5
    assert len(SENT) == 1
    assert SENT[0].startswith("G90")
    assert "Y199.5" in SENT[0]
    assert "G91" not in SENT[0]


def test_vorschub_wird_begrenzt(monkeypatch):
    monkeypatch.setattr(control, "httpx", _fake_httpx())
    _jog(axis="x", delta=1, feed=99999)
    assert "F6000" in SENT[0]
    SENT.clear()
    _jog(axis="x", delta=1, feed=1)
    assert "F60" in SENT[0]


def test_ohne_ottoeject_klare_meldung():
    with pytest.raises(HTTPException) as e:
        asyncio.run(control.jog_ottoeject({"axis": "x", "delta": 1}, db=FakeDB(None)))
    assert "OTTOeject" in str(e.value.detail)


# ── Große Schritte (bis 100 mm, v1.1.102) ───────────────────────────────────
@pytest.mark.parametrize("pos,axis,delta", [((100, 320, 100), "z", 50), ((100, 91, 100), "x", -25),
                                            ((100, 250, 100), "y", 50)])
def test_grosse_schritte_nur_mit_freiem_arm(monkeypatch, pos, axis, delta):
    SENT.clear()
    monkeypatch.setattr(control, "httpx", _fake_httpx(position=pos))
    with pytest.raises(HTTPException) as e:
        asyncio.run(control.jog_ottoeject({"axis": axis, "delta": delta}, FakeDB()))
    assert e.value.status_code == 409 and not SENT


@pytest.mark.parametrize("pos,axis,delta", [((100, 90, 100), "z", 100), ((100, 320, 100), "y", -100),
                                            ((100, 320, 100), "z", 10), ((100, 100, 100), "y", 100)])
def test_grosse_schritte_mit_freiem_arm(monkeypatch, pos, axis, delta):
    SENT.clear()
    monkeypatch.setattr(control, "httpx", _fake_httpx(position=pos))
    assert asyncio.run(control.jog_ottoeject({"axis": axis, "delta": delta}, FakeDB()))["success"]
    assert len(SENT) == 1


def test_mit_platte_am_greifer_gelten_engere_grenzen(monkeypatch):
    """Eine Platte ragt 250 mm voraus: Ab Y 90 steckt sie schon im Fach."""
    SENT.clear()
    monkeypatch.setattr(control, "httpx", _fake_httpx(position=(100, 100, 100)))
    with pytest.raises(HTTPException) as e:
        _jog(axis="y", delta=50, loaded=True)
    assert e.value.status_code == 409 and not SENT
    assert _jog(axis="y", delta=-50, loaded=True)["success"]


# ── Nur im Stillstand ────────────────────────────────────────────────────────
@pytest.mark.parametrize("idle", [("Printing",), (None,)])
def test_waehrend_einer_fahrt_wird_nicht_gerechnet(monkeypatch, idle):
    """Mitten in „Holen“ steht der Arm bei Y 342. Ein Tipp auf Y+10 führe ihn nach der Fahrt vom
    Regalrand mit der Platte bis Y 352 vor."""
    monkeypatch.setattr(control, "REST_PAUSE_S", 0)
    monkeypatch.setattr(control, "httpx", _fake_httpx(position=(100.0, 342.0, 50.0), idle=idle))
    with pytest.raises(HTTPException) as e:
        _jog(axis="y", delta=10)
    assert e.value.status_code == 409 and not SENT
    assert e.value.detail == "Der Arm fährt noch. Kurz warten, bis er steht."


def test_schnelles_tippen_wartet_kurz(monkeypatch):
    """Klipper meldet nach dem Schritt davor noch einen Moment „Printing“."""
    monkeypatch.setattr(control, "REST_PAUSE_S", 0)
    monkeypatch.setattr(control, "httpx", _fake_httpx(idle=("Printing", "Printing", "Ready")))
    assert _jog(axis="x", delta=1)["to"] == 101.0 and len(SENT) == 1


@pytest.mark.parametrize("farm", [{"running": False}, {"running": True, "paused": True}])
@pytest.mark.parametrize("idle, delta", [("Printing", 1), ("Ready", -100)])
def test_abgelehnter_schritt_ist_keine_handfahrt(monkeypatch, farm, idle, delta):
    """Sonst gälte der Greifer als unbekannt und „Zurücklegen“ wäre gesperrt, obwohl nichts fuhr."""
    from app.routers import autofarm
    monkeypatch.setattr(control, "REST_PAUSE_S", 0)
    monkeypatch.setattr(control, "httpx", _fake_httpx(position=(100.0, 50.0, 50.0), idle=(idle,)))
    monkeypatch.setattr(autofarm, "_farm", {
        **autofarm._farm, "needs_home": False, "hand_moved": False,
        "arm": {"holding": "empty", "from": "1-1", "job_id": 1}, **farm})
    monkeypatch.setattr(autofarm, "motion_owner", lambda *a, **kw: None)
    vorher, moves = dict(autofarm._farm), autofarm.hand_moves()
    with pytest.raises(HTTPException):
        _jog(axis="y", delta=delta)
    assert not SENT and autofarm._farm == vorher and autofarm.hand_moves() == moves


def test_zweites_geraet_faehrt_nicht_hinterher(monkeypatch):
    """Zwei Tablets drücken „Holen“: Während das erste den Arm-Besitz abfragt, holt das zweite.
    Das erste darf dann nicht mit der Platte am Greifer noch einmal ins Regal fahren."""
    from app.routers import autofarm
    monkeypatch.setattr(control, "httpx", _fake_httpx())
    monkeypatch.setattr(autofarm, "motion_owner", lambda *a, **kw: None)

    async def besitz(*a, **kw):
        autofarm.hand_move()                 # die Fahrt des zweiten Geräts
    monkeypatch.setattr(control, "_assert_arm_ours_early", besitz)
    with pytest.raises(HTTPException) as e:
        asyncio.run(control._send_script(FakeDB(), "G1 Z10 F600\nG1 Y300 F600", "grab", "1-1"))
    assert e.value.status_code == 409 and e.value.detail == control.ARM_MOVED and not SENT


def test_gezaehlt_wird_erst_beim_senden(monkeypatch):
    """Tablet A ist noch bei der letzten Abfrage. Zählte seine Fahrt da schon, ohne gebucht zu
    sein, hielte Tablet B den Greifer für leer und führe mit der Platte ein zweites Mal ins Regal."""
    from app.routers import autofarm
    monkeypatch.setattr(control, "httpx", _fake_httpx())
    monkeypatch.setattr(autofarm, "motion_owner", lambda *a, **kw: None)
    monkeypatch.setitem(autofarm._farm, "_hand_plate", False)
    moves, dabei = autofarm.hand_moves(), []

    async def besitz(*a, **kw):
        dabei.append((autofarm.hand_moves(), autofarm._farm["_hand_plate"]))
        await asyncio.sleep(0)               # wie eine echte Abfrage: Das andere Gerät kommt dazwischen
    monkeypatch.setattr(control, "_assert_arm_ours", besitz)
    monkeypatch.setattr(control, "_assert_arm_ours_early", besitz)

    async def beide():
        return await asyncio.gather(*(control._send_script(FakeDB(), "G1 Z10 F600", "grab", "1-1")
                                      for _ in range(2)), return_exceptions=True)
    ergebnisse = asyncio.run(beide())
    assert set(dabei) <= {(moves, False), (moves + 1, True)}      # nie gezählt ohne gebucht
    assert len(SENT) == 1 and autofarm._farm["_hand_plate"] and autofarm.hand_moves() == moves + 1
    assert [getattr(e, "detail", None) for e in ergebnisse].count(control.ARM_MOVED) == 1
