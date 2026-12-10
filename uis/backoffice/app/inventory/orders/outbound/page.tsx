"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useCallback, useEffect, useState } from "react";
import { createOutboundOrder, getProducts } from "@/lib/inventory";
import {
  parseAssetId,
  validateOutboundOrder,
  type OutboundFormValues,
} from "@/lib/inventory-validation";
import {
  CATEGORY_LABELS,
  EXIT_TYPE_LABELS,
  VALID_EXIT_TYPES,
  VALID_OFFICES,
} from "@/types/inventory";
import { track } from "@/lib/telemetry";
import {
  Field,
  FormAlert,
  OrderPageShell,
} from "@/app/inventory/orders/_components/order-shell";

const EMPTY_FORM: OutboundFormValues = {
  assetId: "",
  quantity: "",
  exitType: "",
  assignedTo: "",
  office: "",
};

function OutboundOrderForm() {
  const searchParams = useSearchParams();
  const requestedAssetId = parseAssetId(searchParams.get("asset_id"));
  const [products, setProducts] = useState<
    Awaited<ReturnType<typeof getProducts>>
  >([]);
  const [form, setForm] = useState<OutboundFormValues>(EMPTY_FORM);
  const [loadingProducts, setLoadingProducts] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [productsError, setProductsError] = useState("");
  const [submitError, setSubmitError] = useState("");
  const [successMessage, setSuccessMessage] = useState("");

  const loadProducts = useCallback(async () => {
    setLoadingProducts(true);
    setProductsError("");
    try {
      setProducts(await getProducts());
    } catch (caught) {
      setProductsError(
        caught instanceof Error
          ? caught.message
          : "The product list could not be loaded.",
      );
    } finally {
      setLoadingProducts(false);
    }
  }, []);

  useEffect(() => {
    let active = true;

    getProducts()
      .then((loadedProducts) => {
        if (!active) return;
        setProducts(loadedProducts);
        if (requestedAssetId !== null) {
          const requestedProduct = loadedProducts.find(
            (product) => product.id === requestedAssetId,
          );
          if (requestedProduct) {
            setForm((current) => ({
              ...current,
              assetId: String(requestedProduct.id),
              office: requestedProduct.office,
            }));
          }
        }
      })
      .catch((caught: unknown) => {
        if (!active) return;
        setProductsError(
          caught instanceof Error
            ? caught.message
            : "The product list could not be loaded.",
        );
      })
      .finally(() => {
        if (active) setLoadingProducts(false);
      });

    return () => {
      active = false;
    };
  }, [requestedAssetId]);

  const selectedProduct =
    products.find((product) => String(product.id) === form.assetId) ?? null;
  const enteredQuantity = Number(form.quantity);
  const quantityExceedsStock =
    selectedProduct !== null &&
    form.quantity.trim() !== "" &&
    Number.isInteger(enteredQuantity) &&
    enteredQuantity > selectedProduct.current_stock;

  function selectProduct(assetId: string) {
    const product = products.find(
      (candidate) => String(candidate.id) === assetId,
    );
    setForm((current) => ({
      ...current,
      assetId,
      quantity: "",
      office: product?.office ?? "",
    }));
    setSubmitError("");
    setSuccessMessage("");
  }

  function selectExitType(exitType: string) {
    setForm((current) => ({
      ...current,
      exitType,
      assignedTo: exitType === "consumption" ? "" : current.assignedTo,
    }));
    setSubmitError("");
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitError("");
    setSuccessMessage("");

    const result = validateOutboundOrder(form, products);
    if (!result.valid) {
      setSubmitError(result.error);
          // Track insufficient stock rejection
          if (result.error.toLowerCase().includes("insufficient stock") && selectedProduct) {
            const prodCategoryMap: Record<string, string> = {
              training_materials: "training_kit",
              hardware: "onboarding_equipment",
              peripherals: "onboarding_equipment",
              office_supplies: "onboarding_equipment",
            };
            const prodCat = prodCategoryMap[selectedProduct.category] || "training_kit";
            track("outbound_order_rejected_insufficient_stock", {
              office: selectedProduct.office.toLowerCase(),
              product_id: selectedProduct.id,
              product_category: prodCat,
              programme_id: "",
              requested_quantity: Number(form.quantity),
              available_stock: selectedProduct.current_stock,
            });
          }
      return;
    }

    setSubmitting(true);
    try {
      await createOutboundOrder(result.data);

          // Map internal category to telemetry category
          const prodCategoryMap: Record<string, string> = {
            training_materials: "training_kit",
            hardware: "onboarding_equipment",
            peripherals: "onboarding_equipment",
            office_supplies: "onboarding_equipment",
          };
          const prodCategory = selectedProduct
            ? prodCategoryMap[selectedProduct.category] || "training_kit"
            : "training_kit";

          // Track the outbound order event
                    // NOTE: assigned_to is NOT sent here to avoid PII risk — the schema
                    // warns it must be a role descriptor, not a personal name. The raw
                    // form value could contain personal names, so it is intentionally omitted.
                    // The allocation_role field is also omitted until we can reliably
                    // derive it from backend data.
          track("outbound_order_created", {
            office: result.data.office.toLowerCase(),
            product_id: result.data.asset_id,
            product_category: prodCategory,
            programme_id: "",
            quantity: result.data.quantity,
            currency: result.data.office.toLowerCase() === "valencia" ? "EUR" : "USD",
            order_id: 0,
            exit_type: result.data.exit_type,
          });

          // Check stock threshold after outbound
          if (selectedProduct) {
            const remainingStock = selectedProduct.current_stock - result.data.quantity;
            if (remainingStock <= 5) {
              track("stock_threshold_triggered", {
                office: result.data.office.toLowerCase(),
                product_id: result.data.asset_id,
                product_category: prodCategory,
                programme_id: "",
                quantity: remainingStock,
                currency: result.data.office.toLowerCase() === "valencia" ? "EUR" : "USD",
                threshold: 5,
              });
            }
          }

      setForm(EMPTY_FORM);
      setSuccessMessage(
        `Outbound order for ${result.data.quantity} unit${
          result.data.quantity === 1 ? "" : "s"
        } registered successfully.`,
      );
      void loadProducts();
    } catch (caught) {
      setSubmitError(
        caught instanceof Error
          ? caught.message
          : "The outbound order could not be registered.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <OrderPageShell
      title="Register outbound order"
      description="Record an allocation to an employee or a consumption event. Available stock is shown before submission and cannot be exceeded."
    >
      {productsError ? (
        <FormAlert kind="error">
          <p>{productsError}</p>
          <button
            type="button"
            onClick={() => void loadProducts()}
            className="mt-3 rounded-md bg-red-700 px-4 py-2 text-sm font-bold text-white hover:bg-red-800"
          >
            Retry
          </button>
        </FormAlert>
      ) : (
        <form
          onSubmit={handleSubmit}
          className="space-y-6 rounded-xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8"
        >
          {submitError && <FormAlert kind="error">{submitError}</FormAlert>}
          {successMessage && (
            <FormAlert kind="success">{successMessage}</FormAlert>
          )}

          {loadingProducts ? (
            <p role="status" className="py-8 text-center text-sm text-slate-600">
              Loading products...
            </p>
          ) : products.length === 0 ? (
            <FormAlert kind="error">
              No products are available. Register a product before creating an
              outbound order.
            </FormAlert>
          ) : (
            <fieldset disabled={submitting} className="space-y-6">
              <Field
                label="Product *"
                htmlFor="asset-id"
                help="Choose the asset by its name and SKU."
              >
                <select
                  id="asset-id"
                  required
                  value={form.assetId}
                  onChange={(event) => selectProduct(event.target.value)}
                  className="mt-2 w-full rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm focus:border-emerald-600 focus:outline-none focus:ring-1 focus:ring-emerald-600"
                >
                  <option value="">Select a product</option>
                  {products.map((product) => (
                    <option key={product.id} value={product.id}>
                      {product.name} — {product.sku} —{" "}
                      {CATEGORY_LABELS[product.category]}
                    </option>
                  ))}
                </select>
              </Field>

              <div
                role="status"
                aria-live="polite"
                className={`rounded-lg border px-4 py-4 ${
                  selectedProduct === null
                    ? "border-slate-200 bg-slate-50 text-slate-600"
                    : selectedProduct.current_stock <= 0
                      ? "border-red-200 bg-red-50 text-red-900"
                      : "border-emerald-200 bg-emerald-50 text-emerald-900"
                }`}
              >
                {selectedProduct ? (
                  <>
                    <p className="text-xs font-bold uppercase tracking-wide">
                      Current available stock
                    </p>
                    <p className="mt-1 text-2xl font-bold">
                      {selectedProduct.current_stock} unit
                      {selectedProduct.current_stock === 1 ? "" : "s"}
                    </p>
                    <p className="mt-1 text-xs">
                      {selectedProduct.name} &middot; {selectedProduct.office}
                    </p>
                  </>
                ) : (
                  <p className="text-sm">
                    Select a product to display its available stock.
                  </p>
                )}
              </div>

              <div className="grid gap-6 sm:grid-cols-2">
                <Field
                  label="Quantity *"
                  htmlFor="quantity"
                  help={
                    selectedProduct
                      ? `Maximum available: ${selectedProduct.current_stock}`
                      : "Select a product first."
                  }
                >
                  <input
                    id="quantity"
                    type="number"
                    min="1"
                    max={selectedProduct?.current_stock}
                    step="1"
                    inputMode="numeric"
                    required
                    value={form.quantity}
                    onChange={(event) =>
                      setForm((current) => ({
                        ...current,
                        quantity: event.target.value,
                      }))
                    }
                    aria-invalid={quantityExceedsStock}
                    className={`mt-2 w-full rounded-lg border px-4 py-2.5 text-sm focus:outline-none focus:ring-1 ${
                      quantityExceedsStock
                        ? "border-red-500 focus:border-red-600 focus:ring-red-600"
                        : "border-slate-300 focus:border-emerald-600 focus:ring-emerald-600"
                    }`}
                    placeholder="e.g. 2"
                  />
                  {quantityExceedsStock && (
                    <p className="mt-1.5 text-xs font-semibold text-red-700">
                      Requested quantity exceeds the available stock.
                    </p>
                  )}
                </Field>

                <Field label="Office *" htmlFor="office">
                  <select
                    id="office"
                    required
                    value={form.office}
                    onChange={(event) =>
                      setForm((current) => ({
                        ...current,
                        office: event.target.value,
                      }))
                    }
                    className="mt-2 w-full rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm focus:border-emerald-600 focus:outline-none focus:ring-1 focus:ring-emerald-600"
                  >
                    <option value="">Select an office</option>
                    {VALID_OFFICES.map((office) => (
                      <option key={office} value={office}>
                        {office}
                      </option>
                    ))}
                  </select>
                </Field>
              </div>

              <Field label="Exit type *" htmlFor="exit-type">
                <select
                  id="exit-type"
                  required
                  value={form.exitType}
                  onChange={(event) => selectExitType(event.target.value)}
                  className="mt-2 w-full rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm focus:border-emerald-600 focus:outline-none focus:ring-1 focus:ring-emerald-600"
                >
                  <option value="">Select an exit type</option>
                  {VALID_EXIT_TYPES.map((exitType) => (
                    <option key={exitType} value={exitType}>
                      {EXIT_TYPE_LABELS[exitType]}
                    </option>
                  ))}
                </select>
              </Field>

              {form.exitType === "allocation" && (
                <Field
                  label="Assigned to *"
                  htmlFor="assigned-to"
                  help="Employee name or employee ID receiving the allocation."
                >
                  <input
                    id="assigned-to"
                    type="text"
                    maxLength={200}
                    required
                    value={form.assignedTo}
                    onChange={(event) =>
                      setForm((current) => ({
                        ...current,
                        assignedTo: event.target.value,
                      }))
                    }
                    className="mt-2 w-full rounded-lg border border-slate-300 px-4 py-2.5 text-sm focus:border-emerald-600 focus:outline-none focus:ring-1 focus:ring-emerald-600"
                    placeholder="e.g. Maria Torres"
                  />
                </Field>
              )}
            </fieldset>
          )}

          {!loadingProducts && products.length > 0 && (
            <div className="flex flex-wrap items-center justify-end gap-3 border-t border-slate-200 pt-6">
              <Link
                href="/inventory/products"
                className="rounded-md border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </Link>
              <button
                type="submit"
                disabled={submitting}
                className="rounded-md bg-amber-600 px-5 py-2 text-sm font-bold text-white hover:bg-amber-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {submitting ? "Registering..." : "Register outbound order"}
              </button>
            </div>
          )}
        </form>
      )}
    </OrderPageShell>
  );
}

export default function OutboundOrderPage() {
  return (
    <Suspense fallback={<div className="p-8 text-center">Loading form...</div>}>
      <OutboundOrderForm />
    </Suspense>
  );
}
