"""The refinement search: after the functional build, try named operators, keep the ones that lower the deficit
vector while every function gate holds, and write each kept one into the source as a @feature(role="refine").

Nothing here changes a design behind anyone's back. Refinement is asked for:

    from form.refine import engine
    r = engine.propose(st, pid)                 # candidates, built, gated, measured and drawn; the head is unchanged
    engine.apply_proposals(st, pid, ["refine_fillet_hierarchy"])   # exactly those, as one new revision
    engine.undo(st, pid, "refine_fillet_hierarchy")                # one refine feature out again

Automatic refinement (a background job after every build that lands its result, form/refine/jobs.py) runs only
when the person turned it on ([refine] enabled = true, Settings › General › Designing; off by default) or turned it on
for one design (refine_design action="on"). It runs under stricter rules than proposals (refine(auto=True)): the
features the source gives no role are frozen like fit, access, mechanism and interface features; the operators that
add parts or paint (AUTO_EXCLUDED: button pads, a recessed panel, a parting line, material zones) never run; and the
brief's requirements (the proof sheet, form/contract.py) must not regress. A style is used only when the agent or
the brief's own style line names one (style_of); otherwise "neutral".

    r = engine.refine(st, pid)                  # the search synchronously: {"applied": [...], "head": n, ...}

The search (search()) is independent of Studio: it takes a Design, an Evaluator (builds sources and measures them)
and operators, so tests drive it with stubs and Studio drives it with StudioEvaluator.

  * Greedy beam: width 3, depth up to 4. Each round ranks (state, operator) pairs by the mean deficit of the
    operator's targets x the style's weight x the ledger's prior, keeps the top 6 distinct sources and builds them
    in one batch (StudioEvaluator: form/candidates.run, in parallel kernel workers).
  * Score of a state = its deficit total + COMPLEXITY x the summed cost of its operators (lower is better). A step
    is kept when it lowers the score by at least MIN_GAIN (2 %) of the base deficit total.
  * Hard gates (gate()): the candidate builds; its function checks are not worse (every PASS stays PASS and the
    FAIL count does not rise, the lighten._compare rule); the faces of frozen features (roles fit, access,
    mechanism, interface; automatic runs also the features without a role) are identical (per-feature area, face
    count and bounding box); the walls stay above the minimum; for a game asset, the validator and the triangle
    budgets pass; the skin does not fold or cross itself more than the base's (integrity(): the B-rep fold count
    the design bench scores, critique.loft_report, and on the welded view mesh the triangle pairs that cross,
    form/meshcross.py, and the closed-surface failures, form/mesh_audit.CLOSED_FAILURES); a measure that could
    not be taken on the candidate while it was on the base fails the gate. A candidate that fails a gate is never
    kept, whatever its score. An operator that fails gates twice is dropped for the rest of the run.
  * The source that lands is built and gated once more (verify_landing()): the kept steps' docs are rewritten into
    it, and a combination, a step taken out by the final or the brief's check, or a proposal applied later is a
    source no candidate was; steps come out, the last first, until it passes.
  * Stops when no step gains 2 %, the time budget is spent (CAD 20 s, game 300 s; never past featureprog.time_left()
    when called inside a feature), or no operator is left.
  * Game candidates are judged on a quick bake each (form/refine/game_eval.py: the game evidence of 256 px maps);
    final_check (one full bake and form.game.validate) runs on the result,
    and the path is shortened one step at a time until it passes.

Opt-outs: `refine = False` on the design class (automatic runs), refine="off" from the caller, `[refine] enabled =
false` in studio.toml (the default). Game assets also need `[refine] game = true` (Settings › General › Refine game
assets) or the design turned on. Learning: form/refine/ledger.py records every try (local file, never uploaded).
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import textwrap
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable

from . import REFINE_ROLE, Analysis, Design, Operator, Patch, operators as all_operators, parse_features, rename_method
from . import styles as styles_mod
from .ledger import Ledger

WIDTH, DEPTH, PER_ROUND = 3, 4, 6
MIN_GAIN = 0.02                   # of the base deficit total
COMPLEXITY = 0.01                 # score penalty per unit of operator cost
GATE_STRIKES = 2
# a candidate's refine feature carries this alarm (seconds). A constant, not a share of the time left: the candidate's
# source (and so its checkpoints and its result) is then the same on a fast and a slow machine
FEATURE_BUDGET_S = 10.0
FEATURE_MIN_S = 2.0
BUDGET_S = {"cad": 20.0, "game": 300.0}      # game: every candidate gets a quick bake (game_eval)
FINAL_RESERVE_S = 5.0             # CAD: of the budget, kept for the final check (STL export and mesh audit, twice)
WALL_FLOOR = {"print": 1.2, "model": 0.5, "game": 0.0}     # mm; form/wallguard.py floor_for (print: 0.4 mm nozzle)
WALL_KEEP = 0.8                   # a candidate's thinnest wall stays at least this share of the base's
FROZEN_AREA_REL, FROZEN_BREP_MM = 1e-3, 1e-3      # B-rep faces: exact area (relative) and centre (mm)
FROZEN_TESS_MM = 0.1              # without a B-rep face list (a texture): the view's tessellation tolerance
BUDGET_TOL = 0.02
WELD_MM = 1e-5                    # the view mesh is one mesh per face: vertices this close are one (an edge's own
                                  # discretisation is shared by the faces on both sides)
SELFX_DEADLINE_S = 10.0           # meshcross on a view mesh takes well under a second; past this it is unmeasured


# ---- what an evaluator returns -------------------------------------------------------------------------------------

@dataclass
class Evaluation:
    ok: bool
    analysis: Analysis | None = None
    error: str = ""
    checks: list | None = None            # check rows {"id", "label", "status"} (form/checks.py)
    frozen: dict | None = None            # {feature id: {"area", "faces", "lo", "hi"}} (kernel._signature)
    wall_mm: float | None = None          # thinnest wall (2nd percentile of critique.walls)
    game: dict | None = None              # form.game.validate.validate() report
    triangles: int | None = None          # LOD0 triangles (game)
    bbox: tuple | None = None
    seconds: float = 0.0
    extra: dict = field(default_factory=dict)


class Evaluator:
    """Builds sources and measures them. evaluate() gets a batch and may build it in parallel."""
    purpose: str = "model"
    budgets: list | None = None           # game: triangles per LOD
    base_build_s: float | None = None     # how long the base design takes to build on this machine (measured)
    workers: int = 1                      # candidates built at once

    def evaluate(self, sources: list[str], timeout: float | None = None) -> list[Evaluation]:
        raise NotImplementedError

    def final_check(self, source: str) -> Evaluation | None:
        """Optional: the expensive check of the result (a game asset's bake and validator). None: nothing to run."""
        return None


# ---- gates ---------------------------------------------------------------------------------------------------------

def _rollup(rows):
    c = {"PASS": 0, "WARN": 0, "FAIL": 0}
    for r in rows or []:
        c[r.get("status")] = c.get(r.get("status"), 0) + 1
    return c


def frozen_moved(a: dict, b: dict) -> str:
    """Why the faces of one frozen feature differ between two builds ("" when they are the same). With the B-rep
    face list on both sides (kernel._signature "brep": surface type, exact area and centre per face) faces are
    compared one for one (FROZEN_AREA_REL, FROZEN_BREP_MM); else the tessellated area and box, at the view's
    tessellation tolerance: a neighbour's fillet changes how a face's edges are split, not the face."""
    ba, bb = a.get("brep"), b.get("brep")
    if ba is not None and bb is not None:
        if len(ba) != len(bb):
            return f"{len(ba)} to {len(bb)} faces"
        for x, y in zip(ba, bb):
            if x[0] != y[0]:
                return f"a {str(x[0]).lower()} face became {str(y[0]).lower()}"
            if abs(x[1] - y[1]) > max(FROZEN_AREA_REL * abs(x[1]), 1e-3):
                return f"face area {x[1]:g} to {y[1]:g} mm2"
            if any(abs(p - q) > FROZEN_BREP_MM for p, q in zip(x[2:], y[2:])):
                return "a face moved"
        return ""
    if b["faces"] != a["faces"]:
        return f"faces {a['faces']} to {b['faces']}"
    if abs(b["area"] - a["area"]) > max(FROZEN_AREA_REL * abs(a["area"]), 0.01):
        return f"area {a['area']:g} to {b['area']:g} mm2"
    if any(abs(x - y) > FROZEN_TESS_MM for x, y in zip(list(a["lo"]) + list(a["hi"]), list(b["lo"]) + list(b["hi"]))):
        return "its bounding box moved"
    return ""


def gate(base: Evaluation, cand: Evaluation, purpose: str = "model", budgets: list | None = None) -> list[str]:
    """Why a candidate may not be kept ([] when every gate holds)."""
    if not cand.ok:
        return [f"build: {cand.error or 'did not build'}"]
    out = []
    if base.checks is not None:
        if cand.checks is None:
            out.append("checks: the candidate has no checks to compare")
        else:
            by = {c["id"]: c for c in cand.checks}
            broken = [c["label"] for c in base.checks if c.get("status") == "PASS"
                      and (by.get(c["id"]) or {}).get("status") != "PASS"]
            if broken:
                out.append("checks: no longer pass: " + ", ".join(broken))
            if _rollup(cand.checks)["FAIL"] > _rollup(base.checks)["FAIL"]:
                out.append(f"checks: {_rollup(cand.checks)['FAIL']} FAIL, the base had {_rollup(base.checks)['FAIL']}")
    for fid, a in (base.frozen or {}).items():
        b = (cand.frozen or {}).get(fid)
        if b is None:
            out.append(f"frozen: {fid} has no faces")
            continue
        why = frozen_moved(a, b)
        if why:
            out.append(f"frozen: the faces of {fid} changed ({why})")
    # integrity: a refinement must not fold a skin, thin a shell out, leave an invalid stage or spoil the class outline
    bi, ci = base.extra.get("integrity") or {}, cand.extra.get("integrity") or {}
    if ci and bi:
        out += integrity_regressions(bi, ci)
        if ci.get("thin_fraction", 0) > max(0.01, bi.get("thin_fraction", 0) + 0.005):
            out.append(f"integrity: {ci['thin_fraction'] * 100:.1f} % of the walls are thin (the base "
                       f"{bi.get('thin_fraction', 0) * 100:.1f} %)")
        if ci.get("invalid_stages", 0) > bi.get("invalid_stages", 0):
            out.append("integrity: a stage is not a valid solid")
        if bi.get("class_score") is not None and ci.get("class_score") is not None \
                and ci["class_score"] < bi["class_score"] - 0.02:
            out.append(f"silhouette: the class outline score fell from {bi['class_score']:.2f} to {ci['class_score']:.2f}")
    floor = WALL_FLOOR.get(purpose, 0.5)
    # under the floor fails when the refinement thinned it (a base already under it is the design's own wall: the
    # structure check reports that; a refinement may still round it), and no candidate loses more than WALL_KEEP
    thinned = base.wall_mm is None or cand.wall_mm is None or cand.wall_mm < base.wall_mm - 0.05
    if cand.wall_mm is not None and ((cand.wall_mm < floor and thinned) or (base.wall_mm is not None and
                                                                         cand.wall_mm < WALL_KEEP * base.wall_mm)):
        out.append(f"wall: thinnest wall {cand.wall_mm:g} mm (floor {floor:g} mm"
                   + (f", base {base.wall_mm:g} mm" if base.wall_mm is not None else "") + ")")
    if purpose == "game":
        if cand.game is not None and not cand.game.get("ok"):
            bad = [c["label"] for c in cand.game.get("checks", []) if c.get("status") != "PASS"]
            out.append("game: validator fails: " + ", ".join(bad[:4]))
        if budgets and cand.triangles is not None and cand.triangles > budgets[0] * (1 + BUDGET_TOL):
            out.append(f"game: LOD0 {cand.triangles} triangles over the budget {budgets[0]}")
    return out


# ---- the search -----------------------------------------------------------------------------------------------------

@dataclass
class Step:
    op: str
    fid: str | None
    label: str
    reason: str
    params: dict
    before: float
    after: float
    deltas: dict
    cost: float
    domain: str = "cad"
    edit: dict | None = None          # a source edit (no feature method): {"before", "after"} text, or {"ops": [...]}


@dataclass
class State:
    source: str
    design: Design
    eval: Evaluation
    steps: list
    cost: float

    @property
    def score(self) -> float:
        return round(self.eval.analysis.total + COMPLEXITY * self.cost, 6)


class Budget:
    """Seconds left: the engine's own budget, capped by featureprog.time_left() when run inside a feature."""
    def __init__(self, seconds: float, clock: Callable[[], float] = time.monotonic):
        self.clock, self.t0, self.seconds = clock, clock(), float(seconds)

    def left(self) -> float:
        own = self.seconds - (self.clock() - self.t0)
        try:
            from ..featureprog import time_left
            tl = time_left()
        except Exception:                                    # noqa: BLE001
            tl = None
        return own if tl is None else min(own, tl)

    def spent(self) -> float:
        return self.clock() - self.t0


def _h(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()[:16]


def _fid(design: Design, op: Operator) -> str:
    base = f"refine_{op.name}"[:44]
    taken = set(design.features)
    fid, i = base, 2
    while fid in taken:
        fid, i = f"{base}_{i}", i + 1
    return fid


def _decorated(code: str, fid: str, label: str, doc: str, budget: float | None = None) -> str:
    code = textwrap.dedent(code).strip("\n")
    lines = [ln for ln in code.splitlines()]
    while lines and lines[0].lstrip().startswith("@"):        # an operator's own decorator gives way to ours
        lines.pop(0)
    b = f", budget={round(max(FEATURE_MIN_S, budget), 1)!r}" if budget is not None else ""
    return f"@feature({label!r}, role={REFINE_ROLE!r}, doc={doc!r}{b})\n" + rename_method("\n".join(lines), fid)


def _apply(state: State, op: Operator, style: str, budget: float | None = None) -> tuple[str, Patch, str | None] | None:
    from ..featureprog import insert_feature
    params = styles_mod.params(style, op)
    try:
        patch = op.apply(state.design, state.eval.analysis, params)
    except Exception:                                         # noqa: BLE001 - a broken operator proposes nothing
        return None
    if patch is None:
        return None
    if isinstance(patch, str):
        patch = Patch(code=patch)
    if not patch.params:
        patch.params = params
    if patch.edit is not None:
        try:
            return patch.edit(state.source), patch, None
        except Exception:                                     # noqa: BLE001
            return None
    if not patch.code.strip():
        return None
    fid = _fid(state.design, op)
    label = patch.label or op.label or op.name.replace("_", " ").capitalize()
    code = _decorated(patch.code, fid, label, patch.reason or label, budget)
    try:
        return insert_feature(state.source, fid, code, after=patch.after), patch, fid
    except Exception:                                         # noqa: BLE001 - code that does not parse or fit
        return None


_CFG: list = [-1e9, None]


def _community_off(name: str, ledger: Ledger, product_class, style) -> bool:
    """The community tuning pack (form/tuning.py) turns off an operator people undo most of the time, until this
    computer has tried it often enough for its own ledger to decide. No pack, or tuning off: never."""
    try:
        from .. import config, tuning
        if ledger.path is None:                               # a memory ledger (tests, learning off): no outside prior
            return False
        now = time.monotonic()
        if now - _CFG[0] > 10:                                # the config read once per 10 s, not once per candidate
            _CFG[:] = [now, config.load()]
        return tuning.refine_off(_CFG[1], name, ledger.row(product_class, style, name)["tries"])
    except Exception:                                         # noqa: BLE001
        return False


def engine_budget(purpose: str) -> float:
    """Seconds for one refinement run (the base measurement included): CAD 20 s, game 300 s."""
    return BUDGET_S["game" if purpose == "game" else "cad"]


# A slow machine (a Windows runner at a third of a Mac's speed) builds every candidate slower: a fixed budget then
# kept the quick candidates (a material zone) and silently lost the slow ones (a fillet hierarchy). The budget is at
# least what the candidates need at this machine's measured pace, and a candidate the budget still cannot reach is
# reported as not tried, never as a miss.
PACE_BUILDS = 3.0                 # a candidate may take this many times the base design's own build
PACE_ROUNDS = 2                   # a run's budget covers at least two rounds of candidates at that pace
PACE_CAP_S = {"cad": 240.0, "game": 900.0}
OVER_BUDGET = "over the time budget"


def scaled_budget(seconds: float, base_build_s: float | None, purpose: str = "model", n: int = PER_ROUND,
                  workers: int = 1, rounds: int = 1) -> float:
    """seconds, or more when this machine's pace needs it: `rounds` rounds of n candidates built `workers` at a time,
    each allowed PACE_BUILDS times the base design's measured build (capped at PACE_CAP_S)."""
    import math
    if not base_build_s or base_build_s <= 0:
        return float(seconds)
    waves = math.ceil(max(1, n) / max(1, int(workers)))
    need = PACE_BUILDS * float(base_build_s) * waves * max(1, rounds)
    cap = PACE_CAP_S["game" if purpose == "game" else "cad"]
    return float(max(seconds, min(need, cap)))


def _not_tried(batch: list, evals: list, out: dict, rnd: int, round_s: float, pace_s: float | None) -> tuple:
    """Take the candidates the round's time ran out on out of the batch: each is listed in out["not_tried"] with why,
    and is neither a strike nor a miss in the ledger (it was not judged). Returns (batch, evals) of the rest."""
    keep_b, keep_e = [], []
    for b, ev in zip(batch, evals):
        if not ev.ok and (ev.error or "") == OVER_BUDGET:
            out.setdefault("not_tried", []).append(
                {"operator": b[1].name, "feature": b[4], "round": rnd,
                 "why": f"not tried: over budget (the round's {round_s:.0f} s ran out before it was built"
                        + (f"; the design takes {pace_s:.1f} s to build here)" if pace_s else ")")})
        else:
            keep_b.append(b)
            keep_e.append(ev)
    return keep_b, keep_e


def _priority(op: Operator, a: Analysis, style: str, ledger: Ledger, product_class) -> float:
    t = [a.deficits.get(k, 0.0) for k in op.targets] or [0.0]
    if _community_off(op.name, ledger, product_class, style):
        return 0.0
    return (sum(t) / len(t)) * styles_mod.weight(style, op.name) * ledger.prior(product_class, style, op.name)


def search(design: Design, evaluator: Evaluator, ops: list[Operator] | None = None, ledger: Ledger | None = None,
           budget_s: float | None = None, clock: Callable[[], float] = time.monotonic, width: int = WIDTH,
           depth: int = DEPTH, per_round: int = PER_ROUND, base: Evaluation | None = None,
           progress: Callable[[dict], None] | None = None, cancel: Callable[[], bool] | None = None) -> dict:
    """Refine design.source (see the module docstring). Returns {"source", "changed", "applied", "base", "final",
    "rounds", "rejected", "stopped", ...}; nothing is written anywhere except the ledger (when it has a path)."""
    purpose = design.purpose
    budget = Budget(engine_budget(purpose) if budget_s is None else budget_s, clock)
    ledger = ledger or Ledger.memory()
    style = design.style or styles_mod.DEFAULT
    ops = all_operators() if ops is None else list(ops)
    want = ("cage", "material") if purpose == "game" else ("cad", "material")
    ops = sorted((o for o in ops if o.domain in want), key=lambda o: o.name)
    emit = progress or (lambda ev: None)
    if base is None:
        base = evaluator.evaluate([design.source], timeout=budget.left())[0]
    pace = max(float(getattr(evaluator, "base_build_s", None) or 0.0), float(base.seconds or 0.0)) or None
    budget.seconds = scaled_budget(budget.seconds, pace, purpose, per_round, getattr(evaluator, "workers", 1), PACE_ROUNDS)
    out = {"style": style, "product_class": design.product_class, "purpose": purpose, "rounds": [], "rejected": [],
           "applied": [], "changed": False, "source": design.source}
    if not base.ok or base.analysis is None:
        out.update(stopped=f"the base design did not build: {base.error}", seconds=round(budget.spent(), 2))
        return out
    root = State(design.source, design, base, [], 0.0)
    best, beam = root, [root]
    out["base"] = {"total": base.analysis.total, "deficits": base.analysis.deficits}
    strikes: dict = {}
    tried: list = []                                   # (op name, passed gates)
    seen = {_h(design.source)}
    round_s = 0.0
    stopped = f"depth {depth} reached"
    for d in range(depth):
        if cancel is not None and cancel():
            stopped = "cancelled: the design changed"
            break
        if budget.left() <= max(round_s, 0.5):
            stopped = "time budget spent"
            break
        pairs = []
        for bi, s in enumerate(beam):
            done = {st.op for st in s.steps}
            for op in ops:
                if op.name in done or strikes.get(op.name, 0) >= GATE_STRIKES:
                    continue
                ok, _why = op.check(s.design, s.eval.analysis)
                if not ok:
                    continue
                pr = _priority(op, s.eval.analysis, style, ledger, design.product_class)
                if pr > 0:
                    pairs.append((-pr, bi, op.name, s, op))
        pairs.sort(key=lambda x: x[:3])
        batch = []
        for _npr, _bi, _n, s, op in pairs:
            if len(batch) >= per_round:
                break
            made = _apply(s, op, style, FEATURE_BUDGET_S)
            if made is None:
                continue
            src, patch, fid = made
            h = _h(src)
            if h in seen:
                continue
            seen.add(h)
            batch.append((s, op, src, patch, fid))
        if not batch:
            stopped = "no operator applies"
            break
        emit({"kind": "refine_try", "round": d + 1, "operators": [b[1].name for b in batch],
              "labels": [b[3].label or b[1].label or b[1].name for b in batch]})
        t0 = clock()
        evals = evaluator.evaluate([b[2] for b in batch],
                                   timeout=scaled_budget(budget.left(), pace, purpose, len(batch),
                                                         getattr(evaluator, "workers", 1)))
        round_s = clock() - t0
        batch, evals = _not_tried(batch, evals, out, d + 1, round_s, pace)
        if not batch:
            stopped = "time budget spent"
            break
        children, rows = [], []
        for (s, op, src, patch, fid), ev in zip(batch, evals):
            why = gate(s.eval, ev, purpose, evaluator.budgets) if ev.ok and ev.analysis is not None else \
                [f"build: {ev.error or 'not measured'}"]
            if not why:
                # frozen faces are compared with the root too, so drift cannot creep in over several steps
                why = [w for w in gate(base, ev, purpose, evaluator.budgets) if w.startswith(("frozen", "checks"))]
            row = {"round": d + 1, "operator": op.name, "feature": fid}
            if why:
                strikes[op.name] = strikes.get(op.name, 0) + 1
                tried.append((op.name, False, 0.0))
                out["rejected"].append({**row, "why": why})
                rows.append({**row, "kept": False, "why": why[0]})
                continue
            nd = Design(source=src, purpose=purpose, values=design.values, brief=design.brief,
                        product_class=design.product_class, style=style, features=parse_features(src),
                        frozen_boxes=design.frozen_boxes, bbox=ev.bbox or design.bbox,
                        also_frozen=set(design.also_frozen))
            step = Step(op.name, fid, patch.label or op.label or op.name, patch.reason, patch.params,
                        s.eval.analysis.total, ev.analysis.total,
                        {k: round(s.eval.analysis.deficits.get(k, 0) - v, 4) for k, v in ev.analysis.deficits.items()},
                        float(op.cost), op.domain, None if fid else edit_record(s.source, src, op.domain))
            child = State(src, nd, ev, s.steps + [step], s.cost + float(op.cost))
            gain = (s.score - child.score) / max(base.analysis.total, 1e-6)
            tried.append((op.name, True, max(0.0, s.eval.analysis.total - ev.analysis.total)))
            rows.append({**row, "kept": gain >= MIN_GAIN, "total": ev.analysis.total, "gain": round(gain, 4)})
            if gain >= MIN_GAIN:
                children.append(child)
        out["rounds"].append({"round": d + 1, "built": len(batch), "seconds": round(round_s, 2), "candidates": rows})
        emit({"kind": "refine_round", "round": d + 1, "candidates": rows})
        if not children:
            stopped = "no step gains 2 %"
            break
        children.sort(key=lambda c: (c.score, [st.op for st in c.steps]))
        beam = children[:width]
        if beam[0].score < best.score:
            best = beam[0]
    else:
        stopped = f"depth {depth} reached"
    # game: one expensive check of the result; shorten the path until it passes
    final_note = None
    if best.steps:
        # the expensive check of the result (a game asset's bake; a CAD design's exported STL and STEP checks),
        # against the same check of the base when the evaluator compares like with like; shortened until it passes
        ref = base
        if getattr(evaluator, "final_base", False):
            emit({"kind": "refine_final", "text": "Checking the exported mesh"})
            ref = evaluator.final_check(root.source) or base
        steps, src = list(best.steps), best.source
        dropped = []
        while steps:
            fc = evaluator.final_check(src)
            why = [] if fc is None else gate(ref, fc, purpose, evaluator.budgets)
            if not why:
                break
            # take out the last step that changed the geometry (a material edit cannot fail a mesh or a bake check),
            # else the last step; the others stay
            k = max((i for i, st in enumerate(steps) if st.fid or st.domain == "cage"), default=len(steps) - 1)
            st = steps.pop(k)
            src = delete_feature_or_edit(src, st)
            dropped.append(st.op)
            final_note = f"the final check failed ({why[0]}); took out {', '.join(dropped)}"
        if dropped:
            ev2 = evaluator.evaluate([src])[0] if steps else root.eval
            if steps and (not ev2.ok or ev2.analysis is None):
                steps, src, ev2 = [], root.source, root.eval
            nd = Design.from_source(src, purpose=purpose, style=style)
            best = State(src, nd, ev2, steps, sum(x.cost for x in steps))
    # the ledger: kept steps count as accepts with their gain, every other try as a miss
    kept = {st.op: st.before - st.after for st in best.steps}
    for name, passed, _g in tried:
        ledger.record(design.product_class, style, name, accepted=passed and name in kept, gain=kept.get(name, 0.0))
    from .. import usage_log
    if ledger.path is not None:                               # what refinement kept, for the undo rate (form/usage_log.py)
        for name in kept:
            usage_log.record("refine_keep", "refine", op=name, data_dir=ledger.path.parent)
    try:
        ledger.save()
    except OSError:
        pass
    src = best.source
    applied = []
    for st in best.steps:
        doc = (st.reason + " " if st.reason else "") + f"[{_delta_text_steps(st)}]"
        if st.fid:
            src = _redoc(src, st.fid, doc)
        applied.append({"operator": st.op, "feature": st.fid, "id": st.fid or f"refine_{st.op}",
                        "kind": "feature" if st.fid else ("ops" if (st.edit or {}).get("ops") is not None else "edit"),
                        "domain": st.domain, "label": st.label, "reason": st.reason,
                        "params": st.params, "before": st.before, "after": st.after, "doc": doc,
                        "deltas": {k: v for k, v in st.deltas.items() if abs(v) >= 0.005},
                        **({"edit": st.edit} if st.edit else {})})
    if stopped == "time budget spent":                        # what would have been tried next, said, not dropped
        judged = {n for n, _p, _g in tried} | {x["operator"] for x in out.get("not_tried") or []}
        for op in ops:
            if op.name in judged or not op.check(root.design, base.analysis)[0]:
                continue
            if _priority(op, base.analysis, style, ledger, design.product_class) > 0:
                out.setdefault("not_tried", []).append({"operator": op.name, "feature": None, "round": None,
                                                        "why": "not tried: over budget (the run's time ran out first)"})
    out.update(source=src, changed=bool(best.steps), applied=applied, stopped=stopped,
               final={"total": best.eval.analysis.total, "deficits": best.eval.analysis.deficits, "score": best.score},
               seconds=round(budget.spent(), 2), budget_s=budget.seconds, strikes=strikes,
               **({"final_check": final_note} if final_note else {}))
    return out


def edit_record(old: str, new: str, domain: str) -> dict:
    """What a source edit changed, so it can be undone alone: the cage ops it appended (REFINE_OPS), or the one
    block of lines that differs ({"before", "after"})."""
    if domain == "cage":
        try:
            from .ops_cage import refine_ops_of
            a, b = refine_ops_of(old), refine_ops_of(new)
            if b[:len(a)] == a:
                return {"ops": b[len(a):]}
        except Exception:                                     # noqa: BLE001 - fall back to the text block
            pass
    x, y = old.splitlines(), new.splitlines()
    i = 0
    while i < min(len(x), len(y)) and x[i] == y[i]:
        i += 1
    j = 0
    while j < min(len(x), len(y)) - i and x[-1 - j] == y[-1 - j]:
        j += 1
    return {"before": "\n".join(x[i:len(x) - j]), "after": "\n".join(y[i:len(y) - j]), "line": i + 1}


def delete_feature_or_edit(src: str, st: Step) -> str:
    """The source with one kept step taken out (its refine feature, or its recorded edit)."""
    from ..featureprog import delete_feature
    if st.fid:
        return delete_feature(src, st.fid)
    if st.edit:
        try:
            return undo_edit(src, st.edit)
        except ValueError:
            return src
    return src


def _prefix(root: State, s: State, n: int) -> State:
    """The state after the first n steps of s's path (rebuilt from the root's source by re-applying patches is not
    needed: the sources nest, so the prefix is found by deleting the later refine features)."""
    from ..featureprog import delete_feature
    src = s.source
    for st in reversed(s.steps[n:]):
        if st.fid:
            src = delete_feature(src, st.fid)
        elif st.edit:
            src = undo_edit(src, st.edit)
    if n == 0:
        return root
    prev = s.steps[n - 1]
    ev = Evaluation(ok=True, analysis=Analysis(deficits={}, total=prev.after), frozen=root.eval.frozen,
                    wall_mm=root.eval.wall_mm, checks=root.eval.checks)
    return State(src, Design.from_source(src, purpose=root.design.purpose, style=root.design.style),
                 ev, s.steps[:n], sum(x.cost for x in s.steps[:n]))


def _delta_text_steps(st: Step) -> str:
    big = sorted(((k, v) for k, v in st.deltas.items() if abs(v) >= 0.005), key=lambda kv: -abs(kv[1]))[:3]
    return (f"deficit {st.before:.3f} to {st.after:.3f}" + (": " + ", ".join(f"{k} -{v:.2f}" if v > 0 else
                                                                              f"{k} +{-v:.2f}" for k, v in big) if big else "")
            + "; form.refine.analyze, heuristic")


def _redoc(source: str, fid: str, doc: str) -> str:
    """The source with the refine feature's decorator doc set (the method body is left as it is). The candidate's
    budget= goes: the design builds the feature under the default budget (a refine operator's run is whole or nothing
    under any budget, form/refine/ops_cad.py, and verify_landing() builds this text before it lands)."""
    from ..featureprog import method_spans, replace_feature
    spans = method_spans(source)
    if fid not in spans:
        return source
    a, b = spans[fid]
    lines = source.splitlines()[a - 1:b]
    body = textwrap.dedent("\n".join(lines))
    tree = ast.parse(body)
    fn = tree.body[0]
    label = parse_features(source).get(fid, {}).get("label") or fid
    start = fn.lineno - 1                                        # the def line (decorators above it)
    code = "\n".join(body.splitlines()[start:])
    return replace_feature(source, fid, f"@feature({label!r}, role={REFINE_ROLE!r}, doc={doc!r})\n" + code)


def verify_landing(ev: "Evaluator", base: "Evaluation", src: str, applied: list, purpose: str,
                   base_src: str) -> tuple[str, list, list]:
    """Build the source that is about to land and gate it against the base (every gate, integrity included); while
    it fails, take a step out (the last one that changed the geometry, else the last) and build again. The kept
    steps' docs are rewritten into the source, combinations and steps taken out make sources no candidate was, and a
    feature is built again whenever its text changes: what was measured is not proof of what lands.
    Returns (source, applied, [(operator, why), ...] taken out); nothing left: (base_src, [], ...)."""
    applied, dropped = list(applied), []
    while applied:
        e = ev.evaluate([src])[0]
        why = gate(base, e, purpose, ev.budgets) if e.ok and e.analysis is not None else \
            [f"build: {e.error or 'not measured'}"]
        if not why:
            break
        k = max((i for i, a in enumerate(applied) if a.get("feature") or a.get("domain") == "cage"),
                default=len(applied) - 1)
        a = applied.pop(k)
        try:
            src = _undo_applied(src, a)
        except Exception:                                           # noqa: BLE001 - cannot take it out alone: none
            applied, src = [], base_src
        dropped.append((a.get("operator"), why[0]))
    return (src if applied else base_src), applied, dropped


# ---- opt-outs --------------------------------------------------------------------------------------------------------

def class_opt_out(source: str) -> bool:
    """True when the design class says `refine = False`."""
    try:
        tree = ast.parse(source or "")
    except SyntaxError:
        return False
    for n in tree.body:
        if isinstance(n, ast.ClassDef):
            for s in n.body:
                if isinstance(s, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "refine" for t in s.targets):
                    try:
                        if ast.literal_eval(s.value) in (False, "off", 0):
                            return True
                    except ValueError:
                        pass
    return False


def kind_of(source: str) -> tuple[str | None, str]:
    """How a source takes refinement: "feature" (a FeatureDesign: refine features go after its features), "recipe"
    (a plain Recipe: form/refine/adapter.py wraps its build() as the skeleton feature first), "cage" (a game cage
    source: cage and material operators edit REFINE_OPS and materials()), or (None, why not)."""
    from . import adapter
    if not (source or "").strip():
        return None, "the design has no source (a built-in recipe takes its finish from its parameters)"
    if re.search(r"^CAGES\s*=", source, re.M):
        return "cage", ""
    if parse_features(source):                  # a FeatureDesign, or a Recipe wrapped before
        return "feature", ""
    why = adapter.why_not(source)
    if why:
        return None, f"this design cannot take refine features: {why}"
    return "recipe", ""


ASKED_ON = (True, "on", "yes", 1, "force")
PROPOSE = "propose"                     # refine_design(action="propose"): candidates for the agent or person to pick
OFF = (False, "off", "no", 0)
_FALSY = (False, "off", 0, "false", "no", None, "")

# operators that never run automatically: they add parts or paint the design (fake button pads on anything called a
# "device", a recessed panel, a parting line, a fixed material palette) and are a design decision, offered only as
# proposals the agent or the person picks (refine_design action="propose")
AUTO_EXCLUDED = frozenset({"button_pads", "recessed_panel", "parting_line", "material_zones"})


def is_game(p: dict | None, source: str = "") -> bool:
    """True for a game asset: a design made for a game engine (purpose "game") or a game cage source."""
    if (p or {}).get("purpose") == "game":
        return True
    return bool(re.search(r"^CAGES\s*=", source or "", re.M))


def automatic_setting(cfg: dict | None) -> bool:
    """Has the person turned automatic refinement on? [refine] enabled = true (Settings › General › Designing) or
    FORM_REFINE=on. Off by default: nothing lands on a design unless an agent or the person asks for it."""
    import os
    env = str(os.environ.get("FORM_REFINE", "")).lower()
    if env in ("on", "1", "true", "yes"):
        return True
    rc = (cfg or {}).get("refine") or {}
    return rc.get("enabled", False) not in _FALSY


def enabled(cfg: dict | None, source: str, refine=None, game: bool | None = None) -> tuple[bool, str]:
    """(on, why not). refine is the request: "propose" (proposals asked for now: refine_design action="propose"),
    "on" (asked for this design: create_design refine="on", refine_design action="on"), "off", or None/"auto"
    (nobody asked: only the person's Settings switch, [refine] enabled = true, turns automatic refinement on; it is
    off by default). The opt-outs come first, in order: the caller, FORM_REFINE=off; then automatic refinement needs
    the switch, and a game asset also [refine] game = true; the design class's `refine = False` stops it unless
    proposals are asked for; then whether the source can take refinement at all (kind_of)."""
    import os
    if refine in OFF:
        return False, "refine=\"off\" was asked for"
    if str(os.environ.get("FORM_REFINE", "")).lower() in ("off", "0", "false", "no"):
        return False, "FORM_REFINE=off in the environment"
    rc = (cfg or {}).get("refine") or {}
    asked_now = refine in ASKED_ON or refine == PROPOSE
    if not asked_now and not automatic_setting(cfg):
        return False, ("automatic refinement is off (the default): refine_design(action=\"propose\") offers changes "
                       "to choose from, and nothing lands until one is applied")
    if game is None:
        game = is_game(None, source)
    if game and not asked_now and rc.get("game", False) in _FALSY:
        return False, ("refinement of game assets is off unless you turn it on (Settings › General › Refine game assets, or "
                       "refine_design action=\"on\" for this design)")
    if refine != PROPOSE and class_opt_out(source):
        return False, "the design class says refine = False"
    kind, why = kind_of(source)
    if kind is None:
        return False, why
    return True, ""


def asked(p: dict | None, refine=None):
    """The refine request for a project: the caller's, or "on" when the design was turned on (refine_design
    action="on"), or "off" when it was turned off."""
    if refine in (None, "auto", ""):
        v = (p or {}).get("refine")
        if v in ("on", "off"):
            return v
    return refine


# ---- Studio: the evaluator and the entry points ----------------------------------------------------------------------

def _decode(b64: str, dtype):
    import base64
    import numpy as np
    return np.frombuffer(base64.b64decode(b64), dtype=dtype)


def mesh_integrity(P, T, deadline_s: float = SELFX_DEADLINE_S) -> dict:
    """The surface measures of a tessellated build: {"self_x": triangle pairs that cross each other
    (form/meshcross.py, on the mesh welded at WELD_MM) or None when not measured in time, "closed": the
    form/mesh_audit.CLOSED_FAILURES the welded mesh has (unexpected_component_count left out: no count is expected
    here)}. A fold that turns a skin back through itself crosses triangles and leaves slivers; the same test the
    pipeline's texture audit runs."""
    import numpy as np
    from .. import meshcross
    from ..mesh_audit import CLOSED_FAILURES, topology
    P = np.asarray(P, float)
    T = np.asarray(T, np.int64)
    if not len(T):
        return {"self_x": 0, "closed": ["empty_mesh"]}
    q = np.round(P / WELD_MM).astype(np.int64)
    _u, first, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
    V, F = P[first], inv.reshape(-1)[T]
    keep = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 2] != F[:, 0])   # collapsed by the weld: no area
    F = F[keep]
    r = meshcross.crossing(V, F, deadline=time.monotonic() + deadline_s)
    topo = topology(V, F)
    return {"self_x": int(len(r["pairs"])) if r["complete"] else None,
            "closed": [f for f in topo["failures"] if f in CLOSED_FAILURES and f != "unexpected_component_count"]}


def integrity(metrics: dict, mesh: dict | None = None) -> dict:
    """What gate() compares for integrity, from critique metrics: folded skin sample pairs (critique.loft_report,
    the design bench's own fold measure; None when it could not be taken), the thin-wall share, stages that are not
    valid solids (craft notes) and the product class's outline score; with mesh (mesh_integrity()), the triangle
    pairs that cross and the closed-surface failures of the welded view mesh."""
    m = metrics or {}
    fo, wl = m.get("folds") or {}, m.get("walls") or {}
    cl = ((m.get("form") or {}).get("class")) or {}
    folds = int(fo.get("folds") or 0) if "folds" in fo else (None if fo.get("error") else 0)
    out = {"folds": folds,
           "thin_fraction": float(wl.get("thin_fraction") or 0.0) if wl.get("samples") else 0.0,
           "invalid_stages": sum(1 for n in m.get("craft_notes") or [] if "not a valid solid" in str(n)),
           "class_score": cl.get("score")}
    if mesh is not None:
        out["self_x"], out["closed"] = mesh.get("self_x"), list(mesh.get("closed") or [])
    return out


def integrity_regressions(bi: dict, ci: dict) -> list[str]:
    """Why a candidate's skin is worse than the base's (integrity() of each): it folds more, its triangles cross
    more, its mesh has a closed-surface failure the base has not; or one of those was measured on the base and
    could not be on the candidate (unproven is not kept)."""
    out = []
    bf, cf = bi.get("folds", 0), ci.get("folds", 0)
    if bf is not None and cf is None:
        out.append("integrity: the skin's folds could not be measured on the candidate")
    elif cf is not None and cf > (bf or 0):
        out.append(f"integrity: the skin folds ({cf} sample pairs, the base {bf or 0})")
    if "self_x" in bi or "self_x" in ci:
        bx, cx = bi.get("self_x"), ci.get("self_x")
        if bx is not None and cx is None:
            out.append("integrity: self-intersection could not be measured on the candidate")
        elif cx is not None and cx > (bx or 0):
            out.append(f"integrity: the surface crosses itself ({cx} triangle pairs, the base {bx or 0})")
        new = [f for f in ci.get("closed") or [] if f not in (bi.get("closed") or [])]
        if new:
            out.append("integrity: the mesh is no longer closed (" + ", ".join(new) + ")")
    return out


class StudioEvaluator(Evaluator):
    """Builds candidates with form/candidates.run (parallel kernel workers) and measures each with the kernel's
    view (tessellation, per-feature signature, interface audit, statics) and critique metrics (fillets, creases,
    walls). Checks are form/checks.build on that summary in its model form (solid, interfaces, size, statics);
    print-only checks (overhang, adhesion, envelope) need an export and a slice, so they are left to the real
    pipeline that runs on the committed revision.

    Measurements are kept: a source measured once is not measured again (memo), and a candidate whose built solid is
    the same as one already measured (volume, area, faces, triangles, box) reuses that geometry's measures; only its
    material zones and the analysis are computed again (a material operator, or an operator that found nothing to
    do). The base is measured from the head's build, not built again."""

    def __init__(self, st, p: dict, product_class: str | None = None, zones_of=None, frozen: set | None = None,
                 texture: set | None = None):
        from .. import purpose as purpose_mod
        self.st, self.p = st, p
        self.purpose = purpose_mod.of(p)
        self.product_class = product_class
        self.frozen = set(frozen or ())
        self.texture = set(texture or ())
        self.head = st.rev(p)["values"]
        # features the head already leaves out (a partial revision): a candidate that leaves out the same ones built
        self.skipped = {x.get("feature") for x in (st.rev(p).get("partial") or {}).get("skipped") or []}
        self.zones_of = zones_of
        self.weights = None
        self.timeout = 180.0
        self._memo: dict = {}
        self._geo: dict = {}
        self._gen = 0                          # batches started under an older generation are stale (close())
        self.stats = {"measured": 0, "geometry_reused": 0, "memo": 0}

    @staticmethod
    def _fingerprint(view: dict) -> tuple:
        bb = view.get("bbox") or [[0, 0, 0], [0, 0, 0]]
        return (round(float(view.get("volume_mm3") or 0), 3), round(float(view.get("area_mm2") or 0), 3),
                int(view.get("faces") or 0), int(view.get("triangles") or 0),
                tuple(round(float(x), 3) for c in bb for x in c))

    def _measure(self, src: str, row: dict) -> Evaluation:
        import numpy as np
        from .. import checks as checks_mod
        from .. import purpose as purpose_mod
        from ..studio import H
        from .analyze import Measurement, analyze
        st, p = self.st, self.p
        t0 = time.time()
        h = _h(src)
        if h in self._memo:
            self.stats["memo"] += 1
            return self._memo[h]
        rid = st._load_design(src, "python")
        rec = st.recipes[rid]
        full = {**rec.defaults(), **{k: v for k, v in self.head.items() if k in rec.defaults()}}
        key = "pv-" + H(rid, full)
        view = st._k("view", key=key, recipe_id=rid, values=full, tol=0.1, edges=False, p=p, timeout=self.timeout)
        fp = self._fingerprint(view)
        geo = self._geo.get(fp)
        if geo is None:
            Ps, Ts, tf, off = [], [], [], 0
            for m in view.get("mesh") or []:
                P = _decode(m["positions"], np.float32).reshape(-1, 3).astype(float)
                T = _decode(m["indices"], np.uint32).reshape(-1, 3).astype(np.int64)
                Ps.append(P)
                Ts.append(T + off)
                tf += [m.get("feature") or "part"] * len(T)
                off += len(P)
            metrics = st._k("critique_metrics", key=key, recipe_id=rid, values=full, tol=0.1,
                            product_class=self.product_class, p=p, timeout=self.timeout)
            geo = {"P": np.concatenate(Ps), "T": np.concatenate(Ts), "tf": tf, "metrics": metrics}
            try:
                geo["mesh"] = mesh_integrity(geo["P"], geo["T"])
            except Exception:                                   # noqa: BLE001 - unmeasured: gate() says so
                geo["mesh"] = {"self_x": None, "closed": []}
            self._geo[fp] = geo
            self.stats["measured"] += 1
        else:
            self.stats["geometry_reused"] += 1
        zones = []
        try:
            from .. import appearance
            zones = appearance.declared(rec, full)
        except Exception:                                      # noqa: BLE001 - no zones is a deficit, not an error
            zones = []
        a = analyze(Measurement(geo["P"], geo["T"], tri_feature=geo["tf"], metrics=geo["metrics"], zones=zones,
                                purpose=self.purpose, product_class=self.product_class,
                                extra={"texture_features": self.texture}), weights=self.weights)
        a.measures["surface_mix"] = geo["metrics"].get("surface_mix") or {}     # what the operators' preconditions read
        brep = {"valid": bool(row.get("ok", True)), "solids": row.get("solids", getattr(rec, "solids", 1)),
                "expected_solids": getattr(rec, "solids", 1), "volume_mm3": view.get("volume_mm3", 0.0)}
        rows = checks_mod.build(rec, view, {"brep": brep, "interface_audit": view.get("interface_audit") or []},
                                {"purpose": "model", "process": purpose_mod.process(p)}, None)
        sig = view.get("signature") or {}
        walls = geo["metrics"].get("walls") or {}
        statics = view.get("statics") or {}
        sids = [f"statics.{c['id']}" for c in statics.get("checks") or [] if isinstance(c, dict) and c.get("id")]
        if "tip_force_n" in statics:
            sids.append("statics.stability")
        out = Evaluation(ok=True, analysis=a, checks=rows, frozen={k: sig[k] for k in self.frozen if k in sig},
                         wall_mm=walls.get("p2_mm"), bbox=tuple(map(tuple, view["bbox"])) if view.get("bbox") else None,
                         seconds=round(time.time() - t0 + float(row.get("seconds") or 0), 2),
                         extra={"signature": sig, "statics_ids": sids, "fingerprint": fp,
                                "integrity": integrity(geo["metrics"], geo.get("mesh"))})
        self._memo[h] = out
        return out

    final_base = True                     # final_check(base) is the reference for final_check(result)
    verifies_landing = True               # refine() builds and gates the source that lands (verify_landing)

    def final_check(self, source: str) -> Evaluation | None:
        """The checks the pipeline runs on an exported design, on this source: STL export at the pipeline's
        tolerance, its mesh audit (closed, manifold) and STL-to-CAD volume, and FreeCAD's re-import of the STEP when
        FreeCAD is installed. None when it cannot run (the engine then keeps its result as measured)."""
        import shutil
        import tempfile as _tf
        from pathlib import Path as _P
        from .. import cad_bridges, checks as checks_mod
        from .. import purpose as purpose_mod
        from ..studio import H, STL_TOL
        h = "final-" + _h(source)
        if h in self._memo:
            return self._memo[h]
        st, p = self.st, self.p
        tmp = _P(_tf.mkdtemp(prefix="form-refine-final-"))
        try:
            rid = st._load_design(source, "python")
            rec = st.recipes[rid]
            full = {**rec.defaults(), **{k: v for k, v in self.head.items() if k in rec.defaults()}}
            key = "pv-" + H(rid, full)
            r = st._k("export", key=key, recipe_id=rid, values=full, out_dir=str(tmp), name="refine",
                      orientation=p.get("orientation") or "as_modelled", tol=STL_TOL, p=p, timeout=300)
            a = st._k("analyse", key=key, recipe_id=rid, values=full, stl_path=str(r["stl"]), nozzle=0.4,
                      envelope=[1e6, 1e6, 1e6], orientation=p.get("orientation") or "as_modelled", p=p, margin=0.0,
                      timeout=300)
            summary = st._k("summary", key=key, recipe_id=rid, values=full, tol=0.1, p=p, timeout=300)
            rows = checks_mod.build(rec, summary, a, {"orientation": p.get("orientation"), "purpose": "model",
                                                      "process": purpose_mod.process(p)}, None)
            fc = st._freecad()
            if fc and r.get("step"):
                res = cad_bridges.freecad_recheck(fc, _P(r["step"]), timeout=120)
                rows.append(cad_bridges.recheck_item(res, a["brep"]["volume_mm3"], summary["bbox"]))
            out = Evaluation(ok=True, checks=rows, analysis=None)
        except Exception as e:                                    # noqa: BLE001 - not checked: say so, keep going
            out = None
            self.stats["final_error"] = f"{type(e).__name__}: {e}"[:200]
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self._memo[h] = out
        return out

    def prime(self, src: str) -> None:
        """Build a source once so its features' checkpoints exist for the candidates (a wrapped Recipe's stages)."""
        from ..studio import H
        try:
            rid = self.st._load_design(src, "python")
            rec = self.st.recipes[rid]
            full = {**rec.defaults(), **{k: v for k, v in self.head.items() if k in rec.defaults()}}
            self.st._k("summary", key="pv-" + H(rid, full), recipe_id=rid, values=full, tol=0.1, p=self.p,
                       timeout=600)
        except Exception:                                         # noqa: BLE001 - the candidates build it then
            pass

    def measure_base(self, src: str) -> Evaluation:
        """The base design measured from its own build (the head's, already in the kernel's cache): no candidate
        build. A source that is not the head's (a wrapped Recipe) is built once here. base_build_s: the head's own
        build time on this machine, the pace the time budgets scale with (scaled_budget)."""
        try:
            t = (self.st.head_summary(self.p).get("timing") or {})
            self.base_build_s = float(t.get("total_s") or t.get("build_s") or 0.0) or None
        except Exception:                                         # noqa: BLE001 - no pace known: the fixed budgets
            self.base_build_s = None
        self.workers = max(1, int(getattr(self.st.kernel, "size", 1) or 1))
        try:
            return self._measure(src, {"ok": True})
        except Exception as e:                                    # noqa: BLE001 - reported as a base that did not build
            return Evaluation(ok=False, error=f"{type(e).__name__}: {e}"[:300])

    def evaluate(self, sources, timeout=None):
        """Build and measure the batch. With timeout, the engine waits that long (wall clock) and counts what has
        not finished as over budget; that work runs on in its kernel workers and its results are dropped. The wait is
        at least what the batch needs at this machine's measured pace (scaled_budget), for every caller."""
        if timeout and self.base_build_s:
            timeout = scaled_budget(float(timeout), self.base_build_s, self.purpose, len(sources), self.workers)
        self.timeout = max(15.0, float(timeout)) if timeout else 180.0
        self._gen += 1
        gen = self._gen
        results: list = [None] * len(sources)
        todo = []
        for i, s in enumerate(sources):
            if _h(s) in self._memo:
                self.stats["memo"] += 1
                results[i] = self._memo[_h(s)]
            else:
                todo.append(i)
        if todo:
            sub: list = [None] * len(todo)
            th = threading.Thread(target=self._batch, args=([sources[i] for i in todo], sub, gen), daemon=True,
                                  name="refine-batch")
            th.start()
            th.join(None if timeout is None else max(1.0, float(timeout)))
            if th.is_alive():
                self.close()                 # what is left of the batch is stale: nothing more starts or is measured
            for k, i in enumerate(todo):
                results[i] = sub[k]
        return [r if r is not None else Evaluation(ok=False, error=OVER_BUDGET) for r in results]

    def close(self) -> None:
        """Make every batch still running stale (the engine stopped waiting for it, or the run is over): a stale
        batch starts no more candidate builds and measures nothing it gets back, so an abandoned batch does not hold
        a kernel worker or the server's interpreter while the next design builds. A build already in a kernel worker
        finishes there (stopping it would kill the worker and its cache)."""
        self._gen += 1

    def _batch(self, sources, results, gen=None):
        from concurrent.futures import ThreadPoolExecutor
        from .. import candidates
        from ..studio import StudioError
        labels = [f"refine {i}" for i in range(len(sources))]
        gen = self._gen if gen is None else gen

        def one(i):
            # one candidate per call, so a quick one (a material edit) lands while a slow fillet still builds
            if gen != self._gen:
                return
            try:
                r = candidates.run(self.st, [{"label": labels[i], "source": sources[i]}], project=self.p["id"],
                                   keep="none", sweep=False, product_class=self.product_class, by="refine")
                rows = r["ranking"]
            except StudioError as e:
                rows = e.extra.get("ranking") or []
            row = next((x for x in rows if x.get("label") == labels[i]), {})
            notes = row.get("notes") or []
            gone = {f.strip() for n in notes if str(n).startswith("feature(s) skipped: ")
                    for f in str(n)[len("feature(s) skipped: "):].split(",")}
            if not row.get("ok") and gone and gone <= self.skipped and not row.get("error"):
                row = {**row, "ok": True}            # only what the head leaves out already
            if not row.get("ok"):
                err = row.get("error") or {}
                results[i] = Evaluation(ok=False, error=(err.get("message") if isinstance(err, dict) else str(err))
                                        or "; ".join(row.get("notes") or []) or "did not build")
                return
            if gen != self._gen:                                 # stale: its result is dropped unmeasured
                return
            try:
                results[i] = self._measure(sources[i], row)
            except Exception as e:                               # noqa: BLE001 - a candidate that cannot be measured
                results[i] = Evaluation(ok=False, error=f"{type(e).__name__}: {e}"[:300])
        pool = getattr(self.st.kernel, "size", 1)
        try:
            with ThreadPoolExecutor(max_workers=max(1, min(len(sources), pool))) as ex:
                list(ex.map(one, range(len(sources))))
        except RuntimeError as e:
            # the process is exiting while a background refinement still runs (this is a daemon thread): no more
            # candidates can start, and nobody waits for the batch; what did not build stays "over the time budget"
            if "interpreter shutdown" not in str(e):
                raise


def style_of(p: dict | None, style: str | None = None) -> str:
    """The style refinement works in: the one asked for (a style id or words naming one), else the one the brief's own
    style line names (design_brief style=...), else "neutral". Never inferred from a design's name or product class
    (a windshield phone holder and a wooden spoon rest are not "clean consumer" products). Raises ValueError for a
    style that names none."""
    if style:
        if style in styles_mod.STYLES:
            return style
        got = styles_mod.detect(style)
        if not got:
            raise ValueError(f"No refinement style “{style}”. Styles: " + ", ".join(styles_mod.STYLES) + ".")
        return got
    line = (((p or {}).get("design") or {}).get("brief") or {}).get("style") or ""
    return (styles_mod.detect(str(line)) if line else None) or styles_mod.DEFAULT


def prepare(st, pid: str, refine=None, style: str | None = None,
            game: dict | None = None, auto: bool = False) -> tuple[Design | None, Evaluator | None, str]:
    """(design, evaluator, why not) for a project's head revision. A plain Recipe is wrapped first
    (form/refine/adapter.py), so design.source is the source the refine features go into. auto: a refinement that
    lands on its own (form/refine/jobs.py): features whose source gives no role are frozen too, so only what the
    agent marked as free to change may change."""
    from .. import critique
    from . import adapter
    from .analyze import texture_features
    from . import FROZEN_ROLES
    p = st.load(pid)
    src = st.source_text(p) or ""
    on, why = enabled(getattr(st, "cfg", {}), src, asked(p, refine), is_game(p, src))
    if not on:
        return None, None, why
    kind, _why = kind_of(src)
    if kind == "recipe":
        src = adapter.wrap(src)
    feats = parse_features(src)
    frozen = {k for k, f in feats.items() if f.get("role") in FROZEN_ROLES}
    unlabelled = {k for k, f in feats.items() if f.get("role") != REFINE_ROLE and not f.get("role_given", True)}
    if auto:
        frozen |= unlabelled
    brief = (p.get("brief") or {}).get("text", "") or ""
    pc = critique.product_class(p)
    try:
        sty = style_of(p, style)
    except ValueError as e:
        return None, None, str(e)
    if kind == "cage":                          # a cage: Blender replays it, a quick bake per candidate, one full bake
        from .game_eval import GameEvaluator
        ev = GameEvaluator(st, p, pc, frozen=frozen, **(game or {}))
    else:
        ev = StudioEvaluator(st, p, pc, frozen=frozen, texture=texture_features(feats))
    ev.weights = styles_mod.deficit_weights(sty)
    d = Design(source=src, purpose=ev.purpose, values=st.rev(p)["values"], brief=brief, product_class=pc, style=sty,
               features=feats, head=p["head"], also_frozen=unlabelled if auto else set())
    return d, ev, ""


def _base_for(d: Design, ev: Evaluator, base: Evaluation) -> None:
    """What the operators read from the base build: frozen boxes, the box, the base's check ids."""
    if not base.ok:
        return
    sig = base.extra.get("signature") or {}
    d.frozen_boxes = {k: (tuple(sig[k]["lo"]), tuple(sig[k]["hi"])) for k in d.frozen if k in sig}
    d.bbox = base.bbox
    d.checks = {c["id"]: c.get("status") for c in base.checks or [] if isinstance(c, dict) and c.get("id")}
    for k in base.extra.get("statics_ids") or []:
        d.checks[k] = next((c.get("status") for c in base.checks or [] if f"statics.{c.get('id')}" == k), "PASS")


def refine(st, pid: str, refine=None, style: str | None = None, budget_s: float | None = None, commit: bool = True,
           ops: list | None = None, ledger: Ledger | None = None, progress=None, cancel=None,
           game: dict | None = None, before_commit=None, auto: bool = False) -> dict:
    """Refine a project's head revision. With commit, the kept steps land as one new revision "Refined: N changes"
    (origin "refine"), with what each change was in the revision's "refine" record; nothing is committed when no
    step was kept or the head moved meanwhile. before_commit(): called once the result is ready and before it
    lands; False holds it back (form/refine/jobs.py waits there while an agent is working on the design).
    auto: the result lands without anyone picking it (form/refine/jobs.py, only when the person turned automatic
    refinement on): features without a role are frozen, the operators in AUTO_EXCLUDED never run, and the brief's
    requirements (the proof sheet) must not regress, else the steps are taken out until they do not."""
    d, ev, why = prepare(st, pid, refine, style, game, auto=auto)
    if d is None:
        return {"project": pid, "skipped": why}
    # the head the source was read from: an edit that lands while refine runs makes the commit below refuse (409)
    # rather than put a refinement of the old source on top of it
    head = d.head
    p = st.load(pid)
    t0 = time.monotonic()
    emit = progress or (lambda e: None)
    emit({"kind": "refine_base", "text": "Measuring the design"})
    from . import adapter
    head_src = st.source_text(p, head) or ""
    wrapped = adapter.is_wrapped(d.source) and d.source != head_src
    # a wrapped Recipe has the head's geometry: measure the head's own build (in the kernel's cache), not a new one
    measured = head_src if wrapped else d.source
    base = ev.measure_base(measured) if hasattr(ev, "measure_base") else ev.evaluate([measured])[0]
    _base_for(d, ev, base)
    prime_s = 0.0
    if wrapped and base.ok and hasattr(ev, "prime"):
        # once per design: the wrapped skeleton is built so its stages are checkpoints every candidate loads (a
        # Recipe's own build time, which the time budget below does not count)
        emit({"kind": "refine_base", "text": "Preparing the design for refine features"})
        t1 = time.monotonic()
        ev.prime(d.source)
        prime_s = time.monotonic() - t1
    led = ledger if ledger is not None else Ledger.open()
    total = engine_budget(d.purpose) if budget_s is None else float(budget_s)
    reserve = FINAL_RESERVE_S if getattr(ev, "final_base", False) else 0.0   # the exported-mesh check of the result
    if auto:
        ops = [o for o in (all_operators() if ops is None else ops) if o.name not in AUTO_EXCLUDED]
    try:
        r = search(d, ev, ops=ops, ledger=led, budget_s=max(0.0, total - reserve - (time.monotonic() - t0 - prime_s)),
                   base=base, progress=progress, cancel=cancel)
    finally:
        if hasattr(ev, "close"):
            ev.close()                       # nothing of the search runs on behind the result (or the next build)
    r["prime_s"] = round(prime_s, 2)
    r["wrapped"] = wrapped
    r["budget_s"] = total
    r["wall_s"] = round(time.monotonic() - t0, 2)
    r["base_s"] = round(base.seconds, 2)
    r.update(project=pid, from_rev=head, measure=getattr(ev, "stats", None), auto=auto)
    if auto and r["changed"] and not (cancel is not None and cancel()):
        emit({"kind": "refine_contract", "text": "Checking the brief's requirements"})
        _contract_trim(st, p, measured, r)
    if r["changed"] and getattr(ev, "verifies_landing", False) and not (cancel is not None and cancel()):
        emit({"kind": "refine_verify", "text": "Building the result as it will land"})
        src, kept, dropped = verify_landing(ev, base, r["source"], r["applied"], d.purpose, d.source)
        if dropped:
            r["verify_note"] = "took out " + ", ".join(f"{o} ({w})" for o, w in dropped)
            r.update(source=src, applied=kept, changed=bool(kept))
            if not kept:
                r["stopped"] = "the result as it lands failed a gate: " + dropped[0][1]
    if commit and r["changed"] and before_commit is not None and not (cancel is not None and cancel()):
        if not before_commit():
            r["held"] = True
            return r
    if commit and r["changed"] and not (cancel is not None and cancel()):
        n = len(r["applied"])
        note = f"Refined: {n} change{'s' if n != 1 else ''} (" + ", ".join(a["label"] for a in r["applied"]) + ")"
        try:
            q = st.update_design(st.load(pid), r["source"], note, None, "refine", head, "python")
            r["head"] = q["head"]
            record_revision(st, pid, q["head"], {"from_rev": head, "style": r.get("style"),
                                                 "steps": r["applied"], "base": r.get("base"), "final": r.get("final")})
        except Exception as e:                                   # noqa: BLE001 - the head moved, or it did not build
            public = getattr(e, "public", None)
            r["commit_error"] = {**(public() if callable(public) else {"message": str(e)}),
                                 "status": getattr(e, "status", None)}
    return r


def record_revision(st, pid: str, n: int, meta: dict) -> None:
    """Keep what a refine (or undo) revision changed on that revision (rev["refine"])."""
    with st.lock(pid):
        p = st.load(pid)
        for rev in p["revisions"]:
            if rev["n"] == n:
                rev["refine"] = json.loads(json.dumps(meta, default=str))
        st.save(p)


# ---- the brief's contract as a gate ------------------------------------------------------------------------------------

CONTRACT_TIMEOUT_S = 120.0


def _built(st, p: dict, source: str) -> tuple[str, object, dict, str]:
    """(recipe id, recipe, values, kernel key) of a source built with the head's values."""
    from ..studio import H
    rid = st._load_design(source, "python")
    rec = st.recipes[rid]
    head = st.rev(p)["values"]
    full = {**rec.defaults(), **{k: v for k, v in head.items() if k in rec.defaults()}}
    return rid, rec, full, "pv-" + H(rid, full)


def contract_rows(st, p: dict, source: str, timeout: float = CONTRACT_TIMEOUT_S) -> list | None:
    """The brief's proof sheet rows (form/contract.py) measured on a source built with the head's values; None when
    the design has no contract. Raises when it cannot be measured."""
    from .. import contract
    c = contract.of(p)
    if not c:
        return None
    rid, rec, full, key = _built(st, p, source)
    meta = getattr(type(rec), "_form_meta", {}) or {}
    feats = [{"id": f.id, "label": getattr(f, "label", "") or "", "role": getattr(f, "role", ""),
              "expects": (meta.get(f.id) or {}).get("expects") or []} for f in getattr(rec, "features", None) or []]
    asserts = contract.assign(c.get("assertions") or [], feats)
    r = st._k("prove", key=key, recipe_id=rid, values=full, assertions=asserts, p=p, rev=p["head"], timeout=timeout)
    return r["rows"]


def contract_regressions(base: list | None, cand: list | None) -> list[str]:
    """The requirements a candidate no longer meets: every row that PASSes on the base must PASS on the candidate,
    and the FAIL count must not rise. [] when nothing regressed (or there is no contract)."""
    if base is None:
        return []
    if cand is None:
        return ["the brief's requirements could not be measured on the candidate"]
    by = {(r.get("id") or r.get("requirement")): r for r in cand}
    out = [f"{r.get('requirement')} (measured {(by.get(r.get('id') or r.get('requirement')) or {}).get('measured_text') or (by.get(r.get('id') or r.get('requirement')) or {}).get('measured')})"
           for r in base if r.get("status") == "PASS"
           and (by.get(r.get("id") or r.get("requirement")) or {}).get("status") != "PASS"]
    nb, nc = sum(1 for r in base if r.get("status") == "FAIL"), sum(1 for r in cand if r.get("status") == "FAIL")
    if nc > nb and not out:
        out.append(f"{nc} requirement(s) of the brief fail, the base had {nb}")
    return ["brief: no longer met: " + x for x in out]


def _undo_applied(src: str, a: dict) -> str:
    from ..featureprog import delete_feature
    if a.get("feature"):
        return delete_feature(src, a["feature"])
    if a.get("edit"):
        return undo_edit(src, a["edit"])
    return src


def _contract_trim(st, p: dict, base_src: str, r: dict) -> None:
    """Automatic refinement: take steps out of r (the last first) until the brief's proof sheet does not regress; no
    step lands when it cannot be measured. Writes r["contract"] and, when steps were taken out, r["contract_note"]."""
    from .. import contract
    if not contract.of(p):
        return
    try:
        base_rows = contract_rows(st, p, base_src)
    except Exception as e:                                          # noqa: BLE001 - not measured: nothing lands
        r.update(changed=False, applied=[], source=base_src,
                 stopped=f"the brief's requirements could not be measured on the design ({type(e).__name__}: {e})"[:300])
        return
    src, applied, dropped = r["source"], list(r["applied"]), []
    while applied:
        try:
            bad = contract_regressions(base_rows, contract_rows(st, p, src))
        except Exception as e:                                      # noqa: BLE001
            bad = [f"brief: not measured ({type(e).__name__}: {e})"[:200]]
        if not bad:
            break
        last = applied.pop()
        try:
            src = _undo_applied(src, last)
        except Exception:                                           # noqa: BLE001 - cannot take it out alone: none
            applied, src = [], base_src
        dropped.append((last.get("operator"), bad[0]))
    r["contract"] = "held" if applied else "nothing kept"
    if dropped:
        r["contract_note"] = "took out " + ", ".join(f"{o} ({w})" for o, w in dropped)
    r.update(source=src if applied else base_src, applied=applied, changed=bool(applied))
    if not applied:
        r["stopped"] = "every step regressed a requirement of the brief: " + (dropped[0][1] if dropped else "")


# ---- proposals: candidates the agent or the person picks (refine_design action="propose" / "apply") ---------------

PROPOSALS = "refine_proposals.json"
PROPOSE_MAX = 8                    # candidates built per proposal run
PROPOSE_BUDGET_S = 90.0            # seconds the builds of one proposal run may take


def _proposals_path(st, pid: str):
    return st.dir(pid) / PROPOSALS


def read_proposals(st, pid: str) -> dict | None:
    try:
        return json.loads(_proposals_path(st, pid).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_proposals(st, pid: str, rec: dict) -> None:
    from .. import fsutil
    f = _proposals_path(st, pid)
    tmp = f.with_name(f".{PROPOSALS}.{uuid.uuid4().hex[:6]}.tmp")
    tmp.write_text(json.dumps(rec, indent=1, default=str), encoding="utf-8")
    fsutil.replace(tmp, f)


def _sha(text: str) -> str:
    return hashlib.sha1((text or "").encode()).hexdigest()[:16]


def _measured(base: Evaluation, cand: Evaluation) -> dict:
    """What a candidate changed, measured on the kernel's solids: volume, area, faces, size, thinnest wall, and the
    checks whose status moved."""
    fb, fc = base.extra.get("fingerprint"), cand.extra.get("fingerprint")
    out: dict = {}
    if fb and fc:
        out["volume_mm3"] = [fb[0], fc[0]]
        out["volume_change_mm3"] = round(fc[0] - fb[0], 3)
        out["area_mm2"] = [fb[1], fc[1]]
        out["faces"] = [fb[2], fc[2]]
        out["size_mm"] = [[round(f[4][3 + i] - f[4][i], 3) for i in range(3)] for f in (fb, fc) if len(f[4]) == 6]
    if base.wall_mm is not None or cand.wall_mm is not None:
        out["thinnest_wall_mm"] = [base.wall_mm, cand.wall_mm]
    if base.checks is not None and cand.checks is not None:
        by = {c["id"]: c.get("status") for c in cand.checks}
        moved = [{"check": c.get("label") or c["id"], "from": c.get("status"), "to": by.get(c["id"])}
                 for c in base.checks if by.get(c["id"]) != c.get("status")]
        out["checks"] = moved or "unchanged"
    return out


from ..render import CLAY, _hex_rgb, with_looks  # noqa: E402,F401  (the looks of a proposal's picture: form/render.py)


def _render(st, p: dict, source: str, highlight: str | None, title: str, path) -> str | None:
    """A PNG of a source built with the head's values (the change picked out), drawn in the source's own appearance
    (with_looks: a material proposal shows the zones it proposes), or None when it cannot be drawn."""
    from .. import render as rendering
    try:
        rid, rec, full, key = _built(st, p, source)
        v = st._k("view", key=key, recipe_id=rid, values=full, tol=0.1, p=p, timeout=180)
        feats = [{"id": f.id, "label": f.label} for f in getattr(rec, "features", None) or []]
        hl = highlight if highlight in {f["id"] for f in feats} else None
        v = with_looks(v, p, hl)
        png = rendering.render_png(v, feats, "iso", hl, size=(640, 460), title=title)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png)
        return str(path)
    except Exception:                                               # noqa: BLE001 - a proposal without a picture
        return None


def propose(st, pid: str, style: str | None = None, budget_s: float | None = None, ops: list | None = None,
            ledger: Ledger | None = None, render: bool = True, progress=None, limit: int = PROPOSE_MAX) -> dict:
    """Candidate refine changes for the head, built and measured, nothing saved to the design: the head stays as it
    is. Each operator that applies is tried alone on the head; a candidate is offered only when every gate holds
    (it builds, the checks do not get worse, the faces of fit, access, mechanism and interface features are
    unchanged, the walls hold, the brief's requirements do not regress) and lowers the measured deficit. Each
    proposal has a name (apply it with apply_proposals), what it is and why, the measured change (deficits, volume,
    faces, size, checks) and a picture.
    The proposals are kept in <project>/refine_proposals.json for the head they were made for."""
    from ..studio import StudioError
    from . import adapter
    emit = progress or (lambda e: None)
    d, ev, why = prepare(st, pid, PROPOSE, style)
    if d is None:
        raise StudioError(f"No refinement proposals for this design: {why}.", "")
    p = st.load(pid)
    head = d.head
    t0 = time.monotonic()
    head_src = st.source_text(p, head) or ""
    wrapped = adapter.is_wrapped(d.source) and d.source != head_src
    measured_src = head_src if wrapped else d.source
    emit({"kind": "refine_base", "text": "Measuring the design"})
    base = ev.measure_base(measured_src) if hasattr(ev, "measure_base") else ev.evaluate([measured_src])[0]
    _base_for(d, ev, base)
    out = {"project": pid, "rev": head, "style": d.style, "proposals": [], "rejected": [], "wrapped": wrapped}
    if not base.ok or base.analysis is None:
        out["stopped"] = f"the design did not build: {base.error}"
        return out
    if wrapped and hasattr(ev, "prime"):
        emit({"kind": "refine_base", "text": "Preparing the design for refine features"})
        ev.prime(d.source)
    led = ledger if ledger is not None else Ledger.open()
    want = ("cage", "material") if d.purpose == "game" else ("cad", "material")
    pool = sorted((o for o in (all_operators() if ops is None else ops) if o.domain in want), key=lambda o: o.name)
    root = State(d.source, d, base, [], 0.0)
    cands, seen = [], {_h(d.source)}
    for op in pool:
        ok, _w = op.check(d, base.analysis)
        if not ok:
            continue
        pr = _priority(op, base.analysis, d.style, led, d.product_class)
        if pr <= 0:
            continue
        made = _apply(root, op, d.style, FEATURE_BUDGET_S)
        if made is None or _h(made[0]) in seen:
            continue
        seen.add(_h(made[0]))
        cands.append((pr, op, *made))
    cands.sort(key=lambda c: (-c[0], c[1].name))
    cands = cands[:max(1, int(limit))]
    out["tried"] = [c[1].name for c in cands]
    if not cands:
        out["stopped"] = "no refine operator applies to this design"
        return out
    emit({"kind": "refine_try", "round": 1, "operators": [c[1].name for c in cands],
          "labels": [c[3].label or c[1].label or c[1].name for c in cands]})
    try:
        evals = ev.evaluate([c[2] for c in cands], timeout=PROPOSE_BUDGET_S if budget_s is None else budget_s)
    finally:
        if hasattr(ev, "close"):
            ev.close()
    from .. import contract
    base_rows = None
    if contract.of(p):
        emit({"kind": "refine_contract", "text": "Checking the brief's requirements"})
        try:
            base_rows = contract_rows(st, p, measured_src)
        except Exception as e:                                      # noqa: BLE001 - said on each proposal
            out["contract"] = f"the brief's requirements could not be measured on the head: {type(e).__name__}: {e}"[:300]
    from ..featureprog import method_spans
    pics = st.dir(pid) / "artifacts" / "refine"
    for (_pr, op, src, patch, fid), e in zip(cands, evals):
        name = fid or f"refine_{op.name}"
        label = patch.label or op.label or op.name.replace("_", " ").capitalize()
        why = gate(base, e, d.purpose, ev.budgets) if e.ok and e.analysis is not None else \
            [f"build: {e.error or 'not measured'}"]
        if not why and e.analysis.total >= base.analysis.total:
            why = [f"no measured gain: deficit {base.analysis.total:.3f} to {e.analysis.total:.3f}"]
        if not why and base_rows is not None:
            try:
                why = contract_regressions(base_rows, contract_rows(st, p, src))
            except Exception as x:                                  # noqa: BLE001
                why = [f"brief: not measured ({type(x).__name__}: {x})"[:200]]
        if why:
            out["rejected"].append({"name": name, "operator": op.name, "label": label, "why": why})
            continue
        deltas = {k: round(base.analysis.deficits.get(k, 0) - v, 4) for k, v in e.analysis.deficits.items()
                  if abs(base.analysis.deficits.get(k, 0) - v) >= 0.005}
        doc = (patch.reason + " " if patch.reason else "") + "[" + _delta_text_steps(
            Step(op.name, fid, label, patch.reason, patch.params, base.analysis.total, e.analysis.total, deltas,
                 float(op.cost), op.domain)) + "]"
        if fid:
            sp = method_spans(src).get(fid)
            code = textwrap.dedent("\n".join(src.splitlines()[sp[0] - 1:sp[1]])) if sp else ""
            change = {"fid": fid, "code": code, "after": patch.after or ""}
        else:
            change = {"edit": edit_record(d.source, src, op.domain), "result": src}
        item = {"name": name, "operator": op.name, "label": label, "reason": patch.reason, "doc": doc,
                "kind": "feature" if fid else ("ops" if change.get("edit", {}).get("ops") is not None else "edit"),
                "domain": op.domain, "params": patch.params,
                "deficit": [round(base.analysis.total, 4), round(e.analysis.total, 4)], "deficits": deltas,
                "measured": _measured(base, e), "automatic": op.name not in AUTO_EXCLUDED,
                **({"brief": "every requirement still met"} if base_rows is not None else {}),
                **({"code": change["code"]} if fid else {}), "change": change}
        if render:
            item["render"] = _render(st, p, src, fid, f"{p['name']} - r{head:02d} + {label} (proposal, not saved)",
                                     pics / f"r{head:02d}-{name}.png")
        out["proposals"].append(item)
    out["proposals"].sort(key=lambda x: x["deficit"][1])
    if render and out["proposals"]:
        out["render_head"] = _render(st, p, measured_src, None, f"{p['name']} - r{head:02d} (as it is)",
                                     pics / f"r{head:02d}-head.png")
    out["seconds"] = round(time.monotonic() - t0, 2)
    _write_proposals(st, pid, {"rev": head, "source": d.source, "head_sha": _sha(head_src), "style": d.style,
                               "ts": time.time(), "proposals": out["proposals"], "rejected": out["rejected"],
                               "base": {"total": base.analysis.total, "deficits": base.analysis.deficits}})
    return out


def public_proposals(rec: dict | None) -> list:
    """The proposals without what apply needs internally (the stored change)."""
    return [{k: v for k, v in x.items() if k != "change"} for x in (rec or {}).get("proposals") or []]


def _gate_together(st, p: dict, pid: str, rec: dict, src: str) -> list[str]:
    """Why the picked proposals may not land ([] when every gate holds on the source as it lands)."""
    from .. import contract
    from ..studio import StudioError
    from . import adapter
    d, ev, why = prepare(st, pid, PROPOSE, rec.get("style"))
    if d is None:
        raise StudioError(f"Refinement cannot run on this design: {why}.", "")
    head_src = st.source_text(p) or ""
    measured_src = head_src if (adapter.is_wrapped(d.source) and d.source != head_src) else d.source
    try:
        base = ev.measure_base(measured_src) if hasattr(ev, "measure_base") else ev.evaluate([measured_src])[0]
        if adapter.is_wrapped(d.source) and d.source != head_src and hasattr(ev, "prime"):
            ev.prime(d.source)
        cand = ev.evaluate([src], timeout=PROPOSE_BUDGET_S)[0]
    finally:
        if hasattr(ev, "close"):
            ev.close()
    bad = gate(base, cand, d.purpose, ev.budgets) if cand.ok and cand.analysis is not None else \
        [f"build: {cand.error or 'not measured'}"]
    if not bad and contract.of(p):
        try:
            bad = contract_regressions(contract_rows(st, p, measured_src), contract_rows(st, p, src))
        except Exception as x:                                      # noqa: BLE001
            bad = [f"brief: not measured ({type(x).__name__}: {x})"[:200]]
    return bad


def apply_proposals(st, pid: str, names: list, expect_head: int | None = None, origin: str = "agent") -> dict:
    """Land the named proposals (and only those) as one new revision "Refined: N changes", each a named refine feature
    (or recorded edit) that refine_design(action="undo") takes out again. The proposals must be for the head as it
    is (a design that moved on is refused: propose again). The result is built and gated again before it lands: the
    checks, the frozen faces and the brief's requirements; a combination that fails a gate is refused with why."""
    from ..featureprog import insert_feature
    from ..studio import StudioError
    rec = read_proposals(st, pid)
    if not rec or not rec.get("proposals"):
        raise StudioError("There are no refinement proposals for this design.",
                          "refine_design(project, action=\"propose\") makes them.")
    p = st.load(pid)
    if p["head"] != rec.get("rev") or _sha(st.source_text(p) or "") != rec.get("head_sha"):
        raise StudioError(f"The proposals were made for r{int(rec.get('rev') or 0):02d}; the design is at "
                          f"r{p['head']:02d} now.", "Propose again (refine_design action=\"propose\").",
                          status=409, head=p["head"])
    if expect_head is not None and int(expect_head) != p["head"]:
        raise StudioError(f"The design is at r{p['head']:02d}, not r{int(expect_head):02d}.", "Read it again.",
                          status=409, head=p["head"])
    names = [str(n) for n in dict.fromkeys(names or []) if str(n).strip()]
    by = {x["name"]: x for x in rec["proposals"]}
    unknown = [n for n in names if n not in by]
    if not names or unknown:
        raise StudioError(("No proposal " + ", ".join(f"“{n}”" for n in unknown) + ".") if unknown else
                          "Name the proposals to apply.", "Proposals: " + ", ".join(by) + ".")
    src = rec["source"]
    # source edits (materials, cage ops) first, while the text they were recorded on is still there; then features
    for n in sorted(names, key=lambda n: 0 if by[n]["change"].get("edit") else 1):
        ch = by[n]["change"]
        try:
            if ch.get("fid"):
                src = insert_feature(src, ch["fid"], ch["code"], after=ch.get("after") or "")
                src = _redoc(src, ch["fid"], by[n].get("doc") or by[n].get("reason") or "")
            elif ch.get("edit", {}).get("ops") is not None:
                from .ops_cage import refine_ops_of, with_refine_ops
                src = with_refine_ops(src, refine_ops_of(src) + list(ch["edit"]["ops"]))
            elif src == rec["source"] and ch.get("result"):
                src = ch["result"]                                  # the first edit: exactly the candidate's text
            else:
                e = ch.get("edit") or {}
                if not e.get("before") or e["before"] not in src:
                    raise ValueError("it edits the same text as another proposal")
                src = src.replace(e["before"], e["after"], 1)
        except Exception as x:                                      # noqa: BLE001
            raise StudioError(f"“{by[n]['label']}” cannot be applied together with the others: {x}.",
                              "Apply it alone, or propose again after the first ones land.")
    # built and gated as it lands, one or several: the doc is rewritten into each feature (so it is built again)
    # and several make a source none of them was alone
    bad = _gate_together(st, p, pid, rec, src)
    if bad:
        raise StudioError("Those proposals do not pass together: " + "; ".join(bad[:3]) + ".",
                          "Apply fewer of them, or one at a time.", gate=bad)
    steps = []
    for n in names:
        x = by[n]
        ch = x["change"]
        steps.append({"operator": x["operator"], "feature": ch.get("fid"), "id": x["name"], "kind": x["kind"],
                      "domain": x.get("domain"), "label": x["label"], "reason": x.get("reason"),
                      "params": x.get("params"), "before": x["deficit"][0], "after": x["deficit"][1],
                      "doc": x.get("doc"), "deltas": x.get("deficits") or {},
                      **({"edit": ch["edit"]} if ch.get("edit") else {})})
    note = f"Refined: {len(steps)} change{'s' if len(steps) != 1 else ''} (" + ", ".join(s["label"] for s in steps) + ")"
    q = st.update_design(p, src, note, None, origin or "agent", p["head"], "python")
    record_revision(st, pid, q["head"], {"from_rev": p["head"], "style": rec.get("style"), "steps": steps,
                                         "picked": True, "base": rec.get("base")})
    try:
        _proposals_path(st, pid).unlink()                           # they were for the revision before this one
    except OSError:
        pass
    from .. import usage_log
    for s_ in steps:
        usage_log.record("refine_keep", "refine", op=str(s_["operator"]), data_dir=st.root)
    return {"head": q["head"], "applied": [s_["id"] for s_ in steps], "note": note, "project": q}


# ---- the changes a design carries, and undo --------------------------------------------------------------------------

def changes(st, p: dict) -> list[dict]:
    """The refine changes in a project's head: every refine feature in the source, and the source edits (materials,
    cage ops) of the last refine revision that are still in it. [{"id", "label", "reason", "kind", "operator", ...}]"""
    src = st.source_text(p) or ""
    feats = parse_features(src)
    meta = None
    for rev in sorted(p.get("revisions") or [], key=lambda r: -r["n"]):
        if rev.get("refine") and rev["n"] <= p["head"]:
            meta = rev["refine"]
            break
    steps = {s.get("id") or s.get("feature"): s for s in (meta or {}).get("steps") or []}
    out = []
    for k, f in feats.items():
        if f.get("role") != REFINE_ROLE:
            continue
        s = steps.get(k) or {}
        out.append({"id": k, "label": f.get("label") or k, "reason": s.get("reason") or f.get("doc", ""),
                    "doc": f.get("doc", ""), "kind": "feature", "operator": s.get("operator") or k[len("refine_"):],
                    "deltas": s.get("deltas") or {}})
    for k, s in steps.items():
        if s.get("kind") in ("edit", "ops") and _edit_present(src, s.get("edit") or {}):
            out.append({"id": k, "label": s.get("label") or k, "reason": s.get("reason", ""), "doc": s.get("doc", ""),
                        "kind": s["kind"], "operator": s.get("operator"), "deltas": s.get("deltas") or {}})
    return out


def _edit_present(src: str, e: dict) -> bool:
    if e.get("ops") is not None:
        from .ops_cage import refine_ops_of
        return _find_run(refine_ops_of(src), e["ops"]) is not None
    return bool(e.get("after")) and e["after"] in src


def _find_run(seq: list, run: list):
    if not run:
        return None
    for i in range(len(seq) - len(run) + 1):
        if seq[i:i + len(run)] == run:
            return i
    return None


def undo_edit(src: str, e: dict) -> str:
    """The source with one recorded edit taken back (edit_record): cage ops removed from REFINE_OPS, or the block of
    lines put back as it was. Raises ValueError when the edit is not in the source any more."""
    if e.get("ops") is not None:
        from .ops_cage import refine_ops_of, with_refine_ops
        ops = refine_ops_of(src)
        i = _find_run(ops, e["ops"])
        if i is None:
            raise ValueError("those cage ops are not in REFINE_OPS any more")
        return with_refine_ops(src, ops[:i] + ops[i + len(e["ops"]):])
    if not e.get("after") or e["after"] not in src:
        raise ValueError("the edited text is not in the source any more (a later change edited it too)")
    return src.replace(e["after"], e.get("before", ""), 1)


def undo(st, pid: str, fid: str | None = None, expect_head: int | None = None) -> dict:
    """Take refine changes out again: one (fid) or all of them, as one new revision (origin "refine", so it does
    not start a refinement of its own). A wrapped Recipe with no refine feature left is unwrapped."""
    from ..featureprog import delete_feature
    from ..studio import StudioError
    from . import adapter
    p = st.load(pid)
    src = st.source_text(p) or ""
    have = changes(st, p)
    ids = [c["id"] for c in have]
    if fid is not None:
        if fid not in ids:
            raise StudioError(f"No refine change “{fid}” in this design.", "Refine changes: " + (", ".join(ids) or "none"))
        todo = [c for c in have if c["id"] == fid]
    else:
        todo = list(reversed(have))
    if not todo:
        raise StudioError("This design has no refine changes.", "")
    meta = None
    for rev in sorted(p.get("revisions") or [], key=lambda r: -r["n"]):
        if rev.get("refine"):
            meta = rev["refine"]
            break
    steps = {s.get("id") or s.get("feature"): s for s in (meta or {}).get("steps") or []}
    for c in todo:
        if c["kind"] == "feature":
            src = delete_feature(src, c["id"])
        else:
            try:
                src = undo_edit(src, (steps.get(c["id"]) or {}).get("edit") or {})
            except ValueError as e:
                raise StudioError(f"“{c['label']}” cannot be undone alone: {e}.",
                                  "Undo the later refine change first, or undo all of them.")
    src = adapter.unwrap(src)
    labels = ", ".join(c["label"] for c in todo)
    q = st.update_design(p, src, "Undid refinement: " + labels, None, "refine",
                         p["head"] if expect_head is None else expect_head, "python")
    left = [s for s in (meta or {}).get("steps") or [] if (s.get("id") or s.get("feature")) not in {c["id"] for c in todo}]
    from .. import usage_log
    for c in todo:                                            # an undone refine change, for the undo rate (form/usage_log.py)
        op = c.get("operator") or (steps.get(c["id"]) or {}).get("operator") or ""
        usage_log.record("refine_undo", "refine", op=str(op), data_dir=st.root)
    record_revision(st, pid, q["head"], {**(meta or {}), "steps": left, "undid": [c["id"] for c in todo]})
    return q


# ---- background jobs (form/refine/jobs.py keeps them per project, persisted and cancellable) --------------------------

def start(st, pid: str, refine_flag=None, **kw) -> str | None:
    """Refinement as a background job after the functional build. Returns the job id (None when it is off)."""
    from . import jobs
    return jobs.start(st, pid, refine_flag, **kw)


def status(jid: str) -> dict | None:
    from . import jobs
    return jobs.by_id(jid)
