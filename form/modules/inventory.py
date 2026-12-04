"""What this computer has: the machine, every program Form Studio can use, the agents, the modules and the printers.

    get(cfg, refresh=False)      the inventory, from <modules>/inventory.json when it is fresh, else measured again

    {"ts", "seconds",
     "machine":  {"os", "os_version", "arch", "platform", "cpu", "cores", "ram_bytes", "gpu": [{"name", "api"}],
                  "metal", "cuda", "data_dir", "disk_free_bytes", "disk_total_bytes", "writable"},
     "programs": [{"id", "label", "found", "path", "version", "copy": pinned|own|none, "pinned_version",
                   "verdict": works|not_working|untested, "state"}],
     "agents":   [{"id", "label", "found", "version", "signed_in"}],
     "modules":  [{"id", "label", "kind", "state": ready|update|broken|missing|unavailable|builtin, "size_bytes",
                   "noncommercial", "licence_accepted"}],
     "printers": {"count", "names", "default", "brands"},
     "purpose":  {"default", "printing"}}

Nothing here reaches the network: programs and agents are found the way Settings › Modules finds them (the installer
registry's detectors), the GPU by asking the operating system. Measuring takes a couple of seconds, so the result is
kept for INVENTORY_TTL_S and after every install job it is measured again (invalidate()). "broken" is the health
check's word (form/modules/doctor.py): a module whose files no longer match what was installed.

A GPU line says only what was found: Metal on a Mac with Apple silicon or a Metal-capable GPU; CUDA where nvidia-smi
answers. Nothing is guessed.
"""
from __future__ import annotations

import ctypes
import json
import os
import platform as _platform
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

FILE = "inventory.json"
INVENTORY_TTL_S = 6 * 3600
_lock = threading.Lock()


def _run(argv: list[str], timeout: float = 4) -> str:
    try:
        from ..procs import run_bounded           # the timeout holds on Windows too (form/procs.py)
        r = run_bounded(argv, timeout=timeout, encoding="utf-8", errors="replace",
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
        return r.stdout if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


# ---- the machine --------------------------------------------------------------------------------------------------

def _os() -> tuple[str, str]:
    if sys.platform == "darwin":
        return "macOS", _platform.mac_ver()[0]
    if sys.platform.startswith("win"):
        rel, ver = _platform.release(), _platform.version()
        try:                                             # Windows 11 still reports release "10": the build tells
            if int(ver.split(".")[2]) >= 22000:
                rel = "11"
        except (IndexError, ValueError):
            pass
        return "Windows", f"{rel} ({ver})"
    name, ver = "Linux", _platform.release()
    try:
        osr = dict(line.split("=", 1) for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines() if "=" in line)
        name = osr.get("NAME", "Linux").strip('"')
        ver = osr.get("VERSION_ID", ver).strip('"')
    except OSError:
        pass
    return name, ver


def _cpu() -> str:
    if sys.platform == "darwin":
        return _run(["sysctl", "-n", "machdep.cpu.brand_string"]).strip() or _platform.processor()
    if sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
        except OSError:
            pass
    return _platform.processor() or _platform.machine()


class _MemoryStatus(ctypes.Structure):
    """Windows MEMORYSTATUSEX, declared once (a structure declared in a function is a new ctypes type every call, kept
    for good: form/app/qmlfree.py _HeapSummary)."""
    _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                ("avail", ctypes.c_ulonglong), ("pt", ctypes.c_ulonglong), ("pa", ctypes.c_ulonglong),
                ("vt", ctypes.c_ulonglong), ("va", ctypes.c_ulonglong), ("ve", ctypes.c_ulonglong)]


def _ram() -> int:
    try:
        if sys.platform == "darwin":
            return int(_run(["sysctl", "-n", "hw.memsize"]).strip() or 0)
        if sys.platform.startswith("linux"):
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) * 1024
        if sys.platform.startswith("win"):
            m = _MemoryStatus()
            m.l = ctypes.sizeof(_MemoryStatus)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))   # type: ignore[attr-defined]
            return int(m.total)
    except (OSError, ValueError, AttributeError):
        pass
    return 0


def _gpus() -> tuple[list[dict], bool, bool]:
    """([{"name", "api"}], metal, cuda) from what the system says."""
    out, metal, cuda = [], False, False
    smi = shutil.which("nvidia-smi")
    if smi:
        for line in _run([smi, "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"]).splitlines():
            parts = [p.strip() for p in line.split(",")]
            if parts and parts[0]:
                out.append({"name": parts[0], "api": "CUDA", "memory": parts[1] if len(parts) > 1 else "",
                            "driver": parts[2] if len(parts) > 2 else ""})
                cuda = True
    if sys.platform == "darwin":
        try:
            d = json.loads(_run(["system_profiler", "SPDisplaysDataType", "-json"], timeout=8) or "{}")
        except ValueError:
            d = {}
        for g in d.get("SPDisplaysDataType", []):
            name = g.get("sppci_model") or g.get("_name") or "GPU"
            m = str(g.get("spdisplays_mtlgpufamilysupport") or g.get("spdisplays_metal") or "")
            has = bool(m) or _platform.machine() == "arm64"
            metal = metal or has
            out.append({"name": name, "api": "Metal" if has else "", "cores": g.get("sppci_cores", "")})
        if not out and _platform.machine() == "arm64":   # Apple silicon always has its Metal GPU
            out.append({"name": "Apple GPU", "api": "Metal"})
            metal = True
    elif sys.platform.startswith("win") and not out:
        for line in _run(["powershell", "-NoProfile", "-Command",
                          "(Get-CimInstance Win32_VideoController).Name"], timeout=6).splitlines():
            if line.strip():
                out.append({"name": line.strip(), "api": ""})
    elif sys.platform.startswith("linux") and not out:
        for line in _run(["lspci"]).splitlines():
            if " VGA " in line or "3D controller" in line:
                out.append({"name": line.split(":", 2)[-1].strip(), "api": ""})
    return out, metal, cuda


def writable(folder: Path) -> bool:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / f".form-write-{os.getpid()}"
        probe.write_text("x", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def disk(folder: Path) -> tuple[int, int]:
    p = Path(folder)
    while not p.exists() and p.parent != p:
        p = p.parent
    try:
        u = shutil.disk_usage(p)
        return u.free, u.total
    except OSError:
        return 0, 0


def machine(cfg: dict) -> dict:
    from . import lock
    data = Path(cfg["data"]["dir"]).expanduser()
    osn, osv = _os()
    gpus, metal, cuda = _gpus()
    free, total = disk(data)
    return {"os": osn, "os_version": osv, "arch": _platform.machine(), "platform": lock.platform_key(),
            "cpu": _cpu(), "cores": os.cpu_count() or 0, "ram_bytes": _ram(), "gpu": gpus, "metal": metal,
            "cuda": cuda, "data_dir": _tilde(data), "disk_free_bytes": free, "disk_total_bytes": total,
            "writable": writable(data), "python": _platform.python_version(),
            "packaged": bool(getattr(sys, "frozen", False))}


def _tilde(p) -> str:
    s, home = str(p), str(Path.home())
    return "~" + s[len(home):] if len(home) > 1 and s.startswith(home) else s


# ---- what Form Studio can use -------------------------------------------------------------------------------------

def programs(rows: list[dict]) -> list[dict]:
    from . import verdicts
    out = []
    for r in rows:
        if r["group"] not in ("slicer", "cad"):
            continue
        pg = r.get("program") or {}
        pin = pg.get("pinned") or {}
        own = pg.get("own") or {}
        st = pg.get("state") or ("ready" if r["status"] == "ok" else "missing")
        copy = "pinned" if pin.get("installed") and not own.get("on") else "own" if r["status"] == "ok" else "none"
        version = (pin.get("version") if copy == "pinned" else (own.get("version") or r.get("version"))) or ""
        out.append({"id": r["id"], "label": r["label"], "found": r["status"] == "ok", "copy": copy,
                    "path": own.get("path", "") if copy == "own" else "", "version": version,
                    "pinned_version": pin.get("version", ""), "pinned_available": bool(pin.get("available")),
                    "verdict": verdicts.of_row(r),
                    "state": st, "group": r["group"]})
    return out


def agents(rows: list[dict]) -> list[dict]:
    """Agents found here, by the detectors' own words; nothing is invented (no model names here)."""
    by = {r["id"]: r for r in rows}
    out = []
    for r in rows:
        if r["group"] not in ("ai", "agents") or "." in r["id"] or r.get("absent"):
            continue
        sign = by.get(r["id"] + ".signin")
        out.append({"id": r["id"], "label": r["label"], "found": r["status"] == "ok", "version": r.get("version", ""),
                    "signed_in": None if sign is None or sign["status"] == "info" else sign["status"] == "ok"})
    return out


def modules(rows: list[dict], health: dict | None = None) -> list[dict]:
    broken = {b["id"] for b in (health or {}).get("broken", [])}
    out = []
    for r in rows:
        m = r.get("module")
        if not m or r["group"] in ("slicer", "cad"):
            continue
        st = "builtin" if m.get("kind") == "builtin" else m.get("state", "missing")
        if r["id"] in broken and st in ("ready", "update"):
            st = "broken"
        out.append({"id": r["id"], "label": m["label"], "kind": m["kind"], "state": st,
                    "size_bytes": m.get("size_bytes", 0), "size": m.get("size", ""),
                    "noncommercial": bool(m.get("noncommercial")),
                    "licence_accepted": bool(m.get("noncommercial")) and st in ("ready", "update", "broken")})
    return out


def printers(cfg: dict) -> dict:
    from .. import purpose
    out = {"count": 0, "names": [], "default": None, "brands": []}
    if not purpose.printing(cfg):
        return out
    try:
        from .. import printers as pr
        out["default"] = pr.default_choice(cfg)
        inv = pr.inventory(cfg)
        names = [p.get("name", "") for p in inv.get("printers", []) if isinstance(p, dict)]
        out.update(count=len(names), names=names[:24])
    except Exception:                                    # noqa: BLE001 (a slicer's files must never break this)
        names = []
    from . import plan
    seen = list(dict.fromkeys(b for n in names + [str((out["default"] or {}).get("machine") or "")]
                              for b in [plan.brand_of(n)] if b))
    out["brands"] = seen
    return out


# ---- the whole --------------------------------------------------------------------------------------------------

def _file(cfg: dict) -> Path:
    from . import apps
    return apps.root(cfg) / FILE


def measure(cfg: dict, rows: list[dict] | None = None) -> dict:
    from .. import installer, purpose
    t0 = time.time()
    rows = installer.survey(cfg) if rows is None else rows
    health = None
    try:
        from . import doctor
        health = doctor.last(cfg)
    except Exception:                                    # noqa: BLE001
        pass
    from .. import __version__
    return {"ts": time.time(), "app_version": __version__, "machine": machine(cfg), "programs": programs(rows),
            "agents": agents(rows), "modules": modules(rows, health), "printers": printers(cfg),
            "purpose": {"default": purpose.default(cfg), "printing": purpose.printing(cfg)},
            "seconds": round(time.time() - t0, 2)}


def get(cfg: dict, refresh: bool = False, rows: list[dict] | None = None) -> dict:
    p = _file(cfg)
    with _lock:
        if not refresh:
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                from .. import __version__
                if time.time() - float(d.get("ts", 0)) < INVENTORY_TTL_S and d.get("app_version") == __version__:
                    d["cached"] = True
                    d["machine"]["disk_free_bytes"], _ = disk(Path(cfg["data"]["dir"]).expanduser())   # always now
                    return d
            except (OSError, ValueError, KeyError, TypeError):
                pass
        d = measure(cfg, rows)
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
            tmp.replace(p)
        except OSError:
            pass
        d["cached"] = False
        return d


def invalidate(cfg: dict) -> None:
    try:
        _file(cfg).unlink(missing_ok=True)
    except OSError:
        pass
