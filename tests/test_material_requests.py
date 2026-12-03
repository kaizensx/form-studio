"""A material or texture asked for is what the person gets (patch 1.0.1, "faz-me um handle com textura em carbono").

  * a carbon or weave texture looks like carbon by default (form/appearance.py TEXTURE_LOOKS): in the zones photos
    and game assets read, in the viewport's per-feature looks (op_view "looks") and in the exported GLB's materials;
    the design's own appearance() zone for those features wins;
  * every concept of a request that names a look carries it (form/concepts.py _carry_look);
  * a pick on the board runs the proposing conversation once more ("Picked B. Continue with the rest of the
    request"), once per group, never from an agent's own pick_concept, and that run cannot open a second board;
  * a fresh install chats with Claude Code's "opus" alias, not Claude Code's own per-plan default.

Real kernel builds for the design tests; the chat engine is a stand-in that records what it was asked to send."""
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import appearance, chat, concepts, config, start  # noqa: E402
from form import conversations as conv_mod  # noqa: E402
from form.conversations import Conversations  # noqa: E402
from form.craft.meshtex import MeshTexture  # noqa: E402
from form.studio import Studio, StudioError  # noqa: E402

CARBON_GRIP = '''"""A grip with a carbon weave."""
from build123d import Align, Box, Cylinder
from form.craft import MeshTexture
from form.recipes.base import Feature, Param, Recipe, Stage
A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(Recipe):
    title, summary = "Carbon grip", "A bar with a carbon grip."
    params = [Param("size", "Size", 30, 10, 80, 1, "mm", "form", "base")]
    features = [Feature("base", "Base", "structure"), Feature("grip", "Grip", "structure")]

    def build(self, v):
        base = Box(v["size"], 18, 6, align=A)
        return [Stage("base", base), Stage("grip", base + Cylinder(6, 20, align=A).translate((0, 0, 6)))]

    def mesh_texture(self, v):
        return [MeshTexture("carbon", amplitude=0.2, scale=4, features=["grip"])]
'''

TINY = ('"""Block: a tiny concept."""\n'
        "from build123d import Align, Box\n"
        "from form.recipes.base import Feature, Param, Recipe, Stage\n"
        "A = (Align.CENTER, Align.CENTER, Align.MIN)\n\n\n"
        "class Design(Recipe):\n"
        "    title, summary = 'Block', 'A tiny concept.'\n"
        "    params = [Param('size', 'Size', 30, 10, 80, 1, 'mm', 'form', 'body')]\n"
        "    features = [Feature('body', 'Body', 'structure')]\n\n"
        "    def build(self, v):\n"
        "        return [Stage('body', Box(v['size'], 12, 8, align=A))]\n")
TINY_CARBON = TINY + ("\n    def appearance(self, v):\n"
                      "        return [{'features': ['body'], 'finish': 'carbon', 'color': '#1c1d20'}]\n")


class _Recipe:
    """Just what appearance.declared reads: features, appearance(), mesh_texture()."""

    def __init__(self, feats, textures, zones=()):
        self.features = [SimpleNamespace(id=f) for f in feats]
        self._t, self._z = list(textures), list(zones)

    def appearance(self, v):
        return list(self._z)

    def mesh_texture(self, v):
        return list(self._t)


def glb_json(data: bytes) -> dict:
    n = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20:20 + n].decode("utf-8"))


class ImpliedLooks(unittest.TestCase):
    def test_carbon_and_weave_imply_the_carbon_finish_on_their_features(self):
        for kind in ("carbon", "weave"):
            r = _Recipe(["shell", "grip"], [MeshTexture(kind, features=["grip"])])
            z = appearance.declared(r, {})
            self.assertEqual(len(z), 1, kind)
            self.assertEqual((z[0]["features"], z[0]["finish"], z[0]["color"], z[0]["implied"]),
                             (["grip"], "carbon", "#2a2c30", f"{kind} texture"))

    def test_a_texture_on_every_feature_covers_them_all(self):
        z = appearance.declared(_Recipe(["a", "b"], [MeshTexture("carbon")]), {})
        self.assertEqual(z[0]["features"], ["a", "b"])

    def test_the_designs_own_zone_wins(self):
        own = {"features": ["grip"], "finish": "matte", "color": "#c8483c"}
        z = appearance.declared(_Recipe(["shell", "grip"], [MeshTexture("carbon", features=["grip"])], [own]), {})
        self.assertEqual([(x["features"], x["finish"], x.get("implied")) for x in z], [(["grip"], "matte", None)])
        # a zone for one feature leaves the default on the others the texture covers
        z = appearance.declared(_Recipe(["shell", "grip"], [MeshTexture("weave")], [own]), {})
        self.assertEqual([(x["features"], x["finish"]) for x in z], [(["grip"], "matte"), (["shell"], "carbon")])

    def test_wood_is_oak_and_patterns_imply_nothing(self):
        z = appearance.declared(_Recipe(["top"], [MeshTexture("wood", features=["top"])]), {})
        self.assertEqual((z[0]["material"], z[0]["color"]), ("oak", "#b98b5b"))
        for kind in ("leather", "knurl", "cells", "hex", "noise", "grain"):
            self.assertEqual(appearance.declared(_Recipe(["a"], [MeshTexture(kind)]), {}), [], kind)

    def test_a_broken_mesh_texture_implies_nothing(self):
        class Bad(_Recipe):
            def mesh_texture(self, v):
                raise RuntimeError("no")
        self.assertEqual(appearance.declared(Bad(["a"], []), {}), [])

    def test_looks_per_feature(self):
        lk = appearance.looks(appearance.declared(_Recipe(["shell", "grip"], [MeshTexture("carbon", features=["grip"])]), {}))
        self.assertEqual(lk, {"grip": {"color": "#2a2c30", "finish": "carbon", "label": "Carbon fibre",
                                       "implied": "carbon texture"}})

    def test_glb_has_a_carbon_material_and_a_neutral_rest(self):
        import numpy as np
        V = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
        F = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
        zones = appearance.declared(_Recipe(["shell", "grip"], [MeshTexture("carbon", features=["grip"])]), {})
        g = glb_json(appearance.glb_zones(V, F, ["grip", "grip", "shell", "shell"], zones, "part"))
        mats = g["materials"]
        self.assertEqual([m["name"] for m in mats], ["Carbon fibre", "Default"])
        pbr = mats[0]["pbrMetallicRoughness"]
        self.assertLess(max(pbr["baseColorFactor"][:3]), 0.04)          # #2a2c30 in linear light: near black
        self.assertLessEqual(pbr["roughnessFactor"], 0.25)              # clear coat
        self.assertEqual(len(g["nodes"]), 2)

    def test_asked_look_reads_the_request(self):
        for text, kind in [("faz-me um handle com textura em carbono", "carbon"), ("a carbon-fibre lid", "carbon"),
                           ("Griff aus Kohlefaser", "carbon"), ("a wooden box", "wood"), ("caixa de madeira", "wood"),
                           ("a calcium carbonate holder", None), ("a desk hook", None)]:
            got = appearance.asked_look(text)
            self.assertEqual(got[0] if got else None, kind, text)


class Env(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="form-matreq-"))
        cls.data = cls.tmp / "data"
        cls.data.mkdir()
        cls.env = mock.patch.dict(os.environ, {"FORM_DATA": str(cls.data), "FORM_CONFIG": str(cls.tmp / "none.toml")})
        cls.env.start()
        cls.st = Studio(config.load())

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()
        cls.env.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)


class CarbonInTheKernel(Env):
    def test_view_and_glb_show_carbon(self):
        p = self.st.create_design("Carbon grip", CARBON_GRIP, "", None, "python", purpose="model")
        v = self.st.view(p)
        self.assertEqual(v["looks"]["grip"]["finish"], "carbon")
        self.assertEqual(v["looks"]["grip"]["color"], "#2a2c30")
        self.assertNotIn("base", v["looks"])                         # only the textured feature
        self.assertIn("mesh_texture", v)
        j = self.st.run_sync(p["id"], ["geometry", "exports"])
        self.assertEqual(j["state"], "done", j)
        p = self.st.load(p["id"])
        keys = self.st.keys(p)
        meta = self.st.read(p, "exports", keys["exports"])
        glb = self.st.apath(p, "exports", keys["exports"]) / meta["files"]["glb"]["name"]
        g = glb_json(glb.read_bytes())
        self.assertIn("Carbon fibre", [m["name"] for m in g["materials"]])
        self.assertIn("Default", [m["name"] for m in g["materials"]])   # the untextured base stays neutral

    def test_untextured_design_with_zones_gets_a_glb_with_its_looks(self):
        p = self.st.create_design("Carbon block", TINY_CARBON, "", None, "python", purpose="model")
        self.assertEqual(self.st.view(p)["looks"]["body"]["color"], "#1c1d20")
        j = self.st.run_sync(p["id"], ["geometry", "exports"])
        self.assertEqual(j["state"], "done", j)
        p = self.st.load(p["id"])
        keys = self.st.keys(p)
        meta = self.st.read(p, "exports", keys["exports"])
        g = glb_json((self.st.apath(p, "exports", keys["exports"]) / meta["files"]["glb"]["name"]).read_bytes())
        self.assertEqual([m["name"] for m in g["materials"]], ["carbon"])
        # laid as the STL is: standing on z = 0 (glTF: y up), centred in plan
        acc = g["accessors"][0]
        self.assertAlmostEqual(acc["min"][1], 0.0, places=4)
        self.assertAlmostEqual(acc["min"][0] + acc["max"][0], 0.0, places=4)

    def test_a_plain_design_has_no_looks(self):
        p = self.st.create_design("Plain block", TINY, "", None, "python", purpose="model")
        self.assertNotIn("looks", self.st.view(p))


class FakeChat:
    """The chat engine as continue_after_pick uses it: running(cid) and send(message, conversation, project)."""

    def __init__(self, store, busy=False):
        self.store, self.busy, self.sent = store, busy, []

    def running(self, cid=None):
        return self.busy

    def send(self, message, conversation=None, project=None, **kw):
        self.sent.append((message, conversation, project))
        ev = self.store.append(conversation, {"t": "user", "text": message})
        return SimpleNamespace(id="job1", events=[ev])


class ConceptsKeepTheLook(Env):
    def _conversation(self, text):
        store = Conversations(self.data)
        cid = store.create(agent="fake")["id"]
        store.append(cid, {"t": "user", "text": text})
        return store, cid

    def _propose(self, store, cid, items, name="Handle"):
        b = concepts.create(self.st, name, items, "", purpose="model", conversation=cid)
        conv_mod.made(self.data, None, "concept", "propose_concepts", conversation=cid, group=b["id"])
        for m in b["members"]:
            conv_mod.made(self.data, m["project"], "concept", "propose_concepts", conversation=cid, group=b["id"])
        return b

    def test_every_concept_shows_the_asked_look(self):
        store, cid = self._conversation("faz-me um handle com textura em carbono")
        b = self._propose(store, cid, [{"title": "Plain", "source": TINY}, {"title": "Own look", "source": TINY_CARBON}])
        self.assertEqual(b["look"]["asked"], "carbon")
        self.assertEqual(b["look"]["given_by_the_board"], ["A"])
        a, own = (self.st.load(m["project"]) for m in b["members"])
        self.assertEqual(a.get("color"), "#2a2c30")                  # no look of its own: the asked look's colour
        self.assertIsNone(own.get("color"))                          # its appearance() already is carbon

    def test_no_look_asked_changes_nothing(self):
        store, cid = self._conversation("a desk hook")
        b = self._propose(store, cid, [{"title": "A", "source": TINY}, {"title": "B", "source": TINY}], name="Desk hook")
        self.assertNotIn("look", b)
        self.assertTrue(all(self.st.load(m["project"]).get("color") is None for m in b["members"]))


class PickContinues(Env):
    def setUp(self):
        self.store = Conversations(self.data)
        self.cid = self.store.create(agent="fake")["id"]
        self.store.append(self.cid, {"t": "user", "text": "faz-me um handle com textura em carbono"})
        b = concepts.create(self.st, "Handle", [{"title": "Bar", "source": TINY}, {"title": "Loop", "source": TINY}],
                            "", purpose="model", conversation=self.cid)
        conv_mod.made(self.data, None, "concept", "propose_concepts", conversation=self.cid, group=b["id"])
        for m in b["members"]:
            conv_mod.made(self.data, m["project"], "concept", "propose_concepts", conversation=self.cid, group=b["id"])
        self.b = b
        self.chat = FakeChat(self.store)
        self.st.chat = self.chat
        self.addCleanup(lambda: setattr(self.st, "chat", None))

    def test_a_pick_on_the_board_continues_the_request_once(self):
        pid = self.b["members"][1]["project"]
        r = start.route_post(self.st, f"/api/concepts/{self.b['id']}/pick", {"project": pid})
        self.assertTrue(r["continued"]["sent"], r["continued"])
        self.assertEqual(len(self.chat.sent), 1)
        msg, cid, proj = self.chat.sent[0]
        self.assertEqual((cid, proj), (self.cid, pid))
        self.assertTrue(msg.startswith("Picked B (Loop). Continue with the rest of the request"), msg)
        self.assertIn("textura em carbono", msg)
        # the same pick again (a double click): answered, nothing sent twice
        again = start.route_post(self.st, f"/api/concepts/{self.b['id']}/pick", {"project": pid})
        self.assertTrue(again["already"])
        self.assertEqual(len(self.chat.sent), 1)
        self.assertEqual(concepts.continue_after_pick(self.st, self.b["id"], pid)["why"], "already continued")
        self.assertEqual(len(self.chat.sent), 1)
        # the run it started cannot open a second board: no loop
        with self.assertRaises(StudioError) as e:
            concepts.create(self.st, "Handle", [{"title": "X", "source": TINY}, {"title": "Y", "source": TINY}],
                            conversation=self.cid)
        self.assertEqual(e.exception.status, 409)
        self.assertIn("already picked", str(e.exception))
        # a later request of the same conversation may propose concepts again
        self.store.append(self.cid, {"t": "user", "text": "now show me some stands for it"})
        self.assertIsNone(concepts.picked_in_this_request(self.st, self.cid))

    def test_the_agents_own_pick_starts_no_second_run(self):
        pid = self.b["members"][0]["project"]
        concepts.pick(self.st, self.b["id"], pid, by="agent")      # what pick_concept does
        self.assertEqual(self.chat.sent, [])
        # and a click on the board afterwards is the same pick: nothing sent
        r = start.route_post(self.st, f"/api/concepts/{self.b['id']}/pick", {"project": pid})
        self.assertTrue(r["already"])
        self.assertNotIn("continued", r)
        self.assertEqual(self.chat.sent, [])

    def test_while_the_agent_is_still_answering_the_message_goes_to_the_box(self):
        self.chat.busy = True
        pid = self.b["members"][0]["project"]
        r = start.route_post(self.st, f"/api/concepts/{self.b['id']}/pick", {"project": pid})
        self.assertEqual((r["continued"]["sent"], r["continued"]["why"]), (False, "running"))
        self.assertTrue(r["continued"]["message"].startswith("Picked A (Bar)."))
        self.assertEqual(self.chat.sent, [])


class DefaultModel(unittest.TestCase):
    def _status(self, ids):
        return [{"id": i, "available": True} for i in ids]

    def test_fresh_install_asks_claude_code_for_opus(self):
        from form import agents
        self.assertEqual(config.DEFAULTS["chat"]["model"], "")
        cfg = {"chat": dict(config.DEFAULTS["chat"]), "_adapters": agents.ADAPTERS}
        d = chat.defaults(cfg, self._status(["claude"]))
        self.assertEqual((d["agent"], d["model"]), ("claude", "opus"))

    def test_a_chosen_model_is_kept(self):
        from form import agents
        for chosen in ("default", "sonnet", "claude-opus-5-5"):
            cfg = {"chat": {"model": chosen}, "_adapters": agents.ADAPTERS}
            self.assertEqual(chat.defaults(cfg, self._status(["claude"]))["model"], chosen)

    def test_other_agents_keep_their_own_default(self):
        from form import agents
        if "codex" not in agents.ADAPTERS:
            self.skipTest("no codex adapter")
        cfg = {"chat": {"model": ""}, "_adapters": agents.ADAPTERS}
        self.assertEqual(chat.defaults(cfg, self._status(["codex"]))["model"], "default")


if __name__ == "__main__":
    unittest.main()
