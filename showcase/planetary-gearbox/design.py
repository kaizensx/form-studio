"""Two-stage planetary gearbox, 25:1. Input pinion shaft on a 6000 bearing in the input cover; stage 1 (module 1,
12/18/48) drives a caged carrier whose hub is the stage-2 sun; stage 2 (module 1.25, 12/18/48) drives the output
carrier, made in one piece with a keyed Ø12 output shaft on a 6201 and a 6001. The ring gears are cut in the two
housing sections; four ISO 4762 M4 tie screws clamp the input cover and the stage-1 ring to the output housing,
which carries the mounting flange (4 x Ø6.6 on a 100 mm bolt circle). An ISO 3601 O-ring seals the input cover
(static axial gland). Planets run on ISO 8734 dowels pressed into the carriers.

Modelled along Z (input at z = 0, output up) and laid along X in assembly(). Form Studio showcase design."""
import math

from build123d import Align, Axis, Box, Compound, Cylinder, Pos, Rot

from form import catalog, contract, craft, parts
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Assembly, Coupling, Hardware, Mate, Param, Part, RecipeError, hinge

UP = (Align.CENTER, Align.CENTER, Align.MIN)
TO_X = (0.0, 90.0, 0.0)                     # assembled: the gearbox lies along +X (input at x = 0)


def _named(body):
    return dict(craft.named_parts(body)) if body is not None else {}


def _pack(named):
    """The parts as one result, each solid labelled with its name (what craft.parts returns, without its pairwise
    gap measurement: the assembly checks measure every pair on the finished design)."""
    sol = []
    for n, s in named.items():
        s = s.solids()[0] if len(s.solids()) == 1 else s
        s.label = n
        sol.append(s)
    out = Compound(sol)
    out.label = "parts"
    out.part_names = list(named)
    return out


def _tube(r_out, r_in, z0, h):
    t = Pos(0, 0, z0) * Cylinder(r_out, h, align=UP)
    return t - Pos(0, 0, z0 - 0.5) * Cylinder(r_in, h + 1, align=UP) if r_in > 0 else t


def _place_bottom(shape, x, y, z):
    """Move a catalogue part so its bounding box's bottom centre sits at (x, y, z)."""
    b = shape.bounding_box()
    return Pos(x - (b.min.X + b.max.X) / 2, y - (b.min.Y + b.max.Y) / 2, z - b.min.Z) * shape


def _xy(p):
    return (float(p[0]), float(p[1]))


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

_LAYOUTS: dict = {}


class Design(FeatureDesign):
    title = "Two-stage planetary gearbox"
    summary = ("25:1 two-stage planetary head: involute ring gears cut in the housing sections, caged carriers on "
               "pressed dowels, 6000 / 6201 / 6001 bearings, keyed Ø12 output, flange with a 100 mm bolt circle and an "
               "O-ring sealed input cover.")
    solids = 25
    refine = False
    params = [
        Param("m1", "Stage 1 module", 1.0, 0.5, 2.0, 0.25, "mm", "form", "ring1"),
        Param("zs1", "Stage 1 sun teeth", 12, 9, 24, 1, "", "form", "input_shaft"),
        Param("zp1", "Stage 1 planet teeth", 18, 9, 36, 1, "", "form", "planets1"),
        Param("t1", "Stage 1 face width", 10, 5, 20, 0.5, "mm", "form", "planets1"),
        Param("m2", "Stage 2 module", 1.25, 0.5, 2.5, 0.25, "mm", "form", "ring2"),
        Param("zs2", "Stage 2 sun teeth", 12, 9, 24, 1, "", "form", "sun2"),
        Param("zp2", "Stage 2 planet teeth", 18, 9, 36, 1, "", "form", "planets2"),
        Param("t2", "Stage 2 face width", 12, 5, 24, 0.5, "mm", "form", "planets2"),
        Param("backlash", "Backlash (total, each mesh)", 0.08, 0.02, 0.3, 0.01, "mm", "interface", "planets1",
              "Along the line of action; each gear's flanks move back by half of it (py_gearworks)."),
        Param("hd", "Housing diameter", 90, 80, 120, 1, "mm", "form", "ring1"),
        Param("tie_pcd", "Tie-screw circle", 78, 70, 110, 0.5, "mm", "interface", "cover_holes"),
        Param("cover_t", "Cover plate thickness", 8, 6, 14, 0.5, "mm", "form", "cover"),
        Param("spigot_h", "Locating spigot height", 4, 2, 8, 0.5, "mm", "interface", "cover"),
        Param("plate_gap", "Axial running gap", 0.5, 0.2, 1.5, 0.1, "mm", "interface", "carrier1"),
        Param("flange_d", "Mounting flange diameter", 116, 100, 150, 1, "mm", "form", "flange"),
        Param("flange_t", "Mounting flange thickness", 8, 5, 14, 0.5, "mm", "form", "flange"),
        Param("flange_pcd", "Mounting bolt circle", 100, 90, 140, 0.5, "mm", "interface", "flange_holes"),
        Param("flange_hole", "Mounting hole (M6, ISO 273 normal)", 6.6, 5.5, 9, 0.1, "mm", "interface", "flange_holes",
              provenance="specified"),
        Param("nose_d", "Output nose diameter", 46, 42, 60, 0.5, "mm", "form", "flange"),
        Param("shaft_d", "Output shaft diameter", 12, 12, 12, 1, "mm", "interface", "output_shaft",
              "The 6201 and 6001 bore.", provenance="specified"),
        Param("shaft_out", "Output shaft length past the cap", 26, 15, 50, 0.5, "mm", "form", "output_shaft"),
        Param("key_b", "Key width (DIN 6885, d 10-12)", 4, 4, 4, 1, "mm", "interface", "keyway", provenance="specified"),
        Param("key_h", "Key height (DIN 6885)", 4, 4, 4, 1, "mm", "interface", "key", provenance="specified"),
        Param("key_t1", "Shaft keyway depth t1 (DIN 6885)", 2.5, 2.5, 2.5, 0.1, "mm", "interface", "keyway",
              provenance="specified"),
        Param("key_l", "Key length", 18, 10, 25, 1, "mm", "interface", "key"),
        Param("pin_run", "Planet bore running clearance (diametral)", 0.03, 0.01, 0.1, 0.005, "mm", "interface",
              "planets1", "Planet bore over the dowel; inside the H7/f7 range at 5 mm (0.010-0.034, ISO 286)."),
        Param("edge", "Housing edge chamfer", 0.8, 0.3, 2, 0.1, "mm", "form", "edges"),
        Param('setup_value_offset', 'Setup: value offset', 5, -15, 25, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 5'),
        Param('setup_value_offset_2', 'Setup: value offset 2', 7, -13, 27, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 7'),
        Param('setup_value_offset_3', 'Setup: value offset 3', 1.5, -18.5, 21.5, 0.1, 'mm', 'form', '', 'Lifted from the code: setup wrote 1.5'),
        Param('setup_value_offset_4', 'Setup: value offset 4', 10, -10, 30, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 10'),
        Param('setup_value_offset_5', 'Setup: value offset 5', 4, -16, 24, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 4'),
        Param('setup_value_offset_6', 'Setup: value offset 6', 8, -12, 28, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 8'),
        Param('setup_value_offset_7', 'Setup: value offset 7', 4, -16, 24, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 4'),
        Param('setup_value_offset_8', 'Setup: value offset 8', 4, -16, 24, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 4'),
        Param('setup_value_offset_9', 'Setup: value offset 9', 4, -16, 24, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 4'),
        Param('cover_cylinder_radius', 'Cover: cylinder radius', 28, 2.8, 140, 0.1, 'mm', 'form', 'cover', 'Lifted from the code: cover wrote 28'),
        Param('cover_holes_rot_x_angle', 'Cover holes: rot x angle', 180, -360, 360, 1, 'deg', 'form', 'cover_holes', 'Lifted from the code: cover_holes wrote 180'),
        Param('ring1_holes_cylinder_height', 'Ring1 holes: cylinder height', 60, 6, 300, 1, 'mm', 'form', 'ring1_holes', 'Lifted from the code: ring1_holes wrote 60'),
        Param('ring1_holes_pos_z_offset', 'Ring1 holes: pos z offset', 1, -19, 21, 0.1, 'mm', 'form', 'ring1_holes', 'Lifted from the code: ring1_holes wrote 1'),
        Param('flange_cylinder_height', 'Flange: cylinder height', 60, 6, 300, 1, 'mm', 'form', 'flange', 'Lifted from the code: flange wrote 60'),
        Param('flange_pos_z_offset', 'Flange: pos z offset', 1, -19, 21, 0.1, 'mm', 'form', 'flange', 'Lifted from the code: flange wrote 1'),
        Param('flange_cylinder_radius_offset', 'Flange: cylinder radius offset', 22.8, -22.8, 68.4, 0.1, 'mm', 'form', 'flange', 'Lifted from the code: flange wrote 22.8'),
        Param('flange_holes_z0_offset', 'Flange holes: z0 offset', 1, -19, 21, 1, 'mm', 'form', 'flange_holes', 'Lifted from the code: flange_holes wrote 1'),
        Param('flange_holes_range_count', 'Flange holes: range count', 4, 1, 12, 1, '', 'form', 'flange_holes', 'Lifted from the code: flange_holes wrote 4'),
        Param('flange_holes_cylinder_height_offset', 'Flange holes: cylinder height offset', 2, -18, 22, 0.1, 'mm', 'form', 'flange_holes', 'Lifted from the code: flange_holes wrote 2'),
        Param('out_seats_cylinder_radius', 'Out seats: cylinder radius', 13, 1.3, 65, 0.1, 'mm', 'form', 'out_seats', 'Lifted from the code: out_seats wrote 13'),
        Param('out_seats_rot_x_angle', 'Out seats: rot x angle', 180, -360, 360, 1, 'deg', 'form', 'out_seats', 'Lifted from the code: out_seats wrote 180'),
        Param('out_seats_pos_z_offset', 'Out seats: pos z offset', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'out_seats', 'Lifted from the code: out_seats wrote 0.5'),
        Param('out_seats_cylinder_height_offset', 'Out seats: cylinder height offset', 1, -19, 21, 0.1, 'mm', 'form', 'out_seats', 'Lifted from the code: out_seats wrote 1'),
        Param('ring2_taps_rot_x_angle', 'Ring2 taps: rot x angle', 180, -360, 360, 1, 'deg', 'form', 'ring2_taps', 'Lifted from the code: ring2_taps wrote 180'),
        Param('nose_taps_range_count', 'Nose taps: range count', 3, 1, 9, 1, '', 'form', 'nose_taps', 'Lifted from the code: nose_taps wrote 3'),
        Param('nose_taps_pos_x_offset', 'Nose taps: pos x offset', 19, -19, 57, 0.1, 'mm', 'form', 'nose_taps', 'Lifted from the code: nose_taps wrote 19'),
        Param('nose_taps_pos_y_offset', 'Nose taps: pos y offset', 19, -19, 57, 0.1, 'mm', 'form', 'nose_taps', 'Lifted from the code: nose_taps wrote 19'),
        Param('input_shaft_pos_z', 'Input shaft: pos z', -25, -75, 25, 0.1, 'mm', 'form', 'input_shaft', 'Lifted from the code: input_shaft wrote -25'),
        Param('input_shaft_cylinder_radius', 'Input shaft: cylinder radius', 5, 0.5, 25, 0.1, 'mm', 'form', 'input_shaft', 'Lifted from the code: input_shaft wrote 5'),
        Param('input_shaft_cylinder_radius_2', 'Input shaft: cylinder radius 2', 6.5, 0.65, 32.5, 0.1, 'mm', 'form', 'input_shaft', 'Lifted from the code: input_shaft wrote 6.5'),
        Param('input_shaft_cylinder_radius_3', 'Input shaft: cylinder radius 3', 4.5, 0.45, 22.5, 0.1, 'mm', 'form', 'input_shaft', 'Lifted from the code: input_shaft wrote 4.5'),
        Param('input_shaft_cylinder_height', 'Input shaft: cylinder height', 0.8, 0.08, 10.8, 0.01, 'mm', 'form', 'input_shaft', 'Lifted from the code: input_shaft wrote 0.8'),
        Param('input_shaft_cylinder_height_offset', 'Input shaft: cylinder height offset', 25, -25, 75, 0.1, 'mm', 'form', 'input_shaft', 'Lifted from the code: input_shaft wrote 25'),
        Param('input_shaft_cylinder_height_offset_2', 'Input shaft: cylinder height offset 2', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'input_shaft', 'Lifted from the code: input_shaft wrote 0.5'),
        Param('input_shaft_pos_z_offset', 'Input shaft: pos z offset', 0.6, -19.4, 20.6, 0.01, 'mm', 'form', 'input_shaft', 'Lifted from the code: input_shaft wrote 0.6'),
        Param('input_flat_pos_x', 'Input flat: pos x', 4, -16, 24, 0.1, 'mm', 'form', 'input_flat', 'Lifted from the code: input_flat wrote 4'),
        Param('input_flat_pos_z', 'Input flat: pos z', -26, -78, 26, 0.1, 'mm', 'form', 'input_flat', 'Lifted from the code: input_flat wrote -26'),
        Param('input_flat_box_length', 'Input flat: box length', 4, 0.4, 20, 0.1, 'mm', 'form', 'input_flat', 'Lifted from the code: input_flat wrote 4'),
        Param('input_flat_box_width', 'Input flat: box width', 14, 1.4, 70, 0.1, 'mm', 'form', 'input_flat', 'Lifted from the code: input_flat wrote 14'),
        Param('input_flat_box_height', 'Input flat: box height', 21, 2.1, 105, 0.1, 'mm', 'form', 'input_flat', 'Lifted from the code: input_flat wrote 21'),
        Param('planets1_range_count', 'Planets1: range count', 3, 1, 9, 1, '', 'form', 'planets1', 'Lifted from the code: planets1 wrote 3'),
        Param('carrier1_holes_cylinder_height', 'Carrier1 holes: cylinder height', 22, 2.2, 110, 0.1, 'mm', 'form', 'carrier1_holes', 'Lifted from the code: carrier1_holes wrote 22'),
        Param('carrier1_holes_pos_z_offset', 'Carrier1 holes: pos z offset', 1, -19, 21, 0.1, 'mm', 'form', 'carrier1_holes', 'Lifted from the code: carrier1_holes wrote 1'),
        Param('sun2_cylinder_radius', 'Sun2: cylinder radius', 6.2, 0.62, 31, 0.1, 'mm', 'form', 'sun2', 'Lifted from the code: sun2 wrote 6.2'),
        Param('sun2_cylinder_radius_2', 'Sun2: cylinder radius 2', 5.5, 0.55, 27.5, 0.1, 'mm', 'form', 'sun2', 'Lifted from the code: sun2 wrote 5.5'),
        Param('sun2_cylinder_height', 'Sun2: cylinder height', 0.8, 0.08, 10.8, 0.01, 'mm', 'form', 'sun2', 'Lifted from the code: sun2 wrote 0.8'),
        Param('sun2_pos_z_offset', 'Sun2: pos z offset', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'sun2', 'Lifted from the code: sun2 wrote 0.2'),
        Param('sun2_cylinder_height_offset', 'Sun2: cylinder height offset', 0.3, -19.7, 20.3, 0.01, 'mm', 'form', 'sun2', 'Lifted from the code: sun2 wrote 0.3'),
        Param('sun2_pos_z_offset_2', 'Sun2: pos z offset 2', 0.6, -19.4, 20.6, 0.01, 'mm', 'form', 'sun2', 'Lifted from the code: sun2 wrote 0.6'),
        Param('planets2_range_count', 'Planets2: range count', 3, 1, 9, 1, '', 'form', 'planets2', 'Lifted from the code: planets2 wrote 3'),
        Param('carrier2_holes_cylinder_height', 'Carrier2 holes: cylinder height', 26, 2.6, 130, 0.1, 'mm', 'form', 'carrier2_holes', 'Lifted from the code: carrier2_holes wrote 26'),
        Param('carrier2_holes_pos_z_offset', 'Carrier2 holes: pos z offset', 1, -19, 21, 0.1, 'mm', 'form', 'carrier2_holes', 'Lifted from the code: carrier2_holes wrote 1'),
        Param('output_shaft_cylinder_radius', 'Output shaft: cylinder radius', 7.75, 0.775, 38.75, 0.1, 'mm', 'form', 'output_shaft', 'Lifted from the code: output_shaft wrote 7.75'),
        Param('output_shaft_pos_z_offset', 'Output shaft: pos z offset', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'output_shaft', 'Lifted from the code: output_shaft wrote 0.2'),
        Param('output_shaft_cylinder_height_offset', 'Output shaft: cylinder height offset', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'output_shaft', 'Lifted from the code: output_shaft wrote 0.2'),
        Param('output_shaft_pos_z_offset_2', 'Output shaft: pos z offset 2', 0.1, -19.9, 20.1, 0.01, 'mm', 'form', 'output_shaft', 'Lifted from the code: output_shaft wrote 0.1'),
        Param('output_shaft_cylinder_height_offset_2', 'Output shaft: cylinder height offset 2', 0.1, -19.9, 20.1, 0.01, 'mm', 'form', 'output_shaft', 'Lifted from the code: output_shaft wrote 0.1'),
        Param('keyway_value', 'Keyway: value', -1, -21, 19, 1, 'mm', 'form', 'keyway', 'Lifted from the code: keyway wrote -1'),
        Param('keyway_value_2', 'Keyway: value 2', 1, -19, 21, 1, 'mm', 'form', 'keyway', 'Lifted from the code: keyway wrote 1'),
        Param('keyway_box_length_offset', 'Keyway: box length offset', 1, -19, 21, 0.1, 'mm', 'form', 'keyway', 'Lifted from the code: keyway wrote 1'),
        Param('keyway_zc_offset', 'Keyway: zc offset', 4, -16, 24, 1, 'mm', 'form', 'keyway', 'Lifted from the code: keyway wrote 4'),
        Param('keyway_rot_y_angle', 'Keyway: rot y angle', 90, -360, 360, 1, 'deg', 'form', 'keyway', 'Lifted from the code: keyway wrote 90'),
        Param('keyway_cylinder_height_offset', 'Keyway: cylinder height offset', 1, -19, 21, 0.1, 'mm', 'form', 'keyway', 'Lifted from the code: keyway wrote 1'),
        Param('cap_holes_range_count', 'Cap holes: range count', 3, 1, 9, 1, '', 'form', 'cap_holes', 'Lifted from the code: cap_holes wrote 3'),
        Param('cap_holes_pos_x_offset', 'Cap holes: pos x offset', 19, -19, 57, 0.1, 'mm', 'form', 'cap_holes', 'Lifted from the code: cap_holes wrote 19'),
        Param('cap_holes_pos_y_offset', 'Cap holes: pos y offset', 19, -19, 57, 0.1, 'mm', 'form', 'cap_holes', 'Lifted from the code: cap_holes wrote 19'),
        Param('key_value', 'Key: value', -1, -21, 19, 1, 'mm', 'form', 'key', 'Lifted from the code: key wrote -1'),
        Param('key_value_2', 'Key: value 2', 1, -19, 21, 1, 'mm', 'form', 'key', 'Lifted from the code: key wrote 1'),
        Param('key_zc_offset', 'Key: zc offset', 4, -16, 24, 1, 'mm', 'form', 'key', 'Lifted from the code: key wrote 4'),
        Param('key_rot_y_angle', 'Key: rot y angle', 90, -360, 360, 1, 'deg', 'form', 'key', 'Lifted from the code: key wrote 90'),
        Param('shaft_edges_safe_chamfer_arg3', 'Shaft edges: safe chamfer arg3', 0.6, -19.4, 20.6, 0.01, 'mm', 'form', 'shaft_edges', 'Lifted from the code: shaft_edges wrote 0.6'),
        Param('shaft_edges_safe_chamfer_arg3_2', 'Shaft edges: safe chamfer arg3 2', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'shaft_edges', 'Lifted from the code: shaft_edges wrote 0.5'),
    ]

    # ---- shared layout --------------------------------------------------------------------------------------------
    def setup(self, v):
        g = v["plate_gap"]
        z = {}
        z["cover_top"] = v["cover_t"] + v["spigot_h"]           # spigot face
        z["ring1_lo"] = v["cover_t"]
        z["c1_rear"] = z["cover_top"] + g                       # carrier 1 rear plate (4 mm)
        z["p1_lo"] = z["c1_rear"] + int(v["setup_value_offset_8"]) + g
        z["p1_hi"] = z["p1_lo"] + v["t1"]
        z["c1_front"] = z["p1_hi"] + g                          # front plate (5 mm)
        z["c1_top"] = z["c1_front"] + int(v["setup_value_offset"])
        z["ring1_hi"] = z["c1_top"] + g                         # ring 1 ends, its spigot goes on into ring 2
        z["ring2_lo"] = z["ring1_hi"]
        z["r2_teeth"] = z["ring2_lo"] + v["spigot_h"]
        z["c2_rear"] = z["r2_teeth"] + g
        z["p2_lo"] = z["c2_rear"] + int(v["setup_value_offset_9"]) + g
        z["p2_hi"] = z["p2_lo"] + v["t2"]
        z["c2_front"] = z["p2_hi"] + g                          # output carrier plate (7 mm)
        z["c2_top"] = z["c2_front"] + int(v["setup_value_offset_2"])
        z["teeth2_hi"] = z["c2_top"] + g
        z["flange_lo"] = z["teeth2_hi"]
        z["b1_lo"] = z["c2_top"] + v["setup_value_offset_3"]                          # 6201: shoulder on the shaft below it
        z["b1_hi"] = z["b1_lo"] + int(v["setup_value_offset_4"])
        z["b2_lo"] = z["b1_hi"] + int(v["setup_value_offset_5"])                             # 4 mm spacer between the inner rings
        z["b2_hi"] = z["b2_lo"] + int(v["setup_value_offset_6"])
        z["nose_hi"] = z["b2_hi"]
        z["cap_hi"] = z["nose_hi"] + int(v["setup_value_offset_7"])
        z["shaft_hi"] = z["cap_hi"] + v["shaft_out"]
        s1 = craft.planetary(v["m1"], int(v["zs1"]), int(v["zp1"]), 3, v["t1"], backlash=v["backlash"], sun_bore=0,
                             planet_bore=5 + v["pin_run"], ring_od=v["hd"], ring_height=z["ring1_hi"] - z["cover_top"])
        s2 = craft.planetary(v["m2"], int(v["zs2"]), int(v["zp2"]), 3, v["t2"], backlash=v["backlash"], sun_bore=0,
                             planet_bore=6 + v["pin_run"], ring_od=v["hd"],
                             ring_height=z["teeth2_hi"] - z["r2_teeth"])
        return {"z": z, "s1": s1, "s2": s2, "a1": s1["carrier_r"], "a2": s2["carrier_r"],
                "pc1": [_xy(p) for p in s1.info["planet_centres"]], "pc2": [_xy(p) for p in s2.info["planet_centres"]],
                "tie": [(v["tie_pcd"] / 2 * math.cos(math.radians(45 + 90 * k)),
                         v["tie_pcd"] / 2 * math.sin(math.radians(45 + 90 * k))) for k in range(4)]}

    def _lay(self, v):
        """setup() outside a build (assembly, derived), kept per set of values: the gear sets take seconds."""
        key = tuple(sorted((k, float(x)) for k, x in v.items()))
        if key not in _LAYOUTS:
            _LAYOUTS.clear()
            _LAYOUTS[key] = self.setup(v)
        return _LAYOUTS[key]

    def constraints(self, v):
        out = []
        for st, zs, zp in (("1", v["zs1"], v["zp1"]), ("2", v["zs2"], v["zp2"])):
            zr = zs + 2 * zp
            if (zs + zr) % 3:
                out.append(RecipeError(f"Stage {st}: three planets cannot be spaced evenly (sun {zs:g} + ring {zr:g} is "
                                       "not divisible by 3)", f"planets{st}", "Change the sun or planet teeth by one.",
                                       [f"zs{st}", f"zp{st}"]))
        if v["m2"] * (v["zs2"] + 2 * v["zp2"] + 2.5) / 2 > v["tie_pcd"] / 2 - 4:
            out.append(RecipeError("The stage-2 ring's tooth roots run into the tie-screw holes", "ring2",
                                   "Use a larger tie-screw circle or housing.", ["tie_pcd", "m2", "hd"]))
        if v["flange_pcd"] + v["flange_hole"] + 6 > v["flange_d"]:
            out.append(RecipeError("The mounting holes break out of the flange", "flange_holes",
                                   "Use a larger flange or a smaller bolt circle.", ["flange_d", "flange_pcd"]))
        return out

    # ---- input cover -------------------------------------------------------------------------------------------
    @feature("Input cover", parts=1)
    def cover(self, v, body):
        r = v["hd"] / 2
        plate = Cylinder(r, v["cover_t"], align=UP)
        spig = Pos(0, 0, v["cover_t"]) * Cylinder(v["cover_cylinder_radius"], v["spigot_h"], align=UP)
        return _pack({"cover": craft.safe_union(plate, spig)})

    @feature("Input bearing seat (6000)", role="interface")
    def cover_seat(self, v, body):
        n = _named(body)
        top = self.ctx["z"]["cover_top"]
        cut = catalog.mating({"family": "bearing", "size": "6000", "fit": 0.0}, top)
        n["cover"] = n["cover"] - Pos(0, 0, top) * cut.shape
        return _pack(n)

    @feature("O-ring groove (ISO 3601 036)", role="interface")
    def oring_groove(self, v, body):
        n = _named(body)
        cut = catalog.mating({"family": "oring", "size": "036"}, v["cover_t"])
        n["cover"] = n["cover"] - Pos(0, 0, v["cover_t"]) * cut.shape
        return _pack(n)

    @feature("Tie-screw counterbores", role="interface")
    def cover_holes(self, v, body):
        n = _named(body)
        j = parts.bolted_joint("M4", self.ctx["z"]["ring1_hi"], into="tap", head="socket")
        for x, y in self.ctx["tie"]:
            n["cover"] = n["cover"] - Pos(x, y, 0) * Rot(v["cover_holes_rot_x_angle"], 0, 0) * j.top.shape
        return _pack(n)

    # ---- housing sections and ring gears -----------------------------------------------------------------------
    @feature("Stage 1 ring housing", parts=1)
    def ring1(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        r = v["hd"] / 2
        teeth = Pos(0, 0, z["cover_top"]) * self.ctx["s1"].shapes["ring"]
        base = _tube(r, 28, z["ring1_lo"], v["spigot_h"])                     # the cover's spigot sits in here
        spig = _tube(35, 26, z["ring1_hi"], v["spigot_h"])                   # locates ring 2
        n["ring1"] = craft.safe_union(teeth, base, spig)
        return _pack(n)

    @feature("Stage 1 tie-screw holes", role="interface")
    def ring1_holes(self, v, body):
        n = _named(body)
        d = parts.clearance_d("M4")[0]
        for x, y in self.ctx["tie"]:
            n["ring1"] = n["ring1"] - Pos(x, y, self.ctx["z"]["ring1_lo"] - v["ring1_holes_pos_z_offset"]) * Cylinder(d / 2, v["ring1_holes_cylinder_height"], align=UP)
        return _pack(n)

    @feature("Output housing with stage 2 ring", parts=1)
    def ring2(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        teeth = Pos(0, 0, z["r2_teeth"]) * self.ctx["s2"].shapes["ring"]
        base = _tube(v["hd"] / 2, 35, z["ring2_lo"], v["spigot_h"])
        n["ring2"] = craft.safe_union(teeth, base)
        return _pack(n)

    @feature("Mounting flange and nose")
    def flange(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        fl = Pos(0, 0, z["flange_lo"]) * Cylinder(v["flange_d"] / 2, v["flange_t"], align=UP)
        nose = Pos(0, 0, z["flange_lo"]) * Cylinder(v["nose_d"] / 2, z["nose_hi"] - z["flange_lo"], align=UP)
        shell = craft.safe_union(fl, nose) - Pos(0, 0, z["flange_lo"] - v["flange_pos_z_offset"]) * Cylinder(v["flange_cylinder_radius_offset"] / 2, v["flange_cylinder_height"], align=UP)
        n["ring2"] = craft.safe_union(n["ring2"], shell)
        return _pack(n)

    @feature("Mounting holes", role="interface",
             expects=[contract.bolt_circle(4, 6.6, 100)])
    def flange_holes(self, v, body):
        n = _named(body)
        z0 = self.ctx["z"]["flange_lo"] - int(v["flange_holes_z0_offset"])
        for k in range(int(v["flange_holes_range_count"])):
            a = math.radians(45 + 90 * k)
            x, y = v["flange_pcd"] / 2 * math.cos(a), v["flange_pcd"] / 2 * math.sin(a)
            n["ring2"] = n["ring2"] - Pos(x, y, z0) * Cylinder(v["flange_hole"] / 2, v["flange_t"] + v["flange_holes_cylinder_height_offset"], align=UP)
        return _pack(n)

    @feature("Output bearing seats (6201, 6001)", role="interface")
    def out_seats(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        lo = catalog.mating({"family": "bearing", "size": "6201", "fit": 0.0, "lip": "no"}, 10)
        hi = catalog.mating({"family": "bearing", "size": "6001", "fit": 0.0, "lip": "no"}, 8)
        n["ring2"] = n["ring2"] - Pos(0, 0, z["b1_lo"]) * Rot(v["out_seats_rot_x_angle"], 0, 0) * lo.shape      # opens towards the gears
        n["ring2"] = n["ring2"] - Pos(0, 0, z["b2_hi"]) * hi.shape                       # opens at the nose
        n["ring2"] = n["ring2"] - Pos(0, 0, z["teeth2_hi"] - v["out_seats_pos_z_offset"]) * Cylinder(v["out_seats_cylinder_radius"], z["b1_lo"] - z["teeth2_hi"] + v["out_seats_cylinder_height_offset"], align=UP)
        return _pack(n)

    @feature("Tie-screw threads (M4)", role="interface")
    def ring2_taps(self, v, body):
        n = _named(body)
        tap = parts.tap_hole("M4", 10, "hard")
        for x, y in self.ctx["tie"]:
            n["ring2"] = n["ring2"] - Pos(x, y, self.ctx["z"]["ring2_lo"]) * Rot(v["ring2_taps_rot_x_angle"], 0, 0) * tap.shape
        return _pack(n)

    @feature("Cap screw threads (M3)", role="interface")
    def nose_taps(self, v, body):
        n = _named(body)
        j = parts.bolted_joint("M3", 4, into="tap", head="socket")
        for k in range(int(v["nose_taps_range_count"])):
            a = math.radians(90 + 120 * k)
            # the joint's frame has z = 0 on the clamped part's top face: the cap's top
            n["ring2"] = n["ring2"] - Pos(v["nose_taps_pos_x_offset"] * math.cos(a), v["nose_taps_pos_y_offset"] * math.sin(a), self.ctx["z"]["cap_hi"]) * j.bottom.shape
        return _pack(n)

    # ---- input shaft and stage 1 ---------------------------------------------------------------------------------
    @feature("Input pinion shaft", parts=1)
    def input_shaft(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        sun = Pos(0, 0, z["p1_lo"]) * self.ctx["s1"].shapes["sun"]
        journal = Pos(0, 0, v["input_shaft_pos_z"]) * Cylinder(v["input_shaft_cylinder_radius"], z["cover_top"] + v["input_shaft_cylinder_height_offset"], align=UP)
        shoulder = Pos(0, 0, z["cover_top"]) * Cylinder(v["input_shaft_cylinder_radius_2"], z["p1_lo"] - z["cover_top"] - v["input_shaft_cylinder_height_offset_2"], align=UP)
        neck = Pos(0, 0, z["p1_lo"] - v["input_shaft_pos_z_offset"]) * Cylinder(v["input_shaft_cylinder_radius_3"], v["input_shaft_cylinder_height"], align=UP)            # under the sun's root circle
        n["input_shaft"] = craft.safe_union(journal, shoulder, neck, sun)
        return _pack(n)

    @feature("Input flat", role="interface")
    def input_flat(self, v, body):
        n = _named(body)
        n["input_shaft"] = n["input_shaft"] - Pos(v["input_flat_pos_x"], 0, v["input_flat_pos_z"]) * Box(v["input_flat_box_length"], v["input_flat_box_width"], v["input_flat_box_height"], align=(Align.MIN, Align.CENTER, Align.MIN))
        return _pack(n)

    @feature("Stage 1 planets", parts=3)
    def planets1(self, v, body):
        n = _named(body)
        for k in range(int(v["planets1_range_count"])):
            n[f"planet1_{k + 1}"] = Pos(0, 0, self.ctx["z"]["p1_lo"]) * self.ctx["s1"].shapes[f"planet{k}"]
        return _pack(n)

    def _cage(self, a, centres, r_plate, r_sun, r_planet, z_rear, z_lo, z_hi, front_t, bore):
        """A carrier cage: rear plate, three webs between the planets, front plate."""
        rear = _tube(r_plate, bore, z_rear, 4)
        web = _tube(r_plate, r_sun, z_lo - 0.5, z_hi - z_lo + 1.0)
        for x, y in centres:
            web = web - Pos(x, y, z_lo - 1) * Cylinder(r_planet, z_hi - z_lo + 2, align=UP)
        front = Pos(0, 0, z_hi + 0.5) * Cylinder(r_plate, front_t, align=UP)
        return craft.safe_union(rear, web, front)

    @feature("Stage 1 carrier", parts=1)
    def carrier1(self, v, body):
        n = _named(body)
        z, m, zs, zp = self.ctx["z"], v["m1"], v["zs1"], v["zp1"]
        cage = self._cage(self.ctx["a1"], self.ctx["pc1"], 21.5, m * (zs + 2) / 2 + 1.5, m * (zp + 2) / 2 + 1.0,
                          z["c1_rear"], z["p1_lo"], z["p1_hi"], 5, m * (zs + 2) / 2 + 0.75)
        n["carrier1"] = cage
        return _pack(n)

    @feature("Stage 1 dowel holes", role="interface")
    def carrier1_holes(self, v, body):
        n = _named(body)
        hd = catalog.describe({"family": "dowel", "size": "5", "length": 20})["mating"]["hole_d"]["value"]
        for x, y in self.ctx["pc1"]:
            n["carrier1"] = n["carrier1"] - Pos(x, y, self.ctx["z"]["c1_rear"] - v["carrier1_holes_pos_z_offset"]) * Cylinder(hd / 2, v["carrier1_holes_cylinder_height"], align=UP)
        return _pack(n)

    @feature("Stage 2 sun on the carrier hub")
    def sun2(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        hub = Pos(0, 0, z["c1_top"] - v["sun2_pos_z_offset"]) * Cylinder(v["sun2_cylinder_radius"], z["p2_lo"] - z["c1_top"] - v["sun2_cylinder_height_offset"], align=UP)
        neck = Pos(0, 0, z["p2_lo"] - v["sun2_pos_z_offset_2"]) * Cylinder(v["sun2_cylinder_radius_2"], v["sun2_cylinder_height"], align=UP)            # under the sun's root circle
        sun = Pos(0, 0, z["p2_lo"]) * self.ctx["s2"].shapes["sun"]
        n["carrier1"] = craft.safe_union(n["carrier1"], hub, neck, sun)
        return _pack(n)

    @feature("Stage 1 dowels (ISO 8734 5 x 20)", parts=3)
    def pins1(self, v, body):
        n = _named(body)
        pin = catalog.build({"family": "dowel", "size": "5", "length": 20}).shape
        for k, (x, y) in enumerate(self.ctx["pc1"]):
            n[f"pin1_{k + 1}"] = _place_bottom(pin, x, y, self.ctx["z"]["c1_rear"])
        return _pack(n)

    # ---- stage 2 and the output ----------------------------------------------------------------------------------
    @feature("Stage 2 planets", parts=3)
    def planets2(self, v, body):
        n = _named(body)
        for k in range(int(v["planets2_range_count"])):
            n[f"planet2_{k + 1}"] = Pos(0, 0, self.ctx["z"]["p2_lo"]) * self.ctx["s2"].shapes[f"planet{k}"]
        return _pack(n)

    @feature("Output carrier", parts=1)
    def carrier2(self, v, body):
        n = _named(body)
        z, m, zs, zp = self.ctx["z"], v["m2"], v["zs2"], v["zp2"]
        n["carrier2"] = self._cage(self.ctx["a2"], self.ctx["pc2"], 27.5, m * (zs + 2) / 2 + 1.5,
                                   m * (zp + 2) / 2 + 1.0, z["c2_rear"], z["p2_lo"], z["p2_hi"], 7,
                                   m * (zs + 2) / 2 + 0.75)
        return _pack(n)

    @feature("Stage 2 dowel holes", role="interface")
    def carrier2_holes(self, v, body):
        n = _named(body)
        hd = catalog.describe({"family": "dowel", "size": "6", "length": 24})["mating"]["hole_d"]["value"]
        for x, y in self.ctx["pc2"]:
            n["carrier2"] = n["carrier2"] - Pos(x, y, self.ctx["z"]["c2_rear"] - v["carrier2_holes_pos_z_offset"]) * Cylinder(hd / 2, v["carrier2_holes_cylinder_height"], align=UP)
        return _pack(n)

    @feature("Output shaft", role="interface", expects=[contract.cylinder(12, "boss")])
    def output_shaft(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        shoulder = Pos(0, 0, z["c2_top"] - v["output_shaft_pos_z_offset"]) * Cylinder(v["output_shaft_cylinder_radius"], z["b1_lo"] - z["c2_top"] + v["output_shaft_cylinder_height_offset"], align=UP)
        shaft = Pos(0, 0, z["b1_lo"] - v["output_shaft_pos_z_offset_2"]) * Cylinder(v["shaft_d"] / 2, z["shaft_hi"] - z["b1_lo"] + v["output_shaft_cylinder_height_offset_2"], align=UP)
        n["carrier2"] = craft.safe_union(n["carrier2"], shoulder, shaft)
        return _pack(n)

    @feature("Keyway (DIN 6885 4 x 4)", role="interface")
    def keyway(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        b, L = v["key_b"], v["key_l"]
        slot = Box(v["key_t1"] + v["keyway_box_length_offset"], b, L - b, align=(Align.MIN, Align.CENTER, Align.CENTER))
        for s in (int(v["keyway_value"]), int(v["keyway_value_2"])):
            slot = slot + Pos(0, 0, s * (L - b) / 2) * Rot(0, v["keyway_rot_y_angle"], 0) * Cylinder(b / 2, v["key_t1"] + v["keyway_cylinder_height_offset"], align=UP)
        zc = z["shaft_hi"] - int(v["keyway_zc_offset"]) - L / 2
        n["carrier2"] = n["carrier2"] - Pos(v["shaft_d"] / 2 - v["key_t1"], 0, zc) * slot
        return _pack(n)

    @feature("Centre hole (M4)", role="interface")
    def centre_hole(self, v, body):
        n = _named(body)
        n["carrier2"] = n["carrier2"] - Pos(0, 0, self.ctx["z"]["shaft_hi"]) * parts.tap_hole("M4", 10, "hard").shape
        return _pack(n)

    @feature("Stage 2 dowels (ISO 8734 6 x 24)", parts=3)
    def pins2(self, v, body):
        n = _named(body)
        pin = catalog.build({"family": "dowel", "size": "6", "length": 24}).shape
        for k, (x, y) in enumerate(self.ctx["pc2"]):
            n[f"pin2_{k + 1}"] = _place_bottom(pin, x, y, self.ctx["z"]["c2_rear"])
        return _pack(n)

    # ---- bought parts -------------------------------------------------------------------------------------------
    @feature("Input bearing 6000-2Z", parts=1)
    def bearing_in(self, v, body):
        n = _named(body)
        b = _bearing("6000")
        n["bearing_in"] = _place_bottom(b, 0, 0, self.ctx["z"]["cover_top"] - 8)
        return _pack(n)

    @feature("Output bearing 6201-2Z", parts=1)
    def bearing_a(self, v, body):
        n = _named(body)
        b = _bearing("6201")
        n["bearing_a"] = _place_bottom(b, 0, 0, self.ctx["z"]["b1_lo"])
        return _pack(n)

    @feature("Bearing spacer", parts=1)
    def spacer(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        n["spacer"] = _tube(7.75, v["shaft_d"] / 2, z["b1_hi"], z["b2_lo"] - z["b1_hi"])
        return _pack(n)

    @feature("Output bearing 6001-2Z", parts=1)
    def bearing_b(self, v, body):
        n = _named(body)
        b = _bearing("6001")
        n["bearing_b"] = _place_bottom(b, 0, 0, self.ctx["z"]["b2_lo"])
        return _pack(n)

    @feature("Bearing cap", parts=1)
    def cap(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        n["cap"] = _tube(v["nose_d"] / 2, 9, z["nose_hi"], z["cap_hi"] - z["nose_hi"])
        return _pack(n)

    @feature("Cap screw counterbores", role="interface")
    def cap_holes(self, v, body):
        n = _named(body)
        j = parts.bolted_joint("M3", 4, into="tap", head="socket")
        for k in range(int(v["cap_holes_range_count"])):
            a = math.radians(90 + 120 * k)
            n["cap"] = n["cap"] - Pos(v["cap_holes_pos_x_offset"] * math.cos(a), v["cap_holes_pos_y_offset"] * math.sin(a), self.ctx["z"]["cap_hi"]) * j.top.shape
        return _pack(n)

    @feature("Parallel key (DIN 6885 A 4 x 4 x 18)", parts=1)
    def key(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        b, h, L = v["key_b"], v["key_h"], v["key_l"]
        k = Box(h, b, L - b, align=(Align.MIN, Align.CENTER, Align.CENTER))
        for s in (int(v["key_value"]), int(v["key_value_2"])):
            k = k + Pos(0, 0, s * (L - b) / 2) * Rot(0, v["key_rot_y_angle"], 0) * Cylinder(b / 2, h, align=UP)
        zc = z["shaft_hi"] - int(v["key_zc_offset"]) - L / 2
        n["key"] = Pos(v["shaft_d"] / 2 - v["key_t1"], 0, zc) * k
        return _pack(n)

    @feature("O-ring ISO 3601 036 (60.05 x 1.78)", parts=1)
    def oring(self, v, body):
        n = _named(body)
        n["oring"] = Pos(0, 0, v["cover_t"]) * catalog.build({"family": "oring", "size": "036"}).shape
        return _pack(n)

    # ---- finish ---------------------------------------------------------------------------------------------------
    @feature("Housing edge chamfers", role="finish")
    def edges(self, v, body):
        n = _named(body)
        c = v["edge"]
        for name, rr in (("cover", v["hd"] / 2), ("ring1", v["hd"] / 2), ("ring2", v["hd"] / 2),
                         ("ring2", v["flange_d"] / 2), ("ring2", v["nose_d"] / 2), ("cap", v["nose_d"] / 2)):
            s = n[name]
            es = [e for e in s.edges() if e.geom_type.name == "CIRCLE" and abs(e.radius - rr) < 1e-3]
            n[name] = craft.safe_chamfer(s, es, c)
        return _pack(n)

    @feature("Shaft end chamfers", role="finish")
    def shaft_edges(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        s = n["carrier2"]
        es = [e for e in s.edges() if e.geom_type.name == "CIRCLE" and abs(e.radius - v["shaft_d"] / 2) < 1e-3
              and abs(e.center().Z - z["shaft_hi"]) < 1e-3]
        n["carrier2"] = craft.safe_chamfer(s, es, v["shaft_edges_safe_chamfer_arg3"])
        s = n["input_shaft"]
        es = [e for e in s.edges() if e.geom_type.name == "CIRCLE" and abs(e.radius - 5) < 1e-3 and e.center().Z < -24]
        n["input_shaft"] = craft.safe_chamfer(s, es, v["shaft_edges_safe_chamfer_arg3_2"])
        return _pack(n)

    # ---- what it computes --------------------------------------------------------------------------------------
    def derived(self, v):
        zr1, zr2 = v["zs1"] + 2 * v["zp1"], v["zs2"] + 2 * v["zp2"]
        i1, i2 = 1 + zr1 / v["zs1"], 1 + zr2 / v["zs2"]
        f = craft.iso_fit("H7/f7", 5)
        return [
            {"key": "ratio1", "label": "Stage 1 reduction", "value": i1, "unit": "", "feature": "planets1",
             "formula": "1 + Zr / Zs (ring fixed, sun in, carrier out)", "interface": False},
            {"key": "ratio2", "label": "Stage 2 reduction", "value": i2, "unit": "", "feature": "planets2",
             "formula": "1 + Zr / Zs", "interface": False},
            {"key": "ratio", "label": "Overall reduction", "value": i1 * i2, "unit": "", "feature": "planets2",
             "formula": "i1 x i2", "interface": False},
            {"key": "ring1_teeth", "label": "Stage 1 ring teeth", "value": zr1, "unit": "", "feature": "ring1",
             "formula": "Zs + 2 Zp", "interface": False},
            {"key": "ring2_teeth", "label": "Stage 2 ring teeth", "value": zr2, "unit": "", "feature": "ring2",
             "formula": "Zs + 2 Zp", "interface": False},
            {"key": "a1", "label": "Stage 1 centre distance", "value": v["m1"] * (v["zs1"] + v["zp1"]) / 2, "unit": "mm",
             "feature": "carrier1", "formula": "m (Zs + Zp) / 2", "interface": True},
            {"key": "a2", "label": "Stage 2 centre distance", "value": v["m2"] * (v["zs2"] + v["zp2"]) / 2, "unit": "mm",
             "feature": "carrier2", "formula": "m (Zs + Zp) / 2", "interface": True},
            {"key": "eq1", "label": "Stage 1 assembly condition (Zs + Zr) / 3", "value": (v["zs1"] + zr1) / 3, "unit": "",
             "feature": "planets1", "formula": "whole number for three equally spaced planets", "interface": False},
            {"key": "eq2", "label": "Stage 2 assembly condition (Zs + Zr) / 3", "value": (v["zs2"] + zr2) / 3, "unit": "",
             "feature": "planets2", "formula": "whole number for three equally spaced planets", "interface": False},
            {"key": "cr1", "label": "Stage 1 sun/planet contact ratio",
             "value": parts.contact_ratio(v["m1"], int(v["zs1"]), int(v["zp1"])), "unit": "", "feature": "planets1",
             "formula": "involute, 20 deg, standard addendum (form.parts)", "interface": False},
            {"key": "cr2", "label": "Stage 2 sun/planet contact ratio",
             "value": parts.contact_ratio(v["m2"], int(v["zs2"]), int(v["zp2"])), "unit": "", "feature": "planets2",
             "formula": "involute, 20 deg, standard addendum (form.parts)", "interface": False},
            {"key": "spigot_fit", "label": "Cover spigot fit H7/g6 at 56 mm, clearance max", "unit": "mm",
             "value": craft.iso_fit("H7/g6", 56)["clearance"][1], "feature": "cover", "formula": "ISO 286", "interface": True},
            {"key": "pin_fit", "label": "Reference: H7/f7 at 5 mm, clearance max", "unit": "mm", "value": f["clearance"][1],
             "feature": "planets1", "formula": "ISO 286", "interface": True},
        ]

    def appearance(self, v):
        return [{"features": ["cover", "cover_seat", "oring_groove", "cover_holes", "ring1", "ring1_holes", "ring2",
                              "flange", "flange_holes", "out_seats", "ring2_taps", "nose_taps", "cap", "cap_holes",
                              "edges"], "finish": "satin", "color": "#3a3f45"},
                {"features": ["input_shaft", "input_flat", "planets1", "carrier1", "carrier1_holes", "sun2", "planets2",
                              "carrier2", "carrier2_holes", "output_shaft", "keyway", "centre_hole", "shaft_edges"],
                 "finish": "metal", "color": "#b9bdc2"},
                {"features": ["pins1", "pins2", "bearing_in", "bearing_a", "bearing_b", "spacer", "key"],
                 "finish": "metal", "color": "#d7d9dc"},
                {"features": ["oring"], "finish": "matte", "color": "#151515"}]

    # ---- assembly ---------------------------------------------------------------------------------------------------
    def assembly(self, v):
        c = self._lay(v)
        z = c["z"]
        R = math.radians

        def at(x, y, zz):                     # a point of the part as modelled (axis Z)
            return (float(x), float(y), float(zz))

        def X(p):                             # the same point in the assembled frame (axis along +X)
            return (float(p[2]), float(p[1]), float(-p[0]))

        hd = v["hd"] / 2
        a1, a2 = c["a1"], c["a2"]
        p1, p2 = c["pc1"], c["pc2"]
        ex = lambda d: (float(d), 0.0, 0.0)  # noqa: E731
        P = []
        P.append(Part("ring2", "Output housing", at(0, hd - 2, z["ring2_lo"] + 2), rotate=TO_X, explode=ex(0),
                      material="AL-6061", note="Stand the output housing on its flange."))
        P.append(Part("bearing_a", "Bearing 6201-2Z", at(0, 15, z["b1_lo"] + 5), rotate=TO_X, explode=ex(-25),
                      attach="ring2", note="Press the 6201 into the housing from the gear side."))
        P.append(Part("bearing_b", "Bearing 6001-2Z", at(0, 13, z["b2_lo"] + 4), rotate=TO_X, explode=ex(40),
                      attach="ring2", note="Press the 6001 in from the nose side."))
        P.append(Part("cap", "Bearing cap", at(0, 21, z["nose_hi"] + 2), rotate=TO_X, explode=ex(70), attach="ring2",
                      note="Screw the bearing cap on (3 x M3)."))
        P.append(Part("carrier2", "Output carrier and shaft", at(0, 0, z["c2_front"] + 3), rotate=TO_X, explode=ex(-95),
                      material="STEEL-4140", note="Push the output shaft through the bearings from inside."))
        P.append(Part("spacer", "Bearing spacer", at(0, 7, (z["b1_hi"] + z["b2_lo"]) / 2), rotate=TO_X, explode=ex(125),
                      attach="carrier2", note="Slide the spacer over the shaft between the bearings."))
        P.append(Part("key", "Parallel key 4 x 4 x 18", at(v["shaft_d"] / 2, 0, z["shaft_hi"] - 4 - v["key_l"] / 2),
                      rotate=TO_X, explode=(0.0, 0.0, -20.0), attach="carrier2", note="Fit the key."))
        for k in range(3):
            x, y = p2[k]
            u = (x / a2, y / a2)
            P.append(Part(f"pin2_{k + 1}", f"Stage 2 dowel {k + 1}", at(x, y, z["c2_rear"] + 1), rotate=TO_X,
                          explode=(-45.0, 0.0, 0.0), attach="carrier2", note="Press the dowels into the carrier."))
            P.append(Part(f"planet2_{k + 1}", f"Stage 2 planet {k + 1}", at(x + 6.5 * u[0], y + 6.5 * u[1], z["p2_lo"] + 6),
                          rotate=TO_X, explode=(0.0, 26 * u[1], -26 * u[0]), material="STEEL-4140",
                          note="Put the planets on the dowels."))
        P.append(Part("ring1", "Stage 1 ring housing", at(0, hd - 2, z["ring1_lo"] + 6), rotate=TO_X, explode=ex(-110),
                      material="AL-6061", note="Set the stage 1 ring on the output housing's spigot."))
        P.append(Part("carrier1", "Stage 1 carrier with stage 2 sun", at(0, 0, z["c1_front"] + 2), rotate=TO_X,
                      explode=ex(-170), material="STEEL-4140", note="Drop the stage 1 carrier in; its sun meshes with stage 2."))
        for k in range(3):
            x, y = p1[k]
            u = (x / a1, y / a1)
            P.append(Part(f"pin1_{k + 1}", f"Stage 1 dowel {k + 1}", at(x, y, z["c1_rear"] + 1), rotate=TO_X,
                          explode=(-40.0, 0.0, 0.0), attach="carrier1", note="Press the dowels into the carrier."))
            P.append(Part(f"planet1_{k + 1}", f"Stage 1 planet {k + 1}", at(x + 5.5 * u[0], y + 5.5 * u[1], z["p1_lo"] + 5),
                          rotate=TO_X, explode=(0.0, 22 * u[1], -22 * u[0]), material="STEEL-4140",
                          note="Put the planets on the dowels."))
        P.append(Part("input_shaft", "Input pinion shaft", at(0, 0, -10), rotate=TO_X, explode=ex(-215),
                      material="STEEL-4140", note="Insert the pinion shaft into the planets."))
        P.append(Part("oring", "O-ring 036", at(30.9, 0, v["cover_t"] - 0.4), rotate=TO_X, explode=ex(-232),
                      material="NBR", note="Lay the O-ring in the cover's groove."))
        P.append(Part("cover", "Input cover", at(0, hd - 3, 4), rotate=TO_X, explode=ex(-265), material="AL-6061",
                      note="Close with the input cover and the four tie screws."))
        P.append(Part("bearing_in", "Bearing 6000-2Z", at(0, 11, z["cover_top"] - 4), rotate=TO_X, explode=ex(22),
                      attach="cover", note="Press the 6000 into the cover."))
        ax = (1.0, 0.0, 0.0)
        joints = [hinge("input_shaft", ax, (0, 0, 0), (0, 360), 13, id="input", label="Input shaft"),
                  hinge("carrier1", ax, (0, 0, 0), (0, 360), 13, id="carrier1", label="Stage 1 carrier"),
                  hinge("carrier2", ax, (0, 0, 0), (0, 360), 13, id="output", label="Output shaft")]
        couplings = [Coupling("input", "carrier1", v["zs1"] / (v["zs1"] + v["zs1"] + 2 * v["zp1"]), label="Stage 1"),
                     Coupling("carrier1", "output", v["zs2"] / (v["zs2"] + v["zs2"] + 2 * v["zp2"]), label="Stage 2")]
        for st, pc, zz, zp, zs, par in (("1", p1, z["p1_lo"], v["zp1"], v["zs1"], "carrier1"),
                                       ("2", p2, z["p2_lo"], v["zp2"], v["zs2"], "carrier2")):
            zr = zs + 2 * zp
            for k, (x, y) in enumerate(pc):
                jid = f"planet{st}_{k + 1}"
                joints.append(hinge(jid, ax, X(at(x, y, zz)), (0, 360), 9, parent=par, id=jid,
                                    label=f"Stage {st} planet {k + 1} spin"))
                couplings.append(Coupling(par if par != "carrier2" else "output", jid, -zr / zp, label=f"Planet {st}.{k + 1}"))
        mates = [Mate("cover", "oring", "contact", label="O-ring in its groove"),
                 Mate("ring1", "oring", "press", label="O-ring squeeze"),
                 Mate("bearing_in", "input_shaft", "contact", label="6000 on the input journal"),
                 Mate("bearing_a", "carrier2", "contact", label="6201 on the output journal"),
                 Mate("bearing_b", "carrier2", "contact", label="6001 on the output journal"),
                 Mate("bearing_a", "spacer", "contact", label="Spacer on the 6201 inner ring"),
                 Mate("bearing_b", "spacer", "contact", label="Spacer on the 6001 inner ring")]
        for k in range(3):
            i = k + 1
            mates += [Mate("input_shaft", f"planet1_{i}", "contact", label=f"Sun 1 / planet 1.{i} mesh"),
                      Mate("ring1", f"planet1_{i}", "contact", label=f"Ring 1 / planet 1.{i} mesh"),
                      Mate("carrier1", f"planet2_{i}", "contact", label=f"Sun 2 / planet 2.{i} mesh"),
                      Mate("ring2", f"planet2_{i}", "contact", label=f"Ring 2 / planet 2.{i} mesh"),
                      Mate(f"pin1_{i}", "carrier1", "press", label=f"Dowel 1.{i} in the carrier"),
                      Mate(f"pin2_{i}", "carrier2", "press", label=f"Dowel 2.{i} in the carrier"),
                      Mate(f"pin1_{i}", f"planet1_{i}", "contact", label=f"Planet 1.{i} on its dowel"),
                      Mate(f"pin2_{i}", f"planet2_{i}", "contact", label=f"Planet 2.{i} on its dowel")]
        tie = parts.bolted_joint("M4", z["ring1_hi"], into="tap", head="socket")
        capj = parts.bolted_joint("M3", 4, into="tap", head="socket")
        hw = tie.hardware(4, after="cover", note="Tie screws through the cover and the stage 1 ring into the output housing.")
        hw += capj.hardware(3, after="cap", note="Bearing cap screws.")
        return Assembly(parts=P, joints=joints, mates=mates, couplings=couplings, hardware=hw, budget_s=600,
                        clearance_warn=0.01)      # machined parts: 0.01 mm, not the FDM 0.1 mm
