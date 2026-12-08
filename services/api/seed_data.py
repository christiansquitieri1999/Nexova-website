#!/usr/bin/env python3
"""CLI seeder for Nexova inventory data with realistic, varied data.

Usage:
    python seed_data.py                       # seed default ~500 rows
    python seed_data.py --rows 2000           # seed ~2000 rows
    python seed_data.py --dry-run             # print counts without seeding
    python seed_data.py --reset               # truncate existing seed data first

Generates:
    - 20+ assets with realistic names (laptops, monitors, cables, chairs, etc.)
    - Hundreds of inbound orders from varied suppliers with varied quantities
    - Hundreds of outbound orders (allocations + consumptions) across dates
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Ensure the API package is importable
sys.path.insert(0, str(Path(__file__).resolve().parent))

from database import engine, init_db
from models import Asset, AssetEntry, AssetExit
from sqlmodel import Session, select, func


# ---------------------------------------------------------------------------
# Data pools — realistic, varied values
# ---------------------------------------------------------------------------

ASSET_TEMPLATES = [
    # (name, sku_prefix, category, office, variants)
    # NOTE: _generate_sku() prepends "NXV-" to the prefix.
    (r'Laptop 14" Business', "IT", "hardware", "Valencia", 3),
    (r'Laptop 14" Business', "IT", "hardware", "Miami", 3),
    (r'Laptop 16" Pro', "IT", "hardware", "Valencia", 2),
    (r'Laptop 16" Pro', "IT", "hardware", "Miami", 2),
    (r'Docking Station USB-C', "PER", "peripherals", "Valencia", 1),
    (r'Docking Station USB-C', "PER", "peripherals", "Miami", 1),
    ("Ergonomic Mouse", "PER", "peripherals", "Valencia", 2),
    ("Ergonomic Mouse", "PER", "peripherals", "Miami", 2),
    ("Mechanical Keyboard", "PER", "peripherals", "Valencia", 1),
    ("Mechanical Keyboard", "PER", "peripherals", "Miami", 1),
    ('Monitor 27" 4K', "PER", "peripherals", "Valencia", 2),
    ('Monitor 27" 4K', "PER", "peripherals", "Miami", 2),
    ("Webcam HD", "PER", "peripherals", "Valencia", 1),
    ("Webcam HD", "PER", "peripherals", "Miami", 1),
    ("USB-C HDMI Cable 2m", "PER", "peripherals", "Valencia", 1),
    ("USB-C HDMI Cable 2m", "PER", "peripherals", "Miami", 1),
    ("A4 Paper Ream 500 sheets", "OFF", "office_supplies", "Valencia", 3),
    ("A4 Paper Ream 500 sheets", "OFF", "office_supplies", "Miami", 3),
    ("Stapler Heavy Duty", "OFF", "office_supplies", "Valencia", 1),
    ("Stapler Heavy Duty", "OFF", "office_supplies", "Miami", 1),
    ("Whiteboard Markers Pack 12", "OFF", "office_supplies", "Valencia", 1),
    ("Whiteboard Markers Pack 12", "OFF", "office_supplies", "Miami", 1),
    ("Leadership Training Workbook", "TRN", "training_materials", "Valencia", 2),
    ("Leadership Training Workbook", "TRN", "training_materials", "Miami", 1),
    ("Agile-Scrum Guide", "TRN", "training_materials", "Valencia", 1),
    ("Agile-Scrum Guide", "TRN", "training_materials", "Miami", 1),
    ("Notebook A5 Premium", "OFF", "office_supplies", "Valencia", 2),
    ("Notebook A5 Premium", "OFF", "office_supplies", "Miami", 2),
    ("Standing Desk Electric", "HDW", "hardware", "Valencia", 1),
    ("Standing Desk Electric", "HDW", "hardware", "Miami", 1),
    ("Office Chair Ergonomic", "HDW", "hardware", "Valencia", 1),
    ("Office Chair Ergonomic", "HDW", "hardware", "Miami", 1),
    ("Headset Noise-Cancelling", "PER", "peripherals", "Valencia", 2),
    ("Headset Noise-Cancelling", "PER", "peripherals", "Miami", 2),
]

SUPPLIERS = [
    "TechDistrib Valencia S.L.",
    "Office Depot Valencia",
    "Miami Tech Supply Inc.",
    "Global Office Solutions",
    "EuroPeripherals GmbH",
    "DMR Logistics EU",
    "Pacific Rim Hardware Co.",
    "IBTech Solutions",
    "OfficeMax Pro",
    "FurnitureCorp International",
    "EcoSupplies Ltd.",
    "Training Materials Direct",
]

USERS = [
    "user-admins-001",
    "user-admins-002",
    "user-ops-003",
    "user-ops-004",
    "user-warehouse-005",
    "user-warehouse-006",
]

EMPLOYEES = [
    "Employee IT-042", "Employee IT-101", "Employee IT-203",
    "Employee OPS-017", "Employee OPS-088", "Employee OPS-122",
    "Employee HR-003", "Employee HR-015", "Employee FIN-007",
    "Employee MKT-011", "Employee MKT-034", "Employee SALES-009",
    "Employee SALES-055", "Employee ENG-001", "Employee ENG-042",
    "Employee ENG-099", "Employee DS-003", "Employee DS-007",
]


def _generate_sku(index: int, prefix: str) -> str:
    return f"NXV-{prefix}-{index:03d}"


def _random_date_back(days_back: int) -> datetime:
    """Return a random datetime within the last *days_back* days."""
    now = datetime.now(timezone.utc)
    offset = random.random() * days_back * 86400  # seconds
    return now - timedelta(seconds=offset)


def seed_inventory_data(
    session: Session,
    total_entries: int = 500,
    total_exits: int = 500,
    dry_run: bool = False,
    reset: bool = False,
) -> dict[str, int]:
    """Seed inventory tables with realistic data.

    Returns dict with counts of created rows.
    """
    counts: dict[str, int] = {"assets": 0, "entries": 0, "exits": 0}

    if reset and not dry_run:
        session.exec(AssetExit.__table__.delete())  # type: ignore[arg-type]
        session.exec(AssetEntry.__table__.delete())  # type: ignore[arg-type]
        session.exec(Asset.__table__.delete())  # type: ignore[arg-type]
        session.commit()
        print("  [reset] All inventory tables truncated.")

    # ---- Assets ----
    existing_assets = session.exec(select(Asset)).all()
    existing_sku_map = {a.sku: a for a in existing_assets}

    new_assets = []
    for i, (name, prefix, category, office, variants) in enumerate(ASSET_TEMPLATES):
        for v in range(variants):
            sku = _generate_sku(i * 10 + v + 1, prefix)
            if sku in existing_sku_map:
                continue
            label = f"{name}" + (f" (var {v+1})" if variants > 1 else "")
            new_assets.append(
                Asset(
                    name=label,
                    sku=sku,
                    category=category,
                    office=office,
                )
            )

    if not dry_run:
        for a in new_assets:
            session.add(a)
        session.commit()
    counts["assets"] = len(existing_assets) + len(new_assets)

    # Reload all assets
    all_assets = session.exec(select(Asset)).all()
    asset_ids_by_sku = {a.sku: int(a.id) for a in all_assets}
    asset_ids = list(asset_ids_by_sku.values())

    if not asset_ids:
        print("  [warn] No assets available — cannot seed orders.")
        return counts

    if dry_run:
        print(f"  [dry-run] Would create assets: {counts['assets']} total, entries: {total_entries}, exits: {total_exits}")
        return counts

    # ---- Inbound entries (asset_entries) ----
    existing_entry_count = session.exec(
        select(func.count(AssetEntry.id))
    ).one()

    entries_to_add = []
    for _ in range(total_entries):
        asset_id = random.choice(asset_ids)
        quantity = random.choices(
            population=[1, 2, 3, 5, 10, 15, 20, 25, 50, 100],
            weights=[15, 15, 10, 15, 15, 8, 8, 5, 5, 4],
            k=1,
        )[0]
        supplier = random.choice(SUPPLIERS)
        # Pick the same office as the asset
        asset_obj = next(a for a in all_assets if int(a.id) == asset_id)
        office = asset_obj.office
        user = random.choice(USERS)
        created_at = _random_date_back(180)  # within last 6 months

        entries_to_add.append(
            AssetEntry(
                asset_id=asset_id,
                quantity=quantity,
                supplier=supplier,
                office=office,
                user_uuid=user,
                created_at=created_at,
            )
        )

    # Bulk insert in batches of 200
    for i in range(0, len(entries_to_add), 200):
        batch = entries_to_add[i : i + 200]
        session.add_all(batch)
        session.commit()

    counts["entries"] = existing_entry_count + len(entries_to_add)
    print(f"  [entries] Added {len(entries_to_add)} inbound rows -> {counts['entries']} total")

    # ---- Outbound entries (asset_exits) ----
    # Build a simple stock model so we don't over-allocate
    stock: dict[int, int] = {}
    all_entries_in_db = session.exec(select(AssetEntry)).all()
    for e in all_entries_in_db:
        stock[e.asset_id] = stock.get(e.asset_id, 0) + e.quantity

    exits_to_add = []
    for _ in range(total_exits):
        asset_id = random.choice(asset_ids)
        available = stock.get(asset_id, 0)
        if available <= 0:
            continue

        max_qty = min(available, 50)
        quantity = random.choices(
            population=list(range(1, max_qty + 1)) if max_qty > 0 else [1],
            k=1,
        )[0]
        if quantity <= 0:
            continue

        exit_type = random.choices(
            population=["allocation", "consumption"],
            weights=[70, 30],
            k=1,
        )[0]
        assigned_to = random.choice(EMPLOYEES) if exit_type == "allocation" else None
        asset_obj = next(a for a in all_assets if int(a.id) == asset_id)
        office = asset_obj.office
        user = random.choice(USERS)
        created_at = _random_date_back(180)

        stock[asset_id] -= quantity

        exits_to_add.append(
            AssetExit(
                asset_id=asset_id,
                quantity=quantity,
                exit_type=exit_type,
                assigned_to=assigned_to,
                office=office,
                user_uuid=user,
                created_at=created_at,
            )
        )

    for i in range(0, len(exits_to_add), 200):
        batch = exits_to_add[i : i + 200]
        session.add_all(batch)
        session.commit()

    existing_exit_count = session.exec(
        select(func.count(AssetExit.id))
    ).one()
    counts["exits"] = existing_exit_count
    print(f"  [exits] Added {len(exits_to_add)} outbound rows -> {counts['exits']} total")

    return counts


def print_summary(session: Session) -> None:
    """Print current row counts for the three inventory tables."""
    asset_count = session.exec(select(func.count(Asset.id))).one()
    entry_count = session.exec(select(func.count(AssetEntry.id))).one()
    exit_count = session.exec(select(func.count(AssetExit.id))).one()
    print(f"\n  Summary:")
    print(f"    assets        = {asset_count}")
    print(f"    asset_entries = {entry_count}")
    print(f"    asset_exits   = {exit_count}")
    print(f"    total rows    = {asset_count + entry_count + exit_count}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed Nexova inventory with realistic data"
    )
    parser.add_argument(
        "--rows",
        type=int,
        default=500,
        help="Number of inbound and outbound rows to generate each (default: 500)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print counts only, do not insert",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Truncate existing inventory tables before seeding",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Print current row counts and exit",
    )
    args = parser.parse_args()

    if engine is None:
        print("ERROR: DATABASE_URL not configured.")
        sys.exit(1)

    init_db()

    print(f"\nConnected to database: {engine.url!s}")
    print(f"Seeding {args.rows} inbound + {args.rows} outbound rows ...\n")

    with Session(engine) as session:
        if args.summary:
            print_summary(session)
            return

        counts = seed_inventory_data(
            session,
            total_entries=args.rows,
            total_exits=args.rows,
            dry_run=args.dry_run,
            reset=args.reset,
        )

        print_summary(session)

        print(f"\nDone.\n")


if __name__ == "__main__":
    main()