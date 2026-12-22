"use client";

import { useCallback, useEffect, useReducer } from "react";
import { PageHeader } from "@/components/ui/page-header";
import { PageHero } from "@/components/ui/page-hero";
import { LoadingBox } from "@/components/ui/loading-box";
import { ErrorAlert } from "@/components/ui/error-alert";
import { EmptyState } from "@/components/ui/empty-state";

// ---------------------------------------------------------------------------
// Types matching the backend report response
// ---------------------------------------------------------------------------

interface Period {
  from: string;
  to: string;
}

interface EventsPerDay {
  date: string;
  total_events: number;
  unique_types: number;
}

interface ErrorRateByType {
  event_type: string;
  total_events: number;
  problem_events: number;
  problem_rate_pct: number;
}

interface EventTypeComposition {
  event_type: string;
  count: number;
  severity_modes: string[];
  percentage: number;
}

interface EventVolumeByOffice {
  office: string;
  total_events: number;
  unique_event_types: number;
}

interface WarningEventTimeline {
  date: string;
  event_type: string;
  warning_count: number;
}

interface OrderFlowRatio {
  inbound_count: number;
  outbound_count: number;
  ratio_in_to_out: number | null;
  total_order_events: number;
}

interface AuthFailureRate {
  date: string;
  total_attempts: number;
  failures: number;
  failure_rate_pct: number;
}

interface ReportMetrics {
  events_per_day: EventsPerDay[];
  error_rate_by_type: ErrorRateByType[];
  event_type_composition: EventTypeComposition[];
  event_volume_by_office: EventVolumeByOffice[];
  warning_event_timeline: WarningEventTimeline[];
  order_flow_ratio: OrderFlowRatio | null;
  auth_failure_rate: AuthFailureRate[];
}

interface TelemetryReport {
  period: Period;
  metrics: ReportMetrics;
}

// ---------------------------------------------------------------------------
// State management
// ---------------------------------------------------------------------------

interface ReportState {
  report: TelemetryReport | null;
  loading: boolean;
  error: string;
  startDate: string;
  endDate: string;
}

type ReportAction =
  | { kind: "loading" }
  | { kind: "loaded"; report: TelemetryReport }
  | { kind: "failed"; error: string }
  | { kind: "setDates"; startDate: string; endDate: string };

function reportReducer(state: ReportState, action: ReportAction): ReportState {
  switch (action.kind) {
    case "loading":
      return { ...state, loading: true, error: "" };
    case "loaded":
      return { ...state, report: action.report, loading: false, error: "" };
    case "failed":
      return { ...state, loading: false, error: action.error };
    case "setDates":
      return { ...state, startDate: action.startDate, endDate: action.endDate };
  }
}

const INITIAL_STATE: ReportState = {
  report: null,
  loading: true,
  error: "",
  startDate: "",
  endDate: "",
};

// Default to last 7 days
function getDefaultStart(): string {
  const d = new Date();
  d.setDate(d.getDate() - 7);
  return d.toISOString().slice(0, 10);
}
function getDefaultEnd(): string {
  return new Date().toISOString().slice(0, 10);
}

// ---------------------------------------------------------------------------
// API base URL
// ---------------------------------------------------------------------------

const API_BASE =
  process.env.NEXT_PUBLIC_INVENTORY_API_URL ?? "http://127.0.0.1:8002";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function formatDate(iso: string): string {
  const d = new Date(iso + "T00:00:00Z");
  return d.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

function MetricCard({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="overflow-hidden rounded-xl bg-white shadow-sm">
      <div className="border-b border-slate-200 bg-slate-50 px-5 py-3">
        <h2 className="text-sm font-bold uppercase tracking-wide text-slate-600">
          {title}
        </h2>
      </div>
      <div className="px-5 py-4">{children}</div>
    </div>
  );
}

function SimpleTable({
  headers,
  rows,
}: {
  headers: string[];
  rows: (string | number | null)[][];
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-xs font-bold uppercase tracking-wide text-slate-500">
            {headers.map((h) => (
              <th key={h} className="px-3 py-2">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, ri) => (
            <tr
              key={ri}
              className="border-b border-slate-100 hover:bg-slate-50"
            >
              {row.map((cell, ci) => (
                <td key={ci} className="px-3 py-2 text-slate-800">
                  {cell ?? "\u2014"}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Mini bar chart (pure CSS, no library)
// ---------------------------------------------------------------------------

function MiniBar({
  value,
  max,
  label,
  color = "bg-blue-500",
}: {
  value: number;
  max: number;
  label: string;
  color?: string;
}) {
  const pct = max > 0 ? (value / max) * 100 : 0;
  return (
    <div className="flex items-center gap-3">
      <span className="w-32 truncate text-right text-xs text-slate-600">
        {label}
      </span>
      <div className="h-4 flex-1 rounded bg-slate-100">
        <div
          className={`h-full rounded ${color}`}
          style={{ width: `${Math.max(pct, 2)}%` }}
        />
      </div>
      <span className="w-16 text-right text-xs font-semibold text-slate-700">
        {value}
      </span>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Page component
// ---------------------------------------------------------------------------

export default function TelemetryDashboardPage() {
  const [state, dispatch] = useReducer(reportReducer, INITIAL_STATE);

  const loadReport = useCallback(
    async (start?: string, end?: string) => {
      dispatch({ kind: "loading" });
      try {
        const s = (start ?? state.startDate) || getDefaultStart();
        const e = (end ?? state.endDate) || getDefaultEnd();
        const params = new URLSearchParams();
        if (s) params.set("start_date", s);
        if (e) params.set("end_date", e);
        const url = `${API_BASE}/telemetry/report?${params.toString()}`;
        const res = await fetch(url);
        if (!res.ok) {
          throw new Error(`API returned ${res.status}`);
        }
        const data: TelemetryReport = await res.json();
        dispatch({ kind: "loaded", report: data });
        dispatch({ kind: "setDates", startDate: s, endDate: e });
      } catch (caught) {
        dispatch({
          kind: "failed",
          error:
            caught instanceof Error
              ? caught.message
              : "Failed to load telemetry report.",
        });
      }
    },
    [state.startDate, state.endDate],
  );

  useEffect(() => {
    void loadReport();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Handlers for period navigation
  const shiftDays = (days: number) => {
    const s = new Date(state.startDate + "T00:00:00Z");
    const e = new Date(state.endDate + "T00:00:00Z");
    s.setUTCDate(s.getUTCDate() + days);
    e.setUTCDate(e.getUTCDate() + days);
    void loadReport(
      s.toISOString().slice(0, 10),
      e.toISOString().slice(0, 10),
    );
  };

  const setToLast7 = () => {
    void loadReport(getDefaultStart(), getDefaultEnd());
  };

  return (
    <main className="min-h-screen bg-slate-50 text-slate-900">
      <PageHeader primaryHref="/" primaryLabel="\u2190 Dashboard" />

      <PageHero
        context="Engineering \u00b7 Telemetry"
        title="Operational metrics dashboard"
        description="Technical report for the engineering team. Data sourced from the telemetry_events table."
      />

      <div className="mx-auto max-w-7xl px-5 py-8 lg:px-8">
        {/* Error */}
        {state.error && (
          <div className="mb-6">
            <ErrorAlert
              message={state.error}
              onRetry={() => void loadReport()}
              homeHref="/"
              homeLabel="Back to dashboard"
            />
          </div>
        )}

        {/* Loading */}
        {state.loading && !state.error && (
          <LoadingBox label="telemetry report" />
        )}

        {/* Period selector */}
        {state.report && !state.loading && (
          <div className="mb-6 flex flex-wrap items-center gap-3">
            <span className="text-sm font-semibold text-slate-700">
              Period:
            </span>
            <button
              onClick={() => shiftDays(-7)}
              className="rounded bg-white px-3 py-1.5 text-sm font-medium shadow-sm hover:bg-slate-100"
            >
              &larr; -7d
            </button>
            <span className="rounded-md bg-slate-100 px-4 py-1.5 text-sm font-mono text-slate-700">
              {formatDate(state.report.period.from)} &ndash;{" "}
              {formatDate(state.report.period.to)}
            </span>
            <button
              onClick={() => shiftDays(7)}
              className="rounded bg-white px-3 py-1.5 text-sm font-medium shadow-sm hover:bg-slate-100"
            >
              +7d &rarr;
            </button>
            <button
              onClick={setToLast7}
              className="rounded bg-blue-50 px-3 py-1.5 text-sm font-medium text-blue-700 shadow-sm hover:bg-blue-100"
            >
              Last 7 days
            </button>
          </div>
        )}

        {/* Report content */}
        {state.report && !state.loading && !state.error && (
          <div className="space-y-6">
            {/* Row 1: Summary cards */}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <MetricCard title="Total events">
                <p className="text-3xl font-bold text-slate-800">
                  {state.report.metrics.event_type_composition.reduce(
                    (a, r) => a + r.count,
                    0,
                  )}
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  across{" "}
                  {state.report.metrics.event_type_composition.length} types
                </p>
              </MetricCard>

              <MetricCard title="Warning events">
                <p className="text-3xl font-bold text-amber-600">
                  {state.report.metrics.warning_event_timeline.reduce(
                    (a, r) => a + r.warning_count,
                    0,
                  )}
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  in the selected period
                </p>
              </MetricCard>

              <MetricCard title="Order flow">
                <p className="text-3xl font-bold text-slate-800">
                  {state.report.metrics.order_flow_ratio?.ratio_in_to_out != null
                    ? `${state.report.metrics.order_flow_ratio.ratio_in_to_out}:1`
                    : "\u2014"}
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  inbound:outbound ratio
                </p>
              </MetricCard>

              <MetricCard title="Offices">
                <p className="text-3xl font-bold text-slate-800">
                  {state.report.metrics.event_volume_by_office.length}
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  {state.report.metrics.event_volume_by_office
                    .map((o) => `${o.office} (${o.total_events})`)
                    .join(", ")}
                </p>
              </MetricCard>
            </div>

            {/* Row 2: Events per day + Event type composition */}
            <div className="grid gap-6 lg:grid-cols-2">
              <MetricCard title="Events per day">
                {state.report.metrics.events_per_day.length > 0 ? (
                  <SimpleTable
                    headers={["Date", "Total events", "Unique types"]}
                    rows={state.report.metrics.events_per_day.map((r) => [
                      formatDate(r.date),
                      r.total_events,
                      r.unique_types,
                    ])}
                  />
                ) : (
                  <EmptyState
                    title="No data"
                    description="No events in this period."
                  />
                )}
              </MetricCard>

              <MetricCard title="Event type composition">
                {state.report.metrics.event_type_composition.length > 0 ? (
                  <div className="space-y-2">
                    {state.report.metrics.event_type_composition.map((r) => (
                      <MiniBar
                        key={r.event_type}
                        label={r.event_type}
                        value={r.count}
                        max={
                          state.report!.metrics.event_type_composition[0].count
                        }
                        color={
                          r.severity_modes.includes("warning")
                            ? "bg-amber-400"
                            : "bg-blue-500"
                        }
                      />
                    ))}
                  </div>
                ) : (
                  <EmptyState
                    title="No data"
                    description="No events in this period."
                  />
                )}
              </MetricCard>
            </div>

            {/* Row 3: Error rate + Auth failure rate */}
            <div className="grid gap-6 lg:grid-cols-2">
              <MetricCard title="Problem rate by event type">
                {state.report.metrics.error_rate_by_type.length > 0 ? (
                  <SimpleTable
                    headers={[
                      "Event type",
                      "Total",
                      "Problems",
                      "Rate (%)",
                    ]}
                    rows={state.report.metrics.error_rate_by_type.map((r) => [
                      r.event_type,
                      r.total_events,
                      r.problem_events,
                      `${r.problem_rate_pct}%`,
                    ])}
                  />
                ) : (
                  <EmptyState
                    title="No data"
                    description="No events in this period."
                  />
                )}
              </MetricCard>

              <MetricCard title="Auth failure rate">
                {state.report.metrics.auth_failure_rate &&
                state.report.metrics.auth_failure_rate.length > 0 ? (
                  <SimpleTable
                    headers={[
                      "Date",
                      "Attempts",
                      "Failures",
                      "Failure rate",
                    ]}
                    rows={state.report.metrics.auth_failure_rate.map(
                      (r) => [
                        formatDate(r.date),
                        r.total_attempts,
                        r.failures,
                        `${r.failure_rate_pct}%`,
                      ],
                    )}
                  />
                ) : (
                  <EmptyState
                    title="No auth events"
                    description="No login attempts in this period."
                  />
                )}
              </MetricCard>
            </div>

            {/* Row 4: Warning timeline + Office volume */}
            <div className="grid gap-6 lg:grid-cols-2">
              <MetricCard title="Warning event timeline">
                {state.report.metrics.warning_event_timeline.length > 0 ? (
                  <SimpleTable
                    headers={["Date", "Event type", "Warning count"]}
                    rows={state.report.metrics.warning_event_timeline.map(
                      (r) => [formatDate(r.date), r.event_type, r.warning_count],
                    )}
                  />
                ) : (
                  <EmptyState
                    title="No warnings"
                    description="No warning events in this period."
                  />
                )}
              </MetricCard>

              <MetricCard title="Event volume by office">
                {state.report.metrics.event_volume_by_office.length > 0 ? (
                  <div className="space-y-2">
                    {state.report.metrics.event_volume_by_office.map(
                      (r) => (
                        <MiniBar
                          key={r.office}
                          label={r.office}
                          value={r.total_events}
                          max={
                            state.report!.metrics.event_volume_by_office[0]
                              .total_events
                          }
                          color="bg-emerald-500"
                        />
                      ),
                    )}
                  </div>
                ) : (
                  <EmptyState
                    title="No data"
                    description="No office data in this period."
                  />
                )}
              </MetricCard>
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
