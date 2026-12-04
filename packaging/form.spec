# PyInstaller spec for the FORM desktop app.   pyinstaller packaging/form.spec --noconfirm
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT / "form" / "__init__.py").read_text(encoding="utf-8")).group(1)
datas = [(str(ROOT / "form" / "app" / "qml"), "form/app/qml"),
         (str(ROOT / "form" / "app" / "assets"), "form/app/assets"),
         (str(ROOT / "form" / "web"), "form/web"),
         (str(ROOT / "form" / "recipes"), "form/recipes"),      # recipe sources are hashed into artifact keys
         (str(ROOT / "form" / "fonts"), "form/fonts"),          # the font used for text on parts
         (str(ROOT / "form" / "presets"), "form/presets"),
         # What's New after an update reads the running version's section from here (form/whatsnew.py)
         (str(ROOT / "CHANGELOG.md"), "form"),
         # credits for outside projects whose ideas the engine builds on
         (str(ROOT / "THIRD_PARTY_NOTICES.md"), "form"),
         # run by Blender itself as files (blender -b --python <path>), so they must exist on disk inside the app:
         # the scene runner, the modelling runner (model_mesh) and the game-asset runner (game_asset) with its LOD module
         (str(ROOT / "form" / "adapters" / "blender_scene.py"), "form/adapters"),
         (str(ROOT / "form" / "adapters" / "blender_ops.py"), "form/adapters"),
         (str(ROOT / "form" / "adapters" / "blender_model.py"), "form/adapters"),
         (str(ROOT / "form" / "adapters" / "blender_game.py"), "form/adapters"),
         # the game runner's LOD decimation, imported by it from its own folder
         (str(ROOT / "form" / "adapters" / "blender_lod.py"), "form/adapters"),
         # the FreeCAD side of the PartDesign export: read as text and written into the script FreeCAD runs
         (str(ROOT / "form" / "partdesign_fc.py"), "form")]
# the game pipeline as files too (form/game): its runner path is resolved from them on disk
datas += [(str(p), "form/game") for p in sorted((ROOT / "form" / "game").glob("*.py"))]
# tables read as TOML at run time: manufacturability (form/dfm/rules), sheet metal (form/sheet), CAM (form/cam)
datas += [(str(ROOT / "form" / "dfm" / "rules"), "form/dfm/rules"),
          (str(ROOT / "form" / "sheet" / "rules"), "form/sheet/rules"),
          (str(ROOT / "form" / "sheet" / "tables"), "form/sheet/tables"),
          (str(ROOT / "form" / "sheet" / "services"), "form/sheet/services"),
          # maker hardware for the parts catalogue, each number with its datasheet and date (form/makerparts.py)
          (str(ROOT / "form" / "parts_data"), "form/parts_data"),
          # CAM's speeds and feeds table with its sources (form/cam/feeds.py)
          (str(ROOT / "form" / "cam" / "feeds.toml"), "form/cam"),
          # the cost models' sourced rates (form/costing)
          (str(ROOT / "form" / "costing" / "rates.toml"), "form/costing"),
          # the API names the design preflight checks against (form/preflight.py; scripts/gen_preflight_api.py)
          (str(ROOT / "form" / "preflight_api.json"), "form"),
          # the module lock: every file a module install may use, with its size and SHA-256 (form/modules/lock.py)
          (str(ROOT / "form" / "modules" / "lock.json"), "form/modules")]
binaries, hidden = [], []
for pkg in ("OCP", "build123d", "ocp_gordon", "ocpsvg", "lib3mf", "mcp", "pypdfium2", "pypdfium2_raw",
            "bd_warehouse", "bd_materials", "py_gearworks", "manifold3d"):   # parts libraries, materials, mesh booleans
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hidden += h
    except Exception:
        pass
# bd_materials reads its look values (colour, metalness) from threejs_materials. Its code ships; its 87 MB of texture
# maps (pbr_properties/_assets: wood, fabric, carbon images) do not: form.material_library reads values only.
try:
    hidden += [m for m in collect_submodules("threejs_materials") if m.startswith("threejs_materials")]
    datas += [d for d in collect_data_files("threejs_materials") if "_assets" not in d[0].replace("\\", "/")]
    datas += copy_metadata("threejs_materials")     # its dist-info, with its licence (Apache-2.0) in licenses/LICENSE
except Exception:
    pass
# Optional engines with libraries the app does not carry (CAD-Recode: PyTorch; CADFit: trimesh and friends) run in an
# environment of their own that Settings > Engines & software makes (form/engines.py), out of the app's process. That interpreter
# imports the engine's code from these files, shipped as plain source under engine_src/ (never on the app's own path).
# CADFit (form/recon/cadfit, CC BY-NC 4.0, included with its author's permission) ships whole, LICENSE and
# PERMISSION.md included; no compiled file.
ENGINE_SRC = [(ROOT / "form" / "__init__.py", "engine_src/form"), (ROOT / "form" / "_quiet.py", "engine_src/form"),
              (ROOT / "form" / "recon" / "__init__.py", "engine_src/form/recon")]
ENGINE_SRC += [(p, "engine_src/form/recon/learned") for p in sorted((ROOT / "form" / "recon" / "learned").glob("*.py"))]
for sub in ("", "vendor"):
    d = ROOT / "form" / "recon" / "cadfit" / sub
    ENGINE_SRC += [(p, f"engine_src/form/recon/cadfit{'/' + sub if sub else ''}") for p in sorted(d.glob("*.py"))]
ENGINE_SRC += [(ROOT / "form" / "recon" / "cadfit" / n, "engine_src/form/recon/cadfit") for n in ("LICENSE", "PERMISSION.md")]
# CoACD (game collision, form/engines.py "game.coacd") runs `python -m form.game.lod coacd ...` in its environment
ENGINE_SRC += [(p, "engine_src/form/game") for p in sorted((ROOT / "form" / "game").glob("*.py"))]
# Strength studies (form/engines.py "fea") run `python -m form.fea.run <job>` in their environment
ENGINE_SRC += [(p, "engine_src/form/fea") for p in sorted((ROOT / "form" / "fea").glob("*.py"))]
# The MuJoCo check for robot files (form/engines.py "robot.mujoco") runs `python -m form.robot validate ...` there
ENGINE_SRC += [(ROOT / "form" / "robot.py", "engine_src/form")]
# Topology optimisation runs in the same environment: `python -m form.topo.run <job>` (SciPy, and form.fea's mesh and solvers)
ENGINE_SRC += [(p, "engine_src/form/topo") for p in sorted((ROOT / "form" / "topo").glob("*.py"))]
datas += [(str(p), dest) for p, dest in ENGINE_SRC]
# Inside the app itself, CADFit's search code and trimesh (which only that code imports) stay out: the search runs in
# its own environment. Its reader (cqrun) and _compat stay in: the app reads the program CADFit sends back.
CADFIT_ONLY = ("form.recon.cadfit.vendor", "form.recon.cadfit.driver")
# The same for the strength solver: core, mesh, solve, verify and run import Netgen, scikit-fem and PyAMG, which only
# the FEA engine's environment has; the app keeps the definition, storage, tools and CLI side of form/fea.
FEA_ONLY = ("form.fea.core", "form.fea.mesh", "form.fea.solve", "form.fea.verify", "form.fea.run",
            # the optimiser's side of form/topo (SciPy, Netgen); the app keeps study, tools, emit and cad
            "form.topo.simp", "form.topo.mesh3d", "form.topo.recon", "form.topo.run", "form.topo.verify")
hidden += [m for m in collect_submodules("form") if not m.startswith(CADFIT_ONLY + FEA_ONLY)]
hidden += ["truststore"]          # form/net.py imports it inside a function: the system certificate store (MIT)
datas += collect_data_files("form", include_py_files=False)
# exemplar designs are read as source text by design_examples, so they ship as files too
datas += [(str(p), "form/exemplars") for p in (ROOT / "form" / "exemplars").glob("*.py") if not p.name.startswith("_")]
datas += [(str(ROOT / "form" / "exemplars" / "LICENSE-CADEvolve"), "form/exemplars")]   # ported exemplars carry their licence
# Form Studio's own licence (AGPL-3.0-or-later) and its design exception, at the bundle root: Settings › About ›
# Licences reads them there (Bridge.licence("FORM"))
datas += [(str(ROOT / n), ".") for n in ("LICENSE", "LICENSE-EXCEPTION.md", "NOTICE")]
# The build stamp (form.release_build): release true only when GitHub Actions builds the tag vX.Y.Z of this very version
# (.github/workflows/app.yml). Only such a bundle sends statistics (form/telemetry.py); a bundle built on a developer's
# computer (scripts/deploy_mac.sh) or from a push to main never does. Written outside the source tree, so no stale
# copy is ever collected.
import json as _json
import os as _os
import tempfile as _tempfile
_stamp_dir = Path(_tempfile.mkdtemp(prefix="form-build-stamp-"))
_release = (_os.environ.get("GITHUB_ACTIONS") == "true" and _os.environ.get("GITHUB_REF_TYPE") == "tag"
            and _os.environ.get("GITHUB_REF_NAME") == f"v{VERSION}"
            and re.fullmatch(r"\d+\.\d+\.\d+", VERSION) is not None)
(_stamp_dir / "build.json").write_text(_json.dumps({"release": _release, "version": VERSION}), encoding="utf-8")
datas += [(str(_stamp_dir / "build.json"), "form")]
# native speed-ups (Rust, built by scripts/build_native.py into .fast/lib): each module that has one looks for it at
# ../.fast/lib beside its own folder, so they go to the same place in the bundle; without them the Python runs
binaries += [(str(p), ".fast/lib") for p in sorted((ROOT / ".fast" / "lib").glob("fa_*"))
             if p.suffix in (".so", ".pyd")]
# the makers' generators read their templates as source text (form/makers), and TRELLIS.2's own Python runs
# trellis_run.py as a file (form/generate)
datas +=[(str(p), "form/makers/templates") for p in (ROOT / "form" / "makers" / "templates").glob("*.py")]
datas += [(str(ROOT / "form" / "generate" / "trellis_run.py"), "form/generate")]

# Qt modules the interface does not use; leaving them out halves the download
# (QtPdf stays: the drawing check reads a person's PDF drawing with it, form/drawing/qtpaint.py)
EXCLUDE = ["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.QtPdfWidgets",
           "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtGraphs", "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
           "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtPositioning", "PySide6.QtLocation",
           "PySide6.QtWebSockets", "PySide6.QtWebChannel", "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtSql", "PySide6.QtTest",
           "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput", "PySide6.Qt3DExtras",
           "PySide6.QtQuick3DPhysics", "PySide6.QtSpatialAudio", "PySide6.QtTextToSpeech", "PySide6.QtHttpServer", "PySide6.QtStateMachine",
           "tkinter", "pytest",      # build123d imports IPython at load: keep it
           "trimesh", *CADFIT_ONLY]  # only CADFit's opt-in search imports these (see CADFIT_ONLY above)

a = Analysis([str(ROOT / "packaging" / "entry.py")], pathex=[str(ROOT)], binaries=binaries, datas=datas,
             hiddenimports=hidden, excludes=EXCLUDE, noarchive=False)
if sys.platform == "win32":     # the MSVC runtime, always (packaging/winruntime.py): without it nothing starts
    sys.path.insert(0, str(ROOT / "packaging"))
    from winruntime import missing_runtime
    a.binaries += missing_runtime(a.binaries)
pyz = PYZ(a.pure)
icon = str(ROOT / "form" / "app" / "assets" / ("icon.icns" if sys.platform == "darwin" else "icon.ico"))
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="FORM", console=False, icon=icon,
          disable_windowed_traceback=False, argv_emulation=False, target_arch=None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="FORM")
if sys.platform == "darwin":
    app = BUNDLE(coll, name="Form Studio.app", icon=icon, bundle_identifier="net.form-studio.app",
                 info_plist={"CFBundleName": "Form Studio", "CFBundleDisplayName": "Form Studio",
                             # macOS wants digits in the short version; -dev stays in the build number
                             "CFBundleShortVersionString": VERSION.split("-")[0], "CFBundleVersion": VERSION,
                             "NSHighResolutionCapable": True,
                             "LSMinimumSystemVersion": "12.0", "NSRequiresAquaSystemAppearance": False})
