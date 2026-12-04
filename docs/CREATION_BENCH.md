# Creation bench: refinement on and off

The 22 creation briefs (tests/design_bench/creation_briefs.json) run twice through the MCP server by the scripted agent (tests/fixtures/scripted_agent.py, deterministic, no model): once with design automatic refinement turned on (FORM_REFINE=on, the person's Settings switch; it is off by default, and in this mode it keeps unlabelled features frozen and never adds button pads, a recessed panel, a parting line or material zones; the bench waits for the last run), once with FORM_REFINE=off. The other way to refine, refine_design(action="propose") and the person applying the proposals they pick, lands nothing by itself and is not measured here. On: 2026-12-04 17:35:39, off: 2026-12-04 18:09:30, 2 kernel workers. Every number is measured in these runs; the critic score is the design bench's heuristic (tests/design_bench/bench.py), not a person's judgement.

## Gates

- Function checks identical on and off: **pass**
- Mean critic gain >= 0.5: **pass** (mean 0.82)
- No brief lower: **FAIL**
- First visible within 5 % of off: **FAIL** (median 0.072 s on, 0.0615 s off)

## What this run says (2026-12-04)

This is the first run since refinement became something the person turns on; the 2026-11-25 numbers it replaces measured the old default, which also kept material zones.

- **Two gates fail, and both are reported as they are.** No brief may score lower with refinement on: **hero_helmet** went from 89 to 65. Automatic refinement kept an "Edge break" that folds the helmet's lofted skin (the critic: "lofted skin folds (2 sample pairs, worst 157.4 deg)", capped at 65), and the refinement's own integrity gate (form/refine/engine.py, "the skin folds") did not stop it. A second run of this brief alone gave the same result (Edge break kept, 65). The gate and the critic read the same fold count (form/craft/organic.py loft_report), but the critic measures the source at its default values and 0.05 mm, the gate the design's values at 0.1 mm; which difference hides the fold is not settled yet. Until it is fixed, automatic refinement can make a lofted shell worse.
- **First visible** missed its 5 % gate (median 0.072 s on, 0.0615 s off). Both runs went one after the other at low priority on a Mac that was busy with other work: a brief took about four times as long as on 2026-11-25 (1077.9 s off against 278.3 s then). The skeleton is built before any refinement starts, so this run cannot tell load from a real cost; it needs a quiet machine to settle.
- **What automatic refinement does now:** 8 of 22 designs changed (10 changes, against 21 and 30 on 2026-11-25), only fillet hierarchy and edge breaks, no material zones; the mean critic gain is 0.82 (1.91 before, when zones were counted in the changes but moved no critic item). Six briefs gained 7 points each; 16 of 22 runs ended within their budget.

## Per brief

| Brief | Critic off | Critic on | Gain | Checks same | First visible off / on (s) | Refinement | Changes kept |
|---|---|---|---|---|---|---|---|
| shaft_coupler | 80 | 80 | +0.0 | yes | 0.224 / 0.257 | done 1.65 s (no step gains 2 %) | none |
| pillow_block | 93 | 93 | +0.0 | yes | 0.047 / 0.057 | done 1.84 s (no step gains 2 %) | none |
| cam_clamp | 93 | 93 | +0.0 | yes | 0.051 / 0.058 | done 1.49 s (no step gains 2 %) | none |
| planetary | 93 | 100 | +7.0 | yes | 0.061 / 0.075 | done 12.88 s (no step gains 2 %) | Fillet hierarchy |
| din_clip | 93 | 93 | +0.0 | yes | 0.051 / 0.058 | done 1.58 s (no step gains 2 %) | none |
| drag_chain | 93 | 93 | +0.0 | yes | 0.052 / 0.069 | done 1.43 s (no step gains 2 %) | none |
| spiral_vase | 93 | 93 | +0.0 | yes | 0.05 / 0.155 | done 30.99 s (time budget spent) | none |
| twisted_shade | 93 | 93 | +0.0 | yes | 0.07 / 0.109 | done 5.08 s (no step gains 2 %) | none |
| knurled_knob | 93 | 93 | +0.0 | yes | 0.05 / 0.059 | done 4.55 s (no step gains 2 %) | none |
| hex_planter | 93 | 100 | +7.0 | yes | 0.057 / 0.069 | done 68.04 s (no step gains 2 %) | Fillet hierarchy |
| earbud_case | 93 | 93 | +0.0 | yes | 0.1 / 0.112 | done 3.3 s (no step gains 2 %) | none |
| hero_helmet | 89 | 65 | -24.0 | yes | 0.158 / 0.16 | done 46.19 s (no step gains 2 %) | Edge break |
| scooter_helmet | 93 | 93 | +0.0 | yes | 0.146 / 0.163 | done 22.86 s (no step gains 2 %) | Fillet hierarchy |
| mouse_shell | 60 | 60 | +0.0 | yes | 0.132 / 0.131 | done 1.27 s (no step gains 2 %) | none |
| screwdriver_handle | 93 | 93 | +0.0 | yes | 0.051 / 0.051 | done 26.05 s (no step gains 2 %) | Fillet hierarchy |
| creature_horn | 93 | 93 | +0.0 | yes | 0.08 / 0.08 | done 2.8 s (no step gains 2 %) | none |
| screwed_enclosure | 93 | 100 | +7.0 | yes | 0.077 / 0.059 | done 18.76 s (no operator applies) | Fillet hierarchy, Edge break |
| aa_box | 80 | 87 | +7.0 | yes | 0.047 / 0.052 | done 12.95 s (no operator applies) | Fillet hierarchy, Edge break |
| magnet_organizer | 93 | 93 | +0.0 | yes | 0.05 / 0.05 | done 15.01 s (time budget spent) | none |
| ratchet | 93 | 100 | +7.0 | yes | 0.062 / 0.09 | done 20.5 s (no step gains 2 %) | Fillet hierarchy |
| pod_parts | 93 | 93 | +0.0 | yes | 0.102 / 0.095 | done 8.34 s (no step gains 2 %) | none |
| hang_injected | 93 | 100 | +7.0 | yes | 0.063 / 0.057 | done 10.97 s (no step gains 2 %) | none |

## Totals

- Final build ok: 100.0 % off, 100.0 % on.
- Critic mean: 90.1 off, 91.0 on.
- Refinement: {"refined": 8, "of": 22, "changes": 10, "states": {"done": 22}, "seconds_median": 9.66, "seconds_max": 68.04, "within_budget": 16}.
- Total seconds: 1077.9 off, 1341.6 on.

## Reading it

- The critic is the design bench's score out of 100 (staging, builds, features, craft, form, integrity, and a product class's silhouette). Refinement can move only some of it: craft (rounds present, sharp-edge share under 0.6), integrity (it must not fold a skin or thin a wall) and the class silhouette. Material zones change no critic item; automatic runs no longer add them (they are a proposal the person picks).
- First visible is the time from the brief's first call to the first stage the kernel reports: the skeleton, built before any refinement starts. The difference on and off is a few milliseconds.
- Refinement time: 16 of 22 jobs within their budget (20 s for CAD, more where the design's own builds need it at this machine's pace, at most 4 minutes; the final exported-mesh check included); the median and the longest are in the Refinement line above.
