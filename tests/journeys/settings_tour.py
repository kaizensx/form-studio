"""Settings, page by page (docs/plans/2026-12-04-settings-redesign.md): the rail opens every page (the sheet names the
page in front: pageTitle), each thing has one home (no engine list on General, no agent on Modules, no Advanced), the
rows that have a state share one grammar (a Tag, one action, the rest behind the chevron), a mesh generator takes its
key on its own row and turns on there, "Use in Form Studio" sits in an installed module's detail, older page ids open
the page that now holds what they meant, and the rail keeps its place while a long page scrolls. Every page is
pictured top to bottom (settings-<page>-<nn>-<dark|light>.png).

Environment (tests/test_ui_journeys.py test_settings_tour): FORM_APPEARANCE picks the appearance for the run."""
from _lib import open_sheet_wait

PAGES = (("general", "General"), ("chat", "Agents"), ("software", "Modules"), ("costs", "Costs"),
         ("appearance", "Appearance"), ("backups", "Backups"), ("updates", "Updates & network"), ("privacy", "Privacy"),
         ("about", "About"))


def _row(ui, name, sid):
    for it in ui.find_all(name=name, shown=False):
        if it.property("sid") == sid:
            return it
    return None


def title(ui):
    return ui.item("settingsSheet").property("pageTitle")


def pictures(ui, value, theme, most=8):
    """The page from its top to its end, one view at a time."""
    pane = ui.item("settingsScroll")
    pane.setProperty("contentY", 0)
    ui.settle(500)
    n, y = 0, 0.0
    while True:
        ui.shot(f"settings-{value}-{n:02d}-{theme}")
        n += 1
        end = max(0.0, float(pane.property("contentHeight")) - float(pane.property("height")))
        if y >= end - 1 or n >= most:
            break
        y = min(end, y + float(pane.property("height")) - 80)
        pane.setProperty("contentY", y)
        ui.settle(350)
    pane.setProperty("contentY", 0)
    ui.settle(200)
    return n


def run(ui):
    theme = "dark" if ui.js("Theme.dark") else "light"
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ui.run_js("Store.openSettings('general')")
    open_sheet_wait(ui, "settings")
    ui.wait_until(lambda: ui.store.get("config") is not None and ui.store.get("software") is not None, 90, "the settings and the software list")
    card = ui.item("sheetCard")
    # the sheet draws its own head: the word over a bare nav, no title bar and no action bar while nothing is unsaved
    ui.eq(title(ui), "General", "General is in front")
    ui.check(not ui.exists("settingsSaveBar"), "no Save bar while nothing is changed")
    # the rail: ten pages at most, in the order of the plan; no Advanced, no Other apps, no Setup & Updates
    names = [t for t in ui.texts(ui.item("settingsNav")) if t and not t.isdigit()]
    for gone in ("Advanced", "Other apps", "Setup & Updates", "Agents & models"):
        ui.check(gone not in names, f"no page called {gone}: {names}")
    want = [t for _, t in PAGES]
    ui.eq([n for n in names if n in want + ["Printing"]][:3], ["General", "Agents", "Modules"], "General, Agents, Modules lead the rail")
    # General: the tiles, refinement and the designs; the engines are on Modules only
    ui.wait_until(lambda: ui.exists("capCard_core"), 30, "the tiles")
    ui.check(ui.find(name="moduleRow") is None and ui.find(name="generatorRow") is None, "General lists no engine, module or generator")
    ui.check(ui.find(name="capToggle_core") is None or not ui.find(name="capToggle_core").isVisible(), "Parametric CAD has no switch: it is always on")
    ui.check(ui.sees("Always on", ui.item("capCard_core")), "it says Always on")

    # Reduce Motion (Appearance): the person's own switch; it takes effect at once and movement is dropped (Theme.move returns 0)
    ui.click("settingsNav_appearance")
    ui.wait_until(lambda: ui.exists("reduceMotionToggle"), 5, "the Appearance page")
    ui.eq(ui.js("Theme.reduced"), False, "motion is on to begin with")
    ui.scroll_to("reduceMotionToggle")
    ui.click("reduceMotionToggle")
    ui.wait_until(lambda: ui.js("Theme.reduced") is True and ui.js("Theme.move(200)") == 0, 5, "Reduce Motion to be on")
    ui.click("reduceMotionToggle")
    ui.wait_until(lambda: ui.js("Theme.reduced") is False and ui.js("Theme.move(200)") == 200, 5, "Reduce Motion to be off again")

    # every page from the rail, pictured top to bottom
    printing = ui.js("Store.printOn") is True
    for value, text in PAGES + ((("printer", "Printing"),) if printing else ()):
        ui.click("settingsNav_" + value)
        ui.wait_until(lambda: title(ui) == text, 5, f"the {text} page")
        if value == "software":
            ui.wait_until(lambda: _row(ui, "moduleRow", "kernel") is not None, 30, "the module rows")
        ui.settle(700)
        pictures(ui, value, theme)
    ui.eq("Printing" in ui.texts(card), printing, "the Printing page is there only with 3D printing on")

    # older page ids open the page that holds what they meant: links written before keep working
    for old, now in (("apps", "Modules"), ("engines", "Modules"), ("advanced", "About"), ("agents", "Agents")):
        ui.run_js(f"Store.openSettings('{old}')")
        ui.wait_until(lambda: title(ui) == now, 5, f"Store.openSettings('{old}') to open {now}")

    # Modules: one home for everything installable that is not an agent
    ui.click("settingsNav_software")
    scroll = ui.item("settingsScroll")
    ui.wait_until(lambda: (lambda r: r is not None and r.isVisible())(_row(ui, "moduleRow", "kernel"))
                  and scroll.property("contentHeight") > scroll.property("height") + 400, 30, "the module rows")
    rows = ui.js("Store.software.software")
    group = {r["id"]: r["group"] for r in rows}
    shown = {r.property("sid") for r in ui.find_all(name="moduleRow", shown=False)}
    ui.check(not any(group.get(s) in ("ai", "agents") for s in shown), f"no agent on Modules: {sorted(shown)}")
    ui.check({"fea", "kicad", "freerouting"} <= shown, f"FEA, the Board and Routing modules are rows: {sorted(shown)}")
    ui.check("data" not in shown, "the project folder is not a module")
    ui.eq(ui.find(name="softwareRow") is None, True, "the old cards are gone from Settings")
    # one grammar: a row's state is a Tag in its own column; Install only where something can be installed
    for r in rows:
        if r["id"] not in shown:
            continue
        tag = _row(ui, "rowState", r["id"])
        ui.check(tag is not None and tag.property("text"), f"{r['id']} says where it stands")
        inst = _row(ui, "moduleInstall", r["id"])
        ui.check(bool(inst and inst.isVisible()) == (bool(r["installable"]) and r["state"] in ("missing", "update")),
                 f"{r['id']}: Install shows exactly when it can be installed ({r['state']})")
    # the rail keeps its place while a long page scrolls
    y0 = ui.item("settingsNav_general").mapToScene(ui.item("settingsNav_general").position()).y()
    ui.wheel(scroll, -720)
    ui.wait_until(lambda: scroll.property("contentY") > 100, 5, "the page to scroll")     # a wheel turn glides
    ui.settle(300)
    ui.eq(ui.item("settingsNav_general").mapToScene(ui.item("settingsNav_general").position()).y(), y0, "the rail did not move")

    # installed and used are two things: an installed module's switch is in its detail, labelled
    switched = [r for r in rows if r["id"] in shown and r.get("use") and r["state"] in ("installed", "own")]
    if switched:
        r = switched[0]
        more = _row(ui, "moduleMore", r["id"])
        ui.scroll_to(more)
        ui.click(more)
        sw = ui.wait_until(lambda: (lambda s: s if s is not None and s.isVisible() else None)(_row(ui, "moduleUse", r["id"])), 5, "the Use switch in the detail")
        ui.check(ui.sees("Use in Form Studio", _row(ui, "moduleUsePanel", r["id"])), "the switch is labelled")
        ui.settle(300)
        ui.shot(f"settings-use-on-{theme}")
        ui.click(sw)
        ui.wait_until(lambda: ui.js(f"Store.softwareItem({r['id']!r}).use.on") is (not r["use"]["on"]), 60, "the software list to follow")
        ui.eq(ui.js(f"Store.softwareItem({r['id']!r}).status"), "ok", "it is still installed")
        ui.wait_until(lambda: _row(ui, "rowState", r["id"]).property("text") == ("Switched off" if r["use"]["on"] else "Installed" if r["state"] == "installed" else "Your copy"),
                      10, "the row's Tag to follow")
        ui.settle(400)
        ui.shot(f"settings-use-off-{theme}")
        ui.click(_row(ui, "moduleUse", r["id"]))
        ui.wait_until(lambda: ui.js(f"Store.softwareItem({r['id']!r}).use.on") is r["use"]["on"], 60, "the switch back")
        ui.click(_row(ui, "moduleMore", r["id"]))

    # a mesh generator: its key on its own row, then its switch, then the key removed again
    gen = ui.wait_until(lambda: _row(ui, "generatorRow", "meshy"), 10, "the Meshy row")
    ui.eq(_row(ui, "rowState", "meshy").property("text"), "Needs a key", "Meshy needs a key first")
    add = _row(ui, "generatorAddKey", "meshy")
    ui.scroll_to(add)
    ui.click(add)
    ui.click(_row(ui, "generatorKeyField", "meshy") or next(f for f in ui.find_all(name="generatorKeyField") if f.isVisible()))
    ui.type("msy-test-key")
    ui.click(next(b for b in ui.find_all(name="generatorSaveKey") if b.isVisible()))
    ui.wait_until(lambda: (lambda t: t is not None and t.property("text") == "Off")(_row(ui, "rowState", "meshy")), 10, "Meshy to have its key")
    ui.check(not any("msy-test-key" in t for t in ui.texts()), "the key is never shown")
    ui.click(_row(ui, "generatorMore", "meshy"))

    def on():
        return next(p["enabled"] for p in ui.api("/generate/providers")["providers"] if p["id"] == "meshy")
    use = ui.wait_until(lambda: (lambda s: s if s is not None and s.isVisible() else None)(_row(ui, "generatorUse", "meshy")), 5, "its switch")
    ui.scroll_to(use)
    ui.click(use)
    ui.wait_until(lambda: on() is True, 5, "the switch to turn Meshy on")
    ui.wait_until(lambda: _row(ui, "rowState", "meshy").property("text") in ("On", "Cannot run here"), 10, "the Tag to say so")
    ui.settle(300)
    ui.shot(f"settings-generator-{theme}")
    ui.click(_row(ui, "generatorUse", "meshy"))
    ui.wait_until(lambda: on() is False, 5, "and off again")
    ui.click(_row(ui, "generatorClearKey", "meshy"))
    ui.wait_until(lambda: _row(ui, "rowState", "meshy").property("text") == "Needs a key", 10, "the key removed")
    del gen

    # the filter: Updates shows only what has an update, and says so when there is none
    ui.settle(1500)                                   # the rows read again after the key went
    ui.eq(len(ui.find_all(name="modulesPanel", shown=False)), 1, "one Modules page, however often it was opened")
    seg = ui.item("modulesShow")
    pane = ui.item("settingsScroll")

    def at_top():
        if float(pane.property("contentY")) > 0.5:
            pane.setProperty("contentY", 0)
            return False
        y = seg.mapToItem(pane, seg.boundingRect().topLeft()).y()
        return 0 <= y <= pane.height() - 40
    ui.wait_until(at_top, 5, "the filter in view")
    ui.settle(300)
    ui.click(next(t for t in ui.find_all(text="Updates", within=seg, shown=False)))
    ui.wait_until(lambda: ui.item("modulesPanel").property("showing") == "updates", 5, "the Updates filter")
    ups = [r["id"] for r in rows if r["state"] == "update" and r["id"] in shown]
    ui.eq(sorted(r.property("sid") for r in ui.find_all(name="moduleRow")), sorted(ups), "only rows with an update")
    if not ups:
        ui.check(ui.find(name="modulesNone").isVisible(), "an empty filter says so in one line")
    ui.click(next(t for t in ui.find_all(text="All", within=seg, shown=False)))
    ui.settle(300)
    ui.key("Escape")
