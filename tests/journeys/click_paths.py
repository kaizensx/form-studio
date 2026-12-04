"""Click paths that ended nowhere or said the wrong thing (the 1.0.4 click-path audit), each walked as a person would.

run: every Settings page found by name in the palette; a changed setting is not dropped by Esc (Save or Discard, or a
second Esc that says it); "Check for updates" with checks off says where to turn them on and opens that page; turning
3D printing on while an install runs says so; on a 3D model the palette offers no print tools; the window menu has
"Show me around"; the first-run launcher opened over Home reads what is installed itself (never "Checking…" forever)
and keyboard shortcuts do not change the screen under it.

update_waits: "Update now" while a module install runs is held and says why; with the install over it runs.

Environment the test suite sets (test_click_paths): a studio.toml with [updates] check = false and FORM_NO_UPDATE_CHECK
cleared for run; FORM_FAKE_LATEST and FORM_INSTALL_FAKE for update_waits."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import close_sheet_esc, make, open_sheet_wait, sheet  # noqa: E402

DATA = "fresh"
PALETTE = ("(function(){var p=null;(function f(x){if(p||!x)return;if(x.objectName==='palette'){p=x;return}"
           "var k=x.children||[];for(var i=0;i<k.length;i++)f(k[i])})(win.contentItem);return p})()")
SETTINGS = ("(function(){var w=null;(function f(x){if(w||!x)return;if(x.objectName==='settingsSheet'){w=x;return}"
            "var k=x.children||[];for(var i=0;i<k.length;i++)f(k[i])})(win.contentItem);return w})()")


def listed(ui, q):
    """The palette's rows for these words (the palette stays open)."""
    ui.item("palette").setProperty("query", "")
    ui.settle(80)
    ui.type(q)
    ui.settle(400)
    return [r["text"] for r in ui.js(PALETTE + ".listed")]


def palette(ui):
    ui.key("Ctrl+K")
    ui.wait_until(lambda: ui.store.get("paletteOpen") is True, 3, "the palette")


def close_palette(ui):
    ui.key("Escape")
    ui.wait_until(lambda: ui.store.get("paletteOpen") is False, 3, "the palette to close")
    ui.settle(150)


def flip(ui, key):
    """What a row's switch does on a page that waits for Save (SettingsRows: setEdit)."""
    ui.run_js("var st=%s; var r=Store.config.settings.filter(function(r){return r.key===%r})[0]; st.setEdit(r, !r.value)" % (SETTINGS, key))
    ui.settle(300)


def stored(ui, key):
    return [r["value"] for r in ui.api("/config")["settings"] if r["key"] == key][0]


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ui.idle(800)

    # ── every Settings page by its name, from the palette ──
    palette(ui)
    for q, page in (("privacy", "Privacy"), ("modules", "Modules"), ("backups", "Backups"), ("appearance", "Appearance"),
                    ("costs", "Costs"), ("other apps", "Other apps"), ("advanced", "Advanced"), ("setup & updates", "Setup & Updates"),
                    ("agents", "Agents & models")):
        rows = listed(ui, q)
        ui.check("Settings: " + page in rows, f"{q!r} finds Settings: {page}: {rows[:6]}")
    listed(ui, "privacy")
    ui.key("Return")
    open_sheet_wait(ui, "settings")
    ui.eq(ui.js(SETTINGS + ".tab"), "privacy", "the command opens its page")
    close_sheet_esc(ui)

    # ── Settings: a change not saved is never dropped by Esc without a word ──
    ui.key("Ctrl+,")
    ui.wait_until(lambda: ui.js("!!Store.sheet && Store.sheet.kind==='settings' && !!Store.config"), 10, "Settings")
    ui.settle(500)
    key = "refine.enabled"
    before = stored(ui, key)
    flip(ui, key)
    ui.eq(ui.js(SETTINGS + ".dirty"), 1, "one change waits for Save")
    ui.key("Escape")
    ui.settle(400)
    ui.eq(sheet(ui), "settings", "Esc with a change not saved keeps Settings open")
    ui.expect("1 change not saved. Save before closing?")
    ui.shot("click-paths-settings-unsaved")
    ui.click("settingsRevert")                       # "Discard and close"
    ui.wait_until(lambda: sheet(ui) is None, 4, "Discard and close")
    ui.eq(stored(ui, key), before, "discarded: the stored value is unchanged")
    # a click beside the sheet asks the same; Save and close keeps the change
    ui.key("Ctrl+,")
    ui.wait_until(lambda: ui.js("!!Store.sheet && Store.sheet.kind==='settings'"), 10, "Settings again")
    ui.settle(500)
    ui.eq(ui.js(SETTINGS + ".dirty"), 0, "nothing left over from before")
    flip(ui, key)
    ui.run_js("Store.closeSheet()")                  # what the scrim and the X do
    ui.settle(300)
    ui.eq(sheet(ui), "settings", "the X or a click beside it asks too")
    ui.click("settingsSave")                         # "Save and close"
    ui.wait_until(lambda: sheet(ui) is None, 6, "Save and close")
    ui.eq(stored(ui, key), not before, "saved")
    # a second Esc closes, and says what was not saved
    ui.key("Ctrl+,")
    ui.wait_until(lambda: ui.js("!!Store.sheet && Store.sheet.kind==='settings'"), 10, "Settings a third time")
    ui.settle(500)
    flip(ui, key)
    t0 = ui.js("Store._toastId")
    ui.key("Escape"); ui.settle(250)
    ui.key("Escape")
    ui.wait_until(lambda: sheet(ui) is None, 4, "the second Esc to close")
    ui.check(any(t["msg"] == "1 change not saved" for t in ui.store.get("toasts")) and ui.js("Store._toastId") > t0,
             f"it says the change was not saved: {ui.store.get('toasts')}")
    ui.eq(stored(ui, key), not before, "the unsaved flip back was not written")
    ui.run_js("Store.toasts = []")

    # ── Check for updates with checks turned off in studio.toml: where to turn them on, and that page ──
    palette(ui)
    listed(ui, "check for updates")
    ui.key("Return")
    ui.wait_until(lambda: any(t["msg"] == "Update checks are off" for t in ui.store.get("toasts")), 15, "the update checks are off line")
    hint = [t["hint"] for t in ui.store.get("toasts") if t["msg"] == "Update checks are off"][0]
    ui.eq(hint, "Turn them on in Settings › Setup & Updates.", "the app's words, not a config key")
    open_sheet_wait(ui, "settings")
    ui.eq(ui.js(SETTINGS + ".tab"), "updates", "the page with the switch opens")
    close_sheet_esc(ui)
    ui.run_js("Store.toasts = []")

    # ── turning a capability on while an install runs (the palette's and the first run's "Turn 3D printing on" call
    #    Store.setCap; Settings' tiles are off then): said, and nothing half done ──
    ui.run_js("Store.loadCaps()")
    ui.wait_until(lambda: ui.js("!!Store.caps"), 30, "what Form Studio is set up for")
    cap = ui.js("(function(){var c=Store.caps.capabilities.filter(function(c){return Store.caps.chosen.indexOf(c.id)<0 && c.install.length})[0];return c?c.id:''})()")
    ui.check(cap, "a capability that is off and installs something")
    ui.run_js("Store.installStarting = 'parts'")      # an install on its way (Store.installing)
    ui.run_js("Store.setCap(%r, true)" % cap)
    ui.wait_until(lambda: any(t["msg"] == "An install is running" for t in ui.store.get("toasts")), 5, "the install-is-running line")
    ui.settle(1500)
    ui.check(cap not in ui.api("/capabilities")["chosen"], f"{cap} stays off until it can install what it needs")
    ui.run_js("Store.installStarting = ''; Store.toasts = []")

    # ── a 3D model with printing off: no print tools in the palette ──
    make(ui, "enclosure", "Box")
    ui.check(ui.js("Store.printUi") is False, "a model, printing off")
    palette(ui)
    for q in ("print orientation", "simulate the print", "sliced layers"):
        rows = listed(ui, q)
        ui.check(not any(r in ("Find a print orientation", "Simulate the print", "Show the sliced layers") for r in rows),
                 f"{q!r}: no print tool on a 3D model with printing off: {rows[:6]}")
    close_palette(ui)
    # the window's own menu brings the tour back (the first run's Skip says where)
    ui.click("titleMenu")
    ui.expect("Show me around")
    ui.key("Escape")
    ui.settle(300)
    ui.run_js("Store.home()")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 20, "Home")
    ui.settle(500)

    # ── the first-run launcher opened over Home (a required item missing, Store.bootSetup): it reads what is
    #    installed itself, and the keys do not change the screen under it ──
    ui.run_js("Store.software = null")
    ui.run_js("Store.welcome = true")
    b = ui.wait_until(lambda: ui.find(name="welcomePrimary"), 10, "the launcher")
    ui.wait_until(lambda: b.property("text") == "Continue" and not b.property("busy"), 90, "the launcher to read what is installed")
    ui.check(ui.js("!!Store.software"), "the software check ran when the launcher opened")
    ui.key("Ctrl+K"); ui.settle(300)
    ui.check(ui.store.get("paletteOpen") is False, "Ctrl+K does not open the palette under the launcher")
    ui.key("Ctrl+N"); ui.settle(600)
    ui.eq(ui.store.get("screen"), "home", "Ctrl+N does not start a design under the launcher")
    ui.shot("click-paths-launcher-over-home")
    ui.click_text("Skip setup")
    ui.wait_until(lambda: ui.store.get("welcome") is False, 5, "the launcher to close")


def update_waits(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ui.run_js("Store.checkUpdates(true)")
    ui.wait_until(lambda: ui.js("!!Store.update && Store.update.available"), 20, "the pretended release")
    if ui.js("Store.update.kind") == "packaged":
        return                                      # a packaged app downloads; no upgrade command to hold
    ui.run_js("Store.installStarting = 'parts'")    # a module install on its way
    ui.run_js("Store.updateHidden = false; Store.openSheet('update')")
    open_sheet_wait(ui, "update")
    b = ui.item("updatePrimary")
    ui.eq(b.property("enabled"), False, "Update now waits while an install runs")
    ui.expect("An install is running. Update now waits until it ends.")
    ui.shot("click-paths-update-waits")
    ui.run_js("Store.installUpdate()")              # what Return does (accept)
    ui.settle(300)
    ui.check(not ui.js("Store.updateJob"), "nothing started")
    ui.check(any(t["msg"] == "An install is running" for t in ui.store.get("toasts")), "and it says why")
    ui.run_js("Store.installStarting = ''")
    ui.wait_until(lambda: b.property("enabled") is True, 3, "Update now to come back")
    ui.click("updatePrimary")
    ui.wait_until(lambda: ui.js("Store.updateJob && Store.updateJob.state !== 'running'"), 60, "the (simulated) upgrade")
    ui.eq(ui.js("Store.updateJob.state"), "done", "with the install over it runs")
