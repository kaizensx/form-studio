"""The conversation beside the part, as a person inspects a design while writing to the agent (owner feedback 12-05:
"clicking into the viewer made the chat vanish… can't have chat and preview open at the same time… scrolling the
chat up zooms the model", and "cannot select or click text in the chat").

- In a window wide enough for both, the conversation is a column beside the part by default, also before anything
  was said, and the part is framed right of it.
- A click into the 3D view, a drag on the part and Esc leave it where it is.
- A wheel over the conversation (its feed, its header, its prompt) never moves the camera; over the part it does.
- One switch at the left of the top row hides and shows it; with it hidden nothing of it stands under the part.
- The column's edge drags wider and the width is kept.
- The words of a reply and of a message can be selected with the mouse; a link in them is a link."""
import json

from _lib import make

DATA = "fresh"
LONG = ("The walls are now 2.4 mm everywhere, the lid carries seven vent slots over the board and the screw bosses "
        "were moved 1.5 mm inwards so the M3 inserts clear the outer fillet. ")
TALK_ITEM = r"""(function(){var t=null;(function f(x){if(t||!x)return;if(x.objectName==='talk'){t=x;return}
var k=x.children||[];for(var i=0;i<k.length;i++)f(k[i])})(win.contentItem);return t})()"""
TALK = [{"t": "user", "text": "make the walls a little thicker, see https://example.com/spec for the board", "local": True},
        {"t": "text", "text": "Done as revision 2. " + LONG * 3, "local": True},
        {"t": "user", "text": "and the vents?", "local": True},
        {"t": "text", "text": "\n\n".join([LONG] * 8), "local": True}]


def _dist(ui):
    return float(ui.js("Store.viewer.dist"))


def _stage_point(ui):
    v = ui.item("viewport")
    left, right = float(v.property("insetLeft")), float(v.property("insetRight"))
    return ((left + (v.width() - right)) / 2 / v.width(), 0.55)


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ui.check(ui.win.width() >= 1200, "this journey runs in a window wide enough for both (%d px)" % ui.win.width())
    pid = make(ui, "enclosure", "Sensor case")
    ui.wait_until(lambda: ui.store.get("pid") == pid, 30, "the design open")

    # ── side by side by default, also with nothing said yet ──
    ui.run_js("Store.talkOpen = true; Store.chatItems = []"); ui.settle(900)
    ui.wait_until(lambda: (ui.js("Store.talkCol") or 0) > 0, 5, "the empty conversation as a column beside the part")
    ui.check(ui.js("!%s.bar" % TALK_ITEM) is True,
             "the conversation is the column, never the bar under the part")
    ui.run_js("Store.chatItems = %s" % json.dumps(TALK)); ui.settle(1200)
    col = ui.js("Store.talkCol")
    ui.check(col > 0, "the conversation is a column (%s)" % col)
    vp = ui.item("viewport")
    ui.check(float(vp.property("insetLeft")) >= col - 8, "the part is framed right of the column (inset %s, column %s)" % (vp.property("insetLeft"), col))
    ui.shot("chat-beside-open")

    # ── a click into the view, a drag on the part and Esc leave it ──
    fx, fy = _stage_point(ui)
    ui.click("viewport", fx, fy); ui.settle(700)
    ui.check(ui.js("Store.talkCol") > 0 and ui.js("Store.talkOpen") is True, "a click into the 3D view leaves the conversation beside it")
    ui.drag("viewport", (60, 20), fx, fy); ui.settle(600)
    ui.check(ui.js("Store.talkCol") > 0, "orbiting the part leaves the conversation beside it")
    ui.key("Escape"); ui.settle(300); ui.key("Escape"); ui.settle(600)
    ui.check(ui.js("Store.talkCol") > 0, "Esc leaves the conversation beside the part")

    # ── the wheel stays in the conversation ──
    ui.run_js("Store.viewer.setView('iso', false)"); ui.settle(600)
    d0 = _dist(ui)
    for where, f in (("feed", 0.5), ("header", 0.02), ("prompt", 0.96)):
        for dy in (240, -240, 240):
            ui.wheel("talk", dy, 0.5, f)
        ui.settle(500)
        ui.check(abs(_dist(ui) - d0) < 1e-6 * max(1.0, d0), "a wheel over the conversation's %s leaves the camera (%.3f, was %.3f)" % (where, _dist(ui), d0))
    ui.wheel("viewport", 240, fx, fy); ui.settle(600)
    ui.check(abs(_dist(ui) - d0) > 1e-3, "a wheel over the part still zooms it (%.3f, was %.3f)" % (_dist(ui), d0))

    # ── the words can be selected ──
    from PySide6.QtCore import QPointF
    ui.item("replyProse")
    y = ui.win.height() // 2           # a line of the reply in the middle of the window (the feed stands at its end)
    hit = None
    for p in ui.find_all("replyProse"):
        c = p.mapToScene(QPointF(0, 0))
        if c.y() + 10 < y < c.y() + p.height() - 10:
            hit = (int(c.x()) + 6, y)
    ui.check(hit is not None, "a reply stands in the middle of the window")
    print("SELDBG ---- drag", flush=True)
    ui.drag(hit, (180, 0), steps=12); ui.settle(300)
    print("SELDBG ---- done", flush=True)
    got = ui.js("(function(){var r=null;(function f(x){if(r||!x)return;if(x.objectName==='replyProse'&&x.selectedText){r=x.selectedText;return}var k=x.children||[];for(var i=0;i<k.length;i++)f(k[i])})(win.contentItem);return r||''})()")
    ui.check(len(got) >= 8, "dragging over a reply selects its words (%r)" % got)
    ui.shot("chat-beside-selected")
    ut = ui.item("userText")
    ui.check(ut.property("readOnly") is True and ut.property("selectByMouse") is True, "a message the person sent is selectable too")
    ui.dclick(ut, 0.15, 0.5); ui.settle(200)
    ui.check(len(ut.property("selectedText") or "") > 0, "a double click selects a word of the message")
    # the first message, scrolled back to as a person does (the feed makes only the blocks near the view, FeedView.qml:
    # where the first message stands depends on how tall the replies under it are drawn, which the fonts decide)
    def linked():
        return [x for x in ui.find_all("userText", shown=False) if "https://example.com/spec" in (x.property("plain") or "")]
    for _ in range(30):
        if linked():
            break
        ui.wheel("talkFeed", 360); ui.settle(120)
    found = linked()
    ui.check(bool(found) and 'href="https://example.com/spec"' in found[0].property("text"), "a web address in a message is a link")

    # ── one switch hides and shows it; nothing of it stays under the part ──
    ui.click("talkToggle"); ui.settle(900)
    ui.eq(ui.js("Store.talkCol"), 0, "the switch at the left of the top row puts the conversation away")
    ui.check(ui.js("Store.talkOpen") is False, "and says so: the conversation is closed")
    # closed by the person, the bar comes back under the part: there is always a place to write and to open it again
    # (owner 12-06: with no bar a closed conversation could not be found again)
    ui.wait_until(lambda: ui.js("%s.bar" % TALK_ITEM) is True and ui.exists("composer"), 5,
                  "the bar under the part, where the conversation can be written to and opened again")
    ui.shot("chat-beside-hidden")
    ui.click("talkLead"); ui.settle(900)
    ui.check(ui.js("Store.talkCol") > 0, "a click on the bar's conversation line brings it back beside the part")
    ui.click("talkToggle"); ui.settle(900)
    ui.click("talkToggle"); ui.settle(900)
    ui.check(ui.js("Store.talkCol") > 0, "the same switch brings it back beside the part")
    ui.run_js("Frame.railOpen = true"); ui.settle(700)
    ui.shot("chat-beside-rail")
    ui.click("railTalk"); ui.settle(900)
    ui.eq(ui.js("Store.talkCol"), 0, "Conversation in the rail puts it away")
    ui.click("railTalk"); ui.settle(900)
    ui.check(ui.js("Store.talkCol") > 0, "and Conversation in the rail brings it back beside the part")
    ui.run_js("Frame.railOpen = false"); ui.settle(500)

    # ── the width is the person's ──
    w0 = ui.js("Store.colWidth")
    ui.drag("talkEdge", (90, 0), 0.5, 0.5, steps=10); ui.settle(700)
    w1 = ui.js("Store.colWidth")
    ui.check(w1 >= w0 + 60, "the column's edge drags it wider (%s to %s)" % (w0, w1))
    ui.shot("chat-beside-wider")
    ui.no_warnings()
