"""Gemini CLI, headless: `gemini -p … --output-format stream-json` (JSON Lines: init, message, tool_use,
tool_result, error, result), the prompt on stdin.

Not yet verified with a live reply (that needs a Gemini sign-in or API key). It follows the Gemini CLI
headless-mode reference and MCP settings documentation, and its stream parser is tested with samples in that
documented shape. FORM's MCP server goes into `.gemini/settings.json` inside
the conversation's own folder (project-level settings), never into the user's settings.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from .base import LIVE_TEXT_MAX, Adapter, Parser, Run, opening, read_json, setting, short, tool_name
from .models import pretty

_LISTS: dict = {}

# What Gemini CLI prints when it has no way to sign in (seen with Gemini CLI 0.68.0, never signed in).
NOT_SIGNED_IN = ("please set an auth method", "gemini_api_key")

# -p's text when the prompt itself comes on stdin: -p still makes the run headless, and its text follows the stdin
STDIN_PROMPT = "Reply to the message above."


class GeminiParser(Parser):
    def __init__(self):
        self.session: str | None = None
        self.text = ""
        self.turns = 0

    def _flush(self) -> list[dict]:
        if not self.text.strip():
            self.text = ""
            return []
        out = [{"t": "text", "text": self.text}, {"t": "live", "live": None}]
        self.text = ""
        return out

    def feed(self, line: str) -> list[dict]:
        try:
            e = json.loads(line)
        except ValueError:
            return []
        if not isinstance(e, dict):
            return []
        t = e.get("type")
        if t == "init":
            self.session = e.get("session_id") or self.session
            return [{"t": "start", "model": e.get("model"), "session": self.session}]
        if t == "message":
            if e.get("role") != "assistant":
                return []
            self.text = (self.text + str(e.get("content") or ""))[-LIVE_TEXT_MAX:]
            if e.get("delta"):
                return [{"t": "live", "live": {"kind": "text", "name": "", "chars": len(self.text), "text": self.text}}]
            return self._flush()
        if t == "tool_use":
            self.turns += 1
            return self._flush() + [{"t": "tool", "id": e.get("tool_id"), "name": tool_name(str(e.get("tool_name", ""))),
                                     "input": short(e.get("parameters"))}]
        if t == "tool_result":
            txt = e.get("output")
            txt = txt if isinstance(txt, str) else json.dumps(txt, ensure_ascii=False, default=str) if txt is not None else ""
            err = e.get("error")
            if err:
                txt = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            return [{"t": "result", "id": e.get("tool_id"), "ok": e.get("status", "success") == "success" and not err,
                     "image": False, "text": txt[:300], "full": txt}]
        if t == "error":
            return [{"t": "error", "text": str(e.get("message", ""))}]
        if t == "result":
            err = None
            if e.get("status") not in (None, "success"):
                er = e.get("error")
                err = (er.get("message") if isinstance(er, dict) else er) or str(e.get("status"))
            return self._flush() + [{"t": "end", "cost_usd": None, "turns": self.turns, "session": self.session,
                                     "error": err, "usage": e.get("stats")}]
        return []


class Gemini(Adapter):
    id, label, cli = "gemini", "Gemini CLI", "gemini"
    network_host = "generativelanguage.googleapis.com"
    install_hint = "Install the Gemini CLI (gemini) and sign in to use it here."
    verified = "not run: not yet verified with a live reply"
    images, cost = False, False

    def models(self, cfg, exe):
        """`gemini models -o json` lists what this Gemini CLI offers (read once per run of Form Studio)."""
        out = [dict({"id": "default", "label": "Default", "note": "Whatever Gemini CLI is set to use"}, **self._configured())]
        if exe not in _LISTS:
            try:
                r = subprocess.run([exe, "models", "-o", "json"], capture_output=True, text=True, timeout=20,
                                   stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace")
                txt = r.stdout or ""
                d = json.loads(txt[txt.index("["):]) if "[" in txt else []
                _LISTS[exe] = [m for m in d if isinstance(m, dict) and (m.get("id") or m.get("modelId"))]
            except (OSError, subprocess.SubprocessError, ValueError):
                _LISTS[exe] = []
        for m in _LISTS[exe]:
            mid = str(m.get("id") or m.get("modelId"))
            name = str(m.get("displayName") or m.get("name") or "")
            out.append({"id": mid, "label": name if name and name != mid else pretty(mid),
                        "note": (m.get("description") or mid) + " (from `gemini models`)"})
        return out

    @staticmethod
    def _configured() -> dict:
        """GEMINI_MODEL, else model.name in ~/.gemini/settings.json: Gemini CLI's own choice for a run with no -m."""
        env = os.environ.get("GEMINI_MODEL", "").strip()
        if env:
            return {"configured": env, "note": f"GEMINI_MODEL is set to {env}"}
        own = setting(read_json(Path.home() / ".gemini" / "settings.json"), "model", "name")
        return {"configured": own, "note": f"From your Gemini CLI settings: {own}"} if own else {}

    def signin(self, cfg, exe):
        from ..installer import gemini_signed_in
        ok, how = gemini_signed_in(cfg)
        return {"signed_in": ok, "how": how}

    def run_env(self, run: Run) -> dict:
        # Gemini CLI (0.68.0) refuses a headless run in a folder that was never trusted in its interactive mode (exit
        # code 55): a conversation's folder is Form Studio's own, so the run trusts it for this session only. An older
        # Gemini CLI ignores the variable (the --skip-trust flag would make it exit on an unknown option).
        return {"GEMINI_CLI_TRUST_WORKSPACE": "true"}

    def explain(self, error: str) -> dict | None:
        s = (error or "").lower()
        if "not running in a trusted directory" in s or ("trusted folder" in s and "headless" in s):
            return {"message": "Gemini CLI refused to run in this conversation's folder because the folder is not trusted.",
                    "hint": "Form Studio trusts the folder for each run (GEMINI_CLI_TRUST_WORKSPACE). If this still shows, "
                            "update Gemini CLI, or turn off its folder trust: security.folderTrust.enabled = false in "
                            "~/.gemini/settings.json."}
        if "api key not valid" in s or "api_key_invalid" in s:
            return {"kind": "signin", "message": "The Gemini API key is not valid.",
                    "hint": "Replace the key in Settings › Agents & models, or press Sign in there to sign in another way."}
        if any(k in s for k in ("resource_exhausted", "quota exceeded", "exceeded your current quota", "quota_exceeded")) \
                or ("429" in s and "quota" in s):
            # seen live: an AI Studio key made by a Google AI Pro user hit its quota before the first reply
            return {"kind": "account", "message": "Gemini's quota for this key is used up, so it cannot answer.",
                    "hint": "A Gemini API key from Google AI Studio has its own small free quota: a Google AI Pro plan does "
                            "not add to it. Add billing to the key's Google Cloud project for more, or use Antigravity "
                            "CLI with your Google account (AI Pro included): Settings › Agents & models › Chat here: agent "
                            "apps on this computer › Antigravity CLI › Install, then Sign in."}
        if any(k in s for k in ("not eligible", "not supported for personal", "no longer supported", "personal account")):
            return {"kind": "signin", "message": "Gemini CLI does not serve this Google account.",
                    "hint": "Gemini CLI now needs a Google Cloud or Workspace account, or an API key. With a personal "
                            "Google account or a Google AI Pro plan, use Antigravity CLI: Settings › Agents & models › "
                            "Chat here: agent apps on this computer › Antigravity CLI › Install, then Sign in."}
        if all(k in s for k in NOT_SIGNED_IN[:1]) or ("auth method" in s and "gemini" in s):
            return {"kind": "signin", "message": "Gemini CLI is not signed in, so it cannot answer.",
                    "hint": "Press Sign in (here, or in Settings › Agents & models): a terminal window opens "
                            "Gemini CLI, where you sign in with a Google Cloud or Workspace account. Or add a Gemini "
                            "API key there (Gemini CLI no longer serves personal Google accounts: with one, or with a "
                            "Google AI Pro plan, use Antigravity CLI); Form Studio keeps it in a private file on this computer and gives it only to Gemini CLI."}
        return None

    def command(self, run: Run, exe: str) -> list[str]:
        conf = Path(run.cwd) / ".gemini"
        conf.mkdir(parents=True, exist_ok=True)
        # trust: FORM's own tools run without a confirmation prompt (there is nobody to answer one in a headless run)
        (conf / "settings.json").write_text(json.dumps({"mcpServers": {"form": dict(run.mcp, trust=True, timeout=int(run.tool_timeout_s * 1000))}}, indent=1),
                                            encoding="utf-8")
        # the prompt goes on stdin: Gemini CLI puts piped stdin before -p's text ("<stdin>\n\n<-p>"), and on Windows
        # its .cmd shim runs through cmd.exe, which refuses a command line over 8191 characters
        run.stdin = opening(run)
        cmd = [exe, "-p", STDIN_PROMPT, "--output-format", "stream-json", "--allowed-mcp-server-names", "form"]
        if run.model and run.model != "default":
            cmd += ["-m", run.model]
        if run.session:
            cmd += ["--resume", run.session]
        return cmd

    def parser(self) -> Parser:
        return GeminiParser()
