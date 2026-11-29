"""Two-axis pan-tilt head on NEMA 17 steppers. Pan: the motor hangs under the base deck (31 mm square pattern, Ø22
pilot) and drives the yoke's Ø8 spindle through a beam coupling; the spindle runs in two 608 bearings in the deck's
column, located down by the yoke on the upper bearing and up by a DIN 705 collar under the lower one. Tilt: the
cradle's Ø8 trunnions run in a 608 in each yoke arm; the tilt motor sits on a square flange at the end of the right
arm's coupling housing. Ribbed arms, gussets under the column, cable channels through the deck, the yoke plate and up
the arms.

Modelled in place: pan axis Z, tilt axis X at the trunnion height. Form Studio showcase design."""
import math

from build123d import Align, Axis, Box, Compound, Cylinder, Plane, Pos, RectangleRounded, Rot, extrude

from form import catalog, contract, craft, parts
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Assembly, Mate, Param, Part, RecipeError, hinge

UP = (Align.CENTER, Align.CENTER, Align.MIN)
YZ = (0.0, 90.0, 0.0)                         # a Z-axis part turned to lie along +X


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


def _tube(r_out, r_in, z0, h):
    t = Pos(0, 0, z0) * Cylinder(r_out, h, align=UP)
    return t - Pos(0, 0, z0 - 0.5) * Cylinder(r_in, h + 1, align=UP) if r_in > 0 else t


def _xbar(r, x0, x1, z, y=0.0):
    """A cylinder of radius r along X from x0 to x1, its axis at (y, z)."""
    return Pos(x0, y, z) * Rot(*YZ) * Cylinder(r, x1 - x0, align=UP)


def _yz_plate(pts, x0, t):
    """A plate in the YZ plane from x0 to x0 + t; pts are (y, z) counter-clockwise seen from +X."""
    face = craft.polygon_profile(pts)
    return extrude(Plane(origin=(x0, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0)) * face, t)


def _bottom_at(shape, x, y, z):
    b = shape.bounding_box()
    return Pos(x - (b.min.X + b.max.X) / 2, y - (b.min.Y + b.max.Y) / 2, z - b.min.Z) * shape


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
    title = "Pan-tilt head"
    summary = ("Two-axis pan-tilt head on NEMA 17 steppers: beam couplings, 608 bearings on both axes, ribbed yoke "
               "arms, a DIN 705 collar on the pan spindle and cable channels through the base, yoke and arms.")
    solids = 13
    refine = False
    params = [
        Param("base_d", "Base diameter", 110, 90, 160, 1, "mm", "form", "base"),
        Param("wall", "Base wall", 4, 3, 8, 0.5, "mm", "form", "base"),
        Param("cover_t", "Bottom cover thickness", 5, 3, 10, 0.5, "mm", "form", "cover"),
        Param("bay_h", "Motor bay height", 44, 42, 70, 1, "mm", "form", "base",
              "NEMA 17 body (40 mm, as chosen) plus 4 mm under it."),
        Param("deck_t", "Deck thickness", 6, 5, 12, 0.5, "mm", "form", "base"),
        Param("boss_d", "Spindle column diameter", 34, 30, 50, 0.5, "mm", "form", "column"),
        Param("cav_d", "Coupling bore", 24, 22, 30, 0.5, "mm", "interface", "column"),
        Param("span", "Yoke inside width", 132, 110, 200, 1, "mm", "brief", "yoke"),
        Param("arm_t", "Arm thickness", 8, 6, 14, 0.5, "mm", "form", "arms"),
        Param("plate_t", "Yoke plate thickness", 10, 6, 16, 0.5, "mm", "form", "yoke"),
        Param("plate_w", "Yoke plate width", 56, 40, 90, 1, "mm", "form", "yoke"),
        Param("axis_h", "Tilt axis above the yoke plate", 100, 80, 160, 1, "mm", "brief", "arms"),
        Param("arm_top_w", "Arm width at the axis", 40, 34, 60, 1, "mm", "form", "arms"),
        Param("cheek_t", "Cradle cheek thickness", 8, 6, 12, 0.5, "mm", "form", "cradle"),
        Param("side_gap", "Cheek to arm gap", 1.5, 0.8, 4, 0.1, "mm", "interface", "cradle"),
        Param("drop", "Cradle plate below the axis", 60, 40, 90, 1, "mm", "brief", "cradle"),
        Param("cradle_d", "Cradle plate depth", 70, 50, 100, 1, "mm", "form", "cradle"),
        Param("cradle_t", "Cradle plate thickness", 8, 5, 12, 0.5, "mm", "form", "cradle"),
        Param("rib_h", "Arm rib depth", 6, 3, 10, 0.5, "mm", "form", "arm_ribs"),
        Param("chan_w", "Cable channel width", 6, 4, 10, 0.5, "mm", "access", "arm_channels"),
        Param("tilt_lo", "Tilt range down", -90, -120, 0, 5, "deg", "brief", "cradle"),
        Param("tilt_hi", "Tilt range up", 90, 0, 120, 5, "deg", "brief", "cradle"),
        Param("edge", "Edge break", 1.0, 0.3, 2.5, 0.1, "mm", "form", "edges"),
        Param('setup_value_offset', 'Setup: value offset', 26, -26, 78, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 26'),
        Param('setup_value_offset_2', 'Setup: value offset 2', 12, -12, 36, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 12'),
        Param('setup_value_offset_3', 'Setup: value offset 3', 25, -25, 75, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 25'),
        Param('setup_value_offset_4', 'Setup: value offset 4', 1, -19, 21, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 1'),
        Param('setup_value_offset_5', 'Setup: value offset 5', 2, -18, 22, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 2'),
        Param('setup_value_offset_6', 'Setup: value offset 6', 8, -12, 28, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 8'),
        Param('setup_value_offset_7', 'Setup: value offset 7', 7, -13, 27, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 7'),
        Param('setup_value_offset_8', 'Setup: value offset 8', 5, -15, 25, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 5'),
        Param('setup_value_offset_9', 'Setup: value offset 9', 7, -13, 27, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 7'),
        Param('setup_value_offset_10', 'Setup: value offset 10', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', '', 'Lifted from the code: setup wrote 0.5'),
        Param('setup_value_offset_11', 'Setup: value offset 11', 2, -18, 22, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 2'),
        Param('setup_value_offset_12', 'Setup: value offset 12', 25, -25, 75, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 25'),
        Param('setup_value_offset_13', 'Setup: value offset 13', 12, -12, 36, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 12'),
        Param('setup_value_offset_14', 'Setup: value offset 14', 1, -19, 21, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 1'),
        Param('setup_value_offset_15', 'Setup: value offset 15', 26, -26, 78, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 26'),
        Param('setup_value_offset_16', 'Setup: value offset 16', 6, -14, 26, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 6'),
        Param('column_pos_z_offset', 'Column: pos z offset', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'column', 'Lifted from the code: column wrote 0.2'),
        Param('column_cylinder_height_offset', 'Column: cylinder height offset', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'column', 'Lifted from the code: column wrote 0.2'),
        Param('gussets_value', 'Gussets: value', 34, -34, 102, 1, 'mm', 'form', 'gussets', 'Lifted from the code: gussets wrote 34'),
        Param('gussets_value_2', 'Gussets: value 2', 30, -30, 90, 1, 'mm', 'form', 'gussets', 'Lifted from the code: gussets wrote 30'),
        Param('gussets_range_count', 'Gussets: range count', 4, 1, 12, 1, '', 'form', 'gussets', 'Lifted from the code: gussets wrote 4'),
        Param('gussets_value_offset', 'Gussets: value offset', 1, -19, 21, 1, 'mm', 'form', 'gussets', 'Lifted from the code: gussets wrote 1'),
        Param('gussets_extrude_amount', 'Gussets: extrude amount', 2, 0.2, 12, 0.1, 'mm', 'form', 'gussets', 'Lifted from the code: gussets wrote 2'),
        Param('gussets_rot_z_angle_offset', 'Gussets: rot z angle offset', 90, -360, 360, 1, 'deg', 'form', 'gussets', 'Lifted from the code: gussets wrote 90'),
        Param('pan_mount_rot_x_angle', 'Pan mount: rot x angle', 180, -360, 360, 1, 'deg', 'form', 'pan_mount', 'Lifted from the code: pan_mount wrote 180'),
        Param('column_bore_lo_offset', 'Column bore: lo offset', 2.2, -17.8, 22.2, 0.1, 'mm', 'form', 'column_bore', 'Lifted from the code: column_bore wrote 2.2'),
        Param('column_seats_cylinder_radius', 'Column seats: cylinder radius', 8, 0.8, 40, 0.1, 'mm', 'form', 'column_seats', 'Lifted from the code: column_seats wrote 8'),
        Param('column_seats_cylinder_height', 'Column seats: cylinder height', 6, 0.6, 30, 0.1, 'mm', 'form', 'column_seats', 'Lifted from the code: column_seats wrote 6'),
        Param('column_seats_rot_x_angle', 'Column seats: rot x angle', 180, -360, 360, 1, 'deg', 'form', 'column_seats', 'Lifted from the code: column_seats wrote 180'),
        Param('column_seats_pos_z_offset', 'Column seats: pos z offset', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'column_seats', 'Lifted from the code: column_seats wrote 0.5'),
        Param('base_bosses_range_count', 'Base bosses: range count', 4, 1, 12, 1, '', 'form', 'base_bosses', 'Lifted from the code: base_bosses wrote 4'),
        Param('base_bosses_cylinder_radius', 'Base bosses: cylinder radius', 5.5, 0.55, 27.5, 0.1, 'mm', 'form', 'base_bosses', 'Lifted from the code: base_bosses wrote 5.5'),
        Param('base_bosses_cylinder_height_offset', 'Base bosses: cylinder height offset', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'base_bosses', 'Lifted from the code: base_bosses wrote 0.2'),
        Param('base_bosses_pos_x_offset', 'Base bosses: pos x offset', 4, -16, 24, 0.1, 'mm', 'form', 'base_bosses', 'Lifted from the code: base_bosses wrote 4'),
        Param('base_bosses_pos_y_offset', 'Base bosses: pos y offset', 4, -16, 24, 0.1, 'mm', 'form', 'base_bosses', 'Lifted from the code: base_bosses wrote 4'),
        Param('base_taps_r_offset', 'Base taps: r offset', 4, -16, 24, 1, 'mm', 'form', 'base_taps', 'Lifted from the code: base_taps wrote 4'),
        Param('base_taps_range_count', 'Base taps: range count', 4, 1, 12, 1, '', 'form', 'base_taps', 'Lifted from the code: base_taps wrote 4'),
        Param('base_taps_rot_x_angle', 'Base taps: rot x angle', 180, -360, 360, 1, 'deg', 'form', 'base_taps', 'Lifted from the code: base_taps wrote 180'),
        Param('base_cable_cylinder_radius', 'Base cable: cylinder radius', 5, 0.5, 25, 0.1, 'mm', 'form', 'base_cable', 'Lifted from the code: base_cable wrote 5'),
        Param('base_cable_cylinder_radius_2', 'Base cable: cylinder radius 2', 6, 0.6, 30, 0.1, 'mm', 'form', 'base_cable', 'Lifted from the code: base_cable wrote 6'),
        Param('base_cable_cylinder_height', 'Base cable: cylinder height', 20, 2, 100, 0.1, 'mm', 'form', 'base_cable', 'Lifted from the code: base_cable wrote 20'),
        Param('base_cable_pos_x_offset', 'Base cable: pos x offset', 34, -34, 102, 0.1, 'mm', 'form', 'base_cable', 'Lifted from the code: base_cable wrote 34'),
        Param('base_cable_pos_y_offset', 'Base cable: pos y offset', 34, -34, 102, 0.1, 'mm', 'form', 'base_cable', 'Lifted from the code: base_cable wrote 34'),
        Param('base_cable_pos_z_offset', 'Base cable: pos z offset', 1, -19, 21, 0.1, 'mm', 'form', 'base_cable', 'Lifted from the code: base_cable wrote 1'),
        Param('base_cable_cylinder_height_offset', 'Base cable: cylinder height offset', 2, -18, 22, 0.1, 'mm', 'form', 'base_cable', 'Lifted from the code: base_cable wrote 2'),
        Param('base_cable_rot_z_angle', 'Base cable: rot z angle', 22.5, -360, 360, 1, 'deg', 'form', 'base_cable', 'Lifted from the code: base_cable wrote 22.5'),
        Param('base_cable_pos_z_offset_2', 'Base cable: pos z offset 2', 14, -14, 42, 0.1, 'mm', 'form', 'base_cable', 'Lifted from the code: base_cable wrote 14'),
        Param('cover_holes_r_offset', 'Cover holes: r offset', 4, -16, 24, 1, 'mm', 'form', 'cover_holes', 'Lifted from the code: cover_holes wrote 4'),
        Param('cover_holes_range_count', 'Cover holes: range count', 4, 1, 12, 1, '', 'form', 'cover_holes', 'Lifted from the code: cover_holes wrote 4'),
        Param('cover_holes_rot_x_angle', 'Cover holes: rot x angle', 180, -360, 360, 1, 'deg', 'form', 'cover_holes', 'Lifted from the code: cover_holes wrote 180'),
        Param('pan_motor_rot_x_angle', 'Pan motor: rot x angle', 180, -360, 360, 1, 'deg', 'form', 'pan_motor', 'Lifted from the code: pan_motor wrote 180'),
        Param('yoke_cylinder_radius', 'Yoke: cylinder radius', 6, 0.6, 30, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 6'),
        Param('yoke_cylinder_height', 'Yoke: cylinder height', 0.6, 0.06, 10.6, 0.01, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 0.6'),
        Param('yoke_cylinder_radius_2', 'Yoke: cylinder radius 2', 4, 0.4, 20, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 4'),
        Param('yoke_rectanglerounded_radius', 'Yoke: rectanglerounded radius', 12, 1.2, 60, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 12'),
        Param('yoke_cylinder_height_offset', 'Yoke: cylinder height offset', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 0.2'),
        Param('arms_prof_offset', 'Arms: prof offset', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'arms', 'Lifted from the code: arms wrote 0.2'),
        Param('arms_prof_offset_2', 'Arms: prof offset 2', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'arms', 'Lifted from the code: arms wrote 0.2'),
        Param('arm_ribs_top_offset', 'Arm ribs: top offset', 4, -16, 24, 1, 'mm', 'form', 'arm_ribs', 'Lifted from the code: arm_ribs wrote 4'),
        Param('arm_ribs_value', 'Arm ribs: value', 1, -19, 21, 1, 'mm', 'form', 'arm_ribs', 'Lifted from the code: arm_ribs wrote 1'),
        Param('arm_ribs_value_2', 'Arm ribs: value 2', -1, -21, 19, 1, 'mm', 'form', 'arm_ribs', 'Lifted from the code: arm_ribs wrote -1'),
        Param('arm_ribs_yz_plate_arg2_offset', 'Arm ribs: yz plate arg2 offset', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'arm_ribs', 'Lifted from the code: arm_ribs wrote 0.2'),
        Param('arm_gussets_l', 'Arm gussets: l', 20, -20, 60, 1, 'mm', 'form', 'arm_gussets', 'Lifted from the code: arm_gussets wrote 20'),
        Param('arm_gussets_value', 'Arm gussets: value', 1, -19, 21, 1, 'mm', 'form', 'arm_gussets', 'Lifted from the code: arm_gussets wrote 1'),
        Param('arm_gussets_value_2', 'Arm gussets: value 2', -1, -21, 19, 1, 'mm', 'form', 'arm_gussets', 'Lifted from the code: arm_gussets wrote -1'),
        Param('arm_gussets_value_offset', 'Arm gussets: value offset', 5, -15, 25, 1, 'mm', 'form', 'arm_gussets', 'Lifted from the code: arm_gussets wrote 5'),
        Param('arm_gussets_value_offset_2', 'Arm gussets: value offset 2', 5, -15, 25, 1, 'mm', 'form', 'arm_gussets', 'Lifted from the code: arm_gussets wrote 5'),
        Param('arm_gussets_xa_offset', 'Arm gussets: xa offset', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'arm_gussets', 'Lifted from the code: arm_gussets wrote 0.2'),
        Param('arm_gussets_pts_offset', 'Arm gussets: pts offset', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'arm_gussets', 'Lifted from the code: arm_gussets wrote 0.2'),
        Param('arm_gussets_pts_offset_2', 'Arm gussets: pts offset 2', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'arm_gussets', 'Lifted from the code: arm_gussets wrote 0.2'),
        Param('arm_gussets_extrude_amount', 'Arm gussets: extrude amount', 2, 0.2, 12, 0.1, 'mm', 'form', 'arm_gussets', 'Lifted from the code: arm_gussets wrote 2'),
        Param('tilt_housing_safe_fillet_arg3', 'Tilt housing: safe fillet arg3', 4, -16, 24, 1, 'mm', 'form', 'tilt_housing', 'Lifted from the code: tilt_housing wrote 4'),
        Param('tilt_housing_box_length', 'Tilt housing: box length', 6, 0.6, 30, 0.1, 'mm', 'form', 'tilt_housing', 'Lifted from the code: tilt_housing wrote 6'),
        Param('tilt_housing_box_width', 'Tilt housing: box width', 42, 4.2, 210, 0.1, 'mm', 'form', 'tilt_housing', 'Lifted from the code: tilt_housing wrote 42'),
        Param('tilt_housing_box_height', 'Tilt housing: box height', 42, 4.2, 210, 0.1, 'mm', 'form', 'tilt_housing', 'Lifted from the code: tilt_housing wrote 42'),
        Param('arm_channels_top_offset', 'Arm channels: top offset', 6, -14, 26, 1, 'mm', 'form', 'arm_channels', 'Lifted from the code: arm_channels wrote 6'),
        Param('arm_channels_value_offset', 'Arm channels: value offset', 0.1, -19.9, 20.1, 0.01, 'mm', 'form', 'arm_channels', 'Lifted from the code: arm_channels wrote 0.1'),
        Param('arm_channels_value_offset_2', 'Arm channels: value offset 2', 3, -17, 23, 1, 'mm', 'form', 'arm_channels', 'Lifted from the code: arm_channels wrote 3'),
        Param('arm_channels_box_length', 'Arm channels: box length', 10, 1, 50, 0.1, 'mm', 'form', 'arm_channels', 'Lifted from the code: arm_channels wrote 10'),
        Param('arm_channels_box_length_2', 'Arm channels: box length 2', 3.1, 0.31, 15.5, 0.1, 'mm', 'form', 'arm_channels', 'Lifted from the code: arm_channels wrote 3.1'),
        Param('arm_channels_pos_x_offset', 'Arm channels: pos x offset', 12, -12, 36, 0.1, 'mm', 'form', 'arm_channels', 'Lifted from the code: arm_channels wrote 12'),
        Param('arm_channels_pos_z_offset', 'Arm channels: pos z offset', 1, -19, 21, 0.1, 'mm', 'form', 'arm_channels', 'Lifted from the code: arm_channels wrote 1'),
        Param('arm_channels_box_width_offset', 'Arm channels: box width offset', 2, -18, 22, 0.1, 'mm', 'form', 'arm_channels', 'Lifted from the code: arm_channels wrote 2'),
        Param('arm_channels_box_height_offset', 'Arm channels: box height offset', 2, -18, 22, 0.1, 'mm', 'form', 'arm_channels', 'Lifted from the code: arm_channels wrote 2'),
        Param('arm_channels_pos_z_offset_2', 'Arm channels: pos z offset 2', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'arm_channels', 'Lifted from the code: arm_channels wrote 0.5'),
        Param('arm_channels_box_height_offset_2', 'Arm channels: box height offset 2', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'arm_channels', 'Lifted from the code: arm_channels wrote 0.5'),
        Param('tilt_bearings_pos_z', 'Tilt bearings: pos z', -7, -27, 13, 0.1, 'mm', 'form', 'tilt_bearings', 'Lifted from the code: tilt_bearings wrote -7'),
        Param('tilt_bearings_rot_y_angle', 'Tilt bearings: rot y angle', -90, -360, 360, 1, 'deg', 'form', 'tilt_bearings', 'Lifted from the code: tilt_bearings wrote -90'),
        Param('tilt_bearings_pos_x_offset', 'Tilt bearings: pos x offset', 7, -13, 27, 0.1, 'mm', 'form', 'tilt_bearings', 'Lifted from the code: tilt_bearings wrote 7'),
        Param('tilt_bearings_pos_x_offset_2', 'Tilt bearings: pos x offset 2', 7, -13, 27, 0.1, 'mm', 'form', 'tilt_bearings', 'Lifted from the code: tilt_bearings wrote 7'),
        Param('cradle_slot_box_length', 'Cradle slot: box length', 6.5, 0.65, 32.5, 0.1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote 6.5'),
        Param('cradle_slot_box_width', 'Cradle slot: box width', 24, 2.4, 120, 0.1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote 24'),
        Param('cradle_slot_value', 'Cradle slot: value', -1, -21, 19, 1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote -1'),
        Param('cradle_slot_value_2', 'Cradle slot: value 2', 1, -19, 21, 1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote 1'),
        Param('cradle_slot_value_3', 'Cradle slot: value 3', -1, -21, 19, 1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote -1'),
        Param('cradle_slot_value_4', 'Cradle slot: value 4', 1, -19, 21, 1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote 1'),
        Param('cradle_slot_box_height_offset', 'Cradle slot: box height offset', 2, -18, 22, 0.1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote 2'),
        Param('cradle_slot_cylinder_radius', 'Cradle slot: cylinder radius', 3.25, 0.325, 16.25, 0.1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote 3.25'),
        Param('cradle_slot_pos_z_offset', 'Cradle slot: pos z offset', 1, -19, 21, 0.1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote 1'),
        Param('cradle_slot_box_length_2', 'Cradle slot: box length 2', 30, 3, 150, 0.1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote 30'),
        Param('cradle_slot_pos_y_offset', 'Cradle slot: pos y offset', 12, -12, 36, 0.1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote 12'),
        Param('cradle_slot_cylinder_height_offset', 'Cradle slot: cylinder height offset', 2, -18, 22, 0.1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote 2'),
        Param('cradle_slot_pos_x_offset', 'Cradle slot: pos x offset', 34, -34, 102, 0.1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote 34'),
        Param('cradle_slot_pos_z_offset_2', 'Cradle slot: pos z offset 2', 1, -19, 21, 0.1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote 1'),
        Param('cradle_slot_box_width_offset', 'Cradle slot: box width offset', 24, -24, 72, 0.1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote 24'),
        Param('cradle_slot_box_height_offset_2', 'Cradle slot: box height offset 2', 2, -18, 22, 0.1, 'mm', 'form', 'cradle_slot', 'Lifted from the code: cradle_slot wrote 2'),
        Param('tilt_coupling_rot_y_angle', 'Tilt coupling: rot y angle', -90, -360, 360, 1, 'deg', 'form', 'tilt_coupling', 'Lifted from the code: tilt_coupling wrote -90'),
        Param('arm_rounds_safe_fillet_arg3', 'Arm rounds: safe fillet arg3', 2.5, -17.5, 22.5, 0.1, 'mm', 'form', 'arm_rounds', 'Lifted from the code: arm_rounds wrote 2.5'),
        Param('cradle_rounds_safe_fillet_arg3', 'Cradle rounds: safe fillet arg3', 6, -14, 26, 1, 'mm', 'form', 'cradle_rounds', 'Lifted from the code: cradle_rounds wrote 6'),
        Param('edge_breaks_safe_chamfer_arg3', 'Edge breaks: safe chamfer arg3', 0.6, -19.4, 20.6, 0.01, 'mm', 'form', 'edge_breaks', 'Lifted from the code: edge_breaks wrote 0.6'),
    ]

    def setup(self, v):
        z = {}
        z["cover_top"] = v["cover_t"]
        z["deck_lo"] = v["cover_t"] + v["bay_h"]
        z["deck_hi"] = z["deck_lo"] + v["deck_t"]
        z["face"] = z["deck_lo"]                        # pan motor face, against the deck's underside
        z["shaft_tip"] = z["face"] + int(v["setup_value_offset"])                 # NEMA 17 model: 2 mm pilot + 24 mm shaft
        z["cpl_lo"] = z["shaft_tip"] - int(v["setup_value_offset_2"])
        z["cpl_hi"] = z["cpl_lo"] + int(v["setup_value_offset_3"])
        z["spindle_lo"] = z["shaft_tip"] + int(v["setup_value_offset_4"])
        z["collar_lo"] = z["cpl_hi"] + int(v["setup_value_offset_5"])
        z["b_lo"] = z["collar_lo"] + int(v["setup_value_offset_6"])                  # lower 608: bottom face (seat opens downwards)
        z["b_lo_hi"] = z["b_lo"] + int(v["setup_value_offset_7"])
        z["b_hi_lo"] = z["b_lo_hi"] + int(v["setup_value_offset_8"])                 # 5 mm shoulder between the outer rings
        z["col_top"] = z["b_hi_lo"] + int(v["setup_value_offset_9"])
        z["plate_lo"] = z["col_top"] + v["setup_value_offset_10"]
        z["plate_hi"] = z["plate_lo"] + v["plate_t"]
        z["axis"] = z["plate_hi"] + v["axis_h"]
        xi = v["span"] / 2                              # arm inner faces at +-xi
        x = {"in": xi, "out": xi + v["arm_t"], "cheek_out": xi - v["side_gap"],
             "cheek_in": xi - v["side_gap"] - v["cheek_t"]}
        x["cpl_lo"] = x["out"] + int(v["setup_value_offset_11"])
        x["cpl_hi"] = x["cpl_lo"] + int(v["setup_value_offset_12"])
        x["axle_tip"] = x["cpl_lo"] + int(v["setup_value_offset_13"])
        x["mshaft_tip"] = x["axle_tip"] + int(v["setup_value_offset_14"])
        x["mface"] = x["mshaft_tip"] + int(v["setup_value_offset_15"])
        x["flange_lo"] = x["mface"] - int(v["setup_value_offset_16"])
        return {"z": z, "x": x}

    def constraints(self, v):
        out = []
        r_swing = math.hypot(v["drop"], v["cradle_d"] / 2)
        if v["axis_h"] - r_swing < 8:
            out.append(RecipeError(f"The cradle's plate swings {r_swing:.1f} mm from the tilt axis and hits the yoke plate",
                                   "cradle", "Raise the tilt axis or shorten the cradle.", ["axis_h", "drop", "cradle_d"]))
        if v["span"] / 2 - v["side_gap"] - v["cheek_t"] < 30:
            out.append(RecipeError("The cradle is too narrow for its plate", "cradle", "Widen the yoke.", ["span"]))
        if v["boss_d"] < v["cav_d"] + 6:
            out.append(RecipeError("The spindle column wall is under 3 mm", "column", "Use a larger column.",
                                   ["boss_d", "cav_d"]))
        return out

    # ---- base -------------------------------------------------------------------------------------------------------
    @feature("Base housing", parts=1)
    def base(self, v, body):
        z = self.ctx["z"]
        r = v["base_d"] / 2
        shell = _tube(r, r - v["wall"], z["cover_top"], v["bay_h"])
        deck = Pos(0, 0, z["deck_lo"]) * Cylinder(r, v["deck_t"], align=UP)
        return _pack({"base": craft.safe_union(shell, deck)})

    @feature("Spindle column")
    def column(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        col = Pos(0, 0, z["deck_hi"] - v["column_pos_z_offset"]) * Cylinder(v["boss_d"] / 2, z["col_top"] - z["deck_hi"] + v["column_cylinder_height_offset"], align=UP)
        n["base"] = craft.safe_union(n["base"], col)
        return _pack(n)

    @feature("Column gussets")
    def gussets(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        r0, h, L = v["boss_d"] / 2 - int(v["gussets_value_offset"]), int(v["gussets_value"]), int(v["gussets_value_2"])
        g = n["base"]
        for k in range(int(v["gussets_range_count"])):
            web = Plane.XZ * craft.polygon_profile([(r0, z["deck_hi"] - 0.2), (r0 + L, z["deck_hi"] - 0.2),
                                                    (r0, z["deck_hi"] + h)])
            g = craft.safe_union(g, Rot(0, 0, v["gussets_rot_z_angle_offset"] * k) * extrude(web, v["gussets_extrude_amount"], both=True))
        n["base"] = g
        return _pack(n)

    @feature("Pan motor mount (NEMA 17)", role="interface", expects=[contract.bolt_circle(4, 3.4, 43.84)])
    def pan_mount(self, v, body):
        n = _named(body)
        cut = catalog.mating({"family": "nema", "size": "17"}, v["deck_t"])
        n["base"] = n["base"] - Pos(0, 0, self.ctx["z"]["face"]) * Rot(v["pan_mount_rot_x_angle"], 0, 0) * cut.shape
        return _pack(n)

    @feature("Coupling bore", role="interface")
    def column_bore(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        lo = z["face"] + v["column_bore_lo_offset"]
        n["base"] = n["base"] - Pos(0, 0, lo) * Cylinder(v["cav_d"] / 2, z["b_lo"] - lo, align=UP)
        return _pack(n)

    @feature("Spindle bearing seats (2 x 608)", role="interface")
    def column_seats(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        seat = parts.bearing_seat("608", fit=0.0, through=0, lip=False)
        n["base"] = n["base"] - Pos(0, 0, z["b_lo"]) * Rot(v["column_seats_rot_x_angle"], 0, 0) * seat.shape          # opens downwards
        n["base"] = n["base"] - Pos(0, 0, z["col_top"]) * seat.shape                           # opens at the top
        n["base"] = n["base"] - Pos(0, 0, z["b_lo_hi"] - v["column_seats_pos_z_offset"]) * Cylinder(v["column_seats_cylinder_radius"], v["column_seats_cylinder_height"], align=UP)        # shoulder bore
        return _pack(n)

    @feature("Cover screw bosses")
    def base_bosses(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        r = v["base_d"] / 2 - v["wall"]
        b = n["base"]
        for k in range(int(v["base_bosses_range_count"])):
            a = math.radians(45 + 90 * k)
            b = craft.safe_union(b, Pos((r - v["base_bosses_pos_x_offset"]) * math.cos(a), (r - v["base_bosses_pos_y_offset"]) * math.sin(a), z["cover_top"]) *
                                 Cylinder(v["base_bosses_cylinder_radius"], v["bay_h"] + v["base_bosses_cylinder_height_offset"], align=UP))
        n["base"] = b
        return _pack(n)

    @feature("Cover screw threads (M4)", role="interface")
    def base_taps(self, v, body):
        n = _named(body)
        r = v["base_d"] / 2 - v["wall"] - int(v["base_taps_r_offset"])
        tap = parts.tap_hole("M4", 10, "hard")
        for k in range(int(v["base_taps_range_count"])):
            a = math.radians(45 + 90 * k)
            n["base"] = n["base"] - Pos(r * math.cos(a), r * math.sin(a), self.ctx["z"]["cover_top"]) * Rot(v["base_taps_rot_x_angle"], 0, 0) * tap.shape
        return _pack(n)

    @feature("Cable passages", role="access")
    def base_cable(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        a = math.radians(22.5)                          # clear of the gussets, the motor corners and the bosses
        b = n["base"] - Pos(v["base_cable_pos_x_offset"] * math.cos(a), v["base_cable_pos_y_offset"] * math.sin(a), z["deck_lo"] - v["base_cable_pos_z_offset"]) * Cylinder(v["base_cable_cylinder_radius"], v["deck_t"] + v["base_cable_cylinder_height_offset"], align=UP)
        b = b - Rot(0, 0, v["base_cable_rot_z_angle"]) * Pos(v["base_d"] / 2, 0, z["cover_top"] + v["base_cable_pos_z_offset_2"]) * Rot(*YZ) * \
            Cylinder(v["base_cable_cylinder_radius_2"], v["base_cable_cylinder_height"], align=(Align.CENTER, Align.CENTER, Align.CENTER))
        n["base"] = b
        return _pack(n)

    @feature("Bottom cover", parts=1)
    def cover(self, v, body):
        n = _named(body)
        n["cover"] = Cylinder(v["base_d"] / 2, v["cover_t"], align=UP)
        return _pack(n)

    @feature("Cover screw counterbores", role="interface")
    def cover_holes(self, v, body):
        n = _named(body)
        r = v["base_d"] / 2 - v["wall"] - int(v["cover_holes_r_offset"])
        j = parts.bolted_joint("M4", v["cover_t"], into="tap", head="socket")
        for k in range(int(v["cover_holes_range_count"])):
            a = math.radians(45 + 90 * k)
            n["cover"] = n["cover"] - Pos(r * math.cos(a), r * math.sin(a), 0) * Rot(v["cover_holes_rot_x_angle"], 0, 0) * j.top.shape
        return _pack(n)

    @feature("Pan motor (NEMA 17)", parts=1)
    def pan_motor(self, v, body):
        n = _named(body)
        m = catalog.build({"family": "nema", "size": "17"}).shape
        n["pan_motor"] = Pos(0, 0, self.ctx["z"]["face"]) * Rot(v["pan_motor_rot_x_angle"], 0, 0) * m
        return _pack(n)

    @feature("Pan bearings (608-2Z)", parts=2)
    def pan_bearings(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        b = _bearing("608")
        n["pan_bearing_lo"] = _bottom_at(b, 0, 0, z["b_lo"])
        n["pan_bearing_hi"] = _bottom_at(b, 0, 0, z["b_hi_lo"])
        return _pack(n)

    # ---- yoke ---------------------------------------------------------------------------------------------------------
    @feature("Yoke plate and spindle", parts=1)
    def yoke(self, v, body):
        n = _named(body)
        z, x = self.ctx["z"], self.ctx["x"]
        w = 2 * x["out"]
        plate = Pos(0, 0, z["plate_lo"]) * extrude(RectangleRounded(w, v["plate_w"], v["yoke_rectanglerounded_radius"]), v["plate_t"])
        land = Pos(0, 0, z["col_top"]) * Cylinder(v["yoke_cylinder_radius"], v["yoke_cylinder_height"], align=UP)
        spindle = Pos(0, 0, z["spindle_lo"]) * Cylinder(v["yoke_cylinder_radius_2"], z["col_top"] - z["spindle_lo"] + v["yoke_cylinder_height_offset"], align=UP)
        n["yoke"] = craft.safe_union(plate, land, spindle)
        return _pack(n)

    @feature("Arms")
    def arms(self, v, body):
        n = _named(body)
        z, x = self.ctx["z"], self.ctx["x"]
        hw, tw = v["plate_w"] / 2, v["arm_top_w"] / 2
        prof = [(-hw, z["plate_hi"] - v["arms_prof_offset"]), (hw, z["plate_hi"] - v["arms_prof_offset_2"]), (tw, z["axis"]), (-tw, z["axis"])]
        y = n["yoke"]
        for x0 in (x["in"], -x["out"]):
            arm = _yz_plate(prof, x0, v["arm_t"])
            top = _xbar(tw, x0, x0 + v["arm_t"], z["axis"])
            y = craft.safe_union(y, arm, top)
        n["yoke"] = y
        return _pack(n)

    @feature("Arm ribs")
    def arm_ribs(self, v, body):
        n = _named(body)
        z, x = self.ctx["z"], self.ctx["x"]
        h = v["rib_h"]
        y = n["yoke"]
        top = z["axis"] - v["arm_top_w"] / 2 - int(v["arm_ribs_top_offset"])
        for x0, s in ((x["out"], int(v["arm_ribs_value"])), (-x["out"], int(v["arm_ribs_value_2"]))):
            rib = _yz_plate([(-3, z["plate_hi"] - 0.2), (3, z["plate_hi"] - 0.2), (3, top), (-3, top)],
                            x0 - v["arm_ribs_yz_plate_arg2_offset"] if s > 0 else x0 - h, h + 0.2)
            y = craft.safe_union(y, rib)
        n["yoke"] = y
        return _pack(n)

    @feature("Arm root gussets")
    def arm_gussets(self, v, body):
        n = _named(body)
        z, x = self.ctx["z"], self.ctx["x"]
        y = n["yoke"]
        L = int(v["arm_gussets_l"])
        for s in (int(v["arm_gussets_value"]), int(v["arm_gussets_value_2"])):
            for yy in (-v["plate_w"] / 2 + int(v["arm_gussets_value_offset"]), v["plate_w"] / 2 - int(v["arm_gussets_value_offset_2"])):
                xa = s * (x["in"] + v["arm_gussets_xa_offset"])
                pts = [(xa, z["plate_hi"] - v["arm_gussets_pts_offset"]), (xa - s * L, z["plate_hi"] - v["arm_gussets_pts_offset_2"]), (xa, z["plate_hi"] + L)]
                if s > 0:
                    pts = pts[::-1]
                web = Plane.XZ * craft.polygon_profile(pts)
                y = craft.safe_union(y, Pos(0, yy, 0) * extrude(web, v["arm_gussets_extrude_amount"], both=True))
        n["yoke"] = y
        return _pack(n)

    @feature("Tilt drive housing")
    def tilt_housing(self, v, body):
        n = _named(body)
        z, x = self.ctx["z"], self.ctx["x"]
        tube = _xbar(v["boss_d"] / 2, x["out"] - 0.2, x["flange_lo"] + 0.2, z["axis"])
        flange = Pos(x["flange_lo"], 0, z["axis"]) * Box(v["tilt_housing_box_length"], v["tilt_housing_box_width"], v["tilt_housing_box_height"], align=(Align.MIN, Align.CENTER, Align.CENTER))
        flange = craft.safe_fillet(flange, flange.edges().filter_by(Axis.X), int(v["tilt_housing_safe_fillet_arg3"]))
        n["yoke"] = craft.safe_union(n["yoke"], tube, flange)
        return _pack(n)

    @feature("Tilt motor mount (NEMA 17)", role="interface", expects=[contract.bolt_circle(4, 3.4, 43.84)])
    def tilt_mount(self, v, body):
        n = _named(body)
        z, x = self.ctx["z"], self.ctx["x"]
        cut = catalog.mating({"family": "nema", "size": "17"}, 6)
        n["yoke"] = n["yoke"] - Pos(x["mface"], 0, z["axis"]) * Rot(*YZ) * cut.shape
        return _pack(n)

    @feature("Tilt coupling bore", role="interface")
    def tilt_bore(self, v, body):
        n = _named(body)
        z, x = self.ctx["z"], self.ctx["x"]
        n["yoke"] = n["yoke"] - _xbar(v["cav_d"] / 2, x["out"], x["mface"] - 2.2, z["axis"])
        return _pack(n)

    @feature("Trunnion bearing seats (2 x 608)", role="interface",
             expects=[contract.cylinder(22, "bore", count=4)])       # with the column's two
    def arm_seats(self, v, body):
        n = _named(body)
        z, x = self.ctx["z"], self.ctx["x"]
        y = n["yoke"]
        y = y - _xbar(11, x["in"] - 0.5, x["in"] + 7, z["axis"])
        y = y - _xbar(8, x["in"] + 6.5, x["out"] + 0.5, z["axis"])
        y = y - _xbar(11, -x["in"] - 7, -x["in"] + 0.5, z["axis"])
        y = y - _xbar(8, -x["out"] - 0.5, -x["in"] - 6.5, z["axis"])
        n["yoke"] = y
        return _pack(n)

    @feature("Arm cable channels", role="access")
    def arm_channels(self, v, body):
        n = _named(body)
        z, x = self.ctx["z"], self.ctx["x"]
        y = n["yoke"]
        top = z["axis"] - v["arm_top_w"] / 2 - int(v["arm_channels_top_offset"])
        w = v["chan_w"]
        for x0 in (x["in"] - v["arm_channels_value_offset"], -x["in"] - int(v["arm_channels_value_offset_2"])):
            y = y - Pos(x0, 0, z["plate_hi"] - v["arm_channels_pos_z_offset_2"]) * Box(v["arm_channels_box_length_2"], w, top - z["plate_hi"] + v["arm_channels_box_height_offset_2"], align=(Align.MIN, Align.CENTER, Align.MIN))
        y = y - Pos(-x["in"] + v["arm_channels_pos_x_offset"], 0, z["plate_lo"] - v["arm_channels_pos_z_offset"]) * Box(v["arm_channels_box_length"], w + v["arm_channels_box_width_offset"], v["plate_t"] + v["arm_channels_box_height_offset"], align=(Align.CENTER, Align.CENTER, Align.MIN))
        n["yoke"] = y
        return _pack(n)

    @feature("Spindle collar (DIN 705 8)", parts=1)
    def collar(self, v, body):
        n = _named(body)
        c = catalog.build({"family": "shaft_collar", "size": "8"}).shape
        n["collar"] = _bottom_at(c, 0, 0, self.ctx["z"]["collar_lo"])
        return _pack(n)

    def _coupling(self):
        """A beam coupling envelope, Ø18 x 25, bores 5 and 8, with two cut rings standing in for the beam slots."""
        c = Cylinder(9, 25, align=UP)
        c = c - Pos(0, 0, -0.1) * Cylinder(2.5, 12.6, align=UP) - Pos(0, 0, 12.5) * Cylinder(4, 12.6, align=UP)
        for zz in (9.5, 13.5):
            c = c - Pos(0, 0, zz) * (Cylinder(9.5, 1.2, align=UP) - Cylinder(6.5, 1.2, align=UP))
        return craft.safe_chamfer(c, [e for e in c.edges() if e.geom_type.name == "CIRCLE" and abs(e.radius - 9) < 1e-3
                                      and (abs(e.center().Z) < 1e-3 or abs(e.center().Z - 25) < 1e-3)], 0.5)

    @feature("Pan coupling (beam, 5-8)", parts=1)
    def pan_coupling(self, v, body):
        n = _named(body)
        n["pan_coupling"] = Pos(0, 0, self.ctx["z"]["cpl_lo"]) * self._coupling()
        return _pack(n)

    # ---- tilt -----------------------------------------------------------------------------------------------------
    @feature("Tilt bearings (608-2Z)", parts=2)
    def tilt_bearings(self, v, body):
        n = _named(body)
        z, x = self.ctx["z"], self.ctx["x"]
        b = Pos(0, 0, v["tilt_bearings_pos_z"]) * _bearing("608")                    # z -7..0
        n["tilt_bearing_r"] = Pos(x["in"] + v["tilt_bearings_pos_x_offset"], 0, z["axis"]) * Rot(*YZ) * b
        n["tilt_bearing_l"] = Pos(-x["in"] - v["tilt_bearings_pos_x_offset_2"], 0, z["axis"]) * Rot(0, v["tilt_bearings_rot_y_angle"], 0) * b
        return _pack(n)

    @feature("Cradle", parts=1)
    def cradle(self, v, body):
        n = _named(body)
        z, x = self.ctx["z"], self.ctx["x"]
        za, d, t = z["axis"], v["drop"], v["cradle_t"]
        plate = Pos(0, 0, za - d) * Box(2 * x["cheek_out"], v["cradle_d"], t, align=UP)
        c = plate
        for x0 in (x["cheek_in"], -x["cheek_out"]):
            cheek = _yz_plate([(-18, za - d + 0.2), (18, za - d + 0.2), (18, za), (-18, za)], x0, v["cheek_t"])
            c = craft.safe_union(c, cheek, _xbar(18, x0, x0 + v["cheek_t"], za))
        n["cradle"] = c
        return _pack(n)

    @feature("Trunnions", role="interface")
    def trunnions(self, v, body):
        n = _named(body)
        z, x = self.ctx["z"], self.ctx["x"]
        za = z["axis"]
        c = craft.safe_union(n["cradle"], _xbar(5.5, x["cheek_out"] - 0.2, x["in"], za),
                             _xbar(4, x["in"] - 0.1, x["axle_tip"], za),
                             _xbar(5.5, -x["in"], -x["cheek_out"] + 0.2, za),
                             _xbar(4, -x["in"] - 7, -x["in"] + 0.1, za))
        n["cradle"] = c
        return _pack(n)

    @feature("Camera slot and pockets", role="interface")
    def cradle_slot(self, v, body):
        n = _named(body)
        z, x = self.ctx["z"], self.ctx["x"]
        za, d, t = z["axis"], v["drop"], v["cradle_t"]
        c = n["cradle"]
        slot = Box(v["cradle_slot_box_length"], v["cradle_slot_box_width"], t + v["cradle_slot_box_height_offset"], align=UP)
        for s in (int(v["cradle_slot_value"]), int(v["cradle_slot_value_2"])):
            slot = slot + Pos(0, s * v["cradle_slot_pos_y_offset"], 0) * Cylinder(v["cradle_slot_cylinder_radius"], t + v["cradle_slot_cylinder_height_offset"], align=UP)
        c = c - Pos(0, 0, za - d - v["cradle_slot_pos_z_offset"]) * slot                                            # 1/4-20 camera screw
        for s in (int(v["cradle_slot_value_3"]), int(v["cradle_slot_value_4"])):
            c = c - Pos(s * v["cradle_slot_pos_x_offset"], 0, za - d - v["cradle_slot_pos_z_offset_2"]) * Box(v["cradle_slot_box_length_2"], v["cradle_d"] - v["cradle_slot_box_width_offset"], t + v["cradle_slot_box_height_offset_2"], align=UP)   # lightening windows
        n["cradle"] = c
        return _pack(n)

    @feature("Tilt coupling (beam, 5-8)", parts=1)
    def tilt_coupling(self, v, body):
        n = _named(body)
        z, x = self.ctx["z"], self.ctx["x"]
        # the coupling's 8 mm end takes the trunnion, its 5 mm end the motor shaft
        n["tilt_coupling"] = Pos(x["cpl_hi"], 0, z["axis"]) * Rot(0, v["tilt_coupling_rot_y_angle"], 0) * self._coupling()
        return _pack(n)

    @feature("Tilt motor (NEMA 17)", parts=1)
    def tilt_motor(self, v, body):
        n = _named(body)
        z, x = self.ctx["z"], self.ctx["x"]
        m = catalog.build({"family": "nema", "size": "17"}).shape
        n["tilt_motor"] = Pos(x["mface"], 0, z["axis"]) * Rot(*YZ) * m
        return _pack(n)

    # ---- finish ----------------------------------------------------------------------------------------------------
    @feature("Base edge breaks", role="finish")
    def edges(self, v, body):
        n = _named(body)
        e = v["edge"]
        b = n["base"]
        r = v["base_d"] / 2
        n["base"] = craft.safe_chamfer(b, [x for x in b.edges() if x.geom_type.name == "CIRCLE" and abs(x.radius - r) < 1e-3], 2 * e)
        c = n["cover"]
        n["cover"] = craft.safe_chamfer(c, [x for x in c.edges() if x.geom_type.name == "CIRCLE" and abs(x.radius - r) < 1e-3
                                            and x.center().Z < 0.1], e)
        return _pack(n)

    @feature("Arm edge rounds", role="finish")
    def arm_rounds(self, v, body):
        n = _named(body)
        y = n["yoke"]
        z = self.ctx["z"]
        es = [x for x in y.edges() if x.geom_type.name == "LINE" and x.length > 40 and abs(x.tangent_at(0.5).Z) > 0.9
              and x.center().Z > z["plate_hi"]]
        n["yoke"] = craft.safe_fillet(y, es, v["arm_rounds_safe_fillet_arg3"])
        return _pack(n)

    @feature("Cradle corner rounds", role="finish")
    def cradle_rounds(self, v, body):
        n = _named(body)
        c = n["cradle"]
        z = self.ctx["z"]
        zp = z["axis"] - v["drop"]
        es = [x for x in c.edges().filter_by(Axis.Z) if x.center().Z < zp + v["cradle_t"] and x.center().Z > zp
              and abs(abs(x.center().Y) - v["cradle_d"] / 2) < 1e-3]
        n["cradle"] = craft.safe_fillet(c, es, int(v["cradle_rounds_safe_fillet_arg3"]))
        return _pack(n)

    @feature("Machined edge breaks", role="finish")
    def edge_breaks(self, v, body):
        n = _named(body)
        for name in ("yoke", "cradle"):
            s = n[name]
            es = [x for x in s.edges() if x.geom_type.name == "LINE" and x.length > 8]
            n[name] = craft.safe_chamfer(s, es, v["edge_breaks_safe_chamfer_arg3"])
        return _pack(n)

    def derived(self, v):
        r_swing = math.hypot(v["drop"], v["cradle_d"] / 2)
        z = self.setup(v)["z"]
        return [{"key": "swing_r", "label": "Cradle swing radius", "value": r_swing, "unit": "mm", "feature": "cradle",
                 "formula": "hypot(drop, depth / 2)", "interface": False},
                {"key": "swing_clear", "label": "Cradle swing clearance to the yoke plate", "value": v["axis_h"] - r_swing,
                 "unit": "mm", "feature": "cradle", "formula": "axis height - swing radius", "interface": True},
                {"key": "axis_z", "label": "Tilt axis height above the bench", "value": z["axis"], "unit": "mm",
                 "feature": "arms", "formula": "stack of the base, column and yoke", "interface": True},
                {"key": "nema_pcd", "label": "NEMA 17 hole circle", "value": 31 * math.sqrt(2), "unit": "mm",
                 "feature": "pan_mount", "formula": "31 mm square x sqrt 2", "interface": True}]

    def appearance(self, v):
        return [{"features": ["base", "column", "gussets", "pan_mount", "column_bore", "column_seats", "base_bosses",
                              "base_taps", "base_cable", "edges"], "finish": "matte", "color": "#2d3136"},
                {"features": ["cover", "cover_holes"], "finish": "matte", "color": "#55595e"},
                {"features": ["yoke", "arms", "arm_ribs", "arm_gussets", "tilt_housing", "tilt_mount", "tilt_bore",
                              "arm_seats", "arm_channels"], "finish": "matte", "color": "#c4542c"},
                {"features": ["cradle", "trunnions", "cradle_slot"], "finish": "matte", "color": "#2d3136"},
                {"features": ["pan_motor", "tilt_motor"], "finish": "matte", "color": "#1d1f22"},
                {"features": ["pan_bearings", "tilt_bearings", "collar", "pan_coupling", "tilt_coupling"],
                 "finish": "metal", "color": "#c9ccd0"}]

    def assembly(self, v):
        c = self.setup(v)
        z, x = c["z"], c["x"]
        za = z["axis"]
        r = v["base_d"] / 2
        P = [Part("base", "Base housing", (r - 2, 0, z["cover_top"] + 20), material="AL-6061", explode=(0, 0, 0),
                  note="Start from the base housing."),
             Part("pan_motor", "Pan motor (NEMA 17)", (0, 0, z["face"] - 20), attach="base", explode=(0, 0, -95),
                  note="Screw the pan motor under the deck (4 x M3)."),
             Part("cover", "Bottom cover", (0, 0, 2), material="AL-6061", explode=(0, 0, -150),
                  note="Close the base with the bottom cover (4 x M4)."),
             Part("pan_bearing_lo", "Lower spindle bearing 608-2Z", (0, 9.9, z["b_lo"] + 3.5), attach="base",
                  explode=(0, 0, -26), note="Press the lower 608 in from below."),
             Part("pan_bearing_hi", "Upper spindle bearing 608-2Z", (0, 9.9, z["b_hi_lo"] + 3.5), attach="base",
                  explode=(0, 0, 40), note="Press the upper 608 in from the top."),
             Part("yoke", "Yoke", (0, 0, z["plate_lo"] + 5), material="AL-6061", explode=(0, 0, 70),
                  note="Drop the yoke's spindle through both bearings."),
             Part("collar", "Spindle collar DIN 705 8", (0, 7, z["collar_lo"] + 4), attach="yoke", explode=(0, 0, -50),
                  note="Clamp the collar under the lower bearing."),
             Part("pan_coupling", "Pan coupling", (0, 7.5, z["cpl_lo"] + 4), attach="yoke", explode=(0, 0, -80),
                  note="Clamp the coupling on the motor shaft and the spindle."),
             Part("tilt_bearing_l", "Left trunnion bearing 608-2Z", (-x["in"] - 3.5, 9.9, za), attach="yoke",
                  explode=(-30, 0, 0), note="Press a 608 into each arm."),
             Part("tilt_bearing_r", "Right trunnion bearing 608-2Z", (x["in"] + 3.5, 9.9, za), attach="yoke",
                  explode=(30, 0, 0), note="Press a 608 into each arm."),
             Part("tilt_motor", "Tilt motor (NEMA 17)", (x["mface"] + 20, 0, za), attach="yoke", explode=(90, 0, 0),
                  note="Screw the tilt motor to the flange (4 x M3)."),
             Part("cradle", "Cradle", (0, 0, za - v["drop"] + 3), material="AL-6061", explode=(0, 0, 55),
                  note="Spring the arms apart a little and drop the cradle's trunnions into the bearings."),
             Part("tilt_coupling", "Tilt coupling", (x["cpl_lo"] + 4, 7.5, za), attach="cradle", explode=(60, 0, 0),
                  note="Clamp the tilt coupling on the trunnion and the motor shaft.")]
        joints = [hinge("yoke", (0, 0, 1), (0, 0, 0), (-180, 180), 25, id="pan", label="Pan"),
                  hinge("cradle", (1, 0, 0), (0, 0, za), (v["tilt_lo"], v["tilt_hi"]), 19, parent="yoke", id="tilt",
                        label="Tilt")]
        mates = [Mate("pan_bearing_lo", "yoke", "contact", label="Spindle in the lower 608"),
                 Mate("pan_bearing_hi", "yoke", "contact", label="Spindle in the upper 608, yoke on its inner ring"),
                 Mate("pan_bearing_lo", "collar", "contact", label="Collar under the lower 608"),
                 Mate("pan_coupling", "pan_motor", "contact", label="Coupling on the pan motor shaft"),
                 Mate("pan_motor", "base", "contact", label="Pan motor pilot in the deck"),
                 Mate("tilt_bearing_l", "cradle", "contact", label="Left trunnion in its 608"),
                 Mate("tilt_bearing_r", "cradle", "contact", label="Right trunnion in its 608"),
                 Mate("tilt_coupling", "tilt_motor", "contact", label="Coupling on the tilt motor shaft")]
        motor = parts.bolted_joint("M3", v["deck_t"], into="tap", head="socket")
        cover = parts.bolted_joint("M4", v["cover_t"], into="tap", head="socket")
        hw = (motor.hardware(4, after="pan_motor", note="Pan motor screws (into the motor's M3 threads).")
              + motor.hardware(4, after="tilt_motor", note="Tilt motor screws.")
              + cover.hardware(4, after="cover", note="Bottom cover screws."))
        return Assembly(parts=P, joints=joints, mates=mates, hardware=hw, budget_s=300,
                        clearance_warn=0.02)      # machined parts: 0.02 mm, not the FDM 0.1 mm
