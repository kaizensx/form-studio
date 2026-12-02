"""The home page's drawing band, from the engine's own drawing of a design. Standard library only.

    python site/tools/drawing_svg.py SHEET_JSON OUT_SVG [--keep view,section,dimension]

SHEET_JSON is the sheet scene form.drawing.build() writes beside its PDF, SVG and DXF (sheet.json in the drawing's
artifact folder). Nothing is redrawn or measured here: the views (hidden-line removal on the B-rep), the dimensions
(sizes measured on the solid and bound to the design's parameters) and their text are copied as they are. What
changes is presentation only:

- the sheet's border, title block and notes are left out (the page sets its own title block from the same run);
- the drawing is cropped to what is kept, and y is flipped once here, so text needs no mirror transform;
- every element carries a class for its ISO 128 layer (visible, hidden, center, dimension...) instead of a colour,
  so the page's stylesheet inks it, and outlines carry pathLength="1" so the page can draw them in.
"""
from __future__ import annotations

import json
import math
import re
import sys
from html import escape
from pathlib import Path

ROLES = ("view", "section", "detail", "dimension", "cutting_plane", "detail_mark")
# ISO 128-2 line widths in mm, as form/drawing/standards.py; the page scales them with the drawing
WIDTH = {"visible": 0.5, "section": 0.5, "hidden": 0.25, "center": 0.18, "dimension": 0.18, "thin": 0.18,
         "hatch": 0.18, "text": 0.18, "frame": 0.35}
DRAWN = ("visible", "section")         # outlines that draw themselves in


def _bbox(groups) -> list[float]:
    xs, ys = [], []
    for g in groups:
        x0, y0, x1, y1 = g["bbox"]
        xs += [x0, x1]
        ys += [y0, y1]
    return [min(xs), min(ys), max(xs), max(ys)]


ORTHO = {"front", "top", "right", "left", "bottom", "back"}


def _key(g) -> str:
    """The view a group belongs to: a view's own name (view_front -> front, view_detail_B -> detail_B), or for a
    dimension or a mark, the view it was placed in."""
    if g.get("role") in ("view", "section", "detail"):
        return (g.get("id") or "").replace("view_", "", 1)
    return (g.get("meta") or {}).get("view") or ""


ENLARGE = (2, 5, 10, 20, 50)                       # ISO 5455 enlargement scales


def landscape_offsets(groups, gap: float = 9.0) -> dict:
    """Lay a tall cluster out as a landscape sheet. Returns {id(group): (dx, dy, s)}: x' = x * s + dx.

    - The orthographic views keep their projection alignment; only the space between them closes up: a view beside
      the front view moves sideways towards it, a view above or below moves vertically (each with its dimensions).
    - The views projection does not tie down (isometric, sections, details) move into one column right of them.
    - A detail view larger than the view it details is drawn at the next smaller ISO 5455 enlargement, and its label
      says the scale it is now drawn at; every other view keeps the sheet's scale."""
    by = {}
    for g in groups:
        by.setdefault(_key(g), []).append(g)
    ortho_keys = [k for k in by if k in ORTHO]
    free = [g for g in groups if g.get("role") in ("view", "section", "detail") and _key(g) not in ORTHO]
    if "front" not in by or not free:
        return {}
    out = {}
    fx0, fy0, fx1, fy1 = _bbox(by["front"])
    for k in ortho_keys:
        if k == "front":
            continue
        members = by[k] + ([g for g in groups if g.get("role") == "cutting_plane"] if k == "top" else [])
        x0, y0, x1, y1 = _bbox(members)
        if x1 <= fx0:   dx, dy = fx0 - gap - x1, 0.0          # left of the front view
        elif x0 >= fx1: dx, dy = fx1 + gap - x0, 0.0          # right of it
        elif y1 <= fy0: dx, dy = 0.0, fy0 - gap - y1          # below it
        else:           dx, dy = 0.0, fy1 + gap - y0          # above it
        for g in members:
            out[id(g)] = (dx, dy, 1.0)
    placed = [{**g, "bbox": [g["bbox"][0] + out.get(id(g), (0, 0, 1))[0], g["bbox"][1] + out.get(id(g), (0, 0, 1))[1],
                             g["bbox"][2] + out.get(id(g), (0, 0, 1))[0], g["bbox"][3] + out.get(id(g), (0, 0, 1))[1]]}
              for g in groups if _key(g) in ORTHO or g.get("role") == "cutting_plane"]
    ox0, oy0, ox1, oy1 = _bbox(placed)
    col_x, top = ox1 + gap, oy1
    sizes = {_key(v): max(v["bbox"][2] - v["bbox"][0], v["bbox"][3] - v["bbox"][1]) for v in free}
    for v in sorted(free, key=lambda g: -g["bbox"][3]):              # keep their order, top first
        k = _key(v)
        members = by.get(k, [v])
        sc = 1.0
        if v.get("role") == "detail":
            parent = max((sz for kk, sz in sizes.items() if kk != k), default=None)
            m = re.search(r"\((\d+(?:\.\d+)?):1\)", " ".join(_texts(v)))
            if parent and m and sizes[k] > 0.8 * parent:
                cur = float(m.group(1))
                fit = cur * 0.8 * parent / sizes[k]
                new = max([e for e in ENLARGE if e <= fit] or [ENLARGE[0]])
                sc = new / cur
        bx0, by0, bx1, by1 = _bbox(members)
        dx, dy = col_x - bx0 * sc, top - by1 * sc
        for g in members:
            out[id(g)] = (dx, dy, sc)
        top -= (by1 - by0) * sc + gap
    return out


def _text_nodes(n) -> list:
    if n.get("kind") == "text":
        return [n]
    return [t for c in n.get("children", []) for t in _text_nodes(c)]


def _text_box(t) -> list:
    """An estimate of a text's box in sheet millimetres (mono digits are about 0.6 of the font size wide)."""
    size = t["h"] / 0.72
    w = len(t["s"]) * size * 0.6
    x, y = t["at"]
    x0 = {"start": x, "middle": x - w / 2, "end": x - w}[t.get("anchor", "middle")]
    return [x0, y - size * 0.2, x0 + w, y + t["h"]]


def separate_labels(groups, gap: float = 1.2) -> None:
    """A view's title and a detail mark's letter placed in the same view must not touch: the title moves up, clear of
    the letter (positions only; the text is the engine's)."""
    marks = [t for g in groups if g.get("role") == "detail_mark" for t in _text_nodes(g)]
    for g in groups:
        if g.get("role") not in ("section", "detail", "view"):
            continue
        for t in _text_nodes(g):
            if not re.fullmatch(r"[A-Z]\s*[–-]\s*[A-Z]|[A-Z]\s*\(.*\)", t["s"].strip()):
                continue                                     # only titles: "A–A", "B (5:1)"
            for m in marks:
                a, b = _text_box(t), _text_box(m)
                if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                    t["at"] = [t["at"][0], t["at"][1] + (b[3] - a[1]) + gap]
                    g["bbox"] = [g["bbox"][0], g["bbox"][1], g["bbox"][2], max(g["bbox"][3], _text_box(t)[3])]


def _texts(n) -> list:
    if n.get("kind") == "text":
        return [n.get("s", "")]
    return [t for c in n.get("children", []) for t in _texts(c)]


def convert(sheet: dict, keep=ROLES, pad: float = 4.0, drop_params=None, drop_kinds=(), landscape=False) -> tuple[str, dict]:
    """drop_params: leave out the dimensions bound to these parameters (the numbers lifted from a design's code, which
    the engine dimensions too); drop_kinds: leave out dimensions of these kinds (for example "location", the chains that
    place holes); every dimension kept is the engine's own, unchanged."""
    drop = set(drop_params or ())
    groups = [g for g in sheet["children"] if g.get("kind") == "group" and g.get("role") in keep
              and (g.get("role") != "dimension" or (((g.get("meta") or {}).get("param") not in drop or not drop)
                                                    and (g.get("meta") or {}).get("kind") not in drop_kinds))]
    if not groups:
        raise ValueError("the sheet has none of the groups asked for")
    import copy
    groups = copy.deepcopy(groups)                              # positions may be adjusted; the sheet is left alone
    separate_labels(groups)
    offs = landscape_offsets(groups) if landscape else {}
    T = lambda g: offs.get(id(g), (0.0, 0.0, 1.0))           # noqa: E731
    moved = [{**g, "bbox": [g["bbox"][0] * T(g)[2] + T(g)[0], g["bbox"][1] * T(g)[2] + T(g)[1],
                            g["bbox"][2] * T(g)[2] + T(g)[0], g["bbox"][3] * T(g)[2] + T(g)[1]]} for g in groups]
    x0, y0, x1, y1 = _bbox(moved)
    x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
    W, H = x1 - x0, y1 - y0
    f = lambda v: f"{v:.3f}".rstrip("0").rstrip(".")       # noqa: E731
    cur = [0.0, 0.0, 1.0]                                    # the offset and scale of the group being written
    X = lambda x: f(x * cur[2] + cur[0] - x0)                # noqa: E731
    Y = lambda y: f(y1 - (y * cur[2] + cur[1]))              # noqa: E731
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {f(W)} {f(H)}" class="dwg" '
           f'data-scale="{escape(str(sheet.get("scale", "")))}" data-projection="{escape(str(sheet.get("projection", "")))}">']

    def cls(n):
        layer = n.get("layer", "visible")
        return f'class="ly-{layer}"' + (' pathLength="1"' if layer in DRAWN else "")

    def node(n):
        k = n["kind"]
        if k == "group":
            label = n.get("id") or ""
            out.append(f'<g data-role="{escape(n["role"])}" data-id="{escape(label)}">')
            for c in n["children"]:
                node(c)
            out.append("</g>")
        elif k == "line":
            out.append(f'<line x1="{X(n["a"][0])}" y1="{Y(n["a"][1])}" x2="{X(n["b"][0])}" y2="{Y(n["b"][1])}" {cls(n)}/>')
        elif k == "polyline":
            pts = " ".join(f"{X(p[0])},{Y(p[1])}" for p in n["pts"])
            tag = "polygon" if n.get("closed") else "polyline"
            out.append(f'<{tag} points="{pts}" {cls(n)}/>')
        elif k == "polygon":                                 # arrowheads and filled marks
            pts = " ".join(f"{X(p[0])},{Y(p[1])}" for p in n["pts"])
            out.append(f'<polygon points="{pts}" class="fill-{n.get("layer", "visible")}"/>')
        elif k == "circle":
            c = f'class="fill-{n.get("layer", "visible")}"' if n.get("fill") else cls(n)
            out.append(f'<circle cx="{X(n["c"][0])}" cy="{Y(n["c"][1])}" r="{f(n["r"] * cur[2])}" {c}/>')
        elif k == "arc":
            a0, a1 = math.radians(n["a0"]), math.radians(n["a1"])
            while a1 <= a0:
                a1 += 2 * math.pi
            px0, py0 = n["c"][0] + n["r"] * math.cos(a0), n["c"][1] + n["r"] * math.sin(a0)
            px1, py1 = n["c"][0] + n["r"] * math.cos(a1), n["c"][1] + n["r"] * math.sin(a1)
            large = 1 if a1 - a0 > math.pi else 0
            # y is flipped, so the sweep turns the other way
            out.append(f'<path d="M{X(px0)},{Y(py0)} A{f(n["r"] * cur[2])},{f(n["r"] * cur[2])} 0 {large} 0 {X(px1)},{Y(py1)}" {cls(n)}/>')
        elif k == "text":
            x, y = n["at"]
            anchor = n.get("anchor", "middle")
            base = {"baseline": "alphabetic", "middle": "central", "top": "hanging"}[n.get("valign", "baseline")]
            size = n["h"] / 0.72                            # cap height to font size, as form/drawing/render.py
            rot = n.get("rot", 0.0)
            tr = f' transform="rotate({f(-rot)} {X(x)} {Y(y)})"' if rot else ""
            txt = n["s"]
            if cur[2] != 1.0:                               # a detail drawn smaller says the scale it is drawn at
                txt = re.sub(r"\((\d+(?:\.\d+)?):1\)", lambda m: f"({round(float(m.group(1)) * cur[2], 3):g}:1)", txt)
            out.append(f'<text x="{X(x)}" y="{Y(y)}" font-size="{f(size)}" text-anchor="{anchor}" '
                       f'dominant-baseline="{base}" class="tx-{n.get("layer", "text")}"{tr}>{escape(txt)}</text>')

    for g in groups:
        cur[0], cur[1], cur[2] = T(g)
        node(g)
    cur[0], cur[1], cur[2] = 0.0, 0.0, 1.0
    out.append("</svg>")
    views = [{"id": g.get("id"), "role": g["role"],
              "box": [round(g["bbox"][0] - x0, 2), round(y1 - g["bbox"][3], 2), round(g["bbox"][2] - g["bbox"][0], 2),
                      round(g["bbox"][3] - g["bbox"][1], 2)]} for g in moved if g["role"] in ("view", "section", "detail")]
    meta = {"size_mm": [round(W, 2), round(H, 2)], "scale": sheet.get("scale"), "projection": sheet.get("projection"),
            "sheet": sheet.get("name"), "views": views,
            "dimensions": sum(1 for g in groups if g["role"] == "dimension"),
            "dimensions_on_sheet": sum(1 for g in sheet["children"] if g.get("kind") == "group" and g.get("role") == "dimension"),
            "params": sorted({(g.get("meta") or {}).get("param") for g in groups if g["role"] == "dimension"} - {None})}
    return "\n".join(out), meta


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    keep = ROLES
    if "--keep" in argv:
        i = argv.index("--keep")
        keep = tuple(argv[i + 1].split(","))
        del argv[i:i + 2]
    if len(argv) != 2:
        print(__doc__)
        return 2
    sheet = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    svg, meta = convert(sheet, keep)
    Path(argv[1]).write_text(svg + "\n", encoding="utf-8")
    Path(argv[1]).with_suffix(".json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    print(argv[1], f"{len(svg):,} bytes;", meta["dimensions"], "dimensions;", len(meta["views"]), "views")
    return 0


if __name__ == "__main__":
    sys.exit(main())
