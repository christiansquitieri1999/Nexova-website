"""Database configuration for the Nexova inventory API."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator

from dotenv import load_dotenv
from sqlalchemy import text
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
    """Create SQLModel inventory + telemetry tables and report whether initialization ran.

    Also creates the ``reporting`` schema and the two reporting tables:
    ``reporting.weekly_office_program_performance`` and
    ``reporting.pipeline_runs``.
    """
    if engine is None:
        return False
    try:
        from models import Asset, AssetEntry, AssetExit, TelemetryEventRecord

        del Asset, AssetEntry, AssetExit, TelemetryEventRecord
        SQLModel.metadata.create_all(engine)
    except SQLAlchemyError:
        return False

    # Create the reporting schema and business-reporting tables
    try:
        with Session(engine) as session:
            session.execute(text("CREATE SCHEMA IF NOT EXISTS reporting"))

            session.execute(text("""
                CREATE TABLE IF NOT EXISTS reporting.weekly_office_program_performance (
                    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
                    office TEXT NOT NULL,
                    programme_id TEXT NOT NULL,
                    week_start DATE NOT NULL,
                    total_material_cost NUMERIC NOT NULL DEFAULT 0,
                    kits_delivered_count INTEGER NOT NULL DEFAULT 0,
                    shortage_events_count INTEGER NOT NULL DEFAULT 0,
                    cost_variance_events_count INTEGER NOT NULL DEFAULT 0,
                    currency TEXT NOT NULL,
                    computed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    UNIQUE (office, programme_id, week_start)
                )
            """))

            session.execute(text("""
                CREATE TABLE IF NOT EXISTS reporting.pipeline_runs (
                    id UUID PRIMARY KEY,
                    pipeline_name TEXT NOT NULL,
                    week_start DATE,
                    triggered_by TEXT NOT NULL DEFAULT 'scheduled',
                    status TEXT NOT NULL,
                    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    ended_at TIMESTAMPTZ,
                    events_processed INTEGER,
                    rows_upserted INTEGER,
                    error_stage TEXT,
                    error_message TEXT
                )
            """))

            session.commit()
    except SQLAlchemyError:
        # Non-fatal — reporting tables may already exist or schema may be
        # created by a migration. The pipeline will report the error when
        # it tries to use them.
        pass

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
