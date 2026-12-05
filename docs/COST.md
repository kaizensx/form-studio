# Cost per process

Form Studio estimates what a design costs to make by FDM, resin (SLA), powder bed (SLS), Multi Jet Fusion, metal
printing (LPBF), 3-axis CNC milling, injection moulding and sheet metal, plus the parts you buy. Each estimate is built
from the design's own drivers and a table of rates. Every rate in the table is published, cited and dated, or it is a
process parameter labelled assumed. The result is a quote-style estimate (class C) for comparing designs and
processes. It is not a quote.

```
form cost compare <project>                                  # every process, cost per part against quantity
form cost <project> --process injection --qty 1000,10000     # one process, line by line
form cost rates                                              # the table, with sources
form cost rates --shop garage --rate labour=32 --use         # your own rate, in your own shop
```

MCP: `estimate_cost` (with `process` and `quantities`), `cost_compare`, `cost_rates`. The Bench lists **Cost per process** in
Make. Settings › Costs shows every rate with its source and takes your shop's own numbers.

## What a number is made of

Each process returns **lines**. A line is either **fixed** (once per order: tooling, setups, programming) or **per
part**. Every line shows its formula with the numbers filled in, and the evidence of each input:

| Evidence | Meaning |
|---|---|
| sourced | A published number: statistics office, vendor price page, paper or textbook. Each one has its URL, the date it was read, the period it applies to and the sentence that states it. |
| specified | Your number, for your shop or for this one estimate. |
| assumed | A process parameter that no source states, such as a setup time, a build rate or a machine's life in hours. Money is never assumed. |
| computed | Measured on the design's solid (volume, projected area, walls, faces, flat pattern) or worked out by a stated formula. |
| simulated | The slicer's grams and hours, or the cycle time of the current CAM simulation. |
| estimated | Worked out from an assumed rate because no slice or simulation exists yet. |
| missing | No published value and none from you. The line is left out of the totals and says what to set. |

`assumed_share` is the share of the counted amount (fixed costs plus one part) that sits in lines with at least one
assumed input. Cost per part at quantity *q* is `fixed / q + per part`.

## The models

| Process | Per part | Fixed | Drivers |
|---|---|---|---|
| FDM | filament (g × price/kg) + printer write-off (h × price / life) + electricity (W × h × price/kWh) + labour (a check per part, plus support removal at an assumed 0.2 min per cm² of the overhang measured on the best of its six sides; a 45° face prints without supports; 5 minutes only when the overhang cannot be measured) | job setup | the slicer's grams and hours when sliced (simulated); otherwise volume × an assumed solid fraction and an assumed deposition rate |
| SLA | resin (volume × support factor × price/L) + printer write-off + labour (wash, cure, supports) | job setup | B-rep volume |
| SLS, MJF | powder (mass × consumption factor × price/kg) + machine time + labour (depowder) | job setup | B-rep volume; the density of the design's polyamide, or PA's as a labelled stand-in |
| LPBF | powder + machine time (volume / build rate × rate) + labour | job setup | B-rep volume; the design's metal, or 316L |
| CNC | stock (bounding box + margin × density × price/kg) + cycle time × shop rate + loading (setups × minutes per part × shop rate). The shop rate is a job shop's fully burdened rate for a 3-axis mill with its operator (machine, tooling, floor, labour, overhead), so tool wear is in it | setups × (time per setup + its new tools × time per tool) × shop rate; programming × labour | the current CAM simulation's cycle time (simulated), or roughing (removed volume / an assumed removal rate) + finishing (the part's surface / an assumed finishing rate) + an assumed overhead per setup; the setups and the tools each loads from the current CAM plan, else the directions that reach every feature (+Z, then what the access analysis proposes) and the oversize blank turned over to face its underside, with an assumed 3 tools in the first setup and 1 in each other |
| Injection moulding | machine (cycle × rate / cavities) + resin | mould base + cavities and cores | projected area, thickest section (the wall rays, or the largest ball inside when the part is thicker than they look) and side actions from manufacturability; depth along the pull. A part that fails its own moulding check is priced as drawn, and the result says so |
| Sheet metal | sheet (flat area × t × nesting × density × price/kg) + laser (cut length / speed + pierces) + bends × time × (brake + operator) | batch setup | the unfold, proved by folding back: flat area, thickness, cut length, contours, bends |
| Purchased | quantity × your price | | the parts list, at prices you gave |

### Injection moulding

Injection moulding follows Boothroyd, Dewhurst and Knight, *Product Design for Manufacture and Assembly*, 2nd edition,
chapter 8. The chapter was read in the MIT 2.810 course copy, which is a scan.

- **Clamp force:** cavities × projected area × (1 + runner share) × half the resin's injection pressure. The machine is
  the smallest one in Table 8.4 that holds the clamp force and the shot.
- **Cycle:** fill t_f = 2 V_s p_j / P_j (Eq. 8.3), plus cooling, plus resetting.
  - Cooling (Eq. 8.5): t_c = h² / (π² α) · ln[(4/π)(T_i − T_m) / (T_x − T_m)]. This is the first-term solution BASF
    also gives.
  - Resetting (Eq. 8.7): t_r = 1 + 1.75 t_d √((2D + 5) / L_s).
- **Machine rate:** the chosen machine's operating cost in Table 8.4, in US dollars of the book's date.
- **Mould:**
  - Mould base: C_b = 1000 + 0.45 A_c h_p^0.4 (Eq. 8.8). The plate holds the cavities with 7.5 cm between them and to
    the edges, plus 7.5 cm per side action, and is the part depth + 15 cm thick.
  - Cavity and core hours:
    - ejection: 2.5 A_p^0.5 (Eq. 8.10)
    - complexity: 45 X^1.27 (Eq. 8.11). X is 0.01 per B-rep face; holes are not counted apart, which makes it an
      estimate.
    - area: 5 + 0.085 A_p^e (Eq. 8.13). The scanned copy prints e = ½. The exponent is a rate (`im.cavity_exponent`)
      you can set from your own edition.
    - side-pulls: 65 hours each. The count is of moving tool parts, not of undercut regions: one slide per side of
      the tool (every region that releases the same way), one lifter per region that needs one, and one per region
      with no way out. A region under 4 mm² (`im.undercut_min_mm2`, assumed; 0 prices every one) is listed in the
      notes and not priced: at that size it is a sampled sliver at a parting line or a drafted hole, or a bump-off.
    - finish: 15 % of the complexity and area hours (Table 8.6, opaque standard).
  - Cavity cost: the hours × the mould maker's rate ($40 per hour, the textbook point system's rate as Boothroyd
    Dewhurst Inc. states it).
  - More cavities: × n^0.7 (Eq. 8.16).
  - Today's prices: the mould base and the cavities are multiplied by the change in the US producer price index for
    industrial moulds (BLS series PCU333511333511 on FRED): 164.242 in October 2026 against 100 in December 2003, so
    × 1.642. The index starts in December 2003 and the book is dated 2002, so this slightly understates the change.
- **Published tool prices:** beside the model, `mould_range` gives what moulding services publish a tool costs today,
  low, typical and high, converted to your currency with the ECB rate:
  - a simple single-cavity aluminium tool: 2,000 to 5,000 USD, 3,000 USD in the mid-volume example (Formlabs guide),
    up to 12,000 USD for a consumer-sized part (LAN PDT, 29 Aug 2026);
  - each side action or lifter: 800 to 2,500 USD (LAN PDT) or 1,000 to 3,000+ USD (RapidDirect, 30 Mar 2026);
    800 and 3,000 are used, the middle for typical;
  - a complex tool (a part over 250 mm across): 5,000 to 100,000 USD, 20,000 USD in the high-volume example
    (Formlabs). Side actions never change the class: each adds its own price, so a small part with three slides is a
    simple tool and three slides;
  - n cavities: × n^0.7. The class rule is Form Studio's own.
  When the model's number falls outside the range the notes say so. `options.injection.mould` = `typical`, `low` or
  `high` prices the tool from the range instead of the model.
- **When the part fails the moulding checks** (no draft, walls thicker than the resin's recommended maximum,
  undercuts), the result's `redesign` lists what to change, from the part's own measurements: core out to an even wall,
  add draft, remove undercuts. It also gives the cooling time at today's wall and at the recommended one. It does not
  price a part that does not exist. Build the changed part as a design of its own, then
  `cost_compare(project, variants=["<id>"])` costs it from its own geometry on the same curve
  (key `injection@<id>`).
- **Checks against the book's own worked numbers** (tests/test_costing.py):
  - fill: 1.09 s
  - resetting: 12.0 s and 9.2 s
  - mould base: about $9,500
  - six 15 cm disks need the 8,500 kN machine
- **Machine rates are not escalated:** the moulding machine's hourly rate stays in the book's dollars; no index for
  moulding-machine hours was used. Set `im.k1` or a shop rate to use your own.

## Rates and their sources

The table is `form/costing/rates.toml`. Its sources were read on 2026-11-28 or 2026-12-05; each says which.

| Rate | Value | Source |
|---|---|---|
| Labour | 40.3 EUR/h (euro area, industry, 2025) | Eurostat, Hourly labour costs |
| Electricity | 0.18 EUR/kWh (EU non-household, 2026-H1) | Eurostat news, 4 Nov 2026 |
| Filament per kg: PLA, PETG 23.17; ASA 27.21; ABS 22.31; TPU 95A 51.56; PA11 93.96; PA11-CF 140.49; PC Blend 30.43 EUR | Prusa store pages, shown for delivery to Switzerland (no EU VAT), 5 Dec 2026 |
| FDM printer | 1,349 EUR, 90 W printing PLA | Prusa CORE One+ product page |
| SLA resin, printer | 79 USD/L; 2,625 USD | Formlabs Grey V5 and Form 4 pages |
| SLS powder, printer | 99 USD/kg; 24,649 USD | Formlabs Nylon 12 and Fuse 1+ 30W pages |
| MJF powder | 63.96 USD/kg (8,315 USD / 130 kg) | MatterHackers (HP publishes no price) |
| LPBF machine | 25.04 EUR/h without labour | Bareth et al., Applied Sciences 2026 |
| LPBF build rate | 6.3 cm³/h | NIST SP 1176 (2014), base model |
| 316L powder | 13.56 EUR/kg | Qualloy price page |
| CNC shop rate, 3-axis mill with operator, fully burdened (cost before profit) | 80 EUR/h (published range 70 to 100); a US shop 87 USD/h (75 to 110) | QuoteBuddy, Machine Shop Rates per Hour, 11 Jul 2026: the worked example and its 2026 range |
| 6061 / 6082-T651 aluminium plate | 11.28 EUR/kg, a whole 1020 × 2020 × 20 mm plate (1,303.84 EUR / 115.588 kg); range 3.79 (mill tonnage price, FOB China) to 34.83 EUR/kg (one 12 × 12 in cut piece, retail) | AMCO online shop product data, 5 Dec 2026; Haomei, 28 Oct 2026; Speedy Metals, 5 Dec 2026 |
| Stock per kg: 7075 47.77; A-36 steel 6.47; 304 stainless 21.02; CA 260 brass 88.19; acetal (POM) 49.75 USD | Speedy Metals, 1/2 in plate and 2 in rod pages, 5 Dec 2026 (price / listed weight: one cut piece, retail; a whole plate costs less) |
| Milling machine alone (for reference, not used) | 8.28 EUR/h without labour | Bareth et al. 2026 |
| ABS, PP, HDPE, GPPS, HIPS granulate | 1.99, 1.321, 1.312, 1.717, 1.871 EUR/kg | PlasticPortal.eu, week 42/2026 |
| PC, POM, PA6 granulate | 3.57, 2.31, 3.03 EUR/kg | PlasticPortal.eu monthly averages, November 2026 |
| Mould price change | × 1.642 (Oct 2026 / Dec 2003) | US PPI, industrial mould manufacturing (FRED) |
| Published tool prices | see Injection moulding | Formlabs, LAN PDT, RapidDirect, Xometry guides |
| Moulding machines, resins | Tables 8.4 and 8.5 | Boothroyd, Dewhurst and Knight |
| Mould making | 40 USD/h | Boothroyd Dewhurst Inc., Structural Foam Molding Cost |
| Steel | 0.748 EUR/kg (HRC index; cut sheet costs more) | EUROMETAL / Fastmarkets |
| Aluminium | 2.983 USD/kg (LME cash; sheet costs more) | Westmetall LME data |
| Laser cutter | 27.55 EUR/h | An anonymous, undated document (a weak source, labelled so) |
| USD per EUR | 1.0957 (27 Nov 2026) | ECB reference rate |

**No published rate was found** for an MJF machine hour, a press-brake hour, PEEK stock or PA66 granulate. Until you set them, those lines are
left out of the totals and say so. A laser cost per metre and a cost per bend were not found either. CNC uses a
job shop's fully burdened rate for a 3-axis mill with its operator, and the sensitivity table moves it across its
published range. Sheet metal uses cutting time and bending time with assumed speeds.

Vendor prices change and some are sale or list prices. Each rate says which. Run `form cost rates` to see every rate
with its quote.

## Your shop

A shop has a name, a currency, its own rates and its own exchange rates. It is kept in `<data dir>/cost.json`, next to
the print prices that `form cost <project>` uses. A rate you set is **specified** and replaces the published one.
Clearing it brings the published rate back. A rate given for one estimate (`--rate`, MCP `rates`) wins over the shop's
rate for that call only.

Amounts are shown in the shop's currency. Money published in another currency is converted only with a stated rate:
the ECB reference rate in the table, or the rate you set for the shop (`--fx GBP=0.85`, units per 1 EUR). Without a
stated rate the line is not converted and is not counted.

Purchased parts are costed only at prices you give (`--part-price "ISO 4762 M3×10=0.12"`). Form Studio never looks
up a price.

## Quantity curves and crossovers

`form cost compare` gives, for each process, the fixed cost, the cost per part and the cost per part at each quantity
(default 1, 10, 100, 1,000 and 10,000). It also gives:

- the cheapest process at each quantity, among processes whose lines are all counted;
- `switches`: where the cheapest process changes as the quantity grows;
- every pairwise crossover. Process B costs less per part than process A from
  q = (F_B − F_A) / (V_A − V_B), with the arithmetic and the evidence of the lines it rests on. A process with lines
  not counted says which.

Each process is costed in the material you ask for: `options.fdm.material` (PLA, PETG, ABS, ASA, TPU, PA, PA-CF, PC),
`options.cnc.stock` (or `options.cnc.material`: AL-6061, AL-7075, STEEL, STAINLESS, BRASS, POM, ...) and
`options.injection.resin`. Each material line names its material ("Filament (PETG)"). A rate you give that no line
reads (a PETG price under `fdm.material.PLA`) changes nothing, and the notes say so.

The comparison is also delivered as files, in `artifacts/cost/` and, through the MCP tool, in the design's outputs
folder:

- the report (Markdown) and the lines (CSV);
- the cost curve: cost per part at log-spaced quantities from 1 to ten times the largest asked, with the asked
  quantities and the crossovers as rows (CSV), and the same as a chart (PNG, log scales). The chart marks every
  crossover, shows where the cheapest process changes in a stronger colour, and shades the moulding curve between the
  low and high published tool prices;
- the sensitivity table (CSV, and the top rows in the report and the result). Each rate a process read and each
  driver that was estimated, assumed or simulated is moved down and up by a span set by its evidence: sourced ± 25 %,
  yours ± 10 %, assumed or estimated ± 50 %, simulated ± 15 %. The mould is moved across the published range. A rate
  several processes read (labour, electricity) is also moved for all of them at once. Rows are ranked by the largest
  change in cost per part at the asked quantities, and say when the cheapest process switches at another quantity.

### Example: an 80 × 60 × 30 mm tray

The tray has 2 mm walls and nothing is set for it. This is a real run in the published shop, in EUR. There is no
slice and no CAM simulation, so FDM and CNC use the estimated times.

| Process | Fixed | Per part | 1 | 10 | 100 | 1,000 | 10,000 | Not counted |
|---|---|---|---|---|---|---|---|---|
| FDM printing | 6.72 | 1.66 | 8.38 | 2.33 | 1.73 | 1.67 | 1.66 | |
| Resin printing (SLA) | 6.72 | 9.37 | 16.09 | 10.04 | 9.44 | 9.38 | 9.37 | |
| Powder bed (SLS) | 6.72 | 9.36 | 16.08 | 10.03 | 9.43 | 9.37 | 9.36 | |
| Multi Jet Fusion | 6.72 | 5.47 | 12.19 | 6.14 | 5.54 | 5.48 | 5.47 | machine time |
| Metal printing (LPBF) | 6.72 | 122.08 | 128.80 | 122.75 | 122.15 | 122.09 | 122.08 | |
| CNC milling, 3-axis | 80.60 | 57.02 | 137.62 | 65.08 | 57.83 | 57.11 | 57.03 | |
| Injection moulding | 4,145.38 | 0.13 | 4,145.52 | 414.67 | 41.59 | 4.28 | 0.55 | |

Injection moulding costs less per part than FDM printing from about 2,710 parts:
(4,145.38 − 6.72) / (1.6588 − 0.1315) = 2,709.9.

The moulding numbers come from a 276 kN clamp on the 300 kN machine and an 11.2 s cycle (1 s fill, 7.0 s cooling
for 2 mm of ABS, 3.2 s resetting). The mould is 2,534 EUR of mould base and 1,611 EUR of cavity and core: the book's
dollars × 1.642 for the change in mould prices since. Moulding services publish 1,825 to 10,952 EUR for a simple
single-cavity tool (2,738 typical). The sensitivity table puts that range first: with the mould at its low or high
end, moulding overtakes FDM from about 1,191 or 7,167 parts. The tray prints without supports standing on its floor, so FDM's labour is an assumed 1.5 minutes to take
it off and check it, not 5 minutes of support removal; labour still dominates FDM at this size, so FDM's assumed
share is high. Set your own times to firm it up. Each comparison is also written beside the design as
`artifacts/cost/cost-report.md` and `cost.csv` (every line at every quantity, with its formula and evidence), with
`cost-curve.csv`, `cost-curve.png` and `cost-sensitivity.csv`.

## For optimise and inverse design

```python
from form import costing
costing.cost(st, p, "injection", quantity=5000)      # per part, or None when a line is not counted
f = costing.objective("auto", 1000)                  # (st, p, candidate=None) -> the cheapest complete process's cost per part
f.point(st, p, {"volume_mm3": 5000, "size": [40, 30, 5]})   # the same, with its evidence, for an unsaved candidate
```

Inverse design uses it as the metric `cost.per_part` (`inverse_design(..., minimize=["mass_g", "cost.per_part"],
costing={"process": "auto", "quantity": 1000})`, or `form optimize pareto --cost-quantity 1000`). A candidate of a
search is built but never saved, so it has no slice, CAM simulation, manufacturability check or unfold: FDM, SLA, SLS,
MJF, LPBF and CNC are costed from its own volume and bounding box (CNC setups are the head revision's, said so), and
moulding and sheet metal are refused for a candidate rather than costed from the head's geometry. The axis is
labelled with the evidence classes of the counted lines and the largest assumed share.

`cost()` never returns a partial number unless asked (`complete_only=False`). An objective therefore never prefers a
design only because one of its costs is missing.

## What is not counted

The estimate leaves out:

- scrap and failed parts;
- regrind and colourant;
- packing and shipping;
- overhead and margin;
- finishing beyond the listed labour;
- inspection, tolerances and certification;
- fixtures;
- the runner material (taken as reground);
- inflation of the book's dollars.

For FDM, the slicer's numbers replace the estimated ones once the design is sliced. For CNC, the CAM simulation's cycle
time replaces the estimated one (`cam_plan`, `cam_post`). Neither is a measurement of a real part.
