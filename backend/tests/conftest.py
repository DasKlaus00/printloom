import pytest
import atexit
import os
import shutil
import sys
import tempfile

# Eigener Datenordner für den ganzen Testlauf — VOR dem ersten Import von `app`.
# Ohne das landeten printloom.db und farm_log.txt im echten backend/db/ (dem
# Ordner, den docker-compose als /app/db einhängt): Im Farm-Log standen dann
# erfundene Notaus- und Stresstest-Zeilen aus den Tests. paths.py liest
# PRINTLOOM_DATA_DIR genau einmal beim Import und hängt db/ und uploads/ darunter.
_TEST_DATA = tempfile.mkdtemp(prefix="printloom-tests-")
os.environ["PRINTLOOM_DATA_DIR"] = _TEST_DATA
atexit.register(shutil.rmtree, _TEST_DATA, ignore_errors=True)

# Make the backend package root importable regardless of pytest's cwd.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


def api_routes(app) -> dict:
    """Pfad → Endpunkt-Funktionen. Eingebundene Router stehen in app.routes nur noch als ein
    Eintrag ohne Pfad (seit dem Umstieg auf FastAPI 0.168); eine Schleife darüber prüfte nichts."""
    from fastapi.routing import iter_route_contexts
    out: dict = {}
    for r in iter_route_contexts(app.routes):
        if getattr(r, "path", None):
            out.setdefault(r.path, []).append(getattr(r, "endpoint", None))
    assert len(out) > 100, "Routen nicht gefunden"
    return out


@pytest.fixture(autouse=True)
def _keine_wartung_zwischen_tests():
    """Ein erfolgreicher Update-Aufruf lässt die Wartungs-Sperre stehen (im Betrieb
    startet die App gleich neu). Im Test darf sie nicht in den nächsten hinüber."""
    yield
    try:
        from app.routers import autofarm
    except Exception:          # Tests ohne FastAPI
        return
    autofarm.clear_maintenance()


@pytest.fixture(autouse=True)
def _kein_direktdruck_unterwegs():
    """Die Sperre gegen den doppelten Direktdruck hält 30 s je Gerät; die Tests nutzen
    alle dieselben Geräte-IDs."""
    yield
    try:
        from app.routers import printer
    except Exception:          # Tests ohne FastAPI
        return
    printer._direct_until.clear()


@pytest.fixture(autouse=True)
def _kein_farmlauf_wirkt_nach():
    """Was ein Lauf über Tür, Bett und Zyklus weiß, setzt erst der nächste Lauf neu. Tests, die
    einzelne Schritte ausführen, dürfen es nicht vom Test davor erben (sie hielten sonst an)."""
    yield
    try:
        from app.routers import autofarm
    except Exception:          # Tests ohne FastAPI
        return
    for key in ("_door_shut", "_bed_off", "_bed_load", "_bed_job", "_cycle", "_known_run", "_run_device",
                "_own_files", "_other_beds", "_z_homed_on", "_printer_held", "_hand_plate", "_arm_was_empty"):
        autofarm._farm.pop(key, None)


@pytest.fixture(autouse=True)
def _arm_datenbank(monkeypatch):
    """Wer den Arm steuert, liest Printloom vor jeder Fahrt aus Moonraker. Die gefälschten
    Arme der Tests kennen die Datenbank nicht; hier steht eine im Speicher, je Test leer."""
    try:
        from app.services import arm_owner
    except Exception:          # Tests ohne FastAPI
        yield None
        return
    items: dict = {}

    async def request(method, base, body=None):
        if method == "GET":
            if base not in items:
                return 404, {"error": {"code": 404, "message": "Key 'arm_owner' not found"}}
            return 200, {"result": {"namespace": "printloom", "key": "arm_owner", "value": items[base]}}
        items[base] = body["value"]
        return 200, {"result": body}

    monkeypatch.setattr(arm_owner, "_request", request)
    yield items
