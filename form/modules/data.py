"""Data modules from the module mirror: the example library (CADEvolve-G's generators, Apache-2.0) and the learned
reconstruction weights (CAD-Recode, CC BY-NC 4.0, with the Qwen2 tokenizer files, Apache-2.0).

Both come only from Form Studio's mirror, pinned in the lock by size and SHA-256 (a file over one asset's size limit
is carried in parts and joined, then checked as a whole). The files are written into a temporary folder beside the
module's folder and moved into place only when every one is there and checked; the marker (form-download.json) is
written last. The licence and attribution of each stay in the mirror beside the files and in Settings › About ›
Licences; the weights are non-commercial, and the install asks for that licence to be accepted first.
"""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path, PurePosixPath

from . import lock as _lock
from . import mirror as _mirror

MARKER = "form-download.json"


class DataError(RuntimeError):
    pass


def install(mid: str, dest: Path, io=None, cache: Path | None = None) -> dict:
    """Fetch every file of data module `mid` into `dest` (replacing what is there only when all of it worked)."""
    try:
        lk = _lock.load()
        d, files = _lock.data_files(mid, lk)
    except _lock.LockError as e:
        raise DataError(str(e)) from None
    tag = lk.get("tag", "")
    dest = Path(dest)
    part = dest.with_name(dest.name + f".partial-{os.getpid()}")
    cache = cache or dest.parent / f".{dest.name}.cache-{os.getpid()}"
    shutil.rmtree(part, ignore_errors=True)
    try:
        sums = {}
        for entry, rel in files:
            if io is not None and io.cancelled():
                raise DataError("cancelled")
            try:
                got = _mirror.fetch(entry, cache, tag, io, lk)
            except _mirror.MirrorError as e:
                raise DataError(str(e)) from None
            out = part.joinpath(*PurePosixPath(rel).parts)
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(got), str(out))
            sums[rel] = entry["sha256"]
        info = {"module": mid, "name": d.get("name", mid), "version": d.get("version", ""),
                "licence": d.get("licence", ""), "attribution": d.get("attribution", ""), "lock": tag,
                "mirror": _mirror.base_url(tag), "sha256": sums, "installed": time.strftime("%Y-%m-%dT%H:%M:%S")}
        (part / MARKER).write_text(json.dumps(info, indent=1), encoding="utf-8")
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        part.rename(dest)
        try:
            from . import doctor
            doctor.write_manifest(dest)                 # what the health check verifies later
        except Exception:                               # noqa: BLE001
            pass
    except BaseException:
        shutil.rmtree(part, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(cache, ignore_errors=True)
    return info


def describe(mid: str) -> dict:
    """{"files", "bytes", "version", "licence", "attribution"} for the install's plan; {} when the lock has none."""
    try:
        d, files = _lock.data_files(mid)
    except _lock.LockError:
        return {}
    return {"files": len(files), "bytes": sum(e["size"] for e, _ in files), "version": d.get("version", ""),
            "licence": d.get("licence", ""), "attribution": d.get("attribution", ""),
            "parts": sum(len(e.get("parts") or []) for e, _ in files)}
