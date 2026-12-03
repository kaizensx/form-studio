"""A setup item that fails never pauses setup: the run ends, the failure card names the item, why, and Retry; a
download page when there is one. Retry runs that item again, in the same place; Skip goes on without it.

Environment (test_install_failed): FORM_INSTALL_FAKE, FORM_INSTALL_FAKE_FAIL=parts, FORM_SETUP_PRETEND_MISSING=parts."""
DATA = "empty"


def run(ui):
    ui.wait_until(lambda: ui.store.get("welcome") is True, 30, "the first-run screen")
    ui.wait_until(lambda: ui.store.get("software") is not None and ui.js("!!Store.caps"), 90, "the software check")
    ui.idle(1500)
    ui.click_text("Continue")
    ui.expect("Step 2 of 3")
    ui.click_text("Continue")
    ui.expect("Step 3 of 3")
    ui.click("welcomePrimary")
    ui.wait_until(lambda: ui.js("Store.installJob && Store.installJob.kind === 'auto' ? Store.installJob.state : ''") not in ("", "running"),
                  60, "the setup to finish without waiting for anyone")
    ui.check(ui.js("Store.installJob.waiting_for_you") is None, "a failure never waits for the person")
    states = {s["id"]: s["state"] for s in ui.js("Store.installJob.steps")}
    ui.eq(states.get("parts"), "failed", "the failing item is failed, not waiting")
    ui.check(ui.find(name="installFailed") is not None, "the failure card is shown")
    ui.expect("did not install. Everything else is set up.")
    ui.expect("Retry")
    ui.expect("Open Form Studio")                       # nothing holds the person up
    ui.settle(400)
    ui.shot("install-failed-card")
    ui.click("installRetry")
    ui.wait_until(lambda: ui.js("Store.installJob && Store.installJob.state !== 'running' && Store.installJob.steps.length === 1"),
                  60, "Retry to run the failed item again, alone")
    ui.eq(ui.js("Store.installJob.steps[0].id"), "parts", "Retry runs that item")
    ui.check(ui.find(name="installFailed") is not None, "it failed again: the card is back, with Retry and Skip")
    ui.settle(300)
    ui.shot("install-failed-retried")
    ui.click("installFailedSkip")                       # go on without it
    ui.wait_until(lambda: ui.find(name="installFailed") is None, 10, "Skip to take the item off the card")
    ui.settle(300)
    ui.shot("install-failed-skipped")
