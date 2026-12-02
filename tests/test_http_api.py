"""The local HTTP API (form/http_api.py): the spec covers every MCP tool, auth is required, loopback only by default,
errors map to HTTP statuses, approval is refused, and a real flow create_design -> render -> export download."""
import base64
import http.client
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_D = tempfile.TemporaryDirectory()
os.environ["FORM_DATA"] = _D.name

from form import http_api, mcp_server  # noqa: E402

API = TOOLS = None

BLOCK = '''"""A plate with a hole."""
from build123d import Align, Box, Cylinder

from form.recipes.base import Feature, Param, Recipe, Stage

A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(Recipe):
    title = "Plate"
    params = [Param("w", "Width", 40.0, 20, 80, 1, "mm", "form", "plate"),
              Param("hole_d", "Hole", 6.0, 2, 10, 0.5, "mm", "interface", "hole")]
    features = [Feature("plate", "Plate", "structure"), Feature("hole", "Hole", "interface")]

    def build(self, v):
        plate = Box(v["w"], 30, 5, align=A)
        hole = Cylinder(v["hole_d"] / 2, 20)
        return [Stage("plate", plate), Stage("hole", plate - hole)]
'''


def setUpModule():
    global API, TOOLS
    TOOLS = http_api.Tools()
    tok = http_api.load_or_create_token(Path(_D.name))
    API = http_api.Api(TOOLS, tok, port=0, studio=mcp_server.studio()).serve(block=False)


def tearDownModule():
    API.shutdown()
    try:
        mcp_server.studio().kernel.shutdown()
    except Exception:
        pass
    TOOLS.close()
    _D.cleanup()


def req(method, path, body=None, token=True, headers=None, raw=None):
    c = http.client.HTTPConnection("127.0.0.1", API.port, timeout=600)
    h = {"Host": f"127.0.0.1:{API.port}"} | ({"Authorization": f"Bearer {API.token}"} if token else {}) | (headers or {})
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    if data is not None:
        h["Content-Type"] = "application/json"
    c.request(method, path, body=data, headers=h)
    r = c.getresponse()
    out = r.read()
    c.close()
    ctype = r.getheader("Content-Type", "")
    return r.status, (json.loads(out) if ctype.startswith("application/json") else out), r


class Spec(unittest.TestCase):
    def test_every_tool_is_an_operation(self):
        s, spec, _ = req("GET", "/openapi.json", token=False)
        self.assertEqual(s, 200)
        self.assertEqual(spec["openapi"], "3.1.0")
        names = set(TOOLS.tools)
        self.assertGreater(len(names), 100)
        self.assertEqual(spec["x-tool-count"], len(names))
        for n in names:
            op = spec["paths"][f"/v1/tools/{n}"]["post"]
            self.assertEqual(op["operationId"], n)
            self.assertEqual(op["requestBody"]["content"]["application/json"]["schema"], TOOLS.tools[n].input_schema)
        for _m, _p, tool, _f, _s in http_api.ALIASES:       # every alias names a real tool
            self.assertIn(tool, names)
        ids = [op["operationId"] for ops in spec["paths"].values() for op in ops.values()]
        self.assertEqual(len(ids), len(set(ids)))

    def test_docs_are_local(self):
        s, html, r = req("GET", "/docs", token=False)
        self.assertEqual(s, 200)
        self.assertIn(b"/openapi.json", html)
        self.assertNotIn(b"https://", html)                  # no CDN


class Security(unittest.TestCase):
    def test_auth_is_required(self):
        s, b, r = req("GET", "/v1/tools", token=False)
        self.assertEqual(s, 401)
        self.assertEqual(b["error"]["code"], "unauthorized")
        self.assertIn("Bearer", r.getheader("WWW-Authenticate"))
        s, _, _ = req("GET", "/v1/tools", token=False, headers={"Authorization": "Bearer " + "x" * 43})
        self.assertEqual(s, 401)
        s, b, _ = req("POST", "/v1/tools/form_overview", {}, token=False)
        self.assertEqual(s, 401)
        s, b, _ = req("GET", "/v1/tools")
        self.assertEqual((s, b["count"]), (200, len(TOOLS.tools)))

    @unittest.skipIf(os.name == "nt", "Windows files carry no POSIX mode bits (os.chmod sets only the read-only flag); "
                     "the token's privacy there is the ACL of the user's own data folder")
    def test_token_file_is_private(self):
        p = http_api.token_path(Path(_D.name))
        self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o600)
        os.chmod(p, 0o644)
        self.assertEqual(http_api.load_or_create_token(Path(_D.name)), API.token)   # same token, tightened again
        self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o600)

    def test_loopback_bind_only(self):
        self.assertEqual(API.httpd.server_address[0], "127.0.0.1")
        with self.assertRaises(http_api.ApiError):
            http_api.Api(TOOLS, API.token, host="0.0.0.0", port=0)
        self.assertEqual(http_api.main(["--host", "0.0.0.0", "--port", "0"]), 2)
        ok = http_api.Api(TOOLS, API.token, host="0.0.0.0", port=0, allow_remote=True)   # explicit, token still checked
        self.assertTrue(ok.allow_remote)
        with self.assertRaises(http_api.ApiError):
            http_api.Api(TOOLS, "short", port=0)

    def test_host_header_and_cors(self):
        s, b, _ = req("GET", "/v1/tools", headers={"Host": "evil.example:80"})
        self.assertEqual((s, b["error"]["code"]), (421, "bad_host"))
        s, _, r = req("GET", "/v1/tools", headers={"Origin": "http://evil.example"})
        self.assertIsNone(r.getheader("Access-Control-Allow-Origin"))
        s, _, _ = req("OPTIONS", "/v1/tools", headers={"Origin": "http://evil.example"})
        self.assertEqual(s, 405)

    def test_body_limit(self):
        old = API.max_body
        API.max_body = 1000
        try:
            s, b, _ = req("POST", "/v1/tools/form_overview", raw=b"{" + b" " * 2000 + b"}")
            self.assertEqual((s, b["error"]["code"]), (413, "too_large"))
        finally:
            API.max_body = old

    def test_approval_is_refused(self):
        for path in ("/v1/tools/approve_release", "/v1/projects/p1/approve", "/v1/tools/approve"):
            s, b, _ = req("POST", path, {"project": "p1"})
            self.assertEqual((s, b["error"]["code"]), (403, "forbidden"), path)
        with self.assertRaises(http_api.ApiError):
            TOOLS.call("approve_release", {"project": "p1"})
        self.assertFalse([n for n in TOOLS.tools if "approve" in n])


class Errors(unittest.TestCase):
    def test_mapping(self):
        s, b, _ = req("POST", "/v1/tools/no_such_tool", {})
        self.assertEqual((s, b["error"]["code"]), (404, "unknown_tool"))
        s, b, _ = req("POST", "/v1/tools/render", {})
        self.assertEqual((s, b["error"]["code"]), (422, "invalid_arguments"))
        self.assertEqual(b["error"]["details"][0]["field"], "project")
        s, b, _ = req("GET", "/v1/projects/nope-nope")
        self.assertEqual((s, b["error"]["code"]), (404, "not_found"))
        s, b, _ = req("POST", "/v1/tools/form_overview", raw=b"{not json")
        self.assertEqual((s, b["error"]["code"]), (400, "invalid_json"))
        s, b, _ = req("POST", "/v1/tools/form_overview", raw=b"[1]")
        self.assertEqual(s, 422)
        s, b, _ = req("GET", "/v1/nowhere")
        self.assertEqual(s, 404)
        s, b, _ = req("GET", "/v1/jobs/000000000000")
        self.assertEqual(s, 404)


class CoreFlow(unittest.TestCase):
    """create_design -> render (JSON and PNG) -> export -> list -> download, with the real kernel."""

    def test_flow(self):
        src = BLOCK
        s, b, _ = req("POST", "/v1/projects", {"name": "API block", "source": src, "purpose": "model", "run": False,
                                               "refine": "off"})
        self.assertEqual(s, 200, b)
        pid = b["result"]["project"]
        self.assertTrue(b.get("images"))
        s, b, _ = req("GET", f"/v1/projects/{pid}")
        self.assertEqual(s, 200)
        s, b, _ = req("GET", f"/v1/projects/{pid}/render?view=iso")
        self.assertEqual(s, 200)
        self.assertTrue(base64.b64decode(b["images"][0]["data"]).startswith(b"\x89PNG"))
        s, png, r = req("GET", f"/v1/projects/{pid}/render?view=top", headers={"Accept": "image/png"})
        self.assertEqual((s, r.getheader("Content-Type")), (200, "image/png"))
        self.assertTrue(png.startswith(b"\x89PNG"))
        s, job, _ = req("POST", f"/v1/projects/{pid}/export?async=true", {"wait_s": 240})
        self.assertEqual(s, 202)
        s, ev, r = req("GET", job["events"])                # SSE until the job ends
        self.assertEqual(r.getheader("Content-Type"), "text/event-stream")
        self.assertIn(b"event: done", ev)
        s, job, _ = req("GET", job["poll"])
        self.assertEqual(job["state"], "done", job)
        s, ex, _ = req("GET", f"/v1/projects/{pid}/exports")
        self.assertEqual(s, 200)
        names = {f["name"]: f for f in ex["files"]}
        step = next(n for n in names if n.lower().endswith((".step", ".stp")))
        s, data, r = req("GET", names[step]["url"])
        self.assertEqual(s, 200)
        self.assertIn(b"ISO-10303-21", data[:200])
        self.assertIn("attachment", r.getheader("Content-Disposition"))
        s, data2, _ = req("GET", f"/v1/projects/{pid}/exports/current/{step}")
        self.assertEqual(data2, data)
        s, b, _ = req("GET", f"/v1/projects/{pid}/exports/current/..%2F..%2Fproject.json")
        self.assertEqual(s, 404)
        s, b, _ = req("POST", f"/v1/projects/{pid}/release-request", {})
        self.assertEqual(s, 200)                            # a link for a person; nothing approved
        self.assertFalse(mcp_server.studio().load(pid).get("approved_rev"))


if __name__ == "__main__":
    unittest.main()
