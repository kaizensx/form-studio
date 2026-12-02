"""The viewport's instruments and the app's signals (docs/plans/2026-11-30-horizonx-ideas.md): a pick mark where a
measuring click lands, the instrument cursor in Measure, the selection path, toasts that show their time and stack,
and the sound palette (recorded, never played, under test)."""
from _lib import make, open_project

DATA = "fresh"
S = {}


def room(ui, u, v):
    vp = ui.item("viewport")
    l, t, r, b = (float(vp.property(k)) for k in ("insetLeft", "insetTop", "insetRight", "insetBottom"))
    return (l + u * (vp.width() - l - r)) / vp.width(), (t + v * (vp.height() - t - b)) / vp.height()


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    S["pid"] = make(ui, "storage_box", "Instrument box", open=False)
    open_project(ui, S["pid"])


def journey_pick_mark_and_cursor(ui):
    ui.key("M")
    ui.wait_until(lambda: ui.store.get("measuring") is True, 3, "M to start measuring")
    # the pointer over the part: the instrument cursor shows the point under it in design millimetres
    ui.hover("viewport", *room(ui, 0.5, 0.55))
    ui.hover("viewport", *room(ui, 0.51, 0.56))
    ui.wait_until(lambda: ui.item("instrumentCursor").property("visible") is True, 3, "the instrument cursor in Measure")
    ui.wait_until(lambda: "mm" in (ui.item("instrumentRead").property("text") or ""), 3, "a readout in mm under the pointer")
    ui.shot("instrument-cursor")
    # a click on the part leaves a pick mark with the hit in mm
    for u, v in ((0.5, 0.55), (0.45, 0.5), (0.55, 0.6)):
        ui.click("viewport", *room(ui, u, v))
        try:
            ui.wait_until(lambda: ui.store.get("measureFrom") is not None, 4, "the first point")
            break
        except Exception:
            continue
    ui.shot("pick-mark-ring")                 # the ring on its way out (420 ms)
    ui.wait_until(lambda: "X " in (ui.item("pickMarkRead").property("text") or ""), 3, "a pick mark with the hit")
    ui.hover("viewport", *room(ui, 0.2, 0.3))   # the pointer away, so the mark's readout is read alone
    ui.shot("pick-mark")
    ui.key("V")
    ui.wait_until(lambda: ui.store.get("measuring") is False, 3, "V leaves Measure")
    ui.wait_until(lambda: ui.js("Store.viewer.instrumentOn") is False, 3, "the cursor goes with Measure")


def journey_toasts(ui):
    ui.js("Store.toast('Exported bracket.step', 'In Downloads, 412 KB.')")
    ui.js("Store.toast('Committed as r03', 'Regenerating solid, exports and checks.')")
    ui.js("Store.toast('Slicing did not finish', 'The slicer stopped: no printer profile.', true)")
    ui.wait(400)
    ui.check(ui.js("Store.toasts.length") == 3, "three toasts")
    ui.check(float(ui.item("toast_3").property("scale")) == 1.0, "the newest is full size")
    ui.check(ui.js("Feel.lastSound") in ("", "fail"), "a failure asks for the fail sound only when sound is on")
    ui.shot("toasts-stacked")
    ui.key("F6")
    ui.wait_until(lambda: ui.item("toast_3").property("activeFocus") is True, 2, "F6 takes the keyboard to the newest toast")
    ui.shot("toasts-fanned")
    ui.key("Escape")
    ui.wait_until(lambda: ui.js("Store.toasts.length") == 2, 2, "Esc dismisses the toast in focus")
