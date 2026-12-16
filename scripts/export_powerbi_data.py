"""Export the verified analytical outputs as CSV inputs for the Power BI project.

Run after scripts/reproduce.py. Reads outputs/reproduced/ (SQLite cohort, held-out scores,
verification.json) and writes powerbi/data/, which is git-ignored: it holds order-level rows
derived from the Olist source (CC BY-NC-SA 4.0). Nothing is re-modelled. The outreach simulation
is re-run with the identical seed and loop as reproduce.py, and the export stops unless its power
equals the verified value.
"""
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency

ROOT = Path(__file__).resolve().parents[1]
SRC, OUT = ROOT / "outputs" / "reproduced", ROOT / "powerbi" / "data"
OUT.mkdir(parents=True, exist_ok=True)
ver = json.loads((SRC / "verification.json").read_text())

# ---------------------------------------------------------------- order-level cohort
con = sqlite3.connect(SRC / "olist_analytics.sqlite")
orders = pd.read_sql(
    "SELECT order_id, order_purchase_timestamp, customer_state, seller_state, category, delivery_delay_days, "
    "is_late, is_bad_review, review_score, distance_km, order_value FROM order_level_analytics", con)
con.close()
assert len(orders) == ver["descriptive"]["orders"] and int(orders.is_late.sum()) == ver["descriptive"]["late_orders"]
assert ((orders.delivery_delay_days > 0) == (orders.is_late == 1)).all()
orders["purchase_month"] = pd.to_datetime(orders.order_purchase_timestamp).dt.to_period("M").dt.to_timestamp().dt.date
BUCKETS = [(-np.inf, -15, "15+ days early"), (-15, -8, "8-14 days early"), (-8, 0, "0-7 days early"),
           (0, 3, "1-3 days late"), (3, 7, "4-7 days late"), (7, 14, "8-14 days late"), (14, np.inf, "15+ days late")]
orders["delay_bucket"], orders["delay_bucket_order"] = "Unknown", 99
for i, (lo, hi, label) in enumerate(BUCKETS):
    mask = (orders.delivery_delay_days > lo) & (orders.delivery_delay_days <= hi)
    orders.loc[mask, "delay_bucket"], orders.loc[mask, "delay_bucket_order"] = label, i + 1
orders["delivery_delay_days"] = orders.delivery_delay_days.round(4)
orders["distance_km"] = orders.distance_km.round(3)
orders.drop(columns="order_purchase_timestamp").to_csv(OUT / "orders.csv", index=False)

# ---------------------------------------------------------------- held-out early-warning scores
held = pd.read_csv(SRC / "held_out_scores.csv")
held["risk_decile"] = pd.qcut(held.risk_score, 10, labels=range(1, 11)).astype(int)
top = held[held.risk_decile == 10]
safe = ver["availability_safe"]
assert len(held) == safe["test"] and len(top) == safe["high_n"] and abs(top.is_bad_review.mean() - safe["high_bad_rate"]) < 1e-12
assert set(top.risk_band) == {"High"}
held["order_ref"] = held.order_id.str[:10]
held.to_csv(OUT / "held_out_scores.csv", index=False)

# ---------------------------------------------------------------- model metrics (verified values)
rows = []
for key, label in [("availability_safe", "Availability-safe (corrected)"),
                   ("timing_corrected_same_training", "Timing-corrected, original training rows"),
                   ("historical_reproduction", "Historical reproduction (superseded)")]:
    for metric, name in [("auc", "ROC-AUC"), ("precision", "Precision"), ("recall", "Recall"), ("f1", "F1"),
                         ("train", "Training orders"), ("test", "Held-out orders"),
                         ("high_bad_rate", "Top-decile bad-review rate"), ("test_bad_rate", "Held-out bad-review rate")]:
        if metric in ver[key]:
            rows.append({"evaluation": label, "metric": name, "value": float(ver[key][metric])})
pd.DataFrame(rows).to_csv(OUT / "model_metrics.csv", index=False)

# ---------------------------------------------------------------- outreach experiment simulation
sim = ver["simulation"]
p1, p2, n = sim["control_assumption"], sim["treatment_assumption"], sim["per_arm"]
rng = np.random.default_rng(sim["seed"])  # identical draw order to reproduce.py
runs = []
for i in range(sim["n_sims"]):
    c = int(rng.binomial(n, p1)); t = int(rng.binomial(n, p2))
    _, p, _, _ = chi2_contingency([[c, n - c], [t, n - t]])
    runs.append({"run": i + 1, "control_bad_rate": c / n, "treatment_bad_rate": t / n, "difference": t / n - c / n,
                 "p_value": p, "significant": int(p < sim["alpha"])})
runs = pd.DataFrame(runs)
assert abs(runs.significant.mean() - sim["observed_simulated_power"]) < 1e-12, runs.significant.mean()
runs["difference_bin"] = (np.floor(runs.difference / 0.02) * 0.02).round(2)
runs.to_csv(OUT / "simulation_runs.csv", index=False)
design = [("Control bad-review rate (assumed)", p1), ("Treatment bad-review rate (assumed)", p2),
          ("Significance level", sim["alpha"]), ("Planning power", sim["target_power"]),
          ("Orders per arm", n), ("Total sample", sim["total"]), ("Simulation runs", sim["n_sims"]),
          ("Seeded simulated power", sim["observed_simulated_power"])]
pd.DataFrame(design, columns=["parameter", "value"]).to_csv(OUT / "experiment_design.csv", index=False)
print({f.name: sum(1 for _ in open(f, encoding="utf-8")) - 1 for f in sorted(OUT.glob("*.csv"))})
