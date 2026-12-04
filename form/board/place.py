"""Place a board's parts against its enclosure: force-directed placement, then constraints made exact.

What holds a part where it is, or keeps it out of somewhere, comes from the enclosure and the board:

    fixed          a connector that mates through a wall opening stays on its opening; locked footprints; anything
                   the caller names
    keep-outs      the standoff and screw head under and over each mounting hole, the board's own keep-out areas
                   that forbid footprints, areas the caller gives
    height         the room under the lid over the board (less under the lid's lip), and under the board down to the
                   floor; a part whose height is not known is "not checked", never passed
    the outline    every courtyard inside the board edge by a margin
    spacing        courtyards of parts on the same side apart by a gap; a through-hole part takes both sides

How it places

1.  Forces. Each movable part is pulled toward the other pads of its nets (a spring to each net's centroid,
    weaker for nets with many pins), pushed off the parts it overlaps, out of keep-outs and back inside the outline.
    The step shrinks every iteration. No random numbers: the same board places the same way.
2.  Legalising. Largest part first, each is moved to the nearest position on the placement grid where every
    constraint holds (a spiral search), trying the four rotations when that is allowed.
3.  Improving. Each part tries the other rotations and a swap with each part of the same footprint; a move is kept
    when the total wire length (half-perimeter of each net's pads) drops and every constraint still holds.

`check` measures any placement against the same constraints. Everything is computed on courtyard rectangles in
the plane (a rotated courtyard is its bounding rectangle); it is not a 3D fit, which `board_check what="fit"`
measures on the solids.
"""
from __future__ import annotations

import math

from . import geom, model
from .pcb import Pcb

GAP = 0.25            # mm between courtyards (assumed: KiCad's courtyards already carry the assembly margin)
EDGE = 0.5            # mm from a courtyard to the board edge (assumed)
STEP = 0.5            # mm placement grid


def _rect(part: dict, x: float, y: float, rot: float) -> tuple:
    """The courtyard's bounding rectangle at a position and rotation (file coordinates, y down)."""
    x0, y0, x1, y1 = part["box"]
    cs = [model.rot(q, rot) for q in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    xs, ys = [x + q[0] for q in cs], [y + q[1] for q in cs]
    return min(xs), min(ys), max(xs), max(ys)


def _overlap(a, b, gap: float = 0.0) -> tuple:
    return min(a[2], b[2]) - max(a[0], b[0]) + gap, min(a[3], b[3]) - max(a[1], b[1]) + gap


def _rect_poly(r):
    return [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])]


def _rect_hits_poly(r, poly) -> bool:
    rp = _rect_poly(r)
    if any(geom.inside(p, poly) for p in rp) or any(r[0] <= p[0] <= r[2] and r[1] <= p[1] <= r[3] for p in poly):
        return True
    return any(geom.seg_cross(rp[i], rp[(i + 1) % 4], poly[j], poly[(j + 1) % len(poly)])
               for i in range(4) for j in range(len(poly)))


def _rect_in_poly(r, poly, margin: float) -> bool:
    rp = _rect_poly((r[0] - margin, r[1] - margin, r[2] + margin, r[3] + margin))
    if not all(geom.inside(p, poly) for p in rp):
        return False
    return not any(geom.seg_cross(rp[i], rp[(i + 1) % 4], poly[j], poly[(j + 1) % len(poly)])
                   for i in range(4) for j in range(len(poly)))


def _rect_circle(r, c, rad) -> bool:
    dx = max(r[0] - c[0], 0.0, c[0] - r[2])
    dy = max(r[1] - c[1], 0.0, c[1] - r[3])
    return dx * dx + dy * dy < rad * rad - 1e-12


def parts_of(doc: Pcb) -> list[dict]:
    out = []
    for f in doc.footprints():
        if f["mount"] or not f["box"] or not f["ref"]:
            continue
        h = (f["height"] or {}).get("value")
        out.append({"ref": f["ref"], "lib": f["lib"], "x": f["x"], "y": f["y"], "rot": f["rot"], "side": f["side"],
                    "box": f["box"], "height": h, "tht": f["tht"], "locked": f["locked"],
                    "pads": [((p["local"][0], p["local"][1]), p["net"]) for p in f["pads"] if p["net"] > 0]})
    return out


class Constraints:
    """Everything a placement must respect, in the board file's coordinates."""

    def __init__(self, outline: list, cutouts: list | None = None):
        self.outline, self.cutouts = outline, cutouts or []
        self.fixed: dict[str, str] = {}             # ref -> why
        self.keepouts: list[dict] = []              # {"circle": (c, r)} or {"polygon": [...]}, "side": top|bottom|both, "why"
        self.max_h = {"top": None, "bottom": None}  # mm, or None when not known
        self.max_h_from = {"top": "", "bottom": ""}
        self.zones: list[dict] = []                 # {"polygon", "side", "max_h", "why"}: less room in an area
        self.gap, self.edge = GAP, EDGE
        self.gap_from = "assumed: KiCad's courtyards already carry the assembly margin"
        self.notes: list[str] = []

    def describe(self) -> dict:
        return {"fixed": self.fixed, "keepouts": [{"why": k["why"], "side": k["side"],
                                                   **({"circle": [list(k["circle"][0]), k["circle"][1]]} if "circle" in k
                                                      else {"polygon": [list(p) for p in k["polygon"]]})} for k in self.keepouts],
                "max_height_mm": self.max_h, "max_height_from": self.max_h_from,
                "height_zones": [{"why": z["why"], "side": z["side"], "max_h": z["max_h"]} for z in self.zones],
                "courtyard_gap_mm": self.gap, "courtyard_gap_from": self.gap_from, "edge_margin_mm": self.edge,
                "notes": self.notes}

    def problems(self, part: dict, rect, others: list) -> list[dict]:
        """Why a part cannot be at rect. others: (ref, rect, side, tht) of the parts already placed."""
        out = []
        # a fixed part is where its opening or its owner put it: a connector may overhang the edge by design
        if part["ref"] not in self.fixed and not _rect_in_poly(rect, self.outline, self.edge):
            out.append({"type": "outside", "text": f"{part['ref']} is not inside the board outline by {self.edge:g} mm"})
        for c in self.cutouts:
            if _rect_hits_poly(rect, c):
                out.append({"type": "cutout", "text": f"{part['ref']} is over a cut-out in the board"})
        sides = ("top", "bottom") if part["tht"] else (part["side"],)
        for k in self.keepouts:
            if k["side"] != "both" and k["side"] not in sides:
                continue
            hit = _rect_circle(rect, *k["circle"]) if "circle" in k else _rect_hits_poly(rect, k["polygon"])
            if hit:
                out.append({"type": "keepout", "text": f"{part['ref']} is in a keep-out: {k['why']}"})
        for ref, r, side, tht in others:
            if ref == part["ref"] or not (tht or part["tht"] or side == part["side"]):
                continue
            ox, oy = _overlap(rect, r, self.gap)
            if ox > 1e-9 and oy > 1e-9:
                out.append({"type": "overlap", "with": ref,
                            "text": f"{part['ref']} and {ref} are closer than {self.gap:g} mm (courtyards)"})
        h = part["height"]
        if h is not None:
            lim, why = self.max_h[part["side"]], self.max_h_from[part["side"]]
            for z in self.zones:
                if z["side"] == part["side"] and _rect_hits_poly(rect, z["polygon"]) and (lim is None or z["max_h"] < lim):
                    lim, why = z["max_h"], z["why"]
            if lim is not None and h > lim + 1e-9:
                out.append({"type": "height", "text": f"{part['ref']} is {h:g} mm tall; there is {lim:g} mm ({why})"})
        return out


def hpwl(parts: list, pos: dict) -> float:
    """Total wire length estimate: the half-perimeter of the box around each net's pads."""
    nets: dict = {}
    for p in parts:
        x, y, r = pos[p["ref"]]
        for (lx, ly), net in p["pads"]:
            q = model.rot((lx, ly), r)
            nets.setdefault(net, []).append((x + q[0], y + q[1]))
    return sum((max(a for a, _ in v) - min(a for a, _ in v)) + (max(b for _, b in v) - min(b for _, b in v))
               for v in nets.values() if len(v) > 1)


def check(doc: Pcb, cons: Constraints, pos: dict | None = None) -> dict:
    """Measure a placement against the constraints (computed on courtyards, in the plane)."""
    parts = parts_of(doc)
    pos = pos or {p["ref"]: (p["x"], p["y"], p["rot"]) for p in parts}
    rects = [(p["ref"], _rect(p, *pos[p["ref"]]), p["side"], p["tht"]) for p in parts]
    rows, seen = [], set()
    for p, (_r, rect, _s, _t) in zip(parts, rects):
        for pr in cons.problems(p, rect, rects):
            key = (pr["type"], tuple(sorted((p["ref"], pr.get("with", "")))))
            if pr["type"] == "overlap" and key in seen:
                continue
            seen.add(key)
            rows.append({"ref": p["ref"], **pr})
    unknown = [p["ref"] for p in parts if p["height"] is None and (cons.max_h[p["side"]] is not None)]
    return {"by": "Form Studio placement check", "evidence": "computed (courtyard rectangles in the plane; not a 3D fit)",
            "rows": rows, "ok": not rows, "parts": len(parts), "height_not_checked": unknown,
            "wire_length_mm": round(hpwl(parts, pos), 3),
            "headline": (f"{len(rows)} placement " + ("finding" if len(rows) == 1 else "findings") if rows else
                         "every part is inside the outline, clear of the keep-outs and of the others") +
                        (f"; {len(unknown)} part(s) without a height are not checked against the lid" if unknown else "")}


def place(doc: Pcb, cons: Constraints, rotate: bool = True, iterations: int = 250, only: list | None = None,
          step: float = STEP) -> dict:
    """Place the movable parts and write their positions into doc. Returns what moved and the check of the result.
    A part that has no legal position is left where it was and reported; it is never put somewhere illegal."""
    parts = parts_of(doc)
    by = {p["ref"]: p for p in parts}
    fixed = dict(cons.fixed)
    for p in parts:
        if p["locked"]:
            fixed.setdefault(p["ref"], "locked in the board file")
        if only is not None and p["ref"] not in only:
            fixed.setdefault(p["ref"], "not among the parts asked for")
    pos = {p["ref"]: (p["x"], p["y"], p["rot"] % 360.0) for p in parts}
    start = dict(pos)
    before = hpwl(parts, pos)
    mov = [p for p in parts if p["ref"] not in fixed]
    xs, ys = [q[0] for q in cons.outline], [q[1] for q in cons.outline]
    bx0, by0, bx1, by1 = min(xs), min(ys), max(xs), max(ys)
    cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
    diag = math.hypot(bx1 - bx0, by1 - by0)

    def pads_xy(p, st):
        x, y, r = st
        return [(x + q[0], y + q[1], net) for (l, net) in p["pads"] for q in (model.rot(l, r),)]

    # 1. forces
    for it in range(iterations):
        temp = 1.0 - it / iterations
        cent: dict = {}
        for p in parts:
            for x, y, net in pads_xy(p, pos[p["ref"]]):
                c = cent.setdefault(net, [0.0, 0.0, 0])
                c[0] += x
                c[1] += y
                c[2] += 1
        rects = {p["ref"]: _rect(p, *pos[p["ref"]]) for p in parts}
        new = {}
        for p in mov:
            x, y, r = pos[p["ref"]]
            fx = fy = 0.0
            for px, py, net in pads_xy(p, pos[p["ref"]]):         # a spring to the centroid of the net's other pads
                sx, sy, n = cent[net]
                if n > 1:
                    k = 1.0 / math.sqrt(n - 1)
                    fx += k * ((sx - px) / (n - 1) - px)
                    fy += k * ((sy - py) / (n - 1) - py)
            a = rects[p["ref"]]
            for q in parts:
                if q["ref"] == p["ref"] or not (q["tht"] or p["tht"] or q["side"] == p["side"]):
                    continue
                b = rects[q["ref"]]
                ox, oy = _overlap(a, b, cons.gap + 0.3)
                if ox > 0 and oy > 0:
                    w = 2.5 if q["ref"] in fixed else 1.25
                    if ox < oy:
                        fx += w * ox * (1 if (a[0] + a[2]) >= (b[0] + b[2]) else -1)
                    else:
                        fy += w * oy * (1 if (a[1] + a[3]) >= (b[1] + b[3]) else -1)
            for k in cons.keepouts:
                if k["side"] != "both" and k["side"] != p["side"] and not p["tht"]:
                    continue
                if "circle" in k:
                    (kx, ky), rad = k["circle"]
                    if _rect_circle(a, (kx, ky), rad):
                        dx, dy = (a[0] + a[2]) / 2 - kx, (a[1] + a[3]) / 2 - ky
                        d = math.hypot(dx, dy) or 1.0
                        fx += 2.0 * rad * dx / d
                        fy += 2.0 * rad * dy / d
                elif _rect_hits_poly(a, k["polygon"]):
                    kx = sum(q[0] for q in k["polygon"]) / len(k["polygon"])
                    ky = sum(q[1] for q in k["polygon"]) / len(k["polygon"])
                    dx, dy = (a[0] + a[2]) / 2 - kx, (a[1] + a[3]) / 2 - ky
                    d = math.hypot(dx, dy) or 1.0
                    fx += 2.0 * dx / d
                    fy += 2.0 * dy / d
            m = cons.edge
            if a[0] < bx0 + m:
                fx += 2 * (bx0 + m - a[0])
            if a[2] > bx1 - m:
                fx -= 2 * (a[2] - bx1 + m)
            if a[1] < by0 + m:
                fy += 2 * (by0 + m - a[1])
            if a[3] > by1 - m:
                fy -= 2 * (a[3] - by1 + m)
            if not p["pads"]:
                fx += 0.02 * (cx - x)
                fy += 0.02 * (cy - y)
            lim = max(0.05, 0.08 * diag * temp)
            f = math.hypot(fx, fy)
            s = 0.5 * (lim / f if f * 0.5 > lim else 1.0) if f else 0.0
            if f * 0.5 > lim:
                s = lim / f
            new[p["ref"]] = (x + fx * s, y + fy * s, r)
        pos.update(new)

    # 2. legalise
    placed = [(p["ref"], _rect(p, *pos[p["ref"]]), p["side"], p["tht"]) for p in parts if p["ref"] in fixed]
    failed = []
    rots = (0.0, 90.0, 180.0, 270.0)
    nring = int(diag / step) + 2

    def legal(p, x, y, r):
        return not cons.problems(p, _rect(p, x, y, r), placed)
    for p in sorted(mov, key=lambda p: (-(p["box"][2] - p["box"][0]) * (p["box"][3] - p["box"][1]), p["ref"])):
        x0, y0, r0 = pos[p["ref"]]
        gx, gy = round(x0 / step) * step, round(y0 / step) * step
        cand = [r0] + ([(r0 + d) % 360.0 for d in rots[1:]] if rotate else [])
        found = None
        for ring in range(nring):
            best = None
            for dx in range(-ring, ring + 1):
                for dy in range(-ring, ring + 1):
                    if max(abs(dx), abs(dy)) != ring:
                        continue
                    x, y = gx + dx * step, gy + dy * step
                    if not (bx0 <= x <= bx1 and by0 <= y <= by1):
                        continue
                    for r in cand:
                        if legal(p, x, y, r):
                            d = (math.hypot(x - x0, y - y0), cand.index(r), dx, dy)
                            if best is None or d < best[0]:
                                best = (d, (x, y, r))
                            break
            if best:
                found = best[1]
                break
        if found is None:
            failed.append(p["ref"])
            found = start[p["ref"]]
        pos[p["ref"]] = found
        placed.append((p["ref"], _rect(p, *found), p["side"], p["tht"]))

    # 3. improve: rotations and swaps that shorten the wires and stay legal
    def others(skip):
        return [q for q in placed if q[0] not in skip]

    def setp(ref, st):
        pos[ref] = st
        for i, q in enumerate(placed):
            if q[0] == ref:
                placed[i] = (ref, _rect(by[ref], *st), q[2], q[3])
    good = [p for p in mov if p["ref"] not in failed]
    for _round in range(2):
        changed = False
        cur = hpwl(parts, pos)
        for p in good:
            x, y, r = pos[p["ref"]]
            if rotate:
                for d in rots[1:]:
                    r2 = (r + d) % 360.0
                    if cons.problems(p, _rect(p, x, y, r2), others({p["ref"]})):
                        continue
                    old = pos[p["ref"]]
                    pos[p["ref"]] = (x, y, r2)
                    v = hpwl(parts, pos)
                    if v < cur - 1e-6:
                        cur, changed = v, True
                        setp(p["ref"], (x, y, r2))
                        r = r2
                    else:
                        pos[p["ref"]] = old
            for q in good:
                if q["ref"] <= p["ref"] or q["lib"] != p["lib"] or q["side"] != p["side"]:
                    continue
                a, b = pos[p["ref"]], pos[q["ref"]]
                oth = others({p["ref"], q["ref"]})
                ra, rb = _rect(p, *b), _rect(q, *a)
                if cons.problems(p, ra, oth) or cons.problems(q, rb, oth):
                    continue
                pos[p["ref"]], pos[q["ref"]] = b, a
                v = hpwl(parts, pos)
                if v < cur - 1e-6:
                    cur, changed = v, True
                    setp(p["ref"], b)
                    setp(q["ref"], a)
                else:
                    pos[p["ref"]], pos[q["ref"]] = a, b
        if not changed:
            break

    moved = []
    for p in mov:
        x, y, r = pos[p["ref"]]
        s = start[p["ref"]]
        if abs(x - s[0]) > 1e-6 or abs(y - s[1]) > 1e-6 or abs(r - s[2]) > 1e-6:
            doc.move_footprint(p["ref"], x, y, r)
            moved.append({"ref": p["ref"], "from": [round(s[0], 4), round(s[1], 4), s[2]], "to": [round(x, 4), round(y, 4), r]})
    res = check(doc, cons)
    refs = place_references(doc)                         # the silkscreen: each reference clear of pads and edge
    silk = silk_check(doc)
    return {"by": "Form Studio placement", "moved": moved, "fixed": fixed, "references": refs, "silk": silk,
            "not_placed": [
                {"ref": r, "why": "no position on the board meets every constraint; it was left where it was"} for r in failed],
            "wire_length_mm": {"before": round(before, 3), "after": res["wire_length_mm"]},
            "constraints": cons.describe(), "check": res, "complete": not failed and res["ok"] and silk["ok"]}


# ---- constraints from the enclosure ------------------------------------------------------------------------------------
KEEPOUT_KEYS = ("polygon", "circle", "side", "why")
SIDES = ("top", "bottom", "both")


def check_keepouts(keepouts, where: str = "board_place keepouts") -> list:
    """keepouts read strictly, before any file is opened: [{"polygon": [[x, y], ...] | "circle": [[x, y], r],
    "side": top | bottom | both, "why"}]; a key it does not know, a side, or a shape that is not one of those is
    refused and named."""
    from ..strict import strict_choice, strict_keys, strict_positive
    if keepouts is None:
        return []
    if not isinstance(keepouts, (list, tuple)):
        raise _err(f"{where} is a list of {{polygon | circle, side, why}}.")
    out = []
    for i, k in enumerate(keepouts):
        k = strict_keys(k, KEEPOUT_KEYS, f"{where}[{i}]")
        if ("circle" in k) == ("polygon" in k):
            raise _err(f"{where}[{i}] needs exactly one of polygon or circle.",
                       'polygon: [[x, y], ...] (3 or more points); circle: [[x, y], r], in the board file\'s mm.')
        try:
            if "circle" in k:
                (x, y), r = k["circle"]
                k["circle"] = [[float(x), float(y)], strict_positive(r, f"{where}[{i}].circle radius (mm)")]
            else:
                k["polygon"] = [[float(x), float(y)] for x, y in k["polygon"]]
                if len(k["polygon"]) < 3:
                    raise ValueError
        except (TypeError, ValueError):
            raise _err(f"{where}[{i}]: {'circle is [[x, y], r]' if 'circle' in k else 'polygon is [[x, y], ...], 3 or more points'}.") from None
        k["side"] = strict_choice(k.get("side", "both"), SIDES, f"{where}[{i}].side")
        out.append(k)
    return out


def _err(message: str, hint: str = ""):
    from ..studio import StudioError
    return StudioError(message, hint)


def constraints(doc: Pcb, board: dict | None = None, layout: dict | None = None, values: dict | None = None,
                fixed: dict | None = None, keepouts: list | None = None, max_height: float | None = None,
                gap: float | None = None) -> Constraints:
    """The constraints of a board, and of its enclosure when there is one.

    board: the board model (form/board/model.py) for its connectors and mounting holes. layout and values: the
    enclosure's board_layout() and parameter values (the room under the lid, the lip, the standoffs). fixed: {ref:
    why} from the caller. keepouts: [{"polygon": [[x, y], ...] or "circle": [[x, y], r], "side", "why"}] in the
    board file's coordinates. max_height: the room over the board when there is no enclosure to measure. gap: the
    room between two courtyards on one side (mm; default GAP, assumed). A fixed ref the board does not have is
    refused and named."""
    keepouts = check_keepouts(keepouts)
    refs = {p["ref"] for p in parts_of(doc)}
    for ref in fixed or {}:
        if str(ref) not in refs:
            import difflib
            near = difflib.get_close_matches(str(ref), sorted(refs), n=3, cutoff=0.4)
            raise _err(f"board_place fixed: the board has no part “{ref}”.",
                       ("Nearest: " + ", ".join(near) + ". " if near else "") + "Parts: " + ", ".join(sorted(refs)) + ".")
    outline, cutouts, notes = doc.edges()
    c = Constraints(outline, cutouts)
    # a courtyard at least the board's copper-to-edge clearance inside the edge, so the pads in it are too
    c.edge = max(EDGE, float(doc.rules.board.get("min_copper_edge_clearance") or 0.0))
    if gap is not None:
        from ..strict import strict_positive
        c.gap = strict_positive(gap, "board_place gap (mm between courtyards)", allow_zero=True)
        c.gap_from = "given by the caller"
    c.notes += notes
    origin = doc.frame_origin()
    F = lambda p: doc.from_frame(p, origin)
    for z in doc.keepouts():
        sides = {"F.Cu": "top", "B.Cu": "bottom"}
        s = {sides[x] for x in z["layers"] if x in sides}
        side = "both" if len(s) != 1 else next(iter(s))
        if z["keepout"].get("footprints") == "not_allowed":
            c.keepouts.append({"polygon": z["polygon"], "side": side,
                               "why": f"the board's keep-out area “{z['name'] or 'unnamed'}” forbids footprints"})
        elif z["keepout"].get("tracks") == "not_allowed" and s:
            # footprints allowed, tracks not: a pad placed there could never be wired on that side (KiCad's DRC then
            # reports it unconnected), so the placer keeps parts out of it too
            c.keepouts.append({"polygon": z["polygon"], "side": side,
                               "why": f"the board's keep-out area “{z['name'] or 'unnamed'}” forbids tracks: a pad "
                                      "there could not be connected"})
    if board:
        for k in board.get("connectors") or []:
            if k["side"] != "up":
                c.fixed[k["ref"]] = (f"it mates through the {k['side_name']} wall" +
                                     (": the enclosure's opening is cut for it there" if layout else ""))
        from .model import SIDE_NAMES, faces
        for f in faces(board, board.get("face_overrides")):
            if f["looks"] in SIDE_NAMES and f["looks"] != "up" and f["ref"] not in c.fixed:
                c.fixed[f["ref"]] = (f"it looks out through the {SIDE_NAMES[f['looks']]} wall (a {f['label']})" +
                                     (": the enclosure's window is cut for it there" if layout else ""))
        for h in board.get("mounting_holes") or []:
            try:
                from .. import parts as std
                head_d = float(std.head_dims(h["screw"], "pan")[0])
            except Exception:                            # noqa: BLE001 - the tables are optional here
                head_d = None
            sd = (values or {}).get("standoff_d")
            top_r = (head_d / 2 + 0.5) if head_d else h["d"] / 2 + 1.5
            if sd and (layout or {}).get("lid_fix") == "screws":     # the lid's post comes down onto the board there
                top_r = max(top_r, sd / 2 + 0.3)
            c.keepouts.append({"circle": (F((h["x"], h["y"])), top_r), "side": "top",
                               "why": f"the head of the {h['screw']} screw in {h['ref'] or 'a mounting hole'} and its driver (" +
                                      ("head diameter from the tables + 0.5 mm" if head_d else "hole radius + 1.5 mm, assumed") + ")"})
            c.keepouts.append({"circle": (F((h["x"], h["y"])), (sd / 2 + 0.3) if sd else h["d"] / 2 + 1.5), "side": "bottom",
                               "why": f"the standoff under {h['ref'] or 'a mounting hole'} (" +
                                      ("its diameter + 0.3 mm" if sd else "hole radius + 1.5 mm, assumed") + ")"})
    if layout and values:
        top = layout["H"] - layout["board_top"]
        c.max_h["top"] = round(top, 4)
        c.max_h_from["top"] = "from the board's top to the underside of the lid"
        thick = layout["board_top"] - layout["board_z"]
        del thick
        bottom = layout["board_z"] - values.get("floor", 0.0)
        c.max_h["bottom"] = round(bottom, 4)
        c.max_h_from["bottom"] = "from the board's underside to the enclosure's floor"
        lip_h = values.get("lip_h", 0.0)
        cav = layout.get("cavity")
        if lip_h and cav and len(cav) >= 4:
            band = values.get("lip_clearance", 0.25) + values.get("lip_wall", 1.6)
            x0, y0, x1, y1 = cav[:4]
            for a in ((x0, y0, x1, y0 + band), (x0, y1 - band, x1, y1), (x0, y0, x0 + band, y1), (x1 - band, y0, x1, y1)):
                c.zones.append({"polygon": [F((a[0], a[1])), F((a[2], a[1])), F((a[2], a[3])), F((a[0], a[3]))],
                                "side": "top", "max_h": round(top - lip_h, 4), "why": "under the lid's lip, along the walls"})
    elif max_height is not None:
        c.max_h["top"] = float(max_height)
        c.max_h_from["top"] = "given by the caller"
    else:
        c.notes.append("No enclosure to measure: part heights are not checked. Give max_height, or place in a design "
                       "that has the board's enclosure.")
    for ref, why in (fixed or {}).items():
        c.fixed[str(ref)] = str(why) or "fixed by the caller"
    for k in keepouts or []:
        side = k.get("side", "both")
        if "circle" in k:
            c.keepouts.append({"circle": (tuple(k["circle"][0]), float(k["circle"][1])), "side": side, "why": k.get("why", "given by the caller")})
        elif "polygon" in k:
            c.keepouts.append({"polygon": [tuple(p) for p in k["polygon"]], "side": side, "why": k.get("why", "given by the caller")})
    return c


# ---- the silkscreen: references clear of the pads, of each other and of the edge ---------------------------------------
# KiCad's DRC flags silkscreen over exposed copper (silk_over_copper), silkscreen over silkscreen (silk_overlap) and
# silkscreen at the board edge (silk_edge_clearance). A placement that packs parts at their courtyards puts each
# part's reference over its neighbour's pads: on a small board that was most of the findings KiCad gave. The
# reference of each part is moved to the nearest free spot around its courtyard; one that has no room anywhere goes to
# the fab layer, said so, never left over a pad.
SILK_CLEARANCE = 0.15      # mm from silkscreen to exposed copper (a fab's usual minimum; KiCad's default rule is 0)
SILK_EDGE = 0.5            # mm from silkscreen to the board edge (assumed: KiCad's default copper-to-edge clearance)
SILK_GAP = 0.2             # mm between two references, and between a reference and its own courtyard
TEXT_SIZE = 1.0            # mm: the size a moved reference is written at (KiCad's own footprints use 1 mm)
TEXT_SIZE_MIN = 0.8        # mm: the smallest a reference is made to fit (KiCad's default minimum text height)
TEXT_THICK = 0.15          # mm stroke
CHAR_W = 0.9               # a stroke-font character's advance over its height (KiCad's font is about 0.8-0.9)


def _ref_text(f: dict):
    """The footprint's Reference text node when it is shown on the silkscreen, else None."""
    from .sexpr import atoms, first, head, value
    for c in f["node"][1:]:
        if not isinstance(c, list):
            continue
        h = head(c)
        a = atoms(c)
        if not ((h == "property" and a and str(a[0]) == "Reference") or (h == "fp_text" and a and str(a[0]) == "reference")):
            continue
        if not str(value(c, "layer") or "").endswith(".SilkS"):
            return None
        if any(str(x) == "hide" for x in a) or str(value(c, "hide") or "") == "yes":
            return None
        eff = first(c, "effects")
        if eff is not None and (any(str(x) == "hide" for x in atoms(eff)) or str(value(eff, "hide") or "") == "yes"):
            return None
        return c
    return None


def _text_box(f: dict, node) -> tuple | None:
    """The reference's box on the board (x0, y0, x1, y1), its size and its absolute angle, or None."""
    from .sexpr import atoms, first, num, value
    at = first(node, "at")
    aa = atoms(at) if at is not None else []
    if len(aa) < 2:
        return None
    lx, ly = num(aa[0], 0.0), num(aa[1], 0.0)
    ang = num(aa[2], 0.0) if len(aa) >= 3 else 0.0
    h = w = 1.27                                        # KiCad's size for a text that states none
    t = TEXT_THICK
    eff = first(node, "effects")
    font = first(eff, "font") if eff is not None else None
    if font is not None:
        sz = [num(x) for x in atoms(first(font, "size") or [])]
        if len(sz) >= 2 and sz[0] and sz[1]:
            h, w = sz[0], sz[1]
        t = num(value(font, "thickness"), t) or t
    text = str(f["ref"])
    q = model.rot((lx, ly), f["rot"])
    cx, cy = f["x"] + q[0], f["y"] + q[1]
    W, H = len(text) * CHAR_W * w + t, h + t
    if round(ang / 90.0) % 2:
        W, H = H, W
    return (cx - W / 2, cy - H / 2, cx + W / 2, cy + H / 2), (h, w, t), ang


def _pad_boxes(doc: Pcb, grow: float) -> list:
    """Every pad's copper as a box on the board (rotated pads by their bounding box), grown by `grow`: the copper a
    silkscreen must stay off (pads are where the solder mask is open)."""
    out = []
    for f in doc.footprints():
        for p in f["pads"]:
            if p["kind"] == "np_thru_hole" and not p.get("w"):
                continue
            w, h = p["w"], p["h"]
            a = math.radians(p.get("angle") or 0.0)
            hw = abs(w / 2 * math.cos(a)) + abs(h / 2 * math.sin(a))
            hh = abs(w / 2 * math.sin(a)) + abs(h / 2 * math.cos(a))
            out.append((f["ref"], (p["x"] - hw - grow, p["y"] - hh - grow, p["x"] + hw + grow, p["y"] + hh + grow)))
    return out


def _hits(a, b) -> bool:
    return a[0] < b[2] - 1e-9 and b[0] < a[2] - 1e-9 and a[1] < b[3] - 1e-9 and b[1] < a[3] - 1e-9


def silk_check(doc: Pcb, edge: float = SILK_EDGE, clearance: float = SILK_CLEARANCE) -> dict:
    """The references on the silkscreen measured as KiCad's DRC would flag them: over a pad (silk_over_copper), over
    another reference (silk_overlap), outside the board or nearer its edge than `edge` (silk_edge_clearance).
    Computed on text boxes (the stroke font's extent estimated from its size), so it can only report too much."""
    outline, cutouts, _notes = doc.edges()
    pads = _pad_boxes(doc, clearance)
    rows, boxes = [], []
    for f in doc.footprints():
        node = _ref_text(f)
        tb = _text_box(f, node) if node is not None else None
        if tb is None:
            continue
        box = tb[0]
        boxes.append((f["ref"], box))
        over = sorted({r for r, b in pads if _hits(box, b)})
        if over:
            rows.append({"type": "silk_over_copper", "ref": f["ref"],
                         "text": f"the reference of {f['ref']} is over the pads of {', '.join(over)} (or within "
                                 f"{clearance:g} mm of them)"})
        if outline and not _rect_in_poly(box, outline, edge):
            rows.append({"type": "silk_edge_clearance", "ref": f["ref"],
                         "text": f"the reference of {f['ref']} is not {edge:g} mm inside the board edge"})
        elif any(_rect_hits_poly(box, c) for c in cutouts):
            rows.append({"type": "silk_edge_clearance", "ref": f["ref"], "text": f"the reference of {f['ref']} is over a cut-out"})
    for i, (ra, a) in enumerate(boxes):
        for rb, b in boxes[i + 1:]:
            if _hits(a, b):
                rows.append({"type": "silk_overlap", "ref": ra, "with": rb,
                             "text": f"the references of {ra} and {rb} overlap"})
    return {"by": "Form Studio silkscreen check (KiCad's silk_over_copper, silk_overlap, silk_edge_clearance)",
            "evidence": "computed (text boxes from the font size; the stroke font's real outline is smaller)",
            "rows": rows, "ok": not rows, "references": len(boxes),
            "rules": {"silk_to_pad_mm": clearance, "silk_to_edge_mm": edge}}


def _set_ref(f: dict, node, cx: float, cy: float, size: float | None, layer: str | None = None) -> None:
    """Write the reference at (cx, cy) on the board, upright, at `size` (mm), and optionally on another layer."""
    from .pcb import _q
    from .sexpr import Sym, first, head, sym
    q = model.rot((cx - f["x"], cy - f["y"]), -f["rot"])
    at = first(node, "at")
    at[1:] = [sym(_q(q[0])), sym(_q(q[1]))]            # absolute angle 0: the text reads left to right
    if layer:
        for c in node[1:]:
            if isinstance(c, list) and head(c) == "layer":
                c[1:] = [layer]
    if size is not None:
        eff = first(node, "effects")
        if eff is None:
            eff = [Sym("effects")]
            node.append(eff)
        font = first(eff, "font")
        if font is None:
            font = [Sym("font")]
            eff.insert(1, font)
        font[1:] = [[Sym("size"), sym(size), sym(size)], [Sym("thickness"), sym(TEXT_THICK)]] + \
            [c for c in font[1:] if isinstance(c, list) and head(c) not in ("size", "thickness")]


def place_references(doc: Pcb, edge: float = SILK_EDGE, clearance: float = SILK_CLEARANCE) -> dict:
    """Move every reference the silkscreen check flags to the nearest free spot around its own courtyard: off every
    pad by `clearance`, off every other reference, inside the board edge by `edge`; first clear of the other parts'
    courtyards too, then over them (silkscreen over a part's body is allowed), then smaller (down to TEXT_SIZE_MIN).
    A reference with no room anywhere is put on the fab layer and listed. References already clear are not touched."""
    outline, cutouts, _n = doc.edges()
    flagged = {r["ref"] for r in silk_check(doc, edge, clearance)["rows"]}
    if not flagged:
        return {"moved": [], "to_fab": []}
    pads = [b for _r, b in _pad_boxes(doc, clearance)]
    fps = {f["ref"]: f for f in doc.footprints()}
    courts = {r: _rect(dict(box=f["box"]), f["x"], f["y"], f["rot"]) for r, f in fps.items() if f["box"]}
    kept = []                                           # boxes of references that stay where they are
    for r, f in fps.items():
        node = _ref_text(f)
        tb = _text_box(f, node) if node is not None and r not in flagged else None
        if tb is not None:
            kept.append(tb[0])
    moved, to_fab = [], []

    def free(box, own, soft):
        if outline and not _rect_in_poly(box, outline, edge):
            return False
        if any(_rect_hits_poly(box, c) for c in cutouts):
            return False
        if any(_hits(box, b) for b in pads) or any(_hits(box, (b[0] - SILK_GAP, b[1] - SILK_GAP, b[2] + SILK_GAP, b[3] + SILK_GAP))
                                                     for b in kept):
            return False
        return not soft or not any(_hits(box, c) for r2, c in courts.items() if r2 != own)

    for ref in sorted(flagged):
        f = fps[ref]
        node = _ref_text(f)
        tb = _text_box(f, node) if node is not None else None
        if tb is None:
            continue
        rc = courts.get(ref) or tb[0]
        spot = None
        for size in (TEXT_SIZE, 0.9, TEXT_SIZE_MIN):
            W, H = len(ref) * CHAR_W * size + TEXT_THICK, size + TEXT_THICK
            cx, cy = (rc[0] + rc[2]) / 2, (rc[1] + rc[3]) / 2
            g = SILK_GAP
            base = [(cx, rc[1] - g - H / 2), (cx, rc[3] + g + H / 2), (rc[0] - g - W / 2, cy), (rc[2] + g + W / 2, cy),
                    (rc[0] - g - W / 2, rc[1] - g - H / 2), (rc[2] + g + W / 2, rc[1] - g - H / 2),
                    (rc[0] - g - W / 2, rc[3] + g + H / 2), (rc[2] + g + W / 2, rc[3] + g + H / 2)]
            cands = list(base)
            for k in range(1, 9):                       # then further out, 0.5 mm at a time, in the same directions
                s = 0.5 * k
                cands += [(x + s * sx, y + s * sy) for (x, y), (sx, sy) in zip(base, (
                    (0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (1, -1), (-1, 1), (1, 1)))]
            for soft in (True, False):
                for x, y in cands:
                    box = (x - W / 2, y - H / 2, x + W / 2, y + H / 2)
                    if free(box, ref, soft):
                        spot = (x, y, size, box)
                        break
                if spot:
                    break
            if spot:
                break
        if spot is None:
            layer = "B.Fab" if f["side"] == "bottom" else "F.Fab"
            b = tb[0]
            _set_ref(f, node, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, None, layer=layer)
            to_fab.append({"ref": ref, "why": "no room on the silkscreen clear of the pads, the other references and the "
                                              "edge; the reference is on the fab layer (assembly drawing) instead"})
            continue
        x, y, size, box = spot
        _set_ref(f, node, x, y, size if abs(size - tb[1][0]) > 1e-9 or abs(size - tb[1][1]) > 1e-9 else None)
        kept.append(box)
        moved.append({"ref": ref, "to": [round(x, 4), round(y, 4)], "size_mm": size})
    doc._fps = None
    return {"moved": moved, "to_fab": to_fab}
