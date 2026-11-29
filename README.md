<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/readme/lockup-dark.svg">
    <img src="brand/readme/lockup-light.svg" alt="Form Studio" height="48">
  </picture>
</p>

<p align="center"><b>Describe a part or a product. An agent writes it as parametric CAD, and Form Studio checks it on the solid.</b><br>
Open source, MIT licensed, on your own computer: macOS, Windows and Linux.</p>

<p align="center">
  <a href="https://github.com/kaizensx/form-studio/releases/latest/download/FORM-macos-arm64.zip"><img src="docs/readme/download-macos-arm64.svg" width="168" height="56" alt="Download for macOS, Apple silicon"></a>
  <a href="https://github.com/kaizensx/form-studio/releases/latest/download/FORM-macos-x64.zip"><img src="docs/readme/download-macos-x64.svg" width="168" height="56" alt="Download for macOS, Intel"></a>
  <a href="https://github.com/kaizensx/form-studio/releases/latest/download/FORM-windows-x64.zip"><img src="docs/readme/download-windows-x64.svg" width="168" height="56" alt="Download for Windows, x64"></a>
  <a href="https://github.com/kaizensx/form-studio/releases/latest/download/FORM-linux-x64.tar.gz"><img src="docs/readme/download-linux-x64.svg" width="168" height="56" alt="Download for Linux, x64"></a>
</p>

<p align="center">
  <sub><a href="https://github.com/kaizensx/form-studio/releases/latest"><b>Version 1.2.0</b></a>: design intelligence, engineering engines, pinned modules &nbsp;·&nbsp; <a href="#new-in-12">What is new</a> &nbsp;·&nbsp; <a href="CHANGELOG.md">Changelog</a> &nbsp;·&nbsp; <a href="https://kaizensx.github.io/form-studio/#try">Try it in your browser</a> &nbsp;·&nbsp; <a href="https://kaizensx.github.io/form-studio/#tour">A tour of the app</a> &nbsp;·&nbsp; <a href="https://kaizensx.github.io/form-studio/#faq">Questions</a> &nbsp;·&nbsp; <a href="https://kaizensx.github.io/form-studio/docs/">Docs</a> &nbsp;·&nbsp; <a href="https://discord.gg/b6ZgyndkmS">Discord</a></sub>
</p>

<p align="center">
  <a href="https://github.com/kaizensx/form-studio/actions/workflows/ci.yml?query=branch%3Amain"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/kaizensx/form-studio/ci.yml?branch=main&label=CI&style=flat-square"></a>
  <a href="https://github.com/kaizensx/form-studio/actions/workflows/codeql.yml"><img alt="CodeQL" src="https://img.shields.io/github/actions/workflow/status/kaizensx/form-studio/codeql.yml?branch=main&label=CodeQL&style=flat-square"></a>
  <a href="https://scorecard.dev/viewer/?uri=github.com/kaizensx/form-studio"><img alt="OpenSSF Scorecard" src="https://img.shields.io/ossf-scorecard/github.com/kaizensx/form-studio?label=OpenSSF%20Scorecard&style=flat-square"></a>
  <a href="https://github.com/kaizensx/form-studio/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/kaizensx/form-studio?label=release&style=flat-square"></a>
  <a href="https://github.com/kaizensx/form-studio/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/kaizensx/form-studio/total?style=flat-square"></a>
  <a href="LICENSE"><img alt="MIT licence" src="https://img.shields.io/github/license/kaizensx/form-studio?label=licence&style=flat-square"></a>
  <a href="https://github.com/kaizensx/form-studio/discussions"><img alt="Discussions" src="https://img.shields.io/github/discussions/kaizensx/form-studio?style=flat-square"></a>
</p>

**Form Studio is an open-source CAD studio for AI agents.** Type what you need, drop a photo or a sketch, or bring a part. The agent of your choice writes a parametric design as code, and the CAD kernel builds it as a B-rep solid while you watch: features you can click, parameters you can change, and every revision checked on the solid itself. Take it out as STEP for your CAD program or a CNC shop, as meshes for renders and the web, or to your own slicer if you print. Everything runs on your computer.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/numbers-1-dark.svg">
    <img src="docs/readme/numbers-1-light.svg" width="414" alt="177 MCP tools for any agent. 20 design skills your agent loads.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/numbers-2-dark.svg">
    <img src="docs/readme/numbers-2-light.svg" width="414" alt="18 agent apps, model APIs and local models. 0 uploads of your files by Form Studio on its own.">
  </picture>
</p>

## Designed in Form Studio

Three assemblies designed in Form Studio's own engine, the way an agent works: a brief whose numbers become requirements, a feature plan, the first feature, then one feature per edit, then the parts, joints, mates and explode offsets, then the exports and the checks. Each drawing is the kernel's own meshes, drawn as the app draws them (light-grey parts in the dark theme, each part in its design colour in the light theme), pulling apart along each part's declared explode offset. Every value below is read from the files the engine exported into [`showcase/`](showcase/); [`scripts/readme_showcase.py`](scripts/readme_showcase.py) draws the pictures and writes this section from them. They are 3D models for machining: nothing here was made or measured physically, and strength, gear tooth load and bearing life are not analysed ([what the checks do and do not show](showcase/README.md#what-these-checks-do-and-do-not-show)).

<!-- showcase:start (scripts/readme_showcase.py writes this section) -->
### Two-stage planetary gearbox

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/showcase-planetary-gearbox-dark.svg">
    <img src="docs/readme/showcase-planetary-gearbox-light.svg" width="828" alt="Two-stage planetary gearbox, drawn from the CAD kernel's meshes: 25 parts, 116.0 × 116.0 × 140.0 mm, pulling apart along each part's explode offset. Proof sheet: 9 of 9 requirements proved (r40).">
  </picture>
</p>

**Proof sheet: 9 of 9 requirements proved (r40)** · checks: 49 of 49 pass · 25 parts · 116.0 × 116.0 × 140.0 mm · [`showcase/planetary-gearbox/`](showcase/planetary-gearbox/)

<details>
<summary>The brief, the proof sheet, the 36 features and every check</summary>

**The brief.** A two-stage planetary gearbox, 25:1, machined aluminium housing and steel gears: input pinion shaft on a 6000 bearing in an O-ring sealed input cover, two planetary stages with three planets each, caged carriers on pressed dowels, keyed Ø12 output shaft on a 6201 and a 6001 bearing, and a mounting flange with 4 x Ø6.6 on a 100 mm bolt circle.

**Proof sheet.** Each requirement of the brief, measured by the kernel on the solid of r40, with the feature that must meet it:

| Requirement | Feature | Measured | Tolerance | Evidence | Status |
|---|---|---|---|---|---|
| 4 x Ø6.6 mm on a Ø100 mm bolt circle | Mounting holes | 4 x Ø6.6 on Ø100 | ±0.1 mm | computed | PASS |
| 25 separate part(s) | Shaft end chamfers | 25 solid(s) | exact | computed | PASS |
| Ø12 mm boss | Output shaft | Ø12 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø32 mm bore | Output bearing seats (6201, 6001) | Ø32 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø28 mm bore | Output bearing seats (6201, 6001) | Ø28 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø26 mm bore | Input bearing seat (6000) | Ø26 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø116 mm boss | Mounting flange and nose | Ø116 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø12 mm cylinder | Mounting flange and nose | Ø12 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø10 mm boss | Mounting flange and nose | Ø10 mm (nearest) | ±0.1 mm | computed | PASS |

**Features**, in build order, with the parameters each one reads (value and provenance):

| Feature | Parameters |
|---|---|
| Input cover | `cover_cylinder_radius` 28 mm (assumed), `cover_t` 8 mm (assumed), `hd` 90 mm (assumed), `spigot_h` 4 mm (assumed) |
| Input bearing seat (6000) | placed from the features before it |
| O-ring groove (ISO 3601 036) | `cover_t` 8 mm (assumed) |
| Tie-screw counterbores | `cover_holes_rot_x_angle` 180 deg (assumed) |
| Stage 1 ring housing | `hd` 90 mm (assumed), `spigot_h` 4 mm (assumed) |
| Stage 1 tie-screw holes | `ring1_holes_cylinder_height` 60 mm (assumed), `ring1_holes_pos_z_offset` 1 mm (assumed) |
| Output housing with stage 2 ring | `hd` 90 mm (assumed), `spigot_h` 4 mm (assumed) |
| Mounting flange and nose | `flange_cylinder_height` 60 mm (assumed), `flange_cylinder_radius_offset` 22.8 mm (assumed), `flange_d` 116 mm (assumed), `flange_pos_z_offset` 1 mm (assumed), `flange_t` 8 mm (assumed), `nose_d` 46 mm (assumed) |
| Mounting holes | `flange_hole` 6.6 mm (specified), `flange_holes_cylinder_height_offset` 2 mm (assumed), `flange_holes_range_count` 4  (assumed), `flange_holes_z0_offset` 1 mm (assumed), `flange_pcd` 100 mm (assumed), `flange_t` 8 mm (assumed) |
| Output bearing seats (6201, 6001) | `out_seats_cylinder_height_offset` 1 mm (assumed), `out_seats_cylinder_radius` 13 mm (assumed), `out_seats_pos_z_offset` 0.5 mm (assumed), `out_seats_rot_x_angle` 180 deg (assumed) |
| Tie-screw threads (M4) | `ring2_taps_rot_x_angle` 180 deg (assumed) |
| Cap screw threads (M3) | `nose_taps_pos_x_offset` 19 mm (assumed), `nose_taps_pos_y_offset` 19 mm (assumed), `nose_taps_range_count` 3  (assumed) |
| Input pinion shaft | `input_shaft_cylinder_height` 0.8 mm (assumed), `input_shaft_cylinder_height_offset` 25 mm (assumed), `input_shaft_cylinder_height_offset_2` 0.5 mm (assumed), `input_shaft_cylinder_radius` 5 mm (assumed), `input_shaft_cylinder_radius_2` 6.5 mm (assumed), `input_shaft_cylinder_radius_3` 4.5 mm (assumed), `input_shaft_pos_z` -25 mm (assumed), `input_shaft_pos_z_offset` 0.6 mm (assumed) |
| Input flat | `input_flat_box_height` 21 mm (assumed), `input_flat_box_length` 4 mm (assumed), `input_flat_box_width` 14 mm (assumed), `input_flat_pos_x` 4 mm (assumed), `input_flat_pos_z` -26 mm (assumed) |
| Stage 1 planets | `planets1_range_count` 3  (assumed) |
| Stage 1 carrier | `m1` 1 mm (assumed), `zp1` 18  (assumed), `zs1` 12  (assumed) |
| Stage 1 dowel holes | `carrier1_holes_cylinder_height` 22 mm (assumed), `carrier1_holes_pos_z_offset` 1 mm (assumed) |
| Stage 2 sun on the carrier hub | `sun2_cylinder_height` 0.8 mm (assumed), `sun2_cylinder_height_offset` 0.3 mm (assumed), `sun2_cylinder_radius` 6.2 mm (assumed), `sun2_cylinder_radius_2` 5.5 mm (assumed), `sun2_pos_z_offset` 0.2 mm (assumed), `sun2_pos_z_offset_2` 0.6 mm (assumed) |
| Stage 1 dowels (ISO 8734 5 x 20) | placed from the features before it |
| Stage 2 planets | `planets2_range_count` 3  (assumed) |
| Output carrier | `m2` 1.25 mm (assumed), `zp2` 18  (assumed), `zs2` 12  (assumed) |
| Stage 2 dowel holes | `carrier2_holes_cylinder_height` 26 mm (assumed), `carrier2_holes_pos_z_offset` 1 mm (assumed) |
| Output shaft | `output_shaft_cylinder_height_offset` 0.2 mm (assumed), `output_shaft_cylinder_height_offset_2` 0.1 mm (assumed), `output_shaft_cylinder_radius` 7.75 mm (assumed), `output_shaft_pos_z_offset` 0.2 mm (assumed), `output_shaft_pos_z_offset_2` 0.1 mm (assumed), `shaft_d` 12 mm (specified) |
| Keyway (DIN 6885 4 x 4) | `key_b` 4 mm (specified), `key_l` 18 mm (assumed), `key_t1` 2.5 mm (specified), `keyway_box_length_offset` 1 mm (assumed), `keyway_cylinder_height_offset` 1 mm (assumed), `keyway_rot_y_angle` 90 deg (assumed), `keyway_value` -1 mm (assumed), `keyway_value_2` 1 mm (assumed), `keyway_zc_offset` 4 mm (assumed), `shaft_d` 12 mm (specified) |
| Centre hole (M4) | placed from the features before it |
| Stage 2 dowels (ISO 8734 6 x 24) | placed from the features before it |
| Input bearing 6000-2Z | placed from the features before it |
| Output bearing 6201-2Z | placed from the features before it |
| Bearing spacer | `shaft_d` 12 mm (specified) |
| Output bearing 6001-2Z | placed from the features before it |
| Bearing cap | `nose_d` 46 mm (assumed) |
| Cap screw counterbores | `cap_holes_pos_x_offset` 19 mm (assumed), `cap_holes_pos_y_offset` 19 mm (assumed), `cap_holes_range_count` 3  (assumed) |
| Parallel key (DIN 6885 A 4 x 4 x 18) | `key_b` 4 mm (specified), `key_h` 4 mm (specified), `key_l` 18 mm (assumed), `key_rot_y_angle` 90 deg (assumed), `key_t1` 2.5 mm (specified), `key_value` -1 mm (assumed), `key_value_2` 1 mm (assumed), `key_zc_offset` 4 mm (assumed), `shaft_d` 12 mm (specified) |
| O-ring ISO 3601 036 (60.05 x 1.78) | `cover_t` 8 mm (assumed) |
| Housing edge chamfers | `edge` 0.8 mm (assumed), `flange_d` 116 mm (assumed), `hd` 90 mm (assumed), `nose_d` 46 mm (assumed) |
| Shaft end chamfers | `shaft_d` 12 mm (specified), `shaft_edges_safe_chamfer_arg3` 0.6 mm (assumed), `shaft_edges_safe_chamfer_arg3_2` 0.5 mm (assumed) |

**Derived values**, computed from the parameters:

| Value | | How |
|---|---|---|
| Stage 1 reduction | 5  | 1 + Zr / Zs (ring fixed, sun in, carrier out) |
| Stage 2 reduction | 5  | 1 + Zr / Zs |
| Overall reduction | 25  | i1 x i2 |
| Stage 1 ring teeth | 48  | Zs + 2 Zp |
| Stage 2 ring teeth | 48  | Zs + 2 Zp |
| Stage 1 centre distance | 15 mm | m (Zs + Zp) / 2 |
| Stage 2 centre distance | 18.75 mm | m (Zs + Zp) / 2 |
| Stage 1 assembly condition (Zs + Zr) / 3 | 20  | whole number for three equally spaced planets |
| Stage 2 assembly condition (Zs + Zr) / 3 | 20  | whole number for three equally spaced planets |
| Stage 1 sun/planet contact ratio | 1.475  | involute, 20 deg, standard addendum (form.parts) |
| Stage 2 sun/planet contact ratio | 1.475  | involute, 20 deg, standard addendum (form.parts) |
| Cover spigot fit H7/g6 at 56 mm, clearance max | 0.059 mm | ISO 286 |
| Reference: H7/f7 at 5 mm, clearance max | 0.034 mm | ISO 286 |

**Every check** at r40:

| Check | Value | Evidence | Status |
|---|---|---|---|
| 25 valid parts | 25 solids | computed | PASS |
| Export mesh is closed | 1,070,604 triangles | computed | PASS |
| STL matches the CAD solid | 0.010% volume | computed | PASS |
| Overall size | 116.0 × 116.0 × 140.0 mm | computed | PASS |
| Thinnest feature | 0.80 mm | heuristic | PASS |
| Parts do not overlap when assembled | 0 mm³ | computed | PASS |
| Smallest gap between parts | 0.50 mm | computed | PASS |
| O-ring in its groove: contact fit | 0 mm | computed | PASS |
| O-ring squeeze: press fit | 0.23 mm | computed | PASS |
| 6000 on the input journal: contact fit | 0 mm | computed | PASS |
| 6201 on the output journal: contact fit | 0 mm | computed | PASS |
| 6001 on the output journal: contact fit | 0 mm | computed | PASS |
| Spacer on the 6201 inner ring: contact fit | 0 mm | computed | PASS |
| Spacer on the 6001 inner ring: contact fit | 0 mm | computed | PASS |
| Sun 1 / planet 1.1 mesh: contact fit | 0.04 mm | computed | PASS |
| Ring 1 / planet 1.1 mesh: contact fit | 0.03 mm | computed | PASS |
| Sun 2 / planet 2.1 mesh: contact fit | 0.04 mm | computed | PASS |
| Ring 2 / planet 2.1 mesh: contact fit | 0.03 mm | computed | PASS |
| Dowel 1.1 in the carrier: press fit | 0.00 mm gap | computed | PASS |
| Dowel 2.1 in the carrier: press fit | 0.00 mm gap | computed | PASS |
| Planet 1.1 on its dowel: contact fit | 0.01 mm | computed | PASS |
| Planet 2.1 on its dowel: contact fit | 0.01 mm | computed | PASS |
| Sun 1 / planet 1.2 mesh: contact fit | 0.04 mm | computed | PASS |
| Ring 1 / planet 1.2 mesh: contact fit | 0.03 mm | computed | PASS |
| Sun 2 / planet 2.2 mesh: contact fit | 0.04 mm | computed | PASS |
| Ring 2 / planet 2.2 mesh: contact fit | 0.03 mm | computed | PASS |
| Dowel 1.2 in the carrier: press fit | 0.00 mm gap | computed | PASS |
| Dowel 2.2 in the carrier: press fit | 0.00 mm gap | computed | PASS |
| Planet 1.2 on its dowel: contact fit | 0.01 mm | computed | PASS |
| Planet 2.2 on its dowel: contact fit | 0.01 mm | computed | PASS |
| Sun 1 / planet 1.3 mesh: contact fit | 0.04 mm | computed | PASS |
| Ring 1 / planet 1.3 mesh: contact fit | 0.03 mm | computed | PASS |
| Sun 2 / planet 2.3 mesh: contact fit | 0.04 mm | computed | PASS |
| Ring 2 / planet 2.3 mesh: contact fit | 0.03 mm | computed | PASS |
| Dowel 1.3 in the carrier: press fit | 0.00 mm gap | computed | PASS |
| Dowel 2.3 in the carrier: press fit | 0.00 mm gap | computed | PASS |
| Planet 1.3 on its dowel: contact fit | 0.01 mm | computed | PASS |
| Planet 2.3 on its dowel: contact fit | 0.01 mm | computed | PASS |
| Input shaft moves freely | 0 mm³ at 97 positions | computed | PASS |
| Stage 1 carrier moves freely | 0 mm³ at 77 positions | computed | PASS |
| Output shaft moves freely | 0 mm³ at 13 positions | computed | PASS |
| Stage 1 planet 1 spin moves freely | 0 mm³ at 129 positions | computed | PASS |
| Stage 1 planet 2 spin moves freely | 0 mm³ at 129 positions | computed | PASS |
| Stage 1 planet 3 spin moves freely | 0 mm³ at 129 positions | computed | PASS |
| Stage 2 planet 1 spin moves freely | 0 mm³ at 129 positions | computed | PASS |
| Stage 2 planet 2 spin moves freely | 0 mm³ at 129 positions | computed | PASS |
| Stage 2 planet 3 spin moves freely | 0 mm³ at 129 positions | computed | PASS |
| Assembly checks finished in their time budget | 202.9 s of 600 s | computed | PASS |
| Re-imported in FreeCAD | valid · Δ 0.000% volume | computed | PASS |

Bought parts: 4 x M4 x 35 socket screw (ISO 4762); 3 x M3 x 6 socket screw (ISO 4762).

</details>

### Pan-tilt head

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/showcase-pan-tilt-head-dark.svg">
    <img src="docs/readme/showcase-pan-tilt-head-light.svg" width="828" alt="Pan-tilt head, drawn from the CAD kernel's meshes: 13 parts, 235.0 × 110.0 × 248.5 mm, pulling apart along each part's explode offset. Proof sheet: 8 of 8 requirements proved (r36).">
  </picture>
</p>

**Proof sheet: 8 of 8 requirements proved (r36)** · checks: 19 of 19 pass · 13 parts · 235.0 × 110.0 × 248.5 mm · [`showcase/pan-tilt-head/`](showcase/pan-tilt-head/)

<details>
<summary>The brief, the proof sheet, the 34 features and every check</summary>

**The brief.** A two-axis pan-tilt head driven by two NEMA 17 steppers (31 mm square bolt pattern, Ø22 pilot): the pan motor under the base deck drives the yoke spindle through a beam coupling, the spindle runs in two 608 bearings in a ribbed column and is held by a DIN 705 collar; the tilt cradle runs on Ø8 trunnions in a 608 in each ribbed yoke arm and is driven by the second NEMA 17 through a beam coupling. Cable channels run through the base deck, the yoke plate and up both arms.

**Proof sheet.** Each requirement of the brief, measured by the kernel on the solid of r36, with the feature that must meet it:

| Requirement | Feature | Measured | Tolerance | Evidence | Status |
|---|---|---|---|---|---|
| 4 x Ø3.4 mm on a Ø43.84 mm bolt circle | Pan motor mount (NEMA 17) | 4 x Ø3.4 on Ø43.841 | ±0.1 mm | computed | PASS |
| 4 x Ø3.4 mm on a Ø43.84 mm bolt circle | Tilt motor mount (NEMA 17) | 4 x Ø3.4 on Ø43.841 | ±0.1 mm | computed | PASS |
| 4 x Ø22 mm bore | Trunnion bearing seats (2 x 608) | 4 x Ø22 | ±0.1 mm | computed | PASS |
| 13 separate part(s) | Machined edge breaks | 13 solid(s) | exact | computed | PASS |
| Ø22 mm cylinder | Base housing | Ø22 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø8 mm cylinder | Base housing | Ø8 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø22.2 mm cylinder | Base housing | Ø22.2 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø18 mm cylinder | Base housing | Ø18 mm (nearest) | ±0.1 mm | computed | PASS |

**Features**, in build order, with the parameters each one reads (value and provenance):

| Feature | Parameters |
|---|---|
| Base housing | `base_d` 110 mm (assumed), `bay_h` 44 mm (assumed), `deck_t` 6 mm (assumed), `wall` 4 mm (assumed) |
| Spindle column | `boss_d` 40 mm (assumed), `column_cylinder_height_offset` 0.2 mm (assumed), `column_pos_z_offset` 0.2 mm (assumed) |
| Column gussets | `boss_d` 40 mm (assumed), `gussets_extrude_amount` 2 mm (assumed), `gussets_range_count` 4  (assumed), `gussets_rot_z_angle_offset` 90 deg (assumed), `gussets_value` 34 mm (assumed), `gussets_value_2` 30 mm (assumed), `gussets_value_offset` 1 mm (assumed) |
| Pan motor mount (NEMA 17) | `deck_t` 6 mm (assumed), `pan_mount_rot_x_angle` 180 deg (assumed) |
| Coupling bore | `cav_d` 24 mm (assumed), `column_bore_lo_offset` 2.2 mm (assumed) |
| Spindle bearing seats (2 x 608) | `column_seats_cylinder_height` 6 mm (assumed), `column_seats_cylinder_radius` 8 mm (assumed), `column_seats_pos_z_offset` 0.5 mm (assumed), `column_seats_rot_x_angle` 180 deg (assumed) |
| Cover screw bosses | `base_bosses_cylinder_height_offset` 0.2 mm (assumed), `base_bosses_cylinder_radius` 5.5 mm (assumed), `base_bosses_pos_x_offset` 4 mm (assumed), `base_bosses_pos_y_offset` 4 mm (assumed), `base_bosses_range_count` 4  (assumed), `base_d` 110 mm (assumed), `bay_h` 44 mm (assumed), `wall` 4 mm (assumed) |
| Cover screw threads (M4) | `base_d` 110 mm (assumed), `base_taps_r_offset` 4 mm (assumed), `base_taps_range_count` 4  (assumed), `base_taps_rot_x_angle` 180 deg (assumed), `wall` 4 mm (assumed) |
| Cable passages | `base_cable_cylinder_height` 20 mm (assumed), `base_cable_cylinder_height_offset` 2 mm (assumed), `base_cable_cylinder_radius` 5 mm (assumed), `base_cable_cylinder_radius_2` 6 mm (assumed), `base_cable_pos_x_offset` 34 mm (assumed), `base_cable_pos_y_offset` 34 mm (assumed), `base_cable_pos_z_offset` 1 mm (assumed), `base_cable_pos_z_offset_2` 14 mm (assumed), `base_cable_rot_z_angle` 22.5 deg (assumed), `base_d` 110 mm (assumed), `deck_t` 6 mm (assumed) |
| Bottom cover | `base_d` 110 mm (assumed), `cover_t` 5 mm (assumed) |
| Cover screw counterbores | `base_d` 110 mm (assumed), `cover_holes_r_offset` 4 mm (assumed), `cover_holes_range_count` 4  (assumed), `cover_holes_rot_x_angle` 180 deg (assumed), `cover_t` 5 mm (assumed), `wall` 4 mm (assumed) |
| Pan motor (NEMA 17) | `pan_motor_rot_x_angle` 180 deg (assumed) |
| Pan bearings (608-2Z) | placed from the features before it |
| Yoke plate and spindle | `plate_t` 10 mm (assumed), `plate_w` 56 mm (assumed), `yoke_cylinder_height` 0.6 mm (assumed), `yoke_cylinder_height_offset` 0.2 mm (assumed), `yoke_cylinder_radius` 6 mm (assumed), `yoke_cylinder_radius_2` 4 mm (assumed), `yoke_rectanglerounded_radius` 12 mm (assumed) |
| Arms | `arm_t` 8 mm (assumed), `arm_top_w` 40 mm (assumed), `arms_prof_offset` 0.2 mm (assumed), `arms_prof_offset_2` 0.2 mm (assumed), `plate_w` 56 mm (assumed) |
| Arm ribs | `arm_ribs_top_offset` 4 mm (assumed), `arm_ribs_value` 1 mm (assumed), `arm_ribs_value_2` -1 mm (assumed), `arm_ribs_yz_plate_arg2_offset` 0.2 mm (assumed), `arm_top_w` 40 mm (assumed), `rib_h` 6 mm (assumed) |
| Arm root gussets | `arm_gussets_extrude_amount` 2 mm (assumed), `arm_gussets_l` 20 mm (assumed), `arm_gussets_pts_offset` 0.2 mm (assumed), `arm_gussets_pts_offset_2` 0.2 mm (assumed), `arm_gussets_value` 1 mm (assumed), `arm_gussets_value_2` -1 mm (assumed), `arm_gussets_value_offset` 5 mm (assumed), `arm_gussets_value_offset_2` 5 mm (assumed), `arm_gussets_xa_offset` 0.2 mm (assumed), `plate_w` 56 mm (assumed) |
| Tilt drive housing | `boss_d` 40 mm (assumed), `tilt_housing_box_height` 42 mm (assumed), `tilt_housing_box_length` 6 mm (assumed), `tilt_housing_box_width` 42 mm (assumed), `tilt_housing_safe_fillet_arg3` 4 mm (assumed) |
| Tilt motor mount (NEMA 17) | placed from the features before it |
| Tilt coupling bore | `cav_d` 24 mm (assumed) |
| Trunnion bearing seats (2 x 608) | placed from the features before it |
| Arm cable channels | `arm_channels_box_height_offset` 2 mm (assumed), `arm_channels_box_height_offset_2` 0.5 mm (assumed), `arm_channels_box_length` 10 mm (assumed), `arm_channels_box_length_2` 3.1 mm (assumed), `arm_channels_box_width_offset` 2 mm (assumed), `arm_channels_pos_x_offset` 12 mm (assumed), `arm_channels_pos_z_offset` 1 mm (assumed), `arm_channels_pos_z_offset_2` 0.5 mm (assumed), `arm_channels_top_offset` 6 mm (assumed), `arm_channels_value_offset` 0.1 mm (assumed), `arm_channels_value_offset_2` 3 mm (assumed), `arm_top_w` 40 mm (assumed), `chan_w` 6 mm (assumed), `plate_t` 10 mm (assumed) |
| Spindle collar (DIN 705 8) | placed from the features before it |
| Pan coupling (beam, 5-8) | placed from the features before it |
| Tilt bearings (608-2Z) | `tilt_bearings_pos_x_offset` 7 mm (assumed), `tilt_bearings_pos_x_offset_2` 7 mm (assumed), `tilt_bearings_pos_z` -7 mm (assumed), `tilt_bearings_rot_y_angle` -90 deg (assumed) |
| Cradle | `cheek_t` 8 mm (assumed), `cradle_d` 70 mm (assumed), `cradle_t` 8 mm (assumed), `drop` 60 mm (assumed) |
| Trunnions | placed from the features before it |
| Camera slot and pockets | `cradle_d` 70 mm (assumed), `cradle_slot_box_height_offset` 2 mm (assumed), `cradle_slot_box_height_offset_2` 2 mm (assumed), `cradle_slot_box_length` 6.5 mm (assumed), `cradle_slot_box_length_2` 30 mm (assumed), `cradle_slot_box_width` 24 mm (assumed), `cradle_slot_box_width_offset` 24 mm (assumed), `cradle_slot_cylinder_height_offset` 2 mm (assumed), `cradle_slot_cylinder_radius` 3.25 mm (assumed), `cradle_slot_pos_x_offset` 34 mm (assumed), `cradle_slot_pos_y_offset` 12 mm (assumed), `cradle_slot_pos_z_offset` 1 mm (assumed), `cradle_slot_pos_z_offset_2` 1 mm (assumed), `cradle_slot_value` -1 mm (assumed), `cradle_slot_value_2` 1 mm (assumed), `cradle_slot_value_3` -1 mm (assumed), `cradle_slot_value_4` 1 mm (assumed), `cradle_t` 8 mm (assumed), `drop` 60 mm (assumed) |
| Tilt coupling (beam, 5-8) | `tilt_coupling_rot_y_angle` -90 deg (assumed) |
| Tilt motor (NEMA 17) | placed from the features before it |
| Base edge breaks | `base_d` 110 mm (assumed), `edge` 1 mm (assumed) |
| Arm edge rounds | `arm_rounds_safe_fillet_arg3` 2.5 mm (assumed) |
| Cradle corner rounds | `cradle_d` 70 mm (assumed), `cradle_rounds_safe_fillet_arg3` 6 mm (assumed), `cradle_t` 8 mm (assumed), `drop` 60 mm (assumed) |
| Machined edge breaks | `edge_breaks_safe_chamfer_arg3` 0.6 mm (assumed) |

**Derived values**, computed from the parameters:

| Value | | How |
|---|---|---|
| Cradle swing radius | 69.462 mm | hypot(drop, depth / 2) |
| Cradle swing clearance to the yoke plate | 30.538 mm | axis height - swing radius |
| Tilt axis height above the bench | 227.5 mm | stack of the base, column and yoke |
| NEMA 17 hole circle | 43.841 mm | 31 mm square x sqrt 2 |

**Every check** at r36:

| Check | Value | Evidence | Status |
|---|---|---|---|
| 13 valid parts | 13 solids | computed | PASS |
| Export mesh is closed | 79,550 triangles | computed | PASS |
| STL matches the CAD solid | 0.022% volume | computed | PASS |
| Overall size | 235.0 × 110.0 × 248.5 mm | computed | PASS |
| Thinnest feature | 0.80 mm | heuristic | PASS |
| Parts do not overlap when assembled | 0 mm³ | computed | PASS |
| Smallest gap between parts | 0.50 mm | computed | PASS |
| Spindle in the lower 608: contact fit | 0 mm | computed | PASS |
| Spindle in the upper 608, yoke on its inner ring: contact fit | 0 mm | computed | PASS |
| Collar under the lower 608: contact fit | 0 mm | computed | PASS |
| Coupling on the pan motor shaft: contact fit | 0 mm | computed | PASS |
| Pan motor pilot in the deck: contact fit | 0 mm | computed | PASS |
| Left trunnion in its 608: contact fit | 0 mm | computed | PASS |
| Right trunnion in its 608: contact fit | 0 mm | computed | PASS |
| Coupling on the tilt motor shaft: contact fit | 0 mm | computed | PASS |
| Pan moves freely | 0 mm³ at 160 positions | computed | PASS |
| Tilt moves freely | 0 mm³ at 119 positions | computed | PASS |
| Assembly checks finished in their time budget | 69.8 s of 300 s | computed | PASS |
| Re-imported in FreeCAD | valid · Δ 0.012% volume | computed | PASS |

Bought parts: 4 x M3 x 8 socket screw (ISO 4762); 4 x M3 x 8 socket screw (ISO 4762); 4 x M4 x 8 socket screw (ISO 4762).

</details>

### Precision bench vise

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/showcase-precision-vise-dark.svg">
    <img src="docs/readme/showcase-precision-vise-light.svg" width="828" alt="Precision bench vise, drawn from the CAD kernel's meshes: 9 parts, 311.5 × 122.0 × 94.0 mm, pulling apart along each part's explode offset. Proof sheet: 6 of 6 requirements proved (r29).">
  </picture>
</p>

**Proof sheet: 6 of 6 requirements proved (r29)** · checks: 16 of 16 pass · 9 parts · 311.5 × 122.0 × 94.0 mm · [`showcase/precision-vise/`](showcase/precision-vise/)

<details>
<summary>The brief, the proof sheet, the 24 features and every check</summary>

**The brief.** A precision bench vise with 90 mm jaws and 0.5 to 80 mm opening: a Tr16x4 lead screw (ISO 2904, 4 mm lead) turns in a 6002 bearing (15 x 32 x 9) in the end block, held by a DIN 705 collar, and drives a replaceable nut under the moving jaw; the moving jaw is guided by a tongue in a T-slot and held down by the nut's flange under the ways; both jaws carry replaceable jaw plates on ISO 10642 M6 countersunk screws; a crank handle on a 14 mm hex.

**Proof sheet.** Each requirement of the brief, measured by the kernel on the solid of r29, with the feature that must meet it:

| Requirement | Feature | Measured | Tolerance | Evidence | Status |
|---|---|---|---|---|---|
| M16x4 thread | Lead screw | 137 helical face(s) at Ø16 | ±0.1 mm | heuristic | PASS |
| Ø32 mm bore | Screw bearing seat (6002) | Ø32 mm (nearest) | ±0.1 mm | computed | PASS |
| 9 separate part(s) | Machined edge breaks | 9 solid(s) | exact | computed | PASS |
| Ø32 mm cylinder | Body | Ø32 mm (nearest) | ±0.1 mm | computed | PASS |
| M16x4 thread | Nut thread (Tr16x4) | 137 helical face(s) at Ø16 | ±0.1 mm | heuristic | PASS |
| M16x4 thread | Lead-screw thread (Tr16x4) | 137 helical face(s) at Ø16 | ±0.1 mm | heuristic | PASS |

**Features**, in build order, with the parameters each one reads (value and provenance):

| Feature | Parameters |
|---|---|
| Body | `end_t` 25 mm (assumed), `end_x` 200 mm (assumed), `jaw_w` 90 mm (assumed), `way_z` 40 mm (assumed) |
| T-slot and screw channel | `end_x` 200 mm (assumed), `slot_w` 30 mm (assumed), `under_w` 44 mm (assumed), `way_z` 40 mm (assumed) |
| Fixed jaw | `jaw_w` 90 mm (assumed), `way_z` 40 mm (assumed) |
| Fixed jaw back rake | `fixed_rake_extrude_amount_offset` 2 mm (assumed), `fixed_rake_pos_y_offset` 1 mm (assumed), `fixed_rake_rot_x_angle` 90 deg (assumed), `jaw_w` 90 mm (assumed) |
| Screw bearing seat (6002) | `end_t` 25 mm (assumed), `end_x` 200 mm (assumed), `screw_seat_rot_y_angle` -90 deg (assumed), `screw_z` 19 mm (assumed) |
| Base flange | `end_t` 25 mm (assumed), `end_x` 200 mm (assumed), `jaw_w` 90 mm (assumed), `lugs_box_height` 12 mm (assumed), `lugs_box_length_offset` 16 mm (assumed), `lugs_box_width_offset` 32 mm (assumed), `lugs_pos_x` 8 mm (assumed), `lugs_pos_y_offset` 16 mm (assumed), `lugs_safe_chamfer_arg3` 1.5 mm (assumed), `lugs_safe_fillet_arg3` 10 mm (assumed) |
| Clamp slots | `end_t` 25 mm (assumed), `end_x` 200 mm (assumed), `jaw_w` 90 mm (assumed), `lug_slots_box_height` 14 mm (assumed), `lug_slots_box_length` 14 mm (assumed), `lug_slots_box_width` 16 mm (assumed), `lug_slots_cylinder_height` 14 mm (assumed), `lug_slots_cylinder_radius` 7 mm (assumed), `lug_slots_pos_y_offset` 12 mm (assumed), `lug_slots_pos_y_offset_2` 4 mm (assumed), `lug_slots_pos_z` -1 mm (assumed), `lug_slots_pos_z_2` -1 mm (assumed), `lug_slots_value` 40 mm (assumed), `lug_slots_value_2` -1 mm (assumed), `lug_slots_value_3` 1 mm (assumed), `lug_slots_value_offset` 40 mm (assumed) |
| Fixed jaw plate screws (M6) | `fixed_taps_rot_y_angle` 90 deg (assumed), `fixed_taps_value_offset` 18 mm (assumed), `fixed_taps_value_offset_2` 18 mm (assumed), `jaw_h` 40 mm (assumed), `jaw_w` 90 mm (assumed) |
| Moving jaw | `guide_gap` 0.1 mm (assumed), `jaw_w` 90 mm (assumed), `slot_w` 30 mm (assumed) |
| Moving jaw back rake | `jaw_w` 90 mm (assumed), `moving_rake_extrude_amount_offset` 2 mm (assumed), `moving_rake_pos_y_offset` 1 mm (assumed), `moving_rake_rot_x_angle` 90 deg (assumed) |
| Moving jaw plate screws (M6) | `jaw_h` 40 mm (assumed), `jaw_w` 90 mm (assumed), `moving_taps_rot_y_angle` -90 deg (assumed), `moving_taps_value_offset` 18 mm (assumed), `moving_taps_value_offset_2` 18 mm (assumed) |
| Lead-screw nut with hold-down flange | `nut_value_offset` 1 mm (assumed), `nut_value_offset_2` 0.5 mm (assumed), `slot_w` 30 mm (assumed), `under_w` 44 mm (assumed) |
| Jaw screws (4 x M5) | `jaw_screws_value` -11 mm (assumed), `jaw_screws_value_2` 11 mm (assumed), `jaw_screws_value_offset` 8 mm (assumed), `jaw_screws_value_offset_2` 24 mm (assumed) |
| Nut thread (Tr16x4) | `nut_thread_rot_y_angle` -90 deg (assumed), `screw_z` 19 mm (assumed), `thread_play` 0.15 mm (assumed) |
| Thread relief counterbores | `screw_z` 19 mm (assumed) |
| Fixed jaw plate | `plate_t` 8 mm (assumed) |
| Moving jaw plate | placed from the features before it |
| Lead screw | `end_x` 200 mm (assumed), `screw_extrude_amount_offset` 0.1 mm (assumed), `screw_pos_x_offset` 0.1 mm (assumed), `screw_regularpolygon_radius` 7 mm (assumed), `screw_regularpolygon_side_count` 6  (assumed), `screw_safe_chamfer_arg3` 1 mm (assumed), `screw_z` 19 mm (assumed), `thread_play` 0.15 mm (assumed) |
| Lead-screw thread (Tr16x4) | `screw_z` 19 mm (assumed), `thread_play` 0.15 mm (assumed) |
| Screw bearing 6002-2Z | `end_x` 200 mm (assumed), `screw_bearing_pos_z` -9 mm (assumed), `screw_bearing_rot_y_angle` -90 deg (assumed), `screw_z` 19 mm (assumed) |
| Thrust collar (DIN 705 15) | `screw_z` 19 mm (assumed) |
| Crank handle | `handle_box_height` 62 mm (assumed), `handle_box_length` 10 mm (assumed), `handle_box_width` 12 mm (assumed), `handle_pos_x_offset` 2 mm (assumed), `handle_pos_x_offset_2` 42 mm (assumed), `handle_pos_x_offset_3` 0.5 mm (assumed), `handle_pos_z_offset` 8 mm (assumed), `handle_pos_z_offset_2` 66 mm (assumed), `handle_regularpolygon_radius` 7.05 mm (assumed), `handle_regularpolygon_side_count` 6  (assumed), `handle_sphere_radius` 9 mm (assumed), `screw_z` 19 mm (assumed) |
| Edge chamfers | `edge` 1 mm (assumed), `edges_safe_chamfer_arg3` 0.5 mm (assumed), `jaw_h` 40 mm (assumed), `jaw_w` 90 mm (assumed) |
| Machined edge breaks | `edge_breaks_hw_offset` 0.5 mm (assumed), `edge_breaks_safe_chamfer_arg3` 0.6 mm (assumed), `edge_breaks_safe_chamfer_arg3_2` 0.6 mm (assumed), `under_w` 44 mm (assumed) |

**Derived values**, computed from the parameters:

| Value | | How |
|---|---|---|
| Jaw travel per turn | 4 mm | pitch x starts (Tr16x4) |
| Turns from closed to the largest opening | 20  | largest opening / lead |
| Thread lead angle | 5.197 deg | atan(lead / (pi d2)), d2 = d - P/2 |
| Self-locking margin (friction angle - lead angle, mu 0.15 assumed) | 3.631 deg | atan(mu / cos 15 deg) - lead angle; > 0 holds under load |
| Thread pitch diameter d2 | 14 mm | ISO 2904: d - P/2 |

**Every check** at r29:

| Check | Value | Evidence | Status |
|---|---|---|---|
| 9 valid parts | 9 solids | computed | PASS |
| Export mesh is closed | 121,834 triangles | computed | PASS |
| STL matches the CAD solid | 0.001% volume | computed | PASS |
| Overall size | 311.5 × 122.0 × 94.0 mm | computed | PASS |
| Thinnest feature | 0.90 mm | heuristic | PASS |
| Parts do not overlap when assembled | 0 mm³ | computed | PASS |
| Smallest gap between parts | 0.05 mm | computed | PASS |
| Tr16x4 in the nut: thread fit | 0.02 mm | computed | PASS |
| Tr16x4 in the nut: thread engages | 3017.2 mm³ engaged, 3.18 mm deep over 46.0 mm | computed | PASS |
| Screw journal in the 6002: contact fit | 0 mm | computed | PASS |
| Moving jaw on the ways: contact fit | 0 mm | computed | PASS |
| Nut flange under the ways: slip fit | 0.10 mm | computed | PASS |
| Lead screw turn moves freely | 0 mm³ at 97 positions | computed | PASS |
| Jaw travel moves freely | 0 mm³ at 33 positions | computed | PASS |
| Assembly checks finished in their time budget | 26.1 s of 300 s | computed | PASS |
| Re-imported in FreeCAD | valid · Δ 0.000% volume | computed | PASS |

Bought parts: 4 x M6 x 16 countersunk screw (ISO 10642); 4 x M5 x 50 socket screw (ISO 4762).

</details>

<!-- showcase:end -->

<a id="new-in-12"></a>
## New in 1.2

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-intel-dark.svg">
    <img src="docs/readme/feature-intel-light.svg" width="414" alt="Design intelligence: the critique of the gusseted bracket in five parts; the safe fix root_r = 2 raises its score from 96.2 to 97.8 and can be undone. 12 design rules with their sources; preflight catches 20 of 20 of each new mistake, with 0 false alarms on 67 exemplars.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-modules-dark.svg">
    <img src="docs/readme/feature-modules-light.svg" width="414" alt="The module mirror: each module's files with their size and SHA-256, the Stable, Preview and Dev update channels and rollback.">
  </picture>
</p>

| | |
|---|---|
| **Design intelligence** | Twelve design rules, each with its source, checked on the design's parameters. A critique in five parts (manufacturability, strength, aesthetics, editability, ergonomics) ranks fixes; a safe fix is applied as one revision and undone rule by rule. Intent edits ("taller", "stronger", "lighter") keep the ratios and leave the fits alone. A failing fillet, chamfer, boolean, loft or shell gets the known rewrites tried. Design tables make a checked family of variants, and any design can be explained in words. Preflight catches 20 of 20 of each new mistake before the kernel runs, with 0 false alarms on 67 exemplars ([benchmark](docs/benchmarks/design-intel.md)). |
| **One feature per operation, every value a parameter** | A feature makes one operation. Preflight warns when one joins several, and one edit splits it, accepted only when the solid stays the same. Sizes, offsets, angles, counts and radii an agent writes become parameters named after the feature. |
| **Engineering engines on the solid** | Strength studies with a stated error and named singularities; drawings with ISO 286 fits, GD&T and STEP with PMI; 3-axis CNC toolpaths run on a stock model; manufacturability with fixes proved by checking again; sheet metal with flat patterns; cost per process from sourced rates; tolerance stack-ups found through the mates; inverse design and topology optimisation written back as features; lattices, displacement textures, scan checks and process meshes. |
| **Parts from the makers' own drawings** | Steppers, rails, T-slot, boards, servos, fans and switches as parametric parts whose every number names its datasheet and the date it was read, placed on a picked hole or face in one action, and a flat pattern checked against a cut service's dated rule tables. |
| **Edits on the part** | Drag a face, move, rotate or scale with the gizmo, or type a dimension on the model: each is one revision written into the design's code, refused with the reason when the design cannot take it. |
| **Modules pinned from Form Studio's own mirror** | Every module, program and data file installs at the version it was tested with, checked by SHA-256. A daily compatibility watch runs each new upstream release through the adapters; setup lists what you have and what you need, checks its health and repairs it, and updates come in Stable, Preview and Dev channels with rollback. |
| **A release you can check** | A nightly run of the suite on macOS, Windows and Linux, a release gate, signed build provenance and an SBOM on every download. |
| **177 MCP tools** | Five new ones: `design_rules`, `intent_edit`, `repair_feature`, `design_table` and `explain_design`. |

Every change is in the [changelog](CHANGELOG.md#120-2026-11-29).

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/steps-1-dark.svg">
    <img src="docs/readme/steps-1-light.svg" width="414" alt="1, Describe: words, a photo, a sketch, a part or a link. 2, Build: your agent writes real parametric CAD, and it grows in front of you.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/steps-2-dark.svg">
    <img src="docs/readme/steps-2-light.svg" width="414" alt="3, Review: every revision is checked on the solid itself; 5 of 5 checks pass on the planetary gear stage. 4, Make: STEP for CAD and CNC, meshes for renders, your slicer if you print.">
  </picture>
</p>

Form Studio sits between your agent and the CAD kernel and keeps the record of what was designed, checked and released. Every number carries how it is known, every revision is kept, and an output is current only when it exists under the hash of its inputs, so a changed clearance invalidates exactly what depends on it.

<details>
<summary><b>What runs where</b></summary>
<br>

```mermaid
flowchart LR
  you(["You: words, a photo,<br/>a sketch, a part, a link"]) --> agent["Your agent<br/>app, model API or local model"]
  agent -- "177 MCP tools · form CLI" --> engine["Form Studio engine<br/>parameters with provenance<br/>revisions · hashed outputs"]
  engine --> kernel["CAD kernel<br/>B-rep solids, feature by feature"]
  kernel --> checks["Checks<br/>solid · mesh · fits · joints"]
  checks --> release{{"You approve<br/>files frozen with SHA-256"}}
  release --> out["STEP · STL · OBJ · GLB<br/>renders · your slicer"]
  classDef datum fill:#3ee6ff,stroke:#0b0b0c,color:#0b0b0c
  classDef plate fill:#19191a,stroke:#2f2f31,color:#f4f3f1
  class release datum
  class agent,engine,kernel,checks,out plate
```

| Principle | What it means |
|---|---|
| **Local** | Form Studio never uploads your files on its own. With a cloud AI agent, the conversation and the renders you share go to that agent's provider. |
| **A person releases** | Agents propose and build; only you approve the files. |
| **Every number says how it is known** | Computed, heuristic, modelled, simulated, measured or assumed. |
| **Nothing exists only in the window** | Every action is also a `form` command and an MCP tool. |

More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
</details>

## The workspace

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/building-dark.svg">
    <img src="docs/readme/building-light.svg" width="828" alt="The Form Studio 1.2.0 workspace, drawn, while a design builds: a sensor case, line 6 of the tree, Board screw holes, being built. The part stands with its size so far on dimension lines; the features built so far are solid and the rest of the design is a faint plot. The tree lists the 13 features in build order.">
  </picture>
</p>

Work on a design follows four modes: **Design** (features and parameters), **Check** (every check and study with its evidence), **Make** (approval, the released files and the routes to make the part) and **Document** (drawings, parts lists, instructions and reports). The **Bench** lists every study, route and document of the design with its state, its number and the word that says how that number is known; the pane beside the part is the Bench's chapter for the mode you are in.

| | |
|---|---|
| **Results on the part** | Select a row and its result is drawn on the design from the file its engine stored: the stress field with its peak, held faces and loads, singular zones hatched; manufacturability per face with each fix previewed as a ghost; CNC toolpaths with a timeline and the simulated stock; bends folding flat and back; motion over its cycle with the smallest gap; the tolerance loop's faces; the drawing sheet, whose dimensions you type over. A strip under the part gives the scale, how the result is known and what it does not tell. |
| **Analysis maps and shading** | Zebra stripes, curvature (mean, Gaussian or largest) and draft against a pull direction with a threshold, computed from the B-rep, each legend stating its limits. Five shadings: Studio, Clay, Technical with hidden edges dashed, X-ray and Silhouette. A hatched section cap, before and after on the stage, and a view cube with all 26 views. |
| **Change it where it stands** | Drag a face or a round feature's handle and the part rebuilds in the kernel as it moves; move, rotate and scale with the gizmo, written into the design; type the value while you drag; double-click an overall dimension on the model and type the size, and Form Studio solves the parameter that sets it. Each is one revision, refused with the reason when the design cannot take it. |
| **A card for every feature** | Fillets, chamfers, holes, patterns, shells, extrudes, cuts, revolves, sweeps, lofts, ribs, mirrors and drafts open as property cards. Extrude and cut take end conditions (blind, through all, up to next, up to a face or a vertex, offset, mid-plane, a second direction, draft, thin wall), previewed in the kernel with the change in volume, then OK or Cancel. |
| **Every number editable** | Sizes, offsets, angles, counts and radii an agent writes become parameters named after the feature, and a code feature's card shows each operation's numbers. One feature makes one operation, and a click picks one part alone, then its feature, its face and its edge. |
| **Knowledge** | The Overview's Knowledge page keeps what the design is, its notes, decisions and open questions, each with its evidence, and requirements, a PRD, an FMEA or a design review from templates. Your agent reads it in every conversation. |
| **A first run that builds something** | Welcome, the agent to start with, 3D models or 3D printing, then three parts to try, each a real brief built in the kernel, and a guided first edit. |

More in [docs/APP.md](docs/APP.md).

## Design

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-start-dark.svg">
    <img src="docs/readme/feature-start-light.svg" width="414" alt="Start from anything: words, a photo with a coin for scale, a sketch with real dimensions, a STEP, STL or 3MF part, a PDF drawing or a link, in one composer.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-shape-dark.svg">
    <img src="docs/readme/feature-shape-light.svg" width="414" alt="Shapes, not just boxes: an ergonomic mouse shell, 64.1 × 118.6 × 38.0 mm, lofted through rounded sections and hollowed to an even 1.8 mm wall, with a thumb scoop, split buttons and a wheel slot.">
  </picture>
</p>

Start from words, a photo with a card or coin for scale, a sketch with real dimensions, a part to design around, a PDF drawing or a link. For a new idea the agent proposes several genuinely different concepts, each a real CAD model, and you pick one. When a number decides the fit, it asks you to measure it and shows where. The result is a parametric design, not a frozen mesh: every face belongs to a named feature, and every parameter has a unit, a range and a source.

**Design intelligence** reviews what was built. Twelve design rules, each with its source, are checked on the design's parameters; a score covers manufacturability, strength proxies, aesthetics and editability, and the fixes are ranked as edits you can apply as one revision and undo rule by rule. Say "taller", "stronger" or "lighter" and the change keeps the design's ratios and leaves its fits alone. A failing fillet, chamfer, boolean, loft or shell gets the known rewrites tried for it, a design table makes a checked family of variants, and any design can be explained in words. The [benchmark](docs/benchmarks/design-intel.md) runs it on 57 exemplars.

## Engineer

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-gears-dark.svg">
    <img src="docs/readme/feature-gears-light.svg" width="414" alt="Mechanisms that mesh: the planetary gear stage seen from above, turning with the carrier held: sun 12, planets 18, ring 48 teeth; 1 : 5 with the ring held, 1 : 4 reversed with the carrier held.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-move-dark.svg">
    <img src="docs/readme/feature-move-light.svg" width="414" alt="Assemblies that move: the hinged box's lid swings on the lid hinge from 0 to 110 degrees; the lid hinge moves freely, 0 mm³ at 107 positions.">
  </picture>
</p>

Agents design with engineering parts that carry their sources: ISO 273 screw clearances, heat-set insert pockets, nut traps, bearing seats, printable threads and involute gears. Assemblies are declared as parts, joints and mates; every joint is swept through its range and checked for collisions, with Assembled and Exploded views and assembly instructions as a PDF. Constraints refuse impossible combinations with the feature, the parameters and a way forward, and an optimiser finds the best values under the requirements you state.

The **parts catalogue** carries maker hardware from the makers' own drawings: NEMA 8 to 23 steppers, T-slot profiles with their nuts and brackets, miniature linear rails, bearings and idlers, single-board computers and microcontroller boards, servos, fans, micro switches, buttons and DC jacks. Each is a parametric model whose every number names the datasheet, where on it and the date it was read; see it over its mating cut, and place it on a picked hole or face in one action, with the cut made, the part in the parts list and the fit checked ([docs/PARTS_CATALOGUE.md](docs/PARTS_CATALOGUE.md)).

Under the design, the engineering engines run on the solid itself: strength studies with a stated error and named singularities, engineering drawings with ISO 286 fits and GD&T, STEP with PMI, tolerance stack-ups found through the mates, inverse design and topology optimisation written back as features, lattices, calculators that write the part, mass properties from the B-rep and motion studies.

Bring a circuit board (a `.kicad_pcb` board file or IDF) and the agent makes an enclosure around it: standoffs on its mounting holes, openings aligned to its connectors, a lid with a lip. The board is checked against the enclosure on the solids at every revision, so a moved connector or a taller part shows up as a failed check; with the Board module installed, its DRC and ERC run on the board and it writes the fab files ([docs/BOARDS.md](docs/BOARDS.md)).

A library of design helpers gives the agent proven building blocks for mechanisms (hinges, snap fits, bayonets, ratchets, cams, gear trains and planetary sets), for surfaces (lofts, sweeps, shells and variable fillets), for organic forms (helmet shells, grips, handles) and for texture (knurls and embossed patterns on the solid itself, fine grain as a mesh texture), each with typed fallbacks and a clear error when a value cannot work.

## Reconstruct

Bring the part you already have, from whatever program or scanner made it: STEP, IGES, STL, OBJ, 3MF, PLY, glTF, Collada, VRML, VTK, a point cloud (XYZ, PTS, LAS, E57), a DXF or SVG drawing, or a zip of them. A board, a phone or a motor becomes a reference the design is built around, with clearance cut from the real geometry. A photo of a broken part with a card or coin beside it starts **Replace a broken part**: sizes estimated from the photo stay *assumed* until you measure the ones that decide the fit, then the agent designs the replacement and strengthens it where it broke.

Whatever you bring is assessed first. **Triage** reads a mesh, a STEP, a photo, a sketch, a PDF, a link or plain words, says what it is and takes the right route by itself; `form triage FILE` prints the same assessment in a terminal. A mesh is repaired on a copy (sliver triangles, flipped faces, small holes, flat openings, loose debris; every repair is listed and no vertex is moved) and classed mechanical, organic or mixed from its own surface.

| What you bring | What it becomes |
|---|---|
| A mechanical part that closes | Parametric CAD, verified against the mesh |
| A smooth closed sculpt | A surface body: NURBS faces over a cage you can edit, with STEP |
| A scan or sculpt with fine detail, handles or many triangles | A mesh body with Scale and Flat base, into which exact CAD features are cut |
| Several closed bodies | One design, one part per body |
| A surface that does not close | A reference to design around; nothing is guessed |

**Make editable** turns a mechanical mesh or scan into CAD you can change: it always builds an exact solid from the triangles, then fits planes, cylinders, cones, spheres and tori where the surface allows and, for a part that is one extrusion or one revolution, rebuilds the profile, holes and patterns as parameters. A report gives the two-sided deviation, the volume change and how much of the area became parametric; anything that does not fit within tolerance stays exact rather than being guessed.

## Review

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-proof-dark.svg">
    <img src="docs/readme/feature-proof-light.svg" width="414" alt="The proof sheet of a bolted flange: the bore, the boss and the wall thickness pass; 4 x Ø5.2 mm on a Ø60 mm bolt circle fails, because the holes were made Ø5. One edit op, set_param hole_d = 5.2, rebuilds the holes, and all 4 requirements pass at r02.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-proved-dark.svg">
    <img src="docs/readme/feature-proved-light.svg" width="414" alt="Proved on the solid: 7 of 8 checks pass on the planetary gearbox and one asks for a look; 7 computed and 1 heuristic.">
  </picture>
</p>

**The proof sheet.** The numbers in a brief (sizes, hole counts and diameters, a bolt circle, wall thickness, threads, the number of parts) become requirements with a tolerance and a source. An audit refuses a brief whose numbers cannot all hold, before any code. After each build the kernel measures every requirement on the solid and marks it PASS, FAIL or UNPROVEN, with the feature that must meet it; a failing row blocks release.

Every revision is checked on the B-rep and its mesh: a valid solid, a closed export mesh, the STL against the CAD volume, the STEP re-imported in FreeCAD, fits, joints and loads. Each result says whether it was computed, a stated rule of thumb or a model. Compare any two revisions on the solids themselves, branch, keep variants, and go back at any point. Only a person approves a release, and its files are frozen with their hashes and a report of every check. For the part you made, a test plan says what to measure, with which instrument and limits, and the results report holds only what was measured: it is never a pass while anything is unchecked. **Scan check** measures a 3D scan of the made part against the design: aligned, its signed deviation drawn on the part, the regions beyond the tolerance, fitted spheres, cylinders and planes with their uncertainties, and the scan's accuracy kept assumed until you give it ([docs/SCAN_CHECK.md](docs/SCAN_CHECK.md)). Designs and conversations are backed up on a schedule to a folder you choose, or a Git repository you own.

## Make it

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-slicer-dark.svg">
    <img src="docs/readme/feature-slicer-light.svg" width="414" alt="Your slicer, if you print: one layer of the planetary gearbox, its ring, gears and carrier laid out on the plate, drawn line type by line type from the slicer's G-code by the Slicing module, with a slicer for most printers and one each for Bambu, Prusa, QIDI, Elegoo and Snapmaker printers.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-release-dark.svg">
    <img src="docs/readme/feature-release-light.svg" width="414" alt="Release what you approved: STEP, STL, OBJ and GLB of the planetary gear stage with their SHA-256 hashes.">
  </picture>
</p>

One design, the output you need:

| Output | What you get |
|---|---|
| **CAD exchange** | STEP from the B-rep, re-imported in FreeCAD as a check; a native FreeCAD PartDesign feature tree (sketches, pads, holes, fillets, patterns, a spreadsheet of the parameters) with editable history, recomputed in FreeCAD and checked against the solid; and OpenSCAD designs welcome as a source. |
| **CNC, laser and moulding** | Mark a design *Just a 3D model* for its process: its thinnest feature is compared with what that process can make, and no print checks get in the way. Give it an engineering material (aluminium 6061 or 7075, steel, stainless, brass, titanium, woods, POM and more) for its look and its computed mass. 3-axis toolpaths and G-code run on a stock model that measures gouge and leftover; manufacturability for CNC, moulding and printing comes with fixes that are proved by checking again; and cost per process comes from sourced, dated rates. |
| **Sheet metal and cut services** | Bent parts from flanges, hems and reliefs, a flat pattern DXF proved by folding back, and a preflight against a cut service's dated rule tables per material and thickness, each row ✅, ❌ or ❓ with its page and date. Nothing is uploaded and nothing is ordered. |
| **Textures** | Knurl, hex, leather, wood, carbon, brick, Voronoi or any grayscale image as one feature with two parameters: the STEP keeps the smooth solid, the meshes carry the texture, and every result is audited closed with no crossing triangles ([docs/TEXTURES.md](docs/TEXTURES.md)). |
| **Process meshes** | Watertight, sliver-free meshes of the solid at a target edge length, with min angle, aspect, slivers and deviation from the surface stated beside the kernel's own tessellation ([docs/MESHING.md](docs/MESHING.md)). |
| **Renders and the web** | OBJ and GLB, four-view sheets, turntable videos and photoreal renders in Blender. |
| **Game engines (Beta)** | Four levels of detail inside triangle budgets, UVs, baked textures and collision, for Unreal, Unity, Godot and glTF. Every asset passes its technical checks; visual quality is still improving. |
| **3D printing (optional)** | Your own slicer with your printer's presets, slices played back layer by layer, every printer you have compared, fits modelled against your printer's accuracy. Turn it on when you print; it stays out of the way when you do not. |

Also in Form Studio: makers' generators for name tags, lithophanes, Gridfinity bins, knobs, hooks, hinged boxes, threaded jars and spur gears in one click, automatic refinement you can undo change by change, a switch in Settings for every engine you install, concepts that come back as several genuinely different designs, screw bosses and snap-fit hooks placed with a click, text on any flat face, what changed between two revisions on the solids, assembly instructions as a PDF and turntable videos. All of it is in the [changelog](CHANGELOG.md) and [docs/FEATURES.md](docs/FEATURES.md).

> [!NOTE]
> Nothing on this page is mocked up. The showcase drawings are the kernel's own meshes from the export files in [`showcase/`](showcase/), drawn by [`scripts/readme_showcase.py`](scripts/readme_showcase.py), and every value beside them is read from those files. The other pictures come from a fresh run of the engine by [`scripts/readme_art.py`](scripts/readme_art.py): two designs written as parametric CAD code in [`scripts/readme_designs/`](scripts/readme_designs), built through the same `create_design` tool an agent calls; the checks, ratios, G-code layer, joint sweep and file hashes are what that run produced.

## Install

Download the app for your platform and open it. The first start installs what is missing (the standard-parts libraries, an agent and its sign-in, and a slicer only if you print), one click of consent each, in its own window.

The first start asks what you want to make and installs only that: mechanical parts, an agent, photoreal renders, CAD exchange, mesh to CAD, or 3D printing. Turn any of them on later in Settings › Set up for.

**Modules come from Form Studio's own mirror, at the version it was tested with.** Every file a module or program uses is listed in a lock that ships with the app, with its size and SHA-256, and installs from the mirror into Form Studio's own folder, never a system folder and without administrator rights; a copy you installed yourself can run instead. A daily compatibility watch runs every new release of each program through Form Studio's adapters on macOS, Windows and Linux, and Settings › Modules says on each row whether the version that runs is known to work ([Compatibility](https://kaizensx.github.io/form-studio/compat/)). Settings › Setup & Updates measures this computer, lists what you have and what you need for what you make, sets it all up in one click, checks the health of what is installed with Repair, and takes app updates in Stable, Preview or Dev channels, applied on restart with one-click rollback ([docs/SETUP_AND_UPDATES.md](docs/SETUP_AND_UPDATES.md)).

<details>
<summary><b>macOS</b> &nbsp;·&nbsp; Apple silicon and Intel</summary>
<br>

Download [`FORM-macos-arm64.zip`](https://github.com/kaizensx/form-studio/releases/latest/download/FORM-macos-arm64.zip) or [`FORM-macos-x64.zip`](https://github.com/kaizensx/form-studio/releases/latest/download/FORM-macos-x64.zip), unzip it, then right-click **Form Studio.app** › **Open** the first time. Or from a terminal:

```bash
curl -LsSf https://raw.githubusercontent.com/kaizensx/form-studio/main/install.sh | sh
form app
```
</details>

<details>
<summary><b>Windows</b> &nbsp;·&nbsp; 10 and 11</summary>
<br>

Download [`FORM-windows-x64.zip`](https://github.com/kaizensx/form-studio/releases/latest/download/FORM-windows-x64.zip), unzip it and run `FORM.exe`; in SmartScreen choose **More info** › **Run anyway**. Or from a terminal:

```powershell
uv tool install --python 3.12 "form-studio[all] @ git+https://github.com/kaizensx/form-studio"
form app
```
</details>

<details>
<summary><b>Linux</b> &nbsp;·&nbsp; x64</summary>
<br>

Download [`FORM-linux-x64.tar.gz`](https://github.com/kaizensx/form-studio/releases/latest/download/FORM-linux-x64.tar.gz), unpack it and run `FORM/FORM`. Or from a terminal:

```bash
curl -LsSf https://raw.githubusercontent.com/kaizensx/form-studio/main/install.sh | sh
form app
```
</details>

Every release ships with `SHA256SUMS`, signed build provenance and an SBOM, and is published only when its commit passes the release gate ([docs/RELEASING.md](docs/RELEASING.md)). The [Status page](https://kaizensx.github.io/form-studio/status/) shows the latest versions, the last nightly run per system and the mirror's health.

## Use it from your agent

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-talk-dark.svg">
    <img src="docs/readme/feature-talk-light.svg" width="414" alt="Talk to any model. Agent apps: Claude Code, Codex, Gemini CLI, Cursor CLI, OpenCode, Qwen Code, GitHub Copilot CLI. Model APIs: Anthropic, OpenAI, Gemini, OpenRouter, Mistral, xAI, DeepSeek, Groq. Local: Ollama, LM Studio, llama.cpp.">
  </picture>
</p>

Form Studio is an MCP server. Add it once and your agent can design, check, review and prepare a release from its own window while the open app follows along. `form setup` finds the agents on your computer and writes the entry for you.

<details>
<summary><b>Claude Code</b></summary>
<br>

```bash
claude mcp add --scope user form -- form-mcp
```

Twenty design skills (intake, parametric design, industrial design, assemblies and mechanisms, remodel from mesh, strength studies, design review and more) install as a plugin:

```bash
claude plugin marketplace add kaizensx/form-studio
claude plugin install form@form-studio
```
</details>

<details>
<summary><b>Codex</b></summary>
<br>

```bash
codex mcp add form -- form-mcp
```
</details>

<details>
<summary><b>Gemini CLI</b> &nbsp;·&nbsp; <code>~/.gemini/settings.json</code></summary>
<br>

```json
{ "mcpServers": { "form": { "command": "form-mcp" } } }
```
</details>

<details>
<summary><b>Cursor</b> &nbsp;·&nbsp; <code>~/.cursor/mcp.json</code></summary>
<br>

```json
{ "mcpServers": { "form": { "command": "form-mcp" } } }
```
</details>

<details>
<summary><b>Claude Desktop and any other MCP client</b></summary>
<br>

```json
{ "mcpServers": { "form": { "command": "form-mcp" } } }
```
</details>

Agents follow the same rules as the app: units in millimetres, preview before commit, provenance kept honest, and no release without a person. The guide for coding agents is [AGENTS.md](AGENTS.md); every tool is in [docs/MCP.md](docs/MCP.md).

## Headless

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-headless-dark.svg">
    <img src="docs/readme/feature-headless-light.svg" width="414" alt="Everything headless: form state planetary-gearbox prints the design as JSON, with every parameter's provenance and every check.">
  </picture>
</p>

Every action is a `form` command that prints JSON, and every MCP tool can be called as `form tool NAME '{json}'`.

```bash
form start --text "a planetary stage, 1:5, on a 5 mm shaft" --purpose model    # start from words
form start --text "a hook for my headphones under the desk" --photo desk.jpg    # from words and a photo
form start --blank --name "Bracket"                                             # a blank design to shape
form state bracket                                                              # every parameter with its provenance, every check
form commit bracket wall=3 --expect-head 4                                      # a new revision, rebuilt and checked
form diff bracket 3 4 --png diff.png                                            # what changed in the solid
form triage scan.stl                                                            # what a file is, and the route it takes
form tool get_project '{"project": "bracket"}'                                  # any MCP tool, from the shell
```

| | |
|---|---|
| **Every command** | [docs/CLI.md](docs/CLI.md) |
| **177 MCP tools** | [docs/MCP.md](docs/MCP.md) |
| **How the engine is built** | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| **Strength studies and their verification** | [docs/STRENGTH.md](docs/STRENGTH.md) |
| **Engineering calculators and their verification** | [docs/CALCULATORS.md](docs/CALCULATORS.md) |
| **CNC toolpaths and their stock simulation** | [docs/CAM.md](docs/CAM.md) |
| **Print physics: orientation, strength as printed, warp risk** | [docs/PRINT_PHYSICS.md](docs/PRINT_PHYSICS.md) |
| **Inverse design and topology optimisation, with their verification** | [docs/OPTIMISATION.md](docs/OPTIMISATION.md) |
| **Cost per process, with sourced rates** | [docs/COST.md](docs/COST.md) |
| **Tolerance stack-up and its verification** | [docs/TOLERANCES.md](docs/TOLERANCES.md) |
| **Lattices and TPMS infill, with their verification** | [docs/LATTICES.md](docs/LATTICES.md) |
| **Displacement textures as a feature** | [docs/TEXTURES.md](docs/TEXTURES.md) |
| **Process-grade meshes with their quality numbers** | [docs/MESHING.md](docs/MESHING.md) |
| **Scan check: a scan against the design** | [docs/SCAN_CHECK.md](docs/SCAN_CHECK.md) |
| **A profile from a photo, and four-bar synthesis** | [docs/PHOTO_AND_LINKAGES.md](docs/PHOTO_AND_LINKAGES.md) |
| **Manufacturability, with proved fixes** | [docs/MANUFACTURABILITY.md](docs/MANUFACTURABILITY.md) |
| **Sheet metal, flat patterns and service preflight** | [docs/SHEET_METAL.md](docs/SHEET_METAL.md) |
| **Parts from the makers' own drawings** | [docs/PARTS_CATALOGUE.md](docs/PARTS_CATALOGUE.md) |
| **Makers' generators: name tags, lithophanes, bins, jars, gears** | [docs/MAKERS.md](docs/MAKERS.md) |
| **Design intelligence benchmark** | [docs/benchmarks/design-intel.md](docs/benchmarks/design-intel.md) |
| **Setup, modules and updates** | [docs/SETUP_AND_UPDATES.md](docs/SETUP_AND_UPDATES.md) |
| **Releases and supported versions** | [docs/RELEASING.md](docs/RELEASING.md) |

## Community

**[Join the Form Studio Discord](https://discord.gg/b6ZgyndkmS)**: help, the things people made, ideas and every release as it ships.

| | |
|---|---|
| **[Q&A](https://github.com/kaizensx/form-studio/discussions/categories/q-a)** | How to do something, or help with setup. |
| **[Agents and models](https://github.com/kaizensx/form-studio/discussions/categories/agents-models)** | Which agents and models design well, and how to connect them. |
| **[Ideas](https://github.com/kaizensx/form-studio/discussions/categories/ideas)** | Talk an idea through before it becomes a feature request. |
| **[Show and tell](https://github.com/kaizensx/form-studio/discussions/categories/show-and-tell)** | The things you made, and how they came out. |
| **[Printers and slicers](https://github.com/kaizensx/form-studio/discussions/categories/printers-slicers)** | Presets, filaments and slicer questions, answered by people who print. |

**Contributing.** Design helpers, agent integrations, software adapters and measured results are all welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Branch from `dev` and open the pull request against it.

**Security.** Report a vulnerability privately as described in [SECURITY.md](SECURITY.md). [Code of Conduct](CODE_OF_CONDUCT.md) · [Support](SUPPORT.md) · [Changelog](CHANGELOG.md)

## Licence

Form Studio is MIT licensed, except the folder [`form/recon/cadfit/`](form/recon/cadfit/PERMISSION.md), which is under its own licence (CC BY-NC 4.0, non-commercial). The Gridfinity system was created by Zack Freedman and SKÅDIS is a product of IKEA; the Gridfinity and pegboard parts Form Studio makes follow their published dimensions and are not affiliated with either.

[Open-source licences](THIRD_PARTY_NOTICES.md)
