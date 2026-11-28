"""The operations inside a feature written as code, for its property card.

A hand-made feature is one call Form Studio wrote (form/feature_redefine.py reads it back). A feature an agent wrote
is a method that can hold several operations: a fillet, a chamfer, a hole, a pattern, a boolean. ops() reads each one
from the source (static, no kernel) so the card shows it as its own section, the way a hand-made one is shown:

* kind and the source line, and the call as written;
* its numbers: each parameter it reads (v["..."], lifted from a literal by form/lift.py or declared by the
  design) with the value the head has. Changing one is a value draft: the kernel previews it at once and the feature
  rebuilds from the checkpoint of the feature before it (form/featureprog.py);
* the numbers it still writes as literals, each with why it was not lifted;
* what it acts on (the edges or faces a selector chooses), and whether they can be picked again on the stage.

Nothing is faked: a number that is not a parameter says so, and an edge set chosen by code says that re-picking it is
not offered, with the reason.
"""
from __future__ import annotations

import ast

from . import featureprog

KINDS = {
    "fillet": "fillet", "safe_fillet": "fillet", "variable_fillet": "fillet",
    "chamfer": "chamfer", "safe_chamfer": "chamfer",
    "Hole": "hole", "CounterBoreHole": "hole", "CounterSinkHole": "hole", "hole": "hole", "tapped_hole": "hole",
    "GridLocations": "pattern", "PolarLocations": "pattern", "HexLocations": "pattern", "Locations": "pattern",
    "pattern": "pattern", "linear_pattern": "pattern", "polar_pattern": "pattern",
    "shell": "shell", "offset": "shell", "hollow": "shell",
    "draft": "draft", "mirror": "mirror",
    "fuse": "boolean", "cut": "boolean", "intersect": "boolean", "safe_union": "boolean", "safe_cut": "boolean",
    "extrude": "extrude", "revolve": "revolve", "loft": "loft", "sweep": "sweep", "safe_loft": "loft",
    "Text": "text", "split": "split", "thicken": "thicken",
}
PRIMS = {"Box", "Cylinder", "Sphere", "Cone", "Torus", "Wedge", "Text", "extrude", "revolve", "loft", "sweep"}
NAMES = {"solid": "Solid", "move": "Move", "fillet": "Fillet", "chamfer": "Chamfer", "hole": "Hole", "pattern": "Pattern", "shell": "Shell",
         "draft": "Draft", "mirror": "Mirror", "boolean": "Boolean", "extrude": "Extrude", "revolve": "Revolve",
         "loft": "Loft", "sweep": "Sweep", "text": "Text", "split": "Split", "thicken": "Thicken"}
SELECTS = ("edges", "faces", "vertices", "wires", "filter_by", "group_by", "sort_by", "filter_by_position")
REPICK_WHY = ("Its edges are chosen by code ({sel}); picking them again on the stage is offered for hand-made "
              "features, whose picks are stored as queries. Change the selector in the source, or add the finish by "
              "hand (Model › Fillet) on picked edges.")


def _name(f) -> str:
    return f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")


def _vreads(node) -> list:
    out = []
    for n in ast.walk(node):
        if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == "v" \
                and isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str) and n.slice.value not in out:
            out.append(n.slice.value)
    return out


def _seg(source: str, node) -> str:
    s = ast.get_source_segment(source, node) or ast.unparse(node)
    s = " ".join(s.split())
    return s if len(s) <= 160 else s[:157] + "..."


def _selector(call) -> str:
    """The selector expression a finish acts on (a.edges().filter_by(Axis.Z)), or ""."""
    for a in list(call.args) + [k.value for k in call.keywords]:
        for n in ast.walk(a):
            if isinstance(n, ast.Call) and _name(n.func) in SELECTS:
                return ast.unparse(a)
    if isinstance(call.func, ast.Attribute):                       # body.fillet(...) style: what it is called on
        return ""
    return ""


def _is_shape_binop(n, flow_env) -> bool:
    return isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub, ast.BitAnd)) and flow_env(n)


def _contains(a, b) -> bool:
    return any(x is b for x in ast.walk(a))


def _moves_shape(n, flow) -> bool:
    try:
        return bool(flow.origins(n))
    except Exception:
        return False


def ops(source: str, fid: str, values: dict | None = None, params: list | None = None) -> list:
    """[{kind, name, line, call, params: [{key, label, value, unit}], literals: [{literal, why}], acts_on,
    repick: {available, why}, editable, why}] for the operations of feature `fid`, in source order."""
    from . import lift as lift_mod
    from . import lumps
    values = values or {}
    try:
        tree = ast.parse(featureprog.strip_partial(source))
    except SyntaxError:
        return []
    cls = featureprog._feature_class(tree)
    if cls is None:
        return []
    fn = next((n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == fid), None)
    if fn is None:
        return []
    pinfo = {}
    for p in params or []:
        k = p.get("key") if isinstance(p, dict) else getattr(p, "key", "")
        pinfo[k] = p if isinstance(p, dict) else {"key": k, "label": p.label, "unit": p.unit, "min": p.min,
                                                  "max": p.max, "step": p.step, "doc": p.doc}
    skipped = {}
    for s in lift_mod.plan(source, fid)["skipped"]:
        skipped.setdefault(s["line"], []).append(s)
    flow = lumps.Flow(fn).run()

    def shapey(n):
        try:
            return bool(flow.origins(n.left)) and bool(flow.origins(n.right))
        except Exception:
            return False
    found = []
    for n in ast.walk(fn):
        kind, call = None, None
        if isinstance(n, ast.Call):
            nm = _name(n.func)
            if nm in KINDS:
                kind, call = KINDS[nm], n
            elif nm == "range" and isinstance(n.func, ast.Name):
                par = next((c for c in ast.walk(fn) if isinstance(c, (ast.ListComp, ast.GeneratorExp))
                            and any(g.iter is n for g in c.generators)), None)
                if par is not None:
                    kind, call = "pattern", n
        elif _is_shape_binop(n, lambda b: shapey(b)):
            kind, call = "boolean", n
        elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mult) and isinstance(n.left, ast.Call) \
                and _name(n.left.func) in ("Pos", "Rot", "Location") and _moves_shape(n.right, flow):
            kind, call = "move", n
        if kind is None:
            continue
        found.append((n.lineno, n.col_offset, kind, call))
    # a solid made on its own (a = Box(...)) that no operation takes in: its sizes get a section too
    inside = set()
    for _l, _c, _k, call in found:
        for x in ast.walk(call):
            inside.add(id(x))
    for n in ast.walk(fn):
        if isinstance(n, ast.Call) and _name(n.func) in PRIMS and id(n) not in inside and _name(n.func) not in KINDS:
            found.append((n.lineno, n.col_offset, "solid", n))
            for x in ast.walk(n):
                inside.add(id(x))
    found.sort(key=lambda x: (x[0], x[1]))
    # a move or a solid inside a boolean is that boolean's (its sizes are in the boolean's section)
    found = [f for f in found if not (f[2] in ("move", "solid") and any(
        g is not f and g[2] == "boolean" and _contains(g[3], f[3]) for g in found))]
    out = []
    for line, _col, kind, call in found:
        keys = _vreads(call)
        rows = []
        for k in keys:
            p = pinfo.get(k) or {}
            rows.append({"key": k, "label": p.get("label") or k, "value": values.get(k), "unit": p.get("unit", ""),
                         "min": p.get("min"), "max": p.get("max"), "step": p.get("step"),
                         "lifted": str(p.get("doc") or "").startswith(lift_mod.MARK)})
        lits = [{"literal": s["literal"], "why": s["why"]} for ln in range(call.lineno, call.end_lineno + 1)
                for s in skipped.get(ln, [])]
        sel = _selector(call) if isinstance(call, ast.Call) else ""
        name = _name(call.func) if kind == "solid" else NAMES.get(kind, kind.capitalize())
        op = {"kind": kind, "name": name, "line": line,
              "call": _seg(source, call), "params": rows, "literals": lits, "acts_on": sel}
        if kind in ("fillet", "chamfer", "shell", "draft") and sel:
            op["repick"] = {"available": False, "why": REPICK_WHY.format(sel=sel)}
        elif kind in ("fillet", "chamfer"):
            op["repick"] = {"available": False, "why": "It acts on what the code hands it, not on picked edges."}
        if rows:
            op["editable"] = True
            op["why"] = ""
        elif kind == "boolean":
            op["editable"] = bool(rows)
            op["why"] = "Its sizes are those of the shapes it joins or cuts: their own sections hold them." if not rows else ""
        else:
            op["editable"] = False
            op["why"] = ("Every number in it is left as written: " + "; ".join(f"{x['literal']} ({x['why']})" for x in lits)
                         if lits else "It reads no number: it takes its sizes from the values before it.")
        out.append(op)
    return out
