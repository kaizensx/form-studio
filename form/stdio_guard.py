"""The end of a program that talks over stdio when the other side goes away (form/mcp_server.py, packaging/entry.py).

An agent starts Form Studio's MCP server with pipes and may close them at any moment: Claude Code, Gemini CLI or
Antigravity CLI end (or are ended) after `models`, a sign-in check or a reply, an IDE restarts its servers when a
window changes, Form Studio's own connection test ends the agent. The server's next write then fails:

    POSIX     BrokenPipeError (EPIPE), or ECONNRESET on a socket pair
    Windows   OSError [Errno 22] Invalid argument (the C runtime's word for ERROR_NO_DATA, "the pipe is being
              closed"), raised from the stdout flush inside mcp's stdio_server task group, so it arrives wrapped in
              an ExceptionGroup

Nobody is left to read an answer, so this is the normal end of the server, not a crash: it ends quietly with exit
code 0 and one line in its log (log_dir()/mcp-server.log), never a traceback on screen. A windowed Windows build
(FORM.exe, console=False) would otherwise show PyInstaller's "Unhandled exception in script" dialog for it.
"""
from __future__ import annotations

import errno
import os
import sys
import time
from pathlib import Path

# the errors a write or flush gives once the reader of the pipe is gone (EINVAL: Windows, see above; EBADF: a
# handle the parent closed under us)
GONE_ERRNOS = frozenset(x for x in (errno.EPIPE, errno.EINVAL, errno.ECONNRESET, errno.ECONNABORTED, errno.EBADF,
                                    getattr(errno, "ESHUTDOWN", None)) if x is not None)
LOG_NAME = "mcp-server.log"
LOG_MAX = 256 * 1024          # bytes; the log starts again past this


def client_gone(e: BaseException | None) -> bool:
    """True when e (or every error of an exception group) says the other end of stdin/stdout went away."""
    if e is None:
        return False
    if isinstance(e, BaseExceptionGroup):
        subs = [x for x in e.exceptions if not _cancelled(x)]
        return bool(subs) and all(client_gone(x) for x in subs)
    if isinstance(e, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, EOFError)):
        return True
    if isinstance(e, OSError):
        return e.errno in GONE_ERRNOS or getattr(e, "winerror", None) in (109, 232, 233)  # broken, closing, no reader
    if isinstance(e, ValueError):
        return "closed file" in str(e)               # "I/O operation on closed file": the stream was closed under us
    return False


def _cancelled(e: BaseException) -> bool:
    try:
        import anyio
        return isinstance(e, anyio.get_cancelled_exc_class())
    except Exception:                                 # noqa: BLE001 - no event loop: not a cancellation
        return False


def describe(e: BaseException) -> str:
    """The first transport error in e, in one line: "OSError [Errno 22] Invalid argument"."""
    while isinstance(e, BaseExceptionGroup) and e.exceptions:
        e = e.exceptions[0]
    return f"{type(e).__name__} {e}".strip()


def log_path() -> Path:
    from .app.startup import log_dir                  # standard library only (no Qt)
    return log_dir() / LOG_NAME


def note(text: str) -> Path | None:
    """Append one dated line to the server's log; never raises."""
    try:
        p = log_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists() and p.stat().st_size > LOG_MAX:
            p.replace(p.with_suffix(".log.1"))
        with open(p, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} pid {os.getpid()} {text}\n")
        return p
    except Exception:                                 # noqa: BLE001 - a log that cannot be written is no reason to fail
        return None


def silence_streams() -> None:
    """Point stdout and stderr at the null device, so the interpreter's own flush at exit does not print "Exception
    ignored ... BrokenPipeError" (or EINVAL) about a pipe nobody reads any more."""
    for name in ("stdout", "stderr"):
        try:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
        except OSError:
            pass


def ended_by_client(e: BaseException, who: str = "MCP server") -> None:
    """Record that the client went away (e: client_gone) and make the rest of the exit quiet."""
    note(f"{who}: the program that started it closed the connection ({describe(e)}); ended normally")
    silence_streams()
