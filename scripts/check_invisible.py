"""Prove from outside that a journey's window is invisible on this Mac (form/app/macghost.py), while the journey's own
grab is the real app.

    uv run --no-project --with pyobjc-framework-Quartz --with pyobjc-framework-Cocoa --with pillow \\
        python scripts/check_invisible.py home bracket_by_hand stage_space

Each journey runs natively (tests.test_ui_journeys, the checkout's .venv, ghost mode by default). Every 100 ms,
while it runs, this records:
  - the frontmost application (NSWorkspace): it must never be the journey's process;
  - every window of the journey's processes (CGWindowListCopyWindowInfo): never on screen with alpha above 0;
  - the activation policy of those processes (NSRunningApplication): accessory, so no Dock icon and no Cmd-Tab (it is
    never activated: the window is never key and ignores the mouse).
It also captures the main display (screencapture -x) before the run and every few seconds during it, and compares the
window's region with the capture before: what changes there is the person's own work, not the app (the app's grab
is compared with the same region to show it would have been told apart). A summary per journey, and a JSON report in
.dev/invisible/report.json. Exit 1 when a rule broke.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".dev" / "invisible"
EVERY = float(os.environ.get("INVISIBLE_CAPTURE_EVERY", "4"))      # seconds between screen captures during a run


def venv_python() -> str:
    for p in (ROOT / ".venv" / "bin" / "python", Path(os.popen("git -C '%s' rev-parse --git-common-dir" % ROOT).read().strip()).parent / ".venv" / "bin" / "python"):
        if p.exists():
            return str(p)
    return sys.executable


def descendants(pid: int) -> set[int]:
    rows = subprocess.run(["ps", "-Ao", "pid=,ppid="], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.split("\n")
    kids: dict[int, list[int]] = {}
    for r in rows:
        f = r.split()
        if len(f) == 2:
            kids.setdefault(int(f[1]), []).append(int(f[0]))
    out, todo = set(), [pid]
    while todo:
        p = todo.pop()
        if p not in out:
            out.add(p)
            todo += kids.get(p, [])
    return out


def capture(path: Path) -> Path:
    subprocess.run(["screencapture", "-x", "-m", str(path)], check=False)
    return path


def region_diff(a: Path, b: Path, box_pt, scale: float) -> float | None:
    """Mean absolute difference (0..255) of two captures inside box_pt (x, y, w, h in points)."""
    from PIL import Image, ImageChops, ImageStat
    try:
        ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    except Exception:                                 # noqa: BLE001
        return None
    x, y, w, h = (int(v * scale) for v in box_pt)
    box = (max(0, x), max(0, y), min(ia.width, x + w), min(ia.height, y + h))
    if box[2] <= box[0] or box[3] <= box[1]:
        return None
    d = ImageChops.difference(ia.crop(box), ib.crop(box))
    return round(sum(ImageStat.Stat(d).mean) / 3, 2)


def grab_vs_before(grab: Path, before: Path, box_pt, scale: float) -> float | None:
    """How far the app's own picture is from what the screen showed there: what a visible window would have changed."""
    from PIL import Image, ImageChops, ImageStat
    x, y, w, h = (int(v * scale) for v in box_pt)
    ib = Image.open(before).convert("RGB")
    box = (max(0, x), max(0, y), min(ib.width, x + w), min(ib.height, y + h))
    if box[2] <= box[0] or box[3] <= box[1]:
        return None
    g = Image.open(grab).convert("RGB").resize((box[2] - box[0], box[3] - box[1]))
    return round(sum(ImageStat.Stat(ImageChops.difference(ib.crop(box), g)).mean) / 3, 2)


def run(name: str) -> dict:
    import AppKit
    import Quartz
    test = name if name.startswith("tests.") else "tests.test_ui_journeys.Journeys.test_" + name.removeprefix("test_")
    short = test.rsplit(".", 1)[-1]
    out = OUT / short
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*.png"):
        f.unlink()
    ws = AppKit.NSWorkspace.sharedWorkspace()
    me = os.getpid()
    AppKit.NSRunLoop.currentRunLoop().runUntilDate_(AppKit.NSDate.dateWithTimeIntervalSinceNow_(0.2))
    front0 = ws.frontmostApplication()
    before = capture(out / "screen-before.png")
    scr = AppKit.NSScreen.mainScreen()
    scale = float(scr.backingScaleFactor())
    env = dict(os.environ, PYTHONPATH=str(ROOT), FORM_UI_TESTS="1", FORM_UI_SHOTS=str(out / "shots"), FORM_UI_SHOTS_PER_TEST="1")
    for k in ("FORM_WINDOW_SHOW", "FORM_UI_HOST", "FORM_WINDOW_GHOST"):
        env.pop(k, None)
    t0 = time.time()
    proc = subprocess.Popen([venv_python(), "-m", "unittest", "-q", test], cwd=ROOT, env=env,
                            stdout=open(out / "log.txt", "w"), stderr=subprocess.STDOUT)
    ours: set[int] = {proc.pid}
    samples = fronts_ours = bad_windows = 0
    fronts: dict[str, int] = {}
    max_alpha, layers, policies, boxes, onscreen_seen = 0.0, set(), {}, [], 0
    diffs, last_cap, k, last_pids = [], time.time(), 0, 0.0
    while proc.poll() is None:
        now = time.time()
        if now - last_pids > 0.5:
            ours = descendants(proc.pid) - {me}
            last_pids = now
        fa = ws.frontmostApplication()
        fpid = int(fa.processIdentifier()) if fa else -1
        fronts[str(fa.localizedName()) if fa else "?"] = fronts.get(str(fa.localizedName()) if fa else "?", 0) + 1
        if fpid in ours:
            fronts_ours += 1
        info = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, Quartz.kCGNullWindowID) or []
        for w in info:
            if int(w.get("kCGWindowOwnerPID", -1)) not in ours:
                continue
            a = float(w.get("kCGWindowAlpha", 1.0))
            on = bool(w.get("kCGWindowIsOnscreen", False))
            b = w.get("kCGWindowBounds") or {}
            if on:
                onscreen_seen += 1
                max_alpha = max(max_alpha, a)
                layers.add(int(w.get("kCGWindowLayer", 0)))
                if b.get("Width", 0) > 200:
                    boxes.append((b["X"], b["Y"], b["Width"], b["Height"]))
                if a > 0.0:
                    bad_windows += 1
        for p in ours:
            ra = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(p)
            if ra is not None:
                policies[p] = int(ra.activationPolicy())
        if now - last_cap > EVERY and boxes:
            k += 1
            during = capture(out / f"screen-during-{k}.png")
            diffs.append(region_diff(before, during, boxes[-1], scale))
            last_cap = now
        samples += 1
        # the run loop, not a sleep: NSWorkspace updates frontmostApplication from its notifications
        AppKit.NSRunLoop.currentRunLoop().runUntilDate_(AppKit.NSDate.dateWithTimeIntervalSinceNow_(0.1))
    wall = time.time() - t0
    rc = proc.returncode
    grabs = sorted((out / "shots").rglob("*.png"))
    grab = next((g for g in grabs if not g.name.startswith("fail-")), grabs[0] if grabs else None)
    box = boxes[-1] if boxes else None
    grab_diff = grab_vs_before(grab, before, box, scale) if (grab and box) else None
    # each capture during the run against the app's own picture: a window that showed would come close to it
    during_vs_grab = [grab_vs_before(grab, c, box, scale) for c in sorted(out.glob("screen-during-*.png"))] if (grab and box) else []
    for c in sorted(out.glob("screen-during-*.png"), key=lambda f: int(f.stem.rsplit("-", 1)[1]))[2:]:
        c.unlink()                                   # the first two are kept for looking at; the numbers stay
    if os.environ.get("INVISIBLE_KEEP_SHOTS") != "1":    # a journey's screenshots are megabytes each: keep the proof
        for g in grabs:                                  # grab and a failure's picture only
            if g != grab and not g.name.startswith("fail-"):
                g.unlink()
    policy_names = {0: "regular", 1: "accessory", 2: "prohibited"}
    r = {"journey": short, "rc": rc, "seconds": round(wall, 1), "samples": samples,
         "front_before": str(front0.localizedName()) if front0 else None, "fronts_seen": fronts,
         "front_was_the_journey": fronts_ours,
         "window_samples_on_screen": onscreen_seen, "on_screen_with_alpha_above_0": bad_windows, "max_alpha_on_screen": max_alpha,
         "layers_on_screen": sorted(layers), "window_box_pt": box,
         "activation_policies": sorted({policy_names.get(v, v) for v in policies.values()}),
         "screen_diff_in_window_region": diffs, "app_grab_vs_screen_before": grab_diff,
         "screen_during_vs_app_grab": during_vs_grab,
         "screen_capture_allowed": bool(Quartz.CGPreflightScreenCaptureAccess()),
         "grab": str(grab) if grab else None}
    r["pass"] = (rc == 0 and fronts_ours == 0 and bad_windows == 0
                 and all(p == "accessory" for p in r["activation_policies"]))
    return r


def main(argv=None) -> int:
    names = (argv if argv is not None else sys.argv[1:]) or ["home"]
    if sys.platform != "darwin":
        print("check_invisible: macOS only")
        return 2
    if names == ["all"]:                              # every journey, by name (scripts/ci/ui_shards.py)
        sys.path.insert(0, str(ROOT / "scripts" / "ci"))
        import ui_shards
        names = ui_shards.names()
    OUT.mkdir(parents=True, exist_ok=True)
    rep = []
    for n in names:
        rep.append(run(n))
        (OUT / "report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
        print(json.dumps({k: v for k, v in rep[-1].items() if k not in ("screen_diff_in_window_region", "screen_during_vs_app_grab")}), flush=True)
    return 0 if all(r["pass"] for r in rep) else 1


if __name__ == "__main__":
    sys.exit(main())
