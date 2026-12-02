"""Over-ear wireless headphones. Sculpted ear cups lofted through soft superellipse sections, an inlaid cap on each
with a shadow gap, pillow cushions whose face and mouth are rounded in their own sections, a baffle on a ledge with a
40 mm-class driver behind it, a power button and a USB-C port in the right cup. Each cup tilts in a yoke lofted along
an arc; the yoke rides a slider in a hinge block, and the hinge block folds at the end of a lofted headband with a soft
pad underneath.

Modelled in place, Z up, the cups on +-X; the right side is built and the left is its mirror image. Form Studio
showcase design."""
import math

from build123d import Align, Box, Compound, Cylinder, Plane, Pos, Vector, extrude, mirror

from form import contract, craft
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Assembly, Mate, Param, Part, RecipeError, hinge, slide

UP = (Align.CENTER, Align.CENTER, Align.MIN)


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


def _both(n, name, right):
    """Store a right-hand part and its mirror image on the left."""
    n[f"{name}_r"] = right
    n[f"{name}_l"] = mirror(right, Plane.YZ)


def _loft_along(points_tangents, a, b, sec_n, x_dir):
    """A band lofted through superellipse sections placed along a path with a fixed x direction (no twist)."""
    secs = []
    for (p, t, sa, sb) in points_tangents:
        pl = Plane(origin=p, x_dir=x_dir, z_dir=t)
        secs.append(craft.superellipse_face(sa * a, sb * b, sec_n, plane=pl, count=64))
    return craft.loft_sections(secs)


class Design(FeatureDesign):
    title = "Over-ear headphones"
    summary = ("Wireless over-ear headphones: sculpted cups with inlaid caps, pillow cushions, a driver on a baffle in "
               "each cup, tilting yokes on sliders, fold hinges and a lofted headband with a pad.")
    solids = 19
    refine = False
    params = [
        Param("cup_h", "Cup height", 92, 80, 110, 1, "mm", "brief", "cup"),
        Param("cup_w", "Cup width", 76, 64, 90, 1, "mm", "brief", "cup"),
        Param("cup_d", "Cup depth", 28, 20, 40, 0.5, "mm", "form", "cup"),
        Param("cup_n", "Cup plan roundness (superellipse n)", 2.6, 2.0, 4.0, 0.05, "", "form", "cup"),
        Param("wall", "Cup wall", 2.2, 1.6, 3.5, 0.1, "mm", "form", "cup"),
        Param("gap", "Cushion faces apart", 140, 120, 170, 1, "mm", "brief", "cushion",
              "Inside width between the cushion faces at rest."),
        Param("cushion_t", "Cushion thickness", 22, 14, 30, 0.5, "mm", "form", "cushion"),
        Param("ear_h", "Ear opening height", 62, 50, 70, 1, "mm", "brief", "cushion"),
        Param("ear_w", "Ear opening width", 46, 38, 56, 1, "mm", "brief", "cushion"),
        Param("cap_gap", "Cap shadow gap", 0.8, 0.4, 1.5, 0.05, "mm", "form", "cap"),
        Param("band_rx", "Headband half-span", 105, 95, 125, 1, "mm", "brief", "headband"),
        Param("band_rz", "Headband rise above the hinge", 80, 60, 100, 1, "mm", "brief", "headband"),
        Param("band_w", "Headband width", 30, 22, 40, 0.5, "mm", "form", "headband"),
        Param("band_t", "Headband thickness", 8, 5, 12, 0.5, "mm", "form", "headband"),
        Param("hinge_z", "Fold hinge height", 104, 90, 120, 0.5, "mm", "form", "hinge"),
        Param("yoke_rise", "Yoke rise over the cup centre", 52, 48, 60, 0.5, "mm", "form", "yoke"),
        Param("slide_max", "Slider travel", 10, 4, 12, 1, "mm", "brief", "slider",
              "Keeps at least 3.8 mm of the slider in the hinge block."),
        Param("fold_max", "Fold angle", 80, 45, 95, 1, "deg", "brief", "hinge"),
        Param("tilt", "Cup tilt each way", 8, 3, 15, 0.5, "deg", "brief", "cup"),
        Param('setup_xm_offset', 'Setup: xm offset', 13, -13, 39, 0.1, 'mm', 'form', '', 'Lifted from the code: setup wrote 13.0'),
        Param('ledge_pos_z', 'Ledge: pos z', 2.8, -17.2, 22.8, 0.1, 'mm', 'form', 'ledge', 'Lifted from the code: ledge wrote 2.8'),
        Param('ledge_extrude_amount', 'Ledge: extrude amount', 1.2, 0.12, 11.2, 0.1, 'mm', 'form', 'ledge', 'Lifted from the code: ledge wrote 1.2'),
        Param('ledge_extrude_amount_2', 'Ledge: extrude amount 2', 1.2, 0.12, 11.2, 0.1, 'mm', 'form', 'ledge', 'Lifted from the code: ledge wrote 1.2'),
        Param('pivot_holes_cylinder_radius', 'Pivot holes: cylinder radius', 1.55, 0.155, 11.55, 0.1, 'mm', 'form', 'pivot_holes', 'Lifted from the code: pivot_holes wrote 1.55'),
        Param('pivot_holes_cylinder_height_offset', 'Pivot holes: cylinder height offset', 20, -20, 60, 0.1, 'mm', 'form', 'pivot_holes', 'Lifted from the code: pivot_holes wrote 20'),
        Param('cap_value_offset', 'Cap: value offset', 0.685, -19.32, 20.68, 0.01, 'mm', 'form', 'cap', 'Lifted from the code: cap wrote 0.685'),
        Param('cap_value_offset_2', 'Cap: value offset 2', 0.685, -19.32, 20.68, 0.01, 'mm', 'form', 'cap', 'Lifted from the code: cap wrote 0.685'),
        Param('baffle_range_count', 'Baffle: range count', 3, 1, 9, 1, '', 'form', 'baffle', 'Lifted from the code: baffle wrote 3'),
        Param('baffle_pos_z', 'Baffle: pos z', 0.8, -19.2, 20.8, 0.01, 'mm', 'form', 'baffle', 'Lifted from the code: baffle wrote 0.8'),
        Param('baffle_extrude_amount', 'Baffle: extrude amount', 2, 0.2, 12, 0.1, 'mm', 'form', 'baffle', 'Lifted from the code: baffle wrote 2.0'),
        Param('baffle_cylinder_radius', 'Baffle: cylinder radius', 18, 1.8, 90, 0.1, 'mm', 'form', 'baffle', 'Lifted from the code: baffle wrote 18.0'),
        Param('baffle_cylinder_height', 'Baffle: cylinder height', 10, 1, 50, 0.1, 'mm', 'form', 'baffle', 'Lifted from the code: baffle wrote 10'),
        Param('baffle_cylinder_radius_2', 'Baffle: cylinder radius 2', 1.2, 0.12, 11.2, 0.1, 'mm', 'form', 'baffle', 'Lifted from the code: baffle wrote 1.2'),
        Param('baffle_cylinder_height_2', 'Baffle: cylinder height 2', 10, 1, 50, 0.1, 'mm', 'form', 'baffle', 'Lifted from the code: baffle wrote 10'),
        Param('baffle_pos_x_offset', 'Baffle: pos x offset', 28, -28, 84, 0.1, 'mm', 'form', 'baffle', 'Lifted from the code: baffle wrote 28'),
        Param('baffle_pos_y_offset', 'Baffle: pos y offset', 20, -20, 60, 0.1, 'mm', 'form', 'baffle', 'Lifted from the code: baffle wrote 20'),
        Param('driver_pos_z', 'Driver: pos z', -1, -21, 19, 0.1, 'mm', 'form', 'driver', 'Lifted from the code: driver wrote -1.0'),
        Param('driver_cylinder_radius', 'Driver: cylinder radius', 20, 2, 100, 0.1, 'mm', 'form', 'driver', 'Lifted from the code: driver wrote 20.0'),
        Param('driver_cylinder_height', 'Driver: cylinder height', 1.8, 0.18, 11.8, 0.1, 'mm', 'form', 'driver', 'Lifted from the code: driver wrote 1.8'),
        Param('driver_pos_z_2', 'Driver: pos z 2', -1, -21, 19, 0.1, 'mm', 'form', 'driver', 'Lifted from the code: driver wrote -1.0'),
        Param('driver_pos_z_3', 'Driver: pos z 3', 0.7, -19.3, 20.7, 0.01, 'mm', 'form', 'driver', 'Lifted from the code: driver wrote 0.7'),
        Param('driver_cylinder_radius_2', 'Driver: cylinder radius 2', 17.4, 1.74, 87, 0.1, 'mm', 'form', 'driver', 'Lifted from the code: driver wrote 17.4'),
        Param('driver_cylinder_height_2', 'Driver: cylinder height 2', 6.4, 0.64, 32, 0.1, 'mm', 'form', 'driver', 'Lifted from the code: driver wrote 6.4'),
        Param('driver_pos_z_4', 'Driver: pos z 4', 7, -13, 27, 0.1, 'mm', 'form', 'driver', 'Lifted from the code: driver wrote 7.0'),
        Param('driver_cylinder_radius_3', 'Driver: cylinder radius 3', 11, 1.1, 55, 0.1, 'mm', 'form', 'driver', 'Lifted from the code: driver wrote 11.0'),
        Param('driver_cylinder_height_3', 'Driver: cylinder height 3', 8, 0.8, 40, 0.1, 'mm', 'form', 'driver', 'Lifted from the code: driver wrote 8.0'),
        Param('controls_xm_offset', 'Controls: xm offset', 12, -12, 36, 0.1, 'mm', 'form', 'controls', 'Lifted from the code: controls wrote 12.0'),
        Param('controls_extrude_amount', 'Controls: extrude amount', 14, 1.4, 70, 0.1, 'mm', 'form', 'controls', 'Lifted from the code: controls wrote 14'),
        Param('controls_extrude_amount_2', 'Controls: extrude amount 2', 12, 1.2, 60, 0.1, 'mm', 'form', 'controls', 'Lifted from the code: controls wrote 12'),
        Param('controls_pos_z', 'Controls: pos z', -50, -150, 50, 1, 'mm', 'form', 'controls', 'Lifted from the code: controls wrote -50'),
        Param('controls_cylinder_radius', 'Controls: cylinder radius', 0.75, 0.075, 10.75, 0.01, 'mm', 'form', 'controls', 'Lifted from the code: controls wrote 0.75'),
        Param('controls_cylinder_height', 'Controls: cylinder height', 12, 1.2, 60, 0.1, 'mm', 'form', 'controls', 'Lifted from the code: controls wrote 12'),
        Param('controls_pos_x_offset', 'Controls: pos x offset', 8, -12, 28, 0.1, 'mm', 'form', 'controls', 'Lifted from the code: controls wrote 8'),
        Param('controls_plane_origin', 'Controls: plane origin', 30, -30, 90, 1, 'mm', 'form', 'controls', 'Lifted from the code: controls wrote 30'),
        Param('controls_plane_origin_2', 'Controls: plane origin 2', -14, -42, 14, 1, 'mm', 'form', 'controls', 'Lifted from the code: controls wrote -14'),
        Param('controls_plane_x_dir', 'Controls: plane x dir', 1, -19, 21, 1, 'mm', 'form', 'controls', 'Lifted from the code: controls wrote 1'),
        Param('controls_plane_z_dir', 'Controls: plane z dir', 1, -19, 21, 1, 'mm', 'form', 'controls', 'Lifted from the code: controls wrote 1'),
        Param('controls_plane_origin_3', 'Controls: plane origin 3', -50, -150, 50, 1, 'mm', 'form', 'controls', 'Lifted from the code: controls wrote -50'),
        Param('controls_plane_x_dir_2', 'Controls: plane x dir 2', 1, -19, 21, 1, 'mm', 'form', 'controls', 'Lifted from the code: controls wrote 1'),
        Param('controls_plane_z_dir_2', 'Controls: plane z dir 2', 1, -19, 21, 1, 'mm', 'form', 'controls', 'Lifted from the code: controls wrote 1'),
        Param('button_xm_offset', 'Button: xm offset', 12, -12, 36, 0.1, 'mm', 'form', 'button', 'Lifted from the code: button wrote 12.0'),
        Param('button_extrude_amount', 'Button: extrude amount', 4.4, 0.44, 22, 0.1, 'mm', 'form', 'button', 'Lifted from the code: button wrote 4.4'),
        Param('button_plane_origin', 'Button: plane origin', 33.2, -33.2, 99.6, 0.1, 'mm', 'form', 'button', 'Lifted from the code: button wrote 33.2'),
        Param('button_plane_origin_2', 'Button: plane origin 2', -14, -42, 14, 1, 'mm', 'form', 'button', 'Lifted from the code: button wrote -14'),
        Param('button_plane_x_dir', 'Button: plane x dir', 1, -19, 21, 1, 'mm', 'form', 'button', 'Lifted from the code: button wrote 1'),
        Param('button_plane_z_dir', 'Button: plane z dir', 1, -19, 21, 1, 'mm', 'form', 'button', 'Lifted from the code: button wrote 1'),
        Param('yoke_e_offset', 'Yoke: e offset', 2, -18, 22, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 2.0'),
        Param('yoke_range_count', 'Yoke: range count', 17, 1, 51, 1, '', 'form', 'yoke', 'Lifted from the code: yoke wrote 17'),
        Param('yoke_value_offset', 'Yoke: value offset', 5, -15, 25, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 5.0'),
        Param('yoke_extrude_amount', 'Yoke: extrude amount', 8, 0.8, 40, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 8.0'),
        Param('yoke_cylinder_radius', 'Yoke: cylinder radius', 5.5, 0.55, 27.5, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 5.5'),
        Param('yoke_cylinder_height', 'Yoke: cylinder height', 5, 0.5, 25, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 5.0'),
        Param('yoke_bosses', 'Yoke: bosses', 1, -19, 21, 1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 1'),
        Param('yoke_bosses_2', 'Yoke: bosses 2', -1, -21, 19, 1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote -1'),
        Param('yoke_cylinder_radius_2', 'Yoke: cylinder radius 2', 1.5, 0.15, 11.5, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 1.5'),
        Param('yoke_cylinder_height_2', 'Yoke: cylinder height 2', 8, 0.8, 40, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 8.0'),
        Param('yoke_pins', 'Yoke: pins', 1, -19, 21, 1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 1'),
        Param('yoke_pins_2', 'Yoke: pins 2', -1, -21, 19, 1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote -1'),
        Param('yoke_pos_z_offset', 'Yoke: pos z offset', 1, -19, 21, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 1.0'),
        Param('yoke_box_length', 'Yoke: box length', 8.4, 0.84, 42, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 8.4'),
        Param('yoke_box_width', 'Yoke: box width', 3.4, 0.34, 17, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 3.4'),
        Param('yoke_box_height', 'Yoke: box height', 10, 1, 50, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 10'),
        Param('yoke_pos_z_offset_2', 'Yoke: pos z offset 2', 2, -18, 22, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 2.0'),
        Param('yoke_pos_y_offset', 'Yoke: pos y offset', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 0.5'),
        Param('yoke_pos_y_offset_2', 'Yoke: pos y offset 2', 4.5, -15.5, 24.5, 0.1, 'mm', 'form', 'yoke', 'Lifted from the code: yoke wrote 4.5'),
        Param('slider_box_length', 'Slider: box length', 8, 0.8, 40, 0.1, 'mm', 'form', 'slider', 'Lifted from the code: slider wrote 8.0'),
        Param('slider_box_width', 'Slider: box width', 3, 0.3, 15, 0.1, 'mm', 'form', 'slider', 'Lifted from the code: slider wrote 3.0'),
        Param('slider_safe_fillet_arg3', 'Slider: safe fillet arg3', 1, -19, 21, 0.1, 'mm', 'form', 'slider', 'Lifted from the code: slider wrote 1.0'),
        Param('slider_pos_z_offset', 'Slider: pos z offset', 2, -18, 22, 0.1, 'mm', 'form', 'slider', 'Lifted from the code: slider wrote 2.0'),
        Param('slider_box_height_offset', 'Slider: box height offset', 8.2, -11.8, 28.2, 0.1, 'mm', 'form', 'slider', 'Lifted from the code: slider wrote 8.2'),
        Param('slider_box_height_offset_2', 'Slider: box height offset 2', 2, -18, 22, 0.1, 'mm', 'form', 'slider', 'Lifted from the code: slider wrote 2.0'),
        Param('hinge_safe_fillet_arg3', 'Hinge: safe fillet arg3', 2, -18, 22, 0.1, 'mm', 'form', 'hinge', 'Lifted from the code: hinge wrote 2.0'),
        Param('hinge_extrude_amount', 'Hinge: extrude amount', 15.8, 1.58, 79, 0.1, 'mm', 'form', 'hinge', 'Lifted from the code: hinge wrote 15.8'),
        Param('hinge_extrude_amount_2', 'Hinge: extrude amount 2', 6.6, 0.66, 33, 0.1, 'mm', 'form', 'hinge', 'Lifted from the code: hinge wrote 6.6'),
        Param('hinge_cylinder_radius', 'Hinge: cylinder radius', 6, 0.6, 30, 0.1, 'mm', 'form', 'hinge', 'Lifted from the code: hinge wrote 6.0'),
        Param('hinge_cylinder_height', 'Hinge: cylinder height', 17.6, 1.76, 88, 0.1, 'mm', 'form', 'hinge', 'Lifted from the code: hinge wrote 17.6'),
        Param('hinge_pos_z_offset', 'Hinge: pos z offset', 22, -22, 66, 0.1, 'mm', 'form', 'hinge', 'Lifted from the code: hinge wrote 22'),
        Param('hinge_pos_z_offset_2', 'Hinge: pos z offset 2', 6.6, -13.4, 26.6, 0.1, 'mm', 'form', 'hinge', 'Lifted from the code: hinge wrote 6.6'),
        Param('hinge_box_length', 'Hinge: box length', 8.4, 0.84, 42, 0.1, 'mm', 'form', 'hinge', 'Lifted from the code: hinge wrote 8.4'),
        Param('hinge_box_width', 'Hinge: box width', 3.4, 0.34, 17, 0.1, 'mm', 'form', 'hinge', 'Lifted from the code: hinge wrote 3.4'),
        Param('hinge_box_height', 'Hinge: box height', 15, 1.5, 75, 0.1, 'mm', 'form', 'hinge', 'Lifted from the code: hinge wrote 15.0'),
        Param('hinge_pos_z_offset_3', 'Hinge: pos z offset 3', 23, -23, 69, 0.1, 'mm', 'form', 'hinge', 'Lifted from the code: hinge wrote 23'),
        Param('headband_value', 'Headband: value', 1, -19, 21, 1, 'mm', 'form', 'headband', 'Lifted from the code: headband wrote 1'),
        Param('headband_value_2', 'Headband: value 2', -1, -21, 19, 1, 'mm', 'form', 'headband', 'Lifted from the code: headband wrote -1'),
        Param('headband_pts', 'Headband: pts', 1, -19, 21, 0.1, 'mm', 'form', 'headband', 'Lifted from the code: headband wrote 1.0'),
        Param('headband_pts_2', 'Headband: pts 2', 1, -19, 21, 0.1, 'mm', 'form', 'headband', 'Lifted from the code: headband wrote 1.0'),
        Param('headband_value_3', 'Headband: value 3', 1, -19, 21, 1, 'mm', 'form', 'headband', 'Lifted from the code: headband wrote 1'),
        Param('headband_value_4', 'Headband: value 4', -1, -21, 19, 1, 'mm', 'form', 'headband', 'Lifted from the code: headband wrote -1'),
        Param('headband_w_offset', 'Headband: w offset', 9.2, -10.8, 29.2, 0.1, 'mm', 'form', 'headband', 'Lifted from the code: headband wrote 9.2'),
        Param('headband_safe_fillet_arg3', 'Headband: safe fillet arg3', 3, -17, 23, 0.1, 'mm', 'form', 'headband', 'Lifted from the code: headband wrote 3.0'),
        Param('headband_box_length', 'Headband: box length', 12, 1.2, 60, 0.1, 'mm', 'form', 'headband', 'Lifted from the code: headband wrote 12'),
        Param('headband_box_height', 'Headband: box height', 7, 0.7, 35, 0.1, 'mm', 'form', 'headband', 'Lifted from the code: headband wrote 7.0'),
        Param('headband_yc_offset', 'Headband: yc offset', 9, -11, 29, 0.1, 'mm', 'form', 'headband', 'Lifted from the code: headband wrote 9.0'),
        Param('headband_yc_offset_2', 'Headband: yc offset 2', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'headband', 'Lifted from the code: headband wrote 0.2'),
        Param('headband_cylinder_radius', 'Headband: cylinder radius', 6, 0.6, 30, 0.1, 'mm', 'form', 'headband', 'Lifted from the code: headband wrote 6.0'),
        Param('headband_yc_offset_3', 'Headband: yc offset 3', 9.2, -10.8, 29.2, 0.1, 'mm', 'form', 'headband', 'Lifted from the code: headband wrote 9.2'),
        Param('band_pad_inset_offset', 'Band pad: inset offset', 0.6, -19.4, 20.6, 0.01, 'mm', 'form', 'band_pad', 'Lifted from the code: band_pad wrote 0.6'),
        Param('band_pad_inset_offset_2', 'Band pad: inset offset 2', 5, -15, 25, 0.1, 'mm', 'form', 'band_pad', 'Lifted from the code: band_pad wrote 5.0'),
        Param('band_pad_pts', 'Band pad: pts', 0.55, -19.45, 20.55, 0.01, 'mm', 'form', 'band_pad', 'Lifted from the code: band_pad wrote 0.55'),
        Param('band_pad_pts_2', 'Band pad: pts 2', 0.3, -19.7, 20.3, 0.01, 'mm', 'form', 'band_pad', 'Lifted from the code: band_pad wrote 0.3'),
        Param('band_pad_pts_3', 'Band pad: pts 3', 0.88, -19.12, 20.88, 0.01, 'mm', 'form', 'band_pad', 'Lifted from the code: band_pad wrote 0.88'),
        Param('band_pad_pts_4', 'Band pad: pts 4', 0.75, -19.25, 20.75, 0.01, 'mm', 'form', 'band_pad', 'Lifted from the code: band_pad wrote 0.75'),
        Param('band_pad_pts_5', 'Band pad: pts 5', 1, -19, 21, 0.1, 'mm', 'form', 'band_pad', 'Lifted from the code: band_pad wrote 1.0'),
        Param('band_pad_pts_6', 'Band pad: pts 6', 1, -19, 21, 0.1, 'mm', 'form', 'band_pad', 'Lifted from the code: band_pad wrote 1.0'),
        Param('band_pad_pts_7', 'Band pad: pts 7', 0.88, -19.12, 20.88, 0.01, 'mm', 'form', 'band_pad', 'Lifted from the code: band_pad wrote 0.88'),
        Param('band_pad_pts_8', 'Band pad: pts 8', 0.75, -19.25, 20.75, 0.01, 'mm', 'form', 'band_pad', 'Lifted from the code: band_pad wrote 0.75'),
        Param('band_pad_pts_9', 'Band pad: pts 9', 0.55, -19.45, 20.55, 0.01, 'mm', 'form', 'band_pad', 'Lifted from the code: band_pad wrote 0.55'),
        Param('band_pad_pts_10', 'Band pad: pts 10', 0.3, -19.7, 20.3, 0.01, 'mm', 'form', 'band_pad', 'Lifted from the code: band_pad wrote 0.3'),
        Param('edge_rounds_value', 'Edge rounds: value', 0.8, -19.2, 20.8, 0.01, 'mm', 'form', 'edge_rounds', 'Lifted from the code: edge_rounds wrote 0.8'),
        Param('edge_rounds_value_2', 'Edge rounds: value 2', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'edge_rounds', 'Lifted from the code: edge_rounds wrote 0.5'),
        Param('edge_rounds_value_3', 'Edge rounds: value 3', 0.6, -19.4, 20.6, 0.01, 'mm', 'form', 'edge_rounds', 'Lifted from the code: edge_rounds wrote 0.6'),
        Param('edge_rounds_value_4', 'Edge rounds: value 4', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'edge_rounds', 'Lifted from the code: edge_rounds wrote 0.5'),
        Param('edge_rounds_value_5', 'Edge rounds: value 5', 0.8, -19.2, 20.8, 0.01, 'mm', 'form', 'edge_rounds', 'Lifted from the code: edge_rounds wrote 0.8'),
        Param('edge_rounds_value_6', 'Edge rounds: value 6', 0.6, -19.4, 20.6, 0.01, 'mm', 'form', 'edge_rounds', 'Lifted from the code: edge_rounds wrote 0.6'),
    ]

    def setup(self, v):
        x0 = v["gap"] / 2 + v["cushion_t"]                  # the cup's open face
        xm = x0 + v["setup_xm_offset"]                                      # the yoke's plane, through the cup's pivots
        return {"x0": x0, "xm": xm, "a": v["cup_h"] / 2, "b": v["cup_w"] / 2,
                "loc": Plane(origin=(x0, 0, 0), x_dir=(0, 0, 1), z_dir=(1, 0, 0)).location}

    def constraints(self, v):
        out = []
        c = self.setup(v)
        if abs(c["xm"] - v["band_rx"]) > 1e-6:
            out.append(RecipeError("The yoke and the headband end do not line up", "headband",
                                   "Set the headband half-span to the cushion gap / 2 + cushion + 13 mm.",
                                   ["band_rx", "gap", "cushion_t"]))
        if v["ear_w"] / 2 + 2 > c["b"] - 6:
            out.append(RecipeError("The ear opening leaves too little cushion", "cushion", "Narrow the opening.",
                                   ["ear_w", "cup_w"]))
        return out

    # ---- the cup, in its own frame (z out of the head, x up, y across) ------------------------------------------
    def _cup_sections(self, v):
        a, b, d, n = v["cup_h"] / 2, v["cup_w"] / 2, v["cup_d"], v["cup_n"]
        prof = [(0.0, 1.0), (0.21, 1.0), (0.5, 0.978), (0.71, 0.913), (0.875, 0.815), (0.964, 0.728), (1.0, 0.685)]
        return [{"z": d * f, "a": a * k, "b": b * k, "n": n - 0.2 * f, "seam": 180} for f, k in prof]

    @feature("Ear cup shell", parts=2)
    def cup(self, v, body):
        secs, w = self._cup_sections(v), v["wall"]
        outer = craft.section_body(secs, count=96)
        top = secs[-1]["z"] - w                             # the inside: every section inset by the wall, open below
        ins = [dict(sc, a=sc["a"] - w, b=sc["b"] - w) for sc in secs if sc["z"] < top - 0.6]
        ins[0] = dict(ins[0], z=-1.0)
        prev = max((sc for sc in secs if sc["z"] <= top), key=lambda sc: sc["z"])
        nxt = min((sc for sc in secs if sc["z"] > top), key=lambda sc: sc["z"])
        f = (top - prev["z"]) / (nxt["z"] - prev["z"])
        ins.append(dict(prev, z=top, a=prev["a"] + f * (nxt["a"] - prev["a"]) - w,
                        b=prev["b"] + f * (nxt["b"] - prev["b"]) - w))
        shell = outer - craft.section_body(ins, count=96)
        n = {}
        _both(n, "cup", self.ctx["loc"] * shell)
        return _pack(n)

    @feature("Baffle ledge", role="interface")
    def ledge(self, v, body):
        n = _named(body)
        a, b, w = v["cup_h"] / 2, v["cup_w"] / 2, v["wall"]
        ring = Pos(0, 0, v["ledge_pos_z"]) * (extrude(craft.superellipse_face(a - w + 0.2, b - w + 0.2, v["cup_n"], count=96), v["ledge_extrude_amount"])
                                 - extrude(craft.superellipse_face(a - w - 3.0, b - w - 3.0, v["cup_n"], count=96), v["ledge_extrude_amount_2"]))
        _both(n, "cup", craft.safe_union(n["cup_r"], self.ctx["loc"] * ring))
        return _pack(n)

    @feature("Yoke pivot holes", role="interface")
    def pivot_holes(self, v, body):
        n = _named(body)
        xm = self.ctx["xm"]
        hole = Pos(xm, 0, 0) * Plane.XZ.location * Cylinder(v["pivot_holes_cylinder_radius"], 2 * self.ctx["b"] + v["pivot_holes_cylinder_height_offset"])
        _both(n, "cup", n["cup_r"] - hole)
        return _pack(n)

    @feature("Cap", parts=2)
    def cap(self, v, body):
        n = _named(body)
        a, b, d, g = v["cup_h"] / 2 * v["cap_value_offset"], v["cup_w"] / 2 * v["cap_value_offset_2"], v["cup_d"], v["cap_gap"]
        secs = [{"z": d, "a": a - g, "b": b - g, "n": 2.4, "seam": 180},
                {"z": d + 2.0, "a": a - g - 0.5, "b": b - g - 0.5, "n": 2.4, "seam": 180},
                {"z": d + 3.2, "a": a - g - 1.9, "b": b - g - 1.9, "n": 2.35, "seam": 180},
                {"z": d + 3.8, "a": a - g - 4.5, "b": b - g - 4.5, "n": 2.3, "seam": 180}]
        _both(n, "cap", self.ctx["loc"] * craft.section_body(secs, count=96))
        return _pack(n)

    @feature("Baffle", parts=2)
    def baffle(self, v, body):
        n = _named(body)
        a, b, w = v["cup_h"] / 2, v["cup_w"] / 2, v["wall"]
        plate = Pos(0, 0, v["baffle_pos_z"]) * extrude(craft.superellipse_face(a - w - 0.3, b - w - 0.3, v["cup_n"], count=96), v["baffle_extrude_amount"])
        plate = plate - Pos(0, 0, 0) * Cylinder(v["baffle_cylinder_radius"], v["baffle_cylinder_height"])
        for k in range(int(v["baffle_range_count"])):
            ang = math.radians(90 + 120 * k)
            plate = plate - Pos(v["baffle_pos_x_offset"] * math.cos(ang), v["baffle_pos_y_offset"] * math.sin(ang), 0) * Cylinder(v["baffle_cylinder_radius_2"], v["baffle_cylinder_height_2"])
        _both(n, "baffle", self.ctx["loc"] * plate)
        return _pack(n)

    @feature("Driver", parts=2)
    def driver(self, v, body):
        n = _named(body)
        ring = Pos(0, 0, v["driver_pos_z"]) * Cylinder(v["driver_cylinder_radius"], v["driver_cylinder_height"], align=UP)
        dome = Pos(0, 0, v["driver_pos_z_2"]) * craft.revolve_profile([(16, 0), (12, -1.2), (6, -1.9), (0, -2.1)], spline=True)
        basket = Pos(0, 0, v["driver_pos_z_3"]) * Cylinder(v["driver_cylinder_radius_2"], v["driver_cylinder_height_2"], align=UP)
        magnet = Pos(0, 0, v["driver_pos_z_4"]) * Cylinder(v["driver_cylinder_radius_3"], v["driver_cylinder_height_3"], align=UP)
        _both(n, "driver", self.ctx["loc"] * craft.safe_union(ring, dome, basket, magnet))
        return _pack(n)

    @feature("Cushion", parts=2)
    def cushion(self, v, body):
        n = _named(body)
        a, b, t, cn = v["cup_h"] / 2, v["cup_w"] / 2, v["cushion_t"], v["cup_n"]
        outer = craft.section_body([{"z": -t, "a": a - 5.0, "b": b - 5.0, "n": cn, "seam": 180},
                                    {"z": -t + 0.6, "a": a - 2.4, "b": b - 2.4, "n": cn, "seam": 180},
                                    {"z": -t + 2.0, "a": a - 0.8, "b": b - 0.8, "n": cn, "seam": 180},
                                    {"z": -t * 0.55, "a": a + 0.6, "b": b + 0.6, "n": cn, "seam": 180},
                                    {"z": -0.0001 - 2.0, "a": a, "b": b, "n": cn, "seam": 180},
                                    {"z": 0.0, "a": a, "b": b, "n": cn, "seam": 180}], count=96)
        ea, eb = v["ear_h"] / 2, v["ear_w"] / 2
        mouth = craft.section_body([{"z": -t - 1.0, "a": ea + 3.4, "b": eb + 3.4, "n": cn, "seam": 180},
                                    {"z": -t, "a": ea + 2.4, "b": eb + 2.4, "n": cn, "seam": 180},
                                    {"z": -t + 0.8, "a": ea + 1.0, "b": eb + 1.0, "n": cn, "seam": 180},
                                    {"z": -t + 2.2, "a": ea, "b": eb, "n": cn, "seam": 180},
                                    {"z": 1.0, "a": ea, "b": eb, "n": cn, "seam": 180}], count=96)
        _both(n, "cushion", self.ctx["loc"] * (outer - mouth))
        return _pack(n)

    @feature("Power button and port", role="access")
    def controls(self, v, body):
        n = _named(body)
        xm = self.ctx["x0"] + v["controls_xm_offset"]
        pill = craft.superellipse_face(4.0, 1.6, 2.4, count=48)
        btn = extrude(Plane(origin=(xm, int(v["controls_plane_origin"]), int(v["controls_plane_origin_2"])), x_dir=(int(v["controls_plane_x_dir"]), 0, 0), z_dir=(0, int(v["controls_plane_z_dir"]), 0)) * pill, v["controls_extrude_amount"])
        port = extrude(Plane(origin=(xm, 0, int(v["controls_plane_origin_3"])), x_dir=(int(v["controls_plane_x_dir_2"]), 0, 0), z_dir=(0, 0, int(v["controls_plane_z_dir_2"]))) * craft.superellipse_face(
            4.6, 1.75, 3.0, count=48), v["controls_extrude_amount_2"])
        led = Pos(xm + v["controls_pos_x_offset"], 0, v["controls_pos_z"]) * Cylinder(v["controls_cylinder_radius"], v["controls_cylinder_height"], align=UP)
        n["cup_r"] = n["cup_r"] - btn - port - led
        return _pack(n)

    @feature("Power button", parts=1)
    def button(self, v, body):
        n = _named(body)
        xm = self.ctx["x0"] + v["button_xm_offset"]
        pill = craft.superellipse_face(3.8, 1.4, 2.4, count=48)
        b = extrude(Plane(origin=(xm, v["button_plane_origin"], int(v["button_plane_origin_2"])), x_dir=(int(v["button_plane_x_dir"]), 0, 0), z_dir=(0, int(v["button_plane_z_dir"]), 0)) * pill, v["button_extrude_amount"])
        n["button"] = b
        return _pack(n)

    # ---- yoke, slider, hinge block, headband ----------------------------------------------------------------------
    @feature("Yoke", parts=2)
    def yoke(self, v, body):
        n = _named(body)
        xm, b = self.ctx["xm"], self.ctx["b"] + v["yoke_value_offset"]
        h = v["yoke_rise"]
        e = v["yoke_e_offset"] / v["cup_n"]                                # the arc follows the cup's own superellipse

        def at(t):
            c, s_ = math.cos(t), math.sin(t)
            return Vector(xm, b * math.copysign(abs(c) ** e, c), h * math.copysign(abs(s_) ** e, s_))
        pts = []
        for k in range(int(v["yoke_range_count"])):
            t = math.radians(180.0 * k / 16)
            tan = (at(t + 1e-3) - at(t - 1e-3)).normalized()
            pts.append((at(t), tan, 1.0, 1.0))
        arc = _loft_along(pts, 4.0, 3.0, 4.0, (1, 0, 0))
        bosses = [Pos(xm, s * (b + v["yoke_pos_y_offset"]), 0) * Plane.XZ.location * Cylinder(v["yoke_cylinder_radius"], v["yoke_cylinder_height"]) for s in (int(v["yoke_bosses"]), int(v["yoke_bosses_2"]))]
        pins = [Pos(xm, s * (b - v["yoke_pos_y_offset_2"]), 0) * Plane.XZ.location * Cylinder(v["yoke_cylinder_radius_2"], v["yoke_cylinder_height_2"]) for s in (int(v["yoke_pins"]), int(v["yoke_pins_2"]))]
        collar = Pos(xm, 0, h - v["yoke_pos_z_offset"]) * extrude(craft.superellipse_face(6.0, 4.2, 3.0, count=64), v["yoke_extrude_amount"])
        y = craft.safe_union(arc, *bosses, *pins, collar)
        y = y - Pos(xm, 0, h + v["yoke_pos_z_offset_2"]) * Box(v["yoke_box_length"], v["yoke_box_width"], v["yoke_box_height"], align=UP)          # the slider's socket
        _both(n, "yoke", y)
        return _pack(n)

    @feature("Slider", parts=2)
    def slider(self, v, body):
        n = _named(body)
        xm, h = self.ctx["xm"], v["yoke_rise"]
        bar = Pos(xm, 0, h + v["slider_pos_z_offset"]) * Box(v["slider_box_length"], v["slider_box_width"], v["hinge_z"] - v["slider_box_height_offset"] - (h + v["slider_box_height_offset_2"]), align=UP)
        _both(n, "slider", craft.safe_fillet(bar, bar.edges().filter_by(lambda e: e.length > 20), v["slider_safe_fillet_arg3"]))
        return _pack(n)

    @feature("Hinge block", parts=2)
    def hinge(self, v, body):
        n = _named(body)
        xm, hz = self.ctx["xm"], v["hinge_z"]
        blk = Pos(xm, 0, hz - v["hinge_pos_z_offset"]) * extrude(craft.superellipse_face(6.0, 13.0, 4.0, count=96), v["hinge_extrude_amount"])
        blk = craft.safe_fillet(blk, blk.edges().filter_by(lambda e: e.center().Z < hz - 21.9), v["hinge_safe_fillet_arg3"])
        neck = Pos(xm, 0, hz - v["hinge_pos_z_offset_2"]) * extrude(craft.superellipse_face(6.0, 8.8, 4.0, count=96), v["hinge_extrude_amount_2"])
        barrel = Pos(xm, 0, hz) * Plane.XZ.location * Cylinder(v["hinge_cylinder_radius"], v["hinge_cylinder_height"])
        blk = craft.safe_union(blk, neck, barrel)
        blk = blk - Pos(xm, 0, hz - v["hinge_pos_z_offset_3"]) * Box(v["hinge_box_length"], v["hinge_box_width"], v["hinge_box_height"], align=UP)    # slider slot
        _both(n, "hinge", blk)
        return _pack(n)

    def _band_points(self, v, inset, t0, t1, k=24):
        rx, rz, hz = v["band_rx"] - inset, v["band_rz"] - inset, v["hinge_z"]
        out = []
        for i in range(k + 1):
            t = math.radians(t0 + (t1 - t0) * i / k)
            p = Vector(rx * math.cos(t), 0, hz + rz * math.sin(t))
            tan = Vector(-rx * math.sin(t), 0, rz * math.cos(t)).normalized()
            out.append((p, tan))
        return out

    @feature("Headband", parts=1)
    def headband(self, v, body):
        n = _named(body)
        t0 = math.degrees(math.asin((6.3 + 0.3) / v["band_rz"]))
        pts = [(p, t, v["headband_pts"], v["headband_pts_2"]) for p, t in self._band_points(v, 0.0, t0, 180 - t0)]
        band = _loft_along(pts, v["band_w"] / 2, v["band_t"] / 2, 3.5, (0, 1, 0))
        xm, hz = self.ctx["xm"], v["hinge_z"]
        cheeks = []
        for s in (int(v["headband_value"]), int(v["headband_value_2"])):
            for sy in (int(v["headband_value_3"]), int(v["headband_value_4"])):
                yc = sy * (v["headband_yc_offset"] + v["headband_yc_offset_2"] + (v["band_w"] / 2 - v["headband_yc_offset_3"]) / 2)
                w = v["band_w"] / 2 - v["headband_w_offset"]
                cheek = Pos(s * xm, yc, hz) * Box(v["headband_box_length"], w, v["headband_box_height"], align=UP)
                cheek = craft.safe_fillet(cheek, cheek.edges().filter_by(
                    lambda e, z0=hz: abs(e.tangent_at(0.5).Y) > 0.99 and e.center().Z > z0 + 3.5), v["headband_safe_fillet_arg3"])
                cheeks.append(cheek)
                cheeks.append(Pos(s * xm, yc, hz) * Plane.XZ.location * Cylinder(v["headband_cylinder_radius"], w))
        n["headband"] = craft.safe_union(band, *cheeks)
        return _pack(n)

    @feature("Headband pad", parts=1)
    def band_pad(self, v, body):
        n = _named(body)
        inset = v["band_t"] / 2 + v["band_pad_inset_offset_2"] + v["band_pad_inset_offset"]
        pts = []
        main = self._band_points(v, inset, 28, 152, k=16)
        ends0 = self._band_points(v, inset, 24, 26, k=1)
        ends1 = self._band_points(v, inset, 154, 156, k=1)
        pts += [(ends0[0][0], ends0[0][1], v["band_pad_pts"], v["band_pad_pts_2"]), (ends0[1][0], ends0[1][1], v["band_pad_pts_3"], v["band_pad_pts_4"])]
        pts += [(p, t, v["band_pad_pts_5"], v["band_pad_pts_6"]) for p, t in main]
        pts += [(ends1[0][0], ends1[0][1], v["band_pad_pts_7"], v["band_pad_pts_8"]), (ends1[1][0], ends1[1][1], v["band_pad_pts_9"], v["band_pad_pts_10"])]
        n["band_pad"] = _loft_along(pts, v["band_w"] / 2 - 2.0, 5.0, 2.8, (0, 1, 0))
        return _pack(n)

    @feature("Edge rounds", role="finish")
    def edge_rounds(self, v, body):
        n = _named(body)

        def slot(e):                                         # the slider's slot and socket keep their sharp corners
            c = e.center()
            return abs(abs(c.X) - self.ctx["xm"]) < 4.5 and abs(c.Y) < 2.0
        for name, r, pick in (("baffle", v["edge_rounds_value"], lambda e: True), ("driver", v["edge_rounds_value_2"], lambda e: True),
                              ("cup", v["edge_rounds_value_3"], lambda e: abs(abs(e.center().X) - self.ctx["x0"]) < 0.01),
                              ("cap", v["edge_rounds_value_4"], lambda e: abs(abs(e.center().X) - self.ctx["x0"] - v["cup_d"]) < 0.01),
                              ("hinge", v["edge_rounds_value_5"], lambda e: not slot(e)),
                              ("yoke", v["edge_rounds_value_6"], lambda e: e.geom_type.name != "BSPLINE" and not slot(e))):
            for side in ("r", "l"):                       # each side on its own: only the right cup has the controls
                s = n[f"{name}_{side}"]
                n[f"{name}_{side}"] = craft.safe_fillet(s, [e for e in s.edges() if pick(e)], r)
        return _pack(n)

    # ---- what it computes -----------------------------------------------------------------------------------
    def derived(self, v):
        c = self.setup(v)
        return [{"key": "span", "label": "Width over the cups", "value": 2 * (c["x0"] + v["cup_d"] + 3.8), "unit": "mm",
                 "feature": "cap", "formula": "2 (gap / 2 + cushion + cup depth + cap)", "interface": False},
                {"key": "ear_area", "label": "Ear opening area", "unit": "mm2", "feature": "cushion",
                 "value": 4 * (v["ear_h"] / 2) * (v["ear_w"] / 2) * math.gamma(1 + 1 / v["cup_n"]) ** 2
                 / math.gamma(1 + 2 / v["cup_n"]), "formula": "superellipse area 4ab G(1+1/n)^2 / G(1+2/n)",
                 "interface": True}]

    def appearance(self, v):
        return [{"features": ["cup", "ledge", "pivot_holes", "controls", "headband", "edge_rounds"], "finish": "matte",
                 "color": "#d9d3c7"},
                {"features": ["cap", "button"], "finish": "metal", "color": "#b9a27a"},
                {"features": ["cushion", "band_pad"], "finish": "rubber", "color": "#2f2d2b"},
                {"features": ["yoke", "slider"], "finish": "metal", "color": "#a9acb0"},
                {"features": ["hinge"], "finish": "matte", "color": "#3a3836"},
                {"features": ["baffle", "driver"], "finish": "matte", "color": "#1c1c1d"}]

    def assembly(self, v):
        c = self.setup(v)
        x0, xm, a, b = c["x0"], c["xm"], c["a"], c["b"]
        hz, h = v["hinge_z"], v["yoke_rise"]
        P = [Part("headband", "Headband", (0, 0, hz + v["band_rz"]), note="Start from the headband."),
             Part("band_pad", "Headband pad", (0, 0, hz + v["band_rz"] - v["band_t"] / 2 - 5.6), attach="headband",
                  explode=(0, 0, -30), note="Clip the pad under the headband.")]
        joints, mates = [], []
        for s, side in ((1, "r"), (-1, "l")):
            sx = float(s)
            P += [Part(f"hinge_{side}", f"Hinge block, {side.upper()}", (sx * xm, 8, hz - 15), explode=(sx * 30, 0, 0),
                       note="Pin the hinge blocks to the headband."),
                  Part(f"slider_{side}", f"Slider, {side.upper()}", (sx * xm, 0, h + 20), explode=(0, 0, -25),
                       note="Slide the sliders into the hinge blocks."),
                  Part(f"yoke_{side}", f"Yoke, {side.upper()}", (sx * (xm + 5), 0, h + 3), attach=f"slider_{side}",
                       explode=(0, 0, -25), note="Fit the yoke on the slider."),
                  Part(f"cup_{side}", f"Ear cup, {side.upper()}", (sx * (x0 + v["cup_d"] / 2), 0, 0.978 * a - 1.1), material="PC",
                       explode=(sx * 40, 0, 0), note="Snap the cup into the yoke's pivots."),
                  Part(f"cap_{side}", f"Cap, {side.upper()}", (sx * (x0 + v["cup_d"] + 1.5), 0, 0), attach=f"cup_{side}",
                       explode=(sx * 35, 0, 0), material="AL-6061", note="Bond the cap into the cup."),
                  Part(f"baffle_{side}", f"Baffle, {side.upper()}", (sx * (x0 + 1.8), 0, a - 8), attach=f"cup_{side}",
                       explode=(-sx * 40, 0, 0), note="Seat the baffle on its ledge."),
                  Part(f"driver_{side}", f"Driver, {side.upper()}", (sx * (x0 + 11), 0, 0), attach=f"cup_{side}",
                       explode=(-sx * 70, 0, 0), note="Mount the driver on the baffle."),
                  Part(f"cushion_{side}", f"Cushion, {side.upper()}", (sx * (x0 - 10), 0, a - 3), attach=f"cup_{side}",
                       explode=(-sx * 105, 0, 0), note="Clip the cushion on.")]
            ax = (0.0, sx, 0.0)
            joints += [hinge(f"hinge_{side}", ax, (sx * xm, 0, hz), (0, v["fold_max"]), 13, id=f"fold_{side}",
                             label=f"Fold, {side.upper()}"),
                       slide(f"slider_{side}", (0, 0, -1), (0, v["slide_max"]), 11, parent=f"hinge_{side}",
                             id=f"slide_{side}", label=f"Size slider, {side.upper()}"),
                       hinge(f"cup_{side}", (0, 1, 0), (sx * xm, 0, 0), (-v["tilt"], v["tilt"]), 9,
                             parent=f"yoke_{side}", id=f"tilt_{side}", label=f"Cup tilt, {side.upper()}")]
            mates += [Mate(f"yoke_{side}", f"slider_{side}", "contact", label="Slider in the yoke's socket"),
                      Mate(f"cap_{side}", f"cup_{side}", "contact", label="Cap on the cup"),
                      Mate(f"baffle_{side}", f"cup_{side}", "contact", label="Baffle on its ledge"),
                      Mate(f"driver_{side}", f"baffle_{side}", "contact", label="Driver on the baffle"),
                      Mate(f"cushion_{side}", f"cup_{side}", "contact", label="Cushion on the cup's rim")]
        P.append(Part("button", "Power button", (x0 + 12, 35.0, -14), explode=(0, 20, 0),
                      note="Fit the button into the right cup."))
        joints.append(slide("button", (0, -1, 0), (0, 0.6), 5, parent="cup_r", id="press", label="Button press"))
        return Assembly(parts=P, joints=joints, mates=mates, budget_s=600, clearance_warn=0.04)
