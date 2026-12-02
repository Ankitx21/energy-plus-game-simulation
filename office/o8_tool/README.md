# O8: the browser tool

Pick a shape, enter the design, and see the ECSBC 2024 result immediately. Everything runs in the browser: no server-side code, and nothing is sent anywhere.

## Run it
```
cd office/o8_tool/web
python -m http.server 8000
```
Then open http://localhost:8000. The page needs a local server because browsers won't load the model file from a double-clicked page. Any static web host works the same way.

## What it shows
- **ECSBC level** and the savings % (rounded). There's a warning when the savings are within 3 points of a level line.
- **Energy use (MEPI)** against the ECSBC baseline (average of 4 rotations), split by end use: compressor, fans, pumps, lighting, equipment.
- **Cooling load** (heat to remove): yearly, by month, and over a typical day of any month.
- **AC size**, as the sum of the zone peaks (kW and TR). This tends to be about 5% high (O7).
- **Zone plan:** each floor type drawn with its 5 m perimeter zones and core, coloured by cooling per m², plus a table per zone.
- **Compare:** keep a design as "A", change inputs, and see the differences.

Inputs are limited to the ranges the model was trained on. Offices over 20,000 m² get a warning.

## Files
| File | What it does |
|---|---|
| `export.py` | Writes the trained networks, system layer and Bengaluru weather into `web/model.bin` (5 MB) and `web/model.json`. Rerun after retraining. |
| `web/fast.js` | The fast method in JavaScript, a port of `o7_validate/fast.py` and the code it calls |
| `web/app.js`, `web/index.html` | The screen |
| `test_js.mjs` | Gate: JavaScript vs Python on the 150 O7 offices (`node office/o8_tool/test_js.mjs`) |

## Gate result
JavaScript vs Python on the 150 O7 offices:
- largest difference: MEPI 0.0001%, cooling 0.000001%, savings 0.00006 points
- same level on 150/150
- about 0.1 s for a full compliance check (proposed + 4 baselines) in Node

So the browser gives the same answers that O7 checked against EnergyPlus.

## Not in this version (from PLAN.md O8)
- **Heat by source** (glass, walls, roof, air, people, lights): needs the model retrained with those parts as targets. Postponed by decision on 2026-12-02.
- **Electricity bill:** left out on purpose (not wanted for now).
- **Drawing your own footprint:** templates only (rectangle, L, U, courtyard, octagon), as agreed in O1.
