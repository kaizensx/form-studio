"""Settings › Updates & network: one release line (no channels), a newer version is named, module
updates say what a newer modules tag would change and keep what is not known to work, advisories are looked up only
on a click, offline bundles and the network (proxy, a company CA, a test). 200% crops in
.dev/craft/smart-setup/.

Environment (tests/test_ui_journeys.py test_updates): FORM_FAKE_LATEST=1.9.0 (a release that is not real; nothing is
fetched), FORM_MODULES_INDEX points at a missing file (no modules index: nothing changes), FORM_NO_DOCTOR=1. The
advisories lookup is not clicked here: it would reach osv.dev."""
from setup_plan import crop, open_page, tag


def run(ui):
    t = tag(ui)
    # the last update could not be put in place (what the helper's log said, as appupdate._settle records it): the page
    # says why, offers the installer, and the note goes when dismissed
    import json
    from pathlib import Path

    from form import appupdate
    r = appupdate.root(ui.studio.cfg)
    r.mkdir(parents=True, exist_ok=True)
    (r / appupdate.OUTCOME).write_text(json.dumps({
        "state": "failed", "action": "apply", "version": "1.9.0", "from": "1.0.0", "reason": "x", "announced": True,
        "text": "The update to 1.9.0 could not be put in place: The app folder is still in use by another program. "
                "Your version is unchanged."}), encoding="utf-8")
    page = open_page(ui, "updates")
    note = ui.wait_until(lambda: ui.find(name="setupUpdateFailed"), 20, "the failed update's note")
    ui.scroll_to(note, 0.1)
    ui.wait_until(lambda: any("could not be put in place" in s for s in ui.texts(note)), 20, "why it failed")
    ui.check(any("unchanged" in s for s in ui.texts(note)), f"says nothing changed: {ui.texts(note)}")
    ui.check(ui.find(name="setupInstallerLink") is not None, "a way to the installer or the release page")
    ui.settle(300)
    crop(ui, note, f"update-failed-{t}")
    ui.click(ui.item("setupDismissUpdate"))
    ui.wait_until(lambda: not ui.find(name="setupUpdateFailed"), 20, "the note goes when dismissed")
    ui.check(not Path(r / appupdate.OUTCOME).exists(), "dismissed for good")
    up = ui.wait_until(lambda: ui.find(name="setupUpdates"), 20, "the Updates group")
    ui.scroll_to(up, 0.1)
    ui.wait_until(lambda: ui.js("Store.update") is not None, 30, "the update check (a fake release)")
    ui.wait_until(lambda: any("1.9.0" in s for s in ui.texts(up)), 20, "the newer version named")

    # one release line: no channel to choose; the old setting reads as stable and is hidden
    row = next(r for r in ui.js("Store.config.settings") if r["key"] == "updates.channel")
    ui.check(row["value"] == "stable" and row.get("hidden"), f"one release line: {row}")

    # module updates: no index here, so nothing changes, and it says so
    mu = ui.item("setupModuleUpdates")
    ui.wait_until(lambda: any("newest it may use" in s for s in ui.texts(mu)), 20, "the modules line")
    ui.check(not ui.find(name="setupAcceptModules"), "nothing to take")
    # advisories: never looked up by themselves
    adv = ui.item("setupAdvisories")
    ui.check(any("Not looked up yet" in s for s in ui.texts(adv)), f"advisories wait for a click: {ui.texts(adv)}")
    # the daily check's switch leads the page, above the version it checks
    first = ui.find_all(name="setupUpdates")[0]
    ui.check(any("Check for a newer Form Studio once a day" in s for s in ui.texts(first)), "the daily-check switch is in the Updates group")
    ui.settle(400)
    crop(ui, up, f"updates-{t}")

    # the moment before it closes for an update (Restart to update quits the app, so the words the engine returns are
    # set here): it says Form Studio opens again by itself, and on Windows that the installer takes 1 to 3 minutes
    from form import appupdate as au
    page_item = ui.item("updatesPage")
    page_item.setProperty("closing", "Closing Form Studio to put 1.9.0 in place…")
    page_item.setProperty("closingNotice", au.closing_notice("installer", platform_name="win32"))
    cn = ui.wait_until(lambda: ui.find(name="setupClosingNotice"), 20, "the closing notice")
    ui.wait_until(lambda: cn.property("visible"), 20, "the closing notice shows")
    ui.check(any("opens again by itself" in s for s in ui.texts(cn)), f"it opens again by itself: {ui.texts(cn)}")
    ui.check(any("1 to 3 minutes" in s for s in ui.texts(cn)), f"how long: {ui.texts(cn)}")
    ui.scroll_to(cn, 0.1)
    ui.settle(300)
    crop(ui, cn, f"update-closing-{t}")
    page_item.setProperty("closingNotice", "")
    page_item.setProperty("closing", "")

    # offline and network
    off = ui.item("setupOffline")
    ui.scroll_to(off, 0.1)
    ui.check(any("No offline files here" in s for s in ui.texts(off)), "no offline files yet")
    netg = ui.item("setupNetwork")
    ui.scroll_to(netg, 0.2)
    st = ui.item("setupNetworkStatus")
    ui.wait_until(lambda: any("Certificates" in s for s in ui.texts(st)), 20, "where the certificates come from")
    keys = [r["key"] for r in ui.js("Store.config.settings") if r["tab"] == "updates"]
    ui.check({"network.proxy", "network.no_proxy", "network.ca_file"} <= set(keys), f"the network rows: {keys}")
    ui.settle(400)
    crop(ui, off, f"offline-{t}")
    crop(ui, netg, f"network-{t}")
    del page
