"""form live status | refresh | off | on   (JSON out). docs/SETUP_AND_UPDATES.md › Form Studio Live."""
from __future__ import annotations

import json
import sys


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0] if argv else "status"
    from .. import config
    from . import refresh, status
    cfg = config.load()
    if cmd in ("-h", "--help"):
        print(__doc__)
        return 0
    if cmd == "status":
        out = status(cfg)
    elif cmd == "refresh":
        out = refresh(cfg, force=True)
    elif cmd in ("off", "on"):
        from .. import config_edit
        try:
            config_edit.set_values(cfg, {"updates.live": cmd == "on"})
        except config_edit.ConfigError as e:
            print(json.dumps({"error": {"message": e.message, "hint": e.hint}}, indent=1))
            return 2
        out = status(config.load())
    else:
        print(json.dumps({"error": {"message": f"Unknown: form live {cmd}", "hint": "form live status|refresh|off|on"}}))
        return 2
    print(json.dumps(out, indent=1, ensure_ascii=False, default=str))
    return 0
