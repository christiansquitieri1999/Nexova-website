/**
 * Inventory types for the Nexova backoffice.
 *
 * Mirrors the backend models in services/api/models.py and
 * the response schemas in services/api/schemas.py.
 *
 * @see context/04-briefing/nexova-BRIEFING.en.md — "Entity Names and Field Specification"
 */

// ---------------------------------------------------------------------------
// Enums
// ---------------------------------------------------------------------------

export type AssetCategory =
  | "hardware"
  | "peripherals"
  | "office_supplies"
  | "training_materials";

export type Office = "Valencia" | "Miami";

export type ExitType = "allocation" | "consumption";

export type OrderType = "inbound" | "outbound";

// ---------------------------------------------------------------------------
// Labels (from BRIEFING)
// ---------------------------------------------------------------------------

export const CATEGORY_LABELS: Record<AssetCategory, string> = {
  hardware: "Hardware",
  peripherals: "Peripherals",
  office_supplies: "Office supplies",
  training_materials: "Training materials",
};

export const OFFICE_LABELS: Record<Office, string> = {
  Valencia: "Valencia",
  Miami: "Miami",
};

export const EXIT_TYPE_LABELS: Record<ExitType, string> = {
  allocation: "Allocation (assigned to employee)",
  consumption: "Consumption (used up)",
};

export const VALID_CATEGORIES: AssetCategory[] = [
  "hardware",
  "peripherals",
  "office_supplies",
  "training_materials",
];

export const VALID_OFFICES: Office[] = ["Valencia", "Miami"];

export const VALID_EXIT_TYPES: ExitType[] = ["allocation", "consumption"];

// ---------------------------------------------------------------------------
// API response types
// ---------------------------------------------------------------------------

/** An asset (product) with its computed current stock. */
export interface AssetRecord {
  id: number;
  name: string;
  sku: string;
  category: AssetCategory;
  office: Office;
  current_stock: number;
}

/** Data required to create a new asset. */
export interface AssetCreatePayload {
  name: string;
  sku: string;
  category: AssetCategory;
  office: Office;
}

// ---------------------------------------------------------------------------
// Orders
// ---------------------------------------------------------------------------

/** An inbound order (a delivery / purchase received). */
export interface InboundOrderRecord {
  order_type: "inbound";
  id: number;
  asset_id: number;
  quantity: number;
  supplier: string;
  office: Office;
  created_at: string;
  user_uuid: string;
  asset: AssetRecord;
}

/** Data required to register an inbound order. */
export interface InboundOrderCreatePayload {
  asset_id: number;
  quantity: number;
  supplier: string;
  office: Office;
}

/** An outbound order (an allocation to employee or a consumption event). */
export interface OutboundOrderRecord {
  order_type: "outbound";
  id: number;
  asset_id: number;
  quantity: number;
  exit_type: ExitType;
  assigned_to: string | null;
  office: Office;
  created_at: string;
  user_uuid: string;
  asset: AssetRecord;
}

/** Data required to register an outbound order. */
export interface OutboundOrderCreatePayload {
  asset_id: number;
  quantity: number;
  exit_type: ExitType;
  assigned_to?: string | null;
  office: Office;
}

/** Union type for any order in the history list. */
export type OrderRecord = InboundOrderRecord | OutboundOrderRecord;