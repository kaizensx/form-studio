"""An enclosure around a board, written as a design's code: one feature per step, every size a parameter.

The source this writes is an ordinary FeatureDesign (form/featureprog.py) that the person and the agent edit like any
other. It is made to look and work like a product enclosure, not a test box:

  * a box with rounded corners and a rounded bottom edge, walls 2.2 mm, the board 1 mm clear of them;
  * the board held on its own mounting holes: a standoff with a heat-set insert under each hole, and the lid's posts
    coming down onto the board around the same holes, so one countersunk screw per hole, driven through the flush
    lid, clamps lid, board and box together (no bosses outside the walls). A board without mounting holes rests on a
    ledge and is held down by pins under the lid, and the lid snaps on (ridges on its lip, grooves in the walls);
    lid_fix = 0 chooses the snap lid for any board;
  * an opening for each connector that mates through a wall (the plug's envelope, aligned to the connector's face);
  * an opening for every part the person sees or touches (form/board/model.py faces): a press tab with a post over
    each button, a hole over each LED that faces up, a window in the wall for an emitter or a receiver at the edge
    (an IR LED, an IR receiver, a light sensor), a window over a display;
  * the lid printed beside the box, outer face down, with a locating lip; its top edge rounded.

Standard parts come from Wave G's tables (form/catalog.py) and are cut with their mating features (form/placement.py):
the inserts and the countersunk screws. They are placed from the values inside the design (std_parts), so they follow
every change, and assembly() lists them as purchased hardware for the parts list.

The board itself is a constant in the source (BOARD), written from the file it came from and named with its SHA-256,
so the design's geometry key changes when the board it was made for changes. The checks (form/board/fit.py) measure
the solids against the board as it is now in the project. The board is drawn inside the box (form/board/view.py).

Frames: the box is modelled open side up with the board centred over the origin; the lid is modelled in its
assembled place and moved to the print layout (outer face on the bed, beside the box) by one transform, which
assembly() and board_layout() state.
"""
from __future__ import annotations

import math
import pprint

GAP = 8.0                  # between box and lid on the plate
ROUND = 4
LIP_H = 2.5                # the defaults the source is written with (headroom is chosen so openings clear the lip)
PORT_CLEARANCE = 0.35


def board_constant(board: dict) -> dict:
    """What the enclosure's geometry needs from the board model, rounded, in the board frame."""
    from . import model
    r = lambda x: None if x is None else round(float(x), ROUND)
    (x0, y0), (x1, y1) = [min(p[0] for p in board["outline"]), min(p[1] for p in board["outline"])], \
                         [max(p[0] for p in board["outline"]), max(p[1] for p in board["outline"])]
    ext = {"x0": x0, "x1": x1, "y0": y0, "y1": y1}
    top_h = bot_h = 0.0
    through = {f["ref"] for f in model.faces(board, board.get("face_overrides")) if f["kind"] == "encoder" and f["looks"] == "up"}
    for c in board["components"]:
        (cx0, cy0), (cx1, cy1) = c["bbox"]
        ext = {"x0": min(ext["x0"], cx0), "x1": max(ext["x1"], cx1), "y0": min(ext["y0"], cy0), "y1": max(ext["y1"], cy1)}
        h = (c.get("height") or {}).get("value")
        if h is not None:
            if c["ref"] in through:                 # its shaft comes up through the lid: only its body stays under it
                h = min(h, model.ENCODER_BODY)
            if c["side"] == "top":
                top_h = max(top_h, h)
            else:
                bot_h = max(bot_h, h)
    openings = []
    for k in board["connectors"]:
        if k["side"] == "up":
            continue
        h = (k.get("height") or {}).get("value")
        pl = k["plug"]
        if h is None or pl.get("h") is None:
            continue
        openings.append({"ref": k["ref"], "side": k["side"], "face": r(k["face"]), "u": r(k["centre_u"]),
                         "board_side": k["board_side"], "z_mid": r(h / 2), "plug_w": r(pl["w"]), "plug_h": r(pl["h"])})
    faces = []
    for f in model.faces(board, board.get("face_overrides")):
        if f["board_side"] != "top":
            continue                                    # a part under the board is not reached through the lid
        if f["looks"] == "inside":
            continue
        g = {k: f[k] for k in ("ref", "kind", "looks")}
        if f["looks"] == "up":
            g.update({"x": r(f["x"]), "y": r(f["y"]), "height": r(f["height"]),
                      "size": r(f["size"]) if isinstance(f["size"], float) else [r(x) for x in f["size"]],
                      "bbox": f["bbox"]})
        else:
            if f["z_mid"] is None or f["h"] is None:
                continue                                # no height: no window (the checks say "not checked")
            g.update({"u": r(f["u"]), "face": r(f["face"]), "w": r(f["w"]), "h": r(f["h"]), "z_mid": r(f["z_mid"])})
        faces.append(g)
    return {"file": board["file"], "sha256": board["sha256"][:16], "origin": board["origin"],
            "thickness": r(board["thickness"]["value"]),
            "outline_box": [r(x0), r(y0), r(x1), r(y1)],
            "parts_box": [r(ext["x0"]), r(ext["y0"]), r(ext["x1"]), r(ext["y1"])],
            "top_h": r(top_h), "bottom_h": r(bot_h),
            "holes": [{"ref": h["ref"], "x": r(h["x"]), "y": r(h["y"]), "d": r(h["d"]), "screw": h["screw"]}
                      for h in board["mounting_holes"]],
            "keep": [[r(c["bbox"][0][0]), r(c["bbox"][0][1]), r(c["bbox"][1][0]), r(c["bbox"][1][1])]
                     for c in board["components"] if c["side"] == "top"],
            "openings": openings, "faces": faces}


TEMPLATE = '''"""Enclosure for the board @@FILE@@ (read by Form Studio; SHA-256 @@SHA@@...).

Made by `board_import`: a box with rounded corners, the board on standoffs under its mounting holes (or on a ledge),
an opening for each connector that mates through a wall and for each part the person sees or presses (buttons, LEDs,
IR and light sensors, displays), and a flush lid with a locating lip, printed beside the box. The lid is screwed down
through the board's own holes (countersunk screws into heat-set inserts) or snaps on (lid_fix = 0). Change any
parameter; import the board again to bring a changed board in (the checks then say what no longer lines up).
"""
import math

from build123d import Align, Axis, Box, Cylinder, Plane, Pos, RectangleRounded, Rot, extrude, fillet

from form import catalog, parts, patterns, placement
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Assembly, Part, Param, RecipeError

# The board, in the board frame (mm; x right, y back, z up from the board's underside; origin at the centre of the
# outline's bounding box). Written from the board file; heights are only those the file, a board STEP or the person
# gave. Re-import the board rather than editing these numbers.
BOARD = @@BOARD@@

GAP = @@GAP@@
A = (Align.CENTER, Align.CENTER, Align.MIN)


def _rbox(x0, y0, x1, y1, h, r, z=0.0):
    b = Pos((x0 + x1) / 2, (y0 + y1) / 2, z) * Box(x1 - x0, y1 - y0, h, align=A)
    r = min(r, (x1 - x0) / 2 - 0.05, (y1 - y0) / 2 - 0.05)
    return fillet(b.edges().filter_by(Axis.Z), r) if r > 0.05 else b


def _round_face(s, r, top):
    """s with the edges of its top (or bottom) face rounded to r; s as it is when the kernel cannot."""
    if r <= 0.05:
        return s
    try:
        es = s.edges().group_by(Axis.Z)[-1 if top else 0]
        return fillet(es, r)
    except Exception:
        return s


def _wall_cut(side, cav, wall, u, z, prof, extra=3.0):
    """A cut through the wall on `side` ("-x", "+x", "-y", "+y") of the profile prof, centred at u along the wall."""
    L = wall + extra
    if side in ("-y", "+y"):
        y = cav[1] - wall / 2 if side == "-y" else cav[3] + wall / 2
        return Pos(u, y, z) * extrude(Plane.XZ * prof, amount=L / 2, both=True)
    x = cav[0] - wall / 2 if side == "-x" else cav[2] + wall / 2
    return Pos(x, u, z) * extrude(Plane.YZ * prof, amount=L / 2, both=True)


def _has(family, size):
    """True when the parts tables have this family in this size."""
    try:
        catalog.resolve({"family": family, "size": size})
        return True
    except Exception:
        return False


def _csk(size):
    """True when the parts tables have a countersunk screw of this size (else the lid snaps on)."""
    return _has("iso10642", size)


def _room(x, y):
    """The distance from (x, y) to the nearest part on the board's top (its courtyard), mm."""
    d = 1e9
    for k in BOARD["keep"]:
        if k[0] <= x <= k[2] and k[1] <= y <= k[3]:
            continue                                         # the mounting hole's own footprint
        dx, dy = max(k[0] - x, 0, x - k[2]), max(k[1] - y, 0, y - k[3])
        d = min(d, math.hypot(dx, dy))
    return d


def _free(x, y, r):
    """True when a circle of radius r at (x, y) clears every part on the board's top."""
    return all(x + r <= k[0] or x - r >= k[2] or y + r <= k[1] or y - r >= k[3] for k in BOARD["keep"])


class Design(FeatureDesign):
    title = @@TITLE@@
    summary = ("An enclosure made around a circuit board: rounded box, the board on its own mounting holes, openings at "
               "its connectors, buttons, LEDs and sensors, a flush lid with a lip.")
    solids = 2
    refine = False                    # the fit to the board is measured on these exact solids
    params = [
        Param("wall", "Wall", 2.2, 1.2, 5, 0.1, "mm", "form", "shell"),
        Param("floor", "Floor", 2.0, 1.2, 5, 0.1, "mm", "form", "shell"),
        Param("corner_r", "Corner radius", 4.0, 0.5, 15, 0.5, "mm", "form", "shell", "Outside corners, seen from above."),
        Param("edge_r", "Edge rounding", 1.0, 0, 3, 0.1, "mm", "form", "shell",
              "The box's bottom edge and the lid's top edge."),
        Param("clearance", "Board to wall", 1.0, 0.3, 6, 0.1, "mm", "interface", "cavity",
              "Gap between the board (and the parts on it) and the inner walls, each side."),
        Param("standoff_h", "Standoff height", @@STANDOFF_H@@, 2, 30, 0.5, "mm", "interface", "standoffs",
              "Space under the board. At least the insert pocket and the tallest part under the board."),
        Param("standoff_d", "Standoff diameter", @@STANDOFF_D@@, 4, 16, 0.1, "mm", "form", "standoffs"),
        Param("headroom", "Space over the tallest part", @@HEADROOM@@, 0, 30, 0.5, "mm", "interface", "cavity",
              "Between the tallest part on the board and the underside of the lid; chosen so every opening clears the lid's lip."),
        Param("lid_fix", "Lid fixing", @@LID_FIX@@, 0, 1, 1, "", "interface", "lid",
              "1: countersunk screws through the lid and the board's mounting holes into inserts; 0: the lid snaps on."),
        Param("lid_t", "Lid thickness", 2.0, 1.2, 6, 0.1, "mm", "form", "lid"),
        Param("lip_h", "Lid lip height", @@LIP_H@@, 0, 8, 0.5, "mm", "form", "lip", "Locates the lid inside the walls. 0 = none."),
        Param("lip_wall", "Lid lip wall", 1.6, 1.0, 3, 0.1, "mm", "form", "lip"),
        Param("lip_clearance", "Lip clearance / side", 0.25, 0, 0.8, 0.05, "mm", "interface", "lip"),
        Param("snap", "Snap ridge height", 0.5, 0.2, 1.0, 0.05, "mm", "interface", "lip",
              "How far the snap lid's ridges stand out of the lip (lid_fix = 0)."),
        Param("ledge", "Board ledge", 1.5, 0.8, 4, 0.1, "mm", "interface", "standoffs",
              "The rim the board rests on when it has no mounting holes."),
        Param("port_clearance", "Opening clearance / side", @@PORT_CLEARANCE@@, 0, 2, 0.05, "mm", "interface", "openings",
              "Added around each plug's envelope and each window."),
        Param("tab_d", "Button tab diameter", 8.0, 5, 14, 0.5, "mm", "form", "buttons",
              "The flexing tab in the lid over each button."),
        Param("tab_t", "Button tab thickness", 1.0, 0.6, 2, 0.1, "mm", "form", "buttons"),
        Param("press_gap", "Post to button gap", 0.3, 0, 1.5, 0.05, "mm", "interface", "buttons",
              "Between the end of each tab's post and the top of its button."),
        Param("vents", "Vent slots", 0, 0, 30, 1, "", "form", "vents", "Through the lid, over the board. 0 = none."),
        Param("vent_w", "Vent slot width", 2.0, 1, 6, 0.1, "mm", "form", "vents"),
    ]

    def setup(self, v):
        b, w, c = BOARD, v["wall"], v["clearance"]
        bx0, by0, bx1, by1 = b["parts_box"]
        cav = [bx0 - c, by0 - c, bx1 + c, by1 + c]                # inner walls
        out = [cav[0] - w, cav[1] - w, cav[2] + w, cav[3] + w]      # outer walls
        zb = v["floor"] + v["standoff_h"]
        zt = zb + b["thickness"]
        H = zt + b["top_h"] + v["headroom"]
        Y0 = 2 * out[1] - GAP                                       # the lid, turned over, prints beside the box
        screws = bool(BOARD["holes"]) and v["lid_fix"] >= 0.5 and all(_csk(h["screw"]) for h in BOARD["holes"])
        return {"cav": cav, "out": out, "zb": zb, "zt": zt, "H": H, "Y0": Y0, "screws": screws,
                "r_in": max(0.5, v["corner_r"] - w)}

    def to_print(self, v, shape):
        """The lid from its assembled place (on the box) to the print layout (outer face on the bed)."""
        g = self.ctx
        return Rot(180, 0, 0) * Pos(0, -g["Y0"], -(g["H"] + v["lid_t"])) * shape

    def profile(self, v, h, z=0.0):
        o = self.ctx["out"]
        return _rbox(o[0], o[1], o[2], o[3], h, v["corner_r"], z)

    @feature("Shell", role="structure")
    def shell(self, v, body):
        return _round_face(self.profile(v, self.ctx["H"]), min(v["edge_r"], v["corner_r"] - 0.3, v["floor"] - 0.2), top=False)

    @feature("Cavity", role="access")
    def cavity(self, v, body):
        g = self.ctx
        c = g["cav"]
        return body - _rbox(c[0], c[1], c[2], c[3], g["H"], g["r_in"], z=v["floor"])

    @feature("Standoffs", role="interface", doc="A column under each mounting hole; its insert is a standard part.")
    def standoffs(self, v, body):
        for h in BOARD["holes"]:
            body = body + Pos(h["x"], h["y"], v["floor"] - 0.01) * Cylinder(v["standoff_d"] / 2, v["standoff_h"] + 0.01, align=A)
        return body

    @feature("Board ledge", role="interface", doc="A board without mounting holes rests on a rim around the cavity.")
    def ledge(self, v, body):
        if BOARD["holes"]:
            return body
        g = self.ctx
        c, o = g["cav"], BOARD["outline_box"]
        h = g["zb"] - v["floor"] + 0.01
        ring = _rbox(c[0], c[1], c[2], c[3], h, g["r_in"], v["floor"] - 0.01) - \\
            _rbox(o[0] + v["ledge"], o[1] + v["ledge"], o[2] - v["ledge"], o[3] - v["ledge"], h + 1, 0.6, v["floor"] - 0.5)
        return body + ring

    @feature("Connector openings", role="access", doc="Each plug's envelope plus clearance, centred on its connector's face.")
    def openings(self, v, body):
        g = self.ctx
        for o in BOARD["openings"]:
            w, h = o["plug_w"] + 2 * v["port_clearance"], o["plug_h"] + 2 * v["port_clearance"]
            z = (g["zt"] + o["z_mid"]) if o["board_side"] == "top" else (g["zb"] - o["z_mid"])
            # a corner radius up to 3.4 x the clearance still passes the plug's rectangular envelope
            prof = RectangleRounded(w, h, max(0.05, min(1.0, 3.4 * v["port_clearance"], h / 2 - 0.05)))
            body = body - _wall_cut(o["side"], g["cav"], v["wall"], o["u"], z, prof, v["clearance"] + 3.0)
        return body

    @feature("Windows", role="access", doc="A window in the wall for each LED or sensor that looks out at the board's edge.")
    def windows(self, v, body):
        g = self.ctx
        for f in BOARD["faces"]:
            if f["looks"] == "up":
                continue
            w, h = f["w"] + 2 * v["port_clearance"], f["h"] + 2 * v["port_clearance"]
            prof = RectangleRounded(w, h, max(0.05, min(w, h) / 2 - 0.05)) if f["kind"] == "led" else \\
                RectangleRounded(w, h, max(0.05, min(0.8, min(w, h) / 2 - 0.05)))
            body = body - _wall_cut(f["looks"], g["cav"], v["wall"], f["u"], g["zt"] + f["z_mid"], prof, v["clearance"] + 3.0)
        return body

    @feature("Snap grooves", role="interface", doc="Grooves inside the walls that the snap lid's ridges click into.")
    def grooves(self, v, body):
        if self.ctx["screws"] or v["lip_h"] <= 0:
            return body
        for s in self.snaps(v, v["snap"] + 0.15):
            body = body - s
        return body

    def snaps(self, v, r):
        """One ridge (radius r) per wall, at the middle of the lip's outer face, assembled frame."""
        g = self.ctx
        c, cl = g["cav"], v["lip_clearance"]
        z = g["H"] - v["lip_h"] / 2
        cx, cy = (c[0] + c[2]) / 2, (c[1] + c[3]) / 2
        Lx, Ly = min(14.0, 0.4 * (c[2] - c[0])), min(14.0, 0.4 * (c[3] - c[1]))
        out = []
        for y in (c[1] + cl, c[3] - cl):
            out.append(Pos(cx, y, z) * Rot(0, 90, 0) * Cylinder(r, Lx))
        for x in (c[0] + cl, c[2] - cl):
            out.append(Pos(x, cy, z) * Rot(90, 0, 0) * Cylinder(r, Ly))
        return out

    @feature("Lid", role="structure")
    def lid(self, v, body):
        g = self.ctx
        top = _round_face(self.profile(v, v["lid_t"], z=g["H"]), min(v["edge_r"], v["lid_t"] - 0.4, v["corner_r"] - 0.3), top=True)
        return body + self.to_print(v, top)

    @feature("Lid lip", role="interface", doc="A ring under the lid that sits inside the walls; on a snap lid it carries the ridges.")
    def lip(self, v, body):
        if v["lip_h"] <= 0:
            return body
        g = self.ctx
        c, lw, cl = g["cav"], v["lip_wall"], v["lip_clearance"]
        z = g["H"] - v["lip_h"]
        ring = _rbox(c[0] + cl, c[1] + cl, c[2] - cl, c[3] - cl, v["lip_h"] + 0.01, max(0.5, g["r_in"] - cl), z) - \\
            _rbox(c[0] + cl + lw, c[1] + cl + lw, c[2] - cl - lw, c[3] - cl - lw, v["lip_h"] + 1, max(0.5, g["r_in"] - cl - lw), z - 0.5)
        if not g["screws"]:
            for s in self.snaps(v, v["snap"]):
                ring = ring + s
        return body + self.to_print(v, ring)

    @feature("Lid posts", role="interface",
             doc="Under the lid: a post down onto the board around each mounting hole (the screw passes through it), "
                 "or, for a board without holes, pins that hold it on its ledge.")
    def posts(self, v, body):
        g = self.ctx
        add = []
        if g["screws"]:
            for h in BOARD["holes"]:                      # as wide as the standoff, narrower where a part stands close
                r = max(parts.CLEARANCE[h["screw"]][1] / 2 + 1.2, min(v["standoff_d"] / 2, _room(h["x"], h["y"]) - 0.3))
                add.append(Pos(h["x"], h["y"], g["zt"]) * Cylinder(r, g["H"] - g["zt"] + 0.01, align=A))
        elif not BOARD["holes"]:
            o, k = BOARD["outline_box"], v["ledge"] + 0.5
            for x, y in ((o[0] + k, o[1] + k), (o[2] - k, o[1] + k), (o[0] + k, o[3] - k), (o[2] - k, o[3] - k)):
                if _free(x, y, 1.5):
                    add.append(Pos(x, y, g["zt"] + 0.1) * Cylinder(1.5, g["H"] - g["zt"] - 0.09, align=A))
        for s in add:
            body = body + self.to_print(v, s)
        return body

    @feature("Buttons, lights and displays", role="access",
             doc="Through the lid: a press tab with a post over each button, a hole over each LED, a window over each "
                 "display or sensor that faces up.")
    def lid_access(self, v, body):
        g = self.ctx
        H, t = g["H"], v["lid_t"]
        cuts, adds = [], []
        for f in BOARD["faces"]:
            if f["looks"] != "up":
                continue
            x, y = f["x"], f["y"]
            if f["kind"] == "button":
                top = g["zt"] + (f["height"] or 0.0) + v["press_gap"]
                near = [math.hypot(o["x"] - x, o["y"] - y) for o in BOARD["faces"]
                        if o is not f and o["looks"] == "up" and o["kind"] == "button"]
                R = max(2.0, min([v["tab_d"] / 2] + [dd / 2 - 1.3 for dd in near]))      # neighbouring tabs never meet
                if f["height"] is None or top > H - 0.8:            # a tall actuator, or unknown: it comes through a hole
                    cuts.append(Pos(x, y, H - 1) * Cylinder(2.2, t + 2, align=A))
                    continue
                cuts.append(Pos(x, y, H - 0.01) * Cylinder(R + 1.6, t - v["tab_t"] + 0.01, align=A))   # thinned from below
                ring = Pos(x, y, H - 1) * (Cylinder(R + 0.7, t + 2, align=A) - Cylinder(R, t + 3, align=A))
                ring = ring - Pos(x + R - 1.0, y, H - 2) * Box(3.0, 3.0, t + 4, align=(Align.MIN, Align.CENTER, Align.MIN))
                cuts.append(ring)                                    # a C-shaped slot: the tab hinges on the bridge
                L = H + t - v["tab_t"] - top + 0.5 * v["tab_t"]
                adds.append(Pos(x, y, top) * Cylinder(min(R - 0.5, max(1.6, L / 12)), L, align=A))   # a long post is stiffer
            elif f["kind"] in ("sound", "air"):            # a grid of small holes over a buzzer, a microphone, an air sensor
                (x0, y0), (x1, y1) = f["bbox"]
                n = max(3, int((min(x1 - x0, y1 - y0) - 1.0) // 2.5))      # at least a 3 x 3 grid: air gets in
                for i in range(n):
                    for j in range(n):
                        cx, cy = x - (n - 1) * 1.25 + 2.5 * i, y - (n - 1) * 1.25 + 2.5 * j
                        cuts.append(Pos(cx, cy, H - 1) * Cylinder(0.75, t + 2, align=A))
            elif isinstance(f["size"], (int, float)):
                cuts.append(Pos(x, y, H - 1) * Cylinder(f["size"] / 2 + v["port_clearance"] / 2, t + 2, align=A))
            else:
                w, d = f["size"]
                cuts.append(Pos(x, y, H - 1) * extrude(RectangleRounded(w + v["port_clearance"], d + v["port_clearance"], 0.6), amount=t + 2))
        for s in cuts:
            body = body - self.to_print(v, s)
        for s in adds:
            body = body + self.to_print(v, s)
        return body

    @feature("Vents", role="access")
    def vents(self, v, body):
        n = int(round(v["vents"]))
        if n <= 0:
            return body
        g = self.ctx
        c = g["cav"]
        m = v["lip_wall"] + v["lip_clearance"] + 3
        L = (c[3] - c[1]) - 2 * m
        if L < v["vent_w"] * 2:
            return body
        pat = patterns.slot_array(v["vent_w"], min(L, 60.0), count=n, web=1.2 * v["vent_w"], depth=v["lid_t"] + 0.4)
        cut = Pos((c[0] + c[2]) / 2, (c[1] + c[3]) / 2, g["H"] + v["lid_t"] + 0.1) * pat.shape
        return body - self.to_print(v, cut)

    def screw_length(self, v, size):
        """(length, tip) of the stock countersunk screw through lid, post and board into the insert: the shortest
        that engages 0.8 of the insert; tip is how far it reaches under the board. None when the standoff and the
        floor cannot take the tip."""
        g = self.setup(v)
        n = parts.heat_insert(size)["insert_length"]
        stack = v["lid_t"] + (g["H"] - g["zt"]) + BOARD["thickness"]
        try:
            L = parts.screw_length(size, stack + 0.8 * n, stack + 0.8 * n + 20, head="countersunk")
        except RecipeError:
            return None
        tip = L - stack
        return (L, tip) if tip <= v["standoff_h"] + v["floor"] - 0.8 else None

    def std_parts(self, v):
        """Standard parts from Form Studio's tables (form.catalog), placed from the values so they follow every change:
        a heat-set insert in each standoff and, for a screwed lid, a countersunk screw through the lid, its post and the
        board's hole into that insert (cut as a countersunk clearance hole through lid and post). For a snap lid on a
        board with holes, the board is screwed down with button head screws instead. The lid prints turned over beside
        the box, so a point at (x, y) on the box is at (x, Y0 - y) on the plate, the lid's outer face on the bed."""
        g = self.setup(v)
        out = []

        def add(spec, at, normal, depth, cut=True):
            out.append({"id": f"board_std_{len(out) + 1}", "spec": catalog.resolve(spec), "at": tuple(float(x) for x in at),
                        "normal": tuple(float(x) for x in normal), "depth": float(depth), "qty": 1, "cut": cut, "snap": "given"})
        t = BOARD["thickness"]
        for h in BOARD["holes"]:
            add({"family": "heat_insert", "size": h["screw"]}, (h["x"], h["y"], g["zb"]), (0, 0, 1), v["standoff_h"] + v["floor"])
        for h in BOARD["holes"]:
            if g["screws"]:
                Lt = self.screw_length(v, h["screw"])
                if Lt is None:
                    continue                                 # constraints() says why
                add({"family": "iso10642", "size": h["screw"], "length": Lt[0]}, (h["x"], g["Y0"] - h["y"], 0.0), (0, 0, -1),
                    v["lid_t"] + g["H"] - g["zt"])
            else:
                n = parts.heat_insert(h["screw"])["insert_length"]
                fam = "iso7380" if _has("iso7380", h["screw"]) else "iso4762"     # button head, else socket head
                L = parts.screw_length(h["screw"], t + 0.8 * n, t + n + 1.0, head="button" if fam == "iso7380" else "socket")
                add({"family": fam, "size": h["screw"], "length": L, "recess": "no"}, (h["x"], h["y"], g["zt"]), (0, 0, 1), t, cut=False)
        return out

    @feature("Inserts and screws", role="interface", doc="Insert pockets in the standoffs; countersunk screw holes through the lid and its posts.")
    def inserts(self, v, body):
        for q in self.std_parts(v):
            body = placement.apply(body, q)
        g = self.ctx
        if g["screws"]:                                      # room under each insert for the screw's tip
            for h in BOARD["holes"]:
                Lt = self.screw_length(v, h["screw"])
                if Lt:
                    d = parts.CLEARANCE[h["screw"]][1]           # ISO 273 normal clearance
                    body = body - Pos(h["x"], h["y"], g["zb"] - Lt[1] - 0.5) * Cylinder(d / 2, Lt[1] + 0.5, align=A)
        return body

    def board_layout(self, v):
        """Where the board and the lid are, for the fit checks (form/board/fit.py), the placer and the app."""
        g = self.setup(v)
        return {"board_z": g["zb"], "board_top": g["zt"], "H": g["H"], "cavity": g["cav"], "outer": g["out"],
                "lugs": [], "lid_move": [0.0, g["Y0"], g["H"] + v["lid_t"]], "lid_rotate": [180.0, 0.0, 0.0],
                "split_y": g["Y0"] / 2, "lid_t": v["lid_t"], "wall": v["wall"], "lid_fix": "screws" if g["screws"] else "snap",
                "board_sha256": BOARD["sha256"], "board_origin": BOARD["origin"]}

    def constraints(self, v):
        out = []
        g = self.setup(v)
        for h in BOARD["holes"]:
            pocket = parts.heat_insert_pocket(h["screw"])
            if v["standoff_h"] + v["floor"] < pocket["depth"] + 0.8:
                out.append(RecipeError(f"The {h['screw']} insert pocket ({pocket['depth']:.1f} mm) does not fit in the standoff and floor",
                                       "standoffs", "Raise the standoffs or thicken the floor.", ["standoff_h", "floor"]))
                break
            if v["standoff_d"] < pocket["boss_min_d"] - 1e-9:
                out.append(RecipeError(f"Standoff Ø{v['standoff_d']:g} leaves under {pocket['min_wall']:g} mm around the {h['screw']} insert",
                                       "standoffs", f"Use at least {pocket['boss_min_d']:.1f} mm.", ["standoff_d"]))
                break
            if g["screws"] and self.screw_length(v, h["screw"]) is None:
                out.append(RecipeError(f"No stock {h['screw']} countersunk screw reaches from the lid through the board into the insert",
                                       "posts", "Change the headroom or the lid thickness, or snap the lid on (lid_fix = 0).",
                                       ["headroom", "lid_t", "lid_fix"]))
                break
        if BOARD["bottom_h"] and v["standoff_h"] < BOARD["bottom_h"] + 0.5:
            out.append(RecipeError(f"Parts under the board stand {BOARD['bottom_h']:g} mm; the standoffs are {v['standoff_h']:g} mm",
                                   "standoffs", "Raise the standoffs.", ["standoff_h"]))
        if not g["screws"] and v["lip_h"] < 2 * v["snap"] + 1.0:
            out.append(RecipeError(f"A {v['lip_h']:g} mm lip is too short for the snap ridges", "lip",
                                   "Make the lip taller, or screw the lid down (lid_fix = 1).", ["lip_h", "snap", "lid_fix"]))
        top_ok = g["H"] - (v["lip_h"] + 0.5 if v["lip_h"] else 0)
        for o in BOARD["openings"]:
            h = o["plug_h"] + 2 * v["port_clearance"]
            z = (g["zt"] + o["z_mid"]) if o["board_side"] == "top" else (g["zb"] - o["z_mid"])
            if z - h / 2 < v["floor"] + 0.6:
                out.append(RecipeError(f"The opening for {o['ref']} runs into the floor", "openings",
                                       "Raise the standoffs.", ["standoff_h"]))
            if z + h / 2 > top_ok:
                out.append(RecipeError(f"The opening for {o['ref']} runs into the lid's lip", "openings",
                                       "Add headroom, or lower the lip.", ["headroom", "lip_h"]))
        for f in BOARD["faces"]:
            if f["looks"] != "up" and g["zt"] + f["z_mid"] + f["h"] / 2 + v["port_clearance"] > top_ok:
                out.append(RecipeError(f"The window for {f['ref']} runs into the lid's lip", "windows",
                                       "Add headroom, or lower the lip.", ["headroom", "lip_h"]))
        return out

    def assembly(self, v):
        g = self.setup(v)
        lay = self.board_layout(v)
        c = g["cav"]
        cx, wy = (c[0] + c[2]) / 2, c[1] - v["wall"] / 2           # a point in the front wall, and over it in the lid
        return Assembly(
            parts=[Part("box", "Box", (cx, wy, v["floor"] / 2),
                        note="Press the inserts into the standoffs, then lay the board on them." if BOARD["holes"]
                        else "Lay the board on its ledge."),
                   Part("lid", "Lid", (cx, g["Y0"] - wy, v["lid_t"] / 2),
                        move=tuple(lay["lid_move"]), rotate=tuple(lay["lid_rotate"]), explode=(0, 0, v["lip_h"] + 25),
                        note=("Put the lid on, its lip inside the walls, and screw it down through the board."
                              if g["screws"] else "Press the lid on until its ridges click into the walls."))],
            hardware=self.bought(v))

    def bought(self, v):
        """The inserts and screws as purchased hardware (their standard designations), for the parts list."""
        import dataclasses
        return [dataclasses.replace(h, note="For the board enclosure: " + (
            "press it into its pocket." if "insert" in h.name.lower() else "screw it into its insert."))
            for h in placement.hardware(self.std_parts(v))]
'''


def _headroom(b: dict, standoff_h: float, floor: float) -> float:
    """The headroom that lets every opening and window pass under the lid's lip (with the default lip), at least 2 mm."""
    need = 2.0
    zb = floor + standoff_h
    zt = zb + b["thickness"]
    for o in b["openings"]:
        if o["board_side"] == "top":
            top = zt + o["z_mid"] + o["plug_h"] / 2 + PORT_CLEARANCE
            need = max(need, top + LIP_H + 0.5 + 0.2 - zt - b["top_h"])
    for f in b["faces"]:
        if f["looks"] != "up":
            top = zt + f["z_mid"] + f["h"] / 2 + PORT_CLEARANCE
            need = max(need, top + LIP_H + 0.5 + 0.2 - zt - b["top_h"])
    return math.ceil(need * 2) / 2


def source(board: dict, name: str = "", lid_screw: float = 3.0) -> tuple[str, dict]:
    """The design source of an enclosure for this board, and the defaults it was written with. lid_screw is kept for
    callers of the earlier layout: the lid is now screwed through the board's own holes (their screw size) or snaps on."""
    from .. import parts
    b = board_constant(board)
    pockets = [parts.heat_insert_pocket(h["screw"]) for h in b["holes"]] or [parts.heat_insert_pocket("M3")]
    floor = 2.0
    standoff_h = max(5.0, max(p["depth"] for p in pockets) + 0.8 - floor, (b["bottom_h"] or 0) + 1.0)
    standoff_h = math.ceil(standoff_h * 2) / 2
    standoff_d = math.ceil((max(p["boss_min_d"] for p in pockets) + 0.6) * 10) / 10
    headroom = _headroom(b, standoff_h, floor)
    lid_fix = 1 if b["holes"] else 0
    from .. import catalog
    for h in b["holes"]:                    # the countersunk screw through the lid: the standoff takes its tip
        try:
            catalog.resolve({"family": "iso10642", "size": h["screw"]})
        except Exception:                   # noqa: BLE001 - no countersunk screw of this size in the tables: snap lid
            lid_fix = 0
            break
        n = parts.heat_insert(h["screw"])["insert_length"]
        stack = 2.0 + b["top_h"] + headroom + b["thickness"]
        try:
            L = parts.screw_length(h["screw"], stack + 0.8 * n, stack + 0.8 * n + 20, head="countersunk")
            standoff_h = max(standoff_h, math.ceil((L - stack + 0.8 - floor) * 2) / 2)
        except Exception:                   # noqa: BLE001 - no stock screw is that long (tall parts): the board is
            lid_fix = 0                     # screwed to its standoffs and the lid snaps on
    subs = {"@@FILE@@": b["file"], "@@SHA@@": b["sha256"], "@@BOARD@@": pprint.pformat(b, width=110, sort_dicts=False),
            "@@GAP@@": repr(GAP), "@@TITLE@@": repr(name or f"Enclosure for {b['file']}"),
            "@@STANDOFF_H@@": repr(standoff_h), "@@STANDOFF_D@@": repr(standoff_d), "@@HEADROOM@@": repr(headroom),
            "@@LID_FIX@@": repr(lid_fix), "@@LIP_H@@": repr(LIP_H), "@@PORT_CLEARANCE@@": repr(PORT_CLEARANCE)}
    text = TEMPLATE
    for k, val in subs.items():
        text = text.replace(k, val)
    return text, {"standoff_h": standoff_h, "standoff_d": standoff_d, "headroom": headroom, "floor": floor, "lid_fix": lid_fix}


def layout(b: dict, v: dict) -> dict:
    """board_layout() of the generated design, computed here without the kernel (the same arithmetic as setup())."""
    w, c = v["wall"], v["clearance"]
    bx0, by0, bx1, by1 = b["parts_box"]
    cav = [bx0 - c, by0 - c, bx1 + c, by1 + c]
    out = [cav[0] - w, cav[1] - w, cav[2] + w, cav[3] + w]
    zb = v["floor"] + v["standoff_h"]
    zt = zb + b["thickness"]
    H = zt + b["top_h"] + v["headroom"]
    Y0 = 2 * out[1] - GAP
    return {"board_z": zb, "board_top": zt, "H": H, "cavity": cav, "outer": out, "lugs": [], "Y0": Y0,
            "lid_move": [0.0, Y0, H + v["lid_t"]], "lid_rotate": [180.0, 0.0, 0.0]}
