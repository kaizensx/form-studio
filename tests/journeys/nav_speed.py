"""Going into a design from Home and Back to Home: measured, not looked at. For each transition the journey records
every frame the window draws from the press on (QQuickWindow.afterAnimating, on the interface thread) and reports
when the first frame after the press was drawn (the click handled and its change on screen), how long the test's
click call took (QTest delivers the events and runs the event loop once: frames and work after the handler count
there too), when the screen changed, when the screen it leads to was built, and the longest gap between two frames
from the press until half a second after that. A long gap is what a person sees as lag. FORM_NAV_REPORT=1 prints every run; the bounds allow the machine's own speed (ui.slow)."""
import os
import sys
import time

from _lib import make


def _mac_vm() -> bool:
    """macOS running in a virtual machine (sysctl kern.hv_vmm_present is 1 there, 0 on a Mac's own hardware)."""
    if sys.platform != "darwin":
        return False
    import subprocess
    try:
        r = subprocess.run(["sysctl", "-n", "kern.hv_vmm_present"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=5)
        return r.stdout.strip() == "1"
    except (OSError, subprocess.SubprocessError):
        return False

DATA = "fresh"
RUNS = 5
S = {}


def card(ui, name):
    return ui.wait_until(lambda: next((c for c in ui.find_all(name="homePedestal") if ui.sees(name, c)), None), 8, f"the card of {name}")


def _measure(ui, at, fy, target, shown, built):
    """Press `at` (the hand already resting on it). Returns {first, click, screen, shown, built, gap, frames}, ms from the
    press: shown when the screen is in front, built when its last panel is there."""
    frames, screen_at, shown_at, built_at = [], None, None, None
    p = ui.hover(at, 0.5, fy)
    ui._pump(150)

    import threading

    from PySide6.QtCore import Qt
    raster = []                          # (start, end) of each swap the interface thread itself waited on

    def tick():
        frames.append(time.perf_counter())

    def rendered():
        if threading.current_thread() is threading.main_thread():
            raster.append([time.perf_counter(), None])

    def swapped():
        if threading.current_thread() is threading.main_thread() and raster and raster[-1][1] is None:
            raster[-1][1] = time.perf_counter()
    ui.win.afterAnimating.connect(tick)
    # with Qt's basic render loop (a software renderer: no GPU) the frame's pixels are drawn on the interface thread
    # inside the swap, between afterRendering and frameSwapped; on a GPU, or with the threaded loop, they are not
    ui.win.afterRendering.connect(rendered, Qt.DirectConnection)
    ui.win.frameSwapped.connect(swapped, Qt.DirectConnection)
    t0 = time.perf_counter()
    try:
        ui.T.mouseClick(ui.win, ui._btn("left"), ui._mods(), p)
        clicked = time.perf_counter()
        deadline = time.time() + 20 * ui.slow
        while time.time() < deadline:
            if screen_at is None and ui.store.get("screen") == target:
                screen_at = time.perf_counter()
            if screen_at is not None and shown_at is None and shown():
                shown_at = time.perf_counter()
            if shown_at is not None and built():
                built_at = time.perf_counter()
                break
            ui._pump(30)                    # a look walks the item tree: not so often that it is the lag
        ui.check(built_at is not None, f"the {target} screen, built")
        ui._pump(700)                       # the arrival animation and what fills in after it
    finally:
        ui.win.afterAnimating.disconnect(tick)
        ui.win.afterRendering.disconnect(rendered)
        ui.win.frameSwapped.disconnect(swapped)
    span = [t0] + [f for f in frames if t0 <= f <= built_at + 0.5]
    gaps = [b - a for a, b in zip(span, span[1:])]
    drawn = [(a, b) for a, b in raster if b is not None]

    def app(a, b):                       # a gap less the pixels the processor drew in it: the app's own time
        return (b - a) - sum(max(0.0, min(b, y) - max(a, x)) for x, y in drawn)
    work = [app(a, b) for a, b in zip(span, span[1:])]
    if os.environ.get("FORM_NAV_REPORT") in ("2", "3"):        # where the long gaps were, ms from the press
        print("   gaps:", [(round((a - t0) * 1000), round((b - a) * 1000)) for a, b in zip(span, span[1:]) if b - a > 0.03], flush=True)
    if os.environ.get("FORM_NAV_REPORT") == "3":               # and the frames that took long to draw (basic render loop)
        print("   drawn:", [(round((x - t0) * 1000), round((y - x) * 1000)) for x, y in drawn if y - x > 0.03],
              "screen", round((screen_at - t0) * 1000), "shown", round((shown_at - t0) * 1000), "built", round((built_at - t0) * 1000), flush=True)

    def ms(x):
        return round(x * 1000, 1)
    return {"first": ms(span[1] - t0) if len(span) > 1 else -1.0, "click": ms(clicked - t0), "screen": ms(screen_at - t0), "shown": ms(shown_at - t0), "built": ms(built_at - t0),
            "gap": ms(max(gaps) if gaps else 0), "work": ms(max(work) if work else 0),
            "raster": ms(max((y - x for x, y in drawn), default=0)), "frames": len(span) - 1,
            "heavy": sum(1 for x, y in drawn if y - x > 0.04 and x <= built_at)}     # frames drawn in over 40 ms until built


def _median(rows, k):
    v = sorted(r[k] for r in rows)
    return v[len(v) // 2]


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    for recipe, name in (("hook", "Nav hook"), ("knob", "Nav knob"), ("dock", "Nav dock")):
        S.setdefault("pids", []).append(make(ui, recipe, name, open=False))
    ui.run_js("Store.reloadStudio()")
    ui.wait_until(lambda: len(ui.find_all(name="homePedestal")) >= 3, 15, "three designs on Home")
    ui.settle(800)


def journey_open_and_back(ui):
    opens, backs = [], []
    for i in range(RUNS):
        c = card(ui, "Nav dock")
        ui.settle(400)
        opens.append(_measure(ui, c, 0.4, "work", lambda: ui.js("!!Store.viewer && !!Store.view && !!Store.data") is True,
                              lambda: ui.exists("program")))
        ui.idle(60)
        ui.settle(600)
        home = lambda: len(ui.find_all(name="homePedestal")) >= 3
        backs.append(_measure(ui, "homeButton", 0.5, "home", home, home))
        ui.settle(600)
    lines = []
    for name, rows in (("open", opens), ("back", backs)):
        if os.environ.get("FORM_NAV_REPORT"):
            lines += [f"  {name}: {r}" for r in rows]
        lines.append(f"nav {name}: median first frame {_median(rows, 'first')} ms, click call {_median(rows, 'click')} ms, screen {_median(rows, 'screen')} ms, "
                     f"shown {_median(rows, 'shown')} ms, built {_median(rows, 'built')} ms, longest frame gap "
                     f"{_median(rows, 'gap')} ms ({_median(rows, 'work')} ms of it the app's, the longest frame drawn by the processor "
                     f"{_median(rows, 'raster')} ms), frames {_median(rows, 'frames')}")
    print("\n".join(lines), flush=True)
    ui.out.mkdir(parents=True, exist_ok=True)
    (ui.out / "nav-speed.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")     # kept beside the screenshots
    ui.shot("nav-home")
    # what a person feels as lag: no frame for a while after the click, and frames missing while the screen arrives.
    # Bounds well above what this measures on a Mac (software rendering and slow runners are slower), tight enough
    # that building a whole screen in one frame again fails them.
    # A Mac's own GPU gets the tight bound; a macOS virtual machine (the CI runner: kern.hv_vmm_present, a
    # paravirtual GPU) draws far slower, as software rendering does, and gets the same allowance.
    lim = 1.0 if sys.platform == "darwin" and not _mac_vm() else 2.5
    ui.check(_median(backs, "first") < 25 * lim * ui.slow, f"Back draws its next frame at once (median {_median(backs, 'first')} ms)")
    ui.check(_median(opens, "first") < 25 * lim * ui.slow, f"opening draws its next frame at once (median {_median(opens, 'first')} ms)")
    # The stall held to the bound is the app's own: with a software renderer on Qt's basic loop each frame's pixels
    # are drawn on the interface thread inside its swap (a whole 1440 x 900 frame of Home over the fading design:
    # 70 to 160 ms in the Linux container at two cores, the JS of Back itself 10 to 45 ms), and that drawing is
    # taken out of the gap. On a GPU, or a render thread, nothing is taken out: work is the gap.
    ui.check(_median(backs, "work") < 120 * lim * ui.slow, f"Back draws without a long stall (median gap {_median(backs, 'gap')} ms, "
                                                            f"{_median(backs, 'work')} ms of it the app's)")
    ui.check(_median(opens, "work") < 160 * lim * ui.slow, f"opening draws without a long stall (median gap {_median(opens, 'gap')} ms, "
                                                            f"{_median(opens, 'work')} ms of it the app's)")
