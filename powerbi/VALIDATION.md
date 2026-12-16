# Power BI validation

Run on 17 December 2026 in Power BI Desktop 2.161.732.0 (Microsoft Store), Windows 11.

| Check | Result |
|---|---|
| Project opens in Desktop | Yes: TMDL model and PBIR report loaded, no schema errors |
| Refresh from `powerbi/data/` | Yes: full refresh in about 11 s |
| Measures in error after refresh | 0 of 33 |
| Pages rendered and captured | 3 of 3; see `screenshots/` |
| DAX values vs independent pandas calculations | 352 of 352 match (relative tolerance 1e-9, 1e-4 for mean days vs ETA) |
| Slicer filter paths | Customer state and purchase year filter `Orders` through `DimState` and `DimMonth` (checked by DAX) |

Expected values come from the SQLite cohort, `held_out_scores.csv`, `risk_bands.csv` and `verification.json` in `outputs/reproduced/`. They do not come from the Power BI export, so the export step is checked too. The comparison is `scripts/validate_powerbi.py`; the results are in `validation/runtime_validation.json` and the queries in `validation/validation_queries.dax`.

## Headline figures
| Figure | Power BI (DAX) | Verified source | Match |
|---|---:|---:|:---:|
| Eligible delivered, reviewed orders | 95,832 | 95,832 | ✓ |
| SLA breaches (late orders) | 7,661 | 7,661 | ✓ |
| Late-delivery rate / on-time rate | 7.99% / 92.01% | 7,661 / 95,832 | ✓ |
| Bad-review rate, late deliveries | 54.05% | 0.540530 (`late_bad_rate`) | ✓ |
| Bad-review rate, on-time deliveries | 9.22% | 0.092230 (`on_time_bad_rate`) | ✓ |
| Rate ratio (late / on time) | 5.86 | 5.860682 | ✓ |
| Relative increase (ratio - 1) | 486.1% | 4.860682 | ✓ |
| Held-out orders | 1,277 | 1,277 | ✓ |
| Model ROC-AUC (availability-safe) | 0.6312 | 0.631168 | ✓ |
| Top-risk decile orders | 128 | 128 (`high_n`) | ✓ |
| Top-risk decile bad-review rate | 75.0% | 0.75 | ✓ |
| Held-out overall bad-review rate | 49.6% | 0.495693 | ✓ |
| Experiment sample (orders per arm) | 524 (262) | 524 (262) | ✓ |
| Planning power | 80% | 0.8 | ✓ |
| Monte Carlo runs | 10,000 | 10,000 | ✓ |
| Seeded simulated power | 77.74% | 0.7774 | ✓ |

The rate ratio and relative increase are recomputed in DAX from order rows. Simulated power is also recomputed in DAX, as the share of the 10,000 exported runs with p < 0.05. The export reran the seeded loop and asserted the verified value first.

The top-risk decile is decile 10 of the 1,277 held-out scores. It holds the same 128 orders as the "High" band in `risk_bands.csv`.

## Breakdowns checked
- **Orders, late rate and bad-review rate:** for all 27 customer states.
- **Orders and bad-review rate:** for all 74 categories and all 8 delay buckets.
- **Orders:** for each review score (1-5).
- **Orders and late rate:** for each of the 23 purchase months.
- **Orders and bad-review rate:** for each of the 10 risk deciles and 3 risk bands.
- **Filtered contexts:** customer state SP (orders, late rate, rate ratio) and purchase year 2018 (orders, late rate, late bad-review rate).

## Defect found and fixed
The first run showed one blank late-delivery rate: December 2016, which has 1 order and no late orders. `[SLA Breaches]` is blank when no order is late, and DIVIDE of a blank returns blank. The measure is now `DIVIDE ( [SLA Breaches] + 0, [Eligible Orders] )`. It returns 0% for such a month and still returns blank where there are no orders.

## Repeat the check manually
1. Refresh the report (see [README.md](README.md)).
2. Open **DAX query view**, paste a query from `validation/validation_queries.dax` and run it.
3. Compare the result with `validation/expected_values.json`.

## What this does not show
- Screenshots are crops of the report canvas from a scripted run with Desktop's side panes open. The only edit is the blacked-out order-reference column in `risk_experiment.png`.
- Publishing to the Power BI service, scheduled refresh and mobile layouts were not tested.
- Nothing here shows an operational deployment. The model results are retrospective, and the experiment figures are simulated from assumed rates.
