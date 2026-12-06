"""Settings › Modules (the plan and the health check) and Updates & network over the engine API: what this computer has, what it needs, the health check, offline
bundles, the network, and updates of the app and its modules. form/setup_app.py hands these routes over.

    GET  /api/setup/inventory[?refresh=1]      form/modules/inventory.py
    GET  /api/setup/plan                       You have / You need / Optional, sizes, times, the disk check
    POST /api/setup/plan/run {ids?}            "Set up everything I need": the disk check, then one hands-free install
                                               run (downloads first, several files at once, resumable)
    POST /api/setup/brand {brand}              the printer brand the plan picks a slicing module for
    GET  /api/setup/doctor                     the last health check, and whether one is running
    POST /api/setup/doctor/run {quick?}        check now (in the background)
    POST /api/setup/doctor/repair {ids?}       reinstall what the check found broken (an install job)
    GET  /api/setup/bundle                     the offline files kept here
    POST /api/setup/bundle/import {path}       a bundle zip, or a folder (a USB drive) holding one
    POST /api/setup/bundle/make {out, target}  write one (in the background)
    POST /api/setup/bundle/forget              delete the offline files kept here
    GET  /api/network                          the proxy and certificates in use
    POST /api/network/test                     one request to the module mirror's host
    GET  /api/updates/app                      a download in progress, an update waiting, the version kept for rollback,
                                               what the last update did (outcome: ok, or failed and why, from its log)
    POST /api/updates/download                 download and check the update in the background
    POST /api/updates/apply                    put it in place on restart (refused while a job runs); the app then quits
    POST /api/updates/rollback                 go back to the version kept (on restart)
    POST /api/updates/dismiss                  forget the last update's outcome (the failure note in Settings)
    GET  /api/updates/modules[?force=1]        newer modules this app version may take (lockindex.py)
    POST /api/updates/modules/accept {ids?}    take the programs that are known to work;  POST …/revert
    GET  /api/updates/advisories[?force=1]     advisories for the libraries in use (OSV), only when asked
"""
from __future__ import annotations

import os
import threading
import time

from .studio import StudioError


class _Task:
    """One background task of a kind at a time: {"running", "result", "error", "ts"}."""

    def __init__(self):
        self.running, self.result, self.error, self.ts = False, None, "", 0.0
        self._lock = threading.Lock()

    def start(self, fn) -> bool:
        with self._lock:
            if self.running:
                return False
            self.running, self.error = True, ""

        def go():
            try:
                self.result = fn()
            except Exception as e:                       # noqa: BLE001
                self.error = str(e) or type(e).__name__
            finally:
                self.ts = time.time()
                self.running = False
        threading.Thread(target=go, daemon=True, name="form-setup-task").start()
        return True

    def public(self) -> dict:
        return {"running": self.running, "result": self.result, "error": self.error, "ts": self.ts}


def tasks(sa) -> dict:
    if not hasattr(sa, "_tasks"):
        sa._tasks = {"doctor": _Task(), "bundle": _Task()}
    return sa._tasks


def start(sa) -> None:
    """At engine start: an accepted module lock for this version, and the daily health check a little later."""
    from .modules import lockindex
    try:
        lockindex.activate(sa.cfg)
    except Exception:                                    # noqa: BLE001
        pass
    if os.environ.get("FORM_NO_DOCTOR") == "1":
        return

    def later():
        time.sleep(float(os.environ.get("FORM_DOCTOR_DELAY_S", "180")))
        try:
            from .modules import doctor
            if doctor.due(sa.cfg) and not any(j.state == "running" for j in sa.installer.jobs.values()):
                t = tasks(sa)["doctor"]
                # the daily check starts only Form Studio's own copies; your own programs are started on Check now
                t.start(lambda: doctor.run(sa.cfg))
        except Exception:                                # noqa: BLE001
            pass
    threading.Thread(target=later, daemon=True, name="form-doctor-daily").start()


def _wrap(fn):
    from . import appupdate, installer
    from .modules import lock, mirror, offline
    try:
        return fn()
    except installer.InstallError as e:
        raise StudioError(e.message, hint=e.hint, status=e.status)
    except (appupdate.UpdateError, offline.BundleError, lock.LockError, mirror.MirrorError) as e:
        raise StudioError(str(e))


def route_get(st, path: str, q: dict):
    sa = st.setup_app
    cfg = st.cfg
    if path == "/api/setup/inventory":
        from .modules import inventory
        return inventory.get(cfg, refresh=q.get("refresh") == "1")
    if path == "/api/setup/plan":
        from .modules import offline, plan
        out = plan.compute(cfg)
        out["offline"] = offline.stored(cfg)
        return out
    if path == "/api/setup/doctor":
        from .modules import doctor
        return {"last": doctor.last(cfg), "due": doctor.due(cfg), **tasks(sa)["doctor"].public()}
    if path == "/api/setup/bundle":
        from .modules import offline
        return {"stored": offline.stored(cfg), **tasks(sa)["bundle"].public()}
    if path == "/api/network":
        from . import net
        return net.describe(cfg)
    if path == "/api/updates/app":
        from . import appupdate
        return appupdate.status(cfg)
    if path == "/api/updates/modules":
        from .modules import lockindex
        return _wrap(lambda: lockindex.check(cfg, force=q.get("force") == "1"))
    if path == "/api/updates/advisories":
        from . import updates
        from .modules import advisories
        return advisories.check(cfg, force=q.get("force") == "1", app_update=updates.check(cfg))
    return None


def route_post(st, path: str, body: dict):
    sa = st.setup_app
    cfg = st.cfg
    if path == "/api/setup/plan/run":
        from .modules import plan
        p = plan.compute(cfg)
        if not p["disk"]["ok"]:
            raise StudioError(p["disk"]["message"], hint="Nothing was downloaded.", status=409)
        ids = body.get("ids") if isinstance(body.get("ids"), list) else p["run"]
        ids = [i for i in ids if isinstance(i, str)]
        if not ids:
            raise StudioError("Everything this plan needs is here.", status=400)
        job = _wrap(lambda: sa.installer.auto(ids))
        st.activity(None, "setup", "Setting up what you need: " + ", ".join(s["label"] for s in job.steps), by="you")
        return job.public()
    if path == "/api/setup/brand":
        from . import config_edit
        from .modules import plan
        b = str(body.get("brand") or "")
        if b and b not in plan.BRAND_LABEL:
            raise StudioError(f"Unknown brand “{b}”.", hint="Known: " + ", ".join(plan.BRAND_LABEL) + ".")
        try:
            config_edit.set_values(cfg, {"setup.printer_brand": b})
        except config_edit.ConfigError as e:
            raise StudioError(e.message, hint=e.hint)
        return plan.compute(cfg)
    if path == "/api/setup/doctor/run":
        from . import installer
        from .modules import doctor
        quick = bool(body.get("quick"))
        tasks(sa)["doctor"].start(lambda: doctor.run(cfg, smoke_tests=not quick,
                                                     own_programs=doctor.own_programs(installer.survey(cfg))))
        return {"last": doctor.last(cfg), **tasks(sa)["doctor"].public()}
    if path == "/api/setup/doctor/repair":
        from .modules import doctor
        ids = body.get("ids") if isinstance(body.get("ids"), list) else (doctor.last(cfg) or {}).get("repairable", [])
        job = _wrap(lambda: sa.installer.repair(ids))
        st.activity(None, "setup", "Repairing: " + ", ".join(s["label"] for s in job.steps), by="you")
        return job.public()
    if path == "/api/setup/bundle/import":
        from .modules import inventory, offline
        pth = str(body.get("path") or "")
        if not pth:
            raise StudioError("Choose the bundle, or the folder that holds it.")
        out = _wrap(lambda: offline.install(pth, cfg))
        inventory.invalidate(cfg)
        st.activity(None, "setup", f"Offline modules imported: {out['imported']} files, every SHA-256 checked.", by="you")
        return out
    if path == "/api/setup/bundle/make":
        from .modules import offline
        out = str(body.get("out") or "")
        target = str(body.get("target") or "plan")
        if not out:
            raise StudioError("Choose where to write the bundle.")
        if not out.lower().endswith(".zip"):
            out = os.path.join(out, f"form-studio-modules-{target}.zip")

        def make():
            ids, plat = offline.ids_for(target, cfg)
            return offline.make(out, ids, plat, cfg)
        tasks(sa)["bundle"].start(make)
        return {"stored": offline.stored(cfg), **tasks(sa)["bundle"].public()}
    if path == "/api/setup/bundle/forget":
        from .modules import offline
        return offline.forget(cfg)
    if path == "/api/network/test":
        from . import net
        from .modules import mirror
        net.reset()
        return net.test("https://github.com/" + mirror.MIRROR_REPO, cfg)
    if path == "/api/updates/download":
        from . import appupdate, updates
        info = updates.check(cfg)
        if info.get("kind") != "packaged":
            raise StudioError("This copy updates with its upgrade command, not a download.",
                              hint=info.get("command", ""))
        return _wrap(lambda: appupdate.start_download(cfg, info).public())
    if path == "/api/updates/dismiss":
        from . import appupdate
        return appupdate.dismiss(cfg)
    if path in ("/api/updates/apply", "/api/updates/rollback"):
        from . import appupdate
        fn = appupdate.apply if path.endswith("apply") else appupdate.rollback
        out = _wrap(lambda: fn(cfg, appupdate.busy_reason(st)))
        # said before the app closes: it opens again by itself (the installer: 1-3 minutes, with a progress window)
        out.setdefault("notice", appupdate.closing_notice(out.get("mode", ""),
                                                          "apply" if path.endswith("apply") else "rollback"))
        st.activity(None, "setup", ("Updating to " if path.endswith("apply") else "Going back to ") +
                    f"Form Studio {out['version']} on restart", by="you")
        return out
    if path == "/api/updates/modules/accept":
        from .modules import inventory, lockindex
        ids = body.get("ids") if isinstance(body.get("ids"), list) else None
        out = _wrap(lambda: lockindex.accept(cfg, ids))
        inventory.invalidate(cfg)
        return out
    if path == "/api/updates/modules/revert":
        from .modules import inventory, lockindex
        out = lockindex.revert(cfg)
        inventory.invalidate(cfg)
        return out
    return None
