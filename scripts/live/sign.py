"""Sign the Form Studio Live index (live/v1/index.json) from every line's built.json.

    LIVE_SIGNING_KEY=<seed hex> python scripts/live/sign.py [--root live] [--serial N] [--notice TEXT]

Runs in the live-publish workflow (GitHub Environment live-publish, the owner approves each run), weekly to renew the
expiry (45 days), and by the owner locally. The serial only grows (the app refuses a lower one). The new index must
verify with the public keys in form/live/keys.py before it is written, so a wrong key fails here, not in the app.
LIVE_SIGNING_KEY may hold two seeds (comma separated) during a key rotation: the index then carries both signatures.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from form.live import keys, publish  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=str(ROOT / "live"))
    ap.add_argument("--serial", type=int, default=0, help="default: the published index's + 1")
    ap.add_argument("--notice", default="")
    ap.add_argument("--pubkey", default="", help="check against this public key instead of form/live/keys.py (tests)")
    a = ap.parse_args(argv)
    root = Path(a.root)
    try:
        seeds = publish.seeds_from(os.environ.get("LIVE_SIGNING_KEY", ""))
        serial = a.serial or publish.current_serial(root) + 1
        if serial <= publish.current_serial(root):
            raise publish.BuildError([f"serial {serial} is not above the published {publish.current_serial(root)}"])
        body = publish.index_body(root, serial, notice=a.notice)
        check = tuple(k.strip().lower() for k in a.pubkey.split(",") if k.strip()) or keys.LIVE_PUBKEYS
        env = publish.sign_index(body, seeds, check)
    except (publish.BuildError, ValueError) as e:
        print(f"error: {e}")
        return 1
    p = publish.write_index(root, env)
    print(f"signed {p} (serial {serial}, {len(env['sigs'])} signature(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
