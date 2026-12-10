"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useCallback, useEffect, useState } from "react";
import { createInboundOrder, getProducts } from "@/lib/inventory";
import {
  parseAssetId,
  validateInboundOrder,
  type InboundFormValues,
} from "@/lib/inventory-validation";
import { CATEGORY_LABELS, VALID_OFFICES } from "@/types/inventory";
import { track } from "@/lib/telemetry";
import {
  Field,
  FormAlert,
  OrderPageShell,
} from "@/app/inventory/orders/_components/order-shell";

const EMPTY_FORM: InboundFormValues = {
  assetId: "",
  quantity: "",
  supplier: "",
  office: "",
};

function InboundOrderForm() {
  const searchParams = useSearchParams();
  const requestedAssetId = parseAssetId(searchParams.get("asset_id"));
  const [products, setProducts] = useState<
    Awaited<ReturnType<typeof getProducts>>
  >([]);
  const [form, setForm] = useState<InboundFormValues>(EMPTY_FORM);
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

  function selectProduct(assetId: string) {
    const product = products.find(
      (candidate) => String(candidate.id) === assetId,
    );
    setForm((current) => ({
      ...current,
      assetId,
      office: product?.office ?? "",
    }));
    setSubmitError("");
    setSuccessMessage("");
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitError("");
    setSuccessMessage("");

    const result = validateInboundOrder(form, products);
    if (!result.valid) {
      setSubmitError(result.error);
      return;
    }

    setSubmitting(true);
    try {
      await createInboundOrder(result.data);
          // Map internal category to telemetry category
          const product = products.find((p) => p.id === result.data.asset_id);
          const categoryMap: Record<string, string> = {
            training_materials: "training_kit",
            hardware: "onboarding_equipment",
            peripherals: "onboarding_equipment",
            office_supplies: "onboarding_equipment",
          };
          const productCategory = product ? categoryMap[product.category] || "training_kit" : "training_kit";

          track("inbound_order_created", {
            office: result.data.office.toLowerCase(),
            product_id: result.data.asset_id,
            product_category: productCategory,
            programme_id: "",
            quantity: result.data.quantity,
            currency: result.data.office.toLowerCase() === "valencia" ? "EUR" : "USD",
            supplier: result.data.supplier,
            order_id: 0,
          });
          track("kit_cost_variance_detected", {
            office: result.data.office.toLowerCase(),
            product_id: result.data.asset_id,
            product_category: productCategory,
            programme_id: "",
            quantity: result.data.quantity,
            currency: result.data.office.toLowerCase() === "valencia" ? "EUR" : "USD",
            supplier: result.data.supplier,
            new_unit_cost: 0,
            historical_avg_cost: 0,
            variance_pct: 0,
            order_id: 0,
          });
      setForm(EMPTY_FORM);
      setSuccessMessage(
        `Inbound order for ${result.data.quantity} unit${
          result.data.quantity === 1 ? "" : "s"
        } registered successfully.`,
      );
    } catch (caught) {
      setSubmitError(
        caught instanceof Error
          ? caught.message
          : "The inbound order could not be registered.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <OrderPageShell
      title="Register inbound order"
      description="Record a delivery or purchase received at a Nexova office. Select a product by name, then enter the quantity, supplier, and receiving office."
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
              inbound order.
            </FormAlert>
          ) : (
            <fieldset disabled={submitting} className="space-y-6">
              <Field
                label="Product *"
                htmlFor="asset-id"
                help="Choose by product name and SKU; do not enter a numeric asset ID."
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

              <div className="grid gap-6 sm:grid-cols-2">
                <Field label="Quantity received *" htmlFor="quantity">
                  <input
                    id="quantity"
                    type="number"
                    min="1"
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
                    className="mt-2 w-full rounded-lg border border-slate-300 px-4 py-2.5 text-sm focus:border-emerald-600 focus:outline-none focus:ring-1 focus:ring-emerald-600"
                    placeholder="e.g. 10"
                  />
                </Field>

                <Field label="Receiving office *" htmlFor="office">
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

              <Field
                label="Supplier *"
                htmlFor="supplier"
                help="Name of the supplier or vendor that delivered the products."
              >
                <input
                  id="supplier"
                  type="text"
                  maxLength={200}
                  required
                  value={form.supplier}
                  onChange={(event) =>
                    setForm((current) => ({
                      ...current,
                      supplier: event.target.value,
                    }))
                  }
                  className="mt-2 w-full rounded-lg border border-slate-300 px-4 py-2.5 text-sm focus:border-emerald-600 focus:outline-none focus:ring-1 focus:ring-emerald-600"
                  placeholder="e.g. TechDistrib Valencia S.L."
                />
              </Field>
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
                className="rounded-md bg-emerald-700 px-5 py-2 text-sm font-bold text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {submitting ? "Registering..." : "Register inbound order"}
              </button>
            </div>
          )}
        </form>
      )}
    </OrderPageShell>
  );
}

export default function InboundOrderPage() {
  return (
    <Suspense fallback={<div className="p-8 text-center">Loading form...</div>}>
      <InboundOrderForm />
    </Suspense>
  );
}
