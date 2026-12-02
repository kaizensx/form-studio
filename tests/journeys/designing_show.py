"""The Designing screen as a design is made, act by act (tests/fixtures/fake_agent.py: "briefed ... stages", then
"statue").

- Before there is geometry: the bench in the middle of the free stage. Once the brief states a size, its envelope is
  drawn from the datum with the three dimensions the brief gave, and what the contract will check stands under the
  step as chips. The live plan names the steps in words; no line says how many kB of code were written.
- Once stages arrive: the real part builds up, the plan in its pane ticks the stages built and marks the one
  arriving, the camera turns round the part, and it is back on the workspace's own view before the saved design
  takes over.
- A run that failed: each failed step says why in a sentence, and the last one offers Retry, which sends the message
  again.
"""
from PySide6.QtCore import QPointF

DATA = "fresh"


def rect(it):
    p = it.mapToScene(QPointF(0, 0))
    return [p.x(), p.y(), p.x() + it.width(), p.y() + it.height()]


def plan_rows(ui):
    """The live plan's rows as the screen holds them: [label, state, why]."""
    v = ui.item("designingView").property("rows")
    v = v.toVariant() if hasattr(v, "toVariant") else v
    return [[r["label"], r["st"], r["why"]] for r in (v or [])]


def start(ui, text):
    ui.wait_until(lambda: ui.store.get("screen") == "home" and ui.exists("startComposer"), 30, "Home")
    ui.wait_until(lambda: ui.js("Store.chatReady"), 20, "the stand-in agent")
    ui.settle(400)
    ui.click("startText")
    ui.wait_until(lambda: ui.item("startText").property("activeFocus"), 3, "the composer to take the keyboard")
    ui.type(text)
    ui.key("Return")
    ui.wait_until(lambda: ui.store.get("screen") == "designing", 5, "the Designing screen")


def journey_a_design_is_made(ui):
    pause = 2.0 * ui.slow
    start(ui, "A briefed mounting block built in stages pause %.1f" % pause)
    view = ui.item("designingView")

    # ── the start: the datum on its origin, no box before a size is stated ──
    ui.wait_until(lambda: ui.find("designingBench") is not None, 5, "the bench")
    ui.check(not ui.item("designingBench").property("boxed"), "no envelope before the brief states a size")
    ui.wait(500)
    ui.shot("show-0-start")

    # ── thinking: the brief is in, its envelope and requirements are on the bench ──
    ui.wait_until(lambda: len(ui.find_all(name="reqChip")) >= 3, 40, "the brief's requirements as chips")
    bench = ui.item("designingBench")
    ui.eq([round(float(x)) for x in bench.property("size")], [60, 36, 34], "the envelope is the size the brief states")
    ui.eq(bench.property("how"), "specified", "and says how it is known")
    chips = [" ".join(ui.texts(within=c)) for c in ui.find_all(name="reqChip")]
    ui.check(any("2.4 mm" in c for c in chips) and any("M6" in c for c in chips), f"the wall and the thread are chips: {chips}")
    rows = plan_rows(ui)
    ui.check(["Writing the brief", "done", ""] in rows, f"the brief is a ticked step: {rows}")
    ui.check(not any("kB" in t or "Calling" in t for t in ui.texts(within=view)), "no line counts kB or names a raw tool call")
    b, s = rect(bench), [float(view.property("stageL")), float(view.property("stageR"))]
    ui.check(abs((b[0] + b[2]) / 2 - (s[0] + s[1]) / 2) <= 1.0, f"the bench stands on the middle of the free stage ({b}, {s})")
    ui.settle(500)
    ui.shot("show-1-thinking")
    ui.wait_until(lambda: any(r[0].startswith("Planning 3") or r[0].startswith("Planning") and r[1] == "done" for r in plan_rows(ui)), 30, "the plan as a step")
    ui.settle(900)
    ui.shot("show-2-planned")

    # ── the first stage: the real part, the plan in its pane ──
    ui.wait_until(lambda: ui.js("!!Store.building && Store.building.at === 1"), 60, "the first stage")
    az0 = ui.js("Store.stageViewer.az")
    ui.wait(450)
    ui.shot("show-3-first-stage")
    rows = plan_rows(ui)
    ui.check(["Building Body", "now", ""] in rows and ["Writing the design", "done", ""] in rows, f"the stage is the step under way: {rows}")
    ui.check(ui.exists("designingProgram"), "the plan stands in its pane beside the part")

    # ── mid build: an earlier stage ticked, the camera turning ──
    ui.wait_until(lambda: ui.js("!!Store.building && Store.building.at >= 2"), 60, "the second stage")
    ui.wait(700)
    ui.shot("show-4-mid-build")
    rows = plan_rows(ui)
    ui.check(["Building Body", "done", ""] in rows and ["Building Bore", "now", ""] in rows, f"built stages are ticked: {rows}")
    # the conversation's plan card ticks from the same source: the feature the kernel built is done there too
    card = ui.find("planCard")
    if card is not None:
        marks = [s.property("status") for s in ui.find_all(name="planStep", within=card)]
        ui.check(len(marks) >= 2 and marks[0] == "done" and marks[1] != "done",
                 f"the conversation's plan ticks the built feature, and the one building now is not done yet: {marks}")
    # a step under way says what it is doing; its words and its spinner come from one field
    turning = [s for s in ui.find_all(name="stepCardSpinner")]
    texts = [str(t.property("text")) for t in ui.find_all(name="stepCardText")]
    ui.check(not turning or not any(t.startswith("Wrote") for t in texts), f"a running step does not read as done: {texts}")
    if not ui.js("Theme.reduced"):
        ui.check(ui.js("Store.stageOrbit") is True, "the camera is turning round the part")
        ui.check(abs(ui.js("Store.stageViewer.az") - az0) > 1.0, f"it has turned ({az0} to {ui.js('Store.stageViewer.az')})")
    else:                                            # Reduce Motion: the camera stays, and no scan line passes
        ui.check(ui.js("Store.stageOrbit") is False and abs(ui.js("Store.stageViewer.az") - az0) < 0.01, "with Reduce Motion the camera stays where it is")
        ui.check(not ui.exists("scanLabel"), "and no scan line passes over the part")
    ui.wait_until(lambda: ui.js("!!Store.building && Store.building.at >= 4"), 60, "the last stage")
    ui.wait(500)
    ui.shot("show-5-last-stage")

    # ── saved: the camera is home before the workspace takes over ──
    seen = []

    def saved():
        if ui.store.get("screen") == "designing" and ui.js("Store.stageSettling"):
            seen.append(ui.js("Store.stageViewer ? Store.stageViewer.az : null"))
        return ui.store.get("screen") == "work" and bool(ui.store.get("pid"))
    ui.wait_until(saved, 90, "the saved design")
    ui.check(ui.js("Store.stageSettling") is False and ui.js("Store.stageOrbit") is False, "nothing is left turning or waiting")
    ui.wait_until(lambda: ui.js("!!Store.view && !!Store.viewer && !Store.building"), 30, "the saved head")
    ui.settle(600)
    ui.shot("show-6-saved")
    ui.no_warnings()


def journey_a_failed_run_offers_retry(ui):
    # the last journey's run may still be writing its closing reply after the design was saved (a slow runner): Home
    # keeps a running conversation in its column and offers its composer only once that run has ended (Store.qml
    # _startLoad), so this new run starts from a Home whose last run is over
    ui.wait_until(lambda: ui.js("Store.chatBusy") is False, 90, "the last run to end")
    ui.run_js("Store.home()")
    start(ui, "Turn this statue scan into editable CAD")
    ui.wait_until(lambda: bool(ui.store.get("chatAsking")), 40, "the question")
    rows = plan_rows(ui)
    ui.check(rows and rows[-1][:2] == ["Waiting for your answer", "wait"], f"the plan waits for the answer: {rows}")
    ui.check(any(r[1] == "failed" and "not closed" in r[2] and not r[2].startswith("Error executing") for r in rows),
             f"a failed step says why, without the tool's prefix: {rows}")
    ui.settle(700)
    ui.shot("show-7-waiting")
    chips = ui.find_all(name="askChoice")
    r = rect(chips[-1])
    ui.click((round((r[0] + r[2]) / 2), round((r[1] + r[3]) / 2)))
    ui.wait_until(lambda: ui.store.get("chatBusy") is False, 60, "the end of the run")
    ui.settle(900)
    ui.eq(len(ui.find_all(name="planRetry")), 1, "one Retry, on the last failed step")
    ui.check(ui.sees("No design yet", "designingCaption"), "the caption says no design was made")
    ui.shot("show-8-failed")
    ui.click(ui.find_all(name="planRetry")[0])
    ui.wait_until(lambda: ui.store.get("chatBusy") is True, 10, "Retry sends the message again")
    ui.wait_until(lambda: len(ui.find_all(name="planRetry")) == 0, 5, "and Retry is gone while it runs")
    ui.no_warnings()
