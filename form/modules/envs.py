"""Module environments: a module that needs Python libraries Form Studio does not carry gets a Python of its own,
made with one click from Settings > Modules, and runs out of process with that interpreter.

    <data folder>/.engines/
        .uv/<version>/uv            the pinned uv, its SHA-256 checked before it is used
        .python/<build>/            the pinned Python 3.12 build, from the module mirror, checked before it is unpacked
        .cache/<tag>/               files fetched from the mirror for an install in progress (removed after it)
        recon.learned/ recon.cadfit/ game.coacd/ fea/ robot.mujoco/      one environment per module

Everything comes from the lock (form/modules/lock.json) and Form Studio's own mirror (form/modules/mirror.py): the
wheels of the module's whole dependency closure for this platform, uv and Python. Each file's size and SHA-256 are
checked before use, and uv installs offline from that folder with --no-index --require-hashes --no-deps: nothing is
resolved or fetched from a package index at install time. When the mirror cannot be reached the install stops with a
message; it never falls back to anything else.

An environment is built in a temporary folder next to its final place and moved there only when every step worked
(uv venv, uv pip install, an import check, the module's own extra step such as its weights). A failed or cancelled
install deletes the temporary folder, so whatever was there before is left as it was. `form-engine.json` is written
last: an environment without it is never used. It records the lock tag and digest, so a newer lock marks the module
"Needs update" (state()).

The module's own code runs from Form Studio's source: the packaged app ships it as files under `engine_src/`
(packaging/form.spec), a source checkout uses the checkout. Nothing here runs at import; nothing downloads unless an
install the person started asks for it. form/engines.py is this module under its old name.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform as _platform
import shutil
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

from . import lock as _lock
from . import mirror as _mirror

UV_VERSION = "0.13.7"


def _tag() -> str:
    try:
        return _lock.load().get("tag", "")
    except _lock.LockError:
        return ""


UV_BASE = _mirror.base_url(_tag())             # uv comes from Form Studio's module mirror, like everything else
# (os, machine) -> (release asset, its SHA-256 as published with the release)
UV_ASSETS = {
    ("darwin", "arm64"): ("uv-aarch64-apple-darwin.tar.gz", "81b811b57e4624df7ed3aac148e0359100d9962f3d9dce00aec533dc2e086731"),
    ("darwin", "x86_64"): ("uv-x86_64-apple-darwin.tar.gz", "20c47e4c1f630b8abaff8c291fa9b9aa300fef92c4fbff95adf198b55287cda7"),
    ("linux", "x86_64"): ("uv-x86_64-unknown-linux-gnu.tar.gz", "c5221ff41b7892bfc223543883600125f6a47fe845093e0f5bdff4f359196d83"),
    ("linux", "arm64"): ("uv-aarch64-unknown-linux-gnu.tar.gz", "71279f8d3c67241e807b9d8db872d1bf541579fb9f08b7d1eb1682196d1e57dc"),
    ("windows", "x86_64"): ("uv-x86_64-pc-windows-msvc.zip", "0cdc5b38fe5a8168ed6a25814f5ba43c21d313dd3187314fccb37b7cec46e021"),
}
PYTHON = "3.12"
MARKER = "form-engine.json"
STEP_TIMEOUT_S = 7200            # one step (a 1 GB PyTorch install, 3 GB of weights) may take this long

# What each module's environment holds: the top-level pins. The lock carries the whole resolved closure per platform
# (scripts/modules/build_mirror.py resolves these pins); labels come from the module table (registry.py).
SPECS: dict[str, dict] = {
    "recon.learned": {
        "label": "Learned reconstruction module", "project": "CAD-Recode",
        "pins": ("torch==2.11.0", "transformers==4.57.6", "safetensors==0.8.0", "tokenizers==0.22.2",
                 "huggingface-hub==0.36.2", "numpy==2.5.5"),
        "check": "import torch, transformers, safetensors, numpy; import form.recon.learned.engine",
    },
    "recon.cadfit": {
        "label": "Mesh-to-CAD module", "project": "CADFit",
        # the same versions Form Studio's own environment is tested with; build123d builds CADFit's programs (cqrun)
        "pins": ("build123d==0.13.0", "numpy==2.5.4", "scipy==1.18.1", "scikit-learn==1.9.1", "trimesh==5.2.1",
                 "manifold3d==3.5.5"),
        "check": ("import trimesh, manifold3d, sklearn, scipy, build123d; "
                  "import form.recon.cadfit.driver, form.recon.cadfit.cqrun, form.recon.cadfit.vendor.greedy_search"),
    },
    "game.coacd": {
        "label": "Collision module", "project": "CoACD",
        # CoACD 1.0.14 (MIT) ships abi3 wheels for macOS arm64, Linux x86_64/arm64 and Windows x86_64
        "pins": ("coacd==1.0.14", "numpy==2.5.4"),
        "check": "import coacd, numpy; import form.game.lod",
    },
    "fea": {
        "label": "Strength module", "project": "Netgen",
        # Netgen meshes the B-rep (LGPL-2.1, unmodified wheels, with its own OCCT build netgen-occt, LGPL-2.1 with
        # the Open CASCADE exception); scikit-fem (BSD-3-Clause) gives the quadratic shape functions; SciPy
        # (BSD-3-Clause) and PyAMG (MIT) solve. Wheels for macOS arm64/x86_64, Linux x86_64 and Windows x86_64.
        "pins": ("netgen-mesher==6.2.2608", "netgen-occt==7.8.1", "scikit-fem==12.0.2", "scipy==1.18.1",
                 "pyamg==5.4.1", "numpy==2.5.5"),
        "check": ("import netgen.occ, netgen.meshing, skfem, scipy.sparse.linalg, pyamg, numpy; "
                  "import form.fea.core, form.fea.run, form.fea.verify, form.topo.run, form.topo.verify"),
    },
    "robot.mujoco": {
        "label": "Robot simulation module", "project": "MuJoCo",
        # MuJoCo 4.0.1 (Apache-2.0) and yourdfpy 0.0.60 (MIT): the robot files are loaded, and the MJCF stepped, here
        "pins": ("mujoco==4.0.1", "yourdfpy==0.0.60", "numpy==2.5.5"),
        "check": "import mujoco, yourdfpy, numpy; import form.robot",
    },
}


class EngineError(RuntimeError):
    pass


# ---- where things are ---------------------------------------------------------------------------------------------

def os_key() -> str:
    return "darwin" if sys.platform == "darwin" else "windows" if sys.platform.startswith("win") else "linux"


def machine_key() -> str:
    m = _platform.machine().lower()
    return "arm64" if m in ("arm64", "aarch64") else "x86_64" if m in ("x86_64", "amd64") else m


def root(cfg: dict | None = None) -> Path:
    """$FORM_ENGINES_DIR, else <data folder>/.engines."""
    if os.environ.get("FORM_ENGINES_DIR"):
        return Path(os.environ["FORM_ENGINES_DIR"]).expanduser()
    if cfg is None:
        try:
            from . import config
            cfg = config.load()
        except Exception:                               # noqa: BLE001
            cfg = {"data": {"dir": os.environ.get("FORM_DATA") or "~/FORM"}}
    return Path(cfg["data"]["dir"]).expanduser() / ".engines"


def env_dir(eid: str, cfg: dict | None = None) -> Path:
    return root(cfg) / eid


def env_python(folder: Path) -> Path:
    return folder / ("Scripts/python.exe" if os_key() == "windows" else "bin/python")


def python(eid: str, cfg: dict | None = None) -> Path | None:
    """The engine environment's interpreter, when the environment is complete (its marker is there); else None."""
    d = env_dir(eid, cfg)
    py = env_python(d)
    return py if (d / MARKER).is_file() and py.exists() else None


def info(eid: str, cfg: dict | None = None) -> dict | None:
    try:
        return json.loads((env_dir(eid, cfg) / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def src_root() -> Path:
    """The folder that holds the `form` package the engine environments import: engine_src/ in the packaged app, the
    checkout otherwise."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "engine_src"
    return Path(__file__).resolve().parent.parent.parent


def child_env(extra: dict | None = None) -> dict:
    """The environment an engine's interpreter runs in: Form Studio's engine code on its path and nothing of the app's
    own Python (a packaged app's library path, a developer's virtualenv)."""
    env = dict(os.environ)
    for k in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "PYTHONSTARTUP", "__PYVENV_LAUNCHER__"):
        env.pop(k, None)
    if getattr(sys, "frozen", False):                   # PyInstaller points the loader at the bundle: undo it
        for k in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"):
            orig = env.pop(k + "_ORIG", None)
            if orig is not None:
                env[k] = orig
            else:
                env.pop(k, None)
    env.update(PYTHONPATH=str(src_root()), PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    env.update(extra or {})
    return env


def uv_env(r: Path) -> dict:
    """uv kept to the engines folder and offline: no Python downloads, no index, no user configuration, no cache."""
    env = child_env()
    env.pop("PYTHONPATH", None)
    env.update(UV_PYTHON_INSTALL_DIR=str(r / ".python"), UV_PYTHON_DOWNLOADS="never", UV_OFFLINE="1",
               UV_NO_CONFIG="1", UV_NO_CACHE="1", UV_NO_PROGRESS="1")
    for k in ("UV_INDEX_URL", "UV_EXTRA_INDEX_URL", "UV_INDEX", "UV_DEFAULT_INDEX", "UV_FIND_LINKS", "PIP_INDEX_URL",
              "PIP_EXTRA_INDEX_URL"):
        env.pop(k, None)
    return env


def uv_asset() -> tuple[str, str]:
    key = (os_key(), machine_key())
    if key not in UV_ASSETS:
        raise EngineError(f"Form Studio has no pinned module installer for {key[0]} on {key[1]}.")
    return UV_ASSETS[key]


def label(eid: str) -> str:
    return SPECS[eid]["label"] if eid in SPECS else eid


def _tilde(p) -> str:
    s, home = str(p), str(Path.home())
    return "~" + s[len(home):] if len(home) > 1 and s.startswith(home) else s


def commands(eid: str, cfg: dict | None = None, extra: list[str] | None = None) -> list[str]:
    """What an install does, step by step, as it is shown before it runs."""
    spec = SPECS[eid]
    r, d = root(cfg), env_dir(eid, cfg)
    try:
        lk = _lock.load()
        files = _lock.module_files(eid, None, lk)
        rt = _lock.runtime_files(None, lk)
        mb = (sum(f["size"] for f in files) + rt["python"]["size"]) / 1e6
        get = (f"fetch {len(files)} pinned files and Python {lk.get('python', PYTHON)} ({mb:.0f} MB) from "
               f"{_mirror.base_url(lk.get('tag', ''))}, each checked against its SHA-256 in the lock")
    except _lock.LockError as e:
        get = str(e)
    return [get,
            f"uv venv --python <pinned Python {PYTHON}> --relocatable {_tilde(d)}   (kept in {_tilde(r / '.python')})",
            f"uv pip install --offline --no-index --require-hashes --no-deps --no-build -r <the pins and their "
            f"dependencies, hashed> ({' '.join(spec['pins'])})",
            f"python -c \"{spec['check']}\"", *(extra or [])]


def state(eid: str, cfg: dict | None = None) -> str:
    """missing | ready | update (installed, but not with what this version of Form Studio pins)."""
    if python(eid, cfg) is None:
        return "missing"
    inf = info(eid, cfg) or {}
    if eid in SPECS and inf.get("pins") and sorted(inf["pins"]) != sorted(SPECS[eid]["pins"]):
        return "update"
    have, want = inf.get("digest", ""), _lock.digest(eid)
    if have and want and have != want:
        return "update"
    return "ready"


# ---- install ------------------------------------------------------------------------------------------------------

def _download(url: str, dest: Path, io) -> str:
    """Fetch url (the module mirror, https or file://) to dest (a .part name first); returns its SHA-256."""
    import hashlib
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    try:
        stream, _total, _resumed = _mirror._open(url)
        with stream as r, open(part, "wb") as f:
            for b in iter(lambda: r.read(1 << 20), b""):
                if io.cancelled():
                    raise EngineError("cancelled")
                f.write(b)
                h.update(b)
        part.replace(dest)
    except _mirror.MirrorError as e:
        raise EngineError(str(e)) from None
    finally:
        part.unlink(missing_ok=True)
    return h.hexdigest()


def ensure_uv(r: Path, io) -> Path:
    """The pinned uv under r/.uv/<version>, fetched from the module mirror and checked when it is not there yet."""
    asset, sha = uv_asset()
    d = r / ".uv" / UV_VERSION
    exe = d / ("uv.exe" if os_key() == "windows" else "uv")
    ok_file = d / "sha256"
    if exe.is_file() and ok_file.is_file() and ok_file.read_text(encoding="utf-8").strip() == sha:
        return exe
    io.say(f"Getting the module installer ({asset})")
    work = Path(tempfile.mkdtemp(prefix="form-uv-"))
    try:
        got = _download(_mirror.base_url(_tag()) + asset, work / asset, io)
        if got != sha:
            raise EngineError(f"The downloaded {asset} has SHA-256 {got}, not the pinned {sha}; it was not used.")
        io.say(f"{asset}: SHA-256 matches the pinned value")
        want = exe.name
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / (want + ".part")
        if asset.endswith(".zip"):
            with zipfile.ZipFile(work / asset) as z:
                name = next((n for n in z.namelist() if n.rsplit("/", 1)[-1] == want), None)
                if name is None:
                    raise EngineError(f"{asset} has no {want}")
                tmp.write_bytes(z.read(name))
        else:
            with tarfile.open(work / asset, "r:gz") as t:
                m = next((m for m in t.getmembers() if m.isfile() and m.name.rsplit("/", 1)[-1] == want), None)
                if m is None:
                    raise EngineError(f"{asset} has no {want}")
                tmp.write_bytes(t.extractfile(m).read())
        tmp.chmod(0o755)
        tmp.replace(exe)
        ok_file.write_text(sha, encoding="utf-8")
        return exe
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _python_exe(folder: Path) -> Path:
    return folder / ("python/python.exe" if os_key() == "windows" else "python/bin/python3")


def ensure_python(r: Path, io, cache: Path | None = None) -> Path:
    """The pinned Python build under r/.python/<build>, fetched from the module mirror, checked, unpacked into a
    temporary folder and moved into place."""
    lk = _lock.load()
    try:
        entry = _lock.runtime_files(None, lk)["python"]
    except _lock.LockError as e:
        raise EngineError(str(e)) from None
    name = entry["name"].removesuffix(".tar.gz")
    final = r / ".python" / name
    exe = _python_exe(final)
    ok_file = final / "sha256"
    if exe.exists() and ok_file.is_file() and ok_file.read_text(encoding="utf-8").strip() == entry["sha256"]:
        return exe
    io.say(f"Getting Python {lk.get('python', PYTHON)} for modules ({entry['size'] / 1e6:.0f} MB)")
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = final.with_name(final.name + f".partial-{os.getpid()}")
    shutil.rmtree(tmp, ignore_errors=True)
    work = Path(tempfile.mkdtemp(prefix="form-py-"))
    try:
        try:
            got = _mirror.fetch(entry, cache or work, lk.get("tag", ""), io)
        except _mirror.MirrorError as e:
            raise EngineError(str(e)) from None
        tmp.mkdir(parents=True)
        with tarfile.open(got, "r:gz") as t:
            t.extractall(tmp, filter="data")
        if not _python_exe(tmp).exists():
            raise EngineError(f"{entry['name']} has no Python where the build keeps it; it was not used.")
        (tmp / "sha256").write_text(entry["sha256"], encoding="utf-8")
        shutil.rmtree(final, ignore_errors=True)
        tmp.rename(final)
        return exe
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(work, ignore_errors=True)


def requirements(files: list[dict]) -> str:
    """The wheels as a hashed requirements file: exactly these versions, exactly these files."""
    return "".join(f"{f['package']}=={f['version']} --hash=sha256:{f['sha256']}\n"
                   for f in sorted(files, key=lambda f: f["package"].lower()))


def _drop(cache: Path) -> None:
    shutil.rmtree(cache, ignore_errors=True)
    try:
        cache.parent.rmdir()                            # .cache itself, when nothing else is in it
    except OSError:
        pass


def build(eid: str, cfg: dict | None, io, extra=None) -> str:
    """Make the module environment for `eid` from the lock and the mirror, and return what was done. `io` is the
    install job's runner: say(text), run(argv, env, timeout) (raises when a command fails), cancelled(), and
    progress(done, total) when it has one. `extra(tmp_env, python, io)` runs after the import check (a module's
    weights) and returns a function that commits its own result, or None. Raises on any failure, and then leaves
    nothing new behind."""
    spec = SPECS[eid]
    try:
        lk = _lock.load()
        files = _lock.module_files(eid, None, lk)
        _lock.runtime_files(None, lk)
    except _lock.LockError as e:
        raise EngineError(str(e)) from None
    tag = lk.get("tag", "")
    r = root(cfg)
    r.mkdir(parents=True, exist_ok=True)
    final = r / eid
    stamp = f"{os.getpid()}-{int(time.time())}"
    tmp = r / f".{eid}.partial-{stamp}"
    cache = r / ".cache" / (tag or "untagged")
    shutil.rmtree(tmp, ignore_errors=True)
    commit = None
    try:
        try:
            _mirror.fetch_all(files, cache, tag, io)
        except _mirror.MirrorError as e:
            raise EngineError(str(e)) from None
        uv = ensure_uv(r, io)
        base = ensure_python(r, io, cache)
        env = uv_env(r)
        io.run([str(uv), "venv", "--python", str(base), "--no-project", "--relocatable", str(tmp)], env=env)
        py = env_python(tmp)
        req = cache / f"{eid}.requirements.txt"
        req.write_text(requirements(files), encoding="utf-8")
        io.run([str(uv), "pip", "install", "--python", str(py), "--offline", "--no-index", "--find-links", str(cache),
                "--require-hashes", "--no-deps", "--no-build", "-r", str(req)], env=env)
        io.run([str(py), "-c", spec["check"]], env=child_env())
        if extra is not None:
            commit = extra(tmp, py, io)
        if io.cancelled():
            raise EngineError("cancelled")
        (tmp / MARKER).write_text(json.dumps({"engine": eid, "python": lk.get("python", PYTHON), "uv": UV_VERSION,
                                              "pins": list(spec["pins"]), "lock": tag,
                                              "digest": _lock.digest(eid, None, lk),
                                              "built": time.strftime("%Y-%m-%dT%H:%M:%S")}, indent=1), encoding="utf-8")
        old = None
        if final.exists():
            old = r / f".{eid}.old-{stamp}"
            final.rename(old)
        try:
            tmp.rename(final)
        except OSError:
            if old is not None:
                old.rename(final)
            raise
        if old is not None:
            shutil.rmtree(old, ignore_errors=True)
        try:
            from . import doctor
            doctor.write_manifest(final)                # what the health check verifies later
        except Exception:                               # noqa: BLE001
            pass
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        _drop(cache)
        raise
    _drop(cache)                                        # installed; the next install fetches (and checks) again
    if commit is not None:
        commit()
    return f"The {spec['label']} is ready ({_tilde(final)})"
