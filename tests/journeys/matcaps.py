"""Wave M, the matcap library: Matcap from the ball under the view cube, then each matcap from the column of balls
under it; the part takes it (Viewport shadeN = 5 + its index), a still view draws nothing, and Studio gives the clay
back. Pictures for the crops: matcap-<id>.png."""
from _lib import make
from stage_idle import frames

DATA = "fresh"
IDS = ("pearl", "graphite", "wax", "jade", "steel", "blueclay", "gold")


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    make(ui, "vase", "Matcap vase")
    ui.settle(1200)


def journey_every_matcap(ui):
    ui.click("shadeChip")
    ui.settle(250)
    ui.click("shade_matcap")
    ui.wait_until(lambda: ui.js("Store.viewer.shadeN") == 5, 5, "Pearl, the first matcap")
    ui.wait_until(lambda: ui.item("matcapStrip").property("opacity") > 0.99, 5, "the library under the chip")
    ui.run_js("Store.resetView()")
    ui.settle(900)
    for i, mid in enumerate(IDS):
        ui.click("matcap_" + mid)
        ui.wait_until(lambda: ui.js("Store.viewer.shadeN") == 5 + i, 5, f"{mid} on the part")
        ui.settle(700)
        ui.shot(f"matcap-{mid}")
        n = frames(ui, 1500)
        ui.check(n <= 1, f"{mid}: a still view draws nothing ({n} frames)")
    ui.check(ui.js("Store.viewer.edgesShown"), "a matcap keeps the edges")
    ui.click("shadeChip")
    ui.settle(250)
    ui.click("shade_studio")
    ui.wait_until(lambda: ui.js("Store.viewer.shadeN") == 0, 5, "Studio again")
    ui.wait_until(lambda: not ui.exists("matcapStrip"), 5, "the library folds away")
