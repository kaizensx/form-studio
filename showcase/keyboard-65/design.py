"""A 65 % mechanical keyboard (68 keys on a 19.05 mm pitch), gasket mounted. Two-piece case with a soft tucked
underside and a crowned top frame whose key opening flares into a rounded mouth; the plate floats on four gasket
strips between the case halves; MX-style switch envelopes in the plate over a PCB with its USB-C receptacle; plate
stabilisers under the four long keys; sculpted keycaps on an original cylindrical row profile (each row its own height
and tilt, the dish a cylinder across the key); two flip-out feet on pins and two front pads.

Modelled in place, Z up, the typist at -Y. Form Studio showcase design."""
import math

from build123d import Align, Box, Compound, Cylinder, Plane, Pos, RectangleRounded, Vector, extrude

from form import contract, craft
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Assembly, Mate, Param, Part, RecipeError, hinge

UP = (Align.CENTER, Align.CENTER, Align.MIN)
U = 19.05                                      # key pitch (1 u)

# the 65 % layout: per row, (width in u, legend, group); groups: alpha, mod, accent, space
ROWS = [
    [(1, "Esc", "accent")] + [(1, c, "alpha") for c in "1234567890-="] + [(2, "Backspace", "mod"), (1, "Home", "mod")],
    [(1.5, "Tab", "mod")] + [(1, c, "alpha") for c in "QWERTYUIOP[]"] + [(1.5, "\\", "mod"), (1, "PgUp", "mod")],
    [(1.75, "Caps", "mod")] + [(1, c, "alpha") for c in "ASDFGHJKL;'"] + [(2.25, "Enter", "accent"), (1, "PgDn", "mod")],
    [(2.25, "Shift", "mod")] + [(1, c, "alpha") for c in "ZXCVBNM,./"] + [(1.75, "Shift R", "mod"), (1, "Up", "mod"),
                                                                        (1, "End", "mod")],
    [(1.25, "Ctrl", "mod"), (1.25, "Super", "mod"), (1.25, "Alt", "mod"), (6.25, "Space", "space"),
     (1, "Alt R", "mod"), (1, "Fn", "mod"), (1, "Ctrl R", "mod"), (1, "Left", "mod"), (1, "Down", "mod"),
     (1, "Right", "mod")],
]
STAB_SPAN = {2.0: 23.8, 2.25: 23.8, 6.25: 100.0}       # stabiliser stem spacing (Cherry-style, assumed)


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


def _rr(a, b, r, z=0.0, plane=None):
    """A rounded-rectangle section, half-widths a and b, corner radius r (lines and arcs: exact surfaces, exact
    volumes; superellipse splines this boxy measure several per cent off in the kernel's volume)."""
    f = RectangleRounded(2 * a, 2 * b, min(r, a - 0.01, b - 0.01)).faces()[0]
    return plane * f if plane is not None else Pos(0, 0, z) * f


def _keys():
    """[(id, legend, group, row, width_u, x, y)] for the 68 keys, centred on the origin."""
    out = []
    for r, row in enumerate(ROWS):
        x = -8 * U
        y = (2 - r) * U
        for i, (w, legend, group) in enumerate(row):
            out.append((f"r{r}_{i}", legend, group, r, w, x + w * U / 2, y))
            x += w * U
    return out


class Design(FeatureDesign):
    title = "65 % mechanical keyboard"
    summary = ("Gasket-mounted 65 % keyboard: two-piece case with a crowned top frame, floating plate on gasket "
               "strips, MX-style switches, plate stabilisers, sculpted row-profile keycaps and flip-out feet.")
    solids = 153
    refine = False
    params = [
        Param("bezel", "Case wall outside the plate", 6, 4, 12, 0.5, "mm", "form", "case_bottom"),
        Param("plate_margin", "Plate beyond the key field", 5.6, 3, 10, 0.1, "mm", "form", "plate"),
        Param("floor", "Case floor", 6, 4, 10, 0.5, "mm", "form", "case_bottom"),
        Param("split_z", "Case split height", 16.6, 14, 22, 0.1, "mm", "form", "case_top"),
        Param("top_z", "Case top height", 24.2, 20, 30, 0.1, "mm", "form", "case_top"),
        Param("crown_r", "Case top edge radius", 3.0, 1, 5, 0.1, "mm", "form", "case_top"),
        Param("corner_r", "Case plan corner radius", 10, 6, 20, 0.5, "mm", "form", "case_bottom"),
        Param("plate_t", "Plate thickness", 1.5, 1.5, 1.5, 0.1, "mm", "interface", "plate",
              "MX switches clip into a 1.5 mm plate.", provenance="specified"),
        Param("cutout", "Switch cutout", 14.0, 14.0, 14.0, 0.05, "mm", "interface", "switch_cutouts",
              "MX-style plate cutout (common value).", provenance="specified"),
        Param("gasket_t", "Gasket thickness", 2.0, 1, 4, 0.1, "mm", "interface", "gaskets_bottom"),
        Param("gasket_w", "Gasket width", 4.0, 2, 6, 0.1, "mm", "interface", "gaskets_bottom"),
        Param("pcb_t", "PCB thickness", 1.6, 1.6, 1.6, 0.1, "mm", "interface", "pcb", provenance="specified"),
        Param("cap_gap", "Keycap bottom over the plate", 7.0, 6, 9, 0.1, "mm", "interface", "keycaps_alpha"),
        Param("dish", "Keycap dish depth", 0.6, 0.2, 1.2, 0.05, "mm", "form", "keycaps_alpha"),
        Param("h0", "Row 1 keycap height", 11.0, 7, 14, 0.1, "mm", "form", "keycaps_alpha"),
        Param("h1", "Row 2 keycap height", 9.6, 7, 14, 0.1, "mm", "form", "keycaps_alpha"),
        Param("h2", "Row 3 keycap height", 8.8, 7, 14, 0.1, "mm", "form", "keycaps_alpha"),
        Param("h3", "Row 4 keycap height", 9.2, 7, 14, 0.1, "mm", "form", "keycaps_alpha"),
        Param("h4", "Row 5 keycap height", 9.2, 7, 14, 0.1, "mm", "form", "keycaps_alpha"),
        Param("t0", "Row 1 top tilt", 9, -15, 15, 0.5, "deg", "form", "keycaps_alpha"),
        Param("t1", "Row 2 top tilt", 5, -15, 15, 0.5, "deg", "form", "keycaps_alpha"),
        Param("t2", "Row 3 top tilt", 0, -15, 15, 0.5, "deg", "form", "keycaps_alpha"),
        Param("t3", "Row 4 top tilt", -5, -15, 15, 0.5, "deg", "form", "keycaps_alpha"),
        Param("t4", "Row 5 top tilt", -7, -15, 15, 0.5, "deg", "form", "keycaps_alpha"),
        Param("foot_open", "Feet open angle", 90, 30, 120, 1, "deg", "brief", "feet"),
        Param('setup_value_offset', 'Setup: value offset', 5, -15, 25, 0.1, 'mm', 'form', '', 'Lifted from the code: setup wrote 5.0'),
        Param('setup_value_offset_2', 'Setup: value offset 2', 8, -12, 28, 1, 'mm', 'form', '', 'Lifted from the code: setup wrote 8'),
        Param('setup_value_offset_3', 'Setup: value offset 3', 2.5, -17.5, 22.5, 0.1, 'mm', 'form', '', 'Lifted from the code: setup wrote 2.5'),
        Param('setup_value_offset_4', 'Setup: value offset 4', 1.6, -18.4, 21.6, 0.1, 'mm', 'form', '', 'Lifted from the code: setup wrote 1.6'),
        Param('setup_value_offset_5', 'Setup: value offset 5', 1.6, -18.4, 21.6, 0.1, 'mm', 'form', '', 'Lifted from the code: setup wrote 1.6'),
        Param('case_bottom_extrude_amount_offset', 'Case bottom: extrude amount offset', 4, -16, 24, 0.1, 'mm', 'form', 'case_bottom', 'Lifted from the code: case_bottom wrote 4.0'),
        Param('case_bottom_extrude_amount', 'Case bottom: extrude amount', 30, 3, 150, 0.1, 'mm', 'form', 'case_bottom', 'Lifted from the code: case_bottom wrote 30'),
        Param('ledges_z0_offset', 'Ledges: z0 offset', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'ledges', 'Lifted from the code: ledges wrote 0.2'),
        Param('ledges_value', 'Ledges: value', 1, -19, 21, 1, 'mm', 'form', 'ledges', 'Lifted from the code: ledges wrote 1'),
        Param('ledges_value_2', 'Ledges: value 2', -1, -21, 19, 1, 'mm', 'form', 'ledges', 'Lifted from the code: ledges wrote -1'),
        Param('ledges_box_width_offset', 'Ledges: box width offset', 12, -12, 36, 0.1, 'mm', 'form', 'ledges', 'Lifted from the code: ledges wrote 12'),
        Param('ledges_box_length_offset', 'Ledges: box length offset', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'ledges', 'Lifted from the code: ledges wrote 0.5'),
        Param('ledges_pos_x_offset', 'Ledges: pos x offset', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'ledges', 'Lifted from the code: ledges wrote 0.5'),
        Param('usb_port_extrude_amount', 'Usb port: extrude amount', 40, 4, 200, 0.1, 'mm', 'form', 'usb_port', 'Lifted from the code: usb_port wrote 40'),
        Param('usb_port_plane_x_dir', 'Usb port: plane x dir', 1, -19, 21, 1, 'mm', 'form', 'usb_port', 'Lifted from the code: usb_port wrote 1'),
        Param('usb_port_plane_z_dir', 'Usb port: plane z dir', 1, -19, 21, 1, 'mm', 'form', 'usb_port', 'Lifted from the code: usb_port wrote 1'),
        Param('usb_port_plane_origin_offset', 'Usb port: plane origin offset', -6, -26, 14, 1, 'mm', 'form', 'usb_port', 'Lifted from the code: usb_port wrote -6'),
        Param('usb_port_plane_origin_offset_2', 'Usb port: plane origin offset 2', 2, -18, 22, 0.1, 'mm', 'form', 'usb_port', 'Lifted from the code: usb_port wrote 2.0'),
        Param('usb_port_plane_origin_offset_3', 'Usb port: plane origin offset 3', 1.63, -18.37, 21.63, 0.1, 'mm', 'form', 'usb_port', 'Lifted from the code: usb_port wrote 1.63'),
        Param('foot_pockets_yp_offset', 'Foot pockets: yp offset', 10.6, -10.6, 31.8, 0.1, 'mm', 'form', 'foot_pockets', 'Lifted from the code: foot_pockets wrote 10.6'),
        Param('foot_pockets_value_offset', 'Foot pockets: value offset', 30, -30, 90, 1, 'mm', 'form', 'foot_pockets', 'Lifted from the code: foot_pockets wrote 30'),
        Param('foot_pockets_value_offset_2', 'Foot pockets: value offset 2', 30, -30, 90, 1, 'mm', 'form', 'foot_pockets', 'Lifted from the code: foot_pockets wrote 30'),
        Param('foot_pockets_pos_z', 'Foot pockets: pos z', -1, -21, 19, 0.1, 'mm', 'form', 'foot_pockets', 'Lifted from the code: foot_pockets wrote -1'),
        Param('foot_pockets_box_length', 'Foot pockets: box length', 34, 3.4, 170, 0.1, 'mm', 'form', 'foot_pockets', 'Lifted from the code: foot_pockets wrote 34'),
        Param('foot_pockets_box_width', 'Foot pockets: box width', 18, 1.8, 90, 0.1, 'mm', 'form', 'foot_pockets', 'Lifted from the code: foot_pockets wrote 18.0'),
        Param('foot_pockets_box_height', 'Foot pockets: box height', 5.2, 0.52, 26, 0.1, 'mm', 'form', 'foot_pockets', 'Lifted from the code: foot_pockets wrote 5.2'),
        Param('foot_pockets_cylinder_radius', 'Foot pockets: cylinder radius', 1.05, 0.105, 11.05, 0.1, 'mm', 'form', 'foot_pockets', 'Lifted from the code: foot_pockets wrote 1.05'),
        Param('foot_pockets_cylinder_height', 'Foot pockets: cylinder height', 40, 4, 200, 0.1, 'mm', 'form', 'foot_pockets', 'Lifted from the code: foot_pockets wrote 40'),
        Param('foot_pockets_pos_y_offset', 'Foot pockets: pos y offset', 13, -13, 39, 0.1, 'mm', 'form', 'foot_pockets', 'Lifted from the code: foot_pockets wrote 13.0'),
        Param('foot_pockets_pos_z_2', 'Foot pockets: pos z 2', 2.1, -17.9, 22.1, 0.1, 'mm', 'form', 'foot_pockets', 'Lifted from the code: foot_pockets wrote 2.1'),
        Param('pad_recesses_value_offset', 'Pad recesses: value offset', 20, -20, 60, 1, 'mm', 'form', 'pad_recesses', 'Lifted from the code: pad_recesses wrote 20'),
        Param('pad_recesses_value_offset_2', 'Pad recesses: value offset 2', 20, -20, 60, 1, 'mm', 'form', 'pad_recesses', 'Lifted from the code: pad_recesses wrote 20'),
        Param('pad_recesses_pos_z', 'Pad recesses: pos z', -0.1, -20.1, 19.9, 0.01, 'mm', 'form', 'pad_recesses', 'Lifted from the code: pad_recesses wrote -0.1'),
        Param('pad_recesses_cylinder_radius', 'Pad recesses: cylinder radius', 6.25, 0.625, 31.25, 0.1, 'mm', 'form', 'pad_recesses', 'Lifted from the code: pad_recesses wrote 6.25'),
        Param('pad_recesses_cylinder_height', 'Pad recesses: cylinder height', 1.1, 0.11, 11.1, 0.1, 'mm', 'form', 'pad_recesses', 'Lifted from the code: pad_recesses wrote 1.1'),
        Param('pad_recesses_pos_y_offset', 'Pad recesses: pos y offset', 12, -12, 36, 0.1, 'mm', 'form', 'pad_recesses', 'Lifted from the code: pad_recesses wrote 12'),
        Param('badge_recess_extrude_amount', 'Badge recess: extrude amount', 1, 0.1, 11, 0.1, 'mm', 'form', 'badge_recess', 'Lifted from the code: badge_recess wrote 1.0'),
        Param('badge_recess_plane_origin', 'Badge recess: plane origin', 9, -11, 29, 0.1, 'mm', 'form', 'badge_recess', 'Lifted from the code: badge_recess wrote 9.0'),
        Param('badge_recess_plane_x_dir', 'Badge recess: plane x dir', 1, -19, 21, 1, 'mm', 'form', 'badge_recess', 'Lifted from the code: badge_recess wrote 1'),
        Param('badge_recess_plane_z_dir', 'Badge recess: plane z dir', -1, -21, 19, 1, 'mm', 'form', 'badge_recess', 'Lifted from the code: badge_recess wrote -1'),
        Param('badge_recess_plane_origin_offset', 'Badge recess: plane origin offset', 0.2, -19.8, 20.2, 0.01, 'mm', 'form', 'badge_recess', 'Lifted from the code: badge_recess wrote 0.2'),
        Param('key_opening_value_offset', 'Key opening: value offset', 0.85, -19.15, 20.85, 0.01, 'mm', 'form', 'key_opening', 'Lifted from the code: key_opening wrote 0.85'),
        Param('key_opening_value_offset_2', 'Key opening: value offset 2', 0.85, -19.15, 20.85, 0.01, 'mm', 'form', 'key_opening', 'Lifted from the code: key_opening wrote 0.85'),
        Param('plate_rectanglerounded_radius', 'Plate: rectanglerounded radius', 3, 0.3, 15, 0.1, 'mm', 'form', 'plate', 'Lifted from the code: plate wrote 3'),
        Param('switch_cutouts_pos_z_offset', 'Switch cutouts: pos z offset', 1, -19, 21, 0.1, 'mm', 'form', 'switch_cutouts', 'Lifted from the code: switch_cutouts wrote 1'),
        Param('switch_cutouts_box_height_offset', 'Switch cutouts: box height offset', 2, -18, 22, 0.1, 'mm', 'form', 'switch_cutouts', 'Lifted from the code: switch_cutouts wrote 2'),
        Param('stab_cutouts_value', 'Stab cutouts: value', -1, -21, 19, 1, 'mm', 'form', 'stab_cutouts', 'Lifted from the code: stab_cutouts wrote -1'),
        Param('stab_cutouts_value_2', 'Stab cutouts: value 2', 1, -19, 21, 1, 'mm', 'form', 'stab_cutouts', 'Lifted from the code: stab_cutouts wrote 1'),
        Param('stab_cutouts_box_length', 'Stab cutouts: box length', 7, 0.7, 35, 0.1, 'mm', 'form', 'stab_cutouts', 'Lifted from the code: stab_cutouts wrote 7.0'),
        Param('stab_cutouts_box_width', 'Stab cutouts: box width', 12.5, 1.25, 62.5, 0.1, 'mm', 'form', 'stab_cutouts', 'Lifted from the code: stab_cutouts wrote 12.5'),
        Param('stab_cutouts_pos_y_offset', 'Stab cutouts: pos y offset', 1.9, -18.1, 21.9, 0.1, 'mm', 'form', 'stab_cutouts', 'Lifted from the code: stab_cutouts wrote 1.9'),
        Param('stab_cutouts_pos_z_offset', 'Stab cutouts: pos z offset', 1, -19, 21, 0.1, 'mm', 'form', 'stab_cutouts', 'Lifted from the code: stab_cutouts wrote 1'),
        Param('stab_cutouts_box_height_offset', 'Stab cutouts: box height offset', 2, -18, 22, 0.1, 'mm', 'form', 'stab_cutouts', 'Lifted from the code: stab_cutouts wrote 2'),
        Param('pcb_value_offset', 'Pcb: value offset', 4.5, -15.5, 24.5, 0.1, 'mm', 'form', 'pcb', 'Lifted from the code: pcb wrote 4.5'),
        Param('pcb_value_offset_2', 'Pcb: value offset 2', 1.5, -18.5, 21.5, 0.1, 'mm', 'form', 'pcb', 'Lifted from the code: pcb wrote 1.5'),
        Param('pcb_rectanglerounded_radius', 'Pcb: rectanglerounded radius', 1.5, 0.15, 11.5, 0.1, 'mm', 'form', 'pcb', 'Lifted from the code: pcb wrote 1.5'),
        Param('pcb_rectanglerounded_width_offset', 'Pcb: rectanglerounded width offset', 0.6, -19.4, 20.6, 0.01, 'mm', 'form', 'pcb', 'Lifted from the code: pcb wrote 0.6'),
        Param('receptacle_yb_offset', 'Receptacle: yb offset', 4.5, -15.5, 24.5, 0.1, 'mm', 'form', 'receptacle', 'Lifted from the code: receptacle wrote 4.5'),
        Param('receptacle_box_length', 'Receptacle: box length', 8.94, 0.894, 44.7, 0.1, 'mm', 'form', 'receptacle', 'Lifted from the code: receptacle wrote 8.94'),
        Param('receptacle_box_width', 'Receptacle: box width', 7.35, 0.735, 36.75, 0.1, 'mm', 'form', 'receptacle', 'Lifted from the code: receptacle wrote 7.35'),
        Param('receptacle_box_height', 'Receptacle: box height', 3.26, 0.326, 16.3, 0.1, 'mm', 'form', 'receptacle', 'Lifted from the code: receptacle wrote 3.26'),
        Param('receptacle_box_length_2', 'Receptacle: box length 2', 7, 0.7, 35, 0.1, 'mm', 'form', 'receptacle', 'Lifted from the code: receptacle wrote 7'),
        Param('receptacle_box_width_2', 'Receptacle: box width 2', 7, 0.7, 35, 0.1, 'mm', 'form', 'receptacle', 'Lifted from the code: receptacle wrote 7'),
        Param('receptacle_box_height_2', 'Receptacle: box height 2', 1, 0.1, 11, 0.1, 'mm', 'form', 'receptacle', 'Lifted from the code: receptacle wrote 1.0'),
        Param('receptacle_pos_x_offset', 'Receptacle: pos x offset', -6, -26, 14, 0.1, 'mm', 'form', 'receptacle', 'Lifted from the code: receptacle wrote -6'),
        Param('receptacle_pos_y_offset', 'Receptacle: pos y offset', 1, -19, 21, 0.1, 'mm', 'form', 'receptacle', 'Lifted from the code: receptacle wrote 1.0'),
        Param('receptacle_pos_x_offset_2', 'Receptacle: pos x offset 2', -2, -22, 18, 0.1, 'mm', 'form', 'receptacle', 'Lifted from the code: receptacle wrote -2'),
        Param('receptacle_pos_z_offset', 'Receptacle: pos z offset', 0.01, -19.99, 20.01, 0.01, 'mm', 'form', 'receptacle', 'Lifted from the code: receptacle wrote 0.01'),
        Param('receptacle_pos_y_offset_2', 'Receptacle: pos y offset 2', 7.35, -12.65, 27.35, 0.1, 'mm', 'form', 'receptacle', 'Lifted from the code: receptacle wrote 7.35'),
        Param('gaskets_bottom_value', 'Gaskets bottom: value', 1, -19, 21, 1, 'mm', 'form', 'gaskets_bottom', 'Lifted from the code: gaskets_bottom wrote 1'),
        Param('gaskets_bottom_value_2', 'Gaskets bottom: value 2', -1, -21, 19, 1, 'mm', 'form', 'gaskets_bottom', 'Lifted from the code: gaskets_bottom wrote -1'),
        Param('gaskets_bottom_rectanglerounded_radius', 'Gaskets bottom: rectanglerounded radius', 1.2, 0.12, 11.2, 0.1, 'mm', 'form', 'gaskets_bottom', 'Lifted from the code: gaskets_bottom wrote 1.2'),
        Param('gaskets_bottom_rectanglerounded_height_offse', 'Gaskets bottom: rectanglerounded height offset', 30, -30, 90, 0.1, 'mm', 'form', 'gaskets_bottom', 'Lifted from the code: gaskets_bottom wrote 30'),
        Param('gaskets_top_value', 'Gaskets top: value', 1, -19, 21, 1, 'mm', 'form', 'gaskets_top', 'Lifted from the code: gaskets_top wrote 1'),
        Param('gaskets_top_value_2', 'Gaskets top: value 2', -1, -21, 19, 1, 'mm', 'form', 'gaskets_top', 'Lifted from the code: gaskets_top wrote -1'),
        Param('gaskets_top_rectanglerounded_radius', 'Gaskets top: rectanglerounded radius', 1.2, 0.12, 11.2, 0.1, 'mm', 'form', 'gaskets_top', 'Lifted from the code: gaskets_top wrote 1.2'),
        Param('gaskets_top_rectanglerounded_height_offset', 'Gaskets top: rectanglerounded height offset', 30, -30, 90, 0.1, 'mm', 'form', 'gaskets_top', 'Lifted from the code: gaskets_top wrote 30'),
        Param('switches_pos_z_offset', 'Switches: pos z offset', 4.95, -15.05, 24.95, 0.1, 'mm', 'form', 'switches', 'Lifted from the code: switches wrote 4.95'),
        Param('switches_box_length_offset', 'Switches: box length offset', 0.05, -19.95, 20.05, 0.01, 'mm', 'form', 'switches', 'Lifted from the code: switches wrote 0.05'),
        Param('switches_box_width_offset', 'Switches: box width offset', 0.05, -19.95, 20.05, 0.01, 'mm', 'form', 'switches', 'Lifted from the code: switches wrote 0.05'),
        Param('switches_box_height_offset', 'Switches: box height offset', 4.95, -15.05, 24.95, 0.1, 'mm', 'form', 'switches', 'Lifted from the code: switches wrote 4.95'),
        Param('switches_box_height_offset_2', 'Switches: box height offset 2', 0.1, -19.9, 20.1, 0.01, 'mm', 'form', 'switches', 'Lifted from the code: switches wrote 0.1'),
        Param('switches_pos_z_offset_2', 'Switches: pos z offset 2', 6.5, -13.5, 26.5, 0.1, 'mm', 'form', 'switches', 'Lifted from the code: switches wrote 6.5'),
        Param('switches_box_length', 'Switches: box length', 4, 0.4, 20, 0.1, 'mm', 'form', 'switches', 'Lifted from the code: switches wrote 4.0'),
        Param('switches_box_width', 'Switches: box width', 1.2, 0.12, 11.2, 0.1, 'mm', 'form', 'switches', 'Lifted from the code: switches wrote 1.2'),
        Param('switches_box_height', 'Switches: box height', 3.6, 0.36, 18, 0.1, 'mm', 'form', 'switches', 'Lifted from the code: switches wrote 3.6'),
        Param('switches_box_length_2', 'Switches: box length 2', 1.2, 0.12, 11.2, 0.1, 'mm', 'form', 'switches', 'Lifted from the code: switches wrote 1.2'),
        Param('switches_box_width_2', 'Switches: box width 2', 4, 0.4, 20, 0.1, 'mm', 'form', 'switches', 'Lifted from the code: switches wrote 4.0'),
        Param('switches_box_height_2', 'Switches: box height 2', 3.6, 0.36, 18, 0.1, 'mm', 'form', 'switches', 'Lifted from the code: switches wrote 3.6'),
        Param('stabilisers_k', 'Stabilisers: k', 1, -19, 21, 1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 1'),
        Param('stabilisers_value', 'Stabilisers: value', -1, -21, 19, 1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote -1'),
        Param('stabilisers_value_2', 'Stabilisers: value 2', 1, -19, 21, 1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 1'),
        Param('stabilisers_cylinder_radius', 'Stabilisers: cylinder radius', 0.75, 0.075, 10.75, 0.01, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 0.75'),
        Param('stabilisers_box_length', 'Stabilisers: box length', 6.9, 0.69, 34.5, 0.1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 6.9'),
        Param('stabilisers_box_width', 'Stabilisers: box width', 12.4, 1.24, 62, 0.1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 12.4'),
        Param('stabilisers_pos_y_offset', 'Stabilisers: pos y offset', 8, -12, 28, 0.1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 8.0'),
        Param('stabilisers_pos_z_offset', 'Stabilisers: pos z offset', 1.6, -18.4, 21.6, 0.1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 1.6'),
        Param('stabilisers_pos_y_offset_2', 'Stabilisers: pos y offset 2', 1.9, -18.1, 21.9, 0.1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 1.9'),
        Param('stabilisers_pos_z_offset_2', 'Stabilisers: pos z offset 2', 0.6, -19.4, 20.6, 0.01, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 0.6'),
        Param('stabilisers_box_height_offset', 'Stabilisers: box height offset', 0.6, -19.4, 20.6, 0.01, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 0.6'),
        Param('stabilisers_pos_z_offset_3', 'Stabilisers: pos z offset 3', 3.3, -16.7, 23.3, 0.1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 3.3'),
        Param('stabilisers_box_length_2', 'Stabilisers: box length 2', 4, 0.4, 20, 0.1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 4.0'),
        Param('stabilisers_box_width_2', 'Stabilisers: box width 2', 1.2, 0.12, 11.2, 0.1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 1.2'),
        Param('stabilisers_box_length_3', 'Stabilisers: box length 3', 1.2, 0.12, 11.2, 0.1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 1.2'),
        Param('stabilisers_box_width_3', 'Stabilisers: box width 3', 4, 0.4, 20, 0.1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 4.0'),
        Param('stabilisers_box_height_offset_2', 'Stabilisers: box height offset 2', 3.3, -16.7, 23.3, 0.1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 3.3'),
        Param('stabilisers_box_height_offset_3', 'Stabilisers: box height offset 3', 3.3, -16.7, 23.3, 0.1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 3.3'),
        Param('stabilisers_box_height_offset_4', 'Stabilisers: box height offset 4', 3.4, -16.6, 23.4, 0.1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 3.4'),
        Param('stabilisers_box_height_offset_5', 'Stabilisers: box height offset 5', 3.6, -16.4, 23.6, 0.1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 3.6'),
        Param('stabilisers_box_height_offset_6', 'Stabilisers: box height offset 6', 3.6, -16.4, 23.6, 0.1, 'mm', 'form', 'stabilisers', 'Lifted from the code: stabilisers wrote 3.6'),
        Param('feet_yp_offset', 'Feet: yp offset', 10.6, -10.6, 31.8, 0.1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 10.6'),
        Param('feet_value_offset', 'Feet: value offset', 30, -30, 90, 1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 30'),
        Param('feet_value_offset_2', 'Feet: value offset 2', 30, -30, 90, 1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 30'),
        Param('feet_pos_z', 'Feet: pos z', 0.3, -19.7, 20.3, 0.01, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 0.3'),
        Param('feet_extrude_amount', 'Feet: extrude amount', 3.6, 0.36, 18, 0.1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 3.6'),
        Param('feet_cylinder_radius', 'Feet: cylinder radius', 1.8, 0.18, 11.8, 0.1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 1.8'),
        Param('feet_cylinder_height', 'Feet: cylinder height', 32, 3.2, 160, 0.1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 32'),
        Param('feet_cylinder_radius_2', 'Feet: cylinder radius 2', 1, 0.1, 11, 0.1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 1.0'),
        Param('feet_cylinder_height_2', 'Feet: cylinder height 2', 37.8, 3.78, 189, 0.1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 37.8'),
        Param('feet_pos_y_offset', 'Feet: pos y offset', 6, -14, 26, 0.1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 6.0'),
        Param('feet_rectanglerounded_width', 'Feet: rectanglerounded width', 32, 3.2, 160, 0.1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 32'),
        Param('feet_rectanglerounded_height', 'Feet: rectanglerounded height', 12, 1.2, 60, 0.1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 12.0'),
        Param('feet_rectanglerounded_radius', 'Feet: rectanglerounded radius', 2, 0.2, 12, 0.1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 2.0'),
        Param('feet_pos_z_2', 'Feet: pos z 2', 2.1, -17.9, 22.1, 0.1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 2.1'),
        Param('feet_pos_z_3', 'Feet: pos z 3', 2.1, -17.9, 22.1, 0.1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 2.1'),
        Param('feet_pos_x_offset', 'Feet: pos x offset', 16, -16, 48, 0.1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 16'),
        Param('feet_pos_x_offset_2', 'Feet: pos x offset 2', 18.9, -18.9, 56.7, 0.1, 'mm', 'form', 'feet', 'Lifted from the code: feet wrote 18.9'),
        Param('pads_safe_fillet_arg3', 'Pads: safe fillet arg3', 0.5, -19.5, 20.5, 0.01, 'mm', 'form', 'pads', 'Lifted from the code: pads wrote 0.5'),
        Param('pads_value_offset', 'Pads: value offset', 20, -20, 60, 1, 'mm', 'form', 'pads', 'Lifted from the code: pads wrote 20'),
        Param('pads_value_offset_2', 'Pads: value offset 2', 20, -20, 60, 1, 'mm', 'form', 'pads', 'Lifted from the code: pads wrote 20'),
        Param('pads_pos_z', 'Pads: pos z', -0.6, -20.6, 19.4, 0.01, 'mm', 'form', 'pads', 'Lifted from the code: pads wrote -0.6'),
        Param('pads_cylinder_radius', 'Pads: cylinder radius', 6, 0.6, 30, 0.1, 'mm', 'form', 'pads', 'Lifted from the code: pads wrote 6.0'),
        Param('pads_cylinder_height', 'Pads: cylinder height', 1.6, 0.16, 11.6, 0.1, 'mm', 'form', 'pads', 'Lifted from the code: pads wrote 1.6'),
        Param('pads_pos_y_offset', 'Pads: pos y offset', 12, -12, 36, 0.1, 'mm', 'form', 'pads', 'Lifted from the code: pads wrote 12'),
        Param('badge_extrude_amount', 'Badge: extrude amount', 1, 0.1, 11, 0.1, 'mm', 'form', 'badge', 'Lifted from the code: badge wrote 1.0'),
        Param('badge_plane_origin', 'Badge: plane origin', 9, -11, 29, 0.1, 'mm', 'form', 'badge', 'Lifted from the code: badge wrote 9.0'),
        Param('badge_plane_x_dir', 'Badge: plane x dir', 1, -19, 21, 1, 'mm', 'form', 'badge', 'Lifted from the code: badge wrote 1'),
        Param('badge_plane_z_dir', 'Badge: plane z dir', 1, -19, 21, 1, 'mm', 'form', 'badge', 'Lifted from the code: badge wrote 1'),
        Param('badge_plane_origin_offset', 'Badge: plane origin offset', 0.8, -19.2, 20.8, 0.01, 'mm', 'form', 'badge', 'Lifted from the code: badge wrote 0.8'),
    ]

    def setup(self, v):
        z = {"floor": v["floor"], "pcb_lo": 8.0}
        z["pcb_hi"] = z["pcb_lo"] + v["pcb_t"]
        z["plate_hi"] = z["pcb_hi"] + v["setup_value_offset"]                 # MX: plate top 5 mm over the PCB
        z["plate_lo"] = z["plate_hi"] - v["plate_t"]
        z["gb_lo"] = z["plate_lo"] - v["gasket_t"]        # bottom gaskets sit on the case ledges
        z["gt_hi"] = z["plate_hi"] + v["gasket_t"]        # top gaskets carry the top case
        z["cap"] = z["plate_hi"] + v["cap_gap"]
        kx, ky = int(v["setup_value_offset_2"]) * U, v["setup_value_offset_3"] * U                           # half the key field
        px, py = kx + v["plate_margin"], ky + v["plate_margin"]
        cx, cy = px + v["setup_value_offset_4"], py + v["setup_value_offset_5"]                       # cavity: 1.6 mm round the plate
        ox, oy = cx + v["bezel"], cy + v["bezel"]
        return {"z": z, "kx": kx, "ky": ky, "px": px, "py": py, "cx": cx, "cy": cy, "ox": ox, "oy": oy,
                "keys": _keys(), "rows": [(v[f"h{r}"], v[f"t{r}"]) for r in range(5)]}

    def constraints(self, v):
        out = []
        z = self.setup(v)["z"]
        if abs(z["gt_hi"] - v["split_z"]) > 1e-6:
            out.append(RecipeError("The top gaskets do not reach the top case's underside", "case_top",
                                   "Set the split height to the plate top plus the gasket thickness.",
                                   ["split_z", "gasket_t"]))
        if v["top_z"] - v["crown_r"] < v["split_z"] + 2:
            out.append(RecipeError("The top case is too thin for its edge radius", "case_top",
                                   "Raise the top or use a smaller radius.", ["top_z", "crown_r"]))
        return out

    # ---- helpers ---------------------------------------------------------------------------------------------
    def _rounded_top_sections(self, a, b, n, z_top, r):
        """Sections that round a body's top edge on a quarter ellipse: the rounding is in the loft, not a fillet."""
        out = []
        for th in (0, 30, 60, 80, 90):
            t = math.radians(th)
            dz, inset = r * math.sin(t), r * (1 - math.cos(t))
            out.append(_rr(a - inset, b - inset, n - inset, z=z_top - r + dz))
        return out

    def _keycap(self, v, w_u, row, stems=()):
        h, tilt = self.ctx["rows"][row]
        W, D = w_u * U - 0.95, U - 0.95
        t = math.radians(tilt)

        def sec(dx, dz, n, frac):
            tt = t * frac
            pl = Plane(origin=(0, 0, h - dz), x_dir=(1, 0, 0), z_dir=(0, -math.sin(tt), math.cos(tt)))
            return _rr(W / 2 - dx, D / 2 - dx * 0.95, n, plane=pl)
        # the skirt leaves the bottom straight up (an edge that flares in at once is a knife edge), then crowns
        secs = [_rr(W / 2, D / 2, 1.8), _rr(W / 2 - 0.05, D / 2 - 0.05, 1.8, z=1.4),
                _rr(W / 2 - 1.4, D / 2 - 1.4, 2.0, z=h * 0.62),
                sec(2.25, 0.9, 2.4, 0.85), sec(2.75, 0.35, 2.6, 0.95), sec(3.4, 0.0, 2.8, 1.0)]
        cap = craft.loft_sections(secs)
        hw, s = W / 2 - 3.4, v["dish"]
        R = (hw * hw + s * s) / (2 * s)
        if R < 400:                                # the spacebar stays flat: a dish that wide is a 2.7 m cylinder
            nrm = Vector(0, -math.sin(t), math.cos(t))
            c = Vector(0, 0, h) + nrm * (R - s)
            cap = cap - Plane(origin=c, x_dir=(1, 0, 0), z_dir=(0, math.cos(t), math.sin(t))).location * Cylinder(R, D + 10)
        # the cavity keeps 0.85 mm or more inside the crowned skin (measured on the tallest, most tilted cap)
        inner = craft.loft_sections([_rr(W / 2 - 2.3, D / 2 - 2.3, 0.8, z=-0.2), _rr(W / 2 - 3.9, D / 2 - 3.9, 1.0,
                                                                                   z=h - 3.4)])
        cap = cap - inner
        for sx in (0.0,) + tuple(stems):
            stem = Pos(sx, 0, 0.3) * Cylinder(3.0, h - 3.0 - 0.3 + 0.2, align=UP)   # 0.95 mm round the cross
            cross = Pos(sx, 0, 0.2) * (Box(4.1, 1.32, 3.9, align=UP) + Box(1.32, 4.1, 3.9, align=UP))
            cap = cap + (stem - cross)
        return cap

    def _keycaps(self, v, body, groups):
        n = _named(body)
        made = {}
        zc = self.ctx["z"]["cap"]
        for kid, _legend, group, row, w, x, y in self.ctx["keys"]:
            if group not in groups:
                continue
            span = STAB_SPAN.get(w)
            key = (w, row)
            if key not in made:
                made[key] = self._keycap(v, w, row, (-span / 2, span / 2) if span else ())
            n[f"kc_{kid}"] = Pos(x, y, zc) * made[key]
        return _pack(n)

    # ---- bottom case ---------------------------------------------------------------------------------------------
    @feature("Bottom case", parts=1)
    def case_bottom(self, v, body):
        c = self.ctx
        ox, oy = c["ox"], c["oy"]
        R = v["corner_r"]
        tuck = craft.loft_sections([_rr(ox - 2.6, oy - 2.6, R - 2.6, z=0), _rr(ox - 0.9, oy - 0.9, R - 0.9, z=1.4),
                                    _rr(ox - 0.15, oy - 0.15, R - 0.15, z=2.8), _rr(ox, oy, R, z=4.0)])
        walls = extrude(_rr(ox, oy, R, z=4.0), v["split_z"] - v["case_bottom_extrude_amount_offset"])          # straight walls: planes and cylinders
        shell = craft.safe_union(tuck, walls)
        cav = Pos(0, 0, v["floor"]) * extrude(_rr(c["cx"], c["cy"], 4.0), v["case_bottom_extrude_amount"])
        return _pack({"case_bottom": shell - cav})

    @feature("Gasket ledges")
    def ledges(self, v, body):
        n = _named(body)
        c, z = self.ctx, self.ctx["z"]
        b = n["case_bottom"]
        x0 = c["px"] - v["gasket_w"]
        z0 = z["pcb_hi"] + v["ledges_z0_offset"]                                    # shelves from the end walls, over the PCB's level
        for s in (int(v["ledges_value"]), int(v["ledges_value_2"])):
            bar = Pos(s * (x0 + c["cx"] + v["ledges_pos_x_offset"]) / 2, 0, z0) * Box(c["cx"] + v["ledges_box_length_offset"] - x0, 2 * c["py"] - v["ledges_box_width_offset"], z["gb_lo"] - z0,
                                                                 align=UP)
            b = craft.safe_union(b, bar)
        n["case_bottom"] = b
        return _pack(n)

    @feature("USB-C port", role="access")
    def usb_port(self, v, body):
        n = _named(body)
        c, z = self.ctx, self.ctx["z"]
        slot = _rr(6.0, 2.6, 2.5)
        cut = Plane(origin=(int(v["usb_port_plane_origin_offset"]) * U, c["ky"] - v["usb_port_plane_origin_offset_2"], z["pcb_hi"] + v["usb_port_plane_origin_offset_3"]), x_dir=(int(v["usb_port_plane_x_dir"]), 0, 0), z_dir=(0, int(v["usb_port_plane_z_dir"]), 0)) * slot
        n["case_bottom"] = n["case_bottom"] - extrude(cut, v["usb_port_extrude_amount"])
        return _pack(n)

    @feature("Foot pockets", role="interface")
    def foot_pockets(self, v, body):
        n = _named(body)
        c = self.ctx
        b = n["case_bottom"]
        yp = c["oy"] - v["foot_pockets_yp_offset"]                                   # the feet's pivot line
        for x in (-c["kx"] + int(v["foot_pockets_value_offset"]), c["kx"] - int(v["foot_pockets_value_offset_2"])):
            b = b - Pos(x, yp - v["foot_pockets_pos_y_offset"], v["foot_pockets_pos_z"]) * Box(v["foot_pockets_box_length"], v["foot_pockets_box_width"], v["foot_pockets_box_height"], align=(Align.CENTER, Align.MIN, Align.MIN))
            b = b - Pos(x, yp, v["foot_pockets_pos_z_2"]) * Plane.YZ.location * Cylinder(v["foot_pockets_cylinder_radius"], v["foot_pockets_cylinder_height"])          # pivot pin holes (Ø2.1)
        n["case_bottom"] = b
        return _pack(n)

    @feature("Front pad recesses", role="interface")
    def pad_recesses(self, v, body):
        n = _named(body)
        c = self.ctx
        for x in (-c["kx"] + int(v["pad_recesses_value_offset"]), c["kx"] - int(v["pad_recesses_value_offset_2"])):
            n["case_bottom"] = n["case_bottom"] - Pos(x, -c["oy"] + v["pad_recesses_pos_y_offset"], v["pad_recesses_pos_z"]) * Cylinder(v["pad_recesses_cylinder_radius"], v["pad_recesses_cylinder_height"], align=UP)
        return _pack(n)

    @feature("Badge recess", role="finish")
    def badge_recess(self, v, body):
        n = _named(body)
        c = self.ctx
        pill = craft.superellipse_face(22, 3.6, 2.4, count=64)
        n["case_bottom"] = n["case_bottom"] - extrude(
            Plane(origin=(0, c["oy"] + v["badge_recess_plane_origin_offset"], v["badge_recess_plane_origin"]), x_dir=(int(v["badge_recess_plane_x_dir"]), 0, 0), z_dir=(0, int(v["badge_recess_plane_z_dir"]), 0)) * pill, v["badge_recess_extrude_amount"])
        return _pack(n)

    # ---- top case ----------------------------------------------------------------------------------------------
    @feature("Top case", parts=1)
    def case_top(self, v, body):
        n = _named(body)
        c = self.ctx
        z1 = v["top_z"] - v["crown_r"]
        walls = extrude(_rr(c["ox"], c["oy"], v["corner_r"], z=v["split_z"]), z1 - v["split_z"])
        crown = craft.loft_sections(self._rounded_top_sections(c["ox"], c["oy"], v["corner_r"], v["top_z"], v["crown_r"]))
        n["case_top"] = craft.safe_union(walls, crown)
        return _pack(n)

    @feature("Key opening with a rounded mouth", role="access")
    def key_opening(self, v, body):
        n = _named(body)
        c = self.ctx
        ax, ay = c["kx"] + v["key_opening_value_offset"], c["ky"] + v["key_opening_value_offset_2"]
        top = v["top_z"]                                         # the flat of the crown
        tool = craft.loft_sections([_rr(ax, ay, 1.5, z=v["split_z"] - 1), _rr(ax, ay, 1.5, z=top - 1.0),
                                    _rr(ax + 0.3, ay + 0.3, 1.8, z=top - 0.45), _rr(ax + 1.2, ay + 1.2, 2.7, z=top + 0.3)])
        n["case_top"] = n["case_top"] - tool
        return _pack(n)

    # ---- internals ---------------------------------------------------------------------------------------------
    @feature("Plate", parts=1)
    def plate(self, v, body):
        n = _named(body)
        c, z = self.ctx, self.ctx["z"]
        n["plate"] = Pos(0, 0, z["plate_lo"]) * extrude(RectangleRounded(2 * c["px"], 2 * c["py"], v["plate_rectanglerounded_radius"]), v["plate_t"])
        return _pack(n)

    @feature("Switch cutouts", role="interface")
    def switch_cutouts(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        tools = [Pos(x, y, z["plate_lo"] - v["switch_cutouts_pos_z_offset"]) * Box(v["cutout"], v["cutout"], v["plate_t"] + v["switch_cutouts_box_height_offset"], align=UP)
                 for _k, _l, _g, _r, _w, x, y in self.ctx["keys"]]
        n["plate"] = n["plate"] - Compound(tools)
        return _pack(n)

    @feature("Stabiliser cutouts", role="interface")
    def stab_cutouts(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        tools = []
        for _k, _l, _g, _r, w, x, y in self.ctx["keys"]:
            if w in STAB_SPAN:
                for s in (int(v["stab_cutouts_value"]), int(v["stab_cutouts_value_2"])):
                    tools.append(Pos(x + s * STAB_SPAN[w] / 2, y + v["stab_cutouts_pos_y_offset"], z["plate_lo"] - v["stab_cutouts_pos_z_offset"]) * Box(
                        v["stab_cutouts_box_length"], v["stab_cutouts_box_width"], v["plate_t"] + v["stab_cutouts_box_height_offset"], align=UP))
        n["plate"] = n["plate"] - Compound(tools)
        return _pack(n)

    @feature("PCB", parts=1)
    def pcb(self, v, body):
        n = _named(body)
        c, z = self.ctx, self.ctx["z"]
        y0, y1 = -(c["ky"] - v["pcb_value_offset_2"]), c["ky"] + v["pcb_value_offset"]                 # deeper at the back, for the USB-C receptacle
        n["pcb"] = Pos(0, (y0 + y1) / 2, z["pcb_lo"]) * extrude(RectangleRounded(2 * c["kx"] + v["pcb_rectanglerounded_width_offset"], y1 - y0, v["pcb_rectanglerounded_radius"]),
                                                                  v["pcb_t"])
        return _pack(n)

    @feature("USB-C receptacle")
    def receptacle(self, v, body):
        n = _named(body)
        c, z = self.ctx, self.ctx["z"]
        yb = c["ky"] + v["receptacle_yb_offset"]                                       # the PCB's back edge
        rc = Pos(v["receptacle_pos_x_offset"] * U, yb - v["receptacle_pos_y_offset_2"] + v["receptacle_pos_y_offset"], z["pcb_hi"]) * Box(v["receptacle_box_length"], v["receptacle_box_width"], v["receptacle_box_height"], align=(Align.CENTER, Align.MIN, Align.MIN))
        mcu = Pos(v["receptacle_pos_x_offset_2"] * U, 0, z["pcb_lo"] + v["receptacle_pos_z_offset"]) * Box(v["receptacle_box_length_2"], v["receptacle_box_width_2"], v["receptacle_box_height_2"], align=(Align.CENTER, Align.CENTER, Align.MAX))
        n["pcb"] = craft.safe_union(n["pcb"], rc, mcu)
        return _pack(n)

    @feature("Bottom gaskets", parts=2)
    def gaskets_bottom(self, v, body):
        n = _named(body)
        c, z = self.ctx, self.ctx["z"]
        for s, nm in ((int(v["gaskets_bottom_value"]), "gasket_bottom_right"), (int(v["gaskets_bottom_value_2"]), "gasket_bottom_left")):
            n[nm] = Pos(s * (c["px"] - v["gasket_w"] / 2), 0, z["gb_lo"]) * extrude(
                RectangleRounded(v["gasket_w"], 2 * c["py"] - v["gaskets_bottom_rectanglerounded_height_offse"], v["gaskets_bottom_rectanglerounded_radius"]), v["gasket_t"])
        return _pack(n)

    @feature("Top gaskets", parts=2)
    def gaskets_top(self, v, body):
        n = _named(body)
        c, z = self.ctx, self.ctx["z"]
        for s, nm in ((int(v["gaskets_top_value"]), "gasket_top_right"), (int(v["gaskets_top_value_2"]), "gasket_top_left")):
            n[nm] = Pos(s * (c["px"] - v["gasket_w"] / 2), 0, z["plate_hi"]) * extrude(
                RectangleRounded(v["gasket_w"], 2 * c["py"] - v["gaskets_top_rectanglerounded_height_offset"], v["gaskets_top_rectanglerounded_radius"]), v["gasket_t"])
        return _pack(n)

    @feature("Switches (MX-style envelope)", parts=68)
    def switches(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        pt = z["plate_hi"]
        bot = Pos(0, 0, pt - v["switches_pos_z_offset"]) * Box(v["cutout"] - v["switches_box_length_offset"], v["cutout"] - v["switches_box_width_offset"], v["switches_box_height_offset"] + v["switches_box_height_offset_2"], align=UP)   # 0.05 over the PCB
        top = craft.loft_sections([_rr(7.8, 7.8, 1.2, z=pt), _rr(7.4, 7.4, 1.2, z=pt + 1.2), _rr(5.4, 5.0, 1.6, z=pt + 6.6)])
        stem = Pos(0, 0, pt + v["switches_pos_z_offset_2"]) * (Box(v["switches_box_length"], v["switches_box_width"], v["switches_box_height"], align=UP) + Box(v["switches_box_length_2"], v["switches_box_width_2"], v["switches_box_height_2"], align=UP))
        sw = craft.safe_union(bot, top, stem)
        for kid, _l, _g, _r, _w, x, y in self.ctx["keys"]:
            n[f"sw_{kid}"] = Pos(x, y, 0) * sw
        return _pack(n)

    @feature("Plate stabilisers", parts=4)
    def stabilisers(self, v, body):
        n = _named(body)
        z = self.ctx["z"]
        k = 0
        for kid, _l, _g, _r, w, x, y in self.ctx["keys"]:
            if w not in STAB_SPAN:
                continue
            half = STAB_SPAN[w] / 2
            parts_ = []
            for s in (int(v["stabilisers_value"]), int(v["stabilisers_value_2"])):
                hx = x + s * half
                parts_.append(Pos(hx, y + v["stabilisers_pos_y_offset_2"], z["pcb_hi"] + v["stabilisers_pos_z_offset_2"]) * Box(v["stabilisers_box_length"], v["stabilisers_box_width"],
                                                                       z["plate_hi"] + v["stabilisers_box_height_offset_4"] - z["pcb_hi"] - v["stabilisers_box_height_offset"], align=UP))
                parts_.append(Pos(hx, y, z["plate_hi"] + v["stabilisers_pos_z_offset_3"]) * (Box(v["stabilisers_box_length_2"], v["stabilisers_box_width_2"], z["cap"] + v["stabilisers_box_height_offset_5"] - z["plate_hi"] - v["stabilisers_box_height_offset_2"],
                                                                     align=UP)
                                                                 + Box(v["stabilisers_box_length_3"], v["stabilisers_box_width_3"], z["cap"] + v["stabilisers_box_height_offset_6"] - z["plate_hi"] - v["stabilisers_box_height_offset_3"],
                                                                       align=UP)))
            # the wire runs behind the switch, clear of its housing
            wire = Pos(x - half, y + v["stabilisers_pos_y_offset"], z["pcb_hi"] + v["stabilisers_pos_z_offset"]) * Plane.YZ.location * Cylinder(v["stabilisers_cylinder_radius"], 2 * half, align=UP)
            n[f"stab_{kid}"] = craft.safe_union(parts_[0], wire, *parts_[1:])
            k += int(v["stabilisers_k"])
        return _pack(n)

    # ---- keycaps --------------------------------------------------------------------------------------------
    @feature("Alpha keycaps", parts=45)
    def keycaps_alpha(self, v, body):
        return self._keycaps(v, body, ("alpha",))

    @feature("Modifier keycaps", parts=20)
    def keycaps_mod(self, v, body):
        return self._keycaps(v, body, ("mod",))

    @feature("Accent keycaps", parts=2)
    def keycaps_accent(self, v, body):
        return self._keycaps(v, body, ("accent",))

    @feature("Spacebar", parts=1)
    def spacebar(self, v, body):
        return self._keycaps(v, body, ("space",))

    # ---- feet, pads, badge --------------------------------------------------------------------------------------
    @feature("Flip-out feet", parts=2)
    def feet(self, v, body):
        n = _named(body)
        c = self.ctx
        yp = c["oy"] - v["feet_yp_offset"]
        for x, nm in ((-c["kx"] + int(v["feet_value_offset"]), "foot_l"), (c["kx"] - int(v["feet_value_offset_2"]), "foot_r")):
            bar = Pos(x, yp - v["feet_pos_y_offset"], v["feet_pos_z"]) * extrude(RectangleRounded(v["feet_rectanglerounded_width"], v["feet_rectanglerounded_height"], v["feet_rectanglerounded_radius"]), v["feet_extrude_amount"])
            knuckle = Pos(x - v["feet_pos_x_offset"], yp, v["feet_pos_z_2"]) * Plane.YZ.location * Cylinder(v["feet_cylinder_radius"], v["feet_cylinder_height"], align=UP)
            pins = Pos(x - v["feet_pos_x_offset_2"], yp, v["feet_pos_z_3"]) * Plane.YZ.location * Cylinder(v["feet_cylinder_radius_2"], v["feet_cylinder_height_2"], align=UP)
            n[nm] = craft.safe_union(bar, knuckle, pins)
        return _pack(n)

    @feature("Front pads", parts=2)
    def pads(self, v, body):
        n = _named(body)
        c = self.ctx
        for x, nm in ((-c["kx"] + int(v["pads_value_offset"]), "pad_l"), (c["kx"] - int(v["pads_value_offset_2"]), "pad_r")):
            p = Pos(x, -c["oy"] + v["pads_pos_y_offset"], v["pads_pos_z"]) * Cylinder(v["pads_cylinder_radius"], v["pads_cylinder_height"], align=UP)
            n[nm] = craft.safe_fillet(p, p.edges().sort_by()[:1], v["pads_safe_fillet_arg3"])
        return _pack(n)

    @feature("Badge", parts=1)
    def badge(self, v, body):
        n = _named(body)
        c = self.ctx
        pill = craft.superellipse_face(21.4, 3.0, 2.4, count=64)
        n["badge"] = extrude(Plane(origin=(0, c["oy"] - v["badge_plane_origin_offset"], v["badge_plane_origin"]), x_dir=(int(v["badge_plane_x_dir"]), 0, 0), z_dir=(0, int(v["badge_plane_z_dir"]), 0)) * pill, v["badge_extrude_amount"])
        return _pack(n)

    # ---- what it computes ------------------------------------------------------------------------------------
    def derived(self, v):
        c = self.setup(v)
        return [{"key": "keys", "label": "Keys", "value": len(c["keys"]), "unit": "", "feature": "switches",
                 "formula": "65 % layout, 16 u x 5 rows", "interface": False},
                {"key": "case_w", "label": "Case width", "value": 2 * c["ox"], "unit": "mm", "feature": "case_bottom",
                 "formula": "16 u + 2 (plate margin + 1.6 + wall)", "interface": False},
                {"key": "case_d", "label": "Case depth", "value": 2 * c["oy"], "unit": "mm", "feature": "case_bottom",
                 "formula": "5 u + 2 (plate margin + 1.6 + wall)", "interface": False},
                {"key": "plate_over_pcb", "label": "Plate top over the PCB", "value": c["z"]["plate_hi"] - c["z"]["pcb_hi"],
                 "unit": "mm", "feature": "plate", "formula": "MX-style stack", "interface": True}]

    def appearance(self, v):
        return [{"features": ["case_bottom", "ledges", "usb_port", "foot_pockets", "pad_recesses", "badge_recess",
                              "case_top", "key_opening"], "finish": "matte", "color": "#c9c4ba"},
                {"features": ["plate", "switch_cutouts", "stab_cutouts"], "finish": "metal", "color": "#9a9ea3"},
                {"features": ["pcb", "receptacle"], "finish": "matte", "color": "#1f3a2c"},
                {"features": ["gaskets_bottom", "gaskets_top", "pads", "feet"], "finish": "rubber", "color": "#2a2a2c"},
                {"features": ["switches", "stabilisers"], "finish": "matte", "color": "#3d3f44"},
                {"features": ["keycaps_alpha"], "finish": "matte", "color": "#ece8df"},
                {"features": ["keycaps_mod", "spacebar"], "finish": "matte", "color": "#8e8a84"},
                {"features": ["keycaps_accent"], "finish": "matte", "color": "#d06a3a"},
                {"features": ["badge"], "finish": "metal", "color": "#b8925a"}]

    def assembly(self, v):
        c = self.setup(v)
        z = c["z"]
        P = [Part("case_bottom", "Bottom case", (c["ox"] - 3.0, 0, 10.0), material="AL-6061",
                  note="Start from the bottom case."),
             Part("pad_l", "Front pad, left", (-c["kx"] + 20, -c["oy"] + 12, 0.2), attach="case_bottom",
                  explode=(0, -30, 0), note="Stick the front pads into their recesses."),
             Part("pad_r", "Front pad, right", (c["kx"] - 20, -c["oy"] + 12, 0.2), attach="case_bottom",
                  explode=(0, -30, 0), note="Stick the front pads into their recesses."),
             Part("badge", "Badge", (0, c["oy"] - 0.3, 9.0), attach="case_bottom", explode=(0, 30, 0),
                  material="BRASS", note="Press the badge into the back."),
             Part("foot_l", "Flip-out foot, left", (-c["kx"] + 30, c["oy"] - 10.6 - 6.0, 2.0), explode=(0, 45, 0),
                  note="Clip the feet into their pockets."),
             Part("foot_r", "Flip-out foot, right", (c["kx"] - 30, c["oy"] - 10.6 - 6.0, 2.0), explode=(0, 45, 0),
                  note="Clip the feet into their pockets."),
             Part("gasket_bottom_left", "Bottom gasket, left", (-(c["px"] - v["gasket_w"] / 2), 0, z["gb_lo"] + 1),
                  attach="case_bottom", explode=(0, 0, 30), note="Lay the bottom gaskets on the ledges."),
             Part("gasket_bottom_right", "Bottom gasket, right", (c["px"] - v["gasket_w"] / 2, 0, z["gb_lo"] + 1),
                  attach="case_bottom", explode=(0, 0, 30), note="Lay the bottom gaskets on the ledges."),
             Part("pcb", "PCB", (c["kx"] - 2, -c["ky"] + 4, z["pcb_lo"] + 0.8), explode=(0, 0, 55),
                  note="Solder the switches into the PCB."),
             Part("plate", "Plate", (c["px"] - 2, c["py"] - 2, z["plate_lo"] + 0.75), material="AL-6061",
                  explode=(0, 0, 85), note="Clip the switches through the plate onto the PCB."),
             Part("case_top", "Top case", (0, -c["oy"] + 5.0, v["split_z"] + 2.0), material="AL-6061",
                  explode=(0, 0, 235), note="Close with the top case."),
             Part("gasket_top_left", "Top gasket, left", (-(c["px"] - v["gasket_w"] / 2), 0, z["plate_hi"] + 1),
                  attach="case_top", explode=(0, 0, -35), note="Lay the top gaskets on the plate."),
             Part("gasket_top_right", "Top gasket, right", (c["px"] - v["gasket_w"] / 2, 0, z["plate_hi"] + 1),
                  attach="case_top", explode=(0, 0, -35), note="Lay the top gaskets on the plate.")]
        mates = [Mate("case_top", "case_bottom", "contact", label="Top case on the bottom case"),
                 Mate("gasket_bottom_left", "case_bottom", "contact", label="Bottom gasket on its ledge"),
                 Mate("gasket_bottom_right", "case_bottom", "contact", label="Bottom gasket on its ledge"),
                 Mate("gasket_bottom_left", "plate", "contact", label="Plate on the bottom gasket"),
                 Mate("gasket_bottom_right", "plate", "contact", label="Plate on the bottom gasket"),
                 Mate("gasket_top_left", "plate", "contact", label="Top gasket on the plate"),
                 Mate("gasket_top_right", "plate", "contact", label="Top gasket on the plate"),
                 Mate("gasket_top_left", "case_top", "contact", label="Top case on the top gasket"),
                 Mate("gasket_top_right", "case_top", "contact", label="Top case on the top gasket"),
                 Mate("pad_l", "case_bottom", "contact", label="Pad in its recess"),
                 Mate("pad_r", "case_bottom", "contact", label="Pad in its recess"),
                 Mate("badge", "case_bottom", "contact", label="Badge in its recess")]
        for kid, legend, _g, _r, w, x, y in c["keys"]:
            sw, kc = f"sw_{kid}", f"kc_{kid}"
            P.append(Part(sw, f"Switch {legend}", (x + 5.5, y + 5.5, z["plate_hi"] - 2.5), attach="plate",
                          explode=(0, 0, 35), note="Clip the switches through the plate onto the PCB."))
            P.append(Part(kc, f"Keycap {legend}", (x + 1.5, y + 1.5, z["cap"] + 1.5), attach=sw, explode=(0, 0, 45),
                          note="Press the keycaps on."))
            mates += [Mate(kc, sw, "contact", label=f"Keycap {legend} on its stem"),
                      Mate(sw, "plate", "contact", label=f"Switch {legend} in the plate"),
                      Mate(sw, "pcb", "contact", label=f"Switch {legend} on the PCB")]
            if w in STAB_SPAN:
                st = f"stab_{kid}"
                P.append(Part(st, f"Stabiliser {legend}", (x + STAB_SPAN[w] / 2, y, z["pcb_hi"] + 2.0), attach="plate",
                              explode=(0, 0, 20), note="Clip the stabilisers into the plate."))
                mates += [Mate(st, "plate", "contact", label=f"Stabiliser {legend} in the plate"),
                          Mate(st, kc, "contact", label=f"Stabiliser {legend} stems in the keycap")]
        yp = c["oy"] - 10.6
        joints = [hinge("foot_l", (1, 0, 0), (0, yp, 2.1), (0, v["foot_open"]), 13, id="foot_l", label="Left foot"),
                  hinge("foot_r", (1, 0, 0), (0, yp, 2.1), (0, v["foot_open"]), 13, id="foot_r", label="Right foot")]
        return Assembly(parts=P, joints=joints, mates=mates, budget_s=600, clearance_warn=0.02)
