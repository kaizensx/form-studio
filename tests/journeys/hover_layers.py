"""A row's picture beside the pointer (RowPreview.qml) stands on the window's top layer and inside the window (launch B2).

The owner: hovering a conversation showed its design's picture under the conversation menu, and sometimes cut at the
window's left edge. Here a conversation that made a real design is hovered in that menu:

- the picture is on the top layer (Overlay.overlay), drawn over the menu (it is later than the menu in the layer's
  stacking order), never under it;
- it is inside the window with 8 px to spare on every side, wherever the pointer is: beside the row, and with the
  pointer pressed against each corner of the window (the flip and the clamp of Place.js);
- every other list that shows such a picture (Home's history, the Overview's revisions, the Bench) uses the same
  component (RowPreview.qml), which places itself; tests/journeys/gaps.py hovers those.
"""
from PySide6.QtCore import QPointF

from _lib import make

DATA = "fresh"


def rect(it):
    p = it.mapToScene(QPointF(0, 0))
    return [p.x(), p.y(), p.x() + it.width(), p.y() + it.height()]


def inside(ui, it, what):
    r, W, H = rect(it), ui.win.width(), ui.win.height()
    ui.check(r[0] >= 8 - 0.5 and r[1] >= 8 - 0.5 and r[2] <= W - 8 + 0.5 and r[3] <= H - 8 + 0.5,
             f"{what}: the picture {[round(x) for x in r]} is inside the {W}x{H} window with 8 px to spare")
    print(f"ok   {what}: {[round(x) for x in r]} in {W}x{H}", flush=True)


def on_top(ui, prev, popup_item, what):
    """The picture shares the top layer with the menu and is stacked after it."""
    layer = prev.parentItem()
    ui.check(layer is not None and layer.metaObject().className().startswith("QQuickOverlay"),
             f"{what}: the picture is on the window's top layer ({layer.metaObject().className() if layer else None})")
    p = popup_item
    while p is not None and p.parentItem() is not layer:
        p = p.parentItem()
    ui.check(p is not None, f"{what}: the menu is on the same layer")
    kids = layer.childItems()
    above = prev.z() > p.z() or (prev.z() == p.z() and kids.index(prev) > kids.index(p))
    ui.check(above, f"{what}: the picture (z {prev.z()}) is stacked over the menu (z {p.z()})")
    print(f"ok   {what}: on the top layer, z {prev.z()} over the menu's {p.z()}", flush=True)


def corners(ui, prev, pane, what):
    """The pointer pressed into each corner of the window: the picture flips and is clamped, never cut."""
    W, H = ui.win.width(), ui.win.height()
    for name, (x, y) in {"top left": (2, 2), "top right": (W - 2, 2), "bottom left": (2, H - 2), "bottom right": (W - 2, H - 2),
                         "left edge": (1, H / 2)}.items():
        prev.setProperty("at", QPointF(x, y))       # where the pointer is, in the layer's (the window's) pixels
        ui.settle(150)
        inside(ui, pane, f"{what}, pointer at the {name}")


def run(ui):
    pid = make(ui, "hook", "Wall hook")
    store = ui.studio.chat.store
    cids = [store.create(project=pid, title=f"Wall hook, try {i}")["id"] for i in range(1, 4)]
    for c in cids:                                   # a conversation is listed once it has a message
        store.append(c, {"t": "user", "text": "Make the arm longer"})
    ui.run_js("Store.loadConvs()")
    ui.settle(400)
    # the conversations, from where they stand: the switcher at the head of the column beside the part (a window wide
    # enough for both), or the bar's Conversations button (the clock) under the part
    btn = ui.wait_until(lambda: ((ui.find_all(name="convSwitch") if (ui.js("Store.talkCol") or 0) > 0
                                  else ui.find_all(name="barConversations")) or [None])[0], 10, "the conversations' button")
    ui.click(btn)
    rows = ui.wait_until(lambda: len(ui.find_all(name="convRow")) >= 3 and ui.find_all(name="convRow"), 10, "the conversation list")
    ui.settle(300)
    row = rows[-1]
    prev = ui.wait_until(lambda: (ui.find_all(name="conversationPreview", shown=False) or [None])[0], 5, "the picture")
    for _ in range(6):                               # the picture follows a moving pointer after a short rest
        ui.hover(row, 0.2, 0.5)
        ui.hover(row, 0.25, 0.5)
        try:
            ui.wait_until(lambda: float(prev.property("opacity")) > 0.95, 3, "the design's picture beside the pointer")
            break
        except Exception:                            # noqa: BLE001
            ui.hover((ui.win.width() - 4, ui.win.height() - 4))
            ui.settle(300)
    ui.wait_until(lambda: any(float(i.property("progress")) >= 1 for i in ui.find_all(name="rowPreviewImage", shown=False)), 20, "its image")
    ui.settle(300)
    menu = btn
    pane = next(p for p in ui.find_all(name="rowPreviewPane", shown=False) if p.property("opacity") and float(p.property("opacity")) > 0.95)
    on_top(ui, pane, rows[0], "conversation menu")
    inside(ui, pane, "conversation menu, beside the row")
    ui.shot("hover-conversation-menu")
    # the pointer pressed against every edge and corner (the picture stays on while it is moved here)
    corners(ui, prev, pane, "conversation menu")
    ui.check(menu is not None, "the switcher")
    ui.key("Escape")
    ui.no_warnings()
