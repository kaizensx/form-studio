"""Entry checks of the tools outside the big packages: lighter candidates, physical results, reference analysis,
FreeCAD export, mass properties, selections, measurements, concepts, Blender cage ops, game assets, calculators,
knowledge, the lithophane maker, lattices and the photo and scan readers.

Each accepted-key list is imported from the module that reads it (inside the check, so a tool's heavy imports load
only when that tool is called). What only the design knows (a parameter, a joint) is refused by the tool after it
opens the project: apply_lighter changes (Studio.commit), freecad_partdesign edit and states values
(partdesign._export, before FreeCAD is looked for), mass_properties pose (massprops.compute)."""
from __future__ import annotations

from ..strict import strict_choice, strict_keys
from . import check

# lighten.py reads a candidate's print settings inline (search(): `for k in ("infill", "walls")`, the trials
# {"infill": ...} and {"walls": ...}). Not imported: form/lighten.py is another package's file. A test
# (tests/test_argcheck_other.py) checks that lighten.py still names exactly these.
LIGHTER_SETTINGS = ("infill", "walls")


def _err(message: str, hint: str):
    from ..studio import StudioError
    return StudioError(message, hint=hint)


def _list_of_objects(items, where: str) -> list:
    """items as a list whose every element is an object; a bare word or number is refused naming it."""
    if not isinstance(items, list):
        raise _err(f"{where} must be a list of objects, not {type(items).__name__}.", f"Give {where} as [{{...}}, ...].")
    for i, x in enumerate(items):
        if not isinstance(x, dict):
            raise _err(f"{where}[{i}]: {x!r} is not an object.", f"Each entry of {where} is an object {{key: value}}.")
    return items


@check("apply_lighter")
def _apply_lighter(a: dict) -> None:
    if "settings" in a:
        strict_keys(a["settings"], LIGHTER_SETTINGS, "apply_lighter settings")


@check("record_physical_result")
def _record_physical_result(a: dict) -> None:
    from ..fit import WIDTH_PAIR_KEYS
    for i, w in enumerate(_list_of_objects(a.get("widths", []), "record_physical_result widths")):
        strict_keys(w, WIDTH_PAIR_KEYS, f"record_physical_result widths[{i}]", required=WIDTH_PAIR_KEYS)


@check("analyze_reference")
def _analyze_reference(a: dict) -> None:
    if "levels" in a:
        from ..remodel.analyze import AXES
        strict_keys(a["levels"], tuple(AXES), "analyze_reference levels")


@check("freecad_partdesign")
def _freecad_partdesign(a: dict) -> None:
    from ..partdesign import STATE_KEYS
    for i, s in enumerate(_list_of_objects(a.get("states", []), "freecad_partdesign states")):
        strict_keys(s, STATE_KEYS, f"freecad_partdesign states[{i}]")
    if "edit" in a and not isinstance(a["edit"], dict):
        raise _err("freecad_partdesign edit must be {parameter: value}.", "get_project lists the parameters.")


@check("analyze_selection", "annotate")
def _selection_items(a: dict) -> None:
    from ..selection import ITEM_KEYS, KINDS, REGION_MODES
    for i, it in enumerate(_list_of_objects(a.get("items", []), "items")):
        where = f"items[{i}]"
        kind = strict_choice(it.get("kind", "point"), KINDS, f"{where}.kind")
        strict_keys(it, ITEM_KEYS[kind], f"{where} ({kind})")
        if kind == "region" and "mode" in it:
            strict_choice(it["mode"], REGION_MODES, f"{where}.mode")


@check("ask_measurement")
def _ask_measurement(a: dict) -> None:
    if "diagram" in a:
        from ..ask import AXES, DIAGRAM_KEYS, SHAPES
        d = strict_keys(a["diagram"], DIAGRAM_KEYS, "ask_measurement diagram")
        if "shape" in d:
            strict_choice(d["shape"], SHAPES, "ask_measurement diagram.shape")
        if "axis" in d:
            strict_choice(d["axis"], AXES, "ask_measurement diagram.axis")


@check("propose_concepts")
def _propose_concepts(a: dict) -> None:
    from ..concepts import CONCEPT_KEYS
    for i, c in enumerate(_list_of_objects(a.get("concepts", []), "propose_concepts concepts")):
        strict_keys(c, CONCEPT_KEYS, f"propose_concepts concepts[{i}]")


@check("model_mesh")
def _model_mesh(a: dict) -> None:
    # every op is an object; its keys and values are checked by blender_model.validate_ops, which answers with the
    # op schema (a refusal the agent reads, before Blender starts)
    _list_of_objects(a.get("ops", []), "model_mesh ops")


@check("game_asset")
def _game_asset(a: dict) -> None:
    b = a.get("budgets")
    if b is None:
        return
    from ..game import presets
    if isinstance(b, list):
        for i, x in enumerate(b):
            if isinstance(x, bool) or not isinstance(x, (int, float)):
                raise _err(f"game_asset budgets[{i}]: {x!r} is not a number of triangles.",
                           "budgets lists 1 to 4 whole triangle counts, LOD0 first, e.g. [12000, 6000, 2500, 800].")
    try:
        presets.budgets(b)
    except ValueError as e:
        raise _err(f"game_asset budgets {b!r}: {e}", "e.g. [12000, 6000, 2500, 800], LOD0 first.") from None


@check("calculate")
def _calculate(a: dict) -> None:
    inputs = a.get("inputs")
    if inputs is None or inputs == {}:
        return
    from .. import calc
    if not a.get("calculator"):
        keys = ", ".join(repr(k) for k in inputs) if isinstance(inputs, dict) else repr(inputs)
        raise _err(f"calculate: inputs {keys} were given without a calculator, so nothing would read them.",
                   "Name the calculator: " + ", ".join(calc.CALCULATORS) + "; calculate() with no arguments lists "
                   "each one's inputs.")
    try:
        spec = calc.spec(a["calculator"])
    except calc.CalcError as e:
        raise _err(str(e), e.hint) from None
    strict_keys(inputs, [i["key"] for i in spec["inputs"]], f"calculate {a['calculator']} inputs")


@check("project_knowledge")
def _project_knowledge(a: dict) -> None:
    if "source" in a:
        from ..knowledge import SOURCE_KEYS, SOURCES
        s = strict_keys(a["source"], SOURCE_KEYS, "project_knowledge source")
        if s.get("type"):
            strict_choice(str(s["type"]).lower(), SOURCES, "project_knowledge source.type")


@check("make_lithophane")
def _make_lithophane(a: dict) -> None:
    if "values" in a:
        from .. import makers
        g = makers.get("lithophane")
        strict_keys(a["values"], sorted(makers.param_keys(makers.template_text(g.target))), "make_lithophane values")


def _lattice(tool: str, a: dict) -> None:
    from ..lattice import REGION_KEYS, check_grading_keys
    if "grading" in a:
        check_grading_keys(a["grading"], f"{tool} grading")
    if "region" in a:
        strict_keys(a["region"], REGION_KEYS, f"{tool} region", required=REGION_KEYS)
    if isinstance(a.get("material"), dict):
        from ..fea.material import check_given                  # what the lattice's material_numbers reads
        check_given(a["material"], f"{tool} material")


@check("lattice_properties")
def _lattice_properties(a: dict) -> None:
    _lattice("lattice_properties", a)


@check("lattice_fill")
def _lattice_fill(a: dict) -> None:
    _lattice("lattice_fill", a)


@check("photo_profile")
def _photo_profile(a: dict) -> None:
    if "reference" in a:
        from ..phototrace import check_reference
        check_reference(a["reference"], "photo_profile reference")
    r = a.get("rectify")
    if isinstance(r, dict):                       # a circle's points, or a given tilt: nothing else is read
        strict_keys(r, ("circle", "circles", "tilt_deg", "axis_deg"), "photo_profile rectify")
    elif r is not None:
        strict_choice(r, ("round_ends", "off"), "photo_profile rectify")
    t = a.get("thickness_mm")
    if t is not None and (not isinstance(t, (int, float)) or t <= 0):
        raise _err(f"photo_profile thickness_mm {t!r} must be a number of millimetres above 0.",
                   "Give the part's thickness (measured, given or assumed), or leave it out.")


@check("photos_to_cad")
def _photos_to_cad(a: dict) -> None:
    from ..phototrace import check_reference
    ref = a.get("reference")
    refs = ref if isinstance(ref, list) else ([] if ref is None else [ref])
    for i, r in enumerate(refs):
        where = f"photos_to_cad reference[{i}]" if isinstance(ref, list) else "photos_to_cad reference"
        if r in (None, "none") or (isinstance(r, dict) and str(r.get("kind") or "card").lower() == "none"):
            if isinstance(r, dict):
                strict_keys(r, ("kind",), where)
            continue
        if not isinstance(r, dict):
            raise _err(f"{where}: {r!r} is not a reference.", 'A reference is {"kind": "card" | "coin" | "scale" | '
                       '"none", ...}, or "none" for a photo without one.')
        check_reference(r, where)
    if "dimension" in a:
        from ..multiphoto import DIMENSION_KEYS
        d = strict_keys(a["dimension"], DIMENSION_KEYS, "photos_to_cad dimension", required=("axis", "mm"))
        strict_choice(str(d["axis"]).lower(), ("x", "y", "z"), "photos_to_cad dimension.axis")
    for i, pa in enumerate(a.get("part_at") or []):
        if pa is None:
            continue
        if (not isinstance(pa, (list, tuple)) or len(pa) != 2
                or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in pa)):
            raise _err(f"photos_to_cad part_at[{i}]: {pa!r} is not a pixel [x, y].",
                       "part_at lists one pixel [x, y] (or null) per photo, in photo order.")


@check("scan_check")
def _scan_check(a: dict) -> None:
    if "reference" in a:
        from ..phototrace import check_reference
        check_reference(a["reference"], "scan_check reference")
