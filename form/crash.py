"""Crash and bug reports (docs/PRIVACY.md, "Problems and crashes"). Kept on this computer; sent only with the same yes
as the usage statistics (form/telemetry.py), in the daily batch.

What is caught, in the app, the engine, the MCP server and the kernel workers:

    exception        an unhandled Python exception (sys.excepthook, threading.excepthook, an engine request that
                     failed with an unexpected error, an MCP tool that failed with one)
    kernel_crash     a kernel worker process that died (form/worker.py)
    kernel_timeout   a kernel call stopped at its time limit (form/worker.py)
    native           a crash in native code: faulthandler writes the stack to a file, read on the next start
    qt_fatal         Qt's fatal messages; qt_critical: its critical ones (the message text is never kept)
    hang             the interface's main thread did not answer for HANG_S seconds (a watchdog thread)

Each problem becomes a record of fixed parts only:

    {"kind": "exception", "where": "engine", "error": "KeyError",
     "frames": ["form.studio:Studio.commit:812", "form.server:make_handler.<locals>.Handler._post:1190"],
     "dropped": 9}

    frames    Form Studio's own frames only, innermost first, as module:function:line (module and function names come
              from Form Studio's source, never from a design's code, a library or the standard library)
    dropped   how many other frames there were (libraries, the standard library, a design's own code)
    error     the exception's class when it is Python's, OCCT's or Form Studio's own (usage_signal.error_allowed),
              else "OtherError"; for the other kinds a fixed name (KernelCrash, KernelTimeout, SIGSEGV, QtFatal, Hang…)

Never kept or sent: the exception's message, local variables, arguments, file paths, the Qt message text.

The signature is the first 16 hex digits of sha256(kind, error, the module:function of the innermost 12 own frames):
line numbers are left out, so a problem keeps its signature across small edits. On this computer the problems are
counted per signature per day (<data>/.metrics/crashes.json, kept 30 days) and each occurrence is one line of the
local usage log (kind "crash", capped at PER_DAY a day per signature); the daily batch sends the counts and, once per
signature, its record (telemetry.build). Settings › Privacy › Recent problems lists exactly that.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import threading
import time
import traceback
from pathlib import Path

from . import usage_log

KINDS = ("exception", "kernel_crash", "kernel_timeout", "native", "qt_fatal", "qt_critical", "hang")
WHERE = ("app", "ui", "engine", "mcp", "kernel", "cli")
NATIVE = ("SIGSEGV", "SIGBUS", "SIGABRT", "SIGFPE", "SIGILL", "AccessViolation", "StackOverflow", "NativeCrash")
FIXED_ERRORS = ("KernelCrash", "KernelTimeout", "QtFatal", "QtCritical", "Hang") + NATIVE
MAX_FRAMES = 24              # frames kept per record (innermost first)
SIG_FRAMES = 12              # frames the signature is made of
PER_DAY = 1000               # log lines per signature per day; more are only counted in crashes.json
KEEP_DAYS = 30
FILE = "crashes.json"
SIG_RE = re.compile(r"^[0-9a-f]{16}$")
MOD_RE = re.compile(r"^form(\.[A-Za-z_][A-Za-z0-9_]{0,47}){0,8}$")
FUNC_RE = re.compile(r"^[A-Za-z_<][A-Za-z0-9_<>.]{0,79}$")
FRAME_RE = re.compile(r"^form(\.[A-Za-z_][A-Za-z0-9_]{0,47}){0,8}:[A-Za-z_<?][A-Za-z0-9_<>.?]{0,79}:\d{1,6}$")
OWN = Path(__file__).resolve().parent             # Form Studio's own package folder
EXPECTED = ("StudioError", "ToolError", "KeyboardInterrupt", "SystemExit", "GeneratorExit", "BrokenPipeError",
            "ConnectionResetError", "ConnectionAbortedError", "RecipeError", "KernelFailure", "ConfigError")
_lock = threading.Lock()
_installed: dict = {}
_native_file: list = [None]


def enabled() -> bool:
    return usage_log.enabled() and os.environ.get("FORM_NO_CRASH", "").strip() in ("", "0", "false", "no")


def _data(data_dir=None) -> Path:
    if data_dir:
        return Path(data_dir)
    from . import config
    return Path(config.load()["data"]["dir"])


# ---- frames: Form Studio's own, nothing else --------------------------------------------------------------------------

def _own_path(path: str) -> str:
    """The module name of a file inside Form Studio's package, or "" (a library, the standard library, a design's code
    or anything else). A design's source lives in the data folder, never in the package."""
    try:
        p = Path(path)
        if not p.is_absolute():
            # a packaged app's code objects carry the file relative to the bundle ("form/app/main.py": PyInstaller
            # strips the build path), so it is read against the folder that holds the package, never this process's
            # working folder; without this every frame of a packaged app was dropped
            p = OWN.parent / p
        p = p.resolve()
        rel = p.relative_to(OWN)
    except (ValueError, OSError, RuntimeError):
        return ""
    if p.suffix != ".py" or ".sources" in rel.parts:
        return ""
    parts = ["form", *rel.with_suffix("").parts]
    if parts[-1] == "__init__":
        parts.pop()
    mod = ".".join(parts)
    return mod if MOD_RE.match(mod) else ""


def _own_module(name, path) -> str:
    """The frame's module when it is Form Studio's own: its __name__ is form.* AND its file is in the package."""
    if not isinstance(name, str) or not (name in ("form", "__main__") or name.startswith("form.")):
        return ""
    mod = _own_path(path)
    return mod if mod == name or (mod and name == "__main__") else ""


def _func(code) -> str:
    n = getattr(code, "co_qualname", None) or getattr(code, "co_name", "") or ""
    return n if FUNC_RE.match(n) else "?"


def clean(raw: list[tuple[str, str, int]]) -> tuple[list[str], int]:
    """(module, function, line) innermost first, own frames only → (["mod:fn:line", ...], how many were dropped)."""
    keep = []
    for mod, fn, line in raw:
        if not mod:
            continue
        s = f"{mod}:{fn if FUNC_RE.match(fn or '') else '?'}:{max(0, min(int(line or 0), 999_999))}"
        if FRAME_RE.match(s):
            keep.append(s)
    kept = keep[:MAX_FRAMES]
    return kept, len(raw) - len(kept)


def frames_of_tb(tb) -> tuple[list[str], int]:
    raw = []
    for frame, line in traceback.walk_tb(tb):
        raw.append((_own_module(frame.f_globals.get("__name__"), frame.f_code.co_filename), _func(frame.f_code), line))
    raw.reverse()                                     # innermost first
    return clean(raw)


def frames_of_stack(frame) -> tuple[list[str], int]:
    raw = []
    for f, line in traceback.walk_stack(frame):       # innermost first already
        raw.append((_own_module(f.f_globals.get("__name__"), f.f_code.co_filename), _func(f.f_code), line))
    return clean(raw)


_TB_LINE = re.compile(r'File "([^"]+)", line (\d+),? in (\S+)')


def frames_of_text(text: str, innermost_first: bool) -> tuple[list[str], int]:
    """Frames from a traceback or faulthandler's text: only lines whose file is in Form Studio's package."""
    raw = [(_own_path(p), fn, int(ln)) for p, ln, fn in _TB_LINE.findall(text or "")]
    if not innermost_first:
        raw.reverse()
    return clean(raw)


def signature(kind: str, error: str, frames: list[str], extra: str = "") -> str:
    norm = ";".join(":".join(f.split(":")[:2]) for f in frames[:SIG_FRAMES])
    return hashlib.sha256(f"{kind}|{error}|{extra}|{norm}".encode("utf-8")).hexdigest()[:16]


def error_name(e) -> str:
    """The class name that may be kept: Python's, OCCT's or Form Studio's own; else OtherError."""
    from . import usage_signal
    name = e if isinstance(e, str) else type(e).__name__
    if name in FIXED_ERRORS:
        return name
    return usage_signal.safe_error(name if re.match(r"^[A-Z][A-Za-z0-9_]{0,47}$", name or "") else "")


# ---- the local store --------------------------------------------------------------------------------------------------

def _path(data: Path) -> Path:
    return usage_log.folder(data) / FILE


def load(data_dir=None) -> dict:
    try:
        d = json.loads(_path(_data(data_dir)).read_text(encoding="utf-8"))
        if isinstance(d, dict) and isinstance(d.get("sigs"), dict):
            return d
    except (OSError, ValueError):
        pass
    return {"v": 1, "sigs": {}}


def _save(data: Path, d: dict) -> None:
    p = _path(data)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + f".{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(d, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass


def make(kind: str, where: str, error: str, frames: list[str], dropped: int, extra: str = "") -> dict | None:
    """A record of fixed parts, or None when something is off its list."""
    if kind not in KINDS or where not in WHERE:
        return None
    error = error_name(error)
    frames = [f for f in frames if FRAME_RE.match(f)][:MAX_FRAMES]
    return {"sig": signature(kind, error, frames, extra), "kind": kind, "where": where, "error": error,
            "frames": frames, "dropped": max(0, min(int(dropped or 0), 100_000))}


def record(kind: str, where: str, error: str = "", frames=None, dropped: int = 0, data_dir=None,
           t: float | None = None, extra: str = "") -> str:
    """Count one problem (today, its signature) and write its log line. Never raises; returns the signature or ""."""
    if not enabled():
        return ""
    try:
        rec = make(kind, where, error, list(frames or []), dropped, extra)
        if rec is None:
            return ""
        data = _data(data_dir)
        t = t if t is not None else time.time()
        day = usage_log.day_of(t)
        from . import __version__
        with _lock:
            d = load(data)
            s = d["sigs"].setdefault(rec["sig"], {k: rec[k] for k in ("kind", "where", "error", "frames", "dropped")})
            s.update({k: rec[k] for k in ("frames", "dropped")})      # the newest stack of this signature
            s["app"] = __version__
            s.setdefault("first", day)
            s["last"] = day
            days = s.setdefault("days", {})
            days[day] = int(days.get(day, 0)) + 1
            n = days[day]
            cut = usage_log.day_of(t - KEEP_DAYS * 86400)
            for sig in list(d["sigs"]):
                ds = d["sigs"][sig].get("days") or {}
                for k in [k for k in ds if k < cut]:
                    ds.pop(k)
                if not ds:
                    d["sigs"].pop(sig)
            _save(data, d)
        if n <= PER_DAY:
            usage_log.record("crash", name=kind, ok=False, error=rec["error"], sig=rec["sig"], where=where,
                             data_dir=data, t=t)
        return rec["sig"]
    except Exception:                                 # noqa: BLE001 - a report never makes a second problem
        return ""


def record_exception(e: BaseException, where: str, data_dir=None, tb=None, t: float | None = None) -> str:
    """An unexpected exception (expected ones, such as a StudioError a person can act on, are not problems)."""
    if e is None or type(e).__name__ in EXPECTED or isinstance(e, (KeyboardInterrupt, SystemExit)):
        return ""
    try:
        from .studio import StudioError
        if isinstance(e, StudioError):
            return ""
    except Exception:                                 # noqa: BLE001
        pass
    frames, dropped = frames_of_tb(tb if tb is not None else e.__traceback__)
    return record("exception", where, error_name(e), frames, dropped, data_dir, t=t)


def record_kernel(kind: str, op: str = "", text: str = "", data_dir=None) -> str:
    """A kernel worker that crashed (text: faulthandler's stack, innermost first) or ran out of time."""
    frames, dropped = frames_of_text(text, innermost_first=True) if text else ([], 0)
    if not frames and re.match(r"^[a-z][a-z0-9_]{0,47}$", op or ""):
        frames = [f"form.kernel:op_{op}:0"]           # the op the kernel was running: a function of Form Studio's own
    return record(kind, "kernel", "KernelCrash" if kind == "kernel_crash" else "KernelTimeout", frames, dropped, data_dir)


# ---- what Settings › Privacy shows, and what a batch carries -----------------------------------------------------------

def recent(data_dir=None, days: int = KEEP_DAYS, now: float | None = None, sent: set | None = None) -> list[dict]:
    """The problems of the last `days` days, newest first: exactly the record a batch would carry, and the counts."""
    cut = usage_log.day_of((now or time.time()) - days * 86400)
    out = []
    for sig, s in load(data_dir)["sigs"].items():
        ds = {k: v for k, v in (s.get("days") or {}).items() if k >= cut}
        if not ds or not SIG_RE.match(sig):
            continue
        out.append({"sig": sig, "kind": s.get("kind"), "where": s.get("where"), "error": s.get("error"),
                    "frames": list(s.get("frames") or []), "dropped": int(s.get("dropped") or 0),
                    "n": sum(ds.values()), "days": len(ds), "last": max(ds), "first": min(ds),
                    "sent": bool(sent and sig in sent)})
    return sorted(out, key=lambda r: (r["last"], r["n"]), reverse=True)


def sample(sig: str, data_dir=None) -> dict | None:
    """The record of one signature as a batch carries it (crash_samples), or None."""
    s = load(data_dir)["sigs"].get(sig)
    if not s or not SIG_RE.match(sig):
        return None
    rec = make(s.get("kind"), s.get("where"), s.get("error"), list(s.get("frames") or []), s.get("dropped") or 0)
    if rec is None:
        return None
    rec.pop("sig")
    return rec


def forget(data_dir=None) -> None:
    try:
        _path(_data(data_dir)).unlink()
    except OSError:
        pass


def latest(data_dir=None) -> dict | None:
    r = recent(data_dir, days=KEEP_DAYS)
    return r[0] if r else None


def report_url(cfg=None) -> str:
    """"Report a problem": a new GitHub issue with the version, the system and the latest problem's signature only.
    The person writes the rest."""
    from urllib.parse import quote
    from . import shown_version, telemetry
    last = None
    try:
        last = latest(telemetry.data_dir(cfg) if cfg else None)
    except Exception:                                 # noqa: BLE001
        pass
    body = (f"**Version:** {shown_version()}\n**System:** {telemetry.os_name()} {telemetry.arch()}\n"
            + (f"**Latest problem signature:** `{last['sig']}` ({last['kind']}, {last['error']})\n" if last else "")
            + "\n**What happened:**\n\n\n**What you expected:**\n\n\n**Steps to reproduce:**\n\n")
    return ("https://github.com/kaizensx/form-studio/issues/new?labels=bug&title=" + quote("Problem: ")
            + "&body=" + quote(body))


# ---- catching them ----------------------------------------------------------------------------------------------------

def install(where: str, data_dir=None) -> None:
    """Catch unhandled exceptions and native crashes in this process (once), and read the native crashes an earlier
    process left. where: app | engine | mcp | cli."""
    if where in _installed or not enabled():
        return
    _installed[where] = True
    prev_hook, prev_thread = sys.excepthook, threading.excepthook

    def hook(tp, e, tb):
        record_exception(e, "ui" if where == "app" and threading.current_thread() is threading.main_thread() else where,
                         data_dir, tb)
        prev_hook(tp, e, tb)

    def thread_hook(args):
        if args.exc_value is not None:
            record_exception(args.exc_value, where, data_dir, args.exc_traceback)
        prev_thread(args)
    sys.excepthook = hook
    threading.excepthook = thread_hook
    try:
        collect_native(data_dir)
    except Exception:                                 # noqa: BLE001
        pass
    try:
        import faulthandler
        folder = usage_log.folder(_data(data_dir))
        folder.mkdir(parents=True, exist_ok=True)
        f = open(folder / f"native-{where}-{os.getpid()}.log", "w", encoding="utf-8")   # noqa: SIM115 - open for life
        _native_file[0] = f
        faulthandler.enable(f, all_threads=True)
        import atexit
        atexit.register(_close_native, f)
    except Exception:                                 # noqa: BLE001
        pass


def _close_native(f) -> None:
    try:
        import faulthandler
        faulthandler.disable()
        name = f.name
        f.close()
        if os.path.getsize(name) == 0:
            os.remove(name)
    except Exception:                                 # noqa: BLE001
        pass


def _alive(pid: int) -> bool:
    if pid == os.getpid():
        return True
    if sys.platform == "win32":
        try:
            import ctypes
            k = ctypes.windll.kernel32
            h = k.OpenProcess(0x1000, False, pid)        # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return False
            code = ctypes.c_ulong()
            k.GetExitCodeProcess(h, ctypes.byref(code))
            k.CloseHandle(h)
            return code.value == 259                     # STILL_ACTIVE
        except Exception:                                # noqa: BLE001
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


_FATAL = (("Segmentation fault", "SIGSEGV"), ("Bus error", "SIGBUS"), ("Aborted", "SIGABRT"),
          ("Floating point exception", "SIGFPE"), ("Illegal instruction", "SIGILL"),
          ("access violation", "AccessViolation"), ("stack overflow", "StackOverflow"))


def parse_native(text: str) -> tuple[str, list[str], int] | None:
    """faulthandler's report → (error, frames, dropped), or None when it holds no fatal error (a Windows exception that
    was handled, an empty file)."""
    blocks = re.split(r"(?m)^(?=Fatal Python error: |Windows fatal exception: )", text or "")
    for block in reversed(blocks):
        head = block.splitlines()[0] if block.strip() else ""
        if not head.startswith(("Fatal Python error: ", "Windows fatal exception: ")):
            continue
        err = next((name for word, name in _FATAL if word.lower() in head.lower()), None)
        if err is None:
            if head.startswith("Windows fatal exception: code "):
                continue                              # a C++ exception, usually caught: not a crash by itself
            err = "NativeCrash"
        cur = re.search(r"(?ms)^Current thread [^\n]*\n(.*?)(?:\n\s*\n|\Z)", block)
        frames, dropped = frames_of_text(cur.group(1) if cur else block, innermost_first=True)
        return err, frames, dropped
    return None


def collect_native(data_dir=None) -> int:
    """Read the native crash files earlier processes left (faulthandler), record each crash, remove the files."""
    folder = usage_log.folder(_data(data_dir))
    n = 0
    try:
        files = list(folder.glob("native-*-*.log"))
    except OSError:
        return 0
    for f in files:
        m = re.fullmatch(r"native-([a-z]+)-(\d+)\.log", f.name)
        if not m or _alive(int(m.group(2))):
            continue
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
            mt = f.stat().st_mtime
        except OSError:
            continue
        got = parse_native(text)
        if got:
            err, frames, dropped = got
            where = m.group(1) if m.group(1) in WHERE else "app"
            if record("native", where, err, frames, dropped, data_dir, t=mt):
                n += 1
        try:
            f.unlink()
        except OSError:
            pass
    return n


# ---- the interface: Qt's messages and the main-thread watchdog --------------------------------------------------------

def _qml_frame(file: str, line: int, function: str) -> str:
    """A QML location as a frame, when the file is one of Form Studio's own (form/app/qml)."""
    try:
        if file.startswith("file:"):
            from urllib.parse import unquote, urlparse
            file = unquote(urlparse(file).path)
            if sys.platform == "win32" and re.match(r"^/[A-Za-z]:", file):
                file = file[1:]
        p = Path(file).resolve()
        rel = p.relative_to(OWN)
    except (ValueError, OSError, RuntimeError):
        return ""
    if p.suffix not in (".qml", ".js"):
        return ""
    mod = ".".join(["form", *rel.with_suffix("").parts])
    fn = function if FUNC_RE.match(function or "") else "?"
    s = f"{mod}:{fn}:{max(0, int(line or 0))}"
    return s if FRAME_RE.match(s) else ""


def qt_message(mode: str, file: str = "", line: int = 0, function: str = "", category: str = "", data_dir=None) -> str:
    """Qt said something critical or fatal: its kind, where in Form Studio's QML it came from, and the Python stack.
    The message text is never read."""
    kind = {"critical": "qt_critical", "fatal": "qt_fatal"}.get(mode)
    if not kind:
        return ""
    frames = []
    q = _qml_frame(file or "", line, function)
    if q:
        frames.append(q)
    py, dropped = frames_of_stack(sys._getframe(1))
    cat = category if re.match(r"^[a-z][a-z0-9_.]{0,47}$", category or "") else ""
    return record(kind, "ui", "QtFatal" if kind == "qt_fatal" else "QtCritical", frames + py, dropped, data_dir,
                  extra=cat)


def install_qt(data_dir=None) -> None:
    """Qt's message handler: critical and fatal messages are recorded; every message is still printed as before."""
    if "qt" in _installed or not enabled():
        return
    _installed["qt"] = True
    from PySide6.QtCore import QtMsgType, qFormatLogMessage, qInstallMessageHandler
    names = {QtMsgType.QtCriticalMsg: "critical", QtMsgType.QtFatalMsg: "fatal"}
    prev = [None]

    def handler(mode, ctx, msg):
        if mode in names:
            try:
                qt_message(names[mode], getattr(ctx, "file", "") or "", getattr(ctx, "line", 0) or 0,
                           getattr(ctx, "function", "") or "", getattr(ctx, "category", "") or "", data_dir)
            except Exception:                         # noqa: BLE001
                pass
        if prev[0] is not None:
            prev[0](mode, ctx, msg)
        else:
            try:
                sys.stderr.write(qFormatLogMessage(mode, ctx, msg) + "\n")
            except Exception:                         # noqa: BLE001
                pass
    prev[0] = qInstallMessageHandler(handler)


HANG_S = 8.0


class Watchdog:
    """A thread that watches the main thread's heartbeat (beat(), from a timer on the main thread). When the main
    thread has not beaten for `limit` seconds, the hang is recorded once with the main thread's stack. A pause of the
    whole computer (sleep) is not a hang: when the watchdog itself wakes late, it starts counting again."""

    def __init__(self, limit: float | None = None, data_dir=None, tick: float = 1.0):
        self.limit = float(os.environ.get("FORM_HANG_S") or limit or HANG_S)
        self.tick, self.data_dir = tick, data_dir
        self.last = time.monotonic()
        self.main = threading.main_thread().ident
        self.reported = False
        self.stopped = threading.Event()
        self.hangs = 0

    def beat(self) -> None:
        self.last = time.monotonic()
        self.reported = False

    def check(self, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        if self.reported or now - self.last < self.limit:
            return False
        self.reported = True
        frame = sys._current_frames().get(self.main)
        frames, dropped = frames_of_stack(frame) if frame is not None else ([], 0)
        record("hang", "ui", "Hang", frames, dropped, self.data_dir)
        self.hangs += 1
        return True

    def run(self) -> None:
        prev = time.monotonic()
        while not self.stopped.wait(self.tick):
            now = time.monotonic()
            if now - prev > max(5 * self.tick, self.limit / 2):   # this thread slept too: the computer did
                self.last = now
            prev = now
            try:
                self.check(now)
            except Exception:                         # noqa: BLE001
                pass

    def start(self) -> "Watchdog":
        if enabled():
            threading.Thread(target=self.run, daemon=True, name="form-hang-watchdog").start()
        return self

    def stop(self) -> None:
        self.stopped.set()
