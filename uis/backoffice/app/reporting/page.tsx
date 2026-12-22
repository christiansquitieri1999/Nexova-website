"use client";

import { useCallback, useEffect, useReducer } from "react";
import { PageHeader } from "@/components/ui/page-header";
import { PageHero } from "@/components/ui/page-hero";
import { LoadingBox } from "@/components/ui/loading-box";
import { ErrorAlert } from "@/components/ui/error-alert";
import { EmptyState } from "@/components/ui/empty-state";

// ---------------------------------------------------------------------------
// Types matching the reporting endpoint response (BRIEFING section 6)
// ---------------------------------------------------------------------------

interface KpiEntry {
  office: string;
  programme_id: string;
  total_material_cost: number;
  kits_delivered_count: number;
  shortage_events_count: number;
  cost_variance_events_count: number;
  currency: string;
}

interface WeeklyPerformanceReport {
  week_start: string;
  entries: KpiEntry[];
}

interface PipelineRun {
  id: string;
  pipeline_name: string;
  week_start: string | null;
  triggered_by: string;
  status: string;
  started_at: string | null;
  ended_at: string | null;
  events_processed: number | null;
  rows_upserted: number | null;
  error_stage: string | null;
  error_message: string | null;
}

// ---------------------------------------------------------------------------
// State management
// ---------------------------------------------------------------------------

interface ReportState {
  report: WeeklyPerformanceReport | null;
  latestRun: PipelineRun | null;
  loading: boolean;
  error: string;
  selectedWeek: string; // ISO date string or "" for "latest"
}

type ReportAction =
  | { kind: "loading" }
  | { kind: "loaded"; report: WeeklyPerformanceReport; latestRun: PipelineRun | null }
  | { kind: "failed"; error: string }
  | { kind: "selectWeek"; week: string };

function reportReducer(state: ReportState, action: ReportAction): ReportState {
  switch (action.kind) {
    case "loading":
      return { ...state, loading: true, error: "" };
    case "loaded":
      return { ...state, report: action.report, latestRun: action.latestRun, loading: false, error: "" };
    case "failed":
      return { ...state, loading: false, error: action.error };
    case "selectWeek":
      return { ...state, selectedWeek: action.week };
  }
}

const INITIAL_STATE: ReportState = {
  report: null,
  latestRun: null,
  loading: true,
  error: "",
  selectedWeek: "", // empty = latest computed week
};

// ---------------------------------------------------------------------------
// API base URL (same pattern as telemetry dashboard)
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

function formatCurrency(amount: number, currency: string): string {
  return new Intl.NumberFormat("en-GB", {
    style: "currency",
    currency: currency,
    minimumFractionDigits: 2,
  }).format(amount);
}

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

function MetricCard({
  title,
  subtitle,
  children,
}: {
  title: string;
  children: React.ReactNode;
  subtitle?: string;
}) {
  return (
    <div className="overflow-hidden rounded-xl bg-white shadow-sm">
      <div className="border-b border-slate-200 bg-slate-50 px-5 py-3">
        <h2 className="text-sm font-bold uppercase tracking-wide text-slate-600">
          {title}
        </h2>
        {subtitle && (
          <p className="mt-0.5 text-xs text-slate-400">{subtitle}</p>
        )}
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

function StatusBadge({ status }: { status: string }) {
  const colors: Record<string, string> = {
    completed: "bg-emerald-100 text-emerald-800",
    failed: "bg-red-100 text-red-800",
    running: "bg-blue-100 text-blue-800",
  };
  const cls = colors[status] ?? "bg-slate-100 text-slate-600";
  return (
    <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-semibold ${cls}`}>
      {status}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Summary KPIs row (one card per KPI from BRIEFING)
// ---------------------------------------------------------------------------

function KpiSummaryCards({ entries }: { entries: KpiEntry[] }) {
  const totalMaterialCost = entries.reduce((s, e) => s + e.total_material_cost, 0);
  const totalKits = entries.reduce((s, e) => s + e.kits_delivered_count, 0);
  const totalShortages = entries.reduce((s, e) => s + e.shortage_events_count, 0);
  const totalVariances = entries.reduce((s, e) => s + e.cost_variance_events_count, 0);
  const offices = [...new Set(entries.map((e) => e.office))].join(", ");
  // Determine primary currency (assume single-currency per office, but show both if mixed)
  const currencies = [...new Set(entries.map((e) => e.currency))];

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <MetricCard title="Material Cost per Office/Programme" subtitle={`${offices} · ${currencies.join("/")}`}>
        <p className="text-3xl font-bold text-slate-800">
          {currencies.length === 1
            ? formatCurrency(totalMaterialCost, currencies[0])
            : totalMaterialCost.toLocaleString("en-GB", { minimumFractionDigits: 2 })}
        </p>
        <p className="mt-1 text-xs text-slate-500">
          Total material investment across {entries.length} programme(s)
        </p>
      </MetricCard>

      <MetricCard title="Kits Delivered" subtitle="Adoption signal">
        <p className="text-3xl font-bold text-emerald-600">
          {totalKits.toLocaleString("en-GB")}
        </p>
        <p className="mt-1 text-xs text-slate-500">
          {plural(totalKits, "kit")} delivered this week
        </p>
      </MetricCard>

      <MetricCard title="Shortage Frequency" subtitle="Leading indicator">
        <p className={`text-3xl font-bold ${totalShortages > 0 ? "text-amber-600" : "text-slate-800"}`}>
          {totalShortages.toLocaleString("en-GB")}
        </p>
        <p className="mt-1 text-xs text-slate-500">
          {totalShortages === 0
            ? "No stock shortages — all programmes well supplied"
            : plural(totalShortages, "shortage") + " recorded this week"}
        </p>
      </MetricCard>

      <MetricCard title="Cost Variance Frequency" subtitle="Supplier signal">
        <p className={`text-3xl font-bold ${totalVariances > 0 ? "text-amber-600" : "text-slate-800"}`}>
          {totalVariances.toLocaleString("en-GB")}
        </p>
        <p className="mt-1 text-xs text-slate-500">
          {totalVariances === 0
            ? "No abnormal cost spikes detected"
            : plural(totalVariances, "variance") + " detected this week"}
        </p>
      </MetricCard>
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
  suffix = "",
  color = "bg-blue-500",
}: {
  value: number;
  max: number;
  label: string;
  suffix?: string;
  color?: string;
}) {
  const pct = max > 0 ? (value / max) * 100 : 0;
  return (
    <div className="flex items-center gap-3">
      <span className="w-40 truncate text-right text-xs text-slate-600">
        {label}
      </span>
      <div className="h-4 flex-1 rounded bg-slate-100">
        <div
          className={`h-full rounded ${color}`}
          style={{ width: `${Math.max(pct, 2)}%` }}
        />
      </div>
      <span className="w-24 text-right text-xs font-semibold text-slate-700">
        {value.toLocaleString("en-GB")}{suffix}
      </span>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Page component
// ---------------------------------------------------------------------------

export default function ReportingDashboardPage() {
  const [state, dispatch] = useReducer(reportReducer, INITIAL_STATE);

  const loadReport = useCallback(
    async (week?: string) => {
      dispatch({ kind: "loading" });
      try {
        // Build URL for KPI endpoint
        const kpiParams = new URLSearchParams();
        if (week) kpiParams.set("week_start", week);
        const kpiUrl = `${API_BASE}/reporting/weekly-office-program-performance?${kpiParams.toString()}`;
        const kpiRes = await fetch(kpiUrl);

        // Also fetch latest run status (best-effort)
        const runUrl = `${API_BASE}/reporting/pipeline-runs/latest`;
        const runRes = await fetch(runUrl);

        if (!kpiRes.ok) {
          if (kpiRes.status === 404) {
            // No data yet — show empty state
            dispatch({
              kind: "loaded",
              report: { week_start: week ?? "", entries: [] },
              latestRun: runRes.ok ? await runRes.json() : null,
            });
            return;
          }
          throw new Error(`KPI API returned ${kpiRes.status}`);
        }

        const kpiData: WeeklyPerformanceReport = await kpiRes.json();
        const runData: PipelineRun | null = runRes.ok ? await runRes.json() : null;
        dispatch({ kind: "loaded", report: kpiData, latestRun: runData });
      } catch (caught) {
        dispatch({
          kind: "failed",
          error:
            caught instanceof Error
              ? caught.message
              : "Failed to load the weekly performance report.",
        });
      }
    },
    [],
  );

  useEffect(() => {
    void loadReport(state.selectedWeek || undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.selectedWeek]);

  const report = state.report;
  const entries = report?.entries ?? [];

  // Aggregate totals for mini-bars per office
  const officeSummary = entries.reduce<Record<string, { cost: number; kits: number; shortages: number; variances: number; currency: string }>>(
    (acc, e) => {
      if (!acc[e.office]) acc[e.office] = { cost: 0, kits: 0, shortages: 0, variances: 0, currency: e.currency };
      acc[e.office].cost += e.total_material_cost;
      acc[e.office].kits += e.kits_delivered_count;
      acc[e.office].shortages += e.shortage_events_count;
      acc[e.office].variances += e.cost_variance_events_count;
      return acc;
    },
    {},
  );
  const officeNames = Object.keys(officeSummary);
  const maxKits = Math.max(...Object.values(officeSummary).map((o) => o.kits), 1);

  return (
    <main className="min-h-screen bg-slate-50 text-slate-900">
      <PageHeader primaryHref="/" primaryLabel="\u2190 Dashboard" />

      <PageHero
        context="Leadership \u00b7 Weekly Report"
        title="Weekly Office & Programme Performance"
        description="Business performance KPIs for Laura (CEO) and Elena (L&D Manager). Data sourced from the weekly ETL pipeline."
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
          <LoadingBox label="weekly performance report" />
        )}

        {/* Report content */}
        {!state.loading && !state.error && (
          <>
            {/* Period and pipeline status */}
            <div className="mb-6 flex flex-wrap items-center gap-4">
              {report && report.week_start && (
                <span className="rounded-md bg-white px-4 py-2 text-sm font-semibold shadow-sm">
                  Week of {formatDate(report.week_start)}
                </span>
              )}

              {state.latestRun && (
                <div className="flex items-center gap-2 text-xs text-slate-500">
                  <span>Pipeline:</span>
                  <StatusBadge status={state.latestRun.status} />
                  {state.latestRun.ended_at && (
                    <span>
                      {formatDate(state.latestRun.ended_at.slice(0, 10))}
                    </span>
                  )}
                  {state.latestRun.events_processed != null && (
                    <span>
                      {state.latestRun.events_processed} events processed
                    </span>
                  )}
                </div>
              )}
            </div>

            {entries.length === 0 ? (
              <div className="rounded-xl bg-white p-12 shadow-sm">
                <EmptyState
                  title="No data yet"
                  description="The weekly performance report has not been computed yet. Run the pipeline or check back after the next scheduled execution."
                />
              </div>
            ) : (
              <div className="space-y-6">
                {/* KPI summary cards — one per KPI from the BRIEFING */}
                <KpiSummaryCards entries={entries} />

                {/* Office comparison: Kits Delivered per office */}
                <MetricCard title="Kits Delivered by Office" subtitle="Adoption per location">
                  {officeNames.length > 0 ? (
                    <div className="space-y-3">
                      {officeNames.map((office) => (
                        <div key={office} className="space-y-1">
                          <div className="flex items-center justify-between">
                            <span className="text-sm font-semibold capitalize text-slate-700">
                              {office}
                            </span>
                            <span className="text-sm font-bold text-slate-800">
                              {officeSummary[office].kits.toLocaleString("en-GB")} kits
                            </span>
                          </div>
                          <MiniBar
                            label=""
                            value={officeSummary[office].kits}
                            max={maxKits}
                            color={
                              officeSummary[office].kits > 0
                                ? "bg-emerald-500"
                                : "bg-slate-200"
                            }
                          />
                        </div>
                      ))}
                    </div>
                  ) : (
                    <EmptyState title="No data" description="No office data available." />
                  )}
                </MetricCard>

                {/* Per-office/programme detail table */}
                <MetricCard
                  title="Detail by Office & Programme"
                  subtitle={`${entries.length} row(s) at (office, programme_id, week_start) grain`}
                >
                  <SimpleTable
                    headers={[
                      "Office",
                      "Programme",
                      "Material Cost",
                      "Kits Delivered",
                      "Shortages",
                      "Cost Variances",
                      "Currency",
                    ]}
                    rows={entries.map((e) => [
                      e.office.charAt(0).toUpperCase() + e.office.slice(1),
                      e.programme_id,
                      formatCurrency(e.total_material_cost, e.currency),
                      e.kits_delivered_count,
                      e.shortage_events_count,
                      e.cost_variance_events_count,
                      e.currency,
                    ])}
                  />
                </MetricCard>

                {/* Material Cost per office mini-bars */}
                <MetricCard title="Material Cost by Office" subtitle="Investment per location">
                  {officeNames.length > 0 ? (
                    <div className="space-y-3">
                      {officeNames.map((office) => (
                        <div key={office} className="space-y-1">
                          <div className="flex items-center justify-between">
                            <span className="text-sm font-semibold capitalize text-slate-700">
                              {office}
                            </span>
                            <span className="text-sm font-bold text-slate-800">
                              {formatCurrency(officeSummary[office].cost, officeSummary[office].currency)}
                            </span>
                          </div>
                          <MiniBar
                            label=""
                            value={officeSummary[office].cost}
                            max={Math.max(...Object.values(officeSummary).map((o) => o.cost), 1)}
                            color="bg-purple-500"
                          />
                        </div>
                      ))}
                    </div>
                  ) : (
                    <EmptyState title="No data" description="No cost data available." />
                  )}
                </MetricCard>

                {/* Shortage & Variance alerts */}
                <div className="grid gap-6 lg:grid-cols-2">
                  <MetricCard title="Shortage Events by Office/Programme" subtitle="Reorder signals">
                    {entries.filter((e) => e.shortage_events_count > 0).length > 0 ? (
                      <SimpleTable
                        headers={["Office", "Programme", "Shortages"]}
                        rows={entries
                          .filter((e) => e.shortage_events_count > 0)
                          .map((e) => [
                            e.office.charAt(0).toUpperCase() + e.office.slice(1),
                            e.programme_id,
                            e.shortage_events_count,
                          ])}
                      />
                    ) : (
                      <EmptyState
                        title="No shortages"
                        description="All programmes have sufficient stock levels."
                      />
                    )}
                  </MetricCard>

                  <MetricCard title="Cost Variance Events by Office/Programme" subtitle="Supplier cost alerts">
                    {entries.filter((e) => e.cost_variance_events_count > 0).length > 0 ? (
                      <SimpleTable
                        headers={["Office", "Programme", "Variances"]}
                        rows={entries
                          .filter((e) => e.cost_variance_events_count > 0)
                          .map((e) => [
                            e.office.charAt(0).toUpperCase() + e.office.slice(1),
                            e.programme_id,
                            e.cost_variance_events_count,
                          ])}
                      />
                    ) : (
                      <EmptyState
                        title="No variances"
                        description="No abnormal cost spikes detected this week."
                      />
                    )}
                  </MetricCard>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </main>
  );
}