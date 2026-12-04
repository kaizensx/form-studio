"""A long MCP tool call is never silent: form/mcp_heartbeat.py sends a progress notification whenever a call has
said nothing for a while (t11g: texture sent nothing for 1800 s and the client aborted it)."""
import asyncio
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("FORM_DATA", tempfile.mkdtemp(prefix="form-heartbeat-"))

from form import mcp_heartbeat  # noqa: E402


class Heartbeat(unittest.TestCase):
    def _server(self):
        from mcp.server.mcpserver import Context, MCPServer
        mcp = MCPServer("hb")

        @mcp.tool()
        @mcp_heartbeat.heartbeat
        async def slow(seconds: float = 1.0) -> dict:
            """A quiet tool."""
            await asyncio.to_thread(time.sleep, seconds)
            return {"slept": seconds}

        @mcp.tool()
        @mcp_heartbeat.heartbeat
        async def chatty(seconds: float = 1.0, ctx: Context = None) -> dict:
            """A tool that reports its own progress once, then goes quiet."""
            await ctx.report_progress(0.5, 1.0, "half way")
            await asyncio.to_thread(time.sleep, seconds)
            return {"ok": True}

        @mcp.tool()
        @mcp_heartbeat.heartbeat
        async def fails() -> dict:
            """A tool that refuses."""
            raise ValueError("no")
        return mcp

    def test_quiet_call_sends_progress_and_returns_its_result(self):
        from mcp import Client
        old = mcp_heartbeat.HEARTBEAT_S
        mcp_heartbeat.HEARTBEAT_S = 0.3
        try:
            seen = []

            async def go():
                async with Client(self._server()) as c:
                    tools = {t.name: t for t in (await c.list_tools()).tools}
                    props = tools["slow"].model_dump().get("input_schema") or tools["slow"].model_dump()["inputSchema"]
                    self.assertEqual(sorted(props["properties"]), ["seconds"], "the hidden context is not an input")

                    async def cb(p, total, msg):
                        seen.append((p, total, msg))
                    r = await c.call_tool("slow", {"seconds": 1.6}, progress_callback=cb)
                    self.assertEqual(json.loads(r.content[0].text)["slept"], 1.6)
                    n = len(seen)
                    self.assertGreaterEqual(n, 2, seen)
                    self.assertTrue(all("Still working" in m for _p, _t, m in seen))
                    self.assertEqual([p for p, _t, _m in seen], sorted(p for p, _t, _m in seen), "progress only rises")
                    seen.clear()
                    await c.call_tool("chatty", {"seconds": 1.2}, progress_callback=cb)
                    self.assertEqual(seen[0][2], "half way")
                    self.assertTrue(len(seen) >= 2 and all(p > 0.5 and p < 1.0 for p, _t, _m in seen[1:]), seen)
                    bad = await c.call_tool("fails", {})
                    self.assertTrue(bad.is_error)
            asyncio.run(go())
        finally:
            mcp_heartbeat.HEARTBEAT_S = old

    def test_every_form_tool_is_wrapped(self):
        from form import mcp_server
        mcp = mcp_server.build()
        tools = asyncio.run(mcp.list_tools())
        self.assertGreater(len(tools), 50)
        for t in tools:
            d = t.model_dump()
            props = (d.get("input_schema") or d.get("inputSchema") or {}).get("properties") or {}
            self.assertNotIn(mcp_heartbeat.HIDDEN, props, t.name)
            self.assertNotIn("ctx", props, t.name)


if __name__ == "__main__":
    unittest.main()
