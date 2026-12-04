"""The modules' rows in the installer registry (form/installer.py): how each module is detected, installed and
removed. Labels and one-line purposes come from the module table (registry.py); environments from envs.py.

form/installer.py builds its REGISTRY from these and re-exports every name, so `installer._enable_cadfit` and the
rest keep working. Installer-level helpers (frozen, _q, InstallError, get) are looked up on the installer module when
called, so a test that patches them there still takes effect.
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Callable

from ..installer import Found, Method


def _i():
    from .. import installer
    return installer


def _d_learned(cfg, ctx) -> Found:
    from ..recon import learned
    st = learned.status(Path(cfg["data"]["dir"]).expanduser() / "models" / "cad-recode"
                        if not os.environ.get("FORM_CADRECODE_DIR") else None)
    if st["installed"]:
        return Found("ok", f"Installed in {st['folder']}", path=st["folder"])
    what = []
    if st.get("missing_libraries"):
        what.append(" and ".join(st["missing_libraries"]) + " not installed")
    if st.get("missing_weights"):
        what.append("weights not downloaded")
    return Found("missing", f"Optional. {'; '.join(what)}. Mesh to CAD works fully without it.", path=st["folder"])


def _weights_dir(cfg: dict) -> Path:
    from ..recon import learned
    if os.environ.get("FORM_CADRECODE_DIR"):
        return learned.model_dir()
    return Path(cfg["data"]["dir"]).expanduser() / "models" / "cad-recode"


def _learned_engine(cfg: dict):
    """Install CAD-Recode in the packaged app: its own Python with PyTorch (form/engines.py), then its weights, both
    into temporary folders that are moved into place only when everything worked."""
    def run(io) -> str:
        from .. import engines
        from ..recon import learned
        weights = _weights_dir(cfg)
        need_weights = bool(learned.status(weights).get("missing_weights"))
        part = weights.with_name(weights.name + f".partial-{os.getpid()}")
        shutil.rmtree(part, ignore_errors=True)

        def fetch(py) -> Callable[[], None] | None:
            if not need_weights:
                return None
            from . import data
            io.say(f"The model's weights ({learned.LICENCE}), from Form Studio's module mirror")
            data.install(learned.ENGINE_ID, part, io)

            def commit():
                if weights.exists():                    # an incomplete earlier download (no marker): replaced
                    shutil.rmtree(weights)
                part.rename(weights)
            return commit
        try:
            have = engines.python(learned.ENGINE_ID, cfg)
            if have is not None:                        # the environment is there; only the weights are missing
                c = fetch(have)
                if c:
                    c()
                return f"The model's weights are downloaded to {engines._tilde(weights)}"
            return engines.build(learned.ENGINE_ID, cfg, io, extra=lambda tmp, py, io_: fetch(py))
        except BaseException:
            shutil.rmtree(part, ignore_errors=True)
            raise
    return run


def _weights_line() -> str:
    """The weights step as it is shown: what, how big, from where, and that the licence is accepted."""
    from ..recon import learned
    from . import data, lock, mirror
    d = data.describe(learned.ENGINE_ID)
    try:
        base = mirror.base_url(lock.load().get("tag", ""))
    except lock.LockError:
        base = "Form Studio's module mirror"
    if not d:
        return "the weights: not in this version's module lock"
    return (f"accept {learned.LICENCE_ID} (--accept-licence {learned.LICENCE_ID}), then fetch the weights and tokenizer "
            f"({d['files']} files, {d['bytes'] / 1e9:.2f} GB) from {base}, each checked against its SHA-256 in the lock")


def _m_learned(platform, ctx) -> list[Method]:
    from ..recon import learned
    note = (f"Downloads {learned.SIZE}. Non-commercial use only: by installing you accept its licence (Settings › "
            "About › Licences). The weights come from Form Studio's module mirror, pinned by hash; runs offline once "
            "downloaded.")
    if _i().frozen():
        from .. import engines
        cfg = ctx.get("cfg") or _cfg_default()
        return [Method("engine", "Its own Python, set up by Form Studio", kind="action", streams=True,
                       commands=engines.commands(learned.ENGINE_ID, cfg, [_weights_line()]), action=_learned_engine(cfg),
                       note=note + " The model runs in that environment, never inside the app.")]
    py = _i()._q(sys.executable, platform)
    pins = " ".join(_i()._q(x, platform) for x in learned.PIP)
    fetch = f"{py} -m form.recon.learned download --accept-licence {learned.LICENCE_ID}   (from the module mirror)"
    return [Method("uv", "uv", commands=[f"uv pip install --python {py} {pins}", fetch], needs=("uv",), note=note),
            Method("pip", "pip", commands=[f"{py} -m pip install {pins}", fetch], needs=("#pip",), note=note)]


def _d_corpus(cfg, ctx) -> Found:
    from ..exemplars import corpus
    st = corpus.status(Path(cfg["data"]["dir"]).expanduser() / "corpus" / "cadevolve"
                       if not os.environ.get("FORM_EXEMPLAR_CORPUS_DIR") else None)
    if st["installed"]:
        return Found("ok", f"{st.get('entries', 0)} example programs in {st['folder']}",
                     path=st["folder"])
    return Found("missing", "Optional. Not downloaded. Design examples work fully without it.", path=st["folder"])


def _corpus_dir(cfg: dict) -> Path:
    from ..exemplars import corpus
    if os.environ.get("FORM_EXEMPLAR_CORPUS_DIR"):
        return corpus.corpus_dir()
    return Path(cfg["data"]["dir"]).expanduser() / "corpus" / "cadevolve"


def _mock_corpus():
    """FORM_INSTALL_MOCK_DOWNLOADS: a tiny tar shaped like the dataset's, served from memory (tests, screenshots)."""
    import hashlib
    import io as _io
    import tarfile
    body = json.dumps([{"name": "stand_in_box", "code": "import cadquery as cq\nresult = cq.Workplane().box(10, 10, 10)"}])
    buf = _io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        data = body.encode()
        info = tarfile.TarInfo("cadevolve/CADEvolve-G/parametric_generators.json")
        info.size = len(data)
        t.addfile(info, _io.BytesIO(data))
    raw = buf.getvalue()
    return (lambda: _io.BytesIO(raw)), hashlib.sha256(raw).hexdigest()


def _corpus_action(cfg: dict):
    def run(io) -> str:
        from ..exemplars import corpus
        dest = _corpus_dir(cfg)
        part = dest.with_name(dest.name + f".partial-{os.getpid()}")
        shutil.rmtree(part, ignore_errors=True)
        mock = bool(os.environ.get("FORM_INSTALL_MOCK_DOWNLOADS"))
        home = str(Path.home())
        where = str(dest).replace(home, "~") if len(home) > 1 else str(dest)
        if not mock:                                     # the pinned file from Form Studio's module mirror
            from . import data
            data.install("exemplars.cadevolve", dest, io)
            return f"Kept {corpus.KEEP_FOLDER}/{corpus.KEEP} in {where} (from the module mirror, SHA-256 checked)"
        opener, sha = _mock_corpus()
        io.say("FORM_INSTALL_MOCK_DOWNLOADS is set: a small local stand-in is used, nothing is downloaded.")
        try:
            got = corpus.download(part, echo=io.say, opener=opener, sha256=sha, cancelled=io.cancelled)
            if dest.exists():
                shutil.rmtree(dest)
            dest.parent.mkdir(parents=True, exist_ok=True)
            part.rename(dest)
        except BaseException:
            shutil.rmtree(part, ignore_errors=True)
            raise
        return f"Kept {', '.join(got['kept'])} in {where} (stand-in download)"
    return run


def _m_corpus(platform, ctx) -> list[Method]:
    from ..exemplars import corpus
    from . import data, lock, mirror
    cfg = ctx.get("cfg") or _cfg_default()
    d = data.describe("exemplars.cadevolve")
    try:
        base = mirror.base_url(lock.load().get("tag", ""))
    except lock.LockError:
        base = "Form Studio's module mirror"
    mb = f"{d['bytes'] / 1e6:.0f} MB" if d else "the pinned file"
    note = (f"Downloads {mb} from Form Studio's module mirror: the library's generator file only, pinned by hash, "
            f"nothing from its ABC-* or ShapeNet-* folders. By installing you accept its licence ({corpus.LICENCE}, "
            "Settings › About › Licences). Read as reference text, never run.")
    return [Method("download", "Download in the app", kind="action", streams=True, action=_corpus_action(cfg), note=note,
                   commands=[f"fetch {corpus.KEEP_FOLDER}/{corpus.KEEP} ({mb}) from {base}",
                             "check its size and SHA-256 against the lock, then keep it with its licence"])]


# ---- the study library (form/exemplars/library_pack.py): the form-library release, into FORM_LIBRARY or ~/FORM-library

def _library_dir() -> Path:
    from ..exemplars import library
    return library.library_dir()


def _d_library(cfg, ctx) -> Found:
    from ..exemplars import library, library_pack
    folder = _library_dir()
    if not library.installed(folder):
        return Found("missing", "Optional. Not installed. Design examples work fully without it.", path=str(folder))
    st = library_pack.status(folder)
    rows = f"{st['rows']:,} rows" if st["rows"] else "installed"
    if not st["ours"]:
        return Found("ok", f"A library built on this computer ({rows}), in {folder}", path=str(folder))
    new = library_pack.cached_latest().get("version", "")
    try:                                                 # Form Studio Live: a minimum library version (a pointer only)
        from ..live import overlay
        floor = (overlay.pointers().get("library_min_tag") or "").lstrip("v")
    except Exception:                                    # noqa: BLE001
        floor = ""
    if floor and library_pack.newer(floor, st["version"]):
        return Found("warn", f"Version {st['version']} installed; {floor} or newer "
                     "is needed for current fixes. Update downloads it.", version=st["version"], path=str(folder))
    if library_pack.newer(new, st["version"]):
        return Found("warn", f"Version {st['version']} installed; {new} is available. Update downloads it.",
                     version=st["version"], path=str(folder))
    return Found("ok", f"Version {st['version']}, {rows}, in {folder}", version=st["version"], path=str(folder))


def _library_action(cfg: dict):
    def run(io) -> str:
        from ..exemplars import library_pack
        dest = _library_dir()
        if os.environ.get("FORM_INSTALL_MOCK_DOWNLOADS"):
            io.say("FORM_INSTALL_MOCK_DOWNLOADS is set: a small local stand-in is used, nothing is downloaded.")
            msg = library_pack.install(dest, io, tag="v1.0.0", opener=library_pack.mock_opener(library_pack.mock_release()))
        else:
            msg = library_pack.install(dest, io)
        from .. import config_edit
        config_edit.set_values(cfg, {"use.library": True})
        return msg
    return run


def _m_library(platform, ctx) -> list[Method]:
    from ..exemplars import library_pack
    cfg = ctx.get("cfg") or _cfg_default()
    note = ("Downloads the study library from github.com/" + library_pack.REPO + " (about 1.2 GB). Each archive's "
            "SHA-256 is checked before anything is unpacked, and every file against the manifest. " + library_pack.LICENCE_NOTE)
    return [Method("download", "Download in the app", kind="action", streams=True, action=_library_action(cfg), note=note,
                   commands=[f"fetch the newest release of {library_pack.REPO} (SHA256SUMS, manifest.json, archives)",
                             "check every SHA-256, then unpack into " + str(_library_dir()).replace(str(Path.home()), "~", 1)])]


def _d_library_study(cfg, ctx) -> Found:
    from ..exemplars import library
    folder = _library_dir()
    if library.installed(folder) and (folder / "study.json").is_file():
        try:
            skipped = json.loads((folder / "study.json").read_text(encoding="utf-8")).get("skipped") or []
        except (OSError, ValueError, AttributeError):
            skipped = []
        if skipped:                                     # fetched, but a publisher could not be reached: say which
            names = ", ".join(str(x.get("set", "?")).replace("_", " ") for x in skipped if isinstance(x, dict))
            return Found("ok", f"Fetched from their publishers; skipped because the source could not be reached: "
                               f"{names}. Fetch again later to try them.", path=str(folder))
        return Found("ok", "Study-only and copyleft sets fetched from their publishers", path=str(folder))
    return Found("missing", "Optional. Not fetched.", path=str(folder))


def _library_study_action(cfg: dict):
    def run(io) -> str:
        from ..exemplars import library, library_pack
        folder = _library_dir()
        if not library.installed(folder):
            raise RuntimeError("Install the study library first.")
        if os.environ.get("FORM_INSTALL_MOCK_DOWNLOADS"):    # the same path over the stand-in release
            io.say("FORM_INSTALL_MOCK_DOWNLOADS is set: a small local stand-in is used, nothing is downloaded.")
            script = library_pack.study_script(folder, io, tag="v1.0.0",
                                               opener=library_pack.mock_opener(library_pack.mock_release()))
        else:                                                # the pack's own copy, else the release's, SHA-256 checked
            script = library_pack.study_script(folder, io)
        # Form Studio's own Python runs the checked script (stdlib only): a computer without python3 on the PATH (most
        # Windows PCs, a packaged app's container) fetches the same. The packaged app takes `-I <script>` like Python
        # (packaging/entry.py).
        io.run([sys.executable, "-I", str(script), "--library", str(folder), "--accept-licence"])
        library.reset()
        if os.environ.get("FORM_INSTALL_MOCK_DOWNLOADS"):
            return "Stand-in: no study sets fetched"
        return f"Fetched the study sets into {folder} and rebuilt its index"
    return run


def _m_library_study(platform, ctx) -> list[Method]:
    from ..exemplars import library_pack
    cfg = ctx.get("cfg") or _cfg_default()
    return [Method("fetch", "Fetch from the original sources", kind="action", streams=True,
                   action=_library_study_action(cfg), note=library_pack.STUDY_NOTE,
                   commands=["python3 -I <library>/fetch_study.py --library <library> --accept-licence"])]


# ---- CADFit (form/recon/cadfit): on in Settings, its libraries in its own environment in the packaged app -----------

def _cfg_default() -> dict:
    from .. import config
    return config.load()


def _cadfit_ready(cfg: dict) -> str:
    """Where CADFit's search can run ("" when nowhere yet): its own environment, or this Python with its libraries."""
    from .. import engines
    from ..recon import cadfit
    py = engines.python(cadfit.ENGINE_ID, cfg)
    if py is not None:
        return "its own Python (" + engines._tilde(engines.env_dir(cadfit.ENGINE_ID, cfg)) + ")"
    if not _i().frozen() and importlib.util.find_spec("form.recon.cadfit.driver") is not None:
        missing = _i().missing_modules(cadfit.LIBRARIES)
        if not missing:
            return "Form Studio's Python"
    return ""


def _cadfit_on(cfg: dict) -> bool:
    from .. import use
    return use.on("recon.cadfit", cfg)


def _d_cadfit(cfg, ctx) -> Found:
    where = _cadfit_ready(cfg)
    if where:                                            # installed; whether it is used is its switch (form/use.py)
        return Found("ok", f"Runs in {where}. Non-commercial use only.")
    return Found("missing", "Optional. Not installed. Mesh to CAD works fully without it.")


def _enable_cadfit(cfg: dict) -> str:
    from .. import config_edit
    config_edit.set_values(cfg, {"recon.cadfit": True})
    return "Turned on: [recon] cadfit = true"


def _cadfit_engine(cfg: dict):
    def run(io) -> str:
        from .. import engines
        from ..recon import cadfit
        msg = engines.build(cadfit.ENGINE_ID, cfg, io)
        return msg + ". " + _enable_cadfit(cfg)
    return run


def _cadfit_into_this_python(tool: str, cfg: dict):
    def run(io) -> str:
        from .. import engines
        pins = list(engines.SPECS["recon.cadfit"]["pins"])
        argv = ([shutil.which("uv") or "uv", "pip", "install", "--python", sys.executable, *pins] if tool == "uv"
                else [sys.executable, "-m", "pip", "install", *pins])
        io.run(argv)
        return _enable_cadfit(cfg)
    return run


def _m_cadfit(platform, ctx) -> list[Method]:
    from .. import engines
    from ..recon import cadfit
    cfg = ctx.get("cfg") or _cfg_default()
    note = ("Non-commercial use only, included with its author's permission: by installing you accept its licence "
            "(Settings › About › Licences). Off until installed.")
    eng = Method("engine", "Its own Python, set up by Form Studio", kind="action", streams=True,
                 commands=engines.commands(cadfit.ENGINE_ID, cfg, ["set [recon] cadfit = true in studio.toml"]),
                 action=_cadfit_engine(cfg), note=note + " Its search runs in that environment, out of the app.")
    if _i().frozen():
        return [eng]
    pins = " ".join(engines.SPECS["recon.cadfit"]["pins"])
    py = _i()._q(sys.executable, platform)
    return [Method("uv", "uv", kind="action", streams=True, needs=("uv",), action=_cadfit_into_this_python("uv", cfg),
                   commands=[f"uv pip install --python {py} {pins}", "set [recon] cadfit = true in studio.toml"], note=note),
            Method("pip", "pip", kind="action", streams=True, needs=("#pip",), action=_cadfit_into_this_python("pip", cfg),
                   commands=[f"{py} -m pip install {pins}", "set [recon] cadfit = true in studio.toml"], note=note),
            eng]


# ---- CoACD (form/game/lod.py): optional convex decomposition for game collision, in its own environment -------------

def _coacd_ready(cfg: dict) -> str:
    from .. import engines
    from ..game import lod
    if engines.python(lod.COACD_ENGINE, cfg) is not None:
        return "its own Python (" + engines._tilde(engines.env_dir(lod.COACD_ENGINE, cfg)) + ")"
    return ""


def _d_coacd(cfg, ctx) -> Found:
    where = _coacd_ready(cfg)
    if where:
        return Found("ok", f"Installed in {where}. Game assets can ask for collision=\"coacd\".")
    return Found("missing", "Optional. Not installed. Game assets get a convex hull per part without it.")


def _coacd_engine(cfg: dict):
    def run(io) -> str:
        from .. import engines
        from ..game import lod
        return engines.build(lod.COACD_ENGINE, cfg, io)
    return run


def _m_coacd(platform, ctx) -> list[Method]:
    from .. import engines
    from ..game import lod
    cfg = ctx.get("cfg") or _cfg_default()
    note = ("It runs out of the app, in a Python of its own; nothing else "
            "changes. Off until a game asset asks for collision=\"coacd\".")
    return [Method("engine", "Its own Python, set up by Form Studio", kind="action", streams=True,
                   commands=engines.commands(lod.COACD_ENGINE, cfg), action=_coacd_engine(cfg), note=note)]


# ---- Strength studies (form/fea): Netgen, scikit-fem, SciPy and PyAMG in an environment of their own -----------------

def _d_fea(cfg, ctx) -> Found:
    from .. import engines, fea
    if engines.python(fea.ENGINE, cfg) is not None:
        return Found("ok", "Installed in its own Python (" + engines._tilde(engines.env_dir(fea.ENGINE, cfg)) +
                     "). Strength, modal and buckling studies can run.")
    return Found("missing", "Optional. Not installed. Strength studies say so and compute nothing without it.")


def _fea_engine(cfg: dict):
    def run(io) -> str:
        from .. import engines, fea
        return engines.build(fea.ENGINE, cfg, io)
    return run


def _m_fea(platform, ctx) -> list[Method]:
    from .. import engines, fea
    cfg = ctx.get("cfg") or _cfg_default()
    note = "They run out of the app, in a Python of their own; nothing else changes."
    return [Method("engine", "Its own Python, set up by Form Studio", kind="action", streams=True,
                   commands=engines.commands(fea.ENGINE, cfg), action=_fea_engine(cfg), note=note)]


def _mujoco_ready(cfg: dict) -> str:
    from .. import engines, robot
    if engines.python(robot.ENGINE, cfg) is not None:
        return "its own Python (" + engines._tilde(engines.env_dir(robot.ENGINE, cfg)) + ")"
    return ""


def _d_mujoco(cfg, ctx) -> Found:
    where = _mujoco_ready(cfg)
    if where:
        return Found("ok", f"Installed in {where}. Robot files are loaded and stepped here.")
    return Found("missing", "Optional. Not installed. Robot files are validated structurally without it.")


def _mujoco_engine(cfg: dict):
    def run(io) -> str:
        from .. import engines, robot
        return engines.build(robot.ENGINE, cfg, io)
    return run


def _m_mujoco(platform, ctx) -> list[Method]:
    from .. import engines, robot
    cfg = ctx.get("cfg") or _cfg_default()
    note = "It runs out of the app, in a Python of its own, only to load the robot files Form Studio writes."
    return [Method("engine", "Its own Python, set up by Form Studio", kind="action", streams=True,
                   commands=engines.commands(robot.ENGINE, cfg), action=_mujoco_engine(cfg), note=note)]


# ---- Remove: what Form Studio itself downloaded for an optional engine ----------------------------------------------
# Only folders Form Studio made, inside its data folder or its engines folder: an engine's own Python
# (<data>/.engines/<id>), CAD-Recode's weights, the CADEvolve corpus. Software installed by another installer (a
# slicer, Blender, an agent app, libraries in Form Studio's own Python) is never removed here. A folder named by an
# environment variable (FORM_CADRECODE_DIR, FORM_EXEMPLAR_CORPUS_DIR) belongs to whoever set it and is left alone.
REMOVABLE = ("recon.learned", "recon.cadfit", "game.coacd", "fea", "robot.mujoco", "exemplars.cadevolve",
             "exemplars.library")


def removable_paths(sid: str, cfg: dict) -> list[Path]:
    from . import apps
    if sid not in REMOVABLE:
        # a program: only Form Studio's own copy of it (<data>/.modules/apps/<id>), never the person's installation
        try:
            return [p.resolve() for p in apps.removable(sid, cfg)] if apps._lock_app(sid) else []
        except OSError:
            return []
    if sid == "exemplars.library":                     # its own folder, only when Form Studio installed it
        from ..exemplars import library_pack
        d = _library_dir()
        return [d.resolve()] if library_pack.ours(d) else []
    from .. import engines
    out: list[Path] = []
    if sid in ("recon.learned", "recon.cadfit", "game.coacd", "fea", "robot.mujoco"):
        out.append(engines.env_dir(sid, cfg))
    if sid == "recon.learned" and not os.environ.get("FORM_CADRECODE_DIR"):
        out.append(_weights_dir(cfg))
    if sid == "exemplars.cadevolve" and not os.environ.get("FORM_EXEMPLAR_CORPUS_DIR"):
        out.append(_corpus_dir(cfg))
    roots = [Path(cfg["data"]["dir"]).expanduser().resolve(), engines.root(cfg).expanduser().resolve()]
    safe = []
    for p in out:
        try:
            rp = p.expanduser().resolve()
        except OSError:
            continue
        if rp.is_dir() and any(rp != r and r in rp.parents for r in roots):
            safe.append(rp)
    return safe


def _folder_bytes(p: Path) -> int:
    n = 0
    for f in p.rglob("*"):
        try:
            if f.is_file() and not f.is_symlink():
                n += f.stat().st_size
        except OSError:
            pass
    return n


def remove(sid: str, cfg: dict) -> dict:
    """Delete what Form Studio downloaded for one optional engine (see REMOVABLE). It can be installed again later."""
    try:
        sw = _i().get(sid)
    except KeyError:
        raise _i().InstallError(f"Unknown software “{sid}”.", status=404) from None
    paths = removable_paths(sid, cfg)
    if not paths:
        raise _i().InstallError(f"Form Studio has nothing of {sw.label} to remove here.",
                           hint="Only what Form Studio downloaded itself can be removed from Settings › Modules.")
    from .. import fsutil
    from . import apps
    freed = 0
    if sid not in REMOVABLE:                             # a program: its folder, and a runtime nothing needs any more
        freed = sum(_folder_bytes(p) for p in paths)
        paths = apps.remove(sid, cfg)
    for p in paths:
        if p.exists():
            freed += _folder_bytes(p)
            fsutil.rmtree(p)
    if sid == "exemplars.library":
        from .. import config_edit
        from ..exemplars import library
        library.reset()
        shutil.rmtree(paths[0].parent / f".{paths[0].name}.download", ignore_errors=True)
        config_edit.set_values(cfg, {"use.library": False})
    if sid == "recon.cadfit" and _cadfit_on(cfg):
        from .. import config_edit
        config_edit.set_values(cfg, {"recon.cadfit": False})
    home = str(Path.home())
    shown = [str(p).replace(home, "~", 1) if len(home) > 1 else str(p) for p in paths]
    return {"id": sid, "label": sw.label, "removed": shown, "freed_bytes": freed,
            "message": f"Removed the {sw.label} ({freed / 1e9:.2f} GB). Install it again any time."
                       if freed >= 1e8 else f"Removed the {sw.label}. Install it again any time."}


