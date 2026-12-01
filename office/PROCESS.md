# How it works: every process, explained

This file explains every method used in the office project in plain language, so each step can be explained to someone else and checked. Part A covers the ideas behind the whole project. Part B gets one chapter per task, added as each task finishes, always with the same headings: **what we did, why, how it works, how we checked it, what could go wrong, files**.

---

# Part A: the ideas behind the project

## A1. What a building energy simulation does

EnergyPlus treats a building as a set of air volumes (zones), each surrounded by surfaces (walls, windows, roof, floor). For every hour of a typical year (smaller steps in practice: 10 minutes), it keeps an account of heat for each zone:

```
heat coming in                              heat going out
  sun through windows                         through walls and roof (when outside is cooler)
  through walls and roof (when hot outside)   air leaking out
  outside air leaking in                      ── removed by the AC ──
  people, lights, computers
```

To hold the zone at the setpoint (say 26 °C), the AC must remove whatever extra heat has built up. Summed over the year, that is the **cooling load** (kWh). The largest hourly value is the **peak**, which sets the AC size.

Walls and roofs store heat: a heavy brick wall absorbs heat in the afternoon and releases it in the evening. That is why EnergyPlus works hour by hour instead of using one yearly formula.

The inputs are a weather file (sun, temperature, wind for every hour of a typical Bengaluru year), the geometry, the materials, the schedules (when people, lights and computers are on) and the AC settings.

## A2. What a zone is

A **zone** is a block of air that EnergyPlus treats as **one room with one temperature**. The air inside it is assumed fully mixed: one temperature, one cooling load, one comfort value.

A zone doesn't have to be a real room. In early design, modellers group areas that behave alike (same sun, same use) into one zone, because the walls between real rooms barely change the energy result.

## A3. Perimeter and core zones

In an office floor, the area near the outside walls behaves very differently from the middle:

```
            North
   ┌─────────────────────────┐
   │╲     North perimeter   ╱│     Perimeter zone: within ~4.5 m of an outside wall.
   │  ╲───────────────────╱  │     Feels the sun, the outside temperature and the glass.
   │ W │                 │ E │     Each one faces a direction, so each behaves differently.
   │   │      CORE       │   │
   │   │                 │   │     Core zone: further in. No outside walls, so its heat
   │  ╱───────────────────╲  │     comes from people, lights and computers. Offices often
   │╱     South perimeter   ╲│     need cooling there all year.
   └─────────────────────────┘
            South
```

This is the **5-zone model** (4 perimeter + 1 core). It is the standard for a rectangular floor.

**Why ~4.5 m?** Sun through windows and heat through the wall mostly affect the first few metres of a room. 4.5 m (15 ft) is the depth used in ASHRAE 90.1 Appendix G and the US Department of Energy reference office models. We keep it fixed at first and can test other depths later.

**Why split at all?** With one zone, the east side's morning heat and the west side's afternoon heat get averaged. The model would say "fine" while the west side is too hot at 4 pm. Separate zones show which side overheats, when, and how big the AC must be for each part.

## A4. Any shape is the same pieces

The general rule isn't "5 zones". It is **one perimeter zone per façade, plus core zones**:

```
 Rectangle            L-shape                 Courtyard              Octagon
 4 perim + 1 core     6 perim + core          outer 4 + inner 4      8 perim + 1 core
                                              perim + core ring
```

- An octagon has 8 façades, each facing a different direction (N, NE, E, ...), so it has 8 perimeter zones.
- In a courtyard building, the inner façades face the courtyard, so they get perimeter zones too.
- A wing narrower than 9 m (2 × 4.5 m) is all perimeter, with no core.

Floors matter too: the **top floor** has the roof above it, the **ground floor** sits on the ground, and the **middle floors** have neither. So each piece is also labelled by floor position.

## A5. The shoebox method: why adding up pieces works

Each perimeter zone is mostly affected by **its own** façade: its direction, its glass, its shading, its wall. Its cooling **per m²** hardly depends on the rest of the building. So:

1. Simulate a single representative zone (a **shoebox**: one room with one outside wall) for each kind of piece: "west-facing, 40% glass, 4.5 m deep, middle floor".
2. Its result per m² stands in for every zone of that kind.
3. Building cooling = Σ (per-m² result of each piece × the area of that piece).

This was published as **Shoeboxer** (Dogan & Reinhart, Energy and Buildings, 2017). They found that a complex building simulated as area-weighted shoeboxes gives results close to the full multi-zone model, while running far faster. MIT's UMI tool and ClimateStudio use it.

**Where machine learning comes in:** instead of simulating each shoebox when the user asks, we simulate tens of thousands of different shoeboxes once and train a model on them. The model then predicts any shoebox in about a millisecond, so the tool is instant. This is the same approach as the Bengaluru house model: the trained model is a **surrogate**, a fast stand-in for EnergyPlus.

## A6. Where adding up pieces goes wrong

| Effect | Example | What we do |
|---|---|---|
| **Self-shading** | one wing of an L shades the other; courtyard walls shade each other | measured in O4. If it matters, add a "how much sun does this façade see" input per piece, computed from the geometry |
| **Courtyard climate** | air in a small courtyard is hotter or calmer than outside | ignored at first; listed as a limit |
| **Heat between zones** | the hot west zone warms the core through the inside walls | small for offices with AC running; measured in O4 |
| **Corners** | where two perimeter zones meet, the corner area sees two façades | the geometry step decides who owns the corner; the error is measured in O4 |
| **Neighbours** | other buildings or trees shade the façades | not modelled at first; listed as a limit |

Task O4 measures how large these errors are **before** any ML is trained.

## A7. How we check: a heat balance isn't enough

- **Heat balance** (heat in ≈ heat out for each zone) proves EnergyPlus's **bookkeeping** is consistent. It is a useful sanity check that catches broken models. But a model with the wrong glass or a missing wall still balances perfectly. It doesn't prove the answer is right.
- **The real test is comparison:**
  - O4 compares full multi-zone EnergyPlus with the pieces added up (is the method sound?).
  - O6 compares the ML with EnergyPlus on pieces it never saw (did the model learn?).
  - O7 compares the ML pieces added up with full EnergyPlus on whole new buildings (does the tool work end to end?).

## A8. Words used in this project

| Word | Meaning |
|---|---|
| IDF | The text file that describes a building to EnergyPlus |
| Zone | Air volume with one temperature (A2) |
| Perimeter / core | Zone near an outside wall / zone in the middle (A3) |
| Shoebox | A single representative zone simulated on its own (A5) |
| WWR | Window-to-wall ratio: the share of a wall that is glass |
| U-value | How easily heat passes through (W/m²K); lower is better insulated |
| SHGC | The share of sun on the glass that enters as heat (0–1) |
| Setpoint | The temperature the AC holds |
| Surrogate | A trained model that predicts what EnergyPlus would say, in milliseconds |
| Held-out data | Results kept away from training and used only to test the model |
| Gate | The check that must pass before the next task starts |

---

# Part B: what each task did

*(One chapter per task, added as each one finishes.)*

## O0. Setup

- **What we did:** created `office/` with this file, [README.md](README.md) (the problem) and [PLAN.md](PLAN.md) (tasks and gates).
- **Why:** to keep the office work apart from the game and the house tool, and to write down the method before building anything, so each step can be checked against it.
- **Files:** `office/README.md`, `office/PLAN.md`, `office/PROCESS.md`.
