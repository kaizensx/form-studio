"""The edit protocol: change a design by naming what changes, not by sending the file again.

    edits.apply(source, ops)                    -> (new source, what changed)       plain text and syntax trees
    edits.canonical(st, p)                      -> the head's source in canonical form (form/canon.py), kernel-checked
    edits.edit(st, p, ops, expect_head=...)     -> one build, one revision

An op is a dict with "op" and one target:

    {"op": "replace", "feature": "holes", "code": "def holes(self, v, body): ..."}     one feature method
    {"op": "replace", "def": "poly", "code": "def poly(pts, L): ..."}                  a helper or another method
    {"op": "replace", "find": "amount=L", "with": "amount=-L"}                        text found once (see find_replace)
    {"op": "insert",  "feature": "ribs", "code": "...", "after": "body", "label": "Ribs", "role": "structure"}
    {"op": "insert",  "def": "ring", "code": "def ring(r): ..."}                       a new helper (or method: self);
                                                                                      code may hold several helpers
    {"op": "insert",  "param": {"key": "rib_t", "label": "Rib", "default": 2, "min": 1, "max": 4}}
    {"op": "delete",  "feature": "ribs"} | {"op": "delete", "def": "ring"} | {"op": "delete", "param": "rib_t"}
    {"op": "set_param", "param": "wall", "value": 2.4}                                 this revision's value
    {"op": "set_param", "param": "wall", "default": 2.4, "min": 1.2}                   the declaration (and the value)
    {"op": "suppress", "feature": "ribs"} | {"op": "restore", "feature": "ribs"}       in the source, built or not
    {"op": "move", "feature": "ribs", "after": "body"} | "before": ...                 the build order
    {"op": "rename", "feature": "ribs", "label": "Stiffening ribs", "id": "stiffeners"}  label, id or both
    {"op": "eject"}                                                                    a built-in recipe becomes code

eject is an edit of its own (form/eject.py): a project made from a built-in recipe is parameter-only until it is
ejected into a design source, built once and accepted only when it keeps the solid.

The last four are the feature tree's ops (form/modelling.py, which says when each is refused).

Every problem is reported at once. Ops apply in order to the same text, so a later op sees what an earlier one did.
apply() is all or nothing unless partial=True; edit() applies the ops that can be applied and returns the others
in "failed" (partial_ops=False: all or nothing). edit() is the one way code features are added and changed:
add_feature(kind="code") and update_design(feature=) are an insert or replace op through it.

A plain Recipe is edited in its canonical form: canonical() lifts it, builds the lifted source once and accepts it
only when volume, face count and bounding box equal the head's (computed, 1e-6 relative volume, 1e-4 mm box). That
build leaves a checkpoint per feature, so the edit that follows builds only what it changed. A lift that does not
hold falls back to the skeleton form, then to the source as it is (text, def and param ops still work).
"""
from __future__ import annotations

import ast
import json
import re
import textwrap

from . import canon, featureprog

OPS = ("replace", "insert", "delete", "set_param", "suppress", "restore", "move", "rename", "split", "lift", "unlift")
VERIFIED_OPS = ("split", "lift", "unlift")   # accepted only when the design builds the same solid (computed)
PARAM_FIELDS = ("key", "label", "default", "min", "max", "step", "unit", "group", "feature", "doc", "provenance")
#: the keys each op reads besides "op", by kind and (replace, insert, delete) by target; anything else is refused by
#: name at the MCP entry (form/argcheck/design.py), never dropped
OP_KEYS = {
    ("replace", "feature"): ("feature", "code"), ("replace", "def"): ("def", "code"),
    ("replace", "find"): ("find", "with", "all"),
    ("insert", "feature"): ("feature", "code", "after", "label", "role"), ("insert", "def"): ("def", "code", "after"),
    ("insert", "param"): ("param",),
    ("delete", "feature"): ("feature",), ("delete", "def"): ("def",), ("delete", "param"): ("param",),
    "set_param": ("param", "value") + PARAM_FIELDS[1:],
    "suppress": ("feature",), "restore": ("feature",), "move": ("feature", "after", "before"),
    "rename": ("feature", "label", "id"), "split": ("feature",), "lift": ("feature",), "unlift": ("params",),
    "eject": (),
}
TARGETS = ("feature", "def", "find", "param")


def op_keys(op: dict) -> tuple:
    """The keys op may hold (with "op"), from its kind and, for replace, insert and delete, its target. An op whose
    kind or target is not known: every key any op of that kind reads (its own refusal names the kind or target)."""
    kind = op.get("op")
    if kind in ("replace", "insert", "delete"):
        t = [k for k in TARGETS if k in op]
        if len(t) == 1 and (kind, t[0]) in OP_KEYS:
            return ("op",) + OP_KEYS[(kind, t[0])]
        return ("op",) + tuple(dict.fromkeys(x for k, ks in OP_KEYS.items() if isinstance(k, tuple) and k[0] == kind
                                             for x in ks))
    return ("op",) + OP_KEYS.get(kind, ())
VERIFY_VERSION = 1
BUILTIN = "a built-in building block (eject it to edit its code)"


def _err(msg: str, hint: str = "", **extra):
    from .studio import StudioError
    return StudioError(msg, hint, **extra)


class _Bad(Exception):
    def __init__(self, msg: str, hint: str = ""):
        super().__init__(msg)
        self.hint = hint


# ---- functions by name ---------------------------------------------------------------------------------------------

def _class(tree):
    c = featureprog._feature_class(tree)
    if c is not None:
        return c
    found = [n for n in tree.body if isinstance(n, ast.ClassDef)]
    recipe = [n for n in found if any(featureprog._base_name(b) in ("Recipe", "FeatureDesign") for b in n.bases)]
    return (recipe or found or [None])[-1]


def _find_def(tree, name: str):
    """(node, in class?) of a function by name: `poly`, `Design.derived` or a bare method name."""
    cls = _class(tree)
    if "." in name:
        cname, name = name.split(".", 1)
        cls = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cname), None)
        if cls is None:
            return None, False
        hit = [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
        return (hit[-1], True) if hit else (None, True)
    hit = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    if hit:
        return hit[-1], False
    if cls is not None:
        hit = [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
        if hit:
            return hit[-1], True
    return None, False


def _span(n) -> tuple[int, int]:
    return min([d.lineno for d in getattr(n, "decorator_list", [])] + [n.lineno]), n.end_lineno


def _indent_of(line: str) -> str:
    return line[:len(line) - len(line.lstrip())]


def _one_def(code: str, name: str):
    code, fn, _others = _def_block(code, name)
    return code, fn


def _def_block(code: str, name: str):
    """(code, the function `name`, the names of the other functions in it): one function definition, or a block of
    helpers (several defs, and the module-level names they use, such as a cache `_CROWN = {}`) one of which is
    `name`."""
    code = textwrap.dedent(code or "").strip("\n")
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        raise _Bad(f"the code for {name} does not parse: {e.msg} (line {e.lineno})")
    fns = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    want = name.split(".")[-1]
    hit = [n for n in fns if n.name == want]
    if not fns:
        raise _Bad(f"the code for {name} holds no function definition", f"Send `def {want}(...): ...`.")
    if not hit:
        names = ", ".join(n.name for n in fns)
        raise _Bad(f"the code defines {names}, but the op names {name}",
                   f"Name the op after one of them (\"def\": \"{fns[0].name}\"), or rename the function.")
    if len(hit) > 1:
        raise _Bad(f"the code defines {want} twice")
    fn = hit[0]
    if len(tree.body) > 1:
        selfish = {bool(n.args.args) and n.args.args[0].arg == "self" for n in fns}
        if len(selfish) > 1:
            raise _Bad(f"the code for {name} mixes methods (self) and module helpers",
                       "Send methods and module helpers as separate def ops.")
        if True in selfish and len(fns) != len(tree.body):
            raise _Bad(f"the code for {name} holds methods and other statements",
                       "Methods go into the class one def at a time; module-level names go with helpers.")
    return code, fn, [n.name for n in fns if n is not fn]


def _replace_def(source: str, name: str, code: str) -> str:
    tree = ast.parse(source)
    node, _in = _find_def(tree, name)
    if node is None:
        raise _Bad(f"no function “{name}” in this design", "Functions: " + ", ".join(_def_names(tree)) + ".")
    code, _fn, others = _def_block(code, name)
    for o in others:                                  # a block that also brings another helper: it replaces that one
        if _find_def(ast.parse(source), o)[0] is not None:
            source = _delete_def(source, o)
    tree = ast.parse(source)
    node, _in = _find_def(tree, name)
    lines = source.splitlines()
    a, b = _span(node)
    new = textwrap.indent(code, _indent_of(lines[node.lineno - 1])).splitlines()
    return "\n".join(lines[:a - 1] + new + lines[b:]) + "\n"


def _def_names(tree) -> list:
    out = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    c = _class(tree)
    if c is not None:
        out += [n.name for n in c.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    return out


def _insert_def(source: str, name: str, code: str, after: str = "") -> str:
    tree = ast.parse(source)
    if _find_def(tree, name)[0] is not None:
        raise _Bad(f"the design already has a function “{name}”", "Use replace, or pick another name.")
    code, fn, others = _def_block(code, name)
    there = [o for o in others if _find_def(tree, o)[0] is not None]
    if there:
        raise _Bad(f"the design already has {', '.join(there)}, which the code for {name} defines again",
                   "Send that one as a replace op, or leave it out of this block.")
    lines = source.splitlines()
    cls = _class(tree)
    method = bool(fn.args.args) and fn.args.args[0].arg == "self"
    if after:
        node, in_cls = _find_def(tree, after)
        if node is None:
            raise _Bad(f"no function “{after}” to put {name} after")
        end = _span(node)[1]
        new = [""] + textwrap.indent(code, _indent_of(lines[node.lineno - 1])).splitlines()
        return "\n".join(lines[:end] + new + lines[end:]) + "\n"
    if method:
        if cls is None:
            raise _Bad(f"{name} takes self, but the design has no class to put it in")
        ind = featureprog._class_indent(lines, cls)
        feats = featureprog.method_spans(source)
        first = min((a for a, _b in feats.values()), default=None)
        if first:                                         # before the first feature: helpers stay out of the build order
            new = textwrap.indent(code, ind).splitlines() + [""]
            return "\n".join(lines[:first - 1] + new + lines[first - 1:]) + "\n"
        new = [""] + textwrap.indent(code, ind).splitlines()
        return "\n".join(lines[:cls.end_lineno] + new + lines[cls.end_lineno:]) + "\n"
    at = (_span(cls)[0] - 1) if cls is not None else len(lines)
    while at > 0 and not lines[at - 1].strip():
        at -= 1
    new = ["", ""] + code.splitlines() + ["", ""]
    rest = lines[at:]
    while rest and not rest[0].strip():
        rest = rest[1:]
    return "\n".join(lines[:at] + new + rest) + "\n"


def _delete_def(source: str, name: str) -> str:
    tree = ast.parse(source)
    node, _in = _find_def(tree, name)
    if node is None:
        raise _Bad(f"no function “{name}” in this design")
    lines = source.splitlines()
    a, b = _span(node)
    while a > 1 and not lines[a - 2].strip():
        a -= 1
    return "\n".join(lines[:a - 1] + lines[b:]) + "\n"


# ---- parameters ----------------------------------------------------------------------------------------------------

def _param_calls(tree) -> tuple[object, dict]:
    """(the `params = [...]` list node, {key: its Param(...) call}) of the design class."""
    cls = _class(tree)
    if cls is None:
        return None, {}
    for n in cls.body:
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "params" for t in n.targets) \
                and isinstance(n.value, (ast.List, ast.Tuple)):
            calls = {}
            for e in n.value.elts:
                if isinstance(e, ast.Call) and featureprog._base_name(e.func) == "Param":
                    k = e.args[0] if e.args else next((x.value for x in e.keywords if x.arg == "key"), None)
                    if isinstance(k, ast.Constant) and isinstance(k.value, str):
                        calls[k.value] = e
            return n.value, calls
    return None, {}


def _offsets(source: str) -> list:
    out, at = [], 0
    for ln in source.splitlines(keepends=True):
        out.append(at)
        at += len(ln.encode("utf-8"))
    return out


def _cut(source: str, node, new: str) -> str:
    """source with the text of one syntax node replaced."""
    raw = source.encode("utf-8")
    off = _offsets(source)
    a = off[node.lineno - 1] + node.col_offset
    b = off[node.end_lineno - 1] + node.end_col_offset
    return (raw[:a] + new.encode("utf-8") + raw[b:]).decode("utf-8")


def _param_fields(call) -> dict:
    out = {}
    for i, a in enumerate(call.args):
        if i < len(PARAM_FIELDS):
            out[PARAM_FIELDS[i]] = a
    for k in call.keywords:
        if k.arg:
            out[k.arg] = k.value
    return out


def _param_text(fields: dict) -> str:
    """Param(...) from {field: value or syntax node}: positional up to the last field given, as designs write it."""
    def lit(v):
        return ast.unparse(v) if isinstance(v, ast.AST) else repr(v)
    defaults = {"step": 0.1, "unit": "mm", "group": "form", "feature": "", "doc": "", "provenance": "assumed"}
    last = max(i for i, f in enumerate(PARAM_FIELDS) if f in fields)
    args = []
    for f in PARAM_FIELDS[:last + 1]:
        if f in fields:
            args.append(lit(fields[f]))
        elif f in defaults:
            args.append(repr(defaults[f]))
        else:
            raise _Bad(f"a parameter needs {f}")
    return "Param(" + ", ".join(args) + ")"


def _num(x, what: str) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or x != x or x in (float("inf"), float("-inf")):
        raise _Bad(f"{what} must be a finite number")
    return float(x)


def _g(x: float):
    return int(x) if float(x).is_integer() and abs(x) < 1e15 else x


def _set_param(source: str, op: dict, values: dict) -> str:
    key = op.get("param")
    if not isinstance(key, str) or not key:
        raise _Bad("set_param needs param: the parameter's key")
    tree = ast.parse(source)
    _lst, calls = _param_calls(tree)
    decl = {f: op[f] for f in PARAM_FIELDS[1:] if f in op}
    if "value" not in op and not decl:
        raise _Bad(f"set_param {key} changes nothing", "Give value (this revision's value) or default, min, max, "
                   "step, label, unit, group, feature, doc (the declaration).")
    if "value" in op:
        values[key] = _num(op["value"], f"{key}: value")
    elif "default" in decl:
        values[key] = _num(decl["default"], f"{key}: default")
    for f in ("default", "min", "max", "step"):
        if f in decl:
            decl[f] = _g(_num(decl[f], f"{key}: {f}"))
    if not decl:
        if calls and key not in calls:
            raise _Bad(f"no parameter “{key}”", "Parameters: " + ", ".join(calls) + ".")
        return source
    if key not in calls:
        raise _Bad(f"no parameter “{key}” declared as Param(\"{key}\", ...) in params",
                   "Parameters: " + ", ".join(calls) + ". insert adds one.")
    fields = {**_param_fields(calls[key]), **decl}
    lo = fields.get("min"), fields.get("max")
    try:
        lo = [float(ast.literal_eval(x)) if isinstance(x, ast.AST) else float(x) for x in lo]
        if lo[0] > lo[1]:
            raise _Bad(f"{key}: min {lo[0]:g} is above max {lo[1]:g}")
        v = values.get(key)
        if v is not None and not (lo[0] - 1e-9 <= v <= lo[1] + 1e-9):
            raise _Bad(f"{key} = {v:g} is outside {lo[0]:g} to {lo[1]:g}", "Widen min or max in the same op.")
    except (ValueError, TypeError, SyntaxError):
        pass                                             # a limit written as an expression: the build validates it
    return _cut(source, calls[key], _param_text(fields))


def _insert_param(source: str, spec) -> str:
    if not isinstance(spec, dict) or not isinstance(spec.get("key"), str):
        raise _Bad("insert param needs {key, label, default, min, max} (and step, unit, group, feature, doc)")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,47}", spec["key"]):
        raise _Bad(f"“{spec['key']}” cannot be a parameter key")
    unknown = [k for k in spec if k not in PARAM_FIELDS]
    if unknown:
        raise _Bad("unknown parameter field(s): " + ", ".join(unknown), "Fields: " + ", ".join(PARAM_FIELDS) + ".")
    f = dict(spec)
    f.setdefault("label", spec["key"].replace("_", " ").capitalize())
    for k in ("default", "min", "max"):
        if k not in f:
            raise _Bad(f"parameter {spec['key']} needs {k}")
        f[k] = _g(_num(f[k], f"{spec['key']}: {k}"))
    if "step" in f:
        f["step"] = _g(_num(f["step"], f"{spec['key']}: step"))
    if not f["min"] <= f["default"] <= f["max"]:
        raise _Bad(f"{spec['key']}: default {f['default']:g} is outside {f['min']:g} to {f['max']:g}")
    tree = ast.parse(source)
    lst, calls = _param_calls(tree)
    if lst is None:
        raise _Bad("the design has no literal `params = [...]` list to add a parameter to",
                   "Add it with a text replace on the params line.")
    if spec["key"] in calls:
        if param_read(source, spec["key"]):
            raise _Bad(f"parameter “{spec['key']}” already exists", "Use set_param to change it.")
        # left behind by a feature that was deleted (nothing reads it): the new declaration takes its place
        source = _delete_param(source, spec["key"])
        lst, calls = _param_calls(ast.parse(source))
    text = _param_text(f)
    if not lst.elts:
        return _cut(source, lst, "[" + text + "]")
    last = lst.elts[-1]
    lines = source.splitlines()
    ind = _indent_of(lines[last.lineno - 1])
    one_line = lst.lineno == lst.end_lineno
    sep = ", " if one_line else ",\n" + ind
    return _cut(source, last, ast.get_source_segment(source, last) + sep + text)


def param_read(source: str, key: str) -> bool:
    """Whether anything but the params list names this parameter (v["key"], v.get("key"), a string in a helper)."""
    tree = ast.parse(source)
    lst, _calls = _param_calls(tree)
    skip = {id(n) for n in ast.walk(lst)} if lst is not None else set()
    return any(isinstance(n, ast.Constant) and n.value == key and id(n) not in skip for n in ast.walk(tree))


def orphan_params(source: str, fid: str) -> list:
    """The parameters that belonged to feature fid (its group or feature field, or lifted from it) and that nothing
    reads now."""
    tree = ast.parse(source)
    _lst, calls = _param_calls(tree)
    out = []
    for key, call in calls.items():
        fl = _param_fields(call)

        def text(name):
            v = fl.get(name)
            return v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else ""
        mine = fid in (text("group"), text("feature")) or text("doc").startswith(f"Lifted from the code: {fid} wrote") \
            or key.startswith(fid + "_")
        if mine and not param_read(source, key):
            out.append(key)
    return out


def prune_orphans(source: str, fid: str) -> tuple:
    """(source, removed keys): the parameters a deleted feature leaves unread go with it, so the feature can be
    added again under the same name (its parameters would otherwise "already exist")."""
    removed = orphan_params(source, fid)
    for k in removed:
        source = _delete_param(source, k)
    return source, removed


def _delete_param(source: str, key) -> str:
    tree = ast.parse(source)
    lst, calls = _param_calls(tree)
    if not isinstance(key, str) or key not in calls:
        raise _Bad(f"no parameter “{key}”", "Parameters: " + ", ".join(calls) + ".")
    elts = lst.elts
    i = elts.index(calls[key])
    raw = source.encode("utf-8")
    off = _offsets(source)

    def pos(n, end=False):
        return off[(n.end_lineno if end else n.lineno) - 1] + (n.end_col_offset if end else n.col_offset)
    if i + 1 < len(elts):
        a, b = pos(elts[i]), pos(elts[i + 1])
    elif i:
        a, b = pos(elts[i - 1], True), pos(elts[i], True)
    else:
        a, b = pos(elts[i]), pos(elts[i], True)
    return (raw[:a] + raw[b:]).decode("utf-8")


# ---- applying ops --------------------------------------------------------------------------------------------------

def _targets(op: dict) -> list:
    return [k for k in ("feature", "def", "find", "param") if k in op]


def _apply_one(source: str, op: dict, values: dict, notes: list | None = None, pruned: set | None = None) -> str:
    if not isinstance(op, dict):
        raise _Bad("an op is an object: {op, target, ...}")
    kind = op.get("op")
    if kind not in OPS:
        raise _Bad(f"unknown op “{kind}”", "Ops: " + ", ".join(OPS) + ".")
    if kind == "set_param":
        return _set_param(source, op, values)
    if kind == "split":
        from . import lumps
        if not featureprog.is_feature_design(source):
            raise _Bad("split works on a design written as features")
        try:
            return lumps.split(source, str(op.get("feature") or ""))[0]
        except lumps.Refused as e:
            raise _Bad(f"split: {e}", e.hint)
    if kind in ("lift", "unlift"):
        from . import lift as lift_mod
        try:
            if kind == "lift":
                return lift_mod.lift(source, feature=op.get("feature") or None)["source"]
            return lift_mod.unlift(source, keys=op.get("params") or None)
        except lift_mod.Refused as e:
            raise _Bad(f"{kind}: {e}", e.hint)
    if kind in ("suppress", "restore", "move", "rename"):
        from . import modelling
        if not featureprog.is_feature_design(source):
            raise _Bad(f"{kind} works on a design written as features",
                       "get_design_source shows the canonical form; a design that stays as written has no tree.")
        return modelling.apply_tree_op(source, op)
    t = _targets(op)
    if len(t) != 1:
        raise _Bad(f"{kind} needs exactly one target", "feature, def, find (replace only) or param.")
    t = t[0]
    from .studio import StudioError
    try:
        if t == "feature":
            fid = op["feature"]
            if not featureprog.is_feature_design(source):
                raise _Bad(f"this design has no feature methods, so “{fid}” cannot be addressed",
                           "Use a def or find target, or send the design as a FeatureDesign with update_design.")
            if kind == "replace":
                return featureprog.replace_feature(source, fid, op.get("code", ""))
            if kind == "insert":
                return featureprog.insert_feature(source, fid, op.get("code", ""), op.get("label", ""),
                                                  op.get("role", "structure"), op.get("after", ""))
            out, gone = prune_orphans(featureprog.delete_feature(source, fid), fid)
            if pruned is not None:
                pruned.update(gone)
            return out
        if t == "def":
            if kind == "replace":
                return _replace_def(source, op["def"], op.get("code", ""))
            if kind == "insert":
                return _insert_def(source, op["def"], op.get("code", ""), op.get("after", ""))
            return _delete_def(source, op["def"])
        if t == "param":
            if kind == "insert":
                return _insert_param(source, op["param"])
            if kind == "delete":
                if pruned and op["param"] in pruned and op["param"] not in _param_calls(ast.parse(source))[1]:
                    return source                    # it went with its feature, earlier in this list
                return _delete_param(source, op["param"])
            raise _Bad("replace does not take a param", "Use set_param to change a parameter.")
        if kind != "replace":
            raise _Bad(f"{kind} does not take find", "Text is changed with replace: {find, with}.")
        old, new = op.get("find"), op.get("with")
        if not isinstance(old, str) or not old.strip() or not isinstance(new, str):
            raise _Bad("replace by text needs find (non-empty) and with")
        return find_replace(source, old, new, bool(op.get("all")), notes)
    except StudioError as e:
        raise _Bad(str(e), e.hint)


# ---- text ops: found as written, or as the code now reads ----------------------------------------------------------
#
# The text an agent remembers is often not the text the design holds now: create and update lift every number in a
# feature into a parameter (form/lift.py: `z0 - 1` is saved as `z0 - v["water_jackets_pos_z_offset"]`), and a method
# copied out of a class loses four spaces of indentation. A find that is not there as written is looked for again
# with indentation and spacing ignored, a quote as either quote, and each number as itself or as the read of the
# parameter it was lifted into. Found once that way, the with text is indented as the lines it replaces, and a number
# that stands for a lifted parameter in the found text stays that parameter's read. Not found: the nearest lines and
# how they differ, in the one message.

_TOK = re.compile(r"""(?P<str>"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')"""
                  r"|(?P<num>(?<![\w.])(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?(?![\w.]))"
                  r"|(?P<word>[A-Za-z_]\w*)|(?P<nl>[ \t]*\r?\n)|(?P<ws>[ \t]+)|(?P<other>.)", re.S)
_WS = r"[ \t]*"


def _tokens(text: str) -> list:
    return [(m.lastgroup, m.group(0)) for m in _TOK.finditer(text)]


def _lifted_reads(source: str) -> dict:
    """{number: [keys]} of the parameters lift made, by the literal each was lifted from and its default now."""
    from . import lift as lift_mod
    try:
        old = lift_mod._lifted(ast.parse(source))
    except (SyntaxError, ValueError):
        return {}
    out: dict = {}
    for k, info in old.items():
        nums = set()
        for t in (info.get("text"), (_param_fields(info["call"]).get("default") if info.get("call") else None)):
            try:
                nums.add(float(ast.literal_eval(t)))
            except (ValueError, TypeError, SyntaxError):
                pass
        for x in nums:
            out.setdefault(x, []).append(k)
    return out


def _num_pattern(tok: str, reads: dict, i: int) -> str:
    x = float(tok)
    lit = (rf"{int(x)}(?:\.0*)?" if x.is_integer() and abs(x) < 1e15 else re.escape(tok)) + r"(?![\w.])"
    alts = [lit]
    for k in reads.get(x, []):
        q = re.escape(k)
        alts += [rf"int\(v\[[\"']{q}[\"']\]\)", rf"v\[[\"']{q}[\"']\]"]
    return rf"(?P<n{i}>(?<![\w.])(?:" + "|".join(alts) + "))"


def _loose(find: str, reads: dict) -> tuple:
    """(compiled pattern, {group: the number as written}, anchored) for find with indentation, spacing, quotes and
    lifted numbers let go. anchored: find starts at the start of a line (it begins with indentation)."""
    toks = _tokens(find.rstrip(" \t\r\n"))
    anchored = bool(toks) and toks[0][0] == "ws"
    word = ("word", "num")
    out: list = []
    nums: dict = {}
    prev = None                                        # the kind of the last token written, None after a line break
    prev_text = ""
    for i, (kind, text) in enumerate(toks):
        nxt = toks[i + 1][0] if i + 1 < len(toks) else None
        if kind == "nl":
            out.append(_WS + r"\r?\n" + _WS)
            prev, prev_text = None, ""
            continue
        if kind == "ws":
            out.append(r"[ \t]+" if prev in word and nxt in word else _WS)
            continue
        tight = (prev in word and text in "([.") or prev_text == "." or (prev in word and kind in word)
        if prev is not None and out and out[-1] not in (_WS, r"[ \t]+") and not tight:
            out.append(_WS)                            # `a=b` finds `a = b`; `f(`, `x[` and `a.b` stay tight
        if kind == "num":
            g = f"n{len(nums)}"
            nums[g] = text
            out.append(_num_pattern(text, reads, len(nums) - 1))
        elif kind == "str":
            out.append(r"[\"']" + re.escape(text[1:-1]) + r"[\"']")
        elif kind == "word":
            out.append((r"(?<!\w)" if not out or out[-1] in (_WS,) else "") + re.escape(text)
                       + (r"(?!\w)" if nxt is None else ""))
        else:
            out.append(re.escape(text))
        prev, prev_text = kind, text
    parts: list = []
    for x in out:                                      # one run of optional blanks, never two in a row
        if x == _WS and parts and parts[-1].endswith(_WS):
            continue
        if x.startswith(_WS) and parts and parts[-1] == _WS:
            parts.pop()
        parts.append(x)
    return re.compile((r"(?m)^" if anchored else "") + "".join(parts)), nums, anchored


def _indent_width(line: str) -> int:
    return len(line) - len(line.lstrip(" \t"))


def _fit(new: str, find: str, found: str, anchored: bool, reads_by_lit: dict) -> str:
    """The with text indented as the found lines are, and each literal that stood for a lifted parameter in the found
    text written as that parameter's read again."""
    fl, ml = find.split("\n"), found.split("\n")
    delta = 0
    for k in range(min(len(fl), len(ml))):
        if (k or anchored) and fl[k].strip():
            delta = _indent_width(ml[k]) - _indent_width(fl[k])
            break
    lines = new.split("\n")
    for j, ln in enumerate(lines):
        if (j == 0 and not anchored) or not ln.strip() or not delta:
            continue
        lines[j] = (" " * delta + ln) if delta > 0 else ln[min(-delta, _indent_width(ln)):]
    text = "\n".join(lines)
    if reads_by_lit:
        text = "".join(reads_by_lit.get(t, t) if kind == "num" else t for kind, t in _tokens(text))
    return text


def _line_of(source: str, at: int) -> int:
    return source.count("\n", 0, at) + 1


def nearest(source: str, find: str) -> dict | None:
    """The run of lines in source most like find (stripped of indentation): {"line", "end", "alike", "diff",
    "text"}, or None for an empty source."""
    import difflib
    sl = source.splitlines()
    fl = [ln.strip() for ln in find.strip("\n").splitlines()] or [""]
    k = len(fl)
    target = "\n".join(fl)
    best, at = 0.0, None
    for i in range(0, max(1, len(sl) - k + 1)):
        cand = "\n".join(ln.strip() for ln in sl[i:i + k])
        sm = difflib.SequenceMatcher(None, target, cand, autojunk=False)
        if sm.real_quick_ratio() <= best or sm.quick_ratio() <= best:
            continue
        r = sm.ratio()
        if r > best:
            best, at = r, i
    if at is None:
        return None
    have = sl[at:at + k]
    mine = [x.rstrip() for x in find.strip("\n").splitlines()]
    diff = []                                          # compared without indentation; the source shown as it is
    sm = difflib.SequenceMatcher(None, [x.strip() for x in mine], [x.strip() for x in have], autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            diff += [" " + x for x in have[j1:j2]]
            continue
        diff += ["-" + x for x in mine[i1:i2]] + ["+" + x for x in have[j1:j2]]
    return {"line": at + 1, "end": at + len(have), "alike": round(best, 2), "diff": [x[:160] for x in diff[:16]],
            "text": "\n".join(have)}


def find_replace(source: str, old: str, new: str, every: bool = False, notes: list | None = None) -> str:
    """source with old replaced by new: as written when it is there once (or every time with every), else as the code
    now reads (see above). Raises _Bad naming where it is when it is there more than once, and the nearest lines when
    it is not there at all."""
    n = source.count(old)
    if n == 1 or (every and n > 1):
        return source.replace(old, new)
    if n > 1:
        lines, i = [], source.find(old)
        while i >= 0 and len(lines) < 8:
            lines.append(_line_of(source, i))
            i = source.find(old, i + 1)
        raise _Bad(f"the text to find occurs {n} times (lines {', '.join(map(str, lines))})",
                   "Add a line before or after it so it is found once, or pass \"all\": true.")
    reads = _lifted_reads(source)
    try:
        rx, nums, anchored = _loose(old, reads)
        hits = list(rx.finditer(source))
    except re.error:
        hits, nums, anchored = [], {}, False
    if len(hits) > 1 and not every:
        raise _Bad(f"the text to find is not there as written, and occurs {len(hits)} times with indentation and "
                   f"spacing ignored (lines {', '.join(str(_line_of(source, m.start())) for m in hits[:8])})",
                   "Add a line before or after it so it is found once, or pass \"all\": true.")
    if hits:
        out = source
        how = set()
        for m in reversed(hits):
            reads_by_lit: dict = {}
            for g, lit in nums.items():
                got = m.group(g)
                if got is not None and got.lstrip("int(").startswith("v["):
                    how.add("lifted")
                    if reads_by_lit.get(lit, got) != got:
                        reads_by_lit[lit] = None          # one literal, two parameters: written as it is
                    else:
                        reads_by_lit[lit] = got
            reads_by_lit = {k: x for k, x in reads_by_lit.items() if x}
            found = m.group(0)
            spans = sorted((m.span(g), lit) for g, lit in nums.items() if m.group(g) is not None)
            plain = found
            for (a, b), lit in reversed(spans):          # the found text with the numbers as the find wrote them
                plain = plain[:a - m.start()] + lit + plain[b - m.start():]
            if plain.strip() != old.strip():
                squeeze = re.sub(r"\s+", "", plain) == re.sub(r"\s+", "", old)
                how.add("indentation or spacing" if squeeze else "indentation, spacing or quotes")
            out = out[:m.start()] + _fit(new, old, found, anchored, reads_by_lit) + out[m.end():]
        if notes is not None:
            notes.append({"found_at": _line_of(source, hits[0].start()), "matched": sorted(how) or ["quotes"]})
        return out
    near = nearest(source, old)
    if near is None or near["alike"] < 0.5:
        raise _Bad("the text to find is not in the source, not even with indentation, spacing and lifted numbers "
                   "let go: " + repr(old[:80]), "get_design_source(feature=...) shows one feature's code as it is now.")
    raise _Bad(f"the text to find is not in the source; the nearest is line {near['line']}"
               + (f"-{near['end']}" if near["end"] != near["line"] else "")
               + f" ({int(near['alike'] * 100)}% alike; - your find, + the source, indentation aside):\n"
               + "\n".join(near["diff"]),
               "Use the source's lines (+ and the unmarked ones) as the find.")


def apply(source: str, ops: list, partial: bool = False) -> tuple[str, dict]:
    """(the source after every op, {"values", "features": {changed, added, removed}, "shared", "source_changed",
    "found": [{op, found_at, matched}] (text ops found as the code now reads), "failed": [...]}).

    Raises one StudioError that lists every op that cannot be applied, each with the reason (and for a text op the
    nearest lines). partial: the ops that can be applied are, and the others come back in "failed" (each {op,
    message, hint}); it raises only when none can be applied, or the result does not parse."""
    if not isinstance(ops, list) or not ops:
        raise _err("ops is a list of at least one op.", "For example [{\"op\": \"set_param\", \"param\": \"wall\", "
                   "\"value\": 2.4}].")
    source = featureprog.strip_partial(source or "")
    values: dict = {}
    cur = source
    problems = []
    found = []
    pruned: set = set()
    for i, op in enumerate(ops, 1):
        notes: list = []
        try:
            cur = _apply_one(cur, op, values, notes, pruned)
        except _Bad as e:
            problems.append({"op": i, "message": str(e), **({"hint": e.hint} if e.hint else {})})
        found += [{"op": i, **x} for x in notes]
    if cur != source:
        try:
            ast.parse(cur)
        except SyntaxError as e:
            problems.append({"op": 0, "message": f"the edited source does not parse: {e.msg} (line {e.lineno})"})
            partial = False
    if problems and (not partial or len(problems) >= len(ops)):
        hints = []
        for x in problems:
            if x.get("hint") and x["hint"] not in hints:
                hints.append(x["hint"])
        raise _err(f"{len(problems)} of {len(ops)} op(s) cannot be applied, so nothing was changed:\n"
                   + "\n".join(f"op {x['op']}: {x['message']}" for x in problems),
                   " ".join(hints)[:900] or "Fix those ops and send the list again.", status=422,
                   problems=[{"op": x["op"]} for x in problems])
    out = {"values": values, **diff(source, cur)}
    if found:
        out["found"] = found
    if problems:
        out["failed"] = problems
    return cur, out


def diff(a: str, b: str) -> dict:
    """Which features an edit touched, read from the two sources (no build)."""
    def parts(s):
        spans = featureprog.method_spans(s)
        lines = s.splitlines()
        codes = {k: "\n".join(lines[x - 1:y]) for k, (x, y) in spans.items()}
        rest = "\n".join(ln for i, ln in enumerate(lines, 1) if not any(x <= i <= y for x, y in spans.values())
                         and ln.strip())
        return codes, rest
    ca, ra = parts(a)
    cb, rb = parts(b)
    return {"features": {"changed": [k for k in cb if k in ca and ca[k] != cb[k]],
                         "added": [k for k in cb if k not in ca], "removed": [k for k in ca if k not in cb]},
            "shared": ra != rb, "source_changed": a != b,
            "order_changed": [k for k in cb if k in ca] != [k for k in ca if k in cb]}


# ---- the canonical source of a project ---------------------------------------------------------------------------

def _same(a: dict, b: dict) -> dict:
    box = max((abs(x - y) for p, q in zip(a["bbox"], b["bbox"]) for x, y in zip(p, q)), default=0.0)
    return {"volume": abs(a["volume_mm3"] - b["volume_mm3"]) <= 1e-6 * max(1.0, abs(a["volume_mm3"])),
            "faces": a["faces"] == b["faces"], "bbox": box <= 1e-4}


def canonical(st, p: dict, verify: bool = True) -> dict:
    """The head's source in canonical form: {"source", "mode", "features", "why", "verified", "rid"}.

    mode native: the head already is a FeatureDesign. features / skeleton: lifted (form/canon.py) and, with verify,
    built once and compared with the head (volume, face count, bounding box: computed); a lift that differs or does
    not build is dropped for the next weaker form. none: the head's source as it is. The verdict is kept under
    .cache/canon/, keyed by the source, the values and the kernel, so it is measured once."""
    from .recipes import SCAD_PREFIX, is_source, source_id
    from .studio import H, StudioError
    rid = st.rid(p)
    src = st.source_text(p) or ""
    if rid.startswith(SCAD_PREFIX) or not is_source(rid):
        return {"source": src, "mode": "none", "features": [], "verified": False, "rid": rid,
                "why": "an OpenSCAD design" if rid.startswith(SCAD_PREFIX) else BUILTIN}
    src = featureprog.strip_partial(src)
    first = canon.lift(src)
    if first["mode"] in ("native", "none"):
        return {**first, "verified": first["mode"] == "native", "rid": rid}
    if not verify:
        return {**first, "verified": False, "rid": source_id(first["source"])}
    vals = st.rev(p)["values"]
    cache = st.root / ".cache" / "canon" / f"{H(VERIFY_VERSION, rid, vals, st.kernel_id())}.json"
    try:
        hit = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        hit = None
    tries = [first]
    if first["mode"] == "features":
        from .refine import adapter
        w = adapter.wrap(src)
        if w:
            tries.append({"mode": "skeleton", "source": w, "why": "the split did not keep the solid",
                          "features": ["recipe_stages"]})
    if hit:
        t = next((x for x in tries if x["mode"] == hit.get("mode")), None)
        if hit.get("mode") == "none":
            return {"source": src, "mode": "none", "features": [], "verified": True, "rid": rid, "why": hit.get("why", "")}
        if t is not None:
            return {**t, "verified": True, "rid": source_id(t["source"]), "why": hit.get("why", t["why"])}
    base = st.head_summary(p)
    why = ""
    out = None
    for t in tries:
        try:
            rid2 = st._load_design(t["source"], "python")
            s = st._k("summary", key="pv-" + H(rid2, vals), recipe_id=rid2, values=vals, tol=0.1, p=p,
                      timeout=st.build_timeout(p, rid2))
        except StudioError as e:
            why = f"the {t['mode']} form does not build: {str(e)[:160]}"
            continue
        same = _same(base, s)
        if s.get("skipped") or not all(same.values()):
            why = (f"the {t['mode']} form does not keep the solid ("
                   + (", ".join(k for k, ok in same.items() if not ok) or "a feature was skipped") + " differ)")
            continue
        out = {**t, "verified": True, "rid": rid2, "why": why or t["why"]}
        break
    if out is None:
        out = {"source": src, "mode": "none", "features": [], "verified": True, "rid": rid, "why": why}
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"mode": out["mode"], "why": out["why"]}), encoding="utf-8")
    except OSError:
        pass
    return out


def same_solid(st, p: dict, source: str, values: dict) -> dict:
    """{"same", "why", "checks": {volume, faces, bbox}}: does `source` build the head's solid? Built once (form/
    studio.py _load_design and a summary), compared by volume, face count and bounding box: computed."""
    from .studio import H, StudioError
    base = st.head_summary(p)
    try:
        rid = st._load_design(source, "python")
        s = st._k("summary", key="sv-" + H(rid, values), recipe_id=rid, values=values, tol=0.1, p=p,
                  timeout=st.build_timeout(p, rid))
    except StudioError as e:
        return {"same": False, "why": f"it does not build ({str(e)[:200]})", "checks": {}}
    checks = _same(base, s)
    if s.get("skipped"):
        return {"same": False, "why": "a feature of it was skipped: " + "; ".join(
            x.get("message", "")[:120] for x in s["skipped"]), "checks": checks}
    bad = [k for k, ok in checks.items() if not ok]
    why = ", ".join(bad) + " differ" if bad else ""
    return {"same": not bad, "why": why, "checks": checks,
            "volume_mm3": [base["volume_mm3"], s["volume_mm3"]], "faces": [base["faces"], s["faces"]]}


# ---- one edit: one build, one revision ---------------------------------------------------------------------------

def edit(st, p: dict, ops: list, expect_head: int | None = None, note: str = "", origin: str = "agent",
         partial: bool = False, draft: str | None = None, preflight: str = "block", partial_ops: bool = True,
         values: dict | None = None) -> dict:
    """Apply ops to the head's canonical source and save the result as one revision.

    Returns {"project" (the saved project), "head", "source_sha", "changed": [{feature, status, s, dvol}] (only the
    features that were built again), "edit": what the ops touched, "canonical": the form they were applied to,
    "preflight": findings that did not block, "lifted": the literals this revision turned into parameter reads,
    "found": text ops found as the code now reads, "failed": ops left out}. A value-only edit is a commit (no new
    source). preflight: "block" refuses on errors before any kernel time (form/preflight.py), "warn" reports them
    (and the override is logged for review), "off" skips it. partial_ops (default): the ops that can be applied are,
    the others come back in "failed" with the reason; False: one op that cannot be applied refuses them all.
    values: values to set with the edit (as set_param ops would).

    This is the one way a feature is added or changed in code: add_feature(kind="code") and
    update_design(feature=, code=) are this with one insert or replace op."""
    from .studio import StudioError
    p = st.load(p["id"])
    if any(isinstance(o, dict) and o.get("op") == "eject" for o in (ops or [])):
        if len(ops) != 1:
            raise StudioError("eject is an edit of its own.", 'Send ops=[{"op": "eject"}] alone, then edit the code '
                              "it writes in the next call.", status=422)
        from . import eject
        out = eject.eject(st, p, expect_head, note, origin)
        return {**out, "changed": [], "reused": [], "edit": {"features": {}, "shared": [], "values": {}},
                "canonical": {"mode": out["ejected"]["mode"], "why": out["ejected"]["why"]}}
    if expect_head is not None and p["head"] != expect_head:
        from .studio import moved_on
        raise moved_on(p, expect_head)
    if values:                    # a value for a parameter the design neither has nor gets in these ops: refused first
        made = {o["param"].get("key") for o in ops or [] if isinstance(o, dict) and o.get("op") == "insert"
                and isinstance(o.get("param"), dict)}
        unknown = [k for k in values if k not in st.rev(p)["values"] and k not in made]
        if unknown:
            from .studio import unknown_params
            raise unknown_params(unknown, sorted(set(st.rev(p)["values"]) | made))
    needs_src = any(isinstance(o, dict) and (o.get("op") != "set_param" or any(f in o for f in PARAM_FIELDS[1:]))
                    for o in (ops or []))
    c = canonical(st, p, verify=needs_src)
    if needs_src and c["mode"] == "none" and c.get("why") == BUILTIN:
        raise StudioError("This design is a built-in recipe: only its parameters change until it is ejected.",
                          'Eject it first: edit_design(ops=[{"op": "eject"}]) writes the recipe as this design\'s own '
                          "code (verified to build the same solid); then edit that code.", status=422, kind="builtin")
    if not needs_src:
        c = {**c, "source": featureprog.strip_partial(st.source_text(p) or ""), "mode": c["mode"]}
    ops = list(ops or []) + [{"op": "set_param", "param": k, "value": x} for k, x in (values or {}).items()]
    new, info = apply(c["source"], ops, partial=partial_ops)
    head0 = p["head"]
    findings: list = []
    if info["source_changed"] and preflight != "off":
        from . import preflight as pf
        vals = {**st.rev(p)["values"], **info["values"]}
        findings = pf.check(new, values=vals, project=p, strict_values=False)["findings"]
        # an edit is refused for what it introduces, never for what the design already had
        was = pf.check(st.source_text(p) or "", values=st.rev(p)["values"], project=p, strict_values=False)["findings"]
        fresh = pf.new_findings(findings, was)
        errs = [f for f in fresh if f["severity"] == "error"]
        # a warning the design already had was said when it was made: a result says what this edit introduced
        findings = [f for f in findings if f["severity"] == "error" or f in fresh or f["rule"] not in pf.ONCE_RULES]
        if errs and preflight == "warn":
            pf.log_override(st.root, p["id"], "edit_design", errs)
        if errs and preflight == "block":
            pf.note_block(p["id"])
            raise StudioError(pf.message(errs), "Nothing was built. Fix every one in the same edit and send it "
                              "again. " + pf.WARN_HINT, status=422, kind="preflight", findings=findings)
    if info["source_changed"] and any(isinstance(o, dict) and o.get("op") in VERIFIED_OPS for o in ops):
        out_same = same_solid(st, p, new, {**st.rev(p)["values"], **info["values"]})
        if not out_same["same"]:
            raise StudioError("The edit does not keep the solid: " + out_same["why"] + ". Nothing was saved.",
                              "Split or lift by hand (insert and replace ops), or keep the feature as it is.",
                              status=422, kind="not_same", measured=out_same)
    if not info["source_changed"]:
        if not info["values"]:
            raise StudioError("The ops change nothing.", "Check the op list.")
        p = st.commit(p, info["values"], note, origin, expect_head=head0, partial=partial)
    else:
        touched = list(info["features"]["changed"]) + list(info["features"]["added"])
        lift_only = touched                                    # an edit lifts the features it wrote
        if any(isinstance(o, dict) and o.get("op") == "unlift" for o in ops):
            lift_only = []
        p = st.update_design(p, new, note or _note(info), info["values"] or None, origin, head0, "python",
                             partial=partial, draft=draft, lift_only=lift_only)
    head = st.rev(p)
    log = head.get("build_log") or []
    out = {"project": p, "head": p["head"], "source_sha": st.rid(p).split(":", 1)[-1],
           "changed": [e for e in log if e.get("status") not in ("checkpoint", "suppressed")],
           "reused": [e["feature"] for e in log if e.get("status") == "checkpoint"],
           "edit": {k: info[k] for k in ("features", "shared", "values")},
           "canonical": {k: c[k] for k in ("mode", "why") if c.get(k)}}
    if head.get("lifted") and head["n"] != head0:
        out["lifted"] = head["lifted"]
    for k in ("found", "failed"):
        if info.get(k):
            out[k] = info[k]
    if findings:
        out["preflight"] = findings
    if head.get("partial"):
        out["partial"] = head["partial"]
    return out


def _note(info: dict) -> str:
    f = info["features"]
    bits = [f"changed {', '.join(f['changed'])}" if f["changed"] else "", f"added {', '.join(f['added'])}" if f["added"] else "",
            f"removed {', '.join(f['removed'])}" if f["removed"] else "",
            "set " + ", ".join(f"{k}={v:g}" for k, v in info["values"].items()) if info["values"] else ""]
    text = "; ".join(b for b in bits if b)
    return ("Edit: " + text) if text else "Design code edited"


# ---- the ops that turn one source into another -------------------------------------------------------------------

def _method_text(source: str, span: tuple) -> str:
    return textwrap.dedent("\n".join(source.splitlines()[span[0] - 1:span[1]]))


def _hunk(cur: str, target: str):
    """One find/with op that brings cur a step closer to target: the first run of lines that differs, with as many
    lines of context as it takes for the text to be found exactly once. None when they are equal."""
    import difflib
    a, b = cur.splitlines(keepends=True), target.splitlines(keepends=True)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        lo, hi = i1, i2
        while True:
            find = "".join(a[lo:hi])
            if find and cur.count(find) == 1:
                return {"op": "replace", "find": find, "with": "".join(a[lo:i1]) + "".join(b[j1:j2]) + "".join(a[i2:hi])}
            if lo == 0 and hi == len(a):
                return {"op": "replace", "find": cur, "with": target}
            if lo > 0:
                lo -= 1
            if hi < len(a) and (not find or cur.count("".join(a[lo:hi])) != 1):
                hi += 1
    return None


def delta(a: str, b: str, structural: bool = True) -> list:
    """Ops that turn source a into source b exactly (apply(a, delta(a, b))[0] == b).

    structural: features that changed are replaced, added or removed by name and other functions that changed
    are replaced by name, as an agent would send them; what is left (parameters, class attributes, imports) is
    text replaced where it differs. structural=False: only text. Used to measure what an edit costs as ops
    (scripts/bench_edits.py) and to check the protocol against real edits; it is not how agents write ops."""
    if not b.endswith("\n"):
        b += "\n"
    ops: list = []
    cur = a if a.endswith("\n") else a + "\n"
    if cur == b:
        return ops
    if structural and featureprog.is_feature_design(cur) and featureprog.is_feature_design(b):
        sa, sb = featureprog.method_spans(cur), featureprog.method_spans(b)
        common = [k for k in sa if k in sb]
        if common == [k for k in sb if k in sa]:           # the same order: features can be addressed one by one
            try:
                for k in [k for k in sa if k not in sb]:
                    if len(featureprog.method_spans(cur)) > 1:
                        op = {"op": "delete", "feature": k}
                        cur = _apply_one(cur, op, {})
                        ops.append(op)
                prev = ""
                for k in sb:
                    code = _method_text(b, sb[k])
                    have = featureprog.method_spans(cur)
                    if k not in have:
                        op = {"op": "insert", "feature": k, "code": code, **({"after": prev} if prev else {})}
                        if prev or not have:
                            cur = _apply_one(cur, op, {})
                            ops.append(op)
                    elif _method_text(cur, have[k]) != code:
                        op = {"op": "replace", "feature": k, "code": code}
                        cur = _apply_one(cur, op, {})
                        ops.append(op)
                    prev = k
            except _Bad:
                pass
    if structural:
        try:
            ta, tb = ast.parse(cur), ast.parse(b)
            feats = set(featureprog.method_spans(b))
            for name in _def_names(tb):
                if name in feats or _def_names(tb).count(name) != 1 or _def_names(ta).count(name) != 1:
                    continue
                na, nb = _find_def(ast.parse(cur), name)[0], _find_def(tb, name)[0]
                if na is None or nb is None:
                    continue
                old = _method_text(cur, _span(na))
                new = _method_text(b, _span(nb))
                if old != new:
                    op = {"op": "replace", "def": name, "code": new}
                    cur = _apply_one(cur, op, {})
                    ops.append(op)
        except (SyntaxError, _Bad):
            pass
    for _ in range(400):
        op = _hunk(cur, b)
        if op is None:
            break
        cur = cur.replace(op["find"], op["with"])
        ops.append(op)
    if cur != b:
        return [{"op": "replace", "find": a, "with": b}]
    return ops


def _hunks(cur: str, target: str) -> list | None:
    out = []
    for _ in range(400):
        op = _hunk(cur, target)
        if op is None:
            return out
        cur = cur.replace(op["find"], op["with"])
        out.append(op)
    return None


def tighten(a: str, ops: list) -> list:
    """The same edit with each whole-function replace swapped for the lines that differ inside it, where that is
    shorter: what a careful agent sends (a small fix as text, a rewritten feature by name)."""
    cur = a if a.endswith("\n") else a + "\n"
    out = []
    for op in ops:
        nxt = _apply_one(cur, op, {})
        if op.get("op") == "replace" and ("feature" in op or "def" in op):
            alt = _hunks(cur, nxt)
            if alt is not None and len(json.dumps(alt)) < len(json.dumps([op])):
                out += alt
                cur = nxt
                continue
        out.append(op)
        cur = nxt
    return out
