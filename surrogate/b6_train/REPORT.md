# B6: Final training

**Result: done. The five-network model meets every accuracy goal and moves the right way in all 679 physics checks. It is the model the tool uses.**

## What was trained

- **Data:** 62,000 EnergyPlus runs (60,000 from B5 plus the 2,000-building pilot). A random 20 % (12,400 homes) was set aside and never used in training; the rest (49,600) were used to train.
- **Two models compared:**
  - Gradient-boosted trees (LightGBM)
  - An ensemble of five neural networks (256-256-128). Its average is the answer; how much the five disagree gives the "less certain" flag.
- **Inputs:** the 23 design inputs plus derived physics features (envelope areas, heat-loss rates per m², sun on glass per facade). These are the same features the browser computes.
- **Outputs:** 30 values per home: monthly and yearly cooling, fans, comfort, too-hot hours, peak cooling, hottest indoor temperature, and heat gains by roof, air, glass and each wall.
- **Training time:** 26 minutes for the final models on the CPU (32 threads), plus 6 minutes for the learning curve.

## Accuracy against EnergyPlus, on 12,400 homes the models never saw

| Measure | Goal | Trees | **Five networks** |
|---|---|---|---|
| Yearly AC cooling within 5 % | 90 % | 74 % ✗ | **96 %** ✓ |
| Typical (median) error, AC cooling | | 2.8 % | **1.3 %** |
| 9 in 10 homes within | | 8.4 % | **3.5 %** |
| Monthly AC cooling within 8 % | 90 % | 80 % ✗ | **97 %** ✓ |
| Comfort within 3 points | 90 % | 99 % ✓ | **100 %** ✓ (9 in 10 within 0.4 points) |
| Peak cooling (AC size) within 10 % | 90 % | 97 % ✓ | **99 %** ✓ |
| Picks the better of two designs, cooling | 95 % | 99.5 % ✓ | **99.9 %** ✓ |
| Picks the better of two designs, comfort | 95 % | 99.8 % ✓ | **100 %** ✓ |
| Heat-gain breakdown (R², roof / air / wall / window sun) | | 0.99+ | **0.99+** |

In B4 the pilot reached 33 % within 5 % for AC cooling. Nearly 30 times as much data, with 60 % of it AC homes, closed that gap.

## Other tests

| Test | Five networks | Trees |
|---|---|---|
| **64 realistic Bengaluru homes** (built from real material packages, not from the training sampler) | AC cooling within 5 %: 100 % (median 0.9 %); comfort within 3 pts: 100 %; peak within 10 %: 100 % | 93 % / 100 % / 100 % |
| **Stage 1 game table** (20,736 designs) | AC cooling within 5 %: 99 % (bias +1.2 %); comfort: 100 %; ranking: 100 %; peak within 10 %: 80 % (bias +7.1 %) | 80 % / 100 % / 99.7 % / 70 % |
| **Physics directions** (679 one-change pairs from B5) | all right | all right |

**About the stage 1 peak:** the game table was made with EnergyPlus's "fast" settings, which B0 found give peaks 6–12 % too low. The model learned from "accurate" settings. Its +7 % gap is the old table's known error, not a model error. Cooling and comfort agree closely because fast settings barely affect them.

## Learning curve (AC cooling within 5 %, held-out homes)

| Training homes | 3,000 | 6,000 | 12,000 | 25,000 | 49,600 |
|---|---|---|---|---|---|
| Trees | 30 % | 40 % | 51 % | 65 % | 74 % |
| One network | 23 % | 39 % | 48 % | 78 % | 79 % |
| Five networks | | | | | **96 %** |

A single network levels off between 25,000 and 49,600 homes. Averaging five networks gives the biggest final gain. More simulations would add little now.

## Does "less certain" mean anything?

On the 10 % of AC homes where the five networks disagree most, the median error is 1.8 % (89 % within 5 %). Everywhere else it is 1.2 % (97 % within 5 %). The flag points at the harder cases, but even those are mostly good. The tool marks a result "less certain" when the disagreement is in that top 10 %.

## Decision

The **five-network ensemble** goes into the tool. It is the more accurate of the two, and it is small (2.3 MB) and simple enough to run in a browser. The trees stay as a cross-check.

## Limits to keep in mind

- All accuracy figures are **against EnergyPlus**, not against real meter readings. The model is as good as the simulation's assumptions (whole house cooled, box shape, no neighbours or trees shading it).
- Inputs outside the trained ranges (for example 600 m², or a 5th floor) are blocked by the tool rather than guessed.
- Peak cooling for mixed-mode homes is the least certain output (AC runs only a few hours, so small differences become large percentages).

## Files

- `train_final.py`: training, scoring and export (`--skip-curve` skips the learning curve)
- `results.json`: every number above
- `models/final.pkl` (2.4 GB, not in git: rebuilt by `train_final.py` in about 30 minutes)
- Exported to the tool: `tool/model/blr_surrogate.json` + `.bin`
- Shared: `surrogate/nn.py` (ensemble training and export)
