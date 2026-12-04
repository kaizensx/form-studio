"""Regenerate docs/MCP.md from the live tool definitions, so the reference cannot drift.

    python scripts/gen_mcp_docs.py

CI runs this and fails if docs/MCP.md changes.
"""
import asyncio
import inspect
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from form import mcp_server  # noqa: E402

INTRO = """\
# MCP reference

Form Studio's engine is an [MCP](https://modelcontextprotocol.io) server. Any MCP client (Claude Code, Codex,
Gemini CLI, Cursor, Claude Desktop, VS Code, Google Antigravity, Windsurf and others) can design, check, slice,
simulate and prepare a release through it, with the same engine, project folder and rules as the desktop app. The
app follows those changes live.

This page is generated from the server's own tool definitions by `scripts/gen_mcp_docs.py`.

## Connect

There are two ways to connect an agent. Both reach the same tools, the full set (an agent without tool search starts
with a core and loads packs: see Toolsets).

- **Chat here.** The app's own chat runs an agent CLI on your account (Claude Code, Codex, Antigravity CLI, Gemini CLI, Qwen Code,
  OpenCode, GitHub Copilot CLI, Cursor CLI), a model provider's API key, or a local model (Ollama, LM Studio,
  llama.cpp). The CLI must be installed and signed in. When no agent works yet, the chat shows a **Connect an agent**
  card: it recommends one agent and its one button installs it, opens its sign-in in a terminal window, checks
  again and sends a test message. Settings › Agents has **Sign in** and **Test** for each agent.
- **Use Form Studio from your app.** Form Studio's tools inside Cursor, Claude Desktop, VS Code, Antigravity,
  Windsurf, or an agent in your terminal, over MCP. You chat in that app. Settings › Agents lists the apps
  found on this computer, each with **Add** (and **Add to all**); `form setup` does the same from a terminal. Add
  merges one entry into the app's config, keeps a backup, leaves its other servers as they are, and repairs an entry
  that points at a Form Studio that is gone.

### Signing in an agent CLI

Each CLI signs in with its own command, once. **Sign in** in the app opens a terminal window running it (on purpose:
the sign-in needs you), then checks again when the window closes or when you come back to the app.

| Agent | Sign-in command | How Form Studio tells it is signed in |
|---|---|---|
| Claude Code | `claude auth login` | `claude auth status`, or `ANTHROPIC_API_KEY` / `CLAUDE_CODE_OAUTH_TOKEN` |
| Codex | `codex login` | `~/.codex/auth.json` (`$CODEX_HOME`), or `OPENAI_API_KEY` |
| Antigravity CLI | `agy`, then sign in with your Google account (a personal account, Google AI Pro or Ultra) | agy's onboarding state in `~/.gemini/antigravity-cli/cache/onboarding.json`, or `GEMINI_API_KEY` when agy is set to use a key (its credentials stay in the system keychain, unread) |
| Gemini CLI | `gemini`, then sign in with a Google Cloud or Workspace account, then `/quit`. A personal Google account or a Google AI Pro plan: use Antigravity CLI | `~/.gemini/oauth_creds.json`, an auth type in `~/.gemini/settings.json`, or `GEMINI_API_KEY` |
| Qwen Code | `qwen`, then `/auth` | an auth type in `~/.qwen/settings.json`, or an API key |
| OpenCode | `opencode auth login` | the providers it has connected |
| GitHub Copilot CLI | `copilot login` | `~/.copilot/config.json`, or `COPILOT_GITHUB_TOKEN` (the keychain cannot be read: **Test** tells) |
| Cursor CLI | `cursor-agent login` | `CURSOR_API_KEY` (otherwise not readable: **Test** tells) |

**Test** sends one short message with Form Studio's tools attached and shows the reply, or the agent's own error.

### By hand

The server speaks MCP over stdio. Its command is `form-mcp` (or `form mcp`); the desktop app is its own server
(`FORM -m form.mcp_server`), which is what the app's **Add** writes.

```bash
claude mcp add --scope user form -- form-mcp      # Claude Code
codex mcp add form -- form-mcp                    # Codex
```

Clients configured with a JSON file use:

```json
{ "mcpServers": { "form": { "command": "form-mcp" } } }
```

| App | Config file | Afterwards |
|---|---|---|
| Gemini CLI | `~/.gemini/settings.json` | start Gemini CLI again |
| Cursor | `~/.cursor/mcp.json` | restart Cursor |
| Claude Desktop | `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS), `%APPDATA%\\Claude\\claude_desktop_config.json` (Windows), `~/.config/Claude/claude_desktop_config.json` (Linux) | restart Claude Desktop |
| Google Antigravity | `~/.gemini/config/mcp_config.json` (earlier releases: `~/.gemini/antigravity/mcp_config.json`) | press Refresh under **…** › MCP Servers › Manage MCP Servers, or restart Antigravity |
| Windsurf | `~/.codeium/windsurf/mcp_config.json` | press Refresh in its MCP list, or restart Windsurf |
| VS Code | `mcp.json` in your user folder (`~/Library/Application Support/Code/User/` on macOS, `%APPDATA%\\Code\\User\\` on Windows, `~/.config/Code/User/` on Linux), under `"servers"` with `"type": "stdio"` | start `form` from the MCP servers list |

Antigravity reads the same `mcpServers` shape (`command`, `args`, `env`; a remote server uses `serverUrl`); its
config opens from the agent panel: **…** › MCP Servers › Manage MCP Servers › View raw config
([antigravity.google/docs/mcp](https://antigravity.google/docs/mcp)). Antigravity's own CLI, `agy`, is also a chat agent
here (Antigravity CLI, under **Chat here**).

Cursor and VS Code also take an install link, which opens their own review screen (Settings › Agents has
it next to Add):

```text
cursor://anysphere.cursor-deeplink/mcp/install?name=form&config=<base64 of {"command": "form-mcp"}>
vscode:mcp/install?<URL-encoded {"name": "form", "type": "stdio", "command": "form-mcp"}>
```

`form setup` finds the agents installed on this computer and adds the entry for the ones you select.

## Workflow and rules

Every client receives these instructions when it connects:
"""


def first_sentence(text: str) -> str:
    """The opening of a tool's description: its first sentence, or two when the first is a short lead-in."""
    text = " ".join(inspect.cleandoc(text or "").split())
    ends = [m.end(1) for m in re.finditer(r"([.!?])(\s|$)", text)
            if not re.search(r"\b(e\.g|i\.e|etc|vs)\.$", text[:m.end(1)])]
    out = text
    for e in ends:
        out = text[:e]
        if len(out) >= 30:
            break
    return out.replace("|", "\\|")


LIBRARY = """\
## Study library (optional)

`design_examples` can also search a local CAD study library: a folder of indexed CAD models built outside Form
Studio (`index.sqlite`, `emb.f16.npy`, `sig.f32.npy`, `sig_cols.json`, an embedding model and `curated/curated.json`).
The folder is `$FORM_LIBRARY`, else `[exemplars] library` in studio.toml, else `~/FORM-library`. Without it the tool
behaves exactly as before. `[exemplars] library = "off"` or `FORM_USE_EXEMPLARS_LIBRARY=0` switches it off.

- `query=...` ends with up to three library hits, tier `library`, always after Form's own exemplars.
- `pattern=...` searches the library alone; words that name a mechanism search its assemblies.
- `licence="ship"` (the default) keeps only models whose licence allows copying. Each carries `may_copy: true`, a
  short snippet and an attribution line. `licence="any"` adds `study_only` and `copyleft` models as a pattern (the
  operations used) and notes, never code.
- `design_guide` adds a "Seen in the library" block (`seen_in_library`) to the mechanisms, dfm, surfacing and
  texture topics.

The library is read as data: its code is never run or imported, and it is loaded once, on the first query (a warm
query takes about 0.2 s on 573k models). Models that mention text-to-cad are never returned.

"""

SKILLS = """\
## Skills

Form Studio's design and engineering practice is also served as MCP skills (the `io.modelcontextprotocol/skills`
extension, MCP 2026-07-28): `skills/list` names each skill with a digest of every file it holds, and the files are
read with `resources/read` at `skill://<name>/SKILL.md`. Claude Code lists them as `form:<skill>`. Skills are not
available in headless runs (`claude -p`, the Agent SDK) or to clients without the extension, so the same guidance
stays reachable through the `design_guide` tool."""

QUESTIONS = """\
## Questions to the person

A tool that needs the person asks, in this order: Form Studio's own chat (when the agent runs inside it); the
client's own form, when the client declared MCP elicitation (form mode); otherwise the result says so, as before.
Through the client's form:

| Tool | The form asks | Declined or dismissed |
|---|---|---|
| `ask_user` | the question, its choices (one, or several with `multi_select`) and a free answer | `{answered: false, reason}` |
| `ask_measurement` | the value (within the parameter's range), how it was got (calipers, ruler, datasheet), or skip | `{answered: false, reason}`, nothing committed |
| `delete_project` | to confirm, with the trash path | `{ok: false, refused}`, nothing moved |
| `install_software` | to install, with the commands and the licence (always for a non-commercial licence) | `{installed: false, refused}` |
| `fetch_link` | to download, for more than 100 MB | `{fetched: false, refused}` |

On MCP 2026-07-28 the tool answers with an `InputRequiredResult` holding one `elicitation/create` and a sealed
`requestState`, and the client calls it again with `inputResponses`; an answer without that state is not taken.
Earlier protocol versions get `elicitation/create` on the session. A client without elicitation, and
`install_software(confirm=True)` for a licence that needs no acceptance, work exactly as before."""

SEARCH = """\
## Tool search

Claude Code can defer MCP tools and find them with its ToolSearch tool. Every tool the instructions name (the
server's and the chat's) carries `_meta["anthropic/alwaysLoad"]: true` and is always loaded: {always}. Every tool's description opens with what it
does (a verb and its object), so a search finds it; descriptions and the instructions above stay within the 4,096
characters Claude Code reads. Form Studio's own chat runs Claude Code with `ENABLE_TOOL_SEARCH=auto` and ToolSearch
in its tools; `[chat] tool_search = "false"` in studio.toml (or `FORM_TOOL_SEARCH=false`) loads every tool up front
instead.

## Toolsets

Agents without tool search (the API adapter, Codex, Gemini CLI, Cursor, OpenCode and the other CLIs in Form Studio's
chat) would get every tool definition on every request. Form Studio's chat starts their server with
`FORM_TOOLSET=core`: {core_n} core tools are listed ({core}), and `load_tools(pack)` lists a pack when the work needs
it (several packs joined by commas, or `"all"`). The server says `tools.listChanged` and sends
`notifications/tools/list_changed`; a client that keeps its first list calls a pack's tool through
`load_tools(pack, call=<tool>, args={{...}})`. A tool that is not listed can still be called by name, which lists its
pack. `triage`, `design_brief` and `plan_design` name the packs their next calls need (`load_tools` in the result).
`[chat] <agent>_toolset` (or `toolset`) in studio.toml overrides an agent's default; Claude Code gets `all`. A server
added by hand lists every tool unless `FORM_TOOLSET` says otherwise.

| Pack | For | Tools |
|---|---|---|
{packs}

## Result budget

What an agent reads stays readable whole. On the stdio server (`form-mcp`, and the app's own server) every result is
compact JSON, and a result over {cap:,} characters comes back as a summary with `result_id`: verdicts, states and
numbers first, every shortened list, text or object naming the `get_result(id, path=, offset=)` call that reads it,
a page at a time. A poll (`get_job`, `get_strength_study`, `get_study`, `get_inverse_design`, `get_topology`,
`list_studies`) answers with what changed since the same poll last answered and names the keys that did not change.
A design's preflight findings and warnings are said once; a later result names how many it repeats. A failure inside
Form Studio's own code says so ("an internal error ... not your input") and is recorded as a problem report, instead
of asking the agent to change its input."""


def extension_lines() -> list:
    ids = [getattr(e, "identifier", "") for e in mcp_server.extensions()]
    if not ids:
        return []
    return ["This build of the server offers the extensions " + ", ".join(f"`{i}`" for i in ids) + ".", ""]


def search_text(always: str) -> str:
    from form import mcp_budget, mcp_toolsets
    packs = "\n".join(f"| `{p}` | {why} | {', '.join(f'`{t}`' for t in tools)} |"
                      for p, (why, tools) in mcp_toolsets.PACKS.items())
    return SEARCH.format(always=always, core_n=len(mcp_toolsets.CORE), core=", ".join(f"`{t}`" for t in mcp_toolsets.CORE),
                         packs=packs, cap=mcp_budget.CAP)


def main():
    m = mcp_server.build()
    tools = asyncio.run(m.list_tools())
    ro = lambda t: bool(t.annotations and t.annotations.read_only_hint)  # noqa: E731
    always = ", ".join(f"`{n}`" for n in mcp_server.ALWAYS_LOAD)
    lines = [INTRO, "```", mcp_server.INSTRUCTIONS.strip(), "```", "",
             LIBRARY + SKILLS, "", *extension_lines(), QUESTIONS, "", search_text(always), "",
             "## Tools at a glance", "",
             f"{len(tools)} tools. Read-only tools never change a project.", "",
             "| Tool | Access | What it does |", "|---|---|---|"]
    for t in tools:
        lines.append(f"| [`{t.name}`](#{t.name}) | {'read-only' if ro(t) else 'changes'} | {first_sentence(t.description)} |")
    lines += ["", "## Tools", ""]
    for t in tools:
        lines += [f"### `{t.name}`", ""]
        if ro(t):
            lines += ["*Read-only.*", ""]
        lines += [inspect.cleandoc(t.description or ""), ""]
        props = (t.input_schema or {}).get("properties", {})
        req = set((t.input_schema or {}).get("required", []))
        if props:
            lines += ["| Argument | Type | Required |", "|---|---|---|"]
            for k, v in props.items():
                typ = v.get("type") or " \\| ".join(x.get("type", "?") for x in v.get("anyOf", []))
                lines.append(f"| `{k}` | {typ} | {'yes' if k in req else ''} |")
            lines.append("")
    lines += ["## Prompts", "", "### `design_part(goal)`", "",
              "A guided session: measure first, look at renders, preview before commit, hand the release to the user.", ""]
    out = Path(__file__).resolve().parents[1] / "docs" / "MCP.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(out, len(tools), "tools")


if __name__ == "__main__":
    main()
