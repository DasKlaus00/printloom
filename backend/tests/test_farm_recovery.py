"""Dauerbetrieb: Zustand überlebt den Neustart, Arm-Zustand, hängende Bewegung.

Das teuerste Szenario dieser Software: Printloom startet neu (Container-Neustart
oder das EIGENE In-App-Update), während ein Zyklus läuft. Der Drucker druckt
weiter, der Arm steht irgendwo — vielleicht mit einer Platte im Greifer. Bis
v1.1.1 war danach nichts davon bekannt.

Zwei Regeln, die hier festgenagelt sind:
  • Nach einem Neustart wird NIE automatisch weitergefahren — nur gemeldet.
  • Nach Notaus/Abbruch/Timeout gilt die Position als unbekannt, und die nächste
    Bewegung referenziert zuerst."""
import asyncio

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

import httpx  # noqa: E402

from app.routers import autofarm  # noqa: E402
from app.services import storage  # noqa: E402


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setattr(autofarm, "STATE_PATH", str(tmp_path / "farm_state.json"))
    monkeypatch.setattr(autofarm, "HMS_PATH", str(tmp_path / "farm_hms.json"))
    monkeypatch.setitem(autofarm._farm, "arm", dict(autofarm._ARM_EMPTY))
    monkeypatch.setitem(autofarm._farm, "recovery", None)
    monkeypatch.setitem(autofarm._farm, "needs_home", False)
    monkeypatch.setitem(autofarm._farm, "running", False)
    monkeypatch.setitem(autofarm._farm, "log", [])
    return tmp_path


def _saved(state):
    return storage.read_json(str(state / "farm_state.json"), {})


# ── Zustand sichern ──────────────────────────────────────────────────────────
def test_zustand_wird_geschrieben(state):
    autofarm._farm.update({"running": True, "current_job_id": 7,
                           "_current_job_name": "teil.3mf", "seq_step_label": "Auswerfen"})
    autofarm._persist_state()
    s = _saved(state)
    assert s["running"] is True and s["job_name"] == "teil.3mf"
    assert s["step_label"] == "Auswerfen"
    assert s["saved_at"]


def test_sauberes_ende_hinterlaesst_nichts_zu_bergen(state):
    autofarm._farm.update({"running": True})
    autofarm._persist_state()
    autofarm._clear_state()
    assert autofarm._load_recovery() is None


# ── Wiederaufnahme ───────────────────────────────────────────────────────────
def test_unterbrochener_lauf_wird_erkannt(state):
    autofarm._farm.update({"running": True, "_current_job_name": "teil.3mf",
                           "seq_step_label": "Platte holen"})
    autofarm._persist_state()
    rec = autofarm._load_recovery()
    assert rec and rec["job_name"] == "teil.3mf"


def test_platte_im_greifer_ueberlebt_den_neustart(state):
    autofarm._farm["running"] = True
    autofarm._set_arm("printed", "", 3)
    rec = autofarm._load_recovery()
    assert rec["arm"]["holding"] == "printed"


def test_greifer_haelt_etwas_zaehlt_auch_ohne_laufende_farm(state):
    """Farm gestoppt, aber Platte hängt noch → trotzdem melden."""
    autofarm._farm["running"] = False
    autofarm._set_arm("empty", "1-3", 1)
    rec = autofarm._load_recovery()
    assert rec is not None and rec["arm"]["from"] == "1-3"


def test_init_faehrt_nichts_von_allein_weiter(state):
    """Der kritische Test: nach dem Erkennen darf die Farm NICHT laufen."""
    autofarm._farm.update({"running": True, "_current_job_name": "x.3mf"})
    autofarm._set_arm("printed")
    autofarm._farm.update({"running": False, "recovery": None, "needs_home": False})
    autofarm._init_recovery()
    assert autofarm._farm["recovery"] is not None
    assert autofarm._farm["running"] is False       # nichts gestartet
    assert autofarm._farm["needs_home"] is True     # Position gilt als unbekannt


def test_ohne_gesicherten_zustand_keine_meldung(state):
    autofarm._init_recovery()
    assert autofarm._farm["recovery"] is None


def test_recovery_endpoint_beschreibt_die_lage(state):
    autofarm._farm.update({"running": True, "_current_job_name": "teil.3mf",
                           "seq_step_label": "Auswerfen"})
    autofarm._set_arm("printed", "", 2)
    autofarm._farm["recovery"] = autofarm._load_recovery()
    r = asyncio.run(autofarm.get_recovery())
    assert r["pending"] is True
    assert "FERTIGEN" in r["arm_hint"]
    assert r["job"] == "teil.3mf" and r["step"] == "Auswerfen"


def test_quittieren_raeumt_auf(state):
    autofarm._farm["running"] = True
    autofarm._set_arm("printed")
    autofarm._farm["recovery"] = autofarm._load_recovery()
    autofarm._farm["running"] = False               # Neustart: Die Farm läuft nicht mehr
    asyncio.run(autofarm.dismiss_recovery({"arm_cleared": True}))
    assert autofarm._farm["recovery"] is None
    assert autofarm._farm["arm"]["holding"] == "none"
    assert autofarm._farm["needs_home"] is True     # trotzdem erst referenzieren
    assert asyncio.run(autofarm.get_recovery())["pending"] is False


# ── Arm-Zustand ──────────────────────────────────────────────────────────────
def test_arm_zustaende(state):
    autofarm._set_arm("empty", "1-4", 5)
    assert autofarm._farm["arm"] == {"holding": "empty", "from": "1-4", "job_id": 5}
    autofarm._set_arm("none")
    assert autofarm._farm["arm"]["holding"] == "none"
    assert _saved(state)["arm"]["holding"] == "none"


# ── Position unbekannt / Referenzfahrt erzwingen ─────────────────────────────
def test_notaus_markiert_die_position_als_unbekannt(state):
    autofarm.mark_position_unknown("Notaus")
    assert autofarm._farm["needs_home"] is True
    assert _saved(state)["needs_home"] is True
    assert any("Notaus" in line for line in autofarm._farm["log"])


def test_naechste_bewegung_referenziert_zuerst(state, monkeypatch):
    """needs_home → vor dem eigentlichen Befehl kommt OTTOEJECT_HOME."""
    sent = []

    class Resp:
        status_code = 200
        text = ""

    class Client:
        def __init__(self, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, json=None, **kw):
            sent.append((json or {}).get("script", ""))
            return Resp()

    class Mod:
        AsyncClient = Client
        ReadTimeout = httpx.ReadTimeout
        HTTPError = httpx.HTTPError

    class FakeDev:
        ip_address, port = "127.0.0.1", 7125
        is_active = True   # echte Form: _do_macro prüft die Notaus-Sperre

    class FakeQ:
        def filter(self, *a, **kw): return self
        def first(self): return FakeDev()
        def all(self): return [FakeDev()]

    class FakeSession:
        def query(self, *a, **kw): return FakeQ()
        def close(self): pass

    monkeypatch.setattr(autofarm, "httpx", Mod)
    monkeypatch.setattr(autofarm, "SessionLocal", lambda: FakeSession())
    autofarm._farm["needs_home"] = True
    asyncio.run(autofarm._do_macro("PARK_OTTOEJECT"))
    assert any("OTTOEJECT_HOME" in s for s in sent)
    assert any("PARK_OTTOEJECT" in s for s in sent)
    assert autofarm._farm["needs_home"] is False        # erledigt


def test_homing_selbst_raeumt_das_flag_ab(state, monkeypatch):
    """OTTOEJECT_HOME darf sich nicht selbst rekursiv vorschalten."""
    sent = []

    class Resp:
        status_code = 200
        text = ""

    class Client:
        def __init__(self, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, json=None, **kw):
            sent.append((json or {}).get("script", ""))
            return Resp()

    class Mod:
        AsyncClient = Client
        ReadTimeout = httpx.ReadTimeout
        HTTPError = httpx.HTTPError

    class FakeDev:
        ip_address, port = "127.0.0.1", 7125
        is_active = True   # echte Form: _do_macro prüft die Notaus-Sperre

    class FakeQ:
        def filter(self, *a, **kw): return self
        def first(self): return FakeDev()
        def all(self): return [FakeDev()]

    class FakeSession:
        def query(self, *a, **kw): return FakeQ()
        def close(self): pass

    monkeypatch.setattr(autofarm, "httpx", Mod)
    monkeypatch.setattr(autofarm, "SessionLocal", lambda: FakeSession())
    autofarm._farm["needs_home"] = True
    asyncio.run(autofarm._do_macro("OTTOEJECT_HOME"))
    assert len(sent) == 1
    assert autofarm._farm["needs_home"] is False


# ── Hängende Bewegung ────────────────────────────────────────────────────────
def test_haengende_bewegung_wird_zum_eigenen_fehler(state, monkeypatch):
    """Vorher lief das in einen nackten httpx-Timeout („Network Error") — ohne
    dass jemand merkte, dass der Arm steht."""
    class Client:
        def __init__(self, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, *a, **kw): raise httpx.ReadTimeout("timeout")

    class Mod:
        AsyncClient = Client
        ReadTimeout = httpx.ReadTimeout
        HTTPError = httpx.HTTPError

    class FakeDev:
        ip_address, port = "127.0.0.1", 7125
        is_active = True   # echte Form: _do_macro prüft die Notaus-Sperre

    class FakeQ:
        def filter(self, *a, **kw): return self
        def first(self): return FakeDev()
        def all(self): return [FakeDev()]

    class FakeSession:
        def query(self, *a, **kw): return FakeQ()
        def close(self): pass

    monkeypatch.setattr(autofarm, "httpx", Mod)
    monkeypatch.setattr(autofarm, "SessionLocal", lambda: FakeSession())
    with pytest.raises(autofarm._MoveTimeout) as e:
        asyncio.run(autofarm._do_macro("GRAB_FROM_RACK RACK=1 SLOT=1"))
    assert "hängt" in str(e.value)


def test_zeitlimit_wird_begrenzt(monkeypatch):
    monkeypatch.setitem(autofarm._farm, "move_timeout_s", 5)
    assert autofarm._move_timeout() == 30.0        # Untergrenze
    monkeypatch.setitem(autofarm._farm, "move_timeout_s", 99999)
    assert autofarm._move_timeout() == 900.0       # Obergrenze
    monkeypatch.setitem(autofarm._farm, "move_timeout_s", "quatsch")
    assert autofarm._move_timeout() == 180.0       # Rückfall


# ── HMS-Historie ─────────────────────────────────────────────────────────────
def test_hms_wird_mit_zeitstempel_gespeichert(state):
    autofarm._record_hms("0300_0100_0002_0001", "serious", "Achse blockiert", "pause")
    items = asyncio.run(autofarm.get_hms_history())["items"]
    assert len(items) == 1
    assert items[0]["code"] == "0300_0100_0002_0001"
    assert items[0]["severity"] == "serious" and items[0]["ts"]


def test_hms_neueste_zuerst_und_gedeckelt(state):
    for i in range(5):
        autofarm._record_hms(f"code{i}", "serious", "x")
    items = asyncio.run(autofarm.get_hms_history())["items"]
    assert items[0]["code"] == "code4"
    assert asyncio.run(autofarm.get_hms_history(limit=2))["items"].__len__() == 2


def test_hms_historie_leeren(state):
    autofarm._record_hms("c", "fatal", "x")
    asyncio.run(autofarm.clear_hms_history())
    assert asyncio.run(autofarm.get_hms_history())["items"] == []


# ── Printloom vergisst keine Platte (seit v1.1.47) ───────────────────────────────
import re  # noqa: E402
import inspect  # noqa: E402


@pytest.fixture
def bett(monkeypatch):
    monkeypatch.setitem(autofarm._farm, "bed", "empty")
    monkeypatch.setitem(autofarm._farm, "_current_job_name", "")
    monkeypatch.setitem(autofarm._farm, "_current_job_slot", "")


def test_jeder_set_arm_wert_ist_bekannt():
    werte = set(re.findall(r'_set_arm\("(\w+)"', inspect.getsource(autofarm)))
    assert werte and werte <= set(autofarm.ARM_STATES), werte - set(autofarm.ARM_STATES)


def test_unbekannter_greifer_wert_wird_unbekannt(state, bett):
    autofarm._set_arm("full", "1-7")
    assert autofarm._farm["arm"]["holding"] == "unknown"
    autofarm._farm["recovery"] = autofarm._load_recovery()
    assert "unbekannt" in asyncio.run(autofarm.get_recovery())["arm_hint"]


def test_stopp_mit_platte_im_greifer_bleibt_bergbar(state, bett):
    autofarm._farm["arm"] = {"holding": "printed", "from": "", "job_id": 3}
    autofarm._farm["running"] = False          # wie im finally
    autofarm._settle_after_run()
    assert autofarm._load_recovery() is not None
    assert autofarm._farm["recovery"] is not None          # Hinweis sofort, ohne Neustart
    assert _saved(state)["arm"]["holding"] == "printed"


def test_stopp_mit_druck_im_drucker_bleibt_bergbar(state, bett):
    autofarm._farm["bed"] = "printing"
    autofarm._settle_after_run()
    r = asyncio.run(autofarm.get_recovery())
    assert r["pending"] and r["bed"] == "printing" and "Druckbett" in r["bed_hint"]


def test_sauberes_ende_raeumt_auf(state, bett):
    autofarm._settle_after_run()
    assert autofarm._load_recovery() is None


def test_nur_quittieren_behaelt_die_platte(state, bett, monkeypatch):
    autofarm._set_arm("printed")
    autofarm._farm["recovery"] = autofarm._load_recovery()
    r = asyncio.run(autofarm.dismiss_recovery({"arm_cleared": False}))
    assert r["pending"] is True
    assert _saved(state)["arm"]["holding"] == "printed"
    assert asyncio.run(autofarm.get_recovery())["pending"] is True
    # Start verweigert, bis die Platte bestätigt abgenommen ist.
    from fastapi import HTTPException
    monkeypatch.setattr(autofarm, "_read_checked", lambda path, default, expect=dict: {
        **default, "schema_version": autofarm.SEQ_SCHEMA_VERSION,
        "seq_new": [], "seq_next": [{"type": "send_file"}, {"type": "wait_print"}]})
    monkeypatch.setattr(autofarm.rack_store, "load", lambda: {})
    monkeypatch.setattr(autofarm.rack_store, "exists", lambda: True)
    monkeypatch.setattr(autofarm, "_assert_printer_geometry", lambda bid: None)
    monkeypatch.setattr(autofarm, "_assert_released", lambda: None)
    with pytest.raises(HTTPException) as e:
        asyncio.run(autofarm.start_farm(autofarm.StartRequest(bambu_id=1, jobs=[])))
    assert e.value.status_code == 409 and "Platte" in e.value.detail


def test_platte_abgenommen_gibt_start_frei(state, bett):
    autofarm._set_arm("printed")
    autofarm._farm["bed"] = "printed"
    asyncio.run(autofarm.dismiss_recovery({"arm_cleared": True, "bed_cleared": True}))
    assert autofarm._plate_left() is False
    assert autofarm._load_recovery() is None


def test_force_reset_vergisst_die_platte_nicht(state, bett, monkeypatch):
    monkeypatch.setattr(autofarm, "_task", None)
    autofarm._set_arm("empty", "1-7", 4)
    asyncio.run(autofarm.force_reset())
    assert autofarm._farm["arm"]["holding"] == "empty"
    assert autofarm._farm["recovery"] is not None


def test_neustart_stellt_das_druckbett_wieder_her(state, bett):
    autofarm._farm["bed"] = "printed"
    autofarm._persist_state()
    autofarm._farm["bed"] = "empty"            # „Neustart": Speicher leer
    autofarm._init_recovery()
    assert autofarm._farm["bed"] == "printed"


def test_laufender_job_steht_im_gesicherten_zustand(state, bett):
    autofarm._farm["_current_job_name"] = "teil.3mf"
    autofarm._farm["_current_job_slot"] = "1-3"
    autofarm._persist_state()
    assert _saved(state)["job_name"] == "teil.3mf" and _saved(state)["slot"] == "1-3"


# ── Reserviertes Fach nach einem Absturz ─────────────────────────────────────
@pytest.fixture
def reserviert(state, tmp_path, monkeypatch):
    rs = autofarm.rack_store
    monkeypatch.setattr(rs, "SLOTS_PATH", str(tmp_path / "rack.json"))
    d = rs.default_data(1, 6)
    d["slots"]["1-1"].update(status="printing", object_height_mm=30, file_name="teil.3mf")
    d["slots"]["1-2"].update(status="done", object_height_mm=20)
    d["slots"]["1-3"].update(status="locked")
    rs.save(d)
    for k, v in (("bed", "printing"), ("_storing", None), ("_rack_todo", None), ("_hand_plate", True),
                 ("error_class", None), ("paused", False)):
        monkeypatch.setitem(autofarm._farm, k, v)
    monkeypatch.setitem(autofarm._farm, "recovery", {"running": True, "bed": "printing",
                                                     "arm": dict(autofarm._ARM_EMPTY)})
    return lambda: [rs.load()["slots"][f"1-{i}"]["status"] for i in (1, 2, 3)]


def test_bestaetigt_leer_gibt_das_reservierte_fach_frei(reserviert):
    r = asyncio.run(autofarm.dismiss_recovery({"arm_cleared": True, "bed_cleared": True}))
    assert r["pending"] is False and r["freed_slots"] == ["1-1"]
    assert reserviert() == ["free", "done", "locked"]
    assert autofarm.rack_store.load()["slots"]["1-1"].get("file_name") is None    # kein alter Name im freien Fach
    assert not autofarm._farm.get("_hand_plate")


def test_liegt_noch_ein_druck_im_drucker_bleibt_das_fach_reserviert(reserviert):
    r = asyncio.run(autofarm.dismiss_recovery({"arm_cleared": True, "bed_cleared": False}))
    assert r["pending"] is True
    assert reserviert() == ["printing", "done", "locked"]


def test_offenes_einlagern_sperrt_das_fach(reserviert):
    autofarm._farm["_storing"] = "1-1"
    assert autofarm._end_recovery() == []
    assert reserviert() == ["locked", "done", "locked"]


@pytest.mark.parametrize("greifer", ["printed", "unknown"])
def test_fertiger_druck_vom_greifer_genommen_sperrt_das_fach(reserviert, greifer):
    """Er kann von Hand genau ins reservierte Fach gekommen sein."""
    autofarm._farm["arm"] = {"holding": greifer, "from": "", "job_id": 1}
    asyncio.run(autofarm.dismiss_recovery({"arm_cleared": True, "bed_cleared": True}))
    assert reserviert() == ["locked", "done", "locked"]


def test_karte_bestaetigt_beides_leer(reserviert):
    autofarm._farm["bed"] = "empty"
    assert autofarm._after_handgriff() == ["1-1"]
    assert reserviert() == ["free", "done", "locked"]


def test_leere_platte_im_drucker_sperrt_nichts(reserviert):
    """Absturz beim Einlegen: Am Greifer hing sicher kein Druck."""
    autofarm._farm.update(arm={"holding": "unknown", "from": "", "job_id": 1}, bed="plate")
    asyncio.run(autofarm.dismiss_recovery({"arm_cleared": True, "bed_cleared": True}))
    assert reserviert() == ["free", "done", "locked"]


@pytest.mark.parametrize("fach, marke, danach", [("1-4", False, "locked"), ("1-4", True, "free")])
def test_unterbrochenes_zuruecklegen_wird_nachtraeglich_gesperrt(reserviert, fach, marke, danach):
    with autofarm.rack_store.edit() as d:
        d["slots"][fach].update(status="free", empty_plate=marke)
    autofarm._farm["_storing"] = fach
    autofarm._end_recovery()
    assert autofarm.rack_store.load()["slots"][fach]["status"] == danach
    assert not autofarm._farm.get("_storing")


@pytest.mark.parametrize("greifer, bett, laeuft, danach", [
    ("printed", "empty", False, "locked"),      # nach Stopp
    ("printed", "empty", True, "locked"),       # in der Pause
    ("unknown", "empty", True, "locked"),
    ("none", "printing", False, "free"),        # Einmessen neben einem Direktdruck
    ("none", "empty", False, "free")])          # Einmessen mit leerer Platte
@pytest.mark.parametrize("script, kind, slot", [("G1 Y10", "store", "1-4"),
                                                ("STORE_TO_RACK RACK=1 SLOT=4", None, None),
                                                ("STORE_TO_SLOT_4", None, None)])
def test_von_hand_abgelegter_druck_sperrt_das_zielfach(reserviert, monkeypatch, greifer, bett, laeuft, danach,
                                                       script, kind, slot):
    from app.routers import control

    class Arm:
        ip_address, port, is_active = "arm.invalid", 7125, True

    async def feuer(_url, _script, expect=None, book=None):
        if book:
            book()
        return False
    monkeypatch.setattr(control, "_klipper", lambda *a, **k: Arm())
    monkeypatch.setattr(control, "_fire_moonraker_script", feuer)
    monkeypatch.setattr(control, "_mirror_for_device", lambda s: s)
    autofarm._farm.update(arm={"holding": greifer, "from": "", "job_id": 1}, bed=bett,
                          running=laeuft, paused=laeuft, recovery=None)
    monkeypatch.setitem(autofarm._farm, "bed_print", {"direct": True} if bett == "printing" else None)
    asyncio.run(control._send_script(None, script, kind, slot))
    assert autofarm.rack_store.load()["slots"]["1-4"]["status"] == danach
    assert reserviert() == ["printing", "done", "locked"]


@pytest.fixture
def hand(reserviert, monkeypatch):
    from app.routers import control

    class Arm:
        ip_address, port, is_active = "arm.invalid", 7125, True
    gesendet = []

    async def feuer(_url, script, expect=None, book=None):
        if book:
            book()                               # wie echt: unmittelbar vor dem Senden
        gesendet.append(script)
        return False
    monkeypatch.setattr(control, "_klipper", lambda *a, **k: Arm())
    monkeypatch.setattr(control, "_fire_moonraker_script", feuer)
    for k, v in (("jobs", []), ("_bed_load", None), ("bed_print", None), ("plate_after", None)):
        monkeypatch.setitem(autofarm._farm, k, v)
    autofarm._farm.update(recovery=None, _hand_plate=False)
    return lambda *a: asyncio.run(control._send_script(None, *a)), gesendet


def test_ausgeworfen_bett_bestaetigt_dann_abgelegt(hand):
    """Zwischen Auswerfen und Ablegen meldet jemand das Bett als leer (das stimmt ja)."""
    fahre, _ = hand
    autofarm._farm.update(bed="printed", _bed_load={"job": 7, "mm": 80.0},
                          jobs=[{"id": 7, "status": "error", "print_height_mm": 80.0, "height_exact": True}])
    fahre("G1 Y10", "eject")
    assert autofarm._farm["arm"]["holding"] == "unknown"
    autofarm._set_bed("empty")
    assert autofarm._plate_left()                   # die Farm startet so nicht
    fahre("G1 Y10", "store", "1-4")
    fach = autofarm.rack_store.load()["slots"]["1-4"]
    assert fach["status"] == "locked" and fach["object_height_mm"] == 80


def test_unbekannte_hoehe_gilt_nicht_als_null(hand):
    fahre, _ = hand
    autofarm._farm["arm"] = {"holding": "printed", "from": "", "job_id": 99}
    fahre("G1 Y10", "store", "1-4")
    assert autofarm.rack_store.load()["slots"]["1-4"]["object_height_mm"] == autofarm.end_limit_mm() > 0


def test_ohne_regalnummer_gelten_erstes_und_letztes_regal(hand):
    fahre, _ = hand
    autofarm.rack_store.save(autofarm.rack_store.default_data(3, 6))
    autofarm._farm["arm"] = {"holding": "printed", "from": "", "job_id": 1}
    fahre("STORE_TO_SLOT_4")
    slots = autofarm.rack_store.load()["slots"]
    assert [k for k, s in slots.items() if s["status"] == "locked"] == ["1-4", "3-4"]


def test_unlesbares_regal_haelt_die_handfahrt_auf(hand):
    fahre, gesendet = hand
    autofarm._farm["arm"] = {"holding": "printed", "from": "", "job_id": 1}
    with open(autofarm.rack_store.SLOTS_PATH, "w", encoding="utf-8") as f:
        f.write("{kaputt")
    with pytest.raises(storage.BrokenFile):
        fahre("G1 Y10", "store", "1-4")
    assert gesendet == []


@pytest.mark.parametrize("load, bed_job, danach", [
    ({"job": 7, "mm": 80.0}, None, "locked"), (None, 7, "locked"),
    (None, None, "locked")])        # Stand einer älteren Version: unbekannt, wessen Druck es ist
def test_farmdruck_im_drucker_mit_pfeiltasten_geholt(hand, monkeypatch, load, bed_job, danach):
    """Der Griff ging an Printloom vorbei; nur beim Direktdruck wird nichts gesperrt."""
    fahre, _ = hand
    autofarm._farm.update(bed="printed", _bed_load=load)
    monkeypatch.setitem(autofarm._farm, "_bed_job", bed_job)
    fahre("G1 Y10", "store", "1-4")
    assert autofarm.rack_store.load()["slots"]["1-4"]["status"] == danach


def test_hoehe_eines_anderen_drucks_zaehlt_nicht(hand):
    fahre, _ = hand
    autofarm._farm.update(arm={"holding": "printed", "from": "", "job_id": 1},
                          _bed_load={"job": 2, "mm": 5.0}, bed_print={"height_mm": 5.0})
    fahre("G1 Y10", "store", "1-4")
    assert autofarm.rack_store.load()["slots"]["1-4"]["object_height_mm"] == autofarm.end_limit_mm()


def test_sperre_nicht_speicherbar_dann_keine_fahrt(hand, monkeypatch):
    fahre, gesendet = hand
    autofarm._farm["arm"] = {"holding": "printed", "from": "", "job_id": 1}

    def voll(*_a, **_k):
        raise OSError("voll")
    monkeypatch.setattr(autofarm.rack_store, "update_slot", voll)
    with pytest.raises(autofarm.HTTPException) as e:
        fahre("G1 Y10", "store", "1-4")
    assert e.value.status_code == 507 and gesendet == []


def test_abgelehnte_handfahrt_sperrt_nichts(hand, monkeypatch):
    """Notaus oder laufende Farm: erst ablehnen, dann buchen."""
    from app.routers import control
    fahre, gesendet = hand
    autofarm._farm["arm"] = {"holding": "printed", "from": "", "job_id": 1}

    def notaus(*_a, **_k):
        raise autofarm.HTTPException(409, "Notaus")
    monkeypatch.setattr(control, "_klipper", notaus)
    with pytest.raises(autofarm.HTTPException):
        fahre("G1 Y10", None, "1-4", True)
    assert autofarm.rack_store.load()["slots"]["1-4"]["status"] == "free" and gesendet == []


# ── Direktdruck nach einem Farmlauf ──────────────────────────────────────────
@pytest.fixture
def direktdruck(hand, monkeypatch):
    """Der 20-mm-Druck des Auftrags 7 lag im Drucker; danach startet jemand direkt."""
    from types import SimpleNamespace
    from app.routers import printer
    monkeypatch.setitem(autofarm._farm, "_bed_job", None)
    autofarm._farm.update(running=False, paused=False, arm=dict(autofarm._ARM_EMPTY), bed="printed",
                          _bed_load={"job": 7, "mm": 20.0},
                          jobs=[{"id": 7, "status": "error", "print_height_mm": 20.0, "height_exact": True}])
    return hand[0], lambda mm: printer._book_direct_print(SimpleNamespace(id=1), "hoch.3mf", mm)


@pytest.mark.parametrize("bestaetigt", [True, False])
def test_direktdruck_erbt_nicht_die_hoehe_des_farmdrucks(direktdruck, bestaetigt):
    fahre, drucke = direktdruck
    if bestaetigt:
        asyncio.run(autofarm.dismiss_recovery({"arm_cleared": True, "bed_cleared": True}))
    drucke(130.0)
    assert autofarm._bed_job() is None
    fahre("G1 Y10", "eject")
    fahre("G1 Y10", "store", "1-4")
    fach = autofarm.rack_store.load()["slots"]["1-4"]
    assert fach["status"] == "locked" and fach["object_height_mm"] >= 130


def test_direktdruck_mit_pfeiltasten_sperrt_weiter_nichts(direktdruck):
    fahre, drucke = direktdruck
    asyncio.run(autofarm.dismiss_recovery({"arm_cleared": True, "bed_cleared": True}))
    drucke(30.0)
    fahre("G1 Y10", "store", "1-4")
    assert autofarm.rack_store.load()["slots"]["1-4"]["status"] == "free"


@pytest.mark.parametrize("bett", ["printed", "printing"])
@pytest.mark.parametrize("load, nummer", [({"job": 7, "mm": 20.0}, None), (None, 7)])
def test_abgelehnter_direktdruck_laesst_den_farmdruck_vermerkt(direktdruck, state, bett, load, nummer):
    _, drucke = direktdruck
    autofarm._farm.update(bed=bett, _bed_load=load, _bed_job=nummer)
    drucke(130.0)()                      # der Drucker lehnt ab: zurücknehmen
    assert autofarm._farm["bed"] == bett and autofarm._bed_job() == 7
    assert _saved(state)["bed_job_id"] == 7 and _saved(state)["bed"] == bett


@pytest.mark.parametrize("weg", ["direkt", "ki"])
def test_volle_platte_laesst_den_farmdruck_vermerkt(direktdruck, monkeypatch, weg):
    _, drucke = direktdruck
    autofarm._farm.update(_bed_load=None, _bed_job=7)

    def voll(*_a, **_k):
        raise OSError("voll")
    monkeypatch.setattr(storage, "write_json", voll)
    with pytest.raises(autofarm.HTTPException) as e:
        drucke(130.0) if weg == "direkt" else autofarm.confirm_plate_by_ai(None, lambda: 1)
    assert e.value.status_code == 507
    assert autofarm._farm["bed"] == "printed" and autofarm._bed_job() == 7


@pytest.mark.parametrize("script", ["STORE_TO_RACK", "STORE_TO_RACK RACK=1", "STORE_TO_RACK SLOT=4\nSTORE_TO_RACK"])
def test_ablegen_ohne_ziel_mit_druck_am_greifer_faehrt_nicht(hand, script):
    fahre, gesendet = hand
    autofarm._farm["arm"] = {"holding": "printed", "from": "", "job_id": 1}
    with pytest.raises(autofarm.HTTPException) as e:
        fahre(script)
    assert e.value.status_code == 409 and gesendet == []
    autofarm._farm.update(arm=dict(autofarm._ARM_EMPTY), bed="empty")
    fahre(script)                        # ohne Druck bleibt alles wie bisher
    assert len(gesendet) == 1


def test_direktdruck_auf_unbestaetigtem_bett_sperrt_beim_ablegen(direktdruck):
    """Zwei Drucker, ein Bett-Vermerk: Der Farmdruck liegt weiter im ersten. Auch ein zweiter
    Direktdruck macht ihn nicht vergessen."""
    fahre, drucke = direktdruck
    drucke(30.0)
    drucke(30.0)
    fahre("G1 Y10", "store", "1-4")
    fach = autofarm.rack_store.load()["slots"]["1-4"]
    assert fach["status"] == "locked" and fach["object_height_mm"] == autofarm.end_limit_mm()


def test_ruecknahme_laesst_eine_spaetere_buchung_stehen(direktdruck):
    _, drucke = direktdruck
    asyncio.run(autofarm.dismiss_recovery({"arm_cleared": True, "bed_cleared": True}))
    zurueck = drucke(30.0)              # Drucker A antwortet noch nicht
    drucke(40.0)                        # inzwischen startet Drucker B
    zurueck()                           # A lehnt ab
    assert autofarm._farm["bed"] == "printing"
