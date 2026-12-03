"""The Microsoft C++ runtime DLLs the Windows bundle must carry (packaging/form.spec).

Python, Qt (PySide6, shiboken6) and OCCT are built with MSVC and load vcruntime140.dll, vcruntime140_1.dll and
msvcp140.dll. A PC without the Visual C++ Redistributable has none of them, and then nothing starts, not even a
dialog. PyInstaller usually collects them as dependencies; this makes it certain: each one missing from the build's
binaries is taken from the first folder that has it (PySide6's, shiboken6's, Python's, then System32), and the build
stops when one cannot be found at all.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

RUNTIME = ("vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll")


def search_dirs() -> list[Path]:
    dirs = []
    for mod in ("PySide6", "shiboken6"):
        try:
            dirs.append(Path(__import__(mod).__file__).parent)
        except Exception:                              # noqa: BLE001
            pass
    dirs += [Path(sys.base_prefix), Path(sys.base_prefix) / "DLLs",
             Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"]
    return dirs


def missing_runtime(binaries, dirs=None) -> list[tuple[str, str, str]]:
    """TOC entries (name, source path, "BINARY") for each runtime DLL not already in binaries, placed at the bundle's
    top (beside python3*.dll, where Windows looks first). Raises SystemExit when a DLL is nowhere to be found."""
    have = {Path(str(entry[0])).name.lower() for entry in binaries}
    add = []
    for dll in RUNTIME:
        if dll in have:
            continue
        found = next((d / dll for d in (search_dirs() if dirs is None else dirs) if (d / dll).is_file()), None)
        if found is None:
            raise SystemExit(f"{dll} was not found: install the Visual C++ Redistributable (x64) on the build machine")
        add.append((dll, str(found), "BINARY"))
    return add
