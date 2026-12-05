---
name: sheet-metal-and-cnc
description: Design a Form Studio model for a process other than 3D printing — CNC milling, bent sheet metal, laser, waterjet or router cutting, injection moulding — so it can be made as drawn, with the process's rules checked on the solid, flat patterns and cut files proved, toolpaths simulated and cost compared across quantities. Use when the person says the part will be machined, milled, laser cut, bent, moulded or "made in metal", when a design's purpose is model with a process, or when asked "can this be made" or "what will it cost to make". For printing use fdm-engineering.
---

# Sheet metal, CNC and other processes

FORM tools: `create_design()`, `set_print_setup()`, `design_rules()`, `manufacturability()`, `apply_fix()`,
`flat_pattern()`, `cut_file_check()`, `bend_order()`, `service_preflight()`, `service_specs()`, `cam_plan()`,
`cam_post()`, `cam_simulate()`, `analyze()`, `estimate_cost()`, `cost_compare()`, `drawing()`, `commit_change()`.

The process shapes the part from the first feature. Rules per process, the calls in order and two worked parts:
`references/processes.md`, the same text as `design_guide(topic="processes")`.

1. **State the process on the design:** `create_design(purpose="model", process="cnc" | "sheet_metal" | "laser" |
   "injection" | "casting")`, or `set_print_setup(purpose="model", process=...)` on one that exists. Never talk
   about printers, filament or print orientation for these.
2. **Read the rules before writing code:** `design_rules(process=..., material=...)` returns what to design to,
   each rule with its published source.
3. **Model the way it is made.** CNC: features reachable from few directions, inside corners at the cutter's radius
   as a `process` parameter, no knife edges. Sheet metal: one thickness, flat faces joined by cylindrical bends
   with an inside radius, holes clear of bends. Moulding: one pull direction, draft on every wall along it, even
   walls. Flat-cut: one profile, inside corners rounded for the cutter.
4. **Check it on the solid:** `manufacturability(project, process=, options={...})`. Read `rows` (one per rule, with
   its status and source), `findings` (where) and `fixes`. A rule whose input is missing is "not proven", never a
   pass: CNC needs `tool_d`.
5. **Fix by parameter first.** When the design has the parameter (a corner radius, a wall), change it with
   `commit_change()`; otherwise `apply_fix(project, process=, fix=)` writes the fix as a feature and proves it by
   checking the new head. Run the check again either way.
6. **Prove the output of that process:** sheet metal `flat_pattern()` (folded back to within 0.01 mm), then
   `bend_order()`, `cut_file_check()` and, when a service is named, `service_preflight()`; CNC `cam_plan()` then
   `cam_post(machine=...)`, which simulates the posted file: gouge, leftover, collisions, cycle time. Read the
   plan's `unreached` (features no setup reaches, with `proposed_setups`) and add those setups; leftover and
   unreached features fail the verdict. Every option key is strict: a misspelt one is refused, never dropped.
   Say how the part is held, from the plan's `workholding` and each setup's `workholding.text`: on a machining
   centre the default turns the part over and faces its underside to thickness (two setups, no tabs, nothing cut
   below the blank); one setup with tabs only when asked (`workholding="one"`) or when the part cannot be held
   turned over, and then name the plate or spoilboard under it and how deep the cuts go into it. Quote the
   machine the cycle time used (`machine_assumed` when none was named). The blank is oversize by default (the
   outline is machined); plan an exact-size blank only when the person says their blank is cut to size. Wide
   faces get a face mill: give the person's own, or say the library's is assumed.
7. **Cost when asked:** `cost_compare(project, quantities=[1, 10, 100, 1000], options={"fdm": {"material": "PETG"},
   "cnc": {"stock": "AL-6061"}, "injection": {"resin": "ABS"}})` says which process is cheapest at each quantity and
   where they cross, in the materials asked; every rate is sourced, the person's or assumed. Hand over its files (the
   curve chart, the curve and sensitivity CSVs, the report). When moulding fails its checks, `redesign` says what to
   change, and `next.do` says to design that variant yourself (cored to an even wall, drafted, keeping the
   interfaces) and cost it with `variants=["<id>"]` before you reply, not only offer it; never price a variant
   by hand.

Say what each result is: a check is computed on the model, a CAM run is "simulated, not proven on a machine", a
cost is a quote-style estimate and not a quote. Nothing is uploaded or ordered.
