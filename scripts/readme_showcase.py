#!/usr/bin/env python3
"""The README's showcase: each engineered design drawn in the CAD look, pulling apart along its own explode offsets,
and its section of the README (features, proof sheet, checks), all read from the engine's export files.

Input is what scripts/media/showcase/engineered.py exports into showcase/<name>/ (see showcase/README.md):

    features.glb    one mesh per feature and part, placed as assembled; each triangle is coloured by its feature's
                    colour in the design's own appearance() (design.py), used in the light theme
    explode.json    each part's resolved explode offset: the drawing moves every part by k x offset, k from 0 to 1
    features.json   the feature tree, every parameter with its value and provenance, derived values, bought parts
    proof.json      the proof sheet rows; checks.json, every check row of the head revision
    brief.json      the design's name

Nothing is typed by hand: a design appears only when all of these files exist, so designs still being built (the
headphones, the keyboard, the desk lamp) join the README the first time this runs after their export.

The drawing: flat facets under the viewport's light (readme_art.shade), the sharp edges of the mesh (dihedral angle
over 28 degrees) and the silhouettes, hidden lines removed with a depth buffer. Dark theme: the app's own look, every
part in clay on the workspace's room (#22282f to #17181a), edges in the clay's edge colour. Light theme: each part in
its design's colour, edges in Viewport.qml's edgeColor (lighter on a dark part, darker on a light one). GitHub shows an
SVG without scripts, so each part is drawn once (its own hidden lines, the parts painted far to near) and the explode is
a CSS transform on each part's drawing, along its offset as projected: continuous motion that only moves what was
painted, no filters, no redrawn frames. The cards are all one size and sit three to a row; with reduced motion the
exploded state rests.

    .venv/bin/python scripts/readme_showcase.py                       # docs/readme/showcase-*.svg and README.md
    .venv/bin/python scripts/readme_showcase.py --showcase DIR        # read the exports from another checkout
    .venv/bin/python scripts/readme_showcase.py --no-art              # the README section only
    .venv/bin/python scripts/readme_showcase.py --names a,b           # list only these (exports not yet committed stay out)
"""
from __future__ import annotations

import argparse
import ast
import colorsys
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readme_art as ra  # noqa: E402

ROOT = ra.ROOT
OUT = ra.OUT
README = ROOT / "README.md"
START, END = "<!-- showcase:start (scripts/readme_showcase.py writes this section) -->", "<!-- showcase:end -->"

# order on the page, and the view each one is drawn from (orbit azimuth and elevation, as in the viewport)
DESIGNS = [("planetary-gearbox", -24.0, 20.0), ("headphones", -30.0, 18.0), ("keyboard-65", -20.0, 34.0),
           ("desk-lamp", -34.0, 16.0), ("pan-tilt-head", -36.0, 16.0), ("precision-vise", -32.0, 24.0)]
NEEDS = ("features.glb", "explode.json", "features.json", "proof.json", "checks.json", "brief.json", "design.py")
W, H = 560, 440                          # every card the same size: they sit side by side, three to a row
PAD, TOP, FOOT = 26, 26, 50
LABEL = 19                                # the state and part count under the drawing (about 10 px at 290 px wide)
ZOOM = 1.45                               # how much larger the assembled design is drawn than the apart one, at most
ROOM_DARK = ("#22282f", "#17181a")        # the workspace's room as the app draws it in the dark (top, foot)
CLAY_EDGE = "#2b2925"                     # Viewport.qml edgeColor() on a part with no colour of its own
# How coarsely a drawing is written, coarser than the feature cards: 0.5 px coordinates, outlines simplified within
# `simplify` px, tone bands `band` apart, no edge runs under `min_edge` px (gear teeth seen edge-on), no filled shape
# under `min_fill` px (each fill is stroked `fill_w` wide in its own colour, which closes the gap a dropped one
# leaves), edge polylines simplified within `join` px. A design
# starts at the level its triangle count suggests and steps to the next while a file is over LIMIT.
LEVELS = [{"grid": 2, "simplify": 0.5, "band": 0.05, "min_edge": 2.5, "min_fill": 1.4, "fill_w": 1.4, "join": 0.8},
          {"grid": 2, "simplify": 0.6, "band": 0.07, "min_edge": 3.5, "min_fill": 1.4, "fill_w": 1.4, "join": 1.0},
          {"grid": 2, "simplify": 0.7, "band": 0.09, "min_edge": 5.0, "min_fill": 1.4, "fill_w": 1.4, "join": 1.2},
          {"grid": 1, "simplify": 0.8, "band": 0.12, "min_edge": 7.0, "min_fill": 1.4, "fill_w": 1.4, "join": 1.6},
          {"grid": 1, "simplify": 0.9, "band": 0.12, "min_edge": 10.0, "min_fill": 1.4, "fill_w": 1.4, "join": 2.2}]
LIMIT = 300 * 1024                        # bytes per file: less to parse, less to paint on every frame of the motion
LOOP = 12.0
OPEN0, OPEN1, CLOSE0, CLOSE1 = 1.0, 2.6, 7.6, 9.0      # seconds: pull apart, hold, put back together
STAGGER = 2.0                             # each card starts this much after the one before it: at most two move at once


def ready(d: Path) -> bool:
    return all((d / f).exists() for f in NEEDS)


# ───────────────────────────────────────────────────────────────── the design's own files
def appearance(design_py: Path) -> dict:
    """feature id -> colour, from the literal list design.py's appearance() returns."""
    tree = ast.parse(design_py.read_text(encoding="utf-8"))
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef) and n.name == "appearance":
            ret = next(r for r in ast.walk(n) if isinstance(r, ast.Return))
            out = {}
            for row in ast.literal_eval(ret.value):
                for f in row.get("features", []):
                    out[f] = row["color"]
            return out
    return {}


def load(d: Path) -> dict:
    import trimesh
    scene = trimesh.load(d / "features.glb")
    ex = {p["part"]: np.array(p["explode_resolved_mm"], float) for p in json.loads((d / "explode.json").read_text(encoding="utf-8"))["parts"]}
    look = appearance(d / "design.py")
    tris, feats, parts = [], [], []
    for node in scene.graph.nodes_geometry:
        T, g = scene.graph[node]
        m = scene.geometry[g].copy()
        m.apply_transform(T)
        f, _, p = g.partition(":")
        t = np.asarray(m.vertices)[np.asarray(m.faces)] * 1000.0          # glTF metres -> mm
        tris.append(t)
        feats += [f] * len(t)
        parts += [p] * len(t)
    tris = np.concatenate(tris)
    feats, parts = np.array(feats), np.array(parts)
    colour = np.array([look.get(f, ra.T["clay"]) for f in feats])
    # each part's colour for its edges: the colour most of its triangles carry
    part_colour = {}
    for p in np.unique(parts):
        cs, n = np.unique(colour[parts == p], return_counts=True)
        part_colour[p] = cs[n.argmax()]
    return {"tris": tris, "feats": feats, "parts": parts, "colour": colour, "part_colour": part_colour,
            "offset": np.stack([ex.get(p, np.zeros(3)) for p in parts]),
            "features": json.loads((d / "features.json").read_text(encoding="utf-8")),
            "proof": json.loads((d / "proof.json").read_text(encoding="utf-8")),
            "checks": json.loads((d / "checks.json").read_text(encoding="utf-8")),
            "brief": json.loads((d / "brief.json").read_text(encoding="utf-8")),
            "explode": json.loads((d / "explode.json").read_text(encoding="utf-8"))}


def edge_colour(c: str) -> str:
    """Viewport.qml edgeColor(): Qt.lighter(c, 2.1) on a dark part, Qt.darker(c, 2.6) on a light one."""
    r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if 0.299 * r + 0.587 * g + 0.114 * b < 0.32:
        v *= 2.1
        if v > 1:                                   # Qt moves the excess into lower saturation
            s = max(0.0, s - (v - 1))
            v = 1.0
    else:
        v /= 2.6
    return "#%02x%02x%02x" % tuple(round(x * 255) for x in colorsys.hsv_to_rgb(h, s, v))


def part_edges(D: dict) -> dict:
    """Per part: sharp edges (3D segments) and the face adjacency to find silhouettes per view."""
    import trimesh
    out = {}
    for p in np.unique(D["parts"]):
        t = D["tris"][D["parts"] == p]
        m = trimesh.Trimesh(vertices=t.reshape(-1, 3), faces=np.arange(len(t) * 3).reshape(-1, 3), process=True)
        adj, ang = m.face_adjacency, m.face_adjacency_angles
        ev = m.face_adjacency_edges
        sharp = ang > math.radians(28)
        out[p] = {"v": np.asarray(m.vertices), "f": np.asarray(m.faces), "n": np.asarray(m.face_normals),
                  "adj": adj, "ev": ev, "sharp": sharp,
                  "open": np.asarray(m.edges_sorted)[trimesh.grouping.group_rows(m.edges_sorted, require_count=1)]}
    return out


def frame_edges(E: dict, cam: ra.Camera, shift: dict) -> dict:
    """Per part, the segments to stroke at this frame: sharp edges, open edges and the silhouette from the camera."""
    out = {}
    for p, e in E.items():
        v = e["v"] + shift[p]
        cen = v[e["f"]].mean(1)
        facing = np.einsum("ij,ij->i", cam.scene(e["n"]), cam.scene(cen) - cam.eye) < 0
        sil = facing[e["adj"][:, 0]] != facing[e["adj"][:, 1]]
        keep = e["sharp"] | sil
        segs = [v[e["ev"][keep]]]
        if len(e["open"]):
            segs.append(v[e["open"]])
        out[p] = np.concatenate(segs)
    return out


# ───────────────────────────────────────────────────────────────── the drawing
def similarity(a: np.ndarray, b: np.ndarray) -> tuple:
    """The uniform scale and offset that best carry screen points a onto b (b ~ s * a + t)."""
    ca, cb = a.mean(0), b.mean(0)
    ra_, rb = np.sqrt(((a - ca) ** 2).sum(1).mean()), np.sqrt(((b - cb) ** 2).sum(1).mean())
    s = rb / ra_ if ra_ > 1e-6 else 1.0
    return s, cb - s * ca


def tf(s: float, t) -> str:
    """A CSS transform for s * x + t (SVG's transform origin is the drawing's top left)."""
    if abs(s - 1) < 5e-4:
        return "translate(%.1fpx,%.1fpx)" % (t[0], t[1])
    return "translate(%.1fpx,%.1fpx) scale(%.4f)" % (t[0], t[1], s)


def motion(svg: ra.Svg, apart: str, together: str = "none", delay: float = 0.0) -> str:
    """A class that holds `together`, eases to `apart`, holds, and eases back, on the drawing's loop; without motion
    (reduced motion) it rests at `apart`. Only transform moves: the browser moves what it painted."""
    name = svg.id("m")
    pc = lambda t: 100.0 * t / LOOP                                  # noqa: E731
    io = "animation-timing-function:cubic-bezier(.65,0,.35,1)"
    svg.css.append("@keyframes %s{0%%,%.2f%%{transform:%s;%s}%.2f%%,%.2f%%{transform:%s;%s}%.2f%%,100%%{transform:%s}}"
                   % (name, pc(OPEN0), together, io, pc(OPEN1), pc(CLOSE0), apart, io, pc(CLOSE1), together))
    svg.css.append(".%s{transform:%s;animation:%s %gs %gs infinite both}" % (name, apart, name, LOOP, delay))
    return name


def paint_order(cam: ra.Camera, D: dict, parts: list, sc: float = 0.5) -> list:
    """The parts far to near, from what really covers what: where two parts overlap on screen, the one nearer over
    most of the overlap is painted after the other. Assembled decides first (a housing must hide the gears inside
    it), then apart adds what does not contradict it; what is left is ordered by depth apart. A part that cannot be
    seen at all assembled (a planet inside its ring) is ordered by how the parts stand apart only, and returned in
    `hidden`: it is not shown while the design is together (see drawing())."""
    tris, off = D["tris"], D["offset"]
    rel, depth, hidden = {}, {}, set()
    for k in (0.0, 1.0):
        zbs = {}
        for p in parts:
            m = D["parts"] == p
            xy, z = cam.project((tris[m] + k * off[m][0]).reshape(-1, 3))
            zb, _ = ra._raster(xy.reshape(-1, 3, 2), z.reshape(-1, 3), W, H, sc)
            zbs[p] = zb.astype(np.float32)
            if k:
                depth[p] = float(z.mean())
        box = {p: (np.isfinite(zb).any(0).nonzero()[0], np.isfinite(zb).any(1).nonzero()[0]) for p, zb in zbs.items()}
        stack = np.stack([zbs[p] for p in parts])
        win = np.where(np.isfinite(stack).any(0), stack.argmin(0), -1)      # the part really seen at each pixel
        seen = np.bincount(win[win >= 0].ravel(), minlength=len(parts))     # how much of each part is seen at all
        if not k:
            hidden = {p for i, p in enumerate(parts) if seen[i] < 2}
        for i, a in enumerate(parts):
            xa, ya = box[a]
            if not len(xa):
                continue
            for b in parts[i + 1:]:
                if not k and (a in hidden or b in hidden):
                    continue
                xb, yb = box[b]
                if not len(xb) or xa[-1] < xb[0] or xb[-1] < xa[0] or ya[-1] < yb[0] or yb[-1] < ya[0]:
                    continue
                za, zb_ = zbs[a], zbs[b]
                both = np.isfinite(za) & np.isfinite(zb_)
                if both.sum() < 3:
                    continue
                # what the reader really sees decides: the part that wins more of the overlap in the whole scene is
                # painted later (a planet seen only through a housing's open end loses to the housing's wall); when
                # neither shows there, the one seen more in the whole scene; then the nearer over more of the overlap
                a_near, b_near = int((both & (win == i)).sum()), int((both & (win == parts.index(b))).sum())
                if a_near == b_near:                    # both hidden there by a third part: the one seen elsewhere
                    a_near, b_near = int(seen[i]), int(seen[parts.index(b)])
                if a_near == b_near:
                    d = za[both] - zb_[both]
                    a_near, b_near = int((d < -0.05).sum()), int((d > 0.05).sum())
                if a_near == b_near or (a, b) in rel or (b, a) in rel:
                    continue
                rel[(b, a) if a_near > b_near else (a, b)] = True     # (first, then): the nearer is painted later
    after = {p: set() for p in parts}
    for (x, y) in rel:
        after[x].add(y)
    indeg = {p: 0 for p in parts}
    for x in parts:
        for y in after[x]:
            indeg[y] += 1
    out, left = [], set(parts)
    while left:
        ready = [p for p in left if indeg[p] == 0] or [max(left, key=lambda p: depth[p])]   # a cycle: the farthest first
        p = max(ready, key=lambda q: depth[q])
        out.append(p)
        left.discard(p)
        for y in after[p]:
            indeg[y] -= 1
    return out, hidden


def drawing(name: str, D: dict, E: dict, az: float, el: float, delay: float = 0.0) -> dict:
    """{light: svg text}. Each part is drawn once, with its own hidden lines, and the parts are painted far to near; the
    explode moves each part's drawing along its projected offset with a CSS transform, so the motion is continuous
    (no redrawn frames) and the browser repaints only shapes it already has."""
    tris, off = D["tris"], D["offset"]
    allp = np.concatenate([tris.reshape(-1, 3), (tris + off[:, None, :]).reshape(-1, 3)])
    lo, hi = allp.min(0), allp.max(0)
    c = (lo + hi) / 2
    dist = float(np.linalg.norm(hi - lo)) * 3.2
    cam = ra.Camera(az=az, el=el, target=c, dist=dist)
    box = (PAD, TOP, W - 2 * PAD, H - TOP - FOOT)
    parts = list(np.unique(D["parts"]))
    nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(nrm, axis=1)
    nrm = nrm / np.where(ln > 0, ln, 1)[:, None]
    f = facts(D)
    out = {}
    for light in (False, True):
        colour = D["colour"] if light else np.full(len(tris), ra.T["clay"])
        cam.fit(tris.reshape(-1, 3), box)
        shaded = np.empty(len(tris), object)          # translation does not change a facet's normal: shade once
        for colr in np.unique(colour):
            idx = np.nonzero(colour == colr)[0]
            shaded[idx] = ra.shade(nrm[idx], cam, colr)
        # one camera for the whole motion: framed on assembled and apart together, so every part fits at every moment
        cam.fit(allp, box)
        s_u, o_u = cam.s, np.array([cam.ox, cam.oy])
        cam.fit(tris.reshape(-1, 3), box)
        s_a = cam.s
        cam.s, cam.ox, cam.oy = s_u, o_u[0], o_u[1]
        # assembled, the drawing is shown larger (as framed on itself, at most ZOOM): it eases out as the parts part
        z = min(ZOOM, s_a / s_u)
        xy_a, _ = cam.project(tris.reshape(-1, 3))
        c_a = (xy_a.min(0) + xy_a.max(0)) / 2                   # the assembled design's middle, as drawn
        cen = np.array([W / 2, TOP + (H - TOP - FOOT) / 2])      # carried to the middle of the box
        whole = tf(z, cen - z * c_a) if z > 1.0005 or np.hypot(*(cen - c_a)) > 0.5 else "none"
        fe = frame_edges(E, cam, {p: np.zeros(3) for p in parts})
        order = []
        for p in parts:
            m = D["parts"] == p
            t0 = tris[m]
            t1 = t0 + off[m][0]
            xy0, z0 = cam.project(t0.reshape(-1, 3))
            xy1, z1 = cam.project(t1.reshape(-1, 3))
            order.append((float(z1.mean()), float(z0.mean()), p, similarity(xy0, xy1)))
        porder, hidden = paint_order(cam, D, parts)
        rank = {p: i for i, p in enumerate(porder)}
        order.sort(key=lambda r: rank[r[2]])
        groups = []
        for _, _, p, (s, t) in order:
            m = np.nonzero(D["parts"] == p)[0]
            ink = edge_colour(D["part_colour"][p]) if light else CLAY_EDGE
            fills, ed = ra.draw_solid(cam, tris[m], W, H, colors=list(shaded[m]), edge_groups=[(fe[p], ink)],
                                      edge_w=.7, edge_join=ra.DRAW["join"])
            if not fills and not ed:
                continue
            moves = abs(s - 1) > 5e-4 or np.hypot(*t) > 0.05
            groups.append((fills + ed, moves, s, t, p in hidden))
        p_ = ra.P(light)
        svg = ra.Svg(W, H, LOOP, f["name"])
        if light:
            svg.rect(0, 0, W, H, 20, fill=p_["panel"])
        else:
            gid = svg.id("room")
            svg.defs.append('<linearGradient id="%s" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="%s"/>'
                            '<stop offset="1" stop-color="%s"/></linearGradient>' % (gid, ROOM_DARK[0], ROOM_DARK[1]))
            svg.rect(0, 0, W, H, 20, fill="url(#%s)" % gid)
        shown, hidden_ = {"visibility": "visible"}, {"visibility": "hidden"}
        svg.add('<g class="%s">' % motion(svg, "none", whole, delay) if whole != "none" else "<g>")
        # a part hidden while together is shown only once the parts are a third of the way apart, until they are a
        # third of the way back: before that its place in the order (taken from the parts apart) would show it
        # through what hides it
        inside = None
        if any(g[4] for g in groups):
            on, off_ = OPEN0 + (OPEN1 - OPEN0) / 3, CLOSE1 - (CLOSE1 - CLOSE0) / 3
            inside = svg.anim([(0, hidden_), (on, shown), (off_, hidden_)], ease="step-end", dur=LOOP, rest=shown, delay=delay)
        for body, moves, s, t, hid in groups:
            g = '<g class="%s">%s</g>' % (motion(svg, tf(s, t), delay=delay), body) if moves else "<g>%s</g>" % body
            svg.add('<g class="%s">%s</g>' % (inside, g) if hid and inside else g)
        svg.add("</g>")
        # the state under the drawing, in step with the motion: it switches, it does not fade
        lab_a = svg.anim([(0, shown), (OPEN0, hidden_), (CLOSE1, shown)], ease="step-end", dur=LOOP, rest=hidden_, delay=delay)
        lab_b = svg.anim([(0, hidden_), (OPEN1, shown), (CLOSE0, hidden_)], ease="step-end", dur=LOOP, rest=shown, delay=delay)
        svg.text(PAD, H - 22, "Assembled", LABEL, 560, p_["ink2"], cls=lab_a)
        svg.text(PAD, H - 22, "Exploded", LABEL, 560, p_["ink2"], cls=lab_b)
        svg.rect(W - PAD - 12, H - 34, 12, 12, 3, fill=p_["pass_"] if f["green"] else p_["amber"])
        svg.text(W - PAD - 22, H - 22, "%d parts" % f["parts"], LABEL, 520, p_["ink2"], anchor="end")
        desc = ("%s, drawn from the CAD kernel's meshes: %d parts, %s. It pulls apart along each part's explode offset and "
                "goes back together. Proof sheet: %s. Checks: %d of %d pass."
                % (f["name"], f["parts"], f["size"], f["proof"], f["checks_pass"], f["checks_n"]))
        out[light] = svg.render(desc)
    return out


def facts(D: dict) -> dict:
    F = D["features"]
    checks = D["checks"]["checks"]
    applies = [c for c in checks if c["status"] != "N/A"]
    size = next((c["value"] for c in checks if c["id"] == "size"), "")
    nparts = len(F["parts"])
    return {"name": D["brief"]["name"], "rev": "r%d" % F["head"], "parts": nparts, "size": size,
            "proof": D["proof"]["summary"], "green": D["proof"].get("green"),
            "checks_pass": sum(1 for c in applies if c["status"] == "PASS"), "checks_n": len(applies),
            "features": len(F["tree"])}


# ───────────────────────────────────────────────────────────────── the README section
def md(s) -> str:
    return str(s).replace("|", "\\|")


def num(v: float) -> str:
    return ("%.3f" % v).rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


def card(name: str, D: dict) -> str:
    """One cell of the grid: the drawing (dark or light with the reader's theme), the name and one line of facts."""
    f = facts(D)
    rel = "docs/readme/showcase-%s" % name
    alt = ("%s, drawn from the CAD kernel's meshes: %d parts, %s, pulling apart along each part's explode offset. "
           "Proof sheet: %s." % (f["name"], f["parts"], f["size"], f["proof"]))
    return ('<td width="33%%" valign="top">\n<picture>\n<source media="(prefers-color-scheme: dark)" srcset="%s-dark.svg">\n'
            '<img src="%s-light.svg" width="100%%" alt="%s">\n</picture>\n<br><b>%s</b><br>\n'
            '<sub>%s · %d of %d checks · <a href="showcase/%s/">files</a></sub>\n</td>'
            % (rel, rel, ra.esc(alt), ra.esc(f["name"]), ra.esc(f["proof"].split(" (")[0].replace(" requirements", "")),
               f["checks_pass"], f["checks_n"], name))


def grid(cards: list) -> str:
    """The drawings side by side, three to a row (GitHub narrows the columns on a phone)."""
    rows = ["<tr>\n%s\n</tr>" % "\n".join(cards[i:i + 3]) for i in range(0, len(cards), 3)]
    return "<table>\n%s\n</table>\n" % "\n".join(rows)


def section(name: str, D: dict) -> str:
    """The brief, the proof sheet, the features, derived values and checks, folded under the grid."""
    F, f = D["features"], facts(D)
    label = {t["id"]: t["label"] for t in F["tree"]}
    o = ["<details>",
         "<summary><b>%s</b>: the brief, the proof sheet, the %d features and every check</summary>" % (f["name"], f["features"]), "",
         "**The brief.** " + md(D["brief"]["goal"]), "",
         "**Proof sheet.** Each requirement of the brief, measured by the kernel on the solid of %s, with the feature "
         "that must meet it:" % f["rev"], "",
         "| Requirement | Feature | Measured | Tolerance | Evidence | Status |", "|---|---|---|---|---|---|"]
    for r in D["proof"]["rows"]:
        o.append("| %s | %s | %s | %s | %s | %s |" % (md(r["requirement"]), md(label.get(r.get("feature"), r.get("feature") or "")),
                                                     md(r["measured"]), md(r["tolerance"]), r["evidence"], r["status"]))
    vals = F["parameters"]
    o += ["", "**Features**, in build order, with the parameters each one reads (value and provenance):", "",
          "| Feature | Parameters |", "|---|---|"]
    for t in F["tree"]:
        ps = ", ".join("`%s` %s" % (k, md(vals[k])) for k in t["reads"]["params"] if k in vals) or "placed from the features before it"
        o.append("| %s | %s |" % (md(t["label"]), ps))
    if F.get("derived"):
        o += ["", "**Derived values**, computed from the parameters:", "", "| Value | | How |", "|---|---|---|"]
        for r in F["derived"]:
            o.append("| %s | %s %s | %s |" % (md(r["label"]), num(round(float(r["value"]), 3)), r["unit"], md(r["formula"])))
    o += ["", "**Every check** at %s:" % f["rev"], "", "| Check | Value | Evidence | Status |", "|---|---|---|---|"]
    for c in D["checks"]["checks"]:
        o.append("| %s | %s | %s | %s |" % (md(c["label"]), md(c.get("value", "")), c.get("evidence", ""), c["status"]))
    hw = F.get("hardware") or []
    if hw:
        o += ["", "Bought parts: " + "; ".join("%d x %s (%s)" % (h["qty"], h["name"], h["source"]) for h in hw) + "."]
    o += ["", "</details>", ""]
    return "\n".join(o)


def write_readme(text: str):
    s = README.read_text(encoding="utf-8")
    a, b = s.index(START), s.index(END)
    README.write_text(s[:a + len(START)] + "\n" + text + "\n" + s[b:], encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--showcase", type=Path, default=ROOT / "showcase")
    ap.add_argument("--only", help="comma-separated designs to draw again (the README lists every ready one)")
    ap.add_argument("--names", help="comma-separated designs to list (default: every one whose exports exist)")
    ap.add_argument("--no-art", action="store_true")
    a = ap.parse_args()
    parts, cards = [], []
    for i, (name, az, el) in enumerate(DESIGNS):
        if a.names and name not in a.names.split(","):
            continue
        d = a.showcase / name
        if not ready(d):
            print("%-18s not exported yet: left out" % name)
            continue
        D = load(d)
        if not a.no_art and (not a.only or name in a.only.split(",")):
            n = len(D["tris"])
            E = part_edges(D)
            level = 0                      # one drawing per theme: start at the finest, coarser only over LIMIT
            while True:
                lv = LEVELS[level]
                ra.DRAW.update({k: v for k, v in lv.items() if k != "frames"})
                print("%s: %d triangles, level %d" % (name, n, level), flush=True)
                out = drawing(name, D, E, az, el, (i * STAGGER) % LOOP)
                big = max(len(t.encode()) for t in out.values())
                if big <= LIMIT or level == len(LEVELS) - 1:
                    break
                print("  %.0f kB is over the limit: one level coarser" % (big / 1024), flush=True)
                level += 1
            for light, text in out.items():
                path = OUT / ("showcase-%s-%s.svg" % (name, "light" if light else "dark"))
                path.write_text(text, encoding="utf-8")
                print("%-44s %7.1f kB" % (path.relative_to(ROOT), path.stat().st_size / 1024))
        cards.append(card(name, D))
        parts.append(section(name, D))
    write_readme(grid(cards) + "\n" + "\n".join(parts))


if __name__ == "__main__":
    main()
