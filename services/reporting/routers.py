"""FastAPI router for the Nexova business-performance reporting endpoints.

Kept separate from ``services/telemetry/`` and the ``GET /telemetry/report``
endpoint. HTTP handlers validate requests and delegate to query/flow functions
in ``data/pipelines/pipeline.py`` — no ETL logic is implemented here.

All endpoints follow the same JWT Bearer authentication convention as the
inventory and auth routes in the rest of the API.
"""

from __future__ import annotations

import logging
import sys
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

# ---------------------------------------------------------------------------
# Ensure data/pipelines is importable
# ---------------------------------------------------------------------------
_REPO_ROOT = Path(__file__).resolve().parents[2]  # Nexova-website/
_DATA_PIPELINES = _REPO_ROOT / "data" / "pipelines"
if str(_DATA_PIPELINES) not in sys.path:
    sys.path.insert(0, str(_DATA_PIPELINES))

# Ensure services/api/ is importable (for auth and user_api)
_SERVICES_API = _REPO_ROOT / "services" / "api"
if str(_SERVICES_API) not in sys.path:
    sys.path.insert(0, str(_SERVICES_API))

from pipeline import (
    get_latest_pipeline_run,
    get_weekly_performance,
    submit_weekly_report_run,
)

logger = logging.getLogger("nexova.reporting.router")

router = APIRouter(prefix="/reporting")


# ---------------------------------------------------------------------------
# Auth dependency (same pattern as routers/inventory.py)
# ---------------------------------------------------------------------------


def _auth_user_uuid(request: Request) -> str:
    """Validate the JWT Bearer token and return the authenticated user ID.

    Uses the same convention as the inventory routes.
    """
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Send a valid JWT Bearer token.",
        )

    token = authorization[len("Bearer ") :].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Send a valid JWT Bearer token.",
        )

    from auth import get_current_user
    from user_api import UserHandler

    user = get_current_user(token, UserHandler.user_service)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        )
    return str(user["id"])


# ---------------------------------------------------------------------------
# GET /reporting/weekly-office-program-performance
# ---------------------------------------------------------------------------


@router.get("/weekly-office-program-performance")
def weekly_office_program_performance(
    week_start: str | None = Query(
        None,
        description="ISO date of the Monday (YYYY-MM-DD). Defaults to the most recent computed week.",
    ),
    _auth: str = Depends(_auth_user_uuid),
) -> dict[str, Any]:
    """Return KPI data for one ISO week.

    Accepts an optional ``week_start`` parameter (defaults to the most
    recently computed week). Returns all office/programme combinations
    for that week, with the four KPIs.

    Returns ``404`` when no data has been computed yet.
    """
    resolved_ws: date | None = None
    if week_start is not None:
        try:
            resolved_ws = date.fromisoformat(week_start)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid week_start format '{week_start}'. Use YYYY-MM-DD.",
            )
        if resolved_ws.weekday() != 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"week_start '{week_start}' is not a Monday (ISO weekday 0).",
            )

    try:
        entries = get_weekly_performance(week_start=resolved_ws)
    except RuntimeError as exc:
        logger.error("Reporting storage unavailable: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Reporting storage is unavailable.",
        )

    if not entries and resolved_ws is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No computed weekly performance data found.",
        )

    response_ws = resolved_ws.isoformat() if resolved_ws else entries[0]["week_start"]

    return {
        "week_start": response_ws,
        "entries": entries,
    }


# ---------------------------------------------------------------------------
# GET /reporting/pipeline-runs/latest
# ---------------------------------------------------------------------------


@router.get("/pipeline-runs/latest")
def pipeline_runs_latest(
    _auth: str = Depends(_auth_user_uuid),
) -> dict[str, Any]:
    """Return the metadata of the most recent pipeline run.

    Returns ``404`` if no runs have been recorded yet.
    """
    try:
        run = get_latest_pipeline_run()
    except RuntimeError as exc:
        logger.error("Reporting storage unavailable: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Reporting storage is unavailable.",
        )

    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No pipeline runs found.",
        )

    return run


# ---------------------------------------------------------------------------
# POST /reporting/pipeline-runs
# ---------------------------------------------------------------------------


@router.post("/pipeline-runs", status_code=status.HTTP_202_ACCEPTED)
def trigger_pipeline_run(
    week_start: str | None = Query(
        None,
        description="ISO Monday date (YYYY-MM-DD). Defaults to current ISO week.",
    ),
    _auth: str = Depends(_auth_user_uuid),
) -> dict[str, Any]:
    """Manually trigger the weekly report pipeline.

    Returns ``202 Accepted`` immediately with the run ID. The actual
    execution happens asynchronously.

    For the current development phase, the flow runs synchronously; in
    production this would submit to a Prefect deployment.
    """
    resolved_ws: date | None = None
    if week_start is not None:
        try:
            resolved_ws = date.fromisoformat(week_start)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid week_start format '{week_start}'. Use YYYY-MM-DD.",
            )
        if resolved_ws.weekday() != 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"week_start '{week_start}' is not a Monday (ISO weekday 0).",
            )

    try:
        result = submit_weekly_report_run(week_start=resolved_ws)
    except RuntimeError as exc:
        logger.error("Failed to submit pipeline run: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Pipeline execution service is unavailable.",
        )

    return result
