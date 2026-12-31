"""KI-Zugriff (MCP, /api/mcp): Zugang, Protokoll beider Generationen, Werkzeuge.

Die Werkzeuge laufen gegen die echten Endpunkte derselben App; ersetzt sind nur Geräte,
Dateipfade und die Datenbank.
"""
import asyncio
import gzip
import io
import json
import zipfile

import httpx
import pytest

pytest.importorskip("fastapi")

from conftest import api_routes                # noqa: E402
from fastapi.testclient import TestClient      # noqa: E402
from sqlalchemy import create_engine           # noqa: E402
from sqlalchemy.orm import sessionmaker        # noqa: E402
from sqlalchemy.pool import StaticPool         # noqa: E402

from app.db.database import get_db             # noqa: E402
from app.main import app                       # noqa: E402
from app.models.models import Base, Device, PrinterType, UploadedFile   # noqa: E402
from app.routers import autofarm, files, mcp, slicer                    # noqa: E402
from app.services import credentials, farm_help, mcp_access, mcp_tools  # noqa: E402

META = "io.modelcontextprotocol/"
SAFE = ("; filament_colour = #0078BF\n; filament_type = PLA\nG28\nG90\nG1 Z0.2 F600\n"
        "G1 X100 Y100 E1\nG1 Z60\nG1 X120 Y120 E2\n; filament used [g] = 25.50\n")
CRASH = SAFE.replace("G1 X120 Y120 E2", "G1 X5 Y100 E2")


@pytest.fixture(autouse=True)
def access(tmp_path, monkeypatch):
    path = tmp_path / "mcp_access.json"
    monkeypatch.setattr(mcp_access, "access_file", lambda: str(path))
    mcp._uploads.clear()
    yield path
    mcp._uploads.clear()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def db(tmp_path, monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    for mod in (slicer, autofarm):
        monkeypatch.setattr(mod, "SessionLocal", Session)
    monkeypatch.setattr(files, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(autofarm, "QUEUE_PATH", str(tmp_path / "queue.json"))
    monkeypatch.setattr(slicer.bambu_manager, "fetch_status", lambda *a, **k: None)
    for key, value in {"running": False, "paused": False, "jobs": [], "_queue_next_id": 1,
                       "error": None, "error_class": None, "recovery": None, "paused_by": None,
                       "needs_home": False, "hand_moved": False, "bed": "empty", "arm": dict(autofarm._ARM_EMPTY)}.items():
        monkeypatch.setitem(autofarm._farm, key, value)

    def override():
        s = Session()
        try:
            yield s
        finally:
            s.close()
    app.dependency_overrides[get_db] = override
    s = Session()
    s.add(Device(name="X1C", device_type=PrinterType.BAMBU_LAB, model="x1c", ip_address="10.0.0.5",
                 port=990, serial_number="00M00A000000000", access_code="12345678"))
    s.commit()
    yield s
    app.dependency_overrides.pop(get_db, None)
    s.close()
    engine.dispose()


def _key(mode="control"):
    mcp_access.set_mode(mode)
    return mcp_access.new_key()


def _post(client, key, method, params=None, mid=1, **headers):
    msg = {"jsonrpc": "2.0", "method": method}
    if mid is not None:
        msg["id"] = mid
    if params is not None:
        msg["params"] = params
    return client.post("/api/mcp", json=msg, headers={"Authorization": f"Bearer {key}", **headers})


def _tool(client, key, name, /, **args):
    return _post(client, key, "tools/call", {"name": name, "arguments": args}).json()["result"]


def _modern(client, key, method, params=None, version=mcp.MODERN, **headers):
    params = {**(params or {}), "_meta": {META + "protocolVersion": version, META + "clientCapabilities": {}}}
    return _post(client, key, method, params,
                 **{"MCP-Protocol-Version": version, "Mcp-Method": method, **headers})


# ── Zugang ───────────────────────────────────────────────────────────────────

def test_vorgabe_ist_aus(client):
    r = client.get("/api/system/ai-access").json()
    assert r.pop("rights") and r == {"mode": "off", "has_key": False, "key_end": "", "created_at": None}
    assert _post(client, "egal", "tools/list").status_code == 403


def test_nur_mit_richtigem_schluessel(client):
    key = _key("read")
    for bad in ("", "falsch", key[:-1]):
        r = _post(client, bad, "tools/list")
        assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"
    assert _post(client, key, "tools/list").status_code == 200
    r = client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
                    headers={"X-Printloom-Key": key, "Authorization": "Basic YTpi"})
    assert r.json()["result"] == {}


def test_schluessel_nur_einmal_sichtbar_und_neuer_ersetzt_alten(client, access):
    client.put("/api/system/ai-access", json={"mode": "read"})
    first = client.post("/api/system/ai-access/key").json()["key"]
    assert first not in access.read_text() and first not in client.get("/api/system/ai-access").text
    assert all(credentials.is_secret_key(k) for k in json.loads(access.read_text()) if "hash" in k)
    second = client.post("/api/system/ai-access/key").json()["key"]
    assert _post(client, first, "ping").status_code == 401
    assert _post(client, second, "ping").status_code == 200


def test_verwaltung_liegt_nicht_unter_dem_mcp_pfad(client):
    """/api/mcp darf am Proxy ohne Anmeldung sein, Betriebsart und Schlüssel nie."""
    paths = {p for p in api_routes(app) if p.startswith("/api/mcp")}
    assert paths == {"/api/mcp", "/api/mcp/upload"}


@pytest.mark.parametrize("was, status", [("off", 403), ("key", 401), ("read", 200)])
def test_entzogen_waehrend_die_anfrage_ankommt(client, monkeypatch, was, status):
    key, echt, gelaufen = _key(), mcp._body, []

    async def empfangen(request):
        msg = await echt(request)
        mcp_access.new_key() if was == "key" else mcp_access.set_mode(was)
        return msg

    async def run(api, args):
        gelaufen.append(1)
    monkeypatch.setattr(mcp, "_body", empfangen)
    monkeypatch.setattr(mcp_tools.TOOLS["pause_farm"], "run", run)
    r = _post(client, key, "tools/call", {"name": "pause_farm", "arguments": {}})
    assert r.status_code == status and not gelaufen
    assert status != 200 or r.json()["result"]["isError"]


def test_unbekannte_betriebsart(client):
    assert client.put("/api/system/ai-access", json={"mode": "alles"}).status_code == 400


def test_kaputte_datei_heisst_nie_offen(client, access):
    key = _key()
    access.write_text("{kaputt")
    assert _post(client, key, "tools/list").status_code == 503
    assert client.post("/api/system/ai-access/key").status_code == 503
    assert access.read_text() == "{kaputt"


def test_fremde_webseite_bleibt_gesperrt(client):
    key = _key()
    assert _post(client, key, "ping", Origin="https://boese.example").status_code == 403


# ── Protokoll ────────────────────────────────────────────────────────────────

def test_alter_client_meldet_sich_an(client):
    key = _key()
    for wanted, got in (("2025-06-18", "2025-06-18"), ("1999-01-01", mcp.LEGACY[0])):
        r = _post(client, key, "initialize", {"protocolVersion": wanted, "capabilities": {},
                                              "clientInfo": {"name": "t", "version": "1"}}).json()["result"]
        assert r["protocolVersion"] == got and r["capabilities"] == {"tools": {}}
        assert r["serverInfo"]["name"] == "printloom"
    r = _post(client, key, "notifications/initialized", mid=None)
    assert r.status_code == 202 and r.content == b""


def test_neuer_client_ohne_anmeldung(client):
    key = _key()
    r = _modern(client, key, "server/discover").json()["result"]
    assert r["resultType"] == "complete" and r["supportedVersions"][0] == mcp.MODERN
    assert r["_meta"][META + "serverInfo"]["name"] == "printloom"
    r = _modern(client, key, "tools/list").json()["result"]
    assert r["ttlMs"] == 0 and r["cacheScope"] == "private" and r["tools"]


@pytest.mark.parametrize("kw,code", [
    ({"version": "1900-01-01"}, mcp.BAD_VERSION),
    ({"Mcp-Method": "tools/call"}, mcp.HEADER_MISMATCH),
    ({"MCP-Protocol-Version": "2025-11-25"}, mcp.HEADER_MISMATCH),
])
def test_neue_kopfzeilen_muessen_passen(client, kw, code):
    r = _modern(client, _key(), "tools/list", **kw)
    assert r.status_code == 400 and r.json()["error"]["code"] == code


def test_neuer_client_werkzeugname_im_kopf(client):
    key = _key()
    call = {"name": "get_farm_log", "arguments": {}}
    assert _modern(client, key, "tools/call", call).json()["error"]["code"] == mcp.HEADER_MISMATCH
    ok = _modern(client, key, "tools/call", call, **{"Mcp-Name": "get_farm_log"}).json()["result"]
    assert ok["resultType"] == "complete" and ok["isError"] is False


def test_unbekannte_methode(client):
    key = _key()
    old, new = _post(client, key, "resources/list"), _modern(client, key, "resources/list")
    assert old.status_code == 200 and new.status_code == 404
    assert old.json()["error"]["code"] == new.json()["error"]["code"] == mcp.NO_METHOD


@pytest.mark.parametrize("body", [b"{", b"[]", b"1", b"null", b'{"jsonrpc":"2.0","id":1}', b"\xff",
                                  b'{"jsonrpc":"2.0","id":null,"method":"ping"}',
                                  b'{"jsonrpc":"2.0","id":1,"method":["x"]}', b"[" * 5000])
def test_unsinn_ist_nie_ein_500(client, body):
    r = client.post("/api/mcp", content=body, headers={"Authorization": f"Bearer {_key()}"})
    assert r.status_code == 400 and "error" in r.json()


def test_zu_grosse_anfrage(client):
    r = client.post("/api/mcp", content=b" " * (mcp.MAX_BODY + 1),
                    headers={"Authorization": f"Bearer {_key()}"})
    assert r.status_code == 413


def test_sammelanfrage(client):
    r = client.post("/api/mcp", headers={"Authorization": f"Bearer {_key()}"}, json=[
        {"jsonrpc": "2.0", "id": 1, "method": "ping"}, {"jsonrpc": "2.0", "method": "notifications/x"}])
    assert r.json() == [{"jsonrpc": "2.0", "id": 1, "result": {}}]


def test_get_und_suche_nach_anmeldung(client):
    assert client.get("/api/mcp").status_code == 405
    assert client.get("/.well-known/oauth-protected-resource").status_code == 404


# ── Werkzeuge ────────────────────────────────────────────────────────────────

def test_nur_lesen_zeigt_und_erlaubt_kein_steuern(client, db):
    key = _key("read")
    tools = _post(client, key, "tools/list").json()["result"]["tools"]
    assert tools and all(t["annotations"]["readOnlyHint"] for t in tools)
    for t in mcp_tools.TOOLS.values():
        if t.control:
            r = _tool(client, key, t.name)
            assert r["isError"] and "read-only" in r["content"][0]["text"], t.name


def test_schema_jedes_werkzeugs():
    for t in mcp_tools.TOOLS.values():
        s = t.public()["inputSchema"]
        assert s["type"] == "object" and s["additionalProperties"] is False
        assert set(t.required) <= set(t.props)
        assert all(p["type"] in mcp_tools._TYPES for p in t.props.values())


@pytest.mark.parametrize("args", [{}, {"file_id": "1"}, {"file_id": True}, {"file_id": 0},
                                  {"file_id": 1, "x": 1}])
def test_argumente_werden_geprueft(client, db, args):
    assert _tool(client, _key(), "get_file", **args)["isError"]


def test_status_und_geraete_ohne_adresse(client, db):
    key = _key("read")
    s = _tool(client, key, "get_status")["structuredContent"]
    assert s["farm"]["running"] is False and s["emergency_stop_active"] is False
    assert s["farm_printer"]["name"] == "X1C"
    text = _tool(client, key, "list_printers")["content"][0]["text"]
    assert "X1C" in text
    assert not any(x in text for x in ("10.0.0.5", "00M00A", "12345678"))


@pytest.mark.parametrize("name", ["list_queue", "list_files", "get_rack", "get_history", "get_farm_log"])
def test_lesende_werkzeuge(client, db, name):
    r = _tool(client, _key("read"), name)
    assert r["isError"] is False and isinstance(r["structuredContent"], dict)


def test_kamera_als_bild(client, db, monkeypatch):
    from app.routers import printer
    from app.services import appsettings
    monkeypatch.setattr(appsettings, "camera_disabled", lambda: False)
    monkeypatch.setattr(printer, "_camera_enabled", lambda *a: True)
    monkeypatch.setattr(printer.camera, "single_frame", lambda *a: b"\xff\xd8\xffbild")
    c = _tool(client, _key("read"), "get_camera_image", device_id=1)["content"][0]
    assert c["type"] == "image" and c["mimeType"] == "image/jpeg" and c["data"]


def _three_mf(tmp_path, *plates):
    p = tmp_path / "quelle.3mf"
    with zipfile.ZipFile(p, "w") as z:
        for i, gcode in enumerate(plates, 1):
            z.writestr(f"Metadata/plate_{i}.gcode", gcode)
    return p.read_bytes()


def _upload(client, key, data, name="Teil.gcode.3mf", **kw):
    url = _tool(client, key, "create_upload", filename=name, **kw)["structuredContent"]["url"]
    assert url.startswith("http://testserver/api/mcp/upload?ticket=")
    return url, client.put(url, content=data)


def test_hochladen_einreihen_umsortieren_entfernen(client, db, tmp_path):
    key = _key()
    url, r = _upload(client, key, _three_mf(tmp_path, SAFE, SAFE), name="C:\\x\\Teil.gcode.3mf")
    assert r.status_code == 200 and r.json()["queued"] is False
    fid = r.json()["file_id"]
    assert db.get(UploadedFile, fid).original_filename == "Teil.gcode.3mf"
    assert client.put(url, content=b"x").status_code == 404          # Link gilt einmal

    info = _tool(client, key, "get_file", file_id=fid)["structuredContent"]
    assert [c["plate"] for c in info["arm_collision_check"]] == [1, 2]
    added = _tool(client, key, "add_to_queue", file_id=fid)["structuredContent"]["added"]
    ids = [j["id"] for j in added]
    assert [j["plate"] for j in added] == [1, 2]
    jobs = _tool(client, key, "reorder_queue", job_ids=ids[::-1])["structuredContent"]["jobs"]
    assert [j["id"] for j in jobs] == ids[::-1]
    assert len(_tool(client, key, "remove_from_queue", job_id=ids[0])["structuredContent"]["jobs"]) == 1


def _file(db, name, folder_id=None):
    f = UploadedFile(filename=name, original_filename=name, file_type=".gcode", file_path=name,
                     file_size=1, folder_id=folder_id)
    db.add(f)
    db.commit()
    return f.id


def test_ordner_anlegen_und_dateien_verschieben(client, db):
    key = _key()
    a, b, c = (_file(db, n) for n in ("a.gcode", "b.gcode", "c.gcode"))
    out = _tool(client, key, "create_folder", name=" Halter ")["structuredContent"]
    assert out["created"] and out["folder"]["name"] == "Halter"
    top = out["folder"]["id"]
    sub = _tool(client, key, "create_folder", name="V2", parent_id=top)["structuredContent"]["folder"]
    assert sub["path"] == "Halter / V2" and sub["parent_id"] == top
    # Wiederholt aufgerufen: kein zweiter Ordner; unter anderem Ordner schon.
    again = _tool(client, key, "create_folder", name="halter", parent_id=0)["structuredContent"]
    assert again["created"] is False and again["folder"]["id"] == top
    assert _tool(client, key, "create_folder", name="V2")["structuredContent"]["created"] is True

    moved = _tool(client, key, "move_files", file_ids=[a, b, a], folder_id=sub["id"])["structuredContent"]
    assert moved["moved_to"] == "Halter / V2" and [f["id"] for f in moved["files"]] == [a, b]

    def names(**kw):
        return {f["original_filename"] for f in _tool(client, key, "list_files", **kw)["structuredContent"]["files"]}
    assert names(folder_id=sub["id"]) == {"a.gcode", "b.gcode"} and names(folder_id=0) == {"c.gcode"}
    assert names() == {"a.gcode", "b.gcode", "c.gcode"}
    rows = _tool(client, key, "list_folders")["structuredContent"]["folders"]
    assert {f["path"]: f["file_count"] for f in rows} == {"Halter": 0, "Halter / V2": 2, "V2": 0}

    back = _tool(client, key, "move_files", file_ids=[a], folder_id=0)["structuredContent"]
    assert back["moved_to"] == "top level" and names(folder_id=0) == {"a.gcode", "c.gcode"}


def test_verschieben_ganz_oder_gar_nicht(client, db):
    key = _key()
    fid = _file(db, "a.gcode")
    ziel = _tool(client, key, "create_folder", name="Ziel")["structuredContent"]["folder"]["id"]
    out = _tool(client, key, "move_files", file_ids=[fid, 999], folder_id=ziel)
    assert out["isError"] and "Nothing was moved" in out["content"][0]["text"]
    for args in ({"file_ids": [fid], "folder_id": 999}, {"file_ids": [fid]}, {"file_ids": [], "folder_id": ziel},
                 {"file_ids": [0], "folder_id": ziel}, {"file_ids": [fid], "folder_id": -1}):
        assert _tool(client, key, "move_files", **args)["isError"], args
    db.expire_all()
    assert db.get(UploadedFile, fid).folder_id is None
    for args in ({"name": "  "}, {"name": "x", "parent_id": 999}):
        assert _tool(client, key, "create_folder", **args)["isError"], args
    assert _tool(client, key, "list_files", folder_id=999)["isError"]
    assert _tool(client, key, "list_files", folder_id=ziel, search="a")["isError"]


def test_verschieben_nennt_was_schon_verschoben_ist(client, db, monkeypatch):
    key = _key()
    a, b, c = (_file(db, n) for n in ("a.gcode", "b.gcode", "c.gcode"))
    ziel = _tool(client, key, "create_folder", name="Ziel")["structuredContent"]["folder"]["id"]
    echt = mcp_tools.Api.raw

    async def raw(self, method, path, **kw):
        if method == "PATCH" and path == f"/files/{b}":
            raise mcp_tools.ToolError("Datei nicht gefunden")
        return await echt(self, method, path, **kw)
    monkeypatch.setattr(mcp_tools.Api, "raw", raw)
    text = _tool(client, key, "move_files", file_ids=[a, b, c], folder_id=ziel)["content"][0]["text"]
    assert f"Stopped at file {b}" in text and f"Already moved: [{a}]" in text
    db.expire_all()
    assert [db.get(UploadedFile, i).folder_id for i in (a, b, c)] == [ziel, None, None]


def test_ordner_waehrend_des_hochladens_geloescht(client, db, monkeypatch):
    ordner = client.post("/api/folders/", json={"name": "Weg"}).json()["id"]

    def guard(path):
        assert client.delete(f"/api/folders/{ordner}").status_code == 200
    monkeypatch.setattr(files.print_file, "zip_guard", guard)
    r = client.post("/api/files/upload", params={"folder_id": ordner}, files={"file": ("b.gcode", b"G28")})
    assert r.status_code == 200 and r.json()["folder_id"] is None


def test_unbekannter_zielordner_laesst_keine_datei_verschwinden(client, db):
    fid = _file(db, "a.gcode")
    assert client.patch(f"/api/files/{fid}", json={"folder_id": 999}).status_code == 404
    r = client.post("/api/files/upload", params={"folder_id": 999}, files={"file": ("b.gcode", b"G28")})
    assert r.status_code == 404
    db.expire_all()
    assert [(f.id, f.folder_id) for f in db.query(UploadedFile)] == [(fid, None)]
    assert client.patch(f"/api/files/{fid}", json={"tags": "x"}).status_code == 200


def test_kollisionsgefahr_wird_nie_eingereiht(client, db, tmp_path):
    key = _key()
    r = _upload(client, key, _three_mf(tmp_path, SAFE, CRASH), add_to_queue=True)[1].json()
    assert r["held"] and not r["queued"]
    out = _tool(client, key, "add_to_queue", file_id=r["file_id"])
    assert out["isError"] and "Not queued" in out["content"][0]["text"]
    assert autofarm._farm["jobs"] == []


def test_hochladen_nur_druckdateien_und_nur_mit_freigabe(client, db):
    key = _key()
    assert _tool(client, key, "create_upload", filename="a.exe")["isError"]
    url = _tool(client, key, "create_upload", filename="a.gcode")["structuredContent"]["url"]
    client.put("/api/system/ai-access", json={"mode": "read"})
    assert client.put(url, content=SAFE.encode()).status_code == 404


def test_hochlade_link_laeuft_ab(client, db, monkeypatch):
    key = _key()
    url = _tool(client, key, "create_upload", filename="a.gcode")["structuredContent"]["url"]
    now = mcp.time.monotonic()
    monkeypatch.setattr(mcp.time, "monotonic", lambda: now + mcp.UPLOAD_TTL_S + 1)
    assert client.put(url, content=SAFE.encode()).status_code == 404


def test_adresse_im_befehl_nur_harmlos(client, db):
    r = client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
        "name": "create_upload", "arguments": {"filename": "a.gcode"}}},
        headers={"Authorization": f"Bearer {_key()}", "Host": 'x"$(whoami)', "Sec-Printloom-Client": "t"})
    assert r.json()["result"]["isError"]


def test_start_geht_durch_die_pruefungen_der_farm(client, db, monkeypatch):
    seen = []

    async def fake(req):
        seen.append(req.bambu_id)
        raise autofarm.HTTPException(409, "Laut letztem Stand liegt noch eine Platte im Greifer")
    monkeypatch.setattr(autofarm, "_start_farm", fake)
    r = _tool(client, _key(), "start_farm")
    assert seen == [1] and r["isError"] and "Platte im Greifer" in r["content"][0]["text"]


@pytest.mark.parametrize("cls", [*farm_help.CLASSES, None])
def test_fortsetzen_nur_ohne_blick_auf_die_anlage(client, db, monkeypatch, cls):
    """Alles mit Platte, Arm oder Druckbild braucht einen Menschen — auch neue Klassen."""
    calls = []

    async def fake(body=None):
        calls.append(body.paused)
        return {"success": True, "paused": False}
    monkeypatch.setitem(autofarm._farm, "running", True)
    monkeypatch.setitem(autofarm._farm, "paused", True)
    monkeypatch.setitem(autofarm._farm, "arm", {"holding": "none"})
    monkeypatch.setitem(autofarm._farm, "bed", "printed")
    monkeypatch.setitem(autofarm._farm, "error_class", cls)
    monkeypatch.setitem(autofarm._farm, "error", "x" if cls else None)
    monkeypatch.setattr(autofarm, "_send_print_cmd", lambda *a: fake(autofarm.PauseBody(paused=False)))
    erlaubt = cls in ("no_slot", "ams_unmatched", "all_deferred", "magazine_empty")
    r = _tool(client, _key(), "resume_farm")
    assert r["isError"] is (not erlaubt)
    assert bool(calls) is erlaubt


@pytest.fixture
def farm(monkeypatch):
    """Eine laufende Farm ohne Fehler, ohne Geräte."""
    sent = []

    async def cmd(c):
        sent.append(c)
    monkeypatch.setattr(autofarm, "_send_print_cmd", cmd)
    for k, v in {"running": True, "paused": False, "paused_by": None, "stopping": False, "error": None,
                 "error_class": None, "arm": {"holding": "none"}, "bed": "empty", "stop_reason": None,
                 "_printer_held": False}.items():
        monkeypatch.setitem(autofarm._farm, k, v)
    return sent


@pytest.mark.parametrize("stand_schon", [False, True])
def test_ki_hebt_nur_ihre_eigene_pause_auf(client, db, farm, monkeypatch, stand_schon):
    """Stand der Drucker schon vor ihrer Pause oder antwortet er nicht, hebt sie auch die nicht auf."""
    async def stand():
        return stand_schon
    monkeypatch.setattr(autofarm, "_printer_was_paused", stand)
    key = _key()
    assert not _tool(client, key, "pause_farm")["isError"]
    assert autofarm._farm["paused_by"] == "ai"
    r = _tool(client, key, "resume_farm")
    if stand_schon:
        assert r["isError"] and farm == ["pause"] and autofarm._farm["paused"]
        return
    assert not r["isError"]
    assert farm == ["pause", "resume"] and autofarm._farm["paused_by"] is None


@pytest.mark.parametrize("zuerst_ki", [False, True])
def test_ki_hebt_die_pause_eines_menschen_nicht_auf(client, db, farm, zuerst_ki):
    """Auch nicht über Stoppen und neu Starten, und auch nicht, wenn sie vorher selbst pausierte."""
    key = _key()
    if zuerst_ki:
        _tool(client, key, "pause_farm")
    assert client.post("/api/autofarm/pause", json={"paused": True}).status_code == 200
    _tool(client, key, "pause_farm")
    r = _tool(client, key, "resume_farm")
    assert r["isError"] and "Mensch" in r["content"][0]["text"] and "resume" not in farm
    assert not _tool(client, key, "stop_farm")["isError"]
    autofarm._farm.update(running=False, stopping=False)
    r = _tool(client, key, "start_farm")
    assert r["isError"] and "Mensch" in r["content"][0]["text"]


def test_stopp_durch_einen_menschen_beendet_seine_pause(client, db, farm):
    client.post("/api/autofarm/pause", json={"paused": True})
    assert client.post("/api/autofarm/stop").status_code == 200
    assert autofarm._farm["paused_by"] is None


@pytest.mark.parametrize("cls", list(farm_help.CLASSES))
def test_ki_startet_nicht_nach_einem_halt_den_jemand_ansehen_muss(client, db, farm, monkeypatch, cls):
    autofarm._farm.update(running=False, error_class=cls, error="x")
    gestartet = []
    monkeypatch.setattr(autofarm, "maintenance_reason", lambda: gestartet.append(1) or "Update läuft")
    r = _tool(client, _key(), "start_farm")
    assert r["isError"] and bool(gestartet) is (cls in farm_help.NO_LOOK)


def test_volles_regal_ueberschreibt_keinen_strengeren_grund(farm):
    autofarm._halt("hms", "Drucker-Fehler", pause=True)
    autofarm._halt("no_slot", "Regal voll")
    autofarm._report_error("anderer Job")
    assert (autofarm._farm["error_class"], autofarm._farm["error"]) == ("hms", "Drucker-Fehler")
    autofarm._halt("gripper_unknown", "Greifer?", pause=True)
    assert autofarm._farm["error_class"] == "gripper_unknown"


def test_notaus(client, db, monkeypatch):
    monkeypatch.setattr(autofarm, "halt_all", lambda *a: [])
    r = _tool(client, _key(), "emergency_stop")
    assert r["isError"] is False and "arm_stopped" in r["structuredContent"]
    assert _tool(client, _key("read"), "get_status")["structuredContent"]["emergency_stop_active"] is True


def test_ausgaben_ohne_adressen_und_geheimnisse(client, db, monkeypatch):
    """Fehlertexte von Geräten nennen die volle URL; sie gehen an den Anbieter der KI."""
    leak = "Fehler bei http://nutzer:geheim@192.168.7.42:7125/x?token=abc"
    monkeypatch.setitem(autofarm._farm, "error", leak)
    monkeypatch.setitem(autofarm._farm, "log_en", [leak])

    async def fake(req):
        raise autofarm.HTTPException(502, leak)
    monkeypatch.setattr(autofarm, "_start_farm", fake)
    key = _key()
    for name in ("get_status", "get_farm_log", "start_farm"):
        text = json.dumps(_tool(client, key, name))
        assert "Fehler bei" in text and "192.168.7.x" in text, name
        assert not any(x in text for x in ("7.42", "geheim", "abc")), name


def test_hochlade_kennung_steht_nicht_im_log(client, db, caplog):
    url = _tool(client, _key(), "create_upload", filename="a.gcode")["structuredContent"]["url"]
    caplog.set_level("INFO")
    assert client.post(url).status_code == 405
    assert "/api/mcp/upload" in caplog.text and url.split("ticket=")[1] not in caplog.text


def test_ausschalten_gilt_mitten_in_der_sammelanfrage(client, db, monkeypatch):
    key, modes = _key(), iter(["control", "control", "off"])
    monkeypatch.setattr(mcp_access, "mode", lambda: next(modes, "off"))
    r = client.post("/api/mcp", headers={"Authorization": f"Bearer {key}"},
                    json=[{"jsonrpc": "2.0", "id": i, "method": "ping"} for i in (1, 2, 3)])
    assert r.status_code == 403


def test_kein_werkzeug_loest_notaus_oder_bestaetigt():
    """Bewusste Grenze: Das kann nur ein Mensch, der vor der Anlage steht."""
    # Einzige Ausnahme: das Druckbett, nach eigener Prüfung und nur mit Freigabe (test_bed_check).
    assert "bed" in mcp_access.OPT_IN and mcp_tools.TOOLS["confirm_bed_empty"].needs == {"bed": "write"}
    names = " ".join(set(mcp_tools.TOOLS) - {"confirm_bed_empty"})
    assert not any(w in names for w in ("release", "confirm", "dismiss", "gcode", "delete", "update"))


# ── Rechte je Bereich ────────────────────────────────────────────────────────

def _rights(client, **changes):
    r = client.put("/api/system/ai-access/rights", json={"rights": changes})
    assert r.status_code == 200, r.text
    return {x["area"]: x["level"] for x in r.json()["rights"]}


def _names(client, key):
    return {t["name"] for t in _post(client, key, "tools/list").json()["result"]["tools"]}


def test_jedes_werkzeug_haengt_an_einem_recht():
    used = set()
    for t in mcp_tools.TOOLS.values():
        assert t.needs, t.name
        for area, level in t.needs.items():
            assert level != "none" and level in mcp_access.AREAS[area], t.name
            used.add((area, level))
        assert t.control == ("write" in t.needs.values()), t.name
    # Und umgekehrt: Jede Stufe der Tabelle bewirkt etwas.
    assert used == {(a, x) for a, levels in mcp_access.AREAS.items() for x in levels if x != "none"}


def test_ohne_einstellung_bleibt_alles_wie_bisher(client):
    key = _key()
    # Druck ohne Farm und Freigabe des Druckbetts brauchen immer eine ausdrückliche Freigabe, auch nach einem Update.
    assert _names(client, key) == set(mcp_tools.TOOLS) - {"print_now", "check_bed", "confirm_bed_empty"}
    assert {a for a, x in mcp_access.rights().items() if x == "none"} == {"print", "bed"}


@pytest.mark.parametrize("area", list(mcp_access.AREAS))
def test_gesperrter_bereich_ist_weg_und_wird_abgelehnt(client, db, area):
    key = _key()
    _rights(client, print="write", bed="write")
    assert _rights(client, **{area: "none"})[area] == "none"
    zu = {t.name for t in mcp_tools.TOOLS.values() if area in t.needs}
    assert zu and _names(client, key) == set(mcp_tools.TOOLS) - zu
    for name in zu:
        r = _tool(client, key, name)
        assert r["isError"] and "not allowed" in r["content"][0]["text"], name


# ── Druck ohne Farm ─────────────────────────────────────────────────────────

@pytest.fixture
def direkt(client, db, monkeypatch):
    """Freigegeben, eine Datei, ein Drucker; der Weg zum Drucker selbst ist ersetzt."""
    from app.routers import printer
    gesendet = []

    async def senden(device_id, file_id, use_ams, ams_slot, plate, db):
        gesendet.append((device_id, file_id, use_ams, plate))
        return {"success": True, "message": "AMS: [3]", "ams_mapping": [3]}
    monkeypatch.setattr(printer, "_send_direct", senden)
    monkeypatch.setattr(printer, "_direct_until", {})
    monkeypatch.setitem(autofarm._farm, "bed", "empty")
    key = _key()
    _rights(client, print="write")
    return key, _file(db, "a.gcode"), gesendet


def test_direkt_drucken(client, direkt):
    key, fid, gesendet = direkt
    r = _tool(client, key, "print_now", file_id=fid, plate=2, bed_is_empty=True)
    assert r["structuredContent"]["started"] is True and "[3]" not in json.dumps(r)
    assert gesendet == [(1, fid, True, 2)]
    # Der wiederholte Aufruf startet nicht doppelt: Der Drucker meldet noch „frei“.
    r = _tool(client, key, "print_now", file_id=fid, bed_is_empty=True)
    assert r["isError"] and "gerade eine Datei" in r["content"][0]["text"] and len(gesendet) == 1


@pytest.mark.parametrize("bett, args", [
    ("empty", {"bed_is_empty": False}), ("empty", {}), ("empty", {"bed_is_empty": "true"}),
    ("printing", {"bed_is_empty": True}), ("printed", {"bed_is_empty": True})])
def test_direkt_drucken_nur_auf_leeres_bett(client, direkt, monkeypatch, bett, args):
    key, fid, gesendet = direkt
    monkeypatch.setitem(autofarm._farm, "bed", bett)
    assert _tool(client, key, "print_now", file_id=fid, **args)["isError"] and gesendet == []


@pytest.mark.parametrize("lage", [
    {"recovery": {"reason": "restart"}}, {"arm": {"holding": "unknown"}}, {"arm": {"holding": "printed"}}])
def test_direkt_drucken_nicht_bei_ungeklaertem_arm(client, direkt, monkeypatch, lage):
    key, fid, gesendet = direkt
    for k, v in lage.items():
        monkeypatch.setitem(autofarm._farm, k, v)
    r = _tool(client, key, "print_now", file_id=fid, bed_is_empty=True)
    assert r["isError"] and "arm is clear" in r["content"][0]["text"] and gesendet == []


@pytest.mark.parametrize("sperre, text", [("farm", "Farm läuft"), ("notaus", "Notaus"), ("druckt", "belegt")])
def test_direkt_drucken_nicht_bei_farm_notaus_oder_belegtem_drucker(client, db, monkeypatch, sperre, text):
    """Der echte Weg über /printer/send; ersetzt ist nur, was nach den Sperren käme."""
    from app.routers import printer
    from app.services import printer_guard
    gesendet = []
    monkeypatch.setattr(printer, "BambuFTP", lambda *a: gesendet.append(1))
    monkeypatch.setattr(printer.bambu_manager, "start_print", lambda *a, **k: gesendet.append(1))
    monkeypatch.setitem(autofarm._farm, "bed", "empty")
    monkeypatch.setitem(autofarm._farm, "running", sperre == "farm")
    monkeypatch.setitem(autofarm._farm, "bambu_id", 1)
    monkeypatch.setattr(printer_guard, "live_state", lambda d: "RUNNING" if sperre == "druckt" else "IDLE")
    if sperre == "notaus":
        db.query(Device).update({"is_active": False})
        db.commit()
    key = _key()
    _rights(client, print="write")
    r = _tool(client, key, "print_now", file_id=_file(db, "a.gcode"), use_ams=False, bed_is_empty=True)
    assert r["isError"] and gesendet == []
    assert text in r["content"][0]["text"], r


@pytest.mark.parametrize("lage, text", [
    ({"paused_by": "user"}, "Mensch hat die Farm pausiert"), ({"needs_home": True}, "nicht geklärt"),
    ({"error_class": "eject_failed"}, "nachsehen"), ({"bed": "printed"}, "Druckbett nicht als leer bekannt"),
    ({"arm": {"holding": "empty"}}, "Im Greifer hängt eine Platte"), ({"recovery": {"x": 1}}, "unterbrochen")])
@pytest.mark.parametrize("wann", ["vorher", "beim Senden"])
def test_direkt_drucken_hat_die_sperren_des_farmstarts(client, db, monkeypatch, lage, text, wann):
    """Auch, wenn die Lage erst während des minutenlangen Sendens entsteht. Menschen bleiben frei."""
    from app.routers import printer
    from app.services import printer_guard
    if wann == "vorher" and {"bed", "arm", "recovery"} & set(lage):
        pytest.skip("lehnt schon das Werkzeug ab")
    gestartet = []
    _arm(db)

    def setzen():
        for k, v in lage.items():
            monkeypatch.setitem(autofarm._farm, k, v)

    class FTP:
        def __init__(self, *a):
            pass

        def upload_file(self, *a):
            setzen()
            return True
    echt = asyncio.sleep
    monkeypatch.setattr(printer.asyncio, "sleep", lambda s, *a: echt(0))
    monkeypatch.setattr(printer, "BambuFTP", FTP)
    monkeypatch.setattr(printer_guard, "live_state", lambda d: "IDLE")
    monkeypatch.setattr(printer.print_file, "upload_plan", lambda *a: ("a.gcode", None, None, None))
    monkeypatch.setattr(printer.bambu_manager, "ensure", lambda *a, **k: True)
    monkeypatch.setattr(printer.bambu_manager, "start_print", lambda *a, **k: gestartet.append(1) or True)
    monkeypatch.setattr(autofarm, "_notaus_aktiv", lambda: False)
    for k, v in {"bed": "empty", "recovery": None, "needs_home": False, "paused_by": None, "error_class": None,
                 "arm": dict(autofarm._ARM_EMPTY)}.items():
        monkeypatch.setitem(autofarm._farm, k, v)
    if wann == "vorher":
        setzen()
    key = _key()
    _rights(client, print="write", printer="none")          # der Grund muss trotzdem ankommen
    fid = _file(db, "a.gcode")
    r = _tool(client, key, "print_now", file_id=fid, use_ams=False, bed_is_empty=True)
    assert r["isError"] and text in r["content"][0]["text"], r
    assert gestartet == []
    if "bed" in lage or "arm" in lage or "recovery" in lage:
        return
    r = client.post(f"/api/printer/send/1/{fid}", params={"use_ams": False})
    assert r.status_code == 200 and gestartet == [1], r.text


def _arm(db):
    db.add(Device(name="OTTOeject", device_type=PrinterType.KLIPPER, ip_address="10.0.0.7", port=7125))
    db.commit()


def test_sperre_geht_nach_home_von_hand_wieder_auf(client, db, monkeypatch):
    from app.routers import control
    from fastapi import HTTPException
    antwort = {"code": 200}

    class Moon:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json=None):
            return httpx.Response(antwort["code"], json={"result": "ok"} if antwort["code"] == 200 else
                                  {"error": {"message": "endstop"}})
    monkeypatch.setattr(control.httpx, "AsyncClient", Moon)
    monkeypatch.setattr(autofarm, "_persist_state", lambda: True)
    monkeypatch.setattr(mcp_access, "is_acting", lambda: True)
    monkeypatch.setitem(autofarm._farm, "needs_home", True)
    autofarm.refuse_ai_print()                                  # ohne OTTOeject ist kein Arm im Weg
    _arm(db)

    def home():
        return asyncio.run(control.execute_macro(control.MacroExecutionRequest(macro_name="OTTOEJECT_HOME"), db))
    antwort["code"] = 400
    assert not home().success
    with pytest.raises(HTTPException):
        autofarm.refuse_ai_print()
    antwort["code"] = 200
    assert home().success
    autofarm.refuse_ai_print()
    # Danach von Hand gefahren: Der Arm kann im Drucker stehen, bis wieder „Home“ lief.
    control._klipper(db, bewegt=True)
    assert autofarm._farm["needs_home"] is False                # die Farm referenziert deshalb nicht
    with pytest.raises(HTTPException):
        autofarm.refuse_ai_print()
    assert home().success
    autofarm.refuse_ai_print()
    # Tempo setzen fährt nicht; „Referenzfahrt“ im Drucker-Tab zählt wie „Home“.
    def op(name):
        asyncio.run(control.run_ottoeject_op({"op": name}, db))
    op("speed")
    autofarm.refuse_ai_print()
    op("park")
    with pytest.raises(HTTPException):
        autofarm.refuse_ai_print()
    op("home")
    autofarm.refuse_ai_print()
    # Eigene Referenzfahrt, die danach weiterfährt oder „Home“ nur im Kommentar nennt.
    for eigen in ("OTTOEJECT_HOME\nG1 Y300 F3000", "G1 Y300 ; statt OTTOEJECT_HOME"):
        with monkeypatch.context() as m:
            m.setattr(control._motion, "build_op", lambda *a, **k: eigen)
            op("home")
        with pytest.raises(HTTPException):
            autofarm.refuse_ai_print()
        op("home")
        autofarm.refuse_ai_print()
    # Eine zweite Fahrt, während „Home“ noch läuft: Danach steht der Arm woanders.
    stand = autofarm.hand_moves()
    autofarm.hand_move()
    autofarm.homed_by_hand(stand)
    with pytest.raises(HTTPException):
        autofarm.refuse_ai_print()
    assert home().success
    # Magazin leer geht den Direktdruck nichts an.
    monkeypatch.setitem(autofarm._farm, "error_class", "magazine_empty")
    autofarm.refuse_ai_print()


@pytest.mark.parametrize("home_endet", ["vor dem Senden der Handfahrt", "nach der Handfahrt"])
def test_handfahrt_aus_zweitem_tab_waehrend_home_bleibt_bekannt(db, monkeypatch, home_endet):
    """Tab 1 schickt „Home“, Tab 2 fährt von Hand. Kommt „Home“ nach dem Lesen der Lage, rechnet
    die Handfahrt mit der alten und wird abgelehnt. Fährt sie während „Home“, bleibt die Lage des
    Arms danach ungeklärt."""
    from app.routers import control
    from fastapi import HTTPException
    gesendet = []

    async def home():
        return await control.execute_macro(control.MacroExecutionRequest(macro_name="OTTOEJECT_HOME"), db)

    async def jog():
        return await control.jog_ottoeject({"axis": "x", "delta": 5}, db)

    class Moon:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, **kw):
            # Die Handfahrt hat sich schon angemeldet und liest die Position: jetzt kommt „Home“.
            if home_endet.startswith("vor"):
                assert (await home()).success
                assert autofarm._farm["hand_moved"] is False
            return httpx.Response(200, json={"result": {"status": {"toolhead": {
                "position": [100.0, 100.0, 100.0, 0.0], "homed_axes": "xyz"},
                    "idle_timeout": {"state": "Ready"}}}})

        async def post(self, url, json=None):
            gesendet.append(json["script"])
            # „Home“ läuft noch: Währenddessen kommt die ganze Handfahrt.
            if home_endet.startswith("nach") and "OTTOEJECT_HOME" in json["script"]:
                assert (await jog())["success"]
            return httpx.Response(200, json={"result": "ok"})
    monkeypatch.setattr(control.httpx, "AsyncClient", Moon)
    monkeypatch.setattr(autofarm, "_persist_state", lambda: True)
    monkeypatch.setitem(autofarm._farm, "needs_home", True)
    _arm(db)

    if home_endet.startswith("vor"):
        with pytest.raises(HTTPException) as e:
            asyncio.run(jog())
        assert e.value.status_code == 409 and e.value.detail == control.ARM_MOVED
        assert len(gesendet) == 1 and "OTTOEJECT_HOME" in gesendet[0]
        assert autofarm._farm["hand_moved"] is False
        return
    asyncio.run(home())
    assert any("OTTOEJECT_HOME" in s for s in gesendet) and any("G1 X105" in s for s in gesendet)
    assert autofarm._farm["hand_moved"] is True
    monkeypatch.setattr(mcp_access, "is_acting", lambda: True)
    with pytest.raises(HTTPException):
        autofarm.refuse_ai_print()


def test_json_ohne_content_type_und_null_gehen_weiter(client, db):
    """Skripte von Nutzern: Mit FastAPI 0.168 wären beide ohne Vorkehrung 422."""
    assert client.post("/api/autofarm/queue/jobs", content=json.dumps({"fileId": _file(db, "a.gcode")})).status_code == 200
    assert client.post("/api/autofarm/recovery/dismiss", content="null").status_code != 422


def test_handfahrt_bleibt_ueber_einen_neustart_bekannt(db, monkeypatch, tmp_path):
    monkeypatch.setattr(autofarm, "STATE_PATH", str(tmp_path / "farm_state.json"))
    for ende in (lambda: None, autofarm._clear_state):
        monkeypatch.setitem(autofarm._farm, "hand_moved", False)
        autofarm.hand_move()
        ende()
        monkeypatch.setitem(autofarm._farm, "hand_moved", False)
        autofarm._init_recovery()
        assert autofarm._farm["hand_moved"] is True and autofarm._farm["needs_home"] is False


@pytest.mark.parametrize("offen", [{"running": True}, {"recovery": {"running": True}}])
def test_home_laesst_pause_und_unterbrochenen_lauf_in_ruhe(db, monkeypatch, offen):
    gespeichert = []
    monkeypatch.setattr(autofarm, "_persist_state", lambda: gespeichert.append(1) or True)
    for k, v in {"needs_home": True, **offen}.items():
        monkeypatch.setitem(autofarm._farm, k, v)
    autofarm.homed_by_hand(autofarm.hand_moves())
    assert autofarm._farm["needs_home"] is True and gespeichert == []


def test_direkt_drucken_verraet_keinen_druckerzustand(client, direkt, monkeypatch):
    from fastapi import HTTPException
    from app.routers import printer
    key, fid, _ = direkt

    async def senden(*a):
        raise HTTPException(400, "Filament fehlt: PETG rot")
    monkeypatch.setattr(printer, "_send_direct", senden)
    assert "PETG" in _tool(client, key, "print_now", file_id=fid, bed_is_empty=True)["content"][0]["text"]
    _rights(client, printer="none")
    r = _tool(client, key, "print_now", file_id=fid, bed_is_empty=True)      # nach Fehler wieder frei
    assert r["isError"] and "PETG" not in json.dumps(r) and "not started" in r["content"][0]["text"]


def test_entzug_waehrend_des_sendens_startet_den_druck_nicht(client, db, monkeypatch):
    """Der echte Weg bis kurz vor den Startbefehl; nur Netz und Drucker sind ersetzt."""
    from app.routers import printer
    key = _key()
    _rights(client, print="write")
    fid = _file(db, "a.gcode")
    gestartet, lage = [], {"entzug": True}

    async def frei(*a, **k):
        return None

    class FTP:
        def __init__(self, *a):
            pass

        def upload_file(self, *a):
            if lage["entzug"]:
                mcp_access.set_rights({"print": "none"})
            return True
    echt_sleep = asyncio.sleep
    monkeypatch.setattr(printer.asyncio, "sleep", lambda s, *a: echt_sleep(0))
    monkeypatch.setattr(printer, "BambuFTP", FTP)
    monkeypatch.setattr(printer, "_direct_until", {})
    monkeypatch.setattr(printer, "_assert_printer_may_move", frei)
    monkeypatch.setattr(printer.print_file, "upload_plan", lambda *a: ("a.gcode", None, None, None))
    monkeypatch.setattr(printer.bambu_manager, "ensure", lambda *a, **k: True)
    monkeypatch.setattr(printer.bambu_manager, "start_print", lambda *a, **k: gestartet.append(1) or True)
    monkeypatch.setattr(autofarm, "_notaus_aktiv", lambda: False)
    monkeypatch.setitem(autofarm._farm, "bed", "empty")
    args = {"file_id": fid, "use_ams": False, "bed_is_empty": True}
    r = _tool(client, key, "print_now", **args)
    assert r["isError"] and "AI access was changed" in r["content"][0]["text"] and gestartet == []
    assert autofarm._farm["bed"] == "empty"
    lage["entzug"] = False
    _rights(client, print="write")
    assert not _tool(client, key, "print_now", **args)["isError"] and gestartet == [1]
    assert autofarm._farm["bed"] == "printing"               # die Farm legt nichts darauf
    assert "still on the bed" in _tool(client, key, "print_now", **args)["content"][0]["text"]


def test_lesen_ohne_aendern(client, db):
    key = _key()
    _rights(client, files="read", queue="read")
    names = _names(client, key)
    assert {"list_files", "list_folders", "list_queue"} <= names
    assert not names & {"create_folder", "move_files", "add_to_queue", "remove_from_queue"}
    assert _tool(client, key, "create_folder", name="x")["isError"]
    assert client.get("/api/folders/").json() == []
    # „Nur lesen“ bleibt die Obergrenze, egal was in der Tabelle steht.
    _rights(client, files="write")
    client.put("/api/system/ai-access", json={"mode": "read"})
    assert "create_folder" not in _names(client, key)


def test_status_verraet_nichts_aus_gesperrten_bereichen(client, db, monkeypatch):
    key = _key()
    job = {"id": 7, "fileName": "geheim.3mf", "status": "printing"}
    for k, v in {"jobs": [job], "current_job_id": 7, "error": "geheim.3mf fehlgeschlagen"}.items():
        monkeypatch.setitem(autofarm._farm, k, v)
    assert "geheim" in _tool(client, key, "get_status")["content"][0]["text"]
    _rights(client, queue="none", printer="none")
    r = _tool(client, key, "get_status")["structuredContent"]
    assert "geheim" not in json.dumps(r) and "X1C" not in json.dumps(r)
    assert "running" in r["farm"] and "job_counts" not in r


def test_hochladen_mit_einreihen_braucht_beide_rechte(client, db):
    key = _key()
    _rights(client, queue="read")
    assert _tool(client, key, "create_upload", filename="a.gcode", add_to_queue=True)["isError"]
    url = _tool(client, key, "create_upload", filename="a.gcode")["structuredContent"]["url"]
    _rights(client, upload="none")                      # auch ein schon ausgegebener Link endet
    assert client.put(url, content=SAFE.encode()).status_code == 404


def test_recht_waehrend_des_hochladens_entzogen(client, db, monkeypatch):
    key = _key()
    url = _tool(client, key, "create_upload", filename="a.gcode")["structuredContent"]["url"]
    echt = slicer._receive

    async def receive(request, dest):
        size = await echt(request, dest)
        mcp_access.set_rights({"upload": "none"})
        return size
    monkeypatch.setattr(slicer, "_receive", receive)
    assert client.put(url, content=SAFE.encode()).status_code == 404
    assert db.query(UploadedFile).count() == 0


@pytest.mark.parametrize("rights", [{"files": "alles"}, {"gibtsnicht": "read"}, {"camera": "write"},
                                    {"halt": "read"}])
def test_unbekannte_rechte_werden_abgelehnt(client, rights):
    assert client.put("/api/system/ai-access/rights", json={"rights": rights}).status_code == 400
    assert "rights" not in mcp_access._load()


@pytest.mark.parametrize("stored", [None, [], "alles", {"files": "read", "queue": 5}])
def test_unvollstaendig_gespeichert_heisst_gesperrt(client, access, stored):
    """Auch ein Bereich, den erst ein späteres Update mitbringt."""
    _key()
    access.write_text(json.dumps({**json.loads(access.read_text()), "rights": stored}))
    want = {"files": "read"} if isinstance(stored, dict) else {}
    assert mcp_access.rights() == {a: want.get(a, "none") for a in mcp_access.AREAS}


def test_upload_antwort_ohne_gesperrte_bereiche(client, db, tmp_path):
    key = _key()
    voll = _upload(client, key, _three_mf(tmp_path, SAFE))[1].json()["checks"][0]
    assert {"spool", "height", "crash"} <= set(voll)
    _rights(client, printer="none", rack="none")
    knapp = _upload(client, key, _three_mf(tmp_path, SAFE))[1].json()["checks"][0]
    assert set(voll) - set(knapp) == {"spool", "height"}


@pytest.mark.parametrize("entzug", [lambda: mcp_access.set_rights({"queue": "read"}),
                                    lambda: mcp_access.set_mode("off"), mcp_access.new_key])
def test_entzug_stoppt_ein_laufendes_werkzeug(client, db, tmp_path, monkeypatch, entzug):
    key = _key()
    fid = _upload(client, key, _three_mf(tmp_path, SAFE))[1].json()["file_id"]
    echt = mcp_tools._checks

    async def checks(api, file_id, plate):
        out = await echt(api, file_id, plate)
        entzug()
        return out
    monkeypatch.setattr(mcp_tools, "_checks", checks)
    assert _tool(client, key, "add_to_queue", file_id=fid)["isError"]
    assert autofarm._farm["jobs"] == []


def test_entzug_nach_dem_speichern_reiht_nicht_ein(client, db, tmp_path, monkeypatch):
    key = _key()
    echt = files.register_upload

    def register(*a, **k):
        row = echt(*a, **k)
        mcp_access.set_rights({"queue": "none"})
        return row
    monkeypatch.setattr(files, "register_upload", register)
    r = _upload(client, key, _three_mf(tmp_path, SAFE), add_to_queue=True)[1].json()
    assert r["queued"] is False and autofarm._farm["jobs"] == []
    assert db.get(UploadedFile, r["file_id"])


def test_entzug_waehrend_des_vorbereitens_reiht_nicht_ein(client, db, tmp_path, monkeypatch):
    """Die letzte Lücke: Rechte weg, während autofarm die Platte schon vorbereitet."""
    key = _key()
    fid = _upload(client, key, _three_mf(tmp_path, SAFE))[1].json()["file_id"]
    echt = autofarm._prepare_job

    async def prepare(job):
        out = await echt(job)
        mcp_access.set_rights({"queue": "none"})
        return out
    monkeypatch.setattr(autofarm, "_prepare_job", prepare)
    assert _tool(client, key, "add_to_queue", file_id=fid)["isError"]
    assert autofarm._farm["jobs"] == []
    mcp_access.set_rights({"queue": "write"})
    r = _upload(client, key, _three_mf(tmp_path, SAFE), add_to_queue=True)[1]
    assert r.status_code == 200 and r.json()["queued"] is False
    assert "changed" in r.json()["held_reason"]
    assert autofarm._farm["jobs"] == []
    # Die Oberfläche hängt nicht an der Freigabe der KI.
    assert client.post("/api/autofarm/queue/jobs", json={"fileId": fid}).status_code == 200
    assert len(autofarm._farm["jobs"]) == 1


@pytest.mark.parametrize("entzogen", [True, False])
def test_entzug_waehrend_der_startpruefung_startet_nicht(client, db, monkeypatch, entzogen):
    """Der Start fragt Arm und Drucker, das dauert Sekunden. Danach bewegt sich Hardware."""
    key = _key()
    gelaufen = []

    async def frei(*a, **kw):
        if entzogen:
            mcp_access.set_rights({"start": "none"})

    async def lauf(**kw):
        gelaufen.append(1)
    monkeypatch.setattr(autofarm, "_read_checked", lambda path, default, expect=dict: {
        **default, "schema_version": autofarm.SEQ_SCHEMA_VERSION,
        "seq_new": [], "seq_next": [{"type": "send_file"}, {"type": "wait_print"}]})
    monkeypatch.setattr(autofarm.rack_store, "exists", lambda: True)
    monkeypatch.setattr(autofarm.rack_store, "load", lambda: {})
    for name in ("_assert_printer_geometry", "_assert_released", "_refuse_ai"):
        monkeypatch.setattr(autofarm, name, lambda *a: None)
    monkeypatch.setattr(autofarm, "_assert_arm_idle_for_start", frei)
    monkeypatch.setattr(autofarm, "_assert_printer_idle_for_start", frei)
    monkeypatch.setattr(autofarm, "_plate_left", lambda: False)
    monkeypatch.setattr(autofarm, "_run_farm", lauf)
    monkeypatch.setattr(autofarm, "_task", None)
    monkeypatch.setitem(autofarm._stress, "running", False)
    monkeypatch.setattr(autofarm, "_farm", {**autofarm._farm, "running": False, "jobs": [
        {"id": 1, "fileId": 1, "fileName": "a.3mf", "status": "pending"}]})
    r = _tool(client, key, "start_farm")
    assert r["isError"] is entzogen, r
    assert autofarm._farm["running"] is (not entzogen)
    if entzogen:
        assert "AI access was changed" in r["content"][0]["text"] and not gelaufen


def test_gruende_nennen_kein_filament_wenn_drucker_gesperrt(client, db, monkeypatch):
    key = _key()
    grund = "PETG rot nicht geladen"
    monkeypatch.setitem(autofarm._farm, "jobs", [
        {"id": 1, "fileName": "a.3mf", "status": "error", "reason": grund, "needs_ams": True},
        {"id": 2, "fileName": "b.3mf", "status": "pending", "deferred": {"class": "x", "reason": grund}}])
    autofarm._record_completed({"fileName": "a.3mf"}, "error", None, None, 0, reason=grund)
    monkeypatch.setitem(autofarm._farm, "current_job_id", 1)
    tools = ("list_queue", "get_history", "get_status")
    for name in tools:
        assert grund in json.dumps(_tool(client, key, name)["structuredContent"]), name
    _rights(client, printer="none")
    for name in tools:
        text = json.dumps(_tool(client, key, name))
        assert "a.3mf" in text and "PETG" not in text and "needs_ams" not in text, name


def test_kamera_ohne_geraeteliste(client, db, monkeypatch):
    key = _key("read")
    _rights(client, printer="none")
    gefragt = []

    async def raw(self, method, path, **kw):
        gefragt.append(path)
        return httpx.Response(200, content=b"jpg") if "camera" in path else await echt(self, method, path, **kw)
    echt = mcp_tools.Api.raw
    monkeypatch.setattr(mcp_tools.Api, "raw", raw)
    assert _tool(client, key, "get_camera_image")["content"][0]["type"] == "image"
    assert gefragt[-1].startswith("/printer/camera/1/")


# ── Befunde der Belastungsprüfung ────────────────────────────────────────────

@pytest.mark.parametrize("inhalt", [b"hallo", b";nur Kommentar\n", CRASH.encode("utf-16")])
def test_ohne_lesbaren_gcode_wird_nichts_eingereiht(client, db, tmp_path, inhalt):
    key = _key()
    url = _tool(client, key, "create_upload", filename="a.gcode", add_to_queue=True)["structuredContent"]["url"]
    r = client.put(url, content=inhalt).json()
    assert r["held"] and not r["queued"] and autofarm._farm["jobs"] == []
    assert _tool(client, key, "add_to_queue", file_id=r["file_id"])["isError"]


@pytest.mark.parametrize("was", ["off", "read", "key"])
def test_entzogen_waehrend_des_hochladens(client, db, tmp_path, monkeypatch, was):
    from app.routers import slicer
    url = _tool(client, _key(), "create_upload", filename="a.gcode", add_to_queue=True)["structuredContent"]["url"]
    echt = slicer._receive

    async def empfangen(request, dest):
        size = await echt(request, dest)
        client.post("/api/system/ai-access/key") if was == "key" else client.put("/api/system/ai-access", json={"mode": was})
        return size
    monkeypatch.setattr(slicer, "_receive", empfangen)
    assert client.put(url, content=SAFE.encode()).status_code == 404
    assert autofarm._farm["jobs"] == [] and db.query(UploadedFile).count() == 0


@pytest.mark.parametrize("name", [".3mf", ".gcode", "C:.gcode", "a/.GCODE"])
def test_nur_eine_endung_ist_kein_dateiname(client, db, name):
    assert _tool(client, _key(), "create_upload", filename=name)["isError"]


@pytest.mark.parametrize("kopf,inhalt", [
    ({"Content-Encoding": "gzip"}, b"kein gzip"),
    ({"Content-Encoding": "gzip"}, gzip.compress(SAFE.encode() * 50)[:-9]),
])
def test_unvollstaendig_uebertragen_bleibt_nicht_liegen(client, db, tmp_path, kopf, inhalt):
    url = _tool(client, _key(), "create_upload", filename="a.gcode")["structuredContent"]["url"]
    assert client.put(url, content=inhalt, headers=kopf).status_code == 400
    assert db.query(UploadedFile).count() == 0


def test_verschluesselte_3mf_bleibt_nicht_liegen(client, db, tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Metadata/plate_1.gcode", SAFE)
    d = bytearray(buf.getvalue())
    for sig, off in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        d[d.index(sig) + off] |= 1
    url = _tool(client, _key(), "create_upload", filename="a.3mf")["structuredContent"]["url"]
    assert client.put(url, content=bytes(d)).status_code == 400
    assert db.query(UploadedFile).count() == 0


@pytest.mark.parametrize("roh", [b'{"jsonrpc":"2.0","id":"\\ud800","method":"ping"}',
                                 b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"x":NaN}}'])
def test_kein_gueltiges_json(client, roh):
    r = client.post("/api/mcp", content=roh, headers={"Authorization": f"Bearer {_key()}"})
    assert r.status_code == 400 and r.json()["error"]["code"] == mcp.PARSE_ERROR


def test_unbekanntes_werkzeug(client):
    key = _key()
    call = {"name": "gibtsnicht", "arguments": {}}
    old = _post(client, key, "tools/call", call)
    new = _modern(client, key, "tools/call", call, **{"Mcp-Name": "gibtsnicht"})
    assert (old.status_code, new.status_code) == (200, 400)
    assert old.json()["error"]["code"] == new.json()["error"]["code"] == mcp.INVALID_PARAMS


def test_fortsetzen_nicht_bei_notaus(client, db, farm, monkeypatch):
    from app.routers import control
    key = _key()
    _tool(client, key, "pause_farm")
    monkeypatch.setattr(control, "notaus_aktiv", lambda d: True)
    assert _tool(client, key, "resume_farm")["isError"] and "resume" not in farm


@pytest.mark.parametrize("lage", [{"recovery": {"running": True}}, {"needs_home": True},
                                  {"error_class": "magazine_empty"}])
def test_ki_macht_ohne_blick_auf_die_anlage_nicht_weiter(client, db, farm, monkeypatch, lage):
    key = _key()
    monkeypatch.setitem(autofarm._farm, "needs_home", False)
    monkeypatch.setattr(autofarm, "_magazine_count", lambda *a: 0)
    _tool(client, key, "pause_farm")
    autofarm._farm.update(lage)
    assert _tool(client, key, "resume_farm")["isError"] and "resume" not in farm
