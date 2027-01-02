"""The compatibility watch (.github/workflows/compat-watch.yml): every program in the lock against what upstream has
published since, installed with Form Studio's own installer and run through its adapters, per platform and per
supported Form Studio version.

    python scripts/compat/watch.py apps --out apps.json                 the Form Studio versions to test against
    python scripts/compat/watch.py plan --out plan.json [--include-pinned] [--only ID,ID]
    python scripts/compat/watch.py test --plan plan.json --platform macos-arm64 --apps apps.json --out DIR
    python scripts/compat/watch.py merge --in DIR --prev compat.json --apps apps.json --plan plan.json --out compat.json
    python scripts/compat/watch.py publish --file compat.json [--repo R] [--branch compat] [--yes]
    python scripts/compat/watch.py retire --file compat.json --app 1.1.0 [--app 1.2.0] --reason TEXT
        re-key the verdicts of a deleted release so a later release of the same number never inherits them
    python scripts/compat/watch.py promote --compat compat.json --plan plan.json --out promote.json
    python scripts/compat/watch.py bump --promote promote.json [--tools scripts/modules/tools.json]
    python scripts/compat/watch.py issues --in DIR --out issues.json
    python scripts/compat/watch.py mirror-tags [--locks-from-tags]       every released lock's mirror assets resolve
    python scripts/compat/watch.py mirror-integrity --out result.json [--per-tag 3] [--max-mb 300] [--seed S]
        the weekly check (mirror-integrity.yml): the same, plus a random sample of every tag's files downloaded and
        checked against their SHA-256, every tag's lock.json against the index, and the index and compat URLs

Supported Form Studio versions (docs/RELEASING.md): dev, the latest stable release and the one before it. `test`
checks each one's tag out beside the dev checkout (git worktree) and runs scripts/compat/smoke.py with that tree first
on PYTHONPATH, so the verdict is about that version's adapters. The installer is always the dev checkout's
(form/modules/apps.py): it is what puts the program in place.

Never a pass that did not run: a platform upstream publishes no file for, a download that failed, a release whose
adapters lack the call, all stay "untested" with the reason.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import upstream  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts" / "modules"))
import complete_source  # noqa: E402

MIRROR_REPO = "kaizensx/form-studio-modules"
COMPAT_BRANCH = "compat"
HISTORY_MAX = 4000
APP_PROGRAMS_SKIP = ("helper.7zip",)            # the unpacking tool is exercised by the Windows installs it unpacks


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _lock(path: Path | None = None) -> dict:
    return json.loads((path or ROOT / "form" / "modules" / "lock.json").read_text(encoding="utf-8"))


def _git(*a, cwd: Path = ROOT, check: bool = True) -> str:
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=check).stdout.strip()


# ---- the Form Studio versions -------------------------------------------------------------------------------------

def stable_tags(tags: list[str]) -> list[str]:
    """Release tags without a pre-release suffix, newest first (v1.1.0, v1.0.0; never v1.1.0-preview.1)."""
    out = [t for t in tags if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
    return sorted(out, key=upstream.vtuple, reverse=True)


def supported_apps(tags: list[str], dev_version: str, dev_commit: str = "") -> list[dict]:
    """dev, the latest stable and the previous stable: what the watch tests and the app reads verdicts for."""
    st = stable_tags(tags)
    out = [{"version": "dev", "ref": "dev", "channel": "dev", "form_studio": dev_version, "commit": dev_commit}]
    for i, t in enumerate(st[:2]):
        out.append({"version": t[1:], "ref": t, "channel": "stable" if i == 0 else "previous_stable",
                    "form_studio": t[1:], "commit": ""})
    return out


def cmd_apps(a) -> int:
    tags = _git("tag", "-l", "v*").split()
    sys.path.insert(0, str(ROOT))
    import form
    apps = supported_apps(tags, form.__version__, _git("rev-parse", "HEAD", check=False))
    for x in apps[1:]:
        x["commit"] = _git("rev-list", "-n", "1", x["ref"], check=False)
    Path(a.out).write_text(json.dumps(apps, indent=1), encoding="utf-8")
    print(json.dumps(apps))
    return 0


# ---- what to test -------------------------------------------------------------------------------------------------

def plan(lock: dict, tools: dict, include_pinned: bool = False, only: set | None = None, limit: int = 2,
         cand_fn=None) -> dict:
    """{"generated", "programs": {id: {"pinned", "latest", "candidates": [...], "error"}}, "jobs": [...]} where each
    job is one program version on one platform: {"program", "version", "platform", "url", "name", "sha256",
    "sha256_from", "format", "exe", "keep", "pinned": bool} or with "no_build": the reason."""
    cand_fn = cand_fn or upstream.candidates
    out = {"generated": _now(), "programs": {}, "jobs": []}
    for p in tools["programs"]:
        aid = p["id"]
        if aid in APP_PROGRAMS_SKIP or (only and aid not in only) or aid not in (lock.get("apps") or {}):
            continue
        rec = {"pinned": p["version"], "latest": p["version"], "candidates": [], "error": ""}
        try:
            cands = cand_fn(p, limit)
        except upstream.UpstreamError as e:
            cands, rec["error"] = [], str(e)
        if include_pinned:
            files = {plat: {"url": pe["url"], "name": pe.get("name") or pe["url"].rsplit("/", 1)[1],
                            "sha256": pe.get("sha256", ""), "sha256_from": "tools.json" if pe.get("sha256") else "",
                            **{k: pe[k] for k in ("format", "exe", "keep") if k in pe}}
                     for plat, pe in upstream.platforms(p).items()}
            cands = [*cands, {"version": p["version"], "tag": "", "files": files, "no_build": [], "pinned": True}]
        for c in cands:
            rec["candidates"].append({k: c.get(k) for k in ("version", "tag", "date", "url")})
            if not c.get("pinned") and upstream.newer(c["version"], rec["latest"]):
                rec["latest"] = c["version"]
            for plat, f in c["files"].items():
                out["jobs"].append({"program": aid, "version": c["version"], "platform": plat,
                                    "pinned": bool(c.get("pinned")), **f})
            for plat in c.get("no_build", []):
                out["jobs"].append({"program": aid, "version": c["version"], "platform": plat,
                                    "pinned": bool(c.get("pinned")),
                                    "no_build": "upstream publishes no file for this platform in this release"})
        out["programs"][aid] = rec
    return out


def cmd_plan(a) -> int:
    only = set(a.only.split(",")) if a.only else None
    p = plan(_lock(), upstream.tools(), a.include_pinned, only)
    Path(a.out).write_text(json.dumps(p, indent=1), encoding="utf-8")
    plats = sorted({j["platform"] for j in p["jobs"] if not j.get("no_build")} - {"all"})
    if any(j["platform"] == "all" for j in p["jobs"]):          # a jar runs on every runner
        plats = sorted(set(plats) | {"linux-x86_64", "macos-arm64", "windows-x86_64"})
    print(json.dumps({"jobs": len(p["jobs"]), "platforms": plats}))
    if a.github_output and os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"platforms={json.dumps(plats)}\n")
    return 0


# ---- running one platform -----------------------------------------------------------------------------------------

def download(job: dict, dest: Path) -> tuple[Path, str]:
    """The upstream file, checked against its published SHA-256 when there is one. Returns (path, its SHA-256)."""
    dest.mkdir(parents=True, exist_ok=True)
    f = dest / job["name"]
    if not f.is_file():
        req = urllib.request.Request(job["url"], headers={"User-Agent": "form-studio-compat-watch"})
        part = f.with_name(f.name + ".part")
        with urllib.request.urlopen(req, timeout=120) as r, open(part, "wb") as w:    # noqa: S310 (upstream https)
            shutil.copyfileobj(r, w, 1 << 20)
        part.replace(f)
    h = hashlib.sha256()
    with open(f, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    sha = h.hexdigest()
    if job.get("sha256") and job["sha256"].lower() != sha:
        f.unlink(missing_ok=True)
        raise RuntimeError(f"{job['name']}: SHA-256 {sha} is not the published {job['sha256']}")
    return f, sha


def trial_lock(lock: dict, job: dict, path: Path, sha: str) -> dict:
    """The lock with this one program at the version under test (its file served from the download folder)."""
    lk = json.loads(json.dumps(lock))
    a = lk["apps"][job["program"]]
    a["version"] = job["version"]
    entry = {"file": job["name"], "format": job["format"], "exe": job["exe"], "with": []}
    if job.get("keep"):
        entry["keep"] = job["keep"]
    a["platforms"] = {job["platform"]: entry}
    lk["files"] = [f for f in lk["files"] if f["name"] != job["name"]]
    lk["files"].append({"name": job["name"], "kind": "program", "url": "file-under-test/" + job["name"],
                        "size": path.stat().st_size, "sha256": sha, "platforms": [job["platform"]], "modules": [],
                        "package": job["program"], "version": job["version"], "licence": a.get("licence", ""),
                        "upstream": job["url"]})
    return lk


def upstream_platform() -> str:
    sys.path.insert(0, str(ROOT))
    from form.modules import lock as _l
    return _l.platform_key()


class _IO:
    def __init__(self, log):
        self.log = log

    def say(self, t):
        self.log.append(str(t))

    def cancelled(self):
        return False

    def progress(self, *_a):
        pass


def install_trial(job: dict, lock: dict, work: Path) -> dict:
    """Download the version under test, install it (and what it needs, at the pinned version) with Form Studio's own
    installer into a temporary modules folder. Returns {"exe", "java", "jar", "sha256", "log"}."""
    dl = work / "dl"
    path, sha = download(job, dl)
    sys.path.insert(0, str(ROOT))
    from form.modules import apps, mirror
    lk = trial_lock(lock, job, path, sha)
    by = {f["name"]: f for f in lk["files"]}
    needs = list(lk["apps"][job["program"]].get("needs", []))
    if job["program"] == "runtime.java":
        needs = ["freerouting"]
    if job.get("format") in ("7z", "nsis"):          # Windows archives open with the pinned 7-Zip
        needs.append("helper.7zip")
    plat = job["platform"] if job["platform"] != "all" else upstream_platform()
    for need in list(needs):                          # what they need in turn (Freerouting: the Java runtime)
        needs += [x for x in lk["apps"][need].get("needs", []) if x not in needs and x != job["program"]]
    for need in needs:                                # pinned files from the real mirror, into the same folder
        pe = lk["apps"][need]["platforms"].get(plat) or lk["apps"][need]["platforms"].get("all")
        for n in [pe["file"], *pe.get("with", [])]:
            mirror.fetch(by[n], dl, lk["tag"], None, lk)
    lp = work / "lock.json"
    lp.write_text(json.dumps(lk), encoding="utf-8")
    env_keep = {k: os.environ.get(k) for k in ("FORM_MODULES_LOCK", "FORM_MODULES_MIRROR", "FORM_MODULES_DIR")}
    os.environ.update({"FORM_MODULES_LOCK": str(lp), "FORM_MODULES_MIRROR": dl.resolve().as_uri() + "/",
                       "FORM_MODULES_DIR": str(work / "modules")})
    log: list[str] = []
    try:
        cfg = {"data": {"dir": str(work / "data")}}
        apps.install(job["program"], cfg, _IO(log))
        for need in needs:
            if not apps.installed(need, cfg):
                apps.install(need, cfg, _IO(log))
        exe = apps.installed(job["program"], cfg)["exe"]
        java = apps.java(cfg)
        jar = (apps.installed("freerouting", cfg) or {}).get("exe") if job["program"] == "runtime.java" else ""
    finally:
        for k, v in env_keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return {"exe": exe, "java": java or "", "jar": jar or "", "sha256": sha, "log": log[-40:], "lock": str(lp),
            "modules": str(work / "modules")}


def app_tree(app: dict, base: Path) -> Path:
    """The Form Studio tree whose adapters are tested: the dev checkout, or the release tag checked out beside it."""
    if app["ref"] == "dev":
        return ROOT
    d = base / f"app-{app['ref']}"
    if not d.exists():
        _git("worktree", "add", "--detach", str(d), app["ref"])
    return d


def run_smoke(job: dict, inst: dict, tree: Path, out: Path, python: str) -> dict:
    env = {**os.environ, "PYTHONPATH": str(tree), "FORM_TREE": str(tree), "FORM_NO_UPDATE_CHECK": "1",
           "FORM_DATA": tempfile.mkdtemp(prefix="watch-data-")}
    if tree == ROOT:                                  # the dev tree's adapters find the trial install as pinned
        env.update({"FORM_MODULES_LOCK": inst["lock"], "FORM_MODULES_DIR": inst["modules"]})
    else:
        for k in ("FORM_MODULES_LOCK", "FORM_MODULES_DIR", "FORM_MODULES_MIRROR"):
            env.pop(k, None)
    cmd = [python, str(HERE / "smoke.py"), "--program", job["program"], "--exe", inst["exe"], "--out", str(out),
           "--version", job["version"]]
    if inst.get("java"):
        cmd += ["--java", inst["java"]]
    if inst.get("jar"):
        cmd += ["--jar", inst["jar"]]
    try:
        subprocess.run(cmd, cwd=str(tree), env=env, timeout=3600, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return {"verdict": "not_working", "step": "smoke", "message": "the smoke test did not finish within an hour"}
    try:
        return json.loads(out.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"verdict": "untested", "step": "harness", "message": "the smoke test wrote no result"}


def fragment(job: dict, app: dict, res: dict, extra: dict | None = None, platform: str = "") -> dict:
    return {"program": job["program"], "version": job["version"],
            "platform": platform if job["platform"] == "all" and platform else job["platform"], "app": app["version"],
            "app_ref": app["ref"], "adapters": app.get("commit", ""), "verdict": res.get("verdict", "untested"),
            "date": _now(), "step": res.get("step", ""), "message": res.get("message", ""),
            "checks": res.get("checks", []), "pinned": bool(job.get("pinned")), "url": job.get("url", ""),
            "runner": os.environ.get("RUNNER_OS", "") + "/" + os.environ.get("RUNNER_ARCH", ""),
            **({"build_commit": res["build_commit"]} if res.get("build_commit") else {}), **(extra or {})}


def cmd_test(a) -> int:
    p = json.loads(Path(a.plan).read_text(encoding="utf-8"))
    apps = json.loads(Path(a.apps).read_text(encoding="utf-8"))
    if a.app:
        apps = [x for x in apps if x["version"] in a.app.split(",")]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base = Path(a.work or tempfile.mkdtemp(prefix="watch-"))
    lock = _lock()
    n = 0
    for job in [j for j in p["jobs"] if j["platform"] in (a.platform, "all")]:
        tag = f"{job['program']}-{re.sub(r'[^A-Za-z0-9._-]', '_', job['version'])}-{a.platform}"
        if job.get("no_build"):
            for app in apps:
                fr = fragment(job, app, {"verdict": "untested", "step": "no build", "message": job["no_build"]},
                              platform=a.platform)
                (out / f"{tag}-{app['version']}.json").write_text(json.dumps(fr, indent=1), encoding="utf-8")
            continue
        work = base / tag
        try:
            inst = install_trial(job, lock, work)
            extra = {"sha256": inst["sha256"], "sha256_from": job.get("sha256_from") or "computed by the watch"}
            failed = None
        except Exception as e:                       # noqa: BLE001 (a download or unpack that failed is the finding)
            msg = f"{type(e).__name__}: {e}"[:400]
            step = "download" if "SHA-256" in msg or "urlopen" in msg or "HTTP" in msg else "install"
            failed = {"verdict": "untested" if step == "download" else "not_working", "step": step, "message": msg}
            extra = {}
        for app in apps:
            if failed:
                res = failed
            else:
                tree = app_tree(app, base)
                # the smoke test runs in the release's own tree, so a relative interpreter path (".venv/bin/python")
                # is made absolute first, or it names a file that is not there
                py = a.python or sys.executable
                if os.sep in py or "/" in py:
                    py = os.path.abspath(py)
                res = run_smoke(job, inst, tree, work / f"smoke-{app['version']}.json", py)
            fr = fragment(job, app, res, extra, platform=a.platform)
            (out / f"{tag}-{app['version']}.json").write_text(json.dumps(fr, indent=1), encoding="utf-8")
            print(json.dumps({k: fr[k] for k in ("program", "version", "platform", "app", "verdict", "step", "message")}))
            n += 1
        if not a.keep:
            shutil.rmtree(work, ignore_errors=True)
    if not a.keep:                                    # the release trees checked out beside the checkout
        for app in apps:
            d = base / f"app-{app['ref']}"
            if app["ref"] != "dev" and d.exists():
                _git("worktree", "remove", "--force", str(d), check=False)
    print(f"{n} results in {out}")
    return 0


# ---- merging into compat.json -------------------------------------------------------------------------------------

LABELS = {"kicad": "Board module", "freerouting": "Routing module", "runtime.java": "Routing module's Java runtime",
          "blender": "Render module", "freecad": "CAD exchange module", "openscad": "Script CAD module"}


def label(aid: str) -> str:
    """A program by its module name (the site and the app never name the project). Slicers by printer brand."""
    if aid in LABELS:
        return LABELS[aid]
    sys.path.insert(0, str(ROOT))
    from form.modules import registry
    m = registry.get(aid)
    if m and aid.startswith("slicer."):
        return m.label.replace("Slicing module", "Slicing")
    return m.label if m else aid


def last_good(entries: list[dict], program: str, platform: str, app: str) -> str:
    vs = [e["version"] for e in entries if e.get("program") == program and e["platform"] == platform and e["app"] == app
          and e["verdict"] == "works"]
    return max(vs, key=upstream.vtuple) if vs else ""


def merge(frags: list[dict], prev: dict | None, apps: list[dict], plan_: dict | None, pinned: dict) -> dict:
    """The new compat.json: the previous list, this run's results replacing the same (program, version, platform,
    Form Studio version), last_good worked out again, the history extended. Unknown fields of the previous list are
    kept as they were (a newer writer's fields survive an older one's run)."""
    doc = dict(prev or {})
    doc["schema"] = max(1, int(doc.get("schema", 1) or 1))
    doc["generated"] = _now()
    doc["run_url"] = (f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{os.environ['GITHUB_REPOSITORY']}"
                      f"/actions/runs/{os.environ['GITHUB_RUN_ID']}") if os.environ.get("GITHUB_RUN_ID") else ""
    keyed = ("program", "version", "platform", "app")
    prev_entries = doc.get("entries") or []
    other = [e for e in prev_entries if not (isinstance(e, dict) and all(isinstance(e.get(k), str) for k in keyed))]
    by = {tuple(e[k] for k in keyed): e for e in prev_entries if e not in other}
    hist = list(doc.get("history") or [])
    for f in sorted(frags, key=lambda f: f.get("date", "")):
        key = (f["program"], f["version"], f["platform"], f["app"])
        old = by.get(key, {})
        e = {**old, **{k: f.get(k, "") for k in ("program", "version", "platform", "app", "verdict", "date", "step",
                                                    "message", "adapters")}}
        if f.get("sha256"):
            e["sha256"] = f["sha256"]
        if f.get("build_commit"):                  # the commit the program says it was built from
            e["build_commit"] = f["build_commit"]
        by[key] = e
        hist.append({k: f.get(k, "") for k in ("date", "program", "version", "platform", "app", "verdict", "step")})
    entries = sorted(by.values(), key=lambda e: (e["program"], e["platform"], e["app"], upstream.vtuple(e["version"])))
    for e in entries:
        e["last_good"] = last_good(entries, e["program"], e["platform"], e["app"])
    doc["entries"] = entries + other              # what this writer cannot key stays as a newer writer left it
    doc["history"] = hist[-HISTORY_MAX:]
    dev = next((x for x in apps if x["version"] == "dev"), {})
    st = [x["version"] for x in apps if x["channel"] in ("stable", "previous_stable")]
    doc["form_studio"] = {**(doc.get("form_studio") or {}), "dev": dev.get("form_studio", ""),
                          "stable": st[0] if st else "", "previous_stable": st[1] if len(st) > 1 else ""}
    doc["apps"] = [{k: x.get(k, "") for k in ("version", "ref", "commit", "channel", "form_studio")} for x in apps]
    progs = dict(doc.get("programs") or {})
    for aid, rec in ((plan_ or {}).get("programs") or {}).items():
        cur = dict(progs.get(aid) or {})
        cur["label"] = label(aid)
        cur["latest"] = rec.get("latest", cur.get("latest", ""))
        cur["checked"] = (plan_ or {}).get("generated", "")
        if rec.get("error"):
            cur["upstream_error"] = rec["error"]
        else:
            cur.pop("upstream_error", None)
        progs[aid] = cur
    for aid, per in pinned.items():
        cur = dict(progs.get(aid) or {"label": label(aid)})
        cur["pinned"] = {**(cur.get("pinned") or {}), **per}
        cur.setdefault("label", label(aid))
        progs[aid] = cur
    doc["programs"] = progs
    return doc


def pinned_versions(apps: list[dict]) -> dict:
    """{program: {Form Studio version: pinned program version}} from each supported version's lock."""
    out: dict[str, dict] = {}
    for app in apps:
        if app["ref"] == "dev":
            text = (ROOT / "form" / "modules" / "lock.json").read_text(encoding="utf-8")
        else:
            try:
                text = _git("show", f"{app['ref']}:form/modules/lock.json")
            except subprocess.CalledProcessError:
                continue                              # that release has no lock: it installs programs its own way
        try:
            lk = json.loads(text)
        except ValueError:
            continue
        for aid, a in (lk.get("apps") or {}).items():
            if a.get("kind", "app") == "helper":
                continue
            out.setdefault(aid, {})[app["version"]] = a.get("version", "")
    return out


def cmd_merge(a) -> int:
    frags = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(a.inp).rglob("*.json"))]
    prev = json.loads(Path(a.prev).read_text(encoding="utf-8")) if a.prev and Path(a.prev).is_file() else None
    apps = json.loads(Path(a.apps).read_text(encoding="utf-8"))
    plan_ = json.loads(Path(a.plan).read_text(encoding="utf-8")) if a.plan and Path(a.plan).is_file() else None
    doc = merge(frags, prev, apps, plan_, pinned_versions(apps))
    body = json.dumps(doc, indent=1, sort_keys=False).encode("utf-8") + b"\n"
    Path(a.out).write_bytes(body)
    Path(a.out + ".sha256").write_text(hashlib.sha256(body).hexdigest() + "  compat.json\n", encoding="ascii")
    sign_file(Path(a.out))
    print(f"{len(frags)} results merged; {len(doc['entries'])} entries")
    return 0


def sign_file(path: Path) -> bool:
    """compat.json.sig when COMPAT_SIGNING_KEY (an Ed25519 seed, hex) is set. The key is never printed or written."""
    seed = os.environ.get("COMPAT_SIGNING_KEY", "").strip()
    sig = path.with_name(path.name + ".sig")
    if not seed:
        sig.unlink(missing_ok=True)
        return False
    sys.path.insert(0, str(ROOT))
    from form.modules import ed25519
    try:
        s = ed25519.sign(bytes.fromhex(seed), path.read_bytes())
    except ValueError:
        print("COMPAT_SIGNING_KEY is set but is not a 32-byte hex seed; the list is published unsigned.")
        sig.unlink(missing_ok=True)
        return False
    sig.write_text(s.hex() + "\n", encoding="ascii")
    return True


# ---- a deleted release's verdicts --------------------------------------------------------------------------------

RETIRED_PREFIX = "retired-"


def retire(doc: dict, versions: list[str], reason: str, when: str | None = None) -> tuple[dict, dict]:
    """The list with every verdict, history line and pinned version filed under these Form Studio versions re-keyed
    to "retired-<version>", which no Form Studio, no gate and no watch run ever looks up (they key by a plain X.Y.Z or
    "dev"). Nothing is deleted and no field is renamed or removed (the schema only gains fields): the entries keep
    every field, and a new top-level "retired" list says which version went when and why. Used when a release is
    deleted, so a later release of the same number starts with no verdicts of its own (the 1.0.0 launch, plan D6b)."""
    doc = json.loads(json.dumps(doc))
    vs = [v for v in dict.fromkeys(versions) if re.fullmatch(r"\d+\.\d+\.\d+", v or "")]
    if len(vs) != len(set(versions)):
        raise ValueError("retire takes plain release numbers X.Y.Z (never dev)")
    keyed = {v: RETIRED_PREFIX + v for v in vs}
    per = {v: {"entries": 0, "history": 0, "pinned": 0} for v in vs}
    for part in ("entries", "history"):
        for e in doc.get(part) or []:
            if isinstance(e, dict) and e.get("app") in keyed:
                per[e["app"]][part] += 1
                e["app"] = keyed[e["app"]]
    for p in (doc.get("programs") or {}).values():
        pin = p.get("pinned") if isinstance(p, dict) else None
        if isinstance(pin, dict):
            for v in [v for v in pin if v in keyed]:
                pin[keyed[v]] = pin.pop(v)
                per[v]["pinned"] += 1
    when = when or _now()
    done = {r.get("app") for r in doc.get("retired") or [] if isinstance(r, dict)}
    doc["retired"] = list(doc.get("retired") or []) + [
        {"app": v, "as": keyed[v], "date": when, "reason": reason, **per[v]} for v in vs if v not in done]
    moved = {k: sum(c[k] for c in per.values()) for k in ("entries", "history", "pinned")}
    return doc, moved


def cmd_retire(a) -> int:
    path = Path(a.file)
    doc, moved = retire(json.loads(path.read_text(encoding="utf-8")), a.app, a.reason)
    out = Path(a.out or a.file)
    body = json.dumps(doc, indent=1, sort_keys=False).encode("utf-8") + b"\n"
    out.write_bytes(body)
    Path(str(out) + ".sha256").write_text(hashlib.sha256(body).hexdigest() + "  compat.json\n", encoding="ascii")
    sign_file(out)
    print(f"re-keyed {', '.join(a.app)}: {moved['entries']} entries, {moved['history']} history lines, "
          f"{moved['pinned']} pinned versions; publish it with: watch.py publish --file {out} --yes")
    return 0


# ---- publishing (the compat branch of the mirror repository) ------------------------------------------------------

def cmd_publish(a) -> int:
    """compat.json, its .sha256 and .sig as files on the mirror repo's `compat` branch (one commit per run, so the
    URL never changes and every earlier list stays in the branch's history). Releases are never touched."""
    import base64
    files = [Path(a.file), Path(a.file + ".sha256")]
    if Path(a.file + ".sig").is_file():
        files.append(Path(a.file + ".sig"))
    if not a.yes:
        print("dry run: would commit " + ", ".join(f.name for f in files) + f" to {a.repo}@{a.branch}")
        return 0

    def gh(*args, missing_ok=False):
        r = subprocess.run(["gh", "api", *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", check=False)
        if r.returncode == 0:
            return r
        # Never echo arbitrary stderr, request bodies or credentials in a public job.
        status = re.search(r"\(HTTP (\d{3})\)", r.stderr)
        code = status.group(1) if status else None
        if missing_ok and code == "404":
            return None
        hint = {"401": "check FORM_OPS_TOKEN credentials",
                "403": "check mirror permissions and rate limits",
                "404": "check repository name and access"}.get(code, "check GitHub API and network access")
        reason = f"HTTP {code}" if code else f"gh exit {r.returncode}"
        raise RuntimeError(f"GitHub API {args[0]} failed ({reason}): {hint}")

    # Check the repository first, with the same credential we use to publish.
    repo = json.loads(gh(f"repos/{a.repo}").stdout)
    r = gh(f"repos/{a.repo}/branches/{a.branch}", missing_ok=True)
    if r is None:
        head = repo["default_branch"]
        sha = json.loads(gh(f"repos/{a.repo}/git/ref/heads/{head}").stdout)["object"]["sha"]
        gh(f"repos/{a.repo}/git/refs", "-X", "POST", "-f", f"ref=refs/heads/{a.branch}", "-f", f"sha={sha}")
    for f in files:
        name = "compat.json" + f.name[len(Path(a.file).name):]
        cur = gh(f"repos/{a.repo}/contents/{name}?ref={a.branch}", missing_ok=True)
        body = {"message": f"Compatibility list {_now()[:10]}", "branch": a.branch,
                "content": base64.b64encode(f.read_bytes()).decode()}
        if cur is not None:
            body["sha"] = json.loads(cur.stdout)["sha"]
        # the body goes in a file (--input), never on the command line: one argument holds at most 128 KB on Linux
        # (MAX_ARG_STRLEN), and the list is larger than that ("Argument list too long: 'gh'")
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
            json.dump(body, tf)
        try:
            gh(f"repos/{a.repo}/contents/{name}", "-X", "PUT", "--input", tf.name)
        finally:
            os.unlink(tf.name)
        print(f"published {name}")
    return 0


# ---- promoting a version that passed ------------------------------------------------------------------------------

def promotable(doc: dict, plan_: dict, lock: dict) -> list[dict]:
    """The newest candidate of each program that works with dev on every platform the lock pins it for. Only those
    move the lock: the rule is "the newest version that passes our real tests"."""
    out = []
    ent = doc.get("entries") or []
    for aid, rec in (plan_.get("programs") or {}).items():
        need = set(((lock.get("apps") or {}).get(aid) or {}).get("platforms") or {})
        if "all" in need:
            need = {"linux-x86_64", "macos-arm64", "windows-x86_64"} & {e["platform"] for e in ent if e["program"] == aid}
        for c in sorted(rec.get("candidates") or [], key=lambda c: upstream.vtuple(c["version"]), reverse=True):
            if not upstream.newer(c["version"], rec.get("pinned", "")):
                continue
            ok = {e["platform"] for e in ent if e["program"] == aid and e["app"] == "dev"
                  and e["verdict"] == "works" and upstream.vtuple(e["version"]) == upstream.vtuple(c["version"])}
            if need and need <= ok:
                jobs = [j for j in plan_["jobs"] if j["program"] == aid and j["version"] == c["version"]
                        and not j.get("no_build")]
                shas = {e["platform"]: e.get("sha256", "") for e in ent if e["program"] == aid
                        and upstream.vtuple(e["version"]) == upstream.vtuple(c["version"]) and e["app"] == "dev"}
                commits = {e["platform"]: e["build_commit"] for e in ent if e["program"] == aid and e.get("build_commit")
                           and upstream.vtuple(e["version"]) == upstream.vtuple(c["version"]) and e["app"] == "dev"}
                out.append({"program": aid, "from": rec["pinned"], "to": c["version"], "platforms": sorted(ok),
                            "files": {j["platform"]: {**{k: j[k] for k in ("url", "name", "format", "exe") if k in j},
                                                      "sha256": j.get("sha256") or shas.get(j["platform"], "")}
                                      for j in jobs},
                            **({"commits": {x: commits[x] for x in sorted(ok) if x in commits}} if commits else {})})
                break
    return out


def cmd_promote(a) -> int:
    doc = json.loads(Path(a.compat).read_text(encoding="utf-8"))
    plan_ = json.loads(Path(a.plan).read_text(encoding="utf-8"))
    pr = promotable(doc, plan_, _lock())
    Path(a.out).write_text(json.dumps(pr, indent=1), encoding="utf-8")
    print(json.dumps([{k: x[k] for k in ("program", "from", "to")} for x in pr]))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"count={len(pr)}\n")
    return 0


COMMIT_SOURCE = re.compile(r"^https://github\.com/([^/]+)/([^/]+)/archive/([0-9a-f]{40})\.(tar\.gz|zip)$")


class SourceUnresolved(RuntimeError):
    """A program's source is pinned by commit and the commit of the new version could not be found: the bump of that
    program is refused, never done with the old version's source under a new name (GPL: the matching source)."""


def source_commits(repo: str, version: str, hints: list[str]) -> list[str]:
    """The full commits a new version was built from. `hints` are what the program itself reported per platform (the
    watch's smoke test reads `openscad --info`: "(git edbc49b3)"); without them, upstream's tag for the version
    (`{v}`, `v{v}`, `{repo}-{v}`). Each is looked up on GitHub, so a short or wrong one never reaches the lock."""
    def full(ref: str) -> str:
        try:
            sha = (upstream.get_json(f"https://api.github.com/repos/{repo}/commits/{urllib.parse.quote(ref, safe='/')}")
                   or {}).get("sha", "")
        except upstream.UpstreamError:
            return ""
        return sha if re.fullmatch(r"[0-9a-f]{40}", sha or "") else ""
    out: list[str] = []
    if hints:
        for h in hints:
            sha = full(h)
            if not sha or not sha.startswith(h.lower()):
                raise SourceUnresolved(f"{repo}: the commit {h} the program reported for {version} is not on GitHub")
            if sha not in out:
                out.append(sha)
        return out
    name = repo.split("/", 1)[1]
    for tag in (version, f"v{version}", f"{name}-{version}"):
        sha = full(f"refs/tags/{tag}")
        if sha:
            return [sha]
    raise SourceUnresolved(f"{repo}: no commit for version {version} (no tag {version}, v{version} or "
                           f"{name}-{version}, and the program reported none)")


def source_sha256(url: str) -> str:
    """The SHA-256 of a source archive, downloaded (streamed) now."""
    h = hashlib.sha256()
    req = urllib.request.Request(url, headers={"User-Agent": upstream.UA["User-Agent"]})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:          # noqa: S310 (github.com archive URLs)
            for chunk in iter(lambda: r.read(1 << 20), b""):
                h.update(chunk)
    except (urllib.error.URLError, OSError) as e:
        raise SourceUnresolved(f"{url}: {getattr(e, 'reason', e)}") from None
    return h.hexdigest()


def _commit_name(name: str, old_v: str, new_v: str, old_sha: str, new_sha: str) -> str:
    n = name.replace(old_v, new_v)
    for k in range(len(old_sha), 6, -1):            # the old commit as the name spells it (8 characters as a rule)
        if old_sha[:k] in n:
            return n.replace(old_sha[:k], new_sha[:k])
    stem, dot, ext = n.partition(".tar") if ".tar" in n else n.rpartition(".")
    return f"{stem}-{new_sha[:8]}{dot}{ext}"


def _gitmodules_text(url: str) -> str | None:
    """raw.githubusercontent.com through the watch's one fetcher (tests record it): None when there is no file."""
    try:
        return upstream.get(url).decode("utf-8", "replace")
    except upstream.UpstreamError as e:
        if str(e).endswith("HTTP 404"):
            return None
        raise


def ref_submodules(repo: str, ref: str) -> list[str]:
    return complete_source.submodules_at(repo, ref, fetch=_gitmodules_text)


def _with_complete(s: dict, submodules) -> dict:
    """A source at its new ref, with a `complete` entry when that ref has git submodules: GitHub's archive leaves
    them out, so build_mirror builds and stages the complete source next to it (its SHA-256 is pinned on the first
    build). The old version's complete entry never travels with the new version."""
    s.pop("complete", None)
    gh = complete_source.github_ref(s["url"])
    if gh:
        try:
            paths = submodules(*gh)
        except Exception as e:                       # noqa: BLE001 (any network failure: the source is unknown)
            raise SourceUnresolved(f"{s['url']}: could not read its .gitmodules ({e})") from None
        if paths:
            s["complete"] = {"name": complete_source.complete_name(s["name"])}
    return s


def _bump_sources(p: dict, old: str, new: str, hints: list[str], resolve, sha_of, submodules=None) -> list[dict]:
    """The program's sources at the new version. Tag archives: the version in the name and URL. Commit archives: the
    commit(s) the new version was built from (resolve), each fetched and its SHA-256 recorded (sha_of). Either one
    names a complete source when its new ref has git submodules (submodules)."""
    submodules = submodules or ref_submodules
    out, pinned = [], []
    for s in p.get("sources", []):
        m = COMMIT_SOURCE.match(s["url"])
        if m:
            pinned.append((s, m))
            continue
        s = dict(s)
        for k in ("url", "name"):
            s[k] = s[k].replace(old, new)
        s.pop("sha256", None)
        out.append(_with_complete(s, submodules))
    if pinned:
        s0, m0 = pinned[0]
        repo = f"{m0.group(1)}/{m0.group(2)}"
        for sha in resolve(repo, new, hints):
            url = f"https://github.com/{repo}/archive/{sha}.{m0.group(4)}"
            out.append(_with_complete({"url": url, "name": _commit_name(s0["name"], old, new, m0.group(3), sha),
                                       "sha256": sha_of(url)}, submodules))
    return out


def bump_tools(tools: dict, promo: list[dict], run: str = "", *, resolve=None, sha_of=None,
               refused: list | None = None, submodules=None) -> dict:
    """tools.json with each promoted program at its new version: its files per platform, its source archive.

    A source pinned by commit (github.com/<repo>/archive/<sha>.tar.gz) gets the commit the new version was built from
    and that archive's own SHA-256; when the commit cannot be found the program is refused: left at its old version
    and named in `refused` as (program, reason), or SourceUnresolved raised without a list."""
    resolve = resolve or source_commits
    sha_of = sha_of or source_sha256
    t = json.loads(json.dumps(tools))
    for pr in promo:
        p = upstream.program(pr["program"], t)
        old = p["version"]
        commits = pr.get("commits") or {}
        hints: list[str] = []
        if any(COMMIT_SOURCE.match(s["url"]) for s in p.get("sources", [])) and commits:
            lacking = sorted(x for x in pr.get("platforms", []) if not commits.get(x))
            if lacking:
                why = (f"{pr['program']} {pr['to']}: no commit reported on {', '.join(lacking)}, so the source of "
                       "that build is unknown")
                if refused is None:
                    raise SourceUnresolved(why)
                refused.append((pr["program"], why))
                continue
            hints = list(dict.fromkeys(commits[x] for x in sorted(commits) if commits[x]))
        try:
            sources = _bump_sources(p, old, pr["to"], hints, resolve, sha_of, submodules)
        except SourceUnresolved as e:
            if refused is None:
                raise
            refused.append((pr["program"], f"{pr['program']} {pr['to']}: {e}"))
            continue
        p["version"] = pr["to"]
        for plat, pe in list(p["platforms"].items()):
            if pe.get("same_as"):
                continue
            f = pr["files"].get(plat)
            if not f:
                continue
            was = pe.get("name") or pe["url"].rsplit("/", 1)[1]
            pe["url"] = f["url"]
            if pe.get("name"):
                pe["name"] = f["name"]
            if pe.get("format") in ("jar", "file") and pe.get("exe"):
                # a single-file program is the file itself: its exe names the file of the version it pins
                pe["exe"] = [f["name"] if e == was else e for e in pe["exe"]]
            pe["sha256"] = f.get("sha256", "")
            pe.pop("version", None)
            pe.pop("note", None)                    # it described the file this one replaces
        if "sources" in p:
            p["sources"] = sources
        p["tested"] = (f"the compatibility watch on {_now()[:10]} ({', '.join(pr['platforms'])})"
                       + (f", {run}" if run else ""))
    return t


def next_tag(tag: str) -> str:
    m = re.fullmatch(r"modules-(\d+)\.(\d+)\.(\d+)", tag)
    if not m:
        raise ValueError(f"not a modules tag: {tag}")
    return f"modules-{m.group(1)}.{m.group(2)}.{int(m.group(3)) + 1}"


def cmd_bump(a) -> int:
    pp = Path(a.promote)
    promo = json.loads(pp.read_text(encoding="utf-8"))
    tp = Path(a.tools)
    refused: list = []
    t = bump_tools(json.loads(tp.read_text(encoding="utf-8")), promo, a.run, refused=refused)
    for _aid, why in refused:
        print(f"::error::bump refused: {why}", file=sys.stderr)
    if refused:                                       # the pull request names only what moved
        gone = {x for x, _ in refused}
        promo = [x for x in promo if x["program"] not in gone]
        pp.write_text(json.dumps(promo, indent=1), encoding="utf-8")
    if not promo:
        print("nothing to bump: every promoted program was refused", file=sys.stderr)
        return 1
    tp.write_text(json.dumps(t, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    nt = next_tag(_lock()["tag"])
    print(nt)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"tag={nt}\n")
    return 0


# ---- issues for the failures --------------------------------------------------------------------------------------

def issues(frags: list[dict]) -> list[dict]:
    """One issue per (program, version) that does not work somewhere: its title (searched first, so a failure is
    reported once) and a body with every failing step."""
    out: dict[tuple, dict] = {}
    for f in frags:
        if f["verdict"] != "not_working":
            continue
        k = (f["program"], f["version"])
        i = out.setdefault(k, {"title": f"compat: {f['program']} {f['version']} does not work", "rows": []})
        i["rows"].append(f)
    res = []
    for (aid, ver), i in out.items():
        lines = [f"The compatibility watch installed {aid} {ver} with Form Studio's installer and ran it through the "
                 "adapters. It failed here:", "", "| Platform | Form Studio | Step | Message |", "|---|---|---|---|"]
        for f in i["rows"]:
            lines.append(f"| {f['platform']} | {f['app']} ({f.get('app_ref', '')}) | {f['step']} | "
                         f"{str(f['message']).replace('|', '/')[:300]} |")
        lines += ["", f"Run: {os.environ.get('GITHUB_SERVER_URL', '')}/{os.environ.get('GITHUB_REPOSITORY', '')}"
                      f"/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}" if os.environ.get("GITHUB_RUN_ID") else ""]
        res.append({"title": i["title"], "body": "\n".join(lines), "labels": ["compat-watch"]})
    return res


def cmd_issues(a) -> int:
    frags = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(a.inp).rglob("*.json"))]
    out = issues(frags)
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"{len(out)} issues")
    return 0


# ---- every released lock still resolves ---------------------------------------------------------------------------

def released_locks(include_head: bool = True) -> dict[str, dict]:
    """{where: lock} for every release tag that ships a lock, and this checkout's."""
    out = {}
    for t in _git("tag", "-l", "v*").split():
        try:
            out[t] = json.loads(_git("show", f"{t}:form/modules/lock.json"))
        except (subprocess.CalledProcessError, ValueError):
            continue
    if include_head:
        out["HEAD"] = _lock()
    return out


def lock_urls(locks: dict[str, dict]) -> dict[str, list[str]]:
    """{asset URL: [the locks that name it]}: every file one mirror asset (split files by their parts), and each tag's
    lock.json."""
    out: dict[str, list[str]] = {}
    for where, lk in locks.items():
        base = f"https://github.com/{MIRROR_REPO}/releases/download/{lk.get('tag', '')}/"
        for f in lk.get("files", []):
            if f.get("parts"):
                continue
            out.setdefault(f.get("url") or base + f["name"], []).append(where)
        out.setdefault(base + "lock.json", []).append(where)
    return out


HEAD_TRIES = 4                  # a server error or a dropped connection is asked again, waiting 1, 2, 4 s between


def head_ok(url: str, opener=None, tries: int = HEAD_TRIES, sleep=None) -> tuple[bool, str]:
    """True when the asset answers a HEAD. A 5xx, a 429 or a network error is GitHub's moment, not a missing asset:
    asked again with backoff (two transient 500s once blocked a release gate). A 4xx answer is final."""
    import time
    sleep = sleep or time.sleep
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "form-studio-mirror-check"})
    why = ""
    for n in range(max(1, tries)):
        if n:
            sleep(2 ** (n - 1))
        try:
            with (opener or urllib.request.urlopen)(req, timeout=60) as r:     # noqa: S310 (the mirror, https)
                if r.status < 500:
                    return r.status < 400, str(r.status)
                why = str(r.status)
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                return False, str(e.code)
            why = str(e.code)
        except (urllib.error.URLError, OSError) as e:
            why = str(getattr(e, "reason", e))
    return False, f"{why} after {max(1, tries)} tries"


def cmd_mirror_tags(a) -> int:
    urls = lock_urls(released_locks())
    bad = []
    with cf.ThreadPoolExecutor(8) as ex:
        for url, (ok, why) in zip(urls, ex.map(head_ok, urls)):
            if not ok:
                bad.append((url, why, urls[url]))
    tags = sorted({u.split("/releases/download/")[1].split("/")[0] for u in urls})
    print(f"{len(urls)} assets on {len(tags)} mirror tags ({', '.join(tags)}): {len(urls) - len(bad)} resolve")
    for url, why, where in bad[:50]:
        print(f"  MISSING {why} {url} (named by {', '.join(where)})")
    return 1 if bad else 0


# ---- the weekly integrity check: a random sample of every tag downloaded and hashed --------------------------------

INDEX_URL = f"https://raw.githubusercontent.com/{MIRROR_REPO}/index/index.json"
COMPAT_URL = f"https://raw.githubusercontent.com/{MIRROR_REPO}/{COMPAT_BRANCH}/compat.json"


def _fetch(url: str, limit: int = 50_000_000, opener=None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "form-studio-mirror-check"})
    with (opener or urllib.request.urlopen)(req, timeout=120) as r:      # noqa: S310 (the mirror, https)
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"larger than {limit} bytes")
    return data


def sha256_url(url: str, opener=None) -> tuple[str, int]:
    """Stream a file and return its SHA-256 and size; nothing is kept on disk."""
    h, n = hashlib.sha256(), 0
    req = urllib.request.Request(url, headers={"User-Agent": "form-studio-mirror-check"})
    with (opener or urllib.request.urlopen)(req, timeout=300) as r:      # noqa: S310
        while chunk := r.read(1 << 20):
            h.update(chunk)
            n += len(chunk)
    return h.hexdigest(), n


def sample(files: list[dict], k: int, max_bytes: int, rng) -> list[dict]:
    """Up to k files a lock names (whole files, or the parts of a split one), each at most max_bytes, picked at
    random; every file with a SHA-256 is a candidate, whatever its kind."""
    pool = [f for f in files if not f.get("parts") and len(str(f.get("sha256", ""))) == 64
            and int(f.get("size") or 0) <= max_bytes]
    return rng.sample(pool, min(k, len(pool)))


def integrity(per_tag: int = 3, max_bytes: int = 300_000_000, seed: str = "", fetch=None, hasher=None,
              locks: dict | None = None) -> dict:
    """The weekly mirror check: every tag in the index and every released lock, a random sample of each tag's files
    downloaded and checked against the lock's SHA-256, each tag's lock.json against the index's SHA-256, and the index
    and compat branch URLs. Returns a result for scripts/ci/status_data.py mirror."""
    import random
    sys.path.insert(0, str(ROOT))
    from form.modules import compat as fcompat
    from form.modules import lockindex
    fetch = fetch or _fetch
    hasher = hasher or sha256_url
    seed = seed or _now()[:10]
    rng = random.Random(seed)
    problems: list[str] = []
    res = {"date": _now(), "seed": seed, "per_tag": per_tag, "tags": [], "sampled": 0, "verified": 0,
           "index": "failed", "compat": "failed"}
    # the index
    tag_locks: dict[str, dict] = {}
    try:
        idx = json.loads(fetch(INDEX_URL))
        bad = lockindex.problems(idx)
        problems += [f"index.json: {b}" for b in bad]
        for e in idx.get("locks", []):
            try:
                raw = fetch(e["url"])
            except (OSError, ValueError, KeyError, urllib.error.URLError) as ex:
                problems.append(f"index.json: {e.get('tag')}: its lock.json does not download ({ex})")
                continue
            if hashlib.sha256(raw).hexdigest() != e.get("sha256"):
                problems.append(f"index.json: {e.get('tag')}: lock.json does not match the index's SHA-256")
                continue
            tag_locks[e["tag"]] = json.loads(raw)
        if not bad:
            res["index"] = "ok"
    except (OSError, ValueError, urllib.error.URLError) as ex:
        problems.append(f"index.json does not download or read ({ex})")
    # compat.json and its SHA-256
    try:
        body = fetch(COMPAT_URL)
        sha = fetch(COMPAT_URL + ".sha256").decode("utf-8", "replace")
        fcompat.verify(body, sha)
        fcompat.parse(body)
        res["compat"] = "ok"
    except urllib.error.HTTPError as ex:
        problems.append(f"compat.json: HTTP {ex.code}" + (" (the compatibility watch has not published it yet)"
                                                           if ex.code == 404 else ""))
    except (OSError, ValueError, urllib.error.URLError, fcompat.CompatError) as ex:
        problems.append(f"compat.json: {ex}")
    # every tag: the released locks too (a release's lock may name a tag the index does not list)
    for where, lk in (locks if locks is not None else released_locks()).items():
        if lk.get("tag") and lk["tag"] not in tag_locks:
            tag_locks[lk["tag"]] = lk
    for tag in sorted(tag_locks):
        lk = tag_locks[tag]
        base = f"https://github.com/{MIRROR_REPO}/releases/download/{tag}/"
        picked = sample(lk.get("files", []), per_tag, max_bytes, rng)
        row = {"tag": tag, "files": len(lk.get("files", [])), "sampled": [f["name"] for f in picked], "bad": []}
        for f in picked:
            url = f.get("url") or base + f["name"]
            res["sampled"] += 1
            try:
                got, size = hasher(url)
            except (OSError, urllib.error.URLError) as ex:
                row["bad"].append(f"{f['name']}: does not download ({getattr(ex, 'code', '') or ex})")
                continue
            if got != f["sha256"]:
                row["bad"].append(f"{f['name']}: SHA-256 {got[:12]}… is not the lock's {f['sha256'][:12]}…")
            elif f.get("size") and size != f["size"]:
                row["bad"].append(f"{f['name']}: {size} bytes, the lock says {f['size']}")
            else:
                res["verified"] += 1
        problems += [f"{tag}: {b}" for b in row["bad"]]
        res["tags"].append(row)
    res["problems"] = problems
    res["result"] = "passed" if not problems else "failed"
    return res


def cmd_mirror_integrity(a) -> int:
    urls = lock_urls(released_locks())
    bad = []
    with cf.ThreadPoolExecutor(8) as ex:
        for url, (ok, why) in zip(urls, ex.map(head_ok, urls)):
            if not ok:
                bad.append(f"MISSING {why} {url}")
    res = integrity(a.per_tag, int(a.max_mb * 1_000_000), a.seed)
    res["assets"] = len(urls)
    res["resolved"] = len(urls) - len(bad)
    res["problems"] = bad[:50] + res["problems"]
    res["result"] = "passed" if not res["problems"] else "failed"
    res["run_url"] = os.environ.get("RUN_URL", "")
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(f"mirror: {res['resolved']}/{res['assets']} assets resolve; {res['verified']}/{res['sampled']} sampled "
          f"files verified on {len(res['tags'])} tags (seed {res['seed']}); index {res['index']}, compat "
          f"{res['compat']}: {res['result']}")
    for p in res["problems"][:60]:
        print("  " + p)
    return 0 if res["result"] == "passed" else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("apps")
    s.add_argument("--out", required=True)
    s = sub.add_parser("plan")
    s.add_argument("--out", required=True)
    s.add_argument("--include-pinned", action="store_true")
    s.add_argument("--only", default="")
    s.add_argument("--github-output", action="store_true")
    s = sub.add_parser("test")
    s.add_argument("--plan", required=True)
    s.add_argument("--platform", required=True)
    s.add_argument("--apps", required=True)
    s.add_argument("--app", default="", help="only these Form Studio versions (comma list)")
    s.add_argument("--out", required=True)
    s.add_argument("--work", default="")
    s.add_argument("--python", default="")
    s.add_argument("--keep", action="store_true")
    s = sub.add_parser("merge")
    s.add_argument("--in", dest="inp", required=True)
    s.add_argument("--prev", default="")
    s.add_argument("--apps", required=True)
    s.add_argument("--plan", default="")
    s.add_argument("--out", required=True)
    s = sub.add_parser("publish")
    s.add_argument("--file", required=True)
    s.add_argument("--repo", default=MIRROR_REPO)
    s.add_argument("--branch", default=COMPAT_BRANCH)
    s.add_argument("--yes", action="store_true")
    s = sub.add_parser("retire")
    s.add_argument("--file", required=True)
    s.add_argument("--app", action="append", required=True, help="a deleted release's version (repeatable)")
    s.add_argument("--reason", required=True)
    s.add_argument("--out", default="")
    s = sub.add_parser("promote")
    s.add_argument("--compat", required=True)
    s.add_argument("--plan", required=True)
    s.add_argument("--out", required=True)
    s = sub.add_parser("bump")
    s.add_argument("--promote", required=True)
    s.add_argument("--tools", default=str(upstream.TOOLS))
    s.add_argument("--run", default="")
    s = sub.add_parser("issues")
    s.add_argument("--in", dest="inp", required=True)
    s.add_argument("--out", required=True)
    sub.add_parser("mirror-tags")
    s = sub.add_parser("mirror-integrity")
    s.add_argument("--per-tag", type=int, default=3)
    s.add_argument("--max-mb", type=float, default=300)
    s.add_argument("--seed", default="")
    s.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    return {"apps": cmd_apps, "plan": cmd_plan, "test": cmd_test, "merge": cmd_merge, "publish": cmd_publish,
            "promote": cmd_promote, "bump": cmd_bump, "issues": cmd_issues, "mirror-tags": cmd_mirror_tags,
            "mirror-integrity": cmd_mirror_integrity, "retire": cmd_retire}[a.cmd](a)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "scripts" / "ci"))
    import pyver                       # a Mac's system python3 (3.9) runs this again with 3.12 (scripts/ci/pyver.py)
    pyver.ensure(__file__, ROOT)
    sys.exit(main())
