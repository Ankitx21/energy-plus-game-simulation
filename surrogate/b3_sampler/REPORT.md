# B3 report: training sampler, real-home test set, batch runner

**Date:** 2026-11-27 · **Script:** [check_sampler.py](check_sampler.py)

## Verdict

**Ready for the B4 pilot.** The sampler spreads buildings evenly across every input while ruling out combinations nobody builds; 64 typical Bengaluru homes are set aside for testing only; the batch runner works and resumes after an interruption.

## What was built

| File | What it does |
|---|---|
| [surrogate/sample.py](../sample.py) | Draws training buildings by Latin hypercube sampling (each input's range cut into equal slices, every slice used once), with realism rules |
| [surrogate/test_homes.py](../test_homes.py) | 64 realistic Bengaluru homes (8 housing types × 8) for testing only |
| [surrogate/run_samples.py](../run_samples.py) | Simulates a sample file in parallel; resumable; failures logged and retried on the next run |

Sample files go to `surrogate/samples/` and results to `surrogate/runs/`; neither is kept in git. Both can be re-created exactly: the files are fixed by their seed.

## Realism rules for training buildings

Each rule narrows the range of one input depending on another, instead of throwing draws away, so the even spread is kept.

| Rule | Why |
|---|---|
| Footprint (area ÷ floors) 30 – 250 m² | No 4-storey towers on 15 m², no 500 m² single floor |
| Occupants between 1 per 150 m² and 1 per 10 m² | No 10 people in 60 m². The first version allowed at most 60 m² per person; the test homes showed that 4 people in a 300+ m² villa is normal, so it was relaxed |
| Glass U below 2.2 → SHGC at most 0.62; below 3.5 → at most 0.78 | Low-U glass is double or triple glazed, which always blocks some sun; U 1.5 with SHGC 0.85 does not exist |
| Walls under 80 kJ/m²K (light panels) → U at most 1.0 | Light wall panels in homes are insulated sandwich panels |

## Check results (pilot sample: 2,000 buildings, seed 1)

- **0 problems**: every building inside the ranges and realistic.
- **Even coverage:** every input's range split into tenths holds 198–201 buildings per tenth (perfect = 200), except the three narrowed on purpose: SHGC (high values only possible with single glass, so half as many), floor area (large areas need several floors) and wall U-value.
- **No accidental links between inputs:** largest correlation +0.057 (air leakage vs lighting), the size expected by chance for 2,000 buildings.
- **Choices balanced:** floors 500 each; cooling, shading and AC hours a third each.

## The real-home test set

All 64 homes are inside the training ranges and pass the realism rules. Materials come as matched packages (e.g. 230 mm brick: U 1.95–2.15, 380–410 kJ/m²K), using typical values for Indian construction.

| Type | Homes | What it is | Area | Cooling in the set |
|---|---|---|---|---|
| site_30x40_g1 | 8 | 30×40 ft site, G+1, brick or concrete block, chajjas | 140–167 m² | fans 3, AC nights 5 |
| site_20x30_narrow | 8 | 20×30 ft site, G+2/G+3, small side windows | 117–155 m² | fans 4, AC nights 4 |
| villa_40x60 | 8 | 40×60 ft modern villa, AAC, better glass, deep overhangs | 291–376 m² | AC: nights 3, evenings 3, all day 2 |
| gated_villa_glass | 8 | glass-heavy gated villa, double low-e, cool roof | 347–495 m² | AC evenings 4, all day 4 |
| compact_older | 8 | single-storey older home, brick, bare roof, leaky | 63–91 m² | fans 8 |
| eco_earth | 8 | rammed earth or CSEB, deep overhangs, insulated or brick-bat coba roof | 127–250 m² | fans 5, mixed 3 |
| builder_g2_rental | 8 | builder G+2 with rental floors, 8–10 occupants | 327–393 m² | fans 3, AC nights 5 |
| modern_midsize_mixed | 8 | newer AAC / fly ash brick house, mixed-mode | 150–237 m² | mixed 8 |

**Limits of the test set:** the narrow 20×30 houses really have neighbours on both sides (shared or shaded walls); the model treats every house as free-standing, as in stage 1. Material values are typical, not measured.

## Runner smoke test

30 buildings ran in 25 s (accurate settings, 30 workers) with no errors; running the same command again ran nothing (all already done). Results hold the inputs and every EnergyPlus output per building.

## How to re-run

```
.venv\Scripts\python surrogate\sample.py --n 2000 --seed 1       # pilot sample
.venv\Scripts\python surrogate\test_homes.py                     # test homes
.venv\Scripts\python surrogate\run_samples.py surrogate\samples\lhs_2000_s1.jsonl
.venv\Scripts\python surrogate\b3_sampler\check_sampler.py       # these checks (~1 min)
```
