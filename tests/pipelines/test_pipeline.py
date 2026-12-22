"""Unit tests for the Nexova business-performance pipeline transformation logic.

Tests cover the core functions in ``data/process/reporting.py``:
- ``extract_material_cost`` — material cost calculation (total_cost/unit_cost × quantity)
- ``validate_event_row`` — input validation (defensive behaviour)
- ``compute_weekly_performance`` — KPI aggregation with known hand-calculated values

All tests are isolated: no database or external API dependencies.
In-memory test data mirrors the ``telemetry_events`` shape per the BRIEFING.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from process.reporting import (
    WeeklyPerformanceRow,
    compute_weekly_performance,
    extract_material_cost,
    iso_week_start,
    validate_event_row,
    week_start_from_param,
)


# ===================================================================
# Fixtures — reusable in-memory test events
# ===================================================================


@pytest.fixture
def base_event() -> dict:
    """A minimal valid event template."""
    return {
        "event_id": "evt-001",
        "timestamp": "2026-07-14T10:00:00+00:00",
        "event_type": "inbound_order_created",
        "severity": "info",
        "tags": {
            "office": "valencia",
            "programme_id": "b2b-sales",
            "currency": "EUR",
            "total_cost": 1250.00,
            "quantity": 100,
        },
        "source": "test",
        "session_id": None,
        "user_id": None,
    }


@pytest.fixture
def week_monday() -> date:
    """ISO week 2026-W29: Monday 2026-07-13."""
    return date(2026, 7, 13)


# ===================================================================
# 1. extract_material_cost
# ===================================================================


class TestExtractMaterialCost:
    """Tests for ``extract_material_cost`` — validates cost calculation."""

    def test_total_cost_present(self):
        """When total_cost is present, it should be used directly."""
        props = {"total_cost": "1240.50", "unit_cost": "12.40", "quantity": 100}
        result = extract_material_cost(props)
        assert result == Decimal("1240.50"), (
            f"Expected 1240.50 using total_cost, got {result}"
        )

    def test_unit_cost_times_quantity(self):
        """When only unit_cost and quantity are present, compute unit_cost × quantity."""
        props = {"unit_cost": "12.50", "quantity": 50}
        result = extract_material_cost(props)
        # 12.50 × 50 = 625.00  (example from BRIEFING section 3)
        assert result == Decimal("625.00"), (
            f"Expected 625.00 = 12.50 × 50, got {result}"
        )

    def test_unit_cost_times_quantity_briefing_example(self):
        """BRIEFING example: Valencia b2b-sales order with quantity 50 and unit_cost 12.50 → EUR 625.00."""
        props = {"unit_cost": "12.50", "quantity": 50}
        result = extract_material_cost(props)
        assert result == Decimal("625.00"), (
            f"BRIEFING example: 12.50 × 50 should be 625.00, got {result}"
        )

    def test_missing_total_cost_and_unit_cost(self):
        """When neither total_cost nor unit_cost is present, return None."""
        props = {"quantity": 50}
        result = extract_material_cost(props)
        assert result is None

    def test_missing_quantity(self):
        """When unit_cost is present but quantity is missing, return None."""
        props = {"unit_cost": "12.50"}
        result = extract_material_cost(props)
        assert result is None

    def test_negative_cost(self):
        """Negative total_cost should be rejected (return None)."""
        props = {"total_cost": "-100.00"}
        result = extract_material_cost(props)
        assert result is None

    def test_zero_quantity(self):
        """Zero quantity should be accepted but yields zero cost."""
        props = {"unit_cost": "12.50", "quantity": 0}
        result = extract_material_cost(props)
        assert result == Decimal("0.00")

    def test_decimal_precision_rounding(self):
        """Cost should be rounded to 2 decimal places."""
        props = {"total_cost": "1240.506"}
        result = extract_material_cost(props)
        assert result == Decimal("1240.51"), (
            f"Expected 1240.51 (ROUND_HALF_UP), got {result}"
        )

    def test_none_props(self):
        """None properties should return None."""
        assert extract_material_cost({}) is None


# ===================================================================
# 2. validate_event_row
# ===================================================================


class TestValidateEventRow:
    """Tests for ``validate_event_row`` — defensive input validation."""

    def test_valid_inbound_event(self, base_event):
        """A valid inbound_order_created event should pass validation."""
        error = validate_event_row(base_event)
        assert error is None, f"Expected no error, got: {error}"

    def test_valid_outbound_event(self, base_event):
        """A valid outbound_order_created event should pass validation."""
        evt = dict(base_event)
        evt["event_type"] = "outbound_order_created"
        # outbound doesn't need cost fields
        evt["tags"] = {"office": "miami", "programme_id": "leadership", "currency": "USD"}
        error = validate_event_row(evt)
        assert error is None, f"Expected no error, got: {error}"

    def test_valid_stock_threshold_event(self, base_event):
        """A valid stock_threshold_triggered event should pass validation."""
        evt = dict(base_event)
        evt["event_type"] = "stock_threshold_triggered"
        evt["tags"] = {"office": "valencia", "programme_id": "b2b-sales"}
        error = validate_event_row(evt)
        assert error is None

    def test_unknown_event_type(self, base_event):
        """An event with an unknown event_type should be rejected."""
        evt = dict(base_event)
        evt["event_type"] = "login_succeeded"
        error = validate_event_row(evt)
        assert error is not None
        assert "unknown" in error.lower()

    def test_missing_timestamp(self, base_event):
        """An event without a timestamp should be rejected."""
        evt = dict(base_event)
        evt.pop("timestamp")
        error = validate_event_row(evt)
        assert error is not None
        assert "timestamp" in error.lower()

    def test_missing_office(self, base_event):
        """An event without an office tag should be rejected."""
        evt = dict(base_event)
        evt["tags"] = {"programme_id": "b2b-sales", "currency": "EUR"}
        error = validate_event_row(evt)
        assert error is not None
        assert "office" in error.lower()

    def test_invalid_office(self, base_event):
        """An event with an invalid office should be rejected."""
        evt = dict(base_event)
        evt["tags"]["office"] = "london"
        error = validate_event_row(evt)
        assert error is not None
        assert "office" in error.lower()

    def test_missing_programme_id(self, base_event):
        """An event without programme_id should be rejected."""
        evt = dict(base_event)
        evt["tags"] = {"office": "valencia", "currency": "EUR"}
        error = validate_event_row(evt)
        assert error is not None
        assert "programme_id" in error.lower()

    def test_currency_mismatch(self, base_event):
        """A Valencia event with USD currency should be rejected."""
        evt = dict(base_event)
        evt["tags"]["currency"] = "USD"
        error = validate_event_row(evt)
        assert error is not None
        assert "currency" in error.lower()

    def test_inbound_no_cost(self, base_event):
        """An inbound_order_created without cost fields should be rejected."""
        evt = dict(base_event)
        evt["tags"] = {
            "office": "valencia",
            "programme_id": "b2b-sales",
            "currency": "EUR",
        }
        error = validate_event_row(evt)
        assert error is not None
        assert "cost" in error.lower()

    def test_tags_not_a_dict(self, base_event):
        """Non-dict tags should be rejected."""
        evt = dict(base_event)
        evt["tags"] = "not-a-dict"
        error = validate_event_row(evt)
        assert error is not None
        assert "dict" in error.lower()


# ===================================================================
# 3. compute_weekly_performance  (KPI aggregation)
# ===================================================================


class TestComputeWeeklyPerformance:
    """Tests for ``compute_weekly_performance`` — KPI aggregation."""

    def test_empty_events_returns_empty(self, week_monday):
        """An empty event list should return an empty result."""
        result = compute_weekly_performance([], week_monday)
        assert result == []

    def test_single_inbound_event(self, week_monday):
        """A single inbound event should produce one KPI row with material cost."""
        events = [
            {
                "event_id": "evt-001",
                "timestamp": "2026-07-14T10:00:00+00:00",
                "event_type": "inbound_order_created",
                "severity": "info",
                "tags": {
                    "office": "valencia",
                    "programme_id": "b2b-sales",
                    "currency": "EUR",
                    "total_cost": "1240.50",
                },
                "source": "test", "session_id": None, "user_id": None,
            }
        ]
        result = compute_weekly_performance(events, week_monday)
        assert len(result) == 1
        row = result[0]
        assert row.office == "valencia"
        assert row.programme_id == "b2b-sales"
        assert row.total_material_cost == Decimal("1240.50")
        assert row.kits_delivered_count == 0
        assert row.shortage_events_count == 0
        assert row.cost_variance_events_count == 0
        assert row.currency == "EUR"
        assert row.week_start == week_monday

    def test_mixed_events_multiple_kpis(self, week_monday):
        """Multiple event types should accumulate KPIs correctly.

        Hand-calculated:
        - inbound (2 events): total_cost = 500.00 + 750.25 = 1250.25
        - outbound (3 events) → kits_delivered_count = 3
        - stock_threshold (1 event) → shortage_events_count = 1
        - cost_variance (2 events) → cost_variance_events_count = 2
        """
        events = [
            {
                "event_id": "evt-i1",
                "timestamp": "2026-07-14T10:00:00+00:00",
                "event_type": "inbound_order_created",
                "severity": "info",
                "tags": {"office": "valencia", "programme_id": "b2b-sales",
                         "currency": "EUR", "total_cost": "500.00"},
                "source": "test", "session_id": None, "user_id": None,
            },
            {
                "event_id": "evt-i2",
                "timestamp": "2026-07-14T11:00:00+00:00",
                "event_type": "inbound_order_created",
                "severity": "info",
                "tags": {"office": "valencia", "programme_id": "b2b-sales",
                         "currency": "EUR", "total_cost": "750.25"},
                "source": "test", "session_id": None, "user_id": None,
            },
            {
                "event_id": "evt-o1",
                "timestamp": "2026-07-14T12:00:00+00:00",
                "event_type": "outbound_order_created",
                "severity": "info",
                "tags": {"office": "valencia", "programme_id": "b2b-sales"},
                "source": "test", "session_id": None, "user_id": None,
            },
            {
                "event_id": "evt-o2",
                "timestamp": "2026-07-14T13:00:00+00:00",
                "event_type": "outbound_order_created",
                "severity": "info",
                "tags": {"office": "valencia", "programme_id": "b2b-sales"},
                "source": "test", "session_id": None, "user_id": None,
            },
            {
                "event_id": "evt-o3",
                "timestamp": "2026-07-14T14:00:00+00:00",
                "event_type": "outbound_order_created",
                "severity": "info",
                "tags": {"office": "valencia", "programme_id": "b2b-sales"},
                "source": "test", "session_id": None, "user_id": None,
            },
            {
                "event_id": "evt-s1",
                "timestamp": "2026-07-15T08:00:00+00:00",
                "event_type": "stock_threshold_triggered",
                "severity": "warning",
                "tags": {"office": "valencia", "programme_id": "b2b-sales"},
                "source": "test", "session_id": None, "user_id": None,
            },
            {
                "event_id": "evt-c1",
                "timestamp": "2026-07-15T09:00:00+00:00",
                "event_type": "kit_cost_variance_detected",
                "severity": "warning",
                "tags": {"office": "valencia", "programme_id": "b2b-sales"},
                "source": "test", "session_id": None, "user_id": None,
            },
            {
                "event_id": "evt-c2",
                "timestamp": "2026-07-15T10:00:00+00:00",
                "event_type": "kit_cost_variance_detected",
                "severity": "warning",
                "tags": {"office": "valencia", "programme_id": "b2b-sales"},
                "source": "test", "session_id": None, "user_id": None,
            },
        ]
        result = compute_weekly_performance(events, week_monday)
        assert len(result) == 1
        row = result[0]
        assert row.total_material_cost == Decimal("1250.25"), (
            f"Expected 1250.25, got {row.total_material_cost}"
        )
        assert row.kits_delivered_count == 3, (
            f"Expected 3 kits delivered, got {row.kits_delivered_count}"
        )
        assert row.shortage_events_count == 1, (
            f"Expected 1 shortage, got {row.shortage_events_count}"
        )
        assert row.cost_variance_events_count == 2, (
            f"Expected 2 cost variances, got {row.cost_variance_events_count}"
        )
        assert row.currency == "EUR"

    def test_multiple_offices_and_programmes(self, week_monday):
        """Events for different offices/programmes should produce separate rows."""
        events = [
            {
                "event_id": "evt-001",
                "timestamp": "2026-07-14T10:00:00+00:00",
                "event_type": "outbound_order_created",
                "severity": "info",
                "tags": {"office": "valencia", "programme_id": "b2b-sales"},
                "source": "test", "session_id": None, "user_id": None,
            },
            {
                "event_id": "evt-002",
                "timestamp": "2026-07-14T10:00:00+00:00",
                "event_type": "outbound_order_created",
                "severity": "info",
                "tags": {"office": "miami", "programme_id": "leadership"},
                "source": "test", "session_id": None, "user_id": None,
            },
            {
                "event_id": "evt-003",
                "timestamp": "2026-07-14T10:00:00+00:00",
                "event_type": "outbound_order_created",
                "severity": "info",
                "tags": {"office": "valencia", "programme_id": "leadership"},
                "source": "test", "session_id": None, "user_id": None,
            },
        ]
        result = compute_weekly_performance(events, week_monday)
        assert len(result) == 3
        offices_progs = {(r.office, r.programme_id) for r in result}
        assert ("valencia", "b2b-sales") in offices_progs
        assert ("miami", "leadership") in offices_progs
        assert ("valencia", "leadership") in offices_progs

    def test_currency_per_office(self, week_monday):
        """Valencia rows should have EUR, Miami rows should have USD."""
        events = [
            {
                "event_id": "evt-v",
                "timestamp": "2026-07-14T10:00:00+00:00",
                "event_type": "outbound_order_created",
                "severity": "info",
                "tags": {"office": "valencia", "programme_id": "b2b-sales"},
                "source": "test", "session_id": None, "user_id": None,
            },
            {
                "event_id": "evt-m",
                "timestamp": "2026-07-14T10:00:00+00:00",
                "event_type": "outbound_order_created",
                "severity": "info",
                "tags": {"office": "miami", "programme_id": "leadership"},
                "source": "test", "session_id": None, "user_id": None,
            },
        ]
        result = compute_weekly_performance(events, week_monday)
        currency_map = {r.office: r.currency for r in result}
        assert currency_map.get("valencia") == "EUR"
        assert currency_map.get("miami") == "USD"

    def test_invalid_events_are_skipped(self, week_monday):
        """Invalid events should be silently skipped without failing the run."""
        events = [
            # Valid event
            {
                "event_id": "evt-ok",
                "timestamp": "2026-07-14T10:00:00+00:00",
                "event_type": "outbound_order_created",
                "severity": "info",
                "tags": {"office": "valencia", "programme_id": "b2b-sales"},
                "source": "test", "session_id": None, "user_id": None,
            },
            # Invalid — unknown event type
            {
                "event_id": "evt-bad",
                "timestamp": "2026-07-14T10:00:00+00:00",
                "event_type": "login_succeeded",
                "severity": "info",
                "tags": {"office": "valencia", "programme_id": "b2b-sales"},
                "source": "test", "session_id": None, "user_id": None,
            },
            # Invalid — no office
            {
                "event_id": "evt-noff",
                "timestamp": "2026-07-14T10:00:00+00:00",
                "event_type": "outbound_order_created",
                "severity": "info",
                "tags": {"programme_id": "b2b-sales"},
                "source": "test", "session_id": None, "user_id": None,
            },
        ]
        result = compute_weekly_performance(events, week_monday)
        # Only the valid event should be counted
        assert len(result) == 1
        assert result[0].kits_delivered_count == 1

    def test_kits_delivered_is_event_count_not_quantity_sum(self, week_monday):
        """BRIEFING requirement: kits_delivered_count = count of outbound events, not sum of quantity."""
        events = [
            {
                "event_id": "evt-o1",
                "timestamp": "2026-07-14T10:00:00+00:00",
                "event_type": "outbound_order_created",
                "severity": "info",
                "tags": {"office": "valencia", "programme_id": "b2b-sales",
                         "quantity": 100},
                "source": "test", "session_id": None, "user_id": None,
            },
            {
                "event_id": "evt-o2",
                "timestamp": "2026-07-14T10:00:00+00:00",
                "event_type": "outbound_order_created",
                "severity": "info",
                "tags": {"office": "valencia", "programme_id": "b2b-sales",
                         "quantity": 50},
                "source": "test", "session_id": None, "user_id": None,
            },
        ]
        result = compute_weekly_performance(events, week_monday)
        assert len(result) == 1
        # Must be count of events (2), NOT sum of quantity (150)
        assert result[0].kits_delivered_count == 2, (
            f"Expected 2 (event count), got {result[0].kits_delivered_count}. "
            "BRIEFING: kits_delivered_count = count of outbound events, not sum of quantity."
        )


# ===================================================================
# 4. ISO week helpers
# ===================================================================


class TestIsoWeekHelpers:
    """Tests for ISO week helper functions."""

    def test_iso_week_start_monday(self):
        """Wednesday 2026-07-15 should return Monday 2026-07-13."""
        dt = datetime(2026, 7, 15, tzinfo=timezone.utc)  # Wednesday
        monday = iso_week_start(dt)
        assert monday == date(2026, 7, 13)
        assert monday.weekday() == 0  # Monday

    def test_iso_week_start_already_monday(self):
        """Monday should return itself."""
        dt = datetime(2026, 7, 13, tzinfo=timezone.utc)
        monday = iso_week_start(dt)
        assert monday == date(2026, 7, 13)

    def test_iso_week_start_sunday(self):
        """Sunday 2026-07-19 should return Monday 2026-07-13."""
        dt = datetime(2026, 7, 19, tzinfo=timezone.utc)  # Sunday
        monday = iso_week_start(dt)
        assert monday == date(2026, 7, 13)

    def test_week_start_from_param_none(self):
        """None should return a Monday (current week)."""
        result = week_start_from_param(None)
        assert result.weekday() == 0  # Must be Monday

    def test_week_start_from_param_valid(self):
        """A valid Monday should pass through."""
        monday = date(2026, 7, 13)
        result = week_start_from_param(monday)
        assert result == monday

    def test_week_start_from_param_invalid_raises(self):
        """A non-Monday should raise ValueError."""
        tuesday = date(2026, 7, 14)
        with pytest.raises(ValueError, match="Monday"):
            week_start_from_param(tuesday)