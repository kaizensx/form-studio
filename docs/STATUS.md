# Status: every wave, every branch, what is open

One ledger page. The waves and the open items are written by hand when a merge lands; the branch table at the
foot is written by `python scripts/status.py` from git and must never be edited by hand. How work flows is
[WORKFLOW.md](WORKFLOW.md); the plan is [plans/2026-11-27-beyond-studio.md](plans/2026-11-27-beyond-studio.md);
what the window shows is direction I's table, [design/directions/i/IA.md](design/directions/i/IA.md) (*Built so far*).

Last read by hand: 2026-11-28, `dev` at `a5491779`, version `1.2.0-dev`. Latest releases: `v1.1.0` (stable, `main`),
`v1.1.0-preview.1`.

## Waves

States: **merged** (in `dev`, at the merge commit on `dev`'s first-parent line), **in progress** (a branch or
worktree with work not in `dev`), **not started**. A wave merged through an `integrate-*` branch names both.

| Wave | What | Branch | State |
|---|---|---|---|
| A | The Bench | `wave-a-bench` | merged at `73fcae99` on 2026-11-28 (with `direction-i`) |
| B | Modelling by hand (B1 to B3) | `wave-b-modelling`, `more-features`, `native-partdesign` | merged at `73fcae99`; more features at `c3416621`; PartDesign export at `1d8a21e4`, 2026-11-28 |
| C | Mass and materials | `wave-c-mass` | merged at `73fcae99` on 2026-11-28 |
| D, D2, D+ | Strength with a stated error; modal, buckling, thermal; the verdict | `wave-d-strength` | merged at `328f6beb` on 2026-11-28 (`integrate-2`) |
| E, E+ | Manufacturability with fixes; seven processes, parting line, clamp | `wave-e-dfm` | merged at `328f6beb` on 2026-11-28 (`integrate-2`) |
| F, F+ | Drawings, GD&T, PMI; drawing check | `wave-f-drawings` | merged at `328f6beb` on 2026-11-28 (`integrate-2`) |
| G | Standard parts and a parts list | `wave-g-parts` | merged at `328f6beb` on 2026-11-28 (`integrate-2`) |
| H, H+ | Sheet metal; cut-file check, bend order | `wave-h-sheet` | merged at `328f6beb` on 2026-11-28 (`integrate-2`) |
| I, Y | Motion, robot files; assembly sequence | `wave-i-motion` | merged at `328f6beb` on 2026-11-28 (`integrate-2`) |
| J | CAM, 3-axis, with a stock simulation | `wave-j-cam` | merged at `328f6beb` on 2026-11-28 (`integrate-2`) |
| K | Board and enclosure | `wave-k-board` | merged at `328f6beb` on 2026-11-28 (`integrate-2`) |
| K2 | Schematic, placement, routing | `wave-k2-router` | merged at `1abdbfbb` on 2026-11-28 |
| L | Test plan, results report, backups | `wave-l-reports` | merged at `1d8a21e4` on 2026-11-28 (`integrate-3`) |
| M, N | Viewport craft; direct manipulation | `waves-m-n` (cut of M also in `stage-room-3`) | merged at `a1e56e18` on 2026-11-28 |
| O | A conversation that proves itself | `di-talk-home`, `di-talk-2` | merged at `8c559200` and `484a05d6` on 2026-11-28 |
| P, T | Project knowledge; first run | `waves-p-t` | merged at `fa32331b` on 2026-11-28 |
| Q, S | Image or words to a mesh to CAD; makers' generators | `wave-s-q` | merged at `e07e77e3` on 2026-11-28 |
| R | Competing mesh-to-CAD results side by side; concept cards with mass and checks | (concept cards with mass in `wave-c-mass`) | **not started** for the side-by-side results |
| U | A code pane that follows the tree | (`direction-i`: Values or Source, read-only) | partly merged at `73fcae99`; **not started**: the edit switch, syntax colour |
| V | Benchmarks published | `wave-v-bench` | merged at `1d8a21e4` on 2026-11-28 (`integrate-3`) |
| W | A theme from three colours, high contrast, a polish pass | (none) | **not started** |
| X | Engineering calculators | `wave-x-calculators` | merged at `328f6beb` on 2026-11-28 (`integrate-2`) |
| Z | Tolerance stack-up | `wave-z-stackup` | merged at `1d8a21e4` on 2026-11-28 (`integrate-3`) |
| AA | Print physics | `wave-aa-print` | merged at `1d8a21e4` on 2026-11-28 (`integrate-3`) |
| AB, AD | Inverse design; topology written back as features | `wave-ab-inverse` | merged at `1d8a21e4` on 2026-11-28 (`integrate-3`) |
| AC | Cost per process | `wave-ac-cost` | merged at `1d8a21e4` on 2026-11-28 (`integrate-3`) |
| AE, AF | Lattices and TPMS; photo profile; four-bar synthesis | `wave-ae-af` | merged at `92406f27` on 2026-11-28 |
| A+ | Bench row details | `integrate-abc`, `integrate-2`, `di-results` | merged by `23a672b2` on 2026-11-28 |
| Modules | Neutral module names, a pinned lock, the mirror | `modules` | merged at `1b8d29bb` on 2026-11-28; `modules-2` **in progress** (worktree, not pushed) |
| Direction I | Four modes, one Bench, results on the part | `direction-i`, `-2`, `di-*`, `pro-*`, `stage-room*` | merged, last at `a7127254` on 2026-11-28; `stage-tools` **in progress** (worktree, not pushed) |

## Not built, or not verified

From direction I's *Built so far* table and the agents' reports in the CHANGELOG (`## Unreleased`). Each says
where it is written; the source is the record, this list is the index.

**Not built in the window** (IA.md):

- The Overview's decisions, open questions, files by kind and family as the mockup draws them (wave P built a
  Knowledge page; the Brief page has the rest).
- The 3D view's mockup Bench card buttons: Make it lighter, Add to report, Setup. The Bench sheet's Edit the request,
  Pin, engine install progress in the foot.
- The opened feature as the mockup's card with constraints; a sketch's opened row in the pane (the count is in the
  capsule).
- Hover lighting for studies other than Fit and manufacturability rules (they name no region yet).
- The palette's *every key* sheet behind `?`; naming a saved prompt; saved prompts on the Bench; Skip on a plan the
  agent did not ask about.
- Results: no bloom; the CNC stock only at the end of a setup; the Stress / Displacement / Safety factor capsule;
  fixtures drawn into the face; Document folding the conversation by itself; the lattice's skin; a very fine
  lattice draws only its first 600,000 triangles; size dimensions hidden while the part is turned.
- The three signature moments in full: the sheet does not unfold from the part's lit edges; the rollback bar lights
  without the outlines of later cuts.
- Version compare: a removed feature drawn as its own solid.
- Feature card: re-picking a fillet's edges or a draft's faces, a hole's standard in place, a sweep's path or a loft's
  sections, a split or mirror plane from a face or datum; a lit preview of the face for Up to face.
- Tree: PMI views; an annotation picked on the part from its row.
- Pro frame: a second slim row for tabs; a window panel for the new feature kinds (Sweep to Axis write a request
  in the conversation instead); a narrower pane than 332 px.
- Wave M: shading presets were built in `waves-m-n`; still not built: the view cube's edge and corner picks,
  clarify selection, a matcap library. Wave N: handles on an assembly's parts, a move/rotate/scale gizmo, typed
  values beside the pointer, edit a dimension on the model (the `stage-tools` worktree is working on these).
- Wave P: local embeddings for search (it matches words).

**Not verified** (CHANGELOG):

- Boards (K2): not yet verified against the EDA suite or the router themselves on a machine that has them
  (docs/BOARDS.md).
- Parametric CAD Bench v3: only the stand-in agent ran; the score is pending a run with a real model
  (docs/BENCHMARKS.md shows reward 0 for the stand-in).
- CNC programs: simulated, not proven on a machine, until a physical result is recorded.
- The study card's load scale: checked on a fixture result; on a solved study only where the Strength module is
  installed.
- The mesh generators: TRELLIS.2 needs Linux with a 24 GB NVIDIA GPU; Hunyuan is listed as not available.
- Reconstruction gates do not yet choose between candidates in the pipeline.
- Game assets and Mesh-to-CAD's freeform faces are Beta (1.1.0 *Known limits*).

## Open items

- **Untracked in the main checkout, in no commit on any branch:** `scripts/ui_headless.sh` and
  `scripts/headless/Dockerfile` (2026-11-25; journeys on a virtual screen in a Linux container). Commit them on a
  branch or delete them on purpose.
- **In progress, local only (no remote branch):** `stage-tools` (one commit `a237793b` not in `dev`, 31 files
  changed and not committed: gizmo, typed values, dimensions on the model, 26 views, Bench cards); `modules-2` (27
  files changed and not committed: module apps and data); `frame-fit` (one new journey, not committed). Their sessions
  should push them.
- **WIP branches kept, superseded:** `di-home-settings` (by `di-home-settings-2`: 491 of 555 lines stand in `dev`;
  the rest is the earlier wording of Settings and the palette; its worktree also holds three uncommitted files, all
  in `dev`), `di-polish-stage` (by `di-polish-stage-2`), `integrate-aeaf` (its change is in `dev`).
  `backup/dev-before-reword` (local) has the same tree as `dev`'s `62858a8d`.
- **Test modules relying on discovery for sibling imports** (no `sys.path` insert of their folder): `test_3mf`,
  `test_analysis`, `test_assembly`, `test_assembly_views`, `test_auto_setup`, `test_cad_bridges`,
  `test_design_tools`, `test_feature_helpers`, `test_inspect`, `test_library_desk`, `test_library_home`,
  `test_library_storage`, `test_library_wall`, `test_meshprep`, `test_printers`, `test_studio`. They pass under
  `discover -s tests` and from `tests/`; alone from the root they fail. Fix one at a time.
- **Tests in a worktree with the main checkout's venv test the main checkout's code** unless the worktree is first
  on `PYTHONPATH` (that venv has Form Studio installed from the main checkout). `test_brepstore`'s two subprocess
  tests fail that way. `premerge.sh` sets it; a run by hand must too.
- **The module mirror** needs the owner to run `scripts/modules/publish_mirror.py --yes` for each new lock before a
  release that ships it.
- Waves R, W and the rest of U are not started (table above).

## Branches

<!-- branches:start (written by scripts/status.py; do not edit by hand) -->
Base `origin/dev` at `83b850b7` (2026-11-29). 2 merged, 0 superseded, 17 to read by hand, 1 with a separate history.

| Branch | State | Tip | Detail |
|---|---|---|---|
| `assembly-drawing` | ahead | `ed4929fa` 2026-11-29 `Assembly drawings with balloons, parts list and part sheets; scale ...` | **2 commits not in the base (2 without a patch twin); would change `CHANGELOG.md`, `README.md`, `docs/ARCHITECTURE.md`, `docs/FEATURES.md`, `docs/MCP.md`, `docs/readme/feature-headless-dark.svg` and 16 more; 53 of 1676 added lines stand in the base** |
| `assembly-drawing-2` | ahead | `d53c3801` 2026-11-29 `View titles clear of detail marks; sizes written to the drawing's p...` | **5 commits not in the base (5 without a patch twin); would change `CHANGELOG.md`, `README.md`, `docs/ARCHITECTURE.md`, `docs/FEATURES.md`, `docs/MCP.md`, `docs/readme/feature-headless-dark.svg` and 25 more; 99 of 4471 added lines stand in the base** |
| `brand-matriz` | ahead | `7dadb8c8` 2026-11-29 `App icons: Apple's template on macOS, a rounded square on Windows, ...` | **5 commits not in the base (5 without a patch twin); would change `brand/AUDIT.md`, `brand/OWNER_STEPS.md`, `brand/README.md`, `brand/ROLLOUT.md`, `brand/animated-lockup-light.svg`, `brand/animated-lockup.svg` and 147 more; 31 of 1405 added lines stand in the base** |
| `ci-assets` | separate | `8b7b225a` 2026-11-29 `Interface baselines from dev 83b850b717` | its own history (1 commits, no common ancestor with the base): not meant to merge |
| `ci-green` | conflicts | `b0ef62bc` 2026-11-29 `Kernel workers on Linux keep two malloc heaps; an opt-in op trace f...` | **19 commits not in the base (19 without a patch twin); would conflict in `form/app/qml/Form/Workspace.qml`, `tests/journeys/dock_modes.py`; 166 of 1876 added lines stand in the base** |
| `dev` | merged | `83b850b7` 2026-11-29 `Merge ribbon-fold: the eye folds the ribbon into a capsule at its o...` | merged into dev at `83b850b7` on 2026-11-29 |
| `drawing-to-3d` | ahead | `ffdaa90b` 2026-11-29 `Drawing to CAD: a dimensioned multi-view drawing becomes an editabl...` | **1 commits not in the base (1 without a patch twin); would change `AGENTS.md`, `CHANGELOG.md`, `docs/FEATURES.md`, `docs/MCP.md`, `form/drawing/sheetread.py`, `form/drawing/tocad.py` and 3 more; 11 of 2114 added lines stand in the base** |
| `exchange-formats` | ahead | `39e3744e` 2026-11-30 `Docs: the usd extra is under TOST-1.0 and stays out of the default ...` | **94 commits not in the base (94 without a patch twin); would change `.github/FUNDING.yml`, `.github/ISSUE_TEMPLATE/config.yml`, `.github/workflows/pages.yml`, `.github/workflows/ui.yml`, `AGENTS.md`, `CHANGELOG.md` and 1039 more; 538 of 1887002 added lines stand in the base** |
| `fix-openscad-cwd` | ahead | `4bcf8dde` 2026-11-29 `Outside tools start in a folder that exists` | **1 commits not in the base (1 without a patch twin); would change `form/cad_bridges.py`, `form/installer.py`, `form/setup.py`, `tests/test_tool_cwd.py`; 0 of 55 added lines stand in the base** |
| `fusion-bridge` | ahead | `a7528d32` 2026-11-30 `Docs: 179 tools with photos_to_cad and fusion_script together` | **96 commits not in the base (96 without a patch twin); would change `.github/FUNDING.yml`, `.github/ISSUE_TEMPLATE/config.yml`, `.github/workflows/pages.yml`, `.github/workflows/ui.yml`, `AGENTS.md`, `CHANGELOG.md` and 1043 more; 546 of 1888197 added lines stand in the base** |
| `home-workspace-look` | ahead | `98aa81ed` 2026-11-29 `Folded on a Mac, the window buttons and the mark stand in a title c...` | **16 commits not in the base (16 without a patch twin); would change `brand/OWNER_STEPS.md`, `brand/README.md`, `brand/ROLLOUT.md`, `brand/animated-lockup-light.svg`, `brand/animated-lockup.svg`, `brand/animated-mark-light.svg` and 108 more; 43 of 1635 added lines stand in the base** |
| `http-api` | ahead | `8caf309d` 2026-11-29 `Add a local HTTP API over the MCP tool layer` | **1 commits not in the base (1 without a patch twin); would change `CHANGELOG.md`, `docs/FEATURES.md`, `docs/HTTP_API.md`, `form/__main__.py`, `form/http_api.py`, `form/http_api_docs.html` and 1 more; 1 of 968 added lines stand in the base** |
| `library-retrieval` | ahead | `a942fe3e` 2026-11-29 `Study library: optional download in Settings › Modules` | **3 commits not in the base (3 without a patch twin); would change `docs/MCP.md`, `form/app/qml/Form/FirstRun.qml`, `form/app/qml/Form/SetupList.qml`, `form/config.py`, `form/config_edit.py`, `form/exemplars/__init__.py` and 14 more; 13 of 1397 added lines stand in the base** |
| `main` | merged | `24c366ce` 2026-11-27 `1.1.0` | merged into dev at `24c366ce` on 2026-11-27 |
| `multi-photo` | ahead | `cfdb498e` 2026-11-30 `photos_to_cad: turned parts by revolve, no feature skipped without ...` | **92 commits not in the base (92 without a patch twin); would change `.github/FUNDING.yml`, `.github/ISSUE_TEMPLATE/config.yml`, `.github/workflows/pages.yml`, `.github/workflows/ui.yml`, `AGENTS.md`, `CHANGELOG.md` and 1032 more; 535 of 1886726 added lines stand in the base** |
| `rc-1.2` | ahead | `c35f9351` 2026-11-30 `1.2.0 carries photos_to_cad, USDZ, DWG and the Fusion export: 179 M...` | **103 commits not in the base (103 without a patch twin); would change `.github/FUNDING.yml`, `.github/ISSUE_TEMPLATE/config.yml`, `.github/workflows/pages.yml`, `.github/workflows/ui.yml`, `AGENTS.md`, `CHANGELOG.md` and 1046 more; 570 of 1888277 added lines stand in the base** |
| `readme-120` | ahead | `1ade0101` 2026-11-29 `GitHub Sponsors: the Sponsor button, a README badge and a short sup...` | **77 commits not in the base (77 without a patch twin); would change `.github/FUNDING.yml`, `.github/ISSUE_TEMPLATE/config.yml`, `.github/workflows/pages.yml`, `.github/workflows/ui.yml`, `AGENTS.md`, `CHANGELOG.md` and 1002 more; 519 of 1885120 added lines stand in the base** |
| `showcase` | ahead | `f0fc9084` 2026-11-29 `Showcase: a 65 % mechanical keyboard; README for all six designs` | **4 commits not in the base (4 without a patch twin); would change `form/cad_bridges.py`, `form/studio.py`, `scripts/media/showcase/engineered.py`, `showcase/README.md`, `showcase/desk-lamp/assembled.png`, `showcase/desk-lamp/brief.json` and 543 more; 0 of 1842407 added lines stand in the base** |
| `site-120` | ahead | `5884027d` 2026-11-30 `site: cache-busting versions, WebKit in the audit, tables that neve...` | **78 commits not in the base (78 without a patch twin); would change `.github/workflows/pages.yml`, `.github/workflows/ui.yml`, `AGENTS.md`, `CHANGELOG.md`, `README.md`, `brand/AUDIT.md` and 1008 more; 525 of 1885779 added lines stand in the base** |
| `sketch-intel` | ahead | `b1fbf4e6` 2026-11-29 `Sketch repair and auto-constrain; drawings of off-origin parts keep...` | **1 commits not in the base (1 without a patch twin); would change `CHANGELOG.md`, `README.md`, `docs/ARCHITECTURE.md`, `docs/FEATURES.md`, `docs/MCP.md`, `docs/readme/feature-headless-dark.svg` and 10 more; 28 of 899 added lines stand in the base** |
<!-- branches:end -->
