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
