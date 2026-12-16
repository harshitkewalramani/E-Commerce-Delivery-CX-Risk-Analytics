"""Compare DAX results from the Power BI model with independent pandas calculations.

Expected values are computed from the SQLite cohort and held-out scores in outputs/reproduced/
and from verification.json, not from the powerbi/data/ export the report loads.

1. Run scripts/export_powerbi_data.py, open powerbi/EcommerceDeliveryCXRisk.pbip and refresh.
2. Run powerbi/validation/validation_queries.dax and save the results as JSON
   ({query name: [row objects]} with the column names Power BI returns).
3. python scripts/validate_powerbi.py <results.json>
"""
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
R, OUT = ROOT / "outputs" / "reproduced", ROOT / "powerbi" / "validation"
ver = json.loads((R / "verification.json").read_text())
con = sqlite3.connect(R / "olist_analytics.sqlite")
o = pd.read_sql("SELECT customer_state, category, delivery_delay_days, is_late, is_bad_review, review_score, "
                "order_purchase_timestamp FROM order_level_analytics", con)
con.close()
o["month"] = pd.to_datetime(o.order_purchase_timestamp).dt.to_period("M").dt.to_timestamp()
h = pd.read_csv(R / "held_out_scores.csv")
h["risk_decile"] = pd.qcut(h.risk_score, 10, labels=range(1, 11)).astype(int)
d, safe, sim = ver["descriptive"], ver["availability_safe"], ver["simulation"]
late, ontime = o[o.is_late == 1], o[o.is_late == 0]
ratio = late.is_bad_review.mean() / ontime.is_bad_review.mean()

expected = {"headline": {
    "Eligible Orders": d["orders"], "SLA Breaches": d["late_orders"], "Late Delivery Rate": d["late_orders"] / d["orders"],
    "On-time Delivery Rate": 1 - d["late_orders"] / d["orders"], "Average Days vs ETA": float(o.delivery_delay_days.mean()),
    "Bad Review Rate": float(o.is_bad_review.mean()), "Late Bad Review Rate": d["late_bad_rate"],
    "On-time Bad Review Rate": d["on_time_bad_rate"], "Late vs On-time Rate Ratio": d["rate_ratio"],
    "Late vs On-time Relative Increase": d["relative_increase"], "Rate Ratio Label": f"{d['rate_ratio']:.2f}x rate ratio",
    "Relative Increase Label": f"+{d['relative_increase'] * 100:.0f}% relative increase",
    "Average Review Score": float(o.review_score.mean()), "Held-out Orders": safe["test"],
    "Held-out Bad Review Rate": safe["test_bad_rate"], "Top Decile Orders": safe["high_n"],
    "Top Decile Bad Review Rate": safe["high_bad_rate"], "Top Decile Lift": safe["high_bad_rate"] / safe["test_bad_rate"],
    "Model ROC-AUC": safe["auc"], "Experiment Sample Size": sim["total"], "Orders per Arm": sim["per_arm"],
    "Planning Power": sim["target_power"], "Simulation Runs": sim["n_sims"], "Simulated Power": sim["observed_simulated_power"]}}
assert abs(ratio - d["rate_ratio"]) < 1e-12


def grouped(df, key, **aggs):
    g = df.groupby(key)
    return {str(k): {n: float(f(g)[k]) for n, f in aggs.items()} for k in g.groups}


expected["by_customer_state"] = grouped(o, "customer_state", orders=lambda g: g.size(), late_rate=lambda g: g.is_late.mean(),
                                        bad_rate=lambda g: g.is_bad_review.mean())
expected["by_category"] = grouped(o, "category", orders=lambda g: g.size(), bad_rate=lambda g: g.is_bad_review.mean())
expected["by_review_score"] = grouped(o, "review_score", orders=lambda g: g.size())
m = grouped(o, "month", orders=lambda g: g.size(), late_rate=lambda g: g.is_late.mean())
expected["by_month"] = {k[:10]: v for k, v in m.items()}
expected["by_risk_decile"] = grouped(h, "risk_decile", orders=lambda g: g.size(), bad_rate=lambda g: g.is_bad_review.mean())
bands = pd.read_csv(R / "risk_bands.csv")
expected["by_risk_band"] = {b: {"orders": float(n), "bad_rate": float(r)} for b, n, r in zip(bands.risk_band, bands.orders, bands.bad_review_rate)}
sp = o[o.customer_state == "SP"]
expected["filter_state_sp"] = {"orders": len(sp), "late_rate": float(sp.is_late.mean()),
                               "rate_ratio": float(sp[sp.is_late == 1].is_bad_review.mean() / sp[sp.is_late == 0].is_bad_review.mean())}
y = o[o.month.dt.year == 2018]
expected["filter_year_2018"] = {"orders": len(y), "late_rate": float(y.is_late.mean()),
                                "late_bad_rate": float(y[y.is_late == 1].is_bad_review.mean())}

# Delay buckets use the same boundaries as export_powerbi_data.py.
b = pd.cut(o.delivery_delay_days, [-1e9, -15, -8, 0, 3, 7, 14, 1e9],
           labels=["15+ days early", "8-14 days early", "0-7 days early", "1-3 days late", "4-7 days late",
                   "8-14 days late", "15+ days late"]).astype(object).fillna("Unknown")
expected["by_delay_bucket"] = grouped(o.assign(bucket=b), "bucket", orders=lambda g: g.size(), bad_rate=lambda g: g.is_bad_review.mean())

OUT.mkdir(parents=True, exist_ok=True)
(OUT / "expected_values.json").write_text(json.dumps(expected, indent=2, default=float), encoding="utf-8")
if len(sys.argv) < 2:
    sys.exit("expected_values.json written; pass a DAX results JSON to compare")

actual = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
clean = lambda k: k.split("[")[-1].rstrip("]")  # noqa: E731
# Delay values are exported at 4 decimals, so their mean can differ in the 5th decimal.
TOL = {"Average Days vs ETA": 1e-4}


def same(a, e, key):
    if isinstance(e, str) or isinstance(a, str):
        return str(a) == str(e)
    return a is not None and abs(float(a) - float(e)) <= TOL.get(key, 1e-9) * max(1.0, abs(float(e)))


def key_of(v):
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)[:10] if "T" in str(v) or ":" in str(v) else str(v)


checks = []
for name, exp in expected.items():
    rows = actual.get(name)
    if not isinstance(rows, list):
        checks.append({"query": name, "item": "*", "status": "missing", "actual": rows}); continue
    if name == "headline" or name.startswith("filter"):
        row = {clean(k): v for k, v in rows[0].items()}
        checks += [{"query": name, "item": k, "expected": e, "actual": row.get(k),
                    "status": "match" if same(row.get(k), e, k) else "MISMATCH"} for k, e in exp.items()]
        continue
    got = {}
    for r in rows:
        keys = [v for k, v in r.items() if not k.startswith("[")]
        got["|".join(key_of(v) for v in keys)] = {clean(k): v for k, v in r.items() if k.startswith("[")}
    for k, vals in exp.items():
        for metric, e in vals.items():
            a = got.get(k, {}).get(metric)
            checks.append({"query": name, "item": f"{k}.{metric}", "expected": e, "actual": a,
                           "status": "match" if same(a, e, metric) else "MISMATCH"})
summary = {"checks": len(checks), "matches": sum(c["status"] == "match" for c in checks),
           "mismatches": [c for c in checks if c["status"] != "match"][:20]}
(OUT / "runtime_validation.json").write_text(json.dumps({"summary": summary, "checks": checks}, indent=2, default=str),
                                             encoding="utf-8")
print(json.dumps(summary, indent=2, default=str)[:3000])
