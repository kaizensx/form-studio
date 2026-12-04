"""A heartbeat for every MCP tool call: while a call runs and has said nothing for HEARTBEAT_S, the client gets a
progress notification saying what the engine is doing and for how long.

    tool = heartbeat(tool)        # form/mcp_server._timed_tools wraps every tool with it

MCP clients give up on a call that sends "no response or progress" for a while (Claude Code: 1800 s by default, and
less when configured): a texture on a large mesh sent nothing for 1800 s and was aborted (t11g). A progress
notification resets that clock, so a long call that is working is never taken for a dead one. The text comes from
the tool's own last report, or from form/progress.now() (the kernel call or pipeline step the process waits on).

A tool that already takes a Context gets the heartbeat on it; any other tool gets a hidden Context parameter the
SDK fills (it is not part of the tool's input schema). Progress values only rise: the tool's own reports are
tracked, and a heartbeat adds a little to the last value. Nothing is sent when the client did not ask for progress
(no progress token): the SDK drops it.
"""
from __future__ import annotations

import functools
import inspect
import time
import typing

import anyio

HEARTBEAT_S = 10.0
HIDDEN = "form_heartbeat_ctx"          # the SDK refuses a parameter that starts with "_"


def _now_text(elapsed: float, last: str) -> str:
    try:
        from . import progress
        snap = progress.now()
        w, step = snap.get("waiting") or {}, snap.get("step") or {}
        what = w.get("text") or step.get("label") or ""
        if w.get("limit"):
            what += f" ({w.get('s', 0):.0f} s of up to {w['limit']:.0f} s)"
    except Exception:                                    # noqa: BLE001 - a heartbeat never fails a call
        what = ""
    what = what or last or "working"
    return f"Still working after {elapsed:.0f} s: {what}"


async def run_with_heartbeat(ctx, call, every: float | None = None):
    """Await call() while sending a progress notification on ctx whenever the call has been silent for `every`
    (default HEARTBEAT_S)."""
    every = HEARTBEAT_S if every is None else every
    try:
        session = ctx.request_context.session
        own = session.report_progress
    except Exception:                                    # noqa: BLE001 - no request: nothing to keep alive
        return await call()
    t0 = time.monotonic()
    state = {"t": t0, "p": 0.0, "total": None, "text": ""}

    async def tracked(progress, total=None, message=None):
        state.update(t=time.monotonic(), p=max(state["p"], float(progress)), total=total, text=message or state["text"])
        await own(progress, total, message)

    try:
        session.report_progress = tracked                # the tool's own reports keep the value and the clock
        patched = True
    except Exception:                                    # noqa: BLE001
        patched = False

    async def beat():
        while True:
            await anyio.sleep(min(1.0, every))
            now = time.monotonic()
            if now - state["t"] < every:
                continue
            total, p = state["total"], state["p"]
            p = p + ((total - p) * 0.01 if total else 1.0)
            state.update(t=now, p=p)
            try:
                await own(p, total, _now_text(now - t0, state["text"]))
            except Exception:                            # noqa: BLE001 - the client went away: the call goes on
                return

    out, err = None, None
    try:
        async with anyio.create_task_group() as tg:
            tg.start_soon(beat)
            try:
                out = await call()
            except Exception as e:                       # noqa: BLE001 - raised again outside the task group
                err = e
            finally:
                tg.cancel_scope.cancel()
    finally:
        if patched:
            try:
                session.report_progress = own
            except Exception:                            # noqa: BLE001
                pass
    if err is not None:
        raise err
    return out


def heartbeat(fn):
    """fn (an async tool function) with a heartbeat (see the module's doc). A function whose annotations cannot be
    read, or that is not async, is returned as it is."""
    if not inspect.iscoroutinefunction(fn):
        return fn
    from mcp.server.mcpserver import Context
    from mcp.server.mcpserver.utilities.context_injection import find_context_parameter
    try:
        hints = typing.get_type_hints(fn)
        sig = inspect.signature(fn)
    except Exception:                                    # noqa: BLE001
        return fn
    own = find_context_parameter(fn)

    @functools.wraps(fn)
    async def run(*a, **kw):
        ctx = kw.get(own) if own else kw.pop(HIDDEN, None)
        if ctx is None:
            return await fn(*a, **kw)
        return await run_with_heartbeat(ctx, lambda: fn(*a, **kw))

    params = [p.replace(annotation=hints.get(p.name, p.annotation)) for p in sig.parameters.values()]
    if not own:
        params.append(inspect.Parameter(HIDDEN, inspect.Parameter.KEYWORD_ONLY, default=None, annotation=Context))
    run.__signature__ = sig.replace(parameters=params, return_annotation=hints.get("return", sig.return_annotation))
    run.__annotations__ = {**hints, **({} if own else {HIDDEN: Context})}
    return run
