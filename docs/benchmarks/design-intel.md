# Design intelligence benchmark

Run 2026-11-29 on Darwin arm64, build123d 0.13.0, 965 s in all. Written by `scripts/intent_bench.py` from real kernel builds of Form Studio's exemplars (`form/intent/bench.py`). No external benchmark runs here without a model (`form bench` needs one to write the designs), so this is a local one, and it measures only what it says.

Evidence classes: build results are **computed** (the kernel built it or did not); scores are **heuristic** (a ranking aid whose every deduction names its cause, `form/intent/score.py`); rule limits are **specified** by the source each rule cites (`form/intent/rules.py`).

## 1. Self-critique: score before and after the safe fixes

- Exemplars built: 57 of 57
- Mean overall score before: 89.0
- Designs with at least one safe fix: 1 of 57
- Fixed designs that still build: 1 of 1
- On those 1: mean score 96.2 -> 97.8

| Design | Process | Before | After | Safe fixes | Changes | S_min mm³ before -> after |
|---|---|---|---|---|---|---|
| action_cam_mount | fdm | 92.5 | 92.5 | 0 |  |  |
| battery_box_sliding | injection | 89.9 | 89.9 | 0 |  |  |
| bayonet_lens_cap | injection | 88.8 | 88.8 | 0 |  |  |
| bearing_flange | fdm | 85.6 | 85.6 | 0 |  |  |
| bike_grip | fdm | 89.9 | 89.9 | 0 |  |  |
| bottle_and_cap | fdm | 90.1 | 90.1 | 0 |  |  |
| bottle_pipe_adapter | injection | 91.6 | 91.6 | 0 |  |  |
| braille_sign | injection | 85.0 | 85.0 | 0 |  |  |
| cable_chain_link | fdm | 88.7 | 88.7 | 0 |  |  |
| cable_dock | injection | 83.8 | 83.8 | 0 |  |  |
| cam_follower | fdm | 91.5 | 91.5 | 0 |  |  |
| camera_mount | fdm | 78.9 | 78.9 | 0 |  |  |
| chain_drive | fdm | 88.5 | 88.5 | 0 |  |  |
| compression_spring | fdm | 91.1 | 91.1 | 0 |  |  |
| connector_panel | injection | 84.3 | 84.3 | 0 |  |  |
| cube_speaker | injection | 78.0 | 78.0 | 0 |  |  |
| desk_organizer | injection | 95.6 | 95.6 | 0 |  |  |
| door_wedge | injection | 82.2 | 82.2 | 0 |  |  |
| drone_arm | fdm | 85.2 | 85.2 | 0 |  |  |
| earbud_case | injection | 86.0 | 86.0 | 0 |  |  |
| electronics_enclosure | injection | 93.2 | 93.2 | 0 |  |  |
| ergonomic_handle | fdm | 87.0 | 87.0 | 0 |  |  |
| extrusion_corner | fdm | 91.8 | 91.8 | 0 |  |  |
| fan_duct_adapter | fdm | 91.6 | 91.6 | 0 |  |  |
| flat_flask | injection | 89.1 | 89.1 | 0 |  |  |
| floating_wall_hook | injection | 86.6 | 86.6 | 0 |  |  |
| fluted_cup | fdm | 94.0 | 94.0 | 0 |  |  |
| gusseted_bracket | fdm | 96.2 | 97.8 | 1 | root_r = 2 | 8.63 -> 10.87 |
| handheld_enclosure | injection | 93.1 | 93.1 | 0 |  |  |
| headphone_hook | injection | 95.0 | 95.0 | 0 |  |  |
| hex_planter | fdm | 92.8 | 92.8 | 0 |  |  |
| hinged_case | fdm | 94.0 | 94.0 | 0 |  |  |
| i_beam | fdm | 93.1 | 93.1 | 0 |  |  |
| knurled_knob | fdm | 85.0 | 85.0 | 0 |  |  |
| lamp_base | injection | 78.8 | 78.8 | 0 |  |  |
| lead_screw_axis | fdm | 87.0 | 87.0 | 0 |  |  |
| linear_slide | fdm | 85.9 | 85.9 | 0 |  |  |
| perforated_lampshade | fdm | 91.1 | 91.1 | 0 |  |  |
| pillow_block | fdm | 85.4 | 85.4 | 0 |  |  |
| pipe_elbow | fdm | 94.5 | 94.5 | 0 |  |  |
| pipe_saddle_clamp | fdm | 89.3 | 89.3 | 0 |  |  |
| planetary_gearbox | fdm | 82.4 | 82.4 | 0 |  |  |
| pulley_idler | fdm | 84.4 | 84.4 | 0 |  |  |
| quick_release_clamp | fdm | 87.5 | 87.5 | 0 |  |  |
| ratchet_wrench | fdm | 84.5 | 84.5 | 0 |  |  |
| ribbon_phone_stand | injection | 97.5 | 97.5 | 0 |  |  |
| screw_post_enclosure | fdm | 90.6 | 90.6 | 0 |  |  |
| shaft_coupler | fdm | 90.5 | 90.5 | 0 |  |  |
| slim_remote | injection | 73.8 | 73.8 | 0 |  |  |
| soap_dish | injection | 93.7 | 93.7 | 0 |  |  |
| sofa_arm_clip | injection | 87.8 | 87.8 | 0 |  |  |
| spiral_vase | fdm | 94.5 | 94.5 | 0 |  |  |
| spur_gear | fdm | 87.3 | 87.3 | 0 |  |  |
| table_lamp | injection | 89.1 | 89.1 | 0 |  |  |
| valet_tray | injection | 89.3 | 89.3 | 0 |  |  |
| wall_hook | injection | 100.0 | 100.0 | 0 |  |  |
| woven_basket | fdm | 100.0 | 100.0 | 0 |  |  |

## 2. Repair of a failing feature

Each FeatureDesign exemplar gets one deliberately failing feature appended. Before: the build as given (no repair). After: `repair.run`, at most three candidate builds. Repaired means the kernel built a valid solid whose volume the feature changed; it does not prove the shape is the one intended (a safe_fillet may round at a quarter of the radius asked, a shell may be thinner): the craft notes say what each helper gave up.

- Mutations that failed as given: 51 of 59 (8 built anyway, failed outside the feature or ran past the 90 s build limit, and are not counted; past the limit: cable_dock/shell_too_thick, cube_speaker/shell_too_thick)
- Built before repair: 0 of 51 (by construction: only failing ones are counted)
- Built after repair: 7 of 51 (14 %)

| Mutation | Failed as given | Repaired | Strategies that built |
|---|---|---|---|
| fillet_too_big | 20 | 3 | safe_fillet x3 |
| fuse_gap | 19 | 4 | safe_union x4 |
| shell_too_thick | 12 | 0 | none |

## 3. Preflight: mistakes caught without the kernel

Before: the rules that existed before this work; after: with `param_ranges`, `degenerate` and `fillet_size`.

| Mistake | Cases | Caught before | Caught after |
|---|---|---|---|
| default_out_of_range | 20 | 20 | 20 |
| fillet_on_primitive | 20 | 1 | 20 |
| zero_box | 20 | 1 | 20 |

False alarms of the new preflight rules on the 67 unmodified exemplars: 0.

## What this does not show

- The scores are heuristic. A higher score is not a stronger or better part; the strength axis is a set of proxies (R/T at the smallest round, sharp creases, paper-thin walls). `strength_study` is the result.
- Most exemplars have few parameters the rules can read (the rule rows are mostly n/a or not checked), so few get a safe fix. That is the honest coverage today, not a ceiling.
- The repair mutations are synthetic. Real failures written by an agent are more varied; the rewrites cover fillet, chamfer, boolean, loft and shell failures only.
- Ergonomics is not scored: there is no sourced table of grip sizes or button forces in Form Studio yet.
- The safe fixes are applied by `design_rules(apply=True)` as their own revision, undoable rule by rule; they do not go through the background refinement job, whose operators add geometry features rather than change parameter values. Folding them in needs a parameter-patch kind of refine operator.
