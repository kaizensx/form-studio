"""Settings › Modules: every module by its neutral name, with what it adds, its size and where it stands (a Tag); Install
on its row, the Use switch and Remove… behind its chevron; a non-commercial module asks once on its row before
anything starts; Remove everything Form Studio installed names what goes and how much, keeps designs, and shows its
progress in the log; and Settings › About › Licences holds the notices. 200% crops land in .dev/craft/modules/.

Environment the test suite sets (test_software_engines): FORM_INSTALL_MOCK_DOWNLOADS=1 (the Example library's download
is a small local stand-in: nothing is downloaded). The Learned reconstruction module is never accepted here."""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CRAFT = ROOT / ".dev" / "craft" / "modules"
STATES = ("Not installed", "Installed", "Switched off", "In the app", "Update available", "Your copy", "Not for this computer",
          "Waiting", "Did not install", "Needs attention")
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
        st = _row(ui, "rowState", r["id"])
        txt = " ".join(ui.texts(row))
        ui.check(r["module"]["label"] in txt and r["module"]["purpose"] in txt, f"{r['id']}: {txt[:160]}")
        ui.check(st is not None and (st.property("text") in STATES or st.property("text").startswith(("Installing", "Downloading"))),
                 f"{r['id']} says where it stands: {st.property('text') if st else None}")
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
    ui.wait_until(lambda: _row(ui, "rowState", "exemplars.cadevolve").property("text") == "Installed", 10, "Installed on the row")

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

    # installed and used are separate: the Use switch, labelled, behind the row's chevron
    more = _row(ui, "moduleMore", "exemplars.cadevolve")
    ui.scroll_to(more)
    ui.click(more)
    use = ui.wait_until(lambda: (lambda u: u if u is not None and u.isVisible() else None)(_row(ui, "moduleUse", "exemplars.cadevolve")), 5, "the Use switch")
    crop(ui, _row(ui, "moduleRow", "exemplars.cadevolve"), f"modules-detail-{theme}")
    ui.check(use is not None and use.isVisible() and use.property("checked") is True, "the installed library has its Use switch, on")
    ui.click(use)
    ui.wait_until(lambda: ui.js("Store.softwareItem('exemplars.cadevolve').use.on") is False, 60, "switched off")
    ui.eq(_state(ui, "exemplars.cadevolve"), "ready", "switched off, it is still installed")
    ui.wait_until(lambda: _row(ui, "rowState", "exemplars.cadevolve").property("text") == "Switched off", 10, "the Tag says Switched off")
    ui.click(_row(ui, "moduleUse", "exemplars.cadevolve"))
    ui.wait_until(lambda: ui.js("Store.softwareItem('exemplars.cadevolve').use.on") is True, 60, "switched on again")

    # Remove asks once; Cancel removes nothing; Remove deletes only what Form Studio downloaded
    ui.wait_until(lambda: ui.js("(Store.softwareItem('exemplars.cadevolve') || {}).removable") is True, 20, "removable")
    rm = _row(ui, "moduleRemove", "exemplars.cadevolve")
    ui.scroll_to(rm)
    ui.click(rm)
    conf = ui.wait_until(lambda: (lambda c: c if c is not None and c.isVisible() else None)(_row(ui, "moduleRemoveConfirm", "exemplars.cadevolve")),
                         5, "the Remove question")
    ui.check(any("Your designs are not affected" in t and "MB" in t for t in ui.texts(conf)), f"the question says what goes and how much: {ui.texts(conf)}")
    ui.click_text("Cancel", within=conf)
    ui.eq(_state(ui, "exemplars.cadevolve"), "ready", "Cancel removed nothing")
    ui.click(_row(ui, "moduleRemove", "exemplars.cadevolve"))
    conf = ui.wait_until(lambda: (lambda c: c if c is not None and c.isVisible() else None)(_row(ui, "moduleRemoveConfirm", "exemplars.cadevolve")),
                         5, "the Remove question again")
    ui.click(ui.item("moduleRemoveAccept", within=conf))
    ui.wait_until(lambda: _state(ui, "exemplars.cadevolve") == "missing", 30, "the row to say Not installed")
    ui.check(not (Path(os.environ["FORM_DATA"]) / "corpus" / "cadevolve").exists(), "the library's folder is gone")

    # no agent, no agent sign-in and no "tools in X" row on Modules: those are on Agents
    ui.check(not any(it.property("sid").startswith("agent.") or it.property("sid").endswith(".signin") or it.property("sid") in ("claude", "codex", "gemini")
                     for it in ui.find_all(name="moduleRow", shown=False)), "no agent on Modules")
    ui.check(ui.find(name="softwareRow") is None, "the old cards are gone from Settings")

    # Remove everything Form Studio installed: install the library again, then ask; the question names what goes, how
    # much, and what stays; Cancel removes nothing; Remove everything shows its progress in the log at the foot
    btn = _row(ui, "moduleInstall", "exemplars.cadevolve")
    ui.scroll_to(btn)
    ui.click(btn)
    ui.wait_until(lambda: _state(ui, "exemplars.cadevolve") == "ready", 60, "the library installed again")
    ui.wait_until(lambda: not ui.js("Store.installing"), 30, "the install to end")
    plan = ui.api("/install/remove-all")
    ui.check(any(i["id"] == "exemplars.cadevolve" and i["bytes"] > 0 for i in plan["items"]), f"the plan names it with its size: {plan}")
    ra = ui.item("removeAll")
    ui.scroll_to(ra)
    ui.click(ra)
    plate = ui.item("removeAllPlate")
    ui.wait_until(lambda: any("Removes" in t for t in ui.texts(plate)), 10, "the question")
    txt = " ".join(ui.texts(plate))
    ui.check("Example library module" in txt and ("MB" in txt or "kB" in txt) and "designs" in txt, f"what goes, how much, what stays: {txt[:300]}")
    ui.settle(300)
    crop(ui, plate, f"modules-remove-all-{theme}")
    ui.click_text("Cancel", within=plate)
    ui.eq(_state(ui, "exemplars.cadevolve"), "ready", "Cancel removed nothing")
    ui.click(ui.item("removeAll"))
    acc = ui.wait_until(lambda: (lambda b: b if b is not None and b.isVisible() else None)(ui.find(name="removeAllAccept")), 10, "Remove everything")
    ui.click(acc)
    ui.wait_until(lambda: ui.js("Store.installJob && Store.installJob.kind === 'remove' ? Store.installJob.state : ''") not in ("", "running"), 60, "the removal to finish")
    ui.eq(ui.js("Store.installJob.state"), "done", "everything was removed")
    ui.eq(ui.js("Store.installFrom"), "removeall", "its log is at the foot of the page")
    lg = next(l for l in ui.find_all(name="installLog") if l.isVisible())
    ui.check(any(t.startswith("Removed ") for t in ui.texts(lg)), f"the log says it was removed: {ui.texts(lg)[:4]}")
    ui.wait_until(lambda: _state(ui, "exemplars.cadevolve") == "missing", 30, "the row to say Not installed")
    ui.check(not (Path(os.environ["FORM_DATA"]) / "corpus" / "cadevolve").exists(), "its folder is gone")
    ui.check(Path(os.environ["FORM_DATA"]).is_dir(), "the project folder stays")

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
