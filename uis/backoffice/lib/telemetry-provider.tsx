/**
 * TelemetryProvider — global error capture, page view tracking, and
 * performance monitoring for the Nexova backoffice.
 *
 * Wrap the root layout with this provider to automatically instrument:
 *   - window.onerror (uncaught JS errors)
 *   - window.onunhandledrejection (unhandled promise rejections)
 *   - Page view tracking on route changes
 *   - Page load performance (DOMContentLoaded → load)
 */

"use client";

import { usePathname } from "next/navigation";
import { Component, type ErrorInfo, type ReactNode, useEffect, useRef } from "react";
import { track } from "@/lib/telemetry";
import { getToken } from "@/lib/auth";

// ---------------------------------------------------------------------------
// Page view tracking
// ---------------------------------------------------------------------------

/**
 * Mapping from URL path patterns to backoffice page section names
 * using the dot notation defined in event-schemas.json.
 */
function pathToPageSection(pathname: string): string {
  const path = pathname.replace(/\/$/, "") || "/";

  // Exact matches
  if (path === "/") return "dashboard";
  if (path === "/login") return "auth.login";
  if (path === "/register") return "auth.register";
  if (path === "/forgot-password") return "auth.forgot_password";
  if (path === "/reset-password") return "auth.reset_password";

  // Prefix matches
  if (path.startsWith("/inventory/products")) return "inventory.products";
  if (path.startsWith("/inventory/orders/inbound")) return "inventory.orders.inbound";
  if (path.startsWith("/inventory/orders/outbound")) return "inventory.orders.outbound";
  if (path.startsWith("/inventory/orders")) return "inventory.orders";
  if (path.startsWith("/inventory")) return "inventory";
  if (path.startsWith("/candidates")) return "candidates";
  if (path.startsWith("/suppliers")) return "suppliers";
  if (path.startsWith("/incidents")) return "incidents.analyze";
  if (path.startsWith("/business-model")) return "business_model";
  if (path.startsWith("/account")) return "account";

  return path.slice(1).replace(/\//g, ".") || "unknown";
}

/**
 * Track a page view event.
 * Call this on route change to instrument navigation.
 */
function trackPageView(pathname: string): void {
  const page = pathToPageSection(pathname);

  // Decode user_id from stored JWT for the required field
  let userId = "";
  try {
    const token = getToken();
    if (token) {
      const payload = JSON.parse(atob(token.split(".")[1]));
      userId = payload.sub ?? payload.id ?? payload.user_id ?? "";
    }
  } catch {
    // ignore malformed token
  }

  track("backoffice_page_viewed", {
    page,
    user_id: userId,
  });
}

/**
 * Track page load performance.
 * Measures the time from navigation start to DOM interactive / fully loaded.
 */
function trackPerformance(): void {
  if (typeof window === "undefined" || !window.performance) return;

  // Wait for the load event to fire (page fully loaded).
  // Use requestIdleCallback or setTimeout to avoid blocking the critical path.
  const measure = () => {
    const perf = window.performance;
    const nav = perf.getEntriesByType("navigation")[0] as
      | PerformanceNavigationTiming
      | undefined;

    if (nav) {
      const loadEventEnd = nav.loadEventEnd;
      const domContentLoaded = nav.domContentLoadedEventEnd;

      track("api_latency_high", {
        endpoint: "page_load",
        method: "GET",
        duration_ms: Math.round(loadEventEnd - domContentLoaded),
        threshold_ms: 0,
      });
    }
  };

  if (document.readyState === "complete") {
    // Use setTimeout to defer — telemetry must not block rendering.
    setTimeout(measure, 0);
  } else {
    window.addEventListener("load", () => setTimeout(measure, 0), { once: true });
  }
}

// ---------------------------------------------------------------------------
// Error tracking
// ---------------------------------------------------------------------------

/**
 * Initialise global error handlers for telemetry.
 * These are attached once when the provider mounts.
 */
function initErrorTracking(): () => void {
  const originalOnError = window.onerror;
  const originalOnRejection = window.onunhandledrejection;

  /**
   * Capture uncaught JavaScript errors.
   */
  window.onerror = (
    message: string | Event,
    source?: string,
    lineno?: number,
    colno?: number,
    error?: Error,
  ): boolean | undefined => {
    const errorMessage =
      typeof message === "string" ? message : message instanceof Event ? message.type : "Unknown error";

    track("api_error_response", {
      endpoint: source || "client-side",
      method: "GET",
      status_code: 500,
      error_detail: errorMessage.slice(0, 500),
    });

    // Call original handler if it existed.
    if (originalOnError) {
      return originalOnError.call(window, message, source, lineno, colno, error);
    }
    return false;
  };

  /**
   * Capture unhandled promise rejections.
   */
  window.onunhandledrejection = (event: PromiseRejectionEvent): void => {
    const reason =
      event.reason instanceof Error
        ? event.reason.message.slice(0, 500)
        : String(event.reason).slice(0, 500);

    track("api_error_response", {
      endpoint: "unhandled_promise_rejection",
      method: "GET",
      status_code: 500,
      error_detail: reason,
    });

    // Call original handler if it existed.
    if (originalOnRejection) {
      originalOnRejection.call(window, event);
    }
  };

  // Return cleanup function.
  return () => {
    window.onerror = originalOnError;
    window.onunhandledrejection = originalOnRejection;
  };
}

// ---------------------------------------------------------------------------
// Error Boundary for React render errors
// ---------------------------------------------------------------------------

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
}

class TelemetryErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // Track React render errors as telemetry events.
    track("api_error_response", {
      endpoint: "react_error_boundary",
      method: "GET",
      status_code: 500,
      error_detail: `React error: ${error.message.slice(0, 500)}`,
    });
  }

  render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-screen items-center justify-center bg-slate-50">
          <div className="rounded-xl bg-white p-8 shadow-sm text-center max-w-md">
            <h1 className="text-xl font-bold text-slate-900 mb-2">Something went wrong</h1>
            <p className="text-sm text-slate-600 mb-4">
              An unexpected error occurred. The team has been notified.
            </p>
            <button
              onClick={() => {
                this.setState({ hasError: false });
                window.location.href = "/";
              }}
              className="rounded-md bg-emerald-700 px-4 py-2 text-sm font-bold text-white hover:bg-emerald-800"
            >
              Go to dashboard
            </button>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}

// ---------------------------------------------------------------------------
// Provider component
// ---------------------------------------------------------------------------

interface TelemetryProviderProps {
  children: ReactNode;
}

/**
 * TelemetryProvider — wrap this around the root layout.
 *
 * Initialises:
 *   1. Global error tracking (window.onerror, unhandledrejection)
 *   2. React Error Boundary
 *   3. Page view tracking on route changes
 *   4. Page load performance measurement
 */
export function TelemetryProvider({ children }: TelemetryProviderProps) {
  const pathname = usePathname();
  const prevPathRef = useRef<string | null>(null);

  // Initialise error tracking once on mount.
  useEffect(() => {
    const cleanup = initErrorTracking();
    return cleanup;
  }, []);

  // Track page view on every route change.
  useEffect(() => {
    if (prevPathRef.current !== pathname) {
      prevPathRef.current = pathname;
      trackPageView(pathname);
    }
  }, [pathname]);

  // Track page load performance once on mount.
  useEffect(() => {
    trackPerformance();
  }, []);

  return <TelemetryErrorBoundary>{children}</TelemetryErrorBoundary>;
}