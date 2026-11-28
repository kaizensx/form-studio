"""One feature per independent operation: finding features that lump several, and splitting them.

A feature is one thing a person can select, change, suppress or delete. Agent-written designs often put several
unrelated operations in one method ("Lid and pins", "Thumb scoop and lanyard slot", "Three plates and pins"), so a
click lit a group and nothing in it could be changed alone. Two readings of the source find them (no kernel):

* the label joins operations: "and", "plus", "&", "+" between them;
* the method makes geometry for separate parts that share nothing: the solids it hands to craft.parts() come from
  primitives never combined with each other (a lid from one Box, pins from Cylinders). A copy placed beside its
  original (b = Pos(...) * a) shares its origin, so a pattern of frames is one operation.

split(source, fid) turns such a method into one method per operation, through the edit protocol (edits.py op
"split"). Two shapes of method are split:

* parts: the method returns craft.parts(...) with separate groups of new parts: one method per group, each adding
  its own parts to the body's (craft.named_parts(body));
* chain: the method changes one body (or one named part of it) by several operations in turn, each an assignment
  `x = <x with one more cut, union or finish>`: one method per assignment, each reading the body the one before it
  left.

Anything else is refused with the reason. The edit is accepted only when the split design builds the same solid
(volume, face count and bounding box, computed: edits.edit verifies it).
"""
from __future__ import annotations

import ast
import re
import textwrap

LUMP_WORDS = re.compile(r"\s(?:and|plus|with)\s|\s[&+]\s", re.I)
SPLIT_WORDS = re.compile(r"\s*(?:,\s*(?:and\s+)?|\s(?:and|plus|&|\+)\s)\s*", re.I)
# calls that make no shape of their own (placements, vectors, numbers, selectors)
NOT_SHAPES = {"Pos", "Rot", "Location", "Locations", "GridLocations", "PolarLocations", "HexLocations", "Vector",
              "Axis", "Plane", "Align", "Mode", "Color", "Kind", "Keep", "Select", "GeomType", "SortBy", "Transition",
              "Until", "Unit", "range", "len", "min", "max", "abs", "round", "float", "int", "str", "list", "tuple",
              "dict", "set", "sorted", "enumerate", "zip", "sum", "map", "filter", "isinstance", "getattr", "print",
              "radians", "degrees", "sin", "cos", "tan", "atan2", "sqrt", "hypot", "floor", "ceil", "pi", "get",
              "note", "need", "fail", "named_parts", "num", "Param", "Feature"}
FINISH = {"fillet", "chamfer", "offset", "shell", "mirror", "split", "draft", "thicken", "variable_fillet",
          "safe_fillet", "safe_chamfer", "finish_cut", "made_by"}
BODY = "<body>"


def _name(f) -> str:
    return f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")


def _deco_label(fn) -> str:
    for d in fn.decorator_list:
        if isinstance(d, ast.Call) and _name(d.func) == "feature" and d.args and isinstance(d.args[0], ast.Constant):
            return str(d.args[0].value)
    return ""


def _is_feature(fn) -> bool:
    return any(_name(d.func if isinstance(d, ast.Call) else d) == "feature" for d in fn.decorator_list)


def _deco_kw(fn, key: str):
    for d in fn.decorator_list:
        if isinstance(d, ast.Call) and _name(d.func) == "feature":
            for k in d.keywords:
                if k.arg == key:
                    try:
                        return ast.literal_eval(k.value)
                    except ValueError:
                        return None
    return None


# ---- where each value's geometry comes from ------------------------------------------------------------------------

class Flow:
    """Origins of every local name of one feature method, statement by statement. An origin is the primitive call
    that made a shape (its position in the source) or BODY (the body the feature was given)."""

    def __init__(self, fn):
        self.fn = fn
        self.env: dict = {"body": {BODY}}
        self.after: list = []               # env after each statement (copies)
        self.made: dict = {}                # origin -> the call node

    def origins(self, e) -> set:
        if e is None:
            return set()
        if isinstance(e, ast.Name):
            return set(self.env.get(e.id, set()))
        if isinstance(e, (ast.ListComp, ast.GeneratorExp, ast.SetComp)):
            inner = self._scoped(e.generators, [e.elt])
            return inner
        if isinstance(e, ast.DictComp):
            return self._scoped(e.generators, [e.key, e.value])
        if isinstance(e, ast.Call):
            args = list(e.args) + [k.value for k in e.keywords]
            got: set = set()
            for a in args:
                got |= self.origins(a)
            if isinstance(e.func, ast.Attribute):
                got |= self.origins(e.func.value)
            nm = _name(e.func)
            if not got and nm and nm not in NOT_SHAPES and not (isinstance(e.func, ast.Attribute)
                                                                and _name(e.func.value) in ("math", "np", "v", "self")):
                key = f"{e.lineno}:{e.col_offset}"
                self.made[key] = e
                return {key}
            return got
        out: set = set()
        for c in ast.iter_child_nodes(e):
            if isinstance(c, ast.expr):
                out |= self.origins(c)
        return out

    def _scoped(self, gens, elts) -> set:
        saved = dict(self.env)
        for g in gens:
            src = self.origins(g.iter)
            for n in ast.walk(g.target):
                if isinstance(n, ast.Name):
                    self.env[n.id] = set(src)
        out: set = set()
        for x in elts:
            out |= self.origins(x)
        self.env = saved
        return out

    def run(self) -> "Flow":
        for s in self.fn.body:
            self.stmt(s)
            self.after.append({k: set(v) for k, v in self.env.items()})
        return self

    def _assign(self, target, o: set) -> None:
        if isinstance(target, ast.Name):
            self.env[target.id] = set(o)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for t in target.elts:
                self._assign(t, o)
        elif isinstance(target, (ast.Subscript, ast.Attribute)):
            base = target
            while isinstance(base, (ast.Subscript, ast.Attribute)):
                base = base.value
            if isinstance(base, ast.Name):
                self.env[base.id] = self.env.get(base.id, set()) | o

    def stmt(self, s) -> None:
        if isinstance(s, ast.Assign):
            o = self.origins(s.value)
            for t in s.targets:
                self._assign(t, o)
        elif isinstance(s, ast.AugAssign):
            self._assign(s.target, self.origins(s.target) | self.origins(s.value))
        elif isinstance(s, ast.AnnAssign) and s.value is not None:
            self._assign(s.target, self.origins(s.value))
        elif isinstance(s, (ast.For, ast.AsyncFor)):
            src = self.origins(s.iter)
            self._assign(s.target, src)
            for _ in range(2):                  # a loop that grows a shape: its second pass sees the first's origins
                for b in s.body + s.orelse:
                    self.stmt(b)
        elif isinstance(s, (ast.If, ast.While)):
            self.origins(s.test)
            for b in s.body + s.orelse:
                self.stmt(b)
        elif isinstance(s, (ast.With, ast.AsyncWith)):
            for it in s.items:
                self.origins(it.context_expr)
            for b in s.body:
                self.stmt(b)
        elif isinstance(s, ast.Try):
            for b in s.body + s.orelse + s.finalbody + [h for x in s.handlers for h in x.body]:
                self.stmt(b)
        elif isinstance(s, (ast.Expr, ast.Return)) and s.value is not None:
            self.origins(s.value)


def _parts_call(e):
    return isinstance(e, ast.Call) and _name(e.func) == "parts"


def groups(flow: Flow, call) -> list:
    """The new parts a craft.parts(...) call adds, in groups that share an origin: [[kwarg name, ...], ...]. Parts
    that come from the body (kept or changed) and **spreads are not new and are left out."""
    kws = [k for k in call.keywords if k.arg and k.arg not in ("clearance", "touching")]
    items = []
    for k in kws:
        o = flow.origins(k.value)
        if BODY in o or not o:
            continue
        items.append((k.arg, o))
    out: list = []
    for name, o in items:
        hit = [g for g in out if g[1] & o]
        merged = ([name], set(o))
        for g in hit:
            merged = (g[0] + merged[0], g[1] | merged[1])
            out.remove(g)
        out.append(merged)
    order = {k.arg: i for i, k in enumerate(kws)}
    return sorted([sorted(g[0], key=order.get) for g in out], key=lambda g: order[g[0]])


def _returns(fn) -> list:
    return [n for n in ast.walk(fn) if isinstance(n, ast.Return) and n.value is not None]


def _feature_class(tree):
    for n in tree.body:
        if isinstance(n, ast.ClassDef) and any(_name(b) == "FeatureDesign" for b in n.bases):
            return n
    return None


def _group_name(g: list) -> str:
    base = [re.sub(r"_?\d+$", "", x) for x in g]
    if len(set(base)) == 1:
        b = base[0] or g[0]
        return b + ("s" if len(g) > 1 and not b.endswith("s") else "")
    return "_".join(g[:2])


def _human(s: str) -> str:
    s = s.replace("_", " ").strip()
    return s[:1].upper() + s[1:]


def findings(source: str) -> list:
    """[{feature, line, kind: "label"|"parts", message, hint, groups?}] for every feature that lumps operations."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    cls = _feature_class(tree)
    if cls is None:
        return []
    out = []
    for fn in cls.body:
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) or not _is_feature(fn):
            continue
        label = _deco_label(fn) or fn.name
        hint = (f"One feature per independent operation: split it with edit_design ops [{{\"op\": \"split\", "
                f"\"feature\": \"{fn.name}\"}}] (checked to build the same solid), or rename it if it is one operation.")
        try:
            flow = Flow(fn).run()
        except RecursionError:
            continue
        gs = []
        for r in _returns(fn):
            if _parts_call(r.value):
                gs = groups(flow, r.value)
                break
        if len(gs) >= 2:
            names = "; ".join(", ".join(g) for g in gs)
            out.append({"feature": fn.name, "line": fn.lineno, "kind": "parts", "groups": gs,
                        "message": f"the {fn.name} feature (“{label}”) makes {len(gs)} unrelated groups of parts "
                                   f"({names}) that share no geometry",
                        "hint": hint})
        elif LUMP_WORDS.search(" " + label + " "):
            out.append({"feature": fn.name, "line": fn.lineno, "kind": "label",
                        "message": f"the {fn.name} feature's label “{label}” joins several operations",
                        "hint": hint})
    return out


# ---- splitting one feature method ----------------------------------------------------------------------------------

class Refused(Exception):
    def __init__(self, msg: str, hint: str = ""):
        super().__init__(msg)
        self.hint = hint


def _defs(s) -> set:
    out = set()
    for n in ast.walk(s):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            out.add(n.id)
    return out


def _uses(s) -> set:
    return {n.id for n in ast.walk(s) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


def _mutates(s) -> set:
    """Names a statement changes in place (x[k] = ..., x.attr = ..., x.append(...))."""
    out = set()
    for n in ast.walk(s):
        if isinstance(n, (ast.Subscript, ast.Attribute)) and isinstance(getattr(n, "ctx", None), ast.Store):
            b = n.value
            while isinstance(b, (ast.Subscript, ast.Attribute)):
                b = b.value
            if isinstance(b, ast.Name):
                out.add(b.id)
    return out


def _slice(stmts: list, need: set, upto: int) -> list:
    """Indices of the statements before `upto` that the names in `need` depend on (in order)."""
    keep: list = []
    need = set(need)
    for i in range(upto - 1, -1, -1):
        s = stmts[i]
        if (_defs(s) | _mutates(s)) & need:
            keep.append(i)
            need |= _uses(s)
    return sorted(keep)


def _src(source_lines: list, node) -> str:
    return textwrap.dedent("\n".join(source_lines[node.lineno - 1:node.end_lineno]))


def _labels(label: str, n: int, names: list) -> list:
    pieces = [p.strip() for p in SPLIT_WORDS.split(label) if p.strip()]
    if len(pieces) == n:
        return [_human(p) if p[:1].islower() else p for p in pieces]
    if names and len(names) == n:
        return [_human(x) for x in names]
    return [f"{label} ({k} of {n})" for k in range(1, n + 1)]


def _ids(fid: str, n: int, names: list, taken: set) -> list:
    out = []
    for k in range(n):
        base = re.sub(r"[^a-z0-9_]", "_", (names[k] if names and k < len(names) else f"{fid}_{k + 1}").lower())[:40]
        base = base if re.match(r"[a-z_]", base) else f"{fid}_{base}"
        c = base
        i = 2
        while c in taken or c in ("build", "setup", "params", "features", "solids"):
            c = f"{base}_{i}"
            i += 1
        taken.add(c)
        out.append(c)
    return out


def _deco_text(fn, lines, label: str, parts: int | None) -> str:
    d = next(x for x in fn.decorator_list if _name(x.func if isinstance(x, ast.Call) else x) == "feature")
    if not isinstance(d, ast.Call):
        return f"@feature({label!r})"
    kws = []
    for k in d.keywords:
        if k.arg == "parts":
            continue
        if k.arg == "expects":
            continue                                  # a postcondition of the whole feature holds after the last piece
        kws.append(f"{k.arg}={ast.unparse(k.value)}" if k.arg else f"**{ast.unparse(k.value)}")
    if parts is not None:
        kws.append(f"parts={parts}")
    return "@feature(" + ", ".join([_q(label)] + kws) + ")"


def _q(s: str) -> str:
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _method(name: str, deco: str, body_lines: list) -> str:
    body = "\n".join("    " + ln if ln.strip() else "" for ln in body_lines)
    return f"{deco}\ndef {name}(self, v, body):\n{body}"


def _plan_parts(fn, flow, lines, ret_idx, call, gs, label, first: bool):
    stmts = fn.body
    pre_kw = [k for k in call.keywords if not k.arg]                         # **named spreads
    opts = [k for k in call.keywords if k.arg in ("clearance", "touching")]
    head = ast.unparse(call.func)
    names = [_group_name(g) for g in gs]
    by = {k.arg: k for k in call.keywords if k.arg}
    out = []
    for gi, g in enumerate(gs):
        kws = [by[x] for x in g]
        need = set()
        for k in kws + pre_kw + opts:
            need |= _uses(k.value)
        idx = _slice(stmts[:ret_idx], need, ret_idx)
        body = [_src(lines, stmts[i]) for i in idx]
        spread = [f"**{ast.unparse(k.value)}" for k in pre_kw]
        if gi and not pre_kw:
            if first:
                spread = ["**craft.named_parts(body)"]
            else:
                raise Refused(f"the {fn.name} feature's parts() call keeps none of the body's parts",
                              "Pass the body's parts on (**craft.named_parts(body)) or split it by hand.")
        if gi == 0 and first:
            spread = [s for s in spread]
        args = spread + [f"{k.arg}={ast.unparse(k.value)}" for k in kws] + [f"{k.arg}={ast.unparse(k.value)}" for k in opts]
        body.append(f"return {head}({', '.join(args)})")
        out.append((names[gi], len(g), body))
    return out, names


def _is_op(s, flow_before: dict, flow_obj: Flow) -> str | None:
    """The name a chain operation assigns, or None: `x = <expr>` whose value carries the body and either brings in
    a shape of its own or applies a finish (fillet, chamfer, shell...)."""
    if not (isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name)):
        return None
    saved = flow_obj.env
    flow_obj.env = {k: set(v) for k, v in flow_before.items()}
    try:
        o = flow_obj.origins(s.value)
    finally:
        flow_obj.env = saved
    if BODY not in o and s.targets[0].id != "body":
        return None
    fresh = {x for x in o if x != BODY}
    carried = set()
    for n in ast.walk(s.value):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
            carried |= flow_before.get(n.id, set())
    finishes = any(isinstance(n, ast.Call) and _name(n.func) in FINISH for n in ast.walk(s.value))
    if (fresh - carried) or finishes or isinstance(s.value, ast.BinOp):
        return s.targets[0].id
    return None


def _read_expr(s, t: str, env: dict):
    """In the first operation of a chain, the expression it reads the part from (named["frame_a"], body)."""
    best = None
    for n in ast.walk(s.value):
        if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and BODY in env.get(n.value.id, set()) \
                and isinstance(n.ctx, ast.Load):
            return n
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id != t and BODY in env.get(n.id, set()):
            best = best or n
    return best


def _seg(lines: list, node) -> str:
    """The source text of one expression as written (its quotes kept), on one line."""
    seg = ast.get_source_segment("\n".join(lines), node)
    return " ".join(seg.split()) if seg and "\n" not in seg else ast.unparse(node)


def _plan_chain(fn, flow, lines, ret_idx, label, first: bool):
    stmts = fn.body[:ret_idx]
    envs = [{"body": {BODY}}] + flow.after
    ops = []
    for i, s in enumerate(stmts):
        t = _is_op(s, envs[i], flow)
        if t is not None:
            ops.append((i, t))
    if len(ops) < 2:
        raise Refused(f"the {fn.name} feature is one operation (or its operations are not separate assignments)",
                      "Nothing to split. A method that builds several things in one expression is split by hand: "
                      "edit_design with insert and replace ops.")
    ts = {t for _i, t in ops}
    if len(ts) != 1:
        raise Refused(f"the {fn.name} feature changes {len(ts)} different values ({', '.join(sorted(ts))}) in turn",
                      "Only a method that changes one body, or one part of it, step by step is split automatically.")
    t = ops[0][1]
    first_i, last_i = ops[0][0], ops[-1][0]
    for i in range(first_i, last_i + 1):
        if i not in {x for x, _t in ops} and (t in _uses(stmts[i]) or t in _defs(stmts[i]) | _mutates(stmts[i])):
            raise Refused(f"line {stmts[i].lineno} uses {t} between two operations",
                          "Move it before the first operation or after the last, then split.")
    epi = list(range(last_i + 1, len(stmts))) + [ret_idx]
    read = None
    if t != "body":
        read = _read_expr(stmts[first_i], t, envs[first_i])
        if read is None and not (first and [ast.unparse(fn.body[ret_idx].value)] == [t]):
            raise Refused(f"the {fn.name} feature's first operation does not read {t} from the body",
                          "Only a chain that starts from the body (or one of its parts) is split automatically.")
    out = []
    for k, (i, _t) in enumerate(ops):
        need = _uses(stmts[i])
        for j in epi:
            need |= _uses(fn.body[j])
        if read is not None:
            need |= _uses(read)
        idx = [j for j in _slice(stmts, need, i) if j not in {x for x, _ in ops}]
        body = [_src(lines, stmts[j]) for j in idx]
        if k:
            if read is not None:
                body.append(f"{t} = {_seg(lines, read)}")
            elif t != "body":
                body.append(f"{t} = body")
        body.append(_src(lines, stmts[i]))
        body += [_src(lines, fn.body[j]) for j in epi]
        out.append((None, None, body))
    return out


def split(source: str, fid: str) -> tuple[str, list]:
    """(the source with feature `fid` replaced by one method per operation, [new feature ids]). Raises Refused."""
    tree = ast.parse(source)
    cls = _feature_class(tree)
    if cls is None:
        raise Refused("only a design written as features can be split", "get_design_source shows its canonical form.")
    fns = [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and _is_feature(n)]
    fn = next((n for n in fns if n.name == fid), None)
    if fn is None:
        raise Refused(f"no feature “{fid}”", "Features: " + ", ".join(n.name for n in fns) + ".")
    if _deco_kw(fn, "stages"):
        raise Refused(f"{fid} wraps a whole Recipe's stages", "Its stages are already separate features.")
    first = fns[0] is fn
    lines = source.splitlines()
    body = fn.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        raise Refused(f"{fid} has a docstring", "Remove it or split by hand.")
    rets = [i for i, s in enumerate(body) if isinstance(s, ast.Return)]
    if not rets or rets[-1] != len(body) - 1 or len(_returns(fn)) != 1:
        raise Refused(f"{fid} does not end in one return", "A method with several returns is split by hand.")
    ret_idx = rets[-1]
    for s in body[:ret_idx]:
        if isinstance(s, (ast.For, ast.While, ast.If, ast.With, ast.Try, ast.AsyncFor, ast.AsyncWith)) \
                and ({"body"} & (_defs(s) | _mutates(s))):
            raise Refused(f"line {s.lineno} of {fid} changes the body inside a loop or a branch",
                          "Split it by hand: edit_design with insert and replace ops.")
    flow = Flow(fn).run()
    label = _deco_label(fn) or fid
    parts_decl = _deco_kw(fn, "parts")
    ret = body[ret_idx].value
    plan = None
    names: list = []
    if _parts_call(ret):
        gs = groups(flow, ret)
        if len(gs) >= 2:
            plan, names = _plan_parts(fn, flow, lines, ret_idx, ret, gs, label, first)
    if plan is None:
        plan = _plan_chain(fn, flow, lines, ret_idx, label, first)
    n = len(plan)
    labels = _labels(label, n, names)
    taken = {x.name for x in cls.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef))} - {fid}
    ids = _ids(fid, n, names if names else [], taken)
    if not names:                                     # chain: ids from the pieces' labels, else the feature's own
        from_label = [re.sub(r"[^a-z0-9]+", "_", x.lower()).strip("_") for x in labels]
        if len(set(from_label)) == n and all(from_label) and not any("of_" in x for x in from_label):
            ids = _ids(fid, n, from_label, set(taken))
        else:
            ids = [fid] + _ids(fid, n - 1, [f"{fid}_{k}" for k in range(2, n + 1)], taken | {fid})
    methods = []
    for k, (_nm, parts_n, b) in enumerate(plan):
        p = parts_n if (parts_decl is not None and parts_n is not None) else (0 if parts_decl is not None and k else
                                                                               parts_decl)
        methods.append(_method(ids[k], _deco_text(fn, lines, labels[k], p), b))
    a = min([d.lineno for d in fn.decorator_list] + [fn.lineno])
    ind = lines[fn.lineno - 1][:len(lines[fn.lineno - 1]) - len(lines[fn.lineno - 1].lstrip())]
    new = "\n\n".join(textwrap.indent(m, ind) for m in methods).splitlines()
    out = "\n".join(lines[:a - 1] + new + lines[fn.end_lineno:]) + "\n"
    out = _reassign_params(out, fid, ids)
    ast.parse(out)
    return out, ids


def _reassign_params(source: str, fid: str, ids: list) -> str:
    """Parameters that drove the split feature now drive the piece that reads them (the first piece otherwise)."""
    from . import edits
    tree = ast.parse(source)
    cls = _feature_class(tree)
    reads = {}
    for fn in cls.body:
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.name in ids:
            for n in ast.walk(fn):
                if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == "v" \
                        and isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str):
                    reads.setdefault(n.slice.value, fn.name)
    _lst, calls = edits._param_calls(tree)
    for key, call in sorted(calls.items(), key=lambda kv: (-kv[1].lineno, -kv[1].col_offset)):
        fields = edits._param_fields(call)
        feat = fields.get("feature")
        if not (isinstance(feat, ast.Constant) and feat.value == fid):
            continue
        to = reads.get(key, ids[0])
        if to == fid:
            continue
        q = (ast.get_source_segment(source, feat) or '"')[0]
        source = edits._cut(source, feat, f"{q}{to}{q}")
    return source
