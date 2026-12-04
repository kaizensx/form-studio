"""The agent designs the enclosure; the board flow gives it the facts, a skeleton and a gate (form/board, WP1).

board_import makes no shell: it returns the board's facts, the fit contract and a skeleton source. Two enclosures
an agent might write on that skeleton (a wall-mount box with keyholes and a separate lid printed beside it; a
handheld clamshell whose lid prints turned over, with a post that presses the button) are built here as
FeatureDesign code; the board comes into each design by the BOARD in its code, is drawn in the part that holds it,
and board_check passes on both. A misaligned opening fails the contract; board_place never rewrites the agent's code
and says what moved by how much; starting_point=True still gives the generic enclosure, labelled so."""
import atexit
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
TMP = tempfile.mkdtemp(prefix="form-board-agent-")
atexit.register(shutil.rmtree, TMP, True)

from form.board import api, kicad, skeleton  # noqa: E402

# a 70 x 40 mm IR remote board: a horizontal IR LED and an IR receiver at the back edge, a button and a power LED on
# top, a USB-C receptacle at the front edge, four M3 holes (numbers made up for the test)
EXTRA = (
    {"ref": "D1", "footprint": "LED_THT:LED_D5.0mm_Horizontal_O1.27mm_Z3.0mm", "value": "TSAL6100", "at": (20, 3),
     "courtyard": (-3.2, -3.2, 3.2, 3.0), "height": 6.0},
    {"ref": "U2", "footprint": "OptoDevice:Vishay_MINICAST-3Pin", "value": "TSOP38238", "at": (50, 3),
     "courtyard": (-3.5, -2.5, 3.5, 2.5), "height": 6.95},
    {"ref": "SW1", "footprint": "Button_Switch_SMD:SW_SPST_TL3342", "value": "SEND", "at": (30, 25),
     "courtyard": (-2.6, -2.6, 2.6, 2.6), "height": 1.5},
    {"ref": "D2", "footprint": "LED_SMD:LED_0603_1608Metric", "value": "PWR", "at": (45, 25),
     "courtyard": (-1.5, -0.8, 1.5, 0.8), "height": 0.8},
)
HOLES = ((3.5, 3.5), (66.5, 3.5), (3.5, 36.5), (66.5, 36.5))


def board_file(name="ir.kicad_pcb", **kw) -> Path:
    d = Path(TMP) / "boards"
    d.mkdir(exist_ok=True)
    extra = kw.pop("extra", EXTRA)
    return kicad.write_fixture(d / name, w=70, d=40, holes=HOLES, usb_x=kw.pop("usb_x", 35), parts=False, extra=extra, **kw)


# ---- two enclosures an agent writes on the skeleton (appended to the class) -----------------------------------------
WALL = '''
    def setup(self, v):
        lay = self.board_layout(v)
        cav = extent(v["clearance"])
        w = 2.4
        out = [cav[0] - w, cav[1] - w, cav[2] + w, cav[3] + w]
        return {"zb": lay["board_z"], "H": lay["H"], "cav": cav, "out": out, "w": w, "X0": out[2] - out[0] + 10}

    @feature("Wall box", role="structure")
    def shell(self, v, body):
        g = self.ctx
        o, c = g["out"], g["cav"]
        box = Pos((o[0] + o[2]) / 2, (o[1] + o[3]) / 2, 0) * Box(o[2] - o[0], o[3] - o[1], g["H"], align=A)
        box = fillet(box.edges().filter_by(Axis.Z), 3.0)
        return box - Pos((c[0] + c[2]) / 2, (c[1] + c[3]) / 2, v["floor"]) * Box(c[2] - c[0], c[3] - c[1], g["H"], align=A)

    @feature("Standoffs", role="interface")
    def standoffs(self, v, body):
        for h in BOARD["holes"]:
            body = body + Pos(h["x"], h["y"], v["floor"] - 0.01) * Cylinder(v["standoff_d"] / 2, v["standoff_h"] + 0.01, align=A)
        return body

    @feature("Inserts", role="interface")
    def inserts(self, v, body):
        for q in self.std_parts(v):
            body = placement.apply(body, q)
        return body

    @feature("Wall openings", role="access")
    def wall_openings(self, v, body):
        for o in openings(self.ctx["zb"]):
            if o["dir"] == "up":
                continue
            (x, y, z), (w, h) = o["at"], o["size"]
            s = 1 if o["dir"] in ("+x", "+y") else -1
            if o["dir"] in ("-y", "+y"):
                body = body - Pos(x + @@SHIFT@@, y + s * 8, z) * Box(w, 16, h)
            else:
                body = body - Pos(x + s * 8, y, z) * Box(16, w, h)
        return body

    @feature("Keyholes", role="interface", doc="Two keyhole slots in the back for screws in the wall.")
    def keyholes(self, v, body):
        for x in (-18.0, 18.0):
            body = body - Pos(x, 4, -1) * Cylinder(4.0, v["floor"] + 2, align=A)
            body = body - Pos(x, 0, -1) * Box(4.2, 8, v["floor"] + 2, align=A)
        return body

    @feature("Lid", role="structure", doc="A flat lid printed beside the box.")
    def lid(self, v, body):
        g = self.ctx
        o = g["out"]
        plate = Pos((o[0] + o[2]) / 2 + g["X0"], (o[1] + o[3]) / 2, 0) * Box(o[2] - o[0], o[3] - o[1], 2.0, align=A)
        plate = fillet(plate.edges().filter_by(Axis.Z), 3.0)
        for f in openings(g["zb"]):
            if f["dir"] != "up":
                continue
            x, y, _z = f["at"]
            d = f.get("d") or 4.5
            plate = plate - Pos(x + g["X0"], y, -1) * Cylinder(d / 2, 4, align=A)
        return body + plate

    def assembly(self, v):
        g = self.setup(v)
        o = g["out"]
        return Assembly(parts=[Part("box", "Box", (o[0] + 1.0, 0.0, 1.0)),
                               Part("lid", "Lid", (o[0] + 1.0 + g["X0"], 0.0, 1.0), move=(-g["X0"], 0.0, g["H"]))],
                        hardware=self.bought(v))
'''

HANDHELD = '''
    def setup(self, v):
        lay = self.board_layout(v)
        cav = extent(v["clearance"])
        w = 2.0
        out = [cav[0] - w, cav[1] - w, cav[2] + w, cav[3] + w]
        return {"zb": lay["board_z"], "zt": lay["board_top"], "H": lay["H"], "cav": cav, "out": out,
                "X0": out[2] - out[0] + 12}

    def pebble(self, o, h, r):
        b = Pos((o[0] + o[2]) / 2, (o[1] + o[3]) / 2, 0) * Box(o[2] - o[0], o[3] - o[1], h, align=A)
        b = fillet(b.edges().filter_by(Axis.Z), r)
        return fillet(b.edges().group_by(Axis.Z)[0], 2.5)

    @feature("Bottom shell", role="structure", doc="A soft pebble that fills the hand.")
    def bottom(self, v, body):
        g = self.ctx
        c = g["cav"]
        shell = self.pebble(g["out"], g["H"], 9.0)
        return shell - Pos((c[0] + c[2]) / 2, (c[1] + c[3]) / 2, v["floor"]) * Box(c[2] - c[0], c[3] - c[1], g["H"], align=A)

    @feature("Bosses", role="interface")
    def bosses(self, v, body):
        for h in BOARD["holes"]:
            body = body + Pos(h["x"], h["y"], v["floor"] - 0.01) * Cylinder(v["standoff_d"] / 2, v["standoff_h"] + 0.01, align=A)
        for q in self.std_parts(v):
            body = placement.apply(body, q)
        return body

    @feature("End openings", role="access", doc="The IR window and the receiver's lens at the nose, USB-C at the tail.")
    def ends(self, v, body):
        for o in openings(self.ctx["zb"]):
            if o["dir"] in ("-y", "+y"):
                (x, y, z), (w, h) = o["at"], o["size"]
                body = body - Pos(x, y + (6 if o["dir"] == "+y" else -6), z) * extrude(Plane.XZ * RectangleRounded(w, h, 1.0), amount=6, both=True)
        return body

    @feature("Top shell", role="structure", doc="Printed turned over beside the bottom, inner face up.")
    def top(self, v, body):
        g = self.ctx
        o = g["out"]
        plate = Pos((o[0] + o[2]) / 2 + g["X0"], -(o[1] + o[3]) / 2, 0) * Box(o[2] - o[0], o[3] - o[1], 2.2, align=A)
        plate = fillet(plate.edges().filter_by(Axis.Z), 9.0)
        for f in openings(g["zb"]):
            if f["dir"] != "up":
                continue
            x, y, _z = f["at"]
            if f["kind"] == "button":
                gap = 0.3
                L = g["H"] - (f["top"] + gap)
                plate = plate + Pos(x + g["X0"], -y, 2.2 - 0.01) * Cylinder(1.8, L + 0.01, align=A)
            else:
                plate = plate - Pos(x + g["X0"], -y, -1) * Cylinder((f.get("d") or 3.0) / 2, 5, align=A)
        return body + plate

    def assembly(self, v):
        g = self.setup(v)
        o = g["out"]
        return Assembly(parts=[Part("bottom", "Bottom", (o[0] + 0.8, 0.0, 1.0)),
                               Part("top", "Top", (o[0] + 0.8 + g["X0"], 0.0, 1.0), move=(g["X0"] * -1, 0.0, g["H"] + 2.2),
                                    rotate=(180, 0, 0))],
                        hardware=self.bought(v))
'''


def agent_source(sk: str, body: str, shift: float = 0.0, solids: int = 2, part: str = "box") -> str:
    s = sk.replace("    solids = 1 ", f"    solids = {solids} ").replace('"board_part": "box"', f'"board_part": "{part}"')
    return s + body.replace("@@SHIFT@@", repr(shift))


class Skeleton(unittest.TestCase):
    def test_no_shell_and_the_contract(self):
        from form.board import model
        board = api.read(board_file())
        sk = skeleton.source(board, "IR remote")
        self.assertIn("BOARD = ", sk)
        self.assertIn("FIT = ", sk)
        self.assertNotIn("@feature", sk.split("# ---- the enclosure")[0].split("class Design")[1])   # no geometry
        ids = [c["id"] for c in skeleton.contract(board)]
        for want in ("board.walls", "board.standoff.H1", "board.connector.J1", "board.face.D1", "board.face.U2",
                     "board.face.SW1", "board.face.D2"):
            self.assertIn(want, ids)
        f = skeleton.facts(board)
        self.assertEqual(f["mounting_holes"][0]["screw"], "M3")
        self.assertIn("insert", f["mounting_holes"][0])
        self.assertEqual([p["ref"] for p in f["plugs"]], ["J1"])
        self.assertEqual({x["ref"]: x["looks"] for x in model.faces(board)}["D1"], "+y")

    def test_deltas_name_what_moved(self):
        from form.board import enclosure
        a = enclosure.board_constant(api.read(board_file("a.kicad_pcb")))
        b = enclosure.board_constant(api.read(board_file("b.kicad_pcb", usb_x=40)))
        mv = {m["id"]: m for m in skeleton.deltas(a, b)}
        self.assertEqual(mv["board.connector.J1"]["moved"], {"x": 5.0})
        self.assertIn("x +5.00 mm", mv["board.connector.J1"]["text"])


class AgentEnclosures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["FORM_DATA"] = str(Path(TMP) / "data")
        cls.old_cli = os.environ.get("FORM_KICAD_CLI")
        os.environ["FORM_KICAD_CLI"] = str(Path(TMP) / "no-such-kicad-cli")    # these tests never run KiCad
        from form import config
        from form.studio import Studio
        cls.st = Studio(config.load())
        cls.src = board_file()
        cls.imp = api.import_board(cls.st, str(cls.src), name="IR remote")

    @classmethod
    def tearDownClass(cls):
        if cls.old_cli is None:
            os.environ.pop("FORM_KICAD_CLI", None)
        else:
            os.environ["FORM_KICAD_CLI"] = cls.old_cli
        cls.st.kernel.stop()

    def make(self, name, body, **kw):
        return self.st.create_design(name, agent_source(self.imp["skeleton"], body, **kw), purpose="model")

    def rows(self, p):
        r = api.fit(self.st, p)
        return r, {x["id"]: x for x in r["rows"]}

    def test_1_import_makes_no_design(self):
        self.assertIsNone(self.imp["project"])
        self.assertFalse(self.imp["created"])
        self.assertIn("design the enclosure yourself", self.imp["next"].lower())
        self.assertEqual(self.st.list(), [])                         # no project, no shell
        self.assertIn("class Design(FeatureDesign)", self.imp["skeleton"])

    def test_2_wall_mount_case_passes(self):
        p = self.make("IR wall box", WALL)
        self.assertEqual(p["board"]["file"], "ir.kicad_pcb")          # came in by the BOARD in its code
        r, by = self.rows(p)
        self.assertTrue(r["ok"], [x for x in r["rows"] if x["status"] == "FAIL"])
        for k in ("board.walls", "board.standoff.H1", "board.connector.J1", "board.face.D1", "board.face.U2",
                  "board.face.SW1", "board.face.D2", "board.headroom"):
            self.assertEqual(by[k]["status"], "PASS", by[k])
        self.assertEqual(by["board.face.SW1"]["value"], "a hole over it")
        self.assertEqual(r["layout"]["board_part"], "box")
        type(self).wall = p["id"]

    def test_3_handheld_case_passes_and_the_board_is_drawn_in_it(self):
        from form import render
        p = self.make("IR handheld", HANDHELD, part="bottom")
        r, by = self.rows(p)
        self.assertTrue(r["ok"], [x for x in r["rows"] if x["status"] == "FAIL"])
        self.assertEqual(by["board.face.SW1"]["status"], "PASS")
        self.assertAlmostEqual(by["board.face.SW1"]["measured"]["gap_mm"], 0.3, delta=0.05)   # the post presses it
        self.assertEqual(r["layout"]["board_part"], "bottom")
        v = self.st.view(self.st.load(p["id"]))
        b = next(c for c in v["companions"] if c.get("kind") == "board")
        self.assertEqual(b["attach"], "bottom")                    # rides with the part that holds it
        lay = self.st.recipe(p).board_layout(self.st.recipe(p).validate(self.st.rev(p)["values"]))
        self.assertAlmostEqual(b["origin"][2], lay["board_z"], places=2)
        png = render.render_png(render.posed(render.with_board(v), "assembled"), [], "iso", size=(320, 240))
        self.assertTrue(png.startswith(b"\x89PNG"))

    def test_4_a_misaligned_opening_fails_the_contract(self):
        p = self.make("IR wall box, off by 3", WALL, shift=3.0)
        r, by = self.rows(p)
        self.assertFalse(r["ok"])
        self.assertEqual(by["board.connector.J1"]["status"], "FAIL")
        self.assertEqual(by["board.face.D1"]["status"], "FAIL")
        self.assertIn("board.face.D1", [m["id"] for m in r["misfits"]])

    def test_5_board_place_keeps_the_agents_code_and_says_what_moved(self):
        st = self.st
        pid = getattr(type(self), "wall", None) or self.make("IR wall box 2", WALL)["id"]
        p = st.load(pid)
        st.update_design(p, st.source_text(p).replace('"Wall box"', '"Wall box, edited"'), note="the agent's edit")
        before = st.load(pid)
        src = st.source_text(before)
        imp = api.import_board(st, str(board_file("moved.kicad_pcb", usb_x=45)), project=pid)
        after = st.load(pid)
        self.assertEqual(after["head"], before["head"])                # the code was not touched
        self.assertEqual(st.source_text(after), src)
        mv = {m["id"]: m for m in imp["moved"]}
        self.assertEqual(mv["board.connector.J1"]["moved"], {"x": 10.0})
        self.assertIn("board_constant_edit", imp)
        r, by = self.rows(after)
        self.assertEqual(by["board.connector.J1"]["status"], "FAIL")
        self.assertEqual(by["board.connector.J1"]["moved"], [{"x": 10.0}])
        # the placer on the design: never rewrites the code, measures again, reports the misfits
        from form.board import k2
        res = k2.place(st, project=pid)
        self.assertEqual(st.source_text(st.load(pid)), src)
        if res.get("enclosure"):
            self.assertFalse(res["enclosure"]["rewritten"])
            self.assertIn("fit", res["enclosure"])
        # the agent applies the edit: the code's BOARD is the board as it is now, the opening follows it
        from form import edits
        q = st.load(pid)
        ed = api.fit(st, q)["board_constant_edit"]
        edits.edit(st, q, [ed], q["head"], "BOARD from the board as it is now", "agent")
        r, by = self.rows(st.load(pid))
        self.assertEqual(by["board.connector.J1"]["status"], "PASS", by["board.connector.J1"])
        self.assertNotIn("moved", r)

    def test_6_starting_point_is_the_generic_enclosure(self):
        imp = api.import_board(self.st, str(self.src), name="Generic", starting_point=True)
        self.assertTrue(imp["created"])
        self.assertIn("generic", imp["generic"])
        p = self.st.load(imp["project"])
        self.assertIn("Made by `board_import`", self.st.source_text(p))
        r = api.fit(self.st, p)
        self.assertTrue(r["ok"], r["misfits"])


if __name__ == "__main__":
    unittest.main()
