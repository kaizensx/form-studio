"""Settings search and links to an exact row. The search finds settings, modules, agents, groups and actions; a result
names its page and group, and opening it (a click, or Return for the first) shows that page scrolled to the row, the
row's detail open and the row lit for a moment. Every "Settings › X" in the app opens X: Store.openSettings(page,
anchor) scrolls to a row, Store.settingsLink reads a sentence (old page names too), and a toast that names a place in
Settings has an Open that goes there. Pictures: settings-search-<dark|light>.png and settings-jump-<…>.png.

Environment (tests/test_ui_journeys.py test_settings_search): FORM_APPEARANCE picks the appearance."""
from _lib import open_sheet_wait


def title(ui):
    return ui.item("settingsSheet").property("pageTitle")


def results(ui):
    return [r for r in ui.find_all(name="searchResult") if r.isVisible()]


def search(ui, text):
    f = ui.item("settingsSearch")
    ui.click(f)
    ui.key("Ctrl+A")
    ui.key("Backspace")
    ui.type(text)
    ui.wait_until(lambda: title(ui) == "Search", 5, "the search to show")
    ui.settle(200)


def landed(ui, anchor):
    """The row the jump went to: lit, inside the view."""
    fl = ui.item("settingsFlash")
    ui.wait_until(lambda: fl.property("visible") and fl.property("target") is not None
                  and fl.property("target").property("settingsAnchor") == anchor, 5, f"the row {anchor} to light")
    pane = ui.item("settingsScroll")
    t = fl.property("target")

    def seen():
        y = t.mapToItem(pane, t.boundingRect().topLeft()).y()
        return 0 <= y <= pane.height() - 20
    ui.wait_until(seen, 3, f"{anchor} to be in view")
    return t


def run(ui):
    theme = "dark" if ui.js("Theme.dark") else "light"
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ui.run_js("Store.openSettings('general')")
    open_sheet_wait(ui, "settings")
    ui.wait_until(lambda: ui.store.get("config") is not None and ui.store.get("software") is not None, 90, "the settings and the software list")

    # a setting by what it does: its page and group are named, its value shown
    search(ui, "spending cap")
    ui.wait_until(lambda: ui.sees("Spending cap per message"), 5, "the row of another page")
    first = results(ui)[0]
    ui.eq(first.property("anchor"), "chat.budget_usd_per_message", "the setting comes first")
    ui.check(any("Agents" in t and "What agents may do" in t for t in ui.texts(first)), f"its page and group: {ui.texts(first)}")
    ui.settle(300)
    ui.shot(f"settings-search-{theme}")
    ui.key("Return")                                         # Return opens the first result
    ui.wait_until(lambda: title(ui) == "Agents", 5, "the Agents page")
    landed(ui, "chat.budget_usd_per_message")
    ui.settle(200)
    ui.shot(f"settings-jump-setting-{theme}")

    # a module by its name: Modules, its row open
    search(ui, "board")
    r = ui.wait_until(lambda: next((x for x in results(ui) if x.property("anchor") == "sw:kicad"), None), 5, "the Board module")
    ui.click(r)
    ui.wait_until(lambda: title(ui) == "Modules", 5, "the Modules page")
    row = landed(ui, "sw:kicad")
    ui.check(row.property("open") is True, "the row's detail is open")
    ui.settle(300)
    ui.shot(f"settings-jump-module-{theme}")

    # an action, an agent, a group
    for words, anchor, page in (("back up now", "act:backup-now", "Backups"), ("test agent", "agent:", "Agents"),
                                ("proxy", "network.proxy", "Updates & network"), ("mesh generators", "group:generators", "Modules")):
        search(ui, words)
        hit = ui.wait_until(lambda: next((x for x in results(ui) if x.property("anchor") == anchor or anchor.endswith(":") and x.property("anchor").startswith(anchor)), None),
                            5, f"{anchor} for “{words}”")
        got = hit.property("anchor")
        ui.click(hit)
        ui.wait_until(lambda: title(ui) == page, 5, f"the {page} page")
        landed(ui, got)
    # nothing found says so in a sentence
    search(ui, "zzqx")
    ui.check(not results(ui) and ui.sees("Nothing in Settings matches “zzqx”", ui.item("settingsScroll")) or
             any("Nothing in Settings matches" in t for t in ui.texts(ui.item("settingsScroll"))), "an empty search says so")
    ui.click("settingsNav_general")

    # links: a page and a row; older page ids and names
    ui.run_js("Store.openSettings('apps', 'cad.openscad')")
    ui.wait_until(lambda: title(ui) == "Modules", 5, "the old Other apps link to open Modules")
    ui.run_js("Store.openSettings('advanced', 'act:copy-path')")
    ui.wait_until(lambda: title(ui) == "About", 5, "the old Advanced link to open About")
    landed(ui, "act:copy-path")
    link = ui.js("Store.settingsLink('Turn on Settings › Printing › Slice designs made for printing, or set it in studio.toml.')")
    ui.eq((link["tab"], link["anchor"]), ("printer", "slicer.enabled"), "a hint names a page and a row (Printing opens General while it is off)")
    link = ui.js("Store.settingsLink('Raise it in Settings › Agents & models › Spending cap per message.')")
    ui.eq((link["tab"], link["anchor"]), ("chat", "chat.budget_usd_per_message"), "an old page name still points at the row")
    ui.eq(ui.js("Store.settingsLink('Nothing about settings here')"), None, "no link where nothing is named")

    # a toast that names a place has Open, and Open goes there
    ui.run_js("Store.openSheet(null)")
    ui.settle(300)
    ui.run_js("Store.toast('Meshy is off', 'Turn it on in Settings › Modules › Mesh generators.')")
    btn = ui.wait_until(lambda: next((b for b in ui.find_all(name="toastOpen") if b.isVisible()), None), 5, "the toast's Open")
    ui.check("Settings › Modules" in btn.property("text"), f"it names the page: {btn.property('text')}")
    ui.settle(300)
    ui.shot(f"settings-toast-link-{theme}")
    ui.click(btn)
    open_sheet_wait(ui, "settings")
    ui.wait_until(lambda: title(ui) == "Modules", 5, "Modules from the toast")
    landed(ui, "group:generators")
    ui.key("Escape")
