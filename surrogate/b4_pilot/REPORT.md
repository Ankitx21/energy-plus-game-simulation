# B4 report: pilot (2,000 buildings + 64 test homes)

**Date:** 2026-11-27 · **Script:** [pilot.py](pilot.py) · **Experiments:** [experiments/](experiments/) · **Raw numbers:** [results.json](results.json)

## Verdict: adjust, then go

A first model already **ranks designs correctly 97 % of the time** and predicts **comfort within 3 points for 94 %** of buildings, both meeting the goals. **Yearly AC cooling is far from the 5 % goal** (27 % of buildings within 5 %). The experiments show why and what to do: the full run needs **many more AC buildings**, so B5 becomes **60,000 buildings, 60 % of them with AC** (about 6 hours on the desktop).

## Pilot accuracy (model trained on 1,600 random buildings, tested on 400 others)

| Measure | Result | Goal |
|---|---|---|
| Ranking: which of two designs cools more | **96.8 %** ✅ | 95 % |
| Ranking: which of two designs is more comfortable | **97.1 %** ✅ | 95 % |
| Comfort within 3 points | **94 %** ✅ | 90 % |
| Peak cooling (AC size) within 10 % | 69 % (90 % within 17 %) | 90 % |
| Yearly AC cooling within 5 % | 27 % (typical error 8 %, 90 % within 28 %) | 90 % |
| Monthly AC cooling within 8 % | 40 % | 90 % |
| Heat-gain breakdown (roof, air, walls, windows), fans, hottest temperature | R² 0.95 – 0.99 | — |

**Real-home test set (64 homes):** comfort within 3 points for 98 %; AC cooling typical error 6–20 % by housing type, worst for glass-heavy villas (20 %). **Stage 1 game designs (20,736):** comfort within 3 points for 99 %; AC cooling off by 6 % on average. Part of that offset is expected: the game table used fast EnergyPlus settings, the model learned accurate ones (B0).

## What the experiments found

1. **EnergyPlus is smooth, but cooling is extremely sensitive to the AC setpoint** ([setpoint_smoothness.py](experiments/setpoint_smoothness.py)). In one test house, every 0.2 °C of setpoint changes yearly cooling by 5–7 % (188 kWh/m² at 23 °C, 100 at 25 °C), because Bengaluru's outdoor temperatures sit right around typical setpoints. Changing floor area, wall U-value or shape moves cooling by tenths of a percent. The setpoint alone accounts for ~64 % of what the model uses. This is real physics, and it makes "within 5 %" a demanding target.
2. **Model changes that helped** ([model_variants.py](experiments/model_variants.py)): predicting the logarithm of energy results (percentage accuracy instead of kWh accuracy; 90 % error bound from 41 % to 28 %), slower learning with smaller trees, and coding "no AC" as missing. All are now in [train.py](../train.py) / [features.py](../features.py).
3. **Changes that did not help enough:** weather degree-hours as features, trees with linear leaves, a neural network (same ~11 % typical error at this size), and a simple hourly physics estimate as a feature ([physics_estimate.py](experiments/physics_estimate.py): typical error 8.5 % → 8.0 %; the estimate alone correlates only 0.67 with EnergyPlus because it ignores thermal mass and ventilation).
4. **Simulating each AC building at four fixed setpoints and interpolating** ([four_setpoints.py](experiments/four_setpoints.py)): interpolation itself is almost free (0.2 % typical, 1.1 % worst tenth), and it helps a lot with few buildings. But for the same computer time, four different buildings teach the model more than one building at four setpoints ([learning_slopes.py](experiments/learning_slopes.py)). **Not used.**
5. **The real lever is the number of AC buildings.** On AC buildings alone, typical error falls as n^−0.35 to n^−0.45 (11.5 % at 550 → about 3 % projected at 10,000). Hitting "90 % within 5 %" needs roughly 30,000+ AC buildings. (The all-building curve above falls more slowly because non-AC buildings dilute it.)

## Decision for B5

| | |
|---|---|
| Buildings | **60,000**, Latin hypercube, seed 2, realism rules as B3 |
| Cooling mix | **60 % AC, 25 % mixed-mode, 15 % fans only** (`sample.py --cooling-weights 0.6,0.25,0.15`): comfort and ranking already pass with few buildings; AC cooling needs the most |
| Settings | EnergyPlus 24.2, accurate |
| Time | ~6 hours at 165 runs/min (resumable) |
| Then (B6) | Compare trees and a neural network on the full data; neural networks often improve faster than trees as data grows |

**Honest expectation:** comfort, ranking and peak should meet their goals. Yearly AC cooling should reach a typical error of about 2–3 %; whether 90 % of buildings land within 5 % is uncertain and is what B6 measures.

## Also fixed in B4

- **A builder bug:** a wall facing 359.97° was rounded to 360.0°, which EnergyPlus rejects (1 of 2,000 pilot runs). Now wrapped to 0–360. All 20,736 stage 1 models remain byte-identical.

## How to re-run

```
.venv\Scripts\python surrogate\run_samples.py surrogate\samples\test_homes.jsonl
.venv\Scripts\python surrogate\run_samples.py surrogate\samples\lhs_2000_s1.jsonl        # ~12 min
.venv\Scripts\python surrogate\b4_pilot\pilot.py                                         # ~10 min
```
