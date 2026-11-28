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
Base `origin/dev` at `adfe3b18` (2026-11-28). 52 merged, 2 superseded, 5 to read by hand, 1 with a separate history.

| Branch | State | Tip | Detail |
|---|---|---|---|
| `ci-assets` | separate | `54680194` 2026-11-28 `Interface baselines from dev 26a34aff96` | its own history (303 commits, no common ancestor with the base): not meant to merge |
| `dev` | merged | `adfe3b18` 2026-11-28 `STATUS: parts-services is merged` | merged into dev at `adfe3b18` on 2026-11-28 |
| `di-dock-sketch` | merged | `5b8c6c59` 2026-11-28 `The dock follows the mode; a sketch is drawn on the part` | merged into dev at `ce05f7e1` on 2026-11-28 |
| `di-home-settings` | conflicts | `9d00f9d7` 2026-11-28 `WIP: Home, Settings and Palette in progress` | **1 commits not in the base (1 without a patch twin); would conflict in `form/app/qml/Form/CapCards.qml`, `form/app/qml/Form/GenerateSheet.qml`, `form/app/qml/Form/Palette.qml`, `form/app/qml/Form/SettingsSheet.qml`, `form/app/qml/Form/Store.qml`, `form/conversations.py` and 1 more; 491 of 555 added lines stand in the base** |
| `di-home-settings-2` | merged | `dc162605` 2026-11-28 `Changelog and direction I's table: Home, Settings and the palette a...` | merged into dev at `2017d07c` on 2026-11-28 |
| `di-polish-3` | merged | `ba73261f` 2026-11-28 `Results and sketch: one-line limits, theme accents, tags in sight` | merged into dev at `db1a6662` on 2026-11-28 |
| `di-polish-stage` | superseded | `62b007c4` 2026-11-28 `WIP: stage polish in progress (results labels, idle, pointer face)` | 1 commits not in the base (1 without a patch twin); merging changes nothing: the work is in the base |
| `di-polish-stage-2` | merged | `60fa677c` 2026-11-28 `Results: the tolerance loop, the topology run and the fronts; label...` | merged into dev at `85549049` on 2026-11-28 |
| `di-results` | merged | `4b3d4693` 2026-11-28 `Results on the part: the opened row leads with the result's own num...` | merged into dev at `23a672b2` on 2026-11-28 |
| `di-talk-2` | merged | `de403758` 2026-11-28 `Figures as figures, rows for what was not opened, a hand edit's car...` | merged into dev at `484a05d6` on 2026-11-28 |
| `di-talk-home` | merged | `6c5fdbcd` 2026-11-28 `One wording for what the agent does, cards that read in light, the ...` | merged into dev at `8c559200` on 2026-11-28 |
| `direction-i` | merged | `73fcae99` 2026-11-28 `Merge dev: the Bench, modelling by hand and mass, under the four modes` | merged into dev at `73fcae99` on 2026-11-28 |
| `direction-i-2` | merged | `818fcea1` 2026-11-28 `The opened row comes into view in a long chapter; the docs say what...` | merged into dev at `818fcea1` on 2026-11-28 |
| `fix-multiplate` | merged | `7046f3a9` 2026-11-28 `A swung joint never draws a part under the plate` | merged into dev at `7046f3a9` on 2026-11-28 |
| `frame-fit` | ahead | `c3860a8b` 2026-11-28 `The Bench sheet stacks a short chapter only when every row stays in...` | **4 commits not in the base (4 without a patch twin); would change `CHANGELOG.md`, `docs/design/directions/i/IA.md`, `form/app/qml/Form/AboutSheet.qml`, `form/app/qml/Form/ActivityBar.qml`, `form/app/qml/Form/BenchRow.qml`, `form/app/qml/Form/BenchSheet.qml` and 21 more; 5 of 434 added lines stand in the base** |
| `integrate-2` | merged | `a41c381b` 2026-11-28 `The Bench reads in blocks: print studies, then each process's check...` | merged into dev at `328f6beb` on 2026-11-28 |
| `integrate-3` | merged | `70590062` 2026-11-28 `The Settings tour opens the Costs page too` | merged into dev at `1d8a21e4` on 2026-11-28 |
| `integrate-abc` | merged | `e50aaaf1` 2026-11-28 `Bench lines for mass and features say the number once, with the evi...` | merged into dev at `73fcae99` on 2026-11-28 |
| `integrate-aeaf` | superseded | `26e41505` 2026-11-28 `The lithophane's picture dialog opens through Store.ask, the one se...` | 1 commits not in the base (1 without a patch twin); merging changes nothing: the work is in the base |
| `integrate-polish3` | merged | `15914da0` 2026-11-28 `Bench: a topology run with no editable features reads 'mesh 55 %' i...` | merged into dev at `db1a6662` on 2026-11-28 |
| `main` | merged | `24c366ce` 2026-11-27 `1.1.0` | merged into dev at `24c366ce` on 2026-11-27 |
| `modules` | merged | `52f353f9` 2026-11-28 `The shortcuts journey presses Space: with no draft open it makes no...` | merged into dev at `1b8d29bb` on 2026-11-28 |
| `modules-2` | ahead | `a6690da9` 2026-11-28 `Merge remote-tracking branch 'origin/dev' into modules-2` | **1 commits not in the base (1 without a patch twin); would change `CHANGELOG.md`, `THIRD_PARTY_NOTICES.md`, `docs/ARCHITECTURE.md`, `docs/BOARDS.md`, `form/adapters/bambu.py`, `form/adapters/blender.py` and 36 more; 2224 of 5896 added lines stand in the base** |
| `more-features` | merged | `166b5ac6` 2026-11-28 `More modelling features and end conditions, written into the design...` | merged into dev at `c3416621` on 2026-11-28 |
| `native-partdesign` | merged | `b5ad4f4f` 2026-11-28 `Merge remote-tracking branch 'origin/integrate-2' into native-partd...` | merged into dev at `1d8a21e4` on 2026-11-28 |
| `parts-services` | merged | `3d99b1d4` 2026-11-28 `Catalogue parts from dated datasheets, and a service preflight with...` | merged into dev at `115a4743` on 2026-11-28 |
| `parts-services-2` | merged | `07cd9a8d` 2026-11-28 `Merge origin/dev (scan-texture) into parts-services-2: 169 MCP tools` | merged into dev at `115a4743` on 2026-11-28 |
| `pick-edit` | ahead | `9055e4c7` 2026-11-28 `The modelling journey reads the lifted numbers among what Holes dep...` | **6 commits not in the base (6 without a patch twin); would change `CHANGELOG.md`, `docs/MCP.md`, `docs/STATUS.md`, `docs/design/directions/i/IA.md`, `form/app/qml/Form/Appearance.qml`, `form/app/qml/Form/BodyCard.qml` and 29 more; 49 of 2116 added lines stand in the base** |
| `pro-frame` | merged | `917bcc72` 2026-11-28 `More room for the part: the legend folds to one line, the bar is on...` | merged into dev at `8f424d4b` on 2026-11-28 |
| `pro-surfaces` | merged | `b0aa56a4` 2026-11-28 `Pro surfaces: craft pass at 1440, 1280 and 1100 in both lights (scr...` | merged into dev at `cab15b23` on 2026-11-28 |
| `pro-surfaces-2` | merged | `3ac5c2fb` 2026-11-28 `Merge remote-tracking branch 'origin/dev' into pro-surfaces-2` | merged into dev at `cab15b23` on 2026-11-28 |
| `scan-texture` | merged | `f085e2a5` 2026-11-28 `Displacement textures as a feature, process-grade meshes and scan c...` | merged into dev at `d087b962` on 2026-11-28 |
| `site-redesign` | conflicts | `e04cfa81` 2026-11-28 `The site's counts agree: badges, tiles, mode lines and list headers...` | **3 commits not in the base (3 without a patch twin); would conflict in `CHANGELOG.md`; 27 of 1642 added lines stand in the base** |
| `stage-room` | merged | `ad2415ad` 2026-11-28 `Merge remote-tracking branch 'origin/dev' into stage-room` | merged into dev at `9107b9cd` on 2026-11-28 |
| `stage-room-3` | merged | `d5494164` 2026-11-28 `Sheets start right of the folded project rail` | merged into dev at `a7127254` on 2026-11-28 |
| `stage-tools` | merged | `772be46e` 2026-11-28 `Clarify selection lists the body, face, edge and feature under the ...` | merged into dev at `43d18cb4` on 2026-11-28 |
| `wave-a-bench` | merged | `5b5d6612` 2026-11-28 `The Bench: every study, route and document of a design, with its state` | merged into dev at `73fcae99` on 2026-11-28 |
| `wave-aa-print` | merged | `52a8baa9` 2026-11-28 `Merge integrate-2 into print physics: 129 MCP tools; the Bench prov...` | merged into dev at `1d8a21e4` on 2026-11-28 |
| `wave-ab-inverse` | merged | `3d1b7e33` 2026-11-28 `The five search tools answer over MCP; topology has its own word fo...` | merged into dev at `1d8a21e4` on 2026-11-28 |
| `wave-ac-cost` | merged | `82baa669` 2026-11-28 `CAM test: the CLI reads the Studio's own data folder, so it passes ...` | merged into dev at `1d8a21e4` on 2026-11-28 |
| `wave-ae-af` | merged | `d6022fae` 2026-11-28 `Lattices and TPMS infill; a profile from a photo with a reference; ...` | merged into dev at `92406f27` on 2026-11-28 |
| `wave-b-modelling` | merged | `2ac63914` 2026-11-28 `A line's menu opens where its line is now; the journeys wait for th...` | merged into dev at `73fcae99` on 2026-11-28 |
| `wave-c-mass` | merged | `7c0f83ec` 2026-11-28 `Mass and inertia in the window, concept cards with mass, docs` | merged into dev at `73fcae99` on 2026-11-28 |
| `wave-d-strength` | merged | `3fd02397` 2026-11-28 `Merge wave-a-bench: Strength is an entry of the Bench` | merged into dev at `328f6beb` on 2026-11-28 |
| `wave-e-dfm` | merged | `5f7e8c09` 2026-11-28 `Manufacturability: the cutter has room beside the part, shared tool...` | merged into dev at `328f6beb` on 2026-11-28 |
| `wave-f-drawings` | merged | `4ceb6a71` 2026-11-28 `Drawings: MCP tools, form drawing, app section, placement that keep...` | merged into dev at `328f6beb` on 2026-11-28 |
| `wave-g-parts` | merged | `74a3c28b` 2026-11-28 `Standard parts from the standards' tables, placed by picking a hole...` | merged into dev at `328f6beb` on 2026-11-28 |
| `wave-h-sheet` | merged | `430dff69` 2026-11-28 `Merge integrate-abc: the Bench lists manufacturability and sheet me...` | merged into dev at `328f6beb` on 2026-11-28 |
| `wave-i-motion` | merged | `cfdc6d7c` 2026-11-28 `Motion studies, robot files and assembly sequences` | merged into dev at `328f6beb` on 2026-11-28 |
| `wave-j-cam` | merged | `26995773` 2026-11-28 `Merge integrate-abc into the CAM wave: CNC, 3-axis on the Bench, 10...` | merged into dev at `328f6beb` on 2026-11-28 |
| `wave-k-board` | merged | `d0d5aff9` 2026-11-28 `Merge integrate-abc into wave K: 108 MCP tools; the Bench providers...` | merged into dev at `328f6beb` on 2026-11-28 |
| `wave-k2-router` | merged | `55bfe423` 2026-11-28 `Wave K2: schematic, placement and routing on KiCad's files` | merged into dev at `1abdbfbb` on 2026-11-28 |
| `wave-l-reports` | merged | `6d839965` 2026-11-28 `Wave L: test plan, results report and backups` | merged into dev at `1d8a21e4` on 2026-11-28 |
| `wave-s-q` | merged | `e07e77e3` 2026-11-28 `Waves S and Q: makers' generators, and image or words to a mesh to ...` | merged into dev at `e07e77e3` on 2026-11-28 |
| `wave-v-bench` | merged | `62a704b8` 2026-11-28 `Benchmarks: first published results` | merged into dev at `1d8a21e4` on 2026-11-28 |
| `wave-x-calculators` | merged | `a981a6b7` 2026-11-28 `Merge integrate-abc: calculators beside hand modelling, mass and th...` | merged into dev at `328f6beb` on 2026-11-28 |
| `wave-z-stackup` | merged | `80ef6a83` 2026-11-28 `Tolerance stack-up from the assembly: the loop found through the ma...` | merged into dev at `1d8a21e4` on 2026-11-28 |
| `waves-m-n` | merged | `96e77d5f` 2026-11-28 `The stage shades five ways, draws zebra, curvature and draft, and t...` | merged into dev at `a1e56e18` on 2026-11-28 |
| `waves-p-t` | merged | `770c55a4` 2026-11-28 `Waves P and T: project knowledge and a first run that builds a part` | merged into dev at `fa32331b` on 2026-11-28 |
| `workflow` | merged | `3bc15fc3` 2026-11-28 `A workflow that loses nothing: the guide, the ledger of every branc...` | merged into dev at `8e255361` on 2026-11-28 |
<!-- branches:end -->
