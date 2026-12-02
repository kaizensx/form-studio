"""The frame grid (docs/design/directions/i/IA.md, "The frame grid"), measured on every screen at 1440, 1280 and 1100.

The top row: the design capsule, the document tabs, the modes and the tools capsule are one height, one radius and
one centre line, with the same gap between neighbours; the words in them share a baseline. The ribbon is the second
row, across the window between its gutters (within 1 px); the column, the pane and the view cube start on one line
under it; the rail is a strip in the open column or a centred capsule; the ribbon's groups are spread evenly on one
centre line; every capsule under the ribbon stands on the stage's edges (_layout.py, owner-fix-1). Then the tour:
Home, the first run, each mode with the column open and folded, the Bench open (list and tiles), the compare sheet,
Settings (General, Modules, About and licences), the shortcuts, the palette and the Overview (Brief, Knowledge),
each pictured whole at 200 % (FORM_CRAFT_OUT) with a 200 % crop of the top row and of the head of the stage.
FORM_FRAME_REPORT=1 prints the numbers and checks nothing (the before pictures of a pass)."""
import json
import os
from pathlib import Path

import _layout
from _lib import make, toasts_gone, wait_job

DATA = "fresh"
TALK = [{"t": "user", "text": "make it a little taller", "local": True},
        {"t": "text", "text": "Done as revision 2.", "local": True}]
REPORT = os.environ.get("FORM_FRAME_REPORT") == "1"
TOP = ("titleCapsule", "docTabs", "stageTabs", "toolsCapsule")


def _out():
    out = os.environ.get("FORM_CRAFT_OUT")
    return Path(out) if out else None


def picture(ui, name, region=None):
    """The window (or a region of it, in window points) at 200 %."""
    out = _out()
    if out is None:
        return
    from PySide6.QtCore import QRect, Qt
    # the pointer goes to the window's bottom corner first: no tooltip and no hover light is pictured
    ui.hover((4, ui.win.height() - 4))
    ui._pump(260)
    img = ui.grab()
    if img.isNull():
        return
    dpr = img.devicePixelRatio() or 1.0
    x, y, w, h = region or (0, 0, ui.win.width(), ui.win.height())
    w, h = min(w, ui.win.width() - x), min(h, ui.win.height() - y)
    c = img.copy(QRect(int(x * dpr), int(y * dpr), int(w * dpr), int(h * dpr)))
    c = c.scaled(int(w * 2), int(h * 2), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    out.mkdir(parents=True, exist_ok=True)
    c.save(str(out / f"{name}-{ui.win.width()}-{os.environ.get('FORM_APPEARANCE', 'dark')}.png"))


def screen(ui, name, top=True):
    ui.settle(700)
    picture(ui, name)
    if top:
        picture(ui, name + "-top", (0, 0, ui.win.width(), 136))


def box(ui, name):
    from PySide6.QtCore import QPointF
    it = ui.find(name=name)
    if it is None or not it.property("visible") or it.width() <= 0:
        return None
    p = it.mapToScene(QPointF(0, 0))
    return {"x": p.x(), "y": p.y(), "w": it.width(), "h": it.height(), "r": it.property("radius")}


def top_row(ui, what):
    """Every capsule of the top row: one height, one radius, one centre line, equal gaps."""
    caps = [(n, box(ui, n)) for n in TOP]
    caps = [(n, b) for n, b in caps if b]
    line = ", ".join(f"{n} {b['x']:.0f}+{b['w']:.0f} y {b['y']:.1f} h {b['h']:.1f} r {b['r']}" for n, b in caps)
    print(f"TOP {what} {ui.win.width()}: {line}", flush=True)
    order = sorted(caps, key=lambda c: c[1]["x"])
    gaps = [round(b["x"] - (a["x"] + a["w"]), 1) for (_, a), (_, b) in zip(order, order[1:])]
    print(f"TOP {what} {ui.win.width()}: gaps {gaps}", flush=True)
    if REPORT:
        return caps
    hs = {round(b["h"], 1) for _, b in caps}
    ui.check(len(hs) == 1, f"{what}: every top-row capsule is one height: {line}")
    rs = {round(float(b["r"] or 0), 1) for _, b in caps}
    ui.check(len(rs) == 1, f"{what}: every top-row capsule has one radius: {line}")
    cs = {round(b["y"] + b["h"] / 2, 1) for _, b in caps}
    ui.check(len(cs) == 1, f"{what}: every top-row capsule stands on one centre line: {line}")
    # neighbours that sit side by side are the same gap apart (the modes stand on the window's centre line when
    # there is room, so only the design capsule and its tabs are a pair)
    names = [n for n, _ in order]
    if "docTabs" in names:
        i = names.index("docTabs")
        ui.check(abs(gaps[i - 1] - 8) <= 0.5, f"{what}: the tabs are 8 px from the design capsule: {gaps}")
    if "stageTabs" in names and 0 < names.index("stageTabs") < len(names) - 1:
        i = names.index("stageTabs")
        ui.check(abs(gaps[i - 1] - gaps[i]) <= 1, f"{what}: the modes have the same gap on both sides: {gaps}")
    for g in gaps:
        ui.check(g >= 8 - 0.5, f"{what}: no two top-row capsules closer than 8 px: {gaps}")
    return caps


def baselines(ui, what):
    """The words of the top row: the design's name, a tab's title, a mode's title and the search key on one baseline."""
    from PySide6.QtCore import QPointF
    out = {}
    for name in ("designName", "docTabTitle", "stageTitle", "searchKey"):
        it = ui.find(name=name)
        if it is None or not it.property("visible"):
            continue
        out[name] = round(it.mapToScene(QPointF(0, 0)).y() + it.property("baselineOffset"), 1)
    print(f"BASE {what} {ui.win.width()}: {out}", flush=True)
    if not REPORT and len(out) > 1:
        ui.check(max(out.values()) - min(out.values()) <= 1.0, f"{what}: the top row's words share a baseline within 1 px: {out}")


def ribbon(ui, what):
    """The ribbon centred in its band (the column or folded rail to the view cube), within 2 px."""
    r = ui.find(name="toolRibbon")
    if r is None or not r.property("visible"):
        return
    b = box(ui, "toolRibbon")
    l, rr = r.property("bandL"), r.property("bandR")
    if l is None or rr is None:
        print(f"RIBBON {what} {ui.win.width()}: at {b['x']:.0f}+{b['w']:.0f}, no band", flush=True)
        return
    left, right = b["x"] - l, rr - (b["x"] + b["w"])
    print(f"RIBBON {what} {ui.win.width()}: band {l:.0f}..{rr:.0f}, ribbon {b['x']:.0f}+{b['w']:.0f}, "
          f"room left {left:.1f}, right {right:.1f}", flush=True)
    if not REPORT:
        ui.check(abs(left - right) <= 2, f"{what}: the ribbon is centred in its band: {left:.1f} left, {right:.1f} right")
        ui.check(left >= -0.5 and right >= -0.5, f"{what}: the ribbon stays inside its band")


def steady(ui):
    """Until the ribbon stops moving (a column that folds glides the band for a moment)."""
    last = [None]

    def same():
        b = box(ui, "toolRibbon")
        now = (round(b["x"]), round(b["w"])) if b else None
        ok = now == last[0]
        last[0] = now
        ui._pump(120)
        return ok
    ui.wait_until(same, 5, "the ribbon to stand still")


# the capsules that open under the ribbon, each from its tool (Workspace.toolRun)
UNDER_TOOLS = ("measure", "section", "analyze", "assembly", "history", "transform")
WS = ("(function(){var w=null;(function f(x){if(w||!x)return;if(x.objectName==='workspace'){w=x;return}"
      "var k=x.children||[];for(var i=0;i<k.length;i++)f(k[i])})(win.contentItem);return w})()")


def under_ribbon(ui, what, col):
    """Each capsule under the ribbon: the ribbon's left edge and width, one line high; a 200 % crop of each."""
    for t in UNDER_TOOLS:
        if t == "assembly" and not ui.js("!!Store.assembly"):
            continue
        if t == "transform":
            ui.run_js("Store.setStage('shape')")
            ui.settle(400)
        ui.js(WS + ".toolRun(%r) || 1" % t)
        ui.settle(700)
        _layout.under(ui, f"{what} {t}", report=REPORT)
        picture(ui, f"under-{t}-{'col' if col else 'folded'}", (0, 60, ui.win.width(), 220))
        ui.js(WS + ".setTool('select') || 1")
        ui.run_js("Store.timelineOpen = false; Store.setStage('prove')")
        ui.settle(300)


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    for w, h in ((1440, 900), (1280, 800), (1100, 700)):
        ui.resize(w, h)
        screen(ui, "home-empty")
    ui.resize(1440, 900)
    pid = make(ui, "enclosure", "Board enclosure", purpose="model")
    ui.wait_until(lambda: ui.js("!!Store.viewer && !Store.viewer.revealing && Store.buildOf === 0") is True, 60, "the build-up to end")
    toasts_gone(ui)
    # a second revision and a compare tab, so the tab strip has something in it
    d = ui.api("/projects/" + pid)
    ui.api("/projects/" + pid + "/commit", {"values": {"inner_h": 32.0}, "provenance": {}, "note": "taller", "origin": "user",
                                            "expect_head": d["project"]["head"]})
    wait_job(ui, pid)
    ui.run_js("Store.refresh(true)")
    ui.wait_until(lambda: ui.js("Store.project.head") == 2, 20, "r02")
    ui.run_js("Store.setStage('release'); Store.compareWith(1)")
    ui.wait_until(lambda: ui.exists("docTab-compare:1"), 10, "the compare's tab")
    ui.run_js("Frame.activate('design')")
    for w, h in ((1440, 900), (1280, 800), (1100, 700)):
        ui.resize(w, h)
        for col in (True, False):
            ui.run_js("Store.talkOpen = true; Store.chatItems = %s; Store.talkCalm = %s; Store.overview = false; Store.benchOpen = false; "
                      "Store.openSheet(null)" % (json.dumps(TALK) if col else "[]", "false" if col else "true"))
            for mode in ("shape", "prove", "release", "document"):
                ui.run_js("Store.setStage(%r)" % mode)
                ui.settle(600)
                toasts_gone(ui)
                what = f"{mode}{' col' if col else ''}"
                top_row(ui, what)
                baselines(ui, what)
                ribbon(ui, what)
                steady(ui)
                _layout.rail(ui, what, report=REPORT)
                _layout.ribbon(ui, what, report=REPORT)
                _layout.rows(ui, what, report=REPORT)
                screen(ui, f"work-{mode}-{'col' if col else 'folded'}")
                if mode == "prove":
                    under_ribbon(ui, what, col)
            picture(ui, f"rail-{'col' if col else 'folded'}", (0, 60, 140, ui.win.height() - 60))
            ui.run_js("Store.setStage('shape')")
        # the sheets
        for name, code in (("bench-list", "Store.benchOpen = true"),
                           ("overview-brief", "Store.benchOpen = false; Store.overviewPage = 'brief'; Store.overview = true"),
                           ("overview-knowledge", "Store.overviewPage = 'knowledge'; Store.overview = true"),
                           ("compare", "Store.overview = false; Store.openSheet('compare', { a: 1, b: 2 })"),
                           ("settings-general", "Store.openSettings('general')"),
                           ("settings-modules", "Store.openSettings('software')"),
                           ("settings-about", "Store.openSettings('about')"),
                           ("shortcuts", "Store.openSheet('shortcuts')"),
                           ("about", "Store.openSheet('about')"),
                           ("palette", "Store.openSheet(null); Store.paletteOpen = true")):
            ui.run_js(code)
            ui.settle(900)
            screen(ui, name, top=False)
        ui.run_js("Store.paletteOpen = false")
        ui.settle(300)
    ui.resize(1440, 900)
    ui.run_js("Store.home()")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    for w, h in ((1440, 900), (1280, 800), (1100, 700)):
        ui.resize(w, h)
        screen(ui, "home-shelf")
    ui.resize(1440, 900)
    ui.run_js("Store.startFirstRun(true)")
    ui.settle(1200)
    for step in ("welcome", "agent", "purpose", "try"):
        ui.run_js("Store.firstRunStep(%r)" % step)
        ui.settle(900)
        screen(ui, "firstrun-" + step, top=False)
    ui.run_js("Store.finishFirstRun('skipped')")
    ui.settle(400)
