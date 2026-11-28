"""Is there a newer FORM? Reads the latest public GitHub release, at most once a day. Downloading and applying an
update is form/appupdate.py, and only when the person presses the button.

The only network request is a GET of public release metadata:
    https://api.github.com/repos/kaizensx/form-studio/releases/latest        (Stable channel)
    https://api.github.com/repos/kaizensx/form-studio/releases?per_page=30   (Preview channel: pre-releases too)
    https://api.github.com/repos/kaizensx/form-studio-dev/releases?per_page=30  (Dev channel: also the dev builds)
`main` is stable releases; `dev` is the integration branch whose preview tags are published as pre-releases.
Choose with `[updates] channel = "stable" | "preview" | "dev"` in studio.toml (Settings › Setup & Updates). Dev also
offers the dev builds: every push to dev whose CI passed is built for every platform and published as a pre-release
vX.Y.Z-dev.N on a separate repository (DEV_REPO, .github/workflows/dev-builds.yml), so the main repository's
release list and its announcements never see them. Stable and preview never read that repository.

Gradual rollout: a release may carry `<!-- form-release: {"rollout": 25} -->` in its notes. A copy then takes it only
when its bucket (0-99) is below 25. The bucket comes from a random id made once on this computer
(<data>/.form-install-id) and the version, so it stays the same for a release and differs between releases. The id never
leaves the computer: no request carries it, and there is no telemetry.
No token, no identifiers, 5 s timeout. Any failure (offline, rate limit, bad JSON) is silent: the result just
says no update is known. The answer is cached in the data folder (`.form-updates.json`) for a day.

Off switches: `[updates] check = false` in studio.toml, or the environment variable FORM_NO_UPDATE_CHECK=1.

Development only: FORM_FAKE_LATEST=10.1.0 pretends that version is the latest release (no network, no cache),
so the update notice and sheet can be seen and screenshotted.
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import sys
import time
import urllib.request
from pathlib import Path

from . import __version__

REPO = "kaizensx/form-studio"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
LIST_API = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
DEV_REPO = "kaizensx/form-studio-dev"
DEV_LIST_API = f"https://api.github.com/repos/{DEV_REPO}/releases?per_page=30"
CHANNELS = ("stable", "preview", "dev")
RELEASES = f"https://github.com/{REPO}/releases"
CACHE = ".form-updates.json"
DAY = 24 * 3600
TIMEOUT = 5.0
GIT_SOURCE = f"git+https://github.com/{REPO}"


# ---- versions ---------------------------------------------------------------

_PRE = {"dev": -4, "a": -3, "alpha": -3, "b": -2, "beta": -2, "rc": -1, "c": -1, "pre": -1, "preview": -1}


def parse(v: str) -> tuple | None:
    """'v10.1.0', '10.1', '10.1.0rc2', '10.1.0-beta.1' → comparable tuple; None when it is not a version.

    A pre-release sorts before its final release: 10.1.0rc1 < 10.1.0 < 10.1.1.
    """
    m = re.fullmatch(r"[vV]?(\d+(?:\.\d+)*)(?:[-_.]?([A-Za-z]+)[-_.]?(\d*))?(?:\+.*)?", (v or "").strip())
    if not m:
        return None
    rel = [int(x) for x in m.group(1).split(".")]
    rel = (rel + [0, 0, 0, 0])[:4]
    if m.group(2):
        tag = m.group(2).lower()
        if tag in ("post", "r", "rev"):
            return (*rel, 1, int(m.group(3) or 0))
        rank = _PRE.get(tag)
        if rank is None:
            return None
        return (*rel, rank, int(m.group(3) or 0))
    return (*rel, 0, 0)


# Before the first public release, development builds were numbered 5.0.0 to 12.3.0; 12.3.0 was renamed 1.0.0 and the
# public numbering goes on from there (docs/RELEASING.md). A copy still on one of those numbers is offered the public release as newer.
DEV_ERA = (5, 12)


def newer(latest: str, current: str) -> bool:
    a, b = parse(latest), parse(current)
    if not (a and b):
        return False
    dev_a, dev_b = DEV_ERA[0] <= a[0] <= DEV_ERA[1], DEV_ERA[0] <= b[0] <= DEV_ERA[1]
    if dev_a != dev_b:
        return dev_b                 # the public numbering is newer than any development build, whatever the digits
    return a > b


# ---- how this copy was installed -------------------------------------------

def install_kind() -> str:
    """packaged (PyInstaller app) | source (a git checkout) | tool (pip / uv tool install)."""
    if getattr(sys, "frozen", False):
        return "packaged"
    if (Path(__file__).resolve().parents[1] / ".git").exists():
        return "source"
    return "tool"


def upgrade_command(kind: str | None = None) -> str:
    kind = kind or install_kind()
    if kind == "source":
        root = Path(__file__).resolve().parents[1]
        py = ".venv" if Path(sys.prefix).resolve() == (root / ".venv").resolve() else f'"{sys.executable}"'
        return f'cd "{root}" && git pull && uv pip install --python {py} -e ".[app]"'
    if kind == "tool":
        if shutil.which("uv") or not shutil.which("pip"):
            return (f'uv tool install --force --refresh-package form-studio --python 3.12 '
                    f'"form-studio[app] @ {GIT_SOURCE}"')
        return f'pip install --upgrade "form-studio[app] @ {GIT_SOURCE}"'
    return ""


def asset_name() -> str:
    """The release asset built for this machine (names from .github/workflows/app.yml)."""
    arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    if sys.platform == "darwin":
        return f"FORM-macos-{arch}.zip"
    if sys.platform.startswith("win"):
        return "FORM-windows-x64.zip"
    return "FORM-linux-x64.tar.gz"


# ---- the check --------------------------------------------------------------

def enabled(cfg: dict | None) -> bool:
    if os.environ.get("FORM_NO_UPDATE_CHECK", "").strip() not in ("", "0", "false", "no"):
        return False
    return bool(((cfg or {}).get("updates") or {}).get("check", True))


def channel(cfg: dict | None) -> str:
    """Stable: releases from main. Preview: also pre-releases built from the dev branch, where features are tested."""
    c = str(((cfg or {}).get("updates") or {}).get("channel") or "stable").strip().lower()
    return c if c in CHANNELS else "stable"


def is_dev_tag(tag: str) -> bool:
    return bool(re.search(r"[-_.]dev", str(tag or ""), re.I))


def pick(releases: list, chan: str = "stable") -> dict | None:
    """The newest release a channel offers, from GitHub's release list. Drafts never; pre-releases only on preview and
    dev; builds tagged -dev only on dev."""
    best, best_v = None, None
    for d in releases or []:
        if not isinstance(d, dict) or d.get("draft") or not d.get("tag_name"):
            continue
        if d.get("prerelease") and chan == "stable":
            continue
        if is_dev_tag(d["tag_name"]) and chan != "dev":
            continue
        v = parse(str(d["tag_name"]))
        if v and (best_v is None or v > best_v):
            best, best_v = d, v
    return best


def _get(url: str):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": f"FORM/{__version__} update-check"})
    from . import net
    with net.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read().decode("utf-8"))


def sources(chan: str = "stable") -> list[str]:
    """The release lists a channel reads: stable the latest release, preview the main list, dev also the dev builds."""
    if chan == "dev":
        return [LIST_API, DEV_LIST_API]
    return [LIST_API] if chan == "preview" else [API]


def _fetch(chan: str = "stable") -> dict | None:
    if chan == "stable":
        return _release(_get(API))
    got, err = [], None
    for url in sources(chan):
        try:
            d = _get(url)
        except Exception as e:              # one list unreachable: the other still answers; both: the caller's silence
            err = e
            continue
        # the dev builds' repository is trusted for dev builds only: anything else there is never offered
        got += [r for r in d if isinstance(r, dict) and (url != DEV_LIST_API or is_dev_tag(r.get("tag_name", "")))] \
            if isinstance(d, list) else []
    if err is not None and not got:
        raise err
    return _release(pick(got, chan))


def _release(data) -> dict | None:
    if not isinstance(data, dict) or not data.get("tag_name"):
        return None
    return {"version": str(data["tag_name"]).lstrip("vV"), "name": data.get("name") or data["tag_name"],
            "meta": release_meta(data.get("body") or ""),
            "notes": data.get("body") or "", "url": data.get("html_url") or RELEASES,
            "published": data.get("published_at") or "", "prerelease": bool(data.get("prerelease")),
            "assets": [{"name": a.get("name", ""), "url": a.get("browser_download_url", ""), "size": a.get("size", 0)}
                       for a in data.get("assets") or [] if isinstance(a, dict)]}


def release_meta(body: str) -> dict:
    """The machine-read part of a release's notes: <!-- form-release: {"rollout": 25} -->."""
    m = re.search(r"<!--\s*form-release:\s*(\{.*?\})\s*-->", body or "", re.S)
    if not m:
        return {}
    try:
        d = json.loads(m.group(1))
    except ValueError:
        return {}
    return d if isinstance(d, dict) else {}


def install_id(data_dir) -> str:
    """A random id made once on this computer. Only used to pick a rollout bucket here; never sent anywhere."""
    import secrets
    p = Path(data_dir) / ".form-install-id"
    try:
        v = p.read_text(encoding="utf-8").strip()
        if len(v) >= 16:
            return v
    except OSError:
        pass
    v = secrets.token_hex(16)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(v, encoding="utf-8")
    except OSError:
        pass
    return v


def bucket(data_dir, version: str) -> int:
    import hashlib
    return int(hashlib.sha256(f"{install_id(data_dir)}:{version}".encode()).hexdigest()[:8], 16) % 100


def in_rollout(data_dir, version: str, meta: dict | None) -> tuple[bool, int, int]:
    """(take it?, this copy's bucket, the release's percentage). No rollout field: everyone."""
    try:
        pct = int(float((meta or {}).get("rollout", 100)))
    except (TypeError, ValueError):
        pct = 100
    pct = max(0, min(100, pct))
    if pct >= 100:
        return True, -1, 100
    b = bucket(data_dir, version)
    return b < pct, b, pct


def _fake(v: str) -> dict:
    return {"version": v.lstrip("vV"), "name": f"Form Studio {v}", "url": RELEASES, "published": "", "prerelease": False,
            "notes": f"## Form Studio {v}\n\nThis is a **fake release** from `FORM_FAKE_LATEST` (development only).\n\n"
                     "- First-run setup inside the app\n- Update notices\n\nNothing was fetched from the network.",
            "assets": [{"name": asset_name(), "url": f"{RELEASES}/download/v{v}/{asset_name()}", "size": 0}],
            "fake": True}


def check(cfg: dict | None = None, force: bool = False, data_dir: str | None = None) -> dict:
    """What is known about updates. Never raises, never takes longer than about TIMEOUT seconds."""
    kind = install_kind()
    chan = channel(cfg)
    out = {"current": __version__, "enabled": enabled(cfg), "available": False, "kind": kind,
           "command": upgrade_command(kind), "releases": RELEASES, "channel": chan}
    fake = os.environ.get("FORM_FAKE_LATEST", "").strip()
    if fake:
        out["enabled"] = True
        return _finish(out, _fake(fake), time.time())
    if not out["enabled"]:
        return out
    data = Path(data_dir or ((cfg or {}).get("data") or {}).get("dir") or Path.home() / "FORM")
    out["data_dir"] = str(data)
    cache = data / CACHE
    cached = None
    try:
        cached = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    now = time.time()
    same = isinstance(cached, dict) and cached.get("channel", "stable") == chan
    if same and not force and now - float(cached.get("checked", 0)) < DAY:
        return _finish(out, cached.get("latest"), cached.get("checked"))
    try:
        latest = _fetch(chan)
    except Exception:                       # offline, DNS, HTTP 403 rate limit, timeout, bad JSON: say nothing
        latest = None
        if same:                            # keep what we knew; try again tomorrow
            return _finish(out, cached.get("latest"), cached.get("checked"))
    try:
        data.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"checked": now, "latest": latest, "channel": chan}), encoding="utf-8")
    except OSError:
        pass
    return _finish(out, latest, now)


def _finish(out: dict, latest: dict | None, checked) -> dict:
    out["checked"] = checked
    if not isinstance(latest, dict) or not latest.get("version"):
        return out
    out["latest"] = latest["version"]
    out["prerelease"] = bool(latest.get("prerelease"))
    out["available"] = newer(latest["version"], out["current"])
    if out["available"] and not latest.get("fake") and out.get("data_dir"):
        take, b, pct = in_rollout(out["data_dir"], latest["version"], latest.get("meta"))
        if not take:                                  # a gradual rollout that has not reached this copy yet
            out["available"] = False
            out["held"] = {"rollout": pct, "bucket": b, "version": latest["version"],
                           "text": f"Form Studio {latest['version']} is reaching {pct}% of copies first; this one "
                                   "gets it as the rollout widens."}
    if out["available"]:
        want = asset_name()
        asset = next((a for a in latest.get("assets") or [] if a.get("name") == want), None)
        out["release"] = {"name": latest.get("name"), "notes": latest.get("notes", ""), "url": latest.get("url") or RELEASES,
                          "published": latest.get("published", ""), "fake": bool(latest.get("fake"))}
        out["download"] = ({"name": asset["name"], "url": asset["url"], "size": asset.get("size", 0)} if asset
                           else {"name": "", "url": latest.get("url") or RELEASES})
        sums = next((a for a in latest.get("assets") or [] if a.get("name") == "SHA256SUMS"), None)
        out["sums_url"] = sums["url"] if sums else ""
    return out


def install_now(cfg: dict, info: dict | None = None, echo=print) -> int:
    """Run the upgrade command and print its output. 0 when it finished; the new code runs after a restart."""
    import time as _t

    from . import installer
    info = info or check(cfg)
    if info["kind"] == "packaged":
        echo("This copy of Form Studio is updated by downloading the new app: " + (info.get("download") or {}).get("url", RELEASES))
        return 2
    try:
        job = installer.Installer(cfg).update(info["command"])
    except installer.InstallError as e:
        echo(e.public()["message"])
        return 2
    seen = 0
    while True:
        p = job.public(seen)
        for line in p["log"]:
            echo(("$ " if line["kind"] == "cmd" else "  ") + line["text"])
        seen = p["next"]
        if p["state"] != "running":
            break
        _t.sleep(0.3)
    echo("Upgraded. Restart Form Studio to use the new version." if p["state"] == "done" else "The upgrade did not finish: " + p["steps"][0]["message"])
    return 0 if p["state"] == "done" else 1


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="form update", description="Is there a newer Form Studio? (checks only, unless --install)")
    ap.add_argument("--check", action="store_true", help="ask GitHub now and print JSON")
    ap.add_argument("--install", action="store_true", help="run the upgrade command now (pip / uv / source installs), "
                    "the same job the app's Update now button runs")
    a = ap.parse_args(argv)
    from . import config
    cfg = config.load()
    info = check(cfg, force=True)
    if a.install:
        return install_now(cfg, info)
    if a.check:
        print(json.dumps(info, indent=1, ensure_ascii=False))
        return 0
    if not info.get("enabled"):
        print("Update checks are off ([updates] check = false or FORM_NO_UPDATE_CHECK=1).")
    elif info.get("available"):
        print(f"Form Studio {info['latest']} is available (you have {info['current']}).\n")
        if info["kind"] == "packaged":
            print(f"Download: {info['download']['url']}")
        else:
            print(f"To upgrade, run:\n\n    {info['command']}\n")
        print(f"Release notes: {info['release']['url']}")
    elif info.get("latest"):
        print(f"Form Studio {info['current']} is up to date (latest release: {info['latest']}).")
    else:
        print(f"Form Studio {info['current']}. Could not reach GitHub to check; nothing changed.")
    return 0
