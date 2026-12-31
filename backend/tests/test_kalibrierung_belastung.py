"""Kalibrierung unter Belastung (Prüfung v1.1.102): kaputte Werte, falsche Reihenfolge,
abgerissene Verbindung, Umbau der Anlage. Alles mit ersetztem Arm und Temp-Dateien."""
import asyncio
import re
import threading

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402

from app.routers import autofarm, calibration as api, control  # noqa: E402
from app.services import calibration as cal  # noqa: E402
from app.services import rack_store, storage  # noqa: E402
from app.services import ottoeject_motion as motion  # noqa: E402

KOMPAKT = {"num_racks": 3, "slots_per_rack": 23, "rack_type": "compact", "slot_height_mm": 16}
MAGAZIN = {"num_racks": 3, "slots_per_rack": 6, "rack_type": "standard", "magazine_slot": 7,
           "magazine_counts": [4, 4, 4]}
OHNE = {"num_racks": 3, "slots_per_rack": 6, "rack_type": "standard", "magazine_slot": 0}


def geo(rack, gripper="magnet", **over):
    gap = -14 if rack["rack_type"] == "compact" else 25
    base = {"gripper": gripper, "storage": {"slot_gap": gap}, "compact_entry_mm": 190, **over}
    return motion.expand(motion.apply_rack_config(motion.merge_defaults(base), rack))


def eingemessen(rack=KOMPAKT, gripper="magnet", oben=362, **over):
    g = geo(rack, gripper, **over)
    z = oben if rack["rack_type"] == "compact" else 7
    for r, x in ((1, 550), (2, 300), (3, 50)):
        g = cal.teach(g, "rack", {"x": x, "y": 340, "z": z}, rack=r, slot=1)
    return g


def strecken(script, pos):
    """[(von, nach), …] aller Fahrten eines Scripts ab `pos`."""
    p, out = dict(pos), []
    for ln in script.splitlines():
        if ln.startswith("G1"):
            n = {**p, **{a.lower(): float(v) for a, v in re.findall(r"([XYZ])(-?[\d.]+)", ln)}}
            out.append((p, n))
            p = n
    return out


# ── Verlassen des Fachs ──────────────────────────────────────────────────────
@pytest.mark.parametrize("gripper", ["magnet", "standard"])
@pytest.mark.parametrize("rack", [KOMPAKT, MAGAZIN, OHNE], ids=["kompakt", "magazin", "ohne"])
@pytest.mark.parametrize("neu", [True, False], ids=["neu", "eingemessen"])
def test_im_fach_nur_eine_achse_und_nie_seitlich(rack, gripper, neu):
    """Aus jedem Fach, in jeder Höhe: im Fach bewegt sich nur Y oder Z, nie unter 0."""
    g = geo(rack, gripper) if neu else eingemessen(rack, gripper)
    gefahren = 0
    for r in (1, 3):
        for s in range(1, max(cal._slots(g, r), motion.magazine_slot(g)) + 1):
            x, y, z, _ = motion.slot_position(g, r, s)
            for dz in (-8, -5, 0, 1, 5, 8):
                pos = {"x": x, "y": y, "z": z + dz}
                if pos["z"] < 0:
                    continue
                try:
                    scripts = [cal.retract_script(g, pos)]
                except cal.CalibrationError:     # unklare Lage: verweigert, nichts gefahren
                    continue
                for key in ("rack", "eject", "move", "door_open"):
                    ziel = cal.goto_script(g, key, 2, 1)
                    scripts.append("\n".join([*cal.leave_slot(g, pos), ziel]))
                for op in ("grab", "store"):
                    for i in range(6):
                        try:
                            scripts.append(cal.step_script(g, op, r, s, i, pos)[0])
                        except ValueError:      # verweigert ist erlaubt
                            pass
                for script in scripts:
                    for a, b in strecken(script, pos):
                        gefahren += 1
                        achsen = [k for k in "xyz" if a[k] != b[k]]
                        assert b["z"] >= 0, (s, dz, script)
                        if max(a["y"], b["y"]) > cal.TRAVEL_Y_MM:
                            assert len(achsen) <= 1 and "x" not in achsen, (s, dz, script)
    assert gefahren > 100


@pytest.mark.parametrize("unter", [9, 10, 12])
def test_zuruck_senkt_nie_auf_die_platte_im_naechsten_fach(unter):
    """Beim Suchen des Löse-Punkts (oder tiefer hinein) steht der Arm 9 mm unter
    Fach 5, schon unter der Platte. „Arm zurückziehen“ muss dann gerade heraus. Es hält
    ihn aber für den Arm in Fach 6 und senkt 12 mm ab, durch die Auflage von Fach 6."""
    g = eingemessen()
    x, y, z, _ = motion.slot_position(g, 1, 5)
    naechste = motion.slot_position(g, 1, 6)[2]
    pos = {"x": x, "y": y, "z": z - unter}
    if unter > 9:                         # weiter unten ist unklar, ob eine Platte dranhängt
        with pytest.raises(cal.CalibrationError, match="zwischen zwei Fächern"):
            cal.retract_script(g, pos)
        return
    tiefste = min(b["z"] for _a, b in strecken(cal.retract_script(g, pos), pos))
    assert tiefste > naechste, f"Start Z {z - unter:g}, gefahren bis Z {tiefste:g}, Fach 6 liegt auf Z {naechste:g}"


def test_zuruck_legt_die_platte_auch_bei_tiefem_loesepunkt_ab():
    """Löse-Punkt 16 mm (erlaubt sind 20) bei 16 mm Fachabstand: Danach senkt der
    Arm gar nicht mehr ab und zieht die Platte aus dem Fach mit."""
    g = eingemessen()
    x, y, z, _ = motion.slot_position(g, 1, 5)
    g = cal.teach(g, "store_release", {"x": x, "y": y - 2, "z": z - 16}, rack=1, slot=5)
    erste = strecken(cal.retract_script(g, {"x": x, "y": y, "z": z}), {"x": x, "y": y, "z": z})[0]
    assert erste[1]["z"] < z, "Arm berührt die Platte und fährt ohne Absenken heraus"


# ── Löse-Punkt am untersten Fach ─────────────────────────────────────────────
@pytest.mark.parametrize("delta, neu", [(-0.1, 8.1), (0.1, 7.9)])
def test_loesepunkt_nachstellen_am_untersten_fach(delta, neu):
    """Fach 23 auf Z 6,9. Der Löse-Punkt wird dort auf Z 0 begrenzt, und das
    Nachstellen rechnet von der begrenzten Zahl aus: 0,1 mm tiefer macht aus 8 mm für
    ALLE Fächer 7 mm, also 1 mm höher."""
    n = cal.nudge(eingemessen(oben=358.9), "store_release", "z", delta, rack=1, slot=23)
    assert n["compact_path"]["store_release"] == pytest.approx(neu)


# ── Über die API ─────────────────────────────────────────────────────────────
@pytest.fixture
def anlage(tmp_path, monkeypatch):
    monkeypatch.setattr(control, "GEOMETRY_PATH", str(tmp_path / "geo.json"))
    monkeypatch.setattr(rack_store, "SLOTS_PATH", str(tmp_path / "rack.json"))
    st = {"pos": [50.0, 340.0, 362.0, 0], "homed": "xyz", "state": "Ready", "sent": [], "weg": False}

    def aufbau(rack=KOMPAKT, **g):
        with rack_store.edit() as d:
            rack_store.apply_config(d, rack)
        gap = -14 if rack["rack_type"] == "compact" else 25
        storage.write_json(control.GEOMETRY_PATH, {"gripper": "magnet", "storage": {"slot_gap": gap}, **g})

    async def objects(_k, _q):
        if st["weg"]:
            raise HTTPException(502, "Verbindung zu Moonraker fehlgeschlagen")
        return {"toolhead": {"position": st["pos"], "homed_axes": st["homed"]},
                "idle_timeout": {"state": st["state"]}}

    async def fire(_url, script, expect=None, book=None):
        if st["weg"]:
            raise HTTPException(502, "Verbindung zu Moonraker fehlgeschlagen")
        if book:
            book()
        st["sent"].append(script)
        return False

    class Arm:
        ip_address, port, is_active = "127.0.0.1", 7125, True

    monkeypatch.setattr(control, "_arm_objects", objects)
    monkeypatch.setattr(control, "_fire_moonraker_script", fire)
    monkeypatch.setattr(control, "_klipper", lambda *_a, **_k: Arm())
    monkeypatch.setattr(autofarm, "motion_owner", lambda *a, **k: None)
    # Ein Schritt im Regal merkt „vielleicht Platte am Greifer“ — nicht in den nächsten Test erben.
    monkeypatch.setitem(autofarm._farm, "_hand_plate", False)
    monkeypatch.setitem(autofarm._farm, "arm", {"holding": "none"})
    st["aufbau"] = aufbau
    aufbau()
    return st


def ruf(fn, *a):
    return asyncio.run(fn(*a))


class DB:
    def expire_all(self):
        pass


@pytest.mark.parametrize("inhalt", ["", "{", "[]", "null", '{"gripper": "magnet"'])
def test_kaputte_geometrie_wird_nie_ueberschrieben(anlage, inhalt):
    with open(control.GEOMETRY_PATH, "w", encoding="utf-8") as f:
        f.write(inhalt)
    for fn, a in ((api.teach, ({"key": "rack"}, None)), (api.nudge, ({"key": "rack", "axis": "z", "delta": 1},)),
                  (api.switch_path, ({"on": True},)), (api.use_positions, ({"ops": ["eject"], "on": True},)),
                  (api.goto, ({"key": "rack"}, None))):
        with pytest.raises(storage.BrokenFile):
            ruf(fn, *a)
    with open(control.GEOMETRY_PATH, encoding="utf-8") as f:
        assert f.read() == inhalt
    assert not anlage["sent"]


def test_verbindung_weg_mitten_in_der_fahrt(anlage):
    ruf(api.teach, {"key": "rack"}, None)
    vorher = storage.read_json(control.GEOMETRY_PATH)
    anlage["weg"] = True
    for fn, a in ((api.goto, ({"key": "rack"}, None)), (api.retract, (None,)), (api.teach, ({"key": "rack"}, None)),
                  (api.step, ({"op": "grab", "index": 0}, None))):
        with pytest.raises(HTTPException) as e:
            ruf(fn, *a)
        assert e.value.status_code == 502
    assert storage.read_json(control.GEOMETRY_PATH) == vorher


def test_gleichzeitiges_nachstellen_verliert_nichts(anlage):
    """Jede bestätigte Änderung steht in der Datei; was nicht ging, wurde mit 409 gemeldet."""
    ruf(api.teach, {"key": "rack"}, None)
    ok = []

    def viele():
        for _ in range(5):
            try:
                ruf(api.nudge, {"key": "rack", "axis": "z", "delta": 0.1})
                ok.append(1)
            except HTTPException as e:
                assert e.status_code == 409
    threads = [threading.Thread(target=viele) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    z = cal.target(control._load_geometry(), "rack")["z"]
    assert ok and z == pytest.approx(362 + 0.1 * len(ok))


def test_fachabstand_beide_dateien_oder_keine(anlage, monkeypatch):
    """Ist die Regal-Datei nicht schreibbar, steht der neue Abstand schon in der
    Geometrie. Arm und Platzberechnung rechnen danach mit verschiedenen Werten."""
    ruf(api.teach, {"key": "rack"}, None)
    anlage["pos"] = [50.0, 340.0, 362 - 22 * 15.8, 0]

    def gesperrt(_data):
        raise PermissionError("Datei gesperrt")
    with monkeypatch.context() as m:
        m.setattr(rack_store, "save", gesperrt)
        with pytest.raises(Exception):
            ruf(api.teach, {"key": "pitch", "slot": 23}, None)
    assert cal.pitch_of(control._load_geometry()) == rack_store.load()["slot_height_mm"]


def test_geloeschter_drucker_trifft_nicht_den_ersten(anlage):
    """Drucker b wurde in einem anderen Fenster gelöscht. „Position übernehmen“ für
    b überschreibt dann still die Auswurf-Position von Drucker a."""
    a = {"id": "a", "eject": {"x": 900, "y": 340, "z": 20}, "load": {"x": 900, "y": 340, "z": 18}}
    anlage["aufbau"](printers=[a])
    anlage["pos"] = [1500.0, 341.0, 21.0, 0]
    try:
        ruf(api.teach, {"key": "eject", "printer": "b"}, None)
    except HTTPException as e:
        assert e.status_code < 500
    assert cal.target(control._load_geometry(), "eject", printer="a") == {"x": 900, "y": 340, "z": 20}


def test_regal_weg_und_wieder_da_ist_nicht_eingemessen(anlage):
    """Regalzahl 3 → 2, etwas nachstellen, zurück auf 3. Die Werte von Regal 3 sind
    weg, sein Haken „eingemessen“ steht noch, und „Ganz hineinfahren“ ist frei."""
    ruf(api.teach, {"key": "rack"}, None)
    anlage["pos"] = [700.0, 338.0, 358.0, 0]
    ruf(api.teach, {"key": "rack", "rack": 3}, None)
    for n in (2, 3):
        with rack_store.edit() as d:
            rack_store.apply_config(d, {"num_racks": n})
        if n == 2:
            ruf(api.nudge, {"key": "rack", "axis": "z", "delta": 0.1})
    r3 = ruf(api.get_calibration)["racks"][2]
    assert r3["pos"] == {"x": 700, "y": 338, "z": 358} or r3["calibrated"] is None, r3


def test_umbau_auf_kompakt_faehrt_fach_1_nicht_unten_an(anlage):
    """Original-Regal eingemessen (Fach 1 unten, Z 7), dann im Setup auf Kompakt
    umgestellt. Die Marke bleibt, also gilt Z 7 als gemessene Höhe von Fach 1 OBEN."""
    anlage["aufbau"](OHNE)
    anlage["pos"] = [50.0, 340.0, 7.0, 0]
    ruf(api.teach, {"key": "rack"}, None)
    with rack_store.edit() as d:
        rack_store.apply_config(d, KOMPAKT)
    # wie Setup.jsx writeSlotGap: gelesene Geometrie zurück, nur der Abstand ist neu
    g = control._load_geometry()
    g["storage"]["slot_gap"] = -14
    for blk in g["rack_geo"].values():
        blk["slot_gap"] = -14
    rev = control._geometry_store.revision(control._geometry_store.load_raw(control.GEOMETRY_PATH))
    ruf(control.put_ottoeject_geometry, g, rev)
    r = ruf(api.goto, {"key": "rack", "rack": 1, "slot": 1}, None)
    hoehe = max(b["z"] for _a, b in strecken(r["script"], {"x": 50, "y": 25, "z": 7}))
    assert hoehe > 300, f"Fach 1 ist oben, gefahren wird Z {hoehe:g}"


@pytest.mark.parametrize("delta", ["nan", float("nan")])
def test_jog_ohne_zahl_wird_nicht_gesendet(anlage, delta):
    """NaN besteht jede Prüfung (Achsgrenze, 10-mm-Schutz) und geht als
    „G1 Znan“ an Klipper."""
    with pytest.raises(HTTPException) as e:
        ruf(control.jog_ottoeject, {"axis": "z", "delta": delta}, DB())
    assert e.value.status_code == 400 and not anlage["sent"]


@pytest.mark.parametrize("y, body, ok", [
    (90, {"axis": "z", "delta": 100}, True), (90.01, {"axis": "z", "delta": 10.01}, False),
    (340, {"axis": "z", "delta": 10}, True), (340, {"axis": "x", "delta": -50}, False),
    (180, {"axis": "y", "delta": 100}, True), (181, {"axis": "y", "delta": 100}, False),
    (340, {"axis": "y", "delta": -100}, True),
])
def test_jog_grenze_genau(anlage, y, body, ok):
    anlage["pos"] = [100.0, float(y), 150.0, 0]
    if ok:
        ruf(control.jog_ottoeject, body, DB())
    else:
        with pytest.raises(HTTPException) as e:
            ruf(control.jog_ottoeject, body, DB())
        assert e.value.status_code == 409
    assert bool(anlage["sent"]) is ok
