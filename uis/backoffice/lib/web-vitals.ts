/**
 * Web Vitals instrumentation for telemetry.
 *
 * In Next.js, the `reportWebVitals` function (defined in app/layout.tsx or
 * _app.tsx) receives core Web Vital metric objects. This module sends them
 * through the TelemetryService as performance telemetry events.
 *
 * Metric names reported by Next.js:
 *   - TTFB (Time to First Byte)
 *   - FCP (First Contentful Paint)
 *   - LCP (Largest Contentful Paint)
 *   - CLS (Cumulative Layout Shift)
 *   - FID (First Input Delay) / INP (Interaction to Next Paint)
 *   - Next.js-specific: Next.js-hydration, Next.js-route-change-to-render,
 *     Next.js-render
 */

import { track } from "@/lib/telemetry";

export interface WebVitalMetric {
  id: string;
  name: string;
  value: number;
  rating?: "good" | "needs-improvement" | "poor";
  delta?: number;
  navigationType?: string;
  attribution?: Array<{ [key: string]: unknown }>;
}

const VITAL_LABELS: Record<string, string> = {
  TTFB: "ttfb",
  FCP: "fcp",
  LCP: "lcp",
  CLS: "cls",
  FID: "fid",
  INP: "inp",
  "Next.js-hydration": "next_hydration",
  "Next.js-route-change-to-render": "next_route_render",
  "Next.js-render": "next_render",
};

/**
 * Convert a Web Vital name to a simple label value for telemetry properties.
 */
function vitalLabel(name: string): string {
  return VITAL_LABELS[name] ?? name.toLowerCase().replace(/\s+/g, "_");
}

/**
 * Send a single Web Vital metric through the telemetry service.
 *
 * Uses `api_latency_high` as the event type since the schema doesn't define a
 * dedicated web_vital event. The metric name and value are embedded in the
 * `endpoint` and `duration_ms` fields.
 *
 * @param metric - The Web Vital metric object from Next.js reportWebVitals.
 */
export function trackWebVital(metric: WebVitalMetric): void {
  const label = vitalLabel(metric.name);

  track("api_latency_high", {
    endpoint: `web_vital_${label}`,
    method: "GET",
    duration_ms: Math.round(metric.value),
    threshold_ms: 0,
  });
}

/**
 * Create a `reportWebVitals` callback for Next.js.
 *
 * Usage in `app/layout.tsx`:
 * ```ts
 * import { reportWebVitals } from "@/lib/web-vitals";
 * export { reportWebVitals };
 * ```
 */
export function reportWebVitals(metric: WebVitalMetric): void {
  trackWebVital(metric);
}