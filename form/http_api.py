"""Form Studio's local HTTP API: every MCP tool as an endpoint, over the same tool layer (form/mcp_server.py).

One source of truth. The server builds the MCP server once and calls its tools; nothing here re-implements a tool.
`POST /v1/tools/{name}` reaches every tool, the OpenAPI 3.1 document is generated from the tools' signatures and
docstrings, and the resource-style routes (projects, revisions, render, exports, jobs) are a table of aliases that
name a tool and how the request fills its arguments.

Security (docs/HTTP_API.md):
- binds 127.0.0.1 by default; any other address is refused unless `--allow-remote` is given;
- every /v1 route needs `Authorization: Bearer <token>`; the token is made on first run and kept in
  <data folder>/http_api_token with 0600 permissions;
- on a loopback bind the Host header must name loopback (DNS rebinding);
- CORS is off unless one exact origin is named (`--cors-origin`);
- request bodies are limited (`--max-body`, 8 MiB by default);
- the same gates as MCP: no tool approves a release, and routes that would (any name with "approve") are refused.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import hmac
import ipaddress
import json
import mimetypes
import os
import re
import secrets
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

API_VERSION = "1"
DEFAULT_PORT = 8765
MAX_BODY = 8 * 1024 * 1024
TOKEN_FILE = "http_api_token"
DOCS_HTML = Path(__file__).with_name("http_api_docs.html")
JOBS_KEPT = 200

# Approval is a person's act in Form Studio. No MCP tool approves; the API refuses any such name outright, so a
# tool added later under that name cannot open the gate over HTTP either.
FORBIDDEN = re.compile(r"approve", re.I)


class _Server(ThreadingHTTPServer):
    """A client that closed or reset its connection before its request line was read is not an error (on Windows
    ConnectionAbortedError, WinError 10053); socketserver printed a traceback for it. Anything else is reported."""
    daemon_threads = True

    def handle_error(self, request, client_address):
        e = sys.exc_info()[1]
        if isinstance(e, (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, hint: str = "", details: Any = None):
        super().__init__(message)
        self.status, self.code, self.message, self.hint, self.details = status, code, message, hint, details

    def body(self) -> dict:
        e = {"code": self.code, "message": self.message}
        if self.hint:
            e["hint"] = self.hint
        if self.details:
            e["details"] = self.details
        return {"error": e}


# ---------------------------------------------------------------- the tool layer

def _split_refusal(text: str) -> tuple[str, str, Any]:
    """_fail in mcp_server writes "message\\nHint: ...\\nDetails: {...}"; give the parts back."""
    msg, hint, details = text, "", None
    m = re.search(r"\nDetails: (.*)$", msg, re.S)
    if m:
        try:
            details = json.loads(m.group(1))
        except ValueError:
            details = m.group(1)
        msg = msg[:m.start()]
    m = re.search(r"\nHint: (.*)$", msg, re.S)
    if m:
        hint, msg = m.group(1).strip(), msg[:m.start()]
    return msg.strip(), hint, details


def map_error(name: str, exc: BaseException) -> ApiError:
    """A tool's exception as an HTTP error: unknown tool 404, bad arguments 422, unknown project or job 404, a
    refusal 400 (with its hint), anything else 500."""
    from pydantic import ValidationError
    text = str(exc)
    text = re.sub(rf"^Error executing tool {re.escape(name)}: ", "", text)
    if text.startswith("Unknown tool"):
        return ApiError(404, "unknown_tool", text, "GET /v1/tools lists every tool.")
    if isinstance(exc.__cause__, ValidationError) or isinstance(exc, ValidationError):
        err = exc if isinstance(exc, ValidationError) else exc.__cause__
        rows = [{"field": ".".join(str(x) for x in e["loc"]), "message": e["msg"]} for e in err.errors()]
        return ApiError(422, "invalid_arguments", f"The arguments for {name} are not valid.",
                        f"GET /openapi.json has the schema of {name}.", rows)
    msg, hint, details = _split_refusal(text)
    if re.match(r"Unknown (project|job|revision|release)", msg):
        return ApiError(404, "not_found", msg, hint, details)
    from mcp.server.mcpserver.exceptions import ToolError
    if isinstance(exc, ToolError):
        return ApiError(400, "refused", msg, hint, details)
    return ApiError(500, "internal", f"{type(exc).__name__}: {msg}"[:2000])


def normalise(result) -> dict:
    """A CallToolResult as JSON: {"result": ..., "notes": [...], "images": [{"mime_type", "data"}]}. The first text
    block is the tool's JSON; later ones are captions (as `form tool` reads them)."""
    if getattr(result, "is_error", False):
        texts = [getattr(b, "text", "") for b in getattr(result, "content", [])]
        raise ApiError(400, "refused", *(_split_refusal(" ".join(texts).strip() or "The tool refused.")[:2]))
    sc = getattr(result, "structured_content", None)
    blocks = list(getattr(result, "content", []) or [])
    out: dict = {}
    if sc is not None:
        out["result"] = sc["result"] if isinstance(sc, dict) and set(sc) == {"result"} else sc
    else:
        texts = [b.text for b in blocks if getattr(b, "type", "") == "text"]
        try:
            out["result"] = json.loads(texts[0]) if texts else None
            notes = texts[1:]
        except ValueError:
            out["result"], notes = None, texts
        if notes:
            out["notes"] = notes
    imgs = [{"mime_type": getattr(b, "mime_type", "image/png"), "data": b.data}
            for b in blocks if getattr(b, "type", "") == "image" and getattr(b, "data", None)]
    if imgs:
        out["images"] = imgs
    return out


class Tools:
    """The MCP server's tools, called from HTTP threads on one event loop of their own."""

    def __init__(self, server=None):
        if server is None:
            from . import mcp_server
            server = mcp_server.build()
        self.server = server
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, name="form-api-loop", daemon=True).start()
        self.tools = {t.name: t for t in self._wait(self.server.list_tools())}

    def _wait(self, coro, timeout: float | None = None):
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)

    def call(self, name: str, args: dict) -> dict:
        if FORBIDDEN.search(name):
            raise ApiError(403, "forbidden", "Release approval is not available over the API: a person approves in "
                           "Form Studio.", "POST /v1/tools/request_release returns the link the person opens.")
        if name not in self.tools:
            raise ApiError(404, "unknown_tool", f"Unknown tool: {name}", "GET /v1/tools lists every tool.")
        if not isinstance(args, dict):
            raise ApiError(422, "invalid_arguments", "The body must be one JSON object of the tool's arguments.")
        try:
            return normalise(self._wait(self.server.call_tool(name, args)))
        except ApiError:
            raise
        except Exception as e:  # noqa: BLE001  (every tool error becomes an HTTP error)
            raise map_error(name, e) from e

    def close(self):
        if self.loop.is_closed():           # closed already: nothing to stop (close is safe to call twice)
            return
        self.loop.call_soon_threadsafe(self.loop.stop)
        for _ in range(100):
            if not self.loop.is_running():
                break
            time.sleep(0.01)
        if not self.loop.is_running():
            self.loop.close()


# ---------------------------------------------------------------- API jobs (any tool call, run in the background)

class Jobs:
    def __init__(self, tools: Tools):
        self.tools, self.jobs, self.lock = tools, {}, threading.Lock()
        self.cond = threading.Condition(self.lock)

    def start(self, name: str, args: dict) -> dict:
        if FORBIDDEN.search(name) or name not in self.tools.tools:
            self.tools.call(name, args)              # raises the same error a direct call would
        jid = uuid.uuid4().hex[:12]
        job = {"id": jid, "tool": name, "state": "running", "created": time.time(), "updated": time.time()}
        with self.lock:
            self.jobs[jid] = job
            for old in sorted(self.jobs.values(), key=lambda j: j["created"])[:-JOBS_KEPT]:
                self.jobs.pop(old["id"], None)

        def go():
            try:
                res, state = {"response": self.tools.call(name, args)}, "done"
            except ApiError as e:
                res, state = {"status": e.status, **e.body()}, "failed"
            with self.cond:
                job.update(res, state=state, updated=time.time())
                self.cond.notify_all()
        threading.Thread(target=go, name=f"form-api-job-{jid}", daemon=True).start()
        return self.public(job)

    def get(self, jid: str, wait_s: float = 0) -> dict:
        with self.cond:
            job = self.jobs.get(jid)
            if job is None:
                raise ApiError(404, "not_found", "Unknown job.", "The id comes from a call with ?async=true.")
            end = time.time() + max(0.0, min(wait_s, 300))
            while job["state"] == "running" and time.time() < end:
                self.cond.wait(end - time.time())
            return self.public(job)

    @staticmethod
    def public(job: dict) -> dict:
        return {k: v for k, v in job.items()} | {"poll": f"/v1/jobs/{job['id']}", "events": f"/v1/jobs/{job['id']}/events"}


# ---------------------------------------------------------------- resource-style aliases (a tool and its arguments)
# (method, path pattern, tool, how path/query/body fill the arguments, summary). The logic stays in the tool.

def _q(query: dict, key: str, cast=str):
    v = query.get(key)
    return None if v is None else cast(v)


def _render_args(m, query, body):
    a = {"project": m["project"], "view": query.get("view", "iso")}
    for k, cast in (("rev", int), ("highlight", str), ("upto", str)):
        if query.get(k) is not None:
            a[k] = cast(query[k])
    return a


ALIASES = [
    ("GET", r"/v1/overview", "form_overview", lambda m, q, b: {}, "Engine, recipes and every design (form_overview)."),
    ("GET", r"/v1/search", "search_projects", lambda m, q, b: {"query": q["query"], "limit": int(q.get("limit", 20))},
     "Search designs, notes and documents (search_projects)."),
    ("POST", r"/v1/projects", "create_design", lambda m, q, b: b, "Create a design from code (create_design)."),
    ("GET", r"/v1/projects/(?P<project>[^/]+)", "get_project", lambda m, q, b: {"project": m["project"]},
     "A design's state: revision, parameters, checks, outputs (get_project)."),
    ("POST", r"/v1/projects/(?P<project>[^/]+)/revisions", "commit_change", lambda m, q, b: {**b, "project": m["project"]},
     "Save a change of values as a new revision (commit_change)."),
    ("GET", r"/v1/projects/(?P<project>[^/]+)/revisions/(?P<a>\d+)/diff/(?P<b>\d+)", "compare_revisions",
     lambda m, q, b: {"project": m["project"], "a": int(m["a"]), "b": int(m["b"])}, "Compare two revisions (compare_revisions)."),
    ("PATCH", r"/v1/projects/(?P<project>[^/]+)/design", "edit_design", lambda m, q, b: {**b, "project": m["project"]},
     "Edit the design's code with ops (edit_design)."),
    ("GET", r"/v1/projects/(?P<project>[^/]+)/render", "render", _render_args,
     "Render the part (render). The PNG itself with Accept: image/png or ?format=png."),
    ("POST", r"/v1/projects/(?P<project>[^/]+)/export", "run_pipeline", lambda m, q, b: {**b, "project": m["project"]},
     "Regenerate outputs: STEP, STL, checks (run_pipeline). Then GET .../exports."),
    ("GET", r"/v1/projects/(?P<project>[^/]+)/jobs/(?P<job>[^/]+)", "get_job",
     lambda m, q, b: {"project": m["project"], "job": m["job"], "wait_s": float(q.get("wait_s", 0))},
     "A pipeline job's status (get_job)."),
    ("POST", r"/v1/projects/(?P<project>[^/]+)/release-request", "request_release",
     lambda m, q, b: {"project": m["project"]}, "Ask for release; a person approves in Form Studio (request_release)."),
]


# ---------------------------------------------------------------- OpenAPI 3.1, generated from the tools

def _clean_schema(s: Any) -> Any:
    """The tool's JSON Schema (draft 2020-12, which OpenAPI 3.1 uses as is), copied."""
    return json.loads(json.dumps(s))


ERROR_SCHEMA = {"type": "object", "required": ["error"], "properties": {"error": {
    "type": "object", "required": ["code", "message"],
    "properties": {"code": {"type": "string", "enum": ["unauthorized", "forbidden", "unknown_tool", "not_found",
                                                       "invalid_arguments", "invalid_json", "too_large", "refused",
                                                       "bad_host", "internal"]},
                   "message": {"type": "string"}, "hint": {"type": "string"}, "details": {}}}}}
RESULT_SCHEMA = {"type": "object", "properties": {
    "result": {"description": "The tool's JSON result."},
    "notes": {"type": "array", "items": {"type": "string"}, "description": "Captions after the first text block."},
    "images": {"type": "array", "items": {"type": "object", "properties": {
        "mime_type": {"type": "string"}, "data": {"type": "string", "contentEncoding": "base64"}}}}}}
JOB_SCHEMA = {"type": "object", "properties": {
    "id": {"type": "string"}, "tool": {"type": "string"}, "state": {"type": "string", "enum": ["running", "done", "failed"]},
    "response": {"$ref": "#/components/schemas/ToolResult"}, "error": {}, "poll": {"type": "string"}, "events": {"type": "string"}}}


def _errors(*codes: int) -> dict:
    ref = {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}}}
    words = {400: "The tool refused (the hint says what to do)", 401: "No or wrong bearer token",
             403: "Not allowed over the API", 404: "Unknown tool, project or job", 413: "Body too large",
             422: "Invalid arguments", 500: "Internal error"}
    return {str(c): {"description": words[c], **ref} for c in codes}


def openapi(tools: dict, version: str = "") -> dict:
    """The OpenAPI 3.1 document: one operation per tool, generated from its input schema and docstring, then the
    aliases. Every tool appears; a test holds that."""
    paths: dict = {}
    ok = {"200": {"description": "The tool's result",
                  "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ToolResult"}}}},
          "202": {"description": "Started in the background (?async=true)",
                  "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Job"}}}}}
    for name, t in sorted(tools.items()):
        doc = (t.description or "").strip()
        ann = t.annotations
        paths[f"/v1/tools/{name}"] = {"post": {
            "operationId": name, "tags": ["tools"], "summary": doc.splitlines()[0][:200] if doc else name,
            "description": doc, "x-read-only": bool(getattr(ann, "read_only_hint", False)),
            "parameters": [{"name": "async", "in": "query", "required": False, "schema": {"type": "boolean"},
                            "description": "Run in the background and return a job (poll or stream it)."}],
            "requestBody": {"required": False, "content": {"application/json": {"schema": _clean_schema(t.input_schema)}}},
            "responses": ok | _errors(400, 401, 404, 413, 422, 500)}}
    for method, pat, tool, _fill, summary in ALIASES:
        path = re.sub(r"\(\?P<(\w+)>[^)]*\)", r"{\1}", pat)
        params = [{"name": n, "in": "path", "required": True, "schema": {"type": "string"}} for n in re.findall(r"\{(\w+)\}", path)]
        op = {"operationId": f"{method.lower()}_{re.sub(r'[^a-z0-9]+', '_', path.lower()).strip('_')}", "tags": ["resources"],
              "summary": summary, "description": f"An alias of POST /v1/tools/{tool}.", "x-tool": tool,
              "parameters": params, "responses": ok | _errors(400, 401, 404, 422, 500)}
        if method in ("POST", "PATCH") and tool in tools:
            op["requestBody"] = {"content": {"application/json": {"schema": _clean_schema(tools[tool].input_schema)}}}
        paths.setdefault(path, {})[method.lower()] = op
    dl = {"description": "The file", "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}
    paths["/v1/projects/{project}/exports"] = {"get": {
        "operationId": "list_exports", "tags": ["resources"], "summary": "The current export files with their download URLs.",
        "parameters": [{"name": "project", "in": "path", "required": True, "schema": {"type": "string"}}],
        "responses": {"200": {"description": "Files", "content": {"application/json": {"schema": {"type": "object"}}}}} | _errors(401, 404)}}
    paths["/v1/projects/{project}/exports/{key}/{file}"] = {"get": {
        "operationId": "download_export", "tags": ["resources"], "summary": "Download an export file (key: current or a key).",
        "parameters": [{"name": n, "in": "path", "required": True, "schema": {"type": "string"}} for n in ("project", "key", "file")],
        "responses": {"200": dl} | _errors(401, 404)}}
    paths["/v1/tools"] = {"get": {"operationId": "list_tools", "tags": ["meta"], "summary": "Every tool with its summary.",
                                  "responses": {"200": {"description": "Tools"}} | _errors(401)}}
    paths["/v1/jobs/{job}"] = {"get": {"operationId": "get_api_job", "tags": ["jobs"], "summary": "Poll a background call.",
        "parameters": [{"name": "job", "in": "path", "required": True, "schema": {"type": "string"}},
                       {"name": "wait_s", "in": "query", "schema": {"type": "number"}}],
        "responses": {"200": {"description": "The job", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Job"}}}}} | _errors(401, 404)}}
    sse = {"200": {"description": "Server-sent events: `state` while running, then `done` or `failed`.",
                   "content": {"text/event-stream": {"schema": {"type": "string"}}}}}
    paths["/v1/jobs/{job}/events"] = {"get": {"operationId": "stream_api_job", "tags": ["jobs"], "summary": "Stream a background call (SSE).",
        "parameters": [{"name": "job", "in": "path", "required": True, "schema": {"type": "string"}}], "responses": sse | _errors(401, 404)}}
    paths["/v1/projects/{project}/jobs/{job}/events"] = {"get": {"operationId": "stream_pipeline_job", "tags": ["jobs"],
        "summary": "Stream a pipeline job (SSE, over get_job).",
        "parameters": [{"name": n, "in": "path", "required": True, "schema": {"type": "string"}} for n in ("project", "job")],
        "responses": sse | _errors(401, 404)}}
    paths["/healthz"] = {"get": {"operationId": "health", "tags": ["meta"], "summary": "Liveness; no token needed.",
                                 "security": [], "responses": {"200": {"description": "ok"}}}}
    return {
        "openapi": "3.1.0",
        "info": {"title": "Form Studio HTTP API", "version": f"{API_VERSION}.0" + (f"+form.{version}" if version else ""),
                 "description": "Every Form Studio MCP tool as a local HTTP endpoint, generated from the same tool layer. "
                                "docs/HTTP_API.md has the security model.",
                 "license": {"name": "AGPL-3.0-or-later with the Form Studio Design Exception",
                             "identifier": "AGPL-3.0-or-later"}},
        "servers": [{"url": f"http://127.0.0.1:{DEFAULT_PORT}"}],
        "security": [{"bearer": []}],
        "components": {"securitySchemes": {"bearer": {"type": "http", "scheme": "bearer"}},
                       "schemas": {"Error": ERROR_SCHEMA, "ToolResult": RESULT_SCHEMA, "Job": JOB_SCHEMA}},
        "paths": paths,
        "x-tool-count": len(tools),
    }


# ---------------------------------------------------------------- token

def token_path(data_dir: Path) -> Path:
    return Path(data_dir) / TOKEN_FILE


def load_or_create_token(data_dir: Path) -> str:
    """The bearer token: made on first run (256 bits), kept with 0600 permissions. A file readable by others is
    tightened back to 0600."""
    p = token_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        if os.name == "posix" and (p.stat().st_mode & 0o077):
            os.chmod(p, 0o600)
        tok = p.read_text(encoding="utf-8").strip()
        if len(tok) >= 32:
            return tok
        p.unlink()
        return load_or_create_token(data_dir)
    tok = secrets.token_urlsafe(32)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(tok + "\n")
    return tok


def is_loopback(host: str) -> bool:
    if host in ("localhost",):
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


# ---------------------------------------------------------------- HTTP

class Api:
    def __init__(self, tools: Tools, token: str, *, host: str = "127.0.0.1", port: int = DEFAULT_PORT,
                 allow_remote: bool = False, cors_origin: str | None = None, max_body: int = MAX_BODY, studio=None):
        if not is_loopback(host) and not allow_remote:
            raise ApiError(400, "forbidden", f"Refusing to listen on {host}: the API binds loopback only.",
                           "Pass --allow-remote to listen on another address; every request still needs the token.")
        if not token or len(token) < 32:
            raise ApiError(400, "forbidden", "A token of at least 32 characters is required.")
        self.tools, self.jobs, self.token = tools, Jobs(tools), token
        self.host, self.port, self.allow_remote = host, port, allow_remote
        self.cors_origin, self.max_body = cors_origin, max_body
        self._studio = studio
        self._spec = None
        self.httpd: ThreadingHTTPServer | None = None

    def studio(self):
        if self._studio is None:
            from . import mcp_server
            self._studio = mcp_server.studio()
        return self._studio

    def spec(self) -> dict:
        if self._spec is None:
            from . import __version__
            self._spec = openapi(self.tools.tools, __version__)
        return self._spec

    def serve(self, block: bool = True):
        api = self

        class H(Handler):
            pass
        H.api = api
        self.httpd = _Server((self.host, self.port), H)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        if block:
            self.httpd.serve_forever()
        else:
            threading.Thread(target=self.httpd.serve_forever, name="form-api", daemon=True).start()
        return self

    def shutdown(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()

    # ---- exports: files under the project's artifacts/exports/<key>, never outside it
    def exports(self, pid: str) -> dict:
        st = self.studio()
        try:
            p = st.load(pid)
        except Exception as e:  # noqa: BLE001
            raise ApiError(404, "not_found", "Unknown project.") from e
        key = st.keys(p).get("exports")
        base = st.dir(pid) / "artifacts" / "exports" / str(key)
        files = sorted(f.name for f in base.iterdir() if f.is_file()) if key and base.is_dir() else []
        return {"project": pid, "key": key, "current": bool(files),
                "files": [{"name": n, "bytes": (base / n).stat().st_size,
                           "url": f"/v1/projects/{quote(pid)}/exports/{key}/{quote(n)}"} for n in files],
                **({} if files else {"hint": f"POST /v1/projects/{pid}/export makes them."})}

    def export_file(self, pid: str, key: str, name: str) -> Path:
        st = self.studio()
        if not re.fullmatch(r"[A-Za-z0-9_.\-]+", key) or not re.fullmatch(r"[A-Za-z0-9_.\-]+", name) or ".." in (key + name):
            raise ApiError(404, "not_found", "That file does not exist.")
        try:
            p = st.load(pid)
        except Exception as e:  # noqa: BLE001
            raise ApiError(404, "not_found", "Unknown project.") from e
        if key == "current":
            key = str(st.keys(p).get("exports"))
        base = (st.dir(pid) / "artifacts" / "exports").resolve()
        f = (base / key / name).resolve()
        if not f.is_relative_to(base) or not f.is_file():
            raise ApiError(404, "not_found", "That file does not exist (it may be stale and regenerated under a new key).")
        return f


class Handler(BaseHTTPRequestHandler):
    api: Api
    server_version = "FormStudioAPI/" + API_VERSION
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):          # quiet; never log headers (the token)
        if os.environ.get("FORM_API_LOG"):
            sys.stderr.write("form-api %s %s\n" % (self.command, self.path.split("?")[0]))

    # ---- plumbing
    def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self._cors()
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, obj, extra: dict | None = None):
        self._send(status, json.dumps(obj, default=str, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8", extra)

    def _cors(self):
        o = self.api.cors_origin
        if o and self.headers.get("Origin") == o:
            self.send_header("Access-Control-Allow-Origin", o)
            self.send_header("Vary", "Origin")

    def _err(self, e: ApiError):
        extra = {"WWW-Authenticate": 'Bearer realm="form"'} if e.status == 401 else None
        self._json(e.status, e.body(), extra)

    def _check_host(self):
        if self.api.allow_remote:
            return
        host = (self.headers.get("Host") or "").strip()
        name = host.rsplit(":", 1)[0] if not host.startswith("[") else host.split("]")[0] + "]"
        if not is_loopback(name):
            raise ApiError(421, "bad_host", "The Host header must name loopback (127.0.0.1 or localhost).")

    def _auth(self):
        h = self.headers.get("Authorization") or ""
        given = h[7:].strip() if h[:7].lower() == "bearer " else ""
        if not given or not hmac.compare_digest(given.encode(), self.api.token.encode()):
            raise ApiError(401, "unauthorized", "A bearer token is required.",
                           "Authorization: Bearer <token> (the token is in <data folder>/http_api_token).")

    def _body(self) -> dict:
        n = self.headers.get("Content-Length")
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            raise ApiError(411, "too_large", "Send a Content-Length; chunked bodies are not accepted.")
        try:
            n = int(n or 0)
        except ValueError:
            raise ApiError(400, "invalid_json", "Bad Content-Length.") from None
        if n > self.api.max_body:
            self.close_connection = True
            raise ApiError(413, "too_large", f"The body is {n:,} bytes; the limit is {self.api.max_body:,}.")
        raw = self.rfile.read(n) if n else b""
        if not raw.strip():
            return {}
        try:
            obj = json.loads(raw)
        except ValueError as e:
            raise ApiError(400, "invalid_json", f"The body is not JSON: {e}") from None
        if not isinstance(obj, dict):
            raise ApiError(422, "invalid_arguments", "The body must be one JSON object.")
        return obj

    def do_GET(self):
        self._route("GET")

    def do_HEAD(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def do_PATCH(self):
        self._route("PATCH")

    def do_PUT(self):
        self._route("PUT")

    def do_DELETE(self):
        self._route("DELETE")

    def do_OPTIONS(self):
        o = self.api.cors_origin
        if o and self.headers.get("Origin") == o:
            self.send_response(204)
            self._cors()
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self._json(405, {"error": {"code": "forbidden", "message": "CORS is off."}})

    # ---- routes
    def _route(self, method: str):
        try:
            self._check_host()
            u = urlparse(self.path)
            path = u.path.rstrip("/") or "/"
            query = {k: v[-1] for k, v in parse_qs(u.query).items()}
            if method == "GET" and path == "/healthz":
                return self._json(200, {"ok": True, "api": API_VERSION})
            if method == "GET" and path == "/openapi.json":
                return self._json(200, self.api.spec())
            if method == "GET" and path in ("/docs", "/docs/index.html"):
                return self._send(200, DOCS_HTML.read_bytes(), "text/html; charset=utf-8",
                                  {"Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                              "script-src 'self' 'unsafe-inline'; img-src 'self' data:"})
            if not path.startswith("/v1/"):
                raise ApiError(404, "not_found", "No such route.", "GET /docs or /openapi.json")
            self._auth()
            body = self._body() if method in ("POST", "PATCH", "PUT") else {}
            if FORBIDDEN.search(path):
                raise ApiError(403, "forbidden", "Release approval is not available over the API: a person approves "
                               "in Form Studio.", "POST /v1/projects/{project}/release-request returns the link.")
            return self._v1(method, path, query, body)
        except ApiError as e:
            return self._err(e)
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception as e:  # noqa: BLE001
            return self._err(ApiError(500, "internal", f"{type(e).__name__}: {e}"[:2000]))

    def _call(self, tool: str, args: dict, query: dict):
        if str(query.get("async", "")).lower() in ("1", "true", "yes"):
            return self._json(202, self.api.jobs.start(tool, args))
        return self._json(200, self.api.tools.call(tool, args))

    def _v1(self, method: str, path: str, query: dict, body: dict):
        api = self.api
        if method == "GET" and path == "/v1/tools":
            return self._json(200, {"count": len(api.tools.tools), "tools": [
                {"name": n, "summary": (t.description or "").strip().splitlines()[0][:200] if t.description else "",
                 "read_only": bool(getattr(t.annotations, "read_only_hint", False)), "url": f"/v1/tools/{n}"}
                for n, t in sorted(api.tools.tools.items())]})
        m = re.fullmatch(r"/v1/tools/([A-Za-z0-9_]+)", path)
        if m:
            if method != "POST":
                raise ApiError(405, "not_found", "Call a tool with POST.")
            return self._call(m.group(1), body, query)
        m = re.fullmatch(r"/v1/jobs/([0-9a-f]{12})", path)
        if m and method == "GET":
            return self._json(200, api.jobs.get(m.group(1), float(query.get("wait_s", 0))))
        m = re.fullmatch(r"/v1/jobs/([0-9a-f]{12})/events", path)
        if m and method == "GET":
            return self._sse(lambda first: api.jobs.get(m.group(1), 0 if first else 2.0),
                             lambda j: j["state"] != "running")
        m = re.fullmatch(r"/v1/projects/([^/]+)/jobs/([^/]+)/events", path)
        if m and method == "GET":
            pid, jid = m.groups()
            return self._sse(lambda first: api.tools.call("get_job", {"project": pid, "job": jid,
                                                                      "wait_s": 0 if first else 2.0})["result"],
                             lambda j: j.get("state") not in ("running", "queued"))
        m = re.fullmatch(r"/v1/projects/([^/]+)/exports", path)
        if m and method == "GET":
            return self._json(200, api.exports(m.group(1)))
        m = re.fullmatch(r"/v1/projects/([^/]+)/exports/([^/]+)/([^/]+)", path)
        if m and method == "GET":
            f = api.export_file(*m.groups())
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            return self._send(200, f.read_bytes(), ctype,
                              {"Content-Disposition": f'attachment; filename="{f.name}"'})
        for a_method, pat, tool, fill, _s in ALIASES:
            mm = re.fullmatch(pat, path)
            if mm and a_method == method:
                try:
                    args = fill(mm.groupdict(), query, body)
                except (KeyError, TypeError, ValueError) as e:
                    raise ApiError(422, "invalid_arguments", f"Bad path or query value: {e}") from None
                if tool == "render" and ("image/png" in (self.headers.get("Accept") or "") or query.get("format") == "png"):
                    out = api.tools.call(tool, args)
                    if not out.get("images"):
                        raise ApiError(500, "internal", "The render returned no image.")
                    return self._send(200, base64.b64decode(out["images"][0]["data"]), "image/png")
                return self._call(tool, args, query)
        raise ApiError(404, "not_found", "No such route.", "GET /openapi.json lists every route.")

    def _sse(self, poll, finished):
        first = poll(True)                     # raises 404 before any header is sent
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self._cors()
        self.end_headers()
        self.close_connection = True
        job, last, n = first, None, 0
        try:
            while True:
                text = json.dumps(job, default=str)
                done = finished(job)
                if text != last or done:
                    ev = (job.get("state") or "state") if done else "state"
                    self.wfile.write(f"id: {n}\nevent: {ev}\ndata: {text}\n\n".encode())
                    self.wfile.flush()
                    last, n = text, n + 1
                if done:
                    return None
                self.wfile.write(b": keep-alive\n\n")
                self.wfile.flush()
                job = poll(False)
        except (BrokenPipeError, ConnectionResetError):
            return None
        except ApiError as e:
            self.wfile.write(f"event: error\ndata: {json.dumps(e.body())}\n\n".encode())
            return None


# ---------------------------------------------------------------- command

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="form serve-api", description="Form Studio's local HTTP API (every MCP tool).")
    ap.add_argument("--port", type=int, default=int(os.environ.get("FORM_API_PORT", DEFAULT_PORT)))
    ap.add_argument("--host", default="127.0.0.1", help="loopback by default; any other address needs --allow-remote")
    ap.add_argument("--allow-remote", action="store_true", help="allow a non-loopback bind (the token is still required)")
    ap.add_argument("--cors-origin", default=None, help="allow exactly this browser origin (CORS is off by default)")
    ap.add_argument("--max-body", type=int, default=MAX_BODY, help=f"request body limit in bytes (default {MAX_BODY})")
    ap.add_argument("--print-token", action="store_true", help="print the token and exit")
    a = ap.parse_args(argv)
    from . import mcp_server
    st = mcp_server.studio()
    tok = load_or_create_token(st.root)
    if a.print_token:
        print(tok)
        return 0
    if not is_loopback(a.host) and not a.allow_remote:
        print(json.dumps({"error": {"message": f"Refusing to listen on {a.host}: the API binds loopback only.",
                                    "hint": "Pass --allow-remote to listen on another address."}}), file=sys.stderr)
        return 2
    from .capabilities import migrate_safely
    migrate_safely(st.cfg)
    api = Api(Tools(), tok, host=a.host, port=a.port, allow_remote=a.allow_remote, cors_origin=a.cors_origin,
              max_body=a.max_body, studio=st)
    threading.Thread(target=lambda: mcp_server._safe(st.kernel_id), daemon=True).start()   # warm the kernel
    api.serve(block=False)
    print(json.dumps({"url": f"http://{a.host}:{api.port}", "docs": f"http://{a.host}:{api.port}/docs",
                      "openapi": f"http://{a.host}:{api.port}/openapi.json", "token_file": str(token_path(st.root)),
                      "tools": len(api.tools.tools)}), flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        api.shutdown()
        st.stop_jobs()                # running jobs end as cancelled, not as a kernel crash
        st.kernel.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
