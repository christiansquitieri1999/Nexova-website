"""Analytics pipeline for Nexova telemetry operational report.

Each metric function follows the same pattern:
    load (SQL) → refine (Pandas) → convert types → group → aggregate → serve

All functions accept a (start_date, end_date) window that is applied in SQL so
that only the rows needed for the metric are fetched — never the full table.

Design decisions (per tech-lead brief):
- No calculation happens inside the endpoint on every request — the pipeline
  is a separate layer called with caching.
- Timestamps are converted to datetime BEFORE any grouping — grouping on
  string timestamps produces incorrect groups without errors.
- Date window ownership belongs to the endpoint (caller); metric functions
  apply it once in SQL, not again in Pandas.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any

import pandas as pd
from sqlmodel import Session, text

from database import engine

logger = logging.getLogger("nexova.analytics")

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

_WINDOW_DAYS = 7  # default lookback when no dates supplied


def _default_window() -> tuple[date, date]:
    """Return (start_date, end_date) covering the last 7 days in UTC.

    end_date is exclusive (WHERE timestamp < end_date), so the last full day
    is included when end_date is today+1.
    """
    now = datetime.now(timezone.utc)
    end = now.date()
    # end_date is exclusive — make it "tomorrow" so today's events are included
    from datetime import timedelta

    end_exclusive = end + timedelta(days=1)
    start = end_exclusive - timedelta(days=_WINDOW_DAYS)
    return (start, end_exclusive)


def _fetch_events(
    start_date: date,
    end_date: date,
    event_types: list[str] | None = None,
) -> pd.DataFrame:
    """Load telemetry events within a date window as a Pandas DataFrame.

    Parameters
    ----------
    start_date : date
        Inclusive lower bound for timestamp (UTC).
    end_date : date
        Exclusive upper bound for timestamp (UTC).
    event_types : list[str] | None
        If provided, only these event_type values are loaded.

    Returns
    -------
    pd.DataFrame
        Columns: timestamp (datetime), event_type, severity, tags (dict), source
    """
    sql = """
        SELECT timestamp, event_type, severity, tags, source, session_id, user_id
        FROM telemetry_events
        WHERE timestamp >= :start AND timestamp < :end
    """
    params: dict[str, Any] = {
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
    }

    if event_types:
        placeholders = [f":et_{i}" for i in range(len(event_types))]
        sql += f" AND event_type IN ({','.join(placeholders)})"
        for i, et in enumerate(event_types):
            params[f"et_{i}"] = et

    sql += " ORDER BY timestamp"

    with Session(engine) as session:
        result = session.execute(text(sql), params)
        rows = result.fetchall()

    df = pd.DataFrame(
        rows,
        columns=[
            "timestamp",
            "event_type",
            "severity",
            "tags",
            "source",
            "session_id",
            "user_id",
        ],
    )
    if df.empty:
        return df

    # --- Convert types (before any groupby) ---
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df["date"] = df["timestamp"].dt.date  # date-only column for daily grouping
    # Normalise severity to lowercase for grouping
    df["severity"] = df["severity"].str.lower()
    # Extract common tags fields as columns for segmentation
    df["tags"] = df["tags"].apply(lambda d: d if isinstance(d, dict) else {})
    df["office"] = df["tags"].apply(lambda d: d.get("office"))
    df["warehouse"] = df["tags"].apply(lambda d: d.get("warehouse"))
    df["endpoint"] = df["tags"].apply(lambda d: d.get("endpoint"))

    return df


def _is_error(severity: str) -> bool:
    """Return True for severities that indicate an error condition."""
    return severity in ("error", "critical")


def _is_warning(severity: str) -> bool:
    return severity == "warning"


# ---------------------------------------------------------------------------
# Metric 1: Event volume over time (daily counts)
# ---------------------------------------------------------------------------


def event_volume_by_day(
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, Any]]:
    """Daily event count — total and split by severity.

    Answers: "How many events happened each day, and what was the severity
    breakdown?"
    """
    start, end = start_date or _default_window()[0], end_date or _default_window()[1]
    df = _fetch_events(start, end)
    if df.empty:
        return []

    result = (
        df.groupby(["date", "severity"])
        .size()
        .reset_index(name="count")
        .sort_values(["date", "severity"])
    )
    return result.to_dict(orient="records")


def event_volume_total_by_day(
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, Any]]:
    """Daily total event count (all severities combined).

    Answers: "What is the raw event volume per day?"
    """
    start, end = start_date or _default_window()[0], end_date or _default_window()[1]
    df = _fetch_events(start, end)
    if df.empty:
        return []

    result = (
        df.groupby("date")
        .size()
        .reset_index(name="total_events")
        .sort_values("date")
    )
    return result.to_dict(orient="records")


# ---------------------------------------------------------------------------
# Metric 2: Event type distribution
# ---------------------------------------------------------------------------


def event_type_distribution(
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, Any]]:
    """Count of events per event_type.

    Answers: "Which event types dominate? Which are rare?"
    """
    start, end = start_date or _default_window()[0], end_date or _default_window()[1]
    df = _fetch_events(start, end)
    if df.empty:
        return []

    result = (
        df.groupby("event_type")
        .size()
        .reset_index(name="count")
        .sort_values("count", ascending=False)
    )
    return result.to_dict(orient="records")


# ---------------------------------------------------------------------------
# Metric 3: Error/warning rate over time
# ---------------------------------------------------------------------------


def error_rate_by_day(
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, Any]]:
    """Daily error rate — percentage of events that are errors or warnings.

    Answers: "What fraction of events each day indicate problems?"
    """
    start, end = start_date or _default_window()[0], end_date or _default_window()[1]
    df = _fetch_events(start, end)
    if df.empty:
        return []

    df["is_error"] = df["severity"].apply(_is_error)
    df["is_warning"] = df["severity"].apply(_is_warning)
    df["is_problem"] = df["is_error"] | df["is_warning"]

    daily = (
        df.groupby("date")
        .agg(
            total_events=("event_type", "count"),
            errors=("is_error", "sum"),
            warnings=("is_warning", "sum"),
            problems=("is_problem", "sum"),
        )
        .reset_index()
    )
    daily["error_rate_pct"] = (
        (daily["errors"] / daily["total_events"] * 100).round(2)
    )
    daily["problem_rate_pct"] = (
        (daily["problems"] / daily["total_events"] * 100).round(2)
    )
    daily = daily.sort_values("date")

    return daily.to_dict(orient="records")


# ---------------------------------------------------------------------------
# Metric 4: Event type distribution over time (daily breakdown)
# ---------------------------------------------------------------------------


def event_type_by_day(
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, Any]]:
    """Daily event count per event_type.

    Answers: "How does the composition of event types change day by day?"
    """
    start, end = start_date or _default_window()[0], end_date or _default_window()[1]
    df = _fetch_events(start, end)
    if df.empty:
        return []

    result = (
        df.groupby(["date", "event_type"])
        .size()
        .reset_index(name="count")
        .sort_values(["date", "count"], ascending=[True, False])
    )
    return result.to_dict(orient="records")


# ---------------------------------------------------------------------------
# Metric 5: Error events detail
# ---------------------------------------------------------------------------


def error_events_detail(
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, Any]]:
    """Detailed list of error/critical events.

    Answers: "What exactly went wrong? Which endpoints/users are affected?"
    """
    start, end = start_date or _default_window()[0], end_date or _default_window()[1]
    df = _fetch_events(start, end)
    if df.empty:
        return []

    errors = df[df["severity"].isin(("error", "critical"))].copy()
    if errors.empty:
        return []

    # Extract common error dimensions from tags
    errors["failure_reason"] = errors["tags"].apply(
        lambda d: d.get("failure_reason") if isinstance(d, dict) else None
    )
    errors["attempted_username"] = errors["tags"].apply(
        lambda d: d.get("attempted_username") if isinstance(d, dict) else None
    )
    errors["ip_address"] = errors["tags"].apply(
        lambda d: d.get("ip_address") if isinstance(d, dict) else None
    )

    result = errors[
        [
            "date",
            "timestamp",
            "event_type",
            "severity",
            "source",
            "failure_reason",
            "attempted_username",
            "ip_address",
        ]
    ].sort_values("timestamp", ascending=False)

    # Convert datetime to ISO string for JSON serialisation
    result["timestamp"] = result["timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    return result.to_dict(orient="records")


# ---------------------------------------------------------------------------
# Metric 6: Summary (aggregate numbers for the period)
# ---------------------------------------------------------------------------


def period_summary(
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, Any]:
    """High-level summary for the period.

    Returns a single dict with total events, unique event types, error count,
    warning count, and date range.
    """
    start, end = start_date or _default_window()[0], end_date or _default_window()[1]
    df = _fetch_events(start, end)
    if df.empty:
        return {
            "total_events": 0,
            "unique_event_types": 0,
            "event_types": [],
            "errors": 0,
            "warnings": 0,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        }

    error_count = int(df["severity"].apply(_is_error).sum())
    warning_count = int(df["severity"].apply(_is_warning).sum())

    return {
        "total_events": len(df),
        "unique_event_types": int(df["event_type"].nunique()),
        "event_types": sorted(df["event_type"].unique().tolist()),
        "errors": error_count,
        "warnings": warning_count,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
    }


# ---------------------------------------------------------------------------
# Combined report (called by the endpoint, cached)
# ---------------------------------------------------------------------------

_REPORT_CACHE_KEY = "telemetry:report"


def build_report(
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, Any]:
    """Compute the full telemetry operational report.

    This function is called once and the result is cached — it is NOT called
    on every request to the report endpoint.

    Returns
    -------
    dict with keys:
        - summary: period_summary dict
        - volume_by_day: list of {date, severity, count}
        - volume_total_by_day: list of {date, total_events}
        - event_type_distribution: list of {event_type, count}
        - error_rate_by_day: list of {date, ... rate metrics}
        - event_type_by_day: list of {date, event_type, count}
        - error_events: list of error event details
        - period: {start_date, end_date}
    """
    start, end = start_date or _default_window()[0], end_date or _default_window()[1]

    logger.info(
        "Building telemetry report for %s to %s",
        start.isoformat(),
        end.isoformat(),
    )

    report = {
        "summary": period_summary(start, end),
        "volume_by_day": event_volume_by_day(start, end),
        "volume_total_by_day": event_volume_total_by_day(start, end),
        "event_type_distribution": event_type_distribution(start, end),
        "error_rate_by_day": error_rate_by_day(start, end),
        "event_type_by_day": event_type_by_day(start, end),
        "error_events_detail": error_events_detail(start, end),
        "period": {
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        },
    }

    logger.info(
        "Report complete — %d events, %d error(s), %d warning(s) in period",
        report["summary"]["total_events"],
        report["summary"]["errors"],
        report["summary"]["warnings"],
    )

    return report