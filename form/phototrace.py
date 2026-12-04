"""A photo with a reference object to a dimensioned profile: the part's outline as lines and arcs in millimetres.

The photo is taken square on to a flat part lying beside (and in the plane of) something whose size is known.

  1. Foreground: each pixel's distance in colour from the background (the median of the image's border), smoothed
     with a Gaussian (sigma 1 px); the threshold between background and objects by Otsu's method (Otsu 1979).
  2. Edges and contours: the threshold's level line traced by marching squares with the crossing interpolated
     along each pixel edge, so the outline is at sub-pixel positions (where a blurred step edge crosses half its
     height, which is where the edge is). Closed loops only; holes are the loops inside the part.
  3. Scale from the reference:
       card    an ISO/IEC 7810 ID-1 card, 85.60 x 53.98 mm. Its four sides are fitted as lines (total least
               squares on the outline away from the rounded corners), their intersections are the card's corners,
               and the homography of those four points onto the card's rectangle maps every pixel to millimetres
               in the card's plane: perspective in that plane is removed.
       coin    a circle of known diameter (a listed coin, or diameter_mm): scale only. An ellipse there means the
               camera was tilted, which a coin cannot correct; the axis ratio is reported.
       scale   two pixel points a known distance apart (two ruler marks read by the person): scale only.
  4. Lines and arcs: the outline is simplified (Douglas and Peucker 1973) at a tolerance above the pixel noise,
     runs of short segments that fit a circle become arcs (algebraic circle fit, Kasa 1976, checked by the
     geometric residual), the rest are lines fitted by total least squares, and neighbours are joined where they
     intersect. A loop that is one circle becomes a circle.
  5. A form.sketch2d profile (the plain data form/handsketch.py solves): points, lines, arcs and circles, horizontal
     and vertical where a line is within 1.5 degrees of an axis, and the dimensions.

Uncertainty, stated on every dimension (k = 2, about 95 %): an edge is located to u_edge = 0.5 px (assumed: the
blur and the threshold), so a length between two edges carries sqrt(2) u_edge; the scale carries the reference's
own tolerance and the same edge term over the reference's length. u(D)² = (sqrt(2) u_edge / s)² + (D u_s / s)².
Not in the figure, and said so: parallax when the part is thicker than the reference or not in its plane, lens
distortion, and for coin and scale references any tilt of the camera.

A thick part seen at an angle (form/photopose.py): its outline is the top face, the side wall and the bottom face
together, and reads wide. The camera comes from the card (its corners, also as a quadrilateral seen in perspective),
or without a card from the turn that makes two or more round things round (top and bottom rims fitted apart). With
the thickness, the top rim is taken back onto the face through that camera and the vertical edges are dropped; per
edge the picture says whether the wall was inside the outline or read as background. A photo that cannot be turned
square on is left as traced, with the widths across the tilt given as bounds: never stretched into a larger part.

Every dimension is "estimated from the photo": a parameter built from it is *assumed*, never measured.

Pillow and numpy only (OpenCV is Apache-2.0 and scikit-image BSD, both usable under this project's licence; neither
is needed for these steps, so no dependency is added).
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

VERSION = 1
EVIDENCE = "estimated from the photo"
CARD_MM = (85.60, 53.98)                     # ISO/IEC 7810:2019 ID-1 nominal
CARD_TOL_MM = (0.125, 0.055)                 # ISO/IEC 7810 ID-1: 85.47 to 85.72, 53.92 to 54.03
CARD_SOURCE = "ISO/IEC 7810:2019, ID-1: 85.60 x 53.98 mm (85.47 to 85.72 by 53.92 to 54.03)"
COINS = {                                    # diameter in mm
    "eur_0.01": 16.25, "eur_0.02": 18.75, "eur_0.05": 21.25, "eur_0.10": 19.75, "eur_0.20": 22.25, "eur_0.50": 24.25,
    "eur_1": 23.25, "eur_2": 25.75,
    "usd_0.01": 19.05, "usd_0.05": 21.21, "usd_0.10": 17.91, "usd_0.25": 24.26,
}
COIN_SOURCE = {"eur": "European Central Bank, common sides of euro coins (diameters)",
               "usd": "United States Mint, coin specifications (diameters)"}
COIN_TOL_MM = 0.1                            # assumed: wear and minting tolerance, no published figure used
U_EDGE_PX = 0.5                              # assumed: how well one edge is located
MAX_SIDE = 1800
HV_DEG = 1.5
ROUND_OK = 0.03                              # how close to round (RMS over the rim's half size) the rims must come out


class PhotoError(ValueError):
    def __init__(self, msg: str, hint: str = ""):
        super().__init__(msg)
        self.hint = hint


# ── image to loops ───────────────────────────────────────────────────────────────────────────────────────────────

def load(path, max_side: int = MAX_SIDE) -> tuple[np.ndarray, float]:
    """(the image as float RGB in 0..1, the factor it was shrunk by)."""
    from PIL import Image, ImageOps
    p = Path(str(path)).expanduser()
    if not p.is_file():
        raise PhotoError(f"No photo at {p}.")
    try:
        im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
    except Exception as e:                                  # noqa: BLE001 - Pillow raises many things for a bad file
        raise PhotoError(f"{p.name} is not a picture Form Studio can read ({type(e).__name__}).") from None
    f = 1.0
    if max(im.size) > max_side:
        f = max_side / max(im.size)
        im = im.resize((max(1, round(im.size[0] * f)), max(1, round(im.size[1] * f))), Image.LANCZOS)
    return np.asarray(im, dtype=np.float64) / 255.0, f


def _blur(a: np.ndarray, sigma: float = 1.0) -> np.ndarray:
    r = max(1, int(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    p = np.pad(a, ((r, r), (0, 0)), mode="edge")
    a = sum(k[i] * p[i:i + a.shape[0]] for i in range(2 * r + 1))
    p = np.pad(a, ((0, 0), (r, r)), mode="edge")
    return sum(k[i] * p[:, i:i + a.shape[1]] for i in range(2 * r + 1))


def foreground(img: np.ndarray) -> tuple[np.ndarray, float]:
    """(each pixel's distance from the background colour, smoothed; Otsu's threshold on it)."""
    border = np.concatenate([img[0], img[-1], img[:, 0], img[:, -1]])
    bg = np.median(border, axis=0)
    d = _blur(np.sqrt(((img - bg) ** 2).sum(axis=2)))
    hist, edges = np.histogram(d, bins=256)
    mids = 0.5 * (edges[:-1] + edges[1:])
    w0 = np.cumsum(hist)
    w1 = w0[-1] - w0
    m0 = np.cumsum(hist * mids)
    mu0 = m0 / np.maximum(w0, 1)
    mu1 = (m0[-1] - m0) / np.maximum(w1, 1)
    k = int(np.argmax(w0 * w1 * (mu0 - mu1) ** 2))
    t = float(0.5 * (mu0[k] + mu1[k]))                      # midway between the two classes: half the step's height
    if float(mu1[k] - mu0[k]) < 0.04:
        raise PhotoError("The photo shows nothing that stands out from its background.",
                         "Photograph the part on a plain surface of a different colour, evenly lit.")
    return d, t


def contours(d: np.ndarray, t: float) -> list[np.ndarray]:
    """Closed level lines of d at t as (n, 2) arrays of (x, y) in pixels, y down, sub-pixel. The image is padded with
    background, so an object cut by the frame still closes (along the frame)."""
    g = np.pad(d, 1, mode="constant", constant_values=min(float(d.min()), t - 1.0)) - t
    g = np.where(g == 0.0, 1e-12, g)
    H, W = g.shape
    ins = g > 0
    code = (ins[:-1, :-1] * 1 + ins[:-1, 1:] * 2 + ins[1:, 1:] * 4 + ins[1:, :-1] * 8)
    ys, xs = np.nonzero((code > 0) & (code < 15))
    # edge ids: horizontal edge (y, x)-(y, x+1) -> 2 * (y * W + x); vertical edge (y, x)-(y+1, x) -> 2 * (y * W + x) + 1
    def eid(y, x, vertical):
        return 2 * (y * W + x) + (1 if vertical else 0)
    # per case: pairs of cell edges (0 top, 1 right, 2 bottom, 3 left) joined, the inside on the left of a -> b
    table = {1: [(3, 0)], 2: [(0, 1)], 3: [(3, 1)], 4: [(1, 2)], 5: [(3, 0), (1, 2)], 6: [(0, 2)], 7: [(3, 2)],
             8: [(2, 3)], 9: [(2, 0)], 10: [(0, 1), (2, 3)], 11: [(2, 1)], 12: [(1, 3)], 13: [(1, 0)], 14: [(0, 3)]}
    nxt: dict = {}
    for y, x, c in zip(ys.tolist(), xs.tolist(), code[ys, xs].tolist()):
        e = (eid(y, x, False), eid(y, x + 1, True), eid(y + 1, x, False), eid(y, x, True))
        for a, b in table[c]:
            nxt[e[a]] = e[b]

    def point(e):
        v, k = e % 2, e // 2
        y, x = divmod(k, W)
        if v:
            a, b = g[y, x], g[y + 1, x]
            return (x - 1.0, y - 1.0 + a / (a - b))
        a, b = g[y, x], g[y, x + 1]
        return (x - 1.0 + a / (a - b), y - 1.0)

    loops = []
    while nxt:
        start, e = next(iter(nxt)), None
        e = start
        pts = []
        while True:
            pts.append(point(e))
            n = nxt.pop(e, None)
            if n is None or n == start:
                break
            e = n
        if len(pts) >= 8 and n == start:
            loops.append(np.array(pts))
    return loops


def _retrace(d: np.ndarray, P: np.ndarray, t: float, pad: int = 6):
    """One object's outline and holes traced again at half the object's own height: (outline, positive area;
    [holes, negative area]) in the image's pixels."""
    x0, y0 = np.maximum(np.floor(P.min(axis=0)).astype(int) - pad, 0)
    x1, y1 = np.ceil(P.max(axis=0)).astype(int) + pad + 1
    crop = d[y0:y1, x0:x1]
    top = crop[crop > t]
    if not len(top):
        return P, []
    level = 0.5 * float(np.median(top))
    loops = [L + np.array([x0, y0], float) for L in contours(crop, level)]
    if not loops:
        return P, []
    big = max(loops, key=lambda L: abs(_area(L)))
    sign = 1.0 if _area(big) > 0 else -1.0
    c = P.mean(axis=0)
    if not (_inside(tuple(c), big) or abs(abs(_area(big)) / abs(_area(P)) - 1.0) < 0.2):
        return P, []
    holes = [L[::int(sign)] for L in loops if L is not big and _area(L) * sign < 0 and _inside(tuple(L.mean(axis=0)), big)]
    return big[::int(sign)], holes


def _area(P: np.ndarray) -> float:
    x, y = P[:, 0], P[:, 1]
    return float(0.5 * (x * np.roll(y, -1) - np.roll(x, -1) * y).sum())


def _perimeter(P: np.ndarray) -> float:
    return float(np.linalg.norm(np.roll(P, -1, axis=0) - P, axis=1).sum())


def _inside(pt, P: np.ndarray) -> bool:
    x, y = pt
    x0, y0 = P[:, 0], P[:, 1]
    x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
    cross = ((y0 > y) != (y1 > y)) & (x < (x1 - x0) * (y - y0) / np.where(y1 != y0, y1 - y0, 1e-30) + x0)
    return bool(cross.sum() % 2)


# ── fitting ──────────────────────────────────────────────────────────────────────────────────────────────────────

def fit_line(P: np.ndarray):
    """Total least squares: (a point on the line, its unit direction, the largest distance of a point from it)."""
    c = P.mean(axis=0)
    _u, _s, vt = np.linalg.svd(P - c, full_matrices=False)
    d = vt[0]
    n = np.array([-d[1], d[0]])
    return c, d, float(np.abs((P - c) @ n).max())


def fit_circle(P: np.ndarray):
    """(centre, radius, the largest radial residual): the algebraic fit of Kasa (1976), then two Gauss-Newton steps
    on the geometric distance."""
    x, y = P[:, 0], P[:, 1]
    A = np.column_stack([2 * x, 2 * y, np.ones(len(P))])
    sol, *_ = np.linalg.lstsq(A, x * x + y * y, rcond=None)
    cx, cy = sol[0], sol[1]
    r = math.sqrt(max(sol[2] + cx * cx + cy * cy, 1e-18))
    for _ in range(2):
        dx, dy = x - cx, y - cy
        rho = np.maximum(np.hypot(dx, dy), 1e-12)
        J = np.column_stack([-dx / rho, -dy / rho, -np.ones(len(P))])
        step, *_ = np.linalg.lstsq(J, -(rho - r), rcond=None)
        cx, cy, r = cx + step[0], cy + step[1], r + step[2]
    res = np.abs(np.hypot(x - cx, y - cy) - r)
    return np.array([cx, cy]), float(r), float(res.max())


def simplify(P: np.ndarray, tol: float) -> list[int]:
    """Douglas-Peucker on a closed loop: the indices kept, in order. Starts from the two points farthest apart."""
    n = len(P)
    i0 = int(np.argmax(np.linalg.norm(P - P.mean(axis=0), axis=1)))
    i1 = int(np.argmax(np.linalg.norm(P - P[i0], axis=1)))
    keep = {i0, i1}

    def run(a, b):                                           # indices a -> b going forward (cyclic)
        stack = [(a, b)]
        while stack:
            a, b = stack.pop()
            m = (b - a) % n
            if m < 2:
                continue
            idx = (a + np.arange(1, m)) % n
            A, B = P[a], P[b % n]
            ab = B - A
            L = np.linalg.norm(ab)
            Q = P[idx] - A
            dist = np.abs(Q[:, 0] * ab[1] - Q[:, 1] * ab[0]) / L if L > 1e-12 else np.linalg.norm(Q, axis=1)
            k = int(np.argmax(dist))
            if dist[k] > tol:
                j = int(idx[k])
                keep.add(j)
                stack.append((a, j))
                stack.append((j, b))
    a, b = sorted((i0, i1))
    run(a, b)
    run(b, a + n)
    return sorted(keep)


def _span(P, i, j):
    n = len(P)
    return P[(i + np.arange((j - i) % n + 1)) % n] if j != i else P


def fit_loop(P: np.ndarray, tol: float) -> list[dict]:
    """A closed outline (points in mm, counter-clockwise) as lines and arcs within tol: [{"k": "line", "a", "b"} |
    {"k": "arc", "c", "r", "a", "b", "ccw"} | {"k": "circle", "c", "r"}], end to start."""
    c, r, res = fit_circle(P)
    if res <= tol:
        return [{"k": "circle", "c": c.tolist(), "r": r, "residual": res}]
    idx = simplify(P, tol)
    m = len(idx)
    size = float(np.ptp(P, axis=0).max())
    prims, i, used = [], 0, 0
    while used < m:
        best = None
        for k in range(2, m - used + 1):
            Q = _span(P, idx[i % m], idx[(i + k) % m]) if k < m else P
            if len(Q) < 6:
                continue
            cc, rr, rs = fit_circle(Q)
            if rs > tol or rr > 20 * size:
                break
            _c0, _d0, line_res = fit_line(Q)
            a0 = math.atan2(Q[0][1] - cc[1], Q[0][0] - cc[0])
            sweep = float(np.abs(np.unwrap(np.arctan2(Q[:, 1] - cc[1], Q[:, 0] - cc[0]))[-1] - a0))
            if line_res > tol and sweep >= math.radians(20):
                best = (k, cc, rr, rs, sweep)
        if best:
            k, cc, rr, rs, sweep = best
            Q = _span(P, idx[i % m], idx[(i + k) % m])
            mid = Q[len(Q) // 2]
            cr = (Q[0][0] - cc[0]) * (mid[1] - cc[1]) - (Q[0][1] - cc[1]) * (mid[0] - cc[0])
            prims.append({"k": "arc", "c": cc, "r": rr, "ccw": bool(cr > 0), "residual": rs, "sweep": sweep,
                          "i": idx[i % m], "j": idx[(i + k) % m]})
            i += k
            used += k
        else:
            Q = _span(P, idx[i % m], idx[(i + 1) % m])
            c0, d0, rs = fit_line(Q)
            if d0 @ (Q[-1] - Q[0]) < 0:
                d0 = -d0
            prims.append({"k": "line", "p": c0, "d": d0, "residual": rs, "i": idx[i % m], "j": idx[(i + 1) % m]})
            i += 1
            used += 1
    # two lines in a row that are one line within the tolerance become one (a stub left where an arc ended, or
    # the vertex the simplification started from when that fell on a side)
    merged = True
    while merged and len(prims) > 2:
        merged = False
        for k in range(len(prims)):
            a, b = prims[k], prims[(k + 1) % len(prims)]
            if a["k"] != "line" or b["k"] != "line":
                continue
            Q = _span(P, a["i"], b["j"])
            c0, d0, rs = fit_line(Q)
            if rs <= tol:
                if d0 @ (Q[-1] - Q[0]) < 0:
                    d0 = -d0
                prims[k] = {"k": "line", "p": c0, "d": d0, "residual": rs, "i": a["i"], "j": b["j"]}
                del prims[(k + 1) % len(prims)]
                merged = True
                break
    # a line shorter than four tolerances between two lines that meet at an angle is the blur's rounding of their
    # corner, not a chamfer that can be told from the photo: it goes, and its neighbours meet at the corner
    k = 0
    while k < len(prims) and len(prims) > 3:
        q, a, b = prims[k], prims[k - 1], prims[(k + 1) % len(prims)]
        if (q["k"] == "line" and a["k"] == "line" and b["k"] == "line" and np.linalg.norm(P[q["j"]] - P[q["i"]]) < 4.0 * tol
                and abs(a["d"][0] * b["d"][1] - a["d"][1] * b["d"][0]) > math.sin(math.radians(20))):
            a["j"] = b["i"] = q["j"]
            del prims[k]
            continue
        k += 1
    # join neighbours: the corner between two primitives
    n = len(prims)
    corners, tangent = [], []
    for k in range(n):
        a, b = prims[k], prims[(k + 1) % n]
        v = P[a["j"]]
        tangent.append(False)
        ln, ar = (a, b) if a["k"] == "line" else (b, a)
        if ln["k"] == "line" and ar["k"] == "arc":
            foot = ln["p"] + ((ar["c"] - ln["p"]) @ ln["d"]) * ln["d"]
            if abs(np.linalg.norm(ar["c"] - foot) - ar["r"]) <= 2.0 * tol and np.linalg.norm(foot - v) < 0.6 * ar["r"] + 4 * tol:
                # the line touches the arc: they meet at the foot of the centre on the line (where a chord and its
                # arc part company cannot be read off the outline to better than sqrt(2 r tol))
                corners.append(foot)
                tangent[-1] = True
                continue
        if a["k"] == "line" and b["k"] == "line":
            den = a["d"][0] * b["d"][1] - a["d"][1] * b["d"][0]
            if abs(den) > math.sin(math.radians(3)):
                w = b["p"] - a["p"]
                t = (w[0] * b["d"][1] - w[1] * b["d"][0]) / den
                x = a["p"] + t * a["d"]
                if np.linalg.norm(x - v) < 8 * tol + 0.02 * size:
                    v = x
        else:
            for _ in range(3):                               # onto both: alternate projections
                for q in (a, b):
                    if q["k"] == "line":
                        v = q["p"] + ((v - q["p"]) @ q["d"]) * q["d"]
                    else:
                        w = v - q["c"]
                        v = q["c"] + w / max(np.linalg.norm(w), 1e-12) * q["r"]
        corners.append(v)
    out = []
    for k in range(n):
        a, b = corners[(k - 1) % n], corners[k]
        q = prims[k]
        if q["k"] == "line":
            out.append({"k": "line", "a": a.tolist(), "b": b.tolist(), "residual": q["residual"]})
        else:
            sweep = abs(math.atan2(*(b - q["c"])[::-1]) - math.atan2(*(a - q["c"])[::-1])) % (2 * math.pi)
            if abs(sweep - q["sweep"]) > math.pi / 2:
                sweep = 2 * math.pi - sweep
            out.append({"k": "arc", "c": q["c"].tolist(), "r": q["r"], "a": a.tolist(), "b": b.tolist(), "ccw": q["ccw"],
                        "residual": q["residual"], "sweep_deg": math.degrees(sweep), "seen_deg": math.degrees(q["sweep"])})
        out[-1]["tangent_end"] = bool(tangent[k])             # touches the next primitive
        out[-1]["tangent_start"] = bool(tangent[(k - 1) % n])
    return out


# ── the reference ────────────────────────────────────────────────────────────────────────────────────────────────

def _hull(P: np.ndarray) -> np.ndarray:
    pts = np.unique(np.round(P, 6), axis=0)
    pts = pts[np.lexsort((pts[:, 1], pts[:, 0]))]

    def half(seq):
        h = []
        for p in seq:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h[:-1]
    return np.array(half(pts) + half(pts[::-1]))


def min_rect(P: np.ndarray):
    """The smallest rectangle round the points: (centre, long direction, long side, short side)."""
    Hh = _hull(P)
    best = None
    for k in range(len(Hh)):
        e = Hh[(k + 1) % len(Hh)] - Hh[k]
        L = np.linalg.norm(e)
        if L < 1e-9:
            continue
        u = e / L
        v = np.array([-u[1], u[0]])
        a, b = Hh @ u, Hh @ v
        w, h = a.max() - a.min(), b.max() - b.min()
        if best is None or w * h < best[0]:
            cen = u * (a.max() + a.min()) / 2 + v * (b.max() + b.min()) / 2
            best = (w * h, cen, u if w >= h else v, max(w, h), min(w, h))
    return best[1], best[2], best[3], best[4]


def card_corners(P: np.ndarray):
    """The four corners of a card's outline (pixels), where its fitted sides meet, in order round the card starting
    with a long side: (corners (4, 2), the largest distance of a side's points from its line)."""
    cen, u, L, S = min_rect(P)
    v = np.array([-u[1], u[0]])
    a, b = (P - cen) @ u, (P - cen) @ v
    sides, worst = [], 0.0
    for coord, other, half, span in ((b, a, -S / 2, L), (a, b, L / 2, S), (b, a, S / 2, L), (a, b, -L / 2, S)):
        sel = (np.abs(coord - half) < 0.04 * S + 1.5) & (np.abs(other) < 0.30 * span)
        if sel.sum() < 6:
            raise PhotoError("The reference does not look like a card: a side could not be found.",
                             "Lay the whole card flat in view, or give another reference.")
        c0, d0, res = fit_line(P[sel])
        worst = max(worst, res)
        sides.append((c0, d0))
    out = []
    for k in range(4):
        (p0, d0), (p1, d1) = sides[k], sides[(k + 1) % 4]
        den = d0[0] * d1[1] - d0[1] * d1[0]
        w = p1 - p0
        t = (w[0] * d1[1] - w[1] * d1[0]) / den
        out.append(p0 + t * d0)
    # corners between side k and k+1: (bottom, right), (right, top), (top, left), (left, bottom)
    return np.array([out[3], out[0], out[1], out[2]]), worst


def homography(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """The 3 x 3 projective map of four points onto four points (direct linear transform)."""
    A = []
    for (x, y), (X, Y) in zip(src, dst):
        A.append([x, y, 1, 0, 0, 0, -X * x, -X * y, -X])
        A.append([0, 0, 0, x, y, 1, -Y * x, -Y * y, -Y])
    _u, _s, vt = np.linalg.svd(np.array(A, float))
    Hm = vt[-1].reshape(3, 3)
    return Hm / Hm[2, 2]


def apply_h(Hm: np.ndarray, P: np.ndarray) -> np.ndarray:
    q = np.column_stack([P, np.ones(len(P))]) @ Hm.T
    return q[:, :2] / q[:, 2:3]


def _shape_scores(P: np.ndarray) -> dict:
    A, per = abs(_area(P)), _perimeter(P)
    _cen, _u, L, S = min_rect(P)
    return {"area": A, "circularity": 4 * math.pi * A / (per * per), "rectangularity": A / (L * S), "aspect": L / S,
            "long": L, "short": S}


# the keys _reference reads for each kind of reference ("ruler" and "px_per_mm" are names of a scale)
_SCALE_KEYS = ("kind", "points", "length_mm", "tolerance_mm", "point_px", "px_per_mm", "relative_uncertainty")
REFERENCE_KEYS = {"card": ("kind", "at"), "coin": ("kind", "coin", "diameter_mm", "tolerance_mm", "at"),
                  "scale": _SCALE_KEYS, "ruler": _SCALE_KEYS, "px_per_mm": _SCALE_KEYS,
                  "length": ("kind", "length_mm", "tolerance_mm")}


def check_reference(ref, where: str = "reference") -> dict:
    """A reference's kind and keys as _reference reads them; StudioError naming an unknown kind or key."""
    from .strict import strict_choice, strict_keys
    strict_keys(ref, sorted({k for ks in REFERENCE_KEYS.values() for k in ks}), where)
    kind = strict_choice(str((ref or {}).get("kind") or "card").lower(), tuple(REFERENCE_KEYS), f"{where}.kind")
    return strict_keys(ref, REFERENCE_KEYS[kind], f"{where} ({kind})")


# ── a photo not taken square on ───────────────────────────────────────────────────────────────────────────────────

def fit_ellipse(P: np.ndarray):
    """Least-squares conic through points (n, 2), as an ellipse: (centre (2,), semi-axes (major, minor), the minor
    axis's unit direction, geometric RMS residual in the points' units), or None when the conic is not an ellipse."""
    x, y = P[:, 0], P[:, 1]
    mx, my = float(x.mean()), float(y.mean())
    sc = float(max(np.ptp(x), np.ptp(y))) or 1.0
    u, v = (x - mx) / sc, (y - my) / sc
    D = np.c_[u * u, u * v, v * v, u, v, np.ones_like(u)]
    _, _, vt = np.linalg.svd(D, full_matrices=False)
    a, b, c, d, e, f = vt[-1]
    M = np.array([[a, b / 2], [b / 2, c]])
    w, V = np.linalg.eigh(M)
    if w[0] * w[1] <= 0:
        return None
    try:
        cen = np.linalg.solve(2 * M, [-d, -e])
    except np.linalg.LinAlgError:
        return None
    k = -(f + d * cen[0] / 2 + e * cen[1] / 2)
    if k / w[0] <= 0 or k / w[1] <= 0:
        return None
    ax = np.sqrt(k / w)                                  # semi-axes along V's columns
    i_major = int(np.argmax(ax))
    major, minor = float(ax[i_major]) * sc, float(ax[1 - i_major]) * sc
    ndir = V[:, 1 - i_major]
    C = cen * sc + np.array([mx, my])
    Q = P - C
    t = np.c_[Q @ V[:, i_major], Q @ ndir]
    rho = np.sqrt((t[:, 0] / major) ** 2 + (t[:, 1] / minor) ** 2)
    res = float(np.sqrt(np.mean(((rho - 1) * minor) ** 2)))
    return C, (major, minor), ndir / np.linalg.norm(ndir), res


def oblique(part_px: np.ndarray, holes: list) -> dict:
    """Is the photo square on to the part? Read from what should be round: see-through holes fitted as ellipses, and
    the round ends of the outline (windows of a twelfth of it that fit an ellipse within 1.5 px and are much smaller
    than the part). Returns {"holes": [...], "ends": [...], "ratio", "minor_dir", "from"}: the axis ratio (1 = square
    on) and the direction the photo is foreshortened in, from the holes when there are any, else from the ends."""
    size = float(np.ptp(part_px, axis=0).max())
    hs = []
    for H in holes:
        if len(H) < 16 or abs(_area(H)) < 30:
            continue
        e = fit_ellipse(H)
        if e and e[3] <= 1.0:
            hs.append({"at": [round(float(x), 1) for x in e[0]], "ratio": round(e[1][1] / e[1][0], 3),
                       "minor_dir": [round(float(x), 3) for x in e[2]], "diameter_px": round(2 * e[1][0], 1), "_pts": H})
    # the round ends: each run of arcs between two straight sides of the outline (fit_loop), taken whole
    ends = []
    P = part_px if _area(part_px) > 0 else part_px[::-1]
    try:
        prims = fit_loop(P, 1.5)
    except Exception:                                   # noqa: BLE001 - no ends read: nothing claimed
        prims = []
    if len(prims) > 2 and any(q["k"] == "line" for q in prims):
        k0 = next(i for i, q in enumerate(prims) if q["k"] == "line")
        order = prims[k0:] + prims[:k0]
        runs, cur = [], []
        short = 0.08 * size                             # a short straight bit inside a rounded end belongs to it
        for q in order + [order[0]]:
            if q["k"] == "arc" or (cur and math.dist(q["a"], q["b"]) < short):
                cur.append(q)
            elif cur:
                while cur and cur[-1]["k"] != "arc":
                    cur.pop()
                runs.append(cur)
                cur = []
        for run in runs:
            seen = sum(q.get("seen_deg", 0.0) for q in run)
            if seen < 120:
                continue
            ia = int(np.argmin(np.linalg.norm(P - np.asarray(run[0]["a"]), axis=1)))
            ib = int(np.argmin(np.linalg.norm(P - np.asarray(run[-1]["b"]), axis=1)))
            Q = _span(P, ia, ib)
            e = fit_ellipse(Q) if len(Q) >= 12 else None
            if not e or e[3] > 3.0 or e[1][0] > 0.6 * size:
                continue
            ends.append({"at": [round(float(x), 1) for x in e[0]], "ratio": round(e[1][1] / e[1][0], 3),
                         "minor_dir": [round(float(x), 3) for x in e[2]], "residual_px": round(e[3], 2),
                         "turn_deg": round(seen), "_pts": Q})
    out = {"holes": hs, "ends": ends[:6]}
    src = hs if hs else ends
    if src:
        r = float(np.median([x["ratio"] for x in src]))
        dirs = np.array([x["minor_dir"] for x in src])
        dirs = dirs * np.sign(dirs @ dirs[0])[:, None]
        d = dirs.mean(axis=0)
        agree = None
        if len(src) > 1:
            cosd = np.abs(dirs @ (d / np.linalg.norm(d)))
            agree = bool(np.ptp([x["ratio"] for x in src]) <= 0.15 and cosd.min() >= math.cos(math.radians(20)))
        out.update({"ratio": round(r, 3), "minor_dir": [round(float(x), 3) for x in d / np.linalg.norm(d)],
                    "tilt_deg": round(math.degrees(math.acos(min(1.0, r))), 1), "from": "holes" if hs else "round ends",
                    "readings": len(src), "agree": agree})
    return out


def _reference(loops: list, ref: dict, shrink: float, img_wh=None):
    """(index of the reference's loop or None, a function pixel points -> mm, scale record)."""
    kind = str(ref.get("kind") or "card").lower()
    if kind in ("scale", "ruler", "px_per_mm"):
        if ref.get("px_per_mm"):
            s = float(ref["px_per_mm"]) * shrink
            L_px, L_mm, u_ref = None, None, float(ref.get("tolerance_mm", 0.0))
            rel = float(ref.get("relative_uncertainty", 0.0))
        else:
            try:
                (x0, y0), (x1, y1) = ref["points"]
                L_mm = float(ref["length_mm"])
            except (KeyError, TypeError, ValueError):
                raise PhotoError('A scale reference is {"kind": "scale", "points": [[x, y], [x, y]], "length_mm": L}: '
                                 'two points in the photo (pixels) a known distance apart.',
                                 "For a ruler, give the pixel positions of two of its marks and the millimetres between them.") from None
            L_px = math.hypot(x1 - x0, y1 - y0) * shrink
            if L_px < 10 or L_mm <= 0:
                raise PhotoError("The two scale points are too close together.", "Use marks at least 10 pixels apart.")
            s = L_px / L_mm
            u_ref = float(ref.get("tolerance_mm", 0.25))
            rel = math.hypot(u_ref / L_mm, math.sqrt(2) * float(ref.get("point_px", 1.0)) * shrink / L_px)
        rec = {"kind": "scale", "px_per_mm": s / shrink, "relative_uncertainty": rel,
               "reference_tolerance_mm": u_ref, "perspective_corrected": False,
               "note": "two points a known distance apart: scale only; the points are taken as read to 1 px and the "
                       "length to its tolerance (0.25 mm assumed for ruler marks unless given)"}
        return None, (lambda P: P / s), rec
    scored = [(_shape_scores(P), i) for i, P in enumerate(loops) if _area(P) > 0]
    at = ref.get("at")
    if at is not None:
        at = (float(at[0]) * shrink, float(at[1]) * shrink)
        scored = [(sc, i) for sc, i in scored if _inside(at, loops[i])]
        if not scored:
            raise PhotoError("No object lies under the reference's point.", "Give a pixel inside the reference object.")
    if kind == "card":
        want = CARD_MM[0] / CARD_MM[1]
        dst = np.array([[0, 0], [CARD_MM[0], 0], [CARD_MM[0], CARD_MM[1]], [0, CARD_MM[1]]], float)
        cands = [(abs(sc["aspect"] / want - 1), i, sc) for sc, i in scored if sc["rectangularity"] > 0.95]
        cands = [c for c in cands if c[0] < 0.08] if at is None else cands
        persp = None
        if not cands or at is not None:
            # seen at an angle the card is a quadrilateral, not a rectangle: four straight sides whose corners give a
            # camera in which they meet square and at the card's proportions (pose_from_plane's scale_ratio)
            from .photopose import pose_from_plane, quad_corners
            centre = np.array([img_wh[0], img_wh[1]], float) * shrink / 2 if img_wh else None
            best = None
            for sc, i in scored:
                q = quad_corners(loops[i])
                if q is None or centre is None:
                    continue
                corners, res = q
                fill = sc["area"] / max(abs(_area(corners)), 1e-9)
                if not (0.96 < fill < 1.01) or res > 0.02 * math.sqrt(sc["area"]) + 2.0:
                    continue
                for roll in (0, 1):
                    for cs in (np.roll(corners, -roll, axis=0), np.roll(corners[::-1], -roll, axis=0)):
                        Hm_ = homography(cs, dst)
                        pose = pose_from_plane(np.linalg.inv(Hm_), centre)
                        if pose is None:
                            continue
                        bad = abs(pose["scale_ratio"] - 1.0)
                        if bad < 0.08 and (best is None or bad < best[0]):
                            best = (bad, i, sc, cs, Hm_, res, pose)
            if best is not None:
                _b, i, sc, corners, Hm, side_res, persp = best
                cands = []
            elif not cands:
                raise PhotoError("No bank card was found in the photo (a rounded rectangle of 85.60 x 53.98 mm).",
                                 "Lay the card flat beside the part, whole and unobscured, on a plain background; or give "
                                 "reference={\"kind\": \"card\", \"at\": [x, y]} with a pixel on the card.")
        if persp is None:
            _d, i, sc = min(cands)
            corners, side_res = card_corners(loops[i])
            if (corners[1] - corners[0]) @ (corners[1] - corners[0]) < (corners[2] - corners[1]) @ (corners[2] - corners[1]):
                corners = np.roll(corners, -1, axis=0)
            Hm = homography(corners, dst)
        sides = [float(np.linalg.norm(corners[(k + 1) % 4] - corners[k])) for k in range(4)]
        s_long, s_short = (sides[0] + sides[2]) / 2 / CARD_MM[0], (sides[1] + sides[3]) / 2 / CARD_MM[1]
        s = math.sqrt(s_long * s_short)
        # the scale's relative uncertainty: the card's tolerance and the edge term, on its short side (the worse one)
        rel = max(math.hypot(CARD_TOL_MM[k] / CARD_MM[k], math.sqrt(2) * U_EDGE_PX / (CARD_MM[k] * s)) for k in (0, 1))
        rec = {"kind": "card", "px_per_mm": s / shrink, "relative_uncertainty": rel, "source": CARD_SOURCE,
               "reference_tolerance_mm": list(CARD_TOL_MM), "perspective_corrected": True,
               "anisotropy": s_long / s_short - 1.0, "opposite_sides_ratio": [sides[0] / sides[2], sides[1] / sides[3]],
               "side_fit_px": side_res, "aspect_found": sc["aspect"], "aspect_expected": want,
               "note": "the card's four corners give a homography: perspective in the card's plane is removed",
               "_H": Hm}
        return i, (lambda P: apply_h(Hm, P)), rec
    if kind == "coin":
        coin = ref.get("coin")
        if ref.get("diameter_mm"):
            dia, src, tol = float(ref["diameter_mm"]), "given", float(ref.get("tolerance_mm", COIN_TOL_MM))
        elif coin in COINS:
            dia, src, tol = COINS[coin], COIN_SOURCE[coin.split("_")[0]], float(ref.get("tolerance_mm", COIN_TOL_MM))
        else:
            raise PhotoError("Which coin? Give coin= or diameter_mm=.", "Coins: " + ", ".join(sorted(COINS)) + ".")
        cands = [(-sc["circularity"], i, sc) for sc, i in scored if sc["circularity"] > 0.97 and sc["aspect"] < 1.15]
        if not cands:
            raise PhotoError("No coin was found in the photo (a round object).",
                             "Lay the coin flat beside the part on a plain background, or give reference.at = [x, y].")
        if at is None and len(cands) > 1:                      # several round things: the one nearest the coin's size is not knowable; take the roundest
            cands.sort()
        _c, i, sc = cands[0]
        _cen, _u, L, S = min_rect(loops[i])
        d_px = math.sqrt(4 * sc["area"] / math.pi)
        s = d_px / dia
        rel = math.hypot(tol / dia, math.sqrt(2) * U_EDGE_PX / d_px)
        rec = {"kind": "coin", "coin": coin, "diameter_mm": dia, "source": src, "px_per_mm": s / shrink,
               "relative_uncertainty": rel, "reference_tolerance_mm": tol, "tolerance_assumed": "tolerance_mm" not in ref,
               "perspective_corrected": False, "axis_ratio": L / S,
               "note": "scale only: a coin cannot correct a tilted camera"
                       + (f"; the coin reads as an ellipse ({L / S:.3f}:1), so the camera was tilted and lengths along "
                          f"the short axis read up to {(L / S - 1) * 100:.1f} % short" if L / S > 1.01 else "")}
        return i, (lambda P: P / s), rec
    raise PhotoError(f"Unknown reference “{kind}”.", "card, coin or scale.")


# ── the side wall of a thick part seen at an angle ───────────────────────────────────────────────────────────────

def exif_focal_px(path) -> float | None:
    """The focal length in the photo's pixels from its EXIF 35 mm equivalent (a full frame's diagonal is 43.27 mm),
    or None."""
    from PIL import Image
    try:
        with Image.open(Path(str(path)).expanduser()) as im:
            ex = im.getexif()
            f35 = ex.get_ifd(0x8769).get(0xA405) or ex.get(0xA405)
            if f35 and float(f35) > 5:
                return float(f35) * math.hypot(*im.size) / 43.27
    except Exception:                                       # noqa: BLE001 - no EXIF: the focal length is assumed
        return None
    return None


def _wall_votes(L, radial, to_top, to_bottom, to_px, pix, hole=False):
    """Per point of a loop where the side wall faces the camera: is the wall inside the traced outline? Read from the
    picture: the band between the rim and where the other rim would be differs in colour from the top face (the wall
    is in), or the band outside the outline is not background (the wall is out, darker than the threshold). Returns
    (per-point bool array, counts [in, out, undecided])."""
    from .photopose import smooth_votes, split_rims
    n = len(L)
    if pix is None:
        return np.ones(n, bool), np.array([0, 0, 0])
    img, d, thr = pix["img"], pix["d"], pix["thr"]
    hh, ww = d.shape

    def at(A, Q):
        px = np.rint(to_px(Q)).astype(int)
        ok = (px[:, 0] >= 0) & (px[:, 0] < ww) & (px[:, 1] >= 0) & (px[:, 1] < hh)
        px = np.clip(px, 0, [ww - 1, hh - 1])
        return A[px[:, 1], px[:, 0]], ok
    _top, near = split_rims(L, radial(L), 0.17, 3, hole)
    border = np.concatenate([img[0], img[-1], img[:, 0], img[:, -1]])
    bg = np.median(border, axis=0)
    P = pix["part_px"]
    x0, y0 = np.maximum(np.floor(P.min(axis=0)).astype(int), 0)
    x1, y1 = np.ceil(P.max(axis=0)).astype(int) + 1
    crop, dc = img[y0:y1, x0:x1], d[y0:y1, x0:x1]
    face = np.median(crop[dc > thr], axis=0) if (dc > thr).any() else bg
    v = np.ones(n, bool)
    known = np.zeros(n, bool)
    cnt = np.array([0, 0, 0])
    idx = np.nonzero(near)[0]
    if len(idx):
        p = L[idx]
        qt, qb = to_top(p), to_bottom(p)
        band_px = np.linalg.norm(to_px(qt) - to_px(p), axis=1)
        cin = np.mean([at(img, p + f * (qt - p))[0] for f in (0.35, 0.5, 0.65)], axis=0)
        dout = np.mean([at(d, p + f * (qb - p))[0] for f in (0.55, 0.7, 0.85)], axis=0)
        shade = np.linalg.norm(cin - face, axis=1)
        for j, i in enumerate(idx):
            if band_px[j] < 3.0:
                cnt[2] += 1
                continue
            if shade[j] > 0.1 or dout[j] < 0.25 * thr:
                v[i], known[i] = True, True
                cnt[0] += 1
            elif dout[j] > 0.45 * thr:
                v[i], known[i] = False, True
                cnt[1] += 1
            else:
                cnt[2] += 1
    return smooth_votes(v, known), cnt


def _side_wall(P0, H0, t, Hcard, view, scale, shrink, img_wh, exif_f, pix: dict | None = None) -> dict:
    """The camera on the table's plane (mm frame of to_mm) and, with the thickness t, the outline and holes with the
    side wall taken out (photopose.drop_side_wall). Never applied when it would make the part larger or lose most of
    it: then it is said, and the outline is left as traced."""
    from .photopose import PHONE_F, drop_side_wall, pose_from_plane
    centre = np.array(img_wh, float) * shrink / 2
    long_px = max(img_wh) * shrink
    out: dict = {}
    if Hcard is not None:
        Hinv = np.linalg.inv(Hcard)

        def to_px(Q):
            return apply_h(Hinv, Q)
        pose = pose_from_plane(Hinv, centre, exif_f, PHONE_F * long_px)
        if pose is None:
            return {"note": "the camera could not be told from the card"}
        N, Hc = pose["nadir"], pose["height"]
        out["camera"] = {"tilt_deg": round(pose["tilt_deg"], 1), "height_mm": round(Hc, 1),
                         "focal_length_px": round(pose["f"] / shrink, 1), "focal_length_from": pose["f_from"]}
        affine_up = None
    else:
        s = scale["px_per_mm"] * shrink

        def to_px(Q):
            return view.unmap(Q * s) if view is not None else Q * s
        tilt = (pix or {}).get("tilt")
        if view is not None and view.f is None:
            affine_up, k_aff = view.up, math.tan(view.theta)
            N = Hc = None
        elif view is None and tilt is not None:
            # seen at an angle and not turned square on: the wall rises up the picture across the tilt axis, by
            # sin(tilt) of its height (the picture is not stretched)
            n_ = np.asarray(tilt[1], float)
            affine_up, k_aff = (n_ if n_[1] < 0 else -n_), math.sin(tilt[0])
            N = Hc = None
        else:
            f = view.f if view is not None else (exif_f or PHONE_F * long_px)
            N, Hc, affine_up = (view.nadir if view is not None else centre) / s, f / s, None
            out["camera"] = {"height_mm": round(Hc, 1), "from": "the focal length and the scale (camera height = f / "
                             "pixels per mm)" + ("" if view is not None or exif_f else "; focal length assumed")}
    if affine_up is not None:
        def radial(P):
            return np.tile(affine_up, (len(P), 1))

        def to_bottom(Q):
            return Q - t * k_aff * affine_up

        def to_top(Q):
            return Q + t * k_aff * affine_up
        per_mm = k_aff
    else:
        def radial(P):
            r = P - N
            return r / np.maximum(np.linalg.norm(r, axis=1, keepdims=True), 1e-12)

        def to_bottom(Q):
            return N + (Q - N) * (Hc - t) / Hc

        def to_top(Q):
            return N + (Q - N) * Hc / (Hc - t)
        per_mm = float(np.linalg.norm(P0 - N, axis=1).max()) / Hc
    out["shift_per_mm_thickness"] = round(per_mm, 3)
    if not t:
        if per_mm > 0.05:
            out["note"] = (f"the outline includes the side wall: a part t mm thick reads up to {per_mm:.2f} x t mm "
                           "large on the side away from the camera. Give thickness_mm to take it out.")
        return out
    t = float(t)
    votes = [_wall_votes(L, radial, to_top, to_bottom, to_px, pix, hole=i > 0) for i, L in enumerate([P0] + list(H0))]
    Pn = drop_side_wall(P0, radial, to_bottom, wall_in=votes[0][0])
    Hn = [drop_side_wall(Hh, radial, to_bottom, hole=True, wall_in=v[0]) for Hh, v in zip(H0, votes[1:])]
    seen = sum(v[1] for v in votes)
    out["wall_in_outline"] = {"in": int(seen[0]), "out": int(seen[1]), "undecided": int(seen[2]),
                              "note": "per point where the side wall faces the camera: in = the wall differs from the "
                                      "background and is part of the traced outline (taken out); out = it read as "
                                      "background, so the outline there is already the top edge"}
    a0, a1 = abs(_area(P0)), abs(_area(Pn))
    h0, h1 = sum(abs(_area(h)) for h in H0), sum(abs(_area(h)) for h in Hn)
    out.update({"thickness_mm": t, "shift_mm": round(per_mm * t, 2), "area_before_mm2": round(a0 - h0, 1)})
    if (not (0.3 * a0 < a1 <= a0 * 1.001) or a1 - h1 <= 0.3 * (a0 - h0)
            or not all(_inside(tuple(h.mean(axis=0)), Pn) for h in Hn)):
        out.update({"applied": False, "refused": "taking the side wall out would not make the face smaller and whole: "
                    "the outline is left as traced"})
        return out
    out.update({"applied": True, "area_after_mm2": round(a1 - h1, 1), "outline": Pn, "holes": Hn,
                "how": "the top rim taken back onto the face through the camera, the vertical edges dropped"})
    return out


# ── the profile ──────────────────────────────────────────────────────────────────────────────────────────────────

def _to_sketch(loops_prims: list) -> dict:
    """Lines, arcs and circles of every loop as form/handsketch.py data, horizontal and vertical where they are."""
    pts, ents, cons = [], [], []

    def pid(p):
        pts.append([round(float(p[0]), 4), round(float(p[1]), 4)])
        return len(pts) - 1
    for prims in loops_prims:
        if prims[0]["k"] == "circle":
            ents.append({"k": "circle", "p": [pid(prims[0]["c"])], "r": round(prims[0]["r"], 4)})
            continue
        n = len(prims)
        corner = [pid(q["b"]) for q in prims]                 # corner k: end of primitive k, start of k + 1
        first = len(ents)
        for k, q in enumerate(prims):
            if q.get("tangent_end") and n > 1:
                cons.append({"k": "tangent", "e": [first + k, first + (k + 1) % n]})
            a, b = corner[(k - 1) % n], corner[k]
            if q["k"] == "line":
                ents.append({"k": "line", "p": [a, b]})
                ang = math.degrees(math.atan2(q["b"][1] - q["a"][1], q["b"][0] - q["a"][0])) % 180.0
                if min(ang, 180 - ang) <= HV_DEG:
                    cons.append({"k": "horizontal", "e": [len(ents) - 1]})
                elif abs(ang - 90) <= HV_DEG:
                    cons.append({"k": "vertical", "e": [len(ents) - 1]})
            else:
                c = pid(q["c"])
                ents.append({"k": "arc", "p": [c, a, b] if q["ccw"] else [c, b, a]})
    return {"plane": {"datum": "XY", "offset": 0}, "points": pts, "fixed": [0] if pts else [], "entities": ents,
            "constraints": cons}


def _dims(loops_prims: list, s_rel: float, px_mm: float) -> list:
    """Every length, radius and diameter with its expanded uncertainty (k = 2)."""
    u_edge = math.sqrt(2) * U_EDGE_PX * px_mm

    def U(d):
        return 2.0 * math.hypot(u_edge, d * s_rel)
    out, n = [], {"L": 0, "R": 0, "D": 0}
    for li, prims in enumerate(loops_prims):
        role = "outline" if li == 0 else f"hole {li}"
        for q in prims:
            if q["k"] == "line":
                n["L"] += 1
                d = math.dist(q["a"], q["b"])
                out.append({"id": f"L{n['L']}", "kind": "length", "of": role, "value_mm": round(d, 3)})
                k = prims.index(q)
                ends = [prims[(k - 1) % len(prims)]] * q.get("tangent_start", False) + [prims[(k + 1) % len(prims)]] * q.get("tangent_end", False)
                if ends:                                        # an end at a tangent arc is as good as that arc's centre
                    extra = [U_EDGE_PX * px_mm / max(1.0 - math.cos(math.radians(a["seen_deg"]) / 2.0), 1e-3) for a in ends]
                    out[-1]["uncertainty_mm"] = round(2.0 * math.sqrt(u_edge ** 2 + (d * s_rel) ** 2 + sum(x * x for x in extra)), 3)
                    out[-1]["note"] = "ends where it touches an arc: the end is placed by the arc's centre"
            elif q["k"] == "arc":
                n["R"] += 1
                d = q["r"]
                out.append({"id": f"R{n['R']}", "kind": "radius", "of": role, "value_mm": round(d, 3),
                            "sweep_deg": round(q["sweep_deg"], 1)})
                # a short arc fixes its radius poorly: the sagitta's edge error grows as 1 / (1 - cos(sweep / 2))
                amp = 1.0 / max(1.0 - math.cos(math.radians(q["seen_deg"]) / 2.0), 1e-3)
                out[-1]["uncertainty_mm"] = round(2.0 * math.hypot(U_EDGE_PX * px_mm * amp, d * s_rel), 3)
            else:
                n["D"] += 1
                d = 2 * q["r"]
                out.append({"id": f"D{n['D']}", "kind": "diameter", "of": role, "value_mm": round(d, 3)})
            out[-1].setdefault("uncertainty_mm", round(U(d), 3))
            out[-1].update(evidence=EVIDENCE, how_known="assumed", fit_residual_mm=round(float(q.get("residual", 0.0)), 3))
    return out


def _dimension(sketch: dict, loops_prims: list, dims: list) -> dict:
    """Add the dimensions that drive the sketch: each radius and diameter, each hole's position from the origin
    corner, and each line's length, in that order, keeping a dimension only when the sketch still solves and it
    takes a degree of freedom away (a length the others already fix is left out, not doubled)."""
    from . import handsketch
    base = handsketch.solve(sketch)
    if not base.get("ok"):
        return sketch
    dof = base["dof"]
    by_ent, e = [], 0
    ids = iter([d for d in dims if d["kind"] in ("length", "radius", "diameter")])
    for li, prims in enumerate(loops_prims):
        for q in prims:
            d = next(ids)
            by_ent.append((e, q, d, li))
            e += 1
    cand = []
    for e, q, d, li in by_ent:
        if q["k"] == "arc":
            cand.append({"k": "radius", "e": [e], "value": d["value_mm"], "name": d["id"], "label": f"Radius {d['id']}"})
    for e, q, d, li in by_ent:
        if q["k"] == "circle":
            c = sketch["entities"][e]["p"][0]
            cand.append({"k": "diameter", "e": [e], "value": d["value_mm"], "name": d["id"], "label": f"Diameter {d['id']}"})
            x, y = sketch["points"][c]
            x0, y0 = sketch["points"][0]
            if c != 0:
                cand.append({"k": "hdist", "p": [0, c], "value": round(x - x0, 3), "name": f"{d['id']}_x", "label": f"{d['id']} across"})
                cand.append({"k": "vdist", "p": [0, c], "value": round(y - y0, 3), "name": f"{d['id']}_y", "label": f"{d['id']} up"})
    for e, q, d, li in sorted(by_ent, key=lambda r: -r[2]["value_mm"]):
        if q["k"] == "line":
            cand.append({"k": "length", "e": [e], "value": d["value_mm"], "name": d["id"], "label": f"Length {d['id']}"})
    for c in cand:
        if dof <= 0:
            break
        trial = {**sketch, "constraints": sketch["constraints"] + [c]}
        r = handsketch.solve(trial)
        if r.get("ok") and r.get("closed") and r["dof"] < dof:
            sketch, dof = trial, r["dof"]
            for d in dims:
                if d["id"] == c["name"]:
                    d["drives_sketch"] = True
    return sketch


def trace(path, reference: dict | None = None, part_at=None, tolerance_mm: float | None = None,
          min_hole_mm: float = 1.0, max_side: int | None = None, rectify=None, thickness_mm: float | None = None,
          _view_cache: dict | None = None) -> dict:
    """The part in a photo as a dimensioned profile in millimetres. reference: {"kind": "card"} (default),
    {"kind": "coin", "coin": "eur_1" | "diameter_mm": d}, {"kind": "scale", "points": [[x, y], [x, y]], "length_mm": L};
    with "at": [x, y] (pixels) when the reference must be pointed at. part_at: a pixel on the part (default: the
    largest object that is not the reference). tolerance_mm: how closely lines and arcs follow the outline (default:
    1.5 pixels, at least 0.1 mm)."""
    ref0 = check_reference(reference or {"kind": "card"})
    if str(ref0.get("kind")).lower() == "length":
        return _trace_to_length(path, ref0, part_at, tolerance_mm, min_hole_mm, max_side, rectify, thickness_mm)
    img, shrink = load(path, max_side or MAX_SIDE)
    d, t = foreground(img)
    loops = contours(d, t)
    if not loops:
        raise PhotoError("No object with a closed outline was found.", "Use a plain background that contrasts with the part.")
    big = max(loops, key=lambda P: abs(_area(P)))
    sign = 1.0 if _area(big) > 0 else -1.0                    # the largest loop is an object's outside
    outer = [P[::int(sign)] for P in loops if _area(P) * sign > 150]
    # each object again at half its own height above the background: one threshold for the whole photo sits at a
    # different fraction of a dark part's edge and a pale card's edge, which shifts each outline by a part of a pixel
    objects = [_retrace(d, P, t) for P in outer]
    outer = [o[0] for o in objects]
    ref = check_reference(reference or {"kind": "card"})
    # a photo taken at an angle: what should be round reads as an ellipse. Measured first (oblique); corrected by
    # an affine stretch along the foreshortened direction when see-through holes show it, when asked to trust the
    # round ends (rectify="round_ends"), from points on an edge that is round on the part (rectify={"circle":
    # [[x, y], ...]}), or from a given tilt (rectify={"tilt_deg": t, "axis_deg": a}); never with a card, whose
    # corners already remove the perspective in its plane
    rect = None
    ob = None
    view = None
    not_round = None
    not_round_one = False
    exif_f = exif_focal_px(path)
    exif_f = exif_f * shrink if exif_f else None
    centre = np.array([img.shape[1], img.shape[0]], float) / 2
    if str(ref.get("kind", "card")).lower() != "card" and rectify != "off":
        from .photopose import View, find_view
        sel = max(range(len(outer)), key=lambda i: abs(_area(outer[i])))
        if part_at is not None:
            pa0 = (float(part_at[0]) * shrink, float(part_at[1]) * shrink)
            inside = [i for i in range(len(outer)) if _inside(pa0, outer[i])]
            sel = inside[0] if inside else sel
        ob = oblique(objects[sel][0], objects[sel][1])
        c0p = objects[sel][0].mean(axis=0)

        def affine(ratio, ndir):
            return View(math.acos(min(1.0, float(ratio))), math.atan2(-float(ndir[0]), float(ndir[1])), None, centre, c0p)
        if isinstance(rectify, dict) and rectify.get("circle"):
            pts = np.asarray(rectify["circle"], float) * shrink
            e = fit_ellipse(pts) if len(pts) >= 5 else None
            if not e:
                raise PhotoError("rectify.circle: those points do not lie on an ellipse.",
                                 "Give at least five pixel points spread round one edge that is round on the part.")
            rect = {"how": "points on an edge that is round on the part", "ratio": e[1][1] / e[1][0], "ndir": e[2]}
            view = affine(rect["ratio"], rect["ndir"])
        elif isinstance(rectify, dict) and rectify.get("circles"):
            if len(rectify["circles"]) < 2:
                raise PhotoError("rectify.circles needs two or more round edges: one can be made round by any tilt.",
                                 'For one edge use rectify={"circle": [[x, y], ...]} (weak perspective).')
            # several edges that are round on the part (a head's far rim, a hole, a boss): the camera turned square on
            # where all of them come out round together, perspective included
            sets = []
            for c_ in rectify["circles"]:
                pts = np.asarray(c_, float) * shrink
                if len(pts) < 5 or not fit_ellipse(pts):
                    raise PhotoError("rectify.circles: each entry needs five or more pixel points on one round edge.",
                                     "Give [[x, y], ...] spread round each edge that is round on the part.")
                sets.append((pts, False))
            fv = find_view(sets, centre, float(max(img.shape[:2])), exif_f, c0p)
            view = fv["view"]
            rect = {"how": "points on edges that are round on the part", "ratio": math.cos(view.theta),
                    "ndir": np.array([-math.sin(view.phi), math.cos(view.phi)]), "camera": fv}
        elif isinstance(rectify, dict) and rectify.get("tilt_deg") is not None:
            t_ = math.radians(float(rectify["tilt_deg"]))
            a_ = math.radians(float(rectify.get("axis_deg", 0.0)))
            rect = {"how": "the tilt given", "ratio": math.cos(t_), "ndir": np.array([-math.sin(a_), math.cos(a_)])}
            view = affine(rect["ratio"], rect["ndir"])
        elif (ob.get("ratio") and ob["ratio"] < 0.95 and (ob["from"] == "holes" or rectify == "round_ends")
              and (ob.get("agree") is not False or thickness_mm)):
            # turned square on where the round things come out round, each rim (top, bottom) fitted on its own so the
            # side wall does not bias the tilt; the camera's focal length from EXIF, else the best of a phone's range
            rims = [x["_pts"] for x in (ob["holes"] if ob["from"] == "holes" else ob["ends"])]
            fv = _view_cache.get("fv") if _view_cache is not None else None
            if fv is None:
                fv = find_view(rims, centre, float(max(img.shape[:2])), exif_f, c0p)
                if _view_cache is not None:
                    _view_cache["fv"] = fv
            if fv and fv["score"] < ROUND_OK and len(rims) >= 2:
                # one round thing can always be made round by some turn of the camera: two or more pin it down
                view = fv["view"]
                rect = {"how": f"the {ob['from']} made round again", "ratio": math.cos(view.theta),
                        "ndir": np.array([-math.sin(view.phi), math.cos(view.phi)]), "camera": fv}
            elif ob["from"] == "holes" and ob.get("agree") is not False:
                rect = {"how": f"the {ob['from']} read as ellipses", "ratio": ob["ratio"], "ndir": np.array(ob["minor_dir"])}
                view = affine(rect["ratio"], rect["ndir"])
            elif fv:
                not_round_one = len(rims) < 2
                # no turn of the camera makes the ends round: their outline is not a round edge seen whole (the side
                # wall, the frame, a shape that is not round). Stretching by their ellipse would widen the part by
                # the wall as well, so nothing is corrected and the sizes across the tilt are given as bounds
                not_round = round(fv["score"], 3)
        if view is not None:
            outer = [view.map(P) for P in outer]
            objects = [(view.map(o[0]), [view.map(H) for H in o[1]]) for o in objects]
            if ref.get("points"):
                ref = {**ref, "points": (view.map(np.asarray(ref["points"], float) * shrink) / shrink).tolist()}
            cam = rect.pop("camera", None)
            rect = {"how": rect["how"], "axis_ratio": round(float(rect["ratio"]), 4),
                    "tilt_deg": round(math.degrees(math.acos(min(1.0, float(rect["ratio"])))), 2),
                    "stretched_along": [round(float(x), 4) for x in rect["ndir"]]}
            if cam and cam.get("f"):
                rect.update({"model": "perspective: the camera turned square on to the table (a rotation homography)",
                             "focal_length_px": round(cam["f"] / shrink, 1), "focal_length_from": cam["f_from"],
                             "roundness_residual": round(cam["score"], 4)})
            else:
                rect.update({"model": "weak perspective: an affine stretch across the tilt; the far end of a long part "
                                      "still reads a little small, so measure what matters"})
    for o in ob.get("holes", []) + ob.get("ends", []) if ob else []:
        o.pop("_pts", None)
    img_wh = (img.shape[1] / shrink, img.shape[0] / shrink)
    ri, to_mm, scale = _reference(outer, ref, shrink, img_wh)
    Hcard = scale.pop("_H", None)
    cands = [(abs(_area(P)), i) for i, P in enumerate(outer) if i != ri]
    if part_at is not None:
        pa = (float(part_at[0]) * shrink, float(part_at[1]) * shrink)
        cands = [(a, i) for a, i in cands if _inside(pa, outer[i])]
    if not cands:
        raise PhotoError("No part was found beside the reference.",
                         "The part must stand out from the background and not touch the reference; or give part_at=[x, y].")
    _a, pi_ = max(cands)
    part_px, holes = objects[pi_]
    px_mm = 1.0 / (scale["px_per_mm"] * shrink)
    tol = float(tolerance_mm) if tolerance_mm else max(1.5 * px_mm, 0.1)
    if tol < 0.75 * px_mm:
        raise PhotoError(f"A tolerance of {tol:g} mm is under one pixel ({px_mm:.3f} mm): the outline is not known that well.",
                         f"Use at least {px_mm:.2f} mm, or a closer or sharper photo.")

    c0 = part_px.mean(axis=0)
    tri = to_mm(np.array([c0, c0 + [1.0, 0.0], c0 + [0.0, -1.0]]))     # right and up on the screen
    e1, e2 = tri[1] - tri[0], tri[2] - tri[0]
    flip = (e1[0] * e2[1] - e1[1] * e2[0]) < 0                          # the map mirrors the picture: turn y over

    def unflip(Q):                                            # as seen (not mirrored)
        return Q * np.array([1.0, -1.0]) if flip else Q
    P0 = to_mm(part_px)
    H0 = [to_mm(Hh) for Hh in holes if _inside(tuple(Hh.mean(axis=0)), part_px)]
    # the side wall: a thick part seen at an angle shows it in the outline; with the camera known (the card's pose,
    # or the view turned square on) and the thickness given, the top rim goes back onto the face (photopose)
    wall = _side_wall(P0, H0, thickness_mm, Hcard, view, scale, shrink, img_wh, exif_f,
                      {"img": img, "d": d, "thr": t, "part_px": part_px,
                       "tilt": (math.acos(ob["ratio"]), ob["minor_dir"]) if (view is None and ob and ob.get("ratio")
                                                                                and ob["ratio"] < 0.95) else None})
    if wall.get("applied"):
        P0, H0 = wall.pop("outline"), wall.pop("holes")
    else:
        wall.pop("outline", None), wall.pop("holes", None)
    P = unflip(P0)
    if _area(P) < 0:
        P = P[::-1]
    inner = []
    for Hh in H0:
        Q = unflip(Hh)
        if abs(_area(Q)) >= math.pi * (min_hole_mm / 2) ** 2:
            inner.append(Q if _area(Q) > 0 else Q[::-1])
    # the part's own axes: its longest straight side along x, the part's corner at the origin
    first = fit_loop(P, tol)
    lines = [q for q in first if q["k"] == "line"]
    rot = 0.0
    if lines:
        q = max(lines, key=lambda q: math.dist(q["a"], q["b"]))
        rot = -math.atan2(q["b"][1] - q["a"][1], q["b"][0] - q["a"][0])
        rot = (rot + math.pi / 2) % math.pi - math.pi / 2
    R = np.array([[math.cos(rot), -math.sin(rot)], [math.sin(rot), math.cos(rot)]])
    P = P @ R.T
    org = P.min(axis=0)
    P = P - org
    inner = [Q @ R.T - org for Q in inner]
    inner.sort(key=lambda Q: (-abs(_area(Q))))
    prims = [fit_loop(P, tol)] + [fit_loop(Q, tol) for Q in inner]
    size = np.ptp(P, axis=0)
    dims = _dims(prims, scale["relative_uncertainty"], px_mm)
    u_edge = math.sqrt(2) * U_EDGE_PX * px_mm
    for name, v in (("width", float(size[0])), ("height", float(size[1]))):
        dims.append({"id": name, "kind": "overall " + name, "of": "outline", "value_mm": round(v, 3),
                     "uncertainty_mm": round(2.0 * math.hypot(u_edge, v * scale["relative_uncertainty"]), 3),
                     "evidence": EVIDENCE, "how_known": "assumed"})
    sketch = _dimension(_to_sketch(prims), prims, dims)
    counts = {k: sum(1 for lp in prims for q in lp if q["k"] == k) for k in ("line", "arc", "circle")}
    worst = max((q.get("residual", 0.0) for lp in prims for q in lp), default=0.0)
    out = {
        "version": VERSION, "photo": Path(str(path)).name, "image_px": [int(img.shape[1] / shrink), int(img.shape[0] / shrink)],
        "evidence": EVIDENCE, "scale": scale, "mm_per_px": round(1.0 / scale["px_per_mm"], 5),
        "tolerance_mm": round(tol, 4), "rotation_deg": round(math.degrees(rot), 3),
        "size_mm": [round(float(size[0]), 3), round(float(size[1]), 3)],
        "profile": {"loops": len(prims), "holes": len(prims) - 1, **counts, "largest_fit_residual_mm": round(float(worst), 4)},
        "dimensions": dims, "sketch": sketch, "primitives": _plain(prims),
        "outline_mm": [[round(float(x), 3), round(float(y), 3)] for x, y in P[:: max(1, len(P) // 400)]],
        "widths_mm": _stations(P),
        "uncertainty": {
            "coverage": "k = 2 (about 95 %)", "edge_px": U_EDGE_PX, "edge_mm": round(U_EDGE_PX * px_mm, 4),
            "edge_assumed": True, "scale_relative": round(scale["relative_uncertainty"], 6),
            "formula": "U(D) = 2 sqrt((sqrt(2) u_edge / s)² + (D u_s / s)²); a radius from a short arc is worse by "
                       "1 / (1 - cos(sweep / 2))",
            "not_included": ["parallax: a part thicker than the reference, or not lying in its plane, reads large",
                             "lens distortion"] + ([] if scale.get("perspective_corrected") else
                                                   ["camera tilt (only a card reference corrects it)"])},
        "caveats": ["Every dimension is estimated from the photo: use it as a start and measure what matters "
                    "(ask_measurement) before a fit depends on it."],
    }
    if rect:
        out["rectified"] = rect
    if wall:
        out["side_wall"] = wall
        if wall.get("note") or wall.get("refused"):
            out["caveats"].append("Side wall: " + (wall.get("refused") or wall["note"]))
    if ob is not None:
        out["square_on"] = {k: v for k, v in ob.items() if k in ("ratio", "tilt_deg", "minor_dir", "from", "agree")}
        if not rect and rectify == "round_ends":
            out["square_on"]["not_applied"] = (
                "rectify=\"round_ends\" was not applied: " + ("the ends do not agree on the tilt (" + ", ".join(
                    f"{x['ratio']:.2f}:1" for x in ob.get("ends", [])) + "): an end's outline includes the side wall of "
                    "a thick part, so it is not the round edge itself" if ob.get("agree") is False
                    else "no round end was found") + ". Give rectify={\"circle\": [[x, y], ...]} on an edge that is "
                "round on the part, or a photo taken square on.")
        if not rect and ob.get("ratio") and ob["ratio"] < 0.95:
            out["square_on"]["warning"] = (
                f"The photo looks taken at an angle: its {ob['from']} read as ellipses {ob['ratio']:.2f}:1 (about "
                f"{math.degrees(math.acos(ob['ratio'])):.0f} degrees of tilt), so widths across that direction read "
                f"short (by up to {1 / ob['ratio']:.2f} x) and a side wall may show in the outline. Not corrected"
                + ((": only one round thing was found, and any one ellipse can be made round by some turn of the "
                    "camera, so the tilt is not pinned down" if not_round_one else
                    f": no turn of the camera makes the round ends round (best {not_round:.2f}), so their ellipse is "
                    "not a round edge seen whole and stretching by it would widen the part by its side wall too")
                   if not_round is not None else "") + ".")
            out["square_on"]["bounds"] = {
                "across_the_tilt": f"a width W read across the tilt is between W (as traced) and {1 / ob['ratio']:.2f} W "
                                   "(if that tilt is right), less the side wall when it shows",
                "along_the_tilt_axis": "widths along the tilt axis read true, up to the perspective of a near and a far end"}
            out["square_on"]["hint"] = ('If those ends are round on the part, call again with rectify="round_ends" and '
                                        'thickness_mm; or give rectify={"circles": [[[x, y], ...], ...]} (points on '
                                        "two or more edges that are round on the part, such as a head's far rim and a "
                                        "hole), or ask for a photo taken square on from above.")
            out["caveats"].append(out["square_on"]["warning"])
        elif not ob.get("ratio"):
            out["square_on"]["note"] = ("No round feature to test whether the photo is square on: if it was taken at an "
                                        "angle, the sizes across the tilt read short (give rectify=...).")
    out["headline"] = (("NOT SQUARE ON (see square_on): " if (out.get("square_on") or {}).get("warning") else "")
                       + (f"Corrected for a {rect['tilt_deg']:.0f} degree tilt ({rect['how']}). " if rect else "")
                       + (f"Side wall taken out for a {wall['thickness_mm']:g} mm thick part (the top rim moved "
                          f"{wall['shift_mm']:.1f} mm at most). " if wall.get("applied") else "")
                       + ("THE OUTLINE INCLUDES THE SIDE WALL (see side_wall; give thickness_mm). "
                          if wall.get("note") and (rect or (out.get("square_on") or {}).get("warning")
                                                   or scale.get("perspective_corrected")) else "")
                       + f"Profile {out['size_mm'][0]:.1f} x {out['size_mm'][1]:.1f} mm from the photo: {counts['line']} "
                       f"line(s), {counts['arc']} arc(s), {counts['circle']} circle(s), {len(prims) - 1} hole(s); "
                       f"{out['mm_per_px']:.3f} mm per pixel; overall size ±{dims[-2]['uncertainty_mm']:.2f} mm (k = 2), "
                       f"estimated from the photo.")
    return out


def _trace_to_length(path, ref, part_at, tolerance_mm, min_hole_mm, max_side, rectify, thickness_mm) -> dict:
    """reference={"kind": "length", "length_mm": L}: no object of known size in the photo, but the part's overall
    length is known (or assumed): the scale is the one at which the traced face (side wall taken out when the
    thickness is given) is L long. Found by a few rounds, since taking the side wall out depends on the scale."""
    try:
        L = float(ref["length_mm"])
    except (KeyError, TypeError, ValueError):
        raise PhotoError('A length reference is {"kind": "length", "length_mm": L}: the part\'s overall length.',
                         "Give the length you know or assume; say which.") from None
    if L <= 0:
        raise PhotoError("length_mm must be more than 0.")
    tol = float(ref.get("tolerance_mm", 0.0) or 0.0)
    cache: dict = {}
    s, r = 1.0, None
    for _ in range(6):
        r = trace(path, {"kind": "px_per_mm", "px_per_mm": s, "relative_uncertainty": tol / L}, part_at, tolerance_mm,
                  min_hole_mm, max_side, rectify, thickness_mm, cache)
        got = max(r["size_mm"])
        s *= got / L
        if abs(got / L - 1.0) < 2e-4:
            break
    r["scale"] = {**r["scale"], "kind": "length", "length_mm": L, "px_per_mm": s,
                  "note": "no reference object: the scale is set by the part's overall length as given (every size "
                          "follows it, and is only as good as that length)"}
    r["mm_per_px"] = round(1.0 / s, 5)
    return r


def _stations(P: np.ndarray, n: int = 11) -> dict:
    """The outline's width across its long axis (principal axis) at n stations from one end to the other: the shape
    of a handle or a lever (where it is wide, where it narrows) in numbers."""
    c = P.mean(axis=0)
    _u, _s, vt = np.linalg.svd(P - c, full_matrices=False)
    a, b = (P - c) @ vt[0], (P - c) @ vt[1]
    lo, L = float(a.min()), float(np.ptp(a))
    out = []
    for f in np.linspace(0.04, 0.96, n):
        x = lo + f * L
        ys = []                                   # where the outline crosses the station: the span between the extremes
        for i in range(len(P)):
            a0, a1 = a[i], a[(i + 1) % len(P)]
            if (a0 - x) * (a1 - x) <= 0 and a0 != a1:
                ys.append(b[i] + (x - a0) / (a1 - a0) * (b[(i + 1) % len(P)] - b[i]))
        out.append(round(float(max(ys) - min(ys)), 2) if len(ys) >= 2 else None)
    return {"along_mm": [round(float(f * L), 1) for f in np.linspace(0.04, 0.96, n)], "width_mm": out,
            "note": "across the outline's long axis, from the end that comes first in it; outer extremes (a hole "
                    "inside does not narrow it)"}


def _plain(x):
    """Fitted primitives as plain JSON values (numpy arrays and scalars to lists and floats)."""
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    if isinstance(x, np.ndarray):
        return [_plain(v) for v in x.tolist()]
    if isinstance(x, (np.floating, np.integer)):
        return x.item()
    return x


def solved(result: dict) -> dict:
    """The traced sketch through form.sketch2d's solver (form/handsketch.py): whether it solves and closes."""
    from . import handsketch
    return handsketch.solve(result["sketch"])


def create(st, result: dict, name: str = "", depth: float = 5.0, purpose: str | None = None) -> dict:
    """A new design: the traced profile extruded by `depth` (the depth is not in a photo: it is assumed)."""
    from . import modelling
    sol = solved(result)
    if not sol.get("ok") or not sol.get("closed"):
        raise PhotoError("The traced profile does not close into a sketch: " + str(sol.get("error") or sol.get("open") or ""),
                         "Try a larger tolerance_mm, or a sharper photo.")
    p = modelling.start_from_sketch(st, name or "Part from a photo", result["sketch"], "extrude", purpose or "model",
                                    depth=float(depth))
    return p


# ── MCP and the command line ─────────────────────────────────────────────────────────────────────────────────────

def call(st, photo: str, reference: dict | None = None, part_at=None, tolerance_mm: float | None = None,
         build: bool = False, name: str = "", depth: float = 5.0, purpose: str | None = None, full: bool = False,
         rectify=None, thickness_mm: float | None = None) -> dict:
    """trace(), as the tool and the CLI return it: without the long outline unless full; build=True writes a design
    (the profile extruded) whose parameters are assumed, with the photo named as where they came from."""
    from .studio import StudioError
    try:
        r = trace(photo, reference, part_at, tolerance_mm, rectify=rectify, thickness_mm=thickness_mm)
        sol = solved(r)
        r["sketch_solves"] = {"ok": bool(sol.get("ok")), "closed": bool(sol.get("closed")), "loops": sol.get("loops"),
                              "degrees_of_freedom": sol.get("dof"), **({"error": sol["error"]} if sol.get("error") else {})}
        if build:
            p = create(st, r, name, thickness_mm or depth, purpose)
            r["project"], r["head"] = p["id"], p["head"]
            from . import outputs                       # its STEP, STL and 3MF without being asked
            ens = outputs.ensure(st, p["id"])
            if ens:
                r["files"] = ens["note"]
            r["depth_mm"] = {"value": float(thickness_mm or depth), "how_known": "assumed",
                             "note": "a photo from above does not show the thickness"}
            r["parameters"] = "every parameter of the design is assumed (estimated from the photo); measure what a fit depends on"
    except PhotoError as e:
        raise StudioError(str(e), e.hint, status=422) from None
    if not full:
        r.pop("outline_mm", None)
    return r


def register_tools(mcp, studio, run_async, RO, RW, origin) -> None:
    @mcp.tool(annotations=RW)
    async def photo_profile(photo: str, reference: dict | None = None, part_at: list[float] | None = None,
                            tolerance_mm: float | None = None, build: bool = False, name: str = "", depth: float = 5.0,
                            purpose: str = "", full: bool = False, rectify: str | dict | None = None,
                            thickness_mm: float | None = None) -> dict:
        """A flat part's outline from a photo with a reference object, as a dimensioned sketch in millimetres. photo:
        the path of a picture the person gave (best taken square on, the part beside the reference on a plain
        background). reference: {"kind": "card"} (default: a bank card, ISO/IEC 7810 ID-1, 85.60 x 53.98 mm; its
        four corners give a homography, also seen at an angle, and the camera: so perspective in the table's plane is
        removed), {"kind": "coin", "coin": "eur_1"} (eur_0.01 to eur_2, usd_0.01 to usd_0.25) or {"kind": "coin",
        "diameter_mm": d}, {"kind": "scale", "points": [[x, y], [x, y]], "length_mm": L} (two pixel points a known
        distance apart, such as two ruler marks), or {"kind": "length", "length_mm": L} (no object of known size:
        the part's overall length, given or assumed, sets the scale; say which); add "at": [x, y] (pixels) to point
        at the reference, and part_at=[x, y] to point at the part (default: the largest other object). The outline
        is found at sub-pixel positions, simplified, and fitted with lines, arcs and circles within tolerance_mm
        (default 1.5 pixels). Returns scale, dimensions (each with ± at k = 2, each "estimated from the photo"),
        widths_mm (the width at stations along the part's long axis: its shape in numbers), sketch (form.sketch2d
        data) and what the uncertainty leaves out. build=True writes a design: the profile extruded by
        thickness_mm (else depth; assumed: a photo does not show it); its parameters are assumed, never measured.
        thickness_mm: the part's thickness, given or assumed (say which). A thick part seen at an angle shows its side
        wall in the outline, which makes it read wide (twice too large on a handle at 50 degrees); with the
        thickness the wall is taken out through the camera (side_wall: the top rim moved back onto the face, the
        vertical edges dropped, and per edge whether the wall was inside the outline or read as background).
        Without it side_wall.note says how much the outline may be too large. A photo taken at an angle: square_on
        says whether what should be round reads as an ellipse (see-through holes, the outline's round ends). With a
        card the camera comes from the card. Otherwise see-through holes correct it on their own (rectified: the
        camera turned square on where the round things come out round, top and bottom rims fitted apart); for round
        ends say so with rectify="round_ends" (with thickness_mm), or give rectify={"circles": [[[x, y], ...],
        ...]} (five or more pixel points on each of two or more edges that are round on the part), {"circle": [[x,
        y], ...]} or {"tilt_deg": t, "axis_deg": a}; "off" turns it off. When no turn makes them round the photo is
        not corrected (never stretched into a larger part) and square_on.bounds gives the widths across the tilt as
        a range: state it, or ask for a square-on photo or a measured width. Never build from an uncorrected oblique
        photo without saying so: square_on.warning is in the caveats."""
        st = studio()
        return await run_async(call, st, photo, reference, part_at, tolerance_mm, build, name, depth, purpose or None, full,
                               rectify, thickness_mm)


def main(argv: list) -> int:
    """`form photo-profile PHOTO [...]`: prints JSON. Exit 0 with a result, 2 on an error."""
    import json
    import sys
    doc = """form photo-profile PHOTO [--card | --coin eur_1 | --coin-d 23.25 | --scale X0,Y0:X1,Y1=MM | --length MM]
                        [--ref-at X,Y] [--part-at X,Y] [--tol MM] [--thickness MM] [--rectify round_ends|JSON]
                        [--build] [--name N] [--depth MM] [--full] [--svg FILE]      JSON
The part's outline as lines and arcs in mm, every dimension with its uncertainty, estimated from the photo."""
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(doc, file=sys.stderr)
        return 0 if argv else 2
    kw: dict = {"photo": argv[0]}
    ref: dict = {"kind": "card"}
    svg = None
    i = 1
    try:
        while i < len(argv):
            a = argv[i]
            if a in ("--build", "--full", "--card"):
                if a != "--card":
                    kw[a[2:]] = True
                i += 1
                continue
            if i + 1 >= len(argv):
                raise ValueError(f"{a} needs a value.")
            v = argv[i + 1]
            if a == "--coin":
                ref = {"kind": "coin", "coin": v}
            elif a == "--coin-d":
                ref = {"kind": "coin", "diameter_mm": float(v)}
            elif a == "--scale":
                pts, _, mm = v.partition("=")
                p0, _, p1 = pts.partition(":")
                ref = {"kind": "scale", "points": [[float(x) for x in p0.split(",")], [float(x) for x in p1.split(",")]],
                       "length_mm": float(mm)}
            elif a == "--ref-at":
                ref["at"] = [float(x) for x in v.split(",")]
            elif a == "--part-at":
                kw["part_at"] = [float(x) for x in v.split(",")]
            elif a == "--tol":
                kw["tolerance_mm"] = float(v)
            elif a == "--depth":
                kw["depth"] = float(v)
            elif a == "--thickness":
                kw["thickness_mm"] = float(v)
            elif a == "--length":
                ref = {"kind": "length", "length_mm": float(v)}
            elif a == "--rectify":
                kw["rectify"] = json.loads(v) if v.startswith("{") else v
            elif a == "--name":
                kw["name"] = v
            elif a == "--svg":
                svg = v
            else:
                raise ValueError(f"Unknown option {a}.")
            i += 2
    except ValueError as e:
        print(json.dumps({"error": str(e)}))
        return 2
    st = None
    try:
        if kw.get("build"):
            from . import config
            from .studio import Studio
            st = Studio(config.load())
        r = call(st, reference=ref, **kw)
        if svg:
            from . import handsketch
            sk, vals = handsketch.build(r["sketch"])
            Path(svg).write_text(sk.svg(vals), encoding="utf-8")
            r["svg"] = svg
        print(json.dumps(r, indent=1, ensure_ascii=False, default=float))
        return 0
    except Exception as e:                                    # noqa: BLE001 - StudioError: said as JSON
        if type(e).__name__ != "StudioError":
            raise
        print(json.dumps({"error": str(e), "hint": getattr(e, "hint", "")}, indent=1, ensure_ascii=False))
        return 2
    finally:
        if st is not None:
            try:
                st.kernel.stop()
            except Exception:                                 # noqa: BLE001
                pass


__all__ = ["PhotoError", "CARD_MM", "COINS", "EVIDENCE", "load", "foreground", "contours", "fit_line", "fit_circle",
           "simplify", "fit_loop", "min_rect", "card_corners", "homography", "apply_h", "trace", "solved", "create", "call", "register_tools", "main"]
