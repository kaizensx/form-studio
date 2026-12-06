<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/banner.png">
    <img src="docs/readme/banner-light.png" width="828" alt="Form Studio. Describe anything. The open-source AI CAD studio. AGPL-3.0, macOS, Windows, Linux. Beside it, the two-stage planetary gearbox pulled apart, drawn as CAD.">
  </picture>
</p>

<p align="center"><b>Describe a part or a product. An agent writes it as parametric CAD, and Form Studio checks it on the solid.</b><br>
Open source, AGPL-3.0 licensed, on your own computer: macOS, Windows and Linux.</p>

<p align="center">
  <a href="https://github.com/kaizensx/form-studio/releases/latest/download/FORM-macos-arm64.zip"><img src="docs/readme/download-macos-arm64.svg" width="168" height="56" alt="Download for macOS, Apple silicon"></a>
  <a href="https://github.com/kaizensx/form-studio/releases/latest/download/FORM-macos-x64.zip"><img src="docs/readme/download-macos-x64.svg" width="168" height="56" alt="Download for macOS, Intel"></a>
  <a href="https://github.com/kaizensx/form-studio/releases/latest/download/FormStudio-windows-x64-setup.exe"><img src="docs/readme/download-windows-x64.svg" width="168" height="56" alt="Download for Windows, x64"></a>
  <a href="https://github.com/kaizensx/form-studio/releases/latest/download/FORM-linux-x64.tar.gz"><img src="docs/readme/download-linux-x64.svg" width="168" height="56" alt="Download for Linux, x64"></a>
</p>

<p align="center">
  <sub><a href="https://github.com/kaizensx/form-studio/releases/latest"><b>Form Studio 1.2</b></a>: parametric CAD from words, sketches, photos and meshes, proved on the solid &nbsp;·&nbsp; <a href="#form-studio-12">What it does</a> &nbsp;·&nbsp; <a href="CHANGELOG.md">Changelog</a> &nbsp;·&nbsp; <a href="https://kaizensx.github.io/form-studio/#try">Try it in your browser</a> &nbsp;·&nbsp; <a href="https://kaizensx.github.io/form-studio/#tour">A tour of the app</a> &nbsp;·&nbsp; <a href="https://kaizensx.github.io/form-studio/#faq">Questions</a> &nbsp;·&nbsp; <a href="https://kaizensx.github.io/form-studio/docs/">Docs</a> &nbsp;·&nbsp; <a href="https://discord.gg/b6ZgyndkmS">Discord</a></sub>
</p>

<p align="center">
  <a href="https://github.com/kaizensx/form-studio/actions/workflows/ci.yml?query=branch%3Amain"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/kaizensx/form-studio/ci.yml?branch=main&label=CI&style=flat-square"></a>
  <a href="https://github.com/kaizensx/form-studio/actions/workflows/codeql.yml"><img alt="CodeQL" src="https://img.shields.io/github/actions/workflow/status/kaizensx/form-studio/codeql.yml?branch=main&label=CodeQL&style=flat-square"></a>
  <a href="https://scorecard.dev/viewer/?uri=github.com/kaizensx/form-studio"><img alt="OpenSSF Scorecard" src="https://img.shields.io/ossf-scorecard/github.com/kaizensx/form-studio?label=OpenSSF%20Scorecard&style=flat-square"></a>
  <a href="https://github.com/kaizensx/form-studio/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/kaizensx/form-studio?label=release&style=flat-square"></a>
  <a href="https://github.com/kaizensx/form-studio/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/kaizensx/form-studio/total?style=flat-square"></a>
  <a href="LICENSE"><img alt="AGPL-3.0 licence" src="https://img.shields.io/github/license/kaizensx/form-studio?label=licence&style=flat-square"></a>
  <a href="https://github.com/kaizensx/form-studio/discussions"><img alt="Discussions" src="https://img.shields.io/github/discussions/kaizensx/form-studio?style=flat-square"></a>
  <a href="https://github.com/sponsors/kaizensx"><img alt="Sponsor" src="https://img.shields.io/badge/sponsor-GitHub%20Sponsors-db61a2?logo=githubsponsors&logoColor=white&style=flat-square"></a>
</p>

**Form Studio is an open-source CAD studio for AI agents.** Type what you need, drop a photo or a sketch, or bring a part. The agent of your choice writes a parametric design as code, and the CAD kernel builds it as a B-rep solid while you watch: features you can click, parameters you can change, and every revision checked on the solid itself. Take it out as STEP for your CAD program or a CNC shop, as meshes for renders and the web, or to your own slicer if you print. Everything runs on your computer.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/numbers-1-dark.svg">
    <img src="docs/readme/numbers-1-light.svg" width="414" alt="183 MCP tools for any agent. 28 design skills your agent loads.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/numbers-2-dark.svg">
    <img src="docs/readme/numbers-2-light.svg" width="414" alt="18 agent apps, model APIs and local models. 0 uploads of your files by Form Studio on its own.">
  </picture>
</p>

## Designed in Form Studio

Six multi-part designs made in Form Studio's own engine, the way an agent works: a brief whose numbers become requirements, a feature plan, the first feature, then one feature per edit, then the parts, joints, mates and explode offsets, then the exports and the checks. Three are engineering assemblies (a gearbox, a pan-tilt head, a bench vise) and three are consumer products (headphones, a mechanical keyboard, a desk lamp). Each drawing is the kernel's own meshes, drawn as the app draws them (light-grey parts in the dark theme, each part in its design colour in the light theme), pulling apart along each part's declared explode offset. Every value below is read from the files the engine exported into [`showcase/`](showcase/); [`scripts/readme_showcase.py`](scripts/readme_showcase.py) draws the pictures and writes this section from them. All six are 3D models, not prints: nothing here was made or measured physically ([what each folder holds and what the checks show](showcase/README.md)).

<!-- showcase:start (scripts/readme_showcase.py writes this section) -->
<table>
<tr>
<td width="33%" valign="top">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="docs/readme/showcase-planetary-gearbox-dark.svg">
<img src="docs/readme/showcase-planetary-gearbox-light.svg" width="100%" alt="Two-stage planetary gearbox, drawn from the CAD kernel's meshes: 25 parts, 116.0 × 116.0 × 140.0 mm, pulling apart along each part's explode offset. Proof sheet: 9 of 9 requirements proved (r41).">
</picture>
<br><b>Two-stage planetary gearbox</b><br>
<sub>9 of 9 proved · 49 of 49 checks · <a href="showcase/planetary-gearbox/">files</a></sub>
</td>
<td width="33%" valign="top">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="docs/readme/showcase-headphones-dark.svg">
<img src="docs/readme/showcase-headphones-light.svg" width="100%" alt="Over-ear headphones, drawn from the CAD kernel's meshes: 19 parts, 247.6 × 92.0 × 234.8 mm, pulling apart along each part's explode offset. Proof sheet: 3 of 3 requirements proved (r20).">
</picture>
<br><b>Over-ear headphones</b><br>
<sub>3 of 3 proved · 26 of 26 checks · <a href="showcase/headphones/">files</a></sub>
</td>
<td width="33%" valign="top">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="docs/readme/showcase-keyboard-65-dark.svg">
<img src="docs/readme/showcase-keyboard-65-light.svg" width="100%" alt="65 percent mechanical keyboard, drawn from the CAD kernel's meshes: 153 parts, 331.2 × 121.9 × 34.1 mm, pulling apart along each part's explode offset. Proof sheet: 4 of 4 requirements proved (r34).">
</picture>
<br><b>65 percent mechanical keyboard</b><br>
<sub>4 of 4 proved · 235 of 235 checks · <a href="showcase/keyboard-65/">files</a></sub>
</td>
</tr>
<tr>
<td width="33%" valign="top">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="docs/readme/showcase-desk-lamp-dark.svg">
<img src="docs/readme/showcase-desk-lamp-light.svg" width="100%" alt="Articulated desk lamp, drawn from the CAD kernel's meshes: 14 parts, 429.6 × 161.0 × 318.4 mm, pulling apart along each part's explode offset. Proof sheet: 4 of 4 requirements proved (r28).">
</picture>
<br><b>Articulated desk lamp</b><br>
<sub>4 of 4 proved · 18 of 18 checks · <a href="showcase/desk-lamp/">files</a></sub>
</td>
<td width="33%" valign="top">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="docs/readme/showcase-pan-tilt-head-dark.svg">
<img src="docs/readme/showcase-pan-tilt-head-light.svg" width="100%" alt="Pan-tilt head, drawn from the CAD kernel's meshes: 13 parts, 235.0 × 110.0 × 248.5 mm, pulling apart along each part's explode offset. Proof sheet: 8 of 8 requirements proved (r37).">
</picture>
<br><b>Pan-tilt head</b><br>
<sub>8 of 8 proved · 19 of 19 checks · <a href="showcase/pan-tilt-head/">files</a></sub>
</td>
<td width="33%" valign="top">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="docs/readme/showcase-precision-vise-dark.svg">
<img src="docs/readme/showcase-precision-vise-light.svg" width="100%" alt="Precision bench vise, drawn from the CAD kernel's meshes: 9 parts, 311.5 × 122.0 × 94.0 mm, pulling apart along each part's explode offset. Proof sheet: 6 of 6 requirements proved (r30).">
</picture>
<br><b>Precision bench vise</b><br>
<sub>6 of 6 proved · 16 of 16 checks · <a href="showcase/precision-vise/">files</a></sub>
</td>
</tr>
</table>

<details>
<summary><b>Two-stage planetary gearbox</b>: the brief, the proof sheet, the 36 features and every check</summary>

**The brief.** A two-stage planetary gearbox, 25:1, machined aluminium housing and steel gears: input pinion shaft on a 6000 bearing in an O-ring sealed input cover, two planetary stages with three planets each, caged carriers on pressed dowels, keyed Ø12 output shaft on a 6201 and a 6001 bearing, and a mounting flange with 4 x Ø6.6 on a 100 mm bolt circle.

**Proof sheet.** Each requirement of the brief, measured by the kernel on the solid of r41, with the feature that must meet it:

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

**Every check** at r41:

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
| Stage 1 carrier moves freely | 0 mm³ at 59 positions | computed | PASS |
| Output shaft moves freely | 0 mm³ at 13 positions | computed | PASS |
| Stage 1 planet 1 spin moves freely | 0 mm³ at 129 positions | computed | PASS |
| Stage 1 planet 2 spin moves freely | 0 mm³ at 129 positions | computed | PASS |
| Stage 1 planet 3 spin moves freely | 0 mm³ at 129 positions | computed | PASS |
| Stage 2 planet 1 spin moves freely | 0 mm³ at 129 positions | computed | PASS |
| Stage 2 planet 2 spin moves freely | 0 mm³ at 129 positions | computed | PASS |
| Stage 2 planet 3 spin moves freely | 0 mm³ at 129 positions | computed | PASS |
| Assembly checks finished in their time budget | 236.1 s of 600 s | computed | PASS |
| Re-imported in FreeCAD | valid · Δ 0.000% volume | computed | PASS |

Bought parts: 4 x M4 x 35 socket screw (ISO 4762); 3 x M3 x 6 socket screw (ISO 4762).

</details>

<details>
<summary><b>Over-ear headphones</b>: the brief, the proof sheet, the 15 features and every check</summary>

**The brief.** Wireless over-ear headphones of original design: sculpted ear cups lofted through soft superellipse sections with an inlaid cap and a shadow gap, pillow ear cushions, a baffle and driver inside each cup, a power button and a USB-C port in the right cup, cups that tilt in arc yokes, sliders for size, fold hinges at the headband ends, and a lofted headband with a soft pad.

**Proof sheet.** Each requirement of the brief, measured by the kernel on the solid of r20, with the feature that must meet it:

| Requirement | Feature | Measured | Tolerance | Evidence | Status |
|---|---|---|---|---|---|
| 19 separate part(s) | Edge rounds | 19 solid(s) | exact | computed | PASS |
| Ø40 mm boss | Driver | Ø40 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø3.1 mm bore | Yoke pivot holes | Ø3.1 mm (nearest) | ±0.1 mm | computed | PASS |

**Features**, in build order, with the parameters each one reads (value and provenance):

| Feature | Parameters |
|---|---|
| Ear cup shell | `cup_d` 28 mm (assumed), `cup_h` 92 mm (assumed), `cup_n` 2.6  (assumed), `cup_w` 76 mm (assumed), `tilt` 8 deg (assumed), `wall` 2.2 mm (assumed) |
| Baffle ledge | `cup_h` 92 mm (assumed), `cup_n` 2.6  (assumed), `cup_w` 76 mm (assumed), `ledge_extrude_amount` 1.2 mm (assumed), `ledge_extrude_amount_2` 1.2 mm (assumed), `ledge_pos_z` 2.8 mm (assumed), `wall` 2.2 mm (assumed) |
| Yoke pivot holes | `pivot_holes_cylinder_height_offset` 20 mm (assumed), `pivot_holes_cylinder_radius` 1.55 mm (assumed) |
| Cap | `cap_gap` 0.8 mm (assumed), `cap_value_offset` 0.685 mm (assumed), `cap_value_offset_2` 0.685 mm (assumed), `cup_d` 28 mm (assumed), `cup_h` 92 mm (assumed), `cup_w` 76 mm (assumed) |
| Baffle | `baffle_cylinder_height` 10 mm (assumed), `baffle_cylinder_height_2` 10 mm (assumed), `baffle_cylinder_radius` 18 mm (assumed), `baffle_cylinder_radius_2` 1.2 mm (assumed), `baffle_extrude_amount` 2 mm (assumed), `baffle_pos_x_offset` 28 mm (assumed), `baffle_pos_y_offset` 20 mm (assumed), `baffle_pos_z` 0.8 mm (assumed), `baffle_range_count` 3  (assumed), `cup_h` 92 mm (assumed), `cup_n` 2.6  (assumed), `cup_w` 76 mm (assumed), `wall` 2.2 mm (assumed) |
| Driver | `driver_cylinder_height` 1.8 mm (assumed), `driver_cylinder_height_2` 6.4 mm (assumed), `driver_cylinder_height_3` 8 mm (assumed), `driver_cylinder_radius` 20 mm (assumed), `driver_cylinder_radius_2` 17.4 mm (assumed), `driver_cylinder_radius_3` 11 mm (assumed), `driver_pos_z` -1 mm (assumed), `driver_pos_z_2` -1 mm (assumed), `driver_pos_z_3` 0.7 mm (assumed), `driver_pos_z_4` 7 mm (assumed) |
| Cushion | `cup_h` 92 mm (assumed), `cup_n` 2.6  (assumed), `cup_w` 76 mm (assumed), `cushion_t` 22 mm (assumed), `ear_h` 62 mm (assumed), `ear_w` 46 mm (assumed) |
| Power button and port | `controls_cylinder_height` 12 mm (assumed), `controls_cylinder_radius` 0.75 mm (assumed), `controls_extrude_amount` 14 mm (assumed), `controls_extrude_amount_2` 12 mm (assumed), `controls_plane_origin` 30 mm (assumed), `controls_plane_origin_2` -14 mm (assumed), `controls_plane_origin_3` -50 mm (assumed), `controls_plane_x_dir` 1 mm (assumed), `controls_plane_x_dir_2` 1 mm (assumed), `controls_plane_z_dir` 1 mm (assumed), `controls_plane_z_dir_2` 1 mm (assumed), `controls_pos_x_offset` 8 mm (assumed), `controls_pos_z` -50 mm (assumed), `controls_xm_offset` 12 mm (assumed) |
| Power button | `button_extrude_amount` 4.4 mm (assumed), `button_plane_origin` 33.2 mm (assumed), `button_plane_origin_2` -14 mm (assumed), `button_plane_x_dir` 1 mm (assumed), `button_plane_z_dir` 1 mm (assumed), `button_xm_offset` 12 mm (assumed) |
| Yoke | `cup_n` 2.6  (assumed), `yoke_bosses` 1 mm (assumed), `yoke_bosses_2` -1 mm (assumed), `yoke_box_height` 10 mm (assumed), `yoke_box_length` 8.4 mm (assumed), `yoke_box_width` 3.4 mm (assumed), `yoke_cylinder_height` 5 mm (assumed), `yoke_cylinder_height_2` 8 mm (assumed), `yoke_cylinder_radius` 5.5 mm (assumed), `yoke_cylinder_radius_2` 1.5 mm (assumed), `yoke_e_offset` 2 mm (assumed), `yoke_extrude_amount` 8 mm (assumed), `yoke_pins` 1 mm (assumed), `yoke_pins_2` -1 mm (assumed), `yoke_pos_y_offset` 0.5 mm (assumed), `yoke_pos_y_offset_2` 4.5 mm (assumed), `yoke_pos_z_offset` 1 mm (assumed), `yoke_pos_z_offset_2` 2 mm (assumed), `yoke_range_count` 17  (assumed), `yoke_rise` 52 mm (assumed), `yoke_value_offset` 5 mm (assumed) |
| Slider | `hinge_z` 104 mm (assumed), `slider_box_height_offset` 8.2 mm (assumed), `slider_box_height_offset_2` 2 mm (assumed), `slider_box_length` 8 mm (assumed), `slider_box_width` 3 mm (assumed), `slider_pos_z_offset` 2 mm (assumed), `slider_safe_fillet_arg3` 1 mm (assumed), `yoke_rise` 52 mm (assumed) |
| Hinge block | `hinge_box_height` 15 mm (assumed), `hinge_box_length` 8.4 mm (assumed), `hinge_box_width` 3.4 mm (assumed), `hinge_cylinder_height` 17.6 mm (assumed), `hinge_cylinder_radius` 6 mm (assumed), `hinge_extrude_amount` 15.8 mm (assumed), `hinge_extrude_amount_2` 6.6 mm (assumed), `hinge_pos_z_offset` 22 mm (assumed), `hinge_pos_z_offset_2` 6.6 mm (assumed), `hinge_pos_z_offset_3` 23 mm (assumed), `hinge_safe_fillet_arg3` 2 mm (assumed), `hinge_z` 104 mm (assumed) |
| Headband | `band_rx` 105 mm (assumed), `band_rz` 80 mm (assumed), `band_t` 8 mm (assumed), `band_w` 30 mm (assumed), `headband_box_height` 7 mm (assumed), `headband_box_length` 12 mm (assumed), `headband_cylinder_radius` 6 mm (assumed), `headband_pts` 1 mm (assumed), `headband_pts_2` 1 mm (assumed), `headband_safe_fillet_arg3` 3 mm (assumed), `headband_value` 1 mm (assumed), `headband_value_2` -1 mm (assumed), `headband_value_3` 1 mm (assumed), `headband_value_4` -1 mm (assumed), `headband_w_offset` 9.2 mm (assumed), `headband_yc_offset` 9 mm (assumed), `headband_yc_offset_2` 0.2 mm (assumed), `headband_yc_offset_3` 9.2 mm (assumed), `hinge_z` 104 mm (assumed) |
| Headband pad | `band_pad_inset_offset` 0.6 mm (assumed), `band_pad_inset_offset_2` 5 mm (assumed), `band_pad_pts` 0.55 mm (assumed), `band_pad_pts_10` 0.3 mm (assumed), `band_pad_pts_2` 0.3 mm (assumed), `band_pad_pts_3` 0.88 mm (assumed), `band_pad_pts_4` 0.75 mm (assumed), `band_pad_pts_5` 1 mm (assumed), `band_pad_pts_6` 1 mm (assumed), `band_pad_pts_7` 0.88 mm (assumed), `band_pad_pts_8` 0.75 mm (assumed), `band_pad_pts_9` 0.55 mm (assumed), `band_t` 8 mm (assumed), `band_w` 30 mm (assumed) |
| Edge rounds | `cup_d` 28 mm (assumed), `edge_rounds_value` 0.8 mm (assumed), `edge_rounds_value_2` 0.5 mm (assumed), `edge_rounds_value_3` 0.6 mm (assumed), `edge_rounds_value_4` 0.5 mm (assumed), `edge_rounds_value_5` 0.8 mm (assumed), `edge_rounds_value_6` 0.6 mm (assumed) |

**Derived values**, computed from the parameters:

| Value | | How |
|---|---|---|
| Width over the cups | 247.6 mm | 2 (gap / 2 + cushion + cup depth + cap) |
| Ear opening area | 2436.174 mm2 | superellipse area 4ab G(1+1/n)^2 / G(1+2/n) |

**Every check** at r20:

| Check | Value | Evidence | Status |
|---|---|---|---|
| 19 valid parts | 19 solids | computed | PASS |
| Export mesh is closed | 2,171,776 triangles | computed | PASS |
| STL matches the CAD solid | 0.030% volume | computed | PASS |
| Overall size | 247.6 × 92.0 × 234.8 mm | computed | PASS |
| Thinnest feature | 0.80 mm | heuristic | PASS |
| Parts do not overlap when assembled | 0 mm³ | computed | PASS |
| Smallest gap between parts | 0.05 mm | computed | PASS |
| Slider in the yoke's socket: contact fit | 0 mm | computed | PASS |
| Cap on the cup: contact fit | 0 mm | computed | PASS |
| Baffle on its ledge: contact fit | 0 mm | computed | PASS |
| Driver on the baffle: contact fit | 0 mm | computed | PASS |
| Cushion on the cup's rim: contact fit | 0 mm | computed | PASS |
| Slider in the yoke's socket: contact fit | 0 mm | computed | PASS |
| Cap on the cup: contact fit | 0 mm | computed | PASS |
| Baffle on its ledge: contact fit | 0 mm | computed | PASS |
| Driver on the baffle: contact fit | 0 mm | computed | PASS |
| Cushion on the cup's rim: contact fit | 0 mm | computed | PASS |
| Fold, R moves freely | 0 mm³ at 97 positions | computed | PASS |
| Size slider, R moves freely | 0 mm³ at 81 positions | computed | PASS |
| Cup tilt, R moves freely | 0 mm³ at 9 positions | computed | PASS |
| Fold, L moves freely | 0 mm³ at 97 positions | computed | PASS |
| Size slider, L moves freely | 0 mm³ at 81 positions | computed | PASS |
| Cup tilt, L moves freely | 0 mm³ at 9 positions | computed | PASS |
| Button press moves freely | 0 mm³ at 6 positions | computed | PASS |
| Assembly checks finished in their time budget | 29.7 s of 600 s | computed | PASS |
| Re-imported in FreeCAD | valid · Δ 0.002% volume | computed | PASS |

</details>

<details>
<summary><b>65 percent mechanical keyboard</b>: the brief, the proof sheet, the 24 features and every check</summary>

**The brief.** A gasket-mounted 65 percent mechanical keyboard of original design: 68 keys on a 19.05 mm pitch, a split case (top half and bottom half) with a tucked underside and a crowned top frame, a floating plate on four gasket strips, MX-style switch envelopes on a PCB with a USB-C receptacle, plate stabilisers under the four long keys, sculpted keycaps on a cylindrical row profile, two flip-out feet and two front pads.

**Proof sheet.** Each requirement of the brief, measured by the kernel on the solid of r34, with the feature that must meet it:

| Requirement | Feature | Measured | Tolerance | Evidence | Status |
|---|---|---|---|---|---|
| 153 separate part(s) | Badge | 153 solid(s) | exact | computed | PASS |
| Ø6 mm boss | Alpha keycaps | Ø6 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø2.1 mm bore | Foot pockets | Ø2.1 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø2 mm boss | Flip-out feet | Ø2 mm (nearest) | ±0.1 mm | computed | PASS |

**Features**, in build order, with the parameters each one reads (value and provenance):

| Feature | Parameters |
|---|---|
| Bottom case | `case_bottom_extrude_amount` 30 mm (assumed), `case_bottom_extrude_amount_offset` 4 mm (assumed), `corner_r` 10 mm (assumed), `floor` 6 mm (assumed), `split_z` 16.6 mm (assumed) |
| Gasket ledges | `gasket_w` 4 mm (assumed), `ledges_box_length_offset` 0.5 mm (assumed), `ledges_box_width_offset` 12 mm (assumed), `ledges_pos_x_offset` 0.5 mm (assumed), `ledges_value` 1 mm (assumed), `ledges_value_2` -1 mm (assumed), `ledges_z0_offset` 0.2 mm (assumed) |
| USB-C port | `usb_port_extrude_amount` 40 mm (assumed), `usb_port_plane_origin_offset` -6 mm (assumed), `usb_port_plane_origin_offset_2` 2 mm (assumed), `usb_port_plane_origin_offset_3` 1.63 mm (assumed), `usb_port_plane_x_dir` 1 mm (assumed), `usb_port_plane_z_dir` 1 mm (assumed) |
| Foot pockets | `foot_pockets_box_height` 5.2 mm (assumed), `foot_pockets_box_length` 34 mm (assumed), `foot_pockets_box_width` 18 mm (assumed), `foot_pockets_cylinder_height` 40 mm (assumed), `foot_pockets_cylinder_radius` 1.05 mm (assumed), `foot_pockets_pos_y_offset` 13 mm (assumed), `foot_pockets_pos_z` -1 mm (assumed), `foot_pockets_pos_z_2` 2.1 mm (assumed), `foot_pockets_value_offset` 30 mm (assumed), `foot_pockets_value_offset_2` 30 mm (assumed), `foot_pockets_yp_offset` 10.6 mm (assumed) |
| Front pad recesses | `pad_recesses_cylinder_height` 1.1 mm (assumed), `pad_recesses_cylinder_radius` 6.25 mm (assumed), `pad_recesses_pos_y_offset` 12 mm (assumed), `pad_recesses_pos_z` -0.1 mm (assumed), `pad_recesses_value_offset` 20 mm (assumed), `pad_recesses_value_offset_2` 20 mm (assumed) |
| Badge recess | `badge_recess_extrude_amount` 1 mm (assumed), `badge_recess_plane_origin` 9 mm (assumed), `badge_recess_plane_origin_offset` 0.2 mm (assumed), `badge_recess_plane_x_dir` 1 mm (assumed), `badge_recess_plane_z_dir` -1 mm (assumed) |
| Top case | `corner_r` 10 mm (assumed), `crown_r` 3 mm (assumed), `split_z` 16.6 mm (assumed), `top_z` 24.2 mm (assumed) |
| Key opening with a rounded mouth | `key_opening_value_offset` 0.85 mm (assumed), `key_opening_value_offset_2` 0.85 mm (assumed), `split_z` 16.6 mm (assumed), `top_z` 24.2 mm (assumed) |
| Plate | `plate_rectanglerounded_radius` 3 mm (assumed), `plate_t` 1.5 mm (specified) |
| Switch cutouts | `cutout` 14 mm (specified), `plate_t` 1.5 mm (specified), `switch_cutouts_box_height_offset` 2 mm (assumed), `switch_cutouts_pos_z_offset` 1 mm (assumed) |
| Stabiliser cutouts | `plate_t` 1.5 mm (specified), `stab_cutouts_box_height_offset` 2 mm (assumed), `stab_cutouts_box_length` 7 mm (assumed), `stab_cutouts_box_width` 12.5 mm (assumed), `stab_cutouts_pos_y_offset` 1.9 mm (assumed), `stab_cutouts_pos_z_offset` 1 mm (assumed), `stab_cutouts_value` -1 mm (assumed), `stab_cutouts_value_2` 1 mm (assumed) |
| PCB | `pcb_rectanglerounded_radius` 1.5 mm (assumed), `pcb_rectanglerounded_width_offset` 0.6 mm (assumed), `pcb_t` 1.6 mm (specified), `pcb_value_offset` 4.5 mm (assumed), `pcb_value_offset_2` 1.5 mm (assumed) |
| USB-C receptacle | `receptacle_box_height` 3.26 mm (assumed), `receptacle_box_height_2` 1 mm (assumed), `receptacle_box_length` 8.94 mm (assumed), `receptacle_box_length_2` 7 mm (assumed), `receptacle_box_width` 7.35 mm (assumed), `receptacle_box_width_2` 7 mm (assumed), `receptacle_pos_x_offset` -6 mm (assumed), `receptacle_pos_x_offset_2` -2 mm (assumed), `receptacle_pos_y_offset` 1 mm (assumed), `receptacle_pos_y_offset_2` 7.35 mm (assumed), `receptacle_pos_z_offset` 0.01 mm (assumed), `receptacle_yb_offset` 4.5 mm (assumed) |
| Bottom gaskets | `gasket_t` 2 mm (assumed), `gasket_w` 4 mm (assumed), `gaskets_bottom_rectanglerounded_height_offse` 30 mm (assumed), `gaskets_bottom_rectanglerounded_radius` 1.2 mm (assumed), `gaskets_bottom_value` 1 mm (assumed), `gaskets_bottom_value_2` -1 mm (assumed) |
| Top gaskets | `gasket_t` 2 mm (assumed), `gasket_w` 4 mm (assumed), `gaskets_top_rectanglerounded_height_offset` 30 mm (assumed), `gaskets_top_rectanglerounded_radius` 1.2 mm (assumed), `gaskets_top_value` 1 mm (assumed), `gaskets_top_value_2` -1 mm (assumed) |
| Switches (MX-style envelope) | `cutout` 14 mm (specified), `switches_box_height` 3.6 mm (assumed), `switches_box_height_2` 3.6 mm (assumed), `switches_box_height_offset` 4.95 mm (assumed), `switches_box_height_offset_2` 0.1 mm (assumed), `switches_box_length` 4 mm (assumed), `switches_box_length_2` 1.2 mm (assumed), `switches_box_length_offset` 0.05 mm (assumed), `switches_box_width` 1.2 mm (assumed), `switches_box_width_2` 4 mm (assumed), `switches_box_width_offset` 0.05 mm (assumed), `switches_pos_z_offset` 4.95 mm (assumed), `switches_pos_z_offset_2` 6.5 mm (assumed) |
| Plate stabilisers | `stabilisers_box_height_offset` 0.6 mm (assumed), `stabilisers_box_height_offset_2` 3.3 mm (assumed), `stabilisers_box_height_offset_3` 3.3 mm (assumed), `stabilisers_box_height_offset_4` 3.4 mm (assumed), `stabilisers_box_height_offset_5` 3.6 mm (assumed), `stabilisers_box_height_offset_6` 3.6 mm (assumed), `stabilisers_box_length` 6.9 mm (assumed), `stabilisers_box_length_2` 4 mm (assumed), `stabilisers_box_length_3` 1.2 mm (assumed), `stabilisers_box_width` 12.4 mm (assumed), `stabilisers_box_width_2` 1.2 mm (assumed), `stabilisers_box_width_3` 4 mm (assumed), `stabilisers_cylinder_radius` 0.75 mm (assumed), `stabilisers_k` 1 mm (assumed), `stabilisers_pos_y_offset` 8 mm (assumed), `stabilisers_pos_y_offset_2` 1.9 mm (assumed), `stabilisers_pos_z_offset` 1.6 mm (assumed), `stabilisers_pos_z_offset_2` 0.6 mm (assumed), `stabilisers_pos_z_offset_3` 3.3 mm (assumed), `stabilisers_value` -1 mm (assumed), `stabilisers_value_2` 1 mm (assumed) |
| Alpha keycaps | `cap_gap` 7 mm (assumed), `dish` 0.6 mm (assumed), `h0` 11 mm (assumed), `h1` 9.6 mm (assumed), `h2` 8.8 mm (assumed), `h3` 9.2 mm (assumed), `h4` 9.2 mm (assumed), `t0` 9 deg (assumed), `t1` 5 deg (assumed), `t2` 0 deg (assumed), `t3` -5 deg (assumed), `t4` -7 deg (assumed) |
| Modifier keycaps | placed from the features before it |
| Accent keycaps | placed from the features before it |
| Spacebar | placed from the features before it |
| Flip-out feet | `feet_cylinder_height` 32 mm (assumed), `feet_cylinder_height_2` 37.8 mm (assumed), `feet_cylinder_radius` 1.8 mm (assumed), `feet_cylinder_radius_2` 1 mm (assumed), `feet_extrude_amount` 3.6 mm (assumed), `feet_pos_x_offset` 16 mm (assumed), `feet_pos_x_offset_2` 18.9 mm (assumed), `feet_pos_y_offset` 6 mm (assumed), `feet_pos_z` 0.3 mm (assumed), `feet_pos_z_2` 2.1 mm (assumed), `feet_pos_z_3` 2.1 mm (assumed), `feet_rectanglerounded_height` 12 mm (assumed), `feet_rectanglerounded_radius` 2 mm (assumed), `feet_rectanglerounded_width` 32 mm (assumed), `feet_value_offset` 30 mm (assumed), `feet_value_offset_2` 30 mm (assumed), `feet_yp_offset` 10.6 mm (assumed) |
| Front pads | `pads_cylinder_height` 1.6 mm (assumed), `pads_cylinder_radius` 6 mm (assumed), `pads_pos_y_offset` 12 mm (assumed), `pads_pos_z` -0.6 mm (assumed), `pads_safe_fillet_arg3` 0.5 mm (assumed), `pads_value_offset` 20 mm (assumed), `pads_value_offset_2` 20 mm (assumed) |
| Badge | `badge_extrude_amount` 1 mm (assumed), `badge_plane_origin` 9 mm (assumed), `badge_plane_origin_offset` 0.8 mm (assumed), `badge_plane_x_dir` 1 mm (assumed), `badge_plane_z_dir` 1 mm (assumed) |

**Derived values**, computed from the parameters:

| Value | | How |
|---|---|---|
| Keys | 68  | 65 % layout, 16 u x 5 rows |
| Case width | 331.2 mm | 16 u + 2 (plate margin + 1.6 + wall) |
| Case depth | 121.65 mm | 5 u + 2 (plate margin + 1.6 + wall) |
| Plate top over the PCB | 5 mm | MX-style stack |

**Every check** at r34:

| Check | Value | Evidence | Status |
|---|---|---|---|
| 153 valid parts | 153 solids | computed | PASS |
| Export mesh is closed | 1,729,216 triangles | computed | PASS |
| STL matches the CAD solid | 0.054% volume | computed | PASS |
| Overall size | 331.2 × 121.9 × 34.1 mm | computed | PASS |
| Thinnest feature | 0.85 mm | heuristic | PASS |
| Parts do not overlap when assembled | 0 mm³ | computed | PASS |
| Smallest gap between parts | 0.05 mm | computed | PASS |
| Top case on the bottom case: contact fit | 0 mm | computed | PASS |
| Bottom gasket on its ledge: contact fit | 0 mm | computed | PASS |
| Bottom gasket on its ledge: contact fit | 0 mm | computed | PASS |
| Plate on the bottom gasket: contact fit | 0 mm | computed | PASS |
| Plate on the bottom gasket: contact fit | 0 mm | computed | PASS |
| Top gasket on the plate: contact fit | 0 mm | computed | PASS |
| Top gasket on the plate: contact fit | 0 mm | computed | PASS |
| Top case on the top gasket: contact fit | 0 mm | computed | PASS |
| Top case on the top gasket: contact fit | 0 mm | computed | PASS |
| Pad in its recess: contact fit | 0 mm | computed | PASS |
| Pad in its recess: contact fit | 0 mm | computed | PASS |
| Badge in its recess: contact fit | 0 mm | computed | PASS |
| Keycap Esc on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Esc in the plate: contact fit | 0 mm | computed | PASS |
| Switch Esc on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap 1 on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch 1 in the plate: contact fit | 0 mm | computed | PASS |
| Switch 1 on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap 2 on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch 2 in the plate: contact fit | 0 mm | computed | PASS |
| Switch 2 on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap 3 on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch 3 in the plate: contact fit | 0 mm | computed | PASS |
| Switch 3 on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap 4 on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch 4 in the plate: contact fit | 0 mm | computed | PASS |
| Switch 4 on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap 5 on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch 5 in the plate: contact fit | 0 mm | computed | PASS |
| Switch 5 on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap 6 on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch 6 in the plate: contact fit | 0 mm | computed | PASS |
| Switch 6 on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap 7 on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch 7 in the plate: contact fit | 0 mm | computed | PASS |
| Switch 7 on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap 8 on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch 8 in the plate: contact fit | 0 mm | computed | PASS |
| Switch 8 on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap 9 on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch 9 in the plate: contact fit | 0 mm | computed | PASS |
| Switch 9 on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap 0 on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch 0 in the plate: contact fit | 0 mm | computed | PASS |
| Switch 0 on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap - on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch - in the plate: contact fit | 0 mm | computed | PASS |
| Switch - on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap = on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch = in the plate: contact fit | 0 mm | computed | PASS |
| Switch = on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Backspace on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Backspace in the plate: contact fit | 0 mm | computed | PASS |
| Switch Backspace on the PCB: contact fit | 0.05 mm | computed | PASS |
| Stabiliser Backspace in the plate: contact fit | 0.05 mm | computed | PASS |
| Stabiliser Backspace stems in the keycap: contact fit | 0.05 mm | computed | PASS |
| Keycap Home on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Home in the plate: contact fit | 0 mm | computed | PASS |
| Switch Home on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Tab on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Tab in the plate: contact fit | 0 mm | computed | PASS |
| Switch Tab on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Q on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Q in the plate: contact fit | 0 mm | computed | PASS |
| Switch Q on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap W on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch W in the plate: contact fit | 0 mm | computed | PASS |
| Switch W on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap E on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch E in the plate: contact fit | 0 mm | computed | PASS |
| Switch E on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap R on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch R in the plate: contact fit | 0 mm | computed | PASS |
| Switch R on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap T on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch T in the plate: contact fit | 0 mm | computed | PASS |
| Switch T on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Y on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Y in the plate: contact fit | 0 mm | computed | PASS |
| Switch Y on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap U on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch U in the plate: contact fit | 0 mm | computed | PASS |
| Switch U on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap I on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch I in the plate: contact fit | 0 mm | computed | PASS |
| Switch I on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap O on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch O in the plate: contact fit | 0 mm | computed | PASS |
| Switch O on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap P on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch P in the plate: contact fit | 0 mm | computed | PASS |
| Switch P on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap [ on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch [ in the plate: contact fit | 0 mm | computed | PASS |
| Switch [ on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap ] on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch ] in the plate: contact fit | 0 mm | computed | PASS |
| Switch ] on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap \ on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch \ in the plate: contact fit | 0 mm | computed | PASS |
| Switch \ on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap PgUp on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch PgUp in the plate: contact fit | 0 mm | computed | PASS |
| Switch PgUp on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Caps on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Caps in the plate: contact fit | 0 mm | computed | PASS |
| Switch Caps on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap A on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch A in the plate: contact fit | 0 mm | computed | PASS |
| Switch A on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap S on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch S in the plate: contact fit | 0 mm | computed | PASS |
| Switch S on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap D on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch D in the plate: contact fit | 0 mm | computed | PASS |
| Switch D on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap F on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch F in the plate: contact fit | 0 mm | computed | PASS |
| Switch F on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap G on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch G in the plate: contact fit | 0 mm | computed | PASS |
| Switch G on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap H on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch H in the plate: contact fit | 0 mm | computed | PASS |
| Switch H on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap J on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch J in the plate: contact fit | 0 mm | computed | PASS |
| Switch J on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap K on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch K in the plate: contact fit | 0 mm | computed | PASS |
| Switch K on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap L on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch L in the plate: contact fit | 0 mm | computed | PASS |
| Switch L on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap ; on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch ; in the plate: contact fit | 0 mm | computed | PASS |
| Switch ; on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap ' on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch ' in the plate: contact fit | 0 mm | computed | PASS |
| Switch ' on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Enter on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Enter in the plate: contact fit | 0 mm | computed | PASS |
| Switch Enter on the PCB: contact fit | 0.05 mm | computed | PASS |
| Stabiliser Enter in the plate: contact fit | 0.05 mm | computed | PASS |
| Stabiliser Enter stems in the keycap: contact fit | 0.05 mm | computed | PASS |
| Keycap PgDn on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch PgDn in the plate: contact fit | 0 mm | computed | PASS |
| Switch PgDn on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Shift on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Shift in the plate: contact fit | 0 mm | computed | PASS |
| Switch Shift on the PCB: contact fit | 0.05 mm | computed | PASS |
| Stabiliser Shift in the plate: contact fit | 0.05 mm | computed | PASS |
| Stabiliser Shift stems in the keycap: contact fit | 0.05 mm | computed | PASS |
| Keycap Z on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Z in the plate: contact fit | 0 mm | computed | PASS |
| Switch Z on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap X on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch X in the plate: contact fit | 0 mm | computed | PASS |
| Switch X on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap C on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch C in the plate: contact fit | 0 mm | computed | PASS |
| Switch C on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap V on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch V in the plate: contact fit | 0 mm | computed | PASS |
| Switch V on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap B on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch B in the plate: contact fit | 0 mm | computed | PASS |
| Switch B on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap N on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch N in the plate: contact fit | 0 mm | computed | PASS |
| Switch N on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap M on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch M in the plate: contact fit | 0 mm | computed | PASS |
| Switch M on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap , on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch , in the plate: contact fit | 0 mm | computed | PASS |
| Switch , on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap . on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch . in the plate: contact fit | 0 mm | computed | PASS |
| Switch . on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap / on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch / in the plate: contact fit | 0 mm | computed | PASS |
| Switch / on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Shift R on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Shift R in the plate: contact fit | 0 mm | computed | PASS |
| Switch Shift R on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Up on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Up in the plate: contact fit | 0 mm | computed | PASS |
| Switch Up on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap End on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch End in the plate: contact fit | 0 mm | computed | PASS |
| Switch End on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Ctrl on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Ctrl in the plate: contact fit | 0 mm | computed | PASS |
| Switch Ctrl on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Super on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Super in the plate: contact fit | 0 mm | computed | PASS |
| Switch Super on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Alt on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Alt in the plate: contact fit | 0 mm | computed | PASS |
| Switch Alt on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Space on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Space in the plate: contact fit | 0 mm | computed | PASS |
| Switch Space on the PCB: contact fit | 0.05 mm | computed | PASS |
| Stabiliser Space in the plate: contact fit | 0.05 mm | computed | PASS |
| Stabiliser Space stems in the keycap: contact fit | 0.05 mm | computed | PASS |
| Keycap Alt R on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Alt R in the plate: contact fit | 0 mm | computed | PASS |
| Switch Alt R on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Fn on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Fn in the plate: contact fit | 0 mm | computed | PASS |
| Switch Fn on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Ctrl R on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Ctrl R in the plate: contact fit | 0 mm | computed | PASS |
| Switch Ctrl R on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Left on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Left in the plate: contact fit | 0 mm | computed | PASS |
| Switch Left on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Down on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Down in the plate: contact fit | 0 mm | computed | PASS |
| Switch Down on the PCB: contact fit | 0.05 mm | computed | PASS |
| Keycap Right on its stem: contact fit | 0.05 mm | computed | PASS |
| Switch Right in the plate: contact fit | 0 mm | computed | PASS |
| Switch Right on the PCB: contact fit | 0.05 mm | computed | PASS |
| Left foot moves freely | 0 mm³ at 13 positions | computed | PASS |
| Right foot moves freely | 0 mm³ at 13 positions | computed | PASS |
| Assembly checks finished in their time budget | 9.7 s of 600 s | computed | PASS |
| Re-imported in FreeCAD | valid · Δ 0.000% volume | computed | PASS |

</details>

<details>
<summary><b>Articulated desk lamp</b>: the brief, the proof sheet, the 23 features and every check</summary>

**The brief.** An articulated LED desk lamp of original design: a weighted base turned from a tense spline profile with a steel weight and a soft pad, a turret that swivels on a spigot, a lower arm of side plates joined by spacer tubes, a single tapering upper arm, torsion springs and knurled tension knobs at the shoulder and the elbow, a knurled knob at the head, and a sculpted head lofted through superellipse sections with vent slots, an LED board on posts and a recessed diffuser; cable guides through the arm spacers, a channel under the upper arm and an exit under the base.

**Proof sheet.** Each requirement of the brief, measured by the kernel on the solid of r28, with the feature that must meet it:

| Requirement | Feature | Measured | Tolerance | Evidence | Status |
|---|---|---|---|---|---|
| 14 separate part(s) | Elbow spring | 14 solid(s) | exact | computed | PASS |
| Ø158 mm boss | Base pad | Ø158 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø20.2 mm bore | Weight pocket and spigot bore | Ø20.2 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø127.2 mm boss | Steel weight | Ø127.2 mm (nearest) | ±0.1 mm | computed | PASS |

**Features**, in build order, with the parameters each one reads (value and provenance):

| Feature | Parameters |
|---|---|
| Weighted base | `base_h` 32 mm (assumed), `base_prof` 30 mm (assumed), `base_prof_2` 26 mm (assumed), `base_prof_offset` 0.5 mm (assumed), `base_prof_offset_2` 0.12 mm (assumed), `base_prof_offset_3` 3 mm (assumed), `base_prof_offset_4` 0.38 mm (assumed), `base_prof_offset_5` 0.78 mm (assumed), `base_prof_offset_6` 0.69 mm (assumed), `base_prof_offset_7` 0.47 mm (assumed), `base_prof_offset_8` 0.91 mm (assumed), `base_prof_offset_9` 0.6 mm (assumed), `base_r` 80 mm (assumed) |
| Weight pocket and spigot bore | `base_cavity_cylinder_height` 15 mm (assumed), `base_cavity_cylinder_height_2` 40 mm (assumed), `base_cavity_cylinder_height_3` 5 mm (assumed), `base_cavity_cylinder_radius` 64 mm (assumed), `base_cavity_cylinder_radius_2` 10.1 mm (assumed), `base_cavity_cylinder_radius_3` 26 mm (assumed), `base_cavity_pos_z` -1 mm (assumed), `base_cavity_pos_z_2` 10 mm (assumed), `base_cavity_pos_z_offset` 1 mm (assumed), `base_h` 32 mm (assumed) |
| Cable exit | `base_r` 80 mm (assumed), `cable_exit_box_height` 7 mm (assumed), `cable_exit_box_length_offset` 60 mm (assumed), `cable_exit_box_width` 8 mm (assumed), `cable_exit_pos_x_offset` 64 mm (assumed), `cable_exit_pos_z` -1 mm (assumed) |
| Steel weight | `weight_box_height` 40 mm (assumed), `weight_box_length` 30 mm (assumed), `weight_box_width` 9 mm (assumed), `weight_cylinder_height` 13.8 mm (assumed), `weight_cylinder_height_2` 20 mm (assumed), `weight_cylinder_radius` 63.6 mm (assumed), `weight_cylinder_radius_2` 4 mm (assumed), `weight_pos_x` -50 mm (assumed), `weight_pos_z` 0.2 mm (assumed), `weight_pos_z_2` -1 mm (assumed) |
| Base pad | `base_r` 80 mm (assumed), `pad_cylinder_height` 2.5 mm (assumed), `pad_cylinder_radius_offset` 1 mm (assumed), `pad_pos_z` -2.5 mm (assumed), `pad_safe_chamfer_arg3` 0.8 mm (assumed) |
| Turret | `base_h` 32 mm (assumed), `hub_r` 11 mm (assumed), `turret_box_height_offset` 0.5 mm (assumed), `turret_box_length_offset` 4 mm (assumed), `turret_box_width` 13.2 mm (assumed), `turret_pos_z_offset` 0.5 mm (assumed), `turret_top_offset` 2.5 mm (assumed) |
| Turret cable bore | `hub_r` 11 mm (assumed), `turret_bore_cylinder_height_offset` 4 mm (assumed), `turret_bore_cylinder_height_offset_2` 10 mm (assumed), `turret_bore_cylinder_radius` 3.5 mm (assumed), `turret_bore_pos_z` 10 mm (assumed) |
| Lower arm | `hub_r` 11 mm (assumed), `lower_arm_pos_y_offset` 10 mm (assumed), `lower_arm_tubes` 0.35 mm (assumed), `lower_arm_tubes_2` 0.7 mm (assumed), `lower_arm_value` 1 mm (assumed), `lower_arm_value_2` -1 mm (assumed), `lower_arm_value_3` 7 mm (assumed), `lower_arm_value_4` 13 mm (assumed), `lower_arm_value_5` -13 mm (assumed), `lower_arm_value_6` -7 mm (assumed), `lower_deg` 100 deg (assumed), `lower_l` 240 mm (assumed) |
| Cable guides through the spacers | `lower_channel_value` 0.35 mm (assumed), `lower_channel_value_2` 0.7 mm (assumed), `lower_deg` 100 deg (assumed), `lower_l` 240 mm (assumed) |
| Spring posts | placed from the features before it |
| Upper arm | `hub_r` 11 mm (assumed) |
| Upper arm cable channel | `hub_r` 11 mm (assumed), `upper_channel_box_height` 4 mm (assumed), `upper_channel_box_width` 3 mm (assumed), `upper_channel_l_offset` 20 mm (assumed), `upper_channel_mid_offset` 5 mm (assumed), `upper_channel_mid_offset_2` 5 mm (assumed), `upper_deg` -10 deg (assumed), `upper_l` 280 mm (assumed) |
| Head shell | `hd_hi` 40 deg (assumed), `hd_lo` -40 deg (assumed), `head_h` 26 mm (assumed), `head_l` 140 mm (assumed), `head_top_offset` 1.6 mm (assumed), `head_w` 60 mm (assumed), `head_wall` 2 mm (assumed) |
| Head cheeks | `head_h` 26 mm (assumed), `head_neck_extrude_amount_offset` 3 mm (assumed), `head_neck_pos_z_offset` 3 mm (assumed), `head_neck_value` 6.4 mm (assumed), `head_neck_value_2` 10.4 mm (assumed), `head_neck_value_3` -10.4 mm (assumed), `head_neck_value_4` -6.4 mm (assumed), `hub_r` 11 mm (assumed) |
| Diffuser ledge and board posts | `head_h` 26 mm (assumed), `head_l` 140 mm (assumed), `head_ledge_cylinder_height_offset` 14.6 mm (assumed), `head_ledge_cylinder_radius` 3 mm (assumed), `head_ledge_extrude_amount` 1 mm (assumed), `head_ledge_extrude_amount_2` 1 mm (assumed), `head_ledge_pos_x_offset` 0.45 mm (assumed), `head_ledge_pos_z_offset` 3 mm (assumed), `head_ledge_pos_z_offset_2` 14.6 mm (assumed), `head_ledge_posts` 1 mm (assumed), `head_ledge_posts_2` -1 mm (assumed), `head_w` 60 mm (assumed), `head_wall` 2 mm (assumed) |
| Vent slots | `head_h` 26 mm (assumed), `vents_extrude_amount` 12 mm (assumed), `vents_plane_origin_offset` 8 mm (assumed), `vents_plane_x_dir` 1 mm (assumed), `vents_plane_z_dir` 1 mm (assumed), `vents_tools` -8 mm (assumed), `vents_tools_2` 8 mm (assumed), `vents_tools_3` 16 mm (assumed), `vents_tools_4` 24 mm (assumed) |
| LED board | `head_l` 140 mm (assumed), `head_w` 60 mm (assumed), `led_box_height` 0.9 mm (assumed), `led_box_length` 3 mm (assumed), `led_box_width` 3 mm (assumed), `led_extrude_amount` 1.6 mm (assumed), `led_leds` -36 mm (assumed), `led_leds_2` -18 mm (assumed), `led_leds_3` 18 mm (assumed), `led_leds_4` 36 mm (assumed), `led_leds_5` -8 mm (assumed), `led_leds_6` 8 mm (assumed), `led_pos_z_offset` 13 mm (assumed), `led_pos_z_offset_2` 12.2 mm (assumed) |
| Diffuser | `diffuser_value_offset` 0.3 mm (assumed), `diffuser_value_offset_2` 0.3 mm (assumed), `head_l` 140 mm (assumed), `head_w` 60 mm (assumed), `head_wall` 2 mm (assumed) |
| Shoulder knob (knurled) | placed from the features before it |
| Elbow knob (knurled) | placed from the features before it |
| Head knob (knurled) | placed from the features before it |
| Shoulder spring | placed from the features before it |
| Elbow spring | placed from the features before it |

**Derived values**, computed from the parameters:

| Value | | How |
|---|---|---|
| Reach to the head's tip | 348.871 mm | shoulder + both arms + head |
| Diffuser height above the desk | 212.732 mm | head pivot - 20 - head height + 1 |
| Head tip beyond the base rim | 268.871 mm | reach - base radius |

**Every check** at r28:

| Check | Value | Evidence | Status |
|---|---|---|---|
| 14 valid parts | 14 solids | computed | PASS |
| Export mesh is closed | 994,546 triangles | computed | PASS |
| STL matches the CAD solid | 0.037% volume | computed | PASS |
| Overall size | 429.6 × 161.0 × 318.4 mm | computed | PASS |
| Thinnest feature | 0.84 mm | heuristic | PASS |
| Parts do not overlap when assembled | 0 mm³ | computed | PASS |
| Smallest gap between parts | 0.20 mm | computed | PASS |
| Turret on the base: contact fit | 0 mm | computed | PASS |
| Weight in its pocket: contact fit | 0 mm | computed | PASS |
| Pad under the base: contact fit | 0 mm | computed | PASS |
| LED board on its posts: contact fit | 0 mm | computed | PASS |
| Diffuser on its ledge: contact fit | 0 mm | computed | PASS |
| Swivel moves freely | 0 mm³ at 25 positions | computed | PASS |
| Shoulder moves freely | 0 mm³ at 33 positions | computed | PASS |
| Elbow moves freely | 0 mm³ at 65 positions | computed | PASS |
| Head tilt moves freely | 0 mm³ at 65 positions | computed | PASS |
| Assembly checks finished in their time budget | 11.7 s of 600 s | computed | PASS |
| Re-imported in FreeCAD | valid · Δ 0.002% volume | computed | PASS |

</details>

<details>
<summary><b>Pan-tilt head</b>: the brief, the proof sheet, the 34 features and every check</summary>

**The brief.** A two-axis pan-tilt head driven by two NEMA 17 steppers (31 mm square bolt pattern, Ø22 pilot): the pan motor under the base deck drives the yoke spindle through a beam coupling, the spindle runs in two 608 bearings in a ribbed column and is held by a DIN 705 collar; the tilt cradle runs on Ø8 trunnions in a 608 in each ribbed yoke arm and is driven by the second NEMA 17 through a beam coupling. Cable channels run through the base deck, the yoke plate and up both arms.

**Proof sheet.** Each requirement of the brief, measured by the kernel on the solid of r37, with the feature that must meet it:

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

**Every check** at r37:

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
| Assembly checks finished in their time budget | 116.1 s of 300 s | computed | PASS |
| Re-imported in FreeCAD | valid · Δ 0.012% volume | computed | PASS |

Bought parts: 4 x M3 x 8 socket screw (ISO 4762); 4 x M3 x 8 socket screw (ISO 4762); 4 x M4 x 8 socket screw (ISO 4762).

</details>

<details>
<summary><b>Precision bench vise</b>: the brief, the proof sheet, the 24 features and every check</summary>

**The brief.** A precision bench vise with 90 mm jaws and 0.5 to 80 mm opening: a Tr16x4 lead screw (ISO 2904, 4 mm lead) turns in a 6002 bearing (15 x 32 x 9) in the end block, held by a DIN 705 collar, and drives a replaceable nut under the moving jaw; the moving jaw is guided by a tongue in a T-slot and held down by the nut's flange under the ways; both jaws carry replaceable jaw plates on ISO 10642 M6 countersunk screws; a crank handle on a 14 mm hex.

**Proof sheet.** Each requirement of the brief, measured by the kernel on the solid of r30, with the feature that must meet it:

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

**Every check** at r30:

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
| Assembly checks finished in their time budget | 35.6 s of 300 s | computed | PASS |
| Re-imported in FreeCAD | valid · Δ 0.000% volume | computed | PASS |

Bought parts: 4 x M6 x 16 countersunk screw (ISO 10642); 4 x M5 x 50 socket screw (ISO 4762).

</details>

<!-- showcase:end -->

<a id="form-studio-12"></a>
## Form Studio 1.2

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-intel-dark.svg">
    <img src="docs/readme/feature-intel-light.svg" width="414" alt="Design intelligence: the critique of the gusseted bracket in five parts; the safe fix root_r = 2 raises its score from 96.2 to 97.8 and can be undone. 12 design rules with their sources; preflight catches 20 of 20 of each new mistake, with 0 false alarms on 67 exemplars.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-modules-dark.svg">
    <img src="docs/readme/feature-modules-light.svg" width="414" alt="The module mirror: each module's files with their size and SHA-256, one release line and rollback.">
  </picture>
</p>

| | |
|---|---|
| **Design from anything** | Words, a sketch with real dimensions, a photo with a card or coin for scale, a PDF drawing, a link, or a mesh, STEP or point cloud from any program. New ideas come back as several concepts, each real CAD; the one you pick becomes the design. |
| **Parametric, editable CAD** | The design grows feature by feature while you watch. One feature makes one operation, every value is a named parameter, and a change rebuilds only what depends on it. Drag a face, type a dimension on the model, pick a fillet's edges again or edit the code beside the tree. |
| **The proof sheet** | A brief becomes a contract: each requirement with its tolerance and source, measured by the kernel on the solid and marked PASS, FAIL or UNPROVEN. Every number says how it is known. |
| **Design intelligence** | Twelve sourced design rules, a critique with ranked fixes you can undo, intent edits ("taller", "stronger", "lighter") that keep ratios and leave fits alone, and repairs for a failing fillet, boolean, loft or shell. Preflight catches 20 of 20 of each new mistake before the kernel runs, with 0 false alarms on 67 exemplars ([benchmark](docs/benchmarks/design-intel.md)). |
| **Assemblies and mechanisms** | Joints form chains, mates are fits rather than collisions, every joint is swept through its range, and parts drag along their joints. Gears, hinges, snaps and threads, and parts from the makers' own drawings. |
| **Mesh to CAD** | A mesh, scan or sculpt is repaired, every repair listed, and rebuilt as clean CAD checked against it. Routes compare side by side, each with its deviation map. |
| **Engineering engines on the solid** | Drawings with ISO 286 fits, GD&T and STEP with PMI; 3-axis CNC toolpaths run on a stock model; sheet metal with flat patterns; strength studies with a stated error and a second solver; tolerance stack-ups, topology optimisation, lattices, textures and scan checks. |
| **Printing, when you want it** | Off until you turn it on. Your own slicer slices every revision with your printer's presets, the print plays back from the G-code, and every printer you have is compared side by side. |
| **183 MCP tools, 28 skills and the CLI** | Any agent app, model API or local model. Every action is also a `form` command that prints JSON. |
| **Long requests that keep going** | The live line names the tool that runs and the feature being built. A dropped network is waited for, and the request resumes from its last finished step. |
| **Modules pinned from Form Studio's own mirror** | Every module, program and data file installs at the version it was tested with, checked by SHA-256, and a daily compatibility watch runs each new upstream release through the adapters. |

Every change is in the [changelog](CHANGELOG.md).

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
  agent -- "183 MCP tools · form CLI" --> engine["Form Studio engine<br/>parameters with provenance<br/>revisions · hashed outputs"]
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
| **Private by default** | One anonymous daily count (version, OS, whether it started cleanly; no id of any kind), with an off switch. Usage statistics are off unless you choose Share: a daily summary of timings and failures, never designs, text, paths or names, kept 12 months in the EU and deleted on request ([Privacy](docs/PRIVACY.md)). |
| **A person releases** | Agents propose and build; only you approve the files. |
| **Every number says how it is known** | Computed, heuristic, modelled, simulated, measured or assumed. |
| **Nothing exists only in the window** | Every action is also a `form` command and an MCP tool. |

More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
</details>

## The workspace

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/building-dark.svg">
    <img src="docs/readme/building-light.svg" width="828" alt="The Form Studio workspace, drawn, while a design builds: an ergonomic mouse shell written as code, line 2 of the tree, Thumb scoop, being built. The part stands with its size on dimension lines; the tree lists its 4 features in build order.">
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

Start from words, a photo with a card or coin for scale, a sketch with real dimensions, a part to design around, a PDF drawing or a link. For a new idea the agent proposes several different concepts, each a real CAD model, and you pick one. When a number decides the fit, it asks you to measure it and shows where. The result is a parametric design, not a frozen mesh: every face belongs to a named feature, and every parameter has a unit, a range and a source.

**Design intelligence** reviews what was built. Twelve design rules, each with its source, are checked on the design's parameters; a score covers manufacturability, strength proxies, aesthetics and editability, and the fixes are ranked as edits you can apply as one revision and undo rule by rule. Say "taller", "stronger" or "lighter" and the change keeps the design's ratios and leaves its fits alone. A failing fillet, chamfer, boolean, loft or shell gets the known rewrites tried for it, a design table makes a checked family of variants, and any design can be explained in words. The [benchmark](docs/benchmarks/design-intel.md) runs it on 57 exemplars.

## Engineer

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-gears-dark.svg">
    <img src="docs/readme/feature-gears-light.svg" width="414" alt="Mechanisms that mesh: the planetary gear stage seen from above, turning with the carrier held: sun 12, planets 18, ring 48 teeth; 1 : 5 with the ring held, 1 : 4 reversed with the carrier held.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-move-dark.svg">
    <img src="docs/readme/feature-move-light.svg" width="414" alt="Assemblies that move: the pan-tilt head turns on its tilt joint from -90 to 90 degrees; tilt moves freely, 0 mm³ at 121 positions.">
  </picture>
</p>

Agents design with engineering parts that carry their sources: ISO 273 screw clearances, heat-set insert pockets, nut traps, bearing seats, printable threads and involute gears. Assemblies are declared as parts, joints and mates; every joint is swept through its range and checked for collisions, with Assembled and Exploded views and assembly instructions as a PDF. Constraints refuse impossible combinations with the feature, the parameters and a way forward, and an optimiser finds the best values under the requirements you state.

The **parts catalogue** carries maker hardware from the makers' own drawings: NEMA 8 to 23 steppers, T-slot profiles with their nuts and brackets, miniature linear rails, bearings and idlers, single-board computers and microcontroller boards, servos, fans, micro switches, buttons and DC jacks. Each is a parametric model whose every number names the datasheet, where on it and the date it was read; see it over its mating cut, and place it on a picked hole or face in one action, with the cut made, the part in the parts list and the fit checked ([docs/PARTS_CATALOGUE.md](docs/PARTS_CATALOGUE.md)).

Under the design, the engineering engines run on the solid itself: strength studies with a stated error and named singularities, engineering drawings with ISO 286 fits and GD&T, STEP with PMI, tolerance stack-ups found through the mates, inverse design and topology optimisation written back as features, lattices, calculators that write the part, mass properties from the B-rep and motion studies.

Bring a circuit board (a `.kicad_pcb` board file or IDF) and the agent designs an enclosure for it and for where it goes (a handheld remote, a wall box, a DIN-rail case, a windshield mount), from the board's facts: mounting holes and inserts, plug envelopes, every button, light, sensor and display. The board is checked against the enclosure on the solids at every revision, so a moved connector or a taller part shows up as a failed check; with the Board module installed, its DRC and ERC run on the board and it writes the fab files ([docs/BOARDS.md](docs/BOARDS.md)).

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
| **CNC, laser and moulding** | Mark a design *Just a 3D model* for its process: its thinnest feature is compared with what that process can make, and no print checks get in the way. Give it an engineering material (aluminium 6061 or 7075, steel, stainless, brass, titanium, woods, POM and more) for its look and its computed mass. 3-axis toolpaths planned the way a shop works (an oversize blank, face mills, spot drilling, two setups with the holding said) and G-code run on a stock model that measures gouge and leftover; manufacturability for CNC, moulding and printing comes with fixes that are proved by checking again; and cost per process comes from sourced, dated rates. |
| **Sheet metal and cut services** | Bent parts from flanges, hems and reliefs, a flat pattern with a DIN 6935 K-factor proved by folding back, its DXF with bend zones and notes and the flat blank as STEP, and a preflight against a cut service's dated rule tables per material and thickness, each row ✅, ❌ or ❓ with its page and date. Nothing is uploaded and nothing is ordered. |
| **Textures** | Knurl, hex, leather, wood, carbon, brick, Voronoi or any grayscale image as one feature with two parameters: the STEP keeps the smooth solid, the meshes carry the texture, and every result is audited closed with no crossing triangles ([docs/TEXTURES.md](docs/TEXTURES.md)). |
| **Process meshes** | Watertight, sliver-free meshes of the solid at a target edge length, with min angle, aspect, slivers and deviation from the surface stated beside the kernel's own tessellation ([docs/MESHING.md](docs/MESHING.md)). |
| **Renders and the web** | OBJ and GLB, four-view sheets, turntable videos and photoreal renders in Blender. |
| **Game engines (Beta)** | Four levels of detail inside triangle budgets, UVs, baked textures and collision, for Unreal, Unity, Godot and glTF. Every asset passes its technical checks; visual quality is still improving. |
| **3D printing (optional)** | Your own slicer with your printer's presets, slices played back layer by layer, every printer you have compared, fits modelled against your printer's accuracy. Turn it on when you print; it stays out of the way when you do not. |

Also in Form Studio: makers' generators for name tags, lithophanes, Gridfinity bins, knobs, hooks, hinged boxes, threaded jars and spur gears in one click, refinement on request, with proposed changes you pick and undo one by one, a switch in Settings for every engine you install, concepts that come back as several different designs, screw bosses and snap-fit hooks placed with a click, text on any flat face, what changed between two revisions on the solids, assembly instructions as a PDF and turntable videos. All of it is in the [changelog](CHANGELOG.md) and [docs/FEATURES.md](docs/FEATURES.md).

> [!NOTE]
> The showcase pictures are the kernel's own meshes from the export files in [`showcase/`](showcase/), and every value beside them is read from those files. The other pictures come from a fresh run of the engine on two designs written as parametric CAD code, built through the same `create_design` tool an agent calls; the checks, ratios, G-code layer, joint sweep and file hashes are what that run produced.

## Install

Download the app for your platform and open it. The first start installs what is missing (the standard-parts libraries, an agent and its sign-in, and a slicer only if you print), one click of consent each, in its own window.

The first start asks what you want to make and installs only that: mechanical parts, an agent, photoreal renders, CAD exchange, mesh to CAD, or 3D printing. Turn any of them on later in Settings › General › Set up for.

**Modules come from Form Studio's own mirror, at the version it was tested with.** Every file a module or program uses is listed in a lock that ships with the app, with its size and SHA-256, and installs from the mirror into Form Studio's own folder, never a system folder and without administrator rights; a copy you installed yourself can run instead. A daily compatibility watch runs every new release of each program through Form Studio's adapters on macOS, Windows and Linux, and Settings › Modules says on each row whether the version that runs is known to work ([Compatibility](https://kaizensx.github.io/form-studio/compat/)). Settings › Modules lists what you have and what you need for what you make, sets it all up in one click and checks the health of what is installed with Repair; Settings › Updates & network takes app updates from one release line, applied on restart; a portable, macOS or Linux copy keeps the previous version for one-click rollback, a copy installed with the Windows setup does not ([docs/SETUP_AND_UPDATES.md](docs/SETUP_AND_UPDATES.md)).

**Settings keep each thing in one place.** Ten pages; every module, app and agent reads the same way, with where it stands and the one thing to do now; search opens the exact row. Remove everything Form Studio installed is one button at the foot of Modules, and your designs stay.

**Form Studio Live explains known errors between releases.** Once a day the app fetches a small signed file; when an error you hit has a published explanation, it appears where the error is, with one button to the right place. Nothing about you is sent, and `form live off` turns it off.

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

Download [`FormStudio-windows-x64-setup.exe`](https://github.com/kaizensx/form-studio/releases/latest/download/FormStudio-windows-x64-setup.exe) and run the setup. It installs for your user, without admin rights, and adds Form Studio to the Start menu. While the app is unsigned, SmartScreen asks first: choose **More info** › **Run anyway**.

Portable: [`FORM-windows-x64-portable.zip`](https://github.com/kaizensx/form-studio/releases/latest/download/FORM-windows-x64-portable.zip). Extract all first, then run `FORM.exe`; it needs the `_internal` folder next to it, so it does not start from inside the zip. If it does not open, see [It does not open](docs/APP.md#it-does-not-open).

Or from a terminal:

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
    <img src="docs/readme/feature-talk-light.svg" width="414" alt="Talk to any model. Agent apps: Claude Code, Codex, Gemini CLI, Cursor CLI, OpenCode, Qwen Code, GitHub Copilot CLI, Antigravity CLI. Model APIs: Anthropic, OpenAI, Gemini, OpenRouter, Mistral, xAI, DeepSeek, Groq. Local: Ollama, LM Studio, llama.cpp.">
  </picture>
</p>

There are two ways to connect an agent, with the same tools, the full set:

- **Chat here.** The app's own chat runs an agent on your account. When none is set up, the chat offers one: a single button installs it, opens its sign-in in a terminal window and sends a test message.
- **Use Form Studio from your app.** Form Studio is an MCP server. Add it once to Cursor, Claude Desktop, VS Code, Google Antigravity, Windsurf or an agent in your terminal, and it can design, check, review and prepare a release from its own window while the open app follows along. Settings › Agents adds it to the apps it finds with one click; `form setup` does the same from a terminal.

The entries below use `form-mcp`, which a terminal install (pip, uv or a source checkout) puts on your PATH. The downloaded app is its own server: use the full path to its program as the command and `-m form.mcp_server` as the arguments (`/Applications/Form Studio.app/Contents/MacOS/FORM` on macOS, `%LOCALAPPDATA%\Programs\Form Studio\FORM.exe` on Windows, `FORM/FORM` on Linux), or let **Add** in Settings write it.

<details>
<summary><b>Claude Code</b></summary>
<br>

```bash
claude mcp add --scope user form -- form-mcp
```

Twenty-eight design skills (intake, concept generation, brief to contract, failure recovery, self-verification, tolerances, snap fits, grips, sheet metal and CNC, industrial design, assemblies and mechanisms, strength studies and more) install as a plugin:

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

Gemini CLI needs a Google Cloud or Workspace account or a Gemini API key. On a personal Google account, use Antigravity CLI.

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
<summary><b>Google Antigravity</b> &nbsp;·&nbsp; <code>~/.gemini/config/mcp_config.json</code></summary>
<br>

```json
{ "mcpServers": { "form": { "command": "form-mcp" } } }
```

Then press Refresh under … › MCP Servers › Manage MCP Servers.
</details>

<details>
<summary><b>VS Code</b> &nbsp;·&nbsp; <code>code --add-mcp</code></summary>
<br>

```bash
code --add-mcp '{"name":"form","type":"stdio","command":"form-mcp"}'
```
</details>

<details>
<summary><b>Claude Desktop, Windsurf and any other MCP client</b></summary>
<br>

```json
{ "mcpServers": { "form": { "command": "form-mcp" } } }
```
</details>

Agents follow the same rules as the app: units in millimetres, preview before commit, provenance recorded for every value, and no release without a person. The guide for coding agents is [AGENTS.md](AGENTS.md); every tool is in [docs/MCP.md](docs/MCP.md).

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
| **183 MCP tools** | [docs/MCP.md](docs/MCP.md) |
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

## Support the project

Form Studio is free and open source, and it stays that way. If it saves you time or you build on it at work, you can
support its development through [GitHub Sponsors](https://github.com/sponsors/kaizensx). Sponsorship pays for the
build and test machines, the module mirror and the time that goes into the engine. Reporting a bug, sharing a measured
result or a design in [Show and tell](https://github.com/kaizensx/form-studio/discussions/categories/show-and-tell)
helps just as much.

## Licence

Form Studio is licensed under AGPL-3.0-or-later with the additional permission in LICENSE-EXCEPTION.md.
Copyright (c) 2026 kaizensx.

The licence is [AGPL-3.0-or-later](LICENSE), with the [Form Studio Design Exception](LICENSE-EXCEPTION.md): what you design is yours, the files you export too. One optional component is non-commercial: the folder [`form/recon/cadfit/`](form/recon/cadfit/PERMISSION.md) (mesh-to-CAD candidates) is under its own licence, CC BY-NC 4.0, and is not needed to use Form Studio. See also [NOTICE](NOTICE). Contributions are accepted under the [Contributor Licence Agreement](CLA.md), signed once on your first pull request.

The Gridfinity system was created by Zack Freedman and SKÅDIS is a product of IKEA; the Gridfinity and pegboard parts Form Studio makes follow their published dimensions and are not affiliated with either.

[Open-source licences](THIRD_PARTY_NOTICES.md)
