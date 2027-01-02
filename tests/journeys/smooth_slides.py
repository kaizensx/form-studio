"""Back and the panels that slide to the left: measured frame by frame (launch B9).

The owner, with the installed app: Back is laggy and the menu takes a while to go to the left, not smooth. Each
transition is pressed as a person presses it and every frame the window draws is timed (QQuickWindow.afterAnimating),
from the press to when the motion has ended:

    press   ms the press itself took (its handler and what it set off at once, before any frame)
    first   ms from the press to the first frame drawn after it (the press answered on screen)
    p95     the 95th percentile of the time between two frames while it moves
    worst   the longest of those
    frames  how many were drawn

Scenarios: Back from a design with its conversation column open; in a design, that column folded to the bar and
opened again; Home's history pane (the menu at the left) folded to its rail and opened again. FORM_SLIDES_RUNS runs
each (default 5); the medians go to smooth-slides.txt beside the screenshots, and they are held to bounds a person
feels as smooth on a Mac's own GPU (a VM or software rendering gets the machine's allowance, ui.slow).
"""
import os
import sys
import time

from _lib import make

DATA = "fresh"
RUNS = int(os.environ.get("FORM_SLIDES_RUNS", "5"))
S = {}


def _gpu_mac() -> bool:
    if sys.platform != "darwin":
        return False
    import subprocess
    try:
        r = subprocess.run(["sysctl", "-n", "kern.hv_vmm_present"], capture_output=True, text=True, timeout=5)
        return r.stdout.strip() != "1"
    except (OSError, subprocess.SubprocessError):
        return False


def measure(ui, press, moving_ms, done=None, timeout=8.0, started=None):
    """Time frames from the press, not the lead-in; started(t0) shares that clock with any frame observer."""
    frames = []

    def tick():
        frames.append(time.perf_counter())
    lead_start = time.perf_counter()
    ui._pump(int(os.environ.get("FORM_SLIDES_LEAD", "120")))
    ui.win.afterAnimating.connect(tick)
    try:
        t0 = time.perf_counter()
        if started is not None:
            started(t0)
        press()
        pressed = time.perf_counter()
        end = t0 + moving_ms / 1000.0
        deadline = t0 + timeout * ui.slow
        while time.perf_counter() < deadline:
            if time.perf_counter() >= end and (done is None or done()):
                break
            ui._pump(10)
        else:
            ui.check(False, "transition did not finish within its measurement deadline")
        stop = time.perf_counter()
    finally:
        ui.win.afterAnimating.disconnect(tick)
    span = [t0] + [f for f in frames if t0 <= f <= stop]
    gaps = sorted((b - a) * 1000 for a, b in zip(span, span[1:]))
    ui.check(bool(gaps), "no frames observed after the press")
    p95 = gaps[min(len(gaps) - 1, int(round(0.95 * (len(gaps) - 1))))]
    return {"press": round((pressed - t0) * 1000, 1), "first": round((span[1] - t0) * 1000, 1), "p95": round(p95, 1),
            "worst": round(gaps[-1], 1), "frames": len(span) - 1, "lead": round((t0 - lead_start) * 1000, 1)}


def med(rows, k):
    v = sorted(r[k] for r in rows)
    return v[len(v) // 2]


def report(ui, name, rows):
    line = (f"{name}: the press itself {med(rows, 'press')} ms, first frame {med(rows, 'first')} ms, p95 frame {med(rows, 'p95')} ms, worst frame "
            f"{med(rows, 'worst')} ms, frames {med(rows, 'frames')} (median of {len(rows)})")
    S.setdefault("lines", []).append(line)
    if os.environ.get("FORM_SLIDES_REPORT"):
        S["lines"] += [f"  {r}" for r in rows]
    print("measure " + line, flush=True)
    return line


def home_point(ui):
    from PySide6.QtCore import QPointF

    it = ui.item("homeButton")
    return it.mapToScene(QPointF(it.width() / 2, it.height() / 2)).toPoint()


def click_home(ui):
    ui.T.mouseClick(ui.win, ui._btn("left"), ui._mods(), home_point(ui))


def press_home(ui):
    """The button pressed and held; the click (Back) happens on release_home, which the measurement times."""
    p = home_point(ui)
    ui.T.mouseMove(ui.win, p)
    ui._pump(60)
    ui.T.mousePress(ui.win, ui._btn("left"), ui._mods(), p)
    ui._pump(60)
    return p


def release_home(ui, p):
    ui.T.mouseRelease(ui.win, ui._btn("left"), ui._mods(), p)


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    pid = make(ui, "dock", "Slide dock", open=False)
    store = ui.studio.chat.store
    c = store.create(project=pid, title="Slide dock")
    for i in range(8):                                      # a transcript as a real one: several turns of text
        store.append(c["id"], {"t": "user", "text": f"Make the lip {6 + i} mm and keep the cable channel where it is"})
        store.append(c["id"], {"t": "text", "text": "Changed the lip and rebuilt it. The cable channel is unchanged; the fit "
                                                    "check passes with 0.3 mm clearance on each side, and the part still "
                                                    "prints without supports in the orientation it had."})
    S["cid"], S["pid"] = c["id"], pid
    ui.run_js("Store.reloadStudio(); Store.loadConvs()")
    ui.settle(800)


def open_design(ui):
    ui.run_js("Store.talkOpen = true; Store.openConv(%r)" % S["cid"])
    ui.wait_until(lambda: ui.js("Store.screen === 'work' && !!Store.viewer && !!Store.view && !!Store.data") is True, 60, "the design")
    ui.wait_until(lambda: ui.exists("workspace") and ui.exists("viewCube"), 30, "the workspace built")
    ui.idle(60)
    ui.settle(900)


def journey_back(ui):
    from PySide6.QtCore import QPointF

    rows, paths = [], []
    for i in range(RUNS):
        open_design(ui)
        if i % 2:                                      # half the runs with the column folded to the bar
            ui.run_js("Store.talkOpen = false")
            ui.settle(700)
        talk, path, t0, found = ui.item("talk"), [], [None], {}

        def start(at):
            t0[0] = at
            # Keep the pre-click geometry as a baseline, but not the lead-in frames.
            path.append((0.0, talk.x(), talk.y(), talk.width(), talk.height(), talk.opacity(), None, None))

        def pane():                                    # the conversation pane, and Home's menu, on every frame of Back
            # (Home's items are looked up only until they exist: walking the item tree on every frame is itself a
            # long frame)
            if t0[0] is None:
                return
            at = time.perf_counter()
            state = (talk.x(), talk.y(), talk.width(), talk.height(), talk.opacity())
            if "rail" not in found and ui.store.get("screen") == "home" and ui.js("!!Store.studio"):
                r = ui.find_all(name="homeHistoryRail", shown=False)
                h = ui.find_all(name="homeView", shown=False)
                if r and h:
                    found["rail"], found["home"] = r[0], h[0]
            rail, home = found.get("rail"), found.get("home")
            seen_home = home is not None and home.isVisible() and home.opacity() > 0.05      # (drawn: past its first frames)
            rx = rail.mapToScene(QPointF(0, 0)).x() if rail is not None and rail.isVisible() and seen_home else None
            path.append(((at - t0[0]) * 1000, *state, rx,
                         ui.js("Store.screen")
                         if os.environ.get("FORM_SLIDES_REPORT") == "2" else None))
        hold = press_home(ui)
        ui.win.afterAnimating.connect(pane)
        try:
            rows.append(measure(ui, lambda: release_home(ui, hold), 450,
                                lambda: ui.store.get("screen") == "home" and not ui.js("Store.workHeld"),
                                started=start))
            # the timing ends as Home takes over; where its menu is drawn is watched until Home's first frames are on
            # screen (on a slow runner Home arrives after the 450 ms, and the timing ended before its first frame:
            # no frame of the menu at all, "None"). A still window draws no frames: each look asks for one
            ui.wait_until(lambda: ui.win.update() or sum(1 for p in path if p[6] is not None) >= 3, 10,
                          "Home's menu drawn after Back")
        finally:
            ui.win.afterAnimating.disconnect(pane)
        paths.append(path)
        if os.environ.get("FORM_SLIDES_REPORT") == "2":
            for p in path:
                print("measure path", [round(v, 2) if isinstance(v, float) else v for v in p], flush=True)
        ui.settle(900)
        ui.run_js("Store.talkOpen = true")
    S["back"], S["back_paths"] = rows, paths
    report(ui, "back", rows)
    # where the conversation went: gone within its fade, and never reshaped or moved while it could be seen
    for i, (row, path) in enumerate(zip(rows, paths), 1):
        seen = [p for p in path if p[5] > 0.02 and p[1] + p[3] > 0]       # faded out, or slid out of the window
        gone = next((p[0] for p in path if p[5] <= 0.02 or p[1] + p[3] <= 0), None)
        moved = {(round(p[1]), round(p[2]), round(p[3]), round(p[4])) for p in seen}
        line = (f"  back #{i}: lead {row['lead']} ms (excluded), pane gone at {gone} ms "
                f"(limit {400 * ui.slow:.1f} ms); {len(moved)} place and shape while it could be seen")
        S.setdefault("lines", []).append(line)
        print("measure " + line, flush=True)
        S.setdefault("pane", []).append((gone, len(moved)))
        # Home's menu (the history rail at the left) arrives in its place: it never waits to the right of it and slides
        # left (it stood right of the leaving pane before, and followed it)
        rails = [p[6] for p in path if p[6] is not None]
        off = [round(abs(r - rails[-1])) for r in rails if abs(r - rails[-1]) > 2] if rails else None
        S.setdefault("lines", []).append(f"  back: Home's menu drawn away from its place in {off if off is None else len(off)} of "
                                         f"{len(rails)} frames ({off})")
        S.setdefault("menu", []).append(off)
    ui.shot("slides-home")
    if os.environ.get("FORM_SLIDES_FRAMES") == "1":
        frames(ui)


def frames(ui):
    """Back pictured 0, 80, 160, 240 and 400 ms after the press, one Back for each (a grab holds the window for a
    while, so each picture is taken once, at its moment), as a strip of 200 % crops of the window's top left."""
    from PIL import Image
    pics = []
    for at in (0, 80, 160, 240, 400):
        open_design(ui)
        click_home(ui)
        ui._pump(at)
        img = ui.grab()
        if not img.isNull():
            path = ui.out / f"_back-{at}.png"
            img.save(str(path))
            pics.append((at, path))
        ui.wait_until(lambda: ui.store.get("screen") == "home" and not ui.js("Store.workHeld"), 10, "Home")
        ui.settle(600)
    ims = [Image.open(p) for _, p in pics]
    if not ims:
        return
    # the left 560 px of the window (Home's menu, the conversation pane) and its top 560, at 200 %: a Retina
    # window's own pixels, a 1x one scaled up
    k = 2.0 / (ims[0].width / max(1, ui.win.width()))
    ims = [im.resize((round(im.width * k), round(im.height * k))) if abs(k - 1) > 0.01 else im for im in ims]
    w, h = 1120, 1120
    strip = Image.new("RGB", (w * len(ims), h), "black")
    for i, im in enumerate(ims):
        strip.paste(im.crop((0, 0, w, h)), (i * w, 0))
    strip.save(ui.out / "back-frames.png")
    (ui.out / "back-frames.txt").write_text(" ".join(f"{t} ms" for t, _ in pics) + "\n", encoding="utf-8")
    for _, p in pics:
        p.unlink(missing_ok=True)


def back_frames(ui):
    """Only the picture sequence of Back (smooth_slides.py::back_frames), for the before and after pictures."""
    journey_setup(ui)
    frames(ui)


def journey_column(ui):
    """In a design, the conversation column on the left folded to the bar (Ctrl+J) and opened again."""
    open_design(ui)
    fold, opn = [], []
    for _ in range(RUNS):
        fold.append(measure(ui, lambda: ui.run_js("Store.talkOpen = false"), 420))
        ui.settle(500)
        opn.append(measure(ui, lambda: ui.run_js("Store.talkOpen = true"), 420))
        ui.settle(500)
    S["col_fold"], S["col_open"] = fold, opn
    report(ui, "column folds to the bar", fold)
    report(ui, "column opens", opn)


def journey_history(ui):
    """Home's history pane folding to its rail at the left, and opening again."""
    ui.run_js("Store.home()")
    ui.wait_until(lambda: ui.store.get("screen") == "home" and not ui.js("Store.workHeld"), 10, "Home")
    ui.run_js("Store.homeHistory = true")
    ui.wait_until(lambda: ui.exists("homeHistoryPane"), 10, "the history pane")
    ui.settle(1200)
    fold, opn = [], []
    for _ in range(RUNS):
        fold.append(measure(ui, lambda: ui.run_js("Store.homeHistory = false"), 420))
        ui.settle(500)
        opn.append(measure(ui, lambda: ui.run_js("Store.homeHistory = true"), 420))
        ui.settle(500)
    S["hist_fold"], S["hist_open"] = fold, opn
    report(ui, "history folds to its rail", fold)
    report(ui, "history opens", opn)


def journey_reenter(ui):
    """Into a design straight after Back. 400 ms after a design's workspace is gone the window lets go of its 3D
    caches (Main.qml freeGpuCache); a design asked for just before that moment is still being built (its workspace is
    made a slice per frame), and letting go then would take what it is making from under it. Timed like Back, from
    the click to the design drawn; how often the window let go while the design opened is counted."""
    rows, during = [], []
    for i in range(RUNS):
        open_design(ui)
        click_home(ui)
        ui.wait_until(lambda: ui.store.get("screen") == "home" and not ui.js("Store.workHeld")
                      and ui.js("Store.workspacesAlive") == 0, 10, "Home, the design's workspace gone")
        # the design is asked for about 330 ms after its workspace went, just before the 400 ms (measure() waits
        # FORM_SLIDES_LEAD, 120 ms, before it presses)
        ui._pump(int(os.environ.get("FORM_REENTER_AFTER", "210")))
        # counted from the press itself, read in the same call that asks for the design: a release that landed before
        # the press (a slow runner's pump overshot the 400 ms) let go of nothing a design needed, and once counted as
        # one "while the design opened" on every slow runner of the nightly (Linux 5 of 5)
        at = []
        rows.append(measure(ui, lambda: at.append(ui.js(
            "(function(){ var n = Store.gpuReleases; Store.talkOpen = true; Store.openConv(%r); return n })()"
            % S["cid"])), 600,
            lambda: ui.js("Store.workspacesAlive") == 1 and ui.js("!!Store.viewer && !!Store.data")))
        ui.settle(300)
        during.append(ui.js("Store.gpuReleases") - at[0])
        ui.run_js("Store.home()")
        ui.wait_until(lambda: ui.store.get("screen") == "home" and not ui.js("Store.workHeld"), 10, "Home")
        ui.settle(900)
    S["reenter"], S["reenter_released"] = rows, during
    report(ui, "into a design straight after Back", rows)
    S.setdefault("lines", []).append(f"  the window let go of its 3D caches while the design opened: {during}")
    print(f"measure reenter: the window let go of its 3D caches while the design opened: {during}", flush=True)


def journey_bounds(ui):
    ui.out.mkdir(parents=True, exist_ok=True)
    (ui.out / "smooth-slides.txt").write_text("\n".join(S.get("lines", [])) + "\n", encoding="utf-8")
    if os.environ.get("FORM_SLIDES_MEASURE_ONLY") == "1":
        return
    # what a person feels: the press answered at once, and no frame while it moves longer than about two at 60 Hz
    # (p95) or one long hitch (worst). A Mac's own GPU gets these; a VM or software rendering the machine's
    # allowance
    lim = 1.0 if _gpu_mac() else 3.0
    # The conversation column shares the design screen with the 3D view, and every step of its slide gives the view a
    # new size: drawn by the processor (llvmpipe, WARP: ui.cpu_drawn()) each such frame redraws the part in software.
    # On the runners that was one frame of 190 to 512 ms (Linux) and 270 to 390 ms (Windows) in 2 or 3 frames, while
    # Home's history pane, with no 3D view, kept 110 to 200 ms (nightly and interface tests, 12-03). That is the
    # rasteriser's speed, not the slide's: there the column's frames are reported and only the press answered on
    # screen is held. With a GPU every bound holds.
    cpu = ui.cpu_drawn()
    for off in S.get("menu", []):
        # it stood right of the leaving pane and slid left behind it (13 to 15 frames away from its place). One frame
        # is allowed: Home's first drawn frame sometimes shows the history column before its x binding (20 px)
        ui.check(off is not None and len(off) <= 1, f"Back: Home's menu arrives in its place and stays there ({off})")
    # the caches are let go of only on Home with no design opening: never under a design being built
    for n in S.get("reenter_released", []):
        ui.check(n == 0, f"Into a design straight after Back: the window let go of its 3D caches {n} time(s) while "
                         "the design opened")
    for gone, shapes in S.get("pane", []):
        # it used to turn into Home's drawer on the press, shrink over 300 ms and only then slide off: 500 ms
        ui.check(gone is not None and gone < 400 * ui.slow, f"Back: the conversation pane is gone with its design ({gone} ms)")
        ui.check(shapes <= 1, f"Back: the conversation pane keeps its place and shape while it fades ({shapes})")
    for key, name in (("back", "Back"), ("col_fold", "the column folding"), ("col_open", "the column opening"),
                      ("hist_fold", "the history folding"), ("hist_open", "the history opening")):
        rows = S.get(key) or []
        if not rows:
            continue
        # (Back builds Home while it moves: its frames are longer than a slide's. These bounds catch a screen built in
        # one frame or a long stall; what this item was about is held exactly by the pane and menu checks above)
        first, p95, worst = (50, 40, 80) if key == "back" else (34, 34, 60)
        ui.check(med(rows, "first") < first * lim * ui.slow, f"{name}: the first frame {med(rows, 'first')} ms after the press")
        if cpu and key in ("col_fold", "col_open"):
            print(f"measure {name}: frames drawn by the processor ({getattr(ui, 'renderer', 'the system reading')}), "
                  f"95 % within {med(rows, 'p95')} ms, the longest {med(rows, 'worst')} ms: reported, not held", flush=True)
            continue
        ui.check(med(rows, "p95") < p95 * lim * ui.slow, f"{name}: 95 % of frames within {med(rows, 'p95')} ms")
        ui.check(med(rows, "worst") < worst * lim * ui.slow, f"{name}: the longest frame {med(rows, 'worst')} ms")
    ui.no_warnings()
