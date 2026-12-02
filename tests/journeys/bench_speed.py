"""Bench speed (BenchSheet.qml, Bench.qml, form/benchcards.py): in the Bench sheet's find field Enter runs the first
match that fits the design in front; a star pins a row to the head of its chapter, is remembered, and puts it in the
ribbon's More; a row the design has nothing for has Start, which opens Home's composer with the starter that makes a
design it works on; the opened row shows an example picture Form Studio rendered from a bundled sample, and Works on,
You give, You get and Needs with sizes. Pictures for the crops: speed-*.png."""
from _lib import make, printing_on, wait_job

DATA = "fresh"
S = {}


def sheet(ui):
    return ui.item("benchSheet")


def _has_keyboard(ui, name):
    """Whether the keyboard is in the item of that objectName or in something inside it."""
    it = ui.app.focusObject()
    while it is not None and hasattr(it, "parentItem"):
        if it.objectName() == name:
            return True
        it = it.parentItem()
    return False


def entry(ui, sid):
    return next(e for e in ui.api("/projects/%s/bench" % S["pid"])["entries"] if e["id"] == sid)


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    printing_on(ui)
    S["pid"] = make(ui, "storage_box", "Speed box", purpose="print")
    wait_job(ui, S["pid"])
    ui.idle(120)


def journey_enter_runs_the_first_fitting_match(ui):
    ui.key("Ctrl+B")
    ui.wait_until(lambda: ui.js("Store.benchOpen") is True, 3, "the Bench sheet")
    # the sheet is made the first time it opens and takes the keyboard once it is on; a key pressed before that goes
    # to the stage (on a Windows runner the sheet took the keyboard about a second after Ctrl+B, so "/" was lost and the
    # typed words ran the stage's single-key tools, which closed the sheet). A person types once the sheet is there.
    ui.wait_until(lambda: _has_keyboard(ui, "benchSheet"), 10, "the Bench sheet to take the keyboard")
    ui.settle(500)
    ui.check(entry(ui, "map.thickness")["state"] in ("never", "stale"), "the thickness map has not run")
    ui.key("/")
    ui.type("wall thick")
    ui.settle(250)
    ui.key("Return")
    ui.wait_until(lambda: ui.js("Store.benchSheetSel") == "map.thickness", 3, "Enter picked the first match")
    ui.wait_until(lambda: entry(ui, "map.thickness")["state"] in ("running", "current"), 30, "and ran it")
    ui.wait_until(lambda: entry(ui, "map.thickness")["state"] == "current", 240, "current")
    ui.settle(400)
    # a match that does not fit this design is not run: game assets
    ui.key("Escape")
    ui.settle(200)
    ui.click("benchFind")
    ui.key("Ctrl+A")
    ui.type("game asset")
    ui.settle(250)
    ui.key("Return")
    ui.settle(400)
    ui.eq(entry(ui, "game")["state"], "n/a", "Enter did not run what does not fit")
    ui.eq(ui.js("Store.benchSheetSel"), "game", "it opened the row instead")
    ui.key("Escape")
    ui.settle(300)


def journey_details_with_an_example_picture(ui):
    ui.run_js("Store.benchSheetSel = 'map.thickness'")
    ui.settle(600)
    foot = ui.item("benchFoot")
    ex = ui.find(name="benchExample", within=foot)
    ui.check(ex is not None, "an example picture at the foot")
    txt = " ".join(ui.texts(within=foot))
    for w in ("Works on", "You give", "You get", "Needs", "Example result"):
        ui.check(w in txt, f"the opened row says {w}: {txt[:300]}")
    ui.shot("speed-details")
    ui.run_js("Store.benchSheetSel = 'strength'")
    ui.settle(500)
    txt = " ".join(ui.texts(within=ui.item("benchFoot")))
    ui.check("Strength module" in txt and ("MB" in txt or "GB" in txt), f"Needs names the module and its size: {txt[:400]}")
    ui.shot("speed-details-strength")


def journey_a_star_pins_a_row(ui):
    sh = sheet(ui)
    row = ui.item("sheet-mass", within=sh)
    ui.hover(row, 0.5, 0.5)
    ui.settle(200)
    star = ui.find(name="benchStar", within=row)
    ui.check(star is not None, "a star on the row under the pointer")
    ui.click(star)
    ui.wait_until(lambda: "mass" in (ui.js("Store.benchStars") or []), 3, "starred")
    ui.check("mass" in ui.js("Store._benchMem.stars"), "remembered (kept in this computer's settings)")
    col = ui.item("benchCol-check", within=sh)
    rows = [r for r in ui.find_all(within=col) if str(r.objectName()).startswith("sheet-")]
    ui.eq(str(rows[0].objectName()), "sheet-mass", "it leads its chapter")
    ui.shot("speed-starred")
    ui.key("Ctrl+B")
    ui.wait_until(lambda: ui.js("Store.benchOpen") is False, 3, "closed")
    ui.settle(300)
    ui.click("ribbonMore")
    ui.wait_until(lambda: ui.exists("ribbonStar-mass"), 3, "the starred row in the ribbon's More")
    ui.shot("speed-more")
    ui.click("ribbonStar-mass")
    ui.wait_until(lambda: (ui.js("Store.benchSel") or {}).get(ui.js("Store.benchChapter(Store.benchEntry('mass'))")) == "mass", 3, "it opens the row")
    ui.settle(300)


def journey_start_opens_the_right_starter(ui):
    ui.key("Ctrl+B")
    ui.wait_until(lambda: ui.js("Store.benchOpen") is True, 3, "the Bench sheet")
    e = entry(ui, "game")
    ui.check(e["state"] == "n/a" and e["start"], f"the game route does not apply here, and has a starter: {e.get('start')}")
    ui.run_js("Store.benchSheetSel = 'game'")
    ui.settle(400)
    ui.check(ui.exists("benchFootStart"), "Start in place of Run")
    ui.check(not ui.exists("benchFootRun"), "no Run")
    ui.shot("speed-start")
    ui.click("benchFootStart")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 5, "Home")
    ui.wait_until(lambda: "game asset" in str(ui.item("startText").property("text")), 5, "the composer holds the starter")
    ui.shot("speed-starter")
    ui.no_warnings()
