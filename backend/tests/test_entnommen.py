"""„Entnommen“ am Regal: Fach frei, keine Leerplatte von selbst, Rückgängig, Zielfach, „Liegt drin“.

Ausgangsfehler: PUT {status: free} trug an einem Regal ohne Magazin sofort wieder eine Leerplatte
ein, auch wenn niemand eine eingelegt hatte. Der Arm griff dann ins Leere."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import autofarm as af
from app.routers import rack_manager as rm
from app.services import rack_logic as rl, rack_store

client = TestClient(app)
SPR = 22


def kompakt(nr=3, spr=SPR, platten=0):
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


@pytest.fixture(autouse=True)
def regal(tmp_path, monkeypatch):
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack_slots.json"))
    monkeypatch.setitem(af._farm, "running", False)
    monkeypatch.setitem(af._stress, "running", False)
    monkeypatch.delitem(af._farm, "_storing", raising=False)
    monkeypatch.delitem(af._farm, "_returning", raising=False)
    rm._undo.clear()


def lege(d):
    rack_store.save(d)
    return d


def gesehen():
    """Wie der Mensch das Regal sieht. Für die Farm ist Entnommenes bis zum Ende der Frist noch
    belegt, siehe test_entnommen_frist.py."""
    return rack_store.booked(rack_store.load())


def fach(k):
    return gesehen()["slots"][k]


def entnommen(k):
    return client.post(f"/api/rack-manager/slots/{k}/taken")


def zurueck(k, antwort):
    return client.post(f"/api/rack-manager/slots/{k}/taken/undo", json={"token": antwort["undo"]["token"]})


def regal_get():
    return client.get("/api/rack-manager/").json()


# ── Entnehmen ────────────────────────────────────────────────────────────────
def test_entnommen_traegt_keine_leerplatte_ein():
    lege(druck(kompakt(), "1-1"))
    r = entnommen("1-1")
    assert r.status_code == 200, r.text
    assert fach("1-1") == rack_store.default_slot()


@pytest.mark.parametrize("status", ["free", "ready", "printing", "locked", "off"])
def test_nur_ein_fertiger_oder_belegter_druck(status):
    d = lege(druck(kompakt(), "1-1", status=status))
    vorher = fach("1-1")
    assert entnommen("1-1").status_code == 409
    assert fach("1-1") == vorher and d


def test_nicht_waehrend_der_arm_dort_einlagert(monkeypatch):
    lege(druck(kompakt(), "1-1"))
    monkeypatch.setitem(af._farm, "_storing", "1-1")
    assert entnommen("1-1").status_code == 409
    assert fach("1-1")["status"] == "done"


def test_mit_magazin_wandert_die_platte_ins_magazin_und_zurueck():
    d = original(7)
    d["magazine_counts"] = [2]
    lege(druck(d, "1-1", 30.0))
    a = entnommen("1-1").json()
    assert gesehen()["magazine_counts"] == [3]
    assert zurueck("1-1", a).status_code == 200
    assert rack_store.load()["magazine_counts"] == [2]


def test_alle_entnommen_am_kompakt_regal_ohne_leerplatten():
    lege(druck(druck(kompakt(), "1-1"), "1-3"))
    assert client.post("/api/rack-manager/slots/clear", json={"status": "done"}).json()["cleared"] == 2
    d = rack_store.load()
    assert rl.marked_empty_plates(d) == []


# ── Rückgängig ───────────────────────────────────────────────────────────────
def test_rueckgaengig_stellt_den_eintrag_vollstaendig_her():
    lege(druck(kompakt(), "1-3"))
    vorher = fach("1-3")
    a = entnommen("1-3").json()
    assert zurueck("1-3", a).status_code == 200
    assert fach("1-3") == vorher
    assert zurueck("1-3", a).status_code == 409           # nur einmal


def test_rueckgaengig_nur_kurz(monkeypatch):
    lege(druck(kompakt(), "1-1"))
    jetzt = [1000.0]
    monkeypatch.setattr(rm.time, "monotonic", lambda: jetzt[0])
    a = entnommen("1-1").json()
    jetzt[0] += 14
    assert zurueck("1-1", a).status_code == 409
    assert fach("1-1")["status"] == "free"


def test_neue_buchung_auf_dem_fach_selbst_beendet_das_rueckgaengig():
    lege(druck(kompakt(), "1-5"))
    a = entnommen("1-5").json()
    rack_store.update_slot("1-5", "printing", object_height_mm=24.0)
    stand = rack_store.load()["slots"]
    assert zurueck("1-5", a).status_code == 409
    assert rack_store.load()["slots"] == stand


@pytest.mark.parametrize("wo, was", [
    ("1-4", {"status": "locked"}),                                 # Nachbar, in den er ragt
    ("1-6", {"status": "locked"}),                                 # darunter
    ("1-12", {"status": "printing", "object_height_mm": 24.0}),   # weiter weg
])
def test_buchung_daneben_nimmt_das_rueckgaengig_nicht(wo, was):
    # Bis zum Ende der Frist rechnet niemand mit einem freien Fach: Es darf immer zurück.
    lege(druck(kompakt(), "1-5"))
    vorher = fach("1-5")
    a = entnommen("1-5").json()
    with rack_store.edit() as d:
        d["slots"][wo].update(was)
    assert zurueck("1-5", a).status_code == 200
    assert fach("1-5") == vorher and fach(wo)["status"] == was["status"]


def test_aenderung_in_einem_anderen_regal_stoert_nicht():
    lege(druck(kompakt(), "1-1"))
    a = entnommen("1-1").json()
    with rack_store.edit() as d:
        d["slots"]["2-1"].update(status="printing", object_height_mm=20.0)
    assert zurueck("1-1", a).status_code == 200
