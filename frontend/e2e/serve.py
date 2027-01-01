"""Printloom für den Oberflächen-Test starten: eigener Temp-Datenordner, Netzwerk nur 127.*.

Aufruf: python e2e/serve.py <port> leer|farm
  leer  frische Installation
  farm  erfundener Drucker und Arm (beide nicht erreichbar), eine Datei, eine Warteschlange
"""
import os
import shutil
import socket
import sys
import tempfile
import time
from pathlib import Path

PORT, KIND = int(sys.argv[1]), sys.argv[2]
assert KIND in ("leer", "farm"), KIND
BACKEND = Path(__file__).resolve().parents[2] / "backend"
PREFIX = "printloom-ui-test-"

# Playwright beendet den Server hart, der Ordner bleibt dann liegen: alte hier wegräumen.
for old in Path(tempfile.gettempdir()).glob(PREFIX + "*"):
    if time.time() - old.stat().st_mtime > 86400:
        shutil.rmtree(old, ignore_errors=True)
DATA = tempfile.mkdtemp(prefix=PREFIX)
os.environ.update(PRINTLOOM_DATA_DIR=DATA, PRINTLOOM_NO_BROWSER="1", NO_PROXY="*", no_proxy="*")
os.environ.pop("PRINTLOOM_RUNTIME", None)
sys.dont_write_bytecode = True
# Auch auf diesem Rechner tabu: laufendes Printloom und Moonraker.
TABOO_PORTS = {7125, 8000, 8755, 8756}


def _local(host) -> bool:
    host = host.decode() if isinstance(host, bytes) else host
    return host in (None, "", "localhost", "::1") or str(host).startswith("127.")


def _check(address):
    if isinstance(address, tuple) and not _local(address[0]):
        raise OSError(10013, f"UI test: connection to {address[0]} blocked")
    if isinstance(address, tuple) and address[1] in TABOO_PORTS:
        raise OSError(10013, f"UI test: port {address[1]} blocked")


def _guard(original):
    def call(self, *args):
        _check(args[-1])
        return original(self, *args)
    return call


for _name in ("connect", "connect_ex", "sendto"):
    setattr(socket.socket, _name, _guard(getattr(socket.socket, _name)))
_getaddrinfo = socket.getaddrinfo


def _only_local(host, *args, **kwargs):
    if not _local(host):
        raise socket.gaierror(11001, "UI test: name lookup blocked")
    return _getaddrinfo(host, *args, **kwargs)


socket.getaddrinfo = _only_local
if sys.platform == "win32":                     # asyncio verbindet hier an socket.connect vorbei
    from asyncio.windows_events import IocpProactor
    _proactor_connect = IocpProactor.connect

    def _connect(self, conn, address):
        _check(address)
        return _proactor_connect(self, conn, address)
    IocpProactor.connect = _connect

sys.path.insert(0, str(BACKEND))
os.chdir(DATA)
import uvicorn  # noqa: E402
from app import paths  # noqa: E402

assert (paths.frontend_dir() / "index.html").exists(), "Zuerst bauen: npm run build"
from app.main import app  # noqa: E402

GCODE = """; HEADER_BLOCK_START
; total layer number: 100
; max_z_height: 20.00
; HEADER_BLOCK_END
; filament_colour = #FFFFFF
; filament_type = PLA
G28
G1 Z0.2 F600
G1 X100 Y100 F9000
G1 X150 Y150 E2
G1 Z20 F600
"""


def seed():
    from fastapi.testclient import TestClient
    client = TestClient(app, base_url=f"http://127.0.0.1:{PORT}")

    def post(path, **kwargs):
        reply = client.post("/api" + path, **kwargs)
        assert reply.status_code == 200, f"{path}: {reply.status_code} {reply.text[:300]}"
        return reply.json()

    # Port 9: dort lauscht nichts, die Geräte sind also „nicht erreichbar".
    post("/devices/", json={"name": "Testdrucker", "device_type": "bambu_lab", "model": "x1c",
                            "ip_address": "127.0.0.1", "port": 9, "mqtt_port": 9,
                            "serial_number": "00M00A000000000", "access_code": "00000000"})
    post("/devices/", json={"name": "Testarm", "device_type": "klipper",
                            "ip_address": "127.0.0.1", "port": 9})
    # Langer Name ohne Leerzeichen: sprengt schmale Seiten am ehesten.
    file = post("/files/upload", files={"file": ("Halterung_mit_sehr_langem_Namen_ohne_Leerzeichen_V12.gcode", GCODE)})
    post("/autofarm/queue/jobs", json={"fileId": file["id"], "count": 3})


if KIND == "farm":
    seed()
uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
