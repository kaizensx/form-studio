"""Cursor CLI, headless: `cursor-agent -p … --output-format stream-json --stream-partial-output` (JSON Lines:
system/init, assistant, tool_call started/completed, result).

Not yet verified with a live run. It follows Cursor's CLI reference (parameters, output format, MCP, permissions) and its parser is tested with
samples in that documented shape. FORM's MCP server goes into `.cursor/mcp.json` inside the conversation's own
folder, with `.cursor/cli.json` allowing only Form Studio's tools (shell and file writes denied); the user's own
Cursor settings are not touched. FORM's instructions are a rule in `.cursor/rules/`; a message longer than one short
line goes in `.cursor/form-message.md`, which the agent is asked to read (nothing long goes on the command line).
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .base import ARG_TEXT_MAX, LIVE_TEXT_MAX, Adapter, Parser, Run, short, tool_name

RULE_FILE = "form-studio.mdc"                     # .cursor/rules/: FORM's instructions, applied to every request
MESSAGE_FILE = "form-message.md"                  # .cursor/: a message the command line cannot carry as it is
CMD_UNSAFE = '\r\n"%^&|<>!'                     # characters cmd.exe may read, cut at or change in an argument
MESSAGE_PROMPT = (f"Form Studio's message for you is in the file .cursor/{MESSAGE_FILE} in this workspace. "
                  "Read that file first, then reply to it as the message itself.")


class CursorParser(Parser):
    def __init__(self):
        self.session: str | None = None
        self.text = ""
        self.turns = 0
        self.ended = False

    def _flush(self) -> list[dict]:
        t, self.text = self.text, ""
        return [{"t": "text", "text": t}, {"t": "live", "live": None}] if t.strip() else []

    @staticmethod
    def _call(tc: dict) -> tuple[str, dict, dict]:
        """(name, args, the call's own dict) from {"<x>ToolCall": {...}} or {"function": {...}}."""
        for k, v in (tc or {}).items():
            if isinstance(v, dict) and (k.endswith("ToolCall") or k == "function"):
                name = v.get("toolName") or v.get("name") or (k[:-len("ToolCall")] if k.endswith("ToolCall") else k)
                if v.get("providerIdentifier") not in (None, "form"):
                    name = f"{v['providerIdentifier']}.{name}"
                args = v.get("args") if v.get("args") is not None else v.get("arguments")
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        pass
                return tool_name(str(name)), args, v
        return "tool", {}, {}

    def feed(self, line: str) -> list[dict]:
        try:
            e = json.loads(line)
        except ValueError:
            return []
        if not isinstance(e, dict):
            return []
        t = e.get("type")
        self.session = e.get("session_id") or self.session
        if t == "system" and e.get("subtype") == "init":
            return [{"t": "start", "model": e.get("model"), "session": self.session}]
        if t == "assistant":
            txt = "".join(c.get("text", "") for c in (e.get("message") or {}).get("content", [])
                          if isinstance(c, dict) and c.get("type") == "text")
            if "timestamp_ms" in e and "model_call_id" not in e:          # a piece of text as it is written
                self.text = (self.text + txt)[-LIVE_TEXT_MAX:]
                return [{"t": "live", "live": {"kind": "text", "name": "", "chars": len(self.text), "text": self.text}}]
            if self.text:                                                  # the whole message again: already have it
                return self._flush()
            return [{"t": "text", "text": txt}] if txt.strip() else []
        if t == "tool_call":
            name, args, v = self._call(e.get("tool_call") or {})
            iid = e.get("call_id")
            if e.get("subtype") == "started":
                self.turns += 1
                return self._flush() + [{"t": "tool", "id": iid, "name": name, "input": short(args), "args": args},
                                        {"t": "live", "live": {"kind": "tool", "name": name, "chars": 0, "text": ""}}]
            res = v.get("result") or {}
            ok = isinstance(res, dict) and "success" in res and not res.get("error")
            body = res.get("success") if ok else (res.get("error") or res.get("failure") or res) if isinstance(res, dict) else res
            txt = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False, default=str)
            return [{"t": "result", "id": iid, "ok": ok, "image": False, "text": txt[:300], "full": txt},
                    {"t": "live", "live": None}]
        if t == "result":
            self.ended = True
            err = (e.get("result") or e.get("subtype")) if e.get("is_error") else None
            return self._flush() + [{"t": "end", "cost_usd": None, "turns": self.turns, "session": self.session,
                                     "error": err}]
        return []

    def finish(self) -> list[dict]:
        return self._flush() if not self.ended else []


class Cursor(Adapter):
    id, label, cli = "cursor", "Cursor CLI", "cursor-agent"
    win_dirs = (("LOCALAPPDATA", "cursor-agent"), ("LOCALAPPDATA", "Programs", "cursor-agent"))
    install_hint = "Install Cursor's CLI (cursor-agent) and sign in to use it here."
    verified = "not run: not yet verified with a live reply"
    web_tool = True               # honours run.web (web search and fetch)
    images, cost = False, False

    def executable(self, cfg):
        from .base import find_cli
        c = cfg.get("chat", {})
        if c.get("cursor_cli"):
            return find_cli(c["cursor_cli"], self.win_dirs)
        # Cursor's Windows installer puts agent.cmd in %LOCALAPPDATA%\cursor-agent (no cursor-agent.cmd there): look for
        # it in the same folders, and take an `agent` from PATH only when it is Cursor's
        found = find_cli("cursor-agent", self.win_dirs)
        if found:
            return found
        agent = find_cli("agent", self.win_dirs)
        return agent if _is_cursor_agent(agent) else None

    def signin(self, cfg, exe):
        if os.environ.get("CURSOR_API_KEY"):
            return {"signed_in": True, "how": "CURSOR_API_KEY is set in the environment."}
        return {"signed_in": None, "how": "Sign-in cannot be read from Cursor's files. Test sends one message to find out; Sign in runs `cursor-agent login`."}

    def command(self, run: Run, exe: str) -> list[str]:
        conf = Path(run.cwd) / ".cursor"
        conf.mkdir(parents=True, exist_ok=True)
        (conf / "mcp.json").write_text(json.dumps({"mcpServers": {"form": dict(run.mcp, type="stdio")}}, indent=1),
                                       encoding="utf-8")
        # FORM's instructions: a rule Cursor applies to every request in this workspace (.cursor/rules), never the
        # command line, which cmd.exe caps at 8191 characters for a .cmd shim and cuts at the first line break
        rules = conf / "rules"
        rules.mkdir(parents=True, exist_ok=True)
        rule = rules / RULE_FILE
        if run.system:
            rule.write_text("---\ndescription: Form Studio's instructions\nalwaysApply: true\n---\n\n" + run.system + "\n",
                            encoding="utf-8")
        elif rule.exists():
            rule.unlink()
        # the message: on the command line only when it is one short line that cmd.exe passes through unchanged
        # (no line break, quote, %, ^, &, |, <, > or !); otherwise in a file the agent reads first (Cursor documents
        # no prompt on stdin)
        message = conf / MESSAGE_FILE
        if len(run.message) <= ARG_TEXT_MAX and not any(c in run.message for c in CMD_UNSAFE):
            prompt = run.message
            if message.exists():
                message.unlink()
        else:
            message.write_text(run.message, encoding="utf-8")
            prompt = MESSAGE_PROMPT
        allow = (["Mcp(form:*)", f"Read(.cursor/{MESSAGE_FILE})"] + (["Read(**)"] if run.files else [])
                 + (["WebFetch(*)"] if run.web else []))
        (conf / "cli.json").write_text(json.dumps({"permissions": {"allow": allow, "deny": ["Shell(*)", "Write(**)"]}},
                                                  indent=1), encoding="utf-8")
        if prompt.startswith("-"):
            prompt = " " + prompt                      # never read as an option
        cmd = [exe, "-p", prompt, "--output-format", "stream-json", "--stream-partial-output",
               "--approve-mcps", "--trust", "--workspace", str(run.cwd)]
        if run.model and run.model != "default":
            cmd += ["--model", run.model]
        if run.session:
            cmd += ["--resume", run.session]
        return cmd

    def parser(self) -> Parser:
        return CursorParser()


def _is_cursor_agent(path: str | None) -> bool:
    """Cursor's CLI now installs as `agent` too; only take an `agent` that is Cursor's (it lives next to cursor-agent
    or under Cursor's own install folder), never another program of that name."""
    if not path:
        return False
    try:
        real = str(Path(path).resolve()).lower()
    except OSError:
        real = str(path).lower()
    return "cursor" in real
