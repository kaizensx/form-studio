"""Entry point of the packaged desktop app.

The same executable also serves as FORM's MCP server and CLI, so the app can hand itself to Claude Code
(`FORM -m form.mcp_server`) and to the CAD kernel worker without a separate Python on the machine.

A person's start (not `-m form.*`, `-I` or `cli`) is wrapped whole: an exception, an import error included, is written
to the startup log and shown in a native dialog (form/app/startup.py), since a windowed build has no console.
"""
import multiprocessing
import sys


def _gui_start(argv) -> bool:
    """A person's start of the app (not a child program, the CLI or a stdlib script)."""
    return not (argv[:1] in (["-m"], ["-I"], ["cli"]))


def _fallback_report(e: BaseException) -> None:
    """form.app.startup could not be imported (the bundle's own files are missing or broken): a log and a dialog with
    nothing but the standard library."""
    import os
    import time
    import traceback
    text = "".join(traceback.format_exception(type(e), e, e.__traceback__))
    path = None
    try:
        if sys.platform == "win32":
            base = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local"), "Form Studio", "logs")
        elif sys.platform == "darwin":
            base = os.path.expanduser("~/Library/Logs/Form Studio")
        else:
            base = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "form-studio", "logs")
        base = os.environ.get("FORM_LOG_DIR") or base
        os.makedirs(base, exist_ok=True)
        path = os.path.join(base, time.strftime("startup-%Y%m%d-%H%M%S-") + f"{os.getpid()}.log")
        with open(path, "w", encoding="utf-8", errors="replace") as f:
            f.write(f"executable: {sys.executable}\n{text}")
    except OSError:
        pass
    msg = ("Form Studio could not load its own files. Extract the whole zip first, then start FORM.exe from that "
           f"folder.\n\nThe startup log is at:\n{path}\n\nPlease report it at https://github.com/kaizensx/form-studio/issues")
    try:
        sys.stderr.write(msg + "\n" + text)
    except Exception:
        pass
    if os.environ.get("CI") or os.environ.get("FORM_NO_DIALOG"):
        return
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, msg, "Form Studio could not start", 0x10 | 0x10000 | 0x40000)
        except Exception:
            pass


# The Windows installer writes this file into the app folder while it replaces the files (form-studio.iss,
# MarkUpdating: its own process id) and removes it when it has finished, cancelled or rolled back.
UPDATING = ".updating"
UPDATING_STALE_S = 600.0                      # one left by a Setup that was killed is ignored after 10 minutes
UPDATING_TEXT = "Form Studio is being updated and opens by itself when it has finished."


def _pid_alive(pid: int) -> bool:
    """Whether a process with this id runs (standard library only: this runs before anything else is imported)."""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return k32.GetLastError() == 5               # access denied: it runs, as another user
            try:
                code = ctypes.c_ulong(0)
                return bool(k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259   # STILL_ACTIVE
            finally:
                k32.CloseHandle(h)
        except Exception:                    # noqa: BLE001 - unknown: trust the marker's age alone
            return True
    import os
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _updating(folder: str, now: float | None = None, alive=None) -> bool:
    """True while the installer replaces the files of the app folder `folder`. A marker older than 10 minutes, or
    whose Setup process has gone, is stale: removed if possible and ignored."""
    import os
    import time
    path = os.path.join(folder, UPDATING)
    try:
        mtime = os.stat(path).st_mtime
    except OSError:
        return False
    try:
        with open(path, encoding="ascii", errors="replace") as f:
            pid = int(f.read(32).strip() or 0)
    except (OSError, ValueError):
        pid = 0
    stale = (time.time() if now is None else now) - mtime > UPDATING_STALE_S
    if not stale and pid:
        stale = not (alive or _pid_alive)(pid)
    if stale:
        try:
            os.remove(path)
        except OSError:
            pass
        return False
    return True


def _told_updating(argv, platform: str | None = None) -> int:
    """Started while the installer replaces the files: a person (the desktop icon, the Start menu) is told in a native
    box that Form Studio opens by itself when the update has finished; a tool server, the CLI or another child exits
    with one line on stderr. Nothing of Form Studio is imported: its files may be half copied."""
    import os
    if not _gui_start(argv):
        try:
            sys.stderr.write(UPDATING_TEXT + " Start it again then.\n")
            sys.stderr.flush()
        except Exception:                    # noqa: BLE001 - no stderr (a windowed start)
            pass
        return 1
    if (platform or sys.platform) == "win32" and not (os.environ.get("CI") or os.environ.get("FORM_NO_DIALOG")):
        try:
            import ctypes                    # information icon, in front of other windows
            ctypes.windll.user32.MessageBoxW(None, UPDATING_TEXT, "Form Studio", 0x40 | 0x10000 | 0x40000)
        except Exception:                    # noqa: BLE001 - no box: the installer's progress window says it
            pass
    return 0


def main() -> int:
    multiprocessing.freeze_support()          # the CAD kernel runs in a spawned worker process
    argv = sys.argv[1:]
    if getattr(sys, "frozen", False):        # before any heavy import: the installer may be replacing the files
        import os
        if _updating(os.path.dirname(sys.executable)):
            return _told_updating(argv)
    if argv[:1] == ["cli"]:                  # `FORM cli ...` typed in CMD or PowerShell prints there, not nowhere
        try:
            from form.app import startup
            startup.attach_console()
        except Exception:                    # noqa: BLE001 - the CLI still runs; its output goes to the null device
            pass
    if not _gui_start(argv):
        return _child(argv)
    try:
        from form.app import startup
    except BaseException as e:               # noqa: BLE001 - the package itself does not load
        _fallback_report(e)
        return 1
    if startup.wants_console(argv):
        startup.attach_console()             # FORM.exe --version / --diagnose from CMD or PowerShell
    try:
        return _run(argv)
    except SystemExit:
        raise
    except BaseException as e:               # noqa: BLE001 - every start that ends in an exception is shown
        startup.fail(startup.exception_line(e), sys.exc_info(), dev=any(a in argv for a in (
            "--check", "--shot", "--tree", "--uitest")))
        return 1


def _child(argv) -> int:
    """A child program (`-m form.*`: the MCP server an agent starts, the mesher, the painter), the CLI or a stdlib
    script. An exception it does not handle is written to its stderr and to the log folder and ends it with code 1:
    the windowed build would otherwise put PyInstaller's "Unhandled exception in script" dialog in front of the
    person for a process they never started themselves (an agent's tool server whose agent went away)."""
    try:
        return _run(argv)
    except (SystemExit, KeyboardInterrupt):
        raise
    except BaseException as e:               # noqa: BLE001 - every child's failure is logged, never a dialog
        import traceback
        text = "".join(traceback.format_exception(type(e), e, e.__traceback__))
        try:
            from form import stdio_guard
            if stdio_guard.client_gone(e):       # its parent closed the pipes: the normal end, one line in the log
                stdio_guard.ended_by_client(e, " ".join(argv[:2]) or "child")
                return 0
            stdio_guard.note(f"{' '.join(argv[:2])} failed:\n{text}")
        except Exception:                    # noqa: BLE001 - the package itself is broken: stderr is all there is
            pass
        try:
            sys.stderr.write(text)
            sys.stderr.flush()
        except Exception:                    # noqa: BLE001 - nobody reads stderr any more
            pass
        return 1


def _run(argv) -> int:
    import os
    # A windowed build on Windows starts with no console: sys.stdout, sys.stderr and sys.stdin are None, and the
    # first print, .write or .isatty() raises. Give each missing stream the null device. A child started with pipes
    # (the MCP server, the mesher, the painter) has real streams and is not touched.
    for name, mode in (("stdin", "r"), ("stdout", "w"), ("stderr", "w")):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, mode, encoding="utf-8"))
    try:                                      # https from inside the bundle, and for programs started from it
        import certifi
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    except Exception:
        pass
    if argv[:2] == ["-m", "form.mcp_server"]:
        from form.mcp_server import main as mcp
        return mcp(argv[2:]) or 0
    if argv[:2] == ["-m", "form.retry_call"]:  # one tool call run again from the conversation (form/chat.py retry_call)
        from form.retry_call import main as retry_call
        return retry_call(argv[2:]) or 0
    if argv[:2] == ["-m", "form.meshguard"]:   # the export's mesher in a child process (form/meshguard.py)
        from form.meshguard import main as meshguard
        return meshguard(argv[2:]) or 0
    if argv[:2] == ["-m", "form.drawing.qtpaint"]:   # drawings painted and PDFs read by Qt in a child process
        from form.drawing.qtpaint import main as qtpaint
        sys.argv = [sys.argv[0], *argv[2:]]
        return qtpaint() or 0
    if argv[:1] == ["-I"] and len(argv) > 1 and argv[1].endswith(".py"):   # a checked stdlib script, as `python -I`
        import runpy                                                         # (form/modules/items.py: the study sets)
        sys.argv = argv[1:]
        runpy.run_path(argv[1], run_name="__main__")
        return 0
    if argv[:1] == ["cli"]:
        from form.__main__ import main as cli
        return cli(argv[1:]) or 0
    from form.app.main import main as app
    return app(argv)


if __name__ == "__main__":
    raise SystemExit(main())
