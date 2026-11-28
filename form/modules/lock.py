"""The lock manifest: every file a module install may use, with its size and SHA-256, for each platform.

    form/modules/lock.json      written by scripts/modules/build_mirror.py, shipped with the app

    {"schema": 2, "tag": "modules-…", "python": "3.12.15", "uv": "0.13.7",
     "platforms": ["macos-arm64", "macos-x86_64", "linux-x86_64", "windows-x86_64"],
     "files":   [{"name", "kind": wheel|uv|python|source|licence|program|data|part, "package", "version",
                  "platforms": [...], "modules": [...], "url", "size", "sha256", "licence", "upstream"}],
     "modules": {module id: {platform: [file name, ...]}},      the wheels of its environment, the whole closure
     "runtime": {platform: {"uv": file name, "python": file name}},
     "apps":    {id: {"name", "version", "licence", "kind": app|runtime|helper, "needs": [app id, ...], "tested",
                      "platforms": {platform or "all": {"file", "format", "exe": [path or glob, ...], "keep": [...],
                                                        "with": [file name, ...], "version"}},
                      "sources": [file name, ...], "licences": [file name, ...]}},
     "data":    {module id: {"name", "version", "licence", "attribution", "noncommercial",
                             "files": [{"file": file name, "path": where it goes in the module's folder}],
                             "licences": [file name, ...]}},
     "missing": {module or app id: {platform: "why there is no build"}}}

A program is the official release file of the version Form Studio was tested with (a dmg, zip, tarball, AppImage,
jar or installer), installed by form/modules/apps.py into Form Studio's own folder. A file larger than one mirror
asset may be (GitHub: 2 GiB) is listed once with "parts": [part file names] and no URL of its own; each part is a
"part" entry, and the mirror client joins them and checks the whole file's size and SHA-256 as well as each part's.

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
SCHEMA = 2
READS = (1, 2)                          # a schema-1 lock (Python modules only) is still read
PLATFORMS = ("macos-arm64", "macos-x86_64", "linux-x86_64", "windows-x86_64")
KINDS = ("wheel", "uv", "python", "source", "licence", "tool", "program", "data", "part")
FORMATS = ("dmg", "zip", "tar", "appimage", "7z", "nsis", "jar", "7zip", "file")
PART_MAX = 2 * 1024 ** 3                # GitHub's limit for one release asset


class LockError(RuntimeError):
    pass


def platform_key(os_name: str | None = None, machine: str | None = None) -> str:
    o = os_name or sys.platform
    o = "macos" if o in ("darwin", "macos") else "windows" if o.startswith("win") else "linux"
    m = (machine or _platform.machine()).lower()
    m = "arm64" if m in ("arm64", "aarch64") else "x86_64" if m in ("x86_64", "amd64") else m
    return f"{o}-{m}"


# A newer lock this copy of Form Studio accepted for its own version (form/modules/lockindex.py sets it at start when
# <modules>/locks/accepted.json names one for exactly this app version). None: the lock shipped with the app.
ACCEPTED: Path | None = None


def path() -> Path:
    if ACCEPTED is not None and ACCEPTED.is_file():     # set only for exactly this app version (lockindex.activate)
        return ACCEPTED
    if os.environ.get("FORM_MODULES_LOCK"):
        return Path(os.environ["FORM_MODULES_LOCK"]).expanduser()
    return LOCK_FILE


def read_bundled() -> dict:
    """The lock that shipped with this copy of Form Studio (or FORM_MODULES_LOCK), never an accepted newer one: what
    this version was tested with."""
    p = Path(os.environ["FORM_MODULES_LOCK"]).expanduser() if os.environ.get("FORM_MODULES_LOCK") else LOCK_FILE
    try:
        return _read(str(p), p.stat().st_mtime)
    except OSError:
        raise LockError(f"The module lock is missing ({p}).") from None


@lru_cache(maxsize=4)
def _read(p: str, mtime: float) -> dict:
    try:
        d = json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise LockError(f"The module lock ({Path(p).name}) could not be read: {e}") from None
    if d.get("schema") not in READS:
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


# ---- programs and data --------------------------------------------------------------------------------------------

def app(aid: str, lk: dict | None = None) -> dict | None:
    """A program's entry in the lock (its pinned version, formats and files per platform), or None."""
    lk = lk or load()
    return (lk.get("apps") or {}).get(aid)


def app_platform(aid: str, plat: str | None = None, lk: dict | None = None) -> tuple[dict, dict, list[dict]]:
    """(the app's entry, its platform entry, [the main file, then its companion files]). Raises LockError with the
    reason when the lock has no build of it for this platform (the "missing" reason when there is one)."""
    lk = lk or load()
    plat = plat or platform_key()
    a = app(aid, lk)
    if a is None:
        raise LockError(f"This version of Form Studio has no pinned copy of {_label(aid)}.")
    per = a.get("platforms") or {}
    pe = per.get(plat) or per.get("all")
    if not pe:
        why = ((lk.get("missing") or {}).get(aid) or {}).get(plat) or "upstream publishes no build for it"
        raise LockError(f"Form Studio has no pinned copy of {_label(aid)} for {plat}: {why}.")
    by = files_by_name(lk)
    out = []
    for n in [pe["file"], *pe.get("with", [])]:
        if n not in by:
            raise LockError(f"The module lock names {n} for {_label(aid)} but does not list it.")
        out.append(by[n])
    return a, pe, out


def app_available(aid: str, plat: str | None = None, lk: dict | None = None) -> bool:
    try:
        app_platform(aid, plat, lk)
        return True
    except LockError:
        return False


def app_version(aid: str, plat: str | None = None, lk: dict | None = None) -> str:
    """The pinned version on this platform ("" when the lock has none here)."""
    try:
        a, pe, _ = app_platform(aid, plat, lk)
    except LockError:
        return ""
    return pe.get("version") or a.get("version", "")


def app_size(aid: str, plat: str | None = None, lk: dict | None = None) -> int:
    """Bytes a program downloads on this platform, with what it needs (a Java runtime), 0 when not in the lock."""
    try:
        lk = lk or load()
        a, _pe, fs = app_platform(aid, plat, lk)
        return sum(f["size"] for f in fs) + sum(app_size(n, plat, lk) for n in a.get("needs", []))
    except LockError:
        return 0


def data_files(mid: str, lk: dict | None = None) -> tuple[dict, list[tuple[dict, str]]]:
    """(a data module's entry, [(file entry, its path in the module's folder)])."""
    lk = lk or load()
    d = (lk.get("data") or {}).get(mid)
    if d is None:
        raise LockError(f"This version of Form Studio has no pinned copy of the {_label(mid)}.")
    by = files_by_name(lk)
    out = []
    for f in d.get("files", []):
        if f["file"] not in by:
            raise LockError(f"The module lock names {f['file']} for the {_label(mid)} but does not list it.")
        out.append((by[f["file"]], f["path"]))
    return d, out


def data_size(mid: str, lk: dict | None = None) -> int:
    try:
        return sum(e["size"] for e, _p in data_files(mid, lk)[1])
    except LockError:
        return 0


def parts_of(entry: dict, lk: dict | None = None) -> list[dict]:
    """The part entries of a split file, in order ([] for a whole file)."""
    if not entry.get("parts"):
        return []
    by = files_by_name(lk or load())
    return [by[n] for n in entry["parts"]]


def assets(lk: dict) -> list[dict]:
    """Every file that is one asset on the mirror (a split file is its parts, not itself)."""
    return [f for f in lk.get("files", []) if not f.get("parts")]


def licences(lk: dict | None = None) -> list[dict]:
    """The licence and source files in the mirror: Settings › About › Licences lists them."""
    lk = lk or load()
    return [f for f in lk.get("files", []) if f["kind"] in ("licence", "source")]


def _bad_name(n: str) -> bool:
    return not n or "/" in n or "\\" in n or n.startswith(".")


def validate(lk: dict) -> list[str]:
    """Problems in a lock's own structure (build_mirror.py and the tests run this)."""
    bad = []
    names = set()
    for f in lk.get("files", []):
        n = f.get("name", "")
        if _bad_name(n):
            bad.append(f"bad file name {n!r}")
        if n in names:
            bad.append(f"{n} is listed twice")
        names.add(n)
        fn = f.get("file", n)                       # the name it is saved under, when the asset name differs
        if _bad_name(fn) or (fn != n and not fn.endswith(".whl")):
            bad.append(f"{n}: bad file name {fn!r}")
        if f.get("kind") not in KINDS:
            bad.append(f"{n}: unknown kind {f.get('kind')!r}")
        if not (isinstance(f.get("sha256"), str) and len(f["sha256"]) == 64 and
                all(c in "0123456789abcdef" for c in f["sha256"])):
            bad.append(f"{n}: no SHA-256")
        if not isinstance(f.get("size"), int) or f["size"] <= 0:
            bad.append(f"{n}: no size")
        if f.get("parts"):
            if f.get("url"):
                bad.append(f"{n}: a split file has no URL of its own (its parts do)")
        elif not str(f.get("url", "")).endswith("/" + n):
            bad.append(f"{n}: its URL does not end in its name")
        if isinstance(f.get("size"), int) and f["size"] > PART_MAX and not f.get("parts"):
            bad.append(f"{n}: larger than one mirror asset may be ({PART_MAX} bytes); split it")
    by = {f.get("name"): f for f in lk.get("files", [])}
    for f in lk.get("files", []):
        ps = f.get("parts") or []
        for pn in ps:
            if pn not in by or by[pn].get("kind") != "part":
                bad.append(f"{f['name']}: its part {pn} is not listed as a part")
        if ps and all(pn in by for pn in ps) and sum(by[pn].get("size", 0) for pn in ps) != f.get("size"):
            bad.append(f"{f['name']}: its parts do not add up to its size")
    for mid, per in (lk.get("modules") or {}).items():
        for plat, ns in per.items():
            for n in ns:
                if n not in names:
                    bad.append(f"{mid} on {plat} names {n}, which is not listed")
    for plat, rt in (lk.get("runtime") or {}).items():
        for k in ("uv", "python"):
            if rt.get(k) not in names:
                bad.append(f"runtime {k} on {plat} is not listed")
    apps = lk.get("apps") or {}
    for aid, a in apps.items():
        if not a.get("version"):
            bad.append(f"app {aid}: no version")
        for plat, pe in (a.get("platforms") or {}).items():
            if plat != "all" and plat not in PLATFORMS:
                bad.append(f"app {aid}: unknown platform {plat}")
            if pe.get("format") not in FORMATS:
                bad.append(f"app {aid} on {plat}: unknown format {pe.get('format')!r}")
            if not pe.get("exe"):
                bad.append(f"app {aid} on {plat}: no exe")
            for n in [pe.get("file"), *pe.get("with", [])]:
                if n not in names:
                    bad.append(f"app {aid} on {plat} names {n}, which is not listed")
        for n in [*a.get("sources", []), *a.get("licences", [])]:
            if n not in names:
                bad.append(f"app {aid} names {n}, which is not listed")
        for need in a.get("needs", []):
            if need not in apps:
                bad.append(f"app {aid} needs {need}, which the lock does not carry")
        if a.get("copyleft") and not a.get("sources"):
            bad.append(f"app {aid} is copyleft and carries no source")
    for mid, d in (lk.get("data") or {}).items():
        for f in d.get("files", []):
            if f.get("file") not in names:
                bad.append(f"data {mid} names {f.get('file')}, which is not listed")
            pth = str(f.get("path", "")).replace("\\", "/")
            if not pth or pth.startswith("/") or ".." in pth.split("/"):
                bad.append(f"data {mid}: bad path {pth!r}")
        if not d.get("licences"):
            bad.append(f"data {mid}: no licence file")
        for n in d.get("licences", []):
            if n not in names:
                bad.append(f"data {mid} names {n}, which is not listed")
    return bad


def _label(mid: str) -> str:
    from . import registry
    return {"runtime.java": "the Java runtime", "helper.7zip": "the unpacking tool"}.get(mid) or registry.label(mid, mid)
