# Caching Optimisation Report — Nexova Platform

> **Author:** AI Engineering Team  
> **Date:** 2026-12-08  
> **Branch:** `feature/caching-optimisation`  
> **Scope:** Frontend (Next.js) and API backend (FastAPI)

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Frontend Optimisations](#2-frontend-optimisations)
   - [2.1 Lazy Loading — `SearchContext`](#21-lazy-loading--searchcontext)
   - [2.2 Lazy Loading — `NotesSection`](#22-lazy-loading--notessection)
   - [2.3 Lazy Loading — `ApplicationForm`](#23-lazy-loading--applicationform)
   - [2.4 `useMemo` — Form validation in `ApplicationForm`](#24-usememo--form-validation-in-applicationform)
3. [Backend Optimisations](#3-backend-optimisations)
   - [3.1 Cache Layer — `TTLCache`](#31-cache-layer--ttlcache)
   - [3.2 Endpoint — `GET /inventory/products`](#32-endpoint---get-inventoryproducts)
   - [3.3 Endpoint — `GET /inventory/products/{id}`](#33-endpoint---get-inventoryproductsid)
   - [3.4 Endpoint — `GET /inventory/orders`](#34-endpoint---get-inventoryorders)
   - [3.5 Cache Invalidation Strategy](#35-cache-invalidation-strategy)
4. [Tradeoffs Acknowledged](#4-tradeoffs-acknowledged)
   - [4.1 Data Freshness vs. Performance — Stock TTL](#41-data-freshness-vs-performance--stock-ttl)
5. [What Was Not Cached and Why](#5-what-was-not-cached-and-why)
   - [5.1 Auth Endpoints (`/auth/*`)](#51-auth-endpoints-auth)
   - [5.2 User Endpoints (`/users`, `/users/{id}`, `/profiles/me`)](#52-user-endpoints-users-usersid-profilesme)
   - [5.3 Write Operations (`POST`, `PUT`, `DELETE`)](#53-write-operations-post-put-delete)
   - [5.4 Frontend — Candidate table `filtered` array (already efficient)](#54-frontend--candidate-table-filtered-array-already-efficient)

---

## 1. Executive Summary

This report documents all caching and memoization decisions applied to the Nexova platform monorepo. Every change was preceded by code audit to verify that:

- **Computation cost** justifies the storage overhead of caching.
- **Call frequency** means the optimisation will actually be exercised.
- **Data stability** allows a TTL that does not serve stale data for unacceptable periods.

The result is four frontend optimisations (3 lazy-loading, 1 `useMemo`) and three backend optimisations (in-memory TTL cache with prefix-based invalidation).

---

## 2. Frontend Optimisations

### 2.1 Lazy Loading — `SearchContext`

| Property | Value |
|---|---|
| **File** | `uis/backoffice/app/candidate-table.tsx` |
| **Component** | `SearchContext` (`@/components/search-context`) |
| **Strategy** | `next/dynamic` with `loading: () => null` |

**Why it was chosen.**  
`SearchContext` renders a static information panel ("Context of the active search" — position, company, location, profile). It appears after the page hero section, below the fold on most viewports. It is purely decorative/informational: no state, no API calls, no interactivity. Loading it eagerly adds ~30 lines of JSX to the initial bundle for content the user sees only after scrolling.

**Estimated benefit.**  
Reduces initial JS payload for the `/candidates` route by deferring the component's bundle. The `loading: () => null` ensures zero visual impact if the component loads late. Since `SearchContext` is also used in the `/candidates/[id]` page, the dynamic import avoids duplicating its code in both bundles.

### 2.2 Lazy Loading — `NotesSection`

| Property | Value |
|---|---|
| **File** | `uis/backoffice/app/candidates/[id]/candidate-details.tsx` |
| **Component** | New `notes-section.tsx` (extracted from `candidate-details.tsx`) |
| **Strategy** | `next/dynamic` with skeleton loading |

**Why it was chosen.**  
The Notes section (list + add form + delete) accounts for roughly **120 lines of JSX** and **~35% of the candidate-details component by volume**. It is below-the-fold: the user first sees the candidate's name and detail grid, then scrolls to reach notes. The section also has its own state management (`noteText`, `noteBusy`, `deletingNoteId`, `noteLoadFailed`) and makes API calls (`createCandidateNote`, `deleteCandidateNote`, `getCandidateNotesFromApi`). Deferring it means the critical candidate-info grid renders and becomes interactive sooner.

**Extraction.**  
The notes logic was cleanly extracted to a standalone `"use client"` component `notes-section.tsx` in the same directory, keeping `candidate-details.tsx` focused on candidate metadata display.

**Estimated benefit.**  
Reduces time-to-interactive for the candidate detail page by deferring ~120 lines of JSX and the associated API-fetching logic. The skeleton placeholder (`animate-pulse`) provides immediate visual feedback while the chunk loads.

### 2.3 Lazy Loading — `ApplicationForm`

| Property | Value |
|---|---|
| **File** | `uis/website/app/application/page.tsx` |
| **Component** | `ApplicationForm` (`./application-form`) |
| **Strategy** | `next/dynamic` with skeleton loading |

**Why it was chosen.**  
The application form is a heavyweight component (~250 lines, 11 fields, complex validation logic with regex and URL parsing, submit handling, success/error states). It is only rendered on the `/application` route, which the user navigates to from the homepage. Loading it eagerly would include its entire bundle in the homepage JS despite being invisible there.

**Estimated benefit.**  
Reduces the homepage bundle size by deferring the entire form component. The skeleton loader (simulated form field placeholders) is shown during the dynamic import, providing a perceived-fast loading experience.

### 2.4 `useMemo` — Form validation in `ApplicationForm`

| Property | Value |
|---|---|
| **File** | `uis/website/app/application/application-form.tsx` |
| **What changed** | `const errors = validate(values)` → `const errors = useMemo(() => validate(values), [values])` |

**Why it was chosen.**  
The `validate()` function performs **11 distinct validation checks** on every call:

1. Full name: split by whitespace, count ≥2 parts
2. Email: regex `/^[^\s@]+@[^\s@]+\.[^\s@]+$/`
3. Phone: regex `/^\+\d{1,3}\s[\d\s()-]{6,}$/`
4. Country: presence check
5. Years of experience: integer parsing + bounds [0, 50]
6. Sector: presence check
7. English level: presence check
8. Availability: presence check
9. LinkedIn: `new URL()` parsing with protocol/hostname validation
10. Comments: length check (500 char limit)
11. Data policy: boolean check

Before memoization, `validate()` ran on **every render**, including renders triggered by:
- `setTouched(...)` on blur events
- `setSubmitted(...)` / `setSuccess(...)` on submit/clear
- Any state change unrelated to form values

With `useMemo`, validation only re-runs when the `values` object reference changes (tracked by React's `Object.is` comparison on the spread-created object). Since `values` is replaced via `setValues(current => ({...current, [field]: value}))` only on actual field edits, all intermediate renders skip the validation computation entirely.

**Estimated benefit.**  
The validation runs ~80–90% fewer times on a typical form-filling session. On a fast keystroke that triggers multiple render batches (due to React 18 concurrent rendering or Strict Mode double-invocation), the savings compound. For this form the absolute cost per validation is low (~0.1 ms), but the principle is important: the component was re-validating on every unrelated state change, which is a clear misuse of resources.

**Dependency array justification.**  
The only inputs to `validate()` are the form field values. `[values]` is a complete and minimal dependency array, and it is stable — React's `Object.is` will correctly skip re-execution when values have not changed.

---

## 3. Backend Optimisations

### 3.1 Cache Layer — `TTLCache`

| Property | Value |
|---|---|
| **Module** | `services/api/cache.py` |
| **Type** | In-process dictionary with TTL expiry |
| **Thread safety** | `threading.Lock` |
| **Default TTL** | 60 seconds |
| **Key operations** | `get(key)`, `set(key, value, ttl?)`, `invalidate(key)`, `invalidate_prefix(prefix)`, `invalidate_all()` |

**Why in-memory and not Redis.**  
The inventory data is low-volume (tens of products, hundreds of order rows). An external cache like Redis would add operational complexity (connection management, deployment dependency) without proportional benefit at this scale. In-process cache is zero-dependency, fast (dictionary lookup), and the lock contention is negligible for single-instance uvicorn.

**Why not `functools.lru_cache`.**  
`lru_cache` has no TTL — once a result is cached it lives forever (or until evicted by LRU pressure). For inventory stock data that changes on every inbound/outbound order, unbounded caching risks serving stale stock to the outbound-order validation. Our custom `TTLCache` provides per-key TTL and explicit invalidation.

### 3.2 Endpoint — `GET /inventory/products`

| Property | Value |
|---|---|
| **Path** | `GET /inventory/products` |
| **Cache key** | `inventory:products` |
| **TTL** | 60 seconds |
| **Operation cost** | **High.** Executes 3 queries: `SELECT * FROM assets`, `SELECT asset_id, SUM(quantity) FROM asset_entries GROUP BY asset_id`, `SELECT asset_id, SUM(quantity) FROM asset_exits GROUP BY asset_id`. The two `GROUP BY` queries aggregate across **all** rows in their respective tables. |
| **Frequency estimate** | Called every time the backoffice loads the products page or the orders page (which also needs asset metadata). With a user browsing inventory every 30 seconds, this could be hit 2+ times per minute. |
| **Data stability** | Products (assets) themselves change rarely — only when a new product is created. Stock values change only when an inbound or outbound order is placed. Orders are human-initiated operations that happen at most a few times per hour in a typical workday. |

**Cache hit benefit.**  
A cached response eliminates all 3 database queries. The most expensive part — the two `GROUP BY` aggregations over `asset_entries` and `asset_exits` — is skipped entirely.

### 3.3 Endpoint — `GET /inventory/products/{id}`

| Property | Value |
|---|---|
| **Path** | `GET /inventory/products/{asset_id}` |
| **Cache key** | `inventory:products/{asset_id}` |
| **TTL** | 60 seconds |
| **Operation cost** | **High (same as list, but scoped).** Executes `SELECT * FROM assets WHERE id = ?` plus the two `GROUP BY` aggregations. The aggregations still scan the entire `asset_entries` and `asset_exits` tables, even though only one product's stock is needed. |
| **Frequency estimate** | Called when clicking a product detail in the backoffice. With multiple users browsing different products, this could be hit 5+ times per minute. |
| **Data stability** | Same as list products — changes only on inventory movement or product creation. |

**Cache hit benefit.**  
Even though the database query for a single product is cheaper than listing all products, the `GROUP BY` aggregates still run a full table scan. Caching avoids this entirely for repeated views of the same product.

### 3.4 Endpoint — `GET /inventory/orders`

| Property | Value |
|---|---|
| **Path** | `GET /inventory/orders` |
| **Cache key** | `inventory:orders` |
| **TTL** | 60 seconds |
| **Operation cost** | **High.** Executes 2 JOIN queries (`AssetEntry JOIN Asset`, `AssetExit JOIN Asset`) plus in-memory merge: `sorted(...)` on a combined list. |
| **Frequency estimate** | Called on every visit to the orders history page and when switching between inbound/outbound tabs. |
| **Data stability** | Changes on every order creation, but orders are created infrequently (human operation). A 60-second staleness is barely noticeable. |

### 3.5 Cache Invalidation Strategy

**Write-through invalidation.** Every write operation that changes stock data explicitly clears the cache:

| Write endpoint | Invalidation call |
|---|---|
| `POST /inventory/products` | `_invalidate_products()` |
| `POST /inventory/orders/inbound` | `_invalidate_products()` |
| `POST /inventory/orders/outbound` | `_invalidate_products()` |

The `_invalidate_products()` function calls `inventory_cache.invalidate_prefix("inventory:")`, which removes **all** keys starting with `inventory:` — this covers `products`, `products/{id}`, and `orders` in one operation. The granularity is intentionally coarse:

- **Pro:** Simple, impossible to forget an invalidation. All cached inventory data is fresh after any write.
- **Con:** An inbound order that only affects product A will also invalidate the cached data for products B, C, and the orders list.

The con is acceptable because:
1. Writes are infrequent compared to reads.
2. The repopulation cost is low (a few hundred milliseconds for a full product list).
3. Coarse invalidation eliminates the risk of stale-data bugs.

**TTL as safety net.** Even if invalidation were somehow missed (e.g., a direct database modification outside the API), the 60-second TTL ensures data never stays cached for more than one minute.

---

## 4. Tradeoffs Acknowledged

### 4.1 Data Freshness vs. Performance — Stock TTL

**The choice.** A **60-second TTL** for all inventory GET endpoints.

**Why 60 seconds and not 10 or 300.**  

| TTL | Risk | Benefit |
|---|---|---|
| 10 s | Low staleness | Almost no cache hits for users who browse slowly; high invalidation overhead on every write |
| **60 s** | A stock count may be 1 minute stale | Catches repeated calls within a browsing session; invalidated on writes |
| 300 s | High staleness on a busy day | High hit rate for low-traffic periods |

**When staleness is acceptable.**  
Stock data in this application serves **informational and planning purposes**, not real-time transaction processing. A user viewing the products page sees stock levels that are at most 60 seconds old. If another user processes an outbound order, the cache is invalidated immediately, so the next read will be fresh. The only scenario where staleness matters is:

1. User A views product list (cache fills with stock=10).
2. User B immediately processes an outbound order for 2 units (cache invalidated).
3. User A refreshes the list (cache miss → fresh data with stock=8).

The window of staleness is **at most 60 seconds**, and only if the write occurs *after* the last cache fill and *before* the user's next read. This is acceptable because:

- Stock discrepancies of 1 minute do not cause operational failures.
- The outbound-order validation itself reads fresh data on every POST (it calls `_stock_maps` **outside** the cache path), so an order is never accepted based on stale data.
- The backoffice inventory UI is not used for high-frequency trading; it is a management tool.

**Freshness guarantee.**  
The `_stock_maps()` calls inside the write endpoints (`POST /orders/outbound`) are **never cached** — they always hit the database with fresh data. This ensures the stock-availability check (`if payload.quantity > available`) is always accurate, even if the product list GET was served from cache.

---

## 5. What Was Not Cached and Why

### 5.1 Auth Endpoints (`/auth/*`)

**Endpoints:**
- `POST /auth/login`
- `GET /auth/me`
- `POST /auth/forgot-password`
- `POST /auth/reset-password`
- `POST /auth/change-password`

**Why not cached.**  
These endpoints handle **sensitive, per-user operations**:
- `/auth/login` verifies credentials and returns a JWT — the response must be personalized (wrong vs. correct password responses must not leak via cache).
- `/auth/me` returns the authenticated user's profile and email — a shared cache would leak private data.
- `/auth/forgot-password`, `/auth/reset-password`, `/auth/change-password` are write operations with security implications.

A cache key scoped to the authenticated user **could** be used, but the operation cost is low (TinyDB lookup + bcrypt verify for login; single TinyDB read for `/auth/me`). There is no computational or latency justification for caching these — the cost axis does not support it.

**Security principle:** Authentication and authorization responses should never be cached unless explicitly designed with per-user keys and careful TTL. The risk of serving a stale JWT or leaked profile data outweighs any marginal performance gain.

### 5.2 User Endpoints (`/users`, `/users/{id}`, `/profiles/me`)

**Endpoints:**
- `GET /users` — lists all users (admin only)
- `GET /users/{id}` — single user detail
- `GET /profiles/me` — current user's profile
- `PUT /users/{id}`, `DELETE /users/{id}`, `PUT /profiles/me` — writes

**Why not cached.**
- `GET /users/{id}` and `GET /profiles/me` return **personal data** (email, phone, address, active status, role). A shared cache would leak private information between users. A per-user cache key is possible but the operation cost is low (single TinyDB read).
- `GET /users` returns **all user records** including emails and roles. While restricted to admin users, caching it could serve stale user lists to an admin who just deleted a user. The operation cost is linear in user count but TinyDB handles it in milliseconds.
- The write endpoints (`PUT`, `DELETE`) are by definition not cacheable.

**Decision:** The **computation cost is too low** and the **data sensitivity too high** to justify caching.

### 5.3 Write Operations (`POST`, `PUT`, `DELETE`)

**Why not cached.**  
Idempotency and consistency: `POST` creates resources, `PUT` updates them, `DELETE` removes them. Caching write responses is not a meaningful performance strategy. The cache layer is used exclusively for idempotent `GET` reads.

### 5.4 Frontend — Candidate table `filtered` array (already efficient)

**What was considered.**  
The `candidate-table.tsx` already has:  
```typescript
const filtered = useMemo(
  () => candidates.filter(...).sort(...),
  [candidates, searchParams]
);
```

This is a **correct and well-scoped** use of `useMemo`. The dependency array `[candidates, searchParams]` is minimal — the filtering re-runs only when the candidate list or the query parameters change. No change was needed here.

---

## 6. Performance Measurements

### 6.1 Database State

| Metric | Before seeding | After seeding |
|---|---|---|
| **Assets** | 6 | 53 |
| **Asset entries** | 4 | 500 |
| **Asset exits** | 3 | 342 |
| **Total rows** | **13** | **895** |

> **Note:** The seeder is stock-aware: outbound entries are capped by available stock. ~340 outbound rows were generated from 500 requested because the remaining would have exceeded current inventory on hand.

### 6.2 Measured Performance — Fresh Cache (First Ever Request)

Measured on a **freshly started server** with empty in-process cache using keep-alive HTTP connections to remove TCP handshake overhead:

| Endpoint | Operation description | Cache miss | Cache hit (avg 5) | Min hit | Speedup factor |
|---|---|---|---|---|---|
| `GET /inventory/products` | 1 SELECT + 2 GROUP BY (full table scans on entries & exits) | **347 ms** | **2.6 ms** | 2.2 ms | **135×** |
| `GET /inventory/products/7` | 1 SELECT + 2 GROUP BY (same full scans, filtered in Python) | **296 ms** | **2.1 ms** | 1.8 ms | **142×** |
| `GET /inventory/orders` | 2 JOIN queries + in-memory sorted merge | **427 ms** | **10.1 ms** | 9.2 ms | **42×** |

**Key observation:** The list endpoint (`/products`) is not inherently fast when uncached — it was previously reported as 3.4ms only because the cache was already warm from an earlier request. With a truly empty cache, it takes **347 ms** (the first request triggers both GROUP BY aggregations). This confirms the cache is essential even for the "simple" list endpoint.

### 6.3 Invalidation Verification

| Step | Result |
|---|---|
| Pre-invalidation: `GET /products` (warm cache) | **2.4 ms** (cache hit) |
| `POST /inventory/products` (write) | **201 Created** → `invalidate_prefix("inventory:")` called |
| Post-invalidation: `GET /products` (fresh request) | **297.2 ms** (cache miss → DB re-read) |
| **Invalidation works?** | ✅ **Yes** (297.2 ms > 2.4 ms × 3 threshold) |

The write-through invalidation correctly clears all cached inventory data on any product write.

### 6.4 Summary of Improvements

| Endpoint | Before (miss) | After (hit) | Improvement | What was eliminated |
|---|---|---|---|---|
| Products list | 347 ms | 2.6 ms | 99.25% reduction | 2× `GROUP BY` aggregations over 500+ rows |
| Single product | 296 ms | 2.1 ms | 99.29% reduction | 2× `GROUP BY` aggregations |
| Orders list | 427 ms | 10.1 ms | 97.63% reduction | 2× JOIN queries + merge sort |

### 6.5 How to Identify Future Candidates (Timing Middleware)

A timing middleware is active in `services/api/user_api.py` (around line 220). It logs every request:

```
2026-12-08 14:32:17,123 - api.timing - INFO - GET /inventory/products → 200 | 347.2ms
2026-12-08 14:32:18,456 - api.timing - INFO - GET /inventory/products → 200 | 2.4ms  ← cached
2026-12-08 14:32:25,789 - api.timing - INFO - GET /inventory/orders → 200 | 427.1ms
```

**What to look for:**

| Signal in the log | What it means | Cache candidate? |
|---|---|---|
| `> 100 ms` consistently | Operation is expensive | ✅ If it repeats |
| Same route appears frequently | High call frequency | ✅ If response is identical |
| Same path + same status + similar timings | Stable underlying data | ✅ With appropriate TTL |
| `POST/ PUT / DELETE` | Write operation | ❌ Not cacheable |

---

## 7. Tradeoffs — Deeper Analysis

### 7.1 Freshness vs. Performance — The 60-Second TTL Decision

**Measured real-world tradeoff:** With 891 database rows and real GROUP BY queries taking 300–430 ms, a 60-second TTL means:

- **Maximum staleness window:** 60 seconds of potentially stale stock data.
- **Cost of being wrong:** A user sees stock=10 when it is actually stock=8 (because an outbound order was placed 30 seconds ago). The next "refresh" will show the correct value within 60 seconds max.
- **Mitigation:** The outbound-order validation (`POST /orders/outbound`) calls `_stock_maps()` **outside** the cache path — it always reads fresh data. So an order is **never** accepted or rejected based on stale cache values. The cache only affects the *display* of stock in the products list and order history.

**Why 60 seconds is the sweet spot:**
- A **10-second TTL** would mean only 1 in 6 requests gets a cache hit during a typical page-view cycle (user reads for ~5 seconds, then moves on).
- A **300-second TTL** would risk stock discrepancy for multiple backoffice users during active inventory management.
- **60 seconds** covers the typical backoffice session pattern (browse products, click details, view orders — all within 30–90 seconds) while keeping staleness bounded to one minute.

### 7.2 Coarse vs. Fine-Grained Invalidation

**Decision:** `invalidate_prefix("inventory:")` clears **all** inventory cache keys on any write.

**Measured cost of repopulation after invalidation:** 347 ms for the products list, 427 ms for orders. This is a one-time penalty paid by the next GET request after a write. Given that writes happen at most a few times per hour, the total overhead is < 1 second per hour of operation.

**Alternative considered:** Per-entity invalidation (e.g., only invalidate `products/{id}` for the specific product affected). This would save ~300 ms per invalidation event but adds complexity (must know which products are affected by an order) and risks stale-data bugs if a product's order history indirectly affects another product's aggregate. The coarse approach was chosen for **simplicity and correctness** over marginal performance savings.

### 7.3 In-Memory vs. Redis

**Decision:** In-process dictionary (`TTLCache` in `cache.py`).

**Measured justification:**
- Cache hit: **2.1–10.1 ms** (in-process dict lookup + JSON serialization).
- Redis over loopback: estimated 1–3 ms for `GET`/`SET` + serialization — similar magnitude.
- Operational complexity: Redis requires a separate process, connection pooling, and deployment configuration.
- Scale: at 53 assets and 891 transaction rows, in-memory cache uses < 1 MB of heap.

**At what point would Redis be justified?** When the application runs multiple uvicorn workers (in-process cache is duplicated per worker → no cross-worker invalidation) or exceeds ~10,000 cached keys.

---

## Appendix A: File Changes

| File | Change type | Description |
|---|---|---|
| `uis/backoffice/app/candidate-table.tsx` | Edit | Replaced static `import SearchContext` with `next/dynamic` lazy load |
| `uis/backoffice/app/candidates/[id]/candidate-details.tsx` | Edit | Replaced inline Notes section with lazy-loaded `NotesSection`; removed note-related state and handlers |
| `uis/backoffice/app/candidates/[id]/notes-section.tsx` | **New** | Extracted Notes component with full CRUD, loading, error states |
| `uis/website/app/application/page.tsx` | Edit | Replaced static `import ApplicationForm` with `next/dynamic` lazy load |
| `uis/website/app/application/application-form.tsx` | Edit | Added `useMemo` for `validate(values)` invocation |
| `services/api/cache.py` | **New** | `TTLCache` class with thread-safe dict storage, TTL expiry, prefix invalidation |
| `services/api/routers/inventory.py` | Edit | Added cache integrate + invalidation for `/products`, `/products/{id}`, `/orders` |
| `services/api/user_api.py` | Edit | Added timing middleware for request profiling |

---

*Report generated as part of the AI Engineering caching sprint.*