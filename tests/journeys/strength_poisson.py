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
