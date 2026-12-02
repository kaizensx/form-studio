"""Ask upstream what is newer than what Form Studio pins: the programs (GitHub releases, or the vendor's own download
page where a project publishes there) and the Python libraries (PyPI), with release notes and security advisories.

Used by watch.py (the compatibility watch) and radar.py (the upstream radar). Every network call goes through get();
tests replace it with recorded fixtures (set_fetcher), so nothing here needs the network to be tested.

A program's next version is found from the file the mirror carries now (scripts/modules/tools.json): its URL gives the
repository and the tag pattern, its file name gives the asset pattern (the old version replaced by the new one, a
build timestamp by any digits), and the format and exe paths stay as they are. A platform the new release has no
matching file for is "no build", never a guess.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "scripts" / "modules" / "tools.json"
UA = {"User-Agent": "form-studio-compat-watch", "Accept": "application/vnd.github+json"}
TIMEOUT = 30


class UpstreamError(RuntimeError):
    pass


def _default_get(url: str, accept: str | None = None) -> bytes:
    h = dict(UA)
    if accept:
        h["Accept"] = accept
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok and urllib.parse.urlsplit(url).hostname == "api.github.com":
        h["Authorization"] = f"Bearer {tok}"             # rate limit only; never printed
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:     # noqa: S310 (fixed https hosts)
            return r.read()
    except urllib.error.HTTPError as e:
        raise UpstreamError(f"{url}: HTTP {e.code}") from None
    except (urllib.error.URLError, OSError) as e:
        raise UpstreamError(f"{url}: {getattr(e, 'reason', e)}") from None


_get = _default_get


def set_fetcher(fn) -> None:
    """Replace the network (fn(url, accept) -> bytes). Tests pass a function that reads recorded fixtures."""
    global _get
    _get = fn or _default_get


def get(url: str, accept: str | None = None) -> bytes:
    return _get(url, accept)


def get_json(url: str):
    return json.loads(get(url).decode("utf-8"))


# ---- versions -----------------------------------------------------------------------------------------------------

def vtuple(v: str) -> tuple:
    """A version as numbers to compare: the release part padded to six numbers, then a "+build" part
    (25.0.5.1+2 is newer than 25+36: the release part decides first)."""
    main, _, build = (v or "").partition("+")
    nums = [int(x) for x in re.findall(r"\d+", main)]
    if not nums:
        return ()
    return tuple(nums + [0] * max(0, 6 - len(nums))) + tuple(int(x) for x in re.findall(r"\d+", build))


def newer(a: str, b: str) -> bool:
    """Is version a newer than b (by their numbers: 02.09.01.70 and 2.9.1.70 are the same)?"""
    return vtuple(a) > vtuple(b)


def prerelease(v: str) -> bool:
    return bool(re.search(r"(alpha|beta|rc|dev|preview|nightly|pre)\d*(\b|$)|\d(a|b)\d+$", v or "", re.I))


# ---- programs -----------------------------------------------------------------------------------------------------

def tools() -> dict:
    return json.loads(TOOLS.read_text(encoding="utf-8"))


def program(aid: str, t: dict | None = None) -> dict:
    t = t or tools()
    for p in t["programs"]:
        if p["id"] == aid:
            return p
    raise UpstreamError(f"{aid} is not in tools.json")


def platforms(p: dict) -> dict:
    """{platform: its entry}, with same_as resolved."""
    out = {}
    for plat, pe in p["platforms"].items():
        out[plat] = p["platforms"][pe["same_as"]] if pe.get("same_as") else pe
    return out


GH = re.compile(r"^https://github\.com/([^/]+)/([^/]+)/releases/download/([^/]+)/(.+)$")


def source_of(p: dict) -> dict:
    """Where a program's releases are listed: {"kind": "github", "repo", "tag_template"} or a vendor page."""
    if p["id"] == "openscad":
        return {"kind": "openscad", "index": "https://files.openscad.org/snapshots/"}
    if p["id"] == "blender":
        return {"kind": "blender", "index": "https://download.blender.org/release/"}
    first = next(iter(platforms(p).values()))
    m = GH.match(first["url"])
    if not m:
        raise UpstreamError(f"{p['id']}: no release source for {first['url']}")
    tag = urllib.parse.unquote(m.group(3))
    return {"kind": "github", "repo": f"{m.group(1)}/{m.group(2)}", "tag_template": _template(tag, p["version"])}


def _variants(v: str) -> list[str]:
    out = [v, v.replace("+", "_"), v.replace("+", "%2B")]
    return sorted(set(out), key=len, reverse=True)


def _template(s: str, version: str) -> str:
    for x in _variants(version):
        if x in s:
            return s.replace(x, "{v}")
    return s


def tag_version(tag: str, template: str) -> str | None:
    """The version a tag names under the template ("v{v}" and "v2.6.0" give "2.6.0")."""
    pre, _, post = template.partition("{v}")
    if "{v}" not in template or not tag.startswith(pre) or (post and not tag.endswith(post)):
        return None
    v = tag[len(pre):len(tag) - len(post) if post else None]
    return v if re.match(r"^\d", v) else None


def asset_pattern(name: str, old: str, new: str) -> re.Pattern:
    """The file a new release should carry for the platform this name was for."""
    esc = re.escape(name)
    for x in _variants(old):
        ex = re.escape(x)
        if ex in esc:
            nv = new.replace("+", "_") if "_" in x and "+" in old else new
            esc = esc.replace(ex, re.escape(nv))
            break
    esc = re.sub(r"\d{8,}", r"\\d{8,}", esc)          # a build timestamp in the name
    return re.compile("^" + esc + "$")


def github_releases(repo: str, limit: int = 30) -> list[dict]:
    rel = get_json(f"https://api.github.com/repos/{repo}/releases?per_page={limit}")
    return [r for r in rel if isinstance(r, dict) and not r.get("draft")]


def _sha_of_asset(a: dict) -> str:
    d = a.get("digest") or ""
    return d.split(":", 1)[1] if d.startswith("sha256:") else ""


def candidates(p: dict, limit: int = 2) -> list[dict]:
    """The releases newer than the pinned version (newest first, at most `limit`), each with its file per platform:
    [{"version", "tag", "date", "notes", "url" (release page), "files": {platform: {"url", "name", "sha256",
    "sha256_from", "format", "exe", "keep"}}, "no_build": [platform, ...]}]"""
    src = source_of(p)
    pins = platforms(p)
    out = []
    if src["kind"] == "github":
        for r in github_releases(src["repo"]):
            if r.get("prerelease"):
                continue
            v = tag_version(r.get("tag_name", ""), src["tag_template"])
            if not v or prerelease(v) or not newer(v, p["version"]):
                continue
            assets = r.get("assets") or []
            files, none = {}, []
            for plat, pe in pins.items():
                pat = asset_pattern(pe.get("name") or urllib.parse.unquote(pe["url"].rsplit("/", 1)[1]), p["version"], v)
                a = next((a for a in assets if pat.match(a.get("name", ""))), None)
                if a is None:
                    none.append(plat)
                    continue
                files[plat] = {"url": a["browser_download_url"], "name": a["name"], "sha256": _sha_of_asset(a),
                               "sha256_from": "github" if _sha_of_asset(a) else "", "size": a.get("size", 0),
                               **{k: pe[k] for k in ("format", "exe", "keep") if k in pe}}
            out.append({"version": v, "tag": r["tag_name"], "date": r.get("published_at", ""),
                        "notes": r.get("body") or "", "url": r.get("html_url", ""), "files": files, "no_build": none})
    elif src["kind"] == "openscad":
        out = _openscad(p, pins, src)
    elif src["kind"] == "blender":
        out = _blender(p, pins, src)
    out.sort(key=lambda c: vtuple(c["version"]), reverse=True)
    return out[:limit]


def _listing(url: str) -> list[str]:
    html = get(url, "text/html").decode("utf-8", "replace")
    return sorted(set(urllib.parse.unquote(h) for h in re.findall(r'href="([^"?#]+)"', html)))


def _published_sha(url: str) -> str:
    """A vendor's own .sha256 beside the file, when it has one."""
    for suffix in (".sha256",):
        try:
            t = get(url + suffix, "text/plain").decode("ascii", "replace")
        except UpstreamError:
            continue
        m = re.search(r"\b([0-9a-f]{64})\b", t)
        if m:
            return m.group(1)
    return ""


def _openscad(p: dict, pins: dict, src: dict) -> list[dict]:
    names = _listing(src["index"])
    by: dict[str, dict] = {}
    for plat, pe in pins.items():
        base = urllib.parse.unquote(pe["url"].rsplit("/", 1)[1])
        old = pe.get("version") or p["version"]
        rx = re.compile("^" + re.escape(base).replace(re.escape(old), r"(\d{4}\.\d{2}\.\d{2})") + "$")
        for n in names:
            m = rx.match(n.rsplit("/", 1)[-1])
            if m and newer(m.group(1), p["version"]):
                c = by.setdefault(m.group(1), {"version": m.group(1), "tag": m.group(1), "date": m.group(1),
                                               "notes": "", "url": src["index"], "files": {}, "no_build": []})
                u = urllib.parse.urljoin(src["index"], n)
                sha = _published_sha(u)
                c["files"][plat] = {"url": u, "name": n.rsplit("/", 1)[-1], "sha256": sha,
                                    "sha256_from": "vendor" if sha else "", **{k: pe[k] for k in ("format", "exe", "keep") if k in pe}}
    for c in by.values():
        c["no_build"] = [x for x in pins if x not in c["files"]]
    return list(by.values())


def _blender(p: dict, pins: dict, src: dict) -> list[dict]:
    majors = [n.rstrip("/") for n in _listing(src["index"]) if re.match(r"^Blender\d+\.\d+/?$", n)]
    cur = vtuple(p["version"])
    out = []
    for d in sorted(majors, key=vtuple, reverse=True)[:3]:
        if vtuple(d)[:2] < cur[:2]:
            continue
        idx = f"{src['index']}{d}/"
        names = _listing(idx)
        vers = sorted({m.group(1) for n in names for m in [re.match(r"^blender-(\d+\.\d+\.\d+)-", n)] if m}, key=vtuple)
        for v in vers:
            if not newer(v, p["version"]):
                continue
            c = {"version": v, "tag": v, "date": "", "notes": "", "url": idx, "files": {}, "no_build": []}
            sums = ""
            try:
                sums = get(f"{idx}blender-{v}.sha256", "text/plain").decode("ascii", "replace")
            except UpstreamError:
                pass
            for plat, pe in pins.items():
                name = urllib.parse.unquote(pe["url"].rsplit("/", 1)[1]).replace(p["version"], v)
                if name not in names:
                    c["no_build"].append(plat)
                    continue
                m = re.search(r"([0-9a-f]{64})\s+\*?" + re.escape(name), sums)
                c["files"][plat] = {"url": idx + name, "name": name, "sha256": m.group(1) if m else "",
                                    "sha256_from": "vendor" if m else "",
                                    **{k: pe[k] for k in ("format", "exe", "keep") if k in pe}}
            out.append(c)
    return out


# ---- libraries ----------------------------------------------------------------------------------------------------

def pins() -> dict[str, dict]:
    """Every pinned library of the module environments: {package: {"version", "modules": [module id, ...]}}."""
    import sys
    sys.path.insert(0, str(ROOT))
    from form.modules import envs
    out: dict[str, dict] = {}
    for mid, spec in envs.SPECS.items():
        for pin in spec["pins"]:
            name, _, ver = pin.partition("==")
            e = out.setdefault(name.lower(), {"name": name, "versions": set(), "modules": []})
            e["versions"].add(ver)
            e["modules"].append(mid)
    return {k: {"name": v["name"], "version": sorted(v["versions"], key=vtuple)[0],
                "versions": sorted(v["versions"], key=vtuple), "modules": v["modules"]} for k, v in out.items()}


def pypi(name: str) -> dict:
    return get_json(f"https://pypi.org/pypi/{urllib.parse.quote(name)}/json")


def pypi_newer(name: str, version: str) -> list[str]:
    d = pypi(name)
    vs = [v for v, files in (d.get("releases") or {}).items()
          if files and not prerelease(v) and not all(f.get("yanked") for f in files) and newer(v, version)]
    return sorted(vs, key=vtuple, reverse=True)


def repo_of(info: dict) -> str | None:
    """The GitHub repository a PyPI project names (Source, Repository, Homepage, Changelog)."""
    urls = list((info.get("project_urls") or {}).values()) + [info.get("home_page") or ""]
    for u in urls:
        m = re.match(r"^https?://github\.com/([^/]+)/([^/#?]+)", u or "")
        if m:
            return f"{m.group(1)}/{m.group(2).removesuffix('.git')}"
    return None


def release_notes(repo: str | None, versions: list[str], limit_chars: int = 4000) -> dict[str, str]:
    """{version: the GitHub release's notes} for the versions asked (tags v1.2.3 or 1.2.3), as far as found."""
    out: dict[str, str] = {}
    if not repo:
        return out
    try:
        rel = github_releases(repo, 50)
    except UpstreamError:
        return out
    for v in versions:
        r = next((r for r in rel if r.get("tag_name", "").lstrip("vV") == v or
                  vtuple(r.get("tag_name", "")) == vtuple(v)), None)
        if r and r.get("body"):
            out[v] = r["body"][:limit_chars]
    return out


def osv_advisories(name: str, version: str, ecosystem: str = "PyPI") -> list[dict]:
    """The OSV advisories that affect `name` at `version`: [{"id", "summary", "aliases", "severity", "fixed"}]."""
    body = json.dumps({"package": {"name": name, "ecosystem": ecosystem}, "version": version}).encode()
    raw = _post("https://api.osv.dev/v1/query", body)
    out = []
    for v in json.loads(raw.decode("utf-8")).get("vulns") or []:
        fixed = sorted({ev["fixed"] for a in v.get("affected") or [] for r in a.get("ranges") or []
                        for ev in r.get("events") or [] if "fixed" in ev}, key=vtuple)
        sev = ((v.get("database_specific") or {}).get("severity") or
               next((s.get("score") for s in v.get("severity") or []), "") or "")
        out.append({"id": v.get("id", ""), "summary": v.get("summary") or (v.get("details") or "")[:200],
                    "aliases": v.get("aliases") or [], "severity": sev, "fixed": fixed})
    return out


_post_fn = None


def set_poster(fn) -> None:
    global _post_fn
    _post_fn = fn


def _post(url: str, body: bytes) -> bytes:
    if _post_fn is not None:
        return _post_fn(url, body)
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", **UA}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:     # noqa: S310 (fixed https host)
            return r.read()
    except (urllib.error.URLError, OSError) as e:
        raise UpstreamError(f"{url}: {getattr(e, 'reason', e)}") from None


def github_advisories(repo: str) -> list[dict]:
    """A repository's published security advisories (GitHub), for the programs."""
    try:
        d = get_json(f"https://api.github.com/repos/{repo}/security-advisories?per_page=30")
    except UpstreamError:
        return []
    return [{"id": a.get("ghsa_id", ""), "summary": a.get("summary", ""), "severity": a.get("severity", ""),
             "aliases": [a["cve_id"]] if a.get("cve_id") else [], "published": a.get("published_at", ""),
             "vulnerable": [x.get("vulnerable_version_range", "") for x in a.get("vulnerabilities") or []]}
            for a in d if isinstance(a, dict)]
