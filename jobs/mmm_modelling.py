# Databricks notebook source
# MAGIC %md
# MAGIC # MMM modelling workflow (triggered by the self-serve app)
# MAGIC
# MAGIC Takes the app's parameters + selected input table, fits a Marketing Mix Model
# MAGIC (adstock + saturation, Ridge or Log-Log), logs everything to MLflow (registering a new
# MAGIC model version in Unity Catalog), and writes run-tagged output tables. Runs on an ML-runtime
# MAGIC cluster (scikit-learn, mlflow, numpy, pandas preinstalled).

# COMMAND ----------

import json, traceback, datetime as dt
import numpy as np, pandas as pd

dbutils.widgets.text("run_id", "")
dbutils.widgets.text("input_table", "mmm_app.inputs.mmm_weekly_all")
dbutils.widgets.text("brand", "Brand A")
dbutils.widgets.text("market", "United States")
dbutils.widgets.text("target_col", "sales")
dbutils.widgets.text("media_cols", "spend_paid_search,spend_social,spend_display,spend_online_video,spend_retail_media,spend_tv,spend_ooh,spend_print")
dbutils.widgets.text("control_cols", "is_holiday,avg_discount")
dbutils.widgets.text("date_from", "")
dbutils.widgets.text("date_to", "")
dbutils.widgets.dropdown("model_type", "ridge", ["ridge", "log_log"])
dbutils.widgets.text("adstock_decay", "0.5")
dbutils.widgets.text("saturation_alpha", "1.0")
dbutils.widgets.text("ridge_alpha", "1.0")
dbutils.widgets.text("output_schema", "mmm_app.outputs")
dbutils.widgets.text("registry_table", "mmm_app.app.run_registry")
dbutils.widgets.text("registered_model", "mmm_app.models.mmm_model")
dbutils.widgets.text("experiment_path", "/Shared/mmm_app_experiment")
dbutils.widgets.text("requested_by", "")

g = lambda k: dbutils.widgets.get(k)
import uuid as _uuid
RUN_ID = g("run_id") or _uuid.uuid4().hex
INPUT = g("input_table"); BRAND = g("brand"); MARKET = g("market")
TARGET = g("target_col")
MEDIA = [c.strip() for c in g("media_cols").split(",") if c.strip()]
CONTROLS = [c.strip() for c in g("control_cols").split(",") if c.strip()]
DATE_FROM = g("date_from").strip(); DATE_TO = g("date_to").strip()
MODEL_TYPE = g("model_type"); DECAY = float(g("adstock_decay"))
SAT_ALPHA = float(g("saturation_alpha")); RIDGE_ALPHA = float(g("ridge_alpha"))
OUT = g("output_schema"); REG_MODEL = g("registered_model")
REGISTRY_TABLE = g("registry_table"); EXP = g("experiment_path")
REQ_BY = g("requested_by") or "unknown"
try:
    JOB_RUN_ID = int(dbutils.notebook.entry_point.getDbutils().notebook().getContext().currentRunId().get().toString())
except Exception:
    JOB_RUN_ID = None
print(f"run_id={RUN_ID} model={MODEL_TYPE} brand={BRAND} market={MARKET} media={len(MEDIA)}")

# COMMAND ----------

params = {"input_table": INPUT, "brand": BRAND, "market": MARKET, "target_col": TARGET,
          "media_cols": MEDIA, "control_cols": CONTROLS, "date_from": DATE_FROM, "date_to": DATE_TO,
          "model_type": MODEL_TYPE, "adstock_decay": DECAY, "saturation_alpha": SAT_ALPHA,
          "ridge_alpha": RIDGE_ALPHA}

# COMMAND ----------

# MAGIC %md ## Load + shape the weekly series

# COMMAND ----------

df = spark.table(INPUT)
from pyspark.sql import functions as F
if BRAND and BRAND.upper() != "ALL":
    df = df.filter(F.col("brand") == BRAND)
if MARKET and MARKET.upper() != "ALL":
    df = df.filter(F.col("market") == MARKET)
if DATE_FROM:
    df = df.filter(F.col("week_start") >= DATE_FROM)
if DATE_TO:
    df = df.filter(F.col("week_start") <= DATE_TO)

# aggregate to one weekly series (sum spend + target, controls collapsed)
agg = [F.sum(TARGET).alias(TARGET)] + [F.sum(c).alias(c) for c in MEDIA]
ctrl_agg = []
for c in CONTROLS:
    ctrl_agg.append((F.max(c) if c == "is_holiday" else F.avg(c)).alias(c))
pdf = (df.groupBy("week_start").agg(*(agg + ctrl_agg)).orderBy("week_start")).toPandas()
pdf["week_start"] = pd.to_datetime(pdf["week_start"])
pdf = pdf.sort_values("week_start").reset_index(drop=True)
assert len(pdf) >= 10, f"Not enough rows after filtering: {len(pdf)}"
print(f"weeks: {len(pdf)}  target sum: {pdf[TARGET].sum():,.0f}")

# COMMAND ----------

# MAGIC %md ## Transforms (adstock + saturation) and model

# COMMAND ----------

def adstock(x, decay):
    out = np.zeros(len(x));
    for i in range(len(x)):
        out[i] = x[i] + (decay * out[i-1] if i > 0 else 0.0)
    return out

def saturate(x, alpha, gamma):           # Hill saturation -> 0..1
    x = np.maximum(x, 0.0)
    if gamma <= 0: return np.zeros_like(x)
    xa = np.power(x, alpha); ga = np.power(gamma, alpha)
    return xa / (xa + ga)

# build features from raw weekly spend
def build_features(frame):
    feats = {}
    gammas = {}
    for m in MEDIA:
        ad = adstock(frame[m].to_numpy(dtype=float), DECAY)
        if MODEL_TYPE == "log_log":
            feats[m] = np.log1p(ad)
        else:
            gamma = np.median(ad[ad > 0]) if (ad > 0).any() else 1.0
            gammas[m] = float(gamma)
            feats[m] = saturate(ad, SAT_ALPHA, gamma)
    for c in CONTROLS:
        feats[c] = frame[c].to_numpy(dtype=float)
    return pd.DataFrame(feats, index=frame.index), gammas

X, GAMMAS = build_features(pdf)
y_raw = pdf[TARGET].to_numpy(dtype=float)
y = np.log1p(y_raw) if MODEL_TYPE == "log_log" else y_raw

from sklearn.linear_model import Ridge
model = Ridge(alpha=RIDGE_ALPHA, positive=False)
model.fit(X.values, y)

def predict_y(frame_feats):
    p = model.predict(frame_feats.values)
    return np.expm1(p) if MODEL_TYPE == "log_log" else p

pred = predict_y(X)
# model-agnostic decomposition: contribution_c = pred(full) - pred(channel c zeroed)
contrib = {}
for m in MEDIA:
    Xz = X.copy(); Xz[m] = 0.0
    contrib[m] = pred - predict_y(Xz)
Xbase = X.copy()
for m in MEDIA: Xbase[m] = 0.0
baseline = predict_y(Xbase)

# COMMAND ----------

# MAGIC %md ## Metrics, ROI, response curves

# COMMAND ----------

from sklearn.metrics import r2_score
resid = y_raw - pred
r2 = float(r2_score(y_raw, pred))
rmse = float(np.sqrt(np.mean(resid**2)))
mape = float(np.mean(np.abs(resid) / np.where(y_raw == 0, np.nan, y_raw)) * 100)

roi_rows = []
for m in MEDIA:
    spend = float(pdf[m].sum()); c = float(np.sum(contrib[m]))
    roi_rows.append({"channel": m, "spend": spend, "contribution": c,
                     "roi": (c / spend if spend > 0 else 0.0)})
total_contrib = sum(r["contribution"] for r in roi_rows)
for r in roi_rows:
    r["contribution_pct"] = (r["contribution"] / total_contrib * 100) if total_contrib else 0.0

# response curves: scale each channel 0..2x of its mean spend, predict incremental contribution
resp_rows = []
mults = np.linspace(0, 2, 21)
for m in MEDIA:
    mean_spend = float(pdf[m].mean())
    for mu in mults:
        fr = pdf.copy(); fr[m] = pdf[m] * mu
        Xm, _ = build_features(fr)
        inc = float(np.sum(predict_y(Xm) - baseline))   # total response at this spend level
        resp_rows.append({"channel": m, "spend_multiplier": float(mu),
                          "spend_level": mean_spend * mu * len(pdf), "predicted_response": inc})
print(f"R2={r2:.3f} MAPE={mape:.1f}% RMSE={rmse:,.0f}")

# COMMAND ----------

# MAGIC %md ## MLflow: log run + register a new UC model version

# COMMAND ----------

import mlflow
from mlflow.models import infer_signature
mlflow.set_registry_uri("databricks-uc")
mlflow.set_experiment(EXP)

class MMMModel(mlflow.pyfunc.PythonModel):
    def __init__(self, media, controls, decay, model_type, sat_alpha, gammas, sk_model):
        self.media, self.controls, self.decay = media, controls, decay
        self.model_type, self.sat_alpha, self.gammas, self.m = model_type, sat_alpha, gammas, sk_model
    def _ad(self, x):
        out = np.zeros(len(x))
        for i in range(len(x)): out[i] = x[i] + (self.decay*out[i-1] if i>0 else 0)
        return out
    def predict(self, context, model_input):
        f = {}
        for m in self.media:
            ad = self._ad(model_input[m].to_numpy(dtype=float))
            if self.model_type == "log_log": f[m] = np.log1p(ad)
            else:
                g = self.gammas.get(m, 1.0); xa=np.power(np.maximum(ad,0),self.sat_alpha); ga=g**self.sat_alpha
                f[m] = xa/(xa+ga)
        for c in self.controls: f[c] = model_input[c].to_numpy(dtype=float)
        import pandas as _pd
        p = self.m.predict(_pd.DataFrame(f).values)
        return np.expm1(p) if self.model_type == "log_log" else p

mv_version = None; mlflow_run_id = None; experiment_id = None
with mlflow.start_run(run_name=f"mmm_{BRAND}_{MARKET}_{MODEL_TYPE}".replace(" ","_")) as run:
    mlflow_run_id = run.info.run_id; experiment_id = run.info.experiment_id
    mlflow.log_params({**{k: (v if not isinstance(v, list) else ",".join(v)) for k, v in params.items()},
                       "run_id": RUN_ID, "requested_by": REQ_BY, "n_weeks": len(pdf)})
    mlflow.log_metrics({"r2": r2, "mape": mape, "rmse": rmse, "total_contribution": float(total_contrib)})
    for r in roi_rows: mlflow.log_metric(f"roi_{r['channel']}", r["roi"])
    sig = infer_signature(pdf[MEDIA + CONTROLS], pred)
    pym = MMMModel(MEDIA, CONTROLS, DECAY, MODEL_TYPE, SAT_ALPHA, GAMMAS, model)
    info = mlflow.pyfunc.log_model(artifact_path="model", python_model=pym,
                                   signature=sig, input_example=pdf[MEDIA + CONTROLS].head(5),
                                   registered_model_name=REG_MODEL)
    # version returned directly by log_model (UC registry doesn't support a run_id filter)
    mv_version = getattr(info, "registered_model_version", None)
    if mv_version is None:
        from mlflow.tracking import MlflowClient
        mc = MlflowClient(registry_uri="databricks-uc")
        vs = mc.search_model_versions(f"name='{REG_MODEL}'")
        cand = [v for v in vs if v.run_id == mlflow_run_id]
        mv_version = cand[0].version if cand else (max((int(v.version) for v in vs), default=None) if vs else None)
print("registered", REG_MODEL, "version", mv_version, "run", mlflow_run_id)

# COMMAND ----------

# MAGIC %md ## Write run-tagged output tables + run registry

# COMMAND ----------

def write(pdf_out, name):
    (spark.createDataFrame(pdf_out).write.mode("append").option("mergeSchema", "true")
        .saveAsTable(f"{OUT}.{name}"))

wk = pdf["week_start"].dt.strftime("%Y-%m-%d")
contrib_long = pd.concat([
    pd.DataFrame({"run_id": RUN_ID, "week_start": wk, "channel": "baseline", "contribution": baseline})] +
    [pd.DataFrame({"run_id": RUN_ID, "week_start": wk, "channel": m, "contribution": contrib[m]}) for m in MEDIA],
    ignore_index=True)
write(contrib_long, "contributions")
write(pd.DataFrame([{**r, "run_id": RUN_ID} for r in roi_rows]), "roi_by_channel")
write(pd.DataFrame([{**r, "run_id": RUN_ID} for r in resp_rows]), "response_curves")
write(pd.DataFrame({"run_id": RUN_ID, "week_start": wk, "actual": y_raw, "predicted": pred}), "fit_actual_vs_pred")

reg_schema = "run_id string, job_run_id long, requested_by string, requested_at timestamp, input_table string, brand string, market string, target_col string, media_cols string, model_type string, date_from date, date_to date, params_json string, status string, mlflow_run_id string, experiment_id string, registered_model string, model_version string, r2 double, mape double, rmse double, finished_at timestamp, message string"
def _d(s):
    return dt.date.fromisoformat(s) if s else None
reg_row = [(RUN_ID, JOB_RUN_ID, REQ_BY, dt.datetime.now(), INPUT, BRAND, MARKET, TARGET, ",".join(MEDIA),
            MODEL_TYPE, _d(DATE_FROM), _d(DATE_TO), json.dumps(params), "SUCCEEDED", mlflow_run_id, str(experiment_id),
            REG_MODEL, str(mv_version), r2, mape, rmse, dt.datetime.now(), "ok")]
spark.createDataFrame(reg_row, reg_schema).write.mode("append").saveAsTable(REGISTRY_TABLE)

print("DONE run_id:", RUN_ID)
dbutils.notebook.exit(json.dumps({"run_id": RUN_ID, "r2": r2, "mape": mape, "model_version": mv_version}))
