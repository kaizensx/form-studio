"""Settings › Modules › Study library: optional and off until installed; Install downloads with a progress bar (a local
stand-in pack here, every SHA-256 checked), the row then says Ready with its Use switch on; the study-only sets ask
for their licence on the row first, Cancel starts nothing and accepting runs the checked fetch script (a stand-in
that fetches nothing); Remove deletes the folder Form Studio installed.

Environment the test suite sets (test_study_library): FORM_INSTALL_MOCK_DOWNLOADS=1 and FORM_LIBRARY (an empty
temporary folder). Runs in the invisible window like every journey."""
import os
from pathlib import Path



def _row(ui, name, sid):
    for it in ui.find_all(name=name, shown=False):
        if it.property("sid") == sid:
            return it
    return None


def _state(ui, sid):
    return ui.js(f"((Store.softwareItem({sid!r}) || {{}}).module || {{}}).state")


def run(ui):
    lib = Path(os.environ["FORM_LIBRARY"])
    ui.run_js('Store.openSettings("software")')
    ui.run_js("Store.checkSoftware()")
    ui.wait_until(lambda: ui.store.get("software") is not None, 90, "the software check")
    ui.wait_until(lambda: _row(ui, "moduleRow", "exemplars.library") is not None, 30, "the Study library row")
    ui.settle(400)
    ui.eq(_state(ui, "exemplars.library"), "missing", "not installed at first")
    ui.check(ui.js("Store.softwareItem('exemplars.library').use.on") is False, "its Use switch starts off")

    btn = _row(ui, "moduleInstall", "exemplars.library")
    ui.check(btn is not None and btn.isVisible(), "the Study library has its Install button")
    ui.scroll_to(btn)
    ui.click(btn)
    ui.wait_until(lambda: ui.js("Store.installJob") is not None, 10, "the download to start")
    ui.wait_until(lambda: ui.js("Store.installJob.state") != "running", 60, "the download to finish")
    ui.eq(ui.js("Store.installJob.state"), "done", "the Study library installed")
    step = next(s for s in ui.js("Store.installJob.steps") if s["id"] == "exemplars.library")
    ui.eq(step.get("progress"), 100, "the progress bar reached the end")
    ui.check((lib / "manifest.json").is_file() and (lib / "index.sqlite").is_file(), "the pack is in the library folder")
    ui.wait_until(lambda: _state(ui, "exemplars.library") == "ready", 30, "its row to say Ready")
    ui.wait_until(lambda: ui.js("Store.softwareItem('exemplars.library').use.on") is True, 30, "installing turned it on")

    # the study-only sets: a non-commercial row, one licence line first; Cancel starts nothing
    job = ui.js("Store.installJob.id")
    sb = _row(ui, "moduleInstall", "exemplars.library.study")
    ui.scroll_to(sb)
    ui.click(sb)
    ui.wait_until(lambda: next((b for b in ui.find_all(name="moduleAccept") if b.isVisible()), None), 5, "the licence line")
    row = _row(ui, "moduleRow", "exemplars.library.study")
    ui.click_text("Cancel", within=row)
    ui.eq(ui.js("Store.installJob.id"), job, "Cancel started nothing")
    ui.check(not (lib / "study.json").exists(), "nothing was fetched")

    # accepting runs the pack's checked fetch script (the stand-in here: it fetches nothing)
    ui.scroll_to(sb)
    ui.click(sb)
    acc = ui.wait_until(lambda: next((b for b in ui.find_all(name="moduleAccept") if b.isVisible()), None), 5,
                        "the licence line again")
    ui.click(acc)
    ui.wait_until(lambda: ui.js("Store.installJob.id") != job, 10, "the study fetch to start")
    ui.wait_until(lambda: ui.js("Store.installJob.state") != "running", 60, "the study fetch to finish")
    ui.eq(ui.js("Store.installJob.state"), "done", "the study sets step finished")
    ui.check((lib / "study.json").is_file(), "the fetch script ran in the library folder")
    ui.wait_until(lambda: _state(ui, "exemplars.library.study") == "ready", 30, "the study row to say Ready")

    # Remove asks once, then deletes the folder Form Studio installed
    ui.wait_until(lambda: ui.js("(Store.softwareItem('exemplars.library') || {}).removable") is True, 20, "removable")
    more = _row(ui, "moduleMore", "exemplars.library")          # Remove… is behind the row's chevron
    ui.scroll_to(more)
    ui.click(more)
    rm = ui.wait_until(lambda: (lambda b: b if b is not None and b.isVisible() else None)(_row(ui, "moduleRemove", "exemplars.library")), 5, "Remove…")
    ui.scroll_to(rm)
    ui.click(rm)
    conf = ui.wait_until(lambda: (lambda c: c if c is not None and c.isVisible() else None)(
        _row(ui, "moduleRemoveConfirm", "exemplars.library")), 5, "the Remove question")
    ui.click(ui.item("moduleRemoveAccept", within=conf))
    ui.wait_until(lambda: _state(ui, "exemplars.library") == "missing", 30, "the row to say Not installed")
    ui.check(not lib.exists(), "the library folder is gone")
