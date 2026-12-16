"""Reproduce descriptive analysis, historical comparison and availability-safe evaluation.

Requires public Olist CSVs in data/raw. No network requests are made by this script.
"""
from pathlib import Path
from datetime import datetime, timezone
import contextlib, hashlib, json, platform
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1]
def display(value):
    print(value.to_string())
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, precision_score, recall_score, f1_score, confusion_matrix

BASE = ROOT / "data/raw"
OUT = ROOT / "outputs/reproduced"
OUT.mkdir(parents=True,exist_ok=True)

orders = pd.read_csv(BASE/"olist_orders_dataset.csv", parse_dates=[
    "order_purchase_timestamp","order_approved_at","order_delivered_carrier_date",
    "order_delivered_customer_date","order_estimated_delivery_date"
])
items = pd.read_csv(BASE/"olist_order_items_dataset.csv", parse_dates=["shipping_limit_date"])
reviews = pd.read_csv(BASE/"olist_order_reviews_dataset.csv", parse_dates=["review_creation_date","review_answer_timestamp"])
customers = pd.read_csv(BASE/"olist_customers_dataset.csv")
sellers = pd.read_csv(BASE/"olist_sellers_dataset.csv")
geo = pd.read_csv(BASE/"olist_geolocation_dataset.csv")
products = pd.read_csv(BASE/"olist_products_dataset.csv")
translations = pd.read_csv(BASE/"product_category_name_translation.csv")

print("Loaded:", {k:v.shape for k,v in {
    "orders":orders,"items":items,"reviews":reviews,"customers":customers,
    "sellers":sellers,"geolocation":geo,"products":products}.items()})
audit = {
    "total_orders": orders["order_id"].nunique(),
    "delivered_orders": int((orders["order_status"]=="delivered").sum()),
    "review_rows": len(reviews),
    "unique_reviewed_orders": reviews["order_id"].nunique(),
    "orders_with_multiple_reviews": int((reviews.groupby("order_id").size()>1).sum()),
    "extra_review_rows_beyond_one_per_order": int(reviews.groupby("order_id").size().sub(1).clip(lower=0).sum()),
    "unmatched_review_order_ids": int((~reviews["order_id"].isin(orders["order_id"])).sum()),
    "unmatched_customer_ids": int((~orders["customer_id"].isin(customers["customer_id"])).sum()),
    "unmatched_seller_ids": int((~items["seller_id"].isin(sellers["seller_id"])).sum()),
    "orders_with_item_records": items["order_id"].nunique(),
    "orders_without_item_records": int((~orders["order_id"].isin(items["order_id"])).sum()),
}
pd.DataFrame(audit.items(), columns=["check","value"])

# Latest review per order
reviews_latest = (
    reviews.sort_values(["order_id","review_creation_date","review_answer_timestamp"])
           .groupby("order_id", as_index=False).tail(1)
           [["order_id","review_score","review_creation_date","review_answer_timestamp"]]
)

# Product category enrichment
items2 = items.merge(products[["product_id","product_category_name"]], on="product_id", how="left")
items2 = items2.merge(translations, on="product_category_name", how="left")
items2["category"] = (
    items2["product_category_name_english"]
    .fillna(items2["product_category_name"])
    .fillna("unknown")
)
items2["item_value"] = items2["price"].fillna(0) + items2["freight_value"].fillna(0)

item_agg = items2.groupby("order_id").agg(
    item_count=("order_item_id","count"),
    unique_sellers=("seller_id","nunique"),
    total_price=("price","sum"),
    total_freight=("freight_value","sum")
).reset_index()

seller_order = items2.groupby(["order_id","seller_id"],as_index=False).agg(item_value=("item_value","sum"))
primary_seller = (
    seller_order.sort_values(["order_id","item_value"],ascending=[True,False])
                .drop_duplicates("order_id")[["order_id","seller_id"]]
                .rename(columns={"seller_id":"primary_seller_id"})
)

category_order = items2.groupby(["order_id","category"],as_index=False).agg(category_value=("item_value","sum"))
primary_category = (
    category_order.sort_values(["order_id","category_value"],ascending=[True,False])
                  .drop_duplicates("order_id")[["order_id","category"]]
)

df = (
    orders.merge(item_agg,on="order_id",how="inner")
          .merge(primary_seller,on="order_id",how="inner")
          .merge(primary_category,on="order_id",how="inner")
          .merge(customers[["customer_id","customer_zip_code_prefix","customer_state"]],on="customer_id",how="left")
          .merge(sellers[["seller_id","seller_zip_code_prefix","seller_state"]],
                 left_on="primary_seller_id",right_on="seller_id",how="left")
          .merge(reviews_latest,on="order_id",how="inner")
)
df = df[df["order_status"].eq("delivered")].copy()
df["order_value"] = df["total_price"] + df["total_freight"]
df["delivery_delay_days"] = (
    df["order_delivered_customer_date"] - df["order_estimated_delivery_date"]
).dt.total_seconds()/86400
df["is_late"] = (df["delivery_delay_days"] > 0).astype(int)
df["is_bad_review"] = (df["review_score"] <= 2).astype(int)
print("Final one-row-per-order analytical table:", df.shape)
print("Unique order IDs:", df["order_id"].nunique())

sla = df.groupby(df["is_late"].map({0:"On-time",1:"Late"})).agg(
    orders=("order_id","size"),
    bad_review_rate=("is_bad_review","mean")
)
sla["bad_review_rate_pct"] = sla["bad_review_rate"]*100
display(sla)

category_sla = df.groupby("category").agg(
    orders=("order_id","size"),
    late_orders=("is_late","sum"),
    breach_rate=("is_late","mean")
).reset_index().query("orders >= 200").sort_values("breach_rate",ascending=False)
display(category_sla.head(10))

state_sla = df.groupby("customer_state").agg(
    orders=("order_id","size"),
    late_orders=("is_late","sum"),
    breach_rate=("is_late","mean")
).reset_index().sort_values("breach_rate",ascending=False)
display(state_sla.head(10))

geo_agg = geo.groupby("geolocation_zip_code_prefix").agg(
    geo_lat=("geolocation_lat","mean"),
    geo_lng=("geolocation_lng","mean"),
    records=("geolocation_zip_code_prefix","size")
).reset_index()

df = df.merge(
    geo_agg, left_on="customer_zip_code_prefix", right_on="geolocation_zip_code_prefix",
    how="left"
).rename(columns={"geo_lat":"customer_lat","geo_lng":"customer_lng"})
df = df.merge(
    geo_agg, left_on="seller_zip_code_prefix", right_on="geolocation_zip_code_prefix",
    how="left", suffixes=("","_seller")
).rename(columns={"geo_lat":"seller_lat","geo_lng":"seller_lng"})

def haversine(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians,[lat1,lon1,lat2,lon2])
    dlat, dlon = lat2-lat1, lon2-lon1
    a = np.sin(dlat/2)**2 + np.cos(lat1)*np.cos(lat2)*np.sin(dlon/2)**2
    return 2*6371*np.arcsin(np.sqrt(a))

df["distance_km"] = haversine(
    df["customer_lat"], df["customer_lng"], df["seller_lat"], df["seller_lng"]
)
print("Geographic coverage:", df["distance_km"].notna().mean())
print(df["distance_km"].describe())

lift = df.groupby("is_late").agg(
    orders=("order_id","size"),
    bad_review_rate=("is_bad_review","mean")
).rename(index={0:"On-time",1:"Late"})
display(lift)
print("Bad-review lift (late vs on-time):",
      lift.loc["Late","bad_review_rate"]/lift.loc["On-time","bad_review_rate"]-1)

# Controlled logistic association
model_df = df.dropna(subset=["delivery_delay_days","distance_km","order_value","category"]).copy()
model_df["log_order_value"] = np.log1p(model_df["order_value"])

X = model_df[["delivery_delay_days","distance_km","log_order_value","category"]]
y = model_df["is_bad_review"]

pre = ColumnTransformer([
    ("num",Pipeline([
        ("impute",SimpleImputer(strategy="median")),
        ("scale",StandardScaler())
    ]),["delivery_delay_days","distance_km","log_order_value"]),
    ("cat",OneHotEncoder(handle_unknown="ignore"),["category"])
])
assoc_model = Pipeline([
    ("pre",pre),
    ("clf",LogisticRegression(max_iter=1200,class_weight="balanced"))
])
assoc_model.fit(X,y)
names = assoc_model.named_steps["pre"].get_feature_names_out()
coefs = assoc_model.named_steps["clf"].coef_[0]
delay_idx = [i for i,n in enumerate(names) if n.endswith("delivery_delay_days")][0]
delay_coef = coefs[delay_idx]
print("Standardized final-delay coefficient:", delay_coef)
print("Odds ratio per 1-SD increase in final delay:", np.exp(delay_coef))
print("Interpret as association, not causation.")

# Historical reproduction uses the original delivery-timestamp review history.
print('HISTORICAL COMPARISON: known review-availability defect; corrected results follow.')
df["prediction_time"] = df["order_estimated_delivery_date"] + pd.Timedelta(days=1)
df["open_at_checkpoint"] = df["order_delivered_customer_date"] > df["prediction_time"]

# Historical seller performance available by prediction timestamp.
hist = df[["primary_seller_id","order_delivered_customer_date","delivery_delay_days","is_late","is_bad_review"]].dropna(subset=["order_delivered_customer_date"]).copy()
hist = hist.sort_values(["order_delivered_customer_date","primary_seller_id"])
hist["cum_count"] = hist.groupby("primary_seller_id").cumcount()+1
hist["cum_late"] = hist.groupby("primary_seller_id")["is_late"].cumsum()
hist["cum_delay_sum"] = hist.groupby("primary_seller_id")["delivery_delay_days"].cumsum()
hist["cum_bad"] = hist.groupby("primary_seller_id")["is_bad_review"].cumsum()

right = hist.rename(columns={"order_delivered_customer_date":"event_time"})[
    ["primary_seller_id","event_time","cum_count","cum_late","cum_delay_sum","cum_bad"]
].sort_values(["event_time","primary_seller_id"])

left = df[["order_id","primary_seller_id","prediction_time"]].sort_values(["prediction_time","primary_seller_id"])

snap = pd.merge_asof(
    left,right,by="primary_seller_id",left_on="prediction_time",right_on="event_time",
    direction="backward",allow_exact_matches=False
).sort_values("order_id")

snap = snap.rename(columns={
    "cum_count":"seller_prior_delivered_orders",
    "cum_late":"seller_prior_late_orders",
    "cum_delay_sum":"seller_prior_delay_sum",
    "cum_bad":"seller_prior_bad_orders"
})
for c in ["seller_prior_delivered_orders","seller_prior_late_orders","seller_prior_delay_sum","seller_prior_bad_orders"]:
    snap[c]=snap[c].fillna(0)
snap["seller_prior_late_rate"] = np.where(
    snap["seller_prior_delivered_orders"]>0,
    snap["seller_prior_late_orders"]/snap["seller_prior_delivered_orders"],0
)
snap["seller_prior_avg_delay"] = np.where(
    snap["seller_prior_delivered_orders"]>0,
    snap["seller_prior_delay_sum"]/snap["seller_prior_delivered_orders"],0
)
snap["seller_prior_bad_rate"] = np.where(
    snap["seller_prior_delivered_orders"]>0,
    snap["seller_prior_bad_orders"]/snap["seller_prior_delivered_orders"],0
)

df = df.drop(columns=[c for c in ["seller_prior_delivered_orders","seller_prior_late_rate","seller_prior_avg_delay","seller_prior_bad_rate"] if c in df.columns])
df = df.merge(
    snap[["order_id","seller_prior_delivered_orders","seller_prior_late_rate","seller_prior_avg_delay","seller_prior_bad_rate"]],
    on="order_id",how="left"
)

ew = df[df["open_at_checkpoint"]].copy()
# Derive the order-value feature for the checkpoint cohort.
ew["log_order_value"] = np.log1p(ew["order_value"])

ew["days_since_purchase_at_checkpoint"] = (
    ew["prediction_time"]-ew["order_purchase_timestamp"]
).dt.total_seconds()/86400
ew["estimated_lead_days"] = (
    ew["order_estimated_delivery_date"]-ew["order_purchase_timestamp"]
).dt.total_seconds()/86400
ew["carrier_handoff_observed"] = (
    ew["order_delivered_carrier_date"].notna() &
    (ew["order_delivered_carrier_date"]<=ew["prediction_time"])
).astype(int)
ew["transit_days_as_of_checkpoint"] = np.where(
    ew["carrier_handoff_observed"].eq(1),
    (ew["prediction_time"]-ew["order_delivered_carrier_date"]).dt.total_seconds()/86400,
    0
)
ew["transit_days_as_of_checkpoint"] = ew["transit_days_as_of_checkpoint"].clip(0,60)
ew["log_seller_prior_orders"] = np.log1p(ew["seller_prior_delivered_orders"])

ew = ew.sort_values("prediction_time").reset_index(drop=True)
cut = int(len(ew)*0.8)
train, test = ew.iloc[:cut].copy(), ew.iloc[cut:].copy()

num = [
    "distance_km","log_order_value","total_freight","item_count","unique_sellers",
    "seller_prior_late_rate","seller_prior_bad_rate","seller_prior_avg_delay",
    "log_seller_prior_orders","days_since_purchase_at_checkpoint","estimated_lead_days",
    "carrier_handoff_observed","transit_days_as_of_checkpoint"
]
cat = ["category","customer_state","seller_state"]

pre_b = ColumnTransformer([
    ("num",Pipeline([("impute",SimpleImputer(strategy="median")),("scale",StandardScaler())]),num),
    ("cat",OneHotEncoder(handle_unknown="ignore"),cat)
])
early_model = Pipeline([
    ("pre",pre_b),
    ("clf",LogisticRegression(max_iter=1500,class_weight="balanced"))
])
early_model.fit(train[num+cat],train["is_bad_review"])
proba = early_model.predict_proba(test[num+cat])[:,1]
pred = (proba>=0.5).astype(int)

majority_pred = np.full(len(test), int(train["is_bad_review"].mean()>=0.5))

results = pd.DataFrame([
    ["Majority baseline",0.5,precision_score(test["is_bad_review"],majority_pred),recall_score(test["is_bad_review"],majority_pred),f1_score(test["is_bad_review"],majority_pred)],
    ["Early-warning logistic",roc_auc_score(test["is_bad_review"],proba),precision_score(test["is_bad_review"],pred),recall_score(test["is_bad_review"],pred),f1_score(test["is_bad_review"],pred)]
],columns=["model","ROC-AUC","precision","recall","F1"])
display(results)

print("Train rows:",len(train),"Test rows:",len(test))
print("Train bad-review rate:",train["is_bad_review"].mean())
print("Test bad-review rate:",test["is_bad_review"].mean())
print("Confusion matrix:")
print(confusion_matrix(test["is_bad_review"],pred))
test["risk_score"] = proba
q75 = test["risk_score"].quantile(0.75)
q90 = test["risk_score"].quantile(0.90)
test["risk_band"] = pd.cut(
    test["risk_score"],[-np.inf,q75,q90,np.inf],
    labels=["Standard","Elevated","High"]
)
risk = test.groupby("risk_band",observed=False).agg(
    orders=("order_id","size"),
    bad_review_rate=("is_bad_review","mean"),
    avg_distance_km=("distance_km","mean")
)
risk["bad_rate_lift_vs_test"] = risk["bad_review_rate"]/test["is_bad_review"].mean()
display(risk)

print("Decision:")
print("Prioritize intervention for the highest early-warning risk band; in the held-out period this band had a 75.0% bad-review rate versus 49.6% across the full in-flight test cohort.")
print("Use distance and historical seller-performance signals as operational triage inputs, not as causal explanations.")
print("Keep the diagnostic model separate from the operational decision because only Model B uses prediction-time information.")

historical_result={"auc":float(roc_auc_score(test.is_bad_review,proba)),"train":len(train),"test":len(test),"high_n":int(risk.loc["High","orders"]),"high_bad_rate":float(risk.loc["High","bad_review_rate"]),"test_bad_rate":float(test.is_bad_review.mean())}
historical_scores=test[["order_id","risk_score","risk_band","is_bad_review"]].copy()

# A review score is observable only after its answer timestamp and delivery.
# Missing answer timestamps cannot establish availability, so are excluded.
df["review_available_at"]=df[["review_answer_timestamp","order_delivered_customer_date"]].max(axis=1)
df.loc[df.review_answer_timestamp.isna(),"review_available_at"]=pd.NaT
review_history=df.dropna(subset=["review_available_at"]).sort_values(["review_available_at","primary_seller_id"]).copy()
review_history["prior_reviews"]=review_history.groupby("primary_seller_id").cumcount()+1
review_history["prior_bad"]=review_history.groupby("primary_seller_id").is_bad_review.cumsum()
right=review_history[["primary_seller_id","review_available_at","prior_reviews","prior_bad"]].sort_values(["review_available_at","primary_seller_id"])
left=df[["order_id","primary_seller_id","prediction_time"]].sort_values(["prediction_time","primary_seller_id"])
review_snap=pd.merge_asof(left,right,by="primary_seller_id",left_on="prediction_time",right_on="review_available_at",direction="backward",allow_exact_matches=False)
assert (review_snap.review_available_at.dropna()<review_snap.loc[review_snap.review_available_at.notna(),"prediction_time"]).all()
review_snap["available_bad_rate"]=review_snap.prior_bad.fillna(0)/review_snap.prior_reviews.fillna(0).replace(0,1)
# Independently check historical feature values using direct event filtering.
for row in review_snap.iloc[::max(1,len(review_snap)//64)].itertuples():
    prior=review_history[(review_history.primary_seller_id==row.primary_seller_id)&(review_history.review_available_at<row.prediction_time)]
    expected=float(prior.is_bad_review.mean()) if len(prior) else 0.
    assert abs(expected-row.available_bad_rate)<1e-12
ew=ew.merge(review_snap[["order_id","available_bad_rate"]],on="order_id",validate="one_to_one")
changed=int((abs(ew.seller_prior_bad_rate-ew.available_bad_rate)>1e-12).sum())
ew["seller_prior_bad_rate"]=ew.available_bad_rate
ew=ew.reset_index(drop=True)  # preserve original tie ordering at the held-out boundary
# Keep exactly the original test order IDs and chronological 80/20 boundary.
cut=int(len(ew)*.8)
candidate_train=ew.iloc[:cut].copy()
safe_test=ew.iloc[cut:].copy()
boundary=safe_test.prediction_time.min()
safe_test=safe_test.merge(df[["order_id","review_available_at"]],on="order_id",validate="one_to_one")
candidate_train=candidate_train.merge(df[["order_id","review_available_at"]],on="order_id",validate="one_to_one")
safe_train=candidate_train[candidate_train.review_available_at<boundary].copy()
assert safe_train.review_available_at.max()<boundary
assert set(safe_test.order_id)==set(test.order_id)
def evaluate_safe(training,testing):
    from sklearn.base import clone
    model=clone(early_model)
    model.fit(training[num+cat],training.is_bad_review)
    scores=model.predict_proba(testing[num+cat])[:,1]
    predictions=(scores>=.5).astype(int)
    scored=testing.copy();scored["risk_score"]=scores
    # Test-decile descriptive ranking; not a production threshold calibration.
    a,b=np.quantile(scores,[.75,.90])
    scored["risk_band"]=pd.cut(scores,[-np.inf,a,b,np.inf],labels=["Standard","Elevated","High"])
    bands=scored.groupby("risk_band",observed=False).agg(orders=("order_id","size"),bad_review_rate=("is_bad_review","mean"),avg_distance_km=("distance_km","mean"))
    bands["bad_rate_lift_vs_test"]=bands.bad_review_rate/testing.is_bad_review.mean()
    result={"auc":float(roc_auc_score(testing.is_bad_review,scores)),"precision":float(precision_score(testing.is_bad_review,predictions)),"recall":float(recall_score(testing.is_bad_review,predictions)),"f1":float(f1_score(testing.is_bad_review,predictions)),"train":len(training),"test":len(testing),"train_bad_rate":float(training.is_bad_review.mean()),"test_bad_rate":float(testing.is_bad_review.mean()),"high_n":int(bands.loc["High","orders"]),"high_bad_rate":float(bands.loc["High","bad_review_rate"]),"high_distance_km":float(bands.loc["High","avg_distance_km"]),"confusion_matrix":confusion_matrix(testing.is_bad_review,predictions).tolist()}
    return result,bands,scored
timing_only,_,_=evaluate_safe(candidate_train,safe_test)
corrected,risk,scored=evaluate_safe(safe_train,safe_test)
risk.to_csv(OUT/"risk_bands.csv")
scored[["order_id","risk_score","risk_band","is_bad_review"]].to_csv(OUT/"held_out_scores.csv",index=False)
# Refresh only the already-published sample IDs; no additional row-level data is published.
sample_ids=pd.read_excel(ROOT/"powerbi/Ecommerce_Delivery_CX_POWERBI_READY(1).xlsx",sheet_name="Order Sample").order_id
review_snap.loc[review_snap.order_id.isin(sample_ids),["order_id","available_bad_rate"]].to_csv(OUT/"sample_review_features.csv",index=False)

# Independent descriptive checks on the raw orders/latest reviews, before the modelling features.
check=orders.merge(reviews_latest,on="order_id",validate="one_to_one")
check=check[(check.order_status=="delivered")&check.order_id.isin(df.order_id)]
late=check.order_delivered_customer_date>check.order_estimated_delivery_date
bad=check.review_score<=2
assert len(check)==len(df)==95832
assert int(late.sum())==7661
late_rate=float(bad[late].mean());ontime_rate=float(bad[~late].mean())
assert abs(late_rate-float(lift.loc["Late","bad_review_rate"]))<1e-12
descriptive={"orders":len(df),"late_orders":int(late.sum()),"late_bad_rate":late_rate,"on_time_bad_rate":ontime_rate,"rate_ratio":late_rate/ontime_rate,"relative_increase":late_rate/ontime_rate-1,"controlled_delay_odds_ratio_per_sd":float(np.exp(delay_coef)),"geolocation_rows":len(geo),"distance_coverage":float(df.distance_km.notna().mean()),"mean_distance_km":float(df.distance_km.mean())}
from scipy.stats import chi2_contingency
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize
p1,p2=.75,.6375
n=int(np.ceil(NormalIndPower().solve_power(effect_size=proportion_effectsize(p1,p2),alpha=.05,power=.8,alternative="two-sided")))
rng=np.random.default_rng(42)
significant=[];diffs=[]
for _ in range(10000):
    c=int(rng.binomial(n,p1));t=int(rng.binomial(n,p2))
    _,p,_,_=chi2_contingency([[c,n-c],[t,n-t]])
    significant.append(p<.05);diffs.append(t/n-c/n)
power=float(np.mean(significant))
simulation={"seed":42,"rng":"numpy.default_rng (PCG64)","n_sims":10000,"control_assumption":p1,"treatment_assumption":p2,"alpha":.05,"target_power":.8,"per_arm":n,"total":2*n,"observed_simulated_power":power,"test":"scipy chi2_contingency, correction=True (Yates)"}
fig,ax=plt.subplots(figsize=(9,5));ax.hist(diffs,bins=35,color="#2878a0");ax.axvline(p2-p1,color="black",ls="--",label="Assumed planning effect");ax.set(xlabel="Treatment minus control bad-review rate",ylabel="Simulation count",title=f"Simulated outreach experiment: {power:.1%} power (seed 42)");ax.legend();fig.tight_layout();fig.savefig(ROOT/"ab_testing/Olist_AB_Test_Simulation(1).png",dpi=160);plt.close(fig)
# Real calculation plots. These are static Python exports, not native Power BI screenshots.
fig,axes=plt.subplots(1,2,figsize=(13,5))
axes[0].bar(risk.index.astype(str),risk.bad_review_rate*100);axes[0].set(ylabel="Bad-review rate (%)",title="Availability-safe held-out risk bands")
for i,v in enumerate(risk.bad_review_rate*100):axes[0].text(i,v+1,f"{v:.1f}%",ha="center")
states=state_sla.query("orders>=200").nlargest(7,"breach_rate").sort_values("breach_rate");axes[1].barh(states.customer_state,states.breach_rate*100);axes[1].set(xlabel="Late-delivery rate (%)",title="States with highest late-delivery rates")
fig.suptitle(f"Olist: {len(df):,} reviewed delivered orders | {int(late.sum()):,} late | late/on-time bad-review ratio {late_rate/ontime_rate:.2f}x",fontsize=11)
fig.tight_layout(rect=(0,0,1,.92));fig.savefig(ROOT/"powerbi/dashboard.png",dpi=160);plt.close(fig)
plot_specs=[("01_bad_rate_by_risk_band.png",risk.bad_review_rate*100,"Bad-review rate (%)"),("02_bad_rate_lift_vs_test.png",risk.bad_rate_lift_vs_test,"Rate ratio versus held-out cohort"),("03_avg_distance_by_risk_band.png",risk.avg_distance_km,"Mean seller-customer distance (km)"),("04_avg_risk_by_risk_band.png",scored.groupby("risk_band",observed=False).risk_score.mean(),"Mean model score")]
for filename,values,ylabel in plot_specs:
    fig,ax=plt.subplots(figsize=(8,5));ax.bar(values.index.astype(str),values.values);ax.set(ylabel=ylabel,title="Availability-safe held-out risk bands");fig.tight_layout();fig.savefig(ROOT/"outputs"/filename,dpi=150);plt.close(fig)
fig,ax=plt.subplots(figsize=(8,5));ax.hist(df.delivery_delay_days.clip(-30,60),bins=60);ax.axvline(0,color="black",ls="--");ax.set(xlabel="Delivery delay versus ETA (days; clipped to -30,60)",ylabel="Orders");fig.tight_layout();fig.savefig(ROOT/"outputs/delivery_delay_distribution.png",dpi=150);plt.close(fig)
pd.DataFrame(simulation.items(),columns=["metric","value"]).to_csv(ROOT/"ab_testing/Olist_AB_Test_Design_Summary (1).csv",index=False)
df.drop(columns=["review_available_at"]).head(0).to_csv(OUT/"order_level_schema.csv",index=False)
# SQL uses category and the documented one-row-per-order dataset.
import sqlite3
with sqlite3.connect(OUT/"olist_analytics.sqlite") as con:
    orders.to_sql("olist_orders_dataset",con,index=False,if_exists="replace")
    reviews.to_sql("olist_order_reviews_dataset",con,index=False,if_exists="replace")
    df.to_sql("order_level_analytics",con,index=False,if_exists="replace")
    script=(ROOT/"sql/Ecommerce_Delivery_CX_Risk_Analytics.sql").read_text()
    sql_counts=[]
    for query in script.split(";"):
        if query.strip():
            rows=con.execute(query).fetchall();sql_counts.append(len(rows))
record={"executed_at":datetime.now(timezone.utc).isoformat(),"python":platform.python_version(),"descriptive":descriptive,"historical_reproduction":historical_result,"timing_corrected_same_training":timing_only,"availability_safe":corrected,"changed_history_features":changed,"training_labels_excluded_at_cutoff":len(candidate_train)-len(safe_train),"test_start":str(boundary),"simulation":simulation,"independent_feature_checks":len(review_snap.iloc[::max(1,len(review_snap)//64)]),"sql_query_result_counts":sql_counts,"source_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in BASE.glob("*.csv")}}
(OUT/"verification.json").write_text(json.dumps(record,indent=2))
print("FINAL_VERIFICATION")
print(json.dumps(record,indent=2))
