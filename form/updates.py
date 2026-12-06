"""Is there a newer FORM? Reads the latest public GitHub release, at most once a day. Downloading and applying an
update is form/appupdate.py, and only when the person presses the button.

The only network request is a GET of public release metadata:
    https://api.github.com/repos/kaizensx/form-studio/releases/latest
There is one release line: the releases on main, numbered X.Y.Z (a fix is a patch release, X.Y.Z+1). There are no
Dev or Preview channels; an old `[updates] channel = "preview"` or `"dev"` in studio.toml is read as stable, and a
pre-release or a build tagged -dev is never offered.

Gradual rollout: a release may carry `<!-- form-release: {"rollout": 25} -->` in its notes. A copy then takes it only
when its bucket (0-99) is below 25. The bucket comes from a random id made once on this computer
(<data>/.form-install-id) and the version, so it stays the same for a release and differs between releases. The id never
leaves the computer: no request carries it. (Usage statistics are separate, opt-in and use their own id:
form/telemetry.py.)
No token, no identifiers, 5 s timeout. Any failure (offline, rate limit, bad JSON) is silent: the result just
says no update is known. The answer is cached in the data folder (`.form-updates.json`) for a day, for the version that
asked: a cache written by another version (the app was replaced since) is deleted and asked again.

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
CHANNELS = ("stable",)                      # one release line; kept as a tuple for older readers
RELEASES = f"https://github.com/{REPO}/releases"
CACHE = ".form-updates.json"
RETRY_S = 15 * 60                     # after a check that got no answer (offline, a captive portal, a rate limit)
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
    """The release asset built for this machine (names from .github/workflows/app-build.yml)."""
    arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    if sys.platform == "darwin":
        return f"FORM-macos-{arch}.zip"
    if sys.platform.startswith("win"):
        return "FORM-windows-x64.zip"
    return "FORM-linux-x64.tar.gz"


# The Windows installer (packaging/windows/form-studio.iss). Its AppId never changes; Inno Setup records the install
# under HKCU (per user, the default) or HKLM ...\Uninstall\<AppId>_is1 with InstallLocation, and leaves unins000.exe
# next to FORM.exe.
INNO_APP_ID = "{DC1E2C6B-7FE1-4E89-8F82-CBADFA4ED546}"
SETUP_ASSET = "FormStudio-windows-x64-setup.exe"            # the same file under a name that never changes
INSTALLER_URL = f"{RELEASES}/latest/download/{SETUP_ASSET}"


def setup_asset(version: str) -> str:
    return f"FormStudio-{version}-windows-x64-setup.exe"


def _inno_locations() -> list[str]:
    """InstallLocation of Form Studio's installer entry, per user and for the machine (Windows only)."""
    try:
        import winreg
    except ImportError:
        return []
    out = []
    key = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{INNO_APP_ID}_is1"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, key) as k:
                out.append(str(winreg.QueryValueEx(k, "InstallLocation")[0]))
        except OSError:
            pass
    return out


def _same_folder(a, b) -> bool:
    try:
        na = os.path.normcase(os.path.normpath(os.path.abspath(str(a)).rstrip("\\/")))
        nb = os.path.normcase(os.path.normpath(os.path.abspath(str(b)).rstrip("\\/")))
        return na == nb
    except (TypeError, ValueError):
        return False


def setup_installed(location=None, platform_name: str | None = None, frozen: bool | None = None,
                    locations=None) -> bool:
    """Was this copy put here by the Windows installer? Then it updates by running the next installer silently, never by
    swapping its folder: the installer keeps Apps & features, the shortcuts and the uninstaller right. True when
    unins000.exe (Inno Setup's uninstaller) sits next to FORM.exe, or the installer's registry entry names this
    folder."""
    plat = platform_name or sys.platform
    if not plat.startswith("win"):
        return False
    if not (getattr(sys, "frozen", False) if frozen is None else frozen):
        return False
    loc = Path(location) if location else Path(sys.executable).resolve().parent
    if any((loc / f"unins{n:03d}.exe").is_file() for n in range(10)):
        return True
    return any(_same_folder(loc, p) for p in (_inno_locations() if locations is None else locations))


def pick_asset(assets: list, latest: str, installer: bool) -> dict | None:
    """The asset this copy downloads: the installer for a copy the installer put there (the one named for this version,
    else the one with the fixed name), otherwise the app archive for this machine. An installer copy with no installer
    in the release falls back to the archive (its folder is swapped, as before). The Windows archive may also be
    published as FORM-windows-x64-portable.zip: a release can leave out the old name so that the updater of 1.0.0 and
    1.0.1, which cannot put an update in place on Windows, finds no download and points at the release page instead."""
    names = ([setup_asset(latest), SETUP_ASSET] if installer else []) + [asset_name()]
    if names[-1] == "FORM-windows-x64.zip":
        names.append("FORM-windows-x64-portable.zip")
    for n in names:
        a = next((x for x in assets or [] if x.get("name") == n), None)
        if a:
            return a
    return None


# ---- the check --------------------------------------------------------------

def enabled(cfg: dict | None) -> bool:
    if os.environ.get("FORM_NO_UPDATE_CHECK", "").strip() not in ("", "0", "false", "no"):
        return False
    return bool(((cfg or {}).get("updates") or {}).get("check", True))


def channel(cfg: dict | None = None) -> str:
    """Always "stable": the releases on main are the one update line. An old "preview" or "dev" value reads as stable."""
    return "stable"


def is_dev_tag(tag: str) -> bool:
    return bool(re.search(r"[-_.]dev", str(tag or ""), re.I))


def pick(releases: list, chan: str = "stable") -> dict | None:
    """The newest release from GitHub's release list: never a draft, a pre-release or a build tagged -dev. `chan` is
    accepted for older callers and ignored."""
    best, best_v = None, None
    for d in releases or []:
        if not isinstance(d, dict) or d.get("draft") or not d.get("tag_name") or d.get("prerelease"):
            continue
        v = parse(str(d["tag_name"]))
        if is_dev_tag(d["tag_name"]) or not v or v[4] < 0:          # a pre-release number, too
            continue
        if best_v is None or v > best_v:
            best, best_v = d, v
    return best


def _get(url: str):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": f"FORM/{__version__} update-check"})
    from . import net
    with net.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read().decode("utf-8"))


def sources(chan: str = "stable") -> list[str]:
    """The release list the app reads: the latest release on main."""
    return [API]


def _fetch(chan: str = "stable") -> dict | None:
    data = _get(API)
    return _release(data if isinstance(data, dict) and pick([data]) else None)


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
    """What is known about updates. Never raises, never takes longer than about TIMEOUT seconds. A packaged copy's
    answer also carries `apply_outcome` once, on the first check after an update was put in place or failed to be
    (form/appupdate.py announce): the app says so at start."""
    out = _check(cfg, force, data_dir)
    if cfg and out.get("kind") == "packaged":
        try:
            from . import appupdate
            got = appupdate.announce(cfg)
            if got:
                out["apply_outcome"] = got
        except Exception:                               # noqa: BLE001 - never in the way of the check
            pass
        if out.get("available") and out.get("latest") and not (out.get("release") or {}).get("fake"):
            try:                                        # the update funnel's first step, once per version
                from . import usage_app
                usage_app.update_step("offered", out["latest"], "installer" if out.get("install") == "installer"
                                      else "swap", frm=__version__, data_dir=out.get("data_dir") or data_dir
                                      or ((cfg.get("data") or {}).get("dir")))
            except Exception:                           # noqa: BLE001
                pass
    if sys.platform.startswith("win"):
        out["installer_url"] = INSTALLER_URL
    return out


def _check(cfg: dict | None = None, force: bool = False, data_dir: str | None = None) -> dict:
    kind = install_kind()
    chan = channel(cfg)
    from . import shown_version
    out = {"current": __version__, "shown": shown_version(), "enabled": enabled(cfg), "available": False, "kind": kind,
           "command": upgrade_command(kind), "releases": RELEASES, "channel": chan}
    fake = os.environ.get("FORM_FAKE_LATEST", "").strip()
    if fake:
        out["enabled"] = True
        return _finish(out, _fake(fake), time.time())
    if not out["enabled"]:
        # which switch: the app's own (Settings › Updates & network) or the environment of this run
        out["off_by"] = "env" if os.environ.get("FORM_NO_UPDATE_CHECK", "").strip() not in ("", "0", "false", "no") else "config"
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
    # the cache belongs to the version that wrote it: after the app is replaced (by hand, or by an update) it is
    # read again from GitHub, never offered from another version's answer
    same = isinstance(cached, dict) and cached.get("channel", "stable") == chan and cached.get("current") == __version__
    if isinstance(cached, dict) and not same:
        try:
            cache.unlink()
        except OSError:
            pass
    # a check that failed (no answer known yet) is tried again after RETRY_S, not after a day
    ttl = RETRY_S if same and cached.get("failed") else DAY
    if same and not force and now - float(cached.get("checked", 0)) < ttl:
        return _finish(out, cached.get("latest"), cached.get("checked"))
    failed = False
    try:
        latest = _fetch(chan)
    except Exception:                       # offline, DNS, HTTP 403 rate limit, timeout, bad JSON: say nothing
        latest, failed = None, True
        if same and not cached.get("failed"):   # keep what we knew; the next check asks again
            return _finish(out, cached.get("latest"), cached.get("checked"))
    try:
        data.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"checked": now, "latest": latest, "channel": chan, "current": __version__,
                                     **({"failed": True} if failed else {})}), encoding="utf-8")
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
        installer = setup_installed()
        out["install"] = "installer" if installer else "folder"
        asset = pick_asset(latest.get("assets") or [], latest["version"], installer)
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
        print(f"Form Studio {info['latest']} is available (you have {info['shown']}).\n")
        if info["kind"] == "packaged":
            print(f"Download: {info['download']['url']}")
        else:
            print(f"To upgrade, run:\n\n    {info['command']}\n")
        print(f"Release notes: {info['release']['url']}")
    elif info.get("latest"):
        print(f"Form Studio {info['shown']} is up to date (latest release: {info['latest']}).")
    else:
        print(f"Form Studio {info['shown']}. Could not reach GitHub to check; nothing changed.")
    return 0
