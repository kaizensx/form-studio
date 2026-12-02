# Status: every wave, every branch, what is open

One ledger page. The waves and the open items are written by hand when a merge lands; the branch table at the
foot is written by `python scripts/status.py` from git and must never be edited by hand. How work flows is
[WORKFLOW.md](WORKFLOW.md); the plan is [plans/2026-11-27-beyond-studio.md](plans/2026-11-27-beyond-studio.md);
what the window shows is direction I's table, [design/directions/i/IA.md](design/directions/i/IA.md) (*Built so far*).

Last read by hand: 2026-12-01, `launch-d2-version` (launch row D2 on `dev`), version `1.0.0`: the launch release,
not yet tagged (docs/plans/2026-12-01-launch-1.0.md).

## Waves

States: **merged** (in `dev`, at the merge commit on `dev`'s first-parent line), **in progress** (a branch or
worktree with work not in `dev`), **not started**. A wave merged through an `integrate-*` branch names both.

| Wave | What | Branch | State |
|---|---|---|---|
| A | The Bench | `wave-a-bench` | merged at `73fcae99` on 2026-11-28 (with `direction-i`) |
| B | Modelling by hand (B1 to B3) | `wave-b-modelling`, `more-features`, `native-partdesign`, `pass13-waves-a` | merged at `73fcae99`; more features at `c3416621`; PartDesign export at `1d8a21e4`, 2026-11-28; **in progress** (`pass13-waves-a`, merged into `pass13-integrate`, not yet in `dev`): re-picking edges, faces, a sweep's path, loft sections and a mirror's or split's plane after creation, a hole's standard in place |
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
| M, N | Viewport craft; direct manipulation | `waves-m-n` (cut of M also in `stage-room-3`), `pass13-waves-a` | merged at `a1e56e18` on 2026-11-28; handles along an assembly's joints **in progress** (`pass13-waves-a`, in `pass13-integrate`) |
| O | A conversation that proves itself | `di-talk-home`, `di-talk-2` | merged at `8c559200` and `484a05d6` on 2026-11-28 |
| P, T | Project knowledge; first run | `waves-p-t` | merged at `fa32331b` on 2026-11-28 |
| Q, S | Image or words to a mesh to CAD; makers' generators | `wave-s-q` | merged at `e07e77e3` on 2026-11-28 |
| R | Competing mesh-to-CAD results side by side; concept cards with mass and checks | `pass13-waves-b` (side by side); concept cards with mass in `wave-c-mass` | **in progress** (merged into `pass13-integrate`, not yet in `dev`): Compare routes, `compare_reconstructions`, `form reconstruct --compare` |
| U | A code pane that follows the tree | (`direction-i`: Values or Source, read-only), `pass13-waves-a` | partly merged at `73fcae99`; the edit switch, syntax colour and a taller pane **in progress** (merged into `pass13-integrate`, not yet in `dev`) |
| V | Benchmarks published | `wave-v-bench`; `pass13-waves-b` (readiness check) | merged at `1d8a21e4` on 2026-11-28 (`integrate-3`); `--check` and `--yes` **in progress** (merged into `pass13-integrate`, not yet in `dev`); **no real-model score** (see Not verified) |
| W | A theme from three colours, high contrast, a polish pass | `pass13-waves-b` | **in progress** (merged into `pass13-integrate`, not yet in `dev`): three colours and high contrast; the polish pass is per release |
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
- Feature card: a lit preview of the face for Up to face; a split's or mirror's plane from a datum plane is headless
  only (`plane_ref`); a loft section from a sketch drawn later (a face of the part is picked on the stage). Re-picks
  and a hole's standard in place are on `pass13-waves-a`.
- Tree: PMI views; an annotation picked on the part from its row.
- Pro frame: a second slim row for tabs; a window panel for the new feature kinds (Sweep to Axis write a request
  in the conversation instead); a narrower pane than 332 px.
- Wave M: shading presets were built in `waves-m-n`, the matcap library in `pass13-waves-b` (in `pass13-integrate`);
  still not built: the view cube's edge and corner picks, clarify selection. Wave N: the gizmo, typed values and
  dimensions on the model are merged; handles along an assembly's slide, hinge and cylindrical joints are on
  `pass13-waves-a` (in `pass13-integrate`; a ball joint has none).
- Wave P: search by meaning is in `pass13-waves-b` (in `pass13-integrate`): a local embedding model only when one is
  already installed (none is on the build Mac, so the built-in vocabulary of related words is what was tested).

**Not verified** (CHANGELOG):

- Boards (K2): not yet verified against the EDA suite or the router themselves on a machine that has them
  (docs/BOARDS.md). `tests/test_board_kicad_loop.py` (in `pass13-waves-b`) is the whole loop against it; on the
  build Mac it skips, because the suite is not installed.
- Parametric CAD Bench v3: only the stand-in agent ran; the score is pending a run with a real model
  (docs/BENCHMARKS.md shows reward 0 for the stand-in). `form bench cadbench --check` on 2026-11-30: Docker,
  FreeCAD and the agent CLI ready; blocked by the task set (not downloaded: Harbor is not installed) and by the
  owner's go to spend (up to $10 a task, $1000 for 100) on the agent's own account. Not run.
- Strength studies: the second-solver cross-check (in `pass13-waves-b`) agreed on the cantilever and the plate with a
  hole (displacement within 1e-6, peak stress 0.04 %) with FreeCAD's solver 2.23; a design's own study through the
  app was not run with it (no strength engine in the main checkout's environment).
- CNC programs: simulated, not proven on a machine, until a physical result is recorded.
- The study card's load scale: checked on a fixture result; on a solved study only where the Strength module is
  installed.
- The mesh generators: TRELLIS.2 needs Linux with a 24 GB NVIDIA GPU; Hunyuan is listed as not available.
- Reconstruction gates do not yet choose between candidates in the pipeline. Compare routes (2026-11-30) shows why
  it matters: on the stepped-bracket fixture with 90 s a route, the full route ran out of time for Layer 1 and ended
  on the exact solid, while Layer 1 asked for alone verified at 0.0017 mm with 100 % analytic faces.
- Game assets and Mesh-to-CAD's freeform faces are Beta.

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
- Waves R and W and the rest of U are on `pass13-waves-b` and `pass13-waves-a`, merged into `pass13-integrate`
  (not yet in `dev`; table above).

## Branches

<!-- branches:start (written by scripts/status.py; do not edit by hand) -->
Base `origin/dev` at `1165f939e` (2026-12-02). 2 merged, 0 superseded, 9 to read by hand, 1 with a separate history.

| Branch | State | Tip | Detail |
|---|---|---|---|
| `cadbench-run` | ahead | `936a31db1` 2026-12-02 `CAD Bench: retry a lost shard one task per job, each in a memory cg...` | **2 commits not in the base (2 without a patch twin); would change `.github/workflows/cadbench-retry.yml`, `.github/workflows/cadbench.yml`, `form/bench/__init__.py`, `form/bench/cadbench.py`, `tests/test_bench.py`; 8 of 409 added lines stand in the base** |
| `ci-assets` | separate | `04ebde8f8` 2026-12-02 `Nightly on 7c001ae18e` | its own history (91 commits, no common ancestor with the base): not meant to merge |
| `cla-signatures` | ahead | `d9a496994` 2026-12-02 `CLA: start the signature record` | **1 commits not in the base (1 without a patch twin); would change `signatures/cla.json`; 0 of 3 added lines stand in the base** |
| `compat-bump-1.1.1` | ahead | `646601e50` 2026-12-02 `Modules: move to the newest versions that pass the compatibility wa...` | **1 commits not in the base (1 without a patch twin); would change `form/modules/lock.json`, `scripts/modules/tools.json`; 142 of 1251 added lines stand in the base** |
| `dev` | merged | `1165f939e` 2026-12-02 `CI: Bump the actions group with 4 updates (#9)` | merged into dev at `1165f939e` on 2026-12-02 |
| `launch-drawing-reader` | ahead | `1d0436cbe` 2026-12-02 `Read drawings sent as pictures, and lay a model over its drawing` | **1 commits not in the base (1 without a patch twin); would change `AGENTS.md`, `CHANGELOG.md`, `README.md`, `docs/ARCHITECTURE.md`, `docs/FEATURES.md`, `docs/MCP.md` and 20 more; 60 of 2075 added lines stand in the base** |
| `launch-fcstd-lint` | ahead | `ad2924aa9` 2026-12-02 `A check for any FreeCAD PartDesign file: inspect_fcstd and form fcs...` | **1 commits not in the base (1 without a patch twin); would change `AGENTS.md`, `CHANGELOG.md`, `README.md`, `docs/ARCHITECTURE.md`, `docs/FEATURES.md`, `docs/MCP.md` and 11 more; 9 of 1224 added lines stand in the base** |
| `launch-fix-fcstd-onebody` | ahead | `7488fdb9d` 2026-12-02 `Sketch features: kind groove, a revolve that cuts` | **5 commits not in the base (5 without a patch twin); would change `AGENTS.md`, `CHANGELOG.md`, `docs/FEATURES.md`, `docs/MCP.md`, `form/__main__.py`, `form/app/qml/Form/Workspace.qml` and 41 more; 200 of 2764 added lines stand in the base** |
| `launch-fix-slides` | ahead | `31f165a6a` 2026-12-02 `Back: the pane goes at once where there is no fade, and Home is dra...` | **1 commits not in the base (1 without a patch twin); would change `form/app/qml/Main.qml`, `tests/journeys/smooth_slides.py`; 0 of 18 added lines stand in the base** |
| `launch-fix-workspace-freed` | ahead | `c2736e054` 2026-12-02 `Free the 3D renderer's caches when a workspace is gone (workspace_f...` | **1 commits not in the base (1 without a patch twin); would change `form/app/bridge.py`, `form/app/qml/Main.qml`, `form/app/qmlfree.py`, `form/app/uitest.py`, `tests/journeys/workspace_freed.py`, `tests/test_qmlfree.py`; 6 of 66 added lines stand in the base** |
| `launch-mcp-usability` | ahead | `7efcf6ab8` 2026-12-02 `MCP usability: refusals that name the input, a sketch guide, staged...` | **1 commits not in the base (1 without a patch twin); would change `AGENTS.md`, `CHANGELOG.md`, `docs/MCP.md`, `form/app/qml/Form/Workspace.qml`, `form/design_guide.py`, `form/digest.py` and 28 more; 38 of 1381 added lines stand in the base** |
| `main` | merged | `7c001ae18` 2026-12-02 `Form Studio 1.0.0` | merged into dev at `7c001ae18` on 2026-12-02 |
<!-- branches:end -->
