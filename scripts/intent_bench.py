"""The design-intelligence benchmark: critique before and after the safe fixes, repair of failing features, and
preflight catches, measured on Form Studio's own exemplars with real kernel builds (form/intent/bench.py).

    .venv/bin/python scripts/intent_bench.py                 # writes docs/benchmarks/design-intel.json and .md
    .venv/bin/python scripts/intent_bench.py --only i_beam,wall_hook --no-write

The heavy exemplars (helmets, masks, the mouse ...) are left out unless --heavy: minutes each.
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _pct(a, b):
    return f"{100 * a / b:.0f} %" if b else "n/a"


def markdown(res: dict) -> str:
    c, r, p = res["critique"], res["repair"], res["preflight"]
    built = [x for x in c if x["built"]]
    fixed = [x for x in built if x.get("safe_fixes")]
    fb = [x for x in fixed if x.get("fixed_built")]
    lines = [
        "# Design intelligence benchmark",
        "",
        f"Run {res['date']} on {res['machine']}, build123d {res['build123d']}, {res['seconds']:.0f} s in all. "
        "Written by `scripts/intent_bench.py` from real kernel builds of Form Studio's exemplars "
        "(`form/intent/bench.py`). No external benchmark runs here without a model (`form bench` needs one to write "
        "the designs), so this is a local one, and it measures only what it says.",
        "",
        "Evidence classes: build results are **computed** (the kernel built it or did not); scores are **heuristic** "
        "(a ranking aid whose every deduction names its cause, `form/intent/score.py`); rule limits are **specified** "
        "by the source each rule cites (`form/intent/rules.py`).",
        "",
        "## 1. Self-critique: score before and after the safe fixes",
        "",
        f"- Exemplars built: {len(built)} of {len(c)}" + (f" (did not build: {', '.join(x['name'] for x in c if not x['built'])})"
                                                         if len(built) < len(c) else ""),
        f"- Mean overall score before: {statistics.mean(x['before'] for x in built):.1f}" if built else "- no builds",
        f"- Designs with at least one safe fix: {len(fixed)} of {len(built)}",
        f"- Fixed designs that still build: {len(fb)} of {len(fixed)}",
    ]
    if fb:
        lines.append(f"- On those {len(fb)}: mean score {statistics.mean(x['before'] for x in fb):.1f} -> "
                     f"{statistics.mean(x['after'] for x in fb):.1f}")
    lines += ["", "| Design | Process | Before | After | Safe fixes | Changes | S_min mm³ before -> after |",
              "|---|---|---|---|---|---|---|"]
    for x in c:
        if not x["built"]:
            lines.append(f"| {x['name']} | {x['process']} | did not build | | | | |")
            continue
        ch = ", ".join(f"{k} = {v:g}" for k, v in (x.get("changes") or {}).items())
        sec = (f"{x.get('section_before')} -> {x.get('section_after')}" if x.get("safe_fixes") else "")
        lines.append(f"| {x['name']} | {x['process']} | {x['before']} | {x.get('after', '')} | {x['safe_fixes']} | {ch} | {sec} |")
    rr = [x for x in r if x.get("fails_as_given") and "repaired" in x]
    ok = [x for x in rr if x["repaired"]]
    lines += ["", "## 2. Repair of a failing feature", "",
              "Each FeatureDesign exemplar gets one deliberately failing feature appended. Before: the build as given "
              "(no repair). After: `repair.run`, at most three candidate builds. Repaired means the kernel built a "
              "valid solid whose volume the feature changed; it does not prove the shape is the one intended (a "
              "safe_fillet may round at a quarter of the radius asked, a shell may be thinner): the craft notes say "
              "what each helper gave up.", "",
              f"- Mutations that failed as given: {len(rr)} of {len(r)} "
              f"({len(r) - len(rr)} built anyway, failed outside the feature or ran past the "
              f"{res.get('build_timeout', 90):g} s build limit, and are not counted"
              + (f"; past the limit: {', '.join(x['name'] + '/' + x['kind'] for x in r if x.get('timeout'))}"
                 if any(x.get("timeout") for x in r) else "") + ")",
              f"- Built before repair: 0 of {len(rr)} (by construction: only failing ones are counted)",
              f"- Built after repair: {len(ok)} of {len(rr)} ({_pct(len(ok), len(rr))})", "",
              "| Mutation | Failed as given | Repaired | Strategies that built |", "|---|---|---|---|"]
    for kind in sorted({x["kind"] for x in r}):
        xs = [x for x in rr if x["kind"] == kind]
        strat = {}
        for x in xs:
            if x["repaired"]:
                strat[x["strategy"]] = strat.get(x["strategy"], 0) + 1
        lines.append(f"| {kind} | {len(xs)} | {sum(1 for x in xs if x['repaired'])} | "
                     + (", ".join(f"{k} x{v}" for k, v in sorted(strat.items())) or "none") + " |")
    pr = p["rows"]
    lines += ["", "## 3. Preflight: mistakes caught without the kernel", "",
              "Before: the rules that existed before this work; after: with `param_ranges`, `degenerate` and "
              "`fillet_size`.", "", "| Mistake | Cases | Caught before | Caught after |", "|---|---|---|---|"]
    for kind in sorted({x["kind"] for x in pr}):
        xs = [x for x in pr if x["kind"] == kind]
        lines.append(f"| {kind} | {len(xs)} | {sum(x['before'] for x in xs)} | {sum(x['after'] for x in xs)} |")
    lines += ["", f"False alarms of the new preflight rules on the {p['exemplars_checked']} unmodified exemplars: "
              f"{p['false_alarms_on_exemplars']}.", "",
              "## What this does not show", "",
              "- The scores are heuristic. A higher score is not a stronger or better part; the strength axis is a set "
              "of proxies (R/T at the smallest round, sharp creases, paper-thin walls). `strength_study` is the result.",
              "- Most exemplars have few parameters the rules can read (the rule rows are mostly n/a or not checked), "
              "so few get a safe fix. That is the honest coverage today, not a ceiling.",
              "- The repair mutations are synthetic. Real failures written by an agent are more varied; the rewrites "
              "cover fillet, chamfer, boolean, loft and shell failures only.",
              "- Ergonomics is not scored: there is no sourced table of grip sizes or button forces in Form Studio yet.",
              "- The safe fixes are applied by `design_rules(apply=True)` as their own revision, undoable rule by rule; "
              "they do not go through the background refinement job, whose operators add geometry features rather "
              "than change parameter values. Folding them in needs a parameter-patch kind of refine operator.",
              ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--heavy", action="store_true")
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args(argv)
    from form.intent import bench
    names = [n for n in a.only.split(",") if n] or bench.exemplar_names(include_heavy=a.heavy)
    t0 = time.time()
    print(f"critique: {len(names)} exemplars")
    c = bench.critique(names)
    print("repair")
    r = bench.repair_suite(names)
    print("preflight")
    p = bench.preflight_suite(names)
    import build123d
    res = {"date": time.strftime("%Y-%m-%d"), "machine": f"{platform.system()} {platform.machine()}",
           "build123d": build123d.__version__, "build_timeout": bench.BUILD_TIMEOUT, "seconds": time.time() - t0, "critique": c, "repair": r, "preflight": p}
    md = markdown(res)
    if not a.no_write:
        out = ROOT / "docs" / "benchmarks"
        (out / "design-intel.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        (out / "design-intel.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
