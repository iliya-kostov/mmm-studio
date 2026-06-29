"""MMM Studio - FastAPI entry point.

Serves the REST API under /api and the built React SPA at /.
"""
import os

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from server.config import get_workspace_host
from server.routes import data, runs

app = FastAPI(title="MMM Studio")

app.include_router(data.router, prefix="/api")
app.include_router(runs.router, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/config")
def config():
    """Expose the workspace host so the frontend can build MLflow deep links."""
    return {"workspace_host": get_workspace_host()}


# ---- Serve the built React frontend ----
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "frontend", "dist")
ASSETS_DIR = os.path.join(FRONTEND_DIR, "assets")

if os.path.isdir(ASSETS_DIR):
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    index = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.isfile(index):
        return FileResponse(index)
    return JSONResponse(
        {"detail": "Frontend not built. Run `npm run build` in frontend/."},
        status_code=503,
    )
