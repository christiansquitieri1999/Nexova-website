"""Focused FastAPI tests for the Nexova inventory routes."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from auth_service import UserService
from database import get_db
from models import Asset, AssetExit
from profile_service import ProfileService
from user_api import UserHandler, app


@pytest.fixture
def inventory_client() -> Iterator[tuple[TestClient, dict[str, str]]]:
    user_fd, user_path = tempfile.mkstemp(suffix=".json")
    os.close(user_fd)
    user_service = UserService(user_path)
    old_user_service = UserHandler.user_service
    old_profile_service = UserHandler.profile_service
    profile_fd, profile_path = tempfile.mkstemp(suffix=".json")
    os.close(profile_fd)
    profile_service = ProfileService(profile_path)
    UserHandler.user_service = user_service
    UserHandler.profile_service = profile_service

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    def override_get_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    registration = client.post(
        "/users",
        json={"email": "inventory@nexova.com", "password": "secret123"},
    )
    login = client.post(
        "/auth/login",
        json={"email": "inventory@nexova.com", "password": "secret123"},
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    yield client, headers

    app.dependency_overrides.clear()
    UserHandler.user_service = old_user_service
    UserHandler.profile_service = old_profile_service
    profile_service.close()
    user_service.close()
    os.unlink(profile_path)
    os.unlink(user_path)


def test_inventory_stock_is_computed_from_orders(
    inventory_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = inventory_client

    created = client.post(
        "/inventory/products",
        headers=headers,
        json={
            "name": 'Laptop 14" Business',
            "sku": "NXV-IT-001",
            "category": "hardware",
            "office": "Valencia",
        },
    )
    assert created.status_code == 201
    asset_id = created.json()["id"]

    inbound = client.post(
        "/inventory/orders/inbound",
        headers=headers,
        json={
            "asset_id": asset_id,
            "quantity": 10,
            "supplier": "TechDistrib Valencia S.L.",
            "office": "Valencia",
        },
    )
    assert inbound.status_code == 201
    assert inbound.json()["user_uuid"]

    outbound = client.post(
        "/inventory/orders/outbound",
        headers=headers,
        json={
            "asset_id": asset_id,
            "quantity": 3,
            "exit_type": "allocation",
            "assigned_to": "Employee IT-042",
            "office": "Valencia",
        },
    )
    assert outbound.status_code == 201

    products = client.get("/inventory/products", headers=headers)
    assert products.status_code == 200
    assert products.json()[0]["current_stock"] == 7

    history = client.get("/inventory/orders", headers=headers)
    assert history.status_code == 200
    entries = history.json()
    assert len(entries) == 2
    assert {entry["order_type"] for entry in entries} == {"inbound", "outbound"}
    for entry in entries:
        assert set(entry["asset"]) == {"name", "sku"}
        assert "asset_id" not in entry
        assert "office" not in entry
        assert "current_stock" not in entry["asset"]


def test_outbound_order_rejects_insufficient_stock(
    inventory_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = inventory_client
    created = client.post(
        "/inventory/products",
        headers=headers,
        json={
            "name": "A4 paper ream",
            "sku": "NXV-OFF-001",
            "category": "office_supplies",
            "office": "Valencia",
        },
    )
    asset_id = created.json()["id"]

    response = client.post(
        "/inventory/orders/outbound",
        headers=headers,
        json={
            "asset_id": asset_id,
            "quantity": 1,
            "exit_type": "consumption",
            "assigned_to": None,
            "office": "Valencia",
        },
    )
    assert response.status_code == 400
    assert "Insufficient stock for asset 'A4 paper ream'. Available: 0" in (
        response.json()["detail"]
    )


def test_outbound_order_returns_exact_insufficient_stock_message(
    inventory_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = inventory_client
    created = client.post(
        "/inventory/products",
        headers=headers,
        json={
            "name": "USB-C Hub",
            "sku": "NXV-PER-002",
            "category": "peripherals",
            "office": "Miami",
        },
    )
    assert created.status_code == 201

    client.post(
        "/inventory/orders/inbound",
        headers=headers,
        json={
            "asset_id": created.json()["id"],
            "quantity": 4,
            "supplier": "TechDistrib Valencia S.L.",
            "office": "Miami",
        },
    )

    response = client.post(
        "/inventory/orders/outbound",
        headers=headers,
        json={
            "asset_id": created.json()["id"],
            "quantity": 5,
            "exit_type": "consumption",
            "assigned_to": None,
            "office": "Miami",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Insufficient stock for asset 'USB-C Hub'. "
        "Available: 4, requested: 5."
    )


@pytest.mark.parametrize(
    "payload",
    [
        {
            "quantity": 1,
            "exit_type": "allocation",
            "assigned_to": None,
            "office": "Valencia",
        },
        {
            "quantity": 1,
            "exit_type": "consumption",
            "assigned_to": "Employee IT-042",
            "office": "Miami",
        },
    ],
)
def test_exit_assignment_validation(
    inventory_client: tuple[TestClient, dict[str, str]],
    payload: dict[str, object],
) -> None:
    client, headers = inventory_client
    created = client.post(
        "/inventory/products",
        headers=headers,
        json={
            "name": "USB-C Hub",
            "sku": "NXV-PER-002",
            "category": "peripherals",
            "office": "Miami",
        },
    )
    asset_id = created.json()["id"]

    response = client.post(
        "/inventory/orders/outbound",
        headers=headers,
        json={"asset_id": asset_id, **payload},
    )
    assert response.status_code == 422


def test_orm_rejects_invalid_category_and_exit_assignment() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    with Session(engine) as session:
        with pytest.raises(IntegrityError):
            session.add(
                Asset(
                    name="Invalid category",
                    sku="NXV-INVALID-001",
                    category="invalid_category",
                    office="Valencia",
                )
            )
            session.commit()


@pytest.mark.parametrize(
    ("payload", "expected_field"),
    [
        (
            {
                "quantity": "10",
                "supplier": "TechDistrib Valencia",
                "office": "Valencia",
            },
            "quantity",
        ),
        (
            {
                "quantity": True,
                "supplier": "TechDistrib Valencia",
                "office": "Valencia",
            },
            "quantity",
        ),
        (
            {
                "quantity": 10,
                "supplier": " ",
                "office": "Valencia",
            },
            "supplier",
        ),
    ],
)
def test_inbound_schema_rejects_invalid_types_and_blank_values(
    inventory_client: tuple[TestClient, dict[str, str]],
    payload: dict[str, object],
    expected_field: str,
) -> None:
    del expected_field
    client, headers = inventory_client
    created = client.post(
        "/inventory/products",
        headers=headers,
        json={
            "name": "Laptop",
            "sku": "NXV-IT-001",
            "category": "hardware",
            "office": "Valencia",
        },
    )
    asset_id = created.json()["id"]

    response = client.post(
        "/inventory/orders/inbound",
        headers=headers,
        json={"asset_id": asset_id, **payload},
    )
    assert response.status_code == 422


def test_asset_schema_rejects_extra_fields(
    inventory_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = inventory_client
    response = client.post(
        "/inventory/products",
        headers=headers,
        json={
            "name": "Laptop",
            "sku": "NXV-IT-001",
            "category": "hardware",
            "office": "Valencia",
            "current_stock": 999,
        },
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/inventory/products", None),
        ("POST", "/inventory/products", {}),
        ("GET", "/inventory/products/1", None),
        ("POST", "/inventory/orders/inbound", {}),
        ("POST", "/inventory/orders/outbound", {}),
        ("GET", "/inventory/orders", None),
    ],
)
def test_inventory_routes_require_authentication(
    inventory_client: tuple[TestClient, dict[str, str]],
    method: str,
    path: str,
    body: dict[str, object] | None,
) -> None:
    client, _headers = inventory_client
    response = client.request(method, path, json=body)
    assert response.status_code == 401


def test_orm_rejects_exit_assignment_without_assignee() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    with Session(engine) as session:
        asset = Asset(
            name="Laptop",
            sku="NXV-IT-001",
            category="hardware",
            office="Valencia",
        )
        session.add(asset)
        session.commit()
        session.refresh(asset)

        with pytest.raises(IntegrityError):
            session.add(
                AssetExit(
                    asset_id=int(asset.id),
                    quantity=1,
                    exit_type="allocation",
                    assigned_to=None,
                    office="Valencia",
                    user_uuid="tinydb-user",
                )
            )
            session.commit()
