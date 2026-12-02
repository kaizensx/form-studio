"""Hand features changed after they are made, from their property card, and the design's code edited in the code pane.

A 60 x 40 x 10 plate made by hand (x 0..60, y 0..40, z 0..10) with a fillet, a hole and a mirror:
  - the fillet's edges picked again: Pick again shows the part as it stood before the fillet, each click on the stage
    adds an edge, Done sends them; the kernel previews the change in volume; OK saves one revision; Undo puts the
    head back;
  - the hole's standard changed in place (Clearance M3 to Tapped M4, counterbore): its sizes come from the standard,
    the card shows the computed change, OK writes the parameters with their source;
  - the mirror's plane put on a face picked on the stage;
  - the code pane: Source shows the coloured code with the open feature's method lit; the Edit switch makes it
    editable; Rebuild saves the changed method as one revision, the features before it from their checkpoints.
With FORM_CRAFT_OUT set, 200 % crops are written there (repick-*.png, code-*.png)."""
from _lib import open_project, wait_job
from pro_surfaces import crop

DATA = "fresh"
S = {}


def head(ui):
    return ui.api("/projects/" + S["pid"])["project"]["head"]


def model(ui, body):
    r = ui.api("/projects/%s/model" % S["pid"], {**body, "expect_head": head(ui)})
    ui.check(r.get("feature"), f"made by hand: {r}")
    wait_job(ui, S["pid"])
    return r["feature"]


def card_vol(ui):
    t = str(ui.item("cardVolume").property("text"))
    if "mm³" not in t:
        return None
    return float(t.split(" mm³")[0].replace("−", "-").replace("+", "").replace(",", ""))


def refused(ui):
    """The card's refusal (the kernel's reason), or None while it shows none."""
    r = ui.find(name="cardRefused")
    return str(r.property("text")) if r is not None and r.property("visible") else None


def settled(ui, what):
    ui.wait_until(lambda: not ui.item("featureCard").property("pending")
                  and (ui.item("cardVolume").property("text").endswith("mm³ of material") or refused(ui) is not None),
                  120, what)


def open_feature(ui, fid):
    ui.run_js("Store.refresh(true)")
    ui.wait_until(lambda: ui.exists("feature-" + fid), 20, "the line of " + fid)
    ui.scroll_to(ui.item("feature-" + fid), 0.5)
    ui.click("feature-" + fid, 0.4, 0.5)
    return ui.wait_until(lambda: ui.find(name="featureCard"), 5, "the card of " + fid)


def journey_setup(ui):
    from form import handsketch, modelling
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    plate, _ = handsketch.apply_ops(handsketch.empty(None), [{"op": "add_rect", "at": [0, 0], "size": [60, 40]}])
    p = modelling.start_from_sketch(ui.studio, "Repick plate", plate, "extrude", depth=10)
    S["pid"] = p["id"]
    ui.api("/projects/" + p["id"] + "/run", {"nodes": [], "force": False})
    wait_job(ui, S["pid"])
    S["fillet"] = model(ui, {"kind": "fillet", "picks": [{"at": [0, 0, 5]}], "radius": 2})
    S["hole"] = model(ui, {"kind": "hole", "picks": [{"at": [30, 20, 10]}], "standard": "clearance", "size": "M3"})
    open_project(ui, S["pid"])
    ui.wait_until(lambda: ui.exists("feature-" + S["hole"]), 20, "the tree")
    ui.settle(600)


def journey_fillet_edges_picked_again(ui):
    h0 = head(ui)
    card = open_feature(ui, S["fillet"])
    btn = ui.wait_until(lambda: ui.find(name="cardPicks-edges_at"), 10, "Pick again")
    ui.check(ui.sees("1 picked edge", within=card), "the card says how many edges it was made on")
    ui.click(btn)
    ui.wait_until(lambda: ui.js("!!Store.facePick && Store.pickKeep && Store.selMode === 'edge'"), 3, "the stage takes edges")
    ui.wait_until(lambda: card.property("before") is True, 3, "the part before the fillet on the stage")
    # two edges, as the viewport hands picks over (Viewport.selPicked: the surface point under the pointer)
    ui.run_js("Store.selAdd([{ kind: 'edge', at: [0, 0, 5], part: '' }], false)")
    ui.run_js("Store.selAdd([{ kind: 'edge', at: [60, 0, 5], part: '' }], false)")
    ui.wait_until(lambda: ui.sees("Use 2 edges", within=card), 3, "Done counts what was picked")
    ui.check(ui.js("!!Store.facePick"), "picking goes on until Done")
    crop(ui, card, "repick-picking")
    ui.click("cardPicks-edges_at")
    ui.wait_until(lambda: not ui.js("!!Store.facePick"), 3, "Done ends the picking")
    settled(ui, "the kernel's preview")
    one = (2 * 2 - 3.141592653589793 * 4 / 4) * 10
    v = card_vol(ui)
    ui.check(v is not None and abs(v + one) < 0.1, f"one more edge rounded: −{one:.1f} mm³, computed: {v}")
    ui.check(ui.sees("2 edges picked again", within=card), "the card says what the kernel built")
    ui.eq(head(ui), h0, "nothing saved yet")
    crop(ui, card, "repick-fillet-preview")
    ui.wait_until(lambda: ui.item("cardOk").property("enabled"), 20, "OK")
    ui.click("cardOk")
    ui.wait_until(lambda: head(ui) > h0, 120, "one revision (a new head; numbers go on after an undo)")
    wait_job(ui, S["pid"])
    ui.run_js("Store.refresh(true)")
    ui.wait_until(lambda: ui.find(name="cardUndo") is not None and ui.item("cardUndo").property("visible"), 20, "Undo")
    crop(ui, card, "repick-fillet-saved")
    ui.click("cardUndo")
    ui.wait_until(lambda: head(ui) == h0, 30, "Undo puts the head back")
    wait_job(ui, S["pid"])


def journey_hole_standard_in_place(ui):
    h0 = head(ui)
    card = open_feature(ui, S["hole"])
    seg = ui.wait_until(lambda: ui.find(name="cardSeg-standard"), 10, "the standard")
    ui.check(ui.sees("Clearance", within=seg), "made as a clearance hole")
    ui.click_text("Tapped", within=seg)
    settled(ui, "the tapped preview")
    size = ui.wait_until(lambda: ui.find(name="cardMenu-size"), 5, "the screw size")
    ui.click(size)
    pick = ui.wait_until(lambda: ui.find(name="cardMenuPick-M4"), 4, "M4 in the menu")
    ui.click(pick)
    ui.click_text("Counterbore", within=ui.item("cardSeg-style"))
    settled(ui, "the M4 counterbored preview")
    ui.check(refused(ui) is None, str(refused(ui)))
    ui.check(ui.sees("M4 tap-drill hole, counterbore", within=card), "the card names what the standard gives")
    crop(ui, card, "repick-hole-preview")
    ui.wait_until(lambda: ui.item("cardOk").property("enabled"), 20, "OK")
    ui.click("cardOk")
    ui.wait_until(lambda: head(ui) > h0, 120, "one revision (a new head; numbers go on after an undo)")
    vals = ui.api("/projects/" + S["pid"])["project"]["revisions"][-1]["values"]
    ui.check(abs(vals[S["hole"] + "_d"] - 3.3) < 0.01, f"the M4 tap drill: {vals.get(S['hole'] + '_d')}")
    ui.check(S["hole"] + "_head_depth" in vals, "the counterbore's depth is a parameter")
    wait_job(ui, S["pid"])
    ui.run_js("Store.select('')")
    ui.settle(300)


def journey_mirror_on_a_picked_face(ui):
    S["mirror"] = model(ui, {"kind": "mirror", "options": {"plane": "YZ"}, "plane": "YZ"})
    h0 = head(ui)
    card = open_feature(ui, S["mirror"])
    pick = ui.wait_until(lambda: ui.find(name="cardPick-plane_at"), 10, "On a face")
    ui.click(pick)
    ui.wait_until(lambda: ui.js("!!Store.facePick && Store.selecting"), 3, "the stage waits for the face")
    ui.run_js("Store.selAdd([{ kind: 'face', at: [60, 20, 5], part: '' }], false)")
    settled(ui, "the mirror on the face")
    ui.check(ui.sees("the plane on a picked face", within=card), "the card says it")
    crop(ui, card, "repick-mirror-preview")
    ui.click("cardOk")
    ui.wait_until(lambda: head(ui) > h0, 120, "one revision (a new head; numbers go on after an undo)")
    wait_job(ui, S["pid"])
    ui.run_js("Store.select('')")
    ui.settle(300)


def journey_code_pane(ui):
    h0 = head(ui)
    ui.run_js("Store.refresh(true)")
    ui.click_text("Source", within=ui.item("treeLower"))
    pane = ui.wait_until(lambda: ui.find(name="treeSource"), 10, "the code pane")
    ui.wait_until(lambda: pane.property("visible"), 10, "the source shown")
    ui.click("feature-" + S["hole"], 0.4, 0.5)
    ui.wait_until(lambda: ui.item("codeLit").property("visible"), 5, "the hole's method lit")
    lit = pane.property("lit")
    lit = lit.toVariant() if hasattr(lit, "toVariant") else lit
    ui.check(lit and lit[0] > 1, f"its lines: {lit}")
    ui.check(ui.item("codeText").property("readOnly") is True, "read-only until the switch")
    ui.settle(300)
    ui.scroll_to(pane, 0.3)
    ui.settle(300)
    crop(ui, pane, "code-read")
    ui.click("codeEdit")
    ui.wait_until(lambda: ui.item("codeText").property("readOnly") is False, 3, "Edit makes it editable")
    # the hole goes 4 mm deep instead of through: the method's text, as a person would type it
    src = str(ui.item("codeText").property("text"))
    old = 'v["%s_depth"]' % S["hole"]
    ui.check(old in src, "the hole's call in the source")
    ui.item("codeText").setProperty("text", src.replace(old, old + " + 4", 1))
    ui.wait_until(lambda: pane.property("changed") is True, 3, "the edit is pending")
    ui.click("codePreview")
    ui.wait_until(lambda: not pane.property("busy"), 120, "the preview")
    ui.scroll_to(pane, 0.3)
    ui.settle(300)
    crop(ui, pane, "code-edit")
    ui.click("codeRebuild")
    ui.wait_until(lambda: head(ui) > h0, 120, "Rebuild saved one revision")
    ui.wait_until(lambda: ui.item("codeText").property("readOnly") is True, 10, "back to read-only")
    wait_job(ui, S["pid"])
    ui.click("codeFull")
    ui.settle(400)
    crop(ui, pane, "code-full")
