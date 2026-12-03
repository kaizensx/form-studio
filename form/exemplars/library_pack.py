"""Download, check, install and remove the study library pack (the redistributable form-library release).

The pack is published as a GitHub release of kaizensx/form-library: a few archives of at most 2 GB, manifest.json
(version, archives, every file with its source, licence, attribution and SHA-256, row counts) and SHA256SUMS.

    install(dest, io)   SHA256SUMS, then manifest.json (checked against SHA256SUMS), then each archive into a download
                        folder beside dest, resumed with an HTTP Range request when a part is already there. Every
                        archive's SHA-256 is checked against the manifest and SHA256SUMS before anything is unpacked: a
                        mismatch deletes that partial file and stops with the error, and nothing is unpacked. Only then
                        are the archives read, member by member: a member must be a plain file the manifest lists
                        (no links, no absolute paths, no ".."), and every unpacked file's SHA-256 must match. The
                        checked tree is moved into dest last, so a half-finished install never looks installed.
    remove(dest)        deletes a folder only when Form Studio installed it (its marker file is there)
    latest()            the newest release's version (GitHub API, cached for a day; never raises)
    study_script(dest)  the release's fetch_study.py, SHA-256 checked: the installed pack's own copy, else one taken
                        out of the release's checked core archive into the download folder (a library built on this
                        computer has none, and its folder is never written to)

A folder that holds a library Form Studio did not install (a hand-built one, say) is never written over or removed.
Nothing in the pack is run: the index is read by form/exemplars/library.py as data.
"""
from __future__ import annotations

import hashlib
import io as _io
import json
import os
import shutil
import tarfile
import threading
import time
import urllib.request
from pathlib import Path, PurePosixPath

REPO = "kaizensx/form-library"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
MARK = ".form-studio-install.json"          # written by install(); remove() and updates need it
STUDY_SCRIPT = "fetch_study.py"             # in the core archive; fetches the study-only sets from their publishers
LICENCE_NOTE = ("Redistributable sources only (CC0-1.0, Apache-2.0, MIT, BSD, CC-BY-3.0/4.0, each with its "
                "attribution in NOTICE.md and manifest.json). Read as data, never run.")
STUDY_NOTE = ("Downloads the study-only and copyleft sets from their original publishers onto this computer "
              "(CAD-Recode CC-BY-NC-4.0, Fusion 360 Gallery non-commercial research licence, Text2CAD-derived "
              "CC-BY-NC-SA-4.0, DeepCAD and GenCAD with no licence stated, GPL and LGPL libraries, and GitHub "
              "repositories under their own terms). For your own study only: their code is never copied into a "
              "design. About 4 GB to download; the index is rebuilt here.")
CHUNK = 1 << 20
# Windows refuses these in a file or folder name, a name ending in a dot or a space, and these device names (with or
# without an extension). The study library once shipped "Wheel-RC-1:8-17mm-hex" and failed with WinError 267.
WIN_BAD = '<>:"|?*'
WIN_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
CACHE_S = 24 * 3600


class PackError(RuntimeError):
    pass


def asset_url(tag: str, name: str) -> str:
    return f"https://github.com/{REPO}/releases/download/{tag}/{name}"


def _http(url: str, start: int = 0):
    headers = {"User-Agent": "form-studio"}
    if start:
        headers["Range"] = f"bytes={start}-"
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60)  # noqa: S310 (fixed host)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(CHUNK), b""):
            h.update(b)
    return h.hexdigest()


def _sums(text: str) -> dict[str, str]:
    out = {}
    for ln in text.splitlines():
        parts = ln.split()
        if len(parts) == 2 and len(parts[0]) == 64:
            out[parts[1].lstrip("*")] = parts[0].lower()
    return out


def _say(io, s: str) -> None:
    if io is not None and hasattr(io, "say"):
        io.say(s)


def _cancelled(io) -> bool:
    return bool(io is not None and hasattr(io, "cancelled") and io.cancelled())


def _progress(io, done: int, total: int) -> None:
    if io is not None and hasattr(io, "progress"):
        io.progress(done, total)


# ---- state ----------------------------------------------------------------------------------------------------------

def manifest(folder: Path) -> dict:
    try:
        m = json.loads((Path(folder) / "manifest.json").read_text(encoding="utf-8"))
        return m if isinstance(m, dict) else {}
    except (OSError, ValueError):
        return {}


def ours(folder: Path) -> bool:
    """Did Form Studio install this folder (and so may update or remove it)?"""
    return (Path(folder) / MARK).is_file()


def status(folder: Path) -> dict:
    m = manifest(folder)
    rows = (m.get("rows") or {}).get("total")
    study = (Path(folder) / "study.json").is_file()
    return {"folder": str(folder), "version": str(m.get("version") or ""), "rows": rows, "ours": ours(folder),
            "study": study, "curated": (m.get("rows") or {}).get("curated")}


def _vkey(v: str) -> tuple:
    out = []
    for p in str(v).lstrip("v").split("."):
        out.append(int(p) if p.isdigit() else 0)
    return tuple(out)


def newer(a: str, b: str) -> bool:
    """Is version a newer than b?"""
    return bool(a) and _vkey(a) > _vkey(b or "0")


_LATEST: dict = {}
_LATEST_LOCK = threading.Lock()


def _cache_file() -> Path | None:
    try:
        from .. import config
        return Path(config.load()["data"]["dir"]).expanduser() / ".cache" / "library-latest.json"
    except Exception:                                   # noqa: BLE001
        return None


def latest(timeout: float = 4.0, opener=None, refresh: bool = False) -> dict:
    """{"version", "tag", "checked"} of the newest release, from a day-old cache when there is one. Never raises:
    {"version": ""} when it cannot tell (offline, rate-limited)."""
    with _LATEST_LOCK:
        if _LATEST and not refresh and time.time() - _LATEST.get("checked", 0) < CACHE_S:
            return dict(_LATEST)
        cf = _cache_file()
        if cf and cf.is_file() and not refresh:
            try:
                c = json.loads(cf.read_text(encoding="utf-8"))
                if time.time() - c.get("checked", 0) < CACHE_S:
                    _LATEST.update(c)
                    return dict(c)
            except (OSError, ValueError):
                pass
    if os.environ.get("FORM_INSTALL_MOCK_DOWNLOADS") or os.environ.get("FORM_OFFLINE"):
        return {"version": "", "tag": "", "checked": 0}
    try:
        r = (opener or (lambda u: urllib.request.urlopen(  # noqa: S310 (fixed host)
            urllib.request.Request(u, headers={"User-Agent": "form-studio", "Accept": "application/vnd.github+json"}),
            timeout=timeout)))(API_LATEST)
        tag = str(json.loads(r.read().decode("utf-8")).get("tag_name") or "")
        got = {"version": tag.lstrip("v"), "tag": tag, "checked": time.time()}
    except Exception:                                   # noqa: BLE001
        return {"version": "", "tag": "", "checked": 0}
    with _LATEST_LOCK:
        _LATEST.clear()
        _LATEST.update(got)
        cf = _cache_file()
        if cf:
            try:
                cf.parent.mkdir(parents=True, exist_ok=True)
                cf.write_text(json.dumps(got), encoding="utf-8")
            except OSError:
                pass
    return got


def cached_latest() -> dict:
    """What latest() knows without the network; starts a refresh in the background when it is stale."""
    got = {}
    with _LATEST_LOCK:
        if _LATEST:
            got = dict(_LATEST)
    if not got:
        cf = _cache_file()
        try:
            got = json.loads(cf.read_text(encoding="utf-8")) if cf and cf.is_file() else {}
        except (OSError, ValueError):
            got = {}
    if time.time() - got.get("checked", 0) >= CACHE_S and not os.environ.get("FORM_INSTALL_MOCK_DOWNLOADS"):
        threading.Thread(target=latest, kwargs={"refresh": True}, daemon=True).start()
    return got or {"version": "", "tag": "", "checked": 0}


# ---- install --------------------------------------------------------------------------------------------------------

def _download_dir(dest: Path) -> Path:
    return dest.parent / f".{dest.name}.download"


def _fetch_small(url: str, opener) -> bytes:
    with opener(url, 0) as r:
        return r.read()


def _fetch(url: str, part: Path, size: int, opener, io, done_before: int, total: int) -> None:
    """Download url into part, resuming from what part already holds."""
    have = part.stat().st_size if part.exists() else 0
    if have > size:
        part.unlink()
        have = 0
    if have == size:
        return
    with opener(url, have) as r:
        status = getattr(r, "status", 200)
        if have and status != 206:                      # the server ignored the range: start again
            have = 0
        with open(part, "ab" if have else "wb") as f:
            while True:
                if _cancelled(io):
                    raise PackError("Cancelled. The part downloaded so far is kept; Install resumes it.")
                b = r.read(CHUNK)
                if not b:
                    break
                f.write(b)
                have += len(b)
                if have > size:
                    break
                _progress(io, done_before + have, total)


def _safe_name(name: str) -> str | None:
    p = PurePosixPath(name)
    if p.is_absolute() or not p.parts or any(x in ("..", "") for x in p.parts) or "\\" in name or ":" in p.parts[0]:
        return None
    return str(p)


def win_safe(part: str) -> str:
    """One path part as Windows accepts it: each of <>:"|?* becomes "-", trailing dots and spaces go, and a reserved
    device name (CON, NUL, COM1, LPT9, also as CON.txt) gets a "_" in front. The pack builder (form-library
    scripts/build_pack.py win_safe) uses the same rule, so a name it already made safe comes back unchanged."""
    out = "".join("-" if c in WIN_BAD else c for c in part).rstrip(". ")
    if out.split(".")[0].rstrip(" ").upper() in WIN_RESERVED:
        out = "_" + out
    return out or "_"


def _on_windows() -> bool:
    return os.name == "nt"


def local(rel: str, windows: bool | None = None) -> str:
    """Where a pack path (as the manifest and the index name it, POSIX) is on this computer's disk. On Windows every
    part is made safe (win_safe); elsewhere it is the pack's own name. The manifest and the index keep the pack's
    names; only the file on disk is renamed."""
    if not (_on_windows() if windows is None else windows):
        return rel
    return "/".join(win_safe(x) for x in rel.split("/"))


def _unpack(archive: Path, staging: Path, wanted: dict[str, dict]) -> int:
    """Write the archive's plain files that the manifest lists into staging. Anything else stops the install."""
    n = 0
    with tarfile.open(archive, "r:*") as tf:
        for m in tf:
            if m.isdir():
                continue
            name = _safe_name(m.name)
            if not m.isfile() or name is None or name not in wanted:
                raise PackError(f"{archive.name} holds {m.name!r}, which the manifest does not list. Nothing was "
                                "installed.")
            out = staging / local(name)
            out.parent.mkdir(parents=True, exist_ok=True)
            src = tf.extractfile(m)
            h = hashlib.sha256()
            with open(out, "wb") as f:
                for b in iter(lambda: src.read(CHUNK), b""):
                    h.update(b)
                    f.write(b)
            if h.hexdigest() != wanted[name]["sha256"]:
                raise PackError(f"{name} in {archive.name} does not match its SHA-256 in the manifest. Nothing was "
                                "installed.")
            n += 1
    return n


def install(dest: Path, io=None, tag: str | None = None, opener=None) -> str:
    """Download, check and install the pack into dest. Returns what it did. Raises PackError."""
    dest = Path(dest).expanduser()
    opener = opener or _http
    if dest.exists() and any(dest.iterdir()) and not ours(dest):
        raise PackError(f"{dest} already holds files Form Studio did not install. Choose another library folder "
                        "(FORM_LIBRARY, or [exemplars] library in studio.toml) or move that folder away.")
    if not tag:
        got = latest(refresh=True)
        tag = got.get("tag") or ""
        if not tag:
            raise PackError("Could not reach GitHub to find the newest study library. Check the connection and try "
                            "again.")
    _say(io, f"Study library {tag} from github.com/{REPO}")
    sums = _sums(_fetch_small(asset_url(tag, "SHA256SUMS"), opener).decode("utf-8", "replace"))
    raw = _fetch_small(asset_url(tag, "manifest.json"), opener)
    if hashlib.sha256(raw).hexdigest() != sums.get("manifest.json"):
        raise PackError("manifest.json does not match SHA256SUMS. Nothing was downloaded or installed.")
    man = json.loads(raw.decode("utf-8"))
    archives = man.get("archives") or []
    wanted = {f["path"]: f for f in man.get("files") or []}
    for a in archives:
        if _safe_name(a["name"]) != a["name"] or "/" in a["name"] or sums.get(a["name"]) != a["sha256"]:
            raise PackError(f"{a['name']}: the manifest and SHA256SUMS disagree. Nothing was installed.")
    if any(_safe_name(p) != p for p in wanted):
        raise PackError("The manifest lists a path outside the library folder. Nothing was installed.")
    total = sum(int(a["size"]) for a in archives)
    _say(io, f"{len(archives)} archives, {total / 1e9:.2f} GB, {len(wanted)} files, "
             f"{(man.get('rows') or {}).get('total', 0):,} rows")
    dl = _download_dir(dest)
    dl.mkdir(parents=True, exist_ok=True)
    done = 0
    # 1. every archive downloaded and checked; nothing is unpacked before all of them pass
    for a in archives:
        part, ok = dl / (a["name"] + ".part"), dl / a["name"]
        if ok.exists() and (ok.stat().st_size != int(a["size"]) or sha256_file(ok) != a["sha256"]):
            ok.unlink()
        if not ok.exists():
            _say(io, f"Downloading {a['name']} ({int(a['size']) / 1e6:.0f} MB)")
            _fetch(asset_url(tag, a["name"]), part, int(a["size"]), opener, io, done, total)
            got = sha256_file(part) if part.exists() else ""
            if part.exists() and part.stat().st_size == int(a["size"]) and got == a["sha256"]:
                part.replace(ok)
            else:
                part.unlink(missing_ok=True)
                raise PackError(f"{a['name']} failed its SHA-256 check (expected {a['sha256'][:12]}…, got "
                                f"{(got or 'nothing')[:12]}…). The partial file was deleted and nothing was unpacked. "
                                "Install again to download it afresh.")
        done += int(a["size"])
        _progress(io, done, total)
        _say(io, f"{a['name']}: SHA-256 checked")
    # 2. unpack into a staging folder, file by file against the manifest
    staging = dest.parent / f".{dest.name}.staging-{os.getpid()}"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    try:
        n = 0
        for a in archives:
            if _cancelled(io):
                raise PackError("Cancelled before the library was installed. The checked archives are kept.")
            _say(io, f"Unpacking {a['name']}")
            n += _unpack(dl / a["name"], staging, wanted)
        missing = [p for p in wanted if not (staging / local(p)).is_file()]
        if missing:
            raise PackError(f"{len(missing)} files of the manifest are not in the archives (first: {missing[0]}). "
                            "Nothing was installed.")
        (staging / "manifest.json").write_bytes(raw)
        (staging / "SHA256SUMS").write_text("".join(f"{v}  {k}\n" for k, v in sums.items()), encoding="utf-8")
        (staging / MARK).write_text(json.dumps({"version": man.get("version"), "tag": tag, "repo": REPO,
                                                "installed": time.strftime("%Y-%m-%dT%H:%M:%S")}), encoding="utf-8")
        # 3. into place: a fresh folder by rename; an update file by file, keeping the study sets fetched here
        old = manifest(dest) if dest.exists() else {}
        if not dest.exists() or not any(dest.iterdir()):
            if dest.exists():
                dest.rmdir()
            dest.parent.mkdir(parents=True, exist_ok=True)
            staging.rename(dest)
        else:
            for f in sorted(p for p in staging.rglob("*") if p.is_file()):
                t = dest / f.relative_to(staging)
                t.parent.mkdir(parents=True, exist_ok=True)
                os.replace(f, t)
            gone = {x["path"] for x in old.get("files") or []} - set(wanted)
            keep = {local(p) for p in wanted}             # two pack names can share one safe name on Windows
            for p in gone:
                if local(p) not in keep:
                    (dest / local(p)).unlink(missing_ok=True)
            if (dest / "study.json").is_file():          # the new index has no study rows: fetch them again
                os.replace(dest / "study.json", dest / "study.json.before-update")
            shutil.rmtree(staging, ignore_errors=True)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    shutil.rmtree(dl, ignore_errors=True)
    try:
        from . import library
        library.reset()
    except Exception:                                   # noqa: BLE001
        pass
    home = str(Path.home())
    where = str(dest).replace(home, "~", 1) if len(home) > 1 else str(dest)
    return (f"Installed the study library {man.get('version')} in {where}: "
            f"{(man.get('rows') or {}).get('total', 0):,} rows, {n} files, every SHA-256 checked")


def _entry(man: dict, path: str) -> dict | None:
    return next((f for f in man.get("files") or [] if isinstance(f, dict) and f.get("path") == path), None)


def study_script(dest: Path, io=None, tag: str | None = None, opener=None, _fresh: bool = False) -> Path:
    """The release's fetch script for the study-only sets, its SHA-256 checked against a manifest. A pack Form Studio
    installed carries it (dest/fetch_study.py, checked against dest's manifest). Any other library, one built on this
    computer say, has none: the script is then taken from the release, as install() takes files: SHA256SUMS, the
    manifest checked against it, the core archive downloaded and checked against both before it is opened, and the
    script checked against the manifest. It is kept in the download folder beside dest, never inside a folder Form
    Studio did not install. When a newer release is out, its script is taken (checked the same way) instead of the
    installed pack's own: a fix to the fetch (a source that moved or is gone) reaches a library without downloading the
    whole pack again; when that release cannot be read, the pack's own copy is used. Raises PackError."""
    dest = Path(dest).expanduser()
    if ours(dest) and not _fresh:                       # _fresh: the newer release's script was asked for
        man_own = manifest(dest)
        own, e = dest / STUDY_SCRIPT, _entry(man_own, STUDY_SCRIPT)
        if e and own.is_file() and sha256_file(own) == e.get("sha256"):
            if tag:
                return own
            new = latest(refresh=True)
            if not newer(new.get("version", ""), str(man_own.get("version") or "")) or not new.get("tag"):
                return own
            try:
                return study_script(dest, io, tag=new["tag"], opener=opener, _fresh=True)
            except (PackError, OSError, ValueError) as err:
                _say(io, f"The fetch script of the study library {new['tag']} could not be read ({err}); "
                         f"using the one installed with {man_own.get('version')}")
                return own
    opener = opener or _http
    if not tag and ours(dest):
        try:
            tag = str(json.loads((dest / MARK).read_text(encoding="utf-8")).get("tag") or "")
        except (OSError, ValueError):
            tag = ""
    if not tag:
        tag = latest(refresh=True).get("tag") or ""
        if not tag:
            raise PackError("Could not reach GitHub to get the study library's fetch script. Check the connection "
                            "and try again.")
    sums = _sums(_fetch_small(asset_url(tag, "SHA256SUMS"), opener).decode("utf-8", "replace"))
    raw = _fetch_small(asset_url(tag, "manifest.json"), opener)
    if hashlib.sha256(raw).hexdigest() != sums.get("manifest.json"):
        raise PackError("manifest.json does not match SHA256SUMS. The fetch script was not downloaded.")
    man = json.loads(raw.decode("utf-8"))
    e = _entry(man, STUDY_SCRIPT)
    a = next((x for x in man.get("archives") or [] if e and x.get("name") == e.get("archive")), None)
    if not e or not a:
        raise PackError(f"The study library release {tag} has no fetch script for the study sets.")
    if _safe_name(a["name"]) != a["name"] or "/" in a["name"] or sums.get(a["name"]) != a["sha256"]:
        raise PackError(f"{a['name']}: the manifest and SHA256SUMS disagree. The fetch script was not downloaded.")
    dl = _download_dir(dest)
    out = dl / STUDY_SCRIPT
    if out.is_file() and sha256_file(out) == e["sha256"]:
        _say(io, f"{STUDY_SCRIPT} of the study library {tag}: SHA-256 checked")
        return out
    out.unlink(missing_ok=True)
    dl.mkdir(parents=True, exist_ok=True)
    size = int(a["size"])
    part, ok = dl / (a["name"] + ".part"), dl / a["name"]
    if ok.exists() and (ok.stat().st_size != size or sha256_file(ok) != a["sha256"]):
        ok.unlink()
    if not ok.exists():
        _say(io, f"This library has no {STUDY_SCRIPT}: it comes in the study library {tag}'s {a['name']} "
                 f"({size / 1e6:.0f} MB), downloaded and SHA-256 checked before it is opened")
        _fetch(asset_url(tag, a["name"]), part, size, opener, io, 0, size)
        got = sha256_file(part) if part.exists() else ""
        if part.exists() and part.stat().st_size == size and got == a["sha256"]:
            part.replace(ok)
        else:
            part.unlink(missing_ok=True)
            raise PackError(f"{a['name']} failed its SHA-256 check (expected {a['sha256'][:12]}…, got "
                            f"{(got or 'nothing')[:12]}…). The partial file was deleted and nothing was run.")
    _progress(io, size, size)
    _say(io, f"{a['name']}: SHA-256 checked")
    try:
        body = None
        with tarfile.open(ok, "r:*") as tf:
            for m in tf:
                if m.isfile() and _safe_name(m.name) == STUDY_SCRIPT:
                    body = tf.extractfile(m).read()
                    break
        if body is None or hashlib.sha256(body).hexdigest() != e["sha256"]:
            raise PackError(f"{STUDY_SCRIPT} in {a['name']} is missing or does not match its SHA-256 in the "
                            "manifest. Nothing was run.")
        tmp = dl / (STUDY_SCRIPT + ".part")
        tmp.write_bytes(body)
        tmp.replace(out)
    finally:
        ok.unlink(missing_ok=True)                         # only the script is kept, not the archive
    _say(io, f"{STUDY_SCRIPT}: SHA-256 checked against the manifest")
    return out


def remove(dest: Path) -> int:
    """Delete a library folder Form Studio installed, and its download folder. Returns bytes freed."""
    dest = Path(dest).expanduser()
    if not ours(dest):
        raise PackError(f"{dest} was not installed by Form Studio, so it is left as it is.")
    freed = sum(f.stat().st_size for f in dest.rglob("*") if f.is_file() and not f.is_symlink())
    shutil.rmtree(dest)
    shutil.rmtree(_download_dir(dest), ignore_errors=True)
    try:
        from . import library
        library.reset()
    except Exception:                                   # noqa: BLE001
        pass
    return freed


# ---- a stand-in release for tests and screenshots (FORM_INSTALL_MOCK_DOWNLOADS) --------------------------------------

# the stand-in fetch script: fetches nothing, marks the library as having its (empty) study sets
_STAND_IN_STUDY = b"""import argparse, json, pathlib
ap = argparse.ArgumentParser()
ap.add_argument("--library")
ap.add_argument("--accept-licence", action="store_true")
a = ap.parse_args()
print("Stand-in fetch script: nothing is downloaded.")
(pathlib.Path(a.library) / "study.json").write_text(json.dumps({"sets": [], "stand_in": True}))
"""


def mock_release(version: str = "1.0.0", corrupt: str = "", extra: dict[str, bytes] | None = None) -> dict[str, bytes]:
    """A tiny but real pack: an index with two rows, its arrays and a curated file, in one archive, with its manifest
    and SHA256SUMS. corrupt names an asset whose bytes are changed after the sums are written (tests). extra: more
    files {pack path: bytes} in the archive and the manifest (tests)."""
    import sqlite3
    import tempfile

    import numpy as np
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        con = sqlite3.connect(t / "index.sqlite")
        con.execute("create table m (i integer primary key, id text, source text, licence text, status text, format text, "
                    "kind text, name text, path text, cat text, family text, complexity int, prior real, bbox text, "
                    "feats text, extra text, code text)")
        con.execute("create virtual table fts using fts5(text, content='', tokenize='porter')")
        rows = [(0, "standin:box.py", "standin", "MIT", "ship", "cadquery", "part", "stand-in box", "raw/ship/standin/box.py",
                 "enclosure/box", None, 1, 1.0, "null", json.dumps({"shell": 1}), "{}", None),
                (1, "standin:gear.py", "standin", "Apache-2.0", "ship", "cadquery", "part", "stand-in gear",
                 "raw/ship/standin/gear.py", "gear", None, 1, 1.0, "null", json.dumps({"gear": 1}), "{}", None)]
        con.executemany("insert into m values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        con.executemany("insert into fts(rowid, text) values (?,?)", [(0, "stand in box enclosure"), (1, "stand in gear")])
        con.commit()
        con.close()
        cols = ["extrude", "revolve", "loft", "sweep", "fillet", "chamfer", "shell", "hole", "pattern", "mirror",
                "boolean", "hull", "spline", "helix", "thread", "gear", "joint", "sketch", "text", "bbox_mid", "bbox_min",
                "assembly", "complexity"]
        e = np.eye(2, 256, dtype=np.float16)
        np.save(t / "emb.f16.npy", e)
        np.save(t / "sig.f32.npy", np.zeros((2, len(cols)), np.float32))
        (t / "sig_cols.json").write_text(json.dumps(cols), encoding="utf-8")
        files = {"index.sqlite": (t / "index.sqlite").read_bytes(), "emb.f16.npy": (t / "emb.f16.npy").read_bytes(),
                 "sig.f32.npy": (t / "sig.f32.npy").read_bytes(), "sig_cols.json": (t / "sig_cols.json").read_bytes(),
                 "raw/ship/standin/box.py": b"import cadquery as cq\nresult = cq.Workplane().box(10, 10, 10).shell(-1)\n",
                 "raw/ship/standin/gear.py": b"import cadquery as cq\nresult = cq.Workplane().circle(10).extrude(4)\n",
                 "NOTICE.md": b"# NOTICE\n\nStand-in pack for tests.\n",
                 STUDY_SCRIPT: _STAND_IN_STUDY, **(extra or {})}
    buf = _io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for k, v in files.items():
            info = tarfile.TarInfo(k)
            info.size = len(v)
            tf.addfile(info, _io.BytesIO(v))
    arc = buf.getvalue()
    name = f"form-library-{version}-core.tar.gz"
    man = {"name": "form-library", "version": version, "schema": 1,
           "archives": [{"name": name, "part": "core", "size": len(arc), "sha256": hashlib.sha256(arc).hexdigest(),
                         "files": len(files)}],
           "rows": {"total": 2, "by_source": {"standin": 2}, "by_licence": {"MIT": 1, "Apache-2.0": 1}, "curated": 0},
           "files": [{"path": k, "source": "standin", "licence": "MIT", "attribution": "stand-in", "size": len(v),
                      "sha256": hashlib.sha256(v).hexdigest(), "archive": name} for k, v in files.items()]}
    mraw = json.dumps(man).encode()
    sums = f"{hashlib.sha256(arc).hexdigest()}  {name}\n{hashlib.sha256(mraw).hexdigest()}  manifest.json\n".encode()
    assets = {name: arc, "manifest.json": mraw, "SHA256SUMS": sums}
    if corrupt:
        b = bytearray(assets[corrupt])
        b[len(b) // 2] ^= 0xFF
        assets[corrupt] = bytes(b)
    return assets


class _Resp(_io.BytesIO):
    def __init__(self, data: bytes, status: int = 200):
        super().__init__(data)
        self.status = status


def mock_opener(assets: dict[str, bytes], calls: list | None = None):
    """An opener over mock_release() assets that honours Range like GitHub's CDN."""
    def op(url: str, start: int = 0):
        name = url.rsplit("/", 1)[-1]
        if calls is not None:
            calls.append((name, start))
        if name not in assets:
            raise OSError(f"404 {name}")
        b = assets[name]
        return _Resp(b[start:], 206 if start else 200)
    return op
