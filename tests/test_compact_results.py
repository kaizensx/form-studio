"""get_project and critique stay small on big designs: parameters summarised (changed or sourced first, the rest one
get_result away), and a later critique pass says only what changed since the last."""
import asyncio
import atexit
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-compact-results-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")
os.environ.setdefault("FORM_STATS_ENDPOINT", "off")
os.environ.setdefault("FORM_NO_STATS_THREAD", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import mcp_budget, mcp_server  # noqa: E402

N = 60
SOURCE = ("from build123d import Box\nfrom form.featureprog import FeatureDesign, feature\n"
          "from form.recipes.base import Param\n\n\nclass Design(FeatureDesign):\n    title = \"Many params\"\n"
          "    params = [\n" +
          "".join(f"        Param(\"p{i:02d}\", \"Param {i}\", {10 + i}, 1, 500, 1, \"mm\", \"form\", \"plate\"),\n"
                  for i in range(N)) +
          "    ]\n\n    @feature(\"Plate\")\n    def plate(self, v, body):\n        return Box(v[\"p00\"], 20, 4)\n")


def _text(r) -> str:
    return "".join(getattr(c, "text", "") for c in r.content)


class GetProjectParameters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = mcp_server.studio()
        cls.pid = cls.st.create_design("Many params", SOURCE)["id"]
        cls.st.commit(cls.st.load(cls.pid), {"p41": 99.0}, provenance={"p41": {"source": "measured", "sigma": 0.1}})
        cls.server = mcp_server.build()

    def call(self, **kw):
        r = asyncio.run(self.server.call_tool("get_project", {"project": self.pid, **kw}))
        return json.loads(_text(r))

    def test_parameters_are_summarised_changed_first(self):
        d = self.call()
        params = d["parameters"]
        self.assertEqual(len(params), 24)
        self.assertEqual(next(iter(params)), "p41")             # the measured, changed one leads
        self.assertIn("measured", params["p41"])
        more = d["parameters_more"]
        whole = self.call(full=True)["parameters"]                  # N declared, plus the numbers lifted from code
        self.assertGreaterEqual(len(whole), N)
        self.assertEqual((more["shown"], more["of"], more["changed_or_sourced"]), (24, len(whole), 1))
        rid = more["all"].split("'")[1]
        mcp_budget.read(rid, "parameters")                     # the call it names reads them
        self.assertEqual(len(mcp_budget.kept(rid)["parameters"]), len(whole))

    def test_full_lists_every_parameter(self):
        d = self.call(full=True)
        self.assertGreaterEqual(len(d["parameters"]), N)
        self.assertNotIn("parameters_more", d)

    def test_the_summary_is_much_smaller(self):
        small, whole = self.call(), self.call(full=True)
        self.assertLess(len(json.dumps(small["parameters"])) * 2, len(json.dumps(whole["parameters"])))


class CritiqueDelta(unittest.TestCase):
    def test_first_pass_whole_later_pass_only_changes(self):
        key = "critique:probe-delta"
        first = {"project": "x", "rev": 3, "metrics": {"symmetry": 0.9, "sliver_faces": 0, "walls": {"p2_mm": 1.2}},
                 "checklist": [{"question": "q", "attention": True}], "aesthetic": {"mean": 3.0, "passed": False},
                 "next": "n"}
        always = ("project", "rev", "next")
        self.assertEqual(mcp_budget.pass_delta(key, first, always=always), first)
        second = json.loads(json.dumps(first))
        second["rev"] = 4
        second["metrics"]["symmetry"] = 0.95
        d = mcp_budget.pass_delta(key, second, always=always)
        self.assertEqual(d["metrics"], {"symmetry": 0.95})                 # only the metric that moved
        self.assertNotIn("checklist", d)
        self.assertNotIn("aesthetic", d)
        self.assertIn("checklist", d["since_last_pass"]["unchanged"])
        self.assertEqual((d["project"], d["rev"], d["next"]), ("x", 4, "n"))
        rid = d["since_last_pass"]["whole_pass"].split("'")[1]
        self.assertEqual(mcp_budget.kept(rid), second)
        self.assertEqual(mcp_budget.pass_delta(key, second, full=True), second)

    def test_critique_tool_passes_through_the_delta(self):
        import inspect
        src = inspect.getsource(mcp_server.build)
        self.assertIn('pass_delta(f"critique:{project}"', src)


if __name__ == "__main__":
    unittest.main()
