"""The tool dock by mode (docs/design/directions/i/IA.md, decision 8) and the tool capsule (decision 9).

Four tools are always there and never move: Select, Measure, Section, Annotate. Under a thin rule stand the tools of
the mode you are in. Changing mode cross-fades that group in 180 ms: the four stay where they are, and nothing else
on the stage moves. The options of the active tool are one capsule at the head of the stage, in the same place for
every tool. Each mode's tools answer to their keys in that mode only. Idle, the dock and the capsule redraw nothing.
There is no dock: the four are the ribbon's first group, and folded (its eye) the ribbon is a small capsule at its row's
right end with the four, More and Show. The capsule shows only while a tool has something to say, one line sized to
its content."""
import os

from _lib import goto, phone_dock, toasts_gone

DATA = "fresh"


def rect(ui, name):
    it = ui.item(name) if isinstance(name, str) else name
    p = it.mapToScene(it.boundingRect().topLeft())
    return (round(p.x(), 1), round(p.y(), 1), round(it.width(), 1), round(it.height(), 1))


def crop(ui, items, name, pad=10):
    out = os.environ.get("FORM_CRAFT_OUT")
    if not out:
        return
    from pathlib import Path
    from PySide6.QtCore import QRect, Qt
    ui._pump(80)
    img = ui.grab()
    dpr = img.devicePixelRatio() or 1.0
    rs = [rect(ui, i) for i in items]
    x0, y0 = min(r[0] for r in rs) - pad, min(r[1] for r in rs) - pad
    x1, y1 = max(r[0] + r[2] for r in rs) + pad, max(r[1] + r[3] for r in rs) + pad
    r = QRect(int(x0 * dpr), int(y0 * dpr), int((x1 - x0) * dpr), int((y1 - y0) * dpr))
    c = img.copy(r).scaled(int(r.width() * 2 / dpr), int(r.height() * 2 / dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    Path(out).mkdir(parents=True, exist_ok=True)
    col = "col" if ui.js("Store.talkCol > 0") else "folded"
    c.save(str(Path(out) / f"{name}-{ui.win.width()}-{col}-{os.environ.get('FORM_APPEARANCE', 'dark')}.png"))


def frames(ui, ms):
    """How many frames the window draws in ms while nothing is touched (the journeys' own perf method)."""
    n = [0]

    def tick():
        n[0] += 1
    ui.win.frameSwapped.connect(tick)
    ui._pump(ms)
    ui.win.frameSwapped.disconnect(tick)
    return n[0]


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    phone_dock(ui)
    ui.wait_until(lambda: ui.js("!!Store.viewer && !Store.viewer.revealing && Store.buildOf === 0") is True, 60, "the build-up to end")
    toasts_gone(ui)
    goto(ui, "shape")
    ui.settle(500)
    # ── with the ribbon (the default) the four are its first group and there is no dock; the mode's tools follow ──
    ui.check(ui._shown(ui.item("toolRibbon")), "the ribbon shows by default")
    ui.check(not ui.exists("toolDock"), "no dock while the ribbon shows")
    for mode, first in (("prove", "analyze"), ("release", "render"), ("document", "views"), ("shape", "sketch")):
        ui.click("stage-" + mode)
        ui.wait_until(lambda: ui.exists("ribbon-" + first), 3, f"{mode}: {first} in the ribbon")
        ui.settle(250)
        for t in ("select", "measure", "section", "annotate"):
            ui.check(ui.exists("ribbon-" + t), f"{mode}: {t} at the ribbon's left end")
    # an idle tool leaves no capsule: a map's Analyze goes with the map, and Check's tools stay in Check
    ui.click("stage-prove")
    ui.run_js("Store.setAnalysis('thickness')")
    ui.wait_until(lambda: ui.js("Ws.tool") == "analyze" and ui.exists("toolCapsule"), 30, "a map takes Analyze with it")
    c = rect(ui, "toolCapsule")
    ui.check(c[3] <= 40.5, f"the capsule is one line, about 40 px: {c}")
    sl, sr = ui.js("Frame.stageL"), ui.js("Frame.stageR")       # under the ribbon, on the stage's edges (owner-fix-1)
    ui.check(abs(c[0] - sl) <= 1 and abs(c[0] + c[2] - sr) <= 1, f"on the stage's edges, under the ribbon: {c} / {sl}..{sr}")
    ui.run_js("Store.setAnalysis('')")
    ui.wait_until(lambda: ui.js("Ws.tool") == "select" and not ui.exists("toolCapsule"), 3, "the map gone: Select, no capsule")
    ui.click("ribbon-analyze")
    ui.wait_until(lambda: ui.exists("toolCapsule"), 3, "Analyze picked by hand: its capsule")
    ui.click("stage-shape")
    ui.wait_until(lambda: ui.js("Ws.tool") == "select" and not ui.exists("toolCapsule"), 3, "Design: Check's tool put down, no capsule")
    # the rest of this journey is the ribbon folded by its eye (remembered): a small capsule at the right end of its
    # row with the four, More and Show; there is no dock, and nothing goes to the stage's left edge
    ui.hover("ribbonHide")                           # the pointer arrives first: a mode's tooltip just above is gone
    ui.settle(200)
    ui.click("ribbonHide")
    ui.wait_until(lambda: ui.item("ribbonHide").property("label") == "Show tools", 3, "the ribbon folded")
    ui.settle(900)
    ui.check(not ui.exists("toolDock") and not ui.exists("railSelect"), "folded: no dock at the stage's left edge")
    stage = (rect(ui, "viewCube"), rect(ui, "programPane")[0], ui.js("Store.viewer.insetLeft"))
    four = [rect(ui, "ribbon-" + n) for n in ("select", "measure", "section", "annotate")]
    cap = rect(ui, "toolRibbon")
    ui.check(cap[0] > ui.win.width() / 2, f"folded: the capsule stands at the row's right end: {cap}")

    # ── each mode: the four have not moved; the mode's tools are under More; the mode's tools fade in, nothing jumps ──
    for mode in ("prove", "release", "document", "shape"):
        ui.click("stage-" + mode)
        ui.settle(450)
        ui.eq([rect(ui, "ribbon-" + n) for n in ("select", "measure", "section", "annotate")], four, f"{mode}: the four universal tools have not moved")
        ui.eq(rect(ui, "toolRibbon"), cap, f"{mode}: the folded capsule has not moved")
        ui.eq((rect(ui, "viewCube"), rect(ui, "programPane")[0], ui.js("Store.viewer.insetLeft")), stage, f"{mode}: nothing on the stage moved")
        ui.check(ui._shown(ui.item("ribbonMore")), f"{mode}: More holds the mode's tools")
        crop(ui, ["toolRibbon"], "folded-" + mode)
    ui.shot("dock-design")

    # ── the capsule: one place for every tool's options ──
    at = None
    for name, bar, title in (("ribbon-measure", "measureBar", "Measure"), ("ribbon-section", "sectionBar", "Section"), ("ribbon-annotate", "annotateBar", "Annotate")):
        ui.click(name)
        ui.wait_until(lambda: ui.exists(bar) and ui._shown(ui.item(bar)), 3, f"the options of {title}")
        ui.settle(120)
        c = rect(ui, "toolCapsule")
        ui.eq(ui.texts(ui.item("toolCapsule"))[0], title, "the capsule names the tool")
        ui.check(at is None or (c[0], c[1]) == at, f"{title}: the capsule stands where the last one stood: {c} / {at}")
        at = (c[0], c[1])
        sl, sr = ui.js("Frame.stageL"), ui.js("Frame.stageR")
        ui.check(abs(c[0] - sl) <= 1 and c[1] >= cap[1] + cap[3], f"{title}: under the row, on the stage's left edge: {c}")
        ui.check(c[0] + c[2] <= sr + 1, f"{title}: clear of the view cube: {c}")
        crop(ui, ["toolCapsule"], "capsule-" + title.lower())
    ui.click("ribbon-select")
    ui.wait_until(lambda: not ui.exists("toolCapsule"), 3, "no capsule with Select")

    # ── keys: the mode's tools answer in their mode only ──
    ui.click("ribbon-select")
    ui.key("Shift+F")
    ui.wait_until(lambda: ui.js("Ws.tool") == "annotate" and ui.js("Ws.want") == "fillet" and ui.store.get("selMode") == "edge", 3, "Shift+F: Fillet picks edges")
    ui.eq(ui.texts(ui.item("toolCapsule"))[0], "Fillet", "the capsule names it")
    crop(ui, ["toolRibbon", "toolCapsule"], "dock-fillet")
    ui.key("Shift+H")
    ui.wait_until(lambda: ui.js("Ws.want") == "hole" and ui.store.get("selMode") == "face", 3, "Shift+H: Hole picks a face")
    ui.check(ui.item("ribbonMore").property("marked") is True, "More is marked: Hole, one of its tools, is in use")
    ui.key("Escape")
    ui.wait_until(lambda: ui.js("Ws.tool") == "select" and ui.js("Ws.want") == "", 3, "Esc hands back to Select")
    ui.key("S")
    ui.wait_until(lambda: ui.js("Store.sketchHost.picking") is True, 3, "S: Sketch waits for a face or a plane")
    ui.eq(rect(ui, "sketchCapsule")[:2], at, "the sketch's capsule stands in the same place")
    crop(ui, ["toolRibbon", "sketchCapsule"], "dock-sketch-pick")
    ui.key("Escape")
    ui.wait_until(lambda: ui.js("Store.sketchHost.picking") is False, 3, "Esc leaves it")
    # A, E and T are Check's tools: from Design their key goes to Check and More shows one of its tools in use
    ui.key("A")
    ui.wait_until(lambda: ui.store.get("mode") == "prove" and ui.js("Ws.tool") == "analyze", 3, "A from Design: Analyze, in Check")
    ui.wait_until(lambda: ui.item("ribbonMore").property("marked") is True, 3, "More is marked: Analyze")
    ui.key("V")
    goto(ui, "shape")
    ui.key("T")
    ui.wait_until(lambda: ui.store.get("mode") == "prove" and ui.js("Ws.tool") == "history", 3, "T from Design: History, in Check")
    ui.wait_until(lambda: ui.item("ribbonMore").property("marked") is True, 3, "More is marked: History")
    ui.key("V")
    goto(ui, "prove")
    ui.settle(300)
    ui.key("S")
    ui.key("Shift+F")
    ui.settle(200)
    ui.check(ui.js("Store.sketchHost.picking") is False and ui.js("Ws.want") == "", "Design's keys do nothing in Check")
    ui.key("A")
    ui.wait_until(lambda: ui.js("Ws.tool") == "analyze", 3, "A: Analyze in Check")
    ui.eq(ui.texts(ui.item("toolCapsule"))[0], "Analyze", "the capsule names it")
    crop(ui, ["toolRibbon", "toolCapsule"], "dock-analyze")
    ui.key("V")
    goto(ui, "document")
    ui.settle(300)
    ui.key("W")
    ui.wait_until(lambda: ui.js("Ws.tool") == "views", 3, "W: Views in Document")
    ui.click_text("Front", within=ui.item("viewsBar"))
    ui.wait_until(lambda: ui.store.get("viewName") == "front", 3, "the front view")
    ui.key("V")
    goto(ui, "shape")
    ui.wait_until(lambda: ui.js("Ws.tool") == "select", 3, "Select again")
    ui.js("Store.setView('iso')")

    # ── idle: with a tool's capsule open and nothing touched, the window draws nothing ──
    ui.click("ribbon-measure")
    ui.hover("viewport", 0.5, 0.2)
    ui.settle(1500)
    n = frames(ui, 2000)
    print(f"DOCK IDLE: {n} frames in 2 s with the Measure capsule open", flush=True)
    ui.check(n <= 2, f"idle redraws with the capsule open: {n} frames in 2 s")
    ui.click("ribbon-select")
    ui.click("ribbonHide")
    ui.wait_until(lambda: ui.item("ribbonHide").property("label") == "Hide tools" and ui._shown(ui.item("ribbon-sketch")), 3, "the ribbon unfolded")
