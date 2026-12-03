"""The words over the live part while a design is built stay legible (tests/fixtures/fake_agent.py: "stages").

- The build's cue (the feature in large type, Cue.qml) stands on a pane with a veil, so it reads when the part
  behind it is as light as the paper or as dark as the room, in either theme.
- The step line of the Designing screen ("Thinking it through", "Building Bore") gets the same pane when a part is
  drawn behind it (a design being rewritten builds over the saved one, so the screen keeps its words in the middle).

The part is zoomed in until it fills the window behind the words, and coloured light, then dark. Each case keeps a
crop of the words at the window's device pixels (200 % of the layout on a Retina screen) beside the screenshots, and
checks the contrast of the words' ink against the pane's own colour as it was drawn.
"""
from PySide6.QtCore import QPointF, QRect
from PySide6.QtGui import QColor, QImage

DATA = "fresh"
LIGHT_PART, DARK_PART = "#efece4", "#202327"


def rect(it):
    p = it.mapToScene(QPointF(0, 0))
    return [p.x(), p.y(), p.x() + it.width(), p.y() + it.height()]


def lum(c: QColor) -> float:
    def ch(v):
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c.redF()) + 0.7152 * ch(c.greenF()) + 0.0722 * ch(c.blueF())


def contrast(a: QColor, b: QColor) -> float:
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def crop(ui, shot, item, name, pad=0):
    """The item's box cut out of the screenshot at device pixels; returns (path, image)."""
    img = QImage(str(shot))
    k = img.width() / ui.win.width()
    r = rect(item)
    box = QRect(round((r[0] - pad) * k), round((r[1] - pad) * k), round((r[2] - r[0] + 2 * pad) * k), round((r[3] - r[1] + 2 * pad) * k))
    out = img.copy(box.intersected(img.rect()))
    p = shot.parent / (name + ".png")
    out.save(str(p))
    return p, out


def pane_colour(img: QImage) -> QColor:
    """The pane as drawn: the most common colour of the crop (the words are a small share of it), sampled on a grid."""
    seen = {}
    for y in range(4, img.height() - 4, 3):
        for x in range(4, img.width() - 4, 3):
            c = img.pixelColor(x, y)
            key = (c.red() // 6, c.green() // 6, c.blue() // 6)
            seen[key] = seen.get(key, 0) + 1
    r, g, b = max(seen, key=seen.get)
    return QColor(r * 6 + 3, g * 6 + 3, b * 6 + 3)


def fill_with(ui, colour):
    """The part in one colour, and so near that it stands behind the whole window."""
    ui.run_js("Store.stageViewer.colorOf = function (p) { return '%s' }" % colour)
    ui.run_js("Store.stageViewer.tween = false; Store.stageViewer.dist = %f" % (ui.dist0 * 0.22))
    ui.settle(700)


def judge(ui, img, tag):
    ink = QColor(ui.js("String(Theme.ink)"))
    pane = pane_colour(img)
    c = contrast(ink, pane)
    print(f"{tag}: ink {ink.name()} on the pane {pane.name()}: contrast {c:.1f}:1", flush=True)
    ui.check(c >= 4.5, f"{tag}: the words read on their pane ({c:.1f}:1, ink {ink.name()}, pane {pane.name()})")


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home" and ui.exists("startComposer"), 30, "Home")
    ui.wait_until(lambda: ui.js("Store.chatReady"), 20, "the stand-in agent")
    ui.settle(400)
    ui.click("startText")
    ui.type("A mounting block built in stages pause %.1f" % (12.0 * ui.slow))
    ui.key("Return")
    ui.wait_until(lambda: ui.store.get("screen") == "designing", 5, "the Designing screen")
    ui.wait_until(lambda: ui.js("!!Store.building && Store.building.at >= 2"), 90, "the second stage")
    ui.run_js("Store.stageViewer.touched()")         # a hand on the view: the camera stops turning
    ui.dist0 = float(ui.js("Store.stageViewer.dist"))
    theme = "dark" if ui.js("Theme.dark") else "light"

    for part, colour in (("light", LIGHT_PART), ("dark", DARK_PART)):
        fill_with(ui, colour)
        cue = ui.item("stageCaption")
        back = ui.item("cueBacking")
        ui.check(back.isVisible(), "the cue stands on its pane")
        shot = ui.shot(f"cue-{theme}-theme-{part}-part")
        _p, img = crop(ui, shot, back, f"crop-cue-{theme}-theme-{part}-part")
        judge(ui, img, f"the cue over a {part} part, {theme} theme")
        _p, img = crop(ui, shot, ui.item("designingProgram"), f"crop-plan-{theme}-theme-{part}-part")
        judge(ui, img, f"the plan's pane over a {part} part, {theme} theme")
        ui.check(cue.isVisible(), "the cue is shown")

    # the step line over a part: the build of a design that exists already (its stages draw over the saved one)
    ui.run_js("Store.building = Object.assign({}, Store.building, { project: 'saved-design' })")
    ui.wait_until(lambda: ui.item("designingState").isVisible() and float(ui.item("designingState").property("opacity")) > 0.99, 5, "the step line")
    for part, colour in (("light", LIGHT_PART), ("dark", DARK_PART)):
        fill_with(ui, colour)
        back = ui.item("designingBacking")
        ui.check(back.isVisible() and float(back.property("opacity")) > 0.99, "the words have their pane over the part")
        shot = ui.shot(f"line-{theme}-theme-{part}-part")
        _p, img = crop(ui, shot, back, f"crop-line-{theme}-theme-{part}-part")
        judge(ui, img, f"the step line over a {part} part, {theme} theme")
    ui.no_warnings()
