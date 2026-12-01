import type {
  AssetRecord,
  ExitType,
  InboundOrderCreatePayload,
  Office,
  OutboundOrderCreatePayload,
} from "@/types/inventory";
import { VALID_EXIT_TYPES, VALID_OFFICES } from "@/types/inventory";

type ValidationResult<T> =
  | { valid: true; data: T }
  | { valid: false; error: string };

export interface InboundFormValues {
  assetId: string;
  quantity: string;
  supplier: string;
  office: string;
}

export interface OutboundFormValues {
  assetId: string;
  quantity: string;
  exitType: string;
  assignedTo: string;
  office: string;
}

export function parseAssetId(value: string | null): number | null {
  if (!value) return null;
  const assetId = Number(value);
  return Number.isInteger(assetId) && assetId > 0 ? assetId : null;
}

function positiveInteger(value: string): number | null {
  if (!value.trim()) return null;
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

function selectedProduct(
  assetIdValue: string,
  products: AssetRecord[],
): AssetRecord | null {
  const assetId = parseAssetId(assetIdValue);
  if (assetId === null) return null;
  return products.find((product) => product.id === assetId) ?? null;
}

function isOffice(value: string): value is Office {
  return VALID_OFFICES.some((office) => office === value);
}

function isExitType(value: string): value is ExitType {
  return VALID_EXIT_TYPES.some((exitType) => exitType === value);
}

export function validateInboundOrder(
  form: InboundFormValues,
  products: AssetRecord[],
): ValidationResult<InboundOrderCreatePayload> {
  const product = selectedProduct(form.assetId, products);
  if (!product) return { valid: false, error: "Select a valid product." };

  const quantity = positiveInteger(form.quantity);
  if (quantity === null) {
    return { valid: false, error: "Quantity must be a positive whole number." };
  }

  const supplier = form.supplier.trim();
  if (!supplier) return { valid: false, error: "Supplier is required." };

  if (!isOffice(form.office)) {
    return { valid: false, error: "Select a valid receiving office." };
  }

  return {
    valid: true,
    data: {
      asset_id: product.id,
      quantity,
      supplier,
      office: form.office,
    },
  };
}

export function validateOutboundOrder(
  form: OutboundFormValues,
  products: AssetRecord[],
): ValidationResult<OutboundOrderCreatePayload> {
  const product = selectedProduct(form.assetId, products);
  if (!product) return { valid: false, error: "Select a valid product." };

  const quantity = positiveInteger(form.quantity);
  if (quantity === null) {
    return { valid: false, error: "Quantity must be a positive whole number." };
  }
  if (quantity > product.current_stock) {
    return {
      valid: false,
      error: `Insufficient stock for asset '${product.name}'. Available: ${product.current_stock}, requested: ${quantity}.`,
    };
  }

  if (!isExitType(form.exitType)) {
    return { valid: false, error: "Select a valid exit type." };
  }

  const assignedTo = form.assignedTo.trim();
  if (form.exitType === "allocation" && !assignedTo) {
    return {
      valid: false,
      error: "Assigned to is required for an allocation.",
    };
  }
  if (!isOffice(form.office)) {
    return { valid: false, error: "Select a valid office." };
  }

  return {
    valid: true,
    data: {
      asset_id: product.id,
      quantity,
      exit_type: form.exitType,
      assigned_to: form.exitType === "allocation" ? assignedTo : null,
      office: form.office,
    },
  };
}
