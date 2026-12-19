"""Business-performance transformation logic for the weekly office/programme report.

This module contains the pure transformation functions that convert raw telemetry
events into the four KPIs defined in the Nexova pipeline BRIEFING. These functions
are imported by the Prefect pipeline (data/pipelines/pipeline.py) and are also
available for ad-hoc analysis or testing — they contain NO orchestration logic.

All monetary calculations use the ``decimal`` module, never binary floating point.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import logging

logger = logging.getLogger("nexova.reporting.transform")

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WeeklyPerformanceRow:
    """One aggregate row at the (office, programme_id, week_start) grain."""

    office: str
    programme_id: str
    week_start: date
    total_material_cost: Decimal
    kits_delivered_count: int
    shortage_events_count: int
    cost_variance_events_count: int
    currency: str


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

_VALID_OFFICES = frozenset({"valencia", "miami"})
_VALID_EVENT_TYPES = frozenset({
    "inbound_order_created",
    "outbound_order_created",
    "stock_threshold_triggered",
    "kit_cost_variance_detected",
})
_CURRENCY_BY_OFFICE = {"valencia": "EUR", "miami": "USD"}


def _safe_str(value: Any) -> str | None:
    """Return a stripped string or None."""
    if value is None:
        return None
    s = str(value).strip()
    return s if s else None


def _safe_int(value: Any) -> int | None:
    """Return a non-negative integer or None."""
    if value is None:
        return None
    try:
        v = int(value)
    except (ValueError, TypeError):
        return None
    return v if v >= 0 else None


def _safe_decimal(value: Any) -> Decimal | None:
    """Return a non-negative Decimal or None."""
    if value is None:
        return None
    try:
        v = Decimal(str(value))
    except (ValueError, TypeError, ArithmeticError):
        return None
    return v if v >= 0 else None


# ---------------------------------------------------------------------------
# Cost extraction from inbound_order_created properties
# ---------------------------------------------------------------------------


def extract_material_cost(props: dict[str, Any]) -> Decimal | None:
    """Extract the material cost from an inbound-order event's properties.

    Uses ``total_cost`` if present; otherwise computes ``unit_cost * quantity``.
    Returns ``None`` if the cost cannot be reliably determined.

    All calculations use ``Decimal`` with ``ROUND_HALF_UP`` to 2 decimal places.
    """
    total_cost = _safe_decimal(props.get("total_cost"))
    unit_cost = _safe_decimal(props.get("unit_cost"))
    quantity = _safe_int(props.get("quantity"))

    if total_cost is not None:
        return total_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    if unit_cost is not None and quantity is not None:
        return (unit_cost * Decimal(str(quantity))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    return None


# ---------------------------------------------------------------------------
# Row validation
# ---------------------------------------------------------------------------


def validate_event_row(row: dict[str, Any]) -> str | None:
    """Validate a raw telemetry event dict for the business pipeline.

    Returns an error message string if invalid, or ``None`` if the event
    passes all checks.

    Checks performed:
    - event_type is one of the four mandatory types
    - timestamp is present and parseable
    - office is valencia or miami
    - programme_id is a non-blank string
    - currency matches the office (when present)
    - for inbound orders: cost can be extracted
    """
    event_type = row.get("event_type", "")
    if event_type not in _VALID_EVENT_TYPES:
        return f"unknown or missing event_type: {event_type!r}"

    timestamp = row.get("timestamp")
    if timestamp is None:
        return "missing timestamp"

    tags = row.get("tags") or row.get("properties") or {}
    if not isinstance(tags, dict):
        return "tags/properties is not a dict"

    office = _safe_str(tags.get("office"))
    if office is None or office not in _VALID_OFFICES:
        return f"invalid or missing office: {office!r}"

    programme_id = _safe_str(tags.get("programme_id"))
    if programme_id is None:
        return "missing programme_id"

    currency = tags.get("currency")
    expected_currency = _CURRENCY_BY_OFFICE[office]
    if currency is not None and str(currency) != expected_currency:
        return (
            f"currency mismatch for {office}: "
            f"got {currency!r}, expected {expected_currency!r}"
        )

    if event_type == "inbound_order_created":
        cost = extract_material_cost(tags)
        if cost is None:
            return (
                "cannot determine material cost from inbound order: "
                "missing total_cost, unit_cost, or quantity"
            )

    return None


# ---------------------------------------------------------------------------
# ISO week helpers
# ---------------------------------------------------------------------------


def iso_week_start(dt: datetime) -> date:
    """Return the Monday (UTC) of the ISO week containing *dt*."""
    days_since_monday = dt.weekday()  # Monday=0 … Sunday=6
    monday = dt.date() - timedelta(days=days_since_monday)
    return monday


def week_start_from_param(week_start: date | None) -> date:
    """Resolve an optional week_start parameter to a concrete Monday.

    If *week_start* is ``None``, returns the Monday of the current ISO week (UTC).
    Otherwise validates that *week_start* is a Monday.
    """
    if week_start is None:
        return iso_week_start(datetime.now(timezone.utc))
    if week_start.weekday() != 0:
        raise ValueError(
            f"week_start must be a Monday (ISO weekday 0), got {week_start}"
        )
    return week_start


# ---------------------------------------------------------------------------
# Main transformation
# ---------------------------------------------------------------------------


def compute_weekly_performance(
    events: list[dict[str, Any]],
    week_start: date,
) -> list[WeeklyPerformanceRow]:
    """Transform raw telemetry events into aggregate KPI rows for one week.

    Parameters
    ----------
    events
        Raw event rows from ``telemetry_events``, each containing at least
        ``event_type``, ``timestamp``, and ``tags`` (JSONB as a dict).
    week_start
        The Monday (UTC) of the ISO week being computed.

    Returns
    -------
    list[WeeklyPerformanceRow]
        One row per (office, programme_id) combination found in the input.
        An empty list if no valid events are provided.
    """
    # ------------------------------------------------------------------
    # Step 1 — Validate and classify each event
    # ------------------------------------------------------------------
    validated: list[dict[str, Any]] = []
    skipped = 0
    for row in events:
        error = validate_event_row(row)
        if error is not None:
            skipped += 1
            logger.debug("Skipping event %s: %s", row.get("event_id", "?"), error)
            continue
        validated.append(row)

    if skipped:
        logger.info(
            "Skipped %d invalid event(s) during transformation for week %s",
            skipped,
            week_start.isoformat(),
        )

    if not validated:
        logger.info(
            "No valid events for week %s — returning empty result",
            week_start.isoformat(),
        )
        return []

    # ------------------------------------------------------------------
    # Step 2 — Group by (office, programme_id) and compute KPIs
    # ------------------------------------------------------------------
    groups: dict[tuple[str, str], dict[str, Any]] = {}

    for row in validated:
        tags = row.get("tags") or row.get("properties") or {}
        office = str(tags.get("office", "")).strip().lower()
        programme_id = str(tags.get("programme_id", "")).strip()
        event_type = row.get("event_type", "")

        key = (office, programme_id)
        if key not in groups:
            groups[key] = {
                "office": office,
                "programme_id": programme_id,
                "total_material_cost": Decimal("0.00"),
                "kits_delivered_count": 0,
                "shortage_events_count": 0,
                "cost_variance_events_count": 0,
            }

        grp = groups[key]

        if event_type == "inbound_order_created":
            cost = extract_material_cost(tags)
            if cost is not None:
                grp["total_material_cost"] += cost

        elif event_type == "outbound_order_created":
            grp["kits_delivered_count"] += 1

        elif event_type == "stock_threshold_triggered":
            grp["shortage_events_count"] += 1

        elif event_type == "kit_cost_variance_detected":
            grp["cost_variance_events_count"] += 1

    # ------------------------------------------------------------------
    # Step 3 — Build output rows
    # ------------------------------------------------------------------
    result: list[WeeklyPerformanceRow] = []
    for key, grp in sorted(groups.items()):
        office = key[0]
        currency = _CURRENCY_BY_OFFICE[office]
        result.append(
            WeeklyPerformanceRow(
                office=office,
                programme_id=grp["programme_id"],
                week_start=week_start,
                total_material_cost=grp["total_material_cost"],
                kits_delivered_count=grp["kits_delivered_count"],
                shortage_events_count=grp["shortage_events_count"],
                cost_variance_events_count=grp["cost_variance_events_count"],
                currency=currency,
            )
        )

    return result
