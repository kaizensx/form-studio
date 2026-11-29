"""Cache-busting for the website: every local stylesheet, script and asset a page asks for carries a version, so a
browser that visited before never runs an old cached file with a new page (GitHub Pages and local servers both let
browsers keep files for a while). Standard library only; site/build.py runs stamp() last, check_site.py runs check().

- The site version is one hash (8 hex) of every script, sheet and showcase or data file, with the versions already
  stamped into them left out, so stamping twice gives the same result.
- Pages: href/src of a local .css or .js, and the importmap's entries, get ?v=<site version>; any other local file
  (an image, an icon, the manifest, a font) gets ?v=<that file's own hash>.
- Scripts: every relative import ("./x.js", import("./x.js")) gets ?v=<site version>, because a version on the
  page's script alone does not reach the modules it imports; js/data.js carries the version as V, and its fresh()
  adds it to the data files the scripts fetch.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

VQ = re.compile(r"\?v=[0-9a-f]{8}")
VCONST = re.compile(r'export const V = "[^"]*";')
SKIP = ("tools/", "vendor/", "node_modules/")
ATTR = re.compile(r'\b(href|src)="([^"]+)"')
IMPORTMAP = re.compile(r'(<script type="importmap">)(.*?)(</script>)', re.S)
JS_IMPORT = re.compile(r'''((?:\bfrom\s*|\bimport\s*\(\s*|\bimport\s+)["'])(\.{1,2}/[^"'?]+\.js)(?:\?v=[0-9a-f]{8})?(["'])''')


def _norm(b: bytes) -> bytes:
    t = b.decode("utf-8", "replace")
    return VCONST.sub('export const V = "";', VQ.sub("", t)).encode()


def site_version(site: Path) -> str:
    h = hashlib.sha256()
    files = sorted([*site.glob("css/*.css"), *site.glob("js/*.js"), *site.glob("vendor/*.js"),
                    *site.glob("assets/showcase/*"), *site.glob("assets/data/*")])
    for f in files:
        if f.is_file():
            h.update(f.relative_to(site).as_posix().encode())
            h.update(_norm(f.read_bytes()) if f.suffix in (".css", ".js") else f.read_bytes())
    return h.hexdigest()[:8]


def file_hash(f: Path) -> str:
    return hashlib.sha256(f.read_bytes()).hexdigest()[:8]


def _local(url: str) -> bool:
    return not re.match(r"^(?:[a-z][a-z0-9+.-]*:|//|#|data:)", url, re.I)


def _pages(site: Path):
    for f in sorted(site.rglob("*.html")):
        rel = f.relative_to(site).as_posix()
        if not rel.startswith(SKIP):
            yield f


def _target(page: Path, site: Path, text: str, url: str) -> Path:
    path = url.split("#")[0].split("?")[0]
    base = site if '<base href="/form-studio/">' in text else page.parent
    return (base / path).resolve()


def stamp_html(page: Path, site: Path, ver: str) -> bool:
    text = page.read_text(encoding="utf-8")

    def attr(m: re.Match) -> str:
        name, url = m.group(1), m.group(2)
        if not _local(url):
            return m.group(0)
        clean = VQ.sub("", url)
        path, frag = (clean.split("#", 1) + [""])[:2]
        if "?" in path:                       # a page's own query (none on this site): leave it alone
            return m.group(0)
        f = _target(page, site, text, path)
        if path.endswith((".css", ".js")):
            v = ver
        elif f.is_file() and not path.endswith((".html", "/")):
            v = file_hash(f)
        else:
            return f'{name}="{clean}"'
        return f'{name}="{path}?v={v}' + (f"#{frag}" if frag else "") + '"'

    new = ATTR.sub(attr, text)
    new = IMPORTMAP.sub(lambda m: m.group(1) + re.sub(r'("[^"]+\.js)(?:\?v=[0-9a-f]{8})?"', rf'\1?v={ver}"', m.group(2))
                        + m.group(3), new)
    if new != text:
        page.write_text(new, encoding="utf-8")
        return True
    return False


def stamp_js(site: Path, ver: str) -> int:
    n = 0
    for f in sorted(site.glob("js/*.js")):
        t = f.read_text(encoding="utf-8")
        new = JS_IMPORT.sub(lambda m: f"{m.group(1)}{m.group(2)}?v={ver}{m.group(3)}", t)
        if f.name == "data.js":
            new = VCONST.sub(f'export const V = "{ver}";', new)
        if new != t:
            f.write_text(new, encoding="utf-8")
            n += 1
    return n


def stamp(site: Path) -> str:
    ver = site_version(site)
    stamp_js(site, ver)
    for p in _pages(site):
        stamp_html(p, site, ver)
    return ver


def check(site: Path) -> list[str]:
    """Every local CSS and JS reference, importmap entry and relative script import carries this site version."""
    ver, errors = site_version(site), []
    for p in _pages(site):
        text = p.read_text(encoding="utf-8")
        rel = p.relative_to(site).as_posix()
        for _name, url in ATTR.findall(text):
            if _local(url) and url.split("#")[0].split("?")[0].endswith((".css", ".js")) and f"?v={ver}" not in url:
                errors.append(f"{rel}: {url} has no ?v={ver}: run python site/build.py")
        for m in IMPORTMAP.finditer(text):
            for url in re.findall(r'"([^"]+\.js[^"]*)"', m.group(2)):
                if f"?v={ver}" not in url:
                    errors.append(f"{rel}: importmap {url} has no ?v={ver}: run python site/build.py")
    for f in sorted(site.glob("js/*.js")):
        t = f.read_text(encoding="utf-8")
        for m in re.finditer(r'''(?:\bfrom\s*|\bimport\s*\(\s*|\bimport\s+)["'](\.{1,2}/[^"']+)["']''', t):
            if not m.group(1).endswith(f".js?v={ver}"):
                errors.append(f"js/{f.name}: import {m.group(1)} has no ?v={ver}: run python site/build.py")
        if f.name == "data.js" and f'export const V = "{ver}";' not in t:
            errors.append(f"js/data.js: V is not {ver}: run python site/build.py")
    return errors
