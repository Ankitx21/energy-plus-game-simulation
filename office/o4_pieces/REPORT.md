# O4: can any shape be worked out from its zones? (go / no-go)

**Result: GO (2026-12-01).** Building totals worked out from zones simulated one at a time match the full building in EnergyPlus very closely:
- yearly cooling: typical error 0.4%, worst 2.4%
- the compliance level is the same on 24 of 25 offices, and the one miss sits exactly on the 25% boundary
- every "is design A better than B?" comparison is right

Even **standard** pieces, where the building is described only by zone type, direction and area (the "alphabet" the ML will learn), stay within 6.7%.

## What we tested

25 offices: 20 random ones (4 per template: rectangle, L, U, courtyard, octagon) with random sizes, rotation, 1–6 floors, glass, walls, roof, overhangs, lighting and split or VRF AC, plus 5 efficient ones (one per template) so the higher compliance levels are covered. In total 460 zones and about 3,500 EnergyPlus runs. Every office was worked out three ways:

| Method | What it means |
|---|---|
| **Full** | the whole building in EnergyPlus (O3): the truth |
| **Exact pieces** | every zone simulated **on its own**, with its real shape and size, but no neighbouring zones (inside walls let no heat through) and no other wings to cast shade; the results added up |
| **Standard pieces** | one **standard room per zone type**: a 10 m × 5 m perimeter room facing the zone's direction, or a 10 m × 10 m core, per floor type (ground, middle, top); its result per m² × the zone's real area |

- **Part A (building physics):** an ideal AC that removes exactly the heat needed, so we compare heat to remove, not equipment.
- **Part B (what the user sees):** the real AC plus the ECSBC baseline (4 rotations), giving MEPI, PES and compliance level, full vs exact pieces.

Code: [pieces_test.py](pieces_test.py) (runs everything; results cached per building), [analyse.py](analyse.py) (the numbers below; full output in [analysis.md](analysis.md)), [results.json](results.json).

## Results

| Pieces vs full | Typical (median) error | Worst | Within 10% | Within 5% |
|---|---|---|---|---|
| Yearly cooling load, **exact** pieces | **0.4%** | 2.4% | 25/25 | 25/25 |
| Yearly cooling load, **standard** pieces | **1.6%** | 6.7% | 25/25 | 24/25 |
| Peak cooling load, exact pieces | 0.6% | 11.3% | 24/25 | 19/25 |
| Peak cooling load, standard pieces | 2.1% | 10.1% | 24/25 | 19/25 |
| Energy per m² with real AC (MEPI), exact pieces | 0.6% | 4.3% | 25/25 | 25/25 |
| Savings vs baseline (PES) | 0.5 points | 3.8 points | — | — |

| Check | Result | Target (PLAN.md) |
|---|---|---|
| Compliance level identical | **24/25 (96%)** | ≥ 95% ✅ |
| Ranking by MEPI ("is A better than B?", pairs ≥ 5% apart) | **248/248** | ≥ 95% ✅ |
| Ranking by PES (pairs ≥ 2 points apart) | **278/278** | ≥ 95% ✅ |
| Yearly cooling within 10% | 25/25 | most buildings ✅ |
| PES within ±3 points | 24/25 | 9 of 10 ✅ |
| Peak within 15% | 25/25 | ✅ |

**The one level miss:** good_L has full PES 24.7% (ECSBC+) and pieces 25.2% (Super ECSBC). The error is 0.5 points, but the threshold is 25%. Any estimate flips near a boundary, so **the tool should flag results within about ±2 points of a level threshold** as "close to the boundary; check with a full model".

### By shape

| Template | Yearly cooling, exact (mean) | Yearly cooling, standard (mean) | PES difference (mean) |
|---|---|---|---|
| rectangle | −1.4% | −1.1% | +0.3 points |
| L | −0.2% | +0.6% | 0.0 |
| U | −0.2% | +0.5% | +0.3 |
| courtyard | +0.6% | +3.5% | −1.0 |
| octagon | −0.4% | −0.6% | +1.0 |

**Self-shading turned out small.** Courtyard and U wings shading each other changed totals by under 1% for these proportions, because Bengaluru's sun is high most of the year.

## What we learned

1. **Your idea holds for building totals.** Each zone's energy depends almost only on its own façade, glass, floor position and use. Adding up independently simulated zones gives the building.
2. **Heat moves between zones; the total doesn't change.** Per zone, the errors are larger (exact: median 3.4%, 90% of zones within 10.7%). The worst are **thin core zones** (up to −66%). In the real building, heat flows from the hot perimeter strips into the core through the inside walls. Alone, the core doesn't get that heat, and the perimeter keeps it instead. So the **building total stays right, but the split between zones shifts**. Per-zone results (for sizing each zone's AC unit) need care; building results are solid.
3. **Standard pieces work almost as well**, so the ML can learn an "alphabet" of zone types. They're a little worse for courtyards and small octagons, because a real strip with angled corners has less floor per metre of wall than the 10 × 5 m standard room. **The ML should take the zone's depth (floor area ÷ wall length) as an input**, which removes most of this error.
4. **Peaks are less exact than yearly totals** (up to −11%, on a narrow 5-storey block), for the same reason as point 2: the timing of heat flowing between zones. That's still within the 15% target.

## Not tested yet

- **Chiller systems** (all 25 used split or VRF). A chiller's efficiency depends on the whole building's load at each hour, so chillers need the "system layer" from SCOPE.md §5, to be built and tested with the ML (O5–O7).
- Buildings over 12,000 m² (kept smaller for run time; their baseline is chiller + VAV).
- Very deep courtyards or narrow U gaps, where self-shading would matter more.

## Decision

**GO to O5.** Train the ML on **pieces**: single zones described by type, facing direction, depth, floor position, glass, walls, roof, use and AC. Build totals by adding up. Add the "close to a level boundary" flag. Report per-zone values with a caution until the zone-to-zone heat flow is handled.
