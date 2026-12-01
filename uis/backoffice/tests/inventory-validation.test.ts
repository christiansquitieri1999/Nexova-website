import assert from "node:assert/strict";
import test from "node:test";
import {
  parseAssetId,
  validateInboundOrder,
  validateOutboundOrder,
} from "../lib/inventory-validation";
import { extractInventoryErrorMessage } from "../lib/inventory";
import type { AssetRecord } from "../types/inventory";

const product: AssetRecord = {
  id: 7,
  name: 'Laptop 14" Business',
  sku: "NXV-IT-001",
  category: "hardware",
  office: "Valencia",
  current_stock: 5,
};

test("parseAssetId accepts positive integer IDs and rejects invalid values", () => {
  assert.equal(parseAssetId("7"), 7);
  assert.equal(parseAssetId("0"), null);
  assert.equal(parseAssetId("-2"), null);
  assert.equal(parseAssetId("1.5"), null);
  assert.equal(parseAssetId("not-an-id"), null);
  assert.equal(parseAssetId(null), null);
});

test("inbound validation trims supplier and returns the API payload", () => {
  const result = validateInboundOrder(
    {
      assetId: "7",
      quantity: "10",
      supplier: "  TechDistrib Valencia S.L.  ",
      office: "Valencia",
    },
    [product],
  );

  assert.deepEqual(result, {
    valid: true,
    data: {
      asset_id: 7,
      quantity: 10,
      supplier: "TechDistrib Valencia S.L.",
      office: "Valencia",
    },
  });
});

test("inbound validation rejects missing products and boundary values", () => {
  const missingProduct = validateInboundOrder(
    { assetId: "99", quantity: "1", supplier: "Vendor", office: "Miami" },
    [product],
  );
  assert.deepEqual(missingProduct, {
    valid: false,
    error: "Select a valid product.",
  });

  const zeroQuantity = validateInboundOrder(
    { assetId: "7", quantity: "0", supplier: "Vendor", office: "Miami" },
    [product],
  );
  assert.equal(zeroQuantity.valid, false);

  const blankSupplier = validateInboundOrder(
    { assetId: "7", quantity: "1", supplier: "   ", office: "Miami" },
    [product],
  );
  assert.deepEqual(blankSupplier, {
    valid: false,
    error: "Supplier is required.",
  });
});

test("outbound validation accepts allocation at the exact stock boundary", () => {
  const result = validateOutboundOrder(
    {
      assetId: "7",
      quantity: "5",
      exitType: "allocation",
      assignedTo: "  Maria Torres  ",
      office: "Valencia",
    },
    [product],
  );

  assert.deepEqual(result, {
    valid: true,
    data: {
      asset_id: 7,
      quantity: 5,
      exit_type: "allocation",
      assigned_to: "Maria Torres",
      office: "Valencia",
    },
  });
});

test("outbound validation rejects insufficient stock before API submission", () => {
  const result = validateOutboundOrder(
    {
      assetId: "7",
      quantity: "6",
      exitType: "consumption",
      assignedTo: "",
      office: "Valencia",
    },
    [product],
  );

  assert.deepEqual(result, {
    valid: false,
    error:
      'Insufficient stock for asset \'Laptop 14" Business\'. Available: 5, requested: 6.',
  });
});

test("allocation requires assigned_to while consumption always sends null", () => {
  const missingAssignment = validateOutboundOrder(
    {
      assetId: "7",
      quantity: "1",
      exitType: "allocation",
      assignedTo: " ",
      office: "Valencia",
    },
    [product],
  );
  assert.deepEqual(missingAssignment, {
    valid: false,
    error: "Assigned to is required for an allocation.",
  });

  const consumption = validateOutboundOrder(
    {
      assetId: "7",
      quantity: "1",
      exitType: "consumption",
      assignedTo: "should be ignored",
      office: "Valencia",
    },
    [product],
  );
  assert.equal(consumption.valid, true);
  if (consumption.valid) assert.equal(consumption.data.assigned_to, null);
});

test("inventory API errors expose detail and validation messages", () => {
  assert.equal(
    extractInventoryErrorMessage(
      {
        detail:
          "Insufficient stock for asset 'Laptop'. Available: 2, requested: 3.",
      },
      "Fallback",
    ),
    "Insufficient stock for asset 'Laptop'. Available: 2, requested: 3.",
  );
  assert.equal(
    extractInventoryErrorMessage(
      { error: "Invalid JSON body", details: [{ msg: "Quantity is required" }] },
      "Fallback",
    ),
    "Invalid JSON body; Quantity is required",
  );
  assert.equal(
    extractInventoryErrorMessage(
      { details: [{ msg: "Quantity is required" }, { message: "SKU invalid" }] },
      "Fallback",
    ),
    "Quantity is required; SKU invalid",
  );
});
