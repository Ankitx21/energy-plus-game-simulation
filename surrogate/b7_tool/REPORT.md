# B7: Browser tool

**Result: done. The design-check tool runs the B6 model in the browser, gives the same answers as Python, and works on desktop and phone.**

![Desktop](screenshots/desktop.png)

## How to open it

Double-click `tool.bat` in the project folder, then go to http://localhost:8001. It needs no internet once loaded (the font falls back to the system font if offline) and no backend. Everything runs in the page.

## What it does

- **Inputs:** the 23 design inputs, grouped as Shape, Windows, Walls and roof, Air and cooling, People, plus rooftop solar and AC efficiency. Each has a slider and a number box.
  - Material pickers (wall, roof, glass) fill in realistic U-value, heat capacity and colour. "Custom values" lets an expert type their own.
  - **Start from** offers the game's house and 8 typical Bengaluru homes.
- **Results update instantly** as anything changes (a few milliseconds):
  - electricity per year and per m²
  - comfortable hours (IMAC) and too-hot hours
  - AC size in tons
  - hottest indoor hour
  - bill
  - solar needed for net zero and whether it fits on the roof
  - a monthly electricity chart (AC, fans, lighting, appliances, solar)
  - where the heat comes from: roof, each wall, each window's sun, air leakage, and glass conduction
- **Pin as baseline:** freeze one design and see every change as "+/− vs baseline" in green or red.
- **Advice line:** names the biggest heat source and what would cut it. Following the B5 finding, it does not suggest insulating a roof that is already white.
- **Honesty:**
  - Inputs outside the trained ranges, or unrealistic combinations, produce a warning instead of a silent guess.
  - A result gets a **less certain** chip when the five networks disagree more than usual (the top 10 % of disagreement in testing).
  - The "How it works" section states the measured accuracy and what the tool is not for.

## Checks

| Check | Result |
|---|---|
| Browser vs Python, 46 reference homes (20 test homes, 25 sampled, game house): features | worst difference 0.0008 % ✓ |
| Browser vs Python: all 30 predictions | worst difference 0.002 % ✓ |
| Realism check wrongly flags a valid home | 0 of 46 ✓ |
| Game house: AC size | 8.5 ton (game table about 8 ton) ✓ |
| Desktop (1400 px) and phone (375 px) layout | no overflow; sticky summary bar on phones ✓ |

Run the automatic check any time with `node tool/dev/check.mjs`.

### Start designs, as the tool shows them

| Start design | Floor area | Cooling | Electricity / yr | Comfortable | AC size | Hottest indoor |
|---|---|---|---|---|---|---|
| The game's house | 220 m² | AC | 15,861 kWh | 91 % | 8.5 ton | 33.2 °C |
| 30×40 site, G+1 | 156 m² | fans | 2,819 kWh | 85 % | none | 34.2 °C |
| 20×30 narrow site | 155 m² | fans | 3,109 kWh | 85 % | none | 33.9 °C |
| 40×60 villa | 344 m² | AC | 18,411 kWh | 100 % | 4.5 ton | 24.9 °C |
| Gated villa, lots of glass | 401 m² | AC | 20,885 kWh | 100 % | 5.5 ton | 24.6 °C |
| Compact older house | 68 m² | fans | 1,615 kWh | 82 % | none | 35.3 °C |
| Eco house, earth walls | 127 m² | fans | 2,129 kWh | 91 % | none | 31.5 °C |
| Builder G+2 rental | 368 m² | AC | 15,046 kWh | 93 % | 13 ton | 32.2 °C |
| Modern mid-size, mixed | 152 m² | fans + AC | 2,591 kWh | 94 % | 2 ton | 31.8 °C |

## Files

- `tool/index.html`, `tool/css/tool.css`
- `tool/js/model.js`: features and the network forward pass (the same maths as `surrogate/features.py` and `nn.py`)
- `tool/js/economics.js`: AC electricity, lighting, appliances, solar, bill and CO₂ on top of the predictions (the same formulas as the game)
- `tool/js/app.js`: the page
- `tool/model/`: the network weights (2.3 MB), constants, and the reference cases
- `tool/dev/check.mjs` (browser vs Python test) and `tool/dev/phone.html` (phone-width preview)
- `surrogate/b7_tool/make_reference.py`: builds the reference cases from `b6_train/models/final.pkl`
- `surrogate/b7_tool/export_constants.py`: writes `tool/model/constants.json` from the Python inputs and materials
- `tool.bat`: serves the tool on port 8001

## Not done here

- Bill payback for upgrades (the plan mentioned reusing the game's payback chart). Pin-as-baseline plus the bill delta covers the main comparison; payback needs upgrade costs, which only stage 1's fixed options have.
- Real-user testing. That is B8.

## Next

B8: 3–5 architects or students try it on a real project. Note what confuses them and which inputs they are missing, then decide between per-zone results, more inputs, or more cities.
