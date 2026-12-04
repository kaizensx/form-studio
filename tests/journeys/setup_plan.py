"""The setup plan at the top of Settings › Modules: What you need with a size, a time and why on each row, the printer
brand picking the slicing module, one "Set up everything I need" that downloads first (each row shows its own
progress) and then installs, and the health check; this computer as measured, on Settings › About. 200% crops in
.dev/craft/smart-setup/.

Environment (tests/test_ui_journeys.py test_setup_plan): FORM_INSTALL_FAKE=2 (every install is a harmless stand-in),
FORM_SETUP_PRETEND_MISSING names the slicers as missing, FORM_NO_DOCTOR=1 (the daily check does not start by itself),
FORM_APPEARANCE and the window size pick the crop's light and width."""
import re
from pathlib import Path

from _lib import open_sheet_wait

ROOT = Path(__file__).resolve().parents[2]
CRAFT = ROOT / ".dev" / "craft" / "smart-setup"
NAMES = re.compile(r"OrcaSlicer|PrusaSlicer|Bambu Studio|KiCad|Freerouting|MuJoCo|CoACD|Netgen|CAD-Recode|CADFit")


def show(ui, item):
    """Scroll the Settings page so the item's top is near the top of what the page shows."""
    pane = ui.find(name="settingsScroll")
    if pane is None:
        return
    from PySide6.QtCore import QPointF
    content = pane.property("contentItem")

    def shown():
        # set again until it holds: the page may still be growing below (a status line arriving), which leaves the
        # last contentY short of the item while it lays out (updates, under load: an empty crop)
        top = item.mapToItem(content, item.boundingRect().topLeft()).y()
        most = max(0.0, pane.property("contentHeight") - pane.height())
        want = max(0.0, min(most, top - 12))
        if abs(float(pane.property("contentY")) - want) > 0.5:
            pane.setProperty("contentY", want)
            return False
        y = item.mapToItem(pane, QPointF(0, 0)).y()
        return 0 <= y <= pane.height() - 20
    ui.wait_until(shown, 5, "the item shown on the Settings page")
    ui.settle(350)


def crop(ui, item, name):
    """A 200% crop of one item, clipped to what the page shows."""
    from PIL import Image
    show(ui, item)
    full = ui.shot(f"_{name}-full")
    img = Image.open(full)
    dpr = img.width / max(1, ui.win.width())
    p = item.mapToScene(item.boundingRect().topLeft())
    x, y = p.x(), p.y()
    bottom = y + item.height()
    sheet = ui.find(name="settingsScroll")
    if sheet is not None:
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


def tag(ui):
    return ("dark" if ui.js("Theme.dark") else "light") + "-" + str(int(ui.win.width()))


def open_page(ui, tab="software"):
    """Settings › Modules (the plan and the health check), › Updates & network or › About (this computer)."""
    name = {"software": ("Modules", "setupPlan"), "updates": ("Updates & network", "updatesPage"), "about": ("About", "setupMachine")}[tab]
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ui.run_js(f"Store.openSettings('{tab}')")
    open_sheet_wait(ui, "settings")
    ui.wait_until(lambda: ui.store.get("config") is not None, 60, "the settings")
    ui.wait_until(lambda: ui.item("settingsSheet").property("pageTitle") == name[0], 5, "the page is named")
    return ui.wait_until(lambda: ui.find(name=name[1]), 20, f"the {name[0]} page")


def reload_plan(ui, page):
    page.setProperty("planLoading", True)
    ui.run_js("Store.sheet")                                 # a turn of the event loop
    from PySide6.QtCore import QMetaObject
    QMetaObject.invokeMethod(page, "loadPlan")
    ui.wait_until(lambda: not page.property("planLoading"), 30, "the plan to load again")


def run(ui):
    t = tag(ui)
    # printing on: the plan then needs one slicing module (the slicers are reported missing here)
    ui.api("/capabilities", {"id": "print", "on": True})
    ui.run_js("Store.loadConfig(); Store.loadCaps()")
    # this computer, measured: on About
    open_page(ui, "about")
    inv = ui.api("/setup/inventory")
    m = inv["machine"]
    ui.check(m["os"] and m["arch"] and m["ram_bytes"] > 0 and m["disk_free_bytes"] > 0, f"the machine is measured: {m}")
    mtxt = " ".join(ui.wait_until(lambda: (lambda x: x if any("free at" in s for s in x) else None)(ui.texts(ui.item("setupMachine"))),
                                  30, "the machine card"))
    ui.check(m["os"] in mtxt, f"the machine card says what it found: {mtxt}")
    crop(ui, ui.item("setupMachine").parentItem().parentItem(), f"machine-{t}")
    # the plan: at the top of Modules
    ui.run_js("Store.openSettings('software')")
    ui.wait_until(lambda: ui.item("settingsSheet").property("pageTitle") == "Modules", 5, "Modules")
    page = ui.wait_until(lambda: ui.find(name="setupPlan"), 30, "the plan on Modules")
    ui.wait_until(lambda: not page.property("planLoading") and ui.find(name="setupNeedRow") is not None, 90, "the plan")
    # the status strip names what the page needs, and the rail's badge counts the same lines
    strip = ui.wait_until(lambda: (lambda s: s if s is not None and s.isVisible() else None)(ui.find(name="statusStrip")), 10, "the status strip")
    n = len([i for i in ui.find_all(name="statusItem") if i.isVisible()])
    badge = ui.find(name="settingsBadge_software")
    ui.check(n > 0 and badge is not None and badge.isVisible() and ui.texts(badge) == [str(n)], f"the badge says {n}: {ui.texts(badge) if badge else None}")
    del strip

    plan = ui.api("/setup/plan")
    need = [i["id"] for i in plan["need"]]
    ui.check(need and need[0].startswith("slicer."), f"printing needs one slicing module: {need}")
    ui.check(all(i["why"] and i["size_bytes"] > 0 and i["seconds"] > 0 for i in plan["need"]), "each needed row has size, time and why")
    txt = " ".join(ui.texts(ui.find_all(name="setupNeedRow")[0]))
    ui.check(re.search(r"\d+ (MB|GB)", txt) and "min" in txt, f"the row shows size and time: {txt}")
    ui.check(NAMES.search(" ".join(ui.texts(page))) is None, "the page names modules, not the projects they are built on")
    group = ui.item("setupPlanGroup")
    ui.scroll_to(group, 0.1)
    ui.settle(400)
    crop(ui, group, f"plan-{t}")

    # the brand picks the module: Bambu
    ui.api("/setup/brand", {"brand": "bambu"})
    ui.run_js("Store.loadConfig()")
    reload_plan(ui, page)
    ui.eq(ui.api("/setup/plan")["run"], ["slicer.bambu"], "the Bambu printer's module is the one to install")
    ui.wait_until(lambda: any(r.property("sid") == "slicer.bambu" for r in ui.find_all(name="setupNeedRow")), 10, "its row")

    # one click: downloads first, then the install; every row says where it stands
    btn = ui.item("setupRunPlan")
    ui.wait_until(lambda: btn.property("enabled"), 20, "Set up everything I need to be ready")
    ui.scroll_to(btn)
    ui.click(btn)
    ui.wait_until(lambda: ui.js("Store.installJob") is not None, 10, "the run to start")
    ui.eq(ui.js("Store.installJob.kind"), "auto", "one hands-free run")
    ui.wait_until(lambda: any(re.search(r"Downloading [1-9]", s) for r in ui.find_all(name="setupNeedRow")
                              for s in ui.texts(r)), 20, "the row to show its download")
    ui.settle(300)
    crop(ui, ui.item("setupPlanGroup"), f"plan-running-{t}")
    ui.wait_until(lambda: ui.js("Store.installJob.state") != "running", 120, "the run to finish")
    ui.eq(ui.js("Store.installJob.state"), "done", "the run finished")

    # the health check, on demand
    hb = ui.item("setupCheckNow")
    ui.scroll_to(hb)
    ui.click(hb)
    ui.wait_until(lambda: (ui.api("/setup/doctor").get("last") or {}).get("ts"), 60, "the health check")
    ui.wait_until(lambda: any("checked in" in s for s in ui.texts(ui.item("setupHealth"))), 20, "the result on the page")
    ui.check(any(s.startswith("Health") for s in ui.texts(ui.item("setupHealth"))), "the health line says what it is")
    ui.settle(300)
    crop(ui, ui.item("setupHealth"), f"health-{t}")
