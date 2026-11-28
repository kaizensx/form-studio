"""A displacement texture as a feature of a design (docs/TEXTURES.md), from a real build in this journey's data.

A grip gets a knurl (0.4 mm deep, 2 mm pitch, the top and bottom left smooth): one revision whose source has a
mesh_texture() method and two parameters. The stage draws the textured part (the view's mesh carries it); the Bench
lists Texture in Design, current, with the audit of the export mesh (printable: closed, oriented, no
self-intersection). The knurl's depth is a parameter: changing it makes a new revision and the entry goes stale.

FORM_RESULT_CROPS=<dir> saves 200 % crops of the stage and the sheet.
"""
import _results as R
from _lib import mode_key, open_project

DATA = "fresh"

GRIP = '''
from build123d import Cylinder
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Knurled grip"
    params = [Param("d", "Diameter", 24, 10, 60, 1, "mm", "form", "body")]

    @feature("Body")
    def body(self, v, body):
        return Cylinder(v["d"] / 2, 30)
'''


def run(ui):
    from form import texturing
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    st = ui.studio
    pid = R.design(st, "Knurled grip", GRIP)
    p = st.load(pid)
    r = texturing.on_design(st, pid, "knurl", 0.4, 2.0, skip_up_deg=20, skip_down_deg=20, expect_head=p["head"], origin="you")
    ui.eq(r["head"], p["head"] + 1, "the texture is one revision")
    src = st.source_text(st.load(pid))
    ui.check("def mesh_texture" in src and "tex_depth" in src, "a feature with parameters in the source")
    e = R.bench(st, pid, "texture")
    ui.check(e.get("state") == "current", f"the texture's export mesh is audited: {e.get('state')} {e.get('why', '')}")
    ui.check("printable" in (e.get("headline") or "") and "not printable" not in e.get("headline", ""), f"and printable: {e.get('headline')}")
    ui.eq(e.get("chapter"), "design", "listed in Design")
    open_project(ui, pid)
    ui.key(mode_key(1))
    ui.wait_until(lambda: ui.js("!!Store.view && !!Store.view.mesh_texture"), 60, "the textured view")
    ui.check(ui.js("Store.view.mesh_texture.triangles") > 20000, "the stage draws the textured mesh")
    ui.settle(800)
    R.stage_crops(ui, "texture-stage", items=("viewport",))
    ui.key("Ctrl+B")
    # the sheet shows rows or tiles (its own setting): the texture is in either
    name = ui.wait_until(lambda: next((n for n in ("sheet-texture", "tile-texture") if ui.find(name=n)), None), 30,
                         "the texture in the sheet")
    ui.settle(400)
    row = ui.item(name)
    ui.check(ui.sees("Texture", within=row), "the sheet lists the texture")
    R.stage_crops(ui, "texture-sheet", items=(name,))
    ui.key("Escape")
    # the depth is a parameter: a new value is a new revision, and the audit is for the old one
    st.commit(st.load(pid), {"tex_depth": 0.6}, "deeper", "you")
    from form import studies
    ui.check(studies.show(st, st.load(pid), "texture").get("state") != "current", "a new depth makes the audit stale")
