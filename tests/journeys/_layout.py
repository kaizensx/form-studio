"""Layout checks shared by frame_fit.py and stage_space.py (owner-fix-1): the project rail centred vertically, the
ribbon's groups distributed evenly with equal ends, its captions, icons and labels on one centre line, and every
capsule under the ribbon on the ribbon's left edge and width. Each prints what it measured; with report=True it checks
nothing (the before pictures of a pass)."""

TOP_FOOT = 72          # Theme.paneTop: the panes, the ribbon, the rail and every sheet start here
EDGE = 20              # Theme.edge: the window's foot to a pane's foot
UNDER = ("toolCapsule", "sketchCapsule", "historyCapsule", "gizmoBar")


def _box(it):
    from PySide6.QtCore import QPointF
    p = it.mapToScene(QPointF(0, 0))
    return p.x(), p.y(), float(it.width()), float(it.height())


def _shown(ui, name):
    it = ui.find(name=name)
    if it is None or not it.property("visible") or it.width() <= 0 or not ui._shown(it):
        return None
    return it


def rail(ui, what, report=False):
    """The folded project rail: a capsule whose middle is the middle of the room between the top row's foot
    (paneTop) and the window's foot (less the edge), within 2 px; clear of the conversation's column and the stage's
    capsules."""
    it = _shown(ui, "projectRail")
    if it is None:
        print(f"RAIL {what} {ui.win.width()}: not shown", flush=True)
        return None
    x, y, w, h = _box(it)
    open_ = bool(ui.js("Frame.railOpen"))
    lo, hi = TOP_FOOT, ui.win.height() - EDGE
    up, down = y - lo, hi - (y + h)
    print(f"RAIL {what} {ui.win.width()}x{ui.win.height()}: {x:.0f},{y:.1f} {w:.0f}x{h:.1f} open={open_}: "
          f"{up:.1f} above, {down:.1f} below", flush=True)
    if report:
        return up, down
    if open_:
        ui.check(abs(y - lo) <= 0.5 and abs(down) <= 0.5, f"{what}: the opened rail is a pane from paneTop to the foot: {up:.1f}/{down:.1f}")
    else:
        ui.check(abs(up - down) <= 2, f"{what}: the folded rail is centred vertically within 2 px: {up:.1f} above, {down:.1f} below")
        ui.check(up >= 0 and down >= 0, f"{what}: the rail stays between the top row and the foot")
    # nothing of the stage or the conversation stands on it
    for n in ("toolRibbon", "talk", "toolDock", "toolCapsule", "historyCapsule", "stageStatus"):
        o = _shown(ui, n)
        if o is None:
            continue
        ox, oy, ow, oh = _box(o)
        hit = ox < x + w - 0.5 and x < ox + ow - 0.5 and oy < y + h - 0.5 and y < oy + oh - 0.5
        ui.check(not hit, f"{what}: the rail ({x:.0f},{y:.0f} {w:.0f}x{h:.0f}) does not overlap {n} ({ox:.0f},{oy:.0f} {ow:.0f}x{oh:.0f})")
    return up, down


def ribbon(ui, what, report=False):
    """The ribbon's groups fill it evenly: every rule (between groups, before More, before Hide) the same width within
    2 px, so no empty stretch stands before Hide; the room before the first tool equals the room after Hide within
    1 px; captions, icons and labels share the band's centre line within 1 px."""
    r = _shown(ui, "toolRibbon")
    if r is None:
        return None
    rx, ry, rw, rh = _box(r)
    rules = []
    for it in ui.find_all(name=None, within=r):
        n = it.objectName() or ""
        if n.startswith("ribbonRule-") and it.property("visible") and ui._shown(it):
            rules.append((n[11:], round(float(it.width()), 1)))
    btns = [it for it in ui.find_all(within=r) if (it.objectName() or "").startswith("ribbon-") and ui._shown(it)]
    hide = _shown(ui, "ribbonHide")
    first = min((_box(b)[0] for b in btns), default=rx)
    lead = first - rx
    tail = (rx + rw) - (_box(hide)[0] + hide.width()) if hide is not None else 0
    ws = [w for _, w in rules]
    print(f"RIBBON-SPREAD {what} {ui.win.width()}: {rx:.0f}+{rw:.0f}; rules {rules}; ends {lead:.1f} / {tail:.1f}", flush=True)
    mid = ry + rh / 2
    lines = []
    for it in ui.find_all(within=r):
        n = it.objectName() or ""
        if not ui._shown(it):
            continue
        if n.startswith("ribbonCaption-") and it.property("capMid") is not None:
            lines.append((n, it.mapToScene(_pt(0, float(it.property("capMid")))).y()))
        elif n == "ribbonLabel" and it.parentItem().property("capMid") is not None:
            b = it.parentItem()
            lines.append(("label:" + str(b.property("label")), b.mapToScene(_pt(0, float(b.property("capMid")))).y()))
        elif n == "ribbonIcon":
            lines.append(("icon", it.mapToScene(_pt(0, it.height() / 2)).y()))
    off = [round(v - mid, 2) for _, v in lines]
    worst = max((abs(o) for o in off), default=0)
    caps = [(n, round(v - mid, 2)) for n, v in lines if n.startswith("ribbonCaption-")]
    labs = sorted({round(v - mid, 2) for n, v in lines if n.startswith("label:")})
    icons = sorted({round(v - mid, 2) for n, v in lines if n == "icon"})
    print(f"RIBBON-LINE {what} {ui.win.width()}: centre {mid:.1f}; captions {caps}; labels {labs}; icons {icons}; worst {worst:.2f}", flush=True)
    if report:
        return rules
    if len(ws) > 1:
        ui.check(max(ws) - min(ws) <= 2, f"{what}: the ribbon's groups are distributed evenly (rules within 2 px): {rules}")
    ui.check(abs(lead - tail) <= 1, f"{what}: equal room at both ends of the ribbon: {lead:.1f} / {tail:.1f}")
    ui.check(worst <= 1.0, f"{what}: captions, icons and labels share the ribbon's centre line within 1 px: worst {worst:.2f} "
                           f"(captions {caps}, labels {labs}, icons {icons})")
    return rules


def _pt(x, y):
    from PySide6.QtCore import QPointF
    return QPointF(x, y)


def under(ui, what, report=False):
    """Every capsule that stands under the ribbon: the ribbon's left edge within 1 px, its width within 1 px, one
    line's height (40, more only when it wraps) and the radius 20."""
    r = _shown(ui, "toolRibbon")
    if r is None:
        return []
    rx, ry, rw, rh = _box(r)
    out = []
    for n in UNDER:
        it = _shown(ui, n)
        if it is None:
            continue
        x, y, w, h = _box(it)
        if y < ry + rh - 0.5:
            continue
        rad = float(it.property("radius") or 0)
        out.append((n, round(x - rx, 1), round(w - rw, 1), h, rad))
        print(f"UNDER {what} {ui.win.width()}: {n} at {x:.0f}+{w:.0f} h {h:.0f} r {rad:.0f}; ribbon {rx:.0f}+{rw:.0f}: "
              f"left {x - rx:+.1f}, width {w - rw:+.1f}", flush=True)
        if report:
            continue
        ui.check(abs(x - rx) <= 1, f"{what}: {n} shares the ribbon's left edge within 1 px: {x:.1f} vs {rx:.1f}")
        ui.check(abs(w - rw) <= 1, f"{what}: {n} is as wide as the ribbon within 1 px: {w:.1f} vs {rw:.1f}")
        ui.check(h >= 40 - 0.5 and abs(rad - 20) <= 0.5, f"{what}: {n} is one line (40 px, radius 20): {h:.0f}, r {rad:.0f}")
    return out
