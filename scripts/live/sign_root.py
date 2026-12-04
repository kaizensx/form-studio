"""Sign a line's install recipe changes with the root key (owner only, on the owner's own computer, never in CI).

    python scripts/live/sign_root.py --line 1.1 --serial N --key ~/form-live-root.key [--root live]

Reads live/lines/<line>/recipes.json ({"ops": [...]}) and writes live/lines/<line>/recipes.signed.json, which is
committed. The signature is bound to the pack serial N and the line's app range, so it cannot be replayed into another
pack: build the line with the same --serial. Only operations that add no command and no host are accepted: disable
(with a reason), order, note, and open_url (another page on the same host as the method's own).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from form.live import keys, publish  # noqa: E402
from form.live import verify as V  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--line", required=True)
    ap.add_argument("--serial", type=int, required=True)
    ap.add_argument("--key", required=True, help="the root key file scripts/live/keygen.py --kind root wrote")
    ap.add_argument("--root", default=str(ROOT / "live"))
    ap.add_argument("--pubkey", default="", help="check against this public key instead of form/live/keys.py (tests)")
    a = ap.parse_args(argv)
    d = Path(a.root) / "lines" / a.line
    try:
        meta = json.loads((d / "line.json").read_text(encoding="utf-8"))
        ops = json.loads((d / "recipes.json").read_text(encoding="utf-8")).get("ops") or []
        seed = publish.seeds_from(Path(a.key).expanduser().read_text(encoding="utf-8"))[0]
        check = tuple(k.strip().lower() for k in a.pubkey.split(",") if k.strip()) or keys.ROOT_PUBKEYS
        env = publish.sign_recipes(ops, a.serial, V.app_range(meta.get("app")), seed, check)
    except (OSError, ValueError, IndexError, publish.BuildError, V.LiveError) as e:
        print(f"error: {e}")
        return 1
    (d / "recipes.signed.json").write_text(json.dumps(env, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {d / 'recipes.signed.json'} ({len(ops)} operation(s), serial {a.serial})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
