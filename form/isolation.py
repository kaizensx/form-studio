"""Isolation from the person's own computer: whether Form Studio may read the host user's state.

Host state is anything Form Studio did not make itself and finds in the home folder: slicer presets and printer
profiles (Bambu Studio, OrcaSlicer, PrusaSlicer, ...), other apps' MCP and agent settings (~/.claude, ~/.gemini,
~/.codex, ...), Form Studio's own ~/.config/form-studio, the library in ~/FORM-library, model caches, apps installed
under ~/Applications, and so on.

In normal use it is read as always. A run is isolated (tests, interface journeys, CI, benchmark harnesses) when:

  * FORM_ISOLATED=1 (FORM_ISOLATED=0 turns isolation off whatever else is set);
  * FORM_HOST_HOME names a stand-in home folder;
  * FORM_CONFIG names a studio.toml inside the temporary folder; or
  * FORM_DATA names a folder inside the temporary folder.

A Project folder or a studio.toml elsewhere (another disk, a NAS, D:\\FORM) is a person's choice, never a run's,
so it reads the host as always. The app passes its own state to the tool servers it starts (FORM_ISOLATED).

An isolated run reads host locations from a stand-in home instead of the real one: FORM_HOST_HOME, else
FORM_APPS_HOME (the interface journeys' folder for app settings), else a folder of the run's own in the temporary
folder (one per FORM_DATA/FORM_CONFIG) that nothing fills with host state.
Everything that looks in the home folder for host state goes through host_home() or expand().
"""
from __future__ import annotations

import hashlib
import os
import re
import tempfile
from pathlib import Path

_OFF = {"0", "false", "no", "off"}
_ON = {"1", "true", "yes", "on"}


def _under(p: Path, root: Path) -> bool:
    """p is root or inside it. Compared resolved (links, and on Windows 8.3 short names such as RUNNER~1 that the
    temporary folder may be given as) and as written, case-folded where the file system ignores case."""
    def inside(a: str, b: str) -> bool:
        a, b = os.path.normcase(a), os.path.normcase(b)
        try:
            return os.path.commonpath([a, b]) == b
        except ValueError:                                  # another drive, or one relative and one absolute
            return False
    try:
        if inside(os.path.realpath(p), os.path.realpath(root)):
            return True
    except OSError:
        pass
    return inside(os.path.abspath(p), os.path.abspath(root))


def _native(s: str, path=os.path) -> str:
    """A path written with "/" (~/Library/x, a stand-in home joined to it) in the separators of this system: on
    Windows "\\", as Path and the programs that are handed it write it; elsewhere s as it is."""
    return path.normpath(s) if path.sep == "\\" and s else s


def isolated(env: dict | None = None) -> bool:
    """True when this run must not read the host user's state (see the module docstring)."""
    env = os.environ if env is None else env
    flag = (env.get("FORM_ISOLATED") or "").strip().lower()
    if flag in _OFF:
        return False
    if flag in _ON or env.get("FORM_HOST_HOME"):
        return True
    tmp = Path(tempfile.gettempdir())
    for var in ("FORM_CONFIG", "FORM_DATA"):
        v = env.get(var)
        if v and _under(Path(v).expanduser(), tmp):
            return True
    return False


def host_home(env: dict | None = None) -> Path:
    """The home folder host state is read from: the real one in normal use, a stand-in when isolated."""
    env = os.environ if env is None else env
    for var in ("FORM_HOST_HOME", "FORM_APPS_HOME"):
        if env.get(var):
            return Path(env[var]).expanduser()
    if not isolated(env):
        return Path.home()
    # beside the run, never inside its data folder (a folder there would be one more thing in the person's designs)
    key = hashlib.sha256(str(env.get("FORM_DATA") or env.get("FORM_CONFIG") or "").encode()).hexdigest()[:12]
    uid = os.getuid() if hasattr(os, "getuid") else 0
    return Path(tempfile.gettempdir()) / f"form-isolated-home-{uid}-{key}"


_WIN_VARS = {"APPDATA": ("AppData", "Roaming"), "LOCALAPPDATA": ("AppData", "Local"), "USERPROFILE": (),
             "HOME": (), "XDG_CONFIG_HOME": (".config",), "XDG_DATA_HOME": (".local", "share"),
             "XDG_CACHE_HOME": (".cache",)}


def host_var(name: str, env: dict | None = None) -> str | None:
    """A host-location environment variable (APPDATA, LOCALAPPDATA, XDG_CONFIG_HOME, ...), mapped into the stand-in
    home when isolated; None when it is not set and the run is not isolated."""
    env = os.environ if env is None else env
    if not stand_in(env):
        return env.get(name)
    parts = _WIN_VARS.get(name)
    if parts is None:
        return env.get(name)
    return str(host_home(env).joinpath(*parts))


def expand(p: str | os.PathLike, env: dict | None = None) -> str:
    """os.path.expandvars(os.path.expanduser(p)) for a host location (a slicer's preset folder, an app's settings):
    ~ and the home-folder variables point into host_home() when isolated, so nothing of the real home is read."""
    env = os.environ if env is None else env
    s = str(p)
    if not stand_in(env):
        return os.path.expandvars(os.path.expanduser(s))
    home = str(host_home(env))
    if s == "~" or s.startswith(("~/", "~\\")):
        s = home + s[1:]

    def sub(m: re.Match) -> str:
        name = m.group(1) or m.group(2) or m.group(3)
        v = host_var(name, env)
        return v if v is not None else m.group(0)
    return _native(re.sub(r"%(\w+)%|\$\{(\w+)\}|\$(\w+)", sub, s))


def host_path(p: str | os.PathLike, env: dict | None = None) -> Path:
    """Path(expand(p))."""
    return Path(expand(p, env))


def stand_in(env: dict | None = None) -> bool:
    """True when host locations are read from a stand-in home (FORM_HOST_HOME, FORM_APPS_HOME or an isolated run)."""
    env = os.environ if env is None else env
    return bool(env.get("FORM_HOST_HOME") or env.get("FORM_APPS_HOME")) or isolated(env)


def child_env(env: dict | None = None) -> dict | None:
    """The environment for another program that reads or writes host state (an agent CLI's `mcp add`/`mcp remove`):
    its home-folder variables pointed at the stand-in home when there is one; None (inherit) in normal use."""
    env = os.environ if env is None else env
    if not stand_in(env):
        return None
    home = str(host_home(env))
    out = dict(env, HOME=home, USERPROFILE=home)
    for name in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        if name in env:
            out[name] = host_var(name, env)
    return out
