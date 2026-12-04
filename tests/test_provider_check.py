"""The connection check of a provider added by URL (form/agents/custom.py), against stand-ins for each kind of local
or self-hosted server (tests/fixtures/fake_provider.py): llama.cpp's server, LM Studio, vLLM and Ollama.

Reported on GitHub (#21): the check sent an empty body to /chat/completions; llama.cpp and LM Studio refuse that with
"'messages' is required", so the check proved nothing and tool support stayed "not listed". The check now sends one
real, minimal message and a ping-tool request, keeps the server's own words when it refuses, and every outcome ends
within its time limit."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import fsutil  # noqa: E402
from form.agents import custom  # noqa: E402
from form.agents import providers as prov  # noqa: E402
from tests.fixtures.fake_provider import FakeProvider  # noqa: E402
from tests.test_api_agents import KEYS  # noqa: E402


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        env = {k: v for k, v in os.environ.items() if k not in KEYS}
        env.update({"FORM_SECRETS": str(root / "secrets.json"), "FORM_DATA": str(root / "data"),
                    "FORM_PROVIDERS_OFFLINE": "1"})
        self.env = mock.patch.dict(os.environ, env, clear=True)
        self.env.start()
        prov.forget()
        custom._DETECTED.clear()
        self.servers = []

    def tearDown(self):
        for s in self.servers:
            s.close()
        self.env.stop()
        prov.forget()
        fsutil.rmtree(self.tmp.name)
        self.tmp.cleanup()

    def serve(self, **kw) -> FakeProvider:
        s = FakeProvider(**kw)
        self.servers.append(s)
        return s

    def no_empty_bodies(self, srv):
        for c in srv.checks:
            self.assertTrue(c.get("messages") and c["messages"][0]["content"], c)
            self.assertIsInstance(c.get("max_tokens"), int)


class Flavours(Env):
    def test_llama_cpp_with_and_without_v1_and_its_tool_call(self):
        # llama.cpp's server answers /models and /v1/models, and refuses an empty body with "'messages' is required"
        for typed in ("", "/v1"):
            srv = self.serve(prefix="/v1", models=[{"id": "Qwen3.6-35B-A3B", "calls_tools": True}])
            got = custom.detect(srv.root + typed)
            self.assertTrue(got["ok"], got)
            self.assertEqual(got["warnings"], [], got)
            self.assertEqual(got["tools"], "yes", "the ping tool was called")
            self.assertIn("replied and called a tool", got["message"])
            self.assertEqual(got["probed"], {"Qwen3.6-35B-A3B": {"tools": True}})
            self.assertEqual([c["messages"][0]["content"] for c in srv.checks], [custom.CHECK_TEXT, custom.CHECK_PING_TEXT])
            self.assertEqual(srv.checks[1]["tools"][0]["function"]["name"], "ping")
            self.no_empty_bodies(srv)

    def test_lm_studio_only_under_v1(self):
        srv = self.serve(prefix="/v1", strict=True, models=[{"id": "qwen/qwen3-8b"}])
        for typed in (srv.root, srv.root + "/v1", srv.root + "/v1/chat/completions", srv.root.replace("http://", "")):
            got = custom.detect(typed)
            self.assertTrue(got["ok"], (typed, got))
            self.assertEqual(got["base"], srv.root + "/v1")
            self.assertEqual(got["tools"], "unknown", "it answered in text, without the tool: still unknown, said so")
            self.assertIn("without calling the test tool", got["message"])
        self.no_empty_bodies(srv)

    def test_vllm_model_that_refuses_tools_is_marked_so(self):
        srv = self.serve(prefix="/v1", strict=True, models=[{"id": "meta/llama-x", "no_tools": True}])
        got = custom.detect(srv.root + "/v1")
        self.assertTrue(got["ok"], got)
        self.assertEqual(got["tools"], "no")
        self.assertIn("refused tools", got["message"])
        self.assertTrue(any("calling tools" in w for w in got["warnings"]), got["warnings"])

    def test_ollama_capabilities_are_kept_and_one_message_is_sent(self):
        srv = self.serve(ollama=True, models=[{"id": "qwen3:8b", "capabilities": ["completion", "tools"]}])
        got = custom.detect(srv.root)
        self.assertTrue(got["ok"], got)
        self.assertEqual(got["tools"], "yes")
        self.assertEqual([c["messages"][0]["content"] for c in srv.checks], [custom.CHECK_TEXT],
                         "Ollama said which models call tools: no ping")

    def test_a_refused_message_shows_the_servers_own_words(self):
        srv = self.serve(prefix="/v1", models=[{"id": "m"}], check_status=400,
                         check_error="the request exceeds the available context size")
        got = custom.detect(srv.root)
        self.assertTrue(got["ok"], "the models list answered: it can still be saved")
        self.assertEqual(len(got["warnings"]), 1)
        self.assertIn("A test message to m failed (400): the request exceeds the available context size", got["warnings"][0])
        self.assertFalse(got["check"]["ok"])

    def test_a_slow_server_ends_with_a_timeout_that_says_what_to_check(self):
        srv = self.serve(prefix="/v1", models=[{"id": "big"}], check_delay=3)
        t = time.time()
        with mock.patch.object(custom, "CHECK_TIMEOUT_LOCAL", 1.0):
            got = custom.detect(srv.root)
        self.assertLess(time.time() - t, 10)
        self.assertTrue(got["ok"])
        self.assertIn("no reply within 1 seconds", got["warnings"][0])
        self.assertIn("loading the model", got["warnings"][0])

    def test_saving_keeps_the_tool_answer_and_reuses_the_check(self):
        srv = self.serve(prefix="/v1", models=[{"id": "Qwen3.6-35B-A3B", "calls_tools": True}])
        got = custom.detect(srv.root)
        n = len(srv.checks)
        done = custom.save("llama", srv.root)
        self.assertEqual(len(srv.checks), n, "save right after the check does not send the messages again")
        self.assertEqual(done["provider"]["probed"], {"Qwen3.6-35B-A3B": {"tools": True}})
        self.assertEqual(done["provider"]["tools"], got["tools"])


if __name__ == "__main__":
    unittest.main()
