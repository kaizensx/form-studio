"""The design-intent graph of a design source: what each parameter means, read from the code without a kernel.

    g = graph.of(source)
    g["params"]["wall"]   {"key", "label", "default", "min", "max", "step", "unit", "group", "feature", "role",
                           "axis", "frozen", "why", "uses": [{"feature", "call", "arg"}], "features": [...]}
    g["roles"]            {"wall": ["wall"], "height": ["height"], ...}
    g["features"]         {"box": {"label", "role", "reads": [...]}}
    g["relations"]        [{"kind": "ratio", "a": "wall", "b": "height", "why"}]

A role comes from, in order: the parameter's name and label (wall, rib thickness, clearance, M3 hole...), how the
code uses it (the amount of an extrude is a height, the third size of a Box is along Z, the radius of a fillet is a
fillet), and its unit. Each role says which of the three it came from ("why"), so a reader can tell a name read from
a usage read. Evidence class: "static" (read from the text).

frozen: a parameter that fixes how the part meets something else and must not move on its own: group "interface", a
clearance or fit, a hole or bore, or a parameter read only by a feature whose role is fit, access, mechanism or
interface (form/refine FROZEN_ROLES). Intent edits and automatic fixes never change a frozen parameter.
"""
from __future__ import annotations

import ast
import re

EVIDENCE = "static"
FROZEN_FEATURE_ROLES = ("fit", "access", "mechanism", "interface")
SIZE_ROLES = ("height", "width", "length", "depth", "diameter", "radius")
PARAM_FIELDS = ("key", "label", "default", "min", "max", "step", "unit", "group", "feature", "doc", "provenance")

# (role, pattern on "key label doc", the first match wins)
NAME_ROLES = [
    ("clearance", r"clearance|\bgap\b|\bplay\b|tolerance|\bfit\b|allowance|_gap\b|^gap|_play\b"),
    ("hinge_t", r"hinge.*(web|thick)|living hinge"),
    ("snap_y", r"(snap|hook|latch|cantilever).*(deflect|undercut|overlap|catch)|undercut"),
    ("snap_t", r"(snap|hook|latch|cantilever).*(thick|\bt\b)"),
    ("snap_l", r"(snap|hook|latch|cantilever).*(length|long|arm)"),
    ("rib_t", r"rib.*(thick|width|\bt\b)|^rib_t|rib_w"),
    ("rib_h", r"rib.*(height|depth|tall|\bh\b)|^rib_h"),
    ("draft", r"draft|taper angle"),
    ("insert_d", r"insert.*(hole|diam|bore|\bd\b)|heat.?set"),
    ("count", r"^(holes|bolts|screws|pins|slots|ribs|spokes|teeth|lugs|cells|cols|rows)$"),
    ("hole", r"(hole|bore|pilot|screw|bolt|shaft|\bpin\b|^pin_|_pin\b|thread|\btap\b|tapped|counterbore|cbore|clear_d|"
             r"socket)|(diam|_d\b).*(hole|bore|pilot|screw|bolt|pin)|^m[2-6](\.5)?_|\bm[2-6](\.5)?\b"),
    ("boss_d", r"(boss|post|standoff).*(diam|\bd\b|_d\b|outer|od)"),
    ("fillet", r"fillet|round|\bblend|edge.?r\b|_r\b|corner.*rad|radius.*(edge|corner)|^r_|^er\b"),
    ("chamfer", r"chamfer|bevel"),
    ("length", r"_leg\b|^leg\b|^leg_|wall_(leg|w|h|l|side|mount)\b"),
    ("wall", r"wall|thick|skin|shell|\bfloor\b|\bplate\b.*\bt\b|^t$|_t$|^t_"),
    ("count", r"count|number|^n_|_n$|^n$|teeth|copies|slots|holes$"),
    ("angle", r"angle|\bdeg|lean|tilt|twist|slope|incline|^taper"),
    ("height", r"height|tall|^h$|_h$|^h_|\bhigh\b"),
    ("width", r"width|^w$|_w$|^w_|wide"),
    ("length", r"length|^l$|_l$|^l_|long|span|reach"),
    ("depth", r"depth|deep"),
    ("diameter", r"diam|^d$|^d_|_d$|\bdia\b|\bod\b"),
    ("radius", r"radius|^r$"),
]
AXIS = {"height": "z", "depth": "z", "width": "x", "length": "y"}
# calls whose arguments say what a number is: (call name, positional index or keyword) -> (role, axis)
USE_ROLES = {
    ("extrude", 1): ("height", "z"), ("extrude", "amount"): ("height", "z"),
    ("Box", 0): ("width", "x"), ("Box", 1): ("length", "y"), ("Box", 2): ("height", "z"),
    ("Box", "length"): ("width", "x"), ("Box", "width"): ("length", "y"), ("Box", "height"): ("height", "z"),
    ("Cylinder", 0): ("radius", ""), ("Cylinder", "radius"): ("radius", ""),
    ("Cylinder", 1): ("height", "z"), ("Cylinder", "height"): ("height", "z"),
    ("Rectangle", 0): ("width", "x"), ("Rectangle", 1): ("length", "y"),
    ("RectangleRounded", 0): ("width", "x"), ("RectangleRounded", 1): ("length", "y"),
    ("RectangleRounded", 2): ("fillet", ""), ("Circle", 0): ("radius", ""),
    ("fillet", 1): ("fillet", ""), ("fillet", "radius"): ("fillet", ""),
    ("safe_fillet", 2): ("fillet", ""), ("safe_fillet", "radius"): ("fillet", ""),
    ("chamfer", 1): ("chamfer", ""), ("chamfer", "length"): ("chamfer", ""),
    ("safe_chamfer", 2): ("chamfer", ""), ("safe_chamfer", "length"): ("chamfer", ""),
    ("offset", "amount"): ("wall", ""), ("shell", 1): ("wall", ""), ("safe_shell", 1): ("wall", ""),
    ("safe_shell", "thickness"): ("wall", ""), ("Hole", 0): ("hole", ""), ("Hole", "radius"): ("hole", ""),
    ("PolarLocations", 1): ("count", ""), ("GridLocations", 2): ("count", ""), ("GridLocations", 3): ("count", ""),
}


def _const(n):
    if isinstance(n, ast.Constant):
        return n.value
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub) and isinstance(n.operand, ast.Constant):
        return -n.operand.value
    return None


def _call_name(c: ast.Call) -> str:
    f = c.func
    return f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")


def design_class(tree: ast.Module):
    for n in tree.body:
        if isinstance(n, ast.ClassDef):
            for b in n.bases:
                name = b.attr if isinstance(b, ast.Attribute) else getattr(b, "id", "")
                if name in ("Recipe", "FeatureDesign"):
                    return n
    return None


def params_of(cls: ast.ClassDef) -> list[dict]:
    """The literal Param(...) declarations of a design class, as dicts (fields form/recipes/base.py Param)."""
    out = []
    for n in cls.body:
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "params" for t in n.targets) \
                and isinstance(n.value, (ast.List, ast.Tuple)):
            for e in n.value.elts:
                if not (isinstance(e, ast.Call) and _call_name(e) == "Param"):
                    continue
                d = {"step": 0.1, "unit": "mm", "group": "form", "feature": "", "doc": "", "provenance": "assumed"}
                for i, a in enumerate(e.args[:len(PARAM_FIELDS)]):
                    d[PARAM_FIELDS[i]] = _const(a)
                for kw in e.keywords:
                    if kw.arg in PARAM_FIELDS:
                        d[kw.arg] = _const(kw.value)
                if isinstance(d.get("key"), str):
                    d["label"] = d.get("label") or d["key"]
                    d["line"] = e.lineno
                    out.append(d)
    return out


def features_of(cls: ast.ClassDef) -> dict:
    """{feature id: {"label", "role", "method"}} for @feature methods, or a plain Recipe's features list."""
    out = {}
    for n in cls.body:
        if isinstance(n, ast.FunctionDef):
            for dec in n.decorator_list:
                if isinstance(dec, ast.Call) and _call_name(dec) == "feature":
                    label = _const(dec.args[0]) if dec.args else n.name
                    role = next((_const(k.value) for k in dec.keywords if k.arg == "role"), "structure")
                    out[n.name] = {"label": label or n.name, "role": role or "structure", "method": n.name}
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "features" for t in n.targets) \
                and isinstance(n.value, (ast.List, ast.Tuple)):
            for e in n.value.elts:
                if isinstance(e, ast.Call) and _call_name(e) == "Feature" and len(e.args) >= 2:
                    fid = _const(e.args[0])
                    if isinstance(fid, str):
                        role = _const(e.args[2]) if len(e.args) > 2 else next(
                            (_const(k.value) for k in e.keywords if k.arg == "role"), "structure")
                        out[fid] = {"label": _const(e.args[1]) or fid, "role": role or "structure", "method": "build"}
    return out


def _reads(fn: ast.FunctionDef):
    """(key, call name, argument) for every v["key"] read in a method; call "" when it is not inside a call."""
    if len(fn.args.args) < 2:
        return []
    vn = fn.args.args[1].arg
    parent = {}
    for p in ast.walk(fn):
        for c in ast.iter_child_nodes(p):
            parent[c] = p
    out = []
    for x in ast.walk(fn):
        if not (isinstance(x, ast.Subscript) and isinstance(x.value, ast.Name) and x.value.id == vn
                and isinstance(x.slice, ast.Constant) and isinstance(x.slice.value, str)):
            continue
        node, call, arg = x, "", None
        while node in parent:
            up = parent[node]
            if isinstance(up, ast.Call) and node is not up.func:
                call = _call_name(up)
                if node in up.args:
                    arg = up.args.index(node)
                else:
                    arg = next((k.arg for k in up.keywords if k.value is node), None)
                break
            if isinstance(up, ast.keyword):
                node = up
                continue
            node = up
        out.append((x.slice.value, call, arg))
    return out


def _name_role(p: dict) -> tuple[str, str]:
    """The role a parameter's key names, else the role its label names (the key is what the code was written with)."""
    key, label = str(p["key"]).lower(), str(p.get("label") or "").lower()
    for text, what in ((key, "name"), (label, "label")):
        for role, pat in NAME_ROLES:
            if re.search(pat, text):
                return role, f"its {what} ({p['key'] if what == 'name' else p['label']!r})"
    return "", ""


def of(source: str) -> dict:
    """The intent graph of a design source (see the module docstring). Never raises for text: a source that does not
    parse, or has no design class, gives an empty graph with "error"."""
    try:
        tree = ast.parse(source or "")
    except SyntaxError as e:
        return {"params": {}, "roles": {}, "features": {}, "relations": [], "error": f"SyntaxError: {e.msg}",
                "evidence": EVIDENCE}
    cls = design_class(tree)
    if cls is None:
        return {"params": {}, "roles": {}, "features": {}, "relations": [], "error": "no design class",
                "evidence": EVIDENCE}
    feats = features_of(cls)
    params = {p["key"]: dict(p) for p in params_of(cls)}
    uses: dict = {k: [] for k in params}
    for fn in cls.body:
        if not isinstance(fn, ast.FunctionDef):
            continue
        fid = fn.name if fn.name in feats else ("build" if fn.name == "build" else "")
        if not fid and fn.name not in ("setup", "derived", "constraints"):
            continue
        for key, call, arg in _reads(fn):
            if key in uses:
                uses[key].append({"feature": fid or fn.name, "call": call, "arg": arg})
        if fid in feats:
            feats[fid]["reads"] = sorted({k for k, _c, _a in _reads(fn) if k in params})
    for k, p in params.items():
        role, why = _name_role(p)
        axis = AXIS.get(role, "")
        use_role = next((USE_ROLES[(u["call"], u["arg"])] for u in uses[k] if (u["call"], u["arg"]) in USE_ROLES), None)
        if not role and use_role:
            role, why = use_role[0], f"how the code uses it ({next(u['call'] for u in uses[k] if (u['call'], u['arg']) in USE_ROLES)})"
        if use_role and use_role[1] and role in SIZE_ROLES:
            axis = use_role[1]
        if not role:
            unit = (p.get("unit") or "").lower()
            role, why = (("angle", "its unit (deg)") if unit in ("deg", "°") else
                         ("count", "its unit (a count)") if unit in ("", "x", "count", "pcs") else ("size", "no clearer sign"))
        used_by = sorted({u["feature"] for u in uses[k]} | ({p["feature"]} if p.get("feature") else set()))
        froles = {feats[f]["role"] for f in used_by if f in feats}
        frozen, fwhy = False, ""
        if p.get("group") == "interface":
            frozen, fwhy = True, "group interface"
        elif role in ("clearance", "hole", "insert_d"):
            frozen, fwhy = True, f"a {role.replace('_d', '')} sets how the part meets another"
        elif froles and froles <= set(FROZEN_FEATURE_ROLES):
            frozen, fwhy = True, "read only by " + "/".join(sorted(froles)) + " features"
        p.update(role=role, axis=axis, why=why, uses=uses[k], features=used_by, frozen=frozen, frozen_why=fwhy,
                 structural=bool(froles & {"structure"}) or not froles)
    roles: dict = {}
    for k, p in params.items():
        roles.setdefault(p["role"], []).append(k)
    relations = []
    for w in roles.get("wall", []):
        for h in roles.get("height", []) + roles.get("width", []) + roles.get("length", []):
            if set(params[w]["features"]) & set(params[h]["features"]):
                relations.append({"kind": "ratio", "a": w, "b": h, "why": "read in the same feature"})
    for r in roles.get("rib_t", []):
        for w in roles.get("wall", []):
            relations.append({"kind": "ratio", "a": r, "b": w, "why": "a rib stands on the wall"})
    for f in roles.get("fillet", []):
        for w in roles.get("wall", []):
            if set(params[f]["features"]) & set(params[w]["features"]) or len(roles.get("wall", [])) == 1:
                relations.append({"kind": "ratio", "a": f, "b": w, "why": "a corner radius follows the wall"})
    return {"params": params, "roles": roles, "features": feats, "relations": relations, "evidence": EVIDENCE,
            "class": cls.name}


def values_of(g: dict, values: dict | None = None) -> dict:
    """The graph's defaults overlaid with the values given."""
    out = {k: p.get("default") for k, p in g["params"].items()}
    out.update({k: v for k, v in (values or {}).items() if k in out})
    return out
