"""A dimension edited on the model (Viewport.qml editDim, form/stagetools.py dim_edit): double-click an overall
dimension's number on the stage, type the size, Enter. The engine finds the parameter that sets that size (a rebuild
per candidate) and solves its value (secant steps, each a rebuild); the value is saved as one revision and the part
rebuilds to the typed size. A size past the parameter's range goes as far as the range allows and says so.
Pictures for the crops: dim-*.png."""
import json

DATA = "fresh"
S = {}

BLOCK = '''
"""A plate with a rim: its overall width comes from the plate and the rim."""
from build123d import Align, Box, Pos
from form.recipes.base import Feature, Param, Recipe, Stage

A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(Recipe):
    title, summary = "Dimension plate", "A plate with a rim at each end."
    params = [Param("w", "Plate width", 60, 20, 140, 0.5, "mm", "form", "plate"),
              Param("d", "Depth", 40, 10, 90, 0.5, "mm", "form", "plate"),
              Param("rim", "Rim width", 4, 2, 10, 0.5, "mm", "form", "rims")]
    features = [Feature("plate", "Plate", "structure"), Feature("rims", "Rims", "structure")]

    def build(self, v):
        s = Box(v["w"], v["d"], 6, align=A)
        st = [Stage("plate", s)]
        for x in (-1, 1):
            s = s + Pos(x * (v["w"] / 2 + v["rim"] / 2), 0, 0) * Box(v["rim"], v["d"], 12, align=A)
        st.append(Stage("rims", s))
        return st
'''


def label_of(ui, mm):
    for it in ui.find_all("dimLabel"):
        t = [c for c in ui.texts(within=it) if c.strip()]
        if t and abs(float(t[0]) - mm) < 0.06:
            return it
    return None


def journey_setup(ui):
    from _lib import open_project, wait_job
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    d = ui.studio.create_design("Dimension plate", BLOCK)
    S["pid"] = d["id"]
    ui.api("/projects/" + d["id"] + "/run", {"nodes": [], "force": False})
    wait_job(ui, S["pid"])
    open_project(ui, S["pid"])
    ui.settle(1500)


def journey_type_the_width_on_the_model(ui):
    ui.wait_until(lambda: label_of(ui, 68.0) is not None, 10, "the width's number on the stage (60 + 2 × 4)")
    it = label_of(ui, 68.0)
    head = ui.js("Store.project.head")
    ui.dclick(it)
    ui.wait_until(lambda: ui.js("Store.viewer.dimEditing") >= 0, 5, "a double click edits the number")
    ui.settle(200)
    ui.shot("dim-editing")
    ui.key("Ctrl+A")
    ui.type("90.5")
    ui.key("Return")
    ui.wait_until(lambda: ui.js("Store.project.head") == head + 1, 120, "one revision")
    said = ui.js("Store.viewer.dimSaid")
    ui.check("Plate width" in said and "90.50 mm" in said, f"it says which parameter and the size measured: {said}")
    vals = ui.store.get("head")["values"]
    ui.check(abs(vals["w"] - 82.5) < 1e-6, f"Plate width solved to 82.5 (90.5 − 2 × 4): {vals['w']}")
    ui.wait_until(lambda: label_of(ui, 90.5) is not None, 60, "the part rebuilt to 90.5 mm")
    ui.settle(700)
    ui.shot("dim-saved")


def journey_past_the_range_goes_as_far_as_it_can(ui):
    ui.settle(1500)
    it = label_of(ui, 40.0)
    ui.check(it is not None, "the depth's number")
    head = ui.js("Store.project.head")
    ui.dclick(it)
    ui.wait_until(lambda: ui.js("Store.viewer.dimEditing") >= 0, 5, "editing")
    ui.key("Ctrl+A")
    ui.type("500")
    ui.key("Return")
    ui.wait_until(lambda: ui.js("Store.project.head") == head + 1, 120, "saved at the range's end")
    said = ui.js("Store.viewer.dimSaid")
    ui.check("range ends" in said, f"it says the range stopped it: {said}")
    ui.eq(ui.store.get("head")["values"]["d"], 90, "Depth at its maximum")
    ui.settle(900)
    ui.shot("dim-clamped")
    print("DIM", json.dumps(ui.store.get("head")["values"]), flush=True)
    ui.no_warnings()
