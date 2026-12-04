"""Model providers the person adds by URL: any server that speaks one of the wire formats Form Studio knows.

Settings › Agents › "Add a provider…" and `form providers add` ask for a name (optional), a base URL and an API key
(optional: a server on this computer often needs none), then `detect()` works out the rest without a model call:

1. The models endpoint: GET <base>/models, trying the URL as typed, with and without /v1, and the usual prefixes
   (/api/v1, /openai/v1, /api), plus Ollama's /api/tags. The answer's shape names the wire format:
   - OpenAI-compatible: {"object": "list", "data": [{"id": ...}]}  (OpenAI, OpenRouter, vLLM, LiteLLM, LM Studio, …)
   - Anthropic-compatible: {"data": [{"type": "model", "id", "display_name"}], "has_more", "first_id"}
   - Gemini: {"models": [{"name": "models/…", "supportedGenerationMethods"}]}; Form Studio then uses Gemini's
     OpenAI-compatible endpoint next to it (<base>/openai).
2. The chat endpoint: one real, minimal message to one listed model ("Reply OK", a few output tokens), the way a
   chat sends it. An empty body is not a test: llama.cpp, LM Studio and vLLM refuse it ("'messages' is required"),
   which proved nothing about whether a reply would come. The server's own words are kept when it refuses.
3. Which models take tools and images: from the list's own metadata when it gives it (OpenRouter's
   supported_parameters, Mistral's capabilities, Anthropic's capabilities, Ollama's /api/show). For the model the
   check talked to, a second tiny request with a "ping" tool says whether it calls tools (`probe()` does the same
   for any other model, on the person's click). A model that answered without calling the tool stays unknown.

Every request has a time limit: a local server that is still loading its model is given longer (CHECK_TIMEOUT_LOCAL),
and a check that runs out of time says so with what to look at.

Nothing is saved until the person saves the result. The URL, name and format go to providers.json next to Form
Studio's secrets file (owner-only, like it); the key goes into the secrets file (form/secrets.py) under
custom_<slug>_api_key and is never shown or printed again. Each saved provider becomes an API agent
(form/agents/api.py) in the model picker, Settings and `form chat --agent custom-<slug>`.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .. import fsutil, secrets
from . import providers as prov

FORMATS = {"openai": "OpenAI-compatible", "anthropic": "Anthropic-compatible", "gemini": "Gemini (OpenAI-compatible endpoint)"}
_LOCK = threading.Lock()
_CACHE: dict = {"key": None, "list": []}
# a 1×1 PNG, for the image test
_PIXEL = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


class ProviderSetupError(ValueError):
    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.hint = hint

    def public(self) -> dict:
        return {"message": str(self), "hint": self.hint}


# ---- storage ---------------------------------------------------------------------------------------------------------

def path():
    return secrets.path().with_name("providers.json")


def records() -> list[dict]:
    try:
        d = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = d.get("providers") if isinstance(d, dict) else None
    return [r for r in rows or [] if isinstance(r, dict) and re.fullmatch(r"custom-[a-z0-9-]{1,48}", str(r.get("id", "")))
            and r.get("wire") in ("openai", "anthropic") and str(r.get("base", "")).startswith(("http://", "https://"))]


def _write(rows: list[dict]) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"providers": rows}, f, indent=1, ensure_ascii=False)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    fsutil.replace(tmp, p)
    with _LOCK:
        _CACHE["key"] = None


def providers() -> list[prov.Provider]:
    """Every saved provider as a Provider. Re-read only when the file changed."""
    p = path()
    try:
        st = p.stat()
        key = (str(p), st.st_mtime_ns, st.st_size)
    except OSError:
        key = (str(p), None, None)
    with _LOCK:
        if _CACHE["key"] == key:
            return list(_CACHE["list"])
    out = [_provider(r) for r in records()]
    with _LOCK:
        _CACHE["key"], _CACHE["list"] = key, out
    return list(out)


def _provider(r: dict) -> prov.Provider:
    name = secrets.custom_name(r["id"][len("custom-"):])
    return prov.Provider(
        r["id"], str(r.get("name") or _host(r["base"])), r["wire"], r["base"].rstrip("/"),
        key=name if r.get("has_key") else None, local=bool(r.get("local")), docs=r["base"], simple_schema=True,
        skip=prov._NOT_CHAT, custom=True, probed=dict(r.get("probed") or {}),
        hint=f"Check {r.get('name') or _host(r['base'])} in Settings › Agents › Your providers (Test).",
        verified=f"{FORMATS.get(r.get('format') or r['wire'], r['wire'])}; the connection was tested when you added it")


def _host(url: str) -> str:
    return urllib.parse.urlparse(url).netloc or url


def _host_is(url: str, domain: str) -> bool:
    """True when the URL's host is the domain or one of its subdomains (not a host that merely contains it)."""
    h = (urllib.parse.urlparse(url).hostname or "").lower().rstrip(".")
    return h == domain or h.endswith("." + domain)


def _is_local(url: str) -> bool:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host in ("localhost",) or host.endswith((".localhost", ".local", ".lan", ".internal")):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_loopback or ip.is_private or ip.is_link_local
    except ValueError:
        return False


def _slug(name: str, base: str, taken: set) -> str:
    raw = re.sub(r"[^a-z0-9]+", "-", (name or _host(base).split(":")[0]).lower()).strip("-")[:32] or "provider"
    s, n = raw, 2
    while "custom-" + s in taken:
        s, n = f"{raw}-{n}", n + 1
    return s


def listing() -> list[dict]:
    """For the API and the CLI: every saved provider, with whether a key is stored (never the key)."""
    out = []
    for r in records():
        name = secrets.custom_name(r["id"][len("custom-"):])
        k, _ = secrets.value(name) if r.get("has_key") else (None, "")
        out.append({"id": r["id"], "name": r.get("name") or _host(r["base"]), "base": r["base"], "input": r.get("input"),
                    "wire": r["wire"], "format": FORMATS.get(r.get("format") or r["wire"]), "local": bool(r.get("local")),
                    "key_set": bool(k), "added": r.get("added"), "models": r.get("count"), "tools": r.get("tools"),
                    "probed": r.get("probed") or {}})
    return out


def save(name: str, url: str, key: str | None = None, pid: str | None = None, keep_key: bool = True,
         found: dict | None = None) -> dict:
    """Detect (unless `found` is a detect() result for the same URL and key) and save. Editing (`pid` given): an empty
    key keeps the stored one when keep_key, so a key never has to be pasted again to rename a provider."""
    rows = records()
    old = next((r for r in rows if r["id"] == pid), None) if pid else None
    if pid and not old:
        raise ProviderSetupError(f"No provider “{pid}”.", "form providers list shows the ones saved.")
    key = (key or "").strip() or None
    sname = secrets.custom_name((pid or "x-x")[len("custom-"):]) if pid else None
    if not key and old and keep_key and old.get("has_key"):
        key = secrets.value(sname)[0]
    got = found if found and found.get("ok") else (_recent(url, key) or detect(url, key))
    if not got.get("ok"):
        raise ProviderSetupError(got["message"], got.get("hint", ""))
    if not pid:
        pid = "custom-" + _slug(name, got["base"], {r["id"] for r in rows})
        sname = secrets.custom_name(pid[len("custom-"):])
    rec = {"id": pid, "name": (name or "").strip()[:60] or got.get("name") or _host(got["base"]), "base": got["base"],
           "input": url.strip(), "wire": got["wire"], "format": got["format_id"], "local": got["local"],
           "has_key": bool(key), "added": (old or {}).get("added") or time.time(), "count": got["count"],
           "tools": got["tools"], "probed": dict((old or {}).get("probed") or {} if old and old.get("base") == got["base"] else {},
                                                 **{m: dict(v) for m, v in (got.get("probed") or {}).items()})}
    if key:
        secrets.set_value(sname, key)
    elif old and old.get("has_key"):
        secrets.clear(sname)
    rows = [r for r in rows if r["id"] != pid] + [rec]
    _write(rows)
    prov.forget(pid)
    return {"provider": next(x for x in listing() if x["id"] == pid), "detected": got}


def remove(pid: str) -> dict:
    rows = records()
    if not any(r["id"] == pid for r in rows):
        raise ProviderSetupError(f"No provider “{pid}”.", "form providers list shows the ones saved.")
    _write([r for r in rows if r["id"] != pid])
    try:
        secrets.clear(secrets.custom_name(pid[len("custom-"):]))
    except secrets.SecretError:
        pass
    prov.forget(pid)
    return {"removed": pid, "providers": listing()}


def stored_key(pid: str) -> str | None:
    r = next((r for r in records() if r["id"] == pid), None)
    if not r or not r.get("has_key"):
        return None
    return secrets.value(secrets.custom_name(pid[len("custom-"):]))[0]


# ---- detection -------------------------------------------------------------------------------------------------------

def normalize(url: str) -> str:
    u = (url or "").strip().rstrip("/")
    if not u:
        raise ProviderSetupError("Enter the server's address.", "For example https://api.example.com/v1 or http://localhost:8000.")
    if not re.match(r"^[a-z][a-z0-9+.-]*://", u, re.I):
        host = u.split("/", 1)[0].split(":")[0]
        u = ("http://" if _is_local("http://" + host) else "https://") + u
    pu = urllib.parse.urlparse(u)
    if pu.scheme not in ("http", "https") or not pu.netloc:
        raise ProviderSetupError(f"“{url}” is not a web address.", "Use http:// or https:// followed by the server's address.")
    if pu.query or pu.fragment:
        u = urllib.parse.urlunparse(pu._replace(query="", fragment=""))
    for tail in ("/chat/completions", "/completions", "/messages", "/models", "/api/tags"):
        if u.lower().endswith(tail):
            u = u[: -len(tail)]
            break
    return u.rstrip("/")


def candidates(u: str) -> list[str]:
    out = [u]
    if re.search(r"/v\d+(beta\d*)?$", u):
        out.append(re.sub(r"/v\d+(beta\d*)?$", "", u))
    else:
        out += [u + "/v1", u + "/api/v1", u + "/openai/v1", u + "/api"]
    return list(dict.fromkeys(x for x in out if x.startswith(("http://", "https://"))))


def _headers(key: str | None, wire: str | None = None) -> dict:
    h = {"accept": "application/json", "content-type": "application/json", "user-agent": "FormStudio"}
    if wire == "anthropic":
        # only when talking Anthropic: a gateway that sees this header answers in Anthropic's format and lists less
        h["anthropic-version"] = prov.ANTHROPIC_VERSION
    if key:
        # the key goes only to the server the person typed; which header it reads is what detection finds out
        if wire in (None, "openai"):
            h["authorization"] = "Bearer " + key
        if wire in (None, "anthropic"):
            h["x-api-key"] = key
        if wire is None:
            h["x-goog-api-key"] = key
    return h


def _request(url: str, key: str | None, body: dict | None = None, wire: str | None = None, timeout: float = 6.0):
    """(status, parsed JSON or None, error kind or None). Never raises for HTTP or network failures."""
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers=_headers(key, wire), method="POST" if body is not None else "GET")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if _is_local(url) else urllib.request.build_opener()
    try:
        with opener.open(req, timeout=timeout) as r:
            raw = r.read(8_000_000)
            try:
                return r.status, json.loads(raw.decode("utf-8", "replace") or "null"), None
            except ValueError:
                return r.status, None, "not_json"
    except urllib.error.HTTPError as e:
        try:
            raw = e.read(200_000)
            d = json.loads(raw.decode("utf-8", "replace") or "null")
        except (OSError, ValueError):
            d = None
        return e.code, d, None
    except (urllib.error.URLError, OSError, ValueError) as e:
        r = re.sub(r"^\[Errno -?\d+\]\s*", "", str(getattr(e, "reason", e)))
        return None, None, "timeout" if "timed out" in r else "connect:" + r[:160].lower()


def _shape(d) -> str | None:
    """Which wire format a models answer is in, from its shape alone."""
    if isinstance(d, dict) and isinstance(d.get("data"), list):
        items = [m for m in d["data"] if isinstance(m, dict)]
        if items and all(m.get("type") == "model" for m in items) and ("has_more" in d or "first_id" in d or
                                                                      any("display_name" in m for m in items)):
            return "anthropic"
        if not items and ("has_more" in d or "first_id" in d) and d.get("object") != "list":
            return "anthropic"
        if all("id" in m for m in items):
            return "openai"
    if isinstance(d, dict) and isinstance(d.get("models"), list):
        items = [m for m in d["models"] if isinstance(m, dict)]
        if items and any(str(m.get("name", "")).startswith("models/") for m in items):
            return "gemini"
        if items and all("name" in m and ("digest" in m or "model" in m) for m in items):
            return "ollama"
    return None


def _err_text(d) -> str:
    if isinstance(d, dict):
        e = d.get("error", d)
        if isinstance(e, dict):
            return str(e.get("message") or e.get("detail") or "")[:300]
        if isinstance(e, str):
            return e[:300]
        if d.get("message"):
            return str(d["message"])[:300]
    return ""


def detect(url: str, key: str | None = None, timeout: float = 6.0) -> dict:
    """What a server is, from its own answers. Returns {"ok": True, wire, format, format_id, base, local, count,
    models, tools, images, message, warnings} or {"ok": False, error, message, hint, tried}. Never includes the key."""
    try:
        u = normalize(url)
    except ProviderSetupError as e:
        return {"ok": False, "error": "bad_url", "message": str(e), "hint": e.hint, "tried": []}
    key = (key or "").strip() or None
    tried, auth, last_err = [], None, None
    found = None
    for c in candidates(u):
        tried.append(c + "/models")
        status, d, err = _request(c + "/models", key, timeout=timeout)
        if status == 400 and "anthropic-version" in json.dumps(d or {}).lower():
            status, d, err = _request(c + "/models", key, wire="anthropic", timeout=timeout)   # Anthropic asks for it
        if err and err.startswith("connect:") or err == "timeout":
            last_err = err
            if len(tried) == 1:
                break                         # nothing answers at that address at all; other paths will not either
            continue
        if status in (401, 403):
            auth = (status, _err_text(d))
            break
        if status == 200 and err is None:
            kind = _shape(d)
            if kind == "gemini":
                tried.append(c + "/openai/models")
                s2, d2, e2 = _request(c + "/openai/models", key, timeout=timeout)
                if s2 == 200 and _shape(d2) == "openai":
                    found = ("openai", c + "/openai", d2, "gemini")
                    break
                return {"ok": False, "error": "format", "tried": tried,
                        "message": "This is Gemini's own API. Form Studio talks to Gemini through its OpenAI-compatible endpoint, which did not answer here.",
                        "hint": "Use https://generativelanguage.googleapis.com/v1beta/openai, or add the key under Gemini API."}
            if kind == "openai":
                found = (kind, c, d, kind)
                break
            if kind == "anthropic" and not found:
                # gateways (OpenRouter and others) answer Anthropic-style on one path and OpenAI-style on another:
                # the OpenAI one lists every model and calls tools the same way for all of them, so keep looking for
                # it and use the Anthropic answer only when nothing else answers (Anthropic itself, or a proxy of it)
                found = (kind, c, d, kind)
                if _host_is(c, "anthropic.com"):
                    break
    if not found and not auth and not (last_err and len(tried) == 1):
        root = re.sub(r"/(v\d+|api(/v\d+)?|openai(/v\d+)?)$", "", u)          # Ollama's own list, then its /v1
        tried.append(root + "/api/tags")
        status, d, err = _request(root + "/api/tags", key, timeout=timeout)
        if status == 200 and _shape(d) == "ollama":
            s2, d2, _ = _request(root + "/v1/models", key, timeout=timeout)
            if s2 == 200 and _shape(d2) == "openai":
                found = ("openai", root + "/v1", d2, "openai")
    if auth:
        return {"ok": False, "error": "auth", "tried": tried,
                "message": f"The server refused {'the key' if key else 'to answer without a key'} ({auth[0]}).",
                "hint": ("Check the key: copy it again from the provider's dashboard." if key else "This server needs an API key.")
                        + (f" It said: {auth[1]}" if auth[1] else "")}
    if not found:
        if last_err and (len(tried) == 1 or last_err == "timeout"):
            why = "it did not answer in time" if last_err == "timeout" else last_err.split(":", 1)[1]
            return {"ok": False, "error": "connect", "tried": tried,
                    "message": f"Could not connect to {_host(u)} ({why}).",
                    "hint": "Check the address and that the server is running." + (" On this computer, start it first." if _is_local(u) else "")}
        return {"ok": False, "error": "not_found", "tried": tried,
                "message": f"No models list was found at {u}.",
                "hint": "Form Studio looked for an OpenAI-, Anthropic- or Gemini-style models endpoint at: "
                        + ", ".join(t.replace(u, "…") or "/" for t in tried) + ". Use the base URL from the provider's documentation."}
    wire, base, d, fmt = found
    p = prov.Provider("custom-probe", _host(base), wire, base, skip=prov._NOT_CHAT, custom=True)
    models = prov._parse_models(p, d)
    warnings = []
    if not models:
        return {"ok": False, "error": "no_models", "tried": tried,
                "message": f"{_host(base)} answers as {FORMATS[fmt]} but lists no chat models.",
                "hint": "Load or enable a model on the server, then try again."}
    _ollama_caps(base, key, models, timeout)
    check = chat_check(base, wire, key, models, local=_is_local(base))
    if not check["ok"]:
        live = _live_remedy(check["message"])          # Form Studio Live: a published explanation, when one fits
        if live:
            check["remedy"] = live
        warnings.append(check["message"] + (" " + check["hint"] if check.get("hint") else "")
                        + (f" {live['message']} {live['hint']}" if live else ""))
    elif check.get("tools_tested") and check.get("tools") is not None:
        for m in models:
            if m["id"] == check["model"]:
                m["tools"] = check["tools"]
    yes = sum(1 for m in models if m.get("tools") is True)
    no = sum(1 for m in models if m.get("tools") is False)
    unknown = len(models) - yes - no
    tools = "yes" if yes and not no and not unknown else "no" if no and not yes and not unknown else "some" if yes else "unknown"
    t_text = {"yes": "tools supported", "some": f"tools supported by {yes} of {len(models)}",
              "no": "no model supports tool calls", "unknown": "tool support not listed (test a model)"}[tools]
    if tools == "no":
        warnings.append("Form Studio's agent works by calling tools, and this server says none of its models can. "
                        "Pick another server or model.")
    imgs = sum(1 for m in models if m.get("images") is True)
    tested = check["ok"] and check.get("tools_tested")
    said = ("" if not check["ok"] else f", {check['model']} replied"
            + ("" if not tested else " and called a tool" if check["tools"] else
               ", but refused tools" if check["tools"] is False else ", without calling the test tool"))
    probed = {check["model"]: {"tools": check["tools"]}} if tested and check.get("tools") is not None else {}
    out = {"ok": True, "wire": wire, "format": FORMATS[fmt], "format_id": fmt, "base": base, "local": _is_local(base),
            "name": _host(base), "count": len(models), "tools": tools, "images": imgs, "tried": tried,
            "models": [{k: m.get(k) for k in ("id", "label", "tools", "images", "free", "vendor", "context")} for m in models],
            "message": f"Connected: {FORMATS[fmt]}, {len(models)} model{'s' if len(models) != 1 else ''}, {t_text}{said}",
            "warnings": warnings, "check": check, "probed": probed}
    _remember(u, key, out)
    return out


CHECK_TEXT = "Reply OK"
PING_TEXT = "Call the ping tool now."                       # Test on one model (probe)
CHECK_PING_TEXT = "This is a connection check: call the ping tool."   # the check when a provider is added
CHECK_TIMEOUT = 30.0                 # seconds for one test message to a provider on the internet
CHECK_TIMEOUT_LOCAL = 90.0           # a server on this computer or network may load the model on the first message
_PING_TOOL_OPENAI = {"type": "function", "function": {"name": "ping", "description": "Answers pong. Call it when asked to ping.",
                                                      "parameters": {"type": "object", "properties": {}}}}
_PING_TOOL_ANTHROPIC = {"name": "ping", "description": "Answers pong. Call it when asked to ping.",
                        "input_schema": {"type": "object", "properties": {}}}


def chat_body(wire: str, model: str, text: str, tools: bool = False, content=None, max_tokens: int = 16) -> dict:
    """The smallest complete chat request a server of this wire format accepts: a model, one user message and a cap
    on the reply (never an empty body). tools=True adds the ping tool and asks for a tool call."""
    body = {"model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": content or text}]}
    if wire == "anthropic":
        if tools:
            body.update(tools=[_PING_TOOL_ANTHROPIC], tool_choice={"type": "any"})
    else:
        body["stream"] = False
        if tools:
            body["tools"] = [_PING_TOOL_OPENAI]
    return body


def _reply(wire: str, d) -> tuple[str, bool]:
    """(text, called a tool) from a non-streamed answer of either wire format."""
    if not isinstance(d, dict):
        return "", False
    if wire == "anthropic":
        blocks = [b for b in d.get("content") or [] if isinstance(b, dict)]
        return (" ".join(str(b.get("text") or "") for b in blocks if b.get("type") == "text").strip(),
                any(b.get("type") == "tool_use" for b in blocks))
    msg = ((d.get("choices") or [{}])[0] or {}).get("message") or {}
    text = msg.get("content") if isinstance(msg.get("content"), str) else ""
    return (text or str(msg.get("reasoning_content") or "")).strip(), bool(msg.get("tool_calls"))


def _pick_model(models: list[dict]) -> str:
    """The model the check talks to: one listed as calling tools, else one not listed as unable to, else the first."""
    for want in (True, None):
        for m in models:
            if m.get("tools") is want:
                return m["id"]
    return models[0]["id"]


def chat_check(base: str, wire: str, key: str | None, models: list[dict], local: bool = False,
               timeout: float | None = None) -> dict:
    """One real test message ("Reply OK") to one model, then, when that model's tool support is not known from the
    server's list, one "ping" tool request. Returns {"ok", "model", "reply", "tools": True|False|None, "message",
    "hint", "status"}; every outcome ends within the time limit and says what happened in the server's own words."""
    timeout = timeout or (CHECK_TIMEOUT_LOCAL if local else CHECK_TIMEOUT)
    model = _pick_model(models)
    url = base + ("/messages" if wire == "anthropic" else "/chat/completions")
    host = _host(base)
    out = {"ok": False, "model": model, "reply": "", "tools": next((m.get("tools") for m in models if m["id"] == model), None),
           "url": url, "status": None, "hint": "", "tools_tested": False}
    status, d, err = _request(url, key, body=chat_body(wire, model, CHECK_TEXT), wire=wire, timeout=timeout)
    out["status"] = status
    if err == "timeout":
        return dict(out, message=f"A test message to {model} got no reply within {int(timeout)} seconds.",
                    hint=("The server may still be loading the model: wait until it is loaded, then press Test again."
                          if local else "Check that the server is up and that this model is available to your key."))
    if err and err != "not_json":
        return dict(out, message=f"A test message to {model} did not reach {host} ({err.split(':', 1)[-1]}).",
                    hint="Check the address and that the server is running.")
    if status != 200 or err:
        said = _err_text(d)
        hint = ""
        if status in (401, 403):
            hint = "The models list answered, but the server refused the message: the key may lack chat access."
        elif status in (404, 405):
            hint = f"{url} is not a chat endpoint on this server. Use the base URL from the server's documentation."
        elif status and re.search(r"model", said, re.I):
            hint = "Load or enable that model on the server, then press Test again."
        return dict(out, message=f"A test message to {model} failed ({status or 'not JSON'})"
                                 + (f": {said}" if said else "."), hint=hint, said=said)
    text, _ = _reply(wire, d)
    out.update(ok=True, reply=text[:200], message=f"{model} replied" + (f": {text[:80]}" if text else "."))
    if out["tools"] is None:
        s2, d2, e2 = _request(url, key, body=chat_body(wire, model, CHECK_PING_TEXT, tools=True, max_tokens=48), wire=wire,
                              timeout=timeout)
        said = _err_text(d2)
        out["tools_tested"] = True
        if s2 == 200 and not e2:
            called = _reply(wire, d2)[1]
            out["tools"] = True if called else None
        elif s2 in (400, 422, 500) and re.search(r"tool|function", said, re.I):
            out["tools"] = False
            out["tools_said"] = said
    return out


def _live_remedy(text: str) -> dict | None:
    try:
        from ..live import remedy
        got = remedy.find("provider", text)
        return remedy.public(got) if got else None
    except Exception:                                    # noqa: BLE001 (a check never fails on Live)
        return None


_DETECTED: dict = {}                 # (address, key) → (time, detect() result): save() right after a check reuses it


def _remember(u: str, key: str | None, got: dict) -> None:
    import hashlib
    with _LOCK:
        _DETECTED.clear()
        _DETECTED[(u, hashlib.sha256((key or "").encode()).hexdigest())] = (time.time(), got)


def _recent(url: str, key: str | None, within: float = 120.0) -> dict | None:
    import hashlib
    try:
        u = normalize(url)
    except ProviderSetupError:
        return None
    with _LOCK:
        hit = _DETECTED.get((u, hashlib.sha256((key or "").encode()).hexdigest()))
    return hit[1] if hit and time.time() - hit[0] < within else None


def _ollama_caps(base: str, key: str | None, models: list[dict], timeout: float) -> None:
    """Ollama names each model's capabilities ("tools", "vision") in /api/show; ask for a few, never many."""
    root = re.sub(r"/v1$", "", base)
    if not _is_local(base) or len(models) > 30:
        return
    s, d, _ = _request(root + "/api/tags", key, timeout=2)
    if s != 200 or _shape(d) != "ollama":
        return
    for m in models:
        s, d, _ = _request(root + "/api/show", key, body={"model": m["id"]}, timeout=3)
        caps = d.get("capabilities") if s == 200 and isinstance(d, dict) else None
        if isinstance(caps, list):
            m["tools"], m["images"] = "tools" in caps, "vision" in caps


def explain_failure(p: prov.Provider, e: prov.ProviderError) -> str:
    if e.status in (401, 403):
        return f"{p.label} refused the key ({e.status}). Edit it in Settings › Agents › Your providers."
    if e.status == 404:
        return f"{p.label} no longer lists models at {p.base}. Edit its address in Settings › Agents."
    return f"{p.label} did not answer: {e}"


# ---- testing one model (only when the person asks) -------------------------------------------------------------------

def probe(pid: str, model: str, what: str = "tools") -> dict:
    """One small request to see whether `model` calls a tool (what="tools") or takes an image (what="images").
    Saves the answer with the provider, so the picker shows it. Costs a few tokens; only run on the person's click."""
    p = next((x for x in providers() if x.id == pid), None)
    if not p:
        raise ProviderSetupError(f"No provider “{pid}”.", "form providers list shows the ones saved.")
    if what not in ("tools", "images"):
        raise ProviderSetupError("Test either tools or images.")
    key = stored_key(pid)
    msg = PING_TEXT if what == "tools" else "What colour is this one-pixel image? Answer in one word."
    if what == "images":
        content = ([{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": _PIXEL}},
                    {"type": "text", "text": msg}] if p.wire == "anthropic" else
                   [{"type": "text", "text": msg}, {"type": "image_url", "image_url": {"url": "data:image/png;base64," + _PIXEL}}])
    else:
        content = None
    body = chat_body(p.wire, model, msg, tools=what == "tools", content=content, max_tokens=48)
    url = p.base + ("/messages" if p.wire == "anthropic" else "/chat/completions")
    limit = CHECK_TIMEOUT_LOCAL if p.local or _is_local(p.base) else 60.0
    status, d, err = _request(url, key, body=body, wire=p.wire, timeout=limit)
    text = _err_text(d)
    result: bool | None
    if err == "timeout":
        return {"ok": False, "model": model, "what": what, "result": None,
                "message": f"{p.label} did not answer within {int(limit)} seconds. A server that is loading the model "
                           "can take that long the first time: wait until it is loaded, then press Test again."}
    if err and err != "not_json":
        return {"ok": False, "model": model, "what": what, "message": f"{p.label} did not answer ({err.split(':', 1)[-1]}).", "result": None}
    if status in (401, 403):
        return {"ok": False, "model": model, "what": what, "message": f"{p.label} refused the key ({status}).", "result": None}
    if status == 404 and re.search(r"model", text, re.I):
        return {"ok": False, "model": model, "what": what, "message": f"{p.label} does not know the model “{model}”.", "result": None}
    if status != 200:
        refused = status in (400, 422, 500) and re.search(r"tool|function" if what == "tools" else r"image|vision|multimodal|content", text, re.I)
        result = False if refused else None
        message = (("This model does not take tool calls" if what == "tools" else "This model does not take images")
                   + (f": {text}" if text else ".")) if refused else f"{p.label} answered {status}: {text or 'no details'}"
    elif what == "tools":
        called = _reply(p.wire, d)[1]
        result = True if called else None
        message = "Tool calls work with this model." if called else \
            "The model answered without calling the tool. It may still work; a model that calls tools reliably is better."
    else:
        result, message = True, "This model takes images."
    if result is not None:
        rows = records()
        for r in rows:
            if r["id"] == pid:
                r.setdefault("probed", {}).setdefault(model, {})[what] = result
        _write(rows)
        prov.forget(pid)
    return {"ok": result is not False, "model": model, "what": what, "result": result, "message": message}


# ---- form providers ... ----------------------------------------------------------------------------------------------

USAGE = """form providers list
form providers add URL [--name NAME] [--no-key]     the key is read from stdin or a hidden prompt, never an argument
form providers edit ID [--url URL] [--name NAME] [--key | --no-key]
form providers test ID [--model MODEL [--tools | --images]]
form providers remove ID"""


def main(argv=None) -> int:
    import argparse
    import getpass

    def out(o):
        print(json.dumps(o, indent=1, ensure_ascii=False))

    def read_key(label: str) -> str:
        # never from the command line: it would end up in the shell history and the process list
        if not sys.stdin.isatty():
            return sys.stdin.readline().strip()
        return getpass.getpass(f"API key for {label} (Enter for none): ").strip()

    argv = list(argv or [])
    ap = argparse.ArgumentParser(prog="form providers", usage=USAGE, add_help=True)
    ap.add_argument("cmd", nargs="?", default="list", choices=["list", "add", "edit", "test", "remove"])
    ap.add_argument("target", nargs="?")
    ap.add_argument("--name", default=None)
    ap.add_argument("--url", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--no-key", action="store_true")
    ap.add_argument("--key", action="store_true", help="edit: ask for a new key")
    ap.add_argument("--tools", action="store_true")
    ap.add_argument("--images", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "list":
            out({"providers": listing(), "file": str(path())})
            return 0
        if a.cmd == "add":
            if not a.target:
                raise ProviderSetupError("Give the server's address.", USAGE)
            key = None if a.no_key else read_key(a.name or a.target)
            got = detect(a.target, key)
            if not got["ok"]:
                out({"error": {"message": got["message"], "hint": got.get("hint", "")}, "tried": got.get("tried")})
                return 2
            done = save(a.name or "", a.target, key, found=got)
            out({k: v for k, v in done.items()})
            return 0
        if a.cmd == "edit":
            r = next((x for x in records() if x["id"] == a.target), None)
            if not r:
                raise ProviderSetupError(f"No provider “{a.target}”.", "form providers list shows the ones saved.")
            key = read_key(r.get("name") or a.target) if a.key else None
            out(save(a.name if a.name is not None else r.get("name", ""), a.url or r.get("input") or r["base"], key,
                     pid=a.target, keep_key=not a.no_key))
            return 0
        if a.cmd == "remove":
            out(remove(a.target or ""))
            return 0
        if a.cmd == "test":
            r = next((x for x in records() if x["id"] == a.target), None)
            if not r:
                raise ProviderSetupError(f"No provider “{a.target}”.", "form providers list shows the ones saved.")
            if a.model:
                out(probe(a.target, a.model, "images" if a.images else "tools"))
                return 0
            got = detect(r["base"], stored_key(a.target))
            if len(got.get("models") or []) > 50:
                got.pop("models")                # the count says it; a long list is for the app's menu
            out(got)
            return 0 if got["ok"] else 2
    except (ProviderSetupError, secrets.SecretError) as e:
        print(json.dumps({"error": {"message": str(e), "hint": getattr(e, "hint", "")}}, ensure_ascii=False), file=sys.stderr)
        return 2
    return 0
