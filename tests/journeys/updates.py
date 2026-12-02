"""Settings › Setup & Updates, the updates: one release line (no channels), a newer version is named, module
updates say what a newer modules tag would change and keep what is not known to work, advisories are looked up only
on a click, offline bundles and the network (proxy, a company CA, a test). 200% crops in
.dev/craft/smart-setup/.

Environment (tests/test_ui_journeys.py test_updates): FORM_FAKE_LATEST=1.9.0 (a release that is not real; nothing is
fetched), FORM_MODULES_INDEX points at a missing file (no modules index: nothing changes), FORM_NO_DOCTOR=1. The
advisories lookup is not clicked here: it would reach osv.dev."""
from setup_plan import crop, open_page, tag


def run(ui):
    t = tag(ui)
    page = open_page(ui)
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
    ui.check(any("only when you ask" in s for s in ui.texts(adv)), f"advisories wait for a click: {ui.texts(adv)}")
    ui.settle(400)
    crop(ui, up, f"updates-{t}")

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
