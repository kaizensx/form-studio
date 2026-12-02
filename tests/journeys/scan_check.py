"""A scan of the made part checked against the design (docs/SCAN_CHECK.md), from a real check in this journey's data.

A grip is designed; its own surface, turned, moved, with noise and a 0.3 mm bump, stands in for the scan. The check
runs in the engine (alignment, deviation, regions, thickness); in Check, selecting *Scan check* draws the scan on the
part, coloured by its signed deviation, the strip carries the diverging scale with the tolerance and says how it is
known (the scan's accuracy ASSUMED), and the card lists the numbers and the bump as extra material.

FORM_RESULT_CROPS=<dir> saves 200 % crops of the stage, the strip and the card.
"""
import numpy as np

import _results as R
from _lib import mode_key, open_project

DATA = "fresh"

GRIP = '''
from build123d import Box, Cylinder, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Grip"
    params = [Param("d", "Diameter", 24, 10, 60, 1, "mm", "form", "body")]

    @feature("Body")
    def body(self, v, body):
        return Cylinder(v["d"] / 2, 30) - Pos(6, 0, 10) * Box(4, 4, 12)
'''


def res(ui, expr="Results.kind"):
    return ui.js(expr)


def run(ui):
    import os
    from form import procmesh, scan
    from form.craft.meshtex import write_stl
    from form.scan.align import _rot
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    st = ui.studio
    pid = R.design(st, "Grip", GRIP)
    tmp = os.environ.get("FORM_UITEST_TMP") or "."
    dense = os.path.join(tmp, "grip-dense.stl")
    procmesh.mesh_design(st, pid, target_mm=0.8, chord_mm=0.02, out=dense)
    V, F, _ = scan.load(dense)
    bump = np.linalg.norm(V - [0, -12, 15], axis=1) < 4           # on the side the camera faces
    nrm = V[bump] * [1, 1, 0]
    V[bump] += 0.3 * nrm / np.linalg.norm(nrm, axis=1, keepdims=True)
    V = (V + np.random.default_rng(1).normal(0, 0.01, V.shape)) @ _rot(np.array([0.2, 0.4, -0.3])).T + 5
    f = os.path.join(tmp, "grip-scan.stl")
    write_stl(f, V, F)
    c = scan.check(st, pid, f, tol=0.1)
    ui.check(any(x["kind"] == "extra material" for x in c["regions"]), "the bump is found as extra material")
    from form import studies
    e = studies.show(st, st.load(pid), "scan_check")
    ui.check(e.get("state") == "current", f"the check is current: {e.get('state')} {e.get('why', '')}")
    open_project(ui, pid)
    ui.key(mode_key(2))
    ui.wait_until(lambda: ui.find(name="bench-scan_check"), 15, "the scan check row")
    ui.settle(500)
    ui.scroll_to(ui.item("bench-scan_check"), 0.4)
    ui.click("bench-scan_check", 0.3, 0.5)
    ui.wait_until(lambda: res(ui, "Results.id") == "scan_check" and res(ui, "!!Results.r && !Results.busy"), 120, "the scan's view")
    ui.wait_until(lambda: res(ui) == "scan", 10, f"the scan drawn ({res(ui, 'Results.r.state')}: {res(ui, 'Results.r.why')})")
    ui.settle(600)
    lay = "Store.viewer.resultLayer"
    ui.check(res(ui, lay + ".covers"), "the scan stands in for the clay part")
    ui.check(res(ui, lay + ".scanLayer.scanGeo.triangles") > 1000, "with the scan's own triangles")
    strip = " ".join(ui.texts(ui.item("legendStrip"))) + " " + R.limits(ui)
    ui.check("Deviation from the design" in strip, "the strip names the deviation")
    ui.check(ui.find(name="scanScale") is not None and ui.item("scanScale").isVisible(), "with its diverging scale")
    ui.check("tolerance" in strip and "missing" in strip and "extra" in strip, "the tolerance and both ends named")
    ui.check("ASSUMED" in strip or "ASSUMED" in R.limits(ui), "it says the scan's accuracy is assumed")
    card = ui.item("benchCard")
    ui.check(ui.sees("Extra material", within=card), "the card lists the bump")
    ui.check(ui.sees("Uncertainty", within=card), "and the uncertainty")
    R.stage_crops(ui, "scan-check")
