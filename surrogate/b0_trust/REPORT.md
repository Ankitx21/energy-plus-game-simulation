# B0 report: can we trust the stage 1 pipeline and numbers?

**Date:** 2026-11-27 · **Script:** [check_stage1.py](check_stage1.py) · **Raw numbers:** [results.json](results.json)
**Tested:** the developer's draft + 20 random stage 1 designs that together use every choice of every option.

## Verdict

**Yes, we can build stage 2 on this pipeline**, with two changes: train on the **accurate** EnergyPlus settings, and describe the heat breakdown as **gross gains**. One modelling assumption (the whole house is cooled) makes AC homes look heavy next to Indian surveys; it goes on the agenda for B1.

| Check | Result | Pass? |
|---|---|---|
| 1. EnergyPlus 24.2 vs game table (26.2) | Yearly cooling within 0.33 %, comfort within 0.1 points, peak within 1.9 % | ✅ |
| 2. Fast vs accurate settings | AC designs: cooling within ~1 %, peak 6–12 % low. Mixed mode: cooling up to 7 % low, peak up to 23 % low | ⚠️ use accurate for training |
| 3. Heat in = heat out | EnergyPlus's own air balance closes exactly. Our accounting leaves 2–7 % (0.3–1.8 MWh/yr) unexplained on the surface side | ✅ for results, ⚠️ for the breakdown |
| 4. Energy use vs published Indian homes | 17–73 kWh/m²·yr (median 25). Plausible per m²; whole-house AC is high next to surveyed AC homes | ⚠️ discuss in B1 |
| Speed on this desktop (30 workers) | Fast 533 designs/min · accurate 250 designs/min, 0 errors | ✅ |

## 1. EnergyPlus version

Running on 24.2 instead of 26.2 changes nothing that matters: the worst single number of all 57 stored columns was off by 0.47 % of its range (time "too hot", a column the game barely uses). **The 20,736 stage 1 results stay valid as the benchmark** for the trained model.

## 2. Fast vs accurate settings

Stage 1 used "fast" settings (2 timesteps per hour; all sunlight through windows lands on the floor). It was tested on 8 designs and recorded "cooling within ±0.8 %". On these 21 designs:

- **Full-time AC:** cooling within about 1 %, as recorded. Peak cooling 6–12 % low.
- **Mixed mode:** cooling 3–7 % low, peak up to 23 % low. AC runs only a little in this mode (600–3,000 kWh/yr), so small differences become large percentages, but the bias is real and one-sided.
- **Fans only:** no AC, so no difference; comfort within 0.8 points.

**Recommendation:** generate the stage 2 training data with **accurate** settings. It costs 2.5× the time, which on this desktop means about **2 hours for 30,000 buildings**, and removes a systematic error the model would otherwise learn. The game stays on its fast table; that is fine for a teaching game.

## 3. Heat balance (is anything double counted?)

Over a year, heat that enters the house must equal heat that leaves (walls, roof, floor, glass, air) plus heat the AC removes. We added EnergyPlus outputs for heat **lost** as well as gained and added up the books.

- **EnergyPlus itself balances exactly** (its own air heat balance has zero deviation), and its air-exchange figure equals ours to the kWh. The simulation is sound.
- **Our surface accounting leaves a surplus of 2–7 %** of heat in (0.3–1.8 MWh/yr, or 2–10 % of the net window gain). It is larger in naturally ventilated designs. The likely cause is sunlight that enters, bounces and leaves again through the glass: EnergyPlus counts it in the window gain but reports no matching loss. This does not touch cooling, comfort or peak, which come straight from EnergyPlus.
- **The game's "where the heat comes from" adds gains only.** For the draft: 84,000 kWh of gains, of which the AC removes 31,000 kWh (sensible) and the rest leaves again, 9,400 kWh of it back out through the glass. Nothing is double counted, but the bars are **gross gains**, good for ranking sources and not for adding up to the cooling.

**For stage 2:** keep the breakdown as gross gains and label it so. If the tool ever shows net flows, revisit the window term.

## 4. Energy use vs published Indian homes

| Source | Figure |
|---|---|
| These 21 designs (3-star AC where AC is used) | 17–73 kWh/m²·yr, median 25 |
| Survey of Indian dwellings, modern houses | average 39 kWh/m²·yr (29–51) |
| MNIT study of Indian homes | mean 69 kWh/m²·yr (43–97) |
| Survey: homes with AC vs without | 4,208 vs 2,260 kWh per home per year |

Per m², our designs fall inside the published ranges. Per home, the draft (whole house cooled 13 h a day, 220 m²) uses about 16,000 kWh/yr, roughly four times the surveyed AC household. Surveyed homes are smaller and usually cool one or two bedrooms. **So full-AC results are realistic for "cool the whole house" but high for typical Indian use.** Proposal for B1: add an input for the share of the house that is air-conditioned, or change the default AC pattern to bedrooms at night.

These comparisons are rough: the studies measure differently and are not all Bengaluru.

Sources: [Brookes study of Indian dwellings with and without AC](https://radar.brookes.ac.uk/radar/file/b4988545-d335-44d7-9129-4216da43a844/1/Examining%20the%20magnitude%20and%20causes%20of%20variation%20in%20electricity%20use%20in%20a%20sample%20of%20Indian%20dwellings%20with%20and%20without%20air%20conditioning.pdf) · [MNIT thesis](https://idr.mnit.ac.in/bitstream/123456789/884/1/2015RAR%209038-Neeti.pdf) · [Granthaalayah study of Indian dwellings](https://granthaalayahpublication.org/journals/granthaalayah/article/download/5662/5495/31853)

## Decisions for you

1. **Accurate settings for training data** (~2 h instead of ~50 min for 30,000 runs). Recommended.
2. **AC pattern** (whole house vs bedrooms only, or a new input): decide in B1.

## How to re-run

```
.venv\Scripts\python surrogate\b0_trust\check_stage1.py      # ~1 min on the desktop
.venv\Scripts\python sim\run_batch.py --test --workers 30     # speed test (add --settings accurate)
```
