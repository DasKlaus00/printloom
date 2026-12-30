"""Stresstest mit Drucker-Umweg: die REIHENFOLGE, die wirklich gefahren wird.

Der Plan (test_stress_test.py) rechnet nur. Hier laeuft der Runner — mit
abgefangenen Bewegungen statt echter Mechanik. Was hier festgenagelt ist:

  • Erst das Bett auf Z200, DANN die Tuer, DANN erst der Arm in den Drucker.
  • Pro Platte: greifen → auflegen → herunternehmen → einlagern.
  • Homing und Tuer genau EINMAL, nicht pro Platte.
  • Die Tuer geht am Ende zu — ausser der Arm steht nach einem Fehler unklar.
  • Ohne Haken passiert nichts davon.
"""
import asyncio

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from app.routers import autofarm  # noqa: E402
from app.services import rack_store  # noqa: E402


MOVES = [
    {"from": "1-7", "to": "2-3", "from_rack": 1, "from_slot": 7,
     "to_rack": 2, "to_slot": 3, "from_magazine": True},
    {"from": "1-7", "to": "3-1", "from_rack": 1, "from_slot": 7,
     "to_rack": 3, "to_slot": 1, "from_magazine": True},
]


@pytest.fixture
def spur(tmp_path, monkeypatch):
    """Alles Bewegende abfangen und mitschreiben."""
    log = []
    # Eigenes Regal: Sonst gälte das des Tests davor (allein gelaufen: gar kein Fach 2-3).
    rack_store.save(rack_store.default_data(3, 6))

    async def do_macro(script, *a, **kw):
        log.append(("macro", script))

    async def start_homing(device):
        log.append(("homing", getattr(device, "name", "?")))

    async def wait_finish(device, label="", timeout=0):
        log.append(("wait", label))

    def build_op(g, op, **kw):
        return op        # der G-code selbst ist anderswo geprueft

    monkeypatch.setattr(autofarm, "_do_macro", do_macro)
    monkeypatch.setattr(autofarm, "_start_homing_print", start_homing)
    monkeypatch.setattr(autofarm, "_wait_bambu_finish", wait_finish)
    monkeypatch.setattr(autofarm._motion, "build_op", build_op)
    monkeypatch.setattr(autofarm, "_magazine_take", lambda r: None)
    monkeypatch.setattr(autofarm, "_rack_update", lambda *a, **kw: None)
    monkeypatch.setitem(autofarm._farm, "arm", {"holding": "none"})
    monkeypatch.setitem(autofarm._farm, "bed", "empty")
    monkeypatch.setitem(autofarm._farm, "needs_home", False)
    monkeypatch.setattr(autofarm, "_magazine_slot_cfg", lambda: 7)
    monkeypatch.setattr(autofarm, "_persist_state", lambda: None)
    monkeypatch.setattr(autofarm, "STATE_PATH", str(tmp_path / "farm_state.json"))
    monkeypatch.setitem(autofarm._farm, "log", [])
    # Kein Notaus. Ohne Datenbank gälte er als aktiv (unbekannt ist nicht frei).
    monkeypatch.setattr(autofarm, "_notaus_aktiv", lambda: False)
    return log


def ops(log):
    return [v for kind, v in log if kind == "macro"]


class FakeDevice:
    name = "X1C"


def lauf(mit_drucker=True, tuer=True, monkeypatch=None):
    monkeypatch.setattr(autofarm._stress_service, "has_door", lambda g, p=None: tuer)
    monkeypatch.setattr(autofarm, "_stress_geometry", lambda: {})
    monkeypatch.setattr(autofarm, "_farm_printer", lambda g=None: None)
    asyncio.run(autofarm._run_stress_test(MOVES, mit_drucker, FakeDevice()))


def test_ohne_haken_faehrt_nur_der_regal_lauf(spur, monkeypatch):
    """Wer den Haken nicht setzt, bekommt kein Bett auf Z200 und keine Tuer."""
    lauf(mit_drucker=False, monkeypatch=monkeypatch)
    assert ops(spur) == ["grab_magazine", "store", "grab_magazine", "store"]
    assert not [k for k, _ in spur if k == "homing"]


def test_mit_haken_geht_jede_platte_ueber_den_drucker(spur, monkeypatch):
    lauf(monkeypatch=monkeypatch)
    assert ops(spur) == [
        "open_door",
        "grab_magazine", "place", "eject", "store",
        "grab_magazine", "place", "eject", "store",
        "close_door",
    ]


def test_das_bett_faehrt_vor_der_tuer_auf_z200(spur, monkeypatch):
    """Solange das Bett faehrt, hat der Arm im Gehaeuse nichts zu suchen."""
    lauf(monkeypatch=monkeypatch)
    arten = [k for k, _ in spur]
    assert arten.index("homing") < arten.index("wait") < arten.index("macro")


def test_homing_und_tuer_genau_einmal(spur, monkeypatch):
    """Pro Platte homen und Tuer klappern waere nur Verschleiss."""
    lauf(monkeypatch=monkeypatch)
    assert [k for k, _ in spur].count("homing") == 1
    assert ops(spur).count("open_door") == 1
    assert ops(spur).count("close_door") == 1


def test_ohne_tuer_wird_keine_gefahren(spur, monkeypatch):
    """Ein offener Drucker hat nichts zu oeffnen."""
    lauf(tuer=False, monkeypatch=monkeypatch)
    assert "open_door" not in ops(spur)
    assert "close_door" not in ops(spur)


def test_die_tuer_geht_auch_nach_einem_stopp_zu(spur, monkeypatch):
    """Nach „Stopp" ist die Platte eingelagert und der Greifer leer: Tuer schliessen."""
    echt = autofarm._do_macro

    async def stopp(script, *a, **kw):
        await echt(script)
        if script == "store":
            autofarm._stress["running"] = False

    monkeypatch.setattr(autofarm, "_do_macro", stopp)
    lauf(monkeypatch=monkeypatch)
    assert ops(spur) == ["open_door", "grab_magazine", "place", "eject", "store", "close_door"]


@pytest.mark.parametrize("fehler", [RuntimeError, autofarm._MoveTimeout])
def test_die_tuer_bleibt_nach_einem_fehler_offen(spur, monkeypatch, fehler):
    """Der Arm kann noch im Drucker stehen und eine Platte halten. Bis v1.1.93 fuhr er
    trotzdem die Tuer zu, nach einem Haenger sogar mit Referenzfahrt davor."""
    echt = autofarm._do_macro

    async def kaputt(script, *a, **kw):
        await echt(script)
        if script == "eject":
            raise fehler("Bewegung fehlgeschlagen")

    monkeypatch.setattr(autofarm, "_do_macro", kaputt)
    lauf(monkeypatch=monkeypatch)
    assert ops(spur)[-1] == "eject"
    assert autofarm._stress["error"]


def test_eine_nie_geoeffnete_tuer_wird_nicht_zugefahren(spur, monkeypatch):
    """Scheitert das Homing, war die Tuer nie offen. „Tuer zu" zu fahren hiesse,
    mit dem Arm gegen eine geschlossene Tuer zu druecken."""
    async def kaputt(device):
        raise RuntimeError("Drucker nicht erreichbar")

    monkeypatch.setattr(autofarm, "_start_homing_print", kaputt)
    lauf(monkeypatch=monkeypatch)
    assert ops(spur) == []
    assert autofarm._stress["error"]


# ── Welches Geraet gehoert zu den Koordinaten? ───────────────────────────────

class FakeQuery:
    def __init__(self, geraete):
        self._g = geraete

    def filter(self, *a, **kw):
        return self

    def all(self):
        return self._g

    def first(self):
        return self._g[0] if self._g else None


def db_mit(geraete, monkeypatch):
    class FakeDB:
        def query(self, *a, **kw):
            return FakeQuery(geraete)

        def close(self):
            pass

    monkeypatch.setattr(autofarm, "SessionLocal", lambda: FakeDB())


def test_das_geraet_kommt_aus_dem_drucker_block(monkeypatch):
    """Gefahren werden die Koordinaten des Geometrie-Blocks — dann muss auch das
    Geraet aus DIESEM Block kommen. Zwei Wege koennten auf zwei Maschinen zeigen:
    „erstes Geraet in der Datenbank" ist nicht zwingend „der eingemessene Drucker"."""
    gefragt = []

    class Q:
        def filter(self, *bedingungen, **kw):
            # Die zweite Filterung traegt den Geraete-Vergleich — dessen rechte
            # Seite ist die gesuchte ID.
            for b in bedingungen:
                try:
                    gefragt.append(b.right.value)
                except AttributeError:
                    pass
            return self

        def all(self):
            return [FakeDevice()]

        def first(self):
            return FakeDevice()

    class FakeDB:
        def query(self, *a, **kw):
            return Q()

        def close(self):
            pass

    monkeypatch.setattr(autofarm, "SessionLocal", lambda: FakeDB())
    # Echte Form: _farm_printer gibt die Block-ID zurück, nicht den Block. Der alte
    # Test reichte hier ein dict herein — und übersah so den HTTP 500 aus v1.1.36.
    monkeypatch.setattr(autofarm, "_stress_geometry",
                        lambda: {"printers": [{"id": "p1", "device_id": 7},
                                              {"id": "p2", "device_id": 42}]})
    monkeypatch.setattr(autofarm, "_farm_printer", lambda g=None: "p2")
    autofarm._stress_bambu()
    assert 42 in gefragt, f"nach der ID aus dem Block wurde nicht gefragt: {gefragt}"


def test_ohne_laufende_farm_gilt_der_erste_drucker_block(monkeypatch):
    """Lief die Farm seit dem Start noch nicht, gibt es keine Zuordnung — dann fährt
    der Test den ersten Block, also gehört auch dessen Gerät dazu."""
    gefragt = []

    class Q:
        def filter(self, *bedingungen, **kw):
            for b in bedingungen:
                try:
                    gefragt.append(b.right.value)
                except AttributeError:
                    pass
            return self

        def all(self):
            return [FakeDevice()]

        def first(self):
            return FakeDevice()

    class FakeDB:
        def query(self, *a, **kw):
            return Q()

        def close(self):
            pass

    monkeypatch.setattr(autofarm, "SessionLocal", lambda: FakeDB())
    monkeypatch.setattr(autofarm, "_stress_geometry",
                        lambda: {"printers": [{"id": "p1", "device_id": 7}]})
    monkeypatch.setattr(autofarm, "_farm_printer", lambda g=None: None)
    autofarm._stress_bambu()
    assert 7 in gefragt, f"nach dem Gerät des ersten Blocks wurde nicht gefragt: {gefragt}"


def test_ohne_drucker_startet_der_umweg_gar_nicht(monkeypatch):
    """Lieber vorher sagen als mitten im Lauf stehenbleiben."""
    import fastapi
    db_mit([], monkeypatch)
    monkeypatch.setattr(autofarm, "_stress_geometry", lambda: {})
    monkeypatch.setattr(autofarm, "_farm_printer", lambda g=None: {})
    with pytest.raises(fastapi.HTTPException):
        autofarm._stress_bambu()
