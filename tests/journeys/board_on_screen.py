"""A design made around a circuit board shows the board: in the window, inside the box, in its own colours.

board_import(starting_point=True) makes the generic enclosure around a synthetic KiCad board (form/board/kicad.py write_fixture: an 80 x 50 mm
board, four M3 holes, a USB-C receptacle, a 10 mm capacitor, a pin header). The viewport draws the board as a solid
part (solder mask, component bodies, connector shells, tracks and pads) where it sits on the standoffs; it stays on
screen put together and pulled apart, it is under the pointer where the engine says it is, and hovering it says what
it is and that it is not printed. The "What it holds" switch hides and shows it."""
import tempfile
from pathlib import Path

from _lib import open_project, wait_job

DATA = "fresh"
S = {}


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    from form.board import api, kicad
    f = kicad.write_fixture(Path(tempfile.mkdtemp(prefix="form-board-j-")) / "b.kicad_pcb")
    imp = api.import_board(ui.studio, str(f), name="Board box", use_kicad_step=False, starting_point=True)
    S["pid"] = imp["project"]
    ui.check(not (imp["companion"] or {}).get("error"), f"the board is drawn: {imp['companion']}")
    ui.api("/projects/" + S["pid"] + "/run", {"nodes": [], "force": False})
    wait_job(ui, S["pid"])
    open_project(ui, S["pid"])


def _board_px(ui):
    """Where a point on the board's top, clear of its parts, is on screen (viewport pixels), and the board's top z."""
    b = ui.js("Store.viewer.boards[0]")
    z = b["origin"][2] + 1.6
    return ui.js("(function(){ var p = Store.viewer.designPx(Qt.vector3d(-5, -8, %f)); return p ? [p.x, p.y] : null })()" % z)


def journey_board_on_screen(ui):
    ui.eq(ui.js("Store.viewer.boards.length"), 1, "the design carries its board")
    roles = ui.js("Store.viewer.boards[0].meshes.map(function (m) { return m.role })")
    for r in ("pcb", "parts", "connectors", "copper", "pads"):
        ui.check(r in roles, f"the board is drawn with its {r}: {roles}")
    ui.check(ui.js("Store.viewer.showBoard"), "the board is shown")
    ui.check(ui.js("Store.viewer.refComps.every(function (c) { return c.label !== 'board.step' })"),
             "the board is not drawn a second time as a blueprint outline")
    ui.shot("board-in-box")
    ui.wait_until(lambda: ui.js("Store.viewer.visible"), 30, "the 3D view to show")
    vp = ui.item("viewport")
    ui.run_js("Store.viewer.az = -60; Store.viewer.el = 62")          # look down into the box
    ui.settle(600)
    px = _board_px(ui)
    ui.check(px is not None, "the board's top is in front of the camera")
    ui.hover(vp, px[0] / vp.width(), px[1] / vp.height())
    ui.wait_until(lambda: "not printed" in (ui.js("Store.viewer.boardTip") or ""), 3, "hovering the board to say what it is")
    tip = ui.js("Store.viewer.boardTip")
    ui.check(tip.startswith("Board b.kicad_pcb") and "80 × 50 mm" in tip, f"the label names the board and its size: {tip}")
    ui.shot("board-hovered")

    # put together and pulled apart: the board stays, riding on the box
    for mode in ("assembled", "exploded"):
        ui.run_js("Store.viewer.asmMode = %r" % mode)
        ui.settle(900)
        ui.check(ui.js("Store.viewer.asmOn && Store.viewer.showBoard && Store.viewer.boards.length === 1"), f"the board is on screen {mode}")
        xf = ui.js("(function(){ var x = Store.viewer.shownXf('box'); return x ? [x.pos.x, x.pos.y, x.pos.z] : null })()")
        ui.check(xf is not None, f"the board follows the box {mode}")
        ui.shot("board-" + mode)
    ui.run_js("Store.viewer.asmMode = 'print'")
    ui.settle(400)

    # the "What it holds" switch
    ui.run_js("Store.toggleCompanions()")
    ui.settle(200)
    ui.check(not ui.js("Store.viewer.showBoard"), "hidden with What it holds")
    ui.run_js("Store.toggleCompanions()")
    ui.settle(200)
    ui.check(ui.js("Store.viewer.showBoard"), "shown again")
