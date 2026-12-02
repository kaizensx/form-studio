"""A part dragged along its joint with the gizmo's joint handle (Gizmo.qml, form/stagetools.py place_joint).

The arm turns on its hinge (0 to 60°). With Move's Rotate, the arm shows one more ring in the datum colour about the
hinge's own axis; held and typed 30, the arm is drawn turned while held and, on Enter, that pose becomes its rest:
its Part(...) declaration is rewritten and the hinge's travel becomes -30 to 30°, so its ends stay where they were.
One revision. A value outside the travel is refused beside the pointer and nothing is saved.
Pictures for the crops: joint-*.png."""
import json

from gizmo import ARM, drag, gz, handle, phase

from _lib import open_project, wait_job

DATA = "fresh"
S = {}


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    d = ui.studio.create_design("Joint arm", ARM)
    S["pid"] = d["id"]
    ui.api("/projects/" + d["id"] + "/run", {"nodes": [], "force": False})
    wait_job(ui, S["pid"])
    open_project(ui, S["pid"])
    ui.settle(800)


def journey_turn_the_arm_on_its_hinge(ui):
    from _lib import click_stage
    click_stage(ui)
    ui.key("Q")
    ui.wait_until(lambda: ui.js("Ws.tool") == "transform", 5, "Q opens Move")
    ui.wait_until(lambda: ui.store.get("asmMode") == "assembled", 5, "assembled, at rest")
    ui.settle(900)
    vp = ui.item("viewport")
    arm = None
    for j in range(40):
        for i in range(40):
            x, y = vp.width() * (i + 0.5) / 40, vp.height() * (j + 0.5) / 40
            h = ui.js("JSON.stringify(Store.viewer.hitAt(%f, %f))" % (x, y))
            h = json.loads(h) if h and h != "null" else None
            if h and h["part"] == "arm":
                arm = (x, y)
                break
        if arm:
            break
    ui.check(arm, "a pixel on the arm")
    ui.click("viewport", arm[0] / vp.width(), arm[1] / vp.height())
    ui.wait_until(lambda: gz(ui).property("partId") == "arm", 5, "the arm picked")
    ui.check(ui.sees("Rotate shows its joint's handle", within=ui.item("gizmoBar")), "Move says where the hinge's handle is")
    ui.click_text("Rotate", within=ui.item("gizmoBar"))
    ui.wait_until(lambda: gz(ui).property("mode") == "rotate", 3, "Rotate")
    ui.wait_until(lambda: gz(ui).property("jointHere") is True, 3, "the hinge's own handle")
    ui.check(ui.sees("the lit handle moves it along Arm tilt", within=ui.item("gizmoBar")), "the bar says what the lit ring is")
    ui.settle(500)
    ui.shot("joint-ready")
    head = ui.js("Store.project.head")
    # outside the travel: refused beside the pointer, nothing saved
    x, y = handle(ui, 4)
    c = gz(ui).property("jc2")
    b = drag(ui, x, y, (c.y() - y) * 0.15, (x - c.x()) * 0.15, keep=True)
    ui.eq(gz(ui).property("axis"), 4, "the joint's ring is held")
    pv = json.loads(ui.js("JSON.stringify(Store.viewer.gizmoPv)"))
    ui.check(pv and pv["ids"][0] == "arm", f"the arm drawn where the hinge takes it: {pv}")
    ui.type("75")
    ui.key("Return")
    ui.wait_until(lambda: phase(ui) == "refused", 5, "75° is outside 0 to 60°")
    ui.check("travel is 0 to 60" in str(gz(ui).property("said")), gz(ui).property("said"))
    ui.T.mouseRelease(ui.win, ui._btn("left"), ui._mods(""), b)
    ui.settle(300)
    ui.eq(ui.js("Store.project.head"), head, "nothing saved")
    # within it: 30°, its new rest
    ui.settle(2000)
    x, y = handle(ui, 4)
    c = gz(ui).property("jc2")
    b = drag(ui, x, y, (c.y() - y) * 0.15, (x - c.x()) * 0.15, keep=True)
    ui.type("30")
    ui.settle(150)
    txt = ui.item("gizmoValue").property("text")
    ui.check("Arm tilt" in txt and "30" in txt, f"the typed angle along the hinge: {txt}")
    ui.shot("joint-typing")
    ui.key("Return")
    ui.wait_until(lambda: phase(ui) in ("saved", "refused"), 120, "the outcome")
    ui.eq(phase(ui), "saved", gz(ui).property("said"))
    ui.T.mouseRelease(ui.win, ui._btn("left"), ui._mods(""), b)
    ui.wait_until(lambda: ui.js("Store.project.head") == head + 1, 30, "one revision")
    src = ui.studio.source_text(ui.studio.load(S["pid"]))
    ui.check('(-30, 30), parent="base"' in src, "the hinge's travel moved the other way: -30 to 30°")
    ui.check("set +30° along its joint" in str(gz(ui).property("said")), gz(ui).property("said"))
    ui.settle(1500)
    ui.shot("joint-saved")
