"""Generate the E-Commerce Delivery & CX Risk Power BI project (PBIP) in powerbi/.

Inputs are the CSVs written by scripts/export_powerbi_data.py to powerbi/data/ (git-ignored),
loaded through one Power Query parameter, ProjectRoot. No data is stored in the project files.

    python scripts/build_powerbi.py                      # placeholder ProjectRoot, for committing
    python scripts/build_powerbi.py --root D:\\clone\\  --out <folder>   # local runtime copy
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
from pbip_lib import (AQUA, BLUE, GREEN, GREY, NAVY, ORANGE, RED, Page, Table, col, csv_query,  # noqa: E402
                      mea, measure_table, write_project)

ap = argparse.ArgumentParser()
ap.add_argument("--root", default="C:\\E-Commerce-Delivery-CX-Risk-Analytics\\")
ap.add_argument("--out", default=str(ROOT / "powerbi"))
args = ap.parse_args()
NAME = "EcommerceDeliveryCXRisk"
D = "powerbi\\data\\"


def c(name, kind="string", **kw):
    return {"name": name, "type": kind, **kw}


order_cols = [c("order_id", hidden=True), c("customer_state"), c("seller_state"), c("category"),
              c("delivery_delay_days", "double", fmt="0.0"), c("is_late", "int64"), c("is_bad_review", "int64"),
              c("review_score", "int64"), c("distance_km", "double", fmt="#,0"), c("order_value", "double", fmt="#,0.00"),
              c("purchase_month", "dateTime", fmt="mmm yyyy"), c("delay_bucket", sort="delay_bucket_order"),
              c("delay_bucket_order", "int64", hidden=True), c("delivery_status", derived=True), c("review_outcome", derived=True)]
orders = Table("Orders", order_cols, csv_query(D + "orders.csv", order_cols, [
    ("Status", 'Table.AddColumn({prev}, "delivery_status", each if [is_late] = 1 then "Late" else "On time", type text)'),
    ("Outcome", 'Table.AddColumn({prev}, "review_outcome", each if [is_bad_review] = 1 then "Bad review (1-2)" else "Not bad (3-5)", type text)')]))

held_cols = [c("order_id", hidden=True), c("order_ref"), c("risk_score", "double", fmt="0.000"), c("risk_band"),
             c("is_bad_review", "int64"), c("risk_decile", "int64", hidden=True), c("observed_outcome", derived=True),
             c("decile", derived=True, sort="risk_decile")]
held = Table("HeldOut", held_cols, csv_query(D + "held_out_scores.csv", held_cols, [
    ("Outcome", 'Table.AddColumn({prev}, "observed_outcome", each if [is_bad_review] = 1 then "Bad review" else "Not bad", type text)'),
    ("Decile", 'Table.AddColumn({prev}, "decile", each "D" & Text.From([risk_decile]), type text)')]))
metrics_cols = [c("evaluation"), c("metric"), c("value", "double", fmt="0.0000")]
metrics = Table("ModelMetrics", metrics_cols, csv_query(D + "model_metrics.csv", metrics_cols))
sim_cols = [c("run", "int64"), c("control_bad_rate", "double"), c("treatment_bad_rate", "double"),
            c("difference", "double"), c("p_value", "double"), c("significant", "int64"), c("difference_bin", "double", fmt="+0.00;-0.00;0.00")]
sim = Table("Simulation", sim_cols, csv_query(D + "simulation_runs.csv", sim_cols))
design_cols = [c("parameter"), c("value", "double", fmt="#,0.####")]
design = Table("ExperimentDesign", design_cols, csv_query(D + "experiment_design.csv", design_cols))

dim_state = Table("DimState", [c("customer_state")], f'''let
    Source = Csv.Document(File.Contents(ProjectRoot & "{D}orders.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    States = Table.Distinct(Table.SelectColumns(Promoted, {{"customer_state"}})),
    Typed = Table.TransformColumnTypes(States, {{{{"customer_state", type text}}}})
in
    Typed''')
dim_month = Table("DimMonth", [c("purchase_month", "dateTime", fmt="mmm yyyy"), c("year", "int64")], f'''let
    Source = Csv.Document(File.Contents(ProjectRoot & "{D}orders.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Months = Table.Distinct(Table.SelectColumns(Promoted, {{"purchase_month"}})),
    Typed = Table.TransformColumnTypes(Months, {{{{"purchase_month", type date}}}}, "en-US"),
    Year = Table.AddColumn(Typed, "year", each Date.Year([purchase_month]), Int64.Type)
in
    Year''')
relationships = [("Orders.customer_state", "DimState.customer_state"), ("Orders.purchase_month", "DimMonth.purchase_month")]

k = measure_table("KPI")
SAFE = '"Availability-safe (corrected)"'
(k.measure("Eligible Orders", "COUNTROWS ( Orders )", "#,0", "1 Delivery", "Delivered, reviewed orders with item records.")
  .measure("SLA Breaches", "CALCULATE ( COUNTROWS ( Orders ), Orders[is_late] = 1 )", "#,0", "1 Delivery",
           "Orders delivered after the estimated delivery date.")
  .measure("Late Delivery Rate", "DIVIDE ( [SLA Breaches] + 0, [Eligible Orders] )", "0.00%", "1 Delivery")
  .measure("On-time Delivery Rate", "DIVIDE ( [Eligible Orders] - [SLA Breaches] + 0, [Eligible Orders] )", "0.00%", "1 Delivery")
  .measure("Average Days vs ETA", "AVERAGE ( Orders[delivery_delay_days] )", "0.0", "1 Delivery",
           "Mean of delivered minus estimated date, in days; negative means early.")
  .measure("Late Rate (months 100+ orders)", "IF ( [Eligible Orders] >= 100, [Late Delivery Rate] )", "0.0%", "1 Delivery",
           "Hides months with fewer than 100 orders (Sep-Dec 2016 and the last partial month).")
  .measure("Late Rate (states 500+ orders)", "IF ( [Eligible Orders] >= 500, [Late Delivery Rate] )", "0.0%", "1 Delivery")
  .measure("SLA Breaches Top 10 States", """VAR r = RANKX ( ALLSELECTED ( DimState[customer_state] ), [SLA Breaches], , DESC, DENSE )
RETURN IF ( r <= 10, [SLA Breaches] )""", "#,0", "1 Delivery")
  .measure("Bad Reviews", "SUM ( Orders[is_bad_review] )", "#,0", "2 Review risk", "Review score 1 or 2.")
  .measure("Bad Review Rate", "DIVIDE ( [Bad Reviews], [Eligible Orders] )", "0.0%", "2 Review risk")
  .measure("Late Bad Review Rate", "CALCULATE ( [Bad Review Rate], Orders[is_late] = 1 )", "0.0%", "2 Review risk")
  .measure("On-time Bad Review Rate", "CALCULATE ( [Bad Review Rate], Orders[is_late] = 0 )", "0.0%", "2 Review risk")
  .measure("Late vs On-time Rate Ratio", "DIVIDE ( [Late Bad Review Rate], [On-time Bad Review Rate] )", "0.00", "2 Review risk",
           "Late bad-review rate divided by on-time bad-review rate (5.86 for the full cohort).")
  .measure("Late vs On-time Relative Increase", "[Late vs On-time Rate Ratio] - 1", "0.0%", "2 Review risk",
           "Rate ratio minus one (486% for the full cohort); not the same number as the ratio.")
  .measure("Rate Ratio Label", """VAR r = [Late vs On-time Rate Ratio]
RETURN IF ( NOT ISBLANK ( r ), FORMAT ( r, "0.00" ) & "x rate ratio" )""", None, "2 Review risk")
  .measure("Relative Increase Label", """VAR r = [Late vs On-time Relative Increase]
RETURN IF ( NOT ISBLANK ( r ), "+" & FORMAT ( r * 100, "0" ) & "% relative increase" )""", None, "2 Review risk")
  .measure("Average Review Score", "AVERAGE ( Orders[review_score] )", "0.00", "2 Review risk")
  .measure("Bad Review Rate (500+ orders)", """VAR r = RANKX ( ALLSELECTED ( Orders[category] ), [Eligible Orders], , DESC, DENSE )
RETURN IF ( [Eligible Orders] >= 500 && r <= 15, [Bad Review Rate] )""", "0.0%", "2 Review risk",
           "Bad-review rate for the 15 largest categories with at least 500 orders.")
  .measure("Held-out Orders", "COUNTROWS ( HeldOut )", "#,0", "3 Early warning",
           "Chronological held-out cohort scored at the ETA+1 checkpoint (retrospective).")
  .measure("Held-out Bad Review Rate", "DIVIDE ( SUM ( HeldOut[is_bad_review] ), [Held-out Orders] )", "0.0%", "3 Early warning")
  .measure("Top Decile Orders", "CALCULATE ( [Held-out Orders], HeldOut[risk_decile] = 10 )", "#,0", "3 Early warning")
  .measure("Top Decile Bad Review Rate", "CALCULATE ( [Held-out Bad Review Rate], HeldOut[risk_decile] = 10 )", "0.0%", "3 Early warning")
  .measure("Top Decile Lift", "DIVIDE ( [Top Decile Bad Review Rate], CALCULATE ( [Held-out Bad Review Rate], ALL ( HeldOut ) ) )", "0.00", "3 Early warning")
  .measure("Model ROC-AUC", f"CALCULATE ( MAX ( ModelMetrics[value] ), ModelMetrics[metric] = \"ROC-AUC\", ModelMetrics[evaluation] = {SAFE} )", "0.0000", "3 Early warning",
           "Availability-safe evaluation on the held-out cohort, from verification.json.")
  .measure("Metric Value", "MAX ( ModelMetrics[value] )", "#,0.####", "3 Early warning")
  .measure("Risk Score", "MAX ( HeldOut[risk_score] )", "0.000", "3 Early warning")
  .measure("Top 15 Risk Score", """VAR r = RANKX ( ALL ( HeldOut[order_ref] ), [Risk Score], , DESC, DENSE )
RETURN IF ( r <= 15, [Risk Score] )""", "0.000", "3 Early warning")
  .measure("Experiment Sample Size", 'CALCULATE ( MAX ( ExperimentDesign[value] ), ExperimentDesign[parameter] = "Total sample" )', "#,0", "4 Experiment")
  .measure("Orders per Arm", 'CALCULATE ( MAX ( ExperimentDesign[value] ), ExperimentDesign[parameter] = "Orders per arm" )', "#,0", "4 Experiment")
  .measure("Planning Power", 'CALCULATE ( MAX ( ExperimentDesign[value] ), ExperimentDesign[parameter] = "Planning power" )', "0%", "4 Experiment")
  .measure("Simulation Runs", "COUNTROWS ( Simulation )", "#,0", "4 Experiment")
  .measure("Simulated Power", "AVERAGE ( Simulation[significant] )", "0.00%", "4 Experiment",
           "Share of the 10,000 seeded simulated experiments with p < 0.05; recomputed from the runs.")
  .measure("Mean Simulated Difference", "AVERAGE ( Simulation[difference] )", "+0.0%;-0.0%", "4 Experiment"))

tables = [k, orders, held, metrics, sim, design, dim_state, dim_month]
K = lambda m, d=None: mea("KPI", m, d)  # noqa: E731
FOOT = 10
SUB = "Olist public data (CC BY-NC-SA 4.0)  |  95,832 delivered, reviewed orders  |  Late = delivered after the estimated date"


def slicers(page):
    for i, (t, cl, disp) in enumerate([("DimState", "customer_state", "Customer state"), ("Orders", "category", "Product category"),
                                        ("DimMonth", "year", "Purchase year"), ("Orders", "seller_state", "Seller state")]):
        page.slicer(16 + i * 262, 86, 250, 58, col(t, cl, disp))


p1 = Page("delivery", "Delivery Performance")
p1.header("Delivery Performance", SUB)
slicers(p1)
for i, (m, t) in enumerate([("Eligible Orders", "Eligible orders"), ("Late Delivery Rate", "Late-delivery rate"),
                            ("On-time Delivery Rate", "On-time delivery rate"), ("SLA Breaches", "SLA breaches (late orders)"),
                            ("Average Days vs ETA", "Average days vs ETA (negative = early)")]):
    p1.card(16 + i * 316, 154, 304, 92, K(m), t)
p1.chart("clusteredColumnChart", 16, 258, 620, 330, "Delivery delay distribution (orders by days vs ETA)",
         col("Orders", "delay_bucket", "Delay vs ETA"), [K("Eligible Orders", "Orders")], [BLUE],
         sort=(col("Orders", "delay_bucket")["field"], "Ascending"))
p1.chart("lineChart", 648, 258, 936, 330, "Late-delivery rate by purchase month (months with 100+ orders)",
         col("DimMonth", "purchase_month", "Purchase month"), [K("Late Rate (months 100+ orders)", "Late-delivery rate")], [ORANGE], labels=False)
p1.chart("clusteredBarChart", 16, 600, 780, 300, "Geographic exposure: late-delivery rate by customer state (500+ orders)",
         col("DimState", "customer_state", "State"), [K("Late Rate (states 500+ orders)", "Late rate")], [RED],
         sort=(K("Late Rate (states 500+ orders)")["field"], "Descending"))
p1.chart("clusteredBarChart", 808, 600, 776, 300, "SLA breaches by customer state (top 10 by volume)",
         col("DimState", "customer_state", "State"), [K("SLA Breaches Top 10 States", "SLA breaches")], [NAVY],
         sort=(K("SLA Breaches Top 10 States")["field"], "Descending"))
p1.textbox(16, 908, 1568, 44, [("Descriptive delivery measures for delivered orders only. Purchase-year and state slicers apply to every visual on this page.", FOOT, GREY, False)], background=False)

p2 = Page("review_risk", "Customer Experience & Review Risk")
p2.header("Customer Experience & Review Risk", SUB + "  |  Bad review = score 1-2")
slicers(p2)
for i, (m, t, size) in enumerate([("Late Bad Review Rate", "Bad-review rate: late deliveries", 22),
                                  ("On-time Bad Review Rate", "Bad-review rate: on-time deliveries", 22),
                                  ("Rate Ratio Label", "Late vs on-time rate ratio", 16),
                                  ("Relative Increase Label", "Relative increase (ratio minus 1)", 16),
                                  ("Average Review Score", "Average review score (1-5)", 22)]):
    p2.card(16 + i * 316, 154, 304, 92, K(m), t, size=size)
p2.chart("clusteredColumnChart", 16, 258, 620, 330, "Delivery delay vs satisfaction: bad-review rate by days vs ETA",
         col("Orders", "delay_bucket", "Delay vs ETA"), [K("Bad Review Rate", "Bad-review rate")], [RED],
         sort=(col("Orders", "delay_bucket")["field"], "Ascending"))
p2.chart("clusteredColumnChart", 648, 258, 440, 330, "Review rating distribution (orders)",
         col("Orders", "review_score", "Review score"), [K("Eligible Orders", "Orders")], [AQUA])
p2.chart("clusteredColumnChart", 1100, 258, 484, 330, "Bad-review rate: late vs on time",
         col("Orders", "delivery_status", "Delivery"), [K("Bad Review Rate", "Bad-review rate")], [ORANGE])
p2.chart("clusteredBarChart", 16, 600, 780, 300, "Bad-review rate by product category (15 largest, 500+ orders)",
         col("Orders", "category", "Category"), [K("Bad Review Rate (500+ orders)", "Bad-review rate")], [NAVY],
         sort=(K("Bad Review Rate (500+ orders)")["field"], "Descending"))
p2.table(808, 600, 776, 300, "Geographic segmentation: review risk by customer state",
         [col("DimState", "customer_state", "State"), K("Eligible Orders", "Orders"), K("Late Delivery Rate", "Late rate"),
          K("Late Bad Review Rate", "Bad rate, late"), K("On-time Bad Review Rate", "Bad rate, on time"),
          K("Late vs On-time Rate Ratio", "Rate ratio")], sort=(K("Eligible Orders")["field"], "Descending"))
p2.textbox(16, 908, 1568, 44, [("Statistical associations, not causal effects: late orders differ from on-time orders in route, category and season. The rate ratio (5.86x) and relative increase (+486%) describe the same gap in two ways.", FOOT, GREY, False)], background=False)

p3 = Page("risk_experiment", "Operational Risk & Experimentation")
p3.header("Operational Risk & Experimentation",
          "Retrospective ETA+1 early-warning model (held-out, availability-safe)  |  Proposed outreach experiment: design and seeded simulation only, not deployed")
for i, (m, t) in enumerate([("Model ROC-AUC", "ROC-AUC (held-out)"), ("Top Decile Bad Review Rate", "Top-decile bad rate"),
                            ("Held-out Bad Review Rate", "Overall bad rate"), ("Top Decile Lift", "Top-decile lift (x)"),
                            ("Experiment Sample Size", "Experiment sample"), ("Planning Power", "Planning power"),
                            ("Simulated Power", "Simulated power"), ("Simulation Runs", "Monte Carlo runs")]):
    p3.card(16 + i * 197, 86, 189, 92, K(m), t, size=18, color=NAVY if i < 4 else BLUE)
p3.chart("clusteredColumnChart", 16, 190, 520, 340, "Risk-decile segmentation: bad-review rate (held-out cohort)",
         col("HeldOut", "decile", "Risk decile (D10 = highest)"), [K("Held-out Bad Review Rate", "Bad-review rate")], [RED])
p3.table(548, 190, 500, 340, "Model performance by evaluation",
         [col("ModelMetrics", "evaluation", "Evaluation"), col("ModelMetrics", "metric", "Metric"), K("Metric Value", "Value")])
p3.table(1060, 190, 524, 340, "High-risk order prioritisation: top 15 held-out scores",
         [col("HeldOut", "order_ref", "Order ref"), K("Top 15 Risk Score", "Risk score"), col("HeldOut", "risk_band", "Band"),
          col("HeldOut", "observed_outcome", "Observed outcome")], sort=(K("Top 15 Risk Score")["field"], "Descending"))
p3.chart("clusteredColumnChart", 16, 542, 780, 358, "Simulated outcomes: treatment minus control bad-review rate (10,000 runs)",
         col("Simulation", "difference_bin", "Difference (2-point bins)"), [K("Simulation Runs", "Runs")], [BLUE], labels=False)
p3.table(808, 542, 776, 210, "Proposed outreach experiment design",
         [col("ExperimentDesign", "parameter", "Parameter"), col("ExperimentDesign", "value", "Value")])
p3.textbox(808, 760, 776, 140, [
    ("How to read this page", 11, NAVY, True),
    ("Model results are retrospective: scores were computed after the fact for a chronological held-out cohort, using only information available at the ETA+1 checkpoint. No model or outreach programme has been deployed.", 10, "#37445a", False),
    ("The experiment is a proposal. 262 orders per arm give 80% planning power for 75.0% vs 63.75%; 77.74% of 10,000 seeded simulations reached p < 0.05 (Yates-corrected chi-square).", 10, "#37445a", False)])
p3.textbox(16, 908, 1568, 44, [("Risk deciles are test-set rank groups for description, not calibrated production thresholds. Simulated outcomes come from assumed rates, not observed results.", FOOT, GREY, False)], background=False)

write_project(Path(args.out), NAME, "EcommerceDeliveryCXRisk", tables, relationships, [p1, p2, p3], args.root)
print(f"{sum(len(t.measures) for t in tables)} measures, {sum(len(p.visuals) for p in (p1, p2, p3))} visuals -> {args.out}")
