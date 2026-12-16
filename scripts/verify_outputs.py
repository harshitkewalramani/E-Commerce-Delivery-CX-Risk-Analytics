from pathlib import Path
import json, sqlite3
import pandas as pd
from openpyxl import load_workbook
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"outputs/reproduced"
v=json.loads((OUT/"verification.json").read_text())

m=v["availability_safe"]
assert m["test"]==v["historical_reproduction"]["test"]==1277
assert m["train"]==4894 and v["training_labels_excluded_at_cutoff"]==210
assert round(m["high_bad_rate"]*100,1)==75.0
assert round(m["test_bad_rate"]*100,1)==49.6
assert abs(m["auc"]-.631168251351643)<1e-12
assert v["simulation"]["seed"]==42 and v["simulation"]["n_sims"]==10000
assert abs(v["simulation"]["observed_simulated_power"]-.7774)<1e-12
w=load_workbook(ROOT/"powerbi/Ecommerce_Delivery_CX_POWERBI_READY(1).xlsx",data_only=True)
assert abs(w["Dashboard"]["K4"].value-v["descriptive"]["rate_ratio"])<1e-12
assert abs(w["Early Warning Model"]["B2"].value-m["auc"])<1e-12
assert len(v["sql_query_result_counts"])==8
result={"source_and_controlled_evaluation_checks":"passed","workbook_value_checks":"passed","sql_selects_executed":8,"independent_history_checks":v["independent_feature_checks"]}
(OUT/"acceptance_checks.json").write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
