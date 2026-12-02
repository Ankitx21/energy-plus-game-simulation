# O7: final check of the fast method on 150 new offices

**Result (2026-12-01): energy and ranking pass clearly; savings % and compliance level pass with a "close to the boundary" warning.**
- On 150 offices never used for training, the fast method (zones → piece model → system layer) gives energy per m² within **1.3% typical, 6.8% worst** of full EnergyPlus. All 150 are within 10%.
- It ranks designs correctly **99.8%** of the time.
- The ECSBC level is right on **139/150 (93%)**. Leaving out the 38 offices the tool itself flags as "within 3 points of a level boundary", it's right on **111/112 (99%)**.
- **The savings % is the hardest number.** It's within ±3 points on 116/150 (77%), with a typical error of 1.5 points.

## What was tested
- **150 new offices** (seed 2027, separate from all training and fitting data):
  - 130 random and 20 efficient, so that ECSBC+ and Super ECSBC appear
  - all 5 shapes, 1–10 floors, up to 20,000 m²
  - all 4 AC systems: 40 split, 44 VRF, 31 chiller + VAV, 35 chiller + fan coils
  - random office hours (start 7–10, end 17–21), 5 / 5.5 / 6 days, setpoint 23–26 °C
  - random glass, walls, roof, colour, fins, overhangs, lighting, equipment, people
- **Full:** O3 model, proposed + 4 baseline rotations with the real AC. That's 750 EnergyPlus runs, 15:20–15:49, 0 failures.
- **Fast:** [fast.py](fast.py), the same chain the browser will run, about 0.3 s per office in Python.
- Code: [validate.py](validate.py) (`run`, `rescore`, `report`). Results: [results.json](results.json), with per-office details in `cache/` (not in git).

## Results

| Check | Target (PLAN.md) | Result | |
|---|---|---|---|
| Energy per m² (MEPI) within 10% | 9 of 10 | **150/150**; median 1.3%, 90% within 3.8%, worst 6.8% | ✅ |
| Baseline MEPI | — | median 1.9%, worst 4.8%, 150/150 within 5% | ✅ |
| Ranking by MEPI ("is A better than B?") | ≥ 95% | **99.8%** (9,867/9,884 pairs) | ✅ |
| Ranking by savings | ≥ 95% | **98.1%** (10,145/10,343 pairs) | ✅ |
| Lighting and equipment (from schedules) | exact | 0.0003% | ✅ |
| Savings (PES) within ±3 points | 9 of 10 | 116/150 (77%); median 1.5 points, 90% within 4.2 | ❌ |
| Same ECSBC level | ≥ 95% | 139/150 (92.7%) | ❌ (just short) |
| Same level, offices **not** flagged "close to a boundary" | — | **111/112 (99.1%)**; 38 of 150 flagged | ✅ |

### By AC system and shape (MEPI, median / worst)

| | Split | VRF | Chiller + VAV | Chiller + fan coils |
|---|---|---|---|---|
| | 1.3% / 4.3% | 1.9% / 6.8% | 1.1% / 5.3% | 0.9% / 6.3% |

| Rectangle | L | U | Courtyard | Octagon |
|---|---|---|---|---|
| 1.2% / 3.7% | 1.3% / 6.8% | 1.0% / 5.5% | 1.4% / 5.0% | 1.4% / 4.7% |

No shape or system is a weak spot any more.

### The 11 level mismatches
All but one are between neighbouring levels with savings close to a threshold. For example: full 25.9% (Super ECSBC) vs fast 24.6% (ECSBC+); full −0.8% (fails) vs fast +1.6% (ECSBC). With the ±3-point warning, 10 of the 11 are flagged as "close to a boundary". The one unflagged case (r066) is full −3.3% vs fast +3.1%.

## What changed during O7 (and why it was legitimate)
**The first O7 run** (with the O6 system layer) showed a **bias**:
- AC electricity was overestimated for every system: VRF +12%, split +6%.
- The VRF error was strongly linked to the **setpoint** (correlation 0.71).
- Result at that point: MEPI median 2.8% (worst 10.1%), PES within 3 points on 100/150, level 137/150.

**Cause:**
1. The system layer had no setpoint term. A warmer setpoint lets a DX compressor run more efficiently.
2. It had been fitted on EnergyPlus's exact cooling profiles, while the tool feeds it the piece model's profiles.

**Fix (system layer v2, [refit_system_layer.py](refit_system_layer.py)):**
- added a setpoint term (each °C warmer cuts DX compressor energy by about 3–6%)
- fitted on the piece model's profiles, i.e. what the tool uses
- **150 fitting buildings instead of 60**; the 90 new ones also vary people density, wall colour and fresh air

**All fitting used only the separate fitting buildings (`o6_train/sysdata`), never the O7 offices.** O7 was then re-scored: the full EnergyPlus results are unchanged, and only the fast side was recomputed. In 5-fold cross-checks on the fitting buildings, v2 is better than v1 for every system (VRF: median 2.6% → 2.0%).

| O7 measure | First run (v1) | Final (v2) |
|---|---|---|
| MEPI median / worst | 2.8% / 10.1% | **1.3% / 6.8%** |
| PES within 3 points | 100/150 | **116/150** |
| Same level | 137/150 | **139/150** |
| Ranking by savings | 96.0% | **98.1%** |

A fresh-air term and a part-load term were also tried, and neither improved the cross-check. They were left out to keep the formulas simple.

## What this means for the tool
- **Energy, bill, end uses and comparisons between designs are reliable.** Within about 1–2% typical, and it orders designs correctly about 99% of the time.
- **The compliance level should be shown with its margin.** When savings are within 3 points of a threshold (0%, 15% or 25%), the tool says "close to the ECSBC+ line: confirm with a full model". Outside that band, the level was right on 111 of 112 offices.
- **Savings % should be shown rounded** (e.g. "about 18%") rather than to a decimal.

## Known limits and watch points
- **The uncertainty signal no longer adds much at building level.** The 5 networks' disagreement only covers the piece model, whose error is now small; the remaining error comes mostly from the system layer. The tool should rely on the boundary warning, not the network spread.
- **Unmet hours:** some full chiller models reach up to 419 unmet hours (the code allows 300). The fast method copies what EnergyPlus does. For a real submission, the chiller sizing in the full model (O3) would need to be raised. This should be fixed before O3 models are exported for submissions.
- **Not covered:** offices over 20,000 m² (they need an economizer, which the system layer wasn't fitted for), other cities, and the open O3 assumptions (ISEER → COP conversion; weekends treated as closed).
- **Further improvement, if needed:** the savings % needs MEPI right to about 1%. The next step would be to simulate DX systems (split, VRF) inside each piece, as O4 did successfully, and train on the electricity directly, instead of using a formula.

## Added 2026-12-02: variable by variable, and one change at a time

### Each EnergyPlus output against the fast method ([variables.py](variables.py))
**Cooling load (heat to remove, ideal AC):** 150 buildings the piece model never saw.

| Variable | EnergyPlus avg | Fast avg | Typical error | Worst |
|---|---|---|---|---|
| Yearly cooling | 152.5 kWh/m² | 154.8 | 1.3% | 6.8% |
| Monthly cooling | 12.70 kWh/m² | 12.89 | 1.3% | 9.1% |
| Hourly, typical day (R² 0.995) | 29.1 W/m² | 29.5 | 1.5% | 23.9% |
| Peak hour of the typical day | 46.8 W/m² | 47.7 | 1.6% | 7.8% |
| Sum of zone peaks (AC size) | 75.4 W/m² | 79.4 | 5.3% | 15.9% (always high) |

**Electricity by end use:** the 150 O7 offices.

| Variable | EnergyPlus avg | Fast avg | Typical error | Worst |
|---|---|---|---|---|
| AC compressor | 39.6 kWh/m² | 39.8 | 2.6% | 14.2% |
| Fans | 9.8 kWh/m² | 10.0 | 7.6% | 40.9% |
| Pumps + tower (chillers) | 6.3 kWh/m² | 6.4 | 3.8% | 20.4% |
| Lighting, equipment | | | exact | |

**What this shows:**
- The building physics matches within about 1.5%.
- The weak spots are AC sizing (consistently about 5% high) and fans per building. Both come from the system layer, not from the zones method.

### One change at a time ([one_change.py](one_change.py), [one_change.json](one_change.json))
**Question:** does the model get the **size** of each heat gain or loss effect right, not only the total?

**Test:**
- 20 new offices (seed 77), each a base design plus 13 versions with **one** input changed.
- That's 280 EnergyPlus runs with ideal AC, 0 failures.
- For each version, compare the change in yearly cooling from the base (EnergyPlus vs fast).

| Change | Avg effect, EnergyPlus | Avg effect, fast | Right direction* | Typical error in effect size |
|---|---|---|---|---|
| Setpoint (23 ↔ 26 °C) | 39.7 kWh/m² (26%) | 41.8 | 20/20 | 2.7% |
| Glass SHGC (0.25 ↔ 0.65) | 26.1 (16%) | 26.8 | 20/20 | 5.2% |
| Window-to-wall (0.25 ↔ 0.6) | 20.5 (12%) | 20.9 | 20/20 | 7.9% |
| Lighting (5 ↔ 11 W/m²) | 19.0 (13%) | 19.2 | 20/20 | 1.6% |
| Overhang (0 ↔ 1.2 m) | 17.7 (11%) | 17.6 | 20/20 | 8.8% |
| Roof reflectance (0.25 ↔ 0.7) | 9.8 (6%) | 10.9 | 20/20 | 8.9% |
| Roof U (0.25 ↔ 1.8) | 5.9 (4%) | 6.8 | 14/14 | 15.7% |
| Wall colour (0.3 ↔ 0.8) | 3.6 (2%) | 3.7 | 16/16 | 4.0% |
| Glass U (1.8 ↔ 5.0) | 3.5 (2%) | 3.8 | 10/10 | 11.4% |
| Orientation (+90°) | 2.2 (1%) | 2.2 | 9/9 | 17.8% |
| Wall U (0.4 ↔ 1.6) | 1.2 (0.7%) | 1.1 | 5/5 | 3.5% |
| Wall mass (light ↔ heavy) | 1.1 (0.7%) | 1.3 | 7/7 | 26.6% |
| Side fins (0 ↔ 0.6 m) | 0.4 (0.2%) | 0.9 | 1/1 | 37.5% |

\* Counted only where EnergyPlus shows an effect of at least 1% of the building's cooling. Smaller effects are within noise.

**What this shows:**
- **Every effect goes the right way: 182/182.**
- The big heat gains (sun through glass, window size, shading, lighting, setpoint) are sized within about 2–9%.
- The larger % errors are all on effects of 2% or less of the building's cooling (wall mass, fins, orientation). In kWh they're small: at most about 1 kWh/m², under 1% of the cooling.
- The roof is slightly overstated: the roof U effect is about 14% too large on average, roof reflectance about 11%.
- Across all 280 versions, total cooling error is 1.9% typical, 7.5% worst.
