"""Trajectory replay: a recorded CAD Bench trial again, without a model (audit section 3c).

    form bench cadbench --tasks DIR --replay TRIAL_DIR [--out DIR]
    form bench cadbench --tasks DIR --replay-all DIR [--out DIR] [--task ID ...] [--limit N]

A trial's trajectory.jsonl holds every tool call the agent made, with its input and its recorded result. The replay
feeds them, in order, to a fresh Form Studio MCP server in the task's own container (form/bench/container.py):

* every Form Studio call (mcp__form__*), its paths moved from the recorded trial folder to /app and project ids
  mapped from the recorded answers to the fresh server's;
* the agent's own file writes, edits and shell commands that were carried out in the recording (calls the CLI refused
  are left out, as they changed nothing), so files the agent wrote itself are there too;
* nothing else: reads, searches and the model's text change no file.

The files it leaves in /app are scored by the task's verifier image like a trial's (as left, and again after answer.py
runs alone in a fresh container) and set beside the recorded reward. With the recording's code this must reproduce
the recorded reward; with new code it gives the new reward for the same calls, free. It cannot say what a model would
do differently with new tools or settings: that needs a run.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

SKIP = {"Read", "Glob", "Grep", "ToolSearch", "TodoWrite", "WebSearch", "WebFetch", "Task", "Agent", "BashOutput",
        "KillShell", "NotebookEdit", "LS"}
FREECAD_PATH = re.compile(r"(?<![\w.-])/[^\s'\"]*/(?:freecadcmd|FreeCADCmd)(?![\w-])")


def _content_text(content) -> str:
    if isinstance(content, str):
        return content
    return "".join(x.get("text", "") for x in content or [] if isinstance(x, dict) and x.get("type") == "text")


def read_trajectory(path: Path) -> dict:
    """The recorded calls in order: [{id, name, input, result, is_error}], the agent's folder (cwd) and the ids the
    CLI refused."""
    from .cadbench import denials
    calls: list[dict] = []
    by_id: dict[str, dict] = {}
    cwd = None
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        t = e.get("type")
        if t == "system" and e.get("subtype") == "init":
            cwd = e.get("cwd") or cwd
        elif t == "assistant":
            for c in (e.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    row = {"id": c.get("id"), "name": c.get("name", ""), "input": c.get("input") or {},
                           "result": None, "is_error": None}
                    calls.append(row)
                    by_id[row["id"]] = row
        elif t == "user":
            for c in (e.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_result" and c.get("tool_use_id") in by_id:
                    r = by_id[c["tool_use_id"]]
                    r["result"] = _content_text(c.get("content"))
                    r["is_error"] = bool(c.get("is_error"))
    refused = {d["id"] for d in denials(path)}
    return {"calls": calls, "cwd": cwd, "refused": refused}


def rewrites(cwd: str | None) -> list[tuple[str, str]]:
    """Recorded paths to the container's: the trial folder to /app, the trial's own folder beside it, the checkout."""
    if not cwd:
        return []
    cwd = cwd.rstrip("/")
    out = [(cwd, "/app")]
    trial = os.path.dirname(cwd)
    out.append((trial, "/home/agent/trial"))
    m = re.match(r"(.*)/[^/]+/trials/[^/]+/app$", cwd)
    if m:
        out.append((m.group(1), "/opt/form/src"))
    return out


def _move(obj, subs: list[tuple[str, str]]):
    if isinstance(obj, str):
        for a, b in subs:
            obj = obj.replace(a, b)
        return FREECAD_PATH.sub("/opt/conda/bin/freecadcmd", obj)
    if isinstance(obj, list):
        return [_move(x, subs) for x in obj]
    if isinstance(obj, dict):
        return {k: _move(v, subs) for k, v in obj.items()}
    return obj


def ops_of(traj: dict) -> list[dict]:
    """What the replay does, in order."""
    subs = rewrites(traj["cwd"])
    ops = []
    for c in traj["calls"]:
        name = c["name"]
        if name in SKIP or c["id"] in traj["refused"]:
            continue
        inp = _move(c["input"], subs)
        if name.startswith("mcp__"):
            ops.append({"op": "mcp", "tool": name.split("__")[-1], "args": inp, "recorded": (c["result"] or "")[:20000],
                        "recorded_error": c["is_error"], "id": c["id"]})
        elif name == "Write":
            ops.append({"op": "write", "path": inp.get("file_path"), "content": inp.get("content", ""), "id": c["id"]})
        elif name in ("Edit", "MultiEdit"):
            edits = inp.get("edits") or [{"old_string": inp.get("old_string", ""), "new_string": inp.get("new_string", ""),
                                          "replace_all": inp.get("replace_all", False)}]
            ops.append({"op": "edit", "path": inp.get("file_path"), "edits": edits, "id": c["id"]})
        elif name == "Bash":
            ops.append({"op": "bash", "command": inp.get("command", ""),
                        "timeout": min(600, float(inp.get("timeout") or 120000) / 1000), "id": c["id"],
                        "recorded_error": c["is_error"]})
    return ops


# ---- inside the container ---------------------------------------------------------------------------------------------

ID_KEYS = ("project", "brief", "plan", "job", "id", "group", "study", "concept", "variant", "revision_id")
_ID_TEXT = re.compile(r'"(%s)"\s*:\s*"([^"]{1,200})"' % "|".join(ID_KEYS))


def ids_of(text: str) -> dict[str, str]:
    """The ids a Form Studio answer hands out (project, brief, plan, job ...): from its first JSON object, or from the
    text when the recorded answer was cut short."""
    text = text or ""
    try:
        d = json.JSONDecoder().raw_decode(text.lstrip())[0]
    except ValueError:
        d = None
    out: dict[str, str] = {}
    if isinstance(d, dict):
        for k in ID_KEYS:
            v = d.get(k)
            if isinstance(v, str):
                out[k] = v
            elif isinstance(v, dict) and isinstance(v.get("id"), str):
                out[k] = v["id"]
        return out
    for k, v in _ID_TEXT.findall(text):
        out.setdefault(k, v)
    return out


def map_ids(recorded: str, fresh: str, ids: dict[str, str]) -> None:
    """Recorded id -> the fresh server's, for every id both answers carry under the same key."""
    a, b = ids_of(recorded), ids_of(fresh)
    for k in set(a) & set(b):
        if a[k] != b[k] and len(a[k]) >= 3:
            ids[a[k]] = b[k]


def drive(ops_file: Path, log_file: Path) -> int:
    """Run the ops against a fresh MCP server (the command in $FORM_BENCH_MCP). Writes one JSON line per op."""
    from .standin import MCP
    spec = json.loads(os.environ["FORM_BENCH_MCP"])
    ops = json.loads(Path(ops_file).read_text(encoding="utf-8"))
    ids: dict[str, str] = {}
    mcp = MCP(spec, "/app")
    with open(log_file, "w", encoding="utf-8") as log:
        for op in ops:
            t0 = time.time()
            row = {"op": op["op"], "id": op.get("id")}
            try:
                if op["op"] == "mcp":
                    raw = json.dumps(op["args"])
                    for old, new in ids.items():
                        raw = raw.replace(json.dumps(old)[1:-1], json.dumps(new)[1:-1])
                    text = mcp.call(op["tool"], json.loads(raw))
                    err = text.startswith("ERROR: ")
                    if not err:
                        map_ids(op.get("recorded") or "", text, ids)
                    row.update(tool=op["tool"], ok=not err, recorded_ok=not op.get("recorded_error"),
                               text=text[:300])
                elif op["op"] == "write":
                    p = Path(op["path"])
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text(op["content"], encoding="utf-8")
                    row.update(path=str(p), ok=True)
                elif op["op"] == "edit":
                    p = Path(op["path"])
                    s = p.read_text(encoding="utf-8")
                    for e in op["edits"]:
                        if e["old_string"] not in s:
                            raise ValueError("old_string not found")
                        s = s.replace(e["old_string"], e["new_string"], -1 if e.get("replace_all") else 1)
                    p.write_text(s, encoding="utf-8")
                    row.update(path=str(p), ok=True)
                elif op["op"] == "bash":
                    r = subprocess.run(["bash", "-c", op["command"]], cwd="/app", capture_output=True, text=True,
                                       encoding="utf-8", errors="replace", timeout=op["timeout"])
                    row.update(command=op["command"][:200], ok=r.returncode == 0, exit=r.returncode,
                               recorded_ok=not op.get("recorded_error"), text=(r.stdout + r.stderr)[-300:])
            except Exception as e:                                  # noqa: BLE001 - recorded, the replay goes on
                row.update(ok=False, text=f"{type(e).__name__}: {e}"[:300])
            row["seconds"] = round(time.time() - t0, 2)
            log.write(json.dumps(row) + "\n")
            log.flush()
    mcp.close()
    return 0


# ---- on the host ---------------------------------------------------------------------------------------------------

def _recorded(trial: Path) -> dict:
    out = {}
    for f in (trial / "result.json", trial / "verifier" / "reward_details.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if f.name == "result.json":
            out.update(reward=d.get("reward"), mode=d.get("mode"), id=d.get("id"), details=d.get("details") or {})
        else:
            out.setdefault("details", d)
            if out.get("reward") is None:
                out["reward"] = d.get("reward")
    return out


def replay(trial: Path, tasks_dir: Path, out: Path | None = None, clean: bool = True) -> dict:
    from . import cadbench, container as C
    trial = Path(trial).resolve()
    rec = _recorded(trial)
    tid = rec.get("id") or trial.name
    task = next((t for t in cadbench.find_tasks(tasks_dir) if t.name == tid), None)
    if task is None:
        raise cadbench.BenchError(f"No task {tid} under {tasks_dir}.")
    meta = cadbench.task_meta(task)
    traj = read_trajectory(trial / "trajectory.jsonl")
    ops = ops_of(traj)
    import tempfile
    out = Path(out or Path(tempfile.gettempdir()) / "form-cadbench-replay").resolve() / tid
    shutil.rmtree(out, ignore_errors=True)
    (out / "app").mkdir(parents=True)
    (out / "ops.json").write_text(json.dumps(ops, indent=1), encoding="utf-8")
    image = C.agent_image(task, C.default_claude())
    mcp = {"command": C.FORM_PY, "args": ["-m", "form.bench.mcp_wrap", f"{C.HOME}/bench/mcp-peak.json", "--",
                                          C.FORM_PY, "-m", "form.mcp_server", "--no-bench"], "env": dict(C.FORM_ENV)}
    t0 = time.time()
    with C.Box(image, cpus=meta["cpus"], memory_mb=meta["memory_mb"]) as box:
        iso = C.prepare(box, task)
        box.sh(f"mkdir -p {C.HOME}/trial", timeout=60)
        box.put(out / "ops.json", f"{C.HOME}/bench")
        r = box.sh(f"timeout 7200 {C.FORM_PY} -m form.bench.replay --drive {C.HOME}/bench/ops.json "
                   f"{C.HOME}/bench/replay-log.jsonl", timeout=7300,
                   env=dict(C.FORM_ENV, HOME=C.HOME, FORM_BENCH_MCP=json.dumps(mcp)))
        (out / "driver.log").write_text((r.stdout or "") + (r.stderr or ""), encoding="utf-8")
        box.get_file(f"{C.HOME}/bench/replay-log.jsonl", out / "replay-log.jsonl")
        box.get_file(f"{C.HOME}/bench/mcp-peak.json", out / "mcp-peak.json")
        peak = box.memory_peak()
        box.get(C.APP, out / "app")
    seconds = round(time.time() - t0, 1)
    log = [json.loads(x) for x in (out / "replay-log.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()] \
        if (out / "replay-log.jsonl").is_file() else []
    differ = [x for x in log if "recorded_ok" in x and x["ok"] != x["recorded_ok"]]
    row = {"id": tid, "mode": meta["mode"], "recorded_reward": rec.get("reward"), "ops": len(ops),
           "mcp_calls": sum(1 for o in ops if o["op"] == "mcp"), "own_calls": sum(1 for o in ops if o["op"] != "mcp"),
           "ops_outcome_differs": len(differ), "seconds": seconds, "isolation_clean": iso["clean"],
           "container_memory_peak_bytes": peak}
    row.update(cadbench._score_trial(task, out, meta, image if clean else None))
    left = row.get("reward_as_left")
    row["reward_matches"] = (left is not None and rec.get("reward") is not None and abs(left - rec["reward"]) < 1e-6)
    row["subscores_match"] = same_scores(rec.get("details") or {}, row.get("details_as_left") or {})
    row["reproduced"] = row["reward_matches"] and row["subscores_match"]
    row["recorded_details"] = cadbench._short(rec.get("details") or {})
    (out / "replay.json").write_text(json.dumps(row, indent=1), encoding="utf-8")
    return row


SCORE_KEYS = ("reward", "score", "combined", "geometry_similarity", "cad_spec_consistency")


def same_scores(a: dict, b: dict, tol: float = 1e-6) -> bool:
    """Every sub-score the verifier wrote in both (reward, geometry, spec, and per state for create-and-edit) equal."""
    def leaves(d, prefix=""):
        out = {}
        for k, v in (d or {}).items():
            if isinstance(v, dict):
                out.update(leaves(v, f"{prefix}{k}."))
            elif k in SCORE_KEYS and isinstance(v, (int, float)):
                out[prefix + k] = float(v)
        return out
    la, lb = leaves(a), leaves(b)
    return bool(la) and set(la) <= set(lb) and all(abs(la[k] - lb[k]) <= tol for k in la)


def find_trials(root: Path) -> list[Path]:
    seen: dict[str, Path] = {}
    for t in sorted(Path(root).rglob("trajectory.jsonl")):
        d = t.parent
        if (d / "result.json").is_file():
            seen.setdefault(d.name, d)
    return [seen[k] for k in sorted(seen)]


def replay_all(root: Path, tasks_dir: Path, out: Path | None = None, ids: list | None = None,
               limit: int | None = None) -> dict:
    import tempfile
    out = Path(out or Path(tempfile.gettempdir()) / "form-cadbench-replay").resolve()
    out.mkdir(parents=True, exist_ok=True)
    trials = find_trials(root)
    if ids:
        want = set(ids)
        trials = [t for t in trials if t.name in want or t.name.removeprefix("freecad-") in want]
    if limit:
        trials = trials[:limit]
    rows = []
    for i, t in enumerate(trials, 1):
        try:
            r = replay(t, tasks_dir, out)
        except Exception as e:                                       # noqa: BLE001 - one row says it
            r = {"id": t.name, "error": f"{type(e).__name__}: {e}"[:400]}
        rows.append({k: r.get(k) for k in ("id", "mode", "recorded_reward", "reward_as_left", "reward", "reproduced",
                                           "reward_matches", "subscores_match",
                                           "ops", "ops_outcome_differs", "seconds", "error", "error_as_left")})
        print(f"[{i}/{len(trials)}] {t.name}: recorded {r.get('recorded_reward')} replayed {r.get('reward_as_left')} "
              f"clean {r.get('reward')}", file=sys.stderr, flush=True)
        _table(out, rows)
    return {"trials": len(rows), "reproduced": sum(1 for r in rows if r.get("reproduced")), "table": str(out / "table.md"),
            "rows": rows}


def _table(out: Path, rows: list[dict]) -> None:
    (out / "table.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    f = lambda v: "" if v is None else (f"{v:.4f}" if isinstance(v, float) else str(v))    # noqa: E731
    lines = ["| trial | mode | recorded | replayed (as left) | clean rerun | reproduced | ops | ops differ | s |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| " + " | ".join(f(r.get(k)) for k in ("id", "mode", "recorded_reward", "reward_as_left", "reward",
                                                               "reproduced", "ops", "ops_outcome_differs", "seconds"))
                     + " |" + (f" {r['error']}" if r.get("error") else ""))
    n = sum(1 for r in rows if r.get("reproduced"))
    lines += ["", f"Reproduced exactly: {n} of {len(rows)}."]
    (out / "table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--drive":
        return drive(Path(argv[1]), Path(argv[2]))
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
