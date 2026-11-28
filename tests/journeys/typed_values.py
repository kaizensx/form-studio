"""Typed values beside the pointer while dragging (FaceDrag.qml, TypeIn.qml): Cmd-drag a face, type a number while
the button is still down, and Enter sets exactly that value (not rounded to the parameter's step) and saves it as one
revision; the mouse's release after it changes nothing. A typed value outside the parameter's range is refused with
the range and nothing is saved. Real presses, real keys. Pictures for the crops: typed-*.png."""
from direct_drag import move, phase, press, release
from drag_edit import _info, hits

from _lib import make

DATA = "fresh"
S = {}


def _top(ui):
    top = [(x, y, h) for x, y, h in hits(ui) if h["normal"][2] > 0.95 and h["at"][2] > 39.5 and h["feature"] == "shell"]
    ui.check(top, "a pixel on the box's top rim")
    return max(top, key=lambda t: t[2]["at"][0])


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    S["box"] = make(ui, "storage_box", "Typed box")
    ui.settle(1200)


def journey_type_then_enter_sets_exactly_that_value(ui):
    x, y, h = _top(ui)
    head = ui.js("Store.project.head")
    a = press(ui, x, y)
    ui.wait_until(lambda: _info(ui) is not None and not ui.item("faceDrag").property("asking"), 120, "the parameter behind the face")
    ui.eq(_info(ui)["best"]["key"], "inner_h", "the top is the inner height")
    b = move(ui, a, 0, -30)
    ui.type("37.35")
    ui.settle(200)
    label = ui.item("faceDragLabel").property("text")
    ui.check("37.35" in label and "Enter" in label, f"the typed number beside the pointer: {label}")
    ui.check(not ui.js("Store.hasDraft") or abs((ui.store.get("draftValues") or {}).get("inner_h", 0) - 37.35) > 1e-9,
             "typing alone does not set it")
    ui.shot("typed-face-typing")
    ui.key("Return")
    ui.wait_until(lambda: phase(ui) == "saved", 120, "saved on Enter")
    release(ui, b)
    ui.settle(400)
    ui.eq(ui.js("Store.project.head"), head + 1, "one revision")
    ui.eq(ui.store.get("head")["values"]["inner_h"], 37.35, "exactly the typed value, not rounded to a step")
    ui.check(not ui.js("Store.hasDraft"), "no draft left behind, and the release after Enter added nothing")
    ui.shot("typed-face-saved")


def journey_a_typed_value_out_of_range_is_refused(ui):
    ui.settle(2600)
    x, y, h = _top(ui)
    head = ui.js("Store.project.head")
    v0 = ui.store.get("head")["values"]["inner_h"]
    a = press(ui, x, y)
    ui.wait_until(lambda: _info(ui) is not None and not ui.item("faceDrag").property("asking"), 120, "the parameter")
    best = _info(ui)["best"]
    ui.type(str(int(best["max"]) + 500))
    ui.key("Return")
    ui.wait_until(lambda: phase(ui) == "refused", 30, "refused")
    out = ui.item("faceDragOutcome").property("text")
    ui.check("between" in out and "not kept" in out, f"the readout gives the range: {out}")
    ui.shot("typed-face-refused")
    release(ui, a)
    ui.settle(600)
    ui.eq(ui.js("Store.project.head"), head, "nothing saved")
    ui.eq(ui.store.get("head")["values"]["inner_h"], v0, "the value is what it was")
    ui.wait_until(lambda: not ui.js("Store.hasDraft"), 10, "no draft")
    ui.no_warnings()
