# Power BI report

`EcommerceDeliveryCXRisk.pbip` is a native Power BI Project: a TMDL semantic model and a three-page PBIR report. It was opened, refreshed and rendered in Power BI Desktop 2.161 (Microsoft Store) on 17 December 2026. Every DAX value in [VALIDATION.md](VALIDATION.md) was checked against pandas.

The project files contain no data. On refresh, Power Query reads the CSVs that `scripts/export_powerbi_data.py` writes to `powerbi/data/`. That folder is git-ignored because it holds order-level rows derived from Olist data.

| Table | File | Content |
|---|---|---|
| Orders | `orders.csv` | 95,832 delivered, reviewed orders: state, category, days vs ETA, late flag, review score, delay bucket |
| HeldOut | `held_out_scores.csv` | 1,277 held-out orders with availability-safe ETA+1 risk scores, bands and deciles |
| ModelMetrics | `model_metrics.csv` | ROC-AUC, precision, recall and F1 for each evaluation in `verification.json` |
| Simulation | `simulation_runs.csv` | 10,000 seeded runs of the proposed outreach experiment |
| ExperimentDesign | `experiment_design.csv` | Assumed rates, alpha, planning power, sample size |
| DimState, DimMonth | from `orders.csv` | Customer state and purchase month dimensions |

The export recomputes nothing: rows come from `outputs/reproduced/`. The simulation reruns the identical seeded loop from `scripts/reproduce.py`, and the export fails unless its power equals the verified 0.7774.

## Open and refresh
1. Run `python scripts/reproduce.py`, which needs the Olist CSVs in `data/raw/`. Then run `python scripts/export_powerbi_data.py`.
2. Open `powerbi/EcommerceDeliveryCXRisk.pbip` in Power BI Desktop (free, Microsoft Store). The report opens without data.
3. Go to **Home > Transform data > Edit parameters**. Set **ProjectRoot** to your clone's root folder, with a trailing `\`. The committed value is a placeholder, `C:\E-Commerce-Delivery-CX-Risk-Analytics\`.
4. Click **Refresh**. It takes about 11 seconds.
5. Optional: follow [VALIDATION.md](VALIDATION.md).

Saving in Desktop writes `.pbi/cache.abf`, which contains the loaded rows. It is git-ignored; do not commit it. To regenerate the project files, run `python scripts/build_powerbi.py`, which overwrites edits made in Desktop.

## Pages
| Page | Content |
|---|---|
| Delivery Performance | Slicers: customer state, category, purchase year, seller state. Cards: eligible orders, late and on-time rates, SLA breaches, days vs ETA. Charts: delay distribution, late rate by month, late rate by state, breaches by state |
| Customer Experience & Review Risk | Same slicers. Cards: bad-review rate for late and on-time orders, rate ratio, relative increase, average score. Charts: bad-review rate by delay, rating distribution, late vs on time, categories, state table |
| Operational Risk & Experimentation | Cards: ROC-AUC, top-decile and overall bad-review rate, lift, sample size, planning and simulated power, runs. Charts: risk deciles, model metrics, top 15 high-risk orders, simulated outcome distribution, experiment design |

## Model
`DimState` relates one-to-many, single direction, to `Orders`; so does `DimMonth`. The page 3 tables are standalone, so the page 1 and 2 slicers do not change the fixed held-out cohort. Measures are in the `KPI` table, grouped into display folders: Delivery, Review risk, Early warning and Experiment. Implicit measures are disabled.

## Reading the figures
- **Associations:** late and on-time bad-review rates are associations, not causal effects.
- **Ratio and increase:** 5.86× is the rate ratio. +486% is the relative increase (ratio minus 1). Both describe the same gap.
- **Model results:** retrospective. Scores were calculated after the fact for a chronological held-out cohort, using information available at the ETA+1 checkpoint. No model has been deployed.
- **Experiment:** a proposal. Power figures come from assumed rates and a seeded simulation, not observed outcomes.

## Data and licence
The data is Olist's [Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), CC BY-NC-SA 4.0; see [DATA_LICENSE.md](../DATA_LICENSE.md). Screenshots in `screenshots/` show aggregate views. In `risk_experiment.png` the order-reference column of the high-risk table was blacked out after capture, so no order identifiers are published. The live report shows ten-character prefixes of Olist order IDs.

`Ecommerce_Delivery_CX_POWERBI_READY(1).xlsx` and `dashboard.png` are an Excel workbook and a Python-generated preview, not Power BI files.
