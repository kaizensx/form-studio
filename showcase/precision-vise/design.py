"""Precision bench vise, 90 mm jaws, 0-80 mm opening. A Tr16x4 lead screw turns in a 6002 bearing in the front end
block (shoulder inside, DIN 705 collar outside) and drives a replaceable nut under the moving jaw. The moving jaw is
guided by a tongue in the body's T-slot and held down by the nut's flange under the ways. Both jaws carry replaceable
hardened jaw plates on two ISO 10642 M6 countersunk screws each. Clamp lugs on both sides, crank handle on a hex.

Modelled in place: screw axis along X, ways on top at z = 40, opening as built 40 mm. Form Studio showcase design."""
import math

from build123d import Align, Axis, Box, Compound, Cylinder, Pos, RegularPolygon, Rot, Sphere, extrude

from form import catalog, contract, craft, parts
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Assembly, Coupling, Mate, Param, Part, RecipeError, hinge, slide

UP = (Align.CENTER, Align.CENTER, Align.MIN)
X0 = (Align.MIN, Align.CENTER, Align.MIN)
ALONG_X = (0.0, 90.0, 0.0)                        # a Z-axis shape turned to run along +X


def _named(body):
    return dict(craft.named_parts(body)) if body is not None else {}


def _pack(named):
    """The parts as one result, each solid labelled with its name (craft.parts without its pairwise gap measurement:
    the assembly checks measure every pair on the finished design)."""
    sol = []
    for n, s in named.items():
        s = s.solids()[0] if len(s.solids()) == 1 else s
        s.label = n
        sol.append(s)
    out = Compound(sol)
    out.label = "parts"
    out.part_names = list(named)
    return out


def _xbar(r, x0, x1, y, z):
    return Pos(x0, y, z) * Rot(*ALONG_X) * Cylinder(r, x1 - x0, align=UP)


def _box(x0, x1, y0, y1, z0, z1):
    return Pos(x0, y0, z0) * Box(x1 - x0, y1 - y0, z1 - z0, align=(Align.MIN, Align.MIN, Align.MIN))


def _bearing(size):
    """A deep-groove ball bearing as its envelope: ISO 15 bore, outside diameter and width from form.catalog, inner and
    outer rings each 30 % of the section, shields recessed 0.3 mm between them (balls and cage are not modelled, and the
    body is solid so it meshes closed). Standing on z = 0, axis Z."""
    d = catalog.describe({"family": "bearing", "size": size})["dims"]
    bi, bo, w = d["bore"]["value"], d["outer_d"]["value"], d["width"]["value"]
    t = (bo - bi) / 2
    ri, ro = bi / 2 + 0.3 * t, bo / 2 - 0.3 * t
    b = Cylinder(bo / 2, w, align=UP) - Pos(0, 0, -1) * Cylinder(bi / 2, w + 2, align=UP)
    for z0 in (-0.5, w - 0.3):
        b = b - Pos(0, 0, z0) * (Cylinder(ro, 0.8, align=UP) - Cylinder(ri, 0.8, align=UP))
    return b

class Design(FeatureDesign):
    title = "Precision bench vise"
    summary = ("90 mm precision vise: Tr16x4 lead screw on a 6002 with a DIN 705 collar, replaceable bronze-style nut, "
               "moving jaw guided in a T-slot and held down by the nut's flange, replaceable jaw plates on M6 countersunk screws, crank handle.")
    solids = 9
    refine = False
    # a thread's flanks run out at an acute edge where they meet the relief counterbores and the screw's end chamfer:
    # thread geometry, not a wall, so those faces are left out of the thinnest-wall check
    wall_exempt = ("nut_thread", "nut_sinks", "screw_thread")
    params = [
        Param("jaw_w", "Jaw width", 90, 70, 150, 1, "mm", "brief", "body"),
        Param("way_z", "Ways height", 40, 30, 60, 1, "mm", "form", "body"),
        Param("jaw_h", "Jaw height above the ways", 40, 25, 60, 1, "mm", "brief", "fixed_jaw"),
        Param("opening", "Opening as built", 40, 0.5, 80, 0.5, "mm", "brief", "moving_jaw"),
        Param("max_open", "Largest opening", 80, 40, 120, 1, "mm", "brief", "moving_jaw"),
        Param("slot_w", "T-slot neck width", 30, 24, 40, 0.5, "mm", "interface", "tslot"),
        Param("under_w", "T-slot undercut width", 44, 34, 56, 0.5, "mm", "interface", "tslot"),
        Param("rail_t", "Way thickness over the undercut", 6, 4, 10, 0.5, "mm", "form", "tslot"),
        Param("guide_gap", "Tongue clearance per side", 0.1, 0.02, 0.3, 0.01, "mm", "interface", "moving_jaw"),
        Param("screw_z", "Screw axis height", 19, 15, 30, 0.5, "mm", "interface", "screw"),
        Param("thread_play", "Thread clearance (diametral, each part)", 0.15, 0.05, 0.4, 0.05, "mm", "interface", "nut",
              "Each thread moves away from the other by half of it."),
        Param("plate_t", "Jaw plate thickness", 8, 6, 12, 0.5, "mm", "form", "plate_fixed"),
        Param("block_l", "Moving jaw length", 50, 40, 80, 1, "mm", "form", "moving_jaw"),
        Param("end_x", "End block inside face", 200, 170, 300, 1, "mm", "form", "end_block"),
        Param("end_t", "End block thickness", 25, 18, 40, 0.5, "mm", "form", "end_block"),
        Param("edge", "Edge chamfer", 1.0, 0.3, 2.5, 0.1, "mm", "form", "edges"),
        Param('setup_value_offset', 'Setup: value offset', 10, -10, 30, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 10'),
        Param('setup_value_offset_2', 'Setup: value offset 2', 30, -30, 90, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 30'),
        Param('setup_value_offset_3', 'Setup: value offset 3', 10, -10, 30, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 10'),
        Param('setup_value_offset_4', 'Setup: value offset 4', 3, -17, 23, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 3'),
        Param('setup_value_offset_5', 'Setup: value offset 5', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', '', 'Lifted from the code: setup wrote 0.5'),
        Param('setup_value_offset_6', 'Setup: value offset 6', 1, -19, 21, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 1'),
        Param('setup_value_offset_7', 'Setup: value offset 7', 22, -22, 66, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 22'),
        Param('setup_value_offset_8', 'Setup: value offset 8', 12, -12, 36, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 12'),
        Param('fixed_rake_extrude_amount_offset', 'Fixed rake: extrude amount offset', 2, -18, 22, 0.1, 'mm', 'form', 'fixed_rake', 'Lifted from the code: fixed_rake wrote 2'),
        Param('fixed_rake_rot_x_angle', 'Fixed rake: rot x angle', 90, -360, 360, 1, 'deg', 'form', 'fixed_rake', 'Lifted from the code: fixed_rake wrote 90'),
        Param('fixed_rake_pos_y_offset', 'Fixed rake: pos y offset', 1, -19, 21, 0.1, 'mm', 'form', 'fixed_rake', 'Lifted from the code: fixed_rake wrote 1'),
        Param('screw_seat_rot_y_angle', 'Screw seat: rot y angle', -90, -360, 360, 1, 'deg', 'form', 'screw_seat', 'Lifted from the code: screw_seat wrote -90'),
        Param('lugs_safe_fillet_arg3', 'Lugs: safe fillet arg3', 10, -10, 30, 1, 'mm', 'form', 'lugs', 'Lifted from the code: lugs wrote 10'),
        Param('lugs_safe_chamfer_arg3', 'Lugs: safe chamfer arg3', 1.5, -18.5, 21.5, 0.1, 'mm', 'form', 'lugs', 'Lifted from the code: lugs wrote 1.5'),
        Param('lugs_pos_x', 'Lugs: pos x', 8, -12, 28, 0.1, 'mm', 'form', 'lugs', 'Lifted from the code: lugs wrote 8'),
        Param('lugs_box_height', 'Lugs: box height', 12, 1.2, 60, 0.1, 'mm', 'form', 'lugs', 'Lifted from the code: lugs wrote 12'),
        Param('lugs_pos_y_offset', 'Lugs: pos y offset', 16, -16, 48, 0.1, 'mm', 'form', 'lugs', 'Lifted from the code: lugs wrote 16'),
        Param('lugs_box_length_offset', 'Lugs: box length offset', 16, -16, 48, 0.1, 'mm', 'form', 'lugs', 'Lifted from the code: lugs wrote 16'),
        Param('lugs_box_width_offset', 'Lugs: box width offset', 32, -32, 96, 0.1, 'mm', 'form', 'lugs', 'Lifted from the code: lugs wrote 32'),
        Param('lug_slots_value', 'Lug slots: value', 40, -40, 120, 0.1, 'mm', 'form', 'lug_slots', 'Lifted from the code: lug_slots wrote 40.0'),
        Param('lug_slots_value_offset', 'Lug slots: value offset', 40, -40, 120, 0.1, 'mm', 'form', 'lug_slots', 'Lifted from the code: lug_slots wrote 40.0'),
        Param('lug_slots_value_2', 'Lug slots: value 2', -1, -21, 19, 1, 'mm', 'form', 'lug_slots', 'Lifted from the code: lug_slots wrote -1'),
        Param('lug_slots_value_3', 'Lug slots: value 3', 1, -19, 21, 1, 'mm', 'form', 'lug_slots', 'Lifted from the code: lug_slots wrote 1'),
        Param('lug_slots_pos_z', 'Lug slots: pos z', -1, -21, 19, 0.1, 'mm', 'form', 'lug_slots', 'Lifted from the code: lug_slots wrote -1'),
        Param('lug_slots_box_length', 'Lug slots: box length', 14, 1.4, 70, 0.1, 'mm', 'form', 'lug_slots', 'Lifted from the code: lug_slots wrote 14'),
        Param('lug_slots_box_width', 'Lug slots: box width', 16, 1.6, 80, 0.1, 'mm', 'form', 'lug_slots', 'Lifted from the code: lug_slots wrote 16'),
        Param('lug_slots_box_height', 'Lug slots: box height', 14, 1.4, 70, 0.1, 'mm', 'form', 'lug_slots', 'Lifted from the code: lug_slots wrote 14'),
        Param('lug_slots_pos_z_2', 'Lug slots: pos z 2', -1, -21, 19, 0.1, 'mm', 'form', 'lug_slots', 'Lifted from the code: lug_slots wrote -1'),
        Param('lug_slots_cylinder_radius', 'Lug slots: cylinder radius', 7, 0.7, 35, 0.1, 'mm', 'form', 'lug_slots', 'Lifted from the code: lug_slots wrote 7'),
        Param('lug_slots_cylinder_height', 'Lug slots: cylinder height', 14, 1.4, 70, 0.1, 'mm', 'form', 'lug_slots', 'Lifted from the code: lug_slots wrote 14'),
        Param('lug_slots_pos_y_offset', 'Lug slots: pos y offset', 12, -12, 36, 0.1, 'mm', 'form', 'lug_slots', 'Lifted from the code: lug_slots wrote 12'),
        Param('lug_slots_pos_y_offset_2', 'Lug slots: pos y offset 2', 4, -16, 24, 0.1, 'mm', 'form', 'lug_slots', 'Lifted from the code: lug_slots wrote 4'),
        Param('fixed_taps_value_offset', 'Fixed taps: value offset', 18, -18, 54, 1, 'mm', 'form', 'fixed_taps', 'Lifted from the code: fixed_taps wrote 18'),
        Param('fixed_taps_value_offset_2', 'Fixed taps: value offset 2', 18, -18, 54, 1, 'mm', 'form', 'fixed_taps', 'Lifted from the code: fixed_taps wrote 18'),
        Param('fixed_taps_rot_y_angle', 'Fixed taps: rot y angle', 90, -360, 360, 1, 'deg', 'form', 'fixed_taps', 'Lifted from the code: fixed_taps wrote 90'),
        Param('moving_rake_extrude_amount_offset', 'Moving rake: extrude amount offset', 2, -18, 22, 0.1, 'mm', 'form', 'moving_rake', 'Lifted from the code: moving_rake wrote 2'),
        Param('moving_rake_rot_x_angle', 'Moving rake: rot x angle', 90, -360, 360, 1, 'deg', 'form', 'moving_rake', 'Lifted from the code: moving_rake wrote 90'),
        Param('moving_rake_pos_y_offset', 'Moving rake: pos y offset', 1, -19, 21, 0.1, 'mm', 'form', 'moving_rake', 'Lifted from the code: moving_rake wrote 1'),
        Param('moving_taps_value_offset', 'Moving taps: value offset', 18, -18, 54, 1, 'mm', 'form', 'moving_taps', 'Lifted from the code: moving_taps wrote 18'),
        Param('moving_taps_value_offset_2', 'Moving taps: value offset 2', 18, -18, 54, 1, 'mm', 'form', 'moving_taps', 'Lifted from the code: moving_taps wrote 18'),
        Param('moving_taps_rot_y_angle', 'Moving taps: rot y angle', -90, -360, 360, 1, 'deg', 'form', 'moving_taps', 'Lifted from the code: moving_taps wrote -90'),
        Param('nut_value_offset', 'Nut: value offset', 1, -19, 21, 0.1, 'mm', 'form', 'nut', 'Lifted from the code: nut wrote 1.0'),
        Param('nut_value_offset_2', 'Nut: value offset 2', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'nut', 'Lifted from the code: nut wrote 0.5'),
        Param('jaw_screws_value_offset', 'Jaw screws: value offset', 8, -12, 28, 1, 'mm', 'form', 'jaw_screws', 'Lifted from the code: jaw_screws wrote 8'),
        Param('jaw_screws_value_offset_2', 'Jaw screws: value offset 2', 24, -24, 72, 1, 'mm', 'form', 'jaw_screws', 'Lifted from the code: jaw_screws wrote 24'),
        Param('jaw_screws_value', 'Jaw screws: value', -11, -33, 11, 0.1, 'mm', 'form', 'jaw_screws', 'Lifted from the code: jaw_screws wrote -11.0'),
        Param('jaw_screws_value_2', 'Jaw screws: value 2', 11, -11, 33, 0.1, 'mm', 'form', 'jaw_screws', 'Lifted from the code: jaw_screws wrote 11.0'),
        Param('nut_thread_rot_y_angle', 'Nut thread: rot y angle', -90, -360, 360, 1, 'deg', 'form', 'nut_thread', 'Lifted from the code: nut_thread wrote -90'),
        Param('screw_safe_chamfer_arg3', 'Screw: safe chamfer arg3', 1, -19, 21, 0.1, 'mm', 'form', 'screw', 'Lifted from the code: screw wrote 1.0'),
        Param('screw_regularpolygon_radius', 'Screw: regularpolygon radius', 7, 0.7, 35, 0.1, 'mm', 'form', 'screw', 'Lifted from the code: screw wrote 7'),
        Param('screw_regularpolygon_side_count', 'Screw: regularpolygon side count', 6, 1, 18, 1, '', 'form', 'screw', 'Lifted from the code: screw wrote 6'),
        Param('screw_extrude_amount_offset', 'Screw: extrude amount offset', 0.1, -19.9, 20.1, 0.01, 'mm', 'form', 'screw', 'Lifted from the code: screw wrote 0.1'),
        Param('screw_pos_x_offset', 'Screw: pos x offset', 0.1, -19.9, 20.1, 0.01, 'mm', 'form', 'screw', 'Lifted from the code: screw wrote 0.1'),
        Param('screw_bearing_pos_z', 'Screw bearing: pos z', -9, -29, 11, 0.1, 'mm', 'form', 'screw_bearing', 'Lifted from the code: screw_bearing wrote -9'),
        Param('screw_bearing_rot_y_angle', 'Screw bearing: rot y angle', -90, -360, 360, 1, 'deg', 'form', 'screw_bearing', 'Lifted from the code: screw_bearing wrote -90'),
        Param('handle_box_length', 'Handle: box length', 10, 1, 50, 0.1, 'mm', 'form', 'handle', 'Lifted from the code: handle wrote 10'),
        Param('handle_box_width', 'Handle: box width', 12, 1.2, 60, 0.1, 'mm', 'form', 'handle', 'Lifted from the code: handle wrote 12'),
        Param('handle_box_height', 'Handle: box height', 62, 6.2, 310, 1, 'mm', 'form', 'handle', 'Lifted from the code: handle wrote 62'),
        Param('handle_pos_x_offset', 'Handle: pos x offset', 2, -18, 22, 0.1, 'mm', 'form', 'handle', 'Lifted from the code: handle wrote 2'),
        Param('handle_pos_z_offset', 'Handle: pos z offset', 8, -12, 28, 0.1, 'mm', 'form', 'handle', 'Lifted from the code: handle wrote 8'),
        Param('handle_sphere_radius', 'Handle: sphere radius', 9, 0.9, 45, 0.1, 'mm', 'form', 'handle', 'Lifted from the code: handle wrote 9'),
        Param('handle_regularpolygon_radius', 'Handle: regularpolygon radius', 7.05, 0.705, 35.25, 0.1, 'mm', 'form', 'handle', 'Lifted from the code: handle wrote 7.05'),
        Param('handle_regularpolygon_side_count', 'Handle: regularpolygon side count', 6, 1, 18, 1, '', 'form', 'handle', 'Lifted from the code: handle wrote 6'),
        Param('handle_pos_x_offset_2', 'Handle: pos x offset 2', 42, -42, 126, 0.1, 'mm', 'form', 'handle', 'Lifted from the code: handle wrote 42'),
        Param('handle_pos_z_offset_2', 'Handle: pos z offset 2', 66, -66, 198, 1, 'mm', 'form', 'handle', 'Lifted from the code: handle wrote 66'),
        Param('handle_pos_x_offset_3', 'Handle: pos x offset 3', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'handle', 'Lifted from the code: handle wrote 0.5'),
        Param('edges_safe_chamfer_arg3', 'Edges: safe chamfer arg3', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'edges', 'Lifted from the code: edges wrote 0.5'),
        Param('edge_breaks_hw_offset', 'Edge breaks: hw offset', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'edge_breaks', 'Lifted from the code: edge_breaks wrote 0.5'),
        Param('edge_breaks_safe_chamfer_arg3', 'Edge breaks: safe chamfer arg3', 0.6, -19.4, 20.6, 0.01, 'mm', 'form', 'edge_breaks', 'Lifted from the code: edge_breaks wrote 0.6'),
        Param('edge_breaks_safe_chamfer_arg3_2', 'Edge breaks: safe chamfer arg3 2', 0.6, -19.4, 20.6, 0.01, 'mm', 'form', 'edge_breaks', 'Lifted from the code: edge_breaks wrote 0.6'),
    ]

    def setup(self, v):
        x = {"fixed_face": 30.0}
        x["plate_face"] = x["fixed_face"] + v["plate_t"]
        x["mplate_lo"] = x["plate_face"] + v["opening"]
        x["mjaw_lo"] = x["mplate_lo"] + v["plate_t"]
        x["mjaw_hi"] = x["mjaw_lo"] + v["block_l"]
        x["nut_lo"] = x["mjaw_lo"] + int(v["setup_value_offset"])
        x["nut_hi"] = x["nut_lo"] + int(v["setup_value_offset_2"])
        x["thread_lo"] = x["plate_face"] + int(v["setup_value_offset_3"])
        x["thread_hi"] = v["end_x"] - int(v["setup_value_offset_4"])
        x["end_hi"] = v["end_x"] + v["end_t"]                 # the body ends with the end block
        x["collar_lo"] = x["end_hi"] + v["setup_value_offset_5"]
        x["hex_lo"] = x["collar_lo"] + int(v["setup_value_offset_8"]) + int(v["setup_value_offset_6"])
        x["screw_hi"] = x["hex_lo"] + int(v["setup_value_offset_7"])
        z = {"way": v["way_z"], "under_hi": v["way_z"] - v["rail_t"], "under_lo": v["way_z"] - v["rail_t"] - 6,
             "floor": 6.0, "top": v["way_z"] + v["jaw_h"]}
        return {"x": x, "z": z}

    def constraints(self, v):
        out = []
        x = self.setup(v)["x"]
        if x["mjaw_lo"] + v["max_open"] - v["opening"] + v["block_l"] > v["end_x"] - 4:
            out.append(RecipeError("At the largest opening the moving jaw runs into the end block", "moving_jaw",
                                   "Move the end block out or reduce the largest opening.", ["max_open", "end_x"]))
        if v["opening"] > v["max_open"]:
            out.append(RecipeError("The opening as built is past the largest opening", "moving_jaw",
                                   "Use a smaller opening.", ["opening", "max_open"]))
        if v["under_w"] < v["slot_w"] + 8:
            out.append(RecipeError("The undercut leaves under 4 mm of way for the nut flange", "tslot",
                                   "Widen the undercut.", ["under_w", "slot_w"]))
        return out

    # ---- body --------------------------------------------------------------------------------------------------------
    @feature("Body", parts=1)
    def body_(self, v, body):
        w = v["jaw_w"] / 2
        return _pack({"body": _box(0, v["end_x"] + v["end_t"], -w, w, 0, v["way_z"])})

    @feature("T-slot and screw channel", role="interface")
    def tslot(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        b = n["body"]
        b = b - _box(-1, v["end_x"], -v["slot_w"] / 2, v["slot_w"] / 2, z["floor"], v["way_z"] + 1)
        b = b - _box(-1, v["end_x"], -v["under_w"] / 2, v["under_w"] / 2, z["under_lo"], z["under_hi"])
        n["body"] = b
        return _pack(n)

    @feature("Fixed jaw")
    def fixed_jaw(self, v, body):
        n = _named(body)
        w = v["jaw_w"] / 2
        z = self.ctx["z"]
        jaw = _box(0, self.ctx["x"]["fixed_face"], -w, w, v["way_z"] - 0.2, z["top"])
        n["body"] = craft.safe_union(n["body"], jaw)
        return _pack(n)

    @feature("Fixed jaw back rake")
    def fixed_rake(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        cut = extrude(craft.polygon_profile([(12, z["top"] + 1), (-1, z["top"] + 1), (-1, z["way"] + 14)]), v["jaw_w"] + v["fixed_rake_extrude_amount_offset"])
        n["body"] = n["body"] - Pos(0, v["jaw_w"] / 2 + v["fixed_rake_pos_y_offset"], 0) * Rot(v["fixed_rake_rot_x_angle"], 0, 0) * cut
        return _pack(n)

    @feature("Screw bearing seat (6002)", role="interface", expects=[contract.cylinder(32, "bore")])
    def screw_seat(self, v, body):
        n = _named(body)
        sz = v["screw_z"]
        seat = catalog.mating({"family": "bearing", "size": "6002", "fit": 0.0}, v["end_t"])
        n["body"] = n["body"] - Pos(v["end_x"], 0, sz) * Rot(0, v["screw_seat_rot_y_angle"], 0) * seat.shape     # opens towards the jaws
        return _pack(n)

    @feature("Base flange")
    def lugs(self, v, body):
        n = _named(body)
        w = v["jaw_w"] / 2
        L = v["end_x"] + v["end_t"]
        fl = Pos(v["lugs_pos_x"], -w - v["lugs_pos_y_offset"], 0) * Box(L - v["lugs_box_length_offset"], 2 * w + v["lugs_box_width_offset"], v["lugs_box_height"], align=(Align.MIN, Align.MIN, Align.MIN))
        fl = craft.safe_fillet(fl, fl.edges().filter_by(Axis.Z), int(v["lugs_safe_fillet_arg3"]))
        fl = craft.safe_chamfer(fl, [e for e in fl.edges() if abs(e.center().Z - 12) < 1e-3], v["lugs_safe_chamfer_arg3"])
        fl = fl - _box(-1, L + 1, -w + 0.2, w - 0.2, -1, 13)          # only outside the body: the channel stays open
        n["body"] = craft.safe_union(n["body"], fl)
        return _pack(n)

    @feature("Clamp slots", role="interface")
    def lug_slots(self, v, body):
        n = _named(body)
        w = v["jaw_w"] / 2
        b = n["body"]
        for xc in (v["lug_slots_value"], v["end_x"] + v["end_t"] - v["lug_slots_value_offset"]):
            for s in (int(v["lug_slots_value_2"]), int(v["lug_slots_value_3"])):
                slot = Pos(xc, s * (w + v["lug_slots_pos_y_offset"]), v["lug_slots_pos_z"]) * Box(v["lug_slots_box_length"], v["lug_slots_box_width"], v["lug_slots_box_height"], align=UP)
                slot = slot + Pos(xc, s * (w + v["lug_slots_pos_y_offset_2"]), v["lug_slots_pos_z_2"]) * Cylinder(v["lug_slots_cylinder_radius"], v["lug_slots_cylinder_height"], align=UP)
                b = b - slot
        n["body"] = b
        return _pack(n)

    @feature("Fixed jaw plate screws (M6)", role="interface")
    def fixed_taps(self, v, body):
        n = _named(body)
        tap = parts.tap_hole("M6", 14, "hard")
        zc = self.ctx["z"]["top"] - v["jaw_h"] / 2
        for y in (-v["jaw_w"] / 2 + int(v["fixed_taps_value_offset"]), v["jaw_w"] / 2 - int(v["fixed_taps_value_offset_2"])):
            n["body"] = n["body"] - Pos(self.ctx["x"]["fixed_face"], y, zc) * Rot(0, v["fixed_taps_rot_y_angle"], 0) * tap.shape
        return _pack(n)

    # ---- moving jaw -----------------------------------------------------------------------------------------------
    @feature("Moving jaw", parts=1)
    def moving_jaw(self, v, body):
        n = _named(body)
        x, z = self.ctx["x"], self.ctx["z"]
        w = v["jaw_w"] / 2
        blk = _box(x["mjaw_lo"], x["mjaw_hi"], -w, w, z["way"], z["top"])
        tongue = _box(x["mjaw_lo"], x["mjaw_hi"], -v["slot_w"] / 2 + v["guide_gap"], v["slot_w"] / 2 - v["guide_gap"],
                      z["under_hi"] - 0.1, z["way"] + 0.2)        # its foot meets the nut's flange under the ways
        n["moving_jaw"] = craft.safe_union(blk, tongue)
        return _pack(n)

    @feature("Moving jaw back rake")
    def moving_rake(self, v, body):
        n = _named(body)
        x, z = self.ctx["x"], self.ctx["z"]
        cut = extrude(craft.polygon_profile([(x["mjaw_hi"] - 18, z["top"] + 1), (x["mjaw_hi"] + 1, z["way"] + 14),
                                             (x["mjaw_hi"] + 1, z["top"] + 1)]), v["jaw_w"] + v["moving_rake_extrude_amount_offset"])
        n["moving_jaw"] = n["moving_jaw"] - Pos(0, v["jaw_w"] / 2 + v["moving_rake_pos_y_offset"], 0) * Rot(v["moving_rake_rot_x_angle"], 0, 0) * cut
        return _pack(n)

    @feature("Moving jaw plate screws (M6)", role="interface")
    def moving_taps(self, v, body):
        n = _named(body)
        tap = parts.tap_hole("M6", 14, "hard")
        zc = self.ctx["z"]["top"] - v["jaw_h"] / 2
        for y in (-v["jaw_w"] / 2 + int(v["moving_taps_value_offset"]), v["jaw_w"] / 2 - int(v["moving_taps_value_offset_2"])):
            n["moving_jaw"] = n["moving_jaw"] - Pos(self.ctx["x"]["mjaw_lo"], y, zc) * Rot(0, v["moving_taps_rot_y_angle"], 0) * tap.shape
        return _pack(n)

    @feature("Lead-screw nut with hold-down flange", parts=1)
    def nut(self, v, body):
        n = _named(body)
        x, z = self.ctx["x"], self.ctx["z"]
        hw, fw = v["slot_w"] / 2 - v["nut_value_offset"], v["under_w"] / 2 - v["nut_value_offset_2"]
        flange = _box(x["mjaw_lo"] + 2, x["mjaw_hi"] - 2, -fw, fw, z["under_lo"] + 0.6, z["under_hi"] - 0.1)
        block = _box(x["nut_lo"], x["nut_hi"], -hw, hw, z["floor"] + 1.0, z["under_lo"] + 0.7)
        n["nut"] = craft.safe_union(flange, block)
        return _pack(n)

    @feature("Jaw screws (4 x M5)", role="interface")
    def jaw_screws(self, v, body):
        n = _named(body)
        x, z = self.ctx["x"], self.ctx["z"]
        j = parts.bolted_joint("M5", z["top"] - z["under_hi"] + 0.1, into="tap", head="socket")
        jaw, nut = n["moving_jaw"], n["nut"]
        for xx in (x["mjaw_lo"] + int(v["jaw_screws_value_offset"]), x["mjaw_hi"] - int(v["jaw_screws_value_offset_2"])):          # clear of the back rake
            for y in (v["jaw_screws_value"], v["jaw_screws_value_2"]):                                 # clear of the nut thread
                jaw = jaw - Pos(xx, y, z["top"]) * j.top.shape
                nut = nut - Pos(xx, y, z["top"]) * j.bottom.shape                 # the joint's frame: z = 0 on top
        n["moving_jaw"], n["nut"] = jaw, nut
        return _pack(n)

    @feature("Nut thread (Tr16x4)", role="interface", expects=[contract.thread(16, 4)])
    def nut_thread(self, v, body):
        n = _named(body)
        x = self.ctx["x"]
        L = x["nut_hi"] - x["nut_lo"]
        th = parts.trapezoidal_thread(16, 4, L, external=False, clearance=v["thread_play"])
        n["nut"] = n["nut"] - Pos(x["nut_lo"], 0, v["screw_z"]) * Rot(0, v["nut_thread_rot_y_angle"], 0) * th.shape
        return _pack(n)

    @feature("Thread relief counterbores", role="finish")
    def nut_sinks(self, v, body):
        n = _named(body)
        x = self.ctx["x"]
        sz = v["screw_z"]
        nut = n["nut"]
        nut = nut - _xbar(8.75, x["nut_lo"] - 1, x["nut_lo"] + 1.5, 0, sz)
        nut = nut - _xbar(8.75, x["nut_hi"] - 1.5, x["nut_hi"] + 1, 0, sz)
        n["nut"] = nut
        return _pack(n)

    # ---- jaw plates ---------------------------------------------------------------------------------------------
    def _plate(self, v, x0, flip):
        z = self.ctx["z"]
        w = v["jaw_w"] / 2
        p = _box(0, v["plate_t"], -w, w, z["top"] - v["jaw_h"] + 4, z["top"])
        zc = z["top"] - v["jaw_h"] / 2
        cs = parts.screw_clearance("M6", 16, head="countersunk")
        for y in (-w + 18, w - 18):
            p = p - Pos(v["plate_t"], y, zc) * Rot(0, 90, 0) * cs.shape
        for k in range(1, 6):                                                    # grip grooves on the face
            p = p - Pos(v["plate_t"], 0, z["top"] - v["jaw_h"] + 4 + 6 * k) * Rot(0, 45, 0) * Box(1.2, 2 * w + 2, 1.2)
        if flip:
            p = Pos(v["plate_t"], 0, 0) * Rot(0, 0, 180) * p
        return Pos(x0, 0, 0) * p

    @feature("Fixed jaw plate", parts=1)
    def plate_fixed(self, v, body):
        n = _named(body)
        n["plate_fixed"] = self._plate(v, self.ctx["x"]["fixed_face"], False)
        return _pack(n)

    @feature("Moving jaw plate", parts=1)
    def plate_moving(self, v, body):
        n = _named(body)
        n["plate_moving"] = self._plate(v, self.ctx["x"]["mplate_lo"], True)
        return _pack(n)

    # ---- screw and drive ---------------------------------------------------------------------------------------
    @feature("Lead screw", parts=1)
    def screw(self, v, body):
        n = _named(body)
        x = self.ctx["x"]
        sz = v["screw_z"]
        th = parts.trapezoidal_thread(16, 4, 20, external=True, clearance=v["thread_play"])
        core = _xbar(th["modelled_minor_d"] / 2 + 0.05, x["thread_lo"] - 3, x["thread_hi"], 0, sz)
        core = craft.safe_chamfer(core, [e for e in core.edges() if e.geom_type.name == "CIRCLE"
                                         and abs(e.center().X - x["thread_lo"] + 3) < 1e-3], v["screw_safe_chamfer_arg3"])
        shoulder = _xbar(9.25, x["thread_hi"] - 0.1, v["end_x"], 0, sz)
        journal = _xbar(7.5, v["end_x"] - 0.1, x["hex_lo"], 0, sz)
        hexd = Pos(x["hex_lo"] - v["screw_pos_x_offset"], 0, sz) * Rot(*ALONG_X) * extrude(RegularPolygon(v["screw_regularpolygon_radius"], int(v["screw_regularpolygon_side_count"]), major_radius=False),
                                                                     x["screw_hi"] - x["hex_lo"] + v["screw_extrude_amount_offset"])
        n["screw"] = craft.safe_union(core, shoulder, journal, hexd)
        return _pack(n)

    @feature("Lead-screw thread (Tr16x4)", role="interface", expects=[contract.thread(16, 4)])
    def screw_thread(self, v, body):
        n = _named(body)
        x = self.ctx["x"]
        th = parts.trapezoidal_thread(16, 4, x["thread_hi"] - x["thread_lo"], external=True, clearance=v["thread_play"])
        n["screw"] = craft.safe_union(n["screw"], Pos(x["thread_lo"], 0, v["screw_z"]) * Rot(*ALONG_X) * th.shape)
        return _pack(n)

    @feature("Screw bearing 6002-2Z", parts=1)
    def screw_bearing(self, v, body):
        n = _named(body)
        b = Pos(0, 0, v["screw_bearing_pos_z"]) * _bearing("6002")                   # z -9..0
        n["screw_bearing"] = Pos(v["end_x"], 0, v["screw_z"]) * Rot(0, v["screw_bearing_rot_y_angle"], 0) * b
        return _pack(n)

    @feature("Thrust collar (DIN 705 15)", parts=1)
    def collar(self, v, body):
        n = _named(body)
        c = catalog.build({"family": "shaft_collar", "size": "15"}).shape         # z 0..12
        n["collar"] = Pos(self.ctx["x"]["collar_lo"], 0, v["screw_z"]) * Rot(*ALONG_X) * c
        return _pack(n)

    @feature("Crank handle", parts=1)
    def handle(self, v, body):
        n = _named(body)
        x = self.ctx["x"]
        sz = v["screw_z"]
        hub = _xbar(13, x["hex_lo"] + 1, x["screw_hi"] + 12, 0, sz)
        hub = hub - Pos(x["hex_lo"] + v["handle_pos_x_offset_3"], 0, sz) * Rot(*ALONG_X) * extrude(RegularPolygon(v["handle_regularpolygon_radius"], int(v["handle_regularpolygon_side_count"]), major_radius=False),
                                                                             x["screw_hi"] - x["hex_lo"])
        arm = Pos(x["screw_hi"] + v["handle_pos_x_offset"], 0, sz + v["handle_pos_z_offset"]) * Box(v["handle_box_length"], v["handle_box_width"], v["handle_box_height"], align=(Align.MIN, Align.CENTER, Align.MIN))
        knob = _xbar(9, x["screw_hi"] + 2, x["screw_hi"] + 42, 0, sz + 66)
        h = craft.safe_union(hub, arm, knob, Pos(x["screw_hi"] + v["handle_pos_x_offset_2"], 0, sz + v["handle_pos_z_offset_2"]) * Sphere(v["handle_sphere_radius"]))
        n["handle"] = h
        return _pack(n)

    # ---- finish ---------------------------------------------------------------------------------------------------
    @feature("Edge chamfers", role="finish")
    def edges(self, v, body):
        n = _named(body)
        c = v["edge"]
        z = self.ctx["z"]
        w = v["jaw_w"] / 2
        for name in ("body", "moving_jaw"):
            s = n[name]
            es = [e for e in s.edges().filter_by(Axis.Y) if abs(e.center().Z - z["top"]) < 1e-3]
            es += [e for e in s.edges().filter_by(Axis.Z) if e.length > v["jaw_h"] - 1 and e.center().Z > z["way"]]
            es += [e for e in s.edges().filter_by(Axis.X) if abs(abs(e.center().Y) - w) < 1e-3
                   and (abs(e.center().Z - z["way"]) < 1e-3 or abs(e.center().Z - z["top"]) < 1e-3)]
            n[name] = craft.safe_chamfer(s, es, c)
        for name in ("plate_fixed", "plate_moving"):
            s = n[name]
            es = [e for e in s.edges().filter_by(Axis.Y) if e.length > v["jaw_w"] - 1]
            n[name] = craft.safe_chamfer(s, es, v["edges_safe_chamfer_arg3"])
        return _pack(n)

    @feature("Machined edge breaks", role="finish")
    def edge_breaks(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        hw = v["under_w"] / 2 + v["edge_breaks_hw_offset"]
        # outside edges only: nothing on the ways (the sliding contact), in the T-slot or under the moving jaw
        body = n["body"]
        es = [x for x in body.edges() if x.geom_type.name == "LINE" and x.length > 15
              and min(abs(x.start_point().Z - z["way"]), abs(x.end_point().Z - z["way"])) > 0.5
              and not (abs(x.center().Y) < hw and x.center().Z < z["way"])]
        n["body"] = craft.safe_chamfer(body, es, v["edge_breaks_safe_chamfer_arg3"])
        jaw = n["moving_jaw"]
        es = [x for x in jaw.edges() if x.geom_type.name == "LINE" and x.length > 15
              and min(x.start_point().Z, x.end_point().Z) > z["way"] + 0.5]
        n["moving_jaw"] = craft.safe_chamfer(jaw, es, v["edge_breaks_safe_chamfer_arg3_2"])
        return _pack(n)

    def derived(self, v):
        th = parts.trapezoidal_thread(16, 4, 20, external=True, clearance=v["thread_play"])
        lead = th["lead"]
        pd = th["pitch_d"]
        helix = math.degrees(math.atan(lead / (math.pi * pd)))
        mu = 0.15                                   # steel on bronze, lubricated (assumed)
        rho = math.degrees(math.atan(mu / math.cos(math.radians(15))))
        return [{"key": "lead", "label": "Jaw travel per turn", "value": lead, "unit": "mm", "feature": "screw",
                 "formula": "pitch x starts (Tr16x4)", "interface": True},
                {"key": "turns", "label": "Turns from closed to the largest opening", "value": v["max_open"] / lead,
                 "unit": "", "feature": "screw", "formula": "largest opening / lead", "interface": False},
                {"key": "helix", "label": "Thread lead angle", "value": helix, "unit": "deg", "feature": "screw",
                 "formula": "atan(lead / (pi d2)), d2 = d - P/2", "interface": False},
                {"key": "self_lock", "label": "Self-locking margin (friction angle - lead angle, mu 0.15 assumed)",
                 "value": rho - helix, "unit": "deg", "feature": "screw",
                 "formula": "atan(mu / cos 15 deg) - lead angle; > 0 holds under load", "interface": False},
                {"key": "pitch_d", "label": "Thread pitch diameter d2", "value": pd, "unit": "mm", "feature": "screw",
                 "formula": "ISO 2904: d - P/2", "interface": True}]

    def appearance(self, v):
        return [{"features": ["body_", "tslot", "fixed_jaw", "fixed_rake", "screw_seat", "lugs", "lug_slots",
                              "fixed_taps", "moving_jaw", "moving_rake", "moving_taps", "jaw_screws", "edges",
                              "edge_breaks"],
                 "finish": "satin", "color": "#33536b"},
                {"features": ["nut", "nut_thread"], "finish": "metal", "color": "#b5874a"},
                {"features": ["plate_fixed", "plate_moving"], "finish": "metal", "color": "#5d6166"},
                {"features": ["screw", "screw_thread", "screw_bearing", "collar", "handle"], "finish": "metal", "color": "#c9ccd0"}]

    def assembly(self, v):
        c = self.setup(v)
        x, z = c["x"], c["z"]
        sz = v["screw_z"]
        w = v["jaw_w"] / 2
        travel = (0.5 - v["opening"], v["max_open"] - v["opening"])
        ax = (1.0, 0.0, 0.0)
        P = [Part("body", "Vise body", (10, w - 3, 10), material="STEEL-4140", note="Bolt the body to the bench."),
             Part("plate_fixed", "Fixed jaw plate", (x["fixed_face"] + 2, 0, z["top"] - 3), attach="body",
                  explode=(0, 0, 60), material="STEEL-4140", note="Screw the fixed jaw plate on (2 x M6 countersunk)."),
             Part("screw_bearing", "Screw bearing 6002-2Z", (v["end_x"] + 4.5, 0, sz + 14), attach="body",
                  explode=(-30, 0, 0), note="Press the 6002 into the end block from inside."),
             Part("moving_jaw", "Moving jaw", (x["mjaw_hi"] - 5, 0, z["top"] - 5), material="STEEL-4140",
                  explode=(0, 0, 70), note="Set the moving jaw's tongue into the T-slot from above."),
             Part("nut", "Lead-screw nut", (x["nut_lo"] + 15, v["slot_w"] / 2 - 2, z["floor"] + 3), attach="moving_jaw",
                  explode=(0, 0, -35), material="BRONZE",
                  note="Slide the nut's flange under the ways from the open rear of the T-slot and screw the jaw down onto it (4 x M5)."),
             Part("plate_moving", "Moving jaw plate", (x["mplate_lo"] + 2, 0, z["top"] - 3), attach="moving_jaw",
                  explode=(-30, 0, 30), material="STEEL-4140", note="Screw the moving jaw plate on."),
             Part("screw", "Lead screw Tr16x4", (x["screw_hi"] - 3, 0, sz), material="STEEL-4140", explode=(140, 0, 0),
                  note="Thread the screw through the end block into the nut."),
             Part("collar", "Thrust collar DIN 705 15", (x["collar_lo"] + 6, 0, sz + 10), attach="screw",
                  explode=(30, 0, 0), note="Clamp the collar against the bearing's inner ring."),
             Part("handle", "Crank handle", (x["screw_hi"] + 38, 0, sz + 66), attach="screw", explode=(50, 0, 0),
                  material="STEEL-4140", note="Push the crank onto the hex.")]
        joints = [hinge("screw", ax, (0, 0, sz), (0, 360), 13, id="screw", label="Lead screw turn"),
                  slide("moving_jaw", ax, travel, 17, id="jaw", label="Jaw travel")]
        couplings = [Coupling("screw", "jaw", 4.0 / 360.0, kind="screw", label="Tr16x4, 4 mm per turn")]
        mates = [Mate("screw", "nut", "thread", label="Tr16x4 in the nut", axis=ax, origin=(0, 0, sz)),
                 Mate("screw", "screw_bearing", "contact", label="Screw journal in the 6002"),
                 Mate("moving_jaw", "body", "contact", label="Moving jaw on the ways"),
                 Mate("nut", "body", "slip", clearance=0.1, label="Nut flange under the ways")]
        jaw_s = parts.screw("M6", 16, "countersunk").bom(4, "Jaw plate screws, ISO 10642 M6 x 16.", "plate_moving")
        jj = parts.bolted_joint("M5", z["top"] - z["under_hi"] + 0.1, into="tap", head="socket")
        hw = [jaw_s] + jj.hardware(4, after="nut", note="Jaw screws through the moving jaw into the nut.")
        return Assembly(parts=P, joints=joints, mates=mates, couplings=couplings, hardware=hw, budget_s=300,
                        clearance_warn=0.02)      # machined parts: 0.02 mm, not the FDM 0.1 mm
