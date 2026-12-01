# O1: scope and inputs

**Status:** draft v2 for sign-off (2026-12-01), now aligned with India's code (**ECSBC 2024**, whole building performance method). The rules are summarised in [ECSBC_RULES.md](ECSBC_RULES.md).

**Decisions taken:**

| Question | Decision |
|---|---|
| Shapes | **Templates first:** rectangle, L, U, courtyard, octagon, each with sizes and rotation. Free drawing later |
| Office use | **Editable** in "my building" mode; **fixed to the code's values** in compliance mode (section 3) |
| AC | **Real office systems**, the same types the code uses (section 4) |
| City | **Bengaluru** (Temperate climate zone in the code) |
| Standard | **Follow ECSBC 2024's whole building performance method**: Proposed vs Baseline, MEPI, PES, compliance level |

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
| Rectangle | length L, width W | L 15–120 m, W 10–60 m |
| L | arm lengths A1, A2; wing depth d | A1, A2 20–120 m; d 10–30 m |
| U | base length L; arm length; wing depth d | L 30–120 m; arm 15–80 m; d 10–30 m |
| Courtyard | outer L × W; ring depth d | L, W 25–120 m; d 10–30 m; open court at least 6 × 6 m |
| Octagon | width across flats D | 20–80 m |

**Zoning follows the code** (ECSBC Table 12-1, item 6):
- perimeter zones are the space **within 5 m** of an outside wall, one per façade direction; core zones are the rest
- the **ground floor** and the **top floor** get their own zones
- façades are grouped by the nearest cardinal direction (±45°)

A wing narrower than 10 m (2 × 5 m) is all perimeter.

## 2. Building inputs

| Group | Input | Range | Default | Baseline value (code) |
|---|---|---|---|---|
| Shape | Template + sizes + orientation | section 1 | rectangle 40 × 20 m, 0° | same; averaged over 4 rotations |
| | Floors | 1–15 | 4 | same |
| | Floor-to-floor height | 3.0–4.5 m | 3.6 m | same |
| Façades | WWR per direction group (N, E, S, W), or one for all | 10–90% | 40% | smaller of proposed and 40% |
| | Glass U-value | 1.2–5.8 W/m²K | 2.8 | 3.00 |
| | Glass SHGC | 0.15–0.85 | 0.40 | 0.25 |
| | Glass VLT (for the code's minimum 0.27 check) | 0.1–0.9 | 0.5 | — |
| | Overhang depth | 0–2 m | 0 | none |
| Envelope | Wall U-value | 0.2–2.5 W/m²K | 0.6 | 0.63 (< 10,000 m²) / 0.55 |
| | Wall mass | light / medium / heavy | medium | same as proposed |
| | Roof U-value | 0.2–2.5 W/m²K | 0.4 | 0.26 |
| | Roof solar reflectance | 0.1–0.8 | 0.3 | 0.70 (cool roof) |
| | Air leakage (perimeter zones) | 0.1–1.0 ach | 0.3 | same |
| Use | Lighting | 3–14 W/m² | 9.5 | 9.5 |
| | People, equipment, hours, days | section 3 | section 3 | same as proposed |
| | Fresh outdoor air | ASHRAE 62.1 office rate | 2.5 L/s per person + 0.3 L/s per m² | same |
| AC | System type | section 4 | VRF | VRF (≤ 12,500 m²) / chiller + VAV (> 12,500 m²) |
| | Efficiency | per system | code minimum | code minimum |
| | Setpoint | 22–27 °C | 24 °C | same |

All input ranges include the baseline values, so **one trained model predicts both the proposed and the baseline building**.

**Kept fixed at first:** Bengaluru weather, no neighbouring buildings, no daylight dimming, no heating.

## 3. Two modes: compliance and "my building"

| | **Compliance mode** | **My building mode** |
|---|---|---|
| Schedules | the code's office schedule (ECSBC Table 12.13) | user edits hours and days |
| People, equipment | fixed defaults (below) | user edits |
| Result | MEPI, baseline MEPI, PES, **level reached** | expected energy and bill; **no compliance result** |

The code fixes the hourly schedule shape but **gives no full values for people per m² or equipment W/m²**. Proposed defaults, from documented standards:

| Value | Proposed default | Source |
|---|---|---|
| People | 5 per 100 m² (20 m² each) | ASHRAE 62.1 default for office space |
| Equipment | **to decide** (common practice 8–11 W/m²) | to pick: NBC 2016 or ASHRAE 90.1 modelling guidance |

They are identical in both models, so they shift MEPI more than PES.

## 4. Real office AC systems

| System | Code name | In the tool |
|---|---|---|
| Split / packaged DX per zone | System A | proposed |
| **VRF** | System B: **baseline for offices ≤ 12,500 m²** conditioned | proposed + baseline |
| **Water-cooled chiller + VAV air handlers** | System C: **baseline for offices > 12,500 m²** | proposed + baseline |
| Air-cooled chiller + fan coils | (allowed in the baseline only if the proposed uses air-cooled chillers) | proposed |

EnergyPlus models all four with HVACTemplate objects; equipment is autosized from Bengaluru's design days. The baseline follows the code's rules: minimum efficiencies, fan power, chilled water temperatures, and **cooling sized +15% for each orientation** (ECSBC §12.5.2).

## 5. The method: two layers

```
 Layer 1, loads (per piece, by ML):      each zone's hourly heat to remove (sensible + moisture),
            │                            added up by area → building load through the day and year
            ▼
 Layer 2, systems (per building):        a system model turns the combined load into electricity
                                         (compressor/chiller, fans, pumps, tower)
```

Run twice: once for the proposed building and once for the baseline (4 rotations, averaged). Loads split into pieces; a chiller's efficiency depends on the whole building's load at that hour, so it doesn't. Hence the system layer. For split and VRF, O4 also tests simulating the system inside each piece and keeps the more accurate approach.

## 6. Results

| Level | Results |
|---|---|
| **Compliance** | proposed MEPI, baseline MEPI (kWh/m² per year, net built-up area), PES, level reached (none / ECSBC / ECSBC+ ≥ 15% / Super ECSBC ≥ 25%); unmet hours (≤ 300, and within 50 of the baseline) |
| Prescriptive check | each input against the code's limits (WWR ≤ 40%, U, SHGC, VLT, LPD): pass/fail, no simulation |
| Building | electricity by the code's end uses (lighting, equipment, cooling and heat rejection, fans, pumps) by month; peak cooling (tons); bill; CO₂ |
| Per zone | cooling per m²; peak; heat by source (sun through glass, conduction, roof, people, lights, equipment, outdoor air) |

**Stated in the tool:** this follows the ECSBC method for early design. It is not a compliance certificate, because the code requires an approved simulation program (EnergyPlus qualifies; our ML estimate does not). The full EnergyPlus model from O3 can be exported for the real submission.

## 7. Effect on the plan

- **O2:** zoning with a 5 m perimeter and separate ground and top floors.
- **O3:** build both the **proposed** and the **baseline** model (code rules, 4 rotations, no self-shading) with real AC systems.
- **O4:** the go/no-go test also checks that pieces give the right **PES and compliance level**.
- **O5–O6:** training ranges cover baseline values and systems; the ML predicts each piece's hourly load profile (12 months × 24 hours).
- **Accuracy target added:** the compliance level is right on at least 95% of buildings, and PES within ±3 percentage points.
