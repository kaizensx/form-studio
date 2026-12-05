"""`form setup`: find what is missing, offer to fix it, fix only what the user picks, verify each fix.

Every fix states its exact command or file change before it runs. Config files
are backed up before they are edited. Nothing is downloaded or installed unless
the user selects it (or passes --yes, which applies the recommended fixes and then
installs what form/installer.py marks recommended and missing, printing each command first).
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

# where the apps that can use Form Studio's tools keep their settings (~/.cursor/mcp.json, ~/.claude.json, …).
# FORM_HOST_HOME or FORM_APPS_HOME stand in for the home folder (the interface journeys point FORM_APPS_HOME at their own
# folder), and an isolated run (form/isolation.py) gets an empty stand-in, so a test never reads, or writes into, the
# MCP settings of the person whose computer runs it.
HOME: Path | None = None    # a folder set here (tests) wins; None: isolation.host_home() at the time of each call


def _home() -> Path:
    """The home folder apps' settings are read from and written to: FORM_HOST_HOME or FORM_APPS_HOME when set, an
    empty stand-in when the run is isolated (form/isolation.py), else the person's home."""
    if HOME is not None:
        return HOME
    from .isolation import host_home
    return host_home()
BAMBU_URL = "https://bambulab.com/en/download/studio"


@dataclass
class Fix:
    summary: str
    commands: list[str] = field(default_factory=list)     # shown to the user, run in order
    action: Callable[[], str] | None = None               # or a Python action (file edit), returns what it did
    recommended: bool = True
    note: str = ""


@dataclass
class Item:
    id: str
    label: str
    status: str            # ok | missing | warn | info
    detail: str
    fix: Fix | None = None

    def public(self) -> dict:
        out = {"id": self.id, "label": self.label, "status": self.status, "detail": self.detail}
        if self.fix:
            out["fix"] = {"summary": self.fix.summary, "commands": self.fix.commands, "recommended": self.fix.recommended,
                          **({"note": self.fix.note} if self.fix.note else {})}
        return out


def mcp_args() -> list[str]:
    """Arguments after mcp_command(). The packaged app is one program that is also the MCP server."""
    return ["-m", "form.mcp_server"] if getattr(sys, "frozen", False) else []


def mcp_command() -> str:
    """Absolute path of the form-mcp launcher for this installation.

    The packaged app has no form-mcp next to it. It used to fall back to whatever form-mcp was on PATH, which is a
    separate (often older) command-line install: chats in the app then ran an old copy of Form Studio's tools."""
    if getattr(sys, "frozen", False):
        return sys.executable
    exe = Path(sys.executable).parent
    names = ("form-mcp.exe", "form-mcp") if sys.platform.startswith("win") else ("form-mcp",)
    for d in (exe, exe / "Scripts"):            # Windows venvs keep launchers in Scripts\
        for n in names:
            if (d / n).exists():
                return str(d / n)
    return shutil.which("form-mcp") or str(exe / names[0])


def _run(cmd: list[str], timeout=30) -> tuple[int, str]:
    try:
        from .procs import run_bounded            # the timeout holds on Windows too (form/procs.py)
        from .isolation import child_env          # an isolated run: the CLI sees the stand-in home, not the real one
        r = run_bounded(cmd, encoding="utf-8", errors="replace", timeout=timeout, env=child_env(),
                        cwd=tempfile.gettempdir())   # a tool started from a deleted folder can abort (OpenSCAD does)
        return r.returncode, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.SubprocessError) as e:
        return 127, str(e)


def mcp_entry(extra: dict | None = None) -> dict:
    """The server entry an app's JSON config gets for Form Studio: this installation's launcher, its args, and any
    keys that app's format needs (VS Code: "type": "stdio")."""
    return {**(extra or {}), "command": mcp_command(), **({"args": mcp_args()} if mcp_args() else {})}


def _read_config_text(path: Path) -> str:
    """A config file's text whatever the editor saved it as: UTF-8 with or without a byte order mark (Notepad and
    other Windows editors add one), or UTF-16 with its mark."""
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


def _strip_jsonc(text: str) -> str:
    """JSON with comments (VS Code's mcp.json, Zed's settings) as plain JSON: // and /* */ comments outside strings
    and commas before a closing bracket are dropped."""
    out, i, n, in_str = [], 0, len(text), False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(ch)
            i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def _json_read(path: Path) -> tuple[dict, bool]:
    """(the JSON object in an MCP config file, whether the file has comments or trailing commas). {} when the file
    is missing, empty or only whitespace. Raises ValueError when it is neither JSON nor JSON with comments."""
    if not path.exists():
        return {}, False
    text = _read_config_text(path)
    if not text.strip():
        return {}, False
    try:
        data, jsonc = json.loads(text), False
    except ValueError:
        data, jsonc = json.loads(_strip_jsonc(text)), True
    if not isinstance(data, dict):
        raise ValueError(f"{path} does not hold a JSON object")
    return data, jsonc


def _json_load(path: Path) -> dict:
    """The JSON object in an MCP config file ({} when there is none). Raises ValueError on a file that is not JSON."""
    return _json_read(path)[0]


def _backup(path: Path) -> Path | None:
    if not path.exists():
        return None
    backup = path.with_name(path.name + f".bak-form-{int(time.time())}")
    shutil.copyfile(path, backup)
    return backup


def _json_register(path: Path, key: str = "mcpServers", extra: dict | None = None) -> Callable[[], str]:
    """Add (or point again) {"form": {...}} in a JSON MCP config, with a backup. Every other server in the file, and
    every other key, stays as it was. Refuses to touch unreadable files."""
    def act() -> str:
        try:
            data, jsonc = _json_read(path)
        except (ValueError, UnicodeDecodeError):
            raise RuntimeError(f"{path} is not valid JSON. Add Form Studio by hand: "
                               f'"{key}": {{"form": {json.dumps(mcp_entry(extra))}}}')
        if jsonc:                                   # rewriting it would drop the person's comments
            raise RuntimeError(f"{path} has comments, which Form Studio would lose by rewriting it. Add Form Studio "
                               f'by hand: "{key}": {{"form": {json.dumps(mcp_entry(extra))}}}')
        backup = _backup(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        servers = data.get(key)
        if not isinstance(servers, dict):
            servers = data[key] = {}
        servers["form"] = mcp_entry(extra)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return f"added “form” to {path}" + (f" (backup: {backup.name})" if backup else "")
    return act


def _json_unregister(path: Path, key: str = "mcpServers") -> str:
    """Remove Form Studio's entry from a JSON MCP config (backup first); other servers stay."""
    try:
        data, jsonc = _json_read(path)
    except (ValueError, UnicodeDecodeError):
        raise RuntimeError(f"{path} is not valid JSON; remove the “form” entry by hand.")
    servers = data.get(key)
    if not isinstance(servers, dict) or "form" not in servers:
        return f"Form Studio was not in {path}"
    if jsonc:                                       # rewriting it would drop the person's comments
        raise RuntimeError(f"{path} has comments, which Form Studio would lose by rewriting it; remove the “form” "
                           "entry by hand.")
    backup = _backup(path)
    del servers["form"]
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return f"removed “form” from {path}" + (f" (backup: {backup.name})" if backup else "")


def _json_has(path: Path, key: str = "mcpServers") -> bool:
    return _json_command(path, key) is not None


def _json_command(path: Path, key: str = "mcpServers") -> str | None:
    """The command Form Studio's entry in a JSON config starts ("" for an entry without one), None: no entry."""
    try:
        srv = (_json_read(path)[0].get(key) or {}).get("form")
    except (OSError, ValueError, AttributeError):          # UnicodeDecodeError is a ValueError
        return None
    if srv is None:
        return None
    return str(srv.get("command") or srv.get("serverUrl") or srv.get("url") or "") if isinstance(srv, dict) else ""


# ---- apps that use Form Studio's tools through a JSON config file ----------------------------------------------------

def _appdata() -> Path:
    """%APPDATA% of the home apps' settings are read from: inside HOME when a folder is set here (a test's home: an
    APPDATA of the real home, or of an isolated run's shared stand-in, would be read and written beside it)."""
    from .isolation import host_var
    if HOME is not None:
        return HOME / "AppData" / "Roaming"
    return Path(host_var("APPDATA") or _home() / "AppData" / "Roaming")


def _localappdata() -> Path:
    from .isolation import host_var
    if HOME is not None:
        return HOME / "AppData" / "Local"
    return Path(host_var("LOCALAPPDATA") or _home() / "AppData" / "Local")


def _app_installed(mac: str = "", win: str = "", clis: tuple = ()) -> bool:
    if mac and sys.platform == "darwin" and (Path("/Applications") / mac).exists():
        return True
    if mac and sys.platform == "darwin" and (_home() / "Applications" / mac).exists():
        return True
    if win and sys.platform.startswith("win") and (_localappdata() / "Programs" / win).exists():
        return True
    return any(shutil.which(c) for c in clis)


@dataclass
class JsonClient:
    """An app configured by a JSON file. paths[0] is where Form Studio writes; later paths are older places the same
    app read (written too when they already exist, and read when paths[0] has no entry)."""
    id: str
    label: str
    paths: list[Path]
    present: bool
    key: str = "mcpServers"
    extra: dict = field(default_factory=dict)
    restart: str = ""                 # what the person does afterwards, in plain words ("" : nothing)
    recommended: bool = True

    def targets(self) -> list[Path]:
        return [self.paths[0]] + [p for p in self.paths[1:] if p.exists()]

    def current(self) -> tuple[Path, str | None]:
        for p in self.paths:
            c = _json_command(p, self.key)
            if c is not None:
                return p, c
        return self.paths[0], None


def antigravity_paths() -> list[Path]:
    """Antigravity's MCP config: ~/.gemini/config/mcp_config.json (antigravity.google/docs/mcp), and the file earlier
    releases read, ~/.gemini/antigravity/mcp_config.json."""
    return [_home() / ".gemini" / "config" / "mcp_config.json", _home() / ".gemini" / "antigravity" / "mcp_config.json"]


def vscode_user_dir() -> Path:
    if sys.platform == "darwin":
        return _home() / "Library/Application Support/Code/User"
    if sys.platform.startswith("win"):
        return _appdata() / "Code" / "User"
    return _home() / ".config" / "Code" / "User"


def json_clients() -> list[JsonClient]:
    """Every app Form Studio can add its tools to by editing a JSON file, found on this computer or not (present)."""
    gem = _home() / ".gemini" / "settings.json"
    cur = _home() / ".cursor" / "mcp.json"
    desk = (_home() / "Library/Application Support/Claude/claude_desktop_config.json" if sys.platform == "darwin"
            else _appdata() / "Claude/claude_desktop_config.json" if sys.platform.startswith("win")
            else _home() / ".config/Claude/claude_desktop_config.json")
    ag = antigravity_paths()
    wind = _home() / ".codeium" / "windsurf" / "mcp_config.json"
    vsc = vscode_user_dir()
    return [
        JsonClient("agent.gemini", "Gemini CLI", [gem], bool(shutil.which("gemini")) or gem.parent.exists(),
                   restart="then start Gemini CLI again"),
        JsonClient("agent.cursor", "Cursor", [cur], cur.parent.exists() or _app_installed("Cursor.app", "cursor", ("cursor",)),
                   restart="then restart Cursor"),
        JsonClient("agent.desktop", "Claude Desktop", [desk],
                   desk.parent.exists() and (_app_installed("Claude.app") or sys.platform != "darwin"),
                   restart="then restart Claude Desktop", recommended=False),
        JsonClient("agent.antigravity", "Antigravity", ag,
                   ag[0].parent.exists() or ag[1].parent.exists() or _app_installed("Antigravity.app", "Antigravity", ("agy", "antigravity")),
                   restart="then press Refresh under Manage MCP Servers, or restart Antigravity"),
        JsonClient("agent.windsurf", "Windsurf", [wind], wind.parent.exists() or _app_installed("Windsurf.app", "Windsurf", ("windsurf",)),
                   restart="then press Refresh in Windsurf's MCP list, or restart Windsurf"),
        JsonClient("agent.vscode", "VS Code", [vsc / "mcp.json"], key="servers", extra={"type": "stdio"},
                   present=vsc.exists() or _app_installed("Visual Studio Code.app", "Microsoft VS Code", ("code",)),
                   restart="then start “form” from the MCP servers list in VS Code (or reload the window)"),
    ]


def json_client(iid: str) -> JsonClient | None:
    return next((c for c in json_clients() if c.id == iid), None)


def _register_all(c: JsonClient) -> Callable[[], str]:
    acts = [_json_register(p, c.key, c.extra) for p in c.targets()]
    return lambda: "; ".join(a() for a in acts)


def _json_item(c: JsonClient, mcp: str) -> Item:
    """Registered, missing, or registered to a path that is gone or another installation (then repaired)."""
    where, current = c.current()
    act = _register_all(c)
    after = f" ({c.restart})" if c.restart.startswith("then") else ""
    if current is None:
        return Item(c.id, c.label, "missing", f"Form Studio is not in {where}",
                    Fix(f"Add Form Studio to {where}{after}", action=act, recommended=c.recommended))
    if not current:
        return Item(c.id, c.label, "warn", f"The “form” entry in {where} has no command",
                    Fix(f"Point {c.label} at this installation", action=act, recommended=c.recommended))
    if re.match(r"(?i)^https?://", current):        # a server reached by URL (Form Studio's HTTP server): registered
        return Item(c.id, c.label, "ok", f"Form Studio is registered (by URL: {current})")
    if not Path(current).exists():
        return Item(c.id, c.label, "warn", f"Registered, but {current} no longer exists",
                    Fix(f"Point {c.label} at this installation{after}", action=act))
    if not _same(current, mcp):
        return Item(c.id, c.label, "warn", f"Registered to another Form Studio installation: {current}",
                    Fix(f"Point {c.label} at this installation{after}", action=act, recommended=False))
    return Item(c.id, c.label, "ok", "Form Studio is registered")


def unregister(iid: str) -> str:
    """Take Form Studio's tools out of one app or agent CLI. Other servers in its config stay."""
    c = json_client(iid)
    if c is not None:
        return "; ".join(_json_unregister(p, c.key) for p in c.paths if p.exists()) or "Form Studio was not registered"
    cmds = {"agent.claude": ["claude", "mcp", "remove", "--scope", "user", "form"],
            "agent.codex": ["codex", "mcp", "remove", "form"]}.get(iid)
    if not cmds:
        raise ValueError(f"Unknown app “{iid}”.")
    exe = shutil.which(cmds[0])
    if not exe:
        raise RuntimeError(f"{cmds[0]} is not installed.")
    # the full path: on Windows an npm-installed CLI is claude.cmd / codex.cmd, which CreateProcess does not find
    # from the bare name (shutil.which does, through PATHEXT)
    code, out = _run([exe] + cmds[1:])
    if code != 0:
        raise RuntimeError(out or f"{' '.join(cmds)} exited with {code}")
    return f"removed “form” ({' '.join(cmds)})"


def _codex_config() -> Path:
    return Path(os.environ.get("CODEX_HOME", _home() / ".codex")) / "config.toml"


_TOML_BARE = re.compile(r"[A-Za-z0-9_-]+")


def _toml_key(s: str, i: int) -> tuple[list[str], int]:
    """A dotted TOML key read from s at i: (its parts, the index after it). Bare, "basic" and 'literal' parts."""
    parts = []
    while True:
        while i < len(s) and s[i] in " \t":
            i += 1
        if i < len(s) and s[i] in "\"'":
            q, j, buf = s[i], i + 1, []
            while j < len(s) and s[j] != q:
                if q == '"' and s[j] == "\\" and j + 1 < len(s):
                    buf.append(s[j:j + 2])
                    j += 2
                    continue
                buf.append(s[j])
                j += 1
            raw = "".join(buf)
            parts.append(json.loads('"' + raw + '"') if q == '"' else raw)
            i = j + 1
        else:
            m = _TOML_BARE.match(s, i)
            if not m:
                return parts, i
            parts.append(m.group(0))
            i = m.end()
        while i < len(s) and s[i] in " \t":
            i += 1
        if i < len(s) and s[i] == ".":
            i += 1
            continue
        return parts, i


def _toml_statements(text: str) -> list[tuple[str, str]]:
    """The file cut into whole statements, each ("header" | "keyval" | "other", its text with its newlines): a value
    that runs over several lines (a multi-line string, an array, an inline table) stays in its statement, so a line of
    it that starts with [ is never read as a table header."""
    out, cur, kind = [], [], None
    depth, ml = 0, ""                                   # brackets open in a value; the multi-line string we are in
    for ln in text.splitlines(keepends=True):
        if not cur:
            t = ln.lstrip()
            kind = "header" if t.startswith("[") else "other" if (not t.strip() or t.startswith("#")) else "keyval"
        cur.append(ln)
        if kind == "keyval":                            # a header or a comment line holds no value
            i = 0
            while i < len(ln):
                c = ln[i]
                if ml:
                    if ln.startswith(ml, i):
                        i += 3
                        while i < len(ln) and ln[i] == ml[0]:      # up to two quotes may end the string itself
                            i += 1
                        ml = ""
                        continue
                    i += 2 if (ml == '"""' and c == "\\") else 1
                    continue
                if c == "#":
                    break
                if ln.startswith('"""', i) or ln.startswith("'''", i):
                    ml, i = ln[i:i + 3], i + 3
                    continue
                if c in "\"'":
                    j = i + 1
                    while j < len(ln) and ln[j] != c:
                        j += 2 if (c == '"' and ln[j] == "\\") else 1
                    i = j + 1
                    continue
                if c in "[{":
                    depth += 1
                elif c in "]}":
                    depth -= 1
                i += 1
        if not (depth > 0 or ml):
            out.append((kind, "".join(cur)))
            cur, depth = [], 0
    if cur:
        out.append((kind or "other", "".join(cur)))
    return out


def _toml_unregister(path: Path) -> str:
    """Remove Form Studio's server from Codex's config.toml: the [mcp_servers.form] table and its sub-tables, and a
    `form = {…}` or `form.command = …` line under [mcp_servers] (or a root `mcp_servers.form…` line). The file is
    edited as text, statement by statement (a multi-line array or string is never cut), so every other line stays as
    written; the result is read back with tomllib and written (with a backup) only when it is exactly the old
    settings without that one server."""
    import copy
    import tomllib
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return f"Form Studio was not in {path}"
    try:
        before = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise RuntimeError(f"{path} could not be read ({e}); it was left as it is") from None
    servers = before.get("mcp_servers")
    if not isinstance(servers, dict) or "form" not in servers:
        return f"Form Studio was not in {path}"
    out, table, skip = [], [], False
    for kind, st in _toml_statements(text):
        if kind == "header":
            t = st.lstrip()
            dbl = t.startswith("[[")
            table, _ = _toml_key(t, 2 if dbl else 1)
            skip = table[:2] == ["mcp_servers", "form"]
        elif kind == "keyval" and not skip:
            key, _ = _toml_key(st, 0)
            if (table + key)[:2] == ["mcp_servers", "form"]:
                continue
        if not skip:
            out.append(st)
    new = "".join(out)
    want = copy.deepcopy(before)
    del want["mcp_servers"]["form"]
    try:
        got = tomllib.loads(new)
    except tomllib.TOMLDecodeError:
        got = None
    if got is not None and not want["mcp_servers"] and "mcp_servers" not in got:
        del want["mcp_servers"]                         # only [mcp_servers.form] made the table: it goes with it
    if got != want:
        raise RuntimeError(f"Form Studio's entry in {path} could not be taken out safely; the file was left as it is. "
                           "Remove the [mcp_servers.form] table by hand.")
    backup = _backup(path)
    path.write_text(new, encoding="utf-8")
    return f"removed “form” from {path}" + (f" (backup: {backup.name})" if backup else "")


def remove_all(mcp: str | None = None) -> list[str]:
    """Take Form Studio's tools out of every app whose “form” entry starts this installation (the uninstaller runs it:
    `FORM.exe cli setup --remove-all`). An entry that starts another Form Studio installation is left as it is, and
    so is every other server. Returns what was done, one line per app; never raises."""
    mcp = mcp or mcp_command()
    out: list[str] = []

    def ours(cmd) -> bool:
        return bool(cmd) and _same(str(cmd).strip("'\""), mcp)

    def step(label, fn):
        try:
            out.append(f"{label}: {fn()}")
        except Exception as e:                       # noqa: BLE001 (an uninstall goes on)
            out.append(f"{label}: not changed ({e})")
    if ours(_claude_command()):
        if shutil.which("claude"):
            step("Claude Code", lambda: unregister("agent.claude"))
        else:
            step("Claude Code", lambda: _json_unregister(_home() / ".claude.json"))
    if ours(_codex_command()):
        if shutil.which("codex"):
            step("Codex", lambda: unregister("agent.codex"))
        else:
            step("Codex", lambda: _toml_unregister(_codex_config()))
    for c in json_clients():
        for p in c.paths:
            if p.exists() and ours(_json_command(p, c.key)):
                step(c.label, lambda p=p, c=c: _json_unregister(p, c.key))
    return out or ["No app starts this installation of Form Studio."]


def registered_here(mcp: str | None = None) -> list[str]:
    """The apps whose “form” entry starts this installation: what remove_all() would take Form Studio out of. Reads
    only; Settings › Modules › Remove everything names them before anything is changed."""
    mcp = mcp or mcp_command()

    def ours(cmd) -> bool:
        return bool(cmd) and _same(str(cmd).strip("'\""), mcp)
    out = []
    if ours(_claude_command()):
        out.append("Claude Code")
    if ours(_codex_command()):
        out.append("Codex")
    for c in json_clients():
        if any(p.exists() and ours(_json_command(p, c.key)) for p in c.paths):
            out.append(c.label)
    return out


def remove_modules(cfg: dict | None = None) -> list[str]:
    """Delete everything Form Studio downloaded for its modules (each module's own Remove, Settings › Modules): engine
    environments, models, example sets, the study library it installed and its own copies of programs. Designs,
    settings and programs installed by their own installers are never touched."""
    from . import config, installer
    from .modules import items
    cfg = cfg or config.load()
    out = []
    for sw in installer.REGISTRY:
        try:
            if not items.removable_paths(sw.id, cfg):
                continue
            out.append(items.remove(sw.id, cfg)["message"])
        except Exception as e:                       # noqa: BLE001
            out.append(f"{sw.label}: not removed ({getattr(e, 'message', None) or e})")
    return out or ["Form Studio had downloaded no modules."]


# ---- one-click install links -------------------------------------------------------------------------------------

def cursor_deeplink(name: str = "form", entry: dict | None = None) -> str:
    """Cursor's MCP install link (cursor.com/docs/mcp/install-links): config is the base64 of the server object only,
    without the mcpServers wrapper; the name travels in name=."""
    import base64
    from urllib.parse import quote
    cfg = base64.b64encode(json.dumps(entry or mcp_entry(), separators=(",", ":")).encode()).decode()
    return f"cursor://anysphere.cursor-deeplink/mcp/install?name={quote(name)}&config={quote(cfg, safe='')}"


def vscode_deeplink(name: str = "form", entry: dict | None = None, insiders: bool = False) -> str:
    """VS Code's MCP install link (code.visualstudio.com/api/extension-guides/ai/mcp): vscode:mcp/install?<the
    URL-encoded JSON of the server, its name included>. VS Code shows it for review before anything is added."""
    from urllib.parse import quote
    obj = {"name": name, **(entry or mcp_entry({"type": "stdio"}))}
    return ("vscode-insiders" if insiders else "vscode") + ":mcp/install?" + quote(json.dumps(obj, separators=(",", ":")), safe="")


def _claude_command() -> str | None:
    """Read Claude Code's user config directly. `claude mcp get` health-checks the server and can time out on a cold start."""
    try:
        srv = json.loads((_home() / ".claude.json").read_text(encoding="utf-8")).get("mcpServers", {}).get("form")
    except (OSError, ValueError):
        return None
    return srv.get("command") if srv else None


def _codex_command() -> str | None:
    import tomllib
    path = _codex_config()
    try:
        srv = tomllib.loads(path.read_text(encoding="utf-8")).get("mcp_servers", {}).get("form")
    except (OSError, ValueError):
        return None
    return srv.get("command") if srv else None


def _arg(a: str, windows: bool | None = None) -> str:
    """Quote one argument for the shell the register command runs in: cmd.exe on Windows, sh elsewhere. POSIX single
    quotes reach a Windows program literally, so `claude mcp add` stored 'C:\\...\\FORM.exe' with its quotes."""
    if (os.name == "nt") if windows is None else windows:
        return f'"{a}"' if re.search(r'[\s&()^%!"]', a) or not a else a
    return shlex.quote(a)


def _same(a: str, b: str) -> bool:
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return a == b


def _agent_item(iid, label, current, mcp, summary, add_cmds, replace_cmds) -> Item:
    if not current:
        return Item(iid, label, "missing", "Installed; Form Studio is not registered", Fix(summary, add_cmds))
    if current[:1] in "'\"" or current[-1:] in "'\"":
        return Item(iid, label, "warn", f"Registered with quotes around the path ({current}), so {label} cannot start it",
                    Fix(f"Register Form Studio with {label} again", replace_cmds))
    if not Path(current).exists():
        return Item(iid, label, "warn", f"Registered, but {current} no longer exists",
                    Fix(f"Point {label} at this installation", replace_cmds))
    if not _same(current, mcp):
        return Item(iid, label, "warn", f"Registered to another Form Studio installation: {current}",
                    Fix(f"Point {label} at this installation", replace_cmds, recommended=False))
    return Item(iid, label, "ok", "Form Studio is registered")


def agent_items(mcp: str | None = None) -> list[Item]:
    """One item per MCP-capable agent found on this computer: is FORM registered, and the fix if not.
    Shared by `form setup` and the installer registry (form/installer.py)."""
    mcp = mcp or mcp_command()
    tail = "".join(" " + _arg(a) for a in mcp_args())
    items: list[Item] = []
    if shutil.which("claude"):
        add = f"claude mcp add --scope user form -- {_arg(mcp)}{tail}"
        items.append(_agent_item("agent.claude", "Claude Code", _claude_command(), mcp, "Register Form Studio with Claude Code (user scope)",
                                 [add], ["claude mcp remove --scope user form", add]))
    if shutil.which("codex"):
        add = f"codex mcp add form -- {_arg(mcp)}{tail}"
        items.append(_agent_item("agent.codex", "Codex", _codex_command(), mcp, "Register Form Studio with Codex", [add],
                                 ["codex mcp remove form", add]))
    for c in json_clients():
        if c.present:
            items.append(_json_item(c, mcp))
    return items


def check(cfg: dict | None = None, studio=None) -> list[Item]:
    from . import config, slicer
    cfg = cfg or config.load()
    items: list[Item] = []
    mcp = mcp_command()

    # --- engine -----------------------------------------------------------
    v = sys.version_info
    items.append(Item("python", "Python 3.12", "ok" if (v.major, v.minor) == (3, 12) else "warn",
                      f"Running {v.major}.{v.minor}.{v.micro} at {sys.executable}",
                      None if (v.major, v.minor) == (3, 12) else
                      Fix("Reinstall Form Studio with uv's managed Python 3.12", ["uv tool upgrade --reinstall form-studio"])))
    try:
        if studio is not None:                                     # the app: reuse its running kernel
            kid = studio.kernel_id()
        else:
            from .worker import Kernel
            k = Kernel()
            kid = k.call("ping", timeout=120)["kernel"]
            k.stop()
        items.append(Item("kernel", "CAD kernel", "ok", kid))
    except Exception as e:                                         # broken wheel, missing OCP
        items.append(Item("kernel", "CAD kernel", "missing", f"build123d/OCP did not start: {e}",
                          Fix("Reinstall Form Studio and its CAD kernel", ["uv tool upgrade --reinstall form-studio"])))
    data = Path(cfg["data"]["dir"])
    try:
        data.mkdir(parents=True, exist_ok=True)
        probe = data / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        items.append(Item("data", "Project folder", "ok", str(data)))
    except OSError as e:
        items.append(Item("data", "Project folder", "missing", f"{data} is not writable: {e}",
                          Fix("Choose another folder", note="Set FORM_DATA=/some/folder or [data].dir in studio.toml.")))

    # --- slicer -----------------------------------------------------------
    from . import purpose as purpose_mod
    if not purpose_mod.printing(cfg):                              # 3D printing is off: nothing to set up
        items.append(Item("slicer", "Slicer", "info", "Not needed: 3D printing is off. Turn it on in Settings › General › Set up for to slice designs."))
    else:
        s = slicer.resolve(cfg)
        name = s.get("label") or "Bambu Studio"
        if s.get("available"):
            m = s["presets"]["machine"]["name"]
            env = s.get("envelope_mm")
            items.append(Item("slicer", f"Slicer ({name})", "ok",
                              f"{slicer.version(s['app'], s.get('kind', 'bambu'))} · {m} · " + " / ".join(v["name"] for k, v in s["presets"].items() if k != "machine")))
            if env and [round(x) for x in env] != [round(x) for x in cfg["printer"]["envelope_mm"]] \
                    and not (cfg["printer"].get("machine") or "").strip():
                items.append(Item("printer", "Printer size", "warn",
                                  f"The checks use {cfg['printer']['envelope_mm']} mm but {name} slices on {m} ({env[0]:.0f} × {env[1]:.0f} × {env[2]:.0f} mm)",
                                  Fix(f"Use the slicer's printer ({m}, {env[0]:.0f}×{env[1]:.0f}×{env[2]:.0f} mm)",
                                      action=_write_printer(cfg, m, env))))
            else:
                items.append(Item("printer", "Printer size", "ok", f"{cfg['printer']['name']} {cfg['printer']['envelope_mm']} mm"))
        else:
            installed = Path(s.get("app") or "/nonexistent").exists()
            if installed:
                items.append(Item("slicer", f"Slicer ({name})", "warn", s.get("reason", ""),
                                  Fix(f"Open {name} once and select your printer, filament and process",
                                      [f"open -a {name.replace(' ', '')}"] if sys.platform == "darwin" else [],
                                      recommended=False,
                                      note="Form Studio follows whatever is selected there. Re-run `form setup` afterwards.")))
            elif s.get("kind", "bambu") == "bambu":
                cmds, note = [], f"Download from {BAMBU_URL}"
                if sys.platform == "darwin" and shutil.which("brew"):
                    cmds = ["brew install --cask bambu-studio"]
                elif shutil.which("flatpak"):
                    cmds = ["flatpak install -y flathub com.bambulab.BambuStudio"]
                    note = "Then set [slicer].app to the AppImage or a wrapper script; flatpak apps need `flatpak run`."
                if s.get("chosen") == "auto":
                    note += " OrcaSlicer or PrusaSlicer work too; Form Studio uses the first one it finds."
                items.append(Item("slicer", "Slicer (Bambu Studio)", "missing",
                                  "Not found. Everything except slicing works without it; slices show as BLOCKED.",
                                  Fix("Install Bambu Studio (about 200 MB)", cmds, recommended=False, note=note)))
            else:
                hint = slicer.adapter(s["kind"]).install_hint()
                items.append(Item("slicer", f"Slicer ({name})", "missing",
                                  f"{s.get('reason') or 'Not found.'} Everything except slicing works without it; slices show as BLOCKED.",
                                  Fix(f"Install {name}", hint["cmds"], recommended=False, note=hint["note"])))
        # Other slicers on this machine (slicer workstream): listed so you can switch with [slicer].kind.
        try:
            for d in slicer.detect_all(cfg):
                if d["active"] or not d["installed"]:
                    continue
                what = (f"{d['version']} · would use " + " / ".join(d["presets"].values())) if d["available"] else d["reason"]
                items.append(Item(f"slicer.{d['kind']}", d["label"], "info",
                                  f"Installed, not in use. {what}. To use it, set [slicer].kind = \"{d['kind']}\" in studio.toml "
                                  "or pick it in the app (Brief, Printer context, Slicer)."))
        except Exception as e:                                         # detection must never break setup
            items.append(Item("slicer.detect", "Other slicers", "info", f"Could not check for other slicers: {e}"))

    # --- other CAD tools (optional bridges) ---------------------------------
    from . import cad_bridges
    osc = cad_bridges.find_openscad(cfg)
    items.append(Item("cad.openscad", "OpenSCAD (optional)", "ok" if osc else "info",
                      f"{cad_bridges.version(osc)} at {osc}. Designs can be written in OpenSCAD (mesh designs: no STEP)." if osc else
                      "Not found. Only needed for designs written in OpenSCAD; get it from https://openscad.org/downloads.html."))
    fc = cad_bridges.find_freecad(cfg)
    items.append(Item("cad.freecad", "FreeCAD (optional)", "ok" if fc else "info",
                      f"FreeCADCmd at {fc}. Each exported STEP is re-imported in FreeCAD as an extra check." if fc else
                      "Not found. Only needed for “Open in FreeCAD” and the FreeCAD re-import check; "
                      "get it from https://www.freecad.org/downloads.php."))

    # --- Blender (optional): illustrative renders; its 3D-Print Toolbox if installed ---------------------
    from .adapters import blender as bl
    b = bl.resolve(cfg)
    if b["available"]:
        tb = bl.print_toolbox(b["app"])
        items.append(Item("blender", "Blender (optional)", "ok", f"Blender {b['version']} found, used for illustrative renders · {b['app']}"))
        items.append(Item("blender.print3d", "Blender print checks", "ok" if tb["available"] else "info", tb["reason"]))
    else:
        items.append(Item("blender", "Blender (optional)", "info" if not b["app"] else "warn",
                          b["reason"] + " Only illustrative renders need it.",
                          Fix("Install Blender (about 400 MB, optional)", [], recommended=False,
                              note=f"Download from {bl.DOWNLOAD_URL}, or set [blender].app in studio.toml.")))

    # --- agents -----------------------------------------------------------
    items += agent_items(mcp)
    # --- chat in the desktop app (app setup workstream) ------------------------
    from . import installer
    if not installer.find_claude(cfg):
        m = installer.plan(installer.get("claude"))
        items.append(Item("chat.claude", "Claude Code (chat)", "missing",
                          "Not found. Chat in the app can run Claude Code on your account, or any other agent you choose "
                          "(Settings › Agents); everything else works without one.",
                          Fix("Install Claude Code", list(m.commands) if m else [], recommended=False,
                              note="Then sign in: the app does it under Settings, Modules; in a terminal run `claude auth login`. "
                                   f"Other ways to install: {installer.CLAUDE_DOCS}")))
    if not any(i.id.startswith("agent.") for i in items):
        items.append(Item("agent.none", "Coding agent", "info",
                          "No MCP-capable agent found. Install one (Claude Code, Codex, Gemini CLI, Cursor, …), then re-run "
                          "`form setup`. Chat in the app can also use a model provider's API or a local model. Without any, the "
                          "`form` CLI still works."))
    return items


def _user_config() -> Path:
    from .config import user_config
    return user_config()


def _write_printer(cfg, name, env):
    def act():
        path = Path(cfg["_path"]) if Path(cfg["_path"]).exists() else _user_config()
        text = path.read_text(encoding="utf-8") if path.exists() else "# Form Studio configuration (written by `form setup`)\n"
        if path.exists():
            shutil.copyfile(path, path.with_name(path.name + f".bak-form-{int(time.time())}"))
        block = f'[printer]\nname = "{name}"\nenvelope_mm = [{env[0]:g}, {env[1]:g}, {env[2]:g}]\nplate_margin_mm = 2.0\n'
        import re
        if re.search(r"(?m)^\[printer\]", text):
            text = re.sub(r"(?ms)^\[printer\]\n.*?(?=^\[|\Z)", block + "\n", text)
        else:
            text = text.rstrip() + "\n\n" + block
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return f"wrote [printer] to {path}"
    return act


# ---- terminal UI ------------------------------------------------------------

def _c(code, s):
    out = sys.stdout                     # None in a windowed build with no console
    tty = out is not None and hasattr(out, "isatty") and out.isatty()
    return f"\033[{code}m{s}\033[0m" if tty and not os.environ.get("NO_COLOR") else s


MARK = {"ok": _c("32", "✔"), "missing": _c("31", "✘"), "warn": _c("33", "▲"), "info": _c("36", "i")}


def _apply(item: Item, dry: bool) -> tuple[bool, str]:
    f = item.fix
    if f.action:
        if dry:
            return True, "(dry run) would edit a config file"
        try:
            return True, f.action()
        except Exception as e:
            return False, str(e)
    if not f.commands:
        return False, f.note or "Nothing to run automatically."
    for cmd in f.commands:
        print("   $", cmd)
        if dry:
            continue
        # no terminal stdin: Bun-based CLIs (claude) crash on /dev/tty with "EINVAL: invalid argument, kqueue" on macOS
        code = subprocess.call(cmd, shell=True, stdin=subprocess.DEVNULL)
        if code != 0:
            return False, f"exited with {code}"
    return True, "done" if not dry else "(dry run)"


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="form setup", description="Find what Form Studio needs, and fix what you choose.")
    ap.add_argument("--check", action="store_true", help="report as JSON, change nothing")
    ap.add_argument("--yes", action="store_true", help="apply recommended fixes and install recommended software without asking")
    ap.add_argument("--dry-run", action="store_true", help="show what would run")
    ap.add_argument("--auto", action="store_true", help="hands-free: install everything needed, wait where you must act "
                                                       "(sign in, a download page) and continue by itself")
    ap.add_argument("--no-wait", action="store_true", help="with --auto: skip what needs you instead of waiting")
    ap.add_argument("--remove", metavar="ID", help="take Form Studio's tools out of one app (agent.cursor, "
                                                    "agent.antigravity, agent.vscode, …); its other servers stay")
    ap.add_argument("--remove-all", action="store_true", help="take Form Studio's tools out of every app that starts "
                                                                   "this installation (the uninstaller runs it)")
    ap.add_argument("--modules", action="store_true", help="with --remove-all: also delete every module Form Studio "
                                                            "downloaded (designs and settings stay)")
    a = ap.parse_args(argv)
    if a.remove_all:
        for line in remove_all():
            print(line)
        if a.modules:
            for line in remove_modules():
                print(line)
        return 0
    if a.remove:
        try:
            print(unregister(a.remove if a.remove.startswith("agent.") else "agent." + a.remove))
            return 0
        except (ValueError, RuntimeError) as e:
            print(f"{MARK['missing']} {e}")
            return 1
    if a.auto:
        return _auto(not a.no_wait, a.dry_run)
    items = check()
    if a.check:
        print(json.dumps({"items": [i.public() for i in items], "mcp_command": mcp_command(),
                          "ready": all(i.status in ("ok", "info") for i in items if i.id in ("kernel", "data"))}, indent=1))
        return 0
    print(_c("1", "\nFORM setup") + _c("2", f"   ({mcp_command()})\n"))
    fixable = []
    for i in items:
        line = f" {MARK[i.status]} {i.label:<24} {i.detail}"
        if i.fix:
            fixable.append(i)
            line += _c("2", f"   [{len(fixable)}]")
        print(line)
    if not fixable:
        if a.yes:
            return _install_recommended(a.dry_run)
        print(_c("32", "\nEverything Form Studio uses is set up.") + " Ask your agent for a part, or run `form serve` for the bench.\n")
        return 0
    print()
    for n, i in enumerate(fixable, 1):
        tag = "" if i.fix.recommended else _c("2", " (optional)")
        print(f"  [{n}] {i.fix.summary}{tag}")
        for c in i.fix.commands:
            print(_c("2", f"        $ {c}"))
        if i.fix.note:
            print(_c("2", f"        {i.fix.note}"))
    rec = [n for n, i in enumerate(fixable, 1) if i.fix.recommended]
    if a.yes:
        pick = rec
    else:
        try:
            ans = input(f"\nSet up which? [Enter = recommended {','.join(map(str, rec)) or 'none'} · a = all · 1,3 · n = none] ").strip().lower()
        except EOFError:
            ans = "n"
        pick = rec if ans == "" else (list(range(1, len(fixable) + 1)) if ans in ("a", "all") else
                                      [] if ans in ("n", "no", "none", "q") else
                                      [int(x) for x in ans.replace(" ", "").split(",") if x.isdigit() and 1 <= int(x) <= len(fixable)])
    if not pick:
        print("Nothing changed.")
        return 0
    failed = 0
    for n in pick:
        i = fixable[n - 1]
        print(f"\n→ {i.fix.summary}")
        ok, msg = _apply(i, a.dry_run)
        print(f"  {MARK['ok'] if ok else MARK['missing']} {msg}")
        failed += not ok
    if not a.dry_run:
        after = {i.id: i for i in check()}
        print(_c("1", "\nAfter setup"))
        for n in pick:
            i = after.get(fixable[n - 1].id)
            if i:
                print(f" {MARK[i.status]} {i.label:<24} {i.detail}")
    if a.yes:
        failed += _install_recommended(a.dry_run)
    print("\nRestart your agent so it loads Form Studio. Then ask it: “design me a Gridfinity bin for my screwdrivers”.\n")
    return 1 if failed else 0


def _auto(wait: bool, dry: bool) -> int:
    """`form setup --auto`: the app's hands-free first start, in a terminal (form/installer.py AutoJob)."""
    from . import config, installer
    cfg = config.load()
    ids = installer.auto_ids(installer.survey(cfg))
    print(_c("1", "\nForm Studio setup") + _c("2", "   (hands-free; every command is printed before it runs)\n"))
    if not ids:
        print(_c("32", "Everything Form Studio needs is already here.\n"))
        return 0
    if dry:
        for i in ids:
            print(f"  would set up: {installer.get(i).label}")
        return 0
    def echo(line):
        print("   " + line)
    job = installer.run_auto(cfg, echo=echo, wait=wait)
    failed = 0
    for st in job.steps:
        ok = st["state"] == "done"
        mark = MARK["ok"] if ok else MARK["info"] if st["state"] == "skipped" else MARK["missing"]
        print(f" {mark} {st['label']:<28} {st['message']}")
        failed += st["state"] in ("failed", "cancelled")
    return 1 if failed else 0


def _install_recommended(dry: bool) -> int:
    """`form setup --yes`: install what the registry (form/installer.py) marks recommended and missing. No questions;
    each command is printed before it runs. Sign-in is never automatic."""
    from . import config, installer
    cfg = config.load()
    rows = installer.survey(cfg)
    ids = installer.recommended_ids(rows)
    by = {r["id"]: r for r in rows}
    if not ids:
        print(_c("32", "\nNothing recommended is missing."))
    else:
        print(_c("1", "\nInstalling recommended software"))
        for i in ids:
            print(f"  {by[i]['label']}" + (f" ({by[i]['size']})" if by[i]["size"] else ""))
            for c in by[i]["plan"]["commands"]:
                print(_c("2", f"        $ {c}"))
    failed = 0
    if ids and not dry:
        job = installer.run_blocking(cfg, ids, echo=lambda line: print("   " + line))
        for st in job.steps:
            ok = st["state"] == "done"
            print(f" {MARK['ok'] if ok else MARK['missing']} {st['label']:<24} {st['message']}")
            failed += not ok
    elif ids:
        print("  (dry run: nothing was installed)")
    sign = by.get("claude.signin")
    if sign and sign["status"] == "missing":
        print("\nClaude Code is not signed in. Sign in from the Form Studio app (Settings, Modules), or run: claude auth login")
    return failed
