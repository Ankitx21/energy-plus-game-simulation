# B2 report: a model builder for any box-shaped home

**Date:** 2026-11-27 · **Script:** [check_builder.py](check_builder.py) · **Raw numbers:** [results.json](results.json)

## Verdict

**All gates pass.** The pipeline can now simulate any box-shaped Bengaluru home described by the 23 agreed inputs, and the stage 1 game pipeline is provably unchanged.

| Gate | Result |
|---|---|
| 0. Stage 1 unchanged | All 20,736 game models (fast and accurate) and their 3D geometry are **byte-identical** to before ✅ |
| 1. Geometry does what the inputs say | 2,000 random buildings: floor area, aspect, window ratio per facade, windows fit on the wall, wall U-value and heat capacity, roof U-value all exact ✅ |
| 2. Stage 1 through the new inputs | 50 game designs described by the 23 inputs vs the exact game table: full-AC cooling within 0.41 %, comfort within 0.2 points, peak within 3.4 % ✅ |
| 3. Random buildings run | 200 of 200 random buildings ran in EnergyPlus (accurate settings) with no errors ✅ |

## What changed

**One builder, not two.** Instead of a second copy of the model builder, [sim/make_idf.py](../../sim/make_idf.py) now builds from a *spec* (a physical description: sizes, window ratio per direction, layers, schedules). A game design is translated into a spec (`spec_from_design`), and the surrogate's 23 inputs are translated into a spec by [surrogate/spec.py](../spec.py) (`spec_from_inputs`). Both go through the same code, so later fixes reach both.

- [sim/make_idf.py](../../sim/make_idf.py): `geometry(spec)` and `make_idf_spec(spec)`; the old `building_geometry(design)` and `make_idf(design)` still work and give identical output.
- [sim/simulate.py](../../sim/simulate.py): `run_spec(spec)` runs any building; `run_design(design)` is a thin wrapper.
- [sim/inputs.py](../../sim/inputs.py): two fixed numbers became rules that give the same stage 1 values: **one window per 5 m of wall, rounded up** (15 m → 3, 7.33 m → 2), and internal mass **per m² of floor** (slab between floors, partitions).
- [surrogate/spec.py](../spec.py): the input ranges, `spec_from_inputs`, `inputs_from_design`, and a simple random building generator (B3 replaces it with Latin hypercube sampling).

**How walls and roofs are built from numbers:**
- **Walls** are one uniform layer with the chosen U-value and heat capacity. For a uniform layer these two numbers fully decide how it stores and passes heat; thickness then makes no difference. **This changes one B1 input:** wall heaviness becomes **heat capacity in kJ/m²K** (AAC 142, brick 386, rammed earth 518) instead of light / medium / heavy, so brick and rammed earth are no longer lumped together. The B7 material picker fills the number in for users.
- **Roofs** are the stage 1 RCC slab with XPS insulation above it, as thick as needed for the chosen U-value. The roof U-value range is now 0.4–3.25 (3.25 = bare slab).
- **Fans** scale with floor area (stage 1: 6 fans for 220 m²).

## Gate 2 in detail

Describing a real layered wall as one uniform layer is the one approximation in the new inputs. It costs very little:

| Wall | Designs | Yearly cooling, worst | Mean | Comfort, worst | Peak, worst |
|---|---|---|---|---|---|
| Brick | 21 | 1.3 % | +0.03 % | 0.2 pts | 3.1 % |
| AAC (plaster both sides) | 18 | 1.7 % | +0.42 % | 0.2 pts | 3.4 % |
| Rammed earth | 11 | 1.5 % | +0.10 % | 0.2 pts | 0.9 % |

Every design above 0.5 % is in **mixed mode**, where the AC runs very little: the largest gap is **73 kWh a year**. All full-AC designs are within 0.41 %. The gate was therefore set as "yearly cooling within 0.5 % **or** 100 kWh, comfort within 0.5 points". This is the floor of how well the trained model can match the 20,736 game results; it is well inside the B6 target (5 %).

## Gate 3 in detail

200 random buildings across all the ranges, accurate settings, 30 at a time on the desktop:
- No errors; at most 4 EnergyPlus warnings per run.
- Cooling load 0–384 kWh/m²·yr, comfort 72–100 %, hottest indoor 37.3 °C.
- The 384 is a sensible extreme, not a bug: a 3-storey tower on a 33 m² footprint, 10 occupants, AC 24 hours a day at 23.5 °C, leaky and sun-exposed glass.
- **Average 11.5 s per run** with 30 in parallel (random buildings are often larger than the game house) → about **155 runs/min**, so 30,000 training runs take about **3¼ hours** (B0 estimated 2 h from the game house).

## Notes for B3 (sampler)

- **Unrealistic people density:** the ranges allow 10 people in 60 m². Proposal: limit occupants to between 1 per 60 m² and 1 per 10 m² of floor.
- **Very thin insulation:** roof U-values between about 2 and 3.25 are reached with 0.1–5 mm of XPS. Thermally this is right (it only adds resistance); physically such roofs would use tiles or brick-bat coba instead. Not worth modelling separately.

## How to re-run

```
.venv\Scripts\python surrogate\b2_builder\check_builder.py               # ~6 min on the desktop
.venv\Scripts\python surrogate\b2_builder\check_builder.py --skip-identity  # skip the 20,736-model fingerprint
```
