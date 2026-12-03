"""Parametric CAD Bench v3 (arXiv 2611.02659) through Form Studio: each task's prompt to an agent with Form Studio's
MCP server, the answer scored by the task's own verifier.

    form bench cadbench --tasks DIR --agent claude-code --model <model> [--task ID ...] [--limit N] [--out DIR]
    form bench cadbench --tasks DIR --agent standin            the whole path without a model (free)
    form bench cadbench --tasks DIR --agent oracle             solution/solve.sh through the same path (must give 1.0)
    form bench cadbench --tasks DIR --replay TRIAL_DIR         a recorded trial's Form Studio calls again, scored
    form bench cadbench --download DIR          fetch the pinned task set with Harbor (harbor download)

What is public and what this uses, unchanged:

* the 100 tasks (30 create, 30 create-and-edit, 40 image-to-CAD) of `gnucleus-ai/cad-bench@v3`, pinned to its
  content digest DIGEST, from Harbor Hub (`harbor download`), Apache-2.0 (github.com/gNucleus-AI/cad-bench-submission);
* each task's verifier: tests/test.sh and tests/run_scorer.py, run in the image its tests/Dockerfile builds
  (FreeCAD 1.1.0, gnucleus-freecad-validator 0.6.0, OCP 7.9.3.1 from conda-forge), with the held-back reference and
  spec copied to /opt/grader exactly where that image puts them, and no network;
* each task's agent environment: environment/Dockerfile (FreeCAD 1.1.0 from conda-forge), the agent in it with /app
  as its folder (form/bench/container.py); the task's instruction.md as published, unchanged;
* the scoring rule of the leaderboard: the mean reward over all tasks, a missing or failed trial counting zero,
  create-and-edit one trial scored by its own harmonic mean, mode means over 30, 30 and 40.

What Form Studio adds, and is written into every result: its MCP server in the same container, and a short neutral
preamble (PREAMBLE, frozen: the folder, that Form Studio's tools are there, that nobody answers questions, that the
task text is the whole contract). No chat system prompt, no route, no hints.

Integrity (each a check the harness runs, not a promise): the container holds nothing of tests/ or solution/ (a search
of the whole container for reference models, spec.json and the grader runs before the agent starts and must find
nothing); the agent's file tools are allowed inside /app and a denial there fails the trial (it is re-queued, never
scored zero); answer.py is run again alone in a fresh container after the agent ends and what it writes is the score
(the files the agent left are scored too and reported beside it); tasks a spending stop skipped are listed to run
again, and a merge with fewer tried tasks than the set refuses to publish.

The result is not a Harbor job and cannot be submitted as one, but the conditions are the leaderboard's: the task's
image, FreeCAD 1.1.0, a full shell, network to the model provider only, effort max, the task's own 9000 s.

Every trial runs with its own Form Studio data folder and configuration, so nothing touches the person's designs.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import platform
import posixpath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from pathlib import Path

DATASET = "gnucleus-ai/cad-bench"
TAG = "v3"
DIGEST = "sha256:8a786725d3648a76282fc5868df06da3d5e00d603f283573a53430803465d78a"
HARBOR = "0.23.0"
MODE_COUNTS = {"create": 30, "create_edit": 30, "image_to_cad": 40}
ANSWERS = {"create": ["answer.py", "answer.FCStd"], "image_to_cad": ["answer.py", "answer.FCStd"],
           "create_edit": ["answer.py", "answer_base.FCStd", "answer_edit.FCStd"]}
SOURCES = {"paper": "https://arxiv.org/abs/2611.02659", "tasks": "https://hub.harborframework.com/datasets/gnucleus-ai/cad-bench/v3",
           "submission": "https://github.com/gNucleus-AI/cad-bench-submission",
           "validator": "https://github.com/gNucleus-AI/freecad-validator", "site": "https://cadbench.ai/"}
AGENTS = {"claude-code": "claude", "claude": "claude", "standin": "standin", "oracle": "oracle"}
HOST_TOOLS = {"Read", "Write", "Edit", "Bash", "ToolSearch", "WebSearch", "WebFetch", "TodoWrite", "Glob", "Grep",
              "Task", "Agent", "NotebookEdit", "BashOutput", "KillShell"}
ROOT = Path(__file__).resolve().parents[2]
# The leaderboard's run conditions (paper sections 4-5): effort max, the task's own agent timeout (9000 s). The
# per-task budget is a stop that must not bind on a normal task (the reference row's mean is $5.74).
DEFAULT_EFFORT = "max"
DEFAULT_BUDGET_USD = 20.0

# H5: the only words Form Studio adds to a task. Frozen: its SHA-256 goes into every result with the text itself.
# Generic on purpose: no scoring thresholds, no feature-type advice, no route to the answer, nothing about any task.
PREAMBLE = (
    "You are working on a task in the folder {folder}. Besides your usual tools (a shell and file tools), the MCP "
    "tools of Form Studio, a CAD application with a parametric modelling kernel, are available to you (their names "
    "start with mcp__form__); use any tools you choose. Nobody will answer questions or approve anything while you "
    "work, so do not wait for a reply. The task text below is the whole contract.\n\n---\n\n")
PREAMBLE_SHA256 = hashlib.sha256(PREAMBLE.encode("utf-8")).hexdigest()


class BenchError(Exception):
    pass


# ---- secrets ----------------------------------------------------------------------------------------------------

# The model account's credentials the agent gets; never in a file the run leaves (its folder is uploaded as is).
SECRET_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN")
SECRET_PATTERN = re.compile(rb"sk-ant-[A-Za-z0-9_-]+")
REDACTED = b"[redacted]"


def scrub_secrets(root: Path, environ: dict | None = None) -> int:
    """Replace the credentials' values (SECRET_ENV, from the environment) and anything shaped like an Anthropic key
    with REDACTED in root (a file) or every file under it, text or binary. Returns how many files changed; never
    prints a value."""
    environ = os.environ if environ is None else environ
    values = sorted({environ[k].encode() for k in SECRET_ENV if len(environ.get(k) or "") >= 8}, key=len, reverse=True)
    changed = 0
    root = Path(root)
    for f in [root] if root.is_file() else sorted(root.rglob("*")):
        if not f.is_file() or f.is_symlink():
            continue
        try:
            data = f.read_bytes()
        except OSError:
            # unreadable here means unchecked: make it readable, else it goes (it is never uploaded unchecked)
            try:
                f.chmod(f.stat().st_mode | stat.S_IRUSR)
                data = f.read_bytes()
            except OSError:
                try:
                    f.unlink()
                except OSError as e:
                    raise BenchError(f"{f.name} can be neither read nor deleted") from e
                changed += 1
                continue
        new = data
        for v in values:
            new = new.replace(v, REDACTED)
        new = SECRET_PATTERN.sub(REDACTED, new)
        if new != data:
            _rewrite(f, new)
            changed += 1
    return changed


def _rewrite(f: Path, data: bytes) -> None:
    """Write data over f even when f is read-only: make it writable, else replace it through a new file beside it,
    else delete it. A file that still holds a credential is never left behind: if f cannot be rewritten or deleted,
    BenchError (the caller must not upload)."""
    try:
        f.write_bytes(data)
        return
    except OSError:
        pass
    try:
        f.chmod(f.stat().st_mode | stat.S_IWUSR | stat.S_IRUSR)
        f.write_bytes(data)
        return
    except OSError:
        pass
    try:
        fd, tmp = tempfile.mkstemp(prefix=".scrub-", dir=f.parent)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, f)
        return
    except OSError:
        try:
            os.unlink(tmp)
        except (OSError, UnboundLocalError):
            pass
    try:
        f.unlink()
    except OSError as e:
        raise BenchError(f"{f.name} holds a credential and can be neither rewritten nor deleted") from e


# ---- tasks ------------------------------------------------------------------------------------------------------

def find_tasks(where: Path) -> list[Path]:
    """Task folders (each with task.toml and instruction.md) under a `harbor download` export or a folder of tasks."""
    where = Path(where)
    for cand in (where / "cad-bench", where):
        found = sorted(p.parent for p in cand.glob("*/task.toml"))
        if found:
            return found
    return []


def mode_of(task: Path) -> str:
    meta = tomllib.loads((task / "task.toml").read_text(encoding="utf-8"))
    arts = [Path(a).name for a in meta.get("artifacts", [])]
    if "answer_base.FCStd" in arts:
        return "create_edit"
    env = task / "environment"
    if env.is_dir() and any(p.suffix.lower() in (".png", ".jpg", ".jpeg") for p in env.iterdir()):
        return "image_to_cad"
    return "create"


def task_meta(task: Path) -> dict:
    meta = tomllib.loads((task / "task.toml").read_text(encoding="utf-8"))
    return {"id": task.name, "name": meta.get("task", {}).get("name", task.name), "mode": mode_of(task),
            "agent_timeout_s": float(meta.get("agent", {}).get("timeout_sec", 9000)),
            "verifier_timeout_s": float(meta.get("verifier", {}).get("timeout_sec", 600)),
            "description": meta.get("task", {}).get("description", ""),
            "cpus": float(meta.get("environment", {}).get("cpus", 2) or 2),
            "memory_mb": int(meta.get("environment", {}).get("memory_mb", 4096) or 4096)}


def download(dest: Path) -> dict:
    exe = shutil.which("harbor")
    if not exe:
        raise BenchError(f"Harbor is not installed. Install it ({HARBOR}: `uv tool install harbor=={HARBOR}`), then run "
                         "this again; or download the tasks yourself with "
                         f"`harbor download {DATASET}@{DIGEST} -o DIR` and pass --tasks DIR.")
    dest.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([exe, "download", f"{DATASET}@{DIGEST}", "-o", str(dest)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise BenchError((r.stderr or r.stdout)[-800:])
    return {"tasks": len(find_tasks(dest)), "dir": str(dest), "dataset": f"{DATASET}@{DIGEST}"}


# ---- the prompt -------------------------------------------------------------------------------------------------

def prompt_for(task: Path, ws: Path | str = "/app", freecad: str | None = None) -> str:
    """The frozen preamble, then instruction.md as published. In the task's container the folder is /app, as the
    instruction says; on the host (--sandbox host, development only) "/app" becomes the trial's absolute folder."""
    text = (task / "instruction.md").read_text(encoding="utf-8")
    folder = Path(ws).as_posix()
    if folder != "/app":
        folder = Path(ws).resolve().as_posix()
        text = re.sub(r"/app(?=/|\b)", folder, text)
        host = (f"On this computer FreeCAD's command line is {freecad}; the shell runs only that.\n\n" if freecad else
                "FreeCAD's command line was not found on this computer.\n\n")
        return PREAMBLE.format(folder=folder).replace("---\n\n", host + "---\n\n", 1) + text
    return PREAMBLE.format(folder=folder) + text


def harness_note(sandbox: str = "container") -> str:
    if sandbox == "host":
        return ("DEVELOPMENT RUN ON THE HOST, not comparable: the agent on this computer with FreeCAD as installed here; "
                "Read, Write and Edit in the trial folder (absolute rules, edits accepted), Bash limited to FreeCAD's "
                "command line. Prompt: the frozen preamble, then instruction.md with '/app' replaced by the trial folder. "
                "Scoring: the task's own verifier image and scripts, unchanged, no network.")
    return ("Agent inside the task's own environment image (environment/Dockerfile: FreeCAD 1.1.0 from conda-forge) with "
            "Form Studio's MCP server beside it, /app as its folder, no tests/ or solution/ in the container (searched "
            "before every trial), no host folder mounted, network to the model provider only (an egress proxy that "
            "allows CONNECT to that host alone; none at all without a model). Tools: the CLI's own, a full shell, file "
            "edits accepted in /app, Form Studio's MCP tools. Prompt: the frozen preamble (PREAMBLE, its SHA-256 in "
            "the result), then instruction.md as published. Score: answer.py run again alone in a fresh container, its "
            "files scored by the task's own verifier image and scripts, unchanged, no network; the files the agent "
            "left are scored too and reported beside it. One attempt per task, no retries; a trial the harness broke "
            "(a denied write in /app, an isolation failure) is listed to run again, never scored zero.")


# ---- agents -----------------------------------------------------------------------------------------------------

def _standin_adapter():
    from ..agents.base import Adapter
    from ..agents.claude import ClaudeParser

    script = os.environ.get("FORM_UITEST_AGENT") or str(Path(__file__).with_name("standin.py"))
    bench_own = Path(script).name == "standin.py"

    class StandIn(Adapter):
        id, label, cli = "standin", "Stand-in agent (deterministic, no model)", "python"

        def executable(self, cfg):
            return sys.executable

        def command(self, run, exe):
            if bench_own:
                return [exe, script, "--mcp", json.dumps(run.mcp), "--cwd", str(run.cwd),
                        "--freecad", os.environ.get("FORM_BENCH_FREECAD", ""), run.message]
            # $FORM_UITEST_AGENT: the app's stand-in contract (tests/fixtures/fake_agent.py)
            return [exe, script, str((run.mcp.get("env") or {}).get("FORM_DATA", "")), "-", run.model or "default", run.message]

        def parser(self):
            return ClaudeParser()

    return StandIn()


def adapter_for(agent: str):
    aid = AGENTS.get(agent, agent)
    if aid == "standin":
        return _standin_adapter()
    if aid == "oracle":
        raise BenchError("The oracle runs only in the task's container (--sandbox container).")
    from ..agents import ADAPTERS
    a = ADAPTERS.get(aid)
    if a is None:
        raise BenchError(f"Unknown agent {agent!r}. Agents: claude-code, standin, oracle.")
    if aid != "claude":
        raise BenchError(f"{a.label} is not wired for the bench yet: the harness passes its file tools only to Claude "
                         "Code so far. Use --agent claude-code or --agent standin.")
    return a


def isolated_env(trial: Path, freecad: str | None) -> dict:
    """A data folder and configuration of the trial's own: the person's designs and settings are never read."""
    data = trial / "form-data"
    data.mkdir(parents=True, exist_ok=True)
    cfg = trial / "studio.toml"
    cfg.write_text(f'[data]\ndir = "{data.as_posix()}"\n\n[chat]\nweb = false\n'
                   + (f'\n[cad]\nfreecad = "{freecad}"\n' if freecad else ""), encoding="utf-8")
    return {"FORM_DATA": str(data), "FORM_CONFIG": str(cfg), "FORM_NO_UPDATE_CHECK": "1",
            "FORM_STATS_ENDPOINT": "off", "FORM_NO_STATS_THREAD": "1",
            "PYTHONPATH": os.pathsep.join(p for p in (str(ROOT), os.environ.get("PYTHONPATH", "")) if p),
            "FORM_ENGINES_DIR": os.environ.get("FORM_ENGINES_DIR", str(data / ".engines"))}


DENIED = re.compile(r"requested permissions|haven't granted|requires approval|permission to use .* has been denied|"
                    r"was blocked|denied by", re.I)
PATH_KEYS = ("file_path", "path", "notebook_path")


def denials(trajectory: Path) -> list[dict]:
    """Every tool call the agent's CLI refused (Claude Code: the result's permission_denials, and any tool result that
    says a permission was not granted), with the tool, its path or command."""
    uses: dict[str, dict] = {}
    ids: dict[str, str] = {}
    try:
        lines = Path(trajectory).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        t = e.get("type")
        if t == "assistant":
            for c in (e.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    uses[c.get("id")] = {"tool": c.get("name"), "input": c.get("input") or {}}
        elif t == "user":
            for c in (e.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_result" and c.get("is_error"):
                    cont = c.get("content")
                    txt = cont if isinstance(cont, str) else " ".join(
                        x.get("text", "") for x in cont or [] if isinstance(x, dict))
                    if DENIED.search(txt or ""):
                        ids[c.get("tool_use_id")] = (txt or "")[:300]
        elif t == "result":
            for d in e.get("permission_denials") or []:
                ids.setdefault(d.get("tool_use_id"), "permission_denials")
                uses.setdefault(d.get("tool_use_id"), {"tool": d.get("tool_name"), "input": d.get("tool_input") or {}})
    out = []
    for i, why in ids.items():
        u = uses.get(i, {})
        inp = u.get("input") or {}
        out.append({"id": i, "tool": u.get("tool"), "why": why,
                    "path": next((inp.get(k) for k in PATH_KEYS if inp.get(k)), None),
                    "command": (inp.get("command") or "")[:300] or None})
    return out


def _absolute(p: str) -> bool:
    return p.startswith("/") or bool(re.match(r"^[A-Za-z]:/", p))


def _agent_path(p: str) -> str:
    """A path as the agent names it, compared the same way on every host: forward slashes, `..` folded (posixpath,
    never the host's os.path, which on Windows turns a container's /app into \\app), a drive letter in lower case."""
    p = posixpath.normpath(str(p).replace("\\", "/"))
    return p[0].lower() + p[1:] if re.match(r"^[A-Za-z]:/", p) else p


def denials_inside(found: list[dict], folder: str, cwd: str | None = None, shell_free: bool = False) -> list[dict]:
    """The denials that break the harness's promise: a file tool refused for a path inside the trial folder (a relative
    path is read from the agent's folder), and, where the shell is meant to be unrestricted (shell_free), any refused
    shell command."""
    base = _agent_path(folder)
    here = _agent_path(cwd or folder)
    bad = []
    for d in found:
        if d.get("path"):
            p = str(d["path"]).replace("\\", "/")
            p = _agent_path(p if _absolute(p) else f"{here.rstrip('/')}/{p}")
            if p == base or p.startswith(base.rstrip("/") + "/"):
                bad.append(d)
        elif shell_free and d.get("tool") == "Bash":
            bad.append(d)
    return bad


class _Timings:
    """Per-tool wall time from when the call appears in the stream to when its result does (H8)."""

    def __init__(self):
        self.open: dict[str, tuple[str, float]] = {}
        self.rows: list[dict] = []

    def feed(self, events: list[dict], now: float) -> None:
        for e in events:
            if e.get("t") == "tool" and e.get("id"):
                self.open[e["id"]] = (str(e.get("name")), now)
            elif e.get("t") == "result" and e.get("id") in self.open:
                name, t0 = self.open.pop(e["id"])
                self.rows.append({"id": e["id"], "tool": name, "seconds": round(now - t0, 2), "ok": e.get("ok")})

    def summary(self) -> dict:
        by: dict[str, dict] = {}
        for r in self.rows:
            b = by.setdefault(r["tool"], {"calls": 0, "seconds": 0.0, "max_s": 0.0, "errors": 0})
            b["calls"] += 1
            b["seconds"] = round(b["seconds"] + r["seconds"], 2)
            b["max_s"] = max(b["max_s"], r["seconds"])
            b["errors"] += 0 if r["ok"] else 1
        return by


def _stream(proc, trial: Path, parser, timings: _Timings) -> list:
    events: list = []
    err: list[str] = []
    drain = threading.Thread(target=lambda: err.extend(proc.stderr), daemon=True)
    drain.start()
    with open(trial / "trajectory.jsonl", "w", encoding="utf-8") as raw:
        for line in proc.stdout:
            raw.write(line)
            raw.flush()
            ev = parser.feed(line)
            timings.feed(ev, time.time())
            events += ev
    proc.wait()
    events += parser.finish()
    drain.join(timeout=5)
    (trial / "agent.log").write_text("".join(err), encoding="utf-8")
    for pipe in (proc.stdout, proc.stderr):
        try:
            pipe.close()
        except (OSError, ValueError):
            pass
    return events


def _agent_row(events: list, rc, seconds: float, timed_out: bool, timings: _Timings, trial: Path) -> dict:
    end = next((e for e in reversed(events) if e.get("t") == "end"), {})
    start = next((e for e in events if e.get("t") == "start"), {})
    tools = [e.get("name") for e in events if e.get("t") == "tool"]
    (trial / "tool_timings.json").write_text(json.dumps(timings.rows, indent=1), encoding="utf-8")
    return {"exit": rc, "timed_out": timed_out, "seconds": round(seconds, 1), "cost_usd": end.get("cost_usd"),
            "turns": end.get("turns"), "model_reported": start.get("model"), "tool_calls": len(tools),
            "form_tool_calls": sum(1 for t in tools if str(t).split("__")[-1] not in HOST_TOOLS),
            "form_tools": sorted({str(t).split("__")[-1] for t in tools} - HOST_TOOLS),
            "tool_time": timings.summary(),
            "error": end.get("error") or (next((e.get("text") for e in events if e.get("t") == "error"), None))}


def run_agent(meta: dict, task: Path, trial: Path, agent: str, model: str, effort: str, budget: float,
              freecad: str | None, timeout: float | None = None) -> dict:
    """Development path: the agent on this computer (--sandbox host). Not comparable with the leaderboard; the
    container path (run_agent_container) is the one that scores."""
    from ..agents.base import Run, check_command_line, feed_stdin
    trial = Path(trial).resolve()                     # H1: every rule and the prompt name absolute paths
    ws = trial / "app"
    ws.mkdir(parents=True, exist_ok=True)
    env_dir = task / "environment"
    if env_dir.is_dir():
        for f in env_dir.iterdir():
            if f.is_file() and f.name != "Dockerfile":
                shutil.copy2(f, ws / f.name)
    adapter = adapter_for(agent)
    exe = adapter.executable({"chat": {}})
    if not exe:
        raise BenchError(f"{adapter.label} is not installed ({adapter.cli} not on PATH).")
    env = isolated_env(trial, freecad)
    mcp = {"command": sys.executable, "args": ["-m", "form.mcp_server", "--no-bench"], "env": env}
    message = prompt_for(task, ws, freecad)
    extra = rules_for(ws, freecad)
    os.environ.setdefault("FORM_BENCH_FREECAD", freecad or "")
    scratch = Path(tempfile.mkdtemp(prefix="form-bench-"))
    run = Run(message=message, system="", model=model, effort=effort, cwd=ws, scratch=scratch, mcp=mcp, web=False,
              budget_usd=budget, extra_tools=extra, tool_timeout_s=600, permission_mode="acceptEdits")
    (trial / "prompt.md").write_text(message, encoding="utf-8")
    parser = adapter.parser()
    timings = _Timings()
    t0 = time.time()
    try:
        cmd = adapter.command(run, exe)
        check_command_line(cmd, adapter.label)
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                stdin=subprocess.PIPE if run.stdin is not None else subprocess.DEVNULL, text=True,
                                encoding="utf-8", errors="replace", cwd=str(ws), bufsize=1,
                                env=dict(os.environ, **env, **adapter.run_env(run)))
        feed_stdin(proc, run.stdin)
        killer = threading.Timer(timeout or meta["agent_timeout_s"], proc.kill)
        killer.start()
        events = _stream(proc, trial, parser, timings)
        timed_out = not killer.is_alive() and proc.returncode != 0
        killer.cancel()
        rc = proc.returncode
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    row = _agent_row(events, rc, time.time() - t0, timed_out, timings, trial)
    found = denials(trial / "trajectory.jsonl")
    row["denials"] = len(found)
    row["denials_inside"] = denials_inside(found, ws.as_posix(), cwd=ws.as_posix())
    return row


def rules_for(ws: Path, freecad: str | None) -> list[str]:
    """Permission rules for the host path: the trial folder by its absolute path ("//abs/**" is how Claude Code writes
    an absolute path in a rule; a relative --out once gave "/out/trials/<id>/app/**", which matched nothing). On
    Windows the drive is the first folder, as Claude Code normalises it: C:\\x is //c/x."""
    p = Path(ws).resolve().as_posix().rstrip("/")
    if re.match(r"^[A-Za-z]:/", p):                 # Windows: Claude Code writes C:/Users as /c/Users
        p = "/" + p[0].lower() + p[2:]
    root = "/" + p
    return [f"Read({root}/**)", f"Write({root}/**)", f"Edit({root}/**)"] + ([f"Bash({freecad}:*)"] if freecad else [])


def _cli_help(box) -> str:
    r = box.sh("claude --help 2>&1; echo; claude --version 2>&1", timeout=60)
    return r.stdout or ""


def run_agent_container(meta: dict, task: Path, trial: Path, agent: str, model: str, effort: str, budget: float,
                        timeout: float | None, image: str, net: dict | None) -> dict:
    """One trial in the task's own environment (form/bench/container.py): files in, the agent, files out."""
    from ..agents.base import Run
    from . import container as C
    trial = Path(trial).resolve()
    ws = trial / "app"
    ws.mkdir(parents=True, exist_ok=True)
    aid = AGENTS.get(agent, agent)
    message = prompt_for(task, C.APP)
    (trial / "prompt.md").write_text(message, encoding="utf-8")
    limit = int(timeout or meta["agent_timeout_s"])
    env = dict(C.FORM_ENV, HOME=C.HOME)
    with C.Box(image, network=(net or {}).get("network", "none"), cpus=meta.get("cpus"),
               memory_mb=int(os.environ.get("FORM_BENCH_MEMORY_MB") or meta.get("memory_mb") or 4096)) as box:
        iso = C.prepare(box, task)
        (trial / "isolation.json").write_text(json.dumps(iso, indent=1), encoding="utf-8")
        if not iso["clean"]:
            raise BenchError("isolation: the container holds benchmark files: " + ", ".join(iso["found"][:5]))
        peak_file = f"{C.HOME}/bench/mcp-peak.json"
        mcp = {"command": C.FORM_PY, "args": ["-m", "form.bench.mcp_wrap", peak_file, "--", C.FORM_PY, "-m",
                                              "form.mcp_server", "--no-bench"], "env": dict(C.FORM_ENV)}
        user = C.AGENT_USER
        cli = {}
        stdin = None                                    # what the agent reads on stdin (its prompt), if anything
        if aid == "oracle":
            # the oracle reads solution/, copied in only now (after the isolation search) and only for the oracle
            box.put(task / "solution", "/solution", owner="root")
            cmd, parser, user = ["bash", "-c", "bash /solution/solve.sh && chown -R agent:agent /app"], None, "root"
        elif aid == "standin":
            cmd = [C.FORM_PY, "-m", "form.bench.standin", "--mcp", json.dumps(mcp), "--cwd", C.APP,
                   "--freecad", C.FREECADCMD, message]
            parser = _standin_adapter().parser()
        else:
            adapter = adapter_for(agent)
            text = _cli_help(box)
            cli = {"claude_code": (text.strip().splitlines() or [""])[-1]}
            scratch = Path(tempfile.mkdtemp(prefix="form-bench-"))
            try:
                run = Run(message=message, system="", model=model, effort=effort, cwd=Path(C.APP), scratch=scratch,
                          mcp=mcp, web=False, budget_usd=budget, tool_timeout_s=600, sandboxed=True,
                          permission_mode="acceptEdits", cli_help=text)
                cmd = adapter.command(run, "claude")
                box.put(scratch / "mcp.json", f"{C.HOME}/bench")
                cmd[cmd.index("--mcp-config") + 1] = f"{C.HOME}/bench/mcp.json"
                if "--append-system-prompt-file" in cmd:       # FORM's instructions, when there are any: a file
                    box.put(scratch / "system.md", f"{C.HOME}/bench")
                    cmd[cmd.index("--append-system-prompt-file") + 1] = f"{C.HOME}/bench/system.md"
                stdin = run.stdin
                env.update(adapter.run_env(run))
            finally:
                shutil.rmtree(scratch, ignore_errors=True)
            parser = adapter.parser()
            for k in (*SECRET_ENV, "ANTHROPIC_BASE_URL"):
                if os.environ.get(k):
                    env[k] = os.environ[k]
            env.update({"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1",
                        "DISABLE_TELEMETRY": "1", "DISABLE_ERROR_REPORTING": "1", **(net or {}).get("env", {})})
        (trial / "command.json").write_text(json.dumps(
            {"argv": [a if a != message else "<prompt.md>" for a in cmd], "user": user,
             "env": sorted(k for k in env if "KEY" not in k and "TOKEN" not in k)}, indent=1), encoding="utf-8")
        timings = _Timings()
        t0 = time.time()
        proc = box.popen(["timeout", "--kill-after=30", str(limit), *cmd], env=env, user=user, stdin=stdin)
        if parser is None:
            out, err = proc.communicate()
            (trial / "trajectory.jsonl").write_text("", encoding="utf-8")
            (trial / "agent.log").write_text((out or "") + (err or ""), encoding="utf-8")
            events, rc = [], proc.returncode
        else:
            events = _stream(proc, trial, parser, timings)
            rc = proc.returncode
        row = _agent_row(events, rc, time.time() - t0, rc in (124, 137), timings, trial)
        row.update(cli)
        row["container_memory_peak_bytes"] = box.memory_peak()
        if box.get_file(peak_file, trial / "mcp-peak.json"):
            try:
                row["mcp_peak"] = json.loads((trial / "mcp-peak.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        shutil.rmtree(ws, ignore_errors=True)
        box.get(C.APP, ws)
        box.get(f"{C.HOME}/form-data", trial / "form-data")
    found = denials(trial / "trajectory.jsonl")
    row["denials"] = len(found)
    row["denials_inside"] = denials_inside(found, C.APP, cwd=C.APP, shell_free=True)
    return row


# ---- scoring ----------------------------------------------------------------------------------------------------

def docker() -> str | None:
    exe = shutil.which("docker")
    if not exe:
        return None
    r = subprocess.run([exe, "info", "--format", "{{.ServerVersion}}"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return exe if r.returncode == 0 else None


def verifier_image(task: Path) -> str:
    """The image the task's tests/Dockerfile builds, cached by the Dockerfile's hash. Built from a copy of tests/ with
    an empty grader/, so one image serves every task of that Dockerfile; each trial copies its own grader in."""
    exe = docker()
    if not exe:
        raise BenchError("Docker is not running. The verifier runs in the task's own image (tests/Dockerfile).")
    forced = os.environ.get("FORM_BENCH_VERIFIER_IMAGE")
    if forced:
        # a development override (a machine without room for a second verifier image); the result names the image
        return forced
    dockerfile = task / "tests" / "Dockerfile"
    tag = "form-cadbench-verifier:" + hashlib.sha256(dockerfile.read_bytes()).hexdigest()[:12]
    if subprocess.run([exe, "image", "inspect", tag], capture_output=True).returncode == 0:
        return tag
    with tempfile.TemporaryDirectory(prefix="form-bench-ctx-") as ctx:
        shutil.copytree(task / "tests", Path(ctx) / "tests", ignore=shutil.ignore_patterns("grader"))
        (Path(ctx) / "tests" / "grader").mkdir()
        r = subprocess.run([exe, "build", "-q", "-t", tag, "-f", str(Path(ctx) / "tests" / "Dockerfile"), str(Path(ctx) / "tests")],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise BenchError("Building the verifier image failed: " + (r.stderr or r.stdout)[-800:])
    return tag


def score(task: Path, trial: Path, meta: dict, app: Path | None = None, ver: Path | None = None) -> dict:
    """Run tests/test.sh in the verifier image: /tests and /opt/grader from the task, /app from the trial (or `app`),
    no network. Returns the reward and the verifier's details exactly as it wrote them (kept in `ver`)."""
    exe = docker()
    if not exe:
        raise BenchError("Docker is not running.")
    tag = verifier_image(task)
    app = Path(app or trial / "app")
    ver = Path(ver or trial / "verifier")
    shutil.rmtree(ver, ignore_errors=True)
    ver.mkdir(parents=True)
    cid = subprocess.run([exe, "create", "--network", "none", "--cpus", "2", "--memory", "4g", tag, "bash", "/tests/test.sh"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout.strip()
    try:
        for src, dst in ((task / "tests", "/tests/"), (task / "tests" / "grader", "/opt/grader/"), (app, "/app/")):
            subprocess.run([exe, "cp", f"{src}/.", f"{cid}:{dst}"], capture_output=True, check=True)
        try:
            r = subprocess.run([exe, "start", "-a", cid], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=meta["verifier_timeout_s"] + 60)
            (ver / "test-stdout.txt").write_text(r.stdout + r.stderr, encoding="utf-8")
        except subprocess.TimeoutExpired:
            subprocess.run([exe, "kill", cid], capture_output=True)
            return {"reward": None, "error": "verifier timed out"}
        subprocess.run([exe, "cp", f"{cid}:/logs/verifier/.", str(ver)], capture_output=True)
    finally:
        subprocess.run([exe, "rm", "-f", cid], capture_output=True)
    try:
        reward = json.loads((ver / "reward.json").read_text(encoding="utf-8")).get("reward")
    except (OSError, ValueError):
        return {"reward": None, "error": "the verifier wrote no reward.json"}
    try:
        details = json.loads((ver / "reward_details.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        details = {}
    return {"reward": float(reward), "details": details, "image": tag}


# ---- before a run: what is ready, what blocks a score, what it may cost --------------------------------------------

def readiness(tasks_dir: Path | None, agent: str = "claude-code", model: str = "", budget: float = DEFAULT_BUDGET_USD,
              limit: int | None = None, docker_exe=None, which=shutil.which, sandbox: str = "container") -> dict:
    """Every condition a scored run needs, checked without running an agent, a model or the verifier. `blocks` lists
    what stops a real score; `spend_cap_usd` is the most the agent's own CLI may spend (its cap per task times the
    tasks), which a real-model run must be told to accept (`--yes`)."""
    from .. import cad_bridges
    rows = []

    def row(id, ok, text, fix=""):
        rows.append({"id": id, "ok": bool(ok), "text": text, **({"fix": fix} if fix and not ok else {})})
    tasks = find_tasks(tasks_dir) if tasks_dir else []
    total = len(tasks) or sum(MODE_COUNTS.values())       # without the tasks here: the published set
    n = total if not limit else min(limit, total)
    counts = {m: 0 for m in MODE_COUNTS}
    for t in tasks:
        counts[mode_of(t)] = counts.get(mode_of(t), 0) + 1
    row("tasks", bool(tasks), f"{len(tasks)} tasks under {tasks_dir}" + (f" ({counts['create']} create, {counts['create_edit']} "
        f"create and edit, {counts['image_to_cad']} image to CAD)" if tasks else "") if tasks_dir else "no task folder given",
        f"`form bench cadbench --download DIR` (needs Harbor {HARBOR}), then --tasks DIR")
    row("harbor", which("harbor") is not None or bool(tasks), "Harbor installed" if which("harbor") else
        ("Harbor not installed (not needed: the tasks are already here)" if tasks else "Harbor not installed"),
        f"`uv tool install harbor=={HARBOR}`")
    dk = docker_exe if docker_exe is not None else docker()
    row("docker", bool(dk), "Docker is running (the verifier runs in each task's own image)" if dk else
        "Docker is not running: the task's verifier cannot score", "start Docker Desktop (or the docker daemon)")
    if sandbox == "container":
        row("freecad", bool(dk), "FreeCAD 1.1.0 and the agent's CLI come from the task's environment image" if dk else
            "FreeCAD 1.1.0 comes from the task's environment image, which needs Docker", "start Docker")
    else:
        fc = os.environ.get("FORM_FREECADCMD") or cad_bridges.find_freecad({})
        row("freecad", bool(fc), f"FreeCAD's command line: {fc}" if fc else "FreeCAD's command line was not found",
            "install FreeCAD 1.1 (the agent writes the answer files with it)")
    aid = AGENTS.get(agent, agent)
    real = aid not in ("standin", "oracle")
    if real and sandbox == "container":
        row("agent", aid == "claude", "Claude Code, installed in the agent image" if aid == "claude" else
            f"{agent} is not wired for the container yet", "use --agent claude-code")
        row("model", bool(model), f"model: {model}" if model else "no model named (--model)",
            "name the model the CLI takes, so the result says which one ran")
    elif real:
        exe = which("claude") if aid == "claude" else None
        row("agent", bool(exe), f"agent CLI: {exe}" if exe else f"the agent CLI for {agent} was not found",
            "install Claude Code and sign in")
        row("model", bool(model), f"model: {model}" if model else "no model named (--model)",
            "name the model the CLI takes, so the result says which one ran")
    else:
        row("agent", True, "oracle: solution/solve.sh, the scorer parity check" if aid == "oracle" else
            "stand-in agent (deterministic, no model): proves the plumbing, never a score")
    blocks = [r for r in rows if not r["ok"] and r["id"] != "harbor"]
    out = {"ready": not blocks, "rows": rows, "blocks": [r["text"] for r in blocks], "agent": agent, "model": model or None,
           "tasks": n, "standin": not real,
           "spend_cap_usd": round(budget * n, 2) if real else 0.0,
           "spend_note": (f"The agent's CLI is capped at ${budget:g} per task (--budget-usd) on its own account: at most "
                          f"${budget * n:g} for {n} tasks. A run with a model starts only with --yes." if real else
                          "The stand-in spends nothing."), "sandbox": sandbox}
    return out


# ---- a run ------------------------------------------------------------------------------------------------------

def aggregate(trials: list[dict], dataset_counts: dict | None = None) -> dict:
    """The leaderboard's rule: every task counts, a trial without a reward counts zero, mode means over the mode's task
    count. With a subset of tasks the denominators are the subset's (and the result says it is a subset)."""
    counts = dataset_counts or {}
    by: dict = {m: [] for m in MODE_COUNTS}
    for t in trials:
        by.setdefault(t["mode"], []).append(float(t.get("reward") or 0.0))
    n = len(trials)
    out = {"tasks": n, "complete": n == sum(MODE_COUNTS.values()) and all(len(by[m]) == MODE_COUNTS[m] for m in MODE_COUNTS),
           "mean_reward": round(sum(sum(v) for v in by.values()) / n, 6) if n else None,
           "scored": sum(1 for t in trials if t.get("reward") is not None),
           "errors": sum(1 for t in trials if t.get("reward") is None),
           "perfect": sum(1 for t in trials if (t.get("reward") or 0) >= 1.0 - 1e-9), "modes": {}}
    for m, v in by.items():
        if v:
            d = counts.get(m) or len(v)
            out["modes"][m] = {"tasks": len(v), "mean_reward": round(sum(v) / d, 6)}
    return out


def _git(*args) -> str:
    try:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def provenance() -> dict:
    from .. import __version__
    return {"form_version": __version__, "commit": _git("rev-parse", "HEAD"), "dirty": bool(_git("status", "--porcelain", "--", "form", "scripts")),
            "machine": f"{platform.machine()}, {platform.system()} {platform.release()}, {os.cpu_count()} cores",
            "python": platform.python_version(), "date": _dt.date.today().isoformat()}


def stratified(tasks: list[Path]) -> list[Path]:
    """The tasks with the modes interleaved (create, create-and-edit, image-to-CAD, create, ...), so a run that stops
    early has tried every mode in proportion instead of only the first one."""
    by: dict[str, list[Path]] = {}
    for t in tasks:
        by.setdefault(mode_of(t), []).append(t)
    out: list[Path] = []
    total = len(tasks)
    taken = {m: 0 for m in by}
    while len(out) < total:
        # the mode furthest behind its share goes next
        m = min(by, key=lambda k: (taken[k] / len(by[k]) if taken[k] < len(by[k]) else 2.0, k))
        out.append(by[m][taken[m]])
        taken[m] += 1
    return out


def shard_of(tasks: list[Path], shard: str | None) -> list[Path]:
    """`i/n`: every n-th task starting at the i-th (1-based)."""
    if not shard:
        return tasks
    i, n = (int(x) for x in shard.split("/"))
    if not 1 <= i <= n:
        raise BenchError(f"--shard {shard}: i must be between 1 and n")
    return tasks[i - 1::n]


CREDIT_OUT = re.compile(r"credit balance is too low|insufficient[_ ]credit|billing", re.I)


def _invalid(row: dict) -> str | None:
    """Why a trial says nothing about the agent (the harness broke it), or None. Such a trial is listed to run again
    and never counted as the agent's zero."""
    ag = row.get("agent") or {}
    if ag.get("denials_inside"):
        d = ag["denials_inside"][0]
        return (f"harness: {len(ag['denials_inside'])} tool call(s) refused inside the trial folder "
                f"(first: {d.get('tool')} {d.get('path') or d.get('command') or ''})")
    if str(ag.get("error") or "").startswith(("isolation:", "harness:", "container:")):
        return str(ag["error"])
    return None


def run(tasks_dir: Path, agent: str, model: str = "", effort: str = DEFAULT_EFFORT, ids: list[str] | None = None,
        limit: int | None = None, out: Path | None = None, budget: float = DEFAULT_BUDGET_USD,
        timeout: float | None = None, progress=None, total_usd: float | None = None, order: str = "file",
        shard: str | None = None, sandbox: str = "container", clean: bool = True) -> dict:
    """One attempt per task. sandbox "container" (the scored path): each trial in the task's own environment image;
    "host": the agent on this computer (development only, never comparable).

    total_usd: a whole-run stop, not a quota: before a task, if what was spent plus that task's own cap would pass it,
    the run stops; the tasks left are listed as not run (`requeue.json`) and a merge refuses the result until they ran
    (H3). A model account that runs out of credit stops the run the same way. clean: score what answer.py writes when
    run again alone in a fresh container (H9); the files the agent left are scored as well and reported beside it."""
    from .. import cad_bridges
    from . import container as C
    tasks = find_tasks(tasks_dir)
    if not tasks:
        raise BenchError(f"No tasks under {tasks_dir}. Fetch them with `form bench cadbench --download DIR`.")
    if order == "stratified":
        tasks = stratified(tasks)
    if ids:
        want = set(ids)
        tasks = [t for t in tasks if t.name in want or t.name.removeprefix("freecad-") in want]
    tasks = shard_of(tasks, shard)
    if limit:
        tasks = tasks[:limit]
    aid = AGENTS.get(agent, agent)
    if aid == "oracle" and sandbox != "container":
        raise BenchError("The oracle runs only in the task's container (--sandbox container).")
    freecad = os.environ.get("FORM_FREECADCMD") or cad_bridges.find_freecad({}) if sandbox == "host" else C.FREECADCMD
    fc_version = (cad_bridges.version(freecad) if freecad and sandbox == "host" else
                  "FreeCAD 1.1.0 (conda-forge, the task's environment image)" if sandbox == "container" else None)
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = Path(out or Path(tempfile.gettempdir()) / "form-cadbench" / f"{stamp}-{agent}").resolve()   # H1: absolute
    out.mkdir(parents=True, exist_ok=True)
    counts = {m: 0 for m in MODE_COUNTS}
    for t in find_tasks(tasks_dir):
        counts[mode_of(t)] = counts.get(mode_of(t), 0) + 1
    claude_version = C.default_claude()
    images: dict[str, str] = {}
    net = None
    trials = []
    spent = 0.0
    stopped = None
    finished = False
    try:
        for i, task in enumerate(tasks, 1):
            meta = task_meta(task)
            if stopped is None and total_usd is not None and spent + budget > total_usd + 1e-9:
                stopped = f"whole-run stop: ${spent:.2f} spent of ${total_usd:g}; the next task may cost up to ${budget:g}"
            if stopped:
                trials.append({"task": meta["name"], "id": task.name, "mode": meta["mode"], "reward": None,
                               "not_run": stopped, "requeue": True})
                continue
            trial = out / "trials" / task.name
            if trial.exists():
                shutil.rmtree(trial)
            trial.mkdir(parents=True)
            row = {"task": meta["name"], "id": task.name, "mode": meta["mode"], "reward": None}
            image = None
            try:
                if sandbox == "container":
                    image = images.get(task.name) or C.agent_image(task, claude_version)
                    images[task.name] = image
                    row["image"] = image
                    if aid == "claude" and net is None:
                        net = C.egress(image, C.model_hosts())
                    row["agent"] = run_agent_container(meta, task, trial, agent, model, effort, budget, timeout, image, net)
                else:
                    row["agent"] = run_agent(meta, task, trial, agent, model, effort, budget, freecad, timeout)
            except (BenchError, C.ContainerError) as e:
                msg = str(e)
                row["agent"] = {"error": msg if msg.startswith(("isolation:", "harness:")) else f"container: {msg}"
                                if isinstance(e, C.ContainerError) else msg}
            row["answers"] = [n for n in ANSWERS[meta["mode"]] if (trial / "app" / n).is_file()]
            row.update(_score_trial(task, trial, meta, image if clean and aid != "oracle" else None))
            why = _invalid(row)
            if why:
                row.update(invalid=why, requeue=True, reward_invalidated=row.get("reward"), reward=None)
            (trial / "result.json").write_text(json.dumps(row, indent=1), encoding="utf-8")
            trials.append(row)
            ag = row.get("agent") or {}
            spent += float(ag.get("cost_usd") or 0.0)
            if CREDIT_OUT.search(str(ag.get("error") or "")):
                stopped = "the model account ran out of credit"
            if progress:
                progress(i, len(tasks), row)
        finished = True
    finally:
        # the proxy and its network go with the run, and no credential stays in its folder, even when it raises;
        # a run that raises still leaves its results.json, the tasks it did not finish listed to run again
        try:
            C.egress_down(net)
        finally:
            if not finished:
                done = {t["id"] for t in trials}
                why = "the run stopped with an error before this task finished; listed to run again"
                for task in tasks:
                    if task.name not in done:
                        trials.append({"task": task_meta(task)["name"], "id": task.name, "mode": mode_of(task),
                                       "reward": None, "not_run": why, "requeue": True})
                stopped = stopped or "the run stopped with an error; the tasks it did not finish are listed to run again"
                try:
                    _write_results(out, tasks_dir, tasks, trials, counts, spent, stopped, agent, model, effort, aid,
                                   sandbox, fc_version, freecad, images, net, clean, order, shard, timeout, budget,
                                   total_usd)
                except Exception:   # noqa: BLE001 -- the run's own error is the one to raise
                    pass
            scrub_secrets(out)
    return _write_results(out, tasks_dir, tasks, trials, counts, spent, stopped, agent, model, effort, aid, sandbox,
                          fc_version, freecad, images, net, clean, order, shard, timeout, budget, total_usd)


def _write_results(out, tasks_dir, tasks, trials, counts, spent, stopped, agent, model, effort, aid, sandbox,
                   fc_version, freecad, images, net, clean, order, shard, timeout, budget, total_usd) -> dict:
    full = len(find_tasks(tasks_dir)) == len(tasks)
    requeue = [t["id"] for t in trials if t.get("requeue")]
    res = {"benchmark": "Parametric CAD Bench v3", "dataset": f"{DATASET}@{TAG}", "digest": DIGEST, "sources": SOURCES,
           "agent": agent, "model": model or "default", "effort": effort or "default",
           "standin": aid == "standin", "oracle": aid == "oracle", "sandbox": sandbox,
           "freecad": fc_version or freecad or "not found", "harness": harness_note(sandbox),
           "preamble": PREAMBLE, "preamble_sha256": PREAMBLE_SHA256, "images": sorted(set(images.values())),
           "network": ("model provider only: " + ", ".join(net["allow"])) if net else "none",
           "clean_rerun": bool(clean and aid != "oracle"), **provenance(),
           "summary": aggregate(trials, counts if full else None), "trials": trials, "out": str(out),
           "spent_usd": round(spent, 4), "stopped": stopped, "requeue": requeue, "order": order, "shard": shard,
           "timeout_s": timeout, "budget_usd_per_task": budget, "total_usd": total_usd,
           "leaderboard_comparable": False}
    (out / "results.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    (out / "requeue.json").write_text(json.dumps(requeue, indent=1), encoding="utf-8")
    scrub_secrets(out / "results.json")
    return res


def _score_trial(task: Path, trial: Path, meta: dict, image: str | None) -> dict:
    """The files the agent left, scored (verifier-asleft/); with an image, answer.py run again alone in a fresh
    container (clean/) and that scored (verifier/): the clean score is the reward (H9)."""
    from . import container as C
    row: dict = {}
    left_ver = trial / ("verifier-asleft" if image else "verifier")
    try:
        s = score(task, trial, meta, ver=left_ver)
        row["verifier_image"] = s.get("image")
        row["reward_as_left"] = s.get("reward")
        row["details_as_left"] = _short(s.get("details") or {})
        if s.get("error"):
            row["error_as_left"] = s["error"]
    except (BenchError, subprocess.CalledProcessError) as e:
        row["error_as_left"] = f"not scored: {e}"
    if not image:
        row["reward"] = row.get("reward_as_left")
        row["details"] = row.pop("details_as_left", {})
        if row.get("error_as_left"):
            row["error"] = row.pop("error_as_left")
        return row
    try:
        rerun = C.clean_rerun(image, task, trial / "app", trial / "clean", timeout=min(900, meta["verifier_timeout_s"]))
        row["clean"] = rerun
        s = score(task, trial, meta, app=trial / "clean" / "app", ver=trial / "verifier")
        row["reward"] = s.get("reward")
        row["details"] = _short(s.get("details") or {})
        if s.get("error"):
            row["error"] = s["error"]
    except (BenchError, C.ContainerError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        row["error"] = f"clean rerun not scored: {e}"
    return row


def _short(details: dict) -> dict:
    """The verifier's details, keeping the sub-scores and the first part of each reason."""
    def cut(d):
        return {k: (v[:400] if isinstance(v, str) else cut(v) if isinstance(v, dict) else v) for k, v in d.items()}
    return cut(details)


def oracle(task: Path, out: Path) -> dict:
    """Score the task's own reference as the answer (what solution/solve.sh does). The verifier should give 1.0: this
    is the parity check between the harness's scoring and the task's verifier."""
    meta = task_meta(task)
    trial = Path(out) / task.name
    shutil.rmtree(trial, ignore_errors=True)
    (trial / "app").mkdir(parents=True)
    sol = task / "solution"
    if meta["mode"] == "create_edit":
        shutil.copy2(sol / "reference_base.FCStd", trial / "app" / "answer_base.FCStd")
        shutil.copy2(sol / "reference_target.FCStd", trial / "app" / "answer_edit.FCStd")
    else:
        shutil.copy2(sol / "reference.FCStd", trial / "app" / "answer.FCStd")
    (trial / "app" / "answer.py").write_text("# oracle: the held-back reference, as solution/solve.sh copies it\n", encoding="utf-8")
    return {"task": task.name, "mode": meta["mode"], **score(task, trial, meta)}


def merge(parts: list[dict], allow_incomplete: bool = False, expected: int | None = None) -> dict:
    """One result from the shards of one run: every trial once, scored over the whole published set, the spend added
    up. H3: no silent drops. A task that no shard tried, that a stop skipped, or whose trial the harness broke (listed
    to run again) makes the merge refuse, naming them, unless allow_incomplete (then they count zero, as the
    leaderboard counts a missing trial, and the result says how many)."""
    if not parts:
        raise BenchError("Nothing to merge.")
    seen: dict[str, dict] = {}
    for p in parts:
        for t in p.get("trials", []):
            old = seen.get(t["id"])
            if old is None or ((old.get("not_run") or old.get("requeue")) and not (t.get("not_run") or t.get("requeue"))):
                seen[t["id"]] = t
    trials = sorted(seen.values(), key=lambda t: t["id"])
    ran = [t for t in trials if not t.get("not_run") and not t.get("requeue")]
    want = expected if expected is not None else sum(MODE_COUNTS.values())
    missing = [t["id"] for t in trials if t.get("not_run") or t.get("requeue")]
    if (len(ran) < want or missing) and not allow_incomplete:
        raise BenchError(f"Incomplete: {len(ran)} of {want} tasks were attempted"
                         + (f"; to run again: {', '.join(missing[:20])}" + (" ..." if len(missing) > 20 else "")
                            if missing else "")
                         + (f"; {want - len(trials)} task(s) appear in no shard" if len(trials) < want else "")
                         + ". Run them, or pass --allow-incomplete to publish with them counted zero.")
    base = {k: v for k, v in parts[0].items() if k not in ("trials", "summary", "out", "shard", "spent_usd", "stopped")}
    stops = sorted({p["stopped"] for p in parts if p.get("stopped")})
    summary = aggregate(trials, dict(MODE_COUNTS))
    summary["attempted"] = len(ran)
    summary["not_run"] = len(trials) - len(ran)
    summary["errors"] = sum(1 for t in ran if t.get("reward") is None)
    summary["mean_reward_attempted"] = aggregate(ran)["mean_reward"] if ran else None
    summary["missing"] = max(0, want - len(trials))
    return {**base, "summary": summary, "trials": trials, "shards": len(parts), "incomplete": bool(missing) or len(ran) < want,
            "requeue": missing,
            "spent_usd": round(sum(float(p.get("spent_usd") or 0) for p in parts), 4), "stopped": stops or None}
