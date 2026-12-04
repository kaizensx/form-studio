"""Try a Form Studio Live line locally before publishing: build it, sign it with a throwaway test key, read it the way
the app does (file://) for an app version, and print what each hook would return.

    python scripts/live/try.py --line 1.1 [--version 1.1.0] [--keep DIR]

Nothing is published and the real keys are not used: the pack is signed with a key made for this run, which the app
accepts only for a file:// index (form/live/keys.py). With --keep the built files stay in DIR, and the lines printed
at the end start the installed app on them (FORM_LIVE_URL, FORM_LIVE_PUBKEY).
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from form.live import publish  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--line", required=True)
    ap.add_argument("--version", default="")
    ap.add_argument("--root", default=str(ROOT / "live"))
    ap.add_argument("--keep", default="", help="build into this folder and keep it")
    a = ap.parse_args(argv)
    work = Path(a.keep).resolve() if a.keep else Path(tempfile.mkdtemp(prefix="form-live-try-"))
    try:
        live = work / "live"
        shutil.copytree(Path(a.root) / "lines" / a.line, live / "lines" / a.line, dirs_exist_ok=True)
        if (Path(a.root) / "surfaces").is_dir():
            shutil.copytree(Path(a.root) / "surfaces", live / "surfaces", dirs_exist_ok=True)
        (live / "lines" / a.line / "built.json").unlink(missing_ok=True)
        seed = secrets.token_bytes(32)
        pub = publish.public_key(seed)
        rep = publish.build(live, a.line, 1)
        publish.write_index(live, publish.sign_index(publish.index_body(live, 1), [seed], (pub,)))
        url = (live / "v1" / "index.json").as_uri()
        os.environ.update(FORM_LIVE_URL=url, FORM_LIVE_PUBKEY=pub, FORM_LIVE_DEV="1",
                          FORM_DATA=str(work / "data"), FORM_NO_UPDATE_CHECK="")
        import form.live as L
        from form.live import overlay
        if a.version:
            L.version = lambda: a.version                 # read as that app version
        cfg = {"data": {"dir": str(work / "data")}, "updates": {"check": True, "live": True}}
        st = L.refresh(cfg, force=True)
        secs = (L.pack(cfg) or {}).get("sections", {})
        out = {"build": rep, "status": st, "remedies": [], "guidance": sorted(secs.get("guidance") or {}),
               "instructions_append": overlay.instructions_append(), "prompt_append": overlay.prompt_append(),
               "materials": secs.get("materials") or {}, "pointers": secs.get("pointers") or {},
               "recipes": secs.get("recipes") or []}
        for r in secs.get("remedies") or []:
            out["remedies"].append({"id": r["id"], "mode": r["mode"], "surface": r["match"]["surface"],
                                    "action": r["action"], "message": r["message"]})
        print(json.dumps(out, indent=1, ensure_ascii=False, default=str))
        if a.keep:
            print(f"\nRun the app on it:\n  FORM_LIVE_URL={url} FORM_LIVE_PUBKEY={pub} FORM_LIVE_DEV=1 form app")
        return 0
    except publish.BuildError as e:
        print("\n".join(f"error: {p}" for p in e.problems))
        return 1
    finally:
        if not a.keep:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
