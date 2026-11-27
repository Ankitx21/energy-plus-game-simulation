# B1: input and output specification (Bengaluru surrogate)

**Status:** AGREED 2026-11-27 (decisions at the end). B2 (model builder) and B3 (sampler) follow this file exactly. Ranges may still be tuned after the B4 pilot.

## Rules behind the choices

1. **Every stage 1 design must be expressible** in these inputs, so the 20,736 exact results can test the model.
2. **Only inputs a designer would change early on**, and that change the energy result noticeably. Each extra input needs more training runs.
3. **Physically sensible combinations only:** the sampler rejects buildings no one would build (e.g. a 4-storey house on a 15 m² footprint).
4. Anything that is plain arithmetic stays in the browser (AC efficiency, solar, cost, bill, payback, CO₂), as in the game.

## Inputs

| # | Group | Input | Range / choices | Stage 1 value(s) | Notes |
|---|---|---|---|---|---|
| 1 | Shape | Total floor area | 60 – 500 m² | 220 | |
| 2 | | Floors | 1, 2, 3, 4 | 2 | Footprint (area ÷ floors) must be 30 – 250 m² |
| 3 | | Aspect ratio (long ÷ short side) | 1.0 – 3.0 | 2.05 | |
| 4 | | Orientation of the long axis | 0 – 180° | 0, 45, 90, 135 | 0° = long walls face E and W |
| 5 | Windows | Window-to-wall ratio, north-facing wall | 5 – 45 % | 10 – 40 | Windows stay 1.5 m tall on a 0.75 m sill, so 50 % is the physical limit |
| 6 | | WWR, south | 5 – 45 % | | Each wall takes the ratio of the direction it faces most closely (stage 1 rule) |
| 7 | | WWR, east | 5 – 45 % | | |
| 8 | | WWR, west | 5 – 45 % | | |
| 9 | | Glass U-value | 1.5 – 5.8 W/m²K | 5.8, 1.9 | EnergyPlus simple glazing, so any value works |
| 10 | | Glass SHGC (share of sun heat let in) | 0.20 – 0.85 | 0.82, 0.38 | |
| 11 | | Shading type | none / chajja / louvres | all three | Louvres kept so stage 1 stays testable |
| 12 | | Chajja depth | 0.3 – 1.2 m | 0.6 | Only when shading = chajja |
| 13 | Walls and roof | Wall U-value | 0.4 – 3.0 W/m²K | 2.1, 0.8, 2.1 | Wall built as one uniform layer with this U-value and the heat capacity below (B2) |
| 14 | | Wall heat capacity (thermal mass) | 20 – 550 kJ/m²K | AAC 142, brick 386, rammed earth 518 | Changed in B2 from light / medium / heavy: a number tells brick and rammed earth apart; the B7 material picker fills it in |
| 15 | | Wall colour (solar absorptance) | 0.3 – 0.8 | 0.70, 0.45, 0.65 | |
| 16 | | Roof U-value | 0.4 – 3.25 W/m²K | 3.25, 0.49 | RCC slab + XPS insulation sized to the U-value; 3.25 = bare slab (B2) |
| 17 | | Roof colour (solar absorptance) | 0.2 – 0.8 | 0.7, 0.3 | White cool roof ≈ 0.3 |
| 18 | Air and cooling | Air leakage | 0.3 – 1.5 air changes/h | 0.75 | |
| 19 | | Cooling mode + setpoint | AC at 22 – 28 °C / mixed-mode / fans only | AC 24, AC 26, mixed, fans | Mixed-mode keeps AC above 28 °C, as in stage 1 |
| 20 | | AC hours | nights (22–07) / nights + afternoons (22–07, 13–17) / all day | nights + afternoons | AC and mixed-mode only; whole house cooled in those hours |
| 21 | | Openable window share | 20 – 80 % of glass | 50 % | Drives natural ventilation, so comfort with fans only |
| 22 | People | Occupants | 1 – 10 | 4 | |
| 23 | | Lighting power | 2 – 8 W/m² | 5.0, 2.5 | |

23 inputs in all.

**Fixed, as in stage 1:** Bengaluru weather; 3.0 m floor to floor; window height and sill; daily schedules; natural-ventilation opening rules (temperatures); IMAC comfort; appliance power 3 W/m²; ground-floor slab; open site (no neighbours or trees).

**Realism rules for training buildings (B3, [sample.py](../sample.py)):** footprint 30 – 250 m²; occupants between 1 per 150 m² and 1 per 10 m²; glass U < 2.2 → SHGC ≤ 0.62, U < 3.5 → SHGC ≤ 0.78; walls under 80 kJ/m²K → U ≤ 1.0.

## Outputs

**Trained (need EnergyPlus):**

| Output | Detail |
|---|---|
| Cooling load | 12 monthly values (kWh) |
| Heating load | yearly (kWh); tiny in Bengaluru, so one number is enough |
| Fan energy | yearly (kWh); depends on indoor temperature hour by hour |
| Comfort | % of occupied hours comfortable (IMAC), % too hot |
| Peak cooling | kW, for AC size |
| Hottest indoor temperature | °C |
| Heat gains (gross) | roof; walls per facade (4); window sunlight per facade (4); window conduction; air |

**Not trained (exact arithmetic):** lighting and appliance electricity, heat from people, lights and appliances (they follow area, schedule and power directly), and everything the game's `engine.js` does.

## Training settings

- EnergyPlus 24.2, **accurate** settings (B0 recommendation; ~250 runs/min on the desktop).
- Sampling: Latin hypercube over the inputs above; rejected combinations are redrawn.

## Decisions (2026-11-27)

| Decision | Choice | Why |
|---|---|---|
| Audience first | **Architects and students** | Number inputs (U-values, SHGC, window %) plus a material picker for anyone who doesn't know the numbers (B7) |
| AC pattern | **New input: AC hours** | Stage 1's whole-house, 13 h/day AC reads ~4× typical surveyed AC homes (B0); hours are real physics in EnergyPlus |
| Extra inputs | **Openable window share** added; appliance power and floor height stay fixed | Openable share is a design choice with a big effect on fans-only comfort, Bengaluru's biggest lever; the other two are behaviour or small effects. Can be added later if users ask |
| Training settings | **Accurate** EnergyPlus settings | B0: fast settings read mixed-mode cooling up to 7 % and peak up to 23 % low |
| Wall mass input (B2) | **Heat capacity in kJ/m²K** instead of light / medium / heavy | A uniform layer is fully described by U-value + heat capacity; classes would merge brick and rammed earth. Stage 1 walls described this way match the exact results (B2 report) |
