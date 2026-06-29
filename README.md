# MMM Studio

A self-serve **Marketing Mix Modeling** studio for Databricks Apps. React (Vite + TypeScript)
frontend + FastAPI backend. Users pick a Unity Catalog input table, configure a model
(brand/market, media + control variables, model family, adstock/saturation/ridge
hyperparameters), trigger a modelling Job, watch the run status, and explore the results
(contributions, ROI, response curves, actual-vs-predicted) with Recharts.

This repo is **fully self-contained** — app, modelling job, and a one-shot setup notebook.
Pull it into any Databricks workspace and you can stand the whole thing up from scratch.

## Architecture

```
mmm-studio/
├── app.py                  # FastAPI entry point: /api/* + serves built SPA at /
├── app.yaml                # Databricks App config (fill in the MMM_* env values)
├── requirements.txt        # Python deps (installed server-side on deploy)
├── server/
│   ├── config.py           # Dual-mode auth + resource ids (from env — no hardcoded workspace)
│   ├── sql.py              # SQL Statement Execution API helper
│   └── routes/
│       ├── data.py         # /api/tables, /preview, /options
│       └── runs.py         # /api/generate, /runs/{id}/status, /results/{run_id}, /runs
├── jobs/
│   └── mmm_modelling.py    # the modelling notebook the app triggers (fits MMM, writes outputs)
├── setup/
│   └── 00_setup.py         # ONE-SHOT environment setup notebook (run this first)
└── frontend/
    ├── src/                # React app source (Sidebar + 4 pages + Recharts visuals)
    └── dist/               # Built assets (committed for deploy; rebuild with npm run build)
```

The app depends on a set of workspace resources — a catalog with `inputs`/`outputs`/`app`/`models`
schemas, output + registry tables, a modelling Job, an MLflow experiment, and a SQL warehouse.
**`setup/00_setup.py` creates all of them.** Nothing in the code points at a specific workspace;
all ids come from env vars (`MMM_CATALOG`, `MMM_WAREHOUSE_ID`, `MMM_JOB_ID`) set in `app.yaml`.

## Quickstart for a new workspace

### 1. Pull the repo into a Git folder
In the Databricks workspace: **Workspace → Repos / Git folders → Add → clone this repo.**

### 2. Run the setup notebook
Open `setup/00_setup.py`, attach to compute, set the widgets (catalog, schema names, etc.),
and **Run all**. It is idempotent. It will:

| Step | What it does |
|---|---|
| 1 | Create the catalog + `inputs`/`outputs`/`app`/`models` schemas |
| 2 | Create the output tables + `run_registry` (empty, correct schema) |
| 3 | Load a small synthetic input table (`<catalog>.inputs.mmm_weekly_all`) |
| 4 | Create the MLflow experiment |
| 5 | Create the modelling Job (points at `jobs/mmm_modelling` in this Git folder) |
| 6 | Pick a SQL warehouse |
| 7 | Grant the app's service principal access (after the app exists) |
| 8 | Print the `MMM_*` env values + deploy commands |

### 3. Wire up & deploy the app
Copy the printed `MMM_*` values into `app.yaml`, then:

```bash
APP=mmm-studio
USER=$(databricks current-user me | jq -r .userName)

# build the frontend (dist/ must exist before sync)
cd frontend && npm install && npm run build && cd ..

# create + sync + deploy
databricks apps create $APP
databricks sync . /Workspace/Users/$USER/$APP \
  --exclude node_modules --exclude .venv --exclude __pycache__ \
  --exclude .git --exclude "frontend/node_modules"
databricks apps deploy $APP --source-code-path /Workspace/Users/$USER/$APP
```

### 4. Grant the service principal
After the first deploy the app has a service principal. **Re-run cell 7** of the setup notebook
(it looks up the app by name and grants UC read + warehouse `CAN_USE` + job `CAN_MANAGE_RUN`),
or run the SQL/CLI it prints.

### 5. Use it
Open the app URL → **Select Data** (pick `mmm_weekly_all`) → **Configure Model** → **Generate Model**.
The job runs, writes results, and the **Results** page renders the charts.

## Local development

```bash
# 1. Python backend (uses your Databricks CLI profile for auth)
uv venv && uv pip install -r requirements.txt
export MMM_CATALOG=... MMM_WAREHOUSE_ID=... MMM_JOB_ID=...   # values from the setup notebook
DATABRICKS_PROFILE=<your-profile> uv run uvicorn app:app --reload --port 8000

# 2. Frontend — rebuild for the FastAPI server to serve, or run the Vite dev server
cd frontend && npm install && npm run build      # outputs to frontend/dist
npm run dev                                       # http://localhost:5173 (proxies /api -> :8000)
```

Open http://localhost:8000 (built) or http://localhost:5173 (dev).

## API endpoints
| Method | Path | Purpose |
|---|---|---|
| GET | `/api/tables` | input tables + columns |
| GET | `/api/tables/{t}/preview` | sample rows |
| GET | `/api/tables/{t}/options` | brands, markets, week range, media/control cols |
| POST | `/api/generate` | generate run_id, trigger Job, return {run_id, job_run_id} |
| GET | `/api/runs/{job_run_id}/status` | lifecycle + result state |
| GET | `/api/results/{run_id}` | 4 output tables + run_registry row |
| GET | `/api/runs` | run history (newest first) |
| GET | `/api/config` | workspace host (for MLflow deep links) |
| GET | `/api/health` | health check |

## Notes
- Output tables are empty until the first Job run finishes; the UI handles this gracefully
  (info banner, charts appear once data lands). The setup notebook pre-creates them so the
  app never errors on a fresh environment.
- Auth is dual-mode: locally it uses `DATABRICKS_PROFILE`; in Databricks Apps it uses the
  auto-injected service-principal OAuth (`WorkspaceClient()` with no args).
- The modelling job runs on **serverless** by default. If your workspace lacks serverless jobs,
  edit the task in `setup/00_setup.py` (cell 5) to reference a cluster.
