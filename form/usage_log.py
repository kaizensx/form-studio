"""Level 1 of learning from use: a local log of how long things take and how they fail. It never leaves the computer
by itself; form/telemetry.py sends a daily summary of it only when the person opted in (Settings › Privacy).

Where it lives: <data dir>/.metrics/events-YYYY-MM-DD.jsonl, one file per UTC day, one JSON object per line. Files
older than KEEP_DAYS are removed when a new day starts. This is the file format other parts of Form Studio share
(the long-jobs work writes the same lines); nothing else couples them. A line:

    {"v": 1, "t": 1764590400.5, "app": "1.0.0", "kind": "tool", "name": "create_design", "ms": 8421, "ok": true,
     "error": "", "solids": 3, "faces": 412, "brief": "prismatic", "route": "kernel", "op": ""}

    v       format version (1)
    t       seconds since the epoch
    app     Form Studio's version
    kind    tool | build | export | refine_keep | refine_undo | route | feature
    name    a tool, build step or feature: an identifier from Form Studio's own code, never text a person typed
    ms      how long it took, in milliseconds (0 when not timed)
    ok      whether it finished
    error   the class of the failure, an exception type name such as "KernelTimeout" (never its message)
    solids, faces   the size of the design it worked on, when known (counts only)
    brief   the kind of brief (staged.ROUTES: prismatic, revolve, skin+features, mechanism), when known
    route   the construction route (router.ROUTES: kernel, subd_cage, sculpt_recon, procedural), when known
    op      a refine operator's name (form/refine), for refine_keep and refine_undo
    refused true when a tool's failure was a refusal naming what to change (a StudioError, a RecipeError or a
            deliberate ToolError: the input was refused, Form Studio did not break); counted apart from real failures
    b       "dev" or "test" when the line was written by a copy that is not a release build (a checkout, a worktree, a
            test or CI run, a bundle built locally): a release build sharing the data folder never summarises it

Design outcomes (form/usage_signal.py) add, each checked against its fixed list or pattern in usage_signal:
    d       a design's local key (salted hash, 12 hex; groups a day's lines by design here, never sent)
    part    kind of part (usage_signal.PART_KINDS)          feat    feature kind (FEATURE_KINDS)
    req     proof requirement kind (contract.KINDS)         res     PASS | FAIL | UNPROVEN
    topic   a design_guide topic                            fmt     export format (EXPORT_FORMATS)
    who     person | agent                                  outcome a category (a physical result, a topic outcome)
    agent, model, effort   the agent, model id and effort (allow-list patterns)
    n, idx, of, cost_c, tokens   counts (tries, a pick's place and how many, cents, tokens)

Problems (form/crash.py, kind "crash"): name is the problem's kind, error its class, and
    sig     its signature (16 hex)                          where   app | ui | engine | mcp | kernel | cli
How the app is used (form/usage_app.py, kind "app"): name is the event, and
    item, value   ids from that module's fixed lists         p50, p95, mb   frame times (ms) and memory (MB)
    action, from_v, to_v, code   an in-app update's action (apply | rollback), the versions it went from and to
            (X.Y.Z only) and the installer's exit code (an integer)

Writers call record(...). Every string is checked against TOKEN before it is written: anything that is not a short
identifier (a path, a sentence, a name) is replaced by "" and so can never reach the summary. Readers call
read_day(day) or days(). A line that does not parse, or has another version, is skipped.

Seam for the long-jobs work: call record() (or the context manager timed()) wherever a timing or failure is known,
and note_size(solids, faces) inside a timed block to attach the design's size to it.

Off switch: FORM_NO_METRICS=1 records nothing (the summary is then empty too).
"""
from __future__ import annotations

import contextvars
import datetime as _dt
import json
import os
import re
import threading
import time
from contextlib import contextmanager
from pathlib import Path

VERSION = 1
DIR = ".metrics"
KEEP_DAYS = 90
KINDS = ("tool", "build", "export", "refine_keep", "refine_undo", "route", "feature",
         # design outcomes (form/usage_signal.py)
         "design", "proof", "feature_fail", "feature_retry", "topic", "pick", "undo", "physical", "chat",
         # problems (form/crash.py) and how the app is used (form/usage_app.py)
         "crash", "app",
         # Form Studio Live (form/live): a remedy shown, or its button pressed (item: the remedy id)
         "live")
TOKEN = re.compile(r"^[A-Za-z][A-Za-z0-9_.+:-]{0,47}$")
_lock = threading.Lock()
_size: contextvars.ContextVar = contextvars.ContextVar("form_usage_size", default=None)
_pruned: dict = {}


def enabled() -> bool:
    return os.environ.get("FORM_NO_METRICS", "").strip() in ("", "0", "false", "no")


def token(v) -> str:
    """v when it is a short identifier, else "". The one gate every string passes before it is stored."""
    s = v if isinstance(v, str) else ""
    return s if TOKEN.match(s) else ""


def _count(v) -> int | None:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if 0 <= n < 10**9 else None


def folder(data_dir) -> Path:
    return Path(data_dir) / DIR


def _data_dir() -> Path:
    from . import config
    return Path(config.load()["data"]["dir"])


def day_of(t: float) -> str:
    return _dt.datetime.fromtimestamp(t, _dt.timezone.utc).strftime("%Y-%m-%d")


def path_for(data_dir, day: str) -> Path:
    return folder(data_dir) / f"events-{day}.jsonl"


def _extra(fields: dict) -> dict:
    """The design-outcome fields, each kept only when it is on its list or matches its pattern."""
    from . import contract, crash, usage_app, usage_signal as us
    enums = {"part": us.PART_KINDS, "feat": us.FEATURE_KINDS, "req": contract.KINDS, "res": contract.STATUSES,
             "fmt": us.EXPORT_FORMATS, "who": us.WHO, "effort": us.EFFORTS, "where": crash.WHERE,
             "action": usage_app.UPDATE_ACTIONS}
    pats = {"d": us.KEY_RE, "topic": us.TOPIC_RE, "agent": us.AGENT_RE, "model": us.MODEL_RE, "outcome": TOKEN,
            "sig": crash.SIG_RE, "item": TOKEN, "value": TOKEN, "from_v": usage_app.VERSION_RE,
            "to_v": usage_app.VERSION_RE}
    out = {}
    for k, v in fields.items():
        if k in enums and v in enums[k]:
            out[k] = v
        elif k in pats and isinstance(v, str) and pats[k].match(v):
            out[k] = v
        elif k == "code" and usage_app.update_code(v) is not None:
            out[k] = v
        elif k in ("n", "idx", "of", "cost_c", "tokens", "p50", "p95", "mb") and _count(v) is not None:
            out[k] = _count(v)
    return out


def clean(kind: str, name: str = "", ms=0, ok: bool = True, error: str = "", solids=None, faces=None,
          brief: str = "", route: str = "", op: str = "", t: float | None = None, app: str | None = None,
          **extra) -> dict | None:
    """The line record() writes, or None when the kind is unknown."""
    if kind not in KINDS:
        return None
    if app is None:
        from . import __version__ as app
    line = {"v": VERSION, "t": round(float(t if t is not None else time.time()), 3),
            "app": app if re.fullmatch(r"[0-9A-Za-z.+-]{1,32}", str(app or "")) else "",
            "kind": kind, "name": token(name), "ms": max(0, min(int(_count(ms) or 0), 86_400_000)),
            "ok": bool(ok), "error": token(error) if not ok or error else ""}
    if not ok and extra.pop("refused", False) is True:
        line["refused"] = True
    extra.pop("refused", None)
    b = _build()
    if b != "release":
        line["b"] = b
    for k, v in (("solids", solids), ("faces", faces)):
        n = _count(v)
        if n is not None:
            line[k] = n
    for k, v in (("brief", brief), ("route", route), ("op", op)):
        if token(v):
            line[k] = token(v)
    if extra:
        line.update(_extra(extra))
    return line


def _build() -> str:
    from . import build_kind
    return build_kind()


def record(kind: str, name: str = "", ms=0, ok: bool = True, error: str = "", solids=None, faces=None,
           brief: str = "", route: str = "", op: str = "", data_dir=None, t: float | None = None, **extra) -> bool:
    """Append one line to today's log. Never raises; False when nothing was written."""
    if not enabled():
        return False
    try:
        line = clean(kind, name, ms, ok, error, solids, faces, brief, route, op, t, **extra)
        if line is None:
            return False
        d = Path(data_dir) if data_dir else _data_dir()
        p = path_for(d, day_of(line["t"]))
        with _lock:
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as f:
                f.write(json.dumps(line, separators=(",", ":")) + "\n")
        _prune(d)
        return True
    except Exception:                               # noqa: BLE001 - a log never fails the work it describes
        return False


def note_size(solids=None, faces=None) -> None:
    """Inside timed(): the size of the design being worked on, attached to the line it writes."""
    cur = _size.get()
    if isinstance(cur, dict):
        if _count(solids) is not None:
            cur["solids"] = _count(solids)
        if _count(faces) is not None:
            cur["faces"] = _count(faces)


def error_class(e: BaseException | None) -> str:
    """An exception's class name; for a wrapper (a tool error made from an engine error), its cause's class."""
    if e is None:
        return ""
    inner = e.__cause__ or e.__context__
    for x in (inner, e):
        if x is not None and token(type(x).__name__) and type(x).__name__ not in ("ToolError", "Exception"):
            return type(x).__name__
    return token(type(e).__name__)


# Failures that are answers: the call was refused with what to change (an engine refusal, a design's own check, a tool's
# deliberate refusal). They are counted as refused, apart from real failures (an unexpected exception: a bug).
REFUSALS = ("StudioError", "RecipeError", "ToolError")


def refusal(e: BaseException | None) -> bool:
    """True when e is a refusal (REFUSALS, or a subclass of one), not a failure of Form Studio itself."""
    if e is None:
        return False
    return any(c.__name__ in REFUSALS for c in type(e).__mro__)


@contextmanager
def timed(kind: str, name: str, data_dir=None, **fields):
    """with timed("tool", "create_design"): ...  records how long the block took and whether it raised."""
    box: dict = {}
    tok = _size.set(box)
    t0 = time.perf_counter()
    try:
        yield box
    except BaseException as e:
        record(kind, name, (time.perf_counter() - t0) * 1000, ok=False, error=error_class(e), data_dir=data_dir,
               **{**fields, **box, "refused": refusal(e)})
        raise
    else:
        record(kind, name, (time.perf_counter() - t0) * 1000, ok=True, data_dir=data_dir, **{**fields, **box})
    finally:
        _size.reset(tok)


def wrap_tool(fn):
    """A tool function that records its time, outcome and (when its result says) the design's size. Keeps the
    signature, so the MCP server reads the same parameters."""
    import functools
    import inspect
    name = getattr(fn, "__name__", "")

    def _sizes(result):
        if isinstance(result, dict):
            note_size(result.get("solids"), result.get("faces"))

    def _signal(kw, r, ok, err):
        from . import usage_signal                     # design outcomes (form/usage_signal.py)
        usage_signal.on_tool(name, kw, r, ok, error_class(err) if err else "")

    if inspect.iscoroutinefunction(fn):
        @functools.wraps(fn)
        async def run(*a, **kw):
            try:
                with timed("tool", name):
                    r = await fn(*a, **kw)
                    _sizes(r)
            except Exception as e:
                _signal(kw, None, False, e)
                raise
            _signal(kw, r, True, None)
            return r
        return run

    @functools.wraps(fn)
    def run_sync(*a, **kw):
        try:
            with timed("tool", name):
                r = fn(*a, **kw)
                _sizes(r)
        except Exception as e:
            _signal(kw, None, False, e)
            raise
        _signal(kw, r, True, None)
        return r
    return run_sync


def read_day(data_dir, day: str) -> list[dict]:
    out = []
    try:
        with open(path_for(data_dir, day), encoding="utf-8") as f:
            for raw in f:
                try:
                    d = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(d, dict) and d.get("v") == VERSION and d.get("kind") in KINDS:
                    out.append(d)
    except OSError:
        pass
    return out


def days(data_dir) -> list[str]:
    """Every day there is a log for, oldest first."""
    try:
        names = [p.name for p in folder(data_dir).glob("events-*.jsonl")]
    except OSError:
        return []
    return sorted(n[len("events-"):-len(".jsonl")] for n in names
                  if re.fullmatch(r"events-\d{4}-\d{2}-\d{2}\.jsonl", n))


def _prune(data_dir, now: float | None = None) -> None:
    today = day_of(now or time.time())
    if _pruned.get(str(data_dir)) == today:
        return
    _pruned[str(data_dir)] = today
    cut = (_dt.date.fromisoformat(today) - _dt.timedelta(days=KEEP_DAYS)).isoformat()
    for d in days(data_dir):
        if d < cut:
            try:
                path_for(data_dir, d).unlink()
            except OSError:
                pass


def forget(data_dir) -> int:
    """Delete every local log file. Returns how many were removed."""
    n = 0
    for d in days(data_dir):
        try:
            path_for(data_dir, d).unlink()
            n += 1
        except OSError:
            pass
    return n
