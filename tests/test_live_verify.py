"""Form Studio Live: the signed index and the pack it points at (form/live/verify.py, form/live/keys.py).

Every refusal the design lists: a bad signature, the wrong kind, a lower serial, an expired index, a revoked pack, a
pack whose hash or size is not the index's, an oversize index or pack, an absolute or foreign pack URL, no key
(Live off), and a test key named in the environment for an https index. Test keys only; the real keys are checked to
be valid public keys and never used to sign."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form.live import keys  # noqa: E402
from form.live import verify as V  # noqa: E402
from form.modules import ed25519  # noqa: E402
from tests.fixtures.live_kit import APP, Kit, stamp  # noqa: E402


class Index(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.k = Kit(self.td.name)
        self.e = self.k.pack(remedies=[])
        self.now = time.time()

    def tearDown(self):
        self.td.cleanup()

    def check(self, env, min_serial=0, keys_=None):
        return V.verify_index(env, keys_ or (self.k.pub,), self.now, min_serial)

    def refused(self, why, env, **kw):
        with self.assertRaises(V.LiveError) as c:
            self.check(env, **kw)
        self.assertEqual(c.exception.why, why)

    def test_good_index(self):
        idx = self.check(self.k.index_env([self.e], serial=7))
        self.assertEqual(idx["serial"], 7)
        self.assertEqual(V.select(idx, "1.1.0")["sha256"], self.e["sha256"])

    def test_bad_signature(self):
        env = self.k.index_env([self.e])
        env["body"] = env["body"].replace('"serial":1', '"serial":2')
        self.refused("bad_signature", env)
        other = Kit(self.td.name + "/o")
        self.refused("bad_signature", other.index_env([self.e]))          # signed with another key

    def test_rotation_second_signature(self):
        new = Kit(self.td.name + "/n")
        env = self.k.index_env([self.e], seeds=[new.seed, self.k.seed])
        self.assertEqual(self.check(env, keys_=(self.k.pub,))["serial"], 1)   # an old app knows only the old key
        self.assertEqual(self.check(env, keys_=(new.pub,))["serial"], 1)

    def test_wrong_kind(self):
        self.refused("wrong_kind", self.k.index_env([self.e], kind="form-schedule"))

    def test_rollback(self):
        self.refused("rollback", self.k.index_env([self.e], serial=4), min_serial=5)
        self.assertEqual(self.check(self.k.index_env([self.e], serial=5), min_serial=5)["serial"], 5)

    def test_expired(self):
        self.refused("expired", self.k.index_env([self.e], issued=stamp(-50), expires=stamp(-1)))

    def test_oversize(self):
        env = self.k.index_env([self.e], extra={"pad": "x" * V.INDEX_MAX})
        self.refused("parse", env)

    def test_no_key_means_off(self):
        with self.assertRaises(V.LiveError) as c:
            V.verify_index(self.k.index_env([self.e]), (), self.now)
        self.assertEqual(c.exception.why, "no_key")

    def test_revoked_pack_skipped(self):
        idx = self.check(self.k.index_env([self.e], revoked=[self.e["sha256"]]))
        self.assertIsNone(V.select(idx, "1.1.0"))

    def test_absolute_or_foreign_url_refused(self):
        for url in ("https://evil.example/pack.json.gz", "../packs/" + self.e["url"], "/" + self.e["url"],
                    "pack-000000000000.json.gz"):
            e = dict(self.e, url=url)
            idx = self.check(self.k.index_env([e]))
            self.assertEqual(idx["packs"], [], url)

    def test_version_ranges_and_schema(self):
        e1 = self.k.pack(app={"min": "1.0.4", "below": "1.1.0"})
        e2 = self.k.pack(app={"min": "1.1.0", "below": "1.2.0"})
        idx = self.check(self.k.index_env([e1, e2, dict(e2, pack_schema=9)]))
        self.assertEqual(V.select(idx, "1.0.7")["sha256"], e1["sha256"])
        self.assertEqual(V.select(idx, "1.1.0-dev")["sha256"], e2["sha256"])     # a dev build: its base version
        self.assertIsNone(V.select(idx, "1.2.0"))
        self.assertIsNone(V.select({"packs": [dict(e2, pack_schema=9)], "revoked": []}, "1.1.3"))

    def test_rollout(self):
        e = self.k.pack(rollout=10)
        e["rollout"] = 10
        idx = self.check(self.k.index_env([e]))
        self.assertIsNotNone(V.select(idx, "1.1.0", bucket=lambda sha: 3))
        self.assertIsNone(V.select(idx, "1.1.0", bucket=lambda sha: 50))
        self.assertIsNone(V.select(idx, "1.1.0"))                         # no bucket: not in a partial rollout


class Pack(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.k = Kit(self.td.name)

    def tearDown(self):
        self.td.cleanup()

    def raw(self, e):
        return (self.k.root / "packs" / e["url"]).read_bytes()

    def test_open(self):
        e = self.k.pack(remedies=[])
        self.assertEqual(V.open_pack(self.raw(e), e)["kind"], V.PACK_KIND)

    def test_hash_mismatch(self):
        e = self.k.pack(remedies=[])
        other = self.k.pack(pointers={"modules_bad_tags": []})
        for raw, entry in ((self.raw(other), e), (bytes(b ^ 1 if i == 20 else b for i, b in enumerate(self.raw(e))), e)):
            with self.assertRaises(V.LiveError) as c:
                V.open_pack(raw, entry)
            self.assertEqual(c.exception.why, "hash_mismatch")

    def test_app_range_must_be_the_index_entry(self):
        e = self.k.pack(app={"min": "1.0.0", "below": "1.1.0"})
        with self.assertRaises(V.LiveError):
            V.open_pack(self.raw(e), dict(e, app=APP))

    def test_oversize_unpacked(self):
        e = self.k.pack(junk="x" * (V.PACK_MAX + 10))
        with self.assertRaises(V.LiveError) as c:
            V.open_pack(self.raw(e), e)
        self.assertEqual(c.exception.why, "too_large")

    def test_bad_section_dropped_alone(self):
        got, dropped = V.sections({"remedies": "not a list", "pointers": {"library_min_tag": "v1.0.2"},
                                   "future_section": {"x": 1}})
        self.assertEqual(dropped, {"remedies": "parse"})
        self.assertEqual(got["pointers"]["library_min_tag"], "v1.0.2")
        self.assertNotIn("future_section", got)                              # unknown: ignored


class Keys(unittest.TestCase):
    def test_patterns_refuse_a_trailing_newline(self):
        """$ also matches before a final newline: "gemini_quota\\n" passed as an id. The patterns end with \\Z."""
        from form.live import actions
        for rx, ok in ((V.IDENT, "gemini_quota"), (V.NAME, "parts"), (V.SHA, "a" * 64), (V.VERSION, "1.1.0"),
                       (V.DAY, "2026-12-04"), (V.TAG, "v1.1.0"), (V.CLASS, "TimeoutError"),
                       (V.PACK_FILE, "pack-" + "a" * 12 + ".json.gz"), (V.GUIDE_REL, "SKILL.md"),
                       (V.SKILL, "cad-core"), (V.MODULES_TAG, "modules-1.1.1"), (actions._IDENT, "parts"),
                       (actions._ANCHOR, "sw:parts"), (keys._HEX, "a" * 64)):
            self.assertTrue(rx.match(ok), ok)
            self.assertIsNone(rx.match(ok + "\n"), (rx.pattern, ok))

    def test_real_keys_are_public_keys(self):
        self.assertTrue(keys.LIVE_PUBKEYS and keys.ROOT_PUBKEYS)
        for k in keys.LIVE_PUBKEYS + keys.ROOT_PUBKEYS:
            self.assertRegex(k, r"^[0-9a-f]{64}$")
            self.assertIsNotNone(ed25519._decode(bytes.fromhex(k)))
        self.assertNotEqual(keys.LIVE_PUBKEYS[0], keys.ROOT_PUBKEYS[0])

    def test_override_only_for_local_urls(self):
        """The doc said an https index is "always" checked against the bundled keys, while a test run let the
        environment replace them for any address. Now only a local index takes the environment's keys."""
        with mock.patch.dict("os.environ", {"FORM_LIVE_PUBKEY": "ab" * 32, "FORM_LIVE_ROOT_PUBKEY": "cd" * 32}):
            for u in ("file:///x/index.json", "http://127.0.0.1:8123/live/v1/index.json",
                      "https://localhost/live/v1/index.json", "http://[::1]:9/index.json"):
                self.assertEqual(keys.live_keys(u), ("ab" * 32,), u)
                self.assertEqual(keys.root_keys(u), ("cd" * 32,), u)
            for u in ("https://raw.githubusercontent.com/x", "https://localhost.evil.example/x", "", "ftp://127.0.0.1/x"):
                self.assertEqual(keys.live_keys(u), keys.LIVE_PUBKEYS, u)       # a test run is no exception
                self.assertEqual(keys.root_keys(u), keys.ROOT_PUBKEYS, u)

    def test_no_private_key_in_the_package(self):
        src = Path(keys.__file__).read_text(encoding="utf-8")
        self.assertNotIn("SIGNING_KEY=", src)
        found = [m for m in __import__("re").findall(r"[0-9a-f]{64}", src)]
        self.assertEqual(sorted(found), sorted(keys.LIVE_PUBKEYS + keys.ROOT_PUBKEYS))


class Times(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(V.vt("v1.2.3"), (1, 2, 3))
        self.assertTrue(V.is_dev("1.1.0-dev"))
        self.assertFalse(V.is_dev("1.1.0"))
        self.assertIsNone(V.app_range({"min": "1.2.0", "below": "1.1.0"}))
        self.assertIsNone(V.app_range({"min": "1.2", "below": "1.3.0"}))

    def test_index_json_shape(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        k = Kit(td.name)
        env = k.index_env([])
        self.assertEqual(set(env), {"body", "sigs"})
        self.assertEqual(json.loads(env["body"])["kind"], "form-live-index")


if __name__ == "__main__":
    unittest.main()
