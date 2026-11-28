"""The parts catalogue and the service preflight in the window: search the catalogue, pick a maker part, see it over
its mating cut with its documents, place it on a picked point (one revision: the holes cut, the part in the parts
list, its fit checked), then check the plate's profile against a cut service's dated limits and open the fetch plan
without fetching. Every outcome is read back from the engine."""
from _lib import open_project, open_sheet_wait, sheet, wait_job

DATA = "fresh"
S = {}

SOURCE = '''
"""A plate for the catalogue journey."""
from build123d import Align, Box
from form.recipes.base import Feature, Param, Recipe, Stage


class Plate(Recipe):
    title, summary = "Plate", "A plain 3 mm plate."
    params = [Param("w", "Width", 120, 60, 200, 1, "mm", "form", "body")]
    features = [Feature("body", "Body", "structure")]

    def build(self, v):
        return [Stage("body", Box(v["w"], 80, 3.175, align=(Align.CENTER, Align.CENTER, Align.MIN)))]
'''


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    d = ui.studio.create_design("Catalogue plate", SOURCE, purpose="model")
    S["pid"] = d["id"]
    ui.api("/projects/" + d["id"] + "/run", {"nodes": [], "force": False})
    wait_job(ui, S["pid"])
    open_project(ui, S["pid"])


def journey_search_pick_and_place(ui):
    pid = S["pid"]
    head0 = ui.api("/projects/" + pid)["project"]["head"]
    ui.js('Store.openSheet("catalogue", { item: { on: [0, 0, 3.175], normal: [0, 0, 1] } })')
    open_sheet_wait(ui, "catalogue")
    ui.wait_until(lambda: ui.exists("catalogueItem-0"), 10, "the catalogue's list")
    ui.shot("catalogue-all")
    ui.fill("catalogueSearch", "mgn12h", enter=True)
    ui.wait_until(lambda: ui.sees("HIWIN MGN12H linear guide block", within=ui.item("catalogueList")), 10, "MGN12H listed")
    ui.click("catalogueItem-0")
    ui.wait_until(lambda: ui.sees("Documents", within=ui.item("catalogueSheet")), 10, "the part's documents")
    ui.wait_until(lambda: ui.sees("read 2026-11-28", within=ui.item("catalogueSheet")), 10, "the date it was read")
    ui.settle(1500)                                   # the preview is built in the worker
    ui.shot("catalogue-mgn12h")
    ui.click("cataloguePlace")
    ui.wait_until(lambda: sheet(ui) is None, 60, "the sheet to close after placing")
    ui.wait_until(lambda: ui.api("/projects/" + pid)["project"]["head"] == head0 + 1, 60, "a new revision")
    placed = ui.api("/projects/" + pid + "/parts")["placements"]
    ui.eq([q["spec"]["family"] for q in placed], ["mgn_block"])
    ui.eq(placed[0]["spec"]["size"], "MGN12H")
    fit = ui.api("/projects/" + pid + "/parts/fit")["rows"]
    ui.eq(fit[0]["status"], "PASS")
    b = ui.api("/projects/" + pid + "/bom?made=0")
    g = [x for x in b["purchased"] if x["family"] == "mgn_block"][0]
    ui.check("HIWIN" in g["source_table"] and "read 2026-11-28" in g["source_table"], "the parts list names the document")


def journey_service_preflight(ui):
    pid = S["pid"]
    ui.js('Store.openSheet("servicePreflight")')
    open_sheet_wait(ui, "servicePreflight")
    ui.wait_until(lambda: ui.sees("Material", within=ui.item("servicePreflightSheet")), 10, "the sheet's choices")
    ui.click("preflightRun")
    ui.wait_until(lambda: ui.exists("preflightRow-0"), 120, "the preflight rows")
    ui.settle(400)
    ui.shot("service-preflight")
    r = ui.api("/projects/" + pid + "/service?material=al_5052_h32")
    ids = {x["id"]: x for x in r["rows"]}
    ui.eq(ids["svc.thickness"]["status"], "pass")
    ui.check(all(x.get("mark") for x in r["rows"]), "every row has its mark")
    ui.eq(r["sent"], False)
    ui.click("preflightFetchPlan")
    ui.wait_until(lambda: ui.sees("https://sendcutsend.com/materials/min-max/", within=ui.item("servicePreflightSheet")),
                  6, "the pages a fetch would read")
    ui.shot("service-fetch-plan")
    ui.check(ui.exists("preflightFetch"), "the second step is a button the person clicks")
    ui.key("Escape")
    ui.wait_until(lambda: sheet(ui) is None, 4, "the sheet to close")
