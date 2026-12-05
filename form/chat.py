"""Chat: each message runs an agent with Form Studio's tools: an agent CLI headless on the user's own account, or an
API agent that talks to a model provider directly (form/agents/api.py).

The agent (Claude Code, Codex, an API provider, … see form/agents) talks to Form Studio through its own
`form-mcp --no-bench` process over the same data folder, so everything it does appears in the app through the activity
log, exactly as when you use that agent from a terminal. Allowed: Form Studio's MCP tools, web search/fetch for
datasheets when enabled (CLI agents), and reading the files attached to the conversation. No shell, no file edits.

Every message belongs to a conversation (form/conversations.py) that is saved as it streams. One message runs at
a time per conversation; up to MAX_RUNNING conversations run at once.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from . import isolation
from . import config_edit, formats, secrets
import tomllib
import uuid
from pathlib import Path

from . import __version__
from . import agents as agents_mod
from . import ask as ask_mod
from .agents import compat
from .agents import providers as providers_mod
from .agents.models import Learned, Recent
from .agents.base import CommandTooLong, Parser, Run, check_command_line, feed_stdin, own_group, stop_tree, short as _short  # noqa: F401  (_short: kept for callers of the old name)
from . import cite
from . import reply as reply_mod
from . import verdict as verdict_mod
from .conversations import ConversationError, Conversations, run_cost

MAX_RUNNING = 3
RECAP_CHARS = 6000

PROMPT = """\
You are working inside Form Studio, a design studio for parts made with a real CAD kernel: for 3D printing, or as
plain 3D models (rendering, CAD exchange, CNC, laser cutting, moulding). The person is looking at Form Studio's page:
every Form Studio tool you call shows up there live (3D model, drafts, checks, plan steps), so do not describe
geometry at length. These lines are what is particular to this app; Form Studio's tool instructions hold the
workflow and the rules.
- Your environment: {sandbox} Never try python, python3, curl, rg, grep, cat or ls to read skills, memory files or the
  web: it fails and wastes the person's time. Everything you need is a Form Studio tool (design_guide,
  design_examples, create_design, edit_design, render, verify, and the packs found by tool search).
- Design it yourself with create_design; build robustly with form.craft (safe_union, safe_cut, safe_loft,
  safe_fillet, safe_chamfer, safe_shell). Built-in recipes are building blocks for standard parts; never offer
  recipes to the person.
- Guides, read one when you need it: design_guide(topic="index") lists them. For a moment: "concepts" (a new idea),
  "brief" (numbers the kernel checks), "recovery" (a build failed), "verify" (before done). For a kind of part:
  "tolerances", "snaps", "grips", "processes".
- A new idea: propose concepts (the concepts tools), then stop; the person picks in the concepts view (or in words,
  through the pick tool). The picked concept becomes this conversation's design; the others stay behind it as its
  alternatives.
- One conversation works on one design, the one in front (named at the end). The person can put another in front,
  or run one of your calls again (a note with their next message says which): read get_project before you rely on
  what you saw.
- Nothing changes the design unless you or the person ask: the refine tool (action="propose") offers measured, drawn
  finishing changes (fillet tiers, an edge break, a grip zone); apply only the ones the design wants
  (action="apply", names=[...]); action="undo" takes one out again.
- Exact dimensions of a commercial part: its datasheet or drawing through web search, opened with Form Studio's
  document reader (mesh pack); name the source and keep it as "specified". Without web search, keep such numbers assumed and say which.
- Files the person attaches are listed at the end of their message with full paths: look at images and PDFs first.
  Sketches drawn in Form Studio come with their geometry as JSON, which wins over the picture.
- Ask with ask_user (with choices; kind="confirm" before replacing or deleting their design), or for a dimension the
  ask-measurement tool (it updates the design with how it was measured).
- Before your reply ends: verify(project). Then write the answer as text; it is what the person reads: what you made
  or changed, the key numbers (sizes, the revision, measured results), the files with their full absolute paths
  copied whole from the results, never shortened with "…" or "..." (verify's output_files: the head revision's
  files, nothing older), what is assumed, and every open item verify names, in words
  (the check, its measured value and its limit). Form Studio adds any open item you leave out under "Still open".
  Releases are approved by the person in the Make tab. Last, optionally, suggest_replies with up to three next steps:
  buttons never replace the answer; write nothing after that call.
- {printing}
Current project on the page: {project}.
"""


SANDBOX = ("you run headless inside Form Studio with Form Studio's tools; there is no shell you can use, no network "
           "except Form Studio's tools and web search where you have it, and no files except the person's attachments.")


TOOL_NAMES = """\
- Tool names: in your tool list every Form Studio tool carries the prefix {p} (the MCP server is named form). These
  instructions leave the prefix out; call {p}design_guide, {p}create_design, {p}render and so on. A bare name such
  as design_guide is not a tool in your list and fails with "No such tool available". Only the core tools are loaded
  up front; the rest are loaded on demand ({p}propose_concepts, {p}refine_design, {p}read_document,
  {p}ask_measurement, {p}place_part and others): when one is not in your list yet, load it with
  ToolSearch("select:{p}place_part") (a name you know) or ToolSearch("concepts") (words), then call it.
"""

BEAUTY = """\
THE PERSON ASKS FOR A FINISHED, PREMIUM LOOK (they said: {words}). Do this once, after the design builds and the
checks pass, not instead of them:
  1. Read {t}design_guide(topic="aesthetics") and one close exemplar ({t}design_examples(query="premium <object>")).
     Write a three-line design language before code: the gesture, three radius tiers in mm, the material zones.
  2. One {t}render_photo with view="three_quarter" (add one more angle only when the form is not symmetric).
  3. One {t}critique(project, aesthetic={{silhouette, proportion, continuity, radius_hierarchy, break_up,
     detail_rhythm, material, would_sell}}, reads_as=...), scored honestly from the photo.
  4. Fix the lowest item once with {t}edit_design, then stop: say the scores and what is still under 4. More
     passes only when the person asks for them.
  Never drop edge rounding because a fillet failed: craft.safe_fillet with a smaller radius, or round the profile
  first.
  Refine proposals ({t}refine_design action="propose") can help; apply only what you would have added yourself.
"""


def end_agent(proc) -> None:
    """Stop an agent CLI. On Windows the whole process tree goes: terminate() there is TerminateProcess, which gives
    the CLI no chance to close what it started (its Form Studio tool server and that server's CAD kernel worker), and
    those kept running in the conversation's folder after Stop or after Form Studio quit, so the folder could not be
    deleted. Elsewhere SIGTERM, so the CLI closes its own children. Never raises."""
    if proc is None or proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            r = subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=15,
                               stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode == 0 or proc.poll() is not None:
                return
        proc.terminate()
    except (OSError, subprocess.SubprocessError):
        try:
            proc.terminate()
        except OSError:
            pass


def tool_ref(adapter, name: str) -> str:
    """A Form Studio tool as this agent's tool list names it (mcp__form__render for Claude Code, render elsewhere)."""
    return (getattr(adapter, "tool_prefix", "") or "") + name


def beauty_protocol(message: str, adapter=None) -> str:
    """The beauty loop for a message that asks for something beautiful (staged.aesthetic_intent), or ""."""
    from . import staged
    hit = staged.aesthetic_intent(message or "")
    if not hit["aesthetic"]:
        return ""
    return BEAUTY.format(words=", ".join(f"“{w}”" for w in hit["words"][:5]), t=tool_ref(adapter, ""))


def _live_remedy(mode: str, adapter, text: str) -> dict | None:
    """A Form Studio Live remedy for a chat error (form/live/remedy.py), shaped as Adapter.explain's answer with
    "remedy": {id, message, hint, action, live} for the error card's button; None when none matches."""
    try:
        from .live import remedy
        got = remedy.find("chat", text, adapter=getattr(adapter, "id", "") or "", mode=mode)
    except Exception:                                    # noqa: BLE001
        got = None
    if not got:
        return None
    return {"message": got["message"], "hint": got["hint"], "kind": "remedy", "remedy": remedy.public(got)}


def system_prompt(cfg: dict, project: str | None, adapter=None, message: str = "") -> str:
    """The instructions every in-app agent gets: what is particular to the app (its sandbox, the page, the concepts
    view, the done gate), the project on the page, and whether this person prints at all. The workflow and the rules
    are the MCP server's instructions, said once: an agent that does not pass them on gets them appended here.
    Claude Code also gets the prefix its tool list puts on Form Studio's tools; a message that asks for a premium
    look adds the (capped) beauty pass."""
    from . import purpose
    if not purpose.printing(cfg):
        note = ("This person does not 3D print: new designs are 3D models (pass purpose=\"model\"), and never suggest "
                "a printer or a slicer.")
    elif purpose.default(cfg) == "print":
        note = ("This person has a 3D printer and chose, in Settings, that new designs are made for printing: they "
                "are for printing unless the request says it is just a 3D model.")
    else:
        note = ("New designs are 3D models (purpose=\"model\") unless the request says they are for printing (then "
                "pass purpose=\"print\"). For context only: this person also has a 3D printer, so do not bring up "
                "printing, slicing or filament unless they ask.")
    box = getattr(adapter, "sandbox", "") or SANDBOX
    text = PROMPT.format(project=project or "none (start a new one if asked)", printing=note, sandbox=box)
    if not (getattr(adapter, "mcp_instructions", False) or getattr(adapter, "inline", False)):
        text += ("\nForm Studio's tool instructions (the MCP server's, which this agent does not show you):\n"
                 + _instructions())
    from .live import overlay as _live            # Form Studio Live: appended after .format, never formatted (T1)
    text += _live.prompt_append(getattr(adapter, "id", "") or "")
    text += knowledge_lines(cfg, project)
    if getattr(adapter, "tool_prefix", ""):
        text += TOOL_NAMES.format(p=adapter.tool_prefix)
    return text + beauty_protocol(message, adapter)


def _instructions() -> str:
    """The form MCP server's instructions (form/mcp_server.INSTRUCTIONS), for an agent that does not pass them on."""
    try:
        from .mcp_server import INSTRUCTIONS
    except Exception:                                    # noqa: BLE001 - the SDK missing: the prompt stands alone
        return ""
    return INSTRUCTIONS


def knowledge_lines(cfg: dict, project: str | None) -> str:
    """The design's knowledge (form/knowledge.py) for the agent's instructions: notes, decisions and open questions
    the person or an earlier conversation recorded, each with its evidence class. "" when there are none."""
    if not project or not cfg.get("data", {}).get("dir"):
        return ""
    try:
        from . import knowledge
        lines = knowledge.for_agent(_KnowStudio(cfg), project)
    except Exception:                                    # noqa: BLE001 - a missing or unreadable store adds nothing
        return ""
    if not lines:
        return ""
    return ("\n\nWhat is known about this design (its knowledge, kept across conversations; an assumed note is not a "
            "fact, and only the person measures):\n" + "\n".join("- " + x for x in lines) + "\n")


class _KnowStudio:
    """Just enough of a Studio for knowledge.read(): the project folder and a load that says whether it exists."""
    def __init__(self, cfg: dict):
        self.root = Path(cfg["data"]["dir"])

    def dir(self, pid: str) -> Path:
        if not re.fullmatch(r"[a-z0-9-]+", pid or ""):
            raise ValueError("bad id")
        return self.root / pid

    def load(self, pid: str) -> dict:
        if not (self.dir(pid) / "project.json").exists():
            raise ValueError("unknown project")
        return {"id": pid}


def _adapters(cfg: dict) -> dict:
    return cfg.get("_adapters") or agents_mod.ADAPTERS


def defaults(cfg: dict, agent_status: list[dict] | None = None) -> dict:
    """The agent, model and effort a new conversation starts with ([chat] in studio.toml)."""
    c = cfg.get("chat", {})
    agent = c.get("agent") or ""
    st = agent_status if agent_status is not None else [a.status(cfg) for a in _adapters(cfg).values()]
    ok = [a["id"] for a in st if a["available"]]
    if agent not in ok and ok:
        agent = ok[0]
    model, effort = str(c.get("model") or ""), str(c.get("effort") or "")
    if c.get("agent") and agent != c.get("agent"):
        # the configured agent is not available and another one stands in: the model and effort chosen for the
        # configured one are kept only when the stand-in offers them (Claude's "opus" is not a Codex model)
        row = next((a for a in st if a["id"] == agent), {})
        rows = [m for m in row.get("models") or [] if isinstance(m, dict)]
        if model and model != "default" and model not in {str(m.get("id")) for m in rows}:
            model = ""
        mrow = next((m for m in rows if str(m.get("id")) == (model or "default")), {})
        if effort and effort not in set(row.get("efforts") or []) | set(mrow.get("efforts") or []):
            effort = ""
    if not model:                                      # none chosen: the agent's best (Claude Code: "opus"), else its own
        ad = _adapters(cfg).get(agent)
        model = (getattr(ad, "best_model", "") if ad is not None else "") or "default"
    return {"agent": agent, "model": model, "effort": effort}


def _statuses(ads: list, cfg: dict) -> list[dict]:
    """Each agent's status, at once: a CLI agent asks its program (`claude --help`, `gemini models`, npm's prefix),
    about a second each where a program starts slowly (Node on Windows), and one after the other they added up to
    ten seconds before Chat could say anything. In the adapters' order."""
    if len(ads) < 2:
        return [a.status(cfg) for a in ads]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(8, len(ads)), thread_name_prefix="agent-status") as ex:
        return list(ex.map(lambda a: a.status(cfg), ads))


CHAT_OFF = ("Chat is off: “Chat with an agent in Form Studio” is turned off in Settings › Agents. Turn it on to "
            "chat here; your agents are kept as they are.")


def status(cfg: dict) -> dict:
    """The chat's state for the app: every agent with its own state, the default, and whether chat can answer now.
    With chat turned off the agents are still listed (Settings shows each one's state and its Test), but nothing is
    available: "enabled" is False and "blocker" says why, so no surface says "no agent" when one is ready."""
    c = cfg.get("chat", {})
    on = c.get("enabled", True) not in (False, "false", "0", 0)
    if c.get("api_agents", True):
        agents_mod.refresh(_adapters(cfg))               # providers the person added, edited or removed
    ads = list(_adapters(cfg).values())
    if any(getattr(a, "inline", False) for a in ads) and c.get("api_agents", True):
        providers_mod.warm(cfg, {a.id for a in ads if getattr(a, "inline", False)})     # all at once, not one by one
    if not c.get("api_agents", True):
        ads = [a for a in ads if not getattr(a, "inline", False)]
    learned = recent = None
    if cfg.get("data", {}).get("dir"):                    # the versions each alias resolved to on its last run
        learned, recent = Learned(Path(cfg["data"]["dir"])), Recent(Path(cfg["data"]["dir"]))
        learned.seed()
        recent.seed(learned)                              # before the statuses: a provider's Default is its last-used model
    ags = _statuses(ads, cfg)
    if learned is not None:
        ags = [learned.decorate(a, recent) for a in ags]
    d = defaults(cfg, ags)
    ready = next((a for a in ags if a["id"] == d["agent"] and a["available"]), None)
    cur = ready if on else None
    note = None
    b = blocker(on, ags, d)
    if b:
        note = b["text"]
    return {"available": bool(cur), "enabled": on, "cli": cur["cli"] if cur else None, "model": d["model"],
            "web": bool(c.get("web", True)), "note": note, "blocker": b, "agents": ags, "default": d,
            "max_running": MAX_RUNNING, "label": cur["label"] if cur else "your agent"}


def blocker(on: bool, agents: list[dict], default: dict) -> dict | None:
    """Why chat cannot answer now, in one reason with its one action, or None when it can. Kinds, in this order:
    off (chat turned off: Turn on chat), signin (the chosen agent is installed but not signed in: Sign in), failed
    (its last test or run failed: Test), other (the chosen agent cannot answer but another can: Use <it>), install
    (nothing is installed or set up: Connect an agent). Never "no agent" when one is ready."""
    cur = next((a for a in agents if a["id"] == (default or {}).get("agent")), None)
    ready = [a for a in agents if a.get("available")]
    if not on:
        name = (cur if cur and cur.get("available") else ready[0] if ready else {}).get("label")
        return {"kind": "off", "title": "Chat is off", "text": CHAT_OFF if not name else
                f"Chat is off, so {name} is not used here. Turn on “Chat with an agent in Form Studio” to chat with it.",
                "action": "chat_on", "label": "Turn on chat"}
    if cur and cur.get("available"):
        return None
    if cur and cur.get("kind") != "api" and cur.get("cli"):
        si = cur.get("signin") or {}
        if si.get("signed_in") is False:
            if ready:
                return {"kind": "other", "title": f"{cur['label']} is not signed in",
                        "text": f"{cur['label']} needs you to sign in. {ready[0]['label']} is ready instead.",
                        "action": "use", "agent": ready[0]["id"], "label": f"Use {ready[0]['label']}"}
            return {"kind": "signin", "title": f"{cur['label']} needs you to sign in",
                    "text": (si.get("how") or f"Sign in to {cur['label']}, then test it."), "action": "signin",
                    "agent": cur["id"], "label": "Sign in"}
    if ready:
        why = (cur or {}).get("why") or ""
        return {"kind": "other", "title": f"{(cur or {}).get('label') or 'The chosen agent'} cannot answer",
                "text": (why + " " if why else "") + f"{ready[0]['label']} is ready instead.",
                "action": "use", "agent": ready[0]["id"], "label": f"Use {ready[0]['label']}"}
    installed = [a for a in agents if a.get("kind") != "api" and a.get("cli")]
    if installed:
        a = next((x for x in installed if x["id"] == (cur or {}).get("id")), installed[0])
        si = a.get("signin") or {}
        if si.get("signed_in") is False:
            return {"kind": "signin", "title": f"{a['label']} needs you to sign in",
                    "text": si.get("how") or f"Sign in to {a['label']}, then test it.", "action": "signin",
                    "agent": a["id"], "label": "Sign in"}
        return {"kind": "failed", "title": f"{a['label']} cannot answer yet",
                "text": (a.get("why") or f"{a['label']} is installed. Test it to see what it says."), "action": "test",
                "agent": a["id"], "label": "Test"}
    return {"kind": "install", "title": "No agent is set up yet",
            "text": ("Connect an agent to chat here: an agent app such as Claude Code, Codex or Gemini CLI, an API key "
                     "from a model provider, or a model server on this computer such as Ollama. Everything else works "
                     "without one."), "action": "connect", "label": "Connect an agent"}


def set_defaults_text(text: str, values: dict) -> str:
    """Set keys in the [chat] table of TOML text; every other line stays as it was."""
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    start = next((i for i, ln in enumerate(lines) if re.match(r"^\s*\[chat\]\s*(#.*)?$", ln)), None)
    if start is None:
        if lines and lines[-1].strip():
            lines.append("\n")
        lines.append("[chat]\n")
        start = len(lines) - 1
    for key, val in values.items():
        end = next((i for i in range(start + 1, len(lines)) if re.match(r"^\s*\[", lines[i])), len(lines))
        new = f"{key} = {json.dumps(str(val), ensure_ascii=False)}"
        for i in range(start + 1, end):
            m = re.match(rf"^(\s*){re.escape(key)}\s*=\s*(\"[^\"]*\"|'[^']*'|[^#\s]+)(\s*#.*)?(\r?\n)?$", lines[i])
            if m:
                lines[i] = f"{m.group(1)}{new}{m.group(3) or ''}{m.group(4) or chr(10)}"
                break
        else:
            lines.insert(start + 1, new + "\n")
    return "".join(lines)


def set_defaults(cfg: dict, agent: str | None = None, model: str | None = None, effort: str | None = None) -> dict:
    """Remember the choice for new conversations: in memory at once, and in [chat] of studio.toml when it can be
    written (the file is backed up once, as studio.toml.bak-form-chat; nothing else in it changes)."""
    vals = {k: str(v) for k, v in (("agent", agent), ("model", model), ("effort", effort)) if v is not None}
    if "agent" in vals and vals["agent"] not in _adapters(cfg):
        raise ValueError(f"Unknown agent “{vals['agent']}”.")
    cfg.setdefault("chat", {}).update(vals)
    from .slicer import config_target
    path, saved, why = config_target(cfg), False, None
    try:
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        new = set_defaults_text(old or "# Form Studio configuration (written by Form Studio)\n", vals)
        before, after = (tomllib.loads(old) if old else {}), tomllib.loads(new)
        a, b = dict(after), dict(before)
        a_c, b_c = dict(a.pop("chat", {})), dict(b.pop("chat", {}))
        for k in vals:
            a_c.pop(k, None), b_c.pop(k, None)
        if a != b or a_c != b_c or any(after["chat"].get(k) != v for k, v in vals.items()):
            raise ValueError("the file would change in other places")
        backup = path.with_name(path.name + ".bak-form-chat")
        if path.exists() and not backup.exists():
            shutil.copyfile(path, backup)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(new, encoding="utf-8")
        saved = True
    except (OSError, ValueError) as e:
        why = f"Kept for this session only: {path} could not be updated ({e})."
    return {"default": defaults(cfg), "saved": saved, "path": str(path), "note": why}



_UNAVAILABLE = re.compile(r"model_not_found|model[^.]{0,80}\b(is not supported|does not exist|not available|not found|"
                          r"no access|not have access)|unknown model|invalid model", re.I)


_BUDGET = re.compile(r"error_max_budget_usd|max[_ -]?budget|budget[_ ]exceeded|exceeded (?:the )?(?:usd |spending )?budget", re.I)

#: where the cap lives in the app, from form/config_edit.py SCHEMA "chat.budget_usd_per_message"
BUDGET_SETTING = config_edit.where("chat.budget_usd_per_message")


def is_budget_stop(err: str) -> bool:
    """The agent stopped because the reply reached the per-message spending cap (Claude Code: error_max_budget_usd)."""
    return bool(_BUDGET.search(err or ""))


def _tokens(ev: dict):
    """Tokens a run used, when its agent reports them (input + output), else None."""
    u = ev.get("usage") if isinstance(ev.get("usage"), dict) else {}
    n = [u.get(k) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")]
    n = [x for x in n if isinstance(x, (int, float))]
    if n:
        return int(sum(n))
    return ev.get("tokens") if isinstance(ev.get("tokens"), (int, float)) else None


def budget_card(cap_usd: float | None, cost_usd: float | None = None, made: list | None = None,
                change: dict | None = None) -> dict:
    """The per-message spending cap, said plainly: what stopped, what was kept, where to change the cap."""
    cap = f"${float(cap_usd):.2f}" if cap_usd else "the cap"
    spent = f" (this reply cost ${float(cost_usd):.2f})" if isinstance(cost_usd, (int, float)) and cost_usd else ""
    kept = []
    if made:
        kept.append(("the new design " if len(made) == 1 else "the new designs ") + ", ".join(made))
    if change and change.get("project") and change.get("to") is not None:
        kept.append(f"{change['project']} at revision {change['to']}")
    what = ("Everything it saved is kept: " + " and ".join(kept) + "." if kept else
            "Everything it saved before that point is kept in the project.")
    return {"message": f"This reply stopped at the spending cap of {cap} per message{spent}. {what}",
            "hint": f"Send “continue” to carry on from there, or raise the cap in {BUDGET_SETTING}.",
            "kind": "budget"}


def _model_unavailable(err: str) -> bool:
    """The agent refused the model itself (not the account, the network or the request): a different model works."""
    return bool(_UNAVAILABLE.search(err or ""))


# A run that ended because the computer could not reach the model's server (Claude Code: "API Error: Can't reach the
# API server (ENOTFOUND)" after its own ~3 min of retries; Node, Python and curl say it in their own words).
_NETWORK = re.compile(r"ENOTFOUND|EAI_AGAIN|ECONNREFUSED|ECONNRESET|ETIMEDOUT|ENETUNREACH|EHOSTUNREACH|ENETDOWN"
                      r"|can'?t reach the (?:api )?server|could not resolve host|getaddrinfo|name or service not known"
                      r"|nodename nor servname|temporary failure in name resolution|network is unreachable"
                      r"|no route to host|connection (?:error|reset|refused|timed out|aborted)|fetch failed"
                      r"|socket hang ?up|failed to connect|internet connection|you(?:'re| are) offline"
                      r"|APIConnectionError|ConnectError|ConnectTimeout", re.I)
NET_BACKOFF_S = (5, 10, 20, 40, 60)     # then every 60 s
NET_WAIT_MAX_S = 600.0                  # about ten minutes of waiting for the network per message, then the error card
NET_RESUMES_MAX = 6                     # agent restarts after a network drop per message (each one costs a respawn)


STALL_POLL_S = 1.0                      # how often _stall_watch looks at a silent stream
# How long an agent may stay silent while no tool runs before chat stops it as stuck ([chat] quiet_limit_s). It was a
# fixed 5 minutes for Antigravity CLI, too little for a long prompt a model thinks about before its first word. Any
# output resets the count (a line on stdout or stderr, an event of an API agent), and a run whose model already went
# quiet for a long time and then went on earns more: twice its longest silence, up to QUIET_MAX_FACTOR times the limit.
QUIET_LIMIT_S = 1200.0
QUIET_MAX_FACTOR = 3.0
QUIET_SHOW_S = 20.0                     # from this much silence the live block says how long it has been quiet


def quiet_allowance(limit: float | None, longest: float = 0.0) -> float | None:
    """The silence allowed now: limit, or twice the longest silence this run already came back from, whichever is
    longer, at most QUIET_MAX_FACTOR x limit. None or 0: no limit."""
    if not limit or limit <= 0:
        return None
    return float(min(limit * QUIET_MAX_FACTOR, max(limit, 2.0 * float(longest or 0.0))))


def _span(seconds: float) -> str:
    mins = seconds / 60
    return f"{mins:g} minutes" if mins >= 1 else f"{seconds:g} seconds"


def stall_card(label: str, seconds: float) -> dict:
    """A run Form Studio stopped because its CLI went silent (Chat._stall_watch)."""
    return {"message": f"{label} sent nothing for {_span(round(seconds, 1))} while no tool was running, so Form Studio "
                       "stopped it. It looked stuck; what it did before is kept.",
            "hint": "Send the message again (or press Retry) to continue the same conversation from there, or pick "
                    f"another agent. A very long request may need more time: {config_edit.where('chat.quiet_limit_s')}."}


def _drain(proc, buf: list, job=None) -> None:
    """Read a CLI's stderr to the end; every line is a sign of life for the stall watch."""
    for line in proc.stderr:
        buf.append(line)
        if job is not None:
            job.touch()


def is_network_error(text: str) -> bool:
    """The run ended because the model's server could not be reached (not the account, a limit or the request)."""
    return bool(_NETWORK.search(text or ""))


_HEAD_RE = re.compile(r'"head"\s*:\s*(\d+)')


def turn_events(events: list[dict]) -> list[dict]:
    """The events of the last request: everything after the last message the person wrote (a "Resumed" message,
    which only continues that request, does not start a new one)."""
    for i in range(len(events) - 1, -1, -1):
        e = events[i]
        if e.get("t") == "user" and not e.get("resume"):
            return events[i + 1:]
    return list(events)


def last_request(events: list[dict]) -> dict | None:
    """The last message the person wrote (not a resume), with its attachments."""
    return next((e for e in reversed(events) if e.get("t") == "user" and not e.get("resume")), None)


def continue_prompt(events: list[dict], head: int | None = None) -> tuple[str, dict] | None:
    """(prompt, info) that continues the last request from where it stopped, when tool calls already ran in it; None
    when nothing ran (then the request itself is sent again). info: {"step": the last completed tool, "head": the
    revision it left, "plan": "N/M" when a plan ticks, "calls": how many calls ran}. Read only from the stream
    contract (tool, result, end.change, step), never guessed."""
    turn = turn_events(events)
    tools = [e for e in turn if e.get("t") == "tool"]
    if not tools:
        return None
    done = [e for e in turn if e.get("t") == "result" and e.get("ok")]
    last = done[-1] if done else None
    step = (last or {}).get("name") or tools[-1].get("name") or "a tool call"
    if head is None:
        for e in reversed(turn):
            ch = e.get("change") if e.get("t") == "end" else None
            if isinstance(ch, dict) and isinstance(ch.get("to"), int):
                head = ch["to"]
                break
            if e.get("t") == "result" and e.get("ok"):
                m = _HEAD_RE.search(str(e.get("text") or ""))
                if m:
                    head = int(m.group(1))
                    break
    plan_n = plan_of = None
    for e in turn:
        if e.get("t") == "result" and e.get("plan_steps"):
            plan_of = len(e["plan_steps"])
        st = e.get("step") if e.get("t") == "result" else None
        if isinstance(st, dict) and st.get("status") == "done" and isinstance(st.get("n"), int):
            plan_n = max(plan_n or 0, st["n"])
    prompt = "Continue from where you stopped. Last completed step: " + step + (f" → r{head:02d}." if head else ".")
    if plan_n and plan_of:
        prompt += f" The plan is at step {plan_n} of {plan_of}; go on with the next step."
    prompt += (" Do not start over and do not repeat finished steps: everything committed is saved. Read get_project "
               "if you need the design's state.")
    info = {"step": step, "calls": len(tools)}
    if head:
        info["head"] = head
    if plan_n and plan_of:
        info["plan"] = f"{plan_n}/{plan_of}"
    return prompt, info

class ChatJob:
    def __init__(self, message: str, project: str | None, session: str | None, conversation: str | None = None,
                 agent: str = "claude", model: str = "default", effort: str = ""):
        self.id = uuid.uuid4().hex[:10]
        self.message, self.project, self.session, self.conversation = message, project, session, conversation
        self.agent, self.model, self.effort = agent, model, effort
        self.events: list[dict] = [{"t": "user", "text": message, "ts": time.time()}]
        self.state, self.cost, self.proc, self.error = "running", None, None, None
        self.started = time.time()
        self.live: dict | None = None          # what the agent is producing right now (streamed), for the page
        self.parser = None
        self.tools: dict = {}                  # tool call id -> name, to recognise what a result belongs to
        self.steps = 0
        self.inputs: dict = {}                 # tool call id -> its input, as the agent's parser shortened it
        self.plan: list | None = None          # the plan's steps (cite.plan_rows), read from the conversation when first needed
        self.plan_done: set = set()            # the steps a call of this run has finished
        self.step_of: dict = {}                # tool call id -> the step it serves, {"n", "id"}
        self.before: set | None = None         # project ids that existed when the message was sent
        self.attachments: list[dict] = []
        self.stop_asked = False
        self.thread: threading.Thread | None = None
        self.ask = False                       # someone can answer ask_user (the app, or a terminal)
        self.asked: set = set()                # question ids already shown in the conversation
        self.waiting: dict | None = None       # the open question, while the agent waits for an answer
        self.unread = 0                        # output lines that were not the CLI's event format
        self.model_id: str | None = None       # the model the CLI reported for this run
        self.head0: int | None = None          # the project's head revision when the message was sent
        self.purpose: str | None = None        # "print" | "model" | "game": what the design is for (form/start.py)
        self.session0: str | None = None       # the session this run resumed (its total before the run: cost)
        # end-of-run gate (form/verdict.py): {project: [FAIL rows]} from the latest report of each design's checks,
        # and the agent text said after each report; one continuation at most when a reply ends on unreported FAILs
        self.fails: dict = {}
        self.open: dict = {}                   # {project: [open items]} from the latest done answer (form/done.py)
        self.said_since: dict = {}
        self.gated = False                     # the one continuation of this message was sent
        self.gating = False
        self.rev_of: dict = {}                 # {project: the revision its latest report was about}: older ones are stale
        self.facts: dict = {}                  # {project: name, head, checks, proof, files} from the latest digest
        self.closed = False                    # the reply hook ran for this agent run (form/reply.py)
        self.pending = ""                      # the continuation the reply hook asked for, sent when the run ends
        self.open_said = False                 # the "Still open" section was appended to this message's answer
        self.after_buttons = False             # suggest_replies ran in this agent run: a line about them is not the reply
        self.bare = False                      # the message is a continue prompt: no purpose, note or attachments again
        self.net_waited = 0.0                  # seconds this message has waited for the network (NET_WAIT_MAX_S)
        self.net_error = ""                    # the network error that ended the last run, while it waits
        self.waiting_net: dict | None = None   # {"since", "next", "attempt"} while it waits for the network
        self.net_attempts = 0                  # network waits so far for this message: the backoff step, never reset
        self.net_resumes = 0                   # agent restarts after a network drop for this message (NET_RESUMES_MAX)
        self.call_started: dict = {}           # tool call id -> when it started (the live block's elapsed time)
        self.recent: list = []                 # the last finished calls: {"name", "s", "ok"}
        self.last_line = time.time()           # when the agent last showed life: a line, an event (Chat._stall_watch)
        self.longest_quiet = 0.0               # the longest silence it came back from in this message (quiet_allowance)
        self.quiet_limit: float | None = None  # the silence the watch allows now (progress: "quiet ... of up to ...")
        self.stalled = 0.0                     # > 0: the run was stopped after this many silent seconds

    def touch(self) -> None:
        """The agent showed life: the silence that ends here counts for quiet_allowance."""
        now = time.time()
        self.longest_quiet = max(self.longest_quiet, now - self.last_line)
        self.last_line = now

    def public(self, start: int = 0) -> dict:
        return {"id": self.id, "state": self.state, "session": self.session, "cost_usd": self.cost,
                "events": self.events[start:], "next": len(self.events), "error": self.error, "live": self.live,
                "conversation": self.conversation, "agent": self.agent, "model": self.model, "asking": self.waiting,
                "seconds": round(time.time() - self.started, 1)}

    def open_call(self) -> dict | None:
        """The tool call running now (called, no result yet): {"id", "name", "s"}."""
        if not self.call_started:
            return None
        cid, t0 = max(self.call_started.items(), key=lambda kv: kv[1])
        return {"id": cid, "name": self.tools.get(cid, ""), "s": round(time.time() - t0, 1)}


class Chat:
    def __init__(self, cfg: dict, data_dir: Path, mcp_command: str, adapters: dict | None = None):
        self.cfg, self.data, self.mcp = cfg, Path(data_dir), mcp_command
        self.adapters = adapters or _adapters(cfg)
        self.store = Conversations(self.data)
        self.learned = Learned(self.data)
        self.recent = Recent(self.data)
        self.jobs: dict[str, ChatJob] = {}
        self._lock = threading.Lock()
        self.studio = None                     # the app's engine, when there is one: names the printer for "Purpose:"

    # ---- state -------------------------------------------------------------------------------------------------
    def status(self) -> dict:
        return status(dict(self._cfgd(), _adapters=self.adapters))

    def _cfgd(self) -> dict:
        """The configuration with this chat's data folder, where models.json and recent.json are read from."""
        return dict(self.cfg, data=dict(self.cfg.get("data") or {}, dir=str(self.data)))

    def running(self, cid: str | None = None) -> list[ChatJob]:
        return [j for j in self.jobs.values() if j.state == "running" and (cid is None or j.conversation == cid)]

    def job_for(self, cid: str) -> ChatJob | None:
        """The conversation's running job, or else its most recent one in this process."""
        js = [j for j in self.jobs.values() if j.conversation == cid]
        return next((j for j in js if j.state == "running"), js[-1] if js else None)

    def conversation(self, cid: str, start: int = 0) -> dict:
        """A conversation with its events from `start`, plus what is streaming right now."""
        out = self.store.get(cid, start)
        out["designs"] = self.store.designs(cid)        # each with its state now (live, trashed, gone) and name
        j = self.job_for(cid)
        run = bool(j and j.state == "running")
        out.update({"state": "running" if run else "idle", "live": j.live if run else None, "job": j.id if run else None,
                    "seconds": round(time.time() - j.started, 1) if run else None,
                    "asking": j.waiting if run else None,
                    "progress": self.progress(j) if run else None})
        ad = self.adapters.get(out.get("agent"))
        for ev in out.get("items", []):                  # conversations saved before model names were shown
            if ev.get("t") == "start" and ev.get("model") and not ev.get("label"):
                ev["label"] = ad.model_label(ev["model"]) if ad else ev["model"]
        if out.get("resolved_model") and not out.get("resolved_agent"):     # saved before the agent was recorded with it
            out["resolved_agent"] = next((e.get("agent") for e in reversed(self.store.events(cid))
                                          if e.get("t") in ("start", "end") and e.get("model")), None)
        if out.get("resolved_model") and (out.get("resolved_agent") or out.get("agent")) != out.get("agent"):
            out["resolved_model"] = None              # saved under the agent used before; not this one's model
        if out.get("resolved_model"):
            out["resolved_label"] = ad.model_label(out["resolved_model"]) if ad else out["resolved_model"]
        return out

    def progress(self, j: ChatJob) -> dict:
        """What a running message is doing, for the live block, the error card and `form chat`: the tool call now
        and its time, what it waits on (a feature being built, an export, a proof, a kernel worker, the model, the
        network), the plan's step N of M, and the calls that finished last with their times."""
        out: dict = {"seconds": round(time.time() - j.started, 1), "calls": j.steps}
        call = j.open_call()
        if call:
            out["tool"] = call
        if j.waiting_net:
            w = j.waiting_net
            out["waiting"] = {"kind": "network", "text": "Waiting for the network… resumes on its own",
                              "s": round(time.time() - w["since"], 1),
                              "next_s": max(0, round(w["next"] - time.time())), "attempt": w.get("attempt", 1)}
        elif j.waiting:
            out["waiting"] = {"kind": "person", "text": "Waiting for your answer"}
        elif call:
            from . import progress as progress_mod
            now = progress_mod.read(self.store.dir(j.conversation)) if j.conversation else None
            w = (now or {}).get("waiting")
            if w:
                out["waiting"] = w
            elif (now or {}).get("step"):
                out["waiting"] = {"kind": "pipeline", "text": now["step"]["label"], "s": now["step"]["s"]}
            else:
                out["waiting"] = {"kind": "tool", "text": "Running " + call["name"], "s": call["s"]}
            if (now or {}).get("features_done"):
                out["features_done"] = now["features_done"]
        else:
            L = j.live or {}
            kind = L.get("kind")
            out["waiting"] = {"kind": "model", "text": "Writing" if kind == "text" else "Model thinking",
                              **({"chars": L["chars"]} if L.get("chars") else {})}
        if j.plan and (j.step_of or j.plan_done):          # only a plan this request works on
            n = max([s["n"] for s in j.step_of.values() if s.get("n") is not None] + [0])
            out["plan"] = {"n": n or (len(j.plan_done) or 1), "of": len(j.plan), "done": len(j.plan_done)}
        if j.recent:
            out["recent"] = j.recent[-4:]
        quiet = time.time() - j.last_line
        try:
            show = float(os.environ.get("FORM_CHAT_QUIET_SHOW_S") or QUIET_SHOW_S)   # the journeys show it sooner
        except ValueError:
            show = QUIET_SHOW_S
        if quiet >= show and not call and not j.waiting and not j.waiting_net:
            # how long nothing has come, and how long Form Studio waits (no limit: the agent is never stopped)
            out["quiet"] = {"s": round(quiet), **({"limit": round(j.quiet_limit)} if j.quiet_limit else {})}
        return out

    def list(self, project: str | None = None, q: str | None = None, thread: str | None = None,
             involving: str | None = None) -> list[dict]:
        busy = {j.conversation: ("asking" if j.waiting else "running") for j in self.running()}
        return [dict(m, state=busy.get(m["id"], "idle"))
                for m in self.store.list(project, q, thread=thread, involving=involving)]

    def delete(self, cid: str) -> None:
        for j in self.running(cid):
            self.stop(j.id)
        self.store.delete(cid)

    # ---- sending -----------------------------------------------------------------------------------------------
    def send(self, message: str, conversation: str | None = None, project: str | None = None, agent: str | None = None,
             model: str | None = None, effort: str | None = None, attachments: list[str] | None = None,
             ask: bool = True, purpose: str | None = None, note: str = "", web: bool | None = None,
             resume: dict | None = None) -> ChatJob:
        """ask: a person can answer the agent's questions (the app; `form chat` in a terminal).
        resume: the message is a continue prompt (continue_prompt): it is saved with "resume" set, so the transcript
        shows a "Resumed" marker instead of the request again, and it goes without the purpose line, notes or files.
        purpose: "print", "model" or "game" (form/start.py); kept in the conversation, so later messages keep it.
        note: for the agent only, not shown as part of the person's message (what the engine fetched from links)."""
        message = (message or "").strip()
        if not message:
            raise RuntimeError("Write a message first.")
        from .start import PURPOSES
        if purpose is not None and purpose not in PURPOSES:
            raise RuntimeError(f"Unknown purpose “{purpose}”: use print, model or game.")
        st = self.status()
        if not st["enabled"]:
            raise RuntimeError(st["note"])
        with self._lock:
            if conversation:
                meta = self.store.meta(conversation)
                if self.running(conversation):
                    raise RuntimeError("This conversation is still answering the previous message. Wait, or press Stop.")
            else:
                meta = None
            if len(self.running()) >= MAX_RUNNING:
                raise RuntimeError(f"{MAX_RUNNING} conversations are already running. Wait for one to finish, or stop one.")
            d = st["default"]
            agent = agent or (meta["agent"] if meta else d["agent"])
            adapter = self.adapters.get(agent)
            if not adapter:
                raise RuntimeError(f"Unknown agent “{agent}”. Known: {', '.join(self.adapters)}.")
            exe = adapter.executable(self.cfg)
            if not exe:
                raise RuntimeError(adapter.install_hint or f"{adapter.label} is not installed.")
            # the configured default model and effort belong to the default agent: "opus" means nothing to Codex
            mine = agent == d["agent"]
            model = model or (meta["model"] if meta else (d["model"] if mine else "")) or "default"
            model = self._usable(agent, adapter, exe, model)
            effort = effort if effort is not None else (meta["effort"] if meta else (d["effort"] if mine else ""))
            if meta is None:
                meta = self.store.create(project, agent, model, effort or "")
            fields = {"agent": agent, "model": model, "effort": effort or ""}
            if project and not meta.get("project"):
                fields["project"] = project
            if purpose:
                fields["purpose"] = purpose
            meta = self.store.update(meta["id"], **fields)
            cid = meta["id"]
            session = meta.get("session") if meta.get("session_agent") == agent else None
            job = ChatJob(message, meta.get("project") or project, session, cid, agent, model, effort or "")
            job.attachments = self.store.attachments(cid, attachments or [])
            job.note = note or ""
            try:                               # what the person changed by hand since the last reply goes with the message
                by_hand = cite.hand_note(self.store.events(cid))
            except ConversationError:
                by_hand = ""
            if by_hand:
                job.note = (job.note + "\n\n" if job.note else "") + by_hand
            try:                               # and the calls they ran again from the conversation
                again = cite.retry_note(self.store.events(cid))
            except ConversationError:
                again = ""
            if again:
                job.note = (job.note + "\n\n" if job.note else "") + again
            job.before = self._project_ids()
            job.ask = bool(ask)
            # what the agent may use for this message (the composer's chips): the web only when chat allows it at all;
            # None keeps the setting. Written into the transcript with the message.
            job.web = None if web is None else bool(web)
            job.head0 = self._head(job.project)
            job.purpose = meta.get("purpose") if meta.get("purpose") in PURPOSES else None
            user = {"t": "user", "text": message}
            if resume:
                user["resume"] = resume
                job.bare = True
            if job.web is not None:
                user["reach"] = {"web": job.web}
            if job.attachments:
                user["attachments"] = job.attachments
            job.events[0] = self.store.append(cid, user)
            self.jobs[job.id] = job
        job.thread = threading.Thread(target=self._run, args=(job, adapter, exe), daemon=True, name=f"form-chat-{job.id}")
        job.thread.start()
        return job

    def shutdown(self, seconds: float = 15.0) -> None:
        """The app is quitting: stop every running message and wait (up to `seconds`) until each has ended with the
        agent and its tool server, so nothing keeps running in a conversation's folder after Form Studio is gone."""
        jobs = list(self.jobs.values())
        for j in jobs:
            if j.state == "running":
                self.stop(j.id)
        end = time.time() + seconds
        for j in jobs:
            t = getattr(j, "thread", None)
            if t is not None and t.is_alive():
                t.join(max(0.0, end - time.time()))

    def resume(self, cid: str, agent: str | None = None, model: str | None = None, effort: str | None = None,
               ask: bool = True) -> ChatJob:
        """Retry the last request of a conversation. When tool calls already ran in it, the agent gets a continue
        prompt from the last finished step (continue_prompt) on the same session, so a long request is not started
        again from its brief; when nothing ran, the request itself is sent again, with its files. Used by the app's
        Retry, `form chat --resume` and POST /api/conversations/<id>/resume."""
        evs = self.store.events(cid)
        req = last_request(evs)
        if req is None:
            raise RuntimeError("There is no message to retry in this conversation.")
        meta = self.store.meta(cid)
        got = continue_prompt(evs, None)
        if got is not None:
            prompt, info = got
            if info.get("head") is None:
                h = self._head(meta.get("project"))
                if h:
                    info["head"] = h
                    prompt = prompt.replace("Last completed step: " + info["step"] + ".",
                                            "Last completed step: " + info["step"] + f" → r{h:02d}.")
            return self.send(prompt, cid, None, agent, model, effort, ask=ask, resume=dict(info, of=req.get("ts")))
        ids = [a.get("id") for a in req.get("attachments") or [] if a.get("id")]
        return self.send(str(req.get("text") or ""), cid, None, agent, model, effort, ids, ask=ask)

    def start(self, message: str, project: str | None = None, session: str | None = None) -> ChatJob:
        """The older entry point (web bench): continue the conversation that owns `session`, or start a new one."""
        cid = None
        if session:
            cid = next((m["id"] for m in self.store.list() if m.get("session") == session), None)
        try:
            return self.send(message, cid, project)
        except ConversationError as e:
            raise RuntimeError(str(e))

    def stop(self, jid: str) -> bool:
        """Stop a running message, by job id or conversation id."""
        j = self.jobs.get(jid) or next(iter(self.running(jid)), None)
        if not j or j.state != "running":
            return False
        j.stop_asked = True
        if j.conversation:
            ask_mod.close_all(self.ask_dir(j.conversation), "stopped")
        if j.proc and j.proc.poll() is None:
            # the whole process tree, in the background: on Windows the CLI is node.exe under a cmd.exe shim
            threading.Thread(target=stop_tree, args=(j.proc,), daemon=True, name=f"form-stop-{j.id}").start()
        return True

    # ---- one call, again ----------------------------------------------------------------------------------------
    # The stream contract for a plan that ticks and a call that can be run again (the conversation draws both):
    #   result of plan_design   "plan": [line, ...] and "plan_steps": [{"n", "id", "label", "tool"}, ...]
    #   tool                    "step": {"n", "id", "status": "active"} when the call serves a step of the plan
    #                           (cite.step_for: it names the step's feature, or it is the plan's first create_design);
    #                           "retry": true when the call can be run again by itself (cite.RETRYABLE, arguments kept)
    #   result                  "step": {"n", "id", "status": "done" | "failed"} for such a call;
    #                           "plan_marks": [{"n", "id", "status": "failed", "why"}] for features a partial build left out
    #   tool run again          "retry_of": the id of the call it repeats, "by": "you"
    # A step no call has served is pending: nothing here guesses.
    CALL_MAX = 400_000                       # a call's arguments are kept up to this many bytes of JSON

    def _calls_dir(self, cid: str) -> Path:
        return self.store.dir(cid) / "calls"

    @staticmethod
    def _call_file(folder: Path, call_id: str) -> Path:
        return folder / (re.sub(r"[^A-Za-z0-9_.-]", "_", str(call_id))[:120] + ".json")

    def _keep_call(self, cid: str | None, call_id, name: str, args) -> bool:
        """Keep a call's arguments beside the conversation, so that one call can be run again. False when it is not
        a call that may be (cite.RETRYABLE) or its arguments are not a JSON object of a sane size."""
        if not cid or not call_id or name not in cite.RETRYABLE:
            return False
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                return False
        if args is None:
            args = {}
        if not isinstance(args, dict):
            return False
        try:
            text = json.dumps({"name": name, "args": args}, ensure_ascii=False)
            if len(text.encode("utf-8")) > self.CALL_MAX:
                return False
            folder = self._calls_dir(cid)
            folder.mkdir(parents=True, exist_ok=True)
            self._call_file(folder, call_id).write_text(text, encoding="utf-8")
            return True
        except (OSError, TypeError, ValueError, ConversationError):
            return False

    def _plan_of(self, cid: str | None) -> list:
        """The newest plan of the conversation (the plan_steps of its last plan_design result), or []."""
        if not cid:
            return []
        try:
            for e in reversed(self.store.events(cid)):
                if e.get("t") == "result" and e.get("plan_steps"):
                    return list(e["plan_steps"])
        except ConversationError:
            pass
        return []

    def retry_call(self, cid: str, call_id: str, timeout: float = 600) -> dict:
        """Run one tool call of the conversation again, with the arguments it had: that call alone, not the message.
        It is recorded as a call made by the person ("retry_of"), its result beside it, and a line the agent reads with
        the next message. Refused while the agent works, and for a call that may not be repeated."""
        self.store.meta(cid)
        if self.running(cid):
            raise ConversationError("The agent is still working. Run the call again when it has finished.")
        f = self._call_file(self._calls_dir(cid), call_id)
        try:
            spec = json.loads(f.read_text(encoding="utf-8"))
            name, args = str(spec["name"]), spec["args"]
        except (OSError, ValueError, KeyError, TypeError):
            raise ConversationError("This call's arguments were not kept, so it cannot be run again by itself.")
        if name not in cite.RETRYABLE or not isinstance(args, dict):
            raise ConversationError("This call is not one that can be run again by itself.")
        new_id = "again-" + uuid.uuid4().hex[:10]
        plan = self._plan_of(cid)
        done = {e["step"]["n"] for e in self.store.events(cid)
                if e.get("t") == "result" and isinstance(e.get("step"), dict) and e["step"].get("status") == "done"}
        step = cite.step_for(plan, name, args, done)
        tool = {"t": "tool", "id": new_id, "name": name, "input": _short(args), "retry_of": str(call_id), "by": "you"}
        if step:
            tool["step"] = dict(step, status="active")
        if self._keep_call(cid, new_id, name, args):
            tool["retry"] = True
        self.store.append(cid, tool)
        mcp = self._mcp(None)
        env = dict(os.environ, **mcp["env"], FORM_CONVERSATION=cid, PYTHONIOENCODING="utf-8")
        cmd = [sys.executable, "-m", "form.retry_call", str(self._call_file(self._calls_dir(cid), new_id) if tool.get("retry") else f)]
        try:
            r = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                               cwd=str(Path(__file__).resolve().parent.parent) if not getattr(sys, "frozen", False) else None)
            line = next((ln for ln in reversed(r.stdout.splitlines()) if ln.startswith("{")), "")
            out = json.loads(line) if line else {"ok": False, "text": (r.stderr or "The call did not answer.").strip()[-600:]}
        except subprocess.TimeoutExpired:
            out = {"ok": False, "text": f"The call did not finish in {int(timeout)} s and was stopped."}
        except (OSError, ValueError) as e:
            out = {"ok": False, "text": f"The call could not be run: {e}"}
        full = str(out.get("text") or "")
        ev = {"t": "result", "id": new_id, "ok": bool(out.get("ok")), "image": False, "text": full[:300]}
        job = ChatJob("", self.store.meta(cid).get("project"), None, cid)
        job.tools[new_id] = name
        job.inputs[new_id] = tool["input"]
        self._enrich(job, ev, full)
        src = cite.source_of(name, tool["input"], full, ev["ok"])
        if src:
            ev["source"] = src
        elif ev["ok"] and cite.figures(full):     # not a source, yet what the reply's figures may rest on
            ev["figures"] = cite.figures(full)
        if name == "plan_design" and ev["ok"]:
            if cite.plan_steps(full):
                ev["plan"], ev["plan_steps"] = cite.plan_steps(full), cite.plan_rows(full)
        if step:
            ev["step"] = dict(step, status="done" if ev["ok"] else "failed")
            self._plan_marks(ev, plan)
        self.store.append(cid, ev)
        self.store.append(cid, {"t": "act", "by": "You", "retried": new_id,
                                "text": f"Ran {name} again: " + ("it went through." if ev["ok"] else "it failed again. " + full[:160])})
        return {"id": new_id, "ok": ev["ok"], "text": ev["text"]}

    @staticmethod
    def _plan_marks(ev: dict, plan: list) -> None:
        """Features a partial build left out are steps that failed: named on the result (plan_marks)."""
        by_id = {r["id"]: r for r in plan if r.get("id")}
        marks = [{"n": by_id[x["feature"]]["n"], "id": x["feature"], "status": "failed", "why": str(x.get("reason") or "")[:200]}
                 for x in ev.get("left_out") or [] if isinstance(x, dict) and x.get("feature") in by_id]
        if marks:
            ev["plan_marks"] = marks

    def note(self, cid: str, by: str, text: str) -> dict:
        """Record what another agent did while this conversation was open (shown as a quiet line)."""
        return self.store.append(cid, {"t": "act", "by": str(by)[:60], "text": str(text)[:400]})

    # ---- questions from the agent (ask_user) -------------------------------------------------------------------
    def ask_dir(self, cid: str) -> Path:
        return self.store.dir(cid) / "ask"

    def ask_image(self, cid: str, qid: str) -> Path:
        """The picture a measurement question points at (copied into the ask folder by ask_measurement)."""
        folder = self.ask_dir(cid)
        q = ask_mod.read_question(folder, qid)
        name = (q or {}).get("image")
        f = folder / name if name and re.fullmatch(r"[0-9a-f]{10}\.(png|jpg|jpeg)", name) else None
        if f is None or not f.is_file():
            raise ConversationError("That question has no picture.")
        return f

    def answer(self, cid: str, qid: str, text: str = "", choices: list | None = None, extra: dict | None = None) -> dict:
        """The person's answer to the agent's question: handed to the waiting tool and kept in the conversation.
        extra: what answering did besides words (a measurement: value, method, source, rev; form/start.answer)."""
        try:
            a = ask_mod.answer(self.ask_dir(cid), qid, text, choices, extra)
        except ask_mod.AskError as e:
            raise ConversationError(str(e))
        j = self.job_for(cid)
        ev = {"t": "answer", "id": qid, "text": a["text"], "choices": a["choices"], **(extra or {})}
        if j and j.state == "running":
            if j.waiting and j.waiting.get("id") == qid:
                j.waiting = None
            self._add(j, ev)
            return ev
        return self.store.append(cid, ev)

    def _watch_asks(self, job: ChatJob) -> None:
        """While the agent runs: show each new question in the conversation, and close the ones nobody answered."""
        folder = self.ask_dir(job.conversation)
        while job.state == "running":
            try:
                for q in ask_mod.questions(folder):
                    if q["id"] not in job.asked and q["state"] == "open":
                        job.asked.add(q["id"])
                        ev = {"t": "ask", "id": q["id"], "question": q["question"], "choices": q["choices"],
                              "multi": q["multi"], "free": q["free"], "why": q["why"], "kind": q["kind"],
                              "timeout": q.get("timeout")}
                        if q["kind"] == "measure":              # a guided measurement card (ask_measurement)
                            ev.update({k: q.get(k) for k in ask_mod.MEASURE_FIELDS})
                            if q.get("image"):
                                ev["image_url"] = f"/api/conversations/{job.conversation}/ask/{q['id']}/image"
                        self._add(job, ev)
                        job.waiting = {k: v for k, v in ev.items() if k not in ("t", "timeout")}
                    elif q["id"] in job.asked and q["state"] == "closed" and job.waiting and job.waiting["id"] == q["id"]:
                        job.waiting = None
                        self._add(job, {"t": "answer", "id": q["id"], "closed": q.get("reason") or "timeout"})
            except (OSError, ConversationError):
                pass
            time.sleep(0.2)

    def _close_asks(self, job: ChatJob) -> None:
        if not job.conversation:
            return
        reason = "stopped" if job.stop_asked else "ended"
        ask_mod.close_all(self.ask_dir(job.conversation), reason)
        if job.waiting:
            self._add(job, {"t": "answer", "id": job.waiting["id"], "closed": reason})
            job.waiting = None

    # ---- one run -----------------------------------------------------------------------------------------------
    def _head(self, pid: str | None) -> int | None:
        if not pid:
            return None
        try:
            return int(json.loads((self.data / pid / "project.json").read_text(encoding="utf-8")).get("head"))
        except (OSError, ValueError, TypeError):
            return None

    def _project_ids(self) -> set:
        try:
            return {d.name for d in self.data.iterdir() if (d / "project.json").exists()}
        except OSError:
            return set()

    def _mcp(self, job: ChatJob | None = None) -> dict:
        # the launcher path may contain spaces ("Application Support"): never split it
        # The tools run from the same code as this chat: the packaged app is its own MCP server, and a source or
        # pip install runs this interpreter on this `form` package. A form-mcp launcher can belong to another
        # checkout or an older install (the venv's entry point), so it is never used here.
        cmd0, args0 = sys.executable, ["-m", "form.mcp_server"]
        env = {"FORM_DATA": str(self.data)}
        env["FORM_ISOLATED"] = "1" if isolation.isolated() else "0"   # the tool server reads the host as this app does
        if not getattr(sys, "frozen", False):
            here = str(Path(__file__).resolve().parent.parent)
            rest = [x for x in os.environ.get("PYTHONPATH", "").split(os.pathsep) if x and x != here]
            env["PYTHONPATH"] = os.pathsep.join([here] + rest)
        if self.cfg.get("_path") and Path(str(self.cfg["_path"])).exists():
            env["FORM_CONFIG"] = self.cfg["_path"]
        if job is not None and job.ask and job.conversation:          # ask_user reaches this conversation
            env[ask_mod.ENV_DIR] = str(self.ask_dir(job.conversation))
            env[ask_mod.ENV_TIMEOUT] = str(int(self._ask_timeout()))
        if job is not None and job.conversation:                      # what the agent saves can name its conversation
            env["FORM_CONVERSATION"] = job.conversation
        if job is not None and job.purpose:                           # designs created in this run get this purpose
            from .start import ENV_PURPOSE
            env[ENV_PURPOSE] = job.purpose
        if job is not None:                                           # the tools offered up front (form/mcp_toolsets.py)
            env["FORM_TOOLSET"] = self.toolset(self.adapters.get(job.agent))
        return {"command": cmd0, "args": args0 + ["--no-bench"], "env": env}

    def toolset(self, adapter) -> str:
        """FORM_TOOLSET for an agent's run (form/mcp_toolsets.py for_agent)."""
        from .mcp_toolsets import for_agent
        return for_agent(self.cfg, adapter)

    def _quiet_limit(self) -> float:
        """[chat] quiet_limit_s: the silence an agent may keep before chat stops it (0: never)."""
        try:
            return max(0.0, float(self.cfg.get("chat", {}).get("quiet_limit_s", QUIET_LIMIT_S)))
        except (TypeError, ValueError):
            return QUIET_LIMIT_S

    def _ask_timeout(self) -> float:
        try:
            return max(30.0, float(self.cfg.get("chat", {}).get("ask_timeout_s", ask_mod.DEFAULT_TIMEOUT)))
        except (TypeError, ValueError):
            return ask_mod.DEFAULT_TIMEOUT

    def _system(self, job: ChatJob) -> str:
        return system_prompt(self.cfg, job.project, self.adapters.get(job.agent), job.message)

    def _prompt(self, job: ChatJob, with_recap: bool) -> str:
        parts = []
        if with_recap and job.conversation:
            lines = []
            for e in self.store.events(job.conversation)[:-1]:
                if e.get("t") == "user" and not e.get("resume"):
                    lines.append("User: " + str(e.get("text", "")))
                elif e.get("t") == "text" and not e.get("stub"):
                    lines.append("Assistant: " + str(e.get("text", "")))
            recap = "\n".join(lines)[-RECAP_CHARS:]
            try:
                forked = bool(self.store.meta(job.conversation).get("parent"))
            except ConversationError:
                forked = False
            if recap.strip() and forked:
                parts.append("This conversation continues from an earlier one (a branch of it; its agent session is not "
                             "carried over, so this is a transcript; check the project with Form Studio's tools rather "
                             "than trusting it):\n" + recap + "\n\nNow:")
            elif recap.strip():
                parts.append("Earlier in this conversation (the earlier agent session is not available, so this is a "
                             "transcript; check the project with Form Studio's tools rather than trusting it):\n" + recap + "\n\nNow:")
        parts.append(job.message)
        if job.gating or job.bare:             # a continuation (the gate's, a resume): its message only, no files again
            return "\n\n".join(parts)
        line = self._purpose_line(job.purpose)
        if line:
            parts.append(line)
        if getattr(job, "note", ""):
            parts.append(job.note)
        if job.attachments:
            d = self.store.files_dir(job.conversation)
            what = {"image": "image", "pdf": "PDF; read_document(path) also opens it page by page",
                    "cad": "CAD part, mesh or scan; triage(path) says what it is and the route; reconstruct(path) makes "
                           "a mesh editable; import_reference(project, path) keeps it as a reference",
                    "sketch": "sketch drawn in Form Studio; its geometry is below"}

            def hint(a):
                h = what.get(a["kind"], a["kind"])
                k = formats.kind_of(a["file"])
                if a["file"].lower().endswith(".3mf"):          # read with lib3mf: named parts, placed as in the slicer
                    h = "3MF with named parts, Bambu, Orca and MakerWorld layouts included; use import_reference(project, path)"
                elif k == "pointcloud":
                    h = ("point cloud from a scanner; triage(path) makes a surface from the points first and routes it "
                         "like a mesh; reconstruct(path) and import_reference(project, path) take it as it is")
                elif k == "2d":
                    h = "2D drawing; triage(path) gives its outlines and sizes (route profile)"
                elif k == "archive":
                    h = "zip; triage(path) unpacks it safely and gives each file inside its route and path"
                if a["kind"] == "cad" and (a.get("mesh") or {}).get("class") in ("heavy", "very heavy"):
                    h += f"; a {a['mesh']['class']} mesh: triage(path) and reconstruct(path) handle its size themselves"
                src = a.get("source") or {}
                if src.get("url"):
                    h += f"; from {src['url']}" + (f", licence: {src['license']}" if src.get("license") else "")
                return h
            parts.append("Attached files:\n" + "\n".join(f"- {d / a['file']} ({hint(a)})" for a in job.attachments))
            for a in job.attachments:
                if a["kind"] == "sketch":
                    parts.append(self._sketch_block(d / a["file"]))
        return "\n\n".join(parts)

    SKETCH_HEADING = "Sketch drawn in Form Studio (structured geometry, mm, y up):"
    SKETCH_CHARS = 12000

    def _sketch_block(self, f: Path) -> str:
        """A sketch's JSON inline, compact, so the agent reads exact numbers; cut by whole primitives when long."""
        from . import sketch as sketch_mod
        try:
            s = sketch_mod.validate(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError) as e:
            return f"{self.SKETCH_HEADING} {f.name}\n(could not be read: {e})"
        try:
            summary = sketch_mod.summarize(s)["text"]
        except ValueError:
            summary = ""
        dump = lambda o: json.dumps(o, separators=(",", ":"), ensure_ascii=False)  # noqa: E731
        text = dump(s)
        if len(text) > self.SKETCH_CHARS:
            n, total = len(s["primitives"]), len(s["primitives"])
            while n > 0 and len(text) > self.SKETCH_CHARS:
                n = n * 3 // 4
                text = dump(dict(s, primitives=s["primitives"][:n], truncated=True, primitives_total=total))
        return f"{self.SKETCH_HEADING} {f.name}\n{text}" + (f"\nSummary: {summary}" if summary else "")

    def _purpose_line(self, purpose: str | None) -> str:
        if not purpose:
            return ""
        from . import start
        printer = None
        if purpose == "print":
            st = getattr(self, "studio", None)
            try:
                printer = start.state(st)["printer"]["name"] if st is not None else start.printer_name_cfg(self.cfg)
            except Exception:
                printer = None
        return start.purpose_line(purpose, printer)

    def _run(self, job: ChatJob, adapter, exe: str) -> None:
        if getattr(adapter, "inline", False):
            return self._run_inline(job, adapter)
        c = self.cfg.get("chat", {})
        cwd = self.store.dir(job.conversation) if job.conversation else self.data
        had_history = bool(job.conversation) and self.store.meta(job.conversation).get("messages", 0) > 1
        if job.conversation:
            threading.Thread(target=self._watch_asks, args=(job,), daemon=True, name=f"form-ask-{job.id}").start()
        try:
            while True:                                 # a second pass only for the end-of-run gate
                for attempt in (1, 2):
                    job.session0 = job.session
                    tmp = Path(tempfile.mkdtemp(prefix="form-chat-"))
                    fdir = self.store.files_dir(job.conversation) if job.conversation else cwd
                    files = [fdir / a["file"] for a in job.attachments]
                    run = Run(message=self._prompt(job, with_recap=had_history and not job.session),
                              system=self._system(job), turn=beauty_protocol(job.message, adapter),
                              model=job.model, effort=self._effort(job, adapter, exe), session=job.session, cwd=cwd, scratch=tmp, mcp=self._mcp(job),
                              tool_timeout_s=self._ask_timeout() + 300, quiet_limit_s=self._quiet_limit(), tool_search=str(c.get("tool_search", "auto")),
                              web=bool(c.get("web", True)) and getattr(job, "web", None) is not False, budget_usd=float(c.get("budget_usd_per_message", 3.0)),
                              images=[f for f, a in zip(files, job.attachments) if a["kind"] == "image"], files=files)
                    job.parser = adapter.parser()
                    if hasattr(job.parser, "stall_s") and not os.environ.get("FORM_AGY_STALL_S", "").strip():
                        job.parser.stall_s = self._quiet_limit()         # Settings › Agents (form/config_edit.py)
                    n0, err_text = len(job.events), ""
                    saved0 = self.store.meta(job.conversation).get("events", 0) if job.conversation else 0
                    try:
                        cmd = adapter.command(run, exe)
                        # the prompt goes on stdin (run.stdin), never the command line: cmd.exe refuses a line over
                        # 8191 characters ("The input line is too long."), so a longer one is refused here, plainly
                        check_command_line(cmd, adapter.label)
                        job.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                                    stdin=subprocess.PIPE if run.stdin is not None else subprocess.DEVNULL,
                                                    text=True, encoding="utf-8", errors="replace", cwd=str(cwd), bufsize=1,
                                                    env=dict(os.environ, **getattr(adapter, "env", {}), **secrets.agent_env(adapter.id),
                                                             **adapter.run_env(run)), **own_group())
                        feed_stdin(job.proc, run.stdin)
                        if job.stop_asked:                  # Stop pressed while this run was being started (after a
                            stop_tree(job.proc)             # network wait): stop() saw the previous process
                        err_buf: list[str] = []
                        drain = threading.Thread(target=_drain, args=(job.proc, err_buf, job), daemon=True)
                        drain.start()
                        job.last_line, job.stalled = time.time(), 0.0
                        if type(job.parser).silence_limit is not Parser.silence_limit:
                            threading.Thread(target=self._stall_watch, args=(job, job.proc), daemon=True,
                                             name=f"form-stall-{job.id}").start()
                        for line in job.proc.stdout:
                            job.touch()
                            if line.strip() and not line.lstrip().startswith(("{", "[")):
                                job.unread += 1
                            self._event(job, line)
                        job.proc.wait()
                        self._event(job, None)                      # what the parser still owes (CLIs without an end event)
                        if job.stalled and not job.stop_asked:      # stopped by _stall_watch: say why, plainly
                            card = stall_card(adapter.label, job.stalled)
                            job.error = card["message"]
                            self._add(job, {"t": "error", "text": card["message"], "hint": card["hint"], "kind": "stalled"})
                        drain.join(timeout=2)
                        err_text = "".join(err_buf)
                        for pipe in (job.proc.stdout, job.proc.stderr):
                            try:
                                pipe.close()
                            except (OSError, ValueError):
                                pass
                    finally:
                        shutil.rmtree(tmp, ignore_errors=True)
                    rc = job.proc.returncode
                    said = any(e["t"] in ("text", "tool") for e in job.events[n0:])
                    if (attempt == 1 and job.session and not job.stop_asked and rc != 0 and not said
                            and adapter.resume_failed(err_text + " " + (job.error or ""), job.events[n0:])):
                        # the CLI no longer has that session: say so, then send again with a transcript instead
                        job.session, job.error = None, None
                        del job.events[n0:]
                        if job.conversation:
                            self.store.truncate(job.conversation, saved0)
                            self.store.update(job.conversation, session=None, session_agent=None)
                        continue
                    break
                self._close_asks(job)                           # before the state changes: a reader sees it with the end
                ended = any(e["t"] == "end" for e in job.events[n0:])
                # Save the last events first and only then say the job is over: a reader that sees "failed" or
                # "stopped" must also find its error or end event (found on a slow Windows runner).
                if job.stop_asked:
                    if not ended:
                        self._add(job, {"t": "end", "stopped": True, "cost_usd": None, "steps": job.steps,
                                        "seconds": round(time.time() - job.started, 1), "agent": job.agent})
                    job.state = "stopped"
                elif rc == 0 and not job.error:
                    if self._gate(job):
                        had_history = True
                        continue
                    job.state = "done"
                    from . import connect
                    connect.clear_auth(adapter.id)                  # it answered: signed in after all
                elif self._network_failed(job, err_text) and self._wait_network(job, adapter):
                    had_history = True                          # resumed: the same session, from the last step
                    continue
                else:
                    if job.stop_asked:                           # stopped while it waited for the network
                        self._add(job, {"t": "end", "stopped": True, "cost_usd": None, "steps": job.steps,
                                        "seconds": round(time.time() - job.started, 1), "agent": job.agent})
                        job.state, job.net_error = "stopped", ""
                        break
                    if (not job.net_error and job.net_resumes >= NET_RESUMES_MAX
                            and is_network_error(job.error or (err_text or "")[-2000:])):
                        job.net_error = job.error or _short(err_text.strip(), 800)   # dropped again after the last resume
                    if job.net_error:                            # the wait ended without the network: say it once
                        job.error = job.net_error
                        self._add(job, {"t": "error", "text": job.error, "kind": "network",
                                        "hint": "Retry continues from the last finished step."})
                        job.net_error = ""
                        job.state = "failed"
                        break
                    if not job.error:
                        job.error = err_text.strip()[-800:] or f"{adapter.label} exited with code {rc}"
                        said = job.error + " " + err_text
                        known = self._limit(job, said) or _live_remedy("override", adapter, said) \
                            or self._explain(adapter, job.error) or compat.diagnose(
                            adapter.id, adapter.label, exe, rc, err_text, job.unread,
                            sum(1 for e in job.events[n0:] if e["t"] in ("start", "text", "tool", "end")), __version__) \
                            or _live_remedy("fallback", adapter, said)
                        if known:                                   # a known failure, said plainly with the fix inside FORM
                            job.error = known["message"]
                            self._add(job, {"t": "error", "text": known["message"], "hint": known.get("hint", ""),
                                            **({k: known[k] for k in ("kind", "agent", "until") if known.get(k)}
                                               if known.get("kind") == "usage_limit" else
                                               {k: known[k] for k in ("kind", "link", "agent", "remedy") if known.get(k)})})
                        else:
                            self._add(job, {"t": "error", "text": job.error})
                    self._forget_session(job, n0)
                    job.state = "failed"
                break
        except (OSError, ConversationError, CommandTooLong) as e:
            job.error = str(e)
            self._add(job, {"t": "error", "text": job.error})
            job.state = "failed"
        finally:
            job.live = None
            self._close_asks(job)

    def _forget_session(self, job: ChatJob, n0: int) -> None:
        """A run that failed before any reply or tool call started a session the CLI may never have saved (Gemini
        CLI then answers every later --resume with "No previous sessions found"): go back to the session the
        conversation had before it, so the next message is not tied to one that does not exist."""
        if job.session == job.session0 or any(e["t"] in ("text", "tool") for e in job.events[n0:]):
            return
        job.session = job.session0
        if job.conversation:
            try:
                self.store.update(job.conversation, session=job.session0,
                                  **({} if job.session0 else {"session_agent": None}))
            except ConversationError:
                pass

    def _stall_watch(self, job: ChatJob, proc) -> None:
        """Stop a CLI whose stream went silent longer than its parser says is normal (Parser.silence_limit), so a CLI
        that hangs after its reply (Antigravity CLI, agy#318) ends with a plain error instead of a chat that never
        finishes. A question waiting for the person (ask_user) is never a stall."""
        while proc.poll() is None and not job.stop_asked:
            time.sleep(STALL_POLL_S)
            parser = job.parser
            try:
                limit = parser.silence_limit() if parser is not None else None
            except Exception:
                limit = None
            allow = quiet_allowance(limit, job.longest_quiet)
            job.quiet_limit = allow
            if not allow or job.waiting or proc.poll() is not None:
                continue
            if time.time() - job.last_line > allow:
                job.stalled = float(allow)
                stop_tree(proc, grace=10)
                return

    # ---- the network ------------------------------------------------------------------------------------------------
    def _can_wait(self, job: ChatJob) -> bool:
        return not job.stop_asked and job.net_waited < NET_WAIT_MAX_S and job.net_resumes < NET_RESUMES_MAX

    def _network_failed(self, job: ChatJob, err_text: str = "") -> bool:
        """The run ended because the network went. A run that already said why it ended (job.error: a usage limit,
        a sign-in, a budget) is judged by that alone; the agent's stderr is read only when it said nothing, so a
        limit is never mistaken for a drop because a retry line on stderr mentions the connection."""
        if not self._can_wait(job):
            return False
        if job.net_error:
            return True
        if job.error:
            return is_network_error(job.error)
        return is_network_error((err_text or "")[-2000:])

    @staticmethod
    def _online(adapter, timeout: float = 4.0) -> bool | None:
        """Whether the agent's server can be reached: a name lookup and a TCP connection to the host it talks to
        (Adapter.network_host; nothing is sent). None when the adapter names no host: the next try is the test."""
        import socket
        host = getattr(adapter, "network_host", "") or ""
        if callable(host):
            try:
                host = host()
            except Exception:                       # noqa: BLE001
                host = ""
        if not host:
            return None
        h, _, port = str(host).partition(":")
        try:
            with socket.create_connection((h, int(port or 443)), timeout=timeout):
                return True
        except (OSError, ValueError):
            return False

    def _wait_network(self, job: ChatJob, adapter) -> bool:
        """A run ended because the network was gone: say so calmly, wait for it with backoff (NET_BACKOFF_S, up to
        NET_WAIT_MAX_S for this message; Stop ends the wait), then continue the same session from the last finished
        step (continue_prompt), or send the request again when nothing had run. False: stopped, or no network."""
        since = time.time()
        err = job.net_error or job.error or ""
        job.net_error = job.net_error or err
        self._add(job, {"t": "wait", "kind": "network", "text": "Waiting for the network… resumes on its own",
                        "detail": _short(err, 200), "max_s": round(NET_WAIT_MAX_S - job.net_waited)})
        online = False
        while self._can_wait(job):                   # the attempt count lives on the job: a drop right after a
            attempt = job.net_attempts               # resume waits longer, never the first backoff step again
            pause = NET_BACKOFF_S[min(attempt, len(NET_BACKOFF_S) - 1)]
            pause = min(pause, max(1.0, NET_WAIT_MAX_S - job.net_waited))
            job.waiting_net = {"since": since, "next": time.time() + pause, "attempt": attempt + 1}
            job.live = {"kind": "wait", "name": "network", "chars": 0, "text": ""}
            end = time.time() + pause
            while time.time() < end and not job.stop_asked:
                time.sleep(min(0.25, max(0.0, end - time.time())))
            job.net_waited += pause
            job.net_attempts += 1
            if job.stop_asked:
                break
            ok = self._online(adapter)
            if ok is not False:                       # reachable, or no host to test: try the agent again
                online = True
                break
        job.waiting_net = None
        job.live = None
        if job.stop_asked or not online:
            return False
        job.net_resumes += 1
        job.call_started.clear()                      # the dropped run's calls never answer: no stale "Running <tool>"
        got = continue_prompt(job.events, self._head(job.project)) if any(
            e.get("t") == "tool" for e in job.events) else None
        job.error, job.net_error = None, ""
        if got is not None:
            prompt, info = got
            job.message, job.bare = prompt, True
            self._add(job, {"t": "user", "text": prompt, "resume": dict(info, auto=True, why="network",
                                                                         waited_s=round(time.time() - since))})
        else:                                         # nothing ran: the request itself again (marked, not shown twice)
            self._add(job, {"t": "user", "text": job.message, "resume": {"auto": True, "why": "network", "again": True,
                                                                          "waited_s": round(time.time() - since)}})
        return True

    def _run_inline(self, job: ChatJob, adapter, again: bool = False) -> None:
        """An API agent: the loop runs in this thread (form/agents/api.py); its events take the same path as a CLI's.
        again: the end-of-run gate's continuation (the question watcher is already running)."""
        from .agents.api import Control, SessionGone
        c = self.cfg.get("chat", {})
        cwd = self.store.dir(job.conversation) if job.conversation else self.data
        had_history = again or (bool(job.conversation) and self.store.meta(job.conversation).get("messages", 0) > 1)
        if job.conversation and not again:
            threading.Thread(target=self._watch_asks, args=(job,), daemon=True, name=f"form-ask-{job.id}").start()
        failure = None
        try:
            for attempt in (1, 2):
                fdir = self.store.files_dir(job.conversation) if job.conversation else cwd
                files = [fdir / a["file"] for a in job.attachments]
                run = Run(message=self._prompt(job, with_recap=had_history and not job.session),
                          system=self._system(job),
                          model=job.model, effort=job.effort, session=job.session, cwd=cwd, scratch=cwd, mcp=self._mcp(job),
                          tool_timeout_s=self._ask_timeout() + 300, quiet_limit_s=self._quiet_limit(), web=False,
                          budget_usd=float(c.get("budget_usd_per_message", 3.0)),
                          images=[f for f, a in zip(files, job.attachments) if a["kind"] == "image"], files=files)
                job.parser = None
                job.proc = Control()
                try:
                    failure = adapter.execute(run, self._cfgd(), lambda evs: self._events(job, evs), job.proc)
                except SessionGone:
                    if attempt == 1 and job.session:      # the saved history is gone: send again with a transcript
                        job.session = None
                        if job.conversation:
                            self.store.update(job.conversation, session=None, session_agent=None)
                        continue
                    raise
                break
            self._close_asks(job)
            if job.stop_asked:
                if not any(e["t"] == "end" for e in job.events[1:]):
                    self._add(job, {"t": "end", "stopped": True, "cost_usd": None, "steps": job.steps,
                                    "seconds": round(time.time() - job.started, 1), "agent": job.agent})
                job.state = "stopped"
            elif failure and is_network_error(str(failure.get("message", "")) + " " + str(failure.get("detail", "")))\
                    and self._can_wait(job):
                job.net_error = str(failure["message"])
                if self._wait_network(job, adapter):
                    return self._run_inline(job, adapter, again=True)
                if job.stop_asked:
                    self._add(job, {"t": "end", "stopped": True, "cost_usd": None, "steps": job.steps,
                                    "seconds": round(time.time() - job.started, 1), "agent": job.agent})
                    job.state = "stopped"
                else:
                    job.error = job.net_error
                    self._add(job, {"t": "error", "text": job.error, "kind": "network",
                                    "hint": "Retry continues from the last finished step."})
                    job.state = "failed"
                job.net_error = ""
            elif failure:
                said = f"{failure.get('message', '')} {failure.get('detail', '')}"
                known = _live_remedy("override", adapter, said) or (
                    None if failure.get("hint") else _live_remedy("fallback", adapter, said))
                if known:                                    # Form Studio Live: a published explanation of this error
                    failure = {**failure, "message": known["message"], "hint": known["hint"], "remedy": known["remedy"]}
                job.error = failure["message"]
                self._add(job, {"t": "error", "text": failure["message"], "hint": failure.get("hint", ""),
                                **({"remedy": failure["remedy"]} if failure.get("remedy") else {})})
                job.state = "failed"
            elif self._gate(job):
                return self._run_inline(job, adapter, again=True)
            else:
                job.state = "done"
        except (OSError, ConversationError, RuntimeError, ValueError) as e:
            job.error = str(e) or type(e).__name__
            self._add(job, {"t": "error", "text": job.error})
            job.state = "failed"
        finally:
            job.live = None
            self._close_asks(job)

    def _add(self, job: ChatJob, ev: dict) -> None:
        if job.conversation:
            try:
                ev = self.store.append(job.conversation, ev)
            except ConversationError:
                ev = dict(ev, ts=time.time())       # the conversation was deleted while it ran
        else:
            ev = dict(ev, ts=time.time())
        job.events.append(ev)

    def _event(self, job: ChatJob, line: str) -> None:
        """One line of the CLI's output: update what is live, save what is finished."""
        if job.parser is None:
            job.parser = self.adapters[job.agent].parser()
        self._events(job, job.parser.finish() if line is None else job.parser.feed(line))

    def _events(self, job: ChatJob, evs: list[dict]) -> None:
        """FORM events from an agent (a CLI's parsed output, or an API agent directly): update what is live, save the rest."""
        adapter = self.adapters[job.agent]
        if evs:
            job.touch()
        for ev in evs:
            t = ev["t"]
            if t == "live":
                job.live = ev["live"]
                continue
            if ev.get("session"):
                if job.session != ev["session"]:
                    job.session = ev["session"]
                    if job.conversation:
                        try:
                            self.store.update(job.conversation, session=job.session, session_agent=job.agent)
                        except ConversationError:
                            pass
            if t == "session":
                continue
            ev = {k: v for k, v in ev.items() if k != "session"}
            if t == "start":
                ev["agent"] = job.agent
                ev["asked"] = job.model
                if getattr(job, "_effort_why", ""):
                    ev["effort"], ev["effort_why"] = job._effort_picked, job._effort_why
                if ev.get("model"):               # learned once the reply finishes: a model that fails is not kept
                    job.model_id = ev["model"]
                    ev["label"] = adapter.model_label(ev["model"])
            elif t == "tool":
                job.steps += 1
                if reply_mod.bare(ev.get("name", "")) == "suggest_replies":
                    job.after_buttons = True
                job.tools[ev.get("id")] = ev.get("name", "")
                job.call_started[ev.get("id")] = time.time()
                job.inputs[ev.get("id")] = ev.get("input", "")
                args = ev.pop("args", None)        # whole, from the adapter: kept beside the conversation, never in the event
                if job.plan is None:
                    job.plan = self._plan_of(job.conversation)
                step = cite.step_for(job.plan, ev.get("name", ""), args if args is not None else ev.get("input", ""), job.plan_done)
                if step:
                    job.step_of[ev.get("id")] = step
                    ev["step"] = dict(step, status="active")
                if self._keep_call(job.conversation, ev.get("id"), ev.get("name", ""), args):
                    ev["retry"] = True
            elif t == "result":
                full = ev.pop("full", "") or ""
                t0 = job.call_started.pop(ev.get("id"), None)
                if t0 is not None:                # how long it took: the live block's recent steps, and the record
                    ev["s"] = round(time.time() - t0, 1)
                    job.recent.append({"name": ev.get("name") or job.tools.get(ev.get("id"), ""), "s": ev["s"],
                                       "ok": bool(ev.get("ok"))})
                    del job.recent[:-8]
                self._enrich(job, ev, full)
                # what the reply rests on is read here, from the call and its result (form/cite.py)
                src = cite.source_of(ev.get("name", ""), job.inputs.get(ev.get("id")), full, bool(ev.get("ok")))
                if src:
                    ev["source"] = src
                elif ev.get("ok") and cite.figures(full):    # not a source, yet the reply's figures may rest on it
                    ev["figures"] = cite.figures(full)
                if ev.get("name") == "plan_design" and ev.get("ok"):
                    steps = cite.plan_steps(full)
                    if steps:
                        ev["plan"] = steps
                        ev["plan_steps"] = job.plan = cite.plan_rows(full)      # a new plan: its steps start over
                        job.plan_done, job.step_of = set(), {}
                step = job.step_of.get(ev.get("id"))
                if step:                          # the call served a step of the plan: done, or failed
                    ev["step"] = dict(step, status="done" if ev.get("ok") else "failed")
                    if ev.get("ok"):
                        job.plan_done.add(step["n"])
                    self._plan_marks(ev, job.plan or [])
                if ev.get("name") == "design_brief" and ev.get("ok"):
                    reqs = cite.brief_requirements(full)      # what the contract will check (Designing.qml)
                    if reqs:
                        ev["brief"] = reqs
                self._note_verdicts(job, ev, full)
                if ev.get("name") == "suggest_replies" and ev.get("ok"):
                    opts = self._suggestions(full)
                    self._add(job, ev)
                    if opts:
                        self._add(job, {"t": "suggest", "options": opts})
                    continue
            elif t == "error" and self._limit(job, str(ev.get("text", ""))):
                card = self._limit(job, str(ev.get("text", "")))   # the CLI's own words carry an upsell: replace them
                job.error = card["message"]
                ev = {"t": "error", "text": card["message"], "hint": card["hint"], "kind": "usage_limit",
                      "agent": card["agent"], "until": card["until"], "again": card.get("again")}
            elif t == "end":
                if ev.get("cost_scope") == "session" and ev.get("cost_total_usd") is not None:
                    # a running session total: the store keeps each session's last total and saves this run's own
                    ev["cost_session"], ev["cost_resumed"] = job.session, job.session0
                    if not job.conversation:
                        ev["cost_usd"] = run_cost(ev["cost_total_usd"], None)
                job.cost = ev.get("cost_usd")
                err = ev.pop("error", None)
                # an API agent ends its stream with "error": None and returns its failure apart (agents/api.py):
                # "failed" says the run did not succeed, so its model is not learned or kept as last used
                failed = bool(ev.pop("failed", False))
                ev.update({"steps": job.steps, "seconds": round(time.time() - job.started, 1), "agent": job.agent})
                self._end_model(job, adapter, ev)
                pid = job.project
                h1 = self._head(pid)
                if pid and h1 is not None and h1 != job.head0:
                    ev["change"] = {"project": pid, "from": job.head0, "to": h1}
                if job.conversation and not err:          # what the Sources say beyond the numbered rows (form/cite.py)
                    try:
                        rows = cite.extra_rows(self.store.events(job.conversation))
                    except ConversationError:
                        rows = []
                    if rows:
                        ev["cite_rows"] = rows
                if not err and not failed:
                    self._close_reply(job)          # the answer is there, and what it left open is said, before the end
                job.after_buttons = False
                self._add(job, ev)
                job.cost = job.events[-1].get("cost_usd")       # the run's own spend, worked out by the store
                from . import usage_signal                     # agent, model, effort, cost (form/usage_signal.py)
                usage_signal.on_chat(job.project, job.agent, getattr(job, "model_id", None) or job.model, job.effort,
                                     job.cost, _tokens(ev))
                if err and _model_unavailable(str(err)):
                    job.error = self._drop_model(job, str(err))
                    self._add(job, {"t": "error", "text": job.error})
                elif err and is_budget_stop(str(err)):         # never the raw "error_max_budget_usd"
                    card = self._budget(job, ev)
                    job.error = card["message"]
                    self._add(job, {"t": "error", "text": card["message"], "hint": card["hint"], "kind": "budget"})
                elif err and is_network_error(str(err)) and self._can_wait(job):
                    job.error = str(err)                     # _run waits for the network and resumes (no card yet)
                    job.net_error = str(err)
                elif err and self._limit(job, str(err)):       # a usage limit: a calm card, no upsell text
                    card = self._limit(job, str(err))
                    said = job.error == card["message"]          # the stream already said it as an error event
                    job.error = card["message"]
                    if not said:
                        self._add(job, {"t": "error", "text": card["message"], "hint": card["hint"], "kind": "usage_limit",
                                    "agent": card["agent"], "until": card["until"], "again": card.get("again")})
                elif err:
                    known = _live_remedy("override", adapter, str(err)) or self._explain(adapter, str(err)) \
                        or _live_remedy("fallback", adapter, str(err))  # a known failure, said plainly
                    if known:
                        job.error = known["message"]
                        self._add(job, {"t": "error", "text": known["message"], "hint": known.get("hint", ""),
                                        **{k: known[k] for k in ("kind", "link", "agent", "remedy") if known.get(k)}})
                    else:
                        job.error = str(err)
                        self._add(job, {"t": "error", "text": job.error})
                elif not failed:
                    if job.model_id and job.model_id != job.model:
                        self.learned.learn(job.agent, job.model, job.model_id, adapter.model_label(job.model_id))                          # a reply came: this model goes first in the menu and is the agent's last
                    used = job.model or "default"
                    if used == "default" and getattr(adapter, "inline", False) and job.model_id:
                        used = job.model_id           # an API provider's Default is its last-used model: name it
                    self.recent.use(job.agent, used)
                continue
            if t == "text":
                if job.gating:                      # a continuation never says again what this message said
                    said = [str(e.get("text", "")) for e in job.events if e.get("t") == "text" and not e.get("stub")]
                    new = reply_mod.fresh(str(ev.get("text", "")), said)
                    if not new:
                        continue
                    ev = dict(ev, text=new)
                if job.after_buttons and self._gate_on() and not job.gating:
                    # after the buttons, a second copy of the answer already given is kept for the record, not shown
                    said = [str(e.get("text", "")) for e in job.events if e.get("t") == "text" and not e.get("stub")]
                    if said and reply_mod.repeats(str(ev.get("text", "")), said):
                        ev = dict(ev, stub=True)
                if ev.get("stub"):
                    pass
                elif job.after_buttons and self._gate_on() and reply_mod.closing(str(ev.get("text", ""))):
                    ev = dict(ev, stub=True)        # "I've added buttons below": kept for the record, never the reply
                else:
                    for pid in job.said_since:
                        job.said_since[pid] += "\n" + str(ev.get("text", ""))
            self._add(job, ev)

    # ---- end-of-run gate ---------------------------------------------------------------------------------------
    def _gate_on(self) -> bool:
        return bool(self.cfg.get("chat", {}).get("fail_gate", True))

    def _note_verdicts(self, job: ChatJob, ev: dict, full: str) -> None:
        """A tool result that reports checks: remember each design's FAIL rows (the latest report wins, so a fix
        clears them), the revision they are about (a report of an earlier revision never gates the head's reply), and
        start listening for the agent to report them. A result that says whether the design is done (get_project,
        verify, every build: form/done.py) also gives its open items, FAIL rows included; done=true clears them all. A
        result that came back lost or cut short is one more open item."""
        if not ev.get("ok"):
            return
        objs = verdict_mod._objects(full)
        self._remember_facts(job, objs)
        for rep in verdict_mod.fails(full):
            pid = rep["project"] or job.project or ""
            job.rev_of[pid] = rep.get("head") if rep.get("head") is not None else self._head(pid)
            if rep["rows"]:
                job.fails[pid] = rep["rows"]
                job.said_since[pid] = ""
                ev.setdefault("verdict", {"project": pid, "verdict": rep["verdict"], "blocking": rep["rows"]})
            else:
                job.fails.pop(pid, None)
                if pid not in job.open:
                    job.said_since.pop(pid, None)

        def answers(o, depth=0):                       # every {done, open} in the result, nested ones too
            if isinstance(o, dict) and depth < 4:
                if isinstance(o.get("done"), bool) and isinstance(o.get("open"), list):
                    yield o
                for x in o.values():
                    yield from answers(x, depth + 1)
        for obj in [a for o in objs for a in answers(o)]:
            pid = obj.get("project") if isinstance(obj.get("project"), str) else (job.project or "")
            rev = verdict_mod._rev(obj)
            job.rev_of[pid] = rev if rev is not None else self._head(pid)
            items = [o for o in obj["open"] if isinstance(o, dict) and o.get("kind") not in ("fail", None)]
            fails = [str(o.get("text")) for o in obj["open"] if isinstance(o, dict) and o.get("kind") == "fail"]
            if obj["done"]:                            # the server's answer for this revision: nothing is open
                job.fails.pop(pid, None)
            elif fails and not job.fails.get(pid):
                job.fails[pid] = fails
                job.said_since[pid] = ""
            if items:                                  # FAIL rows are job.fails; the rest of what is open is here
                job.open[pid] = items
                job.said_since[pid] = ""
            else:
                job.open.pop(pid, None)
        name = str(ev.get("name") or "")
        if "form" in name and re.search(r'"result_truncated"\s*:\s*true|\bresult (?:was )?(?:too large|lost|cut short)\b',
                                        full or "", re.I):
            pid = job.project or ""
            job.open.setdefault(pid, [])
            job.open[pid] = [o for o in job.open[pid] if o.get("kind") != "lost"] + [
                {"kind": "lost", "text": f"the result of {name.split('__')[-1]} was cut short or lost",
                 "do": "read get_project or verify(project) for the whole state"}]
            job.said_since[pid] = ""
            job.rev_of.pop(pid, None)                   # a lost result is open whatever the revision

    def _remember_facts(self, job: ChatJob, objs: list) -> None:
        """What a digest-like result says about a design (its name, head, checks, proof and files), for an answer
        composed from the turn's results when the agent gives none (form/reply.compose)."""
        for o in objs:
            if not isinstance(o, dict):
                continue
            o = o if isinstance(o.get("project"), str) else (o.get("project") if isinstance(o.get("project"), dict) else {})
            pid = o.get("project")
            if not isinstance(pid, str) or not isinstance(o.get("head"), int):
                continue
            f = job.facts.setdefault(pid, {"project": pid})
            f["head"] = o["head"]
            if o.get("name"):
                f["name"] = o["name"]
            checks = [str(c) for c in o.get("checks") or []]
            tally = next((c for c in checks if re.fullmatch(r"\d+ of \d+ passed", c)), None)
            if checks:
                rows = [c for c in checks if c != tally]
                f["checks"] = (tally or f"{sum(1 for c in rows if c.startswith('PASS'))} of {len(rows)} passed") + (
                    "; not passing: " + "; ".join(re.sub(r"\s*\[[^\]]*\]\s*$", "", re.sub(r"^(FAIL|WARN)\s+", "", c))
                                                  for c in rows if not c.startswith(("PASS", "N/A"))) if any(
                        not c.startswith(("PASS", "N/A")) for c in rows) else "")
            proof = o.get("proof")
            if isinstance(proof, dict) and proof.get("summary"):
                f["proof"] = str(proof["summary"])
            files = o.get("files") if isinstance(o.get("files"), dict) else (
                {"step": o["step"]} if isinstance(o.get("step"), str) else None)
            if files:
                f["files"] = {k: str(v) for k, v in files.items() if k in ("step", "stl", "3mf", "gcode", "dxf", "pdf")}

    def _refresh(self, job: ChatJob, pid: str) -> bool:
        """The report job holds for pid is about an earlier revision: read the server's done answer for the head
        (form/done.py) instead. False when it cannot be read here (no engine): the stale report is dropped, never
        named as if it were the head's."""
        head = self._head(pid)
        job.fails.pop(pid, None)
        job.open.pop(pid, None)
        job.rev_of[pid] = head
        st = getattr(self, "studio", None)
        if st is None or head is None:
            return False
        try:
            from . import done as done_mod
            dn = done_mod.of(st, pid)
        except Exception:                            # noqa: BLE001 - the gate never invents what it cannot read
            return False
        fails = [str(o["text"]) for o in dn["open"] if o.get("kind") == "fail"]
        rest = [o for o in dn["open"] if o.get("kind") != "fail"]
        if fails:
            job.fails[pid] = fails
        if rest:
            job.open[pid] = rest
        return True

    def unreported(self, job: ChatJob) -> dict:
        """{project: [item in words, ...]}: the FAIL rows and the open items (form/done.py) of each design's head
        revision that the agent's reply has not stated since the result that showed them. A report about an earlier
        revision than the head is read again for the head (or dropped): "FAIL c1" of r01 is not open on r03."""
        from . import done as done_mod
        out: dict = {}
        for pid in set(job.fails) | set(job.open):
            head, seen = self._head(pid), job.rev_of.get(pid)
            if head is not None and seen is not None and seen != head:
                self._refresh(job, pid)
            said = job.said_since.get(pid, "")
            rows = job.fails.get(pid) or []
            lines = [] if verdict_mod.acknowledged(rows, said) else [done_mod.say(r) for r in rows]
            lines += [done_mod.say(o) for o in job.open.get(pid) or [] if not done_mod.acknowledged(o, said)]
            if lines:
                out[pid] = lines
        return out

    def _close_reply(self, job: ChatJob) -> None:
        """The end of an agent run (its end event, or the run's exit when the agent sends none): the reply must hold
        the answer. A reply without one (form/reply.py: nothing after the work, a line about the buttons, a word after
        the design changed) gets one continuation that asks for it, open items named in words; when that one is a stub
        too, an answer composed from the turn's results. Open items the answer did not state are appended under
        "Still open", in words, once: never a second copy, never in place of the answer."""
        job.closed = True
        if job.stop_asked or not self._gate_on():
            return
        pid = job.project
        h1 = self._head(pid)
        moved = h1 is not None and h1 != job.head0
        try:
            open_ = self.unreported(job)
        except Exception as e:                        # noqa: BLE001 - the reply stands; a gate that fails never hangs it
            self._add(job, {"t": "text", "by": "form", "text": "Form Studio could not check what is still open "
                            f"({type(e).__name__}); verify lists it."})
            return
        if reply_mod.stub(job.events, moved):
            if not job.gated:
                job.pending = reply_mod.ask_answer([f"{p} (design): {x}" if p else x
                                                     for p, rows in open_.items() for x in rows])
                return
            facts = dict(job.facts.get(pid or "") or {"project": pid} if pid else {})
            if facts and h1 is not None:
                facts["head"], facts["from"] = h1, job.head0
            text = reply_mod.compose(facts)
            if text:
                self._add(job, {"t": "text", "text": text, "by": "form", "composed": True})
                for p in job.said_since:
                    job.said_since[p] += "\n" + text
                open_ = self.unreported(job)
        if open_ and not job.open_said:
            job.open_said = True
            one = len(open_) == 1
            items = [x if one else f"{p}: {x}" for p, rows in open_.items() for x in rows]
            text = reply_mod.still_open(items, self._head(next(iter(open_))) if one else None)
            self._add(job, {"t": "text", "text": text, "by": "form", "open": open_})
            for p in job.said_since:
                job.said_since[p] += "\n" + text

    def _gate(self, job: ChatJob) -> bool:
        """After an agent run: the reply hook (_close_reply) asked for the answer once (a stub reply), or the agent sent
        no end event and the hook runs now. True when the continuation starts: the caller runs the agent again with
        job.message ([chat] fail_gate = false turns it off). Never a second continuation for one message."""
        if not job.closed:
            self._close_reply(job)
        if not job.pending or job.gated or job.stop_asked or not self._gate_on():
            job.pending = ""
            return False
        job.gated = job.gating = True
        job.message, job.pending = job.pending, ""
        job.closed = False
        self._add(job, {"t": "gate", "kind": "answer", "text": job.message,
                        "note": "The reply ended without its answer; Form Studio asked the agent once to give it."})
        for pid in job.said_since:             # what the agent says now is what counts
            job.said_since[pid] = ""
        return True

    def _front_facts(self, job: ChatJob) -> dict | None:
        """What the source of the design in front builds (form/staged.source_facts), or None when no design is in
        front (a new design). A built-in recipe, or a source that cannot be read, is a simple design."""
        if not job.project or not re.fullmatch(r"[a-z0-9-]+", job.project):
            return None
        try:
            p = json.loads((self.data / job.project / "project.json").read_text(encoding="utf-8"))
            from .recipes import is_source, source_path
            from . import staged
            rid = str(p.get("recipe") or "")
            if not is_source(rid):
                return {"complex": False, "reasons": []}
            return staged.source_facts(source_path(self.data / ".sources", rid).read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError):
            return None if not (self.data / job.project).is_dir() else {"complex": False, "reasons": []}

    def _effort(self, job: ChatJob, adapter, exe: str) -> str:
        """The effort this message runs at: the conversation's, raised for a hard task (a mesh attached, or a long
        request on a design whose source is complex: facts, never keywords) when [chat] auto_effort is on (the default). Said in the
        reply's start event when it changes."""
        if not self.cfg.get("chat", {}).get("auto_effort", True) or getattr(job, "_effort_picked", None) is not None:
            return getattr(job, "_effort_picked", None) or job.effort
        from .agents import effort as effort_mod
        try:
            levels = adapter.efforts(self.cfg, exe) or []
        except Exception:
            levels = []
        eff, why = effort_mod.pick(job.message, job.attachments, job.effort, levels, self._front_facts(job))
        job._effort_picked = eff
        job._effort_why = why                          # shown on the reply's start event
        return eff

    def _budget(self, job: ChatJob, end: dict | None = None) -> dict:
        try:
            cap = float(self.cfg.get("chat", {}).get("budget_usd_per_message", 3.0))
        except (TypeError, ValueError):
            cap = None
        try:
            made = sorted(self._project_ids() - (job.before or set())) if getattr(job, "before", None) is not None else []
        except Exception:
            made = []
        return budget_card(cap, job.cost, made, (end or {}).get("change"))

    @staticmethod
    def _explain(adapter, text: str) -> dict | None:
        """The adapter's plain-words reading of a failure (Adapter.explain), or None. A sign-in failure is noted
        (connect.note_auth_failed) wherever the CLI reported it (stderr or its stream's end event), so Settings and
        the Connect card show Sign in until the agent answers again."""
        try:
            known = adapter.explain(text)
        except Exception:                                 # noqa: BLE001 (a reading must never break the run)
            known = None
        if known and known.get("kind") == "signin":
            from . import connect
            connect.note_auth_failed(adapter.id, known.get("message") or "It said it is not signed in.")
            known = dict(known, agent=adapter.id)        # the card's Sign in button signs this agent in
        return known

    def _limit(self, job: ChatJob, text: str) -> dict | None:
        """The agent hit its plan's usage limit: {kind, agent, until, message, hint} without the CLI's upsell text,
        naming the designs this run made (they are kept). None when the error is something else."""
        from .agents import limits
        if not limits.is_usage_limit(text):
            return None
        who = getattr(self.adapters.get(job.agent), "label", None) or job.agent
        try:
            made = sorted(self._project_ids() - (job.before or set()))
        except Exception:
            made = []
        return limits.usage_limit(text, who, made)

    def _unusable_default(self, agent: str, value: dict | None = None, drop: bool = False) -> dict | None:
        """The agent's own default model (its CLI's config) that this account cannot use, and the model to use instead:
        {"configured": id, "use": id}. Kept in <data>/unusable-defaults.json, so a new conversation does not fail the
        same way again (seen live: Codex's config named a model the account could not use, every new conversation)."""
        f = self.data / "unusable-defaults.json"
        try:
            known = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
        except (OSError, ValueError):
            known = {}
        if value is None and not drop:
            got = known.get(agent)
            return got if isinstance(got, dict) and got.get("use") else None
        if drop:
            known.pop(agent, None)
        else:
            known[agent] = value
        try:
            f.write_text(json.dumps(known, indent=1), encoding="utf-8")
        except OSError:
            pass
        return value

    def _usable(self, agent: str, adapter, exe, model: str) -> str:
        """model, or the remembered replacement when it is Default and the CLI's own default is still the one the
        account cannot use. A config that now names another model makes Default usable again."""
        if model not in ("", "default"):
            return model
        u = self._unusable_default(agent)
        if not u:
            return model
        try:
            first = (adapter.models(self.cfg, exe) or [{}])[0]
            now = first.get("configured") if isinstance(first, dict) else None
        except Exception:                                # noqa: BLE001 - when the CLI cannot say, keep what worked
            now = u["configured"]
        if now and now != u["configured"]:
            self._unusable_default(agent, drop=True)
            return model
        return u["use"]

    def _drop_model(self, job: ChatJob, err: str) -> str:
        """The account cannot use the model this conversation asked for. Forget it (so it is no one's default) and
        switch the conversation to Default, so the next message is answered instead of failing the same way."""
        bad = job.model if job.model and job.model != "default" else job.model_id
        self.learned.forget(job.agent, job.model or "default")
        if bad:
            self.recent.drop(job.agent, bad)
        if job.conversation and job.model and job.model != "default":
            try:
                self.store.update(job.conversation, model="default")
            except ConversationError:
                pass
        adapter = self.adapters.get(job.agent)
        who = getattr(adapter, "label", None) or job.agent
        if not job.model or job.model == "default":
            # Default is the CLI's own setting, and that setting names the model the account cannot use: switching to
            # Default again would fail the same way. Take the first model the CLI lists that is not that one.
            alt = None
            try:
                exe = adapter.executable(self.cfg) if adapter else None
                for m in (adapter.models(self.cfg, exe) if adapter else []) or []:
                    mid = m.get("id") if isinstance(m, dict) else None
                    if mid and mid not in ("default", bad):
                        alt = m
                        break
            except Exception:
                alt = None
            if alt and job.conversation:
                try:
                    self.store.update(job.conversation, model=alt["id"])
                except ConversationError:
                    alt = None
            if alt and bad:                             # and every new conversation with this agent, not this one only
                self._unusable_default(job.agent, {"configured": bad, "use": alt["id"]})
            if alt:
                return (f"{who} is set to use “{bad}”, which this account cannot use, so nothing was sent to it. "
                        f"This conversation now uses {alt.get('label') or alt['id']}; send the message again, "
                        "or pick another model in the menu.")
            return (f"{who} is set to use “{bad}”, which this account cannot use, so nothing was sent to it. "
                    "Pick another model in the menu.")
        return (f"{who} cannot use the model “{bad}” with this account, so nothing was sent to it. "
                "This conversation now uses Default; send the message again, or pick another model in the menu.")

    def _end_model(self, job: ChatJob, adapter, ev: dict) -> None:
        """Name the model on the reply's footer: from the stream, or from the CLI's own files when it did not say."""
        model = ev.pop("model", None) or job.model_id
        if not model:
            try:
                model = adapter.resolve_model(job.session)
            except Exception:
                model = None
            if model and job.conversation:
                try:
                    self.store.update(job.conversation, resolved_model=model, resolved_agent=job.agent)
                except ConversationError:
                    pass
        if model:
            job.model_id = model
            ev["model"], ev["label"] = model, adapter.model_label(model)

    @staticmethod
    def _suggestions(full: str) -> list[str]:
        try:
            d = json.loads(full)
            opts = d.get("shown") if isinstance(d, dict) else None
        except ValueError:
            opts = None
        if opts is None:
            m = re.search(r"\[.*\]", full, re.S)
            try:
                opts = json.loads(m.group(0)) if m else []
            except ValueError:
                opts = []
        return ask_mod.clean_suggestions(opts if isinstance(opts, list) else [])

    def _enrich(self, job: ChatJob, ev: dict, full: str) -> None:
        """Make a tool result useful to the page: the render it produced, the project it created."""
        name = job.tools.get(ev.get("id"), "")
        ev["name"] = name
        m = re.search(r"File: (.+?\.png)\s*$", full.strip())
        if m and ev.get("ok"):
            try:
                f = Path(m.group(1)).resolve()
                rel = f.relative_to(self.data.resolve())
                if len(rel.parts) == 4 and rel.parts[1:3] == ("artifacts", "renders") and f.is_file():
                    ev["img"] = {"project": rel.parts[0], "file": rel.parts[3]}
            except (OSError, ValueError):
                pass
        if name in ("create_design", "update_design", "build_candidates") and ev.get("ok"):
            left = left_out(full)                   # features a partial build left out: a calm line, not an error
            if left:
                ev["left_out"] = left
        if name == "propose_concepts" and ev.get("ok"):         # the app opens the concepts view for this group
            m = re.search(r'"id"\s*:\s*"([0-9a-f]{10})"', full)
            if m:
                ev["concepts"] = {"group": m.group(1)}
                if job.conversation:            # the pick (form/concepts.py) finds this conversation by the group
                    try:
                        groups = list(self.store.meta(job.conversation).get("concepts") or [])
                        if m.group(1) not in groups:
                            self.store.update(job.conversation, concepts=groups + [m.group(1)])
                    except ConversationError:
                        pass
        if job.conversation:
            # Form Studio's MCP server records every design a tool makes, picks, copies or reconstructs in this
            # conversation the moment it does (conversations.made, from $FORM_CONVERSATION) and puts it in front. The
            # result that did it carries the project, and the conversation follows it: the next message is about
            # that design (the ones before stay listed in `designs` and `projects`).
            try:
                front = self.store.meta(job.conversation).get("project")
            except ConversationError:
                front = None
            if front and front != job.project:
                ev["project"] = front
                job.project = front


def left_out(full: str) -> list:
    """The features a design tool's result says it left out (a partial build, form/featureprog.py), each with the
    reason the build measured: [{"feature", "reason"}]. Read from the result's JSON; [] when there is none."""
    i = full.find("{")
    if i < 0 or '"partial"' not in full:
        return []
    try:
        d, _ = json.JSONDecoder().raw_decode(full[i:])
    except ValueError:
        return []
    part = d.get("partial") if isinstance(d, dict) else None
    if not isinstance(part, dict) and isinstance(d, dict) and isinstance(d.get("project"), dict):
        part = d["project"].get("partial")
    if not isinstance(part, dict):
        return []

    def why(x: dict) -> str:
        diag = x.get("diagnosis") if isinstance(x.get("diagnosis"), dict) else {}
        r = " ".join(str(diag.get("summary") or x.get("message") or "").split())
        if len(r) <= 240:
            return r
        cut = r[:240]                              # whole sentences: never stop mid-sentence
        end = max(cut.rfind(". "), cut.rfind("; "))
        return cut[:end + 1] if end > 40 else cut[:cut.rfind(" ")].rstrip(" ,;:") + "\u2026"
    rows = [{"feature": str(x.get("feature") or ""), "reason": why(x)} for x in part.get("skipped") or [] if isinstance(x, dict)]
    if not rows and part.get("failed"):
        rows = [{"feature": str(part["failed"]), "reason": why(part)}]
    return [r for r in rows if r["feature"]][:8]


# ---- command line: `form chat …`, `form conversations …` ----------------------------------------------------------

def main_chat(argv: list[str]) -> int:
    """form chat "message" | - [--project ID] [--conversation ID] [--model X] [--agent ID] [--effort L]
    [--attach FILE ...] [--json]: send one message, stream the reply, save the conversation.
    form chat --resume --conversation ID: retry its last request from the last finished step (Chat.resume)."""
    import argparse
    from . import config
    ap = argparse.ArgumentParser(prog="form chat", description="Send one message to an agent with Form Studio's tools; the conversation is saved.")
    ap.add_argument("message", nargs="?", default="",
                    help='the message; "-" reads it from stdin (for a long message: Windows caps a command line)')
    ap.add_argument("--resume", action="store_true",
                    help="retry the conversation's last request: continue from the last finished step when tool calls "
                         "already ran (the request is not sent again), else send it again")
    ap.add_argument("--project")
    ap.add_argument("--conversation", help="continue this conversation (id from `form conversations list`)")
    ap.add_argument("--agent", help="an agent CLI (claude, codex, antigravity, gemini, cursor, opencode, qwen, copilot) or an API provider "
                                    "(anthropic, openai, google, openrouter, mistral, xai, deepseek, groq, ollama, lmstudio, "
                                    "llamacpp), or a provider you added (custom-<name>, see `form providers list`); default: [chat] agent")
    ap.add_argument("--model", help="a model alias or id the agent accepts (default: [chat] model)")
    ap.add_argument("--effort")
    ap.add_argument("--attach", action="append", default=[], metavar="FILE", help="image, PDF, part, mesh, scan or zip (any format `form formats` lists; repeat)")
    ap.add_argument("--json", action="store_true", help="print one JSON event per line instead of text")
    a = ap.parse_args(argv)
    if a.message == "-":
        a.message = sys.stdin.read()
    cfg = config.load()
    from .setup import mcp_command
    chat = Chat(cfg, Path(cfg["data"]["dir"]), mcp_command())

    def fail(msg: str) -> int:
        print(json.dumps({"error": {"message": msg}}, ensure_ascii=False), file=sys.stderr if not a.json else sys.stdout)
        return 2
    try:
        cid = a.conversation
        if a.resume:
            if not cid:
                return fail("--resume needs --conversation ID (from `form conversations list`).")
            interactive = not a.json and sys.stdin.isatty()
            job = chat.resume(cid, a.agent, a.model, a.effort, ask=interactive)
            return stream(chat, job, a.json, interactive)
        if not a.message.strip():
            return fail("Write a message, or pass --resume --conversation ID.")
        if a.attach:
            if not cid:
                d = chat.status()["default"]
                ag = a.agent or d["agent"]
                mine = ag == d["agent"]                    # defaults for model and effort are the default agent's
                cid = chat.store.create(a.project, ag, a.model or (d["model"] if mine else "default"),
                                        a.effort or (d["effort"] if mine else ""))["id"]
            ids = [chat.store.attach(cid, Path(f))["id"] for f in a.attach]
        else:
            ids = []
        interactive = not a.json and sys.stdin.isatty()     # someone at this terminal can answer the agent's questions
        job = chat.send(a.message, cid, a.project, a.agent, a.model, a.effort, ids, ask=interactive)
    except (RuntimeError, ConversationError) as e:
        return fail(str(e))
    return stream(chat, job, a.json, interactive)


def stream(chat: "Chat", job: ChatJob, as_json: bool, interactive: bool) -> int:
    """Print a running message until it ends: text as it streams, steps and questions on stderr; or JSON events.
    Shared by `form chat` and `form start`."""
    seen, shown_live = 1, 0
    shown_at, last_line = time.time(), ""
    if as_json:
        print(json.dumps({"t": "conversation", "id": job.conversation, "job": job.id, "agent": job.agent, "model": job.model}), flush=True)
    try:
        while True:
            running = job.state == "running"
            evs = job.events[seen:]
            seen += len(evs)
            for ev in evs:
                if as_json:
                    print(json.dumps(ev, ensure_ascii=False, default=str), flush=True)
                    continue
                t = ev["t"]
                if t == "start":
                    name = ev.get("label") or ev.get("model") or "not reported"
                    print(f"[{ev.get('agent')} · model {name}]", file=sys.stderr, flush=True)
                elif t == "ask" and interactive:
                    _ask_terminal(chat, job, ev)
                elif t == "suggest":
                    print("  next: " + " | ".join(ev.get("options", [])), file=sys.stderr, flush=True)
                elif t == "text":
                    if not ev.get("stub"):          # a line about the reply buttons only: not the reply (form/reply.py)
                        print(ev["text"][shown_live:] if shown_live else ev["text"], flush=True)
                    shown_live = 0
                elif t == "tool":
                    print(f"  · {ev['name']} {ev.get('input', '')}", file=sys.stderr, flush=True)
                elif t == "error":
                    print(f"error: {ev['text']}", file=sys.stderr, flush=True)
                elif t == "wait":
                    print(f"  … {ev.get('text', 'Waiting')}", file=sys.stderr, flush=True)
                elif t == "user" and ev.get("resume"):
                    r = ev["resume"]
                    print("  ↻ resumed" + (f" after {r['step']}" if r.get("step") else "")
                          + (f" (r{int(r['head']):02d})" if r.get("head") else ""), file=sys.stderr, flush=True)
                elif t == "end":
                    cost = ("cost not reported" if ev.get("cost_usd") is None else "under $0.01" if ev["cost_usd"] < 0.01 else f"${ev['cost_usd']:.2f}")
                    print(f"[{ev.get('steps', 0)} steps · {cost} · {ev.get('seconds')} s"
                          + (" · stopped" if ev.get("stopped") else "") + f" · conversation {job.conversation}]", file=sys.stderr, flush=True)
            if not as_json and running and time.time() - shown_at >= 15:     # a long wait says what it waits on
                shown_at = time.time()
                line = progress_line(chat.progress(job))
                if line and line != last_line:
                    print(f"  … {line}", file=sys.stderr, flush=True)
                    last_line = line
            L = job.live
            if not as_json and L and L.get("kind") == "text" and len(L.get("text", "")) > shown_live and len(L["text"]) < 20000:
                sys.stdout.write(L["text"][shown_live:])
                sys.stdout.flush()
                shown_live = len(L["text"])
            if not running and seen >= len(job.events):
                break
            time.sleep(0.1)
    except KeyboardInterrupt:
        chat.stop(job.id)
        time.sleep(0.5)
    if as_json:
        print(json.dumps({"t": "done", "state": job.state, "conversation": job.conversation, "session": job.session,
                          "cost_usd": job.cost, "error": job.error}, ensure_ascii=False), flush=True)
    return 0 if job.state == "done" else 1


def progress_line(pr: dict | None) -> str:
    """Chat.progress in one line: "edit_design 41 s · Exporting STEP and STL 38 s of up to 412 s · plan 5/12"."""
    if not pr:
        return ""
    parts = []
    tool, w = pr.get("tool"), pr.get("waiting") or {}
    if tool:
        parts.append(f"{tool['name']} {tool['s']:.0f} s")
    if w:
        t = w.get("text") or w.get("kind") or ""
        if w.get("of") and w.get("i") is not None:
            t += f" ({int(w['i']) + 1} of {w['of']})"
        if isinstance(w.get("s"), (int, float)) and w.get("kind") not in ("model", "person"):
            t += f" {w['s']:.0f} s" + (f" of up to {w['limit']:.0f} s" if w.get("limit") else "")
        if w.get("kind") == "network" and w.get("next_s") is not None:
            t += f" (next try in {w['next_s']} s)"
        parts.append(t)
    if pr.get("plan"):
        parts.append(f"plan {pr['plan']['n']}/{pr['plan']['of']}")
    q = pr.get("quiet")
    if q:
        parts.append(f"quiet {q['s']:.0f} s" + (f" of up to {q['limit']:.0f} s" if q.get("limit") else ""))
    return " · ".join(p for p in parts if p)


def ask_parse(reply: str, q: dict) -> tuple[list[str], str]:
    """A terminal answer: numbers pick choices ("1" or "1,3"), anything else is the answer in words."""
    cs, r = q.get("choices") or [], reply.strip()
    nums = [x for x in re.split(r"[,\s]+", r) if x]
    if cs and nums and all(x.isdigit() and 1 <= int(x) <= len(cs) for x in nums):
        picked = [cs[int(x) - 1] for x in nums]
        return (picked if q.get("multi") else picked[:1]), ""
    if cs and r in cs:
        return [r], ""
    return [], r


def _ask_terminal(chat: "Chat", job: ChatJob, q: dict) -> None:
    if q.get("kind") == "measure":
        return _measure_terminal(chat, job, q)
    print("\n? " + q.get("question", ""), file=sys.stderr, flush=True)
    if q.get("why"):
        print("  (" + q["why"] + ")", file=sys.stderr, flush=True)
    for i, c in enumerate(q.get("choices") or [], 1):
        print(f"  {i}. {c}", file=sys.stderr, flush=True)
    hint = ("numbers, comma-separated" if q.get("multi") else "a number") if q.get("choices") else ""
    hint += (" or " if hint else "") + "your answer" if q.get("free") else ""
    while True:
        try:
            reply = input(f"  answer ({hint}): ")
        except EOFError:
            return
        picked, text = ask_parse(reply, q)
        if not picked and not text:
            continue
        try:
            chat.answer(job.conversation, q["id"], text, picked)
            return
        except ConversationError as e:
            print(f"  {e}", file=sys.stderr, flush=True)
            if "Pick" not in str(e):
                return


def _measure_terminal(chat: "Chat", job: ChatJob, q: dict) -> None:
    """A measurement question in a terminal: the number, then how it was measured. The MCP tool commits it."""
    unit = q.get("unit") or "mm"
    print("\n? " + q.get("question", ""), file=sys.stderr, flush=True)
    for line in (q.get("where"), q.get("why")):
        if line:
            print("  (" + line + ")", file=sys.stderr, flush=True)
    if q.get("tolerance_mm"):
        print(f"  to within ±{q['tolerance_mm']:g} mm", file=sys.stderr, flush=True)
    while True:
        try:
            value = ask_mod.parse_number(input(f"  value ({unit}): "))
            if value is None:
                continue
            m = input("  measured with (calipers, ruler, tape, estimate): ").strip().lower()
        except EOFError:
            return
        if m not in ask_mod.METHODS:
            continue
        try:
            chat.answer(job.conversation, q["id"], f"{value:g}", [m], extra={"value": value, "method": m})
            return
        except ConversationError as e:
            print(f"  {e}", file=sys.stderr, flush=True)
            return


def main_conversations(argv: list[str]) -> int:
    """form conversations list [--project ID] [--thread ID] [--search TEXT] | show ID | delete ID | rename ID TITLE
    | pin ID [--off] | fork ID [--at N] [--project ID] [--reason TEXT] | designs ID | migrate [--dry-run] [--no-families]"""
    import argparse
    from . import config
    ap = argparse.ArgumentParser(prog="form conversations", description="Saved conversations (JSON).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ls = sub.add_parser("list")
    ls.add_argument("--project")
    ls.add_argument("--involving", help="every conversation that made or touched this design")
    ls.add_argument("--search")
    ls.add_argument("--thread")
    ds = sub.add_parser("designs", help="the designs a conversation made or touched, in order, with role and state")
    ds.add_argument("id")
    mg = sub.add_parser("migrate", help="rebuild `designs` for older conversations, clear empty ones, join each "
                                        "request's designs into one family")
    mg.add_argument("--dry-run", action="store_true", help="say what would change; write nothing")
    mg.add_argument("--no-families", action="store_true", help="leave the designs' families as they are")
    fk = sub.add_parser("fork")
    fk.add_argument("id")
    fk.add_argument("--at", type=int)
    fk.add_argument("--project")
    fk.add_argument("--reason", default="")
    for name in ("show", "delete", "pin"):
        p = sub.add_parser(name)
        p.add_argument("id")
        if name == "pin":
            p.add_argument("--off", action="store_true")
    rn = sub.add_parser("rename")
    rn.add_argument("id")
    rn.add_argument("title")
    a = ap.parse_args(argv)
    cfg = config.load()
    store = Conversations(Path(cfg["data"]["dir"]))

    def out(obj):
        print(json.dumps(obj, indent=1, default=str, ensure_ascii=False))
    try:
        if a.cmd == "list":
            out(store.list(a.project, a.search, thread=a.thread, involving=a.involving))
        elif a.cmd == "designs":
            out({"conversation": a.id, "project": store.meta(a.id).get("project"), "designs": store.designs(a.id)})
        elif a.cmd == "migrate":
            out(store.migrate(dry_run=a.dry_run, families=not a.no_families))
        elif a.cmd == "fork":
            out(store.fork(a.id, a.at, a.project, a.reason))
        elif a.cmd == "show":
            out(store.get(a.id))
        elif a.cmd == "delete":
            store.delete(a.id)
            out({"deleted": a.id})
        elif a.cmd == "rename":
            out(store.rename(a.id, a.title))
        elif a.cmd == "pin":
            out(store.pin(a.id, not a.off))
    except ConversationError as e:
        out({"error": {"message": str(e)}})
        return 2
    return 0
