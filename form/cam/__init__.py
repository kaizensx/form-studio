"""CAM for a 3-axis mill or router, with a stock simulation that measures what the program would do.

    from form import cam
    plan = cam.plan(st, p, {"tools": ["6mm-flat"], "material": "aluminum"})   # operations, moves, speeds and feeds
    out  = cam.post(st, p, "grbl")              # the G-code, read back, re-simulated from the file, measured
    sim  = cam.simulate(st, p)                  # the same measurement again (cached while nothing changed)

What a plan is. For each setup (a tool direction; the fewest come from Wave E's access analysis, form/dfm): the
stock, the work zero, and the operations in order: facing, spotting, drilling and helical boring, adaptive clearing, 2.5D
finishing of floors and walls, 3D finishing (parallel and waterline), chamfering and the outline with tabs. Each
operation names its tool and its speed and feed with where each number came from (form/cam/feeds.py).

The blank. Unless the person states it, the blank is a sawn piece larger than the part by the stock table's margin a
side (cnc.margin_mm in form/costing/rates.toml), and the outline is machined: a plate is never left with sawn sides.
A blank already cut to the part's size is planned only when asked (stock={"margin_xy": 0} or a size equal to the
part's). Wide faces are faced with a face mill (the tools given, else one from the library, said and `assumed`).

What the simulation is. The posted file is parsed back as its controller would read it (form/cam/posts.py), its
motion is run on a height-field stock with the tool's real shape (form/cam/sim.py), and the result is measured
against the design's solid: gouge (exact distance of the part's surface into the cutter), leftover (volume and
places), rapids through stock, shank and holder collisions, and the cycle time under the machine's stated limits.
The simulation is the proof and every result says `simulated`. Nothing here talks to a machine.

Release. A program enters a release only when it was asked to (`include`), its simulation is current (the same
geometry, tools, options and post as the head revision), it shows no gouge and no collision, none of its tools,
speeds or feeds is `assumed`, and a person approves. It is labelled "simulated, not proven on a machine" until a
physical result is recorded for that program (`record_physical_result`, kind "machined").

Files, under the project's artifacts/cam/: plan-<key>.json, <name>-<setup>.<ext> (the program),
sim-<key>.json, view-<key>.json (format "form-cam-view/1", what the viewport draws) and target-<key>.npz.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import time

import numpy as np

from . import feeds, motion, posts as post_mod, tools as tools_mod

VERSION = 4              # 3: workholding (the part turned over and faced, no tabs), drill and chamfer feeds sourced;
                         # 4: an oversize blank by default (the outline machined), face mills, edge-break jaw clearance
VIEW_FORMAT = "form-cam-view/1"
LABEL = post_mod.LABEL
PROVEN = "proven on a machine: a physical result is recorded"
OP_COLOURS = {"face": "#8fb8de", "adaptive": "#e9b860", "finish": "#7bd389", "contour": "#c792ea", "spot": "#f06292", "drill": "#ff8a65",
              "bore": "#ffb74d", "chamfer": "#4dd0e1", "raster": "#81c784", "waterline": "#64b5f6", "rapid": "#8a8f98"}
SETUP_UPS = {"+z": (0, 0, 1), "-z": (0, 0, -1), "+x": (1, 0, 0), "-x": (-1, 0, 0), "+y": (0, 1, 0), "-y": (0, -1, 0)}


def _err(msg, hint="", status=400, **kw):
    from ..studio import StudioError
    return StudioError(msg, hint, status=status, **kw)


def plain(o):
    """The value with every numpy scalar and array turned into its Python equivalent, tuples into lists: what
    json.dumps and the MCP layer can write. Plans, simulations and views pass through it before they are stored or
    returned, so a comparison of numpy floats (a numpy bool) can never reach a file or a tool result."""
    if isinstance(o, dict):
        return {str(k) if isinstance(k, np.generic) else k: plain(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [plain(v) for v in o]
    if isinstance(o, np.ndarray):
        return plain(o.tolist())
    if isinstance(o, np.generic):
        return o.item()
    return o


def H(*a) -> str:
    return hashlib.sha256(json.dumps(a, sort_keys=True, default=str).encode()).hexdigest()[:16]


# ---- frames ------------------------------------------------------------------------------------------------------

def frame_for(up) -> np.ndarray:
    """Rows are the setup's X, Y and Z (the tool axis, pointing out of the part) in the design's frame."""
    u = np.asarray(up, float)
    u = u / (np.linalg.norm(u) or 1.0)
    named = {(0, 0, 1): ((1, 0, 0), (0, 1, 0)), (0, 0, -1): ((1, 0, 0), (0, -1, 0)), (1, 0, 0): ((0, 1, 0), (0, 0, 1)),
             (-1, 0, 0): ((0, -1, 0), (0, 0, 1)), (0, 1, 0): ((-1, 0, 0), (0, 0, 1)), (0, -1, 0): ((1, 0, 0), (0, 0, 1))}
    k = tuple(int(round(v)) for v in u)
    if k in named and np.allclose(u, k, atol=1e-9):
        x, y = named[k]
        return np.array([x, y, k], float)
    from ..dfm import geom
    x, y = geom.basis(u)
    if np.dot(np.cross(x, y), u) < 0:
        y = -y
    return np.array([x, y, u], float)


def _up(v):
    if isinstance(v, str):
        k = v.strip().lower().replace("−", "-").replace("setup", "").replace(" ", "")
        if k in SETUP_UPS:
            return SETUP_UPS[k]
        try:
            return tuple(float(x) for x in k.replace("[", "").replace("]", "").split(","))
        except ValueError:
            raise _err(f"Unknown setup “{v}”.", "A setup is +Z, −Z, +X, −X, +Y, −Y or a direction x,y,z.")
    return tuple(float(x) for x in v)


def _setup_name(up) -> str:
    for k, v in SETUP_UPS.items():
        if np.allclose(up, v, atol=1e-9):
            return k.upper().replace("-", "−")
    return "dir " + ",".join(f"{x:g}" for x in np.round(up, 4))


# ---- options -----------------------------------------------------------------------------------------------------

OPTION_KEYS = ("tools", "material", "origin", "zero", "cell", "sim_cell", "tolerance", "leftover_tolerance",
               "clearance", "through", "scallop", "chamfer", "machine", "stock", "setups", "ops", "feeds", "cutout",
               "tabs", "coolant", "workholding", "face_mill", "spot")
COOLANTS = ("auto", "flood", "mist", "off")
FLOOD_MATERIALS = ("alumin", "steel", "stainless", "titanium", "copper", "inconel", "nickel")
STOCK_KEYS = ("margin_xy", "margin_top", "margin_bottom", "size")
# How the part is held. flip: two setups, the features from the top, then turned over and its underside faced to
# thickness, held by its own sides in the vise (no tabs, nothing cut below the blank); one: a single setup, the outline
# cut through with tabs where it is cut free, on parallels or a spoilboard (tabs is the same); auto: flip on a
# machining centre when the part has straight sides to hold and the blank is thicker than it, else one.
WORKHOLDINGS = ("auto", "flip", "one", "tabs")
GRIP_MM = 3.0            # the least a vise jaw holds (a rule of thumb, stated in every plan that uses it)
JAW_CLEAR_MM = 1.0       # between the deepest cut over a jaw and the jaw's top (rule of thumb)
EDGE_CLEAR_MM = 3.0      # the same under an edge break (a chamfer mill's cone and the burr it throws over the jaw)
FACE_MM = 1.0            # faced off a flipped part's underside at least (rule of thumb)
FEED_KEYS = ("rpm", "feed", "plunge")
OP_COMMON = ("op", "tool", "feeds")
OP_KEYS = {"face": ("z", "stepover", "stepdown"),
           "adaptive": ("stepover", "stepdown", "radial_allowance", "axial_allowance", "levels"),
           "finish": ("stepover", "levels"),
           "contour": ("stepdown", "tabs", "tab_width", "tab_height", "clear_outside"),
           "spot": ("holes",),
           "drill": ("holes", "match", "peck_over", "z", "peck"),
           "bore": ("holes",),
           "chamfer": ("width", "offset", "levels"),
           "raster": ("stepover", "scallop", "step", "region", "all", "direction", "floor", "chord"),
           "waterline": ("stepdown", "region", "min_slope", "all", "top", "bottom")}
ZEROS = ("top", "bottom")
ORIGINS = ("corner", "center", "centre")


def clean(options: dict | None) -> dict:
    """The options a plan is keyed by: what was given, in a fixed form. Read strictly: a key, an operation
    parameter, a stock, machine or feeds field this planner does not know is refused and named (form/strict.py),
    never dropped, so a number the agent states is the number the plan uses."""
    from ..strict import strict_choice, strict_keys
    o = {k: v for k, v in strict_keys(options, OPTION_KEYS, "cam options").items() if v not in (None, "", [], {})}
    out: dict = {}
    if "tools" in o:
        t = o["tools"]
        out["tools"] = [t] if isinstance(t, (str, dict)) else list(t)
        from .tools import library
        library(out["tools"])                         # every tool read here, at once: a name or key it does not know
    for k in ("material", "origin", "zero"):
        if k in o:
            out[k] = str(o[k]).strip().lower()
    if "zero" in out:
        strict_choice(out["zero"], ZEROS, "cam options zero (Z0 at the stock's top or its underside)")
    if "origin" in out:
        strict_choice(out["origin"], ORIGINS, "cam options origin (X0 Y0 at the stock's front-left corner or centre)")
    for k in ("cell", "sim_cell", "tolerance", "leftover_tolerance", "clearance", "through", "scallop", "chamfer"):
        if k in o:
            out[k] = float(o[k])
    if "machine" in o:
        out["machine"] = motion.machine_spec(o["machine"])
    if "stock" in o:
        s = strict_keys(o["stock"], STOCK_KEYS, "cam options stock")
        out["stock"] = {k: ([float(x) for x in v] if isinstance(v, (list, tuple)) else float(v)) for k, v in s.items()}
    if "setups" in o:
        s = o["setups"]
        out["setups"] = "auto" if s == "auto" else [list(_up(x)) for x in ([s] if isinstance(s, str) else s)]
    if "ops" in o and o["ops"] != "auto":
        ops = []
        for i, x in enumerate(o["ops"]):
            x = {"op": x} if isinstance(x, str) else dict(x)
            kind = strict_choice(x.get("op"), list(OP_KEYS), f"cam options ops[{i}].op")
            strict_keys(x, OP_COMMON + OP_KEYS[kind], f"cam options ops[{i}] ({kind})")
            if "feeds" in x:
                x["feeds"] = strict_keys(x["feeds"], FEED_KEYS, f"cam options ops[{i}].feeds")
            ops.append(x)
        out["ops"] = ops
    if "feeds" in o:
        fd = o["feeds"]
        if not isinstance(fd, dict):
            raise _err("cam options feeds is {tool_id or operation: {rpm, feed, plunge}}.")
        out["feeds"] = {str(k): strict_keys(v, FEED_KEYS, f"cam options feeds[{k!r}]") for k, v in fd.items()}
    for k in ("cutout", "tabs"):
        if k in o:
            out[k] = o[k]
    if "spot" in o:                                   # spot the drilled holes first (default) or not
        sp = o["spot"]
        out["spot"] = sp if isinstance(sp, bool) else str(sp).strip().lower() not in ("false", "off", "no", "0")
    if "coolant" in o:
        out["coolant"] = strict_choice(str(o["coolant"]).strip().lower(), COOLANTS, "cam options coolant")
    if "face_mill" in o:
        fmv = o["face_mill"]
        if isinstance(fmv, str):
            fmv = strict_choice(fmv.strip().lower(), ("auto", "off"), "cam options face_mill (auto: a library face mill "
                                "for a wide blank when no face mill is among the tools; off: face with the end mill)")
        out["face_mill"] = "off" if fmv in (False, "off") else "auto"
    if "workholding" in o:
        out["workholding"] = strict_choice(str(o["workholding"]).strip().lower(), WORKHOLDINGS,
                                           "cam options workholding (auto, flip: two setups with the underside faced, "
                                           "one or tabs: a single setup)")
        if out["workholding"] == "tabs":
            out["workholding"] = "one"
    return out


def coolant_for(o: dict) -> tuple[str | None, str]:
    """The coolant a plan turns on (flood, mist or None) and why: as given, or flood for a metal that is cut wet
    (aluminium sticks to a dry cutter; steels and stainless need the heat taken away), none for plastics, wood,
    brass and cast iron, which are cut dry or with air."""
    c = o.get("coolant", "auto")
    if c in ("flood", "mist"):
        return c, "as given"
    if c == "off":
        return None, "off, as given"
    m = feeds.material(o.get("material")) if o.get("material") else None
    name = ((m or {}).get("id") or o.get("material") or "").lower()
    if any(k in name for k in FLOOD_MATERIALS):
        return "flood", f"flood for {name} (M8; coolant=off or mist to change it)"
    return None, "no coolant for " + (name or "a material not stated") + " (coolant=flood or mist to add it)"


# ---- the plan (plain numpy: no kernel, no Studio) ------------------------------------------------------------------

def blank_margin() -> tuple[float, str]:
    """The margin a side of a sawn blank over the part's outline: the stock table's (cnc.margin_mm, the same number
    the cost of the stock is computed with) and how it is known."""
    try:
        from ..costing import rates as _rates
        r = _rates.table()["rates_by_id"]["cnc.margin_mm"]
        return float(r["value"]), ("assumed" if r.get("assumed") else "sourced") + ": cnc.margin_mm, the stock table"
    except Exception:                                  # noqa: BLE001 - the cost table missing: the same number, said
        return 3.0, "assumed"


def with_blank(o: dict) -> tuple[dict, str | None]:
    """The options with the blank a shop would saw when the person did not state one: the part's outline plus the
    stock table's margin a side, so the outline is machined, never left as sawn sides. A stated size or margin_xy
    (0 for a blank already cut to the part's size) is kept as given. Returns (options, the note saying what was
    assumed) ; the note is None when nothing was."""
    st = dict(o.get("stock") or {})
    if "size" in st or "margin_xy" in st:
        return o, None
    m, how = blank_margin()
    st["margin_xy"] = m
    return {**o, "stock": st}, (f"stock: a sawn blank {m:g} mm a side over the part's outline ({how}), and the outline "
                                "is machined; stock={\"margin_xy\": 0} plans a blank already cut to the part's size")


def _stock_box(lo, hi, spec: dict | None, flip: bool = False) -> tuple[list, list]:
    """The blank in a setup's frame: [x0, x1, y0, y1, z bottom, z top] and notes. flip: the blank's extra thickness
    is split, a little on top (faced first) and the rest under the part (faced off when it is turned over)."""
    s = spec or {}
    notes = []
    mxy = float(s.get("margin_xy", 0.0))
    mt = s.get("margin_top")
    mb = float(s.get("margin_bottom") or 0.0)
    if mt is None and "size" not in s:
        mt = 1.0
        notes.append("stock: the part's bounding box with 1 mm on top"
                     + (f" and {mb:g} mm under it" if mb else "") + " (assumed; state the blank with stock={...})")
    if "size" in s:
        sx, sy, sz = (float(v) for v in s["size"])
        cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
        if sx < hi[0] - lo[0] - 1e-6 or sy < hi[1] - lo[1] - 1e-6 or sz < hi[2] - lo[2] - 1e-6:
            raise _err("The stock is smaller than the part in this setup.",
                       f"The part needs {hi[0] - lo[0]:.2f} × {hi[1] - lo[1]:.2f} × {hi[2] - lo[2]:.2f} mm.")
        extra = sz - (hi[2] - lo[2])
        if flip:
            if "margin_bottom" in s:
                mb = min(mb, extra)
            elif s.get("margin_top") is not None:
                mb = max(0.0, extra - float(s["margin_top"]))
            else:
                mb = max(0.0, extra - min(1.0, extra / 2))
        else:
            mb = min(mb, extra)
        return [cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2, lo[2] - mb, lo[2] - mb + sz], notes
    mt = float(mt or 0.0)
    return [lo[0] - mxy, hi[0] + mxy, lo[1] - mxy, hi[1] + mxy, lo[2] - mb, hi[2] + mt], notes


def _cuts_free(o: dict, lo, hi) -> bool:
    """The blank is larger than the part across: its outline is cut free (a contour)."""
    st = o.get("stock") or {}
    if float(st.get("margin_xy", 0) or 0) > 1e-9:
        return True
    if "size" in st:
        return float(st["size"][0]) > hi[0] - lo[0] + 1e-6 or float(st["size"][1]) > hi[1] - lo[1] + 1e-6
    return False


def _skin_needed(tools: list, through: float, cut_free: bool) -> tuple[float, str]:
    """How much blank a part that will be turned over needs under it, and why: the facing allowance, a drill's
    point and overshoot, and, when the outline is cut round it, a vise's grip under the slot."""
    need, why = FACE_MM, [f"{FACE_MM:g} mm to face"]
    drills = [t for t in tools if t.kind == "drill"]
    if drills:
        d = max(t.cone_h for t in drills) + through + 0.5
        if d > need:
            need, why = d, why + [f"{d:.2f} mm for the drill's point and {through:g} mm overshoot, 0.5 mm spare"]
    if cut_free:
        g = through + JAW_CLEAR_MM + GRIP_MM
        if g >= need:
            need = g
            why.append(f"{g:g} mm for the vise to grip {GRIP_MM:g} mm under the outline's {through:g} mm overshoot "
                       f"with {JAW_CLEAR_MM:g} mm clear")
    return round(math.ceil(need * 2 - 1e-9) / 2, 2), "; ".join(why)


def side_contact(ts) -> dict:
    """How tall the part's straight sides are, per axis: {"x": mm, "y": mm}, the lower of the two opposite faces on
    the bounding box (what a vise jaw closing along that axis would hold when the part is turned over)."""
    out = {}
    P = np.asarray(ts, float).reshape(-1, 3, 3)
    for a, name in ((0, "x"), (1, "y")):
        lo, hi = float(P[..., a].min()), float(P[..., a].max())
        h = []
        for v in (lo, hi):
            m = (np.abs(P[..., a] - v) <= 0.05).all(axis=1)
            h.append(float(P[m][..., 2].max() - P[m][..., 2].min()) if m.any() else 0.0)
        out[name] = min(h)
    return out


def workholding(o: dict, mach: dict, ts) -> tuple[str, str]:
    """How the part is held, and why: "flip" (two setups, the underside faced off a thicker blank) or "one"."""
    given = o.get("workholding", "auto")
    if given in ("flip", "one"):
        return given, "as given"
    if mach.get("kind") == "router":
        return "one", "a router holds its stock on the spoilboard: one setup, the outline cut through with tabs"
    st = o.get("stock") or {}
    P = np.asarray(ts, float).reshape(-1, 3)
    h = float(P[:, 2].max() - P[:, 2].min())
    if "size" in st and float(st["size"][2]) <= h + 1e-6:
        return "one", "the blank is the part's own thickness: there is no skin under it to face off"
    sides = side_contact(ts)
    best = max(sides.values())
    if best < GRIP_MM + JAW_CLEAR_MM:
        return "one", (f"the part has {best:.1f} mm of straight side, under the {GRIP_MM + JAW_CLEAR_MM:g} mm a vise "
                       "needs to hold it turned over: one setup (soft jaws cut to its shape would allow a second)")
    return "flip", (f"a machining centre: the part is cut from the top, then turned over, held by its own sides "
                    f"({best:.1f} mm of straight wall) and its underside faced to thickness; no tabs, nothing cut "
                    "below the blank (workholding=\"one\" keeps a single setup with tabs)")


def _jaw_room(events, tools: dict, box, bottom: float) -> dict:
    """How deep a vise may hold this setup's blank on each axis: the room under the lowest cut where the tool hangs
    over the blank's side, less JAW_CLEAR_MM (EDGE_CLEAR_MM under an edge break: a chamfer mill's cone running along
    a gripped edge, and the burr it throws). {"x": mm, "y": mm, "edge": {"x": z of the lowest edge break over that
    side, ...}} (the edge entries only where a chamfer runs over the side)."""
    segs = motion.flatten([tuple(e) for e in events])
    room = {"x": box[5] - bottom, "y": box[5] - bottom, "edge": {}}
    if not len(segs["a"]):
        return room
    feed = segs["kind"] == motion.FEED
    nums = segs["tool"][feed]
    r = np.array([tools[int(n)].r if int(n) in tools else 0.0 for n in nums])
    edge = np.array([int(n) in tools and tools[int(n)].kind == "chamfer" for n in nums], bool)
    clear = np.where(edge, EDGE_CLEAR_MM, JAW_CLEAR_MM)
    for P in (segs["a"][feed], segs["b"][feed]):
        for a, name in ((0, "x"), (1, "y")):
            over = (P[:, a] - r < box[2 * a] + 0.5) | (P[:, a] + r > box[2 * a + 1] - 0.5)
            if over.any():
                room[name] = min(room[name], float((P[over, 2] - clear[over]).min()) - bottom)
                if (over & edge).any():
                    z = float(P[over & edge, 2].min())
                    room["edge"][name] = min(room["edge"].get(name, z), z)
    return room


def holding_text(setup: dict, wh: str, mach: dict, flipped: bool, room: dict) -> dict:
    """What holds the part in this setup and where: {"how", "text", "grip_mm", "axis", "below_mm"}."""
    box, sz = setup["stock"]["box"], setup["stock"]["size"]
    lowest = setup.get("_lowest")
    below = max(0.0, box[4] - lowest) if lowest is not None else 0.0
    # the jaws close across the shorter side unless only the longer one leaves room to hold
    order = sorted(("x", "y"), key=lambda k: sz[0 if k == "x" else 1])
    ax = next((k for k in order if room[k] >= GRIP_MM), order[0])
    span = sz[0 if ax == "x" else 1]
    grip = max(0.0, room[ax])
    faces = "X" if ax == "x" else "Y"
    if mach.get("kind") == "router" and not flipped:
        text = ("on the spoilboard, held by screws or clamps outside the outline" +
                (f"; the cuts go {below:.2f} mm into the spoilboard" if below > 1e-6 else ""))
        return {"how": "spoilboard", "text": text, "below_mm": round(below, 3)}
    if flipped:
        text = (f"turned over ({setup['name']} up), held in the vise by the part's finished {faces} sides "
                f"({span:g} mm across) in soft jaws or with jaw pads, at most {grip:.1f} mm deep; the machined face "
                "rests on parallels under solid areas")
        if grip < GRIP_MM:
            text += (f". Only {grip:.1f} mm of side to hold: under the {GRIP_MM:g} mm a vise jaw needs (rule of thumb): "
                     "soft jaws cut to the part's shape, or a fixture")
        return {"how": "vise", "text": text, "axis": ax, "grip_mm": round(grip, 2), "below_mm": round(below, 3)}
    if grip < GRIP_MM:
        edge_tight = bool(room.get("edge")) and min(room["edge"].values()) - box[4] - EDGE_CLEAR_MM < GRIP_MM
        # the cuts leave no side for a jaw: the blank is clamped down onto a sacrificial plate instead
        text = (f"clamped down onto a sacrificial plate (toe clamps or screws outside the outline, in the blank's "
                f"margin): a vise would have {grip:.1f} mm of side to hold, under the {GRIP_MM:g} mm it needs (rule of "
                "thumb)")
        if edge_tight:
            text += (f"; the chamfer along the top edge leaves no {GRIP_MM:g} mm of side under it with {EDGE_CLEAR_MM:g} mm "
                     "clear: a thicker or oversize blank (the outline machined) gives the jaws room under it")
        if below > 1e-6:
            text += f"; the outline and holes are cut {below:.2f} mm into the plate"
        return {"how": "fixture plate", "text": text, "grip_mm": round(grip, 2), "below_mm": round(below, 3)}
    text = (f"in the vise by the blank's {faces} sides ({span:g} mm across) on parallels, at most {grip:.1f} mm "
            f"deep (the jaw tops below Z{box[4] + grip:.2f}: every cut over the sides stays {JAW_CLEAR_MM:g} mm above)")
    ez = (room.get("edge") or {}).get(ax)
    if ez is not None:
        text += (f"; the chamfer along the gripped sides is cut down to Z{ez:.2f}, {ez - (box[4] + grip):.1f} mm over the "
                 f"jaw tops (at least {EDGE_CLEAR_MM:g} mm is kept under an edge break)")
    if below > 1e-6:
        text += (f"; the holes are cut {below:.2f} mm through the blank's underside: set the parallels clear of them, "
                 "or put a sacrificial plate under the blank")
    return {"how": "vise", "text": text, "axis": ax, "grip_mm": round(grip, 2), "below_mm": round(below, 3),
            **({"edge_z": round(ez, 4)} if ez is not None else {})}


def auto_ops(job, tools: list, opts: dict, flip: str = "") -> list:
    """The operations for a part nobody planned by hand: what the part's shape calls for, with the tools given.
    flip: "first" (a setup whose part is turned over later: the outline is cut to the skin under it, no tabs, the
    blank round it cleared) or "back" (the turned-over setup: its underside faced, and what only this side reaches)."""
    from . import paths
    flats = sorted([t for t in tools if t.kind in ("flat", "bull")], key=lambda t: -t.d)
    balls = sorted([t for t in tools if t.kind == "ball"], key=lambda t: -t.d)
    drills = [t for t in tools if t.kind == "drill"]
    chamf = [t for t in tools if t.kind == "chamfer"]
    ops = []
    if not flats:
        raise _err("A plan needs a flat or bull-nose end mill.", "Give tools, for example [\"6mm-flat\"].")
    rough = flats[0]
    faces = sorted([t for t in tools if t.kind == "face"], key=lambda t: -t.d)
    if job.zt > job.part_top + 1e-6:
        ops.append({"op": "face", "tool": (faces[0] if faces else rough).id})
    if flip == "back":
        # everything this side sees is the flat underside (and holes the first setup took through): facing it is the
        # whole job. Anything else (a pocket or chamfer on the underside) is planned below like any setup's
        flat = job.inside & np.isfinite(job.T)
        if not flat.any() or float(np.ptp(job.T[flat])) <= 1e-3:
            return ops
    holes = paths.vertical_holes(job)
    drilled = set()
    drill_ops, to_spot = [], []
    for t in drills:
        mine = [h for h in holes if abs(h["d"] - t.d) <= 0.011]
        if mine:
            drill_ops.append({"op": "drill", "tool": t.id})
            drilled |= {(h["x"], h["y"]) for h in mine}
            to_spot += mine
    if drill_ops:
        # a spot before the drill, when the tools hold one (a pointed chamfer mill or a spot drill): spot=False skips it
        spotter = next((t for t in sorted(tools, key=lambda t: (t.kind != "drill", -t.d))
                        if paths.spot_tool_ok(t) and t.id not in {o["tool"] for o in drill_ops}), None)
        if opts.get("spot", True) is False:
            pass
        elif spotter is not None:
            ops.append({"op": "spot", "tool": spotter.id, "holes": to_spot})
        else:
            job.notes.append("holes are drilled without a spot first: no spot drill or pointed chamfer mill among the "
                             "tools (add \"6mm-chamfer-90\" to spot them; spot=false says none is wanted)")
        ops += drill_ops
    for t in flats:
        mine = [h for h in holes if (h["x"], h["y"]) not in drilled and t.d * 1.05 <= h["d"] <= t.d * 1.9]
        if mine:
            ops.append({"op": "bore", "tool": t.id, "holes": mine})
            drilled |= {(h["x"], h["y"]) for h in mine}
    small = [h for h in holes if (h["x"], h["y"]) not in drilled and h["d"] < flats[-1].d * 1.05]
    for h in small:
        job.notes.append(f"hole Ø{h['d']:g} mm at ({h['x']:.2f}, {h['y']:.2f}): no drill of that size and no cutter "
                         "small enough among the tools; it is left, and the simulation reports it as leftover")
    ops.append({"op": "adaptive", "tool": rough.id})
    for t in flats:
        ops.append({"op": "finish", "tool": t.id})
    mask, slope = paths.freeform(job)
    modelled = [(t, paths.modelled_chamfers(job, t)) for t in chamf]
    fit = next(((t, m) for t, m in modelled if m), None)
    if fit:
        # the chamfer mill takes the design's chamfers: they are not freeform for a ball
        cot = 1.0 / math.tan(fit[0].half_angle)
        for top, bot, _a in fit[1]:
            mask &= ~((job.T >= bot - job.c) & (job.T <= top + job.c) & (np.abs(slope - cot) < 0.35 * cot))
    if float(mask.sum()) * job.c ** 2 >= 1.0:
        if balls:
            ops.append({"op": "raster", "tool": balls[0].id, **({"scallop": opts["scallop"]} if "scallop" in opts else {})})
            if float((mask & (slope >= 1.5)).sum()) * job.c ** 2 >= 4.0:
                ops.append({"op": "waterline", "tool": balls[0].id, "min_slope": 1.5})
        else:
            job.notes.append("the part has sloped or curved faces and no ball end mill was given: they are left "
                             "in steps, which the simulation reports as leftover")
    if chamf and (opts.get("chamfer") or fit):
        t = fit[0] if fit else chamf[0]
        ops.append({"op": "chamfer", "tool": t.id, **({"width": float(opts["chamfer"])} if opts.get("chamfer") else {})})
    elif not chamf:
        probe = tools_mod.make("6mm-chamfer-90")
        if paths.modelled_chamfers(job, probe):
            job.notes.append("the design has 45° chamfers and no chamfer mill was given: they are left, and the "
                             "simulation reports them as leftover (add a chamfer mill, e.g. \"6mm-chamfer-90\")")
    if job.cutout:
        tabs = {"tabs": int(opts["tabs"])} if "tabs" in opts else ({"tabs": 0} if flip == "first" else {})
        ops.append({"op": "contour", "tool": flats[0].id, **tabs, **({"clear_outside": True} if flip == "first" else {})})
    return ops


def make_plan(tri, holes: list | None = None, options: dict | None = None, name: str = "part") -> dict:
    """Plan the machining of a part given as triangles ((n, 3, 3), the design's frame) and its bores.
    Returns the plan: setups, each with its frame, stock, tools, operations and events. JSON-safe."""
    from . import paths
    t0 = time.perf_counter()
    o_in = clean(options)
    o, blank_note = with_blank(o_in)
    tri = np.asarray(tri, float).reshape(-1, 3, 3)
    if not len(tri):
        raise _err("There is no solid to machine.")
    tools = tools_mod.library(o.get("tools"))
    by_id = {t.id: t for t in tools}
    mach = motion.machine(o.get("machine"))
    ups = o.get("setups") or [[0, 0, 1]]
    if ups == "auto":
        ups = [[0, 0, 1]]
    ups = [list(map(float, u)) for u in ups]
    wh, wh_why = workholding(o, mach, tri @ frame_for(ups[0]).T)
    face_note = None
    st0 = o.get("stock") or {}
    P0 = (tri @ frame_for(ups[0]).T).reshape(-1, 3)
    faced = wh == "flip" or ("size" in st0 and float(st0["size"][2]) > float(np.ptp(P0[:, 2])) + 1e-6) or (
        "size" not in st0 and float(st0.get("margin_top", 1.0) if st0.get("margin_top") is not None else 1.0) > 1e-9)
    if o.get("ops") and wh != "flip" and not any(x.get("op") == "face" for x in o["ops"]):
        faced = False                                  # the person's operations face nothing
    if faced and mach.get("kind") != "router" and o.get("face_mill", "auto") != "off" \
            and not any(t.kind == "face" for t in tools) \
            and not any(x.get("op") == "face" and x.get("tool") for x in (o.get("ops") or [])):
        # facing a wide blank: a face mill, not the largest end mill (the tools given have none: the library's)
        if "size" in st0:
            width = min(float(st0["size"][0]), float(st0["size"][1]))
        else:
            width = float(min(np.ptp(P0[:, 0]), np.ptp(P0[:, 1]))) + 2 * float(st0.get("margin_xy", 0) or 0)
        ends = [t.d for t in tools if t.kind in ("flat", "bull")]
        fm = tools_mod.pick_face_mill(width)
        if fm and (not ends or fm["d"] > 2 * max(ends)):
            n = max(t.number for t in tools) + 1
            from dataclasses import replace as _replace
            t = _replace(tools_mod.make({**fm, "kind": "face"}, n), provenance="assumed")
            tools = tools + [t]
            by_id[t.id] = t
            face_note = (f"facing: a Ø{t.d:g} mm face mill with {t.flutes} inserts (T{n}) from the library for the "
                         f"{width:g} mm wide blank, no face mill being among the tools given; give your own with "
                         f"tools=[..., {{\"kind\": \"face\", \"d\": ..., \"flutes\": ...}}], or face_mill=\"off\" to face with the "
                         "end mill")
    flip_up = None
    if wh == "flip":
        flip_up = [-v for v in ups[0]]
        if not any(np.allclose(u, flip_up, atol=1e-9) for u in ups):
            ups = ups + [flip_up]
    tol = float(o.get("tolerance", 0.05))
    plan = {"version": VERSION, "name": name, "label": LABEL, "evidence": "planned; nothing here is simulated yet",
            "options": o_in, "tolerance_mm": tol, "material": o.get("material"), "machine": mach,
            "tools": [t.public() for t in tools], "setups": [], "notes": [], "assumed": [], "warnings": [],
            "workholding": {"mode": wh, "why": wh_why,
                            **({"rules": f"a vise jaw holds {GRIP_MM:g} mm at least, {JAW_CLEAR_MM:g} mm under the "
                                         f"deepest cut over it ({EDGE_CLEAR_MM:g} mm under a chamfer along a gripped "
                                         f"edge); {FACE_MM:g} mm at least faced off the underside (rules of thumb)"}
                               if wh == "flip" else {})}}
    if blank_note:
        plan["notes"].append(blank_note)
        plan["blank"] = {"margin_xy": o["stock"]["margin_xy"], "assumed": True, "outline": "machined"}
    if face_note:
        plan["notes"].append(face_note)
    for k in (o.get("feeds") or {}):
        if k not in by_id and k not in paths.OPS:
            from ..strict import strict_choice
            strict_choice(k, list(by_id) + list(paths.OPS), "cam options feeds key (a tool id of this plan or an operation)")
    if mach.get("kind_assumed"):
        plan["notes"].append("machine kind not stated: speeds, feeds and depths are for a rigid machining centre "
                             "(machine={kind: \"router\"} for a gantry router)")
    if o.get("material") and not feeds.material(o["material"]):
        plan["notes"].append(f"material “{o['material']}” has no row in the speeds and feeds table: every speed and "
                             "feed is assumed until given (feeds={tool_id: {rpm, feed, plunge}})")
    for t in tools:
        if t.provenance == "assumed":
            plan["assumed"].append(f"tool {t.id}: its flute length, stick-out or holder was not stated")
    by_number = {t.number: t for t in tools}
    smallest = min((t.r for t in tools if t.kind in ("flat", "bull", "ball")), default=min(t.r for t in tools))
    through_done: list = []                            # holes an earlier setup took through (design frame)
    thr = float(o.get("through", 0.3))
    skin_left = 0.0                                    # what the first setup leaves under the part, for the flip
    blank_xy = (0.0, 0.0)
    for si, up in enumerate(ups):
        Rm = frame_for(up)
        ts = tri @ Rm.T
        lo, hi = ts.reshape(-1, 3).min(axis=0), ts.reshape(-1, 3).max(axis=0)
        spec = o.get("stock")
        flip = "first" if (wh == "flip" and si == 0) else "back" if (flip_up is not None and np.allclose(up, flip_up, atol=1e-9)) else ""
        cut_xy = _cuts_free(o, lo, hi)
        if flip == "first":
            need, why_skin = _skin_needed(tools, thr, cut_xy)
            spec = dict(spec or {})
            if "margin_bottom" not in spec and "size" not in spec:
                spec["margin_bottom"] = need
        elif flip == "back":
            # the blank as the first setup left it, turned over: the part's outline finished, the skin under the part
            # and under the slot round it (all of it faced off here)
            spec = {"size": [blank_xy[0], blank_xy[1], float(hi[2] - lo[2]) + skin_left]}
        elif si > 0 and "size" not in (spec or {}):    # the extra on top is faced off in the first setup only
            spec = {**(spec or {}), "margin_top": 0.0, "margin_bottom": 0.0}
        box, snotes = _stock_box(lo, hi, spec, flip=flip == "first")
        if flip == "first":
            skin_left = float(lo[2] - box[4])
            blank_xy = (box[1] - box[0], box[3] - box[2])
            if skin_left < need - 1e-6:
                plan["warnings"].append(f"the blank leaves {skin_left:.2f} mm under the part; {need:.2f} mm is needed "
                                        f"({why_skin}): a thicker blank, or workholding=\"one\"")
            snotes.append(f"the blank stands {skin_left:.2f} mm under the part ({why_skin}): the outline and the holes "
                          f"go {thr:g} mm (and a drill's point) into it, and setup {len(ups)} faces it off")
        origin_kind = o.get("origin", "corner")
        zero = o.get("zero", "top")
        if origin_kind not in ("corner", "center", "centre"):
            raise _err("origin is corner (the stock's front-left corner) or center.")
        ox, oy = (box[0], box[2]) if origin_kind == "corner" else ((box[0] + box[1]) / 2, (box[2] + box[3]) / 2)
        oz = box[5] if zero == "top" else box[4]
        org = np.array([ox, oy, oz])
        tw = ts - org
        boxw = [box[0] - ox, box[1] - ox, box[2] - oy, box[3] - oy, box[4] - oz, box[5] - oz]
        hw = []
        precut = []
        for h in holes or []:
            ax = Rm @ np.asarray(h["axis"], float)
            at = Rm @ np.asarray(h["at"], float) - org
            if abs(abs(ax[2]) - 1) < 1e-6 and any(abs(d["d"] - h["d"]) < 1e-6 and np.linalg.norm(np.asarray(d["at"]) - np.asarray(h["at"])) < 1e-4
                                                 for d in through_done):
                precut.append({"at": [float(at[0]), float(at[1])], "d": float(h["d"])})
                continue
            hw.append({"d": h["d"], "depth": h["depth"], "axis": ax.tolist(), "at": at.tolist(), "design_at": list(h["at"])})
        if precut:
            snotes.append(f"{len(precut)} hole(s) an earlier setup drilled through are taken as open here")
        ext = max(boxw[1] - boxw[0], boxw[3] - boxw[2])
        pad = max(t.d for t in tools) + 2.0
        cell = float(o.get("cell") or min(0.4, max(0.1, smallest / 10)))
        cell = max(cell, (ext + 2 * pad) / 900.0)
        cutout = False if flip == "back" else (bool(o["cutout"]) if "cutout" in o else cut_xy)
        zfloor = float(lo[2] - oz)                     # the part's underside: what "through" means to the operations
        job = paths.Job((tw[:, 0], tw[:, 1], tw[:, 2]), boxw[:4] + [zfloor, boxw[5]], cell, pad, hw,
                        clearance=float(o.get("clearance", 5.0)), cutout=cutout, through=thr, precut=precut,
                        skin=zfloor - boxw[4])
        ops_in = o["ops"] if o.get("ops") and flip != "back" else auto_ops(job, tools, o, flip)
        # the part is cut free last: a contour that would release it before other operations goes to the end
        if any(x.get("op") == "contour" for x in ops_in[:-1]) and any(x.get("op") != "contour" for x in ops_in):
            ordered = [x for x in ops_in if x.get("op") != "contour"] + [x for x in ops_in if x.get("op") == "contour"]
            if ordered != list(ops_in):
                snotes.append("the outline contour was moved to the end of the setup: the part is cut free only after "
                              "every other operation")
                ops_in = ordered
        cool, cool_why = coolant_for(o)
        events: list = []
        ops_out = []
        cur_tool, cur_rpm = None, None
        max_drill = 0.0
        for n, spec in enumerate(ops_in, 1):
            kind = spec.get("op")
            if kind not in paths.OPS:
                raise _err(f"Unknown operation “{kind}”.", "Operations: " + ", ".join(paths.OPS) + ".")
            tid = spec.get("tool")
            if tid is None:
                tool = next((t for t in tools if t.kind in paths.KINDS[kind]), None)
            else:
                tool = by_id.get(str(tid))
                if tool is None and isinstance(tid, str):
                    try:
                        tool = by_id.get(tools_mod.make(tid).id)
                    except Exception:                  # noqa: BLE001 - not a tool name: reported just below
                        tool = None
            if tool is None:
                raise _err(f"Operation {n} ({kind}) has no tool.", f"It takes a {' or '.join(paths.KINDS[kind])} tool; "
                           "tools: " + ", ".join(by_id) + ".")
            if tool.kind not in paths.KINDS[kind]:
                raise _err(f"A {tool.kind} tool cannot do “{kind}”.", f"It takes a {' or '.join(paths.KINDS[kind])} tool.")
            given = {**(o.get("feeds", {}).get(tool.id) or {}), **(o.get("feeds", {}).get(kind) or {}), **(spec.get("feeds") or {})}
            ae = float(spec.get("stepover") or 0.2 * tool.d) if kind == "adaptive" else None
            fs = feeds.for_op(tool, o.get("material"), mach, given, ae=ae, thin=kind == "adaptive")
            prm = {k: v for k, v in spec.items() if k not in ("op", "tool", "feeds")}
            if kind == "contour" and flip == "first":     # held by the skin, then faced free: no tabs unless asked
                prm.setdefault("tabs", int(o["tabs"]) if "tabs" in o else 0)
                prm.setdefault("clear_outside", True)
            depth = None
            if kind in ("adaptive", "contour"):
                lim, why = feeds.axial_limit(tool, o.get("material"), mach, slot=kind == "contour")
                if prm.get("stepdown") not in (None, "", 0):
                    sd = float(prm["stepdown"])
                    depth = {"mm": sd, "provenance": "specified", "limit_mm": round(lim, 3), "limit": why}
                    if sd > lim + 1e-9:
                        w = (f"operation {n} ({kind}, {tool.id}): stepdown {sd:g} mm is deeper than the {lim:g} mm "
                             f"this material and machine take ({why}); lower it or confirm it on the machine")
                        plan["warnings"].append(w)
                        plan["assumed"].append(w)
                else:
                    dflt = min(tool.flute_l * 0.9, tool.d) if kind == "adaptive" else 0.5 * tool.d
                    prm["stepdown"] = min(dflt, lim)
                    depth = {"mm": round(prm["stepdown"], 4), "provenance": "assumed", "limit_mm": round(lim, 3),
                             "limit": why}
            if kind in ("adaptive", "finish", "face", "contour") and fs["provenance"].get("feed") == "specified" \
                    and fs.get("material_feed") and fs["feed"] > 1.5 * fs["material_feed"]:
                plan["warnings"].append(f"operation {n} ({kind}, {tool.id}): the feed given, {fs['feed']:g} mm/min, is "
                                        f"over 1.5 × the {fs['material_feed']:g} mm/min the speeds table gives for "
                                        f"{o.get('material')}")
            res = paths.OPS[kind](job, tool, prm, fs)
            ev = res["events"]
            info = dict(res["info"])
            rec = {"n": n, "op": kind, "label": paths.op_label(kind, info), "tool": tool.id, "T": tool.number,
                   "feeds": fs, "info": info, "moves": len(ev), **({"stepdown": depth} if depth else {})}
            if info.get("tabs_dropped"):
                plan["warnings"].append(f"operation {n} ({kind}): {info['tabs_dropped']}")
            if not ev:
                rec["skipped"] = info.get("skipped", "nothing to cut")
                ops_out.append(rec)
                continue
            if not info.pop("applied", False):
                job.apply([("tool", tool.number)] + ev, {tool.number: tool})
            if kind == "drill":
                max_drill = max(max_drill, tool.cone_h)
            if kind in ("drill", "bore"):
                for hd in info.get("holes", []):
                    src = next((h for h in hw if abs(h["at"][0] - hd["at"][0]) < 2e-3 and abs(h["at"][1] - hd["at"][1]) < 2e-3), None)
                    if hd.get("through") and src is not None:
                        through_done.append({"d": src["d"], "at": src["design_at"]})
            events.append(("op", n, f"{rec['label']}, {tool.id}"))
            if cur_tool != tool.number:
                if cur_tool is not None:
                    if cool:
                        events.append(("coolant", "off"))
                    events.append(("stop",))
                events.append(("tool", tool.number))
                events.append(("spindle", fs["rpm"]))
                if cool:
                    events.append(("coolant", cool))
                cur_tool, cur_rpm = tool.number, fs["rpm"]
            elif cur_rpm != fs["rpm"]:
                events.append(("spindle", fs["rpm"]))
                cur_rpm = fs["rpm"]
            events += ev
            for a in fs["assumed"]:
                plan["assumed"].append(f"operation {n} ({kind}, {tool.id}): {a}")
            ops_out.append(rec)
        if events:
            events += ([("coolant", "off")] if cool else []) + [("stop",), ("home",), ("end",)]
        lowest = min((e[3] for e in events if e[0] in ("feed", "arc", "drill")), default=None)
        sd = {"stock": {"box": boxw, "size": [boxw[1] - boxw[0], boxw[3] - boxw[2], boxw[5] - boxw[4]]},
              "name": _setup_name(up), "_lowest": lowest}
        hold = holding_text(sd, wh, mach, flip == "back", _jaw_room(events, by_number, boxw, boxw[4]))
        plan["setups"].append({
            "n": si + 1, "name": _setup_name(up), "up": [float(v) for v in up],
            "frame": {"R": Rm.tolist(), "origin": org.tolist(),
                      "text": f"X0 Y0 at the stock's {'front-left corner' if origin_kind == 'corner' else 'centre'}, "
                              f"Z0 at the stock's {'top' if zero == 'top' else 'underside'}; tool axis {_setup_name(up)} of the design"},
            "stock": {"box": [round(v, 6) for v in boxw], "size": [round(boxw[1] - boxw[0], 4), round(boxw[3] - boxw[2], 4), round(boxw[5] - boxw[4], 4)],
                      "cutout": cutout},
            "cell_mm": cell, "clearance_z": job.zc, "through_mm": round(thr + max_drill, 4),
            "ops": ops_out, "events": [list(e) for e in events], "intended": job.intended, "precut": precut,
            "coolant": {"mode": cool or "none", "why": cool_why},
            "floor_z": round(zfloor, 6), "flip": flip or None, "workholding": hold,
            "notes": snotes + job.notes})
    if len(plan["setups"]) > 1 and not any("earlier setup removed" in n for n in plan["notes"]):
        plan["notes"].append("each setup is planned and simulated from the blank as that side sees it: of what an "
                             "earlier setup removed, only holes drilled or bored through are carried into a later one")
    from . import access
    un = access.analyse(tri, [list(u) for u in ups], holes)
    plan["unreached"] = un
    if un["regions"]:
        plan["warnings"].append(
            f"{len(un['regions'])} feature(s) of the design no setup of this plan reaches ({un['area_mm2']:g} mm²): "
            + "; ".join(access.text(g) for g in un["regions"][:6])
            + (f". Add the setup(s) {', '.join(un['proposed_setups'])} (setups=[...])" if un["proposed_setups"] else "")
            + ". The program does not make them, and its simulation is not a pass while they remain.")
    plan["assumed"] = sorted(set(plan["assumed"]))
    plan["choices"] = ["stepovers, stepdowns, allowances, the 3° helix and the peck rule are rules of thumb where not "
                       "given per operation; they shape the path, and the simulation measures the result"]
    if mach.get("assumed"):
        prof = (mach.get("profile") or {})
        plan["machine_assumed"] = ("machine limits not stated (" + ", ".join(mach["assumed"]) + "): "
                                   + (prof["text"] if prof and not prof.get("named") else
                                      "the cycle time uses the defaults (rapid {:g} m/min, {:g} s a tool change)".format(
                                          mach["rapid"] / 1000, mach["tool_change_s"])))
    plan["seconds"] = round(time.perf_counter() - t0, 2)
    return plain(plan)


def plan_summary(pl: dict) -> dict:
    """The plan without its moves, for MCP and the CLI."""
    out = {k: v for k, v in pl.items() if k != "setups"}
    out["setups"] = []
    for s in pl["setups"]:
        t = {k: v for k, v in s.items() if k not in ("events", "intended")}
        t["moves"] = len(s["events"])
        t["edge_breaks"] = len(s.get("intended") or [])
        ops = []
        for o in s["ops"]:
            info = dict(o["info"])
            for k in ("levels", "holes"):
                if isinstance(info.get(k), list) and len(info[k]) > 8:
                    info[k + "_more"] = len(info[k]) - 8
                    info[k] = info[k][:8]
            ops.append({**o, "info": info})
        t["ops"] = ops
        out["setups"].append(t)
    out["release_blockers"] = pl.get("assumed", [])
    return out


def options_from_cli(tools: list, material: str, sets: list, options_json: str = "") -> dict:
    """Plan options from the command line: --tool (repeatable), --material, --set key=value and --options JSON."""
    o: dict = json.loads(options_json) if options_json else {}
    if tools:
        o["tools"] = [json.loads(t) if t.strip().startswith("{") else t for t in tools]
    if material:
        o["material"] = material
    for kv in sets or []:
        k, _, v = kv.partition("=")
        k, v = k.strip(), v.strip()
        try:
            val = json.loads(v)
        except ValueError:
            val = v
        if "." in k:                                   # machine.rapid=5000, stock.margin_xy=6
            a, b = k.split(".", 1)
            o.setdefault(a, {})[b] = val
        elif k == "setups" and isinstance(val, str) and val != "auto":
            o[k] = [x for x in val.split(";") if x]
        else:
            o[k] = val
    return o


def events_of(setup: dict) -> list:
    return [tuple(e) for e in setup["events"]]


def tools_of(plan: dict) -> dict:
    out = {}
    for t in plan["tools"]:
        tt = tools_mod.make({k: v for k, v in t.items() if k != "label"})
        out[tt.number] = tt
    return out


def post_setup(plan: dict, setup: dict, dialect: str = "grbl", units: str = "mm", wcs: str = "G54",
               line_numbers: bool = False, label: str = LABEL, events: list | None = None, part: str = "") -> str:
    tools = {n: t.label + (f", flute {t.flute_l:g}, stick-out {t.length:g}" if t.length else "") for n, t in tools_of(plan).items()}
    ev = events if events is not None else events_of(setup)
    used = {e[1] for e in ev if e[0] == "tool"}
    sz = setup["stock"]["size"]
    header = [f"setup {setup['n']} ({setup['name']}): {setup['frame']['text']}",
              f"stock {sz[0]:g} x {sz[1]:g} x {sz[2]:g} mm" + (f", material {plan['material']}" if plan.get("material") else "")]
    if part:
        header.append(part)
    return post_mod.post(ev, dialect, name=plan.get("name", "program"), units=units, wcs=wcs,
                         tools={n: t for n, t in tools.items() if n in used}, mach=plan["machine"], header=header,
                         line_numbers=line_numbers, label=label)


def split_by_tool(events: list) -> list[tuple[int, list]]:
    """A setup's events as one program per tool, for a controller with no tool changer or tool length offsets
    (Grbl): each piece starts at its operation's comment, runs one tool and ends like a whole program (coolant
    off, spindle off, home, end), so the person loads the tool, sets its Z zero and runs the next file.
    [(tool number, events)]."""
    ev = [tuple(e) for e in events]
    tail = ("coolant", "stop", "home", "end")
    starts = []
    for i, e in enumerate(ev):
        if e[0] != "tool":
            continue
        j = i - 1
        while j >= 0 and ev[j][0] in ("coolant", "stop"):
            j -= 1
        starts.append(j if j >= 0 and ev[j][0] == "op" else i)
    if len(starts) <= 1:
        n = next((int(e[1]) for e in ev if e[0] == "tool"), 0)
        return [(n, ev)]
    out = []
    for k, a in enumerate(starts):
        b = starts[k + 1] if k + 1 < len(starts) else len(ev)
        piece = list(ev[a:b])
        while piece and piece[-1][0] in tail:
            piece.pop()
        cool = any(e[0] == "coolant" and e[1] != "off" for e in piece)
        piece += ([("coolant", "off")] if cool else []) + [("stop",), ("home",), ("end",)]
        out.append((next(int(e[1]) for e in piece if e[0] == "tool"), piece))
    return out


def setup_sheet(plan: dict, programs: list, sim: dict | None = None, dialect: str = "") -> str:
    """The setup sheet a machinist reads before running the job: per setup the stock, the zero, the coolant, the
    tools in order with their speeds and feeds, the files to run and the simulated time; then what was assumed."""
    tools = {n: t for n, t in tools_of(plan).items()}
    sims = {s.get("setup"): s for s in (sim or {}).get("setups", [])}
    L = [f"# Setup sheet: {plan.get('name', 'part')}", "",
         f"{LABEL}. Material: {plan.get('material') or 'not stated'}. Post: {dialect or '-'}.", ""]
    wh = plan.get("workholding") or {}
    if wh:
        L += [f"Workholding: {'two setups, turned over and faced' if wh.get('mode') == 'flip' else 'one setup'} "
              f"({wh.get('why')}).", ""]
    prof = (plan.get("machine") or {}).get("profile") or {}
    if prof:
        L += [f"Machine: {prof.get('text')}.", ""]
    for s in plan["setups"]:
        if not s.get("events"):
            continue
        sz = s["stock"]["size"]
        L += [f"## Setup {s['n']} ({s['name']})", "",
              f"- Stock: {sz[0]:g} x {sz[1]:g} x {sz[2]:g} mm" + ((" (cut free with tabs)" if any((o.get("info") or {}).get("tabs")
                                                                                                for o in s["ops"]) else
                                                                  " (the outline cut round it, no tabs)") if s["stock"].get("cutout") else ""),
              f"- Work zero: {s['frame']['text']}",
              f"- Coolant: {(s.get('coolant') or {}).get('why', 'not stated')}"]
        if s.get("workholding"):
            L.append(f"- Holding: {s['workholding']['text']}")
        lowest = min((e[3] for e in s["events"] if e[0] in ("feed", "arc", "drill")), default=None)
        if lowest is not None:
            bot = s["stock"]["box"][4]
            L.append(f"- Deepest cut: Z{lowest:.3f}" + (f", {bot - lowest:.2f} mm below the stock's underside: "
                                                        "parallels clear of it, or a sacrificial plate under the blank"
                                                        if lowest < bot - 1e-6 else
                                                        f", {lowest - bot:.2f} mm above the stock's underside"))
        sm = sims.get(s["n"])
        if sm:
            L.append(f"- Simulated time: {sm['cycle_time']['text']} ({sm['cycle_time'].get('tool_changes', 0)} tool changes); "
                     f"verdict {sm.get('verdict')}" + (": " + "; ".join(sm.get("fails", [])[:3]) if sm.get("fails") else ""))
        files = [pg for pg in programs if pg.get("setup") == s["n"]]
        if files:
            L.append("- Files: " + ", ".join(pg["filename"] for pg in files))
            for pg in files:
                for q in pg.get("per_tool", []):
                    L.append(f"  - T{q['tool']}: {q['filename']}")
        L += ["", "| Op | Operation | Tool | rpm | feed mm/min | plunge mm/min |", "|---|---|---|---|---|---|"]
        for o in s["ops"]:
            t = tools.get(o["T"])
            fs = o.get("feeds") or {}
            note = f" (skipped: {o['skipped']})" if o.get("skipped") else ""
            L.append(f"| {o['n']} | {o['label']}{note} | T{o['T']} {t.label if t else o['tool']} | "
                     f"{fs.get('rpm') or 0:.0f} | {fs.get('feed') or 0:.0f} | {fs.get('plunge') or 0:.0f} |")
        for n in s.get("notes") or []:
            L.append(f"- Note: {n}")
        L.append("")
    if plan.get("assumed"):
        L += ["## Assumed (confirm before running)", ""] + [f"- {a}" for a in plan["assumed"]] + [""]
    return "\n".join(L)


def simulate_setup(plan: dict, setup: dict, tri, gcode: str | None = None, dialect: str = "grbl",
                   cell: float | None = None, units: str = "mm", keep_arrays: bool = False) -> dict:
    """Simulate one setup and measure it against the part. With gcode, the motion is what the file says, read back
    as its controller reads it; without, the plan's own events (then `source` says so: not a check of a file)."""
    from . import sim
    t0 = time.perf_counter()
    tools = tools_of(plan)
    Rm, org = np.asarray(setup["frame"]["R"], float), np.asarray(setup["frame"]["origin"], float)
    tw = np.asarray(tri, float).reshape(-1, 3, 3) @ Rm.T - org
    tris = (tw[:, 0], tw[:, 1], tw[:, 2])
    out: dict = {"setup": setup["n"], "name": setup["name"]}
    if gcode is not None:
        parsed = post_mod.parse(gcode, dialect)
        events = parsed["events"]
        same, why = post_mod.same_motion(events_of(setup), events, parsed["units"],
                                         post_mod.DIALECTS[post_mod.dialect_id(dialect)]["canned"])
        out["source"] = f"the posted {post_mod.DIALECTS[post_mod.dialect_id(dialect)]['label']} file, read back"
        out["gcode"] = {"lines": parsed["lines"], "units": parsed["units"], "wcs": parsed["wcs"], "codes": parsed["codes"],
                        "problems": parsed["problems"], "sha256": hashlib.sha256(gcode.encode()).hexdigest(),
                        "same_motion_as_plan": same, **({"difference": why} if not same else {})}
    else:
        events = events_of(setup)
        out["source"] = "the plan's own moves (no file was checked)"
    segs = motion.flatten(events)
    box = setup["stock"]["box"]
    rcut = max((t.r for t in tools.values()), default=3.0)
    pad = rcut + 2.0
    c = float(cell or min(0.25, max(0.05, min(t.r for t in tools.values()) / 4)))
    ext = max(box[1] - box[0], box[3] - box[2]) + 2 * pad
    c = max(c, ext / 1500.0)
    lo = np.array([box[0] - pad, box[2] - pad])
    nx, ny = int(math.ceil((box[1] - box[0] + 2 * pad) / c)), int(math.ceil((box[3] - box[2] + 2 * pad) / c))
    xc = lo[0] + (np.arange(nx) + 0.5) * c
    yc = lo[1] + (np.arange(ny) + 0.5) * c
    foot = ((xc >= box[0] - 1e-9) & (xc <= box[1] + 1e-9))[:, None] & ((yc >= box[2] - 1e-9) & (yc <= box[3] + 1e-9))[None, :]
    stock = sim.Stock(lo, c, (nx, ny), np.where(foot, box[5], box[4]), box[4])
    sim.open_holes(stock, setup.get("precut"))
    target = sim.target_heights(tris, lo, c, (nx, ny))
    diag = float(np.linalg.norm(tw.reshape(-1, 3).max(axis=0) - tw.reshape(-1, 3).min(axis=0)))
    samples = sim.surface_samples(tris, max(0.3, diag / 250.0))
    tol = float(plan.get("tolerance_mm", 0.05))
    res = sim.simulate(segs, tools, stock, target, samples, tol=tol,
                       leftover_tol=float(plan["options"].get("leftover_tolerance", tol)),
                       intended=setup.get("intended"), through=float(setup.get("through_mm", 1.0)),
                       floor=setup.get("floor_z"))
    res["sample_spacing_mm"] = round(samples[3], 4)
    ct = motion.cycle_time(segs, plan["machine"])
    tcum = ct.pop("t")
    changes = max(0, len(segs["tools"]) - 1)
    tcs = float(plan["machine"].get("tool_change_s", motion.MACHINE_DEFAULTS["tool_change_s"]))
    ct["seconds"] = ct["seconds"] + changes * tcs          # each change: the machine's tool-to-tool time (assumed 10 s)
    ct["seconds"], ct["feed_s"], ct["rapid_s"] = (round(ct[k], 3) for k in ("seconds", "feed_s", "rapid_s"))
    res["cycle_time"] = {**ct, "evidence": "simulated", "text": _hms(ct["seconds"]),
                         "tool_changes": changes, "tool_change_s": round(changes * tcs, 3)}
    names = {op["n"]: op for op in setup["ops"]}
    per = []
    for n, v in sorted(res.pop("per_op").items()):
        op = names.get(n, {})
        per.append({"n": n, "op": op.get("op"), "label": op.get("label"), "tool": op.get("tool"),
                    "seconds": round(ct["per_op"].get(n, 0.0), 3), **v})
    res["ops"] = per
    del res["cycle_time"]["per_op"]
    trav = (plan.get("machine") or {}).get("travel")
    if trav and len(segs["a"]):
        allp = np.concatenate([segs["a"], segs["b"]])
        span = allp.max(axis=0) - allp.min(axis=0)
        over = [f"{'XYZ'[i]} {span[i]:.1f} mm (travel {trav[i]:g})" for i in range(3) if span[i] > float(trav[i]) + 1e-6]
        res["travel"] = {"span_mm": [round(float(v), 3) for v in span], "machine_mm": list(trav)}
        if over:
            res["fails"].append("the program moves further than the machine travels: " + ", ".join(over))
    if gcode is not None:
        if out["gcode"]["problems"]:
            res["fails"].append(f"{len(out['gcode']['problems'])} thing(s) the controller would not accept: " + out["gcode"]["problems"][0])
        if not out["gcode"]["same_motion_as_plan"]:
            res["fails"].append("the file's motion is not the plan's: " + out["gcode"].get("difference", ""))
    res["verdict"] = "fail" if res["fails"] else "pass"
    arrays = {k: res.pop(k) for k in ("_left", "_over", "_domain", "_pen") if k in res}
    out.update(res)
    out["label"] = LABEL
    out["seconds"] = round(time.perf_counter() - t0, 2)
    out = plain(out)
    if keep_arrays:
        out["_arrays"] = {**arrays, "Z": stock.Z, "lo": lo, "cell": c, "segs": segs, "t": tcum, "samples": samples[0]}
    return out


def _hms(s: float) -> str:
    s = int(round(s))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


# ---- the viewport's data -------------------------------------------------------------------------------------------

def _b64(a, dtype) -> str:
    return base64.b64encode(np.ascontiguousarray(a, dtype=dtype).tobytes()).decode()


def stock_triangles(Z: np.ndarray, st: np.ndarray, tol: float = 1e-5) -> np.ndarray:
    """The triangles of a stock's height grid (nx, ny), vertex i * ny + j at grid point (i, j); each cell two
    triangles (a, b, c), (a, c, d) as the grid's own winding.

    What is flat is drawn as few rectangles: a cell whose four corners are at one height and one status, and whose
    eight neighbours are too, is merged with its like into the largest rectangles a greedy sweep finds. The ring of
    flat cells round each such region stays a cell wide, so every vertex keeps the triangles it touched where the
    stock is not flat: the shape, the colours and the smoothed normals are the grid's own, with a fraction of its
    triangles (a pocket plate's 63 000 were most of what a frame drew; drawn on the processor, the render thread's
    frame three times the part's, Windows 12-04)."""
    nx, ny = Z.shape
    idx = np.arange(nx * ny, dtype=np.int64).reshape(nx, ny)

    def quads(i0, j0, i1, j1):                  # cells i0..i1-1, j0..j1-1 as one quad's two triangles
        a, b, c, d = idx[i0, j0], idx[i1, j0], idx[i1, j1], idx[i0, j1]
        return np.stack([np.stack([a, b, c], -1), np.stack([a, c, d], -1)], -2).reshape(-1, 3)
    if nx < 2 or ny < 2:
        return np.zeros((0, 3), np.int64)
    corners = np.stack([Z[:-1, :-1], Z[1:, :-1], Z[1:, 1:], Z[:-1, 1:]])
    scorn = np.stack([st[:-1, :-1], st[1:, :-1], st[1:, 1:], st[:-1, 1:]])
    flat = (np.ptp(corners, axis=0) <= tol) & (scorn.min(axis=0) == scorn.max(axis=0))
    level = np.where(flat, np.round(corners[0] / tol), np.nan)
    key = np.where(flat, level * 4 + scorn[0], np.nan)          # one height and one status, as one number
    cx, cy = flat.shape
    pad = np.full((cx + 2, cy + 2), np.nan)
    pad[1:-1, 1:-1] = key
    inner = flat.copy()
    for di in (-1, 0, 1):                       # its eight neighbours flat at its height and status too
        for dj in (-1, 0, 1):
            inner &= pad[1 + di:1 + di + cx, 1 + dj:1 + dj + cy] == key
    out = [quads(*np.meshgrid(np.arange(cx), np.arange(cy), indexing="ij"),
                 *[g + 1 for g in np.meshgrid(np.arange(cx), np.arange(cy), indexing="ij")])[
        np.repeat(~inner.ravel(), 2)]]
    done = ~inner
    for i in range(cx):
        j = 0
        while j < cy:
            if done[i, j]:
                j += 1
                continue
            k0 = key[i, j]
            j1 = j + 1
            while j1 < cy and not done[i, j1] and key[i, j1] == k0:
                j1 += 1
            i1 = i + 1
            while i1 < cx and not done[i1, j:j1].any() and (key[i1, j:j1] == k0).all():
                i1 += 1
            done[i:i1, j:j1] = True
            out.append(quads(np.array([i]), np.array([j]), np.array([i1]), np.array([j1])))
            j = j1
    return np.concatenate(out).astype(np.int64)


def _light_stock(V: np.ndarray, Zs: np.ndarray, st: np.ndarray, cols: np.ndarray, tol: float = 1e-5) -> dict:
    """The stock's grid (V: (nx * ny, 3) in the design's frame, Zs its heights along the tool axis, st the status per
    grid point) as the triangles stock_triangles keeps and only the corners they use."""
    nxs, nys = Zs.shape
    I = stock_triangles(Zs, st, tol)
    used = np.unique(I)                         # the corners a merged flat lost are not sent
    remap = np.full(nxs * nys, -1, np.int64)
    remap[used] = np.arange(len(used))
    I = remap[I]
    return {"positions": _b64(V[used], np.float32), "indices": _b64(I, np.uint32),
            "colors": _b64(cols[used], np.uint8), "status": _b64(st.ravel()[used], np.uint8),
            "vertices": int(len(used)), "triangles": int(len(I))}


def lighten_view(v: dict) -> bool:
    """A view written before the stock was drawn light (its every grid point sent, no "triangles"): the flat stock
    merged as `view` does now, from the grid stored in it, in place. Nothing is simulated again. True when it changed."""
    changed = False
    for s in (v or {}).get("setups") or []:
        stock = s.get("stock") or {}
        g = stock.get("grid")
        if not stock or stock.get("triangles") is not None or not g or len(g) != 2:
            continue
        nxs, nys = int(g[0]), int(g[1])
        V = np.frombuffer(base64.b64decode(stock.get("positions") or ""), np.float32).reshape(-1, 3)
        st = np.frombuffer(base64.b64decode(stock.get("status") or ""), np.uint8)
        cols = np.frombuffer(base64.b64decode(stock.get("colors") or ""), np.uint8).reshape(-1, 4)
        if nxs < 2 or nys < 2 or len(V) != nxs * nys or len(st) != len(V) or len(cols) != len(V):
            continue
        fr = s.get("frame") or {}
        Rm, org = np.asarray(fr.get("R") or np.eye(3), float), np.asarray(fr.get("origin") or [0, 0, 0], float)
        Zs = (V.astype(np.float64) @ Rm.T - org)[:, 2].reshape(nxs, nys)
        # heights read back from float32: equal ones agree to a few float32 steps, so flat is judged to 0.1 µm
        stock.update(_light_stock(V, Zs, st.reshape(nxs, nys), cols, tol=1e-4))
        changed = True
    return changed


def view(plan: dict, sims: list) -> dict:
    """What the viewport draws, in the design's frame.

    {"format": "form-cam-view/1", "label", "setups": [{"n", "name", "frame",
       "toolpaths": [{"op", "label", "tool", "kind": "feed" | "rapid", "color", "count", "positions": base64 float32
                      (count, 2, 3) segment ends, "t": base64 float32 (count) seconds at each segment's end}],
       "stock": {"positions", "indices", "colors", "status" (base64 float32 xyz, uint32, uint8 RGBA, uint8 per
                 vertex: 0 cut to size, 1 leftover, 2 gouge), "cell_mm", "grid"},
       "marks": [{"at", "kind": "gouge" | "leftover" | "collision", "label"}]}], "legend"}"""
    out = {"format": VIEW_FORMAT, "label": LABEL, "evidence": "simulated", "name": plan.get("name"), "setups": [],
           "legend": {"title": "CNC, 3-axis", "ops": [{"op": k, "color": v} for k, v in OP_COLOURS.items()],
                      "stock": [{"status": 0, "color": "#d8d3c8", "label": "cut to size"},
                                {"status": 1, "color": "#e9b860", "label": "leftover"},
                                {"status": 2, "color": "#ff6f51", "label": "gouge"}]}}
    cols = np.array([[216, 211, 200, 255], [233, 184, 96, 255], [255, 111, 81, 255]], np.uint8)
    for setup, s in zip(plan["setups"], sims):
        ar = s.get("_arrays")
        Rm, org = np.asarray(setup["frame"]["R"], float), np.asarray(setup["frame"]["origin"], float)

        def back(p):
            return (np.asarray(p, float) + org) @ Rm
        entry = {"n": setup["n"], "name": setup["name"], "frame": setup["frame"], "toolpaths": [], "marks": [],
                 # the setup's simulated time with its tool changes (the moves' clock leaves the changes out)
                 **({"cycle_s": float(s["cycle_time"]["seconds"])} if (s.get("cycle_time") or {}).get("seconds") is not None else {})}
        if ar is not None:
            segs = ar["segs"]
            kinds = {op["n"]: op for op in setup["ops"]}
            for o in np.unique(segs["op"]):
                for kd, nm in ((motion.FEED, "feed"), (motion.RAPID, "rapid")):
                    m = (segs["op"] == o) & (segs["kind"] == kd)
                    if not m.any():
                        continue
                    P = np.stack([back(segs["a"][m]), back(segs["b"][m])], axis=1)
                    op = kinds.get(int(o), {})
                    entry["toolpaths"].append({"op": int(o), "kind": nm, "label": op.get("label"), "tool": op.get("tool"),
                                               "operation": op.get("op"),
                                               "color": OP_COLOURS["rapid"] if nm == "rapid" else OP_COLOURS.get(op.get("op"), "#cccccc"),
                                               "count": int(m.sum()), "positions": _b64(P, np.float32), "t": _b64(ar["t"][m], np.float32)})
            Z, c, lo = ar["Z"], ar["cell"], ar["lo"]
            k = max(1, int(math.ceil(max(Z.shape) / 256)))
            Zs = Z[::k, ::k]
            st = np.zeros(Z.shape, np.uint8)
            st[ar["_left"] > s["leftover_tolerance_mm"]] = 1
            st[ar["_over"] > s["tolerance_mm"]] = 2
            if k > 1:                                   # a coarse vertex takes the worst status of its block
                nxk, nyk = Zs.shape
                padded = np.zeros((nxk * k, nyk * k), np.uint8)
                padded[:Z.shape[0], :Z.shape[1]] = st
                st = padded.reshape(nxk, k, nyk, k).max(axis=(1, 3))
            nxs, nys = Zs.shape
            gx, gy = np.meshgrid(lo[0] + (np.arange(nxs) * k + 0.5) * c, lo[1] + (np.arange(nys) * k + 0.5) * c, indexing="ij")
            V = back(np.stack([gx.ravel(), gy.ravel(), Zs.ravel()], axis=1))
            entry["stock"] = {**_light_stock(V, Zs, st, cols[st.ravel()]), "cell_mm": c * k, "grid": [int(nxs), int(nys)],
                              "what": "the top of the remaining stock over a grid, along the tool axis"}
        for g in (s.get("gouge") or {}).get("marks", []):
            entry["marks"].append({"at": back(g["at"]).round(3).tolist(), "kind": "gouge",
                                   "label": f"gouge {g['depth_mm']:g} mm (operation {g['op']})"})
        for r in (s.get("leftover") or {}).get("regions", [])[:12]:
            entry["marks"].append({"at": back(r["at"]).round(3).tolist(), "kind": "leftover",
                                   "label": f"leftover up to {r['max_mm']:g} mm, {r['volume_mm3']:g} mm³"})
        for cl in s.get("collisions", [])[:12]:
            entry["marks"].append({"at": back(cl["at"]).round(3).tolist(), "kind": "collision",
                                   "label": f"{cl['kind']} collision, {cl['depth_mm']:g} mm into stock (operation {cl['op']})"})
        out["setups"].append(entry)
    return out


def unreached_fails(plan: dict | None) -> list:
    """The fail lines for the features no setup of the plan reaches (form/cam/access.py)."""
    from . import access
    un = (plan or {}).get("unreached") or {}
    if not un.get("regions"):
        return []
    return [f"{len(un['regions'])} feature(s) not machined: no setup reaches them ("
            + "; ".join(access.text(g) for g in un["regions"][:4]) + ")"
            + (f"; add setup(s) {', '.join(un['proposed_setups'])}" if un.get("proposed_setups") else "")]


def summary_sim(sims: list, plan: dict | None = None) -> dict:
    """The measurements of every setup in one place; with the plan, what no setup reaches fails it too."""
    fails = [f"setup {s['setup']}: {f}" for s in sims for f in s.get("fails", [])] + unreached_fails(plan)
    g = [s["gouge"]["max_mm"] for s in sims if s.get("gouge", {}).get("max_mm") is not None]
    return {"verdict": "fail" if fails else "pass", "fails": fails, "evidence": "simulated", "label": LABEL,
            "gouge_max_mm": max(g) if g else None,
            "leftover_mm3": round(sum(s["leftover"]["above_tolerance_mm3"] for s in sims), 3),
            "unreached": [{k: g[k] for k in ("at", "area_mm2", "faces", "reached_by") if k in g} | (
                {"hole": g["hole"]} if g.get("hole") else {}) for g in ((plan or {}).get("unreached") or {}).get("regions", [])],
            "proposed_setups": ((plan or {}).get("unreached") or {}).get("proposed_setups", []),
            "leftover_max_mm": max((s["leftover"]["max_mm"] for s in sims), default=0.0),
            "left": any(s.get("left") for s in sims),
            "rapid_collisions": sum(s["rapid_collisions"] for s in sims),
            "holder_collisions": sum(s["holder_collisions"] for s in sims),
            "removed_mm3": round(sum(s["removed_mm3"] for s in sims), 2),
            "cycle_time_s": round(sum(s["cycle_time"]["seconds"] for s in sims), 1),
            "cycle_time": _hms(sum(s["cycle_time"]["seconds"] for s in sims))}


from . import project as _project  # noqa: E402  (the Studio side: artifacts, keys, the release gate, the Bench)

bench_status, gate, plan, post, record = _project.bench_status, _project.gate, _project.plan, _project.post, _project.record
register_studies, simulate, status = _project.register_studies, _project.simulate, _project.status
