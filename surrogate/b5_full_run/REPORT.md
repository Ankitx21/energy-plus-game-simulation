# B5: Full simulation run, 60,000 Bengaluru homes

**Result: done. All 60,000 buildings simulated with no errors. All 12 physics checks pass.**

## What ran

| | |
|---|---|
| Buildings | 60,000 realistic Bengaluru homes (Latin hypercube, `surrogate/samples/lhs_60000_s2_w.jsonl`, seed 2) |
| Cooling mix | 36,000 AC, 15,000 mixed (fans + AC on hot hours), 9,000 fans only (60 / 25 / 15, as decided in B4) |
| AC hours | nights 16,971, nights + afternoons 17,009, all day 17,020 |
| Size | 60–500 m², median 237 m², 1–4 floors |
| Settings | accurate (EnergyPlus 24.2, typical-year Bengaluru weather), 30 at a time |
| Time | 6 h 01 min, about 166 buildings a minute |
| Errors | 0 |
| Gaps in the outputs | 0 |
| Results | `surrogate/runs/lhs_60000_s2_w/results.jsonl` (99 MB, not in git: rebuild with `run_samples.py`) |

Together with the 2,000-building pilot from B4, B6 has 62,000 buildings to learn from.

## Typical outputs (5th percentile / median / 95th percentile)

| Output | AC homes | Mixed homes | Fans only |
|---|---|---|---|
| Cooling, kWh of heat per m² a year | 11.6 / 72.4 / 228 | 1.3 / 6.7 / 29.8 | none |
| Comfortable hours (IMAC) | 87 / 97 / 100 % | 83 / 93 / 100 % | 81 / 88 / 93 % |
| Peak cooling, W/m² | 37 / 75 / 138 | 24 / 47 / 85 | none |
| Hottest indoor temperature, °C | 25.3 / 30.4 / 33.8 | 29.0 / 31.4 / 34.3 | 30.9 / 32.6 / 35.1 |

Heating is zero everywhere, which is expected for Bengaluru. The wide spread in AC cooling (about 20 times from the 5th to the 95th percentile) comes from AC hours, setpoint, glass and roof. That spread is what the model has to learn.

## Physics checks on EnergyPlus itself

`physics_pairs.py` changes one input at a time on 130 base homes (809 buildings) and checks that EnergyPlus moves the right way. A small move of under 0.5 % counts as "no change", which is also accepted.

| Change | Output checked | Pairs | Right way |
|---|---|---|---|
| Lower glass SHGC | cooling | 100 | 100 % |
| White roof (absorptance 0.25) | roof heat | 77 | 100 % |
| AC setpoint 2 °C higher | cooling | 71 | 100 % |
| Two more occupants | cooling | 75 | 100 % |
| Lighting 2 W/m² lower | cooling | 64 | 100 % |
| AC all day instead of nights | cooling | 32 | 100 % |
| Smaller windows (0.1 less each) | cooling | 51 | 100 % |
| Lighter wall colour | wall heat | 89 | 100 % |
| Add a 0.9 m chajja | cooling | 34 | 100 % |
| Add a 0.9 m chajja | window sun | 40 | 100 % |
| Insulate a darker roof (colour 0.5 or more, U to 0.5) | roof heat | 29 | 100 % |
| White roof, fans-only home | hottest indoor | 17 | 100 % |

### A real finding: insulating a white roof can raise cooling

The first version of the roof check also changed the roof colour, which was a mistake in the test. With that fixed (insulation only, colour unchanged), insulating did **not** always reduce roof heat. Of 73 homes, 19 got more heat through the roof once insulated, and 12 of 61 AC homes needed slightly more cooling. Every one of those 19 had a light roof (colour 0.45 or less).

The reason is that a white roof takes in little sun by day and gives heat back to the cool night sky. Insulation blocks that night-time escape more than it blocks the small daytime gain. This is a known effect in mild climates like Bengaluru's, so EnergyPlus is right and the simple rule "insulation always helps" is wrong. The check now covers darker roofs only, where insulation clearly helps (29 of 29). The model will learn the white-roof effect from the data. The tool's advice should not tell people to insulate a roof that is already white.

## Files

- `physics_pairs.py`: builds the one-change pairs (`make`) and checks directions (`check`)
- Logs (not in git): `surrogate/b5_full_run.log`, `surrogate/b5_physics.log`

## Next

B6: train the final model on all 62,000 buildings and test it against the held-out buildings, the 64 test homes and the stage 1 game results.
