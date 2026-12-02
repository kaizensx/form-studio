"""A long conversation scrolls like paper. 40 turns (100 messages: prose, lists, code, photos attached, renders the
agent looked at, revision cards) are written straight into a saved conversation, opened, and read from the first
message to the last the way a hand does it: a trackpad's stream of small pixel steps, then a mouse wheel's notches.

While it scrolls, a probe inside the window notes, at every move of the feed, which message is under the middle of
the view, where it stands on screen and how tall it is. The journey fails when

- a message moves on screen by anything other than what the hand asked for (the feed jumped: it was thrown to its
  end, or what stood above it changed its height),
- a message's height changes after it was first seen (a card that grows when its details arrive pushes the text
  under the reader's eyes),
- the feed, once the reader has left its end, is taken back there.

It prints the frame times of each pass (SCROLL lines: the gaps between the frames the window swapped), so a change
to the feed can be compared with the run before it. They are this machine's, measured, never a claim about another.
FORM_SCROLL_REPORT=1 prints what would fail and goes on, to measure a build that does not pass."""
import os
import struct
import time
import zlib
from pathlib import Path

from _lib import make

DATA = "fresh"
TURNS = 40

PROBE = """
import QtQuick
QtObject {
    id: p
    objectName: "scrollProbe"
    property var feed: null
    property var rows: []
    property bool on: false
    property bool flush: false
    property string out: ""
    property Connections c: Connections { target: p.feed; enabled: p.on; function onContentYChanged() { p.sample() } }
    function sample() {
        var f = p.feed, it = f.itemAt(40, f.contentY + f.height * 0.5)
        if (!it || it.k === undefined) return
        // every message that shows, with its height: one that changes while it is looked at moves what is read
        var ch = f.contentItem.children, seen = []
        for (var i = 0; i < ch.length; i++) {
            var c = ch[i]
            if (c.k !== undefined && c.visible && c.y < f.contentY + f.height && c.y + c.height > f.contentY) seen.push(String(c.k), c.height)
        }
        p.rows.push([f.contentY, f.contentHeight + (f.topMargin || 0) - (f.originY || 0), String(it.k), it.y - f.contentY, it.height, f.atYEnd ? 1 : 0, f.stick ? 1 : 0,
                     f.visibleArea.yPosition, seen])
    }
    onFlushChanged: { out = JSON.stringify(rows); rows = [] }
}
"""

WORDS = ("the bracket carries its load through the two ribs so wall thickness matters less than the fillet at the root "
         "a slot keeps the screw adjustable and the boss stands clear of the face by half a millimetre").split()


def png(w=320, h=240, seed=0):
    """A real picture: a soft gradient with a darker plate in the middle, so a thumbnail has something to show."""
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    rows = []
    for y in range(h):
        row = bytearray(b"\x00")
        for x in range(w):
            inside = w * 0.25 < x < w * 0.75 and h * 0.3 < y < h * 0.7
            g = 60 + (x * 90) // w + (y * 60) // h
            row += bytes(((g // 2 + seed * 17) % 256, g, min(255, g + 40))) if not inside else bytes((216, 211, 200))
        rows.append(bytes(row))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b"")


def prose(i, n):
    return " ".join(WORDS[(i * 7 + k * 3) % len(WORDS)] for k in range(n)).capitalize() + "."


def reply(i):
    """Markdown the way an agent writes it: a paragraph, then by turn a list, a code block, a table of numbers."""
    out = [prose(i, 18 + (i * 5) % 30)]
    if i % 2 == 0:
        out.append("\n".join(f"- **{WORDS[(i + k) % len(WORDS)].capitalize()}**: {prose(i + k, 7 + k)}" for k in range(3 + i % 3)))
    if i % 3 == 0:
        body = "\n".join(f"    rib_{k} = Box(L - {k} * pitch, rib_t, H).move(Location((0, {k} * pitch, 0)))" for k in range(4 + i % 9))
        out.append("```python\nwith BuildPart() as bracket:\n" + body + "\n    fillet(bracket.edges().filter_by(Axis.Z), radius=root_r)\n```")
    if i % 4 == 1:
        out.append(prose(i + 3, 40) + " See r02 for the change.")
    if i % 5 == 2:
        out.append("1. " + prose(i, 9) + "\n2. " + prose(i + 1, 12) + "\n3. " + prose(i + 2, 6))
    return "\n\n".join(out)


def seed(ui, pid):
    st = ui.studio
    store = st.chat.store
    cid = ui.api("/conversations", {"project": pid, "agent": "fake"})["id"]
    renders = Path(st.root) / pid / "artifacts" / "renders"
    renders.mkdir(parents=True, exist_ok=True)
    for k in range(6):
        (renders / f"look-{k}.png").write_bytes(png(seed=k))
    photos = [store.attach(cid, data=png(480, 360, seed=9 + k), name=f"bench-photo-{k + 1}.png") for k in range(3)]
    ts, n, tid = 1_700_000_000.0, 0, 0

    def add(ev):
        nonlocal ts, n
        ts += 3
        store.append(cid, dict(ev, ts=ts))
        n += 1

    for i in range(TURNS):
        att = [photos[i % 3]] if i % 4 == 0 else (photos[:2] if i % 9 == 5 else [])
        add({"t": "user", "text": prose(i, 6 + (i * 3) % 22), "attachments": att})
        add({"t": "start", "model": "test-model", "agent": "fake", "label": "Test agent"})
        calls = [("get_project", "project=" + pid, None)]
        if i % 2 == 0:
            calls += [("update_design", "project=" + pid, None), ("render", "project=%s view=iso" % pid, f"look-{i % 6}.png")]
        if i % 3 == 1:
            calls += [("render", "project=%s view=front" % pid, f"look-{(i + 1) % 6}.png"), ("measure", "a=1 b=2", None)]
        if i % 7 == 3:
            calls += [("commit_change", "project=" + pid, None), ("render", "project=%s view=top" % pid, f"look-{(i + 2) % 6}.png")]
        for name, inp, img in calls:
            tid += 1
            add({"t": "tool", "id": f"call_{tid:04d}", "name": name, "input": inp})
            res = {"t": "result", "id": f"call_{tid:04d}", "ok": not (name == "measure" and i % 6 == 1), "name": name, "text": "{}"}
            if res["ok"] is False:
                res["text"] = "The two picks are on the same face: pick two faces, edges or points."
            if img:
                res["img"] = {"project": pid, "file": img}
            add(res)
        add({"t": "text", "text": reply(i)})
        if i % 2 == 1:
            add({"t": "text", "text": reply(i + 11)})
        end = {"t": "end", "steps": len(calls), "seconds": 12 + i, "cost_usd": 0.02 * (i + 1), "model": "test-model", "agent": "fake"}
        if i % 5 == 0:
            end["change"] = {"project": pid, "from": 1, "to": 2}
        add(end)
    store.update(cid, title="A bracket, forty turns", title_auto=False, messages=TURNS, events=n, project=pid,
                 designs=[{"project": pid, "role": "made", "ts": time.time(), "state": "live"}])
    return cid


REPORT = os.environ.get("FORM_SCROLL_REPORT") == "1"      # measure a build without stopping at the first failure


def chk(ui, ok, msg):
    if REPORT and not ok:
        print("SCROLL would fail: " + msg, flush=True)
        return
    ui.check(ok, msg)


def feed_of(ui):
    return ui.item("talkFeed")


def at(feed):
    """Where the view is in the conversation: 0 at the first message, 1 at the newest."""
    top = feed.property("originY") - feed.property("topMargin")
    room = feed.property("contentHeight") + feed.property("topMargin") + feed.property("bottomMargin") - feed.height()
    return (feed.property("contentY") - top) / max(1.0, room)


def probe(ui, feed):
    ui.run_js("Qt.createQmlObject(%r, this, 'scrollProbe')" % PROBE)
    from PySide6.QtCore import QObject
    p = ui.win.findChild(QObject, "scrollProbe")
    ui.check(p is not None, "the scroll probe was made")
    p.setProperty("feed", feed)
    return p


def rows_of(ui, p):
    import json
    p.setProperty("flush", not p.property("flush"))
    ui._pump(0)
    return json.loads(p.property("out") or "[]")


def pixel_wheel(ui, feed, dy, phase="update"):
    """One step of a trackpad's scroll: a wheel event that carries pixels, as the system sends them (a gesture begins,
    moves and ends)."""
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    p = ui._pt(feed, 0.5, 0.5)
    ph = {"begin": Qt.ScrollPhase.ScrollBegin, "update": Qt.ScrollPhase.ScrollUpdate, "end": Qt.ScrollPhase.ScrollEnd}[phase]
    ev = QWheelEvent(QPointF(p), QPointF(ui.win.mapToGlobal(p)), QPoint(0, dy), QPoint(0, dy * 4), Qt.MouseButton.NoButton,
                     Qt.KeyboardModifier.NoModifier, ph, False, Qt.MouseEventSource.MouseEventSynthesizedBySystem)
    ui.app.sendEvent(ui.win, ev)


def stroke(ui, feed, dy, stop, limit=12000, each=None):
    """A hand on the trackpad until stop() holds: strokes of 40 steps, lifted and put down again, 4 ms a step."""
    n = 0
    while n < limit and not stop():
        pixel_wheel(ui, feed, 0, "begin")
        for _ in range(40):
            if stop():
                break
            pixel_wheel(ui, feed, dy)
            ui._pump(4)
            n += 1
            if each:
                each()
        pixel_wheel(ui, feed, 0, "end")
        ui._pump(4)
    return n


def swaps(ui):
    """Collect the times the window swaps a frame, until the returned function is called: it gives the gaps in ms."""
    got = []

    def tick():
        got.append(time.perf_counter())
    ui.win.frameSwapped.connect(tick)

    def done():
        ui.win.frameSwapped.disconnect(tick)
        return [(b - a) * 1000 for a, b in zip(got, got[1:])]
    return done


def say(name, gaps):
    if not gaps:
        print(f"SCROLL {name}: no frames", flush=True)
        return
    g = sorted(gaps)
    pick = lambda q: g[min(len(g) - 1, int(q * len(g)))]          # noqa: E731
    print(f"SCROLL {name}: {len(g)} frames, median {pick(0.5):.1f} ms, p95 {pick(0.95):.1f} ms, p99 {pick(0.99):.1f} ms, "
          f"max {g[-1]:.1f} ms, over 34 ms: {sum(x > 34 for x in g)}, over 50 ms: {sum(x > 50 for x in g)}", flush=True)


def judge(ui, name, rows, step, down=True):
    """rows: [contentY, contentHeight, key, screenY, height, atEnd, stick, barPosition, [key, height, ...]] at every
    move of the feed."""
    chk(ui, len(rows) > 50, f"{name}: the feed moved ({len(rows)} samples)")
    heights, jumps, grew, bar = {}, [], {}, []
    for a, b in zip(rows, rows[1:]):
        # the scroll bar goes the way the hand goes (a thumb that jumps back is the content's height being guessed again)
        db = b[7] - a[7]
        if (db < -0.01) if down else (db > 0.01):
            bar.append((round(a[7], 4), round(b[7], 4)))
        if a[2] != b[2]:
            continue
        d = b[3] - a[3]                      # how far the message under the middle of the view moved on screen
        ok = (-step - 1.5 <= d <= 0.75) if down else (-0.75 <= d <= step + 1.5)
        if not ok:
            jumps.append((b[2], round(d, 1), round(b[0])))
    for r in rows:
        for k, h in zip(r[8][0::2], r[8][1::2]):
            was = heights.setdefault(k, h)
            if abs(was - h) > 0.5 and k not in grew:
                grew[k] = (round(was, 1), round(h, 1))
    swing = max(r[1] for r in rows) - min(r[1] for r in rows)
    print(f"SCROLL {name}: {len(rows)} moves, {len(heights)} messages seen, {len(jumps)} jumps, {len(grew)} heights changed in view, "
          f"scroll bar went back {len(bar)} times, the content's height varied by {swing:.0f} px", flush=True)
    chk(ui, not jumps, f"{name}: messages jumped on screen (key, px, contentY): {jumps[:8]}")
    chk(ui, not grew, f"{name}: messages changed height while they were in view (key: before, after): {dict(list(grew.items())[:8])}")
    chk(ui, not bar, f"{name}: the scroll bar went against the hand {len(bar)} times: {bar[:6]}")
    return len(heights)


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    pid = make(ui, "coupon", "Scroll bracket", open=False)
    ui.api("/projects/" + pid + "/commit", {"values": {"wall": 5.0}, "note": "thicker wall", "origin": "agent:test"})
    cid = seed(ui, pid)
    ui.run_js("Store.reloadStudio(); Store.loadConvs()")
    ui.settle(400)
    ui.run_js("Store.talkOpen = true; Store.openConv(%r)" % cid)
    ui.wait_until(lambda: ui.store.get("convId") == cid and ui.store.get("screen") == "work", 60, "the conversation and its design")
    feed = feed_of(ui)
    blocks = ui.wait_until(lambda: (feed.property("count") or 0) >= TURNS * 4 and feed.property("count"), 20, "the feed's blocks")
    ui.idle(120)
    ui.settle(1200)
    print(f"SCROLL feed: {blocks} blocks, view {feed.height():.0f} px, content {feed.property('contentHeight'):.0f} px", flush=True)
    chk(ui, feed.property("atYEnd") is True, "a saved conversation opens at its end")
    ui.shot("scroll-end")

    p = probe(ui, feed)

    # ── to the first message: a hand on a trackpad, upward ──
    p.setProperty("on", True)
    done = swaps(ui)
    stroke(ui, feed, 60, lambda: feed.property("atYBeginning"))
    say("trackpad up, 60 px steps", done())
    up = rows_of(ui, p)
    chk(ui, feed.property("atYBeginning") is True, "the feed reaches the first message")
    judge(ui, "trackpad up", up, 60, down=False)
    ui.settle(500)
    ui.shot("scroll-top")

    # ── down again, slowly enough to read: 24 px steps ──
    done = swaps(ui)
    mid = [False]

    def halfway():
        if not mid[0] and at(feed) > 0.45:
            mid[0] = True
            chk(ui, feed.property("stick") is False, "the feed does not follow the end while the reader is in the middle")
            ui.shot("scroll-middle")
    stroke(ui, feed, -24, lambda: feed.property("atYEnd"), each=halfway)
    say("trackpad down, 24 px steps", done())
    down = rows_of(ui, p)
    seen = judge(ui, "trackpad down", down, 24)
    chk(ui, seen >= TURNS * 3, f"the pass went through the conversation ({seen} messages under the middle of the view)")
    chk(ui, feed.property("atYEnd") is True, "the feed reaches the newest message")
    # never thrown ahead: the end is reached once, at the end
    early = [r for r in down[:-40] if r[5]]
    chk(ui, not early, f"the feed said it was at its end {len(early)} times before it was")

    # ── a fast flick up and down: 160 px steps ──
    for name, dy in (("flick up, 160 px steps", 160), ("flick down, 160 px steps", -160)):
        done = swaps(ui)
        stroke(ui, feed, dy, lambda: feed.property("atYBeginning" if dy > 0 else "atYEnd"))
        say(name, done())
        judge(ui, name, rows_of(ui, p), 160, down=dy < 0)
        ui.settle(300)

    # ── a mouse wheel: notches that glide ──
    p.setProperty("on", False)
    done = swaps(ui)
    for _ in range(1500):                      # (four notches at a time: a wheel spun, not clicked)
        if feed.property("atYBeginning"):
            break
        ui.wheel(feed, 480)
    ui.settle(600)
    chk(ui, feed.property("atYBeginning") is True, "the wheel reaches the first message")
    for _ in range(1500):
        if feed.property("atYEnd"):
            break
        ui.wheel(feed, -480)
    say("mouse wheel, up and down", done())
    ui.settle(600)
    chk(ui, feed.property("atYEnd") is True, "the wheel reaches the newest message")
    ui.shot("scroll-end-again")
