"""Thin helper around the SQL Statement Execution API."""
from __future__ import annotations

from typing import Any

from databricks.sdk.service.sql import StatementParameterListItem, StatementState

from .config import WAREHOUSE_ID, get_workspace_client


def run_sql(statement: str, parameters: list[dict] | None = None) -> list[dict[str, Any]]:
    """Execute a SQL statement on the configured warehouse and return rows as dicts.

    `parameters` is a list of {"name": ..., "value": ...} dicts, referenced in
    SQL with :name. They are converted to SDK StatementParameterListItem objects.
    """
    w = get_workspace_client()
    sdk_params = (
        [StatementParameterListItem(name=p["name"], value=p["value"]) for p in parameters]
        if parameters
        else None
    )
    resp = w.statement_execution.execute_statement(
        warehouse_id=WAREHOUSE_ID,
        statement=statement,
        parameters=sdk_params,
        wait_timeout="30s",
    )

    state = resp.status.state if resp.status else None
    if state == StatementState.PENDING or state == StatementState.RUNNING:
        # Poll until terminal (long queries). Should be rare with wait_timeout=30s.
        import time

        statement_id = resp.statement_id
        for _ in range(60):
            time.sleep(2)
            resp = w.statement_execution.get_statement(statement_id)
            state = resp.status.state if resp.status else None
            if state not in (StatementState.PENDING, StatementState.RUNNING):
                break

    if state != StatementState.SUCCEEDED:
        msg = ""
        if resp.status and resp.status.error:
            msg = resp.status.error.message or ""
        raise RuntimeError(f"SQL failed ({state}): {msg}\nStatement: {statement}")

    result = resp.result
    schema = resp.manifest.schema if resp.manifest else None
    if not schema or not schema.columns:
        return []
    columns = [c.name for c in schema.columns]
    rows = result.data_array if result and result.data_array else []
    return [dict(zip(columns, row)) for row in rows]
