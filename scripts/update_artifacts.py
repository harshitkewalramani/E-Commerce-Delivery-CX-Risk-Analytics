"""Refresh affected Excel cells/tables from the controlled evaluation."""
from pathlib import Path
import json,pandas as pd
from xlsx_patch import patch_workbook
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/reproduced"
v=json.loads((OUT/"verification.json").read_text());m=v["availability_safe"];d=v["descriptive"]
risk=pd.read_csv(OUT/"risk_bands.csv")
model=pd.DataFrame([{"model":"Availability-safe early-warning logistic","ROC-AUC":m["auc"],"precision":m["precision"],"recall":m["recall"],"F1":m["f1"]}])
sample=pd.read_excel(ROOT/"powerbi/Ecommerce_Delivery_CX_POWERBI_READY(1).xlsx",sheet_name="Order Sample")
features=pd.read_csv(OUT/"sample_review_features.csv").set_index("order_id").available_bad_rate
assert sample.order_id.isin(features.index).all()
sample["seller_prior_bad_rate"]=sample.order_id.map(features)
tables={"Early Warning Model":model,"Risk Bands":risk,"Order Sample":sample}
updates={"Dashboard":{"K3":"Late/on-time rate ratio","K4":d["rate_ratio"],"A7":"Retrospective ETA+1 checkpoint cohort; review availability and training-label cutoff enforced."}}
for i,rate in enumerate(risk.bad_review_rate,11):updates["Dashboard"][f"I{i}"]=rate*100;updates["Dashboard"][f"J{i}"]=rate*100
print(json.dumps(patch_workbook(ROOT/"powerbi/Ecommerce_Delivery_CX_POWERBI_READY(1).xlsx",tables,updates),indent=2))
