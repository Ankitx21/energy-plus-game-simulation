# What India's building energy code says, and how we follow it

**Sources** (official BEE PDFs, read 2026-12-01):
- **ECSBC 2024**: *Energy Conservation and Sustainable Building Code*, BEE, December 2024. This is the current code, successor to ECBC 2017.
- **ECBC 2017**: *Energy Conservation Building Code 2017*, BEE, with amendments up to 2020.

Both use the same simulation method. ECBC 2017's chapter 9 and ECSBC 2024's chapter 12 have the same structure, zoning rule and baseline AC map. This file summarises the rules in our own words with section numbers. The code text is not copied (BEE copyright). Check the printed tables before relying on any number for a real project.

**Open point:** which code Karnataka currently enforces (ECBC 2017 or ECSBC 2024). We follow **ECSBC 2024** because it is the latest and its method is the same. Values can be switched later.

---

## 1. Who the code applies to (ECSBC §2)

- Commercial and office buildings with a **connected load ≥ 100 kW or contract demand ≥ 120 kVA**. A typical office of roughly 1,000 m² or more qualifies.
- Not residential buildings (those use Eco-Niwas Samhita).
- **Bengaluru is in the "Temperate" climate zone** (ECSBC climate zone table).
- An office with normal working hours is **"Business, daytime use"**.

## 2. Three levels and two ways to comply (ECSBC §2.1, §3)

| Level | What it means |
|---|---|
| **ECSBC** | the minimum: the building must use no more energy than the code's reference ("baseline") building |
| **ECSBC+** | must save a set % compared with the baseline |
| **Super ECSBC** | must save a larger % |

| Method | How it works | Use for us |
|---|---|---|
| **Standardized (SCM)**: "prescriptive" | meet a checklist of maximum U-values, SHGC, WWR ≤ 40%, LPD, AC efficiencies | a simple **rule check**, no simulation needed |
| **Envelope trade-off** | a formula score (EPF) for walls, roof and glass, compared with a reference | a possible quick check later |
| **Integrative (ICM)**: "whole building performance", simulation | simulate the **Proposed** building and an automatically made **Baseline** building; compare yearly energy | **our main method** |

All mandatory requirements (§4.2–11.2) apply whichever method is used. Those include controls, metering, daylight and so on; most are outside what an energy tool can check.

## 3. The whole building method, step by step (ECSBC §12)

### 3.1 Two models of every design
1. **Proposed design:** the building as designed (geometry, glass, walls, AC...).
2. **Baseline design:** the same building, changed by the rules in 3.3.

**Compliance test** (§3.2.2, §12.5.3, Table 12-9 for Temperate):
- **ECSBC:** the proposed building's yearly energy per m² (**MEPI**) must not exceed the baseline's.
- **ECSBC+ / Super ECSBC:** it must save a minimum share, the **PES** (percentage energy savings) = (baseline − proposed) ÷ baseline × 100.

| Office, regular hours, Temperate (Bengaluru) | Minimum PES |
|---|---|
| ECSBC+ | **15%** |
| Super ECSBC | **25%** |

*(Read from a table whose layout scrambles in the PDF; confirm against the printed table.)*

**MEPI** = yearly energy (kWh) ÷ net built-up area (m²). Net built-up area excludes unconditioned basements, refuge areas and stilt parking (§3.1). Other fuels are converted at 0.75 kWh per MJ (§12.2).

### 3.2 Rules for both models (§12.4)
- Same simulation program and same weather file (hourly data for the city).
- **Identical operation**: setpoints, schedules, people, equipment, fresh air.
- **Schedules from the code** (§12.7, Table 12.13 "Business, daytime"). See section 5.
- The program must calculate all 8,760 hours, thermal mass, at least 10 zones, part-load and temperature-dependent equipment performance, economisers and autosizing. It must also be tested to **ASHRAE Standard 140**. **EnergyPlus meets all of these.**
- Report: energy by end use (lighting, equipment, cooling and heat rejection, fans, pumps...) and **unmet load hours**.

### 3.3 How the Baseline is made from the Proposed (Table 12-1)

| Item | Baseline rule | Value for a Bengaluru office |
|---|---|---|
| Geometry | same floor area, outside dimensions and shape | — |
| **Orientation** | simulate at the real orientation **and rotated 90°, 180°, 270°; average the four** | 4 runs |
| Self-shading | the baseline **does not shade itself** | — |
| Walls | maximum U allowed (§5.3.2) | **0.63 W/m²K** (business < 10,000 m² above-grade area), **0.55** otherwise |
| Roof | maximum U allowed (§5.3.1) | **0.26 W/m²K** |
| Roof surface | cool roof: solar reflectance 0.70, emittance 0.75 | — |
| Window area | **the proposed WWR or 40%, whichever is smaller**, spread over the façades in the same way | — |
| Glass | maximum U and SHGC (Table 5.9) | **U 3.00, SHGC 0.25** on all façades (Bengaluru is below 15°N, so north has the same SHGC limit) |
| Lighting | maximum LPD (Table 7.1) | **9.5 W/m²** |
| Equipment (plug loads) | same as proposed | — |
| **AC system** | from the baseline map (Table 12.2) | offices **≤ 12,500 m² conditioned: VRF**; **> 12,500 m²: central water-cooled chiller + VAV air handlers** (one AHU per floor at least) |
| AC efficiency | code minimums (chapter 6, §12.5.2) | e.g. VRF ISEER 5.4–5.6 by size; water-cooled chiller COP 4.7–6.3 by size |
| Fan power | VRF/split: 0.176 W per m³/h of supply air; VAV: from fan efficiency at 622 Pa | — |
| Sizing | autosized for **each orientation**, **cooling oversized 15%** | — |
| Chilled water | supply 6.7 °C, return 13.3 °C; condenser water 29.4 °C | — |
| VAV supply air | sized for an 11 °C difference from room air (cooling) | — |
| Unmet hours | proposed within 50 hours of baseline; **neither above 300** | — |
| Economiser | as §6.3.5 (not for split systems, Type A) | — |

### 3.4 Zoning rule (Table 12-1, item 6) — this matches our method
If the drawings don't define AC zones:
- **Perimeter zones:** the space **within 5 m of an outside wall**. **Core zones:** the space further in.
- **Separate zones for the ground floor** (in contact with the ground) **and the top floor** (roof above).
- Zones whose glass faces within **45°** of the same direction may be combined.
- Windows are grouped by the nearest cardinal direction, **within ±45°** (§5.3.3).

So the code's own zoning **is** the perimeter and core "pieces" approach. The pieces are: perimeter zone per façade direction × ground/middle/top floor, plus core zones.

## 4. Prescriptive limits for a Bengaluru office (Temperate)

| Item | ECSBC | ECSBC+ | Super ECSBC | Section |
|---|---|---|---|---|
| Roof U (W/m²K) | 0.26 | 0.20 | 0.18 | Tables 5.3–5.5 |
| Wall U, business < 10,000 m² AGA | 0.63 | 0.55 | 0.22 | Tables 5.6–5.8 |
| Wall U, other | 0.55 | 0.55 | 0.22 | Tables 5.6–5.8 |
| Glass U | 3.00 | 2.20 | 2.20 | Tables 5.9–5.11 |
| Glass SHGC (all façades, < 15°N) | 0.25 | 0.20 | 0.25 † | Tables 5.9–5.11 |
| Max WWR | 40% | 40% | 40% | §5.3.3 |
| Min glass VLT | 0.27 | 0.27 | 0.27 | §5.3.3 |
| Lighting (building area method) | 9.5 W/m² | 7.6 | 5.0 | Tables 7.1–7.3 |
| Split / unitary AC | BEE 3-star | higher (Table 6.19) | higher | §6 |
| VRF (ISEER) | 5.4 (< 40 kW), 5.5, 5.6 (≥ 70 kW) | Table 6.22+ | Table 6.22+ | Table 6.2 |
| Chillers | BEE 2-star | 4-star | 5-star | §6 |

† As printed. A looser SHGC for Super ECSBC than for ECSBC+ looks like a misprint; to check.

Overhangs and fins can relax the SHGC limit through a **shading equivalent factor** (Tables 5.12–5.13, latitudes below 15°N for Bengaluru).

## 5. Standard office schedules (Table 12.13, Business, daytime)

Fractions of the full value, by hour (weekday):

| Hour | 0–7 | 7–8 | 8–9 | 9–13 | 13–14 | 14–17 | 17–18 | 18–19 | 19–20 | 20–24 |
|---|---|---|---|---|---|---|---|---|---|---|
| People (office) | 0 | 0 | 0.20 | 0.95 | 0.50 | 0.95 | 0.95 | 0.30 | 0 | 0 |
| Lighting (office) | 0.10 | 0.10 | 0.90 | 0.90 | 0.50 | 0.90 | 0.95 | 0.50 | 0.30 | 0.10 |
| Equipment (office) | 0 | 0 | 0.10 | 0.90 | 0.80 | 0.90 | 0.90 | 0.50 | 0.10 | 0 |
| AC fans | off | **on** | on | on | on | on | on | on | off | off |

*(Read from a scrambled table layout; how weekends are treated isn't clear in the extracted text. To confirm against the printed table.)*

**Not in the code:** the full values themselves, i.e. **people per m² and equipment W/m²**. The code says only to model them "by building type", identically in both models. We must pick a documented source (see SCOPE.md §2). Because they are identical in both models, they change MEPI more than PES.

## 6. What this means for our tool

1. **Our results follow the code's method:** Proposed vs Baseline → MEPI, PES, and the level reached (none / ECSBC / ECSBC+ / Super ECSBC).
2. **The ML must predict both buildings.** The baseline is just another building with code values, so the same trained model can predict it, as long as the training ranges include the baseline values and its AC systems (VRF, chiller + VAV). The baseline needs 4 orientations, so 4 predictions, averaged.
3. **Our zoning is the code's zoning:** a 5 m perimeter (not the 4.5 m we had assumed), separate ground and top floors, and façade groups within ±45°.
4. **Schedules are fixed in compliance mode** (code schedules). User edits to hours and loads go into a separate **"my building" mode** that shows expected energy but **no compliance result**.
5. **A prescriptive (SCM) checklist** comes for free: compare the inputs against section 4, with no simulation.
6. **The honest limit:** the code requires a simulation program approved by the authority and tested to ASHRAE 140. EnergyPlus qualifies; **our ML tool does not**. It is an early-design estimate that follows the code's method, not a compliance certificate. Final compliance still needs a full EnergyPlus model, and O3 builds exactly that model, so we can export it.
7. **Out of scope at first:** the daylight requirement (UDI, §5.2.3), controls, metering, water, waste, renewables and the other sustainability chapters of ECSBC.
