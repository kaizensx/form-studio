"""Layout checks shared by frame_fit.py and stage_space.py (owner-fix-1). The frame, top to bottom: the top row; the
ribbon across the window between its gutters; under it, on one line, the conversation's column, the stage, the view
cube and the pane. The project rail is a strip inside the column while the column is open, and a capsule centred
vertically on the left while the conversation is the bar. The ribbon's groups are distributed evenly with equal ends,
its captions, icons and labels on one centre line; every capsule under the ribbon stands on the stage's edges. Each
check prints what it measured; with report=True it checks nothing (the before pictures of a pass)."""

TOP_FOOT = 72          # Theme.paneTop: the foot of the top row and its gap; the ribbon starts here
EDGE = 20              # Theme.edge: the window's gutter
UNDER = ("toolCapsule", "sketchCapsule", "historyCapsule", "gizmoBar")
WS = ("(function(){var w=null;(function f(x){if(w||!x)return;if(x.objectName==='workspace'){w=x;return}"
      "var k=x.children||[];for(var i=0;i<k.length;i++)f(k[i])})(win.contentItem);return w})()")


def _box(it):
    from PySide6.QtCore import QPointF
    p = it.mapToScene(QPointF(0, 0))
    return p.x(), p.y(), float(it.width()), float(it.height())


def _shown(ui, name):
    it = ui.find(name=name)
    if it is None or not it.property("visible") or it.width() <= 0 or not ui._shown(it):
        return None
    return it


def under_top(ui):
    """The line under the ribbon (Frame.underTop): where the column, the stage, the cube and the pane start."""
    return float(ui.js("Frame.underTop"))


def rail(ui, what, report=False):
    """The project rail. The column open: inside it, at its left and at its head, with no glass of its own. The
    conversation folded to the bar: a capsule whose middle is the middle of the room between the line under the ribbon
    and the window's foot (less the gutter), within 2 px. Opened: a pane from that line to the foot. Never on the
    ribbon, the dock, the stage's capsules or the size line."""
    it = _shown(ui, "projectRail")
    if it is None:
        print(f"RAIL {what} {ui.win.width()}: not shown", flush=True)
        return None
    last = None
    for _ in range(20):                          # it glides for 220 ms when the column or the window changes
        now = (_box(it), ui.win.height())
        if now == last:
            break
        last = now
        ui._pump(150)
    x, y, w, h = _box(it)
    open_ = bool(ui.js("Frame.railOpen"))
    col = (ui.js("Store.talkCol") or 0) > 0
    lo, hi = under_top(ui), ui.win.height() - EDGE
    up, down = y - lo, hi - (y + h)
    inside = bool(it.property("inColumn"))
    print(f"RAIL {what} {ui.win.width()}x{ui.win.height()}: {x:.0f},{y:.1f} {w:.0f}x{h:.1f} open={open_} column={col} "
          f"inColumn={inside}: {up:.1f} under the line, {down:.1f} above the foot", flush=True)
    if report:
        return up, down
    others = ("toolRibbon", "toolDock", "toolCapsule", "historyCapsule", "stageStatus")
    if open_:
        ui.check(abs(up) <= 0.5 and abs(down) <= 0.5, f"{what}: the opened rail is a pane from the line under the ribbon to the foot: {up:.1f}/{down:.1f}")
        others += ("talk",)
    elif col:
        t = _shown(ui, "talk")
        tx = _box(t)[0] if t is not None else x + w
        ui.check(inside and bool(it.property("bare")), f"{what}: with the column open the rail is part of it, no glass of its own")
        ui.check(abs(up) <= 1 and abs(x - EDGE) <= 1 and x + w <= tx + 0.5,
                 f"{what}: the rail stands in the column at its left and its head: rail {x:.0f},{y:.0f}+{w:.0f}, column words from {tx:.0f}")
        # the column's glass reaches out under it
        g = ui.js("(function(){var t=null;(function f(x){if(t||!x)return;if(x.objectName==='talk'){t=x;return}var k=x.children||[];for(var i=0;i<k.length;i++)f(k[i])})(win.contentItem);return t?t.glassLeft:-1})()")
        ui.check(g is not None and tx - g <= EDGE + 1, f"{what}: the column's glass reaches the window's gutter under the rail: {tx} - {g}")
    else:
        ui.check(not inside and abs(up - down) <= 2, f"{what}: the folded rail is a capsule centred vertically within 2 px: {up:.1f} above, {down:.1f} below")
        ui.check(up >= 0 and down >= 0, f"{what}: the rail stays between the line under the ribbon and the foot")
        others += ("talk",)
    for n in others:
        o = _shown(ui, n)
        if o is None:
            continue
        ox, oy, ow, oh = _box(o)
        hit = ox < x + w - 0.5 and x < ox + ow - 0.5 and oy < y + h - 0.5 and y < oy + oh - 0.5
        ui.check(not hit, f"{what}: the rail ({x:.0f},{y:.0f} {w:.0f}x{h:.0f}) does not overlap {n} ({ox:.0f},{oy:.0f} {ow:.0f}x{oh:.0f})")
    return up, down


def rows(ui, what, report=False):
    """The second row and the line under it: the ribbon from the window's left gutter to its right one within 1 px;
    the column (when open), the pane and the view cube start on one line within 1 px, the line under the ribbon."""
    r = _shown(ui, "toolRibbon")
    if r is None:
        return None
    rx, ry, rw, rh = _box(r)
    W = ui.win.width()
    tops = {}
    for n in ("talk", "programPane", "viewCube", "panesButton"):
        o = _shown(ui, n)
        if o is None:
            continue
        if n == "talk" and not (ui.js("Store.talkCol") or 0) > 0:
            continue                                  # the bar under the part is not a column
        tops[n] = round(_box(o)[1], 1)
    line = under_top(ui)
    print(f"ROWS {what} {W}: ribbon {rx:.0f}+{rw:.0f} (gutters {EDGE}..{W - EDGE}) at {ry:.0f}; line {line:.0f}; tops {tops}", flush=True)
    if report:
        return tops
    ui.check(abs(rx - EDGE) <= 1 and abs(rx + rw - (W - EDGE)) <= 1, f"{what}: the ribbon spans the window between its gutters: {rx:.1f}+{rw:.1f} in {W}")
    ui.check(abs(line - (ry + rh + 8)) <= 0.5, f"{what}: the line under the ribbon is the grid's gap under it: {line} vs {ry + rh}")
    for n, t in tops.items():
        ui.check(abs(t - line) <= 1, f"{what}: {n} starts on the line under the ribbon within 1 px: {t} vs {line}")
    return tops


def ribbon(ui, what, report=False):
    """Measured once the ribbon's content stands still (a mode's groups are made anew when the mode or the Bench
    changes, and cross-fade in 180 ms): two samples 150 ms apart that agree."""
    last = None
    for _ in range(20):
        now = _ribbon_numbers(ui)
        if now is None or now == last:
            break
        last = now
        ui._pump(150)
    return _ribbon_check(ui, what, report)


def _ribbon_numbers(ui):
    r = _shown(ui, "toolRibbon")
    if r is None:
        return None
    out = []
    for it in ui.find_all(within=r):
        n = it.objectName() or ""
        if (n.startswith("ribbonRule-") or n.startswith("ribbon-") or n == "ribbonIcon") and ui._shown(it):
            b = _box(it)
            out.append((n, round(b[0]), round(b[1]), round(b[2])))
    return tuple(sorted(out))


def _ribbon_check(ui, what, report=False):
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
        even = max(ws) - min(ws) <= 2
        # a sparse mode: the gaps between its groups capped (44 px), the groups together in the middle between the
        # four universal tools and Hide, the rule after the four and the one before Hide equal within 2 px
        inner = ws[1:-1]
        gathered = (len(ws) >= 3 and abs(ws[0] - ws[-1]) <= 2 and all(w <= 44 + 0.5 for w in inner)
                    and (not inner or max(inner) - min(inner) <= 1) and ws[0] >= max(inner or [0]))
        ui.check(even or gathered, f"{what}: the ribbon's groups are spread evenly, or gathered in the middle with capped gaps: {rules}")
    ui.check(abs(lead - tail) <= 1, f"{what}: equal room at both ends of the ribbon: {lead:.1f} / {tail:.1f}")
    ui.check(worst <= 1.0, f"{what}: captions, icons and labels share the ribbon's centre line within 1 px: worst {worst:.2f} "
                           f"(captions {caps}, labels {labs}, icons {icons})")
    return rules


def _pt(x, y):
    from PySide6.QtCore import QPointF
    return QPointF(x, y)


def under(ui, what, report=False):
    """Every capsule that stands under the ribbon: on the stage's edges (its left edge and as wide as the stage up to
    the view cube) within 1 px, one line's height (40, more only when it wraps) and the radius 20, never over the
    column or the pane."""
    r = _shown(ui, "toolRibbon")
    if r is None:
        return []
    rx, ry, rw, rh = _box(r)
    sl, sr = float(ui.js("Frame.stageL")), float(ui.js("Frame.stageR"))
    out = []
    for n in UNDER:
        it = _shown(ui, n)
        if it is None:
            continue
        x, y, w, h = _box(it)
        if y < ry + rh - 0.5:
            continue
        rad = float(it.property("radius") or 0)
        out.append((n, round(x - sl, 1), round(x + w - sr, 1), h, rad))
        print(f"UNDER {what} {ui.win.width()}: {n} at {x:.0f}+{w:.0f} y {y:.0f} h {h:.0f} r {rad:.0f}; stage {sl:.0f}..{sr:.0f}: "
              f"left {x - sl:+.1f}, right {x + w - sr:+.1f}", flush=True)
        if report:
            continue
        ui.check(abs(x - sl) <= 1, f"{what}: {n} stands on the stage's left edge within 1 px: {x:.1f} vs {sl:.1f}")
        ui.check(abs(x + w - sr) <= 1, f"{what}: {n} reaches the stage's right edge within 1 px: {x + w:.1f} vs {sr:.1f}")
        ui.check(h >= 40 - 0.5 and abs(rad - 20) <= 0.5, f"{what}: {n} is one line (40 px, radius 20): {h:.0f}, r {rad:.0f}")
        for o in ("talk", "programPane"):
            ob = _shown(ui, o)
            if ob is None:
                continue
            ox, oy, ow, oh = _box(ob)
            hit = ox < x + w - 0.5 and x < ox + ow - 0.5 and oy < y + h - 0.5 and y < oy + oh - 0.5
            ui.check(not hit, f"{what}: {n} does not overlap {o}")
    return out
