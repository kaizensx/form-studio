"""Run one of Form Studio's tools once, with the arguments a conversation kept for it.

    python -m form.retry_call <call.json>          # {"name": "measure", "args": {...}}

The conversation's Retry on a failed step (form/chat.py retry_call) starts this in a process of its own, with the
same environment an agent's MCP server gets (FORM_DATA, FORM_CONFIG, FORM_CONVERSATION): the call runs through the
real tool, exactly as the agent's did. Prints one line of JSON: {"ok": bool, "text": str}."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path


def run(name: str, args: dict) -> dict:
    from . import mcp_server
    srv = mcp_server.build()

    async def go():
        try:
            res = await srv.call_tool(name, args)
        except Exception as e:                               # noqa: BLE001  (a ToolError: its message is the answer)
            return {"ok": False, "text": str(e)}
        sc = getattr(res, "structured_content", None) or getattr(res, "structuredContent", None)
        if sc is not None:
            text = json.dumps(sc.get("result", sc) if isinstance(sc, dict) else sc, default=str)
        else:
            text = "".join(getattr(c, "text", "") for c in getattr(res, "content", res) or [])
        err = bool(getattr(res, "is_error", False) or getattr(res, "isError", False))
        return {"ok": not err, "text": text}
    return asyncio.run(go())


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__)
        return 2
    try:
        spec = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
        name, args = str(spec["name"]), spec["args"]
        if not isinstance(args, dict):
            raise ValueError("args is not an object")
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(json.dumps({"ok": False, "text": f"The call could not be read: {e}"}))
        return 1
    out = run(name, args)
    print(json.dumps(out, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
