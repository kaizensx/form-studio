"""`python -m form.recon.learned`: status, or download the CAD-Recode weights after the licence is accepted.

    python -m form.recon.learned status
    python -m form.recon.learned download --accept-licence cc-by-nc-4.0 [--dir FOLDER]

The download is what a source checkout's install runs (`form install recon.learned`) after showing the size and the
licence. It refuses to start unless `--accept-licence` names the model's licence. Files come only from Form Studio's
module mirror, pinned in the lock by size and SHA-256 (the weights in two parts, joined and checked as a whole), and
are moved into place only when all of them are there.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import ENGINE_ID, LICENCE, LICENCE_ID, LICENCE_URL, REPO, REVISION, SIZE, TOKENIZER_REPO, model_dir, status


class _Echo:
    def __init__(self, echo):
        self.say = echo

    def cancelled(self) -> bool:
        return False


def download(folder: Path, echo=print) -> dict:
    """The weights and tokenizer files the lock pins, from Form Studio's module mirror (form/modules/data.py)."""
    from ...modules import data
    info = data.install(ENGINE_ID, Path(folder), _Echo(echo))
    return {"model": REPO, "revision": REVISION, "tokenizer": TOKENIZER_REPO, "licence": LICENCE, **info}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m form.recon.learned", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    d = sub.add_parser("download")
    d.add_argument("--accept-licence", default="", help=f"must be {LICENCE_ID}: {LICENCE} ({LICENCE_URL})")
    d.add_argument("--dir", default=None)
    a = ap.parse_args(argv)
    if a.cmd == "status":
        print(json.dumps(status(), indent=1))
        return 0
    if a.accept_licence.strip().lower() != LICENCE_ID:
        print(f"{REPO} is licensed {LICENCE} ({LICENCE_URL}) and is {SIZE}.\n"
              f"Nothing was downloaded. To accept the licence and download, pass --accept-licence {LICENCE_ID}.",
              file=sys.stderr)
        return 2
    folder = Path(a.dir).expanduser() if a.dir else model_dir()
    print(f"Downloading {REPO} ({SIZE}; licence {LICENCE}) to {folder}", file=sys.stderr)
    info = download(folder, echo=lambda s: print(s, file=sys.stderr, flush=True))
    print(json.dumps({"downloaded": str(folder), **info}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
