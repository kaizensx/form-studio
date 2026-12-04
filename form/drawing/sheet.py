"""Compose a sheet: views placed by the projection method, the scale chosen for the sheet, dimensions placed so
that nothing overlaps, annotations, the border and the ISO 7200 title block. Pure Python (no OCCT): it reads what
the kernel measured and projected.

    sc = compose(raw, plan, annotations, title, sheet="A3", projection="first", theme="night")

Placement is a layout algorithm, not offsets:

- Linear dimensions of a view side are interval-packed into tiers (shortest nearest the part, ISO 129-1): a
  dimension takes the lowest tier where its line and its text clear every dimension already there, and where its
  extension lines do not cut through a nearer dimension's text. Text that does not fit between the arrows goes
  outside, on the side with room. Baseline dimensions nest; chain dimensions share a tier end to end.
- Leaders (diameters seen as circles, radii) and annotation frames search angles and distances for the first spot
  where the text box clears every text, frame, view and the title block.
- The scale is the largest ISO 5455 scale at which the arranged views, with their dimensions, fit the drawing area.
- overlaps(sheet) checks the result: every text and frame box against every other, the views and the title block.
"""
from __future__ import annotations

import math

import numpy as np

from . import gdt as G
from . import scene as S
from . import standards as STD
from . import views as V

GAP = 1.0          # extension line gap from the part (mm on the sheet)
OVER = 2.0         # extension line past the dimension line
TIER0 = 9.0        # first dimension line from the view
TIER = 8.0         # between dimension lines
TH = STD.TEXT_H["dimension"]
CIRCLE_VIEW = {"z": "top", "y": "front", "x": "right"}


def fmt(v: float, decimals: int = 3) -> str:
    """A size as the drawing writes it: rounded half up to `decimals` places, trailing zeros left off (ISO 129-1).
    The value is first cleaned of floating-point noise (12.000000000004 is 12) so that rounding never acts on it."""
    from decimal import ROUND_HALF_UP, Decimal
    v = round(float(v), 9)
    q = Decimal(repr(v)).quantize(Decimal(1).scaleb(-int(decimals)), rounding=ROUND_HALF_UP)
    s = format(q, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def decimals_for(general: str = "m") -> int:
    """The drawing's precision rule for a size under the general tolerance (ISO 2768-1): written to 0.01 mm for the
    fine and medium classes (their smallest deviation is ±0.05 / ±0.1 mm), to 0.1 mm for coarse and very coarse
    (±0.2 mm and more). A size with a stated fit keeps 0.001 mm, as its limits are written in micrometres."""
    return 1 if str(general or "m")[:1] in ("c", "v") else 2


def _axis_vec(ax):
    return V.AXES[ax]


# ── a view on the sheet ────────────────────────────────────────────────────

class View:
    def __init__(self, name, raw, scale, label="", kind="view"):
        self.name, self.raw, self.s, self.label, self.kind = name, raw, scale, label, kind
        self.origin = np.zeros(2)
        self.dims, self.notes = [], []

    @property
    def geom_box(self):            # in local sheet mm (origin = projected model origin)
        b = self.raw["box"]
        return [b[0] * self.s, b[1] * self.s, b[2] * self.s, b[3] * self.s]

    def p(self, xy):               # local model 2D -> sheet
        return (self.origin[0] + xy[0] * self.s, self.origin[1] + xy[1] * self.s)

    def at3(self, p3):
        return self.p(V.to2d(p3, self.basis_view()))

    def basis_view(self):
        if self.kind == "detail":
            return self.host.basis_view()
        if self.kind == "section":
            pl = self.raw["plane"]
            return (tuple(pl["normal"]), tuple(pl["right"]))
        return self.name

    def edges(self) -> list:
        out = []
        for e in self.raw["edges"]:
            layer = e["layer"]
            if e["kind"] == "line":
                out.append(S.line(self.p(e["a"]), self.p(e["b"]), layer))
            elif e["kind"] == "circle":
                out.append(S.circle(self.p(e["c"]), e["r"] * self.s, layer))
            elif e["kind"] == "arc":
                out.append(S.arc(self.p(e["c"]), e["r"] * self.s, e["a0"], e["a1"], layer))
            else:
                out.append(S.polyline([self.p(q) for q in e["pts"]], layer))
        return out

    def box(self):
        b = self.geom_box
        return [b[0] + self.origin[0], b[1] + self.origin[1], b[2] + self.origin[0], b[3] + self.origin[1]]


def _dir2(view: View, ax: str):
    """Which sheet direction a model axis runs in this view: ("h" | "v", sign) or None when along the view."""
    d, x, y = V.basis(view.basis_view())
    u = _axis_vec(ax)
    if abs(float(u @ x)) > 0.99:
        return "h", float(np.sign(u @ x))
    if abs(float(u @ y)) > 0.99:
        return "v", float(np.sign(u @ y))
    return None


# ── dimensions ─────────────────────────────────────────────────────────────

class Dim:
    """One dimension in one view: two sheet points on the part and an orientation, or a leader."""

    def __init__(self, spec, view, orient, p0=None, p1=None, text="", side=None):
        self.spec, self.view, self.orient, self.p0, self.p1, self.text, self.side = spec, view, orient, p0, p1, text, side
        self.tier = None
        self.nodes, self.text_boxes, self.line_boxes = [], [], []

    @property
    def span(self):
        k = 0 if self.orient == "h" else 1
        a, b = sorted((self.p0[k], self.p1[k]))
        return a, b


def label(spec: dict, fits: dict) -> str:
    """The text of a dimension, to the drawing's precision (spec["_decimals"], decimals_for; 3 without one): the
    true size stays in the dimension's meta and in the report."""
    v = spec["value"]
    f = fits.get(spec["id"]) or (fits.get(spec.get("param")) if spec.get("param") else None)
    n = 3 if f else spec.get("_decimals", 3)
    inch = spec.get("_units") == "inch"
    if inch:                                 # a size in inches: the value converted, three places (ASME Y14.5)
        v, n = v / 25.4, max(3, n)
    th = spec.get("_thread")
    if spec["kind"] == "diameter" and th:
        # a tapped hole: the thread it is made for, its depth and the drill (ISO 6410-1 simplified), not the
        # tap-drill diameter alone, which reads as a plain hole
        t = th["size"] + (f"×{th['pitch']:g}" if th.get("pitch") and th.get("fine") else "")
        if th.get("depth"):
            t += f", drill Ø{fmt(v, n)} depth {fmt(th['depth'] / (25.4 if inch else 1), n)}"
        else:
            t += f" thru (drill Ø{fmt(v, n)})"
        if spec.get("count", 1) > 1:
            t = f"{spec['count']}× {t}"
    elif spec["kind"] == "diameter":
        t = f"Ø{fmt(v, n)}"
        if spec.get("count", 1) > 1:
            t = f"{spec['count']}× {t}"
    elif spec["kind"] == "radius":
        t = f"R{fmt(v, n)}"
        if spec.get("count", 1) > 1:
            t = f"{spec['count']}× {t}"
    else:
        t = fmt(v, n)
    if spec.get("basic"):                    # theoretically exact: boxed when drawn, never toleranced
        return t
    if f:
        t += f" {f['class']} ({_dev(f['upper_um'])}/{_dev(f['lower_um'])})"
    elif spec.get("_tol"):                   # a tolerance stated for this one size
        lo, hi = spec["_tol"]
        k = 25.4 if inch else 1.0
        if abs(hi + lo) < 1e-9:
            t += f" ±{fmt(hi / k, max(n, 3))}"
        else:
            t += f" ({hi / k:+.{max(n, 3)}f}/{lo / k:+.{max(n, 3)}f})"
    return t


def _dev(um) -> str:
    if um == 0:
        return "0"
    return f"{um / 1000:+.3f}".rstrip("0")


def _place_linear(dims: list[Dim], vbox, occupied_texts: list):
    """Interval packing of one side's linear dimensions into tiers (see the module docstring)."""
    side = dims[0].side
    horiz = side in ("bottom", "top")
    sign = -1 if side in ("bottom", "left") else 1
    edge = (vbox[1] if side == "bottom" else vbox[3]) if horiz else (vbox[0] if side == "left" else vbox[2])
    dims.sort(key=lambda d: (d.span[1] - d.span[0], d.span[0]))
    # every extension line of this side is known before any is placed: a text never sits on one
    ext = sorted({round(x, 3) for d in dims for x in d.span})
    tiers: list[list] = []                 # per tier: [(lo, hi, text_lo, text_hi, where)]

    def clear(t0, t1):
        return not any(t0 - 0.6 < x < t1 + 0.6 for x in ext)

    for d in dims:
        lo, hi = d.span
        tw = S.text_width(d.text, TH)
        options = []
        if tw + 7.0 <= hi - lo:
            for f in (0.5, 0.35, 0.65, 0.25, 0.75, 0.15, 0.85):
                tc = lo + (hi - lo) * f
                if tc - tw / 2 >= lo + 3.0 and tc + tw / 2 <= hi - 3.0 and clear(tc - tw / 2, tc + tw / 2):
                    options.append((lo, hi, tc, "in"))
                    break
        for k in range(0, 6):
            tc = hi + 2.5 + tw / 2 + 4.0 * k
            if clear(tc - tw / 2, tc + tw / 2):
                options.append((lo, tc + tw / 2 + 1.0, tc, "after"))
                break
        for k in range(0, 6):
            tc = lo - 2.5 - tw / 2 - 4.0 * k
            if clear(tc - tw / 2, tc + tw / 2):
                options.append((tc - tw / 2 - 1.0, hi, tc, "before"))
                break
        if not options:
            options = [(lo, hi + tw + 4.0, hi + 2.5 + tw / 2, "after")]
        placed = False

        def text_free(t, tc):
            """The text at tier t clears every text already on the sheet (a cutting plane's letters, the dimensions
            of the other sides and views) and every view."""
            off = edge + sign * (TIER0 + TIER * t)
            tx = S.text((tc, off + 1.0), d.text, TH, "middle", "baseline", 0) if horiz else \
                S.text((off - 1.0, tc), d.text, TH, "middle", "baseline", 90)
            box = S.text_box(tx, 0.3)
            return not any(S.overlap(box, o, 0.0) for o in occupied_texts)
        for strict, avoid in ((True, True), (False, True), (False, False)):
            for t in range(0, 40):
                for (a, b, tc, where) in options:
                    ok = t >= len(tiers) or all(b + 1.0 <= x0 or a >= x1 + 1.0 or
                                                ((abs(a - x1) < 1e-6 or abs(b - x0) < 1e-6) and where == "in" and w2 == "in")
                                                for (x0, x1, _t0, _t1, w2) in tiers[t])
                    if ok and strict:     # extension lines of this one must not cut nearer texts
                        for tt in range(min(t, len(tiers))):
                            for (_x0, _x1, t0, t1, _w) in tiers[tt]:
                                if t0 - 0.5 < lo < t1 + 0.5 or t0 - 0.5 < hi < t1 + 0.5:
                                    ok = False
                    if ok and avoid and occupied_texts and not text_free(t, tc):
                        ok = False
                    if ok:
                        while len(tiers) <= t:
                            tiers.append([])
                        tiers[t].append((a, b, tc - tw / 2, tc + tw / 2, where))
                        d.tier, d.text_center, d.where = t, tc, where
                        placed = True
                        break
                if placed:
                    break
            if placed:
                break
        off = edge + sign * (TIER0 + TIER * d.tier)
        d.line_at = off
        _draw_linear(d, horiz, sign)


def _draw_linear(d: Dim, horiz: bool, sign: float):
    lay = "dimension"
    off = d.line_at
    nodes = []
    if horiz:
        for p in (d.p0, d.p1):
            y0 = p[1] + sign * GAP
            nodes.append(S.line((p[0], y0), (p[0], off + sign * OVER), lay))
        a, b = d.span
        nodes.append(S.line((a, off), (b, off), lay))
        if d.where == "in":
            nodes += [S.arrow((a, off), (b, off)), S.arrow((b, off), (a, off))]
        else:   # arrows outside pointing in, line extended under the text
            nodes += [S.arrow((a, off), (a - 5, off)), S.arrow((b, off), (b + 5, off))]
            ext = (b, d.text_center + S.text_width(d.text, TH) / 2) if d.where == "after" else \
                (d.text_center - S.text_width(d.text, TH) / 2, a)
            nodes.append(S.line((min(ext[0], a - 4) if d.where == "before" else b, off),
                                (ext[1] if d.where == "after" else a, off), lay))
        t = S.text((d.text_center, off + 1.0), d.text, TH, "middle", "baseline", 0, lay)
        d.line_boxes.append([a, off - 0.3, b, off + 0.3])
    else:
        for p in (d.p0, d.p1):
            x0 = p[0] + sign * GAP
            nodes.append(S.line((x0, p[1]), (off + sign * OVER, p[1]), lay))
        a, b = d.span
        nodes.append(S.line((off, a), (off, b), lay))
        if d.where == "in":
            nodes += [S.arrow((off, a), (off, b)), S.arrow((off, b), (off, a))]
        else:
            nodes += [S.arrow((off, a), (off, a - 5)), S.arrow((off, b), (off, b + 5))]
            if d.where == "after":
                nodes.append(S.line((off, b), (off, d.text_center + S.text_width(d.text, TH) / 2), lay))
            else:
                nodes.append(S.line((off, d.text_center - S.text_width(d.text, TH) / 2), (off, a), lay))
        t = S.text((off - 1.0, d.text_center), d.text, TH, "middle", "baseline", 90, lay)
        d.line_boxes.append([off - 0.3, a, off + 0.3, b])
    nodes.append(t)
    if d.spec.get("basic"):                  # a basic dimension: its value in a box (ISO 1101, ASME Y14.5)
        b = S.text_box(t, 0.8)
        nodes.append(S.polyline([(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])], lay, closed=True))
    # replaced, not appended: margins() lays each side out once with the view at the sheet origin, and a box left
    # from that pass sits at the model's own coordinates; for a part not centred on the origin those stale boxes
    # collided with each other and the scale search fell through to the smallest scale (1:200)
    d.text_boxes = [S.text_box(t, 1.2 if d.spec.get("basic") else 0.4)]
    d.nodes = nodes
    # every drawn line (extensions, the line under text set outside) keeps frames and symbols away
    d.line_boxes = [S.bbox(n) for n in nodes if n["kind"] == "line"]


def seg_hits(p, q, box, pad=0.0) -> bool:
    """Does the segment p-q pass through the box (Liang-Barsky clipping)?"""
    x0, y0, x1, y1 = box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, p[0] - x0), (dx, x1 - p[0]), (-dy, p[1] - y0), (dy, y1 - p[1])):
        if abs(pp) < 1e-12:
            if qq < 0:
                return False
            continue
        t = qq / pp
        if pp < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def free_spot(w, h, anchor, occupied, region, start=8.0, step=3.0, avoid=(), foot=None, texts=()) -> tuple | None:
    """The nearest place for a w x h box (lower-left corner returned) around `anchor` that clears `occupied`
    boxes, stays inside `region` and keeps out of `avoid` (view boxes); with `foot`, the leader from the box to
    the foot crosses none of `texts`."""
    for k in range(0, 60):
        rad = start + step * k
        n = 16 + 4 * k
        for i in range(n):
            ang = 2 * math.pi * i / n + math.pi / 4
            cx, cy = anchor[0] + rad * math.cos(ang), anchor[1] + rad * math.sin(ang)
            box = [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]
            if box[0] < region[0] or box[1] < region[1] or box[2] > region[2] or box[3] > region[3]:
                continue
            if any(S.overlap(box, o, 0.8) for o in occupied) or any(S.overlap(box, a, 0.8) for a in avoid):
                continue
            if foot is not None:
                near = (min(max(foot[0], box[0]), box[2]), min(max(foot[1], box[1]), box[3]))
                if any(seg_hits(near, foot, t, 0.3) for t in texts):
                    continue
            return box[0], box[1]
    return None


def _leader(d: Dim, center, rad, occupied, region, avoid, texts=None, angles=None):
    """A diameter or radius leader: from the circle along a radial line, a short shoulder, the text beside it."""
    tw = S.text_width(d.text, TH)
    best = None
    for ang in angles or (45, 135, 315, 225, 30, 150, 330, 210, 60, 120, 300, 240):
        a = math.radians(ang)
        ux, uy = math.cos(a), math.sin(a)
        own = next((v for v in avoid if v[0] - 1e-6 <= center[0] <= v[2] + 1e-6 and v[1] - 1e-6 <= center[1] <= v[3] + 1e-6), None)
        t_exit = 0.0
        if own is not None:                       # how far along this ray the view's box ends
            tx = ((own[2] - center[0]) / ux if ux > 1e-9 else (own[0] - center[0]) / ux if ux < -1e-9 else 1e9)
            ty = ((own[3] - center[1]) / uy if uy > 1e-9 else (own[1] - center[1]) / uy if uy < -1e-9 else 1e9)
            t_exit = max(0.0, min(tx, ty) - rad)
        for L in [x for x in (6, 10, 14) if x > t_exit] + [t_exit + k for k in (4, 7, 10, 14, 19, 25, 32)]:
            ex, ey = center[0] + ux * (rad + L), center[1] + uy * (rad + L)
            right = ux >= 0
            sx = ex + (4 if right else -4)
            tb = [sx, ey + 0.6, sx + tw, ey + 0.6 + TH * 1.25] if right else [sx - tw, ey + 0.6, sx, ey + 0.6 + TH * 1.25]
            if tb[0] < region[0] or tb[2] > region[2] or tb[1] < region[1] or tb[3] > region[3]:
                continue
            if any(S.overlap(tb, o, 0.6) for o in occupied) or any(S.overlap(tb, v, 0.6) for v in avoid):
                continue
            tip0 = (center[0] + ux * rad, center[1] + uy * rad)
            tx_only = occupied if texts is None else texts      # a leader may cross a dimension line, never a text
            if any(seg_hits(tip0, (ex, ey), o, 0.4) for o in tx_only) or \
                    any(seg_hits((ex, ey), (sx + (tw if right else -tw), ey), o, 0.4) for o in tx_only):
                continue
            best = (ux, uy, ex, ey, sx, right, tb)
            break
        if best:
            break
    if best is None:
        return False
    ux, uy, ex, ey, sx, right, tb = best
    tip = (center[0] + ux * rad, center[1] + uy * rad)
    nodes = [S.line(tip, (ex, ey), "dimension"), S.line((ex, ey), (sx + (tw if right else -tw), ey), "dimension"),
             S.arrow(tip, (ex, ey))]
    t = S.text(((sx + tw / 2) if right else (sx - tw / 2), ey + 1.0), d.text, TH, "middle", "baseline", 0, "dimension")
    nodes.append(t)
    d.nodes = nodes
    d.text_boxes = [S.text_box(t, 1.2 if d.spec.get("basic") else 0.4)]
    d.line_boxes = [[min(tip[0], ex), min(tip[1], ey), max(tip[0], ex), max(tip[1], ey)]]
    return True


# ── assembling the dimensions of the views ─────────────────────────────────

def _project_box3(view: View, box3) -> list:
    pts = [view.at3((x, y, z)) for x in (box3[0], box3[3]) for y in (box3[1], box3[4]) for z in (box3[2], box3[5])]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return [min(xs), min(ys), max(xs), max(ys)]


def _linear_dim(spec, view: View, fits, sides) -> Dim | None:
    od = _dir2(view, spec["axis"])
    if od is None:
        return None
    orient, sgn = od
    u = _axis_vec(spec["axis"])
    vb = view.box()
    side = sides[orient]
    pts = []
    for at in (spec["from"], spec["to"]):
        q = view.at3(tuple(u * at))
        k = 0 if orient == "h" else 1
        coord = q[k]
        # where the extension line starts: the part's edge on that level, nearest the dimension side
        if spec["kind"] in ("location", "pitch") and spec.get("of"):
            other = None
            for c in spec.get("_cyls", []):
                cq = view.at3(tuple(c["at"]))
                if abs(cq[k] - coord) < 1e-6 * max(1, abs(coord)) + 1e-4:
                    other = cq[1 - k]
            if other is None:
                other = vb[1] if side == "bottom" else vb[3] if side == "top" else vb[0] if side == "left" else vb[2]
        else:
            other = vb[1] if side == "bottom" else vb[3] if side == "top" else vb[0] if side == "left" else vb[2]
            for pl in spec.get("planes") or []:
                if abs(pl["at"] - at) < 1e-4:
                    pb = _project_box3(view, pl["box"])
                    other = (pb[1] if side == "bottom" else pb[3] if side == "top" else pb[0] if side == "left" else pb[2])
        pts.append((coord, other) if orient == "h" else (other, coord))
    if abs(pts[0][0 if orient == "h" else 1] - pts[1][0 if orient == "h" else 1]) < 0.3:
        return None
    return Dim(spec, view, orient, pts[0], pts[1], label(spec, fits), side)


def _boss_dim(spec, view: View, fits, sides) -> Dim | None:
    """A cylinder seen from the side: its diameter measured across, perpendicular to the axis."""
    od = _dir2(view, spec["axis"])
    if od is None:
        return None
    orient = "v" if od[0] == "h" else "h"
    c = spec["cyls"][0]
    a = np.asarray(c["at"], float)
    d, x, y = V.basis(view.basis_view())
    perp = x if orient == "h" else y
    r = spec["value"] / 2
    mid = a + _axis_vec(spec["axis"]) * (sum(c["along"]) / 2)
    p0, p1 = view.at3(tuple(mid - perp * r)), view.at3(tuple(mid + perp * r))
    vb = view.box()
    side = sides[orient]
    if orient == "h":
        e = vb[1] if side == "bottom" else vb[3]
        p0, p1 = (p0[0], e), (p1[0], e)
    else:
        e = vb[0] if side == "left" else vb[2]
        p0, p1 = (e, p0[1]), (e, p1[1])
    return Dim(spec, view, orient, p0, p1, label(spec, fits), side)


def _center_marks(view: View, cands) -> list:
    out = []
    for c in cands:
        if c["kind"] != "diameter":
            continue
        for cy in c["cyls"]:
            od = _dir2(view, c["axis"])
            r = c["value"] / 2 * view.s
            if od is None:                               # seen as a circle: two crossing centre lines
                ctr = view.at3(tuple(cy["at"]))
                e = r + 2.0
                out += [S.line((ctr[0] - e, ctr[1]), (ctr[0] + e, ctr[1]), "center"),
                        S.line((ctr[0], ctr[1] - e), (ctr[0], ctr[1] + e), "center")]
            elif view.kind != "iso":                     # seen from the side: the axis
                a = np.asarray(cy["at"], float)
                u = _axis_vec(c["axis"])
                p0, p1 = view.at3(tuple(a + u * (cy["along"][0]))), view.at3(tuple(a + u * (cy["along"][1])))
                L = math.dist(p0, p1) or 1.0
                ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
                out.append(S.line((p0[0] - ux * 2, p0[1] - uy * 2), (p1[0] + ux * 2, p1[1] + uy * 2), "center"))
    return out


def hatch(loops: list, spacing: float = 2.5, angle: float = 45.0) -> list:
    """45 degree hatching inside the loops (even-odd, so holes stay clear), as line primitives."""
    if not loops:
        return []
    a = math.radians(angle)
    u = np.array([math.cos(a), math.sin(a)])
    nrm = np.array([-u[1], u[0]])
    segs = []
    for L in loops:
        P = np.asarray(L, float)
        for i in range(len(P)):
            segs.append((P[i], P[(i + 1) % len(P)]))
    allp = np.vstack([np.asarray(L, float) for L in loops])
    proj = allp @ nrm
    out = []
    k = math.floor(proj.min() / spacing) + 1
    while k * spacing < proj.max():
        c = k * spacing
        ts = []
        for p, q in segs:
            dp, dq = float(p @ nrm) - c, float(q @ nrm) - c
            if (dp > 0) != (dq > 0):
                t = dp / (dp - dq)
                x = p + (q - p) * t
                ts.append(float(x @ u))
        ts.sort()
        for i in range(0, len(ts) - 1, 2):
            p0 = u * ts[i] + nrm * c
            p1 = u * ts[i + 1] + nrm * c
            out.append(S.line(tuple(p0), tuple(p1), "hatch"))
        k += 1
    return out


# ── the projection symbol and the title block ─────────────────────────────

def projection_symbol(at, method: str, h: float = 10.0) -> list:
    """ISO 5456-2: a truncated cone in two views; in first angle the end view is on the right of the side view."""
    x, y = at
    w = h * 1.2
    side = [(x, y - h * 0.25), (x + w, y - h * 0.5), (x + w, y + h * 0.5), (x, y + h * 0.25)]
    ev = (x + w + h * 0.9, y) if method == "first" else (x - h * 0.9, y)
    out = [S.polyline(side, "visible", closed=True), S.circle(ev, h * 0.5, "visible"), S.circle(ev, h * 0.25, "visible"),
           S.line((x - 1, y), (x + w + 1, y), "center"), S.line((ev[0] - h * 0.6, ev[1]), (ev[0] + h * 0.6, ev[1]), "center"),
           S.line((ev[0], ev[1] - h * 0.6), (ev[0], ev[1] + h * 0.6), "center")]
    return out


def title_block(frame, fields: dict, method: str) -> dict:
    """ISO 7200 title block, 180 mm wide at the lower right of the frame. Empty fields stay empty: nothing invented."""
    W, H = 180.0, 44.0
    x0, y0 = frame[2] - W, frame[1]
    kids = [S.polyline([(x0, y0), (x0 + W, y0), (x0 + W, y0 + H), (x0, y0 + H)], "frame", closed=True)]
    rows = [(0, 11, [("title", 110, 5.0), ("number", 70, 3.5)]),
            (11, 11, [("material", 55, 2.5), ("mass", 35, 2.5), ("tolerance", 40, 2.5), ("revision", 25, 2.5),
                      ("sheet", 25, 2.5)]),
            (22, 11, [("owner", 55, 2.5), ("creator", 35, 2.5), ("approved", 40, 2.5), ("date", 50, 2.5)]),
            (33, 11, [("type", 55, 2.5), ("scale", 25, 2.5), ("projection", 40, 2.5), ("release", 60, 2.5)])]
    names = dict(STD.TITLE_FIELDS)
    for top, hh, cells in rows:
        yb = y0 + H - top - hh
        kids.append(S.line((x0, yb), (x0 + W, yb), "frame"))
        cx = x0
        for key, w, th in cells:
            kids.append(S.line((cx, yb), (cx, yb + hh), "frame"))
            kids.append(S.text((cx + 1.2, yb + hh - 1.2), names[key], 1.8, "start", "top", layer="thin"))
            val = str(fields.get(key) or "")
            if key == "projection":
                kids += projection_symbol((cx + 9, yb + hh / 2 - 1), method, 5.0)
                val = f"{method} angle"
                kids.append(S.text((cx + w - 1.2, yb + 1.5), val, 2.0, "end", layer="title"))
            elif val:
                size = th
                while S.text_width(val, size) > w - 2.4 and size > 1.6:
                    size -= 0.2
                kids.append(S.text((cx + 1.2, yb + 1.6), val, size, "start", layer="title"))
            cx += w
    return S.group("title", kids, "title", {"fields": fields, "standard": "ISO 7200"})


def border(size, frame) -> dict:
    W, H = size
    kids = [S.polyline([(frame[0], frame[1]), (frame[2], frame[1]), (frame[2], frame[3]), (frame[0], frame[3])],
                       "frame", closed=True)]
    for (x, y, dx, dy) in ((W / 2, 0, 0, 1), (W / 2, H, 0, -1), (0, H / 2, 1, 0), (W, H / 2, -1, 0)):   # centring marks
        L = 10.0 if dx == 0 else 20.0 if x == 0 else 10.0
        kids.append(S.line((x, y), (x + dx * L, y + dy * L), "frame"))
    return S.group("border", kids, "border", {"standard": "ISO 5457"})


# ── compose ────────────────────────────────────────────────────────────────

def _frame(size, name):
    W, H = size
    f = STD.FRAME_ANSI if name.startswith("ANSI") else STD.FRAME_ISO
    return [f["left"], f["bottom"], W - f["right"], H - f["top"]]


def _sides(name, method):
    # dimension sides away from the neighbouring views
    right_of_front = method == "third"
    if name == "front":
        return {"h": "bottom" if method == "third" else "top", "v": "left" if right_of_front else "right"}
    if name == "top":
        return {"h": "top" if method == "third" else "bottom", "v": "left" if right_of_front else "right"}
    if name == "right":
        return {"h": "bottom" if method == "third" else "top", "v": "right" if right_of_front else "left"}
    return {"h": "bottom", "v": "right"}


_OPPOSITE = {"bottom": "top", "top": "bottom", "left": "right", "right": "left"}
# dimension sides a crowded arrangement may move to the other side of their view, tried in this order: the top
# view's horizontal and vertical ones first (they meet the title block), then the front's, then the right view's
FLIPS = ((), ("top.v",), ("top.h",), ("top.h", "top.v"), ("front.v",), ("right.v",), ("front.v", "top.v"),
         ("front.h",), ("right.h",))
# the layouts a scale tries, in order: (sides moved, room kept for leaders): the full room for leaders round every
# view first, then half of it (the leaders are still placed and checked one by one against everything on the sheet)
LAYOUTS = tuple((f, 1.0) for f in FLIPS) + tuple((f, 0.5) for f in FLIPS[:4])


def _view_dims(view: View, plan: list, fits, method, assigned: set, flips=()) -> list[Dim]:
    out = []
    sides = dict(_sides(view.name, method))
    for o in ("h", "v"):                    # dimensions moved to the other side of this view (FLIPS)
        if f"{view.name}.{o}" in flips:
            sides[o] = _OPPOSITE[sides[o]]
    for spec in plan:
        if spec["id"] in assigned:
            continue
        k = spec["kind"]
        d = None
        if k in ("linear",):
            pref = {"x": ("front", "top"), "y": ("top", "right"), "z": ("front", "right")}[spec["axis"]]
            if view.name == pref[0] or (view.name == pref[1] and spec.get("_try_second")):
                d = _linear_dim(spec, view, fits, sides)
        elif k in ("location", "pitch"):
            if view.name == CIRCLE_VIEW.get(spec.get("view_axis")):
                d = _linear_dim(spec, view, fits, sides)
        elif k == "diameter":
            if spec.get("inner") and view.name == CIRCLE_VIEW[spec["axis"]]:
                d = Dim(spec, view, "leader", text=label(spec, fits))
            elif not spec.get("inner") and view.name in ("front", "right") and _dir2(view, spec["axis"]):
                d = _boss_dim(spec, view, fits, sides)
        elif k == "radius" and view.name == CIRCLE_VIEW[spec["axis"]]:
            d = Dim(spec, view, "leader", text=label(spec, fits))
        if d is not None:
            if d.p0 is not None:             # endpoints in the view's own frame: placed again when the view moves
                d.lp0 = (d.p0[0] - view.origin[0], d.p0[1] - view.origin[1])
                d.lp1 = (d.p1[0] - view.origin[0], d.p1[1] - view.origin[1])
            out.append(d)
            assigned.add(spec["id"])
    return out


def _at_origin(v, ds):
    for d in ds:
        d.p0 = (d.lp0[0] + v.origin[0], d.lp0[1] + v.origin[1])
        d.p1 = (d.lp1[0] + v.origin[0], d.lp1[1] + v.origin[1])


def layout_dims(views: list[View], occupied: list, region, view_boxes=()) -> list[Dim]:
    alld = []
    for v in views:
        groups = {}
        for d in v.dims:
            if d.orient in ("h", "v"):
                groups.setdefault(d.side, []).append(d)
        for side, ds in groups.items():
            _at_origin(v, ds)
            _place_linear(ds, v.box(), occupied)
            for d in ds:
                occupied += d.text_boxes
        alld += v.dims
    boxes = list(view_boxes) or [v.box() for v in views]      # every view, also those that carry no dimension
    for v in views:
        for d in v.dims:
            if d.orient != "leader":
                continue
            spec = d.spec
            c = spec["cyls"][0]
            ctr = v.at3(tuple(c["at"]))
            rad = (spec["value"] / 2 if spec["kind"] == "diameter" else spec["value"]) * v.s
            angles = None
            if spec["kind"] == "radius":      # a round: the leader leaves its arc outward, away from the part's middle
                vb = v.box()
                mid = ((vb[0] + vb[2]) / 2, (vb[1] + vb[3]) / 2)
                best = None
                for cy in spec["cyls"]:
                    q = v.at3(tuple(cy["at"]))
                    a0 = math.degrees(math.atan2(q[1] - mid[1], q[0] - mid[0]))
                    if best is None or abs(((a0 - 45) + 180) % 360 - 180) < abs(((best[1] - 45) + 180) % 360 - 180):
                        best = (q, a0)
                if best:
                    ctr, a0 = best
                    angles = [a0 + k for k in (0, 12, -12, 24, -24, 36, -36, 50, -50, 65, -65, 80, -80)]
            lines = [b for dd in alld for b in dd.line_boxes]
            texts = [b for b in occupied if not any(b is vb for vb in view_boxes)]
            if not _leader(d, ctr, rad, texts + lines, region, boxes, texts, angles):
                d.nodes, d.failed = [], True
            occupied += d.text_boxes
    return alld


def cutting_planes(views) -> list:
    """Cutting planes (ISO 128-40): a chain line through the view that shows the plane edge-on, thick at its ends,
    arrows in the direction of viewing, the section's letter at each end."""
    out = []
    for sv in [v for v in views if v.kind == "section"]:
        pl = sv.raw["plane"]
        host = next((v for v in views if v.kind == "view" and abs(float(np.dot(V.basis(v.basis_view())[0], pl["normal"]))) < 1e-6), None)
        if host is None:
            continue
        b = host.box()
        o = host.at3(tuple(pl["origin"]))
        nd = V.basis(host.basis_view())
        n2 = (float(np.dot(pl["normal"], nd[1])), float(np.dot(pl["normal"], nd[2])))
        t2 = (-n2[1], n2[0])
        half = abs(t2[0]) * (b[2] - b[0]) / 2 + abs(t2[1]) * (b[3] - b[1]) / 2
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        c_along = (o[0] - cx) * t2[0] + (o[1] - cy) * t2[1]
        base = (o[0] - t2[0] * c_along, o[1] - t2[1] * c_along)
        L = half + 6.0                     # the letters stand clear of the view's outline
        p0 = (base[0] - t2[0] * L, base[1] - t2[1] * L)
        p1 = (base[0] + t2[0] * L, base[1] + t2[1] * L)
        kids = [S.line(p0, p1, "center")]
        letter = sv.raw.get("id", "A")
        for q, sgn in ((p0, 1), (p1, -1)):
            e = (q[0] + t2[0] * sgn * 4, q[1] + t2[1] * sgn * 4)
            kids.append(S.line(q, e, "section"))
            head = (q[0] - n2[0] * 6, q[1] - n2[1] * 6)       # the arrow points away from the viewer, into the part
            kids += [S.line(q, head, "dimension"), S.arrow(head, q, 2.5)]
            kids.append(S.text((head[0] - n2[0] * 3.2, head[1] - n2[1] * 3.2), letter, STD.TEXT_H["dimension"],
                               "middle", "middle", layer="text"))
        out.append(S.group("cutting_plane", kids, f"cut_{letter}", {"section": letter, "view": host.name}))
    return out


def importance(spec: dict) -> tuple:
    """How much a dimension matters on a crowded sheet (lower is kept first): a size parameter, the overall sizes,
    hole patterns, pitches and other lengths, the remaining diameters (largest first), hole locations, radii."""
    k = spec["kind"]
    if spec.get("param"):
        rank = 0
    elif spec.get("basic"):                  # locates a toleranced feature: the frame means nothing without it
        rank = 2
    elif k == "linear" and (spec.get("overall") or str(spec["id"]).startswith("ext_")):
        rank = 1
    elif k == "diameter" and spec.get("inner") and (spec.get("count") or 1) > 1:
        rank = 2
    elif k in ("pitch", "linear"):
        rank = 3
    elif k == "diameter":
        rank = 4
    elif k == "location":
        rank = 5
    else:
        rank = 6
    return (rank, -float(spec.get("value") or 0.0), str(spec["id"]))


def _keep(plan: list, k: int) -> list:
    """The k most important dimensions, without a pitch or location whose hole was left out."""
    kept = sorted(plan, key=importance)[:k]
    ids = {x["id"] for x in kept}
    return [x for x in plan if x["id"] in ids and (not x.get("of") or x["of"] in ids)]


KEEP_SHARE = 0.5     # a larger scale is kept when it carries at least this share of the most dimensions any scale carries
MAX_STEPS_DOWN = 1     # below the scale the views alone fit at, at most this many ISO 5455 steps before thinning
GREEDY_TRIES = 80      # dimensions tried one at a time after the bisection, at one scale


def choose_scale(raw, plan, fits, projection, frame, block, details, pad=0.0, keep_share=None, fixed=None):
    """The scale and the dimensions the sheet carries.

    The views alone (no dimensions) fix the natural scale: the largest ISO 5455 scale at which they fit. The full
    plan is tried there and at most MAX_STEPS_DOWN steps smaller (the floor). When it crowds at all of them, the
    least important dimensions (importance()) are left out, as few as a bisection finds, at each of those scales;
    the largest scale keeping at least keep_share (default KEEP_SHARE) of the best count wins. Dimension tiers take
    the same sheet room at any scale, so shrinking the views below the floor never makes room for them.
    At each scale the views' dimension sides are chosen first (FLIPS): the first set of sides under which the full
    plan fits, else under which its views and dimensions fit the sheet at all, else the usual sides; the free area
    on a view's other side is used before any dimension is left out.
    fixed: an ISO 5455 scale the person states; the views must fit at it (else ValueError), and only dimensions are
    left out when the sheet crowds.
    Returns (scale, arrangement, plan used, dimensions left out)."""
    flip_of = {}

    def raw_arrange(sc_, pl, fl=((), 1.0)):
        return _arrange(raw, [dict(x) for x in pl], fits, sc_[0] / sc_[1], projection, frame, block, details, pad,
                        fl[0], fl[1])

    def sides_for(sc_):
        if sc_ not in flip_of:
            some = None
            for fl in LAYOUTS:
                r = raw_arrange(sc_, plan, fl)
                if r is not None and r["fits"]:
                    flip_of[sc_] = fl
                    break
                if r is not None and some is None:
                    some = fl
            else:
                flip_of[sc_] = some or ((), 1.0)
        return flip_of[sc_]

    def arrange(sc_, pl):
        if not pl:
            return raw_arrange(sc_, pl)
        return raw_arrange(sc_, pl, sides_for(sc_))

    if fixed is not None:
        nat = STD.SCALES.index(tuple(fixed))
        r = arrange(STD.SCALES[nat], [])
        if r is None or not r["fits"]:
            raise ValueError(f"the views do not fit this sheet at the stated scale {STD.scale_text(tuple(fixed))}")
        floor = nat
    else:
        nat = next((i for i, sc_ in enumerate(STD.SCALES) if (r := arrange(sc_, [])) is not None and r["fits"]),
                   None)
        if nat is None:                   # the views do not fit even bare: the old fallback, the smallest scale
            sc_ = STD.SCALES[-1]
            return sc_, arrange(sc_, plan) or arrange(sc_, []), plan, []
        floor = min(nat + MAX_STEPS_DOWN, len(STD.SCALES) - 1)
    must = sum(importance(x)[0] <= 1 for x in plan)     # size parameters and overall sizes

    def thinned(i):
        sc_ = STD.SCALES[i]
        lo, hi, best = 0, len(plan) - 1, None          # the largest k whose k most important dimensions fit
        while lo <= hi:
            mid = (lo + hi) // 2
            pl = _keep(plan, mid)
            r = arrange(sc_, pl)
            if r is not None and r["fits"]:
                best, lo = (pl, r, mid), mid + 1
            else:
                hi = mid - 1
        if best is None:
            return None
        # one dimension that has no room must not take every less important one with it: the rest are added one at
        # a time, in importance order, each kept when the sheet still fits (the free area is used before dropping)
        kept = list(best[0])
        ids = {x["id"] for x in kept}
        tries = 0
        for x in sorted(plan, key=importance):
            if x["id"] in ids or (x.get("of") and x["of"] not in ids):
                continue
            if tries >= GREEDY_TRIES:
                break
            tries += 1
            pl = [y for y in plan if y["id"] in ids or y["id"] == x["id"]]
            r = arrange(sc_, pl)
            if r is not None and r["fits"]:
                kept, best = pl, (pl, r, len(pl))
                ids.add(x["id"])
        return best

    def done(i, best):
        ids = {x["id"] for x in best[0]}
        return STD.SCALES[i], best[1], best[0], [x for x in plan if x["id"] not in ids]

    # every dimension at the largest scale from the natural one down to the floor; else, at each of those scales,
    # the least important left out: the larger scale wins unless a smaller one keeps clearly more (KEEP_SHARE)
    for i in range(nat, (nat if keep_share == 0 else floor) + 1):      # keep_share 0: the scale comes first
        r = arrange(STD.SCALES[i], plan)
        if r is not None and r["fits"]:
            return STD.SCALES[i], r, plan, []
    tries = [(i, b) for i in range(nat, floor + 1) if (b := thinned(i)) is not None]
    if tries:
        most = max(b[2] for _i, b in tries)
        for i, b in tries:                       # in scale order, largest first
            if b[2] >= max(must, (KEEP_SHARE if keep_share is None else keep_share) * most):
                return done(i, b)
        return done(*max(tries, key=lambda t: t[1][2]))
    sc_ = STD.SCALES[nat]
    return sc_, arrange(sc_, []), [], list(plan)


def compose(raw: dict, plan: list, annotations: dict, title: dict, sheet: str = "A3", projection: str = "first",
            theme: str = "night", details: list | None = None, cands=None, reserve: float = 0.0, pad: float = 0.0,
            extra: list | None = None, keep_share: float | None = None, scale=None) -> dict:
    """The sheet scene. reserve: height (mm) kept free above the title block (a parts list goes there); pad: room
    (mm) kept round each view (item balloons go there); extra: groups drawn on the sheet as they are; scale: an
    ISO 5455 scale (a, b) the person states, else the largest that fits."""
    if sheet not in STD.SHEETS:
        raise ValueError(f"sheet must be one of {', '.join(STD.SHEETS)}")
    if projection not in STD.PROJECTIONS:
        raise ValueError("projection must be first or third (ISO 5456-2)")
    size = STD.SHEETS[sheet]
    frame = _frame(size, sheet)
    tb = [frame[2] - 180.0, frame[1], frame[2], frame[1] + 44.0]
    fits = annotations.get("fits_by_dim", {})
    cyl_of = {c["id"]: c.get("cyls", []) for c in (cands or [])}
    for spec in plan:
        if spec.get("of"):
            spec["_cyls"] = cyl_of.get(spec["of"], [])
    if details is None:
        details = auto_details(raw)
    used = {x.get("id") for x in raw.get("sections", [])} | {a["letter"] for a in annotations.get("datum", [])}
    for dd in details:                 # view letters never repeat a section's or a datum's
        if dd["id"] in used:
            dd["id"] = next(c for c in G.LETTERS if c not in used)
        used.add(dd["id"])
    n_notes = len(annotations.get("notes") or [])
    block = [tb[0], tb[1], tb[2], tb[3] + reserve]
    # the notes go above the title block (and the parts list): their lines are kept free of views as well
    block_views = [block[0], block[1], block[2], block[3] + (4.0 + STD.TEXT_H["note"] * 1.8 * n_notes if n_notes else 0.0)]
    sc_, res, plan, dropped = choose_scale(raw, plan, fits, projection, frame, block_views, details, pad,
                                              keep_share, fixed=scale)
    views, dims = res["views"], res["dims"]
    title = {**title, "scale": STD.scale_text(sc_), "projection": projection}
    children = [border(size, frame), title_block(frame, title, projection)] + list(extra or [])
    # where each view's title ("A–A", "B (10:1)") stands: above the view, and above any detail mark's circle on it
    rings = {}
    for w in views:
        if w.kind == "detail":
            rings.setdefault(w.host.name, []).append((w.host.p(w.c2), w.rr * w.host.s))

    def label_text(w):
        lab_ = w.label or ""
        if not lab_:
            return None
        wb = w.box()
        cx = (wb[0] + wb[2]) / 2
        half = S.text_width(lab_, STD.TEXT_H["label"]) / 2 + 1.0
        top = wb[3]
        for (c, r) in rings.get(w.name, []):
            if c[0] + r > cx - half - 1.0 and c[0] - r < cx + half + 1.0:
                top = max(top, c[1] + r + 1.0)
        return S.text((cx, top + 4.0), lab_, STD.TEXT_H["label"], "middle", layer="text")
    for v in views:
        kids = v.edges()
        if v.kind == "section":
            loops = [[v.p(q) for q in L] for L in v.raw.get("cut_loops", [])]
            kids += hatch(loops)
        if v.kind == "detail":
            c = v.p(v.c2)
            R_ = v.rr * v.s
            if v.host.kind == "section":                       # the hatching, cut to the detail's circle
                loops = [[v.p(q) for q in L] for L in v.host.raw.get("cut_loops", [])]
                for h in hatch(loops):
                    for (t0, t1) in _seg_in_circle(h["a"], h["b"], c, R_):
                        a, b = h["a"], h["b"]
                        kids.append(S.line((a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0),
                                           (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1), "hatch"))
            kids.append(S.circle(c, R_, "thin"))
            hc = v.host.p(v.c2)
            hr = v.rr * v.host.s
            letter = v.name.split("_", 1)[1]
            vbs_ = [w.box() for w in views]
            taken = [b for d in dims for b in d.text_boxes]
            for w in views:                                    # the views' names ("A–A") stand above them
                lt_ = label_text(w)
                if lt_ is not None:
                    taken.append(S.text_box(lt_, 1.0))
            lt = None
            for ang in (45, 135, 315, 225, 90, 270, 0, 180, 20, 160, 340, 200):     # the letter off the part
                u = (math.cos(math.radians(ang)), math.sin(math.radians(ang)))
                for gap_ in (2.0, 4.0, 7.0, 11.0):
                    t = S.text((hc[0] + u[0] * (hr + gap_ + 2.0), hc[1] + u[1] * (hr + gap_ + 2.0)), letter,
                               STD.TEXT_H["dimension"], "middle", "middle", layer="text")
                    if not any(S.overlap(S.text_box(t, 0.3), b, 0.0) for b in vbs_ + taken + [block]):
                        lt = t
                        break
                if lt:
                    break
            mark = [S.circle(hc, hr, "thin"),
                    lt or S.text((hc[0] + hr * 0.75 + 2.0, hc[1] + hr * 0.75 + 2.0), letter, STD.TEXT_H["dimension"],
                                 "start", layer="text")]
            children.append(S.group("detail_mark", mark, f"detail_mark_{letter}", {"detail": letter, "view": v.host.name}))
        kids += _center_marks(v, cands or []) if v.kind not in ("iso", "detail") else []
        lt_ = label_text(v)
        if lt_ is not None:
            kids.append(lt_)
        children.append(S.group(v.kind if v.kind in ("section", "detail") else "view", kids, f"view_{v.name}",
                                {"view": v.name, "scale": v.s, "origin": [S.r(v.origin[0]), S.r(v.origin[1])],
                                 "basis": [list(map(float, b)) for b in V.basis(v.basis_view())]}))
    unplaced = []
    children += cutting_planes(views)
    for d in dims:
        if getattr(d, "failed", False) or not d.nodes:
            unplaced.append(d.spec["id"])
            continue
        sp = d.spec
        meta = {"candidate": sp["id"], "kind": sp["kind"], "axis": sp.get("axis"), "value": sp["value"],
                "param": sp.get("param"), "binding": sp.get("binding"), "feature": (sp.get("features") or [None])[0],
                "features": sp.get("features", []), "faces": sp.get("faces", []), "view": d.view.name,
                "text": d.text, "mode": sp.get("mode"), **({"basic": True, "datum": sp.get("datum")} if sp.get("basic") else {})}
        if sp["id"] in fits or (sp.get("param") and sp["param"] in fits):
            meta["fit"] = fits.get(sp["id"]) or fits.get(sp["param"])
        if sp.get("_thread"):
            meta["thread"] = sp["_thread"]
        if sp.get("_tol"):
            meta["tol"] = list(sp["_tol"])
        children.append(S.group("dimension", d.nodes, f"dim_{sp['id']}", meta))
    occupied = [b for d in dims for b in d.text_boxes]
    occupied += [block] + [S.text_box(c, 0.4) for g in children if g.get("role") in ("cutting_plane", "detail_mark")
                        for c in g["children"] if c["kind"] == "text"]
    vboxes = [v.box() for v in views]
    region = [frame[0] + 2, frame[1] + 2, frame[2] - 2, frame[3] - 2]
    lines = [b for d in dims for b in d.line_boxes]
    # datums, frames and surface symbols where a view shows their face edge-on
    for kind in ("datum", "gdt", "surface"):
        for a in annotations.get(kind, []):
            g = _attach_to_size(a, dims, occupied + lines, region, vboxes) if kind == "gdt" else None
            if g is None:
                g = _annotate(a, kind, views, occupied + lines, region, vboxes, occupied)
            if g is None:
                unplaced.append(a.get("id") or a.get("letter"))
                continue
            children.append(g)
            occupied.append(g["bbox"])
    notes = annotations.get("notes") or []
    ny = block[3] + 4.0
    for n in reversed(notes):
        t = S.text((tb[0], ny), n, STD.TEXT_H["note"], "start", layer="text")
        children.append(S.group("note", [t], f"note_{len(children)}", {"text": n}))
        ny += STD.TEXT_H["note"] * 1.8
    sheet_node = {"kind": "sheet", "version": S.VERSION, "name": sheet, "size": list(size), "frame": frame,
                  "title_box": tb, "projection": projection, "scale": list(sc_), "theme": theme,
                  "colors": S.THEMES[theme], "children": children, "fits_sheet": res["fits"], "unplaced": unplaced,
                  "dropped": [{"id": x["id"], "kind": x["kind"], "value": x["value"], "param": x.get("param"),
                               "why": "left out: the sheet is crowded at the largest scale the views fit"}
                              for x in dropped],
                  "block": block, "views_at": {v.name: {"origin": [S.r(v.origin[0]), S.r(v.origin[1])], "scale": v.s,
                                                         "box": [S.r(q) for q in v.box()], "kind": v.kind}
                                               for v in views}}
    return sheet_node


def _annotate(a, kind, views, occupied, region, vboxes, texts=()):
    """Place a datum triangle, a feature control frame or a surface symbol on the face's edge in the first view
    that shows the face edge-on (a plane parallel to the view direction), with a leader."""
    hits = []                 # (view, foot, outward direction): every place the face shows, in view order
    for v in views:
        if v.kind in ("iso", "detail"):
            continue
        d, x, y = V.basis(v.basis_view())
        for f in a.get("_faces_geo", [])[:1]:
            if f["type"] == "plane":
                n = np.asarray(f["normal"], float)
                if abs(float(n @ d)) > 1e-6:
                    continue
                pb = _project_box3(v, f["box"])
                hits.append((v, ((pb[0] + pb[2]) / 2, (pb[1] + pb[3]) / 2), (float(n @ x), float(n @ y))))
            elif f["type"] == "cylinder" and _dir2(v, f["axis"]) is not None:
                c = np.asarray(f["at"], float) + V.AXES[f["axis"]] * f["along"][1]
                ctr = v.at3(tuple(c))
                od = _dir2(v, f["axis"])
                for sg in (1.0, -1.0):
                    perp = (0.0, sg) if od[0] == "h" else (sg, 0.0)
                    hits.append((v, (ctr[0] + perp[0] * f["r"] * v.s, ctr[1] + perp[1] * f["r"] * v.s), perp))
            elif f["type"] == "cylinder":                      # seen as a circle: on the circle, radially out
                ctr = v.at3(tuple(f["at"]))
                for ang in (225, 315, 135, 45, 180, 0, 270, 90):
                    u = (math.cos(math.radians(ang)), math.sin(math.radians(ang)))
                    hits.append((v, (ctr[0] + u[0] * f["r"] * v.s, ctr[1] + u[1] * f["r"] * v.s), u))
    if kind == "datum" and a.get("_faces_geo") and a["_faces_geo"][0]["type"] == "cylinder":
        # a datum on a bore or a pin (a size feature, ISO 5459): on its circle, where its diameter is dimensioned
        hits.sort(key=lambda h: _dir2(h[0], a["_faces_geo"][0]["axis"]) is not None)
    for v, foot, out in hits:
        if kind == "datum":
            for k in range(1, 12):
                g = G.datum_feature(a["letter"], foot, out, STD.TEXT_H["dimension"], f"datum_{a['letter']}",
                                    {"faces": a.get("faces"), "view": v.name, "letter": a["letter"]},
                                    lead=STD.TEXT_H["dimension"] * 1.6 + 4.0 * (k - 1))
                g = _datum_free(g, foot, occupied, region, vboxes, texts)
                if g is not None:
                    return g
            continue
        if kind == "gdt":
            g0 = G.frame(a, (0, 0), STD.TEXT_H["dimension"], f"gdt_{a.get('id', '')}", {"faces": a.get("faces"), "view": v.name})
        else:
            g0 = G.surface_symbol(a, (0, 0), STD.TEXT_H["dimension"], f"surface_{a.get('id', '')}",
                                  {"faces": a.get("faces"), "view": v.name})
        w, h = g0["bbox"][2] - g0["bbox"][0], g0["bbox"][3] - g0["bbox"][1]
        spot = free_spot(w, h, (foot[0] + out[0] * 14, foot[1] + out[1] * 14), occupied, region, 4.0, 3.0, vboxes,
                         foot=foot, texts=texts)
        if spot is None:
            continue
        dx, dy = spot[0] - g0["bbox"][0], spot[1] - g0["bbox"][1]
        g = _translate(g0, dx, dy)
        b = g["bbox"]
        near = (min(max(foot[0], b[0]), b[2]), min(max(foot[1], b[1]), b[3]))
        lead = [S.line(near, foot, "gdt" if kind == "gdt" else "dimension"), S.arrow(foot, near, 2.5,
                                                                                   "gdt" if kind == "gdt" else "dimension")]
        g["children"] = lead + g["children"]
        g["bbox"] = S.bbox(g)
        g["meta"]["leader"] = [S.P(near), S.P(foot)]
        g["meta"]["box"] = b
        return g
    return None


def _attach_to_size(a, dims, occupied, region, vboxes):
    """A frame on a feature of size (a hole, a bore, a boss) goes right under the size's own callout (ISO 1101
    fig. "tolerance frame attached to the dimension"; ASME Y14.5 the same), so it reads as that feature's and
    floats on no edge. None when the frame has no size callout or no free room beside it."""
    faces = set(a.get("faces") or [])
    if not faces:
        return None
    for d in dims:
        sp = d.spec
        if sp.get("kind") not in ("diameter",) or not (faces & set(sp.get("faces") or [])) or not d.text_boxes or \
                getattr(d, "failed", False) or not d.nodes:
            continue
        tb = d.text_boxes[0]
        g0 = G.frame(a, (0, 0), STD.TEXT_H["dimension"], f"gdt_{a.get('id', '')}",
                     {"faces": a.get("faces"), "view": d.view.name, "attached_to": f"dim_{sp['id']}"})
        w, h = g0["bbox"][2] - g0["bbox"][0], g0["bbox"][3] - g0["bbox"][1]
        others = [o for o in occupied if not (abs(o[0] - tb[0]) < 1e-6 and abs(o[1] - tb[1]) < 1e-6)]
        for (x0, y0) in ((tb[0], tb[1] - h - 0.6), (tb[0], tb[3] + 0.6), (tb[2] - w, tb[1] - h - 0.6),
                         (tb[2] - w, tb[3] + 0.6)):
            box = [x0, y0, x0 + w, y0 + h]
            if box[0] < region[0] or box[2] > region[2] or box[1] < region[1] or box[3] > region[3]:
                continue
            if any(S.overlap(box, o, 0.5) for o in others) or any(S.overlap(box, vb, 0.3) for vb in vboxes):
                continue
            g = _translate(g0, x0 - g0["bbox"][0], y0 - g0["bbox"][1])
            g["bbox"] = S.bbox(g)
            g["meta"]["box"] = g["bbox"]
            return g
    return None


def _datum_free(g, foot, occupied, region, vboxes, texts):
    """A datum symbol is placed when its boxed letter clears everything and its triangle and leader cross no text."""
    letter = [c for c in g["children"] if c["kind"] == "polyline"][0]
    lb = S.bbox(letter)
    tri = S.bbox([c for c in g["children"] if c["kind"] == "polygon"][0])
    lead = [c for c in g["children"] if c["kind"] == "line"][0]
    if lb[0] < region[0] or lb[2] > region[2] or lb[1] < region[1] or lb[3] > region[3]:
        return None
    if any(S.overlap(lb, o, 0.8) for o in occupied) or any(S.overlap(lb, vb, 0.3) for vb in vboxes):
        return None
    if any(S.overlap(tri, t, 0.3) for t in texts) or any(seg_hits(lead["a"], lead["b"], t, 0.3) for t in texts):
        return None
    g["meta"]["box"] = lb
    g["meta"]["triangle"] = tri
    return g


def _translate(node, dx, dy):
    import copy
    n = copy.deepcopy(node)

    def mv(e, d, p):
        for k in ("a", "b", "c", "at"):
            if k in e and isinstance(e[k], list):
                e[k] = [S.r(e[k][0] + dx), S.r(e[k][1] + dy)]
        if "pts" in e:
            e["pts"] = [[S.r(p[0] + dx), S.r(p[1] + dy)] for p in e["pts"]]
    S.walk(n, mv)

    def rb(e, d, p):
        if e["kind"] == "group":
            e["bbox"] = S.bbox(e)
    S.walk(n, rb)
    return n


def _arrange(raw, plan, fits, s, method, frame, tb, details, pad=0.0, flips=(), leader_room=1.0):
    names = [n for n in ("front", "top", "right", "iso") if n in raw["views"]]
    views = {n: View(n, raw["views"][n], s, kind="iso" if n == "iso" else "view") for n in names}
    secs = [View(f"section_{x['id']}", x, s, f"{x['id']}–{x['id']}", "section") for x in raw.get("sections", [])]
    assigned: set = set()
    for n in ("front", "top", "right"):
        if n in views:
            views[n].dims = _view_dims(views[n], plan, fits, method, assigned, flips)
    for spec in plan:                         # a linear size the first choice could not show: try the second view
        if spec["id"] not in assigned and spec["kind"] == "linear":
            spec["_try_second"] = True
    for n in ("front", "top", "right"):
        if n in views:
            views[n].dims += _view_dims(views[n], plan, fits, method, assigned, flips)
    # margins each view needs for its dimensions (tiers) on each side, at this scale
    memo = {}

    def margins(v):
        """What the view's own dimensions take on each side: laid out once at the origin and measured."""
        if v.name in memo:
            return memo[v.name]
        m = {"left": 3.0 + pad, "right": 3.0 + pad, "top": 3.0 + pad, "bottom": 3.0 + pad}
        if v.label:
            m["top"] = 9.0 + pad
        groups = {}
        for d in v.dims:
            if d.orient in ("h", "v"):
                groups.setdefault(d.side, []).append(d)
        b = v.box()
        for side, ds in groups.items():
            _at_origin(v, ds)
            _place_linear(ds, b, [])
            for d in ds:
                for n in d.nodes:
                    nb = S.bbox(n)
                    m["left"] = max(m["left"], b[0] - nb[0] + 2)
                    m["bottom"] = max(m["bottom"], b[1] - nb[1] + 2)
                    m["right"] = max(m["right"], nb[2] - b[2] + 2)
                    m["top"] = max(m["top"], nb[3] - b[3] + 2)
        leaders = [d for d in v.dims if d.orient == "leader"]
        if leaders:
            w = max(S.text_width(d.text, TH) for d in leaders) + 10.0
            for k in m:                      # room for the leaders on every side (leader_room < 1: less, when the
                m[k] = max(m[k], (w if k in ("left", "right") else 16.0) * leader_room)   # sheet is tight)
        memo[v.name] = m
        return m
    gap = 10.0
    # grid placement per ISO 5456-2: front, the top view in its column, the right view in its row
    F, T, R, I = (views.get(k) for k in ("front", "top", "right", "iso"))
    mF = margins(F)
    mT = margins(T) if T else None
    mR = margins(R) if R else None
    fb = F.geom_box
    tbx = T.geom_box if T else None
    rb = R.geom_box if R else None
    x0, y1 = frame[0] + 4, frame[3] - 4
    ox_rel = max(mF["left"] - fb[0], (mT["left"] - tbx[0]) if T else -1e9)           # column A: front and top
    colA_w = ox_rel + max(fb[2] + mF["right"], (tbx[2] + mT["right"]) if T else -1e9)
    oy_rel = max(mF["top"] + fb[3], (mR["top"] + rb[3]) if R else -1e9)               # row F: front and right
    rowF_h = oy_rel + max(mF["bottom"] - fb[1], (mR["bottom"] - rb[1]) if R else -1e9)
    colR_w = (mR["left"] - rb[0] + rb[2] + mR["right"]) if R else 0.0
    rowT_h = (mT["top"] + tbx[3] + mT["bottom"] - tbx[1]) if T else 0.0
    if method == "third":        # top above front, right view to the right of the front
        cA, cR = x0, x0 + colA_w + gap
        rT_top, rF_top = y1, y1 - rowT_h - gap
    else:                         # first angle: top view below the front, right view on its left
        cR, cA = x0, x0 + colR_w + gap
        rF_top, rT_top = y1, y1 - rowF_h - gap
    F.origin = np.array([cA + ox_rel, rF_top - oy_rel])
    if T:
        T.origin = np.array([F.origin[0], rT_top - mT["top"] - tbx[3]])
    if R:
        R.origin = np.array([cR + mR["left"] - rb[0], F.origin[1]])
    placed = [v for v in (F, T, R) if v]
    region = [frame[0] + 2, frame[1] + 2, frame[2] - 2, frame[3] - 2]

    def deco_of(v):
        m = margins(v)
        bb = v.box()
        return [bb[0] - m["left"], bb[1] - m["bottom"], bb[2] + m["right"], bb[3] + m["top"]]
    deco = [deco_of(v) for v in placed]
    # the isometric and the sections: the nearest free place to the empty grid cell, clear of everything placed
    cell = (cR + colR_w / 2, rT_top - rowT_h / 2) if method == "first" else (cR + colR_w / 2, rT_top - rowT_h / 2)
    dets = []
    for k, dd in enumerate(details):
        host = next((v for v in placed + secs if v.name == dd["host"]), None)
        if host is None or dd["size"] * s >= 2.0:          # big enough to read on the sheet: no detail needed
            continue
        sd = next((a / b for a, b in reversed(STD.SCALES) if a / b >= max(2 * s, 16.0 / dd["r"])), STD.SCALES[0][0])
        dv = View(f"detail_{dd['id']}", _clip_view(host.raw, dd["c2"], dd["r"]), sd,
                  f"{dd['id']} ({STD.scale_text(_ratio(sd))})", "detail")
        dv.host, dv.c2, dv.rr = host, dd["c2"], dd["r"]
        dets.append(dv)
    for v in ([I] if I else []) + secs + dets:
        v.dims = []
        gb = v.geom_box
        w, h = gb[2] - gb[0] + 8, gb[3] - gb[1] + 14
        spot = _find_place(w, h, cell, deco + [tb], region)
        if spot is None:
            return None
        v.origin = np.array([spot[0] + 4 - gb[0], spot[1] + 4 - gb[1]])
        placed.append(v)
        deco.append([spot[0], spot[1], spot[0] + w, spot[1] + h])
    ok = all(region[0] <= d[0] and d[2] <= region[2] and region[1] <= d[1] and d[3] <= region[3] for d in deco)
    ok = ok and not any(S.overlap(d, tb, 0.5) for d in deco)
    ok = ok and not any(S.overlap(deco[i], deco[j], 0.0) for i in range(len(deco)) for j in range(i + 1, len(deco)))
    if not ok:
        return None
    vbs = [v.box() for v in placed]
    cut_texts = [S.text_box(c, 0.6) for g in cutting_planes(placed) for c in g["children"] if c["kind"] == "text"]
    occupied = [tb] + vbs + cut_texts
    dims = layout_dims([v for v in placed if v.dims], occupied, region, vbs)
    if any(getattr(d, "failed", False) for d in dims):
        return {"fits": False, "views": placed, "dims": dims}
    tbox = [b for d in dims for b in d.text_boxes] + cut_texts
    if any(S.overlap(tbox[i], tbox[j], -0.05) for i in range(len(tbox)) for j in range(i + 1, len(tbox))):
        return {"fits": False, "views": placed, "dims": dims}
    return {"fits": True, "views": placed, "dims": dims}


def _ratio(s: float) -> tuple:
    for a, b in STD.SCALES:
        if abs(a / b - s) < 1e-9:
            return (a, b)
    return (s, 1)


def _seg_in_circle(p, q, c, r) -> list:
    """Parameter intervals (t0, t1) of the segment p-q inside the circle."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    fx, fy = p[0] - c[0], p[1] - c[1]
    A = dx * dx + dy * dy
    if A < 1e-18:
        return []
    B = 2 * (fx * dx + fy * dy)
    C = fx * fx + fy * fy - r * r
    disc = B * B - 4 * A * C
    if disc <= 0:
        return []
    sq = math.sqrt(disc)
    t0, t1 = max(0.0, (-B - sq) / (2 * A)), min(1.0, (-B + sq) / (2 * A))
    return [(t0, t1)] if t1 > t0 else []


def _clip_view(raw: dict, c2, rr) -> dict:
    """The part of a view's edges inside a circle (a detail view's content), in the view's own coordinates."""
    edges = []
    for e in raw["edges"]:
        P = V._samples(e, 2 if e["kind"] == "line" else 64)
        run = []
        for a, b in zip(P[:-1], P[1:]):
            iv = _seg_in_circle(a, b, c2, rr)
            if not iv:
                if len(run) > 1:
                    edges.append({"kind": "poly", "pts": run, "layer": e["layer"]})
                run = []
                continue
            t0, t1 = iv[0]
            pa = [a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0]
            pb = [a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1]
            if not run or math.dist(run[-1], pa) > 1e-9:
                if len(run) > 1:
                    edges.append({"kind": "poly", "pts": run, "layer": e["layer"]})
                run = [pa]
            run.append(pb)
        if len(run) > 1:
            edges.append({"kind": "poly", "pts": run, "layer": e["layer"]})
    return {"edges": edges, "box": [c2[0] - rr, c2[1] - rr, c2[0] + rr, c2[1] + rr], "plane": raw.get("plane"),
            "cut_loops": raw.get("cut_loops", [])}


def auto_details(raw: dict) -> list:
    """Detail views for chamfers (cone faces): a circle around the smallest one, in the section when there is one."""
    m = raw["measure"]
    cones = sorted(m.get("cones") or [], key=lambda c: max(c["box"][5] - c["box"][2], 1e-6))
    if not cones:
        return []
    c = cones[0]
    size = min(max(c["box"][3] - c["box"][0], c["box"][4] - c["box"][1]), c["box"][5] - c["box"][2]) or 0.5
    sec = (raw.get("sections") or [None])[0]
    if sec is not None:
        pl = sec["plane"]
        host = f"section_{sec['id']}"
        view = (tuple(pl["normal"]), tuple(pl["right"]))
        right = np.asarray(pl["right"], float)
        b = np.asarray(c["box"], float)
        mid = (b[:3] + b[3:]) / 2
        p = mid + right * (float(right @ (b[3:] - b[:3])) / 2)       # where the cone meets the cutting plane
        p = p - np.asarray(pl["normal"]) * float(np.dot(p - np.asarray(pl["origin"]), pl["normal"]))
    else:
        host, view = "front", "front"
        b = np.asarray(c["box"], float)
        p = (b[:3] + b[3:]) / 2
    c2 = V.to2d(tuple(p), view)
    return [{"id": "B", "host": host, "c2": [c2[0], c2[1]], "r": max(2.5, 4 * size), "size": size,
             "face": c["face"], "feature": c["feature"]}]


def _find_place(w, h, prefer, occupied, region, step=3.0):
    """The free w x h box (lower-left corner) nearest to `prefer`, inside region, clear of occupied."""
    best, bd = None, 1e18
    y = region[1]
    while y + h <= region[3]:
        x = region[0]
        while x + w <= region[2]:
            box = [x, y, x + w, y + h]
            d = (x + w / 2 - prefer[0]) ** 2 + (y + h / 2 - prefer[1]) ** 2
            if d < bd and not any(S.overlap(box, o, 0.5) for o in occupied):
                best, bd = (x, y), d
            x += step
        y += step
    return best


# ── the check every sheet passes ───────────────────────────────────────────

def overlaps(sheet: dict) -> list:
    """Every pair of things that must not touch and do: dimension texts, frames, datum boxes, notes, the title
    block and the views' geometry. Empty on a good sheet."""
    items = []
    for g in S.groups(sheet):
        if g["role"] in ("dimension", "cutting_plane", "detail_mark"):
            for c in g["children"]:
                if c["kind"] == "text":
                    items.append((g["id"], "text", S.text_box(c)))
        elif g["role"] in ("gdt", "surface"):
            items.append((g["id"], g["role"], g["meta"].get("box") or g["bbox"]))
        elif g["role"] == "datum":
            items.append((g["id"], "datum", g["meta"].get("box") or g["bbox"]))
            if g["meta"].get("triangle"):
                items.append((g["id"], "datum triangle", g["meta"]["triangle"]))
        elif g["role"] == "note":
            items.append((g["id"], "note", g["bbox"]))
        elif g["role"] in ("view", "section", "detail"):           # the view's name ("A–A", "B (10:1)")
            items += [(g["id"] + ":label", "text", S.text_box(c)) for c in g["children"] if c["kind"] == "text"]
    views = [(g["id"], "view", _geom_box(g)) for g in S.groups(sheet) if g["role"] in ("view", "section", "detail")]
    out = []
    texts = [(i, b) for i, k, b in items if k in ("text", "note")]
    for g in S.groups(sheet, "detail_mark"):     # a detail mark's circle sits on its view: no text on it but its letter
        for c in g["children"]:
            if c["kind"] == "circle":
                cb = S.bbox(c)
                out += [(g["id"], i) for i, t in texts if not i.startswith(g["id"]) and S.overlap(cb, t, -0.05)]
    for g in S.groups(sheet):                    # a leader of a frame, a symbol or a datum crosses no text
        if g["role"] in ("gdt", "surface", "datum") and g["meta"].get("leader"):
            a, b = g["meta"]["leader"]
            out += [(g["id"], i) for i, t in texts if seg_hits(a, b, t, -0.05)]
        if g["role"] == "datum":
            ln = [c for c in g["children"] if c["kind"] == "line"]
            if ln:
                out += [(g["id"], i) for i, t in texts if seg_hits(ln[0]["a"], ln[0]["b"], t, -0.05)]
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if S.overlap(items[i][2], items[j][2], -0.05):
                out.append((items[i][0], items[j][0]))
        for vid, _k, vb in views:
            if vb and items[i][1] != "datum triangle" and S.overlap(items[i][2], vb, -0.05):   # it stands on the part
                out.append((items[i][0], vid))
        if S.overlap(items[i][2], sheet["title_box"], -0.05):
            out.append((items[i][0], "title"))
    return out


def _geom_box(g):
    out = None
    for c in g["children"]:
        if c["kind"] == "text" or c.get("layer") == "center":
            continue
        b = S.bbox(c)
        if b is None:
            continue
        out = list(b) if out is None else [min(out[0], b[0]), min(out[1], b[1]), max(out[2], b[2]), max(out[3], b[3])]
    return out
