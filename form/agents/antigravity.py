"""Antigravity CLI (`agy`), Google's agent for individual Google accounts (AI Pro and Ultra plans; Gemini CLI no longer
serves those since 2026-06-18), headless:

    agy --input-format stream-json --output-format stream-json --settings <file> [--model m] [--effort e]
        [--conversation <id>]

The prompt goes on stdin as one NDJSON user event, {"event": "user", "message": {"content": "..."}}; chat closes
stdin after it, which ends the session once that turn is done. Nothing long is on the command line, and -p is not
used (in stream-json input mode its text is ignored). Output is NDJSON keyed by "event", each payload under a key of
the same name:

    {"event": "init", "conversation_id": "...", "init": {"cwd", "tools", "permission_mode", "model"?}}
    {"event": "step_update", "step_update": {"conversation_id", "step_index", "state": "ACTIVE" | "DONE",
                                             "step_type": "user_input" | "agent_response" | "tool" | ...,
                                             "tool_name", "text_delta", "usage", "tool_info": {"name",
                                             "parameters", "output", "error": {"type", "message"}}}}
    {"event": "result", "result": {"conversation_id", "status": "SUCCESS" | "ERROR" | ..., "response", "error",
                                   "duration_seconds", "num_turns", "usage", "finished_reason"}}

Checked against agy 1.5.23 on macOS (`agy --help`, `agy models`, and live runs up to the account's own error: the
init, step_update and result events above, the workspace MCP server starting, --settings taking effect, the model and
effort errors) and the headless, MCP, settings and permissions documentation at antigravity.google/docs. Not yet
verified with a full reply: the shapes of agent_response and tool steps follow the documentation.

Form Studio's MCP server goes into `.agents/mcp_config.json` in the conversation's own folder (agy's workspace MCP
config; the user's ~/.gemini/config/mcp_config.json, shared with the Antigravity IDE, is never written). Permissions
come with `--settings` (a file in the run's scratch folder, applied to this session only and never saved): Form
Studio's tools are allowed, shell commands and file writes are denied, web reads follow chat's web switch, and every
other tool still needs an approval nobody can give in a headless run, so agy declines it.

Sign-in: agy keeps its credentials in the system keychain. Form Studio never reads them (Google's FAQ allows running
the unmodified CLI headless from another program, not handling its tokens); signin() reads only agy's onboarding
state file and its settings.

A known agy bug (google-antigravity/antigravity-cli#318, closed as obsolete but reported again on 1.2.x and 1.4.x)
leaves a headless run waiting forever after the reply is done. The parser says how long the stream may stay silent
(silence_limit); chat stops a run that goes quiet longer and says so.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from ..isolation import host_home

from .base import LIVE_TEXT_MAX, Adapter, Parser, Run, opening, read_json, short, tool_name
from .models import pretty

EFFORTS = ("low", "medium", "high", "xhigh", "max")          # `agy --help`: --effort (low|medium|high|xhigh|max)
# what every model family offered without an explicit --model accepts (`agy models` on 1.5.23: Carbon, Neon, Hydrogen,
# Argon and the Flash models all have low, medium and high): the effort a run on Default may ask for
DEFAULT_EFFORTS = ("low", "medium", "high")
# how long the stream may stay silent while no tool is running before chat stops the run (agy#318). A tool may run as
# long as it needs (ask_user waits for a person), so the limit is off while one is active. Chat sets it from
# [chat] quiet_limit_s and lets a run that already thought long go on longer (form/chat.py quiet_allowance); it was
# 300 s, which stopped a long prompt the model was still thinking about. FORM_AGY_STALL_S overrides.
STALL_S = 1200.0
_SUFFIX = re.compile(r"^(?P<family>.+)-(?P<effort>" + "|".join(EFFORTS) + r")$")
_LISTS: dict = {}


def home() -> Path:
    """agy's own folder (settings, caches, logs): ~/.gemini/antigravity-cli."""
    return host_home() / ".gemini" / "antigravity-cli"


def parse_models(text: str) -> list[dict]:
    """`agy models` output ("Fetching available models..." then "<id>\\t<label>" lines) as one row per model family:
    gemini-4-neon-low, -medium, -high and -xhigh become {"id": "gemini-4-neon", "efforts": [...]}, because agy takes the
    family with --effort (and refuses a suffixed id with an --effort that differs). Ids without an effort suffix
    (gemini-pro-orchestrator) stay as they are, with no efforts."""
    rows: dict[str, dict] = {}
    for line in (text or "").splitlines():
        if "\t" not in line:
            continue
        mid, label = (x.strip() for x in line.split("\t", 1))
        if not mid or " " in mid:
            continue
        m = _SUFFIX.match(mid)
        if m:
            fam = m.group("family")
            row = rows.setdefault(fam, {"id": fam, "label": re.sub(r"\s*\([^)]*\)\s*$", "", label) or pretty(fam),
                                        "efforts": []})
            if m.group("effort") not in row["efforts"]:
                row["efforts"].append(m.group("effort"))
        else:
            rows.setdefault(mid, {"id": mid, "label": label or pretty(mid), "efforts": []})
    for row in rows.values():
        row["efforts"].sort(key=EFFORTS.index)
        row["note"] = (f"Efforts: {', '.join(row['efforts'])}" if row["efforts"] else "No effort setting") + \
            " (from `agy models`)"
    return list(rows.values())


def fit_effort(effort: str, offered) -> str:
    """The effort to pass: the one asked for when the model offers it, else the highest it offers below it (auto
    effort may ask for xhigh on a model that stops at high), else none."""
    if not effort or effort not in EFFORTS or not offered:
        return ""
    if effort in offered:
        return effort
    lower = [e for e in offered if EFFORTS.index(e) < EFFORTS.index(effort)]
    return lower[-1] if lower else ""


def mcp_parts(params) -> tuple[str, str, object]:
    """(server, tool, arguments) of a generic MCP call step (agy's call_mcp_tool); the key names vary, so several are
    read. ("", "", params) when it is not one."""
    if not isinstance(params, dict):
        return "", "", params
    server = params.get("server_name") or params.get("serverName") or params.get("server") or ""
    tool = params.get("tool_name") or params.get("toolName") or params.get("tool") or params.get("name") or ""
    args = next((params[k] for k in ("arguments", "args", "input", "tool_input", "params") if k in params), None)
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            pass
    return str(server), str(tool), args if args is not None else {k: v for k, v in params.items()
                                                                  if k not in ("server_name", "serverName", "server",
                                                                               "tool_name", "toolName", "tool", "name")}


def form_tool(name: str) -> str:
    """A tool name without the server prefix agy may add ("form/render", "mcp_form_render")."""
    for p in ("form/", "mcp_form_", "form_"):
        if name.startswith(p):
            return name[len(p):]
    return tool_name(name)


def _text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, list):                      # MCP content blocks
        parts = [x.get("text", "") for x in v if isinstance(x, dict) and x.get("type") == "text"]
        if parts:
            return " ".join(parts)
    if isinstance(v, dict) and isinstance(v.get("content"), list):
        return _text(v["content"])
    return json.dumps(v, ensure_ascii=False, default=str)


class AntigravityParser(Parser):
    def __init__(self, stall_s: float | None = None):
        self.session: str | None = None
        self.model: str | None = None
        self.texts: dict = {}                    # step_index -> the reply text of that step so far
        self.said = False                        # some text was emitted
        self.tools: dict = {}                    # step_index -> call id of a tool step that started
        self.active_tools: set = set()
        self.turns = 0
        self.ended = False
        self.thought = 0                         # characters of thinking steps so far (shown as "Thinking… n kB")
        env = os.environ.get("FORM_AGY_STALL_S", "").strip()
        try:
            self.stall_s = float(env) if env else (STALL_S if stall_s is None else stall_s)
        except ValueError:
            self.stall_s = STALL_S

    # -- how long silence is normal -------------------------------------------
    def silence_limit(self) -> float | None:
        """Seconds the stream may stay silent now: none while a tool runs or after the result, else stall_s."""
        if self.ended or self.active_tools or self.stall_s <= 0:
            return None
        return self.stall_s

    # -- helpers ---------------------------------------------------------------
    def _flush(self, idx) -> list[dict]:
        txt = self.texts.pop(idx, "")
        if not txt.strip():
            return []
        self.said = True
        return [{"t": "text", "text": txt}, {"t": "live", "live": None}]

    def _flush_all(self) -> list[dict]:
        out = []
        for idx in list(self.texts):
            out += self._flush(idx)
        return out

    def _tool(self, idx, st: dict) -> list[dict]:
        info = st.get("tool_info") if isinstance(st.get("tool_info"), dict) else {}
        name = str(info.get("name") or st.get("tool_name") or "tool")
        params = info.get("parameters")
        if isinstance(params, str):
            try:
                params = json.loads(params)
            except ValueError:
                pass
        server, tool, args = ("", "", params)
        if name == "call_mcp_tool" or name.startswith("mcp"):
            server, tool, args = mcp_parts(params)
        if tool:
            name = form_tool(tool) if server in ("", "form") else f"{server}.{tool}"
        else:
            name = form_tool(name)
        cid = f"agy-{self.session or ''}-{idx}"
        self.tools[idx] = (cid, name)
        self.turns += 1
        return [{"t": "tool", "id": cid, "name": name, "input": short(args), "args": args if isinstance(args, dict) else None},
                {"t": "live", "live": {"kind": "tool", "name": name, "chars": 0, "text": ""}}]

    def _tool_done(self, idx, st: dict) -> list[dict]:
        out = [] if idx in self.tools else self._tool(idx, st)
        cid, name = self.tools.pop(idx)
        self.active_tools.discard(idx)
        info = st.get("tool_info") if isinstance(st.get("tool_info"), dict) else {}
        err = info.get("error")
        txt = _text(info.get("output"))
        if err:
            txt = (err.get("message") or err.get("type") or str(err)) if isinstance(err, dict) else str(err)
        out.append({"t": "result", "id": cid, "name": name, "ok": not err, "image": False, "text": txt[:300], "full": txt})
        out.append({"t": "live", "live": None})
        return out

    # -- events ----------------------------------------------------------------
    def feed(self, line: str) -> list[dict]:
        try:
            e = json.loads(line)
        except ValueError:
            return []
        if not isinstance(e, dict):
            return []
        kind = e.get("event")
        body = e.get(kind) if isinstance(e.get(kind), dict) else {}
        sid = e.get("conversation_id") or body.get("conversation_id")
        if sid:
            self.session = sid
        if kind == "init":
            self.model = body.get("model") or self.model
            return [{"t": "start", "model": self.model, "session": self.session}]
        if kind == "step_update":
            return self._step(body)
        if kind == "result":
            return self._result(body)
        return []

    def _step(self, st: dict) -> list[dict]:
        idx, state, stype = st.get("step_index"), str(st.get("state") or "").upper(), st.get("step_type")
        if stype == "tool" or (st.get("tool_info") and stype not in ("agent_response", "user_input")):
            if state == "DONE":
                return self._tool_done(idx, st)
            if idx in self.tools:
                return []
            self.active_tools.add(idx)
            return self._flush_all() + self._tool(idx, st)
        if stype == "agent_response":
            delta = st.get("text_delta")
            if isinstance(delta, str) and delta:
                self.texts[idx] = (self.texts.get(idx, "") + delta)[-LIVE_TEXT_MAX:]
            if state == "DONE":
                return self._flush(idx)
            if delta:
                txt = self.texts.get(idx, "")
                return [{"t": "live", "live": {"kind": "text", "name": "", "chars": len(txt), "text": txt}}]
        elif stype not in (None, "user_input") and state != "DONE":
            # a step that is neither a reply nor a tool (planning, thinking): shown as thinking, with how much of it
            # came, so a long think is visibly alive (never its words: they are the model's, not the reply)
            delta = st.get("thinking_delta") or st.get("thought_delta") or st.get("text_delta") or ""
            self.thought += len(delta) if isinstance(delta, str) else 0
            return [{"t": "live", "live": {"kind": "thinking", "name": str(stype), "chars": self.thought, "text": ""}}]
        return []

    def _result(self, r: dict) -> list[dict]:
        self.ended = True
        out = self._flush_all()
        response = r.get("response")
        if not self.said and isinstance(response, str) and response.strip():
            out += [{"t": "text", "text": response}, {"t": "live", "live": None}]
            self.said = True
        status = str(r.get("status") or "").upper()
        err = None
        if status and status != "SUCCESS":
            err = r.get("error") or {
                "CANCELED": "Antigravity CLI cancelled the reply.",
                "INTERRUPTED": "Antigravity CLI was interrupted.",
                "WAITING": "Antigravity CLI stopped to wait for an approval nobody can give in a Form Studio run.",
            }.get(status) or f"Antigravity CLI ended with status {status}."
            if isinstance(err, dict):
                err = err.get("message") or json.dumps(err)
        u = r.get("usage") if isinstance(r.get("usage"), dict) else None
        usage = {"input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
                 "cache_read_input_tokens": u.get("cache_read_tokens")} if u else None
        out.append({"t": "end", "cost_usd": None, "turns": self.turns, "session": self.session or None,
                    "error": err, "usage": usage})
        return out

    def finish(self) -> list[dict]:
        """The output ended without a result (the process was stopped): the text said so far."""
        return self._flush_all()


class Antigravity(Adapter):
    id, label, cli = "antigravity", "Antigravity CLI (Google)", "agy"
    win_dirs = (("LOCALAPPDATA", "agy", "bin"),)
    network_host = "cloudcode-pa.googleapis.com"
    install_hint = ("Install Antigravity CLI (agy), Google's agent for your Google account (AI Pro and Ultra plans), "
                    "then press Sign in.")
    verified = ("follows `agy --help` (1.5.23) and the Antigravity headless documentation; live runs checked the "
                "stream up to the account's own error, not yet a full reply")
    images, cost = False, False
    web_tool = True                               # web reads follow run.web (read_url rules)
    sandbox = ("you cannot run shell commands or write files (both are denied for this run): use only Form Studio's "
               "tools, and read the person's attached files in your workspace folder.")

    # -- models ----------------------------------------------------------------
    def _listed(self, exe: str | None) -> list[dict]:
        if not exe:
            return []
        if exe not in _LISTS:
            try:
                r = subprocess.run([exe, "models"], capture_output=True, text=True, timeout=30,
                                   stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace")
                _LISTS[exe] = parse_models(r.stdout or "")
            except (OSError, subprocess.SubprocessError):
                _LISTS[exe] = []
        return _LISTS[exe]

    @staticmethod
    def _configured() -> dict:
        own = read_json(home() / "settings.json").get("model")
        if isinstance(own, str) and own.strip():
            return {"configured": own.strip(), "note": f"From your Antigravity CLI settings: {own.strip()}"}
        return {}

    def models(self, cfg, exe):
        out = [dict({"id": "default", "label": "Default",
                     "note": "Whatever Antigravity CLI is set to use for your account", "efforts": list(DEFAULT_EFFORTS)},
                    **self._configured())]
        for m in self._listed(exe):
            out.append(dict(m))
        return out

    def efforts(self, cfg, exe):
        return list(EFFORTS)

    def model_label(self, model_id):
        """"Gemini 4 Neon" for gemini-4-neon, "Gemini 4 Neon (high)" for gemini-4-neon-high, from `agy models`."""
        if model_id:
            m = _SUFFIX.match(model_id)
            fam = m.group("family") if m else model_id
            for rows in _LISTS.values():
                for row in rows:
                    if row["id"] == fam:
                        return row["label"] + (f" ({m.group('effort')})" if m and row["efforts"] else "")
        return super().model_label(model_id)

    def _efforts_of(self, model: str, exe: str) -> tuple[str, ...]:
        """The efforts --effort may carry for this model: none for an id that already names one (gemini-4-neon-high)."""
        if _SUFFIX.match(model or ""):
            return ()
        if not model or model == "default":
            own = self._configured().get("configured")
            if own:
                if _SUFFIX.match(own):
                    return ()
                model = own
            else:
                return DEFAULT_EFFORTS
        for row in _LISTS.get(exe) or []:
            if row["id"] == model:
                return tuple(row["efforts"])
        return DEFAULT_EFFORTS if model.startswith("gemini-") else ()

    # -- sign-in ---------------------------------------------------------------
    def signin(self, cfg, exe):
        """From agy's own files, without its credentials (they stay in the system keychain, unread): an API key setup,
        else the onboarding state agy writes when a sign-in finished."""
        st = read_json(home() / "settings.json")
        if st.get("modelProvider") == "gemini":
            if os.environ.get("GEMINI_API_KEY"):
                return {"signed_in": True, "how": "Antigravity CLI uses your Gemini API key (GEMINI_API_KEY)."}
            return {"signed_in": False,
                    "how": "Antigravity CLI is set to use a Gemini API key, but GEMINI_API_KEY is not set."}
        ob = read_json(home() / "cache" / "onboarding.json")
        if ob.get("consumerOnboardingComplete") or (ob.get("onboardingComplete") and ob.get("previousAuthMethod") != "gcp"):
            return {"signed_in": True, "how": "Signed in to Antigravity CLI with your Google account."}
        if ob.get("enterpriseOnboardingComplete") or ob.get("previousAuthMethod") == "gcp":
            # agy's cached default project id is not always the project it bills (seen: "default-cli-project" while
            # the runs went to the account's own project), so none is named here
            return {"signed_in": True, "how": "Signed in to Antigravity CLI with a Google Cloud project."}
        return {"signed_in": False,
                "how": "Not signed in. Press Sign in: a terminal window starts Antigravity CLI, where you sign in with "
                       "your Google account."}

    def explain(self, error: str) -> dict | None:
        s = error or ""
        low = s.lower()
        if "not logged into antigravity" in low or "authentication required" in low or "not signed in" in low:
            return {"kind": "signin", "message": "Antigravity CLI is not signed in, so it cannot answer.",
                    "hint": "Press Sign in (here, or in Settings › Agents): a terminal window starts Antigravity "
                            "CLI, where you sign in with your Google account (Google AI Pro or Ultra). Then send the "
                            "message again."}
        if ("has not been used in project" in low or "it is disabled" in low or "service_disabled" in low) and "api" in low:
            link = re.search(r"https://console\.(?:developers|cloud)\.google\.com/\S+", s)
            proj = re.search(r"in project ([\w.:-]+)", s)
            url = link.group(0).rstrip(".,)") if link else ""
            return {"kind": "signin", "link": url,
                    "message": "Antigravity CLI is signed in with a Google Cloud project"
                               + (f" ({proj.group(1)})" if proj else "") + " whose Agent Platform API is not turned on.",
                    "hint": ("Turn the API on for that project" + (f" at {url}" if url else " in the Google Cloud console")
                             + " and wait a few minutes, or sign Antigravity CLI in with your personal Google account "
                               "instead (run `agy`, then /logout, then sign in again).")}
        if "permission_denied" in low or "code 403" in low:
            return {"kind": "signin", "message": "Google refused Antigravity CLI's request for this account (403).",
                    "hint": "Check that the Google account Antigravity CLI signed in with has a plan that includes it "
                            "(Google AI Pro or Ultra), or sign in again: run `agy`, then /logout, then sign in."}
        if "invalid model selection" in low and "effort" in low:
            return {"message": "Antigravity CLI does not offer that effort for this model.",
                    "hint": "Pick another effort or model in the chat's model menu."}
        if "resource_exhausted" in low or "code 429" in low or "quota" in low:
            return {"message": "Antigravity CLI has used up your Google account's quota for now.",
                    "hint": "Run `agy usage` in a terminal to see when it resets, or pick another agent meanwhile."}
        return None

    def resume_failed(self, stderr, events):
        s = (stderr or "").lower()
        return super().resume_failed(stderr, events) or ("conversation" in s and ("not found" in s or "no such" in s))

    # -- one run ---------------------------------------------------------------
    def settings(self, run: Run) -> dict:
        """This session's permissions (agy --settings; never saved to the user's settings)."""
        allow = ["mcp(form/*)"]
        if run.files:
            allow.append("read_file(" + Path(run.cwd).as_posix() + ")")
        deny = ["command(*)", "write_file(*)", "execute_url(*)"]
        if run.web:
            allow.append("read_url(*)")
        else:
            deny.append("read_url(*)")
        return {"toolPermission": "request-review", "agentMode": "", "permissions": {"allow": allow, "deny": deny}}

    def command(self, run: Run, exe: str) -> list[str]:
        conf = Path(run.cwd) / ".agents"
        conf.mkdir(parents=True, exist_ok=True)
        server = dict(run.mcp)
        server["timeoutSeconds"] = int(run.tool_timeout_s)   # ask_user waits for a person
        (conf / "mcp_config.json").write_text(json.dumps({"mcpServers": {"form": server}}, indent=1), encoding="utf-8")
        settings = Path(run.scratch) / "agy-settings.json"
        settings.write_text(json.dumps(self.settings(run)), encoding="utf-8")
        # the prompt goes on stdin as one stream-json user event; agy has no system-prompt option, so Form Studio's
        # instructions open a session's first message (a resumed conversation already has them)
        run.stdin = json.dumps({"event": "user", "message": {"content": opening(run)}}, ensure_ascii=False) + "\n"
        cmd = [exe, "--input-format", "stream-json", "--output-format", "stream-json", "--settings", str(settings)]
        model = run.model if run.model and run.model != "default" else ""
        if model:
            cmd += ["--model", model]
        eff = fit_effort(run.effort, self._efforts_of(model, exe))
        if eff:
            cmd += ["--effort", eff]
        if run.session:
            cmd += ["--conversation", run.session]
        return cmd

    def parser(self) -> Parser:
        return AntigravityParser()
