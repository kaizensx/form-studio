"""FORM over the Model Context Protocol.

Any MCP client (Claude Code, Codex, Gemini CLI, Cursor, ...) drives the same
deterministic engine the app uses. The agent proposes; Form Studio builds, measures,
checks, exports (and, for a design made for printing, slices) and keeps the record. Release approval is
deliberately not a tool: it needs a person, in the app.

Run:  form-mcp            (stdio; what agents launch)
      form-mcp --no-bench (no local web page)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from pathlib import Path
from typing import Any

import anyio
from mcp.server.mcpserver import Context, Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations

from . import __version__, advisor, config, mcp_toolsets
from . import render as rendering
from .digest import impact_digest, job_digest
from .digest import digest as _digest
from .recipes.base import RecipeError
from .studio import H, Studio, StudioError
from .formats import extensions as _format_exts

MESH_EXTS = _format_exts("mesh", "pointcloud")      # meshes and scans: preflighted when fetched (form/formats.py)

INSTRUCTIONS = """\
Form Studio is an AI CAD studio: it designs parts, products and mechanisms as real, editable CAD and keeps an honest
record of what is known. 3D printing is optional: off unless form_overview says has_printer.

One workflow. Design it yourself: design_guide (a short quick start) -> write the code -> create_design. It is built
at once and returns a six-view sheet and a section: look at them (render for another view). Change it with
edit_design ops (one feature, helper or parameter per op, set_param for a value; never resend the file). Before you
say it is done: verify(project). Recipes are only for standard parts (gridfinity, pegboard, hose adapters, test
coupons). Only for purpose "print": run_pipeline, then the release tools.

Done means verify(project) says done: true. Otherwise say every item of its "open" list in your reply (a FAIL,
checks not run, a proof row UNPROVEN or still measuring, a skipped feature, a craft fallback, stale exports, a check
that timed out) or fix it. get_project returns the same done and open. Never call a design done over an open item.

The tools named here are listed up front. The rest are found by tool search (a result or a guide names the one to
call), in packs: design (recipes, values, sketches, repairs, revisions,
refinement), concepts, mesh (meshes, scans, photos, documents, links), strength, board, cam, drawing, print, game,
texture, assembly, makers, export, project (knowledge, releases, setup).

Rules:
- Units: mm, degrees, grams. Pass expect_head.
- File paths in your reply: the full absolute path as a result gives it, never shortened ("…/data/..." names no file).
- Provenance is evidence: "measured" only for a number the user measured and gave. Never invent physical results;
  physical results are recorded only as the user reports them. A slice is a simulation; fit yield is a model.
- You cannot approve a release: it returns a link for the user. Nothing here starts a print.
- Every design has a purpose, "print" or "model" (get_project says). For a model never ask about a printer, slicer,
  filament or orientation. A "Purpose:" line in the message is binding.
- Ask only what changes fit, load or safety and you cannot look up: ask_user, one at a time, at most three a task
  (a dimension: the ask-measurement tool, design pack).
- A new idea, not a specification: 3-4 structurally different concepts (concepts pack); then stop for the pick.
- Anything the person brings (mesh, STEP, photo, sketch, PDF, link): triage(source) first and take its route. A mesh
  to make editable: reconstruction (mesh pack); report its measured distance as is.
- A refusal's hint names the next call; never repeat a failed call unchanged. A build that fails: apply the
  diagnosis' first fix (design_guide(topic="recovery")).
- One feature per independent operation. Numbers you write in a feature become parameters (lift).
- Specified numbers in the request: design_brief first. It reads them into a contract and returns its audit at the
  top: settle audit.settle_first with the person before code. The proof sheet then measures each requirement.
- Complex sources (lofts, sweeps, an assembly, textures, long files) are built and come back with advice: build
  skeleton first, one feature per edit_design insert; plan_design is optional; critique a styled form.
- One request makes one design. A second create_design says its relation (replaces, part_of, alternative, new).
- Nothing refines a design unless asked: refinement proposals are measured and drawn; apply only the ones you pick.
- "Will it hold?": a strength study (strength pack); quote its evidence and lower safety factor; not converged
  means none.
- Photos: scale from a reference (bank card 85.60 x 53.98 mm); sizes stay assumed until measured.
- get_project's knowledge holds what earlier conversations settled; record the person's decisions (project pack).
- Guides: design_guide(topic="index") lists them with when; read one when you need it, not all.
"""

#: form_overview's "workflow": which calls a kind of request starts with. A result may name a tool that is not loaded
#: up front (the instructions say the rest are found by tool search or load_tools); everything longer is a guide
#: (design_guide(topic="index")).
OVERVIEW_WORKFLOW = {
    "a part or product": "design_guide (quick start) -> write the code -> create_design; look at the sheet it returns",
    "a specification with numbers": "design_brief (its audit comes first: settle it) -> create_design(plan=<brief id>)",
    "a new idea, construction open": "propose_concepts with 3-4 structurally different concepts, then stop: the "
                                     "person picks",
    "a standard part (gridfinity, pegboard, hose adapter, test coupon)": "create_project from its recipe",
    "a file, photo, drawing or link": "triage(source), then the route it names",
    "a change to a design": "get_design_source once, then edit_design ops (values: preview_change, commit_change); "
                            "pass expect_head",
    "a build that failed": 'the diagnosis\' first fix, or repair_feature; design_guide(topic="recovery")',
    "before saying it is done": "verify(project): done must be true, or say each open item",
    "one design per conversation": "a second create_design says its relation to the design in front: replaces, "
                                   "part_of, alternative or new",
    "guides": 'design_guide(topic="index") lists every guide with when to read it',
}

# Optional modules that add tools or abilities, said up front in form_overview so an agent plans with what is here
# instead of finding out when a tool refuses (the agent audit: a strength study was planned, then refused "not installed").
MODULE_IDS = ("parts", "fea", "blender", "freecad", "openscad", "recon.cadfit", "recon.learned", "game.coacd",
              "robot.mujoco", "kicad", "freerouting", "exemplars.cadevolve", "exemplars.library", "exemplars.library.study")


def _modules(cfg: dict) -> dict:
    """{"ready": [...], "not_installed": [...], "note"} for the optional modules, each {id, label, gives}."""
    try:
        from . import installer
        rows = installer.survey(cfg, only=list(MODULE_IDS))
    except Exception as e:                                  # noqa: BLE001 - the overview never fails on a module check
        return {"note": f"Could not check the modules: {e}"}
    ready, missing = [], []
    for r in sorted(rows, key=lambda r: MODULE_IDS.index(r["id"])):
        (ready if r["status"] == "ok" else missing).append({"id": r["id"], "label": r["label"], "gives": r["why"]})
    return {"ready": ready, "not_installed": missing,
            "note": "Plan with the ready modules. A tool that needs one that is not installed refuses and says how to get "
                    "it: tell the person what it would add (Settings › Modules installs it); install_software only after "
                    "they agree."}


S: dict[str, Any] = {"studio": None, "bench": {"url": None}, "lock": threading.Lock()}


MEASURE_EXAMPLE = ('Each point is [x, y, z] in millimetres in the design frame. Examples: measure(project="p1", '
                   'from_point=[0, -55.75, 0], to_point=[0, 55.75, 0]) for the distance between two points; '
                   'measure(project="p1", at=[-18, -43.25, 4]) for what is at one point (face, edge, a hole\'s diameter). '
                   'For a reference mesh, use analyze_reference instead.')


def _measure_usage(from_point, to_point) -> str:
    """What was wrong with a measure call, said so the next call is right."""
    if (from_point is None) != (to_point is None):
        given = "from_point" if from_point is not None else "to_point"
        return f"measure got {given} but not the other point: give both from_point and to_point, or only at."
    return "measure needs a point: at=[x, y, z] (what is there), or from_point and to_point (the distance between them)."


def _where() -> tuple:
    """What the cached Studio was made from: the data folder and the config file the environment names."""
    return os.environ.get("FORM_DATA"), os.environ.get("FORM_CONFIG")


def studio() -> Studio:
    """The server's one Studio. It is made again when FORM_DATA or FORM_CONFIG names another place than the one it
    was made for (`form tool` and tests in one process point the same module at different data folders), so a call
    never reaches a folder that is not the one configured, or one that was deleted."""
    with S["lock"]:
        if S["studio"] is not None and S.get("where") != _where():
            old, S["studio"] = S["studio"], None
            try:
                old.kernel.stop()
            except Exception:  # noqa: BLE001  (a worker that already ended)
                pass
        if S["studio"] is None:
            S["studio"] = Studio(config.load())
            S["where"] = _where()
        return S["studio"]


def _bench(path: str = "") -> str | None:
    url = S["bench"].get("url")
    return f"{url}/{path}" if url else None


MESSAGE_MAX = 1200          # characters of an error's message a tool returns: a refusal is short and names what to do
REPEAT_S = 900.0            # the same refusal again within this time is said to be the same

import contextvars as _cv
#: the tool being called and a digest of its arguments: a refusal repeats only for the same call (form/mcp_server.py)
_CALL: _cv.ContextVar[str] = _cv.ContextVar("form_mcp_call", default="")
#: that call's arguments, for the cheaper next calls of a timeout (form/recovery.py)
_ARGS: _cv.ContextVar[dict] = _cv.ContextVar("form_mcp_args", default={})


def _fail(e: StudioError) -> ToolError:
    """An engine error as a tool error: the message, the hint, the details. A message longer than MESSAGE_MAX is cut
    (a design that raises its own long text does not fill the conversation), and a refusal that comes back unchanged
    says so, so the same call is not tried a third time."""
    pub = e.public()
    msg = str(pub.pop("message"))
    hint = pub.pop("hint", "")
    if len(msg) > MESSAGE_MAX:
        cut = len(msg) - MESSAGE_MAX
        msg = msg[:MESSAGE_MAX].rstrip() + f"… ({cut:,} more characters cut)"
        hint = (hint + " " if hint else "") + ("An exception is not a way to print from a design: return the solid, and "
                                              "read what the build says in the tool's result (notes, checks, proof). "
                                              "For an API, read design_guide(topic=...).")
    if pub.get("kind") == "timeout":                 # the cheaper next calls, and this call remembered (form/recovery.py)
        from . import recovery
        call = _CALL.get()
        tool = call.split(":", 1)[0]
        nexts = recovery.next_calls(tool, _ARGS.get(), pub, pub.get("size"))
        msg = msg + " " + recovery.text(nexts, pub.get("competing"))
        pub["next"] = nexts
        recovery.remember(call, msg, nexts, pub.get("competing"), tool)
    extra = {k: v for k, v in pub.items() if v not in (None, [], "")}
    details = json.dumps(extra, default=str) if extra else ""
    if len(details) > 4 * MESSAGE_MAX:
        details = details[:4 * MESSAGE_MAX] + "…"
    seen = S.setdefault("refusals", {})
    now = time.time()
    for k in [k for k, (_n, t) in seen.items() if now - t > REPEAT_S]:
        del seen[k]
    key = _CALL.get() + "\x00" + msg          # the same tool with the same arguments, refused the same way
    n = seen.get(key, (0, now))[0] + 1
    seen[key] = (n, now)
    again = (f"\nThis is the same refusal as {'before' if n == 2 else f'the last {n - 1} times'}: the same call will fail "
             "again. Do what the hint says, or change the input.") if n > 1 else ""
    return ToolError(msg + (f"\nHint: {hint}" if hint else "") + again + (f"\nDetails: {details}" if details else ""))


async def _run(fn, *a, **kw):
    """Run blocking engine work off the event loop; turn engine errors into tool errors."""
    def call():
        try:
            return fn(*a, **kw)
        except StudioError as e:
            raise _fail(e)
        except RecipeError as e:                      # a refusal with its reason (a sketch, a design's own check)
            pub = e.public()
            raise _fail(StudioError(pub.pop("message"), pub.pop("hint", ""),
                                    **{k: v for k, v in pub.items() if v}))
        except Exception as e:
            from . import crash                       # an unexpected error: a problem report (form/crash.py)
            crash.record_exception(e, "mcp")
            try:
                e._form_recorded = True               # _explained does not record it twice
            except Exception:                         # noqa: BLE001 - an exception type without a __dict__
                pass
            raise
    return await anyio.to_thread.run_sync(call)


def _progress_reporter(st, project: str | None, ctx, kind: str = "look", every_s: float = 3.0):
    """on_progress for a long kernel op ({"text", "fraction"}, form/kernel.py report): the MCP client's progress
    notification for each, and a line in the activity log at most every every_s (what the app and agents read)."""
    said = [0.0]

    def progress(d):
        if not isinstance(d, dict) or d.get("kind") not in (None, "op_progress") or not d.get("text"):
            return
        if time.time() - said[0] >= every_s:
            said[0] = time.time()
            try:
                st.activity(project, kind, str(d["text"])[:300], by="engine", fraction=d.get("fraction"))
            except Exception:                         # noqa: BLE001 - a log line never breaks the work
                pass
        if ctx is not None:
            try:
                anyio.from_thread.run(ctx.report_progress, float(d.get("fraction") or 0.0), 1.0, str(d["text"]))
            except Exception:                         # noqa: BLE001
                pass
    return progress


def _file_arg(arg: str) -> Path | None:
    """project_or_file: the file it names (quotes and file:// taken off), None for a project id. A path that is not
    there is refused as a missing file, never looked up as a project ("Unknown project." would hide the typo)."""
    from . import formats
    s = formats.clean_path(arg)
    src = Path(s).expanduser()
    if src.suffix and src.is_file():
        return src
    if formats.looks_like_path(s) or src.is_absolute():
        if src.is_dir():
            raise StudioError(f"{src} is a folder, not a file.", "Give one mesh file in it, or files=[paths] for the "
                              "parts of one product.")
        raise StudioError(f"There is no file at {src}.", "Give the absolute path of the mesh file (for example "
                          "/Users/me/Downloads/part.stl or C:\\Users\\me\\Downloads\\part.stl); a project id "
                          "reconstructs that project's imported mesh.")
    return None


def _origin(ctx: Context | None) -> str:
    """Who made a change: "agent:<client name>". On 2026-07-28 every request carries the client's info in its own
    `_meta` (there is no session to remember it); a handshake-era client said it once in `initialize`. Neither:
    "agent"."""
    from mcp_types import CLIENT_INFO_META_KEY
    from mcp_types.version import MODERN_PROTOCOL_VERSIONS
    try:
        info = (ctx.request_context.meta or {}).get(CLIENT_INFO_META_KEY)
        name = info.get("name") if isinstance(info, dict) else getattr(info, "name", None)
        if isinstance(name, str) and name.strip():
            _client(name)
            return f"agent:{name.strip()}"
    except Exception:
        pass
    try:
        if ctx.protocol_version not in MODERN_PROTOCOL_VERSIONS:      # handshake era: the initialize request said it
            _client(ctx.session.client_params.client_info.name)
            return f"agent:{ctx.session.client_params.client_info.name}"
    except Exception:
        pass
    return "agent"


def _client(name) -> None:
    """The MCP client by product id, once per process (form/usage_app.py MCP_CLIENTS); never its name."""
    try:
        from . import usage_app
        usage_app.mcp_client(str(name or ""))
    except Exception:
        pass


BENCH_OPENED = ".bench-opened"      # in the data folder: when a bench page was last opened on its own (any process)
BENCH_REOPEN_S = 6 * 3600           # an agent's session: one page opened by itself per data folder, not one per process


def claim_bench_open(root, now: float | None = None) -> bool:
    """True for the one MCP server of a data folder that may open the bench page by itself now. An agent app often
    starts two or more Form Studio servers at once (Antigravity started two on Windows), each with its own memory: each
    opened a browser page, and the two pages fought over one design (owner feedback 12-05). A marker made with
    O_EXCL settles it across processes; a marker older than BENCH_REOPEN_S is an earlier session and is replaced."""
    import time as _t
    from pathlib import Path
    f, now = Path(root) / BENCH_OPENED, _t.time() if now is None else now
    try:
        if f.exists() and now - f.stat().st_mtime < BENCH_REOPEN_S:
            return False
        f.unlink(missing_ok=True)
        fd = os.open(str(f), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except OSError:                    # another process made it a moment ago (or the folder is read-only): not ours
        return False
    try:
        os.write(fd, str(os.getpid()).encode())
    finally:
        os.close(fd)
    return True


def act(pid, kind: str, text: str, ctx=None, **extra):
    """Tell the bench what the agent is doing; open it the first time there is something to show. Once per data
    folder and session, whatever number of servers the agent app started (claim_bench_open), and never for a run of
    Form Studio's own chat: the app shows that run itself."""
    st = studio()
    st.activity(pid, kind, text, by=_origin(ctx).replace("agent:", "") or "agent", **extra)
    url = S["bench"].get("url")
    if (url and pid and not str(pid).startswith("draft-") and not S.get("opened") and not os.environ.get("FORM_CONVERSATION")
            and st.cfg.get("bench", {}).get("auto_open", True)):
        S["opened"] = True
        if not claim_bench_open(st.root):
            return
        try:
            webbrowser.open(f"{url}/#p={pid}")
        except Exception:
            pass


def _partial_line(info: dict) -> str:
    from .studio import _partial_text
    return _partial_text(info)


def _refine_after(st, pid: str | None, ctx=None, refine: str | None = None) -> dict | None:
    """Start the automatic refinement of a design that was just built (form/refine/jobs.py) when the person turned
    it on in Settings or it was asked for this design (refine="on"), and say so in the result. None otherwise: off
    is the default, and nothing lands on a design unless someone asked."""
    if not pid:
        return None
    from .refine import jobs
    jid = jobs.after_design(st, pid, _origin(ctx), refine)
    if not jid:
        return None
    return {"state": "running", "job": jid,
            "note": "Automatic refinement is on for this design (Settings or refine=\"on\"): it runs in the "
                    "background and lands one new revision \"Refined: N changes\" only when every check, the brief's "
                    "requirements and the faces of your features hold. refine_design(project, action=\"status\") "
                    "follows it; action=\"undo\" takes changes out; action=\"off\" stops it for this design."}


def _refine_asked(st, pid: str, ctx=None, refine: str = "off") -> dict | None:
    """create_design's refine=: "on" turns automatic refinement on for this design (and starts it now); "auto" follows
    the person's Settings; "off" (the default) starts nothing, so the agent's design is what it wrote."""
    if refine == "on":
        from .refine import jobs
        jobs.set_project(st, pid, "on")
        return _refine_after(st, pid, ctx)
    if refine == "auto":
        return _refine_after(st, pid, ctx)
    return None


def _doc(st: Studio, project: str, kind: str, result, **kw):
    """result kept as a document in the design's outputs folder (form/outputs.py attach); its paths in "document"."""
    from . import outputs
    return outputs.attach(st, project, kind, result, **kw)


def _deliver_result(st: Studio, project: str, what: str, result, **kw):
    """The take-away files of a result of form/outputs.py SETS delivered the same way the CLI and the app do."""
    from . import outputs
    return outputs.deliver_result(st, project, what, result, **kw)


def _deliver(st: Studio, project: str, kind: str, result, files, **kw):
    """A tool's take-away files delivered into the design's outputs folder (form/outputs.py deliver); their paths in
    result["delivered"]. A dict result gets the key; for any other result the delivered dict (or why not) is
    returned."""
    from . import outputs
    if isinstance(result, dict):
        return outputs.deliver(st, project, kind, result, files, **kw)
    return outputs.deliver_files(st, project, kind, files, **kw)


def _made(pid: str | None, tool: str, role: str = "made", group: str | None = None, family: bool = True,
          deliver: bool = True) -> None:
    """Record a design this tool made, picked, copied or reconstructed in the conversation this server works for
    ($FORM_CONVERSATION, set by Form Studio's chat): it is listed in the conversation's designs and put in front, and
    the second and later designs one request makes join the first one's family. Outside Form Studio's chat (no
    conversation) nothing is recorded. Every tool in conversations.CREATOR_TOOLS calls this. deliver=False (the caller
    was asked for run=False) records the design without starting its files: an explicit "do not run" is kept."""
    from . import conversations
    try:
        conversations.made(studio().root, pid, role, tool, group=group, family=family)
    except Exception:                               # the design exists either way; linking never fails a tool
        pass
    if pid and role != "concept" and deliver:       # a design made is a design delivered: its files are written
        from . import outputs                       # without being asked (form/outputs.py)
        outputs.ensure(studio(), pid, quiet_s=_quiet_s())


def _front() -> str | None:
    """The live design in front of this server's conversation, if any."""
    from . import conversations
    cid = conversations.env_conversation()
    if not cid:
        return None
    try:
        meta = conversations.Conversations(studio().root).meta(cid)
    except conversations.ConversationError:
        return None
    pid = meta.get("project")
    return pid if pid and (studio().root / pid / "project.json").is_file() else None


RELATIONS = ("replaces", "part_of", "alternative", "new")


def _purpose(purpose: str | None) -> str | None:
    """The purpose a design gets: the agent's, else the one the person chose on Home for this chat run (FORM_PURPOSE),
    else None (the person's default, form/purpose.py)."""
    if purpose:
        return purpose
    from . import start
    return start.env_purpose()


# Tools that only make sense for someone who prints (form/capabilities.py "print"). With printing off they are left out
# of form_overview and refuse with PRINTING_OFF: Form Studio is for making things; printing is opt-in.
PRINT_TOOLS = ("choose_printer", "plate_plan", "pack_plate", "print_simulation", "slice_test_piece", "set_print_setup",
               "open_in_slicer")
PRINTING_OFF = ("printing is off; enable it in Settings (Set up for › 3D printing). Form Studio still designs, checks "
                "and exports this as a 3D model (STEP, STL, OBJ, GLB and 3MF).")


def _printing_on() -> bool:
    from . import purpose as purpose_mod
    return purpose_mod.printing(studio().cfg)


def _need_printing() -> None:
    if not _printing_on():
        raise ToolError(PRINTING_OFF)


PROVE_WAIT_S = 3.0          # a tool waits this long for the proof of a brief; longer proofs finish in the background


def digest(st: Studio, pid: str) -> dict:
    """get_project's view of a design. The proof of its brief is measured once per revision (kept under its key), in
    the background: a tool waits PROVE_WAIT_S for it, then answers with "being measured" (a 257-solid assembly took
    longer than its limit on every call and made each commit wait 160 s). A design too large to prove in its sized
    limit is not proved again at that size (form/contract.py too_large); its sheet says so."""
    state = "current"
    try:
        from . import contract
        _sheet, state = contract.prove_soon(st, st.load(pid), PROVE_WAIT_S)
    except StudioError:
        pass
    out = _digest(st, pid, S["bench"].get("url"))
    if state == "running" and isinstance(out.get("proof"), dict) and not out["proof"].get("rows"):
        out["proof"] = {"summary": "Being measured in the background; get_project shows the proof sheet when it is "
                                   "done.", "green": False, "rows": [], "pending": True}
    return _with_done(st, pid, out)


def _with_done(st: Studio, pid: str, out: dict) -> dict:
    """The digest with done and open right after verdict and blocking: whether the design is done, and every item
    still open (form/done.py). An agent says each open item before it calls the design done."""
    from . import done as done_mod
    try:
        dn = done_mod.of(st, pid, out)
    except Exception as e:                            # noqa: BLE001 - never claim done when the answer is unknown
        dn = {"done": False, "open": [{"kind": "unchecked", "text": f"could not tell: {e}", "do": "verify(project)"}]}
    head = {k: out[k] for k in ("verdict", "blocking") if k in out}
    return {**head, "done": dn["done"], "open": dn["open"], **{k: v for k, v in out.items() if k not in head}}


def _quiet_pick(out: dict) -> dict:
    """A picked or sketched add_feature's result without what the agent already knows or does not act on: the ops
    (its own input, written as code), the picked face's query and box, the bounding box before, the features that
    only loaded from their checkpoints. verbose=True keeps all of it."""
    out = {k: v for k, v in out.items() if k != "ops"}
    pk = out.get("picked")
    if isinstance(pk, dict):
        out["picked"] = {k: v for k, v in pk.items() if k not in ("box", "face", "query")}
        if isinstance(pk.get("face"), dict):
            out["picked"]["face_at"] = pk["face"].get("at")
    pv = out.get("preview")
    if isinstance(pv, dict):
        pv = {k: v for k, v in pv.items() if k not in ("edit", "craft_notes") or v}
        if isinstance(pv.get("bbox_mm"), dict):
            pv["bbox_mm"] = pv["bbox_mm"].get("after")
        if isinstance(pv.get("build_log"), list):
            pv["build_log"] = [e for e in pv["build_log"] if e.get("status") != "checkpoint"]
        pv.pop("edit", None)
        out["preview"] = pv
    return out


def build_digest(st: Studio, pid: str, verbose: bool = False) -> dict:
    """What a build tool (create_design, update_design, add_feature, edit_design) says about the design after it:
    a short status by default (form/digest.short), get_project's whole view with verbose=True."""
    from .digest import short
    d = digest(st, pid)
    return d if verbose else short(d)


def _preflight(source: str, values: dict | None, mode: str, before: str | None = None, project: dict | None = None,
               before_values: dict | None = None, tool: str = "create_design") -> list:
    """Run form/preflight.py on a source before any kernel time. mode "block": errors refuse the call, every one
    listed (for an update: only the errors this source introduces); "warn": they are returned, and the override is
    logged for review (form/preflight.py log_override); "off": nothing. Returns the findings that did not block,
    compact; advice said once per design (preflight.ONCE_RULES) only when this source brings it."""
    strict = before is None
    if mode not in ("block", "warn", "off"):
        raise ToolError('preflight is "block" (the default), "warn" or "off".')
    if mode == "off":
        return []
    from . import preflight as pf
    found = pf.check(source, values=values, project=project, strict_values=strict)["findings"]
    errs = [f for f in found if f["severity"] == "error"]
    if before is not None:
        was = pf.check(before, values=before_values, project=project, strict_values=False)["findings"]
        errs = pf.new_findings(errs, was)
        fresh = pf.new_findings(found, was)
        found = [f for f in found if f["rule"] not in pf.ONCE_RULES or f in fresh]
    pid = (project or {}).get("id")
    if errs and mode == "block":
        pf.note_block(pid)
        raise ToolError(pf.message(errs) + "\nHint: nothing was built. Fix every one in the same call. " + pf.WARN_HINT)
    if errs and mode == "warn":
        pf.log_override(studio().root, pid, tool, errs)
    return [{k: f[k] for k in ("rule", "severity", "line", "message", "hint") if f.get(k)} for f in found
            if f["severity"] != "note"]


def _lifted(head: dict, limit: int = 40) -> list:
    """What the code now says where numbers were written: [{feature, from, to, line}], the first `limit`."""
    rows = list(head.get("lifted") or [])
    return rows[:limit] + ([{"more": len(rows) - limit}] if len(rows) > limit else [])


def _proof(st: Studio, pid: str) -> dict | None:
    """The proof sheet of the head as a tool result carries it: one row per requirement."""
    from . import contract
    try:
        sheet = contract.prove(st, st.load(pid))
    except StudioError:
        return None
    if not sheet:
        return None
    return {"summary": contract.summary(sheet), "green": sheet["green"], "rows": contract.table(sheet)}


def _job(st: Studio, jid: str) -> dict:
    """A job's record. A job that is no longer known (dropped from memory and its file gone or unwritable) is a refusal
    that says so, never a KeyError."""
    try:
        return st.jobs[jid]
    except KeyError:
        raise StudioError(f"Job {jid} is no longer known: it finished and was cleared, or its record could not be "
                          "kept.", "run_pipeline(project=...) runs the exports and checks again; finished outputs are "
                          "reused.", status=404) from None


async def _wait_job(st: Studio, jid: str, wait_s: float) -> dict:
    t0 = time.time()
    while time.time() - t0 < wait_s:
        if _job(st, jid).get("state") != "running":
            break
        await anyio.sleep(0.25)
    return _job(st, jid)


QUICK_PIPELINE_S = 20.0     # a pipeline predicted to take at most this long is waited for after a commit


def _quiet_s() -> float:
    """Seconds a commit's pipeline waits for the agent to stop committing (FORM_PIPELINE_QUIET_S, default 20)."""
    try:
        return max(0.0, float(os.environ.get("FORM_PIPELINE_QUIET_S", "20")))
    except ValueError:
        return 20.0


async def _pipeline_after(st: Studio, pid: str, wait: bool = False) -> dict:
    """Exports and checks after a commit, without making the tool wait for a long one.

    The pipeline replaces any earlier run of this design (an export of an older head is stopped in the kernel). A
    design whose pipeline is predicted short (QUICK_PIPELINE_S, from its size and what such work took on this
    computer: form/metrics.py) runs at once and the tool waits for it. A larger one starts once the agent has been
    quiet for _quiet_s() (another commit within it replaces it, so a burst of edits exports only the last head) and
    the tool returns its job at once: get_job or run_pipeline wait for it. wait=True: a caller that needs the outputs
    waits up to the prediction (at most 300 s)."""
    p = await _run(st.load, pid)
    est = await _run(st.pipeline_estimate, p)
    quick = est <= QUICK_PIPELINE_S
    jid = st.run(pid, supersede=True, quiet_s=0.0 if (quick or wait) else _quiet_s())
    w = min(300.0, est * 2 + 5) if wait else (min(QUICK_PIPELINE_S + 2, est * 2 + 2) if quick else 0.0)
    try:
        out = job_digest(await _wait_job(st, jid, w))
    except StudioError as e:                          # the design is saved either way: say the run is gone, never fail
        return {"job": jid, "state": "unknown", "next": f"{e} {e.hint}".strip()}
    if out["state"] == "running":
        out["estimate_s"] = round(est)
        out["next"] = (f"Exports and checks run in the background (about {est:.0f} s for this design here): "
                       f"get_job(project='{pid}', job='{jid}') waits for them, or run_pipeline(project='{pid}'). A newer "
                       "commit replaces this run, so keep working; ask for the job when you need its files or checks.")
    return out


# ---- server ---------------------------------------------------------------

# Tools Claude Code loads up front when tool search defers the rest: the core (form/mcp_toolsets.py CORE) without
# load_tools, which Claude Code's own tool search replaces. The others are found by searching their descriptions, so
# each description's first sentence names its verb and object. The instructions (INSTRUCTIONS here and the chat's
# own, form/chat.py PROMPT) name only these: a deferred tool answers "No such tool available" when called by name,
# and an agent told to call one spends a turn finding it (tests/test_mcp_budget.py checks both). Every other tool is
# named by its pack. Agents without tool search get the core and load packs (form/mcp_toolsets.py).
ALWAYS_LOAD = tuple(t for t in mcp_toolsets.CORE if t != "load_tools")
ALWAYS = {"anthropic/alwaysLoad": True}


def extensions() -> list:
    """The MCP extensions this server offers, each only when its module is part of this build:
    io.modelcontextprotocol/skills (form/mcp_skills.py: skills_extension()) and io.modelcontextprotocol/tasks
    (form/mcp_tasks.py: tasks_extension(studio)). A missing module is skipped; any other import error is raised."""
    out = []
    try:
        from .mcp_skills import skills_extension
    except ModuleNotFoundError as e:
        if e.name != f"{__package__}.mcp_skills":
            raise
    else:
        out.append(skills_extension())
    try:
        from .mcp_tasks import tasks_extension
    except ModuleNotFoundError as e:
        if e.name != f"{__package__}.mcp_tasks":
            raise
    else:
        out.append(tasks_extension(studio))
    return out


def _timed_tools(mcp) -> None:
    """Register every tool through form/usage_log.wrap_tool: its time, whether it finished and the class of a failure
    go to the local log (<data>/.metrics). The log stays on this computer; a daily summary of it leaves only when the
    person opted in (form/telemetry.py). And with a heartbeat (form/mcp_heartbeat.py): a call that has said nothing
    for a while sends a progress notification, so a client never aborts a long call that is working."""
    from . import usage_log
    from .mcp_heartbeat import heartbeat
    plain = mcp.tool

    def tool(*a, **kw):
        if a and callable(a[0]) and not kw:              # @mcp.tool without parentheses
            return tool()(a[0])

        def deco(fn):
            k = dict(kw)
            if fn.__name__ in ALWAYS_LOAD:               # every tool the instructions name loads up front
                k["meta"] = {**(k.get("meta") or {}), **ALWAYS}
            return plain(*a, **k)(heartbeat(_budgeted(_explained(usage_log.wrap_tool(fn)))))
        return deco
    mcp.tool = tool


#: where to read the input's form when a tool fails on input it could not use (a tool without an entry: its own
#: description)
INPUT_GUIDES = {"add_feature": 'design_guide(topic="sketch") for a sketch\'s form and worked examples',
                "edit_sketch": 'design_guide(topic="sketch")', "get_sketch": 'design_guide(topic="sketch")',
                "create_design": 'design_guide(topic="core")', "edit_design": "edit_design's description"}


def _explained(fn):
    """A tool that never fails with a bare "Error executing tool <name>": an unexpected error (already recorded as a
    problem report by _run) comes back as a tool error that names its class and its message and says where the
    input's form is written, so the agent changes the input instead of guessing again."""
    import functools
    import inspect
    if not inspect.iscoroutinefunction(fn):
        return fn
    name = getattr(fn, "__name__", "")
    has_force = "force" in inspect.signature(fn).parameters

    @functools.wraps(fn)
    async def run(*a, **kw):
        import hashlib
        args = {k: v for k, v in kw.items() if k != "ctx"}
        core = {k: v for k, v in args.items() if k != "force"}     # force=True is the same call, asked again on purpose
        digest = hashlib.sha256(json.dumps([a, core], sort_keys=True, default=str).encode()).hexdigest()[:12]
        token = _CALL.set(f"{name}:{digest}")
        atok = _ARGS.set(args)
        _agent_on(args.get("project"))
        try:
            from . import argcheck                  # dicts, lists and choices read strictly before anything opens
            argcheck.run(name, args)
            from . import progress, recovery
            hit = recovery.refused(_CALL.get(), args.get("force") is True, busy_now=progress.others())
            if hit is not None:                       # the same call timed out a moment ago: say what to do instead
                raise ToolError(recovery.refusal_text(hit, has_force))
            return await fn(*a, **kw)
        except Exception as e:
            from mcp.server.mcpserver.exceptions import MCPServerError
            from mcp.shared.exceptions import MCPError
            if isinstance(e, (MCPServerError, MCPError)):     # a deliberate refusal, or the protocol's own
                raise
            if isinstance(e, StudioError):            # an engine refusal raised outside _run keeps its own hint
                raise _fail(e) from e
            if isinstance(e, RecipeError):
                pub = e.public()
                raise _fail(StudioError(pub.pop("message"), pub.pop("hint", ""),
                                        **{k: v for k, v in pub.items() if v})) from e
            text = " ".join(str(e).split())[:MESSAGE_MAX // 2] or "(no message)"
            inside = _internal(e)
            if inside:
                raise ToolError(f"{name} failed inside Form Studio, not because of this input: {type(e).__name__}: "
                                f"{text}\nHint: {inside}") from e
            if _engine_fault(e):                      # a bug in Form Studio's own code: never "change the input"
                if not getattr(e, "_form_recorded", False):
                    try:
                        from . import crash
                        crash.record_exception(e, "mcp")
                    except Exception:                 # noqa: BLE001 - a report never hides the error
                        pass
                raise ToolError(f"Form Studio hit an internal error in {name} ({type(e).__name__}: {text}). This is "
                                "not your input: the same input may work once the bug is fixed.\nHint: Retry once; if "
                                "it fails the same way, tell the person it is a Form Studio problem (it is recorded "
                                "in Settings › Privacy › Recent problems) and take another route.") from e
            raise ToolError(f"{name} could not use this input: {type(e).__name__}: {text}\nHint: Read "
                            f"{INPUT_GUIDES.get(name, 'its description')}, change the input and call again; the same "
                            "input fails the same way.") from e
        finally:
            _CALL.reset(token)
            _ARGS.reset(atok)
            _agent_on(args.get("project"))
    return run


def _budgeted(fn):
    """A tool whose result stays within the result budget (form/mcp_budget.py): compact JSON, a summary with a
    get_result pager past the cap, a poll's changes only, a design's warnings once. Calling a tool that the toolset
    does not list yet loads its pack (form/mcp_toolsets.py)."""
    import functools
    import inspect
    if not inspect.iscoroutinefunction(fn):
        return fn
    name = getattr(fn, "__name__", "")

    @functools.wraps(fn)
    async def run(*a, **kw):
        from . import mcp_budget, mcp_toolsets
        shown = S.get("toolset")
        if shown is not None and name not in shown:
            pack = mcp_toolsets.pack_of(name)
            if pack:
                shown |= set(mcp_toolsets.PACKS[pack][1])
        r = await fn(*a, **kw)
        return mcp_budget.budget(name, {k: v for k, v in kw.items() if k != "ctx"}, r)
    return run


def _packs_needed(out: dict, extra: list | None = None) -> dict:
    """A route's result names the packs its next calls need when the toolset does not list them yet: the agent
    loads them with load_tools before it calls them."""
    shown = S.get("toolset")
    if shown is None or not isinstance(out, dict):
        return out
    import re
    from . import mcp_toolsets
    text = json.dumps(out, default=str)
    need = [p for p in extra or [] if p in mcp_toolsets.PACKS and not set(mcp_toolsets.PACKS[p][1]) <= shown]
    for t in sorted(set(re.findall(r"\b([a-z][a-z0-9_]+)\(", text))):
        p = mcp_toolsets.pack_of(t)
        if t not in shown and p and p not in need:
            need.append(p)
    if need:
        out = {**out, "load_tools": need,
               "load_note": "Some calls this route names are in packs not loaded yet: load_tools(\"" +
                            ",".join(need) + "\") first."}
    return out


def _listed_tools(mcp) -> None:
    """tools/list says only the toolset (S["toolset"]; None: all); every tool can still be called by name, and the
    server says the list can change (load_tools sends notifications/tools/list_changed)."""
    plain = mcp.list_tools

    async def listed():
        tools = await plain()
        shown = S.get("toolset")
        return tools if shown is None else [t for t in tools if t.name in shown]
    mcp.list_tools = listed
    low = mcp._lowlevel_server
    caps = low.get_capabilities

    def get_capabilities(notification_options=None, *a, **kw):
        from mcp.server.lowlevel.server import NotificationOptions
        if notification_options is None:
            notification_options = NotificationOptions(tools_changed=True)
        else:
            notification_options.tools_changed = True
        return caps(notification_options, *a, **kw)
    low.get_capabilities = get_capabilities


def _toolset_note() -> str:
    if S.get("toolset") is None:
        return ""
    return ("\n\nToolset: only the core tools are listed. A tool these instructions name that is not listed is in a "
            "pack: load_tools(pack) lists it (load_tools' description names every pack's tools; \"all\" lists every "
            "tool). Long results come back summarised with result_id: get_result(id, path=) reads the rest.")


def _agent_on(pid) -> None:
    """An agent is working on this design (a tool call names it): background refinement lands its result once the
    agent has been quiet a while, never between two of its calls (form/refine/jobs.py)."""
    if not isinstance(pid, str) or not pid or pid.startswith("draft-"):
        return
    try:
        from .refine import jobs
        jobs.agent_touch(studio(), pid)
    except Exception:                                 # noqa: BLE001 - never fails the call
        pass


#: OSError numbers that are the computer's state (a full or read-only disk, no memory, too many open files), never
#: the input's
_DISK_ERRNOS = {"ENOSPC", "EDQUOT", "EIO", "EROFS", "ENOMEM", "EMFILE", "ENFILE"}


#: exception classes that are a bug in the code that raised them, never the input's (a tool's own argument checks
#: raise StudioError or ToolError with a hint)
_BUG_TYPES = (TypeError, AttributeError, NameError, AssertionError, IndexError, ZeroDivisionError, RecursionError,
              NotImplementedError, UnboundLocalError)


#: the files every tool call passes through on its way in: where an exception went through, not where it began
_WRAPPERS = {"usage_log.py", "mcp_heartbeat.py"}


def _engine_fault(e: BaseException) -> bool:
    """True when an exception that is not a refusal came from Form Studio's engine (the deepest frame of the form
    package is not the tool layer), or is a plain bug class in the tool layer. A missing or unreadable file and text
    that is not JSON stay the input's; an exception from code that is not Form Studio's (a design's own code, a
    caller's) is the input's too."""
    import json as _json
    if isinstance(e, (_json.JSONDecodeError, OSError)):
        return False
    pkg = str(Path(__file__).resolve().parent)
    deepest = None
    tb = e.__traceback__
    while tb is not None:
        f = tb.tb_frame.f_code.co_filename
        if f.startswith(pkg) and Path(f).name not in _WRAPPERS:
            deepest = f
        tb = tb.tb_next
    if deepest is None:
        return False
    if Path(deepest).name == "mcp_server.py":
        return isinstance(e, _BUG_TYPES)
    return True


def _internal(e: BaseException) -> str:
    """A hint when the error is Form Studio's or the computer's (a disk, a timeout, memory, a worker that went away),
    not the input's; "" when the input is the likelier cause."""
    import asyncio
    import concurrent.futures
    import errno
    import subprocess
    if isinstance(e, OSError) and errno.errorcode.get(e.errno or 0) in _DISK_ERRNOS:
        return ("the computer refused a file operation (a full or read-only disk, or no memory left). Free some "
                "space or memory, then call again with the same input.")
    if isinstance(e, (TimeoutError, asyncio.TimeoutError, concurrent.futures.TimeoutError, subprocess.TimeoutExpired)):
        return ("the work did not finish in time. Call again; if it times out again, make the step smaller (fewer "
                "features at once, a coarser setting) or ask for a long job.")
    if isinstance(e, (MemoryError, BrokenPipeError, ConnectionError, EOFError)):
        return ("a worker process ran out of memory or went away. Call again with the same input; Form Studio "
                "starts a new worker.")
    return ""


def brief_examples(hits: list, query: str) -> list:
    """design_brief's examples: techniques, not designs. Each exemplar comes as its title, its construction
    techniques and the code blocks that match the brief (the closest one also with its lessons, the steps that get
    skipped); never the whole source, so the agent learns the construction and draws its own form."""
    from . import exemplars
    out = []
    for e in hits:
        if e.get("tier") in ("reference", "library"):
            continue
        row = {"name": e["name"], "title": e.get("title", ""), "techniques": list(e.get("techniques") or [])}
        snips = list(e.get("matching_snippets") or []) or exemplars.snippets(query, 2, names=[e["name"]])
        row["snippets"] = [{"title": s["title"], "code": s["code"]} for s in snips[:2 if not out else 1]]
        if not out:                                    # the closest one's lessons up front: they are what gets skipped
            row["lessons"] = list(e.get("lessons") or [])
        row["how_to_use"] = ("Learn the construction, do not copy the form: the silhouette, proportions and details "
                             "are yours, from the brief. design_examples(name=\"" + e["name"] + "\") has the whole "
                             "file if you need it.")
        out.append(row)
    return out

def build() -> MCPServer:
    import secrets as _secrets
    from mcp.server.request_state import RequestStateSecurity
    from . import elicit
    # requestState (a 2026-07-28 form's round trip) is sealed with a key of this process; a person may take up to
    # elicit.STATE_TTL_S to answer
    security = RequestStateSecurity(keys=[_secrets.token_bytes(32)], ttl=elicit.STATE_TTL_S)
    from .live import overlay as _live            # Form Studio Live: append-only, checked and capped there (T1)
    from . import mcp_toolsets
    S["toolset"] = mcp_toolsets.from_env()    # None: every tool listed; else the core and the packs loaded so far
    mcp = MCPServer("form", title="Form Studio AI CAD studio", version=__version__,
                    instructions=INSTRUCTIONS + _live.instructions_append() + _toolset_note(),
                    extensions=extensions(), request_state_security=security)
    _timed_tools(mcp)                     # each tool call's time and outcome in the local log (form/usage_log.py)
    _listed_tools(mcp)                    # the toolset: the core and loaded packs only (form/mcp_toolsets.py)
    RO = ToolAnnotations(read_only_hint=True, open_world_hint=False)
    RW = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)

    @mcp.tool(annotations=RO)
    async def form_overview() -> dict:
        """Get an overview of Form Studio: engine, slicer, printer, standard-part recipes, existing projects, the bench
        URL, the optional modules that are installed and the ones that are not (strength, Blender, FreeCAD, mesh to
        CAD, boards, study library...), and workflow: the calls each kind of request starts with. Start here."""
        st = studio()
        def go():
            env = st.environment()
            out = {
                "version": env["version"], "kernel": env["kernel"], "printer": env["printer"],
                "slicer": {k: env["slicer"].get(k) for k in ("kind", "available", "reason", "version")} |
                          {"presets": {k: v["name"] for k, v in env["slicer"].get("presets", {}).items()}},
                "calibration_profile": env["profile"],
                "recipes": [{"id": r.id, "title": r.title, "summary": r.summary} for r in st.recipes.builtins().values()],
                "recipes_use": "Standard parts only (gridfinity, pegboard, hose adapters, test coupons): create_project. "
                               "Design everything else yourself: design_guide, then create_design.",
                "projects": [{k: q.get(k) for k in ("id", "name", "recipe", "head", "approved_rev", "purpose")} for q in st.list()],
                "data_dir": env["data_dir"], "bench": _bench(),
                "has_printer": env["purpose"]["printing"], "purpose_default": env["purpose"]["default"],
                "capabilities": env["purpose"].get("capabilities", []),
                "print_tools": list(PRINT_TOOLS),
                "modules": _modules(st.cfg),
                "workflow": OVERVIEW_WORKFLOW,
                **({"settings_problem": st.cfg["_error"]} if st.cfg.get("_error") else {}),
            }
            if not env["purpose"]["printing"]:      # printing is off (the default): no printer talk at all
                out.pop("printer"); out.pop("calibration_profile"); out.pop("print_tools")
                out["slicer"] = {"needed": False, "note": "3D printing is off. Do not suggest a printer, a slicer, filament "
                                                          "or print orientation; the print tools refuse until the person "
                                                          "turns 3D printing on in Settings."}
            return out
        return await _run(go)

    @mcp.tool(annotations=RO)
    async def setup_status() -> dict:
        """Check this machine's setup. What FORM can use on this machine (kernel, slicer, printer, agents) and the exact command that fixes each gap.
        Never run a fix without asking the user; the simplest path is to ask them to run `form setup` in a terminal."""
        def go():
            from . import installer, setup
            rows = installer.survey(studio().cfg)
            return {"items": [i.public() for i in setup.check(studio().cfg)],
                    # the installer registry: what each thing is for, whether it was found, and the exact commands
                    "software": [{k: r[k] for k in ("id", "label", "why", "level", "status", "detail", "size", "installable", "manual")}
                                 | {"commands": (r["plan"] or {}).get("commands", [])} for r in rows],
                    **installer.summary(rows),
                    **({"settings_problem": studio().cfg["_error"]} if studio().cfg.get("_error") else {}),
                    "tell_the_user": "Form Studio's app installs these under Settings, Modules. Headless: `form install <id>`, "
                                     "or install_software(id, confirm=True) after the user agrees to the command shown."}
        return await _run(go)

    @mcp.tool()
    async def install_software(id: str, confirm: bool = False, method: str | None = None, ctx: Context = None) -> dict:
        """Install one thing from FORM's registry (ids come from setup_status → software), e.g. "parts", "claude",
        "slicer.orca". Without confirm=True nothing runs: you get the exact commands to show the user. Ask the user
        first, then call again with confirm=True. Never asks for a password; sign-in is not an install.
        Outside Form Studio's chat, a client with its own forms (MCP elicitation) shows the command and the licence
        and asks the person instead (always for a non-commercial licence, even with confirm=True)."""
        from . import elicit
        from . import installer
        cfg = studio().cfg

        def prepare():
            inst = installer.Installer(cfg)
            try:
                pairs = inst.prepare([id], None, {id: method} if method else None)
            except installer.InstallError as e:
                return None, {"installed": False, "error": e.public()}
            sw, m = pairs[0]
            plan = {"id": sw.id, "label": sw.label, "why": sw.why, "size": sw.size, "method": m.label, "commands": m.commands,
                    **({"edits_a_file": m.note} if m.kind == "action" else {})}
            return sw, plan

        def install(plan):
            job = installer.run_blocking(cfg, [id], {id: method} if method else None)
            lines = [l["text"] for l in job.public(0)["log"]]
            return {"installed": job.state == "done", "state": job.state, "ran": plan, "steps": job.steps,
                    "log_tail": lines[-40:], "after": {k: {"status": v["status"], "detail": v["detail"]} for k, v in job.after.items()}}

        sw, plan = await _run(prepare)
        if sw is None:
            return plan
        if elicit.available(ctx) and (confirm is not True or sw.noncommercial):
            r = await elicit.form(ctx, "install", elicit.install_message(plan, sw.licence, sw.licence_url, sw.noncommercial),
                                  elicit.install_schema(sw.licence))
            if elicit.pending(r):
                return r
            if r is not None:
                if not (r.accepted and r.content.get("accept_licence") is True):
                    return {"installed": False, "refused": "The person did not accept the install.", "would_run": plan,
                            "note": "Nothing was installed. Do not ask again unless the person brings it up."}
                return await _run(install, plan)
        if confirm is not True:
            return {"installed": False, "refused": "confirm=True is required.", "would_run": plan,
                    "tell_the_user": "Show these commands and ask before installing."}
        return await _run(install, plan)

    @mcp.tool(annotations=RO)
    async def describe_recipe(recipe: str) -> dict:
        """Describe a recipe's parameters. Parameters (unit, range, group, the feature each one drives), features and what the recipe checks.
        recipe: a built-in recipe id, the src:/scad: id get_design_source shows, or a project id (its head's design)."""
        st = studio()
        if recipe not in st.recipes:
            try:
                p = st.load(recipe)                     # a project id: the design its head is built from
            except StudioError:
                raise ToolError(f"Unknown recipe “{recipe}”. Known: {', '.join(st.recipes.builtins())}. For a design "
                                "written as code, pass its project id, or read get_project's parameters.") from None
            recipe = st.rid(p)
        r = st.recipes[recipe]
        pub = r.public()
        return {"id": r.id, "title": r.title, "summary": r.summary, "category": r.category, "tags": list(r.tags),
                **({"legacy": "Retired from the library; kept so designs that use it still build. Prefer a listed recipe for new designs."}
                   if r.legacy else {}),
                "parameters": [{k: pp[k] for k in ("key", "label", "unit", "default", "min", "max", "group", "feature", "doc") if k in pp}
                               for pp in pub["params"]],
                "features": [{"id": f.id, "label": f.label, "role": f.role} for f in r.features],
                "fit_interface": r.fit,
                "groups": {"brief": "facts about the world (measure these)", "interface": "how parts meet",
                           "form": "free design choices"}}

    @mcp.tool(annotations=RO)
    async def design_guide(topic: str = "core", purpose: str | None = None) -> dict:
        """Read the design guide for code designs: read it before you write a design (every part and product is
        designed as code; recipes are only for standard parts). topic="core" (default) is a short quick start: the
        FeatureDesign skeleton, editing with edit_design ops, the contract and verify; topic="contract" is the
        full Recipe contract and rules, topic="freecad" FreeCAD files. topic="index" lists every guide with when
        to read it: read the one for the work in front of you. The core's parts, one topic each: sketch (the exact
        sketch schema of add_feature extrude/cut/revolve, with worked examples: a revolve's half section, a cut,
        holes), hardware (form.parts), assemblies, marks (text and patterns), robust (a build that fails or looks
        wrong), openscad, example_recipe (a whole Recipe-class design). Other topics, for complex designs: surfacing,
        mechanisms, organic, texture, aesthetics, dfm (design for printing; not applicable when purpose="model"),
        reference_parts (meshes to rebuild as clean editable CAD: analyze, plan, write, compare, refine),
        hybrid (a construction route per feature: kernel, subd_cage, sculpt_recon or procedural, and when to model a
        cage in Blender with model_mesh), game (purpose "game": budgets, LODs, UVs, bakes, collision and engine
        presets, built with game_asset), strength (strength studies: supports and loads on picked faces, reading
        convergence, singularities and the safety factor). By the moment: concepts (a new idea: three or four
        structurally different concepts, then stop for the pick), brief (requirements the kernel checks, the
        audit, the proof sheet), recovery (a build that failed or a feature that was skipped: the retry ladder),
        verify (look, measure and prove before saying it is done). By the kind of part: tolerances (fits, screw
        holes, provenance, tolerance stacks, drawings), snaps (snap hooks and living hinges by strain), grips
        (handles, knobs and grip surfaces from the hand), processes (CNC, sheet metal, moulding: rules, flat
        patterns, toolpaths, cost). A skill's name is a topic too ("intake", "release", ...).
        They document form.craft, the helper library for lofts, shells, hinges, snaps, gears, organic bodies and
        textures. Then design_examples for a close exemplar, and create_design."""
        from . import design_guide as dg
        from . import purpose as purpose_mod
        pur = purpose_mod.normalise(_purpose(purpose)) or purpose_mod.default(studio().cfg)
        try:
            out = dg.topic(topic, pur)
        except KeyError:
            raise ToolError(f"Unknown topic “{topic}”. Topics: {', '.join(dg.TOPICS)}.\nHint: {dg.INDEX_HINT}")
        from .exemplars import library as lib
        seen = await _run(lib.seen_in_library, out["topic"]) if out["topic"] in lib.SEEN else []
        if seen:
            out["seen_in_library"] = seen
        if out["topic"] == "core":
            out["standard_parts"] = ("Recipes only for standard parts (create_project): "
                                     + ", ".join(studio().recipes.builtins()))
        return out

    @mcp.tool(annotations=RW)
    async def design_brief(name: str, goal: str, requirements: list[str] | None = None,
                           dimensions: dict[str, Any] | None = None, constraints: list[str] | None = None,
                           unknowns: list[str] | None = None, style: str = "", purpose: str | None = None,
                           references: list[str] | None = None, project: str | None = None,
                           assertions: list[dict] | None = None, ctx: Context = None) -> dict:
        """Write a design brief. Stage 1 of a complex design: store the structured brief before any geometry. goal: what it is and does.
        requirements: what it must do. dimensions: {name: {value, unit, source}} where source is measured, specified
        (datasheet, standard) or assumed. constraints: limits (bed size, material, process). unknowns: what you could
        not settle; list them, never guess them (ask_user / ask_measurement for ones that change fit, load or
        safety). style: the design language. project: attach to an existing project instead of a new design.
        The brief becomes a contract: requirements the kernel can check, each with a tolerance and where it came
        from. Numbers in goal, requirements and constraints are read ("4 x Ø5.2 on a 60 mm bolt circle", "2.4 mm
        wall", "80 x 60 x 20 mm", "M6 thread", "two-part", "Ø30 bore"); add what words cannot say as assertions:
        [{"kind": "bolt_circle", "count": 4, "hole_d": 5.2, "circle_d": 60}] with kind bbox (size [x, y, z]),
        volume (mm3, op), part_count (count), face_count (count, of), hole_count (count, d), cylinder (d, of
        any|boss|bore), bolt_circle, pattern (count, pitch, hole_d: in a row), hole_rect (count, a, b, hole_d
        optional: on an a x b rectangle, "four M5 holes on a 100 x 60 mm pattern"), min_wall (t), thread (major,
        pitch); each may
        carry feature (the feature that must meet it) and, but for the counts, tol (mm; 0.1 when not given, said to be
        assumed); extent, hole_count and cylinder take axis. A key the kind does not read is refused by name.
        Returns contract.assertions and contract.audit: what is missing, conflicting or impossible in the numbers
        themselves (arithmetic, nothing measured). When audit.ask is there, put it to the person once with ask_user
        before any code; a brief with conflicting or impossible numbers cannot be planned or built from.
        After a build, get_project and every commit return the proof sheet: one row per requirement with what the
        kernel measured, the tolerance, the evidence class and PASS, FAIL or UNPROVEN.
        Also returns the brief id, whether it is complex (heuristic), which design_guide topics to read, the route
        (prismatic, revolve, skin+features or mechanism) with how its skeleton is built, and the closest exemplars'
        techniques: each one's construction steps and the code blocks that match the brief (examples[].snippets).
        Learn the construction, do not copy the form: the form is yours. design_examples(name=...) returns a whole
        exemplar only when you need it."""
        st = studio()
        from . import exemplars, staged
        b = await _run(staged.save_brief, st, name, goal, requirements, dimensions, constraints, unknowns, style,
                       _purpose(purpose), references, project, assertions)
        from . import contract as contract_mod
        con = b.get("contract") or {}
        au = dict(con.get("audit") or {})
        ask = contract_mod.audit_text(au)
        if ask:
            au["ask"] = ask
        a = b["assessment"]
        act(project, "design", f"Brief: {name}", ctx)
        q = " ".join([name, goal, style])
        hits = exemplars.search(q, 3)
        ex = brief_examples(hits, q)
        words = " ".join([name, goal, " ".join(map(str, requirements or [])), " ".join(map(str, constraints or [])),
                          style])
        adv = staged.advice(" ".join([name, goal, " ".join(map(str, requirements or [])), style]))
        from . import tuning                          # the community tuning pack's hint for this kind of part, if any
        community = tuning.brief_hint(studio().cfg, words)
        settle = bool(au.get("conflicting") or au.get("impossible") or au.get("invalid"))
        # the audit first: numbers that cannot all hold are settled before any code, not found after 300 lines of it
        head = {"audit": {"ok": not settle, **({"settle_first": ask} if settle else {}),
                          **({"missing": [f"{x['what']}: {x['need']}" for x in au.get("missing", [])]}
                             if au.get("missing") else {}),
                          **({"not_the_design": au["not_the_design"]} if au.get("not_the_design") else {})}}
        out = {**head, "brief": b["id"] if not project else project,
                **({"community": community} if community else {}),
                "read_topics": staged.topics_for(a["families"], words),
                "examples": ex, **adv,
                "unknowns": b["unknowns"],
                "contract": {"assertions": [{k: a[k] for k in ("id", "kind", "text", "tol", "provenance") if k in a}
                                            for a in con.get("assertions") or []], "audit": au},
                "next": ("Settle audit.settle_first with the person (ask_user, once, all of it), then design_brief "
                         "again. " if settle else "")
                        + "Then write the design with create_design(plan=<brief id>); design_guide(topic=...) for a "
                          "read_topics entry only when you need it, design_examples(technique=...) for a construction "
                          "you need; plan_design is optional (it orders the features and checks the helpers you "
                          "name)."}
        return _packs_needed(out, [mcp_toolsets.ROUTE_PACKS.get(str(adv.get("route") or ""))])

    @mcp.tool(annotations=RW)
    async def plan_design(brief: str, features: list[dict], parts: list[dict] | None = None,
                          key_dimensions: dict[str, Any] | None = None, mechanisms: list[str] | None = None,
                          textures: list[str] | None = None, risks: list[str] | None = None, approach: str = "",
                          references_used: list[str] | None = None, product_class: str = "",
                          clearances: dict[str, float] | None = None, magnets: list[dict] | None = None) -> dict:
        """Plan a design's features. Stage 2: store the feature plan for a brief (the id design_brief returned, or a project id).
        features: [{id, label, how, part?, dims?}] in build order; id becomes the Feature id in the code, how names
        the construction (e.g. "craft.loft_sections through 9 superellipse sections", "craft.pin_hinge 0.35 mm").
        parts: [{id, label, material?}]. key_dimensions: {name: value or {value, unit, why}}. mechanisms: each with its
        clearance and motion. textures: each with its tier (B-rep or mesh texture). risks: what could make it fail and
        how you will check it. A complex brief needs at least 3 features and named risks. Every craft.x, parts.x and
        patterns.x a how names must exist (an unknown one is refused with the closest real names). Several parts
        (magnets, a lid, a faceplate, separate parts): parts, clearances ({"faceplate/shell": 0.3}, mm per side) and
        magnets ([{stock: "8x3", count, retention: press|glue|printed}]) are required.
        Returns the plan as ordered steps: the skeleton first (create_design with that feature only), then one
        edit_design insert op per feature, each with its risk class, a fallback and the retry cap.
        Each feature may name its construction route (route: kernel | subd_cage | sculpt_recon | procedural); without
        one it is read from the feature's words (heuristic, said so). feature_routes gives each with the words that
        chose it; a mechanical interface on a mesh-only route is warned about; mesh routes point at model_mesh.
        product_class: what critique compares the silhouette with (helmet_fullface, helmet_open, mouse, bottle);
        empty: detected from the brief's words, or none. The design faces +X with Z up for the comparison.
        Then create_design(..., plan=<brief id>)."""
        st = studio()
        from . import staged
        r = await _run(staged.save_plan, st, brief, features, parts, key_dimensions, mechanisms, textures, risks,
                       approach, references_used, product_class, clearances, magnets)
        plan = {k: v for k, v in r["plan"].items() if k != "steps"}     # the steps once, at the top
        return {**r, "plan": plan, "steps": r["plan"]["steps"], "route": r["plan"]["route"],
                "next": f"Step 1: create_design(..., plan='{brief}') with a FeatureDesign holding only the first feature "
                        "(or update_design for an existing project); look at the sheet; then one edit_design insert op "
                        "per step. Defer a feature after 2 retries and list the deferred ones at the end."}

    @mcp.tool(annotations=RO)
    async def design_examples(query: str = "", name: str = "", technique: str = "", category: str = "",
                              pattern: str = "", licence: str = "ship") -> dict:
        """Search example designs and their code. Complete, high-quality example designs (build123d + form.craft) to learn construction from, over 40 of
        them: mechanical parts (linear slide, shaft coupler, pillow block, cam follower, gearbox), consumer products
        (mouse, earbud case, bottle and cap, game controller), organic forms (horn, handle), textured parts
        (knurl, hex relief, woven, fluted), assemblies (hinged case, ratchet wrench, robot head), helmets (full-face,
        open-face) and enclosures (electronics box with bosses, sliding battery box, handheld shell).
        query: words to search (ranked); name: one exemplar with its full source; technique: just the code block that
        does one thing ("hollow a lofted shell", "snap-fit lid", "two-view opening"); category: mechanical, consumer,
        organic, textured, assembly, helmet or enclosure. They are references for you, never projects, and never
        shown to the person as designs.
        When a local CAD study library is installed, query hits end with up to 3 of its models (tier "library"), and
        pattern: words searches the library alone (assemblies when the words name a mechanism). Each carries its
        licence and status; licence "ship" (default) keeps only models whose licence allows copying, "any" adds
        study_only and copyleft ones as a pattern and notes, without code."""
        from . import exemplars
        from .exemplars import library as lib
        ship = (licence or "ship").strip().lower() != "any"
        nxt = ("design_examples(name=...) returns the full source and the lessons; technique=... returns just the "
               "block that does one thing.")
        lib_next = (" Library hits are study references: learn the construction, then write it with the Form API "
                    "(form.craft). Only a hit with may_copy true may be adapted, with its attribution; never paste "
                    "study_only or copyleft code into a project.")
        if name:
            try:
                return exemplars.get(name)
            except KeyError:
                raise ToolError(f"Unknown exemplar “{name}”. Known: {', '.join(e['name'] for e in exemplars.retrievable())}.")
        if technique:
            return {"snippets": exemplars.snippets(technique, 4),
                    "next": "design_examples(name=...) returns the whole design a snippet comes from."}
        if pattern:
            if not lib.enabled():
                return {"library": [], "installed": False,
                        "next": f"No study library on this computer ({lib.library_dir()}); use query=... instead."}
            kind = "assembly" if lib.is_mechanism(pattern) else None
            got = await _run(lib.hits, pattern, 5, ship, kind)
            if not got and kind:
                got = await _run(lib.hits, pattern, 5, ship, None)
            return {"library": got, "licence": "ship" if ship else "any", "next": lib_next.strip()}
        if query:
            hits = [_example_line(h) for h in await _run(exemplars.search, query, 5, category or None, 2, 3, ship)]
        else:
            keep = ("name", "title", "category", "summary", "tags", "snippets")
            hits = [{k: e.get(k) for k in keep} for e in exemplars.retrievable() if not category or e["category"] == category]
        out = {"examples": hits, "next": nxt}
        if any(h.get("tier") == "library" for h in hits):
            out["next"] += lib_next
        return out

    def _example_line(h: dict) -> dict:
        """A search hit as its title and one line of technique: the full source and lessons come with name=."""
        if h.get("tier") == "library":
            return h
        tech = h.get("techniques") or h.get("craft") or []
        line = "; ".join(map(str, tech)) if isinstance(tech, list) else str(tech)
        out = {"name": h.get("name"), "title": h.get("title"), "category": h.get("category"),
               "summary": h.get("summary"), "technique": line[:220] + ("…" if len(line) > 220 else "")}
        snip = h.get("snippets") or []
        if snip:
            out["snippet"] = str(snip[0])[:160]
        return out

    @mcp.tool(annotations=RW, structured_output=False)
    async def critique(project: str, notes: str = "", reads_as: str = "", product_class: str = "",
                       aesthetic: dict[str, float] | None = None, full: bool = False, ctx: Context = None) -> list:
        """Critique a design with close-ups and metrics. Stage 5: look closely and measure. Returns a close-up render of each feature, computed metrics (smallest
        fillet, sharp-edge fraction, symmetry, proportions, surface mix, sliver faces, planned features missing, folds
        in lofted skins, wall thickness by rays with break-through spots, silhouette kinks) and a checklist to answer
        by looking. When the brief names a product class (helmet_fullface, helmet_open, mouse, bottle; or pass
        product_class), the side, front and top silhouettes are compared with the class outline, the proportions
        with the class range (with sources) and its signature is checked (an eye port, a neck opening, a palm hump...);
        the design must face +X with Z up. Then look at the views and answer "does it read as a <class>?" in
        reads_as (what makes it read as one, what gives it away); the checklist keeps asking until you do.
        aesthetic: after render_photo from three angles, your 0-5 scores for silhouette, proportion, continuity,
        radius_hierarchy, break_up, detail_rhythm, material, would_sell. The rubric caps each by what the geometry and
        the appearance() zones support and reports the gate (mean >= 4, none under 3); run it on every request for
        something beautiful, at least twice.
        All of it is heuristic evidence: numbers to prompt a look, not a verdict. Records one critique pass for the
        head revision (with your notes: what you saw, what you will change); a briefed or planned design cannot be
        released before its head revision has one.
        The first pass in a session is whole; a later pass on the same design says only what changed since the last
        one ("since_last_pass" names what did not and the get_result call for the whole pass). full=true: whole."""
        st = studio()
        from . import critique as crit
        r = await _run(crit.run, st, project, notes, reads_as, product_class or None, aesthetic or None)
        act(project, "look", "Critiquing the design: close-ups, metrics, checklist", ctx)
        out: list = []
        if r.get("closeups"):
            out.append(Image(path=r["closeups"]))
        body = {k: v for k, v in r.items() if k != "closeups"}
        from . import mcp_budget
        body = mcp_budget.pass_delta(f"critique:{project}", body, full=full,
                                     always=("project", "rev", "aesthetic_passes", "recorded", "next"))
        out.append(json.dumps(body, separators=(",", ":"), ensure_ascii=False, default=str))
        return out

    @mcp.tool(annotations=RW)
    async def design_rules(project: str = "", process: str = "", material: str = "", purpose: str = "",
                           measure: bool = True, apply: bool = False, undo: str = "",
                           expect_head: int | None = None, ctx: Context = None) -> dict:
        """Design rules from the design's intent, a self-critique score, and fixes as edit_design ops.
        Without a project: the rules to design to before writing code, for a process (fdm, injection, cnc...),
        purpose and material, each with its guidance and published source. With a project: every rule checked on
        its parameters (read through the intent graph: walls, ribs, bosses, rounds, clearances, holes, snap hooks),
        scores for manufacturability, strength proxies, aesthetics and editability (ergonomics is not scored: no
        sourced table), each deduction with its cause and evidence class, and ranked fixes. A safe fix moves a free
        "form" parameter toward a source's limit inside its range and passes the design's own constraints.
        apply=True keeps every safe fix as one revision and scores it again; undo="<rule id>" or "all" puts the
        values back as a new revision. Pass expect_head when you apply."""
        st = studio()
        from .intent import api as intent_api
        if not project:
            return await _run(intent_api.guidance, process, purpose, material)
        if undo:
            r = await _run(intent_api.undo, st, project, undo, expect_head)
            act(project, "design", "Undid design-rule fixes", ctx)
            return r
        r = await _run(intent_api.rules, st, project, process, material, measure, apply, expect_head)
        if r.get("applied"):
            act(project, "design", f"Applied design-rule fixes (r{r['applied']['rev']})", ctx)
        return r

    @mcp.tool(annotations=RW)
    async def intent_edit(project: str, text: str, keep: str = "ratios", apply: bool = False,
                          expect_head: int | None = None, ctx: Context = None) -> dict:
        """Change a design from words: "a little taller", "stronger", "lighter", "20 % wider", "height to 50 mm".
        Reads which parameters drive that direction from the design's intent graph (sizes along Z for taller, the
        structural walls and ribs for stronger or lighter, rounds for rounder) and moves the related ones with them:
        keep="ratios" (default) keeps walls, ribs and rounds in proportion to the size they follow; keep="sizes"
        moves the driver alone. Fits, clearances and holes stay unless the words name them ("looser fit"). Lighter
        never goes under the process floor. Returns edit_design ops, each change with why, what was kept, and any rule
        the new values miss. apply=True commits them as one revision (preview_change first to look)."""
        st = studio()
        from .intent import api as intent_api
        r = await _run(intent_api.edit, st, project, text, keep, apply, expect_head)
        if r.get("applied"):
            act(project, "design", f"Edit: {text[:60]}", ctx)
        return r

    @mcp.tool(annotations=RO)
    async def explain_design(project: str, process: str = "", material: str = "") -> dict:
        """Explain a design in words: what it is, its size, how it is built feature by feature (and the parameters
        each reads), where it meets other parts (the fits and holes edits keep), its walls, and how the design rules
        for its process stand. Read from the code (static); it never claims more than the source holds."""
        st = studio()
        from .intent import api as intent_api
        return await _run(intent_api.explain, st, project, process, material)

    @mcp.tool(annotations=RW)
    async def repair_feature(project: str, feature: str = "", code: str = "", apply: bool = False,
                             expect_head: int | None = None, ctx: Context = None) -> dict:
        """Repair a feature that does not build. Diagnoses the failure (fillet too large, a boolean that grazes or
        misses, a loft that twists, a shell that folds) and tries the known rewrites for that cause in order, each
        built by the kernel: craft.safe_fillet then half and quarter radius; craft.safe_cut / safe_union /
        safe_intersect; craft.safe_loft; craft.safe_shell. feature + code: the method you sent that failed; without
        code, the head's skipped feature. Returns the first rewrite that builds as an edit_design op (every one tried,
        with its result), or says none did. Never deletes a feature. apply=True keeps it as a revision."""
        st = studio()
        from .intent import api as intent_api
        r = await _run(intent_api.repair, st, project, feature, code, apply, expect_head)
        if r.get("applied"):
            act(project, "design", f"Repaired {r.get('feature')}: {r.get('strategy')}", ctx)
        return r

    @mcp.tool(annotations=RW)
    async def design_table(project: str, rows: list[dict] | None = None, scales: dict[str, float] | None = None,
                           save: bool = False) -> dict:
        """A design table: a family of variants of one design. rows: [{name, values: {param: value}}]; scales:
        {"S": 0.8, "M": 1.0, "L": 1.25}, each made like "20 % bigger" (free sizes scale, walls and rounds keep
        their ratios, fits stay). Every row is checked against the design's own constraints (a dry run of its numbers)
        and the design rules before anything is built; a row that breaks one is marked, never dropped. save=True keeps
        the good rows as named variants (list_variants), each built by the kernel when it is saved."""
        st = studio()
        from .intent import api as intent_api
        return await _run(intent_api.table, st, project, rows, scales, save)

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=True), structured_output=False)
    async def read_document(source: str, pages: str = "1", region: list[float] | None = None, scale: float = 0,
                            grid: bool = False) -> list:
        """Read a document such as a datasheet or drawing. Look at a datasheet or mechanical drawing: an https URL or a local file (PDF, PNG, JPEG, WebP). PDF pages come
        back as images, because a drawing's dimensions are graphics that text extraction loses, plus any text on the page.
        pages: "1", "1-3", "2,5" (at most 4). Use this for official dimensions of boards, devices and hardware.
        Look closer: region=[x0, y0, x1, y1] returns that part of the first page enlarged, in pixels of the page image
        (its size is in the reply) or as fractions 0-1 from the top left; scale 1-6 (default 3 with a region). A PDF is
        rendered again at that resolution (real detail, plus the text inside the region); a picture is enlarged.
        Small dimension text on a whole sheet is not readable: crop each view (drawing_views lists them). grid=True draws
        a labelled pixel grid on the page so a region can be picked by eye."""
        st = studio()
        def go():
            from . import documents
            try:
                f = documents.fetch(source, st.root / ".references")
                if region is not None:
                    from .drawing import raster
                    pg = raster.load(f, documents._pages(pages, 10_000)[0] if f.suffix == ".pdf" else 1)
                    im, info = raster.crop(pg, region, scale or 3.0)
                    return f, {"crop": raster.png(im), "info": info}
                r = documents.render(f, pages)
                from .drawing import raster
                try:                                     # the pixels a region is given in (a picture: its own)
                    if f.suffix == ".pdf":
                        import pypdfium2 as pdfium
                        doc = pdfium.PdfDocument(str(f))
                        sizes = []
                        for n in r["pages"]:
                            w, h = doc[n - 1].get_size()
                            b = min(3.0, raster.PDF_BASE_PX / max(w, h))
                            sizes.append((round(w * b), round(h * b)))
                    else:
                        from PIL import Image as PImage
                        with PImage.open(f) as _im:
                            sizes = [_im.size]
                except Exception:                        # noqa: BLE001 - only a hint
                    sizes = []
                r["sizes"] = sizes
                if grid and sizes:
                    from PIL import Image as PImage
                    import io as _io
                    r["images"] = [raster.png(raster.with_grid(PImage.open(_io.BytesIO(b)), sizes[i]))
                                   for i, b in enumerate(r["images"])]
                return f, r
            except Exception as e:                       # network, format, size, a region off the page
                raise StudioError(f"Could not read {source}: {e}", getattr(e, "hint", "") or
                                  "Try the document's direct PDF link, or a local copy.")
        f, r = await _run(go)
        act(None, "look", f"Reading {source.split('/')[-1][:60]}", None)
        if "crop" in r:
            i = r["info"]
            txt = (f"Region {i['region_px']} px (fractions {i['region_frac']}) of page {i['page']} "
                   f"({i['page_px'][0]} x {i['page_px'][1]} px) from {source}, shown {i['scale']}x: {i['how']}.")
            if i.get("scale_note"):
                txt += f" {i['scale_note']}."
            if i.get("text"):
                txt += f"\n\nText in the region (PDF text layer):\n{i['text']}"
            return [Image(data=r["crop"], format="png"), txt]
        out: list = [Image(data=b, format="png") for b in r["images"]]
        size = ""
        if r.get("sizes"):
            w, h = r["sizes"][0]
            size = (f" Page {r['pages'][0]} is {w} x {h} px: give region=[x0, y0, x1, y1] in these pixels (or as "
                    "fractions) to look closer.")
        out.append(f"Pages {r['pages']} of {r['page_count']} from {source} (saved as {f.name})." + size
                   + (f"\n\nText on the page:\n{r['text'][:4000]}" if r["text"] else ""))
        return out

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False), structured_output=False)
    async def drawing_views(source: str, page: int = 1, ocr: str = "auto", projection: str = "",
                            images: str = "tiles") -> list:
        """Find the views on a drawing sheet. A picture or PDF page of an engineering drawing: the blocks on it (each
        orthographic view, isometric, hatched section, the title block, tables and notes) with their boxes in page
        pixels and fractions, names read from the layout (front, top, side; for first and third angle unless
        projection says which; always marked as read from the layout), and a tile per block at a scale that makes
        its dimension text readable, plus a 3 x 2 grid of the page. images: "tiles" (the overview with numbered boxes
        and every block's tile), "overview" or "none"; tiles are also saved as files. ocr: "auto" (when the optional
        OCR module is installed), "on" or "off": each word with its box and confidence, dimensions parsed, unsure ones
        marked; diameter, plus-minus and degree signs are often lost, so check each number on its tile. Then
        read_document(source, region=box) for any closer look."""
        st = studio()
        def go():
            import hashlib

            from .drawing import raster
            try:
                pg = raster.load(source, page)
            except raster.RasterError as e:
                raise StudioError(f"Could not read {source}: {e}", e.hint or "Give a local PNG, JPEG, WebP or PDF.")
            d = st.root / ".references" / "tiles" / f"{hashlib.sha256(Path(source).expanduser().read_bytes()).hexdigest()[:12]}-p{page}"
            want = {"on": True, "off": False}.get(str(ocr).lower(), "auto")
            return raster.read_sheet(pg, d, want, projection or None)
        r = await _run(go)
        act(None, "look", f"Finding the views on {Path(source).name[:60]}", None)
        out: list = []
        if images in ("tiles", "overview") and r.get("overview_file"):
            out.append(Image(path=r["overview_file"]))
        if images == "tiles":
            for t in r["tiles"]:
                if t.get("file") and t["kind"] in ("view", "section", "isometric", "title_block", "table", "notes"):
                    out.append(Image(path=t["file"]))
                    out.append(f"{t['id']} ({t['kind'].replace('_', ' ')}): region {t['region_px']} px at {t['scale']}x")
        ocr_r = r.get("ocr") or {}
        if ocr_r.get("words"):
            ocr_r = dict(ocr_r, words=[{k: w[k] for k in ("text", "box", "confidence", "unsure", "why", "rotated")}
                                       for w in ocr_r["words"]][:300],
                         dimensions=[{"text": w["text"], "box": w["box"], "box_frac": w["box_frac"],
                                      "value": w["dimension"]["value"], "kind": w["dimension"]["kind"],
                                      "unsure": w["unsure"], "why": w["why"]} for w in ocr_r.get("dimensions", [])])
        summary = {k: r[k] for k in ("page_px", "frame", "blocks", "names", "tiles", "page", "pages") if k in r}
        summary["ocr"] = ocr_r
        if r.get("mm_per_px"):
            summary["mm_per_px"] = r["mm_per_px"]
        summary["next"] = ("read_document(source, region=a box above, scale=3) to read any part closely; when the "
                           "model exists, compare_drawing(source, model) lays it over these views")
        out.append(json.dumps(summary, default=str))
        return out

    @mcp.tool(annotations=RW, structured_output=False)
    async def compare_drawing(source: str, model: str, page: int = 1, rows: list[dict] | None = None,
                              regions: dict[str, list[float]] | None = None, projection: str = "", sheet: str = "",
                              general: str = "", rev: int | None = None, images: str = "both") -> list:
        """Compare a model with the drawing it was made from. model: a Form Studio design (project id or name) or a CAD
        file (.FCStd: its PartDesign Body's saved solid, read without FreeCAD; .step; .brep). The model's views are
        drawn by hidden-line removal in every direction, each view found on the sheet (drawing_views) gets the
        direction and quarter turn that fits it best, at the scale and place where its lines land on the drawing's
        ink; one scale is then shared by all views. Per view: the share of the model's visible and hidden lines found
        on the drawing, the share of the drawing's ink inside the outline that a model line explains, boxes (page px)
        where either is missing, and pictures: an overlay (drawing grey; model lines green where the drawing has them,
        red where it does not; hidden lines teal/orange; drawing ink the model does not explain purple) and the two
        side by side. regions={"front": [x0, y0, x1, y1], ...} compares those views as named instead. rows: the
        dimensions you typed from the drawing ([{"text": "Ø8 H7"}, {"text": "2x Ø6.6"}, {"text": "45"}]) are judged
        against the model's B-rep sizes (PASS, FAIL, UNSURE with the measured value). sheet="A3" (a picture) turns
        pixels into the drawing's scale. Nothing is graded: you decide which disagreement is the model's fault, fix
        it and compare again. images: "both", "overlay" or "none"."""
        st = studio()
        def go():
            from .drawing import compare, raster
            try:
                return compare.run(st, source, model, page, regions, rows, general or None, projection or None,
                                   sheet or None, rev)
            except (raster.RasterError, ValueError) as e:
                raise StudioError(f"Could not compare: {e}", getattr(e, "hint", "") or
                                  "Give the drawing as PNG, JPEG, WebP or PDF and the model as a design, .FCStd, "
                                  ".step or .brep.")
        r = await _run(go)
        act(None, "look", f"Comparing {Path(str(model)).name[:40]} with {Path(source).name[:40]}", None)
        out: list = []
        for im in r.get("images", []):
            if images == "both" or (images == "overlay" and im["kind"] == "overlay"):
                out.append(Image(path=im["file"]))
                out.append(f"{im['view']}: {im['kind'].replace('_', ' ')}")
        out.append(json.dumps(r, default=str))
        return out

    # -- links and big meshes (form/sources, form/start.py, form/meshprep.py) ------------------------------------
    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True))
    async def fetch_link(url: str, conversation: str = "", ctx: Context = None) -> dict:
        """Download what a link the person gave points to, from Form Studio's engine (use this instead of a shell: it
        works where your sandbox has no network). A file link (any part, mesh, scan, drawing or zip triage reads, a PDF or
        an image; also a signed
        MakerWorld download link, fetched at once before it expires) is downloaded; a Printables model page has its
        part files downloaded with title, author and licence; a Thingiverse or MakerWorld page returns why its files
        cannot be fetched and what the person can do; any other page is not read (resolve_model_page reads its title).
        In a Form Studio chat the files are attached to the conversation; otherwise they are saved under the data
        folder. Each mesh comes with its preflight (triangles, size, closed or not, class). Only fetch links the
        person gave you. Outside Form Studio's chat, a client with its own forms (MCP elicitation) asks the person
        before a download over 100 MB; declined: {fetched: false, refused}."""
        import hashlib
        import os
        st = studio()
        from . import elicit, meshprep
        from . import start as start_mod
        cid = conversation or os.environ.get("FORM_CONVERSATION", "")
        if not cid and elicit.available(ctx):
            size = await anyio.to_thread.run_sync(elicit.link_size, url)
            if size and size > elicit.FETCH_CONFIRM_BYTES:
                r = await elicit.form(ctx, "download", elicit.download_message(url, size), elicit.DOWNLOAD_SCHEMA)
                if elicit.pending(r):
                    return r
                if r is not None and not (r.accepted and r.content.get("download") is True):
                    return {"fetched": False, "url": url, "size_bytes": size,
                            "refused": "The person did not want this download.",
                            "note": "Nothing was downloaded. Ask for a smaller file, or for the person to drop it here."}

        def go():
            if cid:
                from .conversations import Conversations
                store = Conversations(st.root)
                got = start_mod.fetch(st, cid, url)
                for a in got.get("attachments", []):
                    a["path"] = str(store.attachment(cid, a["file"]))
            else:
                key = hashlib.sha256(url.encode()).hexdigest()[:12]
                got = start_mod.fetch_to_folder(url, st.root / ".references" / "links" / key)
            for a in got.get("attachments", []):
                if a["path"].lower().endswith(MESH_EXTS):
                    try:
                        pf = meshprep.preflight(Path(a["path"]), cache=st.root / ".cache" / "meshprep")
                        a["preflight"] = {k: pf.get(k) for k in ("triangles", "size_mm", "closed", "class", "estimate_s",
                                                                 "parts", "warning") if pf.get(k) is not None}
                    except (OSError, ValueError) as e:
                        a["preflight"] = {"error": str(e)}
            return got
        got = await _run(go)
        act(None, "look", f"Fetching {url[:80]}", None)
        if got.get("attachments"):
            got["next"] = ("Import a part with import_reference(project, path), or analyze_reference(path) to understand "
                           "it. Keep the licence in mind when the design copies a published model.")
        return got

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=True))
    async def resolve_model_page(url: str) -> dict:
        """Resolve a model page link. What a model link is, without downloading files: site, title, author, licence, pictures and the file list
        (Printables, Thingiverse with an app token), or why the files cannot be fetched and how the person gets them
        (MakerWorld, Thingiverse without a token). Any other page: its OpenGraph title, description and pictures as a
        visual reference. Then fetch_link(url) downloads what can be downloaded."""
        from . import sources

        def go():
            try:
                r = sources.resolve(url)
            except sources.SourceError as e:
                raise StudioError(str(e), e.hint)
            r.pop("model_id", None)
            return r
        return await _run(go)

    @mcp.tool(annotations=RO)
    async def triage(source: str, intent: str = "", tolerance: float = 0.02) -> dict:
        """Assess anything the person brings and choose the route: call this first for a file, a link or a request
        in words. source: an absolute file path, a link, or the person's words. Files: meshes (STL, OBJ, 3MF, PLY, OFF,
        AMF, glTF/GLB, Collada DAE, X3D, VRML, VTK/VTP/VTU), scans (XYZ, PTS, LAS, E57, a PLY of vertices: a surface is
        made from the points first, facts.surface_from_points), CAD (STEP, IGES, BREP), drawings (DXF, SVG: route
        profile), a zip of these (route archive: unpacked safely, each file with its own route and path), a photo, a
        PDF, a sketch; anything else gets one message naming what is read. For a mesh it reads the file, repairs a copy and measures it: triangles, size, a guess at
        the units, open and non-manifold edges before and after the safe repairs, bodies, genus, and the share of the
        surface that is flat or ruled (what CAD makes) against sculpted. It returns the class (mechanical, organic,
        mixed), the route (parametric, surface_body, mesh_body, assembly, reference_only; cad_reference, drawing (a multi-view engineering drawing: drawing_to_cad), profile,
        archive, photo_reference, sketch, document, link, describe, concepts), why, the calls to make in order ("steps"),
        what will be prepared first (repair, working_copy), "cannot" (what this route will not give: say it), and
        "ask": one question, present only when the answer changes the result and is not in the file. Take the route
        without asking the person to choose it. reconstruct runs this itself; call triage alone to explain or to
        decide before a larger plan. Reads only; nothing is changed, moved or sent."""
        from . import triage as tri

        def go():
            return tri.triage(source, intent=intent, tolerance=tolerance)
        res = await _run(go)
        return _packs_needed(res, [mcp_toolsets.ROUTE_PACKS.get(str(res.get("route") or ""))]
                             if isinstance(res, dict) else None)

    @mcp.tool(annotations=RO)
    async def mesh_preflight(path: str) -> dict:
        """Preflight a mesh file. Before working on a large mesh or scan (any format triage reads): triangles, vertices, bounds, closed or not, its class
        (light, medium, heavy, very heavy), estimated seconds for reading and analysing it, and a decimated display
        proxy for a heavy one. The proxy is for display only; analysis and import always use the file itself.
        path: absolute local path. Cached by path, size and time, so asking again is instant."""
        st = studio()
        from . import meshprep

        def go():
            try:
                return meshprep.preflight(Path(path).expanduser(), cache=st.root / ".cache" / "meshprep")
            except (OSError, ValueError) as e:
                from .formats import supported_text
                raise StudioError(f"Could not read {Path(path).name} as a mesh: {e}",
                                  "Give the absolute path of a mesh or scan: " + supported_text("mesh", "pointcloud") + ".")
        return await _run(go)

    async def _with_views(st, pid: str, payload: dict) -> list:
        """The tool's result as text plus the six-view sheet and the section (form/critique.py design_views)."""
        from . import critique as crit
        out: list = [json.dumps(payload, indent=1, default=str)]
        try:
            v = await _run(crit.design_views, st, pid)
        except Exception as e:                             # a design that built but cannot be drawn says so
            out.append(f"Views could not be rendered: {e}")
            return out
        out += [Image(path=v["sheet"]), v["caption"]]
        if v.get("section"):
            out += [Image(path=v["section"]), "Section through the centre (cut face picked out). Check walls, voids and "
                    "clearances."]
        elif v.get("section_error"):
            out.append(v["section_error"])
        return out

    @mcp.tool(annotations=RW, structured_output=False)
    async def create_design(name: str, source: str, brief: str = "", values: dict[str, float] | None = None,
                            run: bool = True, language: str = "python", references: list[str] | None = None,
                            purpose: str | None = None, process: str | None = None, plan: str = "",
                            relation: str = "", partial: bool = True, refine: str = "off", preflight: str = "block",
                            verbose: bool = False, ctx: Context = None) -> list:
        """Create a project from your own design code (see design_guide): one Python file defining one Recipe subclass,
        built with build123d. Form Studio builds it and returns a six-view sheet and a section to look at; with
        run=True it also exports STEP and STL and runs the checks (and, for a design whose purpose is "print", the
        print checks and a slice). Load errors come back with the line and a hint; fix and call again.
        Skeleton first: create the main body, then add one feature per call. partial=True (default): when a later
        feature fails, the stages built before it are saved as a partial revision (flagged, release blocked) and the
        result names the failed feature with its diagnosis; partial=False refuses the whole design instead. Each stage is shown in Form Studio as it builds. A FeatureDesign
        (`from form.featureprog import FeatureDesign, feature`; one `@feature("Label")` method per feature,
        `def eyes(self, v, body): return body_after`, the first gets body=None) skips a failing feature and goes on,
        and keeps a checkpoint per feature, so an edit_design op on one feature rebuilds only it and the later ones.
        Several parts: declare assembly() (design_guide(topic="assemblies")): parts with attach=, joints with
        parent= (a joint moves everything attached below it), Mate() for pins and threads; an unusable declaration
        (unknown part, a loop, two parents) is refused with the reason.
        language="openscad": source is an OpenSCAD file; parameters come from Customizer comments (`w = 40; // [20:1:120]`).
        OpenSCAD output is a mesh: no STEP, no B-rep checks (reported as not available, never faked).
        references: absolute paths of parts to import first (STEP, IGES, BREP, any mesh or scan triage reads), so a
        Python design can use self.reference("name.step").
        purpose: "print" (for 3D printing) or "model" (just a 3D model; not sliced, no print checks). Omitted: the
        person's default. process (models only): cnc, laser, injection, casting, sheet_metal, render, cad, other.
        plan: the brief id from design_brief (plan_design optional): its contract becomes the proof sheet. Code is
        never refused for its words: a complex source (lofts, sweeps, an assembly, a texture, a long file) is built
        and comes back with staged_advice. One brief serves the whole request.
        relation: in Form Studio's chat, when the conversation already has a design in front, say what this code is to
        it: "replaces" (a new revision of that design), "part_of" (one more part of that design, e.g. the lid of a
        box), "alternative" (a separate design in its family) or "new" (an unrelated design). One request makes one
        design: use part_of for the parts of one product.
        refine: "off" (default): nothing is added to your design after it builds; when you want refine changes, call
        refine_design(action="propose") and apply the ones you pick. "on": refine this design automatically after
        every build (a background revision "Refined: N changes", kept only when the checks, the brief's requirements
        and the faces of your features hold). "auto": follow the person's Settings (off unless they turned it on).
        preflight: the source is checked without the kernel first and every problem comes back at once (violated
        constraints, unknown names or keywords, undeclared parameters, a clockwise Polygon extruded upward, a thread
        pair that does not engage); "block" (default) refuses on errors, "warn" builds anyway, "off" skips it.
        Numbers written in features become parameters (lift): "lifted" lists each {feature, from, to, line};
        source_sha names the saved source. An edit_design find may still quote a literal as written.
        Returns a short status (verdict, what blocks, checks that did not pass, the proof sheet; verbose=True: the
        whole project as get_project gives it), a six-view sheet and a section: look."""
        st = studio()
        from . import staged
        if refine not in ("auto", "off", "on", ""):
            raise ToolError("refine is \"off\" (the default), \"on\" (refine this design automatically after each "
                            "build) or \"auto\" (follow Settings).")
        if relation and relation not in RELATIONS:
            raise ToolError(f"Unknown relation “{relation}”: use {', '.join(RELATIONS)}.")
        front = _front()
        if front and not relation:
            raise ToolError(f"This conversation already has a design in front: {front}. Say what this code is to it: "
                            "relation=\"replaces\" (a new revision of it), \"part_of\" (one more part of it), "
                            "\"alternative\" (a separate design in its family) or \"new\" (an unrelated design). "
                            "One request makes one design: the parts of one product are part_of.")
        if relation in ("replaces", "part_of") and not front:
            raise ToolError(f"relation=\"{relation}\" needs a design in front of this conversation, and there is none. "
                            "Leave relation out.")
        advice = None
        if language == "python":
            advice = (await _run(staged.require_plan, st, f"{name}. {brief}", source, plan)).get("advice")
        pre = await _run(_preflight, source, values, preflight) if language == "python" else []
        if relation in ("replaces", "part_of"):
            if relation == "replaces":
                act(front, "design", f"Replacing the design's code: {name}", ctx)
                p = await _run(lambda: st.update_design(st.load(front), source, f"Replaced: {name}", values,
                                                        _origin(ctx), None, language))
                note = f"r{p['head']:02d}: replaced with {name}"
            else:
                from . import multipart
                act(front, "design", f"Adding a part: {name}", ctx)
                r = await _run(multipart.add_part, st, front, name, source, values, _origin(ctx))
                p = st.load(front)
                note = f"r{p['head']:02d}: added part {r['part']} ({name})"
            act(front, "commit", note, ctx)
            if plan:
                await _run(staged.attach_pending, st, front, plan)
            _made(front, "create_design", role="continued", deliver=run)
            res: dict[str, Any] = {"relation": relation, "head": p["head"], "source_sha": st.rid(p).split(":", 1)[-1]}
            if relation == "replaces" and st.rev(p).get("lifted"):
                res["lifted"] = _lifted(st.rev(p))
            if advice:
                res["staged_advice"] = advice
            rf = await _run(_refine_asked, st, front, ctx, refine)
            if rf:
                res["refinement"] = rf
            if run:
                res["pipeline"] = await _pipeline_after(st, front)
            res["project"] = await _run(build_digest, st, front, verbose)
            return await _with_views(st, front, res)
        draft = "draft-" + uuid.uuid4().hex[:10]
        act(None, "design", f"Writing a new design: {name}", ctx, draft=draft)
        p = await _run(st.create_design, name, source, brief, values, language, references, _purpose(purpose), process,
                       partial, draft)
        part = st.rev(p).get("partial")
        act(p["id"], "commit", f"Created {name} (r01" + (", partial" if part else "") + ")", ctx, draft=draft)
        if relation == "alternative" and front:
            await _run(st.adopt, p["id"], front, "alternative")
        _made(p["id"], "create_design", family=relation != "new", deliver=run)
        if plan:
            await _run(staged.attach_pending, st, p["id"], plan)
        rf = await _run(_refine_asked, st, p["id"], ctx, refine)
        job = None
        if run:
            job = await _pipeline_after(st, p["id"])
        res = await _run(build_digest, st, p["id"], verbose)
        res = {**res, "source_sha": st.rid(p).split(":", 1)[-1]}
        if st.rev(p).get("lifted"):
            res["lifted"] = _lifted(st.rev(p))
        if advice:
            res = {**res, "staged_advice": advice}
        if rf:
            res = {**res, "refinement": rf}
        if pre:
            res = {**res, "preflight": pre}
        if part and not part.get("failed") and part.get("parts"):
            res = {**res, "partial": part,
                   "next": f"Saved: {_partial_line(part)}. Add the next part or feature with edit_design(project="
                           f"'{p['id']}', ops=[{{\"op\": \"insert\", \"feature\": ..., \"code\": ...}}]); release "
                           "waits until every part is there."}
        elif part:
            res = {**res, "partial": part,
                   "next": f"Saved as a partial design: {_partial_line(part)}. Fix that feature with "
                           f"edit_design(project='{p['id']}', ops=[{{\"op\": \"replace\", \"feature\": ..., "
                           "\"code\": ...}]) (a design that is not a FeatureDesign: update_design(source=...)); "
                           "the shown solid is what built."}
        if job is not None and job["state"] == "running":     # a heavy design's exports and checks run on: say so
            nxt = job.pop("next", "")
            res = {**res, "pipeline": job, "next": nxt + " Look at the sheet meanwhile."}
        return await _with_views(st, p["id"], res)

    @mcp.tool(annotations=RW, structured_output=False)
    async def update_design(project: str, source: str = "", note: str = "", values: dict[str, float] | None = None,
                            expect_head: int | None = None, run: bool = True, language: str | None = None,
                            feature: str = "", code: str = "", partial: bool = False, preflight: str = "block",
                            verbose: bool = False, ctx: Context = None) -> list:
        """Replace a design's code as a new revision (history keeps every version). To change one feature, a helper or
        a parameter, use edit_design: it sends only what changes. Existing parameter values carry over;
        changing a default does not change a saved value, so pass values={...} to change them. New parameters start at
        their defaults. Use preview_change/commit_change instead when only values change. language defaults to the
        project's current one ("python" or "openscad"). An unusable assembly() declaration is refused with the reason,
        and no revision is made. Returns the result with a six-view sheet and a section of the new revision: look.
        feature="eyes", code="def eyes(self, v, body): ..." (no source) is edit_design with one op
        {"op": "replace", "feature": "eyes", "code": ...}: the same checks, build and result. A feature that fails
        makes no revision (the head stays) and returns its diagnosis, unless partial=True, which saves the revision
        with it left out (release blocked). result.build_log says per feature whether it was built, loaded from its
        checkpoint or skipped; "lifted" lists the numbers the saved code now reads as parameters ({feature, from,
        to, line}) and source_sha names the saved source.
        preflight: as create_design (an update is refused only for errors this source introduces).
        verbose=True: the whole project as get_project gives it, instead of the short status.
        For a briefed design, critique(project) the revision before asking for release."""
        st = studio()
        if bool(feature) != bool(code) or (feature and source):
            raise ToolError("Send either source (the whole file) or feature and code (one feature method).")
        if not feature and not source:
            raise ToolError("Send source, or feature and code.")
        if feature:                               # one feature: the edit protocol's replace op, nothing else
            return await _edit(project, [{"op": "replace", "feature": feature, "code": code}], expect_head,
                               note or f"Changed feature {feature}", run, partial, preflight, True, verbose,
                               values=values, ctx=ctx, one=feature)
        draft = "draft-" + uuid.uuid4().hex[:10]
        act(project, "design", "Building new code", ctx, draft=draft)

        pre: list = []

        def go():
            p0 = st.load(project)
            py = (language or ("openscad" if st.rid(p0).startswith("scad:") else "python")) == "python"
            if py:
                vals = {**st.rev(p0)["values"], **(values or {})}
                pre.extend(_preflight(source, vals, preflight, st.source_text(p0) or "", p0, st.rev(p0)["values"],
                                      tool="update_design"))
            return st.update_design(p0, source, note, values, _origin(ctx), expect_head, language,
                                    partial=partial, draft=draft)
        p = await _run(go)
        head = st.rev(p)
        act(project, "commit", f"r{p['head']:02d}: {note or 'design code updated'}"
            + (" (partial)" if head.get("partial") else ""), ctx, draft=draft)
        res: dict[str, Any] = {"head": p["head"], "source_sha": st.rid(p).split(":", 1)[-1]}
        if head.get("build_log"):
            res["build_log"] = head["build_log"]
        if head.get("lifted"):
            res["lifted"] = _lifted(head)
        if head.get("partial"):
            res["partial"] = head["partial"]
        if pre:
            res["preflight"] = pre
        rf = _refine_after(st, project, ctx)
        if rf:
            res["refinement"] = rf
        if run:
            res["pipeline"] = await _pipeline_after(st, project)
            if res["pipeline"]["state"] == "running":
                res["next"] = res["pipeline"].pop("next") + " Look at the sheet meanwhile."
        res["project"] = await _run(build_digest, st, project, verbose)
        return await _with_views(st, project, res)

    async def _edit(project: str, ops: list, expect_head: int | None, note: str, run: bool, partial: bool,
                    preflight: str, look: bool, verbose: bool, partial_ops: bool = True, values: dict | None = None,
                    ctx: Context = None, one: str = "") -> list:
        """edit_design's work; add_feature(kind="code") and update_design(feature=) are this with one op (one: the
        feature id, so their results keep the fields they always had: feature, build_log, project)."""
        st = studio()
        if preflight not in ("block", "warn", "off"):
            raise ToolError('preflight is "block" (the default), "warn" or "off".')
        draft = "draft-" + uuid.uuid4().hex[:10]
        act(project, "design", f"Editing: {len(ops or [])} op(s)", ctx, draft=draft)

        def go():
            from . import edits
            return edits.edit(st, st.load(project), ops, expect_head, note, _origin(ctx), partial, draft, preflight,
                              partial_ops, values)
        r = await _run(go)
        p = r.pop("project")
        head = st.rev(p)
        act(project, "commit", f"r{p['head']:02d}: {head.get('note') or 'edited'}"
            + (" (partial)" if head.get("partial") else ""), ctx, draft=draft)
        res: dict[str, Any] = {"head": r["head"], "source_sha": r["source_sha"], "changed": r["changed"],
                               "reused": len(r["reused"]), "edit": r["edit"]}
        if r.get("failed"):
            res["failed"] = r["failed"]
            res["applied"] = f"{len(ops) - len(r['failed'])} of {len(ops)} op(s); send only the failed ones again"
        if r.get("lifted"):
            res["lifted"] = _lifted({"lifted": r["lifted"]})
        for k in ("found", "canonical", "partial"):
            if r.get(k):
                res[k] = r[k]
        if r.get("preflight"):
            res["preflight"] = [{k: f[k] for k in ("rule", "severity", "line", "message", "hint") if f.get(k)}
                                for f in r["preflight"] if f["severity"] != "note"]
        rf = _refine_after(st, project, ctx)
        if rf:
            res["refinement"] = rf
        if run:
            res["pipeline"] = await _pipeline_after(st, project)
            if res["pipeline"]["state"] == "running":
                res["next"] = res["pipeline"].pop("next")
        d = await _run(digest, st, project)
        if d.get("proof"):
            res["proof"] = d["proof"]
        bad = [c for c in d.get("checks", []) if c.startswith(("FAIL", "WARN"))]
        if bad:
            res["checks_to_look_at"] = bad
        res["release_gate"] = {"ready": d["release_gate"]["ready"], "blocking": d["release_gate"]["blocking"]}
        if one:                                     # add_feature(kind="code") / update_design(feature=): their own fields
            res["feature"] = one
            res["build_log"] = head.get("build_log") or []
            if head.get("partial"):
                res["next"] = f"Saved as a partial design: {_partial_line(head['partial'])}."
            res["project"] = await _run(build_digest, st, project, verbose)
        elif verbose:
            res["project"] = d
        if not look:
            return [json.dumps(res, indent=1, default=str)]
        return await _with_views(st, project, res)

    @mcp.tool(annotations=RW, structured_output=False)
    async def edit_design(project: str, ops: list[dict], expect_head: int | None = None, note: str = "",
                          run: bool = True, partial: bool = False, preflight: str = "block", look: bool = True,
                          verbose: bool = False, partial_ops: bool = True, values: dict[str, float] | None = None,
                          ctx: Context = None) -> list:
        """Edit a design's code by naming what changes: one build, one revision. Send ops, not the file. This is the
        one way to add or change a feature in code (add_feature(kind="code") and update_design(feature=) are this
        tool with one insert or replace op).
        ops, applied in order, every problem reported at once:
        {"op": "replace", "feature": "holes", "code": "def holes(self, v, body): ..."}  one feature method;
        {"op": "replace", "def": "poly", "code": "def poly(pts, L): ..."}  a helper or another method (constraints,
        derived, setup); {"op": "replace", "find": "text", "with": "new text"}  text found once: as written, or else
        with indentation and spacing ignored, either quote, and each number as itself or as the parameter it was
        lifted into (the with text is indented to match, and a number that is a lifted parameter stays its read);
        not found: the nearest lines and a diff; {"op": "insert", "feature": "ribs", "code": "...", "after": "body",
        "label": "Ribs", "role": "structure"} a new feature; {"op": "insert", "def": "ring", "code": "def ring(r):
        ..."} a helper (code may hold several helpers and the module names they use; one is named by def);
        {"op": "insert", "param": {"key": "rib_t",
        "label": "Rib thickness", "default": 2, "min": 1, "max": 4}}; {"op": "delete", "feature" | "def" | "param": name};
        {"op": "set_param", "param": "wall", "value": 2.4}  this revision's value; with default, min, max, step,
        label or doc it changes the declaration too (a new default is also the value).
        The feature tree: {"op": "suppress" | "restore", "feature": "ribs"} (kept in the source, not built);
        {"op": "move", "feature": "ribs", "after" | "before": "body"} (refused when a feature would come before one it
        reads); {"op": "rename", "feature": "ribs", "label": "Stiffeners", "id": "stiffeners"} (a new id is carried
        to every place the source names it).
        One feature per operation: {"op": "split", "feature": "lid_and_pins"} makes one method per operation (a
        group of new parts, or each cut of one body); {"op": "lift"} turns the numbers left in features into
        parameters (create and update do it on their own); {"op": "unlift", "params": [...]} puts them back as
        written. All three are accepted only when the design builds the same solid (volume, faces, box: computed).
        A plain Recipe is edited in its canonical form (get_design_source): build() lifted into one method per Stage,
        accepted only when volume, faces and box are unchanged. A project from a built-in recipe changes only by its
        parameters until {"op": "eject"} (alone) writes the recipe as the design's own code, saved only when it
        builds the head's solid; then edit it like any other.
        partial_ops=True (default): the ops that can be applied are, and those that cannot come back in "failed"
        with the reason; send only those again. False: one op that cannot be applied refuses them all.
        values: parameter values to set with the edit. Only what changed is built: features before the first changed
        one load from their checkpoints. preflight: "block" refuses errors the edit introduces; "warn" (a finding
        wrong about the design; logged for review); "off". A feature that fails makes no revision unless
        partial=True. Pass expect_head.
        Returns head, source_sha, changed (only the features built again: status, seconds, volume change), reused
        (how many loaded from checkpoints), lifted (numbers the saved code reads as parameters: {feature, from, to,
        line}), found (text ops found as the code now reads), failed, the proof sheet when the design has a contract
        or expects=, failing checks, and with look=True the six-view sheet; verbose=True adds the whole project."""
        return await _edit(project, ops, expect_head, note, run, partial, preflight, look, verbose, partial_ops, values,
                           ctx)

    @mcp.tool(annotations=RW, structured_output=False)
    async def build_candidates(candidates: list[dict], name: str = "", project: str = "", brief: str = "",
                               targets: dict | None = None, product_class: str = "", keep: str = "none",
                               purpose: str | None = None, plan: str = "", expect_head: int | None = None,
                               sweep: bool = True, ctx: Context = None) -> list:
        """Build 2-6 versions of a risky design or step at the same time (one kernel worker each), verify and score
        every one, and report them; you choose which to keep. candidates: [{label, source}] or, after the first, {label, values} to try other
        values on the first one's source. Use it when there are two or three plausible constructions (a loft or a
        sweep, one shell or two halves, a thick or a thin wall) instead of trying them one by one.
        One risky feature of a FeatureDesign: {label, feature, code} entries are versions of that one method on the
        project's head source (project=...) or on a first {label, source}; they share the checkpoints of the
        features before it, so only the feature under test is built per version.
        Scores (0-100, heuristic, the parts are returned): builds (a valid solid with the declared count; a failure
        carries its diagnosis), brief (targets: {"size_mm": [x, y, z], "tolerance_mm": 1, "solids": n,
        "derived": {key: value}}), quality (soundness: no folded skin, no invalid stage), robust (fewer form.craft
        fallbacks) and editable (the share of parameters that still build at both ends of their range). Taste is
        never scored: each row's advice (sharp edges, no fillet) and class_score (the silhouette against
        product_class's reference, when given) are reported only and do not move the ranking.
        keep="none" (default): only compare, then look and choose; keep=<a candidate's label>: create the design
        `name` from that one (or a new revision of `project`, with expect_head); keep="best": the top of the ranking.
        A candidate that fails never sinks the others. Returns the ranking and, when a design was kept, its six-view
        sheet: look."""
        st = studio()
        from . import candidates as cand, staged
        if keep != "none" and name and not project:
            first = next((c.get("source") for c in candidates if isinstance(c, dict) and c.get("source")), "")
            await _run(staged.require_plan, st, f"{name}. {brief}", first, plan)
        act(project or None, "design", f"Building {len(candidates)} candidates" + (f" for {name}" if name else ""), ctx)
        r = await _run(cand.run, st, candidates, name, project, brief, targets, product_class or None, keep,
                       _purpose(purpose), sweep, 25.0, "", expect_head, _origin(ctx))
        pid = r.get("project")
        if not pid:
            return [json.dumps(r, indent=1, default=str)]
        if not project:
            _made(pid, "build_candidates")
            if plan:
                await _run(staged.attach_pending, st, pid, plan)
        act(pid, "commit", f"r{r['head']:02d}: kept {r['kept']} of {len(candidates)} candidates", ctx)
        rf = _refine_after(st, pid, ctx)
        if rf:
            r["refinement"] = rf
        r["project"] = await _run(digest, st, pid)
        return await _with_views(st, pid, r)

    @mcp.tool(annotations=RW, structured_output=False)
    async def refine_design(project: str, action: str = "status", names: list[str] | None = None, feature: str = "",
                            style: str = "", wait: float = 0, expect_head: int | None = None,
                            ctx: Context = None) -> list:
        """Refine a design when you choose to: candidate refine changes, built and measured, that you pick from.
        Nothing is added to a design unless you (or the person) apply it.
        action:
          "propose": try each refine operator alone on the head (fillet tiers, an edge break, a parting line, a
            draft, a knurl or grip zone, a recessed panel, button pads, ribs; materials and contrast; for game assets
            cage ops) and return the ones that pass every gate (it builds; the checks do not get worse; the faces of
            fit, access, mechanism and interface features are unchanged; the walls hold; the brief's requirements do
            not regress). Each proposal: its name, label, reason, the code it adds, the measured change (heuristic
            deficits, volume, faces, size, thinnest wall, checks) and a picture with the change picked out; one sheet
            of the head and every proposal is returned to look at. The head does not change. style: a style to work
            in (neutral, clean_consumer, rugged_tool, scifi_hard_surface, stylised_fantasy, organic); default the
            brief's own style line, else neutral (no house look).
          "apply": names=[...] lands exactly those proposals as one new revision "Refined: N changes", each a named
            refine feature (role="refine"); the proposals must be for the head as it is (else propose again). Several
            are built and gated together before they land.
          "undo": feature="refine_..." takes one refine change out, no feature takes all of them out, as a new
            revision (expect_head guards it).
          "status": the proposals for the head, the refine changes it carries, and whether automatic refinement is
            on (wait=s waits for a running job).
          "on" / "off": automatic refinement for this design: after every build a background job lands what it keeps
            (stricter: features without a role are frozen too, no parts or paint are added). Off unless the person
            or you turn it on. "rerun" is an older name for "propose".
        Measures are computed heuristics (form/refine/analyze.py); the checks and the proof sheet are the kernel's."""
        st = studio()
        from .refine import engine, jobs
        if action == "rerun":
            action = "propose"
        if action not in ("status", "propose", "apply", "undo", "off", "on"):
            raise ToolError("action is propose, apply, undo, status, on or off.")
        if action == "status":
            if wait and wait > 0:
                return [json.dumps(await _run(jobs.wait, st, project, min(float(wait), 300.0)), indent=1, default=str)]
            return [json.dumps(await _run(jobs.status, st, project), indent=1, default=str)]
        if action == "propose":
            act(project, "refine", "Proposing refinements", ctx)
            r = await _run(jobs.propose_now, st, project, style or None)
            pics = [x["render"] for x in r.get("proposals") or [] if x.get("render")]
            n = len(r.get("proposals") or [])
            act(project, "refine", f"{n} refinement proposal{'s' if n != 1 else ''}" if n else
                "No refinement to propose", ctx)
            out = {k: v for k, v in r.items() if k != "proposals"}
            out["proposals"] = engine.public_proposals(r)
            out["next"] = ("Look at the sheet; apply the ones that serve the design: refine_design(project, "
                           "action=\"apply\", names=[...]). Nothing changes until you do." if n else
                           "Nothing passed every gate; the design stays as you wrote it.")
            res: list = [json.dumps(out, indent=1, default=str)]
            if pics:
                def sheet():
                    from pathlib import Path as _P
                    files = [r["render_head"]] if r.get("render_head") else []
                    pngs = [_P(f).read_bytes() for f in files + pics[:8]]
                    f = st.dir(project) / "artifacts" / "refine" / f"r{int(r['rev']):02d}-proposals.png"
                    f.write_bytes(pngs[0] if len(pngs) == 1 else rendering.contact_sheet(pngs))
                    return f
                try:
                    res.append(Image(path=await _run(sheet)))
                except Exception:                               # noqa: BLE001 - the per-proposal pictures stay
                    pass
            return res
        if action == "apply":
            jobs.cancel(project)
            out = await _run(engine.apply_proposals, st, project, names or ([feature] if feature else []), expect_head,
                             _origin(ctx))
            q = out.pop("project")
            act(project, "commit", f"r{q['head']:02d}: {out['note']}", ctx)
            out["changes"] = await _run(engine.changes, st, q)
            return await _with_views(st, project, out)
        if action == "undo":
            jobs.cancel(project)
            p = await _run(engine.undo, st, project, feature or None, expect_head)
            act(project, "commit", f"r{p['head']:02d}: undid refinement" + (f" ({feature})" if feature else ""), ctx)
            return [json.dumps({"head": p["head"], "changes": await _run(engine.changes, st, p)}, indent=1,
                               default=str)]
        await _run(jobs.set_project, st, project, "off" if action == "off" else "on")
        if action == "off":
            jobs.cancel(project)
        return [json.dumps(await _run(jobs.status, st, project), indent=1, default=str)]

    @mcp.tool(annotations=RO)
    async def get_design_source(project: str, rev: int | None = None, feature: str = "", canonical: bool = True) -> dict:
        """Get a design's source code: the code a revision was built from (built-in recipes return their recipe file).
        Read it once; then change it with edit_design ops, which name features, and never send it back whole.
        The head comes in canonical form, one method per feature: a FeatureDesign as it is, a plain Recipe lifted
        (form: "features" when its build() split into feature methods, "skeleton" when it is one feature, "none"
        with the reason when it stays as written), kernel-checked to be the same solid. features lists the ids
        edit_design addresses; source_sha names this text. feature="holes" returns only that method (and the
        parameters it reads). canonical=False, or a rev, returns the stored text. tree: per feature its place in the build order,
        whether it is suppressed, and what it depends on (parameters it reads, features it names, helpers, members)."""
        st = studio()
        def go():
            p = st.load(project)
            if rev is not None or not canonical:
                return {"project": project, "rev": rev or p["head"], "recipe": st.rid(p, rev),
                        "source": st.source_text(p, rev)}
            from . import edits, featureprog
            c = edits.canonical(st, p)
            out = {"project": project, "rev": p["head"], "recipe": st.rid(p), "form": c["mode"],
                   "features": c["features"], "source_sha": c["rid"].split(":", 1)[-1], "source": c["source"]}
            if c.get("why"):
                out["why"] = c["why"]
            from . import modelling
            tree = modelling.tree_of(c["source"])
            if tree:                                  # build order, suppressed, and what each feature depends on
                out["tree"] = [{k: r[k] for k in ("id", "label", "suppressed", "after", "reads", "used_by")} for r in tree]
            if feature:
                spans = featureprog.method_spans(c["source"])
                if feature not in spans:
                    raise StudioError(f"No feature “{feature}” in this design.", "Features: " + ", ".join(spans) + ".")
                a, b = spans[feature]
                import re as _re
                import textwrap as _tw
                code = _tw.dedent("\n".join(c["source"].splitlines()[a - 1:b]))
                keys = sorted(set(_re.findall(r"\[\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']\s*\]", code)))
                vals = st.rev(p)["values"]
                out["source"] = code
                out["feature"] = feature
                out["reads"] = {k: vals[k] for k in keys if k in vals}
            return out
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def create_project(name: str, recipe: str, brief: str = "", values: dict[str, float] | None = None,
                             run: bool = True, purpose: str | None = None, process: str | None = None,
                             ctx: Context = None) -> dict:
        """Create a standard part from a built-in recipe (gridfinity_bin, pegboard, hose_adapter, coupon...; form_overview lists them).
        Only for standard parts: design everything else yourself (design_guide, then create_design). values override recipe defaults (all start as 'assumed').
        With run=True the solid, exports and checks are built (and sliced if a slicer is available and it is for printing).
        purpose: "print" or "model" (just a 3D model); omitted: the person's default. process: see create_design.
        The project changes by its parameters only; to change its shape, edit_design(ops=[{"op": "eject"}]) makes the
        recipe the design's own code (verified to build the same solid)."""
        st = studio()
        p = await _run(lambda: st.create(name, recipe, brief, values, purpose=_purpose(purpose), process=process))
        act(p["id"], "commit", f"Created {name} from the {recipe} recipe", ctx)
        _made(p["id"], "create_project", deliver=run)
        if run:
            jid = st.run(p["id"])
            await _wait_job(st, jid, 50)
        return await _run(digest, st, p["id"])

    @mcp.tool(annotations=RO)
    async def get_project(project: str, full: bool = False) -> dict:
        """Get a project's state: current revision with its parameters and their provenance, output status
        (current/stale/failed/missing), checks, fit model, next best actions, simulated slice, file paths, release gate
        and bench link. output_files: the head revision's files in the design's outputs folder (STEP, STL, 3MF, one
        pair per part, documents such as the parts list or cost), the paths to name in a reply. A design with many parameters lists the first 24 (those changed from their default or given a
        source first); "parameters_more" names the get_result call that reads them all. full=true lists every one."""
        st = studio()
        d = await _run(digest, st, project)
        if full:
            return d
        from . import mcp_budget
        from .digest import PARAMS_SHOWN, compact_parameters
        if len(d.get("parameters") or {}) <= PARAMS_SHOWN:
            return d
        rid = mcp_budget.keep(d)
        return await _run(compact_parameters, st, project, d, f"get_result(id='{rid}', path='parameters')")

    @mcp.tool(annotations=RW)
    async def verify(project: str, wait_s: float = 90.0) -> dict:
        """Verify a design before you say it is done: one call. Waits up to wait_s for the head revision's exports,
        checks and proof sheet (starting them when nothing has run), then returns done (true or false) and every open
        item with what to do: a FAIL, checks that have not run, a proof row UNPROVEN or still being measured, a
        skipped feature, a craft fallback, missing or stale exports, a check that timed out, a missing critique, and
        what a complete product needs (completeness: parts that rest on each other with no joint, a fit sized to its
        mating part with no clearance, a knob or handle with no grip).
        While done is false, say each open item in your reply (or fix it) and do not call the design done."""
        st = studio()
        t0 = time.time()
        p = await _run(st.load, project)
        mine = [j for j in list(getattr(st.jobs, "_mem", {}).values())
                if j.get("project") == project and j.get("state") == "running" and j.get("kind", "pipeline") == "pipeline"]
        status = await _run(st.status, p)
        if mine:
            jid = mine[-1]["id"]
        elif any((status.get(n) or {}).get("state") != "current" for n in ("exports", "checks")):
            jid = st.run(project, supersede=True)
        else:
            jid = None
        if jid:
            await _wait_job(st, jid, max(0.0, wait_s - (time.time() - t0)))
        from . import contract, done as done_mod
        left = max(1.0, wait_s - (time.time() - t0))
        await _run(contract.prove_soon, st, await _run(st.load, project), left)
        d = await _run(digest, st, project)
        checks = [c for c in d.get("checks") or [] if not str(c).startswith(("PASS", "N/A"))]
        proof = d.get("proof") or {}
        # a complete product (form/selfcheck.py): parts that touch with no joint, a fit with no clearance, a knob
        # with no grip. Open until fixed or said
        from . import selfcheck
        try:
            more = await _run(selfcheck.for_project, st, await _run(st.load, project))
        except Exception:                                # noqa: BLE001 - the self-check never blocks verify
            more = []
        if more:
            d = {**d, "done": False, "open": list(d["open"]) + [{"kind": "completeness", "text": f"{x['text']} {x['fix']}"}
                                                              for x in more]}
        out = {"done": d["done"], "open": d["open"], "project": project, "verdict": d.get("verdict"), "head": d.get("head"),
               "checks_not_passing": checks,
               **({"proof": {"summary": proof.get("summary"),
                             "rows": [r for r in proof.get("rows") or [] if r.get("status") != "PASS"]}}
                  if proof else {}),
               "waited_s": round(time.time() - t0, 1)}
        of = d.get("output_files") or {}
        if of:                                       # the files the reply names (form/outputs.py)
            out["output_files"] = of
        out["say"] = ("Done: every check passes and nothing is open." if d["done"] else
                      "Not done. Fix these or state each one in your reply, in these words: "
                      + "; ".join(done_mod.say(o) for o in d["open"][:12]))
        if of.get("files"):
            out["say"] += f" List the files in output_files.files with their paths (folder {of['folder']})."
        return out

    @mcp.tool(annotations=RO)
    async def preview_change(project: str, values: dict[str, float], ctx: Context = None) -> dict:
        """Build a candidate change for real and report what it would touch, without saving anything:
        changed features, interface dimensions, stability, fit yield, which outputs it would invalidate.
        Invalid candidates come back as an error naming the feature, parameters and a fix."""
        st = studio()
        def go():
            p = st.load(project)
            v = st.preview(p, values)
            out = {"buildable": True, "base_rev": p["head"], **impact_digest(v["impact"]),
                   "built_in_s": v["round_trip_s"]}
            if v.get("fit"):
                out["fit_after"] = f"{v['fit']['yield'] * 100:.0f}% modelled yield, expected gap {v['fit']['expected_gap']:.2f} mm"
            out["next"] = f"render(project, values=...) to look; commit_change(..., expect_head={p['head']}) to keep."
            return out
        res = await _run(go)
        act(project, "draft", "Trying " + ", ".join(res["changes"]), ctx, values=values)
        return res

    @mcp.tool(annotations=RW)
    async def commit_change(project: str, values: dict[str, float], note: str = "", expect_head: int | None = None,
                            provenance: dict[str, dict] | None = None, run: bool = True, ctx: Context = None) -> dict:
        """Save a change as a new revision (history is never rewritten). Pass expect_head from get_project/preview_change
        so a concurrent edit is refused instead of overwritten.
        provenance: {param: {"source": "measured"|"specified"|"calibrated"|"assumed", "sigma": mm, "instrument": str, "note": str,
        "tolerance": ±t | [lower, upper]}} (tolerance_stack uses a recorded tolerance before sigma). A parameter the
        design does not have, or a key not listed here, is refused by name. Use "measured" only for numbers the user measured and gave you. With run=True outputs are regenerated."""
        st = studio()
        def go():
            p = st.load(project)
            st.commit(p, values, note, _origin(ctx), provenance, expect_head=expect_head)
            return st.load(project)["head"]
        head = await _run(go)
        act(project, "commit", f"r{head:02d}: {note or ', '.join(f'{k}={v:g}' for k, v in values.items())}", ctx)
        res: dict[str, Any] = {"head": head}
        if run:
            res["pipeline"] = await _pipeline_after(st, project)
        res["project"] = await _run(digest, st, project)
        return res

    @mcp.tool(annotations=RW)
    async def run_pipeline(project: str, force: bool = False, wait_s: float = 45) -> dict:
        """Regenerate whatever is not current: solid -> exports -> checks -> slice. Exports: STEP, STL, OBJ and GLB,
        plus a 3MF (each body with its colour and material) for a 3D model (purpose "model"); a design for printing
        gets its 3MF from the slice. A design of several parts also gets a STEP and STL per part, named by part. The
        head revision's files are copied to the design's outputs folder (earlier revisions' files move to
        outputs/history/rNN/): output_files lists them with paths (get_project too). Cached outputs are reused unless
        force=True. Returns when done or after wait_s; then poll get_job."""
        st = studio()
        jid = st.run(project, None, force, supersede=True)    # now: it also takes the place of a run waiting for quiet
        job = await _wait_job(st, jid, max(1.0, min(wait_s, 300)))
        return job_digest(job) | ({"project": await _run(digest, st, project)} if job["state"] != "running" else
                                  {"next": f"get_job(project='{project}', job='{jid}')"})

    @mcp.tool(annotations=RW)
    async def export_part(project: str, part: str = "", rev: int | None = None) -> dict:
        """Export one part of an assembly: its STEP and STL (as built, in the design's frame), in seconds, without
        the whole design's pipeline. part: a part id, its label or its number (1 = first); empty: the list of parts
        (with how many identical copies each has), nothing written. For a large assembly whose full export or checks
        did not finish, or to hand over a single part. The paths are in the result; "delivered": the same files in the
        design's outputs folder (outputs/parts/, the head's only), the paths to name in the reply."""
        st = studio()
        def go():
            p = st.load(project)
            res = st.export_part(p, part, rev)
            files = [res[k] for k in ("step", "stl") if isinstance(res.get(k), str)]
            if part and files:
                from . import outputs
                _deliver(st, project, f"part_{outputs.safe(res.get('part') or res.get('label') or part)}", res, files,
                         subdir="parts", source="export_part")
            return res
        res = await _run(go)
        if part:
            act(project, "export", f"Exported part {res.get('label') or part} (STEP, STL)", None)
        return res

    @mcp.tool(annotations=RO)
    async def get_job(project: str, job: str, wait_s: float = 30) -> dict:
        """Get a job's status: a pipeline job started by run_pipeline/commit_change; waits up to wait_s for it to finish."""
        st = studio()
        if job not in st.jobs:
            raise ToolError("Unknown job. Jobs are kept on disk under the data folder; check the id from the call that started it.")
        asked, seen = job, set()
        while (job in st.jobs and st.jobs[job].get("superseded_by") and job not in seen      # a newer commit's run
               and st.jobs[job].get("kind", "pipeline") == "pipeline"   # a photo or study keeps its own result
               and st.jobs[job]["superseded_by"] in st.jobs):            # a newer run already cleared: stay here
            seen.add(job)
            job = st.jobs[job]["superseded_by"]
        rec = _job(st, job)
        if rec.get("quiet_until") and wait_s > 0:
            rec["quiet_until"] = time.time()               # someone is waiting for it: start now
        out = job_digest(await _wait_job(st, job, max(0.0, min(wait_s, 300))))
        if job != asked:
            out["replaces"] = asked
            out["note"] = (f"Job {asked} was replaced by {job}, which runs for a newer revision; this is that job.")
        if out["state"] == "running":
            from . import progress
            w = progress.now().get("waiting")
            if w and (not w.get("project") or w.get("project") == project):
                out["waiting_on"] = w
        return out

    @mcp.tool(annotations=RO, structured_output=False)
    async def render(project: str, view: str = "iso", highlight: str | None = None, rev: int | None = None,
                     values: dict[str, float] | None = None, upto: str = "", colour: str = "appearance",
                     ctx: Context = None) -> list:
        """Render the part as an image. Look at the part. Returns a PNG rendered from the real kernel geometry, in the design's looks.
        view: iso, iso_back, front, back, left, right, top, bottom, "sheet" (four views at once), or for a design with
        several parts "assembled" (put together) and "exploded" (pulled apart along its explode offsets).
        highlight: a feature id to pick out. values: render an uncommitted candidate (same as preview_change).
        upto: a feature id: the head as it stood after that feature (the rollback bar; the features up to it load from
        their checkpoints, nothing is saved).
        colour: "appearance" (default) draws the colours as the viewport shows them: a part's own colour, then the
        appearance() zones on their faces, then the design's colour, then the material's (set_appearance); a design
        with none is coloured by feature. "features": one colour per feature, for telling features apart."""
        st = studio()
        def go():
            if colour not in rendering.COLOURS:
                raise StudioError(f"Unknown colour mode “{colour}”.", "colour: appearance (the design's looks) or features.")
            p = st.load(project)
            recipe = st.recipe(p, rev)
            feats = [{"id": f.id, "label": f.label} for f in recipe.features]
            if highlight and highlight not in [f["id"] for f in feats]:
                raise StudioError(f"Unknown feature “{highlight}”.", "Features: " + ", ".join(f["id"] for f in feats))
            # the picture's name first: a render made before needs no view (no kernel call at all)
            if upto:
                from . import modelling
                uv = modelling.view_upto(st, p, upto)
                lab = next((f["label"] for f in feats if f["id"] == upto), upto)
                title = f"{p['name']} - r{p['head']:02d} up to {lab} (rollback, not saved)"
                key = "upto-" + H(st.rid(p), upto)
            elif values:
                unknown = [k for k in values if k not in st.rev(p)["values"]]
                if unknown:                              # a draft value the design does not read: refused, not drawn
                    from .studio import unknown_params
                    raise unknown_params(unknown, st.rev(p)["values"])
                draft = {**st.rev(p)["values"], **{k: float(x) for k, x in values.items()}}
                title, key = f"{p['name']} - r{p['head']:02d} + DRAFT (not saved)", "pv-" + H(st.rid(p), draft)
            else:
                n = rev or p["head"]
                title, key = f"{p['name']} - r{n:02d}", st.keys(p, n)["geometry"]
            key = rendering.picture_key(p, key, colour)  # the board it holds and the looks it is drawn in
            cache = st.dir(p["id"]) / "artifacts" / "renders"
            cache.mkdir(parents=True, exist_ok=True)
            f = cache / f"{key}-{view}-{highlight or 'all'}-v{rendering.VERSION}.png"
            said = f.with_suffix(".caption.txt")
            if f.exists() and said.is_file():
                return f, said.read_text(encoding="utf-8")
            v = uv if upto else st.preview(p, values) if values else st.view(p, n)
            if colour == "appearance":                   # the person's colours and the zones, as the viewport shows them
                v = rendering.with_looks(v, p, highlight)
            v = rendering.with_board(v)                  # a board it holds is drawn in it, in its own colours
            if view in rendering.POSES:
                try:
                    v = rendering.posed(v, view)
                except ValueError as e:
                    raise StudioError(str(e))
            views = ["iso", "front", "top", "right"] if view == "sheet" else ["iso"] if view in rendering.POSES else [view]
            if not f.exists():
                size = (640, 460) if view == "sheet" else (960, 680)
                try:
                    pngs = [rendering.render_png(v, feats, vw, highlight, size=size, title=title) for vw in views]
                except ValueError as e:
                    raise StudioError(str(e))
                f.write_bytes(pngs[0] if len(pngs) == 1 else rendering.contact_sheet(pngs))
            caption = (f"{title}. Rendered from the kernel tessellation ({v['triangles']} triangles), "
                       f"bounding box {' x '.join(f'{b - a:.1f}' for a, b in zip(*v['bbox']))} mm. File: {f}")
            try:
                said.write_text(caption, encoding="utf-8")
            except OSError:
                pass
            return f, caption
        f, caption = await _run(go)
        act(project, "look", f"Looking at the {view} view" + (f", {highlight}" if highlight else "")
            + (" of a draft" if values else ""), ctx, view=view, highlight=highlight, values=values)
        return [Image(path=f), caption]

    @mcp.tool(annotations=RO, structured_output=False)
    async def animate(project: str, kind: str = "turntable", from_rev: int | None = None, to_rev: int | None = None,
                      to_values: dict[str, float] | None = None, frames: int = 24, fmt: str = "gif") -> list:
        """Animate a design. Make motion from real geometry. kind="turntable" spins the head revision. kind="morph" builds every in-between
        design from from_rev (default: head) to to_rev or to_values, so you can show how a change transforms the part.
        kind="motion" plays the mechanism (motion_study's default driver, loops solved) as an MP4 film (ffmpeg; frames
        is the frame count). Returns the file path and a still, and the copy delivered to the design's outputs folder
        (outputs/images/). fmt: gif or webp (turntable and morph)."""
        st = studio()
        def go():
            from . import animate as anim
            p = st.load(project)
            d = st.dir(project) / "artifacts" / "motion"
            if kind == "turntable":
                out = d / f"r{p['head']:02d}-turntable.{fmt}"
                info = anim.turntable(st, p, out, frames=max(12, min(frames, 72)))
            elif kind == "morph":
                a = st.rev(p, from_rev)["values"]
                unknown = [k for k in (to_values or {}) if k not in a]
                if unknown:                              # a value the design does not read: refused, never dropped
                    from .studio import unknown_params
                    raise unknown_params(unknown, a)
                if to_values:
                    b = {**a, **{k: float(v) for k, v in to_values.items()}}
                elif to_rev:
                    b = st.rev(p, to_rev)["values"]
                else:
                    raise StudioError("A morph needs to_rev or to_values.")
                out = d / f"morph-{H(a, b)[:8]}.{fmt}"
                try:
                    info = anim.morph(st, p, a, b, out, frames=max(8, min(frames, 48)), title=p["name"])
                except ValueError as e:
                    raise StudioError(str(e))
            elif kind == "motion":
                from . import motion
                r = motion.run(st, p, frames=max(12, min(frames, motion.MAX_FRAMES)), video=True)
                v = r.get("video") or {}
                if not v.get("file"):
                    raise StudioError(v.get("error") or "The motion film could not be made.")
                return v, Path(v["still"])
            else:
                raise StudioError("kind is turntable, morph or motion.")
            from PIL import Image as PImage
            still = out.with_suffix(".png")
            im = PImage.open(out)
            im.seek(min(im.n_frames - 1, im.n_frames // 3))
            im.convert("RGB").save(still)
            return info, still
        def kept(info):                               # the film where the person finds it (outputs/images/)
            from . import outputs
            f = Path(info["file"])
            return outputs.delivered_line(_deliver(st, project, f"animate_{kind}", None, {f.suffix: f},
                                                   subdir="images", source=f"animate ({kind})"))
        info, still = await _run(go)
        line = await _run(kept, info)
        return [Image(path=still), f"{info['kind']}: {info['file']} ({info['frames']} frames, {info['bytes'] // 1024} kB)"
                + (f". Frames that did not build: {info['skipped']}" if info.get("skipped") else "") + f". {line}"]

    @mcp.tool(annotations=RO)
    async def compare_revisions(project: str, a: int, b: int) -> dict:
        """Compare two revisions. What changed between two revisions: parameters, features, interfaces, stability, fit."""
        st = studio()
        def go():
            p = st.load(project)
            cand = st.head_summary(p, b)
            return {"a": a, "b": b, "note_a": st.rev(p, a)["note"], "note_b": st.rev(p, b)["note"],
                    **impact_digest(st.impact(p, st.rev(p, b)["values"], cand, base_rev=a))}
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def geometry_diff(project: str, a: int, b: int | None = None) -> dict:
        """Diff the geometry of two revisions. What changed in the solid between revision a and b (default the head): material added (b minus a) and removed
        (a minus b), each with its volume in mm³, number of separate regions and bounding box, computed with booleans on
        the B-rep. Also writes a picture (added green, removed red, the rest grey); look at it with the returned path."""
        st = studio()
        def go():
            from . import geomdiff
            p = st.load(project)
            d = geomdiff.compute(st, p, a, b)
            return {**d, "png": str(geomdiff.png_path(st, p, d))}
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def manufacturability(project: str, process: str = "", options: dict | None = None, rev: int | None = None,
                                view: str = "") -> dict:
        """Check a design for a manufacturing process. Every rule of the process measured on the exact solid, each
        limit with the published guide it comes from (title, publisher, the date it was read) or "computed" when it
        is geometry: process cnc (3/4/5-axis access for a flat end mill, internal corners against the tool and the
        cavity depth, tool reach, thin walls, holes, setups), injection (a proposed pull direction and parting line,
        undercuts with the side action or lifter each needs, draft per face, wall range per resin, projected area,
        clamp tonnage), fdm, sla, sls, mjf, lpbf (walls, overhangs, holes, enclosed voids, build volume), sheet_metal
        (the part unfolded and folded back, flange length, holes to edge and bend, hems; flat_pattern has the rest).
        Default process: the design's own (purpose print: fdm).
        options: cnc {tool_d (mm, needed), material: metal|plastic, axes: 3|4|5, flute_l, holder_d, rotary_axis};
        injection {resin: abs|pc|pp|nylon|..., pull: [x,y,z] or "auto", cavities, textured}; printing {up: [x,y,z],
        machine: [x,y,z] mm, alloy for lpbf}; sheet_metal {material, k, method: table|din6935, forming}; any process {overrides: {rule_id: {fail, warn}}} for a shop's limits
        (recorded as specified; every rule id one of the process's rows and each override a number for fail and/or
        warn, else refused naming the rule ids; an override stands in only for the limit it gives). A rule whose input is missing is not checked, and the verdict is then "not proven",
        never a pass. Returns rows (one per rule), findings (where, value, limit), the proposed fixes (apply_fix),
        the overlay file the viewport draws (form-dfm-overlay/1) and, with view (iso, top, ...), a picture."""
        st = studio()
        def go():
            from . import dfm
            p = st.load(project)
            res = dfm.check(st, p, process or None, options or {}, rev)
            out = dfm.summary(res)
            out["fixes"] = [{k: v for k, v in f.items() if k != "attempts"} for f in res.get("fixes", [])]
            out["document"] = _doc(st, project, f"dfm_{res.get('process') or process or 'default'}",
                                   {**out, **({"rev": rev} if rev is not None else {})}).get("document")
            if view and res.get("overlay_file"):
                out["png"] = dfm.render(st, p, res, view)
            return out
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def apply_fix(project: str, process: str = "", fix: str = "", options: dict | None = None, apply: bool = True,
                        accept_trades: bool = False, expect_head: int | None = None) -> dict:
        """Fix a manufacturability finding and prove it. Takes a fix id or rule id from manufacturability (default the
        first fix proposed): draft on the faces along the pull, internal corners raised to the tool radius, escape
        holes from enclosed voids, a wall or hole set by a parameter. The edit is written into the design's source
        as edit_design ops (a parameter and a feature, or set_param), built and checked without saving (the preview),
        then saved as a new revision and checked again on the new head from a fresh measurement. Returns fixed (true
        only when that second check passes the rule), the ops, the rows before and after, any other rule the change
        made worse (a trade: not applied unless accept_trades), and before and after pictures. apply=false stops
        after the preview. Pass the same options as manufacturability and expect_head."""
        st = studio()
        def go():
            from . import dfm
            p = st.load(project)
            return dfm.apply_fix(st, p, process or None, fix or None, options or {}, apply=apply,
                                 accept_trades=accept_trades, expect_head=expect_head)
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def flat_pattern(project: str, kind: str = "auto", options: dict | None = None, kerf: float = 0.0,
                           rev: int | None = None, out: str = "") -> dict:
        """Lay a part flat for cutting and write the DXF and the flat blank as STEP. kind "flat" (a bent sheet-metal
        part): the solid's skin recognised (flat faces and cylindrical bends of one thickness), unfolded with a bend
        allowance θ·(r + K·t) whose K-factor is by default DIN 6935 from each bend's own r/t, its source named in
        the result and the DXF (options: k for your shop's own value, recorded as specified; method table for the
        generic table by material al_5052_h32|al_6061_t6|steel_mild|steel_304|copper and forming
        air|bottoming|coining), then folded back from the flat pattern's own numbers and compared with the solid
        (verify.max_mm against 0.01 mm). The DXF has CUT (closed contours, no split straight runs), BEND_UP and
        BEND_DOWN (centre lines), BEND_ZONE (each bend's two tangent lines), ETCH (label as outlines:
        options.label) and NOTES (angle, radius, K and its source, allowance BA and deduction BD per bend). What
        cannot be unfolded is named with the face and why (a louvre, an edge round, two thicknesses). kind "profile"
        (any flat part for laser, waterjet or router): the outline of its largest flat face, with kerf (mm)
        offsetting the cutter's path half the kerf away from the material. "auto": flat when the part has bends, else
        profile. Returns the summary, the bends (allowance_mm, deduction_mm, tangents, k_source), the verification,
        and full absolute paths: dxf, step (the flat blank, volume checked against area x t), png, and "document"
        (the same files in the design's outputs folder); quote paths whole. out: write the DXF there too. options keys: k, method,
        material, forming, label, label_at; any other is refused. kerf is for a profile: with a bent part it is
        refused (the flat pattern's DXF is the part's true outline; the shop applies its kerf). A flat pattern that is
        not proven (it does not fold back to the solid, or overlaps itself) writes no DXF (dxf null, dxf_withheld
        says why). "auto" that falls back to a profile says why the part did not unfold (unfold_reasons)."""
        st = studio()
        def go():
            from . import sheet
            from .strict import strict_choice, strict_keys
            p = st.load(project)
            o = strict_keys(options, sheet.OPTION_KEYS, "flat_pattern options")

            def kept(r: dict) -> dict:
                """The cut file delivered in the design's outputs folder beside the result (form/outputs.py)."""
                files = {e: Path(r[e]) for e in ("dxf", "step", "png") if isinstance(r.get(e), str) and Path(r[e]).is_file()}
                if rev not in (None, p["head"]):
                    r["rev"] = rev
                return _doc(st, project, "flat_pattern" if r.get("kind") == "flat pattern" else "profile", r, extra=files)
            strict_choice(kind, ("auto", "flat", "profile"), "flat_pattern kind")
            if kind in ("auto", "flat"):
                res = sheet.flat_pattern(st, p, o, rev, out=out or None)
                if kind == "flat" or res.get("bends") or not res.get("entities"):
                    if kind == "auto" and not res.get("entities"):
                        pr = sheet.profile(st, p, kerf, o.get("label"), rev, out=out or None)
                        if pr.get("entities"):
                            return kept({"kind": "profile", **{k: v for k, v in pr.items() if k not in ("entities", "exact", "etch")},
                                         "unfold_reasons": [r.get("why") for r in res.get("reasons") or []],
                                         "why_profile": "The part did not unfold as sheet metal, so its profile was cut "
                                                        "instead; unfold_reasons says why."})
                    if kerf:
                        raise StudioError(f"kerf={kerf:g} is for a profile; this part's result is a flat pattern ("
                                          f"{len(res.get('bends') or [])} bends), to which no kerf is applied.",
                                          "Call again with kerf=0: the flat pattern's DXF is the part's true outline, and "
                                          "the shop applies its own kerf; or kind=\"profile\" for a flat part.")
                    return kept({"kind": "flat pattern", **sheet.summary(res), "dxf": res.get("dxf"), "png": res.get("png"),
                                 **({"dxf_withheld": res["dxf_withheld"]} if res.get("dxf_withheld") else {})})
            pr = sheet.profile(st, p, kerf, o.get("label"), rev, out=out or None)
            return kept({"kind": "profile", **{k: v for k, v in pr.items() if k not in ("entities", "exact", "etch")}})
        return await _run(go)

    @mcp.tool(annotations=RO)
    async def cut_file_check(path: str = "", project: str = "", process: str = "laser", options: dict | None = None) -> dict:
        """Check a DXF before a shop cuts it, or a design's own flat pattern or profile (written to DXF and read
        back). process laser|waterjet|router. Layers are read by intent from their names (cut, bend, etch, ignore;
        an unknown layer is taken as cut and listed). Rules, each with the fabricator page it came from (SendCutSend,
        Protolabs) or marked unsourced: closed contours, duplicate and overlapping lines, crossing contours, tiny
        segments, text not converted to outlines, cut geometry on one layer, units, the smallest hole or slot (per
        process; laser 50 % of t), hole to edge, hole to bend line, inside corner radius (waterjet, router), part
        size (router). options: t (thickness, mm; needed for the rules in multiples of t), units (mm|in, overrides
        the file), material (router size limit). Returns rows, findings with places, and the layers it read."""
        st = studio()
        def go():
            from . import sheet
            from .sheet import cutcheck
            proc = cutcheck.process_id(process)
            if path:
                return sheet.cut_check(path, proc, options or {})
            if not project:
                raise StudioError("Give path (a DXF) or project.")
            return sheet.cut_check(None, proc, options or {}, st, st.load(project))
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def bend_order(project: str, options: dict | None = None, rev: int | None = None) -> dict:
        """Find an order in which a press brake can form every bend of a sheet-metal part, with a stated tool model:
        a V-die of 8 × t (Bystronic's rule, cited), an 88° groove, a gooseneck punch of stated dimensions sectioned to
        the bend's length, the part air-bent and checked at 25, 50, 75 and 100 % of each bend against punch, ram,
        die and bed, turned end for end when that helps. Returns the sequence (or that none exists with these
        tools, or that the search budget ran out), each bend's collisions alone and after all others, the model with
        its dimensions and evidence, and its limits (2D cross-section, no springback, hems need other tools).
        options: punch gooseneck|straight, die_v (mm, more than zero), and the flat_pattern K-factor options (k,
        method, material, forming, label, label_at); any other key or punch is refused."""
        st = studio()
        def go():
            from . import sheet
            return sheet.bend_order(st, st.load(project), options or {}, rev)
        return await _run(go)

    @mcp.tool(annotations=RO)
    async def service_preflight(project: str = "", path: str = "", service: str = "sendcutsend", material: str = "",
                                thickness: float | None = None, fetched: bool = False) -> dict:
        """Check a part's flat pattern or DXF against a cut service's dated rule tables before a person sends it:
        material and thickness offered, part size per material and thickness, bending offered, bend angle, the
        service's bend radius and K-factor, minimum flange, bend length, smallest hole, hole to edge, and the cut-file
        rules. Each row is pass/fail/warn/not_checked with a mark (✅ ❌ ❓) and the page and date it was read; a table
        read over 90 days ago says so. Nothing is uploaded and nothing is ordered. project or path (a DXF; give
        thickness in mm). service: sendcutsend. material: al_5052_h32 or steel_mild. fetched=True: the tables the
        person last fetched (service_specs)."""
        st = studio()
        def go():
            from . import sheet
            if path:
                return sheet.service_preflight(st, None, service=service, material=material or None, t=thickness,
                                               path=path, fetched=fetched)
            if not project:
                raise StudioError("Give project or path.")
            return sheet.service_preflight(st, st.load(project), service, material or None, thickness, fetched=fetched)
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def cam_plan(project: str, tools: list | None = None, material: str = "", options: dict | None = None,
                       rev: int | None = None) -> dict:
        """Plan the CNC machining of a design on a 3-axis mill or router. Operations come from the part's shape:
        facing, spotting then drilling (pecking when deep) and helical boring, adaptive clearing at constant engagement, 2.5D
        finishing of floors and walls, 3D finishing (parallel and waterline, by drop-cutter), chamfering, and the
        outline. How the part is held (workholding): "auto" turns it over on a machining centre, a second setup
        facing its underside to thickness from a blank with a skin under the part (the outline is cut into the skin,
        no tabs, nothing below the blank); "one" (or "tabs", and a router or a part with no straight side to hold) is
        a single setup with the outline cut through on tabs. Every setup says what holds it, where, and how deep the
        cuts go below the blank (workholding.text). tools: short names ("6mm-flat", "3mm-ball", "6mm-bull-r1", "5mm-drill",
        "6mm-chamfer-90", "50mm-face") or {kind: flat|ball|bull|drill|chamfer|face, d, flutes (inserts for a face
        mill), flute_l, length, holder_d, holder_l, corner_r, angle, material: carbide|hss}; a tool whose flute length
        or stick-out was not given is "assumed". A wide blank is faced with a face mill: yours, else one from the
        library (said in the notes, assumed until you give yours; face_mill: "off" faces with the end mill).
        material: a row of the speeds table (aluminum, brass, steel, stainless, acrylic, polycarbonate, ...); end
        mills are chip load x flutes x RPM, drills feed per revolution x RPM, chamfer mills at their effective
        diameter, each from a cited table and each number marked sourced/computed, specified or assumed.
        options: {machine: {name: haas-vf2 (published limits), kind: vmc|router, rapid, accel, junction_deviation,
        max_feed, max_rpm, tool_change_s, travel: [x, y, z]} (none given: a VF-2's limits, assumed and said in
        machine_assumed), workholding: auto|flip|one|tabs, stock: {margin_xy, margin_top, margin_bottom} or {size:
        [x, y, z]} (not given: a sawn blank larger than the part by the stock table's margin a side, so the outline
        is machined; {margin_xy: 0} only for a blank already cut to the part's size), setups: "auto" (from the
        manufacturability check's
        access analysis) or ["+Z", "-Z", ...], origin: corner|center, zero: top|bottom, ops: [{op: face|adaptive|
        finish|contour|spot|drill|bore|chamfer|raster|waterline, tool, stepover, stepdown, feeds: {rpm, feed, plunge},
        ...}], feeds: {tool_id or operation: {rpm, feed, plunge}} (the person's own numbers: specified), tolerance,
        leftover_tolerance, chamfer (mm), tabs, cutout, spot: true (default: drilled holes are spotted first with a
        pointed chamfer mill or spot drill among the tools; false: no spot)}. Every key is read strictly: an unknown key, operation
        parameter, tool field or feeds key (a tool id of this plan or an operation), or a zero/origin/kind outside its
        values is refused with the accepted ones, never dropped. Clearing depth is held to the material and machine
        (half the diameter in steel, half again on a router; a deeper stepdown given is a warning that blocks a
        release); a router's feed is 0.6 x the table's (assumed). Returns the setups with their operations, speeds
        and feeds with sources, stepdowns with their limit, what is assumed (each blocks a release), warnings and
        notes, and "unreached": every feature no setup reaches (a pocket on the underside, a hole across the tool
        axis), where and how big, and proposed_setups that would reach them; a program with such a feature never
        simulates as a pass. A plan is not checked: cam_post writes the G-code and simulates it."""
        st = studio()
        def go():
            from . import cam
            o = dict(options or {})
            if tools:
                o["tools"] = tools
            if material:
                o["material"] = material
            cam.clean(o)                              # read strictly before the project is opened
            p = st.load(project)
            return cam.plan_summary(cam.plan(st, p, o, rev))
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def cam_post(project: str, machine: str = "", units: str = "", wcs: str = "", include: bool | None = None,
                       options: dict | None = None, line_numbers: bool = False) -> dict:
        """Write the G-code of the design's CAM plan for a controller, read it back and simulate it from the file.
        machine: grbl, linuxcnc, fanuc (generic), haas or marlin (Marlin with a spindle). units mm or inch; wcs G54
        to G59. Each dialect gets its own modal codes, tool changes (M6 and G43 where the controller has them, a
        pause where it does not), drilling cycles (G81/G83 or written out) and ending. The posted file is parsed as
        that controller reads it, compared with the plan move for move, and run on a stock model with the tools'
        real shapes: gouge (exact distance of the part's surface into the cutter), leftover volume and places,
        rapids through stock, shank and holder collisions, cycle time under the machine's stated limits. Every
        result is "simulated, not proven on a machine". include=true asks for the program to go into the next
        release: that needs a current simulation with no gouge or collision, no assumed tool, speed or feed, and
        the person's approval (request_release). options: plan first with these (as cam_plan). Returns the files,
        the first lines, the simulation and the release status; "delivered": the G-code (one file per setup) and the
        setup sheet in the design's outputs folder (outputs/cam/), the paths to name in the reply."""
        st = studio()
        def go():
            from . import cam
            if options:
                cam.clean(options)                    # read strictly before the project is opened
            p = st.load(project)
            res = cam.post(st, p, machine or None, options, units or None, wcs or None, include, line_numbers)
            return _deliver_result(st, project, "cam", res, source=f"cam_post ({res.get('post')})")
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def cam_simulate(project: str, cell: float | None = None, force: bool = False) -> dict:
        """Simulate the design's posted CNC program again from its file and say where it stands. The stock is a
        height field (cell: mm, default a quarter of the smallest tool radius, at most 0.25); the tool's real shape
        is swept along the motion parsed from the G-code. Returns per setup: gouge (max mm, where, which
        operation), leftover (volume, max, regions), collisions, removed volume and cycle time per operation, with
        the machine limits used; the file the viewport draws (form-cam-view/1: toolpaths coloured by operation, the
        stock with gouge and leftover marked); and status: current, or stale and why (the design, tools, options,
        speeds table or post changed, or the file was edited). The summary's verdict is "fail" while material is
        left beyond leftover_tolerance (patches of three cells or more), a feature no setup reaches remains (listed in
        summary.unreached with summary.proposed_setups), or a move goes beyond machine.travel. Simulated, not proven
        on a machine."""
        st = studio()
        def go():
            from . import cam
            p = st.load(project)
            out = cam.simulate(st, p, sim_cell=cell, force=force)
            out["status"] = cam.status(st, p)
            return out
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def add_text(project: str, text: str, at: list[float], normal: list[float], height: float = 6.0,
                       depth: float = 0.6, sunk: bool = False, up: list[float] | None = None,
                       expect_head: int | None = None) -> dict:
        """Put raised (or, with sunk, cut-in) lettering on a flat face of a Python design, as a real feature of its source:
        a new revision whose build adds a stage text_N with Form Studio's bundled font. at: a point on the face and
        normal: its outward normal, both in design millimetres (analyze_selection on a face returns them). height is the
        cap height, depth how far the letters stand out or sink in. Returns the new head, the marks and printability
        (stroke width against the nozzle, computed on the glyphs). Remove one with remove_text."""
        st = studio()
        def go():
            from . import engrave
            p = st.load(project)
            out = engrave.add(st, p, text, at, normal, height, depth, sunk, up, expect_head, origin="agent")
            out["printability"] = engrave.printability(text, height, depth, sunk, st.slicer_info(p=p).get("nozzle_mm"))
            return out
        return await _run(go)

    @mcp.tool(annotations=RW, structured_output=False)
    async def add_feature(project: str, kind: str, at: list[float] | None = None, normal: list[float] | None = None,
                          size: str = "M3",
                          hole: str = "", height: float | None = None, outer_d: float | None = None,
                          hole_d: float | None = None, hole_depth: float | None = None, length: float | None = None,
                          thickness: float | None = None, width: float | None = None, lip: float | None = None,
                          lip_height: float | None = None, up: list[float] | None = None, allow_strain: float | None = None,
                          expect_head: int | None = None, feature: str = "", code: str = "", label: str = "",
                          role: str = "structure", after: str = "", partial: bool = False,
                          picks: list[dict] | None = None, radius: float | None = None, standard: str = "",
                          fit: str = "", nominal: float | None = None, d: float | None = None, style: str = "",
                          depth: float | None = None, of: str = "", mode: str = "", count: int | None = None,
                          pitch: float | None = None, angle: float | None = None, axis: Any = None,
                          origin: list[float] | None = None, preview: bool = False, sketch: dict | None = None,
                          axis_entity: int | None = None, options: dict | None = None, verbose: bool = False,
                          ctx: Context = None):
        """Add a feature to a Python design as a new revision, built in the kernel; returns the head, build_log, a
        short status (verbose=True: the whole project) and a six-view sheet and a section: look. A failure makes no
        revision and returns the diagnosis, naming the input it could not use (partial=True
        saves it left out, release blocked). preview=True builds and reports, saves nothing. Remove: remove_feature.
        kind="code" (a FeatureDesign): runs edit_design's insert op (feature, code, label, role, after); prefer
        edit_design itself.
        On a flat face (at / normal from analyze_selection): "boss" (size M2..M20, "M6x0.75" a fine thread; hole
        tapped (default) = tap drill (coarse M2..M6 from the table, otherwise D - P), clearance = ISO 273 (M2..M20),
        insert = heat-set insert hole (M2..M5); height, outer_d, hole_d, hole_depth, up), "snap_hook" (length,
        thickness, width, lip, lip_height, up); checked: boss wall vs nozzle, hook strain 1.5·t·y/L² vs allow_strain.
        A key the kind does not use is refused and named, never dropped. Threads are ISO metric only: UNC, UNF, NPT
        and BSP are refused (use a plain hole with its d).
        Picked (one named method plus parameters; refused with the reason when it cannot be made):
        "fillet" (radius), "chamfer" (length), "hole" (one face pick; standard (or hole=) clearance (size M2..M20,
        fit close|normal|loose), tapped (size "M6" or "M6x0.75", or pitch=0.75: tap drill from the table for coarse
        M2..M6, otherwise D - P), iso286 (nominal, fit e.g. H7, mid-tolerance) or plain (d); style
        plain|counterbore|countersink (head_d, head_depth, head_clearance); depth (or hole_depth) 0 = through; any
        other key is refused), "pattern" (of = feature id; linear: axis, count, pitch;
        polar: axis, origin, count, angle; or from a picked edge), "shell" (thickness; pick the open face or none).
        picks: [{"at": [x, y, z]}] in mm, kept as stable queries, not indexes.
        From a sketch: "extrude" | "cut" | "revolve" | "groove" (a revolve that cuts), sketch = {"plane": {"datum": "XY"|"XZ"|"YZ", "offset": mm}
        (or {"ref": datum id}, or picks on a face), "points": [[x, y], ...], "entities": [{"k": "line", "p": [i, j]},
        {"k": "circle", "p": [c], "r": r}, {"k": "arc", "p": [centre, start, end]}], "constraints": [...]}, indexes
        into points; depth (cut 0 = through), angle, axis_entity (the index of the line a revolve turns about; one
        "construction": true line is used on its own). Schema and worked examples: design_guide(topic="sketch").
        Named dimensions become parameters "<feature>_<name>".
        options= end conditions, extrude/cut: end blind|through|next|face|vertex|offset|mid; to_at (face point),
        to (vertex), offset, reverse, draft; end2, depth2, to2_at, offset2, draft2; thin, thin_mode one|mid|two,
        thin2; new_body. Revolve and groove: end angle|face, angle2, mid, reverse.
        options= for: "sweep" (sketch profile; path sketch or path_picks; twist; cut, new_body), "loft" (sections:
        2+ sketches or {"at": [x, y, z]} for a flat face of the part; ruled), "rib" (open line; thickness; direction parallel|normal; flip), "mirror" (plane
        XY|XZ|YZ + plane_offset, datum id or {"at"}; of = ids, none = body), "draft" (face picks, angle, neutral,
        flip), "move_face" (picks, distance), "thicken" (face pick or sketch; thickness, both, new_body),
        "boolean" (op combine|subtract|intersect; target, tools: points inside), "split" (plane, keep
        both|above|below), "variable_fillet" (picks, r_start, r_end, start), "datum_plane" (base, offset, angle,
        about; a face pick; or through 3 points), "datum_axis" (through 2 points; base + origin; edge_at; planes)."""
        st = studio()
        from . import modelling
        options = dict(options or {})
        if "picks" in options:                       # picks written inside options: the same picks
            extra = options.pop("picks")
            if not isinstance(extra, list):
                raise ToolError("options.picks is a list of {\"at\": [x, y, z]}; give it as picks=[...].")
            picks = list(picks or []) + extra
        if isinstance(sketch, dict) and isinstance(sketch.get("plane"), dict) \
                and any(k in sketch["plane"] for k in ("picks", "at")):   # a sketch on a picked face
            pl = sketch["plane"]
            at = pl["picks"] if "picks" in pl else [{"at": pl.get("at")}]

            def _point(q):
                return (isinstance(q, (list, tuple)) and len(q) == 3
                        and all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in q))
            if (not isinstance(at, list) or not at
                    or not all(isinstance(q, dict) and _point(q.get("at")) for q in at)):
                raise ToolError('sketch.plane.picks is [{"at": [x, y, z]}] (or sketch.plane.at is [x, y, z]): one '
                                "point on the flat face to sketch on. Pick it from get_project's faces or "
                                "analyze_selection.")
            picks = list(picks or []) + at
            sketch = {**sketch, "plane": {"datum": "XY", "offset": 0}}    # replaced by the picked face's plane
        if kind == "hole":                           # a picked hole: the boss's own sizes are not a hole's
            boss_only = {k: x for k, x in dict(height=height, outer_d=outer_d, hole_d=hole_d, length=length, lip=lip,
                                                thickness=thickness, width=width, lip_height=lip_height, up=up,
                                                allow_strain=allow_strain, radius=radius).items() if x is not None}
            if boss_only:
                raise ToolError(f"add_feature hole: {', '.join(sorted(boss_only))} "
                                f"{'is' if len(boss_only) == 1 else 'are'} not used by a hole; nothing was made. Hint: a "
                                "hole takes standard (or hole) = clearance | tapped | iso286 | plain, size (M2..M20, "
                                "\"M6x0.75\" or pitch=0.75 for a fine thread), fit, nominal, d (a plain hole's Ø), style, "
                                "depth (or hole_depth; 0 = through), head_d, head_depth.")
        if kind in modelling.KINDS:
            o = {k: x for k, x in dict(radius=radius, length=length, thickness=thickness, standard=standard or None,
                                        size=size if kind == "hole" else None, fit=fit or None, nominal=nominal, d=d,
                                        style=style or None, depth=depth, of=of or None, mode=mode or None, count=count,
                                        pitch=pitch, angle=angle, axis=axis, origin=origin, after=after or None,
                                        feature_id=feature or None, sketch=sketch, axis_entity=axis_entity,
                                        label=label or None,
                                        hole=(hole or None) if kind == "hole" else None,
                                        hole_depth=hole_depth if kind == "hole" else None).items() if x is not None}
            o.update({k: x for k, x in (options or {}).items() if x is not None})
            if kind == "hole":                       # read strictly before the design is opened
                try:
                    modelling.hole_options(o)
                except StudioError as e:
                    raise _fail(e) from e
            draft = "draft-" + uuid.uuid4().hex[:10]

            def go_pick():
                p = st.load(project)
                pl = modelling.plan(st, p, kind, picks or [], **o)
                if preview:
                    pv = modelling.preview(st, p, pl["ops"])
                    pv.pop("rid", None)
                    return {"saved": False, "feature": pl["feature"], "summary": pl["summary"], "ops": pl["ops"],
                            "picked": pl["picked"], "preview": pv}
                r = modelling.commit(st, p, pl["ops"], expect_head, _origin(ctx), planned=pl)
                return {"saved": True, "head": r["head"], "feature": pl["feature"], "summary": r["said"],
                        "picked": pl["picked"], "preview": r["preview"], "changed": r["changed"],
                        "reused": len(r["reused"])}
            if not preview:
                act(project, "design", f"Adding {kind}", ctx, draft=draft)
            out = await _run(go_pick)
            if not verbose:
                out = _quiet_pick(out)
            if not out["saved"]:
                return [json.dumps(out, indent=1, default=str)]
            act(project, "commit", f"r{out['head']:02d}: {out['summary']}", ctx, draft=draft)
            out["pipeline"] = await _pipeline_after(st, project)
            dg = await _run(digest, st, project)
            bad = [c for c in dg.get("checks", []) if c.startswith(("FAIL", "WARN"))]
            if bad:
                out["checks_to_look_at"] = bad
            return await _with_views(st, project, out)
        if kind == "code":
            if not feature or not code:
                raise ToolError('kind="code" needs feature (its id) and code (one method).')
            op = {"op": "insert", "feature": feature, "code": code, "label": label, "role": role, "after": after}
            return await _edit(project, [op], expect_head, f"Added feature {feature}", True, partial, "block", True,
                               verbose, ctx=ctx, one=feature)
        if at is None or normal is None:
            raise ToolError(f'kind="{kind}" needs at and normal (a point on a flat face and its outward normal).')
        o = {k: v for k, v in dict(size=size if kind == "boss" or size != "M3" else None, hole=hole or None,
                                   height=height, outer_d=outer_d, hole_d=hole_d, hole_depth=hole_depth,
                                   length=length, thickness=thickness, width=width, lip=lip, lip_height=lip_height, up=up).items()
             if v is not None}       # a key the kind does not use is refused by feature_helpers.spec, never dropped
        def go():
            from . import feature_helpers as fh
            p = st.load(project)
            out = fh.add(st, p, kind, at, normal, expect_head, "agent", **o)
            out["checks"] = fh.checks(out["features"][-1], st.slicer_info(p=p).get("nozzle_mm"), allow_strain)
            return out
        out = await _run(go)
        rf = _refine_after(st, project, ctx)
        if rf and isinstance(out, dict):
            out["refinement"] = rf
        return out

    @mcp.tool(annotations=RO)
    async def get_sketch(project: str, feature: str) -> dict:
        """Get the sketch of a feature made from one (extrude, cut, revolve): its plane, points, entities (line, circle,
        arc) and constraints, solved by form.sketch2d: point positions, the profile, degrees of freedom left, and the
        named dimensions with their values (each is a parameter "<feature>_<name>"). Change it with edit_sketch."""
        st = studio()

        def go():
            from . import modelling
            return modelling.get_sketch(st, st.load(project), feature)
        return await _run(go)

    @mcp.tool(annotations=RW, structured_output=False)
    async def edit_sketch(project: str, feature: str, ops: list[dict] | None = None, sketch: dict | None = None,
                          expect_head: int | None = None, preview: bool = False, ctx: Context = None) -> list:
        """Edit a feature's sketch with ops (or send the whole sketch), as one revision. Ops, in order:
        {"op": "add_point", "at": [x, y]}; {"op": "add_line", "from": i | [x, y], "to": ...};
        {"op": "add_polyline", "points": [...], "close": true} (lines within 2 degrees of horizontal or vertical get that
        constraint); {"op": "add_rect", "at": [x, y], "size": [w, h]}; {"op": "add_circle", "center": i | [x, y], "r": 5};
        {"op": "add_arc", "center", "start", "end"}; {"op": "constrain", "kind": coincident|horizontal|vertical|parallel|
        perpendicular|tangent|equal|midpoint|on|symmetric|fix, "entities": [...], "points": [...]};
        {"op": "dimension", "kind": length|distance|hdist|vdist|radius|diameter|angle, "entities"|"points", "value",
        "name"} (a name makes it a parameter; "" keeps it fixed); {"op": "set", "name": "w", "value": 70};
        {"op": "move", "point": i, "to": [x, y]}; {"op": "delete", "constraint" | "entity": i};
        {"op": "construction", "entity": i}. "Make it symmetric" is a symmetric constraint about a construction line.
        Refused with the reason when the sketch would not solve (over-constrained, out of reach) or not close; nothing
        is saved then. preview=True builds and reports. The checks run again on the saved revision."""
        st = studio()

        def go():
            from . import handsketch, modelling
            p = st.load(project)
            eops, new = modelling.sketch_edit_ops(st, p, feature, ops, sketch)
            if preview:
                pv = modelling.preview(st, p, eops)
                pv.pop("rid", None)
                return {"saved": False, "ops": eops, "preview": pv}
            r = modelling.commit(st, p, eops, expect_head, _origin(ctx), note=f"Changed the sketch of {feature}")
            return {"saved": True, "head": r["head"], "summary": r["said"], "preview": r["preview"],
                    "solved": handsketch.solve(new, st.rev(st.load(project))["values"], feature + "_")}
        out = await _run(go)
        if not out["saved"]:
            return [json.dumps(out, indent=1, default=str)]
        act(project, "commit", f"r{out['head']:02d}: {out['summary']}", ctx)
        out["pipeline"] = await _pipeline_after(st, project)
        return await _with_views(st, project, out)

    @mcp.tool(annotations=RW)
    async def place_part(project: str, part: str = "", move: list[float] | None = None, rotate: dict | None = None,
                         scale: float = 1.0, joint: float | None = None, expect_head: int | None = None,
                         ctx: Context = None) -> dict:
        """Place a part of an assembly (or the body of a one-body design, part="") as the stage's gizmo does, written
        into the design's source as one revision. move: [dx, dy, dz] mm; rotate: {"axis": [x, y, z], "deg": d,
        "about": [x, y, z]}; scale (the body only). Parts attached to it (attach=) ride along. joint: a value along the
        part's own joint (mm for a slide, degrees for a hinge or cylindrical, within its travel): that pose becomes
        its assembled position, the parts below it ride along, and the joint's range shifts the other way so its ends
        stay where they were. Refused with the reason (a built-in building block, a placement written as an
        expression, a value outside the travel). Undo: checkout_revision to the head before."""
        st = studio()

        def go():
            from . import edits, stagetools
            p = st.load(project)
            if joint is not None:
                out = stagetools.place_joint(st, p, part, float(joint), expect_head)
            else:
                kids = stagetools.attached_to(edits.canonical(st, p)["source"], part) if part else None
                out = stagetools.place(st, p, part, move, rotate, scale, None, expect_head, kids)
            out.pop("project", None)
            return out
        out = await _run(go)
        act(project, "commit", f"r{out['head']:02d}: {out['note']}", ctx)
        st.run(project)
        return out

    @mcp.tool(annotations=RW, structured_output=False)
    async def redefine_feature(project: str, feature: str, change: dict, values: dict | None = None,
                               expect_head: int | None = None, preview: bool = False, ctx: Context = None) -> list:
        """Change a feature made by hand (add_feature) after it was made, as one revision: its choices and the
        geometry it was picked on. change, by kind: extrude/cut end, to_at, offset, reverse, draft, end2, depth2,
        thin...; revolve end, angle2, mid; fillet/chamfer/variable_fillet edges_at [[x, y, z], ...] (all its edges,
        picked again); draft/move_face faces_at; hole standard clearance|tapped|iso286|plain, size (M2..M6), fit
        (close|normal|loose, or H7 for iso286), nominal, d, style plain|counterbore|countersink, face_at (sizes from
        the standard, with the source in each parameter's doc); sweep path_at (points on a chain of the part's
        edges); loft section_faces {"1": [x, y, z]} (section 1 becomes that flat face; one past the last adds one);
        mirror/split plane XY|XZ|YZ, plane_at (a flat face), plane_ref (a datum plane id); split keep; boolean op;
        rib direction, flip. Picks are read on the solid as it stood before the feature. values: parameter values
        changed with it. Refused with the reason when the kernel cannot build it; nothing is saved then.
        preview=True builds and reports. Undo: checkout_revision to the head before."""
        st = studio()

        def go():
            from . import feature_redefine, modelling
            p = st.load(project)
            ops, note = feature_redefine.ops(st, p, feature, change or {}, values or {})
            if preview:
                pv = modelling.preview(st, p, ops)
                pv.pop("rid", None)
                return {"saved": False, "summary": note, "ops": ops, "preview": pv}
            h0 = p["head"]
            r = modelling.commit(st, p, ops, expect_head, _origin(ctx), note=note)
            return {"saved": True, "head": r["head"], "was": h0, "summary": r["said"], "preview": r["preview"],
                    "changed": r["changed"], "undo": f"checkout_revision(rev={h0})"}
        out = await _run(go)
        if not out["saved"]:
            return [json.dumps(out, indent=1, default=str)]
        act(project, "commit", f"r{out['head']:02d}: {out['summary']}", ctx)
        out["pipeline"] = await _pipeline_after(st, project)
        return await _with_views(st, project, out)

    async def _sketch_fix(kind, project, feature, sketch, path, tol, angle_tol, save, expect_head, ctx):
        st = studio()

        def go():
            from . import modelling, sketchfix
            if path:
                if kind == "constrain":
                    return {"saved": False, **sketchfix.import_profile(path, tol, angle_tol)}
                raw = sketchfix.from_dxf(path)
                skipped = raw.pop("skipped", {})
                return {"saved": False, **sketchfix.repair(raw, tol, angle_tol), "skipped_entities": skipped}
            p = st.load(project) if project else None
            data = sketch if sketch is not None else modelling.get_sketch(st, p, feature)["sketch"] if p else None
            if data is None:
                raise ValueError("Give a project and feature, a sketch, or the path of a DXF profile.")
            fn = sketchfix.constrain if kind == "constrain" else sketchfix.repair
            rep = fn(data, tol, angle_tol)
            if not (save and p and feature):
                return {"saved": False, **rep}
            eops, _new = modelling.sketch_edit_ops(st, p, feature, None, rep["sketch"])
            r = modelling.commit(st, p, eops, expect_head, _origin(ctx),
                                 note=f"{'Constrained' if kind == 'constrain' else 'Repaired'} the sketch of {feature}")
            return {"saved": True, "head": r["head"], "summary": r["said"], **rep}
        try:
            return await _run(go)
        except Exception as e:                      # noqa: BLE001 - every refusal comes back with its reason
            return {"ok": False, "error": str(e), "hint": getattr(e, "hint", "") or "Nothing was changed."}

    @mcp.tool(annotations=RW)
    async def constrain_sketch(project: str = "", feature: str = "", sketch: dict | None = None, path: str = "",
                               tol: float = 0.05, angle_tol: float = 1.0, save: bool = False,
                               expect_head: int | None = None, ctx: Context = None) -> dict:
        """Auto-constrain a sketch (a feature's, a sketch object, or a DXF profile at path, repaired first): adds
        coincident, horizontal/vertical, concentric, tangent, parallel/perpendicular, equal, symmetric (about the
        origin's axes) and fix constraints the geometry shows within tol (mm) and angle_tol (degrees), then dimensions
        at round values until fully constrained. Each is kept only if the sketch solves and the degrees of freedom
        drop. Returns dof before and after, what was added and why, and every point the solve moved (moved_beyond_tol
        lists those beyond tol). save=True writes it to the feature as one revision (named dimensions become
        parameters); otherwise nothing is saved."""
        return await _sketch_fix("constrain", project, feature, sketch, path, tol, angle_tol, save, expect_head, ctx)

    @mcp.tool(annotations=RW)
    async def repair_sketch(project: str = "", feature: str = "", sketch: dict | None = None, path: str = "",
                            tol: float = 0.05, angle_tol: float = 1.0, save: bool = False,
                            expect_head: int | None = None, ctx: Context = None) -> dict:
        """Repair a sketch (a feature's, a sketch object, or a DXF profile at path): closes gaps up to tol (mm), removes
        zero-length and duplicate edges, merges collinear segments (within angle_tol degrees) and reports
        self-intersections. No point moves more than tol; every moved point is listed. Returns dof before and after
        and whether the profile is closed. save=True writes it to the feature as one revision."""
        return await _sketch_fix("repair", project, feature, sketch, path, tol, angle_tol, save, expect_head, ctx)

    @mcp.tool(annotations=RW)
    async def standard_part(action: str = "search", query: str = "", spec: dict | None = None, project: str = "",
                            at: list[float] | None = None, normal: list[float] | None = None, depth: float | None = None,
                            qty: int = 1, cut: bool = True, snap: bool = True, part_id: str = "", step: bool = False,
                            expect_head: int | None = None) -> dict:
        """Standard parts to buy (screws, nuts, washers, inserts, bearings, dowels, collars, shafts, LM bushings, GT2
        pulleys and belts, NEMA motors, V-Slot extrusion and T-nuts, magnets, O-rings), generated from published
        tables: every dimension names its standard and table, or the maker's datasheet. Threads are cosmetic.
        action="search": query such as "m5 socket 12", "608", "lm8uu", "nema 17", "o-ring 010" -> candidates with
        spec and designation (local tables; nothing is sent anywhere). "families": every family, its sizes and
        options. "describe": spec={family, size, ...} -> designation, dimensions with sources, the mating cut, the
        material; step=True also builds it (real CAD, measured on the B-rep), gives its mass with the evidence and
        writes a STEP. "din": query "DIN 912" -> what it is ordered as today.
        On a Python design (project): "snap" (at) -> what is there: a hole (snapped to its axis and opening) or a flat
        face, and the host's thickness. "place" (spec, at, optional normal, depth, qty, cut) -> one action: snaps to
        the hole or face, cuts the matching clearance hole and counterbore, insert pocket, bearing seat, nut trap or
        motor mount into the host as a feature of the source (a new revision), records the part as purchased with
        its designation (in assembly() when the design has one), picks a screw's stock length from the host's
        thickness when none is given, and checks the fit: interference on the B-rep and the clearance per side from
        the tables (computed). "list", "fit", "remove" (part_id like "std_1")."""
        st = studio()
        def go():
            from . import catalog, placement
            a = (action or "search").strip().lower()
            if a == "search":
                return {"results": catalog.search(query), "note": "Local tables only; nothing was sent anywhere."}
            if a == "families":
                return {"families": catalog.families()}
            if a == "din":
                return catalog.din(query)
            if a == "describe":
                if not spec:
                    raise StudioError("describe needs spec={family, size, ...} (search finds one).")
                if not step:
                    return catalog.describe(spec)
                out_dir = st.root / ".catalog" / "step"
                out_dir.mkdir(parents=True, exist_ok=True)
                it = catalog.resolve(spec)
                import hashlib
                name = hashlib.sha256(json.dumps(it, sort_keys=True).encode()).hexdigest()[:12]
                return catalog.part_info(st, it, step_path=str(out_dir / f"{it['family']}-{name}.step"))
            if not project:
                raise StudioError(f'action "{a}" works on a design: give project.')
            p = st.load(project)
            if a == "list":
                return {"placements": placement.list_parts(st, p)}
            if a == "fit":
                return placement.fit(st, p)
            if a == "snap":
                if at is None:
                    raise StudioError("snap needs at (a point on the part).")
                return placement.snap(st, p, at, normal)
            if a == "remove":
                return placement.remove(st, p, part_id, expect_head, origin="agent")
            if a == "place":
                if not spec or at is None:
                    raise StudioError("place needs spec={family, size, ...} and at (a point on a hole or a flat face).")
                return placement.place(st, p, spec, at, normal, depth, qty, cut, snap, None, expect_head, origin="agent")
            raise StudioError(f"Unknown action “{action}”.", "search, families, describe, din, snap, place, list, fit, remove.")
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def bom(project: str, action: str = "list", format: str = "json", designation: str = "", supplier: str = "",
                  part_number: str = "", url: str = "", note: str = "", query: str = "", confirm: bool = False,
                  from_person: bool = False) -> dict:
        """The parts list a buyer orders from: purchased items grouped by standard designation (e.g. "ISO 4762
        M5×12 A2-70") with quantity, material and mass (the maker's catalogue value, else the modelled volume on the
        B-rep times the sourced density, else none), the made parts with their mass (mass_properties), and supplier
        numbers. action="list": format json (default), csv or pdf (a page for the drawing set; returns the path).
        Supplier numbers are taken only from the person or from a page at a link the person gave:
        action="add_supplier" (designation, supplier, part_number, and url: the page the person linked, read with
        fetch_link; or from_person=True when the person typed the number to you) or "remove_supplier"; never make
        one up or look one up unasked. action="catalogue": the optional catalogue
        service (Settings, off by default) - its state, and with query what would be sent and to whom; it searches
        only with confirm=True after the person agreed. No provider ships, so the state says "no provider configured"."""
        st = studio()
        def go():
            from . import bom as bm
            p = st.load(project)
            a = (action or "list").strip().lower()
            if a == "add_supplier":
                return bm.add_supplier(st, p, designation, supplier, part_number, url, note,
                                       by="person" if from_person else "agent", relayed=from_person)
            if a == "remove_supplier":
                return bm.remove_supplier(st, p, designation, supplier, part_number)
            if a == "catalogue":
                return bm.catalogue_search(st.cfg, query, confirm) if query else bm.catalogue_status(st.cfg)
            if a != "list":
                raise StudioError(f"Unknown action “{action}”.", "list, add_supplier, remove_supplier, catalogue.")
            b = bm.build(st, p)
            fmt = (format or "json").lower()
            from . import outputs                     # the parts list as files in the outputs folder, every format
            extra = {"csv": bm.csv_text(b)}
            if fmt == "pdf":
                pdf = bm.pdf(st, p, b)
                extra["pdf"] = str(pdf)
            doc = outputs.attach(st, project, "bom", dict(b), extra=extra)["document"]
            if fmt == "csv":
                f = bm.write_csv(st, p, b)
                return {"csv": (doc.get("csv") if isinstance(doc, dict) else None) or str(f),
                        "text": f.read_text(encoding="utf-8"), "totals": b["totals"], "document": doc}
            if fmt == "pdf":
                return {"pdf": (doc.get("pdf") if isinstance(doc, dict) else None) or str(pdf), "totals": b["totals"],
                        "document": doc}
            return {**b, "document": doc}
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def board_import(file: str, project: str = "", name: str = "", step: str = "",
                           heights: dict[str, float] | None = None, connectors: dict | None = None,
                           faces: dict | None = None, starting_point: bool = False, regenerate: bool = False,
                           use_kicad_step: bool | None = None, lid_screw: float = 3.0, purpose: str | None = None,
                           expect_head: int | None = None) -> dict:
        """Bring a circuit board in and get what an enclosure for it must respect; you design the enclosure.
        file: a KiCad .kicad_pcb (read by Form Studio's own parser; its .kicad_pro and .kicad_sch are copied with it)
        or an IDF 3.0 .emn (with its .emp). Returns, in the board frame (mm, origin at the outline's centre, z up from
        the board's underside): the board model; "facts" (mounting holes with their screw, insert pocket and
        clearance hole, plug envelopes per connector and the wall it mates through, keep-outs, courtyards and
        heights); "faces" (every part the person sees, presses or plugs in: buttons, LEDs, IR emitters and
        receivers, light sensors, displays, knobs, terminals and connectors from above, sound and air vents, radio
        antennas to keep metal away from, batteries reached with the lid off), each with where it looks; "contract"
        (what board_check measures on your solids: the board clear, the support under each hole, each plug envelope
        clear, each face reached); and "skeleton": a design source with BOARD, FIT (the contract's words, yours to
        change), openings() and extent() (data for your own cuts), board_layout() and std_parts() (inserts from the
        tables), and no geometry. No design and no shell are made: design the enclosure for the request yourself
        (where and how it is mounted: handheld, wall, DIN rail, windshield, desk; how it opens; its style) with
        create_design(source=skeleton + your features); the board comes into that design by the BOARD in its code,
        is drawn inside it (following the part board_layout() names, assembled and exploded) and is not printed.
        Then board_check(project, what="fit") is the gate: fix every FAIL.
        With project: the board replaces that design's board; the design's code is never changed; "changes" and
        "moved" say what moved (which opening, standoff or face, by how much) and board_constant_edit is the
        edit_design op that puts the new board into its BOARD. starting_point=True (regenerate=True is the same):
        Form Studio's generic enclosure (a rounded box and lid, labelled generic) as a new design, or written over
        the project's code; never for a real request unless the person asks for it.
        Heights are never guessed: step= a board STEP KiCad exported, or KiCad's own export when it is installed
        (use_kicad_step: default on when KiCad is installed; False skips it), or heights={"C1": 10.5} from the
        person; parts without one are "not checked". connectors={"J2": {"side": "+x", "plug": [w, h]}} overrides a
        mating side (-x, +x, -y, +y, up) or gives a plug's size. faces={"D3": {"looks": "+y"}} says where a part the
        person sees looks out ("up", a side, or "none"); {"U4": {"kind": "led"}} marks a part the names do not."""
        st = studio()
        def go():
            from .board import api
            return api.import_board(st, file, project=project or None, name=name, step=step or None, heights=heights,
                                    connectors=connectors, faces=faces, starting_point=starting_point,
                                    regenerate=regenerate, expect_head=expect_head, lid_screw=lid_screw,
                                    purpose=purpose, use_kicad_step=use_kicad_step)
        return await _run(go)

    @mcp.tool(annotations=RO)
    async def board_check(project: str, what: str = "all", fabs: list[str] | None = None, kicad: bool = True) -> dict:
        """Check a design's board and its enclosure. what="fit": the board as it is now against the head revision's
        enclosure, whoever wrote it, measured on the solids put together by its assembly() (computed) and held to its
        fit contract (FIT in the skeleton): board to wall gap, what holds the board (a standoff under each mounting
        hole, pins, slots or a ledge), each connector's plug envelope swept out through its wall, every part the
        person uses reached (an opening over it or a window in line with it; a button through a hole or a post within
        reach), every part of known height against the enclosure, a screwdriver's way to each board screw.
        "misfits" lists what fails with, when the board moved since the design's BOARD, which and by how much. what="board": KiCad's own DRC and ERC through the
        person's kicad-cli (KiCad's report, read as it is; when KiCad is not installed this says so and gives the
        install route, and nothing is run in its place), and the board's track width, spacing, drills, annular
        rings, size and thickness against the published limits of fabs (jlcpcb, pcbway, oshpark; each limit quoted
        with its page and the date it was read). what="all": both. No findings is not a manufacturability approval."""
        st = studio()
        def go():
            from .board import api
            p = st.load(project)
            w = (what or "all").lower()
            if w not in ("all", "fit", "board"):
                raise StudioError(f"Unknown what “{what}”.", "all, fit or board.")
            out = {}
            if w in ("all", "fit"):
                out["fit"] = api.fit(st, p)
            if w in ("all", "board"):
                out["board"] = api.checks(st, p, fabs, kicad)
            return out
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def board_fab(project: str, kinds: list[str] | None = None, schematic: str = "",
                        options: dict | None = None) -> dict:
        """Fab files for a design's board through the person's KiCad (kicad-cli): kinds from gerbers, drill, pos
        (pick-and-place), bom (from the board's schematic) and step (the board STEP); default all. Written
        under <project>/board/fab/<board hash>/; nothing is uploaded or sent to a fab. schematic: the board's
        .kicad_sch when it was not beside the board at board_import (kept with the board from then on). Without KiCad
        only "step" is made, from Form Studio's plain board model (slab and part boxes), and said so; the rest name
        the install route. options={"gerbers": {"layers": ["F.Cu", "B.Cu", "Edge.Cuts"], "precision": 6, "no_x2",
        "no_netlist", "subtract_soldermask", "disable_aperture_macros", "use_drill_file_origin",
        "include_border_title", "no_protel_ext", "exclude_refdes", "exclude_value"}, "drill": {"format":
        excellon|gerber, "units": mm|in, "zeros": decimal|suppressleading|suppresstrailing|keep, "oval": route|alternate,
        "origin": absolute|plot, "mirror_y", "min_header", "separate_th", "map" (true|false), "map_format":
        pdf|gerberx2|ps|dxf|svg, "gerber_precision": 5|6}, "pos": {"side": front|back|both, "format": csv|ascii|gerber,
        "units": mm|in, "bottom_negate_x", "use_drill_file_origin", "smd_only", "exclude_th", "exclude_dnp"}} pass
        straight to kicad-cli's own flags (the switches take true or false); defaults: drill excellon with a PDF map,
        pos CSV in mm for both sides. An option, a value or a kind kicad-cli does not take is refused and named.
        "delivered": the files made, and the Gerbers with the drill files as one zip for a fab, in the design's
        outputs folder (outputs/board/), the paths to name in the reply."""
        st = studio()
        from .board import kicad_cli
        kicad_cli.check_options(options)
        def go():
            from .board import api
            res = api.fab_files(st, st.load(project), kinds, schematic=schematic or None, options=options)
            return _deliver_result(st, project, "board", res, source="board_fab")
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def board_schematic(action: str = "read", project: str = "", file: str = "", ops: list[dict] | None = None,
                              libraries: list[str] | None = None, query: str = "", out: str = "",
                              size: list[float] | None = None, overwrite: bool = False, kicad: bool = True) -> dict:
        """A KiCad schematic (.kicad_sch), read and written by Form Studio's own code. project: a design with a board
        (its copy of the schematic; a change keeps the previous version in board/history/). file: a schematic on its
        own (an existing file is never written over: an edit goes to out=, default <name>-edited.kicad_sch; a path
        that does not exist yet starts a new schematic). action:
        "read": symbols, nets and sub-sheets. "netlist": every net with its pins (reference, pin, pin type) and
        every part with value and footprint; this sheet only (sub-sheets are listed, not opened).
        "erc": Form Studio's own electrical checks, a subset and labelled so (pins not connected, power inputs no
        power output or PWR_FLAG drives, inputs nothing drives, outputs that fight, dangling labels, missing or
        duplicate references), then KiCad's own ERC when kicad-cli is installed, reported as KiCad's; without KiCad
        the result says it did not run. "symbols": query= finds symbols in the KiCad libraries on this computer
        (libraries=[...] adds .kicad_sym files or folders); an exact "Lib:Name" also returns its pins.
        "edit": ops, in order, all or nothing: {"op": "place", "lib_id": "Device:R", "at": [x, y], "ref"?, "value"?,
        "footprint"?, "rot"?: 0|90|180|270, "mirror"?: "x"|"y", "unit"?}; {"op": "net", "name": "VBUS", "pins":
        ["R1.1", "J1.2"], "kind"?: "local"|"global"} (a label on each pin: the usual way to join pins);
        {"op": "connect", "from": "R1.2", "to": "C1.1"} (a wire, refused when it would run over another pin);
        {"op": "wire", "points": [[x, y], ...]}; {"op": "label", "name", "at" | "pin", "kind"?}; {"op": "power",
        "lib_id": "power:GND", "pin": "C1.2"}; {"op": "junction", "at"}; {"op": "no_connect", "pin"}; {"op": "set",
        "ref", "name", "value"} (a field, e.g. Footprint); {"op": "remove", "ref"}; {"op": "annotate"} (R? becomes
        R1). Returns what was done and the ERC subset of the result. "to_board" (file= only): a new .kicad_pcb of
        size=[w, d] with each part's footprint from the KiCad footprint libraries on this computer and its pads on
        their nets; a part whose footprint is not found is listed, never substituted. Mounting holes (MountingHole:...
        footprints) go to the board's corners, where the enclosure's standoffs and lid screws meet them; add four for a
        board that goes in an enclosure. Then board_place, board_route."""
        st = studio()
        def go():
            from .board import k2
            return k2.schematic(st, action, project=project or None, file=file or None, ops=ops, libraries=libraries,
                                query=query, out=out or None, size=size, overwrite=overwrite, kicad=kicad)
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def board_place(project: str = "", file: str = "", out: str = "", fixed: dict[str, str] | None = None,
                          keepouts: list[dict] | None = None, max_height: float | None = None, rotate: bool = True,
                          only: list[str] | None = None, check_only: bool = False, overwrite: bool = False,
                          gap: float | None = None) -> dict:
        """Place a board's parts against its enclosure (force-directed, then every constraint made exact). project: a
        design with a KiCad board; the constraints come from its enclosure: a connector that mates through a wall
        stays on its opening, the standoff and screw head at each mounting hole are keep-outs, a part must fit under
        the lid (less under the lid's lip) and under the board down to the floor, the board's own keep-out areas
        that forbid footprints, the outline, and a gap between courtyards. file: a .kicad_pcb on its own (the result
        goes to out=, default <name>-placed.kicad_pcb; give max_height for the room over the board). fixed={"U1":
        "why"} holds parts; keepouts=[{"polygon": [[x, y], ...] | "circle": [[x, y], r], "side": top|bottom|both,
        "why"}] in the board file's mm (any other key, or a side that is not one of those, is refused and named);
        only=[refs] moves just those; rotate=False keeps rotations; gap= the room between two courtyards on one side
        in mm (default 0.25, assumed: KiCad's courtyards carry the assembly margin). A ref in fixed or only that the
        board does not have is refused and named.
        check_only=True measures the placement as it is and changes nothing. Returns what moved, the wire length
        before and after (half-perimeter estimate), the constraints with where each came from, and the check of the
        result: computed on courtyard rectangles in the plane, not a 3D fit. On a design the enclosure's code is never
        rewritten: "enclosure" has the fit measured again on the solids, "misfits" and "moved" (which opening,
        standoff or face moved by how much) and board_constant_edit (the edit_design op for its BOARD). A part with no legal position stays where it was and is listed; a part without a height is "not
        checked" against the lid. Tracks of nets whose parts moved are removed (they no longer reach) and counted."""
        st = studio()
        def go():
            from .board import k2
            return k2.place(st, project=project or None, file=file or None, out=out or None, fixed=fixed, keepouts=keepouts,
                            max_height=max_height, rotate=rotate, only=only, check_only=check_only, overwrite=overwrite,
                            gap=gap)
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def board_route(project: str = "", file: str = "", out: str = "", engine: str = "form",
                          nets: list[str] | None = None, skip: list[str] | None = None, layers: list[str] | None = None,
                          pitch: float | None = None, strategy: str = "auto", algorithm: str = "auto",
                          keep_existing: bool = True, vias: bool = True, smooth: bool = True, passes: int = 20,
                          time_limit: float = 120.0, kicad: bool = True, overwrite: bool = False,
                          net_classes: dict | None = None, fab: str = "", currents: dict[str, float] | None = None) -> dict:
        """Route a KiCad board: real segments and vias written into the .kicad_pcb. project: a design's board (the
        previous version is kept in board/history/). file: a .kicad_pcb on its own (the result goes to out=, default
        <name>-routed.kicad_pcb; the file given is never changed). engine="form": Form Studio's own router: a grid
        maze router (A*, or Lee's wavefront on a small grid; algorithm=auto|astar|lee) on F.Cu and B.Cu with vias,
        rip-up and reroute, then PathFinder negotiated congestion for what is left (strategy=auto|ripup|negotiated),
        then a pull-tight pass to straight and 45 degree segments. Width, clearance and via size come from the net
        classes in the .kicad_pro beside the board; without one, KiCad's defaults are used and marked assumed.
        nets=/skip= choose nets (a net the board does not have is refused and named; "VBUS" finds the schematic's
        "/VBUS"); layers=["F.Cu"] routes one side (a name that is not one of the board's copper layers is refused);
        keep_existing=False removes the tracks first;
        pitch= sets the grid (default: chosen from the rules). engine="freerouting": the person's own Freerouting (a
        separate GPL program, off until they install it and switch it on): Form Studio writes a Specctra .dsn, runs
        it, reads the .ses; when it is not there the result says so and nothing is routed. Every result is read back
        from the written file and checked: "check" is Form Studio's own geometric check (clearances in closed form,
        board edge, keep-outs, holes, connections not made; labelled, with what it does not look at), and
        "kicad_drc" is KiCad's DRC when kicad-cli is installed, otherwise it says it did not run. A net that could
        not be finished is in "unrouted" with the reason and the pads left out; it is never dropped. Zone fills are
        not seen: fill the zones again in KiCad. Never report a routed board as clean without saying who checked.
        net_classes={"Power": {"track_width": 0.8, "clearance": 0.2, "via_diameter": 0.8, "via_drill": 0.4,
        "nets": ["VBUS", "+5V", "GND"]}, "Default": {"track_width": 0.25}} writes net classes into the board's
        .kicad_pro (router and KiCad's DRC both use them): give power and ground nets wider tracks. A class takes only
        track_width, clearance, via_diameter, via_drill (mm, more than zero) and nets (names or KiCad wildcards); any
        other key is refused and named. A class net the board names hierarchically ("VBUS" for "/VBUS") is written as
        the board's name; one that matches no net is returned in "unmatched_nets" and named in the headline.
        Without net classes and without a .kicad_pro the headline says every net was routed at KiCad's assumed
        Default (0.2 mm). currents={"VBUS": 2.0} (amps): each net's track at least the IPC-2221 external-layer width
        (assumed 10 °C rise, 1 oz copper; "currents" in the result), in a class of its own when its class is
        narrower. fab="jlcpcb" (pcbway, oshpark) raises every class to that fab's minimum track, clearance and via
        drill and its recommended via ring, for the fab's process at the board's copper layer count; every change is
        listed in "raised" with the fab's quoted rule."""
        st = studio()
        def go():
            from .board import k2
            return k2.route(st, project=project or None, file=file or None, out=out or None, engine=engine, nets=nets,
                            skip=skip, layers=layers, pitch=pitch, strategy=strategy, algorithm=algorithm,
                            keep_existing=keep_existing, vias=vias, smooth=smooth, passes=passes, time_limit=time_limit,
                            kicad=kicad, overwrite=overwrite, net_classes=net_classes, fab=fab, currents=currents)
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def remove_feature(project: str, feature_id: str = "", expect_head: int | None = None,
                             feature: str = "") -> dict:
        """Remove a feature as a new revision: a standard feature added with add_feature ("boss_1", "hook_1"), or any
        feature of a FeatureDesign (its method goes; the features before it load from their checkpoints).
        feature: the same as feature_id (the name the other feature tools use)."""
        st = studio()
        if feature and feature_id and feature != feature_id:
            raise ToolError(f"feature “{feature}” and feature_id “{feature_id}” name different features. "
                            "Hint: give one of them.")
        feature_id = feature_id or feature
        if not feature_id:
            raise ToolError("Name the feature to remove. Hint: remove_feature(project, feature=\"slot\"); "
                            "get_project lists the features.")
        def go():
            from . import feature_helpers as fh
            return fh.remove(st, st.load(project), feature_id, expect_head, origin="agent")
        return await _run(go)

    @mcp.tool(annotations=RO)
    async def compare_printers(project: str, limit: int = 8, printers: list[str] | None = None) -> dict:
        """Slice the head revision's exported model for real on every printer set up in every installed slicer (the
        selected printers first, up to limit; or only the printer ids given, from list_printers) and return each one's
        simulated print time, filament grams and cost from the user's prices, with the fastest, least filament and
        cheapest. A printer whose bed is too small is reported without slicing; a failed slice says why. Each slice is a
        simulation, not a print. Slices are cached per model and presets."""
        st = studio()
        def go():
            from . import slicecompare
            return slicecompare.compare(st, st.load(project), limit, printers)
        return await _run(go)

    @mcp.tool(annotations=RO)
    async def make_lighter(project: str, builds: int = 4, require: list[str] | None = None, study: str = "") -> dict:
        """Make it lighter: search changes that reduce mass while every check that passes now still passes. Tries the
        design's wall, thickness and lightening-pocket parameters (never interface parameters; a candidate that moves an
        interface dimension is dropped), building a ladder of values in the kernel, then takes the lightest few (builds)
        through the real checks and slicer. Also slices lower infill and one wall fewer over the slicer's process. Returns
        the baseline and candidates (id, changes and/or settings, computed mass_g, slicer slice_g, every check before and
        after) and what was rejected and why. Nothing is committed: keep one with apply_lighter.
        require: strength constraints a lighter design must still meet, e.g. ["fea.safety_factor >= 2"], read from the
        design's static strength_study (study="<id>" when it has several): the study is solved on each geometry
        candidate that kept its checks, and one that fails is rejected with its numbers. With a strength requirement
        the print-setting candidates (less infill, fewer walls) are not offered: the study is of a solid part."""
        st = studio()
        def go():
            from . import lighten
            return lighten.search(st, st.load(project), builds=builds, require=require, study=study)
        act(project, "search", "Searching for a lighter design that keeps every check passing")
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def apply_lighter(project: str, changes: dict[str, float] | None = None, settings: dict[str, float] | None = None,
                            expect_head: int | None = None) -> dict:
        """Keep a make_lighter candidate: changes (parameter values) are committed as a new revision; settings
        ({"infill": percent, "walls": count}) become this design's print settings over the slicer's process. Pass the
        candidate's own changes and settings exactly. Then run_pipeline."""
        st = studio()
        def go():
            from . import lighten
            return lighten.apply_values(st, st.load(project), changes, settings, expect_head, origin="agent")
        out = await _run(go)
        if changes:
            act(project, "commit", f"r{out['head']:02d}: lighter")
        return out

    @mcp.tool(annotations=RO)
    async def replace_part_guide() -> dict:
        """Guide a replacement part from a photo. How to design a replacement for a broken part from the person's photo: find the scale from a reference
        object in the photo and estimate sizes (assumed), ask_measurement for each fit-critical size (at most three),
        then create_design with the measured values and strengthen where it broke. In Form Studio this flow starts from
        Home › Replace a broken part."""
        from . import replace
        return replace.guide()

    @mcp.tool(annotations=RO)
    async def turntable(project: str, fmt: str = "webp", frames: int = 36, elevation: float = 24) -> list:
        """Render a turntable of the head revision from the kernel's mesh. fmt: webp or gif (one animated file), png (a
        numbered PNG sequence, zipped), mp4 (H.264; needs ffmpeg installed, refused with the reason otherwise). Returns a
        still and the file path, and the copy delivered to the design's outputs folder (outputs/images/)."""
        st = studio()
        def go():
            from . import animate as anim
            from . import outputs
            info = anim.export(st, st.load(project), fmt, frames, elevation)
            d = _deliver(st, project, f"turntable_{info['fmt']}", None, {f".{Path(info['file']).name.split('.', 1)[-1]}": info["file"]},
                         subdir="images", source="turntable")
            return info, outputs.delivered_line(d)
        info, line = await _run(go)
        return [Image(path=info["still"]), f"turntable ({info['fmt']}): {info['file']} ({info['frames']} frames, "
                f"{info['seconds']} s at {info['fps']} fps, {info['bytes'] // 1024} kB). {line}"]

    @mcp.tool(annotations=RW)
    async def remove_text(project: str, mark_id: str, expect_head: int | None = None) -> dict:
        """Remove lettering added with add_text (mark_id like "text_1"; get_design_source shows the block). A new revision."""
        st = studio()
        def go():
            from . import engrave
            return engrave.remove(st, st.load(project), mark_id, expect_head, origin="agent")
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def assembly_instructions(project: str, rev: int | None = None) -> dict:
        """Write assembly instructions. Assembly instructions as a PDF from the design's assembly declaration: a parts page with computed volumes, then
        one page per part going on (in the declaration's parent order, at its explode offset, with arrows; after
        assembly_sequence, in the computed order with each arrow along the proved insertion direction). Step text is
        the part's note, or what the declaration says. Returns the PDF path, page images and the steps. A design without
        an assembly() has none. "delivered": the PDF in the design's outputs folder (the head's only), the path to
        name in the reply."""
        st = studio()
        def go():
            from . import instructions
            p = st.load(project)
            out = instructions.build(st, p, rev)
            d = Path(out["pdf_path"]).parent
            res = {**out, "page_images": [str(d / x) for x in out["pages"]]}
            return _deliver_result(st, project, "assembly_instructions", res)
        return await _run(go)

    # -- engineering drawings, PMI and drawing checks (form/drawing) ------------------------------------------
    @mcp.tool(annotations=RW)
    async def drawing(project: str, sheet: str | None = None, projection: str | None = None, rev: int | None = None,
                      spec: dict | None = None, prove: bool = True, kind: str = "part", dwg: bool = False) -> dict:
        """Make the engineering drawing. A shop drawing made from the solid: views by OCCT hidden-line removal (first or third angle, a
        section through the bores, a detail of small features, an isometric), the largest ISO scale that fits the sheet
        (A4-A0, ANSI A-E), dimensions measured on the B-rep and placed without overlaps, an ISO 7200 title block. Each
        size parameter is bound to the dimension it is (proved by a nudged rebuild when prove=True); the report says
        "N of N size parameters dimensioned, 0 twice", what each unshown parameter drives, and each dimension's param
        (change it with commit_change). spec adds what the person states (stored with the design): {"datums": [{"letter":
        "A", "at": selector}], "gdt": [{"type": "flatness"|"position"|..., "value": mm, "datums": [...] (in frame order; "AM", "AL" carry
        a material modifier), "diameter": true (a cylindrical zone), "modifier": "M"|"L", "at": selector}],
        "fits": [{"class": "H7", "at": selector}], "surface": [{"ra": 1.6, "process": "removal"|"no_removal"|"any",
        "lay": "=", "at": selector}], "tolerances": [{"param": key | "dim": dimension id, "tol": ±t | [lower,
        upper]}] (one size's own tolerance, mm), "general": "f"|"m"|"c"|"v" (ISO 2768; written only when stated),
        "geometric": "H"|"K"|"L", "holes": "baseline"|"chain", "notes": [...], "sheet", "projection", "scale": "1:2"
        (an ISO 5455 scale, else the largest that fits), "units": "mm"|"inch", "standard": "iso"|"asme" (asme: third
        angle and ANSI B unless stated, the Y14.5 note), "section": false (no section), "placement"}; each entry may
        carry "id". A declaration of the same thing (a datum letter; a frame of the same type, a fit, a surface or a
        tolerance on the same face or size; the same id) replaces the earlier one. Unknown keys are refused by name.
        selector: {"feature": id, "normal": [x,y,z]}, {"feature": id,
        "cylinder": true, "d": mm}, {"param": key} or {"face": i}. sheet and projection: an argument wins; left
        out, the spec's, then A3 and first angle. A tapped hole (a hole feature with standard tapped) is written
        as its thread with the drill and depth ("M3, drill Ø2.5 depth 6"), not as a bare Ø. GD&T is drawn only where declared. Returns the PDF,
        SVG, DXF, PNG previews (paper and night) and the sheet scene (JSON) paths, and the report; report.dropped lists
        the dimensions left out when the sheet crowds (the scale never goes more than one ISO step below the one the
        views fit at). kind="assembly" (a design with several parts): sheet 1 with views, a section (shafts, pins,
        keys and bolts cut lengthwise drawn whole, ISO 128-50), item balloons whose leaders never cross (ISO 6433),
        the parts list (ISO 7573: item, qty, the assembly()'s part name, material, bought-part designation such as
        6201-2Z ISO 15 or ISO 8734 5×20) and only overall and interface sizes; sheet 1 goes up to two sheet sizes
        when the parts list would push the views below the scale that suits the assembly (report.sheet_note); then
        one dimensioned sheet per made item (its parameters bound by the faces their features made), none for bought
        parts; kind="assembly_only": sheet 1 alone; for these, spec takes only sheet and projection (other keys are
        refused: an assembly sheet carries no GD&T). Freeform parts are projected on their mesh (seconds, not
        minutes). Returns SVG, PDF and PNG per sheet, one PDF of every sheet, the BOM and the report (balloons,
        sheets with scale and dropped). dwg=True (kind="part") also converts the DXF to DWG with LibreDWG's dxf2dwg when
        it is installed on this machine (a separate GPL program, never bundled); without it the result's dwg says
        written: false, why and what to install, and the DXF stands. A DXF is never renamed to DWG. "delivered": the
        sheets in the design's outputs folder (outputs/drawing/), the paths to name."""
        st = studio()
        def go():
            from . import drawing as D
            p = st.load(project)
            try:
                if kind not in ("part", "assembly", "assembly_only"):
                    raise D.DrawingError("kind must be part, assembly or assembly_only")
                for k, arg in (("sheet", sheet), ("projection", projection)):
                    if arg is not None and (spec or {}).get(k) not in (None, arg):
                        raise D.DrawingError(f"{k} is given twice and they differ: {arg!r} and spec {k} "
                                             f"{spec[k]!r}", f"Give {k} once.")
                if kind in ("assembly", "assembly_only"):
                    if spec:
                        bad = [k for k in spec if k not in D.ASSEMBLY_SPEC_KEYS]
                        if bad:
                            raise D.DrawingError(f"an assembly drawing does not use spec {', '.join(map(repr, bad))}; "
                                                 "nothing was drawn.", "For an assembly, spec takes sheet and "
                                                 "projection; GD&T, fits and tolerances go on kind=\"part\".")
                        D.set_spec(st, p["id"], spec)
                    return D.build_assembly(st, p, rev, sheet=sheet, projection=projection, parts=kind == "assembly")
                if spec:
                    D.set_spec(st, p["id"], spec)
                res = D.build(st, p, rev, sheet=sheet, projection=projection, prove=prove)
                if dwg:
                    from . import dwg as dwg_mod
                    res = {**res, "dwg": dwg_mod.convert(res["paths"].get("dxf") or "")}
                return res
            except D.DrawingError as e:
                raise StudioError(str(e), e.hint)
        out = await _run(go)
        out = dict(out)                               # the cached result is not changed in place
        await _run(lambda: _deliver_result(st, project, "drawing" if kind == "part" else "drawing_assembly", out,
                                           source=f"drawing ({kind})"))   # the sheets in outputs/drawing/
        sheet = (out.get("report") or {}).get("sheet") or sheet or ""
        if kind == "part":
            act(project, "make", f"Drawing, {sheet}: {out['report']['completeness']['text']}", None)
        else:
            act(project, "make", f"Assembly drawing, {sheet}: {len(out['report']['sheets'])} sheets, "
                                 f"{len(out['bom'])} items", None)
        return out

    @mcp.tool(annotations=RW)
    async def export_pmi(project: str, rev: int | None = None) -> dict:
        """Export STEP AP242 with PMI. The solid as STEP AP242 with semantic PMI attached to its faces: every dimension of the drawing with its
        tolerance (fits as limits), the datums and the geometric tolerances (each frame's datums in order, with their
        M/L modifiers), written through OCCT's XCAF document. The file is read back and each annotation compared
        with what was written (PASS/FAIL per row, on the same faces). omitted lists the drawing's sizes the file does
        not carry (overall extents, hole pitches) and why; drawing_dimensions is how many the drawing has.
        "delivered": the STEP in the design's outputs folder (the head's only), the path to name in the reply."""
        st = studio()
        def go():
            from . import drawing as D
            try:
                p = st.load(project)
                res = D.export_pmi(st, p, rev)
            except D.DrawingError as e:
                raise StudioError(str(e), e.hint)
            return _deliver_result(st, project, "pmi", res, rev=st.rev(p, rev)["n"], source="export_pmi (AP242)")
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def check_drawing(project: str, source: str, rows: list[dict] | None = None, rev: int | None = None) -> dict:
        """Check a drawing against the part. One row per dimension on a person's drawing (PDF, DXF or image): expected value and
        tolerance, the size measured on the B-rep, PASS, FAIL or UNSURE, a crop of the sheet where it is printed and a
        render with the measured feature lit. A PDF text layer and DXF dimensions are read exactly; for an image or a
        scan, read it with drawing_views and read_document(region=...) and pass rows=[{"text": "Ø8 H7", "box": [x0, y0, x1, y1] (page fractions from
        the top left), "page": 1, "unsure": false}]. Mark a row unsure whenever you are not certain of a digit; never
        guess. The verdict is computed here (ISO 286 classes, written limits, or the sheet's ISO 2768 class).
        "document": the check as JSON and Markdown in the design's outputs folder (for the head)."""
        st = studio()
        def go():
            from .drawing import check
            try:
                res = check.run(st, st.load(project), source, rows, rev)
            except (FileNotFoundError, ValueError, RuntimeError) as e:
                raise StudioError(str(e), "Give a local PDF, DXF, PNG, JPEG or WebP (fetch_link downloads one).")
            return _doc(st, project, "drawing_check", res, source="check_drawing")
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def drawing_to_cad(source: str, name: str | None = None, create: bool = True, page: int = 1) -> dict:
        """Turn a 2D engineering drawing (multi-view, dimensioned; PDF with a text layer, DXF or SVG) into an editable
        design: the views and the projection (first or third angle) are found, the dimensions read (vector text, no
        OCR), the features recognised (extrusions, holes, counterbores, slots, fillets, chamfers, revolves) and
        written as a FeatureDesign with every size a parameter: "specified" when it is a dimension on the drawing,
        "assumed" when measured off the lines or inferred (each parameter says which). The design (purpose "model")
        is then built, projected again by the drawing generator and compared with the input: verification.overlap
        (share of line length matched within 0.1 mm, both ways) and verification.dimensions (every dimension read,
        judged against the rebuilt B-rep). Report those numbers as measured. status "ask": missing views, views
        that do not line up, a dimension no drawn length carries, a scale that disagrees: put the questions to the
        person (ask_user); nothing was made. status "raster": a picture of a drawing (or a PDF page without a text
        layer): nothing is built from pixels; it returns the views found on the sheet with tiles to read
        (drawing_views) and OCR candidates when that module is installed: read each view with read_document(region=...),
        write the design with create_design, then compare_drawing. status "unreadable": say the reason and the hint.
        create=False returns the source without making a design."""
        st = studio()
        def go():
            from .drawing import tocad
            return tocad.run(st, source, name, create=create, page=page)
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def checkout_revision(project: str, rev: int) -> dict:
        """Make an earlier revision the head again (nothing is deleted). Outputs for it are reused if still cached."""
        st = studio()
        await _run(lambda: st.checkout(st.load(project), rev))
        await _pipeline_after(st, project)
        return await _run(digest, st, project)

    @mcp.tool(annotations=RW)
    async def set_print_setup(project: str, orientation: str | None = None, fit_gap_min_mm: float | None = None,
                              fit_gap_max_mm: float | None = None, auto_slice: bool | None = None,
                              design_only: bool | None = None, material: str | None = None,
                              purpose: str | None = None, process: str | None = None,
                              print_overrides: dict | None = None, export_quality: str | None = None) -> dict:
        """Set the print setup. Print orientation (as_modelled, on_back, on_front, on_left, on_right, inverted, or a "down:x,y,z" id from
        suggest_orientation), the acceptable total fit gap
        window, and whether the pipeline slices automatically. The checks include an orientation comparison table.
        design_only=True: the design is not sliced (checks, exports and release still work; the release says it was
        not sliced). material: PLA, PETG, ABS, ASA, TPU, PA, PC, ... for the whole design ("" clears): the slice uses the
        printer's filament preset for it and the checks add notes for that material. Ask the user before changing either.
        purpose: "print" or "model" (just a 3D model, never sliced); process: for a model, how it will be made.
        print_overrides: {infill (percent), walls (count), layer (mm)} over the slicer's process preset, written into
        every slice and into the project open_in_slicer writes ({} clears; another key is refused). export_quality:
        the STL's chord tolerance preset (draft, standard or fine). With 3D printing off only purpose="model" and
        process are accepted."""
        st = studio()
        from .strict import strict_keys               # read before anything else, printing on or off
        strict_keys(print_overrides, Studio.OVERRIDE_KEYS, "set_print_setup print_overrides")
        if not _printing_on() and (any(v is not None for v in (orientation, fit_gap_min_mm, fit_gap_max_mm, auto_slice,
                                                                design_only, material, print_overrides, export_quality))
                                     or (purpose and purpose != "model")):
            raise ToolError(PRINTING_OFF)
        body: dict[str, Any] = {}
        if orientation is not None:
            body["orientation"] = orientation
        if fit_gap_min_mm is not None or fit_gap_max_mm is not None:
            cur = (await _run(st.load, project))["fit"]
            body["fit"] = {"gap_min": fit_gap_min_mm if fit_gap_min_mm is not None else cur["gap_min"],
                           "gap_max": fit_gap_max_mm if fit_gap_max_mm is not None else cur["gap_max"]}
        if auto_slice is not None:
            body["auto_slice"] = auto_slice
        if design_only is not None:
            body["design_only"] = design_only
        if material is not None:
            body["material"] = material
        if purpose is not None:
            body["purpose"] = purpose
        if process is not None:
            body["process"] = process
        if print_overrides is not None:
            body["print_overrides"] = print_overrides
        if export_quality is not None:
            body["export_quality"] = export_quality
        await _run(lambda: st.settings(st.load(project), body))
        await _pipeline_after(st, project)
        return await _run(digest, st, project)

    @mcp.tool(annotations=RO)
    async def explore_alternatives(project: str, axes: list[dict], weights: dict[str, float] | None = None) -> dict:
        """Build a small grid of real variants (1-2 parameters, up to 5 values each) and rank them.
        axes: [{"key": "depth", "values": [78, 85, 92]}]. weights over objectives: material, stability, fit, footprint.
        Nothing is saved; commit the one you choose."""
        st = studio()
        def go():
            p = st.load(project)
            try:
                res = advisor.alternatives(st, p, axes, weights or {})
            except (ValueError, KeyError) as e:
                raise StudioError(str(e))
            return res
        return await _run(go)

    @mcp.tool(annotations=RO)
    async def optimize(project: str, vary: list[dict], objective: dict[str, str], constraints: list[str] | None = None,
                       budget: int = 40, study: str = "", ctx: Context = None) -> dict:
        """Optimize a design. Goal seek: search parameter ranges for the best design that meets constraints. Every candidate is built by the kernel.
        vary: [{"key": "arm_t", "min": 4, "max": 20}] (1-4 parameters).
        objective: {"minimize": "solid_mass_g"} or {"maximize": "statics.safety_factor"}.
        constraints: ["statics.safety_factor >= 3", "overhang_mm2 <= 1", "derived.usable_depth >= 30", "fit_yield >= 0.9"].
        Metrics: volume_cm3, solid_mass_g, width, depth, height, overhang_mm2, contact_mm2, min_wall_mm, fit_yield,
        derived.<key>, statics.<key>. solid_mass_g is the volume times the density of the design's material
        (set_appearance; refused without one), named in result.mass. Nothing is saved: preview_change/render the best,
        then commit_change.
        A strength study as a constraint: "fea.safety_factor >= 2" (also fea.peak_von_mises_MPa, fea.max_displacement_mm)
        reads the design's static strength_study (study="<id>" when it has several). Each value is a full solve, so
        the search runs first and the study is then solved on its candidates, best first, within 8 solves and 300 s:
        "strength" in the result lists every candidate solved with its numbers and evidence, and only those count as
        feasible. Each solve has the study's own mesh.budget_s (45 s when the study sets none).
        fea.safety_factor is the lower value (stated error applied); not an objective."""
        st = studio()
        goals = [k for k in (objective or {}) if k in ("minimize", "maximize")]
        if len(objective or {}) != 1 or len(goals) != 1 or not isinstance(objective[goals[0]], str) or not objective[goals[0]]:
            raise ToolError("objective needs exactly one of minimize or maximize, naming a metric. "
                            "Hint: objective={\"minimize\": \"solid_mass_g\"} or {\"maximize\": \"statics.safety_factor\"}.")
        if not isinstance(vary, list) or not 1 <= len(vary) <= 4 or not all(isinstance(x, dict) and x.get("key") for x in vary):
            raise ToolError("vary needs 1 to 4 parameters, each with key, min and max. "
                            "Hint: vary=[{\"key\": \"wall\", \"min\": 1.6, \"max\": 4}]; get_project lists the keys.")
        def go():
            from . import optimize as opt
            p = st.load(project)
            try:
                return opt.run(st, p, vary, objective, constraints or [], budget, study=study)
            except (opt.OptimizeError, KeyError) as e:
                raise StudioError(str(e).strip("'"), "get_project lists this design's parameter keys and ranges.")
        act(project, "search", f"Searching: {next(iter(objective))} {next(iter(objective.values()))}"
            + (f" with {', '.join(constraints)}" if constraints else ""), ctx)
        res = await _run(go)
        if res.get("best"):
            act(project, "draft", f"Best of {res['evaluated']} builds", ctx, values=res["best"]["values"])
        return res

    @mcp.tool(annotations=RW)
    async def slice_test_piece(project: str) -> dict:
        """Cut a thin ring through the fit interface of this revision and slice it, so a cheap test print can check the fit
        before the whole part. A design that defines no test_piece gets a thin horizontal band of the part where its
        section has the most outline for its area (slots, clips, holes). Returns its STL path and simulated time and
        material; "delivered": the STL and G-code in the design's outputs folder."""
        _need_printing()
        st = studio()
        def go():
            p = st.load(project)
            info = st.side_slice(p, "test_piece")
            d = st.dir(p["id"]) / "artifacts" / "side" / info["key"]
            res = {"piece": info["piece"]["label"], "stl": str(d / info["stl"]), "gcode": str(d / info["gcode"]),
                   "time_min": round(info["time_s"] / 60) if info.get("time_s") is not None else None, "filament_g": info["filament_g"], "evidence": "simulated slice"}
            return _deliver(st, project, "test_piece", res, {".stl": res["stl"], ".gcode": res["gcode"]},
                            source="slice_test_piece (a simulated slice)")
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def record_physical_result(project: str, kind: str, result: str | None = None,
                                     widths: list[dict] | None = None, source: str = "part", note: str = "",
                                     test: str | None = None, values: list[float] | None = None,
                                     instrument: str = "", by: str = "") -> dict:
        """Record what the USER observed or measured on the real part, after a real print or a real machining run.
        Never call this with values the user did not report: every value here is kept with provenance "measured".
        kind="fit": result is too_tight | good | too_loose for this revision.
        kind="widths": measured pairs [{"nominal": mm, "measured": mm}] from a coupon (source="coupon") or this part
        (source="part"); they calibrate this printer profile for every future design.
        kind="machined": the posted CNC program was run on a machine; result is good | gouged | collision |
        left_material | scrapped. It belongs to that program (its file hashes); until one is recorded the program
        is labelled "simulated, not proven on a machine".
        kind="test": a result against the test plan (test_plan lists the ids): test=<id> with the readings
        values=[...] in the test's unit, or result="pass" | "fail" for a pass/fail test; instrument= what was used,
        by= who measured. It is judged against the plan's limits, and the results report shows it."""
        st = studio()
        if kind == "test":
            from . import reports

            def rec_test():
                return reports.record(st, project, test or "", values=values, result=result, instrument=instrument,
                                      by=by, note=note)
            rec = await _run(rec_test)
            return {"recorded": rec, "verdict": rec["test_record"]["verdict"],
                    "next": "results_report shows every result against the plan, with what is still open."}
        body = {"kind": kind, "note": note}
        if kind in ("fit", "machined"):
            body["result"] = result
        elif kind == "widths":
            body.update({"pairs": widths or [], "source": source})
        def go():
            p = st.load(project)
            try:
                rec = st.add_evidence(p, body)
            except ValueError as e:
                raise StudioError(str(e))
            return rec
        rec = await _run(go)
        jid = st.run(project)
        await _wait_job(st, jid, 30)
        return {"recorded": rec, "project": await _run(digest, st, project)}

    @mcp.tool(annotations=RO)
    async def request_release(project: str, open_browser: bool = False) -> dict:
        """Check whether the head revision can be released and hand the decision to the user.
        Agents cannot approve: approval happens in Form Studio, where the user reviews checks and acknowledges warnings."""
        st = studio()
        def go():
            p = st.load(project)
            st.request_release(p)                   # the release now waits on the person (the app's waiting ring)
            p = st.load(project)
            g, ap = st.gate(p), st.approval_state(p)
            return p, g, ap
        p, g, ap = await _run(go)
        act(project, "release", "Ready for your approval" if g["ready"] else "Not ready: " + "; ".join(g["reasons"])[:200], None)
        url = _bench(f"#p={project}&tab=release")
        if open_browser and url:
            webbrowser.open(url)
        out = {"revision": p["head"], "ready": g["ready"], "blocking": g["reasons"],
               "user_must_acknowledge": [f"{w['label']}: {w['value']}" for w in g["warnings"]],
               "evidence": g["evidence_level"].replace(" · ", "; "), "approval": ap}
        if url:
            out["approve_here"] = url
            out["tell_the_user"] = ("Open the bench link, review the checks and warnings, then press Approve. "
                                    "Form Studio writes a release folder with STEP, STL, 3MF, G-code, MANIFEST.json and REPORT.md.")
        else:
            out["tell_the_user"] = "Start the bench (`form serve`) to review and approve."
        return out

    @mcp.tool(annotations=RO)
    async def verify_release(project: str, release: str) -> dict:
        """Re-hash every file of a release against its manifest and say whether it still matches the head revision."""
        st = studio()
        return await _run(lambda: st.verify_release(st.load(project), release))

    OPEN = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False)

    @mcp.tool(annotations=OPEN)
    async def open_in(project: str, what: str = "3mf", app: str = "") -> dict:
        """Open a current output in the user's own software: what = step | stl | 3mf | gcode | folder.
        app overrides studio.toml [apps] (e.g. "BambuStudio"); app="freecad" finds FreeCAD. Uses the system's open command;
        nothing is uploaded."""
        st = studio()
        from .cad_bridges import open_output
        return await _run(open_output, st, project, what, app)

    @mcp.tool(annotations=OPEN)
    async def open_in_slicer(project: str, printer: str = "", open_app: bool = True, copies: int = 1,
                             settings: dict | None = None, ctx: Context = None) -> dict:
        """Open the design in the user's slicer, sliced with settings chosen for this part on this printer: orientation
        (the one set with print_orient or set_print_setup is kept; the orientation finder's first choice only when
        none was set), layer height, walls, top/bottom layers, infill and pattern, supports (only where overhangs need
        them), brim, seam, filament for the design's material and the speed profile (one of the printer's own process
        presets). Each decision has a one-line reason labelled "computed", "heuristic" or "specified".
        settings: what you decide yourself, written as given and checked in the file: {layer (mm), walls, top,
        bottom, infill (%), pattern (gyroid, grid, ...), support ("off", "normal", "tree"), brim (mm outside, 0 for
        none), seam ("back", "nearest", "aligned", "random"), load_bearing (true/false)}; an unknown key or value is
        refused. The design's print_overrides (set_print_setup, apply_lighter) are written too. A part is
        load-bearing (4 walls, 40% gyroid) only when given or computed (a load check, a strength study), never from
        its name; a given setting the printer's preset has no key for is listed in given_not_written.
        It starts from the slicer's own preset and overrides only those keys, slices for real (time and grams are the
        slicer's simulation), writes a project 3MF with the plate, the oriented part, the settings and the filament,
        checks the settings are in that file, and opens it in the slicer's app. printer: an id from list_printers
        (default: the design's printer). open_app=false writes the file without opening it. Nothing is printed or sent.
        Parts that do not fit one plate (several parts, or `copies` of the design) go onto as many plates as it takes on
        that printer's bed, never off it: Bambu Studio, OrcaSlicer and the Orca forks get one project with every plate,
        each sliced by the program (plates[]: time and grams per plate, read from its own slice_info); PrusaSlicer and
        its forks get one project per plate, each opened in its own window, plus one 3MF of all plates for PrusaSlicer
        2.9+. A part larger than the plate however it lies is left out and listed in too_big with what would fit it.
        "delivered": the project 3MF(s) in the design's outputs folder (outputs/slicer/)."""
        from . import slicer_open
        slicer_open.clean_settings(settings)          # read strictly before the printing gate (run reads it again)
        _need_printing()
        st = studio()
        act(project, "look", "Choosing print settings and opening the design in the slicer", ctx)
        def go():
            res = slicer_open.run(st, st.load(project), printer or None, open_app=open_app, copies=copies,
                                  settings=settings)
            files = list(res.get("files") or []) + list(res.get("all_plates_files") or [])
            return _deliver(st, project, "slicer", res, [f for f in files if isinstance(f, str)], subdir="slicer",
                            source=f"open_in_slicer ({res.get('slicer')})")
        return await _run(go)

    @mcp.tool(annotations=OPEN)
    async def open_bench(project: str | None = None, open_browser: bool = True) -> dict:
        """Open the bench web page. The bench is the local web page where the user inspects the 3D model, compares revisions and approves releases."""
        url = _bench(f"#p={project}" if project else "")
        if not url:
            raise ToolError("The bench is not running in this server (started with --no-bench, or no free port).")
        if open_browser:
            webbrowser.open(url)
        return {"url": url, "opened": open_browser}

    @mcp.tool(annotations=RO)
    async def brief_presets(preset: str = "") -> dict:
        """List brief presets. Intake guidance for common kinds of part (remote holder, desk accessory, organizer, bathroom mount, enclosure,
        car accessory): the questions worth asking the person, environment defaults (temperature, humidity, UV, load), a
        material to start from and the checks to plan for. Use it while gathering requirements; the defaults are
        assumptions to confirm with the person, never measurements."""
        from . import presets as pr
        if not preset:
            return {"presets": [{k: p[k] for k in ("id", "title", "summary")} for p in pr.all_presets()]}
        try:
            return pr.get(preset)
        except KeyError:
            raise ToolError(f"Unknown preset “{preset}”. Known: {', '.join(p['id'] for p in pr.all_presets())}.") from None

    # ---- bridges to other CAD tools -----------------------------------------------------------------------------

    @mcp.tool(annotations=RW)
    async def import_reference(project: str, path: str, name: str | None = None, units: str = "auto",
                               scale: float = 1.0, ctx: Context = None) -> dict:
        """Import an existing part (e.g. a Raspberry Pi 5 STEP from the manufacturer) into a project's references:
        STEP, IGES, BREP, a mesh (STL, OBJ, 3MF, PLY, OFF, AMF, glTF/GLB, DAE, X3D, VRML, VTK) or a scan (XYZ, PTS, LAS,
        E57: made a surface first); a zip imports every part in it. FORM copies it, measures it in the kernel (bounding box, volume: computed) and draws it in the 3D
        view as a blueprint companion, in its own coordinates. A Python design can then read it with
        self.reference("<name>") for clearance cuts. path: absolute local path. Re-importing a name replaces it.
        units ("auto", "mm", "cm", "m", "in") or scale: what a mesh's numbers are; the mesh is kept in millimetres
        (STEP states its own units). With "auto", a mesh whose size makes no sense in millimetres (0.08 across) is
        imported as it is and units_check carries the warning and the one question to ask: ask it before designing
        around the part, then import again with units."""
        st = studio()
        rec = await _run(lambda: st.import_reference(st.load(project), Path(path).expanduser(), name, units=units,
                                                     scale=scale))
        act(project, "look", f"Imported reference part {rec['file']}", ctx)
        size = [round(b - a, 2) for a, b in zip(*rec["bbox"])]
        return {"reference": rec["file"], "format": rec["format"], "bbox_mm": rec["bbox"], "size_mm": size,
                **({"archive": rec["archive"]} if rec.get("archive") else {}),
                **({"surface_from_points": rec["surface_from_points"]} if rec.get("surface_from_points") else {}),
                **({"units_check": rec["units_check"]} if rec.get("units_check") else {}),
                "volume_mm3": round(rec["volume_mm3"], 1) if rec.get("volume_mm3") is not None else None,
                "evidence": "computed (read by Form Studio's kernel from the file)",
                "use_in_design": f'self.reference("{rec["file"]}") returns it as a build123d shape in the same coordinates.',
                "note": "The part is drawn where its file puts it. Model your design around those coordinates, or move "
                        "the reference inside your design code (Pos(...) * self.reference(...))."}

    @mcp.tool(annotations=RO)
    async def compare_reconstructions(project_or_file: str, reference: str | None = None, tolerance: float = 0.02,
                                      routes: list[str] | None = None, budget_s: float = 120.0, ctx: Context = None) -> dict:
        """Competing mesh-to-CAD results side by side, each run for real and measured against the mesh: "exact" (the
        mesh's triangles as a solid), "surfaces" (planes, cylinders, cones, spheres, tori and patches), "features"
        (the full parametric route) and "loose" (the full route at twice the tolerance). Each candidate gives the
        two-sided Hausdorff distance, whether it is within `tolerance`, the share of the surface driven by Params, on
        analytic faces and frozen, the volume against the mesh, the seconds, and its deviation map coloured against
        the same tolerance (a PNG each, and a side-by-side sheet). `best` follows the stated rule. Makes no design:
        reconstruct makes the one the person picks. project_or_file: an absolute mesh path, or a project id whose
        imported mesh to use (reference: which one). Results are cached by the mesh, tolerance, routes and budget."""
        st = studio()
        from .recon import compare as recon_compare

        def go():
            src = _file_arg(project_or_file)
            if src is None:
                p = st.load(project_or_file)
                meshes = [r["file"] for r in st.references(p) if r.get("format") != "step"]
                if not meshes:
                    raise StudioError("This project has no imported mesh.", "Import one first (import_reference).")
                src = st.dir(p["id"]) / "references" / (reference or meshes[0])
            try:
                return recon_compare.compare(st, src, tolerance, routes, budget_s)
            except recon_compare.CompareError as e:
                raise StudioError(str(e)) from None
        return await _run(go)

    @mcp.tool(annotations=RW)
    async def reconstruct(project_or_file: str = "", tolerance: float = 0.02, layer: int = 2, name: str | None = None,
                          reference: str | None = None, files: list[str] | None = None,
                          references: list[str] | None = None, route: str = "auto", scale: float = 1.0,
                          units: str = "auto", ctx: Context = None) -> dict:
        """Turn a mesh or scan into a design, by the route its triage chooses (STL, OBJ, 3MF, PLY, OFF, AMF, glTF/GLB,
        DAE, X3D, VRML, VTK; XYZ, PTS, LAS, E57 point clouds become a surface first; a zip of meshes: one design, a
        part each; units of glTF, DAE, AMF, 3MF, LAS and E57 are converted). project_or_file: an absolute
        path to the mesh, or a project id whose imported mesh reference to use (reference: which one; default the
        first mesh). It first repairs what is safe (sliver triangles hanging off an edge, wrong-way triangles, small
        holes, flat openings; each listed under repairs) and then, with route="auto":
        - a mechanical or mixed part: the parametric reconstruction. The program route reads sketches extruded and
          lofted between levels; Layer 0 is the mesh as an exact solid, Layer 1 (beta) replaces facets with planes,
          cylinders, cones, spheres, tori and fitted B-spline surfaces within `tolerance` mm, Layer 2 (beta) writes
          a build123d recipe with Params (a base, then fillets, chamfers, holes, patterns; a spur gear becomes a
          parametric gear). Returns summary.headline: editable_pct and the two-sided Hausdorff distance first. Never
          call a result with 0% editable "editable". A mesh above 300,000 triangles is simplified within a quarter
          of the tolerance first, with the measured deviation listed.
        - an organic mesh (a sculpt, a scan, a figure): a surface body (one closed body without handles or sharp
          detail: NURBS faces over a cage you can edit, exports STEP; taken only when the measured distance is within
          0.1 % of its size or the tolerance) or else a mesh body (the repaired mesh, a lighter working copy when
          heavy with its measured distance from the file, with Scale and Flat base parameters; exact features are
          cut with MeshBody; exports STL and 3MF, not STEP). Takes well under a minute for 500,000 triangles.
        - a file with several separate closed bodies: ONE design with one part per body.
        - a surface that does not close after the repairs: refused, and the hint names the next call
          (import_reference: keep it as a reference). Do not call again with the same file.
        If the parametric route fails on a mesh that closes, the mesh body is made instead (summary.fell_back_from).
        route: "auto", or force "parametric", "surface_body" or "mesh_body". units: what the file's numbers are
        ("mm", "cm", "m", "in"); with "auto" they are millimetres, and a file whose size makes no sense in
        millimetres (0.08 across) is not built on a guess: the refusal is the one question to put to the person,
        then call again with units. scale: a plain factor instead. units, scale and route apply on every path: one
        file, files=[...], a project's references and a zip of meshes (several meshes take route "auto" or
        "parametric"). The result carries "triage" (class, route taken, why, cannot).
        Several meshes of ONE product (a base, a slider and a lid): pass them all at once, as files=[absolute paths]
        (or project_or_file=<project id> with references=[names]); they become ONE design with one part per mesh, in
        the positions the files give (parts that fail are listed in "failed", the others are kept). Never call this
        once per part: that makes unrelated designs. Values are computed from the mesh and every repair is listed."""
        st = studio()
        said = [0.0]

        def progress(d):
            # the activity log is what the app and every agent read: a line at most every 3 s, so a long run is not silent
            if time.time() - said[0] >= 3.0 and d.get("text"):
                said[0] = time.time()
                st.activity(None, "reconstruct", f"Reconstructing: {d.get('text')}"[:300], by="engine",
                            fraction=round(float(d.get("fraction", 0)), 3), part=d.get("part"))
            if ctx is not None:
                try:
                    anyio.from_thread.run(ctx.report_progress, float(d.get("fraction", 0)), 1.0, str(d.get("text", "")))
                except Exception:
                    pass

        def go():
            kw = {"tolerance": tolerance, "layer": layer, "on_progress": progress}
            if name:
                kw["name"] = name
            one = {**kw, "route": route, "scale": scale, "units": units, "purpose": _purpose(None)}
            from . import multipart
            many = [str(f) for f in files or [] if str(f).strip()]
            if references:
                p = st.load(project_or_file)
                d = st.dir(p["id"]) / "references"
                known = {r["file"] for r in st.references(p)}
                bad = [r for r in references if r not in known]
                if bad:
                    raise StudioError(f"No reference part named {', '.join(bad)} in this project.",
                                      "Import the meshes first (import_reference); names as get_project lists them.")
                many += [str(d / r) for r in references]
            elif project_or_file and Path(project_or_file).expanduser().suffix and many:
                many.insert(0, project_or_file)
            if len(many) >= 2:
                return multipart.reconstruct_parts(st, many, purpose=_purpose(None), units=units, scale=scale,
                                                   route=route, **kw)
            if len(many) == 1:
                return st.reconstruct(Path(many[0]).expanduser(), **one)
            if not project_or_file:
                raise StudioError("Give the mesh to reconstruct.", "project_or_file=<absolute path>, or files=[paths] "
                                  "for the parts of one product.")
            src = _file_arg(project_or_file)
            if src is not None:
                return st.reconstruct(src, **one)
            p = st.load(project_or_file)
            meshes = [r["file"] for r in st.references(p) if r.get("format") != "step"]
            if not meshes:
                raise StudioError("This project has no imported mesh.", "Import an STL, OBJ or 3MF first (import_reference), "
                                  "or pass the path of the mesh file.")
            return st.reconstruct_reference(p, reference or meshes[0], **one)
        out = await _run(go)
        if "parts" in out:
            act(out["project"], "design", f"Reconstructed {len(out['parts'])} meshes as one design with "
                                          f"{len(out['parts'])} parts", ctx)
        else:
            sm = out["summary"]
            if sm.get("tier"):                             # the organic route: a surface body or a mesh body
                act(out["project"], "design", str(sm.get("headline") or sm["tier"])[:300], ctx)
            else:
                act(out["project"], "design", f"Reconstructed a mesh as CAD: {sm.get('editable_pct') or 0:g}% editable, "
                    f"{sm.get('hausdorff_mm') or 0:.4g} mm from the mesh (Layer {sm['layer']})", ctx)
        _made(out["project"], "reconstruct")
        return {**out, "evidence": "computed (Form Studio's kernel compared the result with the mesh)",
                "next": "get_project to read the design; get_design_source to edit the recipe or add features. "
                        "Tell the person summary.headline as it is, and what triage.cannot lists."}

    # ---- reference parts an agent rebuilds as clean CAD (form/remodel) ------------------------------------------
    @mcp.tool(annotations=RO, structured_output=False)
    async def analyze_reference(project: str, reference: str, tolerance: float = 0.05, levels: dict | None = None,
                                ctx: Context = None) -> list:
        """Read an imported mesh or scan like an engineer before modelling it again as clean CAD
        (design_guide topic "reference_parts"). Returns pictures of dimensioned sections in the three principal
        planes at several levels (look at them), and JSON: principal axes, levels of the flat faces (steps), section
        loops with sizes and vector outlines, and features with sizes: holes, bosses, openings (pockets, slots,
        cutouts, with count and pitch when repeated), plates, walls, ribs, rails and grooves, ramps with angles,
        draft, fillets and chamfers with radii and widths, round edges, detail areas (text, embossing, knurls),
        symmetry and wall thicknesses. A tapered or sculpted body (keycap, knob, bottle shoulder, housing with a
        sloped or dished top) also gets section_stack: its outer skin as loft rows, the top surface fitted (plane,
        cylinder, sphere), the rim and how the side meets the top, with how to build it (craft.section_wire,
        loft_wires, top_cutter). reference: the mesh's file name in the project (import_reference first).
        tolerance (mm): how far a surface may be from the mesh to count as a plane, cylinder... levels: extra section
        levels per axis, e.g. {"z": [3.2, 6.5], "y": [-40]}. Evidence: computed on the mesh as given. Never embed
        the mesh as the design: plan features from this, write build123d with Params, then compare_to_reference."""
        st = studio()
        from .remodel import project as rp
        out = await _run(lambda: rp.analyze_reference(st, st.load(project), reference, tolerance, levels))
        act(project, "look", f"Analysing the reference part {out.get('reference', reference)}", ctx)
        imgs = [Image(path=i["path"]) for i in out.get("images", [])]
        return imgs + [json.dumps(out, default=str, ensure_ascii=False)]

    @mcp.tool(annotations=RO)
    async def analyze_assembly(project: str, references: list[str], fixed: str | None = None, near: float = 1.0,
                               ctx: Context = None) -> dict:
        """Analyze an assembly of meshes. How several imported meshes go together and move, measured in the positions they were given. references:
        the mesh files (the part that stays still first, or name it in fixed). Returns mating surfaces (facing,
        area, gap, where), clearances per pair, each part's travel against the fixed one along +/-X, Y, Z and about
        the axes of round faces they share (free distance before touching, distance past bumps such as detents and
        flexing arms, the obstacles met and where), the joints this implies (slide axis and range, hinge axis,
        origin and range) and couplings between moving parts (a slide meshing with a part that turns: rack and gear
        or cam with the ratio; a slide on a leaning face: a ramp with the lift per mm), plus a one-paragraph summary.
        Rigid parts: it does not know springs or gravity; say so. near (mm): gaps up to this count as mating."""
        st = studio()
        from .remodel import project as rp
        out = await _run(lambda: rp.analyze_assembly(st, st.load(project), references, fixed, near))
        act(project, "look", "Working out how the reference parts move together", ctx)
        return out

    @mcp.tool(annotations=RO, structured_output=False)
    async def compare_to_reference(project: str, reference: str, part: str | None = None, tolerance: float = 0.1,
                                   rev: int | None = None, align: str = "auto", ctx: Context = None) -> list:
        """Compare the design (or one part of its assembly) with an imported mesh, to iterate a remodel until it is
        within tolerance (default 0.1 mm for a remodel; say which you used). Returns a picture (the design coloured
        by its distance to the mesh, and the mesh by its distance to the design) and JSON: two-sided Hausdorff, mean,
        99th percentile, the worst regions by where they are (words and coordinates, the nearest feature of the
        reference analysis, and whether the design has extra or missing material there) and per-feature
        differences (the design's diameter or radius next to the mesh's). part: a part id or label of the design's
        assembly, so a multi-part design is compared part by part. Run analyze_reference first for feature names.
        A mesh that is the design only moved or turned (an export placed on the print bed, a model whose origin
        moved) is aligned first by the best rigid fit: "alignment" gives moved_mm, offset_mm, rotated_deg, its axis
        and the 4x4 mesh_to_design, the numbers are those after alignment (regions where they are on the design),
        and "unaligned" keeps the numbers as placed. align: "auto" (default; aligned when it is within tolerance once
        moved, or moved far and much closer; a small offset alignment does not remove stays the design's difference,
        with what aligning would give), "on" (always), "off" (as placed).
        Evidence: computed on the design's tessellation against the mesh."""
        st = studio()
        from .remodel import project as rp
        out = await _run(lambda: rp.compare_to_reference(st, st.load(project), reference, part, tolerance, rev, align))
        act(project, "look", f"Comparing the design with {out['reference']}" + (f" ({part})" if part else ""), ctx)
        return [Image(path=out["image"]), json.dumps(out, default=str, ensure_ascii=False)]

    @mcp.tool(annotations=RO)
    async def reference_residual(project: str, reference: str, part: str | None = None, rev: int | None = None,
                                 voxel: float | None = None, axis: str | list[float] | None = None,
                                 center: list[float] | None = None, ctx: Context = None) -> dict:
        """List what remains of a remodel. What is left to build in a remodel: the volume difference between the design (or one part) and an imported
        mesh as a named work list. missing: bodies the mesh has and the design lacks (add them); extra: bodies the
        design has and the mesh lacks (cut them). Each body has its volume, centre, principal axis, size, shape
        (cylinder with diameter and length along an axis, box, or body), where it is in words, and its angle and
        radius about an axis, so bodies around a circle read as one polar pattern at equal angles. patterns groups
        alike bodies (polar: count, pitch, radius, start angle; linear: pitch and direction; grid: pitches).
        work_list: one line per feature to build, patterns first. residual_pct: missing plus extra volume as a share
        of the mesh's volume, the number to drive down. axis: "x", "y", "z" (default) or a direction; center: a point
        on it (default the mesh's centre of volume). voxel (mm): grid size (default about 1/240 of the part).
        Build one item, run this again, keep the change only if residual_pct drops (design_guide topic
        "reference_parts"). Evidence: computed (voxels; manifold3d's exact boolean for volumes when installed)."""
        st = studio()
        from .remodel import residual as rr
        out = await _run(lambda: rr.reference_residual(st, st.load(project), reference, part, rev, voxel, axis, center))
        act(project, "look", f"Listing what is left between the design and {out['reference']}", ctx)
        return out

    @mcp.tool(annotations=RW)
    async def fit_params(project: str, reference: str, params: list[str] | None = None, part: str | None = None,
                         max_change: float = 2.0, commit: bool = True, expect_head: int | None = None,
                         max_builds: int = 60, budget_s: float = 120.0, ctx: Context = None) -> dict:
        """Tune the design's declared Params so it lies closer to an imported mesh: bounded least squares over those
        Params only (each inside its own min and max and at most max_change mm from its value), every evaluation a
        real build. params: which (default every Param in mm, at most 8). The result is kept, as a new revision with
        provenance "mesh", only if the mean distance drops and the largest does not grow; otherwise nothing changes
        (kept: false), so it never makes the deviation worse. commit=false reports the fitted values without saving.
        It cannot add a missing feature: use reference_residual for what is missing or extra, then this for sizes,
        then compare_to_reference for the tolerance. budget_s (default 120, 1 to 3600): the whole fit's time; when
        it is up the best values found so far are used (stopped says why it ended). Evidence: computed on the
        design's tessellation."""
        st = studio()
        from .remodel import fitparams as fp
        if not (1 <= int(max_builds) <= 200):
            raise ToolError("max_builds: between 1 and 200.")
        if not (1 <= float(budget_s) <= 3600):
            raise ToolError("budget_s: between 1 and 3600 seconds.")
        said = [0.0]

        def progress(d):
            if time.time() - said[0] >= 3.0:            # the activity log: a line at most every 3 s
                said[0] = time.time()
                st.activity(project, "look", d["text"][:300], by="engine", fraction=d.get("fraction"))
            if ctx is not None:
                try:
                    anyio.from_thread.run(ctx.report_progress, float(d.get("fraction", 0)), 1.0, d["text"])
                except Exception:
                    pass
        out = await _run(lambda: fp.fit_design(st, st.load(project), reference, params, part, max_change, commit,
                                               expect_head, int(max_builds), float(budget_s), progress))
        act(project, "commit" if out.get("committed") else "look",
            f"Fitted {', '.join(out['params'])} to {out['reference']}" if out.get("committed")
            else f"Fitting the Params to {out['reference']}: no gain, nothing changed", ctx)
        return out

    @mcp.tool(annotations=RO)
    async def freecad_macro(project: str) -> dict:
        """Write a FreeCAD macro (.FCMacro) next to the current STEP export. Run it in FreeCAD to rebuild the part
        from the STEP (hash-checked) with a spreadsheet of FORM's parameters and their provenance. Not for mesh designs.
        "delivered": the macro in the design's outputs folder, beside the head's STEP."""
        st = studio()
        def go():
            p = st.load(project)
            fname, text = st.freecad_macro(p)
            out = st.apath(p, "exports", st.keys(p)["exports"]) / fname
            out.write_text(text, encoding="utf-8")
            step = out.with_name(st.read(p, "exports", st.keys(p)["exports"])["files"]["step"]["name"])
            res = {"macro": str(out), "step": str(step),
                   "note": "The spreadsheet records values; the STEP is a frozen solid. Edit the design in Form Studio and export again."}
            # beside the delivered STEP of the same name, so the macro finds it there too
            return _deliver(st, project, "freecad_macro", res, {Path(fname).suffix: out}, source="freecad_macro")
        return await _run(go)

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True,
                                          open_world_hint=False))
    async def freecad_partdesign(project: str, out: str = "", edit: dict | None = None, strict: bool = True,
                                 states: list[dict] | None = None, ctx: Context = None) -> dict:
        """The design as a native FreeCAD PartDesign feature tree (.FCStd) with editable history, built and checked in
        FreeCAD's command line (freecadcmd). Sketches (Sketcher constraints, named dimensions), Pad, Pocket,
        Revolution, Groove, Fillet, Chamfer, Hole (ISO size when it matches), LinearPattern, PolarPattern and
        Thickness; a "Params" spreadsheet holds every parameter and the feature sizes are expressions on its cells.
        A feature of free code is rebuilt natively where it can be: rounded and bevelled edges as Fillet and Chamfer,
        each added or cut piece as sketch + Pad/Pocket (a prism, or through all), sketch + Revolution/Groove (a
        solid of revolution about any axis, or a revolved tool the solid trims) or a Loft between two caps.
        strict (default True since 1.0): the file is written only when it is native through and through (one Body,
        one solid, its Shape backed by its Tip, only PartDesign features, sketches and datums); a step with no native
        form is refused: the error lists refused[] with the feature, why, and the native construction to use (use),
        and nothing is saved or replaced. A design of several solids is refused before FreeCAD runs: make it one
        solid, export each part as its own design, or use strict=False. strict=False (not native; what every export
        did before strict became the default) writes such a step, or only its leftover piece, frozen: a Boolean
        whose tool is a baked solid, reported "frozen" or "partial"; a design of several solids gets one Body per
        part. Either way a file whose solid is not the design (an empty Body) is never reported written, and a
        refused or failed export leaves the previous one (file, script, steps) as it was. states: [{"file": "edited.FCStd", "values": {parameter: value}}] also saves the tree at those values
        next to it (a plain .FCStd name; nothing is written elsewhere), from the same script, each compared with Form
        Studio's build. The kept script is
        self-contained: it rebuilds the file(s) next to itself without the step solids, and exits with status 1 (the
        reasons on stderr) when a step fails or a file it names is not written with a valid solid. The Params sheet is written
        only when a parameter drives a feature (column Drives says which); aliases that read as units or cells
        (W, T, t, H, C, d1) get a p_ prefix.
        out: the .FCStd path or a folder (default: the project's partdesign folder); the FreeCAD script that made it
        (<name>.py) and the step solids (<name>_steps/) are written next to it. edit: {parameter: value} also sets
        those cells in FreeCAD, recomputes, and compares with Form Studio's build at those values (the file keeps the
        exported values). Returns per feature: native | decomposed | partial | frozen | failed | empty | refused |
        superseded (empty: the step changes no solid; refused: strict and no native form; superseded: a later step
        restarted the Body, so it is not in the file), editable only when FreeCAD recomputed it to Form Studio's
        solid, each step measured against what it changes, so a small feature on a large body cannot hide; the parameters bound to cells; volume, bounding box and face count
        parity. FreeCAD's topological naming is still fragile (read the toponaming note). It builds the design again
        and runs FreeCAD twice: a design of many parts takes minutes, and an agent runs the changing calls it sends
        with it one after another, so send quick ones (backup, export_project) before it, not after. "delivered": the
        .FCStd, its script and the saved states in the design's outputs folder (outputs/freecad/)."""
        st = studio()
        from . import partdesign
        res = await _run(lambda: partdesign.export(st, st.load(project), out or None, edit or None, strict=strict,
                                                   states=states or None))

        def kept():                                   # the file and its script where the person finds them (outputs/freecad/)
            files = [res.get("fcstd"), res.get("script")] + [x.get("file") for x in res.get("states") or []
                                                            if isinstance(x, dict)]
            return _deliver(st, project, "freecad", res, [f for f in files if isinstance(f, str)], subdir="freecad",
                            keep_names=True, source="freecad_partdesign", rev=res.get("revision"))
        if res.get("fcstd"):
            res = await _run(kept)
        act(project, "look", f"Exported a FreeCAD PartDesign tree: {len(res['editable'])} editable feature(s), "
                             f"{len(res['non_parametric'])} non-parametric", ctx)
        return res

    @mcp.tool(annotations=RO)
    async def inspect_fcstd(path: str, dimensions: list[dict] | None = None, allow_python: bool = False) -> dict:
        """Check a FreeCAD PartDesign file (.FCStd) before you hand it over: any file, your own FreeCAD script's or
        freecad_partdesign's. FreeCAD's command line opens and recomputes it (nothing is saved) and reports, in plain
        English with how to fix each natively: how many PartDesign Bodies carry geometry (a part is one), whether the
        Body's shape is one valid solid and is its Tip's shape, every shape-bearing object that is not a native
        PartDesign feature (Part::Feature, FeaturePython, Part primitives and booleans, ShapeBinder, a BaseFeature, a
        Boolean of Bodies), features after the Tip, features that fail to recompute, and per feature the volume
        before and after it (a Pocket cutting air or reversed, a Pad inside the solid: "changed nothing"). Also face,
        edge and vertex counts, volume, area, the bounding box and oriented-box extents.
        dimensions: [{"name": "width", "value": 40}, ...] (mm; degrees when "kind" is "angle" or the name says
        angle; "kind" may also be length or count) the values your brief asks for; each comes back as carried (with where: sketch circle or arc radius or diameter,
        segment length, constraint, Pad/Pocket length, pattern occurrences or angle), "solid only" (a face-to-face
        offset, a hole's axis to a face, axis to axis, a cylinder count: true in the solid but no sketch or feature
        holds it), "spreadsheet only", or not carried with the nearest candidates.
        Opening a file in FreeCAD runs the Python its scripted objects carry, so a file with FeaturePython objects,
        Python proxies or a type from a module that is not FreeCAD's own is refused before FreeCAD starts, naming
        the objects and modules; FreeCAD then opens a copy of exactly what was checked. allow_python=True opens a
        file you trust anyway."""
        from . import cad_bridges, fcstd_lint

        def go():
            try:
                return fcstd_lint.inspect(path, dimensions, exe=cad_bridges.find_freecad(studio().cfg),
                                          allow_python=bool(allow_python))
            except fcstd_lint.LintError as e:
                raise StudioError(str(e), e.hint)
        return await _run(go)

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True,
                                          open_world_hint=False))
    async def fusion_script(project: str, out: str = "", ctx: Context = None) -> dict:
        """Export for Autodesk Fusion: a Python script (public adsk.core / adsk.fusion API only) that rebuilds the
        design as a parametric timeline when run in Fusion (Utilities > Scripts and Add-Ins). A user parameter for
        every design parameter (mm, deg or unitless) and sketches, extrudes, revolves, holes, fillets, chamfers,
        linear and circular patterns and shells whose sizes are those parameters' names. It shares the FreeCAD
        PartDesign export's feature analysis. A feature with no Fusion operation here is imported from its STEP file
        inside the script and listed as "not native"; one that changes no solid is "not mapped"; nothing is dropped.
        out: the folder to write the script folder in (default: the project's fusion folder). Fusion is not run
        here: the result always says "script not run in Fusion: unverified". "delivered": the script folder in the
        design's outputs folder (outputs/fusion/). Autodesk Fusion is Autodesk's trademark;
        Form Studio is not endorsed by Autodesk."""
        st = studio()
        from . import fusion
        res = await _run(lambda: fusion.export(st, st.load(project), out or None))

        def kept():                                   # the script folder where the person finds it (outputs/fusion/)
            d = Path(res["folder"])
            files = {f"{d.name}/{f.relative_to(d).as_posix()}": f for f in sorted(d.rglob("*")) if f.is_file()}
            return _deliver(st, project, "fusion", res, files, subdir="fusion", source="fusion_script",
                            rev=res.get("revision"))
        res = await _run(kept)
        act(project, "look", f"Wrote a script for Autodesk Fusion: {len(res['native'])} native feature(s), "
                             f"{len(res['not_native'])} not native (unverified)", ctx)
        return res

    # ---- analysis on the model (form/analysis.py): maps, measuring, print orientation -------------
    @mcp.tool(annotations=RO, structured_output=False)
    async def analyze(project: str, map: str = "thickness", view: str = "iso", rev: int | None = None, pull: str = "+z",
                      min_draft: float = 1.0, force: bool = False, ctx: Context = None) -> list:
        """Analyze the part as a map. An analysis map of the part, computed from the real geometry: a picture with its legend, and the statistics.
        map: thickness (opposing-wall distance by ray, the same ray as the Thinnest-wall check; colours follow the nozzle),
        overhang (angle past vertical in the print orientation; plate contact and bridged ceilings are separate classes),
        section (area of each layer's slice by height, with the weakest neck: computed geometry, NOT a strength analysis),
        features (walls and gaps under one nozzle width, holes too small to print true),
        zebra (reflection stripes from the B-rep's normals for G0/G1/G2 continuity; the picture is the iso view),
        curvature (mean, Gaussian and largest principal curvature from the B-rep surface, GeomLProp; not for a mesh design),
        draft (draft angle against the pull direction `pull` (+z, -z, +x, -x, +y, -y) with the pass/fail threshold
        `min_draft` in degrees; normals only, so it does not find hidden undercuts).
        Every result is `computed` on the stated tessellation and says what it does not tell you; repeat that caveat.
        A map this design's size says cannot finish in its limit is refused at once with cheaper calls; after a
        timeout the same call is refused for a while: force=True runs it anyway."""
        st = studio()
        from . import analysis
        prog = _progress_reporter(st, project, ctx)

        def go():
            p = st.load(project)
            r = analysis.run_map(st, p, map, rev, pull=pull, min_draft=min_draft, on_progress=prog, force=force)
            cache = st.dir(p["id"]) / "artifacts" / "analysis"
            dk = f"-{r['draft']['pull']}-{r['draft']['min_deg']:g}" if map == "draft" else ""
            f = cache / f"{map}{dk}-{st.keys(p, r['rev'])['geometry']}-{p['orientation'].replace(':', '_').replace(',', '_')}-{view}-v{analysis.ANALYSIS_VERSION}.png"
            if not f.exists():
                try:
                    f.write_bytes(analysis.render_map_png(r, f"{p['name']} - r{r['rev']:02d}", view, edges=st.view(p, r["rev"]).get("edges")))
                except ValueError as e:
                    raise StudioError(str(e))
            return f, analysis.digest(r)
        f, d = await _run(go)
        act(project, "look", f"Looking at the {d['label'].lower()} map", ctx, view=view if view in ("iso", "front", "top") else None)
        return [Image(path=f), json.dumps(d, default=str, ensure_ascii=False)]

    @mcp.tool(annotations=RO)
    async def measure(project: str, from_point: list[float] | None = None, to_point: list[float] | None = None,
                      at: list[float] | None = None, rev: int | None = None) -> dict:
        """Measure distances and features of the part. Points are [x, y, z] in millimetres in the design frame.
        from_point + to_point: straight-line distance with dX/dY/dZ, and how far each point is from the surface.
        at: what is at that point: the nearest face (type, area, tilt to the bed), the nearest edge, and for a hole or
        round boss the diameter: exact from the CAD solid, or "fitted" to mesh edges for a mesh design (with its residual)."""
        st = studio()
        from . import analysis
        def go():
            p = st.load(project)
            if at is not None:
                return analysis.probe(st, p, at, rev)
            if from_point is None or to_point is None:
                raise StudioError(_measure_usage(from_point, to_point), MEASURE_EXAMPLE)
            return analysis.measure(st, p, from_point, to_point, rev)
        return await _run(go)

    @mcp.tool(annotations=RO)
    async def mass_properties(project: str, part: str = "", pose: dict | None = None, material: str | None = None,
                              frame: str | None = None, rev: int | None = None, library: bool = False) -> dict:
        """Mass, centre of mass, inertia tensor and principal axes, computed on the B-rep (OCCT), per part and for the
        whole. Units: mm, g, g·mm² (also kg·m²); inertia is about the centre of mass in the design's axes, and about the
        origin. A design that declares an assembly is reported assembled; pose={joint id: value} (degrees for a hinge,
        mm for a slide) moves its joints; frame="as_built" gives the solids where the design builds them. Each part's
        density comes from its material (set_appearance; the design's code may declare one per Part), with the
        document it was read from; a part without a material has no mass (the volume centroid is given instead).
        material= is a what-if for every part (or for `part`), nothing saved. library=True adds the full sourced
        record of each material used (E, Poisson's ratio, yield, UTS, thermal, a printed filament's X-Y and Z values
        and its Z knock-down; a value no source gives is listed as unsourced). Evidence class: computed (B-rep), or
        computed (closed mesh) for a mesh design; a printed part is taken solid (100 % infill)."""
        st = studio()
        def go():
            from . import material_library as ml, massprops
            p = st.load(project)
            r = massprops.compute(st, p, part=part, pose=pose, material=material, frame=frame, rev=rev)
            r["headline"] = massprops.headline(r)
            if library:
                r["library"] = {k: ml.record(k) for k in r["materials"]}
            return r
        return await _run(go)

    @mcp.tool(annotations=RO)
    async def motion_study(project: str, drivers: list[dict] | None = None, duration_s: float = 2.0, frames: int = 49,
                           hold: dict | None = None, traces: list[dict] | None = None, clearance: bool = True,
                           torque: bool = True, video: bool = False, budget_s: float = 60.0,
                           assume_material: str | None = None, gravity: list[float] | None = None,
                           rev: int | None = None) -> dict:
        """Play a mechanism over time and check it along the whole motion. drivers: [{"joint": id, "from": deg|mm,
        "to": ...}] (a ramp over duration_s), or {"joint", "keys": [[t_s, value], ...]}, {"joint", "speed", "start"},
        {"joint", "sine": {"amplitude", "center", "period_s", "phase_deg"}}; "dof": 1 drives a cylindrical joint's slide.
        One way of driving per driver; any other key is refused by name. gravity: [x, y, z] in m/s², used as given
        (default [0, 0, -9.80665]; the Moon [0, 0, -1.62]). When budget_s runs out before every frame is checked,
        clearance is UNPROVEN (never PASS).
        Default: the first joint no coupling drives, over its range. The design's couplings (gears, rack, lead screw,
        belt, cam) drive their joints, and closed loops (Loop: a four-bar's coupler pinned to its rocker) are solved per
        frame by Newton's method on the loop-closure equations; a frame the linkage cannot reach is reported as not
        closing, never posed. Returns per frame every joint's value, velocity and acceleration; traces ([{"part", "at":
        [x, y, z]}], default the loop pins or the moving parts' centres) with path, velocity and acceleration;
        clearance between every pair moving relative to each other at every frame, with the minimum gap, its time and
        pair, the first contact, and the intervals between frames proven free or only sampled; holding torque on each
        driven joint under gravity (virtual work; needs materials, or assume_material for a labelled what-if).
        video=True also renders an MP4 (ffmpeg; never a GIF), delivered to the design's outputs folder. Evidence: computed (kinematics), computed (mesh distance),
        computed (virtual work, quasi-static, gravity only). Stored by geometry key and inputs."""
        st = studio()
        def go():
            from . import motion
            p = st.load(project)
            r = motion.run(st, p, drivers=drivers, duration_s=duration_s, frames=frames, hold=hold, traces=traces,
                           clearance_check=clearance, torque_check=torque, video=video, budget_s=budget_s,
                           assume=assume_material, gravity=gravity, rev=rev)
            r["headline"] = motion.headline(r)
            v = r.get("video") or {}
            if v.get("file"):                         # the film where the person finds it (outputs/images/)
                _deliver(st, project, "motion_study", r, {".mp4": v["file"]}, subdir="images", source="motion_study",
                         rev=st.rev(p, rev)["n"])
            return r
        return await _run(go)

    @mcp.tool(annotations=RO)
    async def robot_files(project: str, collision: str = "auto", assume_material: str | None = None,
                          limits: dict | None = None, samples: int = 64, rev: int | None = None) -> dict:
        """Write robot files from the assembly: URDF, SRDF and MJCF (MuJoCo) with one link per part, joints from the
        declared joints with their limits (hinge revolute or continuous, slide prismatic; cylindrical and ball split in
        URDF, native in MJCF), couplings as mimic and equality joints, loops as MJCF equality connects (URDF is a tree:
        listed), inertia per link from the B-rep mass properties (mass, centre of mass and tensor in the link frame,
        the part's sourced density), visual STL per link and collision as CoACD convex pieces when installed, else a
        convex hull (collision="hull" | "box" | "coacd"). limits: {joint: {"effort" (N·m or N), "velocity" (rad/s or
        m/s), "damping", "friction"}} for moving joints (effort and velocity left out are written as 0 and flagged
        WARN; damping and friction go to URDF <dynamics> and MJCF damping/frictionloss); an unknown joint or key is
        refused by name.
        SRDF disables Adjacent, Default (joined by design or touching at rest) and Never pairs (no contact at `samples`
        random poses within limits: sampled, not proven). Health checks: positive-definite inertia, triangle
        inequality, mesh paths, unit joint axes, one tree, no self-collision at the zero pose. The files are then loaded
        by yourdfpy or urdfpy and MuJoCo where installed (here or the robot.mujoco engine; the MJCF also stepped 1 s,
        simulated), else validated structurally, and the result says which. Returns the file paths, checks and
        validation; "delivered": the URDF, SRDF, MJCF and their meshes/ in the design's outputs folder (outputs/robot/,
        the head's only), the paths to name in the reply."""
        st = studio()
        def go():
            from . import robot
            p = st.load(project)
            r = robot.write(st, p, collision=collision, assume_material=assume_material, limits=limits, samples=samples,
                            rev=rev)
            r["headline"] = robot.headline(r)
            return _deliver_result(st, project, "robot", r, source="robot_files")
        return await _run(go)

    @mcp.tool(annotations=RO)
    async def assembly_sequence(project: str, budget_s: float = 90.0, rev: int | None = None) -> dict:
        """Compute an order the parts can go together in, and each part's insertion direction: by disassembly, taking
        out one part at a time that can leave on a straight line (local freedom from the contact normals, then a
        collision sweep until it is clear); the assembly order is the reverse. Threads unscrew along their Mate axis,
        snaps deflect, press fits push. Smallest parts are tried first. The exploded view and assembly_instructions then
        follow it (each part along its own free direction; the arrows are the proved directions). A set that cannot
        come apart one at a time is reported, never ordered by guess. Evidence: computed (geometric feasibility); the
        limits (no gravity, fixtures, tool access or flexible parts) come with every result."""
        st = studio()
        def go():
            from . import sequence
            p = st.load(project)
            r = sequence.plan(st, p, budget_s=budget_s, rev=rev)
            r["headline"] = sequence.headline(r)
            return r
        return await _run(go)

    # ── selections, annotations, colours and materials (form/selection.py, form/materials.py) ──
    @mcp.tool(annotations=RO)
    async def analyze_selection(project: str, items: list[dict], rev: int | None = None) -> dict:
        """Analyse a selection on the CAD solid without saving it. items: up to 24 of
        {"kind": "point" | "edge" | "face", "at": [x, y, z]} or {"kind": "region", "points": [[x, y, z], ...], "radius": mm}
        in design millimetres with each part as printed (the frame measure uses). Per item: feature, face type, area,
        normal and tilt to the bed, overhang, local wall thickness along the inward normal, gap in front, curvature radii,
        height above the bed; an edge's length, radius and the angle its faces meet at; a region's painted area, overhang
        share, features touched and thinnest sampled wall. Returns the numbers and `text`, the same in sentences.
        Evidence class: computed."""
        st = studio()
        from . import selection
        def go():
            r = selection.analyze(st, st.load(project), items, rev)
            for x in r["items"]:
                x.pop("mesh", None)
                if isinstance(x.get("edge"), dict):
                    x["edge"].pop("segments", None)
            return r
        return await _run(go)

    @mcp.tool(annotations=RO)
    async def list_annotations(project: str) -> dict:
        """List annotations. The selections the person named and kept on this design (annotations): name, note, the revision they were
        made on, the picked items and their computed analysis, and `text` describing each. An annotation from an older
        revision describes that revision; reanalyse it with analyze_selection(items=...) to see the head."""
        st = studio()
        from . import selection
        return {"annotations": await _run(selection.listing, st, project)}

    @mcp.tool(annotations=RW)
    async def annotate(project: str, items: list[dict], name: str = "", note: str = "", ctx: Context = None) -> dict:
        """Keep a selection on the head revision with a name and a note (for example a place you want the person to look
        at, or one you changed). items as in analyze_selection. Shown as a pin in Form Studio's viewport and listed in
        its Annotations panel."""
        st = studio()
        from . import selection
        a = await _run(selection.add, st, project, items, name, note, None, by=_origin(ctx))
        act(project, "annotation", f"Annotated “{a['name']}”", ctx)
        return a

    @mcp.tool(annotations=RW)
    async def set_appearance(project: str, part: str = "", color: str | None = None, material: str | None = None,
                             clear: bool = False, ctx: Context = None) -> dict:
        """Set the colour and material of a design. Colour (#rrggbb) and material of the whole design (part="") or of one part (an assembly part id from
        get_project / render). Filaments (a print design): PLA, PETG, ABS, ASA, TPU, PA (nylon), PC, PLA-CF, PETG-CF, PA-CF; Form Studio
        adds their notes to the checks (heat, sunlight, warping, flexible, fibre-filled) and the slicer picks the matching filament.
        Engineering materials (a model design: CNC, casting, rendering): AL-6061, AL-7075, STEEL, STAINLESS, BRASS, COPPER, TITANIUM,
        STEEL-4140, OAK, OAK-WHITE, WALNUT, MAPLE, PINE, POM, PTFE, PEEK, PMMA, NYLON-PA6 ("aluminium 7075", "delrin" also work), with
        their datasheet density (bd_materials' typical one where none is sourced) and look; mass_properties then gives mass, centre
        of mass and inertia. The colour is drawn (render, the viewport, photos) and written into the 3MF. Where the design declares
        appearance() zones, a part's colour covers its zones, and the zones lie over the whole design's colour;
        stored in the project's material fields (parts.<id>.material). Leave an argument out to keep it; clear=True removes both."""
        st = studio()
        from . import materials
        def go():
            had = materials.fingerprint(st.load(project))
            out = materials.set_appearance(st, project, part, None if clear else (color if color is not None else "keep"),
                                           None if clear else (material if material is not None else "keep"), by=_origin(ctx))
            if materials.fingerprint(st.load(project)) != had and st.load(project).get("auto_run", True):
                st.run(project)
            p = st.load(project)
            res = {"appearance": out, "materials": [{"id": k, "label": v["label"], "heat_c": v["heat_c"]} for k, v in materials.MATERIALS.items()]}
            from . import purpose as purpose_mod
            if purpose_mod.is_model(p):
                res["engineering_materials"] = [{"id": k, "label": v["label"], "density_g_cm3": v["density_g_cm3"]}
                                                for k, v in materials.engineering().items()]
                try:
                    m = materials.mass(p, (st.head_summary(p) or {}).get("volume_mm3"), part)
                except Exception:                    # noqa: BLE001 - the mass is a convenience
                    m = None
                if m:
                    res["mass"] = m
            return res
        return await _run(go)

    @mcp.tool(annotations=RO, structured_output=False)
    async def suggest_orientation(project: str, ctx: Context = None) -> list:
        """Rank the ways the part can lie on the plate: the six axis orientations plus every flat face on its convex hull.
        Returns a picture of the top three as printed and, for each candidate, the numbers behind its score (support
        volume, overhang area, plate contact, height, smallest layer cross-section through the structure features) and
        each term's contribution. The score formula is in the result. It ranks computed geometry; it does not predict
        print success. Apply one with set_print_setup(project, orientation=<id>). print_orient searches every direction
        over support, time, strength, surface and tip-over and returns the Pareto front."""
        st = studio()
        from . import analysis
        def go():
            p = st.load(project)
            r = analysis.orientations(st, p)
            f = st.dir(p["id"]) / "artifacts" / "analysis" / f"orient-{st.keys(p)['geometry']}-v{analysis.ANALYSIS_VERSION}.png"
            if not f.exists():
                f.write_bytes(analysis.orientation_thumbs(st, p, r))
            return f, analysis.orientation_digest(r)
        f, d = await _run(go)
        act(project, "look", "Comparing print orientations", ctx)
        return [Image(path=f), json.dumps(d, default=str, ensure_ascii=False)]

    @mcp.prompt(title="Design a part")
    def design_part(goal: str) -> str:
        """A guided Form Studio session for a part or a product."""
        return (f"Goal: {goal}\n\n"
                "Use the Form Studio tools. 1) design_guide (quick start); design_brief when I give numbers. "
                "2) Ask me for any dimension you would otherwise assume, and how I measured it. "
                "3) create_design with your own code, and look at the sheet it returns. "
                "4) For each change: edit_design ops, or preview_change then commit_change with expect_head. "
                "5) verify(project) before you call it done, and tell me every open item it lists. "
                "Only if I want it printed (purpose \"print\"): run_pipeline, then request_release and give me the "
                "link; report slices as simulated and fit as modelled, and never claim a print succeeded.")

    # ---- print simulation, cost, plate packing -------------------------------------------------
    @mcp.tool(annotations=RO, structured_output=False)
    async def print_simulation(project: str, layer: int | None = None, only: list[str] | None = None,
                               plate: int | None = None, ctx: Context = None) -> list:
        """Simulate the print layer by layer. Look at the sliced print as it would stand at the end of `layer` (1-based; default: finished). Returns a
        picture drawn from the slicer's G-code toolpaths, coloured by line type, plus statistics: z, line types in
        that layer, whether it has bridges or overhang walls, slicer time elapsed and remaining, and the list of
        bridge and overhang layers. only: draw just these line types (e.g. ["Bridge", "Overhang wall"]).
        plate: which plate (1-based) when the design was sliced on several (plate_plan). Needs a current slice
        (run_pipeline). This is a simulation of the slice, not a print: say so."""
        _need_printing()
        st = studio()
        def go():
            from . import simulate, toolpath
            p = st.load(project)
            tp = toolpath.for_project(st, p, plate)
            n = tp.layers if layer is None else max(1, min(tp.layers, int(layer)))
            bad = [t for t in (only or []) if t not in tp.types]
            if bad:
                raise StudioError(f"Unknown line type “{bad[0]}”.", "This slice has: " + ", ".join(tp.types))
            cache = st.dir(p["id"]) / "artifacts" / "renders"
            cache.mkdir(parents=True, exist_ok=True)
            f = cache / f"sim-{st.keys(p)['slice']}-{plate or 1}-{n}-{H(sorted(only or []))}.png"
            if not f.exists():
                f.write_bytes(simulate.png_at(tp, float(n), title=f"{p['name']}  r{p['head']:02d}", only=only))
            s = tp.summary()
            stats = toolpath.stats_at(tp, n - 1) | {
                "bridge_layers": [i + 1 for i in s["bridge_layers"]], "overhang_layers": [i + 1 for i in s["overhang_layers"]],
                "line_type_length_mm": s["type_length_mm"], "time_note": s["time_note"], "file": str(f)}
            return f, stats
        f, stats = await _run(go)
        act(project, "look", f"Looking at the print simulation, layer {stats['layer']} of {stats['layers']}", ctx)
        return [Image(path=f), "Simulated from the slicer's G-code. Not a print.\n" + json.dumps(stats, ensure_ascii=False)]

    @mcp.tool(annotations=RO)
    async def estimate_cost(project: str, price_per_kg: float | None = None, kwh_price: float | None = None,
                            watts: float | None = None, machine_rate_per_h: float | None = None, copies: int = 1,
                            process: str = "", quantities: list | None = None, options: dict | None = None,
                            shop: str = "", currency: str = "", rates: dict | None = None, full: bool = False) -> dict:
        """Estimate the cost. Without `process`: the print cost of the current slice as before (filament, electricity
        and machine time per plate and for `copies`, plus the same volume in the slicer's other materials; grams and
        hours are the slicer's simulation, prices the user's; when a cost is null, "needs" says which number to ask
        for; no currency is assumed).
        With `process` (fdm, sla, sls, mjf, lpbf, cnc, injection, sheet_metal, purchased): the cost of that process
        built from its drivers, as fixed lines (tooling, setups, programming) and per-part lines, each with its
        formula and the evidence of every input, and the cost per part at each of `quantities` (default 1, 10, 100,
        1000, 10000). FDM uses the slicer's grams and hours when sliced, and its labour is the check plus support
        removal by the overhang measured on its best side; CNC the current CAM simulation's cycle time, the setups and
        tools of the current CAM plan (else the directions that reach every feature), a job shop's fully burdened
        rate and a whole plate's stock price; moulding follows Boothroyd-Dewhurst-Knight (clamp from projected
        area, cycle = fill + cooling h²/(π²α)·ln(4/π·(Ti−Tm)/(Tx−Tm)) + resetting, mould base and cavity points in
        the book's dollars × the US producer price index for industrial moulds since then; `mould_range` gives the
        low/typical/high tool price moulding services publish for the part's class, converted with a dated rate);
        sheet metal the unfold's flat area, cut length and bends; purchased parts the parts list at prices the person
        gave. Rates come from a table where each is sourced (published, cited, dated) or an assumed process parameter;
        money is never assumed. `shop` picks one of the person's shops (their rates, specified); `currency` converts
        with the ECB reference rate or the shop's own; `rates` overrides rates for this call ({"labour": 45}): each id
        one the models read (cost_rates lists them) or a material price (fdm.material.<KEY>, cnc.stock.<KEY>,
        im.resin.<KEY>, lpbf.powder.<KEY>, sheet.material.<KEY>), each a number >= 0, else refused; a rate no line
        read is named in the notes (a PETG price under fdm.material.PLA changes nothing: cost in PETG with
        options.fdm.material). `options` per process, the whole list: {"fdm": {"material": PLA, PETG, ABS, ASA, TPU,
        PA, PA-CF, PC, ...}, "cnc": {"tool_d", "axes", "material" ("metal"/"plastic" or a stock), "stock": AL-6061,
        AL-7075, STEEL, STAINLESS, BRASS, POM, PEEK, ...}, "injection": {"resin", "cavities" (whole, >= 1), "pull",
        "resin_price", "mould": "model" (default) | "low" | "typical" | "high" (the published range)}, "sheet_metal":
        {"sheet": flat_pattern options}}; other processes take none, and a flat option ({"resin": "PC"}) or an unknown
        key is refused. The table prices each common material of each process (cost_rates lists them, each sourced
        and dated); a material without a published price is not counted and says what to set. Sheet metal is priced by the design's own metal
        (aluminium grades, steel; any other metal only at your shop's sheet.material.<KEY>, else not counted).
        A line without a value has amount null and `needs`: it is left out of the totals (not_counted), never
        guessed. `sensitivity` ranks the inputs that move cost per part most. full=true returns every input with its
        source."""
        st = studio()
        def go():
            p = st.load(project)
            if not process and not quantities:
                from . import cost
                given = {"price_per_kg": price_per_kg, "kwh_price": kwh_price, "watts": watts, "machine_rate_per_h": machine_rate_per_h}
                out = cost.project(st, p, copies, given)
                out.pop("prefs", None)
                return _doc(st, project, "cost", out)
            from . import costing
            r = costing.estimate(st, p, process or "fdm", quantities, options, shop or None, currency or None, rates)
            return _doc(st, project, f"cost_{process or 'fdm'}", r if full else costing.brief(r))
        return await _run(go)

    @mcp.tool(annotations=RO)
    async def cost_compare(project: str, processes: list | None = None, quantities: list | None = None,
                           options: dict | None = None, shop: str = "", currency: str = "", rates: dict | None = None,
                           variants: list | None = None, full: bool = False) -> dict:
        """Compare cost per part against quantity across processes. Default: every printing technology, CNC and
        moulding, plus sheet metal for a sheet part. Returns the cheapest process at each quantity, `switches` (where
        the cheapest changes, e.g. "Injection moulding costs less per part than FDM printing from about 628 parts")
        and every pairwise crossover, each with its arithmetic (ΔF / ΔV) and the evidence of the lines it rests on.
        Crossovers use counted lines only; a process with lines not counted says which. Purchased parts are listed
        apart. Same rates, shops and options as estimate_cost (options.fdm.material, options.cnc.stock,
        options.injection.resin cost each process in the material asked). A quote-style estimate, not a quote.
        Also returns `sensitivity` (each rate and estimated driver moved by a span set by its evidence, the mould by
        the published range; which inputs change cost per part and the crossovers most) and writes, in the design's
        outputs folder: the report (.md), the lines (.csv), the cost-per-part curve (curve.csv, and curve.png with
        the crossovers marked and the published mould range as a band) and the sensitivity table (sensitivity.csv).
        When the part fails moulding checks, `redesign` says what to change (core thick sections to an even wall,
        draft, undercuts) and how to cost the changed part: build it as its own design (you design it), then
        `variants`: ["<design id>"] (or [{"project": id, "processes": [...]}]) costs it on the same curve, keyed
        "<process>@<id>", with its crossovers against this part's processes. While no variant is costed, `next.do`
        says to design that variant yourself and cost it before you reply. CNC is costed at a job shop's fully
        burdened rate (machine and operator) with its published range, stock at a whole plate's price per kg, and the
        setups and tools from the current CAM plan (else from the directions that reach the part); FDM labour is the
        check plus support removal by the measured overhang."""
        st = studio()
        def go():
            from . import costing
            r = costing.compare(st, st.load(project), processes, quantities, options, shop or None, currency or None, rates,
                                variants=variants)
            files = r.get("files") or {}
            extra = {e: files[k] for k, e in (("curve_csv", "curve.csv"), ("curve_png", "curve.png"),
                                             ("sensitivity_csv", "sensitivity.csv")) if files.get(k)}
            return _doc(st, project, "cost_compare", r if full else costing.brief(r), extra=extra)
        return await _run(go)

    @mcp.tool()
    async def cost_rates(action: str = "list", shop: str = "", label: str | None = None, currency: str | None = None,
                         rates: dict | None = None, fx: dict | None = None, part_prices: dict | None = None,
                         activate: bool = False) -> dict:
        """Read or set the rates the cost models use. action "list": every rate as the shop resolves it (value,
        unit, evidence sourced|specified|assumed|missing, source with URL, date and quote), the published value beside
        the shop's own, the exchange rates and the sources. action "set": change a shop (created when new): label,
        currency (ISO code), rates {id: value} (null forgets an override, so the published rate applies again),
        fx {"USD": 1.1} (units of that currency per 1 EUR), part_prices {designation: price} for purchased parts,
        activate=true makes it the shop costs use. action "delete": remove a shop. Set only numbers the person gave
        you; they are recorded as specified. Never set a rate or a price they did not give."""
        st = studio()
        def go():
            from .costing import rates as cr
            if action == "list":
                return cr.listing(st.cfg, shop or None)
            if action in ("set", "delete"):
                cr.update_shop(st.cfg, shop, label, currency, rates, fx, activate, delete=action == "delete",
                               part_prices=part_prices)
                return cr.listing(st.cfg, None if action == "delete" else (shop or None))
            raise StudioError('action is "list", "set" or "delete".')
        return await _run(go)

    @mcp.tool(annotations=RO)
    async def plate_plan(project: str, write_3mf: bool = False, copies: int = 1) -> dict:
        """Plan the plates. How the design's printed parts go onto plates: each part as it lies on its own (orientation, size, material),
        the plates they are packed onto when the design does not fit one plate (or its parts differ in material), parts
        too big for the plate (with their size against the bed and what would make them fit), and per plate the
        slicer's time and filament when it has been sliced. Computed by FORM from bounding boxes, with the gap, the
        brim's room and the bed's excluded zones; each plate is sliced on its own. Needs current checks (run_pipeline).
        write_3mf=true also writes the plates (of `copies` of the design) as a 3MF in the form the design's slicer reads
        as several plates (Bambu/Orca: one file; PrusaSlicer 2.9+: one file per 9 plates) under the project's folder:
        export.files."""
        _need_printing()
        st = studio()
        def go():
            from . import plates
            p = st.load(project)
            out = plates.for_project(st, p)
            extra = {}
            if write_3mf:
                out["export"] = plates.write_3mf(st, p, st.dir(project) / "artifacts" / "side" / "plates-3mf", max(1, copies))
                fs = [Path(f) for f in (out["export"] or {}).get("files") or [] if Path(f).is_file()]
                got = _deliver(st, project, "plates", None, fs, subdir="plates", source="plate_plan 3MF",
                               rev=int(p["head"]))         # the plates' 3MF beside the plan in the outputs folder
                if isinstance(got, dict):
                    out["export"]["output_files"] = got["files"]
            return _doc(st, project, "plate_plan", out, extra=extra)
        return await _run(go)

    @mcp.tool()
    async def set_part_print(project: str, part: str, orientation: str | None = None, material: str | None = None,
                             color: str | None = None, layer_mm: float | None = None, ctx: Context = None) -> dict:
        """Set one part's print settings. Print settings for one printed part of a multi-part design (part ids from plate_plan): orientation (a named
        one, a "down:x,y,z" id, or "auto" for the best-ranked way for that part alone), material (PLA, PETG, TPU, ...;
        parts in different materials go on different plates, each sliced with its own filament), color ("#rrggbb"),
        layer_mm (this part's layer height, 0.04 to 0.4 mm; 0 clears it: a part with its own layer height goes on its
        own plate, sliced with it, and the plates 3MF carries it on the object). "" clears a setting. Checks and slice
        go stale; the pipeline runs again."""
        st = studio()
        def go():
            st.set_part(project, part, by=_origin(ctx).replace("agent:", "") or "agent",
                        orientation=orientation, material=material, color=color, layer=layer_mm)
            return None
        await _run(go)
        await _pipeline_after(st, project, wait=True)          # the plates are read from the checks
        return await _run(lambda: __import__("form.plates", fromlist=["for_project"]).for_project(st, st.load(project)))

    @mcp.tool(annotations=RO)
    async def pack_plate(project: str, copies: int = 1, spacing_mm: float | None = None) -> dict:
        """Pack copies on a plate. Do `copies` of this design fit on one plate? Bounding-box packing with a gap (default 6 mm) and 90° turns,
        on the selected printer's bed. Returns the layout, the most copies this packer can place, and `plates`: the
        copies on as many plates as they take (never off a plate). Computed by FORM; plate_plan(write_3mf=true,
        copies=N) writes them as a 3MF and open_in_slicer(copies=N) slices every plate."""
        _need_printing()
        st = studio()
        def go():
            from . import packing
            return packing.project(st, st.load(project), copies, spacing_mm)
        return await _run(go)

    # ---- Blender (optional): illustrative renders ---------------------------------------------
    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True,
                                          open_world_hint=False), structured_output=False)
    async def render_photo(project: str, preset: str = "studio", material: str = "matte", color: str | None = None,
                           fast: bool = False, layer_lines: bool = True, view: str = "iso",
                           azimuth: float | None = None, elevation: float | None = None, zones: bool = True,
                           ctx: Context = None) -> list:
        """Render a photo-real image. A realistic-looking render of the current revision's exported STL, made by Blender headless (if installed).
        preset: studio (soft box, light backdrop) | desk (wooden desk) | dark (graphite, rim light).
        material: matte (PLA) | petg (gloss) | silk (silk PLA) | gloss (paint, clear coat) | carbon (carbon twill,
        clear coat) | smoke (smoked polycarbonate) | rubber | metal. color: hex, e.g. "#3d6fb6"; by default the design's
        colour (set_appearance, else its material's), else #eeece6.
        view: iso | front | back | left | right | top | three_quarter | three_quarter_back, or azimuth/elevation in
        degrees (azimuth from +X toward +Y, as in render: "front" looks from -Y, so a product facing +X shows its face
        at azimuth 0). Render a styled product from at least three angles before you judge it.
        zones: when the design declares appearance() (material zones: a smoked visor, rubber trim, a carbon shell),
        each zone gets its own material and colour, over the design's colour; the rest takes material/color.
        layer_lines draws faint lines at the slicer's layer height when a process preset is selected.
        fast=True uses EEVEE instead of Cycles. Without a GPU (a VM, a software display adapter) it renders with
        Cycles on the CPU, and a crash on the GPU renders again on the CPU; the result's device says which.
        Cached per geometry and settings; the render is delivered to the design's outputs folder (outputs/images/),
        one file per view, preset and material. This is an illustration with
        invented light and material, not a photo of a print: never present it as evidence of anything."""
        st = studio()
        from . import photo
        m = await _run(lambda: photo.render(st, st.load(project), preset, material, color, fast, layer_lines,
                                            view=view, azimuth=azimuth, elevation=elevation, use_zones=zones))
        f = st.dir(project) / "artifacts" / "photo" / m["file"]
        from . import outputs                         # the render where the person finds it (outputs/images/)
        look = "_".join(str(x) for x in (m.get("view") or view, preset, material))
        got = await _run(lambda: _deliver(st, project, f"photo_{outputs.safe(look)}", None, {f.suffix: f},
                                          subdir="images", source="render_photo (Blender)", rev=m.get("rev")))
        act(project, "look", f"Rendered in Blender ({m['preset_label']}, {m['finish_label']})", ctx)
        lh = m["layer"]
        caption = (f"{m['label']}. r{m['rev']:02d}, {m['preset_label']} · {m['finish_label']} {m['color']}, "
                   f"{m['engine']} on {m['device']}, {m['samples']} samples, Blender {m['blender']}"
                   + (f", layer lines at {lh['mm']:g} mm ({lh['note']})" if lh.get("mm") else "")
                   + f", view {m.get('view', 'iso')}"
                   + ("; zones " + ", ".join(f"{'+'.join(z['features'][:3])}: {z['finish'] or material}"
                                             for z in m["zones"]) if m.get("zones") else "")
                   + (" (cached)" if m.get("cached") else f", {m['seconds']:.0f} s") + f". File: {f}. "
                   + outputs.delivered_line(got))
        return [Image(path=f), caption]

    # ---- design tools: variants, share card, revision history (form/variants.py, form/share.py) ----
    @mcp.tool(annotations=RW)
    async def save_variant(project: str, name: str, values: dict[str, float] | None = None, rev: int | None = None,
                           note: str = "", ctx: Context = None) -> dict:
        """Save a named variant of the design ("Travel version", "Thick walls"): a complete set of parameter values kept
        in the project next to the revisions. values are changes on top of the head (or of rev); leave them out to save
        the head (or rev) as it is. The candidate is built before it is saved; saving a name again replaces it. Nothing
        is committed: promote a variant in Form Studio or with `form variants promote`."""
        st = studio()
        from . import variants
        v = await _run(lambda: variants.save(st, st.load(project), name, values, rev, note, _origin(ctx).replace("agent:", "") or "agent"))
        act(project, "variant", f"Saved variant “{v['name']}”", ctx)
        return v

    @mcp.tool(annotations=RO)
    async def list_variants(project: str) -> dict:
        """List variants. The head and every saved variant side by side: size and volume (computed), print time and grams (simulated,
        only when the variant is a revision with a current slice), fit yield (modelled), checks, and each variant's
        differences from the head."""
        st = studio()
        from . import variants
        return await _run(lambda: variants.board(st, st.load(project)))

    @mcp.tool(annotations=RO, structured_output=False)
    async def share_card(project: str, picture: str = "model", ctx: Context = None) -> list:
        """Make a share card image. A 1600 x 900 share image of the head revision: the part with dimension lines, its name, size and volume
        (computed), print time and grams (simulated; only if the slice is current), checks, the revision and
        "Designed with FORM". picture: "model" (kernel geometry) or "photo" (the newest current Blender render, an
        illustration). The card states only what FORM knows; it is not evidence of a print. The card is delivered to
        the design's outputs folder (outputs/images/)."""
        st = studio()
        from . import share
        c = await _run(lambda: share.card(st, st.load(project), picture=picture))
        from . import outputs                         # the card where the person finds it (outputs/images/)
        got = await _run(lambda: _deliver(st, project, "share_card", None, {Path(c["file"]).suffix: c["file"]},
                                          subdir="images", source="share_card", rev=c.get("rev")))
        act(project, "look", "Made the share card", ctx)
        rows = "; ".join(f"{r['k']}: {r['v']}" + (f" [{r['tag']}]" if r["tag"] else "") for r in c["facts"]["rows"])
        return [Image(path=c["file"]), f"Share card for {c['facts']['name']} r{c['rev']:02d}. {rows}. File: {c['file']}. "
                + outputs.delivered_line(got)]

    # ---- project housekeeping: rename, duplicate, delete (Studio.rename_project and friends) ----
    @mcp.tool(annotations=RW)
    async def rename_project(project: str, name: str, ctx: Context = None) -> dict:
        """Change a project's display name (up to 80 characters). The project id stays the same, so links, files and
        releases keep working. Returns the project's summary: id, name, recipe, head, revisions, updated, approved_rev."""
        st = studio()
        row = await _run(st.rename_project, project, name)
        act(project, "project", f"Renamed to “{row['name']}”", ctx)
        return row

    @mcp.tool(annotations=RW)
    async def duplicate_project(project: str, name: str | None = None, ctx: Context = None) -> dict:
        """Copy a project with its revisions, variants and built outputs under a new id (from the new name; default
        "<old name> copy"). The copy is not approved: approvals and release folders belong to the original and are not
        copied. Returns the new project's summary; use its id from then on."""
        st = studio()
        row = await _run(st.duplicate_project, project, name)
        act(row["id"], "project", f"Copied from {project} as “{row['name']}”", ctx)
        _made(row["id"], "duplicate_project")
        return row

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False))
    async def delete_project(project: str, ctx: Context = None) -> dict:
        """Delete a project by moving its whole folder to the trash folder inside the projects folder
        (<projects folder>/.trash/<id>-<UTC time>). Nothing is erased, and moving the folder back restores it, but the
        project disappears from FORM. Ask the user first and only call this after they said yes to deleting this
        project. Returns {ok, id, trash}: tell the user the trash path. Outside Form Studio's chat, a client with
        its own forms (MCP elicitation) asks the person to confirm first; declined: {ok: false, refused}."""
        from . import elicit
        st = studio()
        if elicit.available(ctx):
            def who():
                pid = st._pid(project)
                if not (st.dir(pid) / "project.json").exists() and not (st.dir(pid) / "project.json.bak").exists():
                    raise StudioError("Unknown project.", status=404)
                try:
                    return pid, st.load(pid).get("name") or pid
                except Exception:
                    return pid, pid
            pid, name = await _run(who)
            r = await elicit.form(ctx, "confirm", elicit.delete_message(name, pid, st.root / ".trash"),
                                  elicit.CONFIRM_DELETE)
            if elicit.pending(r):
                return r
            if r is not None and not (r.accepted and r.content.get("confirm") is True):
                return {"ok": False, "id": pid, "refused": "The person did not confirm deleting this project.",
                        "note": "Nothing was moved. Do not ask again unless the person brings it up."}
        res = await _run(st.delete_project, project)
        act(None, "project", f"Moved {project} to the trash folder", ctx)
        return res

    # ---- printers: every printer the user set up in any installed slicer (engine workstream, form/printers.py) ----
    @mcp.tool(annotations=RO)
    async def list_printers(project: str | None = None, printer: str | None = None) -> dict:
        """List printers. Every printer set up in every installed slicer (the user's own presets and the system printers they enabled),
        with slicer, bed size and nozzle, plus the default printer. With `project`: which printer that design uses and
        why (its own choice, the default, or the slicer's selection). With `printer` ("<kind>:<printer name>", the id from
        this list): the filaments and processes that printer can use."""
        def go():
            from . import printers
            st = studio()
            if printer:
                kind, _, name = printer.partition(":")
                try:
                    return printers.options(st.cfg, kind, name)
                except printers.PrinterError as e:
                    raise StudioError(e.message, e.hint)
            out = printers.inventory(st.cfg)
            if project:
                out["project"] = {"id": project, **st.printer_state(st.load(project))}
            return out
        return await _run(go)

    @mcp.tool()
    async def choose_printer(printer: str, project: str | None = None, filament: str = "", process: str = "",
                             default: bool = False, ctx: Context = None) -> dict:
        """Use a printer for one design (`project`) or as the default for designs without their own choice
        (`default=True`, written to studio.toml after a backup). `printer` is an id from list_printers ("bambu:Bambu Lab
        A1 mini 0.4 nozzle"); "" with a project clears its choice. Filament and process default to what the slicer would
        pick for that printer. Slicing and the bed-size and nozzle checks follow the choice; the slice goes stale.
        Ask the user which printer before calling this."""
        _need_printing()
        def go():
            from . import printers
            st = studio()
            choice = None
            if printer:
                kind, _, name = printer.partition(":")
                choice = {"kind": kind, "machine": name, "filament": filament, "process": process}
            if default:
                try:
                    done = printers.set_default(st.cfg, choice)
                except Exception as e:
                    raise StudioError(str(getattr(e, "message", e)), getattr(e, "hint", ""))
                st.slicer_info(refresh=True)
                return {"default": done["default"], "path": done["path"], "backup": done["backup"]}
            if not project:
                raise StudioError("Give a project, or default=True.")
            return st.set_printer(project, choice, by=_origin(ctx).replace("agent:", "") or "agent")
        res = await _run(go)
        act(project, "printer", f"Printer: {printer or 'default'}", ctx)
        return res

    # ---- talking with the person (chat workstream): ask_user, suggest_replies ---------------------------------
    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
    async def ask_user(question: str, choices: list[str] | None = None, multi_select: bool = False,
                       allow_text: bool = True, why: str = "", kind: str = "question", ctx: Context = None) -> dict:
        """Ask the person one question and wait for the answer. Use it only when the answer changes the design
        and you cannot find it yourself: a measurement that sets a fit or a load, or an intent you cannot tell
        apart (which device, which side opens). At most a few questions per task; ask them one at a time.
        choices: up to 8 short options shown as buttons (multi_select lets the person pick several);
        allow_text lets them type their own answer; why: one line on what the answer changes.
        kind="confirm" shows an approval card (choices default to Yes / No) before an action the person
        should agree to. Returns {answered, answer, choices, text} or, when nobody answered, {answered: false,
        reason, note}: then continue with safe assumptions marked assumed. Outside Form Studio's chat the question
        is shown in your client's own form when it supports one (MCP elicitation); otherwise nobody can answer
        here and the result tells you to ask in your own interface."""
        from . import ask as ask_mod
        from . import elicit
        try:
            q = ask_mod.question(question, choices, multi_select, allow_text, why, kind)
        except ask_mod.AskError as e:
            raise ToolError(str(e))
        return await elicit.ask(ctx, q)

    @mcp.tool(annotations=RW)
    async def ask_measurement(project: str, param: str, question: str, where: str = "", unit: str = "mm",
                              tolerance_mm: float | None = None, diagram: dict | None = None, image: str | None = None,
                              mark: list[float] | None = None, ctx: Context = None) -> dict:
        """Ask the person to measure one dimension of the design, and wait. Form Studio shows a measurement card:
        the question, where to measure (where, e.g. "across the widest part of the phone, without the case"), the
        precision that matters (tolerance_mm), a diagram ({"shape": "box"|"cylinder"|"hole"|"gap"|"thickness",
        "axis": "x"|"y"|"z"|"d"}) and optionally a picture: image is an absolute path to a PNG or JPEG (a render, or
        the person's photo) with mark = [x0, y0, x1, y1] (0..1) outlining where to measure. The person types the
        number and says how they measured it (calipers, ruler, tape, or estimate). The answer becomes a new revision
        of the design with provenance measured (calipers sigma 0.05 mm, ruler 0.5, tape 1.0) or, for an estimate,
        assumed. One question at a time. Returns {answered, value, unit, method, source, rev}; when nobody answered,
        {answered: false, reason, note}. Outside Form Studio's chat it is asked in your client's own form when it
        supports one (value, calipers / ruler / datasheet, or skipped; a datasheet value is recorded as specified);
        otherwise it tells you to ask in your own interface."""
        from . import ask as ask_mod
        from . import elicit, start
        import os as _os
        import shutil as _sh
        st = studio()

        def check():
            p = st.load(project)
            head = st.rev(p)
            if param not in head["values"]:
                raise StudioError(f"“{param}” is not a parameter of {project}.", "get_project lists the parameters.")
            try:
                spec = st.recipe(p).spec(param)
                bounds = (float(spec.min), float(spec.max))
            except Exception:
                bounds = (None, None)
            return head["values"][param], bounds
        current, (lo, hi) = await _run(check)
        folder = _os.environ.get(ask_mod.ENV_DIR)
        qid = ask_mod.new_id()
        ext = None
        if image:
            src = Path(image).expanduser()
            ext = src.suffix.lower().lstrip(".")
            if not src.is_absolute() or not src.is_file() or ext not in ("png", "jpg", "jpeg"):
                raise ToolError("image must be the absolute path of a PNG or JPEG file.")
        try:
            q = ask_mod.measure_question(question, project, param, where, unit, tolerance_mm, diagram,
                                         f"{qid}.{ext}" if ext else None, mark, current)
        except ask_mod.AskError as e:
            raise ToolError(str(e))
        if not folder:
            r = await elicit.form(ctx, "measurement", elicit.measurement_message(q), elicit.measurement_schema(q, lo, hi))
            if r is None:
                return {**ask_mod.unreachable(q), "param": param, "current": current, "where": q["where"]}
            if elicit.pending(r):
                return r
            got = elicit.measurement_reply(q, r, lo, hi)
            if isinstance(got, dict):
                return got
            rec = await _run(elicit.record_measurement, st, project, param, *got)
            return elicit.measurement_result(q, rec)
        Path(folder).mkdir(parents=True, exist_ok=True)
        if ext:
            _sh.copyfile(Path(image).expanduser(), Path(folder) / f"{qid}.{ext}")   # before the question appears
        timeout = ask_mod.timeout_from_env()
        ask_mod.post(Path(folder), q, timeout, qid=qid)
        st_, extra = await elicit.wait_folder(Path(folder), qid, timeout)
        res = ask_mod.measure_result(q, st_, extra)
        if res.get("answered") and res.get("value") is not None and not res.get("rev") and res.get("method"):
            # answered where nothing committed it (a terminal): record it here, the same way the app does
            rec = await _run(start.apply_measurement, st, project, param, res["value"], res["method"])
            res = {**res, "rev": rec["rev"], "source": rec["source"],
                   "note": ask_mod.measure_result(q, st_, {**(extra or {}), **rec})["note"]}
        return res

    # ---- concepts first (form/concepts.py) --------------------------------------------------------------------
    @mcp.tool(annotations=RW)
    async def propose_concepts(name: str, concepts: list[dict], brief: str = "", group: str | None = None,
                               run: bool = True, ctx: Context = None) -> dict:
        """Propose concepts. For a new idea: build 2-4 genuinely different concepts as real designs, so the person can pick one.
        concepts: [{"title": short name, "rationale": one line on the approach, "source": design code as for
        create_design (see design_guide), "language": "python", "values": {...} or null, "material": "PETG" | "AL-6061" | ...
        (optional; set_appearance's keys)}]. Give each concept the material it would be made in: its card shows the mass
        (computed on the B-rep in that material; without one a print concept is shown in PLA, marked assumed). Make them different
        structural approaches (how it holds, mounts, opens), not size variants. When the request names a material,
        finish or texture ("in carbon", "wooden"), every concept carries its look: an appearance() zone in each source
        (e.g. {"features": [...], "finish": "carbon", "color": "#2a2c30"}); the full mesh texture comes after the pick.
        A concept that declares no look gets the asked look's colour on the design. Each becomes its own project
        ("<name> · A", "· B", ...). A concept that fails to build comes back in "failed" with its error; the others are
        kept. group: an open group's id to add concepts to (at most 6 in a group), e.g. one mixed concept when the
        person asks for "the base of A with the hook of C". With run=True each is exported and checked.
        Returns the board: {id, name, state, members: [{project, letter, title, rationale, numbers}], failed};
        numbers: size, volume, mass_g with its material and how it is known."""
        from . import concepts as concepts_mod
        st = studio()
        by = _origin(ctx).replace("agent:", "") or "agent"
        act(None, "design", f"Building concepts for {name}", ctx)
        from . import conversations
        # concepts this conversation proposes while its own group is open join that group: one picker, never two
        res = await _run(concepts_mod.create, st, name, concepts, brief, group, None, by, conversations.env_conversation())
        if run:
            jobs = [st.run(m["project"]) for m in res["members"] if not m.get("trashed") and not m.get("error")]
            t0 = time.time()
            for j in jobs:
                await _wait_job(st, j, max(1.0, 60 - (time.time() - t0)))
            res = {**await _run(concepts_mod.board, st, res["id"]), "failed": res["failed"]}
        _made(None, "propose_concepts", role="concept", group=res["id"])
        for m in res.get("members") or []:              # each concept is listed, not put in front: the person picks
            if m.get("project") and not m.get("trashed"):
                _made(m["project"], "propose_concepts", role="concept", group=res["id"])
        res["note"] = ("Stop here and let the person pick in Form Studio's concepts view. A pick there runs this "
                       "conversation again with \"Picked <letter>. Continue with the rest of the request\": then finish "
                       "the request on the picked design. If they pick in words, call pick_concept(group, project) and "
                       "carry on in the same reply. If they ask for a mix (\"the base of A with the hook of C\"), call "
                       "propose_concepts(name, [one mixed concept], group=\"" + res["id"] + "\").")
        return res

    @mcp.tool(annotations=RW)
    async def pick_concept(group: str, project: str, keep_others: bool = False, ctx: Context = None) -> dict:
        """Pick a concept. The person picked a concept (in words; in the app they pick on the board). The picked project takes the
        group's name, records the choice and becomes the conversation's design; the other concepts stay as its alternatives
        (in its family, never separate designs) unless keep_others keeps them as designs of their own.
        Then carry on with the rest of the request on the picked design (edit_design) in the same reply. Only call this
        when the person said which one."""
        from . import concepts as concepts_mod
        st = studio()
        res = await _run(concepts_mod.pick, st, group, project, keep_others, _origin(ctx).replace("agent:", "") or "agent")
        _made(project, "pick_concept", group=group)
        if not res.get("already"):                     # the agent picked: it carries on itself (no second run is started)
            res["next"] = ("Continue with the rest of the request on " + project + " now: what the concept left out "
                           "(material, finish or texture, holes, sizes, features), with edit_design. Do not propose "
                           "concepts again.")
        return res

    @mcp.tool(annotations=RW)
    async def dismiss_concepts(group: str, keep: str = "all", ctx: Context = None) -> dict:
        """Dismiss concepts. The person wants none of the concepts picked: close the group without a pick. keep="all" keeps every
        concept as an ordinary design; keep="none" moves them all to the trash (recoverable). Only call this when
        the person said so."""
        from . import concepts as concepts_mod
        st = studio()
        return await _run(concepts_mod.dismiss, st, group, keep, _origin(ctx).replace("agent:", "") or "agent")

    @mcp.tool(annotations=RO)
    async def list_concepts(group: str = "") -> dict:
        """List concepts. Open concept groups ({groups: [...]}, newest first), or one group's board with group=<id>."""
        from . import concepts as concepts_mod
        st = studio()
        if group:
            return await _run(concepts_mod.board, st, group)
        return {"groups": await _run(concepts_mod.groups, st, "open")}

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
    async def suggest_replies(options: list[str]) -> dict:
        """Offer up to 3 short follow-up messages the person might send next (each under 80 characters, written
        as the person would say it, e.g. "Make the walls 2 mm"). Form Studio's chat shows them as buttons under
        your reply. Optional: the buttons never replace the answer. Write the whole answer first (what you made, the
        key numbers, the files, what is open), then call this at most once, last, and write nothing after it."""
        from . import ask as ask_mod
        opts = ask_mod.clean_suggestions(options)
        return {"shown": opts, "note": "Shown as buttons under your reply when this runs in Form Studio's chat. If your "
                "answer is already written above, you are done: write nothing more (no second copy of it, no summary, "
                "no line about the buttons). Only if you have not yet said what you made, the key numbers and what is "
                "open, write that now, once."}

    @mcp.tool(annotations=RO)
    async def get_result(id: str, path: str = "", offset: int = 0, limit: int = 20000) -> dict:
        """Read the rest of a summarised result. A result over about 20,000 characters comes back as a summary with
        result_id; every shortened list, text or object in it names the get_result call that reads it in full.
        path: where in the result, keys and list indexes joined by dots ("steps.3", "report.rows.12.status"); empty:
        the whole result. A long text or list is read a page at a time: offset (characters of a text, items of a
        list) and limit; next_offset is where the next page starts. A poll that answers with what changed names its
        full result the same way. Results are kept for this session (the last 64)."""
        from . import mcp_budget
        try:
            return mcp_budget.read(id, path, offset, limit)
        except KeyError as e:
            raise ToolError(f"No result “{id}”{'' if str(e.args[0]) == id else ' at that path: ' + str(e.args[0])}."
                            "\nHint: Use the result_id and the paths the summary names; results are kept for this "
                            "session only, so call the tool again for an older one.") from None

    @mcp.tool(annotations=RO, description=(
        "Load a pack of tools. Only a core of the tools may be listed at first (the toolset); load a pack when the "
        "work needs it: pack is one name, several joined by commas, or \"all\". Tools the instructions name and the "
        "calls a route returns name their pack. Packs:\n" + mcp_toolsets.packs_text()))
    async def load_tools(pack: str, call: str = "", args: dict[str, Any] | None = None, ctx: Context = None):
        if call:                                      # a client that keeps its first tool list calls through here
            return await _call_through(pack, call, args, ctx)
        names = [x for x in (pack or "").replace(" ", ",").split(",") if x]
        bad = [n for n in names if not mcp_toolsets.resolve(n)]
        if bad or not names:
            raise ToolError(f"Unknown pack {', '.join(bad) or '(none)'}.\nHint: one of {', '.join(mcp_toolsets.PACKS)}, "
                            "or all.")
        shown = S.get("toolset")
        if shown is None:
            return {"loaded": "all", "note": "Every tool is already listed."}
        before = set(shown)
        packs = [mcp_toolsets.resolve(n) for n in names]
        if "all" in packs:
            S["toolset"] = None
            added = sorted({t.name for t in mcp._tool_manager.list_tools()} - before)
        else:
            for p in packs:
                if p in mcp_toolsets.PACKS:
                    shown |= set(mcp_toolsets.PACKS[p][1])
            added = sorted(shown - before)
        if added and ctx is not None:                 # clients that refresh on list_changed see them at once
            for send in (lambda: ctx.session.send_tool_list_changed(), lambda: ctx.notify_tools_changed()):
                try:
                    await send()
                except Exception:                     # noqa: BLE001 - a client that does not listen
                    pass
        out = {"loaded": packs, "added": _tool_lines(added) if "all" not in packs else added,
               "note": ("Listed now; call them by name. A client that does not show them yet: "
                        "load_tools(pack, call=<tool>, args={...}) calls one.") if added else "Already listed."}
        return out

    def _tool_lines(names: list) -> list:
        """Each tool as its name, what it does (the first sentence) and its arguments (* required)."""
        by = {t.name: t for t in mcp._tool_manager.list_tools()}
        out = []
        for n in names:
            t = by.get(n)
            if t is None:
                continue
            props = (t.parameters or {}).get("properties", {})
            req = set((t.parameters or {}).get("required", []))
            first = " ".join((t.description or "").split()).split(". ")[0][:160]
            out.append(f"{n}({', '.join(k + ('*' if k in req else '') for k in props)}): {first}")
        return out

    async def _call_through(pack: str, call: str, args, ctx):
        names = {t.name for t in mcp._tool_manager.list_tools()}
        if call not in names or call in ("load_tools",):
            raise ToolError(f"No tool “{call}”.\nHint: load_tools(pack) lists a pack's tools by name.")
        shown = S.get("toolset")
        p = mcp_toolsets.pack_of(call)
        if shown is not None and p:
            shown |= set(mcp_toolsets.PACKS[p][1])
        tool = next(t for t in mcp._tool_manager.list_tools() if t.name == call)
        props = set(((tool.parameters or {}).get("properties") or {})) - {"ctx"}
        if args is not None and not isinstance(args, dict):
            raise ToolError(f"load_tools args must be an object of {call}'s arguments, not {type(args).__name__}.")
        unknown = [k for k in (args or {}) if k not in props]
        if unknown:                                   # strict: a key the called tool does not take is refused
            import difflib
            parts = []
            for k in unknown:
                near = difflib.get_close_matches(str(k), sorted(props), n=1, cutoff=0.5)
                parts.append(f"{k!r}" + (f" (did you mean {near[0]!r}?)" if near else ""))
            raise ToolError(f"load_tools args: {call} has no argument{'s' if len(unknown) > 1 else ''} "
                            f"{', '.join(parts)}; nothing was called.\nHint: {call} takes "
                            f"{', '.join(sorted(props)) or 'no arguments'}.")
        res = await mcp.call_tool(call, dict(args or {}), ctx)
        if getattr(res, "is_error", False):
            raise ToolError(" ".join(getattr(b, "text", "") for b in res.content) or f"{call} failed.")
        return list(res.content)

    # ---- home workstream: starters, recipe library, archives (form/starters.py, recipe_lib.py, bundle.py) ----
    def _home(fn, *a, **kw):
        from .home_api import _call
        return _call(fn, *a, **kw)

    @mcp.tool(annotations=RO)
    async def list_starters() -> dict:
        """List starter ideas. Ideas for what this person might design next, ranked from what they already design (the building blocks
        and kinds of part in their projects, their printer and material, what they pinned or used):
        {prompts: [{id, text, source, pinned}], briefs: [...]}. Offer them as suggestions when the person asks what to
        make; they edit the list with `form starters`."""
        from . import starters
        st = studio()
        return await _run(starters.for_studio, st)

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    async def recipe_library(q: str = "", section: str = "", tag: str = "") -> dict:
        """Search the recipe library: built-in recipes and recipes the person installed ("mine"), to find a building
        block to start a design from. section: builtin | mine. Recipes are internal building blocks: use one when it
        fits, but do not offer the library to the person. Installing code is the person's decision and happens only
        with `form recipes install`, after they review the source and its SHA-256."""
        from . import recipe_lib
        st = studio()
        def go():
            lib = recipe_lib.everything(st.root, st.recipes.builtins())
            return {"recipes": recipe_lib.search(lib["items"], q, section, tag)}
        return await _run(go)

    # ---- recipe sharing (form/recipe_share.py): packages are written locally; nothing is posted ----
    @mcp.tool(annotations=RW)
    async def export_recipe(recipe: str, path: str | None = None, ctx: Context = None) -> dict:
        """Write an installed ("mine") recipe as one .formrecipe file: its code, meta.json (parameters, author, tags,
        the code's SHA-256) and preview.png drawn from a real build at its defaults. Returns {file, bytes, sha256}.
        Nothing is uploaded; the person shares the file however they like."""
        from pathlib import Path as _P

        from . import recipe_share
        st = studio()
        out = _P(path).expanduser() if path else st.root / "shared-recipes"
        if not path:
            out.mkdir(parents=True, exist_ok=True)
        return await _run(_home, recipe_share.export, st, recipe, out)

    @mcp.tool(annotations=RW)
    async def design_as_recipe(project: str, title: str = "", summary: str = "",
                               ranges: dict[str, list[float]] | None = None) -> dict:
        """Turn a design's current code into a recipe whose defaults are the design's values; ranges narrow a
        parameter's range ({key: [min, max]}, never wider than the code's own). It is built once and compared with the
        design (check.same_volume). Returns the code and its SHA-256 for the person to review; installing it is their
        decision, in the app or with `form recipes derive <project> --install --sha256 <hex>`."""
        from . import recipe_share
        st = studio()
        rg = {k: (v[0], v[1]) for k, v in (ranges or {}).items() if len(v) == 2}
        d = await _run(_home, recipe_share.derive, st, project, title, summary, rg)
        return {k: d[k] for k in ("title", "summary", "kind", "sha256", "source", "check", "param_list", "problems")}

    @mcp.tool(annotations=RW)
    async def export_project(project: str, path: str | None = None, conversations: bool = True, ctx: Context = None) -> dict:
        """Write the project, its conversations and the code its revisions were built from to one .formstudio file
        (default: <projects folder>/<project>.formstudio). Returns {file, bytes}. Nothing is uploaded."""
        from pathlib import Path as _P

        from . import bundle
        st = studio()
        f = await _run(_home, bundle.export_project, st, project, _P(path).expanduser() if path else None, conversations)
        act(project, "project", f"Exported to {f.name}", ctx)
        return {"file": str(f), "bytes": f.stat().st_size}

    @mcp.tool(annotations=RW)
    async def import_project(path: str, ctx: Context = None) -> dict:
        """Import a .formstudio or .formproj archive (or a conversation .json) from an absolute path. The archive is
        checked first; a project or conversation id that already exists gets a new one. Returns the new ids."""
        from pathlib import Path as _P

        from . import bundle
        st = studio()
        res = await _run(_home, bundle.import_file, st, _P(path))
        if res.get("id"):
            act(res["id"], "project", f"Imported “{res['name']}”", ctx)
            if (st.root / str(res["id"]) / "project.json").is_file():     # a project, not a conversation
                _made(res["id"], "import_project")
        return res

    @mcp.tool(annotations=RO)
    async def export_conversation(conversation: str, format: str = "md") -> dict:
        """Export a conversation. A saved conversation as Markdown (format="md", to read or share) or JSON (format="json", to import again)."""
        from . import bundle
        st = studio()
        if format == "json":
            return await _run(_home, bundle.conversation_json, st.root, conversation)
        return {"markdown": await _run(_home, bundle.conversation_markdown, st.root, conversation)}

    # Blender as an editor and a baker (never the geometry authority): model_mesh streams each op's level-2 preview
    # into the app as a draft (Studio._draft_sink), game_asset derives LODs, UVs, bakes and collision from a design.
    from .adapters import blender_model
    from . import game
    blender_model.register(mcp, studio, _run)
    game.register(mcp, studio, _run)
    from . import studies                     # the Bench: list_studies, run_study, get_study (form/studies.py)
    studies.register_mcp(mcp, studio, _run)
    from .fea import tools as fea_tools       # strength studies: strength_study, get_strength_study (form/fea)
    fea_tools.register_tools(mcp, studio, _run, RO, RW, _origin)
    from .calc import tools as calc_tools     # engineering calculators that write geometry: calculate (form/calc)
    calc_tools.register_tools(mcp, studio, _run, RO, RW, _origin)
    from . import knowledge_tools             # project knowledge and search everything (form/knowledge.py)
    knowledge_tools.register_tools(mcp, studio, _run, RO, RW, _origin)
    from .makers import tools as maker_tools  # makers' generators: make_name_tag, make_lithophane, ... (form/makers)

    def _maker_made(pid, tool, ctx):
        act(pid, "project", f"Made by {tool}", ctx)
        _made(pid, tool)
    maker_tools.register_tools(mcp, studio, _run, RW, made=_maker_made)
    from .generate import tools as gen_tools  # image or words to a mesh to CAD: mesh_generators, generate_mesh
    gen_tools.register_tools(mcp, studio, _run, RO, RW, made=_maker_made)
    from .printphys import tools as print_tools   # print physics: print_orient, print_strength, print_warp (form/printphys)
    print_tools.register_tools(mcp, studio, _run, RO, RW, _origin)
    from .inverse import tools as inverse_tools   # inverse design: inverse_design, get_inverse_design (form/inverse)
    inverse_tools.register_tools(mcp, studio, _run, RO, RW, _origin)
    from .topo import tools as topo_tools     # topology optimisation as features: topology_optimise, get_topology,
    topo_tools.register_tools(mcp, studio, _run, RO, RW, _origin)      # apply_topology (form/topo)
    from .stack import tools as stack_tools   # tolerance stack-up from the assembly: tolerance_stack, get_tolerance_stack
    stack_tools.register_tools(mcp, studio, _run, RO, RW, _origin, progress_reporter=_progress_reporter)
    from .lattice import tools as lattice_tools   # lattices and TPMS infill: lattice_properties, lattice_fill (form/lattice)
    lattice_tools.register_tools(mcp, studio, _run, RO, RW, _origin)
    from .linkage import tools as linkage_tools   # four-bar synthesis: linkage_synthesis (form/linkage)
    linkage_tools.register_tools(mcp, studio, _run, RO, RW, _origin)
    from . import phototrace                  # a photo with a reference to a dimensioned profile: photo_profile
    phototrace.register_tools(mcp, studio, _run, RO, RW, _origin)
    from . import multiphoto                  # several photos of one object to a parametric design: photos_to_cad
    multiphoto.register_tools(mcp, studio, _run, RO, RW, _origin)
    from . import parts_tools                 # the parts catalogue and the cut-service specs (form/parts_tools.py)
    parts_tools.register_tools(mcp, studio, _run, RO, RW, _origin)
    from .scan import tools as scan_tools     # texture, mesh_quality, scan_check (form/texturing, form/procmesh, form/scan)
    scan_tools.register_tools(mcp, studio, _run, RO, RW, _origin)
    from . import backup, reports
    reports.register_mcp(mcp, studio, _run)
    backup.register_mcp(mcp, studio, _run)
    return mcp


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="form-mcp", description="Form Studio MCP server (stdio)")
    ap.add_argument("--no-bench", action="store_true", help="do not serve the local bench web page")
    a = ap.parse_args(argv)
    from . import crash
    crash.install("mcp")                                 # problem reports (form/crash.py): kept here, sent only with a yes
    from . import mcp_budget
    mcp_budget.ON["on"] = True                           # agents read results within the budget (form/mcp_budget.py)
    mcp = build()
    st = studio()
    from .capabilities import migrate_safely
    migrate_safely(st.cfg)                               # once: people who already print keep printing
    if not a.no_bench:
        from .server import start_bench
        S["bench"] = start_bench(st)
    threading.Thread(target=lambda: _safe(st.kernel_id), daemon=True).start()   # warm the kernel
    from . import stdio_guard
    try:
        mcp.run("stdio")
    except BaseException as e:                           # noqa: BLE001 - sorted below; anything else is raised again
        # the agent closed the pipes (it ended, or only asked for the tool list): the normal end, logged, no traceback
        # (Windows says EINVAL from the stdout flush, inside an ExceptionGroup: form/stdio_guard.py)
        if not stdio_guard.client_gone(e):
            raise
        stdio_guard.ended_by_client(e)
    finally:
        # the process ends: running jobs are cancelled and recorded so (never "kernel stopped unexpectedly" on the
        # head), then no worker is started again (form/worker.py)
        st.stop_jobs()
    return 0


def _safe(fn):
    try:
        fn()
    except Exception:
        pass


if __name__ == "__main__":
    sys.exit(main())
