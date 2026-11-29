"""Wave M, shading: the five presets from the ball under the view cube (Studio, Clay, Technical with its hidden edges
dashed, X-ray, Silhouette), X held for X-ray while a tap still cuts a section, Space held over a draft for the committed
state, Before / after against the revision before, and the edge width that grows as the part gets small on screen.

For every preset it orbits the part and reads the render thread's frame time (View3D.renderStats), prints FRAME lines
for the record, and checks that a still view draws nothing (IDLE). Pictures for the crops: shade-<preset>.png."""
from _lib import make
from stage_idle import frames

DATA = "fresh"
S = {}
PRESETS = ("studio", "clay", "technical", "xray", "silhouette")


def vp(ui):
    return ui.item("viewport")


def stats(ui):
    return ui.js("JSON.stringify({f: Store.viewer.renderStats.frameTime, r: Store.viewer.renderStats.renderTime, "
                 "s: Store.viewer.renderStats.syncTime})")


def orbit_ms(ui, steps=24):
    """Orbit by small steps; after each the render thread's last frame time. (mean, max) of renderTime in ms."""
    import json
    from PySide6.QtCore import QPoint
    a = ui._pt("viewport", 0.55, 0.5)
    ui.T.mouseMove(ui.win, a)
    ui.T.mousePress(ui.win, ui._btn("left"), ui._mods(), a)
    out = []
    for i in range(1, steps + 1):
        ui.T.mouseMove(ui.win, QPoint(a.x() + 9 * i, a.y() + (i % 5) - 2))
        ui._pump(34)
        st = json.loads(stats(ui))
        out.append(float(st["r"]) + float(st["s"]))
    ui.T.mouseRelease(ui.win, ui._btn("left"), ui._mods(), QPoint(a.x() + 9 * steps, a.y()))
    ui.settle(900)
    out = out[3:]                              # the first frames carry the press, the pick and the first upload
    return sum(out) / len(out), max(out)


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    S["box"] = make(ui, "storage_box", "Shading box")
    ui.settle(1200)
    ui.check(ui.exists("shadeChip"), "the ball under the view cube")
    ui.eq(ui.js("Store.shading"), "studio", "Studio is the default")


def journey_every_preset(ui):
    for name in PRESETS:
        ui.click("shadeChip")
        ui.settle(250)
        ui.click("shade_" + name)
        ui.wait_until(lambda: ui.js("Store.viewer.shadeN") == PRESETS.index(name), 5, f"{name} on the part")
        ui.run_js("Store.resetView()")         # every picture from the same eye
        ui.settle(1100)
        ui.shot(f"shade-{name}")
        mean, mx = orbit_ms(ui)
        print(f"FRAME {name:11s} render+sync mean {mean:5.2f} ms  max {mx:5.2f} ms", flush=True)
        S.setdefault("frame", {})[name] = (mean, mx)
        ui.settle(600)
        n = frames(ui, 2000)
        print(f"IDLE  {name:11s} {n} frames in 2 s", flush=True)
        ui.check(n <= 1, f"{name}: a still view draws nothing ({n} frames in 2 s)")
        if name == "technical":
            ui.check(ui.js("Store.viewer.hiddenShown"), "Technical draws the hidden edges")
        if name == "silhouette":
            ui.check(not ui.js("Store.viewer.edgesShown"), "a silhouette has no edges")
    ui.check(ui.item("shadeBall").property("visible"), "the ball shows the preset")
    ui.click("shadeChip")
    ui.settle(250)
    ui.click("shade_studio")
    ui.wait_until(lambda: ui.js("Store.viewer.shadeN") == 0, 5, "Studio again")


def journey_hold_x_is_xray_and_a_tap_still_cuts(ui):
    from PySide6.QtCore import Qt
    ui.settle(400)
    ui._activate()
    ui.T.keyPress(ui.win, Qt.Key.Key_X)
    ui.wait_until(lambda: ui.js("Store.xrayHeld"), 3, "X-ray while X is held")
    ui.eq(ui.js("Store.viewer.shadeN"), 3, "the part is X-ray")
    ui.settle(300)
    ui.shot("shade-xray-held")
    ui.T.keyRelease(ui.win, Qt.Key.Key_X)
    ui.wait_until(lambda: not ui.js("Store.xrayHeld"), 3, "X let go")
    ui.eq(ui.js("Store.viewer.shadeN"), 0, "back to Studio")
    ui.check(not ui.js("!!Store.sectionNow()"), "a held X cut no section")
    ui.key("X")                                # a tap: the section, as before
    ui.wait_until(lambda: ui.js("!!Store.sectionNow()"), 3, "a tap cuts a section")
    ui.key("X")
    ui.wait_until(lambda: not ui.js("!!Store.sectionNow()"), 3, "a second tap removes it")


def journey_edges_widen_when_small(ui):
    near = float(vp(ui).property("edgePx"))
    ui.run_js("Store.viewer.dist = Store.viewer.dist * 3.5")          # zoomed out: the part a third of its size
    ui.settle(900)
    far = float(vp(ui).property("edgePx"))
    print(f"EDGES edge width {near:.2f} render px framed, {far:.2f} zoomed out (part {float(vp(ui).property('partPx')):.0f} px)", flush=True)
    ui.check(far > near + 0.3, f"edges get wider as the part gets small ({near:.2f} -> {far:.2f})")
    ui.shot("edges-zoomed-out")
    ui.run_js("Store.resetView()")
    ui.settle(900)


def journey_space_shows_the_committed_state(ui):
    from PySide6.QtCore import Qt
    v = ui.store.get("head")["values"]
    ui.run_js("Store.setParam('inner_h', %f)" % (float(v["inner_h"]) + 12))
    ui.wait_until(lambda: ui.store.get("preview") is not None, 120, "the draft to rebuild")
    ui.settle(600)
    ui._activate()
    ui.T.keyPress(ui.win, Qt.Key.Key_Space)
    ui.wait_until(lambda: ui.js("!!Store.peek && Store.peek.on && Store.peek.head === true"), 20, "the committed state while Space is down")
    # the cross-fade runs on frames: where one takes a quarter of a second (a runner drawing in software) it is
    # still on its way after a fixed settle, so its end is waited for
    try:
        ui.wait_until(lambda: float(vp(ui).property("_altMix")) > 0.99, 5, "the cross-fade to the head")
    except Exception:                                  # noqa: BLE001 - the check below says it
        pass
    ui.check(float(vp(ui).property("_altMix")) > 0.99, "the head is drawn over the draft")
    ui.shot("before-space-held")
    ui.T.keyRelease(ui.win, Qt.Key.Key_Space)
    ui.wait_until(lambda: not ui.js("Store.peek && Store.peek.on"), 5, "the draft back")
    ui.check(ui.js("Store.hasDraft"), "looking changed nothing: the draft is still open")
    ui.run_js("Store.discard()")
    ui.wait_until(lambda: not ui.js("Store.hasDraft"), 10, "the draft to go")


def journey_before_after_split(ui):
    v = ui.store.get("head")["values"]
    h0 = ui.js("Store.project.head")
    ui.api(f"/projects/{S['box']}/commit", {"values": {"inner_h": float(v["inner_h"]) + 10}, "expect_head": h0})
    ui.wait_until(lambda: ui.js("Store.project.head") == h0 + 1, 60, "the new revision in the window")
    ui.settle(900)
    ui.click("shadeChip")
    ui.settle(250)
    ui.click("beforeAfter")
    ui.wait_until(lambda: ui.js("!!Store.compare && Store.compare.rev") == h0, 30, "the head split against the one before")
    ui.settle(900)
    ui.check(float(vp(ui).property("wipeX")) >= 0, "a wipe line splits the stage")
    ui.shot("before-after-split")
    ui.click("shadeChip")
    ui.settle(250)
    ui.click("beforeAfter")
    ui.wait_until(lambda: not ui.js("!!Store.compare"), 10, "before / after ends from the same entry")
    ui.no_warnings()
