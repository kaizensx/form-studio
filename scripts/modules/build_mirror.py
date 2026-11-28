"""Build the module mirror: resolve every module's pins, download the files into a staging folder, write the lock.

    python scripts/modules/build_mirror.py                        resolve all platforms, download this one's files
    python scripts/modules/build_mirror.py --download all         download every platform's files (what publish needs)
    python scripts/modules/build_mirror.py --check                check the staging folder against the lock, no network
    python scripts/modules/build_mirror.py --tools                also the program installers in scripts/modules/tools.json

What it does, in order:

1. Fetches the pinned uv (form/modules/envs.py UV_ASSETS, checked by SHA-256) from its upstream release.
2. Resolves each module's pins (envs.SPECS) to its whole closure for CPython 3.12 on each platform
   (`uv pip compile --python-platform`), against PyPI. This is the only time an index is asked anything.
3. For each pinned package version, picks the best wheel for the platform from PyPI's file list (with PyPI's own
   size and SHA-256). A package with no wheel for a platform is recorded under "missing": that module is not offered
   there.
4. Picks the Python build uv pins for each platform and its SHA-256 from that release's SHA256SUMS.
5. Downloads the chosen platforms' files into the staging folder, each checked against the size and SHA-256 above.
6. Collects the licence files of every downloaded wheel, uv and Python into LICENCE-<name>-<version>.txt files, and
   for every component under GPL, LGPL or AGPL fetches its exact source archive (PyPI's sdist, or the upstream tag
   archive in SOURCES) into the mirror too.
7. Writes form/modules/lock.json (and a copy plus SHA256SUMS in the staging folder) and checks every staged file's
   hash against it.

Nothing is uploaded: scripts/modules/publish_mirror.py does that, and only when the owner runs it.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from email.parser import Parser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from form.modules import envs, lock, mirror  # noqa: E402

PYPI = "https://pypi.org"
UV_UPSTREAM = f"https://github.com/astral-sh/uv/releases/download/{envs.UV_VERSION}/"
UV_LICENCES = [f"https://raw.githubusercontent.com/astral-sh/uv/{envs.UV_VERSION}/{n}" for n in ("LICENSE-MIT", "LICENSE-APACHE")]
PBS_RELEASES = "https://github.com/astral-sh/python-build-standalone/releases/download/"
PY_MINOR = (3, 12)
TAG = "modules-1.0.0"

# lock platform -> (uv's --python-platform, the UV_ASSETS key, uv's python download key suffix)
TARGETS = {
    "macos-arm64": ("aarch64-apple-darwin", ("darwin", "arm64"), "macos-aarch64-none"),
    "macos-x86_64": ("x86_64-apple-darwin", ("darwin", "x86_64"), "macos-x86_64-none"),
    "linux-x86_64": ("x86_64-manylinux_2_28", ("linux", "x86_64"), "linux-x86_64-gnu"),
    "windows-x86_64": ("x86_64-pc-windows-msvc", ("windows", "x86_64"), "windows-x86_64-none"),
}
# the exact source of copyleft components whose PyPI release has no sdist: the upstream tag of the same version
SOURCES = {
    ("netgen-mesher", "6.2.2608"): "https://github.com/NGSolve/netgen/archive/refs/tags/v6.2.2608.tar.gz",
    ("netgen-occt", "7.8.1"): "https://github.com/Open-Cascade-SAS/OCCT/archive/refs/tags/V7_8_1.tar.gz",
}
COPYLEFT = re.compile(r"\b(A?GPL|LGPL|GNU (Lesser |Library |Affero )?General Public)", re.I)
# wheels whose own metadata names a permissive licence but which bundle a copyleft library: their source is needed too.
# Without a SOURCES entry the lock lists them under "sources_pending" and publish_mirror.py refuses to publish.
BUNDLES_COPYLEFT = {
    "cadquery-ocp-novtk": "bundles Open CASCADE Technology (LGPL-2.1 with the Open CASCADE exception)",
    "cadquery-ocp": "bundles Open CASCADE Technology (LGPL-2.1 with the Open CASCADE exception)",
}
# licences a person must check before the file is redistributed (not open-source licences, or none stated)
REVIEW = re.compile(r"^(None|UNKNOWN|see the licence files below|Copyright.*|Other/Proprietary License.*)$", re.I)
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def say(*a):
    print(*a, flush=True)


# ---- network ------------------------------------------------------------------------------------------------------

def http(url: str, method: str = "GET"):
    req = urllib.request.Request(url, method=method, headers={"User-Agent": "form-studio-build-mirror"})
    return urllib.request.urlopen(req, timeout=120)                  # noqa: S310 (fixed https hosts)


def get_json(url: str) -> dict:
    with http(url) as r:
        return json.loads(r.read())


def head_size(url: str) -> int:
    with http(url, "HEAD") as r:
        return int(r.headers.get("Content-Length") or 0)


def download(url: str, dest: Path, sha256: str | None = None, size: int | None = None) -> str:
    """Fetch to dest (unless it is already there with the right hash); returns its SHA-256; refuses a mismatch."""
    if dest.is_file() and sha256 and mirror.sha256_of(dest) == sha256:
        return sha256
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    try:
        with http(url) as r, open(part, "wb") as f:
            for b in iter(lambda: r.read(1 << 20), b""):
                f.write(b)
                h.update(b)
        got = h.hexdigest()
        if sha256 and got != sha256:
            raise SystemExit(f"{dest.name}: SHA-256 {got}, expected {sha256}. Refused.")
        if size and part.stat().st_size != size:
            raise SystemExit(f"{dest.name}: {part.stat().st_size} bytes, expected {size}. Refused.")
        part.replace(dest)
        return got
    finally:
        part.unlink(missing_ok=True)


# ---- uv -----------------------------------------------------------------------------------------------------------

def host_uv(work: Path) -> Path:
    """The pinned uv for this computer, from upstream, checked against UV_ASSETS (used only to resolve)."""
    key = (envs.os_key(), envs.machine_key())
    asset, sha = envs.UV_ASSETS[key]
    tgz = work / asset
    download(UV_UPSTREAM + asset, tgz, sha)
    exe = work / ("uv.exe" if key[0] == "windows" else "uv")
    if asset.endswith(".zip"):
        with zipfile.ZipFile(tgz) as z:
            exe.write_bytes(z.read(next(n for n in z.namelist() if n.endswith(exe.name))))
    else:
        with tarfile.open(tgz) as t:
            m = next(m for m in t.getmembers() if m.isfile() and m.name.endswith("/" + exe.name))
            exe.write_bytes(t.extractfile(m).read())
    exe.chmod(0o755)
    return exe


def compile_closure(uv: Path, pins: list[str], target: str) -> list[tuple[str, str]]:
    with tempfile.TemporaryDirectory() as d:
        req = Path(d) / "req.in"
        req.write_text("\n".join(pins) + "\n", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("UV_", "PIP_"))}
        env.update(UV_NO_CONFIG="1")
        out = subprocess.run([str(uv), "pip", "compile", str(req), "--python-platform", target, "--python-version",
                              "%d.%d" % PY_MINOR, "--no-header", "--no-annotate", "--index-url", PYPI + "/simple",
                              "--quiet"], capture_output=True, text=True, env=env)
    if out.returncode:
        raise RuntimeError(out.stderr.strip()[-2000:])
    pairs = []
    for line in out.stdout.splitlines():
        line = line.split("#", 1)[0].strip()
        m = re.match(r"^([A-Za-z0-9._-]+)==([^\s;]+)", line)
        if m:
            pairs.append((m.group(1), m.group(2)))
    return pairs


# ---- wheels -------------------------------------------------------------------------------------------------------

def supported_tags(plat: str) -> list[str]:
    from packaging import tags
    if plat.startswith("macos"):
        arch = "arm64" if plat.endswith("arm64") else "x86_64"
        platforms = list(tags.mac_platforms((14, 0), arch))
    elif plat.startswith("linux"):
        platforms = [f"manylinux_2_{m}_x86_64" for m in range(28, 4, -1)] + \
                    ["manylinux2014_x86_64", "manylinux2010_x86_64", "manylinux1_x86_64", "linux_x86_64"]
    else:
        platforms = ["win_amd64"]
    py = PY_MINOR
    out = [str(t) for t in tags.cpython_tags(py, abis=[f"cp{py[0]}{py[1]}", "abi3", "none"], platforms=platforms)]
    out += [str(t) for t in tags.compatible_tags(py, f"cp{py[0]}{py[1]}", platforms)]
    return out


def pick_wheel(files: list[dict], plat: str) -> dict | None:
    from packaging.utils import parse_wheel_filename
    rank = {t: i for i, t in enumerate(supported_tags(plat))}
    best = None
    for f in files:
        if f.get("packagetype") != "bdist_wheel" or f.get("yanked"):
            continue
        try:
            _n, _v, _b, tset = parse_wheel_filename(f["filename"])
        except Exception:                                         # noqa: BLE001
            continue
        score = min((rank[str(t)] for t in tset if str(t) in rank), default=None)
        if score is not None and (best is None or score < best[0]):
            best = (score, f)
    return best[1] if best else None


_PYPI: dict = {}


def pypi(name: str, version: str) -> dict:
    k = (name.lower(), version)
    if k not in _PYPI:
        _PYPI[k] = get_json(f"{PYPI}/pypi/{urllib.parse.quote(name)}/{urllib.parse.quote(version)}/json")
    return _PYPI[k]


def wheel_licence(path: Path) -> tuple[str, str]:
    """(licence expression or name, text of every licence file) from a wheel's dist-info."""
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        meta_name = next((n for n in names if n.endswith(".dist-info/METADATA")), None)
        meta = Parser().parsestr(z.read(meta_name).decode("utf-8", "replace")) if meta_name else {}
        expr = (meta.get("License-Expression") or "").strip() if meta else ""
        if not expr and meta:
            lic = (meta.get("License") or "").strip()
            classifiers = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
            expr = lic if lic and len(lic) < 120 else ", ".join(classifiers) or (lic[:120] if lic else "")
        texts = []
        for n in names:
            base = n.rsplit("/", 1)[-1]
            if ".dist-info/" in n and (("/licenses/" in n) or re.match(r"(LICEN[CS]E|COPYING|NOTICE|AUTHORS)", base, re.I)):
                texts.append(f"==== {n} ====\n" + z.read(n).decode("utf-8", "replace"))
    return expr or "see the licence files below", "\n\n".join(texts)


def tar_licence(path: Path) -> str:
    texts = []
    with tarfile.open(path) as t:
        for m in t.getmembers():
            parts = m.name.split("/")
            if m.isfile() and len(parts) <= 5 and re.match(r"LICEN[CS]E", parts[-1], re.I):
                texts.append(f"==== {m.name} ====\n" + t.extractfile(m).read().decode("utf-8", "replace"))
    return "\n\n".join(texts)


# ---- the build ----------------------------------------------------------------------------------------------------

def build(out: Path, resolve: list[str], fetch: list[str], tag: str, tools: bool) -> dict:
    base = mirror.MIRROR_BASE.format(tag=tag)
    files: dict[str, dict] = {}
    modules: dict[str, dict] = {}
    missing: dict[str, dict] = {}
    runtime: dict[str, dict] = {}

    def add(name: str, kind: str, size: int, sha: str, plat: str | None, mod: str | None = None, **kw) -> dict:
        if not SAFE_NAME.match(name):
            raise SystemExit(f"{name}: not a name the mirror can carry")
        f = files.setdefault(name, {"name": name, "kind": kind, "url": base + name, "size": size, "sha256": sha,
                                    "platforms": [], "modules": [], **kw})
        if f["sha256"] != sha:
            raise SystemExit(f"{name} has two different hashes")
        if plat and plat not in f["platforms"]:
            f["platforms"].append(plat)
        if mod and mod not in f["modules"]:
            f["modules"].append(mod)
        return f

    with tempfile.TemporaryDirectory() as w:
        uv = host_uv(Path(w))
        say(f"uv {envs.UV_VERSION} for this computer: checked")
        # uv for every platform
        for plat in resolve:
            asset, sha = envs.UV_ASSETS[TARGETS[plat][1]]
            size = head_size(UV_UPSTREAM + asset)
            add(asset, "uv", size, sha, plat, version=envs.UV_VERSION, package="uv")
            runtime.setdefault(plat, {})["uv"] = asset
        # Python builds
        listing = json.loads(subprocess.run([str(uv), "python", "list", "%d.%d" % PY_MINOR, "--all-platforms",
                                             "--all-arches", "--only-downloads", "--output-format", "json"],
                                            capture_output=True, text=True, check=True,
                                            env={**os.environ, "UV_NO_CONFIG": "1"}).stdout)
        sums: dict[str, str] = {}
        pyver = ""
        for plat in resolve:
            key_suffix = TARGETS[plat][2]
            hit = next(x for x in listing if x["implementation"] == "cpython" and x["key"].endswith(key_suffix)
                       and x["variant"] == "default")
            pyver = hit["version"]
            up = urllib.parse.unquote(hit["url"])
            rel = up.split("/releases/download/")[1].split("/")[0]
            if rel not in sums:
                with http(PBS_RELEASES + rel + "/SHA256SUMS") as r:
                    for line in r.read().decode().splitlines():
                        if line.strip():
                            s, n = line.split(None, 1)
                            sums[n.strip()] = s
            upname = up.rsplit("/", 1)[1]
            name = upname.replace("+", "-")
            size = head_size(PBS_RELEASES + rel + "/" + urllib.parse.quote(upname))
            add(name, "python", size, sums[upname], plat, version=pyver, package="cpython", upstream=PBS_RELEASES + rel + "/" + upname)
            runtime[plat]["python"] = name
        say(f"Python {pyver}: one build per platform, hashes from its release's SHA256SUMS")
        # wheels
        for mid, spec in envs.SPECS.items():
            for plat in resolve:
                try:
                    pairs = compile_closure(uv, list(spec["pins"]), TARGETS[plat][0])
                except RuntimeError as e:
                    missing.setdefault(mid, {})[plat] = "the pins do not resolve here: " + str(e).splitlines()[-1][:200]
                    continue
                names, gaps = [], []
                for n, v in pairs:
                    meta = pypi(n, v)
                    wf = pick_wheel(meta.get("urls", []), plat)
                    if wf is None:
                        gaps.append(f"{n}=={v}")
                        continue
                    add(wf["filename"], "wheel", wf["size"], wf["digests"]["sha256"], plat, mid, package=meta["info"]["name"],
                        version=v, upstream=wf["url"])
                    names.append(wf["filename"])
                if gaps:
                    missing.setdefault(mid, {})[plat] = "no wheel for " + ", ".join(gaps)
                else:
                    modules.setdefault(mid, {})[plat] = sorted(names)
            say(f"{mid}: resolved for {', '.join(p for p in resolve if p in modules.get(mid, {}))}"
                + (f"; not for {', '.join(missing[mid])}" if mid in missing else ""))

        # downloads, licences and sources for the chosen platforms
        out.mkdir(parents=True, exist_ok=True)
        licences: dict[str, str] = {}
        copyleft: list[tuple[str, str]] = []
        for f in sorted(files.values(), key=lambda f: f["name"]):
            if not set(f["platforms"]) & set(fetch):
                continue
            src = f.get("upstream") or (UV_UPSTREAM + f["name"] if f["kind"] == "uv" else "")
            download(src, out / f["name"], f["sha256"], f["size"])
            key = f"{f['package']}-{f['version']}"
            if key in licences:
                continue
            if f["kind"] == "wheel":
                expr, text = wheel_licence(out / f["name"])
                f_lic = expr
            elif f["kind"] == "python":
                f_lic, text = "PSF-2.0 and the licences of the libraries it is built with", tar_licence(out / f["name"])
            else:
                f_lic = "MIT OR Apache-2.0"
                text = "\n\n".join(f"==== {u.rsplit('/', 1)[1]} ====\n" + http(u).read().decode() for u in UV_LICENCES)
            licences[key] = f"{f['package']} {f['version']}\nLicence: {f_lic}\n\n{text}\n"
            for g in files.values():
                if g.get("package") == f["package"] and g.get("version") == f["version"]:
                    g["licence"] = f_lic
            if f["kind"] == "wheel" and (COPYLEFT.search(f_lic) or f["package"].lower() in BUNDLES_COPYLEFT):
                copyleft.append((f["package"], f["version"]))
        for key, text in sorted(licences.items()):
            name = re.sub(r"[^A-Za-z0-9._-]", "_", f"LICENCE-{key}.txt")
            (out / name).write_text(text, encoding="utf-8")
            data = (out / name).read_bytes()
            add(name, "licence", len(data), hashlib.sha256(data).hexdigest(), None, package=key.rsplit("-", 1)[0],
                version=key.rsplit("-", 1)[1])
        pending: dict[str, str] = {}
        for pkg, ver in sorted(set(copyleft)):
            sd = next((u for u in pypi(pkg, ver).get("urls", []) if u.get("packagetype") == "sdist"), None)
            if (pkg.lower(), ver) in SOURCES:
                url = SOURCES[(pkg.lower(), ver)]
                name, sha = f"SOURCE-{pkg}-{ver}.tar.gz", None
            elif sd and pkg.lower() not in BUNDLES_COPYLEFT:
                url, name, sha = sd["url"], sd["filename"], sd["digests"]["sha256"]
            else:
                pending[f"{pkg}=={ver}"] = BUNDLES_COPYLEFT.get(pkg.lower(), "copyleft") + \
                    ": add the exact upstream source of this version to SOURCES in build_mirror.py"
                say(f"SOURCE NEEDED: {pkg} {ver} ({pending[f'{pkg}=={ver}']})")
                continue
            got = download(url, out / name, sha)
            add(name, "source", (out / name).stat().st_size, got, None, package=pkg, version=ver, upstream=url)
            say(f"source of {pkg} {ver} (copyleft): {name}")
        if tools:
            for t in json.loads((Path(__file__).with_name("tools.json")).read_text(encoding="utf-8")).get("tools", []):
                for kind, url, name in (("tool", t["url"], t["name"]), ("source", t.get("source_url"), t.get("source_name"))):
                    if url:
                        got = download(url, out / name, t.get("sha256") if kind == "tool" else None)
                        add(name, kind, (out / name).stat().st_size, got, None, package=t["id"], version=t["version"],
                            licence=t["licence"], upstream=url)

    lk = {"schema": lock.SCHEMA, "tag": tag, "python": pyver, "uv": envs.UV_VERSION, "platforms": resolve,
          "built": time.strftime("%Y-%m-%d"), "files": sorted(files.values(), key=lambda f: (f["kind"], f["name"])),
          "modules": modules, "runtime": runtime, "missing": missing, "sources_pending": pending,
          "licence_review": sorted({f"{f['package']}=={f['version']}" for f in files.values() if f["kind"] == "wheel"
                                    and REVIEW.match(str(f.get("licence")))})}
    for f in lk["files"]:
        f["platforms"].sort()
        f.pop("upstream", None)
    bad = lock.validate(lk)
    if bad:
        raise SystemExit("The lock is not valid:\n  " + "\n  ".join(bad))
    return lk


def check(out: Path, lk: dict, platforms: list[str]) -> tuple[int, list[str]]:
    """Every staged file of these platforms (and every licence and source) is there with the pinned hash."""
    problems, total = [], 0
    for f in lk["files"]:
        wanted = f["kind"] in ("licence", "source") or set(f["platforms"]) & set(platforms)
        if not wanted:
            continue
        p = out / f["name"]
        if not mirror.verified(p, f):
            problems.append(f"{f['name']}: " + ("missing" if not p.exists() else "size or SHA-256 differs"))
        else:
            total += f["size"]
    return total, problems


def sizes(lk: dict) -> dict:
    """Bytes per platform: its own files plus the licences and sources every platform shares."""
    shared = sum(f["size"] for f in lk["files"] if f["kind"] in ("licence", "source"))
    return {p: sum(f["size"] for f in lk["files"] if p in f["platforms"]) + shared for p in lk["platforms"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=str(ROOT / ".dev" / "modules-mirror"), help="the staging folder")
    ap.add_argument("--resolve", default="all", help="platforms to put in the lock (comma list or all)")
    ap.add_argument("--download", default=lock.platform_key(), help="platforms whose files to download (or all)")
    ap.add_argument("--tag", default=TAG)
    ap.add_argument("--lock", default=str(lock.LOCK_FILE), help="where to write the lock")
    ap.add_argument("--tools", action="store_true", help="also the program installers in tools.json")
    ap.add_argument("--check", action="store_true", help="only check the staging folder against the lock")
    a = ap.parse_args(argv)
    out = Path(a.out).expanduser().resolve()
    pick = (lambda s: list(lock.PLATFORMS) if s == "all" else [p.strip() for p in s.split(",") if p.strip()])
    resolve, fetch = pick(a.resolve), pick(a.download)
    for p in resolve + fetch:
        if p not in TARGETS:
            ap.error(f"unknown platform {p}; one of {', '.join(TARGETS)}")
    if a.check:
        lk = json.loads(Path(a.lock).read_text(encoding="utf-8"))
    else:
        lk = build(out, resolve, fetch, a.tag, a.tools)
        text = json.dumps(lk, indent=1, sort_keys=False) + "\n"
        Path(a.lock).write_text(text, encoding="utf-8")
        (out / "lock.json").write_text(text, encoding="utf-8")
        (out / "SHA256SUMS").write_text("".join(f"{f['sha256']}  {f['name']}\n" for f in lk["files"]
                                                if (out / f["name"]).exists()), encoding="utf-8")
        say(f"wrote {a.lock}")
    total, problems = check(out, lk, fetch)
    for p in problems:
        say("  " + p)
    say(f"staged for {', '.join(fetch)}: {total / 1e6:.1f} MB checked" + (f", {len(problems)} problems" if problems else ", all hashes match"))
    for p, n in sizes(lk).items():
        say(f"  mirror for {p}: {n / 1e6:.1f} MB")
    for k, why in lk.get("sources_pending", {}).items():
        say(f"  source still needed before publishing: {k} ({why})")
    if lk.get("licence_review"):
        say(f"  licence to review before publishing ({len(lk['licence_review'])}, none stated or not downloaded here): "
            + ", ".join(lk["licence_review"]))
    for mid, per in lk.get("missing", {}).items():
        for p, why in per.items():
            say(f"  not offered: {mid} on {p}: {why}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
