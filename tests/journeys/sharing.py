"""Feedback while the engine works: a button's busy state and the activity bar during a slow action. (Recipe sharing
left the interface; it stays in the engine and the CLI: tests/test_recipe_share.py.)"""
import time

DATA = "fresh"
SLOW, QUICK = "fakeSlow", "fakeQuick"         # buttons the first journey makes at run time (not in the QML files)


def home(ui):
    ui.wait_until(lambda: ui.store.get("screen") in ("home", "work"), 30, "the window")
    if ui.store.get("screen") == "work":
        ui.run_js("Store.home()")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")


def journey_busy_feedback(ui):
    """A slow action: the button shows a spinner and its busy label, ignores more clicks, and the bar names the work.

    The work ends when the journey has seen what it checks (b.finish()), not on a timer: with a fixed 1.6 s the bar's
    label read "…" for about 1.3 s, and on a Windows runner (machine speed 2.65, 12-04) the second click and the
    journey's own polling took longer than that, so the label was already the finished one when it was first read
    ("timed out after 5s waiting for the work named in the bar"). A guard ends it after 20 s if the journey never does."""
    home(ui)
    ui.settle(300)
    ui.run_js("""
        var b = Qt.createQmlObject('import QtQuick; import Form; Btn { objectName: "fakeSlow"; x: 520; y: 240; kind: "primary"; icon: "play"; text: "Run it"; busyText: "Running…"; property int clicks: 0; property var finish: null }', win.contentItem)
        b.z = 999
        b.clicked.connect(function () {
            b.clicks++
            b.run(function () { return Store.act("Running a slow test action", new Promise(function (res) {
                var t = Qt.createQmlObject('import QtQuick; Timer { interval: 20000; running: true }', b)
                b.finish = function () { if (t) { t.destroy(); t = null; res(true) } }
                t.triggered.connect(b.finish) })) })
        })""")
    btn = ui.item(SLOW)
    at = ui.hover(btn)                                 # the hand is on it: what is timed is the click, not the aim
    t0 = time.time()
    ui.click((at.x(), at.y()))
    ui.wait_until(lambda: btn.property("showsBusy"), 1.0, "the spinner on the button")
    shown_after = time.time() - t0
    ui.check(shown_after < 0.6 * ui.slow, f"busy within {shown_after:.2f} s of the click (machine speed {ui.slow:.2f})")
    ui.eq(btn.property("shownText"), "Running…")
    ui.check(ui.find(name="btnSpinner", within=btn) is not None, "a spinner replaces the icon")
    ui.click(btn)                                       # a second click while busy does nothing
    ui.eq(btn.property("clicks"), 1, "presses ignored while busy")
    ui.wait_until(lambda: ui.js("Store.activity.length") > 0, 2, "the activity bar")
    ui.wait_until(lambda: ui.item("activityLabel").property("text") == "Running a slow test action…", 2, "the work named in the bar")
    ui.shot("busy-button-and-activity-bar")
    ui.check(btn.property("showsBusy"), "still busy while the work runs")
    ui.run_js("for (var i = 0; i < win.contentItem.children.length; i++) "
              "if (win.contentItem.children[i].objectName === 'fakeSlow') win.contentItem.children[i].finish()")
    ui.wait_until(lambda: not btn.property("showsBusy"), 4, "the button to come back")
    ui.wait_until(lambda: ui.js("Store.activity.length") == 0, 3, "the bar to clear")
    ui.settle(600)
    ran = [a for a in ui.store.get("activityLog") if a["label"] == "Running a slow test action"][-1]["ms"]
    told = any("Running a slow test action" in t["msg"] for t in ui.store.get("toasts"))
    if ran <= 3000:                                      # work under 3 s says nothing when it ends: the button already did
        ui.check(not told, f"no toast for short work ({ran} ms)")
    else:                                                # a slow machine held it longer: then it is said once it is done
        ui.check(told, f"a toast once work of {ran} ms is done")
    # a quick answer never flashes: the spinner waits a moment before it shows
    ui.run_js("""var q = Qt.createQmlObject('import QtQuick; import Form; Btn { objectName: "fakeQuick"; x: 520; y: 300; text: "Quick" }', win.contentItem); q.z = 999
        q.clicked.connect(function () { q.run(function () { return Promise.resolve(1) }) })""")
    quick = ui.item(QUICK)
    ui.click(quick)
    ui.settle(250)
    ui.check(not quick.property("showsBusy"), "an instant answer shows no spinner")
    for b in (btn, quick):
        b.setVisible(False)
        b.deleteLater()
    ui.settle(200)
