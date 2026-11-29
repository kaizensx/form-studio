"""The home page's agent session: a real run of scripts/proof_demo.py over MCP stdio, written as the page replays it.

    PYTHONPATH=. .venv/bin/python site/tools/export_session.py

proof_demo.py is a scripted stand-in for an agent: no model runs, the script calls the same MCP tools an agent calls,
in a temporary data folder. Every argument shown is what the script sent and every result is what the tool returned
(or the first line of its error). Writes site/assets/data/session.json. The model the page builds beside it is the
same design at its last revision (site/tools/export_showcase.py bolted-flange, into site/assets/data/).
"""
from __future__ import annotations

import asyncio
import contextlib
import io
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import proof_demo  # noqa: E402

OUT = ROOT / "site" / "assets" / "data" / "session.json"


def rows(proof):
    return [{k: r.get(k) for k in ("requirement", "measured", "tolerance", "evidence", "status", "feature")}
            for r in (proof or {}).get("rows", [])]


def main() -> int:
    out: dict = {"steps": []}
    buf = io.StringIO()
    t = time.time()
    with contextlib.redirect_stdout(buf):
        asyncio.run(proof_demo.run(out))
    wall = round(time.time() - t, 1)
    text = buf.getvalue()
    st = out["steps"]
    m = re.search(r"returns (\d+) characters", text)
    goal = out["brief_goal"]
    audits = re.findall(r"audit\s*:\s*(.+)", text)            # what the script printed from each design_brief result
    steps = [
        {"tool": "design_brief", "args": {"goal": goal}, "s": st[0]["s"],
         "result": [out["audit_trap"].get("ask") or "nothing to settle"], "tone": "warn"},
        {"tool": "create_design", "args": {"name": "Bolted flange"}, "s": st[1]["s"], "error": st[1]["error"],
         "result": [(st[1].get("text") or "").split("\n")[0].replace("Error executing tool create_design: ", "")], "tone": "warn"},
        {"tool": "design_brief", "args": {"goal": goal.replace("Ø68", "Ø70")}, "s": st[2]["s"],
         "result": ["audit: " + (audits[1] if len(audits) > 1 else "")], "tone": "ok"},
        {"tool": "plan_design", "args": {"features": "disc, bore, holes, edges", "risks": "holes too close to the edge"},
         "s": st[3]["s"], "error": st[3]["error"], "result": []},
        {"tool": "create_design", "args": {"name": "Bolted flange", "hole_d": 5.0}, "s": st[4]["s"],
         "result": [out["first"]["summary"]], "rows": rows(out["first"]), "build": ["disc", "bore", "holes", "edges"],
         "tone": "warn"},
        {"tool": "edit_design", "args": {"op": "set_param hole_d = 5.2"}, "s": st[5]["s"],
         "result": ["rebuilt: " + ", ".join(c["feature"] for c in out["repair_edit"]["changed"]) +
                    f" · reused: {out['repair_edit']['reused']}", out["repaired"]["summary"]],
         "rows": rows(out["repaired"]), "build": [c["feature"] for c in out["repair_edit"]["changed"]], "tone": "ok"},
        {"tool": "edit_design", "args": {"op": "set_param edge = 1.0"}, "s": st[6]["s"],
         "result": ["rebuilt: " + ", ".join(f"{c['feature']} ({c['s']} s)" for c in out["last_feature_edit"]["changed"]) +
                    f" · reused: {out['last_feature_edit']['reused']}"],
         "build": [c["feature"] for c in out["last_feature_edit"]["changed"]], "tone": "ok"},
        {"tool": "get_design_source", "args": {"feature": "edges"}, "s": st[7]["s"],
         "result": [f"{m.group(1)} characters: one feature, not the file" if m else "one feature's source"]},
    ]
    from export_more import neutral       # the site names modules, not the projects behind them
    OUT.write_text(neutral(json.dumps({"schema": 1, "script": "scripts/proof_demo.py", "transport": "MCP stdio",
                                       "date": time.strftime("%Y-%m-%d"), "wall_s": wall, "steps": steps},
                                      indent=1, ensure_ascii=False)) + "\n", encoding="utf-8")
    print(OUT, len(steps), "steps,", wall, "s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
