"""Read a drawing sheet into lines, circles, arcs and words, in sheet millimetres with y up.

    from form.drawing import sheetread
    sh = sheetread.read("part.pdf")      # {"format", "size", "prims": [...], "words": [...], "lines": [...]}

What is read, and how exactly:

- DXF (ezdxf): LINE, LWPOLYLINE/POLYLINE, CIRCLE, ARC, TEXT/MTEXT and DIMENSION entities. A line's kind (visible,
  hidden, center, thin, heavy) comes from its layer name when it is one of the usual ones, else from its linetype,
  else from its lineweight. DIMENSION entities give their measurement exactly.
- SVG (the XML itself): line, polyline, polygon, rect, circle, path (M, L, H, V, A, Z) and text, with transforms.
  Kind from the stroke: a dash array of two numbers is hidden, of four is a centre line; a solid stroke of 0.3 mm or
  more is visible, of 0.45 mm or more heavy (a frame or a cutting plane), thinner ones thin.
- PDF (pdfium): every path object, with its stroke width and dash count; Bezier runs are fitted with circles and
  kept as circles or arcs only when the fit is within 0.02 mm; the text layer word by word with each glyph's box.
  A PDF without a text layer reads no dimensions here, and says so (raster.py reads it as a picture).
- Raster images are not read as vectors: read() raises Unreadable (raster=True) and form/drawing/raster.py takes
  over: views, tiles to look at closely and, with the optional OCR module, text candidates.
"""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

KINDS = ("visible", "hidden", "center", "thin", "heavy")
LAYER_NAMES = {"VISIBLE": "visible", "OUTLINE": "visible", "OBJECT": "visible", "0": None, "HIDDEN": "hidden",
               "CENTER": "center", "CENTRE": "center", "DIMENSION": "thin", "DIM": "thin", "DIMENSIONS": "thin",
               "THIN": "thin", "HATCH": "thin", "TEXT": "thin", "GDT": "thin", "TITLE": "heavy", "FRAME": "heavy",
               "BORDER": "heavy", "SECTION": "heavy"}
RASTER = (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".gif")
PT = 25.4 / 72.0


class Unreadable(ValueError):
    def __init__(self, message: str, hint: str = "", raster: bool = False):
        super().__init__(message)
        self.hint = hint
        self.raster = raster            # a picture of a sheet: form/drawing/raster.py reads its views and tiles


def _kind_from_stroke(width: float | None, dashes: int) -> str:
    if dashes >= 4:
        return "center"
    if dashes >= 2:
        return "hidden"
    w = width if width is not None else 0.35
    if w >= 0.45:
        return "heavy"
    if w >= 0.3:
        return "visible"
    return "thin"


def line(a, b, kind):
    return {"k": "line", "a": (float(a[0]), float(a[1])), "b": (float(b[0]), float(b[1])), "kind": kind}


def circle(c, r, kind):
    return {"k": "circle", "c": (float(c[0]), float(c[1])), "r": float(r), "kind": kind}


def arc(c, r, a0, a1, kind):
    """An arc from a0 to a1 degrees, counter-clockwise."""
    return {"k": "arc", "c": (float(c[0]), float(c[1])), "r": float(r), "a0": float(a0) % 360.0,
            "a1": float(a1) % 360.0, "kind": kind}


def arc_ends(p: dict) -> tuple:
    c, r = p["c"], p["r"]
    a0, a1 = math.radians(p["a0"]), math.radians(p["a1"])
    return (c[0] + r * math.cos(a0), c[1] + r * math.sin(a0)), (c[0] + r * math.cos(a1), c[1] + r * math.sin(a1))


def arc_span(p: dict) -> float:
    s = (p["a1"] - p["a0"]) % 360.0
    return 360.0 if s < 1e-6 else s


def bbox(p: dict) -> list:
    if p["k"] == "line":
        return [min(p["a"][0], p["b"][0]), min(p["a"][1], p["b"][1]), max(p["a"][0], p["b"][0]), max(p["a"][1], p["b"][1])]
    c, r = p["c"], p["r"]
    if p["k"] == "circle":
        return [c[0] - r, c[1] - r, c[0] + r, c[1] + r]
    pts = list(arc_ends(p))
    a0, sp = p["a0"], arc_span(p)
    for q in (0, 90, 180, 270):
        if (q - a0) % 360.0 <= sp:
            pts.append((c[0] + r * math.cos(math.radians(q)), c[1] + r * math.sin(math.radians(q))))
    xs, ys = [x for x, _ in pts], [y for _, y in pts]
    return [min(xs), min(ys), max(xs), max(ys)]


# ── DXF ────────────────────────────────────────────────────────────────────

def _dxf_kind(e, doc) -> str:
    name = str(e.dxf.get("layer", "0")).upper()
    k = LAYER_NAMES.get(name)
    if k:
        return k
    lt = str(e.dxf.get("linetype", "BYLAYER")).upper()
    if lt == "BYLAYER":
        try:
            lt = str(doc.layers.get(e.dxf.layer).dxf.linetype).upper()
        except Exception:  # noqa: BLE001  (a layer the table does not hold: continuous)
            lt = "CONTINUOUS"
    if "HIDDEN" in lt or "DASHED" in lt:
        return "hidden"
    if "CENTER" in lt or "DASHDOT" in lt or "CENTRE" in lt:
        return "center"
    lw = e.dxf.get("lineweight", -1)
    if lw is None or lw < 0:
        try:
            lw = doc.layers.get(e.dxf.layer).dxf.lineweight
        except Exception:  # noqa: BLE001
            lw = -1
    return _kind_from_stroke(lw / 100.0 if lw and lw > 0 else None, 0)


# $INSUNITS: the drawing's units, to millimetres (AutoCAD's codes; 0 is "unitless", read as millimetres and said)
INSUNITS = {0: (1.0, "unitless"), 1: (25.4, "in"), 2: (304.8, "ft"), 4: (1.0, "mm"), 5: (10.0, "cm"), 6: (1000.0, "m"),
            8: (25.4e-6, "microinch"), 9: (0.0254, "mil"), 10: (914.4, "yd"), 13: (1e-3, "micron"),
            14: (100.0, "dm")}


def _to_mm(p: dict, f: float) -> dict:
    q = dict(p)
    for k in ("a", "b", "c"):
        if k in q:
            q[k] = (q[k][0] * f, q[k][1] * f)
    if "r" in q:
        q["r"] = q["r"] * f
    return q


def scale_row(r: dict, f: float) -> dict:
    """A dimension row read in drawing units, in millimetres (lengths, diameters, radii and their limits)."""
    if abs(f - 1.0) < 1e-15 or r.get("kind") not in ("linear", "diameter", "radius"):
        return r
    r = dict(r)
    for k in ("value", "upper", "lower"):
        if r.get(k) is not None:
            r[k] = round(float(r[k]) * f, 6)
    r["units_from"] = f"× {f:g} to mm"
    return r


def read_dxf(path: str) -> dict:
    import ezdxf
    from . import check
    try:
        doc = ezdxf.readfile(path)
    except (OSError, ezdxf.DXFError) as e:
        raise Unreadable(f"not a readable DXF: {e}", "Export the drawing again as DXF R2010 or later.") from e
    prims, lines_, dims = [], [], []
    for e in doc.modelspace():
        t = e.dxftype()
        if t == "LINE":
            prims.append(line(e.dxf.start, e.dxf.end, _dxf_kind(e, doc)))
        elif t in ("LWPOLYLINE", "POLYLINE"):
            pts = [tuple(p[:2]) for p in (e.get_points("xy") if t == "LWPOLYLINE" else [v.dxf.location for v in e.vertices])]
            if e.is_closed and pts:
                pts.append(pts[0])
            k = _dxf_kind(e, doc)
            prims += [line(a, b, k) for a, b in zip(pts, pts[1:]) if math.dist(a, b) > 1e-9]
        elif t == "CIRCLE":
            prims.append(circle(e.dxf.center, e.dxf.radius, _dxf_kind(e, doc)))
        elif t == "ARC":
            prims.append(arc(e.dxf.center, e.dxf.radius, e.dxf.start_angle, e.dxf.end_angle, _dxf_kind(e, doc)))
        elif t in ("TEXT", "MTEXT"):
            s = e.dxf.text if t == "TEXT" else e.plain_text()
            h = float(e.dxf.get("height", 2.5) if t == "TEXT" else e.dxf.get("char_height", 2.5)) or 2.5
            ins = e.dxf.align_point if t == "TEXT" and e.dxf.get("halign", 0) else e.dxf.insert
            w = 0.6 * h * len(s)
            rot = float(e.dxf.get("rotation", 0.0) or 0.0)
            halign = e.dxf.get("halign", 0) if t == "TEXT" else 0
            x0 = ins[0] - (w / 2 if halign in (1, 4) else w if halign == 2 else 0)
            box = [x0, ins[1], x0 + w, ins[1] + h]
            if abs(rot % 180 - 90) < 1:
                box = [ins[0] - h, ins[1] - (w / 2 if halign in (1, 4) else 0), ins[0], ins[1] + w]
            lines_.append({"s": s.strip(), "box": [round(x, 4) for x in box], "rotated": abs(rot % 180 - 90) < 1})
        elif t == "DIMENSION":
            try:
                v = float(e.get_measurement())
            except Exception:  # noqa: BLE001  (a dimension without a measurement reads nothing)
                continue
            kind = {3: "diameter", 4: "radius"}.get(e.dimtype & 7, "linear")
            txt = e.dxf.get("text", "") or ""
            row = check.parse(txt.replace("<>", f"{v:g}")) if txt and txt != "<>" else None
            row = row or {"text": f"{v:g}", "value": round(v, 6), "kind": kind, "count": 1}
            row.update(read="dxf dimension")
            dims.append(row)
    code = int(doc.header.get("$INSUNITS", 0) or 0)
    f, uname = INSUNITS.get(code, (1.0, f"code {code}"))
    units = {"insunits": code, "name": uname, "factor": f, "source": "$INSUNITS in the DXF header"}
    if code not in INSUNITS:
        units["note"] = f"$INSUNITS {code} is not a length unit Form Studio knows: read as millimetres"
    elif code == 0:
        units["note"] = "the DXF says no units ($INSUNITS 0): read as millimetres"
    if abs(f - 1.0) > 1e-15:                         # everything in millimetres from here: an inch DXF reads as mm
        prims = [_to_mm(q, f) for q in prims]
        for ln in lines_:
            ln["box"] = [round(v * f, 4) for v in ln["box"]]
        dims = [scale_row(r, f) for r in dims]
    ext = [p for p in prims]
    if ext:
        boxes = np.array([bbox(p) for p in ext])
        size = [float(boxes[:, 2].max()), float(boxes[:, 3].max())]
    else:
        size = [0.0, 0.0]
    return {"format": "dxf", "size": size, "prims": prims, "words": [], "lines": lines_, "dimensions": dims,
            "text_layer": True, "units": units, "value_factor": f}


# ── SVG ────────────────────────────────────────────────────────────────────

def _matrix(s: str | None) -> np.ndarray:
    M = np.eye(3)
    if not s:
        return M
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", s):
        a = [float(x) for x in re.split(r"[\s,]+", args.strip()) if x]
        T = np.eye(3)
        if name == "translate":
            T[0, 2], T[1, 2] = a[0], a[1] if len(a) > 1 else 0.0
        elif name == "scale":
            T[0, 0], T[1, 1] = a[0], a[1] if len(a) > 1 else a[0]
        elif name == "rotate":
            t = math.radians(a[0])
            R = np.array([[math.cos(t), -math.sin(t), 0], [math.sin(t), math.cos(t), 0], [0, 0, 1]])
            if len(a) == 3:
                T1, T2 = np.eye(3), np.eye(3)
                T1[:2, 2], T2[:2, 2] = (a[1], a[2]), (-a[1], -a[2])
                R = T1 @ R @ T2
            T = R
        elif name == "matrix" and len(a) == 6:
            T = np.array([[a[0], a[2], a[4]], [a[1], a[3], a[5]], [0, 0, 1]])
        M = M @ T
    return M


def _style(el, inherited: dict) -> dict:
    st = dict(inherited)
    for k in ("stroke", "stroke-width", "stroke-dasharray", "fill"):
        if el.get(k) is not None:
            st[k] = el.get(k)
    for part in (el.get("style") or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            st[k.strip()] = v.strip()
    return st


def _svg_arc_center(p0, p1, r, large, sweep):
    """Centre and angles of an SVG elliptical arc with rx = ry = r and no rotation (SVG 1.1 F.6.5)."""
    x1, y1 = p0
    x2, y2 = p1
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    lam = (dx * dx + dy * dy) / (r * r)
    if lam > 1:
        r *= math.sqrt(lam)
    num = max(r * r * r * r - r * r * dy * dy - r * r * dx * dx, 0.0)
    den = r * r * dy * dy + r * r * dx * dx
    co = math.sqrt(num / den) if den > 0 else 0.0
    if large == sweep:
        co = -co
    cxp, cyp = co * dy, -co * dx
    cx, cy = cxp + (x1 + x2) / 2, cyp + (y1 + y2) / 2
    return (cx, cy), r


def read_svg(path: str) -> dict:
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as e:
        raise Unreadable(f"not a readable SVG: {e}", "Export the drawing again as SVG or DXF.") from e
    vb = root.get("viewBox")
    if vb:
        _, _, W, H = [float(x) for x in re.split(r"[\s,]+", vb.strip())]
    else:
        W = float(re.sub(r"[a-z]+$", "", root.get("width", "0") or "0") or 0)
        H = float(re.sub(r"[a-z]+$", "", root.get("height", "0") or "0") or 0)
    unit = 1.0
    wattr = root.get("width") or ""
    if vb and wattr.endswith("mm"):
        unit = float(wattr[:-2]) / W if W else 1.0
    elif vb and wattr.endswith("px"):
        unit = float(wattr[:-2]) / W * 25.4 / 96 if W else 1.0
    flip = np.array([[unit, 0, 0], [0, -unit, H * unit], [0, 0, 1]])
    prims, words = [], []

    def tag(el):
        return el.tag.split("}")[-1]

    def P(M, x, y):
        v = M @ np.array([x, y, 1.0])
        return float(v[0]), float(v[1])

    def kind_of(st, M):
        sc = math.sqrt(abs(np.linalg.det(M[:2, :2])))
        w = st.get("stroke-width")
        try:
            w = float(re.sub(r"[a-z]+$", "", str(w))) * sc if w is not None else None
        except ValueError:
            w = None
        da = st.get("stroke-dasharray")
        dashes = 0 if not da or da == "none" else len([x for x in re.split(r"[\s,]+", da.strip()) if x])
        return _kind_from_stroke(w, dashes)

    def walk(el, M, st):
        M = M @ _matrix(el.get("transform"))
        st = _style(el, st)
        t = tag(el)
        stroked = st.get("stroke", "none") not in ("none", "transparent")
        if t in ("g", "svg"):
            for c in el:
                walk(c, M, st)
            return
        k = kind_of(st, M)
        if t == "line" and stroked:
            prims.append(line(P(M, float(el.get("x1", 0)), float(el.get("y1", 0))),
                              P(M, float(el.get("x2", 0)), float(el.get("y2", 0))), k))
        elif t in ("polyline", "polygon") and stroked:
            nums = [float(x) for x in re.split(r"[\s,]+", (el.get("points") or "").strip()) if x]
            pts = [P(M, nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
            if t == "polygon" and pts:
                pts.append(pts[0])
            prims.extend(line(a, b, k) for a, b in zip(pts, pts[1:]) if math.dist(a, b) > 1e-9)
        elif t == "rect" and stroked:
            x, y, w, h = (float(el.get(a, 0)) for a in ("x", "y", "width", "height"))
            pts = [P(M, x, y), P(M, x + w, y), P(M, x + w, y + h), P(M, x, y + h)]
            pts.append(pts[0])
            prims.extend(line(a, b, k) for a, b in zip(pts, pts[1:]))
        elif t == "circle" and stroked:
            c = P(M, float(el.get("cx", 0)), float(el.get("cy", 0)))
            r = float(el.get("r", 0)) * math.sqrt(abs(np.linalg.det(M[:2, :2])))
            prims.append(circle(c, r, k))
        elif t == "path" and stroked:
            _svg_path(el.get("d") or "", M, k, prims, P)
        elif t == "text":
            s = "".join(el.itertext()).strip()
            if not s:
                return
            x, y = float(el.get("x", 0) or 0), float(el.get("y", 0) or 0)
            fs = float(re.sub(r"[a-z]+$", "", st.get("font-size", el.get("font-size", "3.5")) or "3.5"))
            anchor = el.get("text-anchor", "start")
            base = el.get("dominant-baseline", "alphabetic")
            h = fs * 0.72
            w = 0.6 * fs * len(s)
            x0 = x - (w / 2 if anchor == "middle" else w if anchor == "end" else 0)
            y0 = y - (h / 2 if base == "central" else 0 if base == "hanging" else -0.0)
            # the box in the text's own frame (y down), then through the transforms
            if base == "hanging":
                corners = [(x0, y), (x0 + w, y), (x0 + w, y + h), (x0, y + h)]
            elif base == "central":
                corners = [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]
            else:
                corners = [(x0, y - h), (x0 + w, y - h), (x0 + w, y), (x0, y)]
            pts = [P(M, *c) for c in corners]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            rotated = (max(ys) - min(ys)) > 1.5 * (max(xs) - min(xs)) and len(s) > 1
            words.append({"s": s, "box": [min(xs), min(ys), max(xs), max(ys)], "rotated": rotated})
        return

    walk(root, flip, {})
    return {"format": "svg", "size": [W * unit, H * unit], "prims": prims, "words": [],
            "lines": [dict(w) for w in words], "dimensions": [], "text_layer": bool(words)}


def _svg_path(d: str, M, k, prims, P):
    toks = re.findall(r"[MmLlHhVvAaZzCcQqSsTt]|[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?", d)
    i, cur, start, cmd = 0, (0.0, 0.0), (0.0, 0.0), None
    sc = math.sqrt(abs(np.linalg.det(M[:2, :2])))
    det = np.linalg.det(M[:2, :2])

    def num():
        nonlocal i
        v = float(toks[i])
        i += 1
        return v
    while i < len(toks):
        if re.match(r"[A-Za-z]", toks[i]):
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                if math.dist(cur, start) > 1e-9:
                    prims.append(line(P(M, *cur), P(M, *start), k))
                cur = start
                continue
        if cmd is None:
            break
        rel = cmd.islower()
        c = cmd.upper()
        if c == "M":
            x, y = num(), num()
            cur = (cur[0] + x, cur[1] + y) if rel else (x, y)
            start = cur
            cmd = "l" if rel else "L"
        elif c in "LHV":
            if c == "L":
                x, y = num(), num()
                nxt = (cur[0] + x, cur[1] + y) if rel else (x, y)
            elif c == "H":
                x = num()
                nxt = (cur[0] + x if rel else x, cur[1])
            else:
                y = num()
                nxt = (cur[0], cur[1] + y if rel else y)
            prims.append(line(P(M, *cur), P(M, *nxt), k))
            cur = nxt
        elif c == "A":
            rx, _ry, _rot, large, sweep, x, y = num(), num(), num(), num(), num(), num(), num()
            nxt = (cur[0] + x, cur[1] + y) if rel else (x, y)
            cen, r = _svg_arc_center(cur, nxt, rx, int(large), int(sweep))
            # sweep 1 is the positive-angle direction of the path's own frame; the transform's sign decides
            ccw = (int(sweep) == 1) == (det > 0)
            p0, p1, cc = P(M, *cur), P(M, *nxt), P(M, *cen)
            a0 = math.degrees(math.atan2(p0[1] - cc[1], p0[0] - cc[0]))
            a1 = math.degrees(math.atan2(p1[1] - cc[1], p1[0] - cc[0]))
            # sheet frame is y up (det of the whole chain > 0 for an engine sheet): ccw in that frame
            prims.append(arc(cc, r * sc, a0, a1, k) if ccw else arc(cc, r * sc, a1, a0, k))
            cur = nxt
        else:                                          # curves: kept as their chord (rare in drawings)
            n = {"C": 6, "Q": 4, "S": 4, "T": 2}[c]
            vals = [num() for _ in range(n)]
            nxt = (cur[0] + vals[-2], cur[1] + vals[-1]) if rel else (vals[-2], vals[-1])
            prims.append(line(P(M, *cur), P(M, *nxt), k))
            cur = nxt


# ── PDF ────────────────────────────────────────────────────────────────────

def _fit_circle(pts: np.ndarray):
    x, y = pts[:, 0], pts[:, 1]
    A = np.c_[2 * x, 2 * y, np.ones(len(x))]
    b = x * x + y * y
    sol, *_ = np.linalg.lstsq(A, b, rcond=None)
    cx, cy = sol[0], sol[1]
    r = math.sqrt(max(sol[2] + cx * cx + cy * cy, 0.0))
    res = float(np.abs(np.hypot(x - cx, y - cy) - r).max())
    return (float(cx), float(cy)), r, res


def _bez(p0, p1, p2, p3, n=8):
    t = np.linspace(0, 1, n)[:, None]
    return ((1 - t) ** 3) * p0 + 3 * ((1 - t) ** 2) * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3


def read_pdf(path: str, page: int = 1) -> dict:
    import ctypes

    import pypdfium2 as pdfium
    import pypdfium2.raw as R
    try:
        doc = pdfium.PdfDocument(path)
    except Exception as e:  # noqa: BLE001  (pdfium raises its own error types)
        raise Unreadable(f"not a readable PDF: {e}", "Export the drawing again as PDF, DXF or SVG.") from e
    if len(doc) < page:
        raise Unreadable(f"the PDF has {len(doc)} page(s), not {page}")
    pg = doc[page - 1]
    W, H = pg.get_size()
    prims = []
    for o in pg.get_objects(max_depth=8):
        if o.type != R.FPDF_PAGEOBJ_PATH:
            continue
        m = o.get_matrix()
        a, b, c, d, e, f = m.a, m.b, m.c, m.d, m.e, m.f

        def T(x, y):
            return ((a * x + c * y + e) * PT, (b * x + d * y + f) * PT)
        w = ctypes.c_float()
        R.FPDFPageObj_GetStrokeWidth(o.raw, ctypes.byref(w))
        sc = math.sqrt(abs(a * d - b * c))
        dashes = R.FPDFPageObj_GetDashCount(o.raw)
        fillmode, stroke = ctypes.c_int(), ctypes.c_int()
        R.FPDFPath_GetDrawMode(o.raw, ctypes.byref(fillmode), ctypes.byref(stroke))
        if not stroke.value:
            continue                                   # a filled arrowhead or hatch polygon: not a line
        k = _kind_from_stroke(w.value * sc * PT, dashes)
        n = R.FPDFPath_CountSegments(o.raw)
        segs = []
        for i in range(n):
            s = R.FPDFPath_GetPathSegment(o.raw, i)
            x, y = ctypes.c_float(), ctypes.c_float()
            R.FPDFPathSegment_GetPoint(s, ctypes.byref(x), ctypes.byref(y))
            segs.append((R.FPDFPathSegment_GetType(s), T(x.value, y.value), bool(R.FPDFPathSegment_GetClose(s))))
        mine = []
        _pdf_segments(segs, k, mine)
        prims += _arcs_from_chains(mine)
    words = []
    tp = pg.get_textpage()
    nchar = tp.count_chars()
    cur = None
    for i in range(nchar):
        ch = tp.get_text_range(i, 1)
        if not ch or ch.isspace():
            if cur:
                words.append(cur)
            cur = None
            continue
        x0, y0, x1, y1 = tp.get_charbox(i)
        box = [x0 * PT, y0 * PT, x1 * PT, y1 * PT]
        h = max(box[3] - box[1], (cur["box"][3] - cur["box"][1]) if cur else 0.0, 0.5)
        if cur is not None and -0.8 * h < box[0] - cur["box"][2] < 0.6 * h and box[1] < cur["box"][3] and box[3] > cur["box"][1] - 0.2 * h:
            cur["s"] += ch
            cur["box"] = [min(cur["box"][0], box[0]), min(cur["box"][1], box[1]), max(cur["box"][2], box[2]),
                          max(cur["box"][3], box[3])]
        else:
            if cur:
                words.append(cur)
            cur = {"s": ch, "box": box}
    if cur:
        words.append(cur)
    return {"format": "pdf", "size": [W * PT, H * PT], "prims": prims, "words": words, "lines": [], "dimensions": [],
            "text_layer": bool(words), "pages": len(doc)}


def _arcs_from_chains(prims: list) -> list:
    """Arcs a PDF writer drew as many short lines: a chain of at least three segments shorter than 2.5 mm, each
    turning the same way, that a circle fits within 0.01 mm, becomes that arc (or circle)."""
    out, i = [], 0
    while i < len(prims):
        j = i
        while (j + 1 < len(prims) and prims[j]["k"] == "line" and prims[j + 1]["k"] == "line"
               and prims[j]["kind"] == prims[j + 1]["kind"] and math.dist(prims[j]["b"], prims[j + 1]["a"]) < 1e-6
               and math.dist(prims[j]["a"], prims[j]["b"]) < 2.5 and math.dist(prims[j + 1]["a"], prims[j + 1]["b"]) < 2.5):
            j += 1
        if j - i + 1 >= 3:
            pts = np.array([prims[i]["a"]] + [prims[q]["b"] for q in range(i, j + 1)])
            cen, r, res = _fit_circle(pts)
            d = np.diff(pts, axis=0)
            cross = d[:-1, 0] * d[1:, 1] - d[:-1, 1] * d[1:, 0]
            ang = np.degrees(np.arctan2(d[:, 1], d[:, 0]))
            turn = abs(float(np.sum((np.diff(ang) + 180) % 360 - 180)))
            if res < 0.01 and (np.all(cross > -1e-9) or np.all(cross < 1e-9)) and r > 0.1 and turn > 20:
                kd = prims[i]["kind"]
                if np.hypot(*(pts[0] - pts[-1])) < 1e-3:
                    out.append(circle(cen, r, kd))
                else:
                    a0 = math.degrees(math.atan2(pts[0][1] - cen[1], pts[0][0] - cen[0]))
                    a1 = math.degrees(math.atan2(pts[-1][1] - cen[1], pts[-1][0] - cen[0]))
                    out.append(arc(cen, r, a0, a1, kd) if cross.sum() > 0 else arc(cen, r, a1, a0, kd))
                i = j + 1
                continue
        out.append(prims[i])
        i += 1
    return out


def _pdf_segments(segs, k, prims):
    """Path segments (type, point, close) to lines, circles and arcs. Bezier runs are fitted by a circle."""
    MOVE, LINE, BEZ = 2, 0, 1
    i, cur, start = 0, None, None
    run = []                                           # points of a Bezier run, for a circle fit

    def flush():
        nonlocal run
        if run:
            pts = np.vstack(run)
            if len(pts) >= 5:
                cen, r, res = _fit_circle(pts)
                if res < 0.02 and r > 0.05:
                    p0, p1 = pts[0], pts[-1]
                    if np.hypot(*(p0 - p1)) < 1e-3:
                        prims.append(circle(cen, r, k))
                    else:
                        a0 = math.degrees(math.atan2(p0[1] - cen[1], p0[0] - cen[0]))
                        a1 = math.degrees(math.atan2(p1[1] - cen[1], p1[0] - cen[0]))
                        mid = pts[len(pts) // 2]
                        am = math.degrees(math.atan2(mid[1] - cen[1], mid[0] - cen[0]))
                        ccw = (am - a0) % 360 < (a1 - a0) % 360
                        prims.append(arc(cen, r, a0, a1, k) if ccw else arc(cen, r, a1, a0, k))
                    run = []
                    return
            for a, b in zip(pts, pts[1:]):
                prims.append(line(a, b, k))
        run = []
    while i < len(segs):
        t, p, close = segs[i]
        if t == MOVE:
            flush()
            cur = start = p
            i += 1
        elif t == LINE:
            flush()
            if cur is not None and math.dist(cur, p) > 1e-9:
                prims.append(line(cur, p, k))
            cur = p
            i += 1
        elif t == BEZ and i + 2 < len(segs):
            p1, p2, p3 = segs[i][1], segs[i + 1][1], segs[i + 2][1]
            pts = _bez(np.array(cur), np.array(p1), np.array(p2), np.array(p3))
            run.append(pts if not run else pts[1:])
            cur = p3
            close = segs[i + 2][2]
            i += 3
        else:
            i += 1
        if close and cur is not None and start is not None:
            flush()
            if math.dist(cur, start) > 1e-6:
                prims.append(line(cur, start, k))
            cur = start
    flush()


# ── any sheet ──────────────────────────────────────────────────────────────

def read(path: str, page: int = 1) -> dict:
    """The sheet of a DXF, SVG or PDF. Raises Unreadable for anything else, with what to send instead."""
    from . import check
    p = Path(path).expanduser()
    if not p.is_file():
        raise Unreadable(f"there is no file at {path}", "Give the absolute path of the drawing.")
    ext = p.suffix.lower()
    head = p.read_bytes()[:8]
    if ext in RASTER or head.startswith((b"\x89PNG", b"\xff\xd8", b"GIF8", b"RIFF")):
        raise Unreadable("a raster image: its lines and numbers are pixels, not vectors and text, so no size is read "
                         "from it for certain",
                         "Send the drawing as PDF (with its text layer), DXF or SVG, as the CAD program exports it; or "
                         "read the picture with drawing_views and read_document(region=...).", raster=True)
    if ext == ".dxf":
        sh = read_dxf(str(p))
    elif ext == ".svg":
        sh = read_svg(str(p))
    elif ext == ".pdf" or head.startswith(b"%PDF"):
        sh = read_pdf(str(p), page)
        if not sh["text_layer"]:
            raise Unreadable("the PDF has no text layer (a scan or outlined text): its dimensions are pixels, not text",
                             "Export the PDF again from the CAD program with text kept as text, or send DXF or SVG; or "
                             "read the page with drawing_views and read_document(region=...).", raster=True)
    else:
        raise Unreadable(f"{p.suffix or 'this file'} is not a drawing format Form Studio reads",
                         "Send a PDF, DXF or SVG of the drawing.")
    if sh["words"] and not sh["lines"]:
        sh["lines"] = check._lines(sh["words"])
    if not [q for q in sh["prims"] if q["kind"] in ("visible", "hidden")]:
        raise Unreadable("no part lines on the sheet (no visible or hidden outlines were found)",
                         "Send the drawing with its views as lines (not as an embedded picture).")
    return sh
