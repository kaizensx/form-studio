"""The ribbon's eye folds it toward its own right end, on its own row, and unfolds it again.

Folded, the glass narrows to a small capsule at the right end of the ribbon's row, where the eye was: the same top
and height as the row, its right edge on the right edge of the capsules above (the search and settings capsule), with
the four universal tools, More (every other tool of the mode, by group) and Show. Nothing goes to the stage's left
edge (there is no dock), and nothing under the row moves: the stage's head, the column, the view cube and the pane
stay where they are. The glass glides between the two widths (one eased glide, its right edge still), the tools
come in as it lands, and the fold is remembered when the design is opened again. Idle folded, nothing redraws.
Pictures (FORM_CRAFT_OUT): the whole window folded and unfolded, and 200 % crops of the row."""
import os
import time

from _lib import make, open_project, toasts_gone

DATA = "fresh"
FOUR = ("select", "measure", "section", "annotate")
S = {}


def rect(ui, name):
    it = ui.item(name) if isinstance(name, str) else name
    p = it.mapToScene(it.boundingRect().topLeft())
    return (round(p.x(), 1), round(p.y(), 1), round(it.width(), 1), round(it.height(), 1))


def _out(ui, name):
    out = os.environ.get("FORM_CRAFT_OUT")
    if not out:
        return None
    from pathlib import Path
    Path(out).mkdir(parents=True, exist_ok=True)
    return Path(out) / f"{name}-{ui.win.width()}x{ui.win.height()}-{os.environ.get('FORM_APPEARANCE', 'dark')}.png"


def rest(ui):
    ui.hover("viewport", 0.55, 0.62)           # the pointer off the controls: no tooltip in the picture
    ui.settle(300)


def whole(ui, name):
    p = _out(ui, name)
    if p is None:
        return
    rest(ui)
    ui._pump(80)
    ui.grab().save(str(p))


def crop(ui, items, name, pad=10):
    """At 200 % around the items (scene coordinates), as docs/WORKFLOW.md asks."""
    p = _out(ui, name)
    if p is None:
        return
    rest(ui)
    from PySide6.QtCore import QRect, Qt
    ui._pump(80)
    img = ui.grab()
    dpr = img.devicePixelRatio() or 1.0
    rs = [rect(ui, i) if isinstance(i, str) else i for i in items]
    x0, y0 = max(0, min(r[0] for r in rs) - pad), max(0, min(r[1] for r in rs) - pad)
    x1, y1 = min(ui.win.width(), max(r[0] + r[2] for r in rs) + pad), max(r[1] + r[3] for r in rs) + pad
    r = QRect(int(x0 * dpr), int(y0 * dpr), int((x1 - x0) * dpr), int((y1 - y0) * dpr))
    img.copy(r).scaled(int(r.width() * 2 / dpr), int(r.height() * 2 / dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation).save(str(p))


def frames(ui, ms):
    n = [0]

    def tick():
        n[0] += 1
    ui.win.frameSwapped.connect(tick)
    ui._pump(ms)
    ui.win.frameSwapped.disconnect(tick)
    return n[0]


def under(ui):
    """What stands under the ribbon's row and must not move when it folds."""
    out = {"head": ui.js("Frame.underTop"), "stageL": ui.js("Frame.stageL"), "stageR": ui.js("Frame.stageR"),
           "insetTop": ui.js("Store.viewer.insetTop")}
    for n in ("viewCube", "programPane"):
        if ui.exists(n) and ui._shown(ui.item(n)):
            out[n] = rect(ui, n)
    return out


def glide(ui, name):
    """Click the eye and watch the glass: every width it takes and its right edge, until it lands."""
    rb, seen = ui.item("toolRibbon"), []

    def took():
        seen.append((rb.width(), rb.x() + rb.width()))
    rb.widthChanged.connect(took)
    ui.hover("ribbonHide")
    ui.settle(200)
    ui.click("ribbonHide")
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < 0.7:
        ui._pump(16)
    rb.widthChanged.disconnect(took)
    ui.settle(300)
    return seen


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    S["pid"] = make(ui, "storage_box", "Parts box", purpose="model")
    ui.wait_until(lambda: ui.js("!!Store.viewer && !Store.viewer.revealing && Store.buildOf === 0") is True, 60, "the build-up to end")
    toasts_gone(ui)
    ui.click("stage-shape")
    ui.settle(500)
    W = ui.win.width()

    # ── unfolded (the default): the row across the window between its gutters ──
    full = rect(ui, "toolRibbon")
    tools = rect(ui, "toolsCapsule")
    top = [rect(ui, n) for n in ("titleCapsule", "stageTabs", "toolsCapsule")]
    ui.eq(full[3], 40.0, "one slim band")
    ui.check(abs(full[0] - 20) <= 1 and abs(full[0] + full[2] - (W - 20)) <= 1, f"across the window between its gutters: {full}")
    ui.check(abs(full[0] + full[2] - (tools[0] + tools[2])) <= 1, f"its right end under the right end of the capsules above: {full} / {tools}")
    ui.check(ui.item("ribbonHide").property("label") == "Hide tools", "the eye says Hide tools")
    ui.check(ui._shown(ui.item("ribbon-sketch")), "Sketch is in the band")
    stage = under(ui)
    whole(ui, "ribbon-unfolded")
    crop(ui, ["titleCapsule", "toolsCapsule", "toolRibbon"], "ribbon-row-unfolded")

    # ── fold: the glass narrows toward its right end, one eased glide; its right edge never moves ──
    seen = glide(ui, "fold")
    fold = rect(ui, "toolRibbon")
    foldW = float(ui.item("toolRibbon").property("foldW"))
    ws = [w for w, _r in seen]
    print(f"FOLD GLIDE: {len(ws)} widths, {ws[:3]} .. {ws[-3:]}", flush=True)
    ui.check(len([w for w in ws if foldW + 2 < w < full[2] - 2]) >= 3, f"the glass glides to its folded width, it does not cut: {ws}")
    ui.check(all(b <= a + 0.5 for a, b in zip(ws, ws[1:])), f"it only narrows on the way: {ws}")
    ui.check(all(abs(r - (W - 20)) <= 1 for _w, r in seen), f"its right edge stands still while it narrows: {[r for _w, r in seen]}")
    # where it lands: the right end of its own row, aligned with the capsules above
    ui.eq(fold[1], full[1], "folded: the row's top")
    ui.eq(fold[3], full[3], "folded: the row's height")
    ui.check(abs(fold[2] - foldW) <= 1 and fold[2] <= 320, f"folded: a small capsule ({fold[2]} px, the four, More and Show)")
    ui.check(abs(fold[0] + fold[2] - (tools[0] + tools[2])) <= 1, f"folded: its right edge on the capsules' above: {fold} / {tools}")
    ui.check(fold[0] > W / 2, f"folded: at the right of the window, nothing to the left: {fold}")
    ui.check(not ui.exists("toolDock") and not ui.exists("railSelect"), "no dock: nothing goes to the stage's left edge")
    ui.eq([rect(ui, n) for n in ("titleCapsule", "stageTabs", "toolsCapsule")], top, "the capsules above have not moved")
    ui.eq(under(ui), stage, "nothing under the row moved: the stage's head, its edges, the cube, the pane")
    # what it holds: the four, More and Show, each inside the capsule, on its centre line
    cy = fold[1] + fold[3] / 2
    for t in FOUR:
        b = rect(ui, "ribbon-" + t)
        ui.check(ui._shown(ui.item("ribbon-" + t)) and ui.item("ribbon-" + t).property("compact") is True, f"folded: {t}, an icon")
        ui.check(fold[0] + 2 <= b[0] and b[0] + b[2] <= fold[0] + fold[2] - 2 and abs(b[1] + b[3] / 2 - cy) <= 0.6, f"folded: {t} inside, centred: {b} / {fold}")
    for n in ("ribbonMore", "ribbonHide"):
        b = rect(ui, n)
        ui.check(ui._shown(ui.item(n)) and fold[0] <= b[0] and b[0] + b[2] <= fold[0] + fold[2] and abs(b[1] + b[3] / 2 - cy) <= 0.6, f"folded: {n} inside, centred: {b}")
    ui.check(rect(ui, "ribbonHide")[0] + 32 + 4 - (fold[0] + fold[2]) <= 1, "Show stands at the capsule's right end, where Hide was")
    ui.eq(ui.item("ribbonHide").property("label"), "Show tools", "folded: the eye says Show tools")
    ui.check(not ui.exists("ribbon-sketch") or not ui._shown(ui.item("ribbon-sketch")), "folded: the mode's tools are under More")
    whole(ui, "ribbon-folded")
    crop(ui, ["titleCapsule", "toolsCapsule", "toolRibbon"], "ribbon-row-folded")
    crop(ui, ["toolsCapsule", "toolRibbon"], "ribbon-capsule-folded")

    # ── folded, every tool still acts: More lists the mode's tools by group; one of them runs ──
    ui.hover("ribbonMore")
    ui.settle(200)
    ui.click("ribbonMore")
    ui.wait_until(lambda: ui.exists("ribbonMore-sketch") and ui.exists("ribbonMore-fillet"), 3, "More: the mode's tools")
    ui.settle(200)
    crop(ui, ["toolRibbon", "ribbonMore-sketch", "ribbonMore-fillet"], "ribbon-more-folded")
    ui.click("ribbonMore-fillet")
    ui.wait_until(lambda: ui.js("Ws.tool") == "annotate" and ui.js("Ws.want") == "fillet", 3, "Fillet from the folded capsule's More")
    ui.wait_until(lambda: ui.item("ribbonMore").property("marked") is True, 3, "More is marked while one of its tools is in use")
    ui.click("ribbon-select")
    ui.wait_until(lambda: ui.js("Ws.tool") == "select" and ui.js("Ws.want") == "", 3, "the capsule's Select puts Fillet down")
    ui.click("ribbon-measure")
    ui.wait_until(lambda: ui.js("Ws.tool") == "measure", 3, "Measure from the folded capsule")
    ui.click("ribbon-select")
    ui.wait_until(lambda: ui.js("Ws.tool") == "select", 3, "Select again")

    # ── every mode: the same capsule in the same place ──
    for mode in ("prove", "release", "document", "shape"):
        ui.click("stage-" + mode)
        ui.settle(450)
        ui.eq(rect(ui, "toolRibbon"), fold, f"{mode}: the folded capsule stands where it stood")
        for t in FOUR:
            ui.check(ui._shown(ui.item("ribbon-" + t)), f"{mode}: {t} in the capsule")

    # ── idle folded: nothing redraws ──
    rest(ui)
    ui.settle(1500)
    n = frames(ui, 2000)
    print(f"FOLDED IDLE: {n} frames in 2 s", flush=True)
    ui.check(n <= 2, f"idle redraws with the ribbon folded: {n} frames in 2 s")

    # ── remembered: the design opened again is still folded, in the same place ──
    ui.run_js("Store.home()")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 10, "Home")
    open_project(ui, S["pid"])
    ui.click("stage-shape")
    ui.settle(600)
    ui.eq(rect(ui, "toolRibbon"), fold, "folded is remembered, in the same place")

    # ── unfold: the glass widens back across the row; its right edge never moves; the tools come in as it lands ──
    seen = glide(ui, "unfold")
    ws = [w for w, _r in seen]
    print(f"UNFOLD GLIDE: {len(ws)} widths, {ws[:3]} .. {ws[-3:]}", flush=True)
    ui.check(len([w for w in ws if foldW + 2 < w < full[2] - 2]) >= 3, f"the glass glides back, it does not cut: {ws}")
    ui.check(all(b >= a - 0.5 for a, b in zip(ws, ws[1:])), f"it only widens on the way: {ws}")
    ui.check(all(abs(r - (W - 20)) <= 1 for _w, r in seen), "its right edge stands still while it widens")
    ui.eq(rect(ui, "toolRibbon"), full, "unfolded: the row across the window again")
    ui.check(ui._shown(ui.item("ribbon-sketch")) and ui.item("ribbonClip").opacity() > 0.99, "the mode's tools are back in the band")
    ui.eq(ui.item("ribbonHide").property("label"), "Hide tools", "the eye says Hide tools again")
    ui.eq(under(ui), stage, "nothing under the row moved")
    crop(ui, ["titleCapsule", "toolsCapsule", "toolRibbon"], "ribbon-row-unfolded-again")
