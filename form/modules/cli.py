"""`form modules`: what this computer has, what it needs, and offline bundles. Each prints JSON.

    form modules inventory [--refresh]                 the machine, programs, agents, modules, printers
    form modules plan                                  You have / You need / Optional, sizes, times, the disk check
    form modules setup [--yes]                         install what the plan needs (downloads several files at once)
    form modules bundle --for plan|<platform>|all [--ids a,b] --out FILE.zip
    form modules import FILE.zip|FOLDER                check every file against this version's lock, then keep them
    form modules updates [--check]                     module updates the accepted lock index allows (lockindex.py)
"""
from __future__ import annotations

import argparse
import json
import sys


def _print(d) -> None:
    print(json.dumps(d, indent=1, ensure_ascii=False, default=str))


class _Say:
    def say(self, t):
        print(t, file=sys.stderr, flush=True)

    def cancelled(self):
        return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="form modules", description="What this computer has and needs; offline bundles.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("inventory")
    s.add_argument("--refresh", action="store_true")
    sub.add_parser("plan")
    s = sub.add_parser("setup")
    s.add_argument("--yes", action="store_true", help="start without asking")
    s = sub.add_parser("bundle")
    s.add_argument("--for", dest="target", default="plan", help="plan, all (every module for this platform) or a "
                   "platform: macos-arm64, macos-x86_64, linux-x86_64, windows-x86_64")
    s.add_argument("--ids", default="", help="these module ids only (comma separated)")
    s.add_argument("--out", required=True)
    s = sub.add_parser("import")
    s.add_argument("path")
    s = sub.add_parser("updates")
    s.add_argument("--check", action="store_true", help="read the mirror's lock index now")
    a = ap.parse_args(argv)
    from .. import config
    cfg = config.load()
    try:
        if a.cmd == "inventory":
            from . import inventory
            _print(inventory.get(cfg, refresh=a.refresh))
        elif a.cmd == "plan":
            from . import plan
            _print(plan.compute(cfg))
        elif a.cmd == "setup":
            from .. import installer
            from . import plan
            p = plan.compute(cfg)
            if not p["disk"]["ok"]:
                print(p["disk"]["message"], file=sys.stderr)
                return 1
            if not p["run"]:
                _print({"nothing": True, "plan": {k: p[k] for k in ("need", "manual", "licence_first")}})
                return 0
            print("Installs: " + ", ".join(p["run"]) + f" ({p['bytes'] / 1e6:.0f} MB)", file=sys.stderr)
            if not a.yes and input("Go ahead? [y/N] ").strip().lower() not in ("y", "yes"):
                return 1
            job = installer.Installer(cfg).auto(p["run"], start=False)
            job.run()
            _print({"state": job.state, "steps": [{k: st.get(k) for k in ("id", "label", "state", "message")}
                                                  for st in job.steps]})
            return 0 if job.state == "done" else 1
        elif a.cmd == "bundle":
            from . import offline
            if a.ids:
                ids, plat = [x.strip() for x in a.ids.split(",") if x.strip()], None
                if a.target not in ("plan", "all"):
                    plat = a.target
            else:
                ids, plat = offline.ids_for(a.target, cfg)
            _print(offline.make(a.out, ids, plat, cfg, _Say()))
        elif a.cmd == "import":
            from . import offline
            _print(offline.install(a.path, cfg))
        elif a.cmd == "updates":
            from . import lockindex
            _print(lockindex.check(cfg, force=a.check))
    except Exception as e:                               # noqa: BLE001
        from . import lock, mirror, offline
        if isinstance(e, (offline.BundleError, lock.LockError, mirror.MirrorError)):
            _print({"error": str(e)})
            return 1
        raise
    return 0
