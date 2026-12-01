"use client";

import Link from "next/link";
import { useCallback, useEffect, useReducer } from "react";
import { getOrders } from "@/lib/inventory";
import type { OrderRecord } from "@/types/inventory";

interface OrdersState {
  orders: OrderRecord[];
  loading: boolean;
  error: string;
}

type OrdersAction =
  | { kind: "loading" }
  | { kind: "loaded"; orders: OrderRecord[] }
  | { kind: "failed"; error: string };

function ordersReducer(
  state: OrdersState,
  action: OrdersAction,
): OrdersState {
  switch (action.kind) {
    case "loading":
      return { ...state, loading: true, error: "" };
    case "loaded":
      return { orders: action.orders, loading: false, error: "" };
    case "failed":
      return { ...state, loading: false, error: action.error };
  }
}

const INITIAL_STATE: OrdersState = {
  orders: [],
  loading: true,
  error: "",
};

function formatCreatedAt(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function OrderTypeBadge({ order }: { order: OrderRecord }) {
  if (order.order_type === "inbound") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-blue-100 px-2.5 py-1 text-xs font-bold text-blue-800">
        <span aria-hidden="true">↓</span>
        Inbound · Asset entry
      </span>
    );
  }

  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-100 px-2.5 py-1 text-xs font-bold text-amber-900">
      <span aria-hidden="true">↑</span>
      Outbound · Asset exit
    </span>
  );
}

export default function OrdersHistoryPage() {
  const [state, dispatch] = useReducer(ordersReducer, INITIAL_STATE);

  const loadOrders = useCallback(async () => {
    dispatch({ kind: "loading" });
    try {
      dispatch({ kind: "loaded", orders: await getOrders() });
    } catch (caught) {
      dispatch({
        kind: "failed",
        error:
          caught instanceof Error
            ? caught.message
            : "The inventory order history is temporarily unavailable.",
      });
    }
  }, []);

  useEffect(() => {
    void loadOrders();
  }, [loadOrders]);

  return (
    <main className="min-h-screen bg-slate-50 text-slate-900">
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
            href="/inventory/products"
            className="text-sm font-semibold text-emerald-800 hover:underline"
          >
            &larr; Products &amp; stock
          </Link>
        </div>
      </header>

      <section className="bg-slate-950 px-5 py-9 text-white sm:px-9">
        <div className="mx-auto max-w-7xl">
          <p className="font-mono text-xs font-semibold uppercase tracking-[0.18em] text-emerald-300">
            Operations &middot; Inventory management
          </p>
          <h1 className="mt-3 text-3xl font-bold sm:text-5xl">
            Asset order history
          </h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-300">
            Read-only history of inbound deliveries and outbound allocations or
            consumption recorded for Nexova assets.
          </p>
        </div>
      </section>

      <div className="mx-auto max-w-7xl px-5 py-8 lg:px-8">
        {state.error && (
          <div
            role="alert"
            className="rounded-xl border border-red-200 bg-red-50 p-6 text-center"
          >
            <p className="text-sm font-semibold text-red-900">{state.error}</p>
            <button
              type="button"
              onClick={() => void loadOrders()}
              className="mt-3 rounded-md bg-red-700 px-4 py-2 text-sm font-bold text-white hover:bg-red-800"
            >
              Retry
            </button>
          </div>
        )}

        {state.loading && !state.error && (
          <div
            role="status"
            className="rounded-xl border border-emerald-200 bg-emerald-50 p-8 text-center font-semibold text-emerald-900"
          >
            Loading order history...
          </div>
        )}

        {!state.loading && !state.error && state.orders.length === 0 && (
          <div className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-16 text-center">
            <p className="text-lg font-bold text-slate-800">
              No inventory orders found
            </p>
            <p className="mt-2 text-sm text-slate-500">
              Inbound asset entries and outbound asset exits will appear here.
            </p>
          </div>
        )}

        {!state.loading && !state.error && state.orders.length > 0 && (
          <>
            <div className="overflow-x-auto rounded-xl bg-white shadow-sm">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50">
                    <th className="px-4 py-3 font-semibold uppercase tracking-wide text-slate-600">
                      Asset / product
                    </th>
                    <th className="px-4 py-3 font-semibold uppercase tracking-wide text-slate-600">
                      Quantity
                    </th>
                    <th className="px-4 py-3 font-semibold uppercase tracking-wide text-slate-600">
                      Order type
                    </th>
                    <th className="px-4 py-3 font-semibold uppercase tracking-wide text-slate-600">
                      Created at
                    </th>
                    <th className="px-4 py-3 font-semibold uppercase tracking-wide text-slate-600">
                      Created by (user_uuid)
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {state.orders.map((order) => (
                    <tr
                      key={`${order.order_type}-${order.id}`}
                      className="border-b border-slate-100 hover:bg-slate-50"
                    >
                      <td className="px-4 py-3">
                        <p className="font-medium text-slate-900">
                          {order.asset.name}
                        </p>
                        <p className="mt-0.5 font-mono text-xs text-slate-500">
                          {order.asset.sku}
                        </p>
                      </td>
                      <td className="px-4 py-3 font-semibold text-slate-800">
                        {order.quantity}
                      </td>
                      <td className="px-4 py-3">
                        <OrderTypeBadge order={order} />
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-slate-700">
                        {formatCreatedAt(order.created_at)}
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-slate-600">
                        {order.user_uuid}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-4 text-xs text-slate-500">
              Showing {state.orders.length} read-only inventory order
              {state.orders.length === 1 ? "" : "s"}, newest first.
            </p>
          </>
        )}
      </div>
    </main>
  );
}
