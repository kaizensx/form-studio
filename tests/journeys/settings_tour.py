"""Settings, page by page: the nav opens every page (the sheet names the page in front: pageTitle), each page has its
groups, General has its tiles and its list of engines, the search finds rows on every page, and Modules shows “Use in Form Studio” for what is installed. A picture of each page is kept
(settings-<page>-<dark|light>.png).

Environment (tests/test_ui_journeys.py test_settings_tour): FORM_APPEARANCE picks the appearance for the run."""
from _lib import open_sheet_wait

PAGES = (("general", "General"), ("chat", "Agents & models"), ("software", "Modules"), ("costs", "Costs"),
         ("apps", "Other apps"), ("appearance", "Appearance"), ("backups", "Backups"), ("updates", "Setup & Updates"), ("privacy", "Privacy"), ("advanced", "Advanced"))


def _row(ui, name, sid):
    for it in ui.find_all(name=name, shown=False):
        if it.property("sid") == sid:
            return it
    return None


def run(ui):
    theme = "dark" if ui.js("Theme.dark") else "light"
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ui.run_js("Store.openSettings('general')")
    open_sheet_wait(ui, "settings")
    ui.wait_until(lambda: ui.store.get("config") is not None and ui.store.get("software") is not None, 90, "the settings and the software list")
    card = ui.item("sheetCard")
    # the sheet draws its own head: the word over a bare nav, no title bar and no action bar while nothing is unsaved
    ui.eq(ui.item("settingsSheet").property("pageTitle"), "General", "General is in front")
    ui.check(not ui.exists("settingsSaveBar"), "no Save bar while nothing is changed")
    # General: what it is set up for as tiles with a switch, then every engine with its licence, size and state
    ui.wait_until(lambda: ui.exists("capCard_core") and len(ui.find_all(name="engineRow")) > 0, 30, "the tiles and the engines")
    engines = {r.property("sid") for r in ui.find_all(name="engineRow", shown=False)}
    ui.check("kernel" in engines and "data" not in engines, f"the kernel is an engine, the project folder is not: {sorted(engines)[:6]}")
    group = {i: g["id"] for g in ui.js("Store.software.groups") for i in g["items"]}
    ui.check(not any(group.get(e) in ("ai", "agents") for e in engines), "agents are not listed with the engines")
    ui.check({"fea", "robot.mujoco", "kicad", "freerouting"} <= engines, f"FEA, MuJoCo, KiCad and Freerouting are engines: {sorted(engines)}")
    # a row says it in a few words: the module's name, its size as a number, a program as your copy; licences are
    # under Settings › About › Licences, never on a row
    meta = {r.property("sid"): " ".join(ui.texts(r)) for r in ui.find_all(name="engineRow", shown=False)}
    size = ui.js("Store.softwareItem('fea').module.size")
    ui.check(meta["fea"].startswith("Strength module") and size and size in meta["fea"], f"the FEA row: {meta['fea']}")
    ui.check("LGPL" not in meta["fea"].split("Size:")[0], f"no licence on the row: {meta['fea']}")
    # a program installs its tested version from the mirror: its row shows that download's size (the lock's number)
    ksize = ui.js("Store.softwareItem('kicad').module.size")
    from form.modules import lock
    if lock.app_available("kicad"):                 # macOS and Windows: KiCad's own release, pinned in the lock
        ui.check(bool(ksize) and ksize in meta["kicad"], f"the Board module's row shows its pinned size: {meta['kicad']}")
    else:                                           # Linux: upstream publishes no file to pin; no size is claimed
        ui.check(not ksize and " MB" not in meta["kicad"], f"no pinned copy, no size on the Board module's row: {meta['kicad']}")
    # the mesh generators stand in the same list with their switch (off until turned on; a switch sends nothing)
    gens = ui.wait_until(lambda: ui.find_all(name="generatorUse", shown=False), 10, "the mesh generators' switches")
    ui.check("trellis2" in {g.property("sid") for g in gens}, f"TRELLIS is listed: {[g.property('sid') for g in gens]}")
    ui.check(all(g.property("checked") is False for g in gens), "every mesh generator is off to begin with")

    def on():
        return next(p["enabled"] for p in ui.api("/generate/providers")["providers"] if p["id"] == "trellis2")
    ui.scroll_to(next(g for g in gens if g.property("sid") == "trellis2"))
    ui.click(next(g for g in ui.find_all(name="generatorUse") if g.property("sid") == "trellis2"))
    ui.wait_until(lambda: on() is True, 5, "the switch to turn TRELLIS on")
    ui.settle(300)
    ui.shot(f"settings-general-engines-{theme}")
    ui.click(next(g for g in ui.find_all(name="generatorUse") if g.property("sid") == "trellis2"))
    ui.wait_until(lambda: on() is False, 5, "and off again")
    pane = ui.item("settingsScroll")
    pane.setProperty("contentY", 0)
    ui.settle(400)
    ui.shot(f"settings-general-top-{theme}")
    # Reduce Motion (Appearance): the person's own switch; it takes effect at once and movement is dropped (Theme.move returns 0)
    ui.click("settingsNav_appearance")
    ui.wait_until(lambda: ui.exists("reduceMotionToggle"), 5, "the Appearance page")
    ui.eq(ui.js("Theme.reduced"), False, "motion is on to begin with")
    ui.scroll_to("reduceMotionToggle")
    ui.click("reduceMotionToggle")
    ui.wait_until(lambda: ui.js("Theme.reduced") is True and ui.js("Theme.move(200)") == 0, 5, "Reduce Motion to be on")
    ui.shot(f"settings-reduce-motion-{theme}")
    ui.click("reduceMotionToggle")
    ui.wait_until(lambda: ui.js("Theme.reduced") is False and ui.js("Theme.move(200)") == 200, 5, "Reduce Motion to be off again")
    printing = ui.js("Store.printOn") is True
    for value, text in PAGES + ((("printer", "Printing"),) if printing else ()):
        ui.click("settingsNav_" + value)
        ui.wait_until(lambda: ui.item("settingsSheet").property("pageTitle") == text, 5, f"the {text} page")
        ui.settle(500)
        ui.shot(f"settings-{value}-{theme}")
    ui.eq("Printing" in ui.texts(card), printing, "the Printing page is there only with 3D printing on")

    # the rail keeps its place while a long page scrolls
    ui.click("settingsNav_software")
    # Modules is made over several frames (an asynchronous Loader): its rows exist before the page is placed, so wait
    # for the page itself, on screen and longer than the view, before turning the wheel over it
    scroll = ui.item("settingsScroll")
    ui.wait_until(lambda: (lambda r: r is not None and r.isVisible())(_row(ui, "moduleRow", "kernel"))
                  and scroll.property("contentHeight") > scroll.property("height") + 400, 30, "the module rows")
    y0 = ui.item("settingsNav_general").mapToScene(ui.item("settingsNav_general").position()).y()
    ui.wheel(scroll, -720)
    ui.wait_until(lambda: scroll.property("contentY") > 100, 5, "the page to scroll")     # a wheel turn glides
    ui.settle(300)
    ui.eq(ui.item("settingsNav_general").mapToScene(ui.item("settingsNav_general").position()).y(), y0, "the rail did not move")

    # installed and used are two things: the kernel has no switch, an optional engine that is installed has one
    ui.check(_row(ui, "moduleUse", "kernel") is None or not _row(ui, "moduleUse", "kernel").isVisible(), "the kernel has no switch")
    rows = ui.js("Store.software.software")
    printing = ui.js("Store.printOn")

    def use_of(r):                       # a module's switch is on its Modules row; an app's on its card below
        return _row(ui, "moduleUse" if r.get("module") else "softwareUse", r["id"])
    shown = [r for r in rows if r.get("use") and not (r.get("module") and r["module"]["group"] == "slicing" and not printing
                                                     and r["status"] != "ok")]
    switched = [r for r in shown if r["status"] == "ok" and r.get("module")]
    for r in shown:
        sw = use_of(r)
        if r["status"] == "ok":
            ui.check(sw is not None and sw.isVisible(), f"{r['id']} has a Use switch on its row")
        elif r.get("module"):            # a module row keeps its switch, hidden until the module is installed
            ui.check(sw is not None and not sw.isVisible(), f"{r['id']}: the switch shows only once it is installed")
        else:                            # an app's card makes its Use panel only once the app is found (SetupList.hasUse)
            ui.check(sw is None or not sw.isVisible(), f"{r['id']}: the switch shows only once it is installed")
    if switched:
        r = switched[0]
        sw = use_of(r)
        ui.scroll_to(sw)
        ui.settle(300)
        ui.shot(f"settings-use-on-{theme}")
        ui.click(sw)
        sec, key = r["use"]["key"].split(".", 1)
        ui.wait_until(lambda: ui.api("/config") and [x for x in ui.api("/config")["settings"] if x["key"] == r["use"]["key"]][0]["value"] is (not r["use"]["on"]),
                      15, "the switch to be written")
        ui.wait_until(lambda: ui.js(f"Store.softwareItem({r['id']!r}).use.on") is (not r["use"]["on"]), 60, "the software list to follow")
        ui.eq(ui.js(f"Store.softwareItem({r['id']!r}).status"), "ok", "it is still installed")
        ui.settle(400)
        ui.shot(f"settings-use-off-{theme}")
        ui.click(use_of(r))
        ui.wait_until(lambda: ui.js(f"Store.softwareItem({r['id']!r}).use.on") is r["use"]["on"], 60, "the switch back")
    ui.settle(300)

    # search finds rows on every page
    ui.click("settingsSearch")
    ui.type("spending cap")
    ui.wait_until(lambda: ui.sees("Spending cap per message"), 5, "the search to find a row of another page")
    ui.eq(ui.item("settingsSheet").property("pageTitle"), "Search", "the page says it is a search")
    ui.expect("Search", within=ui.item("settingsScroll"))
    ui.settle(300)
    ui.shot(f"settings-search-{theme}")
    ui.click("settingsNav_updates")
    ui.wait_until(lambda: ui.item("settingsSheet").property("pageTitle") == "Setup & Updates", 5, "a page to end the search")
    ui.key("Escape")
