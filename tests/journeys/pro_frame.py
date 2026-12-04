"""The pro frame around a design: the labelled ribbon per mode, the document tabs, the project rail.

- The ribbon: at the head of the stage, the four universal tools first (icons, never in More), then the mode's tools
  with their labels in captioned groups; there is no dock while it shows. A tool whose feature kind the engine does
  not list is not shown, and appears when it is listed. Keys are in the tooltips. Nothing wraps: in a narrow window
  groups lose their labels, then the captions go, then tools move into More. The options capsule of a tool stands at
  the ribbon's right end when the line has room, else under its left end. Hide folds it to a small capsule at its row's
  right end (remembered: a design opened again still has it folded); the row and the stage's head stay where they are.
- The tabs: the model is always there; a result opened anywhere is a tab; tabs switch with ⌘1..9 (Alt elsewhere),
  close and reorder, and come back when the design is opened again.
- The rail: Home, the Bench, recent designs with their conversation counts, Trash and Settings. Folded it is 44 px
  and the stage keeps its width; opened it is 220 px, remembered.
Pictures (FORM_CRAFT_OUT): the ribbon, the tabs and the rail at each window size, column open and folded."""
import json
import os
import time

from _lib import TAB_KEY, click_stage, make, open_project, tool, toasts_gone, wait_job

DATA = "fresh"
TALK = [{"t": "user", "text": "make it a little taller", "local": True},
        {"t": "text", "text": "Done as revision 2.", "local": True}]
S = {}


def rect(ui, name):
    it = ui.item(name) if isinstance(name, str) else name
    p = it.mapToScene(it.boundingRect().topLeft())
    return (round(p.x(), 1), round(p.y(), 1), round(it.width(), 1), round(it.height(), 1))


def crop(ui, items, name, pad=10, rest=True):
    out = os.environ.get("FORM_CRAFT_OUT")
    if not out:
        return
    if rest:                                   # the pointer off the controls: no tooltip over the picture
        ui.hover("viewport", 0.55, 0.62)
        ui.settle(250)
    from pathlib import Path
    from PySide6.QtCore import QRect, Qt
    ui._pump(80)
    img = ui.grab()
    dpr = img.devicePixelRatio() or 1.0
    rs = [rect(ui, i) for i in items if ui.exists(i)]
    if not rs:
        return
    x0, y0 = max(0, min(r[0] for r in rs) - pad), max(0, min(r[1] for r in rs) - pad)
    x1, y1 = max(r[0] + r[2] for r in rs) + pad, max(r[1] + r[3] for r in rs) + pad
    r = QRect(int(x0 * dpr), int(y0 * dpr), int((x1 - x0) * dpr), int((y1 - y0) * dpr))
    c = img.copy(r).scaled(int(r.width() * 2 / dpr), int(r.height() * 2 / dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    Path(out).mkdir(parents=True, exist_ok=True)
    col = "col" if ui.js("Store.talkCol > 0") else "folded"
    c.save(str(Path(out) / f"{name}-{ui.win.width()}-{col}-{os.environ.get('FORM_APPEARANCE', 'dark')}.png"))


def whole(ui, name):
    out = os.environ.get("FORM_CRAFT_OUT")
    if out:
        from pathlib import Path
        Path(out).mkdir(parents=True, exist_ok=True)
        col = "col" if ui.js("Store.talkCol > 0") else "folded"
        ui._pump(80)
        ui.grab().save(str(Path(out) / f"{name}-{ui.win.width()}-{col}-{os.environ.get('FORM_APPEARANCE', 'dark')}.png"))


def frames(ui, ms):
    n = [0]

    def tick():
        n[0] += 1
    ui.win.frameSwapped.connect(tick)
    ui._pump(ms)
    ui.win.frameSwapped.disconnect(tick)
    return n[0]


def free(ui):
    return ui.js("(function(){var v=Store.viewer;return [v.width-v.insetLeft-v.insetRight, v.height-v.insetTop-v.insetBottom, v.insetTop]})()")


def listed(ui):
    """The ids of the tools the ribbon has for the mode in front, in its band or behind its More."""
    groups = ui.item("toolRibbon").property("groups")
    groups = groups.toVariant() if hasattr(groups, "toVariant") else groups
    return [t["id"] for g in groups for t in g["tools"]]


def column(ui, on):
    ui.run_js("Store.talkOpen = true; Store.chatItems = %s; Store.talkCalm = %s" % (json.dumps(TALK), "false" if on else "true"))
    ui.settle(1300)


def journey_ribbon(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    S["pid"] = make(ui, "storage_box", "Parts box", purpose="model")
    ui.wait_until(lambda: ui.js("!!Store.viewer && !Store.viewer.revealing && Store.buildOf === 0") is True, 60, "the build-up to end")
    toasts_gone(ui)
    ui.click("stage-shape")
    ui.settle(400)
    ui.check(ui.exists("toolRibbon") and ui._shown(ui.item("toolRibbon")), "the ribbon is at the head of the stage")
    r = rect(ui, "toolRibbon")
    ui.eq(r[3], 40.0, "one slim band")
    # the second row of the frame: across the window, and the view cube under it (owner-fix-1)
    ui.check(abs(r[0] - 20) <= 1 and abs(r[0] + r[2] - (ui.win.width() - 20)) <= 1, f"across the window between its gutters: {r}")
    ui.check(rect(ui, "viewCube")[1] >= r[1] + r[3], f"the view cube under it: {r}")
    # the four universal tools are the ribbon's first group, icons only; no dock on the stage
    ui.check(not ui.exists("toolDock"), "no dock while the ribbon shows")
    for t in ("select", "measure", "section", "annotate"):
        ui.check(ui._shown(ui.item("ribbon-" + t)), f"{t} in the ribbon's first group")
        ui.eq(ui.item("ribbon-" + t).property("compact"), True, f"{t}: an icon, its name in the tooltip")

    # ── each mode: its groups, captioned; the tools that have an engine; keys in the tooltips ──
    want = {"shape": ({"create": ["sketch", "extrude", "cut", "revolve"], "modify": ["fillet", "chamfer", "hole", "pattern", "shell"],
                       "insert": ["part", "text"]}, []),
            "prove": ({"common": ["section"], "inspect": ["analyze", "mass"], "review": ["history"]}, []),
            "release": ({"output": ["render"]}, ["slice", "plates"]),
            "document": ({"sheets": ["views", "dims"], "picture": ["frame"]}, [])}
    four = [rect(ui, "ribbon-" + n) for n in ("select", "measure", "section", "annotate")]
    for mode, (groups, absent) in want.items():
        # every value the tools' opacity takes on the way, from the item's own signal (a slow machine draws few frames)
        body, seen = ui.item("ribbonBody"), []

        def took():
            seen.append(body.opacity())
        body.opacityChanged.connect(took)
        ui.click("stage-" + mode)
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < 0.35:
            ui._pump(16)
        body.opacityChanged.disconnect(took)
        ui.settle(300)
        if mode != "shape":
            ui.check(ui.faded(seen), f"{mode}: the tools cross-fade, they do not cut: {seen[:6]}")
        for g, ids in groups.items():
            ui.check(ui.exists("ribbonGroup-" + g), f"{mode}: the {g} group")
            for t in ids:
                ui.check(ui.exists("ribbon-" + t) or ui.exists("ribbonMore"), f"{mode}: {t} in the ribbon (or its More)")
        for t in absent:
            ui.check(t not in listed(ui), f"{mode}: {t} is not shown: it does not apply to this design")
        ui.eq([rect(ui, "ribbon-" + n) for n in ("select", "measure", "section", "annotate")], four, f"{mode}: the four have not moved")
        ui.eq(listed(ui).count("section"), 1, f"{mode}: Section once, in the first group")
        ui.eq(rect(ui, "toolRibbon")[3], 40.0, f"{mode}: one line, nothing wraps")
        crop(ui, ["toolRibbon"], "ribbon-" + mode)
    ui.click("stage-shape")
    ui.settle(300)
    ui.eq(ui.item("ribbon-sketch").property("keys"), "S", "Sketch says its key")
    ui.eq(ui.item("ribbon-fillet").property("keys"), "Shift+F", "Fillet says its key")
    # (the band gives up its captions when it is short of room: with the four first, it does so in more windows)
    plan = ui.item("toolRibbon").property("plan")
    plan = plan.toVariant() if hasattr(plan, "toVariant") else plan
    if plan["caps"]:
        ui.check(ui.exists("ribbonCaption-create") and ui.item("ribbonCaption-create").property("text") == "Create", "the Create caption")

    # ── a tool waits for its feature kind: the capability check reads GET /studio feature_kinds ──
    kinds = ui.js("Store.studio.feature_kinds")
    ui.check(isinstance(kinds, list) and "fillet" in kinds and "extrude" in kinds, f"the engine lists its feature kinds: {kinds}")
    on = {"sweep": "sweep", "loft": "loft", "rib": "rib", "mirror": "mirror", "draft": "draft", "split": "split",
          "move_face": "move_face", "plane": "datum_plane", "axis": "datum_axis"}
    for t, k in on.items():
        ui.eq(t in listed(ui), k in kinds, f"{t} is shown exactly when the engine builds {k}")
    ui.run_js("Store.studio = Object.assign({}, Store.studio, { feature_kinds: Store.studio.feature_kinds.filter("
              "function (k) { return k !== 'sweep' && k !== 'mirror' }) })")
    ui.wait_until(lambda: "sweep" not in listed(ui) and "mirror" not in listed(ui), 3, "an engine without sweep and mirror: no Sweep, no Mirror")
    ui.run_js("Store.reloadStudio()")
    ui.wait_until(lambda: ("sweep" in listed(ui)) == ("sweep" in kinds), 5, "the engine's own list again")
    if "sweep" in kinds:                      # it has no panel in the window: the request is written in the conversation
        tool(ui, "sweep")
        ui.wait_until(lambda: "sweep" in (ui.js("Store.chatRecall") or "").lower(), 3, "Sweep writes its request in the conversation")
        ui.run_js("Store.chatRecall = ''; Store.talkCalm = true")
        click_stage(ui)                       # the keyboard back on the part
        ui.settle(900)

    # ── the tools work from the ribbon ──
    tool(ui, "fillet")
    ui.wait_until(lambda: ui.js("Ws.tool") == "annotate" and ui.js("Ws.want") == "fillet", 3, "Fillet from the ribbon picks edges")
    ui.check(ui.item("ribbon-fillet").property("active") is True, "the ribbon lights Fillet")
    c, r = rect(ui, "toolCapsule"), rect(ui, "toolRibbon")
    # one line under the ribbon, on the stage's edges (owner-fix-1)
    ui.check(c[3] <= 40.5, f"the capsule is one line: {c}")
    sl, sr = ui.js("Frame.stageL"), ui.js("Frame.stageR")
    ui.check(c[1] >= r[1] + r[3] and abs(c[0] - sl) <= 1 and abs(c[0] + c[2] - sr) <= 1, f"the capsule under the ribbon, on the stage's edges: {c} / {sl}..{sr}")
    ui.check(c[0] + c[2] <= rect(ui, "viewCube")[0] - 4, f"the capsule clear of the view cube: {c}")
    crop(ui, ["toolRibbon", "toolCapsule"], "ribbon-fillet")
    ui.key("Escape")
    ui.wait_until(lambda: ui.js("Ws.tool") == "select", 3, "Esc hands back to Select")
    ui.key("S")
    ui.wait_until(lambda: ui.js("Store.sketchHost.picking") is True, 3, "S: Sketch")
    ui.check(ui.item("ribbon-sketch").property("active") is True, "the ribbon lights Sketch")
    ui.key("Escape")
    ui.wait_until(lambda: ui.js("Store.sketchHost.picking") is False, 3, "Esc leaves it")
    ui.click("stage-prove")
    ui.settle(300)
    tool(ui, "analyze")
    ui.wait_until(lambda: ui.js("Ws.tool") == "analyze", 3, "Analyze from the ribbon")
    ui.key("V")

    # ── idle: the ribbon draws nothing ──
    ui.hover("viewport", 0.5, 0.25)
    ui.settle(1500)
    n = frames(ui, 2000)
    print(f"RIBBON IDLE: {n} frames in 2 s", flush=True)
    ui.check(n <= 2, f"idle redraws with the ribbon: {n} frames in 2 s")

    # ── Hide: the ribbon folds to a capsule at its row's right end; the stage keeps its head; remembered ──
    ui.click("stage-shape")
    ui.settle(300)
    on = free(ui)
    ui.hover("ribbonHide")
    ui.settle(200)
    ui.click("ribbonHide")
    ui.wait_until(lambda: ui.item("ribbonHide").property("label") == "Show tools", 3, "the ribbon to fold")
    ui.settle(900)
    off = free(ui)
    ui.eq(off[2], on[2], "the stage's head stays where it was: the row is still there")
    r = rect(ui, "toolRibbon")
    ui.check(r[0] > ui.win.width() / 2 and abs(r[0] + r[2] - (ui.win.width() - 20)) <= 1, f"folded at the row's right end: {r}")
    ui.check(not ui.exists("toolDock"), "no dock at the stage's left edge")
    ui.check(ui._shown(ui.item("ribbon-select")) and ui._shown(ui.item("ribbonMore")), "folded: the four and More, and a way back")
    crop(ui, ["toolRibbon"], "ribbon-folded")
    ui.run_js("Store.home()")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 10, "Home")
    open_project(ui, S["pid"])
    ui.wait_until(lambda: ui.exists("ribbonHide"), 10, "the ribbon")
    ui.eq(ui.item("ribbonHide").property("label"), "Show tools", "folded is remembered")
    ui.click("ribbonHide")
    ui.wait_until(lambda: ui._shown(ui.item("ribbon-sketch")), 3, "the ribbon unfolded")
    ui.settle(600)


def journey_fits(ui):
    """At 1440, 1280 and 1100, column open and folded: one line, inside the stage's head, never over the cube."""
    for w, h in ((1440, 900), (1280, 800), (1100, 700)):
        ui.resize(w, h)
        for col in (False, True):
            column(ui, col)
            for mode in ("shape", "prove", "release", "document"):
                ui.click("stage-" + mode)
                ui.settle(450)
                r = rect(ui, "toolRibbon")
                ui.eq(r[3], 40.0, f"{w} {mode}: one line")
                ui.check(abs(r[0] - 20) <= 1 and abs(r[0] + r[2] - (w - 20)) <= 1, f"{w} {mode}: across the window ({r})")
                if ui._shown(ui.item("viewCube")):
                    ui.check(rect(ui, "viewCube")[1] >= r[1] + r[3], f"{w} {mode}: the cube under the ribbon ({r})")
                more = ui.exists("ribbonMore") and ui._shown(ui.item("ribbonMore"))
                print(f"FIT {w} col={col} {mode}: ribbon {r[2]:.0f} px, more={more}", flush=True)
                if mode == "shape":
                    crop(ui, ["toolRibbon"], "ribbon-fit-" + mode)
            ui.click("stage-shape")
            ui.settle(400)
            whole(ui, "frame")
    ui.resize(1440, 900)
    column(ui, False)


def journey_tabs(ui):
    pid = S["pid"]
    ui.click("stage-shape")
    ui.settle(300)
    ui.check(not ui.exists("docTabs") or not ui._shown(ui.item("docTabs")), "one open thing: no tabs, the design capsule is enough")
    # a document opened from the ribbon is a tab
    ui.click("stage-document")
    ui.settle(300)
    tool(ui, "report")
    ui.wait_until(lambda: ui.js("Frame.active") == "doc:report", 3, "the report in front")
    ui.wait_until(lambda: ui.exists("docTab-doc:report"), 3, "its tab")
    ui.check(ui._shown(ui.item("docTabs")), "the tabs show")
    # a version compare is a tab
    d = ui.api("/projects/" + pid)
    ui.api("/projects/" + pid + "/commit", {"values": {"wall": 3.0}, "provenance": {}, "note": "wall", "origin": "user", "expect_head": d["project"]["head"]})
    wait_job(ui, pid)
    ui.run_js("Store.refresh(true)")
    ui.wait_until(lambda: ui.js("Store.project.head") == 2, 10, "r02")
    ui.run_js("Store.setStage('release'); Store.compareWith(1)")
    ui.wait_until(lambda: ui.js("Frame.active") == "compare:1", 10, "the compare in front")
    ui.wait_until(lambda: ui.exists("docTab-compare:1"), 3, "its tab")
    ui.eq([t["key"] for t in ui.js("Frame.all")], ["design", "doc:report", "compare:1"], "three tabs, in the order they opened")
    crop(ui, ["titleCapsule", "docTabs", "stageTabs"], "tabs")
    whole(ui, "tabs")
    # switch with the keys
    ui.key(TAB_KEY + "+1")
    ui.wait_until(lambda: ui.js("Frame.active") == "design" and not ui.js("!!Store.compare"), 3, f"{TAB_KEY}+1: the model, the compare put away")
    ui.key(TAB_KEY + "+2")
    ui.wait_until(lambda: ui.js("Frame.active") == "doc:report" and ui.js("Store.mode") == "document", 3, f"{TAB_KEY}+2: the report, in Document")
    ui.key(TAB_KEY + "+9")
    ui.wait_until(lambda: ui.js("Frame.active") == "compare:1", 10, f"{TAB_KEY}+9: the last tab, the compare again")
    # click a tab
    ui.click("docTab-design")
    ui.wait_until(lambda: ui.js("Frame.active") == "design", 3, "a click on the model tab")
    # reorder: the compare dragged before the report
    # (by the distance between the two tabs' middles and a little more: the names are short now, the tabs unequal)
    a, b = rect(ui, "docTab-compare:1"), rect(ui, "docTab-doc:report")
    ui.drag("docTab-compare:1", (-int((a[0] + a[2] / 2) - (b[0] + b[2] / 2)) - 10, 0), steps=10)
    ui.settle(300)
    ui.eq([t["key"] for t in ui.js("Frame.all")], ["design", "compare:1", "doc:report"], "dragged to a new place")
    # restore: the tabs come back with the design
    ui.run_js("Store.home()")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 10, "Home")
    open_project(ui, pid)
    ui.wait_until(lambda: [t["key"] for t in ui.js("Frame.all")] == ["design", "compare:1", "doc:report"], 5, "the tabs restored")
    # the tab in front is put back once the Bench is in, but never over what the person opened meanwhile: the report
    # in front, Home, the design opened again and the Bench sheet opened at once, before its entries arrive. When they
    # do, the sheet stays open in the mode it was opened in (12-04: the tab put back changed the mode, which shut the
    # sheet under its Run on a slow runner)
    ui.click("docTab-doc:report")
    ui.wait_until(lambda: ui.js("Frame.active") == "doc:report", 3, "the report")
    ui.click("stage-shape")
    ui.wait_until(lambda: ui.js("Store.mode") == "shape", 3, "Design")
    ui.click("docTab-doc:report")
    ui.wait_until(lambda: ui.js("Frame.active") == "doc:report" and ui.js("Store.mode") == "document", 3, "the report, in Document")
    ui.run_js("Store.home()")
    ui.wait_until(lambda: ui.store.get("screen") == "home" and ui.js("Store.pid") == "", 10, "Home, the design let go")
    ui.run_js("Store.setStage('shape'); Store.bench = null; "
              "Store.reloadStudio().then(function () { Store.open(%r); Store.benchOpen = true; Store.benchSheetSel = 'checks' })" % pid)
    ui.wait_until(lambda: ui.js("!!Store.bench && Store.bench.project === %r && !!Store.data && Store.data.project.id === %r" % (pid, pid)),
                  30, "the design and its Bench")
    ui.idle(300)
    ui.settle(600)
    ui.check(ui.js("Store.benchOpen") is True, "the Bench sheet opened while the design loaded is still open")
    ui.eq(ui.js("Store.mode"), "shape", "the mode it was opened in")
    ui.wait_until(lambda: ui.exists("benchFoot") and ui._shown(ui.item("benchFoot")), 5, "the sheet's foot")
    ui.run_js("Store.benchOpen = false")
    ui.settle(300)
    # close
    ui.click("docTab-doc:report")
    ui.wait_until(lambda: ui.js("Frame.active") == "doc:report", 3, "the report")
    ui.click("docTabClose-doc:report")
    ui.wait_until(lambda: ui.js("Frame.active") == "design" and not ui.exists("docTab-doc:report"), 3, "closed: the model in front")
    ui.hover("docTab-compare:1")             # the close of a tab behind shows under the pointer
    ui.settle(200)
    ui.click("docTabClose-compare:1")
    ui.wait_until(lambda: ui.js("Frame.tabs.length") == 0, 3, "all closed")
    ui.wait_until(lambda: not ui._shown(ui.item("docTabs")) if ui.exists("docTabs") else True, 3, "no tabs: the row as it was")


def journey_rail(ui):
    pid = S["pid"]
    other = make(ui, "vase", "Vase", purpose="model", open=False)
    ui.run_js("Store.reloadStudio()")
    ui.settle(400)
    for w, h in ((1440, 900), (1280, 800), (1100, 700)):
        ui.resize(w, h)
        for col in (False, True):
            column(ui, col)
            ui.check(ui.exists("projectRail") and ui._shown(ui.item("projectRail")), f"{w}: the rail")
            rr = rect(ui, "projectRail")
            ui.eq(rr[2], 44.0, f"{w}: folded, 44 px")
            if col:
                ui.eq(ui.js("Store.talkCol"), ui.js("Theme.edge") + max(280, min(520, w - 700, 320)), f"{w}: the conversation gives the rail its room; the stage starts where it did")
                ui.check(rect(ui, "talk")[0] >= rr[0] + rr[2] + 4, f"{w}: the conversation's words stand right of the rail")
                ui.check(ui.item("projectRail").property("inColumn") is True and abs(rr[1] - rect(ui, "talk")[1]) <= 1,
                         f"{w}: the rail is part of the open column, at its head: {rr}")
            else:
                # no dock with the ribbon: the rail stands at the stage's edge, centred between the ribbon and the foot
                # (owner-fix-1), clear of the ribbon, and the stage starts right of it
                rb = rect(ui, "toolRibbon")
                ui.settle(300)                    # (it glides into place in 220 ms)
                rr = rect(ui, "projectRail")
                mid = (ui.js("Frame.underTop") + ui.win.height() - ui.js("Theme.edge")) / 2
                ui.check(abs(rr[1] + rr[3] / 2 - mid) <= 2, f"{w}: the rail is centred vertically: {rr}, middle {mid}")
                ui.check(rr[1] >= rb[1] + rb[3], f"{w}: under the ribbon, at the stage's edge: {rr} / {rb}")
                ui.check(ui.js("Store.viewer.insetLeft") >= rr[0] + rr[2] + 8, f"{w}: the stage starts right of the rail")
            print(f"STAGE {w} col={col}: free {free(ui)}", flush=True)
            crop(ui, ["projectRail", "toolRibbon"], "rail")
    ui.resize(1440, 900)
    column(ui, False)
    # the recent designs: the one in front lit, another one click away; Home, Bench, Settings
    ui.check(ui.exists("railDesign-" + other), "the other design is in the rail")
    ui.click("railBench")
    ui.wait_until(lambda: ui.store.get("benchOpen") is True, 3, "the Bench from the rail")
    ui.settle(400)                            # (a second press within 150 ms is the same press: Store.toggleBench)
    ui.click("railBench")
    ui.wait_until(lambda: ui.store.get("benchOpen") is False, 3, "and closed again")
    # opened: 220 px, names and counts; the stage moves right of it; remembered
    w0 = free(ui)[0]
    ui.click("railToggle")
    ui.wait_until(lambda: rect(ui, "projectRail")[2] == 220.0, 3, "the rail opened")
    ui.settle(900)
    ui.check(ui.sees("Parts box", within=ui.item("projectRail")) and ui.sees("Vase", within=ui.item("projectRail")), "the designs by name")
    ui.check(free(ui)[0] <= w0, "opened, the stage makes room")
    crop(ui, ["projectRail"], "rail-open")
    whole(ui, "rail-open")
    column(ui, True)
    crop(ui, ["projectRail", "talk"], "rail-open")
    ui.check(rect(ui, "talk")[0] >= rect(ui, "projectRail")[0] + 220, "the conversation right of the opened rail")
    column(ui, False)
    ui.click("railDesign-" + other)
    ui.wait_until(lambda: ui.store.get("pid") == other, 20, "the other design from the rail")
    ui.wait_until(lambda: ui.js("!!Store.view"), 30, "its model")
    ui.check(ui.js("Frame.railOpen") is True and rect(ui, "projectRail")[2] == 220.0, "still open in the next design")
    ui.click("railToggle")
    ui.wait_until(lambda: rect(ui, "projectRail")[2] == 44.0, 3, "folded")
    ui.click("railHome")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 10, "Home from the rail")
    ui.check(not ui.exists("projectRail") or not ui._shown(ui.item("projectRail")), "Home has no rail")
    open_project(ui, pid)
