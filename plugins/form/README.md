# Form Studio plugin for Claude Code

Skills that carry Form Studio's design and print-engineering practice, and the `form-mcp` server they use.

## Install

Form Studio itself must be installed first from a terminal (pip, uv or a source checkout), so that `form-mcp` is on your PATH (see the repository README). The downloaded app has no `form-mcp` on PATH: with the app only, the plugin's `form` server does not start. Add the app as the server instead (Settings › Agents & models › Use Form Studio from your app › Add, which runs it as `FORM -m form.mcp_server`) and use the plugin for its skills.

```
claude plugin marketplace add kaizensx/form-studio
claude plugin install form@form-studio
```

From a local checkout: `claude plugin marketplace add ./form-studio`, then the same install command.

If you already registered Form Studio with `form setup` (`claude mcp add form ...`), you have the server twice.
Keep one: remove the old registration with `claude mcp remove --scope user form`, or keep it and ignore the plugin's.

## Skills

| Skill | Use when |
|---|---|
| **Start** | |
| `intake` | something new: what it is, what to ask, what to look up, which route |
| `concept-generation` | a new idea: three or four structurally different concepts, then stop for the pick |
| `brief-to-contract` | requirements the kernel checks: assertions, the audit, the proof sheet |
| `staged-design` | a complex design: brief, plan, skeleton, one feature at a time, critique |
| **Write and change** | |
| `cad-core` | writing a design as code: the contract, the rules, worked examples |
| `parametric-design` | changing a design by value, words, picked feature, sketch or feature tree |
| `failure-recovery` | a build failed or a feature was skipped: the diagnosis and the retry ladder |
| `explore-variants` | comparing candidates, searching parameter ranges, a family of sizes |
| **Kinds of design** | |
| `industrial-design` | form and appearance: design language, proportion, radius hierarchy, materials |
| `surfacing-organic` | curved, styled or organic bodies: sections, lofts, shells |
| `grips-and-ergonomics` | handles, knobs and grip surfaces sized from the hand |
| `texture` | knurl, ribs, cells and surface texture, B-rep or mesh |
| `assemblies-and-mechanisms` | several parts, hinges, sliders, gears, motion, BOM and assembly order |
| `snap-fits-and-living-hinges` | snap hooks, clips and living hinges sized by strain |
| `hardware-integration` | screws, inserts, threads, magnets, bearings, bought components |
| `dimensioning-and-tolerances` | fits, screw holes, provenance, tolerance stacks, drawings |
| `modular-storage` | Gridfinity bins, drawer dividers and inserts |
| `remodel-from-mesh` | making an STL, OBJ, 3MF or STEP editable as clean CAD |
| `game-asset` | a model for a game engine: budgets, LODs, UVs, bakes |
| **Check** | |
| `self-verification` | before saying it is done: result, look, measure, prove, compare |
| `design-review` | reviewing a revision as designer, engineer and maker |
| `strength-studies` | will it hold: supports, loads, a sourced material, a result with its error |
| **Make** | |
| `sheet-metal-and-cnc` | CNC, sheet metal, flat cutting, moulding: rules, flat patterns, toolpaths, cost |
| `fdm-engineering` | printing: orientation, material, walls, overhangs, loads |
| `fit-calibration` | a printed fit: coupons, test pieces, the fit model |
| `verify-print` | before saying a part is ready to print |
| `print-feedback` | a real print came back: failed, tight, loose |
| `release` | handing a revision to the person for approval |

Any other agent (Codex, Gemini CLI, Cursor, OpenCode, …) can read the same files: `AGENTS.md` at the repository root points here.

These files are generated from `form/guidance` by `scripts/gen_skills.py`; edit them there. The `form-mcp` server
serves the same skills over MCP (the `io.modelcontextprotocol/skills` extension), and to any agent through one
tool: `design_guide(topic="index")` lists them with when to read each.
