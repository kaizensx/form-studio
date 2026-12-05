"""What FORM needs from an agent CLI to chat through it.

An adapter turns one message into a command line for a headless agent run, and turns the CLI's output stream into
FORM's own events, so the conversation store and the interface never see a vendor format:

    {"t": "start",  "model": "...", "session": "..."}          the CLI reported which model it resolved
    {"t": "text",   "text": "..."}                             a finished piece of the reply
    {"t": "tool",   "id": "...", "name": "render", "input": "view=sheet", "args": {"view": "sheet"}}
        ("args": the call's arguments whole. The engine keeps them beside the conversation, to match the call to a
        step of the plan and to run that one call again; they are never stored in the event.)
    {"t": "result", "id": "...", "ok": true, "image": false, "text": "...", "full": "..."}
    {"t": "end",    "cost_usd": 0.12 | None, "turns": 4, "session": "...", "error": None}
    {"t": "error",  "text": "..."}
    {"t": "live",   "live": {...} | None}                      not stored: what is being produced right now

Model names are never invented here: an adapter lists only what its CLI or the CLI's own files document, plus
"default" (no model flag: the CLI decides) and whatever id the user types.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

LIVE_TEXT_MAX = 24000

# The command line of an agent run carries flags and paths, never FORM's instructions or the person's message: on
# Windows an npm-installed CLI is a .cmd shim run through cmd.exe, which refuses a line over 8191 characters ("The
# input line is too long."), and CreateProcess stops at 32767. The text goes on stdin (Run.stdin) or into a file.
ARG_TEXT_MAX = 1000                               # the longest text argument an adapter puts on the command line
COMMAND_LINE_MAX_WINDOWS = 7000                   # below cmd.exe's 8191, with room for what a .cmd shim adds
COMMAND_LINE_MAX = 100_000                        # elsewhere (Linux caps one argument at 131072 bytes)


# Where agent CLIs' own Windows installers put the program, when that folder is not on PATH (yet): each entry is an
# environment variable and the folders under it. Shared by every agent; an adapter adds its own (Adapter.win_dirs).
WIN_DIRS: tuple = (
    ("USERPROFILE", ".local", "bin"),                  # the official Claude Code installer (claude.exe)
    ("APPDATA", "npm"),                                # npm install -g: <name>.cmd and <name>.ps1 shims
    ("LOCALAPPDATA", "Microsoft", "WinGet", "Links"),  # winget
    ("LOCALAPPDATA", "Microsoft", "WindowsApps"),
    ("USERPROFILE", "scoop", "shims"),                 # scoop, per user and global
    ("PROGRAMDATA", "scoop", "shims"),
    ("LOCALAPPDATA", "Volta", "bin"),
    ("LOCALAPPDATA", "pnpm"),
    ("USERPROFILE", ".bun", "bin"),
    ("PROGRAMFILES", "nodejs"),
)
# what Windows runs directly: never a .ps1 (CreateProcess cannot) nor an extensionless npm shim (a POSIX script)
WIN_EXTS = (".exe", ".cmd", ".bat", ".com")


def windows_candidates(name: str, extra: tuple = (), env: dict | None = None) -> list[str]:
    """The paths a Windows install of `name` may be at, in order: the adapter's own folders first, then WIN_DIRS,
    then %LOCALAPPDATA%\\Programs\\<name> (and its bin). Only built from the environment; nothing is checked here."""
    import ntpath
    env = os.environ if env is None else env
    out = []
    lp = env.get("LOCALAPPDATA")
    dirs = list(extra) + list(WIN_DIRS)
    if lp:
        dirs += [("LOCALAPPDATA", "Programs", name), ("LOCALAPPDATA", "Programs", name, "bin")]
    for d in dirs:
        root = env.get(d[0]) or (env.get("USERPROFILE") or str(Path.home()) if d[0] == "USERPROFILE" else None)
        if not root:
            continue
        folder = ntpath.join(root, *d[1:])
        for ext in WIN_EXTS:
            out.append(ntpath.join(folder, name + ext))
    return list(dict.fromkeys(out))


def find_cli(name: str, extra: tuple = (), platform: str | None = None, env: dict | None = None,
             isfile=None, which=None) -> str | None:
    """shutil.which, after this process got the PATH a terminal has (a desktop app starts with a minimal one). On
    Windows a hit that Windows cannot start (a .ps1, an extensionless shim) is replaced by its .exe or .cmd
    sibling, and when nothing is on PATH the folders the agents' own installers use are looked in (WIN_DIRS and the
    adapter's `extra`, e.g. %USERPROFILE%\\.qwen\\bin\\qwen\\qwen.exe for Qwen Code's installer)."""
    if not name:
        return None
    win = (platform or sys.platform).startswith("win")
    isfile = isfile or os.path.isfile
    if which is None:
        from .. import userpath
        try:
            userpath.widen_process_path()
        except Exception:                                    # noqa: BLE001 (detection must never fail on this)
            pass
        which = shutil.which
    hit = which(name)
    if not win:
        return hit
    if hit:
        root, ext = os.path.splitext(hit)
        if ext.lower() in WIN_EXTS:
            return hit
        for e in WIN_EXTS:                                   # qwen.ps1 or a bare `qwen` next to qwen.cmd
            if isfile(root + e):
                return root + e
    if any(sep in name for sep in ("\\", "/")):             # a full path the person set: only that one
        return None
    for c in windows_candidates(name, extra, env):
        if isfile(c):
            return c
    return None


# What a program that cannot start says: a .cmd shim whose package was removed ("Cannot find module"), cmd.exe for a
# program that is gone ("is not recognized"), a script whose interpreter is gone
_DEAD = ("cannot find module", "module_not_found", "is not recognized as an internal or external command",
         "the system cannot find the path specified", "the system cannot find the file specified",
         "no such file or directory", "bad interpreter", "enoent")
_LEFTOVER: dict = {}             # path → (signature, reason or "") : asked again only when the files change
_LEFTOVER_LOCK = threading.Lock()


def _shim_targets(path: str) -> list[str]:
    """The files a Windows .cmd/.bat launcher runs (npm's shims: "%dp0%\\node_modules\\pkg\\cli.js", Qwen Code's
    and other installers' launchers: "%~dp0\\..\\qwen-code\\cli.js"), resolved next to the launcher. Only paths with
    an extension count; none read: []."""
    import re
    if not path.lower().endswith((".cmd", ".bat")):
        return []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read(20000)
    except OSError:
        return []
    here = os.path.dirname(path)
    out = []
    for m in re.finditer(r'%(?:~dp0|dp0%)\\?([^"%\r\n]+?\.(?:js|mjs|cjs|exe|cmd|bat|ps1))\b', text, re.IGNORECASE):
        rel = m.group(1).replace("\\", os.sep).lstrip(os.sep)
        out.append(os.path.normpath(os.path.join(here, rel)))
    return list(dict.fromkeys(out))


def _signature(path: str) -> tuple:
    def st(p):
        try:
            s = os.stat(p)
            return (p, s.st_size, s.st_mtime_ns)
        except OSError:
            return (p, None)
    return (st(path), st(os.path.realpath(path)), tuple(st(t) for t in _shim_targets(path)))


def leftover(exe: str | None, probe: bool = True) -> str:
    """Why the program found at `exe` is not a working install: a file an uninstall left behind (a launcher whose
    package is gone, an empty file, a program that does not start or says a part of it is missing). "" when it works,
    or when nothing is known against it (a run that only took long is not a leftover). Asked once per state of its
    files: removing or installing anything that changes them asks again. probe=False: only what the files show."""
    if not exe or not os.path.isfile(exe):
        return ""
    sig = _signature(exe)
    with _LEFTOVER_LOCK:
        hit = _LEFTOVER.get(exe)
    if hit and hit[0] == sig and (hit[2] or not probe):
        return hit[1]
    why = ""
    targets = _shim_targets(exe)
    low = exe.replace("\\", "/").lower()
    if targets and not any(os.path.exists(t) for t in targets):
        why = f"it starts {targets[0]}, which is no longer there"
    elif sig[0][1] == 0 and "/windowsapps/" not in low:        # an app alias in WindowsApps is a 0-byte link that works
        why = "it is an empty file"
    elif probe:
        try:
            r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL,
                               encoding="utf-8", errors="replace", cwd=os.path.dirname(exe) or None,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            said = ((r.stdout or "") + (r.stderr or "")).strip()
            if r.returncode != 0 and any(k in said.lower() for k in _DEAD):
                why = "it does not start: " + said.splitlines()[0][:200]
        except subprocess.TimeoutExpired:
            pass                                              # slow is not gone
        except OSError as e:
            why = f"it does not start ({e.strerror or e})"
    with _LEFTOVER_LOCK:
        _LEFTOVER[exe] = (sig, why, probe)
    return why


def leftover_removal(exe: str, platform: str | None = None) -> dict:
    """The command that deletes a leftover launcher (and the PowerShell twin npm leaves beside a .cmd shim), for the
    shell of this system: {"commands": [...], "shell": ...}."""
    win = (platform or sys.platform).startswith("win")
    files = [exe]
    root, ext = os.path.splitext(exe)
    if ext.lower() == ".cmd":
        files += [p for p in (root + ".ps1", root) if os.path.isfile(p)]
    if win:
        return {"commands": [f'Remove-Item -Force "{f}"' for f in files], "shell": "PowerShell"}
    import shlex
    return {"commands": ["rm -f " + " ".join(shlex.quote(f) for f in files)], "shell": "a terminal"}


def forget_leftovers() -> None:
    """Ask every program again (Settings › Agents opening, Look again)."""
    with _LEFTOVER_LOCK:
        _LEFTOVER.clear()


def shown_command(cmd: list) -> str:
    """A command line as a person would type it, for messages (never holds a prompt: that goes on stdin)."""
    if os.name == "nt":
        return subprocess.list2cmdline([str(c) for c in cmd])
    import shlex
    return shlex.join([str(c) for c in cmd])


@dataclass
class Run:
    """One message to one agent."""
    message: str                                  # the prompt, attachment notes included
    system: str = ""                              # FORM's standing instructions
    turn: str = ""                                # what this message adds to them (the beauty protocol): a CLI with
    #                                               no system-prompt option gets it with every message, not only the first
    model: str = ""                               # "" or "default": let the CLI choose
    effort: str = ""                              # "" = the CLI's default
    session: str | None = None                    # the CLI's own session id, to continue it
    cwd: Path = Path(".")                         # the conversation's folder; the only folder the agent may read
    scratch: Path = Path(".")                     # temporary folder for config files, removed after the run
    mcp: dict = field(default_factory=dict)       # {"command": str, "args": [...], "env": {...}} for FORM's MCP server
    web: bool = True
    budget_usd: float = 3.0
    images: list = field(default_factory=list)    # absolute paths of attached images
    files: list = field(default_factory=list)     # absolute paths of every attachment the agent may read
    tool_timeout_s: float = 1200.0                # how long one MCP tool call may take (ask_user waits for a person)
    quiet_limit_s: float = 1200.0                 # how long the model may stay silent (no byte, no event) before the
    #                                               run is stopped as stuck ([chat] quiet_limit_s; 0 = never)
    tool_search: str = "auto"                     # Claude Code: "auto" (tools may be deferred behind ToolSearch) or "false"
    extra_tools: list = field(default_factory=list)   # permission rules beyond FORM's tools, e.g. "Write(//dir/**)";
    #                                               only the benchmark harness sets them (form/bench/cadbench.py)
    permission_mode: str = ""                     # the CLI's permission mode ("acceptEdits"); only the bench sets it
    sandboxed: bool = False                       # the run is inside a container that is its sandbox (the bench's
    #                                               task environment): the CLI's own tools are left as they come
    cli_help: str = ""                            # the CLI's --help text when the CLI is not on this machine (in a container)
    stdin: str | None = None                      # set by Adapter.command(): text the CLI reads on stdin (the
    #                                               prompt); chat writes it and closes stdin. None: stdin is empty


def opening(run: Run) -> str:
    """The prompt of a CLI with no system-prompt option: FORM's standing instructions open the first message of a
    session; a resumed session already has them, and gets only what this message adds (run.turn)."""
    if run.session or not run.system:
        # a resumed session has the standing instructions from its first message, but not what this message adds
        return (run.turn.strip() + "\n\n" + run.message) if run.session and run.turn.strip() else run.message
    return run.system + "\n\n" + run.message


class CommandTooLong(ValueError):
    """A command line longer than this system takes. Raised before the process starts, so the person reads what
    happened instead of cmd.exe's "The input line is too long."."""

    def __init__(self, label: str, length: int, limit: int):
        self.length, self.limit = length, limit
        super().__init__(f"The command line for {label} would be {length:,} characters, more than the {limit:,} this "
                         f"system allows, so it was not started. Shorten the message or attach long text as a file.")


def feed_stdin(proc: subprocess.Popen, text: str | None) -> threading.Thread | None:
    """Write a run's stdin text (Run.stdin) to a process started with stdin=PIPE, then close stdin, so the CLI sees
    the end of its input. In a thread: a pipe holds a few KB, and the caller is reading the process's output."""
    if text is None or proc.stdin is None:
        return None

    def write():
        try:
            raw = getattr(proc.stdin, "buffer", None)   # text mode: write UTF-8 bytes as they are (no \r\n on Windows)
            if raw is not None:
                raw.write(text.encode("utf-8"))
                raw.flush()
            else:
                proc.stdin.write(text)
                proc.stdin.flush()
        except (OSError, ValueError):               # the process ended or closed its stdin before reading it all
            pass
        finally:
            try:
                proc.stdin.close()
            except (OSError, ValueError):
                pass
    t = threading.Thread(target=write, daemon=True, name="form-agent-stdin")
    t.start()
    return t


_POPEN = subprocess.Popen       # the real class, kept: a test that patches subprocess.Popen hands stop_tree a stand-in


def own_group() -> dict:
    """Popen keyword arguments that start an agent CLI in its own process group (POSIX), so stop_tree() also ends
    every process the CLI started. On Windows stop_tree() ends the tree with taskkill instead."""
    return {} if os.name == "nt" else {"start_new_session": True}


def stop_tree(proc, grace: float = 5.0) -> None:
    """End an agent run and every process it started. On Windows an npm-installed CLI is cmd.exe running a .cmd shim;
    terminating cmd.exe leaves node.exe running with the output pipe open, so the tree goes with `taskkill /T /F`
    (as MCPClient.kill does). On POSIX the CLI's process group gets SIGTERM, then SIGKILL after `grace` seconds.
    Anything that is not a started process (the API agents' Control) is asked to terminate(). Never raises."""
    if not isinstance(proc, _POPEN):
        try:
            (getattr(proc, "terminate", None) or getattr(proc, "kill"))()
        except Exception:                                    # noqa: BLE001
            pass
        return
    if proc.poll() is not None:
        return
    group = False
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=15,
                           stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            import signal
            try:
                group = os.getpgid(proc.pid) == proc.pid         # started with own_group(): it leads its group
            except OSError:
                group = False
            if group:
                os.killpg(proc.pid, signal.SIGTERM)
            else:
                proc.terminate()
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.wait(timeout=grace)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        if group:
            import signal
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except OSError:
        pass
    try:
        proc.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        pass


def command_line_length(cmd: list[str]) -> int:
    """How long the command line is: on Windows as CreateProcess (and cmd.exe for a .cmd shim) receives it."""
    if os.name == "nt":
        return len(subprocess.list2cmdline([str(c) for c in cmd]))
    return sum(len(str(c)) + 1 for c in cmd)


def check_command_line(cmd: list[str], label: str = "the agent") -> None:
    """Raise CommandTooLong when the command line would be refused (or cut) by this system."""
    limit = COMMAND_LINE_MAX_WINDOWS if os.name == "nt" else COMMAND_LINE_MAX
    n = command_line_length(cmd)
    if n > limit:
        raise CommandTooLong(label, n, limit)


class Parser:
    """Feed it the CLI's stdout one line at a time; it returns FORM events."""

    def feed(self, line: str) -> list[dict]:
        raise NotImplementedError

    def finish(self) -> list[dict]:
        """Called once the CLI's output has ended: events still owed (for CLIs without a final event)."""
        return []

    def silence_limit(self) -> float | None:
        """Seconds the CLI's output may stay silent at this point of the run before Form Studio stops it as stuck
        (form/chat.py _stall_watch), or None: no limit. Only a parser that overrides this gets a watch."""
        return None


class Adapter:
    id = ""
    label = ""
    cli = ""                      # default command name
    install_hint = ""
    # the model a new conversation asks for when the person chose none ([chat] model unset): "" = the agent's own default
    best_model = ""
    verified = ""                 # how this adapter was checked; shown as it is
    images = False                # the CLI takes images as input
    cost = False                  # the CLI reports cost in money
    web_tool = False              # the adapter passes web search and fetch to its agent when chat allows the web
    inline = False                # True: runs inside Form Studio (an API agent), no CLI process
    kind = "cli"
    sandbox = ""                  # what this agent can and cannot do in a Form Studio run, said in its instructions
    mcp_instructions = False      # the agent shows the form MCP server's instructions to the model (else the prompt does)
    # the host the agent talks to ("api.example.com" or "host:port"): after a network error Form Studio waits until a
    # TCP connection to it opens before it resumes (form/chat.py _online). "" : no test, the next try is the test.
    network_host = ""
    # which of Form Studio's MCP tools the agent is offered up front (form/mcp_toolsets.py): "core" (the core, then
    # load_tools(pack) as the work needs) for agents that get every listed tool on every request; "all" for one with
    # its own tool search. [chat] <id>_toolset (or toolset, for every agent) in studio.toml overrides it.
    toolset = "core"
    # Windows folders this agent's own installer uses, as (environment variable, folder, ...) tuples: looked in when
    # the program is not on PATH (base.find_cli). The shared ones (npm, winget, scoop, ~/.local/bin) are in WIN_DIRS.
    win_dirs: tuple = ()

    # -- discovery -----------------------------------------------------------
    def executable(self, cfg: dict) -> str | None:
        c = cfg.get("chat", {})
        name = c.get(f"{self.id}_cli") or (c.get("cli") if self.id == "claude" else None) or self.cli
        return find_cli(name, self.win_dirs)

    def models(self, cfg: dict, exe: str | None) -> list[dict]:
        """[{id, label, note, efforts?}] . The first entry is always the CLI's own default."""
        return [{"id": "default", "label": "Default", "note": f"Whatever {self.label} is set to use"}]

    def efforts(self, cfg: dict, exe: str | None) -> list[str]:
        return []

    def status(self, cfg: dict) -> dict:
        exe = self.executable(cfg)
        # what an uninstall left behind is not an install: a launcher whose package is gone, a program that does
        # not start. The row then says Not installed, names the file and how to delete it (a Windows user removed
        # Claude Code and it still read as installed, waiting for a sign-in)
        dead = leftover(exe) if exe else ""
        out = {"id": self.id, "label": self.label, "available": bool(exe) and not dead, "cli": None if dead else exe,
               "why": None, "images": self.images, "reports_cost": self.cost, "verified": self.verified, "kind": "cli",
               "reach": {"kernel": True, "web": bool(self.web_tool), "files": True}}
        if dead:
            out["leftover"] = {"path": exe, "why": dead}
            out["why"] = f"Not installed: {exe} is left over from an uninstall ({dead}). Delete it, or install again."
            out["uninstall"] = leftover_removal(exe)
        if not exe or dead:
            out["why"] = out["why"] or self.install_hint
            out["models"], out["efforts"] = [], []
            return out
        try:
            out["signin"] = self.signin(cfg, exe)
        except Exception:                                         # never let a sign-in probe break the list
            out["signin"] = None
        try:                                                      # how to remove it again (never done by Form Studio)
            from ..installer import uninstall_hint
            out["uninstall"] = uninstall_hint(self.id, exe)
        except Exception:                                         # noqa: BLE001
            out["uninstall"] = None
        try:                                                      # its last run said it is not signed in: not ready
            from ..connect import auth_failed
            bad = auth_failed(self.id)
        except Exception:                                         # noqa: BLE001
            bad = None
        if bad:
            out["signin"] = {"signed_in": False, "how": bad["text"]}
            out["available"], out["why"] = False, bad["text"] + " Press Sign in, then Test."
        try:
            out["models"], out["efforts"] = self.models(cfg, exe), self.efforts(cfg, exe)
        except Exception as e:                                    # a broken CLI must not break the app
            out["models"], out["efforts"] = Adapter.models(self, cfg, exe), []
            out["why"] = f"Could not read the model list ({type(e).__name__}); Default and a custom id still work."
        return out

    # -- one run -------------------------------------------------------------
    def command(self, run: Run, exe: str) -> list[str]:
        """The command line for one run. Long text (FORM's instructions, the message) never goes on it: set
        run.stdin for the CLI to read, or write a file in run.scratch and pass its path."""
        raise NotImplementedError

    def parser(self) -> Parser:
        raise NotImplementedError

    def explain(self, error: str) -> dict | None:
        """A known failure of this CLI, in plain words with what to do in FORM: {"message", "hint"}. None: show it as is."""
        return None

    def run_env(self, run: Run) -> dict:
        """Extra environment variables for this run's process (on top of the user's own)."""
        return {}

    def resolve_model(self, session: str | None) -> str | None:
        """The model id a finished run used, for CLIs whose stream does not say it (read from the CLI's own files)."""
        return None

    def model_label(self, model_id: str | None) -> str:
        from .models import pretty
        return pretty(model_id)

    def signin(self, cfg: dict, exe: str) -> dict | None:
        """{"signed_in": True | False | None, "how": "..."} without a prompt or a network call; None: not checked."""
        return None

    def resume_failed(self, stderr: str, events: list[dict]) -> bool:
        """True when the run died because the CLI no longer has the session (FORM then retries without it)."""
        s = (stderr or "").lower()
        return any(k in s for k in RESUME_FAILED)


# What a CLI says when the session it was asked to resume is gone. Gemini CLI 0.68.0 (and Qwen Code, its fork):
# "Error resuming session: No previous sessions found for this project." (exit code 42).
RESUME_FAILED = ("no conversation found", "session not found", "no session", "no rollout found", "could not find session",
                 "no saved session", "no previous sessions", "error resuming session", "invalid session")


# ---- shared helpers ------------------------------------------------------------------------------------------------

def short(obj, n: int = 220) -> str:
    """A tool call's arguments on one line; design source is summarised, never shown in full."""
    if not obj:
        return ""
    if isinstance(obj, dict):
        parts = []
        for k, v in obj.items():
            if k == "source":
                parts.append(f"source=<{len(str(v).splitlines())} lines>")
            else:
                parts.append(f"{k}={json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v}")
        s = " ".join(parts)
    else:
        s = str(obj)
    return s if len(s) <= n else s[: n - 1] + "…"


def tool_name(name: str) -> str:
    """FORM's tools without the MCP prefix each CLI adds (mcp__form__render, form.render, form__render)."""
    for p in ("mcp__form__", "form__", "form."):
        if name.startswith(p):
            return name[len(p):]
    return name


def help_text(exe: str, *args: str, timeout: float = 10) -> str:
    """`<cli> --help`, cached per executable for the life of the process."""
    key = (exe, args)
    if key not in _HELP:
        try:
            r = subprocess.run([exe, *args, "--help"], capture_output=True, text=True, timeout=timeout,
                               stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace")
            _HELP[key] = (r.stdout or "") + (r.stderr or "")
        except (OSError, subprocess.SubprocessError):
            _HELP[key] = ""
    return _HELP[key]


_HELP: dict = {}


def read_json(path: Path) -> dict:
    """A CLI's own JSON settings file, or {} (missing, unreadable or not an object). Only read, never written."""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def setting(d: dict, *path):
    """d["a"]["b"] for setting(d, "a", "b"); a plain string at the first key also counts (older settings shapes)."""
    cur = d
    for i, k in enumerate(path):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
        if isinstance(cur, str) and i < len(path) - 1:
            return cur or None
    return cur if isinstance(cur, str) and cur else None
