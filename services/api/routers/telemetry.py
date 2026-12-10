"""Telemetry ingestion router — Phase 2 stub endpoint.

This endpoint is temporary and for verification purposes only.
Its only purpose is to let you check that the payload arrives
with the correct format.

Phase 3 will replace it with real validation + persistence in Supabase.
"""

from __future__ import annotations

import os
import logging

from fastapi import APIRouter, status
from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger("nexova.telemetry")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

TELEMETRY_ENDPOINT = os.getenv(
    "TELEMETRY_ENDPOINT",
    "http://127.0.0.1:8002/telemetry/events",
)

router = APIRouter(prefix="/telemetry")

# ---------------------------------------------------------------------------
# Envelope model
# ---------------------------------------------------------------------------


class TelemetryEvent(BaseModel):
    """Standard event envelope for all Nexova telemetry events.

    Conforms to the schema defined in docs/telemetry/event-schemas.json.
    Every event emitted by any system component MUST conform to this shape.
    This model is designed to be reused as-is in Phase 3 (real persistence).
    """

    model_config = ConfigDict(extra="forbid")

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


class TelemetryBatchRequest(BaseModel):
    """Wrapper for a batch of telemetry events sent from the frontend."""

    events: list[TelemetryEvent] = Field(
        ...,
        min_length=1,
        description="One or more telemetry events to ingest.",
    )


class TelemetryBatchResponse(BaseModel):
    """Response returned by the stub endpoint."""

    received: int = Field(
        ...,
        description="Number of events successfully received in this batch.",
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/events",
    response_model=TelemetryBatchResponse,
    status_code=status.HTTP_200_OK,
)
def ingest_events(payload: TelemetryBatchRequest) -> TelemetryBatchResponse:
    """Ingest a batch of telemetry events.

    Phase 2 (stub): validates the request format, logs the events,
    and returns 200 OK without persisting anything.

    Phase 3: this same endpoint will validate against per-event schema
    rules and persist events to Supabase.
    """
    count = len(payload.events)
    event_types = [e.event_type for e in payload.events]

    logger.info(
        "Telemetry batch received — %d event(s): %s",
        count,
        ", ".join(event_types),
    )

    for event in payload.events:
        logger.debug(
            "  [%s] eventId=%s userId=%s sessionId=%s",
            event.event_type,
            event.eventId,
            event.userId,
            event.sessionId,
        )

    return TelemetryBatchResponse(received=count)