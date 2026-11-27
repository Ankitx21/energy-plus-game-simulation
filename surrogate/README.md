# Stage 2a: trained model for Bengaluru

Everything for the trained ("surrogate") model lives here. The plan is [docs/STAGE2_BLR_PLAN.md](../docs/STAGE2_BLR_PLAN.md); the simulation pipeline it builds on is in [sim/](../sim/).

One folder per task, each with its script(s) and a plain-language `REPORT.md`:

| Folder | Task | Status |
|---|---|---|
| [b0_trust/](b0_trust/) | B0: setup and trust check of the stage 1 pipeline | done, [report](b0_trust/REPORT.md) |
| [b1_inputs/](b1_inputs/) | B1: agreed inputs, ranges and outputs | done, [spec](b1_inputs/INPUTS.md) |

Run everything with the project environment: `.venv\Scripts\python ...` (see [docs/SETUP.md](../docs/SETUP.md)). Scratch EnergyPlus folders (`runs/`) are not kept in git.
