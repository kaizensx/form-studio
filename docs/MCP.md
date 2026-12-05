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
| Claude Desktop | `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS), `%APPDATA%\Claude\claude_desktop_config.json` (Windows), `~/.config/Claude/claude_desktop_config.json` (Linux) | restart Claude Desktop |
| Google Antigravity | `~/.gemini/config/mcp_config.json` (earlier releases: `~/.gemini/antigravity/mcp_config.json`) | press Refresh under **…** › MCP Servers › Manage MCP Servers, or restart Antigravity |
| Windsurf | `~/.codeium/windsurf/mcp_config.json` | press Refresh in its MCP list, or restart Windsurf |
| VS Code | `mcp.json` in your user folder (`~/Library/Application Support/Code/User/` on macOS, `%APPDATA%\Code\User\` on Windows, `~/.config/Code/User/` on Linux), under `"servers"` with `"type": "stdio"` | start `form` from the MCP servers list |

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

```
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
```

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

## Skills

Form Studio's design and engineering practice is also served as MCP skills (the `io.modelcontextprotocol/skills`
extension, MCP 2026-07-28): `skills/list` names each skill with a digest of every file it holds, and the files are
read with `resources/read` at `skill://<name>/SKILL.md`. Claude Code lists them as `form:<skill>`. Skills are not
available in headless runs (`claude -p`, the Agent SDK) or to clients without the extension, so the same guidance
stays reachable through the `design_guide` tool.

This build of the server offers the extensions `io.modelcontextprotocol/skills`, `io.modelcontextprotocol/tasks`.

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
`install_software(confirm=True)` for a licence that needs no acceptance, work exactly as before.

## Tool search

Claude Code can defer MCP tools and find them with its ToolSearch tool. Every tool the instructions name (the
server's and the chat's) carries `_meta["anthropic/alwaysLoad"]: true` and is always loaded: `form_overview`, `triage`, `design_brief`, `design_guide`, `create_design`, `edit_design`, `update_design`, `render`, `measure`, `get_project`, `get_job`, `get_result`, `ask_user`, `suggest_replies`, `design_examples`, `plan_design`, `critique`, `add_feature`, `get_design_source`, `run_pipeline`, `verify`. Every tool's description opens with what it
does (a verb and its object), so a search finds it; descriptions and the instructions above stay within the 4,096
characters Claude Code reads. Form Studio's own chat runs Claude Code with `ENABLE_TOOL_SEARCH=auto` and ToolSearch
in its tools; `[chat] tool_search = "false"` in studio.toml (or `FORM_TOOL_SEARCH=false`) loads every tool up front
instead.

## Toolsets

Agents without tool search (the API adapter, Codex, Gemini CLI, Cursor, OpenCode and the other CLIs in Form Studio's
chat) would get every tool definition on every request. Form Studio's chat starts their server with
`FORM_TOOLSET=core`: 22 core tools are listed (`form_overview`, `triage`, `design_brief`, `design_guide`, `create_design`, `edit_design`, `update_design`, `render`, `measure`, `get_project`, `get_job`, `get_result`, `ask_user`, `suggest_replies`, `design_examples`, `plan_design`, `critique`, `add_feature`, `get_design_source`, `run_pipeline`, `verify`, `load_tools`), and `load_tools(pack)` lists a pack when the work needs
it (several packs joined by commas, or `"all"`). The server says `tools.listChanged` and sends
`notifications/tools/list_changed`; a client that keeps its first list calls a pack's tool through
`load_tools(pack, call=<tool>, args={...})`. A tool that is not listed can still be called by name, which lists its
pack. `triage`, `design_brief` and `plan_design` name the packs their next calls need (`load_tools` in the result).
`[chat] <agent>_toolset` (or `toolset`) in studio.toml overrides an agent's default; Claude Code gets `all`. A server
added by hand lists every tool unless `FORM_TOOLSET` says otherwise.

| Pack | For | Tools |
|---|---|---|
| `design` | more design editing: parameters, recipes, sketches, features by hand, repairs, revisions, analysis | `preview_change`, `commit_change`, `describe_recipe`, `create_project`, `design_rules`, `intent_edit`, `explain_design`, `repair_feature`, `build_candidates`, `refine_design`, `add_text`, `remove_text`, `get_sketch`, `edit_sketch`, `constrain_sketch`, `repair_sketch`, `redefine_feature`, `remove_feature`, `checkout_revision`, `compare_revisions`, `geometry_diff`, `analyze`, `analyze_selection`, `mass_properties`, `ask_measurement`, `calculate`, `list_annotations`, `annotate` |
| `concepts` | concepts, variants and searching the design space | `propose_concepts`, `pick_concept`, `dismiss_concepts`, `list_concepts`, `list_starters`, `design_table`, `explore_alternatives`, `optimize`, `save_variant`, `list_variants` |
| `mesh` | meshes, scans, photos, documents and links to CAD | `reconstruct`, `compare_reconstructions`, `import_reference`, `analyze_reference`, `analyze_assembly`, `compare_to_reference`, `reference_residual`, `fit_params`, `mesh_preflight`, `mesh_quality`, `scan_check`, `generate_mesh`, `mesh_generators`, `photo_profile`, `photos_to_cad`, `replace_part_guide`, `read_document`, `fetch_link`, `resolve_model_page` |
| `strength` | strength (FEA), studies, lighter parts, topology, lattices, inverse design | `strength_study`, `get_strength_study`, `list_studies`, `run_study`, `get_study`, `inverse_design`, `get_inverse_design`, `topology_optimise`, `get_topology`, `apply_topology`, `lattice_properties`, `lattice_fill`, `make_lighter`, `apply_lighter`, `test_plan`, `results_report` |
| `board` | circuit boards and their enclosures (KiCad) | `board_import`, `board_check`, `board_fab`, `board_schematic`, `board_place`, `board_route` |
| `cam` | manufacturing: CNC, sheet metal, cut services, cost | `manufacturability`, `apply_fix`, `flat_pattern`, `cut_file_check`, `bend_order`, `service_preflight`, `service_specs`, `cam_plan`, `cam_post`, `cam_simulate`, `estimate_cost`, `cost_compare`, `cost_rates` |
| `drawing` | engineering drawings, tolerances, PMI, parts lists and bought parts | `drawing`, `check_drawing`, `compare_drawing`, `drawing_views`, `drawing_to_cad`, `export_pmi`, `tolerance_stack`, `get_tolerance_stack`, `bom`, `standard_part`, `catalogue_parts` |
| `print` | 3D printing: printers, orientation, slicing, plates, print physics, physical results | `set_print_setup`, `slice_test_piece`, `compare_printers`, `suggest_orientation`, `print_simulation`, `plate_plan`, `set_part_print`, `pack_plate`, `list_printers`, `choose_printer`, `open_in_slicer`, `print_orient`, `print_strength`, `print_warp`, `record_physical_result` |
| `game` | game assets and Blender subdivision modelling | `game_asset`, `model_mesh` |
| `texture` | textures, photo renders, turntables, animations, appearance | `texture`, `render_photo`, `turntable`, `animate`, `share_card`, `set_appearance` |
| `assembly` | assemblies and mechanisms: placing parts, motion, linkages, sequence, robot files | `place_part`, `motion_study`, `linkage_synthesis`, `assembly_sequence`, `assembly_instructions`, `robot_files` |
| `makers` | ready-made generators: name tags, lithophanes, Gridfinity bins, threaded jars, gears (knobs, clips, hooks, stands and boxes are designed with create_design) | `make_name_tag`, `make_lithophane`, `make_gridfinity`, `make_threaded_jar`, `make_spur_gears` |
| `export` | files for other software, projects and recipes in and out | `open_in`, `freecad_macro`, `freecad_partdesign`, `inspect_fcstd`, `fusion_script`, `export_project`, `import_project`, `export_conversation`, `export_recipe`, `design_as_recipe`, `recipe_library`, `open_bench`, `export_part` |
| `project` | projects, knowledge, releases, setup and backups | `project_knowledge`, `search_projects`, `rename_project`, `duplicate_project`, `delete_project`, `backup`, `brief_presets`, `request_release`, `verify_release`, `setup_status`, `install_software` |

## Result budget

What an agent reads stays readable whole. On the stdio server (`form-mcp`, and the app's own server) every result is
compact JSON, and a result over 20,000 characters comes back as a summary with `result_id`: verdicts, states and
numbers first, every shortened list, text or object naming the `get_result(id, path=, offset=)` call that reads it,
a page at a time. A poll (`get_job`, `get_strength_study`, `get_study`, `get_inverse_design`, `get_topology`,
`list_studies`) answers with what changed since the same poll last answered and names the keys that did not change.
A design's preflight findings and warnings are said once; a later result names how many it repeats. A failure inside
Form Studio's own code says so ("an internal error ... not your input") and is recorded as a problem report, instead
of asking the agent to change its input.

## Tools at a glance

183 tools. Read-only tools never change a project.

| Tool | Access | What it does |
|---|---|---|
| [`form_overview`](#form_overview) | read-only | Get an overview of Form Studio: engine, slicer, printer, standard-part recipes, existing projects, the bench URL, the optional modules that are installed and the ones that are not (strength, Blender, FreeCAD, mesh to CAD, boards, study library...), and workflow: the calls each kind of request starts with. |
| [`setup_status`](#setup_status) | read-only | Check this machine's setup. What FORM can use on this machine (kernel, slicer, printer, agents) and the exact command that fixes each gap. |
| [`install_software`](#install_software) | changes | Install one thing from FORM's registry (ids come from setup_status → software), e.g. "parts", "claude", "slicer.orca". |
| [`describe_recipe`](#describe_recipe) | read-only | Describe a recipe's parameters. |
| [`design_guide`](#design_guide) | read-only | Read the design guide for code designs: read it before you write a design (every part and product is designed as code; recipes are only for standard parts). |
| [`design_brief`](#design_brief) | changes | Write a design brief. Stage 1 of a complex design: store the structured brief before any geometry. |
| [`plan_design`](#plan_design) | changes | Plan a design's features. Stage 2: store the feature plan for a brief (the id design_brief returned, or a project id). |
| [`design_examples`](#design_examples) | read-only | Search example designs and their code. |
| [`critique`](#critique) | changes | Critique a design with close-ups and metrics. |
| [`design_rules`](#design_rules) | changes | Design rules from the design's intent, a self-critique score, and fixes as edit_design ops. |
| [`intent_edit`](#intent_edit) | changes | Change a design from words: "a little taller", "stronger", "lighter", "20 % wider", "height to 50 mm". |
| [`explain_design`](#explain_design) | read-only | Explain a design in words: what it is, its size, how it is built feature by feature (and the parameters each reads), where it meets other parts (the fits and holes edits keep), its walls, and how the design rules for its process stand. |
| [`repair_feature`](#repair_feature) | changes | Repair a feature that does not build. |
| [`design_table`](#design_table) | changes | A design table: a family of variants of one design. |
| [`read_document`](#read_document) | read-only | Read a document such as a datasheet or drawing. |
| [`drawing_views`](#drawing_views) | read-only | Find the views on a drawing sheet. |
| [`compare_drawing`](#compare_drawing) | changes | Compare a model with the drawing it was made from. |
| [`fetch_link`](#fetch_link) | changes | Download what a link the person gave points to, from Form Studio's engine (use this instead of a shell: it works where your sandbox has no network). |
| [`resolve_model_page`](#resolve_model_page) | read-only | Resolve a model page link. What a model link is, without downloading files: site, title, author, licence, pictures and the file list (Printables, Thingiverse with an app token), or why the files cannot be fetched and how the person gets them (MakerWorld, Thingiverse without a token). |
| [`triage`](#triage) | read-only | Assess anything the person brings and choose the route: call this first for a file, a link or a request in words. |
| [`mesh_preflight`](#mesh_preflight) | read-only | Preflight a mesh file. Before working on a large mesh or scan (any format triage reads): triangles, vertices, bounds, closed or not, its class (light, medium, heavy, very heavy), estimated seconds for reading and analysing it, and a decimated display proxy for a heavy one. |
| [`create_design`](#create_design) | changes | Create a project from your own design code (see design_guide): one Python file defining one Recipe subclass, built with build123d. |
| [`update_design`](#update_design) | changes | Replace a design's code as a new revision (history keeps every version). |
| [`edit_design`](#edit_design) | changes | Edit a design's code by naming what changes: one build, one revision. |
| [`build_candidates`](#build_candidates) | changes | Build 2-6 versions of a risky design or step at the same time (one kernel worker each), verify and score every one, and report them; you choose which to keep. |
| [`refine_design`](#refine_design) | changes | Refine a design when you choose to: candidate refine changes, built and measured, that you pick from. |
| [`get_design_source`](#get_design_source) | read-only | Get a design's source code: the code a revision was built from (built-in recipes return their recipe file). |
| [`create_project`](#create_project) | changes | Create a standard part from a built-in recipe (gridfinity_bin, pegboard, hose_adapter, coupon...; form_overview lists them). |
| [`get_project`](#get_project) | read-only | Get a project's state: current revision with its parameters and their provenance, output status (current/stale/failed/missing), checks, fit model, next best actions, simulated slice, file paths, release gate and bench link. |
| [`verify`](#verify) | changes | Verify a design before you say it is done: one call. |
| [`preview_change`](#preview_change) | read-only | Build a candidate change for real and report what it would touch, without saving anything: changed features, interface dimensions, stability, fit yield, which outputs it would invalidate. |
| [`commit_change`](#commit_change) | changes | Save a change as a new revision (history is never rewritten). |
| [`run_pipeline`](#run_pipeline) | changes | Regenerate whatever is not current: solid -> exports -> checks -> slice. |
| [`export_part`](#export_part) | changes | Export one part of an assembly: its STEP and STL (as built, in the design's frame), in seconds, without the whole design's pipeline. |
| [`get_job`](#get_job) | read-only | Get a job's status: a pipeline job started by run_pipeline/commit_change; waits up to wait_s for it to finish. |
| [`render`](#render) | read-only | Render the part as an image. Look at the part. |
| [`animate`](#animate) | read-only | Animate a design. Make motion from real geometry. |
| [`compare_revisions`](#compare_revisions) | read-only | Compare two revisions. What changed between two revisions: parameters, features, interfaces, stability, fit. |
| [`geometry_diff`](#geometry_diff) | changes | Diff the geometry of two revisions. |
| [`manufacturability`](#manufacturability) | changes | Check a design for a manufacturing process. |
| [`apply_fix`](#apply_fix) | changes | Fix a manufacturability finding and prove it. |
| [`flat_pattern`](#flat_pattern) | changes | Lay a part flat for cutting and write the DXF and the flat blank as STEP. |
| [`cut_file_check`](#cut_file_check) | read-only | Check a DXF before a shop cuts it, or a design's own flat pattern or profile (written to DXF and read back). |
| [`bend_order`](#bend_order) | changes | Find an order in which a press brake can form every bend of a sheet-metal part, with a stated tool model: a V-die of 8 × t (Bystronic's rule, cited), an 88° groove, a gooseneck punch of stated dimensions sectioned to the bend's length, the part air-bent and checked at 25, 50, 75 and 100 % of each bend against punch, ram, die and bed, turned end for end when that helps. |
| [`service_preflight`](#service_preflight) | read-only | Check a part's flat pattern or DXF against a cut service's dated rule tables before a person sends it: material and thickness offered, part size per material and thickness, bending offered, bend angle, the service's bend radius and K-factor, minimum flange, bend length, smallest hole, hole to edge, and the cut-file rules. |
| [`cam_plan`](#cam_plan) | changes | Plan the CNC machining of a design on a 3-axis mill or router. |
| [`cam_post`](#cam_post) | changes | Write the G-code of the design's CAM plan for a controller, read it back and simulate it from the file. |
| [`cam_simulate`](#cam_simulate) | changes | Simulate the design's posted CNC program again from its file and say where it stands. |
| [`add_text`](#add_text) | changes | Put raised (or, with sunk, cut-in) lettering on a flat face of a Python design, as a real feature of its source: a new revision whose build adds a stage text_N with Form Studio's bundled font. |
| [`add_feature`](#add_feature) | changes | Add a feature to a Python design as a new revision, built in the kernel; returns the head, build_log, a short status (verbose=True: the whole project) and a six-view sheet and a section: look. |
| [`get_sketch`](#get_sketch) | read-only | Get the sketch of a feature made from one (extrude, cut, revolve): its plane, points, entities (line, circle, arc) and constraints, solved by form.sketch2d: point positions, the profile, degrees of freedom left, and the named dimensions with their values (each is a parameter "<feature>_<name>"). |
| [`edit_sketch`](#edit_sketch) | changes | Edit a feature's sketch with ops (or send the whole sketch), as one revision. |
| [`place_part`](#place_part) | changes | Place a part of an assembly (or the body of a one-body design, part="") as the stage's gizmo does, written into the design's source as one revision. |
| [`redefine_feature`](#redefine_feature) | changes | Change a feature made by hand (add_feature) after it was made, as one revision: its choices and the geometry it was picked on. |
| [`constrain_sketch`](#constrain_sketch) | changes | Auto-constrain a sketch (a feature's, a sketch object, or a DXF profile at path, repaired first): adds coincident, horizontal/vertical, concentric, tangent, parallel/perpendicular, equal, symmetric (about the origin's axes) and fix constraints the geometry shows within tol (mm) and angle_tol (degrees), then dimensions at round values until fully constrained. |
| [`repair_sketch`](#repair_sketch) | changes | Repair a sketch (a feature's, a sketch object, or a DXF profile at path): closes gaps up to tol (mm), removes zero-length and duplicate edges, merges collinear segments (within angle_tol degrees) and reports self-intersections. |
| [`standard_part`](#standard_part) | changes | Standard parts to buy (screws, nuts, washers, inserts, bearings, dowels, collars, shafts, LM bushings, GT2 pulleys and belts, NEMA motors, V-Slot extrusion and T-nuts, magnets, O-rings), generated from published tables: every dimension names its standard and table, or the maker's datasheet. |
| [`bom`](#bom) | changes | The parts list a buyer orders from: purchased items grouped by standard designation (e.g. "ISO 4762 M5×12 A2-70") with quantity, material and mass (the maker's catalogue value, else the modelled volume on the B-rep times the sourced density, else none), the made parts with their mass (mass_properties), and supplier numbers. |
| [`board_import`](#board_import) | changes | Bring a circuit board in and get what an enclosure for it must respect; you design the enclosure. |
| [`board_check`](#board_check) | read-only | Check a design's board and its enclosure. |
| [`board_fab`](#board_fab) | changes | Fab files for a design's board through the person's KiCad (kicad-cli): kinds from gerbers, drill, pos (pick-and-place), bom (from the board's schematic) and step (the board STEP); default all. |
| [`board_schematic`](#board_schematic) | changes | A KiCad schematic (.kicad_sch), read and written by Form Studio's own code. |
| [`board_place`](#board_place) | changes | Place a board's parts against its enclosure (force-directed, then every constraint made exact). |
| [`board_route`](#board_route) | changes | Route a KiCad board: real segments and vias written into the .kicad_pcb. |
| [`remove_feature`](#remove_feature) | changes | Remove a feature as a new revision: a standard feature added with add_feature ("boss_1", "hook_1"), or any feature of a FeatureDesign (its method goes; the features before it load from their checkpoints). |
| [`compare_printers`](#compare_printers) | read-only | Slice the head revision's exported model for real on every printer set up in every installed slicer (the selected printers first, up to limit; or only the printer ids given, from list_printers) and return each one's simulated print time, filament grams and cost from the user's prices, with the fastest, least filament and cheapest. |
| [`make_lighter`](#make_lighter) | read-only | Make it lighter: search changes that reduce mass while every check that passes now still passes. |
| [`apply_lighter`](#apply_lighter) | changes | Keep a make_lighter candidate: changes (parameter values) are committed as a new revision; settings ({"infill": percent, "walls": count}) become this design's print settings over the slicer's process. |
| [`replace_part_guide`](#replace_part_guide) | read-only | Guide a replacement part from a photo. |
| [`turntable`](#turntable) | read-only | Render a turntable of the head revision from the kernel's mesh. |
| [`remove_text`](#remove_text) | changes | Remove lettering added with add_text (mark_id like "text_1"; get_design_source shows the block). |
| [`assembly_instructions`](#assembly_instructions) | changes | Write assembly instructions. Assembly instructions as a PDF from the design's assembly declaration: a parts page with computed volumes, then one page per part going on (in the declaration's parent order, at its explode offset, with arrows; after assembly_sequence, in the computed order with each arrow along the proved insertion direction). |
| [`drawing`](#drawing) | changes | Make the engineering drawing. A shop drawing made from the solid: views by OCCT hidden-line removal (first or third angle, a section through the bores, a detail of small features, an isometric), the largest ISO scale that fits the sheet (A4-A0, ANSI A-E), dimensions measured on the B-rep and placed without overlaps, an ISO 7200 title block. |
| [`export_pmi`](#export_pmi) | changes | Export STEP AP242 with PMI. The solid as STEP AP242 with semantic PMI attached to its faces: every dimension of the drawing with its tolerance (fits as limits), the datums and the geometric tolerances (each frame's datums in order, with their M/L modifiers), written through OCCT's XCAF document. |
| [`check_drawing`](#check_drawing) | changes | Check a drawing against the part. |
| [`drawing_to_cad`](#drawing_to_cad) | changes | Turn a 2D engineering drawing (multi-view, dimensioned; PDF with a text layer, DXF or SVG) into an editable design: the views and the projection (first or third angle) are found, the dimensions read (vector text, no OCR), the features recognised (extrusions, holes, counterbores, slots, fillets, chamfers, revolves) and written as a FeatureDesign with every size a parameter: "specified" when it is a dimension on the drawing, "assumed" when measured off the lines or inferred (each parameter says which). |
| [`checkout_revision`](#checkout_revision) | changes | Make an earlier revision the head again (nothing is deleted). |
| [`set_print_setup`](#set_print_setup) | changes | Set the print setup. Print orientation (as_modelled, on_back, on_front, on_left, on_right, inverted, or a "down:x,y,z" id from suggest_orientation), the acceptable total fit gap window, and whether the pipeline slices automatically. |
| [`explore_alternatives`](#explore_alternatives) | read-only | Build a small grid of real variants (1-2 parameters, up to 5 values each) and rank them. |
| [`optimize`](#optimize) | read-only | Optimize a design. Goal seek: search parameter ranges for the best design that meets constraints. |
| [`slice_test_piece`](#slice_test_piece) | changes | Cut a thin ring through the fit interface of this revision and slice it, so a cheap test print can check the fit before the whole part. |
| [`record_physical_result`](#record_physical_result) | changes | Record what the USER observed or measured on the real part, after a real print or a real machining run. |
| [`request_release`](#request_release) | read-only | Check whether the head revision can be released and hand the decision to the user. |
| [`verify_release`](#verify_release) | read-only | Re-hash every file of a release against its manifest and say whether it still matches the head revision. |
| [`open_in`](#open_in) | changes | Open a current output in the user's own software: what = step \| stl \| 3mf \| gcode \| folder. |
| [`open_in_slicer`](#open_in_slicer) | changes | Open the design in the user's slicer, sliced with settings chosen for this part on this printer: orientation (the one set with print_orient or set_print_setup is kept; the orientation finder's first choice only when none was set), layer height, walls, top/bottom layers, infill and pattern, supports (only where overhangs need them), brim, seam, filament for the design's material and the speed profile (one of the printer's own process presets). |
| [`open_bench`](#open_bench) | changes | Open the bench web page. The bench is the local web page where the user inspects the 3D model, compares revisions and approves releases. |
| [`brief_presets`](#brief_presets) | read-only | List brief presets. Intake guidance for common kinds of part (remote holder, desk accessory, organizer, bathroom mount, enclosure, car accessory): the questions worth asking the person, environment defaults (temperature, humidity, UV, load), a material to start from and the checks to plan for. |
| [`import_reference`](#import_reference) | changes | Import an existing part (e.g. a Raspberry Pi 5 STEP from the manufacturer) into a project's references: STEP, IGES, BREP, a mesh (STL, OBJ, 3MF, PLY, OFF, AMF, glTF/GLB, DAE, X3D, VRML, VTK) or a scan (XYZ, PTS, LAS, E57: made a surface first); a zip imports every part in it. |
| [`compare_reconstructions`](#compare_reconstructions) | read-only | Competing mesh-to-CAD results side by side, each run for real and measured against the mesh: "exact" (the mesh's triangles as a solid), "surfaces" (planes, cylinders, cones, spheres, tori and patches), "features" (the full parametric route) and "loose" (the full route at twice the tolerance). |
| [`reconstruct`](#reconstruct) | changes | Turn a mesh or scan into a design, by the route its triage chooses (STL, OBJ, 3MF, PLY, OFF, AMF, glTF/GLB, DAE, X3D, VRML, VTK; XYZ, PTS, LAS, E57 point clouds become a surface first; a zip of meshes: one design, a part each; units of glTF, DAE, AMF, 3MF, LAS and E57 are converted). |
| [`analyze_reference`](#analyze_reference) | read-only | Read an imported mesh or scan like an engineer before modelling it again as clean CAD (design_guide topic "reference_parts"). |
| [`analyze_assembly`](#analyze_assembly) | read-only | Analyze an assembly of meshes. |
| [`compare_to_reference`](#compare_to_reference) | read-only | Compare the design (or one part of its assembly) with an imported mesh, to iterate a remodel until it is within tolerance (default 0.1 mm for a remodel; say which you used). |
| [`reference_residual`](#reference_residual) | read-only | List what remains of a remodel. |
| [`fit_params`](#fit_params) | changes | Tune the design's declared Params so it lies closer to an imported mesh: bounded least squares over those Params only (each inside its own min and max and at most max_change mm from its value), every evaluation a real build. |
| [`freecad_macro`](#freecad_macro) | read-only | Write a FreeCAD macro (.FCMacro) next to the current STEP export. |
| [`freecad_partdesign`](#freecad_partdesign) | changes | The design as a native FreeCAD PartDesign feature tree (.FCStd) with editable history, built and checked in FreeCAD's command line (freecadcmd). |
| [`inspect_fcstd`](#inspect_fcstd) | read-only | Check a FreeCAD PartDesign file (.FCStd) before you hand it over: any file, your own FreeCAD script's or freecad_partdesign's. |
| [`fusion_script`](#fusion_script) | changes | Export for Autodesk Fusion: a Python script (public adsk.core / adsk.fusion API only) that rebuilds the design as a parametric timeline when run in Fusion (Utilities > Scripts and Add-Ins). |
| [`analyze`](#analyze) | read-only | Analyze the part as a map. An analysis map of the part, computed from the real geometry: a picture with its legend, and the statistics. |
| [`measure`](#measure) | read-only | Measure distances and features of the part. |
| [`mass_properties`](#mass_properties) | read-only | Mass, centre of mass, inertia tensor and principal axes, computed on the B-rep (OCCT), per part and for the whole. |
| [`motion_study`](#motion_study) | read-only | Play a mechanism over time and check it along the whole motion. |
| [`robot_files`](#robot_files) | read-only | Write robot files from the assembly: URDF, SRDF and MJCF (MuJoCo) with one link per part, joints from the declared joints with their limits (hinge revolute or continuous, slide prismatic; cylindrical and ball split in URDF, native in MJCF), couplings as mimic and equality joints, loops as MJCF equality connects (URDF is a tree: listed), inertia per link from the B-rep mass properties (mass, centre of mass and tensor in the link frame, the part's sourced density), visual STL per link and collision as CoACD convex pieces when installed, else a convex hull (collision="hull" \| "box" \| "coacd"). |
| [`assembly_sequence`](#assembly_sequence) | read-only | Compute an order the parts can go together in, and each part's insertion direction: by disassembly, taking out one part at a time that can leave on a straight line (local freedom from the contact normals, then a collision sweep until it is clear); the assembly order is the reverse. |
| [`analyze_selection`](#analyze_selection) | read-only | Analyse a selection on the CAD solid without saving it. |
| [`list_annotations`](#list_annotations) | read-only | List annotations. The selections the person named and kept on this design (annotations): name, note, the revision they were made on, the picked items and their computed analysis, and `text` describing each. |
| [`annotate`](#annotate) | changes | Keep a selection on the head revision with a name and a note (for example a place you want the person to look at, or one you changed). |
| [`set_appearance`](#set_appearance) | changes | Set the colour and material of a design. |
| [`suggest_orientation`](#suggest_orientation) | read-only | Rank the ways the part can lie on the plate: the six axis orientations plus every flat face on its convex hull. |
| [`print_simulation`](#print_simulation) | read-only | Simulate the print layer by layer. |
| [`estimate_cost`](#estimate_cost) | read-only | Estimate the cost. Without `process`: the print cost of the current slice as before (filament, electricity and machine time per plate and for `copies`, plus the same volume in the slicer's other materials; grams and hours are the slicer's simulation, prices the user's; when a cost is null, "needs" says which number to ask for; no currency is assumed). |
| [`cost_compare`](#cost_compare) | read-only | Compare cost per part against quantity across processes. |
| [`cost_rates`](#cost_rates) | changes | Read or set the rates the cost models use. |
| [`plate_plan`](#plate_plan) | read-only | Plan the plates. How the design's printed parts go onto plates: each part as it lies on its own (orientation, size, material), the plates they are packed onto when the design does not fit one plate (or its parts differ in material), parts too big for the plate (with their size against the bed and what would make them fit), and per plate the slicer's time and filament when it has been sliced. |
| [`set_part_print`](#set_part_print) | changes | Set one part's print settings. |
| [`pack_plate`](#pack_plate) | read-only | Pack copies on a plate. Do `copies` of this design fit on one plate? |
| [`render_photo`](#render_photo) | changes | Render a photo-real image. A realistic-looking render of the current revision's exported STL, made by Blender headless (if installed). |
| [`save_variant`](#save_variant) | changes | Save a named variant of the design ("Travel version", "Thick walls"): a complete set of parameter values kept in the project next to the revisions. |
| [`list_variants`](#list_variants) | read-only | List variants. The head and every saved variant side by side: size and volume (computed), print time and grams (simulated, only when the variant is a revision with a current slice), fit yield (modelled), checks, and each variant's differences from the head. |
| [`share_card`](#share_card) | read-only | Make a share card image. A 1600 x 900 share image of the head revision: the part with dimension lines, its name, size and volume (computed), print time and grams (simulated; only if the slice is current), checks, the revision and "Designed with FORM". |
| [`rename_project`](#rename_project) | changes | Change a project's display name (up to 80 characters). |
| [`duplicate_project`](#duplicate_project) | changes | Copy a project with its revisions, variants and built outputs under a new id (from the new name; default "<old name> copy"). |
| [`delete_project`](#delete_project) | changes | Delete a project by moving its whole folder to the trash folder inside the projects folder (<projects folder>/.trash/<id>-<UTC time>). |
| [`list_printers`](#list_printers) | read-only | List printers. Every printer set up in every installed slicer (the user's own presets and the system printers they enabled), with slicer, bed size and nozzle, plus the default printer. |
| [`choose_printer`](#choose_printer) | changes | Use a printer for one design (`project`) or as the default for designs without their own choice (`default=True`, written to studio.toml after a backup). |
| [`ask_user`](#ask_user) | read-only | Ask the person one question and wait for the answer. |
| [`ask_measurement`](#ask_measurement) | changes | Ask the person to measure one dimension of the design, and wait. |
| [`propose_concepts`](#propose_concepts) | changes | Propose concepts. For a new idea: build 2-4 genuinely different concepts as real designs, so the person can pick one. |
| [`pick_concept`](#pick_concept) | changes | Pick a concept. The person picked a concept (in words; in the app they pick on the board). |
| [`dismiss_concepts`](#dismiss_concepts) | changes | Dismiss concepts. The person wants none of the concepts picked: close the group without a pick. |
| [`list_concepts`](#list_concepts) | read-only | List concepts. Open concept groups ({groups: [...]}, newest first), or one group's board with group=<id>. |
| [`suggest_replies`](#suggest_replies) | read-only | Offer up to 3 short follow-up messages the person might send next (each under 80 characters, written as the person would say it, e.g. "Make the walls 2 mm"). |
| [`get_result`](#get_result) | read-only | Read the rest of a summarised result. |
| [`load_tools`](#load_tools) | read-only | Load a pack of tools. Only a core of the tools may be listed at first (the toolset); load a pack when the work needs it: pack is one name, several joined by commas, or "all". |
| [`list_starters`](#list_starters) | read-only | List starter ideas. Ideas for what this person might design next, ranked from what they already design (the building blocks and kinds of part in their projects, their printer and material, what they pinned or used): {prompts: [{id, text, source, pinned}], briefs: [...]}. |
| [`recipe_library`](#recipe_library) | read-only | Search the recipe library: built-in recipes and recipes the person installed ("mine"), to find a building block to start a design from. |
| [`export_recipe`](#export_recipe) | changes | Write an installed ("mine") recipe as one .formrecipe file: its code, meta.json (parameters, author, tags, the code's SHA-256) and preview.png drawn from a real build at its defaults. |
| [`design_as_recipe`](#design_as_recipe) | changes | Turn a design's current code into a recipe whose defaults are the design's values; ranges narrow a parameter's range ({key: [min, max]}, never wider than the code's own). |
| [`export_project`](#export_project) | changes | Write the project, its conversations and the code its revisions were built from to one .formstudio file (default: <projects folder>/<project>.formstudio). |
| [`import_project`](#import_project) | changes | Import a .formstudio or .formproj archive (or a conversation .json) from an absolute path. |
| [`export_conversation`](#export_conversation) | read-only | Export a conversation. A saved conversation as Markdown (format="md", to read or share) or JSON (format="json", to import again). |
| [`model_mesh`](#model_mesh) | changes | Model a subdivision cage in Blender with declarative ops (never code), e.g. [{"op":"cage_new","primitive":"cube","size":[40,30,20]}, {"op":"name_region","name":"top", "faces":{"normal":[0,0,1],"within_deg":10}}, {"op":"extrude_region","faces":{"region":"top"},"offset":8}]. |
| [`game_asset`](#game_asset) | changes | Make a design a game asset: LOD0-LOD3 at triangle budgets (from subdivision cage levels first; decimated LODs are automatic retopology), UVs (region seams or Smart UV, packed), materials from the design's zones, Cycles-baked base colour, normal, ORM and AO maps (texture_px 1024\|2048\|4096; bake fast\|quality), convex-hull collision per part (collision="coacd" when CoACD is installed), pivot and scale. |
| [`list_studies`](#list_studies) | read-only | List every study, route and document of a design with its state: the Bench. |
| [`run_study`](#run_study) | changes | Run one Bench entry for the head revision (ids from list_studies). |
| [`get_study`](#get_study) | read-only | Read one Bench entry: its state, the revision it describes, its headline with evidence, its files and stored numbers, and the log of its runs. |
| [`strength_study`](#strength_study) | changes | Run a strength study on the design: will it hold? |
| [`get_strength_study`](#get_strength_study) | read-only | Read a strength study: its state (never, running with progress, current, stale with the revision the stored result describes, failed with why), and the result. |
| [`calculate`](#calculate) | changes | Size a part from requirements with a standard's equations, and write it as a design. |
| [`project_knowledge`](#project_knowledge) | changes | Read or add to a design's knowledge: notes, decisions, open questions and references kept with the design across conversations, files attached to it and documents made from templates. |
| [`search_projects`](#search_projects) | read-only | Search everything on this computer: designs by name and by what they are (a description written from the brief, building block, features, size, colours and purpose: "red bracket", "case for a board"), their features and parameters, knowledge notes, documents, attached files and conversations. |
| [`make_name_tag`](#make_name_tag) | changes | Make a name tag or keychain: the text in real font outlines, raised (or engraved, sunk=1) on a rounded plate that grows with it, with a keyring hole (ring=1). |
| [`make_lithophane`](#make_lithophane) | changes | Make a lithophane or relief from a picture the person gave (an absolute path; read locally, never sent): thick where dark (lithophane) or high where bright (relief), on a frame. |
| [`make_gridfinity`](#make_gridfinity) | changes | Make a Gridfinity bin, tray or baseplate from the built-in recipes. |
| [`make_threaded_jar`](#make_threaded_jar) | changes | Make a threaded jar and its screw lid, side by side: a 45-degree printing thread at any pitch (iso=0) or ISO metric (iso=1: ISO 68-1 profile, ISO 261 coarse pitch). |
| [`make_spur_gears`](#make_spur_gears) | changes | Make a spur gear pair in mesh with the gear calculator (ISO 21771 geometry, Lewis bending; every revision runs the calculation again). |
| [`mesh_generators`](#mesh_generators) | read-only | List the mesh generators (TRELLIS.2 on this computer; Meshy and Tripo on the person's own key; Hunyuan, listed but not wired) with whether each is ready and what it needs. |
| [`generate_mesh`](#generate_mesh) | changes | Generate a mesh from words or a picture (an absolute path) with a generator the person set up, then rebuild it as an editable design: split into parts at its concave creases and triaged, each part rebuilt (parametric where it can be; an organic part keeps verified surfaces) with its deviation map, labelled "generated by <provider>/<model>"; split lists each part's class, layer, editable share and distance. |
| [`print_orient`](#print_orient) | changes | Find the print orientation over several objectives at once. |
| [`print_strength`](#print_strength) | changes | Strength of the part as printed, layer by layer. |
| [`print_warp`](#print_warp) | read-only | Warp risk of the part as printed: an indicator, never a predicted lift in millimetres. |
| [`inverse_design`](#inverse_design) | changes | Inverse design: state what the part must do and get the variants that do it, each built by the kernel and studied by the real solver. |
| [`get_inverse_design`](#get_inverse_design) | read-only | Read an inverse design search: running with its progress, or the stored result. |
| [`topology_optimise`](#topology_optimise) | changes | Topology optimisation written back as editable features. |
| [`get_topology`](#get_topology) | read-only | Read a topology optimisation: running with its progress (iteration, compliance), or the stored result. |
| [`apply_topology`](#apply_topology) | changes | Keep a topology optimisation. Default: its lightening pockets become features of the design, as one revision (each can be suppressed, deleted or reshaped; topo_inset, topo_fillet and topo_web are parameters). |
| [`tolerance_stack`](#tolerance_stack) | changes | Tolerance stack-up of a gap. From dimensions the person gives, no design needed: rows=[{"name", "nominal" (mm), "tol": ±t \| [lower, upper] (deviations) \| "+0/-0.12", or "plus" and "minus", "sign": +1 opens the gap \| -1 closes it, "dist": normal \| uniform}], spec=[LSL, USL]: worst case, RSS, Monte Carlo (seeded), Cpk, each row's share, whether the gap can go negative, and what keeps it in spec (centring with the nominal change per row, or the tolerance to remove, row by row); written as report.md, stack.csv, histogram.png and input.json (files), beside the design when project is given, else under the data folder. |
| [`get_tolerance_stack`](#get_tolerance_stack) | read-only | Read the tolerance stacks kept with a design. |
| [`lattice_properties`](#lattice_properties) | read-only | What a lattice or TPMS cell is worth, before anything is built. |
| [`lattice_fill`](#lattice_fill) | changes | Fill a design (or a box inside it) with a lattice or TPMS, leaving a skin: one feature in the design's source, a new revision. |
| [`linkage_synthesis`](#linkage_synthesis) | changes | Find a four-bar linkage from what it must do, check it and play it. |
| [`photo_profile`](#photo_profile) | changes | A flat part's outline from a photo with a reference object, as a dimensioned sketch in millimetres. |
| [`photos_to_cad`](#photos_to_cad) | changes | Several photos of one object (front, side, top) to an editable parametric design. |
| [`catalogue_parts`](#catalogue_parts) | changes | The parts catalogue: ISO fasteners and maker hardware modelled from the maker's drawing or datasheet (NEMA 8-23 steppers, MISUMI 3030/4040 T-slot profiles, nuts and brackets, V-Slot 2020/2040, HIWIN MGN7-15 rails and blocks, LM bushings and rods, 6xx/68x bearings, GT2 pulleys and idlers, heat-set inserts, Raspberry Pi 4/5/Zero 2 W, Pico, Arduino Uno/Nano, ESP32-DevKitC, USB-C breakout, SG90/MG996R servos, 4010/5015 fans, Omron micro switches and B3F buttons, DC jacks), every dimension with its document and the date it was read (specified) or marked assumed with why. |
| [`service_specs`](#service_specs) | changes | Read a cut service's published specs again (size per material and thickness, bending chart, K-factors), only when the person asked for it. |
| [`texture`](#texture) | changes | Put a displacement texture on a design or a mesh. |
| [`mesh_quality`](#mesh_quality) | read-only | Mesh a design's B-rep (project=) or a STEP file (step=) as a process-grade mesh: watertight, conforming across faces, near-equilateral and sliver-free (isotropic remeshing with the B-rep's edges and corners kept), at target_mm (0: 1/60 of the part's size) shortened where the surface curves so it stays within chord_mm (adaptive). |
| [`scan_check`](#scan_check) | changes | Check a 3D scan (STL, PLY, OBJ, 3MF, point clouds) against what it should be. |
| [`test_plan`](#test_plan) | changes | The physical test plan of a design's head revision, from what it claims: one test per brief requirement, per fit (ISO 286 holes and pairs, the fit window, assembly mates), per critical dimension (brief and interface parameters, measured or specified values, the overall size) and per strength-study load. |
| [`results_report`](#results_report) | changes | The results report of a design's head revision: the design with its revision and hashes, every check and study with its evidence class and stated error, the physical results recorded against the test plan, open items and a verdict. |
| [`backup`](#backup) | changes | Backups of every design and conversation, and Recently deleted. |

## Tools

### `form_overview`

*Read-only.*

Get an overview of Form Studio: engine, slicer, printer, standard-part recipes, existing projects, the bench
URL, the optional modules that are installed and the ones that are not (strength, Blender, FreeCAD, mesh to
CAD, boards, study library...), and workflow: the calls each kind of request starts with. Start here.

### `setup_status`

*Read-only.*

Check this machine's setup. What FORM can use on this machine (kernel, slicer, printer, agents) and the exact command that fixes each gap.
Never run a fix without asking the user; the simplest path is to ask them to run `form setup` in a terminal.

### `install_software`

Install one thing from FORM's registry (ids come from setup_status → software), e.g. "parts", "claude",
"slicer.orca". Without confirm=True nothing runs: you get the exact commands to show the user. Ask the user
first, then call again with confirm=True. Never asks for a password; sign-in is not an install.
Outside Form Studio's chat, a client with its own forms (MCP elicitation) shows the command and the licence
and asks the person instead (always for a non-commercial licence, even with confirm=True).

| Argument | Type | Required |
|---|---|---|
| `id` | string | yes |
| `confirm` | boolean |  |
| `method` | string \| null |  |

### `describe_recipe`

*Read-only.*

Describe a recipe's parameters. Parameters (unit, range, group, the feature each one drives), features and what the recipe checks.
recipe: a built-in recipe id, the src:/scad: id get_design_source shows, or a project id (its head's design).

| Argument | Type | Required |
|---|---|---|
| `recipe` | string | yes |

### `design_guide`

*Read-only.*

Read the design guide for code designs: read it before you write a design (every part and product is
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
textures. Then design_examples for a close exemplar, and create_design.

| Argument | Type | Required |
|---|---|---|
| `topic` | string |  |
| `purpose` | string \| null |  |

### `design_brief`

Write a design brief. Stage 1 of a complex design: store the structured brief before any geometry. goal: what it is and does.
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
exemplar only when you need it.

| Argument | Type | Required |
|---|---|---|
| `name` | string | yes |
| `goal` | string | yes |
| `requirements` | array \| null |  |
| `dimensions` | object \| null |  |
| `constraints` | array \| null |  |
| `unknowns` | array \| null |  |
| `style` | string |  |
| `purpose` | string \| null |  |
| `references` | array \| null |  |
| `project` | string \| null |  |
| `assertions` | array \| null |  |

### `plan_design`

Plan a design's features. Stage 2: store the feature plan for a brief (the id design_brief returned, or a project id).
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
Then create_design(..., plan=<brief id>).

| Argument | Type | Required |
|---|---|---|
| `brief` | string | yes |
| `features` | array | yes |
| `parts` | array \| null |  |
| `key_dimensions` | object \| null |  |
| `mechanisms` | array \| null |  |
| `textures` | array \| null |  |
| `risks` | array \| null |  |
| `approach` | string |  |
| `references_used` | array \| null |  |
| `product_class` | string |  |
| `clearances` | object \| null |  |
| `magnets` | array \| null |  |

### `design_examples`

*Read-only.*

Search example designs and their code. Complete, high-quality example designs (build123d + form.craft) to learn construction from, over 40 of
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
study_only and copyleft ones as a pattern and notes, without code.

| Argument | Type | Required |
|---|---|---|
| `query` | string |  |
| `name` | string |  |
| `technique` | string |  |
| `category` | string |  |
| `pattern` | string |  |
| `licence` | string |  |

### `critique`

Critique a design with close-ups and metrics. Stage 5: look closely and measure. Returns a close-up render of each feature, computed metrics (smallest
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
one ("since_last_pass" names what did not and the get_result call for the whole pass). full=true: whole.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `notes` | string |  |
| `reads_as` | string |  |
| `product_class` | string |  |
| `aesthetic` | object \| null |  |
| `full` | boolean |  |

### `design_rules`

Design rules from the design's intent, a self-critique score, and fixes as edit_design ops.
Without a project: the rules to design to before writing code, for a process (fdm, injection, cnc...),
purpose and material, each with its guidance and published source. With a project: every rule checked on
its parameters (read through the intent graph: walls, ribs, bosses, rounds, clearances, holes, snap hooks),
scores for manufacturability, strength proxies, aesthetics and editability (ergonomics is not scored: no
sourced table), each deduction with its cause and evidence class, and ranked fixes. A safe fix moves a free
"form" parameter toward a source's limit inside its range and passes the design's own constraints.
apply=True keeps every safe fix as one revision and scores it again; undo="<rule id>" or "all" puts the
values back as a new revision. Pass expect_head when you apply.

| Argument | Type | Required |
|---|---|---|
| `project` | string |  |
| `process` | string |  |
| `material` | string |  |
| `purpose` | string |  |
| `measure` | boolean |  |
| `apply` | boolean |  |
| `undo` | string |  |
| `expect_head` | integer \| null |  |

### `intent_edit`

Change a design from words: "a little taller", "stronger", "lighter", "20 % wider", "height to 50 mm".
Reads which parameters drive that direction from the design's intent graph (sizes along Z for taller, the
structural walls and ribs for stronger or lighter, rounds for rounder) and moves the related ones with them:
keep="ratios" (default) keeps walls, ribs and rounds in proportion to the size they follow; keep="sizes"
moves the driver alone. Fits, clearances and holes stay unless the words name them ("looser fit"). Lighter
never goes under the process floor. Returns edit_design ops, each change with why, what was kept, and any rule
the new values miss. apply=True commits them as one revision (preview_change first to look).

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `text` | string | yes |
| `keep` | string |  |
| `apply` | boolean |  |
| `expect_head` | integer \| null |  |

### `explain_design`

*Read-only.*

Explain a design in words: what it is, its size, how it is built feature by feature (and the parameters
each reads), where it meets other parts (the fits and holes edits keep), its walls, and how the design rules
for its process stand. Read from the code (static); it never claims more than the source holds.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `process` | string |  |
| `material` | string |  |

### `repair_feature`

Repair a feature that does not build. Diagnoses the failure (fillet too large, a boolean that grazes or
misses, a loft that twists, a shell that folds) and tries the known rewrites for that cause in order, each
built by the kernel: craft.safe_fillet then half and quarter radius; craft.safe_cut / safe_union /
safe_intersect; craft.safe_loft; craft.safe_shell. feature + code: the method you sent that failed; without
code, the head's skipped feature. Returns the first rewrite that builds as an edit_design op (every one tried,
with its result), or says none did. Never deletes a feature. apply=True keeps it as a revision.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `feature` | string |  |
| `code` | string |  |
| `apply` | boolean |  |
| `expect_head` | integer \| null |  |

### `design_table`

A design table: a family of variants of one design. rows: [{name, values: {param: value}}]; scales:
{"S": 0.8, "M": 1.0, "L": 1.25}, each made like "20 % bigger" (free sizes scale, walls and rounds keep
their ratios, fits stay). Every row is checked against the design's own constraints (a dry run of its numbers)
and the design rules before anything is built; a row that breaks one is marked, never dropped. save=True keeps
the good rows as named variants (list_variants), each built by the kernel when it is saved.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `rows` | array \| null |  |
| `scales` | object \| null |  |
| `save` | boolean |  |

### `read_document`

*Read-only.*

Read a document such as a datasheet or drawing. Look at a datasheet or mechanical drawing: an https URL or a local file (PDF, PNG, JPEG, WebP). PDF pages come
back as images, because a drawing's dimensions are graphics that text extraction loses, plus any text on the page.
pages: "1", "1-3", "2,5" (at most 4). Use this for official dimensions of boards, devices and hardware.
Look closer: region=[x0, y0, x1, y1] returns that part of the first page enlarged, in pixels of the page image
(its size is in the reply) or as fractions 0-1 from the top left; scale 1-6 (default 3 with a region). A PDF is
rendered again at that resolution (real detail, plus the text inside the region); a picture is enlarged.
Small dimension text on a whole sheet is not readable: crop each view (drawing_views lists them). grid=True draws
a labelled pixel grid on the page so a region can be picked by eye.

| Argument | Type | Required |
|---|---|---|
| `source` | string | yes |
| `pages` | string |  |
| `region` | array \| null |  |
| `scale` | number |  |
| `grid` | boolean |  |

### `drawing_views`

*Read-only.*

Find the views on a drawing sheet. A picture or PDF page of an engineering drawing: the blocks on it (each
orthographic view, isometric, hatched section, the title block, tables and notes) with their boxes in page
pixels and fractions, names read from the layout (front, top, side; for first and third angle unless
projection says which; always marked as read from the layout), and a tile per block at a scale that makes
its dimension text readable, plus a 3 x 2 grid of the page. images: "tiles" (the overview with numbered boxes
and every block's tile), "overview" or "none"; tiles are also saved as files. ocr: "auto" (when the optional
OCR module is installed), "on" or "off": each word with its box and confidence, dimensions parsed, unsure ones
marked; diameter, plus-minus and degree signs are often lost, so check each number on its tile. Then
read_document(source, region=box) for any closer look.

| Argument | Type | Required |
|---|---|---|
| `source` | string | yes |
| `page` | integer |  |
| `ocr` | string |  |
| `projection` | string |  |
| `images` | string |  |

### `compare_drawing`

Compare a model with the drawing it was made from. model: a Form Studio design (project id or name) or a CAD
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
it and compare again. images: "both", "overlay" or "none".

| Argument | Type | Required |
|---|---|---|
| `source` | string | yes |
| `model` | string | yes |
| `page` | integer |  |
| `rows` | array \| null |  |
| `regions` | object \| null |  |
| `projection` | string |  |
| `sheet` | string |  |
| `general` | string |  |
| `rev` | integer \| null |  |
| `images` | string |  |

### `fetch_link`

Download what a link the person gave points to, from Form Studio's engine (use this instead of a shell: it
works where your sandbox has no network). A file link (any part, mesh, scan, drawing or zip triage reads, a PDF or
an image; also a signed
MakerWorld download link, fetched at once before it expires) is downloaded; a Printables model page has its
part files downloaded with title, author and licence; a Thingiverse or MakerWorld page returns why its files
cannot be fetched and what the person can do; any other page is not read (resolve_model_page reads its title).
In a Form Studio chat the files are attached to the conversation; otherwise they are saved under the data
folder. Each mesh comes with its preflight (triangles, size, closed or not, class). Only fetch links the
person gave you. Outside Form Studio's chat, a client with its own forms (MCP elicitation) asks the person
before a download over 100 MB; declined: {fetched: false, refused}.

| Argument | Type | Required |
|---|---|---|
| `url` | string | yes |
| `conversation` | string |  |

### `resolve_model_page`

*Read-only.*

Resolve a model page link. What a model link is, without downloading files: site, title, author, licence, pictures and the file list
(Printables, Thingiverse with an app token), or why the files cannot be fetched and how the person gets them
(MakerWorld, Thingiverse without a token). Any other page: its OpenGraph title, description and pictures as a
visual reference. Then fetch_link(url) downloads what can be downloaded.

| Argument | Type | Required |
|---|---|---|
| `url` | string | yes |

### `triage`

*Read-only.*

Assess anything the person brings and choose the route: call this first for a file, a link or a request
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
decide before a larger plan. Reads only; nothing is changed, moved or sent.

| Argument | Type | Required |
|---|---|---|
| `source` | string | yes |
| `intent` | string |  |
| `tolerance` | number |  |

### `mesh_preflight`

*Read-only.*

Preflight a mesh file. Before working on a large mesh or scan (any format triage reads): triangles, vertices, bounds, closed or not, its class
(light, medium, heavy, very heavy), estimated seconds for reading and analysing it, and a decimated display
proxy for a heavy one. The proxy is for display only; analysis and import always use the file itself.
path: absolute local path. Cached by path, size and time, so asking again is instant.

| Argument | Type | Required |
|---|---|---|
| `path` | string | yes |

### `create_design`

Create a project from your own design code (see design_guide): one Python file defining one Recipe subclass,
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
whole project as get_project gives it), a six-view sheet and a section: look.

| Argument | Type | Required |
|---|---|---|
| `name` | string | yes |
| `source` | string | yes |
| `brief` | string |  |
| `values` | object \| null |  |
| `run` | boolean |  |
| `language` | string |  |
| `references` | array \| null |  |
| `purpose` | string \| null |  |
| `process` | string \| null |  |
| `plan` | string |  |
| `relation` | string |  |
| `partial` | boolean |  |
| `refine` | string |  |
| `preflight` | string |  |
| `verbose` | boolean |  |

### `update_design`

Replace a design's code as a new revision (history keeps every version). To change one feature, a helper or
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
For a briefed design, critique(project) the revision before asking for release.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `source` | string |  |
| `note` | string |  |
| `values` | object \| null |  |
| `expect_head` | integer \| null |  |
| `run` | boolean |  |
| `language` | string \| null |  |
| `feature` | string |  |
| `code` | string |  |
| `partial` | boolean |  |
| `preflight` | string |  |
| `verbose` | boolean |  |

### `edit_design`

Edit a design's code by naming what changes: one build, one revision. Send ops, not the file. This is the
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
or expects=, failing checks, and with look=True the six-view sheet; verbose=True adds the whole project.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `ops` | array | yes |
| `expect_head` | integer \| null |  |
| `note` | string |  |
| `run` | boolean |  |
| `partial` | boolean |  |
| `preflight` | string |  |
| `look` | boolean |  |
| `verbose` | boolean |  |
| `partial_ops` | boolean |  |
| `values` | object \| null |  |

### `build_candidates`

Build 2-6 versions of a risky design or step at the same time (one kernel worker each), verify and score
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
sheet: look.

| Argument | Type | Required |
|---|---|---|
| `candidates` | array | yes |
| `name` | string |  |
| `project` | string |  |
| `brief` | string |  |
| `targets` | object \| null |  |
| `product_class` | string |  |
| `keep` | string |  |
| `purpose` | string \| null |  |
| `plan` | string |  |
| `expect_head` | integer \| null |  |
| `sweep` | boolean |  |

### `refine_design`

Refine a design when you choose to: candidate refine changes, built and measured, that you pick from.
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
Measures are computed heuristics (form/refine/analyze.py); the checks and the proof sheet are the kernel's.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `action` | string |  |
| `names` | array \| null |  |
| `feature` | string |  |
| `style` | string |  |
| `wait` | number |  |
| `expect_head` | integer \| null |  |

### `get_design_source`

*Read-only.*

Get a design's source code: the code a revision was built from (built-in recipes return their recipe file).
Read it once; then change it with edit_design ops, which name features, and never send it back whole.
The head comes in canonical form, one method per feature: a FeatureDesign as it is, a plain Recipe lifted
(form: "features" when its build() split into feature methods, "skeleton" when it is one feature, "none"
with the reason when it stays as written), kernel-checked to be the same solid. features lists the ids
edit_design addresses; source_sha names this text. feature="holes" returns only that method (and the
parameters it reads). canonical=False, or a rev, returns the stored text. tree: per feature its place in the build order,
whether it is suppressed, and what it depends on (parameters it reads, features it names, helpers, members).

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `rev` | integer \| null |  |
| `feature` | string |  |
| `canonical` | boolean |  |

### `create_project`

Create a standard part from a built-in recipe (gridfinity_bin, pegboard, hose_adapter, coupon...; form_overview lists them).
Only for standard parts: design everything else yourself (design_guide, then create_design). values override recipe defaults (all start as 'assumed').
With run=True the solid, exports and checks are built (and sliced if a slicer is available and it is for printing).
purpose: "print" or "model" (just a 3D model); omitted: the person's default. process: see create_design.
The project changes by its parameters only; to change its shape, edit_design(ops=[{"op": "eject"}]) makes the
recipe the design's own code (verified to build the same solid).

| Argument | Type | Required |
|---|---|---|
| `name` | string | yes |
| `recipe` | string | yes |
| `brief` | string |  |
| `values` | object \| null |  |
| `run` | boolean |  |
| `purpose` | string \| null |  |
| `process` | string \| null |  |

### `get_project`

*Read-only.*

Get a project's state: current revision with its parameters and their provenance, output status
(current/stale/failed/missing), checks, fit model, next best actions, simulated slice, file paths, release gate
and bench link. output_files: the head revision's files in the design's outputs folder (STEP, STL, 3MF, one
pair per part, documents such as the parts list or cost), the paths to name in a reply. A design with many parameters lists the first 24 (those changed from their default or given a
source first); "parameters_more" names the get_result call that reads them all. full=true lists every one.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `full` | boolean |  |

### `verify`

Verify a design before you say it is done: one call. Waits up to wait_s for the head revision's exports,
checks and proof sheet (starting them when nothing has run), then returns done (true or false) and every open
item with what to do: a FAIL, checks that have not run, a proof row UNPROVEN or still being measured, a
skipped feature, a craft fallback, missing or stale exports, a check that timed out, a missing critique, and
what a complete product needs (completeness: parts that rest on each other with no joint, a fit sized to its
mating part with no clearance, a knob or handle with no grip).
While done is false, say each open item in your reply (or fix it) and do not call the design done.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `wait_s` | number |  |

### `preview_change`

*Read-only.*

Build a candidate change for real and report what it would touch, without saving anything:
changed features, interface dimensions, stability, fit yield, which outputs it would invalidate.
Invalid candidates come back as an error naming the feature, parameters and a fix.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `values` | object | yes |

### `commit_change`

Save a change as a new revision (history is never rewritten). Pass expect_head from get_project/preview_change
so a concurrent edit is refused instead of overwritten.
provenance: {param: {"source": "measured"|"specified"|"calibrated"|"assumed", "sigma": mm, "instrument": str, "note": str,
"tolerance": ±t | [lower, upper]}} (tolerance_stack uses a recorded tolerance before sigma). A parameter the
design does not have, or a key not listed here, is refused by name. Use "measured" only for numbers the user measured and gave you. With run=True outputs are regenerated.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `values` | object | yes |
| `note` | string |  |
| `expect_head` | integer \| null |  |
| `provenance` | object \| null |  |
| `run` | boolean |  |

### `run_pipeline`

Regenerate whatever is not current: solid -> exports -> checks -> slice. Exports: STEP, STL, OBJ and GLB,
plus a 3MF (each body with its colour and material) for a 3D model (purpose "model"); a design for printing
gets its 3MF from the slice. A design of several parts also gets a STEP and STL per part, named by part. The
head revision's files are copied to the design's outputs folder (earlier revisions' files move to
outputs/history/rNN/): output_files lists them with paths (get_project too). Cached outputs are reused unless
force=True. Returns when done or after wait_s; then poll get_job.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `force` | boolean |  |
| `wait_s` | number |  |

### `export_part`

Export one part of an assembly: its STEP and STL (as built, in the design's frame), in seconds, without
the whole design's pipeline. part: a part id, its label or its number (1 = first); empty: the list of parts
(with how many identical copies each has), nothing written. For a large assembly whose full export or checks
did not finish, or to hand over a single part. The paths are in the result; "delivered": the same files in the
design's outputs folder (outputs/parts/, the head's only), the paths to name in the reply.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `part` | string |  |
| `rev` | integer \| null |  |

### `get_job`

*Read-only.*

Get a job's status: a pipeline job started by run_pipeline/commit_change; waits up to wait_s for it to finish.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `job` | string | yes |
| `wait_s` | number |  |

### `render`

*Read-only.*

Render the part as an image. Look at the part. Returns a PNG rendered from the real kernel geometry, in the design's looks.
view: iso, iso_back, front, back, left, right, top, bottom, "sheet" (four views at once), or for a design with
several parts "assembled" (put together) and "exploded" (pulled apart along its explode offsets).
highlight: a feature id to pick out. values: render an uncommitted candidate (same as preview_change).
upto: a feature id: the head as it stood after that feature (the rollback bar; the features up to it load from
their checkpoints, nothing is saved).
colour: "appearance" (default) draws the colours as the viewport shows them: a part's own colour, then the
appearance() zones on their faces, then the design's colour, then the material's (set_appearance); a design
with none is coloured by feature. "features": one colour per feature, for telling features apart.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `view` | string |  |
| `highlight` | string \| null |  |
| `rev` | integer \| null |  |
| `values` | object \| null |  |
| `upto` | string |  |
| `colour` | string |  |

### `animate`

*Read-only.*

Animate a design. Make motion from real geometry. kind="turntable" spins the head revision. kind="morph" builds every in-between
design from from_rev (default: head) to to_rev or to_values, so you can show how a change transforms the part.
kind="motion" plays the mechanism (motion_study's default driver, loops solved) as an MP4 film (ffmpeg; frames
is the frame count). Returns the file path and a still, and the copy delivered to the design's outputs folder
(outputs/images/). fmt: gif or webp (turntable and morph).

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `kind` | string |  |
| `from_rev` | integer \| null |  |
| `to_rev` | integer \| null |  |
| `to_values` | object \| null |  |
| `frames` | integer |  |
| `fmt` | string |  |

### `compare_revisions`

*Read-only.*

Compare two revisions. What changed between two revisions: parameters, features, interfaces, stability, fit.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `a` | integer | yes |
| `b` | integer | yes |

### `geometry_diff`

Diff the geometry of two revisions. What changed in the solid between revision a and b (default the head): material added (b minus a) and removed
(a minus b), each with its volume in mm³, number of separate regions and bounding box, computed with booleans on
the B-rep. Also writes a picture (added green, removed red, the rest grey); look at it with the returned path.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `a` | integer | yes |
| `b` | integer \| null |  |

### `manufacturability`

Check a design for a manufacturing process. Every rule of the process measured on the exact solid, each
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
the overlay file the viewport draws (form-dfm-overlay/1) and, with view (iso, top, ...), a picture.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `process` | string |  |
| `options` | object \| null |  |
| `rev` | integer \| null |  |
| `view` | string |  |

### `apply_fix`

Fix a manufacturability finding and prove it. Takes a fix id or rule id from manufacturability (default the
first fix proposed): draft on the faces along the pull, internal corners raised to the tool radius, escape
holes from enclosed voids, a wall or hole set by a parameter. The edit is written into the design's source
as edit_design ops (a parameter and a feature, or set_param), built and checked without saving (the preview),
then saved as a new revision and checked again on the new head from a fresh measurement. Returns fixed (true
only when that second check passes the rule), the ops, the rows before and after, any other rule the change
made worse (a trade: not applied unless accept_trades), and before and after pictures. apply=false stops
after the preview. Pass the same options as manufacturability and expect_head.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `process` | string |  |
| `fix` | string |  |
| `options` | object \| null |  |
| `apply` | boolean |  |
| `accept_trades` | boolean |  |
| `expect_head` | integer \| null |  |

### `flat_pattern`

Lay a part flat for cutting and write the DXF and the flat blank as STEP. kind "flat" (a bent sheet-metal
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
says why). "auto" that falls back to a profile says why the part did not unfold (unfold_reasons).

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `kind` | string |  |
| `options` | object \| null |  |
| `kerf` | number |  |
| `rev` | integer \| null |  |
| `out` | string |  |

### `cut_file_check`

*Read-only.*

Check a DXF before a shop cuts it, or a design's own flat pattern or profile (written to DXF and read
back). process laser|waterjet|router. Layers are read by intent from their names (cut, bend, etch, ignore;
an unknown layer is taken as cut and listed). Rules, each with the fabricator page it came from (SendCutSend,
Protolabs) or marked unsourced: closed contours, duplicate and overlapping lines, crossing contours, tiny
segments, text not converted to outlines, cut geometry on one layer, units, the smallest hole or slot (per
process; laser 50 % of t), hole to edge, hole to bend line, inside corner radius (waterjet, router), part
size (router). options: t (thickness, mm; needed for the rules in multiples of t), units (mm|in, overrides
the file), material (router size limit). Returns rows, findings with places, and the layers it read.

| Argument | Type | Required |
|---|---|---|
| `path` | string |  |
| `project` | string |  |
| `process` | string |  |
| `options` | object \| null |  |

### `bend_order`

Find an order in which a press brake can form every bend of a sheet-metal part, with a stated tool model:
a V-die of 8 × t (Bystronic's rule, cited), an 88° groove, a gooseneck punch of stated dimensions sectioned to
the bend's length, the part air-bent and checked at 25, 50, 75 and 100 % of each bend against punch, ram,
die and bed, turned end for end when that helps. Returns the sequence (or that none exists with these
tools, or that the search budget ran out), each bend's collisions alone and after all others, the model with
its dimensions and evidence, and its limits (2D cross-section, no springback, hems need other tools).
options: punch gooseneck|straight, die_v (mm, more than zero), and the flat_pattern K-factor options (k,
method, material, forming, label, label_at); any other key or punch is refused.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `options` | object \| null |  |
| `rev` | integer \| null |  |

### `service_preflight`

*Read-only.*

Check a part's flat pattern or DXF against a cut service's dated rule tables before a person sends it:
material and thickness offered, part size per material and thickness, bending offered, bend angle, the
service's bend radius and K-factor, minimum flange, bend length, smallest hole, hole to edge, and the cut-file
rules. Each row is pass/fail/warn/not_checked with a mark (✅ ❌ ❓) and the page and date it was read; a table
read over 90 days ago says so. Nothing is uploaded and nothing is ordered. project or path (a DXF; give
thickness in mm). service: sendcutsend. material: al_5052_h32 or steel_mild. fetched=True: the tables the
person last fetched (service_specs).

| Argument | Type | Required |
|---|---|---|
| `project` | string |  |
| `path` | string |  |
| `service` | string |  |
| `material` | string |  |
| `thickness` | number \| null |  |
| `fetched` | boolean |  |

### `cam_plan`

Plan the CNC machining of a design on a 3-axis mill or router. Operations come from the part's shape:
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
simulates as a pass. A plan is not checked: cam_post writes the G-code and simulates it.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `tools` | array \| null |  |
| `material` | string |  |
| `options` | object \| null |  |
| `rev` | integer \| null |  |

### `cam_post`

Write the G-code of the design's CAM plan for a controller, read it back and simulate it from the file.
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
setup sheet in the design's outputs folder (outputs/cam/), the paths to name in the reply.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `machine` | string |  |
| `units` | string |  |
| `wcs` | string |  |
| `include` | boolean \| null |  |
| `options` | object \| null |  |
| `line_numbers` | boolean |  |

### `cam_simulate`

Simulate the design's posted CNC program again from its file and say where it stands. The stock is a
height field (cell: mm, default a quarter of the smallest tool radius, at most 0.25); the tool's real shape
is swept along the motion parsed from the G-code. Returns per setup: gouge (max mm, where, which
operation), leftover (volume, max, regions), collisions, removed volume and cycle time per operation, with
the machine limits used; the file the viewport draws (form-cam-view/1: toolpaths coloured by operation, the
stock with gouge and leftover marked); and status: current, or stale and why (the design, tools, options,
speeds table or post changed, or the file was edited). The summary's verdict is "fail" while material is
left beyond leftover_tolerance (patches of three cells or more), a feature no setup reaches remains (listed in
summary.unreached with summary.proposed_setups), or a move goes beyond machine.travel. Simulated, not proven
on a machine.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `cell` | number \| null |  |
| `force` | boolean |  |

### `add_text`

Put raised (or, with sunk, cut-in) lettering on a flat face of a Python design, as a real feature of its source:
a new revision whose build adds a stage text_N with Form Studio's bundled font. at: a point on the face and
normal: its outward normal, both in design millimetres (analyze_selection on a face returns them). height is the
cap height, depth how far the letters stand out or sink in. Returns the new head, the marks and printability
(stroke width against the nozzle, computed on the glyphs). Remove one with remove_text.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `text` | string | yes |
| `at` | array | yes |
| `normal` | array | yes |
| `height` | number |  |
| `depth` | number |  |
| `sunk` | boolean |  |
| `up` | array \| null |  |
| `expect_head` | integer \| null |  |

### `add_feature`

Add a feature to a Python design as a new revision, built in the kernel; returns the head, build_log, a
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
about; a face pick; or through 3 points), "datum_axis" (through 2 points; base + origin; edge_at; planes).

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `kind` | string | yes |
| `at` | array \| null |  |
| `normal` | array \| null |  |
| `size` | string |  |
| `hole` | string |  |
| `height` | number \| null |  |
| `outer_d` | number \| null |  |
| `hole_d` | number \| null |  |
| `hole_depth` | number \| null |  |
| `length` | number \| null |  |
| `thickness` | number \| null |  |
| `width` | number \| null |  |
| `lip` | number \| null |  |
| `lip_height` | number \| null |  |
| `up` | array \| null |  |
| `allow_strain` | number \| null |  |
| `expect_head` | integer \| null |  |
| `feature` | string |  |
| `code` | string |  |
| `label` | string |  |
| `role` | string |  |
| `after` | string |  |
| `partial` | boolean |  |
| `picks` | array \| null |  |
| `radius` | number \| null |  |
| `standard` | string |  |
| `fit` | string |  |
| `nominal` | number \| null |  |
| `d` | number \| null |  |
| `style` | string |  |
| `depth` | number \| null |  |
| `of` | string |  |
| `mode` | string |  |
| `count` | integer \| null |  |
| `pitch` | number \| null |  |
| `angle` | number \| null |  |
| `axis` |  |  |
| `origin` | array \| null |  |
| `preview` | boolean |  |
| `sketch` | object \| null |  |
| `axis_entity` | integer \| null |  |
| `options` | object \| null |  |
| `verbose` | boolean |  |

### `get_sketch`

*Read-only.*

Get the sketch of a feature made from one (extrude, cut, revolve): its plane, points, entities (line, circle,
arc) and constraints, solved by form.sketch2d: point positions, the profile, degrees of freedom left, and the
named dimensions with their values (each is a parameter "<feature>_<name>"). Change it with edit_sketch.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `feature` | string | yes |

### `edit_sketch`

Edit a feature's sketch with ops (or send the whole sketch), as one revision. Ops, in order:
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
is saved then. preview=True builds and reports. The checks run again on the saved revision.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `feature` | string | yes |
| `ops` | array \| null |  |
| `sketch` | object \| null |  |
| `expect_head` | integer \| null |  |
| `preview` | boolean |  |

### `place_part`

Place a part of an assembly (or the body of a one-body design, part="") as the stage's gizmo does, written
into the design's source as one revision. move: [dx, dy, dz] mm; rotate: {"axis": [x, y, z], "deg": d,
"about": [x, y, z]}; scale (the body only). Parts attached to it (attach=) ride along. joint: a value along the
part's own joint (mm for a slide, degrees for a hinge or cylindrical, within its travel): that pose becomes
its assembled position, the parts below it ride along, and the joint's range shifts the other way so its ends
stay where they were. Refused with the reason (a built-in building block, a placement written as an
expression, a value outside the travel). Undo: checkout_revision to the head before.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `part` | string |  |
| `move` | array \| null |  |
| `rotate` | object \| null |  |
| `scale` | number |  |
| `joint` | number \| null |  |
| `expect_head` | integer \| null |  |

### `redefine_feature`

Change a feature made by hand (add_feature) after it was made, as one revision: its choices and the
geometry it was picked on. change, by kind: extrude/cut end, to_at, offset, reverse, draft, end2, depth2,
thin...; revolve end, angle2, mid; fillet/chamfer/variable_fillet edges_at [[x, y, z], ...] (all its edges,
picked again); draft/move_face faces_at; hole standard clearance|tapped|iso286|plain, size (M2..M6), fit
(close|normal|loose, or H7 for iso286), nominal, d, style plain|counterbore|countersink, face_at (sizes from
the standard, with the source in each parameter's doc); sweep path_at (points on a chain of the part's
edges); loft section_faces {"1": [x, y, z]} (section 1 becomes that flat face; one past the last adds one);
mirror/split plane XY|XZ|YZ, plane_at (a flat face), plane_ref (a datum plane id); split keep; boolean op;
rib direction, flip. Picks are read on the solid as it stood before the feature. values: parameter values
changed with it. Refused with the reason when the kernel cannot build it; nothing is saved then.
preview=True builds and reports. Undo: checkout_revision to the head before.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `feature` | string | yes |
| `change` | object | yes |
| `values` | object \| null |  |
| `expect_head` | integer \| null |  |
| `preview` | boolean |  |

### `constrain_sketch`

Auto-constrain a sketch (a feature's, a sketch object, or a DXF profile at path, repaired first): adds
coincident, horizontal/vertical, concentric, tangent, parallel/perpendicular, equal, symmetric (about the
origin's axes) and fix constraints the geometry shows within tol (mm) and angle_tol (degrees), then dimensions
at round values until fully constrained. Each is kept only if the sketch solves and the degrees of freedom
drop. Returns dof before and after, what was added and why, and every point the solve moved (moved_beyond_tol
lists those beyond tol). save=True writes it to the feature as one revision (named dimensions become
parameters); otherwise nothing is saved.

| Argument | Type | Required |
|---|---|---|
| `project` | string |  |
| `feature` | string |  |
| `sketch` | object \| null |  |
| `path` | string |  |
| `tol` | number |  |
| `angle_tol` | number |  |
| `save` | boolean |  |
| `expect_head` | integer \| null |  |

### `repair_sketch`

Repair a sketch (a feature's, a sketch object, or a DXF profile at path): closes gaps up to tol (mm), removes
zero-length and duplicate edges, merges collinear segments (within angle_tol degrees) and reports
self-intersections. No point moves more than tol; every moved point is listed. Returns dof before and after
and whether the profile is closed. save=True writes it to the feature as one revision.

| Argument | Type | Required |
|---|---|---|
| `project` | string |  |
| `feature` | string |  |
| `sketch` | object \| null |  |
| `path` | string |  |
| `tol` | number |  |
| `angle_tol` | number |  |
| `save` | boolean |  |
| `expect_head` | integer \| null |  |

### `standard_part`

Standard parts to buy (screws, nuts, washers, inserts, bearings, dowels, collars, shafts, LM bushings, GT2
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
the tables (computed). "list", "fit", "remove" (part_id like "std_1").

| Argument | Type | Required |
|---|---|---|
| `action` | string |  |
| `query` | string |  |
| `spec` | object \| null |  |
| `project` | string |  |
| `at` | array \| null |  |
| `normal` | array \| null |  |
| `depth` | number \| null |  |
| `qty` | integer |  |
| `cut` | boolean |  |
| `snap` | boolean |  |
| `part_id` | string |  |
| `step` | boolean |  |
| `expect_head` | integer \| null |  |

### `bom`

The parts list a buyer orders from: purchased items grouped by standard designation (e.g. "ISO 4762
M5×12 A2-70") with quantity, material and mass (the maker's catalogue value, else the modelled volume on the
B-rep times the sourced density, else none), the made parts with their mass (mass_properties), and supplier
numbers. action="list": format json (default), csv or pdf (a page for the drawing set; returns the path).
Supplier numbers are taken only from the person or from a page at a link the person gave:
action="add_supplier" (designation, supplier, part_number, and url: the page the person linked, read with
fetch_link; or from_person=True when the person typed the number to you) or "remove_supplier"; never make
one up or look one up unasked. action="catalogue": the optional catalogue
service (Settings, off by default) - its state, and with query what would be sent and to whom; it searches
only with confirm=True after the person agreed. No provider ships, so the state says "no provider configured".

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `action` | string |  |
| `format` | string |  |
| `designation` | string |  |
| `supplier` | string |  |
| `part_number` | string |  |
| `url` | string |  |
| `note` | string |  |
| `query` | string |  |
| `confirm` | boolean |  |
| `from_person` | boolean |  |

### `board_import`

Bring a circuit board in and get what an enclosure for it must respect; you design the enclosure.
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
person sees looks out ("up", a side, or "none"); {"U4": {"kind": "led"}} marks a part the names do not.

| Argument | Type | Required |
|---|---|---|
| `file` | string | yes |
| `project` | string |  |
| `name` | string |  |
| `step` | string |  |
| `heights` | object \| null |  |
| `connectors` | object \| null |  |
| `faces` | object \| null |  |
| `starting_point` | boolean |  |
| `regenerate` | boolean |  |
| `use_kicad_step` | boolean \| null |  |
| `lid_screw` | number |  |
| `purpose` | string \| null |  |
| `expect_head` | integer \| null |  |

### `board_check`

*Read-only.*

Check a design's board and its enclosure. what="fit": the board as it is now against the head revision's
enclosure, whoever wrote it, measured on the solids put together by its assembly() (computed) and held to its
fit contract (FIT in the skeleton): board to wall gap, what holds the board (a standoff under each mounting
hole, pins, slots or a ledge), each connector's plug envelope swept out through its wall, every part the
person uses reached (an opening over it or a window in line with it; a button through a hole or a post within
reach), every part of known height against the enclosure, a screwdriver's way to each board screw.
"misfits" lists what fails with, when the board moved since the design's BOARD, which and by how much. what="board": KiCad's own DRC and ERC through the
person's kicad-cli (KiCad's report, read as it is; when KiCad is not installed this says so and gives the
install route, and nothing is run in its place), and the board's track width, spacing, drills, annular
rings, size and thickness against the published limits of fabs (jlcpcb, pcbway, oshpark; each limit quoted
with its page and the date it was read). what="all": both. No findings is not a manufacturability approval.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `what` | string |  |
| `fabs` | array \| null |  |
| `kicad` | boolean |  |

### `board_fab`

Fab files for a design's board through the person's KiCad (kicad-cli): kinds from gerbers, drill, pos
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
outputs folder (outputs/board/), the paths to name in the reply.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `kinds` | array \| null |  |
| `schematic` | string |  |
| `options` | object \| null |  |

### `board_schematic`

A KiCad schematic (.kicad_sch), read and written by Form Studio's own code. project: a design with a board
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
board that goes in an enclosure. Then board_place, board_route.

| Argument | Type | Required |
|---|---|---|
| `action` | string |  |
| `project` | string |  |
| `file` | string |  |
| `ops` | array \| null |  |
| `libraries` | array \| null |  |
| `query` | string |  |
| `out` | string |  |
| `size` | array \| null |  |
| `overwrite` | boolean |  |
| `kicad` | boolean |  |

### `board_place`

Place a board's parts against its enclosure (force-directed, then every constraint made exact). project: a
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
checked" against the lid. Tracks of nets whose parts moved are removed (they no longer reach) and counted.

| Argument | Type | Required |
|---|---|---|
| `project` | string |  |
| `file` | string |  |
| `out` | string |  |
| `fixed` | object \| null |  |
| `keepouts` | array \| null |  |
| `max_height` | number \| null |  |
| `rotate` | boolean |  |
| `only` | array \| null |  |
| `check_only` | boolean |  |
| `overwrite` | boolean |  |
| `gap` | number \| null |  |

### `board_route`

Route a KiCad board: real segments and vias written into the .kicad_pcb. project: a design's board (the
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
listed in "raised" with the fab's quoted rule.

| Argument | Type | Required |
|---|---|---|
| `project` | string |  |
| `file` | string |  |
| `out` | string |  |
| `engine` | string |  |
| `nets` | array \| null |  |
| `skip` | array \| null |  |
| `layers` | array \| null |  |
| `pitch` | number \| null |  |
| `strategy` | string |  |
| `algorithm` | string |  |
| `keep_existing` | boolean |  |
| `vias` | boolean |  |
| `smooth` | boolean |  |
| `passes` | integer |  |
| `time_limit` | number |  |
| `kicad` | boolean |  |
| `overwrite` | boolean |  |
| `net_classes` | object \| null |  |
| `fab` | string |  |
| `currents` | object \| null |  |

### `remove_feature`

Remove a feature as a new revision: a standard feature added with add_feature ("boss_1", "hook_1"), or any
feature of a FeatureDesign (its method goes; the features before it load from their checkpoints).
feature: the same as feature_id (the name the other feature tools use).

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `feature_id` | string |  |
| `expect_head` | integer \| null |  |
| `feature` | string |  |

### `compare_printers`

*Read-only.*

Slice the head revision's exported model for real on every printer set up in every installed slicer (the
selected printers first, up to limit; or only the printer ids given, from list_printers) and return each one's
simulated print time, filament grams and cost from the user's prices, with the fastest, least filament and
cheapest. A printer whose bed is too small is reported without slicing; a failed slice says why. Each slice is a
simulation, not a print. Slices are cached per model and presets.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `limit` | integer |  |
| `printers` | array \| null |  |

### `make_lighter`

*Read-only.*

Make it lighter: search changes that reduce mass while every check that passes now still passes. Tries the
design's wall, thickness and lightening-pocket parameters (never interface parameters; a candidate that moves an
interface dimension is dropped), building a ladder of values in the kernel, then takes the lightest few (builds)
through the real checks and slicer. Also slices lower infill and one wall fewer over the slicer's process. Returns
the baseline and candidates (id, changes and/or settings, computed mass_g, slicer slice_g, every check before and
after) and what was rejected and why. Nothing is committed: keep one with apply_lighter.
require: strength constraints a lighter design must still meet, e.g. ["fea.safety_factor >= 2"], read from the
design's static strength_study (study="<id>" when it has several): the study is solved on each geometry
candidate that kept its checks, and one that fails is rejected with its numbers. With a strength requirement
the print-setting candidates (less infill, fewer walls) are not offered: the study is of a solid part.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `builds` | integer |  |
| `require` | array \| null |  |
| `study` | string |  |

### `apply_lighter`

Keep a make_lighter candidate: changes (parameter values) are committed as a new revision; settings
({"infill": percent, "walls": count}) become this design's print settings over the slicer's process. Pass the
candidate's own changes and settings exactly. Then run_pipeline.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `changes` | object \| null |  |
| `settings` | object \| null |  |
| `expect_head` | integer \| null |  |

### `replace_part_guide`

*Read-only.*

Guide a replacement part from a photo. How to design a replacement for a broken part from the person's photo: find the scale from a reference
object in the photo and estimate sizes (assumed), ask_measurement for each fit-critical size (at most three),
then create_design with the measured values and strengthen where it broke. In Form Studio this flow starts from
Home › Replace a broken part.

### `turntable`

*Read-only.*

Render a turntable of the head revision from the kernel's mesh. fmt: webp or gif (one animated file), png (a
numbered PNG sequence, zipped), mp4 (H.264; needs ffmpeg installed, refused with the reason otherwise). Returns a
still and the file path, and the copy delivered to the design's outputs folder (outputs/images/).

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `fmt` | string |  |
| `frames` | integer |  |
| `elevation` | number |  |

### `remove_text`

Remove lettering added with add_text (mark_id like "text_1"; get_design_source shows the block). A new revision.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `mark_id` | string | yes |
| `expect_head` | integer \| null |  |

### `assembly_instructions`

Write assembly instructions. Assembly instructions as a PDF from the design's assembly declaration: a parts page with computed volumes, then
one page per part going on (in the declaration's parent order, at its explode offset, with arrows; after
assembly_sequence, in the computed order with each arrow along the proved insertion direction). Step text is
the part's note, or what the declaration says. Returns the PDF path, page images and the steps. A design without
an assembly() has none. "delivered": the PDF in the design's outputs folder (the head's only), the path to
name in the reply.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `rev` | integer \| null |  |

### `drawing`

Make the engineering drawing. A shop drawing made from the solid: views by OCCT hidden-line removal (first or third angle, a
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
sheets in the design's outputs folder (outputs/drawing/), the paths to name.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `sheet` | string \| null |  |
| `projection` | string \| null |  |
| `rev` | integer \| null |  |
| `spec` | object \| null |  |
| `prove` | boolean |  |
| `kind` | string |  |
| `dwg` | boolean |  |

### `export_pmi`

Export STEP AP242 with PMI. The solid as STEP AP242 with semantic PMI attached to its faces: every dimension of the drawing with its
tolerance (fits as limits), the datums and the geometric tolerances (each frame's datums in order, with their
M/L modifiers), written through OCCT's XCAF document. The file is read back and each annotation compared
with what was written (PASS/FAIL per row, on the same faces). omitted lists the drawing's sizes the file does
not carry (overall extents, hole pitches) and why; drawing_dimensions is how many the drawing has.
"delivered": the STEP in the design's outputs folder (the head's only), the path to name in the reply.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `rev` | integer \| null |  |

### `check_drawing`

Check a drawing against the part. One row per dimension on a person's drawing (PDF, DXF or image): expected value and
tolerance, the size measured on the B-rep, PASS, FAIL or UNSURE, a crop of the sheet where it is printed and a
render with the measured feature lit. A PDF text layer and DXF dimensions are read exactly; for an image or a
scan, read it with drawing_views and read_document(region=...) and pass rows=[{"text": "Ø8 H7", "box": [x0, y0, x1, y1] (page fractions from
the top left), "page": 1, "unsure": false}]. Mark a row unsure whenever you are not certain of a digit; never
guess. The verdict is computed here (ISO 286 classes, written limits, or the sheet's ISO 2768 class).
"document": the check as JSON and Markdown in the design's outputs folder (for the head).

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `source` | string | yes |
| `rows` | array \| null |  |
| `rev` | integer \| null |  |

### `drawing_to_cad`

Turn a 2D engineering drawing (multi-view, dimensioned; PDF with a text layer, DXF or SVG) into an editable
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
create=False returns the source without making a design.

| Argument | Type | Required |
|---|---|---|
| `source` | string | yes |
| `name` | string \| null |  |
| `create` | boolean |  |
| `page` | integer |  |

### `checkout_revision`

Make an earlier revision the head again (nothing is deleted). Outputs for it are reused if still cached.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `rev` | integer | yes |

### `set_print_setup`

Set the print setup. Print orientation (as_modelled, on_back, on_front, on_left, on_right, inverted, or a "down:x,y,z" id from
suggest_orientation), the acceptable total fit gap
window, and whether the pipeline slices automatically. The checks include an orientation comparison table.
design_only=True: the design is not sliced (checks, exports and release still work; the release says it was
not sliced). material: PLA, PETG, ABS, ASA, TPU, PA, PC, ... for the whole design ("" clears): the slice uses the
printer's filament preset for it and the checks add notes for that material. Ask the user before changing either.
purpose: "print" or "model" (just a 3D model, never sliced); process: for a model, how it will be made.
print_overrides: {infill (percent), walls (count), layer (mm)} over the slicer's process preset, written into
every slice and into the project open_in_slicer writes ({} clears; another key is refused). export_quality:
the STL's chord tolerance preset (draft, standard or fine). With 3D printing off only purpose="model" and
process are accepted.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `orientation` | string \| null |  |
| `fit_gap_min_mm` | number \| null |  |
| `fit_gap_max_mm` | number \| null |  |
| `auto_slice` | boolean \| null |  |
| `design_only` | boolean \| null |  |
| `material` | string \| null |  |
| `purpose` | string \| null |  |
| `process` | string \| null |  |
| `print_overrides` | object \| null |  |
| `export_quality` | string \| null |  |

### `explore_alternatives`

*Read-only.*

Build a small grid of real variants (1-2 parameters, up to 5 values each) and rank them.
axes: [{"key": "depth", "values": [78, 85, 92]}]. weights over objectives: material, stability, fit, footprint.
Nothing is saved; commit the one you choose.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `axes` | array | yes |
| `weights` | object \| null |  |

### `optimize`

*Read-only.*

Optimize a design. Goal seek: search parameter ranges for the best design that meets constraints. Every candidate is built by the kernel.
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
fea.safety_factor is the lower value (stated error applied); not an objective.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `vary` | array | yes |
| `objective` | object | yes |
| `constraints` | array \| null |  |
| `budget` | integer |  |
| `study` | string |  |

### `slice_test_piece`

Cut a thin ring through the fit interface of this revision and slice it, so a cheap test print can check the fit
before the whole part. A design that defines no test_piece gets a thin horizontal band of the part where its
section has the most outline for its area (slots, clips, holes). Returns its STL path and simulated time and
material; "delivered": the STL and G-code in the design's outputs folder.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |

### `record_physical_result`

Record what the USER observed or measured on the real part, after a real print or a real machining run.
Never call this with values the user did not report: every value here is kept with provenance "measured".
kind="fit": result is too_tight | good | too_loose for this revision.
kind="widths": measured pairs [{"nominal": mm, "measured": mm}] from a coupon (source="coupon") or this part
(source="part"); they calibrate this printer profile for every future design.
kind="machined": the posted CNC program was run on a machine; result is good | gouged | collision |
left_material | scrapped. It belongs to that program (its file hashes); until one is recorded the program
is labelled "simulated, not proven on a machine".
kind="test": a result against the test plan (test_plan lists the ids): test=<id> with the readings
values=[...] in the test's unit, or result="pass" | "fail" for a pass/fail test; instrument= what was used,
by= who measured. It is judged against the plan's limits, and the results report shows it.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `kind` | string | yes |
| `result` | string \| null |  |
| `widths` | array \| null |  |
| `source` | string |  |
| `note` | string |  |
| `test` | string \| null |  |
| `values` | array \| null |  |
| `instrument` | string |  |
| `by` | string |  |

### `request_release`

*Read-only.*

Check whether the head revision can be released and hand the decision to the user.
Agents cannot approve: approval happens in Form Studio, where the user reviews checks and acknowledges warnings.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `open_browser` | boolean |  |

### `verify_release`

*Read-only.*

Re-hash every file of a release against its manifest and say whether it still matches the head revision.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `release` | string | yes |

### `open_in`

Open a current output in the user's own software: what = step | stl | 3mf | gcode | folder.
app overrides studio.toml [apps] (e.g. "BambuStudio"); app="freecad" finds FreeCAD. Uses the system's open command;
nothing is uploaded.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `what` | string |  |
| `app` | string |  |

### `open_in_slicer`

Open the design in the user's slicer, sliced with settings chosen for this part on this printer: orientation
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
"delivered": the project 3MF(s) in the design's outputs folder (outputs/slicer/).

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `printer` | string |  |
| `open_app` | boolean |  |
| `copies` | integer |  |
| `settings` | object \| null |  |

### `open_bench`

Open the bench web page. The bench is the local web page where the user inspects the 3D model, compares revisions and approves releases.

| Argument | Type | Required |
|---|---|---|
| `project` | string \| null |  |
| `open_browser` | boolean |  |

### `brief_presets`

*Read-only.*

List brief presets. Intake guidance for common kinds of part (remote holder, desk accessory, organizer, bathroom mount, enclosure,
car accessory): the questions worth asking the person, environment defaults (temperature, humidity, UV, load), a
material to start from and the checks to plan for. Use it while gathering requirements; the defaults are
assumptions to confirm with the person, never measurements.

| Argument | Type | Required |
|---|---|---|
| `preset` | string |  |

### `import_reference`

Import an existing part (e.g. a Raspberry Pi 5 STEP from the manufacturer) into a project's references:
STEP, IGES, BREP, a mesh (STL, OBJ, 3MF, PLY, OFF, AMF, glTF/GLB, DAE, X3D, VRML, VTK) or a scan (XYZ, PTS, LAS,
E57: made a surface first); a zip imports every part in it. FORM copies it, measures it in the kernel (bounding box, volume: computed) and draws it in the 3D
view as a blueprint companion, in its own coordinates. A Python design can then read it with
self.reference("<name>") for clearance cuts. path: absolute local path. Re-importing a name replaces it.
units ("auto", "mm", "cm", "m", "in") or scale: what a mesh's numbers are; the mesh is kept in millimetres
(STEP states its own units). With "auto", a mesh whose size makes no sense in millimetres (0.08 across) is
imported as it is and units_check carries the warning and the one question to ask: ask it before designing
around the part, then import again with units.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `path` | string | yes |
| `name` | string \| null |  |
| `units` | string |  |
| `scale` | number |  |

### `compare_reconstructions`

*Read-only.*

Competing mesh-to-CAD results side by side, each run for real and measured against the mesh: "exact" (the
mesh's triangles as a solid), "surfaces" (planes, cylinders, cones, spheres, tori and patches), "features"
(the full parametric route) and "loose" (the full route at twice the tolerance). Each candidate gives the
two-sided Hausdorff distance, whether it is within `tolerance`, the share of the surface driven by Params, on
analytic faces and frozen, the volume against the mesh, the seconds, and its deviation map coloured against
the same tolerance (a PNG each, and a side-by-side sheet). `best` follows the stated rule. Makes no design:
reconstruct makes the one the person picks. project_or_file: an absolute mesh path, or a project id whose
imported mesh to use (reference: which one). Results are cached by the mesh, tolerance, routes and budget.

| Argument | Type | Required |
|---|---|---|
| `project_or_file` | string | yes |
| `reference` | string \| null |  |
| `tolerance` | number |  |
| `routes` | array \| null |  |
| `budget_s` | number |  |

### `reconstruct`

Turn a mesh or scan into a design, by the route its triage chooses (STL, OBJ, 3MF, PLY, OFF, AMF, glTF/GLB,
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
once per part: that makes unrelated designs. Values are computed from the mesh and every repair is listed.

| Argument | Type | Required |
|---|---|---|
| `project_or_file` | string |  |
| `tolerance` | number |  |
| `layer` | integer |  |
| `name` | string \| null |  |
| `reference` | string \| null |  |
| `files` | array \| null |  |
| `references` | array \| null |  |
| `route` | string |  |
| `scale` | number |  |
| `units` | string |  |

### `analyze_reference`

*Read-only.*

Read an imported mesh or scan like an engineer before modelling it again as clean CAD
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
the mesh as the design: plan features from this, write build123d with Params, then compare_to_reference.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `reference` | string | yes |
| `tolerance` | number |  |
| `levels` | object \| null |  |

### `analyze_assembly`

*Read-only.*

Analyze an assembly of meshes. How several imported meshes go together and move, measured in the positions they were given. references:
the mesh files (the part that stays still first, or name it in fixed). Returns mating surfaces (facing,
area, gap, where), clearances per pair, each part's travel against the fixed one along +/-X, Y, Z and about
the axes of round faces they share (free distance before touching, distance past bumps such as detents and
flexing arms, the obstacles met and where), the joints this implies (slide axis and range, hinge axis,
origin and range) and couplings between moving parts (a slide meshing with a part that turns: rack and gear
or cam with the ratio; a slide on a leaning face: a ramp with the lift per mm), plus a one-paragraph summary.
Rigid parts: it does not know springs or gravity; say so. near (mm): gaps up to this count as mating.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `references` | array | yes |
| `fixed` | string \| null |  |
| `near` | number |  |

### `compare_to_reference`

*Read-only.*

Compare the design (or one part of its assembly) with an imported mesh, to iterate a remodel until it is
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
Evidence: computed on the design's tessellation against the mesh.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `reference` | string | yes |
| `part` | string \| null |  |
| `tolerance` | number |  |
| `rev` | integer \| null |  |
| `align` | string |  |

### `reference_residual`

*Read-only.*

List what remains of a remodel. What is left to build in a remodel: the volume difference between the design (or one part) and an imported
mesh as a named work list. missing: bodies the mesh has and the design lacks (add them); extra: bodies the
design has and the mesh lacks (cut them). Each body has its volume, centre, principal axis, size, shape
(cylinder with diameter and length along an axis, box, or body), where it is in words, and its angle and
radius about an axis, so bodies around a circle read as one polar pattern at equal angles. patterns groups
alike bodies (polar: count, pitch, radius, start angle; linear: pitch and direction; grid: pitches).
work_list: one line per feature to build, patterns first. residual_pct: missing plus extra volume as a share
of the mesh's volume, the number to drive down. axis: "x", "y", "z" (default) or a direction; center: a point
on it (default the mesh's centre of volume). voxel (mm): grid size (default about 1/240 of the part).
Build one item, run this again, keep the change only if residual_pct drops (design_guide topic
"reference_parts"). Evidence: computed (voxels; manifold3d's exact boolean for volumes when installed).

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `reference` | string | yes |
| `part` | string \| null |  |
| `rev` | integer \| null |  |
| `voxel` | number \| null |  |
| `axis` | string \| array \| null |  |
| `center` | array \| null |  |

### `fit_params`

Tune the design's declared Params so it lies closer to an imported mesh: bounded least squares over those
Params only (each inside its own min and max and at most max_change mm from its value), every evaluation a
real build. params: which (default every Param in mm, at most 8). The result is kept, as a new revision with
provenance "mesh", only if the mean distance drops and the largest does not grow; otherwise nothing changes
(kept: false), so it never makes the deviation worse. commit=false reports the fitted values without saving.
It cannot add a missing feature: use reference_residual for what is missing or extra, then this for sizes,
then compare_to_reference for the tolerance. budget_s (default 120, 1 to 3600): the whole fit's time; when
it is up the best values found so far are used (stopped says why it ended). Evidence: computed on the
design's tessellation.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `reference` | string | yes |
| `params` | array \| null |  |
| `part` | string \| null |  |
| `max_change` | number |  |
| `commit` | boolean |  |
| `expect_head` | integer \| null |  |
| `max_builds` | integer |  |
| `budget_s` | number |  |

### `freecad_macro`

*Read-only.*

Write a FreeCAD macro (.FCMacro) next to the current STEP export. Run it in FreeCAD to rebuild the part
from the STEP (hash-checked) with a spreadsheet of FORM's parameters and their provenance. Not for mesh designs.
"delivered": the macro in the design's outputs folder, beside the head's STEP.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |

### `freecad_partdesign`

The design as a native FreeCAD PartDesign feature tree (.FCStd) with editable history, built and checked in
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
.FCStd, its script and the saved states in the design's outputs folder (outputs/freecad/).

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `out` | string |  |
| `edit` | object \| null |  |
| `strict` | boolean |  |
| `states` | array \| null |  |

### `inspect_fcstd`

*Read-only.*

Check a FreeCAD PartDesign file (.FCStd) before you hand it over: any file, your own FreeCAD script's or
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
file you trust anyway.

| Argument | Type | Required |
|---|---|---|
| `path` | string | yes |
| `dimensions` | array \| null |  |
| `allow_python` | boolean |  |

### `fusion_script`

Export for Autodesk Fusion: a Python script (public adsk.core / adsk.fusion API only) that rebuilds the
design as a parametric timeline when run in Fusion (Utilities > Scripts and Add-Ins). A user parameter for
every design parameter (mm, deg or unitless) and sketches, extrudes, revolves, holes, fillets, chamfers,
linear and circular patterns and shells whose sizes are those parameters' names. It shares the FreeCAD
PartDesign export's feature analysis. A feature with no Fusion operation here is imported from its STEP file
inside the script and listed as "not native"; one that changes no solid is "not mapped"; nothing is dropped.
out: the folder to write the script folder in (default: the project's fusion folder). Fusion is not run
here: the result always says "script not run in Fusion: unverified". "delivered": the script folder in the
design's outputs folder (outputs/fusion/). Autodesk Fusion is Autodesk's trademark;
Form Studio is not endorsed by Autodesk.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `out` | string |  |

### `analyze`

*Read-only.*

Analyze the part as a map. An analysis map of the part, computed from the real geometry: a picture with its legend, and the statistics.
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
timeout the same call is refused for a while: force=True runs it anyway.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `map` | string |  |
| `view` | string |  |
| `rev` | integer \| null |  |
| `pull` | string |  |
| `min_draft` | number |  |
| `force` | boolean |  |

### `measure`

*Read-only.*

Measure distances and features of the part. Points are [x, y, z] in millimetres in the design frame.
from_point + to_point: straight-line distance with dX/dY/dZ, and how far each point is from the surface.
at: what is at that point: the nearest face (type, area, tilt to the bed), the nearest edge, and for a hole or
round boss the diameter: exact from the CAD solid, or "fitted" to mesh edges for a mesh design (with its residual).

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `from_point` | array \| null |  |
| `to_point` | array \| null |  |
| `at` | array \| null |  |
| `rev` | integer \| null |  |

### `mass_properties`

*Read-only.*

Mass, centre of mass, inertia tensor and principal axes, computed on the B-rep (OCCT), per part and for the
whole. Units: mm, g, g·mm² (also kg·m²); inertia is about the centre of mass in the design's axes, and about the
origin. A design that declares an assembly is reported assembled; pose={joint id: value} (degrees for a hinge,
mm for a slide) moves its joints; frame="as_built" gives the solids where the design builds them. Each part's
density comes from its material (set_appearance; the design's code may declare one per Part), with the
document it was read from; a part without a material has no mass (the volume centroid is given instead).
material= is a what-if for every part (or for `part`), nothing saved. library=True adds the full sourced
record of each material used (E, Poisson's ratio, yield, UTS, thermal, a printed filament's X-Y and Z values
and its Z knock-down; a value no source gives is listed as unsourced). Evidence class: computed (B-rep), or
computed (closed mesh) for a mesh design; a printed part is taken solid (100 % infill).

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `part` | string |  |
| `pose` | object \| null |  |
| `material` | string \| null |  |
| `frame` | string \| null |  |
| `rev` | integer \| null |  |
| `library` | boolean |  |

### `motion_study`

*Read-only.*

Play a mechanism over time and check it along the whole motion. drivers: [{"joint": id, "from": deg|mm,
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
computed (virtual work, quasi-static, gravity only). Stored by geometry key and inputs.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `drivers` | array \| null |  |
| `duration_s` | number |  |
| `frames` | integer |  |
| `hold` | object \| null |  |
| `traces` | array \| null |  |
| `clearance` | boolean |  |
| `torque` | boolean |  |
| `video` | boolean |  |
| `budget_s` | number |  |
| `assume_material` | string \| null |  |
| `gravity` | array \| null |  |
| `rev` | integer \| null |  |

### `robot_files`

*Read-only.*

Write robot files from the assembly: URDF, SRDF and MJCF (MuJoCo) with one link per part, joints from the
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
the head's only), the paths to name in the reply.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `collision` | string |  |
| `assume_material` | string \| null |  |
| `limits` | object \| null |  |
| `samples` | integer |  |
| `rev` | integer \| null |  |

### `assembly_sequence`

*Read-only.*

Compute an order the parts can go together in, and each part's insertion direction: by disassembly, taking
out one part at a time that can leave on a straight line (local freedom from the contact normals, then a
collision sweep until it is clear); the assembly order is the reverse. Threads unscrew along their Mate axis,
snaps deflect, press fits push. Smallest parts are tried first. The exploded view and assembly_instructions then
follow it (each part along its own free direction; the arrows are the proved directions). A set that cannot
come apart one at a time is reported, never ordered by guess. Evidence: computed (geometric feasibility); the
limits (no gravity, fixtures, tool access or flexible parts) come with every result.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `budget_s` | number |  |
| `rev` | integer \| null |  |

### `analyze_selection`

*Read-only.*

Analyse a selection on the CAD solid without saving it. items: up to 24 of
{"kind": "point" | "edge" | "face", "at": [x, y, z]} or {"kind": "region", "points": [[x, y, z], ...], "radius": mm}
in design millimetres with each part as printed (the frame measure uses). Per item: feature, face type, area,
normal and tilt to the bed, overhang, local wall thickness along the inward normal, gap in front, curvature radii,
height above the bed; an edge's length, radius and the angle its faces meet at; a region's painted area, overhang
share, features touched and thinnest sampled wall. Returns the numbers and `text`, the same in sentences.
Evidence class: computed.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `items` | array | yes |
| `rev` | integer \| null |  |

### `list_annotations`

*Read-only.*

List annotations. The selections the person named and kept on this design (annotations): name, note, the revision they were
made on, the picked items and their computed analysis, and `text` describing each. An annotation from an older
revision describes that revision; reanalyse it with analyze_selection(items=...) to see the head.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |

### `annotate`

Keep a selection on the head revision with a name and a note (for example a place you want the person to look
at, or one you changed). items as in analyze_selection. Shown as a pin in Form Studio's viewport and listed in
its Annotations panel.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `items` | array | yes |
| `name` | string |  |
| `note` | string |  |

### `set_appearance`

Set the colour and material of a design. Colour (#rrggbb) and material of the whole design (part="") or of one part (an assembly part id from
get_project / render). Filaments (a print design): PLA, PETG, ABS, ASA, TPU, PA (nylon), PC, PLA-CF, PETG-CF, PA-CF; Form Studio
adds their notes to the checks (heat, sunlight, warping, flexible, fibre-filled) and the slicer picks the matching filament.
Engineering materials (a model design: CNC, casting, rendering): AL-6061, AL-7075, STEEL, STAINLESS, BRASS, COPPER, TITANIUM,
STEEL-4140, OAK, OAK-WHITE, WALNUT, MAPLE, PINE, POM, PTFE, PEEK, PMMA, NYLON-PA6 ("aluminium 7075", "delrin" also work), with
their datasheet density (bd_materials' typical one where none is sourced) and look; mass_properties then gives mass, centre
of mass and inertia. The colour is drawn (render, the viewport, photos) and written into the 3MF. Where the design declares
appearance() zones, a part's colour covers its zones, and the zones lie over the whole design's colour;
stored in the project's material fields (parts.<id>.material). Leave an argument out to keep it; clear=True removes both.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `part` | string |  |
| `color` | string \| null |  |
| `material` | string \| null |  |
| `clear` | boolean |  |

### `suggest_orientation`

*Read-only.*

Rank the ways the part can lie on the plate: the six axis orientations plus every flat face on its convex hull.
Returns a picture of the top three as printed and, for each candidate, the numbers behind its score (support
volume, overhang area, plate contact, height, smallest layer cross-section through the structure features) and
each term's contribution. The score formula is in the result. It ranks computed geometry; it does not predict
print success. Apply one with set_print_setup(project, orientation=<id>). print_orient searches every direction
over support, time, strength, surface and tip-over and returns the Pareto front.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |

### `print_simulation`

*Read-only.*

Simulate the print layer by layer. Look at the sliced print as it would stand at the end of `layer` (1-based; default: finished). Returns a
picture drawn from the slicer's G-code toolpaths, coloured by line type, plus statistics: z, line types in
that layer, whether it has bridges or overhang walls, slicer time elapsed and remaining, and the list of
bridge and overhang layers. only: draw just these line types (e.g. ["Bridge", "Overhang wall"]).
plate: which plate (1-based) when the design was sliced on several (plate_plan). Needs a current slice
(run_pipeline). This is a simulation of the slice, not a print: say so.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `layer` | integer \| null |  |
| `only` | array \| null |  |
| `plate` | integer \| null |  |

### `estimate_cost`

*Read-only.*

Estimate the cost. Without `process`: the print cost of the current slice as before (filament, electricity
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
source.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `price_per_kg` | number \| null |  |
| `kwh_price` | number \| null |  |
| `watts` | number \| null |  |
| `machine_rate_per_h` | number \| null |  |
| `copies` | integer |  |
| `process` | string |  |
| `quantities` | array \| null |  |
| `options` | object \| null |  |
| `shop` | string |  |
| `currency` | string |  |
| `rates` | object \| null |  |
| `full` | boolean |  |

### `cost_compare`

*Read-only.*

Compare cost per part against quantity across processes. Default: every printing technology, CNC and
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
check plus support removal by the measured overhang.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `processes` | array \| null |  |
| `quantities` | array \| null |  |
| `options` | object \| null |  |
| `shop` | string |  |
| `currency` | string |  |
| `rates` | object \| null |  |
| `variants` | array \| null |  |
| `full` | boolean |  |

### `cost_rates`

Read or set the rates the cost models use. action "list": every rate as the shop resolves it (value,
unit, evidence sourced|specified|assumed|missing, source with URL, date and quote), the published value beside
the shop's own, the exchange rates and the sources. action "set": change a shop (created when new): label,
currency (ISO code), rates {id: value} (null forgets an override, so the published rate applies again),
fx {"USD": 1.1} (units of that currency per 1 EUR), part_prices {designation: price} for purchased parts,
activate=true makes it the shop costs use. action "delete": remove a shop. Set only numbers the person gave
you; they are recorded as specified. Never set a rate or a price they did not give.

| Argument | Type | Required |
|---|---|---|
| `action` | string |  |
| `shop` | string |  |
| `label` | string \| null |  |
| `currency` | string \| null |  |
| `rates` | object \| null |  |
| `fx` | object \| null |  |
| `part_prices` | object \| null |  |
| `activate` | boolean |  |

### `plate_plan`

*Read-only.*

Plan the plates. How the design's printed parts go onto plates: each part as it lies on its own (orientation, size, material),
the plates they are packed onto when the design does not fit one plate (or its parts differ in material), parts
too big for the plate (with their size against the bed and what would make them fit), and per plate the
slicer's time and filament when it has been sliced. Computed by FORM from bounding boxes, with the gap, the
brim's room and the bed's excluded zones; each plate is sliced on its own. Needs current checks (run_pipeline).
write_3mf=true also writes the plates (of `copies` of the design) as a 3MF in the form the design's slicer reads
as several plates (Bambu/Orca: one file; PrusaSlicer 2.9+: one file per 9 plates) under the project's folder:
export.files.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `write_3mf` | boolean |  |
| `copies` | integer |  |

### `set_part_print`

Set one part's print settings. Print settings for one printed part of a multi-part design (part ids from plate_plan): orientation (a named
one, a "down:x,y,z" id, or "auto" for the best-ranked way for that part alone), material (PLA, PETG, TPU, ...;
parts in different materials go on different plates, each sliced with its own filament), color ("#rrggbb"),
layer_mm (this part's layer height, 0.04 to 0.4 mm; 0 clears it: a part with its own layer height goes on its
own plate, sliced with it, and the plates 3MF carries it on the object). "" clears a setting. Checks and slice
go stale; the pipeline runs again.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `part` | string | yes |
| `orientation` | string \| null |  |
| `material` | string \| null |  |
| `color` | string \| null |  |
| `layer_mm` | number \| null |  |

### `pack_plate`

*Read-only.*

Pack copies on a plate. Do `copies` of this design fit on one plate? Bounding-box packing with a gap (default 6 mm) and 90° turns,
on the selected printer's bed. Returns the layout, the most copies this packer can place, and `plates`: the
copies on as many plates as they take (never off a plate). Computed by FORM; plate_plan(write_3mf=true,
copies=N) writes them as a 3MF and open_in_slicer(copies=N) slices every plate.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `copies` | integer |  |
| `spacing_mm` | number \| null |  |

### `render_photo`

Render a photo-real image. A realistic-looking render of the current revision's exported STL, made by Blender headless (if installed).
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
invented light and material, not a photo of a print: never present it as evidence of anything.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `preset` | string |  |
| `material` | string |  |
| `color` | string \| null |  |
| `fast` | boolean |  |
| `layer_lines` | boolean |  |
| `view` | string |  |
| `azimuth` | number \| null |  |
| `elevation` | number \| null |  |
| `zones` | boolean |  |

### `save_variant`

Save a named variant of the design ("Travel version", "Thick walls"): a complete set of parameter values kept
in the project next to the revisions. values are changes on top of the head (or of rev); leave them out to save
the head (or rev) as it is. The candidate is built before it is saved; saving a name again replaces it. Nothing
is committed: promote a variant in Form Studio or with `form variants promote`.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `name` | string | yes |
| `values` | object \| null |  |
| `rev` | integer \| null |  |
| `note` | string |  |

### `list_variants`

*Read-only.*

List variants. The head and every saved variant side by side: size and volume (computed), print time and grams (simulated,
only when the variant is a revision with a current slice), fit yield (modelled), checks, and each variant's
differences from the head.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |

### `share_card`

*Read-only.*

Make a share card image. A 1600 x 900 share image of the head revision: the part with dimension lines, its name, size and volume
(computed), print time and grams (simulated; only if the slice is current), checks, the revision and
"Designed with FORM". picture: "model" (kernel geometry) or "photo" (the newest current Blender render, an
illustration). The card states only what FORM knows; it is not evidence of a print. The card is delivered to
the design's outputs folder (outputs/images/).

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `picture` | string |  |

### `rename_project`

Change a project's display name (up to 80 characters). The project id stays the same, so links, files and
releases keep working. Returns the project's summary: id, name, recipe, head, revisions, updated, approved_rev.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `name` | string | yes |

### `duplicate_project`

Copy a project with its revisions, variants and built outputs under a new id (from the new name; default
"<old name> copy"). The copy is not approved: approvals and release folders belong to the original and are not
copied. Returns the new project's summary; use its id from then on.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `name` | string \| null |  |

### `delete_project`

Delete a project by moving its whole folder to the trash folder inside the projects folder
(<projects folder>/.trash/<id>-<UTC time>). Nothing is erased, and moving the folder back restores it, but the
project disappears from FORM. Ask the user first and only call this after they said yes to deleting this
project. Returns {ok, id, trash}: tell the user the trash path. Outside Form Studio's chat, a client with
its own forms (MCP elicitation) asks the person to confirm first; declined: {ok: false, refused}.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |

### `list_printers`

*Read-only.*

List printers. Every printer set up in every installed slicer (the user's own presets and the system printers they enabled),
with slicer, bed size and nozzle, plus the default printer. With `project`: which printer that design uses and
why (its own choice, the default, or the slicer's selection). With `printer` ("<kind>:<printer name>", the id from
this list): the filaments and processes that printer can use.

| Argument | Type | Required |
|---|---|---|
| `project` | string \| null |  |
| `printer` | string \| null |  |

### `choose_printer`

Use a printer for one design (`project`) or as the default for designs without their own choice
(`default=True`, written to studio.toml after a backup). `printer` is an id from list_printers ("bambu:Bambu Lab
A1 mini 0.4 nozzle"); "" with a project clears its choice. Filament and process default to what the slicer would
pick for that printer. Slicing and the bed-size and nozzle checks follow the choice; the slice goes stale.
Ask the user which printer before calling this.

| Argument | Type | Required |
|---|---|---|
| `printer` | string | yes |
| `project` | string \| null |  |
| `filament` | string |  |
| `process` | string |  |
| `default` | boolean |  |

### `ask_user`

*Read-only.*

Ask the person one question and wait for the answer. Use it only when the answer changes the design
and you cannot find it yourself: a measurement that sets a fit or a load, or an intent you cannot tell
apart (which device, which side opens). At most a few questions per task; ask them one at a time.
choices: up to 8 short options shown as buttons (multi_select lets the person pick several);
allow_text lets them type their own answer; why: one line on what the answer changes.
kind="confirm" shows an approval card (choices default to Yes / No) before an action the person
should agree to. Returns {answered, answer, choices, text} or, when nobody answered, {answered: false,
reason, note}: then continue with safe assumptions marked assumed. Outside Form Studio's chat the question
is shown in your client's own form when it supports one (MCP elicitation); otherwise nobody can answer
here and the result tells you to ask in your own interface.

| Argument | Type | Required |
|---|---|---|
| `question` | string | yes |
| `choices` | array \| null |  |
| `multi_select` | boolean |  |
| `allow_text` | boolean |  |
| `why` | string |  |
| `kind` | string |  |

### `ask_measurement`

Ask the person to measure one dimension of the design, and wait. Form Studio shows a measurement card:
the question, where to measure (where, e.g. "across the widest part of the phone, without the case"), the
precision that matters (tolerance_mm), a diagram ({"shape": "box"|"cylinder"|"hole"|"gap"|"thickness",
"axis": "x"|"y"|"z"|"d"}) and optionally a picture: image is an absolute path to a PNG or JPEG (a render, or
the person's photo) with mark = [x0, y0, x1, y1] (0..1) outlining where to measure. The person types the
number and says how they measured it (calipers, ruler, tape, or estimate). The answer becomes a new revision
of the design with provenance measured (calipers sigma 0.05 mm, ruler 0.5, tape 1.0) or, for an estimate,
assumed. One question at a time. Returns {answered, value, unit, method, source, rev}; when nobody answered,
{answered: false, reason, note}. Outside Form Studio's chat it is asked in your client's own form when it
supports one (value, calipers / ruler / datasheet, or skipped; a datasheet value is recorded as specified);
otherwise it tells you to ask in your own interface.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `param` | string | yes |
| `question` | string | yes |
| `where` | string |  |
| `unit` | string |  |
| `tolerance_mm` | number \| null |  |
| `diagram` | object \| null |  |
| `image` | string \| null |  |
| `mark` | array \| null |  |

### `propose_concepts`

Propose concepts. For a new idea: build 2-4 genuinely different concepts as real designs, so the person can pick one.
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
numbers: size, volume, mass_g with its material and how it is known.

| Argument | Type | Required |
|---|---|---|
| `name` | string | yes |
| `concepts` | array | yes |
| `brief` | string |  |
| `group` | string \| null |  |
| `run` | boolean |  |

### `pick_concept`

Pick a concept. The person picked a concept (in words; in the app they pick on the board). The picked project takes the
group's name, records the choice and becomes the conversation's design; the other concepts stay as its alternatives
(in its family, never separate designs) unless keep_others keeps them as designs of their own.
Then carry on with the rest of the request on the picked design (edit_design) in the same reply. Only call this
when the person said which one.

| Argument | Type | Required |
|---|---|---|
| `group` | string | yes |
| `project` | string | yes |
| `keep_others` | boolean |  |

### `dismiss_concepts`

Dismiss concepts. The person wants none of the concepts picked: close the group without a pick. keep="all" keeps every
concept as an ordinary design; keep="none" moves them all to the trash (recoverable). Only call this when
the person said so.

| Argument | Type | Required |
|---|---|---|
| `group` | string | yes |
| `keep` | string |  |

### `list_concepts`

*Read-only.*

List concepts. Open concept groups ({groups: [...]}, newest first), or one group's board with group=<id>.

| Argument | Type | Required |
|---|---|---|
| `group` | string |  |

### `suggest_replies`

*Read-only.*

Offer up to 3 short follow-up messages the person might send next (each under 80 characters, written
as the person would say it, e.g. "Make the walls 2 mm"). Form Studio's chat shows them as buttons under
your reply. Optional: the buttons never replace the answer. Write the whole answer first (what you made, the
key numbers, the files, what is open), then call this at most once, last, and write nothing after it.

| Argument | Type | Required |
|---|---|---|
| `options` | array | yes |

### `get_result`

*Read-only.*

Read the rest of a summarised result. A result over about 20,000 characters comes back as a summary with
result_id; every shortened list, text or object in it names the get_result call that reads it in full.
path: where in the result, keys and list indexes joined by dots ("steps.3", "report.rows.12.status"); empty:
the whole result. A long text or list is read a page at a time: offset (characters of a text, items of a
list) and limit; next_offset is where the next page starts. A poll that answers with what changed names its
full result the same way. Results are kept for this session (the last 64).

| Argument | Type | Required |
|---|---|---|
| `id` | string | yes |
| `path` | string |  |
| `offset` | integer |  |
| `limit` | integer |  |

### `load_tools`

*Read-only.*

Load a pack of tools. Only a core of the tools may be listed at first (the toolset); load a pack when the work needs it: pack is one name, several joined by commas, or "all". Tools the instructions name and the calls a route returns name their pack. Packs:
design: more design editing: parameters, recipes, sketches, features by hand, repairs, revisions, analysis (preview_change, commit_change, describe_recipe, create_project, design_rules, intent_edit, explain_design, repair_feature, build_candidates, refine_design, add_text, remove_text, get_sketch, edit_sketch, constrain_sketch, repair_sketch, redefine_feature, remove_feature, checkout_revision, compare_revisions, geometry_diff, analyze, analyze_selection, mass_properties, ask_measurement, calculate, list_annotations, annotate)
concepts: concepts, variants and searching the design space (propose_concepts, pick_concept, dismiss_concepts, list_concepts, list_starters, design_table, explore_alternatives, optimize, save_variant, list_variants)
mesh: meshes, scans, photos, documents and links to CAD (reconstruct, compare_reconstructions, import_reference, analyze_reference, analyze_assembly, compare_to_reference, reference_residual, fit_params, mesh_preflight, mesh_quality, scan_check, generate_mesh, mesh_generators, photo_profile, photos_to_cad, replace_part_guide, read_document, fetch_link, resolve_model_page)
strength: strength (FEA), studies, lighter parts, topology, lattices, inverse design (strength_study, get_strength_study, list_studies, run_study, get_study, inverse_design, get_inverse_design, topology_optimise, get_topology, apply_topology, lattice_properties, lattice_fill, make_lighter, apply_lighter, test_plan, results_report)
board: circuit boards and their enclosures (KiCad) (board_import, board_check, board_fab, board_schematic, board_place, board_route)
cam: manufacturing: CNC, sheet metal, cut services, cost (manufacturability, apply_fix, flat_pattern, cut_file_check, bend_order, service_preflight, service_specs, cam_plan, cam_post, cam_simulate, estimate_cost, cost_compare, cost_rates)
drawing: engineering drawings, tolerances, PMI, parts lists and bought parts (drawing, check_drawing, compare_drawing, drawing_views, drawing_to_cad, export_pmi, tolerance_stack, get_tolerance_stack, bom, standard_part, catalogue_parts)
print: 3D printing: printers, orientation, slicing, plates, print physics, physical results (set_print_setup, slice_test_piece, compare_printers, suggest_orientation, print_simulation, plate_plan, set_part_print, pack_plate, list_printers, choose_printer, open_in_slicer, print_orient, print_strength, print_warp, record_physical_result)
game: game assets and Blender subdivision modelling (game_asset, model_mesh)
texture: textures, photo renders, turntables, animations, appearance (texture, render_photo, turntable, animate, share_card, set_appearance)
assembly: assemblies and mechanisms: placing parts, motion, linkages, sequence, robot files (place_part, motion_study, linkage_synthesis, assembly_sequence, assembly_instructions, robot_files)
makers: ready-made generators: name tags, lithophanes, Gridfinity bins, threaded jars, gears (knobs, clips, hooks, stands and boxes are designed with create_design) (make_name_tag, make_lithophane, make_gridfinity, make_threaded_jar, make_spur_gears)
export: files for other software, projects and recipes in and out (open_in, freecad_macro, freecad_partdesign, inspect_fcstd, fusion_script, export_project, import_project, export_conversation, export_recipe, design_as_recipe, recipe_library, open_bench, export_part)
project: projects, knowledge, releases, setup and backups (project_knowledge, search_projects, rename_project, duplicate_project, delete_project, backup, brief_presets, request_release, verify_release, setup_status, install_software)

| Argument | Type | Required |
|---|---|---|
| `pack` | string | yes |
| `call` | string |  |
| `args` | object \| null |  |

### `list_starters`

*Read-only.*

List starter ideas. Ideas for what this person might design next, ranked from what they already design (the building blocks
and kinds of part in their projects, their printer and material, what they pinned or used):
{prompts: [{id, text, source, pinned}], briefs: [...]}. Offer them as suggestions when the person asks what to
make; they edit the list with `form starters`.

### `recipe_library`

*Read-only.*

Search the recipe library: built-in recipes and recipes the person installed ("mine"), to find a building
block to start a design from. section: builtin | mine. Recipes are internal building blocks: use one when it
fits, but do not offer the library to the person. Installing code is the person's decision and happens only
with `form recipes install`, after they review the source and its SHA-256.

| Argument | Type | Required |
|---|---|---|
| `q` | string |  |
| `section` | string |  |
| `tag` | string |  |

### `export_recipe`

Write an installed ("mine") recipe as one .formrecipe file: its code, meta.json (parameters, author, tags,
the code's SHA-256) and preview.png drawn from a real build at its defaults. Returns {file, bytes, sha256}.
Nothing is uploaded; the person shares the file however they like.

| Argument | Type | Required |
|---|---|---|
| `recipe` | string | yes |
| `path` | string \| null |  |

### `design_as_recipe`

Turn a design's current code into a recipe whose defaults are the design's values; ranges narrow a
parameter's range ({key: [min, max]}, never wider than the code's own). It is built once and compared with the
design (check.same_volume). Returns the code and its SHA-256 for the person to review; installing it is their
decision, in the app or with `form recipes derive <project> --install --sha256 <hex>`.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `title` | string |  |
| `summary` | string |  |
| `ranges` | object \| null |  |

### `export_project`

Write the project, its conversations and the code its revisions were built from to one .formstudio file
(default: <projects folder>/<project>.formstudio). Returns {file, bytes}. Nothing is uploaded.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `path` | string \| null |  |
| `conversations` | boolean |  |

### `import_project`

Import a .formstudio or .formproj archive (or a conversation .json) from an absolute path. The archive is
checked first; a project or conversation id that already exists gets a new one. Returns the new ids.

| Argument | Type | Required |
|---|---|---|
| `path` | string | yes |

### `export_conversation`

*Read-only.*

Export a conversation. A saved conversation as Markdown (format="md", to read or share) or JSON (format="json", to import again).

| Argument | Type | Required |
|---|---|---|
| `conversation` | string | yes |
| `format` | string |  |

### `model_mesh`

Model a subdivision cage in Blender with declarative ops (never code), e.g.
[{"op":"cage_new","primitive":"cube","size":[40,30,20]}, {"op":"name_region","name":"top",
"faces":{"normal":[0,0,1],"within_deg":10}}, {"op":"extrude_region","faces":{"region":"top"},"offset":8}].
Ops: cage_new, extrude_region, loop_cut, move, crease, name_region, mirror, geonodes_array,
geonodes_scatter, sculpt_ops, remesh, and the detail vocabulary bevel, support_loops, inset, panel_line,
trim_strip, solidify, bridge, kit_place (original parametric parts: bolts, rivets, vents, hinges, straps,
buckles, grips, pommels, greebles; a refused call lists them). Any op but cage_new may say high_only: true
(last in the list): it details only the bake source, returned as the cage's `high`, never the LODs.
Each op streams a level-2 preview to the app. Returns the cage (points, quads, creases, named regions) as
design source for update_design; the project is not changed.
Needs Blender 4.2+. Blender is not network-isolated by the OS.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `ops` | array | yes |
| `expect_head` | integer | yes |

### `game_asset`

Make a design a game asset: LOD0-LOD3 at triangle budgets (from subdivision cage levels first; decimated
LODs are automatic retopology), UVs (region seams or Smart UV, packed), materials from the design's zones,
Cycles-baked base colour, normal, ORM and AO maps (texture_px 1024|2048|4096; bake fast|quality), convex-hull
collision per part (collision="coacd" when CoACD is installed), pivot and scale.
preset: gltf | godot (GLB, metres, +Y up) | unity (FBX metres) | unreal (FBX cm, Z up; collision hulls
UCX_<asset>_LOD0_NN, named after the LOD0 render mesh as Unreal pairs them). Left out: gltf for a build; an
export lists the asset built last (another preset named is built for that engine).
formats: extra fbx/usd. action: build | validate (re-check the GLB) | export (list every file).
budgets: four triangle ceilings, LOD0 first (default 12000, 6000, 2500, 800).
materials: {region or zone name | "default": {material, tint "#rrggbb", grain_mm, wear 0..1, roughness,
emission}}; material is one of wood, bare_metal, brushed_metal, painted_metal, leather, plastic, rubber, stone,
fabric, emissive (each with a baked height pattern; edge wear, cavity dirt and roughness breakup from the high
poly's curvature, AO and thickness). The older {finish, color, pattern} form is still read. Left out, the
design's own materials() method is used (a literal dict in its source, read without running it).
Reads the project, never changes it. Every check is computed from the written GLB. Needs Blender 4.2+.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `action` | string |  |
| `preset` | string \| null |  |
| `budgets` | array \| null |  |
| `texture_px` | integer |  |
| `bake` | string |  |
| `pivot` | string |  |
| `uv` | string |  |
| `collision` | string |  |
| `retopo` | string |  |
| `formats` | array \| null |  |
| `materials` | object \| null |  |

### `list_studies`

*Read-only.*

List every study, route and document of a design with its state: the Bench. group: study (Review), route
or document (Make). Each entry: id, label, state (never, current, stale, failed, running, unavailable, n/a),
rev (the revision its result describes; a stale entry names the revision its newest result was computed for),
headline with evidence, needs, inputs, and by whom it runs (engine; agent: call `tool` yourself; person: only
they do it, in Form Studio). Reads only; nothing is run.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `group` | string \| null |  |

### `run_study`

Run one Bench entry for the head revision (ids from list_studies). A current entry comes back as it is
unless force=True. Waits up to wait_s, then returns a job to poll with get_job. An entry the agent must do
(critique) returns the tool to call; one only a person does (release) is never done here.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `id` | string | yes |
| `force` | boolean |  |
| `wait_s` | number |  |

### `get_study`

*Read-only.*

Read one Bench entry: its state, the revision it describes, its headline with evidence, its files and
stored numbers, and the log of its runs. A current entry is also kept as a document in the design's outputs
folder (its paths in "document").

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `id` | string | yes |

### `strength_study`

Run a strength study on the design: will it hold? Finite elements on the B-rep (quadratic tetrahedra),
refined until the answer stops changing, the discretisation error stated. kind: "static" (stress,
displacement, safety factor), "modal" (frequencies; no supports = free body), "buckling" (the load factor),
"thermal" (steady conduction) or "thermal_stress" (with any loads; reference_C: stress-free temperature).
Faces are points [x, y, z] in design mm, each part as printed. An unknown key, or two names of one value
("faces" and "at"), is refused and named.
fixtures: {"type": "fixed" | "roller" (slides in the face) | "pin" (turns about a bore's axis) | "hold"
("directions": [[x, y, z]] held, others free), "faces"}; {"type": "displacement", "faces", "vector": [ux,
uy, uz]} mm (null: free; result.reactions); {"type": "spring", "faces", "k_N_mm3", "k_tangent_N_mm3"} or
"stiffness_N_mm", "stiffness_tangent_N_mm" for the whole face.
loads: {"type": "force", "faces", "vector": [Fx, Fy, Fz]} N spread over the faces (or "magnitude",
"direction"); {"type": "pressure", "faces", "value_MPa"}; {"type": "preload", "faces" (under the head),
"faces_b" (under the nut), "force_N"}; {"type": "gravity", "g": 1, "direction"}; {"type": "moment", "faces",
"vector": [Mx, My, Mz]} N mm, a torque or bending couple that adds no force; {"type": "remote_force", "faces",
"vector", "point": [x, y, z]} a force at a point off the part (lever, handle, arm); {"type": "bearing",
"faces": [the bore], "vector", "axis"?} a pin on a hole, cosine pressure on the loaded half.
thermal: {"type": "temperature", "faces", "value_C"}, {"type": "convection", "faces", "h_W_m2K",
"ambient_C"}, {"type": "heat", "faces", "value_W"}, {"type": "heat_flux", "faces", "value_W_m2"}; a face with
none is insulated; needs "k_W_mK" (and "cte_per_K" for thermal stress).
load_cases: [{"name", "loads"}] each solved alone (loads above are added to each); result.safety_factor is the
lowest, governing_case names it, load_cases lists each. Several saved studies as cases:
get_strength_study(study=["a", "b"]).
criterion: "auto" (von Mises against yield for a ductile material; largest principal against uts_MPa and
smallest against ucs_MPa for a brittle one: cast iron, glass, ceramics, resin prints, "brittle": true),
"von_mises" or "max_principal"; result.criterion gives both factors when both can be judged.
material: a library key ("AL-6061", "PLA": sourced values; PETG, ASA, TPU need "poisson" with its source) or
{"key", "name", "E_GPa" | "E_MPa", "poisson", "yield_MPa", "uts_MPa", "ucs_MPa", "brittle", "density_kg_m3",
"k_W_mK", "cte_per_K", "source"}, each finite and (but Poisson) above zero; left out: the design's material.
materials: {part id: material} for an assembly() of several parts; parts are bonded only where they touch
(result.bonding; no contact model: a part with a gap and no support is refused). Without E or Poisson's ratio
the study is refused; without a yield (or, brittle, tensile) strength there is no safety factor.
mesh: {"h0" mm, "levels_max", "dof_max", "budget_s", "tol_stress" 0.05, "tol_disp" 0.01, "singular_radius"}.
Saved in the project and run in the background: get_strength_study(project, study, wait_s). study="<id>"
alone runs it again; with fixtures, loads or thermal it replaces it; with other inputs only it changes those
and runs again. remove=True deletes it. Only project: the studies and their states. Evidence: simulated (FEA,
<kind>, converged to N %), or "not converged": no safety factor. Stress at singular zones (sharp inside
corners, a support's or load's edge) is left out and said. Linear elastic, small strain; a print is solved
solid and isotropic. Needs the optional strength engine. design_guide(topic="strength").

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `kind` | string |  |
| `fixtures` | array \| null |  |
| `loads` | array \| null |  |
| `material` | string \| object \| null |  |
| `materials` | object \| null |  |
| `modes` | integer \| null |  |
| `mesh` | object \| null |  |
| `name` | string |  |
| `study` | string |  |
| `run_now` | boolean |  |
| `force` | boolean |  |
| `remove` | boolean |  |
| `thermal` | array \| null |  |
| `reference_C` | number \| null |  |
| `load_cases` | array \| null |  |
| `criterion` | string |  |

### `get_strength_study`

*Read-only.*

Read a strength study: its state (never, running with progress, current, stale with the revision the
stored result describes, failed with why), and the result. Waits up to wait_s seconds for a running study.
The result gives the headline, the evidence class, the safety factor with its lower value under the stated
error and the source of the strength it is against, peak von Mises stress and where, largest displacement,
natural frequencies or the buckling load factor, the discretisation error, every singularity that was left
out (where, why, how the stress there grew with refinement), the balance of reactions and loads, the mesh, the
material's numbers with their sources and the assumptions. converged=false means the tolerance was not
reached: the numbers are reported with why, and no safety factor is given. full=True adds every refinement
level's record. field_file is the path of the field data for a viewer (per-vertex displacement, von Mises
stress and safety factor on the surface mesh; docs/STRENGTH.md); field=True returns it inline (large).
cancel=True stops a running study; nothing is stored for a cancelled run. study=["a", "b"] reads several
static studies as load cases of one: the lowest safety factor governs and is named (withheld, with why, when
one is not current or not converged). A study with load_cases gives result.load_cases and
result.governing_case; result.criterion gives the failure criterion used and both factors side by side;
result.reactions the force each support carries.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `study` | string \| array | yes |
| `wait_s` | number |  |
| `full` | boolean |  |
| `field` | boolean |  |
| `cancel` | boolean |  |

### `calculate`

Size a part from requirements with a standard's equations, and write it as a design. calculator: "snapfit"
(cantilever or annular snap joints by permissible strain; Bayer's snap-fit guide), "hinge" (living hinge:
elastic by strain, or moulded PP/PE from cited practice), "spring" (compression, extension, torsion; EN
13906-1/-2/-3, with a printed-spring mode), "fastener" (screw size from the load, preload, tightening torque,
thread stripping, or a boss with a heat-set insert; VDI 2230 Part 1 simplified), "gear" (involute spur and
helical pairs with profile shift, internal pairs, rack and pinion; contact ratio, backlash, Lewis bending),
"cam" (plate cam from a motion law; pressure angle, undercut), "fit" (an ISO 286 fit over a temperature span
from the materials' sourced expansion). No calculator: the list, with every input and its unit.
inputs: plain numbers and words in mm, N, N·mm, degrees, MPa, °C; materials are keys of the materials library
(mass_properties library=True lists them). The result is a sheet: values (each with unit, evidence = computed,
specified or assumed, its equation and its source), checks (PASS, WARN, FAIL with why), equations (text and
source), sources (title, url), caveats, and not_computed (what was left out because an input has no source,
and what to give). Nothing is assumed silently: a missing material value leaves its result out.
build=True writes the geometry as a new design with a parameter per sized dimension (name= names it); every
later revision runs the calculation again on its values. project= with at=[x, y, z] and normal=[x, y, z] puts
a snap hook or an insert boss on that face of an existing design instead. project= alone (no calculator):
the sheet of a design a calculator wrote, for its head revision. fea=True with build=True also defines a
strength study that checks a cantilever hook's deflection by finite elements (needs the strength engine).

| Argument | Type | Required |
|---|---|---|
| `calculator` | string |  |
| `inputs` | object \| null |  |
| `build` | boolean |  |
| `name` | string |  |
| `project` | string |  |
| `at` | array \| null |  |
| `normal` | array \| null |  |
| `expect_head` | integer \| null |  |
| `purpose` | string \| null |  |
| `fea` | boolean |  |

### `project_knowledge`

Read or add to a design's knowledge: notes, decisions, open questions and references kept with the design
across conversations, files attached to it and documents made from templates.
action: "read" (default; the overview: brief and requirements, decisions with their source line, including
the questions the person answered in conversations, open questions, notes, files by kind, documents with FMEA
coverage, the family), "add" (text, kind note|decision|question|reference, evidence, source), "answer"
(note_id, answer: closes an open question), "remove" (note_id), "attach" (file: a path the person gave),
"template" (template requirements|prd|fmea|review: a Markdown document filled from the brief, checks and
decisions), "doc" (doc: a document's slug, returns its text).
Evidence: "specified" needs a source someone can check ({"type": "person"|"document"|"link"|"standard"|
"conversation", "ref": ..., "quote": ...}); otherwise "assumed". Never "measured": only the person records
a measurement (ask with ask_measurement). Record a decision when the person settles something, with their
words as the quote, so the next conversation knows it.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `action` | string |  |
| `text` | string |  |
| `kind` | string |  |
| `evidence` | string |  |
| `source` | object \| null |  |
| `note_id` | string |  |
| `answer` | string |  |
| `template` | string |  |
| `file` | string |  |
| `doc` | string |  |

### `search_projects`

*Read-only.*

Search everything on this computer: designs by name and by what they are (a description written from the
brief, building block, features, size, colours and purpose: "red bracket", "case for a board"), their
features and parameters, knowledge notes, documents, attached files and conversations. Nothing is sent
anywhere. Returns ranked results, each with its group and the project it belongs to.

| Argument | Type | Required |
|---|---|---|
| `query` | string | yes |
| `limit` | integer |  |

### `make_name_tag`

Make a name tag or keychain: the text in real font outlines, raised (or engraved, sunk=1) on a rounded
plate that grows with it, with a keyring hole (ring=1). Presets: keychain, name_tag, engraved. Parameters:
cap_h, depth, sunk, plate_t, margin, corner_r, ring, ring_d, ring_wall.

| Argument | Type | Required |
|---|---|---|
| `text` | string | yes |
| `preset` | string |  |
| `values` | object \| null |  |
| `name` | string |  |
| `purpose` | string \| null |  |

### `make_lithophane`

Make a lithophane or relief from a picture the person gave (an absolute path; read locally, never sent):
thick where dark (lithophane) or high where bright (relief), on a frame. The picture becomes a grid of grey
levels (about 0.33 mm apart on a 100 mm panel); the surface is a mesh body, exact at every sample (STL and
3MF, no STEP). Presets: lithophane, relief. Parameters: width (the picture's), outer_w and outer_h (the whole
panel, frame included: the picture is cropped, centred, to fill the frame's inside), min_t, max_t, invert,
levels (1 = the picture's tones stretched to the full min_t..max_t range), gamma (1 = linear tone curve),
frame (width), frame_t (0 = flush with max_t). The result's derived values thinnest_built, thickest_built
and range_used are measured on the mesh's heights: report those, not the request.

| Argument | Type | Required |
|---|---|---|
| `image` | string | yes |
| `preset` | string |  |
| `values` | object \| null |  |
| `name` | string |  |
| `purpose` | string \| null |  |

### `make_gridfinity`

Make a Gridfinity bin, tray or baseplate from the built-in recipes. Presets: bin, tray, parts_tray,
baseplate. describe_recipe gridfinity_bin (or gridfinity_baseplate) lists the parameters.

| Argument | Type | Required |
|---|---|---|
| `preset` | string |  |
| `values` | object \| null |  |
| `name` | string |  |
| `purpose` | string \| null |  |

### `make_threaded_jar`

Make a threaded jar and its screw lid, side by side: a 45-degree printing thread at any pitch (iso=0) or
ISO metric (iso=1: ISO 68-1 profile, ISO 261 coarse pitch). Presets: printing, iso, spice. Parameters:
inner_d, height, wall, floor, iso, pitch, turns, clearance, lid_wall, lid_top.

| Argument | Type | Required |
|---|---|---|
| `preset` | string |  |
| `values` | object \| null |  |
| `name` | string |  |
| `purpose` | string \| null |  |

### `make_spur_gears`

Make a spur gear pair in mesh with the gear calculator (ISO 21771 geometry, Lewis bending; every revision
runs the calculation again). Presets: 1:2, 1:3, 1:1. values are the calculator's inputs: module, z1, z2,
face, bore1, bore2, backlash, pressure_angle, x1, x2, torque (calculate lists them).

| Argument | Type | Required |
|---|---|---|
| `preset` | string |  |
| `values` | object \| null |  |
| `name` | string |  |
| `purpose` | string \| null |  |

### `mesh_generators`

*Read-only.*

List the mesh generators (TRELLIS.2 on this computer; Meshy and Tripo on the person's own key; Hunyuan,
listed but not wired) with whether each is ready and what it needs. There is no default: when none is ready,
say so and point to Settings › Modules › Mesh generators; never set one up yourself.

### `generate_mesh`

Generate a mesh from words or a picture (an absolute path) with a generator the person set up, then rebuild
it as an editable design: split into parts at its concave creases and triaged, each part rebuilt (parametric
where it can be; an organic part keeps verified surfaces) with its deviation map, labelled "generated by
<provider>/<model>"; split lists each part's class, layer, editable share and distance. The mesh is a reference, never the design; its size is assumed (longest side
size_mm). Before a hosted run the person sees what is sent and to whom, and confirms; without their yes
nothing is sent ({ran: false}). Several minutes.

| Argument | Type | Required |
|---|---|---|
| `provider` | string | yes |
| `text` | string |  |
| `image` | string |  |
| `size_mm` | number |  |
| `tolerance` | number |  |
| `name` | string |  |

### `print_orient`

Find the print orientation over several objectives at once. Returns the Pareto front: the orientations no
other one beats on everything. Objectives: support volume (mm3) and support contact on the part (mm2), both
computed from the facets that overhang past the critical angle, with each support column going down to the
plate or to the part below; print time by a layer-time model; strength along the load; surface quality on
the faces marked cosmetic; and the tilt at which the part tips off its plate contact.
cosmetic: points on the faces that show, [[x, y, z], ...] in design millimetres (stair height and support
marks on them become objectives). study: a static strength study whose stress field gives the tension across
the layers in every orientation, against the material's Z strength from its datasheet (left out: the design's
one current static study); or load_direction=[x, y, z] when only the direction of the load is known. Without
either, strength is not an objective and the result says so.
The search is the six axis orientations, every flat face the part can lie on, and a geodesic grid over all
directions (level 2: 162, about 16 degrees apart; 1: 42; 3: 642), then a local refinement down to 1 degree.
The front is taken over the orientations in which the part stands on the plate on its own (a flat face on it,
the centre of mass over it); free=True also admits orientations that rest on supports.
The front is ranked by weights you can change (weights={"support_mm3": 0.4, "time_s": 0.1, ...}); the ranking
is a convention, the front is not. Each row says how every number is known: computed, modelled, simulated.
Print time is uncalibrated unless a real slice exists: calibrate=True slices the current orientation once
(supports on) and scales the model by it, stating the factor; "auto" uses such a slice only if it is already
there. verify=N slices the N best-ranked candidates with the real slicer and reports the model's error in time
and in support filament per candidate (a slice each: about a minute).
Nothing is written to the print setup by a search. The person picks: pick="<id>" writes that orientation to
the design's print setup (ask before picking for them). A call with only the project repeats the last
search's inputs. critical_deg: the steepest overhang printed without support, from vertical (default: the
slicer preset's threshold, else 45). Not a print-success prediction: slice the pick to confirm.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `cosmetic` | array \| null |  |
| `study` | string |  |
| `load_direction` | array \| null |  |
| `weights` | object \| null |  |
| `level` | integer |  |
| `calibrate` | boolean \| string |  |
| `verify` | integer |  |
| `critical_deg` | number \| null |  |
| `pick` | string |  |
| `top` | integer |  |
| `free` | boolean |  |

### `print_strength`

Strength of the part as printed, layer by layer. A static strength study with a layered (transversely
isotropic) material, stiff and strong in the layers, weaker across them, turned to the print orientation. Gives the safety factor
in the weak direction (tension across the layers against the datasheet's Z strength, with its own stated
discretisation error), the in-plane one (von Mises against the X-Y strength), the lower of the two as the
verdict, and how they change with the orientation: the same mesh and loads solved for each other build
direction.
study: an existing static strength study whose supports, loads and material are reused (strength_study defines
them; material and mesh given with study= replace its own for this layered study, never dropped); or give
fixtures, loads and material as for strength_study (the same keys, refused when unknown). material or mesh
without study= or fixtures and loads is refused. orientation: "setup" (the design's print
setup; the result goes stale when the setup changes) or an orientation id (as_modelled, on_back, ..., or a
"down:x,y,z" id from print_orient). sweep: "auto" (the six axis orientations), a list of up to eight ids, or
[] for none.
The material: in-plane modulus and strength and the Z modulus and strength are the filament datasheet's
(X-Y and Z specimens, each with its document). Poisson's ratio is in no filament datasheet: a value measured
on printed specimens of the same polymer is used where a paper gives one (PLA, ABS, PC), and named; otherwise
give it (material={"key": "PETG", "poisson": 0.38, "source": "..."}). Two constants no source has are assumed by a
stated rule unless you give them in assume: {"poisson_z": ..., "G_z_MPa": ..., "E_z_GPa": ..., "uts_z_MPa":
..., "uts_xy_MPa": ..., "shear_strength_MPa": ..., "source": "..."}; every assumed value is listed in
result.layers.material.assumed, and a study with assumed values says so in its evidence. Without a Z strength
there is no safety factor in the weak direction. No arguments but project: the design's layered studies.
It runs in the background like any strength study: read it with get_strength_study(project, study, wait_s);
the layered part is result.layers. Infill, walls, raster direction and voids are not modelled: the part is a
homogeneous solid with the datasheet's 100 % infill values. Needs the optional strength engine.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `study` | string |  |
| `fixtures` | array \| null |  |
| `loads` | array \| null |  |
| `material` | string \| object \| null |  |
| `orientation` | string |  |
| `sweep` | array \| string |  |
| `assume` | object \| null |  |
| `mesh` | object \| null |  |
| `name` | string |  |
| `run_now` | boolean |  |
| `force` | boolean |  |

### `print_warp`

*Read-only.*

Warp risk of the part as printed: an indicator, never a predicted lift in millimetres. It is the layer-
shrinkage model of Wang, Xi and Jin (2007): every layer shortens by alpha x (Tg - chamber temperature) on the
stack below it, which bends a part of n layers over its longest span on the plate; the index is that model's
end lift over one layer height. Inputs, each with how it is known: the material's thermal expansion and glass
transition (sourced from a paper or a resin datasheet of the same polymer, named; or given with alpha_per_K,
tg_C and source), the chamber temperature (given, else assumed 25 C for an open printer), and from the
geometry in the print orientation the first-layer area, the longest span, the footprint's aspect ratio, the
height in layers and the sharp corners at its ends. The band (low, moderate, high) is a stated convention on
the index, raised by sharp corners and by a footprint that touches the plate on little of its extent.
Returns the index, the band and what raised it, every input, the footprint's corners (where it lifts first),
and the same index for the six axis orientations so they can be compared. orientation: default the design's
print setup. Without a sourced expansion coefficient or glass transition for the material the call is
refused, naming what to give. It does not know the plate, its temperature, the adhesive, a brim, infill or
drafts, and the model is not calibrated to any print.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `orientation` | string \| null |  |
| `material` | string \| null |  |
| `chamber_C` | number \| null |  |
| `alpha_per_K` | number \| null |  |
| `tg_C` | number \| null |  |
| `layer_height_mm` | number \| null |  |
| `source` | string |  |

### `inverse_design`

Inverse design: state what the part must do and get the variants that do it, each built by the kernel and
studied by the real solver. "Survive 250 N at this face with a safety factor of 3, as light as possible" is a
static strength_study on the design (the faces, the force, the material) plus
minimize=["mass_g"], require=["fea.safety_factor >= 3"]. Two or three objectives (minimize=["mass_g",
"fea.max_displacement_mm"]) give a Pareto front: variants among which one count only improves at the cost of
another.
vary: [{"key": "t", "min": 3, "max": 10}] (1-6 parameters; left out: the design's lengths that are not
interfaces, at most four, named in the result).
Metrics: mass_g (volume x the material's density, source stated), volume_cm3, width, depth, height,
overhang_mm2 and contact_mm2 (support the best orientation needs), min_wall_mm, derived.<key>, statics.<key>;
fea.safety_factor (the lower value: the stated error applied), fea.peak_von_mises_MPa,
fea.max_displacement_mm from the static study (study="<id>" when the design has several);
modal.frequency_Hz from a modal study (modal_study=); cost = mass x rates={"per_kg": x} (labelled assumed; no
price is made up); cost.per_part = the cost per part to make it, from the sourced rates (estimate_cost's
models on each candidate's volume and bounding box), costing={"process": "auto"|"fdm"|"sla"|"sls"|"mjf"|
"lpbf"|"cnc", "quantity": 1000, "shop": ""}, labelled as its rates are (sourced, specified, assumed).
budget: {"solves": 24, "seconds": 900, "evaluations": n}; the search stops at the first limit and says which.
The search is surrogate-assisted (Gaussian processes, NSGA-II, hypervolume infill), and the surrogate only
chooses what to evaluate: every reported point was built and, for a strength metric, solved. The front is
approximate and the result says so. It runs in the background: read it with get_inverse_design(project,
wait_s). Nothing in the design changes. Keep a point as a named variant with save_point=<index> (and name=,
run= for an older search); save_variant with a point's values does the same. No arguments but project: the
stored searches and the parameters that can be varied.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `minimize` | array \| null |  |
| `maximize` | array \| null |  |
| `require` | array \| null |  |
| `vary` | array \| null |  |
| `study` | string |  |
| `modal_study` | string |  |
| `budget` | object \| null |  |
| `rates` | object \| null |  |
| `costing` | object \| null |  |
| `run_now` | boolean |  |
| `save_point` | integer \| null |  |
| `name` | string |  |
| `run` | string |  |

### `get_inverse_design`

*Read-only.*

Read an inverse design search: running with its progress, or the stored result. Waits up to wait_s seconds
for a running search. The result gives the front (each variant's parameter values, its objectives and
requirements as measured, the evidence class of its study, and how to keep it), the design as it is for
comparison, what the other candidates were (dominated, missed a requirement and which, did not build, "close":
passing only at the central value of the safety factor), the budget used against its limits (strength solves,
builds, seconds, why it stopped) and the statement that the front is approximate. full=True returns every
evaluated point with all its metrics and the chart data: axes, one entry per point with its state (front,
feasible, misses, close, failed) and the hypervolume after each round. A search made on other design source
is stale. cancel=True stops a running search; nothing is stored for a cancelled one.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `run` | string |  |
| `wait_s` | number |  |
| `full` | boolean |  |
| `cancel` | boolean |  |

### `topology_optimise`

Topology optimisation written back as editable features. The loads, supports and material are the design's
static strength_study (study="<id>" when it has several). The layout is found by SIMP (density filter,
optimality criteria) on the study's mesh; the faces that carry supports and loads, and a rim, stay solid.
Then the density field is rebuilt as CAD: threshold, outlines, ribs measured, and one named feature per
lightening pocket cut along the pull direction, with the parameters topo_inset (every rib wider by twice
this), topo_fillet (pocket corner radius) and topo_web (a floor left under the pockets). The rebuilt design
is built by the kernel and its strength study is solved again with the refining solver; the result sets its
safety factor, displacement and mass beside the density field's own numbers and beside the part as it was.
Target, one of: volfrac (the fraction of the volume that stays, 0.08-0.95, default 0.5), mass_g (grams), or
safety_factor (the run is repeated at a higher fraction, up to `tries` times, until the rebuilt part's
studied safety factor, lower value, meets it; volfrac is then the first try).
mode "pockets" (default): a 2.5D layout along pull ("x", "y", "z" or a vector; left out: the part's thinnest
direction). mode "free": a 3D layout, which is not written as features: it is offered as a mesh body.
h: element size mm (default: the diagonal / 40, coarsened to at most 60,000 elements). rmin: smallest member
mm (default 2 h). keep / rim: millimetres kept solid at the loaded and supported faces / along the side
walls. max_iter (80), budget_s (240): the limits, stated in the result with the solves used.
Stiffness is what is optimised (minimum compliance, one load case); strength is checked afterwards on the
rebuilt part. When the features cannot be fitted, built or verified the result says why and offers the
smoothed dense region as a mesh body, labelled as one. It runs in the background: get_topology(project,
wait_s); nothing in the design changes until apply_topology. No arguments but project: the stored runs and
the settings. One solid only. Needs the optional strength engine (setup_status).

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `volfrac` | number \| null |  |
| `mass_g` | number \| null |  |
| `safety_factor` | number \| null |  |
| `study` | string |  |
| `mode` | string |  |
| `pull` | string \| array \| null |  |
| `h` | number \| null |  |
| `rmin` | number \| null |  |
| `keep` | number \| null |  |
| `rim` | number \| null |  |
| `max_iter` | integer \| null |  |
| `budget_s` | number \| null |  |
| `tries` | integer \| null |  |

### `get_topology`

*Read-only.*

Read a topology optimisation: running with its progress (iteration, compliance), or the stored result.
Waits up to wait_s seconds. The result gives the outcome ("features": rebuilt as pockets and verified;
"features, not verified"; "mesh body"), the reconstruction (the features and parameters, the built solid's
volume, the strength study of the rebuilt part with its evidence class and stated error, or why it failed),
the comparison (rebuilt CAD against the density result and against the solid part: safety factor,
compliance, displacement, mass, and whether the safety factors agree within the stated band), the density
result's own numbers with how they were read, the layout (pockets, ribs with widths), the settings and mesh
as used, the budget (seconds, solves, tries) and the resolution. frames=True adds the density field of every
iteration (a picture across the pull direction, and the density at the vertices of the part's surface), or
the newest picture while it runs; frames_file is its path. full=True adds every iteration's record and the
edit ops. A run on an older revision is stale. cancel=True stops a running optimisation; nothing is stored.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `run` | string |  |
| `wait_s` | number |  |
| `full` | boolean |  |
| `frames` | boolean |  |
| `cancel` | boolean |  |

### `apply_topology`

Keep a topology optimisation. Default: its lightening pockets become features of the design, as one
revision (each can be suppressed, deleted or reshaped; topo_inset, topo_fillet and topo_web are parameters).
as_new="<name>": in a copy of the design instead, the original untouched. mesh_body=True: the smoothed dense
region is added to the design's references as an STL, labelled a mesh body; the design does not change.
run: an older run (default: the newest). A run made on another revision is refused: run it again. The
strength study is stale on the new revision until it is run there.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `run` | string |  |
| `expect_head` | integer \| null |  |
| `as_new` | string |  |
| `mesh_body` | boolean |  |

### `tolerance_stack`

Tolerance stack-up of a gap. From dimensions the person gives, no design needed: rows=[{"name",
"nominal" (mm), "tol": ±t | [lower, upper] (deviations) | "+0/-0.12", or "plus" and "minus", "sign": +1 opens
the gap | -1 closes it, "dist": normal | uniform}], spec=[LSL, USL]: worst case, RSS, Monte Carlo (seeded),
Cpk, each row's share, whether the gap can go negative, and what keeps it in spec (centring with the nominal
change per row, or the tolerance to remove, row by row); written as report.md, stack.csv, histogram.png and
input.json (files), beside the design when project is given, else under the data folder. From a design:
the gap between two faces of an assembly. a, b: the faces, each {"at": [x, y, z]} (a
point on the face as built, the frame analyze_selection uses; add "part", or "frame": "assembled") or
{"face": model face index}. direction: the gap's direction (default: face A's outward normal). Form Studio
finds the loop itself: the chain of parts from A's part to B's through the declared mates that hold them
along the direction (seats: opposite faces; radial fits: a pin square to it, whose clearance is a float), each
part's link between the faces it is entered and left by, and d(link)/d(parameter) per part by finite
differences on the rebuilt CAD (so angles count). Tolerances, first that applies: tolerances= ({param: ±t |
[lower, upper] | {"lower", "upper"}}, or "part:param"), the drawing's ISO 286 fits, the parameter's provenance
tolerance, then its sigma (±3 sigma), the drawing's ISO 2768 class, the process (printed: printer calibration,
else FDM ±0.2 mm assumed), else ISO 2768-m assumed (a size outside the ISO 2768 table is refused: give it its
own); a tolerances= or dist= key that names no parameter, or a part not in the design, is refused before
anything is built, and one whose parameter does not move this gap is listed in tolerances_unused;
declared position and profile tolerances on faces of the loop are converted (±zone/2 along the gap). dist:
{param | "part:param" | "float:a/b": normal | uniform} (default normal at ±3 sigma = tolerance; assumed ones uniform). spec: [LSL, USL] of
the gap (default LSL 0, assumed). t_min, t_max (°C): the gap over a temperature span from each part's sourced
expansion (alpha={part: 1/K} for a part without one; never assumed). Returns the gap and its loop (closure),
contributors with evidence and rule, worst case, RSS, Monte Carlo (seeded) with histogram, Cpk and share out
of spec, the contribution chart (percent of variance), suggestions (what to tighten, cost hints labelled
assumed), thermal, and draw (the loop's faces and segments for the viewport). save=True keeps it with the
design (the Bench entry 'stack'); stack= alone runs a kept one for the head. After a timeout the identical
call is refused for a while with cheaper calls (fewer params, fewer samples); force=True runs it anyway.

| Argument | Type | Required |
|---|---|---|
| `project` | string |  |
| `a` | object \| null |  |
| `b` | object \| null |  |
| `direction` | array \| null |  |
| `tolerances` | object \| null |  |
| `dist` | object \| null |  |
| `spec` | array \| null |  |
| `t_min` | number \| null |  |
| `t_max` | number \| null |  |
| `alpha` | object \| null |  |
| `samples` | integer |  |
| `seed` | integer |  |
| `params` | array \| null |  |
| `exclude` | array \| null |  |
| `name` | string |  |
| `save` | boolean |  |
| `stack` | string |  |
| `force` | boolean |  |
| `rows` | array \| null |  |

### `get_tolerance_stack`

*Read-only.*

Read the tolerance stacks kept with a design. No stack: each with its state (current for the head,
stale with the revision it describes, never). stack=: its stored result (as tolerance_stack returns it).
Reads only.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `stack` | string |  |

### `lattice_properties`

*Read-only.*

What a lattice or TPMS cell is worth, before anything is built. kind: gyroid, schwarz_p, schwarz_d
(diamond), neovius (TPMS; form "sheet" = a wall about the surface, "network" = one channel system filled) or
bcc, fcc, octet, kelvin (struts). cell: its size in mm. One of density (relative, 0.02 to 0.8), wall (mm, a
sheet TPMS) or strut_d (mm). No kind: the list. Returns relative_density ("computed (unit cell)", with the
first-order strut formula or the thin-wall estimate from the published surface area beside it), features
(thinnest wall or strut, largest pore), stiffness and strength by Gibson-Ashby scaling, labelled "computed
(scaling law)" with the class of the cell, its basis and source (E in MPa when material= names one from the
library or gives E), and printability against process= (fdm, sla, sls, mjf, lpbf): thinnest feature against
the table's sourced limit and the nozzle, and for resin and powder whether a skin traps it and whether the
pores let it out. verify=True also solves one periodic cell by finite elements (a frame for struts, voxels
for a TPMS, which needs SciPy) and reports the estimate's difference from it. Saves nothing.

| Argument | Type | Required |
|---|---|---|
| `kind` | string |  |
| `cell` | number |  |
| `form` | string |  |
| `density` | number \| null |  |
| `wall` | number \| null |  |
| `strut_d` | number \| null |  |
| `node` | number |  |
| `skin` | number |  |
| `grading` | object \| null |  |
| `material` | string \| object \| null |  |
| `process` | string |  |
| `nozzle` | number \| null |  |
| `verify` | boolean |  |

### `lattice_fill`

Fill a design (or a box inside it) with a lattice or TPMS, leaving a skin: one feature in the design's
source, a new revision. kind, cell, form, density | wall | strut_d as lattice_properties. skin: the solid
wall left round the region, in mm (0: the lattice is open to the outside). region: {"min": [x, y, z], "max":
[x, y, z]} to fill only that box of the body. grading: {"mode": "distance", "from": "boundary" | {"point":
[...]} | {"plane": {"origin", "normal"}}, "over": mm, "density": [at the reference, far from it]} or {"mode":
"stress", "density": [where there is no stress, at the peak], "exponent": 1} with study= a current static
strength study of the body (its von Mises field, resampled to a grid kept in the source). output: "auto"
decides and says why: struts are exact B-rep cylinders and node spheres up to about 900 struts, a mesh body
above; a TPMS has no exact B-rep, so it is a faceted B-rep (planar triangles cut into the exact body) while
small and a mesh body when large; "brep" or "mesh" forces one. A mesh body is not written to STEP. Returns
the specification, plan (output and why), built (representation, relative density measured on the solid,
facet deviation, closed voids), the cell's properties and printability as lattice_properties. No kind: reads
the lattice the design carries. remove=True takes it out. Pass expect_head.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `kind` | string |  |
| `cell` | number \| null |  |
| `form` | string |  |
| `density` | number \| null |  |
| `wall` | number \| null |  |
| `strut_d` | number \| null |  |
| `skin` | number |  |
| `node` | number |  |
| `region` | object \| null |  |
| `grading` | object \| null |  |
| `study` | string |  |
| `output` | string |  |
| `resolution` | integer |  |
| `remove` | boolean |  |
| `expect_head` | integer \| null |  |
| `material` | string \| object \| null |  |
| `process` | string |  |
| `nozzle` | number \| null |  |
| `verify` | boolean |  |

### `linkage_synthesis`

Find a four-bar linkage from what it must do, check it and play it. mode "motion": three poses of the
coupler, poses=[{"at": [x, y], "angle": deg}, ...] ("deg" is accepted for "angle"; any other key is refused) (Burmester's three-position synthesis in dyad form; the
free choices are searched on a grid of `steps` per turn, links up to max_size times the poses' spread;
require_crank=True keeps only linkages whose crank turns fully). mode "function": three pairs of input and
output angles, pairs=[[phi, psi], ...] in degrees from the ground line, ground= its length (Freudenstein's
equation). Both are exact at the three positions. mode "path": a coupler point through targets=[[x, y], ...]
(4 to 60 points, in order; closed=True needs a crank that turns fully) by differential evolution and a
Nelder-Mead polish, deterministic for seed: an approximation, its RMS and largest error in mm are returned.
Units mm and degrees. Returns linkage (ground pivots, link lengths, coupler point), checks (Grashof and
class, transmission angle against 40 degrees, branch and order defects), verification (the linkage played
by Form Studio's motion solver through the targets: point and angle error, or distance to the path) and
alternatives. build=True writes it as a design: four bars with an assembly of three hinges and a loop,
played again on the real parts (motion_study). full=True adds the simulated path. No mode: the modes.

| Argument | Type | Required |
|---|---|---|
| `mode` | string |  |
| `poses` | array \| null |  |
| `pairs` | array \| null |  |
| `targets` | array \| null |  |
| `ground` | number |  |
| `closed` | boolean |  |
| `seed` | integer |  |
| `steps` | integer |  |
| `max_size` | number |  |
| `require_crank` | boolean |  |
| `alternatives` | integer |  |
| `build` | boolean |  |
| `name` | string |  |
| `purpose` | string |  |
| `full` | boolean |  |

### `photo_profile`

A flat part's outline from a photo with a reference object, as a dimensioned sketch in millimetres. photo:
the path of a picture the person gave (best taken square on, the part beside the reference on a plain
background). reference: {"kind": "card"} (default: a bank card, ISO/IEC 7810 ID-1, 85.60 x 53.98 mm; its
four corners give a homography, also seen at an angle, and the camera: so perspective in the table's plane is
removed), {"kind": "coin", "coin": "eur_1"} (eur_0.01 to eur_2, usd_0.01 to usd_0.25) or {"kind": "coin",
"diameter_mm": d}, {"kind": "scale", "points": [[x, y], [x, y]], "length_mm": L} (two pixel points a known
distance apart, such as two ruler marks), or {"kind": "length", "length_mm": L} (no object of known size:
the part's overall length, given or assumed, sets the scale; say which); add "at": [x, y] (pixels) to point
at the reference, and part_at=[x, y] to point at the part (default: the largest other object). The outline
is found at sub-pixel positions, simplified, and fitted with lines, arcs and circles within tolerance_mm
(default 1.5 pixels). Returns scale, dimensions (each with ± at k = 2, each "estimated from the photo"),
widths_mm (the width at stations along the part's long axis: its shape in numbers), sketch (form.sketch2d
data) and what the uncertainty leaves out. build=True writes a design: the profile extruded by
thickness_mm (else depth; assumed: a photo does not show it); its parameters are assumed, never measured.
thickness_mm: the part's thickness, given or assumed (say which). A thick part seen at an angle shows its side
wall in the outline, which makes it read wide (twice too large on a handle at 50 degrees); with the
thickness the wall is taken out through the camera (side_wall: the top rim moved back onto the face, the
vertical edges dropped, and per edge whether the wall was inside the outline or read as background).
Without it side_wall.note says how much the outline may be too large. A photo taken at an angle: square_on
says whether what should be round reads as an ellipse (see-through holes, the outline's round ends). With a
card the camera comes from the card. Otherwise see-through holes correct it on their own (rectified: the
camera turned square on where the round things come out round, top and bottom rims fitted apart); for round
ends say so with rectify="round_ends" (with thickness_mm), or give rectify={"circles": [[[x, y], ...],
...]} (five or more pixel points on each of two or more edges that are round on the part), {"circle": [[x,
y], ...]} or {"tilt_deg": t, "axis_deg": a}; "off" turns it off. When no turn makes them round the photo is
not corrected (never stretched into a larger part) and square_on.bounds gives the widths across the tilt as
a range: state it, or ask for a square-on photo or a measured width. Never build from an uncorrected oblique
photo without saying so: square_on.warning is in the caveats.

| Argument | Type | Required |
|---|---|---|
| `photo` | string | yes |
| `reference` | object \| null |  |
| `part_at` | array \| null |  |
| `tolerance_mm` | number \| null |  |
| `build` | boolean |  |
| `name` | string |  |
| `depth` | number |  |
| `purpose` | string |  |
| `full` | boolean |  |
| `rectify` | string \| object \| null |  |
| `thickness_mm` | number \| null |  |

### `photos_to_cad`

Several photos of one object (front, side, top) to an editable parametric design. photos: absolute paths
of pictures the person gave, each square on to one face, the object on a plain background. views: one per
photo, front | side (= right) | top | back | left | bottom (default: front, right, top in order, said to be
assumed). reference: the scale object, for every photo or a list per photo: {"kind": "card"} (default, a
bank card 85.60 x 53.98 mm), {"kind": "coin", "coin": "eur_1" | "diameter_mm": d}, {"kind": "scale",
"points": [[x, y], [x, y]], "length_mm": L} (ruler marks), or {"kind": "none"}: that photo's scale comes
from a view that has one, over the size both show. dimension: a length the person measured, {"axis": "x" |
"y" | "z", "mm": L, "tolerance_mm": t} (x across the front, y the depth, z the height): scales photos
without a reference, or gives a size no photo shows. Each photo is traced (photo_profile's silhouette,
holes, lines and arcs), the views are combined (sizes seen twice: weighted mean, conflicts reported) and
written as the drawing-to-CAD FeatureDesign: outlines extruded and intersected, quarter-round corners as
fillets, round openings as through holes; when one view is a circle and another shows the profile along
its axis, a turned part (steps revolved, bores on the axis). A round outline with no profile view is
approximated as a box and says so. not_applied lists every feature that is not on the built solid
(a fillet whose edge is missing after the intersection, an off-axis or cross hole on a turned part) with
the reason; the same words are in those parameters' notes. Then design_brief (every dimension "assumed") and create_design
(purpose "model"). Returns dimensions (value, sigma at k = 1 and U95, the views it came from; every one
assumed, never measured), the parameters with their sigma, unusable photos and why, and residual: per
photo the built design's silhouette against the photo's (IoU, mean / p95 / max contour distance in mm,
measured). status "ask": a size no photo shows; put the question to the person. create=False returns the
source without making a design.

| Argument | Type | Required |
|---|---|---|
| `photos` | array | yes |
| `views` | array \| null |  |
| `reference` | object \| array \| null |  |
| `dimension` | object \| null |  |
| `name` | string |  |
| `create` | boolean |  |
| `part_at` | array \| null |  |

### `catalogue_parts`

The parts catalogue: ISO fasteners and maker hardware modelled from the maker's drawing or datasheet
(NEMA 8-23 steppers, MISUMI 3030/4040 T-slot profiles, nuts and brackets, V-Slot 2020/2040, HIWIN MGN7-15
rails and blocks, LM bushings and rods, 6xx/68x bearings, GT2 pulleys and idlers, heat-set inserts, Raspberry
Pi 4/5/Zero 2 W, Pico, Arduino Uno/Nano, ESP32-DevKitC, USB-C breakout, SG90/MG996R servos, 4010/5015 fans,
Omron micro switches and B3F buttons, DC jacks), every dimension with its document and the date it was read
(specified) or marked assumed with why. Local tables; nothing is sent anywhere.
action: "categories"; "search" (query, category) -> items with spec; "describe" (spec) -> dimensions with
sources, mating cut, the parts-list row; "preview" (spec, project) -> a PNG of the part over its mating cut;
"place" (project, spec, at, optional normal, depth, qty) -> one action: snap, cut the mating holes or pocket,
record it in the parts list, check the fit (same as standard_part place); "attach_step" (project, file: a
McMaster-Carr or MISUMI STEP the person attached, name, vendor, url and part_number only as the person gave
them, from_person=True) -> a vendor part with its link and date; "vendor_list". Never invent a part number or
a price.

| Argument | Type | Required |
|---|---|---|
| `action` | string |  |
| `query` | string |  |
| `category` | string |  |
| `spec` | object \| null |  |
| `project` | string |  |
| `at` | array \| null |  |
| `normal` | array \| null |  |
| `depth` | number \| null |  |
| `qty` | integer |  |
| `file` | string |  |
| `name` | string |  |
| `vendor` | string |  |
| `url` | string |  |
| `part_number` | string |  |
| `from_person` | boolean |  |
| `expect_head` | integer \| null |  |

### `service_specs`

Read a cut service's published specs again (size per material and thickness, bending chart, K-factors),
only when the person asked for it. Without confirm: the pages it would request and nothing else (show them to
the person). With confirm=True: one plain GET per page, the rows read again, kept with today's date, and what
changed against the shipped table; service_preflight(fetched=True) then uses them. Nothing is uploaded and
nothing is ordered.

| Argument | Type | Required |
|---|---|---|
| `service` | string |  |
| `confirm` | boolean |  |

### `texture`

Put a displacement texture on a design or a mesh. kind: knurl, hex, leather, wood, carbon, brick, voronoi,
noise, cells, grain, weave, ribs or heightmap (image= a grayscale PNG/JPEG). depth: mm along the normal
(negative presses in); scale: mm (cell, pitch, ring or tile size). With project=: one feature in the
design's source (a mesh_texture() method and the parameters tex_depth, tex_scale), one new revision; the
STEP keeps the smooth body; the STL, OBJ, GLB and the stage carry the texture (a design's exports have no 3MF:
a release adds one, and out= writes one now); remove=True takes it out; pass expect_head; out= (.stl or .3mf)
also writes the textured export mesh, audited. With file= (STL, OBJ, PLY, 3MF): textured and written to out=.
A texture too fine for the triangle budget is refused with the scale that fits; a place where the texture
would cross itself is damped until it does not ("unfolded" says where); progress is reported as it goes.
On a design, features= ids that are not the design's features, masks that cover nothing, or a texture too fine
for the export's budget are refused before any revision is made. Projection is triplanar or solid noise (no UV seam); masks: features= (the design's feature ids), pick=
[[x, y, z]] (a bare mesh's regions under those points, split at creases), region=[[lo], [hi]], exclude=
[box, ...], skip_up_deg / skip_down_deg (leave faces near flat smooth), with edge_falloff mm at every border;
max_edge: the triangle edge (mm) the surface is split to (default a quarter of the scale).
A file result carries an audit computed on the triangles: closed, oriented, shells, self-intersections
(exact test), min angle; "printable" only when all hold. No kind: the catalogue.

| Argument | Type | Required |
|---|---|---|
| `project` | string |  |
| `file` | string |  |
| `kind` | string |  |
| `depth` | number |  |
| `scale` | number |  |
| `features` | array \| null |  |
| `pick` | array \| null |  |
| `projection` | string \| null |  |
| `axis` | array \| null |  |
| `center` | array \| null |  |
| `image` | string \| null |  |
| `region` | array \| null |  |
| `exclude` | array \| null |  |
| `skip_up_deg` | number \| null |  |
| `skip_down_deg` | number \| null |  |
| `edge_falloff` | number \| null |  |
| `symmetric` | boolean \| null |  |
| `max_edge` | number \| null |  |
| `out` | string |  |
| `remove` | boolean |  |
| `expect_head` | integer \| null |  |

### `mesh_quality`

*Read-only.*

Mesh a design's B-rep (project=) or a STEP file (step=) as a process-grade mesh: watertight, conforming
across faces, near-equilateral and sliver-free (isotropic remeshing with the B-rep's edges and corners
kept), at target_mm (0: 1/60 of the part's size) shortened where the surface curves so it stays within
chord_mm (adaptive). Returns the quality numbers (min angle, aspect, sliver share, edge length against the
target), watertight and shells, the deviation measured against the reference tessellation, and the kernel
tessellation's own numbers beside them; out= writes the mesh (.stl or .3mf). Saves nothing in the design.

| Argument | Type | Required |
|---|---|---|
| `project` | string |  |
| `step` | string |  |
| `target_mm` | number |  |
| `chord_mm` | number |  |
| `adaptive` | boolean |  |
| `out` | string |  |

### `scan_check`

Check a 3D scan (STL, PLY, OBJ, 3MF, point clouds) against what it should be. action:
"check" (project=, scan= the first time: attached by SHA-256) aligns it by principal axes and point-to-plane
ICP, maps its signed deviation (+ extra material, - missing) with the share within ±tolerance, the regions
beyond it and the scan's wall thickness; the Bench entry "Scan check" and the stage show it.
"fit" (scan= or project=, kind plane | sphere | cylinder, at=[x, y, z] on the surface, radius= to limit):
a least-squares fit with residuals and each parameter's standard uncertainty; returns an id.
"measure" (a=, b= fit ids, what distance | angle): with a Monte Carlo uncertainty.
"thickness" (scan=): wall thickness, no reference needed. "flatbed" (image=, reference= {"kind": "card"} or
{"kind": "scale", "points": [[x, y], [x, y]], "length_mm": L}, or dpi=): a flat part measured on a flatbed
scan, every dimension with its pixel uncertainty (UNCALIBRATED on dpi alone). "clean" (scan=, out=,
max_error_mm= to reduce within a measured bound, cap_planar= to close a flat open underside). "to_step"
(scan=): cleaned, then a design through the reconstruction route. Every number is MEASURED from the scan;
the scan's accuracy is ASSUMED (0.1 mm) unless accuracy_mm is given, and the answer says which.

| Argument | Type | Required |
|---|---|---|
| `action` | string |  |
| `project` | string |  |
| `scan` | string |  |
| `kind` | string |  |
| `at` | array \| null |  |
| `radius` | number \| null |  |
| `a` | string |  |
| `b` | string |  |
| `what` | string |  |
| `tolerance` | number |  |
| `accuracy_mm` | number \| null |  |
| `image` | string |  |
| `reference` | object \| null |  |
| `dpi` | number \| null |  |
| `out` | string |  |
| `max_error_mm` | number \| null |  |
| `cap_planar` | boolean |  |

### `test_plan`

The physical test plan of a design's head revision, from what it claims: one test per brief requirement,
per fit (ISO 286 holes and pairs, the fit window, assembly mates), per critical dimension (brief and
interface parameters, measured or specified values, the overall size) and per strength-study load. Each test:
id, what to measure, instrument (10:1 rule), limits and their source (the drawing's ISO 286 fit or ISO 2768
class where it states one, else ISO 2768-1 m), readings, and when it passes; a load test quotes the strength
study's converged displacement. Writes TEST_PLAN.pdf, TEST_PLAN.md and TEST_CHECKLIST.csv (copied to out_dir if given).
Results go in with record_physical_result(kind="test", test=<id>, values=[...] or result="pass"|"fail",
instrument=...), only for what the person measured. "delivered": the same files in the design's outputs
folder (the head's only), the paths to name in the reply.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `out_dir` | string \| null |  |

### `results_report`

The results report of a design's head revision: the design with its revision and hashes, every check and
study with its evidence class and stated error, the physical results recorded against the test plan, open
items and a verdict. PASS only when every required test is measured within limits and nothing is open;
anything unchecked is NOT A PASS; a measured failure is FAIL. Writes RESULTS_REPORT.pdf and .md (copied to
out_dir if given). Report the verdict as it is. "delivered": the same files in the design's outputs folder
(the head's only), the paths to name in the reply.

| Argument | Type | Required |
|---|---|---|
| `project` | string | yes |
| `out_dir` | string \| null |  |

### `backup`

Backups of every design and conversation, and Recently deleted. action:
status (settings, last run, backups in the folder, the bin); run (back up now to the folder and, if set, push
to the person's own Git repository; then verify and prune); list; verify (file: a backup name, default the
newest; every file against its SHA-256); restore (file, optional projects=[ids]; an existing design is skipped
unless replace=True, which moves it to Recently deleted first); deleted (the bin, 30 days, with which backup
holds each); undelete (entry from deleted). Restore and undelete only when the person asks. Destinations are
set by the person in Settings › Backups; this tool never creates a repository or changes where backups go.

| Argument | Type | Required |
|---|---|---|
| `action` | string |  |
| `file` | string \| null |  |
| `projects` | array \| null |  |
| `replace` | boolean |  |
| `entry` | string \| null |  |

## Prompts

### `design_part(goal)`

A guided session: measure first, look at renders, preview before commit, hand the release to the user.
