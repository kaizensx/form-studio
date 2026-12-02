"""Sponsoring Form Studio: a quiet entry in About and in Settings › About, and one gentle note after the third file
saved out of Form Studio. "Not now" waits (30 days), "Don't remind me again" ends it; both are remembered. The link
is only recorded under test: nothing opens and nothing is sent."""
DATA = "fresh"
URL = "https://github.com/sponsors/kaizensx"


def export(ui, pid, n):
    ped = next(p for p in ui.find_all(name="homePedestal") if p.property("title") == "Sponsor test")
    ui.right_click(ped, 0.5, 0.4)
    ui.settle(250)
    ui.click_text("Export…")
    f = ui.saved(pid + ".formstudio", 30)
    f.rename(f.with_name(f"export-{n}.formstudio"))          # the next export writes a new file
    ui.settle(400)


def links(ui):
    return [a for w, a in ui.outside if w == "link"]


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    pid = ui.studio.create("Sponsor test", "coupon", "", None)["id"]
    ui.run_js("Store.reloadStudio()")
    ui.wait_until(lambda: ui.find_all(name="homePedestal") or None, 20, "the design on Home")
    # ── the quiet entries: About and Settings › About ──
    ui.run_js("Store.openSheet('about')")
    ui.click(ui.item("aboutSponsor", timeout=10))
    ui.wait_until(lambda: URL in links(ui), 5, "About's Sponsor to open the sponsors page")
    ui.settle(400)
    ui.shot("sponsor-about")
    ui.key("Escape")
    ui.settle(400)
    ui.run_js("Store.openSettings('about')")
    ui.item("settingsSponsor", timeout=10)
    # Settings reads the settings, the modules and the capabilities as it opens and lays the page out again when they
    # answer: the button is pressed once the page is read (Windows: the press went where the button had been)
    ui.wait_until(lambda: ui.js("!Store.softwareChecking && !!Store.software && !!Store.caps && !!Store.config"), 30, "the page read")
    ui.settle(600)
    ui.click(ui.item("settingsSponsorBtn"))
    ui.wait_until(lambda: links(ui).count(URL) == 2, 5, "Settings' Sponsor to open the sponsors page")
    ui.settle(300)
    ui.shot("sponsor-settings")
    ui.key("Escape")
    ui.settle(500)
    # ── the note: not before the third file saved out, once at it ──
    export(ui, pid, 1)
    export(ui, pid, 2)
    ui.check(not ui.js("Store.sponsorNote"), "no note after two exports")
    export(ui, pid, 3)
    ui.wait_until(lambda: ui.js("Store.sponsorNote"), 5, "the note after the third export")
    ui.check(ui._shown(ui.item("sponsorNote")), "the note shows in the corner")
    ui.settle(700)
    ui.shot("sponsor-note")
    # Not now: it leaves, and the next moment does not bring it back for 30 days
    ui.click(ui.item("sponsorNoteLater"))
    ui.wait_until(lambda: not ui.js("Store.sponsorNote"), 3, "Not now to put the note away")
    later = ui.js("Store._sponsorMem.snoozedUntil - Date.now()")
    ui.check(later > 29 * 86400000, f"Not now waits a month: {later / 86400000:.1f} days")
    export(ui, pid, 4)
    ui.check(not ui.js("Store.sponsorNote"), "the fourth export brings nothing while it waits")
    # a month later the next moment brings it once more; Don't remind me again ends it for good
    ui.run_js("Store._sponsorMem.snoozedUntil = Date.now() - 1")
    export(ui, pid, 5)
    ui.wait_until(lambda: ui.js("Store.sponsorNote"), 5, "the note once the month has passed")
    ui.click(ui.item("sponsorNoteNever"))
    ui.wait_until(lambda: not ui.js("Store.sponsorNote"), 3, "Don't remind me again to put the note away")
    ui.check(ui.js("Store._sponsorMem.never") is True, "Don't remind me again is remembered")
    ui.run_js("Store._sponsorMem.snoozedUntil = 0")
    export(ui, pid, 6)
    ui.check(not ui.js("Store.sponsorNote"), "never again")
    ui.eq(links(ui).count(URL), 2, "the note itself opened nothing")
