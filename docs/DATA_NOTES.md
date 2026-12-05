# Data Notes — Prices, Emission Factors, and Object Masses

> **Important:** The CSV datasets in `backend/data/` contain **indicative baseline values** prepared for the SecondLife AI academic mini-project demo. Before final submission or publication, the team should verify and cite authoritative primary sources for each dataset.

## 1. `backend/data/prices.csv`
- Contains indicative Indian retail price ranges (`price_lo`, `price_hi` in whole INR) for ~60 common hardware, stationery, sewing, and gardening consumables.
- Intended to be cross-checked against local Indian hardware/craft store rates or marketplace listings and cited in the project report.

## 2. `backend/data/emission_factors.csv`
- Contains indicative virgin-material production emission factors (`kg_co2e_per_kg`) for 10 material categories (`wood`, `glass`, `plastic_pet`, `plastic_hdpe`, `steel`, `aluminium`, `cotton_textile`, `paper_cardboard`, `ceramic`, `rubber`).
- Before final viva/report submission, cite standard lifecycle inventory references (e.g., UK DEFRA/DESNZ conversion factors, IPCC guidelines, Ecoinvent summaries, or CPCB/India GHG Platform figures).

## 3. `backend/data/object_mass.csv`
- Contains typical household item masses (`typical_mass_kg`) used when estimating avoided virgin material mass from a single 2D photo.
- Actual object weights vary by size and wall thickness; document measurement assumptions in the final evaluation section.

## 4. Phase 2 Path Data (`path_factors.csv`, `scrap_rates.csv`, `path_guidance.json`)
- **`backend/data/path_factors.csv`**: Indicative category suitability factors (`donate_factor`, `recycle_factor`) and good-condition Indian second-hand resale price bands (`resale_low_inr`, `resale_high_inr`) across all 9 perception categories.
- **`backend/data/scrap_rates.csv`**: Indicative local scrap (*kabadiwala*) rate ranges (`inr_per_kg_lo`, `inr_per_kg_hi`) across 12 material types.
- **`backend/data/path_guidance.json`**: Generic accepting organisation types, preparation checklists, exclusion rules, recycle streams, and selling tips (without real organisation names, phone numbers, or websites).
- **Verification Requirement**: All values in these files are indicative baselines only and must be verified by the team against a local scrap dealer, a public second-hand marketplace price check (e.g., OLX / local shop), and recorded with the verification date and source before final submission.
