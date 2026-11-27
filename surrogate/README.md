# Stage 2a: trained model for Bengaluru

Everything for the trained ("surrogate") model lives here. The plan is [docs/STAGE2_BLR_PLAN.md](../docs/STAGE2_BLR_PLAN.md); the simulation pipeline it builds on is in [sim/](../sim/).

Shared code: [spec.py](spec.py) (the 23 inputs and how they become an EnergyPlus model, with `sim/make_idf.py`), [sample.py](sample.py) (realistic training buildings), [test_homes.py](test_homes.py) (64 Bengaluru homes for testing only), [run_samples.py](run_samples.py) (batch runner), [features.py](features.py) + [train.py](train.py) (training tables, model fitting, accuracy scores).

One folder per task, each with its script(s) and a plain-language `REPORT.md`:

| Folder | Task | Status |
|---|---|---|
| [b0_trust/](b0_trust/) | B0: setup and trust check of the stage 1 pipeline | done, [report](b0_trust/REPORT.md) |
| [b1_inputs/](b1_inputs/) | B1: agreed inputs, ranges and outputs | done, [spec](b1_inputs/INPUTS.md) |
| [b2_builder/](b2_builder/) | B2: model builder for any box-shaped home | done, [report](b2_builder/REPORT.md) |
| [b3_sampler/](b3_sampler/) | B3: training sampler, real-home test set, batch runner | done, [report](b3_sampler/REPORT.md) |
| [b4_pilot/](b4_pilot/) | B4: pilot, 2,000 buildings; first accuracy and the plan for B5 | done, [report](b4_pilot/REPORT.md) |
| [b5_full_run/](b5_full_run/) | B5: full run, 60,000 buildings; physics checks on EnergyPlus | done, [report](b5_full_run/REPORT.md) |
| [b6_train/](b6_train/) | B6: final training on 62,000 buildings; five-network model meets all accuracy goals | done, [report](b6_train/REPORT.md) |
| [b7_tool/](b7_tool/) | B7: browser design-check tool ([tool/](../tool/)), checked against Python | done, [report](b7_tool/REPORT.md) |

Run everything with the project environment: `.venv\Scripts\python ...` (see [docs/SETUP.md](../docs/SETUP.md)). Scratch EnergyPlus folders (`runs/`) are not kept in git.
