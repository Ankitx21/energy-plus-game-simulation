# O1: scope and inputs

**Status:** draft for sign-off (2026-12-01).

**Decisions taken:**

| Question | Decision |
|---|---|
| Shapes | **Templates first:** rectangle, L, U, courtyard, octagon, each with sizes and rotation. Free drawing later |
| Office use | **Editable** by the user, with standard defaults |
| AC | **Real office systems** (split, VRF, chilled water), not the "ideal AC" of the house model |
| City | **Bengaluru** (same weather file as the house model) |

---

## 1. Shape templates

Every template is a footprint in metres, rotated by **orientation** (0–359°, clockwise from north; 360° is needed because an L or U turned 180° is a different building). The same footprint is used on every floor.

```
 Rectangle        L                  U                    Courtyard            Octagon
 ┌────────┐       ┌──┐               ┌──┐      ┌──┐       ┌──────────┐           ╱‾‾‾‾╲
 │        │ W     │  │ A2            │  │      │  │       │ ┌──────┐ │         ╱        ╲
 │        │       │  │               │  │ arm  │  │       │ │ open │ │ d      │    D     │
 └────────┘       │  └─────┐         │  └──────┘  │       │ └──────┘ │         ╲        ╱
     L            └────────┘ d       └────────────┘ d     └──────────┘           ╲____╱
                      A1                   L                 L × W            across flats
```

| Template | Sizes the user gives | Range |
|---|---|---|
| Rectangle | length L, width W | L 15–120 m, W 9–60 m |
| L | arm lengths A1, A2; wing depth d | A1, A2 20–120 m; d 9–30 m |
| U | base length L; arm length; wing depth d | L 30–120 m; arm 15–80 m; d 9–30 m |
| Courtyard | outer L × W; ring depth d | L, W 25–120 m; d 9–30 m; open court at least 6 × 6 m |
| Octagon | width across flats D | 20–80 m |

A wing narrower than 9 m (2 × 4.5 m) has no core: it is all perimeter (see [PROCESS.md](../PROCESS.md), A4).

## 2. Building inputs

| Group | Input | Range | Default |
|---|---|---|---|
| Shape | Template + sizes + orientation | section 1 | rectangle 40 × 20 m, 0° |
| | Floors | 1–15 | 4 |
| | Floor-to-floor height | 3.0–4.5 m | 3.6 m |
| Façades | Window-to-wall ratio, per direction group (N, E, S, W; each façade is put in the group within ±45° of the way it faces), or one value for all | 10–90 % | 40 % |
| | Glass U-value | 1.2–5.8 W/m²K | 2.8 (double clear) |
| | Glass SHGC | 0.15–0.85 | 0.40 |
| | Overhang (chajja) depth over each window | 0–2 m | 0 |
| Envelope | Wall U-value | 0.2–2.5 W/m²K | 0.6 |
| | Wall mass | light / medium / heavy | medium |
| | Roof U-value | 0.2–2.5 W/m²K | 0.4 |
| | Roof colour (solar absorptance) | 0.2–0.9 | 0.6 |
| | Air leakage (perimeter zones) | 0.1–1.0 ach | 0.3 |
| Use (editable) | People | 4–25 m² per person | 10 * |
| | Lighting | 3–14 W/m² | 8 * |
| | Computers and equipment | 5–25 W/m² | 10 * |
| | Office hours | start 7–10, end 17–22 | 9:00–18:00 |
| | Working days | 5 / 5.5 / 6 per week | 5 |
| | Fresh outdoor air | 0.5×–2× the ASHRAE 62.1 office rate (2.5 L/s per person + 0.3 L/s per m²) | 1× |
| AC | System type | section 3 | split |
| | Setpoint | 22–27 °C | 24 °C (BEE default setting for ACs) |
| | Efficiency | per system type, section 3 | standard |

\* To confirm against the ECBC 2017 default values (Appendix, whole-building method) in O3. Could not be verified online on 2026-12-01.

**Kept fixed at first:** Bengaluru weather, perimeter depth 4.5 m, no neighbouring buildings, no daylight dimming of lights, no heating (Bengaluru does not need it).

## 3. Real office AC systems

| System | Where it is used | What it is | Efficiency input |
|---|---|---|---|
| **Split / packaged DX** | small offices | one indoor + one outdoor unit per zone; the compressor cools refrigerant directly | ISEER / COP, inverter or fixed speed |
| **VRF** | mid-size offices, very common in India | one outdoor unit serving many indoor units; varies refrigerant flow to match load | COP |
| **Chilled water + fan coils** | mid to large offices | an **air-cooled chiller** makes cold water; pumps send it to a fan coil in each zone | chiller COP |
| **Chilled water + VAV air handlers** | large offices | a **water-cooled chiller** with a cooling tower; central air handlers blow cool air through ducts, with a variable-air-volume box per zone | chiller COP |

EnergyPlus models all four with **HVACTemplate** objects, which its ExpandObjects tool (installed) turns into the full system. Equipment is **sized automatically** from Bengaluru's design days (the `.ddy` file in `sim/weather/`, already there).

Real systems add things the ideal AC ignores, and which the results will now show:
- efficiency that changes with outdoor temperature and part load
- fan, pump and cooling-tower electricity
- removing moisture (important in the monsoon)
- fresh outdoor air that must be cooled

## 4. What changes in the method because of real systems

The pieces method (shoeboxes) works for **loads**: how much heat each zone needs removed depends mainly on that zone's own façade. But **system electricity** doesn't always split by zone:

- A **split AC** serves one zone, so its electricity still belongs to that piece.
- A **chiller** serves the whole building. Its efficiency depends on the **combined** load of all zones at that hour (a chiller at 30% load is less efficient than at 80%).

So the method gets **two layers**:

```
 Layer 1, loads (per piece, by ML):      each zone's hourly heat to remove (sensible + moisture)
            │                            added up by area  →  building load through the day and year
            ▼
 Layer 2, systems (per building):        a system model turns the combined load into electricity
                                         (compressor/chiller, fans, pumps, tower) using the
                                         efficiency curves EnergyPlus itself uses
```

The ML only learns layer 1, which works for any system. A new system type then means writing a layer-2 model, not new training runs. Layer 2 must be checked against full EnergyPlus with the real system (O4 and O7). For split and VRF, the alternative is to simulate the system inside each shoebox. O4 tests both ways and keeps the more accurate one.

## 5. Results to show

| Level | Results |
|---|---|
| Building | energy use per m² per year (EPI); electricity by end use (cooling, fans, pumps, lighting, equipment) by month; peak cooling (tons of refrigeration); hours when the system can't hold the setpoint; bill (₹, commercial tariff, editable); CO₂ |
| Per zone | cooling per m²; peak (to size each zone's unit); heat by source (sun through glass, glass and wall conduction, roof, people, lights, equipment, outdoor air) |
| Comparison | EPI against BEE's star-rating bands for offices (bands to confirm) |

## 6. Effect on the plan

- **O3** (the full "truth" model) now includes the four real systems and autosizing.
- **O4** (the go/no-go test) checks both layers: loads by pieces vs the full model, and the system layer vs full EnergyPlus.
- **O5–O6:** the ML predicts each piece's hourly load profile, as a typical day per month (12 × 24 values), instead of only totals, because layer 2 needs the hour-by-hour shape.
