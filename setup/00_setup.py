# Databricks notebook source
# MAGIC %md
# MAGIC # MMM Studio — one-shot environment setup
# MAGIC
# MAGIC Run this **once** after pulling the repo into a workspace Git folder. It provisions
# MAGIC everything the app needs, then prints the exact values to drop into `app.yaml`.
# MAGIC
# MAGIC It is **idempotent** — safe to re-run. It will:
# MAGIC 1. Create the catalog + 4 schemas (`inputs`, `outputs`, `app`, `models`)
# MAGIC 2. Create the output tables + run registry (empty, correct schema)
# MAGIC 3. Load a small synthetic input table so you can model immediately
# MAGIC 4. Create the MLflow experiment
# MAGIC 5. Create the modelling Job (pointing at `jobs/mmm_modelling` in this repo)
# MAGIC 6. Pick a SQL warehouse for the app
# MAGIC 7. Grant the app's service principal access (if the app already exists)
# MAGIC 8. Print the `MMM_*` env block + deploy commands
# MAGIC
# MAGIC **Requirements:** Unity Catalog enabled, permission to create a catalog (or use an
# MAGIC existing one), serverless jobs enabled (or edit the job-compute cell), and a SQL warehouse.

# COMMAND ----------

# MAGIC %md ## Widgets — configure your environment here

# COMMAND ----------

dbutils.widgets.text("catalog", "mmm_app", "Catalog")
dbutils.widgets.text("catalog_storage_location", "", "Catalog managed location (blank = metastore default)")
dbutils.widgets.text("inputs_schema", "inputs", "Inputs schema")
dbutils.widgets.text("outputs_schema", "outputs", "Outputs schema")
dbutils.widgets.text("app_schema", "app", "App schema")
dbutils.widgets.text("models_schema", "models", "Models schema")
dbutils.widgets.text("warehouse_id", "", "SQL warehouse id (blank = auto-pick)")
dbutils.widgets.text("app_name", "mmm-studio", "Databricks App name")
dbutils.widgets.text("job_name", "mmm_modelling_job", "Modelling job name")
dbutils.widgets.text("experiment_path", "/Shared/mmm_app_experiment", "MLflow experiment path")
dbutils.widgets.dropdown("load_sample_data", "true", ["true", "false"], "Load sample data?")
dbutils.widgets.text("sample_weeks", "104", "Sample: # weeks")

g = dbutils.widgets.get
CATALOG = g("catalog").strip()
CATALOG_LOCATION = g("catalog_storage_location").strip()
INPUTS = g("inputs_schema").strip()
OUTPUTS = g("outputs_schema").strip()
APP = g("app_schema").strip()
MODELS = g("models_schema").strip()
WAREHOUSE_ID = g("warehouse_id").strip()
APP_NAME = g("app_name").strip()
JOB_NAME = g("job_name").strip()
EXPERIMENT_PATH = g("experiment_path").strip()
LOAD_SAMPLE = g("load_sample_data") == "true"
SAMPLE_WEEKS = int(g("sample_weeks"))

INPUTS_FQ = f"{CATALOG}.{INPUTS}"
OUTPUTS_FQ = f"{CATALOG}.{OUTPUTS}"
APP_FQ = f"{CATALOG}.{APP}"
MODELS_FQ = f"{CATALOG}.{MODELS}"
SAMPLE_TABLE = f"{INPUTS_FQ}.mmm_weekly_all"
REGISTRY_TABLE = f"{APP_FQ}.run_registry"
REGISTERED_MODEL = f"{MODELS_FQ}.mmm_model"

from databricks.sdk import WorkspaceClient
w = WorkspaceClient()
print(f"Catalog        : {CATALOG}")
print(f"Schemas        : {INPUTS}, {OUTPUTS}, {APP}, {MODELS}")
print(f"Sample table   : {SAMPLE_TABLE}")
print(f"Registry table : {REGISTRY_TABLE}")
print(f"Experiment     : {EXPERIMENT_PATH}")

# COMMAND ----------

# MAGIC %md ## 1. Catalog + schemas (idempotent)

# COMMAND ----------

# Catalog creation differs by metastore. On a metastore with a default storage root,
# a plain CREATE CATALOG works. On accounts with Default Storage disabled (or no metastore
# root), Unity Catalog requires an explicit MANAGED LOCATION — set the
# `catalog_storage_location` widget to an external-location URL you can write to
# (e.g. abfss://.../mmm_app). If the catalog already exists, we just use it.
exists = any(r.catalog == CATALOG for r in spark.sql("SHOW CATALOGS").collect())
if exists:
    print(f"catalog {CATALOG} already exists — using it")
elif CATALOG_LOCATION:
    spark.sql(f"CREATE CATALOG IF NOT EXISTS {CATALOG} MANAGED LOCATION '{CATALOG_LOCATION}'")
    print(f"created catalog {CATALOG} at {CATALOG_LOCATION}")
else:
    try:
        spark.sql(f"CREATE CATALOG IF NOT EXISTS {CATALOG}")
        print(f"created catalog {CATALOG} (metastore default storage)")
    except Exception as e:
        raise RuntimeError(
            f"Could not create catalog '{CATALOG}' without a storage location: {e}\n"
            f"Set the 'catalog_storage_location' widget to an external-location URL "
            f"(e.g. abfss://.../{CATALOG}), or pre-create the catalog in the UI and re-run."
        )

for s in (INPUTS, OUTPUTS, APP, MODELS):
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{s}")
print("catalog + schemas ready")

# COMMAND ----------

# MAGIC %md ## 2. Output tables + run registry
# MAGIC The modelling job appends to these; the app reads them. Created empty so the UI works
# MAGIC before the first run (it shows an info banner until results land).

# COMMAND ----------

spark.sql(f"""CREATE TABLE IF NOT EXISTS {OUTPUTS_FQ}.contributions (
  run_id STRING, week_start STRING, channel STRING, contribution DOUBLE)""")

spark.sql(f"""CREATE TABLE IF NOT EXISTS {OUTPUTS_FQ}.roi_by_channel (
  channel STRING, spend DOUBLE, contribution DOUBLE, roi DOUBLE,
  contribution_pct DOUBLE, run_id STRING)""")

spark.sql(f"""CREATE TABLE IF NOT EXISTS {OUTPUTS_FQ}.response_curves (
  channel STRING, spend_multiplier DOUBLE, spend_level DOUBLE,
  predicted_response DOUBLE, run_id STRING)""")

spark.sql(f"""CREATE TABLE IF NOT EXISTS {OUTPUTS_FQ}.fit_actual_vs_pred (
  run_id STRING, week_start STRING, actual DOUBLE, predicted DOUBLE)""")

spark.sql(f"""CREATE TABLE IF NOT EXISTS {REGISTRY_TABLE} (
  run_id STRING, job_run_id LONG, requested_by STRING, requested_at TIMESTAMP,
  input_table STRING, brand STRING, market STRING, target_col STRING,
  media_cols STRING, model_type STRING, date_from DATE, date_to DATE,
  params_json STRING, status STRING, mlflow_run_id STRING, experiment_id STRING,
  registered_model STRING, model_version STRING, r2 DOUBLE, mape DOUBLE,
  rmse DOUBLE, finished_at TIMESTAMP, message STRING)""")
print("output tables + registry ready")

# COMMAND ----------

# MAGIC %md ## 3. Synthetic sample data (matches the real input schema)
# MAGIC Columns: `week_start, brand, market, region, sales, spend_<8 channels>, is_holiday, avg_discount`.
# MAGIC Sales = base + Hill-saturated adstocked media + control effects + ~3% noise, using the same
# MAGIC transform family the model fits, so the first run produces a clean, high-R2 result.

# COMMAND ----------

if LOAD_SAMPLE:
    import numpy as np, pandas as pd, datetime as dt

    rng = np.random.default_rng(42)
    MEDIA = ["spend_paid_search", "spend_social", "spend_display", "spend_online_video",
             "spend_retail_media", "spend_tv", "spend_ooh", "spend_print"]
    GEO = [("Brand A", "United States", "North America"),
           ("Brand A", "United Kingdom", "Europe"),
           ("Brand B", "United States", "North America"),
           ("Brand B", "United Kingdom", "Europe")]
    base_spend = {m: rng.uniform(3000, 15000) for m in MEDIA}
    # Per-channel max incremental sales (the Hill-saturated feature is 0..1, so beta is the
    # ceiling contribution). Generated with the SAME adstock+Hill-saturation transform the
    # modelling notebook fits, so Ridge recovers a clean, high-R2 fit on the first run.
    betas = {m: rng.uniform(8000.0, 28000.0) for m in MEDIA}
    DECAY = 0.5

    def adstock(x, decay=DECAY):
        out = np.zeros(len(x))
        for i in range(len(x)):
            out[i] = x[i] + (decay * out[i - 1] if i > 0 else 0.0)
        return out

    def hill(ad):  # matches the model's saturate(alpha=1, gamma=median)
        gamma = np.median(ad[ad > 0]) if (ad > 0).any() else 1.0
        return ad / (ad + gamma)

    start = dt.date.today() - dt.timedelta(weeks=SAMPLE_WEEKS)
    start -= dt.timedelta(days=start.weekday())  # snap to Monday
    weeks = [start + dt.timedelta(weeks=i) for i in range(SAMPLE_WEEKS)]

    rows = []
    for brand, market, region in GEO:
        scale = rng.uniform(0.8, 1.3)
        spends = {m: np.maximum(rng.normal(base_spend[m] * scale, base_spend[m] * 0.5, SAMPLE_WEEKS), 0)
                  for m in MEDIA}
        is_holiday = (rng.random(SAMPLE_WEEKS) < 0.08).astype(int)
        avg_discount = np.round(rng.uniform(0.0, 0.15, SAMPLE_WEEKS), 4)
        # Additive, linear-in-transformed-features DGP (same family as the model) + small noise.
        sales = np.full(SAMPLE_WEEKS, 18000.0 * scale)
        for m in MEDIA:
            sales += betas[m] * scale * hill(adstock(spends[m]))
        sales += 9000.0 * is_holiday + 120000.0 * avg_discount  # control effects
        sales += rng.normal(0, 0.03 * sales.mean(), SAMPLE_WEEKS)  # ~3% noise
        for i, wk in enumerate(weeks):
            row = {"week_start": wk, "brand": brand, "market": market, "region": region,
                   "sales": float(max(sales[i], 0)), "is_holiday": int(is_holiday[i]),
                   "avg_discount": float(avg_discount[i])}
            for m in MEDIA:
                row[m] = float(round(spends[m][i], 2))
            rows.append(row)

    pdf = pd.DataFrame(rows)
    sdf = spark.createDataFrame(pdf)
    sdf.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(SAMPLE_TABLE)
    print(f"wrote {len(pdf):,} rows to {SAMPLE_TABLE} "
          f"({len(GEO)} brand/market combos x {SAMPLE_WEEKS} weeks)")
else:
    print("skipped sample data (load_sample_data=false) — bring your own input table")

# COMMAND ----------

# MAGIC %md ## 4. MLflow experiment
# MAGIC
# MAGIC Created via the **SDK** (a REST call) — deliberately *not* via the `mlflow` library, so
# MAGIC this notebook has no `mlflow` dependency and runs on any compute (serverless notebook
# MAGIC environments don't always ship `mlflow`, and `%pip install mlflow` triggers a
# MAGIC `typing_extensions`/`pydantic-core` conflict). The modelling **job** uses `mlflow` on its
# MAGIC own serverless/ML compute, where it is available.

# COMMAND ----------

try:
    exp_id = w.experiments.create_experiment(name=EXPERIMENT_PATH).experiment_id
    print(f"created experiment {EXPERIMENT_PATH} (id={exp_id})")
except Exception:
    got = w.experiments.get_by_name(experiment_name=EXPERIMENT_PATH)
    exp_id = got.experiment.experiment_id if got and got.experiment else None
    print(f"experiment {EXPERIMENT_PATH} already exists (id={exp_id})")

# COMMAND ----------

# MAGIC %md ## 5. Modelling job
# MAGIC Points at `jobs/mmm_modelling` in *this* Git folder (auto-derived from this notebook's
# MAGIC path). Job-level parameter defaults are set to the resolved catalog/schemas, so the app
# MAGIC only needs to override the per-run params (brand, media cols, hyperparameters, ...).
# MAGIC Created on **serverless** compute — if your workspace lacks serverless jobs, edit the
# MAGIC task to reference a cluster (`existing_cluster_id` / `new_cluster`).

# COMMAND ----------

import os
from databricks.sdk.service import jobs

# Derive sibling jobs notebook path from this notebook's location: .../setup/00_setup -> .../jobs/mmm_modelling
this_nb = dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
repo_root = os.path.dirname(os.path.dirname(this_nb))  # strip /setup/00_setup
JOB_NOTEBOOK_PATH = f"{repo_root}/jobs/mmm_modelling"
print("job notebook path:", JOB_NOTEBOOK_PATH)

param_defaults = {
    "run_id": "", "input_table": SAMPLE_TABLE, "brand": "Brand A",
    "market": "United States", "target_col": "sales",
    "media_cols": "spend_paid_search,spend_social,spend_display,spend_online_video,"
                  "spend_retail_media,spend_tv,spend_ooh,spend_print",
    "control_cols": "is_holiday,avg_discount", "date_from": "", "date_to": "",
    "model_type": "ridge", "adstock_decay": "0.5", "saturation_alpha": "1.0",
    "ridge_alpha": "1.0", "output_schema": OUTPUTS_FQ, "registry_table": REGISTRY_TABLE,
    "registered_model": REGISTERED_MODEL, "experiment_path": EXPERIMENT_PATH, "requested_by": "",
}

task = jobs.Task(
    task_key="fit_mmm",
    notebook_task=jobs.NotebookTask(
        notebook_path=JOB_NOTEBOOK_PATH,
        source=jobs.Source.WORKSPACE,
        base_parameters={k: f"{{{{job.parameters.{k}}}}}" for k in param_defaults},
    ),
)
job_params = [jobs.JobParameterDefinition(name=k, default=v) for k, v in param_defaults.items()]

existing = next((j for j in w.jobs.list(name=JOB_NAME)), None)
if existing:
    w.jobs.reset(job_id=existing.job_id,
                 new_settings=jobs.JobSettings(name=JOB_NAME, tasks=[task], parameters=job_params))
    JOB_ID = existing.job_id
    print(f"updated existing job {JOB_ID}")
else:
    created = w.jobs.create(name=JOB_NAME, tasks=[task], parameters=job_params)
    JOB_ID = created.job_id
    print(f"created job {JOB_ID}")

# COMMAND ----------

# MAGIC %md ## 6. Pick a SQL warehouse for the app

# COMMAND ----------

if not WAREHOUSE_ID:
    whs = list(w.warehouses.list())
    running = [x for x in whs if str(x.state).endswith("RUNNING")]
    chosen = (running or whs)
    if not chosen:
        raise RuntimeError("No SQL warehouse found. Create one and re-run with its id in the widget.")
    WAREHOUSE_ID = chosen[0].id
    print(f"auto-picked warehouse: {chosen[0].name} ({WAREHOUSE_ID})")
else:
    print(f"using warehouse: {WAREHOUSE_ID}")

# COMMAND ----------

# MAGIC %md ## 7. Grant the app's service principal access
# MAGIC The app's service principal only exists **after** the app is created. If you've already
# MAGIC created the app (`databricks apps create {app_name}`), this grants it read access + the
# MAGIC ability to use the warehouse and trigger the job. If not, it prints what to run later.

# COMMAND ----------

sp = None
try:
    app = w.apps.get(name=APP_NAME)
    sp = app.service_principal_client_id or app.service_principal_id
except Exception as e:
    print(f"app '{APP_NAME}' not found yet ({type(e).__name__}). Create + deploy it, then re-run this cell.")

grant_sql = f"""
GRANT USE CATALOG ON CATALOG {CATALOG} TO `{{sp}}`;
GRANT USE SCHEMA, SELECT ON SCHEMA {INPUTS_FQ}  TO `{{sp}}`;
GRANT USE SCHEMA, SELECT ON SCHEMA {OUTPUTS_FQ} TO `{{sp}}`;
GRANT USE SCHEMA, SELECT ON SCHEMA {APP_FQ}     TO `{{sp}}`;
""".strip()

if sp:
    for stmt in grant_sql.format(sp=sp).split(";"):
        if stmt.strip():
            spark.sql(stmt.strip())
    from databricks.sdk.service.sql import WarehouseAccessControlRequest, WarehousePermissionLevel
    w.warehouses.set_permissions(warehouse_id=WAREHOUSE_ID, access_control_list=[
        WarehouseAccessControlRequest(service_principal_name=sp,
                                      permission_level=WarehousePermissionLevel.CAN_USE)])
    from databricks.sdk.service.jobs import JobAccessControlRequest, JobPermissionLevel
    w.jobs.set_permissions(job_id=JOB_ID, access_control_list=[
        JobAccessControlRequest(service_principal_name=sp,
                                permission_level=JobPermissionLevel.CAN_MANAGE_RUN)])
    print(f"granted UC + warehouse(CAN_USE) + job(CAN_MANAGE_RUN) to app SP {sp}")
else:
    print("Run after the app exists — grant SQL (substitute <SP> = service_principal_client_id):\n")
    print(grant_sql.format(sp="<SP>"))
    print(f"\ndatabricks warehouses set-permissions {WAREHOUSE_ID} --json "
          f'\'{{"access_control_list":[{{"service_principal_name":"<SP>","permission_level":"CAN_USE"}}]}}\'')
    print(f"databricks jobs ... use job_id {JOB_ID} with CAN_MANAGE_RUN")

# COMMAND ----------

# MAGIC %md ## 8. Done — wire up the app
# MAGIC Copy these into `app.yaml` (or set them in the App's Environment settings), then deploy.

# COMMAND ----------

print("=" * 64)
print("app.yaml env values:")
print("=" * 64)
print(f"  MMM_CATALOG       = {CATALOG}")
print(f"  MMM_WAREHOUSE_ID  = {WAREHOUSE_ID}")
print(f"  MMM_JOB_ID        = {JOB_ID}")
print(f"  MMM_INPUT_SCHEMA  = {INPUTS}   (default)")
print(f"  MMM_OUTPUT_SCHEMA = {OUTPUTS}  (default)")
print(f"  MMM_APP_SCHEMA    = {APP}      (default)")
print("=" * 64)
print(f"""
Next:
  1. Build the frontend:   cd frontend && npm install && npm run build
  2. Create the app:       databricks apps create {APP_NAME}
  3. Sync source:          databricks sync . /Workspace/.../{APP_NAME} --exclude node_modules --exclude .venv --exclude frontend/node_modules
  4. Deploy:               databricks apps deploy {APP_NAME} --source-code-path /Workspace/.../{APP_NAME}
  5. Re-run cell 7 above to grant the app's service principal.
  6. Open the app, pick '{SAMPLE_TABLE.split('.')[-1]}', Configure, Generate Model.
""")
