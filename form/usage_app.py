"""How the app itself is used (E12), and two optional questions (E16), for the local log (form/usage_log.py). Sent only
with the yes to the usage statistics (form/telemetry.py), and only as fixed ids, buckets and counts.

Every line this module writes is kind "app" with `name` one of EVENTS and `item`/`value` taken from a fixed list
below; numbers (ms, mb, p50, p95, n) are only ever turned into buckets by summarise(). The lists are exported for the
statistics service (lists(): services/telemetry/src/lists.json, checked by tests/test_app_use.py), which refuses
anything that is not on them.

    screen    a screen shown and for how long (SCREENS; ms)           panel     a sheet or Settings page opened (PANELS)
    session   one run of the app, its length (ms)                     funnel    a first-run step reached, once (FUNNEL)
    discover  the first use of a feature, once (FEATURES)             setting   a setting changed: its key (SETTINGS)
              and, only for true/false and fixed choices, its value; anything else is "changed"
    start     app start and the delay to the first frame (ms, ms2)    frames    frame-time p50/p95 on a screen (ms)
    memory    the app's peak memory in a session (mb)                 hw        cores, RAM and GPU vendor class
    lang      the interface's language (two letters)                  printer   the printer, by product (PRINTERS)
    slicer    the slicer in use (SLICERS)                             mcp_client  an MCP client, by product (MCP_CLIENTS)
    module    a module install and its result (MODULES, RESULTS)
    update    an in-app update of Form Studio itself (form/appupdate.py): a step reached (UPDATE_STEPS: offered,
              downloaded, started) or, at the next start, how it ended (UPDATE_OUTCOMES), with its action and mode,
              the version it came from and went to (X.Y.Z only), the installer's exit code when there is one (an
              integer) and how many agents' tool servers had to be ended for it (a count; sent as a bucket)
    heard     "How did you hear about Form Studio?" (HEARD), once, only when the person shares
    nps       "How likely are you to recommend Form Studio?" 0-10, only when the person shares; sent as 0-6, 7-8, 9-10

Local state (<data>/.metrics/app-state.json): the funnel steps and features already seen, how many designs were
accepted, and when the questions were asked. It never leaves the computer.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

from . import usage_log

SCREENS = ("home", "work", "designing", "shelf", "first_run", "welcome")
SHEETS = ("printer", "handsketch", "update", "import", "concepts", "variants", "game", "alternatives", "slicer",
          "sketch", "shortcuts", "turntable", "share", "render", "parts", "compare", "about", "whatsnew", "text",
          "setup", "settings", "replace", "lighter", "generate", "ring", "photo", "feature", "catalogue")
SETTINGS_TABS = ("general", "printer", "chat", "costs", "apps", "appearance", "backups", "updates", "privacy",
                 "advanced", "software", "about")
PANELS = SHEETS + tuple(f"settings_{t}" for t in SETTINGS_TABS)
FEATURES = PANELS + ("export", "chat", "concept_pick", "undo", "release", "mcp", "measure", "command_palette")
FUNNEL = ("app_started", "first_run_shown", "first_run_done", "home_shown", "consent_answered", "first_prompt",
          "first_design", "first_pass", "first_export", "first_accept")
EVENTS = ("screen", "panel", "session", "funnel", "discover", "setting", "start", "frames", "memory", "hw", "lang",
          "printer", "slicer", "mcp_client", "module", "heard", "nps", "update")
GPU = ("apple", "nvidia", "amd", "intel", "software", "other")
SLICERS = ("bambu", "orca", "prusa", "superslicer", "qidi", "elegoo", "snapmaker", "cura", "other")
RESULTS = ("done", "failed", "cancelled")
HEARD = ("github", "search", "youtube", "reddit", "x", "discord", "friend", "blog", "ai_assistant", "other")
NPS = ("0-6", "7-8", "9-10")
# in-app updates (form/appupdate.py). How one ended, read at the next start from the helper's log:
#   ok              the new version runs
#   failed          the helper or the installer stopped and nothing was changed (Inno Setup undoes its own work)
#   restored        the new copy could not be put in place and the old one was moved back
#   restore_failed  the new copy could not be put in place and the old one could not be moved back
#   stale           the helper stopped before it wrote a result
#   not_switched    the helper said it was done, but the old version is still the one running
#   replaced        neither version runs: Form Studio was put in place by hand since (often after a broken update)
UPDATE_OUTCOMES = ("ok", "failed", "restored", "restore_failed", "stale", "not_switched", "replaced")
UPDATE_STEPS = ("offered", "downloaded", "started")
UPDATE_ACTIONS = ("apply", "rollback")
UPDATE_MODES = ("installer", "swap")
UPDATE_CODE_MIN, UPDATE_CODE_MAX = -(2**31), 2**32 - 1      # a process exit code, signed or not (Windows NTSTATUS)
VERSION_RE = re.compile(r"^\d{1,4}\.\d{1,4}\.\d{1,6}$")
# product names by pattern (checked on this computer; only the id leaves)
PRINTER_PATTERNS = (
    ("bambu_x1", r"bambu.*\bx1"), ("bambu_p1", r"bambu.*\bp1"), ("bambu_a1", r"bambu.*\ba1"), ("bambu_h2", r"bambu.*\bh2"),
    ("prusa_core_one", r"prusa.*core ?one"), ("prusa_mk4", r"prusa.*mk4"), ("prusa_mk3", r"prusa.*mk3"),
    ("prusa_mini", r"prusa.*mini"), ("prusa_xl", r"prusa.*\bxl\b"), ("creality_k1", r"creality.*\bk1"),
    ("creality_k2", r"creality.*\bk2"), ("creality_ender", r"ender"), ("elegoo_centauri", r"centauri"),
    ("elegoo_neptune", r"neptune"), ("qidi", r"qidi"), ("snapmaker", r"snapmaker"), ("voron", r"voron"),
    ("anycubic", r"anycubic|kobra"), ("flashforge", r"flashforge|adventurer"), ("sovol", r"sovol"),
    ("bambu_other", r"bambu"), ("prusa_other", r"prusa"), ("creality_other", r"creality"))
PRINTERS = tuple(i for i, _ in PRINTER_PATTERNS) + ("other",)
MCP_PATTERNS = (
    ("form_studio", r"^form[ -]?studio|^form$"), ("claude_code", r"claude[ -_]?code"), ("claude_desktop", r"claude"),
    ("codex", r"codex"), ("cursor", r"cursor"), ("vscode", r"visual studio code|vs ?code|copilot"),
    ("windsurf", r"windsurf|codeium"), ("zed", r"\bzed\b"), ("gemini_cli", r"gemini"), ("cline", r"\bcline\b"),
    ("continue", r"^continue"), ("goose", r"goose"), ("opencode", r"opencode"), ("qwen_code", r"qwen"),
    ("lm_studio", r"lm ?studio"), ("chatgpt", r"chatgpt|openai"), ("mcp_inspector", r"inspector"))
MCP_CLIENTS = tuple(i for i, _ in MCP_PATTERNS) + ("other",)
# buckets: (upper bound, name); the last one has no bound
VISIT = ((10_000, "0-10s"), (60_000, "10-60s"), (300_000, "1-5m"), (1_800_000, "5-30m"), (7_200_000, "30m-2h"),
         (None, "2h+"))
SESSION = ((60_000, "0-1m"), (600_000, "1-10m"), (1_800_000, "10-30m"), (3_600_000, "30-60m"),
           (10_800_000, "1-3h"), (28_800_000, "3-8h"), (None, "8h+"))
PER_DAY = ((1, "1"), (2, "2"), (5, "3-5"), (10, "6-10"), (None, "11+"))
START = ((500, "0-0.5s"), (1000, "0.5-1s"), (2000, "1-2s"), (5000, "2-5s"), (10_000, "5-10s"), (None, "10s+"))
FRAME = ((8, "0-8ms"), (16, "8-16ms"), (33, "16-33ms"), (50, "33-50ms"), (100, "50-100ms"), (None, "100ms+"))
MEMORY = ((256, "0-256m"), (512, "256-512m"), (1024, "512m-1g"), (2048, "1-2g"), (4096, "2-4g"), (8192, "4-8g"),
          (None, "8g+"))
CORES = ((2, "1-2"), (4, "3-4"), (8, "5-8"), (16, "9-16"), (None, "17+"))
RAM = ((4, "0-4g"), (8, "4-8g"), (16, "8-16g"), (32, "16-32g"), (64, "32-64g"), (None, "64g+"))
TOOL_SERVERS = ((0, "0"), (1, "1"), (3, "2-3"), (None, "4+"))
NPS_AFTER = 3                 # accepted designs before the satisfaction question
NPS_EVERY_DAYS = 90
STATE = "app-state.json"
LANG_RE = re.compile(r"^[a-z]{2}$")
ID_RE = re.compile(r"^[a-z][a-z0-9_.-]{0,47}$")
_lock = threading.Lock()
SESSION_T0 = time.time()
CURRENT = {"screen": ""}      # the screen in front (the interface says), for frame times


def names(table) -> tuple:
    return tuple(n for _, n in table)


def bucket(n, table) -> str:
    for hi, name in table:
        if hi is None or n <= hi:
            return name
    return table[-1][1]


def settings_keys() -> dict:
    """{setting key: its fixed values}: booleans as true/false, fixed choices as themselves; others say "changed"."""
    from . import config_edit
    out = {}
    for k, spec in config_edit.SCHEMA.items():
        if not re.match(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$", k):
            continue
        vals = ["changed"]
        if spec.get("type") == "bool":
            vals += ["true", "false"]
        elif spec.get("type") == "choice":
            vals += [c for c in (spec.get("choices") or []) if isinstance(c, str) and ID_RE.match(c)]
        out[k] = vals
    return out


def modules() -> tuple:
    try:
        from . import installer
        return tuple(sorted(s.id for s in installer.REGISTRY if ID_RE.match(s.id)))
    except Exception:                                # noqa: BLE001
        return ()


def lists() -> dict:
    """Every fixed list the statistics service checks the app's fields against (services/telemetry/src/lists.json)."""
    from . import crash, usage_signal
    return {"screens": list(SCREENS), "panels": list(PANELS), "features": list(FEATURES), "funnel": list(FUNNEL),
            "settings": settings_keys(), "gpu": list(GPU), "printers": list(PRINTERS), "slicers": list(SLICERS),
            "mcp_clients": list(MCP_CLIENTS), "modules": list(modules()), "results": list(RESULTS),
            "heard": list(HEARD), "nps": list(NPS), "visit": list(names(VISIT)), "session": list(names(SESSION)),
            "per_day": list(names(PER_DAY)), "start": list(names(START)), "frame": list(names(FRAME)),
            "memory": list(names(MEMORY)), "cores": list(names(CORES)), "ram": list(names(RAM)),
            "crash_kinds": list(crash.KINDS), "crash_where": list(crash.WHERE), "crash_fixed": list(crash.FIXED_ERRORS),
            "model_pattern": usage_signal.MODEL_PATTERN, "update_outcomes": list(UPDATE_OUTCOMES),
            "update_steps": list(UPDATE_STEPS), "update_actions": list(UPDATE_ACTIONS), "update_modes": list(UPDATE_MODES),
            "tool_servers": list(names(TOOL_SERVERS))}


# ---- local state ------------------------------------------------------------------------------------------------------

def _data(data_dir=None) -> Path:
    if data_dir:
        return Path(data_dir)
    from . import config
    return Path(config.load()["data"]["dir"])


def _state_path(data: Path) -> Path:
    return usage_log.folder(data) / STATE


def load_state(data_dir=None) -> dict:
    try:
        d = json.loads(_state_path(_data(data_dir)).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(data: Path, st: dict) -> None:
    p = _state_path(data)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + f".{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(st, separators=(",", ":"), sort_keys=True), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass


def _once(data: Path, group: str, item: str) -> bool:
    """True the first time `item` is seen in `group` (funnel, features) on this computer."""
    with _lock:
        st = load_state(data)
        seen = st.setdefault(group, [])
        if item in seen:
            return False
        seen.append(item)
        _save_state(data, st)
        return True


# ---- recording --------------------------------------------------------------------------------------------------------

def _num(v, hi=10**9):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        return None
    return int(max(0, min(v, hi)))


def update_code(v) -> int | None:
    """An installer's exit code as an integer within a process exit code's range, else None."""
    if isinstance(v, bool) or not isinstance(v, int) or not UPDATE_CODE_MIN <= v <= UPDATE_CODE_MAX:
        return None
    return v


def _update(item: str, value: str, nums: dict) -> dict | None:
    """An update line: a step or an outcome, its mode, action, versions, exit code and tool servers ended."""
    from . import telemetry
    frm, to = telemetry.app_version(nums.get("from_v")), telemetry.app_version(nums.get("to_v"))
    if item not in UPDATE_STEPS + UPDATE_OUTCOMES or value not in UPDATE_MODES or not to:
        return None
    action = nums.get("action") if nums.get("action") in UPDATE_ACTIONS else "apply"
    out = {"item": item, "value": value, "action": action, "to_v": to}
    if frm:
        out["from_v"] = frm
    elif item in UPDATE_OUTCOMES:                     # an outcome is counted by the way it went: both versions known
        return None
    if item in UPDATE_OUTCOMES:
        code = update_code(nums.get("code"))
        if code is not None:
            out["code"] = code
        n = _num(nums.get("n"), 1000)
        out["n"] = n if n is not None else 0
    return out


def clean(event: str, item=None, value=None, **nums) -> dict | None:
    """The fields of one line, each from its list; None when the event or its item is off the lists."""
    if event not in EVENTS:
        return None
    if event == "update":
        return _update(item if isinstance(item, str) else "", value if isinstance(value, str) else "", nums)
    item = item if isinstance(item, str) else ""
    value = value if isinstance(value, str) else ""
    out: dict = {}
    if event == "screen":
        if item not in SCREENS or _num(nums.get("ms")) is None:
            return None
        out = {"item": item, "ms": _num(nums["ms"])}
    elif event == "panel":
        if item not in PANELS:
            return None
        out = {"item": item}
    elif event == "session":
        if _num(nums.get("ms")) is None:
            return None
        out = {"ms": _num(nums["ms"])}
    elif event == "funnel":
        if item not in FUNNEL:
            return None
        out = {"item": item}
    elif event == "discover":
        if item not in FEATURES:
            return None
        out = {"item": item}
    elif event == "setting":
        keys = settings_keys()
        if item not in keys:
            return None
        out = {"item": item, "value": value if value in keys[item] else "changed"}
    elif event == "start":
        if _num(nums.get("ms")) is None:
            return None
        out = {"ms": _num(nums["ms"])}
        if _num(nums.get("ms2")) is not None:
            out["n"] = _num(nums["ms2"])                 # the delay to the first frame
    elif event == "frames":
        p50, p95 = _num(nums.get("p50")), _num(nums.get("p95"))
        if item not in SCREENS or p50 is None or p95 is None:
            return None
        out = {"item": item, "p50": p50, "p95": p95}
    elif event == "memory":
        if _num(nums.get("mb")) is None:
            return None
        out = {"mb": _num(nums["mb"])}
    elif event == "hw":
        if value not in GPU or _num(nums.get("n")) is None or _num(nums.get("mb")) is None:
            return None
        out = {"value": value, "n": _num(nums["n"]), "mb": _num(nums["mb"], 10**8)}
    elif event == "lang":
        if not LANG_RE.match(item):
            return None
        out = {"item": item}
    elif event == "printer":
        out = {"item": item if item in PRINTERS else "other"}
    elif event == "slicer":
        out = {"item": item if item in SLICERS else "other"}
    elif event == "mcp_client":
        out = {"item": item if item in MCP_CLIENTS else "other"}
    elif event == "module":
        if item not in modules() or value not in RESULTS:
            return None
        out = {"item": item, "value": value}
    elif event == "heard":
        if item not in HEARD:
            return None
        out = {"item": item}
    elif event == "nps":
        n = nums.get("n")
        if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= 10:
            return None
        out = {"n": n}
    return out


def record(event: str, item=None, value=None, data_dir=None, t: float | None = None, **nums) -> bool:
    """One line of the local log; False when it is off the lists or the log is off. Never raises."""
    try:
        f = clean(event, item, value, **nums)
        if f is None:
            return False
        ms = f.pop("ms", 0)
        return usage_log.record("app", name=event, ms=ms, data_dir=_data(data_dir), t=t, **f)
    except Exception:                                # noqa: BLE001
        return False


def funnel(step: str, data_dir=None) -> bool:
    """A first-run step, recorded the first time it is reached on this computer."""
    if step not in FUNNEL or not usage_log.enabled():
        return False
    data = _data(data_dir)
    return _once(data, "funnel", step) and record("funnel", step, data_dir=data)


def discover(feature: str, data_dir=None) -> bool:
    """The first use of a feature on this computer."""
    if feature not in FEATURES or not usage_log.enabled():
        return False
    data = _data(data_dir)
    return _once(data, "features", feature) and record("discover", feature, data_dir=data)


def panel(name: str, data_dir=None) -> bool:
    ok = record("panel", name, data_dir=data_dir)
    if ok:
        discover(name, data_dir)
    return ok


def setting_changed(key: str, value, data_dir=None) -> bool:
    """A setting the person changed: the key; the value only when it is true/false or one of its fixed choices."""
    v = "true" if value is True else "false" if value is False else str(value) if isinstance(value, str) else ""
    return record("setting", key, v, data_dir=data_dir)


def printer_id(machine: str) -> str:
    m = str(machine or "").lower()
    for pid, pat in PRINTER_PATTERNS:
        if re.search(pat, m):
            return pid
    return "other"


def mcp_client_id(name: str) -> str:
    s = str(name or "").strip().lower()
    for cid, pat in MCP_PATTERNS:
        if re.search(pat, s):
            return cid
    return "other"


_mcp_seen: set = set()


def mcp_client(name: str, data_dir=None) -> None:
    """Once per process and client: which MCP client called Form Studio (its product id only)."""
    cid = mcp_client_id(name)
    if cid in _mcp_seen:
        return
    _mcp_seen.add(cid)
    record("mcp_client", cid, data_dir=data_dir)
    discover("mcp", data_dir)


def accepted(data_dir=None) -> int:
    """A design was accepted: counted for the satisfaction question (NPS_AFTER)."""
    data = _data(data_dir)
    with _lock:
        st = load_state(data)
        st["accepted"] = int(st.get("accepted") or 0) + 1
        _save_state(data, st)
        return st["accepted"]


# ---- the machine ------------------------------------------------------------------------------------------------------

class _MemoryStatus(ctypes.Structure):
    """Windows MEMORYSTATUSEX. The structures are declared once, here: one declared inside the function that reads it
    is a new ctypes type on every call, and ctypes keeps each one for good (form/app/qmlfree.py _HeapSummary)."""
    _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                ("a", ctypes.c_ulonglong), ("b", ctypes.c_ulonglong), ("c", ctypes.c_ulonglong),
                ("d", ctypes.c_ulonglong), ("e", ctypes.c_ulonglong), ("f", ctypes.c_ulonglong)]


class _MemoryCounters(ctypes.Structure):
    """Windows PROCESS_MEMORY_COUNTERS."""
    _fields_ = [("cb", ctypes.c_uint32), ("faults", ctypes.c_uint32), ("peak", ctypes.c_size_t),
                ("ws", ctypes.c_size_t), ("a", ctypes.c_size_t), ("b", ctypes.c_size_t),
                ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", ctypes.c_size_t), ("f", ctypes.c_size_t)]


def ram_gb() -> float:
    try:
        if sys.platform == "darwin":
            import subprocess
            r = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=2)
            return int(r.stdout.strip()) / 2**30
        if sys.platform.startswith("linux"):
            with open("/proc/meminfo", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        return int(line.split()[1]) / 2**20
        if sys.platform == "win32":
            m = _MemoryStatus()
            m.l = ctypes.sizeof(_MemoryStatus)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return m.total / 2**30
    except Exception:                                # noqa: BLE001
        pass
    return 0.0


def gpu_class(vendor_id: int = 0, name: str = "", software: bool = False) -> str:
    """apple | nvidia | amd | intel | software | other, from Qt's renderer (its vendor id and device name)."""
    n = str(name or "").lower()
    if software or any(w in n for w in ("llvmpipe", "softpipe", "swiftshader", "warp", "basic render", "software")):
        return "software"
    by_id = {0x106B: "apple", 0x10DE: "nvidia", 0x1002: "amd", 0x1022: "amd", 0x8086: "intel"}
    if vendor_id in by_id:
        return by_id[vendor_id]
    for word, cls in (("apple", "apple"), ("nvidia", "nvidia"), ("geforce", "nvidia"), ("quadro", "nvidia"),
                      ("radeon", "amd"), ("amd", "amd"), ("intel", "intel"), ("iris", "intel")):
        if word in n:
            return cls
    if sys.platform == "darwin" and not n:
        import platform
        if platform.machine().lower() in ("arm64", "aarch64"):
            return "apple"
    return "other"


def hardware(gpu: str, data_dir=None) -> bool:
    """Cores, RAM and GPU vendor class of this computer (as counts here; buckets in the summary). The class is also
    kept in app-state.json, so the next start can pick its performance defaults before a window exists."""
    gpu = gpu if gpu in GPU else "other"
    mb = int(ram_gb() * 1024)
    data = _data(data_dir)
    with _lock:
        st = load_state(data)
        st["hw"] = {"gpu": gpu, "ram": bucket(mb / 1024, RAM)}
        _save_state(data, st)
    return record("hw", value=gpu, n=os.cpu_count() or 0, mb=mb, data_dir=data)


def hardware_class(data_dir=None) -> str:
    """"<gpu>|<ram bucket>" as last seen on this computer, or ""."""
    hw = load_state(data_dir).get("hw") or {}
    return f"{hw['gpu']}|{hw['ram']}" if hw.get("gpu") in GPU and hw.get("ram") in names(RAM) else ""


def local_frame_p95(data_dir=None, screen: str = "work", days: int = 30) -> list[int]:
    """This computer's own frame-time p95s (ms) on a screen over the last `days` days."""
    d = _data(data_dir)
    out = []
    for day in usage_log.days(d)[-days:]:
        for r in usage_log.read_day(d, day):
            if r.get("kind") == "app" and r.get("name") == "frames" and r.get("item") == screen \
                    and isinstance(r.get("p95"), int):
                out.append(r["p95"])
    return out


def language(code: str, data_dir=None) -> bool:
    c = str(code or "").strip().lower()[:2]
    return record("lang", c, data_dir=data_dir) if LANG_RE.match(c) else False


def peak_memory_mb() -> int:
    try:
        if sys.platform == "win32":
            c = _MemoryCounters()
            c.cb = ctypes.sizeof(_MemoryCounters)
            ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(c), c.cb)
            return int(c.peak / 2**20)
        import resource
        r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(r / 2**20) if sys.platform == "darwin" else int(r / 1024)
    except Exception:                                # noqa: BLE001
        return 0


def daily_inventory(cfg, data_dir=None) -> None:
    """Once a day, from the stats thread: the printer and slicer set up (product ids only)."""
    data = _data(data_dir)
    day = usage_log.day_of(time.time())
    with _lock:
        st = load_state(data)
        if st.get("inventory") == day:
            return
        st["inventory"] = day
        _save_state(data, st)
    p = (cfg or {}).get("printer") or {}
    if p.get("machine"):
        record("printer", printer_id(p.get("machine")), data_dir=data)
    if p.get("slicer"):
        s = str(p.get("slicer")).lower()
        record("slicer", s if s in SLICERS else "other", data_dir=data)


class Frames:
    """Frame intervals while the window draws (its frameSwapped), per screen; idle gaps (over 1 s) are not frames."""

    def __init__(self):
        self.last = 0.0
        self.by: dict[str, list] = {}

    def swapped(self) -> None:
        now = time.perf_counter()
        if self.last and now - self.last < 1.0:
            lst = self.by.setdefault(CURRENT["screen"] or "home", [])
            if len(lst) < 200_000:
                lst.append((now - self.last) * 1000)
        self.last = now

    def flush(self, data_dir=None) -> None:
        by, self.by = self.by, {}
        for screen, ms in by.items():
            if screen in SCREENS and len(ms) >= 30:
                s = sorted(ms)
                record("frames", screen, p50=s[len(s) // 2], p95=s[min(len(s) - 1, int(len(s) * 0.95))],
                       data_dir=data_dir)


# ---- the summary (telemetry.summarise) --------------------------------------------------------------------------------

APP_FIELDS = ("screens", "panels", "session_length", "sessions", "funnel", "discovered", "settings_changed", "start",
              "frames", "memory", "hardware", "lang", "printers", "slicers", "mcp_clients", "modules", "updates")
FEEDBACK_FIELDS = ("heard_from", "nps")


def _inc(d: dict, *path, by: int = 1) -> None:
    for k in path[:-1]:
        d = d.setdefault(k, {})
    d[path[-1]] = d.get(path[-1], 0) + by


def summarise(rows: list[dict]) -> dict:
    """A day's "app" lines as counts and buckets over the fixed lists (each re-checked here)."""
    out: dict = {f: {} for f in APP_FIELDS + FEEDBACK_FIELDS}
    sessions = 0
    keys = None
    mods = None
    for r in rows:
        if r.get("kind") != "app":
            continue
        ev, item, value = r.get("name"), r.get("item"), r.get("value")
        ms = r.get("ms") if isinstance(r.get("ms"), int) else None
        n = r.get("n") if isinstance(r.get("n"), int) else None
        if ev == "screen" and item in SCREENS and ms is not None:
            _inc(out["screens"], item, bucket(ms, VISIT))
        elif ev == "panel" and item in PANELS:
            _inc(out["panels"], item)
        elif ev == "session" and ms is not None:
            sessions += 1
            _inc(out["session_length"], bucket(ms, SESSION))
        elif ev == "funnel" and item in FUNNEL:
            _inc(out["funnel"], item)
        elif ev == "discover" and item in FEATURES:
            _inc(out["discovered"], item)
        elif ev == "setting":
            keys = keys if keys is not None else settings_keys()
            if item in keys:
                _inc(out["settings_changed"], item, value if value in keys[item] else "changed")
        elif ev == "start" and ms is not None:
            _inc(out["start"], "start", bucket(ms, START))
            if n is not None:
                _inc(out["start"], "first_frame", bucket(n, START))
        elif ev == "frames" and item in SCREENS and isinstance(r.get("p50"), int) and isinstance(r.get("p95"), int):
            _inc(out["frames"], item, "p50", bucket(r["p50"], FRAME))
            _inc(out["frames"], item, "p95", bucket(r["p95"], FRAME))
        elif ev == "memory" and isinstance(r.get("mb"), int):
            _inc(out["memory"], bucket(r["mb"], MEMORY))
        elif ev == "hw" and value in GPU and n is not None and isinstance(r.get("mb"), int):
            out["hardware"] = {"cores": bucket(n, CORES), "ram": bucket(r["mb"] / 1024, RAM), "gpu": value}
        elif ev == "lang" and isinstance(item, str) and LANG_RE.match(item):
            out["lang"] = {item: 1}
        elif ev == "printer" and item in PRINTERS:
            _inc(out["printers"], item)
        elif ev == "slicer" and item in SLICERS:
            _inc(out["slicers"], item)
        elif ev == "mcp_client" and item in MCP_CLIENTS:
            _inc(out["mcp_clients"], item)
        elif ev == "module" and value in RESULTS:
            mods = mods if mods is not None else modules()
            if item in mods:
                _inc(out["modules"], item, value)
        elif ev == "heard" and item in HEARD:
            out["heard_from"] = {item: 1}
        elif ev == "nps" and n is not None and 0 <= n <= 10:
            _inc(out["nps"], "0-6" if n <= 6 else "7-8" if n <= 8 else "9-10")
        elif ev == "update":
            _summarise_update(out["updates"], r)
    if sessions:
        out["sessions"] = {bucket(sessions, PER_DAY): 1}
    return out


def _summarise_update(out: dict, r: dict) -> None:
    """One update line into the day's "updates" (each part re-checked against its list here):
        results       {"<action>|<mode>|<from>|<to>": {outcome: n}}
        codes         {"<action>|<mode>|<from>|<to>": {"<installer exit code>": n}}   (outcomes other than ok)
        tool_servers  {"<action>|<mode>|<from>|<to>": {bucket: n}}   agents' tool servers ended for it
        steps         {"<to>": {offered | downloaded | started: n}}"""
    item, mode, action = r.get("item"), r.get("value"), r.get("action")
    to, frm = r.get("to_v"), r.get("from_v")
    if mode not in UPDATE_MODES or action not in UPDATE_ACTIONS or not (isinstance(to, str) and VERSION_RE.match(to)):
        return
    for k in ("results", "codes", "tool_servers", "steps"):
        out.setdefault(k, {})
    if item in UPDATE_STEPS:
        _inc(out["steps"], to, item)
    elif item in UPDATE_OUTCOMES and isinstance(frm, str) and VERSION_RE.match(frm):
        key = f"{action}|{mode}|{frm}|{to}"
        _inc(out["results"], key, item)
        code = update_code(r.get("code"))
        if code is not None and item != "ok":
            _inc(out["codes"], key, str(code))
        n = r.get("n") if isinstance(r.get("n"), int) and not isinstance(r.get("n"), bool) and r["n"] >= 0 else 0
        _inc(out["tool_servers"], key, bucket(n, TOOL_SERVERS))


def update_step(step: str, to: str, mode: str, frm: str = "", action: str = "apply", data_dir=None) -> bool:
    """An in-app update reached a step (UPDATE_STEPS). "offered" is counted once per version on this computer."""
    try:
        if step not in UPDATE_STEPS:
            return False
        if step == "offered":
            from . import telemetry
            v = telemetry.app_version(to)
            if not v or not usage_log.enabled() or not _once(_data(data_dir), "update_offered", v):
                return False
        return record("update", step, mode, data_dir=data_dir, from_v=frm, to_v=to, action=action)
    except Exception:                                # noqa: BLE001 - statistics never get in an update's way
        return False


def update_outcome(outcome: str, mode: str, frm: str, to: str, action: str = "apply", code=None, tool_servers: int = 0,
                   data_dir=None) -> bool:
    """How an in-app update ended (UPDATE_OUTCOMES), recorded once by the start that read the helper's log."""
    return record("update", outcome, mode, data_dir=data_dir, from_v=frm, to_v=to, action=action, code=code,
                  n=tool_servers)


# ---- the two questions (E16) ------------------------------------------------------------------------------------------

def questions(cfg, now: float | None = None) -> dict:
    """Which optional question the app may ask now: "heard" once after a yes, "nps" after NPS_AFTER accepted designs
    and at most once every NPS_EVERY_DAYS days. Never when the person does not share: an answer would not be kept."""
    from . import telemetry
    data = telemetry.data_dir(cfg)
    st = load_state(data)
    out = {"heard": False, "nps": False}
    if not telemetry.sharing(cfg) or "design_use" not in telemetry.consented(cfg):
        return out
    out["heard"] = not st.get("heard_asked")
    last = float(st.get("nps_asked") or 0)
    t = now if now is not None else time.time()
    out["nps"] = int(st.get("accepted") or 0) >= NPS_AFTER and t - last >= NPS_EVERY_DAYS * 86400 and not out["heard"]
    return out


def answer(cfg, which: str, value, now: float | None = None) -> dict:
    """The person answered (or skipped: value None). Kept only when the person shares; either way not asked again
    (the satisfaction question again after NPS_EVERY_DAYS days)."""
    from . import telemetry
    data = telemetry.data_dir(cfg)
    if which not in ("heard", "nps"):
        return {"ok": False}
    with _lock:
        st = load_state(data)
        st["heard_asked" if which == "heard" else "nps_asked"] = now if now is not None else time.time()
        _save_state(data, st)
    kept = False
    if value is not None and telemetry.sharing(cfg):
        if which == "heard":
            kept = record("heard", value if isinstance(value, str) else "", data_dir=data, t=now)
        elif isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 10:
            kept = record("nps", n=value, data_dir=data, t=now)
    return {"ok": True, "kept": kept, **questions(cfg, now)}
