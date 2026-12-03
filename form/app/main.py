"""FORM desktop app: a native Qt Quick interface over the same engine the MCP server and CLI use.

    form app                      open the app
    form app --check              load every screen once and report QML errors (CI, development)
    form app --shot out.png       render a screenshot and quit (see --project, --stage, --size, --wait, --eval)
    form app --tree out.json      save the visible item tree as JSON and quit (with or without --shot)
    form app --diagnose           print the startup log's path, versions and graphics backends, and quit
    form app --safe-graphics      draw with Qt Quick's software renderer (no GPU; the 3D view is replaced by sheets)

Every start writes a startup log and shows a native dialog when the start fails (form/app/startup.py); a person's
start is a single instance with a start window from the first second (form/app/launch.py).
"""
from __future__ import annotations

import argparse
import os
import signal
import sys
import threading
from pathlib import Path

from . import startup
from .gpu import display_adapters_windows, note_device, remembered_fallback, software_rendering_windows, window_cpu_drawn

HERE = Path(__file__).resolve().parent


def _engine(cfg):
    """The engine API on a loopback port chosen by the OS, served from this process."""
    from ..server import EngineServer, make_handler
    from ..studio import Studio
    from ..capabilities import migrate_safely
    migrate_safely(cfg)                                  # once: people who already print keep printing
    st = Studio(cfg)
    httpd = EngineServer(("127.0.0.1", 0), make_handler(st))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True, name="form-engine").start()

    def warm():
        try:
            st.kernel_id()
        except Exception:
            return                   # reported on the first real kernel call
        try:                         # then the rest of the pool, so an interactive call never waits for a worker to start
            if hasattr(st.kernel, "warm"):
                st.kernel.warm()
        except Exception:
            pass
    threading.Thread(target=warm, daemon=True, name="form-kernel-warm").start()
    from ..backup import start_scheduler
    start_scheduler(st)                                  # [backup] enabled: backups on their schedule (form/backup.py)
    return st, httpd


def _reduced_motion() -> bool:
    """The system's "reduce motion" setting, or FORM_REDUCED_MOTION=1/0. The interface reads it once at start through
    Bridge.reducedMotion (Theme.reduced); this copy is for callers that have no Bridge."""
    env = os.environ.get("FORM_REDUCED_MOTION", "").strip().lower()
    if env:
        return env not in ("0", "false", "no", "off")
    try:
        if sys.platform == "darwin":
            import subprocess
            r = subprocess.run(["defaults", "read", "com.apple.universalaccess", "reduceMotion"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=2)
            return r.stdout.strip() == "1"
        if sys.platform == "win32":
            import ctypes
            on = ctypes.c_int(1)
            ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)   # SPI_GETCLIENTAREAANIMATION
            return on.value == 0
    except Exception:
        pass
    return False


def _ghost(win) -> None:
    """Show a development window that nobody sees: fully transparent, deaf to the real pointer and keyboard, never
    focused, never the active app. Everything is set while the window is still hidden, then it is shown once; on a
    Mac its NSWindow is set up too (form/app/macghost.py). Synthetic events from a journey still reach it."""
    from PySide6.QtCore import Qt
    win.setOpacity(0.0)
    win.setFlags(win.flags() | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus
                 | (Qt.WindowType.WindowStaysOnTopHint if sys.platform != "darwin" else Qt.WindowType.Widget))
    if sys.platform == "darwin":
        from . import macghost
        # on the main display, where scripts/check_invisible.py's screen captures can see that nothing shows
        from PySide6.QtGui import QGuiApplication
        main_screen = QGuiApplication.primaryScreen()
        if main_screen is not None:
            g = main_screen.availableGeometry()
            win.setScreen(main_screen)
            # inside the screen's free area: a window larger than a small screen (a CI runner's 1024x768) is
            # placed at its top-left corner rather than past it (AppKit would move and shrink it on its own)
            win.setPosition(g.x() + max(0, min(40, g.width() - win.width())),
                            g.y() + max(0, min(40, g.height() - win.height())))
        win.create()
        macghost.prepare(win)
        win.setVisible(True)
        macghost.order_in(win)
    else:
        win.setVisible(True)
    win.setOpacity(0.0)


FOCUS_SYMBOL = "_ZN22QWindowSystemInterface24handleFocusWindowChangedINS_19SynchronousDeliveryEEEvP7QWindowN2Qt11FocusReasonE"


def _pe_exports(path) -> list[str]:
    """The exported names of a Windows DLL (its PE export table), read from the file."""
    import struct
    data = Path(path).read_bytes()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    n_sec, opt_size = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
    opt = pe + 24
    dirs = opt + (112 if struct.unpack_from("<H", data, opt)[0] == 0x20B else 96)
    exp_rva = struct.unpack_from("<I", data, dirs)[0]
    secs = [struct.unpack_from("<IIII", data, opt + opt_size + 40 * i + 8) for i in range(n_sec)]

    def off(rva):
        for vsize, va, rsize, raw in secs:
            if va <= rva < va + max(vsize, rsize):
                return rva - va + raw
        raise ValueError(rva)
    e = off(exp_rva)
    n_names, names_rva = struct.unpack_from("<I", data, e + 24)[0], struct.unpack_from("<I", data, e + 32)[0]
    out = []
    for i in range(n_names):
        o = off(struct.unpack_from("<I", data, off(names_rva) + 4 * i)[0])
        out.append(data[o:data.index(b"\0", o)].decode("ascii", "replace"))
    return out


def focus_function(lib, path):
    """QWindowSystemInterface::handleFocusWindowChanged<SynchronousDelivery>(QWindow *, Qt::FocusReason) from QtGui:
    its Itanium name (macOS, Linux), or on Windows the MSVC-mangled export that names the same template (looked up in
    the DLL's export table, since the mangling spells the types differently)."""
    try:
        return getattr(lib, FOCUS_SYMBOL)
    except AttributeError:
        pass
    if str(path).lower().endswith(".dll"):
        for name in _pe_exports(path):
            if "handleFocusWindowChanged" in name and "SynchronousDelivery" in name:
                return lib[name]
    return None


def ghost_focus(win) -> bool:
    """Tell Qt this window has the keyboard without asking the system for it (a ghost window never takes it from
    the person at the desk). Qt Quick's Shortcuts fire only in Qt's focus window."""
    import ctypes
    try:
        import shiboken6
        from PySide6 import QtGui
        from PySide6.QtCore import QCoreApplication
        lib = None
        for cand in (Path(QtGui.__file__).parent / "Qt" / "lib" / "QtGui.framework" / "Versions" / "A" / "QtGui",
                     Path(QtGui.__file__).parent / "Qt" / "lib" / "libQt6Gui.so.6",
                     Path(QtGui.__file__).parent / "Qt6Gui.dll"):
            if cand.exists():
                lib = ctypes.CDLL(str(cand))
                break
        if lib is None:
            return False
        fn = focus_function(lib, cand)
        if fn is None:
            return False
        fn.argtypes, fn.restype = [ctypes.c_void_p, ctypes.c_int], None
        fn(shiboken6.getCppPointer(win)[0], 7)          # Qt::OtherFocusReason
        QCoreApplication.processEvents()
        return True
    except Exception:
        return False


def _offscreen(env) -> bool:
    return env.get("QT_QPA_PLATFORM") in ("offscreen", "minimal")


def refuses_window(dev: bool, env, os_name: str) -> bool:
    """A development run (--shot, --check, --tree, --uitest) on a Windows desktop opens no window there: it runs in the
    Linux container instead, unless FORM_UI_HOST=1 (CI runners: their desktop is nobody's). Offscreen shows nothing."""
    return dev and os_name == "nt" and env.get("FORM_UI_HOST") != "1" and not _offscreen(env)


def quiet_statistics(dev: bool, env) -> None:
    """A development run (--shot, --check, --tree, --uitest), also one started by hand on a developer's machine,
    never sends statistics or the daily count: no daily thread, and no endpoint (FORM_STATS_ENDPOINT=off; a journey's
    own address on this computer is kept). The app a person opens is left as it is."""
    if not dev:
        return
    from ..telemetry import local_url
    env["FORM_NO_STATS_THREAD"] = "1"
    if not local_url(env.get("FORM_STATS_ENDPOINT", "")):
        env["FORM_STATS_ENDPOINT"] = "off"


def ghost_window(dev: bool, env, platform: str) -> bool:
    """Whether the window is the unseen development window (_ghost): only for development runs, never for the app a
    person opens. The default on a Mac (the owner's desk, and the nightly macOS journeys); elsewhere only with
    FORM_WINDOW_GHOST=1, so Linux and Windows CI runners (FORM_UI_HOST=1) show a real window on their own desktop.
    FORM_WINDOW_SHOW=1 always shows it; Qt's offscreen platform has no window to hide."""
    if not dev or env.get("FORM_WINDOW_SHOW") == "1" or _offscreen(env):
        return False
    return platform == "darwin" or env.get("FORM_WINDOW_GHOST") == "1"


def _watch_use(win, data_dir, t_start: float, t_loaded: float) -> dict:
    """How this run goes, for the local log (form/usage_app.py) and the problem reports (form/crash.py): start time and
    the delay to the first frame, the GPU's vendor class, cores and RAM, the interface language, frame times per
    screen, the session's length and peak memory, and a watchdog that notices when the main thread stops answering.
    Nothing here leaves the computer unless the person shares statistics. Returns {"end": call at quit}."""
    import time
    from PySide6.QtCore import QLocale, QTimer
    from .. import crash, usage_app
    frames = usage_app.Frames()
    win.frameSwapped.connect(frames.swapped)              # queued to this thread: the render thread never waits on Python

    def first():
        win.frameSwapped.disconnect(first)
        usage_app.record("start", ms=int((t_loaded - t_start) * 1000), ms2=int((time.time() - t_start) * 1000),
                         data_dir=data_dir)
        usage_app.funnel("app_started", data_dir)
        vendor, name, software = 0, "", False
        try:
            rhi = win.rhi()
            if rhi is not None:
                info = rhi.driverInfo()
                vendor, name = int(info.vendorId), str(info.deviceName)
                software = "Cpu" in str(info.deviceType)
        except Exception:                                # noqa: BLE001 - no renderer info: from the system
            pass
        if not name and not vendor:
            from .gpu import software_rendering
            software = software_rendering()
        usage_app.hardware(usage_app.gpu_class(vendor, name, software), data_dir)
        langs = QLocale.system().uiLanguages()
        usage_app.language((langs[0] if langs else QLocale.system().name()).replace("_", "-").split("-")[0], data_dir)
    win.frameSwapped.connect(first)
    wd = crash.Watchdog(data_dir=data_dir).start()
    beat = QTimer(win)
    beat.setInterval(1000)
    beat.timeout.connect(wd.beat)
    beat.start()
    flush = QTimer(win)
    flush.setInterval(15 * 60 * 1000)                    # frame times every quarter of an hour, then at the end
    flush.timeout.connect(lambda: frames.flush(data_dir))
    flush.start()

    def end():
        wd.stop()
        frames.flush(data_dir)
        usage_app.record("session", ms=int((time.time() - t_start) * 1000), data_dir=data_dir)
        mb = usage_app.peak_memory_mb()
        if mb:
            usage_app.record("memory", mb=mb, data_dir=data_dir)
    return {"end": end, "frames": frames, "watchdog": wd}


def _watch_start(win, slog, starting, instance, safe: bool, dev: bool, argv, crash_native, app) -> None:
    """Until the window draws: close the start window on its first frame, bring it forward for a later start, and
    when it does not draw (a scene graph error, or no frame FIRST_FRAME_S after the interface loaded) start once more
    in safe graphics, remembered for the next start. A window still missing after NO_WINDOW_S is reported."""
    import threading
    import time
    from PySide6.QtCore import QSettings, QTimer
    from PySide6.QtGui import QWindow
    from . import launch
    drawn = threading.Event()
    state = {"fell_back": False}

    def first_frame():
        if drawn.is_set():
            return
        drawn.set()
        if starting is not None:
            starting.close()
        slog.ready(crash_native)
        if safe and os.environ.get("FORM_STARTUP_RETRY") == "1":
            QSettings().setValue(startup.SAFE_KEY, "1")     # the safe start drew: keep it for the next one
    win.frameSwapped.connect(first_frame)
    if instance is not None:
        instance.on_activate = lambda: launch.bring_to_front(win)
        if instance.pending:
            launch.bring_to_front(win)

    def fall_back(why: str):
        if drawn.is_set() or state["fell_back"]:
            return
        state["fell_back"] = True
        slog.phase(f"graphics failed: {why}")
        if not startup.should_fall_back(safe, dev):
            if not dev:
                startup.fail(f"Form Studio's window could not be drawn ({why}).", dev=dev)
            return
        QSettings().setValue(startup.SAFE_KEY, "1")
        if instance is not None:
            instance.close()                            # the new start must not hand over to this one
        slog.phase("starting again with --safe-graphics")
        if startup.relaunch(argv):
            app.exit(0)
        else:
            startup.fail("Form Studio could not start again in safe graphics.", dev=dev)
    win.sceneGraphError.connect(lambda _err, msg: fall_back(f"scene graph error: {msg}"))

    def no_frame():
        if not drawn.is_set() and win.visibility() != QWindow.Visibility.Minimized:
            fall_back(f"no frame {startup.FIRST_FRAME_S:.0f} s after the interface loaded")
    if not dev:
        QTimer.singleShot(int(startup.FIRST_FRAME_S * 1000), no_frame)

        def late():                                     # a thread: still answers when the main thread is stuck
            if drawn.wait(max(1.0, startup.NO_WINDOW_S - (time.time() - slog.t0))) or state["fell_back"]:
                return
            slog.dump_stacks(f"no window {startup.NO_WINDOW_S:.0f} s after the start")
            startup.fail(f"Form Studio has not shown its window after {startup.NO_WINDOW_S:.0f} seconds.", dev=dev)
        threading.Thread(target=late, daemon=True, name="form-start-watch").start()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="form app", description="Form Studio desktop app")
    ap.add_argument("--check", action="store_true", help="load the interface, report QML errors, quit")
    ap.add_argument("--shot", metavar="PNG", help="save a screenshot and quit")
    ap.add_argument("--tree", metavar="JSON", help="save the visible item tree as JSON (with or instead of --shot) and quit")
    ap.add_argument("--project", help="open this project id")
    ap.add_argument("--stage", choices=["brief", "shape", "fit", "prove", "release", "document"])
    ap.add_argument("--size", default="1440x900")
    ap.add_argument("--wait", type=int, default=2600, help="ms to wait before --shot")
    ap.add_argument("--eval", dest="js", help="QML/JS expression run in Main.qml before --shot (development)")
    ap.add_argument("--after", type=int, default=900, help="ms between --eval and the screenshot")
    ap.add_argument("--uitest", metavar="SCRIPT", help="drive the window with real input events from a journey "
                    "script (file.py or file.py::function), then quit; see form/app/uitest.py")
    ap.add_argument("--safe-graphics", action="store_true", help="draw without the GPU (Qt Quick's software renderer)")
    ap.add_argument("--gpu-graphics", action="store_true", help="draw on the GPU again after a safe-graphics start")
    ap.add_argument("--diagnose", action="store_true", help="print the startup log, versions and graphics backends")
    ap.add_argument("--version", action="store_true", help="print the version and quit")
    argv = list(sys.argv[1:] if argv is None else argv)
    args = ap.parse_args(argv)
    if args.version:
        print(startup.version_text())
        return 0
    if args.diagnose:
        report = startup.diagnose()
        print(report)
        out = os.environ.get("FORM_DIAGNOSE_OUT")       # a windowed build may have no console: also to a file
        if out:
            Path(out).write_text(report + "\n", encoding="utf-8")
        return 0
    dev = bool(args.shot or args.check or args.tree or args.uitest)
    slog = startup.begin("startup", argv)
    quiet_statistics(dev, os.environ)        # before anything reads the endpoint: a run by hand sends nothing either
    # A screenshot, a check or a journey is development work at a desk someone is working at. On a Mac its window is
    # invisible by default (ghost mode, form/app/macghost.py: drawn by the GPU, never seen, never the active app);
    # FORM_WINDOW_SHOW=1 shows it. On Windows there is no invisible window yet: there it runs in the Linux container
    # (scripts/ui_headless.sh) unless FORM_UI_HOST=1, which CI runners set (their desktop is nobody's). Qt's offscreen
    # platform shows no window at all (the unit tests that load a screen use it).
    if refuses_window(dev, os.environ, os.name):
        print("form app: --shot, --check, --tree and --uitest never open a window on this desktop. Run journeys in "
              "the Linux container: scripts/ui_headless.sh <journey> (screenshots: scripts/ui_headless.sh --shots "
              "<journey>). FORM_UI_HOST=1 allows a window here (CI runners only).", file=sys.stderr)
        return 3

    try:
        from PySide6.QtCore import QCoreApplication, QSettings, Qt, QTimer, QUrl
        from PySide6.QtGui import QFontDatabase, QGuiApplication, QIcon
    except ImportError:
        print("The desktop app needs Qt. Install it with:\n\n    uv tool install --force 'form-studio[app]'\n\n"
              "or, in a checkout:  pip install PySide6", file=sys.stderr)
        return 2
    from PySide6.QtCore import qVersion
    slog.phase("qt imported", qt=qVersion())

    from .. import config, shown_version
    from . import launch

    cfg = config.load()
    import time as _time
    t_start = _time.time()
    from .. import crash, usage_app
    data_dir = cfg["data"]["dir"]
    crash.install("app", data_dir)          # problem reports (form/crash.py): kept here, sent only with a yes
    QCoreApplication.setOrganizationName("FORM")
    QCoreApplication.setApplicationName("FORM")             # the settings store key: keep, or saved window state is lost
    QGuiApplication.setApplicationDisplayName("Form Studio")
    if args.uitest:
        from . import uitest
        uitest.prepare(cfg)          # its own window settings; a stand-in agent when $FORM_UITEST_AGENT is set
    QCoreApplication.setApplicationVersion(shown_version())   # plain X.Y.Z: one release line
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    # Ghost mode (development: screenshots, checks and journeys on a desk someone is working at): the real window,
    # rendered by the real GPU path, but never seen and never given the keyboard, the pointer or the front. The
    # default on a Mac; FORM_WINDOW_GHOST=1 elsewhere; FORM_WINDOW_SHOW=1 always shows the window. See _ghost().
    ghost = ghost_window(dev, os.environ, sys.platform)
    if ghost:
        os.environ["QT_MAC_DISABLE_FOREGROUND_APPLICATION_TRANSFORM"] = "1"      # no Dock icon, never the active app
        os.environ["FORM_WINDOW_GHOST"] = "1"                                     # the journey driver reads it (uitest.py)
    else:
        os.environ.pop("FORM_WINDOW_GHOST", None)
    adapters = display_adapters_windows() if sys.platform == "win32" else []
    # graphics: Qt's default (Direct3D 11 on Windows, Metal on a Mac, OpenGL on Linux), or the safe software renderer
    # when asked, remembered from a start that did not draw, or after a start that crashed before its window drew
    safe, why = startup.graphics_choice(args.safe_graphics, args.gpu_graphics,
                                        not dev and str(QSettings().value(startup.SAFE_KEY, "") or "") == "1",
                                        # a Mac always has Metal: a crash there is not the graphics driver
                                        not dev and sys.platform != "darwin"
                                        and startup.previous_start_crashed(startup.log_dir(), slog.path))
    if args.gpu_graphics:
        QSettings().remove(startup.SAFE_KEY)
    if safe:
        startup.apply_safe_graphics()
    slog.phase("graphics", mode="software" if safe else "default",
               backend=os.environ.get("QT_QUICK_BACKEND") or os.environ.get("QSG_RHI_BACKEND") or "qt default",
               why=why, adapters=adapters or "-")
    if sys.platform == "win32" and remembered_fallback(QSettings(), adapters):
        os.environ.setdefault("FORM_CPU_DRAWN", "1")        # Qt's renderer fell back to the CPU here last time (gpu.py)
    if sys.platform == "win32" and software_rendering_windows(os.environ, adapters):
        # no GPU: frames take 200 to 800 ms and Qt Quick's threaded loop steps animations one display refresh per
        # frame drawn, so a 180 ms fade took seconds. Wall-clock animations there; a GPU keeps vsync-driven ones.
        os.environ.setdefault("QSG_USE_SIMPLE_ANIMATION_DRIVER", "1")
    launch.set_app_id()                     # Windows: the taskbar entry is Form Studio's, before any window exists
    app = QGuiApplication(sys.argv[:1])
    slog.phase("application created")
    instance = None
    if launch.single_instance_wanted(dev):
        name = launch.instance_name(data_dir)
        # already running: its window comes to the front and this start ends (a safe-graphics retry never hands over)
        if os.environ.get("FORM_STARTUP_RETRY") != "1" and launch.hand_over(name):
            slog.phase("another Form Studio is running: brought it to the front")
            slog.close(0)
            return 0
        instance = launch.Instance(name)
    starting = None
    if not dev and not ghost and not _offscreen(os.environ):
        starting = launch.start_window(HERE / "assets" / "icon-256.png")
        app.processEvents()
        slog.phase("start window shown")
    crash.install_qt(data_dir)              # Qt's critical and fatal messages (the text is never kept)
    crash_native = crash._native_file[0]    # faulthandler's file for problem reports, if kept: back to it once drawn
    slog.arm_faulthandler()                 # until the window draws, a hard crash goes into the startup log
    from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterSingletonInstance
    from PySide6.QtQuick import QQuickWindow
    from . import codesyntax, geometry, resultgeo  # noqa: F401  (register the FormNative QML types)
    from .bridge import Bridge
    slog.phase("interface modules imported")
    if ghost and sys.platform == "darwin":
        from . import macghost
        macghost.background_only()
        QTimer.singleShot(0, macghost.background_only)     # again once launched: Qt may set the policy then
    # Qt's own cursor flash is off: every field draws its cursor with Caret.qml, which blinks two steps a cycle and
    # only in the active window. Qt's flash timer kept running under that delegate and redrew the window on each of
    # its own toggles too (twice the frames of the caret alone, tests/journeys/stage_idle.py).
    app.styleHints().setCursorFlashTime(0)
    # the app icon (brand/build.py) in every size it ships in, so the dock, the taskbar and the title bar each pick a sharp one
    # (macOS: Apple's icon grid; Windows: the rounded-square tiles of icon.ico; Linux: the hicolor silhouette)
    icon = QIcon()
    if sys.platform == "win32":
        files = [HERE / "assets" / "icon.ico"]            # the taskbar's own sizes first, then the PNG tiles
        files += [HERE / "assets" / "windows" / f"icon-{px}.png" for px in (256, 64, 48, 40, 32, 24, 20, 16)]
    elif sys.platform.startswith("linux"):
        files = [HERE / "assets" / "linux" / "hicolor" / f"{px}x{px}" / "apps" / "form-studio.png"
                 for px in (512, 256, 128, 64, 48, 32, 24, 22, 16)]
    else:
        files = [HERE / "assets" / n for n in ("icon.png", "icon-512.png", "icon-256.png", "icon-128.png", "icon-64.png",
                                               "icon-32.png", "icon-16.png")]
    for f in files:
        icon.addFile(str(f))
    app.setWindowIcon(icon)
    # Tab reaches every control, not only text fields (macOS limits it to text fields unless "Keyboard navigation"
    # is on in System Settings). Sheets rely on this to keep the keyboard inside them.
    app.styleHints().setTabFocusBehavior(Qt.TabFocusBehavior.TabFocusAllControls)
    for f in ("Geist.ttf", "InstrumentSans.ttf", "GeistMono.ttf", "lucide.ttf"):
        QFontDatabase.addApplicationFont(str(HERE / "assets" / "fonts" / f))

    if starting is not None:
        starting.setIcon(icon)
    st, httpd = _engine(cfg)
    slog.phase("engine started")
    if starting is not None:
        app.processEvents()                 # the start window answers the system between the slow steps
    # agents this app starts (and their MCP servers) hand long background work, such as design refinement, to this
    # engine, which outlives an agent's turn (form/refine/jobs.py)
    os.environ["FORM_ENGINE_URL"] = f"http://127.0.0.1:{httpd.server_address[1]}"
    bridge = Bridge("127.0.0.1", httpd.server_address[1], cfg["data"]["dir"], shown_version())
    bridge.under_test = bool(args.uitest)
    qmlRegisterSingletonInstance(Bridge, "FormNative", 1, 0, "Bridge", bridge)
    app.styleHints().colorSchemeChanged.connect(lambda *_: bridge.systemDarkChanged.emit())   # "Match the system" follows it live

    engine = QQmlApplicationEngine()
    errors: list[str] = []
    engine.warnings.connect(lambda ws: errors.extend(w.toString() for w in ws))
    engine.addImportPath(str(HERE / "qml"))
    w, h = (int(x) for x in args.size.lower().split("x"))
    initial = {"startProject": args.project or "", "startStage": args.stage or "",
               "headless": bool(args.shot or args.check or args.tree), "width": w, "height": h}
    if ghost:
        initial["opacity"] = 0.0
        initial["visible"] = False          # set up while hidden, then shown once (a flag change on a shown window
                                            # makes a new native window, which is what flashed)
    engine.setInitialProperties(initial)
    engine.load(QUrl.fromLocalFile(str(HERE / "qml" / "Main.qml")))
    slog.phase("interface loaded", errors=len(errors))
    code = {"rc": 0}

    def finish(rc: int):
        code["rc"] = rc
        app.quit()

    if not engine.rootObjects():
        print("Form Studio could not load its interface:", *errors, sep="\n  ", file=sys.stderr)
        for e in errors:
            slog.line(f"QML: {e}")
        if starting is not None:
            starting.close()
        startup.fail("Form Studio could not load its interface.", dev=dev)
        httpd.shutdown(); st.stop_jobs(); st.kernel.shutdown()
        return 1
    win: QQuickWindow = engine.rootObjects()[0]
    _watch_start(win, slog, starting, instance, safe, dev, argv, crash_native, app)
    from .incubate import install as install_incubator
    incubator = install_incubator(engine, win)       # asynchronous screens are built in a few frames (incubate.py)  # noqa: F841
    bridge.watch_keys(win)
    if sys.platform == "win32":
        # once the window has drawn: did Qt's renderer get the GPU? A fallback to the CPU is kept for the next start,
        # whose animations then run on the clock (gpu.py note_device)
        def _device():
            win.frameSwapped.disconnect(_device)
            cpu = window_cpu_drawn(win)
            if cpu is not None:
                note_device(cpu, QSettings(), adapters)
        win.frameSwapped.connect(_device)
    if ghost:
        _ghost(win)
    use = _watch_use(win, data_dir, t_start, _time.time())

    if args.check or args.shot or args.tree:
        def done():
            if args.js:
                from PySide6.QtQml import QQmlExpression
                from PySide6.QtQml import QQmlEngine
                ex = QQmlExpression(QQmlEngine.contextForObject(win), win, args.js)
                ex.evaluate()
                if ex.hasError():
                    errors.append("--eval: " + ex.error().toString())
            def snap():
                if args.shot:
                    from .uitest import grab_window          # between frames, on an exposed window (never a crash)
                    img = grab_window(win)
                    if img.isNull():
                        errors.append("--shot: the window could not be grabbed (not exposed)")
                    else:
                        img.save(args.shot)
                if args.tree:
                    try:
                        from .uitest import write_tree
                        write_tree(win, args.tree)
                    except Exception as e:           # noqa: BLE001 - reported like a QML problem
                        errors.append(f"--tree: {type(e).__name__}: {e}")
                bad = [e for e in errors if "Binding loop" not in e]
                try:
                    kernel = st.kernel_id()          # the CAD kernel answers: the engine really works in this build
                except Exception as e:
                    kernel, bad = "", bad + [f"CAD kernel did not start: {e}"]
                lines = [f"QML: {e}" for e in bad] + [f"kernel: {kernel}" if kernel else "kernel: not running",
                         f"ok: {len(bad)} warning(s)" + (f", saved {args.shot}" if args.shot else "")
                         + (f", tree {args.tree}" if args.tree else "")]
                # A windowed Windows build has no console, so the result is also written to a file when asked.
                out = os.environ.get("FORM_CHECK_OUT")
                if out:
                    Path(out).write_text("\n".join(lines) + "\n", encoding="utf-8")
                for line in lines:
                    try:
                        print(line, file=sys.stderr if line.startswith("QML:") else sys.stdout)
                    except Exception:
                        pass
                finish(1 if (args.check and bad) else 0)
            QTimer.singleShot(args.after if args.js else 0, snap)
        QTimer.singleShot(args.wait, done)

    if args.uitest:
        QTimer.singleShot(200, lambda: uitest.run_script(app, engine, win, st, bridge, args.uitest, errors, finish))

    signal.signal(signal.SIGINT, lambda *_: app.quit())
    tick = QTimer(); tick.start(250); tick.timeout.connect(lambda: None)     # let Python see Ctrl+C
    app.exec()
    from .. import appupdate
    # closing to put an update in place: the helper is waiting for this process to end. End its child processes now
    # (they would hold the app folder on Windows) and make sure the process ends within seconds, whatever still runs.
    appupdate.exit_guard()
    slog.close(code["rc"])
    use["end"]()
    httpd.shutdown()
    if getattr(st, "chat", None) is not None:        # end agent runs and their tool servers with the app
        st.chat.shutdown(5.0 if appupdate.restarting() else 15.0)
    st.stop_jobs()                                   # running jobs end as cancelled, not as a kernel crash
    st.kernel.shutdown()                             # for good: a job still running in a thread starts no worker again
    appupdate.finish_exit(code["rc"])                # an update waits: end now, no interpreter clean-up in the way
    return code["rc"]


if __name__ == "__main__":
    raise SystemExit(main())
