"""Inventory API routes backed by SQLModel and Supabase."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, func, select

from auth import get_current_user
from cache import inventory_cache
from database import get_db
from models import Asset, AssetEntry, AssetExit
from schemas import (
    API_ERROR_RESPONSES,
    AssetCreate,
    AssetEntryCreate,
    AssetEntryResponse,
    AssetExitCreate,
    AssetExitResponse,
    AssetResponse,
    InboundOrderHistoryResponse,
    OutboundOrderHistoryResponse,
)


router = APIRouter(prefix="/inventory")


# ------------------------------------------------------------------
# Cache helpers
# ------------------------------------------------------------------

_CACHE_PREFIX = "inventory:"


def _cache_key(path: str) -> str:
    """Build a namespaced cache key for an inventory endpoint path."""
    return f"{_CACHE_PREFIX}{path}"


def _invalidate_products() -> None:
    """Invalidate all cached product-related responses.

    Called after any write operation that changes stock data:
    product creation, inbound/outbound orders.
    """
    inventory_cache.invalidate_prefix(_CACHE_PREFIX)


def _auth_user_uuid(request: Request) -> str:
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Send a valid JWT Bearer token.",
        )

    token = authorization[len("Bearer ") :].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Send a valid JWT Bearer token.",
        )

    from user_api import UserHandler

    user = get_current_user(token, UserHandler.user_service)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Send a valid JWT Bearer token.",
        )
    return str(user["id"])


def _stock_maps(session: Session) -> tuple[dict[int, int], dict[int, int]]:
    entries = session.exec(
        select(AssetEntry.asset_id, func.coalesce(func.sum(AssetEntry.quantity), 0))
        .group_by(AssetEntry.asset_id)
    ).all()
    exits = session.exec(
        select(AssetExit.asset_id, func.coalesce(func.sum(AssetExit.quantity), 0))
        .group_by(AssetExit.asset_id)
    ).all()
    return (
        {int(asset_id): int(quantity) for asset_id, quantity in entries},
        {int(asset_id): int(quantity) for asset_id, quantity in exits},
    )


def _asset_response(asset: Asset, session: Session) -> AssetResponse:
    entry_map, exit_map = _stock_maps(session)
    asset_id = int(asset.id)
    return AssetResponse(
        id=asset_id,
        name=asset.name,
        sku=asset.sku,
        category=asset.category,
        office=asset.office,
        current_stock=entry_map.get(asset_id, 0) - exit_map.get(asset_id, 0),
    )


@router.get("/products", response_model=list[AssetResponse], responses=API_ERROR_RESPONSES)
def list_products(
    session: Session = Depends(get_db),
    user_uuid: str = Depends(_auth_user_uuid),
) -> list[AssetResponse]:
    del user_uuid
    key = _cache_key("products")
    cached = inventory_cache.get(key)
    if cached is not None:
        return cached

    assets = session.exec(select(Asset).order_by(Asset.id)).all()
    entry_map, exit_map = _stock_maps(session)
    result = [
        AssetResponse(
            id=int(asset.id),
            name=asset.name,
            sku=asset.sku,
            category=asset.category,
            office=asset.office,
            current_stock=entry_map.get(int(asset.id), 0)
            - exit_map.get(int(asset.id), 0),
        )
        for asset in assets
    ]
    inventory_cache.set(key, result)
    return result


@router.post(
    "/products",
    response_model=AssetResponse,
    status_code=status.HTTP_201_CREATED,
    responses=API_ERROR_RESPONSES,
)
def create_product(
    payload: AssetCreate,
    session: Session = Depends(get_db),
    user_uuid: str = Depends(_auth_user_uuid),
) -> AssetResponse:
    del user_uuid
    asset = Asset.model_validate(payload.model_dump())
    session.add(asset)
    try:
        session.commit()
        session.refresh(asset)
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"An asset with SKU '{payload.sku}' already exists.",
        ) from error

    _invalidate_products()
    return _asset_response(asset, session)


@router.get("/products/{asset_id}", response_model=AssetResponse, responses=API_ERROR_RESPONSES)
def get_product(
    asset_id: int,
    session: Session = Depends(get_db),
    user_uuid: str = Depends(_auth_user_uuid),
) -> AssetResponse:
    del user_uuid
    key = _cache_key(f"products/{asset_id}")
    cached = inventory_cache.get(key)
    if cached is not None:
        return cached

    asset = session.get(Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")

    entry_map, exit_map = _stock_maps(session)
    current_stock = entry_map.get(asset_id, 0) - exit_map.get(asset_id, 0)

    result = AssetResponse(
        id=asset_id,
        name=asset.name,
        sku=asset.sku,
        category=asset.category,
        office=asset.office,
        current_stock=current_stock,
    )
    inventory_cache.set(key, result)
    return result


@router.post(
    "/orders/inbound",
    response_model=AssetEntryResponse,
    status_code=status.HTTP_201_CREATED,
    responses=API_ERROR_RESPONSES,
)
def create_inbound_order(
    payload: AssetEntryCreate,
    session: Session = Depends(get_db),
    user_uuid: str = Depends(_auth_user_uuid),
) -> AssetEntryResponse:
    asset = session.exec(
        select(Asset).where(Asset.id == payload.asset_id).with_for_update()
    ).first()
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")

    entry = AssetEntry.model_validate(
        payload.model_dump() | {"user_uuid": user_uuid}
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)

    _invalidate_products()
    return AssetEntryResponse.model_validate(
        entry.model_dump() | {"asset": _asset_response(asset, session).model_dump()}
    )


@router.post(
    "/orders/outbound",
    response_model=AssetExitResponse,
    status_code=status.HTTP_201_CREATED,
    responses=API_ERROR_RESPONSES,
)
def create_outbound_order(
    payload: AssetExitCreate,
    session: Session = Depends(get_db),
    user_uuid: str = Depends(_auth_user_uuid),
) -> AssetExitResponse:
    asset = session.exec(
        select(Asset).where(Asset.id == payload.asset_id).with_for_update()
    ).first()
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")

    entry_map, exit_map = _stock_maps(session)
    available = entry_map.get(asset.id, 0) - exit_map.get(asset.id, 0)
    if payload.quantity > available:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Insufficient stock for asset '{asset.name}'. "
                f"Available: {available}, requested: {payload.quantity}."
            ),
        )

    asset_exit = AssetExit.model_validate(
        payload.model_dump() | {"user_uuid": user_uuid}
    )
    session.add(asset_exit)
    session.commit()
    session.refresh(asset_exit)

    _invalidate_products()
    return AssetExitResponse.model_validate(
        asset_exit.model_dump()
        | {"asset": _asset_response(asset, session).model_dump()}
    )


@router.get(
    "/orders",
    response_model=list[InboundOrderHistoryResponse | OutboundOrderHistoryResponse],
    responses=API_ERROR_RESPONSES,
)
def list_orders(
    session: Session = Depends(get_db),
    user_uuid: str = Depends(_auth_user_uuid),
) -> list[dict[str, Any]]:
    del user_uuid
    key = _cache_key("orders")
    cached = inventory_cache.get(key)
    if cached is not None:
        return cached

    entry_rows = session.exec(
        select(AssetEntry, Asset).join(Asset, AssetEntry.asset_id == Asset.id)
        .order_by(AssetEntry.created_at.desc(), AssetEntry.id.desc())
    ).all()
    exit_rows = session.exec(
        select(AssetExit, Asset).join(Asset, AssetExit.asset_id == Asset.id)
        .order_by(AssetExit.created_at.desc(), AssetExit.id.desc())
    ).all()

    orders: list[dict[str, Any]] = []
    for entry, asset in entry_rows:
        orders.append(
            {
                "order_type": "inbound",
                "id": entry.id,
                "quantity": entry.quantity,
                "supplier": entry.supplier,
                "created_at": entry.created_at,
                "user_uuid": entry.user_uuid,
                "asset": {
                    "name": asset.name,
                    "sku": asset.sku,
                },
            }
        )
    for asset_exit, asset in exit_rows:
        orders.append(
            {
                "order_type": "outbound",
                "id": asset_exit.id,
                "quantity": asset_exit.quantity,
                "exit_type": asset_exit.exit_type,
                "assigned_to": asset_exit.assigned_to,
                "created_at": asset_exit.created_at,
                "user_uuid": asset_exit.user_uuid,
                "asset": {
                    "name": asset.name,
                    "sku": asset.sku,
                },
            }
        )

    result = sorted(
        orders,
        key=lambda order: order["created_at"],
        reverse=True,
    )
    inventory_cache.set(key, result)
    return result
