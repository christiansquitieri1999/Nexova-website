"""SQLModel ORM models for Nexova inventory and telemetry data."""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, Index
from sqlmodel import Field, SQLModel
from sqlalchemy.dialects.postgresql import JSONB


class Asset(SQLModel, table=True):
    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint(
            "category IN ('hardware', 'peripherals', 'office_supplies', 'training_materials')",
            name="ck_assets_category",
        ),
        CheckConstraint(
            "office IN ('Valencia', 'Miami')",
            name="ck_assets_office",
        ),
        CheckConstraint("length(trim(name)) > 0", name="ck_assets_name"),
        CheckConstraint("length(trim(sku)) > 0", name="ck_assets_sku"),
    )

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True, min_length=1, max_length=200)
    sku: str = Field(index=True, unique=True, min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=50)
    office: str = Field(min_length=1, max_length=50)


class AssetEntry(SQLModel, table=True):
    __tablename__ = "asset_entries"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_asset_entries_quantity"),
        CheckConstraint(
            "office IN ('Valencia', 'Miami')",
            name="ck_asset_entries_office",
        ),
        CheckConstraint(
            "length(trim(supplier)) > 0",
            name="ck_asset_entries_supplier",
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    asset_id: int = Field(foreign_key="assets.id", index=True)
    quantity: int = Field(gt=0)
    supplier: str = Field(min_length=1, max_length=200)
    office: str = Field(min_length=1, max_length=50)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    user_uuid: str = Field(min_length=1, max_length=200)


class TelemetryEventRecord(SQLModel, table=True):
    """Telemetry event storage table — write-only, immutable.

    Each row maps one validated TelemetryEvent envelope to a fixed-column
    row. The `properties` dict is stored in the `tags` JSONB column so that
    analytical queries can filter on any business dimension (office,
    product_id, programme_id, etc.) without schema changes.

    Invariants:
    - Write-only: never updated or deleted after insertion.
    - The fixed columns support the analytical queries of the next project.
    - `tags` stores the envelope `properties` object (allowlist keys only).
    """

    __tablename__ = "telemetry_events"  # type: ignore[assignment]
    __table_args__ = (
        Index("idx_telemetry_timestamp", "timestamp"),
        Index("idx_telemetry_event_type", "event_type"),
        Index("idx_telemetry_tags", "tags", postgresql_using="gin"),
    )

    id: int | None = Field(default=None, primary_key=True)
    event_id: str = Field(
        sa_column_kwargs={"unique": True, "nullable": False},
        description="Globally unique event identifier (UUID v4).",
    )
    timestamp: datetime = Field(
        nullable=False,
        index=False,
        description="When the event occurred (ISO 8601 UTC).",
    )
    session_id: str | None = Field(
        default=None, nullable=True, max_length=100
    )
    user_id: str | None = Field(
        default=None, nullable=True, max_length=100
    )
    event_type: str = Field(
        nullable=False, max_length=100,
        description="Event type in entity_action format.",
    )
    schema_version: str = Field(
        nullable=False, max_length=20,
        description="Semantic version of the event envelope schema.",
    )
    request_id: str = Field(
        nullable=False, max_length=100,
        description="Correlation ID linking frontend to backend.",
    )
    source: str = Field(
        nullable=False, max_length=50, default="backend-api",
    )
    severity: str = Field(
        nullable=False, max_length=20, default="info",
    )
    environment: str = Field(
        nullable=False, max_length=20, default="development",
    )
    tags: dict = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, server_default="{}"),
        description="Event-specific properties stored as JSONB.",
    )


class AssetExit(SQLModel, table=True):
    __tablename__ = "asset_exits"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_asset_exits_quantity"),
        CheckConstraint(
            "exit_type IN ('allocation', 'consumption')",
            name="ck_asset_exits_exit_type",
        ),
        CheckConstraint(
            "(exit_type = 'allocation' AND assigned_to IS NOT NULL "
            "AND length(trim(assigned_to)) > 0) "
            "OR (exit_type = 'consumption' AND assigned_to IS NULL)",
            name="ck_asset_exits_assignment",
        ),
        CheckConstraint(
            "office IN ('Valencia', 'Miami')",
            name="ck_asset_exits_office",
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    asset_id: int = Field(foreign_key="assets.id", index=True)
    quantity: int = Field(gt=0)
    exit_type: str = Field(min_length=1, max_length=50)
    assigned_to: str | None = Field(default=None, max_length=200)
    office: str = Field(min_length=1, max_length=50)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    user_uuid: str = Field(min_length=1, max_length=200)
