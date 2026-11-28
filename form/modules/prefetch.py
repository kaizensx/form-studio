"""Downloads ahead of a setup run: every mirror file the chosen modules need, several at once, resumable.

    entries(id, lk)                 the lock entries an install of `id` reads on this platform (what is already
                                    installed, such as the module Python or uv, is left out)
    run(job_steps, cfg, io)         fetch them into <modules>/.downloads/<tag>/, PARALLEL at a time, with each step's
                                    own progress; returns {step id: error or ""}
    clean(cfg, ids)                 delete what the finished steps used

Each file is checked against its size and SHA-256 like any download (form/modules/mirror.py). An unfinished file stays
as <name>.part, so pressing "Set up everything I need" again after a dropped connection, a cancel or a restart asks the
mirror only for the rest. The installs that follow read the files from this folder (it is a seed folder: mirror.seeds()),
one after another, each built in a temporary folder and moved into place only when it worked, as before.
"""
from __future__ import annotations

import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import lock as _lock
from . import mirror as _mirror

PARALLEL = 4


def folder(cfg: dict | None, tag: str) -> Path:
    from . import apps
    return apps.root(cfg) / ".downloads" / (tag or "untagged")


def _app_entries(aid: str, lk: dict, cfg: dict | None, seen: set, force: bool = False) -> list[dict]:
    from . import apps
    if aid in seen:
        return []
    seen.add(aid)
    try:
        a, pe, files = _lock.app_platform(aid, None, lk)
    except _lock.LockError:
        return []
    out = []
    for need in [*a.get("needs", []), *(["helper.7zip"] if pe.get("format") in ("7z", "nsis") else [])]:
        if not apps.installed(need, cfg):
            out += _app_entries(need, lk, cfg, seen)
    if force or not apps.installed(aid, cfg):
        out += files
    return out


def entries(sid: str, lk: dict | None = None, cfg: dict | None = None, force: bool = False) -> list[dict]:
    lk = lk or _lock.load()
    from . import registry
    m = registry.get(sid)
    if m is None:
        return []
    out: list[dict] = []
    if m.kind == "env":
        try:
            out += _lock.module_files(sid, None, lk)
            rt = _lock.runtime_files(None, lk)
        except _lock.LockError:
            return []
        from . import envs
        r = envs.root(cfg)
        uv_ok = (r / ".uv" / envs.UV_VERSION / "sha256").is_file()
        py_name = rt["python"]["name"].removesuffix(".tar.gz")
        py_ok = (r / ".python" / py_name / "sha256").is_file()
        out += ([] if uv_ok else [rt["uv"]]) + ([] if py_ok else [rt["python"]])
        if sid == "recon.learned":
            try:
                out += [e for e, _p in _lock.data_files(sid, lk)[1]]
            except _lock.LockError:
                pass
    elif m.kind == "app":
        out += _app_entries(sid, lk, cfg, set(), force)
    elif m.kind == "download":
        try:
            out += [e for e, _p in _lock.data_files(sid, lk)[1]]
        except _lock.LockError:
            return []
    return out


class _Progress:
    """One file's runner: says nothing per chunk (the job log stays short), adds its bytes to its step."""

    def __init__(self, tally, sid, name, cancelled):
        self.tally, self.sid, self.name, self._cancelled = tally, sid, name, cancelled

    def say(self, text):
        if "resuming" in text:
            self.tally.say(self.sid, text)

    def cancelled(self):
        return self._cancelled()

    def progress(self, got, _size):
        self.tally.set(self.sid, self.name, got)


class _Tally:
    def __init__(self, totals: dict, report, say):
        self.totals, self.report, self._say = totals, report, say
        self.got: dict[str, dict[str, int]] = {k: {} for k in totals}
        self.lock = threading.Lock()

    def set(self, sid, name, n):
        with self.lock:
            self.got[sid][name] = n
            done = sum(self.got[sid].values())
        if self.report:
            self.report(sid, done, self.totals[sid])

    def say(self, sid, text):
        if self._say:
            self._say(sid, text)


def run(ids: list[str], cfg: dict | None, report=None, say=None, cancelled=lambda: False, force: bool = False) -> dict:
    """Fetch every file the installs of `ids` need. report(id, done_bytes, total_bytes) and say(id, text) are called
    from worker threads. Returns {"errors": {id: message}, "bytes": downloaded over the network, "seconds"}."""
    try:
        lk = _lock.load()
    except _lock.LockError as e:
        return {"errors": {i: str(e) for i in ids}, "bytes": 0, "seconds": 0}
    tag = lk.get("tag", "")
    dest = folder(cfg, tag)
    owner: dict[str, str] = {}
    files: dict[str, dict] = {}
    for sid in ids:
        for e in entries(sid, lk, cfg, force):
            for pe in (_lock.parts_of(e, lk) or [e]):     # a split file is fetched part by part, each a seed
                if pe["name"] not in owner:
                    owner[pe["name"]] = sid
                    files[pe["name"]] = pe
    totals = {sid: sum(f["size"] for n, f in files.items() if owner[n] == sid) for sid in ids}
    tally = _Tally(totals, report, say)
    errors: dict[str, str] = {}
    before = {n: (dest / n).is_file() for n in files}
    t0 = time.time()

    def one(name: str):
        sid = owner[name]
        if sid in errors:
            return
        try:
            _mirror.fetch(files[name], dest, tag, _Progress(tally, sid, name, cancelled), lk, resume=True)
            tally.set(sid, name, files[name]["size"])
        except _mirror.MirrorError as e:
            errors.setdefault(sid, "cancelled" if cancelled() else str(e))
        except OSError as e:
            errors.setdefault(sid, f"{name} could not be written: {e}")
    if files:
        for sid in ids:
            if report and totals[sid]:
                report(sid, 0, totals[sid])
        with ThreadPoolExecutor(max_workers=PARALLEL, thread_name_prefix="form-fetch") as ex:
            list(ex.map(one, sorted(files, key=lambda n: -files[n]["size"])))     # the big ones first
    secs = time.time() - t0
    fetched = sum(f["size"] for n, f in files.items() if not before[n] and (dest / n).is_file())
    if fetched:
        from . import plan
        plan.record_speed(cfg, fetched, secs)
    return {"errors": errors, "bytes": fetched, "seconds": round(secs, 1), "files": len(files), "folder": str(dest)}


def clean(cfg: dict | None, ids: list[str]) -> None:
    """Delete the downloads of these (finished) installs, and the folder once it is empty."""
    try:
        lk = _lock.load()
    except _lock.LockError:
        return
    dest = folder(cfg, lk.get("tag", ""))
    if not dest.is_dir():
        return
    keep_cfg = cfg
    for sid in ids:
        for e in entries(sid, lk, keep_cfg) + _all_entries(sid, lk):
            for pe in (_lock.parts_of(e, lk) or [e]):
                (dest / pe["name"]).unlink(missing_ok=True)
                (dest / (pe["name"] + ".part")).unlink(missing_ok=True)
    try:
        if not any(dest.iterdir()):
            dest.rmdir()
            dest.parent.rmdir()
    except OSError:
        pass


def _all_entries(sid: str, lk: dict) -> list[dict]:
    """Every entry an install of sid can read, installed or not (what clean() may delete)."""
    from . import registry
    m = registry.get(sid)
    out: list[dict] = []
    try:
        if m is not None and m.kind == "env":
            out += _lock.module_files(sid, None, lk)
            out += list(_lock.runtime_files(None, lk).values())
        if m is not None and m.kind == "app":
            out += _lock.app_platform(sid, None, lk)[2]
        if m is not None and (m.kind == "download" or sid == "recon.learned"):
            out += [e for e, _p in _lock.data_files(sid, lk)[1]]
    except _lock.LockError:
        pass
    return out


def wipe(cfg: dict | None) -> None:
    from . import apps
    shutil.rmtree(apps.root(cfg) / ".downloads", ignore_errors=True)
