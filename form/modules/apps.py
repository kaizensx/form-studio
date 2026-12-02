"""Programs Form Studio drives (slicers, Blender, FreeCAD, OpenSCAD, KiCad, Freerouting), installed from the module
mirror into Form Studio's own folder, at the version Form Studio was tested with.

    <data folder>/.modules/
        apps/<id>/<version>/          the unpacked program; form-app.json is written last (without it, never used)
        apps/runtime.java/<version>/  the Java runtime Freerouting runs on
        apps/helper.7zip/<version>/   Windows only: the tool that unpacks a .7z archive or an installer
        .cache/<tag>/                 files fetched for an install in progress (deleted afterwards)

Every file comes from the lock (form/modules/lock.json) and the mirror (form/modules/mirror.py), its size and SHA-256
checked before it is unpacked. A program is unpacked into a temporary folder beside its final place and moved there
only when its executable is found, so a failed or cancelled install leaves what was there before. Nothing is written
outside that folder: not /Applications, Program Files, /usr, the registry or a Start menu, and a copy the person
installed themselves is never touched or replaced.

Which copy runs: the adapters ask `pinned(id, cfg)` first. It is the copy installed here, unless the person turned on
"use my own copy" for that program (studio.toml [own] <key> = true, Settings › Modules), when the adapters look for
their own installation as before. `own_copy(id, cfg)` finds that installation without the pinned one, for the row
that offers the switch. With no pinned copy installed the adapters also look for the person's own, as before.

    install(id, cfg, io)      what Settings › Modules › Install runs (io: say, run, cancelled, progress)
    remove(id, cfg)           deletes apps/<id> (and a runtime or helper nothing installed needs any more)
    state(id, cfg)            ready | update (another version is installed here) | missing
"""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path, PurePosixPath

from . import lock as _lock
from . import mirror as _mirror

MARKER = "form-app.json"
TIMEOUT_S = 3600
NAMES = {"runtime.java": "the Java runtime", "helper.7zip": "the unpacking tool"}
_local = threading.local()


class AppError(RuntimeError):
    pass


# ---- where things are ---------------------------------------------------------------------------------------------

def root(cfg: dict | None = None) -> Path:
    """$FORM_MODULES_DIR, else <data folder>/.modules."""
    if os.environ.get("FORM_MODULES_DIR"):
        return Path(os.environ["FORM_MODULES_DIR"]).expanduser()
    if cfg is None or not (cfg.get("data") or {}).get("dir"):
        try:
            from .. import config
            cfg = config.load()
        except Exception:                               # noqa: BLE001
            cfg = {"data": {"dir": os.environ.get("FORM_DATA") or "~/FORM"}}
    return Path(cfg["data"]["dir"]).expanduser() / ".modules"


def app_dir(aid: str, cfg: dict | None = None) -> Path:
    return root(cfg) / "apps" / aid


def _safe_version(v: str) -> str:
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in v) or "0"


def version_dir(aid: str, version: str, cfg: dict | None = None) -> Path:
    return app_dir(aid, cfg) / _safe_version(version)


def short(aid: str) -> str:
    """The key of an app in studio.toml's [use] and [own]: slicer.orca -> orca, blender -> blender."""
    return aid.split(".", 1)[1] if aid.startswith("slicer.") else aid


def label(aid: str) -> str:
    if aid in NAMES:
        return NAMES[aid]
    a = _lock_app(aid)
    return a.get("name", aid) if a else aid


def _lock_app(aid: str) -> dict | None:
    try:
        return _lock.app(aid)
    except _lock.LockError:
        return None


def _read_marker(d: Path) -> dict | None:
    try:
        m = json.loads((d / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    exe = d / m.get("exe", "")
    return m if m.get("exe") and exe.exists() else None


def installed(aid: str, cfg: dict | None = None) -> dict | None:
    """The marker of the pinned version installed here ({"version", "exe": absolute path, ...}), or None."""
    v = _lock.app_version(aid) if _lock_app(aid) else ""
    if not v:
        return None
    d = version_dir(aid, v, cfg)
    m = _read_marker(d)
    if m is None or m.get("version") != v:
        return None
    return {**m, "exe": str(d / m["exe"]), "folder": str(d)}


def installed_other(aid: str, cfg: dict | None = None) -> dict | None:
    """A complete install of another version than the lock pins (an older Form Studio put it there)."""
    want = _lock.app_version(aid) if _lock_app(aid) else ""
    base = app_dir(aid, cfg)
    if not base.is_dir():
        return None
    for d in sorted(base.iterdir(), reverse=True):
        if d.is_dir() and not d.name.startswith(".") and d.name != _safe_version(want):
            m = _read_marker(d)
            if m is not None:
                return {**m, "exe": str(d / m["exe"]), "folder": str(d)}
    return None


def state(aid: str, cfg: dict | None = None) -> str:
    if installed(aid, cfg):
        return "ready"
    return "update" if installed_other(aid, cfg) else "missing"


def own_on(aid: str, cfg: dict | None = None) -> bool:
    """Has the person chosen their own copy over the pinned one ([own] <key> = true)?"""
    if cfg is None:
        try:
            from .. import config
            cfg = config.load()
        except Exception:                               # noqa: BLE001
            return False
    return bool((cfg.get("own") or {}).get(short(aid), False))


def pinned(aid: str, cfg: dict | None = None) -> str | None:
    """The executable of the pinned copy the adapters should run, or None (not installed here, the person chose their
    own copy, or own_copy() is asking)."""
    if getattr(_local, "skip", False) or own_on(aid, cfg):
        return None
    m = installed(aid, cfg)
    return m["exe"] if m else None


@contextlib.contextmanager
def without_pinned():
    """While inside, pinned() answers None: the adapters' finders then find the person's own installation."""
    old = getattr(_local, "skip", False)
    _local.skip = True
    try:
        yield
    finally:
        _local.skip = old


def own_copy(aid: str, cfg: dict | None = None, find=None) -> str | None:
    """Where the person's own installation is (never the pinned copy), or None. `find(cfg)` is the adapter's finder."""
    if find is None:
        return None
    with without_pinned():
        try:
            p = find(cfg)
        except Exception:                               # noqa: BLE001
            return None
    if not p:
        return None
    try:                                                # a path inside our own folder is not the person's copy
        if root(cfg).resolve() in Path(p).resolve().parents:
            return None
    except OSError:
        pass
    return p


def finder(aid: str):
    """The adapter's own finder for a program: (cfg) -> path or None. Imported only when asked."""
    if aid.startswith("slicer."):
        def f(cfg):
            from .. import slicer
            return slicer.adapter(aid.split(".", 1)[1]).find_app(cfg or {})
        return f
    if aid == "openscad":
        from ..cad_bridges import find_openscad
        return find_openscad
    if aid == "freecad":
        from ..cad_bridges import find_freecad
        return find_freecad
    if aid == "blender":
        def f(cfg):
            from ..adapters import blender
            return blender.probe(cfg).get("app") or None
        return f
    if aid == "kicad":
        from ..board import kicad_cli
        return kicad_cli.find
    if aid == "freerouting":
        from ..board import specctra
        return specctra.find
    return None


def own_version(aid: str, path: str) -> str:
    """The version a program at `path` reports ("" when it does not say)."""
    try:
        if aid.startswith("slicer."):
            from .. import slicer
            return slicer.version(path, aid.split(".", 1)[1]) or ""
        if aid in ("openscad", "freecad"):
            from .. import cad_bridges
            return cad_bridges.version(path) or ""
        if aid == "blender":
            from ..adapters import blender
            return blender.version(path) or ""
        if aid == "kicad":
            from ..board import kicad_cli
            v = kicad_cli.version(path)
            return "" if v == "unknown version" else v
    except Exception:                                   # noqa: BLE001
        return ""
    return ""


def java(cfg: dict | None = None) -> str | None:
    """The pinned Java runtime, when it is installed here."""
    m = installed("runtime.java", cfg)
    return m["exe"] if m else None


# ---- install ------------------------------------------------------------------------------------------------------

def _io_run(io, argv: list, cwd: Path | None = None, timeout: float = TIMEOUT_S, stdin: str | None = None) -> str:
    """Run one unpacking step. Through the install job when it can run it (streamed, cancellable), else directly."""
    if stdin is None and cwd is None and io is not None and hasattr(io, "run"):
        io.run([str(a) for a in argv], timeout=timeout)
        return ""
    try:
        r = subprocess.run([str(a) for a in argv], cwd=str(cwd) if cwd else None, input=stdin, capture_output=True,
                           text=True, timeout=timeout, encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError) as e:
        raise AppError(f"{Path(str(argv[0])).name} could not run: {e}") from None
    if r.returncode:
        raise AppError(f"{Path(str(argv[0])).name} failed ({r.returncode}): {(r.stdout + r.stderr).strip()[-600:]}")
    return r.stdout


def _inside(base: Path, name: str) -> Path:
    p = PurePosixPath(name.replace("\\", "/"))
    if p.is_absolute() or ".." in p.parts or not p.parts:
        raise AppError(f"The archive names {name!r}, which would land outside Form Studio's folder; refused.")
    return base.joinpath(*p.parts)


def unzip(src: Path, dest: Path) -> None:
    """Every member inside dest (a path that would leave it is refused), keeping Unix permission bits."""
    with zipfile.ZipFile(src) as z:
        for info in z.infolist():
            out = _inside(dest, info.filename)
            mode = (info.external_attr >> 16) & 0o7777
            if stat.S_ISLNK(info.external_attr >> 16):
                raise AppError(f"{src.name} holds a symbolic link ({info.filename}); refused.")
            if info.is_dir():
                out.mkdir(parents=True, exist_ok=True)
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as r, open(out, "wb") as w:
                shutil.copyfileobj(r, w, 1 << 20)
            if mode and os.name != "nt":
                out.chmod(mode | stat.S_IRUSR | stat.S_IWUSR)


def untar(src: Path, dest: Path) -> None:
    import tarfile
    with tarfile.open(src, "r:*") as t:
        t.extractall(dest, filter="data")              # nothing outside dest, no device files, no absolute links


def _dmg(src: Path, dest: Path, keep: list[str], io) -> None:
    if sys.platform != "darwin":
        raise AppError("A macOS disk image can only be unpacked on macOS.")
    mnt = Path(tempfile.mkdtemp(prefix="form-dmg-"))
    try:
        # read-only, not shown in Finder, nothing opened; "Y" answers a licence prompt some images carry
        _io_run(io, ["hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-noverify", "-mountpoint",
                     str(mnt), str(src)], stdin="Y\n", timeout=900)
        try:
            top = [p for p in mnt.iterdir() if not p.name.startswith(".") and not p.is_symlink()]
            items = keep or sorted(p.name for p in top if p.name.endswith(".app")) or sorted(p.name for p in top)
            for k in items:
                s = _inside(mnt, k)
                if not s.exists():
                    raise AppError(f"{src.name} has no {k}.")
                d = _inside(dest, k)
                d.parent.mkdir(parents=True, exist_ok=True)
                if io is not None:
                    io.say(f"Copying {k} out of {src.name}")
                _io_run(io, ["ditto", str(s), str(d)], stdin="", timeout=TIMEOUT_S)    # keeps signatures and links
        finally:
            subprocess.run(["hdiutil", "detach", str(mnt), "-force"], capture_output=True, timeout=120)
    finally:
        try:
            mnt.rmdir()
        except OSError:
            pass


def _appimage(src: Path, dest: Path, io) -> None:
    """Unpacked with its own --appimage-extract (no FUSE needed); the program then starts from squashfs-root/AppRun."""
    if not sys.platform.startswith("linux"):
        raise AppError("An AppImage can only be unpacked on Linux.")
    tmp = dest / src.name
    shutil.copy2(src, tmp)
    tmp.chmod(0o755)
    try:
        _io_run(io, [str(tmp), "--appimage-extract"], cwd=dest, timeout=TIMEOUT_S)
    finally:
        tmp.unlink(missing_ok=True)
    if not (dest / "squashfs-root").is_dir():
        raise AppError(f"{src.name} did not unpack (no squashfs-root).")


def seven_zip(cfg: dict | None = None) -> str | None:
    m = installed("helper.7zip", cfg)
    return m["exe"] if m else None


def unpack(fmt: str, src: Path, dest: Path, pe: dict, cfg: dict | None, io, companions: list[Path] = ()) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    if fmt == "zip":
        unzip(src, dest)
    elif fmt == "tar":
        untar(src, dest)
    elif fmt == "dmg":
        _dmg(src, dest, list(pe.get("keep") or []), io)
    elif fmt == "appimage":
        _appimage(src, dest, io)
    elif fmt in ("jar", "file"):
        shutil.copy2(src, dest / src.name)
    elif fmt in ("7z", "nsis"):
        sz = seven_zip(cfg)
        if not sz:
            raise AppError("The unpacking tool is not installed, so this archive cannot be opened.")
        _io_run(io, [sz, "x", "-y", f"-o{dest}", str(src)], stdin="", timeout=TIMEOUT_S)
    elif fmt == "7zip":                                  # 7-Zip's own installer, opened with its small 7zr.exe
        zr = next((c for c in companions if c.name.lower().startswith("7zr")), None)
        if zr is None:
            raise AppError("The lock names no 7zr.exe to open 7-Zip with.")
        _io_run(io, [zr, "x", "-y", f"-o{dest}", str(src)], stdin="", timeout=600)
    else:
        raise AppError(f"Form Studio cannot unpack the format {fmt!r}.")


def find_exe(folder: Path, patterns: list[str], fmt: str = "") -> Path | None:
    """The first match of the lock's exe patterns (a path or a glob, relative to the unpacked folder).

    A single-file program (format "jar" or "file") is the one file that was kept, whatever it is called: upstream
    renames it with every release (freerouting-2.5.0.jar, then freerouting-2.6.0.jar), while the lock's pattern
    names the file of the version it pinned."""
    hit = _find_exe(folder, patterns)
    if hit is None and fmt in ("jar", "file") and folder.is_dir():
        files = sorted(p for p in folder.iterdir() if p.is_file() and not p.name.startswith("."))
        kept = [p for p in files if p.suffix.lower() == ".jar"] if fmt == "jar" else files
        if len(kept) == 1:
            hit = kept[0]
    return hit


def _find_exe(folder: Path, patterns: list[str]) -> Path | None:
    for pat in patterns:
        if any(ch in pat for ch in "*?["):
            hits = sorted(p for p in folder.glob(pat) if p.is_file())
            if hits:
                return hits[0]
        else:
            p = folder / pat
            if p.is_file():
                return p
    # some archives nest everything one level deeper than the pattern says: look one folder down too
    for pat in patterns:
        for sub in sorted(x for x in folder.iterdir() if x.is_dir()) if folder.is_dir() else []:
            hits = [p for p in sub.glob(pat) if p.is_file()] if any(ch in pat for ch in "*?[") else \
                ([sub / pat] if (sub / pat).is_file() else [])
            if hits:
                return sorted(hits)[0]
    return None


def _tilde(p) -> str:
    s, home = str(p), str(Path.home())
    return "~" + s[len(home):] if len(home) > 1 and s.startswith(home) else s


def commands(aid: str, cfg: dict | None = None, plat: str | None = None) -> list[str]:
    """What an install does on a platform (a lock key, default this machine's), shown before it runs."""
    try:
        lk = _lock.load()
        a, pe, fs = _lock.app_platform(aid, plat, lk)
    except _lock.LockError as e:
        return [str(e)]
    v = pe.get("version") or a["version"]
    mb = sum(f["size"] for f in fs) / 1e6
    out = [f"fetch {fs[0]['name']} ({mb:.0f} MB) from {_mirror.base_url(lk.get('tag', ''))}, checked against its "
           f"SHA-256 in the lock"]
    for need in a.get("needs", []):
        out.insert(0, f"first {label(need)} {_lock.app_version(need, plat, lk)} the same way")
    how = {"dmg": "copy the app out of the disk image (mounted read-only, then detached)",
           "zip": "unzip", "tar": "unpack the tarball", "appimage": "unpack the AppImage (--appimage-extract)",
           "jar": "keep the .jar", "7z": "unpack with the pinned 7-Zip", "nsis": "unpack the installer's files with "
           "the pinned 7-Zip (the installer itself is never run)", "7zip": "unpack with 7zr", "file": "keep it"}
    out.append(f"{how.get(pe['format'], pe['format'])} into {_tilde(version_dir(aid, v, cfg))}")
    out.append(f"nothing outside {_tilde(root(cfg))} is written; a copy you installed yourself stays as it is")
    return out


def _needed_by_format(pe: dict) -> list[str]:
    return ["helper.7zip"] if pe.get("format") in ("7z", "nsis") else []


def install(aid: str, cfg: dict | None, io) -> str:
    """Install the pinned copy of `aid` (and what it needs first). Raises AppError, leaving nothing new behind."""
    try:
        lk = _lock.load()
        a, pe, files = _lock.app_platform(aid, None, lk)
    except _lock.LockError as e:
        raise AppError(str(e)) from None
    for need in [*a.get("needs", []), *_needed_by_format(pe)]:
        if not installed(need, cfg):
            install(need, cfg, io)
    v = pe.get("version") or a["version"]
    tag = lk.get("tag", "")
    final = version_dir(aid, v, cfg)
    stamp = f"{os.getpid()}-{int(time.time())}"
    tmp = final.with_name(f".{final.name}.partial-{stamp}")
    cache = root(cfg) / ".cache" / (tag or "untagged")
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        if io is not None:
            io.say(f"{a.get('name', aid)} {v} from Form Studio's module mirror")
        try:
            got = _mirror.fetch_all(files, cache, tag, io, lk)
        except _mirror.MirrorError as e:
            raise AppError(str(e)) from None
        if io is not None and io.cancelled():
            raise AppError("cancelled")
        unpack(pe["format"], got[0], tmp, pe, cfg, io, got[1:])
        exe = find_exe(tmp, list(pe["exe"]), pe.get("format", ""))
        if exe is None:
            raise AppError(f"{files[0]['name']} unpacked, but its program ({pe['exe'][0]}) is not in it; nothing was "
                           "installed.")
        if os.name != "nt":
            exe.chmod(exe.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        if io is not None and io.cancelled():
            raise AppError("cancelled")
        (tmp / MARKER).write_text(json.dumps({
            "id": aid, "name": a.get("name", aid), "version": v, "platform": _lock.platform_key(),
            "exe": exe.relative_to(tmp).as_posix(), "file": files[0]["name"], "sha256": files[0]["sha256"],
            "lock": tag, "installed": time.strftime("%Y-%m-%dT%H:%M:%S")}, indent=1), encoding="utf-8")
        final.parent.mkdir(parents=True, exist_ok=True)
        old = None
        if final.exists():
            old = final.with_name(f".{final.name}.old-{stamp}")
            final.rename(old)
        try:
            tmp.rename(final)
        except OSError:
            if old is not None:
                old.rename(final)
            raise
        if old is not None:
            shutil.rmtree(old, ignore_errors=True)
        try:                                             # the version the shipped lock pins stays: an older Form
            keep = _safe_version(_lock.app_version(aid, None, _lock.read_bundled()))   # Studio on this folder runs it
        except _lock.LockError:
            keep = ""
        try:
            from . import doctor
            doctor.write_manifest(final)                 # what the health check verifies later
        except Exception:                                # noqa: BLE001
            pass
        for d in app_dir(aid, cfg).iterdir():            # other versions this folder held: replaced by the pinned one
            if d.is_dir() and d != final and not d.name.startswith(".") and d.name != keep:
                shutil.rmtree(d, ignore_errors=True)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        _drop(cache)
        raise
    _drop(cache)
    return f"{a.get('name', aid)} {v} is ready ({_tilde(final)})"


def _drop(cache: Path) -> None:
    shutil.rmtree(cache, ignore_errors=True)
    try:
        cache.parent.rmdir()
    except OSError:
        pass


def removable(aid: str, cfg: dict | None = None) -> list[Path]:
    d = app_dir(aid, cfg)
    return [d] if d.is_dir() and any(d.iterdir()) else []


def remove(aid: str, cfg: dict | None = None) -> list[Path]:
    """Delete Form Studio's copy of a program (only apps/<id>, never anything else), then a runtime or helper that no
    installed program needs any more. Returns what was deleted."""
    gone = []
    d = app_dir(aid, cfg)
    if d.is_dir():
        shutil.rmtree(d)
        gone.append(d)
    try:
        lk = _lock.load()
    except _lock.LockError:
        return gone
    apps = lk.get("apps") or {}
    still = set()
    for other, a in apps.items():
        if other == aid or a.get("kind") in ("runtime", "helper") or not app_dir(other, cfg).is_dir():
            continue
        still.update(a.get("needs", []))
        try:
            still.update(_needed_by_format(_lock.app_platform(other, None, lk)[1]))
        except _lock.LockError:
            pass
    for dep, a in apps.items():
        if a.get("kind") in ("runtime", "helper") and dep not in still and app_dir(dep, cfg).is_dir() and dep != aid:
            shutil.rmtree(app_dir(dep, cfg))
            gone.append(app_dir(dep, cfg))
    return gone
