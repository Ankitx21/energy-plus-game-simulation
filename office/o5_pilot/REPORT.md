# O5: pilot (first ML model on pieces)

**Result: gate passed (2026-12-01).** A first neural network trained on only 2,400 simulated pieces predicts unseen pieces with a typical error of 2.9%. Used on the 25 whole offices from O4 (every zone predicted, then added up), it gives yearly cooling within **2.7% typical, 9.4% worst** of full EnergyPlus. All 25 are within 10%. The learning curve is still falling steeply, so the full run (O6) needs about **40,000 pieces**, roughly **40 minutes** of simulation.

Time taken: about 15 minutes of computing, 12:51–13:05. The 3,000 pieces themselves took about 4 minutes on 30 parallel EnergyPlus runs.

## What changed before the pilot (your three additions)

| New input | How it works | Check |
|---|---|---|
| **Office hours and days** | The code's office day (Table 12.13) moved to any start (7–10) and end (17–22). 5 days, 5.5 (Saturday until 13:00) or 6 days | At 9–18 it reproduces the code table exactly (automatic assert). 8–20 × 6 days: equipment 35.7 kWh/m², which matches the hand calculation exactly |
| **Wall colour** (solar absorptance 0.2–0.9) | outer surface of the wall | white 90.2 < default 91.2 < dark 91.8 kWh/m² ✅ |
| **Side fins** (0–1 m) | a vertical fin on each side of every window | 1 m fins: 91.0 < 91.2 ✅ |

Defaults are unchanged (9–18, 5 days, absorptance 0.6, no fins), so all O3 results stay the same. Fins and overhangs thinner than 5 cm are treated as none, because EnergyPlus can't draw them; one piece failed on this before the fix.

## The piece

A piece is one zone simulated on its own ([pieces.py](pieces.py)): a 10 m wide room with one outside wall, or a 10 × 10 m core. It is described by **24 numbers, nothing about the building's shape**:

| Group | Inputs (range) |
|---|---|
| Zone | perimeter or core · floor: ground / middle / top / single · facing 0–360° · depth 2.5–5 m (floor area ÷ wall length) · floor height 3–4.5 m |
| Façade | WWR 10–90% · glass U 1.2–5.8 · SHGC 0.15–0.85 · overhang 0–2 m · fins 0–1 m |
| Envelope | wall U 0.2–2.5 · wall mass light / medium / heavy · wall colour 0.2–0.9 · roof U 0.2–2.5 · roof reflectance 0.1–0.8 · air leakage 0.1–1 ach |
| Use | lighting 3–14 W/m² · equipment 5–25 W/m² · 4–25 m² per person · fresh air 0.5–2× the ASHRAE rate · setpoint 22–27 °C · start 7–10 · end 17–22 · 5 / 5.5 / 6 days |

These were drawn with a **Latin hypercube** (every range evenly covered, like the house model). The ideal AC gives the heat to remove. Each piece produces: yearly cooling (kWh/m²), monthly cooling, peak (W/m²), and a typical day per month (12 × 24 hourly values, needed later by the system layer).

## Learning curve (600 pieces the models never saw)

| Training pieces | Trees (LightGBM): yearly, median error | Within 5% | Neural network: yearly, median error | Within 5% | Within 10% | NN peak, median |
|---|---|---|---|---|---|---|
| 500 | 8.9% | 26% | 7.9% | 36% | 64% | 8.8% |
| 1,000 | 8.0% | 33% | 4.9% | 50% | 81% | 7.0% |
| 1,500 | 6.5% | 40% | 4.0% | 58% | 86% | 5.3% |
| 2,400 | 5.1% | 48% | **2.9%** | **70%** | **91%** | 4.6% |

- **The neural network is clearly better** than trees, as it was for the house model.
- **The error is still falling fast**: each doubling of data cuts it by about 35–40%. The house model needed 60,000 runs for 1.3%. Extending the curve, **about 40,000 pieces** should bring pieces to ~1–1.5% typical and over 95% within 5%.

## Whole offices (the real test)

Each of the 25 O4 offices was turned into its pieces: every zone's facing, depth and floor type, plus the design's glass, walls and use. The network predicted each zone, and the results were added up by area.

| | Median error | Worst | Within 5% | Within 10% |
|---|---|---|---|---|
| ML pieces vs full EnergyPlus (yearly cooling) | **2.7%** | 9.4% | 16/25 | **25/25** |
| (for comparison) simulated standard pieces vs full, from O4 | 1.6% | 6.7% | 24/25 | 25/25 |

The ML currently adds about 1–2 points to the method's own error. The larger misses (+6 to +9%) are a pattern, not random:
- **efficient designs** (low SHGC, low lighting): good_L +8.0%, good_U +8.4%
- **single-storey buildings** (courtyard_1 +9.4%, U_2 +8.6%, octagon_2 +8.1%)

Both are thinly covered with 2,400 pieces. Only a quarter of the pieces are single-floor, and few combine several efficient values at once. More data is the fix. If O6 still shows this pattern, sampling will be weighted towards those regions.

## Decision

**Go to O6** with **40,000 pieces** (about 40 minutes on 30 parallel runs). Train an ensemble of 5 networks for yearly, monthly, peak and the typical-day profiles. Then build the system layer (cooling → electricity for split, VRF and chillers) and check against full EnergyPlus.

## Files

[pieces.py](pieces.py) (piece definition and sampler), [train_pilot.py](train_pilot.py) (learning curve and O4 building test), [pilot_results.json](pilot_results.json). The 3,000 simulated pieces are in `data/data.jsonl` (not in git, 3 MB; recreate with `python office/o5_pilot/pieces.py 3000`).
