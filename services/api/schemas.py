"""Pydantic request and response schemas for inventory endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


AssetCategory = Literal[
    "hardware",
    "peripherals",
    "office_supplies",
    "training_materials",
]
Office = Literal["Valencia", "Miami"]


class InventorySchema(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        str_strip_whitespace=True,
    )


class AssetCreate(InventorySchema):
    name: str = Field(min_length=1, max_length=200)
    sku: str = Field(min_length=1, max_length=100)
    category: AssetCategory
    office: Office

    @field_validator("name", "sku")
    @classmethod
    def reject_blank_strings(cls, value: str) -> str:
        if not value:
            raise ValueError("Value must not be blank")
        return value


class AssetResponse(InventorySchema):
    id: int
    name: str
    sku: str
    category: AssetCategory
    office: Office
    current_stock: int


class AssetEntryCreate(InventorySchema):
    asset_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    supplier: str = Field(min_length=1, max_length=200)
    office: Office

    @field_validator("supplier")
    @classmethod
    def reject_blank_supplier(cls, value: str) -> str:
        if not value:
            raise ValueError("Supplier must not be blank")
        return value


class AssetEntryResponse(InventorySchema):
    id: int
    asset_id: int
    quantity: int
    supplier: str
    office: Office
    created_at: datetime
    user_uuid: str
    asset: AssetResponse | None = None


class AssetExitCreate(InventorySchema):
    asset_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    exit_type: Literal["allocation", "consumption"]
    assigned_to: str | None = Field(default=None, max_length=200)
    office: Office

    @field_validator("assigned_to")
    @classmethod
    def normalize_assigned_to(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def validate_assignment(self) -> "AssetExitCreate":
        if self.exit_type == "allocation":
            if self.assigned_to is None or not self.assigned_to.strip():
                raise ValueError(
                    "assigned_to is required when exit_type is 'allocation'"
                )
        elif self.assigned_to is not None:
            raise ValueError(
                "assigned_to must be null when exit_type is 'consumption'"
            )
        return self


class AssetExitResponse(InventorySchema):
    id: int
    asset_id: int
    quantity: int
    exit_type: Literal["allocation", "consumption"]
    assigned_to: str | None
    office: Office
    created_at: datetime
    user_uuid: str
    asset: AssetResponse | None = None


class InboundOrderResponse(InventorySchema):
    order_type: Literal["inbound"]
    id: int
    asset_id: int
    quantity: int
    supplier: str
    office: Office
    created_at: datetime
    user_uuid: str
    asset: AssetResponse


class OutboundOrderResponse(InventorySchema):
    order_type: Literal["outbound"]
    id: int
    asset_id: int
    quantity: int
    exit_type: Literal["allocation", "consumption"]
    assigned_to: str | None
    office: Office
    created_at: datetime
    user_uuid: str
    asset: AssetResponse
