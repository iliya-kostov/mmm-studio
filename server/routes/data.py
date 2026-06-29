"""Data discovery endpoints: list tables, columns, and form options."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..config import INPUT_CATALOG, INPUT_SCHEMA
from ..sql import run_sql

router = APIRouter()

SPEND_PREFIX = "spend_"
CONTROL_CANDIDATES = ["is_holiday", "avg_discount"]


def _fqn(table: str) -> str:
    # Guard against injection: only allow simple table identifiers.
    if not table.replace("_", "").isalnum():
        raise HTTPException(status_code=400, detail="Invalid table name")
    return f"{INPUT_CATALOG}.{INPUT_SCHEMA}.{table}"


@router.get("/tables")
def list_tables():
    """List input tables with their columns."""
    tables = run_sql(f"SHOW TABLES IN {INPUT_CATALOG}.{INPUT_SCHEMA}")
    out = []
    for t in tables:
        name = t.get("tableName")
        cols = run_sql(f"DESCRIBE TABLE {_fqn(name)}")
        columns = [
            {"name": c["col_name"], "type": c["data_type"]}
            for c in cols
            if c.get("col_name") and not c["col_name"].startswith("#") and c["col_name"].strip()
        ]
        out.append({"table": name, "columns": columns})
    return {"tables": out}


@router.get("/tables/{table}/preview")
def preview_table(table: str, limit: int = 10):
    """Return a small sample of rows for the data preview card."""
    limit = max(1, min(limit, 50))
    rows = run_sql(f"SELECT * FROM {_fqn(table)} LIMIT {limit}")
    columns = list(rows[0].keys()) if rows else []
    return {"columns": columns, "rows": rows}


@router.get("/tables/{table}/options")
def table_options(table: str):
    """Distinct brands/markets, week range, and media/control column names."""
    fqn = _fqn(table)
    cols = run_sql(f"DESCRIBE TABLE {fqn}")
    col_names = [
        c["col_name"]
        for c in cols
        if c.get("col_name") and not c["col_name"].startswith("#") and c["col_name"].strip()
    ]
    media_cols = [c for c in col_names if c.startswith(SPEND_PREFIX)]
    control_cols = [c for c in CONTROL_CANDIDATES if c in col_names]

    brands = [r["brand"] for r in run_sql(f"SELECT DISTINCT brand FROM {fqn} ORDER BY brand")]
    markets = [r["market"] for r in run_sql(f"SELECT DISTINCT market FROM {fqn} ORDER BY market")]
    rng = run_sql(f"SELECT MIN(week_start) AS mn, MAX(week_start) AS mx FROM {fqn}")
    date_min = rng[0]["mn"] if rng else None
    date_max = rng[0]["mx"] if rng else None

    return {
        "brands": brands,
        "markets": markets,
        "date_min": date_min,
        "date_max": date_max,
        "media_cols": media_cols,
        "control_cols": control_cols,
        "all_columns": col_names,
        "target_default": "sales",
    }
