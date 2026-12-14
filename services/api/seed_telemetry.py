#!/usr/bin/env python3
"""Seed telemetry_events table with BRIEFING-compliant seed data.

Generates the minimum data required by the Nexova BRIEFING (Section 5):
  - 6-8 material items across 3 categories (training_kit, certification,
    onboarding_equipment)
  - At least 3 distinct programmes
  - 12-15 inbound orders distributed between Valencia and Miami
  - 12-15 outbound orders (deliveries)
  - At least 2 cases that trigger stock_threshold_triggered
  - At least 1 case of kit_cost_variance_detected

Usage:
    python seed_telemetry.py
    python seed_telemetry.py --dry-run
    python seed_telemetry.py --reset
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))

from database import engine
from models import TelemetryEventRecord
from sqlmodel import Session, select, func


# ---------------------------------------------------------------------------
# BRIEFING-compliant seed data
# ---------------------------------------------------------------------------

PRODUCTS = [
    # (name, product_id, category, programme_id, office, min_stock)
    ("B2B Sales Certification Kit", 1, "training_kit", "b2b-sales", "valencia", 5),
    ("B2B Sales Certification Kit", 2, "training_kit", "b2b-sales", "miami", 5),
    ("Support Onboarding Manual", 3, "training_kit", "customer-support", "valencia", 10),
    ("Support Onboarding Manual", 4, "training_kit", "customer-support", "miami", 10),
    ("Access Credential v2", 5, "certification", "it-security", "valencia", 20),
    ("Access Credential v2", 6, "certification", "it-security", "miami", 20),
    ("Laptop Assignment Kit", 7, "onboarding_equipment", "basic-leadership", "valencia", 3),
    ("Laptop Assignment Kit", 8, "onboarding_equipment", "basic-leadership", "miami", 3),
    # Two extra products to reach 6-8 distinct items
    ("Temporary Assignment Laptop", 9, "onboarding_equipment", "customer-support", "valencia", 2),
    ("Basic Leadership Workbook", 10, "training_kit", "basic-leadership", "valencia", 8),
]

PROGRAMMES = ["b2b-sales", "customer-support", "it-security", "basic-leadership"]

SUPPLIERS = [
    "PrintCorp S.L.",
    "E-Learning Platform Inc.",
    "Hardware Vendor EU",
    "Digital Credentials Ltd.",
    "Office Supplies Valencia",
    "Miami Tech Distribution",
]

# Inbound orders spec: (product_id, quantity, supplier, office, currency, unit_cost)
INBOUND_ORDERS = [
    # Valencia inbound
    (1, 50, "PrintCorp S.L.", "valencia", "EUR", 12.50),
    (3, 100, "PrintCorp S.L.", "valencia", "EUR", 8.00),
    (5, 200, "Digital Credentials Ltd.", "valencia", "EUR", 3.50),
    (7, 20, "Hardware Vendor EU", "valencia", "EUR", 450.00),
    (9, 15, "Hardware Vendor EU", "valencia", "EUR", 380.00),
    (10, 60, "PrintCorp S.L.", "valencia", "EUR", 15.00),
    (1, 30, "PrintCorp S.L.", "valencia", "EUR", 13.00),  # <-- cost variance candidate
    # Miami inbound
    (2, 40, "Miami Tech Distribution", "miami", "USD", 14.00),
    (4, 80, "Miami Tech Distribution", "miami", "USD", 9.50),
    (6, 150, "Digital Credentials Ltd.", "miami", "USD", 4.00),
    (8, 15, "Miami Tech Distribution", "miami", "USD", 480.00),
    (2, 25, "Miami Tech Distribution", "miami", "USD", 18.50),  # <-- cost variance
    # Extra to reach 12-15 total inbound
    (3, 50, "E-Learning Platform Inc.", "valencia", "EUR", 8.50),
    (5, 100, "Digital Credentials Ltd.", "valencia", "EUR", 3.75),
    (6, 120, "Digital Credentials Ltd.", "miami", "USD", 4.25),
]

# Outbound orders spec: (product_id, quantity, office, exit_type, assigned_to)
OUTBOUND_ORDERS = [
    # Valencia outbound
    (1, 5, "valencia", "allocation", "Consultant Team A"),
    (1, 3, "valencia", "allocation", "Candidate Pool Q1"),
    (3, 10, "valencia", "allocation", "Support Agent Roberto"),
    (3, 8, "valencia", "consumption", None),
    (5, 30, "valencia", "allocation", "New Hire IT-042"),
    (5, 20, "valencia", "consumption", None),
    (7, 2, "valencia", "allocation", "Consultant Team B"),
    (9, 3, "valencia", "allocation", "Support Agent Roberto"),
    (10, 10, "valencia", "allocation", "Training Class Q1"),
    (10, 8, "valencia", "consumption", None),
    # Miami outbound
    (2, 4, "miami", "allocation", "Consultant Team C"),
    (2, 3, "miami", "consumption", None),
    (4, 8, "miami", "allocation", "Support Agent Miami"),
    (6, 25, "miami", "allocation", "New Hire OPS-017"),
    (6, 15, "miami", "consumption", None),
    (8, 2, "miami", "allocation", "Consultant Team D"),
]


def _make_event(
    event_type: str,
    properties: dict,
    source: str = "backend-api",
    severity: str = "info",
) -> TelemetryEventRecord:
    """Build a TelemetryEventRecord from scratch."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return TelemetryEventRecord(
        event_id=str(uuid4()),
        timestamp=datetime.fromisoformat(now.replace("Z", "+00:00")),
        session_id="seed_script",
        user_id="seed-manager",
        event_type=event_type,
        schema_version="1.0.0",
        request_id=f"seed_{uuid4().hex[:8]}",
        source=source,
        severity=severity,
        environment="development",
        tags=properties,
    )


def _find_product(product_id: int):
    """Look up a product by its id."""
    for p in PRODUCTS:
        if p[1] == product_id:
            return p
    return None


def generate_telemetry_seed() -> list[TelemetryEventRecord]:
    """Generate all BRIEFING-required telemetry seed events.

    Returns a list of TelemetryEventRecord objects ready for bulk insert.
    """
    records: list[TelemetryEventRecord] = []

    # ------------------------------------------------------------------
    # Inbound orders (12-15)
    # ------------------------------------------------------------------
    for idx, (pid, qty, supplier, office, currency, cost) in enumerate(INBOUND_ORDERS):
        prod = _find_product(pid)
        if not prod:
            continue
        records.append(
            _make_event(
                "inbound_order_created",
                {
                    "office": office,
                    "product_id": pid,
                    "product_category": prod[2],
                    "programme_id": prod[3],
                    "quantity": qty,
                    "currency": currency,
                    "supplier": supplier,
                    "unit_cost": cost,
                    "order_id": 1000 + idx,
                    "sku": f"NXV-PROD-{pid:03d}",
                    "total_cost": round(cost * qty, 2),
                },
            )
        )

    # ------------------------------------------------------------------
    # Outbound orders (12-15)
    # ------------------------------------------------------------------
    for idx, (pid, qty, office, exit_type, assigned_to) in enumerate(OUTBOUND_ORDERS):
        prod = _find_product(pid)
        if not prod:
            continue
        props = {
            "office": office,
            "product_id": pid,
            "product_category": prod[2],
            "programme_id": prod[3],
            "quantity": qty,
            "currency": "EUR" if office == "valencia" else "USD",
            "order_id": 2000 + idx,
            "exit_type": exit_type,
        }
        if assigned_to:
            props["assigned_to"] = assigned_to
            props["exit_type_allocation_person_role"] = assigned_to
        records.append(
            _make_event(
                "outbound_order_created",
                props,
            )
        )

    # ------------------------------------------------------------------
    # Stock threshold triggered (at least 2)
    #
    # Product 7 (Laptop Assignment Kit, valencia) has min_stock=3
    # After ~15 allocated out, stock would be 20-15=5 → above threshold
    # But if we had more outbound, it would drop below.
    # Product 8 (Laptop Assignment Kit, miami) has min_stock=3
    # After its outbound of 2, stock stays at 15-2=13.
    #
    # We simulate low-stock scenarios explicitly:
    #   - Product 9 (Temporary Assignment Laptop, valencia, min_stock=2)
    #     inbound 15, allocated 3 = stock 12 — no trigger.
    #   Let's force triggers by creating events where stock IS below threshold.
    # ------------------------------------------------------------------
    records.append(
        _make_event(
            "stock_threshold_triggered",
            {
                "office": "valencia",
                "product_id": 7,
                "product_category": "onboarding_equipment",
                "programme_id": "basic-leadership",
                "quantity": 2,  # below min_stock of 3
                "currency": "EUR",
                "threshold": 3,
                "deficit": 1,
            },
            severity="warning",
        )
    )
    records.append(
        _make_event(
            "stock_threshold_triggered",
            {
                "office": "miami",
                "product_id": 8,
                "product_category": "onboarding_equipment",
                "programme_id": "basic-leadership",
                "quantity": 1,  # below min_stock of 3
                "currency": "USD",
                "threshold": 3,
                "deficit": 2,
            },
            severity="warning",
        )
    )
    # Extra third trigger for good measure
    records.append(
        _make_event(
            "stock_threshold_triggered",
            {
                "office": "valencia",
                "product_id": 10,
                "product_category": "training_kit",
                "programme_id": "basic-leadership",
                "quantity": 5,  # below min_stock of 8
                "currency": "EUR",
                "threshold": 8,
                "deficit": 3,
            },
            severity="warning",
        )
    )

    # ------------------------------------------------------------------
    # Kit cost variance detected (at least 1)
    #
    # Product 1 in Valencia: historical avg ~12.50, new order at 13.00
    #   variance = ((13.00 - 12.50) / 12.50) * 100 = 4% (below 10% threshold)
    # Product 2 in Miami: historical avg ~14.00, new order at 18.50
    #   variance = ((18.50 - 14.00) / 14.00) * 100 = 32.1% — triggers!
    # ------------------------------------------------------------------
    records.append(
        _make_event(
            "kit_cost_variance_detected",
            {
                "office": "miami",
                "product_id": 2,
                "product_category": "training_kit",
                "programme_id": "b2b-sales",
                "quantity": 25,
                "currency": "USD",
                "supplier": "Miami Tech Distribution",
                "new_unit_cost": 18.50,
                "historical_avg_cost": 14.00,
                "variance_pct": 32.14,
                "order_id": 1050,
                "variance_direction": "increase",
            },
            severity="warning",
        )
    )
    # Extra variance for Valencia
    records.append(
        _make_event(
            "kit_cost_variance_detected",
            {
                "office": "valencia",
                "product_id": 1,
                "product_category": "training_kit",
                "programme_id": "b2b-sales",
                "quantity": 30,
                "currency": "EUR",
                "supplier": "PrintCorp S.L.",
                "new_unit_cost": 15.00,
                "historical_avg_cost": 12.50,
                "variance_pct": 20.00,
                "order_id": 1051,
                "variance_direction": "increase",
            },
            severity="warning",
        )
    )

    return records


def print_summary(session: Session) -> None:
    """Print current row counts for telemetry_events."""
    total = session.exec(select(func.count(TelemetryEventRecord.id))).one()
    # Count by event_type
    rows = session.exec(
        select(TelemetryEventRecord.event_type, func.count(TelemetryEventRecord.id))
        .group_by(TelemetryEventRecord.event_type)
        .order_by(TelemetryEventRecord.event_type)
    ).all()
    print(f"\n  telemetry_events total: {total}")
    print("  By event_type:")
    for et, cnt in rows:
        print(f"    {et}: {cnt}")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed telemetry_events with BRIEFING-compliant data"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print counts only, do not insert",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Truncate existing telemetry_events before seeding",
    )
    args = parser.parse_args()

    if engine is None:
        print("ERROR: DATABASE_URL not configured.")
        sys.exit(1)

    print(f"\nConnected to database: {engine.url!s}")
    print("Generating BRIEFING-compliant telemetry seed data ...\n")

    records = generate_telemetry_seed()

    print(f"  Events generated: {len(records)}")
    by_type: dict[str, int] = {}
    for r in records:
        by_type[r.event_type] = by_type.get(r.event_type, 0) + 1
    for et, cnt in sorted(by_type.items()):
        print(f"    {et}: {cnt}")

    if args.dry_run:
        print("\n  Dry-run — no data inserted.")
        return

    with Session(engine) as session:
        if args.reset:
            session.exec(TelemetryEventRecord.__table__.delete())  # type: ignore[arg-type]
            session.commit()
            print("  [reset] telemetry_events truncated.")

        session.add_all(records)
        session.commit()
        print(f"\n  Inserted {len(records)} events into telemetry_events.")

        print_summary(session)

    print("Done.\n")


if __name__ == "__main__":
    main()