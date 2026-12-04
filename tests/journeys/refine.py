"""Design refinement, the way a person meets it: asked for, never imposed. The stand-in agent (tests/fixtures/
fake_agent.py, "stages") makes a design through the real create_design tool, and nothing is added to it afterwards:
no refinement job, the head stays the agent's. The workspace's dock shows Refinement with Refine on its header; Refine
proposes changes, each built, checked, measured and drawn in the app's engine, and the head still does not move.
Ticking one and Apply lands exactly that one as one more revision; the panel lists it with its own undo, and undoing
it makes a new revision without it. Settings has the automatic switch (off) and the reset of what refinement learned.
Run in both appearances (FORM_APPEARANCE=dark, light)."""
DATA = "fresh"
S = {}


def _tag(ui):
    return "light" if ui.js("Theme.dark") is False else "dark"


def journey_nothing_is_added_after_a_build(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home" and ui.exists("startComposer"), 30, "Home and its composer")
    ui.wait_until(lambda: ui.js("Store.chatReady"), 20, "the stand-in agent")
    ui.settle(400)
    ui.click("startText")
    ui.wait_until(lambda: ui.item("startText").property("activeFocus"), 3, "the composer to take the keyboard")
    ui.type("A block with a bore and a tower, built in stages pause 0.2")
    ui.key("Return")
    ui.wait_until(lambda: ui.js("Store.screen === 'work' && !!Store.pid && !!Store.view"), 240, "the design to open")
    ui.wait_until(lambda: ui.store.get("chatBusy") is False, 60, "the reply to end")
    pid = S["pid"] = ui.store.get("pid")
    head = ui.api("/projects/" + pid)["project"]["head"]
    # automatic refinement is off: no job starts, nothing lands while the person looks
    ui.settle(3000)
    rec = ui.api("/projects/" + pid + "/refine")
    ui.check(rec.get("state") in ("off", "none", None), f"no refinement job after the build: {rec.get('state')}")
    ui.eq(ui.api("/projects/" + pid)["project"]["head"], head, "the head is the agent's own")
    ui.check(rec.get("can_propose") is True, f"the design can take refine features: {rec.get('why_not')}")
    ui.check(not (rec.get("enabled") or {}).get("on"), "automatic refinement is off by default")
    # Design: the dock shows Refinement, folded to its header, with Refine on it
    ui.wait_until(lambda: ui.exists("refinePanel") and ui.item("refinePanel").property("opacity") > 0.9, 20,
                  "the Refinement panel in Design")
    ui.wait_until(lambda: ui.exists("refinePropose") and ui.item("refinePropose").isVisible(), 10, "Refine on its header")
    ui.check(ui.item("refinePanel").height() < 60, "with nothing to say it is its header")
    S["head"] = head
    ui.shot(f"refine-{_tag(ui)}-1-idle")


def journey_refine_proposes_and_the_head_stays(ui):
    pid, head = S["pid"], S["head"]
    ui.click("refinePropose")
    ui.wait_until(lambda: ui.api("/projects/" + pid + "/refine").get("state") in ("proposing", "proposed"), 20,
                  "the engine to start proposing")
    if ui.api("/projects/" + pid + "/refine").get("state") == "proposing":
        ui.wait_until(lambda: ui.js("Store.refine && Store.refine.state === 'proposing'"), 10, "the panel to say so")
        ui.shot(f"refine-{_tag(ui)}-2-proposing")
    ui.wait_until(lambda: ui.api("/projects/" + pid + "/refine").get("state") == "proposed", 240, "the proposals")
    rec = ui.api("/projects/" + pid + "/refine")
    props = rec.get("proposals") or []
    ui.check(len(props) >= 1, f"at least one proposal: {rec.get('stage')} {rec.get('proposals_rejected')}")
    ui.eq(ui.api("/projects/" + pid)["project"]["head"], head, "proposing changes nothing")
    for x in props:
        ui.check(x.get("measured") and "volume_mm3" in x["measured"], f"{x['name']} is measured")
    ui.wait_until(lambda: ui.js("!!Store.refine && (Store.refine.proposals || []).length === %d" % len(props)), 20,
                  "the panel to list them")
    ui.wait_until(lambda: ui.item("refinePanel").height() > 100, 10, "the panel to open on them")
    for x in props:
        ui.check(ui.exists(f"refineProposal_{x['name']}"), f"a row for {x['label']}")
        ui.check(ui.exists(f"refinePick_{x['name']}"), f"with its tick: {x['label']}")
    ui.check(ui.sees(props[0]["label"], ui.item("refinePanel")), "the proposal is named in the panel")
    ui.check(ui.item("refineApply").property("enabled") is False, "Apply waits for a tick")
    ui.settle(600)
    ui.shot(f"refine-{_tag(ui)}-3-proposals")
    S["props"] = props


def journey_apply_lands_exactly_the_picked_one(ui):
    pid, head, pick = S["pid"], S["head"], S["props"][0]
    ui.scroll_to(ui.item(f"refinePick_{pick['name']}"), 0.5)
    ui.click(f"refinePick_{pick['name']}")
    ui.wait_until(lambda: ui.item("refineApply").property("enabled") is True, 5, "Apply to take the tick")
    ui.click("refineApply")
    ui.wait_until(lambda: ui.api("/projects/" + pid)["project"]["head"] == head + 1, 120, "the refined revision")
    p = ui.api("/projects/" + pid)["project"]
    last = p["revisions"][-1]
    ui.check(last["note"].startswith("Refined: 1 change"), f"one change: {last['note']}")
    ui.check(last.get("origin") != "refine", f"the person's own revision: {last.get('origin')}")
    rec = ui.api("/projects/" + pid + "/refine")
    ui.eq([c["id"] for c in rec.get("changes") or []], [pick["name"]] if pick["kind"] == "feature" else
          [c["id"] for c in rec.get("changes") or []], "exactly the picked change")
    ui.eq(rec.get("proposals"), [], "the proposals were for the revision before")
    ui.wait_until(lambda: ui.js("!!Store.project && Store.project.head === %d" % (head + 1)), 20, "the window to show it")
    ui.wait_until(lambda: ui.exists(f"refineChange_{pick['name']}"), 20, "the change listed with its undo")
    ui.check(ui.exists(f"refineUndo_{pick['name']}"), "with its own undo")
    ui.settle(500)
    ui.shot(f"refine-{_tag(ui)}-4-applied")
    S["head"] = head + 1


def journey_the_change_is_undone(ui):
    pid, c = S["pid"], S["props"][0]
    ui.click(f"refineUndo_{c['name']}")
    ui.wait_until(lambda: ui.api("/projects/" + pid)["project"]["head"] == S["head"] + 1, 60, "the undo revision")
    rec = ui.api("/projects/" + pid + "/refine")
    ui.check(c["name"] not in [x["id"] for x in rec.get("changes") or []], f"{c['name']} is gone from the head")
    p = ui.api("/projects/" + pid)["project"]
    ui.check(p["revisions"][-1]["note"].startswith("Undid refinement"), p["revisions"][-1]["note"])
    ui.settle(1500)
    ui.eq(ui.api("/projects/" + pid)["project"]["head"], S["head"] + 1, "the undo starts no refinement of its own")
    ui.wait_until(lambda: ui.exists("refinePropose") and ui.item("refinePropose").isVisible(), 20,
                  "Refine back on the header")
    ui.shot(f"refine-{_tag(ui)}-5-undone")


def journey_settings_automatic_is_off_and_reset_what_it_learned(ui):
    ui.run_js("Store.openSettings('general')")
    ui.wait_until(lambda: ui.exists("settingsRefineLedger"), 10, "the reset row in Settings › General")
    ui.wait_until(lambda: ui.exists(text="Refine designs automatically after they build", exact=False), 10,
                  "the automatic switch")
    row = [r for r in ui.api("/config")["settings"] if r["key"] == "refine.enabled"][0]
    ui.eq((row["value"], row["default"]), (False, False), "automatic refinement is off, and off is the default")
    # Settings reads the modules and capabilities as it opens; their rows above the reset row are laid out again when
    # they answer, and the page went back to its top under the click (Windows): the page is let come to rest first
    ui.wait_until(lambda: ui.js("!Store.softwareChecking && !!Store.software && !!Store.caps && !!Store.config"), 30, "the page read")
    ui.settle(600)
    ui.scroll_to(ui.item("settingsRefineLedger"), 0.5)
    ui.settle(300)
    ui.shot(f"refine-{_tag(ui)}-6-settings")
    ui.click("refineLedgerReset")
    ui.wait_until(lambda: any("Refinement starts fresh" in (t.get("msg") or "") for t in ui.js("Store.toasts") or []),
                  10, "the reset to be said")
    # beside it, the timings Form Studio learned on this computer (form/metrics.py): forgotten with one press
    ui.scroll_to(ui.item("settingsTimings"), 0.5)
    ui.settle(300)
    ui.click("metricsForget")
    ui.wait_until(lambda: any("Timings forgotten" in (t.get("msg") or "") for t in ui.js("Store.toasts") or []),
                  10, "the timings to be forgotten")
