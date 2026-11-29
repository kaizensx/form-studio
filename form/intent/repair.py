"""Feature-by-feature repair: a feature that fails is diagnosed, and known rewrites for that cause are tried in order.

    cands = repair.candidates(source, "lid", diagnosis)     # [{"id", "why", "source", "op"}], no kernel
    r = repair.run(source, "lid", diagnosis, build)          # build(source) -> (ok, diagnosis or None)
    r["fixed"], r["strategy"], r["op"]                       # op: {"op": "replace", "feature", "code"} for edit_design
    r["tried"]                                               # every strategy with what its build said

The diagnosis is form/build_diag.py's (operation, line, facts). The rewrites, in the order they are tried:

  fillet / chamfer   1. craft.safe_fillet / safe_chamfer on the same edges (it steps the radius down to 75, 50 and
                        25 %, then goes edge by edge, and notes what it did)
                     2. the radius at half, 3. at a quarter (a fillet cannot be wider than the faces it joins)
  cut / fuse         1. craft.safe_cut / safe_union (the boolean engine measures grazing, coincident faces and gaps
                        under 0.05 mm, and tries only the rewrites for that cause)
  intersect          1. craft.safe_intersect
  loft               1. craft.safe_loft (re-seams and resamples the sections, then ruled, then pairwise)
  shell / offset     1. craft.safe_shell (arc, intersection, then thinner walls, noted)
  extrude / face     none: an open or self-crossing outline is the design's to redraw (said, never guessed)

Only the failing line is rewritten when the diagnosis names one; otherwise every matching call in the feature's
method. A rewrite that builds is proposed as one edit_design op; one that does not is reported with its diagnosis.
Two strategies at most are built per feature by default (max_builds), the same retry cap the staged workflow uses.
Nothing here deletes a feature: leaving one out is a decision for the person or the agent, not a repair.
"""
from __future__ import annotations

import ast

MAX_BUILDS = 3


def _offsets(source: str):
    starts, n = [0], 0
    for line in source.splitlines(keepends=True):
        n += len(line.encode("utf-8"))
        starts.append(n)
    return starts


def _span(source_b: bytes, starts, node) -> tuple[int, int]:
    return starts[node.lineno - 1] + node.col_offset, starts[node.end_lineno - 1] + node.end_col_offset


def _seg(source_b: bytes, starts, node) -> str:
    a, b = _span(source_b, starts, node)
    return source_b[a:b].decode("utf-8")


def _apply(source: str, edits: list) -> str:
    """edits: [(node, new text)], spliced from the end so earlier offsets stay right."""
    b = source.encode("utf-8")
    starts = _offsets(source)
    for node, text in sorted(edits, key=lambda e: _span(b, starts, e[0])[0], reverse=True):
        x, y = _span(b, starts, node)
        b = b[:x] + text.encode("utf-8") + b[y:]
    return b.decode("utf-8")


def _need_craft(source: str) -> str:
    if "from form import craft" in source or "import form.craft as craft" in source:
        return source
    lines = source.splitlines(keepends=True)
    tree = ast.parse(source)
    last = max((n.end_lineno for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))), default=0)
    lines.insert(last, "from form import craft\n")
    return "".join(lines)


def _method(tree, fid: str):
    for c in tree.body:
        if isinstance(c, ast.ClassDef):
            for n in c.body:
                if isinstance(n, ast.FunctionDef) and n.name == fid:
                    return n
            for n in c.body:                       # a plain Recipe: the stage is made inside build()
                if isinstance(n, ast.FunctionDef) and n.name == "build":
                    return n
    return None


def _name(c: ast.Call) -> str:
    f = c.func
    return f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")


def _root(e):
    """The shape an edge selection is taken from: body in body.edges().filter_by(...)."""
    while True:
        if isinstance(e, ast.Call):
            e = e.func
        elif isinstance(e, ast.Attribute):
            if e.attr in ("edges", "faces", "wires", "vertices"):
                return e.value
            e = e.value
        elif isinstance(e, ast.Subscript):
            e = e.value
        else:
            return None


def _nodes(fn, line: int | None):
    out = [n for n in ast.walk(fn)]
    if line:
        on = [n for n in out if getattr(n, "lineno", None) is not None and n.lineno <= line <= (n.end_lineno or n.lineno)]
        return on
    return out


def _arg(c: ast.Call, i: int, kw: str):
    if len(c.args) > i:
        return c.args[i]
    return next((k.value for k in c.keywords if k.arg == kw), None)


def _finish_edits(fn, src_b, starts, line, op: str, mode: str, scale: float = 1.0) -> list:
    """Rewrites of fillet/chamfer calls: mode "safe" (craft.safe_*) or "scale" (radius times scale)."""
    edits = []
    want = op
    safe = {"fillet": "safe_fillet", "chamfer": "safe_chamfer"}[op]
    for c in _nodes(fn, line):
        if not isinstance(c, ast.Call) or _name(c) not in (want, safe):
            continue
        if mode == "safe" and _name(c) == safe:
            continue
        # the free function takes the edges first (body.edges()...); the method takes the radius first
        method = isinstance(c.func, ast.Attribute) and _name(c) == want and c.args and _root(c.args[0]) is None
        if _name(c) == safe:                                  # craft.safe_fillet(shape, edges, r)
            shape, edges, r = _arg(c, 0, "shape"), _arg(c, 1, "edges"), _arg(c, 2, "radius" if op == "fillet" else "length")
        elif method:                                          # shape.fillet(r, edges)
            shape, r, edges = c.func.value, _arg(c, 0, "radius" if op == "fillet" else "length"), _arg(c, 1, "edge_list")
        else:                                                 # fillet(edges, r)
            edges, r = _arg(c, 0, "objects"), _arg(c, 1, "radius" if op == "fillet" else "length")
            shape = _root(edges) if edges is not None else None
        if r is None or edges is None:
            continue
        rs = _seg(src_b, starts, r)
        rs = rs if scale == 1.0 else f"({rs}) * {scale:g}"
        if mode == "safe":
            if shape is None:
                continue
            edits.append((c, f"craft.{safe}({_seg(src_b, starts, shape)}, {_seg(src_b, starts, edges)}, {rs})"))
        else:
            edits.append((r, rs))
    return edits


def _boolean_edits(fn, src_b, starts, line, op: str) -> list:
    edits = []
    cls = {"cut": ast.Sub, "fuse": ast.Add}
    helper = {"cut": "safe_cut", "fuse": "safe_union", "intersect": "safe_intersect"}[op]
    for n in _nodes(fn, line):
        if op in cls and isinstance(n, ast.BinOp) and isinstance(n.op, cls[op]) \
                and not isinstance(n.left, ast.Constant) and not isinstance(n.right, ast.Constant):
            if any(isinstance(x, ast.Subscript) and isinstance(x.value, ast.Name) and x.value.id == "v"
                   for x in (n.left, n.right)):
                continue                                      # v["a"] - v["b"]: numbers, not shapes
            edits.append((n, f"craft.{helper}({_seg(src_b, starts, n.left)}, {_seg(src_b, starts, n.right)})"))
        if op in cls and isinstance(n, ast.AugAssign) and isinstance(n.op, cls[op]) and isinstance(n.target, ast.Name):
            t = n.target.id
            edits.append((n, f"{t} = craft.{helper}({t}, {_seg(src_b, starts, n.value)})"))
        if op == "intersect" and isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitAnd):
            edits.append((n, f"craft.{helper}({_seg(src_b, starts, n.left)}, {_seg(src_b, starts, n.right)})"))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == {"cut": "cut", "fuse": "fuse",
                                                                                            "intersect": "intersect"}[op] \
                and n.args and not (isinstance(n.func.value, ast.Name) and n.func.value.id == "craft"):
            edits.append((n, f"craft.{helper}({_seg(src_b, starts, n.func.value)}, "
                             + ", ".join(_seg(src_b, starts, a) for a in n.args) + ")"))
    # outermost only: drop edits inside another edit's node
    keep = []
    spans = [(_span(src_b, starts, e[0]), e) for e in edits]
    for (a, b), e in spans:
        if not any((x <= a and b <= y) and (x, y) != (a, b) for (x, y), _e in spans):
            keep.append(e)
    return keep


def _call_rename(fn, src_b, starts, line, names: tuple, helper: str) -> list:
    edits = []
    for c in _nodes(fn, line):
        if isinstance(c, ast.Call) and _name(c) in names and not (
                isinstance(c.func, ast.Attribute) and isinstance(c.func.value, ast.Name) and c.func.value.id == "craft"
                and c.func.attr == helper):
            edits.append((c.func, f"craft.{helper}"))
    return edits


def _shell_edits(fn, src_b, starts, line, scale: float = 1.0) -> list:
    edits = []
    for c in _nodes(fn, line):
        if isinstance(c, ast.Call) and _name(c) == "offset" and not (
                isinstance(c.func, ast.Attribute) and isinstance(c.func.value, ast.Name) and c.func.value.id == "craft"):
            obj, amt, op = _arg(c, 0, "objects"), _arg(c, 1, "amount"), _arg(c, 2, "openings")
            if obj is None or amt is None:
                continue
            a = _seg(src_b, starts, amt)
            t = f"abs({a})" if scale == 1.0 else f"abs({a}) * {scale:g}"
            edits.append((c, f"craft.safe_shell({_seg(src_b, starts, obj)}, {t}, "
                             f"{_seg(src_b, starts, op) if op is not None else 'None'}, inward=({a}) < 0)"))
        elif scale != 1.0 and isinstance(c, ast.Call) and _name(c) in ("safe_shell", "shell") and len(c.args) >= 2:
            edits.append((c.args[1], f"({_seg(src_b, starts, c.args[1])}) * {scale:g}"))
    return edits


SPLIT = ("solid(s) where", "solids; the design declares", "does not reach", "left no solid")


def operation_of(d: dict, code: str = "") -> str:
    """The failing operation: the diagnosis's, else, when a feature check failed on its result (it left no solid,
    or more solids than declared), the operation the feature's own code runs (build_diag.classify, in its order:
    fillet, chamfer, loft, sweep, shell, revolve, extrude, fuse, cut ...), else a fuse for a split."""
    op = d.get("operation") or ""
    if op and op != "python":
        return op
    text = " ".join(str(d.get(k) or "") for k in ("summary", "cause", "message"))
    if any(s in text for s in SPLIT):
        if code:
            from ..build_diag import classify
            body = "\n".join(ln for ln in code.splitlines()[1:] if not ln.strip().startswith(("@", "#")))
            found = classify("", body)
            if found and found not in ("extrude", "face", "revolve"):
                return found
        return "fuse"
    return op


STRATEGIES = {
    "fillet": [("safe_fillet", "craft.safe_fillet steps the radius down and goes edge by edge", "safe", 1.0),
               ("half_radius", "the fillet radius at half (a fillet cannot be wider than the faces it joins)", "scale", 0.5),
               ("quarter_radius", "the fillet radius at a quarter", "scale", 0.25)],
    "chamfer": [("safe_chamfer", "craft.safe_chamfer steps the length down and goes edge by edge", "safe", 1.0),
                ("half_length", "the chamfer length at half", "scale", 0.5)],
    "cut": [("safe_cut", "craft.safe_cut: the boolean engine measures the cause and tries its rewrites", "", 1.0)],
    "fuse": [("safe_union", "craft.safe_union: closes gaps under 0.05 mm, measures overlap and coincident faces", "", 1.0)],
    "intersect": [("safe_intersect", "craft.safe_intersect", "", 1.0)],
    "loft": [("safe_loft", "craft.safe_loft re-seams and resamples the sections, then ruled, then pairwise", "", 1.0)],
    "shell": [("safe_shell", "craft.safe_shell tries arc and intersection offsets, then thinner walls", "", 1.0),
              ("half_wall", "the wall at half in craft.safe_shell (a wall thicker than the body's smallest inside "
                            "radius folds over)", "", 0.5),
              ("quarter_wall", "the wall at a quarter in craft.safe_shell", "", 0.25)],
}


def candidates(source: str, fid: str, diagnosis: dict | None) -> list[dict]:
    """The rewrites to try for this diagnosis, in order, each a whole source (no kernel)."""
    d = dict((diagnosis or {}).get("diagnosis") or diagnosis or {})
    d.setdefault("message", (diagnosis or {}).get("message", ""))
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    fn = _method(tree, fid)
    if fn is None:
        return []
    op = operation_of(d, ast.get_source_segment(source, fn) or "")
    line = d.get("line") if op == d.get("operation") else None
    if op not in STRATEGIES:
        return []
    if line and not (fn.lineno <= line <= fn.end_lineno):
        line = None                                   # the line is in a helper: rewrite within the feature
    b = source.encode("utf-8")
    starts = _offsets(source)
    out = []
    for sid, why, mode, scale in STRATEGIES[op]:
        edits = []
        for ln in ([line, None] if line else [None]):
            if op in ("fillet", "chamfer"):
                edits = _finish_edits(fn, b, starts, ln, op, mode, scale)
            elif op in ("cut", "fuse", "intersect"):
                edits = _boolean_edits(fn, b, starts, ln, op)
            elif op == "loft":
                edits = _call_rename(fn, b, starts, ln, ("loft",), "safe_loft")
            elif op == "shell":
                edits = _shell_edits(fn, b, starts, ln, scale)
                if scale == 1.0:
                    edits += _call_rename(fn, b, starts, ln, ("shell",), "safe_shell")
            if edits:
                break
        if not edits:
            continue
        new = _apply(source, edits)
        if "craft." in new:
            new = _need_craft(new)
        try:
            nt = ast.parse(new)
        except SyntaxError:
            continue
        nfn = _method(nt, fid)
        code = ast.get_source_segment(new, nfn, padded=False) if nfn is not None else None
        out.append({"id": sid, "why": why, "source": new, "edits": len(edits),
                    "op": {"op": "replace", "feature": fid, "code": code} if nfn is not None and nfn.name == fid
                    else {"op": "replace", "def": "build", "code": code}})
    return out


def run(source: str, fid: str, diagnosis: dict | None, build, max_builds: int = MAX_BUILDS) -> dict:
    """Try the candidates in order with build(source) -> (ok, diagnosis or None); stop at the first that builds."""
    tried = []
    cands = candidates(source, fid, diagnosis)
    d = dict((diagnosis or {}).get("diagnosis") or diagnosis or {})
    d.setdefault("message", (diagnosis or {}).get("message", ""))
    if not cands:
        why = (f"No known rewrite for a failing {operation_of(d) or 'step'}" if operation_of(d) not in STRATEGIES
               else "The strategies found nothing to rewrite in the feature")
        return {"fixed": False, "tried": [], "why": why + ": " + "; ".join((d.get("fixes") or [])[:2]),
                "evidence": "computed"}
    for c in cands[:max_builds]:
        ok, diag = build(c["source"])
        tried.append({"strategy": c["id"], "why": c["why"], "ok": bool(ok),
                      "diagnosis": ((diag or {}).get("diagnosis") or {}).get("summary") or (diag or {}).get("message")})
        if ok:
            return {"fixed": True, "strategy": c["id"], "why": c["why"], "op": c["op"], "source": c["source"],
                    "tried": tried, "evidence": "computed"}
    return {"fixed": False, "tried": tried, "why": "Every known rewrite failed to build; the diagnosis stands.",
            "evidence": "computed"}
