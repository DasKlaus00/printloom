"""Was die Farm nicht mehr aufhält oder gefährdet (nach v1.1.102), gegen die simulierte Anlage:
Netzfehler beim Senden, leeres Magazin, fehlendes Filament, Fehldruck, zu hoher Druck."""
import asyncio

import pytest

pytest.importorskip("fastapi")

from app.routers import autofarm as af  # noqa: E402
from app.services import end_height, farm_help, print_file, rack_store, storage  # noqa: E402
import farm_simulator  # noqa: E402
from farm_simulator import api, bis, faecher, farm, fertig, jobs, regal, start  # noqa: E402,F401


def lauf(coro):
    return asyncio.run(asyncio.wait_for(coro, 40))


STAND = []


async def ende(c):
    """Beim Stoppen verschwinden erledigte Jobs aus der Liste: Stand davor merken."""
    STAND[:] = [dict(j) for j in af._farm["jobs"]]
    await farm_simulator.ende(c)


async def karte(c):
    return (await c.get("/api/autofarm/status?light=1")).json()["error_help"]


async def druecke(c, action):
    h = await karte(c)
    return await c.post("/api/autofarm/recovery-action", json={"action": action, "error_class": h["class"]})


async def weiter(c):
    return await c.post("/api/autofarm/pause", json={"paused": False})


def angehalten(cls):
    return lambda: af._farm["paused"] and af._farm["error_class"] == cls


def alles_gut(farm, drucke):
    assert farm.verstoesse == []
    assert len(farm.starts) == drucke


def strategie(**kw):
    d = storage.read_json(af.SETTINGS_PATH, {})
    d["error_strategy"] = kw
    storage.write_json(af.SETTINGS_PATH, d)


# ── Senden wiederholen ───────────────────────────────────────────────────────

class FTP:
    """Scheitert so oft, wie `fehler` angibt."""
    fehler, versuche = 0, 0

    def __init__(self, *a):
        pass

    def upload_file(self, path, name):
        FTP.versuche += 1
        FTP.fehler -= 1
        return FTP.fehler < 0


@pytest.fixture
def ftp(monkeypatch):
    FTP.fehler = FTP.versuche = 0
    monkeypatch.setattr(af, "BambuFTP", FTP)
    return FTP


def test_ein_netzfehler_beim_senden_kostet_keinen_job(farm, ftp):
    regal(farm)
    jobs(2)
    ftp.fehler = 2

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(lambda: fertig() or af._farm["paused"])
            assert not af._farm["paused"], af._farm["error"]
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 2)
    assert [j["status"] for j in STAND] == ["done", "done"] and ftp.versuche == 4


def test_dauerhafter_netzfehler_wartet_und_nutzt_dieselbe_platte(farm, ftp):
    regal(farm)
    jobs(1)
    ftp.fehler = 4                     # drei Versuche, dann noch einer nach dem Fortsetzen

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(angehalten("send_failed"))
            assert farm.bett == "leer" and farm.starts == []
            assert "confirm_bed_empty" not in (await karte(c))["actions"]
            assert (await weiter(c)).status_code == 200
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 1)
    assert sum(f.startswith("Grab") for f in farm.fahrten) == 1


def test_verbindung_stoppen_gilt_auch_beim_senden(farm, ftp):
    regal(farm)
    jobs(1)
    strategie(connection_lost="stop")
    ftp.fehler = 99

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(lambda: not af._farm["running"])
    lauf(ablauf())
    assert farm.starts == [] and af._farm["error_class"] == "send_failed"


def test_unbestaetigter_start_wird_nicht_doppelt_gesendet(farm, monkeypatch):
    """Der Drucker hat den Befehl bekommen, nur die Bestätigung fehlt."""
    regal(farm)
    jobs(1)
    monkeypatch.setattr(af.bambu_manager, "start_print", lambda d, n, **k: farm.start(n) and False)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 1)


def test_stopp_waehrend_der_wartezeit(farm, ftp, monkeypatch):
    regal(farm)
    jobs(1)
    ftp.fehler = 99
    monkeypatch.setattr(af, "SEND_WAITS_S", (5000.0,))

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(lambda: ftp.versuche == 1)
            await ende(c)
    lauf(ablauf())
    assert farm.starts == [] and ftp.versuche == 1


# ── Magazin leer ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("magazin", [True, False])
def test_magazin_leer_wartet_weiter_bis_platten_da_sind(farm, magazin):
    regal(farm, magazin)
    with rack_store.edit() as d:
        d["magazine_counts"] = [0, 0]
        for s in d["slots"].values():
            s["empty_plate"] = False
    farm.magazin = {1: 0, 2: 0}
    farm.faecher.clear()
    jobs(1)

    async def ablauf():
        async with api() as c:
            await start(c)
            for _ in range(3):
                assert await bis(angehalten("magazine_empty"))
                await weiter(c)
            assert await bis(angehalten("magazine_empty"))
            assert af._farm["jobs"][0]["status"] == "running"
            with rack_store.edit() as d:
                if magazin:
                    d["magazine_counts"], farm.magazin = [0, 1], {1: 0, 2: 1}
                else:
                    d["slots"]["2-4"]["empty_plate"], farm.faecher["2-4"] = True, "leer"
            await weiter(c)
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 1)
    assert farm.fahrten.count("PARK_OTTOEJECT") >= 1


# ── Filament vor dem Griff ───────────────────────────────────────────────────

def _ohne_filament(monkeypatch, fehlt):
    async def ams_check(job, device, types, colors, cache=None):
        if job["id"] in fehlt:
            return True, [{"type": "PETG", "color": "", "reason": "kein PETG im AMS"}], "PETG (kein PETG im AMS)"
        return True, [], ""
    monkeypatch.setattr(af, "_ams_check", ams_check)
    monkeypatch.setattr(af.print_file, "read_filament_info", lambda *a: (["PETG"], ["#000000"]))
    d = storage.read_json(af.SETTINGS_PATH, {})
    storage.write_json(af.SETTINGS_PATH, {**d, "use_ams": True})


def test_filament_fehlt_vor_dem_griff_und_laesst_sich_ueberspringen(farm, monkeypatch):
    regal(farm)
    jobs(2)
    _ohne_filament(monkeypatch, {1})

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(angehalten("ams_unmatched"))
            assert farm.fahrten == [] and farm.bett is None
            assert "skip_job" in (await karte(c))["actions"]
            assert (await druecke(c, "skip_job")).status_code == 200
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 1)
    assert [j["status"] for j in STAND] == ["error", "done"]


def test_spule_nach_der_vorpruefung_entnommen_haelt_vor_dem_senden_an(farm, monkeypatch):
    regal(farm)
    jobs(1)
    fehlt = set()
    _ohne_filament(monkeypatch, fehlt)

    async def vor(name):
        if name.startswith("Moving build plate"):
            fehlt.add(1)
    farm.vor_fahrt = vor

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(angehalten("ams_unmatched"))
            assert farm.bett == "leer" and farm.starts == []
            fehlt.clear()
            await weiter(c)
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 1)


# ── Fehldruck ────────────────────────────────────────────────────────────────

def _scheitert_einmal(farm):
    """Der erste Druck scheitert nach 50 %."""
    def status(d):
        if len(farm.starts) == 1 and d["state"] == "RUNNING" and d["polls"] >= 2:
            d["state"] = "FAILED"
        return None
    farm.status_hook = status


async def _bis_fehldruck(c, farm):
    await start(c)
    assert await bis(angehalten("print_failed"))
    h = await karte(c)
    assert "resume" not in h["actions"] and {"plate_clean", "swap_plate", "confirm_bed_empty"} <= set(h["actions"])


def test_fehldruck_fortsetzen_ohne_wahl_wird_abgelehnt(farm):
    regal(farm)
    jobs(1)
    strategie(print_failed="pause")
    _scheitert_einmal(farm)

    async def ablauf():
        async with api() as c:
            await _bis_fehldruck(c, farm)
            for body in ({"paused": False}, None):
                r = await c.post("/api/autofarm/pause", json=body)
                assert r.status_code == 409 and "wählen" in r.json()["detail"]
            assert af._farm["paused"] and len(farm.starts) == 1
            await ende(c)
    lauf(ablauf())


def test_fehldruck_saubere_platte_druckt_darauf_neu(farm):
    regal(farm)
    jobs(1)
    strategie(print_failed="pause")
    _scheitert_einmal(farm)

    async def ablauf():
        async with api() as c:
            await _bis_fehldruck(c, farm)
            farm.bett = "leer"                          # der Mensch hat die Reste entfernt
            assert (await druecke(c, "plate_clean")).status_code == 200
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 2)
    assert sum(f.startswith("Grab") for f in farm.fahrten) == 1


def test_fremder_arm_waehrend_des_neuen_sendens_wiederholt_nur_das_senden(farm, monkeypatch):
    """Sonst liefe danach das Warten neu, und die Datei würde nie gestartet."""
    regal(farm)
    jobs(1)
    strategie(print_failed="pause")
    _scheitert_einmal(farm)
    senden, aufrufe = af._do_send_file, []

    async def send(*a, **kw):
        aufrufe.append(1)
        if len(aufrufe) == 2:
            raise af._ArmHeld(af.arm_owner.FOREIGN, "arm_foreign")
        return await senden(*a, **kw)
    monkeypatch.setattr(af, "_do_send_file", send)

    async def ablauf():
        async with api() as c:
            await _bis_fehldruck(c, farm)
            farm.bett = "leer"
            assert (await druecke(c, "plate_clean")).status_code == 200
            assert await bis(angehalten("arm_foreign"))
            assert len(farm.starts) == 1
            await weiter(c)
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 2)
    assert len(aufrufe) == 3


def test_fehldruck_platte_tauschen_lagert_ein_und_beginnt_neu(farm):
    regal(farm)
    jobs(1)
    strategie(print_failed="pause")
    _scheitert_einmal(farm)

    async def ablauf():
        async with api() as c:
            await _bis_fehldruck(c, farm)
            assert (await druecke(c, "swap_plate")).status_code == 200
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 2)
    assert STAND[0]["status"] == "done"
    assert list(farm.faecher.values()) == ["druck", "druck"]          # Fehldruck und neuer Druck
    assert sum(s["status"] == "done" for s in faecher().values()) == 2


def test_fehldruck_von_hand_entnommen_beginnt_neu(farm):
    regal(farm)
    jobs(1)
    strategie(print_failed="pause")
    _scheitert_einmal(farm)

    async def ablauf():
        async with api() as c:
            await _bis_fehldruck(c, farm)
            farm.bett = None
            assert (await druecke(c, "confirm_bed_empty")).status_code == 200
            assert "resume" in (await karte(c))["actions"]
            await weiter(c)
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 2)
    assert list(farm.faecher.values()) == ["druck"]


def test_notaus_beim_waehlen_verwirft_die_wahl(farm, monkeypatch):
    regal(farm)
    jobs(1)
    strategie(print_failed="pause")
    _scheitert_einmal(farm)

    async def ablauf():
        async with api() as c:
            await _bis_fehldruck(c, farm)

            def gesperrt():
                raise af.HTTPException(423, "Notaus aktiv")
            monkeypatch.setattr(af, "_assert_released", gesperrt)
            assert (await druecke(c, "plate_clean")).status_code == 423
            assert af._must_choose_plate() and af._farm["paused"]
            await ende(c)
    lauf(ablauf())
    assert len(farm.starts) == 1


# ── Druck höher als die Auswurfstellung ──────────────────────────────────────

def _hoch(farm, mm=235.0, kopf=True):
    farm.pfad.write_text((f"; max_z_height: {mm}\n" if kopf else "")
                         + f"G1 Z0.2\nG1 X100 Y100 E1\nG1 Z{mm}\nG1 X100 Y100 E2\n")


def test_hoher_druck_wird_gedruckt_und_danach_faehrt_nichts(farm):
    regal(farm, hoehe=60)
    _hoch(farm)
    jobs(2)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(angehalten("too_tall_end"))
            vorher = list(farm.fahrten)
            assert len(farm.starts) == 1 and farm.bett == "druck"
            assert not any(s["status"] == "printing" for s in faecher().values())
            assert any("von Hand entnommen werden" in p for p in farm.push)
            await weiter(c)                                    # ohne Bestätigung: weiter warten
            assert await bis(angehalten("too_tall_end"))
            assert farm.fahrten == vorher
            _hoch(farm, 20.0)
            farm.bett = None
            assert (await druecke(c, "confirm_bed_empty")).status_code == 200
            await weiter(c)
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 2)
    erster, zweiter = STAND
    assert erster["status"] == "done" and erster["by_hand"] and erster["slot"] == "1-0"
    assert zweiter["status"] == "done" and not zweiter.get("by_hand")
    assert list(farm.faecher.values()) == ["druck"]


@pytest.fixture
def bettfahrt(farm, monkeypatch):
    """Zyklus mit Bettfahrt vor dem Auswerfen; das Bett steht nach einem Druck irgendwo."""
    auf_hoehe = {"ja": False}                     # beim Start der Farm steht das Bett irgendwo
    einlegen, anfang = farm.fahre, farm.start
    schritte = [dict(s) for s in farm_simulator.NEXT]
    at = next(i for i, s in enumerate(schritte) if s["type"] == "wait_print")
    schritte.insert(at + 1, {"type": "bambu_move", "label": "Bett Z200", "z": 200, "feed": 3000})
    storage.write_json(af.SEQ_PATH, {"schema_version": af.SEQ_SCHEMA_VERSION, "seq_new": farm_simulator.NEW,
                                   "seq_next": schritte})

    def fahre(name):
        if name.startswith(("Moving build plate", "Removing")) and not auf_hoehe["ja"]:
            farm.nein(f"{name}: Bett nicht auf Übergabehöhe")
        einlegen(name)

    def start_(name):
        auf_hoehe["ja"] = False
        return anfang(name)

    def gcode(device, code):
        farm.fahrten.append(f"Bett {code.split()[2]}")
        auf_hoehe["ja"] = True
        return True
    monkeypatch.setattr(farm, "fahre", fahre)
    monkeypatch.setattr(farm, "start", start_)
    monkeypatch.setattr(af.printer_link, "send_gcode", gcode)
    return farm


@pytest.mark.parametrize("fall", ["zu hoch", "Fehldruck", "normal"])
def test_nach_entnahme_von_hand_faehrt_das_bett_vor_dem_einlegen(bettfahrt, fall):
    farm = bettfahrt
    regal(farm, hoehe=60)
    jobs(2 if fall != "Fehldruck" else 1)
    if fall == "zu hoch":
        _hoch(farm)
    if fall == "Fehldruck":
        strategie(print_failed="pause")
        _scheitert_einmal(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            if fall != "normal":
                assert await bis(angehalten("too_tall_end" if fall == "zu hoch" else "print_failed"))
                assert farm.fahrten.count("Bett Z200") == 1      # nur vor dem ersten Einlegen
                _hoch(farm, 20.0)
                farm.bett = None
                assert (await druecke(c, "confirm_bed_empty")).status_code == 200
                await weiter(c)
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 2)
    # Vor dem ersten Einlegen, dann einmal je Druck: von Hand entnommen vor dem nächsten
    # Einlegen, sonst wie immer vor dem Auswerfen.
    assert farm.fahrten.count("Bett Z200") == 3


@pytest.mark.parametrize("wahl", ["eject", "pause"])
def test_hoher_fehldruck_wird_nicht_geborgen(farm, wahl):
    regal(farm, hoehe=60)
    _hoch(farm)
    jobs(1)
    strategie(print_failed=wahl)
    _scheitert_einmal(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            cls = "too_tall_end" if wahl == "eject" else "print_failed"
            assert await bis(angehalten(cls))
            assert "swap_plate" not in (await karte(c))["actions"]
            assert not any(f.startswith("Removing") for f in farm.fahrten)
            await ende(c)
    lauf(ablauf())
    assert farm.verstoesse == [] and farm.bett == "druck"


def test_grenze_ist_einstellbar_und_gilt_im_lauf(farm):
    regal(farm, hoehe=60)
    _hoch(farm)
    jobs(1)
    d = storage.read_json(af.SETTINGS_PATH, {})
    storage.write_json(af.SETTINGS_PATH, {**d, "end_z_mm": 240})

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 1)
    assert list(farm.faecher.values()) == ["druck"]


def test_die_bettfahrt_der_sequenz_begrenzt_die_einstellung():
    zyklus = [{"type": "bambu_move", "z": 50}, {"type": "wait_print"}, {"type": "bambu_move", "z": 200}]
    assert end_height.limit_mm(240, zyklus) == 200           # Fahrten vor dem Druck zählen nicht
    assert end_height.limit_mm(180, zyklus) == 180
    assert end_height.limit_mm(240, [{"type": "wait_print"}, {"type": "send_homing_file"}]) == 200
    assert end_height.limit_mm(240, [{"type": "wait_print"},
                                     {"type": "gcode", "value": "G90\nG1 Z190 F900"}]) == 190
    assert end_height.limit_mm(240, [{"type": "wait_print"},
                                     {"type": "gcode", "value": "G91\nG1 Z5"}]) == 240
    assert end_height.limit_mm(240, [{"type": "wait_print"}, {"type": "bambu_move", "z": 100, "disabled": True}]) == 240
    assert end_height.limit_mm("kaputt", []) == end_height.DEFAULT_MM


@pytest.mark.parametrize("step", [{"type": "bambu_move", "z": 200}, {"type": "send_homing_file"},
                                  {"type": "gcode", "value": "G1 Z200"}])
def test_letzte_sperre_vor_jeder_bettfahrt(farm, monkeypatch, step):
    halt = []

    async def halten(error, push, *, cls):
        halt.append(cls)
        af._farm["bed"] = "empty"
    monkeypatch.setattr(af, "_hold_until_resumed", halten)
    af._farm["bed"] = "printed"
    job = {"id": 1, "slot": "1-1", "print_height_mm": 201.0, "fileName": "x"}
    with pytest.raises(af._TakenByHand):
        asyncio.run(af._exec_step(step, job, None, False, 1, 0, []))
    assert halt == ["too_tall_end"]
    af._farm["bed"] = "printed"
    asyncio.run(af._bed_move_gate(step, {**job, "print_height_mm": 200.0}, None, "x"))
    assert halt == ["too_tall_end"]


# ── Echte Höhe ───────────────────────────────────────────────────────────────

def _teile(anzahl, hoehe, schicht=0.2, kopf=True, luege=None):
    """G-code wie bei „Nach Objekt“: Jedes Teil beginnt wieder unten, gezählt werden alle Schichten."""
    n = round(hoehe / schicht)
    zeilen = [f"; total layer number: {anzahl * n}", f"; layer_height = {schicht}"]
    if kopf:
        zeilen.append(f"; max_z_height: {luege if luege is not None else hoehe:.2f}")
    for _ in range(anzahl):
        for i in range(1, n + 1):
            zeilen += [f"G1 Z{i * schicht:.2f} F600", "G1 X10 Y10 E1"]
        zeilen.append(f"G1 Z{hoehe + 5:.2f}")                   # Anheben ohne Material
    return "\n".join(zeilen) + "\n"


def _hoehe(tmp_path, text, **kw):
    p = tmp_path / "t.gcode"
    p.write_text(text)
    return print_file.object_height(str(p), ".gcode", margin_pct=10, **kw)


def test_nacheinander_gedruckte_teile_zaehlen_nicht_zusammen(tmp_path):
    h = _hoehe(tmp_path, _teile(3, 100))
    assert h["exact"] and h["print_height_mm"] == 100.0 and h["computed_height_mm"] == 110.0


@pytest.mark.parametrize("kopf,luege", [(False, None), (True, 0), (True, "nan"), (True, 12)])
def test_ohne_glaubwuerdigen_kopf_rutscht_nichts_zu_hohes_durch(tmp_path, kopf, luege):
    text = _teile(1, 100, kopf=kopf, luege=None if luege in ("nan", None) else luege)
    if luege == "nan":
        text = text.replace("max_z_height: 100.00", "max_z_height: nan")
    h = _hoehe(tmp_path, text)
    assert h["computed_height_mm"] == 0.0 or h["print_height_mm"] >= 100.0


def test_variable_schichthoehe_zaehlt_die_bahnen(tmp_path):
    text = ("; total layer number: 3\n; layer_height = 0.2\n"
            "G1 Z0.2\nG1 X1 Y1 E1\nG1 Z0.5\nG1 X1 Y1 E1\nG1 Z90\nG1 X1 Y1 E1\n")
    assert _hoehe(tmp_path, text)["computed_height_mm"] >= 90.0


def test_relative_hoehe_bleibt_bei_der_groben_schaetzung(tmp_path):
    text = "; total layer number: 500\n; layer_height = 0.2\n; max_z_height: 50\nG91\nG1 Z1\nG1 X1 Y1 E1\n"
    h = _hoehe(tmp_path, text)
    assert not h["exact"] and h["computed_height_mm"] == 110.0


def test_geaenderte_datei_wird_neu_gelesen(tmp_path):
    assert _hoehe(tmp_path, _teile(1, 20))["print_height_mm"] == 20.0
    assert _hoehe(tmp_path, _teile(1, 40))["print_height_mm"] == 40.0


# ── Karte ────────────────────────────────────────────────────────────────────

def test_karte_ohne_wahl_bietet_fortsetzen():
    ctx = {"running": True, "paused": True, "holding": "none", "bed": "printing"}
    assert farm_help.help_for("print_failed", ctx)["actions"] == ["confirm_bed_empty", "resume", "stop"]
    wahl = farm_help.help_for("print_failed", {**ctx, "choose_plate": True, "can_swap": False})["actions"]
    assert wahl == ["plate_clean", "confirm_bed_empty", "stop"]


# ── Laufenden Druck nach einem Neustart übernehmen ───────────────────────────

def _echter_status(farm, start=None):
    """Wie der X1C: Startzeit des Drucks im Status. `lange`: druckt, bis der Test es beendet."""
    farm.lange = True

    def status(d):
        if d["state"] in ("PREPARE", "RUNNING"):
            d["polls"] += 1
            d["state"] = "RUNNING" if farm.lange or d["polls"] <= 3 else "FINISH"
        lauf_ = d["state"] in ("RUNNING", "PAUSE")
        d.setdefault("seit", start or af._time.time())
        return {"gcode_state": d["state"], "mc_percent": 50 if lauf_ else 100, "mc_remaining_time": 30 if lauf_ else 0,
                "total_layer_num": 100, "subtask_name": d["name"], "gcode_start_time": str(int(d["seit"])),
                "bed_temper": 25.0, "hms": []}
    farm.status_hook = status


async def neustart():
    """Printloom hart beenden: Nur die Dateien bleiben, so wie sie in diesem Moment sind."""
    dateien = {p: open(p, "rb").read() for p in (af.STATE_PATH, af.QUEUE_PATH, rack_store.SLOTS_PATH)}
    af._task.cancel()
    await asyncio.gather(af._task, return_exceptions=True)
    for p, inhalt in dateien.items():
        with open(p, "wb") as f:
            f.write(inhalt)
    for key in ("_waits_for_print", "_storing", "_cycle", "_adopted_job"):
        af._farm.pop(key, None)
    af._farm.update(running=False, paused=False, stopping=False, idle=False, recovery=None, current_job_id=None,
                    bed="empty", arm=dict(af._ARM_EMPTY), needs_home=False, bed_print=None, plate_after=None,
                    jobs=[], paused_by=None, error=None, error_class=None)
    af.reload_queue()
    af._init_recovery()
    af._lock_interrupted_store()


def druckt(farm):
    # Fach gewählt heißt: Die Farm hat den laufenden Druck gesehen.
    return lambda: farm.drucker["state"] == "RUNNING" and any(
        j["status"] == "printing" and j["slot"] != "1-0" for j in af._farm["jobs"])


async def kann(c):
    return (await c.get("/api/autofarm/recovery")).json().get("can_adopt")


@pytest.mark.parametrize("vorher_fertig", [False, True])
def test_laufender_druck_wird_nach_neustart_uebernommen(farm, vorher_fertig):
    regal(farm)
    jobs(2)
    _echter_status(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            await neustart()
            assert af._farm["jobs"][0]["status"] == "error"
            if vorher_fertig:                       # der Druck endet, während Printloom aus ist
                farm.lange = False
                assert await bis(lambda: af.bambu_manager.last_status(None)["print"]["gcode_state"] == "FINISH")
            assert await kann(c)
            assert (await start(c)).status_code == 409      # ein normaler Start bleibt gesperrt
            r = await c.post("/api/autofarm/recovery/adopt")
            assert r.status_code == 200, r.text
            assert await bis(lambda: af._farm["jobs"][0]["status"] == "printing")
            farm.lange = False
            assert await bis(lambda: fertig() or af._farm["paused"])
            assert not af._farm["paused"], af._farm["error"]
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 2)
    assert [j["status"] for j in STAND] == ["done", "done"]
    assert list(farm.faecher.values()) == ["druck", "druck"]
    assert sum(s["status"] == "done" for s in faecher().values()) == 2


def test_uebernehmen_in_der_pause_bleibt_in_der_pause(farm):
    regal(farm)
    jobs(1)
    _echter_status(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            await c.post("/api/autofarm/pause", json={"paused": True})
            assert farm.drucker["state"] == "PAUSE"
            await neustart()
            assert (await c.post("/api/autofarm/recovery/adopt")).status_code == 200
            assert af._farm["paused"] and af._farm["paused_by"] == "user"
            await weiter(c)
            farm.lange = False
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 1)


@pytest.mark.parametrize("warum", ["anderer_name", "andere_zeit", "leerlauf", "greifer", "schritt", "job_weg", "offline"])
def test_uebernehmen_nur_wenn_alles_feststeht(farm, warum):
    regal(farm)
    jobs(1)
    _echter_status(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            await neustart()
            if warum == "anderer_name":
                farm.drucker["name"] = "fremd.3mf"
            elif warum == "andere_zeit":
                farm.drucker["seit"] += 4000
            elif warum == "leerlauf":
                farm.drucker["state"] = "IDLE"
            elif warum == "greifer":
                af._farm["arm"] = {**af._ARM_EMPTY, "holding": "unknown"}
            elif warum == "schritt":
                af._farm["recovery"]["waits_for_print"] = False
            elif warum == "job_weg":
                af._farm["jobs"] = []
            elif warum == "offline":
                farm.verbunden = False
            fahrten = list(farm.fahrten)
            if warum != "offline":
                assert not await kann(c)
            assert (await c.post("/api/autofarm/recovery/adopt")).status_code == 409
            assert not af._farm["running"] and farm.fahrten == fahrten
    lauf(ablauf())


def test_uebernommener_fehldruck_geht_den_normalen_weg(farm):
    regal(farm)
    jobs(1)
    strategie(print_failed="eject")
    _echter_status(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            await neustart()
            assert (await c.post("/api/autofarm/recovery/adopt")).status_code == 200
            assert await bis(druckt(farm))
            farm.drucker["state"] = "FAILED"
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    assert farm.verstoesse == [] and list(farm.faecher.values()) == ["druck"]


def test_neustart_waehrend_des_einlegens_bietet_kein_uebernehmen(farm):
    regal(farm)
    jobs(1)
    gemerkt = []

    async def vor(name):
        if name.startswith("Moving build plate") and not gemerkt:
            gemerkt.append(storage.read_json(af.STATE_PATH, {}))
    farm.vor_fahrt = vor

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    assert gemerkt and gemerkt[0]["waits_for_print"] is False


# ── Unbestätigter Start: nie auf einen fertigen Druck drucken ────────────────

@pytest.mark.parametrize("uhr", ["ohne Startzeit", "richtig", "falsch"])
def test_start_unbestaetigt_und_drucker_lange_weg_druckt_nicht_doppelt(farm, monkeypatch, uhr):
    """Der Druck läuft und endet, während Printloom den Drucker nicht erreicht."""
    regal(farm)
    jobs(1)
    if uhr != "ohne Startzeit":
        _echter_status(farm, start=af._time.time() - 7200 if uhr == "falsch" else None)

    def start_print(d, n, **k):
        farm.start(n)
        farm.verbunden = False
        return False
    monkeypatch.setattr(af.bambu_manager, "start_print", start_print)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(angehalten("send_failed"))
            assert len(farm.starts) == 1
            await weiter(c)                               # immer noch weg: wieder warten
            assert await bis(angehalten("send_failed"))
            farm.drucker["state"], farm.verbunden = "FINISH", True
            await weiter(c)
            assert await bis(lambda: fertig() or af._farm["paused"])
            if af._farm["paused"]:                        # ohne Startzeit: ein Mensch sieht nach
                assert af._farm["error_class"] == "print_not_started"
                await weiter(c)
                assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 1)


@pytest.mark.parametrize("startzeit", [True, False])
def test_zweiter_start_ging_verloren(farm, monkeypatch, startzeit):
    """Der Drucker meldet noch den fertigen ersten Job, und der heißt genauso."""
    regal(farm)
    jobs(2)
    if startzeit:
        _echter_status(farm)
        farm.lange = False
    versuche = []

    def start_print(d, n, **k):
        versuche.append(n)
        return len(versuche) != 2 and farm.start(n)
    monkeypatch.setattr(af.bambu_manager, "start_print", start_print)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(lambda: fertig() or af._farm["paused"])
            if startzeit:                                 # bewiesen nicht gestartet: neu senden
                assert not af._farm["paused"], af._farm["error"]
            else:                                         # unklar: nachfragen, nichts fahren
                assert af._farm["error_class"] == "print_not_started" and len(farm.starts) == 1
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 2 if startzeit else 1)


# ── Bettfahrt vor dem Einlegen ───────────────────────────────────────────────

@pytest.mark.parametrize("wie", ["pause", "stopp"])
def test_pause_oder_stopp_waehrend_der_bettfahrt(bettfahrt, monkeypatch, wie):
    farm = bettfahrt
    regal(farm)
    jobs(1)
    senden = af.printer_link.send_gcode

    def gcode(device, code):
        if wie == "pause" and not farm.starts:
            af._farm.update(paused=True, paused_by="user")
        elif wie == "stopp":
            af._farm["stopping"] = True
        return senden(device, code)
    monkeypatch.setattr(af.printer_link, "send_gcode", gcode)

    async def ablauf():
        async with api() as c:
            await start(c)
            if wie == "pause":
                assert await bis(lambda: af._farm["paused"])
                await farm_simulator.SCHLAF(0.2)
                assert not any(f.startswith("Moving") for f in farm.fahrten)
                await weiter(c)
                assert await bis(fertig)
                await ende(c)
            else:
                assert await bis(lambda: not af._farm["running"])
                assert not any(f.startswith("Moving") for f in farm.fahrten)
    lauf(ablauf())
    assert farm.verstoesse == []


@pytest.mark.parametrize("step", [{"type": "bambu_move", "z": 200}, {"type": "send_homing_file"},
                                  {"type": "gcode", "value": "G28"}])
def test_fremder_druck_auf_dem_bett_sperrt_jede_bettfahrt(farm, monkeypatch, step):
    halt = []

    async def halten(error, push, *, cls):
        halt.append(cls)
        raise RuntimeError("Gestoppt")
    monkeypatch.setattr(af, "_hold_until_resumed", halten)
    af._farm.update(bed="printed", _bed_load={"job": 7, "mm": 150.0})
    with pytest.raises(RuntimeError, match="Gestoppt"):
        asyncio.run(af._exec_step(step, {"id": 8, "slot": "1-0", "fileName": "x"}, None, False, 1, 0, []))
    assert halt == ["bed_unknown"] and farm.fahrten == [] and farm.starts == []


def test_hoher_druck_haengt_nicht_am_zu_kleinen_regal(farm):
    """235 mm passen in kein Regal dieser Anlage. Der Druck kommt dort auch nie hin."""
    regal(farm, hoehe=30)
    _hoch(farm)
    jobs(1)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(angehalten("too_tall_end"))
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 1)


# ── Tür ──────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("oeffnet_selbst", [False, True])
def test_karte_sagt_wie_die_tuer_danach_stehen_soll(farm, oeffnet_selbst):
    regal(farm, hoehe=60)
    _hoch(farm)
    jobs(2)
    if oeffnet_selbst:
        storage.write_json(af.SEQ_PATH, {
            "schema_version": af.SEQ_SCHEMA_VERSION, "seq_new": farm_simulator.NEW,
            "seq_next": [farm_simulator._s("app_op", "Tür öffnen", "open_door"), *farm_simulator.NEXT]})

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(angehalten("too_tall_end"))
            assert (await karte(c))["note"] == (farm_help.NOTE_DOOR_CLOSE if oeffnet_selbst
                                                else farm_help.NOTE_DOOR_OPEN)
            _hoch(farm, 20.0)
            farm.bett = None
            await druecke(c, "confirm_bed_empty")
            assert (await karte(c))["note"] is None
            await weiter(c)
            assert await bis(lambda: fertig() or af._farm["paused"])
            assert not af._farm["paused"], af._farm["error"]
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 2)


def test_teilstand_nach_dem_neuverbinden_beweist_nichts(farm, monkeypatch):
    """Ein kleines Telegramm ist frisch, der Dateiname darin noch vom Druck davor."""
    dev = af.SimpleNamespace(id=1, device_type="bambu_lab")
    farm.drucker.update(state="FINISH", name="davor.3mf")
    monkeypatch.setattr(af.printer_link, "is_moonraker", lambda d: False)
    monkeypatch.setattr(af.bambu_manager, "fresh_report", lambda d: False)
    assert asyncio.run(af._start_outcome(dev, "teil.gcode")) is None
    monkeypatch.setattr(af.bambu_manager, "fresh_report", lambda d: True)
    assert asyncio.run(af._start_outcome(dev, "teil.gcode")) is False


@pytest.mark.parametrize("wer", ["klipper_gcode", "macro"])
def test_tuer_die_ein_eigener_schritt_oeffnet_haelt_nichts_an(farm, wer):
    regal(farm)
    jobs(2)
    auf = farm_simulator._s(wer, "Tür auf", "M117 Eigene Tür" if wer == "klipper_gcode" else "MEINE_TUER")
    storage.write_json(af.SEQ_PATH, {
        "schema_version": af.SEQ_SCHEMA_VERSION, "seq_new": farm_simulator.NEW,
        "seq_next": [auf if s["value"] == "open_door" else s for s in farm_simulator.NEXT]})

    async def ablauf():
        async with api() as c:
            r = await start(c)
            assert r.status_code == 200, r.text
            assert await bis(lambda: fertig() or af._farm["paused"])
            assert not af._farm["paused"], af._farm["error"]
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 2)


@pytest.mark.parametrize("code,ja", [("G28", True), ("G28 Z", True), ("G28 Z X", True), ("G28 X Z", True),
                                     ("G28 X Y", False), ("G28 X ; Z", False), ("G280", False), ("G1 Z5", False)])
def test_welches_g28_hebt_das_bett(code, ja):
    assert end_height.homes_bed({"type": "gcode", "value": code}) is ja


@pytest.mark.parametrize("schritt,ja", [
    ({"type": "gcode", "value": "G28"}, True), ({"type": "send_homing_file"}, True),
    ({"type": "gcode", "value": "G91\nG1 Z5"}, True), ({"type": "gcode", "value": "G1 Z200"}, False),
    ({"type": "bambu_move", "z": 200}, False), ({"type": "gcode", "value": "G28", "disabled": True}, False)])
def test_warnung_bei_bettfahrten_deren_hoehe_niemand_prueft(schritt, ja):
    eject = {"type": "app_op", "value": "eject"}
    assert end_height.risky_after_print([{"type": "wait_print"}, schritt, eject]) is ja
    assert not end_height.risky_after_print([schritt, {"type": "wait_print"}, eject, schritt])


def test_unlesbare_geometrie_verdeckt_die_karte_nicht(farm, monkeypatch):
    def kaputt():
        raise storage.BrokenFile("geo.json", "kein JSON")
    monkeypatch.setattr(af, "_has_door", kaputt)
    af._farm.update(running=True, paused=True, error_class="too_tall_end", bed="printed")
    h = af._error_help()
    assert h["class"] == "too_tall_end" and h["note"] is None


def test_ohne_tuer_kein_hinweis(farm, monkeypatch):
    monkeypatch.setattr(af, "_has_door", lambda: False)
    af._farm.update(running=True, paused=True, error_class="too_tall_end", bed="printed")
    assert af._error_help()["note"] is None


def test_zu_gebuchte_tuer_haelt_vor_dem_einlegen_an(farm):
    regal(farm)
    jobs(1)

    async def vor(name):
        if name.startswith("Grab"):
            af._farm["_door_shut"] = True
    farm.vor_fahrt = vor

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(angehalten("door_shut"))
            assert not any(f.startswith("Moving") for f in farm.fahrten)
            await weiter(c)
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 1)


# ── Übernehmen: Fach und Bett müssen zum Job gehören ─────────────────────────

def test_uebernehmen_nimmt_kein_inzwischen_belegtes_fach(farm):
    regal(farm)
    jobs(1)
    _echter_status(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            fach = af._farm["jobs"][0]["slot"]
            await neustart()
            with rack_store.edit() as d:
                d["slots"][fach].update(status="done", job_id=None)
            farm.faecher[fach] = "druck"
            assert (await c.post("/api/autofarm/recovery/adopt")).status_code == 200
            assert await bis(lambda: af._farm["jobs"][0]["status"] == "printing")
            farm.lange = False
            assert await bis(fertig)
            await ende(c)
    lauf(ablauf())
    alles_gut(farm, 1)
    assert len(farm.faecher) == 2


def test_uebernehmen_nur_wenn_der_druck_auf_dem_bett_vom_job_ist(farm):
    regal(farm)
    jobs(1)
    _echter_status(farm)

    async def ablauf():
        async with api() as c:
            await start(c)
            assert await bis(druckt(farm))
            await neustart()
            af._farm["recovery"]["bed_job_id"] = 99
            assert not await kann(c)
            assert (await c.post("/api/autofarm/recovery/adopt")).status_code == 409
    lauf(ablauf())
