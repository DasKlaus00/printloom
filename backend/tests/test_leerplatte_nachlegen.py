"""Nach „Entnommen“ ohne Magazin: offene Platten zählen, Zielfach nennen, erst „Liegt drin“ trägt ein."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import autofarm as af
from app.routers import rack_manager as rm
from app.services import plate_target, rack_logic as rl, rack_store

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


def fach(k):
    return rack_store.load()["slots"][k]


def entnommen(k):
    return client.post(f"/api/rack-manager/slots/{k}/taken")


def zurueck(k, antwort):
    return client.post(f"/api/rack-manager/slots/{k}/taken/undo", json={"token": antwort["undo"]["token"]})


def regal_get():
    return client.get("/api/rack-manager/").json()


# ── Offene Platten ───────────────────────────────────────────────────────────
def test_entnahme_zaehlt_und_nennt_das_zielfach():
    lege(druck(kompakt(), "1-1"))
    r = entnommen("1-1").json()
    assert (r["plates_open"], r["plate_target"]) == (1, "3-1")
    assert (regal_get()["plates_open"], regal_get()["plate_target"]) == (1, "3-1")


def test_rueckgaengig_nimmt_den_zaehler_zurueck():
    lege(druck(kompakt(), "1-3"))
    a = entnommen("1-3").json()
    assert zurueck("1-3", a).status_code == 200
    assert rack_store.load()["plates_open"] == 0


def test_alle_entnommen_am_kompakt_regal_zaehlt_je_druck():
    lege(druck(druck(kompakt(), "1-1"), "1-3"))
    client.post("/api/rack-manager/slots/clear", json={"status": "done"})
    assert rack_store.load()["plates_open"] == 2


def test_mit_magazin_wird_nichts_gezaehlt():
    lege(druck(original(7), "1-1", 30.0))
    a = entnommen("1-1").json()
    assert (a["plates_open"], a["plate_target"]) == (0, None)


def test_original_ohne_magazin_zaehlt_statt_zu_markieren():
    lege(druck(original(0), "1-1", 30.0))
    a = entnommen("1-1").json()
    assert not fach("1-1")["empty_plate"]
    # Bis zum Ende der Frist ist 1-1 für die Farm noch belegt, das Zielfach deshalb ein anderes.
    assert (a["plates_open"], a["plate_target"]) == (1, "1-2")
    rm._undo.clear()
    assert regal_get()["plate_target"] == "1-1"


def test_alte_daten_haben_keine_offenen_platten():
    d = kompakt()
    d.pop("plates_open", None)
    lege(d)
    assert (regal_get()["plates_open"], regal_get()["plate_target"]) == (0, None)


@pytest.mark.parametrize("wert, erwartet", [(None, 0), ("x", 0), (-3, 0), (10_000, 3 * SPR)])
def test_zaehler_wird_geklemmt(wert, erwartet):
    d = kompakt()
    d["plates_open"] = wert
    assert plate_target.open_count(d) == erwartet


# ── Zielfach ─────────────────────────────────────────────────────────────────
def test_zielfach_folgt_der_einlegereihenfolge():
    d = kompakt(platten=3)                     # 3-1 … 3-3
    assert plate_target.target(d) == "3-4"
    d["slots"]["3-4"]["status"] = "off"
    assert plate_target.target(d) == "3-5"
    d["compact_plates_start"] = "bottom"
    assert plate_target.target(d) == f"3-{SPR}"


def test_zielfach_nie_ueber_oder_neben_einem_druck():
    d = druck(kompakt(nr=1), "1-10", 40.0)     # reicht nach oben bis 1-8
    for k in (f"1-{n}" for n in range(1, 7)):
        d["slots"][k]["status"] = "off"
    # 1-7 dicht darüber, 1-8/1-9 im Druck, 1-10 belegt
    assert plate_target.target(d) == "1-11"    # unter dem Druck, Fach darunter frei
    for k in ("1-7", "1-8", "1-9"):
        assert plate_target.plate_problem(d, k)


def test_zielfach_behindert_keinen_laufenden_einlagervorgang():
    d = druck(kompakt(nr=1), "1-1", 24.0, status="printing")
    ziel = plate_target.target(d)
    assert ziel == "1-3"                       # 1-2: direkt darunter senkt sich der Magnet
    d["slots"][ziel]["empty_plate"] = True
    assert rl.compact_store_blocked(d, 1, 1, 24.0) is None


def test_original_platte_nimmt_dem_reservierten_druck_nicht_die_luft():
    d = druck(original(0), "1-1", 60.0, status="printing")      # 1 Fach, unter einer Platte nur 25 mm
    assert plate_target.target(d) == "1-3"


def test_mit_magazin_gibt_es_kein_zielfach():
    d = original(7)
    d["plates_open"] = 2
    assert plate_target.view(d) == {"plates_open": 0, "plate_target": None}


def test_get_rechnet_nur(tmp_path):
    d = kompakt()
    d["plates_open"] = 2
    lege(d)
    vorher = open(rack_store.SLOTS_PATH, "rb").read()
    assert regal_get()["plate_target"] == "3-1"
    assert open(rack_store.SLOTS_PATH, "rb").read() == vorher


# ── Liegt drin / Nicht einlegen ──────────────────────────────────────────────
def placed(k):
    return client.post("/api/rack-manager/plates/placed", json={"slot": k})


def test_liegt_drin_traegt_ein_und_zaehlt_herunter():
    d = kompakt()
    d["plates_open"] = 2
    lege(d)
    r = placed("3-1")
    assert r.status_code == 200, r.text
    assert fach("3-1")["empty_plate"] is True
    assert (r.json()["plates_open"], r.json()["plate_target"]) == (1, "3-2")


def test_liegt_drin_nur_im_zielfach_und_nur_wenn_etwas_fehlt():
    d = kompakt()
    d["plates_open"] = 1
    lege(d)
    assert placed("3-2").status_code == 409
    assert placed("3-1").status_code == 200
    assert placed("3-2").status_code == 409
    assert rl.marked_empty_plates(rack_store.load()) == [(3, 1)]


@pytest.mark.parametrize("fahrt", ["arm", "stress", "trockenlauf", "zurueck"])
def test_liegt_drin_nicht_waehrend_der_arm_faehrt(monkeypatch, fahrt):
    from app.services import compact_dry_run
    d = kompakt()
    d["plates_open"] = 1
    lege(d)
    if fahrt == "arm":
        monkeypatch.setattr(af._arm_lock, "locked", lambda: True)
    elif fahrt == "stress":
        monkeypatch.setitem(af._stress, "running", True)
    elif fahrt == "trockenlauf":
        monkeypatch.setattr(compact_dry_run, "active", lambda: True)
    else:
        monkeypatch.setitem(af._farm, "_returning", True)
    assert placed("3-1").status_code == 409
    assert not fach("3-1")["empty_plate"]
    assert af._public_status()["arm_moving"] is True


def test_laufende_farm_ohne_armfahrt_sperrt_nicht(monkeypatch):
    d = kompakt()
    d["plates_open"] = 1
    lege(d)
    monkeypatch.setitem(af._farm, "running", True)
    assert af._public_status()["arm_moving"] is False
    assert placed("3-1").status_code == 200


def test_nicht_einlegen_setzt_zurueck():
    d = kompakt()
    d["plates_open"] = 3
    lege(d)
    assert client.post("/api/rack-manager/plates/skip").status_code == 200
    assert regal_get()["plates_open"] == 0 and rl.marked_empty_plates(rack_store.load()) == []


def test_von_hand_eingetragene_platte_zaehlt_mit():
    d = kompakt()
    d["plates_open"] = 2
    lege(d)
    assert client.put("/api/rack-manager/slots/3-7", json={"empty_plate": True}).status_code == 200
    assert rack_store.load()["plates_open"] == 1
    client.put("/api/rack-manager/slots/3-7", json={"empty_plate": True})     # schon drin
    assert rack_store.load()["plates_open"] == 1
    assert client.post("/api/rack-manager/compact/empty-plates", json={"count": 4}).status_code == 200
    assert rack_store.load()["plates_open"] == 0
