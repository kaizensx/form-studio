"""The app, the README, the docs and the site name modules, not the projects they are built on. The projects are
named in THIRD_PARTY_NOTICES.md and Settings › About › Licences (which reads that file), and a slicer is picked by
the printers it is for. Code a developer types (code spans and blocks, config keys, CLI flags) may keep its names;
comments in code are not text a person reads in the app."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = re.compile(r"CADFit|CAD-Recode|CoACD|MuJoCo|Netgen|scikit-fem|CalculiX|OrcaSlicer|PrusaSlicer|Bambu Studio|"
                   r"SuperSlicer|QIDISlicer|ElegooSlicer|Snapmaker Orca|KiCad|kicad-cli|Freerouting|build123d|OCCT|"
                   r"OpenCascade|Open CASCADE|manifold3d|trimesh|PyTorch|SciPy|PyAMG|yourdfpy|bd_warehouse|"
                   r"py_gearworks|CADEvolve|\buv (pip|venv)\b|astral-sh")
# developer records, generated agent references and the notices themselves
DOCS_SKIP = {"ARCHITECTURE.md", "MCP.md", "HISTORY.md", "ACCEPTANCE_RUN.md", "NORTH_STAR.md"}
DOCS_SKIP_DIRS = ("research", "plans", "design", "benchmarks", "screenshots", "images")


def _md_text(s: str) -> str:
    s = re.sub(r"```.*?```", "", s, flags=re.S)
    s = re.sub(r"`[^`\n]*`", "", s)
    return re.sub(r"\]\([^)]*\)", "]", s)                     # link targets (paths, URLs)


def _code_text(s: str) -> str:
    """QML and JS: drop comments (whole-line // and trailing ' // …'), keep the strings."""
    out = []
    for line in s.splitlines():
        if line.lstrip().startswith("//"):
            continue
        out.append(re.sub(r"\s//\s.*$", "", line))
    return re.sub(r"/\*.*?\*/", "", "\n".join(out), flags=re.S)


def _html_text(s: str) -> str:
    s = re.sub(r"<(script|style)\b.*?</\1>", "", s, flags=re.S)
    s = re.sub(r"<(code|pre)\b.*?</\1>", "", s, flags=re.S)
    s = re.sub(r'\b(href|src)="[^"]*"', "", s)
    return s


def hits(paths, clean) -> list[str]:
    out = []
    for p in paths:
        text = clean(p.read_text(encoding="utf-8", errors="replace"))
        for i, line in enumerate(text.splitlines(), 1):
            m = NAMES.search(line)
            if m:
                out.append(f"{p.relative_to(ROOT)}: {m.group(0)}: {line.strip()[:120]}")
    return out


class NeutralNames(unittest.TestCase):
    def test_the_apps_interface(self):
        qml = ROOT / "form" / "app" / "qml"
        files = [p for p in qml.rglob("*") if p.suffix in (".qml", ".js") and "shaders" not in p.parts]
        self.assertGreater(len(files), 50)
        self.assertEqual(hits(files, _code_text), [])

    def test_the_readme(self):
        self.assertEqual(hits([ROOT / "README.md"], _md_text), [])

    def test_the_docs(self):
        docs = ROOT / "docs"
        files = [p for p in docs.rglob("*.md") if p.name not in DOCS_SKIP
                 and not any(d in p.relative_to(docs).parts[:-1] for d in DOCS_SKIP_DIRS)]
        files += list((docs / "readme").glob("*.svg"))
        self.assertEqual(hits(files, _md_text), [])

    def test_the_site(self):
        site = ROOT / "site"
        # site/docs pages rendered from the developer and history records skipped above (and the changelog's past
        # releases, which stay as they were published) are not checked
        skip = {"changelog.html", "history.html", "mcp.html", "architecture.html"}
        search = site / "docs" / "search.json"             # the docs search index (site/build.py): one row per page
        files = [p for p in site.rglob("*") if p.suffix in (".html", ".json") and "vendor" not in p.parts
                 and not (p.parent.name == "docs" and p.name in skip) and p != search]
        files += [p for p in (site / "js").glob("*.js")]
        self.assertEqual(hits(files, lambda s: _code_text(_html_text(s))), [])
        if search.is_file():                                 # built: the rows of the pages skipped above are skipped too
            import json
            pages = {n.removesuffix(".html") for n in skip}
            rows = [r for r in json.loads(search.read_text(encoding="utf-8")) if r.get("slug") not in pages]
            found = [f"{search.relative_to(ROOT)} ({r.get('slug')}): {m.group(0)}" for r in rows
                     for m in [NAMES.search(json.dumps(r, ensure_ascii=False))] if m]
            self.assertEqual(found, [])

    def test_the_notices_still_name_them(self):
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        for name in ("CADFit", "CAD-Recode", "CoACD", "MuJoCo", "Netgen", "KiCad", "Freerouting", "build123d",
                     "OrcaSlicer", "PrusaSlicer", "Bambu Studio", "uv"):
            self.assertIn(name, notices)


if __name__ == "__main__":
    unittest.main()
