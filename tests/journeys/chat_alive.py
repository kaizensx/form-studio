"""The conversation, alive. With the stand-in agent (tests/fixtures/fake_agent.py; no model is called):

- an empty conversation is the prompt under the part: taken up, it offers what can be asked about this design;
- a reply carries the agent's tag, its steps as a folded group, follow-ups as chips, and actions under the pointer;
- a reply that is being written arrives a few words at a time with a caret after its last word; a reader who
  scrolls up while it is written is left where they are, "Latest" appears, and takes them back to the end;
- a reply that was stopped says "Stopped" and offers Continue;
- code in a reply is a block of its own with cut corners; what the brief's parser reads in the prompt shows as chips;
- a plan ticks while the agent builds it: under way, done, failed with the reason, and a step no call served stays
  as it was;
- a step that failed is a card with the engine's sentence and Copy; Retry runs that one call again with the
  arguments it had (the message is not sent again), and a call whose arguments were not kept offers none;
- the network drops in the middle of a request: the live block says "Waiting for the network… resumes on its own"
  with the steps that finished and their times; once it is back the request goes on from its last step on the same
  session ("Resumed after edit_design · r03"), the brief is not sent again, and no error card is left behind;
- a model that thinks long before its first word: the live block says it is still thinking and for how long nothing
  has come ("quiet 3 s"), and the reply that follows is no error;
- a design's card in the thread carries ‹ 1/2 › when the conversation has two designs, and › puts the other in front;
- concepts proposed in two goes are one card in the thread, and its head fits the narrowest column: the caption is
  cut before it could reach the action."""
import os
import time

from _lib import make, open_project, toasts_gone

DATA = "fresh"
CARET = chr(0x258F)          # the thin bar that stands after the last word of a reply being written (Md.qml)
S = {}


def send(ui, text):
    ui.click("composer")
    ui.type(text)
    ui.key("Return")


def feed(ui):
    return ui.item("talkFeed")


def journey_empty_and_reply(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ui.wait_until(lambda: ui.js("Store.chat.available && Store.chatReady"), 20, "the stand-in agent to be connected")
    S["pid"] = make(ui, "coupon", "Alive bracket", open=False)
    open_project(ui, S["pid"])
    # ── empty: what can be asked about this design. In a window wide enough the conversation is the column beside
    # the part and lists it there; in a narrower one the prompt under the part offers it once taken up ──
    ui.check(not ui.exists("talkFeed"), "nothing was said: no transcript")
    if ui.win.width() >= 1200:
        ui.wait_until(lambda: len(ui.find_all(name="talkColumnIdea")) >= 2, 5, "what can be asked, in the column")
    else:
        ui.click("composer")
        ui.wait_until(lambda: len(ui.find_all(name="talkSuggestion")) >= 2, 5, "what can be asked, under the prompt")
    ui.settle(900)
    ui.shot("alive-empty")

    # ── a reply: the agent's tag, its steps, follow-ups, actions under the pointer ──
    send(ui, "render it, outline what you see, suggest")
    ui.wait_until(lambda: ui.store.get("chatBusy") is False and ui.sees("You said: render it"), 40, "the reply")
    tag = ui.item("agentTag")
    ui.eq(ui.item("agentTagName", within=tag).property("text"), "Test agent", "the agent's tag names the agent")
    ui.check(len(ui.find_all(name="agentTag")) == 1, "one tag for the turn, over the first thing the agent did")
    ui.item("stepGroup")
    # the code in the reply is a block of its own, with cut corners, not a rectangle inside the text
    code = ui.item("codeBlock")
    ui.eq(code.property("code"), "form.run()", "the fenced code, as it was written")
    ui.eq(code.property("lang"), "python")
    ui.check(code.property("radius") >= 9, f"its corners are cut ({code.property('radius')} px)")
    chips = ui.wait_until(lambda: (lambda x: x if len(x) == 2 else None)(ui.find_all(name="suggestChip")), 5, "two follow-ups as chips")
    ui.check(not ui.exists("msgActions"), "no actions until the pointer comes")
    reply = ui.find_all(name="replyText")[-1]
    ui.hover(reply, 0.3, 0.3)
    ui.wait_until(lambda: ui.exists("msgActions") and ui.exists("msgCopy"), 3, "Copy and Fork under the pointer")
    ui.settle(300)
    ui.shot("alive-reply")
    ui.click("msgCopy")
    ui.wait_until(lambda: any(t.get("msg") == "Copied" for t in ui.store.get("toasts")), 3, "the reply copied")
    toasts_gone(ui)
    ui.click(chips[0])
    ui.wait_until(lambda: ui.store.get("chatBusy") is False and ui.sees("You said: Make the walls 2 mm"), 40, "a chip sends its words")


def journey_requirement_chips(ui):
    # what the brief's parser reads in the words, as they are typed: chips over the prompt
    ui.click("composer")
    ui.type("a spacer 40 x 20 x 5 mm with a 2.4 mm wall and an M6 thread")
    chips = ui.wait_until(lambda: (lambda x: x if len(x) == 3 else None)(ui.find_all(name="reqChip", within=ui.item("talk"))), 6, "three requirement chips")
    ui.eq([c.property("title") for c in chips], ["size", "wall", "thread"], "what the parser read, in the order it was written")
    ui.eq(chips[1].property("say"), "walls at least 2.4 mm", "the requirement as the contract states it")
    # what the agent may use stands under the conversation's prompt, as under Home's (AgentReach.qml)
    reach = ui.item("talkAgentReach")
    for chip in ("reach_kernel", "reach_web", "reach_files"):
        ui.item(chip, within=reach)
    ui.settle(400)
    ui.shot("alive-chips")
    comp = ui.item("composer")
    comp.setProperty("text", "make it a little friendlier")
    ui.wait_until(lambda: not ui.find_all(name="reqChip", within=ui.item("talk")), 4, "no chips for words without quantities")
    comp.setProperty("text", "")
    ui.settle(200)


def journey_live_plan(ui):
    send(ui, "plan card build for the mount")
    plan = ui.item("planCard", timeout=30)
    steps = ui.wait_until(lambda: (lambda x: x if len(x) == 4 else None)(ui.find_all(name="planStep", within=plan)), 10, "the four steps of the plan")
    status = lambda: [x.property("status") for x in ui.find_all(name="planStep", within=plan)]      # noqa: E731
    ui.eq(status(), ["pending"] * 4, "nothing has worked on the plan yet")
    ui.click("planApprove")
    # the plan ticks as the agent builds: each step is under way while its call runs
    seen = []
    def moved():
        st = status()
        if st not in seen:
            seen.append(st)
        return ui.store.get("chatBusy") is False
    ui.wait_until(moved, 60, "the agent to build the plan")
    ui.settle(400)
    print("ALIVE plan states seen: " + " | ".join(",".join(x) for x in seen), flush=True)
    ui.check(any(x[0] == "active" for x in seen), "the first step was under way while create_design ran")
    ui.check(any(x[:2] == ["done", "active"] for x in seen), "the second step was under way after the first was done")
    ui.eq(status(), ["done", "done", "failed", "pending"], "done, done, failed, and the step no call served as it was")
    ui.check(any("fillet at the root" in (w.property("text") or "") for w in ui.find_all(name="planStepWhy", within=plan)), "the failed step says why")
    ui.eq(ui.item("cardNote", within=plan).property("text"), "2 of 4 done · 1 failed", "the card counts what happened")
    ui.scroll_to(plan, 0.3)
    ui.settle(400)
    ui.shot("alive-plan")


def journey_retry_one_call(ui):
    toasts_gone(ui)
    send(ui, "flaky check of the design")
    ui.wait_until(lambda: ui.store.get("chatBusy") is False and ui.sees("You said: flaky check"), 40, "the reply")
    users = lambda: len([e for e in ui.js("Store.chatItems") if e.get("t") == "user"])      # noqa: E731
    n0 = users()
    call = [e for e in ui.js("Store.chatItems") if e.get("t") == "tool" and e.get("name") == "get_project"][-1]
    ui.check(call.get("retry") is True, "the engine kept the call's arguments")
    cards = [c for c in ui.find_all(name="stepFailed") if ui.sees("did not answer in time", c)]
    ui.check(len(cards) == 1, "the failed call is a card")
    retry = ui.item("stepRetry", within=cards[0])
    ui.shot("alive-retry-before")
    ui.click(retry)
    # that one call is run again: a call by the person, its result from the real tool; no message is sent
    def again():
        t = [e for e in ui.js("Store.chatItems") if e.get("t") == "tool" and e.get("retry_of") == call["id"]]
        return t and ui.js("Store.chatTools[%r] || null" % t[0]["id"])
    res = ui.wait_until(again, 180, "the call to be run again")
    ui.check(res.get("ok") is True, f"the real tool answered: {str(res.get('text'))[:120]}")
    ui.eq(users(), n0, "the message was not sent again")
    ui.check(ui.store.get("chatBusy") is False, "the agent was not started")
    ui.wait_until(lambda: ui.sees("Ran get_project again: it went through."), 6, "the line that says what was done")
    ui.wait_until(lambda: not ui.find(name="stepRetry", within=cards[0]), 4, "the call that was run again no longer offers Retry")
    toasts_gone(ui)
    ui.settle(400)
    ui.shot("alive-retry-after")


def journey_network_drop_resumes(ui):
    toasts_gone(ui)
    users = lambda: [e for e in ui.js("Store.chatItems") if e.get("t") == "user"]      # noqa: E731
    n0 = len(users())
    send(ui, "netdrop during a long request")
    # the network goes after two calls: a calm wait, never an error card, and what was done stays in sight
    ui.wait_until(lambda: ((ui.js("Store.chatProgress") or {}).get("waiting") or {}).get("kind") == "network", 40,
                  "the wait for the network")
    say = ui.item("liveSay").property("text")
    ui.check(say.startswith("Waiting for the network"), f"the live line says it waits for the network: {say!r}")
    recent = ui.item("liveRecent").property("text")
    ui.check("edit_design" in recent and " s" in recent, f"the steps done so far, with their times: {recent!r}")
    ui.item("chatNetworkWait")
    ui.settle(300)
    ui.shot("alive-network-wait")
    # back: the request goes on from its last step, on the same session; the brief is not sent again
    ui.wait_until(lambda: ui.store.get("chatBusy") is False and ui.sees("Resumed: Last completed step: edit_design"), 60,
                  "the request to go on from its last step")
    marker = ui.item("chatResumed")
    ui.check(ui.sees("Resumed after edit_design", marker), "a Resumed marker, not the brief again")
    ui.eq(len([e for e in users() if not e.get("resume")]), n0 + 1, "one message from the person")
    ui.check(not [e for e in ui.js("Store.chatItems") if e.get("t") == "error"], "no error card: it came back")
    ui.check(not [e for e in ui.js("Store.chatItems") if e.get("t") == "text" and "ENOTFOUND" in e.get("text", "")],
             "the CLI's own error text is not shown as a reply")
    ui.scroll_to(marker, 0.5)
    ui.settle(400)
    ui.shot("alive-network-resumed")


def journey_quiet_think_is_visible(ui):
    # a model that thinks a long time before its first word: the live block says it is still thinking and for how long
    # nothing has come (Talk.qml quietSay, form/chat.py progress "quiet"), so a long think never looks like a hang
    toasts_gone(ui)
    os.environ["FORM_CHAT_QUIET_SHOW_S"] = "1"
    try:
        send(ui, "think quietly about the mount first")
        ui.wait_until(lambda: (ui.js("Store.chatProgress") or {}).get("quiet"), 20, "the quiet time in the progress")
        ui.wait_until(lambda: (ui.item("liveDetail").property("text") or "").find("quiet ") >= 0, 5, "the quiet time shown")
        say, det = ui.item("liveSay").property("text"), ui.item("liveDetail").property("text")
        ui.check(say.endswith("is still thinking…"), f"the live line says it is still thinking: {say!r}")
        ui.check("quiet " in det and " s" in det, f"how long nothing has come, in the detail: {det!r}")
        ui.settle(200)
        ui.shot("alive-quiet")
        # the narrowest column: what it does and for how long still show in full (wrapped, never cut with "…")
        w0 = ui.js("Store.colWidth")
        ui.run_js("Store.colWidth = 280")
        ui.settle(700)
        for name in ("liveSay", "liveDetail"):
            t = ui.item(name)
            ui.check(not t.property("truncated"), f"{name} is not cut short at the narrowest column: {t.property('text')!r}")
        st = ui.item("liveStatus")
        say_i, det_i = ui.item("liveSay"), ui.item("liveDetail")
        ui.check(st.property("stacked") is True, "both do not fit on one line in the narrowest column")
        ui.check(det_i.property("y") >= say_i.property("y") + say_i.property("height") - 1,
                 "the detail goes under the words, not over them")
        print(f"ALIVE quiet status at the narrowest column: {st.width():.0f} x {st.height():.0f} px", flush=True)
        ui.shot("alive-quiet-narrow")
        ui.run_js(f"Store.colWidth = {w0}")
        ui.settle(300)
        ui.wait_until(lambda: ui.store.get("chatBusy") is False and ui.sees("Thought it through quietly."), 40, "the reply")
        ui.check(not [e for e in ui.js("Store.chatItems") if e.get("t") == "error"], "a quiet think is not an error")
    finally:
        os.environ.pop("FORM_CHAT_QUIET_SHOW_S", None)


def journey_streaming_and_latest(ui):
    f = feed(ui)
    send(ui, "stream the changes you would make")
    live = ui.wait_until(lambda: ui.find(name="liveText"), 15, "the reply being written")
    # the words arrive a few at a time, and the caret is the last thing after them. The steps are counted on the
    # words shown so far (the Markdown the reply is given), not on its rich text: the rich text gets shorter where a
    # fence opens, as the literal ``` leaves the prose and the code block takes it (Linux 12-04, 1100 -> 1035).
    lens, t0 = [], time.time()
    while time.time() - t0 < 2.2:
        s = live.property("source") or ""
        if s and (not lens or len(s) != lens[-1]):
            lens.append(len(s))
            ui.check(CARET in (live.property("text") or ""), "the caret stands after the last word while the reply is written")
        ui._pump(30)
    print(f"ALIVE streaming: the live text grew in {len(lens)} steps over 2.2 s: {lens}", flush=True)
    grew = [b - a for a, b in zip(lens, lens[1:])]
    ui.check(len(lens) >= 8 and min(grew, default=0) > 0, f"the reply is written a few words at a time ({len(lens)} steps: {lens})")
    ui.check(f.property("stick") is True and f.property("fromEnd") < 80, f"the view follows the reply while the reader is at its end ({f.property('fromEnd')} px behind)")
    ui.check(len(ui.find_all(name="agentTag")) >= 1 and ui.find_all(name="agentTagName")[-1].property("text") == "Test agent", "the agent's tag stands over what it is writing")
    ui.shot("alive-streaming")
    # the reader scrolls up to read: the page stays where they put it while the agent writes on
    for _ in range(4):
        ui.wheel(f, 240)
    ui.settle(350)
    ui.check(f.property("stick") is False, "scrolling away lets go of the end")
    y0, n0 = f.property("contentY"), len(live.property("text") or "")
    ui.wait_until(lambda: len(live.property("text") or "") > n0 + 60 or ui.store.get("chatBusy") is False, 10, "more of the reply to be written")
    ui.check(abs(f.property("contentY") - y0) < 1, f"what is being read does not move while the agent writes ({y0} → {f.property('contentY')})")
    jump = ui.item("jumpLatest")
    ui.settle(300)
    ui.shot("alive-jump")
    ui.click(jump)
    ui.wait_until(lambda: f.property("stick") is True and f.property("atYEnd") is True, 4, "Latest to go to the newest message")
    ui.wait_until(lambda: not ui.exists("jumpLatest"), 3, "the pill to leave")
    ui.wait_until(lambda: ui.store.get("chatBusy") is False and ui.sees("None of this is committed yet"), 40, "the reply to end")
    ui.settle(300)
    last = ui.find_all(name="replyText")[-1]
    ui.check(CARET not in (last.property("text") or ""), "a finished reply has no caret")
    ui.check(last.property("opacity") > 0.99, "the words that were written in view are simply there (not faded in again)")
    ui.check(f.property("atYEnd") is True, "the view is at the end of the finished reply")

    # ── stopped: said plainly, with Continue ──
    send(ui, "slow please")
    ui.wait_until(lambda: ui.store.get("chatBusy") is True and ui.sees("Working"), 20, "the slow reply to start")
    ui.click("sendBtn")
    ui.wait_until(lambda: ui.store.get("chatBusy") is False, 20, "Stop to end the reply")
    ui.wait_until(lambda: ui.exists("replyStopped") and ui.exists("replyContinue"), 5, "Stopped, with Continue")
    ui.settle(300)
    ui.shot("alive-stopped")
    ui.click("replyContinue")
    ui.wait_until(lambda: ui.store.get("chatBusy") is False and ui.sees("You said: Continue from where you stopped."), 40, "Continue to send")


def journey_failed_step_and_card_switch(ui):
    toasts_gone(ui)
    store = ui.studio.chat.store
    S["other"] = make(ui, "coupon", "Alive bracket, wider", open=False)
    cid = ui.api("/conversations", {"project": S["pid"], "agent": "fake"})["id"]
    ts = [time.time() - 600]

    def add(ev):
        ts[0] += 2
        store.append(cid, dict(ev, ts=ts[0]))
    add({"t": "user", "text": "check the hole spacing"})
    add({"t": "start", "model": "test-model", "agent": "fake", "label": "Test model"})
    add({"t": "tool", "id": "c1", "name": "create_design", "input": "name=Alive bracket"})
    add({"t": "result", "id": "c1", "ok": True, "name": "create_design", "text": "{}"})
    add({"t": "tool", "id": "c2", "name": "measure", "input": "a=face:3 b=face:3"})
    add({"t": "result", "id": "c2", "ok": False, "name": "measure", "text": "The two picks are on the same face: pick two faces, edges or points."})
    add({"t": "text", "text": "The design is in, but I could not measure the spacing: both picks landed on one face."})
    add({"t": "end", "steps": 2, "seconds": 9, "cost_usd": 0.04, "model": "test-model", "agent": "fake",
         "change": {"project": S["pid"], "from": None, "to": 1}})
    store.update(cid, title="Hole spacing", title_auto=False, messages=1, events=8, project=S["pid"],
                 designs=[{"project": p, "role": r, "ts": time.time(), "state": "live"} for p, r in ((S["pid"], "made"), (S["other"], "made"))])
    ui.run_js("Store.reloadStudio(); Store.loadConvs(); Store.openConv(%r)" % cid)
    ui.wait_until(lambda: ui.store.get("convId") == cid and ui.store.get("pid") == S["pid"], 30, "the seeded conversation")
    # ── the failed step is a card: what failed, in the engine's sentence ──
    card = ui.item("stepFailed")
    ui.eq(ui.item("stepFailedText", within=card).property("text"), "The two picks are on the same face: pick two faces, edges or points.")
    ui.check(ui.sees("measure", card), "it names the call")
    ui.eq(ui.item("agentTagName").property("text"), "Test agent")
    # ── the design's card carries the switcher: the first of two ──
    sw = ui.item("designSwitchCard")
    ui.eq(ui.item("designCountText", within=sw).property("text"), "1/2", "this design's place among the conversation's")
    ui.eq(ui.item("designCountText", within=ui.item("designSwitchHead")).property("text"), "1/2", "the header agrees")
    ui.settle(700)
    ui.shot("alive-failed")
    ui.click("stepCopyError")
    ui.wait_until(lambda: any(t.get("msg") == "Copied" for t in ui.store.get("toasts")), 3, "the error copied")
    ui.check(not ui.exists("stepRetry"), "a call whose arguments were not kept offers no Retry")
    ui.click(ui.item("designNext", within=sw))
    ui.wait_until(lambda: ui.store.get("pid") == S["other"] and ui.js("!!Store.data && Store.data.project.id === %r" % S["other"]), 10, "the other design in front")
    ui.eq(ui.store.get("convId"), cid, "the conversation stays open")
    ui.eq(ui.item("designCountText", within=ui.item("designSwitchHead")).property("text"), "2/2", "the header follows")
    ui.eq(ui.item("designCountText", within=ui.item("designSwitchCard")).property("text"), "1/2", "the card keeps its own design's place")
    ui.settle(700)
    ui.shot("alive-switch-card")


def journey_one_concepts_card(ui):
    toasts_gone(ui)
    ui.run_js("Store.home()")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 10, "Home")
    # Home's prompt shows the same chips
    start = ui.item("startText")
    ui.click(start)
    ui.type("a hose adapter with a Ø30 bore and 4 x Ø5.2 on a 60 mm bolt circle")
    chips = ui.wait_until(lambda: (lambda x: x if len(x) == 2 else None)(ui.find_all(name="reqChip", within=ui.item("startReqChips"))), 6, "two chips under Home's prompt")
    ui.eq(sorted(c.property("title") for c in chips), ["bolt circle", "diameter"])
    ui.settle(400)
    ui.shot("alive-chips-home")
    start.setProperty("text", "")
    ui.settle(300)
    # the agent proposes concepts in two goes (one, then two more): two propose_concepts calls, one group
    ui.run_js("Store.startDesign('concepts for a grip handle, late')")
    ui.wait_until(lambda: (ui.store.get("sheet") or {}).get("kind") == "concepts", 240, "the concepts sheet")
    ui.wait_until(lambda: ui.store.get("chatBusy") is False, 120, "the agent to finish")
    calls = [e for e in ui.js("Store.chatItems") if e.get("t") == "tool" and e.get("name") == "propose_concepts"]
    ui.check(len(calls) >= 2, f"the agent proposed concepts in two goes ({len(calls)} calls)")
    ui.click("conceptsNotNow")
    ui.wait_until(lambda: ui.store.get("sheet") is None, 5, "the concepts sheet to close")
    ui.run_js("Store.talkOpen = true")
    talk = ui.item("talk")
    cards = ui.wait_until(lambda: ui.find_all(name="chatConcepts", within=talk), 10, "the concepts card in the conversation")
    ui.settle(600)
    ui.eq(len(ui.find_all(name="chatConcepts", within=talk)), 1, "one card for the group, however many calls proposed into it")
    ui.wait_until(lambda: len(ui.find_all(name="chatConcept", within=cards[0])) == 3, 10, "all three concepts in the one card")

    def head_fits(what):
        card = ui.find_all(name="chatConcepts", within=talk)[0]
        cap, btn, head = ui.item("chatConceptsCap", within=card), ui.item("chatConceptsOpen", within=card), ui.item("chatConceptsHead", within=card)
        cx = cap.mapToItem(head, cap.boundingRect().topRight()).x()
        bx = btn.mapToItem(head, btn.boundingRect().topLeft()).x()
        print(f"ALIVE concepts head, {what}: card {card.width():.0f} px, caption ends at {cx:.0f}, action starts at {bx:.0f}", flush=True)
        ui.check(cx <= bx - 4, f"{what}: the caption ends before the action ({cx:.0f} against {bx:.0f})")
        ui.check(bx + btn.width() <= head.width() + 5, f"{what}: the action is inside the card")
        return card.width()
    head_fits("as it opened")
    ui.settle(400)
    ui.shot("alive-concepts")
    # the narrowest column the conversation can be
    ui.run_js("Store.colWidth = 280")
    ui.settle(900)
    w = head_fits("the narrowest column")
    ui.shot("alive-concepts-narrow")
    print(f"ALIVE concepts card at the narrowest column: {w:.0f} px", flush=True)
