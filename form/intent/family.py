"""A design table: a family of variants of one design, each row a full set of values checked before anything is built.

    t = family.table(source, values, rows=[{"name": "Small", "values": {"width": 60}}], ctx=ctx)
    t = family.table(source, values, scales={"S": 0.8, "M": 1.0, "L": 1.25}, ctx=ctx)

A row given by scale is made the way an intent edit makes "20 % bigger" (form/intent/edits.py): every free size
scales, the walls and rounds keep their ratios, fits and holes stay. Each row reports its changes from the head, the
design's own constraints on those values (preflight's dry run: computed from the design's numbers, no geometry),
and the intent rules' rows (specified limits). A row that breaks a constraint is marked, never dropped. The rows are
saved as named variants by api.design_table (form/variants.py), so each one is built by the kernel on demand.
"""
from __future__ import annotations


def _row_checks(source: str, values: dict, ctx) -> dict:
    from .. import preflight
    from . import graph as graph_mod
    from . import rules as rules_mod
    pf = preflight.check(source, values)
    errs = [f["message"] for f in pf["findings"] if f["severity"] == "error"]
    rows = rules_mod.check(graph_mod.of(source), values, ctx) if ctx is not None else []
    bad = [f"{r['rule']}: {r['text']}" for r in rows if r["status"] in ("warn", "fail")]
    return {"constraints": errs, "rules": bad, "ok": not errs}


ROW_KEYS = ("name", "values")          # a design table row: {name, values: {param: value}}


def table(source: str, values: dict, rows: list | None = None, scales: dict | None = None, ctx=None) -> dict:
    from . import edits
    from . import graph as graph_mod
    g = graph_mod.of(source)
    base = graph_mod.values_of(g, values)
    out = []
    for name, f in (scales or {}).items():
        f = float(f)
        if abs(f - 1) < 1e-9:
            vals, changes = dict(base), []
        else:
            r = edits.interpret(f"{abs(f - 1) * 100:.6g}% {'bigger' if f > 1 else 'smaller'}", g, base, ctx)
            vals, changes = {**base, **r.get("values", {})}, r.get("changes", [])
        out.append({"name": str(name), "values": vals, "changes": {c["param"]: c["to"] for c in changes
                                                                   if c["to"] != c["from"]}, "how": f"scale {f:g}"})
    for r in rows or []:
        unknown = [k for k in (r.get("values") or {}) if k not in base]
        if unknown:                         # a value for a parameter the design does not have is refused, not dropped
            from ..studio import unknown_params
            raise unknown_params(unknown, base)
        vals = {**base, **(r.get("values") or {})}
        out.append({"name": str(r.get("name") or f"Variant {len(out) + 1}"), "values": vals,
                    "changes": {k: x for k, x in vals.items() if x != base.get(k)}, "how": "given"})
    for row in out:
        params = g["params"]
        for k, x in row["changes"].items():
            p = params.get(k)
            if p and not (float(p["min"]) - 1e-9 <= float(x) <= float(p["max"]) + 1e-9):
                row.setdefault("out_of_range", []).append(f"{k} = {x:g} outside {p['min']:g}–{p['max']:g}")
        row.update(_row_checks(source, row["values"], ctx))
        if row.get("out_of_range"):
            row["ok"] = False
    columns = sorted({k for r in out for k in r["changes"]})
    return {"columns": columns, "rows": out, "evidence": "computed (dry run of the design's own numbers), not built",
            "next": "Save the rows as variants (design_table with save=True); each builds on demand."}
