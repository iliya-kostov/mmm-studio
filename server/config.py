"""Dual-mode auth + workspace client helpers for the MMM Studio app."""
import os
from functools import lru_cache

from databricks.sdk import WorkspaceClient

# In Databricks Apps the runtime injects DATABRICKS_APP_NAME and SP OAuth env vars.
IS_DATABRICKS_APP = bool(os.environ.get("DATABRICKS_APP_NAME"))

# Backend resource identifiers. These are environment-specific and MUST be supplied
# via env vars (set in app.yaml). The setup notebook (setup/00_setup.py) prints the
# exact values for the workspace you provisioned. There are intentionally no
# workspace-specific defaults so the app can never silently point at someone else's
# resources.
def _require(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        raise RuntimeError(
            f"Missing required env var {name}. Run setup/00_setup.py and copy the "
            f"printed MMM_* values into app.yaml (or the App's env settings)."
        )
    return val


WAREHOUSE_ID = _require("MMM_WAREHOUSE_ID")
JOB_ID = int(_require("MMM_JOB_ID"))
INPUT_CATALOG = _require("MMM_CATALOG")
INPUT_SCHEMA = os.environ.get("MMM_INPUT_SCHEMA", "inputs")
OUTPUT_SCHEMA = os.environ.get("MMM_OUTPUT_SCHEMA", "outputs")
APP_SCHEMA = os.environ.get("MMM_APP_SCHEMA", "app")


@lru_cache(maxsize=1)
def get_workspace_client() -> WorkspaceClient:
    """Return an authenticated WorkspaceClient.

    In Databricks Apps, WorkspaceClient() picks up injected SP OAuth creds.
    Locally it uses the configured CLI profile (DATABRICKS_PROFILE).
    """
    if IS_DATABRICKS_APP:
        return WorkspaceClient()
    profile = os.environ.get("DATABRICKS_PROFILE")
    if profile:
        return WorkspaceClient(profile=profile)
    return WorkspaceClient()


def get_workspace_host() -> str:
    """Workspace host URL, always with an https:// scheme."""
    if IS_DATABRICKS_APP:
        host = os.environ.get("DATABRICKS_HOST", "")
        if host and not host.startswith("http"):
            host = f"https://{host}"
        return host
    return get_workspace_client().config.host or ""
