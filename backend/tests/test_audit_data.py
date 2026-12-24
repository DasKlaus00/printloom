"""Funde der Prüfung vom 23.12.2026: Daten, Dateien, Update und native Varianten.

Je Fund ein Test, der ohne die Korrektur fehlschlägt. Geräte, Docker und Shell-
Befehle sind Attrappen; nichts davon spricht mit einem echten System.
"""
import asyncio
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import types
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from fastapi import HTTPException  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.models.models import Base, Device, PrinterType, UploadedFile  # noqa: E402
from app.routers import autofarm, devices, filaments, files, system  # noqa: E402
from app.schemas.schemas import DeviceUpdate, FileMetaUpdate  # noqa: E402
from app.services import print_file, push, storage, support_log, support_report, updater  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()
    engine.dispose()


@pytest.fixture
def stillstand(monkeypatch):
    monkeypatch.setitem(autofarm._farm, "running", False)
    monkeypatch.setitem(autofarm._stress, "running", False)
    monkeypatch.setattr(autofarm, "_stress_task", None)


# ── D1: Druckhöhe ────────────────────────────────────────────────────────────
# Kopf wie von OrcaSlicer; variable Schichthöhe: 357 × 0,2 wären nur 71,4 mm.
KOPF = ("; HEADER_BLOCK_START\n; total layer number: 357\n; max_z_height: 100.00\n"
        "; HEADER_BLOCK_END\n; layer_height = 0.2\n")


def _dreimf(tmp_path, gcode):
    p = tmp_path / "teil.3mf"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("Metadata/plate_1.gcode", gcode)
    return str(p)


def test_3mf_variable_schichthoehe_nimmt_die_dateihoehe(tmp_path):
    h = print_file.object_height(_dreimf(tmp_path, KOPF), ".3mf", 1, margin_pct=0)
    assert h["computed_height_mm"] == 100.0


def test_schichtrechnung_gewinnt_wenn_sie_hoeher_ist(tmp_path):
    kopf = "; total layer number: 500\n; max_z_height: 10.00\n; layer_height = 0.2\n"
    h = print_file.object_height(_dreimf(tmp_path, kopf), ".3mf", 1, margin_pct=0)
    assert h["computed_height_mm"] == 100.0


def test_gcode_schichtmarke_ist_keine_gesamthoehe(tmp_path):
    p = tmp_path / "teil.gcode"
    p.write_text(KOPF + ";LAYER_CHANGE\n;HEIGHT:0.2\nG1 Z0.2\n;HEIGHT:0.28\nG1 Z100\n")
    h = print_file.object_height(str(p), ".gcode", margin_pct=0)
    assert h["computed_height_mm"] == 100.0


def test_gcode_ohne_kopf_misst_die_fahrten_trotz_schichtmarke(tmp_path):
    p = tmp_path / "teil.gcode"
    p.write_text(";HEIGHT:0.2\nG1 Z0.2\n;HEIGHT:0.2\nG1 Z42.0\n")
    assert print_file.height_gcode(str(p))["max_z_mm"] == 42.0


# ── D2: leere Pflichtfelder ──────────────────────────────────────────────────
@pytest.mark.parametrize("name", ["", "   ", None])
def test_leerer_dateiname_wird_abgelehnt(db, name):
    db.add(UploadedFile(filename="u.3mf", original_filename="Teil.3mf", file_type=".3mf",
                        file_path="u.3mf", file_size=1))
    db.commit()
    with pytest.raises(HTTPException) as e:
        _run(files.update_file_meta(1, FileMetaUpdate(original_filename=name), db))
    assert e.value.status_code == 400
    assert _run(files.list_files(db=db)).files[0].original_filename == "Teil.3mf"


@pytest.mark.parametrize("feld", [{"name": None}, {"name": " "}, {"ip_address": None},
                                  {"port": None}, {"use_tls": None}])
def test_leeres_geraete_pflichtfeld_wird_abgelehnt(db, feld):
    db.add(Device(name="X1C", device_type=PrinterType.BAMBU_LAB, ip_address="192.0.2.5", port=990))
    db.commit()
    with pytest.raises(HTTPException) as e:
        _run(devices.update_device(1, DeviceUpdate(**feld), db))
    assert e.value.status_code == 400
    row = db.query(Device).one()
    assert (row.name, row.ip_address, row.port) == ("X1C", "192.0.2.5", 990)


# ── D3/E2: Rollback ──────────────────────────────────────────────────────────
def test_rollback_raeumt_den_liegengebliebenen_container_weg(monkeypatch):
    """docker-py legt erst an und startet dann: Nach gescheitertem Start ist der Name belegt."""
    pytest.importorskip("docker")
    from docker.errors import APIError, NotFound

    belegt, gestartet = {}, []

    class Neu:
        def remove(self, force=False):
            belegt.clear()

    class Alt:
        image = types.SimpleNamespace(id="sha256:alt")
        attrs = {"Config": {"Image": "ghcr.io/x/printloom:beta"}, "HostConfig": {},
                 "NetworkSettings": {}}

        def stop(self, timeout=None):
            pass

        def remove(self, force=False):
            belegt.clear()

    class Containers:
        def __init__(self):
            belegt["printloom"] = Alt()

        def get(self, name):
            if name not in belegt:
                raise NotFound("weg")
            return belegt[name]

        def run(self, **kw):
            if kw["name"] in belegt:
                raise APIError("409 Conflict: name is already in use")
            belegt[kw["name"]] = Neu()
            if kw["image"] != "sha256:alt":
                raise APIError("port is already allocated")
            gestartet.append(kw["image"])

    images = types.SimpleNamespace(pull=lambda i: None,
                                   get=lambda i: types.SimpleNamespace(attrs={"Config": {}}))
    client = types.SimpleNamespace(images=images, containers=Containers())
    monkeypatch.setattr(updater, "_client", lambda: client)
    with pytest.raises(APIError, match="port is already allocated"):
        updater.recreate("ghcr.io/x/printloom:beta", "printloom")
    assert gestartet == ["sha256:alt"]


# ── D4: Update ohne Kanal ────────────────────────────────────────────────────
def test_update_ohne_kanal_bleibt_auf_beta(monkeypatch, stillstand):
    gezogen, gemerkt = [], []
    monkeypatch.setattr(system.paths, "RUNTIME", "docker")
    monkeypatch.setattr(system, "_running_channel", lambda: "beta")
    monkeypatch.setattr(system, "_container_state", lambda: ("alt", "x:beta"), raising=False)
    monkeypatch.setattr(system, "_write_update_marker", lambda d: None)
    monkeypatch.setattr(system, "_remember_channel", gemerkt.append)
    monkeypatch.setattr(updater, "docker_available", lambda: True)
    monkeypatch.setattr(updater, "pull_image", lambda img: gezogen.append(img) or (True, ""))
    monkeypatch.setattr(updater, "spawn_helper", lambda img, name: None)
    _run(system.trigger_update(system.UpdateIn()))
    assert gezogen == [f"{system.IMAGE_BASE}:beta"] and gemerkt == ["beta"]


# ── D5: Backup mit kaputter Datei ────────────────────────────────────────────
@pytest.fixture
def ablage(db, monkeypatch, tmp_path):
    class Offen:
        def __getattr__(self, name):
            return getattr(db, name)

        def close(self):
            pass

    geo, dash = tmp_path / "geometry.json", tmp_path / "dashboard.json"
    monkeypatch.setattr(system, "SessionLocal", Offen)
    monkeypatch.setattr(system, "_backup_files", lambda: [(str(geo), "geometry"),
                                                          (str(dash), "dashboard_layout")])
    return types.SimpleNamespace(geo=geo, dash=dash)


def test_backup_bricht_bei_kaputter_datei_ab(ablage):
    ablage.geo.write_text("{kaputt")
    with pytest.raises(HTTPException) as e:
        _run(system.export_backup())
    assert e.value.status_code == 409 and "geometry.json" in e.value.detail


def test_backup_nennt_ausgelassene_ansichtsdatei(ablage):
    ablage.geo.write_text("{}")
    ablage.dash.write_text("{kaputt")
    out = _run(system.export_backup())
    assert out["skipped_sections"] == ["dashboard_layout"] and "geometry" in out


# ── D6: Neubau derselben Version ─────────────────────────────────────────────
@pytest.mark.parametrize("jetzt, erwartet", [
    (("neu", "x:beta"), "ok"),
    (("neu", "sha256:alt"), "failed"),     # Rollback
    (("alt", "x:beta"), "failed"),         # nie neu aufgebaut
    (None, "failed"),                      # nicht lesbar ist nicht „geklappt"
])
def test_update_ergebnis_am_container(monkeypatch, tmp_path, jetzt, erwartet):
    monkeypatch.setattr(system, "_update_marker_path", lambda: str(tmp_path / "m.json"))
    monkeypatch.setattr(system, "_container_state", lambda: jetzt, raising=False)
    system._write_update_marker({"from_version": "1.1.93", "target_image": "x:beta",
                                 "from_container": "alt", "at": time.time() - 700})
    assert system.update_result("1.1.93")["state"] == erwartet


# ── D7: Wettläufe ────────────────────────────────────────────────────────────
def test_gleichzeitiges_hinzufuegen_verliert_kein_filament(monkeypatch, tmp_path):
    monkeypatch.setattr(filaments, "CUSTOM_PATH", str(tmp_path / "f.json"))
    echt = filaments._load_custom

    def langsam():
        data = echt()
        time.sleep(0.05)          # Fenster zwischen Lesen und Speichern
        return data

    monkeypatch.setattr(filaments, "_load_custom", langsam)
    neu = filaments.CustomFilament(brand="a", material="PLA", name="n", color_hex="#000000")
    threads = [threading.Thread(target=filaments.add_custom, args=(neu,)),
               threading.Thread(target=filaments.learn_filaments,
                                args=(filaments.LearnPayload(slots=[{"type": "PETG",
                                                                     "color": "#FFFFFF"}]),))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(f["material"] for f in echt()) == ["PETG", "PLA"]


@pytest.fixture
def push_ablage(monkeypatch, tmp_path):
    if not push.available():
        pytest.skip("pywebpush fehlt")
    monkeypatch.setattr(push, "VAPID_META_PATH", str(tmp_path / "vapid.json"))
    monkeypatch.setattr(push, "VAPID_PEM_PATH", str(tmp_path / "vapid_private.pem"))
    monkeypatch.setattr(push, "SUBS_PATH", str(tmp_path / "subs.json"))
    return tmp_path


def test_abo_waehrend_des_versands_bleibt(push_ablage, monkeypatch):
    push.add_subscription({"endpoint": "tot"})

    def versand(**kw):
        push.add_subscription({"endpoint": "neu"})
        raise push.WebPushException("weg", response=types.SimpleNamespace(status_code=410, text=""))

    monkeypatch.setattr(push, "webpush", versand)
    push.send_to_all("t")
    assert [s["endpoint"] for s in push._load_subs()] == ["neu"]


# ── D10: kaputte vapid.json ──────────────────────────────────────────────────
def test_kaputte_vapid_json_behaelt_den_schluessel(push_ablage):
    alt = push.public_key()
    pem = (push_ablage / "vapid_private.pem").read_bytes()
    (push_ablage / "vapid.json").write_text("{kaputt")
    assert push.public_key() == alt
    assert (push_ablage / "vapid_private.pem").read_bytes() == pem


def test_unbrauchbarer_schluessel_wird_gesichert_und_ersetzt(push_ablage):
    (push_ablage / "vapid_private.pem").write_bytes(b"halb")
    assert push.public_key()
    kopie = next(push_ablage.glob("vapid_private.pem.broken-*"))
    assert kopie.read_bytes() == b"halb"


# ── D8: Bericht und Diagnose nicht im Event-Loop ─────────────────────────────
@pytest.fixture
def lese_thread(monkeypatch):
    gesehen = []
    monkeypatch.setattr(support_log, "read_tail",
                        lambda n: gesehen.append(threading.get_ident()) or "")
    return gesehen


def test_diagnose_laeuft_neben_dem_event_loop(lese_thread):
    _run(system.download_diagnostics())
    assert lese_thread and lese_thread[0] != threading.get_ident()


def test_support_bericht_laeuft_neben_dem_event_loop(lese_thread, db):
    text = _run(support_report.build(db, "1.1.93"))
    assert "PRINTLOOM SUPPORT REPORT" in text
    assert lese_thread and lese_thread[0] != threading.get_ident()


# ── D9: Seriennummer nach dem Einspielen ─────────────────────────────────────
def test_eingespielte_seriennummer_steht_nicht_im_log(db, monkeypatch):
    monkeypatch.setattr(support_log, "_hidden", {})
    system._restore_devices(db, [{"name": "X1C", "device_type": "bambu_lab",
                                  "ip_address": "192.0.2.5", "port": 990,
                                  "serial_number": "00M00ATEST00042"}], {})
    assert "00M00ATEST00042" not in support_log.clean("device/00M00ATEST00042/report")


# ── E1/E4: Tray ──────────────────────────────────────────────────────────────
@pytest.fixture
def desktop(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "desktop"))
    import printloom_desktop
    return printloom_desktop


def test_tray_lehnt_bei_laufender_farm_ab(desktop, monkeypatch, stillstand):
    meldungen = []
    icon = types.SimpleNamespace(notify=lambda *a: meldungen.append(a))
    assert desktop._refuse_while_moving(icon) is False
    monkeypatch.setitem(autofarm._farm, "running", True)
    monkeypatch.setitem(autofarm._farm, "paused", True)
    assert desktop._refuse_while_moving(icon) is True and meldungen


def test_neustart_ist_eine_neue_instanz(desktop, monkeypatch):
    aufrufe = []
    monkeypatch.setattr(desktop.subprocess, "Popen", lambda cmd, env: aufrufe.append((cmd, env)))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "argv", ["Printloom.exe"])
    desktop._relaunch()
    (cmd, env), = aufrufe
    assert cmd == [sys.executable] and env["PYINSTALLER_RESET_ENVIRONMENT"] == "1"


# ── E1/E5: natives Linux-Update mit Attrappen statt System ───────────────────
SHA = "0123456789abcdef0123456789abcdef01234567"


def _bash():
    if sys.platform != "win32":
        return shutil.which("bash")
    git = shutil.which("git")     # System32\bash.exe wäre WSL
    for ordner in Path(git).parents if git else ():     # …\Git\cmd bzw. …\Git\mingw64\bin
        if (ordner / "bin" / "bash.exe").is_file() and (ordner / "usr").is_dir():
            return str(ordner / "bin" / "bash.exe")
    return None


def _update(tmp_path, running=False, commit=SHA, active=True, stress=None,
            skriptname="update-native.sh", args=(), channel=None, vorhanden=True):
    bash = _bash()
    if not bash:
        pytest.skip("keine bash")
    fake, app = tmp_path / "fake", tmp_path / "app"
    for d in (fake, app / "frontend", app / "backend", app / ".venv" / "bin"):
        d.mkdir(parents=True, exist_ok=True)
    (app / "backend" / "version.txt").write_text("1.1.93")
    if channel:
        (app / ".printloom-channel").write_text(channel + "\n")
    if vorhanden:
        (app / ".git").mkdir(exist_ok=True)
    pkg = tmp_path / "pkg.tar.gz"
    with tarfile.open(pkg, "w:gz") as tar:
        inhalt = {"dist/index.html": "neu"}
        if commit:
            inhalt["dist/build-commit.txt"] = commit + "\n"
        for name, text in inhalt.items():
            info = tarfile.TarInfo(name)
            info.size = len(text)
            tar.addfile(info, io.BytesIO(text.encode()))
    log = (tmp_path / "befehle.log").as_posix()

    def skript(path, body):
        path.write_bytes(("#!/usr/bin/env bash\n" + body + "\n").encode())
        path.chmod(0o755)

    skript(fake / "git", f'echo "git $*" >> "{log}"')
    skript(fake / "sudo", f'echo "sudo $*" >> "{log}"')
    skript(fake / "hostname", "echo host")
    skript(fake / "systemctl", f"exit {0 if active else 3}")
    # Versionsabfrage und venv als Attrappe, die Statusauswertung mit echtem Python.
    skript(fake / "python3", f'''case "$*" in
  *version_info*) echo 3.12 ;;
  "-m venv .venv") ;;
  *) exec "{Path(sys.executable).as_posix()}" "$@" ;;
esac''')
    skript(app / ".venv" / "bin" / "pip", f'echo "pip $*" >> "{log}"')
    status = json.dumps({"running": running})
    stress_status = json.dumps({"running": running if stress is None else stress})
    skript(fake / "curl", f'''out=""; url=""
while [ $# -gt 0 ]; do
  case "$1" in -o) out="$2"; shift ;; http*) url="$1" ;; esac
  shift
done
case "$url" in
  */api/autofarm/stress-test/*) echo '{stress_status}' ;;
  */api/autofarm/*) echo '{status}' ;;
  *.sha256) sha256sum "{pkg.as_posix()}" ;;
  *) cp "{pkg.as_posix()}" "$out" ;;
esac''')
    script = tmp_path / skriptname
    # Die Skripte laden nach /tmp: je Test ein eigener Ort, damit gleichzeitige Läufe sich
    # nicht gegenseitig das Paket überschreiben.
    text = (ROOT / "scripts" / skriptname).read_bytes().replace(b"\r\n", b"\n")
    ziel = (tmp_path / "dl").as_posix()
    if sys.platform == "win32":      # „C:/…" läse tar als Rechnernamen
        ziel = "/" + ziel[0].lower() + ziel[2:]
    script.write_bytes(text.replace(b"/tmp/printloom-dist", ziel.encode()))
    env = {**os.environ, "PRINTLOOM_DIR": app.as_posix(), "PRINTLOOM_FFMPEG": "0",
           "USER": "printloom"}
    env.pop("PRINTLOOM_PORT", None)
    env.pop("PRINTLOOM_CHANNEL", None)
    r = subprocess.run([bash, "-c",
                        'export PATH="$(cd "$1" && pwd):$PATH"; s="$2"; shift 2; exec bash "$s" "$@"',
                        "-", fake.as_posix(), script.as_posix(), *args],
                       env=env, capture_output=True, timeout=60)
    befehle = Path(log).read_text().splitlines() if Path(log).exists() else []
    return r, befehle


def test_natives_update_bricht_bei_laufender_farm_ab(tmp_path):
    r, befehle = _update(tmp_path, running=True)
    assert r.returncode != 0 and befehle == [], r.stderr


def test_natives_update_checkt_den_commit_des_pakets_aus(tmp_path):
    r, befehle = _update(tmp_path)
    assert r.returncode == 0, r.stderr
    assert f"git checkout --detach {SHA}" in befehle
    assert not any(b.startswith("git pull") for b in befehle)
    assert "sudo systemctl restart printloom" in befehle


def test_altes_paket_ohne_commit_laesst_sich_weiter_installieren(tmp_path):
    r, befehle = _update(tmp_path, commit=None, active=False)
    assert r.returncode == 0, r.stderr
    assert "git pull --ff-only" in befehle


def test_natives_update_bricht_bei_laufendem_stresstest_ab(tmp_path):
    r, befehle = _update(tmp_path, running=False, stress=True)
    assert r.returncode != 0 and befehle == [], r.stderr


def test_abgebrochenes_update_stellt_den_kanal_nicht_um(tmp_path):
    r, _ = _update(tmp_path, running=True, args=("beta",), channel="latest")
    assert r.returncode != 0
    assert (tmp_path / "app" / ".printloom-channel").read_text().strip() == "latest"


def test_update_mit_argument_wechselt_den_kanal(tmp_path):
    r, _ = _update(tmp_path, args=("beta",), channel="latest")
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "app" / ".printloom-channel").read_text().strip() == "beta"


# ── Native Installation ──────────────────────────────────────────────────────
def _install(tmp_path, **kw):
    return _update(tmp_path, skriptname="install-native.sh", **kw)


def _index(befehle, anfang):
    return next(i for i, b in enumerate(befehle) if b.startswith(anfang))


def test_installation_checkt_den_commit_des_pakets_vor_pip_aus(tmp_path):
    r, befehle = _install(tmp_path, active=False, vorhanden=False)
    assert r.returncode == 0, r.stderr
    assert _index(befehle, "git clone") < _index(befehle, f"git checkout --detach {SHA}") \
        < _index(befehle, "pip install -r")
    assert not any(b.startswith("git pull") for b in befehle)
    assert "sudo systemctl restart printloom" not in befehle


def test_installation_mit_altem_paket_ohne_commit(tmp_path):
    r, befehle = _install(tmp_path, commit=None, active=False)
    assert r.returncode == 0, r.stderr
    assert "git pull --ff-only" in befehle


@pytest.mark.parametrize("laeuft", [{"running": True}, {"stress": True}])
def test_neuinstallation_darueber_bricht_bei_laufender_farm_ab(tmp_path, laeuft):
    r, befehle = _install(tmp_path, channel="beta", **laeuft)
    assert r.returncode != 0 and befehle == [], r.stderr


def test_neuinstallation_darueber_behaelt_kanal_und_startet_neu(tmp_path):
    r, befehle = _install(tmp_path, channel="beta")
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "app" / ".printloom-channel").read_text().strip() == "beta"
    assert "sudo systemctl restart printloom" in befehle


# ── E5/E6/E9/E10: Build-Dateien ──────────────────────────────────────────────
def _text(*teile):
    return ROOT.joinpath(*teile).read_text(encoding="utf-8")


def test_ci_legt_den_commit_ins_paket():
    wf = _text(".github", "workflows", "docker-publish.yml")
    assert 'echo "$GITHUB_SHA" > frontend/dist/build-commit.txt' in wf


def test_ci_laesst_aeltere_laeufe_nicht_zuruecksetzen():
    wf = _text(".github", "workflows", "docker-publish.yml")
    assert "concurrency:" in wf and "cancel-in-progress: false" in wf
    for schritt in ("Build and push Docker image", "Publish rolling native release"):
        kopf = wf.split(f"- name: {schritt}\n", 1)[1][:120]
        assert "if: steps.tip.outputs.stale != 'true'" in kopf


def test_installer_update_ueberschreibt_abgeschalteten_autostart_nicht():
    iss = _text("desktop", "installer.iss")
    assert "Check: AutostartSchreiben" in iss
    assert "RegValueExists(HKCU" in iss and "function PrepareToInstall" in iss
    # Nur still wird der Haken übergangen; im Assistenten ist er beim Update vorbelegt.
    assert "(not WizardSilent) or (not WarInstalliert)" in iss
    assert "WizardSelectTasks('!startup')" in iss


@pytest.mark.parametrize("tag,alt", [("v1.1.93", True), ("v1.1.100", False)])
def test_ci_alter_tag_setzt_latest_nicht_zurueck(tmp_path, tag, alt):
    bash = _bash()
    if not bash:
        pytest.skip("keine bash")
    wf = _text(".github", "workflows", "docker-publish.yml")
    block = wf.split("- name: Check newest tag\n", 1)[1].split("run: |\n", 1)[1].split("\n\n", 1)[0]
    refs = "".join(f"abc\\trefs/tags/{t}\\n" for t in ("v1.1.9", "v1.1.100", "v1.1.93"))
    script = tmp_path / "step.sh"
    script.write_bytes((f"git() {{ printf '{refs}'; }}\n" + block + "\n").encode())
    out = tmp_path / "output"
    out.write_text("")
    r = subprocess.run([bash, script.as_posix()], capture_output=True, timeout=30,
                       env={**os.environ, "GITHUB_REF_NAME": tag, "GITHUB_OUTPUT": out.as_posix()})
    assert r.returncode == 0, r.stderr
    assert ("older=true" in out.read_text()) is alt
    assert "latest=${{ steps.newest.outputs.older == 'true' && 'false' || 'auto' }}" in wf


# ── Rollback per ID: Der Kanal ist nicht am Image ablesbar ───────────────────
@pytest.mark.parametrize("image", [
    "sha256:" + "a1" * 32,
    "ghcr.io/dasklaus00/printloom@sha256:" + "a1" * 32,
    "ghcr.io/dasklaus00/printloom:latest@sha256:" + "a1" * 32,
])
def test_image_per_id_nimmt_den_gespeicherten_kanal(monkeypatch, stillstand, image):
    from app.services import appsettings
    monkeypatch.setattr(system.paths, "RUNTIME", "docker")
    monkeypatch.setattr(updater, "docker_available", lambda: True)
    monkeypatch.setattr(updater, "current_image", lambda name: image)
    monkeypatch.setattr(appsettings, "read_update_channel", lambda: "beta")
    assert system._running_channel() == "beta"

    async def aelter(current, channel):
        return {"latest": "0.0.1"}

    gezogen = []
    monkeypatch.setattr(system, "_version_check", aelter)
    monkeypatch.setattr(updater, "pull_image", lambda img: gezogen.append(img) or (True, ""))
    with pytest.raises(HTTPException) as e:
        _run(system.trigger_update(system.UpdateIn(channel="latest")))
    assert e.value.status_code == 409 and e.value.detail["error"] == "ZURUECKSTUFEN"
    assert gezogen == []


def _docker_attrappe(monkeypatch, tmp_path, image):
    from app.services import appsettings
    stand = {"image": image}
    monkeypatch.setattr(appsettings, "_channel_file", lambda: str(tmp_path / "update_channel.json"))
    monkeypatch.setattr(system, "_update_marker_path", lambda: str(tmp_path / "m.json"))
    monkeypatch.setattr(system.paths, "RUNTIME", "docker")
    monkeypatch.setattr(system, "_container_state", lambda: ("alt", stand["image"]))
    monkeypatch.setattr(updater, "docker_available", lambda: True)
    monkeypatch.setattr(updater, "current_image", lambda name: stand["image"])
    monkeypatch.setattr(updater, "pull_image", lambda img: (True, ""))
    monkeypatch.setattr(updater, "spawn_helper", lambda img, name: None)
    return stand, appsettings


@pytest.mark.parametrize("von,nach", [("beta", "latest"), ("latest", "beta")])
def test_rollback_laesst_den_bisherigen_kanal_stehen(monkeypatch, tmp_path, stillstand, von, nach):
    stand, appsettings = _docker_attrappe(monkeypatch, tmp_path, f"{system.IMAGE_BASE}:{von}")
    _run(system.trigger_update(system.UpdateIn(channel=nach, confirm_downgrade=True)))
    stand["image"] = "sha256:" + "a1" * 32        # der Helfer hat zurückgerollt
    system.sync_update_channel()                  # Neustart
    assert appsettings.read_update_channel() == von and system._running_channel() == von


def test_gelungener_wechsel_wird_beim_start_gemerkt(monkeypatch, tmp_path, stillstand):
    stand, appsettings = _docker_attrappe(monkeypatch, tmp_path, f"{system.IMAGE_BASE}:latest")
    _run(system.trigger_update(system.UpdateIn(channel="beta", confirm_downgrade=True)))
    stand["image"] = f"{system.IMAGE_BASE}:beta"
    system.sync_update_channel()
    assert appsettings.read_update_channel() == "beta"


# ── Kaputte Datei: nie über die echten Daten speichern ───────────────────────
def _speicherwege():
    from app.routers import project
    from app.services import ams_match, appsettings, online, profiles
    lang = system.LangPackIn(code="fr", strings={"a": "b"})
    return {
        "projekt":        (project, "PROJECT_PATH", lambda: project.create_project(project.CreatePayload())),
        "projekt_fertig": (project, "PROJECT_PATH", lambda: project.mark_item_printed("it_1")),
        "ams":            (ams_match, "FILE_AMSMAP_PATH", lambda: ams_match.save_file_map(3, "0")),
        "profil":         (profiles, "_lib_path", lambda: profiles.save_local({"name": "A"})),
        "profil_weg":     (profiles, "_lib_path", lambda: profiles.delete_local("A")),
        "export":         (profiles, "_seq_path", lambda: profiles.build_profile("p", "", "", [])),
        "sprache":        (appsettings, "_ui_language_file", lambda: appsettings.write_ui_language("en")),
        "online":         (online, "_settings_file", lambda: online.write_settings({"consented": True})),
        "push_neu":       (push, "SUBS_PATH", lambda: push.add_subscription({"endpoint": "https://p.invalid/1"})),
        "push_weg":       (push, "SUBS_PATH", lambda: push.remove_subscription("https://p.invalid/1")),
        "paket_neu":      (system, "_langpacks_file", lambda: _run(system.lang_import(lang))),
        "paket_weg":      (system, "_langpacks_file", lambda: _run(system.lang_delete("fr"))),
    }


@pytest.mark.parametrize("weg", list(_speicherwege()))
def test_speichern_ueberschreibt_keine_kaputte_datei(monkeypatch, tmp_path, weg):
    modul, name, tun = _speicherwege()[weg]
    pfad = tmp_path / "daten.json"
    pfad.write_text('{"halb": [', encoding="utf-8")
    ersatz = str(pfad) if name.isupper() else (lambda: str(pfad))
    monkeypatch.setattr(modul, name, ersatz)
    with pytest.raises(storage.BrokenFile):
        tun()
    assert pfad.read_text(encoding="utf-8") == '{"halb": ['


@pytest.mark.parametrize("key,vorgabe", [("online_settings", {}), ("push_subs", []), ("langpacks", {})])
def test_weitere_dateien_lassen_sich_zuruecksetzen(monkeypatch, tmp_path, stillstand, key, vorgabe):
    pfad = tmp_path / "daten.json"
    pfad.write_text("{kaputt", encoding="utf-8")
    assert key in [k for _, k in system._data_files()]
    monkeypatch.setattr(system, "_data_files", lambda: [(str(pfad), key)])
    _run(system.reset_data_file(key))
    assert json.loads(pfad.read_text(encoding="utf-8")) == vorgabe


def test_ablehnung_nennt_den_weg(monkeypatch, tmp_path):
    """Über HTTP: 503 DATEI_UNLESBAR, daraus macht die Oberfläche „System → Datenspeicher"."""
    from fastapi.testclient import TestClient

    from app.main import app
    from app.routers import project
    pfad = tmp_path / "project.json"
    pfad.write_text("{kaputt", encoding="utf-8")
    monkeypatch.setattr(project, "PROJECT_PATH", str(pfad))
    r = TestClient(app).post("/api/project/", json={"name": "Neu"},
                             headers={"Sec-Printloom-Client": "test"})
    assert r.status_code == 503 and r.json()["detail"] == "DATEI_UNLESBAR"
    assert pfad.read_text(encoding="utf-8") == "{kaputt"


# ── Datenspeicher: Projekte, Profile, AMS-Zuordnung ──────────────────────────
NEUE_DATEIEN = [("projects", "project.json", {"projects": []}, []),
                ("profiles", "profiles.json", [], {}),
                ("file_ams_map", "file_ams_map.json", {}, [])]


@pytest.mark.parametrize("key,datei,vorgabe,falsch", NEUE_DATEIEN)
@pytest.mark.parametrize("abgeschnitten", [True, False])
def test_kaputte_datei_laesst_sich_melden_und_zuruecksetzen(
        db, monkeypatch, tmp_path, stillstand, key, datei, vorgabe, falsch, abgeschnitten):
    pfad = tmp_path / datei
    pfad.write_text('{"x": [' if abgeschnitten else json.dumps(falsch), encoding="utf-8")
    monkeypatch.setattr(system, "SessionLocal", lambda: db)
    monkeypatch.setattr(system, "_backup_files", lambda: [(str(pfad), key)])
    eintrag = next(f for f in _run(system.data_files())["files"] if f["key"] == key)
    assert eintrag["broken"] is True and eintrag["resettable"] is True
    with pytest.raises(HTTPException) as e:
        system._build_backup(False, None)
    assert e.value.status_code == 409
    _run(system.reset_data_file(key))
    assert json.loads(pfad.read_text(encoding="utf-8")) == vorgabe
    assert system._build_backup(False, None)[key] == vorgabe


def test_schluessel_der_regeln_gibt_es_im_backup():
    assert set(system._data_file_rules()) <= {k for _, k in system._data_files()}


@pytest.mark.parametrize("key,inhalt", [
    ("projects", {"projects": [{"id": "p_1", "name": "A", "items": []}]}),
    ("projects", {"name": "Alt", "items": []}),          # Einzelprojekt-Altform
    ("profiles", [{"name": "Profil", "components": {}}]),
    ("file_ams_map", {"3": "0,2"}),
])
def test_alte_gueltige_backups_werden_weiter_angenommen(key, inhalt):
    assert system._prepare_section(key, inhalt) == (inhalt, None)


# ── Filament-Bibliothek nur unter ihrer Sperre ersetzen ──────────────────────
@pytest.mark.parametrize("weg", ["reset", "import"])
def test_filamente_warten_auf_die_sperre(monkeypatch, tmp_path, stillstand, weg):
    pfad = tmp_path / "filaments_custom.json"
    pfad.write_text("{kaputt" if weg == "reset" else "[]", encoding="utf-8")
    monkeypatch.setattr(system, "_backup_files", lambda: [(str(pfad), "filaments")])
    neu = [{"id": "f1", "material": "PLA"}]

    def lauf():
        if weg == "reset":
            _run(system.reset_data_file("filaments"))
        else:
            _run(system._import_backup({"schema": system.BACKUP_SCHEMA, "filaments": neu}))

    vorher = pfad.read_text(encoding="utf-8")
    t = threading.Thread(target=lauf, daemon=True)
    with filaments._LOCK:
        t.start()
        t.join(0.5)
        assert t.is_alive() and pfad.read_text(encoding="utf-8") == vorher
    t.join(10)
    assert not t.is_alive()
    assert json.loads(pfad.read_text(encoding="utf-8")) == ([] if weg == "reset" else neu)


# ── E5/E6/E9/E10: Build-Dateien

def test_plugin_kopf_nennt_die_eigene_version():
    import re
    s = _text("orca-plugin", "printloom_orca.py")
    assert re.search(r'^# version = "(.+)"', s, re.M)[1] == re.search(r'^VERSION = "(.+)"', s, re.M)[1]
