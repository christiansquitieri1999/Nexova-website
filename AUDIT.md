# Performance Audit — Nexova Frontends

> **Branch:** `optimize/frontend`
> **Date:** 2025-12-07
> **Scope:** Corporate site (`uis/website`) and Backoffice (`uis/backoffice`)

---

## Baseline scores

### Corporate site (`http://localhost:4000`)

| Page | Mode | Perf. | Access. | Best Practices | SEO | TTFB | LCP | CLS |
|---|:---:|---:|---:|---:|---:|---:|---:|---:|
| `/` | Mobile | 100 | 100 | 96 | 100 | 6 ms | 773 ms | 0 |
| `/` | Desktop | 100 | 100 | 96 | 100 | 5 ms | 475 ms | 0 |
| `/application` | Mobile | 100 | 100 | 96 | 100 | 4 ms | 764 ms | 0 |
| `/application` | Desktop | 100 | 100 | 96 | 100 | 3 ms | 215 ms | 0 |

### Backoffice (`http://localhost:3000`) — Desktop only

| Page | Perf. | Access. | Best Practices | SEO | TTFB | LCP | Nav CLS | INP | Interact. CLS |
|---|:---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `/` (Dashboard) | 100 | 96 | 100 | 100 | 4 ms | 397 ms | 0.001 | 33 ms | 0.335 |
| `/candidates` | 100 | 96 | 100 | 100 | 3 ms | 380 ms | 0.001 | 30 ms | 0.335 |
| `/suppliers` | 100 | 96 | 100 | 100 | 2 ms | 362 ms | 0.001 | 33 ms | 0.246 |
| `/inventory/products` | 100 | 96 | 100 | 100 | 3 ms | 331 ms | 0.001 | 24 ms | 0.020 |

---

## Issues identified — code duplication & refactoring candidates

### Case 1: Error / Loading / Empty state display patterns repeated across all backoffice pages

**Files affected:**

| File | Lines | Pattern |
|---|---|---|
| `uis/backoffice/app/page.tsx` | 53–74 | Inline `role="alert"` connection-error block |
| `uis/backoffice/app/inventory/products/page.tsx` | 78–86 | `LoadingBox()` local function (hardcoded "Loading products...") |
| `uis/backoffice/app/inventory/products/page.tsx` | 89–118 | `ApiErrorBox()` local function (retry + back link) |
| `uis/backoffice/app/inventory/products/page.tsx` | 120–131 | `EmptyState()` local function (hardcoded text) |
| `uis/backoffice/app/inventory/orders/page.tsx` | 134–159 | Three inline `role="alert"` / `role="status"` blocks |
| `uis/backoffice/app/suppliers/page.tsx` | 309–318 | Inline error alert with retry button |
| `uis/backoffice/app/suppliers/page.tsx` | 325–331 | Inline loading spinner div |
| `uis/backoffice/app/suppliers/page.tsx` | 337–352 | Inline empty-state div |
| `uis/backoffice/app/incidents/page.tsx` | 69–78 | `LoadingBox({ label })` local function (takes label prop) |
| `uis/backoffice/app/incidents/page.tsx` | 80–111 | `ApiError({ message, onRetry? })` local function |
| `uis/backoffice/app/incidents/page.tsx` | 113–125 | `EmptyState({ title, description })` local function (takes props) |
| `uis/backoffice/app/incidents/page.tsx` | 323–334 | Inline error alert for list panel |
| `uis/backoffice/app/candidates/[id]/page.tsx` | 22–47 | Inline `role="alert"` connection-error block |

**What qualifies this as a refactoring candidate:**

The same three UI patterns (loading spinner, error alert with optional retry button + back/home link, empty state with title + description) are re-implemented in every single backoffice page. The implementations are structurally identical; only the text strings and minor styling details vary. This violates the **DRY principle** and means any design change to the error alert (e.g., adding an icon, changing border radius, updating the "Back to home" link destination) would have to be made in 5+ separate files.

**Proposed abstraction:**

Create a shared `uis/backoffice/components/ui/` directory with three generic components:

```tsx
// uis/backoffice/components/ui/loading-box.tsx
export function LoadingBox({ label = "Loading…" }: { label?: string }) {
  return (
    <div
      role="status"
      className="rounded-xl border border-emerald-200 bg-emerald-50 p-8 text-center font-semibold text-emerald-900"
    >
      {label}
    </div>
  );
}
```

```tsx
// uis/backoffice/components/ui/error-alert.tsx
import Link from "next/link";

export function ErrorAlert({
  message,
  onRetry,
  homeHref = "/",
  homeLabel = "Back to home",
}: {
  message: string;
  onRetry?: () => void;
  homeHref?: string;
  homeLabel?: string;
}) {
  return (
    <div
      role="alert"
      className="rounded-xl border border-red-200 bg-red-50 p-6 text-center"
    >
      <p className="text-sm font-semibold text-red-900">{message}</p>
      {onRetry && (
        <button
          onClick={onRetry}
          className="mt-3 rounded-md bg-red-700 px-4 py-2 text-sm font-bold text-white transition hover:bg-red-800"
        >
          Retry
        </button>
      )}
      <div className="mt-3">
        <Link
          href={homeHref}
          className="text-sm font-medium text-red-800 underline decoration-red-300 underline-offset-2 hover:decoration-red-500"
        >
          {homeLabel}
        </Link>
      </div>
    </div>
  );
}
```

```tsx
// uis/backoffice/components/ui/empty-state.tsx
export function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-16 text-center">
      <p className="text-lg font-bold text-slate-800">{title}</p>
      <p className="mt-2 text-sm text-slate-500">{description}</p>
    </div>
  );
}
```

**Estimated impact:** Eliminates ~200 lines of duplicated UI code across 5+ files; makes error/loading/empty renders consistent across the application.

---

### Case 2: Header hero section duplicated across 4 backoffice pages

**Files affected:**

| File | Lines | Content |
|---|---|---|
| `uis/backoffice/app/suppliers/page.tsx` | 256–280 | Header (brand + "← Talent Pipeline") + Hero (Operations · Supplier directory, title, description) |
| `uis/backoffice/app/inventory/products/page.tsx` | 140–170 | Header (brand + "← Dashboard") + Hero (Operations · Inventory management, title, description) |
| `uis/backoffice/app/inventory/orders/page.tsx` | 107–128 | Header (brand + "← Products & stock") + Hero (Operations · Inventory management, title, description) |
| `uis/backoffice/app/incidents/page.tsx` | 130–160 | Header (brand + "← Dashboard") + Hero (Operations · Incident manager, title, description) |

Each of these four pages reimplements the exact same layout:

1. A white `<header>` with the Nexova "N" brand logo and a back-navigation link.
2. A dark (`bg-slate-950`) hero `<section>` containing a monospace breadcrumb label, a large title, a description paragraph, and optionally a CTA button.

The only variations are the breadcrumb text, title, description, and the optional action button. The structure, spacing, and colour scheme are identical.

**What qualifies this as a refactoring candidate:**

- **4 copies** of the same structural pattern with only text content changing.
- Adding a new view (e.g., a future "Reports" page) would require copy-pasting the hero block again.
- A design change to the hero (e.g., adjusting padding, adding a gradient) must be replicated in all 4 files.
- The header brand block is itself repeated in every page (including the candidates list) — at least 6 occurrences in total.

**Proposed abstraction:**

Create a shared `PageHero` component:

```tsx
// uis/backoffice/components/ui/page-hero.tsx
import Link from "next/link";
import { ReactNode } from "react";

type Props = {
  breadcrumb: string;
  title: string;
  description: string;
  /** Optional CTA shown at the bottom-right on large screens */
  action?: ReactNode;
  /** Back-link target (default: "/") */
  backHref?: string;
  /** Back-link label (default: "← Dashboard") */
  backLabel?: string;
};

export function PageHero({ breadcrumb, title, description, action, backHref = "/", backLabel = "← Dashboard" }: Props) {
  return (
    <>
      {/* Top brand bar */}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-4 lg:px-8">
          <Link href="/" className="flex items-center gap-3" aria-label="Nexova backoffice home">
            <span className="grid size-9 place-items-center rounded-md bg-emerald-700 font-bold text-white">N</span>
            <span className="font-semibold">
              Nexova{" "}
              <span className="text-xs font-medium uppercase text-emerald-700">Backoffice</span>
            </span>
          </Link>
          <Link href={backHref} className="text-sm font-semibold text-emerald-800 hover:underline">
            {backLabel}
          </Link>
        </div>
      </header>

      {/* Hero section */}
      <section className="bg-slate-950 px-5 py-9 text-white sm:px-9">
        <div className="mx-auto max-w-7xl">
          <p className="font-mono text-xs font-semibold uppercase tracking-[0.18em] text-emerald-300">
            {breadcrumb}
          </p>
          <div className="mt-3 flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
            <div>
              <h1 className="text-3xl font-bold sm:text-5xl">{title}</h1>
              <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-300">
                {description}
              </p>
            </div>
            {action}
          </div>
        </div>
      </section>
    </>
  );
}
```

Usage example:

```tsx
// Before (suppliers/page.tsx): 50+ lines of header + hero
// After:
<PageHero
  breadcrumb="Operations · Supplier directory"
  title="Supplier directory"
  description="Single source of truth for all contracted suppliers across Spain and the USA."
  backLabel="← Talent Pipeline"
  action={
    <Link href="/suppliers/new" className="...">
      Add supplier
    </Link>
  }
/>
```

**Estimated impact:** Eliminates ~150 lines of duplicated structural markup across 4+ pages; ensures brand-header consistency.

---

### Case 3 (minor): `toHumanError` utility and `FilterSelect` component repeated across pages

**Files affected:**

| File | Lines | Pattern |
|---|---|---|
| `uis/backoffice/app/suppliers/page.tsx` | 34–43 | `toHumanError()` with supplier-specific error map |
| `uis/backoffice/app/suppliers/page.tsx` | 399–421 | `FilterSelect()` local component |
| `uis/backoffice/app/inventory/products/page.tsx` | 139–148 | `toHumanError()` with product-specific error map |
| `uis/backoffice/app/incidents/page.tsx` | 62–68 | `toHumanError()` with incident-specific error map |
| `uis/backoffice/app/incidents/page.tsx` | 1014–1036 | `FilterSelect()` local component (identical to suppliers') |
| `uis/backoffice/app/candidates/[id]/candidate-details.tsx` | 47–52 | `toHumanError()` with candidate-specific error map |

The `toHumanError` pattern is structurally identical across all files — a static `HUMAN_ERRORS` map and a function that iterates over its keys. The `FilterSelect` component is a pixel-perfect copy between `suppliers/page.tsx` and `incidents/page.tsx`.

**Proposed abstraction:**

A shared `uis/backoffice/lib/error-map.ts` export:

```ts
export function toHumanError(raw: string, humanMap: Record<string, string>): string {
  for (const [key, human] of Object.entries(humanMap)) {
    if (raw.includes(key)) return human;
  }
  return "Something unexpected happened. Please try again or contact support.";
}
```

And the `FilterSelect` component should be moved into the proposed `uis/backoffice/components/ui/` directory.

---

## Root causes — performance-related

| Observation | Root cause | Severity |
|---|---|---|
| CLS on interaction (0.335 dashboard, 0.335 candidates, 0.246 suppliers) | Interaction-triggered content injection without reserved layout space — likely dropdowns, modals, or data-loaded sections pushing existing content | **High** |
| INP healthy (≤33 ms on desktop) | App is fast for click/interaction response; the CLS issue happens *after* the interaction completes | — |
| Navigation CLS healthy (≤0.001) | Pages have stable server-rendered shells | — |
| No image dimension warnings | Images in both apps use `next/image` with explicit `width`/`height` | — |
| Font loading | Manrope on corporate site uses `next/font` with `display: swap` (implicit); Geist/Geist Mono on backoffice uses the same. Both are good. | — |
| TTFB is localhost only | Sub-millisecond local API latency is not representative of a deployed environment | Info |
| Best Practices score 96 on corporate | Non-passive `touchstart` / `mousewheel` listeners? | Low |
| Backoffice Accessibility 96 | Missing or redundant ARIA labels on interactive elements | Low |
| No `instant` layout caching used | 4 page layouts (`candidates/layout.tsx`, `incidents/layout.tsx`, `inventory/layout.tsx`, `suppliers/layout.tsx`) all export `instant = false`, which disables Next.js Partial Prerendering (PPR) and Instant Loading. Re-evaluating this trade-off could improve perceived load time on navigation. | Medium |

---