# Plan: office energy check for any building shape

**How we work:** one task at a time, with a git branch per task (`task/o2-...`) that is merged into main and tagged (`o2`). Each task ends with a **gate**, a check that must pass before the next task starts. Each task also adds a chapter to [PROCESS.md](PROCESS.md) explaining what was done and how, so every step can be explained to someone else.

**Standard:** the method follows India's building energy code, **ECSBC 2024**, and its whole building performance method: every design is compared with an automatically made code baseline. See [o1_scope/ECSBC_RULES.md](o1_scope/ECSBC_RULES.md).

**Start small:** Bengaluru only (the weather file and EnergyPlus 24.2 setup we already have) and offices only. Other cities and building types come later, only if the gates pass.

## Tasks

| # | Task | What happens | Gate (done when) |
|---|---|---|---|
| **O0** | **Setup** | Create this folder, the plan and the process log | Folder in git |
| **O1** | **Scope and inputs** | Agree on: shapes to support, inputs and ranges, office assumptions (hours, people, computers, AC type), perimeter depth, and what results to show | Input table signed off below |
| **O2** | **Geometry engine** | Python code that takes a footprint (a list of corner points) and splits it into perimeter zones (within 5 m of an outside wall, as the code defines them, with the direction each façade faces), core zones, and separate ground and top floors. Also draws a picture of the result | Test shapes (rectangle, L, U, courtyard, octagon, a skewed shape): zone areas add up to the floor area; every outside wall belongs to exactly one perimeter zone; the pictures look right |
| **O3** | **Full EnergyPlus model of any shape** | Build a complete multi-zone EnergyPlus model (IDF) of the real shape: every zone, every floor, the real walls between zones, the building shading itself, and the **real AC system** (split, VRF, chilled water + fan coils, chilled water + VAV) sized automatically. Also build the **code baseline** from it (ECSBC Table 12-1: code U-values, WWR ≤ 40%, VRF or chiller + VAV, 4 rotations averaged). These full models are the **"truth"** we compare against, and the files a real compliance submission would use | Runs without errors for all test shapes; floor and window areas match the inputs; heat in ≈ heat out for each zone |
| **O4** | **Proof test (go / no-go)** | Take ~20 offices of different shapes. Run each two ways: (a) the full model from O3, (b) the separate pieces (shoeboxes), added up. Compare | Pieces added up give yearly cooling within **10%** of the full model on most buildings, the ranking ("is design A better than B?") is right ≥ 95% of the time, and the compliance level matches. **If this fails, the idea needs changing before any ML** |
| **O5** | **Zone sampler + pilot** | Define the inputs of one piece (direction, depth, glass, walls, floor position...). Draw a few thousand pieces, simulate them, and train a first model. Check how accuracy improves with more data | Real accuracy numbers; decide how many runs the full set needs |
| **O6** | **Full run + training** | Simulate the number O5 points to. Train the model (same method as the house model: a set of 5 neural networks) | Accuracy targets below met on held-out pieces |
| **O7** | **Validation on whole buildings** | 200+ new full multi-zone models of realistic offices (not used in training). Compare full EnergyPlus against pieces + ML | Targets below met on whole buildings |
| **O8** | **Browser tool** | Draw or pick a footprint, enter the values, and see instant results: building totals, per-zone view, heat by source, AC size, bill | Works offline from a local server; matches the Python results |
| **O9** | **Try it with users** | 3–5 architects use it on a real project | List of feedback and decision on the next step |

## Accuracy targets (whole building, pieces + ML vs full EnergyPlus)

| Output | Target |
|---|---|
| Yearly cooling / energy use | within 10% on 9 of 10 buildings |
| Peak cooling (AC size) | within 15% |
| Per-zone yearly cooling | within 15% |
| Ranking: "is design A better than B?" | right at least 95% of the time |
| Energy savings vs the code baseline (PES) | within ±3 percentage points |
| Compliance level (none / ECSBC / ECSBC+ / Super) | right on at least 95% of buildings |

These are looser than the house model's targets because the pieces method adds its own error (see [PROCESS.md](PROCESS.md), "Where adding up pieces goes wrong"). O1 can tighten them.

## Inputs (proposed; agreed in O1)

**Superseded:** the full list, ranges and AC systems are in [o1_scope/SCOPE.md](o1_scope/SCOPE.md).

| Group | Input | Note |
|---|---|---|
| Shape | Footprint | template (rectangle, L, U, courtyard, octagon) with sizes, or corner points |
| | Floors, floor-to-floor height | |
| | Orientation | rotation of the whole footprint |
| Façades | Window-to-wall ratio | per façade, or one value for all |
| | Glass U-value, SHGC, shading depth | |
| Envelope | Wall U and mass, roof U and colour | |
| Use | Occupancy density, lighting W/m², equipment W/m², office hours | standard office defaults, editable |
| HVAC | AC setpoint, AC type / efficiency | |

**Kept fixed at first:** Bengaluru weather, perimeter depth 5 m (the code's rule), no neighbouring buildings.

## Decisions to take along the way

| When | Decision |
|---|---|
| O1 | Shapes, inputs, ranges, office assumptions, results to show |
| O4 | Go / change the method (e.g. add a self-shading input per zone) |
| O5 | How many simulation runs for O6 |
| O9 | Next: more cities, building types, or more inputs |

## Open questions

- ~~Ideal or real AC?~~ Decided in O1: real systems, with a two-layer method (loads by pieces, systems per building).
- How do we handle a courtyard's own climate? Probably ignore it at first and list it as a limit.
