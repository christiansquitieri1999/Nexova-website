# Nexova Telemetry Plan

> **Version:** 1.0.0  
> **Status:** Draft — pending team review  
> **Author:** Technology Team (RFI response)  
> **Related schemas:** `event-schemas.json` (event envelope)  
> **Last updated:** 2026-12-09

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [System Context](#2-system-context)
3. [Inventory Management Flow — Instrumentation Map](#3-inventory-management-flow--instrumentation-map)
4. [Telemetry Event Envelope](#4-telemetry-event-envelope)
5. [Event Taxonomy & Legend](#5-event-taxonomy--legend)
6. [Phase 1 — Mandatory Metrics](#6-phase-1--mandatory-metrics)
7. [Phase 2 — Technical & Security Health](#7-phase-2--technical--security-health)
8. [Phase 3 — Business Intelligence & User Behaviour](#8-phase-3--business-intelligence--user-behaviour)
9. [Phase 4 — Future & Cross-System](#9-phase-4--future--cross-system)
10. [Delivery Strategy — Stream vs. Batch Classification](#10-delivery-strategy--stream-vs-batch-classification)
11. [Throttle / Debounce Strategy](#11-throttle--debounce-strategy)
12. [Risks and Exclusions](#12-risks-and-exclusions)
13. [Data Governance & Privacy](#13-data-governance--privacy)
14. [Appendix: Complete Event Properties Matrix](#14-appendix-complete-event-properties-matrix)
15. [Appendix: Inventory Flow Instrumentation Points](#15-appendix-inventory-flow-instrumentation-points)
16. [Appendix: Ingestion Pipeline Design Notes](#16-appendix-ingestion-pipeline-design-notes)

---

## 1. Executive Summary

This document responds to the management RFI regarding the instrumentation of the Nexova inventory management system. It identifies every meaningful telemetry opportunity across the entire application — both technical and business.

**Current situation:** The FastAPI inventory system handles products (training materials, certifications, onboarding equipment), inbound and outbound orders, user management, and supplier interactions. It enforces a non-negotiable rule: stock is never modified directly, only through traceable orders. However, the system produces zero telemetry today — no one can answer basic operational questions (order volume, error rates, user behaviour).

**Core principle:** Every event in this catalogue exists because it answers a question we cannot answer today, or one we will likely need to answer tomorrow. Every event satisfies the golden rule:

> *"We capture `[event_type]` because we need to know `[hypothesis]`, which allows us to make the decision `[concrete decision]`."*

**Classification:** Each event is labelled as either:
- **📌 MANDATORY** — Required by the company BRIEFING. These are the floor, not the ceiling.
- **💡 IDENTIFIED OPPORTUNITY** — Proposed by the technology team based on exploration of system components.

**Structure — 4 Phases:**

| Phase | Focus | Count | Type |
|-------|-------|-------|------|
| **Phase 1** | Mandatory business metrics from BRIEFING | 5 | All mandatory |
| **Phase 2** | Technical & security health | 25 | All identified opportunities |
| **Phase 3** | Business intelligence & user behaviour | 11 | All identified opportunities |
| **Phase 4** | Future & cross-system integration | 2 | All identified opportunities |
| **Total** | | **43 events** | |

---

## 2. System Context

### 2.1 Company Profile

Nexova is an HR consulting firm with three business lines: **headhunting**, **customer support outsourcing**, and **corporate training**. The inventory system manages **training and certification material** (produced by Elena, L&D) and **onboarding kits** (handled by Patricia, HR). The material is distributed to clients, candidates, Nexova's own consultants, and Roberto's 30 outsourced support agents.

### 2.2 Inventory Entities

| Entity | Nexova Implementation | DB Table |
|--------|----------------------|----------|
| `Asset` (Product) | A training or onboarding material item: e.g. `B2B sales certification kit`, `support onboarding manual`, `access credential`, `temporary assignment laptop`. Categories: `training_kit`, `certification`, `onboarding_equipment`. | `assets` |
| `InboundOrder` (AssetEntry) | Arrival of a new batch of material from a supplier (printer, e-learning platform, hardware vendor). Adds to stock. | `asset_entries` |
| `OutboundOrder` (AssetExit) | Delivery of a kit or certificate to a client, candidate, consultant, or support agent. Removes from stock. Exit types: `allocation` (to a named person) or `consumption` (used/destroyed). | `asset_exits` |
| `User` | System user with role (`admin`, `manager`, `user`), linked to a `Profile` (name, phone, address). | `users.json` (TinyDB) |
| `Office` | Valencia (EUR) or Miami (USD). | Column on asset_entries/exits/assets |
| `Programme` | Training or certification programme the material belongs to (e.g. `b2b-sales`, `basic-leadership`). | Derived from product metadata |

### 2.3 Existing API Endpoints (Instrumentation Targets)

| Module | Endpoints | Purpose |
|--------|-----------|---------|
| **Auth** | `POST /auth/login` | Authenticate with email + password |
| | `GET /auth/me` | Return current user profile |
| | `POST /auth/forgot-password` | Request password reset email |
| | `POST /auth/reset-password` | Consume reset token + set new password |
| | `POST /auth/change-password` | Change password while authenticated |
| **Users** | `POST /users` | Register new user (admin or self-service) |
| | `GET /users` | List all users |
| | `GET /users/{id}` | Get user with profile |
| | `PUT /users/{id}` | Update user (email, password, role, active status) |
| | `DELETE /users/{id}` | Delete user account |
| **Profiles** | `GET /profiles/me` | Get own profile |
| | `PUT /profiles/me` | Update own profile (name, phone, address) |
| **Inventory** | `GET /inventory/products` | List all products with current stock |
| | `POST /inventory/products` | Create a new product |
| | `GET /inventory/products/{id}` | Get single product with stock |
| | `POST /inventory/orders/inbound` | Create inbound order (adds stock) |
| | `POST /inventory/orders/outbound` | Create outbound order (removes stock, validated against available) |
| | `GET /inventory/orders` | List all orders (inbound + outbound, sorted by date) |
| **Incidents** | `GET /health` | Health check endpoint |
| | `POST /api/incidents/analyze` | Upload CSV for incident analysis |
| | `GET /api/incidents/results/exports` | Download analysis results as CSV |
| **Suppliers** | `supplier_api.py` | External supplier API bridge (HTTP calls to supplier endpoints) |

### 2.4 Business Rules (Non-Negotiable)

1. **Stock is never modified directly** — every stock change goes through `InboundOrder` or `OutboundOrder`, traceable to a user (`user_uuid`).
2. Amounts recorded in office local currency (EUR for Valencia, USD for Miami) — no conversion at telemetry layer.
3. **No personal data** (candidate, client, consultant names) in event properties — only programme/kit identifiers.
4. Interface language (Spanish/English) and office are independent dimensions.
5. Products belong to categories: `training_kit`, `certification`, `onboarding_equipment`.

### 2.5 Key Personnel (Stakeholders)

| Person | Role | Telemetry Interest |
|--------|------|--------------------|
| **Elena** | L&D Manager | Material production planning, programme demand, restocking |
| **Patricia** | HR Manager | Onboarding kit allocation, staff training needs |
| **Roberto** | Support Ops Manager | 30 outsourced agents' equipment provisioning |
| **Laura** | Executive | Weekly aggregated reports, cost trends, operational KPIs |

---

## 3. Inventory Management Flow — Instrumentation Map

```
┌─────────────────────────────────────────────────────────────────────────┐
│                 COMPLETE INVENTORY MANAGEMENT FLOW                       │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  ┌──────────┐    ┌──────────┐    ┌──────────────┐    ┌───────────────┐  │
│  │ 1. AUTH  │───▶│ 2. VIEW  │───▶│ 3. CREATE    │───▶│ 4. SYSTEM    │  │
│  │  LOGIN   │    │PRODUCTS  │    │ INBOUND/     │    │ VALIDATES    │  │
│  │          │    │ / STOCK  │    │ OUTBOUND     │    │              │  │
│  └──────────┘    └──────────┘    │ ORDER        │    │ • Stock > qty│  │
│       │                          └──────────────┘    │ • Product    │  │
│       ▼                                               │   exists    │  │
│  ┌──────────┐                                         │ • User auth │  │
│  │ SESSION  │                                         │ • FK check  │  │
│  │ EXPIRES  │                                         └──────┬───────┘  │
│  └──────────┘                                                │          │
│        │                                                     ▼          │
│        │                                              ┌──────────────┐  │
│        │                                              │  5. PASS?    │  │
│        │                                              │              │  │
│        │                                   YES ◀─────┤              ├──┼──▶ 6. ORDER CREATED
│        │                                              │              │  │       (event emitted)
│        │                                              └──────┬───────┘  │
│        │                                                     │ NO       │
│        │                                                     ▼          │
│        │                                              ┌──────────────┐  │
│        │                                              │  7. ORDER    │  │
│        │                                              │  REJECTED    │  │
│        │                                              │  (event)     │  │
│        │                                              └──────────────┘  │
│        │                                                                  │
│        └──────────────────── 8. POST-CREATE ────────────────────────────┘
│                                     │
│                                     ▼
│                          ┌──────────────────────┐
│                          │ 9. STOCK THRESHOLD   │
│                          │    CHECK (auto)      │
│                          └──────────────────────┘
│                                     │
│                          ┌──────────────────────┐
│                          │ 10. COST VARIANCE    │
│                          │    CHECK (inbound)   │
│                          └──────────────────────┘
│
│  ──── DIRECT STOCK MODIFICATION (ILLEGAL) ───────────────────────────┐
│                                                                       │
│  User or API consumer attempts to call a non-existent or              │
│  unauthorised endpoint to modify stock directly ──▶ SYSTEM REJECTS ──▶│
│  `direct_stock_edit_rejected` event emitted.                          │
│                                                                       │
└─────────────────────────────────────────────────────────────────────────┘
```

**10 Instrumentation Points Identified:**

| # | Point | Description | Event(s) |
|---|-------|-------------|----------|
| 1 | **Login** | User authenticates into the system | `login_attempted`, `login_succeeded`, `login_failed` |
| 2 | **View products/stock** | User lists products or views stock before creating an order | `backoffice_page_viewed`, `search_performed` |
| 3 | **Order submission** | User submits an inbound or outbound order | `inbound_order_created`, `outbound_order_created` |
| 4 | **Stock sufficiency validation** | System checks if available stock >= requested quantity (outbound) | `outbound_order_rejected_insufficient_stock` (if fails) |
| 5 | **Product existence validation** | System checks if the product exists | Part of `api_error_response` (404) |
| 6 | **Order creation success** | Order is persisted to database | `inbound_order_created`, `outbound_order_created` |
| 7 | **Order rejection** | System returns 400/404 and rejects the order | `outbound_order_rejected_insufficient_stock`, `api_error_response` |
| 8 | **Post-creation threshold check** | After outbound, system checks if stock fell below minimum | `stock_threshold_triggered` |
| 9 | **Post-creation cost variance check** | After inbound, system checks if unit cost varies from historical average | `kit_cost_variance_detected` |
| 10 | **Direct stock modification attempt** | Any attempt to bypass order-based mutation and edit stock directly | `direct_stock_edit_rejected` |

---

## 4. Telemetry Event Envelope

Every telemetry event **MUST** conform to the envelope defined in `event-schemas.json`.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `eventId` | string | ✅ | UUID v4 — globally unique identifier for this event instance. |
| `timestamp` | string | ✅ | ISO 8601 UTC timestamp (e.g. `2026-12-09T10:30:00.000Z`). |
| `sessionId` | string | ✅ | User session identifier. Nullable for system events. |
| `userId` | string | ✅ | Authenticated user ID (hex 8-char). Nullable for anonymous events. |
| `event_type` | string | ✅ | Event type in `entity_action` format. |
| `schemaVersion` | string | ✅ | Semantic version of the envelope (e.g. `1.0.0`). |
| `requestId` | string | ✅ | Correlation ID linking frontend -> backend -> logs. |
| `source` | string | ❌ | Component that emitted the event (default: `backend-api`). |
| `severity` | string | ❌ | Log severity: `debug`, `info`, `warning`, `error`, `critical`. |
| `properties` | object | ✅ | Event-specific payload. See per-event specifications. |
| `environment` | string | ❌ | Deployment environment (default: `development`). |

---

## 5. Event Taxonomy & Legend

**Naming convention:** `{domain}_{action}` -- lowercase, snake_case, past tense verb.

**Legend for classification:**

| Badge | Meaning |
|-------|---------|
| **📌 MANDATORY** | Defined in the company BRIEFING. Must be instrumented in Phase 1. |
| **💡 IDENTIFIED OPPORTUNITY** | Proposed by the technology team after exploring the application. |

---

## 6. Phase 1 -- Mandatory Metrics

> These five metrics are the **floor, not the ceiling**. They are defined in the company BRIEFING and MUST be instrumented end-to-end before any additional events.

---

### 6.1 `inbound_order_created` (MANDATORY — BRIEFING-required)

| Attribute | Value |
|-----------|-------|
| **Classification** | **📌 MANDATORY** |
| **Fires when** | A new batch of training or onboarding material arrives from a supplier (`POST /inventory/orders/inbound` succeeds and returns 201). |
| **Golden sentence** | *We capture `inbound_order_created` because we need to know how much material is being produced/purchased, for which programme, and at what cost, which allows us to plan material production based on expected enrolment demand (Elena).* |
| **Decision** | Plan material production based on expected enrolment demand (Elena). |
| **Source** | `backend-api` |
| **Severity** | `info` |
| **Processing** | Stream |

**Properties:**

| Field | Type | Req | Description |
|-------|------|-----|-------------|
| `office` | string | ✅ | `valencia` or `miami` |
| `product_id` | integer | ✅ | Asset/Product DB primary key |
| `product_category` | string | ✅ | `training_kit`, `certification`, or `onboarding_equipment` |
| `programme_id` | string | ✅ | Programme identifier (e.g. `b2b-sales`, `basic-leadership`) |
| `quantity` | integer | ✅ | Number of units received |
| `currency` | string | ✅ | `EUR` or `USD` -- office local currency |
| `supplier` | string | ✅ | Supplier name |
| `unit_cost` | float | ❌ | Cost per unit in local currency |
| `order_id` | integer | ✅ | The inbound order database primary key |
| `total_cost` | float | ❌ | Computed: `unit_cost * quantity` |
| `sku` | string | ❌ | Product SKU for cross-reference |

---

### 6.2 `outbound_order_created` (MANDATORY — BRIEFING-required)

| Attribute | Value |
|-----------|-------|
| **Classification** | **📌 MANDATORY** |
| **Fires when** | A kit or certificate is delivered to a client, candidate, consultant, or support agent (`POST /inventory/orders/outbound` succeeds and returns 201). |
| **Golden sentence** | *We capture `outbound_order_created` because we need to know which programmes consume the most material, and at what rate, which allows us to anticipate restocking needs before a large enrolment wave (Elena).* |
| **Decision** | Anticipate restocking needs before a large enrolment wave (Elena). |
| **Source** | `backend-api` |
| **Severity** | `info` |
| **Processing** | Stream |

**Properties:**

| Field | Type | Req | Description |
|-------|------|-----|-------------|
| `office` | string | ✅ | `valencia` or `miami` |
| `product_id` | integer | ✅ | Asset/Product DB primary key |
| `product_category` | string | ✅ | `training_kit`, `certification`, or `onboarding_equipment` |
| `programme_id` | string | ✅ | Programme identifier |
| `quantity` | integer | ✅ | Number of units delivered |
| `currency` | string | ✅ | `EUR` or `USD` |
| `order_id` | integer | ✅ | The outbound order primary key |
| `exit_type` | string | ✅ | `allocation` (to a person) or `consumption` (used/destroyed) |
| `assigned_to` | string | ❌ | Person identifier (role or department code only -- never full name) |
| `stock_after` | integer | ❌ | Remaining stock for this product after this outbound |
| `exit_type_allocation_person_role` | string | ❌ | If exit_type=allocation, the role of the assignee (e.g. `consultant`, `support_agent`, `candidate`) |

> ⚠️ **PII SAFEGUARD:** `assigned_to` must never be a personal name. Use a role, team, or an anonymous identifier.

---

### 6.3 `stock_threshold_triggered` (MANDATORY — BRIEFING-required)

| Attribute | Value |
|-----------|-------|
| **Classification** | **📌 MANDATORY** |
| **Fires when** | The stock of a material item falls below the configured minimum threshold. This is computed after any outbound order or checked periodically by a scheduled job. |
| **Golden sentence** | *We capture `stock_threshold_triggered` because we need to know how often a programme runs out of available material, which allows us to adjust the minimum threshold or speed up reprinting/reproduction of that material.* |
| **Decision** | Adjust the minimum threshold or speed up reprinting/reproduction of that material. |
| **Source** | `backend-api` or `scheduler` |
| **Severity** | `warning` |
| **Processing** | Stream |

**Properties:**

| Field | Type | Req | Description |
|-------|------|-----|-------------|
| `office` | string | ✅ | `valencia` or `miami` |
| `product_id` | integer | ✅ | Asset/Product DB primary key |
| `product_category` | string | ✅ | Category of the product |
| `programme_id` | string | ✅ | Programme identifier |
| `quantity` | integer | ✅ | Current stock level (below threshold) |
| `currency` | string | ✅ | `EUR` or `USD` |
| `threshold` | integer | ✅ | Configured minimum stock threshold for this product |
| `deficit` | integer | ❌ | Computed: `threshold - current_stock` (how many units below) |

---

### 6.4 `direct_stock_edit_rejected` (MANDATORY — BRIEFING-required)

| Attribute | Value |
|-----------|-------|
| **Classification** | **📌 MANDATORY** |
| **Fires when** | A user attempts to modify stock directly (outside an order) and the system rejects it. This can occur via: (1) a direct PATCH/PUT on a stock-like field, (2) an unsupported query parameter bypass attempt, (3) a direct DB connection attempt detected at the application layer, or (4) an HTTP method not allowed on the order endpoints. |
| **Golden sentence** | *We capture `direct_stock_edit_rejected` because we need to know if staff are attempting to bypass material traceability controls, which allows us to reinforce training or permissions at the office where this happens most (Patricia).* |
| **Decision** | Reinforce training or permissions at the office where this happens most (Patricia). |
| **Source** | `backend-api` |
| **Severity** | `warning` |
| **Processing** | Stream |

**Properties:**

| Field | Type | Req | Description |
|-------|------|-----|-------------|
| `office` | string | ✅ | `valencia` or `miami` -- may be `unknown` if not discernible from request |
| `product_id` | integer | ✅ | May be `null` if the request did not identify a product |
| `product_category` | string | ✅ | May be `"unknown"` |
| `programme_id` | string | ✅ | May be `"unknown"` |
| `quantity` | integer | ✅ | Quantity the user attempted to set |
| `currency` | string | ✅ | `EUR` or `USD` -- may be `unknown` |
| `endpoint` | string | ✅ | The endpoint that was illegally invoked |
| `http_method` | string | ✅ | HTTP method used in the attempt |
| `ip_address` | string | ❌ | Source IP address (for security audit, anonymised after 90 days) |
| `user_agent` | string | ❌ | Browser or client identifier |
| `attempt_detail` | string | ❌ | Human-readable description of what was attempted |

---

### 6.5 `kit_cost_variance_detected` (MANDATORY — BRIEFING-required)

| Attribute | Value |
|-----------|-------|
| **Classification** | **📌 MANDATORY** |
| **Fires when** | The unit cost of an inbound order varies more than a threshold (e.g. +/-10%) from the historical average for that material/supplier combination. |
| **Golden sentence** | *We capture `kit_cost_variance_detected` because we need to know when a material supplier raises prices abnormally, which allows us to alert Elena and Laura to renegotiate or find an alternate supplier.* |
| **Decision** | Alert Elena and Laura to renegotiate or find an alternate supplier. |
| **Source** | `backend-api` |
| **Severity** | `warning` |
| **Processing** | Stream |

**Properties:**

| Field | Type | Req | Description |
|-------|------|-----|-------------|
| `office` | string | ✅ | `valencia` or `miami` |
| `product_id` | integer | ✅ | Asset/Product DB primary key |
| `product_category` | string | ✅ | Category of the product |
| `programme_id` | string | ✅ | Programme identifier |
| `quantity` | integer | ✅ | Quantity in this order |
| `currency` | string | ✅ | `EUR` or `USD` |
| `supplier` | string | ✅ | Supplier name |
| `new_unit_cost` | float | ✅ | Unit cost in this order |
| `historical_avg_cost` | float | ✅ | Historical average unit cost for this product/supplier |
| `variance_pct` | float | ✅ | Computed: `((new_unit_cost - historical_avg_cost) / historical_avg_cost) * 100` |
| `order_id` | integer | ✅ | The inbound order that triggered the alert |
| `variance_direction` | string | ❌ | `increase` or `decrease` |

---

## 7. Phase 2 -- Technical & Security Health

> All events in this phase are **💡 IDENTIFIED OPPORTUNITIES** -- proposed by the technology team after exploring the application.

### 7.1 Authentication & Session Events

#### 7.1.1 `login_attempted`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A login request is received by `POST /auth/login`. |
| **Golden sentence** | *We capture `login_attempted` because we need to know total login volume and the ratio of successful to failed attempts over time, which allows us to detect brute-force attacks or unusual login patterns and decide when to rate-limit.* |
| **Decision** | Detect brute-force attacks, trigger rate-limiting. |
| **Source** | `backend-api` |
| **Severity** | `info` |
| **Processing** | Stream |

**Properties:** `email` (masked: `j***@example.com`), `ip_address`, `user_agent`, `source` (`backoffice`/`website`)

#### 7.1.2 `login_succeeded`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | Authentication succeeds and a JWT token is issued. |
| **Golden sentence** | *We capture `login_succeeded` because we need to track active users and session starts, which allows us to measure daily active users (DAU) and detect dormant accounts being reactivated.* |
| **Decision** | Report DAU, detect dormant account reactivation. |
| **Source** | `backend-api` |
| **Severity** | `info` |
| **Processing** | Stream |

**Properties:** `user_id`, `role`, `office_context` (if associated)

#### 7.1.3 `login_failed`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | Authentication fails (wrong password, inactive account, or unknown email). |
| **Golden sentence** | *We capture `login_failed` because we need to know how many failed login attempts happen per day and for which reason, which allows us to trigger account lockout, alert security, or inform Patricia of potential credential issues.* |
| **Decision** | Trigger account lockout, alert security, inform HR of credential issues. |
| **Source** | `backend-api` |
| **Severity** | `warning` |
| **Processing** | Stream |

**Properties:** `failure_reason` (`invalid_password` / `account_disabled` / `unknown_email`), `ip_address`, `attempt_count_for_user` (rolling counter), `email` (masked)

#### 7.1.4 `session_expired`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A request arrives with an expired JWT token. |
| **Golden sentence** | *We capture `session_expired` because we need to know how often users encounter expired sessions, which allows us to optimise the session timeout policy and improve UX by providing timely re-authentication prompts.* |
| **Decision** | Adjust `ACCESS_TOKEN_EXPIRE_MINUTES` value, implement sliding session refresh. |
| **Source** | `backend-api` |
| **Severity** | `info` |
| **Processing** | Stream |

**Properties:** `user_id` (if extractable from the expired token), `endpoint` (the resource they were trying to access), `token_age_minutes`

#### 7.1.5 `password_reset_requested`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A password reset is requested (`POST /auth/forgot-password`). |
| **Golden sentence** | *We capture `password_reset_requested` because we need to know how often users forget their passwords, which allows us to detect potential UX issues or credential attacks targeting specific accounts.* |
| **Decision** | Improve onboarding or password policies; detect targeted attacks. |
| **Source** | `backend-api` |
| **Severity** | `info` |
| **Processing** | Batch |

**Properties:** `email` (masked), `reset_token_generated` (boolean)

#### 7.1.6 `password_reset_completed`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | The reset token is validated and password is updated (`POST /auth/reset-password`). |
| **Golden sentence** | *We capture `password_reset_completed` because we need to know the password reset completion rate, which allows us to assess effectiveness of the reset flow and identify if users are abandoning the process.* |
| **Decision** | Improve the reset email content or landing page. |
| **Source** | `backend-api` |
| **Severity** | `info` |
| **Processing** | Batch |

**Properties:** `user_id`, `reset_token_age_minutes`

#### 7.1.7 `password_changed`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | An authenticated user changes their password (`POST /auth/change-password`). |
| **Golden sentence** | *We capture `password_changed` because we need to monitor password change frequency, which allows us to enforce password rotation policies and detect compromised accounts where an attacker changes the password.* |
| **Decision** | Enforce password rotation policies, detect account compromise. |
| **Source** | `backend-api` |
| **Severity** | `info` |
| **Processing** | Stream |

**Properties:** `user_id`, `changed_via` (`profile` / `admin_reset`)

### 7.2 User Management Events

#### 7.2.1 `user_registered`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A new user account is created (`POST /users` returns 201). |
| **Golden sentence** | *We capture `user_registered` because we need to track account creation volume and detect suspicious bulk registrations, which allows us to plan capacity and detect spam or malicious accounts.* |
| **Decision** | Plan capacity, detect spam accounts, monitor team growth. |
| **Source** | `backend-api` |
| **Severity** | `info` |
| **Processing** | Stream |

**Properties:** `user_id`, `role`, `profile_completed` (boolean), `registered_by` (self or admin user_id)

#### 7.2.2 `user_updated`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | User details (email, role, active status) are modified (`PUT /users/{id}`). |
| **Golden sentence** | *We capture `user_updated` because we need to audit who changes user data and how often, which allows us to detect privilege escalation attempts or unauthorised changes.* |
| **Decision** | Detect privilege escalation, audit admin actions. |
| **Source** | `backend-api` |
| **Severity** | `info` |
| **Processing** | Stream |

**Properties:** `target_user_id`, `changed_fields` (array of field names), `updated_by_user_id`

#### 7.2.3 `user_deactivated`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A user's `is_active` is set to `false` (via `PUT /users/{id}`). |
| **Golden sentence** | *We capture `user_deactivated` because we need to track account deactivations and their reasons, which allows us to detect unusual patterns (e.g. mass deactivation by a single admin).* |
| **Decision** | Investigate mass deactivations, monitor offboarding compliance. |
| **Source** | `backend-api` |
| **Severity** | `warning` |
| **Processing** | Stream |

**Properties:** `user_id`, `deactivated_by_user_id`

#### 7.2.4 `user_deleted`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A user account is permanently deleted (`DELETE /users/{id}`). |
| **Golden sentence** | *We capture `user_deleted` because we need to track account deletions for audit and compliance, which allows us to verify that deletions are legitimate and authorised.* |
| **Decision** | Audit trail for GDPR/data retention compliance. |
| **Source** | `backend-api` |
| **Severity** | `warning` |
| **Processing** | Stream |

**Properties:** `deleted_user_id`, `deleted_by_user_id`

#### 7.2.5 `profile_updated`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | Profile fields (name, phone, address) are changed (`PUT /profiles/me`). |
| **Golden sentence** | *We capture `profile_updated` because we need to know when users update their contact data, which allows us to keep CRM data fresh and trigger re-verification if needed.* |
| **Decision** | Trigger data re-verification, keep CRM synchronised. |
| **Source** | `backend-api` |
| **Severity** | `info` |
| **Processing** | Stream |

**Properties:** `user_id`, `changed_fields` (array)

### 7.3 Inventory Error & Operational Events

#### 7.3.1 `outbound_order_rejected_insufficient_stock`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | An outbound order is rejected by the system because `quantity > available_stock` (the 400 error in `create_outbound_order`). |
| **Golden sentence** | *We capture `outbound_order_rejected_insufficient_stock` because we need to know which products are requested but unavailable, which allows us to prioritise restocking of high-demand items (Elena).* |
| **Decision** | Prioritise restocking of high-demand items. |
| **Source** | `backend-api` |
| **Severity** | `warning` |
| **Processing** | Stream |

**Properties:** `office`, `product_id`, `product_category`, `programme_id`, `requested_quantity`, `available_stock`, `deficit` (`requested - available`)

#### 7.3.2 `product_created`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A new product (Asset) is added via `POST /inventory/products`. |
| **Golden sentence** | *We capture `product_created` because we need to track how the product catalogue grows over time and which categories expand, which allows us to understand if new programmes are being supported.* |
| **Decision** | Understand programme expansion, monitor catalogue growth. |
| **Source** | `backend-api` |
| **Severity** | `info` |
| **Processing** | Stream |

**Properties:** `office`, `product_id`, `product_category`, `programme_id`, `sku`

#### 7.3.3 `product_creation_failed`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | Product creation fails due to integrity error (e.g. duplicate SKU triggers `IntegrityError` -> 409 Conflict). |
| **Golden sentence** | *We capture `product_creation_failed` because we need to know when data integrity errors block catalogue operations, which allows us to investigate race conditions or UI issues.* |
| **Decision** | Investigate race conditions, improve duplicate detection UX. |
| **Source** | `backend-api` |
| **Severity** | `warning` |
| **Processing** | Stream |

**Properties:** `sku` (attempted), `error_type` (`duplicate_sku` / `validation_error`)

#### 7.3.4 `stock_level_snapshot`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A scheduled job captures the current stock level of every product (e.g. daily at 00:00 UTC). |
| **Golden sentence** | *We capture `stock_level_snapshot` because we need a daily baseline of stock to compute trends, detect anomalies, and feed longer-term dashboards, which allows us to programme production cycles based on actual consumption patterns.* |
| **Decision** | Feed dashboards and long-term trend analysis for Elena. |
| **Source** | `scheduler` |
| **Severity** | `info` |
| **Processing** | Batch |

**Properties:** Array of `{product_id, product_category, programme_id, office, stock_level}`

#### 7.3.5 `order_history_viewed`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A user views the full order history (`GET /inventory/orders`). |
| **Golden sentence** | *We capture `order_history_viewed` because we need to know how often operators check the full movement history, which allows us to determine if a dedicated orders dashboard is needed.* |
| **Decision** | Decide whether to build a dedicated orders dashboard. |
| **Source** | `backend-api` |
| **Severity** | `info` |
| **Processing** | Batch |

**Properties:** `user_id`, `result_count` (number of orders returned)

### 7.4 Supplier & Integration Events

#### 7.4.1 `supplier_api_call_failed`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A call to an external supplier API fails or times out. |
| **Golden sentence** | *We capture `supplier_api_call_failed` because we need to know if external supplier integrations are unreliable, which allows us to alert the operations team and switch to manual fallback processes.* |
| **Decision** | Alert operations, activate fallback procedure. |
| **Source** | `backend-api` |
| **Severity** | `error` |
| **Processing** | Stream |

**Properties:** `supplier_id`, `endpoint`, `http_status` (or `timeout`), `error_message` (sanitised -- no internal stack traces), `duration_ms`

#### 7.4.2 `supplier_api_latency_high`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | An external supplier API call takes longer than a threshold (e.g. 5000 ms). |
| **Golden sentence** | *We capture `supplier_api_latency_high` because we need to monitor supplier API performance degradation, which allows us to proactively alert before the timeout threshold is reached.* |
| **Decision** | Proactive alerting before total failure. |
| **Source** | `backend-api` |
| **Severity** | `warning` |
| **Processing** | Stream |

**Properties:** `supplier_id`, `endpoint`, `duration_ms`, `threshold_ms`

### 7.5 Incident Analysis Events

#### 7.5.1 `incident_analysis_started`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A CSV file is uploaded for incident analysis (`POST /api/incidents/analyze`). |
| **Golden sentence** | *We capture `incident_analysis_started` because we need to know how often the incident analysis tool is used, which allows us to assess feature adoption and plan improvements.* |
| **Decision** | Assess feature adoption, prioritise improvements. |
| **Source** | `backend-api` |
| **Severity** | `info` |
| **Processing** | Stream |

**Properties:** `file_size_bytes`, `user_id`

#### 7.5.2 `incident_analysis_completed`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | The incident analysis finishes successfully. |
| **Golden sentence** | *We capture `incident_analysis_completed` because we need to know analysis throughput and typical payload size, which allows us to optimise processing and plan capacity.* |
| **Decision** | Optimise processing pipeline, plan infrastructure capacity. |
| **Source** | `backend-api` |
| **Severity** | `info` |
| **Processing** | Stream |

**Properties:** `duration_ms`, `incidents_found`, `file_size_bytes`

#### 7.5.3 `incident_analysis_failed`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | Incident analysis fails (validation, format, or server error). |
| **Golden sentence** | *We capture `incident_analysis_failed` because we need to monitor analysis error rates and types, which allows us to improve error handling, user feedback, or file format validation.* |
| **Decision** | Improve error handling and user feedback. |
| **Source** | `backend-api` |
| **Severity** | `error` |
| **Processing** | Stream |

**Properties:** `error_type` (`invalid_format` / `parse_error` / `server_error` / `auth_error`), `file_size_bytes`

### 7.6 API Performance & Error Events

#### 7.6.1 `api_error_response`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | Any API endpoint returns an HTTP 4xx or 5xx response. Each status code is tracked individually. |
| **Golden sentence** | *We capture `api_error_response` because we need a real-time view of API error rates by endpoint and status code, which allows us to prioritise bug fixes and trigger alerts for 5xx spikes.* |
| **Decision** | Prioritise bug fixes, trigger alerts for error spikes. |
| **Source** | `backend-api` |
| **Severity** | `error` (for 5xx), `warning` (for 4xx) |
| **Processing** | Stream |

**Properties:** `endpoint`, `method`, `status_code`, `error_detail` (sanitised -- no PII or stack traces), `user_id`

#### 7.6.2 `database_integrity_error`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A database integrity error occurs (e.g. duplicate SKU, FK violation). |
| **Golden sentence** | *We capture `database_integrity_error` because we need to know when data integrity is at risk, which allows us to investigate race conditions or UI bugs that cause constraint violations.* |
| **Decision** | Investigate race conditions, fix UI issues. |
| **Source** | `backend-api` |
| **Severity** | `error` |
| **Processing** | Stream |

**Properties:** `endpoint`, `table`, `constraint_name` (if available), `error_detail` (sanitised)

#### 7.6.3 `api_latency_high`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | An API endpoint responds in more than a threshold (e.g. 2000 ms for inventory, 500 ms for auth). |
| **Golden sentence** | *We capture `api_latency_high` because we need to know if the system is degrading under load, which allows us to investigate bottlenecks, scale resources, or optimise queries before users are affected.* |
| **Decision** | Investigate bottlenecks, scale resources, optimise queries. |
| **Source** | `backend-api` |
| **Severity** | `warning` |
| **Processing** | Stream |

**Properties:** `endpoint`, `method`, `duration_ms`, `status_code`, `user_id`, `threshold_ms`

#### 7.6.4 `cache_miss_rate_high`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | The aggregate cache miss rate for inventory endpoints exceeds a threshold (e.g. >30% over 5 minutes). |
| **Golden sentence** | *We capture `cache_miss_rate_high` because we need to know if our caching strategy is ineffective under load, which allows us to adjust TTLs or pre-warm the cache for high-traffic items.* |
| **Decision** | Adjust TTLs, pre-warm cache for popular items. |
| **Source** | `backend-api` |
| **Severity** | `warning` |
| **Processing** | Batch |

**Properties:** `endpoint`, `miss_rate_pct`, `observation_window_seconds`

---

## 8. Phase 3 -- Business Intelligence & User Behaviour

> All events in this phase are **💡 IDENTIFIED OPPORTUNITIES** -- proposed by the technology team after exploring the application.

### 8.1 Backoffice Navigation & UX Events

#### 8.1.1 `backoffice_page_viewed`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A user navigates to a section of the backoffice UI (products, orders, users, incidents, profile). |
| **Golden sentence** | *We capture `backoffice_page_viewed` because we need to know which sections operators visit most and in what order, which allows us to optimise UX for the most-used sections and deprioritise unused ones.* |
| **Decision** | Optimise UI layout, reorganise navigation menus. |
| **Source** | `backoffice-ui` (frontend SDK) |
| **Severity** | `info` |
| **Processing** | Batch |

**Properties:** `page` (e.g. `inventory/products`, `inventory/orders`, `users`, `incidents`, `profile`), `user_id`, `role`, `session_duration_seconds`, `referrer_page`

#### 8.1.2 `flow_abandoned`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A multi-step flow (creating inbound order, creating outbound order, registering a user) is started but not completed within a time window. Detected by frontend timer -- no completion event received within expected duration. |
| **Golden sentence** | *We capture `flow_abandoned` because we need to know if there are flows that get abandoned halfway through, which allows us to simplify or redesign confusing UI flows and reduce operator frustration.* |
| **Decision** | Simplify or redesign confusing UI flows; add inline help. |
| **Source** | `backoffice-ui` |
| **Severity** | `info` |
| **Processing** | Batch |

**Properties:** `flow_name` (e.g. `create_inbound_order`, `create_outbound_order`, `register_user`), `step_reached` (index or name of last completed step), `user_id`, `time_spent_seconds`

#### 8.1.3 `search_performed`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A user performs a search or filter operation in the backoffice (e.g. filtering products by category, searching orders by supplier). |
| **Golden sentence** | *We capture `search_performed` because we need to know what operators search for most often, which allows us to add direct navigation links for frequently searched items and reduce friction.* |
| **Decision** | Add direct navigation links; improve search indexing. |
| **Source** | `backoffice-ui` |
| **Severity** | `info` |
| **Processing** | Batch |

**Properties:** `search_type` (e.g. `product`, `order`, `user`), `filter_dimensions` (array of field names, e.g. `["category", "office"]`), `has_results` (boolean), `user_id`

#### 8.1.4 `report_exported`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A user downloads or exports data (e.g. incident analysis CSV, order history export). |
| **Golden sentence** | *We capture `report_exported` because we need to know which data users export most frequently, which allows us to build dedicated dashboards for the most-exported views and reduce manual work.* |
| **Decision** | Build dedicated dashboards for high-export data. |
| **Source** | `backend-api` or `backoffice-ui` |
| **Severity** | `info` |
| **Processing** | Batch |

**Properties:** `export_type` (e.g. `incident_analysis`, `order_history`), `user_id`, `role`

### 8.2 Inventory Business Intelligence Events

#### 8.2.1 `order_volume_daily`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A daily scheduled job (00:15 UTC) computes inbound and outbound order counts for the previous day. |
| **Golden sentence** | *We capture `order_volume_daily` because we need to track daily inbound and outbound order counts by office and programme, which allows us to identify trends, seasonality, and plan staffing.* |
| **Decision** | Identify trends, plan staffing, detect anomalies. |
| **Source** | `scheduler` |
| **Severity** | `info` |
| **Processing** | Batch |

**Properties:** `date` (YYYY-MM-DD), `office`, `inbound_count`, `outbound_count`, `programme_breakdown` (object mapping programme_id to `{inbound, outbound}` counts)

#### 8.2.2 `monthly_top_consumed_products`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | An end-of-month job computes the top-N most-consumed products by office. |
| **Golden sentence** | *We capture `monthly_top_consumed_products` because we need to know which specific items are consumed most each month, which allows us to adjust production schedules and negotiate bulk pricing with suppliers.* |
| **Decision** | Adjust production, negotiate bulk pricing. |
| **Source** | `scheduler` |
| **Severity** | `info` |
| **Processing** | Batch |

**Properties:** `office`, `month` (YYYY-MM), `top_products` (array of `{product_id, product_name, total_quantity, programme_id}`)

#### 8.2.3 `programme_material_coverage_weekly`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A weekly snapshot calculates how many distinct products are available per programme. |
| **Golden sentence** | *We capture `programme_material_coverage_weekly` because we need to know if any programme is under-supplied in terms of material variety, which allows Elena to allocate production budget to under-covered programmes.* |
| **Decision** | Elena allocates production budget to under-covered programmes. |
| **Source** | `scheduler` |
| **Severity** | `info` |
| **Processing** | Batch |

**Properties:** `programme_id`, `products_count`, `categories_covered` (array), `coverage_ratio` (optional)

#### 8.2.4 `stock_turnover_monthly`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A monthly calculation of stock turnover rate (total outbound / average stock) per product per office. |
| **Golden sentence** | *We capture `stock_turnover_monthly` because we need to identify slow-moving and fast-moving items, which allows us to reduce production of slow movers and increase capacity for fast movers.* |
| **Decision** | Reduce production of slow movers; increase for fast movers. |
| **Source** | `scheduler` |
| **Severity** | `info` |
| **Processing** | Batch |

**Properties:** `product_id`, `turnover_rate` (float), `period_months`, `office`, `classification` (`slow` / `normal` / `fast`)

### 8.3 Cross-Office Comparison Events

#### 8.3.1 `office_comparison_weekly`

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A weekly job computes Valencia vs Miami comparison metrics: order volume, stock levels, top products. |
| **Golden sentence** | *We capture `office_comparison_weekly` because we need to compare operational patterns between Valencia and Miami, which allows Laura to identify if one office is underperforming or has different material needs.* |
| **Decision** | Balance inventory investment between offices (Laura). |
| **Source** | `scheduler` |
| **Severity** | `info` |
| **Processing** | Batch |

**Properties:** `week_start` (YYYY-MM-DD), `valencia_metrics` (object with counts), `miami_metrics` (object with counts), `percentage_difference` on key metrics

---

## 9. Phase 4 -- Future & Cross-System

> All events in this phase are **💡 IDENTIFIED OPPORTUNITIES** -- reserved for future integration phases.

#### 9.0.1 `enrolment_synced_from_crm` *(future)*

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | The system receives enrolment data from an external CRM or training platform (future integration). |
| **Golden sentence** | *We capture `enrolment_synced_from_crm` because we need to correlate enrolments with material consumption, which allows us to predict material demand based on upcoming enrolment waves (Elena).* |
| **Decision** | Predict material demand based on upcoming enrolment waves. |
| **Source** | `scheduler` or webhook receiver |
| **Severity** | `info` |
| **Processing** | Batch |

**Properties:** `programme_id`, `enrolled_count`, `start_date`, `duration_weeks`, `source_system`, `office`

#### 9.0.2 `direct_database_access_detected` *(future)*

| Attribute | Value |
|-----------|-------|
| **Classification** | **💡 IDENTIFIED OPPORTUNITY** |
| **Fires when** | A connection to the database is made from an unexpected host or with unexpected credentials (requires database-level audit logging, future implementation). |
| **Golden sentence** | *We capture `direct_database_access_detected` because we need to know if anyone is bypassing the API and accessing the database directly, which allows us to revoke access and maintain stock traceability.* |
| **Decision** | Revoke direct database credentials, enforce API-only policy. |
| **Source** | database audit log |
| **Severity** | `critical` |
| **Processing** | Stream |

**Properties:** `source_ip`, `database_user`, `connection_time`, `database_name`

---

## 10. Delivery Strategy — Stream vs. Batch Classification

This section classifies every event in the catalogue by delivery mode and provides the **business justification** for the choice. The decision is driven entirely by the urgency of the decision the event feeds — not by technical convenience.

> **Rule of thumb:** If a human or automated process needs to act on this event within minutes of it occurring, it is **stream**. If the event is only valuable when aggregated over time (hourly, daily, weekly reports), it is **batch**.

### 10.1 Stream Events (Real-Time Delivery)

These events are delivered within seconds of occurrence via a message queue / event bus (e.g. RabbitMQ, Kafka, or Redis Streams). The consumer processes them immediately — triggering alerts, updating dashboards, or initiating automated workflows.

| # | Event | Justification |
|---|-------|---------------|
| 1 | `inbound_order_created` | **Stream** — The operations team needs to know stock just arrived so they can fulfil pending allocations. If a high-value order was placed (e.g. 200 onboarding kits for a new cohort), a delay of hours could mean 20 people start without equipment. |
| 2 | `outbound_order_created` | **Stream** — Stock is deducted immediately; if this deduction pushes inventory below the reorder point, procurement needs to act within the same shift. Waiting until end-of-day means lost purchasing hours. |
| 3 | `stock_threshold_triggered` | **Stream** — This is an alert by design. The operations manager needs to reorder before stock hits zero, which could block client deliveries. A batch delay of even 1 hour risks material shortage. |
| 4 | `direct_stock_edit_rejected` | **Stream** — Security-critical. A user attempting to bypass the business rule may indicate a misconfigured role, a compromised account, or a well-intentioned admin who needs a correction. Must alert within minutes. |
| 5 | `kit_cost_variance_detected` | **Stream** — Procurement needs to react to cost spikes within the same purchasing cycle. A 10%+ increase detected Monday morning can be negotiated with the supplier the same day. |
| 6 | `outbound_order_rejected_insufficient_stock` | **Stream** — The user sees this error in real time. Capturing it in stream allows the system to correlate: *"Product X was rejected 5 times in 10 minutes"* → auto-trigger procurement alert. |
| 7 | `login_failed` | **Stream** — Account take-over or brute-force attacks must be detected in real time. A burst of 20 failed logins in 30 seconds triggers IP rate-limiting or account lockout within the same minute. |
| 8 | `login_succeeded` | **Stream** — Used for session tracking and concurrent-session detection. A user logging in from two disparate IPs in under 5 seconds should trigger an alert. |
| 9 | `session_expired` | **Stream** — High frequency of expired sessions on the same resource may indicate a misconfigured token lifetime or a crawl bot hitting expired endpoints. Needs near-real-time observability. |
| 10 | `user_registered` | **Stream** — An admin creating a user is an audit-significant action. If an unauthorised user is created (e.g. someone registering with a leaked admin token), it must be visible within minutes. |
| 11 | `api_error_response` | **Stream** — A 5xx spike means the system is degrading. The on-call engineer must be paged within 2 minutes — not informed at the next daily standup. |
| 12 | `api_latency_high` | **Stream** — Slow endpoints degrade user experience and cascade to database connection pool exhaustion. Must trigger alerts as soon as the threshold is crossed. |
| 13 | `supplier_api_call_failed` | **Stream** — A failed external supplier call can block inbound orders. If the printer API is down and orders are queuing, procurement needs to know in minutes to switch suppliers or escalate. |

### 10.2 Batch Events (Periodic / Scheduled Processing)

These events are buffered in the application and processed by a scheduled job (cron, Airflow DAG, or APScheduler) every N minutes/hours/days. No individual event justifies an immediate reaction.

| # | Event | Schedule | Justification |
|---|-------|----------|---------------|
| 14 | `backoffice_page_viewed` | Every 15 minutes (aggregated) | Used for UX analytics and heatmaps. No single page view is urgent; the pattern of visited sections over hours/days tells us which features operators need most and which flows might be confusing. |
| 15 | `flow_abandoned` | Every 30 minutes | Abandonment metrics are valuable when aggregated: *"40% of users abandon outbound order creation at step 2"* triggers a UX review. No need to know about a single abandonment instantly. |
| 16 | `stock_level_snapshot` | Hourly | A point-in-time stock record for trend analysis. Individual snapshots have no alert value; the hourly trend helps answer *"When did we run out of training kits this quarter?"* |
| 17 | `order_volume_daily` | Daily at 23:59 UTC | Aggregates inbound/outbound counts per office/product/programme. Used by finance for cost allocation and by operations for capacity planning. Never actionable per-event. |
| 18 | `monthly_top_consumed_products` | Monthly on 1st | Identifies which products have the highest outbound volume per programme. Informs procurement budgeting. A monthly cadence matches the procurement cycle. |
| 19 | `programme_material_coverage_weekly` | Weekly on Monday | Answers: *"Do we have enough onboarding kits to cover next week's cohort?"* The answer needs to be ready for Monday morning standup, not computed in real time after every order. |
| 20 | `stock_turnover_monthly` | Monthly on 1st | Inventory efficiency indicator (cost of goods consumed / average stock value). Finance reviews this monthly — real-time computation is unnecessary overhead. |
| 21 | `office_comparison_weekly` | Weekly on Monday | Compares Valencia vs. Miami on stock levels, cost per kit, and consumption rates. Management reviews this weekly — no per-event urgency. |
| 22 | `cache_miss_rate_high` | Every 5 minutes | Cache efficiency is an operational metric that guides infrastructure tuning. A high miss rate over 5 minutes is informative; a single millisecond miss is noise. |
| 23 | `order_history_viewed` | Every 15 minutes | UX analytics — which pages are most accessed. No single view is urgent; aggregated patterns inform UI/UX priorities. |

### 10.3 Events Deferred to Phase 4 (Future / Exploration)

These events are documented in the catalogue but will not be implemented in the initial rollout. They are candidates for future development after the core pipeline is stable.

| # | Event | Expected Mode | Why Deferred |
|---|-------|---------------|-------------|
| 24 | `direct_database_access_detected` (future) | Batch (daily audit) | Requires external DLP tooling or database audit logs. Integration complexity is high and there is no immediate incident. |
| 25 | `enrolment_synced_from_crm` (future) | Stream | Requires CRM integration contract. The data model (programme enrolment) is not yet finalised with the sales team. |
| 26 | `search_performed` (future) | Batch (hourly) | Backoffice search functionality is not yet implemented. Telemetry is designed but activation waits for the feature. |
| 27 | `report_exported` (future) | Batch (daily) | Reporting module is not yet built. Event schema is ready; implementation is gated on the feature. |

---

## 11. Throttle / Debounce Strategy

Certain events in the catalogue can fire at high frequency under normal or pathological conditions. Without throttling, these would overwhelm the pipeline and generate noise that masks real signals.

### 11.1 Events Requiring Throttling

| Event | Expected Max Frequency | Strategy | Rationale |
|-------|----------------------|----------|-----------|
| `api_latency_high` | Up to 1 per request per slow endpoint | **Debounce (60s window)** — If the same endpoint-method pair fires multiple times within 60 seconds, emit only the first and the highest-duration event. | A 10-second degradation in an endpoint generates hundreds of events if every request is recorded. One alert per minute per endpoint is sufficient to page the on-call engineer. |
| `api_error_response` | Up to 1 per request per error | **Debounce (30s window + rate aggregation)** — Emit immediately for 5xx errors; for 4xx errors, aggregate count per endpoint-method pair and emit every 30 seconds. | A single 500 error justifies an immediate alert. But 20 simultaneous 404s from a scanning bot should not generate 20 alerts — one aggregate event every 30 seconds is enough. |
| `login_failed` | Up to 1 per attempt | **Rate-limit counter (application-level)** — Emit individual events up to 5 per minute per source IP; after that, aggregate into a `login_failed_burst` event with total count. | A brute-force attack generates hundreds of failed logins per minute. Recording each one individually is valuable for forensics (timestamps per attempt) but the pipeline must not collapse. The burst event protects the pipeline while preserving forensic detail via counters. |
| `backoffice_page_viewed` | Up to 1 per page navigation | **Buffer + flush every 15 minutes** — Events collected client-side are buffered in localStorage and sent in a single batch POST every 15 minutes. | Each page view is individually uninteresting. Batching reduces HTTP overhead and allows the client to continue working offline. |
| `stock_threshold_triggered` | Up to 1 per outbound order per product | **No throttle needed (natural ceiling)** — Only fires when an outbound order drops stock below threshold. Given typical order volumes, this fires at most tens of times per day. | A threshold trigger is always important; never suppress it. |

### 11.2 Debounce Implementation Rules

1. **First-event- wins**: For debounced events, the first occurrence within the window is emitted immediately; subsequent occurrences within the window are suppressed but their data (max duration, count) may update a transient in-memory accumulator.
2. **Flush on window boundary**: When the window expires, the accumulator is flushed — either as a new aggregated event or by updating the original event's metadata.
3. **In-memory state**: The debounce state lives in a bounded LRU cache (keyed by endpoint+method for API events, by IP for login events). The cache has a maximum capacity of 10,000 entries and auto-evicts stale entries after 10 minutes of inactivity.
4. **Alert override**: Events with `severity: critical` bypass the debounce entirely and are emitted immediately.

---

## 12. Risks and Exclusions

### 12.1 Events Considered and Discarded

The following event types were evaluated during the catalogue design and explicitly excluded. Each exclusion is documented with its rationale.

| Discarded Event | Reason for Exclusion |
|----------------|----------------------|
| `stock_snapshot_full` (every product, every office) | While technically useful, the volume is prohibitive (500+ products × 2 offices = 1,000 snapshot rows per scheduled run). Instead, `stock_level_snapshot` is limited to products that changed since the last snapshot — incremental snapshot only. Full inventory state can be queried on demand from the Supabase database. |
| `mouse_movement_recorded` / `click_heatmap_raw` | These are high-volume, low-value at the event level. Raw mouse data generates megabytes per user per session with no actionable decision attached. If UX heatmaps are needed later, they should be implemented as a separate (opt-in) frontend analytics tool (e.g. PostHog or Hotjar), not inside the telemetry pipeline. |
| `form_field_focus_lost` / `form_field_blur` | Each field interaction generates dozens of events per form. The golden sentence cannot be completed: *"We capture `form_field_blur` because we need to know [which field the user left], which allows us to make the decision [???]."* Field-level data does not inform decisions. Instead, `flow_abandoned` captures the overall flow abandonment at page granularity. |
| `api_request_received` (every request, regardless of status) | The volume (potentially 10,000+ requests/day) would dominate the telemetry stream with little signal. Only errors (`api_error_response`) and slow responses (`api_latency_high`) are captured. If request volume metrics are needed, they can be derived from access logs or an APM tool (e.g. Datadog APM or OpenTelemetry tracing). |
| `export_downloaded` | Backoffice export functionality is expected but not yet built. This event will be added when the feature ships. For now, it is catalogued as a future opportunity. |
| `password_reset_requested` / `password_reset_completed` | These are audit-relevant but low-business-value. Password resets are infrequent, and the decision (e.g. *"is our reset flow broken?"*) can be inferred from login failure patterns. These events are excluded to reduce noise; if a specific password-reset incident occurs, the auth service logs are available for forensic review. |
| `database_query_time_high` | Database query latency is better captured by the database's own slow-query log (Supabase/PostgreSQL `auto_explain` and `pg_stat_statements`). Duplicating this in the telemetry pipeline would couple the telemetry schema to the database schema. The `api_latency_high` event already captures end-to-end response time, which includes database time. |

### 12.2 Data Not Captured for Privacy Reasons

| Data | Why Not Captured | Regulatory Context |
|------|-----------------|-------------------|
| Full candidate/consultant names in outbound orders | Nexova's PII policy prohibits storing personal names in telemetry. `assigned_to` uses role or batch codes only. | GDPR Art. 5(1)(c) — data minimisation. Nexova does not need a named-person inventory trail in telemetry; the ERP order records (not telemetry) serve that purpose. |
| Full email addresses in login events | Emails are masked to `j***@domain` before storage. The full email is never written to the telemetry stream. | GDPR Art. 5(1)(c) — data minimisation. The system only needs to detect patterns (e.g. "unknown_email" failure count), not identify the specific email. |
| Client/customer names or identifiers | Nexova's inventory is for internal material only. No client data flows through the inventory system. If a future CRM integration is added, client PII must be stripped at the integration boundary. | GDPR Art. 5(1)(c) and Nexova client contracts. Client names must never appear in Nexova's internal telemetry. |
| Passwords, password hashes, or tokens | Telemetry events must never contain authentication secrets. `login_failed` captures `failure_reason: 'invalid_password'` but never the attempted password itself. | GDPR Art. 5(1)(f) — integrity and confidentiality. Leaked credentials in telemetry would be a critical security incident. |
| Full IP addresses beyond 90 days | After 90 days, IP addresses in cold storage must have the last octet zeroed (IPv4) or /64 truncated (IPv6). Only the network prefix remains. | GDPR Art. 5(1)(e) — storage limitation. The forensic need for full IPs expires after the investigation window closes. |

### 12.3 Data Not Captured for Cost / Infrastructure Reasons

| Data | Why Not Captured | Alternative Strategy |
|------|-----------------|---------------------|
| Raw access logs (every HTTP request including static assets) | Volume is 10–100× the telemetry event volume. Storing and processing raw access logs in the telemetry pipeline would multiply infrastructure cost with minimal signal gain. | Web server logs (Nginx/Apache) are retained on the server for 7 days for forensic debugging. Long-term traffic analysis is served by `api_error_response` and `api_latency_high` events, plus an optional weekly `request_volume_summary` batch job if needed. |
| Full request/response payloads | Storing request bodies would multiply storage costs, risk PII leakage, and add latency to the telemetry pipeline. The business rarely needs to replay a specific request payload months later. | `api_error_response` includes a sanitised `error_detail` (max 500 chars) and the `endpoint` path. For detailed debugging, the application logs (separate from telemetry) contain full payloads with 30-day retention. |
| Real-time user session replay | Tools like FullStory or session replay generate gigabytes per user per day. Nexova's telemetry pipeline is not designed for this scale, and the business hypothesis (*"what do users click?"*) is already answered by `backoffice_page_viewed` and `flow_abandoned`. | If session replay is needed for UX research, an opt-in, separate tool (e.g. PostHog session recording) should be used. The telemetry pipeline is for structured events, not raw UI recordings. |
| Client-side JavaScript errors with full stack traces | Stack traces can include file paths, internal URLs, and occasionally source code snippets — a data leakage risk. The volume is also high: a single uncaught error can fire dozens of times per second. | The plan captures `api_error_response` (server-side errors). Client-side JS errors that reach the API (e.g. an unparseable JSON body) are already captured there. If client-only errors need monitoring, a dedicated frontend error tracker (e.g. Sentry) is a better fit. |

### 12.4 Operational Risks of the Telemetry Pipeline

| Risk | Impact | Mitigation |
|------|--------|------------|
| **Telemetry pipeline becomes single point of failure** | If the event bus or telemetry service is down, application writes (inbound/outbound orders) might be blocked if telemetry is synchronous. | All telemetry emission MUST be **async fire-and-forget** (a background thread/queue). If the telemetry pipeline is unavailable, the application continues working. Telemetry events are dropped (or logged to disk) — never block the user request. |
| **Schema drift** | Producers are updated independently and may emit events that don't match the schema. The pipeline silently drops or misroutes them. | Every event is validated against its schema at the ingestion boundary. Events that fail validation are routed to a dead-letter queue with a full error report. A weekly CI job re-validates all schemas against the canonical `event-schemas.json`. |
| **PII accidentally included in properties** | A developer adds a new field to an event without realising it contains personal data. | Every pull request that modifies `event-schemas.json` or any telemetry emission code MUST be reviewed by at least one other engineer. A pre-commit hook checks that PII-flagged fields (containing 'email', 'name', 'ip', 'phone', 'address') are explicitly documented as sensitive in the schema. |
| **Event volume grows beyond pipeline capacity** | A new feature introduces a high-frequency event that was not accounted for, overwhelming the event bus or storage. | Each event type defines an expected maximum frequency (see Section 11.1). A monitoring alert fires if any event type exceeds its projected volume by 5× in any 5-minute window. The team then reviews whether the event needs throttling or capacity scaling. |
| **Batch pipeline data staleness** | The nightly batch job fails silently, and dashboards show yesterday's data without warning. | Each batch job writes a health-check event (`batch_job_completed` with status and row count). If a job does not complete within its scheduled window + 30 minutes, a PagerDuty alert is triggered. |

---

## 13. Data Governance & Privacy

### 13.1 Personally Identifiable Information (PII) Rules

1. **Never** include candidate, client, or consultant names in event `properties`. Use programme or kit identifiers only.
2. **Email addresses** in events: must be masked (e.g. `j***@example.com`) in stream-accessible stores. Full email may be retained in cold storage with restricted access.
3. **IP addresses**: may be collected for security events (`login_failed`, `direct_stock_edit_rejected`) but MUST be anonymised after 90 days.
4. **User IDs** are internal hex identifiers (8 chars). They are not public PII but are considered sensitive.
5. **Assigned-to fields** in outbound orders must never contain full names -- use role descriptors or anonymous identifiers.

### 13.2 Schema Versioning

- The event envelope uses semantic versioning (`major.minor.patch`).
- Breaking changes (removing required fields, changing field types) increment `major`.
- Non-breaking additions (new optional fields, new event types) increment `minor`.
- Documentation-only changes increment `patch`.
- **All producers MUST declare which `schemaVersion` they support.**
- **The ingestion pipeline MUST reject events with unknown `schemaVersion`** and route them to a dead-letter queue for inspection.

### 13.3 Data Retention

| Event Category | Hot Storage (queryable) | Warm Storage | Cold Storage (archive) |
|----------------|-------------------------|--------------|------------------------|
| Business metrics (Phase 1) | 90 days | 1 year | 7 years |
| Technical health (Phase 2) | 30 days | 6 months | 1 year |
| Security events (Phase 2) | 90 days | 1 year | 3 years |
| User behaviour (Phase 3) | 30 days | 6 months | None (aggregate only) |

### 13.4 Access Control

| Role | Access |
|------|--------|
| **Operations team** | Read access to Phase 1 and Phase 2 events (last 90 days) |
| **Elena (L&D)** | Read access to inventory and programme-related events (aggregated) |
| **Laura (executive)** | Read access to aggregated business metrics only |
| **Tech team** | Full read access to all raw events |
| **Auditors** | Read access to security events and user mutation events (with access log) |

---

## 14. Appendix: Complete Event Properties Matrix

### Inventory Events

| Event Type | office | product_id | product_category | programme_id | quantity | currency | Additional Required Props |
|------------|--------|------------|------------------|--------------|----------|----------|---------------------------|
| `inbound_order_created` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | `supplier`, `order_id` |
| `outbound_order_created` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | `order_id`, `exit_type` |
| `stock_threshold_triggered` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | `threshold` |
| `direct_stock_edit_rejected` | ✅* | ✅* | ✅* | ✅* | ✅ | ✅* | `endpoint`, `http_method` |
| `kit_cost_variance_detected` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | `supplier`, `new_unit_cost`, `historical_avg_cost`, `variance_pct`, `order_id` |
| `outbound_order_rejected_insufficient_stock` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | `requested_quantity`, `available_stock` |
| `product_created` | ✅ | ✅ | ✅ | ✅ | -- | -- | `sku` |
| `product_creation_failed` | -- | -- | -- | -- | -- | -- | `sku`, `error_type` |

> ✅* = May be `null` or `"unknown"` if the request did not carry the information.

### Security & Authentication Events

| Event Type | Key Properties |
|------------|----------------|
| `login_attempted` | `email` (masked), `ip_address`, `user_agent`, `source` |
| `login_succeeded` | `user_id`, `role` |
| `login_failed` | `failure_reason`, `ip_address`, `attempt_count_for_user`, `email` (masked) |
| `session_expired` | `user_id`, `endpoint`, `token_age_minutes` |
| `password_reset_requested` | `email` (masked), `reset_token_generated` |
| `password_reset_completed` | `user_id`, `reset_token_age_minutes` |
| `password_changed` | `user_id`, `changed_via` |
| `user_registered` | `user_id`, `role`, `profile_completed`, `registered_by` |
| `user_updated` | `target_user_id`, `changed_fields`, `updated_by_user_id` |
| `user_deactivated` | `user_id`, `deactivated_by_user_id` |
| `user_deleted` | `deleted_user_id`, `deleted_by_user_id` |
| `profile_updated` | `user_id`, `changed_fields` |

### Error & Performance Events

| Event Type | Key Properties |
|------------|----------------|
| `api_error_response` | `endpoint`, `method`, `status_code`, `error_detail` (sanitised), `user_id` |
| `api_latency_high` | `endpoint`, `method`, `duration_ms`, `status_code`, `user_id`, `threshold_ms` |
| `database_integrity_error` | `endpoint`, `table`, `constraint_name`, `error_detail` (sanitised) |
| `cache_miss_rate_high` | `endpoint`, `miss_rate_pct`, `observation_window_seconds` |

### Supplier & Integration Events

| Event Type | Key Properties |
|------------|----------------|
| `supplier_api_call_failed` | `supplier_id`, `endpoint`, `http_status`, `error_message` (sanitised), `duration_ms` |
| `supplier_api_latency_high` | `supplier_id`, `endpoint`, `duration_ms`, `threshold_ms` |
| `incident_analysis_started` | `file_size_bytes`, `user_id` |
| `incident_analysis_completed` | `duration_ms`, `incidents_found`, `file_size_bytes` |
| `incident_analysis_failed` | `error_type`, `file_size_bytes` |

### UX & Business Intelligence Events

| Event Type | Key Properties |
|------------|----------------|
| `backoffice_page_viewed` | `page`, `user_id`, `role`, `session_duration_seconds`, `referrer_page` |
| `flow_abandoned` | `flow_name`, `step_reached`, `user_id`, `time_spent_seconds` |
| `search_performed` | `search_type`, `filter_dimensions`, `has_results`, `user_id` |
| `report_exported` | `export_type`, `user_id`, `role` |
| `order_history_viewed` | `user_id`, `result_count` |

### Scheduled / Batch Events

| Event Type | Key Properties |
|------------|----------------|
| `stock_level_snapshot` | Array of `{product_id, product_category, programme_id, office, stock_level}` |
| `order_volume_daily` | `date`, `office`, `inbound_count`, `outbound_count`, `programme_breakdown` |
| `monthly_top_consumed_products` | `office`, `month`, `top_products` (array) |
| `programme_material_coverage_weekly` | `programme_id`, `products_count`, `categories_covered` |
| `stock_turnover_monthly` | `product_id`, `turnover_rate`, `period_months`, `office`, `classification` |
| `office_comparison_weekly` | `week_start`, `valencia_metrics`, `miami_metrics` |

### Future Events

| Event Type | Key Properties |
|------------|----------------|
| `enrolment_synced_from_crm` (future) | `programme_id`, `enrolled_count`, `start_date`, `source_system`, `office` |
| `direct_database_access_detected` (future) | `source_ip`, `database_user`, `connection_time` |

---

## 15. Appendix: Inventory Flow Instrumentation Points

Detailed mapping of the inventory flow (referenced in Section 3) to the actual code locations in the existing codebase.

| Point | Code Location | Instrumentation Strategy |
|-------|---------------|-------------------------|
| **1. Login** | `auth_login()` in `user_api.py` (line ~301) -- calls `UserHandler.user_service.authenticate()` | Before authentication: emit `login_attempted`. After: emit `login_succeeded` or `login_failed` based on result. |
| **2. View products** | `list_products()` in `routers/inventory.py` -- `GET /inventory/products` | Already authenticated. Emit `backoffice_page_viewed` at the frontend level. |
| **3. Submit inbound order** | `create_inbound_order()` in `routers/inventory.py` -- `POST /inventory/orders/inbound` | After successful DB commit: emit `inbound_order_created`. |
| **4. Submit outbound order** | `create_outbound_order()` in `routers/inventory.py` -- `POST /inventory/orders/outbound` | After successful DB commit: emit `outbound_order_created`. |
| **5. Stock sufficiency check** | Inside `create_outbound_order()` -- `if payload.quantity > available:` returns 400 | Before the 400 response: emit `outbound_order_rejected_insufficient_stock`. |
| **6. Product existence check** | Inside `create_inbound_order()` and `create_outbound_order()` -- `select(Asset).where(...).first()` returns None -> 404 | Emit `api_error_response` with status 404. |
| **7. Post-outbound threshold** | After `create_outbound_order()` succeeds -- check if `stock_after < configured_threshold` | If true: emit `stock_threshold_triggered`. |
| **8. Post-inbound cost variance** | After `create_inbound_order()` succeeds -- compare `unit_cost` against historical average for that product+supplier | If variance > 10%: emit `kit_cost_variance_detected`. |
| **9. Direct stock modification** | Any HTTP request that targets an unrecognised inventory path, or uses an unsupported method (e.g. `PUT /inventory/stock`) | At the FastAPI exception handler or middleware level: emit `direct_stock_edit_rejected`. |
| **10. Cache invalidation** | `_invalidate_products()` in `routers/inventory.py` -- called after any write operation | Track cache invalidation rate as a derived metric from write events. |

---

## 16. Appendix: Ingestion Pipeline Design Notes

### 16.1 Instrumentation Points (Where to Inject Code)

| Component | Strategy |
|-----------|----------|
| **Backend API** | Add a `TelemetryService` class that emits events after every route handler. Use FastAPI middleware to capture request context (`userId`, `requestId`, `sessionId`). Emit via an async background task (`BackgroundTasks`) to avoid blocking the response. |
| **Database layer** | Capture integrity errors at the ORM level via SQLAlchemy event hooks or exception handlers. |
| **Scheduled jobs** | A separate cron/worker (e.g. APScheduler or Airflow DAG) emits batch events (`stock_level_snapshot`, `order_volume_daily`). These events use `sessionId: null` and `source: scheduler`. |
| **Backoffice UI** | Frontend SDK emits page views, search, and flow abandonment events. `userId` and `sessionId` from auth context. POST to a lightweight `/api/telemetry/ingest` endpoint. |
| **Supplier API** | Wrap every external HTTP call in a telemetry-aware function that captures success/failure and latency. |

### 16.2 Event-to-Code Mapping (Instrumentation Points per Source File)

This table maps every event type to the exact source file and function where it should be emitted. A developer can use this table to locate the injection point without reading the entire codebase.

| Event | Source File | Injection Point | Trigger Condition |
|-------|------------|-----------------|-------------------|
| `inbound_order_created` | `services/api/routers/inventory.py` | Inside `create_inbound_order()` after `session.add(entry)` and `session.commit()` succeed (return 201) | Successful inbound order creation |
| `outbound_order_created` | `services/api/routers/inventory.py` | Inside `create_outbound_order()` after `session.add(exit_rec)` and `session.commit()` succeed (return 201) | Successful outbound order creation |
| `stock_threshold_triggered` | `services/api/routers/inventory.py` | Inside `create_outbound_order()` — after stock computation, check if `available < threshold` | Stock drops below minimum threshold after an outbound order |
| `outbound_order_rejected_insufficient_stock` | `services/api/routers/inventory.py` | Inside `create_outbound_order()` — in the validation branch that returns 400 when `entry.quantity > available` | Outbound order rejected by stock sufficiency check |
| `direct_stock_edit_rejected` | `services/api/routers/inventory.py` | Middleware or a rejected endpoint that attempts direct stock modification (e.g. `PUT /inventory/stock/{id}`). If no such endpoint exists, add detection at the API gateway or a custom 403 handler for unauthorised stock write attempts. | HTTP 403/405 on stock write endpoints outside order flow |
| `kit_cost_variance_detected` | `services/api/routers/inventory.py` | Inside `create_inbound_order()` — after the entry is saved, compare `entry.unit_cost` vs historical average for that product/supplier | `|variance_pct| > threshold` (configurable, e.g. 10%) |
| `login_failed` | `services/api/user_api.py` | Inside `auth_login()` — in the `return JSONResponse(status_code=401, ...)` branch | Authentication attempt with invalid credentials or unknown email |
| `login_succeeded` | `services/api/user_api.py` | Inside `auth_login()` — in the `return JSONResponse(status_code=200, ...)` branch | Successful authentication |
| `session_expired` | `services/api/auth.py` | In the `get_current_user()` dependency or JWT validation — when `token_data.exp` is in the past | Request with an expired JWT token |
| `user_registered` | `services/api/user_api.py` | Inside `register_user()` after user creation succeeds (return 201) | New user account created |
| `api_error_response` | `services/api/user_api.py` and `routers/inventory.py` | FastAPI exception handler middleware — catch `HTTPException` and `RequestValidationError` before they reach the client | Any 4xx or 5xx response |
| `api_latency_high` | `services/api/user_api.py` and `routers/inventory.py` | FastAPI middleware — measure `time.perf_counter()` before and after each request; emit if `duration_ms > threshold` | Request duration exceeds configurable threshold (e.g. 2000ms) |
| `backoffice_page_viewed` | Frontend (backoffice UI) | JavaScript `onpopstate` / `pushState` interceptor or React Router `onRouteChange` handler | Every page/section navigation in the backoffice UI |
| `flow_abandoned` | Frontend (backoffice UI) | JavaScript `beforeunload` + step tracker — each step of a multi-step flow increments a counter; on `beforeunload`, emit with `step_reached` | User navigates away from a multi-step flow before completion |
| `supplier_api_call_failed` | `services/api/supplier_api.py` | Wrap every external `httpx.AsyncClient` call in try/except — emit on `httpx.HTTPError` or non-2xx response | External supplier API call fails or returns error |

### 16.3 Initial Implementation Order

| Step | What | Effort | Value |
|------|------|--------|-------|
| 1 | Phase 1 mandatory events (5 events in backend API) | Medium | Critical |
| 2 | Auth security events (login, session, password) | Low | High |
| 3 | API error & latency middleware | Low | High |
| 4 | Outbound order rejection event | Low | High |
| 5 | Supplier API telemetry | Low | Medium |
| 6 | Incident analysis telemetry | Low | Medium |
| 7 | Batch jobs (stock_level_snapshot, order_volume_daily) | Medium | Medium |
| 8 | Frontend instrumentation (page views, flow abandonment) | High | Medium |
| 9 | Business intelligence batch events (turnover, coverage) | Medium | Medium |
| 10 | Future cross-system integration | High | Low (future) |

### 16.4 Testing the Telemetry

Each event type SHOULD have a test that:
1. Triggers the corresponding action via API call.
2. Asserts that a telemetry event was emitted with the correct `event_type`.
3. Validates that all required `properties` fields are present.
4. Validates that PII rules are respected (no personal names in properties).
5. Validates that `schemaVersion` matches the current envelope version.

### 16.5 Envelope Evolution

The envelope is designed to be forward-compatible:
- **`tags` field**: Reserve the ability to add a `tags` (map) field for arbitrary key-value metadata in a future minor version.
- **Custom schemas per event_type**: Each event type may define its own JSON sub-schema for `properties`. These should be stored in a `schemas/` subfolder.
- **Dead-letter queue**: Events with unknown `schemaVersion`, missing required fields, or malformed payloads must be routed to a dead-letter queue (e.g. a separate Kafka topic or SQS queue) for manual inspection.

---

> **End of Telemetry Plan -- Version 1.0.0**
>
> *Total events catalogued: **43** (5 mandatory + 38 identified opportunities)*
>
> *This document responds to the management RFI. All event types, their hypotheses, and the decisions they enable have been documented. The JSON event schema is available at `docs/telemetry/event-schemas.json`.*