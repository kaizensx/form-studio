"""Design outcomes for the local log (form/usage_log.py): how a design got to good, in fixed categories only.

The engine calls these hooks where things happen; each writes lines to the local log, and form/telemetry.py turns a
day of them into counts and buckets for the opt-in summary (docs/PRIVACY.md lists every field). Nothing here ever
holds content: a design is a local key (a salted hash of its id, the salt kept only on this computer and never sent),
a kind of part, a feature kind, a requirement kind, an error class, a topic name, a format, a bucket. The key `d` is
used only to group a day's lines by design on this computer; telemetry.summarise never writes it into a batch.

    on_revision(st, p, rev)     a new revision: a try, an edit after the design first passed, a feature that failed
                                or built again after failing, the first passing build, the person's first kept commit
    on_proof(p, sheet)          the proof sheet's rows by requirement kind (once per revision); a green sheet passes
    on_approve(p)               a release: the design is accepted
    on_checkout(p, n, head)     going back to an earlier revision (an undo)
    on_pick(idx, of) / on_switch()   a concept picked out of several; switching to an alternative
    on_export(fmt)              a file saved out of Form Studio, by format
    on_physical(kind, result)   a physical result the person recorded, as a category
    on_chat(pid, agent, model, effort, cost_usd, tokens)   one agent run: which agent, model and effort, what it cost
    on_tool(name, kwargs, result, ok, error)   from every MCP tool call (usage_log.wrap_tool): design_guide topics
                                read and the design they were read for, failed build tries, exports, picks, results

Local state: <data>/.metrics/designs.json (per design key: when it started, its kind, tries, passed, accepted, the
topics read, the last agent and model, failures waiting for a rebuild), kept 90 days; <data>/.metrics/signal-salt.
Every hook is silent on any error: statistics never break the work they describe.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

from . import usage_log

# ---- the fixed vocabularies (the Worker holds the same lists; tests check they agree) --------------------------------
PART_KINDS = ("bracket", "enclosure", "gear", "mechanism", "organic", "adapter", "holder", "fastener", "assembly",
              "game_asset", "mesh_to_cad", "other")
FEATURE_KINDS = ("fillet", "chamfer", "shell", "loft", "sweep", "boolean", "pattern", "thread", "text", "hole", "extrude",
                 "cut", "revolve", "mirror", "draft", "rib", "split", "thicken", "texture", "lattice", "sketch", "other")
EXPORT_FORMATS = ("step", "stl", "3mf", "obj", "glb", "gltf", "usdz", "dxf", "svg", "pdf", "png", "fcstd", "urdf", "mjcf",
                  "gcode", "zip", "formstudio", "md", "json", "csv", "other")
EFFORTS = ("low", "medium", "high", "xhigh", "max", "default")
WHO = ("person", "agent")
PICKS_MAX = 9                                    # "3 of 9+" is as far as a pick is told apart
PHYSICAL = {"fit": ("too_tight", "good", "too_loose", "other"), "machined": ("good", "gouged", "collision", "chatter", "other"),
            "widths": ("recorded", "other"), "test": ("pass", "fail", "recorded", "other"),
            "print": ("good", "failed", "recorded", "other")}
# Model ids that may leave this computer: known families only (Claude, GPT and o-series, Gemini, and the open-weight
# families people run locally), each with versions, sizes and fixed suffix words. Anyone can type any id into the model
# box (form/agents/base.py), so every other id is sent as "other". The Worker checks the same pattern (lists.json
# "model_pattern", written from form/usage_app.py lists()), so its model_hint can only hold these.
MODEL_PATTERN = (
    r"^(?:default|other|opus|sonnet|haiku|fable"
    r"|claude-(?:opus|sonnet|haiku|fable)(?:-\d{1,2}(?:[.-]\d{1,2})?)?(?:-\d{8})?(?:\[1m\])?"
    r"|claude-\d{1,2}(?:[.-]\d{1,2})?-(?:opus|sonnet|haiku)(?:-\d{8})?"
    r"|gpt-\d{1,2}(?:\.\d{1,2})?o?(?:-(?:mini|nano|pro|turbo|codex|max|chat|instant|thinking|preview|latest|high|low))*"
    r"|gpt-oss-\d{2,3}b|codex-mini(?:-latest)?|o\d(?:-(?:mini|pro|preview|high|low))*"
    r"|gemini-\d(?:\.\d)?-(?:pro|flash|flash-lite|ultra)(?:-(?:preview|exp|latest|thinking))*"
    r"|(?:llama|codellama|qwen|qwq|mistral|mixtral|codestral|devstral|magistral|deepseek|gemma|phi|kimi|glm|granite"
    r"|olmo|grok|command-r)(?:\d{1,2}(?:\.\d{1,2})?)?(?:-(?:coder|instruct|chat|vl|r1|v\d{1,2}(?:\.\d{1,2})?|small"
    r"|medium|large|mini|tiny|nano|plus|max|turbo|reasoner|thinking|it|k2|\d{1,3}b|a\d{1,2}b|\d{4}))*"
    r"(?::(?:latest|\d{1,3}(?:\.\d)?[bm](?:-(?:instruct|coder|it|chat))?))?"
    r")$")
MODEL_RE = re.compile(MODEL_PATTERN)
AGENT_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
# Agents that only tests and journeys use (form/app/uitest.py's "fake" adapter): never logged, never sent; the Worker
# refuses them too (services/telemetry/src/index.js SYNTHETIC_AGENTS)
SYNTHETIC_AGENTS = ("fake", "test", "uitest", "mock", "dummy")
TOPIC_RE = re.compile(r"^[a-z][a-z0-9_-]{0,47}$")
KEY_RE = re.compile(r"^[0-9a-f]{12}$")
PERSON = ("you", "user", "cli", "app", "person")
BUILD_TOOLS = ("create_design", "update_design", "edit_design", "commit_change", "add_feature", "redefine_feature")

# words that name a kind of part, matched in the brief on this computer only (only the kind leaves, never the words)
_WORDS = (
    ("game_asset", r"\bgame (asset|prop|model)|\blow[- ]?poly\b|\bLOD\b"),
    ("mesh_to_cad", r"\b(stl|obj|3mf|mesh|scan)\b.*\b(cad|step|editable)\b|\bremodel\b|\breconstruct"),
    ("gear", r"\bgears?\b|\bgearbox\b|\bpinion\b|\bsprocket\b|\bworm drive\b"),
    ("mechanism", r"\bmechanism\b|\bhinge|\blinkage\b|\bslider\b|\bcam\b|\bratchet|\bjoint\b|\bpivot"),
    ("enclosure", r"\benclosure\b|\bcase\b|\bhousing\b|\bbox\b|\blid\b|\bcover\b|\bshell\b"),
    ("bracket", r"\bbracket\b|\bbrace\b|\bgusset\b|\bmount(ing)? plate\b|\bL[- ]plate\b"),
    ("adapter", r"\badapt(e|o)r\b|\bcoupler\b|\breducer\b|\bconnector\b"),
    ("fastener", r"\bscrew\b|\bbolt\b|\bnut\b|\bwasher\b|\bclip\b|\brivet\b|\bpin\b|\bthread(ed)? insert"),
    ("holder", r"\bholder\b|\bstand\b|\bhook\b|\bhanger\b|\brack\b|\borganiz|\bbin\b|\btray\b|\bmount\b|\bdock\b"),
    ("organic", r"\borganic\b|\bsculpt|\bergonomic\b|\bhandle\b|\bgrip\b|\bvase\b|\bfigur|\bhelmet\b|\bmouse\b"),
)
_RECIPES = {"shelf_bracket": "bracket", "enclosure": "enclosure", "hinged_box": "enclosure", "storage_box": "enclosure",
            "gear_pair": "gear", "hose_adapter": "adapter", "gridfinity_bin": "holder", "gridfinity_baseplate": "holder",
            "gridfinity": "holder", "pegboard": "holder", "device_stand": "holder", "cable_organizer": "holder",
            "desk_hanger": "holder", "hook": "holder", "dock": "holder", "battery_holder": "holder", "plant_pot": "holder",
            "planter": "holder", "vase": "organic", "knob": "other", "coupon": "other"}
_STAGED = {"mechanism": "mechanism", "skin+features": "organic"}
_FEATURE_WORDS = {"hole": ("hole", "bore", "counterbore", "countersink", "tap"), "pattern": ("pattern", "array"),
                  "boolean": ("boolean", "union", "subtract", "intersect"), "texture": ("texture", "knurl"),
                  "text": ("text", "engrave", "emboss", "label"), "extrude": ("extrude", "pad", "boss")}

_lock = threading.Lock()
_PENDING_DATA: list = [None]                     # the data folder _entry logs pending topics to (set by each hook)
_recent_topics: list[str] = []                   # design_guide topics read in this process, for the next design touched


# ---- small helpers ----------------------------------------------------------------------------------------------------

def _data(st=None) -> Path:
    if st is not None and getattr(st, "root", None):
        return Path(st.root)
    from . import config
    return Path(config.load()["data"]["dir"])


def _salt(data: Path) -> bytes:
    p = usage_log.folder(data) / "signal-salt"
    try:
        v = p.read_text(encoding="utf-8").strip()
        if len(v) == 64:
            return bytes.fromhex(v)
    except (OSError, ValueError):
        pass
    s = secrets.token_bytes(32)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(s.hex(), encoding="utf-8")
    except OSError:
        pass
    return s


def key(pid: str, data: Path) -> str:
    """A design's local key: never its id, never sent."""
    return hashlib.sha256(_salt(data) + str(pid).encode("utf-8")).hexdigest()[:12]


def _ledger_path(data: Path) -> Path:
    return usage_log.folder(data) / "designs.json"


def _load(data: Path) -> dict:
    try:
        d = json.loads(_ledger_path(data).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: Path, led: dict) -> None:
    cut = time.time() - usage_log.KEEP_DAYS * 86400
    led = {k: v for k, v in led.items() if isinstance(v, dict) and v.get("seen", 0) >= cut}
    p = _ledger_path(data)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(led, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass


def _quiet(fn):
    def run(*a, **kw):
        if not usage_log.enabled():
            return None
        try:
            return fn(*a, **kw)
        except Exception:                            # noqa: BLE001 - never break the work it describes
            return None
    run.__name__ = fn.__name__
    run.__doc__ = fn.__doc__
    return run


def who(origin: str | None) -> str:
    o = str(origin or "").lower()
    if o == "refine" or o.startswith("refine"):
        return "refine"
    return "person" if o in PERSON or o.startswith("you") else "agent"


def part_kind(p: dict | None, text: str = "") -> str:
    """The kind of part a design is, from the fixed taxonomy: its purpose, recipe, construction route, parts and the
    words of its brief (read here, never sent)."""
    p = p or {}
    if str(p.get("purpose") or "").lower() == "game":
        return "game_asset"
    d = p.get("design") or {}
    if p.get("reference") or p.get("reconstruct") or (d.get("origin") == "reconstruct"):
        return "mesh_to_cad"
    rid = str(p.get("recipe") or "")
    if rid in _RECIPES:
        return _RECIPES[rid]
    plan = d.get("plan") or {}
    parts = plan.get("parts") or []
    route = plan.get("route") or (d.get("brief") or {}).get("route")
    words = " ".join(str(x) for x in (text, p.get("name", ""), (d.get("brief") or {}).get("goal", ""),
                                      " ".join(map(str, (d.get("brief") or {}).get("requirements") or []))))
    for kind, pat in _WORDS:
        if re.search(pat, words, re.I):
            return kind
    if route in _STAGED:
        return _STAGED[route]
    if isinstance(parts, list) and len(parts) > 1:
        return "assembly"
    return "other"


def route_of(p: dict | None) -> str:
    d = (p or {}).get("design") or {}
    r = (d.get("plan") or {}).get("route") or (d.get("brief") or {}).get("route") or ""
    from . import telemetry
    return r if r in telemetry.BRIEFS + telemetry.ROUTES else ""


def feature_kind(fid: str) -> str:
    """A feature's kind from its id (hand features are named after their kind: fillet_2, chamfer_1); a feature a
    design's code names itself is "other"."""
    f = str(fid or "").lower()
    if f.startswith("refine_"):
        f = f[len("refine_"):]
    for k in FEATURE_KINDS:
        if k != "other" and (f == k or f.startswith(k + "_") or f.startswith(k) and f[len(k):].isdigit()):
            return k
    for k, words in _FEATURE_WORDS.items():
        if any(f == w or f.startswith(w + "_") for w in words):
            return k
    return "other"


def error_class(diag: dict | None) -> str:
    """A failed feature's error class: the exception's class name at the start of its message, else its kind."""
    d = diag or {}
    m = re.match(r"^\s*([A-Z][A-Za-z0-9_]{1,47})(:|\b)", str(d.get("message") or ""))
    if m:
        return safe_error(m.group(1))
    if d.get("kind") in ("budget", "timeout"):
        return "FeatureTimeout"
    if d.get("kind") == "crash":
        return "KernelCrash"
    return "BuildError"


OCCT_ERROR = re.compile(r"^(Standard|StdFail|BRep|BRepAlgo|Geom|GeomAbs|TopoDS|Topo|gp|OCP|Precision)[A-Za-z0-9_]{0,40}$")
# the exception classes Form Studio defines (tests/test_signal.py checks this list against the source)
FORM_ERRORS = frozenset((
    "ApiError", "AppError", "ArchiveError", "Ask", "AskError", "BackupError", "BenchError", "BlenderFailed",
    "BlenderMissing", "BooleanError", "BuildError", "BundleError", "CacheError", "CacheTooNew", "CalcError",
    "CommandTooLong", "CompareError", "CompatError", "ConfigError", "ContainerError", "ContractError", "ConversationError", "DataError",
    "DrawingError", "EjectError", "EngineError", "FcstdError", "FeatureTimeout", "FitError", "GLBError", "GameError",
    "GenerateError", "InstallError", "Iso286Error", "JobError", "KernelCrash", "KernelFailure", "KernelTimeout",
    "KitError", "KnowledgeError", "LatticeError", "LibraryError", "LinkageError", "LintError", "LiveError", "LockError",
    "LoopError", "MCPError", "MakeError", "MaterialError", "MeshError", "MirrorError", "MotionError",
    "MultiPhotoError", "NotNative", "OpError", "OptimizeError", "OtherError", "OutOfTime", "PackError", "PhotoError",
    "PrinterError", "ProviderError", "ProviderSetupError", "RasterError", "RecipeError", "Refused", "RowsError", "ScanError",
    "SecretError", "SessionGone", "SexprError", "ShareError", "SheetError", "SketchError", "SlicerBlocked",
    "SlicerFailed", "SolveError", "SourceError", "StackError", "StandardError", "StarterError", "StudioError",
    "StudyError", "TextureError", "TimeoutError", "TooFine", "ToolError", "TopologicalError", "TopologyError", "UIError",
    "Unknown", "Unliftable", "Unreadable", "Unsupported", "UpdateError",
))


def error_allowed(name: str) -> bool:
    """An error class may leave the computer only when it is Python's own, OCCT's, or one Form Studio defines: a
    design's code can name its own exception after anything, and that name stays here ("OtherError")."""
    import builtins
    if not isinstance(name, str) or not name:
        return False
    if name in FORM_ERRORS or OCCT_ERROR.match(name):
        return True
    b = getattr(builtins, name, None)
    return isinstance(b, type) and issubclass(b, BaseException)


def safe_error(name: str) -> str:
    return name if error_allowed(name) else "OtherError"


def known_topics() -> set:
    try:
        from . import guidance
        out = set(guidance.TOPICS)
        for row in guidance.index():
            for k in ("name", "topic", "skill"):
                if isinstance(row.get(k), str):
                    out.add(row[k])
        return {t for t in out if TOPIC_RE.match(t)}
    except Exception:                                # noqa: BLE001
        return set()


def _entry(led: dict, k: str, p: dict | None = None, now: float | None = None, data: Path | None = None) -> dict:
    now = now or time.time()
    if data is not None:
        _PENDING_DATA[0] = data
    e = led.setdefault(k, {})
    if "t0" not in e:
        e.update({"t0": now, "tries": 0, "passed": False, "accepted": False, "topics": [], "pending": [], "fails": {},
                  "proved": []})
    if p is not None:
        revs = p.get("revisions") or []           # the request: the design's first revision, or the first call for it
        e["t0"] = min([e["t0"]] + [r["ts"] for r in revs if isinstance(r, dict) and isinstance(r.get("ts"), (int, float))])
        e["part"] = part_kind(p)
        for t in e.pop("pending", []) or []:      # topics read before its kind was known
            _log("topic", _PENDING_DATA[0], name=t, topic=t, outcome="read", d=k, part=e["part"])
        e["pending"] = []
    e["seen"] = now
    return e


def _log(kind: str, data: Path, **fields) -> None:
    usage_log.record(kind, data_dir=data, **fields)


def _first(data: Path, step: str = "", feature: str = "") -> None:
    """A first-run step reached, or a feature used, for the first time on this computer (form/usage_app.py)."""
    from . import usage_app
    if step:
        usage_app.funnel(step, data)
    if feature:
        usage_app.discover(feature, data)


# ---- hooks --------------------------------------------------------------------------------------------------------------

@_quiet
def on_revision(st, p: dict, rev: dict, now: float | None = None) -> None:
    data = _data(st)
    w = who(rev.get("origin"))
    if w == "refine":
        return
    with _lock:
        led = _load(data)
        k = key(p["id"], data)
        e = _entry(led, k, p, now, data)
        part = e["part"]
        info = rev.get("partial") or {}
        skipped = list(info.get("skipped") or [])
        hang = info.get("hang") or {}
        if hang.get("feature"):
            skipped.append({"feature": hang["feature"], "kind": hang.get("kind") or "budget"})
        failed_now = set()
        for diag in skipped:
            fk = feature_kind(diag.get("feature", ""))
            fkey = hashlib.sha256((k + str(diag.get("feature", ""))).encode()).hexdigest()[:10]
            failed_now.add(fkey)
            e["fails"][fkey] = {"kind": fk, "n": int((e["fails"].get(fkey) or {}).get("n", 0)) + 1}
            _log("feature_fail", data, name=fk, feat=fk, error=error_class(diag), ok=False, d=k, part=part)
        for fkey, f in list(e["fails"].items()):      # failed before, built now: its retries
            if fkey not in failed_now:
                _log("feature_retry", data, name=f["kind"], feat=f["kind"], n=f["n"], d=k, part=part)
                del e["fails"][fkey]
        full = not info
        route = route_of(p)
        if route:                                     # the construction route's outcome for this kind of part
            _log("route", data, name="revision", route=route, ok=full, d=k, part=part)
        if not e["passed"]:
            e["tries"] += 1
        else:                                         # changed after it first passed: by the person or the agent
            _log("design", data, name="edit_after", who=w, d=k, part=part)
        _log("design", data, name="revision", who=w, d=k, part=part, ok=full)
        _first(data, "first_design")
        from . import contract
        has_contract = contract.of(p) is not None
        if full and not e["passed"] and not has_contract:
            _pass(data, e, k)
        if w == "person" and e["passed"] and not e["accepted"]:
            _accept(data, e, k, now)
        _save(data, led)


def _pass(data: Path, e: dict, k: str) -> None:
    e["passed"] = True
    _log("design", data, name="passed", n=max(1, e["tries"]), d=k, part=e["part"], **_model_fields(e))
    _first(data, "first_pass")
    for t in e["topics"]:
        _log("topic", data, name=t, topic=t, outcome="passed", d=k, part=e["part"])


def _accept(data: Path, e: dict, k: str, now: float | None = None) -> None:
    e["accepted"] = True
    ms = max(0, int(((now or time.time()) - float(e.get("t0") or time.time())) * 1000))
    _log("design", data, name="accepted", ms=ms, d=k, part=e["part"], **_model_fields(e))
    _first(data, "first_accept")
    from . import usage_app                          # counted for the satisfaction question (usage_app.NPS_AFTER)
    usage_app.accepted(data)
    for t in e["topics"]:
        _log("topic", data, name=t, topic=t, outcome="accepted", d=k, part=e["part"])


def _model_fields(e: dict) -> dict:
    m = e.get("model") or {}
    return {"agent": m.get("agent", ""), "model": m.get("model", ""), "effort": m.get("effort", "")}


@_quiet
def on_proof(p: dict, sheet: dict, st=None) -> None:
    from . import contract
    data = _data(st)
    rows = sheet.get("rows") or []
    with _lock:
        led = _load(data)
        k = key(p["id"], data)
        e = _entry(led, k, p, data=data)
        tag = int(sheet.get("rev") or p.get("head") or 0)
        if tag in e["proved"]:
            return
        e["proved"] = (e["proved"] + [tag])[-50:]
        for r in rows:
            if r.get("kind") in contract.KINDS and r.get("status") in contract.STATUSES:
                _log("proof", data, name=r["kind"], req=r["kind"], res=r["status"], d=k, part=e["part"])
        if sheet.get("green") and not e["passed"]:
            _pass(data, e, k)
        _save(data, led)


@_quiet
def on_approve(p: dict, st=None) -> None:
    data = _data(st)
    with _lock:
        led = _load(data)
        k = key(p["id"], data)
        e = _entry(led, k, p, data=data)
        if not e["passed"]:
            _pass(data, e, k)
        if not e["accepted"]:
            _accept(data, e, k)
        _save(data, led)
    _first(data, feature="release")


@_quiet
def on_checkout(p: dict, n: int, head: int, st=None) -> None:
    if n < head:
        _log("undo", _data(st), name="revision")
        _first(_data(st), feature="undo")


@_quiet
def on_pick(idx: int, of: int, st=None) -> None:
    _log("pick", _data(st), name="concept", idx=min(PICKS_MAX, max(1, int(idx))), of=min(PICKS_MAX, max(1, int(of))))
    _first(_data(st), feature="concept_pick")


@_quiet
def on_switch(st=None) -> None:
    _log("pick", _data(st), name="switch")


def export_format(name: str) -> str:
    ext = str(name or "").lower().rsplit(".", 1)[-1].strip()
    return ext if ext in EXPORT_FORMATS else "other"


@_quiet
def on_export(fmt: str, st=None) -> None:
    f = export_format(fmt)
    _log("export", _data(st), name=f, fmt=f)
    _first(_data(st), "first_export", "export")


@_quiet
def on_physical(kind: str, result: str | None, st=None) -> None:
    k = str(kind or "").lower()
    if k not in PHYSICAL:
        k, r = "other", "recorded"
    else:
        r = str(result or "").lower() or ("recorded" if "recorded" in PHYSICAL[k] else "other")
        r = r if r in PHYSICAL[k] else "other"
    _log("physical", _data(st), name=f"{k}_{r}", outcome=f"{k}_{r}")


def model_id(model) -> str:
    """A model id as it may be sent: itself when its family is known (MODEL_PATTERN), "other" for any other id the
    person typed, "" for none."""
    m = str(model or "").strip().lower()
    return "" if not m else m if MODEL_RE.match(m) else "other"


def clean_model(agent, model, effort) -> dict:
    """Agent, model and effort as they may be sent: an agent id from Form Studio's adapters (a custom server, whose id
    comes from the name the person gave it, is "custom"), a model of a known family or "other", an effort from the
    list. Anything else is dropped."""
    a = str(agent or "").strip().lower()
    a = "custom" if a.startswith("custom-") or a == "custom" else a
    a = "" if a in SYNTHETIC_AGENTS else a
    ef = str(effort or "").lower() or "default"
    return {"agent": a if AGENT_RE.match(a) else "", "model": model_id(model),
            "effort": ef if ef in EFFORTS else "default"}


@_quiet
def on_chat(pid: str | None, agent, model, effort, cost_usd=None, tokens=None, st=None) -> None:
    if str(agent or "").strip().lower() in SYNTHETIC_AGENTS:   # a test's own agent: not a run anyone made
        return
    data = _data(st)
    mf = clean_model(agent, model, effort)
    k, part = "", "other"
    if pid:
        with _lock:
            led = _load(data)
            k = key(pid, data)
            e = _entry(led, k, data=data)
            known = (e.get("model") or {}).get("model") not in (None, "", "other")
            if mf["agent"] and mf["model"] and not (known and mf["model"] == "other"):
                e["model"] = mf                       # an unknown name ("other") never replaces a known one
            part = e.get("part") or "other"
            _save(data, led)
    cents = int(round(float(cost_usd) * 100)) if isinstance(cost_usd, (int, float)) and cost_usd >= 0 else None
    tok = int(tokens) if isinstance(tokens, (int, float)) and tokens >= 0 else None
    _log("chat", data, name="run", d=k, part=part, cost_c=cents, tokens=tok, **mf)
    _first(data, "first_prompt", "chat")


@_quiet
def on_tool(name: str, kwargs: dict, result, ok: bool, error: str = "", st=None) -> None:
    kwargs = kwargs or {}
    if name == "design_guide":
        t = str(kwargs.get("topic") or "core")
        if t in known_topics():
            with _lock:
                if t not in _recent_topics:
                    _recent_topics.append(t)
                    del _recent_topics[:-20]
        return
    if name == "record_physical_result" and ok:
        on_physical(kwargs.get("kind"), kwargs.get("result"), st=st)
    if name == "export_project" and ok:
        on_export("formstudio", st=st)
    pid = kwargs.get("project") if isinstance(kwargs.get("project"), str) else None
    if not pid and isinstance(result, dict) and isinstance(result.get("project"), (str, dict)):
        pr = result["project"]
        pid = pr if isinstance(pr, str) else pr.get("id")
    if not pid:
        return
    data = _data(st)
    with _lock:
        led = _load(data)
        k = key(pid, data)
        e = _entry(led, k, data=data)
        new = [t for t in _recent_topics if t not in e["topics"]]
        for t in new:
            e["topics"].append(t)
            if e.get("part"):
                _log("topic", data, name=t, topic=t, outcome="read", d=k, part=e["part"])
            else:                                     # logged once the design's kind is known (its first revision)
                e.setdefault("pending", []).append(t)
        _recent_topics.clear()
        if name in BUILD_TOOLS and not ok and not e["passed"]:
            e["tries"] += 1                           # a try that the kernel refused: no revision, still a try
        _save(data, led)
