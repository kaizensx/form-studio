"""The lock manifest: every file a module install may use, with its size and SHA-256, for each platform.

    form/modules/lock.json      written by scripts/modules/build_mirror.py, shipped with the app

    {"schema": 1, "tag": "modules-…", "python": "3.12.15", "uv": "0.13.7",
     "platforms": ["macos-arm64", "macos-x86_64", "linux-x86_64", "windows-x86_64"],
     "files":   [{"name", "kind": wheel|uv|python|source|licence|tool, "package", "version", "platforms": [...],
                  "modules": [...], "url", "size", "sha256", "licence"}],
     "modules": {module id: {platform: [file name, ...]}},      the wheels of its environment, the whole closure
     "runtime": {platform: {"uv": file name, "python": file name}},
     "missing": {module id: {platform: "why there is no build"}}}

A module is updated only when a new lock ships with a new Form Studio: the app never resolves a version itself.
FORM_MODULES_LOCK points at another lock file (tests, a mirror being prepared).
"""
from __future__ import annotations

import hashlib
import json
import os
import platform as _platform
import sys
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCK_FILE = HERE / "lock.json"
SCHEMA = 1
PLATFORMS = ("macos-arm64", "macos-x86_64", "linux-x86_64", "windows-x86_64")
KINDS = ("wheel", "uv", "python", "source", "licence", "tool")


class LockError(RuntimeError):
    pass


def platform_key(os_name: str | None = None, machine: str | None = None) -> str:
    o = os_name or sys.platform
    o = "macos" if o in ("darwin", "macos") else "windows" if o.startswith("win") else "linux"
    m = (machine or _platform.machine()).lower()
    m = "arm64" if m in ("arm64", "aarch64") else "x86_64" if m in ("x86_64", "amd64") else m
    return f"{o}-{m}"


def path() -> Path:
    return Path(os.environ["FORM_MODULES_LOCK"]).expanduser() if os.environ.get("FORM_MODULES_LOCK") else LOCK_FILE


@lru_cache(maxsize=4)
def _read(p: str, mtime: float) -> dict:
    try:
        d = json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise LockError(f"The module lock ({Path(p).name}) could not be read: {e}") from None
    if d.get("schema") != SCHEMA:
        raise LockError(f"The module lock has schema {d.get('schema')}, this Form Studio reads {SCHEMA}.")
    return d


def load() -> dict:
    p = path()
    try:
        mtime = p.stat().st_mtime
    except OSError:
        raise LockError(f"The module lock is missing ({p}). This copy of Form Studio is incomplete.") from None
    return _read(str(p), mtime)


def files_by_name(lk: dict | None = None) -> dict[str, dict]:
    lk = lk or load()
    return {f["name"]: f for f in lk.get("files", [])}


def module_files(mid: str, plat: str | None = None, lk: dict | None = None) -> list[dict]:
    """The wheels of a module's environment on this platform. Raises LockError naming why when there are none."""
    lk = lk or load()
    plat = plat or platform_key()
    per = (lk.get("modules") or {}).get(mid)
    if per is None:
        raise LockError(f"This version of Form Studio has no pinned build of the {_label(mid)}.")
    names = per.get(plat)
    if not names:
        why = ((lk.get("missing") or {}).get(mid) or {}).get(plat) or "no pinned build for this platform"
        raise LockError(f"The {_label(mid)} is not available on {plat} in this version of Form Studio ({why}).")
    by = files_by_name(lk)
    out = []
    for n in names:
        if n not in by:
            raise LockError(f"The module lock names {n} for the {_label(mid)} but does not list it.")
        out.append(by[n])
    return out


def runtime_files(plat: str | None = None, lk: dict | None = None) -> dict[str, dict]:
    """{"uv": entry, "python": entry} for this platform."""
    lk = lk or load()
    plat = plat or platform_key()
    rt = (lk.get("runtime") or {}).get(plat)
    if not rt or not rt.get("uv") or not rt.get("python"):
        raise LockError(f"This version of Form Studio has no pinned Python for modules on {plat}.")
    by = files_by_name(lk)
    return {k: by[rt[k]] for k in ("uv", "python")}


def available(mid: str, plat: str | None = None) -> bool:
    try:
        module_files(mid, plat)
        runtime_files(plat)
        return True
    except LockError:
        return False


def digest(mid: str, plat: str | None = None, lk: dict | None = None) -> str:
    """One hash over a module's pinned files on a platform: an installed environment carries it in its marker, so a
    new lock that changes any file marks the module "Needs update"."""
    lk = lk or load()
    plat = plat or platform_key()
    try:
        fs = module_files(mid, plat, lk)
        rt = runtime_files(plat, lk)
    except LockError:
        return ""
    h = hashlib.sha256()
    for f in sorted([*fs, rt["python"]], key=lambda f: f["name"]):
        h.update(f"{f['name']} {f['sha256']}\n".encode())
    return h.hexdigest()[:16]


def size(mid: str, plat: str | None = None, lk: dict | None = None) -> int:
    """Bytes a module downloads on a platform: its wheels and, the first time, the Python (0 when not in the lock)."""
    try:
        lk = lk or load()
        return sum(f["size"] for f in module_files(mid, plat, lk)) + runtime_files(plat, lk)["python"]["size"]
    except LockError:
        return 0


def licences(lk: dict | None = None) -> list[dict]:
    """The licence and source files in the mirror: Settings › About › Licences lists them."""
    lk = lk or load()
    return [f for f in lk.get("files", []) if f["kind"] in ("licence", "source")]


def validate(lk: dict) -> list[str]:
    """Problems in a lock's own structure (build_mirror.py and the tests run this)."""
    bad = []
    names = set()
    for f in lk.get("files", []):
        n = f.get("name", "")
        if not n or "/" in n or "\\" in n or n.startswith("."):
            bad.append(f"bad file name {n!r}")
        if n in names:
            bad.append(f"{n} is listed twice")
        names.add(n)
        fn = f.get("file", n)                       # the name it is saved under, when the asset name differs
        if not fn or "/" in fn or "\\" in fn or fn.startswith(".") or (fn != n and not fn.endswith(".whl")):
            bad.append(f"{n}: bad file name {fn!r}")
        if f.get("kind") not in KINDS:
            bad.append(f"{n}: unknown kind {f.get('kind')!r}")
        if not (isinstance(f.get("sha256"), str) and len(f["sha256"]) == 64 and
                all(c in "0123456789abcdef" for c in f["sha256"])):
            bad.append(f"{n}: no SHA-256")
        if not isinstance(f.get("size"), int) or f["size"] <= 0:
            bad.append(f"{n}: no size")
        if not str(f.get("url", "")).endswith("/" + n):
            bad.append(f"{n}: its URL does not end in its name")
    for mid, per in (lk.get("modules") or {}).items():
        for plat, ns in per.items():
            for n in ns:
                if n not in names:
                    bad.append(f"{mid} on {plat} names {n}, which is not listed")
    for plat, rt in (lk.get("runtime") or {}).items():
        for k in ("uv", "python"):
            if rt.get(k) not in names:
                bad.append(f"runtime {k} on {plat} is not listed")
    return bad


def _label(mid: str) -> str:
    from . import registry
    return registry.label(mid, mid)
