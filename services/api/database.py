"""Database configuration for the Nexova inventory API."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator

from dotenv import load_dotenv
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import SQLModel, Session, create_engine
from sqlmodel import select


load_dotenv(Path(__file__).resolve().parent / ".env")

DATABASE_URL = (
    os.environ.get("DATABASE_URL")
    or os.environ.get("SUPABASE_DATABASE_URL")
    or ""
).strip()

if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://",
        "postgresql+psycopg2://",
        1,
    )
elif DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://",
        "postgresql+psycopg2://",
        1,
    )

engine = (
    create_engine(DATABASE_URL, pool_pre_ping=True)
    if DATABASE_URL
    else None
)


def init_db() -> bool:
    """Create SQLModel inventory + telemetry tables and report whether initialization ran."""
    if engine is None:
        return False
    try:
        from models import Asset, AssetEntry, AssetExit, TelemetryEventRecord

        del Asset, AssetEntry, AssetExit, TelemetryEventRecord
        SQLModel.metadata.create_all(engine)
    except SQLAlchemyError:
        return False
    return True


def get_db() -> Iterator[Session]:
    """Yield a Supabase-backed SQLModel session."""
    if engine is None:
        raise RuntimeError("DATABASE_URL must be configured")
    with Session(engine) as session:
        yield session


def seed_inventory() -> bool:
    """Seed Nexova inventory data once, when a Supabase connection is available."""
    if engine is None:
        return False

    from models import Asset, AssetEntry, AssetExit

    seed_assets = [
        {
            "name": 'Laptop 14" Business',
            "sku": "NXV-IT-001",
            "category": "hardware",
            "office": "Valencia",
        },
        {
            "name": 'Laptop 14" Business',
            "sku": "NXV-IT-002",
            "category": "hardware",
            "office": "Miami",
        },
        {
            "name": "Ergonomic mouse",
            "sku": "NXV-PER-001",
            "category": "peripherals",
            "office": "Valencia",
        },
        {
            "name": "USB-C Hub",
            "sku": "NXV-PER-002",
            "category": "peripherals",
            "office": "Miami",
        },
        {
            "name": "A4 paper ream",
            "sku": "NXV-OFF-001",
            "category": "office_supplies",
            "office": "Valencia",
        },
        {
            "name": "Leadership training workbook",
            "sku": "NXV-TRN-001",
            "category": "training_materials",
            "office": "Valencia",
        },
    ]

    with Session(engine) as session:
        for seed in seed_assets:
            existing = session.exec(
                select(Asset).where(Asset.sku == seed["sku"])
            ).first()
            if existing is None:
                session.add(Asset.model_validate(seed))
        session.commit()

        assets_by_sku = {
            asset.sku: asset
            for asset in session.exec(select(Asset)).all()
        }

        entry_specs = [
            ("NXV-IT-001", 10, "TechDistrib Valencia S.L."),
            ("NXV-IT-001", 5, "TechDistrib Valencia S.L."),
            ("NXV-PER-001", 20, "Office Depot Valencia"),
            ("NXV-OFF-001", 50, "Office Depot Valencia"),
        ]
        for sku, quantity, supplier in entry_specs:
            asset = assets_by_sku.get(sku)
            if asset is None:
                continue
            already_seeded = session.exec(
                select(AssetEntry).where(
                    AssetEntry.asset_id == asset.id,
                    AssetEntry.quantity == quantity,
                    AssetEntry.supplier == supplier,
                )
            ).first()
            if already_seeded is None:
                session.add(
                    AssetEntry(
                        asset_id=int(asset.id),
                        quantity=quantity,
                        supplier=supplier,
                        office=asset.office,
                        user_uuid="seed-manager",
                    )
                )

        session.commit()

        exit_specs = [
            ("NXV-IT-001", 2, "allocation", "Employee IT-042"),
            ("NXV-OFF-001", 10, "consumption", None),
            ("NXV-PER-001", 3, "allocation", "Employee OPS-017"),
        ]
        for sku, quantity, exit_type, assigned_to in exit_specs:
            asset = assets_by_sku.get(sku)
            if asset is None:
                continue
            already_seeded = session.exec(
                select(AssetExit).where(
                    AssetExit.asset_id == asset.id,
                    AssetExit.quantity == quantity,
                    AssetExit.exit_type == exit_type,
                )
            ).first()
            if already_seeded is None:
                session.add(
                    AssetExit(
                        asset_id=int(asset.id),
                        quantity=quantity,
                        exit_type=exit_type,
                        assigned_to=assigned_to,
                        office=asset.office,
                        user_uuid="seed-manager",
                    )
                )
        session.commit()
    return True
