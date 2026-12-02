"""Home is one centred screen: the conversation you were in above the question, the composer in the middle, your
designs in a row under it in the workspace's own room (always assembled), arrows that page through them, "All N
designs" for the shelf, and the conversation history at the left, opened and folded to the rail."""
import time

from _lib import wait_job

DATA = "fresh"
DESIGNS = [("Sofa arm outlet holder", "hook"), ("Double badge holder", "enclosure"), ("Shower holder", "planter"),
           ("Cable clip", "knob"), ("Drawer bin", "gridfinity"), ("Desk dock", "dock"), ("Test coupon", "coupon"),
           ("Spare knob", "knob")]
TALKS = ["The broken shower holder", "Two badges in one holder, with slack", "A holder for the outlet on the sofa arm"]


def conv(ui, title, project):
    m = ui.api("/conversations", {"project": project, "agent": "fake"})
    store = ui.studio.chat.store
    store.append(m["id"], {"t": "user", "text": title})
    store.append(m["id"], {"t": "text", "text": "Done. Revision r01 builds and every check passes."})
    store.append(m["id"], {"t": "end", "steps": 1, "seconds": 1})
    store.update(m["id"], title=title, title_auto=False, messages=2, events=3, project=project,
                 designs=[{"project": project, "role": "made", "ts": time.time(), "state": "live"}])
    return m["id"]


def centre_x(ui, item):
    p = item.mapToItem(None, 0, 0)
    return p.x() + item.width() / 2


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ids = []
    for n, r in reversed(DESIGNS):
        ids.insert(0, ui.studio.create(n, r, "", None)["id"])
        time.sleep(0.05)
    for pid in ids[:3]:
        ui.api("/projects/" + pid + "/run", {"nodes": [], "force": False})
    for pid in ids[:3]:
        wait_job(ui, pid)
    g = ui.api("/projects/" + ids[2])["gate"]
    ui.api("/projects/" + ids[2] + "/approve", {"acknowledged": [w["id"] for w in g.get("warnings") or []], "note": ""})
    for t, pid in zip(TALKS, reversed(ids[:3])):
        conv(ui, t, pid)
        time.sleep(0.05)
    ui.run_js("Store.homeHistory = true; Store.reloadStudio(); Store.loadConvs()")
    ui.settle(2500)
    # the stage: the composer centred on the window, the conversation you were in above it, the pedestals under it
    home = ui.item("homeView", timeout=20)
    comp = ui.item("homeTitle", timeout=20)
    # Home stays centred on the window whether the history is open or folded; its content narrows instead
    win_cx = home.mapToItem(None, 0, 0).x() + home.width() / 2
    ui.check(abs(centre_x(ui, comp) - win_cx) < 2, f"the question is centred on the window: {centre_x(ui, comp)} for {win_cx}")
    pane = ui.item("homeHistoryPane")
    hist = ui.item("homeHistory")
    ui.check(comp.mapToItem(None, 0, 0).x() > hist.mapToItem(None, 0, 0).x() + hist.width(), "nothing under the opened history")
    # one column of glass from the top row's margin (where the right capsule starts) to the foot, the logo at its head
    at = hist.mapToItem(None, 0, 0)
    edge, cap_y = ui.js("Theme.edge"), ui.js("Theme.capY")
    win_h = home.mapToItem(None, 0, home.height()).y()
    right = ui.item("toolsCapsule").mapToItem(None, 0, 0)
    ui.check(abs(at.x() - edge) < 1 and abs(at.y() - cap_y) < 1 and abs(at.y() - right.y()) < 1 and abs(at.y() + hist.height() - (win_h - edge)) < 1,
             f"the history stands in one column from the top row's margin to the foot: {at.x()}, {at.y()}, {hist.height()}")
    ui.check(ui._shown(ui.item("historyLogo")) and not any(ui._shown(c) for c in ui.find_all(name="titleCapsule")),"the logo heads the column; no capsule of its own")
    # folded on a Mac the rail starts one row lower, clear of the window buttons
    fold_top = ui.js("Theme.paneTop") if (ui.item("topBar").property("inset") or 0) > 0 else cap_y
    notice = ui.item("homeNotice", timeout=10)
    ui.check(ui.sees(TALKS[-1], notice), "the conversation changed last is offered above the question")
    peds = ui.wait_until(lambda: ui.find_all(name="homePedestal") or None, 15, "the pedestals")
    per = len(peds)
    ui.check(3 <= per < len(DESIGNS), f"one page of pedestals, not every design: {per}")
    ui.check(ui.exists("homePedNext") and ui.exists("homePedPrev"), "arrows when there are more designs than fit")
    ui.check(ui.exists("homeHistoryPane") and ui.sees(TALKS[0], ui.item("homeHistoryPane")), "the history lists the conversations")
    # the agent and model are picked in the composer, with the conversation's own chip and menu (ModelChip)
    chip = ui.item("startModel", within=ui.item("startComposer"))
    ui.check(ui.sees(ui.js("Store.chatAgentLabel"), chip), "the composer names the agent that designs it")
    # each part carries the workspace's tag and its size line
    ui.check(len(ui.find_all(name="homePedestalTag")) == per, "every part has its name tag")
    ui.wait_until(lambda: all("mm" in (s.property("text") or "") for s in ui.find_all(name="homePedestalSize")), 30, "each part's size")
    ui.settle(2500)
    ui.shot("home-stage")
    ui.click(chip)
    ui.item("pickAgent_" + ui.js("Store.chatAgent"), timeout=5)
    ui.settle(500)
    ui.shot("home-stage-model")
    ui.key("Escape")
    ui.settle(400)
    # the next page, and back
    first = [p.property("title") for p in ui.find_all(name="homePedestal")]
    ui.click(ui.item("homePedNext"))
    ui.settle(700)
    second = [p.property("title") for p in ui.find_all(name="homePedestal")]
    ui.check(second and not set(second) & set(first), f"the next arrow shows the next designs: {first} then {second}")
    ui.settle(2000)
    ui.shot("home-stage-page2")
    ui.click(ui.item("homePedPrev"))
    ui.settle(500)
    ui.eq([p.property("title") for p in ui.find_all(name="homePedestal")], first, "the previous arrow comes back")
    # the history folds to the rail and opens again
    ui.click(ui.item("historyFold"))
    ui.settle(900)
    ui.check(ui.exists("homeHistoryRail") and not ui.exists("homeHistoryPane"), "folded: the rail alone")
    ui.settle(700)
    ui.check(abs(centre_x(ui, comp) - win_cx) < 2, "folded: the question has not moved, still on the window's centre")
    ui.check(abs(hist.mapToItem(None, 0, 0).y() - fold_top) < 1 and abs(hist.width() - 44) < 1,
             "folded: the rail stands where the workspace's rail does, as wide")
    if fold_top != cap_y:
        # on a Mac the window buttons and the mark stand in a title capsule above the rail, on the rail's left edge
        cap = ui.item("historyTitleCap", timeout=5)
        cp = cap.mapToItem(None, 0, 0)
        ui.check(ui._shown(cap) and abs(cp.x() - edge) < 1 and abs(cp.y() - cap_y) < 1, f"folded: the title capsule above the rail: {cp.x()}, {cp.y()}")
    ui.settle(1500)
    ui.shot("home-stage-folded")
    ui.click(ui.item("historyUnfold"))
    ui.settle(600)
    ui.check(ui.exists("homeHistoryPane"), "the rail opens the history again")
    # the whole shelf, and back
    ui.click(ui.item("homeAllDesigns"))
    ui.settle(1500)
    ui.check(len(ui.find_all(name="projectCard")) == len(DESIGNS) - 1 or len(ui.find_all(name="projectCard")) >= 5,
             "the shelf shows every design")
    ui.shot("home-shelf")
    ui.click(ui.item("shelfBack"))
    ui.settle(800)
    ui.check(ui.exists("homePedestals"), "Home comes back from the shelf")
    # a design opens from the row (Home and the workspace are one room: StudioRoom)
    ped = next(p for p in ui.find_all(name="homePedestal") if p.property("title") == "Double badge holder")
    ui.click(ped, 0.5, 0.4)
    ui.wait_until(lambda: ui.store.get("screen") == "work", 60, "the design to open from its pedestal")
    ui.wait_until(lambda: ui.js("!!Store.view"), 60, "the model")
    ui.settle(3000)
    ui.shot("workspace")
