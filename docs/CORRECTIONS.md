# Controlled timing correction

## Fixed aspects
Same raw source bytes, one-row-per-order method, final-delay association, ETA+1 open-order cohort, chronological split boundary and held-out order IDs; same features except the review-history availability correction, preprocessing, logistic model and 0.5 classification threshold. No hyperparameter search or test-set optimisation.

## Defects and corrections
The historical seller bad-review feature joined outcomes at delivery, before some reviews existed. A score now becomes observable at max(delivery time, review answer time). Missing answer times are excluded from history. A strict backward as-of join uses only events before prediction; direct event filtering independently checks sampled feature values. Current undelivered orders cannot contribute their own review scores.

At model fit time, 210 original training labels were not yet observable by the test start. They are removed; 4,894 training rows remain. Held-out IDs remain unchanged (1,277). Equal-timestamp ordering is explicitly preserved.

## Actual controlled results
| Variant | AUC | Training rows |
|---|---:|---:|
| Historical reproduction | 0.63725187 | 5104 |
| Review-availability correction only | 0.63802950 | 5104 |
| Review availability plus label cutoff | 0.63116825 | 4894 |

4,195 early-warning feature values differ. Corrected precision 0.63713080, recall 0.47709321, F1 0.54561879. Top decile remains 128 orders with 75.0% bad reviews, versus 49.5693% overall. Its membership changes: mean distance 648.353042 km rather than 809.0024 km.

The cohort is retrospectively selected from delivered/reviewed orders. The correction addresses the identified availability defects; it does not establish deployment performance on cancelled, unreviewed or never-delivered orders.

## Simulation
Seed 42, PCG64, 10,000 simulations, same 75%/63.75% assumptions, alpha .05 and 262 orders/arm. Actual simulated power 0.7774. Historical 0.7695 remains in docs/historical/ab_test_summary_original.csv. No live experiment occurred.

## Reproduce and inspect
Run scripts/reproduce.py, scripts/update_artifacts.py, scripts/verify_outputs.py after obtaining raw source data. Evidence and hashes: outputs/reproduced/verification.json. SQL results include eight executed queries. Raw data and order-level generated files are Git-ignored.

Excel and PNGs are analytical artifacts; there is no supplied editable Power BI report. Unaffected workbook archive members are preserved exactly.
