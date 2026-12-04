"""What board_import gives the agent to design an enclosure with: the board's facts and a skeleton, never a shell.

    source(board, name)     the skeleton design source: BOARD, FIT, openings(), extent(), board_layout(), std_parts();
                            no geometry. The agent writes the enclosure for the request (how and where it is mounted,
                            handheld, wall, DIN rail, windshield, desk; its style) as its own features on top.
    contract(board)         the fit contract: one requirement per thing board_check(what="fit") measures on the solids
                            (the board clear, the support under each mounting hole, each plug envelope clear, each
                            part the person uses reachable, parts under the lid), with the numbers it is measured to.
    facts(board)            the board for the reply and the agent: mounting holes with their screw and insert, plug
                            envelopes, faces, keep-outs, heights.
    deltas(old, new)        what moved between the BOARD a design was written for and the board as it is now, per
                            mounting hole, connector opening and face (mm), so a misfit says which and by how much.

The skeleton is a starting point the agent edits like any design; board_place and board_route never rewrite it. The
only generated enclosure is form/board/enclosure.py, behind board_import(starting_point=True), labelled generic.
"""
from __future__ import annotations

import math
import pprint

from . import enclosure, model

PRESS_MAX = 2.0              # mm: a post or membrane this close over a button's actuator presses it
MIN_GAP = 0.2                # mm: the board and its parts clear the enclosure by at least this


def default_how(f: dict) -> str:
    """How a part the person uses is reached unless the design says otherwise (FIT["faces"])."""
    if f["kind"] == "button":
        return "press"
    if f["kind"] == "battery":
        return "lid_off"
    if f["kind"] == "antenna":
        return "no_metal"
    return "open"


def fit_defaults(board: dict) -> dict:
    fs = model.faces(board, board.get("face_overrides"))
    return {"min_gap": MIN_GAP, "press_max": PRESS_MAX,
            "support": "standoffs" if board["mounting_holes"] else "ledge",
            "access": "above",
            "faces": {f["ref"]: default_how(f) for f in fs}}


def contract(board: dict, fit: dict | None = None) -> list:
    """The requirements board_check(what="fit") measures, each with its id (the fit row's id) and its numbers."""
    fit = {**fit_defaults(board), **(fit or {})}
    how = fit["faces"]
    out = [{"id": "board.walls", "text": f"The board ({board['size'][0]:g} × {board['size'][1]:g} × "
                                         f"{board['thickness']['value']:g} mm) clear of the enclosure by at least "
                                         f"{fit['min_gap']:g} mm, and nothing through it."}]
    if fit["support"] == "standoffs":
        for h in board["mounting_holes"]:
            out.append({"id": f"board.standoff.{h['ref'] or 'hole'}", "at": [round(h["x"], 3), round(h["y"], 3)],
                        "text": f"Material under {h['ref'] or 'the hole'} (Ø{h['d']:g}, {h['screw']}) at "
                                f"({h['x']:.2f}, {h['y']:.2f}) up to the board's underside, a pocket for its screw or "
                                "insert under the hole."})
    else:
        out.append({"id": "board.support", "text": f"The board's edge rests on the enclosure ({fit['support']}) on at "
                                                    "least two sides."})
    for k in board["connectors"]:
        if k["side"] == "up":
            continue
        pl = k["plug"]
        h = (k.get("height") or {}).get("value")
        out.append({"id": f"board.connector.{k['ref']}", "side": k["side"], "u": round(k["centre_u"], 3),
                    "face": round(k["face"], 3), "plug": [pl["w"], pl.get("h")],
                    "z_mid_over_board": round(h / 2, 3) if h else None,
                    "text": f"{k['ref']}'s plug ({pl['w']:g} × {pl.get('h') or '?'} mm, {pl.get('provenance', 'assumed')}) "
                            f"swept 30 mm out through the {k['side_name']} wall at u = {k['centre_u']:.2f} mm: clear."})
    for f in model.faces(board, board.get("face_overrides")):
        w = how.get(f["ref"], default_how(f))
        row = {"id": f"board.face.{f['ref']}", "kind": f["kind"], "looks": f["looks"], "how": w}
        if f["looks"] == "up":
            row["at"] = [f["x"], f["y"]]
        elif f["looks"] in model.SIDES:
            row.update(u=f["u"], face=f["face"], z_mid_over_board=f["z_mid"])
        txt = {"open": "an opening straight over it (or through the wall it faces), its whole face clear",
               "press": f"a hole over it, or a post or membrane within {fit['press_max']:g} mm of its actuator",
               "lid_off": "reached with the lid off (listed, not cut)",
               "no_metal": "no screw or insert within 10 mm of it (radio passes plastic, not metal)",
               "pipe": "a light pipe the design models (not checked)",
               "covered": "closed on purpose (not checked: say why in the reply)"}.get(w, w)
        row["text"] = f"{f['ref']} ({f['label']}, looks {f['looks']}): {txt}."
        out.append(row)
    out.append({"id": "board.headroom", "text": "Every part of known height clear of the enclosure; parts without a "
                                                "height are listed as not checked."})
    return out


def _r(x, n=3):
    return None if x is None else round(float(x), n)


def facts(board: dict) -> dict:
    """The board for the agent: what an enclosure for it must respect, in the board frame (mm)."""
    from .. import parts
    holes = []
    for h in board["mounting_holes"]:
        row = {"ref": h["ref"], "at": [round(h["x"], 3), round(h["y"], 3)], "d": h["d"], "screw": h["screw"]}
        try:
            pk = parts.heat_insert_pocket(h["screw"])
            row["insert"] = {"hole_d": float(pk["hole_d"]), "depth": float(pk["depth"]),
                             "boss_min_d": float(pk["boss_min_d"]), "source": "CNC Kitchen heat-set insert (tables)"}
        except Exception:                                    # noqa: BLE001 - no insert of that size in the tables
            pass
        try:
            row["clearance_d"] = float(parts.CLEARANCE[h["screw"]][1])
        except Exception:                                    # noqa: BLE001
            pass
        holes.append(row)
    top = [c for c in board["components"] if c["side"] == "top"]
    bot = [c for c in board["components"] if c["side"] != "top"]
    hmax = lambda cs: max([(c.get("height") or {}).get("value") or 0.0 for c in cs] or [0.0])
    b = enclosure.board_constant(board)
    return {"size_mm": board["size"], "thickness_mm": board["thickness"]["value"],
            "extent_mm": b["parts_box"], "tallest_top_mm": hmax(top), "tallest_bottom_mm": hmax(bot),
            "mounting_holes": holes,
            "plugs": [{"ref": k["ref"], "side": k["side"], "side_name": k["side_name"], "u": _r(k.get("centre_u")),
                       "face": _r(k.get("face")), "plug": k["plug"],
                       "height": (k.get("height") or {}).get("value")} for k in board["connectors"]],
            "keepouts": [{k: z.get(k) for k in ("name", "layers", "keepout", "polygon") if k in z}
                         for z in board.get("keepouts") or []],
            "courtyards_top": [{"ref": c["ref"], "bbox": c["bbox"], "height": (c.get("height") or {}).get("value")}
                               for c in top]}


SKELETON = '''"""@@TITLE@@: the board @@FILE@@ (SHA-256 @@SHA@@...) and what an enclosure for it must respect.

Written by board_import as the start of YOUR enclosure. It holds the board (BOARD), where everything the person sees,
touches or plugs in is (openings()), the mounting holes with their inserts (std_parts()), where the board sits
(board_layout()) and the fit contract (FIT) that board_check(what="fit") measures on your solids. It has no geometry:
design the enclosure for this request (where and how it is mounted: handheld, wall, DIN rail, windshield, desk; how
it opens; its style) as your own features at the end of the class, one feature per operation. Keep BOARD,
board_layout() and FIT (change their numbers and words when your design does it differently); change the rest freely.
"""
import math

from build123d import Align, Axis, Box, Cylinder, Plane, Pos, RectangleRounded, Rot, extrude, fillet  # noqa: F401

from form import catalog, parts, placement  # noqa: F401
from form.featureprog import FeatureDesign, feature  # noqa: F401
from form.recipes.base import Assembly, Part, Param, RecipeError  # noqa: F401

# The board in the board frame (mm; x right, y back, z up from the board's underside; origin at the centre of the
# outline's bounding box), read from its file. Heights are only those the file, a board STEP or the person gave.
# Do not retype it: when the board changes, board_check and board_place give the new constant.
BOARD = @@BOARD@@

# What board_check(what="fit") holds the design to, measured on the solids in the frame of the part that holds the
# board (board_layout()["board_part"]). faces: how each part the person uses is reached; change the word when the
# design does it another way: "open" (an opening straight over it, or through the wall it faces), "press" (a button:
# a hole, or a post or membrane within press_max mm of its actuator), "pipe" (a light pipe you model), "lid_off"
# (reached with the lid off), "no_metal" (a radio: no screw or insert within 10 mm), "covered" (closed on purpose: say
# why). support: "standoffs" (under each mounting hole), "pins" (pins up through the holes), "slots" or "ledge" (the
# board's edge rests on the enclosure). access: where the board's screws are driven from: "above", "below", "lid".
FIT = @@FIT@@

A = (Align.CENTER, Align.CENTER, Align.MIN)


def extent(margin=0.0):
    """[x0, y0, x1, y1]: the board and every part on it (courtyards, overhangs included), plus margin."""
    x0, y0, x1, y1 = BOARD["parts_box"]
    return [x0 - margin, y0 - margin, x1 + margin, y1 + margin]


def openings(board_z, clearance=0.35):
    """Where the enclosure must open, with the board's underside at board_z, as data for your own cuts:
    {"ref", "kind", "dir": "up" | "-x" | "+x" | "-y" | "+y", "at": (x, y, z) the centre of the part's face (a wall
    opening: at the connector's or part's face, z its middle), "size": (w, h) across dir with clearance per side, or
    "d" for a round one, "top": the z of the part's top}. A button's "top" is its actuator, for a post or a membrane.
    Parts under the board and parts of unknown height (no z) are left out; board_check says so."""
    zt = board_z + BOARD["thickness"]
    out = []
    for o in BOARD["openings"]:
        z = zt + o["z_mid"] if o["board_side"] == "top" else board_z - o["z_mid"]
        x, y = (o["u"], o["face"]) if o["side"] in ("-y", "+y") else (o["face"], o["u"])
        out.append({"ref": o["ref"], "kind": "connector", "dir": o["side"], "at": (x, y, z),
                    "size": (o["plug_w"] + 2 * clearance, o["plug_h"] + 2 * clearance)})
    for f in BOARD["faces"]:
        if f["looks"] == "up":
            top = zt + (f["height"] or 0.0)
            r = {"ref": f["ref"], "kind": f["kind"], "dir": "up", "at": (f["x"], f["y"], top), "top": top}
            if isinstance(f["size"], (int, float)) and f["size"]:
                r["d"] = f["size"] + 2 * clearance
            elif isinstance(f["size"], (list, tuple)):
                r["size"] = (f["size"][0] + 2 * clearance, f["size"][1] + 2 * clearance)
            out.append(r)
        else:
            x, y = (f["u"], f["face"]) if f["looks"] in ("-y", "+y") else (f["face"], f["u"])
            out.append({"ref": f["ref"], "kind": f["kind"], "dir": f["looks"], "at": (x, y, zt + f["z_mid"]),
                        "size": (f["w"] + 2 * clearance, f["h"] + 2 * clearance)})
    return out


class Design(FeatureDesign):
    title = @@TITLE_R@@
    summary = "An enclosure for the board @@FILE@@."      # say what yours is: how it mounts, how it opens
    solids = 1                    # how many solids your enclosure makes (a box and a lid: 2, and declare assembly())
    refine = False                # the fit to the board is measured on these exact solids
    params = [
        Param("floor", "Floor", 2.0, 1.0, 6, 0.1, "mm", "form", "shell"),
        Param("standoff_h", "Board over the floor", @@STANDOFF_H@@, 1, 30, 0.5, "mm", "interface", "board",
              "From the floor's top to the board's underside: at least the insert pocket and the parts under the board."),
        Param("standoff_d", "Standoff diameter", @@STANDOFF_D@@, 3, 16, 0.1, "mm", "form", "board"),
        Param("clearance", "Board to wall", 1.0, 0.3, 6, 0.1, "mm", "interface", "board",
              "Gap between the board (and its parts) and the inner walls, each side."),
        Param("headroom", "Space over the tallest part", 2.0, 0, 30, 0.5, "mm", "interface", "board"),
    ]

    def board_layout(self, v):
        """Where the board sits, for board_check, the board drawn in the design and board_place. Keep the keys:
        board_z (the board's underside), board_top, H (the underside of what covers the board), cavity (the inside
        [x0, y0, x1, y1] at the board), board_part (the assembly part the board is fixed in; its own frame is the
        board frame shifted to board_z), lid_fix ("screws" when the board's own screws come through the lid)."""
        zb = v["floor"] + v["standoff_h"]
        zt = zb + BOARD["thickness"]
        return {"board_z": zb, "board_top": zt, "H": zt + BOARD["top_h"] + v["headroom"],
                "cavity": extent(v["clearance"]), "board_part": "box", "lid_fix": "",
                "board_sha256": BOARD["sha256"], "board_origin": BOARD["origin"]}

    def fit_contract(self, v):
        return FIT

    def std_parts(self, v):
        """A heat-set insert in a standoff under each mounting hole, from the parts tables, placed from the values
        (cut them in a feature: body = placement.apply(body, q)). Replace with the fixing your design uses."""
        zb = self.board_layout(v)["board_z"]
        out = []
        for i, h in enumerate(BOARD["holes"]):
            out.append({"id": f"board_insert_{i + 1}", "spec": catalog.resolve({"family": "heat_insert", "size": h["screw"]}),
                        "at": (float(h["x"]), float(h["y"]), float(zb)), "normal": (0.0, 0.0, 1.0),
                        "depth": float(v["standoff_h"] + v["floor"]), "qty": 1, "cut": True, "snap": "given"})
        return out

    def bought(self, v):
        """The inserts (and any screws you add to std_parts) as purchased hardware, for assembly(hardware=...)."""
        return placement.hardware(self.std_parts(v))

    # ---- the enclosure: your features from here, one @feature per operation -----------------------------------------
'''


def source(board: dict, name: str = "") -> str:
    """The skeleton source for this board (no geometry; see the module's docstring)."""
    from .. import parts
    b = enclosure.board_constant(board)
    pockets = [parts.heat_insert_pocket(h["screw"]) for h in b["holes"] if _has_insert(h["screw"])] or \
        [parts.heat_insert_pocket("M3")]
    floor = 2.0
    standoff_h = max(4.0, max(float(p["depth"]) for p in pockets) + 0.8 - floor, (b["bottom_h"] or 0) + 1.0)
    standoff_h = math.ceil(standoff_h * 2) / 2
    standoff_d = math.ceil((max(float(p["boss_min_d"]) for p in pockets) + 0.6) * 10) / 10
    title = name or f"Enclosure for {b['file']}"
    subs = {"@@FILE@@": b["file"], "@@SHA@@": b["sha256"], "@@TITLE@@": title, "@@TITLE_R@@": repr(title),
            "@@BOARD@@": pprint.pformat(b, width=110, sort_dicts=False),
            "@@FIT@@": pprint.pformat(fit_defaults(board), width=110, sort_dicts=False),
            "@@STANDOFF_H@@": repr(standoff_h), "@@STANDOFF_D@@": repr(standoff_d)}
    text = SKELETON
    for k, val in subs.items():
        text = text.replace(k, val)
    return text


def _has_insert(size) -> bool:
    from .. import parts
    try:
        parts.heat_insert_pocket(size)
        return True
    except Exception:                                        # noqa: BLE001
        return False


# ---- what moved -------------------------------------------------------------------------------------------------
def _d(a, b):
    return round(float(b) - float(a), 4)


def deltas(old: dict, new: dict, tol: float = 0.01) -> list:
    """What moved from the BOARD a design was written for (old) to the board as it is now (new), both board
    constants (enclosure.board_constant): per mounting hole, connector opening and face, with the move in mm.
    Each: {"id" (the fit row's id), "ref", "what", "moved": {axis: mm}, "text"}."""
    out = []

    def push(rid, ref, what, mv, extra=""):
        mv = {k: x for k, x in mv.items() if abs(x) > tol}
        if mv or extra:
            out.append({"id": rid, "ref": ref, "what": what, "moved": mv,
                        "text": f"{ref} ({what}) " + (", ".join(f"{k} {x:+.2f} mm" for k, x in mv.items()) if mv else "")
                                + (("; " if mv else "") + extra if extra else "") + "."})
    oh, nh = {h["ref"]: h for h in old.get("holes", [])}, {h["ref"]: h for h in new.get("holes", [])}
    for ref, h in nh.items():
        o = oh.get(ref)
        if o is None:
            push(f"board.standoff.{ref or 'hole'}", ref, "mounting hole", {}, "new since the design was written")
        else:
            push(f"board.standoff.{ref or 'hole'}", ref, "mounting hole", {"x": _d(o["x"], h["x"]), "y": _d(o["y"], h["y"])},
                 "" if o.get("screw") == h.get("screw") else f"screw {o.get('screw')} → {h.get('screw')}")
    for ref in set(oh) - set(nh):
        push(f"board.standoff.{ref or 'hole'}", ref, "mounting hole", {}, "gone since the design was written")
    oo, no = {o["ref"]: o for o in old.get("openings", [])}, {o["ref"]: o for o in new.get("openings", [])}
    for ref, o in no.items():
        p = oo.get(ref)
        if p is None:
            push(f"board.connector.{ref}", ref, "connector", {}, "new since the design was written")
            continue
        if p["side"] != o["side"]:
            push(f"board.connector.{ref}", ref, "connector", {}, f"now mates through {o['side']} (was {p['side']})")
            continue
        along = "x" if o["side"] in ("-y", "+y") else "y"
        across = "y" if along == "x" else "x"
        push(f"board.connector.{ref}", ref, "connector", {along: _d(p["u"], o["u"]), across: _d(p["face"], o["face"]),
                                                         "z": _d(p["z_mid"], o["z_mid"])})
    for ref in set(oo) - set(no):
        push(f"board.connector.{ref}", ref, "connector", {}, "gone since the design was written")
    of, nf = {f["ref"]: f for f in old.get("faces", [])}, {f["ref"]: f for f in new.get("faces", [])}
    for ref, f in nf.items():
        p = of.get(ref)
        what = f.get("kind", "face")
        if p is None:
            push(f"board.face.{ref}", ref, what, {}, "new since the design was written")
            continue
        if p["looks"] != f["looks"]:
            push(f"board.face.{ref}", ref, what, {}, f"now looks {f['looks']} (was {p['looks']})")
            continue
        if f["looks"] == "up":
            push(f"board.face.{ref}", ref, what, {"x": _d(p["x"], f["x"]), "y": _d(p["y"], f["y"])})
        else:
            along = "x" if f["looks"] in ("-y", "+y") else "y"
            across = "y" if along == "x" else "x"
            push(f"board.face.{ref}", ref, what, {along: _d(p["u"], f["u"]), across: _d(p["face"], f["face"]),
                                                  "z": _d(p["z_mid"], f["z_mid"])})
    for ref in set(of) - set(nf):
        push(f"board.face.{ref}", ref, of[ref].get("kind", "face"), {}, "gone since the design was written")
    for k, lab in (("outline_box", "board outline"), ("parts_box", "parts' extent")):
        a, b = old.get(k), new.get(k)
        if a and b and any(abs(x - y) > tol for x, y in zip(a, b)):
            push("board.walls", "board", lab, {"x0": _d(a[0], b[0]), "y0": _d(a[1], b[1]), "x1": _d(a[2], b[2]),
                                               "y1": _d(a[3], b[3])})
    if abs(float(old.get("top_h") or 0) - float(new.get("top_h") or 0)) > tol:
        push("board.headroom", "parts", "tallest part on top", {"z": _d(old.get("top_h") or 0, new.get("top_h") or 0)})
    return out


def constant_edit(src: str | None, old: dict, new: dict) -> dict | None:
    """An edit_design op that puts the board as it is now into the design's BOARD constant, when the constant is
    still written as the skeleton wrote it (the agent applies it; nothing here changes the design)."""
    if not src:
        return None
    a = "BOARD = " + pprint.pformat(old, width=110, sort_dicts=False)
    if src.count(a) != 1:
        return None
    return {"op": "replace", "find": a, "with": "BOARD = " + pprint.pformat(new, width=110, sort_dicts=False)}
