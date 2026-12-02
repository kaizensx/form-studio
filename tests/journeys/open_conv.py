"""Conversations lead to their designs. Opening a conversation from Home lands on its design within a second; one that
made three shows ‹ 3/3 › beside its title: the arrows step through the designs, the count opens them side by side,
and the one chosen becomes the conversation's front design; one that made none says "No design yet" and never
shows the Home question; one whose design is in the trash says so. An agent working on another design never takes the
view away once the person is working: it is named, with Show. Talk's attach dialog takes every file type Form Studio
reads, and a file link pasted into Talk is fetched into an attachment chip.

The conversations' design lists are written straight into the record (`designs`, as the engine keeps them), so this
journey does not depend on which agent made them."""
import http.server
import os
import threading
import time
from pathlib import Path

from _lib import make, toasts_gone

DATA = "fresh"
S = {}


def conv(ui, title, designs, project):
    m = ui.api("/conversations", {"project": project, "agent": "fake"})
    store = ui.studio.chat.store
    store.append(m["id"], {"t": "user", "text": title})
    store.append(m["id"], {"t": "end", "steps": 1, "seconds": 1})
    store.update(m["id"], title=title, title_auto=False, messages=1, events=2, project=project,
                 designs=[{"project": p, "role": "made", "ts": time.time(), "state": "live"} for p in designs])
    return m["id"]


def open_from_home(ui, cid):
    ui.run_js("Store.home()")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 10, "Home")
    ui.run_js("Store.homeHistory = true; Store.loadConvs()")      # (the history starts folded: opened, as a person would)
    card = ui.wait_until(lambda: next((c for c in ui.find_all(name="historyRow") if c.property("convId") == cid), None),
                         15, "the conversation's card on Home")
    ui.settle(300)
    # the hand first: in a low window the card is below Home's fold and the harness scrolls to it, which is not the
    # app's time to land
    p = ui.hover(card)
    ui.settle(200)
    # the press itself, where the hand rests: ui.click() would aim again first (scroll, then wait for the card to stand
    # still over three looks, some 0.4 to 1.2 s on a slow runner), and that is the harness's time, not the app's
    t0 = time.time()
    ui.T.mouseClick(ui.win, ui._btn("left"), ui._mods(), p)
    ui.log.append("click historyRow (the conversation's card)")
    return t0


def journey_conversation_with_three_designs(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    S["a"] = make(ui, "coupon", "Wallet base", open=False)
    S["b"] = make(ui, "coupon", "Wallet slider", open=False)
    S["c"] = make(ui, "coupon", "Wallet cascade", open=False)
    S["three"] = conv(ui, "Make this wallet editable", [S["a"], S["b"], S["c"]], S["c"])
    S["none"] = conv(ui, "Ideas for a lamp", [], None)
    ui.run_js("Store.homeHistory = true; Store.reloadStudio(); Store.loadConvs()")
    ui.settle(600)
    ui.wait_until(lambda: len(ui.find_all(name="historyRow")) >= 2, 10, "the conversations in Home's history")
    ui.shot("open-conv-home")
    t0 = open_from_home(ui, S["three"])
    ui.wait_until(lambda: ui.store.get("screen") == "work" and ui.store.get("pid") == S["c"], 5, "the conversation's design")
    took = time.time() - t0
    ui.check(took < 1.5 * ui.slow, f"landed on the design in {took:.2f} s (machine speed {ui.slow:.2f})")
    # ‹ 3/3 › beside the conversation's title: the design in front is the third of three
    sw = ui.item("designSwitchHead")
    count = lambda: ui.item("designCountText", within=sw).property("text")      # noqa: E731
    ui.wait_until(lambda: count() == "3/3", 5, "the switcher to say 3/3")
    ui.eq([d["name"] for d in ui.js("Store.convChoices")], ["Wallet base", "Wallet slider", "Wallet cascade"], "in the order they were made")
    ui.eq(ui.js("Store.activeDesign"), S["c"], "the one in front")
    ui.settle(800)
    ui.shot("open-conv-switch")
    # a reply's footer in the narrow column starts with what it says (its steps), never a bare "…"
    for meta in ui.find_all(name="replyMeta"):
        t = str(meta.property("text") or "")
        ui.check(t and not t.startswith("…") and not meta.property("truncated"), f"the reply's footer reads from its start: {t!r}")
    # › steps through them and round the end
    for pid, name, say in ((S["a"], "Wallet base", "1/3"), (S["b"], "Wallet slider", "2/3"), (S["c"], "Wallet cascade", "3/3")):
        ui.click(ui.item("designNext", within=sw))
        ui.wait_until(lambda: ui.store.get("pid") == pid and ui.js("!!Store.data && Store.data.project.id === %r" % pid), 10, f"{name} to open")
        ui.wait_until(lambda: count() == say, 3, f"the switcher to say {say}")
        ui.eq(ui.store.get("convId"), S["three"], "the conversation stays open")
    # the count opens the designs side by side, each with its picture; one click puts a design in front
    ui.click(ui.item("designCount", within=sw))
    tiles = ui.wait_until(lambda: (lambda x: x if len(x) == 3 else None)(ui.find_all(name="designPick")), 5, "three designs in the picker")
    ui.eq([t.property("title") for t in tiles], ["Wallet base", "Wallet slider", "Wallet cascade"], "in the order they were made")
    ui.settle(1200)
    ui.shot("open-conv-picker")
    ui.click(tiles[0])
    ui.wait_until(lambda: ui.store.get("pid") == S["a"] and ui.js("!!Store.data && Store.data.project.id === %r" % S["a"]), 10, "Wallet base to open")
    ui.wait_until(lambda: not ui.find_all(name="designPick"), 4, "the picker to close")
    ui.wait_until(lambda: ui.api("/conversations/" + S["three"])["project"] == S["a"], 5, "Wallet base to be the conversation's front design")
    ui.eq(count(), "1/3", "the switcher follows")
    # ‹ from the first goes round to the last
    ui.click(ui.item("designPrev", within=sw))
    ui.wait_until(lambda: ui.store.get("pid") == S["c"] and ui.js("!!Store.data && Store.data.project.id === %r" % S["c"]), 10, "Wallet cascade to open")
    ui.eq(ui.store.get("convId"), S["three"], "the conversation stays open")


def journey_follow_never_hijacks(ui):
    toasts_gone(ui)
    ui.run_js("Store.select(Store.data.recipe.features[0].id)")        # the person is working on this design
    ui.check(ui.js("Store.steered") is True, "working on the open design")
    here = ui.store.get("pid")
    ui.run_js("Store.follow({ kind: 'commit', project: %r, by: 'Codex', text: 'r02', ts: Date.now() / 1000 })" % S["a"])
    ui.wait_until(lambda: ui.exists("agentElsewhere"), 5, "the agent named, not followed")
    ui.settle(1500)
    ui.eq(ui.store.get("pid"), here, "the view stayed on the design being worked on")
    ui.check(ui.sees("Codex is working on Wallet base", "agentElsewhere"), "says which design")
    ui.shot("open-conv-agent-elsewhere")
    ui.click("agentElsewhereShow")
    ui.wait_until(lambda: ui.store.get("pid") == S["a"], 10, "Show opens it")


def journey_conversation_with_no_design(ui):
    toasts_gone(ui)
    open_from_home(ui, S["none"])
    ui.wait_until(lambda: ui.store.get("screen") == "designing", 5, "the conversation's own state")
    ui.wait_until(lambda: ui.sees("No design yet", "designingCaption"), 5, "No design yet")
    ui.check(not ui.exists("homeTitle"), "never the Home question")
    ui.item("designingContinue")
    ui.settle(600)
    ui.shot("open-conv-no-design")
    # its design moved to the trash: said, not hidden
    ui.api("/projects/" + S["b"] + "/delete", {})
    S["trashed"] = conv(ui, "A slider on its own", [S["b"]], S["b"])
    ui.run_js("Store.homeHistory = true; Store.reloadStudio(); Store.loadConvs()")
    ui.settle(500)
    open_from_home(ui, S["trashed"])
    ui.wait_until(lambda: ui.store.get("screen") == "designing", 5, "no live design")
    ui.wait_until(lambda: ui.sees("is in the trash"), 5, "the trashed design named")


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def journey_talk_takes_every_file_and_links(ui):
    filters = " ".join(ui.item("talk").property("attachFilters"))
    for ext in ("*.3mf", "*.obj", "*.step", "*.stl", "*.pdf", "*.png"):
        ui.check(ext in filters, f"the attach dialog lists {ext}: {filters}")
    # a file link pasted into Talk is fetched and becomes an attachment chip (a loopback server stands in for the web)
    root = Path(os.environ["FORM_UITEST_TMP"]) / "web"
    root.mkdir(exist_ok=True)
    (root / "bracket.stl").write_text("solid b\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 1 0 0\nvertex 0 1 0\n"
                                      "endloop\nendfacet\nendsolid b\n", encoding="utf-8")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), lambda *a, **k: _Quiet(*a, directory=str(root), **k))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        ui.run_js("Store.newChat()")
        ui.settle(300)
        url = "http://127.0.0.1:%d/bracket.stl" % srv.server_address[1]
        ui.run_js("Bridge.copy(%r)" % url)
        ui.click("composer")
        ui.key("Ctrl+V")
        chip = ui.wait_until(lambda: ui.find(name="attachChip"), 20, "the fetched file as an attachment chip")
        ui.check(ui.sees("bracket.stl", chip), "the chip names the file")
        ui.eq(ui.js("Store.chatAttach.length"), 1, "attached, not typed")
        ui.shot("open-conv-pasted-link")
    finally:
        srv.shutdown()
    ui.no_warnings()
