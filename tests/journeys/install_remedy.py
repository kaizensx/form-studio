"""A Form Studio Live remedy on a failed setup step: the failure card shows the published explanation (tagged
"updated guidance") and its one button, which acts: an install action opens the module's row on Settings › Modules
under the app's own label ("Install…", never the pack's words) and starts nothing; the person presses Install there. The channel is a file:// fixture
pack signed with a test key (tests/fixtures/live_kit.py); the engine fetches it the way the daily thread does.

Environment (test_install_remedy): FORM_INSTALL_FAKE, FORM_INSTALL_FAKE_FAIL=parts, FORM_SETUP_PRETEND_MISSING=parts,
FORM_LIVE_URL (file://), FORM_LIVE_PUBKEY (the test key), FORM_LIVE_DEV=1, FORM_FAKE_LATEST (no network)."""
DATA = "empty"


def run(ui):
    from form import config, live
    st = live.refresh(config.load(), force=True)       # what the engine's daily thread does
    ui.eq(st["source"], "live", f"the fixture pack is in use ({st.get('why')})")
    ui.wait_until(lambda: ui.store.get("welcome") is True, 30, "the first-run screen")
    ui.wait_until(lambda: ui.store.get("software") is not None and ui.js("!!Store.caps"), 90, "the software check")
    ui.idle(1500)
    ui.click_text("Continue")
    ui.expect("Step 2 of 3")
    ui.click_text("Continue")
    ui.expect("Step 3 of 3")
    ui.click("welcomePrimary")
    ui.wait_until(lambda: ui.js("Store.installJob && Store.installJob.kind === 'auto' ? Store.installJob.state : ''") not in ("", "running"),
                  60, "the setup to finish")
    steps = {s["id"]: s for s in ui.js("Store.installJob.steps")}
    ui.eq(steps["parts"]["state"], "failed", "the failing item is failed")
    ui.eq((steps["parts"].get("remedy") or {}).get("id"), "parts_fake_fail", "the step carries the Live remedy")
    ui.check(ui.find(name="installFailed") is not None, "the failure card is shown")
    ui.check(ui.find(name="installRemedyLine") is not None, "the remedy's line is on the card")
    ui.expect("the download server was busy")
    ui.expect("updated guidance")
    ui.check(ui.find(name="installRemedy") is not None, "the remedy's button is shown")
    ui.expect("Install…")
    ui.check(not ui.sees("Fixed, nothing to do"), "the pack's own words are not the button's label")
    ui.settle(400)
    ui.shot("install-remedy-card")
    job = ui.js("Store.installJob ? Store.installJob.id || Store.installJob.kind : ''")
    ui.click("installRemedy")
    ui.wait_until(lambda: ui.js("!!Store.sheet && Store.sheet.kind === 'settings' && Store.sheet.props.tab === 'software'"),
                  10, "the button to open Settings › Modules")
    ui.eq(ui.js("Store.sheet.props.anchor"), "sw:parts", "on the module's own row")
    ui.idle(1500)
    ui.eq(ui.js("Store.installJob ? Store.installJob.id || Store.installJob.kind : ''"), job, "no install was started")
    ui.check(not ui.js("Store.installing"), "nothing is installing")
    rows = [r for r in _log_lines() if r.get("kind") == "live"]
    ui.check(any(r.get("name") == "remedy_action" and r.get("item") == "parts_fake_fail" for r in rows),
             "the press is noted in the local log")
    ui.settle(300)
    ui.shot("install-remedy-modules")


def _log_lines():
    import time

    from form import config, usage_log
    d = config.load()["data"]["dir"]
    for _ in range(20):                                  # the hit is posted by the button: give it a moment
        rows = [r for day in usage_log.days(d) for r in usage_log.read_day(d, day)]
        if any(r.get("kind") == "live" and r.get("name") == "remedy_action" for r in rows):
            return rows
        time.sleep(0.1)
    return rows
