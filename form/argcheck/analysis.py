"""Entry checks of the analysis tools: strength (strength_study, print_strength), search (optimize, inverse_design),
cost (estimate_cost, cost_compare, cost_rates), manufacturing (manufacturability, apply_fix, flat_pattern, bend_order,
cut_file_check), tolerances and drawings (tolerance_stack, drawing, check_drawing, compare_drawing), mechanisms
(motion_study, robot_files, linkage_synthesis) and boards (board_import).

Each reads what it can know without the design: keys, choices, numbers, and an argument given where the tool would not
read it (refused: it would be dropped). The accepted keys are imported from the module that reads them. What only the
design knows (a parameter, a part, a joint, a board reference) the tool checks itself after it opens the project."""
from __future__ import annotations

import math

from ..strict import strict_choice, strict_keys, strict_positive
from . import check


def _err(message: str, hint: str = ""):
    from ..studio import StudioError
    return StudioError(message, hint=hint)


def _dict(v, where: str, what: str) -> dict:
    if not isinstance(v, dict):
        raise _err(f"{where} must be an object, not {type(v).__name__}.", f"Give {where} as {what}.")
    return v


def _list(v, where: str, what: str) -> list:
    if not isinstance(v, (list, tuple)):
        raise _err(f"{where} must be a list, not {type(v).__name__}.", f"Give {where} as {what}.")
    return list(v)


def _finite(v, where: str) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise _err(f"{where}: {v!r} is not a number.", "Give a number in the documented unit.") from None
    if not math.isfinite(x):
        raise _err(f"{where}: {v!r} is not a finite number.", "Give a number in the documented unit.")
    return x


def _unused(given: dict, why: str, hint: str) -> None:
    """Arguments the tool would not read in this call: refused, each named with its keys."""
    named = [f"{k} ({', '.join(map(repr, v))})" if isinstance(v, dict) and v else k for k, v in given.items()]
    raise _err(f"{', '.join(named)}: {why}; nothing was used.", hint)


# ---- strength ------------------------------------------------------------------------------------------------------

def _fea_items(items, kinds: dict, choices: tuple, default: str | None, where: str) -> None:
    """fixtures, loads or thermal: [{"type": one of choices, ...}], each item's keys those of its type."""
    union = sorted({k for ks in kinds.values() for k in ks})
    for i, it in enumerate(_list(items, where, f'[{{"type": ..., "faces": [[x, y, z]]}}]')):
        w = f"{where}[{i}]"
        it = strict_keys(it, union, w)
        t = str(it.get("type") or default or "").lower()
        if not t:
            raise _err(f"{w}: missing 'type'.", f"Types: {', '.join(choices)}.")
        strict_choice(t, choices, f"{w}.type")
        strict_keys(it, kinds[t], f"{w} ({t})")


def _fea_material(mat, where: str) -> None:
    from ..fea import material as fmat
    if mat is None or mat == "" or isinstance(mat, str):
        return
    if not isinstance(mat, dict):
        raise _err(f"{where} is a key of the materials library (\"AL-6061\") or an object of values with their source.")
    fmat.check_given(mat, where)


def _fea_mesh(mesh, where: str) -> None:
    from ..fea import study as fstudy
    for k, v in strict_keys(mesh, fstudy.MESH_OPTIONS, where).items():
        lo, hi = fstudy.MESH_OPTIONS[k]
        x = _finite(v, f"{where}.{k}")
        if not lo <= x <= hi:
            raise _err(f"{where}.{k} = {x:g} is outside {lo:g} to {hi:g}.")


def _fea_body(args: dict, tool: str) -> None:
    from ..fea import study as fstudy
    if args.get("fixtures") is not None:
        _fea_items(args["fixtures"], fstudy.FIXTURE_KEYS, fstudy.FIXTURES, "fixed", f"{tool} fixtures")
    if args.get("loads") is not None:
        _fea_items(args["loads"], fstudy.LOAD_KEYS, fstudy.LOADS, None, f"{tool} loads")
    if args.get("thermal") is not None:
        _fea_items(args["thermal"], fstudy.THERMAL_KEYS, fstudy.THERMAL, None, f"{tool} thermal")
    if args.get("material") is not None:
        _fea_material(args["material"], f"{tool} material")
    if args.get("mesh") is not None:
        _fea_mesh(args["mesh"], f"{tool} mesh")
    if args.get("load_cases") is not None:            # [{"name", "loads": [...]}], each case's loads as loads=
        where = f"{tool} load_cases"
        for j, c in enumerate(_list(args["load_cases"], where, '[{"name": "lifting", "loads": [...]}]')):
            c = strict_keys(c, fstudy.CASE_KEYS, f"{where}[{j}]")
            if c.get("loads") is not None:
                _fea_items(c["loads"], fstudy.LOAD_KEYS, fstudy.LOADS, None, f"{where}[{j}].loads")
    if args.get("criterion"):
        from ..fea import material as fmat
        strict_choice(str(args["criterion"]), fmat.CRITERIA, f"{tool} criterion")


@check("strength_study")
def _strength_study(args: dict) -> None:
    _fea_body(args, "strength_study")
    mats = args.get("materials")
    if mats is not None:
        for k, v in _dict(mats, "strength_study materials", "{part id: material}").items():
            if not v or not isinstance(v, (str, dict)):
                raise _err(f"strength_study materials[{k!r}] is empty or not a material: give a library key or an "
                           "object of values.", "materials is {part id: material}; get_project lists the part ids.")
            _fea_material(v, f"strength_study materials[{k!r}]")


@check("print_strength")
def _print_strength(args: dict) -> None:
    from ..fea import material as fmat
    _fea_body(args, "print_strength")
    if args.get("assume") is not None:
        for k, v in strict_keys(args["assume"], [*fmat.LAYER_GIVEN, "source"], "print_strength assume").items():
            if k != "source":
                _finite(v, f"print_strength assume.{k}")


# ---- searches ------------------------------------------------------------------------------------------------------

def _vary(vary, tool: str, allow_names: bool = False) -> None:
    from ..optimize import VARY_KEYS
    for i, ax in enumerate(_list(vary, f"{tool} vary", '[{"key": "wall", "min": 1.6, "max": 4}]')):
        if allow_names and isinstance(ax, str):
            continue
        ax = strict_keys(ax, VARY_KEYS, f"{tool} vary[{i}]", required=("key",))
        for k in ("min", "max"):
            if ax.get(k) is not None:
                _finite(ax[k], f"{tool} vary[{i}].{k}")


@check("optimize")
def _optimize(args: dict) -> None:
    if args.get("vary") is not None:
        _vary(args["vary"], "optimize")


# form/inverse/design.py reads these inline (clean: budget's b.get(...), _rates, _costing); the same lists here, and
# tests/test_argcheck_analysis.py asserts they agree with that reader
INVERSE_BUDGET_KEYS = ("solves", "seconds", "evaluations")
INVERSE_RATES_KEYS = ("per_kg", "currency")
INVERSE_COSTING_KEYS = ("process", "quantity", "shop", "currency", "options")


@check("inverse_design")
def _inverse_design(args: dict) -> None:
    from .. import costing
    if args.get("vary") is not None:
        _vary(args["vary"], "inverse_design", allow_names=True)
    if args.get("budget") is not None:
        for k, v in strict_keys(args["budget"], INVERSE_BUDGET_KEYS, "inverse_design budget").items():
            strict_positive(v, f"inverse_design budget.{k}")
    if args.get("rates") is not None:
        r = strict_keys(args["rates"], INVERSE_RATES_KEYS, "inverse_design rates")
        if r.get("per_kg") is not None:
            strict_positive(r["per_kg"], "inverse_design rates.per_kg", allow_zero=True)
    if args.get("costing") is not None:
        c = strict_keys(args["costing"], INVERSE_COSTING_KEYS, "inverse_design costing")
        proc = str(c.get("process") or "auto")
        if proc != "auto":
            pid = costing.process_id(proc)
            if pid not in costing.CANDIDATE_PROCESSES:
                raise _err(f"inverse_design costing.process: {proc!r} cannot be costed per candidate.",
                           "process: auto or " + ", ".join(costing.CANDIDATE_PROCESSES) + ".")
        if c.get("quantity") is not None:
            costing.clean_quantities([c["quantity"]])
        if c.get("options") is not None:
            costing.clean_options(c["options"])
    defines = any(args.get(k) for k in ("minimize", "maximize", "require", "vary"))
    if not defines and args.get("save_point") is None:
        dropped = {k: args[k] for k in ("budget", "rates", "costing") if args.get(k) is not None}
        if dropped:
            _unused(dropped, "they belong to a search, and this call defines none (no minimize, maximize, require or "
                             "vary)", "Give the search with them: minimize=[...] or require=[...], and vary.")


# ---- cost ----------------------------------------------------------------------------------------------------------

def _cost_common(args: dict, tool: str) -> None:
    from .. import costing
    from ..costing import rates as cr
    if args.get("quantities") is not None:
        costing.clean_quantities(args["quantities"])
    if args.get("options") is not None:
        costing.clean_options(args["options"])
    if args.get("rates") is not None:
        cr.check_overrides(args["rates"], cr.table()["rates_by_id"])


@check("estimate_cost")
def _estimate_cost(args: dict) -> None:
    from .. import costing
    _cost_common(args, "estimate_cost")
    if args.get("process"):
        costing.process_id(args["process"])
    elif not args.get("quantities"):
        dropped = {k: args[k] for k in ("options", "rates", "shop", "currency") if args.get(k)}
        if dropped:
            _unused(dropped, "they are read by a process estimate, and without process or quantities this is the "
                             "print cost of the current slice", "Give process= (fdm, sla, cnc, injection, ...) with them.")


@check("cost_compare")
def _cost_compare(args: dict) -> None:
    from .. import costing
    _cost_common(args, "cost_compare")
    if args.get("processes") is not None:
        for p in _list(args["processes"], "cost_compare processes", '["fdm", "cnc", "injection"]'):
            costing.process_id(p)
    if args.get("variants") is not None:
        costing._variants(args["variants"])


@check("cost_rates")
def _cost_rates(args: dict) -> None:
    from ..costing import rates as cr
    action = strict_choice(args.get("action", "list"), ("list", "set", "delete"), "cost_rates action")
    kinds = {"rates": "{rate id: value}", "fx": '{"USD": 1.1}', "part_prices": "{designation: price}"}
    given = {k: _dict(args[k], f"cost_rates {k}", kinds[k]) for k in kinds if args.get(k) is not None}
    unread = {"list": ("rates", "fx", "part_prices"), "delete": ("rates", "fx"), "set": ()}[action]
    dropped = {k: v for k, v in given.items() if k in unread}
    if dropped:
        _unused(dropped, f'action "{action}" does not read them', 'Use action="set" (with shop=) to change rates, '
                                                                    "exchange rates or part prices.")
    t = cr.table()
    for k, v in (given.get("rates") or {}).items():
        if k not in t["rates_by_id"] and not k.startswith(cr.MATERIAL_PREFIXES):
            from ..strict import _closest
            raise _err(f"cost_rates rates: unknown rate id {k!r}; nothing was set.",
                       "Rate ids: " + ", ".join(_closest(k, t["rates_by_id"])[:12]) + ", ... (action \"list\" shows "
                       "them), or a material price " + " / ".join(p + "<MATERIAL>" for p in cr.MATERIAL_PREFIXES) + ".")
        if v not in (None, ""):
            strict_positive(v, f"cost_rates rates.{k}", allow_zero=True)
    for k, v in (given.get("fx") or {}).items():
        strict_choice(str(k).upper(), cr.CURRENCIES, "cost_rates fx currency")
        if v not in (None, ""):
            strict_positive(v, f"cost_rates fx.{k}")
    for k, v in (given.get("part_prices") or {}).items():
        if isinstance(v, dict):
            v = strict_keys(v, ("price", "currency"), f"cost_rates part_prices[{k!r}]").get("price")
        if v not in (None, ""):
            strict_positive(v, f"cost_rates part_prices[{k!r}]", allow_zero=True)


# ---- manufacturing -------------------------------------------------------------------------------------------------

def _dfm_options(args: dict, tool: str) -> None:
    from .. import dfm
    from ..dfm import rules
    if args.get("options") is None:
        return
    if args.get("process"):
        proc = dfm.process_id(args["process"])
        dfm.strict_options(proc, args["options"], f"{tool} options")
    else:                          # the design's own process, known once it is open: any process's keys here
        keys = sorted({k for p in rules.processes() for k in dfm.option_keys(p)})
        strict_keys(args["options"], keys, f"{tool} options")


@check("manufacturability")
def _manufacturability(args: dict) -> None:
    _dfm_options(args, "manufacturability")


@check("apply_fix")
def _apply_fix(args: dict) -> None:
    _dfm_options(args, "apply_fix")


@check("flat_pattern")
def _flat_pattern(args: dict) -> None:
    from .. import sheet
    strict_keys(args.get("options"), sheet.OPTION_KEYS, "flat_pattern options")
    strict_choice(args.get("kind", "auto"), ("auto", "flat", "profile"), "flat_pattern kind")


@check("bend_order")
def _bend_order(args: dict) -> None:
    from .. import sheet
    from ..sheet import brake
    o = strict_keys(args.get("options"), sheet.BRAKE_KEYS, "bend_order options")
    if o.get("punch") not in (None, ""):
        strict_choice(o["punch"], brake.PUNCHES, "bend_order options.punch")
    if o.get("die_v") not in (None, ""):
        strict_positive(o["die_v"], "bend_order options.die_v")


@check("cut_file_check")
def _cut_file_check(args: dict) -> None:
    from .. import sheet
    from ..sheet import cutcheck
    try:
        cutcheck.process_id(args.get("process", "laser"))
    except ValueError as e:
        raise _err(f"cut_file_check process: {e}", "laser, waterjet or router.") from None
    strict_keys(args.get("options"), sheet.cut_check_keys(bool(args.get("path"))), "cut_file_check options")


# ---- tolerances and drawings ---------------------------------------------------------------------------------------

def _stack(fn, *a):
    from .. import stack
    try:
        return fn(*a)
    except stack.StackError as e:
        raise stack._serr(e) from None


@check("tolerance_stack")
def _tolerance_stack(args: dict) -> None:
    from .. import stack
    from ..stack import analysis as AN
    for k in ("a", "b"):
        if args.get(k) is not None:
            stack.check_face(args[k], f"tolerance_stack {k}")
    if args.get("tolerances") is not None:
        for k, v in _dict(args["tolerances"], "tolerance_stack tolerances", "{param: ±t | [lower, upper]}").items():
            try:
                _stack(stack._given, v, "mm")
            except Exception as e:                       # noqa: BLE001 - the refusal names the key it is about
                raise _err(f"tolerance_stack tolerances[{k!r}]: {getattr(e, 'msg', e)}",
                           "A tolerance is ±t, [lower, upper] or {\"lower\", \"upper\"} in mm.") from None
    if args.get("dist") is not None:
        for k, v in _dict(args["dist"], "tolerance_stack dist", '{param: "normal" | "uniform"}').items():
            strict_choice(v, AN.DISTS, f"tolerance_stack dist[{k!r}]")
    if args.get("spec") is not None:
        _stack(stack._spec, args["spec"], 0.0)
    if args.get("alpha") is not None:
        alpha = _dict(args["alpha"], "tolerance_stack alpha", "{part id: 1/K}")
        for k, v in alpha.items():
            _finite(v, f"tolerance_stack alpha[{k!r}]")
        if alpha and args.get("t_min") is None and args.get("t_max") is None:
            _unused({"alpha": alpha}, "the expansion is read only for a temperature span",
                    "Give t_min and t_max (°C) with alpha.")


def _selector(sel, where: str) -> None:
    from ..drawing import SELECTOR_KEYS
    strict_keys(sel, SELECTOR_KEYS, where)


@check("drawing")
def _drawing(args: dict) -> None:
    from .. import drawing as D
    from ..drawing import standards as STD
    kind = strict_choice(args.get("kind", "part"), ("part", "assembly", "assembly_only"), "drawing kind")
    spec = args.get("spec")
    if spec is None:
        return
    keys = D.ASSEMBLY_SPEC_KEYS if kind != "part" else D.SPEC_KEYS
    spec = strict_keys(spec, keys, "drawing spec" + (f" (kind {kind}: an assembly sheet carries no GD&T)"
                                                      if kind != "part" else ""))
    for k in D.SPEC_LISTS:
        if spec.get(k) is None:
            continue
        for i, it in enumerate(_list(spec[k], f"drawing spec.{k}", "a list")):
            if k not in D.ITEM_KEYS:
                continue
            it = strict_keys(it, D.ITEM_KEYS[k], f"drawing spec.{k}[{i}]")
            if it.get("at") is not None:
                _selector(it["at"], f"drawing spec.{k}[{i}].at")
    for k, choices in D.SPEC_CHOICES.items():
        if spec.get(k) is not None:
            strict_choice(spec[k], choices, f"drawing spec.{k}")
    if spec.get("sheet") is not None:
        strict_choice(spec["sheet"], list(STD.SHEETS), "drawing spec.sheet")
    if spec.get("projection") is not None:
        strict_choice(spec["projection"], STD.PROJECTIONS, "drawing spec.projection")


def _agent_rows(rows, tool: str) -> None:
    from ..drawing.check import AGENT_ROW_KEYS
    for i, r in enumerate(_list(rows, f"{tool} rows", '[{"text": "Ø8 H7"}]')):
        strict_keys(r, AGENT_ROW_KEYS, f"{tool} rows[{i}]")


@check("check_drawing")
def _check_drawing(args: dict) -> None:
    if args.get("rows") is not None:
        _agent_rows(args["rows"], "check_drawing")


@check("compare_drawing")
def _compare_drawing(args: dict) -> None:
    if args.get("rows") is not None:
        _agent_rows(args["rows"], "compare_drawing")


# ---- mechanisms ----------------------------------------------------------------------------------------------------

@check("motion_study")
def _motion_study(args: dict) -> None:
    from .. import motion
    if args.get("drivers") is not None:
        for i, d in enumerate(_list(args["drivers"], "motion_study drivers", '[{"joint": id, "from": 0, "to": 90}]')):
            d = strict_keys(d, motion.DRIVER_KEYS, f"motion_study drivers[{i}]")
            if isinstance(d.get("sine"), dict):
                strict_keys(d["sine"], motion.SINE_KEYS, f"motion_study drivers[{i}].sine")
            try:
                motion._check_driver(d)
            except motion.MotionError as e:
                raise _err(f"motion_study drivers[{i}]: {e}", "motion_study's description lists every key.") from None
    if args.get("traces") is not None:
        for i, tr in enumerate(_list(args["traces"], "motion_study traces", '[{"part": id, "at": [x, y, z]}]')):
            strict_keys(tr, motion.TRACE_KEYS, f"motion_study traces[{i}]", required=("part",))
    if args.get("hold") is not None:
        _dict(args["hold"], "motion_study hold", "{joint id: value}")


@check("robot_files")
def _robot_files(args: dict) -> None:
    from .. import robot
    strict_choice(args.get("collision", "auto"), robot.COLLISION, "robot_files collision")
    if args.get("limits") is not None:
        for jid, lm in _dict(args["limits"], "robot_files limits", "{joint id: {effort, velocity}}").items():
            for k, v in strict_keys(lm, robot.LIMIT_KEYS, f"robot_files limits[{jid!r}]").items():
                strict_positive(v, f"robot_files limits[{jid!r}].{k}", allow_zero=k in ("damping", "friction"))


@check("linkage_synthesis")
def _linkage_synthesis(args: dict) -> None:
    from .. import linkage
    poses = args.get("poses")
    if poses is None:
        return
    for i, p in enumerate(_list(poses, "linkage_synthesis poses", '[{"at": [x, y], "angle": deg}, ...]')):
        try:
            linkage.pose_angle(p, i)
        except linkage.LinkageError as e:
            raise _err(f"linkage_synthesis {e}", e.hint) from None
        except (TypeError, ValueError):
            raise _err(f"linkage_synthesis poses[{i}]: angle is a number of degrees.") from None
    mode = str(args.get("mode") or "").lower()
    if mode != "motion":
        _unused({"poses": {}}, f"poses are three poses of the coupler for mode \"motion\", not for "
                               f"{repr(mode) if mode else 'no mode'}", 'mode="motion" with poses; "function" takes '
                                                                       'pairs, "path" targets.')


# ---- boards --------------------------------------------------------------------------------------------------------

@check("board_import")
def _board_import(args: dict) -> None:
    from ..board import model
    if args.get("heights") is not None:
        for ref, h in _dict(args["heights"], "board_import heights", '{"C1": 10.5}').items():
            strict_positive(h, f"board_import heights[{ref!r}]")
    if args.get("connectors") is not None:
        for ref, c in _dict(args["connectors"], "board_import connectors", '{"J2": {"side": "+x"}}').items():
            c = strict_keys(c, model.CONNECTOR_KEYS, f"board_import connectors[{ref!r}]")
            if c.get("side") is not None:
                strict_choice(c["side"], model.CONNECTOR_SIDES, f"board_import connectors[{ref!r}].side")
            if c.get("plug") is not None:
                plug = _list(c["plug"], f"board_import connectors[{ref!r}].plug", "[w, h] in mm")
                if len(plug) != 2:
                    raise _err(f"board_import connectors[{ref!r}].plug is [w, h] in mm.")
                for j, x in enumerate(plug):
                    strict_positive(x, f"board_import connectors[{ref!r}].plug[{j}]")
    if args.get("faces") is not None:
        for ref, f in _dict(args["faces"], "board_import faces", '{"D3": {"looks": "+y"}}').items():
            f = strict_keys(f, model.FACE_KEYS, f"board_import faces[{ref!r}]")
            if f.get("looks") is not None:
                strict_choice(f["looks"], model.FACE_LOOKS, f"board_import faces[{ref!r}].looks")
            if f.get("kind") is not None:
                strict_choice(f["kind"], list(model.FACE_LABELS), f"board_import faces[{ref!r}].kind")
