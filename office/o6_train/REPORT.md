# O6: full training — the fast piece model and the system layer

**Result: gate passed (2026-12-01).** Trained on 43,000 simulated pieces, the model predicts a zone's yearly cooling within **0.58% typical** (99.7% of hidden pieces within 5%). Added up over the 25 O4 offices it gives the whole building within **1.84% typical, 5.75% worst** of full EnergyPlus, which is about the method's own limit (1.6%). The system layer turns cooling into electricity for all four AC systems, giving energy per m² within **1–3% typical**.

**Timeline (PC clock):** 13:09 start → 14:44 pieces done (40,000 in 95 min, 0 failures) → 15:10 networks trained (26 min, 10 networks in parallel) → 15:17 system layer simulated and fitted.

> **Update after O7:** the system layer described in section 3 is v1. O7 showed it overestimated DX electricity, especially at warm setpoints. It was replaced by **v2**: a setpoint term, fitted on the piece model's own profiles, using 150 fitting buildings. See [../o7_validate/REPORT.md](../o7_validate/REPORT.md). The coefficients in `system_layer.json` are now v2; v1 is kept as `coefficients_v1`.

## 1. Training data
- **43,000 pieces:** 40,000 new (seed 1) plus the 3,000 from the pilot. Latin hypercube over 24 inputs (see [../o5_pilot/REPORT.md](../o5_pilot/REPORT.md)).
- Each piece is one EnergyPlus run of a single zone with the ideal AC.
- 90% used for training, **10% (4,300) kept hidden** for testing.

## 2. The piece model ([train.py](train.py))
Two ensembles of **5 neural networks** each (256-256-128, as for the house model). The final answer is the average of the 5.

| Ensemble | Learns | Used for |
|---|---|---|
| totals | yearly, peak and 12 monthly cooling per m² (in log space, so errors are relative) | the numbers users see |
| shape | how each month's cooling spreads over a typical day (12 × 24) | the system layer (efficiency depends on the hour) |

### Accuracy on the 4,300 hidden pieces

| Output | Median error | 90% of pieces within | Within 5% | Within 10% |
|---|---|---|---|---|
| **Yearly cooling** | **0.58%** | 1.68% | **99.7%** | 100% |
| Monthly cooling | 0.74% | 2.19% | 98.5% | 99.7% |
| Peak cooling | 1.30% | 3.57% | 96.2% | 99.6% |
| Daily shape | 0.09% of each month's cooling per hour, average | | | |

The same for every floor type (ground 0.55%, middle 0.62%, top 0.61%, single 0.58%) and for cores (0.40%). The pilot's weakness on single-storey pieces is gone.

**Less-certain signal:** where the 5 networks disagree most (top 10%), the median error is 1.09%, against 0.55% elsewhere. So the disagreement does point at the less reliable answers, and the tool can show it.

### Whole offices (the 25 from O4, never used in training)

| | Median | Worst | Within 5% | Within 10% |
|---|---|---|---|---|
| **O6 model, pieces added up, vs full EnergyPlus** | **1.84%** | **5.75%** | **23/25** | 25/25 |
| O5 pilot model (2,400 pieces) | 2.7% | 9.4% | 16/25 | 25/25 |
| simulated standard pieces (the method's own limit, O4) | 1.6% | 6.7% | 24/25 | 25/25 |

**The model has reached the method's own limit.** What's left is the heat moving between zones (O4), not the ML.

## 3. The system layer ([system_layer.py](system_layer.py))
It turns cooling (heat to remove) into electricity. The formulas follow the physics, with a few coefficients per system fitted on real EnergyPlus runs:

| Part | Formula | Why |
|---|---|---|
| Compressor or chiller | (a × cooling + b × cooling in hot hours) ÷ rated COP | efficiency falls as it gets hotter outside (hot hours = load × degrees above 24 °C) |
| Fans | c × (sum of zone peaks × AC hours) + d × cooling | fans run whenever the AC is on, sized by each zone's peak |
| Pumps + cooling tower | e × (peaks × AC hours) + f × cooling | chiller systems only |

**Fitting data:** 60 random offices (all shapes, 1–8 floors, up to 20,000 m², random hours, days and setpoints), each simulated **5 times**: ideal AC (for the cooling) plus each of the 4 real systems (for the electricity). That's 300 full EnergyPlus runs. Coefficients were fitted on 42 offices and tested on the other 18. Both the cooling profile and the peak are computed exactly as the browser will compute them.

### Accuracy (18 test offices; and 3-fold cross-check over all 60)

| AC system | AC electricity, median (test) | **Energy per m², median (test)** | Worst (test) | Within 5% (test) | 3-fold: median / worst |
|---|---|---|---|---|---|
| Split | 2.4% | **1.1%** | 4.6% | 18/18 | 1.8% / 8.6% |
| VRF | 5.5% | **2.0%** | 6.9% | 15/18 | 2.6% / 14.9% |
| Chiller + VAV | 4.3% | **1.8%** | 7.5% | 17/18 | 1.4% / 9.7% |
| Chiller + fan coils | 3.0% | **1.4%** | 2.1% | 18/18 | — |

**VRF is the weakest.** A "part-load" term, to capture the inverter running more efficiently at low load, didn't improve it in cross-checks, so the simpler formula stays. If O7 shows VRF errors that matter, the next step is a small ML model for the system layer instead of the formula.

**Unmet hours in the fitting runs:** split 131 and VRF 149 at most, both fine. But **chiller + VAV reached 454 and chiller + fan coils 381** in some offices, which is above the code's 300. The system layer reproduces EnergyPlus either way. For compliance, though, those full models would need bigger chillers. To revisit with the O7 results.

## 4. Files
- [simulate.py](simulate.py): the 40,000 pieces.
- [train.py](train.py): the networks and their checks.
- [system_layer.py](system_layer.py): the fitting buildings, fit and test.
- [system_layer.json](system_layer.json): the coefficients and test numbers.
- [results.json](results.json): the model's test numbers.
- `sysdata/`: the 60 fitting offices (small).
- **Not in git:** `data/` (192 MB of pieces; recreate with `simulate.py`) and `models/pieces_model.pkl` (30 MB; recreate with `train.py`, ~26 min). O8 will export a compact browser version, as for the house tool.
