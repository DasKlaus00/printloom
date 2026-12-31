"""Frist nach „Entnommen“: Solange „Rückgängig“ gilt, zählt das Fach für jede Bewegung weiter als belegt.

Ausgangsfehler: Die Farm wählte das eben geräumte Fach sofort neu (oder griff die Leerplatte über dem
Druck). War das Halten ein Versehen, kam „Rückgängig“ zu spät und der Arm fuhr in den Druck."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import autofarm as af
from app.routers import rack_manager as rm
from app.services import forecast, plate_target, rack_logic as rl, rack_store

client = TestClient(app)


def kompakt(nr=1, spr=22, platten=0):
    d = rack_store.default_data(nr, spr)
    rack_store.apply_config(d, {"num_racks": nr, "rack_type": "compact", "slots_per_rack": spr,
                                "slot_height_mm": 16, "compact_clearance_mm": 8, "compact_top_open": True})
    if platten:
        rack_store.place_empty_plates(d, platten)
    return d


def original(magazin, spr=6):
    d = rack_store.default_data(1, spr)
    rack_store.apply_config(d, {"num_racks": 1, "slots_per_rack": spr, "slot_height_mm": 50,
                                "magazine_slot": magazin})
    return d


def druck(d, fach, hoehe=24.0, status="done"):
    d["slots"][fach].update(status=status, object_height_mm=hoehe, file_name="Teil.3mf", file_id=7, note="n")
    return d


class Uhr:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def uhr(monkeypatch):
    u = Uhr()
    monkeypatch.setattr(rm.time, "monotonic", u)
    return u


@pytest.fixture(autouse=True)
def regal(tmp_path, monkeypatch):
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    for key, value in (("running", False), ("stopping", False), ("paused", False)):
        monkeypatch.setitem(af._farm, key, value)
    monkeypatch.setitem(af._farm, "jobs", [])
    monkeypatch.setitem(af._stress, "running", False)
    monkeypatch.delitem(af._farm, "_storing", raising=False)
    rm._undo.clear()
    yield
    rm._undo.clear()


def lege(d):
    rack_store.save(d)


def entnommen(k):
    r = client.post(f"/api/rack-manager/slots/{k}/taken")
    assert r.status_code == 200, r.text
    return r.json()


def zurueck(k, antwort):
    return client.post(f"/api/rack-manager/slots/{k}/taken/undo", json={"token": antwort["undo"]["token"]})


def regal_get():
    return client.get("/api/rack-manager/").json()


def fach(k):
    return rack_store.load()["slots"][k]


# ── Für die Bewegung belegt, für den Menschen frei ───────────────────────────
def test_in_der_frist_belegt_fuer_die_farm_frei_fuer_den_menschen(uhr):
    lege(druck(kompakt(), "1-5"))
    entnommen("1-5")
    assert (fach("1-5")["status"], fach("1-5")["object_height_mm"]) == ("done", 24.0)
    gesehen = regal_get()
    assert gesehen["slots"]["1-5"] == rack_store.default_slot()
    assert "1-4" not in gesehen["covered"]
    assert forecast.covered(rack_store.load())["1-4"] == "1-5"
    uhr.t += 13
    assert fach("1-5") == rack_store.default_slot()


def test_volles_regal_die_farm_waehlt_das_fach_erst_nach_der_frist(uhr):
    d = druck(original(0, spr=1), "1-1", 30.0)
    lege(d)
    entnommen("1-1")
    assert af._find_slot_for_height(30.0) is None
    uhr.t += 12.9
    assert af._find_slot_for_height(30.0) is None
    uhr.t += 0.1
    assert af._find_slot_for_height(30.0) == "1-1"


def test_leere_platte_ueber_dem_druck_bleibt_verdeckt(uhr):
    d = druck(kompakt(), "1-10", 40.0)
    d["slots"]["1-8"]["empty_plate"] = True            # liegt im Druck: nicht greifbar
    lege(d)
    entnommen("1-10")
    assert rl.compact_pickable(rack_store.load()) == []
    assert plate_target.target(rack_store.load()) not in ("1-7", "1-8", "1-9", "1-10")
    uhr.t += 13
    assert rl.compact_pickable(rack_store.load()) == [(1, 8)]


def test_handfahrt_und_vorhersage_sehen_das_fach_belegt(uhr):
    from app.routers import control
    lege(druck(kompakt(), "1-5"))
    entnommen("1-5")
    assert control._rack_config()["slots"]["1-5"]["status"] == "done"
    assert af._forecast([])["jobs"] == []
    assert af._rack_data()["slots"]["1-5"]["status"] == "done"


# ── Rückgängig ───────────────────────────────────────────────────────────────
def test_rueckgaengig_bis_kurz_vor_ablauf_danach_nicht(uhr):
    lege(druck(kompakt(), "1-1"))
    vorher = fach("1-1")
    a = entnommen("1-1")
    uhr.t += 12.999
    assert zurueck("1-1", a).status_code == 200
    assert fach("1-1") == vorher
    a = entnommen("1-1")
    uhr.t += 13
    assert zurueck("1-1", a).status_code == 409
    assert fach("1-1")["status"] == "free"


def test_rueckgaengig_gelingt_auch_wenn_sich_daneben_etwas_aendert(uhr):
    lege(druck(kompakt(nr=2), "1-5"))
    a = entnommen("1-5")
    with rack_store.edit() as d:                        # was die Farm noch wählen kann: weit weg
        d["slots"]["1-12"].update(status="printing", object_height_mm=24.0)
    assert zurueck("1-5", a).status_code == 200
    assert fach("1-5")["status"] == "done" and fach("1-12")["status"] == "printing"


def test_mehrere_entnahmen_nacheinander(uhr):
    lege(druck(druck(kompakt(), "1-1"), "1-10"))
    a = entnommen("1-1")
    uhr.t += 5
    b = entnommen("1-10")
    assert b["plates_open"] == 2
    uhr.t += 8                                          # a verfallen, b nicht
    assert zurueck("1-1", a).status_code == 409
    assert zurueck("1-10", b).status_code == 200
    d = rack_store.load()
    assert (d["slots"]["1-1"]["status"], d["slots"]["1-10"]["status"], d["plates_open"]) == ("free", "done", 1)


def test_zweimal_entnehmen_geht_nicht(uhr):
    lege(druck(kompakt(), "1-1"))
    a = entnommen("1-1")
    assert client.post("/api/rack-manager/slots/1-1/taken").status_code == 409
    assert zurueck("1-1", a).status_code == 200


def test_nach_neustart_frei_und_ohne_rueckgaengig(uhr):
    lege(druck(kompakt(), "1-1"))
    a = entnommen("1-1")
    rm._undo.clear()                                    # Neustart: Die Fristen lagen nur im Speicher
    assert fach("1-1") == rack_store.default_slot()
    assert zurueck("1-1", a).status_code == 409
    assert rack_store.load()["plates_open"] == 1


def test_lesen_schreibt_auch_nach_der_frist_nichts(uhr):
    lege(druck(kompakt(), "1-1"))
    entnommen("1-1")
    uhr.t += 13
    with open(rack_store.SLOTS_PATH, "rb") as f:
        vorher = f.read()
    regal_get()
    with open(rack_store.SLOTS_PATH, "rb") as f:
        assert f.read() == vorher


# ── Handbuchung in der Frist ─────────────────────────────────────────────────
@pytest.mark.parametrize("body, status, platte, offen", [
    ({"status": "locked"}, "locked", False, 1),
    ({"empty_plate": True}, "free", True, 0),           # Platte liegt wieder drin
])
def test_handbuchung_auf_dasselbe_fach_beendet_die_frist(uhr, body, status, platte, offen):
    lege(druck(kompakt(), "1-1"))
    a = entnommen("1-1")
    assert client.put("/api/rack-manager/slots/1-1", json=body).status_code == 200
    d = rack_store.load()
    assert (d["slots"]["1-1"]["status"], d["slots"]["1-1"]["empty_plate"], d["plates_open"]) == (status, platte, offen)
    assert zurueck("1-1", a).status_code == 409
    assert fach("1-1") == d["slots"]["1-1"]


def test_liegt_drin_in_der_frist_nie_ueber_dem_druck(uhr):
    lege(druck(kompakt(), "1-10", 40.0))
    a = entnommen("1-10")
    ziel = a["plate_target"]
    assert ziel not in ("1-7", "1-8", "1-9", "1-10")
    assert client.put("/api/rack-manager/slots/1-8", json={"empty_plate": True}).status_code == 400
    assert client.post("/api/rack-manager/plates/placed", json={"slot": ziel}).status_code == 200
    assert zurueck("1-10", a).status_code == 200
    assert fach(ziel)["empty_plate"] and fach("1-10")["status"] == "done"


def test_alle_entnehmen_laesst_die_frist_in_ruhe(uhr):
    lege(druck(druck(kompakt(), "1-1"), "1-10"))
    a = entnommen("1-1")
    assert client.post("/api/rack-manager/slots/clear", json={"status": "done"}).json()["cleared"] == 1
    assert zurueck("1-1", a).status_code == 200


# ── Magazin ──────────────────────────────────────────────────────────────────
def magazin(bestand):
    d = original(7)
    d["magazine_counts"] = [bestand]
    lege(druck(d, "1-1", 30.0))
    return entnommen("1-1")


def test_magazin_wird_erst_nach_der_frist_gutgeschrieben(uhr):
    magazin(2)
    assert rack_store.load()["magazine_counts"] == [2]
    assert regal_get()["magazine_counts"] == [3]
    uhr.t += 13
    assert rack_store.load()["magazine_counts"] == [3]


@pytest.mark.parametrize("weg, body", [("/magazine/1", {"count": 3}), ("/magazine/refill", {"value": 3})])
def test_von_hand_gezaehlter_bestand_wird_nicht_doppelt_gutgeschrieben(uhr, weg, body):
    magazin(2)
    ruf = client.put if weg == "/magazine/1" else client.post
    assert ruf(f"/api/rack-manager{weg}", json=body).status_code == 200
    uhr.t += 13
    assert rack_store.load()["magazine_counts"] == [3]


# ── Die Farm wartet, statt wegen der Frist zu halten ─────────────────────────
@pytest.fixture
def farm(monkeypatch, uhr):
    """Laufende Farm; jedes Warten stellt die Uhr weiter. → Liste der Halte."""
    halte, echt = [], asyncio.sleep

    async def schlafe(s):
        uhr.t += s
        await echt(0)

    async def nichts(*a, **k):
        halte.append("warten")
        raise AssertionError("Die Farm hält an")

    monkeypatch.setattr(af.asyncio, "sleep", schlafe)
    monkeypatch.setattr(af, "_wait_for_plates", nichts)
    monkeypatch.setattr(af, "_do_macro", nichts)
    monkeypatch.setattr(af, "_halt", lambda *a, **k: halte.append(a[0]))
    monkeypatch.setitem(af._farm, "running", True)
    return halte


def test_magazin_tor_wartet_die_frist_ab(farm):
    magazin(0)
    assert asyncio.run(af._magazine_gate()) == ("1", "7")
    assert farm == []


@pytest.mark.parametrize("strategie", ["wait", "skip", "stop"])
def test_volles_regal_wartet_die_frist_ab(farm, monkeypatch, strategie):
    lege(druck(original(0, spr=1), "1-1", 30.0))
    entnommen("1-1")
    monkeypatch.setattr(af, "_estrat", lambda cls: strategie)
    job = {"id": 1, "fileName": "Teil.3mf", "slot": "1-0"}
    monkeypatch.setitem(af._farm, "jobs", [job])
    assert asyncio.run(af._assign_slot_for_height(job, 30.0)) is True
    assert job["slot"] == "1-1" and farm == []


def test_waehrend_des_drucks_kein_halt_in_der_frist(farm):
    lege(druck(original(0, spr=1), "1-1", 30.0))
    entnommen("1-1")
    job = {"id": 1, "fileName": "Teil.3mf", "slot": "1-0"}
    assert asyncio.run(af._assign_slot_for_height(job, 30.0, wait=False)) is False
    assert farm == []


def test_fehlerkarte_bietet_das_entnommene_fach_nicht_noch_einmal_an(uhr, monkeypatch):
    lege(druck(kompakt(spr=2), "1-2", 20.0))
    monkeypatch.setitem(af._farm, "error_class", "no_slot")
    monkeypatch.setitem(af._farm, "_no_slot_wait", {"job": 1, "height": 30.0})
    assert af._full_help()["take"]["slot"] == "1-2"
    entnommen("1-2")
    assert af._full_help()["take"] is None


# ── Ohne Magazin wird keine Leerplatte erfunden ──────────────────────────────
def test_alle_entnehmen_am_original_ohne_magazin():
    lege(druck(druck(original(0), "1-1", 30.0), "1-3", 30.0))
    assert client.post("/api/rack-manager/slots/clear", json={"status": "done"}).json()["cleared"] == 2
    d = rack_store.load()
    assert rl.marked_empty_plates(d) == [] and d["plates_open"] == 2


def test_fach_freigeben_am_kompakt_regal_erfindet_keine_platte():
    lege(druck(kompakt(), "1-1"))
    assert client.put("/api/rack-manager/slots/1-1", json={"status": "free"}).status_code == 200
    d = rack_store.load()
    assert rl.marked_empty_plates(d) == [] and d["plates_open"] == 1


# ── Voller Datenträger und Umbau in der Frist ────────────────────────────────
def test_speicherfehler_wird_verstaendlich_gemeldet_und_laesst_alles_heil(uhr, monkeypatch):
    lege(druck(kompakt(), "1-1"))
    echt = rack_store.storage.write_json

    def voll(*a, **k):
        raise OSError(28, "No space left on device")

    leise = TestClient(app, raise_server_exceptions=False)
    monkeypatch.setattr(rack_store.storage, "write_json", voll)
    r = leise.post("/api/rack-manager/slots/1-1/taken")
    assert r.status_code == 507 and "nicht gespeichert" in r.json()["detail"]
    assert not rack_store.holding() and fach("1-1")["status"] == "done"
    monkeypatch.setattr(rack_store.storage, "write_json", echt)
    a = entnommen("1-1")
    monkeypatch.setattr(rack_store.storage, "write_json", voll)
    assert leise.post("/api/rack-manager/slots/1-1/taken/undo", json=a["undo"]).status_code == 507
    monkeypatch.setattr(rack_store.storage, "write_json", echt)
    assert zurueck("1-1", a).status_code == 200                     # die Kennung gilt noch
    assert rack_store.load()["plates_open"] == 0


@pytest.mark.parametrize("umbau", [{"slots_per_rack": 25}, {"slot_height_mm": 20}, {"num_racks": 3},
                                   {"rack_type": "standard", "slot_height_mm": 50, "magazine_slot": 0},
                                   {"rack_type": "standard", "slot_height_mm": 50, "magazine_slot": 23}])
def test_nach_umbau_kein_rueckgaengig_und_bis_zum_ablauf_belegt(uhr, umbau):
    lege(druck(kompakt(nr=2), "2-2"))
    a = entnommen("2-2")
    with rack_store.edit() as d:
        rack_store.apply_config(d, umbau)
    r = zurueck("2-2", a)
    assert r.status_code == 409 and "Aufbau" in r.json()["detail"]
    assert fach("2-2")["status"] == "done"                          # Frist läuft weiter
    uhr.t += 13
    assert fach("2-2") == rack_store.default_slot()


def test_neues_magazin_in_der_frist_bekommt_keine_gutschrift(uhr):
    d = original(7)
    d["magazine_counts"] = [2]
    lege(druck(d, "1-1", 30.0))
    entnommen("1-1")
    with rack_store.edit() as d:
        rack_store.apply_config(d, {"slots_per_rack": 5})
    uhr.t += 13
    assert rack_store.load()["magazine_counts"] == [2]


def test_frist_endet_erst_wenn_die_aenderung_gespeichert_ist(uhr, monkeypatch):
    lege(druck(kompakt(), "1-10", 40.0))
    token = entnommen("1-10")["undo"]["token"]

    def voll(*a, **kw):
        raise OSError("Platte voll")
    echt = rack_store.save
    monkeypatch.setattr(rack_store, "save", voll)
    with pytest.raises(OSError):
        rm.update_slot("1-10", {"note": "x"})
    assert token in rack_store.HOLDS
    monkeypatch.setattr(rack_store, "save", echt)
    rm.update_slot("1-10", {"note": "x"})
    assert token not in rack_store.HOLDS
