"""Settings › Modules: every module by its neutral name, with what it adds, its size and where it stands; Install,
Remove and the Use switch on its row; a non-commercial module asks once on its row before anything starts; and
Settings › About › Licences holds the notices. 200% crops of both pages land in .dev/craft/modules/.

Environment the test suite sets (test_software_engines): FORM_INSTALL_MOCK_DOWNLOADS=1 (the Example library's download
is a small local stand-in: nothing is downloaded). The Learned reconstruction module is never accepted here."""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CRAFT = ROOT / ".dev" / "craft" / "modules"
STATES = ("Not installed", "Ready", "In the app", "Needs update", "Your own copy", "Not for this computer", "Waiting",
          "Did not install")
NAMES = re.compile(r"CADFit|CAD-Recode|CoACD|MuJoCo|Netgen|KiCad|Freerouting|OrcaSlicer|PrusaSlicer|Bambu Studio|"
                   r"build123d|OpenCascade|trimesh|PyTorch|SciPy|CADEvolve")


def _row(ui, name, sid):
    for it in ui.find_all(name=name, shown=False):
        if it.property("sid") == sid:
            return it
    return None


def _state(ui, sid):
    return ui.js(f"((Store.softwareItem({sid!r}) || {{}}).module || {{}}).state")


def crop(ui, item, name):
    """A 200% crop of one item: the window's own pixels (2x on a Retina screen), scaled to 2x where they are not."""
    from PIL import Image
    full = ui.shot(f"_{name}-full")
    img = Image.open(full)
    dpr = img.width / max(1, ui.win.width())
    p = item.mapToScene(item.boundingRect().topLeft()) if hasattr(item, "mapToScene") else None
    x, y = (p.x(), p.y()) if p is not None else (0, 0)
    sheet = ui.find(name="settingsScroll")
    bottom = y + item.height()
    if sheet is not None:                                        # what the page shows, not what scrolls under its edge
        sp = sheet.mapToScene(sheet.boundingRect().topLeft())
        bottom = min(bottom, sp.y() + sheet.height())
        y = max(y, sp.y())
    box = [int(round(v * dpr)) for v in (x - 8, y - 8, x + item.width() + 8, bottom + 4)]
    box = [max(0, box[0]), max(0, box[1]), min(img.width, box[2]), min(img.height, box[3])]
    out = img.crop(box)
    if dpr < 2:
        out = out.resize((round(out.width * 2 / dpr), round(out.height * 2 / dpr)), Image.LANCZOS)
    CRAFT.mkdir(parents=True, exist_ok=True)
    out.save(CRAFT / f"{name}.png")
    full.unlink(missing_ok=True)


def run(ui):
    theme = "dark" if ui.js("Theme.dark") else "light"
    ui.run_js('Store.openSettings("software")')
    ui.run_js("Store.checkSoftware()")
    ui.wait_until(lambda: ui.store.get("software") is not None, 90, "the software check")
    ui.wait_until(lambda: ui.find(name="sheetCard") is not None, 10, "the Settings sheet")
    ui.wait_until(lambda: _row(ui, "moduleRow", "exemplars.cadevolve") is not None, 30, "the module rows")
    ui.settle(600)

    # every module row: its neutral name, what it adds, a state; no project names on the page
    rows = [r for r in ui.js("Store.software.software") if r.get("module")]
    ui.check(len(rows) >= 10, f"{len(rows)} modules")
    for r in rows:
        row = _row(ui, "moduleRow", r["id"])
        if r["module"]["group"] == "slicing" and not ui.js("Store.printOn"):
            continue
        ui.check(row is not None, f"{r['id']} has a row")
        st = _row(ui, "moduleState", r["id"])
        txt = " ".join(ui.texts(row))
        ui.check(r["module"]["label"] in txt and r["module"]["purpose"] in txt, f"{r['id']}: {txt[:160]}")
        ui.check(any(s in txt for s in STATES) or "Installing" in txt, f"{r['id']} says where it stands: {txt[:160]}")
        ui.check(NAMES.search(txt) is None, f"{r['id']} names no project: {txt[:160]}")
        del st
    panel = ui.find(name="modulesPanel")
    ui.check(NAMES.search(" ".join(ui.texts(panel))) is None, "the Modules page names no project")
    ui.scroll_to(panel)
    ui.settle(300)
    crop(ui, panel, f"modules-{theme}")

    # the Example library (Apache-2.0): one click, no question; the download is a local stand-in
    btn = _row(ui, "moduleInstall", "exemplars.cadevolve")
    ui.check(btn is not None and btn.isVisible(), "the Example library has its Install button")
    ui.scroll_to(btn)
    ui.click(btn)
    ui.wait_until(lambda: ui.js("Store.installJob") is not None, 10, "the install to start")
    ui.check(not _row(ui, "moduleAccept", "exemplars.cadevolve") or not _row(ui, "moduleAccept", "exemplars.cadevolve").isVisible(),
             "an Apache-2.0 module asks no licence question")
    ui.wait_until(lambda: ui.js("Store.installJob.state") != "running", 60, "the install to finish")
    ui.eq(ui.js("Store.installJob.state"), "done", "the Example library installed")
    ui.wait_until(lambda: _state(ui, "exemplars.cadevolve") == "ready", 30, "its row to say Ready")
    ui.wait_until(lambda: "Ready" in ui.texts(_row(ui, "moduleState", "exemplars.cadevolve")) or
                  _row(ui, "moduleState", "exemplars.cadevolve").property("text") == "Ready", 10, "Ready on the row")

    # the Learned reconstruction module (non-commercial): Install shows one line first; Cancel starts nothing
    job = ui.js("Store.installJob.id")
    btn = _row(ui, "moduleInstall", "recon.learned")
    ui.scroll_to(btn)
    ui.click(btn)
    acc = ui.wait_until(lambda: (lambda b: b if b is not None and b.isVisible() else None)(_row(ui, "moduleAccept", "recon.learned")) or
                        next((b for b in ui.find_all(name="moduleAccept") if b.isVisible()), None), 5, "the licence line")
    row = _row(ui, "moduleRow", "recon.learned")
    ui.check(any("Non-commercial use only" in t for t in ui.texts(row)), f"one licence line: {ui.texts(row)}")
    ui.settle(250)
    crop(ui, row, f"modules-licence-line-{theme}")
    ui.eq(ui.js("Store.installJob.id"), job, "nothing started before the licence was accepted")
    ui.click_text("Cancel", within=row)
    ui.wait_until(lambda: not acc.isVisible(), 5, "the line to close")
    ui.eq(ui.js("Store.installJob.id"), job, "Cancel started nothing")

    # installed and used are separate: the Use switch on the row
    use = _row(ui, "moduleUse", "exemplars.cadevolve")
    ui.check(use is not None and use.isVisible() and use.property("checked") is True, "the installed library has its Use switch, on")
    ui.click(use)
    ui.wait_until(lambda: ui.js("Store.softwareItem('exemplars.cadevolve').use.on") is False, 60, "switched off")
    ui.eq(_state(ui, "exemplars.cadevolve"), "ready", "switched off, it is still installed")
    ui.click(_row(ui, "moduleUse", "exemplars.cadevolve"))
    ui.wait_until(lambda: ui.js("Store.softwareItem('exemplars.cadevolve').use.on") is True, 60, "switched on again")

    # Remove asks once; Cancel removes nothing; Remove deletes only what Form Studio downloaded
    ui.wait_until(lambda: ui.js("(Store.softwareItem('exemplars.cadevolve') || {}).removable") is True, 20, "removable")
    rm = _row(ui, "moduleRemove", "exemplars.cadevolve")
    ui.scroll_to(rm)
    ui.click(rm)
    conf = ui.wait_until(lambda: (lambda c: c if c is not None and c.isVisible() else None)(_row(ui, "moduleRemoveConfirm", "exemplars.cadevolve")),
                         5, "the Remove question")
    ui.check(any("Your designs are not affected" in t for t in ui.texts(conf)), f"the question says what goes: {ui.texts(conf)}")
    ui.click_text("Cancel", within=conf)
    ui.eq(_state(ui, "exemplars.cadevolve"), "ready", "Cancel removed nothing")
    ui.click(_row(ui, "moduleRemove", "exemplars.cadevolve"))
    conf = ui.wait_until(lambda: (lambda c: c if c is not None and c.isVisible() else None)(_row(ui, "moduleRemoveConfirm", "exemplars.cadevolve")),
                         5, "the Remove question again")
    ui.click(ui.item("moduleRemoveAccept", within=conf))
    ui.wait_until(lambda: _state(ui, "exemplars.cadevolve") == "missing", 30, "the row to say Not installed")
    ui.check(not (Path(os.environ["FORM_DATA"]) / "corpus" / "cadevolve").exists(), "the library's folder is gone")

    # agents and other apps follow, without the modules again
    ui.check(ui.find(name="softwareInstall") is None or all(it.property("sid") not in [r["id"] for r in rows]
                                                             for it in ui.find_all(name="softwareInstall")),
             "no module is listed twice")

    # Settings › About › Licences: the notices, by section, and the mirror's files
    ui.run_js('Store.openSheet("settings", { tab: "about" })')
    view = ui.wait_until(lambda: ui.find(name="licencesView"), 10, "the Licences view")
    ui.wait_until(lambda: ui.js("true") and len(ui.find_all(name="licenceRead")) > 8, 20, "the notices")
    txt = " ".join(ui.texts(view))
    ui.check("The module mirror" in txt and "Libraries the app is built on" in txt, txt[:200])
    ui.settle(3500)                                              # the Remove toast has gone
    crop(ui, view, f"licences-{theme}")
    from form.modules import status
    at = 5 + [s["title"] for s in status.licences()["notices"]].index("The module mirror")
    reads = ui.find_all(name="licenceRead")
    ui.scroll_to(reads[at])
    ui.click(reads[at])
    ui.settle(500)
    ui.check(any(len(t) > 200 for t in ui.texts(view)), "a notice unfolds in full")
    crop(ui, view, f"licences-open-{theme}")
