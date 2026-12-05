"""Is a folder of programs on the person's own PATH (the one their terminal gets), and, on Windows, put it there.

Form Studio adds ~/.local/bin and npm's global folder to its own process (installer.ensure_user_bin_on_path), so it
finds `claude`, `codex` or `gemini` either way. The person's terminal does not get that. The official Claude Code
installer for Windows puts claude.exe in %USERPROFILE%\\.local\\bin and does not add that folder to PATH, so `claude`
was "not recognized" in a terminal even though Form Studio had installed it.

    Windows        the folder is appended to the user PATH in the registry (HKCU\\Environment, value Path,
                   REG_EXPAND_SZ): existing entries are kept as they are, nothing is added twice, and Windows is told
                   (WM_SETTINGCHANGE) so programs started afterwards see it. A terminal that was already open keeps
                   its old PATH: the setup row says to reopen it.
    macOS, Linux   nothing is edited. When the login shell's PATH lacks the folder, the row says the one line that
                   adds it.
"""
from __future__ import annotations

import ntpath
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

_LOCK = threading.Lock()
_LOGIN: dict = {}                 # {"path": [..] | None}: the login shell's PATH, asked once per process
_NPM: dict = {}                   # {"bin": Path | None}
_ADDED: set[str] = set()          # folders this process added to the Windows user PATH (the note stays for the session)


def windows(platform: str | None = None) -> bool:
    return (platform or sys.platform).startswith("win")


def _norm(entry: str) -> str:
    """One PATH entry as Windows compares it: variables expanded, no trailing slash, case folded."""
    e = ntpath.expandvars(entry.strip().strip('"'))           # %VAR% as Windows writes it, on any OS (tests)
    return ntpath.normcase(e).rstrip("\\")


def merged(existing: str, folder: str) -> str | None:
    """The user PATH with `folder` appended, or None when it is already there. Existing entries are kept verbatim
    (including %VARIABLES% and empty entries); only a trailing separator is reused."""
    want = _norm(folder)
    if any(_norm(p) == want for p in existing.split(";") if p.strip()):
        return None
    if not existing.strip():
        return folder
    return existing + ("" if existing.endswith(";") else ";") + folder


# ---- Windows registry (patched in tests) -------------------------------------------------------------------------

def _reg_read(machine: bool = False) -> tuple[str, int | None]:
    """(value, registry type) of Path; ("", None) when it is not set."""
    import winreg
    if machine:
        root, sub = winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
    else:
        root, sub = winreg.HKEY_CURRENT_USER, "Environment"
    try:
        with winreg.OpenKey(root, sub, 0, winreg.KEY_READ) as k:
            v, t = winreg.QueryValueEx(k, "Path")
            return str(v or ""), t
    except FileNotFoundError:
        return "", None


def _reg_write(value: str) -> None:
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "Path", 0, winreg.REG_EXPAND_SZ, value)


def _broadcast() -> None:
    """Tell running programs (Explorer, so new terminals) that the environment changed. Never raises."""
    try:
        import ctypes
        from ctypes import wintypes
        res = ctypes.c_size_t(0)
        ctypes.windll.user32.SendMessageTimeoutW(wintypes.HWND(0xFFFF), 0x001A, 0, "Environment", 0x0002, 5000,
                                                 ctypes.byref(res))
    except Exception:                                    # noqa: BLE001
        pass


def windows_entries() -> list[str]:
    out = []
    for machine in (False, True):
        try:
            v, _t = _reg_read(machine)
        except Exception:                                # noqa: BLE001
            v = ""
        out += [p for p in v.split(";") if p.strip()]
    return out


def add_to_user_path(folder: str) -> bool:
    """Append `folder` to the Windows user PATH. True when it was added now, False when it was already on the user
    or system PATH. Raises OSError when the registry cannot be written."""
    with _LOCK:
        want = _norm(folder)
        if any(_norm(p) == want for p in windows_entries()):
            return False
        cur, _t = _reg_read(False)
        new = merged(cur, folder)
        if new is None:
            return False
        _reg_write(new)
        _ADDED.add(want)
    _broadcast()
    return True


# ---- POSIX: the login shell's PATH ---------------------------------------------------------------------------------

def login_path() -> list[str] | None:
    """PATH as a new terminal gets it (the login shell, interactive, so .zshrc and .bashrc count). None: unknown."""
    with _LOCK:
        if "path" in _LOGIN:
            return _LOGIN["path"]
        shell = os.environ.get("SHELL") or "/bin/sh"
        got = None
        try:
            r = subprocess.run([shell, "-ilc", "env"], capture_output=True, text=True, timeout=8,
                               stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace", cwd=tempfile.gettempdir())
            for line in r.stdout.splitlines():
                if line.startswith("PATH="):
                    got = [p for p in line[5:].split(":") if p]
        except (OSError, subprocess.SubprocessError):
            got = None
        _LOGIN["path"] = got
        return got


def on_path(folder: str, platform: str | None = None) -> bool | None:
    """Is `folder` on the PATH a terminal opened now would get? None: could not tell."""
    if windows(platform):
        want = _norm(folder)
        try:
            return any(_norm(p) == want for p in windows_entries())
        except Exception:                                # noqa: BLE001
            return None
    lp = login_path()
    if lp is None:
        return None
    want = os.path.realpath(os.path.expanduser(folder)).rstrip("/")
    return any(os.path.realpath(os.path.expanduser(p)).rstrip("/") == want for p in lp)


def hint(folder: str, platform: str | None = None, shell: str | None = None) -> str:
    """The one line that puts `folder` on PATH for new terminals (the person runs it; Form Studio edits nothing)."""
    if windows(platform):
        f = folder.replace("'", "''")
        return ("powershell -NoProfile -Command \"[Environment]::SetEnvironmentVariable('Path', "
                f"[Environment]::GetEnvironmentVariable('Path','User') + ';{f}', 'User')\"")
    home = str(Path.home())
    shown = "$HOME" + folder[len(home):] if folder.startswith(home + "/") else folder
    name = Path(shell or os.environ.get("SHELL") or "").name
    if name == "fish":
        return f"fish_add_path {shlex.quote(folder)}"
    rc = "~/.zshrc" if name == "zsh" else "~/.bashrc" if name == "bash" else "~/.profile"
    return f"echo 'export PATH=\"{shown}:$PATH\"' >> {rc}"


def note(folder: str, label: str, platform: str | None = None, persist: bool = True) -> str:
    """What the setup row says about `folder` for a program (`label`) found in it; "" when nothing needs saying.
    On Windows (persist=True) the folder is added to the user PATH first."""
    if windows(platform):
        if persist and windows():
            try:
                added = add_to_user_path(folder)
            except Exception as e:                       # noqa: BLE001
                return (f"{folder} is not on your PATH, and adding it did not work ({type(e).__name__}). To use "
                        f"{label} in a terminal, run once: {hint(folder, platform)}")
            if added or _norm(folder) in _ADDED:
                return (f"Added {folder} to your PATH. A terminal opened before this needs to be reopened to "
                        f"find {label}.")
            return ""
        there = on_path(folder, platform)
        return "" if there in (True, None) else f"{folder} is not on your PATH. To use {label} in a terminal, run once: {hint(folder, platform)}"
    there = on_path(folder, platform)
    if there is False:
        return (f"{folder} is not on your terminal's PATH. To use {label} there, run once: {hint(folder, platform)} "
                "and open a new terminal.")
    return ""


# ---- npm's global folder -------------------------------------------------------------------------------------------

def npm_bin() -> Path | None:
    """Where `npm install -g` puts commands: the prefix itself on Windows, <prefix>/bin elsewhere. Asked once."""
    with _LOCK:
        if "bin" in _NPM:
            return _NPM["bin"]
        _NPM["bin"] = None
        npm = shutil.which("npm")
        if npm:
            try:
                r = subprocess.run([npm, "prefix", "-g"], capture_output=True, text=True, timeout=15,
                                   stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace",
                                   cwd=tempfile.gettempdir())
                pre = r.stdout.strip().splitlines()[-1].strip() if r.returncode == 0 and r.stdout.strip() else ""
                if pre:
                    _NPM["bin"] = Path(pre) if windows() else Path(pre) / "bin"
            except (OSError, subprocess.SubprocessError, IndexError):
                pass
        return _NPM["bin"]


_WIDE: dict = {}                  # {"done": True} once this process's PATH was widened


def known_dirs(platform: str | None = None, home: Path | None = None, env: dict | None = None) -> list[str]:
    """Folders agent CLIs and model servers install into, whether or not a desktop app was started with them on PATH:
    official install scripts (~/.local/bin), Homebrew, npm's global folder, Volta, Bun, Deno, Cargo, nvm's current
    Node, and on Windows npm's roaming folder and the per-user Programs folders. Only folders that exist."""
    env = os.environ if env is None else env
    home = home or Path.home()
    out: list[Path] = [home / ".local" / "bin"]
    if windows(platform):
        appdata, local = env.get("APPDATA"), env.get("LOCALAPPDATA")
        if appdata:
            out.append(Path(appdata) / "npm")
        if local:
            lp = Path(local)
            out += [lp / "agy" / "bin", lp / "qwen-code" / "bin", lp / "Programs" / "OpenAI" / "Codex" / "bin",
                    lp / "Programs" / "Ollama", lp / "Microsoft" / "WinGet" / "Links",
                    lp / "Volta" / "bin", lp / "pnpm"]
        out += [home / ".bun" / "bin", home / ".cargo" / "bin", home / "scoop" / "shims"]
    else:
        out += [Path("/opt/homebrew/bin"), Path("/usr/local/bin"), home / ".npm-global" / "bin", home / ".volta" / "bin",
                home / ".bun" / "bin", home / ".deno" / "bin", home / ".cargo" / "bin", home / "bin",
                home / ".local" / "share" / "pnpm", home / "Library" / "pnpm", home / ".opencode" / "bin"]
        nvm = env.get("NVM_BIN")
        if nvm:
            out.append(Path(nvm))
        else:
            vers = home / ".nvm" / "versions" / "node"
            try:
                newest = sorted((d for d in vers.iterdir() if d.is_dir()), key=lambda d: d.name)[-1:] if vers.is_dir() else []
            except OSError:
                newest = []
            out += [d / "bin" for d in newest]
    seen, res = set(), []
    for d in out:
        try:
            ok = d.is_dir()
        except OSError:
            ok = False
        if ok and str(d) not in seen:
            seen.add(str(d))
            res.append(str(d))
    return res


def widen_process_path(force: bool = False) -> list[str]:
    """Give this process (and every agent CLI it starts) the PATH a new terminal would have. A desktop app started
    from the Dock, Finder, the Start menu or a launcher gets a minimal PATH, so `gemini`, `codex`, `agy` or `node`
    were "not installed" in the chat although they work in a terminal. Adds, after the entries already there: the
    login shell's PATH (macOS, Linux), the user and machine PATH from the registry (Windows: a CLI installed after
    Form Studio started), npm's global folder and the known install folders. Nothing is removed or reordered; asked
    once per process. Returns the folders added. FORM_NO_PATH_WIDEN=1 turns it off (tests that need a bare PATH, so
    what is installed on the test machine is not found)."""
    if os.environ.get("FORM_NO_PATH_WIDEN") == "1":
        return []
    with _LOCK:
        if _WIDE.get("done") and not force:
            return []
        _WIDE["done"] = True
    extra: list[str] = []
    try:
        if windows():
            extra += [os.path.expandvars(p.strip()) for p in windows_entries()]
        else:
            extra += login_path() or []
    except Exception:                                    # noqa: BLE001 (widening must never break detection)
        pass
    extra += known_dirs()
    parts = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    have = {_norm(p) for p in parts}
    added: list[str] = []

    def add(ps):
        for p in ps:
            if p and _norm(p) not in have and os.path.isdir(p):
                have.add(_norm(p))
                added.append(p)
        if added:
            os.environ["PATH"] = os.pathsep.join(parts + added)

    add(extra)
    try:                                                 # npm is now findable: its global folder too
        with _LOCK:
            if _NPM.get("bin") is None:
                _NPM.pop("bin", None)
        nb = npm_bin()
        add([str(nb)] if nb else [])
    except Exception:                                    # noqa: BLE001
        pass
    return added


def reset() -> None:
    """Forget what was asked (tests)."""
    with _LOCK:
        _LOGIN.clear()
        _NPM.clear()
        _ADDED.clear()
        _WIDE.clear()
