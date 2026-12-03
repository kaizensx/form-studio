"""No console windows for child programs on Windows.

Form Studio is a windowed program. On Windows, every console program it starts (cmd.exe for a shell command, uv, git,
python.exe of an engine environment, FreeCADCmd, a slicer's console build) opens a console window of its own unless
it is started with CREATE_NO_WINDOW. A setup or a check run then flashes many cmd windows. Individual call sites
passed the flag, most did not; this sets it for every subprocess.Popen in the process (subprocess.run, call,
check_output and asyncio's subprocesses go through it), so a call written later cannot forget it.

A call that asks for a console on purpose (CREATE_NEW_CONSOLE) or detaches (DETACHED_PROCESS) is left as it is.
GUI programs (Blender's window, the slicer, FreeCAD) still show their own windows: the flag only concerns consoles.
On macOS and Linux a child program never gets a terminal window of its own, so nothing changes there.
"""
from __future__ import annotations

import os
import subprocess

CREATE_NO_WINDOW = 0x08000000
_KEEP = 0x00000010 | 0x00000008          # CREATE_NEW_CONSOLE, DETACHED_PROCESS


def flags(creationflags: int) -> int:
    """creationflags with CREATE_NO_WINDOW added, unless the caller asked for a console or a detached process."""
    creationflags = int(creationflags or 0)
    if creationflags & _KEEP:
        return creationflags
    return creationflags | CREATE_NO_WINDOW


def install(windows: bool | None = None) -> bool:
    """Patch subprocess.Popen once. Returns True when the patch is in place."""
    if not ((os.name == "nt") if windows is None else windows):
        return False
    popen = subprocess.Popen
    if getattr(popen, "_form_quiet", False):
        return True
    base = popen.__init__

    def __init__(self, *args, **kwargs):
        if os.environ.get("FORM_SHOW_CONSOLES", "").strip() != "1":     # to watch a child's console while debugging
            if len(args) > 13:                                           # creationflags given by position
                args = list(args)
                args[13] = flags(args[13])
            else:
                kwargs["creationflags"] = flags(kwargs.get("creationflags", 0))
        base(self, *args, **kwargs)

    popen.__init__ = __init__
    popen._form_quiet = True
    return True
