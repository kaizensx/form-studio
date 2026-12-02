"""Community tuning (form/tuning.py): the signature check, the fallback to built-in defaults, local data winning over
the pack, and a pack that can never carry identifying data. The signed fixture is shared with the Worker's tests
(services/telemetry/test), so the Worker's WebCrypto signature and this check are proved to agree."""
from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from form import telemetry, tuning, usage_log
from form.modules import ed25519

FX = json.loads((Path(__file__).resolve().parents[1] / "services" / "telemetry" / "test" / "fixtures"
                 / "signed-pack.json").read_text(encoding="utf-8"))
SEED = bytes.fromhex(FX["seed"])


def envelope(pack: dict, seed: bytes = SEED) -> dict:
    body = json.dumps(pack, separators=(",", ":"))
    return {"body": body, "sig": ed25519.sign(seed, body.encode()).hex()}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        (d / "studio.toml").write_text(f'[data]\ndir = "{(d / "data").as_posix()}"\n'
                                       '[stats]\nendpoint = "https://form-telemetry.test.workers.dev"\n', encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {"FORM_CONFIG": str(d / "studio.toml"), "FORM_TUNING_PUBKEY": FX["public"],
                                                "FORM_NO_STATS_THREAD": "1"})
        self.env.start()
        for k in ("FORM_NO_TUNING", "FORM_DATA", "FORM_STATS_ENDPOINT"):
            os.environ.pop(k, None)
        from form import config
        self.cfg = config.load()
        self.data = self.cfg["data"]["dir"]
        tuning._memo.clear()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def install(self, env):
        """A pack fetched and kept, as refresh() keeps it."""
        return tuning.refresh(self.cfg, force=True, fetch=lambda url, cfg=None: env)


class Signature(Base):
    def test_the_workers_signature_verifies(self):
        got = tuning.verify({"body": FX["body"], "sig": FX["sig"]})
        self.assertIsNotNone(got)
        self.assertEqual(got["routes"]["prismatic"]["route"], "kernel")

    def test_a_changed_pack_does_not(self):
        body = FX["body"].replace("kernel", "procedural")
        self.assertIsNone(tuning.verify({"body": body, "sig": FX["sig"]}))

    def test_another_key_does_not(self):
        other = envelope(json.loads(FX["body"]), seed=bytes(32))
        self.assertIsNone(tuning.verify(other))

    def test_without_a_public_key_no_pack_is_used(self):
        self.assertIsNone(tuning.verify({"body": FX["body"], "sig": FX["sig"]}, key=""))
        with mock.patch.dict(os.environ, {"FORM_TUNING_PUBKEY": ""}), mock.patch.object(tuning, "PUBKEY", ""):
            self.install({"body": FX["body"], "sig": FX["sig"]})
            self.assertIsNone(tuning.pack(self.cfg))

    def test_garbage(self):
        for bad in (None, {}, {"body": 1, "sig": "x"}, {"body": FX["body"], "sig": "zz"}, "text",
                    {"body": FX["body"], "sig": FX["sig"][:-2]}):
            self.assertIsNone(tuning.verify(bad))


class Fallback(Base):
    def test_no_pack_means_built_in_defaults(self):
        self.assertIsNone(tuning.pack(self.cfg))
        self.assertIsNone(tuning.deadline_ms(self.cfg, "faces", "100-999", local=[]))
        self.assertEqual(tuning.route_for(self.cfg, "prismatic"), "")
        self.assertFalse(tuning.refine_off(self.cfg, "parting_line"))
        self.assertEqual(tuning.hints(self.cfg), [])
        self.assertFalse(tuning.status(self.cfg)["in_use"])

    def test_a_bad_answer_keeps_the_last_good_pack(self):
        self.install({"body": FX["body"], "sig": FX["sig"]})
        self.assertTrue(tuning.status(self.cfg)["in_use"])
        self.install({"body": FX["body"], "sig": "00" * 64})
        self.assertTrue(tuning.status(self.cfg)["in_use"])
        self.assertEqual(tuning.status(self.cfg)["date"], "2026-12-01")

    def test_a_pack_expires_after_14_days(self):
        self.install({"body": FX["body"], "sig": FX["sig"]})
        p = Path(self.data) / ".metrics" / tuning.CACHE
        d = json.loads(p.read_text(encoding="utf-8"))
        d["fetched"] = time.time() - 13 * tuning.DAY
        p.write_text(json.dumps(d), encoding="utf-8")
        tuning._memo.clear()
        self.assertTrue(tuning.status(self.cfg)["in_use"], "13 days old: still used")
        d["fetched"] = time.time() - 15 * tuning.DAY
        p.write_text(json.dumps(d), encoding="utf-8")
        tuning._memo.clear()
        self.assertIsNone(tuning.pack(self.cfg), "15 days old: the built-in defaults again")
        # a failed daily fetch does not make an old pack young again
        tuning.refresh(self.cfg, force=True, fetch=lambda url, cfg=None: None)
        self.assertIsNone(tuning.pack(self.cfg))
        self.assertLess(json.loads(p.read_text(encoding="utf-8"))["fetched"], time.time() - 14 * tuning.DAY)

    def test_a_tampered_cache_is_not_used(self):
        self.install({"body": FX["body"], "sig": FX["sig"]})
        p = Path(self.data) / ".metrics" / tuning.CACHE
        d = json.loads(p.read_text(encoding="utf-8"))
        d["envelope"]["body"] = d["envelope"]["body"].replace("0.62", "0.99")
        p.write_text(json.dumps(d), encoding="utf-8")
        self.assertIsNone(tuning.pack(self.cfg))
        self.assertIsNone(tuning.deadline_ms(self.cfg, "faces", "100-999", local=[]))

    def test_offline_and_off(self):
        def offline(url, cfg=None):
            raise OSError("offline")
        tuning.refresh(self.cfg, force=True, fetch=offline)
        self.assertIsNone(tuning.pack(self.cfg))
        self.install({"body": FX["body"], "sig": FX["sig"]})
        with mock.patch.dict(os.environ, {"FORM_NO_TUNING": "1"}):
            self.assertIsNone(tuning.pack(self.cfg))
            self.assertIsNone(tuning.deadline_ms(self.cfg, "faces", "100-999", local=[]))
        self.cfg["stats"]["tuning"] = False
        self.assertFalse(tuning.status(self.cfg)["in_use"])

    def test_fetching_sends_nothing_about_this_computer(self):
        seen = []
        tuning.refresh(self.cfg, force=True, fetch=lambda url, cfg=None: seen.append(url) or None)
        self.assertEqual(seen, ["https://form-telemetry.test.workers.dev/v1/tuning"])
        self.assertNotIn(telemetry.install_id(self.cfg), seen[0])

    def test_fetched_without_consent(self):
        self.assertFalse(telemetry.sharing(self.cfg))
        self.install({"body": FX["body"], "sig": FX["sig"]})
        self.assertTrue(tuning.status(self.cfg)["in_use"])


class LocalWins(Base):
    def setUp(self):
        super().setUp()
        self.install({"body": FX["body"], "sig": FX["sig"]})

    def test_deadline_from_the_pack_until_there_are_enough_local_samples(self):
        self.assertEqual(tuning.deadline_ms(self.cfg, "faces", "100-999", local=[100] * 5), 9000)
        self.assertEqual(tuning.deadline_ms(self.cfg, "faces", "100-999", local=[100] * tuning.LOCAL_MIN), 100)

    def test_deadline_reads_the_local_log(self):
        for i in range(tuning.LOCAL_MIN):
            usage_log.record("build", "body", ms=200 + i, faces=400, data_dir=self.data, t=time.time() - 3600)
        self.assertEqual(tuning.deadline_ms(self.cfg, "faces", "100-999"), 218)
        self.assertEqual(tuning.deadline_ms(self.cfg, "faces", "1k-9k"), None)

    def test_route(self):
        self.assertEqual(tuning.route_for(self.cfg, "prismatic", {"procedural": {"n": 3, "ok": 3}}), "kernel")
        local = {"procedural": {"n": 15, "ok": 15}, "kernel": {"n": 10, "ok": 2}}
        self.assertEqual(tuning.route_for(self.cfg, "prismatic", local), "procedural")

    def test_refine_rule(self):
        self.assertTrue(tuning.refine_off(self.cfg, "parting_line", local_tries=3))
        self.assertFalse(tuning.refine_off(self.cfg, "parting_line", local_tries=tuning.LOCAL_MIN))
        self.assertFalse(tuning.refine_off(self.cfg, "fillet_tiers"))
        self.assertEqual(tuning.hints(self.cfg), ["KernelTimeout"])

    def test_refinement_engine_follows_the_pack_only_with_a_real_ledger(self):
        from form.refine import engine
        from form.refine.ledger import Ledger
        engine._CFG[:] = [-1e9, None]
        self.assertFalse(engine._community_off("parting_line", Ledger.memory(), None, None))
        led = Ledger(Path(self.data) / "refine_ledger.json", {})
        self.assertTrue(engine._community_off("parting_line", led, None, None))
        for _ in range(tuning.LOCAL_MIN):
            led.record(None, None, "parting_line", accepted=True, gain=0.1)
        self.assertFalse(engine._community_off("parting_line", led, None, None))


class NothingIdentifying(Base):
    def test_parse_keeps_only_known_keys_identifiers_and_numbers(self):
        pack = json.loads(FX["body"])
        pack["install_id"] = "0123456789abcdef0123456789abcdef"
        pack["installs"] = [{"id": "fedcba9876543210fedcba9876543210", "day": "2026-11-30"}]
        pack["routes"]["make me a hook"] = {"route": "kernel", "rate": 1, "n": 999}
        pack["routes"]["revolve"] = {"route": "/Users/alice", "rate": 1, "n": 999}
        pack["refine_off"]["alice@example.com"] = {"undo_rate": 1, "n": 999}
        pack["hints"]["No such file: secret.step"] = {"n": 999}
        pack["hints"]["Rare"] = {"n": 3}                          # below min_samples
        pack["deadlines"]["faces"]["../../etc"] = {"p90": 1, "n": 999}
        pack["deadlines"]["faces"]["0-99"] = {"p90": 5, "n": 10, "who": "alice"}
        got = tuning.verify(envelope(pack))
        text = json.dumps(got)
        for s in ("0123456789abcdef", "fedcba98", "2026-11-30", "make me a hook", "/Users", "alice", "secret.step",
                  "Rare", "etc"):
            self.assertNotIn(s, text, s)
        self.assertEqual(set(got), {"schema", "generated", "min_samples", "deadlines", "routes", "refine_off", "hints",
                                    "topic_order", "feature_hints", "part_routes", "model_hint", "perf"})
        self.assertEqual(got["deadlines"], {"faces": {"100-999": {"p90": 9000, "n": 240, "coef": 1.0}}})


if __name__ == "__main__":
    unittest.main()
