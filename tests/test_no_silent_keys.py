"""No tool drops a key it does not know. For every MCP tool argument that is an object, a list of objects, a list of
free values or an enum (read from the tools' own schemas, so a new tool is covered the day it is added), the tool is
called with a bogus key or value and must refuse, naming it. A dropped key is the worst error a tool can make: the
agent states the right number, the tool uses another, and the result reads as success (audit 2026-12-04).

The probe is cheap: no design is built. Every other argument is a placeholder and the project does not exist, so a tool
passes only when it reads its arguments strictly before it opens anything (form/strict.py). PROBES gives a tool the
context its argument needs to be reached (a real family for a part spec, kind="hole" for a hole's options).

MARKS lists the arguments not strict yet, each with the work package that owns it. They run as expected failures: the
package that makes one strict sees an unexpected success here and removes its mark (and adds a PROBES entry when the
argument can only be checked inside a design)."""
import asyncio
import atexit
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-no-silent-keys-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")
os.environ.setdefault("FORM_STATS_ENDPOINT", "off")
os.environ.setdefault("FORM_NO_STATS_THREAD", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import mcp_server  # noqa: E402
from form.board import synth  # noqa: E402

BOGUS = "zz_bogus_key"
NO_PROJECT = "zz-no-such-project"
VALUES = {"dict": {BOGUS: 1}, "list-dict": [{BOGUS: 1}], "list-any": [BOGUS], "enum": BOGUS}

FIXTURE = "@fixture"         # PROBES: "project": FIXTURE is a real small design (a hook), made once on first use
_FIXTURE: dict = {}


def _fixture() -> str:
    if "id" not in _FIXTURE:
        _FIXTURE["id"] = mcp_server.studio().create("Probe hook", "hook", purpose="model")["id"]
    return _FIXTURE["id"]


BOARD = str(synth.header_to_ic(Path(TMP) / "probe.kicad_pcb").path)     # a board file: nets are read from it
# the context an argument needs before its keys are read: {tool.arg: extra arguments}
PROBES = {
    "board_route.currents": {"project": "", "file": BOARD, "currents": {BOGUS: 2.0}},
    "add_feature.options": {"kind": "hole", "options": {BOGUS: 1}},
    "board_schematic.ops": {"action": "edit", "ops": [{"op": "annotate", BOGUS: 1}]},
    "catalogue_parts.spec": {"action": "describe", "spec": {"family": "iso4762", "size": "M3", BOGUS: 1}},
    "standard_part.spec": {"action": "describe", "spec": {"family": "iso4762", "size": "M3", BOGUS: 1}},
    "load_tools.args": {"pack": "project", "call": "brief_presets", "args": {BOGUS: 1}},
}

B = "B (strict FEA, cost, sheet)"
D = "D (strict tolerances, drawing, motion, docs)"
ENCLOSURE = "board enclosure (board import flow)"
OPEN = "not assigned yet: strict reading, or a project fixture in PROBES"
# tool (every argument) or tool.arg -> who makes it strict
MARKS = {
    # B
    "strength_study": B, "print_strength": B, "optimize.vary": B, "estimate_cost": B, "cost_compare": B,
    "cost_rates": B, "flat_pattern": B, "bend_order": B, "manufacturability": B, "apply_fix": B, "cut_file_check": B,
    "inverse_design": B,
    # D
    "tolerance_stack": D, "drawing": D, "check_drawing": D, "compare_drawing.rows": D, "motion_study": D,
    "robot_files": D, "linkage_synthesis": D,
    # the board enclosure package
    "board_import": ENCLOSURE,
    # not in any package yet
    "design_brief": OPEN, "plan_design": OPEN, "critique": OPEN, "design_table": OPEN, "create_design": OPEN,
    "update_design": OPEN, "edit_design": OPEN, "build_candidates": OPEN, "create_project": OPEN,
    "preview_change": OPEN, "commit_change.values": OPEN, "render": OPEN, "animate": OPEN, "add_feature.picks": OPEN,
    "add_feature.sketch": OPEN, "edit_sketch": OPEN, "place_part": OPEN, "redefine_feature": OPEN,
    "constrain_sketch": OPEN, "repair_sketch": OPEN, "apply_lighter": OPEN, "explore_alternatives": OPEN,
    "record_physical_result": OPEN, "analyze_reference": OPEN, "freecad_partdesign": OPEN, "mass_properties": OPEN,
    "analyze_selection": OPEN, "annotate": OPEN, "save_variant": OPEN, "ask_measurement": OPEN,
    "propose_concepts": OPEN, "model_mesh": OPEN, "game_asset.budgets": OPEN, "calculate": OPEN,
    "project_knowledge": OPEN, "make_lithophane": OPEN, "lattice_properties": OPEN, "lattice_fill": OPEN,
    "photo_profile": OPEN, "photos_to_cad": OPEN, "scan_check": OPEN,
}


def _kind(s: dict) -> str | None:
    if "enum" in s:
        return "enum"
    if "anyOf" in s:
        ks = [k for k in (_kind(x) for x in s["anyOf"] if x.get("type") != "null") if k]
        return ks[0] if ks else None
    t = s.get("type")
    if t == "object":
        return "dict"
    if t == "array":
        it = s.get("items") or {}
        k = _kind(it)
        if k in ("dict", "enum"):
            return "list-" + k
        if not it:
            return "list-any"
    return None


def _filler(s: dict):
    if "anyOf" in s:
        s = next((x for x in s["anyOf"] if x.get("type") != "null"), {})
    return {"string": "x", "integer": 1, "number": 1.0, "boolean": False, "array": [], "object": {}}.get(s.get("type"), "x")


SERVER = mcp_server.build()
TOOLS = asyncio.run(SERVER.list_tools())
ARGS = []                                   # (tool, arg, kind, args to call with)
for _t in TOOLS:
    _sch = _t.input_schema
    _props = _sch.get("properties") or {}
    for _a, _s in _props.items():
        _k = _kind(_s)
        if not _k:
            continue
        call = {r: _filler(_props[r]) for r in _sch.get("required") or []}
        if "project" in _props:
            call["project"] = NO_PROJECT
        call[_a] = VALUES[_k]
        call.update(PROBES.get(f"{_t.name}.{_a}", {}))
        ARGS.append((_t.name, _a, _k, call))


def _mark(tool: str, arg: str) -> str | None:
    return MARKS.get(f"{tool}.{arg}") or MARKS.get(tool)


async def _probe(tool: str, args: dict) -> tuple[bool, str]:
    if args.get("project") == FIXTURE:
        args = {**args, "project": _fixture()}
    try:
        r = await asyncio.wait_for(SERVER.call_tool(tool, args), 120)
    except Exception as e:                                       # noqa: BLE001 - the refusal is what is looked at
        return True, str(e)
    return False, json.dumps(r, default=str)[:400]


class NoSilentKeys(unittest.TestCase):
    def test_the_marks_name_arguments_that_exist(self):
        have = {(t, a) for t, a, _k, _c in ARGS}
        tools = {t for t, _a in have}
        for key in MARKS:
            tool, _, arg = key.partition(".")
            self.assertIn(tool, tools, f"MARKS names {key}: no such tool with an object or list argument")
            if arg:
                self.assertIn((tool, arg), have, f"MARKS names {key}: no such argument")
        for key in PROBES:
            tool, _, arg = key.partition(".")
            self.assertIn((tool, arg), have, f"PROBES names {key}: no such argument")

    def test_there_is_something_to_probe(self):
        self.assertGreater(len(ARGS), 50)


def _make(tool: str, arg: str, kind: str, call: dict, owner: str | None):
    def test(self):
        raised, text = asyncio.run(_probe(tool, call))
        self.assertTrue(raised, f"{tool}({arg}={VALUES[kind]!r}) did not refuse: {text}")
        self.assertIn(BOGUS, text, f"{tool} refused {arg} without naming the bogus key: {text[:300]}")
    test.__doc__ = f"{tool}.{arg} ({kind})" + (f": expected to fail until {owner} makes it strict" if owner else "")
    return unittest.expectedFailure(test) if owner else test


for _tool, _arg, _k, _call in ARGS:
    setattr(NoSilentKeys, f"test_{_tool}__{_arg}", _make(_tool, _arg, _k, _call, _mark(_tool, _arg)))


if __name__ == "__main__":
    unittest.main()
