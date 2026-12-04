"""Tools on the stage that write the design: a part or the body placed with the gizmo, a dimension typed on the model.

Placement (the gizmo). Nothing is moved by a transform the design does not know about: the new placement is written
into the design's own source and saved as one revision (form/edits.py, the edit protocol).

  * A part of an assembly: its ``Part(..., move=, rotate=)`` declaration in ``assembly()`` is rewritten. The new
    values are computed from the old ones (``Pos(*move) * Rot(*rotate)``, form/recipes/assembly.py) and the change
    the person made (a translation, or a turn about an axis through a point). Parts attached to it with ``attach=``
    get the same change, so a bolt stays in its hole. A joint's axis is declared on its own and stays where it is.
  * The body of a one-body design: a last feature ``placement`` holds the move, the turn about the body's centre and
    a uniform scale about it, as numbers in the source. A second placement edits those numbers again.

A built-in building block has no source to write to, and a value written as an expression (``move=(0, 0, v["h"])``)
is kept: a translation is added to it, a turn of it is refused with the reason.

Dimension on the model. The overall dimension the window draws (the bounding box along one axis) is traced to the
parameter that drives it (one rebuild per candidate, as form/dragface.py does for a face), and the value that gives
the typed size is solved for (secant steps, each a real rebuild). The answer says which parameter, the value and the
size the kernel measured at that value: computed, not assumed.
"""
from __future__ import annotations

import ast
import math
import re
import time

import numpy as np

PLACEMENT = "placement"            # the feature that holds a body's placement
DIM_TRIES = 24                     # parameters rebuilt at most to find what drives a dimension
DIM_TOL = 0.01                     # mm: a solved dimension within this of the target is exact


# ── placement: pure maths (numpy) ─────────────────────────────────────────────────────────────────────────────────

def axis_rot(axis, deg: float) -> np.ndarray:
    a = np.asarray(axis, float)
    a = a / (np.linalg.norm(a) or 1.0)
    t = math.radians(float(deg))
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * (K @ K)


ROTATE_KEYS = ("axis", "deg", "about")      # place_part rotate: {axis: [x, y, z], deg, about: [x, y, z]}


def delta_matrix(move=None, rotate=None) -> np.ndarray:
    """The person's change as a 4x4 in the assembled frame: a translation (mm), or rotate = {axis, deg, about}."""
    D = np.eye(4)
    if rotate:
        R = axis_rot(rotate["axis"], rotate["deg"])
        q = np.asarray(rotate.get("about") or (0, 0, 0), float)
        D[:3, :3] = R
        D[:3, 3] = q - R @ q
    if move is not None:
        T = np.eye(4)
        T[:3, 3] = np.asarray(move, float)
        D = T @ D
    return D


def placed(move, rotate, D) -> dict:
    """move and rotate after the change D: D @ Pos(*move) @ Rot(*rotate), back as build123d values."""
    from .recipes.assembly import _move_rotate, _rot_xyz
    M = np.eye(4)
    M[:3, :3] = _rot_xyz(*rotate)
    M[:3, 3] = move
    N = D @ M
    out = _move_rotate(N[:3, :4].tolist())
    return {"move": tuple(_r(x) for x in out["move"]), "rotate": tuple(_r(x) for x in out["rotate"])}


def _r(x: float, nd: int = 4) -> float:
    v = round(float(x), nd)
    return 0.0 if v == 0 else v


def _lit(t) -> str:
    return "(" + ", ".join(f"{_r(x):g}" for x in t) + ")"


# ── placement: the source ─────────────────────────────────────────────────────────────────────────────────────────

def _part_calls(source: str) -> dict:
    """{part id: the Part(...) call node} of the design's assembly() declaration."""
    tree = ast.parse(source)
    out = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) == "Part" and n.args:
            a0 = n.args[0]
            if isinstance(a0, ast.Constant) and isinstance(a0.value, str):
                out[a0.value] = n
    return out


def _arg(call, name: str, pos: int):
    for k in call.keywords:
        if k.arg == name:
            return k.value
    return call.args[pos] if len(call.args) > pos else None


def _value(node, default=(0.0, 0.0, 0.0)):
    """A literal (x, y, z), else None (an expression)."""
    if node is None:
        return tuple(default)
    try:
        v = ast.literal_eval(node)
        v = tuple(float(x) for x in v)
        return v if len(v) == 3 else None
    except Exception:
        return None


def _set_kw(seg: str, name: str, pos: int, text: str) -> str:
    """A Part(...) call's text with argument `name` (keyword, or positional at `pos`) replaced by `text` (added as a
    keyword when it is not there)."""
    call = ast.parse(seg.strip(), mode="eval").body
    lead = len(seg) - len(seg.lstrip())
    node = _arg(call, name, pos)
    if node is None:
        inner = seg.rstrip()[:-1].rstrip()
        return inner + ("" if inner.endswith("(") else ", ") + f"{name}={text})"
    lines = seg.strip().splitlines(keepends=True)
    s0 = sum(len(x) for x in lines[:node.lineno - 1]) + node.col_offset
    s1 = sum(len(x) for x in lines[:node.end_lineno - 1]) + node.end_col_offset
    return seg[:lead + s0] + text + seg[lead + s1:]


def place_ops(source: str, part: str, D, attached: list | None = None) -> tuple[list, dict]:
    """Edit ops that give `part` (and the parts attached to it) the change D, and what each part's values became."""
    from .studio import StudioError
    calls = _part_calls(source)
    if part not in calls:
        raise StudioError(f"There is no Part(\"{part}\", ...) in this design's assembly().",
                          "The gizmo writes a part's placement into its declaration; this part is made another way.")
    ops, now = [], {}
    is_turn = not np.allclose(D[:3, :3], np.eye(3))
    for pid in [part] + [x for x in (attached or []) if x != part and x in calls]:
        call = calls[pid]
        seg = ast.get_source_segment(source, call)
        mv, rt = _value(_arg(call, "move", 3)), _value(_arg(call, "rotate", 4))
        if mv is not None and rt is not None:
            p = placed(mv, rt, D)
            new = _set_kw(seg, "move", 3, _lit(p["move"]))
            if is_turn or _arg(call, "rotate", 4) is not None:
                new = _set_kw(new, "rotate", 4, _lit(p["rotate"]))
            now[pid] = p
        elif is_turn:
            raise StudioError(f"{pid}'s placement is computed in the code, so a turn cannot be written as numbers.",
                              "Move it (a translation is added to the expression), or change the code that places it.")
        else:
            expr = ast.get_source_segment(source, _arg(call, "move", 3))
            new = _set_kw(seg, "move", 3, f"tuple(a + b for a, b in zip({expr}, {_lit(D[:3, 3])}))")
            now[pid] = {"move": f"{expr} + {_lit(D[:3, 3])}", "rotate": rt}
        if source.count(seg) != 1:
            raise StudioError(f"{pid}'s declaration appears more than once in the source.", "Edit it in the code.")
        ops.append({"op": "replace", "find": seg, "with": new})
    return ops, now


def _placement_values(source: str):
    """The body's placement feature, if the design has one: its P dict, else None."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef) and n.name == PLACEMENT:
            for s in n.body:
                if isinstance(s, ast.Assign) and getattr(s.targets[0], "id", "") == "P":
                    try:
                        return ast.literal_eval(s.value)
                    except Exception:
                        return None
    return None


def placement_code(P: dict) -> str:
    m, r, c = (", ".join(f"{_r(x):g}" for x in P[k]) for k in ("move", "rotate", "about"))
    return (f"def {PLACEMENT}(self, v, body):\n"
            "    # Where the body stands: placed on the stage with the gizmo (move, a turn about its centre, a uniform\n"
            "    # scale about it). The gizmo writes these numbers; edit them here as well.\n"
            "    from build123d import Part, Pos, Rot\n"
            "    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform\n"
            "    from OCP.gp import gp_Pnt, gp_Trsf\n"
            f"    P = {{\"move\": ({m}), \"rotate\": ({r}), \"scale\": {_r(P['scale'], 6):g}, \"about\": ({c})}}\n"
            "    cx, cy, cz = P[\"about\"]\n"
            "    if P[\"scale\"] != 1:          # about the centre, on the shape as it stands (its location included)\n"
            "        t = gp_Trsf()\n"
            "        t.SetScale(gp_Pnt(cx, cy, cz), P[\"scale\"])\n"
            "        body = Part(BRepBuilderAPI_Transform(body.wrapped, t, True).Shape())\n"
            "    return Pos(*P[\"move\"]) * Pos(cx, cy, cz) * Rot(*P[\"rotate\"]) * Pos(-cx, -cy, -cz) * body\n")


def body_ops(source: str, features: list, D, scale: float = 1.0, about=None) -> tuple[list, dict]:
    """Ops that put (or update) the placement feature: the change D and a uniform scale about the body's centre."""
    from .recipes.assembly import _move_rotate, _rot_xyz
    old = _placement_values(source)
    if old:
        P = {"move": tuple(old["move"]), "rotate": tuple(old["rotate"]), "scale": float(old.get("scale", 1)),
             "about": tuple(old["about"])}
    else:
        P = {"move": (0.0, 0.0, 0.0), "rotate": (0.0, 0.0, 0.0), "scale": 1.0,
             "about": tuple(float(x) for x in (about or (0, 0, 0)))}
    c = np.asarray(P["about"], float)
    # the placed body is T(m) T(c) R S T(-c): its centre is at m + c, R and S act about it
    M = np.eye(4)
    M[:3, :3] = _rot_xyz(*P["rotate"])
    M[:3, 3] = np.asarray(P["move"], float) + c - M[:3, :3] @ c
    N = D @ M
    mr = _move_rotate(N[:3, :4].tolist())
    R2 = _rot_xyz(*mr["rotate"])
    m2 = N[:3, 3] - c + R2 @ c
    P2 = {"move": tuple(_r(x) for x in m2), "rotate": tuple(_r(x) for x in mr["rotate"]),
          "scale": _r(P["scale"] * float(scale), 6), "about": tuple(_r(x) for x in c)}
    if not P2["scale"] > 0:
        from .studio import StudioError
        raise StudioError("A scale is a number above zero.")
    code = placement_code(P2)
    if old is not None or PLACEMENT in features:
        op = {"op": "replace", "feature": PLACEMENT, "code": code}
    else:
        op = {"op": "insert", "feature": PLACEMENT, "code": code, "label": "Placement", "role": "structure",
              **({"after": features[-1]} if features else {})}
    return [op], P2


def place(st, p: dict, part: str = "", move=None, rotate=None, scale: float = 1.0, about=None,
          expect_head: int | None = None, attached: list | None = None, label: str = "") -> dict:
    """Write a placement made on the stage into the design as one revision. part: an assembly part's id, or "" for
    the body. move: [dx, dy, dz] mm; rotate: {axis: [x, y, z], deg, about: [x, y, z]} (the assembled or design
    frame); scale: uniform, about the body's centre (bodies only). attached: the parts that ride rigidly with it
    (attach=, the window sends them from the assembly view); they get the same change. Returns {project, head,
    placed, note}."""
    from . import edits
    from .recipes import SCAD_PREFIX, is_source
    from .studio import StudioError
    p = st.load(p["id"])
    rid = st.rid(p)
    if rid.startswith(SCAD_PREFIX) or not is_source(rid):
        raise StudioError("This design is a built-in building block: where its parts stand is fixed by its recipe, "
                          "with no source to write a placement into.",
                          "Ask the agent to write it as a design of its own; its parts can then be placed here.",
                          status=409)
    if move is not None:
        move = [float(x) for x in move]
        if len(move) != 3 or not all(math.isfinite(x) for x in move):
            raise StudioError("A move is three numbers in millimetres.")
    if rotate:
        rotate = {"axis": [float(x) for x in rotate["axis"]], "deg": float(rotate["deg"]),
                  "about": [float(x) for x in (rotate.get("about") or about or (0, 0, 0))]}
    scale = float(scale if scale not in (None, "") else 1)
    if not (move or rotate or scale != 1):
        raise StudioError("Nothing to place: the part did not move.")
    D = delta_matrix(move, rotate)
    c = edits.canonical(st, p, verify=True)
    what = []
    if move and any(abs(x) > 1e-9 for x in move):
        what.append("moved " + ", ".join(f"{a} {x:+g}" for a, x in zip("XYZ", move) if abs(x) > 1e-9) + " mm")
    if rotate and abs(rotate["deg"]) > 1e-9:
        ax = rotate["axis"]
        name = {(1, 0, 0): "X", (0, 1, 0): "Y", (0, 0, 1): "Z"}.get(tuple(int(round(x)) for x in ax), _lit(ax))
        what.append(f"turned {rotate['deg']:+g}° about {name}")
    if part:
        if scale != 1:
            raise StudioError("A part of an assembly is not scaled: its size comes from the features that make it.",
                              "Change its dimensions, or scale the whole design from its parameters.")
        kids = [str(x) for x in (attached or []) if str(x) != part]
        ops, now = place_ops(c["source"], part, D, kids)
        kids = [k for k in kids if k in now]
        note = f"{label or part} {' and '.join(what)} on the stage" + (f" (with {', '.join(kids)})" if kids else "")
        extra = {}
    else:
        if _part_calls(c["source"]):
            raise StudioError("This design is an assembly: pick one of its parts to place it.",
                              "Each part's placement is its own declaration in assembly().")
        if scale != 1:
            what.append(f"scaled ×{scale:g}")
        ops, now = body_ops(c["source"], c.get("features") or [], D, scale, about)
        note = "Body " + " and ".join(what) + " on the stage"
        extra = {}
    out = edits.edit(st, p, ops, expect_head=expect_head, note=note[:1].upper() + note[1:], origin="user")
    return {"project": out["project"], "head": out["head"], "placed": now, "note": note, "ops": ops,
            "evidence": "written: the placement is in the design's source, and the revision was built from it", **extra}


# ── a part moved along its joint: its rest written back to the declaration ───────────────────────────────────────
#
# A part on a slide, a hinge or a cylindrical joint has one more handle: along the joint's axis (slide) or about it
# (hinge, cylindrical). Dragging it moves the part within its travel; on release the place it was dragged to becomes
# its assembled position, written into the source: the part (and every part below it in the kinematic tree, attached
# or jointed to it) gets the move, the joints below it have their axis and origin carried along, and the joint's own
# range is shifted by the same amount, so the travel stays where it physically was (0 is the assembled position).

JOINT_FUNCS = {"hinge": {"axis": 1, "origin": 2, "range": 3, "parent": 7},
               "slide": {"axis": 1, "range": 2, "parent": 6}, "slider": {"axis": 1, "range": 2, "parent": 6},
               "cylindrical": {"axis": 1, "origin": 2, "range": 3, "parent": 8},
               "ball": {"origin": 1, "parent": 7}}
JOINT_RANGE_KW = {"hinge": "range_deg", "slide": "range_mm", "slider": "range_mm", "cylindrical": "range_deg"}


def _joint_calls(source: str) -> dict:
    """{part id: (the joint call node, its function name)} of the joints in assembly()."""
    tree = ast.parse(source)
    out = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and n.args:
            name = getattr(n.func, "id", getattr(n.func, "attr", ""))
            a0 = n.args[0]
            if name in JOINT_FUNCS and isinstance(a0, ast.Constant) and isinstance(a0.value, str):
                out[a0.value] = (n, name)
    return out


def _lit3(node):
    """A literal (x, y, z) of a joint, else None (missing, or an expression)."""
    return None if node is None else _value(node)


def _jarg(call, name: str, kind: str, key: str):
    pos = JOINT_FUNCS[kind].get(key)
    for k in call.keywords:
        if k.arg == name:
            return k.value
    return call.args[pos] if pos is not None and len(call.args) > pos else None


def _parent_of_part(call) -> str:
    n = _arg(call, "attach", 99)
    v = ast.literal_eval(n) if n is not None else ""
    return v if isinstance(v, str) else ""


def _below(source: str, part: str) -> list:
    """The parts below `part` in the kinematic tree: attached to it (attach=) or jointed to it (parent=), at any depth."""
    parts, joints = _part_calls(source), _joint_calls(source)
    up = {}
    for pid, call in parts.items():
        try:
            a = _parent_of_part(call)
        except Exception:
            a = ""
        if a:
            up[pid] = a
    for pid, (call, kind) in joints.items():
        n = _jarg(call, "parent", kind, "parent")
        try:
            v = ast.literal_eval(n) if n is not None else ""
        except Exception:
            v = ""
        if isinstance(v, str) and v:
            up[pid] = v
    out, grow = [], True
    while grow:
        grow = False
        for pid, par in up.items():
            if pid not in out and pid != part and (par == part or par in out):
                out.append(pid)
                grow = True
    return out


def attached_to(source: str, part: str) -> list:
    """The parts fixed to `part` with attach= (at any depth): they ride with it when it is placed."""
    up = {}
    for pid, call in _part_calls(source).items():
        try:
            a = _parent_of_part(call)
        except Exception:
            a = ""
        if a:
            up[pid] = a
    out, grow = [], True
    while grow:
        grow = False
        for pid, par in up.items():
            if pid not in out and pid != part and (par == part or par in out):
                out.append(pid)
                grow = True
    return out


def joint_ops(source: str, part: str, value: float) -> tuple[list, dict]:
    """Edit ops that make the pose `value` of part's joint its new assembled position, and what changed."""
    from .studio import StudioError
    joints = _joint_calls(source)
    if part not in joints:
        raise StudioError(f"{part} has no joint to move it along.", "Move it with the gizmo's X, Y and Z arrows.")
    call, kind = joints[part]
    if kind == "ball":
        raise StudioError("A ball joint turns every way, so it has no one direction to drag along.",
                          "Turn the part with the gizmo's rings.")
    axis = _lit3(_jarg(call, "axis", kind, "axis"))
    origin = _lit3(_jarg(call, "origin", kind, "origin")) if kind not in ("slide", "slider") else (0.0, 0.0, 0.0)
    rng_node = _jarg(call, JOINT_RANGE_KW[kind], kind, "range")
    try:
        lo, hi = (float(x) for x in ast.literal_eval(rng_node))
    except Exception:
        lo = hi = None
    if axis is None or origin is None or lo is None:
        raise StudioError(f"{part}'s joint is written with expressions, so its new rest cannot be written as numbers.",
                          "Change the joint in the code, or ask your agent.")
    v = float(value)
    if not math.isfinite(v) or abs(v) < 1e-9:
        raise StudioError("Nothing to place: the part did not move along its joint.")
    unit = "°" if kind in ("hinge", "cylindrical") else " mm"
    if not lo - 1e-6 <= v <= hi + 1e-6:
        raise StudioError(f"{part} travels {lo:g} to {hi:g}{unit} on its joint; {v:g}{unit} is outside it.",
                          "Drag it within its travel, or change the joint's range.")
    a = np.asarray(axis, float)
    a = a / (np.linalg.norm(a) or 1.0)
    if kind in ("slide", "slider"):
        D = delta_matrix(move=(a * v).tolist())
    else:
        D = delta_matrix(rotate={"axis": a.tolist(), "deg": v, "about": list(origin)})
    below = _below(source, part)
    ops, now = place_ops(source, part, D, below)
    # the joint's travel, shifted so its ends stay where they were
    seg = ast.get_source_segment(source, call)
    new = _set_joint_kw(seg, kind, JOINT_RANGE_KW[kind], JOINT_FUNCS[kind]["range"], f"({_r(lo - v):g}, {_r(hi - v):g})")
    jops = [{"op": "replace", "find": seg, "with": new}]
    # the joints below it ride along: their axis turns with it, their origin moves with it
    R = D[:3, :3]
    for pid in below:
        if pid not in joints:
            continue
        c2, k2 = joints[pid]
        s2 = ast.get_source_segment(source, c2)
        n2 = s2
        ax2 = _lit3(_jarg(c2, "axis", k2, "axis")) if "axis" in JOINT_FUNCS[k2] else None
        or2 = _lit3(_jarg(c2, "origin", k2, "origin")) if "origin" in JOINT_FUNCS[k2] else None
        if "axis" in JOINT_FUNCS[k2] and _jarg(c2, "axis", k2, "axis") is not None and ax2 is None:
            raise StudioError(f"{pid}'s joint axis is an expression; it cannot be carried along as numbers.",
                              "Change it in the code.")
        if ax2 is not None and not np.allclose(R, np.eye(3)):
            n2 = _set_joint_kw(n2, k2, "axis", JOINT_FUNCS[k2]["axis"], _lit(R @ np.asarray(ax2, float)))
        if or2 is not None:
            n2 = _set_joint_kw(n2, k2, "origin", JOINT_FUNCS[k2]["origin"],
                               _lit((D @ np.asarray(list(or2) + [1.0]))[:3]))
        if n2 != s2:
            jops.append({"op": "replace", "find": s2, "with": n2})
    for op in jops:
        if source.count(op["find"]) != 1:
            raise StudioError("A joint's declaration appears more than once in the source.", "Edit it in the code.")
    return ops + jops, {"parts": now, "range": (_r(lo - v), _r(hi - v)), "was": (lo, hi), "kind": kind,
                        "below": below, "unit": unit.strip()}


def _set_joint_kw(seg: str, kind: str, name: str, pos: int, text: str) -> str:
    """A joint call's text with argument `name` (keyword, or positional at pos) replaced."""
    call = ast.parse(seg.strip(), mode="eval").body
    node = next((k.value for k in call.keywords if k.arg == name), None)
    if node is None and len(call.args) > pos:
        node = call.args[pos]
    lead = len(seg) - len(seg.lstrip())
    if node is None:
        inner = seg.rstrip()[:-1].rstrip()
        return inner + ", " + f"{name}={text})"
    lines = seg.strip().splitlines(keepends=True)
    s0 = sum(len(x) for x in lines[:node.lineno - 1]) + node.col_offset
    s1 = sum(len(x) for x in lines[:node.end_lineno - 1]) + node.end_col_offset
    return seg[:lead + s0] + text + seg[lead + s1:]


def place_joint(st, p: dict, part: str, value: float, expect_head: int | None = None, label: str = "") -> dict:
    """Write a part dragged along its joint into the design as one revision: the pose `value` (mm for a slide,
    degrees for a hinge) becomes its assembled position, and the joint's range moves the other way."""
    from . import edits
    from .recipes import SCAD_PREFIX, is_source
    from .studio import StudioError
    p = st.load(p["id"])
    rid = st.rid(p)
    if rid.startswith(SCAD_PREFIX) or not is_source(rid):
        raise StudioError("This design is a built-in building block: where its parts stand is fixed by its recipe.",
                          "Ask the agent to write it as a design of its own.", status=409)
    c = edits.canonical(st, p, verify=True)
    ops, info = joint_ops(c["source"], part, value)
    u = info["unit"]
    sep = "" if u == "°" else " "
    note = (f"{label or part} set {value:+g}{sep}{u} along its joint on the stage: it rests there now, its travel "
            f"{info['range'][0]:g} to {info['range'][1]:g}{sep}{u}"
            + (f" (with {', '.join(info['below'])})" if info["below"] else ""))
    out = edits.edit(st, p, ops, expect_head=expect_head, note=note, origin="user")
    return {"project": out["project"], "head": out["head"], "placed": info["parts"], "range": info["range"],
            "note": note, "ops": ops,
            "evidence": "written: the placement and the joint's travel are in the design's source, and the revision was "
                        "built from it"}


# ── a dimension typed on the model ───────────────────────────────────────────────────────────────────────────────

def _extent(shape, axis: int) -> float:
    bb = shape.bounding_box()
    return float((bb.size.X, bb.size.Y, bb.size.Z)[axis])


# the words that name an overall size along each of the design's axes (X, Y, Z), and the short keys for them
DIM_WORDS = ({"width", "wide", "length", "long"}, {"depth", "deep", "length", "long"},
             {"height", "high", "tall", "thickness", "thick"})
DIM_KEYS = ({"w", "l", "x", "width", "length"}, {"d", "l", "y", "depth", "length"}, {"h", "z", "height"})


def _named_for(p, ax: int) -> bool:
    """Is parameter p named for the overall size along design axis `ax` ("Height", key "h", "Base depth")?"""
    words = set(re.findall(r"[a-z]+", (p.label or "").lower()))
    return p.key.lower() in DIM_KEYS[ax] or bool(words & DIM_WORDS[ax])


def _helper(p) -> bool:
    """A helper value: a literal lifted from the code (form/lift.py) or an offset, not a size the person set."""
    from .lift import MARK
    words = (p.key + " " + (p.label or "")).lower()
    return (p.doc or "").startswith(MARK) or "offset" in words


def dim_rank(c: dict) -> tuple:
    """The order a dimension's candidates are chosen in: the one that changes only this size first; among those a
    direct parameter (one mm of it is one mm of the size) named for it, then the person's own values before helpers
    (lifted literals, offsets: a lifted gap that happens to move the size one for one is not what drives it), then
    any direct one, then by how far the rate is from 1 mm/mm."""
    direct = abs(abs(c["rate"]) - 1.0) <= 0.05
    return (round(c["others"], 1), not (direct and c.get("named")), bool(c.get("helper")), not direct,
            not c.get("named"), abs(math.log(abs(c["rate"]))))


def op_dim_param(key, recipe_id, values, axis, target, mm=None, tol=0.05, budget_s: float = 90.0):
    """Worker: the parameter that drives the overall size along one axis, and the value that makes it `target` mm.

    axis 0, 1, 2 is the window's (along X, Y, Z of the drawn box); mm, the size it showed, picks the design axis that
    measures it (a part laid on its side is drawn in another frame). Each candidate is rebuilt once a small step away
    (those named for the size first, lifted literals and offsets last); the one that changes the other sizes least
    wins, and among those the driving one (dim_rank: 1 mm/mm, named for the size, not a helper). Its value is solved by
    secant steps (each one a rebuild) until the size is within DIM_TOL or the range ends."""
    from . import kernel
    from .dragface import _shape_at, _step, candidates
    t0 = time.perf_counter()
    model = kernel._get_near(key, recipe_id, values, tol)
    recipe, vals, base = model["recipe"], model["values"], model["shape"]
    ext = [_extent(base, i) for i in range(3)]
    ax = int(axis)
    if mm is not None:
        near = sorted(range(3), key=lambda i: (abs(ext[i] - float(mm)) > 0.06, i != ax))
        ax = near[0]
    cur = ext[ax]
    target = float(target)
    found, tried = [], 0
    # the parameters named for this size first, then the person's own values, helpers (lifted literals, offsets)
    # last: the rebuilds are spent where the driving parameter is
    pool = sorted((p for p in candidates(recipe, "") if p.unit == "mm"), key=lambda p: (not _named_for(p, ax), _helper(p)))
    for p in pool:
        if tried >= DIM_TRIES or time.perf_counter() - t0 > budget_s:
            break
        tried += 1
        v0 = float(vals.get(p.key, p.default))
        d = _step(p, v0)
        try:
            shp = _shape_at(recipe, {**vals, p.key: v0 + d})
        except Exception:
            continue
        e2 = [_extent(shp, i) for i in range(3)]
        rate = (e2[ax] - cur) / d
        if abs(rate) < 0.05:
            continue
        others = sum(abs(e2[i] - ext[i]) for i in range(3) if i != ax) / abs(e2[ax] - cur)
        found.append({"key": p.key, "label": p.label, "unit": p.unit, "value": v0, "min": p.min, "max": p.max,
                      "step": p.step, "rate": rate, "others": round(others, 3), "named": _named_for(p, ax),
                      "helper": _helper(p)})
    if not found:
        return {"best": None, "axis": ax, "from_mm": cur, "tried": tried,
                "text": "No parameter changes this size: it follows from the others."}
    found.sort(key=dim_rank)
    b = found[0]
    v, size = b["value"], cur
    lo, hi = b["min"], b["max"]
    pts = [(v, cur)]
    rate = b["rate"]
    for _ in range(6):
        if abs(size - target) <= DIM_TOL:
            break
        nv = min(hi, max(lo, v + (target - size) / rate))
        if abs(nv - v) < 1e-12:
            break
        try:
            shp = _shape_at(recipe, {**vals, b["key"]: nv})
        except Exception as e:
            return {"best": b, "axis": ax, "from_mm": cur, "value": v, "size_mm": size, "tried": tried,
                    "text": f"{b['label']} = {nv:g} does not build: {str(e)[:160]}"}
        ns = _extent(shp, ax)
        if abs(nv - v) > 1e-12 and abs(ns - size) > 1e-12:
            rate = (ns - size) / (nv - v)
        v, size = nv, ns
        pts.append((v, size))
    exact = abs(size - target) <= DIM_TOL
    clamped = not exact and v in (lo, hi)
    return {"best": b, "axis": ax, "from_mm": cur, "value": v, "size_mm": size, "exact": exact, "clamped": clamped,
            "builds": len(pts) - 1, "tried": tried, "candidates": found[:4], "seconds": round(time.perf_counter() - t0, 3),
            "evidence": "computed (a rebuild per candidate parameter, then secant steps, each a rebuild)"}


KERNEL_OPS = {"dim_param": op_dim_param}


def dim_edit(st, p: dict, axis: int, target: float, mm: float | None = None, values: dict | None = None) -> dict:
    """Which parameter gives the overall size `target` mm along `axis`, and its value (nothing is saved: the window
    sets the value as a draft, the preview rebuilds it, and the person's Enter commits it)."""
    from .studio import H, StudioError
    try:
        target = float(target)
        assert math.isfinite(target) and target > 0
    except Exception:
        raise StudioError("A dimension is a length above zero, in millimetres.")
    r = st.rev(p)
    vals, key = r["values"], st.keys(p, r["n"])["geometry"]
    draft = {k: float(v) for k, v in (values or {}).items() if k in vals and isinstance(v, (int, float))
             and abs(float(v) - float(vals[k])) > 1e-12}
    if draft:
        vals = {**vals, **draft}
        key = "pv-" + H(st.rid(p, r["n"]), vals)
    out = st._k("dim_param", timeout=240, key=key, recipe_id=st.rid(p, r["n"]), values=vals, axis=int(axis),
                target=target, mm=mm, p=p)
    b = out.get("best")
    if b and "value" in out:
        u = b.get("unit") or ""
        if out.get("exact"):
            out["text"] = f"{b['label']} {b['value']:g} → {out['value']:.4g} {u} gives {out['size_mm']:.2f} mm."
        elif out.get("clamped"):
            out["text"] = (f"{b['label']} stops at {out['value']:g} {u} (its range ends there): "
                           f"{out['size_mm']:.2f} mm is as far as it goes.")
        else:
            out["text"] = f"{b['label']} {out['value']:.4g} {u} gives {out['size_mm']:.2f} mm, the nearest it reached."
    out["rev"] = r["n"]
    return out
