"use client";

import Link from "next/link";
import { useCallback, useEffect, useReducer } from "react";
import {
  CATEGORY_LABELS,
  OFFICE_LABELS,
  type AssetCategory,
  type AssetRecord,
} from "@/types/inventory";
import { getProducts } from "@/lib/inventory";

// ---------------------------------------------------------------------------
// Stock-level thresholds
//
// These define the visual indicator shown on each product row.
//
//   HEALTHY  : stock >= STOCK_LOW_THRESHOLD  → green
//   LOW      :  0  < stock < STOCK_LOW_THRESHOLD → amber
//   OUT      : stock <= 0                      → red
//
// Thresholds (customise per business need):
//   - STOCK_LOW_THRESHOLD = 5  (any product with 1–4 units is "low")
//   - OUT is always stock <= 0
// ---------------------------------------------------------------------------
const STOCK_LOW_THRESHOLD = 5;

type StockLevel = "healthy" | "low" | "out";

function stockLevel(currentStock: number): StockLevel {
  if (currentStock <= 0) return "out";
  if (currentStock < STOCK_LOW_THRESHOLD) return "low";
  return "healthy";
}

function stockColor(level: StockLevel): string {
  switch (level) {
    case "healthy":
      return "bg-emerald-100 text-emerald-800";
    case "low":
      return "bg-amber-100 text-amber-800";
    case "out":
      return "bg-red-100 text-red-800";
  }
}

function stockIndicator(currentStock: number) {
  const level = stockLevel(currentStock);
  const colorClass = stockColor(level);

  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-bold ${colorClass}`}
    >
      {/* Icon dot */}
      <span
        className={`size-2 rounded-full ${
          level === "healthy"
            ? "bg-emerald-500"
            : level === "low"
              ? "bg-amber-500"
              : "bg-red-500"
        }`}
        aria-hidden="true"
      />
      {currentStock}
      <span className="sr-only">
        {level === "healthy"
          ? "healthy stock"
          : level === "low"
            ? "low stock"
            : "out of stock"}
      </span>
    </span>
  );
}

function LoadingBox() {
  return (
    <div
      role="status"
      className="rounded-xl border border-emerald-200 bg-emerald-50 p-8 text-center font-semibold text-emerald-900"
    >
      Loading products...
    </div>
  );
}

function ApiErrorBox({
  message,
  onRetry,
}: {
  message: string;
  onRetry: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-xl border border-red-200 bg-red-50 p-6 text-center"
    >
      <p className="text-sm font-semibold text-red-900">{message}</p>
      <button
        onClick={onRetry}
        className="mt-3 rounded-md bg-red-700 px-4 py-2 text-sm font-bold text-white transition hover:bg-red-800"
      >
        Retry
      </button>
      <div className="mt-3">
        <Link
          href="/"
          className="text-sm font-medium text-red-800 underline decoration-red-300 underline-offset-2 hover:decoration-red-500"
        >
          Back to home
        </Link>
      </div>
    </div>
  );
}

function EmptyState() {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-16 text-center">
      <p className="text-lg font-bold text-slate-800">No products found</p>
      <p className="mt-2 text-sm text-slate-500">
        There are no products registered in inventory yet.
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Human-readable error map
// ---------------------------------------------------------------------------

const HUMAN_ERRORS: Record<string, string> = {
  "Could not load products": "The product list is temporarily unavailable.",
};

function toHumanError(raw: string): string {
  for (const [key, human] of Object.entries(HUMAN_ERRORS)) {
    if (raw.includes(key)) return human;
  }
  return "Something unexpected happened. Please try again or contact support.";
}

// ---------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------

interface PageState {
  products: AssetRecord[];
  filterCategory: string;
  filterOffice: string;
  loading: boolean;
  error: string;
}

type Action =
  | { kind: "set-products"; products: AssetRecord[] }
  | { kind: "set-loading"; loading: boolean }
  | { kind: "set-error"; error: string }
  | { kind: "set-filter-category"; category: string }
  | { kind: "set-filter-office"; office: string };

function reducer(state: PageState, action: Action): PageState {
  switch (action.kind) {
    case "set-products":
      return { ...state, products: action.products };
    case "set-loading":
      return { ...state, loading: action.loading };
    case "set-error":
      return { ...state, error: action.error };
    case "set-filter-category":
      return { ...state, filterCategory: action.category };
    case "set-filter-office":
      return { ...state, filterOffice: action.office };
  }
}

const INITIAL: PageState = {
  products: [],
  filterCategory: "",
  filterOffice: "",
  loading: true,
  error: "",
};

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

export default function ProductsPage() {
  const [state, dispatch] = useReducer(reducer, INITIAL);

  const loadProducts = useCallback(async () => {
    dispatch({ kind: "set-loading", loading: true });
    dispatch({ kind: "set-error", error: "" });
    try {
      const products = await getProducts();
      dispatch({ kind: "set-products", products });
    } catch (caught) {
      const raw = caught instanceof Error ? caught.message : "";
      dispatch({
        kind: "set-error",
        error: raw ? toHumanError(raw) : "The product list is temporarily unavailable.",
      });
    } finally {
      dispatch({ kind: "set-loading", loading: false });
    }
  }, []);

  useEffect(() => {
    loadProducts();
  }, [loadProducts]);

  // -----------------------------------------------------------------------
  // Filters
  // -----------------------------------------------------------------------

  const VALID_CATEGORY_FILTERS = [
    "",
    "hardware",
    "peripherals",
    "office_supplies",
    "training_materials",
  ] as const;

  const VALID_OFFICE_FILTERS = ["", "Valencia", "Miami"] as const;

  function categoryLabel(value: string): string {
    if (value === "") return "All categories";
    return CATEGORY_LABELS[value as AssetCategory] ?? value;
  }

  function officeLabel(value: string): string {
    if (value === "") return "All offices";
    return OFFICE_LABELS[value as "Valencia" | "Miami"] ?? value;
  }

  // -----------------------------------------------------------------------
  // Render
  // -----------------------------------------------------------------------

  const filtered = state.products.filter((p) => {
    if (state.filterCategory && p.category !== state.filterCategory) return false;
    if (state.filterOffice && p.office !== state.filterOffice) return false;
    return true;
  });

  return (
    <main className="min-h-screen bg-slate-50 text-slate-900">
      {/* Header */}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-4 lg:px-8">
          <Link
            href="/"
            className="flex items-center gap-3"
            aria-label="Nexova backoffice home"
          >
            <span className="grid size-9 place-items-center rounded-md bg-emerald-700 font-bold text-white">
              N
            </span>
            <span className="font-semibold">
              Nexova{" "}
              <span className="text-xs font-medium uppercase text-emerald-700">
                Backoffice
              </span>
            </span>
          </Link>
          <Link
            href="/"
            className="text-sm font-semibold text-emerald-800 hover:underline"
          >
            &larr; Dashboard
          </Link>
        </div>
      </header>

      {/* Hero */}
      <section className="bg-slate-950 px-5 py-9 text-white sm:px-9">
        <div className="mx-auto max-w-7xl">
          <p className="font-mono text-xs font-semibold uppercase tracking-[0.18em] text-emerald-300">
            Operations &middot; Inventory management
          </p>
          <div className="mt-3 flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
            <div>
              <h1 className="text-3xl font-bold sm:text-5xl">
                Products &amp; Stock
              </h1>
              <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-300">
                View all equipment, peripherals, office supplies, and training materials
                with real-time stock levels. Register inbound deliveries or outbound
                allocations directly from each product.
              </p>
            </div>
            <Link
              href="/inventory/orders"
              className="inline-flex rounded-md bg-emerald-700 px-4 py-2 text-sm font-bold text-white hover:bg-emerald-800"
            >
              View order history
            </Link>
          </div>
        </div>
      </section>

      {/* Main content */}
      <div className="mx-auto max-w-7xl px-5 py-8 lg:px-8">
        {/* Error state */}
        {state.error && (
          <ApiErrorBox message={state.error} onRetry={loadProducts} />
        )}

        {/* Loading state */}
        {state.loading && !state.error && <LoadingBox />}

        {/* Loaded state */}
        {!state.loading && !state.error && (
          <>
            {/* Filters */}
            <div className="mb-6 flex flex-wrap items-center gap-4">
              <label className="flex items-center gap-2 text-sm font-medium text-slate-700">
                Category
                <select
                  value={state.filterCategory}
                  onChange={(e) =>
                    dispatch({
                      kind: "set-filter-category",
                      category: e.target.value,
                    })
                  }
                  className="rounded-md border border-slate-300 px-3 py-1.5 text-sm shadow-sm"
                >
                  {VALID_CATEGORY_FILTERS.map((v) => (
                    <option key={v} value={v}>
                      {categoryLabel(v)}
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex items-center gap-2 text-sm font-medium text-slate-700">
                Office
                <select
                  value={state.filterOffice}
                  onChange={(e) =>
                    dispatch({
                      kind: "set-filter-office",
                      office: e.target.value,
                    })
                  }
                  className="rounded-md border border-slate-300 px-3 py-1.5 text-sm shadow-sm"
                >
                  {VALID_OFFICE_FILTERS.map((v) => (
                    <option key={v} value={v}>
                      {officeLabel(v)}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {/* Empty state */}
            {filtered.length === 0 && <EmptyState />}

            {/* Table */}
            {filtered.length > 0 && (
              <div className="overflow-x-auto rounded-xl bg-white shadow-sm">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50">
                      <th className="px-4 py-3 font-semibold text-slate-600 uppercase tracking-wide">
                        Product
                      </th>
                      <th className="px-4 py-3 font-semibold text-slate-600 uppercase tracking-wide">
                        SKU
                      </th>
                      <th className="px-4 py-3 font-semibold text-slate-600 uppercase tracking-wide">
                        Category
                      </th>
                      <th className="px-4 py-3 font-semibold text-slate-600 uppercase tracking-wide">
                        Office
                      </th>
                      <th className="px-4 py-3 text-right font-semibold text-slate-600 uppercase tracking-wide">
                        In stock
                      </th>
                      <th className="px-4 py-3 text-center font-semibold text-slate-600 uppercase tracking-wide">
                        Actions
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.map((product) => (
                      <tr
                        key={product.id}
                        className="border-b border-slate-100 hover:bg-slate-50"
                      >
                        <td className="px-4 py-3 font-medium text-slate-900">
                          {product.name}
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-slate-500">
                          {product.sku}
                        </td>
                        <td className="px-4 py-3 text-slate-700">
                          {CATEGORY_LABELS[product.category] ?? product.category}
                        </td>
                        <td className="px-4 py-3 text-slate-700">
                          {OFFICE_LABELS[product.office] ?? product.office}
                        </td>
                        <td className="px-4 py-3 text-right">
                          {stockIndicator(product.current_stock)}
                        </td>
                        <td className="px-4 py-3 text-center">
                          <div className="flex items-center justify-center gap-2">
                            <Link
                              href={`/inventory/orders/inbound?asset_id=${product.id}`}
                              className="inline-flex items-center gap-1 rounded-md bg-blue-100 px-2.5 py-1 text-xs font-bold text-blue-800 hover:bg-blue-200 hover:text-blue-900"
                            >
                              <span aria-hidden="true" className="text-xs">&darr;</span>
                              Inbound
                            </Link>
                            <Link
                              href={`/inventory/orders/outbound?asset_id=${product.id}`}
                              className="inline-flex items-center gap-1 rounded-md bg-amber-100 px-2.5 py-1 text-xs font-bold text-amber-800 hover:bg-amber-200 hover:text-amber-900"
                            >
                              <span aria-hidden="true" className="text-xs">&uarr;</span>
                              Outbound
                            </Link>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {/* Summary bar */}
            <div className="mt-6 text-xs text-slate-400">
              Showing {filtered.length} of {state.products.length} product
              {state.products.length === 1 ? "" : "s"}.
              <span className="mx-1">&middot;</span>
              <span className="inline-flex items-center gap-1">
                <span className="size-2 rounded-full bg-emerald-500" aria-hidden="true" />
                Healthy (&ge;{STOCK_LOW_THRESHOLD})
              </span>
              <span className="mx-1">&middot;</span>
              <span className="inline-flex items-center gap-1">
                <span className="size-2 rounded-full bg-amber-500" aria-hidden="true" />
                Low (&lt;{STOCK_LOW_THRESHOLD})
              </span>
              <span className="mx-1">&middot;</span>
              <span className="inline-flex items-center gap-1">
                <span className="size-2 rounded-full bg-red-500" aria-hidden="true" />
                Out of stock
              </span>
            </div>
          </>
        )}
      </div>
    </main>
  );
}