"""The board against its enclosure, measured on the solids (kernel worker only; OCCT is imported inside the ops).

op_board_fit    the head revision's solids, put together by its assembly() in the frame of the part that holds the
                board (board_layout()), and the board as it is now in the project, held to the design's fit
                contract (FIT, form/board/skeleton.py): board to wall clearance, what holds the board (standoffs,
                pins, slots or a ledge), each connector's plug envelope swept out through the wall, every part the
                person sees, presses or plugs in reached the way the contract says (an opening over it, a window in
                line with it, a post within reach of a button), each part against the enclosure, and the
                screwdriver's way down to each board screw. Works on any enclosure the agent writes; every number is
                computed on the B-rep; a part with no height is "not checked", never a pass.
op_board_step   a board STEP (KiCad's own export): the board's slab and each component's height by the solids over
                its courtyard; also writes the STEP moved into the enclosure's frame for drawing beside the design.
op_board_model  a simple board STEP from the board model (slab and part boxes of known height), for the drawing
                when no board STEP was given.
"""
from __future__ import annotations

import math

from .skeleton import MIN_GAP, PRESS_MAX

DUST = 1e-3            # mm3: below this an overlap is numerical noise
LID_SWEEP = 30.0       # mm a plug envelope is swept out from the connector's face


def _poly_face(pts):
    from build123d import Face, Polyline
    w = Polyline(*[(x, y, 0) for x, y in pts], close=True)
    from build123d import Wire
    return Face(Wire(w.edges()))


def board_solid(board: dict, z0: float):
    """The board's slab: its outline with its holes and cut-outs, board thickness, bottom at z0."""
    from build123d import Circle, Pos, extrude
    t = board["thickness"]["value"]
    f = _poly_face(board["outline"])
    s = Pos(0, 0, z0) * extrude(f, amount=t)
    for h in board["holes"]:
        if h["d"] >= 0.8:
            s = s - Pos(h["x"], h["y"], z0 - 0.1) * extrude(Circle(h["d"] / 2), amount=t + 0.2)
    for c in board["cutouts"]:
        s = s - Pos(0, 0, z0 - 0.1) * extrude(_poly_face(c), amount=t + 0.2)
    return s


def part_solid(c: dict, zb: float, zt: float):
    from build123d import Pos, extrude
    h = (c.get("height") or {}).get("value")
    if not h:
        return None
    z = zt if c["side"] == "top" else zb - h
    return Pos(0, 0, z) * extrude(_poly_face(c["outline"]), amount=h)


def _vol(a, b) -> float:
    try:
        i = a & b
        return float(i.volume) if i is not None and i.solids() else 0.0
    except Exception:                                    # noqa: BLE001
        return float("nan")


def _gap(a, b) -> float:
    try:
        return float(a.distance_to(b))
    except Exception:                                    # noqa: BLE001
        return float("nan")


def _assembled(model, lay):
    """The design's solids put together (its assembly()), in the frame of the part that holds the board
    (board_layout()["board_part"], else "box", else the first part): (holder, the others, the holder's id). A design
    with one solid, or without assembly(), is taken as it is built."""
    from build123d import Compound
    from .. import assembly as asm
    a = asm.get(model)
    if a and a.get("error"):
        raise ValueError(f"The design's assembly cannot be put together: {a['error']}")
    if a and a.get("placed"):
        ids = [p.id for p in a["spec"].parts]
        hid = lay.get("board_part") or ("box" if "box" in ids else ids[0])
        if hid not in ids:
            raise ValueError(f"board_layout() names board_part “{hid}”, which assembly() does not have "
                             f"({', '.join(ids)}).")
        k = ids.index(hid)
        inv = a["locs"][k].inverse()
        placed = [inv * s for s in a["placed"]]
        return placed[k], [s for i, s in enumerate(placed) if i != k], hid
    return Compound(list(model["shape"].solids())), [], ""


def _rod(x, y, z0, h, w=0.4):
    from build123d import Align, Box, Pos
    return Pos(x, y, z0) * Box(w, w, h, align=(Align.CENTER, Align.CENTER, Align.MIN))


def _lowest(shape) -> float | None:
    try:
        bb = shape.bounding_box()
        return float(bb.min.Z)
    except Exception:                                    # noqa: BLE001
        return None


def _core(f: dict):
    """The part of a face that must stay open (x, y half-sizes, or a radius), from the face model: a light's body, a
    knob's shaft, the middle of a display or sensor."""
    s = f.get("size")
    if f["kind"] == "encoder":
        return ("r", max(0.5, (float(s) - 1.0) / 2))                      # the 6 mm shaft itself
    if isinstance(s, (int, float)) and s:
        return ("r", max(0.5, 0.8 * (float(s) - 0.4) / 2))
    (x0, y0), (x1, y1) = f["bbox"]
    k = 0.7 if f["kind"] == "display" else 0.6
    return ("box", max(0.5, k * (x1 - x0) / 2), max(0.5, k * (y1 - y0) / 2))


def op_board_fit(key, recipe_id, values, board, tol=0.05):
    from build123d import Align, Box, Compound, Cylinder, Pos, Vector
    from ..kernel import _get_near, resolve
    from .. import parts
    from .model import SIDES, faces
    from .skeleton import fit_defaults, default_how
    model = _get_near(key, recipe_id, values, tol)
    recipe = resolve(recipe_id)
    v = recipe.validate(values)
    if not hasattr(recipe, "board_layout"):
        raise ValueError("This design does not say where the board sits (it has no board_layout()): start from the "
                         "skeleton board_import returns, or add board_layout() to the design.")
    lay = recipe.board_layout(v)
    fit_c = {**fit_defaults(board), **((recipe.fit_contract(v) if hasattr(recipe, "fit_contract") else None) or {})}
    how = {**fit_defaults(board)["faces"], **(fit_c.get("faces") or {})}
    min_gap = float(fit_c.get("min_gap", MIN_GAP))
    holder, others, hid = _assembled(model, lay)
    both = Compound(list(holder.solids()) + [s for o in others for s in o.solids()])
    cover = Compound([s for o in others for s in o.solids()]) if others else both
    zb = float(lay["board_z"])
    zt = zb + board["thickness"]["value"]
    bb = both.bounding_box()
    rows = []

    # 1. the board against the walls and everything else
    slab = board_solid(board, zb)
    over = _vol(slab, both)
    band = both & (Pos(0, 0, zb + 0.05) * Box(1e4, 1e4, max(zt - zb - 0.05, 0.05), align=(Align.CENTER, Align.CENTER, Align.MIN)))
    gap = _gap(slab, band) if band is not None and band.solids() else float("inf")
    st = "FAIL" if over > DUST else "WARN" if gap < min_gap else "PASS"
    rows.append({"id": "board.walls", "label": "Board to enclosure", "status": st,
                 "value": f"{gap:.2f} mm" if gap != float("inf") else "no wall at the board's height",
                 "measured": {"min_gap_mm": round(gap, 4) if gap != float("inf") else None, "overlap_mm3": round(over, 4)},
                 "detail": (f"The board runs into the enclosure: {over:.3f} mm³ of overlap." if over > DUST else
                            f"Smallest gap between the board's edge and a wall: {gap:.2f} mm."),
                 "evidence": "computed (B-rep distance and boolean)"})

    # 2. what holds the board
    sd = float(v.get("standoff_d", 0) or 0)
    support = fit_c.get("support") or ("standoffs" if board["mounting_holes"] else "ledge")
    if support in ("standoffs", "pins"):
        for h in board["mounting_holes"]:
            r = h["d"] / 2 + min(0.6, max(0.2, (sd / 2 - h["d"] / 2) / 2)) if sd else h["d"] / 2 + 0.5
            try:                                            # outside the insert's pocket, which can be wider than the hole
                pr = parts.heat_insert_pocket(h["screw"])["hole_d"] / 2
                if sd:
                    r = max(r, min(pr + 0.3, (pr + sd / 2) / 2))
            except Exception:                               # noqa: BLE001
                pass
            under = both.is_inside(Vector(h["x"] + r, h["y"], zb - 0.3))
            flush = not both.is_inside(Vector(h["x"] + r, h["y"], zb + 0.1))
            if support == "pins":
                held = both.is_inside(Vector(h["x"], h["y"], zb + board["thickness"]["value"] / 2))
                checks = (("no material under the hole's ring", not under), ("material in the board where the "
                          "hole's ring is", not flush), ("no pin up through the hole", not held))
            else:
                pocket = not both.is_inside(Vector(h["x"], h["y"], zb - 1.0))
                checks = (("no material under the hole's ring", not under), ("material above the board's underside",
                          not flush), ("no screw pocket under the hole", not pocket))
            why = [w for w, bad in checks if bad]
            ok = not why
            rows.append({"id": f"board.standoff.{h['ref'] or len(rows)}", "label": f"Standoff under {h['ref'] or 'hole'} ({h['screw']})",
                         "status": "PASS" if ok else "FAIL", "value": "on the hole" if ok else "; ".join(why),
                         "at": [round(h["x"], 3), round(h["y"], 3)],
                         "detail": (f"Material meets the board's underside at z = {zb:.2f} mm around the Ø{h['d']:g} hole"
                                    + (", a pin comes up through it." if support == "pins" else ", with a pocket for the screw "
                                       "or insert under it.") if ok else
                                    f"At the hole ({h['x']:.2f}, {h['y']:.2f}): " + "; ".join(why) + "."),
                         "evidence": "computed (B-rep point tests)"})
    else:
        pts, sides = 0, set()
        (x0, y0, x1, y1) = (min(p[0] for p in board["outline"]), min(p[1] for p in board["outline"]),
                            max(p[0] for p in board["outline"]), max(p[1] for p in board["outline"]))
        for side, samples in (("-y", [(x0 + (x1 - x0) * t, y0 + 0.5) for t in (0.2, 0.5, 0.8)]),
                              ("+y", [(x0 + (x1 - x0) * t, y1 - 0.5) for t in (0.2, 0.5, 0.8)]),
                              ("-x", [(x0 + 0.5, y0 + (y1 - y0) * t) for t in (0.2, 0.5, 0.8)]),
                              ("+x", [(x1 - 0.5, y0 + (y1 - y0) * t) for t in (0.2, 0.5, 0.8)])):
            for x, y in samples:
                if both.is_inside(Vector(x, y, zb - 0.15)):
                    pts += 1
                    sides.add(side)
        ok = len(sides) >= 2
        rows.append({"id": "board.support", "label": f"Board held ({support})", "status": "PASS" if ok else "FAIL",
                     "value": f"rests on {len(sides)} sides" if sides else "nothing under its edge",
                     "measured": {"points": pts, "sides": sorted(sides)},
                     "detail": f"Material just under the board's edge (0.15 mm below, 0.5 mm in) at {pts} of 12 points, on "
                               f"the {', '.join(sorted(sides)) or 'no'} sides.",
                     "evidence": "computed (B-rep point tests)"})

    def sweep(side, face, u, zc, w, ph):
        if side in ("-y", "+y"):
            sgn = -1 if side == "-y" else 1
            return Pos(u, face + sgn * LID_SWEEP / 2, zc) * Box(w, LID_SWEEP, ph)
        sgn = -1 if side == "-x" else 1
        return Pos(face + sgn * LID_SWEEP / 2, u, zc) * Box(LID_SWEEP, w, ph)

    def sweep_round(side, face, u, zc, d):
        from build123d import Rot
        c = Cylinder(d / 2, LID_SWEEP)
        if side in ("-y", "+y"):
            sgn = -1 if side == "-y" else 1
            return Pos(u, face + sgn * LID_SWEEP / 2, zc) * Rot(90, 0, 0) * c
        sgn = -1 if side == "-x" else 1
        return Pos(face + sgn * LID_SWEEP / 2, u, zc) * Rot(0, 90, 0) * c

    def reach_of(side, face):
        lim = {"-y": bb.min.Y, "+y": bb.max.Y, "-x": bb.min.X, "+x": bb.max.X}[side]
        return round(abs(float(lim) - face), 3)

    # 3. connectors: the plug's envelope swept out from the connector's face through the wall
    for k in board["connectors"]:
        if k["side"] == "up":
            rows.append({"id": f"board.connector.{k['ref']}", "label": f"{k['ref']} plug", "status": "INFO",
                         "value": "mates from above", "detail": f"{k['ref']} {k['side_from']}; checked as a face from above.",
                         "evidence": "computed (courtyard to edge distance)"})
            continue
        hgt = (k.get("height") or {}).get("value")
        pl = k["plug"]
        if hgt is None or pl.get("h") is None:
            rows.append({"id": f"board.connector.{k['ref']}", "label": f"{k['ref']} plug", "status": "NOT CHECKED",
                         "value": "height unknown",
                         "detail": f"{k['ref']} has no height in the board file: give it (heights={{\"{k['ref']}\": mm}}) or a board STEP.",
                         "evidence": "not checked"})
            continue
        zc = (zt + hgt / 2) if k["board_side"] == "top" else (zb - hgt / 2)
        w, ph, u, f = pl["w"], pl["h"], k["centre_u"], k["face"]
        ov = _vol(sweep(k["side"], f, u, zc, w, ph), both)
        reach = reach_of(k["side"], f)
        measured = {"overlap_mm3": round(ov, 4), "plug_mm": [w, ph], "face_to_outside_mm": reach,
                    "at": {"side": k["side"], "u": round(u, 3), "z": round(zc, 3)}}
        cav, out = lay.get("cavity"), lay.get("outer")
        if cav and out:                                  # the opening itself, in the middle of the wall
            pc = float(v.get("port_clearance", 0.35) or 0)
            i = {"-y": 1, "+y": 3, "-x": 0, "+x": 2}[k["side"]]
            mid = (out[i] + cav[i]) / 2
            side_off = w / 2 + pc + 0.6
            pt = (lambda a, b: Vector(a, mid, b)) if k["side"] in ("-y", "+y") else (lambda a, b: Vector(mid, a, b))
            measured["opening"] = {"centre_open": not both.is_inside(pt(u, zc)),
                                   "wall_beside": [bool(both.is_inside(pt(u - side_off, zc))),
                                                   bool(both.is_inside(pt(u + side_off, zc)))]}
        rows.append({"id": f"board.connector.{k['ref']}", "label": f"{k['ref']} plug through the {k['side_name']} wall",
                     "status": "FAIL" if ov > DUST else "PASS", "value": (f"{ov:.2f} mm³ in the way" if ov > DUST else "clear"),
                     "measured": measured,
                     "detail": (f"A {w:g} × {ph:g} mm plug envelope ({pl['source']}) swept {LID_SWEEP:g} mm out from "
                                f"{k['ref']}'s face " + ("hits the enclosure: the opening does not line up with the connector."
                                                         if ov > DUST else "passes the wall without touching.") +
                                f" The plug must reach {reach:.2f} mm from the outer face to the connector's face."),
                     "evidence": "computed (B-rep boolean of the swept plug envelope)" +
                                 ("" if pl.get("provenance") == "specified" else "; the plug size is assumed")})

    # 4. every part the person sees, presses or plugs in from above: reached the way the contract says
    fs = faces(board, board.get("face_overrides"))
    through = {f["ref"] for f in fs if f["kind"] == "encoder" and f["looks"] == "up"}
    top_z = float(bb.max.Z) + 5.0
    for f in fs:
        word = how.get(f["ref"]) or default_how(f)
        rid, lab = f"board.face.{f['ref']}", f"{f['ref']} ({f['label']})"
        base = {"id": rid, "label": lab, "how": word}
        if word in ("pipe", "covered"):
            rows.append({**base, "status": "INFO", "value": word, "evidence": "not checked (the design says so)",
                         "detail": f"The design says {f['ref']} is " + ("seen through a light pipe it models." if word == "pipe"
                                                                         else "closed on purpose.")})
            continue
        if word == "lid_off":
            rows.append({**base, "status": "INFO", "value": "with the lid off", "evidence": "the contract",
                         "detail": f"{f['ref']} is reached with the enclosure open; no opening is needed for it."})
            continue
        if word == "no_metal" or f["kind"] == "antenna":
            (ax0, ay0), (ax1, ay1) = next((c["bbox"] for c in board["components"] if c["ref"] == f["ref"]),
                                          ((f.get("x", 0), f.get("y", 0)), (f.get("x", 0), f.get("y", 0))))
            dmin = min([math.hypot(max(ax0 - h["x"], 0, h["x"] - ax1), max(ay0 - h["y"], 0, h["y"] - ay1))
                        for h in board["mounting_holes"]] or [float("inf")])
            ok = dmin >= 10.0
            rows.append({**base, "status": "PASS" if ok else "WARN",
                         "value": "no screw within 10 mm" if ok else f"a screw or insert {dmin:.1f} mm away",
                         "measured": {"nearest_hole_mm": None if dmin == float("inf") else round(dmin, 3)},
                         "detail": f"{f['ref']} is a radio module: the nearest mounting hole (where a screw and insert go) is "
                                   + (f"{dmin:.1f} mm from its courtyard." if dmin != float("inf") else "none.")
                                   + " Keep metal (screws, inserts, foil, a metal case) away from its antenna end.",
                         "evidence": "computed in the plane (courtyard to mounting holes)"})
            continue
        if f["looks"] == "inside":
            rows.append({**base, "status": "INFO", "value": "inside", "evidence": "the face model",
                         "detail": f"{f['ref']}: {f['how']}."})
            continue
        if f["board_side"] != "top" and f["looks"] == "up":
            rows.append({**base, "status": "INFO", "value": "under the board", "evidence": "not checked",
                         "detail": f"{f['ref']} is on the board's underside; it is not reached through the top."})
            continue
        h = f.get("height")
        if f["looks"] in SIDES:
            if f.get("z_mid") is None or f.get("h") is None:
                rows.append({**base, "status": "NOT CHECKED", "value": "height unknown", "evidence": "not checked",
                             "detail": f"{f['ref']} has no height: give heights={{\"{f['ref']}\": mm}} or a board STEP."})
                continue
            zc = zt + f["z_mid"]
            w, wh = max(0.8, f["w"] - 0.4), max(0.8, f["h"] - 0.4)
            rnd = f["kind"] == "led" and abs(f["w"] - f["h"]) < 1e-6        # a round LED's body: a round window
            ov = _vol(sweep_round(f["looks"], f["face"], f["u"], zc, w) if rnd else
                      sweep(f["looks"], f["face"], f["u"], zc, w, wh), both)
            rows.append({**base, "status": "FAIL" if ov > DUST else "PASS",
                         "value": f"{ov:.2f} mm³ in the way" if ov > DUST else "clear",
                         "measured": {"overlap_mm3": round(ov, 4), "window_mm": [round(w, 3), round(wh, 3)],
                                      "at": {"side": f["looks"], "u": f["u"], "z": round(zc, 3)}},
                         "detail": f"{f['ref']}'s face ({'Ø' + format(w, '.1f') if rnd else format(w, '.1f') + ' × ' + format(wh, '.1f')} mm) swept {LID_SWEEP:g} mm out through the "
                                   f"{f['looks']} wall " + ("hits the enclosure: there is no window in line with it." if ov > DUST
                                                            else "is clear: the window lines up."),
                         "evidence": "computed (B-rep boolean of the swept face)"})
            continue
        z0 = zt + (h or 0.0) + 0.02
        if f["ref"] in through:
            z0 = zt + min(h or 0.0, 7.0) + 0.02
        if word == "press":
            rod = _rod(f["x"], f["y"], z0, top_z - z0)
            hit = both & rod
            low = _lowest(hit) if hit is not None and hit.solids() else None
            if low is None:
                st, val, det = "PASS", "a hole over it", f"Nothing over {f['ref']}'s actuator: it is pressed through a hole."
            else:
                g = low - z0
                ok = g <= float(fit_c.get("press_max", PRESS_MAX))
                st = "PASS" if ok else "FAIL"
                val = f"{g:.2f} mm to the post" if ok else f"covered {g:.2f} mm over it"
                det = (f"Material {g:.2f} mm over {f['ref']}'s actuator (a post or membrane presses it; whether it flexes "
                       "enough is not checked)." if ok else
                       f"The nearest material over {f['ref']} is {g:.2f} mm above its actuator: nothing reaches it to press it.")
            rows.append({**base, "status": st if h is not None else "NOT CHECKED", "value": val if h is not None else "height unknown",
                         "measured": {"gap_mm": None if low is None else round(low - z0, 3), "at": [f["x"], f["y"]]},
                         "detail": det if h is not None else f"{f['ref']} has no height, so its press gap is not known.",
                         "evidence": "computed (B-rep boolean along its axis)"})
            continue
        if f["kind"] in ("sound", "air"):
            (x0, y0), (x1, y1) = f["bbox"]
            n, clear = 0, 0
            for i in range(5):
                for j in range(5):
                    x, y = x0 + (x1 - x0) * (i + 0.5) / 5, y0 + (y1 - y0) * (j + 0.5) / 5
                    n += 1
                    if _vol(_rod(x, y, z0, top_z - z0, 0.3), both) <= DUST:
                        clear += 1
            rows.append({**base, "status": "PASS" if clear else "FAIL",
                         "value": f"{clear} of {n} straight paths out" if clear else "closed",
                         "measured": {"clear_paths": clear, "paths": n},
                         "detail": f"Straight paths up out of the enclosure over {f['ref']}: {clear} of {n} (a 5 × 5 grid over its "
                                   "courtyard).", "evidence": "computed (B-rep boolean of thin rods)"})
            continue
        c = _core(f)
        col = (Pos(f["x"], f["y"], z0) * Cylinder(c[1], top_z - z0, align=(Align.CENTER, Align.CENTER, Align.MIN))
               if c[0] == "r" else
               Pos(f["x"], f["y"], z0) * Box(2 * c[1], 2 * c[2], top_z - z0, align=(Align.CENTER, Align.CENTER, Align.MIN)))
        ov = _vol(col, both)
        rows.append({**base, "status": ("FAIL" if ov > DUST else "PASS") if h is not None else "NOT CHECKED",
                     "value": (f"{ov:.2f} mm³ over it" if ov > DUST else "open over it") if h is not None else "height unknown",
                     "measured": {"overlap_mm3": round(ov, 4), "core": [round(x, 3) for x in c[1:]], "at": [f["x"], f["y"]]},
                     "detail": (f"A column over {f['ref']}'s " + ("shaft" if f["kind"] == "encoder" else "face") +
                                (f" (Ø{2 * c[1]:.1f} mm)" if c[0] == "r" else f" ({2 * c[1]:.1f} × {2 * c[2]:.1f} mm)") +
                                (" runs into the enclosure: the opening is not over it." if ov > DUST else
                                 " goes straight out: the opening is over it.")) if h is not None else
                               f"{f['ref']} has no height, so where its opening starts is not known.",
                     "evidence": "computed (B-rep boolean of the column over it)"})

    # 5. parts on the board against the enclosure
    unknown = []
    closest = None
    for c in board["components"]:
        s = part_solid(c, zb, zt)
        if s is None:
            unknown.append(c["ref"])
            continue
        if c["ref"] in through:                         # a knob's shaft passes through its hole in the lid
            rows.append({"id": f"board.part.{c['ref']}", "label": f"{c['ref']} through the lid", "status": "INFO",
                         "value": "shaft through the lid", "detail": f"{c['ref']}'s shaft comes up through its hole in the lid; "
                         "its body is under the lid.", "evidence": "computed (its footprint names a knob)"})
            continue
        ov = _vol(s, both)
        g = _gap(s, cover) if c["side"] == "top" else _gap(s, holder)
        if closest is None or g < closest[1]:
            closest = (c["ref"], g)
        if ov > DUST or g < min_gap:
            rows.append({"id": f"board.part.{c['ref']}", "label": f"{c['ref']} against the enclosure",
                         "status": "FAIL" if ov > DUST else "WARN",
                         "value": f"{ov:.2f} mm³ overlap" if ov > DUST else f"{g:.2f} mm",
                         "detail": (f"{c['ref']} ({c['height']['value']:g} mm, {c['height']['source']}) "
                                    + ("runs into the enclosure." if ov > DUST else "nearly touches the enclosure.")),
                         "evidence": "computed (B-rep boolean and distance)"})
    if closest:
        rows.append({"id": "board.headroom", "label": "Tallest parts to the lid", "status": "PASS" if closest[1] >= min_gap else "WARN",
                     "value": f"{closest[1]:.2f} mm", "measured": {"ref": closest[0], "gap_mm": round(closest[1], 4)},
                     "detail": f"The part closest to what covers the board (or, under the board, to the floor) is {closest[0]}: "
                               f"{closest[1]:.2f} mm.", "evidence": "computed (B-rep distance)"})
    if unknown:
        rows.append({"id": "board.heights", "label": "Parts without a height", "status": "NOT CHECKED",
                     "value": f"{len(unknown)} parts", "detail": "Not checked against the lid: " + ", ".join(unknown[:20])
                     + ". Give heights (board_import heights=...) or a board STEP.", "evidence": "not checked"})

    # 6. screw access: a screwdriver straight down to each board screw, before the lid goes on
    access = "lid" if lay.get("lid_fix") == "screws" else (fit_c.get("access") or "above")
    if support not in ("standoffs",):
        access = "none"
    bodies = [(c["ref"], part_solid(c, zb, zt)) for c in board["components"]]
    bodies = [(r, b) for r, b in bodies if b is not None]
    for h in board["mounting_holes"] if access != "none" else []:
        rid, lab = f"board.access.{h['ref'] or 'hole'}", f"Screwdriver to {h['ref'] or 'hole'}"
        if access == "lid":
            rows.append({"id": rid, "label": lab, "status": "PASS", "value": "from the lid's top",
                         "detail": "The screw is driven through the lid, from outside the enclosure.",
                         "evidence": "computed (the screw is in the lid: board_layout() lid_fix = screws)"})
            continue
        if access == "below":
            rows.append({"id": rid, "label": lab, "status": "INFO", "value": "from below",
                         "detail": "The design drives the board's screws from below, through the floor: not checked.",
                         "evidence": "not checked"})
            continue
        try:
            head_d = parts.head_dims(h["screw"], "pan")[0]
        except Exception:                                # noqa: BLE001
            head_d = 2 * float(h["screw"][1:])
        tool = Pos(h["x"], h["y"], zt + 0.6) * Cylinder(head_d / 2 + 0.5, top_z + 60 - zt, align=(Align.CENTER, Align.CENTER, Align.MIN))
        hit = [r for r, b in bodies if _vol(tool, b) > DUST]
        wall = _vol(tool, holder)
        ok = not hit and wall <= DUST
        rows.append({"id": rid, "label": lab, "status": "PASS" if ok else "FAIL",
                     "value": "clear" if ok else ("blocked by " + ", ".join(hit) if hit else "blocked by the " + (hid or "enclosure")),
                     "detail": f"A Ø{head_d + 1:.1f} mm path straight down to the {h['screw']} screw head (head Ø{head_d:g} from "
                               "the screw table + 0.5 mm per side, assumed for the driver), before the cover goes on.",
                     "evidence": "computed (B-rep boolean)"})
    return {"rows": rows, "layout": {"board_z": zb, "board_top": zt, "H": lay.get("H"), "board_part": hid},
            "contract": {k: fit_c[k] for k in ("min_gap", "press_max", "support", "access") if k in fit_c}}


def op_board_step(path, board, z0=0.0, out=None):
    """Heights from a board STEP: the board's slab is found (the flat solid as large as the outline), the file is moved
    so the slab's centre is the board frame's origin and its underside at z0, and each component gets the height of
    the solids standing over (or under) its outline."""
    from build123d import Compound, Pos, export_step, import_step
    shp = import_step(str(path))
    sol = list(shp.solids())
    if not sol:
        raise ValueError("The STEP file has no solids.")
    t = board["thickness"]["value"]
    w, d = board["size"]

    def score(s):
        bb = s.bounding_box()
        return abs(bb.size.X - w) + abs(bb.size.Y - d) + 4 * abs(bb.size.Z - t)
    slab = min(sol, key=score)
    bb = slab.bounding_box()
    if score(slab) > 0.1 * (w + d) + 1.0:
        raise ValueError("No solid in the STEP matches the board's outline and thickness: is it this board's export?")
    dx, dy, dz = -(bb.min.X + bb.max.X) / 2, -(bb.min.Y + bb.max.Y) / 2, z0 - bb.min.Z
    rest = [Pos(dx, dy, dz) * s for s in sol if s is not slab]
    heights = {}
    for c in board["components"]:
        (x0, y0), (x1, y1) = c["bbox"]
        top, bot = None, None
        for s in rest:
            b = s.bounding_box()
            cx, cy = (b.min.X + b.max.X) / 2, (b.min.Y + b.max.Y) / 2
            if x0 - 0.5 <= cx <= x1 + 0.5 and y0 - 0.5 <= cy <= y1 + 0.5:
                if b.max.Z > z0 + t + 0.01:
                    top = max(top or 0.0, b.max.Z - (z0 + t))
                if b.min.Z < z0 - 0.01:
                    bot = max(bot or 0.0, z0 - b.min.Z)
        hh = top if c["side"] == "top" else bot
        if hh:
            heights[c["ref"]] = round(hh, 3)
    if out:
        export_step(Compound([Pos(dx, dy, dz) * slab] + rest), str(out))
    return {"heights": heights, "solids": len(sol), "slab_bbox": [[bb.min.X, bb.min.Y, bb.min.Z], [bb.max.X, bb.max.Y, bb.max.Z]]}


def op_board_model(board, z0, out):
    """A plain board STEP for the drawing: the slab and a box for each part of known height."""
    from build123d import Compound, export_step
    zt = z0 + board["thickness"]["value"]
    items = [board_solid(board, z0)] + [s for s in (part_solid(c, z0, zt) for c in board["components"]) if s is not None]
    export_step(Compound(items), str(out))
    return {"file": str(out), "parts": len(items) - 1}


def _board_view(**kw):
    from .view import op_board_view
    return op_board_view(**kw)


KERNEL_OPS = {"board_fit": op_board_fit, "board_step": op_board_step, "board_model": op_board_model,
              "board_view": _board_view}
