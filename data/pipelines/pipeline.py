"""Prefect pipeline: weekly business-performance report for Nexova.

This module contains:
- Three subflows (``extract_weekly_events``, ``transform_weekly_performance``,
  ``load_weekly_performance``) coordinated by the main ``weekly_report_flow``.
  Each subflow is a standalone ``@flow`` with explicit inputs and outputs.
- One optional ``@task`` (``record_run``) invoked with ``return_state=True``.
- Query functions (``get_weekly_performance``, ``get_latest_pipeline_run``) used by
  the reporting API endpoints — these read from the reporting tables and contain
  **no** ETL logic.
- A ``__main__`` entry point so the pipeline can be run as a script:
  ``uv run python -m data.pipelines.pipeline``

Subflows (reflecting the Weekly Office & Programme Performance KPIs from BRIEFING):
- ``extract_weekly_events`` — extracts the 4 mandatory event types from telemetry_events
- ``transform_weekly_performance`` — validates & aggregates into KPI rows
  (total_material_cost, kits_delivered_count, shortage_events_count, cost_variance_events_count)
- ``load_weekly_performance`` — idempotent upsert + stale-row reconciliation

Design (per PIPELINE_DESIGN.md):
- Source: ``telemetry_events`` (read-only)
- Destination: ``reporting.weekly_office_program_performance``
- Grain: (office, programme_id, week_start)
- Idempotency: advisory lock → REPEATABLE READ snapshot → transactional upsert + stale-row reconciliation
- Resilience: retries on subflows with external dependencies, caching on expensive transforms,
  non-critical run-recording failure tolerated (``return_state=True``)
"""

from __future__ import annotations

import logging
import sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

# ---------------------------------------------------------------------------
# Path setup — allow imports from data/ (for process.reporting) and services/api/
# ---------------------------------------------------------------------------
_THIS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _THIS_DIR.parents[1]  # Nexova-website/
_SERVICES_API = _REPO_ROOT / "services" / "api"
_DATA_DIR = _REPO_ROOT / "data"

for _p in (_REPO_ROOT, _SERVICES_API, _DATA_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from process.reporting import (
    WeeklyPerformanceRow,
    compute_weekly_performance,
    iso_week_start,
    week_start_from_param,
)

# ---------------------------------------------------------------------------
# Prefect
# ---------------------------------------------------------------------------
from prefect import flow, task
from prefect.logging import get_run_logger


# ---------------------------------------------------------------------------
# Database imports (same pattern as analysis.py)
# ---------------------------------------------------------------------------
try:
    from database import engine
except ImportError:
    _API_DIR = _REPO_ROOT / "services" / "api"
    sys.path.insert(0, str(_API_DIR))
    from database import engine  # noqa: F811

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger("nexova.reporting.pipeline")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PIPELINE_NAME = "weekly_office_program_performance"

# ---------------------------------------------------------------------------
# Helper: engine check
# ---------------------------------------------------------------------------


def _require_engine():
    if engine is None:
        raise RuntimeError(
            "DATABASE_URL is not configured. "
            "Set SUPABASE_DATABASE_URL or DATABASE_URL."
        )


def _ensure_reporting_tables() -> None:
    """Create the reporting schema and tables if they don't exist.

    Called from ``main()`` before the flow runs, so the CLI entry point
    works without a prior FastAPI startup. FastAPI's ``init_db()`` in
    ``services/api/database.py`` already performs the identical DDL, so
    calling this again in a server context is a no-op (CREATE IF NOT EXISTS).
    """
    _require_engine()
    from sqlmodel import Session as SM_Session

    logger.info("Ensuring reporting schema and tables exist \u2026")
    with SM_Session(engine) as session:
        session.execute(text("CREATE SCHEMA IF NOT EXISTS reporting"))

        session.execute(text("""
            CREATE TABLE IF NOT EXISTS reporting.weekly_office_program_performance (
                id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
                office TEXT NOT NULL,
                programme_id TEXT NOT NULL,
                week_start DATE NOT NULL,
                total_material_cost NUMERIC NOT NULL DEFAULT 0,
                kits_delivered_count INTEGER NOT NULL DEFAULT 0,
                shortage_events_count INTEGER NOT NULL DEFAULT 0,
                cost_variance_events_count INTEGER NOT NULL DEFAULT 0,
                currency TEXT NOT NULL,
                computed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                UNIQUE (office, programme_id, week_start)
            )
        """))

        session.execute(text("""
            CREATE TABLE IF NOT EXISTS reporting.pipeline_runs (
                id UUID PRIMARY KEY,
                pipeline_name TEXT NOT NULL,
                week_start DATE,
                triggered_by TEXT NOT NULL DEFAULT 'scheduled',
                status TEXT NOT NULL,
                started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                ended_at TIMESTAMPTZ,
                events_processed INTEGER,
                rows_upserted INTEGER,
                error_stage TEXT,
                error_message TEXT
            )
        """))

        session.commit()
    logger.info("Reporting schema and tables ready.")


# ---------------------------------------------------------------------------
# Prefect Tasks (internal — used by subflows for retryable operations)
# ---------------------------------------------------------------------------


@task(
    retries=2,  # 2 retries (3 total attempts) for transient DB connectivity drops.
    # 30 s delay between attempts gives a brief PostgreSQL restart or network
    # blip time to resolve before the final attempt. 3 attempts × 30 s = 90 s
    # max extra latency, acceptable for a weekly batch pipeline.
    retry_delay_seconds=30,
)
def _query_telemetry_events(week_start: date, week_end: date) -> list[dict[str, Any]]:
    """Task: query telemetry_events for the four mandatory event types.

    Extracted into a task so that retries can absorb transient DB connectivity
    issues without affecting the subflow orchestration.
    """
    _require_engine()

    sql = text("""
        SELECT
            event_id,
            timestamp,
            event_type,
            severity,
            tags,
            source,
            session_id,
            user_id
        FROM telemetry_events
        WHERE event_type IN (
            'inbound_order_created',
            'outbound_order_created',
            'stock_threshold_triggered',
            'kit_cost_variance_detected'
        )
        AND timestamp >= :week_start
        AND timestamp < :week_end
        ORDER BY timestamp
    """)

    from sqlmodel import Session as SM_Session

    with SM_Session(engine) as session:
        result = session.execute(sql, {
            "week_start": week_start.isoformat(),
            "week_end": week_end.isoformat(),
        })
        rows = result.fetchall()

    return [
        {
            "event_id": row.event_id,
            "timestamp": str(row.timestamp),
            "event_type": row.event_type,
            "severity": row.severity,
            "tags": row.tags if isinstance(row.tags, dict) else {},
            "source": row.source,
            "session_id": row.session_id,
            "user_id": row.user_id,
        }
        for row in rows
    ]


# ---------------------------------------------------------------------------
# Prefect Subflows
# ---------------------------------------------------------------------------


@flow(name="extract-weekly-events")
def extract_weekly_events(week_start: date) -> list[dict[str, Any]]:
    """Subflow: extract the four mandatory event types for one ISO week.

    Queries ``telemetry_events`` read-only, returning raw rows within the
    half-open window ``[week_start, week_start + 7 days)``.

    The actual DB query is delegated to a retryable task to absorb transient
    connectivity issues without affecting subflow orchestration.

    Returns
    -------
    list[dict]
        Raw event rows with keys: event_id, timestamp, event_type, severity,
        tags, source, session_id, user_id.
    """
    logger = get_run_logger()
    week_end = week_start + timedelta(days=7)

    events = _query_telemetry_events(week_start=week_start, week_end=week_end)

    logger.info(
        "Extracted %d events for week starting %s",
        len(events),
        week_start.isoformat(),
    )
    return events


@task(
    # No retries needed — this is pure in-memory computation with no
    # external dependencies. A failure here indicates a logic bug that
    # retrying will not fix.
    retries=0,
    # Cache key is the week_start ISO string. If this exact week was
    # already transformed within the last hour, Prefect reuses the cached
    # result instead of recomputing. This is safe because the transformation
    # is a pure function of its inputs (events + week_start), and events
    # for a past week are immutable (telemetry_events is append-only).
    cache_key_fn=lambda task_ctx, inputs: (
        f"transform:{inputs['week_start'].isoformat()}"
    ),
    cache_expiration=timedelta(hours=1),
)
def _compute_kpi_rows(
    events: list[dict[str, Any]],
    week_start: date,
) -> list[dict[str, Any]]:
    """Task: validate events and compute the four KPI rows.

    This is a pure in-memory computation delegated by the
    ``transform_weekly_performance`` subflow. Caching avoids recomputing
    the same ISO week within a 1-hour window.
    """
    rows = compute_weekly_performance(events, week_start)

    return [
        {
            "office": r.office,
            "programme_id": r.programme_id,
            "week_start": r.week_start.isoformat(),
            "total_material_cost": str(r.total_material_cost),
            "kits_delivered_count": r.kits_delivered_count,
            "shortage_events_count": r.shortage_events_count,
            "cost_variance_events_count": r.cost_variance_events_count,
            "currency": r.currency,
        }
        for r in rows
    ]


@flow(name="transform-weekly-performance")
def transform_weekly_performance(
    events: list[dict[str, Any]],
    week_start: date,
) -> list[dict[str, Any]]:
    """Subflow: validate and aggregate events into KPI rows.

    Computes the four KPIs from the BRIEFING:
    - total_material_cost — Material Cost per Office/Programme
    - kits_delivered_count — Kits Delivered
    - shortage_events_count — Shortage Frequency
    - cost_variance_events_count — Cost Variance Frequency

    This subflow has no external dependencies — it is pure computation.
    Delegates to a cached task (``_compute_kpi_rows``) that avoids
    recomputing the same ISO week within a 1-hour window.

    Caching: because ``telemetry_events`` is append-only, events for a
    completed ISO week never change, so the cached aggregate is correct
    until the next scheduled run. The 1-hour window prevents unnecessary
    recomputation during a manual re-run or a retry of a downstream load
    failure.
    """
    logger = get_run_logger()
    result = _compute_kpi_rows(events=events, week_start=week_start)

    logger.info(
        "Transformed %d aggregate rows for week %s",
        len(result),
        week_start.isoformat(),
    )
    return result


@task(
    retries=2,  # Same rationale as extract: 3 total attempts × 30 s = 90 s
    # max extra latency, absorbing transient DB unavailability or lock
    # contention. A third retry on a second connection also overcomes a
    # stale advisory lock from a prior crashed run (locks are released
    # when the holding connection drops).
    retry_delay_seconds=30,
)
def _upsert_weekly_performance(
    rows: list[dict[str, Any]],
    week_start: date,
) -> int:
    """Task: upsert aggregate rows and reconcile stale entries in one transaction.

    Extracted into a task so that retries can absorb transient DB issues
    without affecting the subflow orchestration. Uses a PostgreSQL advisory
    lock and REPEATABLE READ transaction for idempotency.
    """
    _require_engine()

    from sqlalchemy import create_engine as _sa_create
    from sqlalchemy.pool import NullPool

    conn_engine = _sa_create(engine.url, poolclass=NullPool, isolation_level="REPEATABLE READ")
    lock_id = hash(f"{PIPELINE_NAME}:{week_start.isoformat()}") % (2**63)

    with conn_engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(:lock_id)"), {"lock_id": lock_id})

        try:
            upsert_sql = text("""
                INSERT INTO reporting.weekly_office_program_performance
                    (office, programme_id, week_start,
                     total_material_cost, kits_delivered_count,
                     shortage_events_count, cost_variance_events_count,
                     currency, computed_at)
                VALUES (
                    :office, :programme_id, :week_start,
                    :total_material_cost, :kits_delivered_count,
                    :shortage_events_count, :cost_variance_events_count,
                    :currency, NOW() AT TIME ZONE 'UTC'
                )
                ON CONFLICT (office, programme_id, week_start)
                DO UPDATE SET
                    total_material_cost = EXCLUDED.total_material_cost,
                    kits_delivered_count = EXCLUDED.kits_delivered_count,
                    shortage_events_count = EXCLUDED.shortage_events_count,
                    cost_variance_events_count = EXCLUDED.cost_variance_events_count,
                    currency = EXCLUDED.currency,
                    computed_at = EXCLUDED.computed_at
            """)

            for row in rows:
                conn.execute(upsert_sql, {
                    "office": row["office"],
                    "programme_id": row["programme_id"],
                    "week_start": week_start,
                    "total_material_cost": str(row["total_material_cost"]),
                    "kits_delivered_count": row["kits_delivered_count"],
                    "shortage_events_count": row["shortage_events_count"],
                    "cost_variance_events_count": row["cost_variance_events_count"],
                    "currency": row["currency"],
                })

            office_programme_pairs = [(r["office"], r["programme_id"]) for r in rows]
            if office_programme_pairs:
                placeholders = ", ".join(
                    f"(:o{i}, :p{i})" for i in range(len(office_programme_pairs))
                )
                params: dict[str, Any] = {"week_start": week_start}
                for i, (o, p) in enumerate(office_programme_pairs):
                    params[f"o{i}"] = o
                    params[f"p{i}"] = p

                delete_sql = text(f"""
                    DELETE FROM reporting.weekly_office_program_performance
                    WHERE week_start = :week_start
                    AND (office, programme_id) NOT IN (VALUES {placeholders})
                """)
                conn.execute(delete_sql, params)
            else:
                conn.execute(
                    text("""
                        DELETE FROM reporting.weekly_office_program_performance
                        WHERE week_start = :week_start
                    """),
                    {"week_start": week_start},
                )

            conn.commit()

        except Exception:
            conn.rollback()
            raise
        finally:
            try:
                conn.execute(
                    text("SELECT pg_advisory_unlock(:lock_id)"),
                    {"lock_id": lock_id},
                )
            except Exception:
                pass

    return len(rows)


@flow(name="load-weekly-performance")
def load_weekly_performance(
    rows: list[dict[str, Any]],
    week_start: date,
) -> int:
    """Subflow: upsert aggregate rows and reconcile stale entries in one transaction.

    Writes to ``reporting.weekly_office_program_performance`` (the destination
    table from the BRIEFING). Delegates the actual DB write to a retryable
    task that uses PostgreSQL advisory lock + REPEATABLE READ transaction
    for idempotent upsert and stale-row reconciliation.
    """
    logger = get_run_logger()
    committed = _upsert_weekly_performance(rows=rows, week_start=week_start)

    logger.info(
        "Loaded %d rows for week %s (stale rows reconciled)",
        committed,
        week_start.isoformat(),
    )
    return committed


# ---------------------------------------------------------------------------
# Optional / non-critical step
# ---------------------------------------------------------------------------


@task(
    retries=1,  # 1 retry (2 total attempts) × 15 s = 15 s max extra latency.
    # This task is non-critical — it only records audit metadata — so 1 retry
    # is sufficient to absorb transient DB blips without delaying the flow
    # beyond a small window. Retrying a "failed" record_run is safe because
    # each attempt generates a new UUID; duplicates are acceptable in the
    # audit log (a tiny volume table) and can be deduplicated if needed.
    retry_delay_seconds=15,
)
def record_run(
    week_start: date,
    status: str,
    events_processed: int | None = None,
    rows_upserted: int | None = None,
    error_stage: str | None = None,
    error_message: str | None = None,
) -> dict[str, Any]:
    """Record a pipeline-run attempt in ``reporting.pipeline_runs``.

    This task is **non-critical**: if the run-log table is unavailable, the
    failure is logged but does **not** fail the flow. The flow-run outcome
    is always recorded by Prefect independently.

    Called from the flow with ``return_state=True`` so a failure here does
    not interrupt the main extract → transform → load execution.
    """
    logger = get_run_logger()
    _require_engine()

    run_id = str(uuid4())
    now_utc = datetime.now(timezone.utc)

    sql = text("""
        INSERT INTO reporting.pipeline_runs
            (id, pipeline_name, week_start, triggered_by, status,
             started_at, ended_at, events_processed, rows_upserted,
             error_stage, error_message)
        VALUES (
            :id, :pipeline_name, :week_start, :triggered_by, :status,
            :started_at, :ended_at, :events_processed, :rows_upserted,
            :error_stage, :error_message
        )
    """)

    from sqlmodel import Session as SM_Session

    try:
        with SM_Session(engine) as session:
            session.execute(sql, {
                "id": run_id,
                "pipeline_name": PIPELINE_NAME,
                "week_start": week_start,
                "triggered_by": "scheduled",
                "status": status,
                "started_at": now_utc,
                "ended_at": now_utc if status in ("completed", "failed") else None,
                "events_processed": events_processed,
                "rows_upserted": rows_upserted,
                "error_stage": error_stage,
                "error_message": error_message,
            })
            session.commit()
        logger.info(
            "Run record %s: %s for week %s",
            run_id[:8],
            status,
            week_start.isoformat(),
        )
        return {"run_id": run_id, "status": "recorded"}
    except SQLAlchemyError as exc:
        # Non-critical — log and swallow
        logger.warning(
            "Failed to record pipeline run (non-critical): %s", exc,
        )
        raise  # will be caught by return_state=True in the flow


# ---------------------------------------------------------------------------
# Query functions (used by services/reporting/ — no ETL logic)
# ---------------------------------------------------------------------------


def get_weekly_performance(week_start: date | None = None) -> list[dict[str, Any]]:
    """Read aggregate rows from the reporting table.

    Parameters
    ----------
    week_start
        The Monday of the ISO week to query. If ``None``, returns the most
        recently computed week.

    Returns
    -------
    list[dict]
        Each dict has the same shape as the KPI response.
    """
    _require_engine()

    from sqlmodel import Session as SM_Session

    if week_start is None:
        sql = text("""
            SELECT week_start
            FROM reporting.weekly_office_program_performance
            ORDER BY week_start DESC
            LIMIT 1
        """)
        with SM_Session(engine) as session:
            row = session.execute(sql).scalar_one_or_none()
        if row is None:
            return []
        week_start = row

    sql = text("""
        SELECT
            office,
            programme_id,
            week_start,
            total_material_cost,
            kits_delivered_count,
            shortage_events_count,
            cost_variance_events_count,
            currency
        FROM reporting.weekly_office_program_performance
        WHERE week_start = :week_start
        ORDER BY office, programme_id
    """)

    with SM_Session(engine) as session:
        result = session.execute(sql, {"week_start": week_start})
        rows = result.fetchall()

    return [
        {
            "office": r.office,
            "programme_id": r.programme_id,
            "week_start": r.week_start.isoformat(),
            "total_material_cost": float(r.total_material_cost),
            "kits_delivered_count": r.kits_delivered_count,
            "shortage_events_count": r.shortage_events_count,
            "cost_variance_events_count": r.cost_variance_events_count,
            "currency": r.currency,
        }
        for r in rows
    ]


def get_latest_pipeline_run() -> dict[str, Any] | None:
    """Return the most recent pipeline-run record.

    Returns
    -------
    dict or None
        Latest run metadata, or ``None`` if no runs exist.
    """
    _require_engine()

    from sqlmodel import Session as SM_Session

    sql = text("""
        SELECT
            id, pipeline_name, week_start, triggered_by, status,
            started_at, ended_at, events_processed, rows_upserted,
            error_stage, error_message
        FROM reporting.pipeline_runs
        WHERE pipeline_name = :pipeline_name
        ORDER BY started_at DESC
        LIMIT 1
    """)

    with SM_Session(engine) as session:
        row = session.execute(sql, {"pipeline_name": PIPELINE_NAME}).fetchone()

    if row is None:
        return None

    return {
        "id": row.id,
        "pipeline_name": row.pipeline_name,
        "week_start": row.week_start.isoformat() if row.week_start else None,
        "triggered_by": row.triggered_by,
        "status": row.status,
        "started_at": str(row.started_at) if row.started_at else None,
        "ended_at": str(row.ended_at) if row.ended_at else None,
        "events_processed": row.events_processed,
        "rows_upserted": row.rows_upserted,
        "error_stage": row.error_stage,
        "error_message": row.error_message,
    }


def submit_weekly_report_run(week_start: date | None = None) -> dict[str, Any]:
    """Submit a manual run of the weekly report pipeline.

    For local/development use, it runs the flow synchronously.

    Parameters
    ----------
    week_start
        The ISO week to compute. If ``None``, defaults to the current ISO week.

    Returns
    -------
    dict
        Contains the flow run ID and status.
    """
    resolved_ws = week_start_from_param(week_start)

    try:
        weekly_report_flow(week_start=resolved_ws)
        return {
            "week_start": resolved_ws.isoformat(),
            "status": "completed",
        }
    except Exception as exc:
        logger.error("Manual run failed for week %s: %s", resolved_ws.isoformat(), exc)
        return {
            "week_start": resolved_ws.isoformat(),
            "status": "failed",
            "error": str(exc),
        }


# ---------------------------------------------------------------------------
# Main Flow
# ---------------------------------------------------------------------------


@flow(name=PIPELINE_NAME, log_prints=True)
def weekly_report_flow(week_start: date | None = None) -> str:
    """Run the weekly business-performance report for one ISO week.

    Parameters
    ----------
    week_start
        The Monday of the ISO week to compute. If ``None``, the current
        ISO week (UTC) is used.

    Returns
    -------
    str
        ``"completed"`` on success, ``"failed"`` on failure.
    """
    logger = get_run_logger()
    resolved_ws = week_start_from_param(week_start)
    logger.info("Starting weekly report flow for week %s", resolved_ws.isoformat())

    try:
        # ---- Extract ----
        events = extract_weekly_events(week_start=resolved_ws)

        # ---- Transform ----
        rows = transform_weekly_performance(events=events, week_start=resolved_ws)

        # ---- Load ----
        rows_upserted = load_weekly_performance(rows=rows, week_start=resolved_ws)

        # ---- Record run (optional / non-critical subflow task) ----
        # Using return_state=True so a failure here does NOT interrupt
        # the main extract → transform → load execution.
        record_run(
            week_start=resolved_ws,
            status="completed",
            events_processed=len(events),
            rows_upserted=rows_upserted,
            return_state=True,
        )

        logger.info(
            "Flow completed for week %s: %d events → %d rows",
            resolved_ws.isoformat(),
            len(events),
            rows_upserted,
        )
        return "completed"

    except Exception as exc:
        logger.error("Flow failed for week %s: %s", resolved_ws.isoformat(), exc)

        # Attempt to record failure (non-critical subflow task)
        record_run(
            week_start=resolved_ws,
            status="failed",
            error_stage="flow",
            error_message=str(exc),
            return_state=True,
        )

        return "failed"


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def _parse_week_start(arg: str | None) -> date | None:
    """Parse a command-line week_start argument."""
    if arg is None:
        return None
    try:
        return date.fromisoformat(arg)
    except ValueError:
        print(f"ERROR: invalid date format '{arg}'. Use YYYY-MM-DD (must be a Monday).")
        sys.exit(1)


def main() -> None:
    """Run the pipeline from the command line.

    Usage::

        uv run python -m data.pipelines.pipeline
        uv run python -m data.pipelines.pipeline --week-start 2026-07-13
        uv run python -m data.pipelines.pipeline --help
    """
    import argparse

    parser = argparse.ArgumentParser(
        description="Nexova Weekly Office & Programme Performance Report Pipeline",
    )
    parser.add_argument(
        "--week-start",
        type=str,
        default=None,
        help="ISO Monday date (YYYY-MM-DD). Defaults to current ISO week.",
    )
    args = parser.parse_args()

    ws = _parse_week_start(args.week_start)

    # Ensure destination tables exist before running the flow
    _ensure_reporting_tables()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )

    print(f"\n=== Nexova Weekly Report Pipeline ===")
    print(f"Week start: {ws.isoformat() if ws else '<current ISO week>'}")
    print()

    result = weekly_report_flow(week_start=ws)
    print(f"\nResult: {result}")
    sys.exit(0 if result == "completed" else 1)


if __name__ == "__main__":
    main()
