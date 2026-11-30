"""SQLModel ORM models for Nexova inventory data."""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import CheckConstraint
from sqlmodel import Field, SQLModel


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
