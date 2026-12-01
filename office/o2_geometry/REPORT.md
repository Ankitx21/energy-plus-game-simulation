# O2: geometry engine

**Result: gate passed (2026-12-01).** The engine turns each template into a footprint and splits it into the zones ECSBC 2024 prescribes:
- a perimeter zone within 5 m of every outside wall
- core zones for the rest
- separate ground, middle and top floors

2,000 random buildings across all template ranges pass every check, and the pictures look right.

## What it does

```
template + sizes + orientation ──► footprint (corner points) ──► perimeter zone per wall + core ──► floor types
   "L, 60/45/15 m, 30°"              rotated clockwise             facing direction, N/E/S/W group,     ground / middle ×n / top
                                                                    wall length, area, outline            (or "single" for 1 floor)
```

| File | What it is |
|---|---|
| [geometry.py](geometry.py) | the engine: templates, rotation, zoning, floor types |
| [test_geometry.py](test_geometry.py) | the gate: fixed cases + 2,000 random buildings (`python office/o2_geometry/test_geometry.py`, ~7 s) |
| [draw.py](draw.py) | writes the pictures below and the summary table |
| [pictures/](pictures/) | one SVG per example (open in any browser) |

## Gate checks

| Check | Result |
|---|---|
| Zone areas add up to the footprint area (every building) | ✅ 2,000 / 2,000 |
| One perimeter zone per outside wall, with facing direction and N/E/S/W group | ✅ |
| 300 random points per building each fall in **exactly one** zone (no gaps, no overlaps) | ✅ 600,000 points |
| Every perimeter point within 5 m of its own wall; every core point at least 5 m from every wall | ✅ |
| Fixed cases: rectangle core 30 × 10 m; rotation turns south to west; octagon faces the 8 compass points; 10 m deep block has no core; courtyard core area exact; floor types | ✅ |
| Out-of-range sizes are refused | ✅ |
| **The test can fail:** a 4 m strip and a missing zone were both caught | ✅ |

## Examples

| Example | Orientation | Footprint m² | Perimeter zones | Core m² | Perimeter area by group N / E / S / W, m² |
|---|---|---|---|---|---|
| rectangle 40 × 20 | 0° | 800 | 4 | 300 | 175 / 75 / 175 / 75 |
| rectangle 60 × 10 (narrow) | 45° | 600 | 4 | 0 | 25 / 275 / 25 / 275 |
| L 60 / 45, depth 15 | 30° | 1,350 | 6 | 400 | 275 / 200 / 275 / 200 |
| U 60, arms 40, depth 15 | 0° | 1,650 | 8 | 500 | 275 / 300 / 275 / 300 |
| courtyard 60 × 45, depth 15 | 15° | 2,250 | 8 | 750 | 450 / 300 / 450 / 300 |
| octagon 40 | 0° | 1,325 | 8 | 746 | 145 / 145 / 145 / 145 |

Pictures: [rectangle](pictures/rectangle.svg), [narrow rectangle](pictures/rectangle_narrow.svg), [L](pictures/L.svg), [U](pictures/U.svg), [courtyard](pictures/courtyard.svg), [octagon](pictures/octagon.svg).

## Decisions made in this task

- **Orientation:** at 0° a template's length runs west → east. Orientation turns the whole footprint **clockwise**, like a compass bearing.
- **Corners:** two neighbouring strips meet on the line that halves the corner (a mitred split). This is the usual core-and-perimeter split, as in OpenStudio and Dragonfly. At an inside corner (in an L or U), the small square there counts as perimeter.
- **Walls facing exactly 45°, 135° and so on** (an octagon's diagonal walls, or anything rotated 45°) go to the next group clockwise: NE → E, SE → S, SW → W, NW → N. ECSBC says "within ±45°" without saying where the boundary falls, so we fixed it this way.
- **Courtyard:** the inner walls get their own perimeter zones; the core is a ring.
- **Floors:** 1 floor = "single" (it has both the ground and the roof); 2 floors = ground + top; 3 or more = ground + middle (one set of zones with a multiplier) + top.
- **Zones kept per wall**, not merged by direction yet: the code allows merging walls within 45°, but keeping them separate costs nothing here. Later tasks can merge.
- **No new libraries:** plain Python, and the pictures are hand-written SVG.

## Limits

- Templates only; free drawing comes later, and will need checks that a drawn shape doesn't cross itself.
- Wings must be at least 10 m deep. Narrower wings (all perimeter, with strips that would overlap) are refused, not handled.
