"""Measure a large assembly through the studio: build, exports, checks, with their seconds and the export's instances.

    python scripts/measure_large.py tests/fixtures/assemblies/v12_like.py
    python scripts/measure_large.py tests/fixtures/assemblies/planetary_gearbox.py --edit

Runs in a temporary data folder (deleted at the end), never in the person's own. --edit also times one parameter
change (commit_change) after the first pipeline. --no-instances turns instancing off (FORM_NO_INSTANCES=1), for a
before/after on the same code. Prints one JSON object."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("design")
    ap.add_argument("--edit", action="store_true")
    ap.add_argument("--no-instances", action="store_true")
    ap.add_argument("--nodes", default="geometry,exports,checks")
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="form-measure-large-")
    os.environ["FORM_DATA"] = tmp
    os.environ["FORM_REFINE"] = "off"
    os.environ["FORM_NO_METRICS"] = "1"
    if a.no_instances:
        os.environ["FORM_NO_INSTANCES"] = "1"
    from form import config
    from form.studio import CHECKS_MIN_S, EXPORT_MIN_S, Studio
    st = Studio(config.load())
    out: dict = {"design": Path(a.design).name, "instances": not a.no_instances}
    try:
        t = time.perf_counter()
        p = st.create_design(Path(a.design).stem, Path(a.design).read_text(encoding="utf-8"), purpose="model")
        out["create_s"] = round(time.perf_counter() - t, 1)
        nodes = a.nodes.split(",")
        job = st.run_sync(p["id"], nodes)
        out["steps"] = {s["node"]: {"state": s["state"], "s": s.get("seconds"),
                                    **({"error": s["error"].get("message", "")[:300]} if s.get("error") else {})}
                        for s in job["steps"]}
        q = st.load(p["id"])
        out["size"] = st.size_of(q)
        ex = st.read(q, "exports", st.keys(q)["exports"]) or {}
        out["export_instances"] = ex.get("instances")
        out["export_files"] = {k: f["bytes"] for k, f in (ex.get("files") or {}).items()}
        out["limits"] = {"export": round(max(st.floor_for(EXPORT_MIN_S, q, st.rid(q)), st.deadline("export", q, st.rid(q))), 1),
                         "checks": round(max(st.floor_for(CHECKS_MIN_S, q, st.rid(q)), st.deadline("analyse", q, st.rid(q))), 1)}
        ch = st.read(q, "checks", st.keys(q)["checks"]) or {}
        out["checks"] = [f"{c['status']} {c['label']}: {str(c['value'])[:90]}" for c in ch.get("checks") or []]
        if a.edit:
            from form import recipes
            r = st.recipe(q)
            spec = r.params[0]
            v = st.rev(q)["values"][spec.key]
            nv = min(spec.max, v + (spec.step or 1))
            t = time.perf_counter()
            st.commit(q, {spec.key: nv}, note="measure: one edit", expect_head=q["head"])
            out["edit_s"] = round(time.perf_counter() - t, 1)
            del recipes
    finally:
        try:
            st.kernel.stop()
        except Exception:                      # noqa: BLE001
            pass
        shutil.rmtree(tmp, ignore_errors=True)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
