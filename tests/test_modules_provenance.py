"""Where everything Form Studio installs comes from: the shipped lock, the mirror's recipe (scripts/modules/tools.json),
the Python modules' pins and Form Studio's own dependencies. Nothing may come from the text-to-cad / "Studio" project
or the people and companies behind it (its repositories, its PyPI package, its "kicode" KiCad nightly build): boards
are checked with the official KiCad releases kicad.org links to, nothing else. No network."""
import json
import re
import sys
import tomllib
import unittest
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import engines  # noqa: E402
from form.modules import lock  # noqa: E402

# the project, its hosts and owners, its KiCad build, and its PyPI package (`cad`)
FORBIDDEN = re.compile(r"amywork777|earthtojake|thompson[-_ ]?labs|t3[-_ ]?tools|t3[-_ ]?code|text[-_]?to[-_]?cad|"
                       r"texttocad|kicode", re.I)
FORBIDDEN_PACKAGES = {"cad", "text-to-cad", "texttocad", "kicode", "t3code"}
KICAD_HOSTS = ("github.com/KiCad/", "kicad.org", "downloads.kicad.org")


def _strings(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)
    elif isinstance(x, str):
        yield x


def _norm(name: str) -> str:
    return re.split(r"[<>=!~;\[ ]", name.strip(), maxsplit=1)[0].lower().replace("_", "-")


class NothingFromTextToCad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lk = json.loads(lock.LOCK_FILE.read_text(encoding="utf-8"))
        cls.tools = json.loads((ROOT / "scripts" / "modules" / "tools.json").read_text(encoding="utf-8"))

    def test_no_lock_url_or_upstream_points_at_it(self):
        bad = [s for s in _strings(self.lk) if FORBIDDEN.search(s)]
        self.assertEqual(bad, [])
        for f in self.lk["files"]:
            for k in ("url", "upstream"):
                if f.get(k):
                    self.assertNotRegex(f[k], FORBIDDEN, f["name"])

    def test_the_mirror_recipe_takes_nothing_from_it(self):
        self.assertEqual([s for s in _strings(self.tools) if FORBIDDEN.search(s)], [])

    def test_no_dependency_is_it(self):
        pkgs = {_norm(f["package"]) for f in self.lk["files"] if f["kind"] == "wheel"}
        pins = {_norm(p) for spec in engines.SPECS.values() for p in spec["pins"]}
        py = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        deps = {_norm(d) for d in py.get("dependencies", [])}
        deps |= {_norm(d) for ds in (py.get("optional-dependencies") or {}).values() for d in ds}
        for group, names in (("lock wheels", pkgs), ("module pins", pins), ("pyproject", deps)):
            self.assertEqual(names & FORBIDDEN_PACKAGES, set(), group)
            self.assertEqual([n for n in names if FORBIDDEN.search(n)], [], group)

    def test_kicad_is_only_the_official_release(self):
        k = next(p for p in self.tools["programs"] if p["id"] == "kicad")
        urls = [pe["url"] for pe in k["platforms"].values() if "url" in pe] + [s["url"] for s in k["sources"]]
        self.assertTrue(urls)
        for u in urls:
            self.assertTrue(any(h in u for h in KICAD_HOSTS), u)
            self.assertNotIn("nightl", u.lower())
        for f in self.lk["files"]:
            if f.get("package") == "kicad" and f.get("upstream"):
                self.assertTrue(any(h in f["upstream"] for h in KICAD_HOSTS), f["upstream"])

    def test_every_program_comes_from_its_own_project(self):
        """Each program's files come from the host its own project publishes on, never from a repackager."""
        hosts = {"slicer.bambu": "github.com/bambulab/", "slicer.orca": "github.com/OrcaSlicer/",
                 "slicer.prusa": "github.com/prusa3d/", "slicer.superslicer": "github.com/supermerill/",
                 "slicer.qidi": "github.com/QIDITECH/", "slicer.elegoo": "github.com/elegooofficial/",
                 "slicer.snapmaker": "github.com/Snapmaker/", "openscad": ("files.openscad.org", "github.com/openscad/"),
                 "blender": "download.blender.org", "freecad": "github.com/FreeCAD/", "kicad": KICAD_HOSTS,
                 "freerouting": "github.com/freerouting/", "runtime.java": "github.com/adoptium/",
                 "helper.7zip": "github.com/ip7z/"}
        for p in self.tools["programs"]:
            want = hosts[p["id"]]
            want = want if isinstance(want, tuple) else (want,)
            urls = [pe["url"] for pe in p["platforms"].values() if "url" in pe]
            urls += [w["url"] for pe in p["platforms"].values() for w in pe.get("with", [])]
            urls += [s["url"] for s in p.get("sources", [])]
            for u in urls:
                self.assertEqual(urllib.parse.urlsplit(u).scheme, "https", u)
                self.assertTrue(any(h in u for h in want), (p["id"], u))


if __name__ == "__main__":
    unittest.main()
