# Stage 2a plan: trained model for Bengaluru only

**Status:** B0 done ([report](../surrogate/b0_trust/REPORT.md)), B1 done ([inputs](../surrogate/b1_inputs/INPUTS.md)), B2 done ([report](../surrogate/b2_builder/REPORT.md)), B3 done ([report](../surrogate/b3_sampler/REPORT.md)), B4 done ([report](../surrogate/b4_pilot/REPORT.md)) 2026-11-27, B5 done ([report](../surrogate/b5_full_run/REPORT.md)), B6 done ([report](../surrogate/b6_train/REPORT.md)), B7 done ([report](../surrogate/b7_tool/REPORT.md)); B8 next (try it with 3–5 users). Work lives in [surrogate/](../surrogate/). Narrower first step of [STAGE2_PLAN.md](STAGE2_PLAN.md).
**Why Bengaluru first:** one weather file, one climate, and 20,736 exact EnergyPlus results we already have to test against. If the model works here, adding cities is mostly more simulation runs. If it does not, we learn that cheaply.

**How we work:** one task at a time, a git branch per task (`task/b0-...`), report in plain language, wait for go-ahead. Each task ends with a **gate**: a check that must pass before the next task starts.

---

## 1. What we build

A small model that predicts what EnergyPlus would say for **any box-shaped home in Bengaluru**, in about 1 ms, in the browser.

```
~18 building values  →  trained model  →  monthly cooling, energy use per m², comfort %,
(size, floors, glass,     (< 5 MB)          peak cooling (AC size), heat gain by source
 walls, roof, AC...)
```

Bengaluru is fixed, so there is no city input. Level 1 only (whole building, one zone). Per-zone results (Level 2) and other cities come after this plan, only if the gates pass.

## 2. Inputs (proposed; agreed in task B1)

**Superseded:** the agreed list (23 inputs, incl. AC hours and openable window share) is [surrogate/b1_inputs/INPUTS.md](../surrogate/b1_inputs/INPUTS.md).

| Group | Input | Range |
|---|---|---|
| Shape | Total floor area | 60 – 500 m² |
| | Floors | 1 – 4 |
| | Aspect ratio (length ÷ width) | 1 – 3 |
| | Orientation of long axis | 0 – 180° |
| Windows | Window-to-wall ratio N, S, E, W | 5 – 60 % each |
| | Glass U-value | 1.5 – 5.8 W/m²K |
| | Glass SHGC | 0.2 – 0.85 |
| | Chajja depth | 0 – 1.2 m |
| Walls and roof | Wall U-value | 0.3 – 3.0 W/m²K |
| | Wall thermal mass | light / medium / heavy |
| | Roof U-value | 0.3 – 3.5 W/m²K |
| | Roof solar absorptance (colour) | 0.2 – 0.8 |
| Air and cooling | Air leakage | 0.3 – 1.5 ach |
| | Cooling mode | AC / mixed-mode / fans only |
| | AC setpoint | 22 – 28 °C |
| People | Occupants | 1 – 10 |
| | Lighting power | 2 – 8 W/m² |

Kept fixed as in stage 1: weather, floor-to-floor height 3.0 m, daily schedules, AC hours, natural-ventilation rules, IMAC comfort, appliance power. Each one we turn into an input needs more training runs, so we add them only if users need them.

**Stays as browser maths (no training):** AC efficiency, solar, cost, tariff, bill, payback, CO₂, as in the game.

## 3. Tasks

| # | Task | What happens | Gate (done when) | Desktop time |
|---|---|---|---|---|
| **B0** | **Setup and trust check** | `pip install -r requirements.txt`. Re-run ~20 varied stage 1 designs on EnergyPlus 24.2 with fast and accurate settings; compare with the game table (made on 26.2); check heat in ≈ heat out; compare energy use per m² with published Indian home figures | Short report: how far stage 1 numbers can be trusted; 24.2 matches the table | ~1 h |
| **B1** | **Audience and inputs** | Decide who the tool is for first (proposal: architects and students, with a material-picker for homeowners). Sign off the input list and ranges in section 2 | Input table signed off in this file | discussion |
| **B2** | **Flexible model builder** | `make_idf.py` builds a box home from continuous values (section 2). Walls and roofs are made from a mass layer plus insulation sized to hit the chosen U-value. Every stage 1 design is also expressed in the new format | (a) The new builder reproduces **50 stage 1 designs within 0.5 %**; (b) 200 random buildings run with no errors; (c) floor area and window areas match the inputs | ~1 day work |
| **B3** | **Sampler and test sets** | `sim/sample.py` draws buildings evenly across the ranges (Latin hypercube, scipy). `run_batch.py` takes a sample file. Also define **50–100 typical Bengaluru homes** by hand (realistic combinations, e.g. 2-storey brick house with chajjas), used only for testing | Sample files written; real-home test set agreed | ~half day |
| **B4** | **Pilot** | Simulate 2,000 random buildings + the real-home set. Train a first LightGBM model. Train on 500, 1,000 and 2,000 to see how accuracy improves with more data | Real accuracy numbers; estimate of how many runs the full set needs; **go / adjust decision** | ~10 min runs, ~1 h analysis |
| **B5** | **Full data run** | Simulate the number B4 points to (expected 20,000–30,000). Run the stage 1 physics checks on the results | All runs done; checks pass | ~1 h |
| **B6** | **Train, test, accuracy report** | Compare LightGBM with a small neural network; keep the smaller one that meets the targets. Train 5 copies for a "less certain here" signal. Run every check in section 5 | Accuracy report; targets in section 4 met; model < 5 MB | ~2 h |
| **B7** | **Browser tool** | A page with a form and sliders; results update instantly. Reuse the game's charts, heat breakdown, bill and payback (`game/js/engine.js`, `charts.js`). Warning when inputs leave the trained ranges | Works offline from a local server, like the game | ~2–3 days work |
| **B8** | **Try it with users** | 3–5 people from the target audience use it on a real project; note what confuses them and which inputs they lack | Feedback list; decide the next step: per-zone results, more inputs, or more cities | ~1 week |

## 4. Accuracy targets (model vs EnergyPlus)

| Output | Target |
|---|---|
| Yearly cooling / energy use | within 5 % on 9 of 10 buildings |
| Monthly cooling | within 8 % |
| Comfort % | within 3 points |
| Peak cooling (AC size) | within 10 % |
| Ranking: "is design A better than B?" | right at least 95 % of the time |

The ranking target matters most: the tool is for comparing options, so getting the order right is worth more than the exact kWh.

## 5. How we check the model ourselves

1. **Held-out buildings:** 20 % of the random runs the model never saw.
2. **Real-home test set** (B3): typical houses, not random ones. Random test buildings come from the same sampling as the training data, so they can make the model look better than it will be on real houses.
3. **Stage 1 benchmark:** all 20,736 exact Bengaluru results. The 220 m² house sits inside the training ranges, so the model must reproduce them.
4. **Physics direction checks:** the one-change checks of `check_results.py`, run on the model (more shading → less cooling; lower SHGC → less window heat; cool roof → less roof heat, and so on). A model can be accurate on average and still get a direction wrong.
5. **Agreement between the 5 models:** where they disagree, simulate more buildings there and retrain.

## 6. What it will and will not be good for

**Good for:** box-like homes of 1–4 floors in Bengaluru; comparing glass, shading, walls, roof, orientation, window share, cooling mode; early design decisions; rough AC size.

**Not good for:** values outside the ranges (the tool warns); L-shapes and courtyards; shade from trees or neighbours; flats with shared walls; unusual daily routines (e.g. AC in one bedroom only); daylight, glare, humidity; predicting a real bill.

## 7. Decisions to take along the way

| When | Decision |
|---|---|
| B1 | Who the tool is for first; final input list |
| B4 | Go / adjust: is accuracy on track, how many runs for B5 |
| B6 | Which model type ships (trees or neural network) and how it runs in the browser |
| B8 | Next: per-zone results (Level 2), more inputs, or more cities |

## 8. Notes

- **EnergyPlus version:** all training data uses **24.2** (the version on the desktop). Do not mix versions within one training set; if we upgrade, re-run everything. The stage 1 table was made on 26.2; one design matched within 0.05 % (2026-11-27), and B0 checks ~20 more.
- The raw stage 1 outputs (`sim/runs/`) are not in git, but `game/data/blr.bin` holds every result the benchmark needs.
