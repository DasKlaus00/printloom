"""MCP-Server: Claude Code und andere KI-Programme mit Printloom verbinden (seit v1.1.94).

POST /api/mcp spricht „Streamable HTTP“ des Model Context Protocol, nur mit JSON-Antworten:
keine Sitzungen, kein SSE, nur Werkzeuge. Von Hand geschrieben: Gebraucht wird nur eine
Handvoll Nachrichten, dafür lohnt keine weitere Abhängigkeit.

Zwei Generationen von Clients: bis 2025-11-25 beginnt ein Client mit `initialize`; ab
2026-07-28 trägt jede Anfrage ihre Version selbst (`_meta`, dazu Kopfzeilen, die zum Inhalt
passen müssen). https://modelcontextprotocol.io/specification/2026-07-28
"""
from __future__ import annotations

import json
import logging
import re
import secrets
import time
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.routers import bed_check
from app.services import mcp_access, mcp_tools, support_log

router = APIRouter()
# Betriebsart und Schlüssel liegen absichtlich nicht unter /api/mcp: Wer dort am Proxy die
# Anmeldung abschaltet, damit ein KI-Programm durchkommt, gibt sonst auch sie frei.
admin = APIRouter()
logger = logging.getLogger("printloom.mcp")

MODERN = "2026-07-28"
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
_META = "io.modelcontextprotocol/"
MAX_BODY = 1024 * 1024
MAX_BATCH = 20

PARSE_ERROR, INVALID_REQUEST, NO_METHOD, INVALID_PARAMS = -32700, -32600, -32601, -32602
INTERNAL, HEADER_MISMATCH, BAD_VERSION = -32603, -32020, -32022


class RpcError(Exception):
    def __init__(self, code: int, message: str, status: int = 400, data: Any = None):
        super().__init__(message)
        self.code, self.message, self.status, self.data = code, message, status, data


def _server_info() -> dict:
    from app.routers.system import _get_current_version
    return {"name": "printloom", "title": "Printloom", "version": _get_current_version()}


# ── Zugang ───────────────────────────────────────────────────────────────────

def _mode_for(request: Request) -> str:
    """Betriebsart der Anfrage; ohne gültigen Schlüssel ist hier Schluss."""
    mode = mcp_access.mode()
    if mode == "off":
        raise HTTPException(403, "AI access is switched off (Printloom: AI access)")
    # Der zweite Kopf ist für Aufbauten, in denen „Authorization“ schon dem Proxy gehört.
    key = request.headers.get("x-printloom-key")
    if not key:
        scheme, _, value = (request.headers.get("authorization") or "").partition(" ")
        key = value.strip() if scheme.lower() == "bearer" else None
    if not mcp_access.key_ok(key):
        raise HTTPException(401, "Missing or wrong Printloom access key",
                            headers={"WWW-Authenticate": "Bearer"})
    return mode


class ModeBody(BaseModel):
    mode: str


@admin.get("")
def get_access():
    return mcp_access.public()


@admin.put("")
def put_access(body: ModeBody):
    try:
        out = mcp_access.set_mode(body.mode)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if out["mode"] != "control":
        _uploads.clear()
        bed_check.forget()
    logger.info(f"AI access mode: {out['mode']}")
    return out


class RightsBody(BaseModel):
    rights: dict[str, str]


@admin.put("/rights")
def put_rights(body: RightsBody):
    try:
        out = mcp_access.set_rights(body.rights)
    except ValueError as e:
        raise HTTPException(400, str(e))
    _uploads.clear()
    bed_check.forget()
    logger.info("AI access rights: " + ", ".join(f"{r['area']}={r['level']}" for r in out["rights"]))
    return out


@admin.post("/key")
def create_key(response: Response):
    """Neuer Schlüssel. Nur diese Antwort enthält ihn, gespeichert ist nur sein Hash."""
    key = mcp_access.new_key()
    _uploads.clear()
    bed_check.forget()
    logger.info("New AI access key created, the previous one is void")
    response.headers["Cache-Control"] = "no-store"
    return {**mcp_access.public(), "key": key}


# ── Hochladen ────────────────────────────────────────────────────────────────
# Eine Druckdatei passt nicht durch ein Sprachmodell. Das Werkzeug create_upload gibt einen
# einmaligen Link aus, das KI-Programm schickt die Datei selbst dorthin (curl).
UPLOAD_TTL_S = 15 * 60
UPLOADS_MAX = 50
_uploads: dict = {}          # Kennung → {"name", "queue", "until", "grant"}
_HOST = re.compile(r"[A-Za-z0-9._:\[\]-]+")


def _base_url(request: Request) -> str:
    """Adresse, unter der der Client Printloom erreicht. Sie steht gleich in einer
    Befehlszeile, deshalb nur harmlose Zeichen."""
    host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip() \
        or request.headers.get("host") or ""
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme).split(",")[0].strip()
    if not _HOST.fullmatch(host) or proto not in ("http", "https"):
        raise mcp_tools.ToolError("Cannot determine the address of Printloom")
    return f"{proto}://{host}"


def _new_upload(request: Request, name: str, queue: bool, grant: Optional[str]) -> str:
    base = _base_url(request)
    now = time.monotonic()
    for old in [t for t, u in _uploads.items() if u["until"] < now]:
        _uploads.pop(old, None)
    while len(_uploads) >= UPLOADS_MAX:
        _uploads.pop(next(iter(_uploads)))
    ticket = secrets.token_urlsafe(24)
    _uploads[ticket] = {"name": name, "queue": queue, "until": now + UPLOAD_TTL_S,
                        "grant": grant}
    # Als Parameter, nicht im Pfad: Den Pfad jeder Anfrage schreibt main.py ins Support-Log.
    return f"{base}/api/mcp/upload?ticket={ticket}"


@router.put("/upload")
async def upload(request: Request, ticket: str = ""):
    from app.routers import slicer
    entry = _uploads.pop(ticket, None)       # sofort weg: ein Link, eine Datei

    def still_allowed() -> None:
        """Auch nach dem Empfang: Eine große Datei läuft Minuten, und so lange kann der
        Zugriff abgeschaltet oder der Schlüssel ersetzt worden sein."""
        if not entry or not entry["grant"] or mcp_access.grant() != entry["grant"]:
            raise HTTPException(404, "Upload link unknown, used or expired: request a new one")
    still_allowed()
    if entry["until"] < time.monotonic():
        raise HTTPException(404, "Upload link unknown, used or expired: request a new one")
    ftype = next(t for t in mcp_tools.PRINT_TYPES if entry["name"].lower().endswith(t))
    with mcp_access.acting(entry["grant"]):
        out = await slicer._store_upload(request, entry["name"], ftype, entry["queue"], still_allowed)
    # Der Farm-Check nennt auch die geladenen Spulen und die Maße des Regals.
    have = mcp_access.rights()
    hidden = [k for k, area in (("spool", "printer"), ("height", "rack"))
              if not mcp_access.allows(have, area, "read")]
    return {**out, "checks": [{k: v for k, v in c.items() if k not in hidden} for c in out["checks"]]}


# ── Protokoll ────────────────────────────────────────────────────────────────

def _no_constant(name: str):
    raise ValueError(f"{name} is not JSON")


async def _body(request: Request) -> Any:
    raw = bytearray()
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_BODY:
            raise RpcError(INVALID_REQUEST, "Request too large", 413)
    try:
        msg = json.loads(raw, parse_constant=_no_constant)
        # Halbe Ersatzzeichen ("\ud800") nimmt JSON an, Datenbank und Antwort nicht.
        json.dumps(msg, ensure_ascii=False).encode("utf-8")
        return msg
    except (ValueError, RecursionError):
        raise RpcError(PARSE_ERROR, "Parse error")


def _bad_version(requested: Any) -> RpcError:
    return RpcError(BAD_VERSION, "Unsupported protocol version", 400,
                    {"supported": [MODERN, *LEGACY], "requested": str(requested)[:40]})


def _is_modern(request: Request, msg: dict) -> bool:
    """Welche Generation spricht hier? Prüft bei der neuen auch die Pflichtangaben."""
    head = request.headers.get("mcp-protocol-version")
    params = msg.get("params")
    params = params if isinstance(params, dict) else {}
    meta = params.get("_meta")
    meta = meta if isinstance(meta, dict) else {}
    version = meta.get(_META + "protocolVersion")
    if msg["method"] == "initialize" or (version is None and (head is None or head in LEGACY)):
        return False
    if version is None:
        if head != MODERN:
            raise _bad_version(head)
        raise RpcError(INVALID_PARAMS, f"Missing _meta {_META}protocolVersion")
    if head != version:
        raise RpcError(HEADER_MISMATCH, "MCP-Protocol-Version does not match the request")
    if version != MODERN:
        raise _bad_version(version)
    if request.headers.get("mcp-method") != msg["method"]:
        raise RpcError(HEADER_MISMATCH, "Mcp-Method does not match the request")
    if msg["method"] == "tools/call" and request.headers.get("mcp-name") != params.get("name"):
        raise RpcError(HEADER_MISMATCH, "Mcp-Name does not match the request")
    if "id" in msg and not isinstance(meta.get(_META + "clientCapabilities"), dict):
        raise RpcError(INVALID_PARAMS, f"Missing _meta {_META}clientCapabilities")
    return True


async def _call_tool(request: Request, mode: str, params: dict, modern: bool) -> dict:
    name = params.get("name")
    tool = mcp_tools.TOOLS.get(name) if isinstance(name, str) else None
    if tool is None:
        raise RpcError(INVALID_PARAMS, "Unknown tool", 400 if modern else 200)
    # Erst die Freigabe, dann die Rechte: Ändert sich dazwischen etwas, passt die Freigabe
    # nicht mehr, und Api lässt nichts durch.
    grant = mcp_access.grant()
    have = mcp_access.rights()
    api = mcp_tools.Api(request.app, lambda n, q: _new_upload(request, n, q, grant), have, grant)
    try:
        if tool.control and mode != "control":
            raise mcp_tools.ToolError("AI access is read-only. The user can allow control in Printloom "
                                      "(AI access).")
        mcp_tools.check_rights(tool.needs, have)
        args = mcp_tools.check_args(tool, params.get("arguments"))
        if tool.control:
            logger.info(f"AI tool: {tool.name}")
        return mcp_tools.to_content(await tool.run(api, args))
    except mcp_tools.ToolError as e:
        return {"content": [{"type": "text", "text": support_log.clean(e)}], "isError": True}


async def _dispatch(request: Request, mode: str, msg: dict, modern: bool) -> dict:
    method, params = msg["method"], msg.get("params") or {}
    if not isinstance(params, dict):
        raise RpcError(INVALID_PARAMS, "params must be an object")
    capabilities = {"tools": {}}
    # Die Liste hängt an der Betriebsart: nicht zwischenspeichern.
    fresh = {"ttlMs": 0, "cacheScope": "private"} if modern else {}
    if method == "initialize":
        wanted = params.get("protocolVersion")
        return {"protocolVersion": wanted if wanted in LEGACY else LEGACY[0],
                "capabilities": capabilities, "serverInfo": _server_info(),
                "instructions": mcp_tools.INSTRUCTIONS}
    if method == "ping" and not modern:
        return {}
    if method == "server/discover" and modern:
        return {"supportedVersions": [MODERN, *LEGACY], "capabilities": capabilities,
                "instructions": mcp_tools.INSTRUCTIONS, **fresh}
    if method == "tools/list":
        return {"tools": [t.public() for t in mcp_tools.visible(mode, mcp_access.rights())], **fresh}
    if method == "tools/call":
        return await _call_tool(request, mode, params, modern)
    # 404 nur für neue Clients: Ein alter hielte damit die ganze Adresse für falsch.
    raise RpcError(NO_METHOD, "Method not found", 404 if modern else 200)


def _error(e: RpcError, mid: Any = None) -> dict:
    err = {"code": e.code, "message": e.message}
    if e.data is not None:
        err["data"] = e.data
    return {"jsonrpc": "2.0", "id": mid, "error": err}


async def _handle(request: Request, mode: str, msg: Any) -> tuple:
    """Eine Nachricht → (HTTP-Status, Antwort). None = Benachrichtigung, keine Antwort."""
    mid = msg.get("id") if isinstance(msg, dict) else None
    if isinstance(mid, bool) or not isinstance(mid, (str, int, type(None))):
        mid = None
    try:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            raise RpcError(INVALID_REQUEST, "Invalid request")
        if "method" not in msg and ("result" in msg or "error" in msg):
            return 202, None                    # Antwort eines alten Clients: nichts zu tun
        if not isinstance(msg.get("method"), str):
            raise RpcError(INVALID_REQUEST, "Invalid request")
        modern = _is_modern(request, msg)
        if "id" not in msg:
            return 202, None
        if mid is None:
            raise RpcError(INVALID_REQUEST, "Invalid id")
        result = await _dispatch(request, mode, msg, modern)
    except RpcError as e:
        return e.status, _error(e, mid)
    except Exception:
        logger.exception("MCP request failed")
        return 500, _error(RpcError(INTERNAL, "Internal error"), mid)
    if modern:
        result = {"resultType": "complete", **result, "_meta": {_META + "serverInfo": _server_info()}}
    return 200, {"jsonrpc": "2.0", "id": mid, "result": result}


@router.post("")
async def mcp_endpoint(request: Request):
    _mode_for(request)                          # ohne Zugang gar nicht erst empfangen
    try:
        msg = await _body(request)
    except RpcError as e:
        return JSONResponse(_error(e), status_code=e.status)
    if isinstance(msg, list):                   # Sammelanfragen gab es nur in 2025-03-26
        if not 1 <= len(msg) <= MAX_BATCH:
            return JSONResponse(_error(RpcError(INVALID_REQUEST, "Invalid batch")), status_code=400)
        replies = []
        for m in msg:
            # Jedes Mal neu fragen: „Aus“ gilt auch mitten in einer Sammelanfrage.
            reply = (await _handle(request, _mode_for(request), m))[1]
            if reply:
                replies.append(reply)
        return JSONResponse(replies) if replies else Response(status_code=202)
    # Neu fragen: Während des Empfangs kann der Zugriff abgeschaltet worden sein.
    status, reply = await _handle(request, _mode_for(request), msg)
    return JSONResponse(reply, status_code=status) if reply else Response(status_code=status)


@router.api_route("", methods=["GET", "DELETE"], include_in_schema=False)
def no_stream():
    """Kein Server-Stream und keine Sitzungen: So sagt es der Standard alten Clients."""
    raise HTTPException(405, "Use POST", headers={"Allow": "POST"})
