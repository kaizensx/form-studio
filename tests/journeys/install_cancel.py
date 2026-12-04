"""Cancel in the launcher's last step, then start again: the run stopped by Cancel leaves Install for what is still
missing (a person who stopped to change a choice can go on), and the rail never says "Everything is ready" for it.

Environment (test_install_cancel): FORM_INSTALL_FAKE=30 (a slow stand-in), FORM_SETUP_PRETEND_MISSING=parts."""
DATA = "empty"


def run(ui):
    ui.wait_until(lambda: ui.store.get("welcome") is True, 30, "the first-run screen")
    ui.wait_until(lambda: ui.store.get("software") is not None and ui.js("!!Store.caps"), 90, "the software check")
    ui.idle(1500)
    ui.click_text("Continue")
    ui.expect("Step 2 of 3")
    ui.run_js("var p = {}; Store.software.software.forEach(function (r) { p[r.id] = false }); Store.installPick = p")
    ui.click_text("Continue")
    ui.expect("Step 3 of 3")
    ids = ui.api("/capabilities")["install"]
    ui.check("parts" in ids, f"the stand-in item is to install: {ids}")
    primary = ui.item("welcomePrimary")
    ui.check(str(primary.property("text")).startswith("Install "), "Install before the run")
    ui.click("welcomePrimary")
    ui.wait_until(lambda: ui.js("Store.installJob && Store.installJob.state") == "running", 60, "the run to start")
    ui.click_text("Cancel setup")
    ui.wait_until(lambda: ui.js("Store.installJob && Store.installJob.state") == "cancelled", 30, "the run to be cancelled")
    ui.wait_until(lambda: str(ui.item("welcomePrimary").property("text")).startswith("Install "), 20,
                  "Install to be offered again for what is still missing")
    ui.check(not ui.sees("Everything is ready"), "a cancelled run is not 'Everything is ready'")
    ui.check(ui.find(name="welcomeOpenWithout") is not None, "opening without installing is still offered")
    ui.settle(400)
    ui.shot("install-cancelled-again")
    ui.click("welcomePrimary")                            # and it starts again
    ui.wait_until(lambda: ui.js("Store.installJob && Store.installJob.state") == "running", 60, "the run to start again")
    ui.click_text("Cancel setup")
    ui.wait_until(lambda: ui.js("Store.installJob && Store.installJob.state") == "cancelled", 30, "the second run to stop")
