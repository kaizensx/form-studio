"""A strength study on a material whose Poisson's ratio no source gives (PETG): the setup asks for it, with where it is
from, and Save waits for a value in (0, 0.5). A material with a sourced value (PLA) needs nothing more."""
from _lib import make


def run(ui):
    pid = make(ui, "gridfinity_bin", "Poisson bin")
    ui.run_js("Store.benchDo(Store.benchEntry('strength'))")
    ui.wait_until(lambda: ui.exists("strengthSetup"), 20, "the strength setup")
    setup = ui.item("strengthSetup")
    setup.setProperty("material", "PETG")
    ui.settle(300)
    ui.check(setup.property("needPoisson") is True, "PETG has no sourced Poisson's ratio: the setup asks for it")
    ui.check(ui.exists("strengthPoisson"), "the Poisson field is shown")
    ui.fill("strengthPoissonValue", "0.38")
    ui.fill("strengthPoissonFrom", "datasheet p. 2")
    ui.settle(300)
    ui.check(setup.property("poissonOk") is True, "a value in (0, 0.5) is accepted")
    ui.shot("strength-poisson-petg")
    setup.setProperty("material", "PLA")
    ui.settle(300)
    ui.check(setup.property("needPoisson") is False, "PLA's Poisson's ratio has a source: nothing more is asked")
    ui.shot("strength-poisson-pla")
    # Young's modulus too: the woods and alloy steel 4140 have neither value sourced, PTFE has no modulus
    for key, e_, nu in (("OAK", True, True), ("STEEL-4140", True, True), ("PTFE", True, False)):
        setup.setProperty("material", key)
        ui.settle(250)
        ui.check(setup.property("needE") is e_ and setup.property("needPoisson") is nu, f"{key}: asks for E={e_}, Poisson={nu}")
    ui.check(ui.exists("strengthModulusValue"), "the Young's modulus field is shown")
    ui.shot("strength-modulus-ptfe")
    ui.run_js("Store.strengthSetup = null")
    ui.settle(300)

    # a study that cannot run (PETG, no Poisson's ratio): "Set the material" opens the setup on that study, and Save
    # replaces it; the row never adds a second study beside the one it cannot run
    st = ui.api("/projects/" + pid + "/strength_define", {"definition": {
        "kind": "static", "name": "Hook load", "material": "PETG",
        "fixtures": [{"type": "fixed", "faces": [[0, 0, 0]]}],
        "loads": [{"type": "force", "faces": [[0, 0, 10]], "vector": [0, 0, -120]}]}})
    sid = st["study"]["id"]
    ui.run_js("Store.loadBench()")
    ui.wait_until(lambda: len((ui.js("Store.benchEntry('strength')") or {}).get("studies") or []) == 1, 15, "the row to list the study")
    ui.check(ui.js("Store.benchEntry('strength').state") == "unavailable", "the row says it cannot run yet")
    nxt = ui.js("Store.benchEntry('strength').next")
    ui.check(nxt.get("kind") == "setup" and nxt.get("edit") == sid, f"the step opens the setup on the study: {nxt}")
    ui.run_js("Store.benchDo(Store.benchEntry('strength'))")
    ui.wait_until(lambda: ui.exists("strengthSetup"), 20, "the strength setup on the study")
    setup = ui.item("strengthSetup")
    ui.settle(300)
    ui.check(setup.property("editId") == sid, "the setup edits the study, not a new one")
    ui.check(len(ui.find_all(name="strengthHeld")) == 1 and len(ui.find_all(name="strengthLoad")) == 1,
             "its held face and its load are listed")
    ui.check(setup.property("needPoisson") is True, "PETG's Poisson's ratio is asked for")
    ui.fill("strengthPoissonValue", "0.38")
    ui.fill("strengthPoissonFrom", "datasheet p. 2")
    ui.settle(300)
    ui.shot("strength-edit-petg")
    ui.click("strengthSave")
    ui.wait_until(lambda: not ui.exists("strengthSetup"), 15, "the setup to close on Save")
    defs = ui.api("/projects/" + pid)["project"].get("strength") or {}
    ui.check(list(defs) == [sid], f"still one study, the same one: {list(defs)}")
    mat = defs[sid].get("material") or {}
    ui.check(isinstance(mat, dict) and mat.get("poisson") == 0.38 and mat.get("source") == "datasheet p. 2",
             f"the value is kept with its source: {mat}")
    ui.check(len(defs[sid]["loads"]) == 1 and abs(defs[sid]["loads"][0]["vector"][2] + 120) < 1e-6, "the load is kept")

    # the card lists the study with Edit and Remove; Remove takes it out
    ui.run_js("Store.setStage('prove'); Store.benchPick(Store.benchChapter(Store.benchEntry('strength')), Store.benchEntry('strength'))")
    ui.wait_until(lambda: ui.exists("cardStudyRemove"), 15, "the study's Remove in the card")
    ui.shot("strength-card-studies")
    ui.click("cardStudyRemove")
    ui.wait_until(lambda: not (ui.api("/projects/" + pid)["project"].get("strength") or {}), 15, "the study to be removed")
    ui.check(True, "Remove takes the study out of the design")
