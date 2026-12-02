"""Picking one solid at a time, and everything editable (pick-edit), on a badge holder in seven parts.

The owner's design: two frames, a lid and four pins, written by an agent with lumped features ("Lid and pins",
"Thumb scoop and lanyard slot") and a print layout that moves the lid and a pin. A click on the stage selects the one
part under the pointer and lights it alone; clicking it again goes down to the feature that made the face there, Tab to
the face; Shift adds a part. The layout's row lights nothing and draws the parts it moved as outlines. The tree has a
row per part, whose card names the features that made it. A feature's code operations each have a section on its
card (the fillet's radius is a value row). Splitting "Lid and pins" through the edit protocol gives two features and
the same solid. Every outcome is read from the engine. With FORM_CRAFT_OUT set, 200 % crops are written."""
import os
from pathlib import Path

from _lib import open_project, toasts_gone

DATA = "fresh"
S = {}

BADGE = '''
from build123d import Axis, Box, Cylinder, Pos, chamfer, fillet
from form import craft
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Double badge holder"
    solids = 7
    params = [Param("w", "Card width", 54, 40, 90, 0.5, "mm", "form", "frames"),
              Param("h", "Card height", 86, 60, 120, 0.5, "mm", "form", "frames")]

    @feature("Two frames", parts=2)
    def frames(self, v, body):
        a = Box(v["w"] + 6, v["h"] + 6, 3)
        a = a - Pos(0, 0, 1) * Box(v["w"], v["h"], 3)
        a = fillet(a.edges().filter_by(Axis.Z), 2)
        b = Pos(v["w"] + 20, 0, 0) * a
        return craft.parts(frame_a=a, frame_b=b)

    @feature("Lid and pins", parts=5)
    def lid_pins(self, v, body):
        lid = Pos(0, v["h"] / 2 + 20, 0) * Box(v["w"] + 6, 20, 2)
        lid = chamfer(lid.edges().group_by(Axis.Z)[-1], 0.6)
        pins = [Pos(-15 + 10 * i, -v["h"] / 2 - 15, 0) * Cylinder(1.5, 6) for i in range(4)]
        named = craft.named_parts(body)
        return craft.parts(**named, lid=lid, pin_1=pins[0], pin_2=pins[1], pin_3=pins[2], pin_4=pins[3])

    @feature("Thumb scoop and lanyard slot")
    def scoop_slot(self, v, body):
        named = craft.named_parts(body)
        a = named["frame_a"] - Pos(0, -v["h"] / 2 - 3, 1.5) * Cylinder(8, 4)
        a = a - Pos(0, v["h"] / 2 + 1.5, 0) * Box(12, 1.5, 10)
        named["frame_a"] = a
        return craft.parts(**named)

    @feature("Print layout")
    def layout(self, v, body):
        named = craft.named_parts(body)
        out = dict(named)
        out["lid"] = Pos(-v["w"] - 20, 0, 0) * named["lid"]
        out["pin_1"] = Pos(0, 0, 40) * named["pin_1"]
        return craft.parts(**out)
'''


def crop(ui, item, name, pad=8):
    """A 200 % crop of one item, or of the view around a point ((x, y, w, h) in window pixels)."""
    out = os.environ.get("FORM_CRAFT_OUT")
    if not out:
        return
    from PySide6.QtCore import QPointF, QRect, Qt
    toasts_gone(ui)
    ui._pump(80)
    img = ui.grab()
    dpr = img.devicePixelRatio() or 1.0
    if isinstance(item, tuple):
        x, y, w, h = item
    else:
        it = ui.item(item) if isinstance(item, str) else item
        if item != "viewport":
            ui.scroll_to(it, 0.0)
            ui.settle(250)
            img = ui.grab()
        p = it.mapToScene(QPointF(0, 0))
        x, y, w, h = p.x() - pad, p.y() - pad, it.width() + 2 * pad, it.height() + 2 * pad
    r = QRect(int(x * dpr), int(y * dpr), int(w * dpr), int(h * dpr))
    c = img.copy(r).scaled(int(r.width() * 2 / dpr), int(r.height() * 2 / dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    d = Path(out)
    d.mkdir(parents=True, exist_ok=True)
    w_ = ui.win.width()
    c.save(str(d / f"{name}-{os.environ.get('FORM_APPEARANCE', 'dark')}-{w_}.png"))


def px(ui, part):
    """Window fractions (fx, fy) of the viewport at the middle of a part's box, as drawn."""
    return ui.js("""(function () {
        var vp = Store.viewer, b = Store.bodyById(%r).bbox, sh = vp.shift
        var c = Qt.vector3d((b[0][0] + b[1][0]) / 2, (b[0][1] + b[1][1]) / 2, b[1][2])
        var p = vp.designPx(c)
        return [p.x / vp.width, p.y / vp.height] })()""" % part)


def lit(ui):
    """The (feature, part) meshes the viewport lights now, from its own rule (litBy)."""
    return ui.js("""(function () { var vp = Store.viewer, out = []
        var ms = vp.model.mesh || []
        for (var i = 0; i < ms.length; i++) if (vp.litBy(ms[i].feature, ms[i].part || "")) out.push([ms[i].feature, ms[i].part || "body"])
        return out })()""")


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    d = ui.studio.create_design("Double badge holder", BADGE, purpose="model")
    S["pid"] = d["id"]
    open_project(ui, S["pid"])
    ui.run_js("Store.setStage('shape')")
    ui.settle(500)
    bodies = ui.js("Store.bodies.map(function (b) { return [b.id, b.label] })")
    ui.eq([b[1] for b in bodies], ["Frame a", "Frame b", "Lid", "Pin 1", "Pin 2", "Pin 3", "Pin 4"],
          "seven parts, named as the code names them")
    ui.shot("pick-open")


def journey_a_click_picks_one_part(ui):
    fx, fy = px(ui, "part2")                               # frame b: made by the same feature as frame a
    ui.click("viewport", fx, fy)
    ui.wait_until(lambda: ui.js("Store.parts.join(',')") == "part2", 5, "frame b alone")
    pairs = lit(ui)
    ui.check(pairs and all(p == "part2" for _f, p in pairs), f"only frame b is lit: {pairs}")
    ui.eq(ui.js("Store.feature"), "", "no feature is selected by the first click")
    ui.item("bodyCard")
    ui.eq(ui.js("Store.bodyById('part2').features"), ["frames"], "frame b's card: made by Two frames")
    ui.settle(300)
    crop(ui, "viewport", "pick-part")
    crop(ui, "bodyCard", "body-card")
    # again on it: the feature that made the face under the pointer, then Tab: the face
    ui.click("viewport", fx, fy)
    ui.wait_until(lambda: ui.js("Store.feature") == "frames", 5, "down to the feature")
    ui.eq(ui.js("Store.parts.length"), 0, "the part is let go for its feature")
    ui.key("Tab")
    ui.wait_until(lambda: ui.js("Store.selItems.length === 1 && Store.selItems[0].kind === 'face'"), 5, "Tab: the face")
    ui.run_js("Store.selClear(); Store.select('')")
    ui.settle(300)
    # Shift adds a part
    ui.click("viewport", *px(ui, "part1"))
    ui.wait_until(lambda: ui.js("Store.parts.join(',')") == "part1", 5, "frame a")
    ui.click("viewport", *px(ui, "part3"), mods="shift")
    ui.wait_until(lambda: ui.js("Store.parts.join(',')") == "part1,part3", 5, "Shift adds the lid")
    pairs = lit(ui)
    ui.check(pairs and all(p in ("part1", "part3") for _f, p in pairs), f"frame a and the lid are lit: {pairs}")
    ui.run_js("Store.pickParts([])")
    ui.settle(200)


def journey_the_layout_row_lights_nothing(ui):
    ui.click("feature-layout")
    ui.wait_until(lambda: ui.js("Store.feature") == "layout", 5, "the layout row")
    ui.eq(lit(ui), [], "a layout owns no faces: nothing lights")
    ui.eq(sorted(ui.js("Store.viewer.outlineParts")), ["part3", "part4"], "the lid and pin 1 it moved are outlines")
    ui.settle(300)
    crop(ui, "viewport", "layout-outlines")
    ui.click("feature-scoop_slot")
    ui.wait_until(lambda: ui.js("Store.feature") == "scoop_slot", 5, "the scoop row")
    pairs = lit(ui)
    ui.check(pairs and all(f == "scoop_slot" and p == "part1" for f, p in pairs),
             f"the scoop lights only the faces it made, on frame a: {pairs}")
    ui.run_js("Store.select('')")
    ui.settle(200)


def journey_the_tree_has_a_row_per_part(ui):
    ui.item("treeBodies")
    for b in ("part1", "part2", "part3", "part4", "part5", "part6", "part7"):
        ui.item("treeBody-" + b)
    # nothing picked first: a body's row toggles its part, and a pick left from the stage above (the lid, picked on
    # the view) was turned off by the click instead of on
    ui.run_js("Store.pickParts([])")
    ui.wait_until(lambda: ui.js("Store.parts.length") == 0, 5, "nothing picked")
    ui.settle(300)
    ui.click("treeBody-part3")
    ui.wait_until(lambda: ui.js("Store.parts.join(',')") == "part3", 5, "the lid from its row")
    ui.eq(ui.js("Store.bodyById('part3').moved_by"), ["layout"], "the lid's card: moved by the layout")
    crop(ui, "treeBodies", "tree-bodies", pad=4)
    ui.click("bodyEye-part3")
    ui.wait_until(lambda: ui.js("Store.hiddenParts.indexOf('part3') >= 0"), 5, "the lid hidden on the stage")
    ui.click("bodyEye-part3")
    ui.run_js("Store.pickParts([])")
    ui.settle(200)


def journey_every_operation_has_a_section(ui):
    ui.click("feature-frames")
    ui.wait_until(lambda: ui.js("Store.feature") == "frames", 5, "Two frames")
    ui.wait_until(lambda: ui.exists("codeOps"), 20, "the feature's operations on its card")
    names = [i.objectName() for i in ui.find_all() if i.objectName().startswith("codeOp-")]
    ui.check(any(n.startswith("codeOp-fillet") for n in names), f"the fillet has its own section: {names}")
    ui.check(ui.exists("param-frames_fillet_radius"), "the fillet radius is a value row")
    ui.settle(300)
    crop(ui, "codeOps", "code-ops")
    ui.click("feature-lid_pins")
    ui.wait_until(lambda: ui.js("Store.feature") == "lid_pins", 5, "Lid and pins")
    ui.wait_until(lambda: any(i.objectName().startswith("codeOp-chamfer") for i in ui.find_all()), 20, "the chamfer section")
    ui.check(ui.exists("param-lid_pins_chamfer_length"), "the chamfer length is a value row")
    ui.run_js("Store.select('')")


def journey_split_keeps_the_solid(ui):
    from form import edits
    st = ui.studio
    p = st.load(S["pid"])
    before = st.head_summary(p)
    r = edits.edit(st, p, [{"op": "split", "feature": "lid_pins"}], expect_head=p["head"])
    after = st.head_summary(r["project"])
    ui.eq(round(after["volume_mm3"], 3), round(before["volume_mm3"], 3), "the split keeps the volume")
    ui.eq(after["faces"], before["faces"], "the split keeps the faces")
    ui.run_js("Store.refresh(true)")
    ui.wait_until(lambda: ui.exists("feature-lid") and ui.exists("feature-pins"), 30, "Lid and Pins in the tree")
    ui.settle(400)
    crop(ui, "programPane" if ui.exists("programPane") else "viewport", "split-tree")
    ui.shot("pick-split")
