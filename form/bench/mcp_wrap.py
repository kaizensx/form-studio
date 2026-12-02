"""Start Form Studio's MCP server and record its peak memory (H8), passing stdio through untouched.

    python -m form.bench.mcp_wrap <peak.json> -- <command ...>

The child inherits stdin and stdout (the MCP stream) and stderr. Every half second the resident memory of the child
and all its descendants (the kernel worker, FreeCAD) is summed from /proc; the largest sum, the largest single
process and the time are written to <peak.json> when the child ends. Linux only (/proc); elsewhere it writes nothing.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path


def _tree_rss(root: int) -> tuple[int, int, str]:
    """(sum of RSS in bytes, largest RSS, its command) over `root` and its descendants."""
    kids: dict[int, list[int]] = {}
    rss: dict[int, int] = {}
    names: dict[int, str] = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open(f"/proc/{d}/stat", encoding="utf-8", errors="replace") as f:
                st = f.read()
            ppid = int(st[st.rindex(")") + 2:].split()[1])
            with open(f"/proc/{d}/status", encoding="utf-8", errors="replace") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        rss[int(d)] = int(line.split()[1]) * 1024
                        break
            names[int(d)] = st[st.index("(") + 1:st.rindex(")")]
            kids.setdefault(ppid, []).append(int(d))
        except (OSError, ValueError, IndexError):
            continue
    total, top, top_name, todo = 0, 0, "", [root]
    while todo:
        p = todo.pop()
        r = rss.get(p, 0)
        total += r
        if r > top:
            top, top_name = r, names.get(p, "")
        todo += kids.get(p, [])
    return total, top, top_name


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    out = Path(argv[0])
    cmd = argv[argv.index("--") + 1:]
    child = subprocess.Popen(cmd)
    peak = {"tree_bytes": 0, "process_bytes": 0, "process": "", "at_s": 0.0, "samples": 0}
    t0 = time.time()
    done = threading.Event()

    def sample():
        while not done.is_set():
            if os.path.isdir("/proc"):
                total, top, name = _tree_rss(child.pid)
                peak["samples"] += 1
                if total > peak["tree_bytes"]:
                    peak.update(tree_bytes=total, at_s=round(time.time() - t0, 1))
                if top > peak["process_bytes"]:
                    peak.update(process_bytes=top, process=name)
            done.wait(0.5)

    threading.Thread(target=sample, daemon=True).start()
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda n, f: child.send_signal(n))
    rc = child.wait()
    done.set()
    peak.update(exit=rc, seconds=round(time.time() - t0, 1))
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(peak), encoding="utf-8")
    except OSError:
        pass
    return rc


if __name__ == "__main__":
    sys.exit(main())
