"""Phase 1 — Analysis Pipeline with Pandas.

Each metric function follows the same pattern:
    load (SQL) → refine (Pandas) → convert types → group → aggregate → serve

All functions are independent and side-effect free — calling the same function
twice with the same parameters produces the same result.

Only Pandas operations are used (groupby, agg, count, sum, mean) — no loops.
Every metric answers a technical/operational question, not a business one.

IMPORTANT — Date window ownership:
    The caller (endpoint) resolves the period and passes start_date/end_date
    to every metric function.  Metric functions do NOT apply their own
    default window — they use the dates they receive.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

import pandas as pd
from sqlmodel import Session, text

try:
    from database import engine
except ImportError:
    import sys
    from pathlib import Path

    _API_DIR = Path(__file__).resolve().parents[1] / "api"
    sys.path.insert(0, str(_API_DIR))
    from database import engine  # noqa: F811

logger = logging.getLogger("nexova.telemetry.analysis")

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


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
        Columns: timestamp (datetime), event_type, severity, tags (dict), source.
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

    # Convert types BEFORE any groupby — string timestamps produce
    # incorrect groups without raising any error.
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df["date"] = df["timestamp"].dt.date  # date-only column for daily grouping

    # Normalise severity to lowercase
    df["severity"] = df["severity"].str.lower()

    # Extract common tag fields as columns for segmentation
    df["tags"] = df["tags"].apply(lambda d: d if isinstance(d, dict) else {})
    df["office"] = df["tags"].apply(lambda d: d.get("office"))
    df["product_category"] = df["tags"].apply(lambda d: d.get("product_category"))
    df["programme_id"] = df["tags"].apply(lambda d: d.get("programme_id"))

    return df


# ---------------------------------------------------------------------------
# Metric 1 — Event volume by office (operational distribution)
# ---------------------------------------------------------------------------


def event_volume_by_office(
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    """Event count segmented by office.

    Answers: "Which offices generate the most telemetry activity?"
    This is a technical capacity-planning signal.
    """
    df = _fetch_events(start_date, end_date)
    if df.empty:
        return []

    office_df = df.dropna(subset=["office"]).copy()

    result = (
        office_df.groupby("office")
        .agg(
            total_events=("event_type", "count"),
            unique_event_types=("event_type", "nunique"),
        )
        .reset_index()
        .sort_values("total_events", ascending=False)
    )

    return result.to_dict(orient="records")


# ---------------------------------------------------------------------------
# Metric 2 — Event type composition (operational profile)
# ---------------------------------------------------------------------------


def event_type_composition(
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    """Count and percentage per event type.

    Answers: "What is the distribution of event types in the system?"
    Reveals which operations dominate telemetry volume.
    """
    df = _fetch_events(start_date, end_date)
    if df.empty:
        return []

    result = (
        df.groupby("event_type")
        .agg(
            count=("event_type", "count"),
            severity_modes=(
                "severity",
                lambda s: s.mode().tolist() if not s.empty else [],
            ),
        )
        .reset_index()
        .sort_values("count", ascending=False)
    )

    total = result["count"].sum()
    result["percentage"] = (result["count"] / total * 100).round(2)

    return result.to_dict(orient="records")


# ---------------------------------------------------------------------------
# Metric 3 — Warning events daily timeline (system health)
# ---------------------------------------------------------------------------


def warning_event_timeline(
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    """Daily count of warning-severity events, split by event type.

    Answers: "How do warning events trend over time?"
    A sustained increase signals deteriorating operational conditions.
    """
    df = _fetch_events(start_date, end_date)
    if df.empty:
        return []

    warnings = df[df["severity"] == "warning"].copy()
    if warnings.empty:
        return []

    result = (
        warnings.groupby(["date", "event_type"])
        .size()
        .reset_index(name="warning_count")
        .sort_values(["date", "warning_count"], ascending=[True, False])
    )

    return result.to_dict(orient="records")


# ---------------------------------------------------------------------------
# Metric 4 — Order flow ratio (inbound vs outbound)
# ---------------------------------------------------------------------------


def order_flow_ratio(
    start_date: date,
    end_date: date,
) -> dict[str, Any]:
    """Inbound-to-outbound order event ratio.

    Answers: "What is the ratio between inbound and outbound order events?"
    A technical inventory-flow metric, not a sales metric.
    """
    df = _fetch_events(start_date, end_date)

    if df.empty:
        return {
            "inbound_count": 0,
            "outbound_count": 0,
            "ratio_in_to_out": None,
            "total_order_events": 0,
        }

    inbound = int((df["event_type"] == "inbound_order_created").sum())
    outbound = int((df["event_type"] == "outbound_order_created").sum())

    ratio = round(inbound / outbound, 4) if outbound > 0 else None

    return {
        "inbound_count": inbound,
        "outbound_count": outbound,
        "ratio_in_to_out": ratio,
        "total_order_events": inbound + outbound,
    }


# ---------------------------------------------------------------------------
# Metric 5 — Events per day (daily volume timeline)
# ---------------------------------------------------------------------------


def events_per_day(
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    """Total event count per day.

    Answers: "What is the daily event volume?"
    Core operational metric for system activity monitoring.
    """
    df = _fetch_events(start_date, end_date)
    if df.empty:
        return []

    result = (
        df.groupby("date")
        .agg(
            total_events=("event_type", "count"),
            unique_types=("event_type", "nunique"),
        )
        .reset_index()
        .sort_values("date")
    )

    return result.to_dict(orient="records")


# ---------------------------------------------------------------------------
# Metric 6 — Error rate by event type
# ---------------------------------------------------------------------------


def error_rate_by_type(
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    """Warning/error rate per event type.

    Answers: "Which event types have the highest problem rate?"
    Warning + error events divided by total events per type.
    """
    df = _fetch_events(start_date, end_date)
    if df.empty:
        return []

    df["is_problem"] = df["severity"].isin(("warning", "error", "critical"))

    result = (
        df.groupby("event_type")
        .agg(
            total_events=("event_type", "count"),
            problem_events=("is_problem", "sum"),
        )
        .reset_index()
    )
    result["problem_rate_pct"] = (
        (result["problem_events"] / result["total_events"] * 100).round(2)
    )
    result = result.sort_values("problem_rate_pct", ascending=False)

    return result.to_dict(orient="records")
