# Business Performance Data Pipeline Design

**Status:** Design only. The pipeline, reporting tables, and reporting endpoints
described below are proposed; their presence in a live database has not been
verified.

## 1. Current State and Business Gap

The existing FastAPI telemetry ingestion endpoint accepts batches of event
envelopes. Each envelope has fixed fields such as `eventId`, `timestamp`, and
`event_type`, plus a `properties` object. Validated records are stored in the
PostgreSQL `telemetry_events` table, with `properties` mapped to the JSONB
column `tags`. The table has a unique `event_id`, and the documented telemetry
contract treats records as append-only.

The telemetry catalogue and seed define the four business events needed here:
`inbound_order_created`, `outbound_order_created`,
`stock_threshold_triggered`, and `kit_cost_variance_detected`. The catalogue
also defines technical events such as `login_succeeded` and `login_failed`.
The seed generates example business records, but neither the contents of the
live database nor continuous emission by every producer have been verified.

The existing `services/telemetry/analysis.py` and `GET /telemetry/report`
answer engineering questions about event volume, event types, warnings,
inbound/outbound order ratios, error rates, and authentication failures. They
do not produce a persisted weekly breakdown of training-material investment
and delivery by office and programme. The new pipeline addresses that gap for
Laura, CEO, and Elena, L&D Manager; it does not replace the technical report.

## 2. Purpose and KPIs

The pipeline produces Laura and Elena's **Weekly Office & Programme
Performance Report**, with weekly material cost, kits delivered, shortage
frequency, and cost variance frequency per office and programme, using
`inbound_order_created`, `outbound_order_created`,
`stock_threshold_triggered`, and `kit_cost_variance_detected` respectively.

| KPI | Mandatory event | Weekly calculation |
|---|---|---|
| Material Cost per Office/Programme | `inbound_order_created` | Sum each order's total material cost in the office's currency. |
| Kits Delivered | `outbound_order_created` | Count events, as specified by the pipeline briefing. |
| Shortage Frequency | `stock_threshold_triggered` | Count events. |
| Cost Variance Frequency | `kit_cost_variance_detected` | Count events. |

The briefing defines kits delivered as the **number of outbound events**, not
the sum of their `quantity` fields. An outbound event can represent multiple
units and can have `exit_type` of `allocation` or `consumption`; consequently,
this KPI is an event count and should not be represented as a verified count
of individual kits delivered. Confirm event semantics with the business owner
before treating it as such.

The report is refreshed weekly, by Monday morning. Its grain is
`(office, programme_id, week_start)`, where `week_start` is Monday in UTC.
`valencia` uses `EUR` and `miami` uses `USD`; no currency conversion or
cross-currency summation is performed.

## 3. Extraction Format and Data Quality

The only v1 source is `telemetry_events`, queried read-only with SQL through
the existing PostgreSQL/SQLModel connection. Extraction returns relational
rows including `event_id`, `timestamp`, `event_type`, `schema_version`, and
JSONB `tags`. For the target ISO week, select only the four events above and
use the half-open UTC window `[week_start, week_start + 7 days)`.

Events are intended to be inserted as they occur; the pipeline extracts a
batch once per week. Actual producer coverage and database freshness must be
verified before deployment. A manual rerun for an earlier week includes
late-arriving events already present at its new source snapshot; late events
are not automatically discovered by the proposed weekly schedule.

The existing event catalogue defines `quantity`, `currency`, `unit_cost`, and
`total_cost` for inbound orders. `unit_cost` and `total_cost` are optional in
that catalogue, and the seed supplies both. The current ingestion model accepts
`properties` as a generic dictionary, so it does not establish that every
stored record contains valid costs or dimensions. Before production, ensure
producers supply a valid order cost; extend capture validation only if needed
and without modifying the technical report. Historical records missing cost
require an explicitly sourced backfill or must remain unreported.

Transformation requirements:

- Require `office` to be `valencia` or `miami`, `programme_id` to be a
  non-blank string, and the event timestamp to be valid. Reject unknown or
  missing dimensions rather than inventing a grouping.
- For inbound events require an office-matching `currency`, a positive integer
  `quantity`, and either a valid non-negative `total_cost` or a valid positive
  `unit_cost`. Use `total_cost` if present; otherwise calculate
  `unit_cost * quantity`. When both costs are present, validate consistency
  against the producer's documented currency rounding rule. Use decimal
  arithmetic, not binary floating point, for financial calculations.
- Missing, malformed, negative, inconsistent, or currency-mismatched cost data
  fails the run with a recorded data-quality error. Never silently substitute
  zero for a missing cost. Operational logs identify the failure without
  copying sensitive event payloads.
- Use zero for a KPI only when the corresponding event type has no events in
  an otherwise valid office/programme group. Empty input yields a successful
  run with zero output rows, not a fabricated group.

For example, the seed's Valencia `b2b-sales` order with quantity 50 and
`unit_cost` 12.50 contributes EUR 625.00, not EUR 12.50.

## 4. Data Flow

```mermaid
flowchart LR
    S[("telemetry_events\nPostgreSQL rows and tags JSONB")]
    E["Extract\nSELECT four event types\nfor one UTC ISO week"]
    T["Transform\nvalidate dimensions and costs\naggregate by office and programme"]
    L["Load atomically\nUPSERT and reconcile the target week"]
    D[("reporting.weekly_office_program_performance")]
    R[("reporting.pipeline_runs")]
    A["services/reporting/\nKPI, status and manual trigger"]
    S --> E --> T --> L --> D --> A
    L --> R --> A
    A -. "manual trigger" .-> E
```

Prefect orchestration belongs in `data/pipelines/`, reusable transformation
logic in `data/process/`, and HTTP handlers in `services/reporting/`. The
handlers do not implement extraction, transformation, or load logic.

## 5. Destination and Execution Log

The business output uses the exact destination from the Nexova pipeline
briefing:

```sql
create table reporting.weekly_office_program_performance (
  id uuid primary key default gen_random_uuid(),
  office text not null,
  programme_id text not null,
  week_start date not null,
  total_material_cost numeric not null default 0,
  kits_delivered_count integer not null default 0,
  shortage_events_count integer not null default 0,
  cost_variance_events_count integer not null default 0,
  currency text not null,
  computed_at timestamptz not null default now(),
  unique (office, programme_id, week_start)
);
```

The separate `reporting.pipeline_runs` execution log records each attempt.
Fields and SQL types:

| Field | Type | Audit purpose |
|---|---|---|
| `id` | `uuid` | Identifies the attempt and correlates it with the Prefect flow run. |
| `pipeline_name` | `text` | Identifies the pipeline when several share the log. |
| `week_start` | `date` | Identifies the ISO week processed or retried. |
| `triggered_by` | `text` | Distinguishes scheduled and manual runs. |
| `status` | `text` | Records `running`, `completed`, or `failed`; exposes the outcome. |
| `started_at` | `timestamptz` | Shows when the attempt began and whether it met the schedule. |
| `ended_at` | `timestamptz`, nullable | Records completion or failure time; null only while the attempt is still running or its termination is unconfirmed. |
| `events_processed` | `integer`, nullable | Counts source events examined; null means the count is not known. |
| `rows_upserted` | `integer`, nullable | Counts aggregate rows committed; null means the outcome is not yet known. |
| `error_stage` | `text`, nullable | Locates extraction, transformation, load, or orchestration failures. |
| `error_message` | `text`, nullable | Provides a sanitized failure reason for investigation. |

The `id` is the Prefect flow-run ID; status updates target that ID, not merely
the week, so retries and manual attempts remain distinguishable. Errors and
timestamps are set for failed as well as successful attempts. Error details
must exclude event payloads and secrets. Restrict access to run metadata.

## 6. Idempotency, Source Updates, and Recovery

### Atomic weekly load

1. Create a `running` execution-log row in a committed transaction. If this
   cannot be recorded, do not start loading; Prefect retains the failure.
2. Obtain a PostgreSQL **session-level advisory lock** keyed by pipeline and
   `week_start` before opening the snapshot transaction. Hold the lock through
   commit or rollback and release it in cleanup; connection loss releases it.
   This serializes scheduled and manual runs for the same week, so an older
   snapshot cannot overwrite a newer completed run.
3. Begin a `REPEATABLE READ` transaction on that connection, extract one
   consistent source snapshot, validate, and recompute the entire week.
4. Upsert complete KPI values using
   `ON CONFLICT (office, programme_id, week_start) DO UPDATE`; replace values,
   never add the new totals to existing totals. Update `currency` and
   `computed_at` as well. Within the same transaction, remove target rows for
   the week that are absent from the newly computed set. This reconciliation
   also handles a now-empty result.
5. In that transaction, mark the run `completed`, store counts and `ended_at`,
   and commit. Reporting readers see either the previous complete week or the
   newly committed complete week, never a partial load.

If a load fails after four of six upserts but before commit, the transaction
rolls back **all six changes**, leaving the previously committed report
unchanged. Record the failure separately after rollback. A rerun takes a fresh
snapshot and recomputes all six groups: existing keys are updated and missing
keys inserted under the unique constraint. With unchanged source, KPI values
are identical and there are no duplicates; `computed_at` and the separate run
log may change. If the commit succeeds but its acknowledgement is lost, the
run's committed status and rows are checked before retrying; rerunning is safe.

Database unavailability can also prevent writing the failure record. In that
case Prefect records the failure independently; after connectivity returns,
an operator or reconciliation job checks the Prefect flow-run ID and marks
the abandoned `running` record failed with an end time. A stale record must
not be declared failed solely because it is old without checking Prefect's
terminal state. Failed weeks are retried explicitly; the next scheduled run
normally targets the next completed week, not the failed one.

### If a source updates existing records

`telemetry_events` is documented as immutable; v1 does not update it. If a
future source permits updates, use its stable primary key and reliable
modification version or `updated_at` to detect changed records, with a durable
control table recording each key's previously processed office, programme,
and week. Recompute **both the old and new affected weeks** from a consistent
current snapshot when dimensions or event time change, then atomically upsert
and reconcile each week's complete result as above. Track the watermark and
control-table changes only after the relevant report commits. Deletions require
source tombstones/CDC or a full snapshot comparison; `updated_at` alone cannot
detect them. This is a future source-integration strategy, not permission to
modify telemetry records.

## 7. Prefect Mapping

The design uses one main flow, `weekly_report_flow`, planned in
`data/pipelines/weekly_report.py`, with the following tasks:

| Task | Responsibility |
|---|---|
| `extract_weekly_events` | Read the four event types from the consistent weekly snapshot. |
| `transform_weekly_performance` | Validate input and calculate the four office/programme KPIs using reusable `data/process/` logic. |
| `load_weekly_performance` | Upsert and reconcile the week in the same transaction as the successful run-log update. |
| `record_run` | Record the attempt's start and, after rollback on failure, its sanitized failure metadata. |

The flow resolves an omitted week to the most recently completed UTC ISO
week and validates an explicit `week_start` as a Monday. The scheduled
deployment is planned for Monday 02:00 UTC. Prefect's **Running** state
denotes active work, **Completed** requires a successful commit, and **Failed**
requires propagating the exception or explicitly returning a Prefect failed
state after recording the error; returning the string `"failed"` is not
sufficient. Transient extraction or database failures may be retried with
bounded delays; validation failures require correction before rerun.

Use a Prefect secret or a PostgreSQL connector block for the Supabase database
connection, with separate least-privilege read access to telemetry and write
access to reporting. Store sensitive values in the block or a configured secret
manager, never in the design, source code, or execution log. Configure the
weekly UTC schedule on the Prefect deployment. A separate backfill flow and
stage subflows are future work, not required for this design.

## 8. Application Integration

The three planned endpoints live in a new `services/reporting/` module,
separate from `services/telemetry/` and `GET /telemetry/report`. They call
the following planned public functions in `data/pipelines/weekly_report.py`;
the two query functions read reporting tables only and do not rerun ETL.

| Endpoint | Function or flow called | Behaviour |
|---|---|---|
| `GET /reporting/weekly-office-program-performance` | `get_weekly_performance(week_start)` | Read the specified week from `reporting.weekly_office_program_performance`; omitted `week_start` selects the most recent **successfully computed** week from run metadata, including a week with zero rows. |
| `GET /reporting/pipeline-runs/latest` | `get_latest_pipeline_run()` | Read the latest attempt and sanitized metadata from `reporting.pipeline_runs`. |
| `POST /reporting/pipeline-runs` | `submit_weekly_report_run(week_start)` | Submit the deployed `weekly_report_flow` to Prefect asynchronously and return its run ID. |

HTTP handlers validate requests and delegate; they do not query or write
`telemetry_events` and do not contain ETL logic. The submitted flow reads
telemetry read-only. Require appropriate authentication and authorization,
especially for manual triggers. Return `422` for an invalid or non-Monday
`week_start`, `404` when no computed week or run exists, and a service error
when reporting storage or Prefect is unavailable. A successfully computed
week with no events returns an empty `entries` array. The POST returns `202`
when the run is **queued**, not a claim that execution has started or succeeded.

Example KPI response:

```json
{
  "week_start": "2026-07-13",
  "entries": [
    {
      "office": "valencia",
      "programme_id": "b2b-sales",
      "total_material_cost": 1240.50,
      "kits_delivered_count": 18,
      "shortage_events_count": 1,
      "cost_variance_events_count": 0,
      "currency": "EUR"
    }
  ]
}
```

The numeric example is illustrative, not a claim about live data. The pipeline
briefing requires the response fields shown above and defaults the KPI query
to the most recent computed week.

## 9. Implementation Verification Plan

When implementation is requested, test the four event-to-KPI mappings, the
quantity-times-unit-cost calculation and currency separation, ISO week
boundaries, missing and malformed data, empty weeks, and late-arriving events.
Test a failed load and rerun, concurrent runs for one week, stale-row
reconciliation, run-log failure and recovery, and each endpoint's success,
empty, invalid-input, and unavailable-dependency paths. Verify that neither
`services/telemetry/analysis.py` nor `GET /telemetry/report` changes.

## 10. Schedule and Run Commands

The pipeline is designed for Nexova's **weekly Monday 02:00 UTC** reporting
cadence, targeting Laura and Elena's morning BRIEFING. At that time the prior
ISO week (Monday through Sunday UTC) is complete and all its events should be
ingested.

### Run command (development / manual trigger)

```bash
# From the services/api/ directory (where prefect is installed):
python ../../data/pipelines/pipeline.py
python ../../data/pipelines/pipeline.py --week-start 2026-07-13
python ../../data/pipelines/pipeline.py --help
```

The CLI entry point (`if __name__ == "__main__"` → `main()`) automatically
creates the `reporting` schema and destination tables if they do not already
exist (`CREATE SCHEMA IF NOT EXISTS`, `CREATE TABLE IF NOT EXISTS`), then
invokes the main Prefect flow.

### Deployed schedule

In production, the Prefect server schedules the flow once per week via a
`CronSchedule` block:

```python
from prefect import flow
from prefect.deployments import Deployment
from prefect.schedules import CronSchedule

weekly_cron = CronSchedule(cron="0 2 * * 1")  # Monday 02:00 UTC
deployment = Deployment.build_from_flow(
    flow=weekly_report_flow,
    name="weekly-monday-0200",
    schedule=weekly_cron,
    work_queue_name="reporting",
)
deployment.apply()
```

Manual runs (via `POST /reporting/pipeline-runs` or the CLI) reuse the same
idempotency guarantees: they acquire a PostgreSQL advisory lock, recompute
the target week, and upsert without creating duplicates.
