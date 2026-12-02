"""Time workloads (scripts/perf/workloads.py) with the Python originals and with the native ports, alternating runs.

    .venv/bin/python -m scripts.perf.ab render mesh --runs 3 --json out.json

Each run is a fresh process with a fresh temporary data folder. "python" runs set FAST_ANYTHING_DISABLE=1, so every
ported module keeps its Python; "native" runs use whatever scripts/build_native.py built. Reports the median of the
whole workload and of each tool step (summed per tool) for both, and the ratio.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def one(workload: str, native: bool) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("FORM_DATA", "FAST_ANYTHING_DISABLE")}
    env["FORM_SKIP_UI"] = "1"
    if not native:
        env["FAST_ANYTHING_DISABLE"] = "1"
    out = subprocess.run([sys.executable, "-m", "scripts.perf.workloads", workload], cwd=ROOT, env=env,
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    if out.returncode:
        raise SystemExit(f"{workload} failed:\n{out.stderr[-3000:]}")
    steps, total = {}, None
    for line in out.stdout.splitlines():
        if not line.startswith("{"):
            continue
        d = json.loads(line)
        if "workload" in d:
            total = d["total_s"]
        elif "tool" in d:
            steps[d["tool"]] = steps.get(d["tool"], 0.0) + d["s"]
    return {"total_s": total, "steps": steps}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("workloads", nargs="+")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    report = {}
    for w in a.workloads:
        runs = {"python": [], "native": []}
        for i in range(a.runs):
            for side in (("python", "native") if i % 2 == 0 else ("native", "python")):
                r = one(w, side == "native")
                runs[side].append(r)
                print(json.dumps({"workload": w, "side": side, "run": i, **r}), flush=True)
        med = {s: statistics.median(r["total_s"] for r in rs) for s, rs in runs.items()}
        tools = sorted({t for rs in runs.values() for r in rs for t in r["steps"]})
        step = {t: {s: round(statistics.median(r["steps"].get(t, 0.0) for r in rs), 3) for s, rs in runs.items()}
                for t in tools}
        for t in step.values():
            t["speedup"] = round(t["python"] / t["native"], 2) if t["native"] else None
        report[w] = {"runs": a.runs, "total_s": {**{k: round(v, 2) for k, v in med.items()},
                                                 "speedup": round(med["python"] / med["native"], 3)},
                     "steps": step}
        print(json.dumps({w: report[w]["total_s"]}), flush=True)
    if a.json:
        a.json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
