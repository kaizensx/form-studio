"""Connecting an agent, the two ways, in plain words.

1. Chat here: Form Studio's own chat runs an agent CLI (Claude Code, Codex, Antigravity CLI, Gemini CLI, Qwen Code, OpenCode, Copilot,
   Cursor CLI), a model provider's API, or a local model. It needs the CLI installed and signed in.
2. Use Form Studio from your app: Cursor, Claude Desktop, VS Code, Antigravity, Windsurf (and the agent CLIs in a
   terminal) call Form Studio's tools over MCP. Same tools, the full set. It needs one entry in that app's config.

    GET  /api/connect                       both lists, each row's state and its one next action; "recommended"
    POST /api/connect/signin {id}           open a terminal window running the CLI's own sign-in (visible on purpose)
    POST /api/connect/test {id}             a tiny real run ("Reply with OK") → job; GET /api/connect/test/<job>
    POST /api/connect/app {id}              add Form Studio's tools to one app (config merge, backup first)
    POST /api/connect/app/all               add them to every app found here that does not have them
    POST /api/connect/app/remove {id}       take them out again (other servers in the file stay)

Sign-in needs the person (a browser page, a menu choice), so the window is shown, never hidden. Nothing here reads a
password or a token: it only tells whether one is there, from the files and settings each CLI documents.
"""
from __future__ import annotations

import logging
import os
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

CREATE_NEW_CONSOLE = 0x00000010

# The CLI's own sign-in, as each publisher documents it: (arguments after the executable, what to do in the window).
LOGIN: dict[str, tuple[list[str], str]] = {
    "claude": (["auth", "login"], "Your browser opens Anthropic's sign-in page. Finish there; the window says when it is done."),
    "codex": (["login"], "Your browser opens OpenAI's sign-in page. Finish there; the window says when it is done."),
    "gemini": ([], "Gemini CLI starts and asks how to sign in: choose how to sign in (a Google Cloud or Workspace "
                   "account, or a Gemini API key) and finish in your browser. Then type /quit. A personal Google account "
                   "or a Google AI Pro plan uses Antigravity CLI instead."),
    "qwen": ([], "Qwen Code starts: type /auth, choose how to sign in and finish in your browser. Then type /quit."),
    "opencode": (["auth", "login"], "Pick a provider and paste its key, or sign in with it in your browser."),
    "copilot": (["login"], "Your browser opens GitHub's sign-in page; enter the code the window shows."),
    "cursor": (["login"], "Your browser opens Cursor's sign-in page. Finish there; the window says when it is done."),
    "antigravity": ([], "Antigravity CLI starts and opens Google's sign-in in your browser (a personal Google account or "
                        "a Google AI Pro or Ultra plan). Finish there, then close the window."),
}
CHAT_ORDER = ("claude", "codex", "antigravity", "gemini", "copilot", "cursor", "qwen", "opencode")
# agent CLIs that can also use Form Studio's tools from a terminal (setup.agent_items registers them)
APP_OF_CLI = {"claude": "agent.claude", "codex": "agent.codex", "gemini": "agent.gemini",
              "antigravity": "agent.antigravity"}
NODE_URL = "https://nodejs.org/en/download"

_WINDOWS: dict[str, dict] = {}            # agent id → {"proc", "opened"}: the sign-in window Form Studio opened
_TESTS: dict[str, "TestJob"] = {}         # job id → test
_LAST: dict[str, dict] = {}               # agent id → the last test's result


# ---- the terminal window -------------------------------------------------------------------------------------------

def login_argv(aid: str, exe: str) -> list[str]:
    return [exe] + list(LOGIN[aid][0])


def login_label(aid: str) -> str:
    from .agents import ADAPTERS
    ad = ADAPTERS.get(aid)
    return " ".join([(ad.cli if ad else aid) or aid] + LOGIN.get(aid, ([], ""))[0])


def _applescript_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def terminal_command(argv: list[str], platform: str | None = None, which=shutil.which) -> tuple[list[str] | str, int] | None:
    """How to show `argv` in a new terminal window on this computer: (command for Popen, creationflags), or None when
    no terminal program was found. The window stays open after the CLI exits, so its last words can be read."""
    platform = platform or sys.platform
    if platform.startswith("win"):
        # cmd /k keeps the window; CREATE_NEW_CONSOLE gives it its own console (form/_quiet.py leaves that flag alone).
        # A string, not a list: Popen would quote the inner command again for cmd.exe.
        return f"cmd.exe /k {subprocess.list2cmdline(argv)}", CREATE_NEW_CONSOLE
    line = shlex.join(argv)
    if platform == "darwin":
        return (["osascript", "-e", f'tell application "Terminal" to do script {_applescript_str(line)}',
                 "-e", 'tell application "Terminal" to activate'], 0)
    hold = f'{line}; echo; printf "Done. Press Enter to close this window. "; read _'
    for prog, flag in (("x-terminal-emulator", "-e"), ("gnome-terminal", "--wait --"), ("konsole", "-e"),
                       ("xfce4-terminal", "-x"), ("kitty", ""), ("alacritty", "-e"), ("xterm", "-e")):
        exe = which(prog)
        if exe:
            return [exe, *flag.split(), "sh", "-c", hold], 0
    return None


def open_signin(aid: str, cfg: dict | None = None, popen=subprocess.Popen, platform: str | None = None) -> dict:
    """Open a visible terminal window running agent `aid`'s sign-in. Returns {opened, message, command, help}."""
    from .agents import ADAPTERS
    if aid not in LOGIN:
        raise ValueError(f"Form Studio does not know how {aid} signs in.")
    if cfg is None:
        from . import config
        cfg = config.load()
    ad = ADAPTERS[aid]
    exe = ad.executable(cfg)
    if not exe:
        raise RuntimeError(f"{ad.label} is not installed yet.")
    argv = login_argv(aid, exe)
    shown = login_label(aid)
    out = {"id": aid, "command": shown, "help": LOGIN[aid][1]}
    if os.environ.get("FORM_INSTALL_FAKE"):
        return {**out, "opened": False, "message": f"FORM_INSTALL_FAKE is set: would open a terminal running `{shown}`."}
    how = terminal_command(argv, platform)
    if how is None:
        return {**out, "opened": False,
                "message": f"No terminal program was found. Open a terminal and run `{shown}`, then come back."}
    cmd, flags = how
    if flags & CREATE_NEW_CONSOLE:
        # Windows: no redirection at all. With stdin/stdout/stderr given, Popen sets STARTF_USESTDHANDLES and cmd.exe
        # and the CLI read and write NUL instead of their new console: the window shows nothing, the sign-in cannot
        # ask anything and cmd /k reads end-of-file and closes
        kw = {"creationflags": flags}
    else:
        kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
              **({"creationflags": flags} if flags else {})}
    proc = popen(cmd, cwd=str(Path.home()), **kw)
    _WINDOWS[aid] = {"proc": proc, "opened": time.time()}
    return {**out, "opened": True, "message": f"A terminal window runs `{shown}`. {LOGIN[aid][1]} "
                                              "Then come back here: Form Studio checks again."}


def window_open(aid: str) -> bool:
    """The sign-in window Form Studio opened is still open (known on Windows and for terminals that wait; on macOS
    Terminal answers at once, so the app checks again when it is in front again)."""
    w = _WINDOWS.get(aid)
    if not w:
        return False
    p = w["proc"]
    try:
        return p.poll() is None and time.time() - w["opened"] < 1800
    except Exception:
        return False


# ---- chat here -----------------------------------------------------------------------------------------------------

def _install(aid: str, cfg: dict) -> dict:
    """The install the setup registry would run for this CLI, and whether Node.js is missing for it."""
    from . import installer
    try:
        sw = installer.get(aid)
    except KeyError:
        return {"runnable": False, "commands": [], "url": "", "needs_node": False}
    ms = installer.methods_for(sw)
    m = installer.plan(sw)
    npm = any(x.id == "npm" for x in ms)
    needs_node = npm and not shutil.which("npm") and (m is None or m.id == "npm")
    url = next((x.url for x in ms if x.kind == "open" and x.url), sw.homepage)
    return {"runnable": m is not None and m.kind in ("command", "action"), "commands": list(m.commands) if m else [],
            "method": m.label if m else "", "url": url, "needs_node": needs_node,
            **({"node_url": NODE_URL} if needs_node else {})}


# A CLI that said it is not signed in (its last run, or a Test): its own files can still hold credentials (an API key,
# an old sign-in) that it no longer accepts. Until a run or a Test gets a reply, it reads as not signed in, so Sign in
# and the chat's Connect card show (seen live: Gemini read "signed in" from a key its account could not use).
_AUTH_FAILED: dict = {}


def note_auth_failed(aid: str, text: str) -> None:
    _AUTH_FAILED[aid] = {"at": time.time(), "text": text}


def auth_failed(aid: str) -> dict | None:
    return _AUTH_FAILED.get(aid)


def clear_auth(aid: str) -> None:
    _AUTH_FAILED.pop(aid, None)


def chat_rows(cfg: dict, agents: list[dict] | None = None) -> list[dict]:
    """Every agent the chat can run, with its state in plain words and one next action:
    ready (Test connection) · signin (Sign in) · install (Install and sign in) · node (Get Node.js first) · local."""
    from .agents import ADAPTERS
    from . import userpath
    userpath.widen_process_path()                        # what a terminal finds, the chat finds
    rows = []
    if any(time.time() - w["opened"] < 1800 for w in _WINDOWS.values()):
        getattr(ADAPTERS.get("claude"), "_AUTH", {}).clear()       # a sign-in may have just finished: ask again
    for aid in CHAT_ORDER:
        ad = ADAPTERS.get(aid)
        if ad is None:
            continue
        exe = ad.executable(cfg)
        row = {"id": aid, "label": ad.label, "ways": ["chat"] + (["app"] if aid in APP_OF_CLI else []),
               "installed": bool(exe), "signed_in": None, "how": "", "window": window_open(aid),
               "test": _LAST.get(aid), "login": login_label(aid), "login_help": LOGIN[aid][1]}
        if exe:
            try:
                si = ad.signin(cfg, exe) or {"signed_in": None, "how": "Sign-in is not checked here."}
            except Exception as e:
                si = {"signed_in": None, "how": f"Sign-in could not be checked ({type(e).__name__})."}
            bad = auth_failed(aid)
            if bad:
                si = {"signed_in": False, "how": bad["text"] + " Press Sign in, then Test."}
            row.update(signed_in=si.get("signed_in"), how=si.get("how") or "")
            if si.get("signed_in") is False:
                row.update(state="signin", line="Installed, not signed in", action={"kind": "signin", "label": "Sign in"})
            elif si.get("signed_in"):
                row.update(state="ready", line="Installed and signed in", action={"kind": "test", "label": "Test connection"})
            else:
                row.update(state="ready", line="Installed; sign-in not confirmed",
                           action={"kind": "test", "label": "Test connection"})
            t = _LAST.get(aid)
            if t and t.get("ok"):
                row["line"] = "Connected: the last test got a reply"
        else:
            inst = _install(aid, cfg)
            row["install"] = inst
            if inst["needs_node"] and not inst["runnable"]:
                row.update(state="node", line="Not installed; needs Node.js first",
                           how="Gemini CLI, Codex and the other npm agents need Node.js. Install it, then come back.",
                           action={"kind": "open", "label": "Get Node.js", "url": NODE_URL})
            elif inst["runnable"]:
                row.update(state="install", line="Not installed",
                           how="Installs with: " + " && ".join(inst["commands"]),
                           action={"kind": "install", "label": "Install and sign in"})
            else:
                row.update(state="install", line="Not installed", how="Install it from its page, then come back.",
                           action={"kind": "open", "label": "Open the install page", "url": inst["url"]})
        rows.append(row)
    # the no-account option: a model running on this computer
    local = [a for a in agents or [] if a.get("kind") == "api" and a.get("local") and not a.get("custom")]
    oll = next((a for a in local if a.get("id") == "ollama"), None)
    ready = next((a for a in local if a.get("available")), None)
    installed = bool(shutil.which("ollama")) or (sys.platform == "darwin" and Path("/Applications/Ollama.app").exists())
    row = {"id": (ready or oll or {}).get("id") or "ollama", "label": (ready or {}).get("label") or "Ollama (a model on this computer)",
           "ways": ["chat"], "installed": bool(ready) or installed, "signed_in": None, "local": True,
           "test": _LAST.get((ready or {}).get("id") or "ollama")}
    if ready:
        row.update(state="ready", line="Running on this computer; no account needed",
                   how=(ready.get("why") or "") or "Replies come from the model server on this computer.",
                   action={"kind": "use", "label": "Use it"})
    elif installed:
        row.update(state="local", line="Installed, not running",
                   how="Start Ollama and pull a model that calls tools (for example `ollama pull qwen3`), then look again.",
                   action={"kind": "recheck", "label": "Look again"})
    else:
        row.update(state="local", line="No account needed; runs on this computer",
                   how="Install Ollama, pull a model that calls tools (for example `ollama pull qwen3`), then look again.",
                   action={"kind": "open", "label": "Get Ollama", "url": "https://ollama.com/download"})
    rows.append(row)
    return rows


def recommend(rows: list[dict], default: str = "") -> str | None:
    """ONE row to suggest: an installed, signed-in CLI > an installed CLI not signed in > a CLI to install > a local
    model (the no-account option). Within a rank, the chat's default agent first, then CHAT_ORDER."""
    def rank(r):
        if r.get("local"):
            return 3
        if r["installed"]:
            return 0 if r.get("signed_in") is True or (r.get("test") or {}).get("ok") else 0.5 if r.get("signed_in") is None else 1
        return 2 if r.get("state") == "install" and (r.get("install") or {}).get("runnable") else 2.5
    if not rows:
        return None
    best = min(rows, key=lambda r: (rank(r), r["id"] != default, CHAT_ORDER.index(r["id"]) if r["id"] in CHAT_ORDER else 99))
    return best["id"]


# ---- use Form Studio from your app ---------------------------------------------------------------------------------

def app_rows() -> list[dict]:
    """Each app found here that can use Form Studio's tools: added or not, and its one action."""
    from . import setup
    items = {i.id: i for i in setup.agent_items()}
    clients = {c.id: c for c in setup.json_clients()}
    names = {"agent.claude": "Claude Code", "agent.codex": "Codex", "agent.gemini": "Gemini CLI"}
    out = []
    for iid, it in items.items():
        c = clients.get(iid)
        label = c.label if c else names.get(iid, it.label)
        row = {"id": iid, "label": label, "line": f"Form Studio's tools in {label}",
               "state": {"ok": "added", "missing": "not_added", "warn": "repair"}.get(it.status, it.status),
               "detail": it.detail,
               "restart": (c.restart if c else "") if it.status != "ok" else "",
               "action": None if it.status == "ok" else {"kind": "add", "label": "Repair" if it.status == "warn" else "Add"},
               "removable": it.status != "missing"}
        if iid == "agent.cursor":
            row["deeplink"] = setup.cursor_deeplink()
        if iid == "agent.vscode":
            row["deeplink"] = setup.vscode_deeplink()
        if c is not None:
            row["config"] = str(c.current()[0])
        out.append(row)
    return out


def add_app(iid: str) -> dict:
    from . import setup
    it = next((i for i in setup.agent_items() if i.id == iid), None)
    if it is None:
        raise ValueError(f"{iid} was not found on this computer.")
    if it.fix is None:
        return {"id": iid, "ok": True, "message": "Already added."}
    from .setup_app import _execute
    ok, msg, log = _execute(it.fix)
    c = setup.json_client(iid)
    return {"id": iid, "ok": ok, "message": msg, "log": log, "restart": c.restart if c and ok else ""}


def add_all() -> list[dict]:
    from . import setup
    return [add_app(i.id) for i in setup.agent_items() if i.fix is not None and i.status in ("missing", "warn")]


def view(cfg: dict, agents: list[dict] | None = None, default: str = "") -> dict:
    rows = chat_rows(cfg, agents)
    return {"chat": rows, "recommended": recommend(rows, default), "apps": app_rows(),
            "ways": {"chat": "Chat here: Form Studio's own chat runs the agent on your account.",
                     "app": "Use Form Studio from your app: its tools inside Cursor, Claude Desktop, VS Code, "
                            "Antigravity and others (over MCP). Same tools, the full set."}}


# ---- test connection -----------------------------------------------------------------------------------------------

TEST_TIMEOUT_S = 90.0          # one test run, start to reply; then it ends with what it ran and what the CLI said
_GRACE_S = 30.0               # the watchdog: a test still "running" this long after its limit ends anyway
log = logging.getLogger("form.connect")


class TestJob:
    """A tiny real run: the agent gets "Reply with the single word OK." with Form Studio's tools attached, and the
    result is what came back, or the error it gave, as it is (with the adapter's plain-words reading when known).

    Every test ends: with the reply, with the CLI's error and its stderr, or after `timeout_s` with the command that
    was run and what the CLI wrote. The phase it is in (finding the program, starting it, waiting for the reply) is
    public, and a watchdog in public() ends a test whose worker is stuck anywhere, even before the program started
    (reported on GitHub, #21: Qwen Code's test waited for ten minutes and more with no process started)."""
    PROMPT = "This is a connection test from Form Studio. Reply with the single word OK and do nothing else."

    def __init__(self, cfg: dict, aid: str, timeout_s: float = TEST_TIMEOUT_S, popen=subprocess.Popen):
        self.id = secrets.token_hex(5)
        self.cfg, self.aid, self.timeout_s, self.popen = cfg, aid, timeout_s, popen
        self.state, self.ok, self.reply, self.error, self.hint = "running", None, "", "", ""
        self.remedy = None                       # a Form Studio Live remedy for the failure (form/live/remedy.py)
        self.phase, self.command, self.exe, self.pid, self.stderr = "find", "", "", None, ""
        self.started = time.time()
        self._lock = threading.Lock()
        self._ended = False

    PHASES = {"find": "finding the program", "start": "starting the program", "wait": "waiting for the reply",
              "read": "reading the reply"}

    def public(self) -> dict:
        self._watchdog()
        return {"id": self.id, "agent": self.aid, "state": self.state, "ok": self.ok, "reply": self.reply[:400],
                "error": self.error[:1200], "hint": self.hint, "seconds": round(time.time() - self.started, 1),
                "remedy": self.remedy, "timeout": int(self.timeout_s), "phase": self.phase,
                "doing": self.PHASES.get(self.phase, self.phase), "command": self.command, "exe": self.exe,
                "pid": self.pid, "stderr": self.stderr[-2000:]}

    def _watchdog(self) -> None:
        """End a test whose worker did not end it in time, wherever it is stuck."""
        if self._ended or time.time() - self.started < self.timeout_s + _GRACE_S:
            return
        from .agents import ADAPTERS
        ad = ADAPTERS.get(self.aid)
        label = ad.label if ad else self.aid
        where = self.PHASES.get(self.phase, self.phase)
        self._end(False, "", f"{label} did not answer within {int(self.timeout_s)} seconds: the test was stuck "
                             f"{where}." + self._ran(), ad, self.stderr)

    def _ran(self) -> str:
        if self.command:
            return f" Form Studio ran: {self.command}"
        return " The program was not started." + (f" It was found at {self.exe}." if self.exe else "")

    def start(self) -> "TestJob":
        _TESTS[self.id] = self
        threading.Thread(target=self.run, daemon=True, name="form-connect-test").start()
        return self

    def _mcp(self, adapter=None) -> dict:
        from . import isolation, setup
        from .mcp_toolsets import for_agent
        env = {"FORM_TOOLSET": for_agent(self.cfg, adapter)}      # the tools the agent gets in chat
        env["FORM_ISOLATED"] = "1" if isolation.isolated() else "0"   # the tool server reads the host as this app does
        if self.cfg.get("data", {}).get("dir"):
            env["FORM_DATA"] = str(self.cfg["data"]["dir"])
        if self.cfg.get("_path"):
            env["FORM_CONFIG"] = str(self.cfg["_path"])
        return {"command": setup.mcp_command(), "args": setup.mcp_args() + ["--no-bench"], "env": env}

    def run(self) -> None:
        from .agents import ADAPTERS
        from .agents.base import Run, check_command_line, own_group, shown_command, stop_tree
        from . import secrets as agent_keys
        ad = ADAPTERS.get(self.aid)
        tmp = Path(tempfile.mkdtemp(prefix="form-connect-"))
        try:
            if ad is None or getattr(ad, "inline", False):
                self._end(None, "", "This agent is tested by sending a message in chat.")
                return
            exe = ad.executable(self.cfg)
            if not exe:
                self._end(False, "", f"{ad.label} is not installed, or Form Studio cannot find it: "
                                     f"`{ad.cli}` is not on PATH nor in the folders its installer uses.", ad)
                return
            self.exe = exe
            run = Run(message=self.PROMPT, cwd=tmp, scratch=tmp, mcp=self._mcp(ad), web=False, budget_usd=0.2,
                      tool_timeout_s=60)
            cmd = ad.command(run, exe)           # the adapter puts the prompt in run.stdin, never on the command line
            check_command_line(cmd, ad.label)
            self.command = shown_command(cmd)
            parser = ad.parser()
            self.phase = "start"
            log.info("connect test %s: %s", self.aid, self.command)
            # bytes in and out: the prompt is written as UTF-8 as it is (no \r\n on Windows), as the chat does
            proc = self.popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              stdin=subprocess.PIPE if run.stdin is not None else subprocess.DEVNULL, cwd=str(tmp),
                              env=dict(os.environ, **getattr(ad, "env", {}), **agent_keys.agent_env(ad.id), **ad.run_env(run)),
                              **own_group())
            self.pid = getattr(proc, "pid", None)
            self.phase = "wait"
            data = run.stdin.encode("utf-8") if run.stdin is not None else None
            left = max(1.0, self.timeout_s - (time.time() - self.started))
            try:
                out, err = proc.communicate(input=data, timeout=left)
            except subprocess.TimeoutExpired:
                stop_tree(proc)                  # the whole tree: on Windows the CLI is node.exe under a cmd.exe shim
                try:
                    out, err = proc.communicate(timeout=10)
                except (subprocess.TimeoutExpired, ValueError, OSError):
                    out, err = b"", b""
                self.stderr = _text(err)
                said = self.stderr.strip()[-600:]
                self._end(False, "", f"No reply within {int(self.timeout_s)} seconds." + self._ran()
                          + (f" It wrote: {said}" if said else " It wrote nothing."), ad, self.stderr)
                return
            self.phase = "read"
            out, err = _text(out), _text(err)
            self.stderr = err
            if err.strip():
                log.info("connect test %s stderr: %s", self.aid, err.strip()[-2000:])
            events = []
            for line in (out or "").splitlines():
                try:
                    events += parser.feed(line)
                except Exception:
                    pass
            events += parser.finish()
            text = " ".join(str(e.get("text") or "") for e in events if e.get("t") == "text").strip()
            errs = [str(e.get("text") or e.get("error") or "") for e in events
                    if e.get("t") == "error" or (e.get("t") == "end" and e.get("error"))]
            if proc.returncode == 0 and not errs and (text or any(e.get("t") == "end" for e in events)):
                self._end(True, text or "(an empty reply)", "")
            else:
                self._end(False, text, "; ".join(x for x in errs if x) or (err or "").strip()[-1200:]
                          or f"{ad.label} exited with {proc.returncode} and wrote nothing." + self._ran(), ad, err)
        except Exception as e:
            self._end(False, "", f"{type(e).__name__}: {e}." + self._ran(), ad)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _end(self, ok, reply: str, error: str, ad=None, stderr: str = "") -> None:
        with self._lock:
            if self._ended:                      # the watchdog ended it first: the late result is not shown twice
                return
            self._ended = True
        self.ok, self.reply, self.error = ok, reply, error
        if ok is False:
            said = error + " " + (stderr or "")
            got = _remedy(said, self.aid, "override")    # Form Studio Live: a published remedy first (override)
            known = None
            if got is None and ad is not None:
                try:
                    known = ad.explain(said)
                except Exception:
                    known = None
            if got is None and not known:
                got = _remedy(said, self.aid, "fallback")  # only when the app itself has no explanation
            if got:
                from .live import remedy
                self.remedy = remedy.public(got)
                self.hint = got["message"] + " " + got["hint"]
            if known:
                self.hint = (known.get("message") or "") + " " + (known.get("hint") or "")
                if known.get("kind") == "signin":
                    note_auth_failed(self.aid, known.get("message") or "It said it is not signed in.")
        self.state = "done"
        _LAST[self.aid] = {"ok": ok, "error": error[:300], "at": time.time()}
        if ok:
            clear_auth(self.aid)


def _remedy(text: str, aid: str, mode: str) -> dict | None:
    try:
        from .live import remedy
        return remedy.find("connect", text, adapter=aid, mode=mode)
    except Exception:                                    # noqa: BLE001
        return None


def _text(b) -> str:
    """A pipe's bytes as text (UTF-8, undecodable bytes replaced); a str passes through."""
    if b is None:
        return ""
    return b if isinstance(b, str) else b.decode("utf-8", errors="replace")


def start_test(cfg: dict, aid: str) -> TestJob:
    from .agents import ADAPTERS
    if aid not in ADAPTERS:
        raise ValueError(f"Unknown agent “{aid}”.")
    return TestJob(cfg, aid).start()


def test_job(jid: str) -> TestJob:
    j = _TESTS.get(jid)
    if j is None:
        raise KeyError(jid)
    return j
