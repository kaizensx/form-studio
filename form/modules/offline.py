"""Offline bundles: the mirror files a set of modules needs, in one zip, for a computer that cannot reach the mirror.

    make(out, ids, platform, cfg, io)    fetch (or reuse) every file and write the zip
    read(path)                           what a bundle holds (its manifest), nothing written
    install(path, cfg)                   check every file against THIS copy's lock, then keep them as a seed folder
                                         (<modules>/offline/<tag>/); installs then read them instead of the network

The zip holds form-bundle.json (schema, the lock tag, the platform, the module ids, each file's name, size and
SHA-256), lock.json (the subset of the lock those files come from, for the record) and files/<name>. Importing never
trusts the bundle's own list: each file must be one this copy's lock names, with exactly the lock's size and SHA-256,
or the whole import is refused and nothing is kept. A file the lock does not name is refused too.

    form modules bundle --for plan|<platform>|all [--ids a,b] --out bundle.zip
    form modules import bundle.zip        (or a folder holding one, such as a USB drive)
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath

from . import lock as _lock
from . import mirror as _mirror

SCHEMA = 1
MANIFEST = "form-bundle.json"
CHUNK = 1 << 20


class BundleError(RuntimeError):
    pass


def entries_for(sid: str, plat: str, lk: dict) -> list[dict]:
    """Every file an install of `sid` reads on `plat` (the module Python and uv too, what a program needs)."""
    from . import registry
    m = registry.get(sid)
    out: list[dict] = []
    if m is None:
        return out
    try:
        if m.kind == "env":
            out += _lock.module_files(sid, plat, lk)
            out += list(_lock.runtime_files(plat, lk).values())
        if m.kind == "app":
            seen: set = set()

            def app(aid):
                if aid in seen:
                    return
                seen.add(aid)
                a, pe, fs = _lock.app_platform(aid, plat, lk)
                for need in [*a.get("needs", []), *(["helper.7zip"] if pe.get("format") in ("7z", "nsis") else [])]:
                    app(need)
                out.extend(fs)
            app(sid)
        if m.kind == "download" or sid == "recon.learned":
            out += [e for e, _p in _lock.data_files(sid, lk)[1]]
    except _lock.LockError:
        return []
    flat = []
    for e in out:
        flat += _lock.parts_of(e, lk) or [e]                # a split file travels as its parts
    return list({e["name"]: e for e in flat}.values())


def ids_for(target: str, cfg: dict | None = None) -> tuple[list[str], str]:
    """(module ids, platform) for --for plan | <platform> | all."""
    from . import registry
    lk = _lock.load()
    here = _lock.platform_key()
    mirror_kinds = ("env", "app", "download")
    if target == "plan":
        from . import plan
        p = plan.compute(cfg)
        ids = [i["id"] for i in p["need"] + p["have"] if i["kind"] in mirror_kinds]
        return [i for i in ids if entries_for(i, here, lk)], here
    plat = here if target == "all" else target
    if plat not in _lock.PLATFORMS:
        raise BundleError(f"Unknown platform {target!r}. Use plan, all, or one of: {', '.join(_lock.PLATFORMS)}.")
    ids = [m.id for m in registry.MODULES if m.kind in mirror_kinds and entries_for(m.id, plat, lk)]
    return ids, plat


def make(out: Path, ids: list[str], plat: str | None = None, cfg: dict | None = None, io=None) -> dict:
    lk = _lock.load()
    plat = plat or _lock.platform_key()
    tag = lk.get("tag", "")
    files = {}
    for sid in ids:
        for e in entries_for(sid, plat, lk):
            files[e["name"]] = e
    if not files:
        raise BundleError("None of these modules has files on the mirror for " + plat + ".")
    out = Path(out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="form-bundle-"))
    try:
        from . import prefetch
        cache = prefetch.folder(cfg, tag)
        got = {}
        for i, (name, e) in enumerate(sorted(files.items())):
            if io is not None:
                io.say(f"{i + 1}/{len(files)} {name} ({e['size'] / 1e6:.1f} MB)")
            src = cache / name
            got[name] = src if _mirror.verified(src, e) else _mirror.fetch(e, work, tag, io, lk, resume=True)
        sub = {"schema": lk.get("schema"), "tag": tag, "python": lk.get("python"), "uv": lk.get("uv"),
               "platforms": [plat], "files": [files[n] for n in sorted(files)]}
        manifest = {"schema": SCHEMA, "kind": "form-studio-modules", "tag": tag, "platform": plat, "ids": list(ids),
                    "made": time.strftime("%Y-%m-%dT%H:%M:%S"), "app_version": _app_version(),
                    "files": [{"name": n, "size": files[n]["size"], "sha256": files[n]["sha256"]} for n in sorted(files)]}
        tmp = out.with_name(out.name + ".part")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED, allowZip64=True) as z:   # archives are compressed already
            z.writestr(MANIFEST, json.dumps(manifest, indent=1))
            z.writestr("lock.json", json.dumps(sub, indent=1))
            for n in sorted(files):
                z.write(got[n], "files/" + n)
        tmp.replace(out)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {"out": str(out), "files": len(files), "bytes": sum(e["size"] for e in files.values()), "tag": tag,
            "platform": plat, "ids": list(ids)}


def _app_version() -> str:
    from .. import __version__
    return __version__


def find(path: Path) -> Path:
    """The bundle at `path`: the zip itself, or the newest form-studio bundle zip in a folder (a USB drive)."""
    p = Path(path).expanduser()
    if p.is_file():
        return p
    if p.is_dir():
        cands = []
        for z in sorted(p.glob("*.zip"), key=lambda x: x.stat().st_mtime, reverse=True):
            try:
                with zipfile.ZipFile(z) as zz:
                    if MANIFEST in zz.namelist():
                        cands.append(z)
            except (zipfile.BadZipFile, OSError):
                continue
        if cands:
            return cands[0]
        raise BundleError(f"There is no Form Studio module bundle in {p}.")
    raise BundleError(f"{p} is not there.")


def read(path: Path) -> dict:
    z = find(path)
    try:
        with zipfile.ZipFile(z) as zz:
            m = json.loads(zz.read(MANIFEST))
    except (KeyError, ValueError, zipfile.BadZipFile, OSError) as e:
        raise BundleError(f"{z.name} is not a Form Studio module bundle ({e}).") from None
    if m.get("kind") != "form-studio-modules" or m.get("schema") != SCHEMA:
        raise BundleError(f"{z.name} is not a module bundle this Form Studio reads.")
    return {**m, "path": str(z)}


def install(path: Path, cfg: dict | None = None) -> dict:
    """Check every file against this copy's lock; keep them only when all of them match."""
    from . import apps
    man = read(path)
    z = Path(man["path"])
    lk = _lock.load()
    tag = lk.get("tag", "")
    want = {f["name"]: f for f in lk.get("files", [])}
    dest = apps.root(cfg) / "offline" / (tag or "untagged")
    tmp = dest.with_name(dest.name + f".partial-{os.getpid()}")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    refused: list[str] = []
    kept = 0
    nbytes = 0
    try:
        with zipfile.ZipFile(z) as zz:
            for info in zz.infolist():
                if not info.filename.startswith("files/") or info.is_dir():
                    continue
                pp = PurePosixPath(info.filename)
                name = pp.name
                if len(pp.parts) != 2 or name.startswith(".") or "\\" in name:
                    refused.append(f"{info.filename}: not a plain file name")
                    continue
                e = want.get(name)
                if e is None:
                    refused.append(f"{name}: this version's lock does not name it")
                    continue
                if e.get("parts"):
                    refused.append(f"{name}: a split file travels as its parts")
                    continue
                h = hashlib.sha256()
                n = 0
                with zz.open(info) as r, open(tmp / name, "wb") as w:
                    for b in iter(lambda: r.read(CHUNK), b""):
                        h.update(b)
                        n += len(b)
                        w.write(b)
                if n != e["size"] or h.hexdigest() != e["sha256"]:
                    refused.append(f"{name}: SHA-256 {h.hexdigest()[:16]}…, {n} bytes; the lock pins "
                                   f"{e['sha256'][:16]}…, {e['size']} bytes")
                    continue
                kept += 1
                nbytes += n
        if refused:
            raise BundleError("The bundle was refused, nothing was kept: " + "; ".join(refused[:6]) +
                              (f" (and {len(refused) - 6} more)" if len(refused) > 6 else "") + ".")
        if not kept:
            raise BundleError("The bundle holds no file this version of Form Studio uses.")
        dest.mkdir(parents=True, exist_ok=True)
        for f in tmp.iterdir():
            f.replace(dest / f.name)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    other = man.get("tag") and man.get("tag") != tag
    return {"imported": kept, "bytes": nbytes, "folder": str(dest), "ids": man.get("ids", []), "tag": tag,
            "bundle_tag": man.get("tag", ""), "platform": man.get("platform", ""),
            "note": (f"The bundle was made for modules {man['tag']}; the files this version also pins were kept."
                     if other else "Every file matches this version's lock. Install from Settings › Modules or "
                                   "Set up everything I need: nothing is downloaded for them.")}


def stored(cfg: dict | None = None) -> dict:
    from . import apps
    d = apps.root(cfg) / "offline"
    n = b = 0
    if d.is_dir():
        for f in d.rglob("*"):
            if f.is_file():
                n += 1
                b += f.stat().st_size
    return {"files": n, "bytes": b, "folder": str(d)}


def forget(cfg: dict | None = None) -> dict:
    from . import apps
    d = apps.root(cfg) / "offline"
    s = stored(cfg)
    shutil.rmtree(d, ignore_errors=True)
    return {"removed": s["files"], "bytes": s["bytes"]}
