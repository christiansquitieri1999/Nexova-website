"""Telemetry ingestion and report router.

Phase 3 -- real ingestion endpoint (replaces the stub).
Phase 2 -- report endpoint serving operational metrics from the analysis pipeline.

Key design decisions (per tech-lead brief):
- Per-event parsing: the request body is typed loosely, then each raw
  dict is validated via TelemetryEvent.model_validate() in a try/except
  loop. This allows partial acceptance of mixed-validity batches.
- Bulk insert: all valid events in the batch are inserted in a single
  transaction -- one INSERT per batch, not per event.
- Write-only: telemetry events are immutable facts. No UPDATE or DELETE.
- Report: the analysis pipeline runs separately and the endpoint calls it
  with cache -- no calculation on every request.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
import logging
import sys
from pathlib import Path

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic.alias_generators import to_camel

from database import engine
from models import TelemetryEventRecord

# Make services/ importable so we can reach telemetry.analysis
_TELEMETRY_SERVICES_DIR = Path(__file__).resolve().parents[2]
if str(_TELEMETRY_SERVICES_DIR) not in sys.path:
    sys.path.insert(0, str(_TELEMETRY_SERVICES_DIR))

from telemetry.analysis import (
    event_volume_by_office,
    event_type_composition,
    warning_event_timeline,
    order_flow_ratio,
    events_per_day,
    error_rate_by_type,
    auth_failure_rate,
)

from cache import TTLCache

logger = logging.getLogger("nexova.telemetry")

router = APIRouter(prefix="/telemetry")

# ---------------------------------------------------------------------------
# Envelope model (kept unchanged from Phase 2 -- the contract)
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
    """Minimal envelope -- typed loosely so per-event parsing controls validity."""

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
# Phase 2 -- Report cache
# ---------------------------------------------------------------------------

_report_cache = TTLCache(default_ttl_seconds=60)


# ---------------------------------------------------------------------------
# Endpoints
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
    - Invalid events are counted in rejected -- the valid ones are still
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
                "Bulk insert failed -- %d events lost: %s",
                len(valid_records),
                exc,
            )
            rejected += len(valid_records)
            stored = 0

    event_types = [
        e.get("event_type", "?") for e in payload.events
    ]
    logger.info(
        "Telemetry batch processed -- received=%d stored=%d rejected=%d "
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


# ---------------------------------------------------------------------------
# Phase 2 -- Telemetry Operational Report
# ---------------------------------------------------------------------------


@router.get(
    "/report",
    status_code=status.HTTP_200_OK,
)
def telemetry_report(
    start_date: str | None = Query(
        None,
        description="Start date (ISO 8601, inclusive). Default: 7 days ago UTC.",
    ),
    end_date: str | None = Query(
        None,
        description="End date (ISO 8601, exclusive). Default: now UTC.",
    ),
) -> JSONResponse:
    """Return the telemetry operational report for the given period.

    The report is cached with a 60-second TTL.  If the same start_date /
    end_date combination is requested within the TTL, the cached result is
    returned without recalculating.

    Response structure:
    ```json
    {
      "period": { "from": "...", "to": "..." },
      "metrics": {
        "events_per_day": [...],
        "error_rate_by_type": [...],
        ...
      }
    }
    ```
    """
    # Resolve period: caller-provided dates or defaults
    now = datetime.now(timezone.utc)
    end: date
    start: date

    if end_date:
        end = date.fromisoformat(end_date)
    else:
        end = now.date()

    if start_date:
        start = date.fromisoformat(start_date)
    else:
        start = now.date() - timedelta(days=7)

    # Build cache key from the resolved dates
    cache_key = f"telemetry:report:{start.isoformat()}:{end.isoformat()}"

    cached = _report_cache.get(cache_key)
    if cached is not None:
        logger.debug("Report cache hit for %s", cache_key)
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=cached,
        )

    logger.info(
        "Computing telemetry report for %s to %s",
        start.isoformat(),
        end.isoformat(),
    )

    # Call every metric function with the resolved dates
    metrics = {
        "events_per_day": events_per_day(start, end),
        "error_rate_by_type": error_rate_by_type(start, end),
        "event_type_composition": event_type_composition(start, end),
        "event_volume_by_office": event_volume_by_office(start, end),
        "warning_event_timeline": warning_event_timeline(start, end),
        "order_flow_ratio": order_flow_ratio(start, end),
        "auth_failure_rate": auth_failure_rate(start, end),
    }

    report = {
        "period": {
            "from": start.isoformat(),
            "to": end.isoformat(),
        },
        "metrics": metrics,
    }

    # Cache and return
    _report_cache.set(cache_key, report, ttl_seconds=60)

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content=json.loads(json.dumps(report, default=str)),
    )
