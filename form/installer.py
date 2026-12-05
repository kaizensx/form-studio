"""Everything FORM uses, and how to get it: one registry, driven by the app, the CLI and MCP.

Each entry says what it is, why FORM wants it, whether it is required / recommended / optional, how it is
detected, and the install methods for each operating system in the order they are tried. An install is a
background job: the exact commands are shown first, their output is streamed line by line, the job can be
cancelled, it stops after a timeout, and the item is detected again afterwards. Nothing is ever installed
unless the user asked for that item (a tick and a button in the app, `form install <id>`, or
`install_software(id, confirm=True)` over MCP).

FORM never asks for a password. A method that needs administrator rights (sudo) is listed, skipped, and
explained; the next method is used instead, or the official download page is offered.

    form install --list                 the registry as JSON, with what was found on this computer
    form install <id> [--dry-run]       show the commands, ask, run them, check again
    form install <id> --yes             the same without the question
    form setup --yes                    everything marked recommended, without questions

Development switches (screenshots and tests; they install nothing):
    FORM_INSTALL_FAKE=<seconds>         every install command is replaced by a harmless stand-in that prints
                                        a few lines for that long. The log says so on its first line.
    FORM_SETUP_PRETEND_MISSING=a,b      report these registry ids as not installed (e.g. claude,slicer.bambu)
    FORM_INSTALL_FAKE_FAIL=a,b          with FORM_INSTALL_FAKE: these ids fail their install (screenshots of a failure)
    FORM_INSTALL_MOCK_DOWNLOADS=1       downloads Form Studio makes itself (the CADEvolve corpus) are served from a
                                        small local stand-in instead of the network; the result says so

Optional engines that need Python libraries the packaged app does not carry (CAD-Recode, CADFit) are installed as an
environment of their own (form/engines.py): a pinned uv, checked by SHA-256, makes <data>/.engines/<id> with Python
3.12 and pinned libraries, and the engine runs out of process with that interpreter. A failed install leaves
nothing behind.
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .isolation import host_home
from typing import Callable

CLAUDE_DOCS = "https://code.claude.com/docs/en/setup"       # the official install page (docs.claude.com redirects here)
AGY_DOCS = "https://antigravity.google/docs/getting-started?tab=cli"      # Antigravity CLI: install per OS
QWEN_ASSETS = "https://qwen-code-assets.oss-cn-hangzhou.aliyuncs.com/installation"   # Qwen Code's standalone installers
MCP_DOCS = "https://github.com/kaizensx/form-studio/blob/main/docs/MCP.md"   # adding Form Studio's tools to an agent by hand
PARTS_PINS = ("bd_warehouse==0.4.0", "py_gearworks==0.0.24")  # the same pins as the [parts] extra in pyproject.toml
KERNEL_PIN = "build123d==0.13.0"
DEFAULT_TIMEOUT_S = 1800
LEVELS = ("required", "recommended", "optional")
# 3D printing is optional and comes last: Form Studio is for making things; printing is one way to make them
GROUPS = [("engine", "Form Studio itself"), ("ai", "Claude Code"), ("agents", "Other agent apps"),
          ("cad", "CAD and 3D apps"), ("slicer", "3D printing (optional)")]
# group → the capability (form/capabilities.py) a registry item belongs to, unless it names its own
CAPABILITY_OF_GROUP = {"engine": "core", "slicer": "print", "ai": "agent", "agents": "agent", "form": "core"}
CAPABILITY_OF_ID = {"parts": "parts", "blender": "render", "freecad": "exchange", "openscad": "exchange", "kicad": "exchange",
                    "freerouting": "exchange",
                    "recon.learned": "mesh", "recon.cadfit": "mesh", "exemplars.cadevolve": "core",
                    "exemplars.library": "core", "exemplars.library.study": "core",
                    "game.coacd": "render", "fea": "core", "robot.mujoco": "exchange"}


# ---- model --------------------------------------------------------------------------------------------------------

@dataclass
class Method:
    """One way to install something. kind: command | action | open | bundled."""
    id: str
    label: str
    kind: str = "command"
    commands: list[str] = field(default_factory=list)    # shown to the user exactly, then run in order
    url: str = ""                                         # kind "open": the official download page
    needs: tuple[str, ...] = ()                           # programs that must be on PATH for this method
    elevation: bool = False                               # needs sudo/admin: never run by FORM
    note: str = ""
    action: Callable[..., str] | None = None              # kind "action": a file edit or a download; returns what it did
    streams: bool = False                                 # the action takes the job's runner (say, run, cancelled)
    available: bool = True
    reason: str = ""

    def public(self) -> dict:
        return {"id": self.id, "label": self.label, "kind": self.kind, "commands": list(self.commands), "url": self.url,
                "note": self.note, "elevation": self.elevation, "available": self.available, "reason": self.reason}


@dataclass
class Found:
    status: str                 # ok | missing | warn | info   (info: does not apply here, nothing to install)
    detail: str = ""
    version: str = ""
    path: str = ""


@dataclass
class Software:
    id: str
    label: str
    why: str
    level: str                  # required | recommended | optional
    group: str
    detect: Callable[[dict, dict], Found]
    methods: Callable[[str, dict], list[Method]]          # (platform, ctx) → methods in the order they are tried
    size: str = ""
    homepage: str = ""
    one_of: str = ""            # a family where one installed member is enough (slicers)
    needs: tuple[str, ...] = () # registry ids that must be installed first
    capability: str = ""        # what it is for (form/capabilities.py: core, parts, render, exchange, print) or "agent"
    licence: str = ""           # shown before anything is downloaded when it is not Form Studio's own (e.g. model weights)
    licence_url: str = ""
    noncommercial: bool = False # the app asks for the licence to be accepted (one line, then Install) before downloading
    about: str = ""             # Settings › Modules's card: what it does for the person and when they would want it
    gives: str = ""             # the card's one line "What this gives you"
    by_hand_ok: bool = True     # False: only Form Studio can install it (data it downloads and checks itself); a failed
                                # install ends with its reason and Retry, never "download it from its page"

    def __post_init__(self):
        if not self.capability:
            self.capability = CAPABILITY_OF_ID.get(self.id) or CAPABILITY_OF_GROUP.get(self.group, "")


def platform_key(p: str | None = None) -> str:
    p = p or sys.platform
    return "darwin" if p == "darwin" else "windows" if p.startswith("win") else "linux"


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _q(path: str, platform: str | None = None) -> str:
    """Quote one argument for the shell the command will run in (cmd.exe on Windows, sh elsewhere)."""
    if platform_key(platform) == "windows":
        return f'"{path}"' if re.search(r'[\s&()^%!"]', path) or not path else path
    return shlex.quote(path)


def user_bin() -> Path:
    """Where the official Claude Code installer puts `claude` (all platforms)."""
    return Path.home() / ".local" / "bin"


def ensure_user_bin_on_path() -> None:
    """Desktop apps often start without ~/.local/bin on PATH; a just-installed `claude` lives there."""
    d = str(user_bin())
    parts = os.environ.get("PATH", "").split(os.pathsep)
    if d not in parts and Path(d).is_dir():
        os.environ["PATH"] = os.pathsep.join([d] + [p for p in parts if p])


def _same_dir(a: Path | str | None, b: Path | str | None) -> bool:
    if not a or not b:
        return False
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return str(a) == str(b)


def path_note(exe: str, command: str) -> str:
    """What a row says when `exe` lives in a folder the person's terminal may not have on PATH: ~/.local/bin (the
    official Claude Code installer, and other publishers' install scripts) or npm's global folder (Codex, Gemini CLI
    and the other npm CLIs). On Windows the folder is added to the user PATH (form/userpath.py); on macOS and Linux
    the row says the one line that adds it. "" when nothing needs saying."""
    from . import userpath
    folder = Path(exe).parent
    if not (_same_dir(folder, user_bin()) or _same_dir(folder, userpath.npm_bin())):
        return ""
    try:
        return userpath.note(str(folder), f"`{command}`")
    except Exception:                                    # noqa: BLE001 (a PATH check must never break detection)
        return ""


def _pretend_missing(sid: str) -> bool:
    ids = [x.strip() for x in os.environ.get("FORM_SETUP_PRETEND_MISSING", "").split(",") if x.strip()]
    return sid in ids


def _run(cmd: list[str], timeout: float = 20) -> tuple[int, str]:
    from .procs import run_bounded            # the timeout holds on Windows too (an npm .cmd wrapper and its node)
    try:
        r = run_bounded(cmd, timeout=timeout, encoding="utf-8", errors="replace", cwd=tempfile.gettempdir())
        return r.returncode, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.SubprocessError) as e:
        return 127, str(e)


# ---- detection ----------------------------------------------------------------------------------------------------

def find_claude(cfg: dict | None = None) -> str | None:
    cli = ((cfg or {}).get("chat") or {}).get("cli") or "claude"
    hit = shutil.which(cli)
    if hit:
        return hit
    names = ("claude.exe", "claude.cmd", "claude") if platform_key() == "windows" else ("claude",)
    for d in (user_bin(), Path.home() / ".claude" / "local"):
        for n in names:
            if (d / n).is_file():
                return str(d / n)
    return None


def claude_auth(cfg: dict | None = None, exe: str | None = None) -> dict:
    """Is Claude Code signed in? Asks the CLI (`claude auth status --json`). Account details are not passed on:
    only whether it is signed in and how (subscription or API)."""
    exe = exe or find_claude(cfg)
    if not exe:
        return {"installed": False, "signed_in": False, "method": "", "plan": "", "detail": "Claude Code is not installed."}
    code, out = _run([exe, "auth", "status", "--json"], timeout=30)
    try:
        d = json.loads(out[out.index("{"):out.rindex("}") + 1])
    except ValueError:
        return {"installed": True, "signed_in": False, "method": "", "plan": "", "unknown": True,
                "detail": "This Claude Code version did not report its sign-in state (`claude auth status`). "
                          "Update Claude Code, or send a chat message to find out."}
    on = bool(d.get("loggedIn"))
    how = {"claude.ai": "Claude subscription", "console": "Anthropic Console (API billing)"}.get(str(d.get("authMethod")), str(d.get("authMethod") or ""))
    plan_name = str(d.get("subscriptionType") or "")
    return {"installed": True, "signed_in": on, "method": how, "plan": plan_name,
            "detail": ("Signed in" + (f" · {how}" if how else "") + (f" ({plan_name})" if plan_name else "")) if on
                      else "Not signed in. Claude Code needs your Claude account to answer in chat."}


# importlib.invalidate_caches() is not safe to run from two threads at once: it walks a snapshot of
# sys.path_importer_cache and deletes entries from it, so the second caller raises KeyError on an entry the first
# already deleted. The app's engine answers each request on its own thread, and opening Settings asks for the survey
# and the capabilities (another survey) together; the KeyError made the standard parts row "Could not check", shown as
# "Not installed" with Get it, while the CLI (one thread) said "included in this app". Every look-up of a library goes
# through here, one at a time.
_FIND_LOCK = threading.Lock()


def missing_modules(names) -> list[str]:
    """The top-level modules among `names` this Python cannot import. A source checkout first forgets what the import
    system cached (a library installed with pip a moment ago is found); a packaged app cannot gain libraries while it
    runs, so it only looks."""
    with _FIND_LOCK:
        if not frozen():
            importlib.invalidate_caches()
        return [m for m in names if importlib.util.find_spec(m) is None]


def _d_kernel(cfg, ctx) -> Found:
    have = not missing_modules(("build123d", "OCP"))
    if have:
        return Found("ok", "The CAD kernel is " + ("included in this app" if frozen() else "installed"))
    return Found("missing", "The CAD kernel was not found in Form Studio's Python environment")


def _d_data(cfg, ctx) -> Found:
    d = Path(cfg["data"]["dir"])
    try:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / f".write-test-{secrets.token_hex(4)}"    # unique: several checks may run at once
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return Found("ok", str(d), path=str(d))
    except OSError as e:
        return Found("missing", f"{d} is not writable: {e}", path=str(d))


def _d_parts(cfg, ctx) -> Found:
    missing = missing_modules(("bd_warehouse", "py_gearworks"))
    if not missing:
        return Found("ok", "The standard parts are " + ("included in this app" if frozen() else "installed"))
    if frozen():
        return Found("warn", "This build of Form Studio was packaged without the standard parts.")
    return Found("missing", "Not installed. Screws, threads, bearings and gears from the standard-parts "
                            "library need them; everything else works.")


def _d_claude(cfg, ctx) -> Found:
    exe = find_claude(cfg)
    if not exe:
        return Found("missing", "Not found. Chat can run Claude Code on your own account, or any other agent you choose.")
    from .agents.base import leftover
    dead = leftover(exe)
    if dead:                                         # what an uninstall left behind is not an install
        return Found("missing", f"Not installed: {exe} is left over from an uninstall ({dead}).")
    code, out = _run([exe, "--version"], timeout=20)
    v = out.splitlines()[0].strip() if code == 0 and out else ""
    note = path_note(exe, "claude")
    return Found("ok", (v or "installed") + f" · {exe}" + (f". {note}" if note else ""), version=v, path=exe)


def _d_signin(cfg, ctx) -> Found:
    a = ctx.get("auth") or claude_auth(cfg)
    ctx["auth"] = a
    if not a["installed"]:
        return Found("info", "Install Claude Code first.")
    if a.get("unknown"):
        return Found("warn", a["detail"])
    return Found("ok" if a["signed_in"] else "missing", a["detail"])


def _d_slicer(kind: str):
    def detect(cfg, ctx) -> Found:
        from . import slicer
        a = slicer.adapter(kind)
        try:
            app = a.find_app(cfg)
        except Exception as e:
            return Found("warn", f"Could not check: {e}")
        if not app:
            return Found("missing", "Not installed.")
        try:
            v = slicer.version(app, kind)
        except Exception:
            v = ""
        return Found("ok", (v or "installed") + f" · {app}", version=v, path=app)
    return detect


def _d_openscad(cfg, ctx) -> Found:
    from . import cad_bridges
    exe = cad_bridges.find_openscad(cfg)
    if not exe:
        return Found("missing", "Not installed. Only designs written in OpenSCAD need it.")
    v = cad_bridges.version(exe)
    return Found("ok", f"{v} · {exe}", version=v, path=exe)


def _d_freecad(cfg, ctx) -> Found:
    from . import cad_bridges
    exe = cad_bridges.find_freecad(cfg)
    if not exe:
        return Found("missing", "Not installed. Only “Open in FreeCAD” and the STEP re-import check need it.")
    return Found("ok", f"FreeCADCmd · {exe}", path=exe)


def _d_kicad(cfg, ctx) -> Found:
    from .board import kicad_cli
    exe = kicad_cli.find(cfg)
    if not exe:
        return Found("missing", "Not installed. Only the board design-rule and electrical-rule checks and board fab files need it; "
                                "boards are read and enclosures checked without it.")
    v = kicad_cli.version(exe)
    return Found("ok", f"{v} · {exe}", version=v, path=exe)


def _d_freerouting(cfg, ctx) -> Found:
    from .board import specctra
    exe = specctra.find(cfg)
    if not exe:
        return Found("missing", "Not installed, or its path is not set in [cad] freerouting. Form Studio routes boards "
                                "with its own router without it.")
    return Found("ok", f"Installed · {exe}", path=exe)


def _d_blender(cfg, ctx) -> Found:
    from . import use
    from .adapters import blender as bl
    b = bl.resolve(cfg) if use.on("blender", cfg) else bl.probe(cfg)    # installed is one thing, used another
    if b["available"]:
        return Found("ok", f"Blender {b['version']} · {b['app']}", version=b["version"], path=b["app"])
    return Found("warn" if b["app"] else "missing", ("Not installed. " if not b["app"] else b["reason"] + " ") +
                 "Only illustrative renders need it.")


def _agents(ctx) -> dict:
    if "agents" not in ctx:
        from . import setup
        try:
            ctx["agents"] = {i.id: i for i in setup.agent_items()}
        except Exception:
            ctx["agents"] = {}
    return ctx["agents"]


def _d_agent(aid: str, name: str):
    def detect(cfg, ctx) -> Found:
        it = _agents(ctx).get(aid)
        if it is None:
            return Found("info", f"{name} was not found on this computer.")
        return Found(it.status, it.detail)
    return detect


# ---- install methods ----------------------------------------------------------------------------------------------

def _open(url: str, label: str = "Open the official download page") -> Method:
    return Method("download", label, kind="open", url=url)


def _app_methods(brew: str, winget: str, flatpak: str, url: str, apt: str = ""):
    """The usual desktop-app pattern: Homebrew cask on macOS, winget on Windows, Flathub on Linux, else the download page."""
    def methods(platform: str, ctx: dict) -> list[Method]:
        out: list[Method] = []
        if platform == "darwin" and brew:
            out.append(Method("brew", "Homebrew", commands=[f"brew install --cask {brew}"], needs=("brew",)))
        if platform == "windows" and winget:
            out.append(Method("winget", "winget", needs=("winget",),
                              commands=[f"winget install --id {winget} -e --accept-package-agreements --accept-source-agreements"],
                              note="Windows may show its own permission prompt."))
        if platform == "linux":
            if flatpak:
                out.append(Method("flatpak", "Flathub", commands=[f"flatpak install -y flathub {flatpak}"], needs=("flatpak",),
                                  note="Flatpak apps start with `flatpak run`; Form Studio looks for the exported launcher."))
            if apt:
                out.append(Method("apt", "apt", commands=[f"sudo apt-get install -y {apt}"], needs=("apt-get",), elevation=True))
        out.append(_open(url))
        return out
    return methods


def _m_kernel(platform, ctx) -> list[Method]:
    if frozen():
        return [Method("bundled", "Included in the app", kind="bundled",
                       note="If it is missing, this copy is damaged: download Form Studio again."),
                _open("https://github.com/kaizensx/form-studio/releases", "Download Form Studio again")]
    return [Method("uv", "uv", commands=[f"uv pip install --python {_q(sys.executable, platform)} {KERNEL_PIN}"], needs=("uv",)),
            Method("pip", "pip", commands=[f"{_q(sys.executable, platform)} -m pip install {KERNEL_PIN}"], needs=("#pip",))]


def _m_data(platform, ctx) -> list[Method]:
    return [Method("choose", "Choose another folder", kind="bundled",
                   note="Change the project folder under Settings, General (or `form config set data.dir <folder>`).")]


def _m_parts(platform, ctx) -> list[Method]:
    if frozen():
        return [Method("bundled", "Included in the app", kind="bundled",
                       note="A packaged Form Studio cannot add Python libraries to itself. Download a build that includes them."),
                _open("https://github.com/kaizensx/form-studio/releases", "Download Form Studio again")]
    pins = " ".join(PARTS_PINS)
    return [Method("uv", "uv", commands=[f"uv pip install --python {_q(sys.executable, platform)} {pins}"], needs=("uv",)),
            Method("pip", "pip", commands=[f"{_q(sys.executable, platform)} -m pip install {pins}"], needs=("#pip",))]


def ps_command(url: str) -> str:
    """A publisher's PowerShell installer as its page gives it (`irm <url> | iex`), started so it runs from any shell:
    Form Studio runs install commands through cmd.exe, and the execution policy of the person's PowerShell does not
    stop a script that is read and run in memory. (Antigravity's CMD installer refuses to start when its own command
    line holds & or |, which the one-line `curl … && install.cmd` always does in cmd /c: it failed at once on Windows.)"""
    return f'powershell -NoProfile -ExecutionPolicy Bypass -Command "irm {url} | iex"'


def _m_ps(url: str, mid: str = "script", note: str = "") -> Method:
    return Method(mid, "Official installer (PowerShell)", commands=[ps_command(url)], needs=("powershell",),
                  note=(note + " " if note else "") + "It installs for this user; no administrator rights needed.")


def _m_claude(platform, ctx) -> list[Method]:
    # The commands on the official setup page (CLAUDE_DOCS), unchanged.
    if platform == "windows":
        return [_m_ps("https://claude.ai/install.ps1", "native", "Anthropic's installer for Windows."),
                Method("winget", "winget", commands=["winget install Anthropic.ClaudeCode"], needs=("winget",)),
                _open(CLAUDE_DOCS, "Open the install guide")]
    out = [Method("native", "Official installer", commands=["curl -fsSL https://claude.ai/install.sh | bash"],
                  needs=("curl", "bash"), note="Anthropic's installer. It installs into your home folder; no password needed.")]
    if platform == "darwin":
        out.append(Method("brew", "Homebrew", commands=["brew install --cask claude-code"], needs=("brew",)))
    out.append(_open(CLAUDE_DOCS, "Open the install guide"))
    return out


def _m_signin(platform, ctx) -> list[Method]:
    return [Method("login", "Sign in with your browser", kind="login", commands=["claude auth login"],
                   note="Form Studio runs this in the background and shows the sign-in link. Your password goes to "
                        "Anthropic's page in your browser, never to Form Studio.")]


def _m_agent(aid: str):
    def methods(platform, ctx) -> list[Method]:
        it = _agents(ctx).get(aid)
        docs = _open(MCP_DOCS, "How to add Form Studio's tools by hand")
        if it is None or it.fix is None:
            return [docs]
        f = it.fix
        if f.action:
            return [Method("edit", f.summary, kind="action", action=f.action,
                           note="Edits that file directly. A backup copy is saved next to it first."), docs]
        return [Method("register", f.summary, commands=list(f.commands), note=f.note), docs]
    return methods


def by_hand(sw: Software, platform: str | None = None, ctx: dict | None = None) -> list[str]:
    """What the person runs (or adds) themselves when Form Studio could not register its tools with an agent: the
    same commands Form Studio ran, with this installation's path, quoted for this computer's shell (setup._arg). For an
    agent configured by a JSON file, the entry to add to it. [] for anything else."""
    if not sw.id.startswith("agent."):
        return []
    it = _agents(ctx if ctx is not None else {}).get(sw.id)
    if it is None or it.fix is None:
        return []
    if it.fix.commands:
        return list(it.fix.commands)
    from . import setup
    c = setup.json_client(sw.id)
    key, entry = (c.key, setup.mcp_entry(c.extra)) if c else ("mcpServers", setup.mcp_entry())
    return [f'{it.fix.summary}: "{key}": {{"form": {json.dumps(entry)}}}']


def _d_cli(cli: str, label: str):
    """An agent CLI on PATH (or set as [chat].<id>_cli), with its version."""
    def detect(cfg, ctx) -> Found:
        from .agents import ADAPTERS
        ad = ADAPTERS.get(cli)
        exe = ad.executable(cfg) if ad else shutil.which(cli)
        if not exe and _npm_on_path((ad.cli if ad else "") or cli):               # `npm install -g` put it in a folder this app's PATH lacks
            exe = ad.executable(cfg) if ad else shutil.which(cli)
        if not exe:
            return Found("missing", f"Not found. Form Studio works without it; {label} is one more agent to choose in chat.")
        from .agents.base import leftover
        dead = leftover(exe)
        if dead:                                     # what an uninstall left behind: install it again, or delete it
            return Found("missing", f"Not installed: {exe} is left over from an uninstall ({dead}).")
        code, out = _run([exe, "--version"], timeout=30)
        v = out.strip().splitlines()[-1].strip() if code == 0 and out.strip() else ""
        note = path_note(exe, (ad.cli if ad else "") or cli)
        return Found("ok", (v or "installed") + f" · {exe}" + (f". {note}" if note else ""), version=v, path=exe)
    return detect


def _npm_on_path(cli: str) -> bool:
    """npm's global folder holds `cli` but is not on this process's PATH: put it there (Form Studio's own process
    only; the person's terminal is path_note's business). True when PATH changed."""
    from . import userpath
    d = userpath.npm_bin()
    if d is None:
        return False
    names = (f"{cli}.cmd", f"{cli}.exe", cli) if platform_key() == "windows" else (cli,)
    if not any((d / n).is_file() for n in names):
        return False
    parts = os.environ.get("PATH", "").split(os.pathsep)
    if str(d) in parts:
        return False
    os.environ["PATH"] = os.pathsep.join([str(d)] + [p for p in parts if p])
    return True


def _m_npm_cli(package: str, brew_cask: str, docs: str, win_ps: str = ""):
    """The publisher's npm package (and a Homebrew cask where the publisher's package is one; on Windows the
    publisher's PowerShell installer first, where there is one)."""
    def methods(platform, ctx) -> list[Method]:
        out = []
        if platform == "windows" and win_ps:
            out.append(_m_ps(win_ps, note="The publisher's installer for Windows."))
        if platform == "darwin" and brew_cask:
            out.append(Method("brew", "Homebrew", commands=[f"brew install --cask {brew_cask}"], needs=("brew",)))
        out.append(Method("npm", "npm", commands=[f"npm install -g {package}"], needs=("npm",),
                          note="Needs Node.js. Installs for this user."))
        out.append(_open(docs, "Open the install guide"))
        return out
    return methods


def uninstall_hint(sid: str, exe: str | None, platform: str | None = None) -> dict | None:
    """How to remove an agent app Form Studio may have installed: {"commands": [...], "shell": where to run them} for a
    package manager it came from (npm, Homebrew, winget, read from where the program is), or, for a program its
    publisher's own script installed (Claude Code's and Antigravity CLI's official installers), the commands that
    delete what that script put there: the program found, and Claude Code's versions folder. "url" is the guide.
    Form Studio never removes another installer's program itself; it says how."""
    if not exe:
        return None
    try:
        sw = get(sid)
    except KeyError:
        return None
    platform = platform or sys.platform
    win = platform.startswith("win")
    try:
        real = os.path.realpath(exe)                      # an npm CLI in /opt/homebrew/bin links into node_modules
    except OSError:
        real = exe
    p = (str(exe) + " " + str(real)).replace("\\", "/").lower()
    meths = []
    for plat in ("windows", "darwin", "linux"):
        try:
            meths += sw.methods(plat, {})
        except Exception:                                # noqa: BLE001
            pass
    def first(prefix):
        for m in meths:
            for c in m.commands or []:
                if c.startswith(prefix):
                    return c
        return ""
    shell = "PowerShell" if win else "a terminal"
    npm, brew, winget = first("npm install -g "), first("brew install "), first("winget install ")
    if npm and ("node_modules" in p or "/npm/" in p or "/.nvm/" in p or "/.volta/" in p):
        pkg = npm.split("npm install -g ", 1)[1].split()[0]
        pkg = pkg.rsplit("@", 1)[0] if pkg.count("@") > 1 or (pkg.count("@") == 1 and not pkg.startswith("@")) else pkg
        return {"commands": [f"npm uninstall -g {pkg}"], "shell": shell}
    # Homebrew only on macOS, and only for a program under Homebrew's own folders (/usr/local/bin is npm's on Linux)
    if brew and platform == "darwin" and ("/opt/homebrew/" in p or "/cellar/" in p or "/caskroom/" in p
                                          or "/home/linuxbrew/" in p):
        return {"commands": [brew.replace("brew install", "brew uninstall", 1)], "shell": shell}
    if winget and "winget" in p:
        return {"commands": [winget.replace("winget install", "winget uninstall", 1)], "shell": shell}
    url = next((m.url for m in meths if m.kind == "open" and m.url), "") or sw.homepage
    home = Path.home()
    # Qwen Code's standalone installer has its own uninstaller (the launcher in ~/.local/bin or
    # %LOCALAPPDATA%\qwen-code\bin, the runtime beside it); it keeps ~/.qwen, the settings
    if sid == "qwen" and ("/qwen-code/" in p or (home / ".local" / "lib" / "qwen-code").is_dir()):
        return {"commands": [f"irm {QWEN_ASSETS}/uninstall-qwen-standalone.ps1 | iex" if win
                             else f"curl -fsSL {QWEN_ASSETS}/uninstall-qwen-standalone.sh | bash"],
                "shell": shell, "url": "https://qwenlm.github.io/qwen-code-docs/en/users/support/Uninstall/"}
    if sid == "opencode":                                # OpenCode removes itself (its CLI reference: `opencode uninstall`)
        return {"commands": ["opencode uninstall"], "shell": shell, **({"url": url} if url else {})}
    script = any(any(("install.sh" in c or "install.cmd" in c or "install.ps1" in c) for c in (m.commands or []))
                 for m in meths)
    exe_p = Path(exe)
    under_home = str(exe_p).replace("\\", "/").lower().startswith(str(home).replace("\\", "/").lower())
    if script and under_home:
        def rm(path: Path, folder: bool = False) -> str:
            if win:
                return f'Remove-Item {"-Recurse " if folder else ""}-Force "{path}"'
            return f"rm -{'r' if folder else ''}f {shlex.quote(str(path))}"
        cmds = [rm(exe_p)]
        if sid == "claude":                              # the native installer keeps each version under share/claude
            share = home / ".local" / "share" / "claude"
            if share.is_dir():
                cmds.append(rm(share, True))
        # Anthropic's setup page gives these two; the other publishers document no uninstall for their installer
        note = "" if sid == "claude" else (f"{sw.label}'s publisher documents no uninstall command; this deletes the "
                                           "program its installer put there. Your settings are kept.")
        return {"commands": cmds, "shell": shell, **({"url": url} if url else {}), **({"note": note} if note else {})}
    return {"url": url} if url else None


def gemini_signed_in(cfg: dict | None = None) -> tuple[bool, str]:
    """How Gemini CLI can sign in without its own screen: an API key (FORM's or the environment), or a sign-in it kept."""
    from . import secrets as agent_keys
    for var in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI", "GOOGLE_GENAI_USE_GCA"):
        if os.environ.get(var):
            return True, f"{var} is set in the environment."
    if agent_keys.status()["gemini_api_key"]["set"]:
        return True, "Uses the Gemini API key stored in Form Studio."
    home = Path(os.environ.get("GEMINI_CLI_HOME") or host_home()) / ".gemini"
    if (home / "oauth_creds.json").exists():
        return True, "Signed in with Google in Gemini CLI."
    try:
        st = json.loads((home / "settings.json").read_text(encoding="utf-8"))
        kind = ((st.get("security") or {}).get("auth") or {}).get("selectedType") or st.get("selectedAuthType")
        if kind:
            return True, f"Gemini CLI is set to sign in with {kind}."
    except (OSError, ValueError, AttributeError):
        pass
    return False, ("Not signed in. Press Sign in: a terminal window opens Gemini CLI, where you sign in with a Google Cloud "
                   "or Workspace account. Or add a Gemini API key in Settings › Agents. A personal Google account "
                   "or a Google AI Pro plan: use Antigravity CLI instead (Gemini CLI no longer serves personal accounts).")


def _d_gemini_signin(cfg, ctx) -> Found:
    if not _d_cli("gemini", "Gemini CLI")(cfg, ctx).status == "ok":
        return Found("info", "Install Gemini CLI first.")
    ok, why = gemini_signed_in(cfg)
    return Found("ok" if ok else "missing", why)


def _m_gemini_signin(platform, ctx) -> list[Method]:
    return [_m_terminal_signin("gemini"), Method("key", "Create an API key", kind="open", url="https://aistudio.google.com/apikey",
                   note="Create a key on Google's page, then paste it in Settings › Agents. Form Studio keeps it in a private "
                        "file on this computer and gives it only to Gemini CLI.")]


# ---- more agent CLIs (chat workstream): install commands as each publisher documents them -------------------------

def _m_agent_cli(npm: str = "", brew: str = "", curl: str = "", winget: str = "", docs: str = "", win_ps: str = "",
                  brew_cask: str = "", win_none: str = ""):
    """Each OS gets only the commands its publisher documents for it: `curl` (a bash script) never on Windows,
    `win_ps` (the publisher's PowerShell installer, run as its page says) and winget only there. `win_none`: the
    publisher documents no way to install it on Windows; that OS gets its page, with this said."""
    def methods(platform, ctx) -> list[Method]:
        out = []
        if curl and platform != "windows":
            out.append(Method("script", "Official installer", commands=[curl], needs=("curl", "bash"),
                              note="The publisher's install script. It installs into your home folder; no password needed."))
        if win_ps and platform == "windows":
            out.append(_m_ps(win_ps, note="The publisher's installer for Windows."))
        if brew and platform == "darwin":
            out.append(Method("brew", "Homebrew", commands=[f"brew install {brew}"], needs=("brew",)))
        if brew_cask and platform == "darwin":
            out.append(Method("brew", "Homebrew", commands=[f"brew install --cask {brew_cask}"], needs=("brew",)))
        if winget and platform == "windows":
            out.append(Method("winget", "winget", commands=[f"winget install {winget}"], needs=("winget",)))
        if npm and not (win_none and platform == "windows"):
            out.append(Method("npm", "npm", commands=[f"npm install -g {npm}"], needs=("npm",),
                              note="Needs Node.js. Installs for this user."))
        if win_none and platform == "windows":
            out.append(Method("download", "Open the install guide", kind="open", url=docs, note=win_none))
        elif docs:
            out.append(_open(docs, "Open the install guide"))
        return out
    return methods


def _d_agent_signin(aid: str, label: str):
    """Sign-in as the agent's adapter can tell it without a prompt or a network call."""
    def detect(cfg, ctx) -> Found:
        from .agents import ADAPTERS
        ad = ADAPTERS[aid]
        exe = ad.executable(cfg)
        if not exe:
            return Found("info", f"Install {label} first.")
        s = ad.signin(cfg, exe) or {"signed_in": None, "how": "Not checked."}
        return Found({True: "ok", False: "missing"}.get(s["signed_in"], "info"), s["how"])
    return detect


def _m_terminal_signin(aid: str) -> Method:
    """Sign in in a terminal window Form Studio opens on purpose: the CLI's own sign-in needs the person."""
    from . import connect
    label = connect.login_label(aid)
    return Method("terminal", "Sign in in a terminal window", kind="action", commands=[],
                  action=lambda: connect.open_signin(aid)["message"],
                  note=f"Opens a terminal window that runs `{label}`. Finish there (your password goes only to the "
                       "provider's page), then come back: Form Studio checks again.")


def _m_agent_signin(how: str, docs: str, aid: str = ""):
    def methods(platform, ctx) -> list[Method]:
        out = [_m_terminal_signin(aid)] if aid else []
        return out + [Method("docs", "How to sign in", kind="open", url=docs, note=how)]
    return methods


AGENT_CLIS = [
    # (id, label, why, methods, sign-in note, docs)
    ("antigravity", "Antigravity CLI", "Google's agent (it replaced Gemini CLI for personal Google accounts). Pick it per "
     "conversation; it runs on your own Google account, a Google AI Pro or Ultra plan included.",
     _m_agent_cli(curl="curl -fsSL https://antigravity.google/cli/install.sh | bash",
                  win_ps="https://antigravity.google/cli/install.ps1", docs=AGY_DOCS),
     "Press Sign in: a terminal window runs `agy`, which opens Google's sign-in in your browser.", AGY_DOCS),
    ("cursor", "Cursor CLI", "Cursor's agent. Pick it per conversation; it runs on your own Cursor account.",
     _m_agent_cli(curl="curl https://cursor.com/install -fsS | bash", docs="https://cursor.com/docs/cli/headless",
                  win_none="Cursor documents no Windows installer for its CLI on its current pages. Install it by "
                           "hand from Cursor's page if it offers one, then press Look again."),
     "Run `cursor-agent login` once in a terminal, or set CURSOR_API_KEY.", "https://cursor.com/docs/cli/headless"),
    ("opencode", "OpenCode", "An open-source agent that works with many model providers. Pick it per conversation.",
     _m_agent_cli(npm="opencode-ai", brew="opencode", curl="curl -fsSL https://opencode.ai/install | bash",
                  docs="https://opencode.ai/docs/"),
     "Run `opencode auth login` once in a terminal to connect a provider.", "https://opencode.ai/docs/config"),
    ("qwen", "Qwen Code", "Qwen's agent. Pick it per conversation; it runs on your own API key.",
     _m_agent_cli(npm="@qwen-code/qwen-code@latest", brew="qwen-code", docs="https://github.com/QwenLM/qwen-code",
                  curl=f"curl -fsSL {QWEN_ASSETS}/install-qwen-standalone.sh | bash",
                  win_ps=f"{QWEN_ASSETS}/install-qwen-standalone.ps1"),
     "Run `qwen` once in a terminal to choose how it signs in, or set an API key (for example DASHSCOPE_API_KEY).",
     "https://github.com/QwenLM/qwen-code"),
    ("copilot", "GitHub Copilot CLI", "GitHub's agent. Pick it per conversation; it needs a GitHub Copilot plan.",
     _m_agent_cli(npm="@github/copilot", brew_cask="copilot-cli", winget="GitHub.Copilot",
                  docs="https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/install-copilot-cli"),
     "Run `copilot` once in a terminal and use /login, or set COPILOT_GITHUB_TOKEN.",
     "https://github.com/github/copilot-cli"),
]


def _agent_software() -> list["Software"]:
    out = []
    for aid, label, why, methods, how, docs in AGENT_CLIS:
        out.append(Software(aid, label, why, "optional", "agents", _d_cli(aid, label), methods, homepage=docs))
        out.append(Software(f"{aid}.signin", f"{label} sign-in", f"{label} answers only when it is signed in.",
                            "optional", "agents", _d_agent_signin(aid, label), _m_agent_signin(how, docs, aid), needs=(aid,)))
    return out


from .modules.items import (  # noqa: E402  (the modules' rows; they import Found and Method from here)
    REMOVABLE,
    _cadfit_engine,
    _cadfit_into_this_python,
    _cadfit_on,
    _cadfit_ready,
    _cfg_default,
    _coacd_engine,
    _coacd_ready,
    _corpus_action,
    _corpus_dir,
    _d_cadfit,
    _d_coacd,
    _d_corpus,
    _d_fea,
    _d_learned,
    _d_library,
    _d_library_study,
    _d_mujoco,
    _enable_cadfit,
    _fea_engine,
    _folder_bytes,
    _learned_engine,
    _m_cadfit,
    _m_coacd,
    _m_corpus,
    _m_fea,
    _m_learned,
    _m_library,
    _m_library_study,
    _m_mujoco,
    _mock_corpus,
    _mujoco_engine,
    _mujoco_ready,
    _weights_dir,
    removable_paths,
    remove,
)


def _slicer(kind, label, why, brew, winget, flatpak, url, size, level) -> Software:
    return Software(f"slicer.{kind}", label, why, level, "slicer", _d_slicer(kind),
                    _app_methods(brew, winget, flatpak, url), size=size, homepage=url, one_of="slicer",
                    about=why + " Only needed if you 3D print; one slicer is enough.",
                    gives="A slice of each design made for printing (a simulation): print time, filament and the "
                          "layers to look through, with the printer, filament and process from " + label + ".")


REGISTRY: list[Software] = [
    Software("kernel", "CAD kernel", "Builds every part as exact geometry (build123d on OpenCascade).",
             "required", "engine", _d_kernel, _m_kernel, size="about 250 MB",
             about="The geometry engine every design is built with: build123d on OpenCascade, the same exact solids "
                   "that STEP files carry. Form Studio cannot build anything without it.",
             gives="Exact, editable solids, and STEP, STL and 3MF exports from them."),
    Software("data", "Project folder", "Where your designs, their history and releases are kept.",
             "required", "engine", _d_data, _m_data),
    Software("parts", "Standard-parts libraries", "Real screws, threads, bearings and gears (bd_warehouse, py_gearworks).",
             "recommended", "engine", _d_parts, _m_parts, size="about 5 MB",
             about="Libraries of standard hardware (bd_warehouse and py_gearworks), so a design can use real screws, "
                   "threads, bearings and gears at their true sizes instead of drawn stand-ins.",
             gives="Standard hardware at its catalogue sizes."),
    _slicer("bambu", "Bambu Studio", "Slices for Bambu Lab printers. Form Studio reads the printer, filament and process selected in it.",
            "bambu-studio", "Bambulab.Bambustudio", "com.bambulab.BambuStudio", "https://bambulab.com/en/download/studio",
            "about 200 MB", "recommended"),
    _slicer("orca", "OrcaSlicer", "Slices for most printers (Bambu Lab, Prusa, Creality, Voron and more).",
            "orcaslicer", "SoftFever.OrcaSlicer", "com.orcaslicer.OrcaSlicer", "https://github.com/SoftFever/OrcaSlicer/releases",
            "about 150 MB", "optional"),
    _slicer("prusa", "PrusaSlicer", "Slices for Prusa printers and many others.",
            "prusaslicer", "Prusa3D.PrusaSlicer", "com.prusa3d.PrusaSlicer", "https://www.prusa3d.com/page/prusaslicer_424/",
            "about 100 MB", "optional"),
    _slicer("superslicer", "SuperSlicer", "A PrusaSlicer fork with more settings. Homebrew withdrew its package because it fails "
            "Apple's Gatekeeper check; the project's own downloads are the source.",
            "", "", "", "https://github.com/supermerill/SuperSlicer/releases", "about 120 MB", "optional"),
    _slicer("qidi", "QIDISlicer", "Slices for QIDI printers (Q1 Pro, Q2, X-Plus 4 and more).",
            "", "", "", "https://github.com/QIDITECH/QIDISlicer/releases", "about 170 MB", "optional"),
    Software("recon.learned", "Learned mesh to CAD (CAD-Recode)",
             "Optional, non-commercial: a learned model that proposes sketch-and-extrude programs for a mesh. Every "
             "proposal is snapped to the mesh and kept only when it verifies; mesh to CAD works fully without it.",
             "optional", "engine", _d_learned, _m_learned, size="3.09 GB of weights, plus about 1 GB of PyTorch and Transformers",
             homepage="https://huggingface.co/filapro/cad-recode", licence="CC BY-NC 4.0 (non-commercial use only)",
             licence_url="https://creativecommons.org/licenses/by-nc/4.0/", noncommercial=True,
             about="A learned model (CAD-Recode) that reads a mesh as a point cloud and writes a sketch-and-extrude CAD "
                   "program for it. Worth it if you often turn STL or 3MF files of simple, boxy parts into editable "
                   "CAD. It runs on this computer, offline once downloaded. Non-commercial use only.",
             gives="One more mesh-to-CAD proposal for simple prismatic parts, kept only when it matches the mesh."),
    Software("recon.cadfit", "CADFit mesh to CAD search",
             "Optional, non-commercial: CADFit's IoU search over sketch extrusions as one more mesh-to-CAD candidate "
             "(Nehme, Whalen, Ahmed, ICML 2026). Every proposal is snapped to the mesh and kept only when it verifies.",
             "optional", "engine", _d_cadfit, _m_cadfit,
             size="about 0.7 GB (its own Python 3.12 with build123d, trimesh, scikit-learn, SciPy and manifold3d)",
             homepage="https://github.com/ghadinehme/CADFit",
             licence="CC BY-NC 4.0 (non-commercial use only; included with its author's permission)",
             licence_url="https://creativecommons.org/licenses/by-nc/4.0/", noncommercial=True,
             about="A search (CADFit) that tries extrusions and revolves against a mesh and keeps the ones that fit it "
                   "best, as an editable program. Slower than the built-in route; worth it when a part made of "
                   "extruded and turned shapes does not come out right. Runs on this computer, out of the app. "
                   "Non-commercial use only.",
             gives="One more mesh-to-CAD candidate made of extrudes and revolves, kept only when it verifies."),
    Software("game.coacd", "CoACD collision for game assets",
             "Optional: approximate convex decomposition (CoACD) for tighter game collision than one convex hull per "
             "part. Runs in its own Python, out of the app.",
             "optional", "engine", _d_coacd, _m_coacd,
             size="about 60 MB (its own Python 3.12 with CoACD and NumPy)",
             homepage="https://github.com/SarahWeiii/CoACD", licence="MIT",
             licence_url="https://github.com/SarahWeiii/CoACD/blob/main/LICENSE",
             about="Approximate convex decomposition (CoACD): it splits a concave part into several convex pieces for a "
                   "game engine's physics. Worth it for game assets with hollows, arches or handles, where one convex "
                   "hull per part would close the openings. Runs in its own Python, out of the app.",
             gives="Tighter collision for game assets than one convex hull per part."),
    Software("fea", "Strength studies (FEA)",
             "Optional: the solver for strength, modal and buckling studies. Netgen meshes the solid, scikit-fem, "
             "SciPy and PyAMG solve it. Runs in its own Python, out of the app.",
             "optional", "engine", _d_fea, _m_fea,
             size="about 190 MB (its own Python 3.12 with Netgen, scikit-fem, SciPy, PyAMG and NumPy)",
             homepage="https://ngsolve.org", licence="LGPL-2.1 (Netgen), BSD-3-Clause (scikit-fem, SciPy, NumPy), MIT (PyAMG)",
             licence_url="https://github.com/NGSolve/netgen/blob/master/LICENSE",
             about="Answers “will it hold?” on a design: pick the faces that are held and the faces that are loaded, "
                   "and get stress, displacement and a safety factor against the material's yield, with the "
                   "discretisation error stated. It also gives natural frequencies and the load at which a slender "
                   "part buckles. The mesh is refined until the answer stops changing; a study that does not converge "
                   "says so. Linear elastic, small strain. Runs on this computer, out of the app.",
             gives="Strength, modal and buckling studies with a stated error, checked against textbook cases."),
    Software("robot.mujoco", "MuJoCo check for robot files",
             "Optional: loads the URDF with yourdfpy and the MJCF with MuJoCo, and steps it for a second under gravity. "
             "Runs in its own Python, out of the app.",
             "optional", "engine", _d_mujoco, _m_mujoco,
             size="about 120 MB (its own Python 3.12 with MuJoCo, yourdfpy and NumPy)",
             homepage="https://github.com/google-deepmind/mujoco", licence="Apache-2.0 (MuJoCo); MIT (yourdfpy)",
             licence_url="https://github.com/google-deepmind/mujoco/blob/main/LICENSE",
             about="A physics engine (MuJoCo) and a URDF reader (yourdfpy) that open the robot files Form Studio writes "
                   "from an assembly, so they are proved to load, not only written. Worth it when the robot files go "
                   "to ROS, MoveIt or MuJoCo. Runs in its own Python, out of the app.",
             gives="Robot files loaded by real parsers, and the MJCF stepped under gravity (simulated)."),
    Software("exemplars.cadevolve", "Reference CadQuery corpus (CADEvolve)",
             "Optional: about 8,000 parametric CadQuery generators from CADEvolve, offered to the agent after Form "
             "Studio's own design examples, labelled reference CadQuery, not the Form API. Read as text, never run.",
             "optional", "engine", _d_corpus, _m_corpus,
             size="about 56 MB, CADEvolve-G/parametric_generators.json only",
             homepage="https://huggingface.co/datasets/kulibinai/cadevolve", licence="Apache-2.0",
             licence_url="https://www.apache.org/licenses/LICENSE-2.0",
             about="A library of about 8,000 parametric CadQuery example programs (CADEvolve) that the agent can look "
                   "at for construction ideas, after Form Studio's own examples. Reference text only: never run, and "
                   "designs are still written with Form Studio's own tools.",
             gives="More worked examples for the agent to learn constructions from."),
    Software("exemplars.library", "Study library",
             "Optional: real CAD models (code, STEP parts, assembly mates) the agent studies for constructions, below "
             "Form Studio's own examples. Read as data, never run.",
             "optional", "engine", _d_library, _m_library, size="about 1.2 GB",
             homepage="https://github.com/kaizensx/form-library", licence="CC0-1.0, Apache-2.0, MIT, BSD, CC-BY (per file)",
             licence_url="https://github.com/kaizensx/form-library/blob/main/NOTICE.md",
             by_hand_ok=False),
    Software("exemplars.library.study", "Study-only sets",
             "Optional, non-commercial and copyleft: fetches the study-only sets from their original publishers onto "
             "this computer and indexes them. Shown as patterns and notes, never as code to copy.",
             "optional", "engine", _d_library_study, _m_library_study, size="about 4 GB to download",
             homepage="https://github.com/kaizensx/form-library#study-only-and-copyleft-sets",
             licence="per set: CC-BY-NC-4.0, non-commercial research, CC-BY-NC-SA-4.0, GPL/LGPL, or none stated",
             licence_url="https://github.com/kaizensx/form-library#study-only-and-copyleft-sets", noncommercial=True,
             needs=("exemplars.library",),
             by_hand_ok=False),
    Software("claude", "Claude Code", "Anthropic's agent. Chat can run it on your own Claude account. Everything else works without it.",
             "recommended", "ai", _d_claude, _m_claude, size="about 280 MB", homepage=CLAUDE_DOCS),
    Software("claude.signin", "Claude sign-in", "Claude Code answers in chat only when it is signed in to your account.",
             "recommended", "ai", _d_signin, _m_signin, needs=("claude",)),
    Software("agent.claude", "Form Studio tools in Claude Code", "Lets Claude Code call Form Studio (design, check, slice) from chat and from a terminal.",
             "recommended", "ai", _d_agent("agent.claude", "Claude Code"), _m_agent("agent.claude"), needs=("claude",)),
    Software("codex", "Codex", "OpenAI's agent. Pick it per conversation; it runs on your own OpenAI account.",
             "optional", "agents", _d_cli("codex", "Codex"), _m_npm_cli("@openai/codex", "codex", "https://developers.openai.com/codex/cli",
                                                                win_ps="https://chatgpt.com/codex/install.ps1"),
             size="about 90 MB", homepage="https://developers.openai.com/codex/cli"),
    Software("codex.signin", "Codex sign-in", "Codex answers only when it is signed in or has an API key.",
             "optional", "agents", _d_agent_signin("codex", "Codex"),
             _m_agent_signin("Press Sign in: a terminal window runs `codex login`. Or set CODEX_API_KEY.",
                             "https://developers.openai.com/codex/auth", "codex"), needs=("codex",)),
    Software("gemini", "Gemini CLI", "Google's agent for a Google Cloud or Workspace account, or a Gemini API key. A personal "
             "Google account or a Google AI Pro plan: install Antigravity CLI instead.",
             "optional", "agents", _d_cli("gemini", "Gemini CLI"),
             _m_npm_cli("@google/gemini-cli", "", "https://github.com/google-gemini/gemini-cli"),
             size="about 150 MB", homepage="https://github.com/google-gemini/gemini-cli"),
    Software("gemini.signin", "Gemini sign-in", "Gemini CLI answers only when it is signed in or has an API key.",
             "optional", "agents", _d_gemini_signin, _m_gemini_signin, needs=("gemini",)),
    *_agent_software(),
    Software("agent.codex", "Form Studio tools in Codex", "Lets Codex call Form Studio.",
             "recommended", "agents", _d_agent("agent.codex", "Codex"), _m_agent("agent.codex")),
    Software("agent.gemini", "Form Studio tools in Gemini CLI", "Lets Gemini CLI call Form Studio.",
             "recommended", "agents", _d_agent("agent.gemini", "Gemini CLI"), _m_agent("agent.gemini")),
    Software("agent.cursor", "Form Studio tools in Cursor", "Lets Cursor call Form Studio.",
             "recommended", "agents", _d_agent("agent.cursor", "Cursor"), _m_agent("agent.cursor")),
    Software("agent.desktop", "Form Studio tools in Claude Desktop", "Lets the Claude desktop app call Form Studio. Restart Claude Desktop afterwards.",
             "optional", "agents", _d_agent("agent.desktop", "Claude Desktop"), _m_agent("agent.desktop")),
    Software("agent.antigravity", "Form Studio tools in Antigravity", "Lets Google Antigravity's agent call Form Studio. Refresh its MCP servers (or restart it) afterwards.",
             "optional", "agents", _d_agent("agent.antigravity", "Antigravity"), _m_agent("agent.antigravity"),
             homepage="https://antigravity.google/docs/mcp"),
    Software("agent.vscode", "Form Studio tools in VS Code", "Lets VS Code's agent mode call Form Studio.",
             "optional", "agents", _d_agent("agent.vscode", "VS Code"), _m_agent("agent.vscode"),
             homepage="https://code.visualstudio.com/docs/copilot/customization/mcp-servers"),
    Software("agent.windsurf", "Form Studio tools in Windsurf", "Lets Windsurf's agent call Form Studio. Refresh its MCP list afterwards.",
             "optional", "agents", _d_agent("agent.windsurf", "Windsurf"), _m_agent("agent.windsurf"),
             homepage="https://docs.windsurf.com/windsurf/cascade/mcp"),
    Software("openscad", "OpenSCAD", "Builds designs written in OpenSCAD (mesh designs: no STEP).",
             "optional", "cad", _d_openscad, _app_methods("openscad", "OpenSCAD.OpenSCAD", "org.openscad.OpenSCAD",
                                                         "https://openscad.org/downloads.html", apt="openscad"),
             size="about 50 MB", homepage="https://openscad.org/downloads.html",
             about="Builds designs written in the OpenSCAD language. Worth it if you or your agent write OpenSCAD. "
                   "Those designs are meshes: they export STL and 3MF, not STEP.",
             gives="OpenSCAD designs build and open here."),
    Software("blender", "Blender", "Illustrative renders of a design. Never used for measurements.",
             "optional", "cad", _d_blender, _app_methods("blender", "BlenderFoundation.Blender", "org.blender.Blender",
                                                        "https://www.blender.org/download/"),
             size="about 400 MB", homepage="https://www.blender.org/download/",
             about="Blender, run in the background by Form Studio. It makes studio-lit pictures of a design, bakes game "
                   "assets (levels of detail, UVs and texture maps) and runs organic modelling steps on subdivision "
                   "cages. It is never used for measurements.",
             gives="Renders, game assets and organic modelling."),
    Software("freecad", "FreeCAD", "“Open in FreeCAD”, and re-importing each exported STEP as an extra check.",
             "optional", "cad", _d_freecad, _app_methods("freecad", "FreeCAD.FreeCAD", "org.freecad.FreeCAD",
                                                        "https://www.freecad.org/downloads.php", apt="freecad"),
             size="about 700 MB", homepage="https://www.freecad.org/downloads.php",
             about="FreeCAD, the open-source CAD app. “Open in FreeCAD” hands it a design, and the checks read each design's STEP "
                   "export back in it as an independent check that it imports cleanly.",
             gives="Open in FreeCAD, and a second CAD app's check of every STEP export."),
    Software("kicad", "KiCad", "KiCad's own design-rule and electrical-rule checks, and board fab files, for designs made "
             "around a circuit board.", "optional", "cad", _d_kicad,
             _app_methods("kicad", "KiCad.KiCad", "org.kicad.KiCad", "https://www.kicad.org/download/", apt="kicad"),
             homepage="https://www.kicad.org/download/",
             about="KiCad, the open-source circuit board app. Form Studio reads boards without it; with it, Board checks "
                   "run KiCad's own DRC and ERC and report KiCad's findings as KiCad's, and Board fab files makes "
                   "Gerbers, drill files, pick-and-place, the BOM and the board STEP through its kicad-cli.",
             gives="KiCad's own DRC and ERC on your board, and its Gerbers, drill files and board STEP."),
    Software("freerouting", "Freerouting", "A second board router, run as its own program when you ask for it.",
             "optional", "cad", _d_freerouting, lambda platform, ctx: [_open("https://github.com/freerouting/freerouting/releases",
                                                                           "Open its download page")],
             homepage="https://github.com/freerouting/freerouting", licence="GPL-3.0",
             licence_url="https://github.com/freerouting/freerouting/blob/master/LICENSE",
             about="Freerouting, an open-source board autorouter (GPL-3.0, needs Java). Form Studio routes boards with "
                   "its own router; with Freerouting installed (the tested version and its Java, into Form Studio's "
                   "folder) and this switch on, "
                   "board_route can hand it a Specctra .dsn and read back its .ses. It runs as a separate program on "
                   "this computer; none of its code is in Form Studio.",
             gives="A second autorouter for your boards, checked the same way as Form Studio's own."),
]


def _step_remedy(step: dict, sw: "Software", msg: str, log: str = "") -> None:
    """step["remedy"] next to step["help"]: a Form Studio Live remedy for this failure (form/live/remedy.py), shown
    on the failure card with its one button. Nothing when none matches."""
    try:
        from .live import remedy
        got = remedy.find("setup", f"{msg} {log}", software=sw.id, step=sw.id)
        if got:
            step["remedy"] = remedy.public(got)
    except Exception:                                   # noqa: BLE001
        pass


def get(sid: str) -> Software:
    for s in REGISTRY:
        if s.id == sid:
            return s
    raise KeyError(sid)


def _has_pip() -> bool:
    return importlib.util.find_spec("pip") is not None


def methods_for(sw: Software, platform: str | None = None, which: Callable[[str], str | None] | None = None,
                ctx: dict | None = None) -> list[Method]:
    """Every method for this OS, in the order tried, each marked available or not with the reason."""
    platform = platform_key(platform)
    which = which or shutil.which
    out = []
    for m in sw.methods(platform, ctx if ctx is not None else {}):
        lacking = [n for n in m.needs if (not _has_pip() if n == "#pip" else not which(n))]
        if m.elevation:
            m.available, m.reason = False, ("Needs an administrator password. Form Studio never asks for one; "
                                            "run it yourself in a terminal if you prefer this way.")
        elif lacking:
            names = ", ".join("pip" if n == "#pip" else n for n in lacking)
            m.available, m.reason = False, f"{names} is not installed"
        out.append(m)
    try:                                                # Form Studio Live: root-signed changes that add no command (T2)
        from .live import overlay
        out = overlay.apply_recipes(sw.id, platform, out)
    except Exception:                                   # noqa: BLE001
        pass
    return out


def plan(sw: Software, platform: str | None = None, which=None, ctx: dict | None = None, method: str | None = None) -> Method | None:
    """The method an install would use: the first available one FORM can run itself (or the one named)."""
    ms = methods_for(sw, platform, which, ctx)
    if method:
        return next((m for m in ms if m.id == method and m.available and m.kind in ("command", "action", "login")), None)
    return next((m for m in ms if m.available and m.kind in ("command", "action", "login")), None)


def manual(sw: Software, platform: str | None = None, ctx: dict | None = None) -> str:
    """The official page to get it by hand (with a Form Studio Live page change on the same host applied)."""
    plat = platform_key(platform)
    ms = sw.methods(plat, ctx if ctx is not None else {})
    try:
        from .live import overlay
        ms = overlay.apply_recipes(sw.id, plat, ms)
    except Exception:                                   # noqa: BLE001
        pass
    for m in ms:
        if m.kind == "open":
            return m.url
    return sw.homepage


# ---- the registry as the app, CLI and MCP see it --------------------------------------------------------------------

def survey(cfg: dict, platform: str | None = None, which=None, only: list[str] | None = None) -> list[dict]:
    """Detect everything (or `only` these ids) and describe it. Read-only, with one exception: on Windows, Claude Code
    or an npm CLI found in a folder missing from the user PATH puts that folder on it (path_note, form/userpath.py)."""
    from . import use as use_mod
    ctx: dict = {"cfg": cfg}
    home = str(Path.home())
    rows = []
    for sw in REGISTRY:
        if only is not None and sw.id not in only:
            continue
        try:
            f = Found("missing", "Reported as missing by FORM_SETUP_PRETEND_MISSING (development).") \
                if _pretend_missing(sw.id) else sw.detect(cfg, ctx)
        except Exception as e:                           # detection must never break the list
            f = Found("warn", f"Could not check: {type(e).__name__}: {e}")
        if f.status == "ok" and _needs_update(sw.id, cfg):
            f = Found("warn", "Installed, but not the version this Form Studio pins. Update installs the pinned one.",
                      path=f.path)
        offer = f.status == "ok" and _pinned_offer(sw, cfg, platform)   # theirs is here; the tested copy is not
        ms = methods_for(sw, platform, which, ctx) if f.status != "ok" or offer else []
        chosen = next((m for m in ms if m.available and m.kind in ("command", "action", "login")), None)
        rows.append({"id": sw.id, "label": sw.label, "why": sw.why, "about": sw.about or sw.why, "gives": sw.gives,
                     "removable": f.status == "ok" and bool(removable_paths(sw.id, cfg)),
                     # "Use in Form Studio" (form/use.py): {key, on, default, effect, locked_by}, or None (no switch)
                     "use": use_mod.describe(sw.id, cfg),
                     "level": sw.level, "group": sw.group, "size": sw.size,
                     "capability": sw.capability, "licence": sw.licence, "licence_url": sw.licence_url,
                     "noncommercial": sw.noncommercial,
                     "licence_notice": (f"{sw.label} is licensed {sw.licence}. Pressing Install accepts this licence."
                                        if sw.noncommercial else ""),
                     "status": f.status, "detail": f.detail.replace(home, "~") if len(home) > 1 else f.detail,
                     "version": f.version, "homepage": sw.homepage, "one_of": sw.one_of, "needs": list(sw.needs),
                     "methods": [m.public() for m in ms], "plan": chosen.public() if chosen else None,
                     "manual": manual(sw, platform, ctx) if f.status != "ok" and sw.by_hand_ok else "",
                     "by_hand": by_hand(sw, platform, ctx) if f.status != "ok" else [],
                     "installable": bool(chosen) and (f.status in ("missing", "warn") or offer) and chosen.kind != "login",
                     "absent": sw.id.startswith("agent.") and f.status == "info"})
        try:                                             # the Modules page: label, purpose, size, state
            from .modules import status as module_status
            rows[-1]["module"] = module_status.module(rows[-1], cfg)
        except Exception:                                # noqa: BLE001 (a broken lock must not break the list)
            rows[-1]["module"] = None
        rows[-1]["program"] = None
        if sw.group in ("slicer", "cad"):                # the tested copy and the person's own (form/modules/apps.py)
            try:
                from .modules import status as module_status
                m = rows[-1]["module"]
                rows[-1]["program"] = ({k: m[k] for k in ("pinned", "own", "state", "compat") if k in m} if m and "pinned" in m
                                       else module_status.program(sw.id, rows[-1], cfg, sw.size))
            except Exception:                            # noqa: BLE001
                pass
    by = {r["id"]: r for r in rows}
    families_ok = {r["one_of"] for r in rows if r["one_of"] and r["status"] == "ok"}
    from . import purpose as purpose_mod
    for r in rows:
        if r["one_of"] in families_ok and r["status"] != "ok":
            r["level"] = "optional"                      # one slicer is enough
        if r["group"] == "slicer" and not purpose_mod.printing(cfg):
            r["level"] = "optional"                      # 3D printing is off: no slicer is needed
        blocked = [n for n in r["needs"] if n in by and by[n]["status"] != "ok"]
        if blocked and r["status"] not in ("ok", "info"):
            r["installable"] = False
            r["blocked_by"] = blocked
        # pre-ticked: recommended or required, missing, and FORM can install it itself. An agent app (and Form
        # Studio's tools in one) is the person's choice, never pre-ticked: `form setup --yes`, `form install
        # recommended` and every client of /api/install read this
        r["default"] = r["installable"] and r["level"] in ("required", "recommended") and r["status"] == "missing" \
            and r["group"] not in ("ai", "agents")
        r.update(row_state(r))
    return rows


# ---- remove everything Form Studio installed (Settings › Modules, at its foot; `form setup --remove-all --modules`) ----

def _bytes_of(paths: list) -> int:
    n = 0
    for p in paths:
        try:
            if p.is_file():
                n += p.stat().st_size
                continue
            for root, _dirs, files in os.walk(p):
                for f in files:
                    try:
                        n += os.lstat(os.path.join(root, f)).st_size
                    except OSError:
                        pass
        except OSError:
            pass
    return n


def removal_plan(cfg: dict) -> dict:
    """What "Remove everything Form Studio installed" takes away, before anything is changed: each module, program
    copy and data set Form Studio downloaded (with its size on disk), and the apps whose entry for Form Studio's tools
    starts this installation. Designs, settings, the project folder and programs the person installed are kept."""
    from . import setup as setup_mod
    items = []
    for sw in REGISTRY:
        try:
            paths = removable_paths(sw.id, cfg)
        except Exception:                                # noqa: BLE001 (a broken row must not hide the rest)
            paths = []
        if paths:
            items.append({"id": sw.id, "label": sw.label, "bytes": _bytes_of(paths)})
    try:
        apps = setup_mod.registered_here()
    except Exception:                                    # noqa: BLE001
        apps = []
    return {"items": items, "bytes": sum(i["bytes"] for i in items), "apps": apps,
            "kept": "your designs, conversations, settings and the project folder, and every program you installed yourself."}


def _removal_steps(cfg: dict) -> list:
    """One job step per thing to remove, so the log and the segments of InstallLog show each as it goes."""
    from . import setup as setup_mod
    from .modules import items as module_items
    plan = removal_plan(cfg)
    steps = []
    for it in plan["items"]:
        def gone(c, ctx, _sid=it["id"]) -> Found:
            return Found("ok", "Removed.") if not removable_paths(_sid, c) else Found("warn", "Some of it is still here.")

        def act(_sid=it["id"]) -> str:
            return module_items.remove(_sid, cfg)["message"]
        sw = Software(it["id"], it["label"], "", "optional", "engine", gone, lambda platform, ctx: [])
        steps.append((sw, Method("remove", "Remove what Form Studio downloaded", kind="action", action=act)))
    if plan["apps"]:
        sw = Software("form.apps", "Form Studio's tools in other apps", "", "optional", "agents",
                      lambda c, ctx: Found("ok", "Taken out."), lambda platform, ctx: [])
        steps.append((sw, Method("unregister", "Take Form Studio's entry out", kind="action",
                                 action=lambda: "; ".join(setup_mod.remove_all()))))
    return steps


def _installer_remove_all(self: "Installer", start: bool = True) -> Job:
    """Remove everything Form Studio installed, as a job with a log (kind "remove")."""
    steps = _removal_steps(self.cfg)
    if not steps:
        raise InstallError("Form Studio has installed nothing here to remove.", "Every module it can remove is already gone.")
    with self._lock:
        if any(j.state == "running" for j in self.jobs.values()):
            raise InstallError("An install is already running.", "Wait for it, or cancel it.", status=409)
        job = Job(self.cfg, steps, DEFAULT_TIMEOUT_S, self.on_done)
        job.kind = "remove"
        self.jobs[job.id] = job
    if start:
        job.start()
    return job


#: the states a row of Settings › Modules (and an agent app's row under Agents) can be in, one word each on the row
ROW_STATES = ("in_app", "installed", "update", "own", "missing", "unavailable", "attention", "not_needed")


def row_state(r: dict) -> dict:
    """One state for a surveyed row, the reason behind it in one line, and who put it on this computer.

    The window used to work this out three ways (the engine list, the module rows and the app cards each read status,
    module.state and program.state with their own words); this is the one reading every row of Settings uses.
        state         in_app | installed | update | own | missing | unavailable | attention | not_needed
        reason        "" or one sentence: why it cannot be installed here, what is wrong with it, what "own" means
        installed_by  app (ships inside Form Studio) | form (Form Studio downloaded it: Remove deletes it) |
                      you (the person's own installation: Form Studio never removes it) | "" (not installed)
    """
    m = r.get("module") or {}
    prog = r.get("program") or {}
    status = r.get("status", "")
    ms = m.get("state") or prog.get("state") or ""
    if ms == "ready":
        state = "in_app" if m.get("kind") == "builtin" else "installed"
    elif ms in ("update", "own", "unavailable", "missing"):
        state = ms
    elif status == "ok":
        state = "installed"
    elif status == "warn":
        state = "attention"
    elif status == "missing":
        state = "missing"
    else:
        state = "not_needed"
    if state == "missing" and status == "ok":            # a module whose files are not Form Studio's: the program runs
        state = "installed"
    reason = ""
    if state == "missing":
        if r.get("blocked_by"):
            reason = "Needs " + ", ".join(r["blocked_by"]) + " first."
        elif not r.get("installable"):
            why = [x.get("reason", "") for x in r.get("methods", []) if not x.get("available") and x.get("reason")]
            reason = (f"Form Studio cannot install it here: {why[0]}." if why else
                      "Form Studio cannot install it here; its download page can.") if r.get("manual") or why else ""
    elif state == "attention":
        reason = r.get("detail", "")
    elif state == "update":
        reason = "Installed, but not the version this Form Studio was tested with."
    elif state == "unavailable":
        reason = ((prog.get("pinned") or {}).get("why") or r.get("detail") or
                  "There is no build of it for this computer.")
    elif state == "own":
        own = prog.get("own") or {}
        reason = ("Your own copy" + (f" ({own['version']})" if own.get("version") else "") +
                  (f" in {own['where']}" if own.get("where") else "") +
                  ". Form Studio's tested copy is not installed.")
    elif state == "not_needed":
        reason = r.get("detail", "")
    if state == "in_app":
        by = "app"
    elif state in ("installed", "update", "attention", "own"):
        pinned = (prog.get("pinned") or {}).get("installed") and not (prog.get("own") or {}).get("on")
        if r.get("removable") or pinned:
            by = "form"
        elif m.get("kind") in ("env", "download") and state != "own":
            by = "app"                                   # carried by this installation (a source checkout's libraries)
        else:
            by = "you"
    else:
        by = ""
    return {"state": state, "reason": reason, "installed_by": by}


def _pinned_offer(sw: "Software", cfg: dict, platform: str | None = None) -> bool:
    """A program the person has (their own copy) while the tested copy the lock carries here is not installed."""
    if sw.group not in ("slicer", "cad"):
        return False
    try:
        from .modules import apps, lock
        return lock.app_available(sw.id, lock.platform_key(platform_key(platform))) and not apps.installed(sw.id, cfg)
    except Exception:                                    # noqa: BLE001
        return False


def _needs_update(sid: str, cfg: dict) -> bool:
    """A module environment built from other pins or another lock than this Form Studio's (form/modules/envs.py)."""
    from . import engines
    if sid not in engines.SPECS:
        return False
    try:
        return engines.state(sid, cfg) == "update"
    except Exception:                                    # noqa: BLE001
        return False


def summary(rows: list[dict]) -> dict:
    need = [r for r in rows if r["level"] == "required"]
    return {"required_ok": all(r["status"] in ("ok", "info") for r in need),
            "recommended_missing": [r["id"] for r in rows if r["level"] == "recommended" and r["status"] in ("missing", "warn")],
            "groups": [{"id": g, "title": t, "items": [r["id"] for r in rows if r["group"] == g]} for g, t in GROUPS]}


# ---- jobs ---------------------------------------------------------------------------------------------------------

_SUDO = re.compile(r"sudo: (a terminal is required|a password is required|no tty present)|Password:\s*$|Need sudo access", re.I)
_FAKE = ("import sys,time\nn=max(2,int(float(sys.argv[1])*2))\n"
         "for i in range(n):\n    print('simulated: step %d of %d' % (i+1,n), flush=True)\n    time.sleep(0.5)\n")


# stop a command and what it started (also after the command itself exited), and the Windows Job object behind it:
# form/procs.py, shared with every detection call (run_bounded)
from .procs import kill_tree as _kill, win_job as _win_job, win_job_close as _win_job_close  # noqa: E402


def _close(proc: subprocess.Popen) -> None:
    for f in (proc.stdout, proc.stdin):
        try:
            if f is not None:
                f.close()
        except OSError:
            pass


class _Runner:
    """What a streaming action gets from its job: say a line, run a program (streamed, cancellable, timed), and
    whether the job was cancelled."""

    def __init__(self, job: "Job", sid: str, cwd: str):
        self.job, self.sid, self.cwd = job, sid, cwd

    def say(self, text: str) -> None:
        self.job.say(self.sid, text, "out")

    def cancelled(self) -> bool:
        return self.job._cancel.is_set()

    def progress(self, done: int, total: int) -> None:
        """How far the downloads of this step are, as a whole percent on the step (the Modules page shows it)."""
        pct = max(0, min(100, int(100 * done / total))) if total else -1
        for st in self.job.steps:
            if st["id"] == self.sid:
                st["progress"] = pct

    def run(self, argv: list, env: dict | None = None, timeout: float | None = None) -> None:
        argv = [str(a) for a in argv]
        home = str(Path.home())
        shown = " ".join(_q(a) for a in argv)
        self.job.say(self.sid, shown.replace(home, "~") if len(home) > 1 else shown, "cmd")
        from . import engines
        ok, msg = self.job._exec(self.sid, argv, self.cwd, env=env, timeout=timeout or max(self.job.timeout_s,
                                                                                          engines.STEP_TIMEOUT_S))
        if not ok:
            raise RuntimeError(f"{Path(argv[0]).name} {msg}")


def _popen(cmd, **kw) -> subprocess.Popen:
    windows = platform_key() == "windows"
    if windows:
        kw["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        kw["start_new_session"] = True                    # its own process group, so cancel stops the whole tree
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", bufsize=1, **kw)
    if windows:
        _win_job(proc)
    else:
        proc._form_group = True
    return proc


class Job:
    """Installs the chosen items one after another. Poll `public(start)` for new log lines."""

    def __init__(self, cfg: dict, steps: list[tuple[Software, Method]], timeout_s: float = DEFAULT_TIMEOUT_S,
                 on_done: Callable[["Job"], None] | None = None):
        self.id = secrets.token_hex(5)
        self.cfg, self.timeout_s, self.on_done = cfg, timeout_s, on_done
        self.pairs = steps
        self.state = "running"                            # running | done | failed | cancelled
        self.started = time.time()
        self.ended: float | None = None
        self.log: list[dict] = []                         # {"n", "step", "t", "text", "kind": cmd|out|note|err}
        self.steps = [{"id": s.id, "label": s.label, "method": m.id, "method_label": m.label, "commands": list(m.commands),
                       "edits_file": m.kind == "action", "state": "waiting", "message": "", "progress": -1}
                      for s, m in steps]
        self.after: dict = {}
        self._proc: subprocess.Popen | None = None
        self._cancel = threading.Event()
        self._lock = threading.Lock()

    # -- log --
    def _tail(self, step: str, n: int = 40) -> str:
        """The last lines this step printed (what a Form Studio Live remedy is matched against, with the message)."""
        with self._lock:
            return " ".join(x["text"] for x in self.log[-2000:] if x.get("step") == step)[-4000:]

    def say(self, step: str, text: str, kind: str = "out") -> None:
        with self._lock:
            self.log.append({"n": len(self.log), "step": step, "t": round(time.time() - self.started, 1),
                             "text": text.rstrip("\r\n")[:2000], "kind": kind})
            if len(self.log) > 20000:                      # a runaway command must not eat memory
                del self.log[:5000]

    def public(self, start: int = 0) -> dict:
        with self._lock:
            lines = [l for l in self.log if l["n"] >= start]
            nxt = (self.log[-1]["n"] + 1) if self.log else 0
        return {"id": self.id, "state": self.state, "steps": [dict(s) for s in self.steps], "after": self.after,
                "log": lines, "next": nxt, "seconds": round((self.ended or time.time()) - self.started, 1),
                "fake": bool(os.environ.get("FORM_INSTALL_FAKE")), "kind": getattr(self, "kind", "install")}

    def cancel(self) -> None:
        self._cancel.set()
        p = self._proc
        if p is not None:                     # also when only a program the command started is left
            _kill(p)

    # -- run --
    def start(self) -> "Job":
        threading.Thread(target=self.run, daemon=True, name="form-install").start()
        return self

    # -- downloads ahead (form/modules/prefetch.py): every mirror file of every step, several at once, resumable --
    PREFETCH_METHODS = ("engine", "mirror", "download", "auto")

    def _prefetch(self) -> dict:
        """Fetch the mirror files of every step first, PARALLEL at a time, each step showing its own progress.
        Returns {step id: why it could not be fetched}. A step with nothing on the mirror is left to its install."""
        if os.environ.get("FORM_INSTALL_FAKE") or os.environ.get("FORM_NO_PREFETCH") or os.environ.get("FORM_INSTALL_MOCK_DOWNLOADS"):
            return {}
        ids = []
        for sw, m in self.pairs:
            if m.id == "auto":                            # a hands-free run: the method its install will pick
                try:
                    m = plan(sw, ctx={"cfg": self.cfg}) or m
                except Exception:                         # noqa: BLE001
                    continue
            if m.id not in self.PREFETCH_METHODS[:3]:
                continue
            if not getattr(self, "force", False):         # already here (a repair fetches again)
                try:
                    if sw.detect(self.cfg, {}).status == "ok" and not _needs_update(sw.id, self.cfg) and \
                            not _pinned_offer(sw, self.cfg):
                        continue
                except Exception:                         # noqa: BLE001
                    pass
            ids.append(sw.id)
        if not ids:
            return {}
        try:
            from .modules import prefetch
        except Exception:                                 # noqa: BLE001
            return {}
        by = {s["id"]: s for s in self.steps}

        def report(sid, done, total):
            st = by.get(sid)
            if st is not None and total:
                st["progress"] = max(0, min(100, int(100 * done / total)))
                st["fetched"], st["fetch_total"] = done, total
                if st["state"] == "waiting":
                    st["state"] = "downloading"
        self.say("_", "Downloading what the chosen items need from Form Studio's module mirror, several files at once.",
                 "note")
        try:
            got = prefetch.run(ids, self.cfg, report, lambda sid, t: self.say(sid, t, "out"), self._cancel.is_set,
                               force=bool(getattr(self, "force", False)))
        except Exception as e:                            # noqa: BLE001 (each install still fetches what it needs)
            self.say("_", f"Downloading ahead did not work ({type(e).__name__}: {e}); each install fetches its own.",
                     "note")
            got = {}
        for sid in ids:
            st = by.get(sid)
            if st is not None and st["state"] == "downloading":
                st["state"] = "waiting"
        if got.get("files"):
            self.say("_", f"{got['files']} files ready, {got.get('bytes', 0) / 1e6:.0f} MB downloaded in "
                          f"{got.get('seconds', 0):.0f} s; sizes and SHA-256 match the lock.", "note")
        return got.get("errors") or {}

    def _prefetch_clean(self) -> None:
        if os.environ.get("FORM_INSTALL_FAKE"):
            return
        try:
            from .modules import inventory, prefetch
            prefetch.clean(self.cfg, [s["id"] for s in self.steps if s["state"] == "done"])
            inventory.invalidate(self.cfg)
        except Exception:                                 # noqa: BLE001
            pass

    def run(self) -> None:
        try:
            ensure_user_bin_on_path()
            pre = self._prefetch()
            for step, (sw, m) in zip(self.steps, self.pairs):
                if self._cancel.is_set():
                    step.update(state="cancelled", message="not started")
                    continue
                if pre.get(sw.id):
                    step.update(state="failed", message=pre[sw.id])
                    self.say(sw.id, "Failed: " + pre[sw.id], "err")
                    continue
                step["state"] = "running"
                ok, msg = self._one(sw, m)
                if self._cancel.is_set() and not ok:
                    step.update(state="cancelled", message="cancelled")
                    self.say(sw.id, "Cancelled.", "note")
                    continue
                if ok:
                    ok, msg = self._verify(sw, msg)
                if not ok:
                    hand = by_hand(sw)
                    page = manual(sw) if sw.by_hand_ok else ""
                    step["help"] = {"url": page or (MCP_DOCS if hand else ""), "commands": list(hand or [])}
                    _step_remedy(step, sw, msg, self._tail(sw.id))
                    if hand:                              # never a dead end: the command to run, and the page
                        msg = f"{msg}. Run it yourself in a terminal: {' , then '.join(hand)} (how: {MCP_DOCS})"
                step.update(state="done" if ok else "failed", message=msg)
                self.say(sw.id, ("Done: " if ok else "Failed: ") + msg, "note" if ok else "err")
            self._prefetch_clean()
            rows = survey(self.cfg, only=[s["id"] for s in self.steps])
            self.after = {r["id"]: r for r in rows}
            states = {s["state"] for s in self.steps}
            self.state = "cancelled" if "cancelled" in states else "failed" if "failed" in states else "done"
        except Exception as e:                            # never leave a job "running" forever
            self.state = "failed"
            self.say("_", f"{type(e).__name__}: {e}", "err")
        finally:
            self.ended = time.time()
            if self.on_done:
                try:
                    self.on_done(self)
                except Exception:
                    pass

    def _verify(self, sw: Software, msg: str) -> tuple[bool, str]:
        if os.environ.get("FORM_INSTALL_FAKE"):
            return True, "simulated; nothing was installed"
        ensure_user_bin_on_path()
        try:
            f = sw.detect(self.cfg, {})
        except Exception as e:
            return False, f"ran, but checking it again failed: {e}"
        if f.status == "ok":
            return True, f.detail or msg
        return False, "the command finished, but Form Studio still cannot find it. " + f.detail

    def _one(self, sw: Software, m: Method) -> tuple[bool, str]:
        if os.environ.get("FORM_INSTALL_FAKE") and sw.id in os.environ.get("FORM_INSTALL_FAKE_FAIL", "").split(","):
            self.say(sw.id, "FORM_INSTALL_FAKE_FAIL names it: a simulated failure.", "note")
            return False, "the download did not finish (simulated)"
        if m.kind == "action":
            if os.environ.get("FORM_INSTALL_FAKE"):
                self.say(sw.id, "FORM_INSTALL_FAKE is set: simulated, no file was changed.", "note")
                if os.environ.get("FORM_INSTALL_FAKE_PROGRESS"):      # screenshots: a download, then an install
                    st = next((s for s in self.steps if s["id"] == sw.id), None)
                    secs = _fake_s() or 6.0
                    for i in range(20):
                        if st is not None:
                            st["state"] = "downloading" if i < 12 else "running"
                            st["progress"] = int(100 * (i + 1) / 12) if i < 12 else -1
                        if self._cancel.wait(secs / 20):
                            return False, "cancelled"
                    if st is not None:
                        st["state"], st["progress"] = "running", -1
                return True, "simulated"
            work = tempfile.mkdtemp(prefix="form-install-")
            try:
                msg = m.action(_Runner(self, sw.id, work)) if m.streams else m.action()
                self.say(sw.id, msg, "out")
                return True, msg
            except Exception as e:
                return False, "cancelled" if self._cancel.is_set() else str(e)
            finally:
                shutil.rmtree(work, ignore_errors=True)
        work = tempfile.mkdtemp(prefix="form-install-")
        try:
            for cmd in m.commands:
                self.say(sw.id, cmd, "cmd")
                ok, msg = self._exec(sw.id, cmd, work)
                if not ok:
                    return False, msg
            return True, "done"
        finally:
            shutil.rmtree(work, ignore_errors=True)

    EXIT_GRACE_S = 2.0          # after the command exits: how long its last output may still come

    def _stream(self, sid: str, proc: subprocess.Popen, limit: float) -> tuple[bool, bool]:
        """Show the command's output until it exits (plus a short grace for its last lines), the person cancels or the
        time limit passes. The pipe is read on a thread: a program the command left running in the background (a
        daemon, an updater, an app opened after install) keeps the pipe open, and must not hold the step. Returns
        (timed out, asked for a password)."""
        import queue
        q: "queue.Queue[str | None]" = queue.Queue()

        def reader():
            try:
                for line in proc.stdout:
                    q.put(line)
            except (OSError, ValueError):
                pass
            q.put(None)
        t = threading.Thread(target=reader, daemon=True, name="form-install-out")
        t.start()
        deadline = time.time() + limit
        timed_out = wants_password = eof = False
        exited_at = None
        try:
            while True:
                try:
                    line = q.get(timeout=0.2)
                except queue.Empty:
                    line = ""
                if line is None:
                    eof = True
                    break
                if line:
                    if _SUDO.search(line):
                        wants_password = True
                    self.say(sid, line, "out")
                if self._cancel.is_set():
                    _kill(proc)
                    break
                if time.time() > deadline:
                    timed_out = True
                    _kill(proc)
                    break
                if proc.poll() is not None:
                    exited_at = exited_at or time.time()
                    if time.time() - exited_at > self.EXIT_GRACE_S:
                        break
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                _kill(proc)
            if not eof and (self._cancel.is_set() or timed_out):
                t.join(2)                         # what was killed closes the pipe: keep its last lines
                while True:
                    try:
                        line = q.get_nowait()
                    except queue.Empty:
                        break
                    if line is None:
                        eof = True
                        break
                    self.say(sid, line, "out")
            elif not eof and proc.returncode is not None:
                self.say(sid, "The command has finished; a program it started is still running and is left as it is.",
                         "note")
        finally:
            self._proc = None
            if eof or not t.is_alive():
                _close(proc)                      # closing a pipe another thread still reads would wait for it
            _win_job_close(proc)
        return timed_out, wants_password

    def _exec(self, sid: str, cmd, cwd: str, env: dict | None = None, timeout: float | None = None) -> tuple[bool, str]:
        """Run one command (a shell string, or an argument list run without a shell), streaming its output."""
        fake = os.environ.get("FORM_INSTALL_FAKE")
        limit = timeout or self.timeout_s
        try:
            if fake:
                self.say(sid, "FORM_INSTALL_FAKE is set: this is a stand-in, nothing is downloaded or installed.", "note")
                try:
                    secs = float(fake)
                except ValueError:
                    secs = 6.0
                proc = _popen([sys.executable, "-c", _FAKE, str(secs)], stdin=subprocess.DEVNULL, cwd=cwd)
            else:
                # no terminal stdin: nothing can prompt (and Bun-based CLIs crash on /dev/tty on macOS)
                proc = _popen(cmd, shell=isinstance(cmd, str), stdin=subprocess.DEVNULL, cwd=cwd, env=env)
        except OSError as e:
            return False, str(e)
        self._proc = proc
        timed_out, wants_password = self._stream(sid, proc, limit)
        if timed_out:
            mins = limit / 60
            return False, f"stopped after {mins:.0f} minutes" if mins >= 1 else f"stopped after {limit:.0f} s"
        if self._cancel.is_set():
            return False, "cancelled"
        if proc.returncode != 0:
            if wants_password:
                return False, ("it asked for an administrator password. Form Studio never asks for one. "
                               "Run the command yourself in a terminal, or use the download page.")
            return False, f"exited with {proc.returncode}"
        return True, "done"


class LoginJob:
    """`claude auth login` in the background: the sign-in link it prints is shown in the app, the browser does the rest.
    If the page shows a code to paste back, `send_code` passes it to the CLI. No password ever reaches FORM."""
    URL = re.compile(r"https://[^\s\"'<>]+")

    def __init__(self, cfg: dict, argv: list[str] | None = None, timeout_s: float = 600):
        self.id = secrets.token_hex(5)
        self.cfg, self.timeout_s = cfg, timeout_s
        self.argv = argv or [find_claude(cfg) or "claude", "auth", "login"]
        self.state = "running"                            # running | done | failed | cancelled
        self.url = ""
        self.lines: list[str] = []
        self.message = ""
        self.auth: dict | None = None
        self.started = time.time()
        self._proc: subprocess.Popen | None = None
        self._cancelled = False

    def public(self) -> dict:
        return {"id": self.id, "state": self.state, "url": self.url, "lines": self.lines[-40:], "message": self.message,
                "auth": self.auth, "command": "claude auth login", "seconds": round(time.time() - self.started, 1)}

    def start(self) -> "LoginJob":
        threading.Thread(target=self.run, daemon=True, name="form-claude-login").start()
        return self

    def send_code(self, code: str) -> None:
        p = self._proc
        if p is None or p.poll() is not None or p.stdin is None:
            raise RuntimeError("Sign-in is not waiting for a code.")
        try:
            p.stdin.write(code.strip() + "\n")
            p.stdin.flush()
        except OSError as e:
            raise RuntimeError(f"Could not pass the code to Claude Code: {e}")

    def cancel(self) -> None:
        self._cancelled = True
        p = self._proc
        if p is not None and p.poll() is None:
            _kill(p)

    def run(self) -> None:
        try:
            ensure_user_bin_on_path()
            try:
                proc = _popen(self.argv, stdin=subprocess.PIPE)
            except OSError as e:
                self.state, self.message = "failed", f"Could not start Claude Code: {e}"
                return
            self._proc = proc
            timed = threading.Event()

            def watchdog():
                timed.set()
                _kill(proc)
            timer = threading.Timer(self.timeout_s, watchdog)
            timer.daemon = True
            timer.start()
            try:
                for line in proc.stdout:
                    line = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", line).rstrip()
                    if not line:
                        continue
                    self.lines.append(line[:600])
                    m = self.URL.search(line)
                    if m and not self.url:
                        self.url = m.group(0).rstrip(".,)")
                proc.wait()
            finally:
                timer.cancel()
                _close(proc)
            if self._cancelled:
                self.state, self.message = "cancelled", "Sign-in was cancelled."
                return
            if timed.is_set():
                self.state, self.message = "failed", "Sign-in was not finished in time. Start it again when you are ready."
                return
            self.auth = claude_auth(self.cfg, self.argv[0]) if len(self.argv) > 1 and self.argv[1:3] == ["auth", "login"] else None
            if proc.returncode == 0 and (self.auth is None or self.auth.get("signed_in")):
                self.state, self.message = "done", "Signed in."
            else:
                self.state = "failed"
                self.message = ("Claude Code did not finish signing in"
                                + (f" (exit {proc.returncode})" if proc.returncode else "") +
                                ". If this keeps happening, run `claude auth login` once in a terminal.")
        except Exception as e:
            self.state, self.message = "failed", f"{type(e).__name__}: {e}"
        finally:
            self._proc = None


class Installer:
    """One per engine: holds install jobs (one at a time) and the Claude sign-in job."""

    def __init__(self, cfg: dict, on_done: Callable[[Job], None] | None = None):
        self.cfg, self.on_done = cfg, on_done
        self.jobs: dict[str, Job] = {}
        self.logins: dict[str, LoginJob] = {}
        self._lock = threading.Lock()
        ensure_user_bin_on_path()

    def survey(self) -> list[dict]:
        return survey(self.cfg)

    def prepare(self, ids: list[str], shown: dict | None = None, methods: dict | None = None) -> list[tuple[Software, Method]]:
        """Resolve ids to (software, method), refusing anything that is not exactly what was shown."""
        if not isinstance(ids, list) or not ids or not all(isinstance(x, str) for x in ids):
            raise InstallError("Pick at least one thing to install.")
        ctx: dict = {"cfg": self.cfg}
        known = {s.id: s for s in REGISTRY}
        for sid in ids:
            if sid not in known:
                raise InstallError(f"Unknown item “{sid}”.", "Known: " + ", ".join(known))
        # only what was asked for and what it needs: the whole survey took a second or two, and the Install button
        # seemed to do nothing for that long
        want = set(ids) | {n for sid in ids for n in known[sid].needs}
        rows = {r["id"]: r for r in survey(self.cfg, only=sorted(want))}
        pairs = []
        for sid in dict.fromkeys(ids):
            sw = known[sid]
            row = rows[sid]
            if row["status"] == "ok" and not (row["installable"] and _pinned_offer(sw, self.cfg)):
                raise InstallError(f"{sw.label} is already installed.", row["detail"])
            if row.get("blocked_by"):
                raise InstallError(f"{sw.label} needs {known[row['blocked_by'][0]].label} first.", "Install that, then try again.")
            m = plan(sw, ctx=ctx, method=(methods or {}).get(sid))
            if m is None or m.kind == "login":
                why = "; ".join(f"{x.label}: {x.reason}" for x in methods_for(sw, ctx=ctx) if not x.available and x.reason)
                page = manual(sw, ctx=ctx)
                if m is not None:
                    raise InstallError(f"{sw.label} is a sign-in, not an install.", "Use the Sign in button (or run `claude auth login`).")
                raise InstallError(f"Form Studio cannot install {sw.label} by itself on this computer.",
                                   (why + ". " if why else "") + (f"Get it from {page}" if page else ""))
            if shown is not None and list(shown.get(sid) or []) != list(m.commands):
                raise InstallError(f"{sw.label}: the install command changed since it was shown.",
                                   "Check again and review the command before installing.", status=409)
            pairs.append((sw, m))
        return pairs

    def install(self, ids: list[str], shown: dict | None = None, methods: dict | None = None, start: bool = True,
                timeout_s: float | None = None) -> Job:
        with self._lock:
            if any(j.state == "running" for j in self.jobs.values()):
                raise InstallError("An install is already running.", "Wait for it, or cancel it.", status=409)
            pairs = self.prepare(ids, shown, methods)
            job = Job(self.cfg, pairs, timeout_s or DEFAULT_TIMEOUT_S, self.on_done)
            self.jobs[job.id] = job
        if start:
            job.start()
        return job

    def repair(self, ids: list[str], start: bool = True, timeout_s: float | None = None) -> Job:
        """Reinstall Form Studio's own copy of each module the health check found broken (form/modules/doctor.py),
        with its usual method, as one install job. Each is built in a temporary folder and replaces the broken one
        only when it worked. A module Form Studio did not install is refused."""
        from .modules import doctor
        ours = {it["id"] for it in doctor.installed_folders(self.cfg)}
        known = {s.id: s for s in REGISTRY}
        pairs = []
        for sid in dict.fromkeys(ids or []):
            sw = known.get(sid)
            if sw is None:
                raise InstallError(f"Unknown item “{sid}”.")
            if sid not in ours:
                raise InstallError(f"Form Studio did not install {sw.label} here, so it cannot repair it.",
                                   "Reinstall your own copy yourself, or install the tested copy under Settings › Modules.")
            m = plan(sw, ctx={"cfg": self.cfg})
            if m is None or m.kind not in ("action", "command"):
                raise InstallError(f"Form Studio cannot reinstall {sw.label} by itself here.")
            pairs.append((sw, m))
        if not pairs:
            raise InstallError("Nothing to repair.")
        with self._lock:
            if any(j.state == "running" for j in self.jobs.values()):
                raise InstallError("An install is already running.", "Wait for it, or cancel it.", status=409)
            job = Job(self.cfg, pairs, timeout_s or DEFAULT_TIMEOUT_S, self.on_done)
            job.force = True
            job.kind = "repair"
            self.jobs[job.id] = job
        if start:
            job.start()
        return job

    # -- upgrading FORM itself (pip / uv / a source checkout; the packaged app is replaced by a download) --
    def update(self, shown: str | None = None, start: bool = True, timeout_s: float | None = None) -> Job:
        """Run FORM's own upgrade command as an install job with a streamed log. `shown` is the command the user
        was shown; a different command is refused. The running app keeps the old code until it is restarted."""
        from . import updates
        kind = updates.install_kind()
        cmd = updates.upgrade_command(kind)
        if not cmd:
            raise InstallError("This copy of Form Studio is updated by downloading the new app.",
                               "Use the download button; your projects stay where they are.")
        if shown is not None and shown != cmd:
            raise InstallError("The upgrade command changed since it was shown.", "Open the update sheet again and review it.", status=409)
        sw = Software("form.update", "Form Studio", "Upgrades Form Studio itself.", "optional", "form",
                      lambda cfg, ctx: Found("ok", "The new version is installed. Restart Form Studio to use it."),
                      lambda platform, ctx: [])
        m = Method("upgrade", "Upgrade a source checkout" if kind == "source" else "Upgrade with uv or pip", commands=[cmd])
        with self._lock:
            if any(j.state == "running" for j in self.jobs.values()):
                raise InstallError("An install is already running.", "Wait for it, or cancel it.", status=409)
            job = Job(self.cfg, [(sw, m)], timeout_s or DEFAULT_TIMEOUT_S, None)
            self.jobs[job.id] = job
        if start:
            job.start()
        return job

    def job(self, jid: str) -> Job:
        j = self.jobs.get(jid)
        if j is None:
            raise InstallError("Unknown install job.", status=404)
        return j

    def login(self, start: bool = True) -> LoginJob:
        if not find_claude(self.cfg):
            raise InstallError("Claude Code is not installed.", "Install it first, then sign in.")
        for j in self.logins.values():
            if j.state == "running":
                return j
        job = LoginJob(self.cfg)
        self.logins[job.id] = job
        if start:
            job.start()
        return job

    def login_job(self, jid: str) -> LoginJob:
        j = self.logins.get(jid)
        if j is None:
            raise InstallError("Unknown sign-in job.", status=404)
        return j


class InstallError(Exception):
    def __init__(self, message: str, hint: str = "", status: int = 400):
        super().__init__(message)
        self.message, self.hint, self.status = message, hint, status

    def public(self) -> dict:
        return {"message": self.message, **({"hint": self.hint} if self.hint else {})}


# ---- headless -----------------------------------------------------------------------------------------------------

def run_blocking(cfg: dict, ids: list[str], methods: dict | None = None, echo: Callable[[str], None] | None = None,
                 timeout_s: float | None = None) -> Job:
    """Install and wait (CLI, MCP). `echo` receives each log line as it arrives."""
    inst = Installer(cfg)
    job = inst.install(ids, None, methods, start=True, timeout_s=timeout_s)
    from . import taskstore                  # an MCP task running this install can cancel it (form/mcp_tasks.py)
    taskstore.child("install", job.id, None, job.cancel, lambda: job.state != "running")
    seen = 0
    try:
        while True:
            p = job.public(seen)
            for l in p["log"]:
                if echo:
                    echo(("$ " if l["kind"] == "cmd" else "  ") + l["text"])
                taskstore.progress(l["text"])
            seen = p["next"]
            if p["state"] != "running":
                for st in p["steps"]:                    # in a terminal there is no card: what failed and where to get it
                    if st["state"] == "failed" and echo:
                        url = (st.get("help") or {}).get("url")
                        echo(f"  Did not install {st['id']}: {st.get('message', '')}"
                             + (f" (get it from {url})" if url else "") + ". Run `form setup` again to retry.")
                return job
            time.sleep(0.2)
    except KeyboardInterrupt:
        job.cancel()
        while job.state == "running":
            time.sleep(0.1)
        return job


def recommended_ids(rows: list[dict]) -> list[str]:
    return [r["id"] for r in rows if r["default"]]


def main(argv=None) -> int:
    """`form install …`"""
    import argparse
    from . import config
    ap = argparse.ArgumentParser(prog="form install", description="Install what Form Studio uses. Shows each command before it runs.")
    ap.add_argument("ids", nargs="*", help="registry ids (see --list), or “recommended”")
    ap.add_argument("--list", action="store_true", help="the registry as JSON: what was found, and how each item is installed")
    ap.add_argument("--yes", action="store_true", help="do not ask before running the commands")
    ap.add_argument("--dry-run", action="store_true", help="print what would run; run nothing")
    ap.add_argument("--method", help="use this method id instead of the first available one")
    a = ap.parse_args(argv)
    cfg = config.load()
    rows = survey(cfg)
    if a.list or not a.ids:
        print(json.dumps({"software": rows, **summary(rows)}, indent=1, ensure_ascii=False))
        return 0
    ids = recommended_ids(rows) if a.ids == ["recommended"] else a.ids
    if not ids:
        print(json.dumps({"installed": [], "note": "Nothing recommended is missing."}))
        return 0
    inst = Installer(cfg)
    try:
        pairs = inst.prepare(ids, None, {i: a.method for i in ids} if a.method else None)
    except InstallError as e:
        print(json.dumps({"error": e.public()}, indent=1, ensure_ascii=False))
        return 2
    plan_out = [{"id": s.id, "label": s.label, "method": m.label, "commands": m.commands,
                 **({"size": s.size} if s.size else {}), **({"licence": s.licence} if s.licence else {}),
                 **({"edits": m.note} if m.kind == "action" else {})} for s, m in pairs]
    if a.dry_run:
        print(json.dumps({"dry_run": True, "would_run": plan_out}, indent=1, ensure_ascii=False))
        return 0
    if not a.yes:
        for p in plan_out:
            print(f"{p['label']} ({p['method']})", file=sys.stderr)
            if p.get("size"):
                print(f"    size: {p['size']}", file=sys.stderr)
            if p.get("licence"):
                print(f"    licence: {p['licence']} (accepted by running this)", file=sys.stderr)
            for c in p["commands"]:
                print(f"    $ {c}", file=sys.stderr)
        try:
            if input("Run this? [y/N] ").strip().lower() not in ("y", "yes"):
                print(json.dumps({"installed": [], "note": "Nothing was run."}))
                return 0
        except EOFError:
            print(json.dumps({"error": {"message": "No answer (not a terminal).", "hint": "Pass --yes to run without asking."}}))
            return 2
    job = run_blocking(cfg, ids, {i: a.method for i in ids} if a.method else None, echo=lambda s: print(s, file=sys.stderr))
    print(json.dumps({"state": job.state, "steps": job.steps,
                      "after": {k: {"status": v["status"], "detail": v["detail"]} for k, v in job.after.items()}},
                     indent=1, ensure_ascii=False))
    return 0 if job.state == "done" else 1


# ---- hands-free setup (engine workstream) -------------------------------------------------------------------------
# First start installs what Form Studio needs without questions, in the app, with every command in the log. It only
# stops for what a person must do: sign in, download an app Form Studio cannot install itself, or answer a system
# prompt. Then it waits, checks again every few seconds, and goes on by itself once that thing is there. Nothing runs
# with administrator rights; Gatekeeper and system prompts are left to the system. Cancel stops it; Skip leaves one item.
#
#     Installer.auto(start=True)          the app (POST /api/install/auto)
#     run_auto(cfg, echo, wait=True)      `form setup --auto`

AUTO_POLL_S = 3.0           # how often a waiting item is checked again
AUTO_WAIT_S = 1800          # how long one item may wait for the person before it is left as not done
AUTO_GROUPS = ("engine", "slicer", "ai")


def auto_ids(rows: list[dict], cfg: dict | None = None) -> list[str]:
    """What a hands-free setup takes care of: every required or recommended item Form Studio itself needs (the engine,
    a slicer) that is missing, in registry order. With a configuration, only items of the capabilities the person
    chose are taken (form/capabilities.py). One slicer is enough (survey makes the rest optional). Which agent
    to chat with is the person's choice (the setup's last step), so no agent is installed by itself; for an agent
    that is already installed, its sign-in and Form Studio's tools in it are finished. Other agents' settings are
    never edited without a click: they stay in the list."""
    out = []
    by = {r["id"]: r for r in rows}
    caps = None
    if cfg is not None:
        from . import capabilities
        caps = set(capabilities.of(cfg)) | {"agent"}
    for r in rows:
        if r["level"] not in ("required", "recommended") or r["status"] not in ("missing", "warn") or r.get("absent"):
            continue
        if caps is not None and r.get("capability") and r["capability"] not in caps:
            continue                                     # a capability the person did not choose: never installed
        if r["group"] not in AUTO_GROUPS:
            continue
        if r["group"] == "ai" and not (r.get("needs") and all(by.get(n, {}).get("status") == "ok" for n in r["needs"])):
            continue                     # installing an agent is a choice; finishing one that is here is not
        if r["id"].startswith("slicer.") and any(x["one_of"] == "slicer" and x["status"] == "ok" for x in rows):
            continue
        if r["id"].startswith("slicer.") and cfg is not None and not (cfg.get("slicer") or {}).get("enabled", True):
            continue                                     # Design only: the person chose to work without a slicer
        if r["id"].startswith("slicer.") and cfg is not None and not _prints(cfg):
            continue                                     # printing is off, or not chosen yet: a slicer waits for it
        out.append(r["id"])
    return out


def _prints(cfg: dict) -> bool:
    """A slicer is installed by itself only for someone who turned 3D printing on."""
    from . import purpose as purpose_mod
    return purpose_mod.printing(cfg) and purpose_mod.decided(cfg)


def _fake_s() -> float:
    try:
        return float(os.environ.get("FORM_INSTALL_FAKE") or 0)
    except ValueError:
        return 6.0


class _Wait:
    """A step that waits for the person (a download page, a sign-in, a command to run by hand). It is checked every
    poll while the other steps go on; steps that need it wait behind it."""

    def __init__(self, sw: Software, step: dict, action: dict, login=None):
        self.sw, self.step, self.action, self.login = sw, step, action, login
        self.t0 = time.time()


class AutoJob(Job):
    """Installs, signs in and waits for downloads. Step states: waiting | running | needs_user (the person has to do
    something; `action` says what) | done | failed | skipped | cancelled.

    A step that needs the person does not hold up the others: it waits (checked every poll_s) while every other step
    runs; a step that needs it (claude.signin after claude) waits behind it. While only such steps are left, the
    elapsed clock (`seconds`) stops: the 3200 s the owner once saw counted the time the setup waited for him."""

    def __init__(self, cfg: dict, ids: list[str], installer: "Installer | None" = None, poll_s: float = AUTO_POLL_S,
                 wait_s: float = AUTO_WAIT_S, timeout_s: float = DEFAULT_TIMEOUT_S, on_done=None):
        known = {s.id: s for s in REGISTRY}
        super().__init__(cfg, [(known[i], Method("auto", "Automatic")) for i in ids if i in known], timeout_s, on_done)
        self.kind = "auto"
        self.installer, self.poll_s, self.wait_s = installer, poll_s, wait_s
        self._skip: set = set()
        self._waits: dict[str, _Wait] = {}
        self._paused = 0.0                                # seconds spent with only waiting steps left
        self._paused_since: float | None = None
        for s in self.steps:
            s.update(action=None, commands=[])

    def skip(self, sid: str) -> None:
        self._skip.add(sid)

    # -- the clock --
    def _pause(self, on: bool) -> None:
        now = time.time()
        with self._lock:
            if on and self._paused_since is None:
                self._paused_since = now
            elif not on and self._paused_since is not None:
                self._paused += now - self._paused_since
                self._paused_since = None

    def public(self, start: int = 0) -> dict:
        out = super().public(start)
        with self._lock:
            paused = self._paused + ((self.ended or time.time()) - self._paused_since if self._paused_since else 0.0)
        out["seconds"] = round(max(0.0, (self.ended or time.time()) - self.started - paused), 1)
        out["kind"] = "auto"
        waiting = [s for s in out["steps"] if s["state"] == "needs_user"]
        out["waiting_for_you"] = waiting[0] if waiting else None
        out["waiting"] = waiting
        out["only_waiting"] = self.state == "running" and self._paused_since is not None   # the clock is stopped
        return out

    # -- run --
    def run(self) -> None:
        try:
            ensure_user_bin_on_path()
            pre = self._prefetch()
            pending = list(zip(self.steps, self.pairs))
            while pending or self._waits:
                if self._cancel.is_set():
                    break
                ran = False
                for item in list(pending):
                    step, (sw, _m) = item
                    if self._cancel.is_set():
                        break
                    first = next((n for n in sw.needs if n in self._waits), None)
                    if first:                             # needs a step that waits for the person: after it
                        step["message"] = f"after {self._waits[first].sw.label}"
                        continue
                    pending.remove(item)
                    ran = True
                    self._start_one(sw, step, pre)
                    self._poll_waits()                    # a sign-in done meanwhile lets its dependants run next
                if self._cancel.is_set():
                    break
                if not ran:                               # every step left waits for the person, or behind one
                    self._pause(True)                     # only the person can move it on: the clock stops
                    self._cancel.wait(self.poll_s)
                    self._poll_waits()
            self._pause(False)
            if self._cancel.is_set():
                for w in list(self._waits.values()):
                    self._end_wait(w, False, "cancelled", state="cancelled")
                for step in self.steps:
                    if step["state"] in ("waiting", "running", "needs_user"):
                        step.update(state="cancelled", message="not started" if step["state"] == "waiting" else "cancelled",
                                    action=None)
            self._prefetch_clean()
            self.after = {r["id"]: r for r in survey(self.cfg, only=[s["id"] for s in self.steps])}
            states = {s["state"] for s in self.steps}
            self.state = "cancelled" if "cancelled" in states else "failed" if "failed" in states else "done"
        except Exception as e:
            self.state = "failed"
            self.say("_", f"{type(e).__name__}: {e}", "err")
        finally:
            self._pause(False)
            self.ended = time.time()
            if self.on_done:
                try:
                    self.on_done(self)
                except Exception:
                    pass

    def _start_one(self, sw: Software, step: dict, pre: dict) -> None:
        if sw.id in self._skip:
            step.update(state="skipped", message="skipped")
            return
        if pre.get(sw.id):
            step.update(state="failed", message=pre[sw.id], action=None)
            self.say(sw.id, "Not done: " + pre[sw.id], "err")
            return
        self._pause(False)
        step["state"] = "running"
        res = self._auto_one(sw, step)
        if isinstance(res, _Wait):
            return                                        # checked by _poll_waits from now on
        self._finish(sw, step, *res)

    def _finish(self, sw: Software, step: dict, ok: bool, msg: str) -> None:
        if self._cancel.is_set() and not ok:
            step.update(state="cancelled", message="cancelled", action=None)
            return
        if step["state"] != "skipped":
            step.update(state="done" if ok else "failed", message=msg, action=None)
            self.say(sw.id, ("Done: " if ok else "Not done: ") + msg, "note" if ok else "err")

    def _end_wait(self, w: _Wait, ok: bool, msg: str, state: str | None = None) -> None:
        self._waits.pop(w.sw.id, None)
        if w.login is not None and not ok and getattr(w.login, "state", "") == "running":
            try:
                w.login.cancel()
            except Exception:                             # noqa: BLE001
                pass
        if state:
            w.step.update(state=state, message=msg, action=None)
            return
        w.step["state"] = "running"
        self._finish(w.sw, w.step, ok, msg)

    def _poll_waits(self) -> None:
        """Check every waiting step once."""
        for w in list(self._waits.values()):
            sw, action, login = w.sw, w.action, w.login
            if sw.id in self._skip:
                self.say(sw.id, "Skipped.", "note")
                self._end_wait(w, False, "skipped", state="skipped")
                continue
            if login is not None and login.url and not action.get("url"):
                action["url"] = login.url
            if login is not None and login.state in ("failed", "cancelled"):
                self._end_wait(w, False, login.message or "sign-in did not finish")
                continue
            f = Found("ok", "simulated") if os.environ.get("FORM_INSTALL_FAKE") and time.time() - w.t0 > _fake_s() \
                else self._found(sw)
            if f.status == "ok":
                self._pause(False)
                self._end_wait(w, True, f.detail or "found")
            elif time.time() - w.t0 > self.wait_s:
                self._end_wait(w, False, f"not there after {self.wait_s / 60:.0f} minutes")

    def _found(self, sw: Software) -> Found:
        if _pretend_missing(sw.id):
            return Found("missing", "reported missing by FORM_SETUP_PRETEND_MISSING (development)")
        try:
            return sw.detect(self.cfg, {})
        except Exception as e:
            return Found("warn", f"Could not check: {e}")

    def _auto_one(self, sw: Software, step: dict):
        """(ok, message) when the step is finished, or a _Wait when it now waits for the person."""
        ctx: dict = {"cfg": self.cfg}
        if self._found(sw).status == "ok":
            return True, "already there"
        blocked = [n for n in sw.needs if get(n).detect(self.cfg, {}).status != "ok"] if not os.environ.get("FORM_INSTALL_FAKE") else []
        if blocked:
            return False, f"needs {get(blocked[0]).label} first"
        m = plan(sw, ctx=ctx)
        if m is not None and m.kind == "login":
            return self._signin(sw, step)
        if m is not None:
            step.update(method=m.id, method_label=m.label, commands=list(m.commands), edits_file=m.kind == "action")
            ok, msg = self._one(sw, m)
            if ok:
                ok, msg = self._verify(sw, msg)
            if ok or self._cancel.is_set():
                return ok, msg
            self.say(sw.id, f"{m.label} did not finish: {msg}", "note")
        if not sw.by_hand_ok:                           # nothing to download by hand: say why, the person retries
            reason = msg if m is not None else "Form Studio cannot install it here"
            return False, (f"{reason}. Nothing to download by hand. "
                           f"{'Form Studio works fully without it.' if sw.level == 'optional' else ''}").strip()
        page = manual(sw, ctx=ctx)
        hand = by_hand(sw, ctx=ctx)
        if m is not None:
            # The automatic step failed. A failure never pauses setup: the step ends with its reason and what to do by
            # hand (the command, or the page, also on the row in Settings › Modules), and every other step goes on.
            # Waiting for the person is only for steps that need them by design (a sign-in, an app Form Studio
            # cannot install on this computer).
            step["help"] = {"url": page or (MCP_DOCS if hand else ""), "commands": list(hand or [])}
            _step_remedy(step, sw, msg, self._tail(sw.id))
            if hand:
                return False, f"{msg}. Run it yourself in a terminal: {' , then '.join(hand)} (how: {page or MCP_DOCS})"
            return False, msg or "could not be installed here"            # the card offers Retry and the page
        if hand:                                         # an agent registration: the command, and the page about it
            why = "Form Studio could not do it by itself"
            return self._wait_for(sw, step, {"kind": "command", "url": page or MCP_DOCS, "commands": hand,
                                             "short": "run the command shown in a terminal",
                                             "text": f"Run this in a terminal to add {sw.label.replace('Form Studio tools in ', 'Form Studio to ')} "
                                                     f"({why}): " + " , then ".join(hand) +
                                                     ". The page explains it. Form Studio notices when it is done and continues."})
        if not page:
            return False, "Form Studio cannot install this by itself here"
        why = "Form Studio cannot install it by itself on this computer"
        return self._wait_for(sw, step, {"kind": "download", "url": page, "short": f"install {sw.label} from its download page",
                                         "text": f"Download {sw.label} from its official page and install it ({why}). "
                                                 "Form Studio notices when it is there and continues."})

    def _signin(self, sw: Software, step: dict):
        text = "Sign in to your Claude account in the browser page that opens. Form Studio continues when you are signed in."
        if os.environ.get("FORM_INSTALL_FAKE"):
            self.say(sw.id, "FORM_INSTALL_FAKE is set: the sign-in is simulated and ends by itself.", "note")
            return self._wait_for(sw, step, {"kind": "signin", "url": "", "login": "", "short": "sign in in your browser",
                                             "text": text})
        lj = None
        if self.installer is not None:
            try:
                lj = self.installer.login(start=True)
            except InstallError as e:
                return False, e.message
        t0 = time.time()
        while lj is not None and not lj.url and lj.state == "running" and time.time() - t0 < 20 and not self._cancel.is_set():
            time.sleep(0.2)
        action = {"kind": "signin", "url": lj.url if lj else "", "login": lj.id if lj else "",
                  "short": "sign in in your browser", "text": text}
        return self._wait_for(sw, step, action, login=lj)

    def _wait_for(self, sw: Software, step: dict, action: dict, login=None) -> _Wait:
        """The step now waits for the person. It reads as such ("Waiting for you: …, or Skip"), and is checked on every
        poll while the other steps go on."""
        what = action.pop("short", "") or "finish it yourself"
        step.update(state="needs_user", action=action, message=f"Waiting for you: {what}, or Skip")
        self.say(sw.id, "Waiting for you: " + action["text"] + (f" ({action['url']})" if action.get("url") else "")
                 + " Or skip it.", "note")
        w = _Wait(sw, step, action, login)
        self._waits[sw.id] = w
        return w


def _installer_auto(self: "Installer", ids: list[str] | None = None, start: bool = True, poll_s: float = AUTO_POLL_S) -> AutoJob:
    with self._lock:
        if any(j.state == "running" for j in self.jobs.values()):
            raise InstallError("An install is already running.", "Wait for it, or cancel it.", status=409)
        rows = survey(self.cfg)
        if ids is None:                                 # what the chosen capabilities need (form/capabilities.py)
            from . import capabilities
            ids = capabilities.install_ids(self.cfg, rows)
        job = AutoJob(self.cfg, ids, self, poll_s=poll_s, on_done=self.on_done)
        self.jobs[job.id] = job
    if start:
        job.start()
    return job


Installer.auto = _installer_auto
Installer.remove_all = _installer_remove_all


def run_auto(cfg: dict, echo: Callable[[str], None] | None = None, wait: bool = True, poll_s: float = AUTO_POLL_S) -> AutoJob:
    """`form setup --auto`: the same hands-free setup in a terminal. With wait=False an item that needs the person is
    skipped instead of waited for."""
    inst = Installer(cfg)
    job = inst.auto(start=True, poll_s=poll_s)
    seen, told = 0, set()
    try:
        while True:
            p = job.public(seen)
            for l in p["log"]:
                if echo:
                    echo(("$ " if l["kind"] == "cmd" else "  ") + l["text"])
            seen = p["next"]
            w = p["waiting_for_you"]
            if w and w["id"] not in told:
                told.add(w["id"])
                if not wait:
                    job.skip(w["id"])
            if p["state"] != "running":
                return job
            time.sleep(0.2)
    except KeyboardInterrupt:
        job.cancel()
        while job.state == "running":
            time.sleep(0.1)
        return job


# ---- OrcaSlicer forks (engine workstream; adapters in form/adapters/orca_forks.py) ---------------------------------
def _add_slicers() -> None:
    at = next(i for i, s in enumerate(REGISTRY) if s.id == "slicer.qidi") + 1
    for sw in (
        _slicer("elegoo", "ElegooSlicer", "Slices for Elegoo printers (Centauri Carbon, Neptune). OrcaSlicer's CLI and presets.",
                "elegoo-slicer", "Elegoo.ElegooSlicer", "", "https://github.com/ELEGOO-3D/ElegooSlicer/releases",
                "about 200 MB", "optional"),
        _slicer("snapmaker", "Snapmaker Orca", "Slices for Snapmaker printers (U1, J1, Artisan, A-series). OrcaSlicer's CLI and presets.",
                "snapmaker-orca", "Snapmaker.OrcaSlicer", "", "https://github.com/Snapmaker/OrcaSlicer/releases",
                "about 260 MB", "optional"),
    ):
        if not any(s.id == sw.id for s in REGISTRY):
            REGISTRY.insert(at, sw)
            at += 1


_add_slicers()


def _module_names() -> None:
    """Every module row takes its label, purpose, card text and size from the module table (form/modules/registry.py),
    so the names a person sees are neutral and live in one place."""
    from .modules import registry
    for sw in REGISTRY:
        m = registry.get(sw.id)
        if m is None:
            continue
        sw.label, sw.why, sw.gives = m.label, m.purpose, m.purpose
        sw.about = (m.about or m.purpose) + (" Only needed if you 3D print; one slicer is enough."
                                             if m.group == "slicing" else "")
        if m.size:
            sw.size = m.size


_module_names()


def _pinned_method(sid: str, ctx: dict, plat: str | None = None) -> Method:
    """The mirror install of a pinned program; plat is the lock's platform key the plan is for (default this
    machine's), so a plan made for another system shows that system's file and version."""
    from .modules import apps
    cfg = ctx.get("cfg")
    if cfg is None:
        from . import config
        cfg = config.load()

    def run(io) -> str:
        return apps.install(sid, cfg, io)
    from .modules import lock
    v = lock.app_version(sid, plat)
    return Method("mirror", "The tested version, from Form Studio's mirror", kind="action", streams=True,
                  commands=apps.commands(sid, cfg, plat), action=run,
                  note=f"Installs {v}, the version Form Studio was tested with, into Form Studio's own folder. A copy "
                       "you installed yourself is left as it is; Settings › Modules can use it instead.")


def _pinned_apps() -> None:
    """A program the module lock carries for this platform installs from the mirror at its tested version, into
    Form Studio's own folder (form/modules/apps.py). Where the lock has no build for the platform (it says why under
    "missing"), the earlier route stays: the package manager or the project's download page."""
    for sw in REGISTRY:
        if sw.group not in ("slicer", "cad"):
            continue
        old = sw.methods

        def methods(platform: str, ctx: dict, _old=old, _sid=sw.id) -> list[Method]:
            from .modules import lock
            key = lock.platform_key(platform)
            try:
                lk = lock.load()
                here = lock.app_available(_sid, key, lk)
            except lock.LockError:
                here = False
            return [_pinned_method(_sid, ctx, key)] if here else _old(platform, ctx)
        sw.methods = methods


_pinned_apps()
