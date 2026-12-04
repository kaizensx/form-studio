"""Entry checks of the design tools: briefs and plans, critique, design tables, candidates, the edit protocol, sketches,
picks, placement, redefinition and alternatives. Every accepted key comes from the module that reads it.

What only the design knows (parameter names in values, feature ids) is refused by the tool after it opens the project
(form/studio.unknown_params); names that are free by design (a brief's dimension names, a design table's scale
names, a plan's key dimensions) are read as names, and what they hold is read strictly here."""
from __future__ import annotations

from ..strict import strict_choice, strict_keys, strict_positive
from . import check


def _list(x, where: str) -> list:
    if not isinstance(x, list):
        from ..studio import StudioError
        raise StudioError(f"{where} must be a list, not {type(x).__name__}.", "Give a list of objects.")
    return x


def _obj(d, where: str) -> dict:
    """d when it is an object whose keys are free names (a parameter, a scale, a dimension); else refused."""
    return strict_keys(d, d if isinstance(d, dict) else (), where)


def _dims(d, where: str) -> None:
    """{name: number} or {name: {value, unit, source, note, why}}: names are free, the object's keys are not."""
    from ..staged import DIMENSION_KEYS
    for k, v in _obj(d, where).items():
        if isinstance(v, dict):
            strict_keys(v, DIMENSION_KEYS, f"{where}[{k!r}]", required=("value",))


# ---- design_brief, plan_design -------------------------------------------------------------------------------------

@check("design_brief")
def _design_brief(a: dict) -> None:
    from ..contract import ASSERTION_COMMON, ASSERTION_FIELDS, KINDS
    if "dimensions" in a:
        _dims(a["dimensions"], "design_brief dimensions")
    for i, x in enumerate(_list(a["assertions"], "design_brief assertions") if "assertions" in a else []):
        where = f"design_brief assertions[{i}]"
        if not isinstance(x, dict):
            strict_keys(x, (), where)
        kind = x.get("kind")
        if kind is None:            # no kind: its keys are still read (the missing kind is the audit's to report)
            every = ASSERTION_COMMON + tuple(f for fs in ASSERTION_FIELDS.values() for f in fs)
            strict_keys(x, every, where)
            continue
        strict_choice(kind, KINDS, f"{where}.kind")
        strict_keys(x, ASSERTION_COMMON + ASSERTION_FIELDS[kind], f"{where} ({kind})")


@check("plan_design")
def _plan_design(a: dict) -> None:
    from ..staged import MAGNET_KEYS, MAGNET_RETENTION, PLAN_FEATURE_KEYS, PLAN_PART_KEYS
    for i, f in enumerate(_list(a["features"], "plan_design features") if "features" in a else []):
        if isinstance(f, dict):                 # a feature that is not an object is refused by the reader
            strict_keys(f, PLAN_FEATURE_KEYS, f"plan_design features[{i}]")
    for i, p in enumerate(_list(a["parts"], "plan_design parts") if "parts" in a else []):
        strict_keys(p, PLAN_PART_KEYS, f"plan_design parts[{i}]")
    for i, m in enumerate(_list(a["magnets"], "plan_design magnets") if "magnets" in a else []):
        strict_keys(m, MAGNET_KEYS, f"plan_design magnets[{i}]")
        if "retention" in m:
            strict_choice(m["retention"], MAGNET_RETENTION, f"plan_design magnets[{i}].retention")
    if "key_dimensions" in a:
        _dims(a["key_dimensions"], "plan_design key_dimensions")
    if "clearances" in a:
        for k, v in _obj(a["clearances"], "plan_design clearances").items():
            sides = [s.strip() for s in str(k).split("/")]
            if len(sides) != 2 or not all(sides):
                from ..studio import StudioError
                raise StudioError(f"plan_design clearances: {k!r} is not a pair of parts written \"a/b\"; nothing "
                                  "was used.", 'Key each clearance by the two parts it is between, {"faceplate/shell": '
                                  "0.3} (mm per side); a part's own gap is parts[i].clearance.")
            strict_positive(v, f"plan_design clearances[{k!r}]", allow_zero=True)


# ---- critique, design_table, build_candidates, explore_alternatives ------------------------------------------------

@check("critique")
def _critique(a: dict) -> None:
    from ..critique import AESTHETIC
    items = [k for k, _l, _q in AESTHETIC]
    s = a.get("aesthetic")
    if s is None:
        return
    if isinstance(s, dict) and "passes" in s:
        strict_keys(s, ("passes",), "critique aesthetic")
        passes = _list(s["passes"], "critique aesthetic.passes")
    else:
        passes = s if isinstance(s, list) else [s]
    for i, p in enumerate(passes):
        strict_keys(p, items, "critique aesthetic" + (f" pass {i + 1}" if len(passes) > 1 else ""))


@check("design_table")
def _design_table(a: dict) -> None:
    from ..intent.family import ROW_KEYS
    for i, r in enumerate(_list(a["rows"], "design_table rows") if "rows" in a else []):
        strict_keys(r, ROW_KEYS, f"design_table rows[{i}]")
        if r.get("values") is not None:          # parameter names: the tool reads them against the design
            _obj(r["values"], f"design_table rows[{i}].values")
    if "scales" in a:
        for k, v in _obj(a["scales"], "design_table scales").items():                 # a scale's name is free; its factor is a number above zero
            strict_positive(v, f"design_table scales[{k!r}]")


@check("build_candidates")
def _build_candidates(a: dict) -> None:
    from ..candidates import CANDIDATE_KEYS, TARGET_KEYS
    for i, c in enumerate(_list(a["candidates"], "build_candidates candidates") if "candidates" in a else []):
        strict_keys(c, CANDIDATE_KEYS, f"build_candidates candidates[{i}]")
    if "targets" in a:
        strict_keys(a["targets"], TARGET_KEYS, "build_candidates targets")


@check("explore_alternatives")
def _explore_alternatives(a: dict) -> None:
    from ..advisor import AXIS_KEYS, OBJECTIVES
    for i, ax in enumerate(_list(a["axes"], "explore_alternatives axes") if "axes" in a else []):
        strict_keys(ax, AXIS_KEYS, f"explore_alternatives axes[{i}]", required=AXIS_KEYS)
    if "weights" in a:
        for k, v in strict_keys(a["weights"], OBJECTIVES, "explore_alternatives weights").items():
            strict_positive(v, f"explore_alternatives weights[{k!r}]", allow_zero=True)


# ---- the edit protocol ---------------------------------------------------------------------------------------------

@check("edit_design")
def _edit_design(a: dict) -> None:
    from ..edits import OP_KEYS, OPS, PARAM_FIELDS, op_keys
    kinds = OPS + tuple(k for k in OP_KEYS if isinstance(k, str) and k not in OPS)
    for i, op in enumerate(_list(a["ops"], "edit_design ops") if "ops" in a else []):
        where = f"edit_design ops[{i}]"
        if not isinstance(op, dict):
            strict_keys(op, (), where)
        strict_keys(op, op_keys(op), where + (f" ({op['op']})" if isinstance(op.get("op"), str) else ""))
        strict_choice(op.get("op"), kinds, f"{where}.op")
        if op["op"] == "insert" and isinstance(op.get("param"), dict):
            strict_keys(op["param"], PARAM_FIELDS, f"{where}.param")


# ---- sketches ------------------------------------------------------------------------------------------------------

def _sketch(sk, where: str, plane_extra: tuple = ()) -> None:
    """A sketch's top level, its plane and each entity and constraint, read strictly (handsketch's lists); the other
    spellings handsketch reads (type for k, center for p...) go through handsketch.normalise, which names a field it
    does not read."""
    from .. import handsketch as hs
    strict_keys(sk, hs.TOP_KEYS, where)
    pl = sk.get("plane")
    if isinstance(pl, dict):
        strict_keys(pl, hs.PLANE_KEYS + plane_extra, f"{where}.plane")
    for i, e in enumerate(sk.get("entities") or [] if isinstance(sk.get("entities"), list) else []):
        if isinstance(e, dict) and isinstance(e.get("k"), str) and e["k"] in hs.ENTITIES and isinstance(e.get("p"), list):
            strict_keys(e, hs.ENTITY_KEYS, f"{where}.entities[{i}] ({e['k']})")
    for i, c in enumerate(sk.get("constraints") or [] if isinstance(sk.get("constraints"), list) else []):
        if isinstance(c, dict) and "k" in c and not any(k in c for k in ("type", "kind", "entities", "entity",
                                                                          "points", "point")):
            strict_keys(c, hs.CONSTRAINT_KEYS, f"{where}.constraints[{i}] ({c['k']})")
    try:
        hs.normalise({**sk, "plane": {"datum": "XY"}} if plane_extra and isinstance(pl, dict) else sk)
    except hs.SketchError as e:
        from ..studio import StudioError
        raise StudioError(f"{where}: {e}", getattr(e, "hint", "") or hs.SCHEMA) from None


def _picks(picks, where: str) -> None:
    from ..modelling import PICK_KEYS
    for i, q in enumerate(_list(picks, where)):
        if isinstance(q, dict):                 # a bare point is read as {"at": point}
            strict_keys(q, PICK_KEYS, f"{where}[{i}]", required=PICK_KEYS)


@check("add_feature")
def _add_feature(a: dict) -> None:
    if "picks" in a:
        _picks(a["picks"], "add_feature picks")
    if "sketch" in a:                           # a sketch on a picked face: plane {picks} or {at} (add_feature reads it)
        _sketch(a["sketch"], "add_feature sketch", ("picks", "at"))


@check("edit_sketch")
def _edit_sketch(a: dict) -> None:
    from .. import handsketch as hs
    if "sketch" in a:
        _sketch(a["sketch"], "edit_sketch sketch")
    for i, op in enumerate(_list(a["ops"], "edit_sketch ops") if "ops" in a else []):
        where = f"edit_sketch ops[{i}]"
        kind = op.get("op") if isinstance(op, dict) else None
        strict_keys(op, ("op",) + hs.SKETCH_OP_KEYS.get(kind, ()), where + (f" ({kind})" if kind else ""))
        strict_choice(kind, hs.SKETCH_OPS, f"{where}.op")
        if kind == "plane" and isinstance(op.get("plane"), dict):
            strict_keys(op["plane"], hs.PLANE_KEYS, f"{where}.plane")


@check("constrain_sketch", "repair_sketch")
def _sketch_fix(a: dict) -> None:
    if "sketch" in a:
        _sketch(a["sketch"], "sketch")


# ---- placement and redefinition ------------------------------------------------------------------------------------

@check("place_part")
def _place_part(a: dict) -> None:
    from ..stagetools import ROTATE_KEYS
    if "rotate" in a:
        strict_keys(a["rotate"], ROTATE_KEYS, "place_part rotate", required=("axis", "deg"))


@check("redefine_feature")
def _redefine_feature(a: dict) -> None:
    from ..feature_redefine import change_keys
    if "change" in a:                           # every key any kind reads; the feature's own kind is checked by ops()
        strict_keys(a["change"], change_keys(), "redefine_feature change")


@check("animate")
def _animate(a: dict) -> None:
    if a.get("to_values") and a.get("kind", "turntable") != "morph":
        from ..studio import StudioError
        raise StudioError(f"animate to_values {sorted(a['to_values'])} is read only by kind=\"morph\"; nothing was "
                          "used.", 'Pass kind="morph" with to_values, or leave to_values out.')
