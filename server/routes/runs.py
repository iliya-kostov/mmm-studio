"""Model generation, run status, results, and run history endpoints."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..config import (
    APP_SCHEMA,
    INPUT_CATALOG,
    INPUT_SCHEMA,
    JOB_ID,
    OUTPUT_SCHEMA,
    get_workspace_client,
)
from ..sql import run_sql

router = APIRouter()

REGISTRY = f"{INPUT_CATALOG}.{APP_SCHEMA}.run_registry"
OUT = f"{INPUT_CATALOG}.{OUTPUT_SCHEMA}"


class GenerateRequest(BaseModel):
    input_table: str
    brand: str
    market: str
    target_col: str = "sales"
    media_cols: list[str] = Field(default_factory=list)
    control_cols: list[str] = Field(default_factory=list)
    date_from: str | None = None
    date_to: str | None = None
    model_type: str = "ridge"
    adstock_decay: float = 0.5
    saturation_alpha: float = 1.0
    ridge_alpha: float = 1.0


@router.post("/generate")
def generate(req: GenerateRequest):
    """Generate a run_id, trigger the modelling job, return run + job_run ids."""
    if not req.media_cols:
        raise HTTPException(status_code=400, detail="At least one media column is required")

    run_id = str(uuid.uuid4())
    # input_table may arrive as bare name or fully-qualified; normalise to FQN.
    input_table = req.input_table
    if "." not in input_table:
        input_table = f"{INPUT_CATALOG}.{INPUT_SCHEMA}.{input_table}"

    requested_by = "mmm-studio-app"
    try:
        w = get_workspace_client()
        cu = w.current_user.me()
        requested_by = cu.user_name or requested_by
    except Exception:
        pass

    job_params = {
        "run_id": run_id,
        "input_table": input_table,
        "brand": req.brand,
        "market": req.market,
        "target_col": req.target_col,
        "media_cols": ",".join(req.media_cols),
        "control_cols": ",".join(req.control_cols),
        "date_from": req.date_from or "",
        "date_to": req.date_to or "",
        "model_type": req.model_type,
        "adstock_decay": str(req.adstock_decay),
        "saturation_alpha": str(req.saturation_alpha),
        "ridge_alpha": str(req.ridge_alpha),
        "requested_by": requested_by,
    }

    w = get_workspace_client()
    run = w.jobs.run_now(job_id=JOB_ID, job_parameters=job_params)
    return {"run_id": run_id, "job_run_id": run.run_id}


@router.get("/runs/{job_run_id}/status")
def run_status(job_run_id: int):
    """Lifecycle + result state of a job run."""
    w = get_workspace_client()
    run = w.jobs.get_run(run_id=job_run_id)
    state = run.state
    life = result = None
    if state:
        life = state.life_cycle_state.value if state.life_cycle_state else None
        result = state.result_state.value if state.result_state else None
    return {"life_cycle_state": life, "result_state": result}


def _registry_row(run_id: str) -> dict | None:
    rows = run_sql(
        f"SELECT * FROM {REGISTRY} WHERE run_id = :rid ORDER BY requested_at DESC LIMIT 1",
        parameters=[{"name": "rid", "value": run_id}],
    )
    return rows[0] if rows else None


@router.get("/results/{run_id}")
def results(run_id: str):
    """Return the four output tables filtered to run_id + the registry row."""
    p = [{"name": "rid", "value": run_id}]
    roi = run_sql(
        f"SELECT channel, spend, contribution, roi, contribution_pct "
        f"FROM {OUT}.roi_by_channel WHERE run_id = :rid ORDER BY contribution DESC",
        parameters=p,
    )
    contributions = run_sql(
        f"SELECT week_start, channel, contribution "
        f"FROM {OUT}.contributions WHERE run_id = :rid ORDER BY week_start, channel",
        parameters=p,
    )
    response_curves = run_sql(
        f"SELECT channel, spend_multiplier, spend_level, predicted_response "
        f"FROM {OUT}.response_curves WHERE run_id = :rid ORDER BY channel, spend_multiplier",
        parameters=p,
    )
    fit = run_sql(
        f"SELECT week_start, actual, predicted "
        f"FROM {OUT}.fit_actual_vs_pred WHERE run_id = :rid ORDER BY week_start",
        parameters=p,
    )
    registry = _registry_row(run_id)
    return {
        "run_id": run_id,
        "registry": registry,
        "roi_by_channel": roi,
        "contributions": contributions,
        "response_curves": response_curves,
        "fit_actual_vs_pred": fit,
    }


@router.get("/runs")
def runs():
    """Run history (newest first)."""
    rows = run_sql(
        f"SELECT run_id, job_run_id, requested_by, requested_at, input_table, brand, market, "
        f"target_col, model_type, status, r2, mape, rmse, model_version, "
        f"mlflow_run_id, experiment_id, registered_model, finished_at, message "
        f"FROM {REGISTRY} ORDER BY requested_at DESC LIMIT 200"
    )
    return {"runs": rows}
