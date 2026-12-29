"""Störungen im laufenden Zyklus gegen die simulierte Anlage (farm_simulator): volle Platte,
Umbuchen von Hand, Drucker-Neustart, kaputte Dateien, Notaus beim Fortsetzen."""
import asyncio
import json

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af  # noqa: E402
from app.services import rack_store, storage  # noqa: E402
from farm_simulator import api, SCHLAF, bis, ende, faecher, farm, fertig, jobs, regal, start  # noqa: E402,F401


def lauf(coro):
    return asyncio.run(asyncio.wait_for(coro, 40))


@pytest.mark.parametrize("magazin", [True, False])
def test_drei_drucke_ohne_stoerung(farm, magazin):
    regal(farm, magazin)
    jobs(3)

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(lambda: fertig() or af._farm["paused"])
            assert not af._farm["paused"], af._farm["error"]
            await ende(c)
    lauf(ablauf())
    assert farm.verstoesse == [] and len(farm.starts) == 3
    assert list(farm.faecher.values()).count("druck") == 3


# ── Volle Platte ─────────────────────────────────────────────────────────────

def _platte_voll(monkeypatch, wenn):
    echt = storage._write_unlocked

    def schreiben(path, data):
        if wenn(path):
            raise OSError(28, "No space left on device", path)
        return echt(path, data)
    monkeypatch.setattr(storage, "_write_unlocked", schreiben)


def test_volle_platte_beim_einlagern_vergisst_die_platte_nicht(farm, monkeypatch):
    """Das Buchen nach dem Einlagern scheitert, der Nutzer schafft Platz und setzt fort."""
    regal(farm)
    jobs(2)
    voll = {"an": False}
    _platte_voll(monkeypatch, lambda p: voll["an"])

    async def vor(name):
        if name.startswith("Store rack"):
            voll["an"] = True
    farm.vor_fahrt = vor

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(lambda: af._farm["paused"] and af._farm["jobs"][0]["status"] == "done")
            farm.vor_fahrt, voll["an"] = None, False
            assert (await c.post("/api/autofarm/pause", json={"paused": False})).status_code == 200
            assert await bis(lambda: fertig() or af._farm["paused"])
            nach_fortsetzen = {k: v["status"] for k, v in faecher().items() if v["status"] != "free"}
            await ende(c)
            nach_stopp = {k: v["status"] for k, v in faecher().items() if v["status"] != "free"}
            jobs(1)
            assert (await start(c)).status_code == 200
            await bis(lambda: fertig() or af._farm["paused"])
            await ende(c)
            return nach_stopp
    nach_stopp = lauf(ablauf())
    assert farm.verstoesse == [], farm.verstoesse
    assert set(nach_stopp) == {"1-1", "1-2"}


@pytest.mark.parametrize("magazin", [True, False])
def test_volle_platte_beim_griff_zaehlt_die_platte_trotzdem(farm, monkeypatch, magazin):
    """Nur während des Griffs kein Platz: Der Bestand wird nicht nachgezogen."""
    regal(farm, magazin)
    if magazin:
        with rack_store.edit() as d:
            d["magazine_counts"] = [1, 0]
        farm.magazin = {1: 1, 2: 0}
    else:
        with rack_store.edit() as d:
            d["slots"]["2-2"]["empty_plate"] = d["slots"]["2-3"]["empty_plate"] = False
        farm.faecher = {"2-1": "leer"}
    jobs(2)
    voll = {"an": False}
    _platte_voll(monkeypatch, lambda p: voll["an"])

    async def vor(name):
        voll["an"] = name.startswith("Grab rack")
    farm.vor_fahrt = vor

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            await bis(lambda: fertig() or af._farm["paused"])
            await ende(c)
    lauf(ablauf())
    assert farm.verstoesse == [], farm.verstoesse


# ── Von Hand umgebucht ───────────────────────────────────────────────────────

@pytest.mark.parametrize("magazin", [True, False])
def test_reserviertes_fach_leeren_erfindet_keine_leere_platte(farm, magazin):
    """Im Regal ✕ am Fach „Druckt", während der Druck noch läuft: Dort liegt noch nichts."""
    regal(farm, magazin)
    jobs(1)
    farm.druckt = 10 ** 6

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(lambda: faecher()["1-1"]["status"] == "printing")
            vorher = rack_store.load()
            r = await c.put("/api/rack-manager/slots/1-1", json={"status": "free", "file_name": None})
            nachher = rack_store.load()
            await ende(c)
            return r.status_code, vorher, nachher
    code, vorher, nachher = lauf(ablauf())
    assert nachher["magazine_counts"] == vorher["magazine_counts"], (code, nachher["magazine_counts"], farm.magazin)
    assert nachher["slots"]["1-1"]["empty_plate"] is False


@pytest.mark.parametrize("body", [{"status": "locked"}, {"status": "done"}, {"empty_plate": True}])
def test_fach_ueber_dem_reservierten_belegt(farm, body):
    """Ein 120-mm-Druck reserviert 1-1 bis 1-3. Während des Drucks legt jemand etwas in 1-2 und
    markiert das Fach. Der Arm darf dann nicht mehr dort einlagern."""
    regal(farm, magazin=False)
    jobs(1, hoehe=120.0)
    farm.boeden, farm.druckt = 3, 10 ** 6

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(lambda: faecher()["1-1"]["status"] == "printing")
            r = await c.put("/api/rack-manager/slots/1-2", json=body)
            if r.status_code == 200:
                farm.faecher["1-2"] = "von Hand"
            farm.druckt = 0
            await bis(lambda: fertig() or af._farm["paused"])
            await ende(c)
    lauf(ablauf())
    assert farm.verstoesse == [], farm.verstoesse


# ── Drucker neu gestartet, anderer Zustand ───────────────────────────────────

def _nach_neustart(farm, pct, magazin=True):
    regal(farm, magazin)
    jobs(1)
    farm.druckt = 10 ** 6
    lage = {"n": 0}

    def status(d):
        if d["state"] == "RUNNING":
            lage["n"] += 1
            if lage["n"] > 4:                 # Strom weg und wieder da: Leerlauf, 0 %
                return {"gcode_state": "IDLE", "mc_percent": 0, "mc_remaining_time": 0,
                        "subtask_name": "", "bed_temper": 25.0, "hms": []}
            return {"gcode_state": "RUNNING", "mc_percent": pct, "mc_remaining_time": 30,
                    "total_layer_num": 100, "subtask_name": d["name"], "bed_temper": 60.0, "hms": []}
        return None
    farm.status_hook = status
    return lage


def test_drucker_neu_gestartet_haelt_die_farm_an(farm):
    lage = _nach_neustart(farm, 50)

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            gemerkt = await bis(lambda: af._farm["paused"] or af._farm["error"] or farm.push or fertig()
                                or lage["n"] > 400, 20)
            bild = (af._farm["paused"], af._farm["error"], list(farm.push), fertig())
            await ende(c)
            return bild
    pausiert, fehler, push, zu_ende = lauf(ablauf())
    assert pausiert or fehler or push or zu_ende, f"{lage['n']} Abfragen im Leerlauf ohne jede Meldung"


def test_drucker_neu_gestartet_kurz_vor_schluss_wirft_nicht_aus(farm):
    _nach_neustart(farm, 92)

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            await bis(lambda: af._farm["paused"] or fertig() or any("Removing" in f for f in farm.fahrten))
            await ende(c)
    lauf(ablauf())
    assert not any("Removing" in f for f in farm.fahrten), "unfertiger Druck (92 %) ausgeworfen"


# ── Kaputte Dateien im Lauf ──────────────────────────────────────────────────

@pytest.mark.parametrize("inhalt", ["", "{\"operating_hours_enabled\": tr", "[]", "null"])
def test_kaputte_einstellungen_behalten_die_alten(farm, inhalt):
    import os
    ok = {**storage.read_json(af.SETTINGS_PATH), "operating_hours_enabled": True,
          "error_strategy": {"print_failed": "stop"}}
    storage.write_json(af.SETTINGS_PATH, ok)
    af._refresh_live_settings()
    assert af._farm["operating_hours_enabled"] is True and af._estrat("print_failed") == "stop"
    with open(af.SETTINGS_PATH, "w") as f:
        f.write(inhalt)
    os.utime(af.SETTINGS_PATH, (1, 1))
    af._refresh_live_settings()
    assert af._farm["operating_hours_enabled"] is True, "Betriebszeiten still aufgehoben"
    assert af._estrat("print_failed") == "stop"


@pytest.mark.parametrize("inhalt", ["", "{\"running\": tr", "[]", "null", "\u0000" * 64,
                                    json.dumps({"running": True, "arm": ["x"], "bed": "printed"}),
                                    json.dumps({"running": True, "arm": {"holding": "voll"}, "bed": 7})])
def test_kaputter_laufzustand_ist_nicht_leer(farm, inhalt):
    """farm_state.json da, aber unlesbar: unbekannt ist nicht leer."""
    regal(farm)
    with open(af.STATE_PATH, "w") as f:
        f.write(inhalt)
    af._farm.update(recovery=None, bed="empty", arm=dict(af._ARM_EMPTY), needs_home=False)
    af._init_recovery()

    async def ablauf():
        jobs(1)
        async with api() as c:
            r = await start(c)
            await ende(c)
            return r
    r = lauf(ablauf())
    assert r.status_code == 409, f"Start {r.status_code}, obwohl der letzte Stand unlesbar ist"


def test_referenz_verlust_uebersteht_den_neustart(farm):
    """Hänger ohne Platte, Farm gestoppt, App neu gestartet: Die Lage bleibt unbekannt."""
    af._farm.update(needs_home=True)
    af._clear_state()
    af._farm.update(needs_home=False, recovery=None)
    af._init_recovery()
    assert af._farm["needs_home"] is True


def test_pause_eines_menschen_uebersteht_ki_stopp_und_neustart(farm):
    regal(farm)
    jobs(1)

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            await c.post("/api/autofarm/pause", json={"paused": True, "by": "user"})
            await c.post("/api/autofarm/stop", json={"by": "ai"})
            assert await bis(lambda: not af._farm["running"])
            assert (await start(c, by="ai")).status_code == 409
            sauber = not af._plate_left()
            af._farm.update(paused_by=None, recovery=None)     # Neustart: nur die Datei bleibt
            af._init_recovery()
            r = await start(c, by="ai")
            await ende(c)
            return sauber, r.status_code, r.text[:200]
    sauber, code, text = lauf(ablauf())
    assert code == 409, (sauber, code, text)


def test_datei_kurz_von_anderem_programm_geoeffnet(farm):
    """Windows: Virenscanner oder Sicherung hält rack_slots.json während des Griffs offen. Dann
    scheitert os.replace. Kein Nachbau, die Datei ist wirklich geöffnet."""
    import sys
    if sys.platform != "win32":
        pytest.skip("os.replace auf offene Dateien scheitert nur unter Windows")
    regal(farm)
    with rack_store.edit() as d:
        d["magazine_counts"] = [1, 0]
    farm.magazin = {1: 1, 2: 0}
    jobs(2)
    offen = []

    async def vor(name):
        while offen:
            offen.pop().close()
        if name.startswith("Grab rack"):
            offen.append(open(rack_store.SLOTS_PATH, "rb"))
    farm.vor_fahrt = vor

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            await bis(lambda: fertig() or af._farm["paused"])
            await ende(c)
    lauf(ablauf())
    assert farm.verstoesse == [], farm.verstoesse


def test_volle_platte_bis_zur_pause(farm, monkeypatch):
    """Voll vom Griff an, bis die Farm anhält. Dann schafft der Nutzer Platz und setzt fort."""
    regal(farm)
    with rack_store.edit() as d:
        d["magazine_counts"] = [1, 0]
    farm.magazin = {1: 1, 2: 0}
    jobs(2)
    voll = {"an": False}
    _platte_voll(monkeypatch, lambda p: voll["an"])

    async def vor(name):
        if name.startswith("Grab rack"):
            voll["an"], farm.vor_fahrt = True, None
    farm.vor_fahrt = vor

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(lambda: af._farm["paused"])
            voll["an"] = False
            await c.post("/api/autofarm/pause", json={"paused": False})
            await bis(lambda: fertig() or af._farm["paused"])
            await ende(c)
    lauf(ablauf())
    assert farm.verstoesse == [], farm.verstoesse


def test_nach_absturz_stehengebliebene_reservierung_leeren(farm):
    """Nach einem Absturz im Druck bleibt das Fach „Druckt". Der Nutzer räumt den Drucker, bestätigt
    und stellt das Fach auf leer. Danach druckt die Farm weiter."""
    regal(farm)
    with rack_store.edit() as d:
        d["slots"]["1-1"]["status"] = "printing"
        d["magazine_counts"] = [1, 0]
    farm.magazin = {1: 1, 2: 0}
    jobs(2)

    async def ablauf():
        async with api() as c:
            r = await c.put("/api/rack-manager/slots/1-1", json={"status": "free", "file_name": None})
            assert r.status_code == 200
            assert (await start(c)).status_code == 200
            await bis(lambda: fertig() or af._farm["paused"])
            await ende(c)
    lauf(ablauf())
    assert farm.verstoesse == [], farm.verstoesse


def test_u1_neu_gestartet_haelt_die_farm_an(farm, monkeypatch):
    """Dasselbe am Snapmaker U1 mit der echten Form: nach dem Neustart meldet Klipper „standby"."""
    from app.services import moonraker_printer as mp
    from test_snapmaker_u1 import u1_status
    st = u1_status("standby")
    st["idle_timeout"] = {"state": "Idle"}
    telegramm = mp.farm_print_status(mp.normalize(st))
    lage = _nach_neustart(farm, 50)
    echt = farm.status_hook
    farm.status_hook = lambda d: (telegramm if lage["n"] >= 4 and d["state"] == "RUNNING" and echt(d)
                                  else echt(d))

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            await bis(lambda: af._farm["paused"] or af._farm["error"] or farm.push or fertig()
                      or lage["n"] > 400, 20)
            bild = (af._farm["paused"], af._farm["error"], list(farm.push), fertig())
            await ende(c)
            return bild
    assert any(lauf(ablauf())), (telegramm["gcode_state"], telegramm["mc_percent"], lage)


def test_fortsetzen_kurz_vor_dem_notaus_setzt_den_druck_nicht_fort(farm, monkeypatch):
    """„Fortsetzen" wartet noch auf die Verbindung zum Drucker, da kommt der Notaus. Danach darf der
    Drucker nicht weiterdrucken."""
    import time

    from app.services import bambu_manager as bm
    regal(farm)
    jobs(1)
    farm.druckt = 10 ** 6

    def langsam(d, cmd):
        if cmd == "resume":
            time.sleep(0.3)                    # ensure() wartet bis zu 6 s auf den Wiederaufbau
        return farm.cmd(cmd)
    monkeypatch.setattr(bm, "print_command", langsam)

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(lambda: farm.drucker["state"] == "RUNNING")
            await c.post("/api/autofarm/pause", json={"paused": True})
            weiter = asyncio.ensure_future(c.post("/api/autofarm/pause", json={"paused": False}))
            await SCHLAF(0.05)
            await c.post("/api/control/emergency-stop")
            await weiter
            await SCHLAF(0.05)
            return farm.drucker["state"], farm.cmds
    zustand, befehle = asyncio.run(asyncio.wait_for(ablauf(), 30))
    assert zustand != "RUNNING", f"Drucker druckt nach dem Notaus weiter: {befehle}"


def test_start_ohne_speicherbaren_zustand_abgelehnt(farm, monkeypatch):
    regal(farm)
    jobs(1)
    _platte_voll(monkeypatch, lambda p: p == af.STATE_PATH)

    async def ablauf():
        async with api() as c:
            return await start(c)
    r = lauf(ablauf())
    assert r.status_code == 507 and farm.fahrten == [] and not af._farm["running"]


def test_nichts_faehrt_solange_der_zustand_nicht_gespeichert_ist(farm, monkeypatch):
    """Voll ab dem Einlegen: Vor der nächsten Fahrt hält die Farm an, nach dem Aufräumen geht es weiter."""
    regal(farm)
    jobs(1)
    voll = {"an": False}
    _platte_voll(monkeypatch, lambda p: voll["an"] and p == af.STATE_PATH)

    async def vor(name):
        if name.startswith("Moving"):
            voll["an"] = True
    farm.vor_fahrt = vor

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(lambda: af._farm["paused"])
            stand = (af._farm["error_class"], farm.fahrten[-1])
            farm.vor_fahrt, voll["an"] = None, False
            await c.post("/api/autofarm/pause", json={"paused": False})
            assert await bis(lambda: fertig() or af._farm["paused"])
            assert not af._farm["paused"], af._farm["error"]
            await ende(c)
            return stand
    klasse, letzte = lauf(ablauf())
    assert klasse == "file_broken" and letzte.startswith("Moving")
    assert farm.verstoesse == [] and farm.faecher == {"1-1": "druck"}


@pytest.mark.parametrize("weiter", ["RUNNING", "IDLE"])
def test_nach_unterbrochenem_druck_entscheidet_der_mensch(farm, monkeypatch, weiter):
    """Drucker neu gestartet, der Nutzer sieht nach und setzt fort: Läuft der Druck weiter, wird er
    normal fertig. Bleibt der Drucker im Leerlauf, gilt die Strategie für gescheiterte Drucke."""
    _nach_neustart(farm, 50)
    monkeypatch.setattr(af, "_estrat", lambda key: "eject")

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(lambda: af._farm["paused"])
            klasse, starts = af._farm["error_class"], len(farm.starts)
            if weiter == "RUNNING":
                farm.status_hook, farm.druckt = None, farm.drucker["polls"] + 3
            else:
                farm.drucker["state"] = "IDLE"            # leer und 0 %, wie nach dem Einschalten
                farm.status_hook = lambda d: {"gcode_state": "IDLE", "mc_percent": 0, "subtask_name": "",
                                              "mc_remaining_time": 0, "bed_temper": 25.0, "hms": []}
            await c.post("/api/autofarm/pause", json={"paused": False})
            assert await bis(lambda: fertig() or af._farm["paused"]), af._farm["log"][:3]
            assert not af._farm["paused"], af._farm["error"]
            await ende(c)
            ergebnis = storage.read_json(af.COMPLETED_PATH)[0]["status"]
            return klasse, len(farm.starts) - starts, ergebnis
    assert lauf(ablauf()) == ("print_lost", 0, "done" if weiter == "RUNNING" else "ejected")
    assert farm.verstoesse == [] and farm.faecher == {"1-1": "druck"}


def test_neuer_versuch_erbt_nichts_vom_alten(farm, monkeypatch):
    """Druck bei 100 % gescheitert, der Nutzer setzt fort (neuer Versuch). Der Drucker meldet nach dem
    Senden erst noch Leerlauf: Das ist weder „fertig“ noch „unterbrochen“."""
    regal(farm)
    jobs(1)
    monkeypatch.setattr(af, "_estrat", lambda key: "pause")
    lage = {"n": 0}

    def status(d):
        if len(farm.starts) > 1:
            lage["n"] += 1
            if lage["n"] > 2:
                return None
            return {"gcode_state": "IDLE", "mc_percent": 0, "mc_remaining_time": 0, "hms": []}
        if d["state"] not in ("PREPARE", "RUNNING"):
            return None
        lage["alt"] = lage.get("alt", 0) + 1
        return {"gcode_state": "RUNNING" if lage["alt"] < 3 else "FAILED", "mc_percent": 100,
                "mc_remaining_time": 1, "total_layer_num": 100, "subtask_name": d["name"], "hms": []}
    farm.status_hook = status

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(lambda: af._farm["paused"])
            assert af._farm["error_class"] == "print_failed"
            farm.bett, farm.drucker["state"] = "leer", "IDLE"      # der Nutzer räumt die Platte frei
            r = await c.post("/api/autofarm/recovery-action",
                             json={"action": "plate_clean", "error_class": "print_failed"})
            assert r.status_code == 200, r.text
            assert await bis(lambda: fertig() or af._farm["paused"])
            assert not af._farm["paused"], af._farm["error"]
            await ende(c)
    lauf(ablauf())
    assert farm.verstoesse == [] and farm.faecher == {"1-1": "druck"} and lage["n"] > 2


def test_groebere_hoehe_sperrt_das_gewaehlte_fach_nicht(farm):
    """Unter dem Magazin zählt die Höhe, mit der das Fach gewählt wurde."""
    regal(farm)
    with rack_store.edit() as d:
        d["slots"]["1-6"]["status"] = "printing"
    job = {"slot": "1-6", "object_height_mm": 48.0, "reserved_height_mm": 20.0}
    assert af._blocked_above(job) is None
    assert af._blocked_above({**job, "reserved_height_mm": 48.0}) == "1-7"


def test_ungespeichertes_einlagern_sperrt_das_fach_nach_neustart(farm, monkeypatch):
    """Nur die Regal-Datei ist gesperrt. Startet die App neu, bevor nachgeholt wurde, bleibt das Fach zu."""
    regal(farm)
    jobs(1)
    voll = {"an": False}
    _platte_voll(monkeypatch, lambda p: voll["an"] and p == rack_store.SLOTS_PATH)

    async def vor(name):
        voll["an"] = voll["an"] or name.startswith("Store rack")
    farm.vor_fahrt = vor

    async def ablauf():
        async with api() as c:
            assert (await start(c)).status_code == 200
            assert await bis(lambda: af._farm["paused"])
            r = await c.put("/api/rack-manager/slots/1-2", json={"status": "locked"})
            await ende(c)
            return r.status_code
    assert lauf(ablauf()) == 507
    for gesperrt in (True, False):                # erst startet sie bei weiter gesperrter Datei
        voll["an"] = gesperrt
        for key in ("_rack_todo", "_storing"):                # Neustart: nur die Dateien bleiben
            af._farm.pop(key, None)
        af._init_recovery()
        af._lock_interrupted_store()
        af._persist_state()
    assert farm.faecher == {"1-1": "druck"} and faecher()["1-1"]["status"] == "locked"


def test_ungespeichertes_zuruecklegen_sperrt_das_fach_nach_neustart(farm, monkeypatch):
    """Die leere Platte liegt wieder im Fach, aber das Regal ließ sich nicht speichern."""
    regal(farm, magazin=False)
    with rack_store.edit() as d:
        d["slots"]["2-3"]["empty_plate"] = False
    farm.faecher.pop("2-3")
    farm.arm = "leer"
    af._farm["arm"] = {"holding": "empty", "from": "2-3", "job_id": None}
    monkeypatch.setattr(af, "_return_target", lambda: ("2-3", None))
    voll = {"an": True}
    _platte_voll(monkeypatch, lambda p: voll["an"] and p == rack_store.SLOTS_PATH)
    lauf(af._return_plate())
    assert farm.faecher["2-3"] == "leer" and storage.read_json(af.STATE_PATH)["storing"] == "2-3"
    voll["an"] = False
    for key in ("_rack_todo", "_storing"):
        af._farm.pop(key, None)
    af._init_recovery()
    af._lock_interrupted_store()
    assert faecher()["2-3"]["status"] == "locked"
