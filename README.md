# E-Commerce Delivery & CX Risk Analytics

I used Olist's public order data to examine how delivery delays relate to reviews and whether overdue orders can be prioritised for intervention.

![Analytical dashboard export](powerbi/dashboard.png)

## Findings

Across **95,832 delivered and reviewed orders**, late orders had a **54.1%** bad-review rate versus **9.2%** on time: a **5.86× rate ratio**, or **486.1% relative increase**. A controlled logistic association gives an odds ratio of **1.86 per standard deviation of final delay**, controlling for distance, order value and category. This is association, not causal customer impact.

ZIP-prefix coordinates cover **99.5%** of this cohort using **1,000,163** geolocation rows. Distances are Haversine approximations.

## Corrected early-warning evaluation

Prediction checkpoint: **estimated delivery date + one day**. Only orders still undelivered then enter the retrospective checkpoint cohort.

Seller review history now uses the later of actual delivery and review-answer time, with strict historical joins. Training labels must be observable before the held-out start, **2018-05-05**. This excludes **210** previously used training outcomes; **4,894** training and the same **1,277** held-out orders remain.

| Held-out measure | Corrected value |
|---|---:|
| ROC-AUC | 0.63117 |
| Precision / recall / F1, threshold 0.5 | 0.6371 / 0.4771 / 0.5456 |
| Top-risk decile | 128 orders; 75.0% bad reviews |
| Entire held-out checkpoint cohort | 49.6% bad reviews |
| Top-risk decile mean distance | 648.4 km |

The historical model's AUC **0.63725** is reproduced and retained as a comparison, not the corrected headline. Deciles are descriptive rankings within the held-out scores, not production-calibrated thresholds. Seller history can update with outcomes genuinely available by each checkpoint.

## Simulated outreach experiment

Assumptions: 75% control bad-review probability and 63.75% treatment probability, a **15% relative reduction**, not an observed effect.

The planning calculation targets **80% power**, two-sided alpha **0.05**, at **262 orders per arm / 524 total**. The corrected fixed-seed simulation uses **10,000** Yates-corrected chi-square tests and obtains **77.74%** simulated power. The historical unseeded result, 76.95%, is retained in [historical evidence](docs/historical/ab_test_summary_original.csv). Neither the planning target nor a simulated p-value demonstrates real intervention impact.

## Reproduce

Use Python 3.12. Download and extract the [official Olist dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) into data/raw. See [file/source details](data/README.md).

~~~powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe scripts/reproduce.py
.venv/Scripts/python.exe scripts/update_artifacts.py
.venv/Scripts/python.exe scripts/verify_outputs.py
~~~

The script builds the one-row-per-order table, reproduces the historical model, runs two controlled corrections, verifies feature availability, executes the SQL library and generates tables and PNGs. The [notebook](notebooks/notebooks/Ecommerce_Delivery_CX_Risk_Analytics.ipynb) runs the same steps in order.

## Deliverables and limitations

- [Power BI project](powerbi/README.md) (`powerbi/EcommerceDeliveryCXRisk.pbip`): a TMDL semantic model with 33 DAX measures and three report pages (delivery performance, review risk, early warning and experimentation). It was refreshed and rendered in Power BI Desktop, and its DAX values matched pandas in 352 of 352 checks ([validation](powerbi/VALIDATION.md), [screenshots](powerbi/screenshots/)). Its inputs come from `scripts/export_powerbi_data.py`; no .pbix with embedded rows is published.
- [Excel workbook](powerbi/Ecommerce_Delivery_CX_POWERBI_READY%281%29.xlsx): tables and native Excel charts. It is not a Power BI file.
- [Static Python chart exports](outputs/) and the dashboard image above.
- [Controlled evaluation evidence](outputs/reproduced/verification.json), [timing correction details](docs/CORRECTIONS.md), [SQL](sql/).

The retrospective population includes delivered, reviewed orders with item records; cancelled, unreviewed and never-delivered orders are excluded. This selection limits operational generalisation. Review scores proxy CX, and geographic distances approximate routes. No live deployment, customer experiment or causal intervention effect is established.
