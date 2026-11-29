"""Articulated desk lamp. A weighted base turned from a tense spline profile, with a steel weight and a soft pad under
it; a turret that swivels on a spigot; a lower and an upper arm lofted through tapering soft sections, joined at
forked pivots (two lobes blended into one stadium-shaped fork); a torsion spring and a knurled tension knob at the
shoulder and the elbow, a knurled knob at the head; a sculpted head lofted through superellipse sections with vent
slots, an LED board on posts and a recessed diffuser. Cable channels run along the arms and out under the base.

Modelled in place, Z up, the head reaching toward +X; every pivot axis is along Y. Form Studio showcase design."""
import math

from build123d import Align, Box, Circle, Compound, Cylinder, Plane, Pos, Spline, Vector, extrude

from form import contract, craft
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Assembly, Mate, Param, Part, RecipeError, hinge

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


def _ycyl(c, r, y0, y1):
    """A cylinder on the Y axis through c = (x, z), from y0 to y1."""
    return Pos(c[0], y0, c[1]) * Plane.XZ.location * Pos(0, 0, -(y1 - y0)) * Cylinder(r, y1 - y0, align=UP)


def _dir(deg):
    return (math.cos(math.radians(deg)), math.sin(math.radians(deg)))


def _bar(p0, p1, a0, a1, b0, b1, n=3.2, k=1):
    """A straight arm lofted through superellipse sections from p0 to p1 ((x, z) points): a along Y, b in the arm's
    plane, both tapering."""
    d = Vector(p1[0] - p0[0], 0, p1[1] - p0[1])
    t = d.normalized()
    secs = []
    for i in range(k + 1):
        u = i / k
        o = Vector(p0[0], 0, p0[1]) + d * u
        pl = Plane(origin=o, x_dir=(0, 1, 0), z_dir=t)
        secs.append(craft.superellipse_face(a0 + (a1 - a0) * u, b0 + (b1 - b0) * u, n, plane=pl, count=64))
    return craft.loft_sections(secs)


def _coil(c, y0, y1, r, wire, turns):
    pts = []
    k = int(turns * 24)
    for i in range(k + 1):
        t = 2 * math.pi * turns * i / k
        pts.append((c[0] + r * math.cos(t), y0 + (y1 - y0) * i / k, c[1] + r * math.sin(t)))
    path = Spline(*pts)
    return craft.safe_sweep(craft.plane_on_path(path, 0.0) * Circle(wire / 2), path, frenet=True)


class Design(FeatureDesign):
    title = "Articulated desk lamp"
    summary = ("Desk lamp with a weighted turned base, a swivelling turret, two tapering lofted arms on forked pivots "
               "with torsion springs and knurled knobs, and a sculpted head with an LED board and a recessed diffuser.")
    solids = 14
    refine = False
    params = [
        Param("base_r", "Base radius", 85, 70, 110, 1, "mm", "brief", "base"),
        Param("base_h", "Base height", 32, 24, 45, 0.5, "mm", "form", "base"),
        Param("shoulder_z", "Shoulder pivot height", 70, 60, 90, 0.5, "mm", "form", "turret"),
        Param("lower_l", "Lower arm length", 240, 180, 320, 1, "mm", "brief", "lower_arm"),
        Param("lower_deg", "Lower arm angle at rest", 100, 70, 115, 0.5, "deg", "brief", "lower_arm"),
        Param("upper_l", "Upper arm length", 280, 200, 360, 1, "mm", "brief", "upper_arm"),
        Param("upper_deg", "Upper arm angle at rest", -10, -40, 20, 0.5, "deg", "brief", "upper_arm"),
        Param("hub_r", "Fork radius", 11, 9, 14, 0.5, "mm", "form", "turret"),
        Param("head_l", "Head length", 140, 110, 180, 1, "mm", "brief", "head"),
        Param("head_w", "Head width", 60, 45, 80, 1, "mm", "brief", "head"),
        Param("head_h", "Head height", 26, 18, 36, 0.5, "mm", "form", "head"),
        Param("head_wall", "Head wall", 2.0, 1.5, 3.0, 0.1, "mm", "form", "head"),
        Param("yaw", "Swivel each way", 150, 90, 180, 1, "deg", "brief", "turret"),
        Param("sh_lo", "Shoulder back", -30, -45, 0, 1, "deg", "brief", "lower_arm"),
        Param("sh_hi", "Shoulder forward", 20, 0, 45, 1, "deg", "brief", "lower_arm"),
        Param("el_lo", "Elbow down", -35, -60, 0, 1, "deg", "brief", "upper_arm"),
        Param("el_hi", "Elbow up", 35, 0, 60, 1, "deg", "brief", "upper_arm"),
        Param("hd_lo", "Head tilt down", -40, -70, 0, 1, "deg", "brief", "head"),
        Param("hd_hi", "Head tilt up", 40, 0, 70, 1, "deg", "brief", "head"),
        Param('setup_zb_offset', 'Setup: zb offset', 20, -20, 60, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 20'),
        Param('base_prof', 'Base: prof', 30, -30, 90, 1, 'mm', 'form', 'base', 'Lifted from the code: base wrote 30'),
        Param('base_prof_2', 'Base: prof 2', 26, -26, 78, 1, 'mm', 'form', 'base', 'Lifted from the code: base wrote 26'),
        Param('base_prof_offset', 'Base: prof offset', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'base', 'Lifted from the code: base wrote 0.5'),
        Param('base_prof_offset_2', 'Base: prof offset 2', 0.12, -19.88, 20.12, 0.01, 'mm', 'form', 'base', 'Lifted from the code: base wrote 0.12'),
        Param('base_prof_offset_3', 'Base: prof offset 3', 3, -17, 23, 1, 'mm', 'form', 'base', 'Lifted from the code: base wrote 3'),
        Param('base_prof_offset_4', 'Base: prof offset 4', 0.38, -19.62, 20.38, 0.01, 'mm', 'form', 'base', 'Lifted from the code: base wrote 0.38'),
        Param('base_prof_offset_5', 'Base: prof offset 5', 0.78, -19.22, 20.78, 0.01, 'mm', 'form', 'base', 'Lifted from the code: base wrote 0.78'),
        Param('base_prof_offset_6', 'Base: prof offset 6', 0.69, -19.31, 20.69, 0.01, 'mm', 'form', 'base', 'Lifted from the code: base wrote 0.69'),
        Param('base_prof_offset_7', 'Base: prof offset 7', 0.47, -19.53, 20.47, 0.01, 'mm', 'form', 'base', 'Lifted from the code: base wrote 0.47'),
        Param('base_prof_offset_8', 'Base: prof offset 8', 0.91, -19.09, 20.91, 0.01, 'mm', 'form', 'base', 'Lifted from the code: base wrote 0.91'),
        Param('base_prof_offset_9', 'Base: prof offset 9', 0.6, -19.4, 20.6, 0.01, 'mm', 'form', 'base', 'Lifted from the code: base wrote 0.6'),
        Param('base_cavity_pos_z', 'Base cavity: pos z', -1, -21, 19, 0.1, 'mm', 'form', 'base_cavity', 'Lifted from the code: base_cavity wrote -1'),
        Param('base_cavity_cylinder_radius', 'Base cavity: cylinder radius', 64, 6.4, 320, 1, 'mm', 'form', 'base_cavity', 'Lifted from the code: base_cavity wrote 64'),
        Param('base_cavity_cylinder_height', 'Base cavity: cylinder height', 15, 1.5, 75, 0.1, 'mm', 'form', 'base_cavity', 'Lifted from the code: base_cavity wrote 15'),
        Param('base_cavity_pos_z_2', 'Base cavity: pos z 2', 10, -10, 30, 0.1, 'mm', 'form', 'base_cavity', 'Lifted from the code: base_cavity wrote 10'),
        Param('base_cavity_cylinder_radius_2', 'Base cavity: cylinder radius 2', 10.1, 1.01, 50.5, 0.1, 'mm', 'form', 'base_cavity', 'Lifted from the code: base_cavity wrote 10.1'),
        Param('base_cavity_cylinder_height_2', 'Base cavity: cylinder height 2', 40, 4, 200, 0.1, 'mm', 'form', 'base_cavity', 'Lifted from the code: base_cavity wrote 40'),
        Param('base_cavity_cylinder_radius_3', 'Base cavity: cylinder radius 3', 26, 2.6, 130, 0.1, 'mm', 'form', 'base_cavity', 'Lifted from the code: base_cavity wrote 26.0'),
        Param('base_cavity_cylinder_height_3', 'Base cavity: cylinder height 3', 5, 0.5, 25, 0.1, 'mm', 'form', 'base_cavity', 'Lifted from the code: base_cavity wrote 5'),
        Param('base_cavity_pos_z_offset', 'Base cavity: pos z offset', 1, -19, 21, 0.1, 'mm', 'form', 'base_cavity', 'Lifted from the code: base_cavity wrote 1.0'),
        Param('cable_exit_pos_z', 'Cable exit: pos z', -1, -21, 19, 0.1, 'mm', 'form', 'cable_exit', 'Lifted from the code: cable_exit wrote -1'),
        Param('cable_exit_box_width', 'Cable exit: box width', 8, 0.8, 40, 0.1, 'mm', 'form', 'cable_exit', 'Lifted from the code: cable_exit wrote 8'),
        Param('cable_exit_box_height', 'Cable exit: box height', 7, 0.7, 35, 0.1, 'mm', 'form', 'cable_exit', 'Lifted from the code: cable_exit wrote 7'),
        Param('cable_exit_box_length_offset', 'Cable exit: box length offset', 60, -60, 180, 1, 'mm', 'form', 'cable_exit', 'Lifted from the code: cable_exit wrote 60'),
        Param('cable_exit_pos_x_offset', 'Cable exit: pos x offset', 64, -64, 192, 1, 'mm', 'form', 'cable_exit', 'Lifted from the code: cable_exit wrote 64'),
        Param('weight_pos_z', 'Weight: pos z', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'weight', 'Lifted from the code: weight wrote 0.2'),
        Param('weight_cylinder_radius', 'Weight: cylinder radius', 63.6, 6.36, 318, 1, 'mm', 'form', 'weight', 'Lifted from the code: weight wrote 63.6'),
        Param('weight_cylinder_height', 'Weight: cylinder height', 13.8, 1.38, 69, 0.1, 'mm', 'form', 'weight', 'Lifted from the code: weight wrote 13.8'),
        Param('weight_pos_z_2', 'Weight: pos z 2', -1, -21, 19, 0.1, 'mm', 'form', 'weight', 'Lifted from the code: weight wrote -1'),
        Param('weight_cylinder_radius_2', 'Weight: cylinder radius 2', 4, 0.4, 20, 0.1, 'mm', 'form', 'weight', 'Lifted from the code: weight wrote 4'),
        Param('weight_cylinder_height_2', 'Weight: cylinder height 2', 20, 2, 100, 0.1, 'mm', 'form', 'weight', 'Lifted from the code: weight wrote 20'),
        Param('weight_pos_x', 'Weight: pos x', -50, -150, 50, 1, 'mm', 'form', 'weight', 'Lifted from the code: weight wrote -50'),
        Param('weight_box_length', 'Weight: box length', 30, 3, 150, 0.1, 'mm', 'form', 'weight', 'Lifted from the code: weight wrote 30'),
        Param('weight_box_width', 'Weight: box width', 9, 0.9, 45, 0.1, 'mm', 'form', 'weight', 'Lifted from the code: weight wrote 9'),
        Param('weight_box_height', 'Weight: box height', 40, 4, 200, 0.1, 'mm', 'form', 'weight', 'Lifted from the code: weight wrote 40'),
        Param('pad_safe_chamfer_arg3', 'Pad: safe chamfer arg3', 0.8, -19.2, 20.8, 0.01, 'mm', 'form', 'pad', 'Lifted from the code: pad wrote 0.8'),
        Param('pad_pos_z', 'Pad: pos z', -2.5, -22.5, 17.5, 0.1, 'mm', 'form', 'pad', 'Lifted from the code: pad wrote -2.5'),
        Param('pad_cylinder_height', 'Pad: cylinder height', 2.5, 0.25, 12.5, 0.1, 'mm', 'form', 'pad', 'Lifted from the code: pad wrote 2.5'),
        Param('pad_cylinder_radius_offset', 'Pad: cylinder radius offset', 1, -19, 21, 0.1, 'mm', 'form', 'pad', 'Lifted from the code: pad wrote 1'),
        Param('turret_top_offset', 'Turret: top offset', 2.5, -17.5, 22.5, 0.1, 'mm', 'form', 'turret', 'Lifted from the code: turret wrote 2.5'),
        Param('turret_box_width', 'Turret: box width', 13.2, 1.32, 66, 0.1, 'mm', 'form', 'turret', 'Lifted from the code: turret wrote 13.2'),
        Param('turret_pos_z_offset', 'Turret: pos z offset', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'turret', 'Lifted from the code: turret wrote 0.5'),
        Param('turret_box_length_offset', 'Turret: box length offset', 4, -16, 24, 0.1, 'mm', 'form', 'turret', 'Lifted from the code: turret wrote 4'),
        Param('turret_box_height_offset', 'Turret: box height offset', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'turret', 'Lifted from the code: turret wrote 0.5'),
        Param('turret_bore_pos_z', 'Turret bore: pos z', 10, -10, 30, 0.1, 'mm', 'form', 'turret_bore', 'Lifted from the code: turret_bore wrote 10'),
        Param('turret_bore_cylinder_radius', 'Turret bore: cylinder radius', 3.5, 0.35, 17.5, 0.1, 'mm', 'form', 'turret_bore', 'Lifted from the code: turret_bore wrote 3.5'),
        Param('turret_bore_cylinder_height_offset', 'Turret bore: cylinder height offset', 4, -16, 24, 0.1, 'mm', 'form', 'turret_bore', 'Lifted from the code: turret_bore wrote 4'),
        Param('turret_bore_cylinder_height_offset_2', 'Turret bore: cylinder height offset 2', 10, -10, 30, 0.1, 'mm', 'form', 'turret_bore', 'Lifted from the code: turret_bore wrote 10'),
        Param('lower_arm_value', 'Lower arm: value', 1, -19, 21, 1, 'mm', 'form', 'lower_arm', 'Lifted from the code: lower_arm wrote 1'),
        Param('lower_arm_value_2', 'Lower arm: value 2', -1, -21, 19, 1, 'mm', 'form', 'lower_arm', 'Lifted from the code: lower_arm wrote -1'),
        Param('lower_arm_value_3', 'Lower arm: value 3', 7, -13, 27, 0.1, 'mm', 'form', 'lower_arm', 'Lifted from the code: lower_arm wrote 7.0'),
        Param('lower_arm_value_4', 'Lower arm: value 4', 13, -13, 39, 0.1, 'mm', 'form', 'lower_arm', 'Lifted from the code: lower_arm wrote 13.0'),
        Param('lower_arm_value_5', 'Lower arm: value 5', -13, -39, 13, 0.1, 'mm', 'form', 'lower_arm', 'Lifted from the code: lower_arm wrote -13.0'),
        Param('lower_arm_value_6', 'Lower arm: value 6', -7, -27, 13, 0.1, 'mm', 'form', 'lower_arm', 'Lifted from the code: lower_arm wrote -7.0'),
        Param('lower_arm_tubes', 'Lower arm: tubes', 0.35, -19.65, 20.35, 0.01, 'mm', 'form', 'lower_arm', 'Lifted from the code: lower_arm wrote 0.35'),
        Param('lower_arm_tubes_2', 'Lower arm: tubes 2', 0.7, -19.3, 20.7, 0.01, 'mm', 'form', 'lower_arm', 'Lifted from the code: lower_arm wrote 0.7'),
        Param('lower_arm_pos_y_offset', 'Lower arm: pos y offset', 10, -10, 30, 0.1, 'mm', 'form', 'lower_arm', 'Lifted from the code: lower_arm wrote 10.0'),
        Param('lower_channel_value', 'Lower channel: value', 0.35, -19.65, 20.35, 0.01, 'mm', 'form', 'lower_channel', 'Lifted from the code: lower_channel wrote 0.35'),
        Param('lower_channel_value_2', 'Lower channel: value 2', 0.7, -19.3, 20.7, 0.01, 'mm', 'form', 'lower_channel', 'Lifted from the code: lower_channel wrote 0.7'),
        Param('upper_channel_l_offset', 'Upper channel: l offset', 20, -20, 60, 1, 'mm', 'form', 'upper_channel', 'Lifted from the code: upper_channel wrote 20'),
        Param('upper_channel_box_width', 'Upper channel: box width', 3, 0.3, 15, 0.1, 'mm', 'form', 'upper_channel', 'Lifted from the code: upper_channel wrote 3.0'),
        Param('upper_channel_box_height', 'Upper channel: box height', 4, 0.4, 20, 0.1, 'mm', 'form', 'upper_channel', 'Lifted from the code: upper_channel wrote 4.0'),
        Param('upper_channel_mid_offset', 'Upper channel: mid offset', 5, -15, 25, 0.1, 'mm', 'form', 'upper_channel', 'Lifted from the code: upper_channel wrote 5.0'),
        Param('upper_channel_mid_offset_2', 'Upper channel: mid offset 2', 5, -15, 25, 0.1, 'mm', 'form', 'upper_channel', 'Lifted from the code: upper_channel wrote 5.0'),
        Param('head_top_offset', 'Head: top offset', 1.6, -18.4, 21.6, 0.1, 'mm', 'form', 'head', 'Lifted from the code: head wrote 1.6'),
        Param('head_neck_value', 'Head neck: value', 6.4, -13.6, 26.4, 0.1, 'mm', 'form', 'head_neck', 'Lifted from the code: head_neck wrote 6.4'),
        Param('head_neck_value_2', 'Head neck: value 2', 10.4, -10.4, 31.2, 0.1, 'mm', 'form', 'head_neck', 'Lifted from the code: head_neck wrote 10.4'),
        Param('head_neck_value_3', 'Head neck: value 3', -10.4, -31.2, 10.4, 0.1, 'mm', 'form', 'head_neck', 'Lifted from the code: head_neck wrote -10.4'),
        Param('head_neck_value_4', 'Head neck: value 4', -6.4, -26.4, 13.6, 0.1, 'mm', 'form', 'head_neck', 'Lifted from the code: head_neck wrote -6.4'),
        Param('head_neck_pos_z_offset', 'Head neck: pos z offset', 3, -17, 23, 0.1, 'mm', 'form', 'head_neck', 'Lifted from the code: head_neck wrote 3.0'),
        Param('head_neck_extrude_amount_offset', 'Head neck: extrude amount offset', 3, -17, 23, 0.1, 'mm', 'form', 'head_neck', 'Lifted from the code: head_neck wrote 3.0'),
        Param('head_ledge_pos_z_offset', 'Head ledge: pos z offset', 3, -17, 23, 0.1, 'mm', 'form', 'head_ledge', 'Lifted from the code: head_ledge wrote 3.0'),
        Param('head_ledge_extrude_amount', 'Head ledge: extrude amount', 1, 0.1, 11, 0.1, 'mm', 'form', 'head_ledge', 'Lifted from the code: head_ledge wrote 1.0'),
        Param('head_ledge_extrude_amount_2', 'Head ledge: extrude amount 2', 1, 0.1, 11, 0.1, 'mm', 'form', 'head_ledge', 'Lifted from the code: head_ledge wrote 1.0'),
        Param('head_ledge_cylinder_radius', 'Head ledge: cylinder radius', 3, 0.3, 15, 0.1, 'mm', 'form', 'head_ledge', 'Lifted from the code: head_ledge wrote 3.0'),
        Param('head_ledge_posts', 'Head ledge: posts', 1, -19, 21, 1, 'mm', 'form', 'head_ledge', 'Lifted from the code: head_ledge wrote 1'),
        Param('head_ledge_posts_2', 'Head ledge: posts 2', -1, -21, 19, 1, 'mm', 'form', 'head_ledge', 'Lifted from the code: head_ledge wrote -1'),
        Param('head_ledge_pos_z_offset_2', 'Head ledge: pos z offset 2', 14.6, -14.6, 43.8, 0.1, 'mm', 'form', 'head_ledge', 'Lifted from the code: head_ledge wrote 14.6'),
        Param('head_ledge_cylinder_height_offset', 'Head ledge: cylinder height offset', 14.6, -14.6, 43.8, 0.1, 'mm', 'form', 'head_ledge', 'Lifted from the code: head_ledge wrote 14.6'),
        Param('head_ledge_pos_x_offset', 'Head ledge: pos x offset', 0.45, -19.55, 20.45, 0.01, 'mm', 'form', 'head_ledge', 'Lifted from the code: head_ledge wrote 0.45'),
        Param('vents_extrude_amount', 'Vents: extrude amount', 12, 1.2, 60, 0.1, 'mm', 'form', 'vents', 'Lifted from the code: vents wrote 12'),
        Param('vents_tools', 'Vents: tools', -8, -28, 12, 0.1, 'mm', 'form', 'vents', 'Lifted from the code: vents wrote -8.0'),
        Param('vents_tools_2', 'Vents: tools 2', 8, -12, 28, 0.1, 'mm', 'form', 'vents', 'Lifted from the code: vents wrote 8.0'),
        Param('vents_tools_3', 'Vents: tools 3', 16, -16, 48, 0.1, 'mm', 'form', 'vents', 'Lifted from the code: vents wrote 16.0'),
        Param('vents_tools_4', 'Vents: tools 4', 24, -24, 72, 0.1, 'mm', 'form', 'vents', 'Lifted from the code: vents wrote 24.0'),
        Param('vents_plane_x_dir', 'Vents: plane x dir', 1, -19, 21, 1, 'mm', 'form', 'vents', 'Lifted from the code: vents wrote 1'),
        Param('vents_plane_z_dir', 'Vents: plane z dir', 1, -19, 21, 1, 'mm', 'form', 'vents', 'Lifted from the code: vents wrote 1'),
        Param('vents_plane_origin_offset', 'Vents: plane origin offset', 8, -12, 28, 1, 'mm', 'form', 'vents', 'Lifted from the code: vents wrote 8'),
        Param('led_extrude_amount', 'Led: extrude amount', 1.6, 0.16, 11.6, 0.1, 'mm', 'form', 'led', 'Lifted from the code: led wrote 1.6'),
        Param('led_pos_z_offset', 'Led: pos z offset', 13, -13, 39, 0.1, 'mm', 'form', 'led', 'Lifted from the code: led wrote 13.0'),
        Param('led_box_length', 'Led: box length', 3, 0.3, 15, 0.1, 'mm', 'form', 'led', 'Lifted from the code: led wrote 3.0'),
        Param('led_box_width', 'Led: box width', 3, 0.3, 15, 0.1, 'mm', 'form', 'led', 'Lifted from the code: led wrote 3.0'),
        Param('led_box_height', 'Led: box height', 0.9, 0.09, 10.9, 0.01, 'mm', 'form', 'led', 'Lifted from the code: led wrote 0.9'),
        Param('led_leds', 'Led: leds', -36, -108, 36, 1, 'mm', 'form', 'led', 'Lifted from the code: led wrote -36'),
        Param('led_leds_2', 'Led: leds 2', -18, -54, 18, 1, 'mm', 'form', 'led', 'Lifted from the code: led wrote -18'),
        Param('led_leds_3', 'Led: leds 3', 18, -18, 54, 1, 'mm', 'form', 'led', 'Lifted from the code: led wrote 18'),
        Param('led_leds_4', 'Led: leds 4', 36, -36, 108, 1, 'mm', 'form', 'led', 'Lifted from the code: led wrote 36'),
        Param('led_leds_5', 'Led: leds 5', -8, -28, 12, 1, 'mm', 'form', 'led', 'Lifted from the code: led wrote -8'),
        Param('led_leds_6', 'Led: leds 6', 8, -12, 28, 1, 'mm', 'form', 'led', 'Lifted from the code: led wrote 8'),
        Param('led_pos_z_offset_2', 'Led: pos z offset 2', 12.2, -12.2, 36.6, 0.1, 'mm', 'form', 'led', 'Lifted from the code: led wrote 12.2'),
        Param('diffuser_value_offset', 'Diffuser: value offset', 0.3, -19.7, 20.3, 0.01, 'mm', 'form', 'diffuser', 'Lifted from the code: diffuser wrote 0.3'),
        Param('diffuser_value_offset_2', 'Diffuser: value offset 2', 0.3, -19.7, 20.3, 0.01, 'mm', 'form', 'diffuser', 'Lifted from the code: diffuser wrote 0.3'),
    ]

    def setup(self, v):
        S = (0.0, v["shoulder_z"])
        ex, ez = _dir(v["lower_deg"])
        E = (S[0] + v["lower_l"] * ex, S[1] + v["lower_l"] * ez)
        ux, uz = _dir(v["upper_deg"])
        H = (E[0] + v["upper_l"] * ux, E[1] + v["upper_l"] * uz)
        zb = H[1] - int(v["setup_zb_offset"]) - v["head_h"]                             # the head's open bottom
        return {"S": S, "E": E, "H": H, "zb": zb, "hx": H[0] + v["head_l"] * 0.32}

    def constraints(self, v):
        c = self.setup(v)
        if c["zb"] < v["base_h"] + 40:
            return [RecipeError("The head hangs into the base", "head", "Raise the arms.", ["lower_deg", "upper_deg"])]
        return []

    # ---- base -------------------------------------------------------------------------------------------------
    @feature("Weighted base", parts=1)
    def base(self, v, body):
        R, h = v["base_r"], v["base_h"]
        prof = [(R, 0), (R + v["base_prof_offset"], h * v["base_prof_offset_2"]), (R - int(v["base_prof_offset_3"]), h * v["base_prof_offset_4"]), (R * v["base_prof_offset_5"], h * v["base_prof_offset_6"]), (R * v["base_prof_offset_7"], h * v["base_prof_offset_8"]),
                (int(v["base_prof"]), h - v["base_prof_offset_9"]), (int(v["base_prof_2"]), h), (0, h)]
        b = craft.revolve_profile(prof, spline=True)
        return _pack({"base": b})

    @feature("Weight pocket and spigot bore", role="interface")
    def base_cavity(self, v, body):
        n = _named(body)
        b = n["base"] - Pos(0, 0, v["base_cavity_pos_z"]) * Cylinder(v["base_cavity_cylinder_radius"], v["base_cavity_cylinder_height"], align=UP)
        b = b - Pos(0, 0, v["base_cavity_pos_z_2"]) * Cylinder(v["base_cavity_cylinder_radius_2"], v["base_cavity_cylinder_height_2"], align=UP)
        b = b - Pos(0, 0, v["base_h"] - v["base_cavity_pos_z_offset"]) * Cylinder(v["base_cavity_cylinder_radius_3"], v["base_cavity_cylinder_height_3"], align=UP)            # the turret's seat
        n["base"] = b
        return _pack(n)

    @feature("Cable exit", role="access")
    def cable_exit(self, v, body):
        n = _named(body)
        slot = Pos(-(v["base_r"] + v["cable_exit_pos_x_offset"]) / 2, 0, v["cable_exit_pos_z"]) * Box(v["base_r"] - v["cable_exit_box_length_offset"], v["cable_exit_box_width"], v["cable_exit_box_height"], align=UP)
        n["base"] = n["base"] - slot
        return _pack(n)

    @feature("Steel weight", parts=1)
    def weight(self, v, body):
        n = _named(body)
        w = Pos(0, 0, v["weight_pos_z"]) * Cylinder(v["weight_cylinder_radius"], v["weight_cylinder_height"], align=UP)
        n["weight"] = (w - Pos(v["weight_pos_x"], 0, 0) * Box(v["weight_box_length"], v["weight_box_width"], v["weight_box_height"])) - Pos(0, 0, v["weight_pos_z_2"]) * Cylinder(v["weight_cylinder_radius_2"], v["weight_cylinder_height_2"], align=UP)
        return _pack(n)

    @feature("Base pad", parts=1)
    def pad(self, v, body):
        n = _named(body)
        p = Pos(0, 0, v["pad_pos_z"]) * Cylinder(v["base_r"] - v["pad_cylinder_radius_offset"], v["pad_cylinder_height"], align=UP)
        n["pad"] = craft.safe_chamfer(p, p.edges().sort_by()[:1], v["pad_safe_chamfer_arg3"])
        return _pack(n)

    # ---- turret and shoulder ----------------------------------------------------------------------------------
    @feature("Turret", parts=1)
    def turret(self, v, body):
        n = _named(body)
        h, S, r = v["base_h"], self.ctx["S"], v["hub_r"]
        top = S[1] - r - v["turret_top_offset"]
        col = craft.revolve_profile([(0, 14), (9.9, 14), (9.9, h - 1), (25.4, h - 1), (25.4, h + 1.2), (21, h + 8),
                                     (14, h + 15), (11, top), (0, top)], spline=False)
        blade = Pos(S[0], 0, top - v["turret_pos_z_offset"]) * Box(2 * r - v["turret_box_length_offset"], v["turret_box_width"], S[1] - top + v["turret_box_height_offset"], align=UP)
        hub = _ycyl(S, r - 1, -6.6, 6.6)
        n["turret"] = craft.safe_union(col, blade, hub)
        return _pack(n)

    @feature("Turret cable bore", role="access")
    def turret_bore(self, v, body):
        n = _named(body)
        n["turret"] = n["turret"] - Pos(0, 0, v["turret_bore_pos_z"]) * Cylinder(v["turret_bore_cylinder_radius"], self.ctx["S"][1] - v["turret_bore_cylinder_height_offset_2"] - v["hub_r"] - v["turret_bore_cylinder_height_offset"], align=UP)
        return _pack(n)

    # ---- lower arm: two side plates joined by spacer tubes ------------------------------------------------------
    @feature("Lower arm", parts=1)
    def lower_arm(self, v, body):
        n = _named(body)
        S, E, r = self.ctx["S"], self.ctx["E"], v["hub_r"]
        sides = []
        for s in (int(v["lower_arm_value"]), int(v["lower_arm_value_2"])):
            y0, y1 = (v["lower_arm_value_3"], v["lower_arm_value_4"]) if s > 0 else (v["lower_arm_value_5"], v["lower_arm_value_6"])
            bar = Pos(0, s * v["lower_arm_pos_y_offset"], 0) * _bar(S, E, 3.0, 3.0, 6.0, 5.0)
            sides.append(craft.safe_union(_ycyl(S, r, y0, y1), bar, _ycyl(E, r - 1.5, y0, y1)))
        bx, bz = _dir(v["lower_deg"])
        tubes = [_ycyl((S[0] + bx * v["lower_l"] * u, S[1] + bz * v["lower_l"] * u), 5.0, -12.0, 12.0)
                 for u in (v["lower_arm_tubes"], v["lower_arm_tubes_2"])]
        n["lower_arm"] = craft.safe_union(sides[0], *tubes, sides[1])
        return _pack(n)

    @feature("Cable guides through the spacers", role="access")
    def lower_channel(self, v, body):
        n = _named(body)
        S = self.ctx["S"]
        bx, bz = _dir(v["lower_deg"])
        for u in (v["lower_channel_value"], v["lower_channel_value_2"]):
            c = (S[0] + bx * v["lower_l"] * u, S[1] + bz * v["lower_l"] * u)
            n["lower_arm"] = n["lower_arm"] - _ycyl(c, 2.5, -14.0, 14.0)
        return _pack(n)

    @feature("Spring posts")
    def shoulder_post(self, v, body):
        n = _named(body)
        n["lower_arm"] = craft.safe_union(n["lower_arm"], _ycyl(self.ctx["S"], 6.0, -25.0, -12.8),
                                          _ycyl(self.ctx["E"], 6.0, -25.0, -12.8))
        return _pack(n)

    # ---- upper arm -------------------------------------------------------------------------------------------
    @feature("Upper arm", parts=1)
    def upper_arm(self, v, body):
        n = _named(body)
        E, H, r = self.ctx["E"], self.ctx["H"], v["hub_r"]
        bar = _bar(E, H, 5.5, 4.5, 5.5, 4.5)
        n["upper_arm"] = craft.safe_union(_ycyl(E, r - 2.0, -6.6, 6.6), bar, _ycyl(H, r - 3.0, -6.0, 6.0))
        return _pack(n)

    @feature("Upper arm cable channel", role="access")
    def upper_channel(self, v, body):
        n = _named(body)
        E, H, r = self.ctx["E"], self.ctx["H"], v["hub_r"]
        ux, uz = _dir(v["upper_deg"])
        L = v["upper_l"] - 2 * r - int(v["upper_channel_l_offset"])
        nx, nz = math.sin(math.radians(v["upper_deg"])), -math.cos(math.radians(v["upper_deg"]))
        mid = ((E[0] + H[0]) / 2 + nx * v["upper_channel_mid_offset"], (E[1] + H[1]) / 2 + nz * v["upper_channel_mid_offset_2"])
        cut = Plane(origin=(mid[0], 0, mid[1]), x_dir=(ux, 0, uz), z_dir=(nx, 0, nz)).location * Box(L, v["upper_channel_box_width"], v["upper_channel_box_height"])
        n["upper_arm"] = n["upper_arm"] - cut
        return _pack(n)

    # ---- head ---------------------------------------------------------------------------------------------
    def _head_sections(self, v):
        a, b, h = v["head_l"] / 2, v["head_w"] / 2, v["head_h"]
        prof = [(0.0, 1.0, 1.0), (0.23, 1.004, 1.008), (0.54, 0.971, 0.967), (0.77, 0.886, 0.867), (0.92, 0.743, 0.733),
                (1.0, 0.571, 0.567)]
        return [{"z": h * f, "a": a * ka, "b": b * kb, "n": 2.6 - 0.2 * f, "seam": 180} for f, ka, kb in prof]

    @feature("Head shell", parts=1)
    def head(self, v, body):
        n = _named(body)
        secs, w = self._head_sections(v), v["head_wall"]
        outer = craft.section_body(secs, count=96)
        top = secs[-1]["z"] - v["head_top_offset"] * w                     # a thicker crown: the shoulder keeps the wall
        ins = [dict(sc, a=sc["a"] - w, b=sc["b"] - w) for sc in secs if sc["z"] < top - 0.6]
        ins[0] = dict(ins[0], z=-1.0)
        prev = max((sc for sc in secs if sc["z"] <= top), key=lambda sc: sc["z"])
        nxt = min((sc for sc in secs if sc["z"] > top), key=lambda sc: sc["z"])
        f = (top - prev["z"]) / (nxt["z"] - prev["z"])
        ins.append(dict(prev, z=top, a=prev["a"] + f * (nxt["a"] - prev["a"]) - w,
                        b=prev["b"] + f * (nxt["b"] - prev["b"]) - w))
        shell = outer - craft.section_body(ins, count=96)
        n["head"] = Pos(self.ctx["hx"], 0, self.ctx["zb"]) * shell
        return _pack(n)

    @feature("Head cheeks")
    def head_neck(self, v, body):
        n = _named(body)
        H, zb, r = self.ctx["H"], self.ctx["zb"], v["hub_r"]
        h = n["head"]
        for y0, y1 in ((v["head_neck_value"], v["head_neck_value_2"]), (v["head_neck_value_3"], v["head_neck_value_4"])):
            cheek = Pos(H[0], (y0 + y1) / 2, zb + v["head_h"] - v["head_neck_pos_z_offset"]) * extrude(
                craft.superellipse_face(r - 3.0, (y1 - y0) / 2, 3.0, count=64), H[1] - (zb + v["head_h"] - v["head_neck_extrude_amount_offset"]))
            h = craft.safe_union(h, cheek, _ycyl(H, r - 3.0, y0, y1))
        n["head"] = h
        return _pack(n)

    @feature("Diffuser ledge and board posts", role="interface")
    def head_ledge(self, v, body):
        n = _named(body)
        a, b, w = v["head_l"] / 2, v["head_w"] / 2, v["head_wall"]
        hx, zb = self.ctx["hx"], self.ctx["zb"]
        ring = Pos(hx, 0, zb + v["head_ledge_pos_z_offset"]) * (extrude(craft.superellipse_face(a - w + 0.2, b - w + 0.2, 2.6, count=96), v["head_ledge_extrude_amount"])
                                       - extrude(craft.superellipse_face(a - w - 2.5, b - w - 2.5, 2.6, count=96), v["head_ledge_extrude_amount_2"]))
        posts = [Pos(hx + s * a * v["head_ledge_pos_x_offset"], 0, zb + v["head_ledge_pos_z_offset_2"]) * Cylinder(v["head_ledge_cylinder_radius"], v["head_h"] - v["head_ledge_cylinder_height_offset"], align=UP) for s in (int(v["head_ledge_posts"]), int(v["head_ledge_posts_2"]))]
        n["head"] = craft.safe_union(n["head"], ring, *posts)
        return _pack(n)

    @feature("Vent slots", role="finish")
    def vents(self, v, body):
        n = _named(body)
        hx, zb, h = self.ctx["hx"], self.ctx["zb"], v["head_h"]
        pill = craft.superellipse_face(1.4, 9.0, 2.4, count=48)
        tools = [extrude(Plane(origin=(hx + dx, 0, zb + h - int(v["vents_plane_origin_offset"])), x_dir=(int(v["vents_plane_x_dir"]), 0, 0), z_dir=(0, 0, int(v["vents_plane_z_dir"]))) * pill, v["vents_extrude_amount"])
                 for dx in (v["vents_tools"], 0.0, v["vents_tools_2"], v["vents_tools_3"], v["vents_tools_4"])]
        n["head"] = n["head"] - Compound(tools)
        return _pack(n)

    @feature("LED board", parts=1)
    def led(self, v, body):
        n = _named(body)
        a, b = v["head_l"] / 2, v["head_w"] / 2
        hx, zb = self.ctx["hx"], self.ctx["zb"]
        brd = Pos(hx, 0, zb + v["led_pos_z_offset"]) * extrude(craft.superellipse_face(a * 0.82, b * 0.74, 2.6, count=96), v["led_extrude_amount"])
        leds = [Pos(hx + dx, dy, zb + v["led_pos_z_offset_2"]) * Box(v["led_box_length"], v["led_box_width"], v["led_box_height"], align=UP)
                for dx in (int(v["led_leds"]), int(v["led_leds_2"]), 0, int(v["led_leds_3"]), int(v["led_leds_4"])) for dy in (int(v["led_leds_5"]), int(v["led_leds_6"]))]
        n["led"] = craft.safe_union(brd, *leds)
        return _pack(n)

    @feature("Diffuser", parts=1)
    def diffuser(self, v, body):
        n = _named(body)
        a, b, w = v["head_l"] / 2 - v["head_wall"] - v["diffuser_value_offset"], v["head_w"] / 2 - v["head_wall"] - v["diffuser_value_offset_2"], 0
        hx, zb = self.ctx["hx"], self.ctx["zb"]
        d = craft.section_body([{"z": 1.0, "a": a - 0.6, "b": b - 0.6, "n": 2.6}, {"z": 1.6, "a": a, "b": b, "n": 2.6},
                                {"z": 3.0, "a": a, "b": b, "n": 2.6}], count=96)
        n["diffuser"] = Pos(hx, 0, zb) * d
        del w
        return _pack(n)

    # ---- knobs and springs --------------------------------------------------------------------------------------
    def _knob(self, c, y0, d):
        k = craft.knurl(d, 10.0, 1.6, 0.5, kind="diamond")
        return Plane(origin=(c[0], y0, c[1]), x_dir=(1, 0, 0), z_dir=(0, 1, 0)).location * k

    @feature("Shoulder knob (knurled)", parts=1)
    def knob_shoulder(self, v, body):
        n = _named(body)
        n["knob_shoulder"] = self._knob(self.ctx["S"], 13.4, 22.0)
        return _pack(n)

    @feature("Elbow knob (knurled)", parts=1)
    def knob_elbow(self, v, body):
        n = _named(body)
        n["knob_elbow"] = self._knob(self.ctx["E"], 13.4, 19.0)
        return _pack(n)

    @feature("Head knob (knurled)", parts=1)
    def knob_head(self, v, body):
        n = _named(body)
        n["knob_head"] = self._knob(self.ctx["H"], 10.8, 16.0)
        return _pack(n)

    @feature("Shoulder spring", parts=1)
    def spring_shoulder(self, v, body):
        n = _named(body)
        n["spring_shoulder"] = _coil(self.ctx["S"], -14.0, -23.6, 8.0, 1.6, 4)
        return _pack(n)

    @feature("Elbow spring", parts=1)
    def spring_elbow(self, v, body):
        n = _named(body)
        n["spring_elbow"] = _coil(self.ctx["E"], -14.0, -23.6, 8.0, 1.6, 4)
        return _pack(n)

    # ---- what it computes ------------------------------------------------------------------------------------
    def derived(self, v):
        c = self.setup(v)
        reach = c["hx"] + v["head_l"] / 2
        return [{"key": "reach", "label": "Reach to the head's tip", "value": reach, "unit": "mm", "feature": "head",
                 "formula": "shoulder + both arms + head", "interface": False},
                {"key": "head_z", "label": "Diffuser height above the desk", "value": c["zb"] + 1.0, "unit": "mm",
                 "feature": "diffuser", "formula": "head pivot - 20 - head height + 1", "interface": False},
                {"key": "tip", "label": "Head tip beyond the base rim", "value": reach - v["base_r"], "unit": "mm",
                 "feature": "base", "formula": "reach - base radius", "interface": False}]

    def appearance(self, v):
        return [{"features": ["base", "base_cavity", "cable_exit", "turret", "turret_bore"],
                 "finish": "matte", "color": "#2f3a36"},
                {"features": ["lower_arm", "lower_channel", "shoulder_post", "upper_arm", "upper_channel", "head",
                              "head_neck", "head_ledge", "vents"], "finish": "matte", "color": "#e6e1d6"},
                {"features": ["knob_shoulder", "knob_elbow", "knob_head"], "finish": "metal", "color": "#b48b55"},
                {"features": ["spring_shoulder", "spring_elbow", "weight"], "finish": "metal", "color": "#a7aaae"},
                {"features": ["diffuser"], "finish": "smoke", "color": "#f4f1ea"},
                {"features": ["led"], "finish": "matte", "color": "#1d3a2a"},
                {"features": ["pad"], "finish": "rubber", "color": "#2a2a2a"}]

    def assembly(self, v):
        c = self.setup(v)
        S, E, H = c["S"], c["E"], c["H"]
        hx, zb = c["hx"], c["zb"]
        P = [Part("pad", "Base pad", (0, 30, -1.2), note="Lay the pad down."),
             Part("base", "Weighted base", (v["base_r"] - 4, 0, 4), material="AL-6061", explode=(0, 0, 70),
                  note="Set the base on the pad."),
             Part("weight", "Steel weight", (40, 0, 6), attach="base", explode=(0, 0, -35), material="STEEL-4140",
                  note="Bond the weight into the base."),
             Part("turret", "Turret", (18, 0, v["base_h"] + 3), explode=(0, 0, 115),
                  note="Drop the turret's spigot into the base."),
             Part("knob_shoulder", "Shoulder knob", (S[0], 18, S[1] + 7), attach="lower_arm", explode=(0, 35, 0),
                  material="BRASS", note="Thread the shoulder knob on."),
             Part("spring_shoulder", "Shoulder spring", (S[0] + 8, -14.5, S[1]), attach="lower_arm", explode=(0, -35, 0),
                  note="Hook the shoulder spring over its post."),
             Part("lower_arm", "Lower arm", ((S[0] + E[0]) / 2, 10, (S[1] + E[1]) / 2), explode=(-15, 0, 45),
                  note="Pin the lower arm into the turret's fork."),
             Part("knob_elbow", "Elbow knob", (E[0], 18, E[1] + 6), attach="lower_arm", explode=(0, 35, 0),
                  material="BRASS", note="Thread the elbow knob on."),
             Part("spring_elbow", "Elbow spring", (E[0] + 8, -14.5, E[1]), attach="lower_arm", explode=(0, -35, 0),
                  note="Hook the elbow spring over its post."),
             Part("upper_arm", "Upper arm", ((E[0] + H[0]) / 2, 0, (E[1] + H[1]) / 2), explode=(40, 0, 25),
                  note="Pin the upper arm into the elbow fork."),
             Part("knob_head", "Head knob", (H[0], 15, H[1] + 5), attach="head", explode=(0, 35, 0),
                  material="BRASS", note="Thread the head knob on."),
             Part("head", "Head", (hx, v["head_w"] / 2 - 0.8, zb + v["head_h"] * 0.5), explode=(35, 0, -35),
                  note="Pin the head into the upper arm's fork."),
             Part("led", "LED board", (hx, 0, zb + 13.8), attach="head", explode=(0, 0, -40),
                  note="Screw the LED board to its posts."),
             Part("diffuser", "Diffuser", (hx, 0, zb + 2.3), attach="head", explode=(0, 0, -75), material="PC",
                  note="Clip the diffuser in.")]
        ax = (0.0, 1.0, 0.0)
        joints = [hinge("turret", (0, 0, 1), (0, 0, 0), (-v["yaw"], v["yaw"]), 25, id="swivel", label="Swivel"),
                  hinge("lower_arm", ax, (S[0], 0, S[1]), (v["sh_lo"], v["sh_hi"]), 17, parent="turret",
                        id="shoulder", label="Shoulder"),
                  hinge("upper_arm", ax, (E[0], 0, E[1]), (v["el_lo"], v["el_hi"]), 17, parent="lower_arm",
                        id="elbow", label="Elbow"),
                  hinge("head", ax, (H[0], 0, H[1]), (v["hd_lo"], v["hd_hi"]), 17, parent="upper_arm", id="tilt",
                        label="Head tilt")]
        mates = [Mate("turret", "base", "contact", label="Turret on the base"),
                 Mate("weight", "base", "contact", label="Weight in its pocket"),
                 Mate("pad", "base", "contact", label="Pad under the base"),
                 Mate("led", "head", "contact", label="LED board on its posts"),
                 Mate("diffuser", "head", "contact", label="Diffuser on its ledge")]
        return Assembly(parts=P, joints=joints, mates=mates, budget_s=600, clearance_warn=0.05)
