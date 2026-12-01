# Office energy check for any building shape

**Status:** O0–O6 done. O6: final model on 43,000 pieces (yearly cooling per zone within 0.58% typical; whole offices within 1.84% typical, 5.75% worst) + system layer for split / VRF / chillers (energy per m² within 1–3% typical): [o6_train/REPORT.md](o6_train/REPORT.md). O7 (final check on 150 new offices) running.

**Standard:** results follow ECSBC 2024's whole building performance method: the design is compared with an automatic code baseline, giving energy per m² (MEPI), savings (PES) and the compliance level. See [PLAN.md](PLAN.md).

## The problem

Architects in India need quick energy feedback on office designs of **any shape** (L, U, courtyard, octagon, or any footprint they draw) while the design is still changing. Today this needs a full EnergyPlus model, an expert, days of work and often paid software. Fast tools exist, but they are paid and not built for India. Free tools are slow or need experts.

**Goal:** a free browser tool. The user enters an office building (footprint shape, floors, glass, walls, roof, AC) and gets energy results in seconds that stay close to what a full EnergyPlus model would say. It is meant for comparing options early in design, not for certification or predicting bills.

## The idea in one picture

```
 drawn footprint ──► split into zones ──► trained model per zone ──► add up by area ──► building results
 (L, courtyard,      perimeter zone per     "a west-facing perimeter    totals + a per-zone view
  octagon...)        façade + core zones     zone with this glass gives  ("west zone: AC 6 tons")
                                             X kWh/m²"
```

Any shape breaks down into the same two kinds of pieces: **perimeter zones** (one per façade, each facing a direction) and **core zones**. If a model learns how one piece behaves, it can add up the pieces of any building. India's code (ECSBC 2024) zones buildings exactly this way: perimeter within 5 m of an outside wall, plus core. Research calls the add-up-the-pieces approach the **shoebox method** (Dogan & Reinhart, *Shoeboxer*, Energy and Buildings 2017). The full explanation is in [PROCESS.md](PROCESS.md).

## Files

| File | What it is |
|---|---|
| [PLAN.md](PLAN.md) | Tasks O0–O9, each with a check it must pass before the next task starts |
| [o1_scope/](o1_scope/) | Scope, inputs and the ECSBC 2024 rules we follow |
| [o2_geometry/](o2_geometry/) | Templates → ECSBC perimeter/core zones, with tests and pictures |
| [o3_full_model/](o3_full_model/) | Full EnergyPlus model (proposed + ECSBC baseline), runner, compliance calculation, gate |
| [o4_pieces/](o4_pieces/) | Go/no-go test: full building vs zones simulated one at a time (25 offices) |
| [o5_pilot/](o5_pilot/) | Piece definition, sampler, first models, learning curve |
| [o6_train/](o6_train/) | 40,000-piece training run, final model, system layer (cooling → electricity) |
| [PROCESS.md](PROCESS.md) | **Every method we use, explained in plain language.** Each task adds a chapter |

Code and results go in subfolders per task (`o2_geometry/`, `o3_full_model/`, ...), as in [surrogate/](../surrogate/).
