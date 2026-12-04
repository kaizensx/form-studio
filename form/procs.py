"""Processes on every platform: whether one is still running, and stopping one with everything it started.

os.kill(pid, 0) is the POSIX idiom for "does this pid exist"; on Windows os.kill with any signal other than the
console events calls TerminateProcess, so the same line would end the process it asks about. Every liveness check
in Form Studio goes through pid_alive.

    kill_tree(proc)     a command and what it started: its process group (POSIX) or its Job object (Windows), also
                        after the command itself has exited and only a program it started is left
    run_bounded(argv)   subprocess.run with a timeout that holds. On Windows, subprocess.run kills only the program
                        it started and then waits, without a limit, for the output pipes: an npm CLI is a .cmd
                        wrapper whose node child keeps them open, so a CLI that never answers `--version` held the
                        software check for good
"""
import os
import subprocess
import sys


def pid_alive(pid) -> bool:
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            return bool(k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259   # STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:                               # exists, owned by someone else
        return True
    except OSError:
        return False


def _windows() -> bool:
    return sys.platform.startswith("win")


def win_job(proc: subprocess.Popen) -> None:
    """Windows: put a started process in a Job object of its own (proc._form_job), so kill_tree also ends what it
    started after it exited (taskkill /T only follows the tree of a process that is still running). Never raises."""
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k32.AssignProcessToJobObject.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        h = k32.CreateJobObjectW(None, None)
        if not h:
            return
        if not k32.AssignProcessToJobObject(h, wintypes.HANDLE(int(proc._handle))):
            k32.CloseHandle(h)
            return
        proc._form_job = h
    except Exception:                                # noqa: BLE001
        pass


def win_job_close(proc: subprocess.Popen) -> None:
    """Close the Job object's handle; the processes in it go on (it was made without kill-on-close)."""
    job = getattr(proc, "_form_job", None)
    if not job:
        return
    try:
        import ctypes
        ctypes.WinDLL("kernel32").CloseHandle(job)
    except Exception:                                # noqa: BLE001
        pass
    proc._form_job = None


def neutral_cwd() -> str:
    """The working folder for a program Form Studio starts for the person (a slicer, a CAD app, a file manager):
    their home folder, never a folder of Form Studio's own. A running program keeps its working folder in use, and
    on Windows a folder in use cannot be deleted or moved: a slicer started in the projects or temporary folder kept
    it busy for as long as it stayed open (deleting a design, moving the data folder, an uninstall)."""
    home = os.path.expanduser("~")
    if home and os.path.isdir(home):
        return home
    import tempfile
    return tempfile.gettempdir()


def launch_detached(cmd) -> subprocess.Popen:
    """Start a program the person goes on using (a slicer, CAD, a viewer) and leave it: its own session or process
    group, no console, no pipes, nothing inherited of ours, the home folder as its working folder (neutral_cwd).
    It outlives the app and holds none of its folders.

    FORM_LAUNCHED_LOG=<file> (interface journeys): its pid is appended there, so the journey closes what it opened."""
    kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
          "cwd": neutral_cwd(), "close_fds": True}
    if _windows():
        kw["creationflags"] = (getattr(subprocess, "DETACHED_PROCESS", 0x8)
                               | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200))
    else:
        kw["start_new_session"] = True
    proc = subprocess.Popen(cmd, **kw)
    log = os.environ.get("FORM_LAUNCHED_LOG")
    if log:
        try:
            with open(log, "a", encoding="utf-8") as fh:
                fh.write(f"{proc.pid}\n")
        except OSError:
            pass
    return proc


def popen_tree(cmd, **kw) -> subprocess.Popen:
    """subprocess.Popen in a group of its own (POSIX: a new session, so the group id is the pid; Windows: a new
    process group and a Job object), so kill_tree reaches everything it starts."""
    if _windows():
        kw["creationflags"] = int(kw.get("creationflags") or 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kw["start_new_session"] = True
    proc = subprocess.Popen(cmd, **kw)
    if _windows():
        win_job(proc)
    else:
        proc._form_group = True
    return proc


def kill_tree(proc: subprocess.Popen) -> None:
    """Stop a command and what it started, also when the command itself has already exited and only a program it
    started is left. Never raises."""
    try:
        if _windows():
            job = getattr(proc, "_form_job", None)
            if job:
                try:
                    import ctypes
                    ctypes.WinDLL("kernel32").TerminateJobObject(job, 1)
                except Exception:                    # noqa: BLE001 (taskkill below is the fallback)
                    pass
            if proc.poll() is None:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                               stdin=subprocess.DEVNULL, timeout=30)
        else:
            import signal
            # a new session: the group id is the pid, and stays valid after the leader is reaped, so a left-over
            # child is still reached (os.getpgid would fail once the leader is gone)
            group = proc.pid if getattr(proc, "_form_group", False) else None
            if group is None:
                try:
                    group = os.getpgid(proc.pid)
                except (ProcessLookupError, PermissionError):
                    group = None
            try:
                if group is None:
                    raise ProcessLookupError
                os.killpg(group, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                if proc.poll() is None:
                    proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
            try:
                if group is not None:
                    os.killpg(group, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            if proc.poll() is None:
                proc.kill()
    except (OSError, subprocess.SubprocessError):
        pass


def run_bounded(cmd, timeout: float, input=None, capture_output: bool = True, **kw) -> subprocess.CompletedProcess:
    """subprocess.run(cmd, capture_output=True, text=True, stdin=DEVNULL, timeout=timeout, **kw), except that on a
    timeout everything the command started is stopped and the call returns within a few seconds, raising
    subprocess.TimeoutExpired like subprocess.run."""
    kw.setdefault("text", True)
    if input is None:
        kw.setdefault("stdin", subprocess.DEVNULL)
    else:
        kw["stdin"] = subprocess.PIPE
    if capture_output:
        kw["stdout"], kw["stderr"] = subprocess.PIPE, subprocess.PIPE
    proc = popen_tree(cmd, **kw)
    try:
        try:
            out, err = proc.communicate(input, timeout=timeout)
        except subprocess.TimeoutExpired:
            kill_tree(proc)
            try:
                proc.communicate(timeout=3)
            except (subprocess.TimeoutExpired, ValueError, OSError):
                pass                              # a pipe still held: left to its reader thread
            raise subprocess.TimeoutExpired(cmd, timeout)
        except BaseException:
            # Ctrl+C (KeyboardInterrupt), SystemExit or any error while waiting: the command runs in a session of
            # its own, so the terminal's interrupt never reached it; stop it and what it started before going on
            kill_tree(proc)
            raise
    finally:
        win_job_close(proc)
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
