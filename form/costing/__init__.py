"""Cost per process with sourced rates: FDM, SLA, SLS, MJF, metal LPBF, CNC, injection moulding, sheet metal and the
purchased parts, each built from its drivers, with quantity curves and the crossovers between processes.

    from form import costing
    costing.estimate(st, p, "cnc", quantities=[1, 10, 100])     # one process: lines, totals, the curve
    costing.compare(st, p)                                       # every process that applies, curves and crossovers
    costing.cost(st, p, "injection", quantity=5000)              # one number (or None): per part, for optimise
    costing.objective("auto", 1000)                              # a callable (st, p) -> float for a Pareto front

Drivers come from what Form Studio already knows about the design, each with its evidence:
  * the B-rep (volume, area, bounding box, faces): computed;
  * the slicer's grams and hours for FDM, when there is a current slice: simulated (else estimated from the volume);
  * manufacturability (form/dfm): projected area, walls, side actions for moulding: computed;
  * CAM (form/cam): the simulated cycle time when the program is current (else estimated from removed volume); the
    setups and the tools each one loads from the current CAM plan, else the setups from the directions that reach
    every feature (form/cam/access.py) and the blank turned over to face its underside, as the planner would;
  * the part's overhang lying on its best side (FDM support removal), computed on its tessellation;
  * the sheet unfold (form/sheet): flat area, thickness, cut length, contours, bends: computed;
  * the parts list (form/bom.py) for purchased parts, priced only where the person gave a price.
Rates come from form/costing/rates.toml (sourced, cited and dated, or assumed process parameters) and the person's
shop (specified). A line without a value is never guessed: it is left out of the totals and says what to set.
"""
from __future__ import annotations

import math
import time

import numpy as np

from . import models, rates as rates_mod
from .models import LABELS, PROCESSES, drv

VERSION = 1
QUANTITIES = (1, 10, 100, 1000, 10000)
NOTE = ("A quote-style estimate (class C: for comparing designs and processes, not a quote). Each line shows its "
        "formula and the evidence of every input: sourced (published, cited, dated), specified (yours), assumed (a "
        "process parameter no source states), computed or simulated (from the design).")
RESIN_DFM = {"ABS": "abs", "HDPE": "pe", "POM": "acetal", "PA66": "nylon", "PC": "pc", "PP_TALC40": "pp", "PP": "pp"}
MATERIAL_RESIN = {"ABS": "ABS", "ASA": "ABS", "PC": "PC", "PA": "PA66", "NYLON-PA6": "PA66", "POM": "POM"}
METALS = ("AL-6061", "AL-7075", "STEEL", "STAINLESS", "BRASS", "COPPER", "TITANIUM", "STEEL-4140")


def _err(msg, hint=""):
    from ..studio import StudioError
    return StudioError(msg, hint)


def process_id(name: str) -> str:
    s = str(name or "").strip().lower().replace("-", "_").replace(" ", "_")
    s = {"moulding": "injection", "molding": "injection", "injection_moulding": "injection", "im": "injection",
         "sheet": "sheet_metal", "laser": "sheet_metal", "metal": "lpbf", "dmls": "lpbf", "slm": "lpbf",
         "resin": "sla", "milling": "cnc", "parts": "purchased"}.get(s, s)
    if s not in PROCESSES + ("purchased",):
        raise _err(f"Unknown process “{name}”.", "Processes: " + ", ".join(PROCESSES) + ", purchased.")
    return s


def clean_quantities(q) -> list:
    if q in (None, "", []):
        return list(QUANTITIES)
    if isinstance(q, (int, float)):
        q = [q]
    if isinstance(q, str):
        q = [x for x in q.replace(";", ",").split(",") if x.strip()]
    out = set()
    for x in q:
        try:
            f = float(x)
        except (TypeError, ValueError):
            raise _err(f"quantities: {x!r} is not a number; nothing was costed.",
                       "Quantities are whole numbers from 1 to 100,000,000, e.g. [1, 100, 1000].") from None
        if not math.isfinite(f) or f != int(f):
            raise _err(f"quantities: {x!r} is not a whole number; nothing was costed.",
                       "Quantities are whole numbers from 1 to 100,000,000, e.g. [1, 100, 1000].")
        out.add(int(f))
    out = sorted(out)
    if not out or out[0] < 1 or out[-1] > 10 ** 8 or len(out) > 40:
        raise _err("Quantities are whole numbers from 1 to 100,000,000 (at most 40 of them).")
    return out


# ---- drivers from the design ----------------------------------------------------------------------------------

# A candidate of a search (inverse design) is built by the kernel but never saved, so it has no slice, no CAM
# simulation, no manufacturability check and no unfold of its own. These processes are costed from its volume and
# bounding box alone; moulding and sheet metal need a check of each candidate's solid, which a search does not run.
CANDIDATE_PROCESSES = ("fdm", "sla", "sls", "mjf", "lpbf", "cnc")


OPTIONS = {"fdm": {"material": "filament"},
           "cnc": {"axes": "choice", "tool_d": "positive", "material": "choice", "stock": "engineering"},
           "injection": {"resin": "text", "cavities": "count", "pull": "vector", "resin_price": "positive",
                         "mould": "mould"},
           "sheet_metal": {"sheet": "object"}}
MOULD_BASIS = ("model", "low", "typical", "high")


def clean_options(options) -> dict:
    """options={process: {key: value}}: every process and key one a cost model reads. A flat {"resin": "PC"} or a key a
    model does not read was dropped and the estimate made with the default (audit 2026-12-04): refused, named."""
    from ..strict import strict_keys
    if not options:
        return {}
    if not isinstance(options, dict):
        raise _err("options is {process: {option: value}}, e.g. {\"injection\": {\"resin\": \"PC\", \"cavities\": 2}}.")
    out = {}
    for proc, o in options.items():
        try:
            if not isinstance(o, dict) and o is not None:
                raise ValueError(proc)                   # {"resin": "PC"}: a flat option, not a process
            pid = process_id(proc)
        except Exception:
            flat = next((pp for pp, ks in OPTIONS.items() if proc in ks), None)
            raise _err(f"options: {proc!r} is not a process; options are given per process, nothing was used.",
                       (f"options={{\"{flat}\": {{\"{proc}\": ...}}}}. " if flat else "") +
                       "Options by process: " + "; ".join(f"{pp}: {', '.join(ks)}" for pp, ks in OPTIONS.items())
                       + ". Other processes take none.") from None
        allowed = OPTIONS.get(pid, {})
        o = strict_keys(o, allowed, f"options.{pid}")
        for k, kind in allowed.items():
            if k not in o or o[k] is None:
                continue
            x = o[k]
            if kind in ("positive", "count"):
                try:
                    f = float(x)
                except (TypeError, ValueError):
                    raise _err(f"options.{pid}.{k} is a number, not {x!r}.") from None
                if not (math.isfinite(f) and f > 0) or (kind == "count" and f != int(f)):
                    raise _err(f"options.{pid}.{k} = {x!r} must be " + ("a whole number of 1 or more." if kind == "count"
                                                                         else "more than zero."))
            elif kind == "object" and not isinstance(x, dict):
                raise _err(f"options.{pid}.{k} is an object.")
            elif kind in ("filament", "engineering"):
                o = {**o, k: _material_option(pid, k, x, kind)}
            elif kind == "mould" and str(x).lower() not in MOULD_BASIS:
                raise _err(f"options.{pid}.{k} = {x!r} is one of " + ", ".join(MOULD_BASIS) + ".",
                           "model: the geometry estimate (BDK, price-escalated); low, typical, high: the published "
                           "tool price range for this part's class.")
            elif kind == "mould":
                o = {**o, k: str(x).lower()}
        if pid == "cnc" and o.get("material") not in (None, "metal", "plastic"):
            # a material name where the check's "metal"/"plastic" goes: the stock to price (never dropped)
            o = {**o, "stock": _material_option(pid, "material", o["material"], "engineering")}
            o.pop("material")
        out[pid] = o
    return out


def _material_option(pid: str, k: str, x, kind: str) -> str:
    """A material named in options, as a stored key: a filament for FDM, an engineering material for CNC stock."""
    from .. import materials
    try:
        key = materials.clean_material(x)
    except ValueError:
        key = None
    ok = key is not None and ((materials.info(key) or {}).get("kind") == ("filament" if kind == "filament" else "engineering"))
    if not ok:
        choices = sorted(materials.MATERIALS) if kind == "filament" else sorted(materials.engineering())
        raise _err(f"options.{pid}.{k} = {x!r} is not a {'filament' if kind == 'filament' else 'machinable material'}; "
                   "nothing was costed.", "One of " + ", ".join(choices) + ".")
    return key


class Design:
    """What the cost models read from one revision, measured once and shared by every process.

    candidate: {"volume_mm3", "size": [x, y, z]} of a built, unsaved candidate (inverse design): the B-rep drivers
    are the candidate's; nothing is read from a slice or a CAM simulation of the head revision. dfm_cache: a dict
    kept across candidates, so the head's manufacturability (CNC setups) is measured once per search."""

    def __init__(self, st, p: dict, options: dict | None = None, candidate: dict | None = None,
                 dfm_cache: dict | None = None):
        from .. import materials
        self.st, self.p, self.o = st, p, clean_options(options)
        self.candidate = dict(candidate) if candidate else None
        if self.candidate:
            size = [float(x) for x in self.candidate["size"]]
            self.s = {"volume_mm3": float(self.candidate["volume_mm3"]), "bbox": [[0.0, 0.0, 0.0], size], "faces": None}
        else:
            self.s = st.head_summary(p)
        lo, hi = self.s["bbox"]
        self.size = [float(b - a) for a, b in zip(lo, hi)]
        self.mat = materials.resolved(p)["material"]
        self.mat_info = materials.info(self.mat) if self.mat else None
        self.rev = st.rev(p)["n"]
        self.notes: list = []
        self._dfm: dict = dfm_cache if dfm_cache is not None else {}

    # B-rep
    def volume(self):
        return drv("volume_mm3", self.s["volume_mm3"], "mm³", "computed (B-rep)",
                   "the candidate's solid" if self.candidate else "the design's solid", "Volume")

    def faces(self):
        return drv("faces", self.s.get("faces"), "faces", "computed (B-rep)", "faces of the design's solid", "Faces")

    def density(self, fallback: str, why: str, accept=None):
        """The design's material density when it suits the process, else the fallback material's, labelled assumed."""
        from .. import material_library as ml
        key = self.mat if self.mat and (accept is None or accept(self.mat)) else None
        if key:
            d = ml.density(key)
            return drv("density_g_cm3", d["value"] / 1000, "g/cm³", d["evidence"], d["source"], f"Density ({key})"), key
        d = ml.density(fallback)
        return drv("density_g_cm3", d["value"] / 1000, "g/cm³", "assumed",
                   f"{fallback} as a stand-in ({why}); {d['source']}", f"Density ({fallback}, assumed)"), fallback

    # manufacturability (cached by form/dfm)
    def dfm(self, process: str, options: dict) -> tuple[dict, dict]:
        from .. import dfm
        k = (process, tuple(sorted(options.items())))
        if k not in self._dfm:
            res = dfm.check(self.st, self.p, process, options, overlay_file=False)
            o = dfm.options_for(self.st, self.p, process, options)
            meas, _gk = dfm.measured(self.st, self.p, process, o)
            self._dfm[k] = (res, meas.get("measures") or {})
        return self._dfm[k]


def _measure(measures: dict, key: str, agg=max):
    m = measures.get(key) or {}
    vals = [it["value"] for it in m.get("items", []) if isinstance(it.get("value"), (int, float))]
    return (agg(vals) if vals else None), m.get("state")


def _support_free(D: Design) -> tuple[bool, str, float] | None:
    """Whether the part prints without supports lying on one of its six sides: no face pointing down steeper than
    45° except those on the bed. (True, which side, overhang) or (False, the least overhang, its area in mm²); None
    when not measured. A face at 45° itself (a chamfer) prints: the limit has a degree of room for the
    tessellation (h2h b10: a 0.8 mm top chamfer counted as 17 mm² of overhang)."""
    try:
        from ..cam import project as camp
        tri, _h, _gk = camp.target(D.st, D.p)
    except Exception:                            # noqa: BLE001 - a mesh design, a kernel failure: not measured
        return None
    tri = np.asarray(tri, float).reshape(-1, 3, 3)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    a = np.linalg.norm(n, axis=1)
    ok = a > 1e-12
    n, a = n[ok] / a[ok, None], a[ok] / 2
    c = tri[ok].mean(axis=1)
    names = {(0, 0, -1): "its −Z side", (0, 0, 1): "its +Z side", (-1, 0, 0): "its −X side", (1, 0, 0): "its +X side",
             (0, -1, 0): "its −Y side", (0, 1, 0): "its +Y side"}
    best = None
    for dn, name in names.items():
        down = np.asarray(dn, float)
        h = c @ down
        on_bed = (n @ down > 1 - 1e-6) & (h > h.max() - 1e-3)
        over = (n @ down > math.cos(math.radians(44))) & ~on_bed
        area = float(a[over].sum())
        if best is None or area < best[0]:
            best = (area, name)
    free = best[0] <= max(5.0, 0.002 * float(a.sum()))
    return free, (f"prints without supports lying on {best[1]} (no face steeper than 45° overhangs; computed on the "
                  "tessellation), so labour per part is a check, not support removal" if free else
                  f"needs supports in every orientation: at least {best[0]:.0f} mm² overhangs, lying on {best[1]}; "
                  "removing them is charged by that area (fdm.support_min_cm2)"), best[0]


def _dfm_verdict(D: Design, d: dict, name: str, res: dict) -> None:
    """The process's own manufacturability verdict, kept with its cost: a price for a part that fails it is the
    price of the part as drawn, and the result says so."""
    rows = [r for r in res.get("rows") or [] if r.get("status") == "fail"]
    d["_dfm"] = {"verdict": res.get("verdict"), "fails": [(r.get("title") or r.get("id") or "")[:120] for r in rows][:6]}
    d["_dfm_rows"] = [{k: r.get(k) for k in ("id", "title", "status", "value", "fail", "warn", "unit", "quote", "places")}
                      for r in res.get("rows") or [] if r.get("status") in ("fail", "warn")]
    if res.get("verdict") == "fail":
        D.notes.append(f"{name}: the part as drawn fails manufacturability for this process ("
                       + "; ".join(d["_dfm"]["fails"][:3]) + "). This is the cost of the part as drawn; a part changed "
                       "to pass costs differently: see redesign for what to change, then cost that variant too.")


def moulding_redesign(D: Design, d: dict, res: dict) -> dict | None:
    """What to change so the part moulds well, read from its own manufacturability rows (draft, walls, undercuts),
    and how to cost the changed part once it is built. None when the part passes without a thick-wall warning.
    Nothing is estimated for a part that does not exist: the variant is costed from its own geometry."""
    rows = {r["id"]: r for r in d.get("_dfm_rows") or []}
    if not rows:
        return None
    resin = d.get("resin", "ABS")
    rz = rates_mod.table().get("im_resin", {}).get(resin)
    changes = []
    wmax, wmin = rows.get("injection.wall_max"), rows.get("injection.wall_min")
    limit = (wmax or {}).get("warn")
    if wmax and limit:
        lo = (wmin or {}).get("warn")
        txt = (f"Core out the thick sections: the thickest is {wmax['value']:.1f} mm against {limit:.2f} mm for "
               f"{resin} (Protolabs' recommended wall). Keep the outside and the interfaces (holes, grooves, mating "
               f"faces) and hollow from the side opposite the show face to an even wall"
               + (f" of {lo:.2f} to {limit:.2f} mm" if lo else f" of at most {limit:.2f} mm")
               + ", with ribs where it must stay stiff.")
        if rz and isinstance(wmax.get("value"), (int, float)):
            now = models.cooling_s(wmax["value"], rz["alpha"], rz["Ti"], rz["Tm"], rz["Tx"])
            then = models.cooling_s(limit, rz["alpha"], rz["Ti"], rz["Tm"], rz["Tx"])
            txt += (f" Cooling time goes with the wall squared (BDK Eq. 8.5): {now:.0f} s at {wmax['value']:.1f} mm, "
                    f"{then:.0f} s at {limit:.2f} mm; the variant's cost comes from its own geometry once it is built.")
        changes.append({"rule": "injection.wall_max", "change": txt})
    if wmin and wmin.get("status") in ("fail", "warn") and wmin.get("warn"):
        changes.append({"rule": "injection.wall_min", "change": f"Thicken walls under {wmin['warn']:.2f} mm (thinnest "
                        f"{wmin['value']:.2f} mm) so {resin} fills them."})
    dr = rows.get("injection.draft")
    if dr:
        changes.append({"rule": "injection.draft", "change": f"Add draft to the {dr.get('places') or 'listed'} faces "
                        f"along the pull (now {dr['value']:.1f}°): at least {dr.get('fail') or 0.5:g}°, "
                        f"{dr.get('warn') or 2:g}° where you can (Protolabs: “{dr.get('quote', '')}”)."})
    uc = rows.get("injection.undercut")
    if uc and uc.get("status") == "fail":
        changes.append({"rule": "injection.undercut", "change": f"Remove the undercut ({uc['value']:.0f} mm² the tool "
                        "cannot release), or keep it and pay for a side action: each one adds to the mould "
                        "(im.market.side_action_low/high)."})
    for r in rows.values():
        if r["id"] not in ("injection.wall_max", "injection.wall_min", "injection.draft", "injection.undercut") \
                and r.get("status") == "fail":
            changes.append({"rule": r["id"], "change": f"{r.get('title')}: {r.get('value')} {r.get('unit') or ''} "
                            f"against {r.get('fail')}."})
    if not changes or (res.get("dfm") or {}).get("verdict") == "pass" and not wmax:
        return None
    pid = D.p["id"]
    return {"for": "injection", "verdict": (res.get("dfm") or {}).get("verdict"),
            "why": "The cost above is of the part as drawn. A part changed for moulding has a shorter cycle and a "
                   "different mould; it is costed from its own geometry, never estimated by hand.",
            "changes": changes,
            "next": (f"Build the moulding variant as a design of its own (create_design with relation "
                     f"\"alternative\", or save_variant), keeping the interfaces; check it with manufacturability "
                     f"(process injection); then cost_compare(project=\"{pid}\", variants=[\"<variant id>\"]) puts it "
                     "on the same curve as this part's processes, with its own crossovers.")}


def cnc_setups(D: Design, R) -> tuple[dict, dict]:
    """How many setups the part takes on a 3-axis machine and how many tools they load, as drivers: from the current
    CAM plan when there is one (its setups, and each tool counted once, in the setup that first uses it), else what
    the planner would do: the axis directions that reach every feature (+Z first, then what the access analysis
    proposes) and, on a machining centre with an oversize blank, the part turned over to face its underside; the
    tools then are the assumed cnc.tools_first_setup and cnc.tools_other_setup. Never a fixed guess of the count."""
    from .. import cam
    from ..cam import access, project as camp
    if not D.candidate:
        try:
            c = D.p.get("cam") or {}
            stt = cam.status(D.st, D.p)
            pl = camp._read(camp._dir(D.st, D.p) / f"plan-{c['plan_key']}.json") \
                if stt.get("state") in ("planned", "posted", "current") and not stt.get("plan_stale") else None
        except Exception:                        # noqa: BLE001 - no plan, or one that cannot be read: the access route
            pl = None
        if pl and pl.get("setups"):
            seen, loads = set(), []
            for s_ in pl["setups"]:
                used = {o_["T"] for o_ in s_["ops"] if not o_.get("skipped")}
                loads.append(len(used - seen))
                seen |= used
            src = (f"the current CAM plan of r{pl.get('rev')}: {len(pl['setups'])} setups ("
                   + ", ".join(s_["name"] for s_ in pl["setups"]) + f"); tools loaded {' + '.join(map(str, loads))}")
            return (drv("setups", len(pl["setups"]), "setups", "computed (CAM plan)", src, "Setups"),
                    drv("tool_loads", sum(loads), "tools", "computed (CAM plan)", src, "Tools loaded"))
    try:
        tri, holes, _gk = camp.target(D.st, D.p)
        ups, _why = camp._top_setups(tri, holes)
        if ups is None:
            ups = [[0, 0, 1]] + [list(access.AXES[a]) for a in access.analyse(tri, [[0, 0, 1]], holes)["proposed_setups"]]
        names = [cam._setup_name(u) for u in ups]
        why = "the directions that reach every feature: " + ", ".join(names)
        mach = cam.motion.machine(None)
        wh, _w = cam.workholding({"stock": {"margin_xy": models.v(R.get("cnc.margin_mm"))}}, mach, tri)
        if wh == "flip" and not any(np.allclose(u, [0, 0, -1]) for u in ups):
            names.append("−Z")
            why += "; −Z: turned over to face the underside of the oversize blank"
        n = len(names)
        ev = "computed (access, B-rep)" + (f", measured on r{D.rev}" if D.candidate else "")
    except Exception as e:                       # noqa: BLE001 - a mesh design, a kernel failure: one setup, said
        n, ev, why = 1, "assumed", f"the setups could not be counted ({getattr(e, 'msg', e)})"
        D.notes.append(f"CNC: {why}; one is assumed.")
    t1, tn = R.get("cnc.tools_first_setup"), R.get("cnc.tools_other_setup")
    loads = models.v(t1) + (n - 1) * models.v(tn)
    D.notes.append(f"CNC: {n} setup{'s' if n != 1 else ''} ({why}); no current CAM plan, so the tools each loads are "
                   f"assumed ({models.v(t1):g} in the first, {models.v(tn):g} in each other); cam_plan counts them.")
    return (drv("setups", n, "setups", ev, why, "Setups"),
            drv("tool_loads", loads, "tools", "assumed",
                f"{models.v(t1):g} + {n - 1} × {models.v(tn):g} (cnc.tools_first_setup, cnc.tools_other_setup)", "Tools loaded"))


def next_step(p: dict, rd: dict) -> dict:
    """What the agent does next when a process's cost is for a part that fails that process's checks: design the
    changed part itself (from the part's own rows: core, draft, undercuts) and cost it on the same curve, instead of
    only offering to. Nothing is built here: no template stands in for the agent's design."""
    pid = p["id"]
    import re
    what = "; ".join(re.split(r":|\. ", c["change"])[0] for c in rd.get("changes") or [])[:300]
    return {"do": (f"Design the {LABELS.get(rd.get('process'), rd.get('process'))} variant yourself and cost it "
                   f"before you reply: {what}. Keep the interfaces (holes, grooves, mating faces), build it as its own "
                   f"design (create_design with relation \"alternative\"), check it (manufacturability, process "
                   f"{rd.get('process')}), then cost_compare(project=\"{pid}\", variants=[\"<its id>\"]) puts it on this "
                   "curve with its own crossovers."),
            "why": ("The cost of a part that fails moulding is the cost of a part nobody would mould: its cycle and "
                    "mould are the solid's. The cored, drafted part you design is what the comparison is about."),
            "how": "redesign.changes lists each change with the numbers it rests on; the variant is costed from its own "
                   "geometry, never estimated by hand."}


def drivers(D: Design, process: str, R) -> dict:
    """The drivers of one process, each with its evidence (see models.py)."""
    if D.candidate and process not in CANDIDATE_PROCESSES:
        raise _err(f"{LABELS[process]} is not costed for a search candidate: it needs a check of each candidate's solid "
                   "(manufacturability or the unfold), which a search does not run. Nothing was made up.",
                   "Cost processes for a search: " + ", ".join(CANDIDATE_PROCESSES) + ". Cost the variant you keep with "
                   "estimate_cost.")
    o = D.o.get(process) or {}
    vol = D.volume()
    d: dict = {"volume_mm3": vol}
    if process == "fdm":
        kind = (D.mat_info or {}).get("kind")
        key = D.mat if kind == "filament" else None
        if o.get("material"):
            key = o["material"]
        sliced = None
        if D.p.get("purpose") == "print" and not D.candidate:
            try:
                from .. import cost as legacy
                sliced = legacy.project(D.st, D.p, with_materials=False)
            except Exception:                    # noqa: BLE001 - no current slice: estimate from the volume
                sliced = None
        if sliced and sliced["per_plate_as_sliced"].get("filament_g") is not None:
            pl = sliced["per_plate_as_sliced"]
            d["grams"] = drv("grams", pl["filament_g"], "g", "simulated", f"{sliced.get('slicer')}'s slice of r{sliced.get('rev')}", "Filament")
            d["hours"] = drv("hours", (pl.get("time_s") or 0) / 3600 if pl.get("time_s") is not None else None, "h", "simulated",
                             f"{sliced.get('slicer')}'s slice of r{sliced.get('rev')}", "Print time")
            key = key or sliced["filament"].get("filament_type")
            if sliced["filament"].get("price_per_kg") is not None and not o.get("material"):
                d["price_per_kg"] = {"id": "fdm.material." + (key or ""), "value": sliced["filament"]["price_per_kg"],
                                     "evidence": "specified", "source": sliced["filament"]["price_source"]
                                     + f" (taken as {R.currency})", "unit": f"{R.currency}/kg"}
        else:
            if o.get("material"):
                from .. import material_library as ml
                dd = ml.density(key)
                dens = drv("density_g_cm3", dd["value"] / 1000, "g/cm³", dd["evidence"], dd["source"], f"Density ({key})")
            else:
                dens, k2 = D.density("PLA", "no filament is set for the design",
                                     lambda m: (D.mat_info or {}).get("kind") == "filament")
                key = key or k2
            d["density_g_cm3"] = dens
            sf, rate = R.get("fdm.solid_fraction"), R.get("fdm.rate_g_h")
            g = vol["value"] / 1000 * dens["value"] * sf["value"]
            d["grams"] = drv("grams", g, "g", "estimated", f"volume × {dens['value']:.3g} g/cm³ × {sf['value']:g} (assumed; no slice)", "Filament")
            d["hours"] = drv("hours", g / rate["value"], "h", "estimated", f"grams / {rate['value']:g} g/h (assumed; no slice)", "Print time")
            D.notes.append("FDM: grams and hours are estimated from the candidate's volume (a search slices nothing)."
                           if D.candidate else
                           "FDM: no current slice, so grams and hours are estimated from the volume; slice the design for the slicer's numbers.")
        d["material_key"] = key or "PLA"
        if not D.candidate:
            sup = _support_free(D)
            if sup is not None:
                d["supports"] = not sup[0]
                if not sup[0]:
                    d["overhang_mm2"] = drv("overhang_mm2", sup[2], "mm²", "computed (tessellation)",
                                            sup[1], "Overhang on supports")
                D.notes.append(f"FDM: {sup[1]}")
        try:
            from .. import cost as legacy
            prefs = legacy.load_prefs(D.st.cfg)
            if d.get("price_per_kg") is None and d["material_key"] in prefs.get("prices", {}):
                d["price_per_kg"] = {"id": "fdm.material." + d["material_key"], "value": prefs["prices"][d["material_key"]],
                                     "evidence": "specified", "unit": f"{R.currency}/kg",
                                     "source": f"your filament price for print cost (taken as {R.currency})"}
        except Exception:                        # noqa: BLE001
            pass
    elif process in ("sls", "mjf"):
        d["density_g_cm3"], _k = D.density("PA", "no polyamide is set for the design; PA filament's datasheet density",
                                           lambda m: m in ("PA", "NYLON-PA6", "PA-CF"))
    elif process == "lpbf":
        d["density_g_cm3"], k = D.density("STAINLESS", "no metal is set for the design; the powder priced is 316L",
                                          lambda m: m in METALS)
        if k != "STAINLESS":
            d["powder_price"] = R.material("lpbf.powder.", k)
    elif process == "cnc":
        if o.get("stock"):
            from .. import material_library as ml
            k = o["stock"]
            dd = ml.density(k)
            d["density_g_cm3"] = drv("density_g_cm3", dd["value"] / 1000, "g/cm³", dd["evidence"], dd["source"], f"Density ({k})")
        else:
            d["density_g_cm3"], k = D.density("AL-6061", "no machinable material is set for the design",
                                              lambda m: (D.mat_info or {}).get("kind") == "engineering")
        d["material_key"] = k
        m = R.get("cnc.margin_mm")
        box = math.prod(s + 2 * m["value"] for s in D.size)
        d["stock_mm3"] = drv("stock_mm3", box, "mm³", "computed",
                             "bounding box " + " × ".join(f"{s:.1f}" for s in D.size) + f" mm + {m['value']:g} mm a side (assumed)",
                             "Stock volume")
        cyc = None
        try:
            from .. import cam
            if D.candidate:
                raise LookupError("a candidate has no CAM simulation")
            stt = cam.status(D.st, D.p)
            if stt.get("state") == "current" and stt.get("simulation", {}).get("cycle_time_s") is not None:
                cyc = drv("cycle_s", stt["simulation"]["cycle_time_s"], "s", "simulated",
                          f"the current CAM simulation ({stt.get('dialect')}), not proven on a machine", "Cycle time")
        except Exception:                        # noqa: BLE001
            cyc = None
        opts = {"tool_d": float(o.get("tool_d", 6)), "material": "metal" if k in METALS else "plastic", **{
            k: v for k, v in o.items() if k in ("axes", "tool_d", "material")}}
        try:
            res, _meas = D.dfm("cnc", opts)
            _dfm_verdict(D, d, "CNC", res)
        except Exception as e:                   # noqa: BLE001
            D.notes.append(f"CNC: manufacturability not checked ({getattr(e, 'msg', e)}).")
        d["setups"], d["tool_loads"] = cnc_setups(D, R)
        if cyc is None:
            # roughing (the removed volume), finishing (the part's surface) and each setup's tool changes and
            # approaches: a small part's time is mostly finishing and overhead, not stock removal
            mrr, fin, per = R.get("cnc.mrr_cm3_min"), R.get("cnc.finish_cm2_min"), R.get("cnc.setup_cycle_s")
            removed = max(0.0, box - vol["value"])
            area = D.s.get("area")
            if area is None:
                area = 2 * (D.size[0] * D.size[1] + D.size[1] * D.size[2] + D.size[0] * D.size[2])
            t_r = removed / 1000 / mrr["value"] * 60
            t_f = area / 100 / fin["value"] * 60
            t_o = models.v(d["setups"]) * per["value"]
            cyc = drv("cycle_s", t_r + t_f + t_o, "s", "estimated",
                      f"roughing {removed / 1000:.4g} cm³ / {mrr['value']:g} cm³/min = {t_r:.0f} s; finishing "
                      f"{area / 100:.4g} cm² / {fin['value']:g} cm²/min = {t_f:.0f} s; {models.v(d["setups"]):g} setups × "
                      f"{per['value']:g} s = {t_o:.0f} s (assumed rates; no current CAM simulation)", "Cycle time")
            D.notes.append("CNC: no current CAM simulation, so the cycle time is estimated from the removed volume, the "
                           "surface to finish and the setups; cam_plan and cam_post give the simulated time.")
        d["cycle_s"] = cyc
    elif process == "injection":
        resin = str(o.get("resin") or MATERIAL_RESIN.get(D.mat or "", "") or "ABS").upper()
        if not o.get("resin") and D.mat not in MATERIAL_RESIN:
            D.notes.append("Moulding: no resin is set; ABS is assumed (pass options.injection.resin).")
        d["resin"] = resin
        d["cavities"] = int(o.get("cavities") or 1)
        d["mould_basis"] = o.get("mould") or "model"
        d["faces"] = D.faces()
        dopts = {"resin": RESIN_DFM.get(resin, "abs"), "cavities": d["cavities"]}
        if o.get("pull"):
            dopts["pull"] = o["pull"]
        try:
            res, meas = D.dfm("injection", dopts)
            data = res.get("data") or {}
            src = "manufacturability for injection (B-rep)"
            d["projected_mm2"] = drv("projected_mm2", data.get("projected_mm2"), "mm²", "computed (B-rep)",
                                     f"{src}, pull {data.get('pull_name', '')}", "Projected area")
            hmax, _s = _measure(meas, "wall_max_mm")
            d["wall_max_mm"] = drv("wall_max_mm", hmax, "mm", "computed (B-rep)", f"{src}: the thickest wall", "Thickest wall")
            _dfm_verdict(D, d, "Moulding", res)
            floor = R.get("im.undercut_min_mm2")
            ta = models.tooling_actions(data.get("side_actions") or [], models.v(floor) if models._ok(floor) else 0.0)
            d["side_actions"] = drv("side_actions", ta["count"], "side actions", "computed (B-rep)",
                                    f"{src}: {ta['basis']}", "Side actions (slides, lifters)")
            d["tooling"] = ta
            if ta["ignored"]:
                D.notes.append(f"Moulding: {len(ta['ignored'])} undercut region{'s' if len(ta['ignored']) != 1 else ''} "
                               f"under {models.v(floor):g} mm² ({', '.join(f'{x:g}' for x in ta['ignored'][:6])} mm²) "
                               "are not priced as side actions (im.undercut_min_mm2, assumed; 0 prices every region). "
                               "manufacturability still lists them: remove them, or set the floor to 0 to pay for them.")
            pull = data.get("pull") or [0, 0, 1]
            ax = max(range(3), key=lambda i: abs(pull[i]))
            d["depth_mm"] = drv("depth_mm", D.size[ax], "mm", "computed (B-rep)", "bounding box along the pull", "Depth")
            d["plan_mm"] = sorted((D.size[i] for i in range(3) if i != ax), reverse=True)
            tons = (meas.get("tonnage_t") or {}).get("items") or []
            if tons:
                D.notes.append(f"Moulding: manufacturability's clamp estimate (RJG, 2-10 t/in²) is {tons[0]['start_kN']} kN "
                               f"(range {tons[0]['range_kN'][0]}-{tons[0]['range_kN'][1]} kN); the machine here is chosen by BDK's method.")
        except Exception as e:                   # noqa: BLE001
            for k in ("projected_mm2", "wall_max_mm", "side_actions", "depth_mm"):
                d[k] = drv(k, None, "", "missing", f"manufacturability for injection failed: {getattr(e, 'msg', e)}")
            d["plan_mm"] = None
        if o.get("resin_price") is not None:
            d["resin_price"] = {"id": "im.resin." + resin, "value": float(o["resin_price"]), "evidence": "specified",
                                "source": "given for this estimate", "unit": f"{R.currency}/kg"}
        if resin not in rates_mod.table().get("im_resin", {}):
            d["density_g_cm3"], _k = D.density("ABS", "no processing data for the resin", None)
    elif process == "sheet_metal":
        from .. import sheet
        from ..sheet import geom2d
        k = sheet_material_key(D.mat)
        d["material_key"] = k
        if k is None or k not in ("aluminium", "steel"):
            D.notes.append("Sheet metal: " + (f"no published sheet price for {D.mat}; set sheet.material.{k} for your "
                                              "shop (the line is left out, never priced as another metal)."
                                              if k else "no material is set, so the sheet is not priced (set_appearance)."))
        d["density_g_cm3"], _k = D.density("AL-6061" if k == "aluminium" else "STEEL", "no sheet material is set",
                                           lambda m: m in METALS)
        try:
            u = sheet.unfolded(D.st, D.p, o.get("sheet") or None)
        except Exception as e:                   # noqa: BLE001
            u = {"ok": False, "reasons": [{"why": str(getattr(e, "msg", e))}]}
        if not u.get("ok"):
            why = "; ".join(r.get("why", "") for r in u.get("reasons") or []) or "it does not unfold"
            for kk in ("flat_mm2", "t_mm", "cut_mm", "pierces", "bends"):
                d[kk] = drv(kk, None, "", "missing", f"the design is not a sheet-metal part ({why})")
        else:
            src = "the sheet unfold (B-rep, folded back)"
            d["flat_mm2"] = drv("flat_mm2", u.get("area_mm2"), "mm²", "computed", src, "Flat area")
            d["t_mm"] = drv("t_mm", u.get("t"), "mm", "computed", src, "Thickness")
            d["cut_mm"] = drv("cut_mm", sum(geom2d.length(e) for e in u.get("entities") or []), "mm", "computed", src, "Cut length")
            d["pierces"] = drv("pierces", len(u.get("loops") or []), "contours", "computed", src, "Pierces")
            d["bends"] = drv("bends", len(u.get("bends") or []), "bends", "computed", src, "Bends")
    return d


# ---- one process, every process ---------------------------------------------------------------------------------

def sheet_material_key(mat: str | None) -> str | None:
    """The sheet price a material is read under: aluminium grades and plain or alloy steel by the table's indices;
    any other metal by its own key (sheet.material.STAINLESS, ...: missing unless the shop sets it); None without a
    material. Never one metal priced as another (every non-aluminium was mild steel: audit 2026-12-04)."""
    if not mat:
        return None
    if mat.startswith("AL-"):
        return "aluminium"
    if mat in ("STEEL", "STEEL-4140"):
        return "steel"
    return mat


def _run(D: Design, process: str, R) -> dict:
    """One process's ledger for the design. The drivers and the rates it read are kept under "_inputs" and "_rates"
    (for the sensitivity table; _public() removes them)."""
    t = rates_mod.table()
    R.used = {}
    if process == "purchased":
        from .. import bom
        b = bom.build(D.st, D.p, made=False)
        return models.purchased([{"designation": g["designation"], "quantity": g["quantity"]} for g in b["purchased"]], R)
    d = drivers(D, process, R)
    if process == "injection":
        res = models.injection(d, R, t.get("im_resin", {}), t.get("im_machine", []))
    else:
        res = getattr(models, process)(d, R)
    res["drivers"] = {k: x for k, x in d.items() if isinstance(x, dict) and "evidence" in x}
    if d.get("_dfm"):
        res["dfm"] = d["_dfm"]
    if process == "injection":
        rd = moulding_redesign(D, d, res)
        if rd:
            res["redesign"] = rd
    res["_inputs"], res["_rates"] = d, dict(R.used)
    return res


def _model(process: str, d: dict, R) -> dict:
    t = rates_mod.table()
    if process == "injection":
        return models.injection(d, R, t.get("im_resin", {}), t.get("im_machine", []))
    return getattr(models, process)(d, R)


def _public(res: dict) -> dict:
    for k in ("_inputs", "_rates"):
        res.pop(k, None)
    return res


def _finish(res: dict, quantities: list) -> dict:
    res["totals"] = models.totals(res, quantities)
    return res


def estimate(st, p: dict, process: str, quantities=None, options: dict | None = None, shop: str | None = None,
             currency: str | None = None, overrides: dict | None = None, candidate: dict | None = None,
             dfm_cache: dict | None = None) -> dict:
    """One process: its lines (fixed and per part), totals, and cost per part at each quantity."""
    pid = process_id(process)
    qs = clean_quantities(quantities)
    R = rates_mod.Rates(st.cfg, shop, currency, overrides)
    D = Design(st, p, options, candidate, dfm_cache)
    res = _finish(_run(D, pid, R), qs)
    sens = sensitivity({pid: res}, R, qs) if (not candidate and res.get("totals") and pid != "purchased") else None
    _public(res)
    out = {"project": p["id"], "rev": D.rev, "shop": R.shop_id, "currency": R.currency, "quantities": qs,
           **res, "notes": res["notes"] + D.notes + _unread(R), "note": NOTE, "rates_digest": rates_mod.digest(),
           "computed_at": time.time()}
    if sens:
        out["sensitivity"] = sens
    return out


def _unread(R) -> list:
    """A rate given for this call that no line read is said, never silently ignored: a material price under another
    material's key is the usual cause (a PETG price given as fdm.material.PLA, or PETG given while FDM is in PLA)."""
    out = []
    for k in sorted(set(R.call) - R.read):
        hint = ""
        for pre, proc, opt in (("fdm.material.", "fdm", "material"), ("cnc.stock.", "cnc", "stock"),
                               ("im.resin.", "injection", "resin")):
            if k.startswith(pre):
                hint = (f" To cost {LABELS[proc]} in {k[len(pre):]}, pass options={{\"{proc}\": {{\"{opt}\": "
                        f"\"{k[len(pre):]}\"}}}}.")
        out.append(f"rates.{k} was given but no cost line read it, so it changed nothing.{hint}")
    return out


def default_processes(st, p: dict) -> list:
    """Processes worth comparing for this design: every printing technology, CNC and moulding, plus sheet metal when
    the design is (or says it is) a sheet-metal part."""
    from .. import dfm
    out = ["fdm", "sla", "sls", "mjf", "lpbf", "cnc", "injection"]
    if dfm.default_process(p) == "sheet_metal" or (p.get("process") or "") == "sheet_metal":
        out.append("sheet_metal")
    return out


def _variants(variants) -> list:
    """variants: other designs costed on the same curve: ["id", ...] (moulding) or [{"project", "processes"}]."""
    if not variants:
        return []
    if isinstance(variants, (str, dict)):
        variants = [variants]
    out = []
    for x in variants:
        if isinstance(x, str):
            out.append((x, ["injection"]))
        elif isinstance(x, dict) and x.get("project"):
            procs = x.get("processes") or ["injection"]
            out.append((str(x["project"]), [process_id(pp) for pp in ([procs] if isinstance(procs, str) else procs)]))
        else:
            raise _err("variants is a list of design ids, or of {\"project\": id, \"processes\": [...]}.")
    return out


def compare(st, p: dict, processes=None, quantities=None, options: dict | None = None, shop: str | None = None,
            currency: str | None = None, overrides: dict | None = None, candidate: dict | None = None,
            dfm_cache: dict | None = None, variants=None, extras: bool = True) -> dict:
    """Cost per part against quantity for several processes, the cheapest at each quantity, and the crossovers
    ("moulding beats FDM above ~N parts"), every number with its evidence. Purchased parts are added to every route.

    variants: other designs (a part changed for moulding, say) costed on the same curve, each under its own key
    "<process>@<design id>". extras (not for a search candidate): the sensitivity table and the files (a report, the
    line CSV, the cost curve as CSV and PNG with the crossovers, the sensitivity CSV)."""
    qs = clean_quantities(quantities)
    procs = [process_id(x) for x in (processes or default_processes(st, p))]
    procs = [x for x in procs if x != "purchased"]
    if candidate and processes is None:
        procs = [x for x in procs if x in CANDIDATE_PROCESSES]
    vars_ = []
    for vid, vprocs in _variants(variants):                  # every variant is found before anything is costed
        if vid == p["id"]:
            raise _err("variants: a design is not its own variant.", "Give the id of the changed design.")
        vars_.append((vid, vprocs, st.load(vid)))
    R = rates_mod.Rates(st.cfg, shop, currency, overrides)
    D = Design(st, p, options, candidate, dfm_cache)
    rows = {}
    for pr in procs:
        try:
            rows[pr] = _finish(_run(D, pr, R), qs)
        except Exception as e:                   # noqa: BLE001 - one process failing does not hide the others
            rows[pr] = {"process": pr, "label": LABELS[pr], "error": str(getattr(e, "msg", e)), "lines": [],
                        "totals": None}
    var_notes = []
    for vid, vprocs, vp in vars_:
        VD = Design(st, vp, options)
        for pr in vprocs:
            key = f"{pr}@{vid}"
            try:
                rows[key] = _finish(_run(VD, pr, R), qs)
            except Exception as e:               # noqa: BLE001
                rows[key] = {"process": pr, "error": str(getattr(e, "msg", e)), "lines": [], "totals": None}
            rows[key]["label"] = f"{LABELS[pr]} ({vp.get('name', vid)})"
            rows[key]["variant"] = {"project": vid, "name": vp.get("name", vid), "rev": VD.rev}
        var_notes += [f"{vp.get('name', vid)}: {n}" for n in VD.notes]
    keys = list(rows)
    bought = _finish(_run(D, "purchased", R), qs)
    crossings = []
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            ta, tb = (rows[a].get("totals"), rows[b].get("totals"))
            if not ta or not tb:
                continue
            for lo, hi in ((a, b), (b, a)):
                q = models.crossover(rows[lo]["totals"], rows[hi]["totals"])
                if q is not None and q >= 1:
                    crossings.append(_crossing(rows, lo, hi, q, R.currency))
    crossings.sort(key=lambda c: c["quantity"])
    cheapest = []
    for j, q in enumerate(qs):
        best = sorted(((r["totals"]["curve"][j]["per_part"], pr) for pr, r in rows.items() if r.get("totals")
                       and r["totals"]["complete"]), key=lambda x: x[0])
        cheapest.append({"quantity": q, "process": best[0][1] if best else None,
                         "per_part": round(best[0][0], 4) if best else None,
                         "complete_only": True})
    full = {pr: r["totals"] for pr, r in rows.items() if r.get("totals") and r["totals"]["complete"]}
    switches = [{**_crossing(rows, a, b, q, R.currency), "on_cheapest": True} for a, b, q in models.envelope(full)]
    sens = sensitivity(rows, R, qs) if extras and not candidate else None
    for r in rows.values():
        _public(r)
    redesign = [dict(r["redesign"], process=k) for k, r in rows.items() if r.get("redesign")]
    out = {"project": p["id"], "rev": D.rev, "shop": R.shop_id, "currency": R.currency, "quantities": qs,
           "processes": rows, "purchased": _public(bought), "crossovers": crossings, "cheapest": cheapest,
           "switches": switches, "cheapest_at_1": cheapest[0]["process"] if qs[0] == 1 else None,
           "notes": D.notes + var_notes + _unread(R),
           "note": NOTE + " Crossovers use counted lines only; a process with lines not counted says so beside its "
                          "crossing.",
           "rates_digest": rates_mod.digest(), "computed_at": time.time()}
    if sens:
        out["sensitivity"] = sens
    if redesign:
        out["redesign"] = redesign[0] if len(redesign) == 1 else redesign
        costed = {r.get("process") for r in rows.values() if r.get("variant")}
        todo = [x for x in redesign if "@" not in x["process"] and x["process"] not in costed]
        if todo and not candidate:
            out["next"] = next_step(p, todo[0])
    if extras and not candidate:
        try:
            out["files"] = write_report(st, p, out)
        except OSError as e:                      # the numbers stand without the file; say why there is none
            out["notes"] = out["notes"] + [f"The cost report was not written: {e}"]
    return out


# ---- sensitivity ------------------------------------------------------------------------------------------------

#: how far each kind of input is moved, either way, and why
SPAN = {"sourced": (0.25, "± 25 %: a published price or rate moves with the vendor, the region and the date"),
        "specified": (0.10, "± 10 %: your own number"),
        "assumed": (0.50, "± 50 %: a process parameter no source states"),
        "estimated": (0.50, "± 50 %: estimated without a simulation"),
        "simulated": (0.15, "± 15 %: a simulation, not proven on a machine")}


def _span(ev: str):
    ev = str(ev or "")
    for k, v_ in SPAN.items():
        if ev.startswith(k):
            return v_
    return None


def _totals_of(res: dict, qs: list) -> dict:
    return models.totals(res, qs)


def sensitivity(rows: dict, R, qs: list) -> dict:
    """Which inputs move the result most. Each rate a process read and each driver that is estimated, assumed or
    simulated is moved down and up by its span (SPAN: by its evidence), the process costed again with everything
    else held, and the cost per part at each asked quantity and the switches of the cheapest process compared. The
    mould is moved to the low and high ends of the published range instead. Rows are ranked by the largest change
    of cost per part; geometry measured on the B-rep is not moved."""
    import copy as _copy
    base_tot = {k: r["totals"] for k, r in rows.items() if r.get("totals") and r["totals"]["complete"]}
    base_env = models.envelope(base_tot)
    base_sw = _switch_text(base_env, rows)
    out = []
    for key, r in rows.items():
        if not r.get("totals") or "_inputs" not in r or r.get("process") == "purchased":
            continue
        proc = r.get("process") or key
        d, used = r["_inputs"], r.get("_rates") or {}
        base = [c["per_part"] for c in r["totals"]["curve"]]
        trials = []
        for rid, x in used.items():
            val, ev = x.get("value"), x.get("evidence")
            sp = _span(ev)
            if val is None or not isinstance(val, (int, float)) or val <= 0 or sp is None or rid.startswith("im.market."):
                continue
            rg = x.get("range") if ev == "sourced" else None
            if rg:
                # the published range around a sourced rate: its low and high ends, not a span
                lo_, hi_ = rg["low"]["value"], rg["high"]["value"]
                sp = (None, f"the published range, {lo_:.4g} to {hi_:.4g} {x.get('unit', '')} (low: "
                            f"{rg['low']['quote']}; high: {rg['high']['quote']})", lo_, hi_)
            trials.append(("rate", rid, x.get("label") or rid, ev, val, x.get("unit", ""), sp))
        for k, x in d.items():
            if not (isinstance(x, dict) and "evidence" in x and isinstance(x.get("value"), (int, float))) or x["value"] <= 0:
                continue
            sp = _span(x.get("evidence"))
            if sp is None or str(x.get("evidence")).startswith(("sourced", "specified")) and k not in ("price_per_kg",):
                continue
            trials.append(("driver", k, x.get("label") or k, x.get("evidence"), x["value"], x.get("unit", ""), sp))
        for kind, rid, label, ev, val, unit, spec in trials:
            span, why = spec[0], spec[1]
            ends = {"low": spec[2], "high": spec[3]} if span is None else {"low": val * (1 - span), "high": val * (1 + span)}
            per, sw = {}, {}
            for side in ("low", "high"):
                f = ends[side] / val
                if kind == "rate":
                    R2 = _copy.copy(R)
                    R2.call = {**R.call, rid: val * f}
                    R2.used, R2.read = {}, set()
                    res2 = _model(proc, d, R2)
                else:
                    d2 = {**d, rid: {**d[rid], "value": val * f}}
                    res2 = _model(proc, d2, R)
                t2 = _totals_of(res2, qs)
                per[side] = [c["per_part"] for c in t2["curve"]] if t2["complete"] else None
                sw[side] = _moved(models.envelope({**base_tot, key: t2} if t2["complete"] else base_tot), base_env, rows)
            if per["low"] is None or per["high"] is None:
                continue
            out.append(_sens_row(key, r, kind, rid, label, ev, val, ends["low"], ends["high"], unit, why,
                                 base, per, sw, base_sw))
        rng = r.get("mould_range") or {}
        if (r.get("mould") or {}).get("basis") == "model" and rng.get("low") is not None:
            from .charts import mould_in_fixed
            F0 = r["totals"]["fixed"] - mould_in_fixed(r)
            V = r["totals"]["per_part_variable"]
            per, sw = {}, {}
            for side in ("low", "high"):
                F = F0 + rng[side]
                per[side] = [F / q + V for q in qs]
                t2 = {**r["totals"], "fixed": F}
                sw[side] = _moved(models.envelope({**base_tot, key: t2}), base_env, rows)
            out.append(_sens_row(key, r, "mould", "im.market." + rng.get("class", ""), "Mould price (published range "
                                 "in place of the geometry model)", "sourced", mould_in_fixed(r), rng["low"], rng["high"],
                                 R.currency, f"the {rng.get('class')} tool range moulding services publish", base, per, sw,
                                 base_sw))
    # a rate several processes read (labour, electricity) moves them together: the cheapest cost per part and the
    # switches with all of them costed again
    readers: dict = {}
    for key, r in rows.items():
        if r.get("totals") and r["totals"]["complete"] and "_inputs" in r:
            for rid in r.get("_rates") or {}:
                readers.setdefault(rid, []).append(key)
    if len(base_tot) > 1:
        cheapest0 = [min(base_tot[k]["fixed"] / q + base_tot[k]["per_part_variable"] for k in base_tot) for q in qs]
        for rid, keys in readers.items():
            x = rows[keys[0]]["_rates"][rid]
            val, sp = x.get("value"), _span(x.get("evidence"))
            if len(keys) < 2 or not isinstance(val, (int, float)) or val <= 0 or sp is None or rid.startswith("im.market."):
                continue
            per, sw = {}, {}
            for side, f in (("low", 1 - sp[0]), ("high", 1 + sp[0])):
                R2 = _copy.copy(R)
                R2.call = {**R.call, rid: val * f}
                R2.used, R2.read = {}, set()
                tot = dict(base_tot)
                for k in keys:
                    if k in tot:
                        t2 = _totals_of(_model(rows[k].get("process") or k, rows[k]["_inputs"], R2), qs)
                        if t2["complete"]:
                            tot[k] = t2
                per[side] = [min(tot[k]["fixed"] / q + tot[k]["per_part_variable"] for k in tot) for q in qs]
                sw[side] = _moved(models.envelope(tot), base_env, rows)
            out.append(_sens_row("all", {"label": "the cheapest process (" + ", ".join(keys) + " moved together)"},
                                 "shared rate", rid, x.get("label") or rid, x.get("evidence"), val, val * (1 - sp[0]),
                                 val * (1 + sp[0]), x.get("unit", ""), sp[1], cheapest0, per, sw, base_sw))
    out.sort(key=lambda x: -x["max_change_pct"])
    return {"quantities": qs, "method": "Each input moved by its span with everything else held; spans by evidence: "
            + "; ".join(f"{k} {v_[1]}" for k, v_ in SPAN.items()) + ". Geometry measured on the B-rep is not moved.",
            "switches_base": base_sw, "rows": out}


def _switch_text(env: list, rows: dict) -> str:
    return "; ".join(f"{b} < {a} from {math.ceil(q):,}".replace(",", " ") for a, b, q in env) or "no change"


def _moved(env: list, base: list, rows: dict) -> str:
    """The switches of the cheapest process when an input is moved, or "" when they stay (the same pairs, each
    within 5 % of its quantity)."""
    same = len(env) == len(base) and all(a == a0 and b == b0 and abs(q - q0) <= 0.05 * q0
                                         for (a, b, q), (a0, b0, q0) in zip(env, base))
    return "" if same else _switch_text(env, rows)


def _sens_row(key, r, kind, rid, label, ev, base_v, lo, hi, unit, why, base, per, sw, base_sw) -> dict:
    ch = [abs(p_ - b_) / b_ * 100 for side in ("low", "high") for p_, b_ in zip(per[side], base) if b_]
    return {"process": key, "label": r.get("label"), "kind": kind, "id": rid, "input": label, "evidence": ev,
            "base": round(base_v, 6), "low": round(lo, 6), "high": round(hi, 6), "unit": unit, "range": why,
            "base_per_part": [round(x, 4) for x in base], "low_per_part": [round(x, 4) for x in per["low"]],
            "high_per_part": [round(x, 4) for x in per["high"]], "max_change_pct": round(max(ch) if ch else 0.0, 2),
            "switches_low": sw["low"], "switches_high": sw["high"]}


def write_report(st, p: dict, res: dict) -> dict:
    """The comparison as files beside the design, in artifacts/cost/: a CSV with one row per process, line and
    quantity (amount per part at that quantity, its basis, formula and evidence), a Markdown report (cost per part by
    quantity, the crossovers, each process's lines and drivers, the sensitivity, the notes), the cost curve as CSV
    and PNG (crossovers marked) and the sensitivity table as CSV. The last comparison is also cost.csv,
    cost-report.md, cost-curve.csv, cost-curve.png and cost-sensitivity.csv. Returns their paths."""
    import csv
    import io
    from .. import fsutil
    from . import charts
    d = st.dir(p["id"]) / "artifacts" / "cost"
    d.mkdir(parents=True, exist_ok=True)
    cur, qs = res["currency"], res["quantities"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["process", "line", "basis", "quantity", f"per_part_{cur}", f"amount_{cur}", "formula", "evidence"])
    for pr, r in res["processes"].items():
        if not r.get("totals"):
            w.writerow([pr, "error", "", "", "", "", r.get("error", ""), ""])
            continue
        for ln in r["lines"]:
            for q in qs:
                amt = ln.get("amount")
                per = None if amt is None else (amt / q if ln.get("basis") == "fixed" else amt)
                w.writerow([pr, ln["item"], ln.get("basis"), q, "" if per is None else f"{per:.4f}",
                            "" if amt is None else f"{amt:.4f}", ln.get("formula", ""), "; ".join(ln.get("evidence") or [])])
        for c in r["totals"]["curve"]:
            w.writerow([pr, "TOTAL", "", c["quantity"], f"{c['per_part']:.4f}", f"{c['order']:.4f}", "", ""])
    L = [f"# Cost comparison: {p.get('name', p['id'])} (r{res['rev']:02d})", "",
         f"Currency {cur}. {res['note']}", "", "## Cost per part", "",
         "| Process | " + " | ".join(f"{q:,}" for q in qs) + " | Fixed | Per part |", "|---" * (len(qs) + 3) + "|"]
    for pr, r in res["processes"].items():
        t = r.get("totals")
        lab = r.get("label") or LABELS.get(pr, pr)
        if not t:
            L.append(f"| {lab} | " + " | ".join("-" for _ in qs) + f" | error: {r.get('error', '')} | |")
            continue
        L.append(f"| {lab} | " + " | ".join(f"{c['per_part']:.2f}" for c in t["curve"])
                 + f" | {t['fixed']:.2f} | {t['per_part_variable']:.2f} |")
    L += ["", "![Cost per part against quantity](cost-curve.png)"]
    if res.get("switches") or res.get("crossovers"):
        L += ["", "## Crossovers", ""] + [f"- {c['text']} ({c['math']})" for c in (res.get("switches") or [])]
        rest = [c for c in res.get("crossovers") or [] if not any(c["quantity"] == s["quantity"] for s in res.get("switches") or [])]
        if rest:
            L += ["", "Every other pair:", ""] + [f"- {c['text']} ({c['math']})" for c in rest]
    sens = res.get("sensitivity")
    if sens and sens.get("rows"):
        L += ["", "## What moves the result most", "", sens["method"], "",
              "| Input | Process | Base | Low | High | Change in cost per part | Cheapest switches when moved |",
              "|---|---|---|---|---|---|---|"]
        for x in sens["rows"][:12]:
            swt = "; ".join(s for s in (x.get("switches_low") and f"low: {x['switches_low']}",
                                        x.get("switches_high") and f"high: {x['switches_high']}") if s) or "unchanged"
            L.append(f"| {x['input']} ({x['evidence']}) | {x['label']} | {x['base']:.4g} {x['unit']} | {x['low']:.4g} | "
                     f"{x['high']:.4g} | up to {x['max_change_pct']:.0f} % | {swt} |")
    rds = res.get("redesign")
    for rd in ([rds] if isinstance(rds, dict) else rds or []):
        L += ["", "## To mould it well", "", rd["why"], ""] + [f"- {c['change']}" for c in rd["changes"]] + ["", rd["next"]]
    for pr, r in res["processes"].items():
        if not r.get("totals"):
            continue
        L += ["", f"## {r.get('label') or LABELS.get(pr, pr)}", ""]
        if r.get("dfm"):
            L.append(f"Manufacturability for this process: {r['dfm']['verdict']}"
                     + (" (" + "; ".join(r["dfm"]["fails"]) + ")" if r["dfm"].get("fails") else "") + ".")
            L.append("")
        if r.get("cycle_formula"):
            L += [f"Cycle: {r['cycle_formula']}", ""]
        rng = r.get("mould_range")
        if rng and rng.get("low") is not None:
            L += [f"Mould, published range for a {rng['class']} tool ({rng['why']}): low {rng['low']:,.0f}, typical "
                  f"{rng['typical']:,.0f}, high {rng['high']:,.0f} {cur}. {rng['rule']}.", ""]
        L += ["| Line | Basis | Amount | Formula | Evidence |", "|---|---|---|---|---|"]
        for ln in r["lines"]:
            amt = ln.get("amount")
            L.append(f"| {ln['item']} | {ln.get('basis', '')} | {'not counted' if amt is None else f'{amt:.4f}'} | "
                     f"{str(ln.get('formula', '')).replace('|', '/')} | {', '.join(ln.get('evidence') or [])} |")
        drv_ = r.get("drivers") or {}
        if drv_:
            L += ["", "Drivers: " + "; ".join(f"{x.get('label') or k} {x.get('value'):.4g} {x.get('unit', '')} ({x.get('evidence')})"
                                              for k, x in drv_.items() if isinstance(x.get("value"), (int, float)))]
    if res.get("notes"):
        L += ["", "## Notes", ""] + [f"- {n}" for n in res["notes"]]
    title = f"{p.get('name', p['id'])} (r{res['rev']:02d}): cost per part against quantity"
    files = [(f"cost-r{res['rev']:02d}.csv", buf.getvalue(), "cost.csv", "csv"),
             (f"cost-r{res['rev']:02d}.md", "\n".join(L) + "\n", "cost-report.md", "report"),
             (f"cost-curve-r{res['rev']:02d}.csv", charts.curve_csv(res), "cost-curve.csv", "curve_csv"),
             (f"cost-curve-r{res['rev']:02d}.png", charts.curve_png(res, title), "cost-curve.png", "curve_png")]
    if sens:
        files.append((f"cost-sensitivity-r{res['rev']:02d}.csv", charts.sensitivity_csv(sens, cur), "cost-sensitivity.csv",
                      "sensitivity_csv"))
    out = {}
    for name, data, latest_name, key in files:
        for path in (d / name, d / latest_name):
            tmp = path.with_name(path.name + ".tmp")
            if isinstance(data, bytes):
                tmp.write_bytes(data)
            else:
                tmp.write_text(data, encoding="utf-8")
            fsutil.replace(tmp, path)
        out[key] = str(d / latest_name)
    return out


def _crossing(rows, lo, hi, q, cur) -> dict:
    a, b = rows[lo], rows[hi]
    ta, tb = a["totals"], b["totals"]
    ev = sorted({e for r in (a, b) for ln in r["lines"] if ln["amount"] is not None for e in ln["evidence"]})
    partial = [f"{r['label']}: {', '.join(r['totals']['not_counted'])}" for r in (a, b) if r["totals"]["not_counted"]]
    n = math.ceil(q)
    la, lb = a.get("label") or LABELS.get(lo, lo), b.get("label") or LABELS.get(hi, hi)
    return {"cheaper_above": hi, "than": lo, "quantity": round(q, 2), "from_part": n,
            "text": f"{lb} costs less per part than {la} from about {f'{n:,}'.replace(',', ' ')} parts",
            "math": (f"({tb['fixed']:.2f} − {ta['fixed']:.2f}) / ({ta['per_part_variable']:.4f} − "
                     f"{tb['per_part_variable']:.4f}) = {q:.1f} parts ({cur})"),
            "evidence": ev, "assumed_share": {lo: ta["assumed_share"], hi: tb["assumed_share"]},
            **({"not_counted": partial} if partial else {})}


# ---- for optimise and inverse design (wave AB) ----------------------------------------------------------------

def point(st, p: dict, process: str = "auto", quantity: int = 1, options: dict | None = None, shop: str | None = None,
          currency: str | None = None, candidate: dict | None = None, dfm_cache: dict | None = None,
          complete_only: bool = True) -> dict:
    """Cost per part at `quantity` with how it is known: {value (None when it cannot be costed in full: never a
    guess), process, currency, shop, evidence (the classes of the counted lines' inputs: sourced, specified, assumed,
    computed, simulated, estimated), assumed_share, not_counted, rates_digest}. process "auto" is the cheapest
    process whose lines are all counted (for a candidate: of CANDIDATE_PROCESSES)."""
    q = int(quantity)
    if process in ("auto", "", None):
        r = compare(st, p, None, [q], options, shop, currency, candidate=candidate, dfm_cache=dfm_cache, extras=False)
        c = r["cheapest"][0]
        row = r["processes"].get(c["process"]) if c["process"] else None
        val, pid = c["per_part"], c["process"]
    else:
        pid = process_id(process)
        row = estimate(st, p, pid, [q], options, shop, currency, candidate=candidate, dfm_cache=dfm_cache)
        r = row
        val = row["totals"]["curve"][0]["per_part"]
        if complete_only and not row["totals"]["complete"]:
            val = None
    tot = (row or {}).get("totals") or {}
    ev = sorted({e for ln in (row or {}).get("lines", []) if ln.get("amount") is not None for e in ln["evidence"]})
    return {"value": val, "process": pid, "label": LABELS.get(pid) if pid else None, "quantity": q,
            "currency": r["currency"], "shop": r["shop"], "evidence": ev, "assumed_share": tot.get("assumed_share"),
            "not_counted": tot.get("not_counted") or [], "rates_digest": rates_mod.digest()}


def cost(st, p: dict, process: str = "auto", quantity: int = 1, options: dict | None = None, shop: str | None = None,
         currency: str | None = None, complete_only: bool = True, candidate: dict | None = None,
         dfm_cache: dict | None = None) -> float | None:
    """Cost per part at `quantity` in the shop's currency, for an objective: one process, or "auto" for the cheapest
    process whose lines are all counted. None when nothing can be costed in full (never a guess)."""
    return point(st, p, process, quantity, options, shop, currency, candidate, dfm_cache, complete_only)["value"]


def objective(process: str = "auto", quantity: int = 1, **kw):
    """A callable (st, p, candidate=None) -> float | None for optimise / a Pareto front: cost per part at a
    quantity. f.point(st, p, candidate=None) returns the value with its evidence (see point())."""
    def f(st, p, candidate=None):
        return cost(st, p, process, quantity, candidate=candidate, **kw)

    def pt(st, p, candidate=None):
        return point(st, p, process, quantity, candidate=candidate, **kw)
    f.__name__ = f"cost_{process}_{quantity}"
    f.unit = "per part"
    f.point = pt
    f.process, f.quantity = process, int(quantity)
    return f


# ---- summaries ----------------------------------------------------------------------------------------------------

def brief(res: dict) -> dict:
    """A compact result for MCP and the CLI: totals, the curve, what is not counted, and the lines without inputs."""
    def one(r):
        if not r.get("totals"):
            return {k: r.get(k) for k in ("process", "label", "error")}
        return {"process": r["process"], "label": r["label"], "fixed": r["totals"]["fixed"],
                "per_part_variable": r["totals"]["per_part_variable"], "curve": r["totals"]["curve"],
                "not_counted": r["totals"]["not_counted"], "assumed_share": r["totals"]["assumed_share"],
                "lines": [{k: ln.get(k) for k in ("item", "basis", "amount", "formula", "evidence", "needs") if ln.get(k) is not None}
                          for ln in r["lines"]], **({k: r[k] for k in ("material", "clamp_kN", "cycle_s", "cooling_s", "resin",
                                                                      "cavities", "dfm", "mould", "variant")
                                                     if k in r})}

    def sens(s):
        if not s:
            return {}
        return {"sensitivity": {"method": s["method"], "quantities": s["quantities"],
                                "top": [{k: x[k] for k in ("process", "input", "evidence", "base", "low", "high", "unit",
                                                           "low_per_part", "high_per_part", "max_change_pct",
                                                           "switches_low", "switches_high") if x.get(k) not in (None, "")}
                                        for x in s["rows"][:8]]}}
    extra = {k: res[k] for k in ("files", "redesign", "next") if res.get(k)}
    if "processes" in res:
        return {**{k: res[k] for k in ("project", "rev", "shop", "currency", "quantities", "switches", "crossovers",
                                       "cheapest", "notes", "note")}, **extra, **sens(res.get("sensitivity")),
                "processes": {k: one(r) for k, r in res["processes"].items()}, "purchased": one(res["purchased"])}
    return {**{k: res[k] for k in ("project", "rev", "shop", "currency", "quantities", "notes", "note") if k in res},
            **one(res), **extra, **sens(res.get("sensitivity"))}


def headline(res: dict) -> str:
    cur = res["currency"]
    ch = [c for c in res.get("cheapest", []) if c["process"]]
    lab = lambda k: str((res.get("processes", {}).get(k) or {}).get("label") or LABELS.get(k, k)).split(" (")[0]  # noqa: E731
    bits = [f"{c['quantity']}: {lab(c['process'])} {c['per_part']:.2f} {cur}" for c in ch[:1] + ch[-1:]]
    x = res.get("switches") or []
    return " · ".join(bits) + "".join(f" · {s['text']}" for s in x[:2])


# ---- the Bench (form/studies.py registers a provider's register_studies) ------------------------------------------

def _bench_key(ctx) -> str:
    from ..studio import H
    sh = rates_mod.shops(ctx.st.cfg)
    cam_k = (ctx.p.get("cam") or {}).get("sim_key")
    return H("cost-process", VERSION, ctx.keys["geometry"], rates_mod.digest(), sh, ctx.p.get("appearance"),
             ctx.p.get("material"), ctx.p.get("process"), cam_k, ctx.keys.get("slice"))


def _bench_run(ctx) -> dict:
    opts = getattr(ctx, "opts", None) or {}
    res = compare(ctx.st, ctx.p, opts.get("processes"), opts.get("quantities"), opts.get("options"))
    b = brief(res)
    return {"headline": headline(res), "evidence": "sourced × specified × assumed (each line says which)",
            "detail": "; ".join(c["text"] for c in res["switches"]) or "The cheapest process does not change with quantity.",
            "data": b}


def register_studies(register) -> None:
    """The Bench's "Cost" entry in Make: every process's cost per part against quantity, with the crossovers."""
    from ..studies import Study
    register(Study("cost.process", "route", "Cost per process",
                   "Cost per part against quantity for printing, CNC, moulding and sheet metal, each rate sourced and "
                   "dated, yours, or labelled assumed; where one process overtakes another.",
                   "sourced × specified × assumed", run=_bench_run, key=_bench_key,
                   inputs=("geometry", "materials", "rates table", "your shop's rates", "slice", "CAM simulation"),
                   tool="estimate_cost", heavy=True, order=90))     # after every process's route, before Release
