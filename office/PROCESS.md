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
   │╲     North perimeter   ╱│     Perimeter zone: within 5 m of an outside wall (the code's rule).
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

**Why 5 m?** Sun through windows and heat through the wall mostly affect the first few metres of a room. India's code (ECSBC 2024 and ECBC 2017) defines perimeter spaces as those **within 5 m** of an outside wall, so we use 5 m. (US practice, ASHRAE 90.1 and the DOE reference offices, uses 4.5 m / 15 ft.)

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
- A wing narrower than 10 m (2 × 5 m) is all perimeter, with no core.

Floors matter too: the **top floor** has the roof above it, the **ground floor** sits on the ground, and the **middle floors** have neither. So each piece is also labelled by floor position.

## A5. The shoebox method: why adding up pieces works

Each perimeter zone is mostly affected by **its own** façade: its direction, its glass, its shading, its wall. Its cooling **per m²** hardly depends on the rest of the building. So:

1. Simulate a single representative zone (a **shoebox**: one room with one outside wall) for each kind of piece: "west-facing, 40% glass, 5 m deep, middle floor".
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
| ECSBC | Energy Conservation and Sustainable Building Code 2024, India's current code for commercial buildings (successor to ECBC 2017) |
| Proposed / Baseline | The building as designed / the same building changed to code-minimum values, used as the yardstick |
| MEPI | Modelled energy performance index: yearly energy ÷ net built-up area (kWh/m²) |
| PES | Percentage energy savings of the proposed building compared with the baseline |

---

# Part B: what each task did

*(One chapter per task, added as each one finishes.)*

## O0. Setup

- **What we did:** created `office/` with this file, [README.md](README.md) (the problem) and [PLAN.md](PLAN.md) (tasks and gates).
- **Why:** to keep the office work apart from the game and the house tool, and to write down the method before building anything, so each step can be checked against it.
- **Files:** `office/README.md`, `office/PLAN.md`, `office/PROCESS.md`.

## O1. Scope and inputs

- **What we did:** agreed on the scope (templates first, editable office use, real AC systems, Bengaluru) and wrote the input list, ranges, systems and results in [o1_scope/SCOPE.md](o1_scope/SCOPE.md).
- **Why:** every input we add means more simulation runs for training. So the list is fixed before anything is built, and only what users actually need goes in.

### How the templates work
Each template is a few numbers (lengths and wing depth) that a script turns into the corner points of a footprint, then rotates by the orientation. Every footprint becomes a polygon, so the same zoning code (O2) handles all of them, and free drawing later is just another way to get a polygon.

### Why windows are set by direction group
An octagon has 8 façades and a U has 8 too. Asking for a window share on every façade would be tedious. Instead, each façade joins the group (N, E, S, W) whose direction is closest to the way it faces (within ±45°). One rule works for every shape and any rotation.

### How real AC systems work in EnergyPlus
- **The ideal AC (house model)** removes exactly the heat needed, using no electricity. We then divided by a fixed efficiency (COP) in the browser.
- **A real system** is modelled as equipment: a compressor or chiller, fans, pumps, coils. Its electricity depends on:
  - **Outdoor temperature:** a compressor works harder when it's hotter outside.
  - **Part load:** most equipment is less efficient when running well below its size.
  - EnergyPlus uses **performance curves** for both, taken from manufacturer data.
- **Autosizing:** EnergyPlus first simulates Bengaluru's design days (the hottest conditions, from the `.ddy` file) to work out how big each unit, fan and chiller must be. Then it runs the year with that equipment. If the equipment can't keep up, those are **unmet hours**.
- **Moisture (latent load):** the cooling coil also condenses water out of humid air. In the monsoon this is a large share of the work, and the ideal AC in the house model mostly ignored it.
- **Fresh outdoor air:** offices must bring in outside air for the people inside (ASHRAE 62.1 rate). The system has to cool and dry it, which is often a big part of office cooling.
- **HVACTemplate:** writing a chiller plant by hand takes hundreds of IDF lines. EnergyPlus provides short template objects ("a fan-coil system with an air-cooled chiller"), and its ExpandObjects tool turns them into the full detail. We use those, so the systems follow EnergyPlus's own defaults.

### The two layers
Loads split cleanly into pieces (each zone mostly feels its own façade), but a chiller's efficiency depends on the whole building's load at that hour. So the ML predicts **loads per piece**, which add up to the building's hourly load. A **system layer** then turns that into electricity using the same kind of curves EnergyPlus uses. Details are in [SCOPE.md, section 4](o1_scope/SCOPE.md).

- **How we check it:** the gate is your sign-off on SCOPE.md. The method itself is tested in O4.
- **What could go wrong:**
  - the default office loads may not match ECBC; they will be confirmed in O3
  - the system layer may not match EnergyPlus closely enough for chillers; O4 measures this
- **Files:** `office/o1_scope/SCOPE.md`.

## O1 (part 2). Following India's building energy code

- **What we did:** read the official BEE texts of **ECSBC 2024** and **ECBC 2017**. The PDFs couldn't be read online, so we downloaded them and extracted the text locally. We wrote down the rules that matter for an energy tool in [o1_scope/ECSBC_RULES.md](o1_scope/ECSBC_RULES.md) and changed the scope to follow them.
- **Why:** you asked the process to stick to the standard approach. An Indian architect will only trust and use results that follow the code's own method.

### How the code's simulation method works
The code doesn't say "use less than X kWh/m²". Instead, it compares the building **with itself**:
1. Model the building **as designed** (the "proposed" model).
2. Copy it and change it to the code's minimum values (the "baseline" model):
   - the code's maximum U-values, SHGC and lighting
   - window area capped at 40%
   - a standard AC system (VRF for offices up to 12,500 m², a water-cooled chiller with VAV air handlers above that) at minimum efficiency
   - the same shape, people and schedules
   - simulated in **four orientations** and averaged, so the baseline doesn't depend on which way the building faces
3. Simulate both for a full year with the same weather and schedules.
4. Compare. If the proposed building uses no more energy per m² than the baseline, it meets **ECSBC**. If it saves at least 15%, it reaches **ECSBC+**; at least 25% (for a Bengaluru office), **Super ECSBC**.

Because both models share the same people, equipment and schedules, the comparison isolates the **design decisions**: envelope, glass, lighting and AC. That is exactly what an early-design tool is for.

### What the code confirmed about our method
- **Zoning:** the code's default zoning **is** perimeter and core. Perimeter zones are within 5 m of an outside wall, with separate zones for the ground and top floors, and façades grouped within 45°. Our "pieces" are the code's zones, so we changed 4.5 m to 5 m.
- **Software:** the code requires hourly simulation, thermal mass, part-load equipment curves, autosizing, and testing to ASHRAE Standard 140. EnergyPlus meets all of these, so our training data comes from a code-acceptable engine.

### What it changed
- Every result is now **proposed vs baseline**, giving MEPI, PES and the compliance level.
- The ML must predict the baseline too, so the training ranges must include the code values (wall U 0.63, roof 0.26, glass U 3.0 and SHGC 0.25, LPD 9.5) and the baseline AC systems.
- **Two modes:** compliance mode uses the code's fixed schedules, while "my building" mode lets users edit hours and loads but shows no compliance result. This reconciles "users can edit" with "follow the code".
- **A free prescriptive check:** compare inputs with the code's limits, no simulation needed.

- **How we checked it:** every number in ECSBC_RULES.md has its section or table number. Numbers read from scrambled table layouts are marked "confirm against the printed table".
- **What could go wrong:**
  - which code Karnataka enforces today (ECBC 2017 or ECSBC 2024) is still open
  - the code gives no default people or equipment density, so we must choose and document one
  - the Super ECSBC SHGC value looks misprinted
  - our ML tool is not an approved compliance program; it estimates, and the full EnergyPlus model from O3 is what a real submission would use
- **Files:** `office/o1_scope/ECSBC_RULES.md`, `office/o1_scope/SCOPE.md` (v2). The code PDFs are **not** in git, because BEE's copyright forbids copying them.

## O2. Geometry engine

- **What we did:** wrote [o2_geometry/geometry.py](o2_geometry/geometry.py). It turns a template (rectangle, L, U, courtyard, octagon) into a footprint and splits it into the zones ECSBC prescribes. Results and pictures: [o2_geometry/REPORT.md](o2_geometry/REPORT.md).
- **Why:** every later step works zone by zone: the full EnergyPlus model in O3, the pieces in O4 and the ML in O5–O6. So the zoning must be right first.

### How it works, step by step
1. **Template → corner points.** Each template is a few sizes. For example, an L is two arm lengths and a wing depth, which give 6 corner points. At 0° the length runs west → east.
2. **Rotation.** Every corner point is turned clockwise by the orientation, like a compass bearing.
3. **Which way each wall faces.** The corners are listed so the building is always on the left as you walk along the walls. The outside is then on the right, so the direction perpendicular to the right is where the wall faces. That direction becomes a compass bearing (0° = north), then a group: N, E, S or W, whichever is within 45° (ECSBC §5.3.3).
4. **The 5 m perimeter.** Every wall is moved 5 m into the building. Where two moved walls meet is the inner corner of the strips. Each wall's zone is the strip between the wall and its moved copy. Neighbouring strips meet on the diagonal that halves the corner.
5. **The core.** What's left inside all the moved walls. In a courtyard building, the courtyard walls move outward into the building too, so the core is a ring.
6. **Floors.** ECSBC wants the ground floor (on the soil) and the top floor (under the roof) separate. Identical middle floors are modelled once and multiplied.

### How we checked it
- **Areas add up:** perimeter zones + core = footprint, on 2,000 random buildings across all ranges and orientations.
- **No gaps or overlaps:** 300 random points inside each building must each land in exactly one zone, which is 600,000 points in total. This catches strips that overlap, miss a corner or stick out.
- **The 5 m rule itself:** every perimeter point is within 5 m of its wall, and every core point is at least 5 m from every wall.
- **Known answers:** a 40 × 20 m rectangle has a 30 × 10 m core; an octagon's walls face the 8 compass points; a 10 m deep block has no core.
- **The test can fail:** we broke the code on purpose (a 4 m strip, a missing zone) and the test caught both. A test that never fails proves nothing.
- **By eye:** the SVG pictures in `o2_geometry/pictures/`, coloured by façade direction.

- **What could go wrong:**
  - Walls facing exactly 45° sit on the boundary between two groups; we send them clockwise (NE → E).
  - At inside corners, the mitred split counts a small square as perimeter even though part of it is slightly more than 5 m from both walls. This is the standard split, and the effect on energy is small.
  - Free-drawn shapes will need more checks later (a shape crossing itself, wings narrower than 10 m).
- **Files:** `office/o2_geometry/geometry.py`, `test_geometry.py`, `draw.py`, `pictures/`, `REPORT.md`.

## O3. The full EnergyPlus model (in simple terms)

- **What we did:** wrote a program that turns any office design into a complete EnergyPlus model with real AC. It also builds the ECSBC baseline automatically and calculates the compliance result. Results: [o3_full_model/REPORT.md](o3_full_model/REPORT.md).
- **Why:** this is the "truth". Later, the fast pieces + ML method (O4–O7) will be judged against these full models. A real compliance submission would also use exactly this kind of model.

### What an EnergyPlus model is
EnergyPlus reads a text file (an **IDF**) that describes the building as a long list of objects: "here is a wall, made of this, between these points", "here is a person, present at these hours". It then calculates the year hour by hour. Our program **writes that file**. Nobody draws anything by hand.

### How our program writes the file, step by step
1. **Place and weather.** Bengaluru's location and its hourly weather for a typical year (the same file as the house model).
2. **Design days, for sizing the AC.** Before the year is simulated, EnergyPlus works out how big every AC unit, fan, pump and chiller must be, using "design days": typical hot days from the weather statistics. We give it the hottest day of **each month**, not just one day, because the south side of a Bengaluru building gets most sun in **winter** (the sun is low in the south). With a single April design day, the south zones were sized too small. ECSBC also says to oversize cooling by 15%, so we do.
3. **The code's office schedules.** For every hour of a weekday: how many people are in (fraction of full), how much lighting and equipment is on, and when the AC runs (07:00–20:00). These come from ECSBC Table 12.13. Weekends: building closed.
4. **Walls and roof.** Each wall is a list of layers (plaster, brick or AAC block or a light panel, plus insulation). The program adds just enough insulation to hit the U-value the user asked for. The roof is a concrete slab with insulation on top (as the code wants), and its top surface reflects sunlight according to the user's roof colour.
5. **Zones and surfaces.** For each floor type (ground, middle, top) we take O2's zones:
   - every perimeter zone gets an outside wall, a floor and a ceiling (a roof on the top floor), and inside walls toward its neighbours and the core
   - the inside walls are written in pairs, one from each side, so heat can flow between zones
   - the ground floor sits on the ground
   - floors between storeys exchange no heat (identical middle floors are modelled once, with a multiplier)
6. **Windows.** On every outside wall, a band of glass whose area is the window-to-wall ratio of that wall's direction group, with the user's glass U-value, SHGC and light transmission. An optional overhang (chajja) sits over each window.
7. **What heats the inside.** People (20 m² each), lights (W/m²), computers and equipment (10 W/m²), all following the code's schedules, plus outside air leaking in through the perimeter walls.
8. **The real AC system.** EnergyPlus offers short "template" objects ("a VRF system", "a chiller plant with VAV air handlers"). Its ExpandObjects tool turns each into the full detail: coils, fans, pumps, pipes, controls, performance curves. We fill in the code's numbers:
   - minimum efficiencies
   - fan power
   - chilled water at 6.7 °C supply and 13.3 °C return
   - fresh outdoor air at the ASHRAE office rate
   - one air handler per floor for VAV
   - an economizer only for buildings over 20,000 m²
9. **Thermostat.** 24 °C during AC hours. At night it's set to 32 °C (the AC is off anyway). This matters for sizing: without it, EnergyPlus assumes the building was held at 24 °C all night and sizes the AC too small for the 07:00 start.
10. **Outputs.** EnergyPlus writes its results to a database. We read yearly electricity by end use (cooling, fans, pumps, heat rejection, lighting, equipment), floor and window areas, unmet hours and zone peak loads.

### How the ECSBC baseline is made
The program copies the design and changes it as ECSBC Table 12-1 says:
- glass shrunk to at most 40% of the wall, spread over the façades the same way
- glass U 3.0 / SHGC 0.25; wall U 0.63; roof U 0.26 with a cool roof
- lighting 9.5 W/m²
- AC = VRF (up to 12,500 m²) or water-cooled chiller + VAV (above), at minimum efficiency
- no overhangs and no self-shading

It then simulates that copy **four times**, turned 0°, 90°, 180° and 270°, and averages the four. Finally:
- **MEPI** = yearly electricity ÷ floor area
- **PES** = how much less the proposed uses than the baseline
- **level**: ECSBC (no worse than the baseline), ECSBC+ (≥ 15% better) or Super ECSBC (≥ 25% better)

### How we checked it
- **Every template and every AC system** runs with no severe errors (10 designs).
- **Areas:** EnergyPlus's own report gives exactly the floor area and window-to-wall ratios we designed.
- **Hand calculations:** lighting and equipment energy match schedule × power × hours to within 1%.
- **Unmet hours:** at most 195 (code limit 300); the AC really holds the temperature.
- **Symmetry:** a rectangle turned 180° gives the same baseline energy. If rotation or geometry were wrong, this would show.
- **Common sense:** the well-designed office saves 31% against its baseline (Super ECSBC); the glass box uses 45% more (fails). The order is right, and the size of the gap is plausible.
- **Honest note:** EnergyPlus's heat balance report always closes, because one of its lines is calculated as the remainder. It proves the bookkeeping, not the physics.

### What went wrong on the way (and what it taught us)
1. Commas in names and a `;` in a comment broke the file. *Lesson: IDF is a strict text format, so check the very first runs for errors.*
2. South zones overheated in winter. *Lesson: in Bengaluru the hardest sun on south glass comes in winter, so size on every month.*
3. Parallel runs overwrote each other's temporary files. *Lesson: each run gets its own folder.*
4. Chiller buildings ran short on humid mornings: an economizer the code doesn't require for small buildings, and sizing that ignored the 07:00 start. *Lesson: when a result looks wrong, find **when** and **where** it goes wrong (here: mornings, cores, hot months) before changing anything.*

- **What could go wrong:**
  - the rated COPs for VRF and split (3.5) are an assumption until the code's ISEER is converted properly
  - the chiller size class is estimated
  - some code values were read from scrambled tables
  - lifts, exterior lights and server rooms are not included

  All are listed in the report.
- **Files:** `office/o3_full_model/idd.py`, `model.py`, `run.py`, `test_model.py`, `gate_results.json`, `REPORT.md`. The simulation folders (`runs/`) are not in git; any run can be recreated in seconds.

## O4. Can any shape be worked out from its zones? (go / no-go)

- **What we did:** took 25 offices of all five shapes and worked out each one three ways:
  - **full:** the whole building in EnergyPlus
  - **exact pieces:** every zone simulated on its own, results added up
  - **standard pieces:** one standard room per zone type, scaled by area

  We then compared the yearly cooling, the energy per m², the savings against the ECSBC baseline and the compliance level. Results: [o4_pieces/REPORT.md](o4_pieces/REPORT.md).
- **Why:** this is the core idea of the project. If any shape is just a collection of standard zones, one trained model can handle every shape. Testing this before training any ML means we would learn it cheaply if it were false.

### How "a zone on its own" is simulated
The builder from O3 got two options:
- **Keep only one zone:** its inside walls become "adiabatic" (no heat passes through), and the other zones simply aren't there, so they cast no shade either.
- **Use a made-up layout:** for the standard pieces, a 10 × 5 m room with one outside wall facing the zone's direction, or a 10 × 10 m core.

Each piece runs in about 2 seconds. For the physics comparison the AC is "ideal" (it removes exactly the heat needed), so differences come from the building, not the equipment.

### What the results mean
- **Building totals:** pieces add up to the full building within 0.4% typically (worst 2.4%). With real AC, the energy per m² is within 0.6% typically (worst 4.3%).
- **Compliance:** the same level on 24 of 25 offices. The one miss was 24.7% vs 25.2% savings, right on the 25% line. So the tool will warn when a result is within about 2 points of a threshold.
- **Ranking:** every pair of designs is put in the right order.
- **The surprise:** per zone, the core comes out too low when alone. In the real building, perimeter heat leaks into the core through the inside walls. The heat doesn't disappear; it just stays in the perimeter piece. So totals are right but the split between zones moves. Per-zone results get a caution label for now.
- **Self-shading** (one wing shading another) mattered less than expected, under 1%, because the Bengaluru sun is high most of the year.

### How we checked
- 25 buildings: random ones plus deliberately efficient ones, so every compliance level appears.
- About 3,500 EnergyPlus runs.
- The same compliance calculation as O3 was used for both methods.
- We checked that EnergyPlus already multiplies zone results by the floor multiplier (it does, exactly ×2), so nothing is double counted.

- **What could go wrong:**
  - chillers aren't tested yet (they need the system layer)
  - big buildings and extreme courtyards aren't tested
  - per-zone results are less reliable than totals
- **Files:** `office/o4_pieces/pieces_test.py`, `analyse.py`, `analysis.md`, `results.json`, `REPORT.md`. The builder (`o3_full_model/model.py`) gained the `only=` and `layout=` options and an ideal AC; the runner can read hourly loads and delete each run's files.

## O5. Pilot: the first ML model on pieces

- **What we did:**
  1. Added your three inputs: office hours and days, wall colour, side fins.
  2. Defined the "piece" the model learns.
  3. Simulated 3,000 random pieces.
  4. Trained first models, and tested them on pieces they had never seen and on the 25 whole offices from O4.

  Results: [o5_pilot/REPORT.md](o5_pilot/REPORT.md).
- **Why a pilot:** before spending time on the big run, we find out how accurate the model gets with more data. That tells us how many pieces O6 really needs.

### What a "piece" is, in simple terms
A piece is **one zone on its own**: a 10 m wide room with one outside wall, or a 10 × 10 m core. It's described by 24 numbers: which way it faces, how deep it is, which floor it's on, its glass, walls, roof, people, lights and hours. The model never sees the building's shape. The shape is turned into zones (O2), each zone into a piece, and the pieces' results are added up (O4).

### How the pieces are chosen
We use a **Latin hypercube**: every input's range is split into equal slices, and each slice is used once. So 3,000 pieces cover every range evenly, instead of bunching up by chance. For every piece, EnergyPlus (with the ideal AC) gives the heat to remove: per year, per month, at the peak hour, and as a typical day per month.

### How the model learns
- The model gets the 24 numbers plus a few **helpful combinations**, for example glass area per m² of floor × SHGC = "how much sun can enter". That's physics we already know, so the model doesn't have to discover it.
- It learns in **log space**, so a 10% miss on a small load counts as much as a 10% miss on a big one.
- 80% of the pieces are used for training; **20% are kept hidden** for testing.
- Two kinds of model were tried: trees (LightGBM) and neural networks (3 networks, averaged). The networks won clearly.

### What we found
- With 2,400 training pieces, the network is **2.9%** off on a typical hidden piece. Every doubling of data cuts the error by about 35–40%, so more data clearly helps.
- On the **25 real offices**, the predicted pieces added up to within **2.7%** typical, **9.4% worst**, of the full EnergyPlus building. All 25 are within 10%.
- The bigger misses cluster in **efficient designs** and **single-storey buildings**: thin areas of the training data, fixed by more pieces.

- **How we checked:** hidden test pieces; whole buildings never used for training; and the three new inputs each moved the energy in the right direction, with a hand check for the hours.
- **What could go wrong:** the ML predicts heat to remove; electricity depends on the AC system, which is the system layer in O6. The weak areas above must be watched in O6.
- **Files:** `office/o5_pilot/pieces.py`, `train_pilot.py`, `pilot_results.json`, `REPORT.md`. The model builder (`o3_full_model/model.py`) gained hours and days, wall colour and fins.

## O6. Full training: the fast model and the system layer

- **What we did:**
  1. Simulated 40,000 more pieces (43,000 with the pilot's).
  2. Trained the final model: 2 groups of 5 neural networks.
  3. Built the "system layer" that turns cooling into electricity for each AC type.

  Results: [o6_train/REPORT.md](o6_train/REPORT.md).
- **Why:** the pilot showed that more data makes the model much more accurate. The system layer is needed because users want electricity and bills, not just "heat to remove".

### The model, in simple terms
- **43,000 examples:** each is a zone description (24 numbers) and its EnergyPlus answer.
- **Training:** the network adjusts itself until its answers match the examples. 10% of the examples are kept hidden and used only for marking at the end.
- **5 networks, averaged:** each starts differently, so they make different small mistakes. The average is better than any one. Where they disagree, the answer is less certain, and the tool will say so.
- **Two groups:** one learns the totals (year, month, peak). The other learns how cooling spreads over a typical day, which the system layer needs because AC efficiency changes with the hour.

### The system layer, in simple terms
EnergyPlus told us, for 60 offices, both the **heat to remove** (ideal AC) and the **electricity** of each real AC system. We fitted simple formulas that follow the physics:
- **compressor** = cooling ÷ efficiency, with a penalty for hot hours
- **fans** = how big the fans are (set by each zone's peak) × how long the AC runs
- **pumps** = similar, chillers only

The formulas were then tested on offices they hadn't seen.

### What we found
- **Hidden zones:** yearly cooling within 0.58% on a typical zone; 99.7% within 5%.
- **Whole offices:** within 1.84% typical, 5.75% worst. That's as good as the method allows: the remaining error is heat moving between zones (O4), not the ML.
- **Electricity:** energy per m² within 1–3% typical for all four AC systems. VRF is the weakest (worst about 15%). A part-load term didn't help, so we kept the simpler formula.
- **Watch point:** some chiller fitting runs had more unmet hours than the code allows (up to 454). The fast method copies EnergyPlus correctly, but those full models would need bigger chillers for a real submission.

- **How we checked:**
  - hidden pieces
  - whole offices never used in training
  - offices left out of the system-layer fit
  - a 3-way rotation of the fit, so one lucky split couldn't make it look better
- **Files:** `office/o6_train/` (simulate, train, system_layer, results, report). The large data and model files are not in git and can be recreated.

## O7. Final check: the whole fast method vs full EnergyPlus

- **What we did:** took 150 completely new offices (all shapes, all four AC systems, 1–10 floors, random hours and designs). For each, we ran the full EnergyPlus compliance check (5 simulations) and the fast method, then compared energy, savings, compliance level and ranking. Results: [o7_validate/REPORT.md](o7_validate/REPORT.md).
- **Why:** O4–O6 tested the parts separately. O7 tests the finished chain exactly as the browser will run it.

### The fast method, in simple terms
1. Cut the design into zones (O2).
2. Describe each zone as a piece and ask the model for its cooling (O6).
3. Add the zones up into a building cooling profile.
4. The system layer turns that into AC electricity; lighting and equipment come straight from the schedules.
5. That gives energy per m² (MEPI).
6. Do the same for the 4 ECSBC baseline rotations, then compare to get the savings % and the level.

It takes about 0.3 seconds per office in Python, and will be faster in the browser.

### What we found and fixed
- **The first run** got energy within 2.8% typical, but showed a **bias**: AC electricity overestimated, especially VRF, and worse at higher setpoints.
- **Cause:** the system layer didn't know that a warmer setpoint makes the AC more efficient, and it had been fitted on slightly different cooling profiles from the ones the tool uses.
- **Fix:** added a setpoint term and refitted on 150 separate fitting buildings, using exactly what the tool feeds it. The O7 offices were never used for fitting; their EnergyPlus results stayed as they were and only the fast side was recomputed.
- **Final:**
  - energy within **1.3% typical (6.8% worst)**
  - designs ranked correctly **99.8%** of the time
  - ECSBC level right on **93%** of offices, and on **99%** of those not flagged "close to a boundary"

### Why the savings % is harder than the energy
Savings = (baseline − design) ÷ baseline. Two numbers that are each 1–2% off can make the difference 3–4 points off when the errors go opposite ways. So the tool should show savings rounded, and warn when they are within 3 points of a level threshold.

- **How we checked:**
  - offices never used for training or fitting
  - every shape and AC system checked separately
  - lighting and equipment checked against EnergyPlus (exact)
  - every change to the method fitted on separate buildings, then re-scored on O7
- **What could go wrong:**
  - some full chiller models exceed the code's unmet-hours limit (sizing to raise before exporting models for submission)
  - offices over 20,000 m² aren't covered
  - the open O3 assumptions remain
- **Files:** `office/o7_validate/` (fast, validate, refit_system_layer, results, report). The system layer coefficients (v2) are in `office/o6_train/system_layer.json`.

### Added after O7: does it capture each heat gain and loss?
- **Variable by variable:** cooling load yearly, monthly and hourly, and the peak hour, are within about 1.5% of EnergyPlus. AC size (sum of zone peaks) is about 5% high, and fans are the least accurate end use (about 8% per building). Both of those come from the system layer, not the zones.
- **One change at a time:** we changed one input at a time (glass, walls, roof, shading, orientation, lighting, setpoint) on 20 offices and compared the change in cooling.
  - The model moved the right way every time (182/182).
  - It sized the big effects (sun through glass, window size, shading, lighting, setpoint) within about 2–9%.
  - The larger % errors only appear on tiny effects, under 2% of the cooling.
  - It slightly overstates the roof's effect, by about 10–15%.
- **What it does not do yet:** split the cooling into heat by source (glass, walls, roof, air, people, lights). That needs retraining with those parts as targets.

## O8. The browser tool

- **What we did:** put the fast method into a web page that runs entirely in the browser. See [o8_tool/README.md](o8_tool/README.md).
- **How:**
  1. `export.py` writes the trained networks (10 of them), the system layer and the Bengaluru weather into two files (5 MB).
  2. `fast.js` repeats every step of the Python fast method in JavaScript: zones, pieces, networks, building profile, AC electricity, 4 baselines, level.
  3. The page reads the form and redraws the results about 0.1 s after each change.
- **How we checked it:** we ran the JavaScript on the 150 O7 offices and compared it with Python. The largest difference was 0.0001%, and the level was the same on all 150. So the browser gives exactly what O7 checked against EnergyPlus. We also opened it in a real browser (Chrome) and tried a rectangle, a rotated courtyard, the compare panel, switching shape, and an out-of-range value.
- **What the user sees:**
  - the level, with a warning near a level line
  - energy by end use against the baseline
  - cooling by month and over a typical day
  - AC size
  - the zone plan coloured by cooling
  - a compare panel
- **What could go wrong:**
  - The page needs to be opened through a small local server, not double-clicked.
  - Inputs outside the trained ranges are refused rather than guessed.
  - Offices over 20,000 m² get a warning.
