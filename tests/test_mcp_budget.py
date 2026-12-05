"""What an agent reads from Form Studio's MCP server stays readable: the result budget (form/mcp_budget.py), the
toolsets (form/mcp_toolsets.py) and errors that say whose fault they are (form/mcp_server.py _explained)."""
import asyncio
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

TMP = tempfile.mkdtemp(prefix="form-budget-")
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import mcp_budget, mcp_server, mcp_toolsets  # noqa: E402


def tearDownModule():
    shutil.rmtree(TMP, True)


def big_result(rows: int = 3000) -> dict:
    """A motion study's shape: a headline, numbers, and a frame list far over the cap."""
    return {"headline": "Clear over the whole motion: min gap 0.42 mm at t=1.30 s (lid/base)", "verdict": "PASS",
            "min_gap_mm": 0.42, "frames": [{"t": i / 100, "joint": {"hinge": i * 0.1}, "gap": 0.42 + i * 1e-4,
                                            "status": "PASS" if i % 7 else "FAIL"} for i in range(rows)],
            "notes": "x" * 30000, "paths": {"mp4": "/tmp/m.mp4"}}


def text_of(res) -> str:
    return "".join(getattr(b, "text", "") for b in res.content)


class Budget(unittest.TestCase):
    def setUp(self):
        mcp_budget.reset()

    def test_compact_json_and_small_results_unchanged(self):
        r = mcp_budget.compact({"a": [1, 2], "b": "Ø8"})
        self.assertEqual(r, '{"a":[1,2],"b":"Ø8"}')
        self.assertEqual(mcp_budget.over({"a": 1}), {"a": 1})

    def test_over_the_cap_is_a_summary_that_leads_with_the_verdict(self):
        full = big_result()
        s = mcp_budget.over(full, name="motion_study")
        text = mcp_budget.compact(s)
        self.assertLessEqual(len(text), mcp_budget.CAP)
        self.assertGreater(len(mcp_budget.compact(full)), 5 * mcp_budget.CAP)
        keys = list(s)
        self.assertEqual(keys[:2], ["result_id", "summarised"])
        self.assertLess(keys.index("verdict"), keys.index("frames"))
        self.assertEqual((s["verdict"], s["min_gap_mm"]), ("PASS", 0.42))
        self.assertIn("headline", s)
        self.assertIn(f"get_result(id='{s['result_id']}', path='frames')", text)
        self.assertEqual(s["frames"][-1]["all_counted"], {"status": {"FAIL": 429, "PASS": 2571}})   # how many failed

    def test_an_absolute_path_is_never_shortened(self):
        # 10_sheetmetal: a reply quoted the flat pattern's DXF as ".../data/...": a path cut short names no file
        deep = "/private/tmp/" + "/".join(["a-long-folder-name-%d" % i for i in range(9)]) + "/flat-1cc2fc1dad441f80.dxf"
        win = "C:\\Users\\x\\" + "\\".join(["folder-%d" % i for i in range(30)]) + "\\flat.step"
        full = {"verdict": "PASS", "dxf": deep, "step": win, "note": "x" * 900,
                "rows": [{"i": i, "text": "y" * 300, "file": deep} for i in range(400)]}
        s = mcp_budget.over(full, name="flat_pattern")
        self.assertLessEqual(len(mcp_budget.compact(s)), mcp_budget.CAP)
        self.assertEqual((s["dxf"], s["step"]), (deep, win))
        self.assertTrue(all(r["file"] == deep for r in s["rows"] if isinstance(r, dict) and "file" in r))
        self.assertLess(len(s["note"]), 900)                               # ordinary text is still shortened
        self.assertFalse(mcp_budget.is_path("see /tmp/x"))

    def test_pager_round_trip_reads_the_whole_result_back(self):
        full = big_result()
        s = mcp_budget.over(full)
        rid = s["result_id"]
        got, off = [], 0
        while True:
            page = mcp_budget.read(rid, "frames", off)
            self.assertLessEqual(len(mcp_budget.compact(page)), mcp_budget.CAP)
            got += page["value"]
            if "next_offset" not in page:
                break
            off = page["next_offset"]
        self.assertEqual(got, full["frames"])
        text, off = "", 0
        while True:
            page = mcp_budget.read(rid, "notes", off)
            text += page["value"]
            if "next_offset" not in page:
                break
            off = page["next_offset"]
        self.assertEqual(text, full["notes"])
        self.assertEqual(mcp_budget.read(rid, "frames.12.joint.hinge")["value"], full["frames"][12]["joint"]["hinge"])
        self.assertEqual(mcp_budget.read(rid, "frames[3].status")["value"], "PASS")
        with self.assertRaises(KeyError):
            mcp_budget.read(rid, "nope")
        with self.assertRaises(KeyError):
            mcp_budget.read("r999999")

    def test_plan_design_keeps_every_step(self):
        steps = [{"step": i, "id": f"f{i}", "label": f"Feature {i}", "how": "craft.loft " * 30,
                  "route": {"route": "kernel", "because": ["x"] * 50}, "route_plan": {"how": "y" * 3000},
                  "risk": "high", "fallback": ["a" * 300] * 3, "call": {"tool": "add_feature", "with": "z" * 400,
                                                                       "alternative": {"tool": "build_candidates"}}}
                 for i in range(14)]
        r = {"brief": "b1", "plan": {"steps": steps, "features": [{"id": s["id"]} for s in steps], "route": "kernel"},
             "steps": steps, "next": "Step 1: create_design"}
        self.assertGreater(len(mcp_budget.compact(r)), mcp_budget.CAP)
        s = mcp_budget.over(r, name="plan_design")
        self.assertLessEqual(len(mcp_budget.compact(s)), mcp_budget.CAP)
        self.assertEqual([x["id"] for x in s["steps"]], [f"f{i}" for i in range(14)])
        self.assertEqual(s["steps"][0]["call"]["tool"], "add_feature")
        self.assertEqual(s["steps"][0]["call"]["alternative"], "build_candidates")
        self.assertEqual(s["plan"]["features"], [f"f{i}" for i in range(14)])

    def test_a_poll_answers_with_what_changed(self):
        args = {"project": "p1", "job": "j1", "wait_s": 30}
        first = {"state": "running", "progress": 0.2, "outputs": {"step": "x" * 3000}, "checks": [1, 2, 3]}
        self.assertEqual(mcp_budget.poll_delta("get_job", args, first), first)
        same = mcp_budget.poll_delta("get_job", dict(args, wait_s=5), dict(first))
        self.assertEqual(same["state"], "running")
        self.assertNotIn("outputs", same)
        self.assertEqual(set(same["delta"]["unchanged_since_last_poll"]), {"outputs", "checks"})
        self.assertLess(len(mcp_budget.compact(same)), 300)
        done = dict(first, state="done", progress=1.0, checks=[1, 2, 3, 4])
        d = mcp_budget.poll_delta("get_job", args, done)
        self.assertEqual((d["state"], d["checks"]), ("done", [1, 2, 3, 4]))
        self.assertNotIn("outputs", d)
        rid = re.search(r"id='(r\d+)'", d["delta"]["full"]).group(1)
        self.assertEqual(mcp_budget.read(rid)["value"], done)
        # another job, or a full read, is whole
        self.assertEqual(mcp_budget.poll_delta("get_job", dict(args, job="j2"), first), first)
        self.assertEqual(mcp_budget.poll_delta("get_strength_study", {"project": "p1", "study": "s", "full": True},
                                               first), first)

    def test_warnings_are_said_once_per_design(self):
        w = [{"rule": "lump", "feature": "lid_and_pins", "message": "joins two operations"}]
        a = mcp_budget.once("p1", {"head": 3, "preflight": w})
        self.assertEqual(a["preflight"], w)
        b = mcp_budget.once("p1", {"head": 4, "preflight": w + [{"rule": "x", "message": "new"}]})
        self.assertEqual(b["preflight"], [{"rule": "x", "message": "new"}])
        self.assertEqual(b["preflight_said_before"], 1)
        c = mcp_budget.once("p1", {"head": 5, "preflight": w})
        self.assertNotIn("preflight", c)
        self.assertEqual(c["preflight_said_before"], 1)
        self.assertEqual(mcp_budget.once("p2", {"preflight": w})["preflight"], w)     # another design
        mcp_budget.once("p1", {"head": 6})                                             # fixed: nothing listed
        mcp_budget.once("p1", {"head": 7, "preflight": []})
        self.assertEqual(mcp_budget.once("p1", {"head": 8, "preflight": [{"rule": "y"}]})["preflight"], [{"rule": "y"}])

    def test_off_outside_the_stdio_server(self):
        with mock.patch.dict(os.environ, {"FORM_RESULT_BUDGET": ""}), mock.patch.dict(mcp_budget.ON, {"on": False}):
            r = big_result()
            self.assertIs(mcp_budget.budget("motion_study", {}, r), r)


class ThroughTheServer(unittest.TestCase):
    """The budget and get_result as an agent meets them: a registered tool, call_tool, text content."""

    def setUp(self):
        mcp_budget.reset()
        self.env = mock.patch.dict(os.environ, {"FORM_RESULT_BUDGET": "1", "FORM_TOOLSET": "all"})
        self.env.start()
        self.srv = mcp_server.build()

        @self.srv.tool()
        async def synthetic_study(project: str = "p") -> dict:
            return big_result()

        @self.srv.tool()
        async def boom() -> dict:
            mcp_toolsets.from_env(123)            # a bug in engine code: int has no strip()

    def tearDown(self):
        self.env.stop()

    def call(self, name, args):
        return asyncio.run(self.srv.call_tool(name, args))

    def refused(self, name, args) -> str:
        from mcp.server.mcpserver.exceptions import ToolError
        with self.assertRaises(ToolError) as e:
            self.call(name, args)
        return str(e.exception)

    def test_cap_and_pager_round_trip(self):
        text = text_of(self.call("synthetic_study", {}))
        self.assertLessEqual(len(text), mcp_budget.CAP)
        s = json.loads(text)
        self.assertNotIn("\n ", text)                    # compact
        page = json.loads(text_of(self.call("get_result", {"id": s["result_id"], "path": "frames", "offset": 2990})))
        self.assertEqual(page["value"], big_result()["frames"][2990:])
        self.assertEqual(page["items"], "2990-2999 of 3000")
        self.assertIn("No result", self.refused("get_result", {"id": "r0", "path": ""}))

    def test_engine_bugs_are_internal_and_recorded(self):
        with mock.patch("form.crash.record_exception") as rec:
            t = self.refused("boom", {})
        self.assertIn("internal error in boom", t)
        self.assertIn("not your input", t)
        self.assertNotIn("change the input", t)
        rec.assert_called_once()

    def test_a_server_bug_inside_the_worker_is_not_the_input(self):
        async def cam_plan(project: str):
            return await mcp_server._run(mcp_toolsets.from_env, 7)
        from mcp.server.mcpserver.exceptions import ToolError
        with mock.patch("form.crash.record_exception") as rec, self.assertRaises(ToolError) as e:
            asyncio.run(mcp_server._explained(cam_plan)(project="p"))
        self.assertIn("internal error in cam_plan", str(e.exception))
        self.assertEqual(rec.call_count, 1)               # recorded once, by _run


class TextContent(unittest.TestCase):
    def test_a_list_of_text_stays_text_blocks(self):
        # edit_design(look=False) returns [its JSON]: each string is a text block, never the JSON of a list of strings
        with mock.patch.object(mcp_budget, "active", return_value=True):
            out = mcp_budget.budget("edit_design", {}, ['{\n "head": 2,\n "changed": []\n}'])
        self.assertEqual(len(out), 1)
        self.assertIsInstance(out[0], str)
        self.assertEqual(json.loads(out[0])["head"], 2)


class Toolsets(unittest.TestCase):
    def build(self, toolset: str):
        with mock.patch.dict(os.environ, {"FORM_TOOLSET": toolset}):
            return mcp_server.build()

    @staticmethod
    def tokens(srv) -> int:
        tools = asyncio.run(srv.list_tools())
        chars = sum(len(json.dumps(t.model_dump(mode="json", by_alias=True, exclude_none=True), separators=(",", ":")))
                    for t in tools)
        return (chars + len(srv.instructions or "")) // 4

    def test_every_tool_is_in_the_core_or_a_pack(self):
        names = [t.name for t in asyncio.run(self.build("all").list_tools())]
        self.assertEqual([n for n in names if n not in mcp_toolsets.CORE and not mcp_toolsets.pack_of(n)], [])
        listed = set(mcp_toolsets.CORE) | {t for _w, ts in mcp_toolsets.PACKS.values() for t in ts}
        self.assertEqual(sorted(listed - set(names)), [])
        seen = [t for _w, ts in mcp_toolsets.PACKS.values() for t in ts]
        self.assertEqual(len(seen), len(set(seen)), "a tool in two packs")

    def test_first_turn_per_adapter(self):
        from form.agents import ADAPTERS
        from form.chat import Chat
        fake = SimpleNamespace(cfg={"chat": {}})
        sizes = {}
        for aid, adapter in ADAPTERS.items():
            ts = Chat.toolset(fake, adapter)
            sizes.setdefault(ts, self.tokens(self.build(ts)) if ts != "all" else None)
            if aid == "claude":
                self.assertEqual(ts, "all")
            else:
                self.assertEqual(ts, "core", aid)
        self.assertLess(sizes["core"], 25_000)
        srv = self.build("core")
        self.assertEqual({t.name for t in asyncio.run(srv.list_tools())}, set(mcp_toolsets.CORE))
        self.assertIn("load_tools", srv.instructions)
        # a person's setting wins
        self.assertEqual(Chat.toolset(SimpleNamespace(cfg={"chat": {"codex_toolset": "all"}}), ADAPTERS["codex"]), "all")

    def test_load_tools(self):
        srv = self.build("core")
        n0 = len(asyncio.run(srv.list_tools()))
        r = json.loads(text_of(asyncio.run(srv.call_tool("load_tools", {"pack": "fea"}))))
        self.assertEqual(r["loaded"], ["strength"])
        self.assertTrue(any(x.startswith("strength_study(project*") for x in r["added"]))
        names = {t.name for t in asyncio.run(srv.list_tools())}
        self.assertLessEqual(set(mcp_toolsets.PACKS["strength"][1]), names)
        self.assertEqual(len(names), n0 + len(mcp_toolsets.PACKS["strength"][1]))
        from mcp.server.mcpserver.exceptions import ToolError
        with self.assertRaises(ToolError) as e:
            asyncio.run(srv.call_tool("load_tools", {"pack": "nope"}))
        self.assertIn("Unknown pack nope", str(e.exception))
        # a client that keeps its first list calls through load_tools
        via = asyncio.run(srv.call_tool("load_tools", {"pack": "project", "call": "brief_presets", "args": {}}))
        self.assertFalse(via.is_error, text_of(via))
        self.assertIn("brief_presets", {t.name for t in asyncio.run(srv.list_tools())})
        asyncio.run(srv.call_tool("load_tools", {"pack": "all"}))
        self.assertEqual(len(asyncio.run(srv.list_tools())), len(asyncio.run(self.build("all").list_tools())))

    def test_claude_code_loads_every_tool_the_instructions_name(self):
        from form import chat
        srv = self.build("all")
        names = [t.name for t in asyncio.run(srv.list_tools())]
        packs = re.search(r"in packs:(.*?)\.\n\n", mcp_server.INSTRUCTIONS, re.S)
        self.assertTrue(packs, "the instructions list the packs")
        listed = [p.strip() for p in re.sub(r"\([^)]*\)", "", " ".join(packs.group(1).split())).split(",")]
        self.assertEqual(sorted(listed), sorted(mcp_toolsets.PACKS))       # every pack, by its name
        # pack names are not calls: the rest of the text names only tools loaded up front. A tool name with an
        # underscore is a tool wherever it stands; a one-word name that is also an English word (drawing, texture,
        # measure) counts when it is called, name(
        text = mcp_server.INSTRUCTIONS.replace(packs.group(0), "") + chat.PROMPT
        named = {n for n in names
                 if re.search(r"(?<![A-Za-z0-9_])" + n + (r"(?![A-Za-z0-9_])" if "_" in n else r"\("), text)}
        self.assertLessEqual({"design_guide", "create_design", "edit_design", "verify", "triage"}, named)
        self.assertEqual(sorted(named - set(mcp_server.ALWAYS_LOAD)), [])
        always = {t.name for t in asyncio.run(srv.list_tools()) if (t.meta or {}).get("anthropic/alwaysLoad")}
        self.assertEqual(always, set(mcp_server.ALWAYS_LOAD))
        # Claude Code's first turn is the core: the same tools an agent without tool search starts with, less
        # load_tools (its own tool search does that); everything else is named by its pack
        self.assertEqual(always, set(mcp_toolsets.CORE) - {"load_tools"})
        self.assertLess(self.tokens_of(always), 15_000)

    def tokens_of(self, names) -> int:
        srv = self.build("all")
        return sum(len(json.dumps(t.model_dump(mode="json", by_alias=True, exclude_none=True), separators=(",", ":")))
                   for t in asyncio.run(srv.list_tools()) if t.name in names) // 4

    def test_routes_name_their_pack(self):
        with mock.patch.dict(mcp_server.S, {"toolset": set(mcp_toolsets.CORE)}):
            out = mcp_server._packs_needed({"route": "parametric", "steps": ["reconstruct(path)", "render(view)"]},
                                           ["mesh"])
            self.assertEqual(out["load_tools"], ["mesh"])
            self.assertIn('load_tools("mesh")', out["load_note"])
            self.assertNotIn("load_tools", mcp_server._packs_needed({"steps": ["render(view)"]}))
        with mock.patch.dict(mcp_server.S, {"toolset": None}):
            self.assertNotIn("load_tools", mcp_server._packs_needed({"steps": ["reconstruct(path)"]}, ["mesh"]))


if __name__ == "__main__":
    unittest.main()
