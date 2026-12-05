"""One picker, one design. Home starts with its history folded to the rail. The agent proposes concepts in two goes
(the first builds one, three seconds later two more join): the concepts sheet opens once and fills in, with a card
saying more are being built, never a second popup. Picking one makes it the conversation's design: the others stay
behind it as alternatives, not designs of their own on Home or in the project rail. Opening the design from Home lands
on the pick at its head, and the conversation's ‹ › API (Store.convChoices, Store.selectDesign) switches designs."""
DATA = "fresh"


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home" and ui.exists("startComposer"), 30, "Home")
    ui.settle(600)
    ui.eq(ui.js("Store.homeHistory"), False, "the history starts folded")      # (the first day's Home has no history)

    ui.run_js("Store.startDesign('concepts for a grip handle, late')")
    ui.wait_until(lambda: (ui.store.get("sheet") or {}).get("kind") == "concepts", 240, "the concepts sheet")
    gid = ui.js("Store.sheet.props.group")
    opened, last, counts, building = 1, "concepts", [], False
    while ui.store.get("chatBusy"):
        kind = ui.js("Store.sheet ? Store.sheet.kind + ':' + Store.sheet.props.group : ''")
        if kind.startswith("concepts") and not last.startswith("concepts"):
            opened += 1
        last = kind
        ui.eq(kind, "concepts:" + gid, "one picker for the group while the agent works")
        counts.append(len(ui.find_all(name="conceptCard")))
        if ui.exists("conceptBuilding") and not building:
            building = True
            ui.settle(400)
            ui.shot("cp-picker-building")
        ui.wait(150)
    ui.settle(1500)
    ui.eq(opened, 1, "the picker opened once")
    ui.check(building, "the picker said more concepts were being built")
    ui.check(1 in counts, f"the first concept showed alone at first (cards seen: {sorted(set(counts))})")
    cards = ui.wait_until(lambda: (lambda x: x if len(x) == 3 else None)(ui.find_all(name="conceptCard")), 20,
                          "the late concepts in the same picker")
    ui.check(not ui.exists("conceptBuilding"), "no building card once the agent is done")
    groups = ui.api("/concepts?state=all")["groups"]
    ui.eq([g["id"] for g in groups], [gid], "one concept group, not two")
    ui.settle(1500)
    ui.shot("cp-picker-full")

    # back to the conversation before a pick (owner feedback 12-05): it shows its concepts again, never "this
    # conversation has not made a design yet", and the way to them stays on the screen
    cid0 = ui.store.get("convId")
    ui.run_js("Store.closeSheet(); Store.home()")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 20, "Home")
    ui.settle(600)
    ui.run_js("Store.openConv(%r)" % cid0)
    ui.wait_until(lambda: ui.store.get("screen") == "designing", 20, "the conversation's own screen")
    ui.wait_until(lambda: (ui.store.get("sheet") or {}).get("kind") == "concepts", 20, "its concepts shown again")
    ui.eq(ui.js("Store.sheet.props.group"), gid, "the concepts of this conversation")
    ui.run_js("Store.closeSheet()"); ui.settle(800)
    ui.check(not ui.sees("has not made a design yet"), "never 'this conversation has not made a design yet'")
    ui.item("designingConcepts")
    ui.shot("cp-back-to-concepts")
    ui.click("designingConcepts")
    ui.wait_until(lambda: (ui.store.get("sheet") or {}).get("kind") == "concepts", 10, "the button opens the concepts")
    cards = ui.wait_until(lambda: (lambda x: x if len(x) == 3 else None)(ui.find_all(name="conceptCard")), 20, "the three concepts")
    ui.settle(800)

    board = ui.api("/concepts/" + gid)
    live = [m for m in board["members"] if not m.get("error")]
    pick = live[1]["project"]
    others = [m["project"] for m in live if m["project"] != pick]
    ui.click(ui.find_all(name="conceptPick", within=cards[1])[0])
    ui.wait_until(lambda: ui.store.get("screen") == "work" and ui.store.get("pid") == pick, 60, "Continue with the pick")
    cid = ui.store.get("convId")
    ui.eq(ui.api("/conversations/" + cid)["project"], pick, "the pick is the conversation's design")
    rows = {p["id"]: p for p in ui.api("/studio")["projects"]}
    for pid in others:
        ui.check(pid in rows, f"{pid} is kept, nothing deleted")
        ui.eq((rows[pid].get("alternative") or {}).get("of"), pick, f"{pid} stays behind the pick as an alternative")
    ui.wait_until(lambda: ui.js("Store.studio.projects.some(function (p) { return !!p.alternative })"), 10, "the shelf knows")
    rail = ui.js("Store.studio.projects.filter(function (p) { return Store.listedDesign(p) }).map(function (p) { return p.id })")
    ui.eq(rail, [pick], "the project rail lists the pick alone")
    ui.eq(ui.js("Store.activeDesign"), pick, "Store.activeDesign")
    ui.eq(len(ui.js("Store.convChoices")), 3, "Store.convChoices: the pick and its two alternatives")
    ui.eq(ui.js("Store.convChoices[Store.convChoice].project"), pick, "Store.convChoice points at the pick")

    # Home: one design, the pick as its face; opening it lands on the pick at its head
    ui.run_js("Store.startNew()")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 20, "back on Home")
    peds = ui.wait_until(lambda: ui.find_all(name="homePedestal") or None, 20, "the designs on Home")
    ui.eq([p.property("title") for p in peds], [rows[pick]["name"]], "Home shows the picked design once")
    ui.settle(1200)
    ui.check(ui.exists("homeHistoryRail") and not ui.exists("homeHistoryPane"), "Home shows the history folded to its rail")
    ui.shot("cp-home-one-design")
    ui.click("historyUnfold")                                                # one click opens it, and it is remembered
    ui.wait_until(lambda: ui.exists("homeHistoryPane"), 5, "the history opens")
    ui.settle(600)
    ui.shot("cp-home-history-open")
    ui.click("historyFold")
    ui.wait_until(lambda: not ui.exists("homeHistoryPane"), 5, "and folds again")
    ui.settle(400)
    peds = ui.find_all(name="homePedestal")
    ui.click(peds[0])
    ui.wait_until(lambda: ui.store.get("screen") == "work" and ui.store.get("pid") == pick, 60, "Home opens the pick")
    ui.wait_until(lambda: ui.store.get("convId") == cid, 20, "with its conversation")
    ui.settle(1500)
    ui.eq(ui.store.get("pid"), pick, "it stays on the pick (never an older attempt)")
    ui.eq(ui.js("Store.data.project.head"), rows[pick]["head"], "at its head revision")

    # the ‹ › switcher's action: another design of the conversation becomes its design
    ui.run_js("Store.selectDesign(%r)" % others[0])
    ui.wait_until(lambda: ui.store.get("pid") == others[0], 60, "selectDesign opens the other one")
    ui.eq(ui.api("/conversations/" + cid)["project"], others[0], "and makes it the conversation's design")
    ui.wait_until(lambda: ui.js("Store.activeDesign") == others[0], 10, "Store.activeDesign follows")
    ui.run_js("Store.selectDesign(%r)" % pick)
    ui.wait_until(lambda: ui.js("Store.activeDesign") == pick and ui.store.get("pid") == pick, 60, "and back")
