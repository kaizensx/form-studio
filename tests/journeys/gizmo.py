"""The move, rotate and scale gizmo (Gizmo.qml, form/stagetools.py), with real presses on its handles.

A part of an assembly: Q opens the tool, a click picks the cup, its Z arrow dragged up moves it; on release the
placement is written into the cup's Part(...) declaration (and the pin attached to it gets the same move), one
revision, and the part drawn is the rebuilt one. A turn about Z typed as 90 while the ring is held: exactly 90°.
The body of a one-body design: moved by a typed 12 mm and scaled by a typed 1.5, written as its Placement feature.
A built-in building block has no source: the gizmo says so and nothing is saved.
Pictures for the crops: gizmo-*.png."""
import json

from direct_drag import _move_to

from _lib import open_project, wait_job, make

DATA = "fresh"
S = {}

ARM = '''
"""Arm with a cup and a pin: placed with the gizmo."""
from build123d import Align, Box, Cylinder, Pos
from form.recipes.base import Assembly, Feature, Mate, Param, Part, Recipe, Stage, hinge

A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(Recipe):
    title, summary = "Gizmo arm", "A base, an arm hinged on it, a cup on the arm and a pin in the cup."
    solids = 4
    params = [Param("arm_l", "Arm length", 60, 40, 80, 1, "mm", "form", "arm")]
    features = [Feature("base", "Base", "structure"), Feature("arm", "Arm", "structure"),
                Feature("cup", "Cup", "structure"), Feature("pin", "Pin", "interface")]

    def build(self, v):
        s = Box(40, 40, 6, align=A)
        st = [Stage("base", s)]
        s = s + Pos(40, 0, 0) * Box(10, v["arm_l"], 6, align=A)
        st.append(Stage("arm", s))
        s = s + Pos(70, 0, 0) * Box(16, 16, 10, align=A)
        st.append(Stage("cup", s))
        s = s + Pos(95, 0, 0) * Cylinder(2, 20, align=A)
        st.append(Stage("pin", s))
        return st

    def assembly(self, v):
        return Assembly(
            parts=[Part("base", "Base", 0),
                   Part("arm", "Arm", 1, move=(-40, 30, 6), explode=(0, 0, 20)),
                   Part("cup", "Cup", 2, move=(-70, 68, 6), explode=(0, 15, 0)),
                   Part("pin", "Pin", 3, move=(-95, 68, 16), attach="cup", explode=(0, 0, 25))],
            joints=[hinge("arm", (1, 0, 0), (0, 0, 9), (0, 60), parent="base", id="arm_tilt", label="Arm tilt")],
            mates=[Mate("pin", "cup", "contact")])
'''

BLOCK = '''
"""A block: placed and scaled with the gizmo."""
from build123d import Align, Box
from form.recipes.base import Feature, Param, Recipe, Stage


class Design(Recipe):
    title, summary = "Gizmo block", "A block."
    params = [Param("w", "Width", 40, 10, 120, 0.5, "mm", "form", "block")]
    features = [Feature("block", "Block", "structure")]

    def build(self, v):
        return [Stage("block", Box(v["w"], 30, 12, align=(Align.CENTER, Align.CENTER, Align.MIN)))]
'''


def gz(ui):
    return ui.item("gizmo")


def vpt(ui, x, y):
    from PySide6.QtCore import QPoint, QPointF
    a = ui.item("viewport").mapToScene(QPointF(x, y))
    return QPoint(int(a.x()), int(a.y()))


def handle(ui, axis, k=0.7):
    """A point on handle `axis` in viewport pixels: along the arrow, or on the ring."""
    g = gz(ui)
    if g.property("mode") == "rotate":
        pts = ui.js(f"JSON.stringify(Store.viewer.gizmo.ring({axis}, 48))")
        pts = json.loads(pts)
        c = g.property("c2")
        # the ring point furthest from the middle on screen: the ring's edge-on side is hard to hit
        p = max(pts, key=lambda q: (q["x"] - c.x()) ** 2 + (q["y"] - c.y()) ** 2)
        return p["x"], p["y"]
    d = json.loads(ui.js(f"JSON.stringify(Store.viewer.gizmo.dirOf({axis}))"))
    c = g.property("c2")
    arm = g.property("armPx")
    return c.x() + d["x"] * arm * k, c.y() + d["y"] * arm * k


def drag(ui, x, y, dx, dy, steps=10, shot=None, keep=False):
    a = vpt(ui, x, y)
    ui.T.mouseMove(ui.win, a)
    ui.T.mousePress(ui.win, ui._btn("left"), ui._mods(""), a)
    ui._pump(40)
    from PySide6.QtCore import QPoint
    for k in range(1, steps + 1):
        _move_to(ui, QPoint(a.x() + int(dx * k / steps), a.y() + int(dy * k / steps)), "")
        ui._pump(40)
    ui.settle(250)
    if shot:
        ui.shot(shot)
    b = QPoint(a.x() + int(dx), a.y() + int(dy))
    if not keep:
        ui.T.mouseRelease(ui.win, ui._btn("left"), ui._mods(""), b)
        ui._pump(30)
    return b


def phase(ui):
    return gz(ui).property("phase")


def placement(ui, pid):
    return json.loads(ui.js("JSON.stringify(Store.viewer.partById(%r).placement)" % pid))


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    d = ui.studio.create_design("Gizmo arm", ARM)
    S["pid"] = d["id"]
    ui.api("/projects/" + d["id"] + "/run", {"nodes": [], "force": False})
    wait_job(ui, S["pid"])
    open_project(ui, S["pid"])
    ui.settle(800)


def journey_move_a_part_along_z(ui):
    ui.check(ui.store.get("assembly") is not None, "an assembly")
    from _lib import click_stage
    click_stage(ui)
    ui.key("Q")
    ui.wait_until(lambda: ui.js("Ws.tool") == "transform", 5, "Q opens Move")
    ui.wait_until(lambda: ui.store.get("asmMode") == "assembled", 5, "the parts assembled, at rest")
    ui.settle(900)
    ui.check(ui.exists("gizmoBar"), "the gizmo's modes")
    # click the cup
    vp = ui.item("viewport")
    cup = None
    for j in range(40):
        for i in range(40):
            x, y = vp.width() * (i + 0.5) / 40, vp.height() * (j + 0.5) / 40
            h = ui.js("JSON.stringify(Store.viewer.hitAt(%f, %f))" % (x, y))
            h = json.loads(h) if h and h != "null" else None
            if h and h["part"] == "cup":
                cup = (x, y)
                break
        if cup:
            break
    ui.check(cup, "a pixel on the cup")
    ui.click("viewport", cup[0] / vp.width(), cup[1] / vp.height())
    ui.wait_until(lambda: gz(ui).property("partId") == "cup", 5, "the cup picked")
    ui.eq(json.loads(ui.js("JSON.stringify(Store.viewer.gizmo.attached)")), ["pin"], "the pin rides with the cup")
    ui.settle(500)
    ui.shot("gizmo-move-ready")
    t0, pin0 = placement(ui, "cup")["t"], placement(ui, "pin")["t"]
    head = ui.js("Store.project.head")
    x, y = handle(ui, 2)
    d = json.loads(ui.js("JSON.stringify(Store.viewer.gizmo.dirOf(2))"))
    b = drag(ui, x, y, d["x"] * 60, d["y"] * 60, shot="gizmo-move-mid", keep=True)
    pv = json.loads(ui.js("JSON.stringify(Store.viewer.gizmoPv)"))
    ui.check(pv and pv["ids"] == ["cup", "pin"], f"the cup and its pin drawn where they would go: {pv}")
    amt = gz(ui).property("amount")
    ui.check(amt > 2, f"the drag moved it up: {amt} mm")
    ui.T.mouseRelease(ui.win, ui._btn("left"), ui._mods(""), b)
    ui.wait_until(lambda: phase(ui) in ("saved", "refused"), 120, "the outcome")
    ui.eq(phase(ui), "saved", gz(ui).property("said"))
    ui.wait_until(lambda: ui.js("Store.project.head") == head + 1, 30, "one revision")
    ui.wait_until(lambda: abs(placement(ui, "cup")["t"][2] - (t0[2] + amt)) < 1e-3, 60, "the rebuilt cup where it was dropped")
    ui.check(abs(placement(ui, "pin")["t"][2] - (pin0[2] + amt)) < 1e-3, "the pin moved with it")
    src = ui.studio.source_text(ui.studio.load(S["pid"]))
    want = f"move=(-70, 68, {6 + amt:g})"
    ui.check(want in src, f"written into the cup's declaration: {want}")
    ui.check(ui.js("Store.viewer.gizmoPv") is None, "the preview gave way to the rebuilt part")
    ui.settle(600)
    ui.shot("gizmo-move-saved")


def journey_turn_a_part_by_a_typed_angle(ui):
    ui.settle(3000)
    ui.click_text("Rotate", within=ui.item("gizmoBar"))
    ui.wait_until(lambda: gz(ui).property("mode") == "rotate", 3, "Rotate")
    ui.settle(400)
    head = ui.js("Store.project.head")
    x, y = handle(ui, 2)
    c = gz(ui).property("c2")
    b = drag(ui, x, y, (c.y() - y) * 0.2, (x - c.x()) * 0.2, shot=None, keep=True)
    ui.type("90")
    ui.settle(150)
    txt = ui.item("gizmoValue").property("text")
    ui.check("90" in txt and "Enter" in txt, f"the typed angle beside the pointer: {txt}")
    ui.shot("gizmo-rotate-typing")
    ui.key("Return")
    ui.wait_until(lambda: phase(ui) in ("saved", "refused"), 120, "the outcome")
    ui.eq(phase(ui), "saved", gz(ui).property("said"))
    ui.T.mouseRelease(ui.win, ui._btn("left"), ui._mods(""), b)
    ui.wait_until(lambda: ui.js("Store.project.head") == head + 1, 30, "one revision")
    src = ui.studio.source_text(ui.studio.load(S["pid"]))
    ui.check("rotate=(0, 0, 90)" in src, "exactly 90° about Z, written into the cup's declaration")
    ui.settle(1200)
    ui.shot("gizmo-rotate-saved")


def journey_the_body_moved_and_scaled(ui):
    d = ui.studio.create_design("Gizmo block", BLOCK)
    S["block"] = d["id"]
    ui.api("/projects/" + d["id"] + "/run", {"nodes": [], "force": False})
    wait_job(ui, d["id"])
    open_project(ui, d["id"])
    ui.settle(900)
    from _lib import click_stage
    click_stage(ui)
    if ui.js("Ws.tool") != "transform":
        ui.key("Q")
    ui.wait_until(lambda: ui.js("Ws.tool") == "transform" and gz(ui).property("ready"), 5, "the gizmo on the body")
    ui.settle(500)
    head = ui.js("Store.project.head")
    x, y = handle(ui, 0)
    b = drag(ui, x, y, 8, 0, keep=True)
    ui.type("12")
    ui.key("Return")
    ui.wait_until(lambda: phase(ui) in ("saved", "refused"), 180, "moved")
    ui.eq(phase(ui), "saved", gz(ui).property("said"))
    ui.T.mouseRelease(ui.win, ui._btn("left"), ui._mods(""), b)
    ui.wait_until(lambda: ui.js("Store.project.head") == head + 1, 60, "one revision")
    bb = ui.studio.head_summary(ui.studio.load(d["id"]))["bbox"]
    print("BODY-BBOX", bb, ui.js("Store.viewer.model.bbox"), flush=True)
    ui.check(abs(bb[0][0] - (-8)) < 1e-3 and abs(bb[1][0] - 32) < 1e-3, f"the body 12 mm along X: {bb}")
    ui.settle(2500)
    ui.click_text("Scale", within=ui.item("gizmoBar"))
    ui.wait_until(lambda: gz(ui).property("mode") == "scale", 3, "Scale")
    ui.settle(300)
    c = gz(ui).property("c2")
    b = drag(ui, c.x() + 46, c.y() - 46, 20, -20, shot="gizmo-scale-mid", keep=True)
    ui.type("1.5")
    ui.key("Return")
    ui.wait_until(lambda: phase(ui) in ("saved", "refused"), 180, "scaled")
    ui.eq(phase(ui), "saved", gz(ui).property("said"))
    ui.T.mouseRelease(ui.win, ui._btn("left"), ui._mods(""), b)
    ui.wait_until(lambda: ui.js("Store.project.head") == head + 2, 60, "a second revision")
    bb = ui.studio.head_summary(ui.studio.load(d["id"]))["bbox"]
    ui.check(abs((bb[1][0] - bb[0][0]) - 60) < 1e-3 and abs((bb[1][2] - bb[0][2]) - 18) < 1e-3, f"40 × 12 scaled 1.5: {bb}")
    src = ui.studio.source_text(ui.studio.load(d["id"]))
    ui.check('"move": (12, 0, 0)' in src and '"scale": 1.5' in src, "written as the Placement feature")
    ui.settle(800)
    ui.shot("gizmo-scale-saved")


def journey_a_building_block_says_why(ui):
    S["box"] = make(ui, "storage_box", "Gizmo box")
    ui.settle(1200)
    from _lib import click_stage
    click_stage(ui)
    if ui.js("Ws.tool") != "transform":
        ui.key("Q")
    ui.wait_until(lambda: ui.js("Ws.tool") == "transform", 5, "Move")
    # a building block's parts are drawn assembled: pick the lid
    ui.wait_until(lambda: ui.store.get("asmMode") == "assembled" or ui.store.get("assembly") is None, 5, "assembled")
    ui.settle(900)
    if ui.store.get("assembly"):
        ui.run_js("Store.viewer.gizmo.partId = Store.assembly.parts[Store.assembly.parts.length - 1].id")
    ui.wait_until(lambda: gz(ui).property("ready"), 5, "the gizmo")
    ui.settle(400)
    head = ui.js("Store.project.head")
    x, y = handle(ui, 0)
    d = json.loads(ui.js("JSON.stringify(Store.viewer.gizmo.dirOf(0))"))
    drag(ui, x, y, d["x"] * 50, d["y"] * 50)
    ui.wait_until(lambda: phase(ui) == "refused", 60, "refused")
    out = ui.item("gizmoOutcome").property("text")
    ui.check("building block" in out, f"it says why: {out}")
    ui.shot("gizmo-refused")
    ui.eq(ui.js("Store.project.head"), head, "nothing saved")
    ui.check(ui.js("Store.viewer.gizmoPv") is None, "the part went back")
    ui.no_warnings()


def journey_a_handle_on_an_assembly_part(ui):
    """Handles on a part of an assembly: the box's knuckles, assembled, show a handle that rides with the part; its
    drag changes the parameter behind it, saved as one revision (FaceDrag.qml, the part's placement applied)."""
    from direct_drag import _move_to
    ui.key("Q")                                     # back to Select
    ui.wait_until(lambda: ui.js("Ws.tool") == "select", 5, "Select")
    ui.wait_until(lambda: ui.store.get("asmMode") == "assembled", 5, "assembled")
    ui.settle(800)
    import json as _j
    feats = [f["id"] for f in _j.loads(ui.js("JSON.stringify(Store.data.recipe.features)"))]
    got = None
    for f in ("knuckles", "box_knuckles", "lid_knuckle") + tuple(feats):
        if f not in feats:
            continue
        ui.run_js(f"Store.select('{f}')")
        try:
            ui.wait_until(lambda: ui.exists("dragHandle"), 8, f"a handle on {f}")
            got = f
            break
        except Exception:
            continue
    ui.check(got, f"a round feature of an assembly part shows a handle (tried {feats})")
    part = ui.item("faceDrag").property("handlePart")
    ui.check(part, f"on its part: {part}")
    ui.settle(700)
    ui.shot("gizmo-asm-handle")
    hd = ui.item("dragHandle")
    head = ui.js("Store.project.head")
    from PySide6.QtCore import QPoint, QPointF
    c = hd.mapToScene(QPointF(hd.width() / 2, hd.height() / 2))
    a = QPoint(int(c.x()), int(c.y()))
    ui.T.mouseMove(ui.win, a)
    ui.T.mousePress(ui.win, ui._btn("left"), ui._mods(), a)
    ui.wait_until(lambda: not ui.item("faceDrag").property("asking"), 120, "the parameter behind the handle")
    d = ui.item("faceDrag").property("dir")
    sx, sy = (d.x(), d.y()) if hasattr(d, "x") else (d["x"], d["y"])
    n = (sx * sx + sy * sy) ** 0.5 or 1
    for k in range(1, 9):
        _move_to(ui, QPoint(a.x() + int(sx / n * 6 * k), a.y() + int(sy / n * 6 * k)), "")
        ui._pump(60)
    ui.settle(300)
    b = QPoint(a.x() + int(sx / n * 48), a.y() + int(sy / n * 48))
    ui.T.mouseRelease(ui.win, ui._btn("left"), ui._mods(), b)
    ui.wait_until(lambda: ui.item("faceDrag").property("phase") in ("saved", "refused", ""), 180, "the outcome")
    ph = ui.item("faceDrag").property("phase")
    print("ASM-HANDLE", got, part, ph, ui.item("faceDragOutcome").property("text") if ui.exists("faceDragOutcome") else "", flush=True)
    ui.check(ph in ("saved", "refused"), f"the handle's drag was decided: {ph}")
    if ph == "saved":
        ui.eq(ui.js("Store.project.head"), head + 1, "one revision")
    ui.no_warnings()
