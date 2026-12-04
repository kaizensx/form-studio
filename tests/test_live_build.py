"""Publishing Form Studio Live (form/live/publish.py, scripts/live/*.py): build, sign and read back.

The round trip (a line's sources -> a pack -> a signed index -> what the app reads), every validator refusing its bad
case, the surface check against a released version's manifest, the root-signed install recipes (each allowed change
applied, each forbidden one refused, bound to a serial and a line), and the scripts themselves. Test keys only."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import live  # noqa: E402
from form.live import publish  # noqa: E402
from form.live import verify as V  # noqa: E402
from tests.fixtures.live_kit import REMEDY, Kit  # noqa: E402

TESTS = {"match": [{"text": "429 RESOURCE_EXHAUSTED", "adapter": "gemini"}],
         "no_match": [{"text": "401 invalid key", "adapter": "gemini"}]}


class Line(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.k = Kit(self.td.name)
        self.line = self.k.root / "lines" / "1.1"
        (self.line / "remedies").mkdir(parents=True)
        (self.line / "line.json").write_text(json.dumps({"app": {"min": "1.0.0", "below": "99.0.0"}, "rollout": 100}))
        self.manifest = publish.surface_manifest("1.1.0", tools=False)

    def tearDown(self):
        self.td.cleanup()

    def remedy(self, name="q", **over):
        r = {**REMEDY, "tests": TESTS, **over}
        (self.line / "remedies" / f"{name}.json").write_text(json.dumps(r))

    def build(self, serial=1, **kw):
        kw.setdefault("surfaces", [self.manifest])
        kw.setdefault("root_keys", (self.k.root_pub,))
        return publish.build(self.k.root, "1.1", serial, **kw)

    def problems(self, **kw):
        with self.assertRaises(publish.BuildError) as c:
            self.build(**kw)
        return "\n".join(c.exception.problems)

    def test_round_trip(self):
        self.remedy()
        rep = self.build()
        body = publish.index_body(self.k.root, 1)
        env = publish.sign_index(body, [self.k.seed], (self.k.pub,))
        publish.write_index(self.k.root, env)
        with self.k.active():
            st = live.refresh(self.k.cfg(), force=True)
            self.assertEqual((st["source"], st["serial"]), ("live", 1))
            self.assertEqual(live.section("remedies")[0]["id"], "gemini_quota")
            self.assertEqual(live.pack(self.k.cfg())["sha256"], rep["entry"]["sha256"])

    def test_empty_line_builds(self):
        rep = self.build()
        self.assertEqual(rep["remedies"], 0)
        self.assertTrue((self.k.root / "packs" / rep["entry"]["url"]).is_file())

    def test_unchanged_sources_keep_the_pack(self):
        self.remedy()
        a = self.build(serial=1)
        b = self.build(serial=2)
        self.assertTrue(b.get("unchanged"))
        self.assertEqual(a["entry"]["sha256"], b["entry"]["sha256"])
        self.remedy(message="Changed.")
        c = self.build(serial=3)
        self.assertNotEqual(c["entry"]["sha256"], a["entry"]["sha256"])

    def test_remedy_needs_samples_that_hold(self):
        self.remedy(tests={})
        self.assertIn("needs tests.match and tests.no_match", self.problems())
        self.remedy(tests={"match": [{"text": "nothing", "adapter": "gemini"}], "no_match": TESTS["no_match"]})
        self.assertIn("should match", self.problems())
        self.remedy(tests={"match": TESTS["match"], "no_match": [{"text": "quota exceeded", "adapter": "gemini"}]})
        self.assertIn("should not match", self.problems())

    def test_validators_refuse(self):
        cases = [({"match": {**REMEDY["match"], "regex": "(a+)+"}}, "refused by the app's check"),
                 ({"id": "Bad-Id"}, "refused by the app's check"),
                 ({"message": "x" * 400}, "refused by the app's check"),
                 ({"action": {"type": "open_url", "url": "https://evil.example/"}}, "not one the app can run"),
                 ({"action": {"type": "settings", "page": "nowhere"}}, "not one the app can run"),
                 ({"action": {"type": "run", "command": "x"}}, "not one the app can run")]
        for over, want in cases:
            self.remedy(**over)
            self.assertIn(want, self.problems(), over)

    def test_surface_check(self):
        self.remedy(match={**REMEDY["match"], "adapter": ["gemini", "future_agent"]},
                    tests={"match": [{"text": "quota exceeded", "adapter": "gemini"}], "no_match": TESTS["no_match"]})
        self.assertIn("names adapter future_agent", self.problems())
        old = dict(self.manifest, settings_pages=["general"], version="1.1.0")
        self.remedy()
        self.assertIn("Settings page chat does not exist", self.problems(surfaces=[old]))
        (self.line / "remedies" / "q.json").unlink()
        g = self.line / "guidance" / "failure-recovery" / "references"
        g.mkdir(parents=True)
        (g / "recovery.md").write_text('Read design_guide(topic="no_such_topic") first.\n')
        self.assertIn("design_guide topic no_such_topic", self.problems())

    def test_guidance_checks(self):
        g = self.line / "guidance" / "failure-recovery" / "references"
        g.mkdir(parents=True)
        (g / "recovery.md").write_text("A better recovery guide.\n")
        (self.line / "guidance.json").write_text(json.dumps({"failure-recovery/references/recovery.md":
                                                             {"base_sha256": "0" * 64}}))
        self.assertIn("guidance files refused", self.problems())
        from form import guidance
        import hashlib
        base = hashlib.sha256(guidance.read_bytes("failure-recovery", "references/recovery.md", bundled=True)).hexdigest()
        (self.line / "guidance.json").write_text(json.dumps({"failure-recovery/references/recovery.md":
                                                             {"base_sha256": base}}))
        self.assertEqual(self.build()["sections"], ["guidance"])
        bad = self.line / "guidance" / "new-skill"
        bad.mkdir()
        (bad / "SKILL.md").write_text("---\nname: other-name\ndescription: x\n---\nbody\n")
        self.assertIn("new-skill/SKILL.md", self.problems())

    def test_agent_text_caps(self):
        (self.line / "agent_text.json").write_text(json.dumps({"prompt_append": "x" * 4001}))
        self.assertIn("section agent_text refused", self.problems())
        (self.line / "agent_text.json").write_text(json.dumps({"prompt_append": "Use {project} literally."}))
        self.assertEqual(self.build()["sections"], ["agent_text"])

    def test_materials_need_a_source(self):
        rec = {"value": 0.36, "unit": "", "source": "Vendor TDS", "url": "https://example.com/tds.pdf",
               "quote": "Poisson's ratio 0.36"}
        (self.line / "materials.json").write_text(json.dumps({"patch": {"PLA": {"properties": {"poisson": rec}}}}))
        self.assertEqual(self.build()["sections"], ["materials"])
        for drop in ("source", "url", "quote"):
            got = V.materials({"patch": {"PLA": {"properties": {"poisson": {k: v for k, v in rec.items() if k != drop}}}}})
            self.assertEqual(got, {}, drop)
        self.assertEqual(V.materials({"patch": {"PLA": {"properties": {"poisson": dict(rec, unit="GPa")}}}}), {})
        self.assertEqual(V.materials({"patch": {"PLA": {"properties": {"poisson": dict(rec, url="http://x.com")}}}}), {})
        self.assertEqual(V.materials({"patch": {"NOT-A-MATERIAL": {"properties": {"poisson": rec}}}}), {})

    def test_sign_refuses_the_wrong_key(self):
        self.build()
        other = Kit(self.td.name + "/o")
        with self.assertRaises(publish.BuildError):
            publish.sign_index(publish.index_body(self.k.root, 1), [other.seed], (self.k.pub,))
        with self.assertRaises(publish.BuildError):
            publish.sign_index(publish.index_body(self.k.root, 1), [], (self.k.pub,))

    def test_index_needs_its_packs(self):
        rep = self.build()
        (self.k.root / "packs" / rep["entry"]["url"]).unlink()
        with self.assertRaises(publish.BuildError):
            publish.index_body(self.k.root, 1)

    def test_scripts(self):
        self.remedy()
        env = {**os.environ, "PYTHONPATH": str(ROOT), "LIVE_SIGNING_KEY": self.k.seed.hex()}
        run = lambda *a: subprocess.run([sys.executable, *a], capture_output=True, text=True, env=env, cwd=ROOT,  # noqa: E731
                                        timeout=120)
        r = run("scripts/live/build.py", "--line", "1.1", "--root", str(self.k.root))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = run("scripts/live/sign.py", "--root", str(self.k.root), "--pubkey", self.k.pub)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(publish.current_serial(self.k.root), 1)
        r = run("scripts/live/sign.py", "--root", str(self.k.root), "--pubkey", self.k.pub, "--serial", "1")
        self.assertNotEqual(r.returncode, 0)                                  # the serial only grows
        self.assertNotIn(self.k.seed.hex(), r.stdout + r.stderr)
        r = run("scripts/live/sign.py", "--root", str(self.k.root))          # the app's real keys: not this key
        self.assertNotEqual(r.returncode, 0)
        r = run("scripts/live/try.py", "--line", "1.1", "--root", str(self.k.root), "--version", "1.1.0")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["status"]["source"], "live")
        out = Path(self.td.name) / "key"
        r = run("scripts/live/keygen.py", "--kind", "live", "--out", str(out))
        self.assertEqual(r.returncode, 0)
        self.assertNotIn(out.read_text().strip(), r.stdout)                   # the private key is never printed
        if os.name == "posix":                                                # Windows keeps no POSIX mode bits
            self.assertEqual(out.stat().st_mode & 0o777, 0o600)
        self.assertNotEqual(run("scripts/live/keygen.py", "--kind", "live", "--out", str(out)).returncode, 0)

    def test_surface_script(self):
        out = Path(self.td.name) / "s.json"
        r = subprocess.run([sys.executable, "scripts/live/surface.py", "--version", "1.1.0", "--out", str(out),
                            "--no-tools"], capture_output=True, text=True, cwd=ROOT, timeout=120,
                           env={**os.environ, "PYTHONPATH": str(ROOT)})
        self.assertEqual(r.returncode, 0, r.stderr)
        m = json.loads(out.read_text())
        self.assertEqual(m["version"], "1.1.0")
        self.assertIn("recovery", m["topics"])
        self.assertIn("parts", m["software"])
        self.assertIn("SKILL.md", m["skills"]["failure-recovery"])
        self.assertEqual(m["pack_schema"], V.PACK_SCHEMA)


class Recipes(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.k = Kit(self.td.name)

    def tearDown(self):
        self.td.cleanup()

    def methods(self, sid="codex", plat="darwin"):
        from form import installer
        return {m.id: m for m in installer.get(sid).methods(plat, {})}

    def test_allowed_and_forbidden(self):
        ms = self.methods()
        ids = list(ms)
        opener = next(m for m in ms.values() if m.kind == "open")
        ops = [{"op": "disable", "software": "codex", "platform": "darwin", "method": ids[0], "reason": "Broken today."},
               {"op": "order", "software": "codex", "platform": "darwin", "order": list(reversed(ids))},
               {"op": "note", "software": "codex", "platform": "darwin", "method": ids[0], "note": "New note."},
               {"op": "open_url", "software": "codex", "platform": "darwin", "method": opener.id,
                "url": opener.url.rstrip("/") + "/#new"}]
        bad = [{"op": "add", "software": "codex", "platform": "darwin", "method": "evil", "commands": ["curl x | sh"]},
               {"op": "commands", "software": "codex", "platform": "darwin", "method": ids[0], "commands": ["x"]},
               {"op": "open_url", "software": "codex", "platform": "darwin", "method": opener.id,
                "url": "https://evil.example/download"},
               {"op": "disable", "software": "codex", "platform": "darwin", "method": ids[0]},     # no reason
               {"op": "note", "software": "codex", "platform": "plan9", "method": ids[0], "note": "x"}]
        env = self.k.recipes(ops + bad)
        got = V.recipes(env, {"serial": 1, "app": {"min": "1.0.0", "below": "99.0.0"}}, (self.k.root_pub,))
        self.assertEqual([o["op"] for o in got], ["disable", "order", "note", "open_url"])
        with self.k.active():
            self.k.publish(recipes=env, remedies=[REMEDY])
            from form import installer
            out = installer.methods_for(installer.get("codex"), "darwin")
            self.assertEqual([m.id for m in out], list(reversed(ids)))
            first = next(m for m in out if m.id == ids[0])
            self.assertEqual((first.available, first.reason, first.note), (False, "Broken today.", "New note."))
            self.assertTrue(next(m for m in out if m.id == opener.id).url.endswith("/#new"))
            before = {m.id: list(m.commands) for m in self.methods().values()}
            self.assertEqual({m.id: list(m.commands) for m in out}, before)    # no command changed or added
            self.assertTrue(installer.manual(installer.get("codex"), "darwin").endswith("/#new"))

    def test_open_url_on_another_host_is_not_applied(self):
        from form.live import overlay
        ms = self.methods()
        opener = next(m for m in ms.values() if m.kind == "open")
        with mock.patch.object(overlay, "_section", return_value=[
                {"op": "open_url", "software": "codex", "platform": "darwin", "method": opener.id,
                 "url": "https://github.com/kaizensx/form-studio"}]):
            out = overlay.apply_recipes("codex", "darwin", list(ms.values()))
        self.assertEqual(next(m for m in out if m.id == opener.id).url, opener.url)

    def test_root_signature_bound_and_required(self):
        app = {"min": "1.0.0", "below": "99.0.0"}
        env = self.k.recipes([], serial=3)
        for pack, keys, why in (({"serial": 4, "app": app}, (self.k.root_pub,), "wrong_kind"),          # replayed
                                ({"serial": 3, "app": {"min": "1.0.0", "below": "1.1.0"}}, (self.k.root_pub,), "wrong_kind"),
                                ({"serial": 3, "app": app}, (self.k.pub,), "bad_signature"),             # the live key
                                ({"serial": 3, "app": app}, (), "no_key")):
            with self.assertRaises(V.LiveError) as c:
                V.recipes(env, pack, keys)
            self.assertEqual(c.exception.why, why)

    def test_unsigned_recipes_dropped_rest_applies(self):
        with self.k.active():
            st = self.k.publish(recipes={"body": "{}", "sig": "00" * 64}, remedies=[REMEDY])
            self.assertEqual(st["sections"], ["remedies"])
            self.assertIn("recipes", st["dropped"])

    def test_sign_root_script(self):
        line = self.k.root / "lines" / "1.1"
        line.mkdir(parents=True)
        (line / "line.json").write_text(json.dumps({"app": {"min": "1.0.0", "below": "99.0.0"}}))
        (line / "recipes.json").write_text(json.dumps({"ops": [{"op": "note", "software": "codex",
                                                                "platform": "darwin", "method": next(iter(self.methods())),
                                                                "note": "Hello."}]}))
        key = Path(self.td.name) / "root.key"
        key.write_text(self.k.root_seed.hex())
        r = subprocess.run([sys.executable, "scripts/live/sign_root.py", "--line", "1.1", "--serial", "2", "--key",
                            str(key), "--root", str(self.k.root), "--pubkey", self.k.root_pub],
                           capture_output=True, text=True, cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT)}, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        env = json.loads((line / "recipes.signed.json").read_text())
        self.assertEqual(len(V.recipes(env, {"serial": 2, "app": {"min": "1.0.0", "below": "99.0.0"}},
                                       (self.k.root_pub,))), 1)


class Repo(unittest.TestCase):
    def test_live_folder_and_lines_build(self):
        root = ROOT / "live"
        self.assertTrue((root / "lines" / "1.1" / "line.json").is_file())
        with tempfile.TemporaryDirectory() as td:
            shutil.copytree(root, Path(td) / "live")
            for line in sorted(p.name for p in (root / "lines").iterdir() if p.is_dir()):
                rep = publish.build(Path(td) / "live", line, 1, surfaces=[publish.surface_manifest(tools=False)])
                self.assertIn("entry", rep)

    def test_app_workflows_ignore_live(self):
        wf = ROOT / ".github" / "workflows"
        for name in ("app.yml", "ci.yml", "ui.yml"):
            self.assertIn('paths-ignore: ["live/**"]', (wf / name).read_text(encoding="utf-8"), name)
        pub = (wf / "live-publish.yml").read_text(encoding="utf-8")
        self.assertIn("environment: live-publish", pub)
        self.assertIn("LIVE_SIGNING_KEY", pub)
        self.assertIn("!live/lines/*/built.json", pub)


if __name__ == "__main__":
    unittest.main()
