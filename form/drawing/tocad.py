"""A 2D engineering drawing (multi-view, dimensioned) to an editable 3D design, verified against the drawing.

    from form.drawing import tocad
    out = tocad.convert("bracket.pdf")            # pure: read, views, dimensions, features, FeatureDesign source
    out["status"]                                 # "ready", "ask" (questions), "raster" (views to read) or "unreadable"
    ver = tocad.verify(out, rebuilt_views, rebuilt_measure)   # the rebuilt part drawn again, compared with the input
    res = tocad.run(st, "bracket.pdf", "Bracket")  # all of it in a Studio: the design created, then verified

The pipeline, and what each step trusts:

1. Read the sheet (form/drawing/sheetread.py): lines, circles, arcs with their line kind; words from the text
   layer (PDF), TEXT entities and DIMENSION measurements (DXF), text elements (SVG). A picture is not built from:
   it comes back as status "raster" with its views and tiles to read (form/drawing/raster.py).
2. Views: the part lines (visible and hidden) are grouped into views by touching boxes; a view is orthographic when
   most of its line length is horizontal or vertical (an isometric is not). The front view is the one that lines up
   with one view vertically and another horizontally. The projection is read from the sheet ("first angle", "third
   angle", ISO 5456-2 method E/A); when the sheet does not say, the view above or below the front is taken for the
   top view (so below means first angle) and the projection is reported as assumed.
3. Scale: the one that makes the most dimensions equal a drawn length; a stated scale ("1:2") that disagrees is a
   conflict.
4. Features: a part whose end view is a circle as wide as the part is revolved (its profile is the outline of a side
   view, bores from its hidden lines, bolt holes from the circles of the end view); anything else is the
   intersection of the views' outlines extruded through the part. Round and 45-degree corners of an outline are
   fillets and chamfers; circles are holes (two concentric: a counterbore), depths from the hidden lines of the other
   views; two half circles joined by lines are a slot.
5. Parameters: every level, diameter, radius and position is a Param. Its provenance is "specified" when its value is
   a dimension written on the drawing (the value is then the written one), "assumed" when it was measured off the
   drawn lines (the drawing's scale) or inferred (a depth no line shows). Each says where it came from.
6. Verification (verify): the rebuilt solid is projected again by the drawing generator's own hidden-line views
   (form/drawing/views.py) in the same directions and laid on the input's views; the share of the input's line
   length within 0.1 mm of a rebuilt line, and the reverse, is the overlap. Every dimension read is judged against
   the rebuilt B-rep's sizes (check.judge: its tolerance, its count). Both are reported as measured.

Never a silent guess: a drawing with too few views, views that do not line up, a dimension that no drawn length
carries, or a stated scale that disagrees comes back as status "ask" with the questions, and no design is made.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np

from . import sheetread as SR

TOL_ALIGN = 0.6          # sheet mm: two views line up when their boxes agree this closely
TOL_SNAP = 0.05          # model mm (and 0.3 % of the size): a drawn length is a written dimension within this
EXT = 0.5                # model mm: a through cut runs this far past the faces it opens
OVERLAP_TOL = 0.1        # model mm: a line of the input is matched by a rebuilt line this close

AXES = "xyz"


class Ask(Exception):
    """The drawing cannot be turned into a part without the person: missing views, conflicts."""

    def __init__(self, questions: list, facts: dict | None = None):
        super().__init__("; ".join(q["question"] for q in questions))
        self.questions = questions
        self.facts = facts or {}


def _snap_tol(v: float) -> float:
    return max(TOL_SNAP, 0.003 * abs(v))


# ── 1. views ───────────────────────────────────────────────────────────────

def _title_region(lines: list) -> list | None:
    labels = {"title", "scale", "projection", "material", "mass", "revision", "sheet", "date"}
    hits = [ln["box"] for ln in lines if ln["s"].strip().lower() in labels]
    if len(hits) < 3:
        return None
    b = np.array(hits)
    return [b[:, 0].min() - 2, b[:, 1].min() - 12, b[:, 2].max() + 60, b[:, 3].max() + 4]


def _inside(box, region, pad=0.0) -> bool:
    return region is not None and box[0] >= region[0] - pad and box[1] >= region[1] - pad and \
        box[2] <= region[2] + pad and box[3] <= region[3] + pad


def clusters(sh: dict) -> list:
    """Part lines grouped into views: [{"prims", "box", "ortho", "hatched"}], largest first."""
    region = _title_region(sh["lines"])
    part = [p for p in sh["prims"] if p["kind"] in ("visible", "hidden") and not _inside(SR.bbox(p), region)]
    n = len(part)
    if not n:
        return []
    boxes = np.array([SR.bbox(p) for p in part])
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    g = 0.3
    order = np.argsort(boxes[:, 0])
    for ii, i in enumerate(order):
        for j in order[ii + 1:]:
            if boxes[j, 0] > boxes[i, 2] + g:
                break
            if boxes[j, 1] <= boxes[i, 3] + g and boxes[i, 1] <= boxes[j, 3] + g:
                a, b = find(i), find(j)
                if a != b:
                    parent[a] = b
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    out = []
    for idx in groups.values():
        b = boxes[idx]
        out.append({"prims": [part[i] for i in idx], "box": [b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()]})
    # a group inside another's box (a hidden hole inside its view) belongs to it
    out.sort(key=lambda c: -(c["box"][2] - c["box"][0]) * (c["box"][3] - c["box"][1]))
    merged = []
    for c in out:
        host = next((m for m in merged if _inside(c["box"], m["box"], 0.3)), None)
        if host:
            host["prims"] += c["prims"]
        else:
            merged.append(c)
    hatch = [p for p in sh["prims"] if p["kind"] == "thin" and p["k"] == "line"]
    for c in merged:
        L = ax = 0.0
        for p in c["prims"]:
            if p["k"] != "line":
                continue
            d = math.dist(p["a"], p["b"])
            L += d
            if abs(p["a"][0] - p["b"][0]) < 1e-3 or abs(p["a"][1] - p["b"][1]) < 1e-3:
                ax += d
        w, h = c["box"][2] - c["box"][0], c["box"][3] - c["box"][1]
        c["ortho"] = (L == 0 or ax / L >= 0.7) and min(w, h) > 1.0
        diag = [p for p in hatch if _inside(SR.bbox(p), c["box"], 0.01) and abs(abs(p["a"][0] - p["b"][0]) -
                                                                            abs(p["a"][1] - p["b"][1])) < 0.05 * math.dist(p["a"], p["b"])]
        c["hatched"] = len(diag) >= 3
    return merged


def _projection_stated(lines: list) -> str | None:
    text = " ".join(ln["s"] for ln in lines).lower()
    first = re.search(r"first[\s-]*angle|method\s*e\b|1st\s*angle", text)
    third = re.search(r"third[\s-]*angle|method\s*a\b|3rd\s*angle", text)
    if first and not third:
        return "first"
    if third and not first:
        return "third"
    return None


VIEW_BASIS = {}


def _basis(name):
    from . import views as V
    if name not in VIEW_BASIS:
        d, x, y = V.basis(name)
        VIEW_BASIS[name] = (d, x, y)
    return VIEW_BASIS[name]


def _axis_of(vec) -> tuple[str, int]:
    i = int(np.argmax(np.abs(vec)))
    return AXES[i], (1 if vec[i] > 0 else -1)


def arrange(cl: list, lines: list) -> dict:
    """Which group is which view, and the projection. Raises Ask when the views cannot be told apart."""
    ortho = [c for c in cl if c["ortho"] and not c["hatched"]]
    sections = [c for c in cl if c["ortho"] and c["hatched"]]
    stated = _projection_stated(lines)
    T = TOL_ALIGN

    def vert(a, b):
        return abs(a["box"][0] - b["box"][0]) < T and abs(a["box"][2] - b["box"][2]) < T

    def horiz(a, b):
        return abs(a["box"][1] - b["box"][1]) < T and abs(a["box"][3] - b["box"][3]) < T
    if not ortho:
        raise Ask([{"question": "The sheet has no orthographic view I can read. Can you send the drawing with its "
                                "front, top and side views as lines?", "why": "No group of lines is a view."}])
    front, top, side = None, None, None
    for f in ortho:
        vs = [o for o in ortho if o is not f and vert(f, o)]
        hs = [o for o in ortho if o is not f and horiz(f, o)]
        if vs and hs:
            front, top, side = f, vs[0], hs[0]
            break
    assumed = []
    if front is None:
        for f in ortho:                                 # two views: a vertical or horizontal pair
            for o in ortho:
                if o is f:
                    continue
                if vert(f, o) and f["box"][1] > o["box"][1]:          # f above o
                    method = stated or "first"
                    front, top = (f, o) if method == "first" else (o, f)
                    assumed.append("which of the two stacked views is the front (the upper one in first angle, the "
                                   "lower in third)")
                    break
                if horiz(f, o) and f["box"][0] > o["box"][0]:          # f right of o
                    method = stated or "first"
                    front, side = (f, o) if method == "first" else (o, f)
                    assumed.append("which of the two side-by-side views is the front")
                    break
            if front:
                break
    if front is None:
        front = ortho[0]
    names = {}
    method = stated
    if top is not None:
        below = top["box"][3] < front["box"][1]
        if method is None:
            method = "first" if below else "third"
            assumed.append(f"the projection ({method} angle, from where the plan view sits: the sheet does not say)")
        names["top"] = top if (below == (method == "first")) else None
        if names["top"] is None:
            names.pop("top")
            names["bottom"] = top
    if side is not None:
        left = side["box"][2] < front["box"][0]
        if method is None:
            method = "first" if left else "third"
            assumed.append(f"the projection ({method} angle, taking the side view for a right-side view: the sheet "
                           "does not say)")
        names["right" if (left == (method == "first")) else "left"] = side
    names["front"] = front
    # a section aligned with the front is read like a front view whose cut edges are seen
    sec = [s for s in sections if (abs(s["box"][1] - front["box"][1]) < T and abs(s["box"][3] - front["box"][3]) < T)
           or (abs(s["box"][0] - front["box"][0]) < T and abs(s["box"][2] - front["box"][2]) < T)]
    return {"views": names, "projection": method or "first", "projection_source": "stated on the sheet" if stated else
            "assumed", "assumed": assumed, "sections": sec[:1], "ignored": len(cl) - len(names) - len(sec[:1])}


# ── 2. dimensions and scale ────────────────────────────────────────────────

def dimensions(sh: dict) -> tuple[list, str | None, float | None]:
    """Every dimension text on the sheet (outside the title block), the general tolerance class, the stated scale."""
    from . import check
    region = _title_region(sh["lines"])
    rows = []
    for ln in sh["lines"]:
        if _inside(ln["box"], region):
            continue
        p = check.parse(ln["s"])
        if p:
            p.update(read={"pdf": "pdf text", "svg": "svg text", "dxf": "dxf text"}[sh["format"]], box=ln["box"])
            rows.append(SR.scale_row(p, float(sh.get("value_factor") or 1.0)))   # an inch DXF's numbers, in mm
    have = {(r["value"], r["kind"]) for r in rows}
    for r in sh.get("dimensions") or []:              # DXF DIMENSION entities, unless their text is already read
        if (r["value"], r["kind"]) not in have:
            rows.append(r)
    text = " ".join(ln["s"] for ln in sh["lines"])
    g = check.GENERAL.search(text)
    general = g.group(1).lower() if g else None
    scale = None
    for ln in sh["lines"]:
        m = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*:\s*(\d+(?:[.,]\d+)?)\s*", ln["s"])
        if m:
            a, b = float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))
            if a > 0 and b > 0:
                scale = a / b
                break
    return rows, general, scale


def _spans(views: dict) -> dict:
    """Sheet lengths a dimension could carry, by kind: level differences of each view, diameters, radii."""
    lin, dia, rad = [], [], []
    for v in views.values():
        for k, i in (("x", 0), ("y", 1)):
            lv = sorted({round(c, 4) for p in v["prims"] if p["k"] == "line" for c in _perp_levels(p, i)}
                        | {round(c, 4) for p in v["prims"] if p["k"] in ("circle", "arc") for c in (p["c"][i],)})
            lin += [b - a for j, a in enumerate(lv) for b in lv[j + 1:]]
        for p in v["prims"]:
            if p["k"] == "circle":
                dia.append(2 * p["r"])
            elif p["k"] == "arc":
                rad.append(p["r"])
                if SR.arc_span(p) > 170:
                    dia.append(2 * p["r"])
    return {"linear": lin + dia, "diameter": dia, "radius": rad}


def _perp_levels(p, i):
    """For a line along the other axis of the sheet, its coordinate on axis i (a level a dimension can end on)."""
    a, b = p["a"], p["b"]
    j = 1 - i
    if abs(a[i] - b[i]) < 1e-3 and abs(a[j] - b[j]) > 1e-6:
        return (a[i],)
    if abs(a[j] - b[j]) < 1e-3:
        return (a[i], b[i])
    return ()


def pick_scale(rows: list, views: dict, stated: float | None) -> tuple[float, dict]:
    sp = _spans(views)
    cands = {}
    for r in rows:
        for s in sp.get(r["kind"], []):
            if r["value"] > 0 and s > 1e-6:
                k = round(s / r["value"], 4)
                if k > 1e-3:
                    cands[k] = cands.get(k, 0) + 1
    if stated:
        cands.setdefault(round(stated, 4), 0)

    def score(s):
        return sum(1 for r in rows if any(abs(x / s - r["value"]) <= _snap_tol(r["value"]) for x in sp.get(r["kind"], [])))
    if not cands:
        return (stated or 1.0), {"source": "stated" if stated else "assumed 1:1 (no dimension to check it)", "matched": 0}
    best = max(cands, key=lambda s: (score(s), s == (round(stated, 4) if stated else None), -abs(math.log(s))))
    info = {"matched": score(best), "of": len(rows)}
    if stated and abs(best - stated) > 1e-3 * stated and score(best) > score(stated):
        info["conflict"] = (f"the title block says scale {_ratio(stated)}, but the dimensions fit the lines at "
                            f"{_ratio(best)}")
    info["source"] = "stated on the sheet and checked against the dimensions" if stated and abs(best - stated) < 1e-3 * stated \
        else "from the dimensions against the drawn lines"
    return best, info


def _ratio(s: float) -> str:
    return f"{s:g}:1" if s >= 1 else f"1:{1 / s:g}"


# ── 3. view geometry in model millimetres ──────────────────────────────────

def _view_model(name: str, cl: dict, s: float, extra=()) -> dict:
    """The view's lines in model mm on its two model axes, each coordinate measured from the part's low side."""
    d, xr, yu = _basis(name)
    au, su = _axis_of(xr)
    av, sv = _axis_of(yu)
    prims = [p for p in cl["prims"]] + [dict(p, kind="hidden") for p in extra if p["kind"] == "visible"]
    box = cl["box"]
    W, H = (box[2] - box[0]) / s, (box[3] - box[1]) / s

    def P(pt):
        u, v = (pt[0] - box[0]) / s, (pt[1] - box[1]) / s
        return (u if su > 0 else W - u, v if sv > 0 else H - v)
    flip = (su < 0) != (sv < 0)
    out = []
    for p in prims:
        if p["k"] == "line":
            out.append(SR.line(P(p["a"]), P(p["b"]), p["kind"]))
        elif p["k"] == "circle":
            out.append(SR.circle(P(p["c"]), p["r"] / s, p["kind"]))
        else:
            e0, e1 = SR.arc_ends(p)
            c, q0, q1 = P(p["c"]), P(e0), P(e1)
            a0 = math.degrees(math.atan2(q0[1] - c[1], q0[0] - c[0]))
            a1 = math.degrees(math.atan2(q1[1] - c[1], q1[0] - c[0]))
            out.append(SR.arc(c, p["r"] / s, a1, a0, p["kind"]) if flip else SR.arc(c, p["r"] / s, a0, a1, p["kind"]))
    return {"name": name, "axes": (au, av), "normal": _axis_of(d)[0], "size": (W, H), "prims": out, "sheet_box": box,
            "scale": s}


def _axis_aligned(p) -> str | None:
    if p["k"] != "line":
        return None
    if abs(p["a"][1] - p["b"][1]) < 1e-3 and abs(p["a"][0] - p["b"][0]) > 1e-6:
        return "h"
    if abs(p["a"][0] - p["b"][0]) < 1e-3 and abs(p["a"][1] - p["b"][1]) > 1e-6:
        return "v"
    return None


def _merge(vals, tol=0.02) -> list:
    out = []
    for v in sorted(vals):
        if not out or v - out[-1] > tol:
            out.append(v)
    return out


def outline(view: dict) -> dict:
    """The view's silhouette: the region no path from outside crosses a visible line to reach. Round and 45-degree
    corners are closed at their sharp corner and kept as corner features. Returns the polygon (sharp corners, ccw),
    the inside cells, the levels, and the corners [{"at", "kind": fillet|chamfer, "r"|"c"}]."""
    W, H = view["size"]
    vis = [p for p in view["prims"] if p["kind"] == "visible"]
    block = []                                           # (orientation, fixed coord, lo, hi)
    corners = []
    ends = [q for p in vis if _axis_aligned(p) for q in (p["a"], p["b"])]

    def near_end(pt):
        return any(math.dist(pt, q) < 0.02 for q in ends)
    for p in vis:
        o = _axis_aligned(p)
        if o == "h":
            block.append(("h", p["a"][1], min(p["a"][0], p["b"][0]), max(p["a"][0], p["b"][0])))
        elif o == "v":
            block.append(("v", p["a"][0], min(p["a"][1], p["b"][1]), max(p["a"][1], p["b"][1])))
        elif p["k"] == "arc" and abs(SR.arc_span(p) - 90) < 2:
            e0, e1 = SR.arc_ends(p)
            c, r = p["c"], p["r"]
            if not (near_end(e0) and near_end(e1)):
                continue
            d0 = ((e0[0] - c[0]) / r, (e0[1] - c[1]) / r)
            d1 = ((e1[0] - c[0]) / r, (e1[1] - c[1]) / r)
            k = (c[0] + r * (d0[0] + d1[0]), c[1] + r * (d0[1] + d1[1]))
            for e in (e0, e1):
                if abs(e[0] - k[0]) < abs(e[1] - k[1]):
                    block.append(("v", k[0], min(e[1], k[1]), max(e[1], k[1])))
                else:
                    block.append(("h", k[1], min(e[0], k[0]), max(e[0], k[0])))
            corners.append({"at": k, "kind": "fillet", "r": r})
        elif p["k"] == "line":
            a, b = p["a"], p["b"]
            if not (near_end(a) and near_end(b)):
                continue
            ha = any(_axis_aligned(q) == "h" and any(math.dist(a, z) < 0.02 for z in (q["a"], q["b"])) for q in vis)
            k = (b[0], a[1]) if ha else (a[0], b[1])
            block.append(("h", k[1], min(a[0], b[0]), max(a[0], b[0])))
            block.append(("v", k[0], min(a[1], b[1]), max(a[1], b[1])))
            dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
            corners.append({"at": k, "kind": "chamfer", "c": (dx + dy) / 2, "legs": (dx, dy)})
    U = _merge([0.0, W] + [b[1] for b in block if b[0] == "v"] + [x for b in block if b[0] == "h" for x in b[2:]])
    V = _merge([0.0, H] + [b[1] for b in block if b[0] == "h"] + [y for b in block if b[0] == "v" for y in b[2:]])
    U = [U[0] - 1] + U + [U[-1] + 1]
    V = [V[0] - 1] + V + [V[-1] + 1]
    nu, nv = len(U) - 1, len(V) - 1

    def blocked(o, at, lo, hi):
        mid = (lo + hi) / 2
        return any(b[0] == o and abs(b[1] - at) < 0.02 and b[2] - 0.02 <= mid <= b[3] + 0.02 for b in block)
    seen = np.zeros((nu, nv), bool)
    stack = [(0, 0)]
    seen[0, 0] = True
    while stack:
        i, j = stack.pop()
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a, b = i + di, j + dj
            if not (0 <= a < nu and 0 <= b < nv) or seen[a, b]:
                continue
            if di:
                x = U[max(i, a)]
                if blocked("v", x, V[j], V[j + 1]):
                    continue
            else:
                y = V[max(j, b)]
                if blocked("h", y, U[i], U[i + 1]):
                    continue
            seen[a, b] = True
            stack.append((a, b))
    inside = ~seen
    return {"U": U, "V": V, "inside": inside, "corners": corners, "polygons": _loops(U, V, inside),
            "full": bool(inside[1:-1, 1:-1].all()) and not corners}


def _loops(U, V, inside) -> list:
    """Boundary loops of the inside cells, counter-clockwise, collinear points dropped."""
    nu, nv = inside.shape
    edges = {}
    for i in range(nu):
        for j in range(nv):
            if not inside[i, j]:
                continue
            if j == 0 or not inside[i, j - 1]:
                edges[(i, j)] = (i + 1, j)
            if i == nu - 1 or not inside[i + 1, j]:
                edges[(i + 1, j)] = (i + 1, j + 1)
            if j == nv - 1 or not inside[i, j + 1]:
                edges[(i + 1, j + 1)] = (i, j + 1)
            if i == 0 or not inside[i - 1, j]:
                edges[(i, j + 1)] = (i, j)
    loops = []
    while edges:
        start, nxt = edges.popitem()
        loop = [start]
        cur = nxt
        guard = 0
        while cur != start and cur in edges and guard < 100000:
            loop.append(cur)
            cur = edges.pop(cur)
            guard += 1
        pts = [(U[i], V[j]) for i, j in loop]
        clean = []
        for k, p in enumerate(pts):
            a, b = pts[k - 1], pts[(k + 1) % len(pts)]
            if (abs(a[0] - p[0]) < 1e-9 and abs(b[0] - p[0]) < 1e-9) or (abs(a[1] - p[1]) < 1e-9 and abs(b[1] - p[1]) < 1e-9):
                continue
            clean.append(p)
        if len(clean) >= 4:
            loops.append(clean)
    loops.sort(key=lambda L: -abs(_area(L)))
    return loops


def _area(L) -> float:
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(L, L[1:] + L[:1]))


# ── 4. features ────────────────────────────────────────────────────────────

def _hidden_ranges(views: dict, axis: str, at: dict, r: float) -> list:
    """Along `axis`, the ranges hidden (or cut) lines show for a cylinder of radius r whose axis passes through `at`
    (model coordinates on the other two axes): lines parallel to `axis` at at[b] - r and at[b] + r in a view."""
    out = []
    for v in views.values():
        if axis not in v["axes"]:
            continue
        ia = v["axes"].index(axis)
        ib = 1 - ia
        b_ax = v["axes"][ib]
        if b_ax not in at:
            continue
        found = {}
        for p in v["prims"]:
            if p["kind"] != "hidden" or _axis_aligned(p) != ("h" if ia == 0 else "v"):
                continue
            bc = p["a"][ib]
            for side in (-1, 1):
                if abs(bc - (at[b_ax] + side * r)) < 0.03:
                    lo, hi = sorted((p["a"][ia], p["b"][ia]))
                    found.setdefault(side, []).append((lo, hi))
        if 1 in found and -1 in found:
            for lo, hi in _union(found[1] + found[-1]):
                out.append((round(lo, 4), round(hi, 4), v["name"]))
    return out


def _union(rs) -> list:
    out = []
    for lo, hi in sorted(rs):
        if out and lo <= out[-1][1] + 0.02:
            out[-1] = (out[-1][0], max(out[-1][1], hi))
        else:
            out.append((lo, hi))
    return out


def _material(views: dict, outlines: dict, axis: str, at: dict) -> list:
    """Intervals along `axis` where the silhouettes say there is material at the point `at`."""
    res = None
    for name, v in views.items():
        if axis not in v["axes"]:
            continue
        ia = v["axes"].index(axis)
        b_ax = v["axes"][1 - ia]
        if b_ax not in at:
            continue
        o = outlines[name]
        G = (o["U"], o["V"])
        bi = next((k for k in range(len(G[1 - ia]) - 1) if G[1 - ia][k] - 1e-6 <= at[b_ax] <= G[1 - ia][k + 1] + 1e-6), None)
        if bi is None:
            continue
        ivs = []
        for k in range(len(G[ia]) - 1):
            cell = o["inside"][k, bi] if ia == 0 else o["inside"][bi, k]
            if cell:
                ivs.append((G[ia][k], G[ia][k + 1]))
        ivs = _union(ivs)
        res = ivs if res is None else [(max(a, c), min(b, d)) for a, b in res for c, d in ivs if min(b, d) > max(a, c)]
    return res or []


def _circle_groups(view: dict) -> list:
    """Full visible circles of a view, concentric ones together: [{"c", "radii"}]."""
    cs = [p for p in view["prims"] if p["k"] == "circle" and p["kind"] == "visible"]
    groups = []
    for c in cs:
        g = next((g for g in groups if math.dist(g["c"], c["c"]) < 0.02), None)
        if g:
            if all(abs(r - c["r"]) > 0.01 for r in g["radii"]):
                g["radii"].append(c["r"])
        else:
            groups.append({"c": c["c"], "radii": [c["r"]]})
    for g in groups:
        g["radii"].sort()
    return groups


def _slots(view: dict) -> list:
    arcs = [p for p in view["prims"] if p["k"] == "arc" and p["kind"] == "visible" and abs(SR.arc_span(p) - 180) < 3]
    out, used = [], set()
    for i, a in enumerate(arcs):
        for j, b in enumerate(arcs):
            if j <= i or i in used or j in used or abs(a["r"] - b["r"]) > 0.01:
                continue
            d = (b["c"][0] - a["c"][0], b["c"][1] - a["c"][1])
            L = math.hypot(*d)
            if L < 1e-3 or (abs(d[0]) > 1e-3 and abs(d[1]) > 1e-3):
                continue
            mid_a = (a["a0"] + 90) % 360
            ang = math.degrees(math.atan2(-d[1], -d[0])) % 360         # a's bulge points away from b
            if min(abs(mid_a - ang), 360 - abs(mid_a - ang)) > 5:
                continue
            used |= {i, j}
            out.append({"a": a["c"], "b": b["c"], "r": a["r"]})
    return out


def recognise(views: dict) -> dict:
    """The part as features in model coordinates (each axis from 0 at the part's low side)."""
    size = {}
    for v in views.values():
        for k, ax in enumerate(v["axes"]):
            size.setdefault(ax, []).append(v["size"][k])
    conflicts = []
    for ax, vals in size.items():
        if max(vals) - min(vals) > max(0.05, 0.005 * max(vals)):
            conflicts.append({"question": f"The views do not agree on the part's {ax.upper()} size ("
                                          + ", ".join(f"{x:.2f}" for x in vals) + " mm). Which view is right?",
                              "why": "Views of one part must line up."})
    if conflicts:
        raise Ask(conflicts)
    W = {ax: float(np.mean(vals)) for ax, vals in size.items()}
    missing = [ax for ax in AXES if ax not in W]
    outlines = {n: outline(v) for n, v in views.items()}
    # revolved: an end view whose outer circle is as wide as the view, both ways
    for n, v in views.items():
        Wu, Wv = v["size"]
        for g in _circle_groups(v):
            R = g["radii"][-1]
            if abs(2 * R - Wu) < 0.05 and abs(2 * R - Wv) < 0.05 and math.dist(g["c"], (Wu / 2, Wv / 2)) < 0.05:
                prof = next((q for q in views.values() if v["normal"] in q["axes"]), None)
                if prof is not None:
                    return _revolve(views, outlines, n, prof["name"], W)
    if missing:
        raise Ask([{"question": "The drawing shows the part in " + ", ".join(sorted(views)) + " only: its "
                                + " and ".join(a.upper() for a in missing) + " size is in no view. Can you send the "
                                "missing view, or tell me that size?", "why": "A prismatic part needs three views."}])
    if len(views) < 3:
        raise Ask([{"question": "Only " + " and ".join(sorted(views)) + " views are drawn. Is the part the same "
                                "shape through its depth (a plain extrusion), or is there a third view?",
                    "why": "Two views of a prismatic part leave the third outline unknown."}])
    return _prismatic(views, outlines, W)


def _prismatic(views, outlines, W) -> dict:
    model = {"route": "prismatic", "size": W, "profiles": [], "corners": [], "holes": [], "slots": [],
             "inferred": []}
    for n, v in views.items():
        o = outlines[n]
        if not o["full"] and o["polygons"] and not (len(o["polygons"][0]) == 4 and abs(abs(_area(o["polygons"][0])) - W[v["axes"][0]] * W[v["axes"][1]]) < 1e-3 * W[v["axes"][0]] * W[v["axes"][1]]):
            if len(o["polygons"]) > 1:
                model["inferred"].append(f"{n} view: {len(o['polygons']) - 1} enclosed region(s) of the outline are "
                                         "taken as solid (a window through the part is not read)")
            model["profiles"].append({"view": n, "axes": v["axes"], "normal": v["normal"], "poly": o["polygons"][0]})
        for c in o["corners"]:
            model["corners"].append({"view": n, "axes": v["axes"], "normal": v["normal"], **c})
    for n, v in views.items():
        N = v["normal"]
        a, b = v["axes"]
        for g in _circle_groups(v):
            at = {a: g["c"][0], b: g["c"][1]}
            # only circles inside the outline are holes
            if not (0 < g["c"][0] < W[a] and 0 < g["c"][1] < W[b]):
                continue
            mat = _material(views, outlines, N, at)
            segs = []
            for r in g["radii"]:
                hr = _hidden_ranges(views, N, at, r)
                segs.append({"r": r, "ranges": [(lo, hi) for lo, hi, _ in hr], "evidence": sorted({w for *_, w in hr})})
            hole = {"view": n, "axis": N, "at": at, "segs": segs, "material": mat}
            smallest = segs[0]
            if not smallest["ranges"]:
                hole["through"] = True
                model["inferred"].append(f"hole Ø{2 * smallest['r']:.2f} ({n} view): no hidden line shows its depth; "
                                         "taken as through the material (assumed)")
            model["holes"].append(hole)
        for sl in _slots(v):
            at = {a: (sl["a"][0] + sl["b"][0]) / 2, b: (sl["a"][1] + sl["b"][1]) / 2}
            hr = _hidden_ranges(views, N, at, sl["r"])
            model["slots"].append({"view": n, "axis": N, "a": sl["a"], "b": sl["b"], "r": sl["r"], "axes": (a, b),
                                   "ranges": [(lo, hi) for lo, hi, _ in hr], "material": _material(views, outlines, N, at)})
            if not hr:
                model["inferred"].append(f"slot {2 * sl['r']:.2f} wide ({n} view): taken as through (assumed)")
    return model


def _revolve(views, outlines, end_name, prof_name, W) -> dict:
    ev, pv = views[end_name], views[prof_name]
    N = ev["normal"]
    ia = pv["axes"].index(N)
    ib = 1 - ia
    b_ax = pv["axes"][ib]
    cb = W[b_ax] / 2
    o = outlines[prof_name]
    G = (o["U"], o["V"])
    A, B = G[ia], G[ib]
    steps = []
    for k in range(len(A) - 1):
        top = None
        for m in range(len(B) - 1):
            cell = o["inside"][k, m] if ia == 0 else o["inside"][m, k]
            if cell and B[m + 1] > cb + 1e-6:
                top = B[m + 1]
        if top is not None:
            R = round(top - cb, 4)
            if steps and abs(steps[-1][2] - R) < 1e-4 and abs(steps[-1][1] - A[k]) < 1e-6:
                steps[-1][1] = A[k + 1]
            else:
                steps.append([A[k], A[k + 1], R])
    corners = []
    for c in o["corners"]:
        a_at, b_at = c["at"][ia], c["at"][ib]
        if b_at > cb + 1e-6:
            corners.append({**c, "axial": a_at, "radius": b_at - cb})
    bores = []
    egs = _circle_groups(ev)
    cen = (W[ev["axes"][0]] / 2, W[ev["axes"][1]] / 2)
    radii = sorted({r for g in egs if math.dist(g["c"], cen) < 0.05 for r in g["radii"]})
    inferred = []
    for r in radii:
        hr = _hidden_ranges({prof_name: pv}, N, {b_ax: cb}, r)
        for lo, hi, _ in hr:
            bores.append({"r": r, "lo": lo, "hi": hi})
    holes = []
    pat = {}
    for g in egs:
        d = math.dist(g["c"], cen)
        if d < 0.05:
            continue
        key = next((k for k in pat if abs(k[0] - g["radii"][0]) < 0.02 and abs(k[1] - d) < 0.05), None)
        pat.setdefault(key or (g["radii"][0], d), []).append(g)
    for (r, d), gs in pat.items():
        angs = sorted(math.degrees(math.atan2(g["c"][1] - cen[1], g["c"][0] - cen[0])) % 360 for g in gs)
        n = len(angs)
        gaps = [(angs[(i + 1) % n] - angs[i]) % 360 or 360 for i in range(n)]
        if max(gaps) - min(gaps) > 0.5:
            inferred.append(f"{n} holes Ø{2 * r:g} on a {2 * d:g} circle are not evenly spaced; left out")
            continue
        ranges = []
        for g in gs:
            pc = g["c"]
            proj = (pc[ev["axes"].index(b_ax)] if b_ax in ev["axes"] else cb)
            hr = _hidden_ranges({prof_name: pv}, N, {b_ax: proj}, r)
            ranges += [(lo, hi) for lo, hi, _ in hr]
        ranges = _union(ranges)
        if not ranges:
            mats = [(s[0], s[1]) for s in steps if s[2] >= d + r - 1e-6]
            ranges = _union(mats)[:1]
            inferred.append(f"bolt holes Ø{2 * r:g}: no hidden line shows their depth; taken through the flange "
                            "(assumed)")
        holes.append({"r": r, "pcd_r": d, "n": n, "a0": angs[0], "ranges": ranges, "end_axes": ev["axes"]})
    return {"route": "revolve", "axis": N, "size": W, "steps": steps, "corners": corners, "bores": bores,
            "holes": holes, "inferred": inferred, "end_view": end_name, "profile_view": prof_name}


# ── 5. parameters ──────────────────────────────────────────────────────────

class Book:
    """Parameters with their provenance: a value that equals a written dimension takes that number, specified."""

    def __init__(self, dims: list):
        self.dims = dims
        self.params = []
        self.used = set()

    def match(self, value: float, kinds) -> dict | None:
        best = None
        for i, d in enumerate(self.dims):
            if d["kind"] in kinds and abs(d["value"] - value) <= _snap_tol(value):
                if best is None or abs(d["value"] - value) < abs(self.dims[best]["value"] - value):
                    best = i
        return None if best is None else {**self.dims[best], "_i": best}

    def add(self, key, label, value, feature, kinds=("linear",), group="form", step=None, force_assumed=False,
            why_assumed="measured off the drawn lines"):
        m = None if force_assumed else self.match(value, kinds)
        if m:
            self.used.add(m["_i"])
            v = float(m["value"]) * (0.5 if m["kind"] == "diameter" and kinds == ("radius",) else 1.0)
            prov, doc = "specified", f"read from the drawing: the dimension \"{m['text']}\""
        else:
            v = round(float(value), 2)
            prov, doc = "assumed", f"not written on the drawing: {why_assumed}"
        unit = "mm" if "count" not in kinds and "angle" not in kinds else ("" if "count" in kinds else "°")
        lo = 0.0 if unit != "" else 1
        hi = max(4 * abs(v) + 10, 10) if unit != "°" else 360
        self.params.append({"key": key, "label": label, "value": v, "min": lo, "max": round(hi, 1),
                            "step": step or (1 if unit == "" else 0.1 if unit == "mm" else 1), "unit": unit,
                            "group": group, "feature": feature, "doc": doc, "provenance": prov})
        return v

    def add_level_axis(self, ax: str, levels: list, feature: str) -> list:
        """Levels 1..n of an axis (level 0 = 0): each written as an offset from 0, a step from the level before, or
        from any earlier level, whichever a dimension states. Returns the code lines that compute them."""
        code = [f"        {ax} = [{', '.join(['0.0'] * len(levels))}]"]
        for i in range(1, len(levels)):
            off = levels[i] - levels[0]
            choice = None
            if self.match(off, ("linear",)):
                choice = ("off", off, None)
            else:
                for j in range(i - 1, -1, -1):
                    if self.match(levels[i] - levels[j], ("linear",)):
                        choice = ("from", levels[i] - levels[j], j)
                        break
            if choice is None:
                choice = ("off", off, None)
            key = f"{ax}{i}"
            if choice[0] == "off":
                self.add(key, f"{ax.upper()} level {i} (from the {ax.upper()}-low face)", choice[1], feature)
                code.append(f"        {ax}[{i}] = v[\"{key}\"]")
            else:
                self.add(key, f"{ax.upper()} level {i} (step from level {choice[2]})", choice[1], feature)
                code.append(f"        {ax}[{i}] = {ax}[{choice[2]}] + v[\"{key}\"]")
        return code


def _lvl_index(levels, x) -> int | None:
    for i, L in enumerate(levels):
        if abs(L - x) < 0.02:
            return i
    return None


def _levels_for(model) -> dict:
    """Every level a feature needs, per axis, sorted: the outline corners and the hole depth ends that are faces."""
    W = model["size"]
    lv = {ax: {0.0, round(W[ax], 4)} for ax in AXES}
    for pr in model["profiles"]:
        for p in pr["poly"]:
            lv[pr["axes"][0]].add(round(p[0], 4))
            lv[pr["axes"][1]].add(round(p[1], 4))
    for c in model["corners"]:
        lv[c["axes"][0]].add(round(c["at"][0], 4))
        lv[c["axes"][1]].add(round(c["at"][1], 4))
    for h in model["holes"]:
        for lo, hi in h["material"]:
            lv[h["axis"]] |= {round(lo, 4), round(hi, 4)}
    for s in model["slots"]:
        for lo, hi in s["material"]:
            lv[s["axis"]] |= {round(lo, 4), round(hi, 4)}
    return {ax: _merge(sorted(v)) for ax, v in lv.items()}


HEADER = '''"""{title}: rebuilt from the drawing {source} by Form Studio (drawing_to_cad).

Every size is a parameter. "specified": the value is a dimension written on the drawing. "assumed": measured off the
drawn lines at the drawing's scale, or inferred where no line shows it (each parameter's note says which).
"""
from build123d import Align, Axis, Cylinder, GeomType, Polyline, Pos, Rot, SlotCenterPoint, Vector, chamfer, extrude, \\
    fillet, make_face, revolve, Plane

from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param

AX = "xyz"
EXT = {ext}                       # a through cut runs this far past the faces it opens (mm)


def _p3(pts, axes, at=0.0):
    """2D points on two model axes, as 3D points with the third axis at `at`."""
    out = []
    for p in pts:
        q = [at, at, at]
        q[AX.index(axes[0])], q[AX.index(axes[1])] = p[0], p[1]
        out.append(Vector(*q))
    return out


def _dir(ax, sign=1.0):
    d = [0.0, 0.0, 0.0]
    d[AX.index(ax)] = sign
    return Vector(*d)


def _prism(pts, axes, normal, lo, hi):
    """A polygon on two axes, extruded along the third from lo to hi."""
    face = make_face(Polyline(*_p3(pts, axes, lo), close=True))
    return extrude(face, amount=hi - lo, dir=_dir(normal))


def _cyl(axis, at, r, lo, hi):
    """A cylinder of radius r along `axis` from lo to hi, its axis through `at` (the other two coordinates)."""
    c = Cylinder(r, hi - lo, align=(Align.CENTER, Align.CENTER, Align.MIN))
    if axis == "x":
        c = Rot(0, 90, 0) * c
    elif axis == "y":
        c = Rot(-90, 0, 0) * c
    q = [0.0, 0.0, 0.0]
    q[AX.index(axis)] = lo
    for k, v in at.items():
        q[AX.index(k)] = v
    return Pos(*q) * c


def _edges_along(body, axis, at):
    """Straight edges of the body parallel to `axis` whose other two coordinates are `at`."""
    out = []
    for e in body.edges().filter_by(GeomType.LINE):
        d = e.tangent_at(0.5)
        if abs(abs((d.X, d.Y, d.Z)[AX.index(axis)]) - 1) > 1e-6:
            continue
        c = (e.center().X, e.center().Y, e.center().Z)
        if all(abs(c[AX.index(k)] - v) < 1e-3 for k, v in at.items()):
            out.append(e)
    return out


def _circles_at(body, axial, r):
    """Circular edges of a revolved body (axis Z) at height `axial` with radius r."""
    return [e for e in body.edges().filter_by(GeomType.CIRCLE)
            if abs(e.center().Z - axial) < 1e-3 and abs(e.radius - r) < 1e-3]


'''


def _pyf(x) -> str:
    return repr(round(float(x), 4))


def source(model: dict, book: Book, title: str, src_name: str) -> tuple[str, dict]:
    if model["route"] == "revolve":
        body = _src_revolve(model, book)
    else:
        body = _src_prismatic(model, book)
    ids = re.findall(r"    def (\w+)\(self, v, body\)", body["methods"])
    for p in book.params:
        if p["feature"] not in ids:
            p["feature"] = ids[0]
    params = "\n".join(
        f'        Param({p["key"]!r}, {p["label"]!r}, {p["value"]!r}, {p["min"]!r}, {p["max"]!r}, {p["step"]!r}, '
        f'{p["unit"]!r}, {p["group"]!r}, {p["feature"]!r}, {p["doc"]!r}, {p["provenance"]!r}),'
        for p in book.params)
    head = HEADER.format(title=title, source=src_name.replace('"', "'"), ext=EXT)
    cls = (f"class Design(FeatureDesign):\n    title, summary = {title!r}, {('Rebuilt from the drawing ' + src_name)!r}\n"
           f"    params = [\n{params}\n    ]\n\n")
    return head + body["tables"] + "\n\n" + cls + body["methods"], {p["key"]: p["value"] for p in book.params}


def _src_prismatic(model, book) -> dict:
    levels = _levels_for(model)
    tables, methods = [], []
    setup = ["    def setup(self, v):"]
    for ax in AXES:
        setup += book.add_level_axis(ax, levels[ax], "body")
    setup.append("        return {\"x\": x, \"y\": y, \"z\": z}")
    methods.append("\n".join(setup) + "\n")
    feats = []
    for k, pr in enumerate(model["profiles"]):
        a, b = pr["axes"]
        idx = [(_lvl_index(levels[a], p[0]), _lvl_index(levels[b], p[1])) for p in pr["poly"]]
        name = f"PROFILE_{pr['view'].upper()}"
        tables.append(f"{name} = {idx!r}          # the {pr['view']} view's outline, as level indices on {a}, {b}")
        feats.append((f"{pr['view']}_outline", f"{pr['view'].capitalize()} outline",
                      f"        c = self.ctx\n        pts = [(c[{a!r}][i], c[{b!r}][j]) for i, j in {name}]\n"
                      f"        s = _prism(pts, ({a!r}, {b!r}), {pr['normal']!r}, 0.0, c[{pr['normal']!r}][-1])\n"
                      + ("        return s\n" if k == 0 else "        return body & s\n")))
    if not feats:
        feats.append(("body", "Body", "        c = self.ctx\n        pts = [(c['x'][0], c['z'][0]), (c['x'][-1], c['z'][0]), "
                      "(c['x'][-1], c['z'][-1]), (c['x'][0], c['z'][-1])]\n"
                      "        return _prism(pts, ('x', 'z'), 'y', 0.0, c['y'][-1])\n"))
    for k, c in enumerate(model["corners"], 1):
        a, b = c["axes"]
        ia, ib = _lvl_index(levels[a], c["at"][0]), _lvl_index(levels[b], c["at"][1])
        if c["kind"] == "fillet":
            book.add(f"r{k}", f"Corner radius {k} ({c['view']} view)", c["r"], f"round_{k}", kinds=("radius",))
            op = f"fillet(edges, v[\"r{k}\"])"
            label = f"Round {k}"
        else:
            book.add(f"c{k}", f"Chamfer {k} ({c['view']} view)", c["c"], f"round_{k}",
                     why_assumed="measured off the drawn lines (a chamfer's leg)")
            op = f"chamfer(edges, v[\"c{k}\"])"
            label = f"Chamfer {k}"
        feats.append((f"round_{k}", label,
                      f"        c = self.ctx\n        edges = _edges_along(body, {c['normal']!r}, "
                      f"{{{a!r}: c[{a!r}][{ia}], {b!r}: c[{b!r}][{ib}]}})\n"
                      f"        return {op} if edges else body\n"))
    for k, h in enumerate(model["holes"], 1):
        N = h["axis"]
        fid = f"hole_{k}"
        at_code = []
        for ax, val in h["at"].items():
            Wa = model["size"][ax]
            if abs(val - Wa / 2) < 0.02:
                at_code.append(f"{ax!r}: c[{ax!r}][-1] / 2")
            elif book.match(Wa - val, ("linear",)) and not book.match(val, ("linear",)):
                book.add(f"h{k}_{ax}", f"Hole {k} {ax.upper()} from the {ax.upper()}-high face", Wa - val, fid)
                at_code.append(f"{ax!r}: c[{ax!r}][-1] - v[\"h{k}_{ax}\"]")
            else:
                book.add(f"h{k}_{ax}", f"Hole {k} {ax.upper()} position", val, fid)
                at_code.append(f"{ax!r}: v[\"h{k}_{ax}\"]")
        lines = [f"        c = self.ctx\n        at = {{{', '.join(at_code)}}}"]
        L = levels[N]
        segs = h["segs"]
        for si, sg in enumerate(segs):
            key = f"h{k}_d" if si == 0 else f"h{k}_d{si + 1}"
            book.add(key, f"Hole {k} diameter" + ("" if si == 0 else f" {si + 1} (counterbore)"), 2 * sg["r"], fid,
                     kinds=("diameter",))
            rngs = sg["ranges"] or (h["material"][-1:] if h["material"] else [(0.0, model["size"][N])])
            for ri, (lo, hi) in enumerate(_union(rngs)):
                ilo, ihi = _lvl_index(L, lo), _lvl_index(L, hi)
                if ilo is not None and ihi is not None:
                    lo_c, hi_c = f"c[{N!r}][{ilo}] - EXT", f"c[{N!r}][{ihi}] + EXT"
                elif ihi is not None:
                    dk = f"h{k}_depth{si + 1}" + (f"_{ri + 1}" if ri else "")
                    book.add(dk, f"Hole {k} depth {si + 1}", hi - lo, fid)
                    lo_c, hi_c = f"c[{N!r}][{ihi}] - v[\"{dk}\"]", f"c[{N!r}][{ihi}] + EXT"
                elif ilo is not None:
                    dk = f"h{k}_depth{si + 1}" + (f"_{ri + 1}" if ri else "")
                    book.add(dk, f"Hole {k} depth {si + 1}", hi - lo, fid)
                    lo_c, hi_c = f"c[{N!r}][{ilo}] - EXT", f"c[{N!r}][{ilo}] + v[\"{dk}\"]"
                else:
                    ok = f"h{k}_from{si + 1}" + (f"_{ri + 1}" if ri else "")
                    dk = f"h{k}_depth{si + 1}" + (f"_{ri + 1}" if ri else "")
                    book.add(ok, f"Hole {k} start {si + 1}", lo, fid)
                    book.add(dk, f"Hole {k} depth {si + 1}", hi - lo, fid)
                    lo_c, hi_c = f"v[\"{ok}\"]", f"v[\"{ok}\"] + v[\"{dk}\"]"
                lines.append(f"        body = body - _cyl({N!r}, at, v[\"{key}\"] / 2, {lo_c}, {hi_c})")
        lines.append("        return body\n")
        cb = len(segs) > 1
        feats.append((fid, f"{'Counterbored hole' if cb else 'Hole'} {k}", "\n".join(lines)))
    for k, s in enumerate(model["slots"], 1):
        a, b = s["axes"]
        N = s["axis"]
        fid = f"slot_{k}"
        book.add(f"s{k}_w", f"Slot {k} width", 2 * s["r"], fid, kinds=("diameter", "linear"))
        L = math.dist(s["a"], s["b"])
        book.add(f"s{k}_len", f"Slot {k} centre distance", L, fid)
        ca = ((s["a"][0] + s["b"][0]) / 2, (s["a"][1] + s["b"][1]) / 2)
        book.add(f"s{k}_{a}", f"Slot {k} {a.upper()} position", ca[0], fid)
        book.add(f"s{k}_{b}", f"Slot {k} {b.upper()} position", ca[1], fid)
        along = 0 if abs(s["a"][1] - s["b"][1]) < 1e-3 else 1
        rng = (_union(s["ranges"]) or s["material"][-1:] or [(0.0, model["size"][N])])[0]
        ilo, ihi = _lvl_index(levels[N], rng[0]), _lvl_index(levels[N], rng[1])
        lo_c = f"c[{N!r}][{ilo}] - EXT" if ilo is not None else _pyf(rng[0])
        hi_c = f"c[{N!r}][{ihi}] + EXT" if ihi is not None else _pyf(rng[1])
        feats.append((fid, f"Slot {k}",
                      f"        c = self.ctx\n        d = v[\"s{k}_len\"] / 2\n"
                      f"        p0 = (v[\"s{k}_{a}\"] - d, v[\"s{k}_{b}\"]) if {along} == 0 else (v[\"s{k}_{a}\"], v[\"s{k}_{b}\"] - d)\n"
                      f"        p1 = (v[\"s{k}_{a}\"] + d, v[\"s{k}_{b}\"]) if {along} == 0 else (v[\"s{k}_{a}\"], v[\"s{k}_{b}\"] + d)\n"
                      f"        cut = None\n"
                      f"        for q in (p0, p1):\n"
                      f"            cy = _cyl({N!r}, {{{a!r}: q[0], {b!r}: q[1]}}, v[\"s{k}_w\"] / 2, {lo_c}, {hi_c})\n"
                      f"            cut = cy if cut is None else cut + cy\n"
                      f"        w = v[\"s{k}_w\"] / 2\n"
                      f"        box = [(p0[0] - w * {along}, p0[1] - w * (1 - {along})), (p1[0] + w * {along}, p0[1] - w * (1 - {along})),\n"
                      f"               (p1[0] + w * {along}, p1[1] + w * (1 - {along})), (p0[0] - w * {along}, p1[1] + w * (1 - {along}))]\n"
                      f"        cut = cut + _prism(box, ({a!r}, {b!r}), {N!r}, {lo_c}, {hi_c})\n"
                      f"        return body - cut\n"))
    for fid, label, code in feats:
        methods.append(f"    @feature({label!r})\n    def {fid}(self, v, body):\n{code}")
    return {"tables": "\n".join(tables), "methods": "\n".join(methods)}


def _src_revolve(model, book) -> dict:
    steps = model["steps"]
    axial = _merge(sorted({round(s[0], 4) for s in steps} | {round(s[1], 4) for s in steps}
                          | {round(c["axial"], 4) for c in model["corners"]}
                          | {round(x, 4) for b in model["bores"] for x in (b["lo"], b["hi"])}
                          | {round(x, 4) for h in model["holes"] for r in h["ranges"] for x in r}))
    a0 = axial[0]
    axial = [x - a0 for x in axial]
    setup = ["    def setup(self, v):"] + book.add_level_axis("a", axial, "profile")
    diams = sorted({round(2 * s[2], 4) for s in steps})
    dkey = {}
    for i, d in enumerate(diams, 1):
        book.add(f"d{i}", f"Diameter {i}", d, "profile", kinds=("diameter",))
        dkey[d] = f"d{i}"
    setup.append("        return {\"a\": a}")
    tables = []
    prof = []
    for s in steps:
        prof.append((_lvl_index(axial, s[0] - a0), _lvl_index(axial, s[1] - a0), dkey[round(2 * s[2], 4)]))
    tables.append(f"STEPS = {prof!r}          # (from level, to level, diameter parameter) along the axis")
    feats = [("profile", "Turned profile",
              "        c = self.ctx\n        a = c[\"a\"]\n        pts = [(0.0, a[STEPS[0][0]])]\n"
              "        for i, j, d in STEPS:\n            pts += [(v[d] / 2, a[i]), (v[d] / 2, a[j])]\n"
              "        pts.append((0.0, a[STEPS[-1][1]]))\n"
              "        face = make_face(Polyline(*[Vector(r, 0.0, z) for r, z in pts], close=True))\n"
              "        return revolve(face, Axis.Z, 360)\n")]
    for k, c in enumerate(model["corners"], 1):
        ia = _lvl_index(axial, c["axial"] - a0)
        dk = dkey.get(round(2 * c["radius"], 4))
        if dk is None or ia is None:
            model["inferred"].append(f"a corner at radius {c['radius']:.2f} is not on a step; left sharp")
            continue
        if c["kind"] == "fillet":
            book.add(f"r{k}", f"Round {k}", c["r"], f"edge_{k}", kinds=("radius",))
            op, lab = f"fillet(edges, v[\"r{k}\"])", f"Round {k}"
        else:
            book.add(f"c{k}", f"Chamfer {k}", c["c"], f"edge_{k}", why_assumed="measured off the drawn lines")
            op, lab = f"chamfer(edges, v[\"c{k}\"])", f"Chamfer {k}"
        feats.append((f"edge_{k}", lab, f"        edges = _circles_at(body, self.ctx[\"a\"][{ia}], v[{dk!r}] / 2)\n"
                                        f"        return {op} if edges else body\n"))
    for k, b in enumerate(model["bores"], 1):
        book.add(f"bore{k}_d", f"Bore {k} diameter", 2 * b["r"], f"bore_{k}", kinds=("diameter",))
        ilo, ihi = _lvl_index(axial, b["lo"] - a0), _lvl_index(axial, b["hi"] - a0)
        feats.append((f"bore_{k}", f"Bore {k}",
                      f"        a = self.ctx[\"a\"]\n        return body - _cyl(\"z\", {{}}, v[\"bore{k}_d\"] / 2, "
                      f"a[{ilo}] - EXT, a[{ihi}] + EXT)\n"))
    for k, h in enumerate(model["holes"], 1):
        fid = f"holes_{k}"
        book.add(f"bh{k}_d", f"Hole circle {k}: hole diameter", 2 * h["r"], fid, kinds=("diameter",))
        book.add(f"bh{k}_pcd", f"Hole circle {k}: pitch circle diameter", 2 * h["pcd_r"], fid,
                 kinds=("diameter", "linear"))
        book.add(f"bh{k}_n", f"Hole circle {k}: count", h["n"], fid, kinds=("count",),
                 force_assumed=True, why_assumed="counted on the end view")
        if book.params[-1]["provenance"] == "assumed":
            for d in book.dims:
                if d["kind"] == "diameter" and d.get("count") == h["n"] and abs(d["value"] - 2 * h["r"]) < 0.05:
                    book.params[-1].update(provenance="specified", doc=f"read from the drawing: \"{d['text']}\"")
        # the end view's angle, in the turned frame (local x, y before the part is laid along its axis)
        ang = h["a0"]
        ea = h["end_axes"]
        vec = {ea[0]: math.cos(math.radians(ang)), ea[1]: math.sin(math.radians(ang))}
        loc = _to_local(model["axis"], vec)
        a0_local = math.degrees(math.atan2(loc[1], loc[0])) % 360
        book.add(f"bh{k}_a0", f"Hole circle {k}: start angle", round(a0_local, 3), fid, kinds=("angle",),
                 force_assumed=True, why_assumed="measured on the end view")
        lo, hi = h["ranges"][0]
        ilo, ihi = _lvl_index(axial, lo - a0), _lvl_index(axial, hi - a0)
        feats.append((fid, f"Hole circle {k}",
                      f"        import math\n        a = self.ctx[\"a\"]\n        n = int(round(v[\"bh{k}_n\"]))\n"
                      f"        for i in range(n):\n            t = math.radians(v[\"bh{k}_a0\"] + 360.0 * i / n)\n"
                      f"            at = {{\"x\": v[\"bh{k}_pcd\"] / 2 * math.cos(t), \"y\": v[\"bh{k}_pcd\"] / 2 * math.sin(t)}}\n"
                      f"            body = body - _cyl(\"z\", at, v[\"bh{k}_d\"] / 2, a[{ilo}] - EXT, a[{ihi}] + EXT)\n"
                      f"        return body\n"))
    rot = {"z": None, "x": "Rot(0, 90, 0)", "y": "Rot(-90, 0, 0)"}[model["axis"]]
    if rot:
        feats.append(("placement", "Laid along its axis", f"        return {rot} * body\n"))
    methods = ["\n".join(setup) + "\n"] + [f"    @feature({lab!r})\n    def {fid}(self, v, body):\n{code}"
                                            for fid, lab, code in feats]
    return {"tables": "\n".join(tables), "methods": "\n".join(methods)}


def _to_local(axis: str, vec: dict) -> tuple:
    """A transverse direction in model axes to the turned frame's (x, y) (inverse of the placement rotation)."""
    if axis == "z":
        return vec.get("x", 0.0), vec.get("y", 0.0)
    if axis == "x":                       # Rot(0, 90, 0): local x -> -Z, local y -> Y
        return -vec.get("z", 0.0), vec.get("y", 0.0)
    return vec.get("x", 0.0), -vec.get("z", 0.0)       # Rot(-90, 0, 0): local x -> X, local y -> -Z


# ── the pure pipeline ──────────────────────────────────────────────────────

def convert(path: str, title: str | None = None, page: int = 1, out_dir: Path | None = None) -> dict:
    """Read the drawing and write the design. Never raises for a drawing problem: the status says what happened.
    A picture (or a PDF page without a text layer) comes back as status "raster": the views and tiles to read
    (form/drawing/raster.py; tiles written to out_dir when given), and nothing built."""
    name = Path(path).name
    title = title or Path(path).stem.replace("_", " ").replace("-", " ").strip().capitalize() or "Part"
    try:
        sh = SR.read(path, page)
    except SR.Unreadable as e:
        if getattr(e, "raster", False):
            from . import raster
            out = raster.assist(path, page, out_dir)
            if out["status"] == "raster":
                out["why_not_built"] = str(e)
            return out
        return {"status": "unreadable", "reason": str(e), "hint": e.hint, "source_file": str(path)}
    facts = {"format": sh["format"], "sheet_mm": [round(x, 2) for x in sh["size"]], "lines": len(sh["prims"]),
             **({"units": sh["units"]} if sh.get("units") else {})}
    try:
        cl = clusters(sh)
        arr = arrange(cl, sh["lines"])
        rows, general, stated = dimensions(sh)
        if not rows:
            raise Ask([{"question": "No dimension can be read on the drawing. Can you send the version with its "
                                    "dimensions, or tell me the overall sizes?",
                        "why": "Without dimensions every size would be read off the lines at a guessed scale."}])
        sc_views = {n: {"prims": c["prims"]} for n, c in arr["views"].items()}
        s, sinfo = pick_scale(rows, sc_views, stated)
        facts.update(projection=arr["projection"], projection_source=arr["projection_source"], scale=_ratio(s),
                     scale_source=sinfo["source"], views=sorted(arr["views"]), sections=len(arr["sections"]),
                     dimensions_read=len(rows))
        questions = []
        if sinfo.get("conflict"):
            questions.append({"question": sinfo["conflict"].capitalize() + ". Which is right?",
                              "why": "The scale turns every drawn line into a size."})
        extra = arr["sections"][0]["prims"] if arr["sections"] else ()
        views = {}
        for n, c in arr["views"].items():
            views[n] = _view_model(n, c, s, extra if n == "front" else ())
        sp = _spans({n: {"prims": v["prims"]} for n, v in views.items()})
        sp["linear"] += _locations(views)
        for r in rows:
            pool = sp.get(r["kind"], []) + (sp["diameter"] if r["kind"] == "radius" else [])
            vals = pool if r["kind"] != "radius" else sp["radius"] + [x / 2 for x in sp["diameter"]]
            if not any(abs(x - r["value"]) <= _snap_tol(r["value"]) for x in vals):
                near = min(vals, key=lambda x: abs(x - r["value"])) if vals else None
                questions.append({"question": f"The dimension \"{r['text']}\" matches no drawn length"
                                              + (f" (the nearest is {near:.2f} mm)" if near is not None else "")
                                              + ". Is the drawing not to scale there, or is the number wrong?",
                                  "why": "A dimension and its lines disagree; building either would be a guess.",
                                  "dimension": r["text"]})
        if questions:
            raise Ask(questions)
        model = recognise(views)
    except Ask as e:
        return {"status": "ask", "questions": e.questions, "facts": facts, "source_file": str(path)}
    book = Book(rows)
    src, values = source(model, book, title, name)
    unused = [r["text"] for i, r in enumerate(rows) if i not in book.used]
    prov = {p["key"]: p["provenance"] for p in book.params}
    return {"status": "ready", "source": src, "values": values, "params": book.params, "model": _public(model),
            "facts": facts, "assumed": arr["assumed"] + model["inferred"], "dimensions": rows, "general": general,
            "dimensions_not_in_a_parameter": unused, "provenance_counts":
                {"specified": sum(v == "specified" for v in prov.values()),
                 "assumed": sum(v == "assumed" for v in prov.values())},
            "views_model": {n: {"axes": v["axes"], "size": v["size"], "prims": v["prims"]} for n, v in views.items()},
            "source_file": str(path)}


def _locations(views) -> list:
    """Hole centres measured from each level of their view (a location dimension's length)."""
    out = []
    for v in views.values():
        for i in (0, 1):
            lv = sorted({c for p in v["prims"] if p["k"] == "line" for c in _perp_levels(p, i)} | {0.0, v["size"][i]})
            for p in v["prims"]:
                if p["k"] in ("circle", "arc"):
                    out += [abs(p["c"][i] - L) for L in lv]
            cs = [p["c"][i] for p in v["prims"] if p["k"] == "circle"]
            out += [abs(a - b) for a in cs for b in cs]
    return out


def _public(model: dict) -> dict:
    m = {k: v for k, v in model.items() if k not in ("profiles",)}
    if model["route"] == "prismatic":
        m["profiles"] = [{"view": p["view"], "corners": len(p["poly"])} for p in model["profiles"]]
        m["holes"] = [{"view": h["view"], "axis": h["axis"], "at": {k: round(x, 3) for k, x in h["at"].items()},
                       "diameters": [round(2 * s["r"], 3) for s in h["segs"]],
                       "depth_from": sorted({w for s in h["segs"] for w in s["evidence"]}) or "assumed through"}
                      for h in model["holes"]]
        m["slots"] = [{"view": s["view"], "width": round(2 * s["r"], 3), "length": round(math.dist(s["a"], s["b"]), 3)}
                      for s in model["slots"]]
        m["corners"] = [{"view": c["view"], "kind": c["kind"], "size": round(c.get("r", c.get("c", 0)), 3)}
                        for c in model["corners"]]
    return m


# ── 6. verification ────────────────────────────────────────────────────────

def _samples(p: dict, step: float = 0.5) -> np.ndarray:
    if p["k"] == "line":
        L = math.dist(p["a"], p["b"])
        n = max(2, int(L / step) + 1)
        t = np.linspace(0, 1, n)[:, None]
        return np.array(p["a"]) * (1 - t) + np.array(p["b"]) * t
    sp = 360.0 if p["k"] == "circle" else SR.arc_span(p)
    a0 = 0.0 if p["k"] == "circle" else p["a0"]
    n = max(4, int(math.radians(sp) * p["r"] / step) + 1)
    a = np.radians(a0 + np.linspace(0, sp, n))
    return np.c_[p["c"][0] + p["r"] * np.cos(a), p["c"][1] + p["r"] * np.sin(a)]


def _from_engine(edges: list) -> list:
    """The generator's view edges (views.project) as primitives."""
    out = []
    for e in edges:
        k = "visible" if e["layer"] == "visible" else "hidden" if e["layer"] == "hidden" else None
        if k is None:
            continue
        if e["kind"] == "line":
            out.append(SR.line(e["a"], e["b"], k))
        elif e["kind"] == "circle":
            out.append(SR.circle(e["c"], e["r"], k))
        elif e["kind"] == "arc":
            out.append(SR.arc(e["c"], e["r"], e["a0"], e["a1"], k))
        else:
            pts = e.get("pts") or []
            out += [SR.line(a, b, k) for a, b in zip(pts, pts[1:])]
    return out


def _segs(prims: list) -> np.ndarray:
    out = []
    for p in prims:
        q = _samples(p, 0.25)
        out.append(np.c_[q[:-1], q[1:]])
    return np.vstack(out) if out else np.zeros((0, 4))


def _dist(P: np.ndarray, S: np.ndarray) -> np.ndarray:
    """Each point's distance to the nearest segment (x0, y0, x1, y1)."""
    if not len(S):
        return np.full(len(P), np.inf)
    out = np.empty(len(P))
    a, b = S[:, :2], S[:, 2:]
    ab = b - a
    L2 = np.maximum((ab * ab).sum(1), 1e-18)
    for i in range(0, len(P), 500):
        Q = P[i:i + 500, None, :]
        t = np.clip(((Q - a) * ab).sum(2) / L2, 0, 1)
        C = a + t[..., None] * ab
        out[i:i + 500] = np.sqrt(((Q - C) ** 2).sum(2)).min(1)
    return out


def candidates_with_locations(measure: dict) -> list:
    """The sizes a dimension can be (form/drawing/dims.candidates) plus each hole's centre from either face of the
    part along the other two axes: what a location dimension shows."""
    from . import dims as D
    cands = D.candidates(measure)
    bb = measure["bbox"]
    for c in list(cands):
        if c["kind"] != "diameter" or not c.get("inner"):
            continue
        for k2, ax in enumerate("xyz"):
            if ax == c["axis"]:
                continue
            for u in c["cyls"]:
                for v in (u["at"][k2] - bb[k2], bb[k2 + 3] - u["at"][k2]):
                    cands.append({"id": f"loc_{c['id']}_{ax}_{v:g}", "kind": "location", "axis": ax, "value": round(v, 4),
                                  "features": c.get("features", [])})
    return cands


def verify(conv: dict, rebuilt_views: dict, rebuilt_measure: dict) -> dict:
    """Lay the rebuilt part's views (views.project of the solid, by name) on the input's, and judge every dimension
    read against the rebuilt B-rep. Returns measured numbers only."""
    from . import check
    per = {}
    tot_in = tot_ok = tot_re = tot_reok = 0.0
    for n, vin in conv["views_model"].items():
        rv = rebuilt_views.get(n)
        if rv is None:
            per[n] = {"compared": False}
            continue
        prims = _from_engine(rv["edges"])
        if not prims:
            per[n] = {"compared": False}
            continue
        b = np.array([SR.bbox(p) for p in prims])
        x0, y0 = b[:, 0].min(), b[:, 1].min()
        d, xr, yu = _basis(n)
        su = _axis_of(xr)[1]
        sv = _axis_of(yu)[1]
        W, H = vin["size"]
        x1, y1 = b[:, 2].max(), b[:, 3].max()

        def tx(pt):
            u, v = pt[0] - x0, pt[1] - y0
            return (u if su > 0 else (x1 - x0) - u, v if sv > 0 else (y1 - y0) - v)
        moved = []
        for p in prims:
            if p["k"] == "line":
                moved.append(SR.line(tx(p["a"]), tx(p["b"]), p["kind"]))
            else:
                q = dict(p)
                q["c"] = tx(p["c"])
                if p["k"] == "arc" and (su < 0) != (sv < 0):
                    e0, e1 = SR.arc_ends(p)
                    a, c2 = tx(e0), tx(e1)
                    q = SR.arc(q["c"], p["r"], math.degrees(math.atan2(c2[1] - q["c"][1], c2[0] - q["c"][0])),
                               math.degrees(math.atan2(a[1] - q["c"][1], a[0] - q["c"][0])), p["kind"])
                moved.append(q)
        A = np.vstack([_samples(p) for p in vin["prims"]]) if vin["prims"] else np.zeros((0, 2))
        B = np.vstack([_samples(p) for p in moved])
        dA, dB = _dist(A, _segs(moved)), _dist(B, _segs(vin["prims"]))
        ok_a, ok_b = float((dA <= OVERLAP_TOL).mean()) if len(A) else 0.0, float((dB <= OVERLAP_TOL).mean())
        per[n] = {"input_matched": round(ok_a, 4), "rebuilt_matched": round(ok_b, 4),
                  "size_in": [round(W, 3), round(H, 3)], "size_rebuilt": [round(x1 - x0, 3), round(y1 - y0, 3)],
                  "worst_mm": round(float(dA.max()), 3) if len(A) else None}
        tot_in += len(A)
        tot_ok += ok_a * len(A)
        tot_re += len(B)
        tot_reok += ok_b * len(B)
    cands = candidates_with_locations(rebuilt_measure)
    rows = [dict(r, read=r.get("read") or "pdf text") for r in conv["dimensions"]]
    judged = check.judge(rows, cands, conv.get("general"))
    exact = [j for j in judged if j.get("model") is not None and abs(j["model"] - j["expected"]) <= 1e-3]
    rec = tot_ok / tot_in if tot_in else 0.0
    pre = tot_reok / tot_re if tot_re else 0.0
    return {"overlap": {"input_lines_matched": round(rec, 4), "rebuilt_lines_matched": round(pre, 4),
                        "f1": round(2 * rec * pre / (rec + pre), 4) if rec + pre else 0.0, "tolerance_mm": OVERLAP_TOL,
                        "per_view": per},
            "dimensions": {"read": len(judged), "pass": sum(j["status"] == "PASS" for j in judged),
                           "fail": sum(j["status"] == "FAIL" for j in judged),
                           "unsure": sum(j["status"] == "UNSURE" for j in judged), "exact": len(exact),
                           "rows": [{k: j.get(k) for k in ("text", "expected", "model", "status", "why", "count")}
                                    for j in judged]},
            "evidence": "computed: the rebuilt B-rep projected by form/drawing/views.py and measured by "
                        "form/drawing/dims.py, compared with what was read from the drawing"}


def build_in_process(src: str, values: dict):
    """The rebuilt solid without a Studio (tests, scripts): the design loaded and built here."""
    import tempfile

    from ..recipes import load_source
    from ..recipes.base import recording
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "design.py"
        f.write_text(src, encoding="utf-8")
        r = load_source(f, "src_drawing" + str(abs(hash(src)) % 10 ** 8))
        with recording():
            stages = r.build(r.validate(values))
    return stages[-1].shape


def views_of(shape, names) -> tuple[dict, dict]:
    from . import views as V
    return {n: V.project(shape, n) for n in names}, V.measure(shape)


def detect(path: str) -> dict | None:
    """Cheap look (no features, no kernel): is this a multi-view drawing? {"views", "projection", "dimensions"}, or
    None when it is not one Form Studio can read as views."""
    try:
        sh = SR.read(path)
        arr = arrange(clusters(sh), sh["lines"])
    except (SR.Unreadable, Ask, OSError, ValueError):
        return None
    if len(arr["views"]) < 2:
        return None
    rows, _, _ = dimensions(sh)
    return {"views": sorted(arr["views"]), "projection": arr["projection"], "projection_source": arr["projection_source"],
            "dimensions": len(rows), "format": sh["format"]}


# ── in a Studio ────────────────────────────────────────────────────────────

def run(st, path: str, name: str | None = None, create: bool = True, page: int = 1) -> dict:
    """Read the drawing, make the design (purpose "model"), build it in the kernel, project it again and compare.
    Status "ask" or "unreadable" makes nothing."""
    import hashlib
    # the tiles of one page of one file (the same folder drawing_views writes): two pages never share tiles
    tiles = st.root / ".references" / "tiles" / f"{hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12]}-p{page}" \
        if Path(path).is_file() else None
    conv = convert(path, name, page, tiles)
    if conv["status"] != "ready" or not create:
        return _out(conv)
    p = st.create_design(name or conv["facts"].get("title") or Path(path).stem, conv["source"], purpose="model",
                         brief=f"Rebuilt from the drawing {Path(path).name}")
    p = st.load(p["id"])
    r = st.rev(p)
    gk = st.keys(p, r["n"])["geometry"]
    raw = st._k("drawing_views", timeout=300, key=gk, recipe_id=st.rid(p, r["n"]), values=r["values"], p=p, rev=r["n"],
                views=sorted(conv["views_model"]), sections=[], perturb=None)
    ver = verify(conv, raw["views"], raw["measure"])
    out = _out(conv)
    out.update(project=p["id"], revision=r["n"], verification=ver)
    return out


def _out(conv: dict) -> dict:
    return {k: v for k, v in conv.items() if k not in ("views_model",)}
