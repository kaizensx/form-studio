"""Codex, headless: `codex exec --json …` (JSON Lines: thread.started, turn.*, item.*, error).

FORM's MCP server is passed with `-c mcp_servers.form.*` overrides, so nothing is written to the user's Codex
config. The sandbox is read-only: Codex can read the attachment folder and call FORM's tools; it cannot edit
files. Models come from Codex's own model cache file and config; none are made up here.
Codex reports token counts, not money, so FORM shows no cost for these runs.
"""
from __future__ import annotations

import json
import os
import re
import tomllib
from pathlib import Path

from ..isolation import host_home

from . import limits
from .base import Adapter, Parser, Run, opening, short, tool_name


def _home() -> Path:
    return Path(os.environ.get("CODEX_HOME") or host_home() / ".codex")


def _toml(v) -> str:
    """A Python value as a TOML value for `-c key=value`."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_toml(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{json.dumps(str(k))} = {_toml(x)}" for k, x in v.items()) + "}"
    return json.dumps(str(v), ensure_ascii=False)


def plan_limits(thread: str | None, home: Path | None = None) -> dict | None:
    """The plan's usage windows Codex saved for this thread (limits.py shape), or None. `codex exec --json` does not
    print them; Codex writes them to the thread's session log (sessions/YYYY/MM/DD/rollout-<time>-<thread>.jsonl) as
    token_count events: rate_limits.primary / .secondary with used_percent, window_minutes and resets_at."""
    if not thread or not re.fullmatch(r"[0-9A-Za-z-]+", thread):
        return None
    for f in sorted(((home or _home()) / "sessions").glob(f"*/*/*/rollout-*-{thread}.jsonl"), reverse=True):
        for line in reversed(_text(f).splitlines()):
            if '"rate_limits"' not in line:
                continue
            try:
                rl = (json.loads(line).get("payload") or {}).get("rate_limits") or {}
            except (ValueError, AttributeError):
                continue
            out = {limits.window_key(w.get("window_minutes")): {"used": w["used_percent"] / 100, "resets_at": w.get("resets_at")}
                   for w in (rl.get("primary"), rl.get("secondary"))
                   if isinstance(w, dict) and isinstance(w.get("used_percent"), (int, float))}
            if out:
                return out
    return None


class CodexParser(Parser):
    def __init__(self):
        self.session: str | None = None
        self.turns = 0
        self.error: str | None = None
        self.started = False

    def _limits(self, end: dict) -> dict:
        lim = plan_limits(self.session)
        if lim:
            end["limits"] = lim
        return end

    def _item(self, it: dict, done: bool) -> list[dict]:
        kind, iid = it.get("type"), it.get("id")
        if kind == "agent_message":
            return [{"t": "text", "text": it.get("text", "")}] if done and (it.get("text") or "").strip() else []
        if kind == "reasoning":
            return [] if done else [{"t": "live", "live": {"kind": "thinking", "name": "", "chars": 0, "text": ""}}]
        if kind == "mcp_tool_call":
            name = it.get("tool", "") if it.get("server") in (None, "form") else f"{it.get('server')}.{it.get('tool', '')}"
            if not done:
                self.turns += 1
                return [{"t": "tool", "id": iid, "name": tool_name(name), "input": short(it.get("arguments")), "args": it.get("arguments")},
                        {"t": "live", "live": {"kind": "tool", "name": tool_name(name), "chars": 0, "text": ""}}]
            res, err = it.get("result") or {}, it.get("error")
            cont = res.get("content") if isinstance(res, dict) else None
            cont = cont if isinstance(cont, list) else []
            txt = " ".join(x.get("text", "") for x in cont if isinstance(x, dict) and x.get("type") == "text")
            if err:
                txt = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            return [{"t": "result", "id": iid, "ok": not err and it.get("status") != "failed",
                     "image": any(isinstance(x, dict) and x.get("type") == "image" for x in cont),
                     "text": txt[:300], "full": txt}, {"t": "live", "live": None}]
        if kind in ("command_execution", "web_search", "file_change"):
            label = {"command_execution": "shell", "web_search": "web_search", "file_change": "file_change"}[kind]
            if not done:
                self.turns += 1
                return [{"t": "tool", "id": iid, "name": label, "input": short(it.get("command") or it.get("query") or "")}]
            ok = it.get("status") != "failed" and it.get("exit_code") in (None, 0)
            txt = str(it.get("aggregated_output") or "")
            return [{"t": "result", "id": iid, "ok": ok, "image": False, "text": txt[:300], "full": txt}]
        if kind == "error" and done:
            # An item-level error does not end the turn (a failed turn arrives as turn.failed). Codex uses it for
            # notices such as "Under-development features enabled": show those quietly, not as a failure.
            return [{"t": "act", "by": "Codex notice", "text": str(it.get("message", ""))[:400]}]
        return []

    def feed(self, line: str) -> list[dict]:
        try:
            e = json.loads(line)
        except ValueError:
            return []
        if not isinstance(e, dict):
            return []
        t = e.get("type")
        if t == "thread.started":
            self.session = e.get("thread_id") or self.session
            return [{"t": "session", "session": self.session}]
        if t == "turn.started" and not self.started:
            self.started = True
            return [{"t": "start", "model": None, "session": self.session}]
        if t in ("item.started", "item.completed"):
            it = e.get("item") or {}
            done = t == "item.completed"
            out = self._item(it, done)
            if done and it.get("type") in ("web_search",) and not any(x["t"] == "tool" for x in out):
                pass
            return out
        if t == "turn.completed":
            return [self._limits({"t": "end", "cost_usd": None, "turns": self.turns, "session": self.session,
                                  "error": self.error, "usage": e.get("usage")})]
        if t == "turn.failed":
            err = e.get("error") or {}
            self.error = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            return [self._limits({"t": "end", "cost_usd": None, "turns": self.turns, "session": self.session,
                                  "error": self.error})]
        if t == "error":
            self.error = str(e.get("message", ""))
            return []
        return []


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


class Codex(Adapter):
    sandbox = ("your shell runs in a read-only sandbox (sandbox_mode=read-only) with no network: commands cannot write "
               "files, reach the internet or see Form Studio's data, so do not use the shell at all; only Form Studio's "
               "tools (and web search where it is on) work.")
    id, label, cli = "codex", "Codex", "codex"
    win_dirs = (("LOCALAPPDATA", "Programs", "OpenAI", "Codex", "bin"),)     # OpenAI's PowerShell installer
    network_host = "api.openai.com"
    install_hint = "Install the Codex CLI (codex) and sign in to use it here."
    verified = "follows `codex exec --help` and the Codex non-interactive documentation; stream parsing is tested with recorded samples"
    images, cost = True, False

    def _config(self) -> dict:
        try:
            return tomllib.loads((_home() / "config.toml").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def models(self, cfg, exe):
        conf = self._config()
        own = conf.get("model")
        out = [{"id": "default", "label": "Default",
                "note": f"From your Codex config: {own}" if own else "Whatever Codex is set to use"}]
        if isinstance(own, str) and own:
            out[0].update(configured=own, configured_label=self.model_label(own))
        try:
            cache = json.loads((_home() / "models_cache.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cache = {}
        for m in cache.get("models", []) if isinstance(cache, dict) else []:
            if not isinstance(m, dict) or not m.get("slug") or m.get("visibility") not in (None, "list"):
                continue
            out.append({"id": m["slug"], "label": m.get("display_name") or m["slug"],
                        "note": (m.get("description") or "") + " (from Codex's model list on this computer)",
                        "efforts": [x.get("effort") for x in m.get("supported_reasoning_levels") or [] if isinstance(x, dict) and x.get("effort")]})
        return out

    def signin(self, cfg, exe):
        # `codex exec` reads CODEX_API_KEY; it does not read OPENAI_API_KEY (Codex 0.164.0: with only OPENAI_API_KEY
        # set it answers 401 "Missing bearer or basic authentication"), so that one does not count as signed in
        if os.environ.get("CODEX_API_KEY"):
            return {"signed_in": True, "how": "CODEX_API_KEY is set in the environment."}
        if (_home() / "auth.json").exists():
            return {"signed_in": True, "how": "Signed in to Codex on this computer."}
        if re.search(r"(?m)^\s*cli_auth_credentials_store\s*=\s*[\"'](keyring|auto)", _text(_home() / "config.toml")):
            return {"signed_in": None, "how": "Codex keeps its sign-in in the system keychain; Test shows whether it works."}
        return {"signed_in": False, "how": "Not signed in. Press Sign in: a terminal window runs `codex login`."}

    def explain(self, error: str) -> dict | None:
        s = (error or "").lower()
        if ("401" in s and ("missing bearer" in s or "unauthorized" in s or "invalid_api_key" in s)) \
                or "not logged in" in s or "please run `codex login`" in s:
            return {"kind": "signin", "message": "Codex is not signed in, or its key was refused, so it cannot answer.",
                    "hint": "Press Sign in (here, or in Settings › Agents): a terminal window runs `codex login`. "
                            "An API key works too, set as CODEX_API_KEY (Codex does not read OPENAI_API_KEY)."}
        return None

    def resolve_model(self, session):
        """Codex's stream does not name the model; its own session file does (turn_context.model)."""
        if not session or not re.fullmatch(r"[0-9a-fA-F-]{8,64}", str(session)):
            return None
        files = sorted((_home() / "sessions").glob(f"*/*/*/rollout-*{session}.jsonl"))
        model = None
        for f in files[-1:]:
            try:
                with open(f, encoding="utf-8") as fh:
                    for line in fh:
                        if '"turn_context"' not in line:
                            continue
                        try:
                            p = json.loads(line).get("payload") or {}
                        except ValueError:
                            continue
                        model = p.get("model") or model
            except OSError:
                pass
        return model

    def model_label(self, model_id):
        try:
            cache = json.loads((_home() / "models_cache.json").read_text(encoding="utf-8"))
            for m in cache.get("models", []):
                if isinstance(m, dict) and m.get("slug") == model_id and m.get("display_name"):
                    return m["display_name"]
        except (OSError, ValueError, AttributeError):
            pass
        return super().model_label(model_id)

    def efforts(self, cfg, exe):
        # model_reasoning_effort is a Codex config key; per-model lists come with each model above
        return ["low", "medium", "high"]

    def command(self, run: Run, exe: str) -> list[str]:
        cmd = [exe, "exec"]
        if run.session:
            cmd.append("resume")
        cmd += ["--json", "--skip-git-repo-check",
                "-c", "sandbox_mode=" + _toml("read-only"),
                "-c", "mcp_servers.form.command=" + _toml(run.mcp.get("command", "")),
                "-c", "mcp_servers.form.args=" + _toml(run.mcp.get("args", [])),
                "-c", "mcp_servers.form.env=" + _toml(run.mcp.get("env", {})),
                # Codex stops waiting for an MCP tool after tool_timeout_sec; ask_user waits for a person
                "-c", "mcp_servers.form.tool_timeout_sec=" + _toml(int(run.tool_timeout_s))]
        if run.model and run.model != "default":
            cmd += ["-m", run.model]
        if run.effort:
            cmd += ["-c", "model_reasoning_effort=" + _toml(run.effort)]
        for img in run.images:
            cmd += ["-i", str(img)]
        # Codex has no system-prompt flag: FORM's standing instructions open the first message of a session. The
        # prompt is read from stdin ("-"), never put on the command line (cmd.exe caps a .cmd shim's at 8191 characters)
        run.stdin = opening(run)
        if run.images:
            cmd.append("--")           # -i takes several files; end the list before the positional arguments
        if run.session:
            cmd.append(run.session)
        cmd.append("-")
        return cmd

    def parser(self) -> Parser:
        return CodexParser()
