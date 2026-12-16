"""Telemetry ingestion and report router.

Phase 3 — real ingestion endpoint (replaces the stub).
Phase 4 — report endpoint serving operational metrics.

Key design decisions (per tech-lead brief):
- Per-event parsing: the request body is typed loosely, then each raw
  dict is validated via `TelemetryEvent.model_validate()` in a try/except
  loop. This allows partial acceptance of mixed-validity batches.
- Bulk insert: all valid events in the batch are inserted in a single
  transaction — one INSERT per batch, not per event.
- Write-only: telemetry events are immutable facts. No UPDATE or DELETE.
- Report: the analysis pipeline runs separately (analytics.py) and the
  endpoint calls it with cache — no calculation on every request.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
import json
import logging

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic.alias_generators import to_camel

from analytics import build_report, _default_window
from cache import inventory_cache as cache
from database import engine
from models import TelemetryEventRecord

logger = logging.getLogger("nexova.telemetry")

router = APIRouter(prefix="/telemetry")

# ---------------------------------------------------------------------------
# Envelope model (kept unchanged from Phase 2 — the contract)
# ---------------------------------------------------------------------------


class TelemetryEvent(BaseModel):
    """Standard event envelope for all Nexova telemetry events.

    Conforms to the schema defined in docs/telemetry/event-schemas.json.
    Every event emitted by any system component MUST conform to this shape.

    Accepts both camelCase (frontend JSON) and snake_case (backend code)
    field names via alias_generator=to_camel + populate_by_name=True.
    """

    model_config = ConfigDict(
        extra="forbid",
        alias_generator=to_camel,
        populate_by_name=True,
    )

    eventId: str = Field(
        ...,
        description="Globally unique identifier (UUID v4) for this event instance.",
    )
    timestamp: str = Field(
        ...,
        description="ISO 8601 UTC timestamp of when the event occurred. Must end with 'Z'.",
    )
    sessionId: str | None = Field(
        ...,
        description="User session identifier. Null for system-triggered events.",
    )
    userId: str | None = Field(
        ...,
        description="Internal user ID (hex 8-char). Null for anonymous or system events.",
    )
    event_type: str = Field(
        ...,
        description="Event type in entity_action format (e.g. 'inbound_order_created').",
        pattern=r"^[a-z][a-z0-9_]*_[a-z][a-z0-9_]*$",
    )
    schemaVersion: str = Field(
        ...,
        description="Semantic version of the event envelope schema (e.g. '1.0.0').",
        pattern=r"^\d+\.\d+\.\d+$",
    )
    requestId: str = Field(
        ...,
        description="Correlation ID linking frontend request to backend API call.",
        min_length=1,
    )
    source: str = Field(
        "backend-api",
        description="Component that emitted the event.",
    )
    severity: str = Field(
        "info",
        description="Event criticality: debug, info, warning, error, critical.",
    )
    environment: str = Field(
        "development",
        description="Deployment environment: development, testing, staging, production.",
    )
    properties: dict = Field(
        ...,
        description="Event-specific payload. Fields vary by event_type.",
    )


# ---------------------------------------------------------------------------
# Loose batch envelope (intentionally NOT typed as list[TelemetryEvent])
# ---------------------------------------------------------------------------


class BatchEnvelope(BaseModel):
    """Minimal envelope — typed loosely so per-event parsing controls validity."""

    events: list[dict] = Field(
        ...,
        min_length=1,
        description="One or more raw event dicts. Each is validated individually.",
    )


# ---------------------------------------------------------------------------
# Response model
# ---------------------------------------------------------------------------


class TelemetryBatchResponse(BaseModel):
    """Response returned by the real persistence endpoint."""

    received: int = Field(
        ...,
        description="Total number of events received in this batch.",
    )
    stored: int = Field(
        ...,
        description="Number of events successfully validated and persisted.",
    )
    rejected: int = Field(
        ...,
        description="Number of events that failed schema validation.",
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_timestamp(ts: str) -> datetime:
    """Parse an ISO 8601 UTC timestamp string to a datetime object."""
    # Normalise: handle both ".000Z" and fully-precise formats
    if ts.endswith("Z"):
        ts = ts[:-1] + "+00:00"
    return datetime.fromisoformat(ts)


def _event_to_record(event: TelemetryEvent) -> TelemetryEventRecord:
    """Map a validated TelemetryEvent to a TelemetryEventRecord for insert."""
    return TelemetryEventRecord(
        event_id=event.eventId,
        timestamp=_parse_timestamp(event.timestamp),
        session_id=event.sessionId,
        user_id=event.userId,
        event_type=event.event_type,
        schema_version=event.schemaVersion,
        request_id=event.requestId,
        source=event.source,
        severity=event.severity,
        environment=event.environment,
        tags=event.properties,
    )


# ---------------------------------------------------------------------------
# Endpoints (unchanged URL — only what happens inside changes)
# ---------------------------------------------------------------------------


@router.post(
    "/events",
    response_model=TelemetryBatchResponse,
    status_code=status.HTTP_200_OK,
)
def ingest_events(request: Request, payload: BatchEnvelope) -> JSONResponse:
    """Ingest a batch of telemetry events.

    Replaces the Phase 2 stub with real persistence:
    - Each raw event dict is validated against TelemetryEvent individually.
    - Valid events are bulk-inserted in a single transaction.
    - Invalid events are counted in `rejected` — the valid ones are still
      stored (partial acceptance).
    - The endpoint always returns 200 as long as the envelope itself is
      parseable.
    """
    received = len(payload.events)
    valid_records: list[TelemetryEventRecord] = []
    rejected = 0

    for raw in payload.events:
        try:
            validated = TelemetryEvent.model_validate(raw)
            valid_records.append(_event_to_record(validated))
        except ValidationError as exc:
            rejected += 1
            logger.warning(
                "Telemetry event rejected: eventId=%s errors=%s",
                raw.get("eventId", "unknown"),
                exc.errors(include_url=False),
            )

    stored = 0
    if valid_records:
        try:
            from sqlmodel import Session as S

            with S(engine) as session:
                session.add_all(valid_records)
                session.commit()
                stored = len(valid_records)
        except Exception as exc:
            logger.error(
                "Bulk insert failed — %d events lost: %s",
                len(valid_records),
                exc,
            )
            # Events were validated but not stored — count as rejected
            rejected += len(valid_records)
            stored = 0

    event_types = [
        e.get("event_type", "?") for e in payload.events
    ]
    logger.info(
        "Telemetry batch processed — received=%d stored=%d rejected=%d "
        "types=[%s]",
        received,
        stored,
        rejected,
        ", ".join(event_types[:10]),
    )

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            "received": received,
            "stored": stored,
            "rejected": rejected,
        },
    )


# ===================================================================
# Phase 4 — Telemetry Operational Report
# ===================================================================


@router.get(
    "/report",
    status_code=status.HTTP_200_OK,
)
def telemetry_report(
    start_date: str | None = Query(
        None,
        description="Start date (ISO 8601, inclusive). Default: 7 days ago.",
    ),
    end_date: str | None = Query(
        None,
        description="End date (ISO 8601, exclusive). Default: tomorrow UTC.",
    ),
    force_refresh: bool = Query(
        False,
        description="Bypass cache and recompute the report.",
    ),
) -> JSONResponse:
    """Return the telemetry operational report for the given period.

    The report is cached with a 60-second TTL.  Pass ``force_refresh=true``
    to bypass the cache and recompute from the database.

    Metrics included:
    - ``summary`` — high-level totals for the period
    - ``volume_by_day`` — event count per day per severity
    - ``volume_total_by_day`` — raw event volume per day
    - ``event_type_distribution`` — count per event type
    - ``error_rate_by_day`` — daily error/warning rate (%)
    - ``event_type_by_day`` — daily breakdown by event type
    - ``error_events_detail`` — details of error/critical events
    - ``period`` — query period boundaries
    """
    # Parse optional date parameters
    start: date | None = None
    end: date | None = None
    if start_date:
        start = date.fromisoformat(start_date)
    if end_date:
        end = date.fromisoformat(end_date)

    # Compute default window when omitted
        if start is None or end is None:
            dflt_start, dflt_end = _default_window()
            if start is None:
                start = dflt_start
            if end is None:
                end = dflt_end

    # Build a cache key that includes the date range
    cache_key = f"telemetry:report:{start or 'default'}:{end or 'default'}"

    if force_refresh:
        cache.invalidate(cache_key)

    report = cache.get(cache_key)
    if report is None:
        report = build_report(start_date=start, end_date=end)
        cache.set(cache_key, report, ttl_seconds=60)

    return JSONResponse(
        status_code=status.HTTP_200_OK,
            content=json.loads(json.dumps(report, default=str)),
    )