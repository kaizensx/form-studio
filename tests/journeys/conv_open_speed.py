"""Opening a conversation from Home's history: measured (launch B5).

A conversation that made a design opens the workspace with its transcript beside it. Each of RUNS opens is measured as
nav_speed.py measures a design (frames from the press: the first frame, when the workspace is shown, when its last
panel is built, the longest frame gap), and the effects the open workspace keeps alive are counted (shader passes:
shadows, glows, blurs): on a processor-drawn window each is drawn by the CPU every frame. The numbers go to
conv-open-speed.txt beside the screenshots. Under software rendering (scripts/ui_headless.sh: Mesa's llvmpipe) this
is the before and after of B5; on a GPU it only guards against a slow open. FORM_CONV_RUNS sets the runs,
FORM_NAV_REPORT=1 prints each, 2 adds the long gaps, 3 the frames that took over 30 ms to draw (basic render loop).

Measured on llvmpipe, 1440x900, 9 runs (launch B5): built 953 ms, shown 594 ms, longest gap 117 ms, processor time
4332 ms before; a workspace then made about 36,600 objects and every frame of it, drawn while it was still being built,
cost about 80 ms. After (lazy tooltips, spinners, busy sheens, badges, feature tools and palette rows: about 17,400
objects; the workspace built hidden; on a processor-drawn window its panel built with it and no arrival fades) the
numbers are in docs/plans/2026-12-01-launch-1.0.md, row B5.
"""
import contextlib
import io
import os
import time

from _lib import make
from nav_speed import _measure, _median

DATA = "fresh"
RUNS = int(os.environ.get("FORM_CONV_RUNS", "4"))
S = {}
EFFECTS = ("ShaderEffect", "MultiEffect", "FastBlur", "GaussianBlur", "DropShadow")


def effects(ui):
    """Shader effects drawn in the window now: visible items whose class is an effect (Qt's and QML subclasses of one),
    counted by the component that holds them (Shadow, Glow, ...)."""
    from collections import Counter
    out = Counter()
    for it in ui._walk(ui.win.contentItem()):
        cls = it.metaObject().className()
        if any(e in cls for e in EFFECTS) and it.isVisible() and it.opacity() > 0.001:
            p = it.parentItem()
            owner = p.metaObject().className().split("_QML")[0] if p is not None else "?"
            out[owner] += 1
    return out


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    pid = make(ui, "dock", "Open speed dock", open=False)
    store = ui.studio.chat.store
    c = store.create(project=pid, title="Dock for the hallway")
    for i in range(6):                                      # a transcript of a few turns, as a real one
        store.append(c["id"], {"t": "user", "text": f"Make the lip {6 + i} mm and keep the cable channel"})
        store.append(c["id"], {"t": "text", "text": "Changed the lip and rebuilt it. The cable channel is unchanged; "
                                                    "the fit check passes with 0.3 mm clearance on each side."})
    S["cid"], S["pid"] = c["id"], pid
    ui.run_js("Store.reloadStudio(); Store.loadConvs(); Store.homeHistory = true")
    ui.wait_until(lambda: row(ui) is not None, 15, "the conversation in Home's history")
    ui.settle(800)


def row(ui):
    return next((r for r in ui.find_all(name="historyRow") if (r.property("modelData") or {}).get("id") == S.get("cid")), None)


def journey_open(ui):
    opens, live = [], []
    for _ in range(RUNS):
        r = ui.wait_until(lambda: row(ui), 10, "the history row")
        ui.settle(400)
        buf = io.StringIO()                          # FORM_NAV_REPORT=2: where the long gaps were (nav_speed prints them)
        c0 = time.process_time()                     # the processor time the whole app spent (every thread)
        with contextlib.redirect_stdout(buf):
            opens.append(_measure(ui, r, 0.5, "work",
                                  lambda: ui.js("!!Store.viewer && !!Store.view && !!Store.data && Store.convId === %r" % S["cid"]) is True,
                                  lambda: ui.exists("program") and ui.exists("talkFeed")))
        opens[-1]["cpu"] = round((time.process_time() - c0) * 1000, 1)
        S.setdefault("gaps", []).append(buf.getvalue().strip())
        ui.idle(60)
        ui.settle(800)
        live.append(effects(ui))
        S["by"] = live[-1]
        ui.run_js("Store.home()")
        ui.wait_until(lambda: ui.store.get("screen") == "home" and row(ui) is not None, 20, "Home again")
        ui.settle(600)
    cpu = ui.cpu_drawn()
    line = (f"conv open ({'processor' if cpu else 'GPU'}-drawn, {ui.win.width()}x{ui.win.height()}): median first frame "
            f"{_median(opens, 'first')} ms, shown {_median(opens, 'shown')} ms, built {_median(opens, 'built')} ms, "
            f"longest frame gap {_median(opens, 'gap')} ms, longest frame drawn {_median(opens, 'raster')} ms, "
            f"frames {_median(opens, 'frames')} ({_median(opens, 'heavy')} drawn in over 40 ms before it was built), processor time {_median(opens, 'cpu')} ms; shader effects alive in the open workspace {sorted(sum(c.values()) for c in live)[len(live) // 2]} "
            f"({', '.join(f'{k} {v}' for k, v in S['by'].most_common())})")
    lines = [line] + ([f"  {o}" for o in opens] if os.environ.get("FORM_NAV_REPORT") else []) + [g for g in S.get("gaps", []) if g]
    print("measure " + "\n".join(lines), flush=True)
    ui.out.mkdir(parents=True, exist_ok=True)
    (ui.out / "conv-open-speed.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    # a bound for a slow open, generous: the numbers are the point
    ui.check(_median(opens, "built") < 6000 * ui.slow, f"the workspace is built in {_median(opens, 'built')} ms")
    ui.no_warnings()
