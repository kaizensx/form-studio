"""Design intelligence on a project in a Studio: what the MCP tools and the CLI call.

Every kernel step goes through the worker (Studio._k); this module imports no OCCT. A change is a revision made by
Studio.commit or Studio.update_design (so it builds before it is kept, and expect_head refuses a stale edit).

  rules(st, pid, apply=False)      the intent rules, the self-critique score and the ranked fixes; apply=True keeps
                                   the safe fixes as one revision, recorded on it (rev["intent"]) so each can be undone
  undo(st, pid, rule=None)         a new revision that puts back the values one rule's fix (or every fix) changed
  edit(st, pid, text, apply=False) an intent-aware edit (form/intent/edits.py)
  explain(st, pid)                 the design in words (form/intent/explain.py)
  repair(st, pid, feature, code)   a failing feature through the known rewrites (form/intent/repair.py)
  table(st, pid, rows, scales)     a design table (form/intent/family.py), saved as variants with save=True
"""
from __future__ import annotations

import json

from . import graph as graph_mod
from . import rules as rules_mod
from . import score as score_mod


def _err(msg: str, hint: str = "", status: int = 400, **kw):
    from ..studio import StudioError
    return StudioError(msg, hint, status=status, **kw)


def context_for(st, p: dict, process: str = "", material: str = "", textured: float | None = None):
    from .. import purpose as purpose_mod
    d = p.get("design") or {}
    return rules_mod.context(purpose=purpose_mod.of(p), process=process or purpose_mod.process(p),
                             material=material or str((d.get("brief") or {}).get("material") or ""),
                             brief=d.get("brief") or p.get("brief") or "", textured=textured)


def _source(st, p: dict) -> str:
    src = st.source_text(p)
    if not src:
        raise _err("This design has no source to read.", "Design rules read a design written as code "
                   "(create_design); a built-in building block is checked with manufacturability.")
    return src


def guidance(process: str = "", purpose: str = "", material: str = "", brief=None) -> dict:
    """The rules to design to before any code exists (no project needed)."""
    return rules_mod.guidance(rules_mod.context(purpose=purpose or "model", process=process, material=material,
                                                brief=brief))


def _measure(st, p: dict, values: dict) -> tuple[dict | None, dict | None, str]:
    key = st.keys(p)["geometry"]
    try:
        m = st._k("critique_metrics", key=key, recipe_id=st.rid(p), values=values, p=p, timeout=300)
    except Exception as e:                           # the score says what it could not measure
        return None, None, f"metrics not computed: {type(e).__name__}: {e}"[:200]
    try:
        sec = st._k("intent_section", key=key, recipe_id=st.rid(p), values=values, p=p, timeout=120)
    except Exception:
        sec = None
    return m, sec, ""


def rules(st, pid: str, process: str = "", material: str = "", measure: bool = True, apply: bool = False,
          expect_head: int | None = None) -> dict:
    p = st.load(pid)
    src = _source(st, p)
    ctx = context_for(st, p, process, material)
    values = dict(st.rev(p)["values"])
    g = graph_mod.of(src)
    m, sec, why = _measure(st, p, values) if measure else (None, None, "not measured (measure=False)")
    s = score_mod.of(src, values, ctx, metrics=m, section=sec, g=g)
    score_mod.validate_fixes(src, values, s["fixes"])
    out = {"project": pid, "rev": p["head"], "context": ctx.public(), "score": _public_score(s),
           "rows": s["rows"], "fixes": s["fixes"], "measured": why or "critique metrics and the mid-height section",
           "guidance": rules_mod.guidance(ctx)["text"]}
    if not apply:
        safe = score_mod.combine_safe(s["fixes"])
        out["next"] = (f"{len(safe)} safe fix(es) can be applied as one revision: design_rules(apply=True). "
                       if safe else "No safe fix to apply. ") + "The others are suggestions: edit_design with their ops."
        return out
    safe = score_mod.combine_safe(s["fixes"])
    if not safe:
        out["applied"] = None
        out["next"] = "Nothing safe to apply."
        return out
    applied = [f for f in s["fixes"] if f.get("safe")]
    note = "Design rules: " + "; ".join(f"{f['rule']} {f['param']} {f['from']:g} → {f['to']:g}" for f in applied)[:300]
    p2 = st.commit(p, safe, note=note, origin="intent", expect_head=expect_head if expect_head is not None else p["head"])
    n = p2["head"]
    _record(st, pid, n, {"kind": "fixes", "fixes": [{k: f.get(k) for k in ("rule", "param", "from", "to", "why", "partial")}
                                                    for f in applied], "from_rev": p["head"]})
    after = None
    if measure:
        p3 = st.load(pid)
        m2, sec2, _w = _measure(st, p3, dict(st.rev(p3)["values"]))
        after = _public_score(score_mod.of(src, dict(st.rev(p3)["values"]), ctx, metrics=m2, section=sec2, g=g))
    out.update(applied={"rev": n, "changes": safe, "note": note}, score_after=after,
               next="Each fix can be undone alone: design_rules(undo=<rule id>), or all with undo=\"all\".")
    return out


def _public_score(s: dict) -> dict:
    return {"overall": s["overall"], "axes": {a: {"score": x["score"], "evidence": x["evidence"],
                                                  "deductions": x["deductions"], "unproven": x.get("unproven", []),
                                                  **({"facts": x["facts"]} if x.get("facts") else {})}
                                              for a, x in s["axes"].items()}, "note": s["note"]}


def _record(st, pid: str, n: int, meta: dict) -> None:
    with st.lock(pid):
        p = st.load(pid)
        for rev in p["revisions"]:
            if rev["n"] == n:
                rev["intent"] = json.loads(json.dumps(meta, default=str))
        st.save(p)


def undo(st, pid: str, rule: str = "all", expect_head: int | None = None) -> dict:
    """Put back the values the newest design-rules revision changed: for one rule, or every one ("all")."""
    p = st.load(pid)
    rev = next((r for r in sorted(p["revisions"], key=lambda r: -r["n"])
                if (r.get("intent") or {}).get("kind") == "fixes"), None)
    if rev is None:
        raise _err("No design-rules revision to undo.", "design_rules(apply=True) makes one.", status=404)
    fixes = [f for f in rev["intent"]["fixes"] if rule in ("all", "", None) or f["rule"] == rule]
    if not fixes:
        raise _err(f"r{rev['n']} has no fix for “{rule}”.",
                   "Fixes on it: " + ", ".join(sorted({f['rule'] for f in rev['intent']['fixes']})) + ".", status=404)
    head = st.rev(p)["values"]
    back = {f["param"]: f["from"] for f in fixes if f["param"] in head and head[f["param"]] == f["to"]}
    if not back:
        raise _err("Those values have changed since; there is nothing to put back.",
                   "Set them with edit_design (set_param) instead.", status=409)
    note = "Undo design rules: " + ", ".join(f"{k} → {x:g}" for k, x in back.items())
    p2 = st.commit(p, back, note=note, origin="intent", expect_head=expect_head if expect_head is not None else p["head"])
    _record(st, pid, p2["head"], {"kind": "undo", "of_rev": rev["n"], "values": back})
    return {"project": pid, "rev": p2["head"], "restored": back, "note": note}


def edit(st, pid: str, text: str, keep: str = "ratios", apply: bool = False, expect_head: int | None = None,
         process: str = "", material: str = "") -> dict:
    p = st.load(pid)
    src = _source(st, p)
    g = graph_mod.of(src)
    ctx = context_for(st, p, process, material)
    values = dict(st.rev(p)["values"])
    from .edits import interpret
    r = interpret(text, g, values, ctx, keep=keep)
    if r["understood"] and r["values"]:
        from .. import preflight
        new = [f for f in preflight.check(src, {**values, **r["values"]})["findings"] if f["severity"] == "error"]
        old = {preflight.key(f) for f in preflight.check(src, values)["findings"] if f["severity"] == "error"}
        r["constraints"] = [f["message"] for f in new if preflight.key(f) not in old]
    out = {"project": pid, "rev": p["head"], **r}
    if apply and r["understood"] and r["values"]:
        if r.get("constraints"):
            raise _err("The design's own checks refuse these values: " + "; ".join(r["constraints"])[:400],
                       "Adjust the amount, or change the parameters with edit_design.", status=422)
        note = f"“{text.strip()[:80]}”: " + ", ".join(f"{c['param']} {c['from']:g} → {c['to']:g}" for c in r["changes"]
                                                       if c["to"] != c["from"])
        p2 = st.commit(p, r["values"], note=note[:300], origin="intent",
                       expect_head=expect_head if expect_head is not None else p["head"])
        out.update(applied={"rev": p2["head"], "note": note[:300]})
    elif r["understood"]:
        out["next"] = "preview_change(values) to look first, then intent_edit(apply=True) or edit_design(ops)."
    return out


def explain(st, pid: str, process: str = "", material: str = "") -> dict:
    from .explain import explain as _explain
    p = st.load(pid)
    src = _source(st, p)
    return {"project": pid, "rev": p["head"],
            **_explain(src, dict(st.rev(p)["values"]), context_for(st, p, process, material), name=p.get("name", ""))}


def repair(st, pid: str, feature: str = "", code: str = "", apply: bool = False, expect_head: int | None = None,
           max_builds: int = 3) -> dict:
    """Repair a failing feature: the head's skipped feature, or `code` for `feature` that did not build."""
    from .. import featureprog
    from ..studio import SOLID_TOL
    from .repair import run
    p = st.load(pid)
    src = featureprog.strip_partial(_source(st, p))
    if code:
        if not feature:
            raise _err("Name the feature the code is for.", "repair_feature(project, feature=..., code=...).")
        src = featureprog.replace_feature(src, feature, code)
    values = dict(st.rev(p)["values"])
    target = [feature]

    def build(s: str):
        try:
            rid = st._load_design(s)
        except Exception as e:
            return False, {"message": str(e)[:300]}
        vals = {**{k: x for k, x in st.recipes[rid].defaults().items()}, **{k: x for k, x in values.items()
                                                                          if k in st.recipes[rid].defaults()}}
        try:
            sm = st._k("summary", key=st.geometry_key(p, rid, vals), recipe_id=rid, values=vals, tol=SOLID_TOL, p=p,
                       timeout=st.build_timeout(p, rid))
        except Exception as e:
            pub = e.public() if hasattr(e, "public") else {"message": str(e)}
            return False, pub
        want = target[0]
        sk = [x for x in (sm.get("skipped") or []) if not want or x["feature"] == want]
        e = next((x for x in sm.get("build_log") or [] if want and x.get("feature") == want), {})
        if not sk and e.get("unchanged"):             # a rewrite that builds by doing nothing is no repair
            return False, {"message": f"{want} built but changed nothing"}
        return (not sk), (sk[0] if sk else None)

    ok, diag = build(src)
    if ok:
        return {"project": pid, "fixed": False, "already_builds": True,
                "why": f"{feature or 'Every feature'} builds as it is: nothing to repair."}
    fid = feature or (diag or {}).get("feature")
    if not fid:
        raise _err("The design does not build, and no feature is named in the failure.",
                   (diag or {}).get("message", "")[:300])
    target[0] = fid
    r = run(src, fid, diag, build, max_builds=max_builds)
    out = {"project": pid, "feature": fid, "diagnosis": (diag or {}).get("diagnosis") or diag,
           **{k: v for k, v in r.items() if k != "source"}}
    if apply and r["fixed"]:
        p2 = st.update_design(p, r["source"], note=f"Repair {fid}: {r['strategy']}", origin="intent",
                              expect_head=expect_head if expect_head is not None else p["head"])
        out["applied"] = {"rev": p2["head"]}
    elif r["fixed"]:
        out["next"] = "edit_design(ops=[op]) keeps it, or repair_feature(apply=True)."
    return out


def table(st, pid: str, rows: list | None = None, scales: dict | None = None, save: bool = False,
          process: str = "", material: str = "") -> dict:
    from .family import table as _table
    p = st.load(pid)
    head = st.rev(p)["values"]
    for r in rows or []:                      # checked before the design is read: a name it does not have is refused
        unknown = [k for k in ((r.get("values") if isinstance(r, dict) else None) or {}) if k not in head]
        if unknown:
            from ..studio import unknown_params
            raise unknown_params(unknown, head)
    src = _source(st, p)
    t = _table(src, dict(st.rev(p)["values"]), rows=rows, scales=scales, ctx=context_for(st, p, process, material))
    t["project"] = pid
    if save:
        from .. import variants
        saved = []
        for r in t["rows"]:
            if not r["ok"] or not r["changes"]:
                r["saved"] = False
                r["why_not_saved"] = "no change from the head" if r["ok"] else "breaks a constraint"
                continue
            try:
                variants.save(st, st.load(pid), r["name"], values=r["changes"], note=f"design table: {r['how']}",
                              by="agent")
                r["saved"] = True
                saved.append(r["name"])
            except Exception as e:                    # a variant that does not build is reported, never hidden
                r["saved"] = False
                r["why_not_saved"] = str(e)[:200]
        t["saved"] = saved
        t["next"] = "list_variants shows them; each builds on demand."
    return t
