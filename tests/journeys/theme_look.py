"""Wave W, the theme: Settings › Appearance › Theme. Three colours make the whole bench (a preset, then a colour typed
as hex), every contrast the theme reaches is listed against what it needs and all pass; High contrast in the dark and
in the light, with solid panes; Standard gives back the bench exactly. Pictures for the crops: theme-*.png."""
from _lib import make, open_sheet_wait

DATA = "fresh"
S = {}


def tokens(ui):
    return ui.js("JSON.stringify([String(Theme.plate), String(Theme.ink), String(Theme.datum), Theme.dark, Theme.blur])")


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    S["pid"] = make(ui, "storage_box", "Theme box")
    ui.settle(800)
    S["standard"] = tokens(ui)
    ui.eq(ui.js("Theme.look"), "standard", "the standard look to start")


def journey_three_colours(ui):
    ui.run_js("Store.openSettings('appearance')")
    open_sheet_wait(ui, "settings")
    ui.wait_until(lambda: ui.exists("themeLook"), 10, "the theme section")
    ui.scroll_to(ui.item("themeLook"), 0.5)
    ui.settle(300)
    ui.shot("theme-standard-settings")
    ui.click_text("Three colours", within=ui.item("lookSeg"))
    ui.wait_until(lambda: ui.js("Theme.look") == "seeds", 5, "three colours")
    ui.wait_until(lambda: ui.exists("lookPreset_Workshop"), 5, "the presets")
    ui.click("lookPreset_Workshop")
    ui.wait_until(lambda: ui.js("Theme.seedAccent") == "#ff9f43", 5, "the Workshop colours")
    ui.settle(400)
    ui.check(ui.js("Theme.lookChecks.length") >= 9, "every contrast is listed")
    ui.check(ui.js("Theme.lookChecks.every(function (c) { return c.pass })"), "every contrast passes")
    ui.check(ui.js("Theme.dark"), "a dark room makes a dark theme")
    ui.scroll_to(ui.item("lookChecks"), 0.5)
    ui.settle(300)
    ui.shot("theme-seeds-settings")
    # a colour typed as hex: a pale room turns the theme light, and its contrasts still pass
    f = ui.item("seed_seedSurface")
    ui.click(f)
    ui.key("Ctrl+A")
    ui.type("#e7ece6")
    ui.wait_until(lambda: ui.js("Theme.seedSurface") == "#e7ece6", 5, "the typed room")
    ui.wait_until(lambda: not ui.js("Theme.dark"), 5, "a light theme from a pale room")
    ui.check(ui.js("Theme.lookChecks.every(function (c) { return c.pass })"), "every contrast passes on the pale room")
    ui.settle(300)
    ui.shot("theme-seeds-pale-settings")
    ui.key("Escape")
    ui.settle(500)
    ui.run_js("Store.resetView()")
    ui.settle(900)
    ui.shot("theme-seeds-pale-workspace")


def journey_high_contrast(ui):
    for app in ("dark", "light"):
        ui.run_js(f"Theme.setAppearance('{app}'); Theme.setLook('contrast')")
        ui.settle(600)
        ui.check(not ui.js("Theme.blur"), f"high contrast ({app}): solid panes")
        ui.check(ui.js("Theme.lookChecks.every(function (c) { return c.pass })"), f"high contrast ({app}): every contrast passes")
        ui.eq(ui.js("String(Theme.ink)"), "#ffffff" if app == "dark" else "#000000", f"high contrast ({app}) ink")
        ui.shot(f"theme-contrast-{app}-workspace")
        ui.run_js("Store.openSettings('appearance')")
        open_sheet_wait(ui, "settings")
        ui.scroll_to(ui.item("lookChecks"), 0.5)
        ui.settle(400)
        ui.shot(f"theme-contrast-{app}-settings")
        ui.key("Escape")
        ui.settle(400)


def journey_standard_gives_the_bench_back(ui):
    ui.run_js("Theme.setAppearance('dark'); Theme.setLook('standard')")
    ui.settle(500)
    ui.eq(tokens(ui), S["standard"], "Standard is the bench as it ships, token for token")
