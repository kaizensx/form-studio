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
SVG without scripts, so the explode is a run of whole frames, each one drawn with its own hidden-line removal, shown
in turn by CSS; with reduced motion the exploded frame rests.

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
W, HMIN, HMAX = 828, 400, 680
TOP, FOOT = 64, 58
FRAMES = 6
ROOM_DARK = ("#22282f", "#17181a")        # the workspace's room as the app draws it in the dark (top, foot)
CLAY_EDGE = "#2b2925"                     # Viewport.qml edgeColor() on a part with no colour of its own
# How coarsely a drawing is written, coarser than the feature cards: 0.5 px coordinates, outlines simplified within
# `simplify` px, tone bands `band` apart, no edge runs under `min_edge` px (gear teeth seen edge-on), no filled shape
# under `min_fill` px (each fill is stroked `fill_w` wide in its own colour, which closes the gap a dropped one
# leaves), edge polylines simplified within `join` px, and how many frames the explode has. A design
# starts at the level its triangle count suggests and steps to the next while a file is over LIMIT.
LEVELS = [{"frames": 6, "grid": 2, "simplify": 0.5, "band": 0.05, "min_edge": 2.5, "min_fill": 1.4, "fill_w": 1.4, "join": 0.8},
          {"frames": 5, "grid": 2, "simplify": 0.6, "band": 0.07, "min_edge": 3.5, "min_fill": 1.4, "fill_w": 1.4, "join": 1.0},
          {"frames": 4, "grid": 2, "simplify": 0.7, "band": 0.09, "min_edge": 5.0, "min_fill": 1.4, "fill_w": 1.4, "join": 1.2},
          {"frames": 4, "grid": 1, "simplify": 0.8, "band": 0.12, "min_edge": 7.0, "min_fill": 1.4, "fill_w": 1.4, "join": 1.6},
          {"frames": 4, "grid": 1, "simplify": 0.9, "band": 0.12, "min_edge": 10.0, "min_fill": 1.4, "fill_w": 1.4, "join": 2.2}]
LIMIT = 690 * 1024                        # bytes per file
LOOP = 10.0
OPEN0, OPEN1, CLOSE0, CLOSE1 = 1.4, 3.4, 7.4, 9.0      # seconds: pull apart, hold, put back together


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
    ex = {p["part"]: np.array(p["explode_resolved_mm"], float) for p in json.loads((d / "explode.json").read_text())["parts"]}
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
            "features": json.loads((d / "features.json").read_text()),
            "proof": json.loads((d / "proof.json").read_text()),
            "checks": json.loads((d / "checks.json").read_text()),
            "brief": json.loads((d / "brief.json").read_text()),
            "explode": json.loads((d / "explode.json").read_text())}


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
def ease(x: float) -> float:
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def frame_at(t: float) -> int:
    n = FRAMES - 1
    if t < OPEN0 or t >= CLOSE1:
        return 0
    if t < OPEN1:
        return min(n, round(n * ease((t - OPEN0) / (OPEN1 - OPEN0))))
    if t < CLOSE0:
        return n
    return max(0, n - round(n * ease((t - CLOSE0) / (CLOSE1 - CLOSE0))))


def frame_classes(svg: ra.Svg, rest: int) -> list:
    """One class per frame: visible only while the timeline shows it; frame `rest` stays without motion."""
    iv = ra.frame_intervals(frame_at, FRAMES, LOOP)
    out = []
    for k in range(FRAMES):
        fr = [(0, {"opacity": "0"})]
        for s, e in iv[k]:
            fr = [(0, {"opacity": "1"})] if s <= 0 else fr + [(s - 1e-3, {"opacity": "0"}), (s, {"opacity": "1"})]
            fr += [(e, {"opacity": "1"}), (e + 1e-3, {"opacity": "0"})] if e < LOOP else [(LOOP, {"opacity": "1"})]
        out.append(svg.anim(fr, ease="linear", rest={"opacity": "1" if k == rest else "0"}, dur=LOOP))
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


def drawing(name: str, D: dict, E: dict, az: float, el: float) -> dict:
    """{light: svg text}: the frames are computed once, the page around them twice."""
    tris, off = D["tris"], D["offset"]
    ks = [i / (FRAMES - 1) for i in range(FRAMES)]           # even steps; the timeline eases (frame_at)
    allp = np.concatenate([tris.reshape(-1, 3), (tris + off[:, None, :]).reshape(-1, 3)])
    lo, hi = allp.min(0), allp.max(0)
    c = (lo + hi) / 2
    dist = float(np.linalg.norm(hi - lo)) * 3.2
    cam = ra.Camera(az=az, el=el, target=c, dist=dist)
    xy, _ = cam.project(allp)                                # the card is as tall as the design needs
    span = xy.max(0) - xy.min(0)
    H = int(min(HMAX, max(HMIN, TOP + FOOT + (W - 80) * span[1] / span[0])))
    box = (40, TOP, W - 80, H - TOP - FOOT)
    cam.fit(allp, box)
    parts = np.unique(D["parts"])
    pshift = {p: off[D["parts"] == p][0] for p in parts}
    nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(nrm, axis=1)
    nrm = nrm / np.where(ln > 0, ln, 1)[:, None]
    f = facts(D)
    out = {}
    for light in (False, True):
        # dark: the app's own look, light-grey clay in the dark room, the kernel's edges in the clay's edge colour;
        # light: each part in the colour its design gives it, edges as Viewport.qml's edgeColor()
        colour = D["colour"] if light else np.full(len(tris), ra.T["clay"])
        cam.fit(tris.reshape(-1, 3), box)
        shaded = [None] * len(tris)               # translation does not change a facet's normal: shade once
        for colr in np.unique(colour):
            idx = np.nonzero(colour == colr)[0]
            for i, s_ in zip(idx, ra.shade(nrm[idx], cam, colr)):
                shaded[i] = s_
        frames = []
        for k in ks:
            t = tris + k * off[:, None, :]
            cam.fit(t.reshape(-1, 3), box)         # each frame framed on itself: the view widens as the parts part
            fe = frame_edges(E, cam, {p: k * pshift[p] for p in parts})
            groups = {}
            for p, segs in fe.items():
                ink = edge_colour(D["part_colour"][p]) if light else CLAY_EDGE
                groups.setdefault(ink, []).append(segs)
            eg = [(np.concatenate(v), ink) for ink, v in groups.items()]
            fills, ed = ra.draw_solid(cam, t, W, H, colors=shaded, edge_groups=eg, edge_w=.7, edge_join=ra.DRAW["join"])
            frames.append(fills + ed)
            print("  %s frame k=%.2f  %6.1f kB" % ("light" if light else "dark", k, len(frames[-1]) / 1024), flush=True)
        p = ra.P(light)
        svg = ra.Svg(W, H, LOOP, f["name"])
        if light:
            svg.rect(0, 0, W, H, 22, fill=p["panel"])
        else:
            gid = svg.id("room")
            svg.defs.append('<linearGradient id="%s" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="%s"/>'
                            '<stop offset="1" stop-color="%s"/></linearGradient>' % (gid, ROOM_DARK[0], ROOM_DARK[1]))
            svg.rect(0, 0, W, H, 22, fill="url(#%s)" % gid)
        svg.text(32, 40, "%d parts  ·  %s  ·  %d features  ·  %s" % (f["parts"], f["size"], f["features"], f["rev"]),
                 14, 500, p["ink2"])
        cls = frame_classes(svg, FRAMES - 1)
        for k, body in enumerate(frames):
            svg.add('<g class="%s">%s</g>' % (cls[k], body))
        # the state under the drawing, in step with the frames
        lab_a = svg.anim([(0, {"opacity": "1"}), (OPEN0, {"opacity": "1"}), (OPEN0 + .3, {"opacity": "0"}),
                          (CLOSE1 - .3, {"opacity": "0"}), (CLOSE1, {"opacity": "1"})], dur=LOOP, rest={"opacity": "0"})
        lab_b = svg.anim([(0, {"opacity": "0"}), (OPEN1 - .3, {"opacity": "0"}), (OPEN1, {"opacity": "1"}),
                          (CLOSE0, {"opacity": "1"}), (CLOSE0 + .3, {"opacity": "0"})], dur=LOOP, rest={"opacity": "1"})
        svg.text(32, H - 26, "Assembled", 13, 560, p["ink2"], cls=lab_a)
        svg.text(32, H - 26, "Exploded along each part's own offset", 13, 560, p["ink2"], cls=lab_b)
        svg.rect(W - 32 - 9, H - 35, 9, 9, fill=p["pass_"] if f["green"] else p["amber"])
        svg.text(W - 48, H - 26, "Proof sheet: %s  ·  checks: %d of %d pass" % (f["proof"].split(" (")[0], f["checks_pass"], f["checks_n"]),
                 13, 520, p["ink2"], anchor="end")
        desc = ("%s, drawn from the CAD kernel's meshes: %d parts, %s. It pulls apart along each part's explode offset and "
                "goes back together. Proof sheet: %s. Checks: %d of %d pass."
                % (f["name"], f["parts"], f["size"], f["proof"], f["checks_pass"], f["checks_n"]))
        out[light] = svg.render(desc)
    return out


# ───────────────────────────────────────────────────────────────── the README section
def md(s) -> str:
    return str(s).replace("|", "\\|")


def num(v: float) -> str:
    return ("%.3f" % v).rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


def section(name: str, D: dict) -> str:
    """The picture and one line in view; the brief, the proof sheet, the features, derived values and checks folded."""
    F, f = D["features"], facts(D)
    rel = "docs/readme/showcase-%s" % name
    label = {t["id"]: t["label"] for t in F["tree"]}
    alt = ("%s, drawn from the CAD kernel's meshes: %d parts, %s, pulling apart along each part's explode offset. "
           "Proof sheet: %s." % (f["name"], f["parts"], f["size"], f["proof"]))
    o = ["### %s" % f["name"], "",
         '<p align="center">\n  <picture>\n    <source media="(prefers-color-scheme: dark)" srcset="%s-dark.svg">\n'
         '    <img src="%s-light.svg" width="828" alt="%s">\n  </picture>\n</p>' % (rel, rel, ra.esc(alt)), "",
         "**Proof sheet: %s** · checks: %d of %d pass · %d parts · %s · [`showcase/%s/`](showcase/%s/)"
         % (f["proof"], f["checks_pass"], f["checks_n"], f["parts"], f["size"], name, name), "",
         "<details>",
         "<summary>The brief, the proof sheet, the %d features and every check</summary>" % f["features"], "",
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
    global FRAMES
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--showcase", type=Path, default=ROOT / "showcase")
    ap.add_argument("--only", help="comma-separated designs to draw again (the README lists every ready one)")
    ap.add_argument("--names", help="comma-separated designs to list (default: every one whose exports exist)")
    ap.add_argument("--no-art", action="store_true")
    a = ap.parse_args()
    parts = []
    for name, az, el in DESIGNS:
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
            level = 0 if n < 150_000 else 1 if n < 300_000 else 2
            while True:
                lv = LEVELS[level]
                FRAMES = lv["frames"]
                ra.DRAW.update({k: v for k, v in lv.items() if k != "frames"})
                print("%s: %d triangles, level %d" % (name, n, level), flush=True)
                out = drawing(name, D, E, az, el)
                big = max(len(t.encode()) for t in out.values())
                if big <= LIMIT or level == len(LEVELS) - 1:
                    break
                print("  %.0f kB is over the limit: one level coarser" % (big / 1024), flush=True)
                level += 1
            for light, text in out.items():
                path = OUT / ("showcase-%s-%s.svg" % (name, "light" if light else "dark"))
                path.write_text(text, encoding="utf-8")
                print("%-44s %7.1f kB" % (path.relative_to(ROOT), path.stat().st_size / 1024))
        parts.append(section(name, D))
    write_readme("\n".join(parts))


if __name__ == "__main__":
    main()
