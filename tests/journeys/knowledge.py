"""Project knowledge (wave P): the Overview's Knowledge page. Add a decision with its source and a question, answer the
question, refuse a measurement without how it was measured, make an FMEA from its template and see its coverage, a file
attached; the agent reads the same record (get_project's digest); the palette's search everywhere finds the design by
what it is and finds the note. (The agent's side, get_project's digest and the MCP tools, is tests/test_knowledge.py.)"""
import os
from pathlib import Path

from _lib import make

DATA = "fresh"


def kn(ui, pid):
    return ui.api("/knowledge/" + pid)


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    make(ui, "hook", "Zebra hook", open=False)
    pid = make(ui, "enclosure", "Sensor box")
    ui.run_js("Store.overviewPage = 'knowledge'; Store.overview = true")
    ui.wait_until(lambda: ui.exists("knowledge") and ui.exists("knowledgeAdd"), 10, "the Knowledge page")
    ui.wait_until(lambda: ui.sees("Sensor box", ui.item("knowledgeDescription")), 10, "the description")
    ui.check(ui.sees("a 3D model", ui.item("knowledgeDescription")), "the description says what it is for")
    ui.settle(500)
    # the folded project rail never stands over the sheet (Workspace.sheetL), with the conversation folded or open
    from PySide6.QtCore import QPointF
    for calm in ("true", "false"):
        ui.run_js("Store.talkCalm = %s" % calm)
        ui.settle(500)
        rail, ov = ui.find(name="projectRail"), ui.item("overview")
        if rail is not None and rail.isVisible():
            r = rail.mapToItem(ui.win.contentItem(), QPointF(rail.width(), 0)).x()
            o = ov.mapToItem(ui.win.contentItem(), QPointF(0, 0)).x()
            print(f"RAIL overview at {o:.0f}, rail ends at {r:.0f}, talkCalm {calm}", flush=True)
            ui.check(o >= r + 8, f"the Overview starts right of the project rail ({o:.0f} against the rail's {r:.0f}), talkCalm {calm}")
    ui.run_js("Store.talkCalm = true")
    ui.settle(300)
    ui.shot("knowledge-empty")

    # a decision with where it came from
    ui.fill(ui.item("knowledgeText"), "Vents over the sensor, none over the battery")
    ui.click_text("Decision", ui.item("knowledgeKind"))
    ui.click_text("Specified", ui.item("knowledgeEvidence"))
    ui.check(not ui.item("knowledgeAddBtn").property("enabled"), "specified needs its source first")
    ui.fill(ui.item("knowledgeSource"), "Sensor datasheet, section 4.2")
    ui.click("knowledgeAddBtn")
    ui.wait_until(lambda: any(n["kind"] == "decision" for n in kn(ui, pid)["notes"]), 10, "the decision to be kept")
    d = next(n for n in kn(ui, pid)["notes"] if n["kind"] == "decision")
    ui.eq((d["evidence"], d["source"]["ref"], d["by"]), ("specified", "Sensor datasheet, section 4.2", "person"), "kept as said")

    # a measurement says with what; without it nothing is kept
    ui.fill(ui.item("knowledgeText"), "Board is 85.1 mm wide")
    ui.click_text("Note", ui.item("knowledgeKind"))
    ui.click_text("Measured", ui.item("knowledgeEvidence"))
    ui.check(not ui.item("knowledgeAddBtn").property("enabled"), "a measurement needs how it was measured")
    ui.fill(ui.item("knowledgeSource"), "calipers")
    ui.click("knowledgeAddBtn")
    ui.wait_until(lambda: any(n["kind"] == "measurement" for n in kn(ui, pid)["notes"]), 10, "the measurement")
    m = next(n for n in kn(ui, pid)["notes"] if n["kind"] == "measurement")
    ui.eq((m["evidence"], m["instrument"]), ("measured", "calipers"), "measured, with calipers")

    # a question, then its answer
    ui.fill(ui.item("knowledgeText"), "Which cable gland?")
    ui.click_text("Question", ui.item("knowledgeKind"))
    ui.click("knowledgeAddBtn")
    ui.wait_until(lambda: ui.exists("knowledgeAnswer"), 10, "the open question")
    ui.settle(400)
    ui.shot("knowledge-notes")
    ui.fill(ui.item("knowledgeAnswer"), "PG7")
    ui.click_text("Answer")
    ui.wait_until(lambda: not kn(ui, pid)["open_questions"], 10, "the question to be answered")
    a = next(x for x in kn(ui, pid)["decisions"] if x.get("answer") == "PG7")
    ui.eq(a["evidence"], "specified", "your answer is your word, and settles the question")

    # an FMEA from its template, a file attached (the dialog is the system's: the engine route is what it calls)
    ui.click("knowledgeTemplate_fmea")
    ui.wait_until(lambda: any(x["template"] == "fmea" for x in kn(ui, pid)["docs"]), 10, "the FMEA")
    f = next(x for x in kn(ui, pid)["docs"] if x["template"] == "fmea")
    ui.check(f["coverage"]["rows"] >= 1, f"its rows point at the design's checks: {f['coverage']}")
    ui.check(f["coverage"]["covered"] >= 1, "a passing check covers a row")
    tmp = Path(os.environ["FORM_UITEST_TMP"]) / "gland.pdf"
    tmp.write_bytes(b"%PDF-1.4 gland")
    ui.api("/knowledge/" + pid + "/files", {"path": str(tmp)})
    ui.run_js("Store.overview = false")
    ui.settle(200)
    ui.run_js("Store.overview = true")
    ui.wait_until(lambda: ui.sees("rows covered by a passing check", ui.item("knowledge")), 10, "the coverage line")
    ui.settle(500)
    ui.shot("knowledge-docs")

    ui.check(ui.sees("gland.pdf", ui.item("knowledge")), "the attached file is listed")
    st = ui.api("/knowledge/" + pid)
    ui.check(any("PG7" in (n.get("answer") or "") for n in st["notes"]), "the answer is kept")
    ui.run_js("Store.overview = false")

    # search everywhere: by what it is, and the note
    ui.run_js("Store.paletteOpen = true")
    ui.wait_until(lambda: ui.store.get("paletteOpen") is True, 3, "the palette")
    ui.settle(200)
    ui.key("Tab")
    ui.type("box for a board")
    ui.wait_until(lambda: any(r["text"] == "Sensor box" and r["g"] == "Everywhere" for r in listed(ui)), 10, "the design found by what it is")
    ui.settle(400)
    ui.shot("knowledge-search")
    ui.clear()
    ui.type("battery vents")
    ui.wait_until(lambda: any("battery" in r["text"] for r in listed(ui)), 10, "the decision found")
    ui.key("Escape")


def listed(ui):
    v = ui.item("palette").property("listed")
    return list(v.toVariant() if hasattr(v, "toVariant") else v)
