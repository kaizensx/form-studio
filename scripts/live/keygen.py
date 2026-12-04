"""Make a Form Studio Live signing key (the owner runs this once per key, on their own computer).

    python scripts/live/keygen.py --kind live --out ~/form-live-signing.key
    python scripts/live/keygen.py --kind root --out ~/form-live-root.key

Writes the private seed (64 hex digits) to --out, mode 600, never overwriting a file, and prints only the public key.
Then put the public key in form/live/keys.py (LIVE_PUBKEYS or ROOT_PUBKEYS). The live key's file content becomes the
secret LIVE_SIGNING_KEY of the GitHub Environment live-publish; the root key never leaves the owner's computer
(scripts/live/sign_root.py reads it there). The private key is never printed.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from form.live import publish  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--kind", choices=("live", "root"), required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        pub = publish.keygen(Path(a.out))
    except FileExistsError as e:
        print(e)
        return 1
    print(f"private seed written to {Path(a.out).expanduser()} (mode 600; not shown)")
    print(f"public key ({'LIVE_PUBKEYS' if a.kind == 'live' else 'ROOT_PUBKEYS'} in form/live/keys.py): {pub}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
