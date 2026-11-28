"""Wave N, direct manipulation on the stage (FaceDrag.qml, form/dragface.py): Cmd-drag a face with Shift held snaps it
to whole steps and level with another face; the kernel rebuilds the part while it moves; on release the value is saved
as one revision. A value the design refuses is not saved: the readout says why and the part snaps back. A selected
round feature shows a handle; dragging it changes the parameter behind it the same way. Real presses on real pixels.
Pictures for the crops: direct-*.png (one mid-drag)."""
from drag_edit import _info, hits

from _lib import make

DATA = "fresh"
S = {}


def press(ui, x, y, mods="ctrl"):
    from PySide6.QtCore import QPoint, QPointF
    vp = ui.item("viewport")
    a = vp.mapToScene(QPointF(x, y))
    a = QPoint(int(a.x()), int(a.y()))
    ui.T.mouseMove(ui.win, a)
    ui.T.mousePress(ui.win, ui._btn("left"), ui._mods(mods), a)
    return a


def _move_to(ui, p, mods):
    """A move with the left button down and these modifiers held (QTest's mouseMove carries none)."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QGuiApplication, QMouseEvent
    lp = QPointF(p)
    ev = QMouseEvent(QEvent.Type.MouseMove, lp, lp, ui.win.mapToGlobal(lp), Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, ui._mods(mods))
    QGuiApplication.sendEvent(ui.win, ev)


def move(ui, a, dx, dy, steps=10, mods="ctrl", shot=None):
    from PySide6.QtCore import QPoint
    for k in range(1, steps + 1):
        _move_to(ui, QPoint(a.x() + dx * k // steps, a.y() + dy * k // steps), mods)
        ui._pump(60)
        if shot and k == steps // 2:
            ui.wait_until(lambda: ui.store.get("preview") is not None, 120, "the live preview")
            ui.settle(500)
            ui.shot(shot)
    ui.settle(300)
    return QPoint(a.x() + dx, a.y() + dy)


def release(ui, b, mods="ctrl"):
    ui.T.mouseRelease(ui.win, ui._btn("left"), ui._mods(mods), b)
    ui._pump(30)


def phase(ui):
    return ui.item("faceDrag").property("phase")


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    S["box"] = make(ui, "storage_box", "Direct box")
    ui.settle(1200)


def journey_shift_snaps_and_release_saves_one_revision(ui):
    top = [(x, y, h) for x, y, h in hits(ui) if h["normal"][2] > 0.95 and h["at"][2] > 39.5 and h["feature"] == "shell"]
    ui.check(top, "a pixel on the box's top rim")
    x, y, h = max(top, key=lambda t: t[2]["at"][0])
    head = ui.js("Store.project.head")
    a = press(ui, x, y, "ctrl+shift")
    ui.wait_until(lambda: _info(ui) is not None and not ui.item("faceDrag").property("asking"), 120, "the parameter behind the face")
    info = _info(ui)
    ui.eq(info["best"]["key"], "inner_h", "the top is the inner height")
    ui.check(len(info.get("snaps") or []) > 0, f"the engine offers levels to snap to: {info.get('snaps')}")
    b = move(ui, a, 0, -70, mods="ctrl+shift", shot="direct-mid-drag")
    v = ui.store.get("draftValues").get("inner_h")
    ui.check(v is not None and abs(v - round(v)) < 1e-9, f"Shift snaps to whole millimetres: {v}")
    label = ui.item("faceDragLabel").property("text")
    ui.check("→" in label, f"the readout: {label}")
    release(ui, b, "ctrl+shift")
    ui.wait_until(lambda: phase(ui) == "saved", 120, "saved on release")
    ui.eq(ui.js("Store.project.head"), head + 1, "one revision")
    ui.check(not ui.js("Store.hasDraft"), "no draft left")
    ui.eq(ui.store.get("head")["values"]["inner_h"], v, "the revision holds the dragged value")
    ui.check(ui.item("faceDragOutcome").property("text").startswith("Saved as"), "the readout says where it went")
    ui.shot("direct-saved")


def journey_a_refused_value_snaps_back(ui):
    ui.settle(2800)
    # the box's rounded corner in plan: its normal is diagonal, so the drag moves the corner radius
    corner = [(x, y, h) for x, y, h in hits(ui, 40) if h["feature"] == "shell" and abs(h["normal"][2]) < 0.05
              and abs(h["normal"][0]) > 0.5 and abs(h["normal"][1]) > 0.5 and h["at"][2] > 8]
    ui.check(corner, "a pixel on a rounded corner")
    x, y, h = corner[len(corner) // 2]
    head = ui.js("Store.project.head")
    vals0 = dict(ui.store.get("head")["values"])
    a = press(ui, x, y)
    ui.wait_until(lambda: _info(ui) is not None and not ui.item("faceDrag").property("asking"), 120, "the parameter behind the corner")
    best = _info(ui)["best"]
    print("REFUSE-PARAM", best["key"], best["rate"], best["min"], best["max"], flush=True)
    # drag the way that makes the parameter smaller, past what the design allows
    d = ui.item("faceDrag").property("dir")
    sx, sy = (d.x(), d.y()) if hasattr(d, "x") else (d["x"], d["y"])
    n = (sx * sx + sy * sy) ** 0.5 or 1
    sign = -1 if best["rate"] > 0 else 1
    b = move(ui, a, int(sign * sx / n * 260), int(sign * sy / n * 260), steps=14)
    release(ui, b)
    ui.wait_until(lambda: phase(ui) in ("refused", "saved"), 180, "the outcome")
    out = ui.item("faceDragOutcome").property("text")
    print("REFUSE-OUTCOME", phase(ui), out, flush=True)
    ui.eq(phase(ui), "refused", "the design refuses it")
    ui.check(len(out) > 10, f"the readout says why: {out}")
    ui.shot("direct-refused")
    ui.wait_until(lambda: not ui.js("Store.hasDraft"), 10, "snapped back: no draft")
    ui.eq(ui.js("Store.project.head"), head, "nothing saved")
    ui.eq(ui.store.get("head")["values"][best["key"]], vals0[best["key"]], "the value is what it was")


def journey_a_handle_on_a_round_feature(ui):
    S["ad"] = make(ui, "hose_adapter", "Direct adapter")
    ui.settle(1500)
    import json
    feats = [f["id"] for f in json.loads(ui.js("JSON.stringify(Store.data.recipe.features)"))]
    got = None
    for f in feats:
        ui.run_js(f"Store.select('{f}')")
        try:
            ui.wait_until(lambda: ui.exists("dragHandle"), 6, f"a handle on {f}")
            got = f
            break
        except Exception:
            continue
    ui.check(got, f"a round feature shows a drag handle (tried {feats})")
    ui.settle(900)
    ui.shot("direct-handle")
    hd = ui.item("dragHandle")
    head = ui.js("Store.project.head")
    from PySide6.QtCore import QPoint, QPointF
    c = hd.mapToScene(QPointF(hd.width() / 2, hd.height() / 2))
    a = QPoint(int(c.x()), int(c.y()))
    ui.T.mouseMove(ui.win, a)
    ui.T.mousePress(ui.win, ui._btn("left"), ui._mods(), a)
    ui.wait_until(lambda: _info(ui) is not None and not ui.item("faceDrag").property("asking"), 120, "the parameter behind the handle")
    best = (_info(ui) or {}).get("best")
    ui.check(best, f"the handle drives a parameter: {(_info(ui) or {}).get('text')}")
    d = ui.item("faceDrag").property("dir")
    sx, sy = (d.x(), d.y()) if hasattr(d, "x") else (d["x"], d["y"])
    n = (sx * sx + sy * sy) ** 0.5 or 1
    b = move(ui, a, int(sx / n * 60), int(sy / n * 60), mods="", shot="direct-handle-mid")
    fd = ui.item("faceDrag")
    print("HANDLE-DRAG", best["key"], best["rate"], fd.property("from"), fd.property("value"), fd.property("travel"), flush=True)
    ui.check(abs(float(fd.property("value")) - float(fd.property("from"))) > 1e-6, "the handle moved the value")
    release(ui, b, "")
    ui.wait_until(lambda: phase(ui) in ("saved", "refused"), 180, "the outcome")
    print("HANDLE", got, best["key"], phase(ui), ui.item("faceDragOutcome").property("text"), flush=True)
    if phase(ui) == "saved":
        ui.eq(ui.js("Store.project.head"), head + 1, "one revision from the handle")
    ui.no_warnings()
