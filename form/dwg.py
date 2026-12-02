"""DWG from a drawing's DXF, only through a writer the person has installed.

Form Studio carries no DWG writer. The one free writer, LibreDWG's `dxf2dwg`, is GPL-3: it is found on this machine
(PATH or FORM_DXF2DWG) and run as a separate program, never linked, bundled or vendored. Closed DWG libraries are not
used. Without a writer the answer is an honest refusal that names what to install and points at the DXF, which every
CAD program reads. A DXF is never renamed to .dwg: the written file must start with a DWG version tag ("AC10..").

    writer()                     {"tool", "path"} or None
    convert(dxf, dwg=None)       {"written": True, "path", "version", "tool"} or {"written": False, "why", "install", "dxf"}
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

INSTALL = ("Install LibreDWG (GPL-3, a separate program): brew install libredwg on macOS, apt install libredwg-tools on "
           "Debian/Ubuntu, or build it from https://www.gnu.org/software/libredwg/. Then ask again. Meanwhile the DXF "
           "opens in AutoCAD, DraftSight, BricsCAD, LibreCAD, FreeCAD and every other CAD program.")
VERSIONS = {b"AC1015": "R2000", b"AC1018": "R2004", b"AC1021": "R2007", b"AC1024": "R2010", b"AC1027": "R2013",
            b"AC1032": "R2018", b"AC1014": "R14", b"AC1012": "R13"}


def writer() -> dict | None:
    exe = os.environ.get("FORM_DXF2DWG") or shutil.which("dxf2dwg")
    if exe and Path(exe).is_file() and os.access(exe, os.X_OK):
        return {"tool": "LibreDWG dxf2dwg", "path": exe}
    return None


def dwg_version(path: Path) -> str | None:
    """The DWG release a file says it is, from its first six bytes; None when it is not a DWG."""
    try:
        head = Path(path).read_bytes()[:6]
    except OSError:
        return None
    return VERSIONS.get(head) or (head.decode("ascii", "replace") if head.startswith(b"AC10") else None)


def convert(dxf, dwg=None, timeout: float = 120) -> dict:
    dxf = Path(dxf)
    w = writer()
    if not w:
        return {"written": False, "why": "No DWG writer is installed on this machine; Form Studio does not carry one.",
                "install": INSTALL, "dxf": str(dxf)}
    if not dxf.is_file():
        return {"written": False, "why": f"The drawing has no DXF to convert ({dxf.name}).", "install": "", "dxf": None}
    out = Path(dwg) if dwg else dxf.with_suffix(".dwg")
    out.unlink(missing_ok=True)
    try:
        r = subprocess.run([w["path"], "-y", "-o", str(out), str(dxf)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        log = (r.stdout + r.stderr).strip()[-2000:]
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"written": False, "why": f"{w['tool']} did not run: {e}", "install": INSTALL, "dxf": str(dxf)}
    ver = dwg_version(out) if out.is_file() else None
    if not ver:
        out.unlink(missing_ok=True)
        return {"written": False, "why": f"{w['tool']} wrote no valid DWG (exit {r.returncode}).", "log": log,
                "install": INSTALL, "dxf": str(dxf)}
    return {"written": True, "path": str(out), "version": ver, "tool": w["tool"], "bytes": out.stat().st_size}
