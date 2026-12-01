/**
 * Inventory API client module.
 *
 * Centralises all calls to the /inventory endpoints of the Nexova
 * Authentication & Inventory API (default http://127.0.0.1:8002).
 *
 * Every protected request automatically injects the Authorization header
 * from the stored JWT token (see @/lib/auth).
 *
 * HTTP 4xx/5xx responses are parsed and surfaced as human-readable Errors.
 * No component should call fetch directly — always go through this module.
 */

import { authHeaders, authFetch } from "@/lib/auth";
import { readJsonSafely } from "@/lib/api-error";
import type {
  AssetCreatePayload,
  AssetRecord,
  InboundOrderCreatePayload,
  InboundOrderRecord,
  OrderRecord,
  OutboundOrderCreatePayload,
  OutboundOrderRecord,
} from "@/types/inventory";

// ---------------------------------------------------------------------------
// Configuration
// ---------------------------------------------------------------------------

const DEFAULT_API_URL = "http://127.0.0.1:8002";

function apiUrl(path: string): string {
  const baseUrl = (
    process.env.NEXT_PUBLIC_INVENTORY_API_URL || DEFAULT_API_URL
  ).replace(/\/+$/, "");
  return `${baseUrl}${path}`;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Extract a human-readable error message from an API response body.
 *
 * The backend may return errors in different shapes:
 *   { "detail": "..." }          — FastAPI HTTPException
 *   { "error": "..." }           — custom error_response()
 *   { "error": "...", "details": [...] } — validation errors
 *   plain text — fallback
 */
export function extractInventoryErrorMessage(
  body: unknown,
  fallback: string,
): string {
  if (isObject(body)) {
    const messages: string[] = [];

    if (typeof body.detail === "string" && body.detail.trim()) {
      messages.push(body.detail.trim());
    }
    if (typeof body.error === "string" && body.error.trim()) {
      messages.push(body.error.trim());
    }

    if (Array.isArray(body.details)) {
      for (const item of body.details) {
        if (!isObject(item)) continue;
        if (typeof item.msg === "string" && item.msg.trim()) {
          messages.push(item.msg.trim());
        } else if (
          typeof item.message === "string" &&
          item.message.trim()
        ) {
          messages.push(item.message.trim());
        }
      }
    }

    const uniqueMessages = [...new Set(messages)];
    if (uniqueMessages.length > 0) {
      return uniqueMessages.join("; ");
    }
  }
  return fallback;
}

/**
 * Throw an Error with a human-readable message extracted from the response
 * body, OR a sensible fallback if parsing fails.
 */
async function throwHumanError(
  response: Response,
  fallback: string,
): Promise<never> {
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    // Response is not JSON — use status text
    const statusText = response.statusText || `HTTP ${response.status}`;
    throw new Error(fallback || statusText);
  }

  const message = extractInventoryErrorMessage(body, fallback);
  throw new Error(message);
}

// ---------------------------------------------------------------------------
// Type guards
// ---------------------------------------------------------------------------

function isAssetRecord(value: unknown): value is AssetRecord {
  if (!isObject(value)) return false;
  return (
    typeof value.id === "number" &&
    typeof value.name === "string" &&
    typeof value.sku === "string" &&
    (value.category === "hardware" ||
      value.category === "peripherals" ||
      value.category === "office_supplies" ||
      value.category === "training_materials") &&
    (value.office === "Valencia" || value.office === "Miami") &&
    typeof value.current_stock === "number" &&
    Number.isInteger(value.current_stock)
  );
}

function isInboundOrderBody(
  value: unknown,
): value is Omit<InboundOrderRecord, "order_type"> {
  if (!isObject(value)) return false;
  return (
    typeof value.id === "number" &&
    typeof value.asset_id === "number" &&
    typeof value.quantity === "number" &&
    Number.isInteger(value.quantity) &&
    value.quantity > 0 &&
    typeof value.supplier === "string" &&
    (value.office === "Valencia" || value.office === "Miami") &&
    typeof value.created_at === "string" &&
    typeof value.user_uuid === "string" &&
    isAssetRecord(value.asset)
  );
}

function isOutboundOrderBody(
  value: unknown,
): value is Omit<OutboundOrderRecord, "order_type"> {
  if (!isObject(value)) return false;
  return (
    typeof value.id === "number" &&
    typeof value.asset_id === "number" &&
    typeof value.quantity === "number" &&
    Number.isInteger(value.quantity) &&
    value.quantity > 0 &&
    (value.exit_type === "allocation" || value.exit_type === "consumption") &&
    (value.exit_type === "allocation"
      ? typeof value.assigned_to === "string" && value.assigned_to.trim() !== ""
      : value.assigned_to === null) &&
    (value.office === "Valencia" || value.office === "Miami") &&
    typeof value.created_at === "string" &&
    typeof value.user_uuid === "string" &&
    isAssetRecord(value.asset)
  );
}

function isOrderRecord(value: unknown): value is OrderRecord {
  if (!isObject(value)) return false;
  if (value.order_type === "inbound") {
    return isInboundOrderBody(value);
  }
  if (value.order_type === "outbound") {
    return isOutboundOrderBody(value);
  }
  return false;
}

// ---------------------------------------------------------------------------
// Products / Assets
// ---------------------------------------------------------------------------

/**
 * List all products with their computed current stock.
 *
 * GET /inventory/products
 */
export async function getProducts(): Promise<AssetRecord[]> {
  const url = apiUrl("/inventory/products");

  const response = await authFetch(
    url,
    { cache: "no-store", headers: { ...authHeaders() } },
    "The inventory service is temporarily unavailable.",
  );

  if (!response.ok) {
    await throwHumanError(response, "Could not load products.");
  }

  const body: unknown = await readJsonSafely(
    response,
    "The inventory service returned an invalid response.",
  );

  if (!Array.isArray(body)) {
    throw new Error("The inventory API returned an invalid response shape.");
  }

  if (!body.every(isAssetRecord)) {
    throw new Error(
      "The inventory service returned one or more invalid product records.",
    );
  }

  return body;
}

/**
 * Get a single product by its id.
 *
 * GET /inventory/products/{id}
 */
export async function getProduct(id: number): Promise<AssetRecord | null> {
  const response = await authFetch(
    apiUrl(`/inventory/products/${id}`),
    { cache: "no-store", headers: { ...authHeaders() } },
    "The inventory service is temporarily unavailable.",
  );

  if (response.status === 404) return null;
  if (!response.ok) {
    await throwHumanError(response, "Could not load product.");
  }

  const body: unknown = await readJsonSafely(
    response,
    "The inventory service returned an invalid response.",
  );

  if (!isAssetRecord(body)) {
    throw new Error("The inventory API returned an unexpected shape.");
  }

  return body as AssetRecord;
}

/**
 * Create a new product.
 *
 * POST /inventory/products
 */
export async function createProduct(
  data: AssetCreatePayload,
): Promise<AssetRecord> {
  const response = await authFetch(apiUrl("/inventory/products"), {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(data),
  }, "The inventory service is temporarily unavailable.");

  if (!response.ok) {
    await throwHumanError(response, "Could not create product.");
  }

  const body: unknown = await readJsonSafely(
    response,
    "The inventory service returned an invalid response.",
  );

  if (!isAssetRecord(body)) {
    throw new Error("The inventory API returned an unexpected shape.");
  }

  return body as AssetRecord;
}

// ---------------------------------------------------------------------------
// Inbound orders (deliveries / purchases received)
// ---------------------------------------------------------------------------

/**
 * Register an inbound order (a delivery received from a supplier).
 *
 * POST /inventory/orders/inbound
 */
export async function createInboundOrder(
  data: InboundOrderCreatePayload,
): Promise<InboundOrderRecord> {
  const response = await authFetch(apiUrl("/inventory/orders/inbound"), {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(data),
  }, "The inventory service is temporarily unavailable.");

  if (!response.ok) {
    await throwHumanError(response, "Could not register the inbound order.");
  }

  const body: unknown = await readJsonSafely(
    response,
    "The inventory service returned an invalid response.",
  );

  if (!isInboundOrderBody(body)) {
    throw new Error("The inventory API returned an unexpected shape.");
  }

  return { ...body, order_type: "inbound" };
}

// ---------------------------------------------------------------------------
// Outbound orders (allocations / consumptions)
// ---------------------------------------------------------------------------

/**
 * Register an outbound order (allocation to employee or consumption).
 *
 * POST /inventory/orders/outbound
 */
export async function createOutboundOrder(
  data: OutboundOrderCreatePayload,
): Promise<OutboundOrderRecord> {
  const response = await authFetch(apiUrl("/inventory/orders/outbound"), {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(data),
  }, "The inventory service is temporarily unavailable.");

  if (!response.ok) {
    await throwHumanError(response, "Could not register the outbound order.");
  }

  const body: unknown = await readJsonSafely(
    response,
    "The inventory service returned an invalid response.",
  );

  if (!isOutboundOrderBody(body)) {
    throw new Error("The inventory API returned an unexpected shape.");
  }

  return { ...body, order_type: "outbound" };
}

// ---------------------------------------------------------------------------
// Order history
// ---------------------------------------------------------------------------

/**
 * List all orders (entries and exits) with product data, sorted newest first.
 *
 * GET /inventory/orders
 */
export async function getOrders(): Promise<OrderRecord[]> {
  const response = await authFetch(
    apiUrl("/inventory/orders"),
    { cache: "no-store", headers: { ...authHeaders() } },
    "The inventory service is temporarily unavailable.",
  );

  if (!response.ok) {
    await throwHumanError(response, "Could not load order history.");
  }

  const body: unknown = await readJsonSafely(
    response,
    "The inventory service returned an invalid response.",
  );

  if (!Array.isArray(body)) {
    throw new Error("The inventory API returned an invalid response shape.");
  }

  if (!body.every(isOrderRecord)) {
    throw new Error(
      "The inventory service returned one or more invalid order records.",
    );
  }

  return body;
}