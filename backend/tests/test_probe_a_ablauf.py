"""Belastungsprobe A: Zustand und Ablauf der Farm. Rot heißt: Befund, nicht kaputter Test."""
import asyncio

import pytest

pytest.importorskip("fastapi")

from app.models.models import Device, PrinterType  # noqa: E402
from app.routers import autofarm as af  # noqa: E402
from app.services import print_file, rack_store, storage  # noqa: E402
import farm_simulator  # noqa: E402
from farm_simulator import SCHLAF, api, bis, faecher, farm, fertig, jobs, regal, start  # noqa: E402,F401
from test_farm_laeuft_weiter import (angehalten, druckt, druecke, kann, lauf, neustart,  # noqa: E402
                                     strategie, weiter)

SCHWER = {"attr": 0x03000100, "code": 0x00010001}


def setze(**kw):
    storage.write_json(af.SETTINGS_PATH, {**storage.read_json(af.SETTINGS_PATH, {}), **kw})


def job1():
    return af._farm["jobs"][0]


def status_mit(farm, **anfang):
    """Drucker, dessen Meldung der Test bestimmt (rem, pct, hms); Zustand bleibt, bis er ihn ändert."""
    farm.lage = {"rem": 30, "pct": 50, "hms": [], "flag": 7, **anfang}

    def status(d):
        if d["state"] == "PREPARE":
            d["state"] = "RUNNING"
        d.setdefault("seit", af._time.time())
        fertig_ = d["state"] in ("FINISH", "IDLE")
        return {"gcode_state": d["state"], "mc_percent": farm.lage["pct"] if not fertig_ else farm.lage.get("ende", 100),
                "mc_remaining_time": farm.lage["rem"] if d["state"] == "RUNNING" else 0,
                "total_layer_num": 100, "subtask_name": d["name"], "gcode_start_time": str(int(d["seit"])),
                "bed_temper": 25.0, "hms": farm.lage["hms"], "home_flag": farm.lage["flag"]}
    farm.status_hook = status


async def ruhe(n=80):
    for _ in range(n):
        await SCHLAF(0.004)


# 1 ── Übernehmen kurz vor dem Druckende mit Mindestdruckzeit
def test_uebernommener_druck_wird_nicht_wegen_mindestdruckzeit_abgebrochen(farm):
    regal(farm)
    jobs(1)
    setze(min_print_minutes=10)
    status_mit(farm, rem=60)

    async def ablauf():
        async with api() as c:
            r = await c.post("/api/autofarm/start", json={"bambu_id": 1, "use_ams": False, "poll_interval": 1,
                                                          "min_print_minutes": 10})
            assert r.status_code == 200
            assert await bis(druckt(farm))
            await neustart()
            farm.lage.update(rem=5, pct=95)               # fast fertig
            assert (await c.post("/api/autofarm/recovery/adopt")).status_code == 200
            await ruhe()
            assert "stop" not in farm.cmds, (farm.cmds, job1()["reason"], farm.drucker["state"])
            await farm_simulator.ende(c)
    lauf(ablauf())


# 2 ── Pause eines Menschen am Drucker, KI pausiert und setzt fort
def test_ki_hebt_pause_am_drucker_nicht_auf(farm):
    regal(farm)
    jobs(1)
    status_mit(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            farm.drucker["state"] = "PAUSE"               # ein Mensch drückt am Drucker Pause
            await ruhe(20)
            await c.post("/api/autofarm/pause", json={"paused": True, "by": "ai"})
            r = await c.post("/api/autofarm/pause", json={"paused": False, "by": "ai"})
            stand, cmds = farm.drucker["state"], list(farm.cmds)
            await farm_simulator.ende(c)
            assert stand == "PAUSE", (r.status_code, stand, cmds)
    lauf(ablauf())


# 3 ── Regal voll beim Druckbeginn: überwacht noch jemand den Druck?
@pytest.mark.parametrize("was", ["Selbst-Pause", "schwerer HMS-Fehler", "FAILED"])
def test_volles_regal_schaltet_die_ueberwachung_nicht_ab(farm, monkeypatch, was):
    regal(farm)
    with rack_store.edit() as d:
        for s in d["slots"].values():
            s["status"] = "done"
    jobs(1)
    strategie(print_failed="pause")
    monkeypatch.setattr(af, "SELF_PAUSE_S", 0.0)
    status_mit(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(lambda: af._farm["error_class"] == "no_slot")
            farm.push.clear()
            if was == "Selbst-Pause":
                farm.drucker["state"] = "PAUSE"
            elif was == "FAILED":
                farm.drucker["state"] = "FAILED"
            else:
                farm.lage["hms"] = [SCHWER]
            await ruhe(300)
            push, log, cls = list(farm.push), af._farm["log"][:2], af._farm["error_class"]
            await farm_simulator.ende(c)
            assert push, (cls, log)
    lauf(ablauf())


# 4 ── Regal voll beim Druckbeginn, Strategie „stoppen“ (Einstellungen) bzw. „überspringen“ (ältere Stände)
@pytest.mark.parametrize("wahl", ["stop", "skip"])
def test_regal_voll_laesst_den_druck_nicht_herrenlos_weiterlaufen(farm, wahl):
    """Der Druck läuft unter Aufsicht zu Ende, erst dann gilt die Strategie."""
    regal(farm)
    with rack_store.edit() as d:
        for s in d["slots"].values():
            s["status"] = "done"
    jobs(1)
    strategie(no_slot=wahl)
    status_mit(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(lambda: af._farm["error_class"] == "no_slot")
            await ruhe(60)
            assert job1()["status"] == "printing" and af._farm["running"] and "stop" not in farm.cmds
            farm.drucker["state"] = "FINISH"
            assert await bis(lambda: job1()["status"] == "error")
            assert af._farm["bed"] == "printed" and not any(f.startswith("Removing") for f in farm.fahrten)
            await farm_simulator.ende(c)
    lauf(ablauf())


# 5 ── Neuer Versuch auf sauberer Platte: derselbe schwere Fehler
def test_schwerer_fehler_faellt_auch_im_zweiten_versuch_auf(farm):
    regal(farm)
    jobs(1)
    strategie(print_failed="pause")
    status_mit(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            farm.lage["hms"] = [SCHWER]
            assert await bis(angehalten("hms"))
            farm.drucker["state"] = "FAILED"
            await weiter(c)
            assert await bis(angehalten("print_failed"))
            farm.lage["hms"] = []
            farm.bett = "leer"
            assert (await druecke(c, "plate_clean")).status_code == 200
            assert await bis(lambda: len(farm.starts) == 2 and farm.drucker["state"] == "RUNNING")
            await ruhe(30)
            farm.push.clear()
            farm.lage["hms"] = [SCHWER]                   # derselbe Fehler im neuen Druck
            gemeldet = await bis(angehalten("hms"), 2)
            push = list(farm.push)
            await farm_simulator.ende(c)
            assert gemeldet and push, "Fehler im zweiten Versuch weder gemeldet noch angehalten"
    lauf(ablauf())


# 6 ── „Platte ist sauber“: falsche Spule eingelegt
def test_saubere_platte_prueft_das_filament_vor_dem_senden(farm, monkeypatch):
    regal(farm)
    jobs(1)
    setze(use_ams=True)
    strategie(print_failed="pause")
    status_mit(farm)
    spule = {"typ": "PLA"}

    async def ams(*a, **k):
        return {"ams": [{"id": "0", "tray": [{"id": "0", "tray_type": spule["typ"], "tray_color": "FF0000FF"}]}]}
    monkeypatch.setattr(af.bambu_manager, "fresh_ams", ams)
    monkeypatch.setattr(print_file, "read_filament_info", lambda *a, **k: (["PLA"], ["#FF0000"]))
    monkeypatch.setattr(af.ams_match, "expand_to_slots", lambda m, *a: m)

    async def ablauf():
        async with api() as c:
            r = await c.post("/api/autofarm/start", json={"bambu_id": 1, "use_ams": True, "poll_interval": 1})
            assert r.status_code == 200
            assert await bis(druckt(farm))
            farm.drucker["state"] = "FAILED"
            assert await bis(angehalten("print_failed"))
            farm.bett = "leer"
            spule["typ"] = "PETG"                         # beim Reinigen auch die Spule getauscht
            assert (await druecke(c, "plate_clean")).status_code == 200
            await bis(lambda: len(farm.starts) == 2 or af._farm["paused"], 4)
            await ruhe(20)
            starts, cls = len(farm.starts), af._farm["error_class"]
            zeile = [z for z in af._farm["log"] if "AMS" in z][:2]
            await farm_simulator.ende(c)
            assert starts == 1 and cls == "ams_unmatched", (starts, cls, zeile)
    lauf(ablauf())


# 7 ── Drucker war stromlos (nicht mehr referenziert), Platte wird geborgen
def test_nach_stromausfall_faehrt_der_arm_nicht_zum_unreferenzierten_bett(farm, monkeypatch):
    regal(farm)
    jobs(1)
    schritte = [dict(s) for s in farm_simulator.NEXT]
    at = next(i for i, s in enumerate(schritte) if s["type"] == "wait_print")
    schritte.insert(at + 1, {"type": "bambu_move", "label": "Bett Z200", "z": 200, "feed": 3000})
    storage.write_json(af.SEQ_PATH, {"schema_version": af.SEQ_SCHEMA_VERSION, "seq_new": farm_simulator.NEW,
                                     "seq_next": schritte})
    status_mit(farm, ende=0)
    bett = []
    monkeypatch.setattr(af.printer_link, "send_gcode",
                        lambda d, code: bett.append((code.replace("\n", " "), farm.lage["flag"])) or True)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            farm.lage["flag"], farm.verbindung = 0, (0, 2)      # aus und wieder an
            farm.drucker["state"] = "IDLE"
            assert await bis(angehalten("print_lost"))
            bett.clear()
            farm.fahrten.clear()
            farm.bett = "druck"
            await weiter(c)
            await bis(lambda: fertig() or af._farm["paused"], 4)
            fahrten = list(farm.fahrten)
            await farm_simulator.ende(c)
            assert not any(f.startswith("Removing") for f in fahrten), (bett, fahrten)
    lauf(ablauf())


# 8 ── Betriebszeiten ausgeschaltet, während die Farm auf das Fenster wartet
def test_betriebszeit_ausschalten_weckt_die_wartende_farm(farm):
    regal(farm)
    jobs(1)
    setze(operating_hours_enabled=True,
          operating_schedule=[{"enabled": False, "start": "08:00", "end": "09:00"}] * 7)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(lambda: "Außerhalb der Betriebszeit" in str(af._farm["error"]))
            r = await c.put("/api/autofarm/settings", json={"operating_hours_enabled": False})
            assert r.status_code == 200
            ok = await bis(lambda: bool(farm.starts), 4)
            fehler = af._farm["error"]
            await farm_simulator.ende(c)
            assert ok, f"wartet weiter: {fehler}"
    lauf(ablauf())


# 9 ── Direktdruck und Farmstart gleichzeitig
def test_direktdruck_waehrend_der_startpruefung(farm, monkeypatch):
    """Der Start fragt Arm und Drucker (Sekunden). Kommt dabei ein Direktdruck durch, meldet der
    Drucker noch kurz „frei“."""
    from app.routers import printer
    regal(farm)
    jobs(1)
    status_mit(farm)
    storage.write_json(af.SEQ_PATH, {
        "schema_version": af.SEQ_SCHEMA_VERSION, "seq_next": farm_simulator.NEXT,
        "seq_new": [{"type": "send_homing_file", "label": "Homing", "value": "", "seconds": 180},
                    *farm_simulator.NEW]})
    monkeypatch.setattr(af, "HOMING_3MF_PATH", str(farm.tmp / "homing.3mf"))
    farm.bett = "leer"
    echt, melden = af._assert_arm_idle_for_start, farm.status_hook
    traege = {"n": 0}

    def status(d):
        if traege["n"] > 0:
            traege["n"] -= 1
            return {**(melden({**d, "state": "IDLE"}) or {}), "subtask_name": "", "gcode_state": "IDLE"}
        return melden(d)
    farm.status_hook = status

    async def ablauf():
        async with api() as c:
            async def langsam(*a, **k):
                await echt(*a, **k)
                if farm.starts:
                    return
                db = farm.Session()
                dev = db.query(Device).filter(Device.id == 1).first()
                await printer._assert_may_still_start(db, dev)      # der echte Weg lässt ihn durch
                printer._book_direct_print(dev, "direkt.3mf", 180.0)
                farm.start("direkt.3mf")
                traege["n"] = 3
                db.close()
            monkeypatch.setattr(af, "_assert_arm_idle_for_start", langsam)
            r = await start(c)
            await ruhe(100)
            stand = (r.status_code, af._farm["bed"], farm.starts, farm.fahrten[:4])
            await farm_simulator.ende(c)
            assert r.status_code == 409 and farm.starts == ["direkt.3mf"], stand
    lauf(ablauf())


# 11 ── Nach dem Einlagern räumt jemand das Fach, bevor der Zyklus zu Ende ist
def test_geraeumtes_fach_wird_nicht_nochmal_als_fertig_gebucht(farm):
    regal(farm)
    jobs(1)
    schritte = [*farm_simulator.NEXT, {"type": "macro", "label": "Parken", "value": "PARK_OTTOEJECT", "seconds": 0}]
    storage.write_json(af.SEQ_PATH, {"schema_version": af.SEQ_SCHEMA_VERSION, "seq_new": farm_simulator.NEW,
                                     "seq_next": schritte})
    gemerkt = []

    async def vor(name):
        if name == "PARK_OTTOEJECT" and "druck" in farm.faecher.values() and not gemerkt:
            slot = next(k for k, v in farm.faecher.items() if v == "druck")
            async with api() as c2:
                r = await c2.put(f"/api/rack-manager/slots/{slot}", json={"status": "free"})
            farm.faecher.pop(slot)
            gemerkt.append((slot, r.status_code, faecher()[slot]["status"]))
    farm.vor_fahrt = vor

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(fertig)
            await ruhe(10)
            await farm_simulator.ende(c)
    lauf(ablauf())
    assert gemerkt and gemerkt[0][2] == "free", gemerkt
    assert faecher()[gemerkt[0][0]]["status"] == "free"


# 14 ── Zwei Drucker: Direktdruck auf Drucker 2, während Drucker 1 noch den Farmdruck hat
def test_direktdruck_auf_anderem_drucker_nimmt_das_uebernehmen_nicht_weg(farm):
    from app.routers import printer
    regal(farm)
    jobs(1)
    status_mit(farm)
    db = farm.Session()
    db.add(Device(id=3, name="X1C 2", device_type=PrinterType.BAMBU_LAB, model="x1c", ip_address="127.0.0.1",
                  port=8883, serial_number="00M00A000000003", access_code="12345678", is_active=True))
    db.commit()

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            await neustart()
            assert await kann(c)
            printer._book_direct_print(db.query(Device).filter(Device.id == 3).first(), "anderer.3mf", 50.0)
            assert (await c.get("/api/autofarm/recovery")).json()["can_adopt"]
            assert (await start(c)).status_code == 409             # der Start fragt, nimmt aber nichts weg
            await neustart()                                       # auch ein zweiter Neustart nicht
            assert (await c.get("/api/autofarm/recovery")).json()["can_adopt"]
            assert (await c.post("/api/autofarm/recovery/adopt")).status_code == 200
            farm.drucker["state"] = "FINISH"
            assert await bis(lambda: af._farm["jobs"][0]["status"] == "done")   # „error“ steht noch vom Neustart
            await farm_simulator.ende(c)
            assert af._farm["bed"] == "empty"
            farm.drucker["state"] = "IDLE"
            jobs(1)
            # Drucker 3 hat noch seinen Direktdruck: Erst nachsehen, danach geht es.
            r = await c.post("/api/autofarm/start", json={"bambu_id": 3, "use_ams": False, "poll_interval": 1})
            assert r.status_code == 409 and af._farm["bed"] == "printed", r.text
            assert (await c.post("/api/autofarm/recovery/dismiss", json={})).status_code == 200
            assert af._farm["bed"] == "empty" and af._farm["_other_beds"] == []
    lauf(ablauf())


@pytest.mark.parametrize("wann", ["vor dem Holen", "vor dem Homing", "auf die eingelegte Platte"])
def test_fremder_druck_waehrend_der_filament_pause(farm, monkeypatch, wann):
    """In einer langen Pause desselben Jobs druckt jemand am Gerät. Das muss auffallen, bevor das
    Homing das Bett hebt, der Arm einlegt oder der Job auf den fremden Druck druckt."""
    regal(farm)
    jobs(1)
    status_mit(farm)
    echt, starten = af._ensure_ams_ready, farm.start
    einmal, homings = [], []

    def start_(name):
        if name != af.HOMING_NAME:
            return starten(name)
        homings.append(farm.bett)
        farm.drucker = {"state": "FINISH", "polls": 0, "name": name, "seit": af._time.time() + 6000}
        return True
    farm.start = start_
    if wann == "vor dem Homing":
        storage.write_json(af.SEQ_PATH, {
            "schema_version": af.SEQ_SCHEMA_VERSION, "seq_next": farm_simulator.NEXT,
            "seq_new": [{"type": "send_homing_file", "label": "Homing", "value": "", "seconds": 1},
                        *farm_simulator.NEW]})
        monkeypatch.setattr(af, "HOMING_3MF_PATH", str(farm.tmp / "homing.3mf"))

    async def pause(*a):
        if not einmal and (af._farm["bed"] == "plate" or wann != "auf die eingelegte Platte"):
            einmal.append(1)
            farm.drucker = {"state": "FINISH", "polls": 0, "name": "vom_display.3mf",
                            "seit": af._time.time() + 5000}
            farm.bett = "druck"
        await echt(*a)
    monkeypatch.setattr(af, "_ensure_ams_ready", pause)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(angehalten("bed_unknown"))
            assert farm.starts == [] and farm.verstoesse == []
            farm.bett = None
            assert (await druecke(c, "confirm_bed_empty")).status_code == 200
            await weiter(c)
            assert await bis(druckt(farm))
            farm.drucker["state"] = "FINISH"
            assert await bis(fertig)
            await farm_simulator.ende(c)
    lauf(ablauf())
    assert farm.verstoesse == [] and homings == ([None] if wann == "vor dem Homing" else [])


def test_direktdruck_auf_zweitem_drucker_loescht_den_fertigen_druck_im_ersten_nicht(farm):
    """Farm steht, auf Drucker 1 liegt noch ein fertiger Druck. Der Direktdruck auf Drucker 3
    darf diese Buchung nicht übernehmen: „leer“ gälte sonst Drucker 1."""
    from app.routers import printer
    db = farm.Session()
    db.add(Device(id=3, name="X1C 2", device_type=PrinterType.BAMBU_LAB, model="x1c", ip_address="127.0.0.1",
                  port=8883, serial_number="00M00A000000003", access_code="12345678", is_active=True))
    db.commit()
    geraet = {i: db.query(Device).filter(Device.id == i).first() for i in (1, 3)}
    af._farm["bambu_id"] = 1
    af.note_bed_print(geraet[1], "fertig.3mf", 50.0)
    af._set_bed("printed")
    zurueck = printer._book_direct_print(geraet[3], "anderer.3mf", 20.0)
    assert af._farm["bed"] == "printed" and af._farm["bed_print"]["device_id"] == 1
    assert af._farm["_other_beds"] == [3]
    zurueck()                                              # Drucker 3 lehnt ab
    assert af._farm["bed"] == "printed" and af._farm["_other_beds"] == []
    af._farm["recovery"] = af._load_recovery()

    async def ablauf():
        async with api() as c:
            assert (await c.get("/api/autofarm/recovery")).json()["printer"] == geraet[1].name
    lauf(ablauf())


def test_ohne_ausgangskennung_wird_einmal_nachgefragt(farm):
    """Beim Farmstart kam kein ganzer Bericht: Dann ist jeder Druck unbekannt, nicht jeder bekannt."""
    geraet = type("D", (), {"id": 1, "device_type": PrinterType.BAMBU_LAB})()
    farm.status_hook = lambda d: {"gcode_state": "FINISH", "subtask_name": "x.3mf", "gcode_start_time": "9"}
    af._farm.update(running=True, _run_device=geraet, _known_run=(None, None), _own_files=[])
    assert asyncio.run(af._foreign_print(geraet)) is True
    af._note_run()                                         # Bett als leer bestätigt
    assert asyncio.run(af._foreign_print(geraet)) is False


@pytest.mark.parametrize("step", [{"type": "gcode", "value": "G28"}, {"type": "bambu_move", "z": 200}])
@pytest.mark.parametrize("antwortet", [True, False])
def test_bettfahrt_wartet_wenn_der_drucker_nicht_antwortet(farm, monkeypatch, step, antwortet):
    geraet = type("D", (), {"id": 1, "device_type": PrinterType.BAMBU_LAB})()
    tore = []

    async def tor(device, what, **kw):
        tore.append(what)
    monkeypatch.setattr(af, "_printer_gate", tor)
    status_mit(farm)
    af._farm.update(running=True, bed="empty", _run_device=geraet, _known_run=(None, None))
    af._note_run()
    farm.verbunden = antwortet
    asyncio.run(af._bed_move_gate(step, job={"id": 1}, device=geraet, what="Bett-Fahrt"))
    assert tore == ([] if antwortet else ["Bett-Fahrt"])


@pytest.mark.parametrize("bett,neu", [("plate", True), ("empty", False)])
def test_zweiter_halt_vergisst_die_entnommene_platte_nicht(farm, monkeypatch, bett, neu):
    """In der Pause ändert sich die Kennung noch einmal. Ohne Neustart des Jobs druckte er danach
    auf das blanke Bett."""
    geraet = type("D", (), {"id": 1, "device_type": PrinterType.BAMBU_LAB})()
    antworten, halte = [True, True, False], []

    async def fremd(device):
        return antworten.pop(0)

    async def halt(*a, **kw):
        halte.append(kw["cls"])
    monkeypatch.setattr(af, "_foreign_print", fremd)
    monkeypatch.setattr(af, "_hold_until_resumed", halt)
    af._farm.update(running=True, stopping=False, paused=False, bed=bett)
    if neu:
        with pytest.raises(af._RestartJob):
            asyncio.run(af._printer_gate(geraet, "Datei senden"))
    else:
        asyncio.run(af._printer_gate(geraet, "Homing senden"))
    assert halte == ["bed_unknown"] * 2 and af._farm["bed"] == "empty"


def test_dieselbe_datei_spaeter_am_display_ist_ein_fremder_druck(farm):
    geraet = type("D", (), {"id": 1, "device_type": PrinterType.BAMBU_LAB})()
    lage = {"start": "9"}
    farm.status_hook = lambda d: {"gcode_state": "FINISH", "subtask_name": "x.3mf", "gcode_start_time": lage["start"]}
    af._farm.update(running=True, _run_device=geraet, _known_run=([1, "a.3mf", 5.0], (0, 1)), _own_files=["x.3mf"])
    assert asyncio.run(af._foreign_print(geraet)) is False      # eben von der Farm gesendet
    af._note_run()
    lage["start"] = "9000"
    assert asyncio.run(af._foreign_print(geraet)) is True


def test_pause_der_ki_wirkt_sofort_und_ohne_antwort_bleibt_sie(farm, monkeypatch):
    """Die Farm hält, bevor der Drucker antwortet. Antwortet er nicht, hebt die KI sie nicht auf."""
    gesehen = []
    monkeypatch.setattr(af.printer_guard, "live_state", lambda d, **k: gesehen.append(af._farm["paused"]))
    af._farm.update(running=True, paused=False, bambu_id=1)

    async def ablauf():
        async with api() as c:
            assert (await c.post("/api/autofarm/pause", json={"paused": True, "by": "ai"})).status_code == 200
            assert (await c.post("/api/autofarm/pause", json={"paused": False, "by": "ai"})).status_code == 409
        af._farm["running"] = False
    lauf(ablauf())
    assert gesehen == [True] and af._farm["paused"]


@pytest.mark.parametrize("vorher,jetzt,verbindung,fremd", [
    ("none", ("x.3mf", 9), (0, 1), True), (("a.3mf", 5), ("a.3mf", 5), (0, 2), False),
    (("a.3mf", 5), ("a.3mf", 9), (0, 1), True), (("a.3mf", 5), ("printloom_homing.3mf", 9), (0, 1), False),
    (("a.3mf", 5), ("a.3mf", 0), (0, 1), False), (("a.3mf", 5), ("a.3mf", 0), (0, 2), True)])
def test_wann_ein_druck_als_fremd_gilt(farm, vorher, jetzt, verbindung, fremd):
    geraet = type("D", (), {"id": 1, "device_type": PrinterType.BAMBU_LAB})()
    vor = vorher if vorher == "none" else [1, vorher[0], float(vorher[1])]
    farm.verbindung = verbindung
    farm.status_hook = lambda d: {"gcode_state": "FINISH", "subtask_name": jetzt[0], "gcode_start_time": str(jetzt[1])}
    af._farm.update(running=True, _known_run=(vor, (0, 1)))
    assert asyncio.run(af._foreign_print(geraet)) is fremd
    farm.verbunden = False
    assert asyncio.run(af._foreign_print(geraet)) is None


# 10 ── Druck scheitert in der letzten Minute: Vorstart und Bergung
def test_vorstart_und_bergung_fahren_nicht_durcheinander(farm):
    regal(farm)
    jobs(1)
    schritte = [dict(x) for x in farm_simulator.NEXT]
    at = next(i for i, x in enumerate(schritte) if x["type"] == "wait_print")
    schritte[at + 1:at + 1] = [
        {"type": "macro", "label": "Homen", "value": "OTTOEJECT_HOME", "seconds": 0, "prep": True},
        {"type": "delay", "label": "Warten", "seconds": 1, "value": "", "prep": True},
        {"type": "app_op", "label": "Vor Drucker", "value": "move_to_printer", "seconds": 0, "prep": True}]
    storage.write_json(af.SEQ_PATH, {"schema_version": af.SEQ_SCHEMA_VERSION, "seq_new": farm_simulator.NEW,
                                     "seq_next": schritte})
    status_mit(farm)
    halt = asyncio.Event()
    echt = af.asyncio.sleep
    spur = []

    async def vor(name):
        spur.append((name, farm.arm))
        if name.startswith("Removing"):
            halt.set()

    async def ablauf():
        async def langsam(t=0, *a):
            if t == 1.0 and af.asyncio.current_task().get_coro().__name__ == "_run_prep":
                await halt.wait()               # endet, während der Arm auswirft
                return
            await echt(t)
        af.asyncio.sleep = langsam
        farm.vor_fahrt = vor
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            farm.lage["rem"] = 1
            assert await bis(lambda: any("Vorstart-Sequenz" in z for z in af._farm["log"]))
            farm.drucker["state"] = "FAILED"
            assert await bis(lambda: fertig() or af._farm["paused"])
            await farm_simulator.ende(c)
    try:
        lauf(ablauf())
    finally:
        af.asyncio.sleep = echt
    mit_druck = [n for n, arm in spur if arm == "druck" and not n.startswith("Store")]
    assert halt.is_set() and any("Vorstart" in z for z in af._farm["log"]), spur
    assert mit_druck == [], (mit_druck, [n for n, _ in spur])


# 13 ── Leerlauf der Farm: Jemand druckt vom Display, danach kommt ein Auftrag
def test_druck_vom_display_im_leerlauf_bekommt_keine_platte_aufgelegt(farm):
    regal(farm)
    jobs(1)
    status_mit(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            farm.drucker["state"] = "FINISH"
            assert await bis(lambda: af._farm["idle"])
            farm.bett = "leer"                            # Platte von Hand eingelegt …
            farm.start("vom_display.3mf")                 # … und am Drucker gestartet
            farm.drucker["seit"] = af._time.time() + 5000
            await ruhe(10)
            farm.drucker["state"] = "FINISH"
            jobs(1)
            await bis(lambda: len(farm.starts) == 3 or af._farm["paused"], 6)
            halt = af._farm["error_class"]
            await farm_simulator.ende(c)
            assert halt and farm.verstoesse == [], (halt, farm.verstoesse)
    lauf(ablauf())


# 15 ── Meldung „Start ab …“ bei ganzem Tag
def test_naechster_start_bei_ganzem_tag(monkeypatch):
    from datetime import datetime
    plan = [{"enabled": False, "start": "22:00", "end": "06:00"} for _ in range(7)]
    plan[5] = {"enabled": True, "start": "22:00", "end": "22:00"}          # Samstag, ganzer Tag
    monkeypatch.setitem(af._farm, "operating_hours_enabled", True)
    monkeypatch.setitem(af._farm, "operating_schedule", plan)
    monkeypatch.setattr(af, "_local_now", lambda: datetime(2026, 12, 25, 10, 0))      # Freitag
    beginn = af._next_operating_start()
    assert af._now_in_operating_window(datetime(2026, 12, 26, 0, 0))
    assert beginn == datetime(2026, 12, 26, 0, 0), beginn


# ── Gegenproben: kein Fehlalarm ──────────────────────────────────────────────
def _mit_bettfahrt():
    schritte = [dict(s) for s in farm_simulator.NEXT]
    at = next(i for i, s in enumerate(schritte) if s["type"] == "wait_print")
    schritte.insert(at + 1, {"type": "bambu_move", "label": "Bett Z200", "z": 200, "feed": 3000})
    storage.write_json(af.SEQ_PATH, {"schema_version": af.SEQ_SCHEMA_VERSION, "seq_new": farm_simulator.NEW,
                                     "seq_next": schritte})


@pytest.mark.parametrize("flag,gesehen,weg", [
    (7, (0, 1), False), (4, (0, 1), False), (0, (0, 1), True), (0, (0, 2), False), (3, None, True),
    (0, None, False), (None, (0, 1), False), (True, (0, 1), False)])
def test_wann_die_referenz_als_verloren_gilt(monkeypatch, flag, gesehen, weg):
    """Nur Z nicht referenziert UND neue Verbindung (0, 2) heißt: Der Drucker war aus."""
    monkeypatch.setattr(af.printer_link, "is_moonraker", lambda d: False)
    monkeypatch.setattr(af.printer_link, "last_status", lambda d: {"print": {"home_flag": flag}})
    monkeypatch.setattr(af.bambu_manager, "connection_no", lambda d: (0, 2))
    monkeypatch.setitem(af._farm, "_z_homed_on", gesehen)
    assert af._reference_lost(None) is weg


def test_stromausfall_karte_und_weiter_nach_der_entnahme(farm, monkeypatch):
    regal(farm)
    jobs(2)
    _mit_bettfahrt()
    strategie(print_failed="eject")
    status_mit(farm)
    monkeypatch.setattr(af.printer_link, "send_gcode", lambda d, code: True)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            farm.lage["flag"], farm.verbindung = 0, (0, 2)
            farm.drucker["state"] = "FAILED"
            assert await bis(angehalten("bed_lost"))
            fahrten = list(farm.fahrten)
            await weiter(c)                               # ohne Bestätigung: weiter warten
            assert await bis(angehalten("bed_lost"))
            assert farm.fahrten == fahrten
            farm.bett, farm.lage["flag"] = None, 7
            assert (await druecke(c, "confirm_bed_empty")).status_code == 200
            await weiter(c)
            assert await bis(lambda: len(farm.starts) == 2 and farm.drucker["state"] == "RUNNING")
            await ruhe(20)
            farm.drucker["state"] = "FINISH"
            assert await bis(fertig)
            await farm_simulator.ende(c)
    lauf(ablauf())
    assert farm.verstoesse == []


def test_leerlauf_ohne_fremden_druck_haelt_nicht_an(farm):
    regal(farm)
    jobs(1)
    status_mit(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            farm.drucker["state"] = "FINISH"
            assert await bis(lambda: af._farm["idle"])
            await ruhe(10)
            jobs(1)
            assert await bis(lambda: len(farm.starts) == 2 or af._farm["paused"])
            assert not af._farm["paused"], af._farm["error"]
            await farm_simulator.ende(c)
    lauf(ablauf())
    assert farm.verstoesse == []


def test_nach_fremdem_druck_geht_es_auf_bestaetigung_weiter(farm):
    regal(farm)
    jobs(1)
    status_mit(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            farm.drucker["state"] = "FINISH"
            assert await bis(lambda: af._farm["idle"])
            farm.start("vom_display.3mf")
            farm.drucker["seit"] = af._time.time() + 5000
            farm.drucker["state"] = "FINISH"
            jobs(1)
            assert await bis(angehalten("bed_unknown"))
            farm.bett = None
            assert (await druecke(c, "confirm_bed_empty")).status_code == 200
            await weiter(c)
            assert await bis(lambda: len(farm.starts) == 3)
            farm.drucker["state"] = "FINISH"
            assert await bis(fertig)
            await farm_simulator.ende(c)
    lauf(ablauf())


def test_freies_fach_wird_waehrend_des_drucks_gefunden(farm):
    regal(farm)
    with rack_store.edit() as d:
        for s in d["slots"].values():
            s["status"] = "done"
    jobs(1)
    status_mit(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(lambda: af._farm["error_class"] == "no_slot")
            with rack_store.edit() as d:
                for s in d["slots"].values():
                    s["status"] = "free"
            assert await bis(lambda: job1()["slot"] != "1-0")
            assert af._farm["error"] is None
            farm.drucker["state"] = "FINISH"
            assert await bis(fertig)
            await farm_simulator.ende(c)
    lauf(ablauf())


def test_mensch_darf_einen_am_geraet_angehaltenen_druck_fortsetzen(farm):
    regal(farm)
    jobs(1)
    status_mit(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            await c.post("/api/autofarm/pause", json={"paused": True, "by": "ai"})
            assert (await c.post("/api/autofarm/pause", json={"paused": False, "by": "ai"})).status_code == 200
            farm.drucker["state"] = "PAUSE"
            await ruhe(20)
            await c.post("/api/autofarm/pause", json={"paused": True, "by": "ai"})
            assert (await c.post("/api/autofarm/pause", json={"paused": False, "by": "ai"})).status_code == 409
            assert (await weiter(c)).status_code == 200
            await farm_simulator.ende(c)
    lauf(ablauf())


@pytest.mark.parametrize("inhalt", [{"jobs": 5}, {"jobs": "x"}])
def test_unlesbare_warteschlange_wird_nicht_ueberschrieben(farm, inhalt):
    storage.write_json(af.QUEUE_PATH, inhalt)
    af.reload_queue()
    af._jobs_changed()
    assert af._farm["_queue_broken"] and storage.read_json(af.QUEUE_PATH, None) == inhalt
    af._farm.pop("_queue_broken")
