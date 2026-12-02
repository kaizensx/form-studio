"""The local CAD study library as the lowest tier of exemplar search (form/exemplars/library.py).

A tiny fixture library is written to a temporary folder: five rows, a four-word embedding model, signatures. Nothing
here reads the person's ~/FORM-library: FORM_LIBRARY points at a folder that does not exist, or at the fixture."""
import shutil
import atexit
import asyncio
import json
import os
import re
import sqlite3
import struct
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="form-exemplar-library-"))
atexit.register(shutil.rmtree, TMP, True)
ABSENT = TMP / "no-library-here"
os.environ["FORM_LIBRARY"] = str(ABSENT)
os.environ.setdefault("FORM_EXEMPLAR_CORPUS_DIR", str(TMP / "no-corpus-here"))

from form import exemplars  # noqa: E402
from form.exemplars import library  # noqa: E402

COLS = ["extrude", "revolve", "loft", "sweep", "fillet", "chamfer", "shell", "hole", "pattern", "mirror", "boolean",
        "hull", "spline", "helix", "thread", "gear", "joint", "sketch", "text", "bbox_mid", "bbox_min", "assembly",
        "complexity"]
VOCAB = ["[PAD]", "[UNK]", "gear", "planetary", "hinge", "box", "bracket", "##s"]
#        i  id      source          licence        status        kind        name                   code
ROWS = [(0, "g1", "gh:ok/gears", "MIT", "ship", "assembly", "planetary gear set",
         "from build123d import *\nring = Cylinder(30, 8)\nsun = Cylinder(8, 8)\nplanets = PolarLocations(18, 3)\n"),
        (1, "g2", "gh:nc/gears", "CC-BY-NC-4.0", "study_only", "assembly", "planetary gear reducer",
         "import cadquery as cq\nr = cq.Workplane().circle(30).extrude(8).fillet(1)\nSECRET_STUDY_CODE = 1\n"),
        (2, "h1", "gh:gpl/hinge", "GPL-3.0", "copyleft", "assembly", "hinge box",
         "hinge = Box(10, 10, 2)\nGPL_ONLY_CODE = 1\n"),
        (3, "x1", "gh:earthtojake/text-to-cad", "MIT", "ship", "part", "gear bracket",
         "bracket = Box(20, 10, 5)\n"),
        (4, "b1", "gh:ok/brackets", "Apache-2.0", "ship", "part", "bracket",
         "b = Box(40, 20, 4)\nb = fillet(b.edges(), 1)\n")]


def _write_safetensors(path: Path, arr: np.ndarray):
    head = json.dumps({"embeddings": {"dtype": "F32", "shape": list(arr.shape),
                                      "data_offsets": [0, arr.nbytes]}}).encode()
    with open(path, "wb") as fh:
        fh.write(struct.pack("<Q", len(head)) + head + arr.astype(np.float32).tobytes())


def make_library(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    m = folder / library.MODEL
    m.mkdir(parents=True, exist_ok=True)
    (m / "tokenizer.json").write_text(json.dumps({"model": {"type": "WordPiece", "unk_token": "[UNK]",
                                                            "continuing_subword_prefix": "##",
                                                            "vocab": {w: i for i, w in enumerate(VOCAB)}}}), encoding="utf-8")
    (m / "config.json").write_text(json.dumps({"normalize": True}), encoding="utf-8")
    table = np.eye(len(VOCAB), 4, dtype=np.float32)
    table[2:6] = np.eye(4)                       # gear, planetary, hinge, box: one axis each
    _write_safetensors(m / "model.safetensors", table)
    con = sqlite3.connect(folder / "index.sqlite")
    con.execute("create table m (i integer primary key, id text, source text, licence text, status text, format text,"
                " kind text, name text, path text, cat text, family text, complexity int, prior real, bbox text,"
                " feats text, extra text, code text)")
    con.execute("create virtual table fts using fts5(text, content='', tokenize='porter')")
    emb = np.zeros((len(ROWS), 4), np.float16)
    for i, rid, src, lic, status, kind, name, code in ROWS:
        feats = {"gear": 1, "joint": 2} if "gear" in name else {"fillet": 1}
        con.execute("insert into m values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (i, rid, src, lic, status, "build123d", kind, name, "", "test", None, 1, 0.5, "[]",
                     json.dumps(feats), "{}", code))
        con.execute("insert into fts(rowid, text) values (?, ?)", (i, name))
        v = np.zeros(4, np.float32)
        for w, ax in (("gear", 0), ("planetary", 1), ("hinge", 2), ("box", 3), ("bracket", 3)):
            if w in name:
                v[ax] = 1
        emb[i] = v / (np.linalg.norm(v) or 1)
    con.commit()
    con.close()
    np.save(folder / "emb.f16.npy", emb)
    np.save(folder / "sig.f32.npy", np.zeros((len(ROWS), len(COLS)), np.float32))
    (folder / "sig_cols.json").write_text(json.dumps(COLS), encoding="utf-8")
    (folder / "curated").mkdir(exist_ok=True)
    (folder / "curated" / "curated.json").write_text(json.dumps([{"id": "g1", "notes": "sun, 3 planets, ring"}]), encoding="utf-8")
    return folder


LIB = make_library(TMP / "lib")


class AbsentLibrary(unittest.TestCase):
    def setUp(self):
        library.reset()

    def test_absent_is_quiet_and_fast(self):
        self.assertFalse(library.installed())
        self.assertFalse(library.enabled())
        t0 = time.perf_counter()
        self.assertEqual(library.hits("planetary gear"), [])
        self.assertEqual(library.seen_in_library("mechanisms"), [])
        self.assertLess(time.perf_counter() - t0, 0.05)

    def test_search_unchanged_without_library(self):
        base = exemplars.search("planetary gearbox", 5)
        with_lib_arg = exemplars.search("planetary gearbox", 5, library=3)
        self.assertEqual(json.dumps(base, sort_keys=True, default=str),
                         json.dumps(with_lib_arg, sort_keys=True, default=str))

    def test_path_is_configurable(self):
        with mock.patch.dict(os.environ, {"FORM_LIBRARY": str(LIB)}):
            self.assertEqual(library.library_dir(), LIB)
            self.assertTrue(library.installed())


class FixtureLibrary(unittest.TestCase):
    def setUp(self):
        library.reset()
        self.env = mock.patch.dict(os.environ, {"FORM_LIBRARY": str(LIB)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        library.reset()

    def test_embedder_tokenizes_wordpiece(self):
        e = library._Embedder(LIB / library.MODEL)
        self.assertEqual(e.ids("Planetary gears!"), [3, 2, 7])      # gear + ##s; '!' is unknown and dropped

    def test_ship_gate_is_default(self):
        got = library.hits("planetary gear", 5)
        self.assertTrue(got)
        for h in got:
            self.assertEqual(h["status"], "ship")
            self.assertTrue(h["may_copy"])
            self.assertIn("licence", h)
            self.assertIn(h["licence"], h["attribution"])
            self.assertEqual(h["tier"], "library")
        self.assertEqual(got[0]["name"], "planetary gear set")
        self.assertEqual(got[0]["notes"], "sun, 3 planets, ring")
        self.assertIn("PolarLocations", got[0]["snippet"])

    def test_study_only_has_no_code(self):
        got = library.hits("planetary gear reducer hinge box", 5, ship_only=False)
        by = {h["status"]: h for h in got}
        self.assertIn("study_only", by)
        self.assertIn("copyleft", by)
        for st in ("study_only", "copyleft"):
            h = by[st]
            self.assertFalse(h["may_copy"])
            self.assertNotIn("snippet", h)
            self.assertNotIn("SECRET_STUDY_CODE", json.dumps(h))
            self.assertNotIn("GPL_ONLY_CODE", json.dumps(h))
            self.assertTrue(h["pattern"])
        self.assertIn("calls: extrude, fillet", " ".join(by["study_only"]["pattern"]))

    def test_text_to_cad_is_excluded(self):
        for ship in (True, False):
            got = library.hits("gear bracket", 10, ship_only=ship)
            self.assertNotIn("x1", [h["id"] for h in got])
            self.assertNotIn("earthtojake", json.dumps(got))

    def test_kind_filter(self):
        got = library.hits("bracket gear", 5, kind="part")
        self.assertEqual([h["id"] for h in got], ["b1"])

    def test_library_never_outranks_a_form_exemplar(self):
        got = exemplars.search("planetary gear", 5, library=3)
        tiers = [h.get("tier", "form") for h in got]
        self.assertIn("library", tiers)
        first = tiers.index("library")
        self.assertTrue(all(t == "library" for t in tiers[first:]))
        self.assertTrue(any(t == "form" for t in tiers[:first]))

    def test_warm_query_under_a_second(self):
        library.hits("planetary gear", 3)
        t0 = time.perf_counter()
        library.hits("hinge box", 3)
        self.assertLess(time.perf_counter() - t0, 1.0)

    def test_switch_off_means_never_read(self):
        with mock.patch.dict(os.environ, {"FORM_USE_EXEMPLARS_LIBRARY": "0"}):
            self.assertFalse(library.enabled())
            self.assertEqual(library.hits("planetary gear"), [])

    def test_seen_in_library_has_no_code(self):
        seen = library.seen_in_library("mechanisms")
        self.assertTrue(seen)
        for s in seen:
            self.assertNotIn("snippet", s)
            self.assertEqual(s["status"], "ship")

    def test_broken_library_returns_empty(self):
        bad = TMP / "broken"
        bad.mkdir(exist_ok=True)
        for n in library.NEEDS:
            (bad / n).write_text("not data", encoding="utf-8")
        self.assertEqual(library.hits("gear", 3, folder=bad), [])

    def test_mcp_tool_pattern_and_licence(self):
        from form import mcp_server
        mcp = mcp_server.build() if hasattr(mcp_server, "build") else None
        if mcp is None:
            self.skipTest("no build() in this server")
        res = asyncio.run(mcp.call_tool("design_examples", {"pattern": "planetary gear"}))
        text = json.dumps(res, default=str)
        self.assertIn("planetary gear set", text)
        self.assertNotIn("SECRET_STUDY_CODE", text)
        res = asyncio.run(mcp.call_tool("design_examples", {"pattern": "planetary gear", "licence": "any"}))
        self.assertIn("study_only", json.dumps(res, default=str))


class NeverRunsLibraryCode(unittest.TestCase):
    def test_static(self):
        src = (ROOT / "form" / "exemplars" / "library.py").read_text(encoding="utf-8")
        code = re.sub(r'"""[\s\S]*?"""', "", src)
        for bad in ("exec(", "eval(", "subprocess", "importlib", "__import__", "runpy", "query.py", "pickle",
                    "allow_pickle=True", "model2vec", "build123d import", "cadquery"):
            self.assertNotIn(bad, code, bad)


if __name__ == "__main__":
    unittest.main()
