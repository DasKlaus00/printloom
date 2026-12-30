import asyncio
import html
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from app.routers import (bed_check, files, devices, control, calibration, printer, rack_manager, system, autofarm,
                         project, profiles, filaments, push, folders, online, slicer, dry_run, mcp, night)
from app.db.database import init_db, SessionLocal
from app import paths
from app.services import credentials, request_guard, support_log

# Datenordner (db/, uploads/) früh sicherstellen — nativ liegen sie im
# Nutzerverzeichnis, in Docker unter /app (siehe app.paths).
paths.ensure_dirs()

# INFO statt DEBUG: DEBUG ließ uvicorn + alle Bibliotheken (MQTT/HTTP/FTP) sehr
# viel protokollieren — unnötige CPU-/IO-Last und ein endlos wachsendes Log. Die
# App-eigenen Meldungen laufen über logger.info und bleiben damit sichtbar.
logging.basicConfig(level=logging.INFO)
logging.getLogger("app").setLevel(logging.INFO)
# Gesprächige Drittanbieter-Logger zusätzlich dämpfen (Zugriffslog, HTTP, MQTT).
for _noisy in ("uvicorn.access", "httpx", "httpcore", "paho", "paho.mqtt", "watchfiles"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)
# Keine Zugangsdaten im Log (seit v1.1.73): jede Zeile läuft durch credentials.scrub.
# Deckt auch die Windows-App ab, deren Log-Handler vor diesem Import entsteht.
credentials.install_log_scrub()
# Englisches Support-Log im Datenordner (seit v1.1.90), siehe services/support_log.py.
support_log.install()

# Kamera-Default festlegen BEVOR init_db() die Datenbank anlegt: nur eine echte
# Neuinstallation (keine printloom.db) bekommt den neuen Default „Kamera aus";
# bestehende Installationen werden auf „aktiv" eingefroren (kein Funktionsverlust).
from app.services import appsettings as _appsettings
_appsettings.init_camera_default()

# Initialize database
init_db()

# Regal-Datei einmal anlegen: Ohne sie zeigte die Oberfläche ein Standard-Regal,
# während die Farm {} sah.
from app.services import rack_store as _rack_store  # noqa: E402
try:
    _rack_store.ensure_file()
except OSError as _e:
    logging.getLogger(__name__).error(f"Rack file not created: {_e}")


def _hide_device_secrets() -> None:
    """Seriennummern und Access-Codes aller Geräte im Support-Log ersetzen — auch
    dort, wo eine Bibliothek sie nennt (MQTT-Topic device/<serial>/report)."""
    from app.models.models import Device
    db = SessionLocal()
    try:
        for d in db.query(Device).all():
            support_log.hide_device(d)
    finally:
        db.close()


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    # Verlorene Ausnahmen in asyncio-Tasks mit Traceback ins Support-Log.
    asyncio.get_running_loop().set_exception_handler(support_log.asyncio_handler)
    try:
        _hide_device_secrets()
    except Exception as e:
        logging.getLogger(__name__).warning(f"Device secrets not registered for the log: {e}")
    try:
        from app.routers import system
        system.sync_update_channel()
    except Exception as e:
        logging.getLogger(__name__).warning(f"Update channel not synced: {e}")
    # Bauraumlüfter-Guard: hält bei aktivierter Geräte-Option die Bauraumlüftung aus
    # (nutzt die persistente MQTT-Verbindung, ~5-s-Takt). Idempotent.
    try:
        from app.services import chamber_fan_guard
        chamber_fan_guard.start()
    except Exception as e:
        logging.getLogger(__name__).warning(f"chamber_fan_guard start failed: {e}")
    try:
        from app.services import nightly
        nightly.start()          # tägliche Sicherung, auf Wunsch Morgenbericht
    except Exception as e:
        logging.getLogger(__name__).warning(f"nightly start failed: {e}")
    yield
    logging.getLogger("printloom.app").info("=== Printloom shutting down ===")


# Kein CORS-Middleware: Die Oberfläche kommt vom selben Server (im Dev über den
# Vite-Proxy), braucht also keine Freigabe für fremde Herkunft. Bis v1.1.34 stand
# hier allow_origins=["*"] MIT allow_credentials — Starlette spiegelt dann bei
# Anfragen mit Cookie die Herkunft zurück. Hinter einer Anmeldung (authentik) hätte
# damit jede fremde Webseite im Browser des angemeldeten Nutzers die API lesen
# dürfen, das Backup mit allen Zugangsdaten eingeschlossen.
# strict_content_type: Eigene Skripte (Home Assistant, curl) schicken JSON oft ohne Content-Type;
# gegen fremde Seiten schützt der Wächter unten. telemetry: Printloom hat keine.
app = FastAPI(title="Printloom - 3D Print Farm Controller", lifespan=_lifespan, strict_content_type=False,
              telemetry={"tracing": False, "metrics": False, "logs": False, "auto_configure": False})


# Ohne CORS kann eine fremde Seite nichts LESEN — schreiben aber schon: ein
# Formular, das sich selbst abschickt, braucht keine Freigabe. Bis v1.1.38 hätte
# so jede Webseite, die man im Heimnetz (oder angemeldet hinter authentik) öffnet,
# ein Update samt Neustart auslösen, ein Backup einspielen oder den Arm bewegen
# können. v1.1.39 sperrte das über `Sec-Fetch-Site` — den Kopf schicken Browser aber
# nur an https- und localhost-Adressen, über http://<IP> fehlt er. Seit v1.1.42
# prüft der Wächter deshalb zusätzlich die Adresse (gegen DNS-Rebinding) und die
# Herkunft (Origin); die Regeln stehen in app/services/request_guard.py. Aufrufe
# ohne Browser (Home Assistant, curl, Skripte) schicken weder Sec-Fetch-Site noch
# Origin und bleiben erlaubt, solange sie eine Heimnetz-Adresse benutzen.
# Reines ASGI statt @app.middleware: BaseHTTPMiddleware hat bei langlaufenden
# Streams (Kamera) bekannte Macken beim Verbindungsende.
FOREIGN_ORIGIN = request_guard.FOREIGN_ORIGIN
_log = logging.getLogger("app.request_guard")
# Jede abgelehnte Adresse nur einmal ins Log, und höchstens so viele: Eine Seite,
# die wild Namen durchprobiert, soll das Log nicht füllen.
_logged_hosts: set = set()
_LOG_HOSTS_MAX = 50


def _unknown_host_page(host: str) -> HTMLResponse:
    h = html.escape(host or "?")
    body = f"""<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Printloom</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;max-width:40rem;margin:3rem auto;padding:0 1rem}}
code{{background:#eee;padding:0 .25rem;border-radius:.2rem}}</style></head><body>
<h1>Adresse nicht freigegeben</h1>
<p>Printloom wurde über <code>{h}</code> aufgerufen. Diesen Namen kennt Printloom nicht,
deshalb ist die Anfrage gesperrt. So kann keine fremde Webseite Printloom über einen
umgeleiteten Namen steuern (DNS-Rebinding).</p>
<p>Öffne Printloom über die IP-Adresse, oder trage den Namen beim Start ein:
<code>PRINTLOOM_ALLOWED_HOSTS={h}</code> (mehrere mit Komma, <code>*.beispiel.de</code>
für alle Unternamen). In Docker gehört die Zeile unter <code>environment:</code> in die
docker-compose.yml.</p>
<hr><p lang="en"><b>Address not allowed.</b> Printloom was opened as <code>{h}</code>,
which it does not know. Open it by IP address, or start it with
<code>PRINTLOOM_ALLOWED_HOSTS={h}</code>.</p></body></html>"""
    return HTMLResponse(body, status_code=403)


class _NoForeignWrites:
    def __init__(self, app):
        self.inner = app

    async def __call__(self, scope, receive, send):
        kind = scope["type"]
        if kind not in ("http", "websocket"):
            await self.inner(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1")
                   for k, v in (scope.get("headers") or [])}
        reason = request_guard.decide(kind, scope.get("method"), headers)
        if reason:
            host = headers.get("host", "")
            if (reason == request_guard.UNKNOWN_HOST and host not in _logged_hosts
                    and len(_logged_hosts) < _LOG_HOSTS_MAX):
                _logged_hosts.add(host)
                # Die Konsole nennt den Namen (er wird gebraucht), support_log.clean verbirgt ihn.
                _log.warning("Request to unknown address %r rejected. If this is Printloom's own "
                             "address, add it to PRINTLOOM_ALLOWED_HOSTS.", host)
            if kind == "websocket":
                # Erst websocket.connect annehmen, dann ablehnen (HTTP 403 beim Handshake).
                await receive()
                await send({"type": "websocket.close", "code": 1008})
            elif reason == request_guard.UNKNOWN_HOST and not scope.get("path", "").startswith("/api"):
                await _unknown_host_page(host)(scope, receive, send)
            else:
                await JSONResponse(status_code=403, content={"detail": reason})(scope, receive, send)
            return

        if kind == "websocket":
            await self.inner(scope, receive, send)
            return

        # Gegen das Einbetten in fremde Seiten: Köpfe an jede Antwort hängen, auch an
        # Kamera-Streams (dort stören sie nicht).
        # nosniff überall: Der Browser soll nie aus einer Antwort etwas anderes machen,
        # als ihr Typ sagt (z. B. Text von einem Gerät als HTML ausführen).
        extra = [*request_guard.frame_headers(), (b"x-content-type-options", b"nosniff")]

        async def send_with_frame_headers(message):
            if message["type"] == "http.response.start":
                message = {**message, "headers": [*message.get("headers", []), *extra]}
            await send(message)

        await self.inner(scope, receive, send_with_frame_headers)


app.add_middleware(_NoForeignWrites)


# ── Support-Log: Bedienungen, Fehlerantworten, langsame Anfragen (seit v1.1.90) ──
_req_log = logging.getLogger("printloom.api")
SLOW_REQUEST_S = 5.0
REPEAT_QUIET_S = 60.0           # dieselbe Fehlerantwort höchstens einmal je Minute
_MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
_req_seen: dict = {}            # (Methode, Pfad, Status) → [zuletzt geloggt, unterdrückt]


def request_log_line(method: str, path: str, code: int, seconds: float, now: float):
    """→ (Stufe, Zeile) oder None. Jede Bedienung (POST/PUT/PATCH/DELETE), jede Antwort
    ab 400 und jede langsame Anfrage; reine Abfragen (GET 2xx/3xx) nicht — sie pollen
    im Sekundentakt und fluteten das Log. Kamera-Streams laufen absichtlich lange."""
    if method == "GET" and "/camera/" in path and code < 400:
        return None
    if not (method in _MUTATING or code >= 400 or seconds >= SLOW_REQUEST_S):
        return None
    note = ""
    if method not in _MUTATING:           # Abfragen: Fehler und Langsamkeit gebremst
        key = (method, path, code)
        last = _req_seen.get(key)
        if last and now - last[0] < REPEAT_QUIET_S:
            last[1] += 1
            return None
        if last and last[1]:
            note = f" (+{last[1]} identical in the last minutes)"
        _req_seen[key] = [now, 0]
        if len(_req_seen) > 500:                    # Pfade mit IDs: nicht endlos wachsen
            _req_seen.clear()
    level = logging.WARNING if code >= 500 else logging.INFO
    return level, f"{method} {path} → {code} ({seconds * 1000:.0f} ms){note}"


class _RequestLog:
    """Reines ASGI (wie _NoForeignWrites): Status und Dauer jeder Anfrage; unerwartete
    Ausnahmen mit Traceback, bevor Starlette sie in eine 500 verwandelt."""

    def __init__(self, app):
        self.inner = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.inner(scope, receive, send)
            return
        t0, status = time.monotonic(), {}

        async def send_status(message):
            if message["type"] == "http.response.start":
                status["code"] = message.get("status", 0)
            await send(message)

        method, path = scope.get("method", "?"), scope.get("path", "?")
        try:
            await self.inner(scope, receive, send_status)
        except Exception:
            _req_log.error(f"{method} {path} → unhandled exception after "
                           f"{(time.monotonic() - t0) * 1000:.0f} ms", exc_info=True)
            raise
        if "code" in status:
            hit = request_log_line(method, path, status["code"], time.monotonic() - t0, time.monotonic())
            if hit:
                _req_log.log(*hit)


app.add_middleware(_RequestLog)

# Include routers
app.include_router(devices.router,       prefix="/api/devices",       tags=["Devices"])
app.include_router(files.router,         prefix="/api/files",         tags=["File Management"])
app.include_router(control.router,       prefix="/api/control",       tags=["Control"])
app.include_router(calibration.router,   prefix="/api/control/ottoeject/calibration", tags=["Control"])
app.include_router(printer.router,       prefix="/api/printer",       tags=["Printer"])
app.include_router(rack_manager.router,  prefix="/api/rack-manager",  tags=["Rack Manager"])
app.include_router(system.router,        prefix="/api/system",        tags=["System"])
app.include_router(autofarm.router,      prefix="/api/autofarm",      tags=["AutoFarm"])
app.include_router(dry_run.router,       prefix="/api/autofarm",      tags=["AutoFarm"])
app.include_router(night.router,         prefix="/api/autofarm",      tags=["AutoFarm"])
app.include_router(project.router,       prefix="/api/project",        tags=["Project"])
app.include_router(profiles.router,      prefix="/api/profiles",       tags=["Profiles"])
app.include_router(filaments.router,     prefix="/api/filaments",       tags=["Filaments"])
app.include_router(push.router,          prefix="/api/push",            tags=["Web-Push"])
app.include_router(folders.router,       prefix="/api/folders",         tags=["Folders"])
app.include_router(online.router,        prefix="/api/online",          tags=["Online-Dienste"])
app.include_router(slicer.router,        prefix="/api/slicer",          tags=["OrcaSlicer-Plugin"])
app.include_router(mcp.router,           prefix="/api/mcp",             tags=["KI-Zugriff (MCP)"])
app.include_router(bed_check.router,     prefix="/api/bed-check",       tags=["Druckbett-Prüfung"])
app.include_router(mcp.admin,            prefix="/api/system/ai-access", tags=["KI-Zugriff (MCP)"])


@app.get("/api/health")
async def health_check():
    return {"status": "healthy"}


# Eine kaputte Datendatei (Regal, Warteschlange, Sequenzen, …) beantwortet jeder
# Endpunkt gleich, statt Vorgaben auszuliefern oder sie beim Speichern über die
# echten Daten zu schreiben. Die Oberfläche übersetzt DATEI_UNLESBAR und verweist
# auf System → Datenspeicher.
from fastapi.exception_handlers import request_validation_exception_handler  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from app.services.storage import BrokenFile as _BrokenFile  # noqa: E402


@app.exception_handler(RequestValidationError)
async def _validation_handler(request: Request, exc: RequestValidationError):
    """Wie FastAPI. Dessen Antwort enthält die Eingabe; steht darin NaN oder ein halbes
    Emoji, lässt sie sich nicht ausliefern, und aus dem 422 wurde ein 500."""
    try:
        return await request_validation_exception_handler(request, exc)
    except ValueError:                          # auch UnicodeEncodeError
        return JSONResponse(status_code=422, content={"detail": [
            {"type": e.get("type"), "msg": "Ungültiger Wert"} for e in exc.errors()]})


@app.exception_handler(_BrokenFile)
async def _broken_file_handler(request: Request, exc: _BrokenFile):
    import os as _os
    logging.getLogger("app.storage").error(f"{request.url.path}: {exc}")
    return JSONResponse(status_code=503, content={
        "detail": "DATEI_UNLESBAR", "file": _os.path.basename(exc.path), "reason": exc.reason})

# Serve static frontend files (zentral aufgelöst: Docker=/app/frontend/dist,
# nativ=Bundle, Dev=frontend/dist)
frontend_path = paths.frontend_dir()

if frontend_path.exists():
    # Vite hängt an jeden Asset-Namen einen Hash über den INHALT (index-a1b2c3.js).
    # Ändert sich der Inhalt, ändert sich der Name — dieselbe Datei kann sich also
    # nie ändern und darf beliebig lange im Browser liegen bleiben. Spart bei jedem
    # Seitenaufruf einen Schwung Anfragen.
    class _ImmutableAssets(StaticFiles):
        async def get_response(self, path, scope):
            resp = await super().get_response(path, scope)
            if resp.status_code == 200:
                resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return resp

    app.mount("/assets", _ImmutableAssets(directory=frontend_path / "assets"), name="assets")

    # Die index.html dagegen NIE zwischenspeichern: In ihr stehen die gehashten
    # Asset-Namen. Liefert der Browser nach einem Update eine alte index.html aus
    # dem Cache, lädt er weiter das ALTE Frontend, während der Server schon die
    # neue Version meldet — die App lädt dann in einer Schleife immer wieder neu
    # („Update-Loop"). Der Verzicht auf den Cache kostet einen kleinen Request,
    # verhindert aber genau das.
    _NO_STORE = {"Cache-Control": "no-store, must-revalidate"}

    def _index() -> FileResponse:
        return FileResponse(frontend_path / "index.html", headers=_NO_STORE)

    # Serve index.html for root
    @app.get("/", response_class=HTMLResponse)
    async def serve_root():
        return _index()

    # Root-level static files (sw.js, manifest.webmanifest, icons, favicons) that
    # Vite emits into dist/ but outside /assets. These MUST be served with their
    # real content so the browser gets the correct MIME type — otherwise the SPA
    # fallback returns index.html (text/html) and the service worker registration
    # fails on iOS with "sw.js load failed" (unsupported MIME type).
    _MEDIA_OVERRIDES = {".webmanifest": "application/manifest+json"}

    def _serve_root_file(path: str):
        name = path.lstrip("/")
        # Only single-segment filenames — block any path traversal.
        if not name or "/" in name or ".." in name:
            return None
        target = frontend_path / name
        if target.is_file():
            ext = target.suffix.lower()
            media = _MEDIA_OVERRIDES.get(ext)
            return FileResponse(target, media_type=media) if media else FileResponse(target)
        return None

    # Custom 404 handler to serve real root files or the SPA for unknown routes.
    from starlette.exceptions import HTTPException as StarletteHTTPException

    @app.exception_handler(404)
    async def custom_404_handler(request: Request, exc: StarletteHTTPException):
        # API: JSON mit dem Grund des Endpunkts („Job nicht gefunden", „Upload unbekannt").
        # Bis v1.1.56 stand hier immer „Not Found", und jede Meldung ging verloren.
        # /.well-known/: KI-Programme suchen dort nach einer Anmeldung; die Startseite als
        # Antwort (200, HTML) hielten sie für eine kaputte.
        if request.url.path.startswith(("/api/", "/.well-known/")):
            detail = getattr(exc, "detail", None) or "Not Found"
            return JSONResponse(status_code=404, content={"detail": detail})
        # Serve a real root-level static file (sw.js, manifest, icons) if it exists…
        served = _serve_root_file(request.url.path)
        if served is not None:
            return served
        # …otherwise serve the SPA for client-side routing (ebenfalls ohne Cache,
        # es ist dieselbe index.html wie oben).
        return _index()
else:
    @app.get("/")
    async def root():
        return {"message": "Printloom API Server running. Frontend not available in development mode."}

if __name__ == "__main__":
    import os
    import uvicorn
    # Nativ bindet die Desktop-Hülle an 127.0.0.1; Docker weiter an 0.0.0.0.
    host = os.getenv("PRINTLOOM_HOST", "0.0.0.0")
    port = int(os.getenv("PRINTLOOM_PORT", "8000"))
    uvicorn.run(app, host=host, port=port)
