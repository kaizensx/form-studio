"""The desktop app's start, made visible: a startup log, a native error dialog, a safe graphics mode and --diagnose.

A windowed build has no console, so a start that fails would otherwise leave no trace. Every start of the app writes
a short log (version, system, Qt, the graphics mode chosen, each phase with its time) to the log folder:

    Windows   %LOCALAPPDATA%\\Form Studio\\logs
    macOS     ~/Library/Logs/Form Studio
    Linux     $XDG_STATE_HOME/form-studio/logs (~/.local/state/form-studio/logs)

FORM_LOG_DIR moves it. The last KEEP runs are kept. faulthandler writes a hard crash (a crash in native code) into the
same file while the app starts. An exception that ends the start, an interface that does not load, or a window that
never appears is written there with its full traceback and shown in the system's own dialog (no Qt needed): its
one line, where the log is, and where to report it.

Only standard library here: packaging/entry.py imports this before anything else, so a failing import is caught too.
"""
from __future__ import annotations

import os
import platform as _platform
import re
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

ISSUES_URL = "https://github.com/kaizensx/form-studio/issues"
KEEP = 5                         # startup logs kept (the newest)
FIRST_FRAME_S = 20.0             # after the interface has loaded: no frame drawn by then is a graphics failure
NO_WINDOW_S = 150.0              # from the process start: no window yet is reported (dialog), with every thread's stack
SAFE_KEY = "gpu/safeGraphics"    # QSettings: the safe graphics mode chosen after a failed start
TRUE = ("1", "true", "yes", "on")


# ---- where ---------------------------------------------------------------------------------------------------------

def log_dir(platform: str | None = None, env=None, home: Path | None = None) -> Path:
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    home = Path.home() if home is None else home
    if env.get("FORM_LOG_DIR"):
        return Path(env["FORM_LOG_DIR"]).expanduser()
    if platform == "win32":
        base = env.get("LOCALAPPDATA") or str(home / "AppData" / "Local")
        return Path(base) / "Form Studio" / "logs"
    if platform == "darwin":
        return home / "Library" / "Logs" / "Form Studio"
    base = env.get("XDG_STATE_HOME") or str(home / ".local" / "state")
    return Path(base) / "form-studio" / "logs"


def prune(folder: Path, keep: int = KEEP, pattern: str = "startup-*.log") -> list[Path]:
    """Remove all but the newest `keep` files matching pattern; returns what was removed."""
    try:
        files = sorted(folder.glob(pattern), key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
    except OSError:
        return []
    gone = []
    for p in files[keep:]:
        try:
            p.unlink()
            gone.append(p)
        except OSError:
            pass
    return gone


# ---- the log -------------------------------------------------------------------------------------------------------

class StartupLog:
    """One run's startup log. Never raises: a log that cannot be written is a log that is not written."""

    def __init__(self, folder: Path | None = None, kind: str = "startup", keep: int = KEEP):
        self.t0 = time.time()
        self.path: Path | None = None
        self.f = None
        self.done = False
        folder = log_dir() if folder is None else Path(folder)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(self.t0))
            self.path = folder / f"{kind}-{stamp}-{os.getpid()}.log"
            self.f = open(self.path, "w", encoding="utf-8", errors="replace")   # noqa: SIM115 - open for the run
            prune(folder, keep, f"{kind}-*.log")
        except OSError:
            self.path, self.f = None, None

    def line(self, text: str) -> None:
        if self.f is None:
            return
        try:
            self.f.write(text.rstrip("\n") + "\n")
            self.f.flush()
        except (OSError, ValueError):
            pass

    def phase(self, name: str, **info) -> None:
        extra = " ".join(f"{k}={v}" for k, v in info.items())
        self.line(f"+{time.time() - self.t0:7.3f}s  {name}" + (f"  {extra}" if extra else ""))

    def header(self, argv=()) -> None:
        from .. import __version__
        self.line(f"Form Studio {__version__}  {time.strftime('%Y-%m-%d %H:%M:%S %z', time.localtime(self.t0))}")
        self.line(f"system: {_platform.platform()}  machine: {_platform.machine()}  python: {sys.version.split()[0]}")
        self.line(f"executable: {sys.executable}  frozen: {bool(getattr(sys, 'frozen', False))}")
        self.line(f"arguments: {list(argv)}")
        where = zip_temp_run(sys.executable) if getattr(sys, "frozen", False) else ""
        if where:
            self.line(f"note: {where}")

    def exception(self, exc_info=None, what: str = "uncaught exception") -> None:
        tp, e, tb = exc_info or sys.exc_info()
        self.phase(f"FAILED: {what}")
        self.line("".join(traceback.format_exception(tp, e, tb)))

    def arm_faulthandler(self) -> bool:
        """A hard crash writes every thread's stack into this log (until ready() hands it back)."""
        if self.f is None:
            return False
        try:
            import faulthandler
            faulthandler.enable(self.f, all_threads=True)
            return True
        except Exception:                              # noqa: BLE001
            return False

    def dump_stacks(self, why: str) -> None:
        self.phase(why)
        if self.f is None:
            return
        try:
            import faulthandler
            faulthandler.dump_traceback(self.f, all_threads=True)
            self.f.flush()
        except Exception:                              # noqa: BLE001
            pass

    def ready(self, native_file=None) -> None:
        """The window has drawn: the start is over. faulthandler goes back to the crash reports' file when they keep
        one (form/crash.py), else it stays on this log for the rest of the run."""
        if self.done:
            return
        self.done = True
        self.phase("ready: the window has drawn")
        if native_file is not None:
            try:
                import faulthandler
                faulthandler.enable(native_file, all_threads=True)
            except Exception:                          # noqa: BLE001
                pass

    def close(self, code=None) -> None:
        self.phase("exit", code=code)


_current: list = [None]


def begin(kind: str = "startup", argv=()) -> StartupLog:
    """This process's startup log (made once)."""
    if _current[0] is None:
        log = StartupLog(kind=kind)
        log.header(argv)
        log.arm_faulthandler()
        _current[0] = log
    return _current[0]


def current() -> StartupLog | None:
    return _current[0]


def previous_start_crashed(folder: Path, exclude: Path | None = None) -> bool:
    """The newest earlier startup log ends in a hard crash before its window drew (faulthandler's report, no "ready")."""
    try:
        logs = sorted((p for p in folder.glob("startup-*.log") if p != exclude),
                      key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
        if not logs:
            return False
        text = logs[0].read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    if "ready: the window has drawn" in text:
        return False
    return bool(re.search(r"Fatal Python error|Windows fatal exception|Segmentation fault|Bus error|Aborted", text))


# ---- the dialog ----------------------------------------------------------------------------------------------------

def dialogs_allowed(env=None, dev: bool = False) -> bool:
    """A modal dialog only for a person's own start: never in development runs, CI or Qt's offscreen platform (a
    dialog there would wait for a click nobody gives)."""
    env = os.environ if env is None else env
    if dev or env.get("CI") or env.get("FORM_NO_DIALOG", "").lower() in TRUE:
        return False
    return env.get("QT_QPA_PLATFORM") not in ("offscreen", "minimal")


def dialog_method(platform: str | None = None, which=shutil.which) -> str:
    platform = sys.platform if platform is None else platform
    if platform == "win32":
        return "messagebox"
    if platform == "darwin":
        return "osascript"
    for tool in ("zenity", "kdialog"):
        if which(tool):
            return tool
    return "stderr"


def show_error(title: str, text: str, platform: str | None = None, which=shutil.which, run=subprocess.run,
               windll=None) -> str:
    """The system's own error dialog (no Qt). Returns the method used; falls back to stderr when it fails."""
    method = dialog_method(platform, which)
    try:
        if method == "messagebox":
            if windll is None:
                import ctypes
                windll = ctypes.windll
            windll.user32.MessageBoxW(None, text, title, 0x10 | 0x10000 | 0x40000)  # MB_ICONERROR|SETFOREGROUND|TOPMOST
        elif method == "osascript":
            run(["osascript", "-e", "on run argv", "-e",
                 'display dialog (item 1 of argv) with title (item 2 of argv) buttons {"OK"} default button 1 '
                 "with icon stop", "-e", "end run", text, title], timeout=600, capture_output=True)
        elif method == "zenity":
            run(["zenity", "--error", "--no-markup", f"--title={title}", f"--text={text}"], timeout=600,
                capture_output=True)
        elif method == "kdialog":
            run(["kdialog", "--title", title, "--error", text], timeout=600, capture_output=True)
        else:
            raise OSError("no dialog")
        return method
    except Exception:                                  # noqa: BLE001 - the dialog itself failed: the console
        try:
            sys.stderr.write(f"{title}\n{text}\n")
        except Exception:                              # noqa: BLE001
            pass
        return "stderr"


def failure_text(what: str, log_path: Path | None) -> str:
    where = str(log_path) if log_path else "(the log folder could not be written)"
    return f"{what}\n\nThe startup log is at:\n{where}\n\nPlease report it at {ISSUES_URL}"


def fail(what: str, exc_info=None, dev: bool = False, env=None, show=show_error) -> str:
    """A start that ended: written to the log (with the traceback) and shown in a native dialog when allowed.
    Returns how it was shown ("stderr" when no dialog)."""
    log = current() or begin()
    if exc_info:
        log.exception(exc_info, what)
    else:
        log.phase(f"FAILED: {what}")
    text = failure_text(what, log.path)
    if not dialogs_allowed(env, dev):
        try:
            sys.stderr.write(text + "\n")
        except Exception:                              # noqa: BLE001
            pass
        return "stderr"
    return show("Form Studio could not start", text)


def exception_line(e: BaseException) -> str:
    """One line for the dialog: what failed, with the common cases said plainly."""
    if getattr(sys, "frozen", False) and isinstance(e, (ImportError, OSError)) and bundle_incomplete():
        return "Form Studio's files are incomplete. Extract the whole zip first, then start FORM.exe from that folder."
    msg = str(e).strip().splitlines()[0] if str(e).strip() else ""
    return f"Form Studio stopped while starting: {type(e).__name__}" + (f": {msg[:200]}" if msg else "")


# ---- the bundle ----------------------------------------------------------------------------------------------------

ZIP_TEMP = re.compile(r"(^|[\\/])(Temp\d+_[^\\/]*\.zip|7zO[^\\/]*|Rar\$[^\\/]*|wz[0-9a-f]{4,}[^\\/]*)([\\/]|$)", re.I)


def zip_temp_run(path) -> str:
    """Started from inside a zip: Explorer (Temp1_<name>.zip), 7-Zip (7zO...), WinRAR (Rar$...) or WinZip extracted
    it to a temporary folder. Empty when not."""
    if ZIP_TEMP.search(str(path)):
        return "started from a temporary folder an archive tool extracted it to; extract the whole zip first"
    return ""


def bundle_incomplete(base: Path | None = None) -> bool:
    """The packaged app's own files are not all there (the exe was copied or run without its _internal folder)."""
    if base is None:
        if not getattr(sys, "frozen", False):
            return False
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return not (Path(base) / "form" / "app" / "qml" / "Main.qml").is_file()


# ---- the console ---------------------------------------------------------------------------------------------------

CONSOLE_FLAGS = ("--version", "--diagnose", "-h", "--help")


def wants_console(argv) -> bool:
    return any(a in CONSOLE_FLAGS for a in argv)


def attach_console(platform: str | None = None, windll=None, opener=open) -> bool:
    """Windows: a windowed program started from CMD or PowerShell writes to that console (AttachConsole(-1)).
    Only streams that have nowhere to go are pointed at it; a pipe or a file the caller gave is kept."""
    platform = sys.platform if platform is None else platform
    if platform != "win32":
        return False
    try:
        if windll is None:
            import ctypes
            windll = ctypes.windll
        if not windll.kernel32.AttachConsole(-1):        # ATTACH_PARENT_PROCESS
            return False
        for name in ("stdout", "stderr"):
            s = getattr(sys, name)
            if s is None or getattr(s, "name", "") == os.devnull:
                setattr(sys, name, opener("CONOUT$", "w", encoding="utf-8", errors="replace"))
        return True
    except Exception:                                  # noqa: BLE001
        return False


# ---- graphics ------------------------------------------------------------------------------------------------------

def graphics_choice(safe_flag: bool, gpu_flag: bool, remembered: bool, prev_crashed: bool, env=None) -> tuple[bool, str]:
    """(safe graphics?, why). Safe graphics is Qt Quick's software renderer: no GPU, no 3D view, always draws."""
    env = os.environ if env is None else env
    if gpu_flag:
        return False, "--gpu-graphics"
    if safe_flag or env.get("FORM_SAFE_GRAPHICS", "").lower() in TRUE:
        return True, "--safe-graphics"
    if env.get("QT_QUICK_BACKEND", "").lower() == "software":
        return True, "QT_QUICK_BACKEND=software"
    if remembered:
        return True, "an earlier start did not draw on the GPU (remembered; --gpu-graphics tries it again)"
    if prev_crashed:
        return True, "the last start crashed before its window drew"
    return False, "default"


def apply_safe_graphics(env=None) -> None:
    env = os.environ if env is None else env
    env["QT_QUICK_BACKEND"] = "software"
    env["FORM_SAFE_GRAPHICS"] = "1"


def should_fall_back(safe: bool, dev: bool, env=None) -> bool:
    """A window that did not draw is started once more in safe graphics: not when it already is, not in development
    runs, not when this is already the retry."""
    env = os.environ if env is None else env
    return not safe and not dev and env.get("FORM_STARTUP_RETRY") != "1"


def relaunch_command(argv, frozen: bool | None = None, executable: str | None = None) -> list[str]:
    """The command that starts this app again with --safe-graphics (the same arguments otherwise)."""
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    executable = sys.executable if executable is None else executable
    rest = [a for a in argv if a not in ("--safe-graphics", "--gpu-graphics")] + ["--safe-graphics"]
    return [executable, *rest] if frozen else [executable, "-m", "form.app", *rest]


def relaunch(argv) -> bool:
    env = dict(os.environ)
    env["FORM_STARTUP_RETRY"] = "1"
    try:
        kw = {"creationflags": 0x00000008 | 0x00000200} if sys.platform == "win32" else {"start_new_session": True}
        subprocess.Popen(relaunch_command(argv), env=env, close_fds=True, **kw)   # noqa: S603 - this app itself
        return True
    except Exception:                                  # noqa: BLE001
        return False


def graphics_backends(platform: str | None = None, find=None, load=None) -> list[str]:
    """The graphics APIs this system offers Qt Quick (by their system libraries); "software" is always there."""
    import ctypes
    import ctypes.util
    platform = sys.platform if platform is None else platform
    find = ctypes.util.find_library if find is None else find

    def _load(name):
        try:
            (ctypes.WinDLL if platform == "win32" else ctypes.CDLL)(name)
            return True
        except Exception:                              # noqa: BLE001
            return False
    load = _load if load is None else load
    if platform == "win32":
        cand = [("d3d11", "d3d11.dll"), ("d3d12", "d3d12.dll"), ("vulkan", "vulkan-1.dll"), ("opengl", "opengl32.dll")]
        out = [n for n, lib in cand if load(lib)]
    elif platform == "darwin":
        out = ["metal", "opengl"]
    else:
        out = [n for n, lib in (("opengl", "GL"), ("opengl", "EGL"), ("vulkan", "vulkan")) if find(lib)]
        out = list(dict.fromkeys(out))
    return out + ["software"]


# ---- --version and --diagnose --------------------------------------------------------------------------------------

def version_text() -> str:
    from .. import shown_version
    return f"Form Studio {shown_version()}"


def diagnose(log: StartupLog | None = None) -> str:
    """What --diagnose prints: enough to tell why the app does not open, without opening it."""
    log = log or begin("diagnose")
    lines = [version_text(),
             f"startup log: {log.path or '(not writable)'}",
             f"log folder: {log_dir()}",
             f"system: {_platform.platform()} ({_platform.machine()})",
             f"python: {sys.version.split()[0]}  executable: {sys.executable}",
             f"frozen: {bool(getattr(sys, 'frozen', False))}"]
    try:
        from PySide6 import __version__ as pyside
        from PySide6.QtCore import qVersion
        lines.append(f"qt: {qVersion()}  pyside6: {pyside}")
    except Exception as e:                             # noqa: BLE001
        lines.append(f"qt: could not be loaded ({type(e).__name__}: {e})")
    lines.append(f"graphics backends: {', '.join(graphics_backends())}")
    if sys.platform == "win32":
        from .gpu import display_adapters_windows
        lines.append(f"display adapters: {', '.join(display_adapters_windows()) or '(unknown)'}")
    from .gpu import software_rendering
    lines.append(f"drawn on the CPU: {software_rendering()}")
    tmp = zip_temp_run(sys.executable)
    lines.append(f"temporary or zip folder: {'yes: ' + tmp if tmp else 'no'}")
    if getattr(sys, "frozen", False):
        lines.append(f"bundle complete: {not bundle_incomplete()}")
    for ln in lines:
        log.line(ln)
    log.phase("diagnose done")
    return "\n".join(lines)
