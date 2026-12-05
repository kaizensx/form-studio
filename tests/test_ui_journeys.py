"""The desktop app, used the way a person uses it: every journey in tests/journeys/ runs in the real window with
real synthetic mouse and key events (form/app/uitest.py) and asserts outcomes in the engine.

Skipped when PySide6 or a display is missing, or with FORM_SKIP_UI=1. Each journey gets its own process, data
folder, window settings and a stand-in agent CLI; nothing here calls a model or the network.

    python -m unittest tests.test_ui_journeys                 # all of them (a few minutes)
    python -m unittest tests.test_ui_journeys.Journeys.test_design
    FORM_UI_SHOTS=.dev/uitest python -m unittest ...          # keep the screenshots
"""
import shutil
import contextlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
JOURNEYS = HERE / "journeys"


HOST_REFUSAL = ("interface journeys never open a window on this desktop: run them in the Linux container with "
                "scripts/ui_headless.sh (for example: scripts/ui_headless.sh home). FORM_UI_HOST=1 allows a window here; "
                "only CI runners, whose desktop is nobody's, set it.")


def _desktop_refused() -> bool:
    """A developer's PC: a journey's window would appear on a desk someone is working at (docs/WORKFLOW.md). A Mac
    runs it in an invisible window (form/app/macghost.py), unless FORM_WINDOW_SHOW=1 asks to see it."""
    return os.name == "nt" and os.environ.get("FORM_UI_HOST") != "1"


def _why_not() -> str:
    if os.environ.get("FORM_SKIP_UI") == "1":
        return "FORM_SKIP_UI=1"
    if importlib.util.find_spec("PySide6") is None:
        return "PySide6 is not installed"
    if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return "no display"
    if os.environ.get("CI") and os.environ.get("FORM_UI_TESTS") != "1":
        return "CI without FORM_UI_TESTS=1"
    return ""


_SPEED: list[float] = []


def _speed() -> float:
    """How many times slower than the reference machine this one is (tests/machine.py), measured once; 1.0 when the
    kernel is not there to measure with."""
    if not _SPEED:
        try:
            sys.path.insert(0, str(HERE))
            import machine
            _SPEED.append(machine.speed())
        except Exception:                                # noqa: BLE001
            _SPEED.append(1.0)
        print(f"interface journeys: machine speed {_SPEED[0]:.2f}", flush=True)
    return _SPEED[0]


def _compact(out: str) -> str:
    """The journey's output with each QML warning said once (a shader warning repeated per frame filled the 6000
    characters kept and pushed the journey's own failure out of them)."""
    seen, keep = set(), []
    for line in out.splitlines():
        w = line.strip()
        if w.startswith(("file:", "qt.", "QQml")) and ("QML" in w or w.startswith(("qt.", "QQml"))):
            if w in seen:
                continue
            seen.add(w)
        keep.append(line)
    return "\n".join(keep)


def run_journey(script: str, size: str = "1440x900", env_extra: dict | None = None, timeout: int = 900):
    """Run one journey file (or file::function) in its own app process. Returns (returncode, output)."""
    if _desktop_refused():
        raise RuntimeError(HOST_REFUSAL)
    path = JOURNEYS / script.partition("::")[0]
    mode = "fresh"
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("DATA ="):
            mode = line.split("=", 1)[1].strip().strip("\"'")
    # the journey's folder (its data, settings, saved files and every temp folder its processes make) is removed
    # when it ends; FORM_UI_KEEP=1 keeps it and says where
    keep = os.environ.get("FORM_UI_KEEP") == "1"
    with (contextlib.nullcontext(tempfile.mkdtemp(prefix="form-ui-")) if keep
          else tempfile.TemporaryDirectory(prefix="form-ui-", ignore_cleanup_errors=True)) as tmp:
        data = Path(tmp) / "data"
        data.mkdir()
        (Path(tmp) / "tmp").mkdir()
        (Path(tmp) / "home").mkdir()
        if mode != "empty":          # setup already seen: the journey starts on Home, not on the first-run screen
            (data / ".form-setup.json").write_text(json.dumps({"ts": 1, "version": "test", "how": "done"}), encoding="utf-8")
        env = dict(os.environ, FORM_DATA=str(data), FORM_CONFIG=str(Path(tmp) / "studio.toml"), FORM_NO_UPDATE_CHECK="1",
                   FORM_UITEST_AGENT=str(HERE / "fixtures" / "fake_agent.py"), FORM_UITEST_TMP=tmp,
                   # a slicer, CAD app or viewer the app opens for the person is recorded, never opened (no window of
                   # another program on the screen, none left running on a runner: every_action opened PrusaSlicer four
                   # times on Windows, 12-04). A journey that sets FORM_FAKE_LAUNCH="" opens them for real; their pids
                   # are said here (form/procs.launch_detached) and they are closed when it ends (_close_launched)
                   FORM_FAKE_LAUNCH=str(Path(tmp) / "launch.jsonl"),
                   FORM_LAUNCHED_LOG=str(Path(tmp) / "launched.txt"),
                   FORM_SECRETS=str(Path(tmp) / "secrets.json"),          # never the user's own agent keys
                   # never the MCP settings of the apps on this computer (Cursor, Claude Desktop, Claude Code…): the
                   # Agents page lists them as Connected apps, and a test must not show or change the person's own
                   FORM_APPS_HOME=str(Path(tmp) / "home"),
                   FORM_NO_AUTO_SETUP="1",                                 # first start never installs for real in a test
                   FORM_PROVIDERS_OFFLINE="1",                             # a test key is never sent to a real model provider
                   # never the statistics service: no daily count, batch, tuning fetch or delete request from a test
                   # (form/telemetry.py endpoint(): an address that is not HTTPS is no address)
                   FORM_STATS_ENDPOINT="off", FORM_NO_STATS_THREAD="1",
                   FORM_UITEST_OUT=os.environ.get("FORM_UI_SHOTS") or str(Path(tmp) / "shots"), FORM_REDUCED_MOTION="0",
                   FORM_REFINE="off",          # design refinement only in the journeys about it (env_extra FORM_REFINE="")
                   PYTHONIOENCODING="utf-8",   # a journey prints → and °: on Windows a pipe is cp1252 otherwise
                   TMPDIR=str(Path(tmp) / "tmp"), TEMP=str(Path(tmp) / "tmp"), TMP=str(Path(tmp) / "tmp"))
        if os.environ.get("FORM_UI_STUDIO_TOML"):      # CI: a studio.toml that pins a slicer and presets for every journey
            (Path(tmp) / "studio.toml").write_text(Path(os.environ["FORM_UI_STUDIO_TOML"]).read_text(encoding="utf-8"), encoding="utf-8")
        env.update(env_extra or {})
        env.setdefault("FORM_UITEST_SLOW", f"{_speed():.2f}")      # the waits follow the machine (form/app/uitest.py)
        # the app's own watchdog ends a journey that hangs and prints every thread's stack; it goes first, so the
        # stacks are in the output
        env.setdefault("FORM_UITEST_WATCHDOG", str(max(60, timeout - 60)))
        sys.path.insert(0, str(ROOT))
        from form import fsutil
        try:
            r = subprocess.run([sys.executable, "-m", "form.app", "--uitest", str(JOURNEYS / script), "--size", size],
                               cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=timeout)
            rc, out = r.returncode, r.stdout + r.stderr
        except subprocess.TimeoutExpired as e:

            def text(x):
                return x.decode("utf-8", "replace") if isinstance(x, bytes) else (x or "")
            rc, out = -1, text(e.stdout) + text(e.stderr) + f"\nThe journey did not end in {timeout} s and was stopped."
        _close_launched(Path(tmp) / "launched.txt")
        if keep:
            out += f"\nKept the journey's folder: {tmp}"
        else:
            held = []
            for folder in (data, Path(tmp) / "tmp"):
                try:
                    fsutil.rmtree(folder, 20)    # retried: on Windows a folder frees a moment after the last process in it ends
                except OSError as e:
                    held.append(f"{folder}: {e}")
            if held:
                # a process the app started outlived it and keeps working in the journey's folder: a failure of its
                # own, said with the journey's output and what holds the folder (it raised before, and the output of
                # a 40-minute journey was lost: every_action on Windows, 12-03)
                rc = rc or 1
                out = (_compact(out)[-4000:] + "\nThe journey's folder was still in use 20 s after the app ended:\n  "
                       + "\n  ".join(held) + _holders(tmp))
        return rc, _compact(out)[-6000:]


def _close_launched(log: Path) -> None:
    """Close the programs the journey's app opened for the person (FORM_LAUNCHED_LOG: a slicer opened with "Open in
    slicer" stays open after the app, as it should for a person; on a runner four of them were left running)."""
    try:
        pids = {int(x) for x in log.read_text(encoding="utf-8").split() if x.strip().isdigit()}
    except OSError:
        return
    sys.path.insert(0, str(ROOT))
    from form.procs import pid_alive
    for pid in pids:
        if not pid_alive(pid):
            continue
        try:
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
            else:
                import signal
                try:
                    os.killpg(pid, signal.SIGTERM)       # launch_detached: a session of its own, the pid is the group
                except (ProcessLookupError, PermissionError):
                    os.kill(pid, signal.SIGTERM)
        except (OSError, subprocess.SubprocessError):
            pass


def _holders(folder) -> str:
    """The processes whose working folder, open files or command line are inside `folder` (psutil, when installed)."""
    try:
        import psutil
    except ImportError:
        return "\n  (install psutil to see which process holds it)"
    root, lines = os.path.normcase(os.path.realpath(folder)), []
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            where = []
            try:
                if os.path.normcase(os.path.realpath(p.cwd())).startswith(root):
                    where.append("working folder")
            except (psutil.Error, OSError):
                pass
            try:
                if any(os.path.normcase(os.path.realpath(f.path)).startswith(root) for f in p.open_files()):
                    where.append("open files")
            except (psutil.Error, OSError):
                pass
            if any(root in os.path.normcase(a) for a in (p.info.get("cmdline") or [])):
                where.append("command line")
            if where:
                lines.append(f"pid {p.pid} {p.info.get('name')} ({', '.join(where)}): {' '.join(p.info.get('cmdline') or [])[:300]}")
        except psutil.Error:
            continue
    return ("\n  held by:\n    " + "\n    ".join(lines)) if lines else "\n  no process found holding it"


@unittest.skipIf(_why_not(), _why_not())
class Journeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if _desktop_refused():
            raise unittest.SkipTest(HOST_REFUSAL) if os.environ.get("FORM_UI_TESTS") != "1" else RuntimeError(HOST_REFUSAL)

    def journey(self, script, **kw):
        if os.environ.get("FORM_UI_SHOTS") and os.environ.get("FORM_UI_SHOTS_PER_TEST") == "1":
            # scripts/ui_headless.sh: each test's screenshots in a folder of its own (variants share a script)
            out = Path(os.environ["FORM_UI_SHOTS"]) / self._testMethodName
            out.mkdir(parents=True, exist_ok=True)
            kw["env_extra"] = {"FORM_UITEST_OUT": str(out), **(kw.get("env_extra") or {})}
        rc, out = run_journey(script, **kw)
        if rc != 0:      # now, not only in the summary at the end: a job cut off at its time limit never prints that
            print(f"\n{self._testMethodName}: {script} failed:\n{out}", file=sys.stderr, flush=True)
            # CI runners only (FORM_UI_RETRY=1, .github/workflows/ui.yml): one more run for runner noise, said
            # wherever a person looks ("flaky retry" in the log, the job summary and flaky-retries.txt among the
            # screenshots), the first run's failure screenshots kept. Never for the long journeys (every_action).
            if os.environ.get("FORM_UI_RETRY") == "1" and kw.get("timeout", 900) <= 1800:
                rc2, out2 = run_journey(script, **kw)
                verdict = "passed on the retry" if rc2 == 0 else "failed again"
                first = next((ln for ln in out.splitlines() if "UIError" in ln or ln.startswith("FAIL ")), "")[:300]
                line = f"flaky retry: {self._testMethodName} ({script}) {verdict}; the first run: {first}"
                print("\n" + line, file=sys.stderr, flush=True)
                for path in (os.environ.get("GITHUB_STEP_SUMMARY"),
                             str(Path(os.environ["FORM_UI_SHOTS"]) / "flaky-retries.txt") if os.environ.get("FORM_UI_SHOTS") else None):
                    if path:
                        try:
                            Path(path).parent.mkdir(parents=True, exist_ok=True)
                            with open(path, "a", encoding="utf-8") as fh:
                                fh.write(("- " if path == os.environ.get("GITHUB_STEP_SUMMARY") else "") + line + "\n")
                        except OSError:
                            pass
                rc, out = rc2, (out2 if rc2 != 0 else out)
        self.assertEqual(rc, 0, f"\n{script} failed:\n{out}")

    def test_first_run(self):
        self.journey("first_run.py")

    def test_chat_beside(self):             # the conversation beside the part: a click, Esc, the wheel and its switch leave it; its words select
        self.journey("chat_beside.py")

    def test_sources(self):                 # Sources from the tool log, the plan card, the live line, the hand-edit note, a saved prompt
        self.journey("sources.py")

    def test_home_stage(self):              # Home: centred stage, pedestals with arrows, history opened and folded, the shelf
        self.journey("home_stage.py", size="1600x1000")

    def test_home_stage_windows(self):      # Home as drawn on Windows: the system's own frame, nothing for window buttons in the top row
        self.journey("home_stage.py", size="1600x1000", env_extra={"FORM_UITEST_PLATFORM": "win32"})

    def test_nav_speed(self):               # into a design from Home and Back: the click never holds the window, no long frame gap
        self.journey("nav_speed.py")

    def test_conv_open_speed(self):         # a conversation opened from Home's history: frames, build time, effects alive (conv-open-speed.txt)
        self.journey("conv_open_speed.py")

    def test_workspace_freed(self):         # into a design and Home eight times: the workspace and Home destroyed each time, memory reported (workspace-freed.txt)
        self.journey("workspace_freed.py")

    def test_smooth_slides(self):           # Back and the panes that slide left, frame by frame: the conversation leaves with its design, Home's menu arrives in place
        self.journey("smooth_slides.py")

    def test_smooth_slides_small(self):
        self.journey("smooth_slides.py", size="1100x700", env_extra={"FORM_APPEARANCE": "light"})

    def test_home_stage_linux(self):        # the same on Linux
        self.journey("home_stage.py", size="1600x1000", env_extra={"FORM_UITEST_PLATFORM": "linux"})

    def test_sponsor(self):                 # the Sponsor entries in About and Settings, and the one gentle note after the third export
        self.journey("sponsor.py", size="1600x1000")

    def test_home_stage_narrow(self):       # the same in a 1280 x 800 window: centred on the window, narrower beside the history
        self.journey("home_stage.py", size="1280x800")

    def test_design(self):
        self.journey("design.py")

    def test_signals(self):                 # the detent slider, keys that light, instruments and sound settings, the cross-fade
        self.journey("signals.py")

    def test_lists(self):                   # an empty list's one action, the selection path, Bench rows that glide
        self.journey("lists.py")

    def test_stage_signals(self):           # a familiar object for scale, the edge lamp, the develop sweep, card to sheet
        self.journey("stage_signals.py")

    def test_ideas_more(self):              # reference read with the engine's progress, hatched card, presets, per-message web
        self.journey("ideas_more.py")

    def test_gaps(self):                    # Home with no designs, the hand, previews, the editor grid, tab beacons, depth scale
        self.journey("gaps.py")

    def test_instruments(self):             # pick marks, the instrument cursor, the selection path, toasts with their time
        self.journey("instruments.py")

    def test_direction_i(self):             # four modes, the Overview, Fit as a study, the view cube, the legend strip
        self.journey("direction_i.py")

    def test_direction_i_light(self):       # the same on paper, in a 1280 x 800 window
        self.journey("direction_i.py", size="1280x800", env_extra={"FORM_APPEARANCE": "light"})

    def test_lightdesk(self):               # the room: panes never overlap, the bar and its keys, the cue and the program during a build
        self.journey("lightdesk.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_lightdesk_small(self):         # the smallest window: the same panes, still clear of each other
        self.journey("lightdesk.py", size="1120x700", env_extra={"FORM_APPEARANCE": "dark"})

    def test_lightdesk_light(self):         # the same on paper
        self.journey("lightdesk.py", env_extra={"FORM_APPEARANCE": "light"})

    def test_viewport_tools(self):
        self.journey("tools.py")

    def test_shading(self):                 # wave M: the five presets, X held for X-ray, Space over a draft, before / after, edge width; frame times
        self.journey("shading.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_shading_light(self):           # the same on paper in the smallest window
        self.journey("shading.py", size="1100x700", env_extra={"FORM_APPEARANCE": "light"})

    def test_matcaps(self):                 # wave M: the matcap library under the shading chip, each on the part, idle
        self.journey("matcaps.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_recon_compare(self):           # wave R: every reconstruction route on an imported mesh, side by side with their maps
        self.journey("recon_compare.py", env_extra={"FORM_APPEARANCE": "dark"}, timeout=1200)

    def test_theme_look(self):              # wave W: a theme from three colours with its contrasts, high contrast, standard back
        self.journey("theme_look.py")

    def test_analysis_maps(self):           # wave M: zebra, curvature (three kinds) and draft with its pull and threshold, with their legends
        self.journey("analysis_maps.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_analysis_maps_light(self):
        self.journey("analysis_maps.py", size="1100x700", env_extra={"FORM_APPEARANCE": "light"})

    def test_direct_drag(self):             # wave N: drag a face or a handle, a live preview, one revision on release, a refusal snaps back
        self.journey("direct_drag.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_typed_values(self):            # typing a number while dragging a face: Enter sets exactly it; out of range is refused
        self.journey("typed_values.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_gizmo(self):                   # the move, rotate and scale gizmo: a part's placement and the body's, written as one revision
        self.journey("gizmo.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_gizmo_light(self):
        self.journey("gizmo.py", size="1100x700", env_extra={"FORM_APPEARANCE": "light"})

    def test_joint_handle(self):            # a part dragged along its hinge: that pose becomes its rest, the travel moves the other way
        self.journey("joint_handle.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_hand_repick(self):             # a fillet's edges, a hole's standard and a mirror's plane changed after; the code pane edited
        self.journey("hand_repick.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_hand_repick_light(self):
        self.journey("hand_repick.py", size="1100x700", env_extra={"FORM_APPEARANCE": "light"})

    def test_dim_on_model(self):            # double-click a dimension on the stage, type the size: its parameter is solved and the part rebuilds
        self.journey("dim_on_model.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_viewcube_picks(self):          # the view cube's 26 views: faces, edges and corners, the camera gliding there; clarify selection
        self.journey("viewcube_picks.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_viewcube_picks_light(self):
        self.journey("viewcube_picks.py", size="1100x700", env_extra={"FORM_APPEARANCE": "light"})

    def test_bench_speed(self):             # the Bench sheet: Enter runs the first fitting match, stars, Start, example pictures and sizes
        self.journey("bench_speed.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_bench_speed_light(self):
        self.journey("bench_speed.py", size="1100x700", env_extra={"FORM_APPEARANCE": "light"})

    def test_viewport_stress(self):        # orbit, pan and zoom to extremes with panels toggling: never a black view
        self.journey("viewport_stress.py")

    def test_remodel(self):                 # a faceted solid drawn smooth; Rebuild as editable CAD starts the remodel brief
        self.journey("remodel.py")

    def test_stage_use(self):               # a click into the view leaves the column; the prompt is written in; the caret; Refinement; the tab; the cue's glass; the part stays centred
        self.journey("stage_use.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_stage_use_small(self):         # the same in the smallest window, on paper
        self.journey("stage_use.py", size="1100x700", env_extra={"FORM_APPEARANCE": "light"})

    def test_stage_frame(self):             # a tall part (vase, hook, box with its lid open or pulled apart) stands whole in the free stage over the bar's suggestions
        self.journey("stage_frame.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_stage_frame_mid(self):         # the same in a 1280 x 800 window, on paper
        self.journey("stage_frame.py", size="1280x800", env_extra={"FORM_APPEARANCE": "light"})

    def test_stage_frame_small(self):       # and in the smallest window
        self.journey("stage_frame.py", size="1100x700", env_extra={"FORM_APPEARANCE": "light"})

    def test_designing_stage(self):         # while a design is made: the words in the middle of the free stage; the conversation glides to its column once it outgrows the panel; a long question with every reply in view
        self.journey("designing_stage.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_designing_stage_mid(self):
        self.journey("designing_stage.py", size="1280x800", env_extra={"FORM_APPEARANCE": "light"})

    def test_designing_stage_small(self):   # the smallest window, on paper
        self.journey("designing_stage.py", size="1100x700", env_extra={"FORM_APPEARANCE": "light"})

    def test_hover_layers(self):            # a row's picture beside the pointer: over the conversation menu, inside the window at every edge
        self.journey("hover_layers.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_hover_layers_small(self):
        self.journey("hover_layers.py", size="1100x700", env_extra={"FORM_APPEARANCE": "light"})

    def test_designing_stage_wide(self):    # a wide window: the block is on the stage's middle, not left of it
        self.journey("designing_stage.py", size="2000x1100", env_extra={"FORM_APPEARANCE": "dark"})

    def test_designing_show(self):          # a design being made, act by act: the bench and the brief's envelope, the live plan, the part building under a turning camera, a failed run with Retry
        self.journey("designing_show.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_designing_show_light(self):    # the same on paper, in a 1280 x 800 window
        self.journey("designing_show.py", size="1280x800", env_extra={"FORM_APPEARANCE": "light"})

    def test_designing_show_reduced(self):  # with Reduce Motion: the same acts, the camera still, nothing sweeping
        self.journey("designing_show.py", env_extra={"FORM_APPEARANCE": "dark", "FORM_REDUCED_MOTION": "1"})

    def test_viewport_calm(self):           # orbit, zoom, rebuilds and slider drags never blink; a build grows in by feature
        self.journey("viewport_calm.py")

    def test_viewport_parts_calm(self):     # eight assembled parts: slider drags and orbits never blink; drafts keep the part nodes
        self.journey("viewport_parts_calm.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_viewport_light(self):          # every view, elevation and zoom keeps the part lit; orbit and zoom never flash
        self.journey("viewport_light.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_viewport_light_light(self):    # the same in the light appearance
        self.journey("viewport_light.py", env_extra={"FORM_APPEARANCE": "light"})

    def test_cue_backdrop(self):            # the words over the live part (the cue, the step line) on a veiled pane: legible over a light and a dark part
        self.journey("cue_backdrop.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_cue_backdrop_light(self):
        self.journey("cue_backdrop.py", env_extra={"FORM_APPEARANCE": "light"})

    def test_build_stages(self):            # an agent's build is drawn stage by stage before it is saved, then the saved design
        self.journey("build_stages.py")

    def test_refine(self):                  # nothing added after a build; Refine proposes, Apply lands the picked one, undo it, Settings
        self.journey("refine.py", env_extra={"FORM_APPEARANCE": "dark", "FORM_REFINE": ""})

    def test_refine_light(self):            # the same in the light appearance
        self.journey("refine.py", env_extra={"FORM_APPEARANCE": "light", "FORM_REFINE": ""})

    def test_game_asset(self):              # Make it for: Game asset; build in Blender, switch LODs, export for Unreal
        self.journey("game_asset.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_game_asset_light(self):        # the same in the light appearance
        self.journey("game_asset.py", env_extra={"FORM_APPEARANCE": "light"})

    def test_isolation(self):              # another conversation never takes over; concepts in the feed; the printer on top
        self.journey("isolation.py")

    def test_concept_pick(self):           # one picker that fills in; the pick is the conversation's design; Home opens it
        self.journey("concept_pick.py", size="1600x1000")

    def test_bench(self):                  # the Bench: every study, route and document with its state; run, open, stale, palette
        self.journey("bench.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_bench_small_light(self):      # the same in the smallest window, on paper
        self.journey("bench.py", size="1100x700", env_extra={"FORM_APPEARANCE": "light"})

    def test_pro_surfaces(self):           # the compare sheet, the feature property card, the Bench tiles, the tree's rows, the study verdict
        self.journey("pro_surfaces.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_pro_surfaces_light(self):     # the same at 1280 x 800, on paper
        self.journey("pro_surfaces.py", size="1280x800", env_extra={"FORM_APPEARANCE": "light"})

    def test_pro_surfaces_small(self):     # the smallest window, at night: the cards scroll in the pane, one OK each
        self.journey("pro_surfaces.py", size="1100x700", env_extra={"FORM_APPEARANCE": "dark"})

    def test_results(self):                # results drawn on the part: strength, manufacturability, CNC, flat pattern, motion, the sheet
        self.journey("results.py", env_extra={"FORM_APPEARANCE": "dark"}, timeout=1200)

    def test_results_small_light(self):    # the same in the smallest window, on paper
        self.journey("results.py", size="1100x700", env_extra={"FORM_APPEARANCE": "light"}, timeout=1200)

    def test_maker_tools(self):
        self.journey("maker_tools.py")

    def test_catalogue(self):               # the parts catalogue: search, a maker part over its cut, placed; the service preflight
        self.journey("catalogue.py")

    def test_modelling(self):               # the Program by hand: roll back, suppress, rename, depends, moves; a fillet on a picked edge
        self.journey("modelling.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_modelling_light(self):         # the same on paper
        self.journey("modelling.py", env_extra={"FORM_APPEARANCE": "light"})

    def test_modelling_small(self):         # the smallest window: Preview and Add stay in view, pinned at the pane's foot
        self.journey("modelling.py", size="1120x700", env_extra={"FORM_APPEARANCE": "dark"})

    def test_pick_independent(self):        # one click, one part; again: its feature, Tab: the face; a layout lights nothing; a section per operation
        self.journey("pick_independent.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_pick_independent_light(self):  # the same on paper
        self.journey("pick_independent.py", env_extra={"FORM_APPEARANCE": "light"})

    def test_pick_independent_small(self):  # a 1100 px window, dark and light
        self.journey("pick_independent.py", size="1100x720", env_extra={"FORM_APPEARANCE": "dark"})

    def test_pick_independent_small_light(self):
        self.journey("pick_independent.py", size="1100x720", env_extra={"FORM_APPEARANCE": "light"})

    def test_stack_topology(self):          # the tolerance loop and the topology run on the part, from real engine runs
        self.journey("stack_topology.py")

    def test_fronts(self):                  # the orientation front turns the part and writes the pick; the inverse front opens a draft
        self.journey("fronts.py", timeout=1200)

    def test_lattice(self):                 # a lattice drawn inside its region, with its relative density in the strip
        # each kernel worker gives back its caches after a call over 1.5 GB, not 3 GB: the two lattice designs leave
        # 2 to 3 GB of models in each worker, and a 16 GB Linux runner was shut down here with two workers holding them
        self.journey("lattice.py", timeout=1200, env_extra={"FORM_KERNEL_WORKER_MB": "1536"})

    def test_texture(self):                 # a knurl as a feature: one revision, the textured stage, the audit in the Bench
        self.journey("texture.py", timeout=1200)

    def test_scan_check(self):              # a scan on the part coloured by its deviation, the scale, the card with the bump
        self.journey("scan_check.py", timeout=1200)

    def test_stage_idle(self):              # a still workspace draws nothing, active or not, in every mode; the caret alone blinks
        self.journey("stage_idle.py")

    def test_dock_modes(self):              # the dock by mode, the capsule in one place, the modes' keys, idle redraws
        self.journey("dock_modes.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_dock_modes_light(self):        # the same on paper, at 1280 x 800
        self.journey("dock_modes.py", size="1280x800", env_extra={"FORM_APPEARANCE": "light"})

    def test_dock_modes_small(self):        # 1100 x 700: the Design group still ends above the window's foot
        self.journey("dock_modes.py", size="1100x700", env_extra={"FORM_APPEARANCE": "dark"})

    def test_pro_frame(self):               # the labelled ribbon per mode, Hide remembered, the document tabs, the project rail
        self.journey("pro_frame.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_pro_frame_light(self):         # the same on paper, at 1280 x 800
        self.journey("pro_frame.py", size="1280x800", env_extra={"FORM_APPEARANCE": "light"})

    def test_ribbon_fold(self):             # the eye folds the ribbon to a capsule at its row's right end and back, aligned, nothing moves
        self.journey("ribbon_fold.py", size="1600x1000", env_extra={"FORM_APPEARANCE": "dark"})

    def test_ribbon_fold_light(self):
        self.journey("ribbon_fold.py", size="1280x800", env_extra={"FORM_APPEARANCE": "light"})

    def test_stage_space(self):             # the part fills the free stage, in Design and in Check with a result, at 1440, 1280 and 1100
        self.journey("stage_space.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_stage_space_light(self):
        self.journey("stage_space.py", size="1280x800", env_extra={"FORM_APPEARANCE": "light"})

    def test_frame_fit(self):               # the frame grid: the top row one height, baseline and gap; the ribbon centred; every screen at 1440, 1280, 1100
        self.journey("frame_fit.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_frame_fit_light(self):
        self.journey("frame_fit.py", env_extra={"FORM_APPEARANCE": "light"})

    def test_every_action(self):            # every ribbon tool, Bench row, setup, palette command and context item does something visible, on three designs
        self.journey("every_action.py", env_extra={"FORM_APPEARANCE": "dark"}, timeout=10800)

    def test_bracket_by_hand(self):       # Wave B acceptance: the bracket from Start blank, sketched on the part (L profile, a pocket on a face), timed (< 120 s)
        self.journey("bracket_by_hand.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_bracket_by_hand_light(self):
        self.journey("bracket_by_hand.py", env_extra={"FORM_APPEARANCE": "light"})

    def test_new_tools(self):              # 12.3: a boss at a face, every printer compared, a turntable, Open in <Slicer>
        # real slicers where they are installed (macOS here); elsewhere a stand-in OrcaSlicer that copies a fixture G-code
        # and writes the project 3MF its CLI writes. Opening the slicer app is recorded, never done (FORM_FAKE_LAUNCH).
        sys.path.insert(0, str(HERE))
        from test_plates import REAL
        tmp = Path(tempfile.mkdtemp(prefix="form-ui-tools-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        launch = {"FORM_FAKE_LAUNCH": str(tmp / "launch.jsonl")}
        if REAL:
            return self.journey("new_tools.py", env_extra=launch)
        import stat
        from test_slicers import FIX, NOWHERE
        from form.adapters import SLICERS
        py = tmp / "stand_in.py"
        py.write_text("import sys, shutil, os, json, zipfile\nargs = sys.argv[1:]\nif args == ['--help']:\n    print('OrcaSlicer-2.5.1:'); sys.exit(0)\n"
                      f"out = args[args.index('--outputdir') + 1]\nshutil.copyfile({str(FIX / 'orca' / 'generic_printer.gcode')!r}, "
                      "os.path.join(out, 'plate_1.gcode'))\n"
                      "merged = {}\n"
                      "for f in args[args.index('--load-settings') + 1].split(';') + [args[args.index('--load-filaments') + 1]]:\n"
                      "    merged.update(json.load(open(f)))\n"
                      "merged['different_settings_to_system'] = ['', '', '']\n"
                      "with zipfile.ZipFile(os.path.join(out, 'plate.3mf'), 'w') as z:\n"
                      "    z.writestr('Metadata/project_settings.config', json.dumps(merged))\n", encoding="utf-8")
        if os.name == "nt":
            app = tmp / "orca.cmd"
            app.write_text(f'@"{sys.executable}" "{py}" %*\r\n', encoding="utf-8")
        else:
            app = tmp / "orca"
            app.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{py}" "$@"\n', encoding="utf-8")
            app.chmod(app.stat().st_mode | stat.S_IEXEC)
        toml = tmp / "studio.toml"
        toml.write_text(f'[slicer]\nkind = "orca"\napp = {json.dumps(NOWHERE)}\n'
                        f'[slicer.orca]\napp = {json.dumps(str(app))}\nconfig_dir = {json.dumps(str(FIX / "orca" / "config"))}\n'
                        + "".join(f"[slicer.{k}]\napp = {json.dumps(NOWHERE)}\n" for k in SLICERS if k not in ("bambu", "orca")),
                        encoding="utf-8")
        from unittest import mock
        with mock.patch.dict(os.environ, {"FORM_UI_STUDIO_TOML": str(toml)}):
            self.journey("new_tools.py", env_extra=launch)

    def test_lighter_replace(self):        # 12.3: make it lighter (real checks, real slices), replace a broken part
        self.journey("lighter_replace.py")

    def test_assembly_chain(self):         # a joint slider moves the whole chain; exploded follows the tree
        self.journey("assembly_chain.py")

    def test_board_on_screen(self):         # a design made around a board shows the board, inside the box, in colour
        self.journey("board_on_screen.py")

    def test_drag_edit(self):               # Cmd-drag a face: the parameter behind it changes, live, with its impact
        self.journey("drag_edit.py")

    def test_inspect(self):                 # measuring on parts in every view, annotations, colours and materials
        self.journey("inspection.py")

    def test_fit_prove_release(self):
        self.journey("prove_release.py")

    def test_conversations(self):
        self.journey("chat.py")

    def test_chat_ask_fix(self):
        self.journey("chat_ask.py")

    def test_home(self):
        self.journey("home.py")

    def test_knowledge(self):               # the Overview's Knowledge page: decisions with sources, a measurement, a question answered, an FMEA covered, search by what it is
        self.journey("knowledge.py")

    def test_knowledge_light_small(self):   # the same on paper, in the smallest window
        self.journey("knowledge.py", size="1100x700", env_extra={"FORM_APPEARANCE": "light"})

    def test_open_conversation(self):        # a conversation opens its design; a strip for several; "No design yet"
        self.journey("open_conv.py")

    def test_open_conversation_small(self):
        self.journey("open_conv.py", size="1120x700")

    def test_chat_scroll(self):              # 100 messages with photos, renders and code, read top to bottom: no jumps, heights hold
        self.journey("chat_scroll.py")

    def test_chat_alive(self):               # the agent's tag, a reply written a few words at a time, Latest, Stopped, a failed step, ‹ 1/2 › on a card
        self.journey("chat_alive.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_chat_alive_light(self):         # the same on paper, in a 1280 x 800 window
        self.journey("chat_alive.py", size="1280x800", env_extra={"FORM_APPEARANCE": "light"})

    def test_chat_signin(self):              # an agent that is not signed in: the error in plain words, Sign in on the card
        self.journey("chat_signin.py")

    def test_ground(self):                   # the studio floor; the plate and the printer only where printing matters
        self.journey("ground.py")

    def test_ground_small(self):
        self.journey("ground.py", size="1120x700")

    def test_start(self):                    # Home's start: blank, a photo, a sketch, concepts, a measurement
        self.journey("start.py")

    def test_import_and_whats_new(self):     # a project archive round trip, What's New once
        self.journey("starting.py")

    def test_busy_feedback(self):            # a slow action's busy button and activity bar
        self.journey("sharing.py")

    def test_sheets_palette_shortcuts(self):
        # installs and the upgrade are simulated, one item is reported missing so there is something to install,
        # and a newer release is pretended so the update sheet has something to offer
        self.journey("shell.py", env_extra={"FORM_INSTALL_FAKE": "0.6", "FORM_SETUP_PRETEND_MISSING": "openscad,parts",
                                            "FORM_FAKE_LATEST": "99.0.0",
                                            "FORM_UITEST_API_AGENTS": "1"})     # the provider rows on Settings › Agents & models

    def test_palette_everywhere(self):       # a row's preview, Tab: what was said inside conversations, settings by name
        self.journey("palette_everywhere.py")

    def test_printers(self):
        # Bambu Studio is a fixture folder; every other slicer points at a program that does not exist
        sys.path.insert(0, str(HERE))
        from test_printers import bambu_dir
        from test_slicers import NOWHERE
        from form.adapters import SLICERS
        tmp = Path(tempfile.mkdtemp(prefix="form-ui-printers-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        d = bambu_dir(tmp)
        toml = tmp / "studio.toml"
        toml.write_text(f'[slicer]\nkind = "bambu"\napp = {json.dumps(sys.executable)}\nconfig_dir = {json.dumps(str(d))}\n'
                        + "".join(f"[slicer.{k}]\napp = {json.dumps(NOWHERE)}\n" for k in SLICERS if k != "bambu"), encoding="utf-8")
        from unittest import mock
        with mock.patch.dict(os.environ, {"FORM_UI_STUDIO_TOML": str(toml)}):     # run_journey copies it into the run's folder
            self.journey("printers.py")

    # -- engine workstream: several plates, Design only (tests/journeys/plates.py, design_only.py) --
    def _no_slicers_toml(self, extra: str = "") -> Path:
        sys.path.insert(0, str(HERE))
        from test_slicers import NOWHERE
        from form.adapters import SLICERS
        tmp = Path(tempfile.mkdtemp(prefix="form-ui-engine-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        toml = tmp / "studio.toml"
        toml.write_text(extra + f'[slicer]\napp = {json.dumps(NOWHERE)}\n'
                        + "".join(f"[slicer.{k}]\napp = {json.dumps(NOWHERE)}\n" for k in SLICERS if k != "bambu"), encoding="utf-8")
        return toml

    def test_design_only(self):          # someone who prints but has no slicer: 3D printing is on, nothing slices
        from unittest import mock
        toml = self._no_slicers_toml('[general]\ncapabilities = ["core", "parts", "mesh", "print"]\n')
        with mock.patch.dict(os.environ, {"FORM_UI_STUDIO_TOML": str(toml)}):
            self.journey("design_only.py")

    # -- designing without a printer, and settings that apply at once (tests/journeys/no_printer.py, settings_live.py) --
    def test_no_printer(self):
        from unittest import mock
        with mock.patch.dict(os.environ, {"FORM_UI_STUDIO_TOML": str(self._no_slicers_toml())}):
            self.journey("no_printer.py")

    def test_settings_live(self):
        sys.path.insert(0, str(HERE))
        from test_printers import bambu_dir
        from test_slicers import NOWHERE
        from form.adapters import SLICERS
        tmp = Path(tempfile.mkdtemp(prefix="form-ui-settings-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        d = bambu_dir(tmp)
        toml = tmp / "studio.toml"
        toml.write_text(f'[slicer]\nkind = "bambu"\napp = {json.dumps(sys.executable)}\nconfig_dir = {json.dumps(str(d))}\n'
                        + "".join(f"[slicer.{k}]\napp = {json.dumps(NOWHERE)}\n" for k in SLICERS if k != "bambu"), encoding="utf-8")
        from unittest import mock
        with mock.patch.dict(os.environ, {"FORM_UI_STUDIO_TOML": str(toml)}):
            self.journey("settings_live.py")

    def test_plates(self):
        # a stand-in OrcaSlicer that copies a fixture G-code: the same on every machine
        import stat
        sys.path.insert(0, str(HERE))
        from test_slicers import FIX, NOWHERE
        from form.adapters import SLICERS
        tmp = Path(tempfile.mkdtemp(prefix="form-ui-plates-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        py = tmp / "stand_in.py"
        py.write_text("import sys, shutil, os\nargs = sys.argv[1:]\nif args == ['--help']:\n    print('OrcaSlicer-2.5.1:'); sys.exit(0)\n"
                      f"out = args[args.index('--outputdir') + 1]\nshutil.copyfile({str(FIX / 'orca' / 'generic_printer.gcode')!r}, "
                      "os.path.join(out, 'plate_1.gcode'))\n", encoding="utf-8")
        if os.name == "nt":                  # Windows starts a .cmd file, not a shell script
            app = tmp / "orca.cmd"
            app.write_text(f'@"{sys.executable}" "{py}" %*\r\n', encoding="utf-8")
        else:
            app = tmp / "orca"
            app.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{py}" "$@"\n', encoding="utf-8")
            app.chmod(app.stat().st_mode | stat.S_IEXEC)
        toml = tmp / "studio.toml"
        toml.write_text(f'[printer]\nenvelope_mm = [180, 180, 180]\n[slicer]\nkind = "orca"\napp = {json.dumps(NOWHERE)}\n'
                        f'[slicer.orca]\napp = {json.dumps(str(app))}\nconfig_dir = {json.dumps(str(FIX / "orca" / "config"))}\n'
                        + "".join(f"[slicer.{k}]\napp = {json.dumps(NOWHERE)}\n" for k in SLICERS if k not in ("bambu", "orca")),
                        encoding="utf-8")
        from unittest import mock
        with mock.patch.dict(os.environ, {"FORM_UI_STUDIO_TOML": str(toml)}):
            self.journey("plates.py")

    @unittest.skipUnless(sys.platform == "darwin" or os.environ.get("FORM_UI_REAL_SLICER") == "1",
                         "the real slicer journey runs where a slicer is installed (macOS here, or FORM_UI_REAL_SLICER=1)")
    def test_plates_real_slicer(self):
        sys.path.insert(0, str(HERE))
        from test_plates import REAL
        if not REAL:
            self.skipTest("no Bambu Studio or OrcaSlicer with a printer selected")
        self.journey("plates.py")

    def test_api_agents(self):
        self.journey("agents.py", env_extra={"FORM_UITEST_API_AGENTS": "1"})

    def test_agents_remove(self):             # How to remove folds out with the command (select, Copy); a leftover; the log copies
        self.journey("agents_remove.py")

    def test_custom_providers(self):          # a provider added by address, and a model menu with hundreds of models
        self.journey("providers.py", env_extra={"FORM_UITEST_API_AGENTS": "1"})

    def test_click_paths(self):             # click paths that ended nowhere: Settings by name, Esc with a change, update checks off, the launcher over Home
        tmp = Path(tempfile.mkdtemp(prefix="form-ui-clicks-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        toml = tmp / "studio.toml"
        toml.write_text("[updates]\ncheck = false\n", encoding="utf-8")
        from unittest import mock
        with mock.patch.dict(os.environ, {"FORM_UI_STUDIO_TOML": str(toml)}):     # run_journey copies it into the run's folder
            self.journey("click_paths.py", env_extra={"FORM_NO_UPDATE_CHECK": ""})
        self.journey("click_paths.py::update_waits", env_extra={"FORM_FAKE_LATEST": "99.0.0", "FORM_INSTALL_FAKE": "0.5"})

    def test_install_flow(self):
        self.journey("install.py", env_extra={"FORM_INSTALL_FAKE": "3", "FORM_SETUP_PRETEND_MISSING": "parts,claude.signin,codex",
                                              "FORM_NO_AUTO_SETUP": ""})

    def test_strength_poisson(self):        # a material with no sourced Poisson's ratio: the setup asks for it
        self.journey("strength_poisson.py")

    def test_install_failed(self):          # a failure ends with its card (why, Retry, page), never a pause
        self.journey("install_failed.py", env_extra={"FORM_INSTALL_FAKE": "1", "FORM_INSTALL_FAKE_FAIL": "parts",
                                                     "FORM_SETUP_PRETEND_MISSING": "parts", "FORM_NO_AUTO_SETUP": ""})

    def test_install_remedy(self):          # a Form Studio Live remedy on the failure card: its line, its tag, a button that acts
        from tests.fixtures.live_kit import SETUP_INSTALL_REMEDY, Kit
        with tempfile.TemporaryDirectory(prefix="form-live-") as td:
            k = Kit(td)
            k.index([k.pack(remedies=[SETUP_INSTALL_REMEDY])])         # a file:// channel signed with a key made for this test
            self.journey("install_remedy.py", env_extra={
                "FORM_INSTALL_FAKE": "1", "FORM_INSTALL_FAKE_FAIL": "parts", "FORM_SETUP_PRETEND_MISSING": "parts",
                "FORM_NO_AUTO_SETUP": "", "FORM_LIVE_URL": k.url, "FORM_LIVE_PUBKEY": k.pub, "FORM_LIVE_DEV": "1",
                "FORM_NO_UPDATE_CHECK": "", "FORM_FAKE_LATEST": "0.0.1"})

    def test_install_cancel(self):          # Cancel in the launcher, then Install again for what is still missing
        self.journey("install_cancel.py", env_extra={"FORM_INSTALL_FAKE": "30", "FORM_SETUP_PRETEND_MISSING": "parts",
                                                     "FORM_NO_AUTO_SETUP": ""})

    def test_settings_install(self):        # Install from a row: starts on the first press, the page stays, one log under the row
        # KiCad and OpenSCAD install with the system's package manager (Homebrew, winget, Flathub), which a CI runner or
        # the Linux container may not have: without it their rows offer only the download page, and there is no
        # Install to press. FORM_INSTALL_FAKE never runs a command, so a stand-in of each manager on the PATH is all the
        # rows need to offer Install the way they do on a person's computer.
        with tempfile.TemporaryDirectory(prefix="form-ui-pm-") as td:
            for name in ("brew", "winget", "flatpak"):
                (Path(td) / name).write_text("#!/bin/sh\necho stand-in\n", encoding="utf-8")
                (Path(td) / name).chmod(0o755)
                (Path(td) / f"{name}.bat").write_text("@echo stand-in\n", encoding="utf-8")
            self.journey("settings_install.py", env_extra={
                "FORM_INSTALL_FAKE": "2", "FORM_NO_DOCTOR": "1", "FORM_NO_COMPAT_CHECK": "1",
                "FORM_SETUP_PRETEND_MISSING": "openscad,game.coacd,fea,robot.mujoco,kicad",
                "PATH": td + os.pathsep + os.environ.get("PATH", "")})

    def test_software_engines(self):        # Settings › Modules and About › Licences; a non-commercial module asks first
        self.journey("software_engines.py", env_extra={"FORM_INSTALL_MOCK_DOWNLOADS": "1", "FORM_APPEARANCE": "dark"})

    def test_modules_builtin(self):         # surveys asked at once: the kernel and standard parts rows read ready, never Get it
        self.journey("modules_builtin.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_study_library(self):           # Settings › Modules › Study library: install (stand-in), Use on, study licence line, Remove
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            self.journey("study_library.py", env_extra={"FORM_INSTALL_MOCK_DOWNLOADS": "1",
                                                        "FORM_LIBRARY": str(Path(td) / "FORM-library")})

    def test_software_engines_light(self):  # the same in the light appearance
        self.journey("software_engines.py", env_extra={"FORM_INSTALL_MOCK_DOWNLOADS": "1", "FORM_APPEARANCE": "light"})

    def test_settings_tour(self):           # every Settings page from the rail, the Use switch, search across pages
        self.journey("settings_tour.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_settings_tour_light(self):     # the same in the light appearance
        self.journey("settings_tour.py", env_extra={"FORM_APPEARANCE": "light"})

    def test_settings_search(self):         # the search over rows, modules, agents, groups and actions; links to a row
        self.journey("settings_search.py", env_extra={"FORM_APPEARANCE": "dark"})

    def test_settings_search_light(self):   # the same in the light appearance
        self.journey("settings_search.py", env_extra={"FORM_APPEARANCE": "light"})

    SETUP_ENV = {"FORM_INSTALL_FAKE": "8", "FORM_INSTALL_FAKE_PROGRESS": "1", "FORM_NO_DOCTOR": "1", "FORM_NO_COMPAT_CHECK": "1",
                 "FORM_SETUP_PRETEND_MISSING": "slicer.bambu,slicer.orca,slicer.prusa,slicer.superslicer,slicer.qidi,"
                                               "slicer.elegoo,slicer.snapmaker"}

    def test_setup_plan(self):              # Setup & Updates: the machine, the plan with sizes and times, one run, Health
        self.journey("setup_plan.py", env_extra={**self.SETUP_ENV, "FORM_APPEARANCE": "dark"})

    def test_setup_plan_light(self):        # the same on paper in a 1100 px window
        self.journey("setup_plan.py", size="1100x820", env_extra={**self.SETUP_ENV, "FORM_APPEARANCE": "light"})

    def test_updates(self):                 # one release line, a newer version, module updates, offline, network
        self.journey("updates.py", env_extra={"FORM_FAKE_LATEST": "1.9.0", "FORM_NO_DOCTOR": "1", "FORM_NO_COMPAT_CHECK": "1",
                                              "FORM_MODULES_INDEX": "file:///nonexistent/form-index.json",
                                              "FORM_APPEARANCE": "dark"})

    def test_updates_light(self):           # the same on paper in a 1100 px window
        self.journey("updates.py", size="1100x820",
                     env_extra={"FORM_FAKE_LATEST": "1.9.0", "FORM_NO_DOCTOR": "1", "FORM_NO_COMPAT_CHECK": "1",
                                "FORM_MODULES_INDEX": "file:///nonexistent/form-index.json", "FORM_APPEARANCE": "light"})

    def test_backups(self):                 # Settings › Backups: back up now, listed and verified, Recently deleted, put back
        self.journey("backups.py", env_extra={"FORM_APPEARANCE": "light"})

    # usage statistics and problem reports: the consent card on Home, the two questions, Settings › Privacy, Recent
    # problems, Report a problem, the exact JSON, delete. Nothing is sent: there is no endpoint.
    PRIVACY_ENV = {"FORM_NO_STATS_THREAD": "1", "FORM_STATS_ENDPOINT": "off"}

    def test_privacy(self):
        self.journey("privacy.py", env_extra={**self.PRIVACY_ENV, "FORM_APPEARANCE": "dark"})

    def test_privacy_light(self):
        self.journey("privacy.py", env_extra={**self.PRIVACY_ENV, "FORM_APPEARANCE": "light"})

    def test_ui_tree(self):                 # the item tree as data, never a password field's text
        self.journey("ui_tree.py", env_extra={"FORM_UITEST_API_AGENTS": "1"})

    def test_a_failure_writes_the_tree_beside_its_screenshot(self):
        with tempfile.TemporaryDirectory(prefix="form-ui-out-") as out:
            rc, log = run_journey("ui_tree.py::deliberate_failure", env_extra={"FORM_UITEST_OUT": out})
            self.assertEqual(rc, 1, log)
            png, dump = Path(out) / "fail-ui_tree-deliberate_failure.png", Path(out) / "fail-ui_tree-deliberate_failure.json"
            self.assertTrue(png.exists(), log)
            t = json.loads(dump.read_text(encoding="utf-8"))
            self.assertEqual(t["root"]["className"], "QQuickRootItem")
            self.assertIn("tree: ", log)

    def test_smallest_window(self):
        self.journey("sizes.py", size="1120x700")

    def test_large_window(self):
        self.journey("sizes.py", size="1728x1117")


if __name__ == "__main__":
    unittest.main()
