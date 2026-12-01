# O3: full EnergyPlus model of any office shape (proposed + ECSBC baseline)

**Result: gate passed (2026-12-01).**
- Every template and every AC system runs in EnergyPlus 24.2 without severe errors.
- Floor and window areas come out exactly as designed.
- Unmet cooling hours stay under the code's limit of 300.
- The ECSBC compliance calculation works end to end: proposed vs a 4-rotation baseline → MEPI, PES and level.

## What was built

| File | What it does |
|---|---|
| [idd.py](idd.py) | writes IDF objects **by field name**, using EnergyPlus's own dictionary (`Energy+.idd`) for the order, so a value can't land in the wrong field |
| [model.py](model.py) | design → complete EnergyPlus model: zones from O2, walls, roof, floors, windows, overhangs, people, lights, equipment, air leakage, the real AC system, autosizing. Also `baseline_designs()`: the ECSBC baseline, 4 rotations |
| [run.py](run.py) | runs EnergyPlus (with ExpandObjects for the AC templates), refuses any run with severe errors, reads the summary tables; `compliance()` gives MEPI, PES and level |
| [test_model.py](test_model.py) | the gate: 10 designs + 2 compliance demos (`python office/o3_full_model/test_model.py`, ~2 min on 32 cores) |
| [gate_results.json](gate_results.json) | results of the last gate run |

## Gate results

| Case | AC system | Zones | MEPI kWh/m²·yr | Unmet h (≤ 300) | Run time |
|---|---|---|---|---|---|
| Rectangle 40 × 20, 4 floors | split | 15 | 100.6 | 30 | 17 s |
| same | VRF | 15 | 91.2 | 20 | 18 s |
| same | water-cooled chiller + VAV | 15 | 94.9 | 114 | 58 s |
| same | air-cooled chiller + fan coils | 15 | 102.0 | 33 | 56 s |
| L, 30°, unequal glass, 0.6 m overhangs | VRF | 21 | 90.1 | 21 | 24 s |
| U, 10°, 3 floors | split | 27 | 88.2 | 16 | 31 s |
| Courtyard, 15°, 2 floors | chiller + fan coils | 18 | 100.1 | 36 | 62 s |
| Octagon, 5 floors, heavy brick, single glass | VRF | 27 | 98.5 | 34 | 31 s |
| Narrow 60 × 10 (no core), 1 floor, light wall | split | 4 | 103.7 | 0 | 8 s |
| Big courtyard 100 × 80, 6 floors (33,600 m²) | chiller + VAV, economizer | 27 | 86.6 | 195 | 59 s |

All cases: floor area exact; window-to-wall ratio per façade within 0.5 percentage points of the design (octagon: total only, because its walls sit exactly on the 45° group boundaries).

### End uses, kWh/m² per year

| Case | Cooling | Fans | Pumps | Heat rejection | Lighting | Equipment |
|---|---|---|---|---|---|---|
| Rectangle, split | 37.8 | 11.4 | 0 | 0 | 28.8 | 22.7 |
| Rectangle, VRF | 28.3 | 11.4 | 0 | 0 | 28.8 | 22.7 |
| Rectangle, chiller + VAV | 31.4 | 5.3 | 6.2 | 0.5 | 28.8 | 22.7 |
| Rectangle, chiller + fan coils | 42.0 | 4.8 | 3.6 | 0 | 28.8 | 22.7 |

Lighting and equipment match hand calculations from the code's schedules. For example, equipment: 10 W/m² × 8.7 full-load hours a day × 261 weekdays = 22.7 kWh/m².

### ECSBC compliance demos

| Design | Proposed MEPI | Baseline MEPI (0° / 90° / 180° / 270°) | PES | Level |
|---|---|---|---|---|
| **Good office**: L-shape, WWR 25–35%, glass U 1.8 / SHGC 0.22, 0.9 m overhangs, wall U 0.4, roof U 0.2 + cool roof, LPD 5, VRF COP 4.5 | 57.9 | 83.7 (83.4 / 83.9 / 83.4 / 83.9) | **+30.7%** | **Super ECSBC** |
| **Glass box**: rectangle, 70% single clear glass, wall U 1.5, roof U 1.0, LPD 11 | 124.7 | 85.8 (84.8 / 86.7 / 84.8 / 86.7) | **−45.4%** | **does not comply** |

The baseline gives the same result at 0° and 180° (and at 90° and 270°), as it must for a symmetric building. That is a good check that rotation and geometry are right.

## Problems found and fixed while building

| Problem | Cause | Fix |
|---|---|---|
| EnergyPlus refused the file | surface names contained commas, and a `;` inside a comment cut a design day short | comma-free names; comments stripped before copying |
| 667 unmet hours in south zones | equipment sized only on the April design day; the **low winter sun** hits south glass hardest in Dec–Feb | size on all 12 monthly design days plus the humid day |
| Parallel runs broke each other | ExpandObjects writes temporary files in the working folder | each run in its own folder |
| Chilled-water systems short of cooling on mornings | (1) an economizer on every chiller building, bringing in humid morning air; the code requires one only **above 20,000 m²** (§6.3.5) | economizer only for buildings over 20,000 m² |
| | (2) sizing assumed 24 °C held all night, so it never saw the **07:00 pull-down** | thermostat 24 °C during AC hours and 32 °C otherwise, so sizing includes the morning start |

## Assumptions to review

| Item | What we used | Why / status |
|---|---|---|
| Weekends and holidays | building closed (night values, AC off) | the code's table shows weekdays only |
| VRF and split rated COP | 3.5 | the code gives ISEER (seasonal); converting ISEER to EnergyPlus's rated COP still needs to be settled. VRF uses EnergyPlus's default curves, not yet the code's part-load curve (Table 12.4) |
| Chiller size class (sets COP and number of chillers) | estimated at 120 W/m² | **shortcut**; a two-pass sizing run would read the real size. Matters only near the class boundaries |
| VAV minimum airflow | 30% | ASHRAE Appendix G practice; the code is silent |
| People | 120 W each, 20 m² per person | ASHRAE 62.1 density, O1 sign-off |
| Wall outer colour | solar absorptance 0.6 | mid-tone finish |
| Slabs between floors | adiabatic, with mass | standard multiplier practice: identical middle floors modelled once |
| Pump head, fan efficiencies | EnergyPlus template defaults, fan efficiency 0.6 | to check against Table 6.13 (pumps) |
| Ground | monthly mean outdoor temperature under the slab | same as the house model |

## Not modelled (yet)

Lifts, exterior lighting, server rooms, DG sets, water pumping, daylight dimming, neighbouring buildings. Real Indian offices also often run 6 days and have 24-hour IT loads. That is why these MEPIs (about 85–105 kWh/m²) are lower than many measured Indian office figures. They are code-method results for comparing designs, not bills.

## Warnings

15–85 per run, none severe. Two kinds:
- EnergyPlus's VRF performance curves are about 14% off 1.0 at rating conditions; these are EnergyPlus's own template curves.
- The DX coil airflow-per-capacity limit nudges coil sizes up.

Both are recorded per run in `eplusout.err`.

## A note on the heat balance check

The plan asked for "heat in ≈ heat out" per zone. EnergyPlus's heat balance report closes to 0.0%, but it computes the "opaque surface conduction and other" line as the remainder, so it balances by construction. It catches broken models, not wrong ones. The checks that can actually fail are the ones above: areas, window ratios, hand-calculated end uses, rotation symmetry, unmet hours, and the good-vs-poor design ordering.
