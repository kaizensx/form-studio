"""Every number that shapes geometry becomes a parameter: literals in feature code lifted into Params.

An agent writes `fillet(a.edges(), 2)` or `Box(v["w"] + 6, 20, 2)`; the 2, the 6 and the 20 shape the part but
are not parameters, so nothing on the card, the Values view or a drag could change them. lift() rewrites each such
literal in a feature method (and setup()) as a read of a new parameter whose default is the literal, so the design
builds the same solid with the same values, and every size, offset, angle, count and radius is a value the person can
change. Names come from where the literal stands: the feature, the call and the argument (frames_fillet_radius,
lid_box_height, pins_range_count), made unique.

A lifted parameter's doc starts with MARK and keeps the literal as it was written, so unlift() puts the code back
exactly as it was (the edit op "unlift"), and lifting again never lifts twice: a literal a later edit writes in a
feature again takes the same parameter, with the new number as its value (lift() returns it in "values", so the
literal the agent wrote wins over the value the head carried).

Not lifted, and why (said on the feature's card, form/codeops.py): 0 (no offset), indices and keys (x[0],
v["w"]), the halving and doubling of a value (/ 2, * 2, ** 2), a multiple of another value (4 * v["t"]: a ratio,
not a size), signs (the ±1 of a mirror or a corner list), quarter turns that only set which way a primitive faces
(Rot(90, 0, 0)), the small overcut that lets a cutting tool go through (Cylinder(r, t + 2), Pos(0, 0, -1) on a
cut) and the small allowance that lets a trimming tool reach past the part it trims (Box(v["L"] + 2, ...) on either
side of an intersection &), tolerances under 0.05 mm, loops over one or two sides (range(2)), colours, numbers in a test (if, while,
comparisons), defaults of v.get, tolerances and budgets (tol=, budget=), strings (text is edited in place, not as a
number), and numbers outside feature methods (module-level helpers have no values to read). What stays is the
design's own numbers: sizes, positions, counts and angles, each named after the call and argument it sits in or the
variable it is given to.
"""
from __future__ import annotations

import ast
import os
import re

from . import featureprog

MARK = "Lifted from the code:"
SKIP_KW = {"tol", "tolerance", "budget", "seed", "quality", "max_solids", "min_solids", "clearance_tol", "mode",
           "align", "kind", "keep", "rotation_kind", "taper_tol", "color", "colour", "rgb", "rgba", "alpha",
           "opacity"}
COLOUR = re.compile(r"colou?r|rgba?$|^alpha$|opacity")
ROTATING = {"Rot", "Rotation", "rotate", "Location"}
CUTTERS = {"safe_cut", "cut", "finish_cut"}
TRIMMERS = {"intersect", "safe_intersect"}   # either operand of an intersection trims the other
OVERCUT = 2.0           # mm: an allowance this small on a cutting tool is there to cut through, not a design size
TINY = 0.05             # mm: below this a number is a tolerance
OVERLAP = 0.5           # mm: an added part made this much longer is there to fuse with the body
ARGS = {
    "Box": ["length", "width", "height"], "Cylinder": ["radius", "height", "arc_size"], "Sphere": ["radius"],
    "Cone": ["bottom_radius", "top_radius", "height"], "Torus": ["major_radius", "minor_radius"],
    "Wedge": ["xsize", "ysize", "zsize", "xmin", "zmin", "xmax", "zmax"],
    "Pos": ["x", "y", "z"], "Location": ["position", "rotation"], "Rot": ["x_angle", "y_angle", "z_angle"],
    "fillet": ["edges", "radius"], "chamfer": ["edges", "length", "length2"], "offset": ["objects", "amount"],
    "extrude": ["to_extrude", "amount"], "revolve": ["profiles", "axis", "revolution_arc"],
    "Circle": ["radius"], "Rectangle": ["width", "height"], "RectangleRounded": ["width", "height", "radius"],
    "RegularPolygon": ["radius", "side_count"], "Ellipse": ["x_radius", "y_radius"], "Text": ["txt", "font_size"],
    "SlotOverall": ["width", "height"], "SlotCenterToCenter": ["center_separation", "height"],
    "GridLocations": ["x_spacing", "y_spacing", "x_count", "y_count"],
    "PolarLocations": ["radius", "count", "start_angle", "angular_range"], "range": ["count"],
    "Vector": ["x", "y", "z"], "shell": ["objects", "thickness"], "split": ["objects", "bisect_by"],
    "CounterBoreHole": ["radius", "counter_bore_radius", "counter_bore_depth", "depth"],
    "CounterSinkHole": ["radius", "counter_sink_radius", "depth", "counter_sink_angle"],
    "Hole": ["radius", "depth"], "loft": ["sections"], "sweep": ["sections", "path"],
    "safe_fillet": ["shape", "edges", "radius"], "safe_chamfer": ["shape", "edges", "length"],
}
ANGLE = re.compile(r"angle|arc|deg|twist|rotation|tilt|lean|draft")
COUNT = re.compile(r"count|^n$|_n$|number|side_count|teeth|copies")
SIZE = re.compile(r"radius|length|width|height|thick|size|depth|amount|diam|^d$|spacing|pitch|separation|^r$|_r$|^t$|"
                  r"_t$|wall|gap|clearance")


class Refused(Exception):
    def __init__(self, msg: str, hint: str = ""):
        super().__init__(msg)
        self.hint = hint


OPT_OUT = "lift_literals = False"


def enabled(source: str = "") -> bool:
    """Lifting runs on create and update unless FORM_LIFT=0, or the design opts out with `lift_literals = False`
    in its class (unlift of every parameter writes it, so the literals stay as they were put back)."""
    if os.environ.get("FORM_LIFT", "1") in ("0", "off", "no"):
        return False
    return not re.search(r"^\s+" + re.escape(OPT_OUT) + r"\s*(#.*)?$", source or "", re.M)


def auto(source: str, only: list | None = None, report: list | None = None) -> tuple[str, dict, list]:
    """(source, values, new keys) for create_design and update_design: the source lifted when it is a FeatureDesign
    that has not opted out; the source unchanged, never an error, otherwise (a source the lift cannot read is the
    build's to report). only: lift these features alone (an edit lifts what it changed, so the features it did not
    touch keep their code and load from their checkpoints). values: every lifted literal, so the number the code
    says wins over a value the head carried for the same key."""
    if not enabled(source) or not featureprog.is_feature_design(source) or only == []:
        return source, {}, []
    vals, keys = {}, []
    try:
        for f in (only if only is not None else [None]):
            r = lift(source, feature=f)
            source = r["source"]
            vals.update(r["values"])
            keys += r["params"]
            if report is not None:
                report.extend(r.get("sites") or [])
    except Exception:                                    # noqa: BLE001 - lifting is a help, never a refusal
        return source, vals, keys
    return source, vals, keys


def _name(f) -> str:
    return f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")


def _num(n):
    """The number a literal node stands for (a Constant or a negated one), or None."""
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
        return n.value
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)) and isinstance(n.operand, ast.Constant) \
            and isinstance(n.operand.value, (int, float)) and not isinstance(n.operand.value, bool):
        return -n.operand.value if isinstance(n.op, ast.USub) else n.operand.value
    return None


class _Site:
    __slots__ = ("node", "value", "key", "label", "unit", "lo", "hi", "step", "is_int", "text", "fid", "why")

    def __init__(self, node, value, fid):
        self.node, self.value, self.fid = node, value, fid
        self.key = self.label = self.unit = self.text = self.why = ""
        self.lo = self.hi = self.step = 0.0
        self.is_int = isinstance(value, int)


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def _walk(fn, fid: str, sites: list, skipped: list) -> None:
    """Every number in fn that shapes geometry (sites) and every one left as it is with the reason (skipped)."""
    if fid.startswith("refine_") or _role(fn) == "refine":
        skipped.append({"feature": fid, "line": fn.lineno, "literal": "", "why": "a refinement: its sizes are its own "
                        "(refine_design shows and undoes it)"})
        return
    if _by_hand(fn):
        topo = any(isinstance(n, ast.ImportFrom) and (n.module or "") == "form.topo" for n in ast.walk(fn))
        skipped.append({"feature": fid, "line": fn.lineno, "literal": "", "why": (
            "written by a topology optimisation: its outline is the layout's, its sizes (topo_inset, topo_fillet, "
            "topo_web) are parameters already" if topo else
            "made by hand in Form Studio: its sizes are parameters already, and the rest is the picked geometry it "
            "finds again")})
        return
    parents = {}
    for n in ast.walk(fn):
        for c in ast.iter_child_nodes(n):
            parents[c] = n
    seen = set()
    for n in ast.walk(fn):
        if id(n) in seen:
            continue
        val = _num(n)
        if val is None:
            continue
        if isinstance(n, ast.Constant) and isinstance(parents.get(n), ast.UnaryOp) and _num(parents[n]) is not None:
            continue                                  # its sign is part of the literal: the UnaryOp is the site
        seen.add(id(n))
        why = _why_not(n, val, parents, fn)
        if why:
            skipped.append({"feature": fid, "line": n.lineno, "literal": ast.unparse(n), "why": why})
            continue
        s = _Site(n, val, fid)
        _name_site(s, parents)
        sites.append(s)


def _reads_value(n) -> bool:
    """Whether an expression reads a parameter (v["t"], self.ctx["t"]): a literal that multiplies one is a ratio.
    A bare variable is not enough: in i * 12 the i counts and the 12 is a pitch, a size."""
    return any(isinstance(x, ast.Subscript) and isinstance(x.slice, ast.Constant) and isinstance(x.slice.value, str)
               for x in ast.walk(n))


def _in_cutter(n, parents, fn) -> bool:
    """Whether a literal is part of a tool that is cut away: the right of a -, the tool of safe_cut, a -= ."""
    x = n
    while x is not None and x is not fn:
        up = parents.get(x)
        if isinstance(up, ast.BinOp) and isinstance(up.op, ast.Sub) and up.right is x and \
                isinstance(x, (ast.Call, ast.BinOp)) and _is_shape_expr(x):
            return True
        if isinstance(up, ast.AugAssign) and isinstance(up.op, ast.Sub) and up.value is x and _is_shape_expr(x):
            return True
        if isinstance(up, ast.Call) and _name(up.func) in CUTTERS and x in up.args[1:]:
            return True
        if isinstance(up, ast.Assign) and up.value is x and _is_shape_expr(x) and fn is not None:
            # hole = Pos(...) * Cylinder(r, t + 2); body - hole: the variable is the tool
            names = {t.id for t in up.targets if isinstance(t, ast.Name)}
            return bool(names) and any(_names_in(c) & names for c in _cut_operands(fn))
        x = up
    return False


def _in_trim(n, parents, fn) -> bool:
    """Whether a literal is part of a shape that trims another by intersection: either side of a &, a &= ,
    an argument of intersect(), or a variable that is."""
    x = n
    while x is not None and x is not fn:
        up = parents.get(x)
        if isinstance(up, ast.BinOp) and isinstance(up.op, ast.BitAnd) and \
                isinstance(x, (ast.Call, ast.BinOp)) and _is_shape_expr(x):
            return True
        if isinstance(up, ast.AugAssign) and isinstance(up.op, ast.BitAnd) and up.value is x and _is_shape_expr(x):
            return True
        if isinstance(up, ast.Call) and _name(up.func) in TRIMMERS and x in up.args:
            return True
        if isinstance(up, ast.Assign) and up.value is x and _is_shape_expr(x) and fn is not None:
            names = {t.id for t in up.targets if isinstance(t, ast.Name)}
            return bool(names) and any(_names_in(c) & names for c in _trim_operands(fn))
        x = up
    return False


def _trim_operands(fn) -> list:
    out = []
    for x in ast.walk(fn):
        if isinstance(x, ast.BinOp) and isinstance(x.op, ast.BitAnd):
            out += [x.left, x.right]
        elif isinstance(x, ast.AugAssign) and isinstance(x.op, ast.BitAnd):
            out.append(x.value)
        elif isinstance(x, ast.Call) and _name(x.func) in TRIMMERS:
            out.extend(x.args)
    return out


def _in_union(n, parents, fn) -> bool:
    """Whether a literal is part of a shape that is added to the body: either side of a + of shapes, an argument of
    safe_union, a += , or a variable that is."""
    x = n
    while x is not None and x is not fn:
        up = parents.get(x)
        if isinstance(up, ast.BinOp) and isinstance(up.op, ast.Add) and _is_shape_expr(x) and \
                isinstance(x, (ast.Call, ast.BinOp)) and _is_shape_expr(up.left if up.right is x else up.right):
            return True
        if isinstance(up, ast.AugAssign) and isinstance(up.op, ast.Add) and up.value is x and _is_shape_expr(x):
            return True
        if isinstance(up, ast.Call) and _name(up.func) in ("safe_union", "fuse") and x in up.args:
            return True
        if isinstance(up, ast.Assign) and up.value is x and _is_shape_expr(x) and fn is not None:
            names = {t.id for t in up.targets if isinstance(t, ast.Name)}
            return bool(names) and any(_names_in(c) & names for c in _union_operands(fn))
        x = up
    return False


def _union_operands(fn) -> list:
    out = []
    for x in ast.walk(fn):
        if isinstance(x, ast.BinOp) and isinstance(x.op, ast.Add):
            out += [x.left, x.right]
        elif isinstance(x, ast.AugAssign) and isinstance(x.op, ast.Add):
            out.append(x.value)
        elif isinstance(x, ast.Call) and _name(x.func) in ("safe_union", "fuse"):
            out.extend(x.args)
    return out


def _names_in(x) -> set:
    return {a.id for a in ast.walk(x) if isinstance(a, ast.Name)}


def _cut_operands(fn) -> list:
    """The expressions a feature method cuts away: right of a -, value of a -=, tool of safe_cut."""
    out = []
    for x in ast.walk(fn):
        if isinstance(x, ast.BinOp) and isinstance(x.op, ast.Sub):
            out.append(x.right)
        elif isinstance(x, ast.AugAssign) and isinstance(x.op, ast.Sub):
            out.append(x.value)
        elif isinstance(x, ast.Call) and _name(x.func) in CUTTERS:
            out.extend(x.args[1:])
    return out


SHAPES = {"Box", "Cylinder", "Cone", "Sphere", "Torus", "Wedge", "extrude", "Hole", "CounterBoreHole",
          "CounterSinkHole", "revolve", "loft", "sweep"}


def _is_shape_expr(x) -> bool:
    return any(isinstance(c, ast.Call) and _name(c.func) in SHAPES for c in ast.walk(x))


def _loop_iter(n, parents, fn):
    """The for loop whose iterable holds this literal as data, or None."""
    x = n
    while x is not None and x is not fn:
        up = parents.get(x)
        if isinstance(up, (ast.For, ast.comprehension)) and up.iter is x:
            return up
        if not isinstance(up, (ast.Tuple, ast.List, ast.UnaryOp, ast.BinOp)):
            return None
        x = up
    return None


def _why_not(n, val, parents, fn) -> str:
    p = parents.get(n)
    if val == 0:
        return "0: no offset or size to change"
    if abs(val) < TINY:
        return f"under {TINY:g}: a tolerance, not a size"
    call = _call_of(n, parents, fn)
    if call is not None and _name(call.func) not in LIFTABLE:
        return f"an argument of {_name(call.func) or 'a call'}(), read as written (a fit, a standard, a helper)"
    if call is not None and _name(call.func) in ROTATING and float(val) % 90 == 0:
        return "a quarter turn that sets which way a primitive faces, not a design angle"
    if call is not None and _name(call.func) == "range" and isinstance(val, int) and abs(val) <= 2:
        return "a loop over one or two sides, not a count to change"
    if isinstance(val, int) and val in (1, -1) and call is None:
        box = parents.get(p) if isinstance(p, ast.UnaryOp) else p
        if isinstance(box, (ast.Tuple, ast.List)) and (
                isinstance(parents.get(box), (ast.Tuple, ast.List)) or _loop_iter(n, parents, fn) is not None):
            return "a sign (a mirror or a corner), not a size"
    if isinstance(p, ast.BinOp) and isinstance(p.op, ast.Mult) and _reads_value(p.right if p.left is n else p.left):
        return "a multiple of another value: a ratio, not a size"
    if abs(val) <= OVERLAP and _in_union(n, parents, fn) and isinstance(p, ast.BinOp) and \
            isinstance(p.op, (ast.Add, ast.Sub)) and _call_of(n, parents, fn) is not None \
            and _name(_call_of(n, parents, fn).func) in SHAPES | {"Pos", "Location"}:
        return "an overlap so the added part fuses with the body, not a design size"
    if abs(val) <= OVERCUT and _in_cutter(n, parents, fn) and (
            (isinstance(p, ast.BinOp) and isinstance(p.op, (ast.Add, ast.Sub)))
            or (call is not None and _name(call.func) in ("Pos", "Location", "Vector") and abs(val) <= 1)):
        return "an overcut so the cutting tool goes through, not a design size"
    if 0 < val <= OVERCUT and isinstance(p, ast.BinOp) and isinstance(p.op, ast.Add) and _reads_value(p) \
            and _in_trim(n, parents, fn):
        return "an allowance so the trimming tool reaches past the part it trims, not a design size"
    for x in (p, parents.get(p)):
        if isinstance(x, (ast.Assign, ast.AnnAssign)):
            t = x.targets[0] if isinstance(x, ast.Assign) else x.target
            if isinstance(t, ast.Name) and COLOUR.search(t.id.lower()):
                return "a colour, not geometry"
    chain = []
    x = n
    while x is not None and x is not fn:
        chain.append(x)
        x = parents.get(x)
    for c, up in zip(chain, chain[1:] + [None]):
        if isinstance(up, ast.Subscript) and c is up.slice:
            return "an index or key"
        if isinstance(up, ast.Dict):
            return "data of a query or a sketch, not a size"
        if isinstance(up, (ast.Compare, ast.If, ast.While, ast.IfExp, ast.Assert)) and c is not getattr(up, "body", None) \
                and (isinstance(up, ast.Compare) or c is getattr(up, "test", None)):
            return "part of a test, not a size"
        if isinstance(up, ast.keyword) and up.arg in SKIP_KW:
            return f"{up.arg}=: a tolerance or setting, not a size"
        if isinstance(up, ast.Call) and _name(up.func) == "get" and c in up.args[1:]:
            return "the default of v.get"
        if isinstance(up, ast.Call) and _name(up.func) in ("feature", "Param", "Feature"):
            return "a declaration, not geometry"
        if isinstance(up, ast.Call) and isinstance(up.func, ast.Attribute) and _name(up.func.value) in RUNTIME:
            return f"{_name(up.func.value)}.{up.func.attr}: not geometry"
    if isinstance(p, ast.BinOp) and p.right is n:
        if isinstance(p.op, ast.Pow):
            return "an exponent"
        if isinstance(p.op, (ast.Div, ast.FloorDiv, ast.Mod)):
            return "halving a value" if val in (2, 2.0) else "a ratio of another value, not a size"
        if isinstance(p.op, ast.Mult) and val in (2, 2.0, 0.5, -1):
            return "doubling, halving or flipping a value"
    if isinstance(p, ast.BinOp) and p.left is n and isinstance(p.op, ast.Mult) and val in (2, 2.0, 0.5, -1):
        return "doubling, halving or flipping a value"
    if isinstance(p, ast.Call) and _name(p.func) in ("Axis", "Plane", "Align") or \
            (isinstance(p, (ast.Tuple, ast.List)) and isinstance(parents.get(p), ast.Call)
             and _name(parents[p].func) in ("Axis", "Plane", "Vector") and val in (1, -1)):
        return "a direction, not a size"
    return ""


LIFTABLE = set(ARGS) | {"safe_fillet", "safe_chamfer", "variable_fillet", "draft", "thicken", "mirror", "Locations",
                        "HexLocations", "Polyline", "Spline", "Line", "make_face", "Plane", "RegularPolygon",
                        "Trapezoid", "SlotArc", "Triangle", "Polygon", "shell", "finish_cut", "safe_cut",
                        "safe_union", "safe_loft", "moved", "translate", "rotate", "scale", "located"}


def _call_of(n, parents, fn):
    """The innermost call a literal is an argument of (through arithmetic, tuples and lists), or None."""
    x = n
    while x is not None and x is not fn:
        up = parents.get(x)
        if isinstance(up, ast.keyword):
            up2 = parents.get(up)
            return up2 if isinstance(up2, ast.Call) else None
        if isinstance(up, ast.Call):
            return up if x is not up.func else None
        if not isinstance(up, (ast.BinOp, ast.UnaryOp, ast.Tuple, ast.List)):
            return None
        x = up
    return None


HAND = ("handfeat", "handsketch", "handmore")
RUNTIME = {"os", "sys", "time", "signal", "random", "threading", "subprocess", "json", "re", "logging"}


def _role(fn) -> str:
    for d in fn.decorator_list:
        if isinstance(d, ast.Call) and _name(d.func) == "feature":
            for k in d.keywords:
                if k.arg == "role" and isinstance(k.value, ast.Constant):
                    return str(k.value.value)
    return ""


def _by_hand(fn) -> bool:
    """A feature Form Studio wrote for a pick or a sketch (form/modelling.py): it calls form.handfeat & co.; or one
    a study wrote (form/topo/emit.py: a topology pocket's outline is the layout's, its sizes are parameters)."""
    for n in ast.walk(fn):
        if isinstance(n, ast.Name) and n.id in HAND:
            return True
        if isinstance(n, ast.ImportFrom) and (any(a.name in HAND for a in n.names) or (n.module or "") == "form.topo"):
            return True
    return False


def _name_site(s: _Site, parents) -> None:
    n = s.node
    ctx, arg, extra = "", "", False
    x, prev = n, None
    while x is not None:
        up = parents.get(x)
        if up is None:
            break
        if isinstance(up, ast.keyword):
            arg = up.arg or ""
            call = parents.get(up)
            ctx = _name(call.func) if isinstance(call, ast.Call) else ""
            break
        if isinstance(up, ast.Call) and x is not up.func:
            ctx = _name(up.func)
            if x in up.args:
                names = ARGS.get(ctx, [])
                i = up.args.index(x)
                arg = names[i] if i < len(names) else f"arg{i + 1}"
            break
        if isinstance(up, (ast.BinOp, ast.UnaryOp)):
            extra = True
        if isinstance(up, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            t = up.targets[0] if isinstance(up, ast.Assign) else up.target
            arg = t.id if isinstance(t, ast.Name) else ""
            if isinstance(t, (ast.Tuple, ast.List)) and isinstance(x, (ast.Tuple, ast.List)) and x is up.value:
                # tab_t, tab_len, tab_w = 1.0, 4.0, 8.0: each number is named after the variable it is given to
                el = prev if prev is not None else n
                k = next((i for i, e in enumerate(x.elts) if e is el), None)
                if k is not None and k < len(t.elts) and isinstance(t.elts[k], ast.Name):
                    arg = t.elts[k].id
            break
        if isinstance(up, ast.Return):
            break
        prev, x = x, up
    loop = _loop_iter(n, parents, None) if not (ctx or arg) else None
    if loop is not None:                              # for x in (-37, 37): the positions of x
        tgt = loop.target
        names = [e.id for e in tgt.elts if isinstance(e, ast.Name)] if isinstance(tgt, ast.Tuple) else \
            ([tgt.id] if isinstance(tgt, ast.Name) else [])
        up = parents.get(n)
        if isinstance(up, ast.UnaryOp):
            up = parents.get(up)
        idx = None
        if isinstance(tgt, ast.Tuple) and isinstance(up, ast.Tuple) and up is not loop.iter:
            k = next((i for i, e in enumerate(up.elts) if e is n or (isinstance(e, ast.UnaryOp) and e.operand is n)), None)
            idx = k if k is not None and k < len(names) else None
        arg = names[idx] if idx is not None else ("_".join(names) if names else "")
        ctx = ""
    words = [w for w in (_slug(ctx), _slug(arg)) if w]
    tail = "_".join(words) or "number"
    if extra:
        tail += "_offset"
    s.key = f"{s.fid}_{tail}"[:44]
    nice = " ".join(w.replace("_", " ") for w in words) or "number"
    s.label = (s.fid.replace("_", " ").capitalize() + ": " + nice + (" offset" if extra else ""))[:60]
    v = float(s.value)
    w = (arg or ctx).lower()
    if ANGLE.search(w) or ctx == "Rot":
        s.unit, s.lo, s.hi, s.step = "deg", min(-360.0, v), max(360.0, v), 1.0
    elif s.is_int and (COUNT.search(w) or ctx in ("range", "GridLocations", "PolarLocations")):
        s.unit, s.lo, s.hi, s.step = "", float(max(1, min(int(v), 1))), float(max(int(v) * 3, int(v) + 6)), 1.0
    elif v > 0 and SIZE.search(w) and not extra:
        s.unit, s.lo, s.hi, s.step = "mm", _r(v * 0.1), _r(max(v * 5, v + 10)), _step(v)
    else:
        span = max(abs(v) * 2, 20.0)
        s.unit, s.lo, s.hi, s.step = "mm", _r(v - span), _r(v + span), _step(v)
    # a whole number stays whole unless it is a size handed to a call known to take any number: 3 in Box(..., 3)
    # is 3 mm and may become 2.5, while a 2 used as an index, a count or a repeat elsewhere must stay an int
    # a number given to a variable is a size like any other, unless that variable counts or indexes something
    counted = ctx == "" and arg and arg in _int_names(n, parents)
    s.is_int = s.is_int and (s.unit == "" or ctx == "range" or counted or (ctx != "" and ctx not in ARGS))
    if s.is_int and s.step < 1:
        s.step = 1.0


def _int_names(n, parents) -> set:
    """Names the feature method uses where only a whole number works: range(), an index, int()."""
    fn = n
    while parents.get(fn) is not None:
        fn = parents[fn]
    out = set()
    for x in ast.walk(fn):
        if isinstance(x, ast.Call) and _name(x.func) in ("range", "int"):
            out |= {a.id for a in ast.walk(x) if isinstance(a, ast.Name)}
        elif isinstance(x, ast.Subscript):
            out |= {a.id for a in ast.walk(x.slice) if isinstance(a, ast.Name)}
    return out


def _r(x: float) -> float:
    return float(f"{x:.4g}")


def _step(v: float) -> float:
    a = abs(v)
    return 0.01 if a < 1 else 0.1 if a < 50 else 1.0


def _offsets(source: str) -> list:
    out, n = [0], 0
    for ln in source.encode("utf-8").splitlines(keepends=True):
        n += len(ln)
        out.append(n)
    return out


def _lifted(tree) -> dict:
    """{key: {"feature", "text", "call"}} of the parameters an earlier lift made (their doc holds MARK)."""
    out = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and _name(n.func) == "Param" and n.args and isinstance(n.args[0], ast.Constant):
            doc = None
            if len(n.args) >= 10 and isinstance(n.args[9], ast.Constant):
                doc = n.args[9].value
            for k in n.keywords:
                if k.arg == "doc" and isinstance(k.value, ast.Constant):
                    doc = k.value.value
            if isinstance(doc, str) and doc.startswith(MARK):
                m = re.match(re.escape(MARK) + r" (\S+) wrote (.+)$", doc)
                out[n.args[0].value] = {"feature": m.group(1) if m else "", "text": m.group(2) if m else "",
                                        "call": n}
    return out


def _declared_keys(tree) -> set:
    return {n.args[0].value for n in ast.walk(tree) if isinstance(n, ast.Call) and _name(n.func) == "Param"
            and n.args and isinstance(n.args[0], ast.Constant)}


def _targets(tree, feature: str | None):
    cls = featureprog._feature_class(tree)
    if cls is None:
        return None, []
    fns = []
    for n in cls.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and (featureprog._is_feature(n) or n.name == "setup"):
            if feature and n.name != feature:
                continue
            args = [a.arg for a in n.args.args]
            if len(args) >= 2 and args[1] == "v":
                fns.append(n)
    return cls, fns


def plan(source: str, feature: str | None = None) -> dict:
    """What lift would do, without doing it: {"sites": [...], "skipped": [...]}."""
    tree = ast.parse(featureprog.strip_partial(source))
    cls, fns = _targets(tree, feature)
    sites: list = []
    skipped: list = []
    for fn in fns:
        _walk(fn, fn.name, sites, skipped)
    return {"sites": [{"feature": s.fid, "line": s.node.lineno, "literal": ast.unparse(s.node), "key": s.key,
                       "label": s.label, "unit": s.unit} for s in sites], "skipped": skipped}


def lift(source: str, feature: str | None = None) -> dict:
    """{"source", "params": [new keys], "values": {key: literal} (keys re-used with a new number), "skipped"}.
    The same source when nothing is to lift. Raises Refused for a source that is not a FeatureDesign or has no
    literal params list."""
    from . import edits
    source = featureprog.strip_partial(source)
    tree = ast.parse(source)
    cls, fns = _targets(tree, feature)
    if cls is None:
        raise Refused("only a design written as features is lifted", "get_design_source shows its canonical form.")
    lst, _calls = edits._param_calls(tree)
    if lst is None:
        raise Refused("the design has no literal params = [...] list to add parameters to",
                      "Declare params = [Param(...), ...] in the class.")
    sites: list = []
    skipped: list = []
    for fn in fns:
        _walk(fn, fn.name, sites, skipped)
    if not sites:
        return {"source": source, "params": [], "values": {}, "skipped": skipped}
    old = _lifted(tree)
    taken = _declared_keys(tree)
    by_feat_key: dict = {}
    for k, info in old.items():
        by_feat_key.setdefault(k, info)
    used_now: set = set()
    new_params, values = [], {}
    for s in sites:
        base = s.key
        k = base
        i = 2
        # a parameter this lift made before, for the same place, is used again (its number may have changed)
        while k in used_now or (k in taken and k not in old) or (k in old and old[k]["feature"] != s.fid):
            k = f"{base}_{i}"
            i += 1
        if k != base:
            s.label = f"{s.label} {i - 1}"[:60]
        s.key = k
        used_now.add(k)
        s.text = ast.get_source_segment(source, s.node) or ast.unparse(s.node)
        values[k] = float(s.value)
        if k not in old:
            new_params.append(s)
    # the code: each literal becomes a read of its parameter (whole numbers stay whole: int(v[...]))
    off = _offsets(source)
    raw = source.encode("utf-8")
    edits_at = []
    for s in sites:
        a = off[s.node.lineno - 1] + s.node.col_offset
        b = off[s.node.end_lineno - 1] + s.node.end_col_offset
        read = f'v["{s.key}"]'
        edits_at.append((a, b, (f"int({read})" if s.is_int else read).encode("utf-8")))
    for a, b, t in sorted(edits_at, reverse=True):
        raw = raw[:a] + t + raw[b:]
    out = raw.decode("utf-8")
    for s in new_params:
        hi = max(s.hi, float(s.value))
        lo = min(s.lo, float(s.value))
        spec = {"key": s.key, "label": s.label, "default": s.value, "min": lo, "max": hi, "step": s.step,
                "unit": s.unit, "group": "form", "feature": s.fid if s.fid != "setup" else "",
                "doc": f"{MARK} {s.fid} wrote {s.text}"}
        out = edits._insert_param(out, spec)
    # a parameter this lift made before whose number was written again outside the range it was given: the range
    # comes from the new number, by the same rule as a new site (nobody declared the old range; the lift did)
    for s in sites:
        if s.key not in old:
            continue
        f = edits._param_fields(old[s.key]["call"])
        try:
            lo, hi = (float(ast.literal_eval(f["min"])), float(ast.literal_eval(f["max"])))
        except (KeyError, ValueError, TypeError, SyntaxError):
            continue                                     # a limit written as an expression: the build validates it
        v = float(s.value)
        if lo - 1e-9 <= v <= hi + 1e-9:
            continue
        out = edits._set_param(out, {"param": s.key, "default": s.value, "min": min(s.lo, v, lo),
                                     "max": max(s.hi, v, hi), "doc": f"{MARK} {s.fid} wrote {s.text}"}, {})
    lines = _read_lines(ast.parse(out))
    done = [{"feature": s.fid, "from": s.text, "to": f'int(v["{s.key}"])' if s.is_int else f'v["{s.key}"]',
             "line": lines.get((s.fid, s.key))} for s in sites]
    return {"source": out, "params": [s.key for s in new_params], "values": values, "skipped": skipped,
            "sites": done}


def _read_lines(tree) -> dict:
    """{(method, key): the first line that reads v["key"] in that method} of a parsed source."""
    out: dict = {}
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for n in ast.walk(fn):
                k = _vread(n)
                if k is not None and (fn.name, k) not in out:
                    out[(fn.name, k)] = n.lineno
    return out


def unlift(source: str, keys: list | None = None) -> str:
    """The source with lifted parameters (all, or `keys`) put back as the literals they were: each read becomes the
    parameter's default as a literal (as written, when the default is still the number lifted), and the Param goes."""
    from . import edits
    source = featureprog.strip_partial(source)
    tree = ast.parse(source)
    old = _lifted(tree)
    want = [k for k in (keys or list(old)) if k in old]
    if keys and len(want) != len(keys):
        bad = [k for k in keys if k not in old]
        raise Refused("not lifted parameters: " + ", ".join(bad), "unlift takes keys of parameters lift made.")
    if not want:
        return source
    lits = {}
    for k in want:
        call = old[k]["call"]
        d = call.args[2] if len(call.args) > 2 else None
        try:
            dv = ast.literal_eval(d) if d is not None else None
        except ValueError:
            dv = None
        text = old[k]["text"]
        try:
            same = text and float(ast.literal_eval(text)) == float(dv)
        except (ValueError, TypeError, SyntaxError):
            same = False
        lits[k] = text if same else (repr(dv) if dv is not None else text)
    off = _offsets(source)
    raw = source.encode("utf-8")
    spans = []
    for n in ast.walk(tree):
        node, key = None, None
        if isinstance(n, ast.Call) and _name(n.func) == "int" and len(n.args) == 1 and _vread(n.args[0]) in lits:
            node, key = n, _vread(n.args[0])
        elif _vread(n) in lits:
            node, key = n, _vread(n)
        if node is None:
            continue
        a = off[node.lineno - 1] + node.col_offset
        b = off[node.end_lineno - 1] + node.end_col_offset
        spans.append((a, b, lits[key]))
    spans.sort()
    clean, last = [], -1
    for a, b, t in spans:                            # int(v["k"]) and the v["k"] inside it: the outer one only
        if a < last:
            continue
        clean.append((a, b, t))
        last = b
    for a, b, t in reversed(clean):
        raw = raw[:a] + t.encode("utf-8") + raw[b:]
    out = raw.decode("utf-8")
    for k in want:
        out = edits._delete_param(out, k)
    if keys is None or set(want) == set(old):        # everything put back: keep it so (no lift on the next update)
        out = _opt_out(out)
    return out


def _opt_out(source: str) -> str:
    if not enabled(source):
        return source
    tree = ast.parse(source)
    cls = featureprog._feature_class(tree)
    first = cls.body[0]
    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and len(cls.body) > 1:
        first = cls.body[1]
    lines = source.splitlines()
    ln = lines[first.lineno - 1]
    ind = ln[:len(ln) - len(ln.lstrip())]
    return "\n".join(lines[:first.lineno - 1] + [ind + OPT_OUT] + lines[first.lineno - 1:]) + "\n"


def opt_in(source: str) -> str:
    """The source without the opt-out line (lift runs again on the next update)."""
    return re.sub(r"^\s+" + re.escape(OPT_OUT) + r"\s*(#.*)?\n", "", source, flags=re.M)


def _vread(n):
    if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == "v" \
            and isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str):
        return n.slice.value
    return None


def _tidy_params(source: str) -> str:
    """Deleting the last parameters of a multi-line list leaves a line of spaces before `]`: take it out."""
    return re.sub(r",?\n[ \t]+\]", lambda m: "]" if m.group(0).strip(", \n\t") == "]" else m.group(0), source)
