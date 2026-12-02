"""Where to look, and how a choice is made (docs/plans/2026-11-30-horizonx-ideas.md): the detent slider, keys that
light in the shortcuts sheet, the instruments and sound settings, the waiting ring's one owner, the mode beacons,
the busy wave and the appearance cross-fade."""
from _lib import make, open_project, open_sheet_wait, close_sheet_esc

DATA = "fresh"
S = {}


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    S["pid"] = make(ui, "storage_box", "Signals box", open=False)
    open_project(ui, S["pid"])


def journey_detent(ui):
    ui.run_js('Store.openSheet("turntable")')
    open_sheet_wait(ui, "turntable")
    d = ui.item("turntableFrames")
    ui.eq(d.property("value"), 36, "Smooth (36 frames) is where it starts")
    ui.click(d, 0.02, 0.3)
    ui.wait_until(lambda: d.property("value") == 24, 2, "a click near the left end lands on Quick")
    ui.expect("24 frames, 15° a frame")
    ui.key("End")
    ui.wait_until(lambda: d.property("value") == 120, 2, "End steps to the last stop")
    ui.key("Left")
    ui.wait_until(lambda: d.property("value") == 72, 2, "Left steps one stop back")
    ui.shot("detent-turntable")
    close_sheet_esc(ui)


def journey_shortcut_keys_light(ui):
    ui.key("?")
    open_sheet_wait(ui, "shortcuts")
    ui.key("M")
    ui.wait_until(lambda: ui.js("Store.sheet && Store.sheet.kind") == "shortcuts", 2, "a key in the sheet does not leave it")
    lit = [k for k in ui.find_all(within=ui.item("shortcutsSheet")) if k.metaObject().className().startswith("Kbd") and k.property("pressed")]
    ui.check(len(lit) >= 1, f"pressing M lights its caps ({len(lit)} lit)")
    ui.shot("shortcuts-lit")
    ui.key("?")
    ui.wait_until(lambda: not ui.js("Store.sheet"), 3, "? still closes the sheet")


def journey_feel_settings(ui):
    ui.run_js('Store.openSheet("settings", { tab: "appearance" })')
    open_sheet_wait(ui, "settings")
    ui.scroll_to("settingsSound")
    ui.shot("settings-instruments-sound")
    ui.eq(ui.js("Feel.sound"), "off", "sound is off by default")
    ui.run_js('Feel.sound = "full"')
    ui.run_js('Feel.soundAway = false')
    ui.check(ui.js('Feel.play("done")') is False, "under test a sound is recorded, never played")
    ui.check(("sound", "done") in ui.outside, "the done sound was asked for")
    ui.run_js('Feel.sound = "off"; Feel.soundAway = true')
    close_sheet_esc(ui)


def journey_waiting_has_one_owner(ui):
    ui.run_js('Feel.claimWait("a"); Feel.claimWait("b")')
    ui.eq(ui.js("Feel.waitingOn"), "b", "the newest claim owns the ring")
    ui.run_js('Feel.releaseWait("b")')
    ui.eq(ui.js("Feel.waitingOn"), "a", "the older claim gets it back")
    ui.run_js('Feel.releaseWait("a")')
    ui.eq(ui.js("Feel.waitingOn"), "", "nothing waits")


def journey_appearance_cross_fade(ui):
    if ui.js("Bridge.appearanceOverride"):
        print("  (FORM_APPEARANCE fixes the appearance for this run: the switch is not tried)")
        return
    was = ui.js("Theme.dark")
    ui.run_js('Theme.setAppearance("light")')
    ui.wait_until(lambda: ui.js("Theme.dark") is False, 3, "light")
    ui.wait_until(lambda: ui.js("Feel.switching") is False, 3, "the cross-fade to finish")
    ui.shot("light-after-fade")
    ui.run_js('Theme.setAppearance("dark")')
    ui.wait_until(lambda: ui.js("Theme.dark") is True, 3, "dark again")
    ui.wait_until(lambda: ui.js("Feel.switching") is False, 3, "the cross-fade to finish")
    ui.check(was is True, "the journey started dark")
