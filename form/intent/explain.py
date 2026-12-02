"""Explain a design in words: what it is, how it is built, what sets its size, what it meets, what the rules say.

Read from the source's intent graph and the rules, so it never says more than the code holds: a feature is named by
its label and the parameters it reads, a dimension by its value and unit, a fit by the parameter that holds it.
Evidence: "static" (the code), plus the rules' own classes on each row.
"""
from __future__ import annotations

import ast


def _class_text(source: str) -> tuple[str, str]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return "", ""
    from .graph import design_class
    cls = design_class(tree)
    title = summary = ""
    for n in (cls.body if cls else []):
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Tuple) and len(n.targets) == 1 \
                and isinstance(n.targets[0], ast.Tuple):
            names = [getattr(t, "id", "") for t in n.targets[0].elts]
            vals = [x.value if isinstance(x, ast.Constant) else "" for x in n.value.elts]
            d = dict(zip(names, vals))
            title, summary = d.get("title", title), d.get("summary", summary)
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) \
                and isinstance(n.value, ast.Constant):
            if n.targets[0].id == "title":
                title = n.value.value
            if n.targets[0].id == "summary":
                summary = n.value.value
    return str(title or ""), str(summary or "")


def _fmt(x, unit):
    return f"{x:g} {unit}".strip() if isinstance(x, (int, float)) else str(x)


def explain(source: str, values: dict | None = None, ctx=None, name: str = "") -> dict:
    from . import graph as graph_mod
    from . import rules as rules_mod
    g = graph_mod.of(source)
    v = graph_mod.values_of(g, values)
    title, summary = _class_text(source)
    P = g["params"]
    size = [k for k, p in P.items() if p["role"] in graph_mod.SIZE_ROLES and p.get("group") == "brief"] or \
           [k for k, p in P.items() if p["role"] in ("height", "width", "length")]
    steps = []
    for i, (fid, f) in enumerate(g["features"].items(), 1):
        reads = f.get("reads") or [k for k, p in P.items() if fid in p["features"]]
        steps.append({"n": i, "feature": fid, "label": f["label"], "role": f["role"],
                      "reads": [f"{P[k]['label']} {_fmt(v.get(k), P[k].get('unit', ''))}" for k in reads if k in P]})
    meets = [{"param": k, "label": p["label"], "value": v.get(k), "unit": p.get("unit"), "why": p["frozen_why"]}
             for k, p in P.items() if p["frozen"]]
    rows = rules_mod.check(g, v, ctx) if ctx is not None else []
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in ("pass", "warn", "fail", "not_checked")}
    lines = [f"{title or name or 'This design'}: {summary}".rstrip(": ")]
    if size:
        lines.append("Size: " + ", ".join(f"{P[k]['label'].lower()} {_fmt(v.get(k), P[k].get('unit', ''))}"
                                         for k in size[:6]) + ".")
    if steps:
        lines.append("Built in " + str(len(steps)) + " features: " + "; ".join(
            f"{s['n']}. {s['label']}" + (f" ({', '.join(s['reads'][:3])})" if s["reads"] else "") for s in steps) + ".")
    if meets:
        lines.append("Where it meets other parts (kept when the design is edited): " + ", ".join(
            f"{m['label'].lower()} {_fmt(m['value'], m.get('unit') or '')}" for m in meets[:6]) + ".")
    walls = g["roles"].get("wall", [])
    if walls:
        lines.append("Walls: " + ", ".join(f"{P[k]['label'].lower()} {_fmt(v.get(k), P[k].get('unit', ''))}"
                                          for k in walls[:4]) + ".")
    if rows:
        lines.append(f"Design rules for {ctx.process or ctx.purpose}: {counts['pass']} met, {counts['warn']} "
                     f"recommendations missed, {counts['fail']} limits missed, {counts['not_checked']} not checked.")
    return {"text": "\n".join(lines), "title": title, "summary": summary, "steps": steps, "meets": meets,
            "size": {k: v.get(k) for k in size}, "rules": counts, "evidence": "static",
            "roles": {r: ks for r, ks in g["roles"].items()}}
