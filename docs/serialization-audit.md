# FastAPI Serialization Audit and Implementation

**Scope:** `services/api/main.py` → `user_api.py` and included `routers/inventory.py`. Includes 18 data operations, CORS preflight, and the hidden unknown-route fallback. `services/talent-pipeline-api` is an external API dependency documented in this repository, not a locally deployed FastAPI service or proxy.

**Approach:** Record the as-is state before implementation, classify each success response, and document implemented contracts and verification. The external Talent Pipeline API is audited as a consumer integration; its server-side routes are not maintained in this repository.

## Phase 3 verification status (2026-12-07)

- **Automated tests: PASS** — full `services/api` suite completed: **242 passed, 42 subtests passed**.
- **OpenAPI contract: PASS** — generated `app.openapi()` was inspected for all **18 data operations**; every success response resolves to a concrete Pydantic schema (including list item schemas). Common error response metadata is declared on local data routes. CORS `OPTIONS` and the hidden unknown-route fallback are control/error paths, not data operations.
- **Swagger endpoint verification: PASS on isolated current-source instance** — existing listeners on port 8002 were not altered because separate processes own both `127.0.0.1:8002` and `0.0.0.0:8002`. Started current source on port 8012, checked live `/openapi.json`, and submitted safe requests in Swagger UI. Successful responses: `POST /auth/forgot-password` → 200 generic `MessageResponse`; `POST /users` → 201 `RegistrationResponse` with user `{id,is_active,role,created_at}` and profile `{id,user_id,name,phone,address}` (disposable account); `POST /auth/login` → 200 `LoginResponse` with `{access_token,token_type,user:{id,role}}`; authenticated `GET /auth/me` → 200 `UserWithProfileResponse` with own email and profile fields. Negative checks: invalid login → 401 generic error; unauthenticated `/auth/me` → 401 generic error. No password/hash/email appears in registration or login success bodies; `/auth/me` includes email as permitted. The 8012 spec declares matching request/success models and common errors. Port 8002 now serves the current source; the previous stale-listener caveat is closed.
- **Talent Pipeline API:** external integration only; there is no local server endpoint to exercise or mark as serialized here.

No commit or push was made. The pre-existing `.gitignore` modification was left untouched.

## Implementation status (2026-12-07)

All 18 local data operations declare explicit `response_model` schemas in the source. Generated OpenAPI inspection confirms all 18 schemas in this process. User/auth/profile success handlers return model-derived values for FastAPI filtering. `services/talent-pipeline-api` contains only an integration README; its server-side response serialization cannot be changed here. The wildcard not-found route stays excluded from OpenAPI and returns the existing error envelope. OPTIONS remains a bodyless 204 and is intentionally not a data route.

### As-is findings and decisions

Before this implementation, all inventory routes had response models. Auth/user/profile routes returned safe Pydantic projections or hand-shaped JSON, but lacked route-level response models; the response envelope was therefore not enforced or fully represented in OpenAPI. The original public registration body accepted `role`, including `admin`, making privilege escalation possible. Write payloads were inconsistently typed and allowed silent extra fields on some internal models. Inventory validation used strict models, while tests incorrectly asserted 400 for request-validation errors (FastAPI's Pydantic contract is 422).

| Endpoint group | As-is state | Implementation / decision |
|---|---|---|
| Auth login, forgot/reset/change password | Partially serialized: hand-shaped safe bodies, no response models; dict input | Added explicit input and response schemas. Login returns token and `{id, role}` only; password flows return a generic message. |
| Auth current identity | Partially serialized: safe user/profile models composed into untyped response | Added `UserWithProfileResponse`; retains own email because the profile/current-user client uses it. |
| User registration | Partially serialized: typed components, untyped envelope; caller-controlled role | Added `RegistrationResponse`; removed `role` from `RegisterInput` (extra fields forbidden), so public callers can only create default-role users. |
| User list/detail/update | Partially serialized: safe components but no route response schema; full profile projection | Added explicit response schemas. `GET /users` now uses a dedicated compact `UserListItemResponse` projection: `id,email,is_active,role,profile:{name,phone}`; omitted profile address and timestamps. |
| User deletion | Partially serialized: hand-built confirmation, no response model | Added `DeleteResponse` (`deleted`). |
| Profile read/update | Partially serialized: `ProfileResponse` serialized manually, no route response model | Added explicit response models; retains `user_id` as a profile relation identifier. |
| Inventory products | Already serialized: narrow `AssetResponse` projection | Kept explicit shared product projection (including computed stock) and strict `AssetCreate`. |
| Inventory inbound/outbound and order history | Already serialized, but actor UUID and nested asset projection are included | History now uses dedicated compact row schemas. Nested asset is `{name,sku}` only; list rows omit redundant asset ID, office, category, and stock. Retains actor UUID and movement attributes in the typed contract. |
| CORS preflight / unknown route | No data success representation / hidden error fallback | Preflight remains empty 204. Fallback remains hidden from OpenAPI and returns existing error envelope. |

Response contracts: login returns token plus `{id, role}` (no email); registration returns user `{id, is_active, role, created_at}` and profile (no email); forgot/reset/change return `MessageResponse`; `/auth/me` and authorized user list/detail/update return `UserWithProfileResponse` with email, since `/auth/me` is caller identity and user management is authenticated; profile routes use `ProfileResponse`; delete uses `{deleted}`. Inventory keeps existing typed projections, including order `user_uuid` and nested asset `name`/`sku`, because the inventory UI consumes those fields.

POST/PUT auth/user/profile bodies use typed strict input models (`extra="forbid"`); inventory write bodies already use strict Pydantic models. Registration schema is separate from its response schema. Public registration does not accept `role`, preventing self-assigned privileges. CORS preflight stays 204.

## Classification key

- **Already serialized** — endpoint declares an explicit `response_model` that constrains the returned representation to an intentional schema.
- **Partially serialized (pre-change classification)** — handler constructed a typed/safe model or deliberately shaped JSON, but the route had no `response_model`; the OpenAPI/runtime response contract was therefore not enforced by FastAPI. This label applies only to the historical as-is column.
- **Not serialized (pre-change classification)** — handler returned a raw ORM object or an untyped/unconstrained response object/dict without a response schema. This label applies only to the historical as-is column; the wildcard error fallback is listed separately as a non-data control/error path.

The matrix below records both **pre-change (as-is)** and **current** classifications: the pre-change state is historical, while current state reflects route-level response models and shared error documentation. The external Talent Pipeline API is separately summarized below because its routes are not implemented in this repository.

> The shared `APIErrorResponse` documents the common error variants for local route operations in OpenAPI. FastAPI framework validation may also emit its native validation error shape; domain exceptions continue to use the framework?s `detail` envelope where they are not transformed by the application handler.

## Endpoint inventory

| Method and route | Purpose / consumer | Pre-change (as-is) success behavior and classification | Current state | Implementation / relationship decision |
|---|---|---|---|---|
| `OPTIONS /{path:path}` | CORS preflight | Empty Starlette `Response`, status 204; not a data response. | N/A (control path) | No content schema; retain empty 204 contract. |
| `POST /auth/login` | Authenticate credentials; backoffice login (`lib/auth.ts`) | Hand-built `JSONResponse` with token and `{id,email,role}`, no model (Partially serialized). | Already serialized | `LoginResponse`; token plus `{id,role}`, excluding email/password/hash. |
| `GET /auth/me` | Current authenticated user's identity and profile | Composes typed safe models into `JSONResponse`, no route response model (Partially serialized). | Already serialized | `UserWithProfileResponse`; own email/profile retained, credentials excluded. |
| `POST /auth/forgot-password` | Request password recovery | Generic hand-built message, no response model (Partially serialized). | Already serialized | Strict `ForgotPasswordInput` and `MessageResponse`; generic message prevents account enumeration. |
| `POST /auth/reset-password` | Consume reset token and set new password | Hand-built message, no response model (Partially serialized). | Already serialized | Strict `ResetPasswordInput` and `MessageResponse`; credentials are request-only. |
| `POST /auth/change-password` | Authenticated password change | Hand-built message, no response model (Partially serialized). | Already serialized | Strict `ChangePasswordInput` and `MessageResponse`; credentials are request-only. |
| `POST /users` | Register user and associated profile; called from `lib/auth.ts` | Typed `UserResponse`/`ProfileResponse` in an untyped envelope; no model; caller supplied `role` (Partially serialized; privilege escalation). | Already serialized | `RegistrationResponse`; registration omits email/password/hash and forbids role input; creates default-role account only. Profile remains nested with its profile fields. |
| `GET /users` | List users (authenticated) | Safe user/profile projections in untyped list; no model (Partially serialized). | Already serialized | `list[UserListItemResponse]`; explicit compact list projection: `id,email,is_active,role,profile:{name,phone}`. |
| `GET /users/{user_id}` | Read one user | Typed safe components in `JSONResponse`, no route model (Partially serialized). | Already serialized | `UserWithProfileResponse`; email and nested profile retained for authenticated detail consumer; credentials excluded. |
| `PUT /users/{user_id}` | Update an account | Safe user/profile components in `JSONResponse`, no route model (Partially serialized). | Already serialized | `UserWithProfileResponse`; accepts strict `UserUpdateInput` separately from response contract. |
| `DELETE /users/{user_id}` | Delete account | Hand-built `{deleted: user_id}` without model (Partially serialized). | Already serialized | Explicit `DeleteResponse` with deleted identifier. |
| `GET /profiles/me` | Read current user's profile (backoffice profile page) | Typed `ProfileResponse` dump in JSON, no route model (Partially serialized). | Already serialized | Explicit `ProfileResponse`; keeps `user_id` as the owning user relation identifier. |
| `PUT /profiles/me` | Update current user's profile | Typed `ProfileResponse` dump, no route model (Partially serialized). | Already serialized | Explicit `ProfileResponse`; strict `ProfileUpdateInput` is separate from response schema. |
| `GET /inventory/products` | Authenticated product/stock list (`lib/inventory.ts`) | Explicit `response_model=list[AssetResponse]`; handler constructs only `id,name,sku,category,office,current_stock`. | Already serialized | Good narrow projection; preserves computed stock while excluding ORM-only fields. |
| `POST /inventory/products` | Create inventory product | Explicit `response_model=AssetResponse`; returns constructed schema with safe product projection and computed stock. | Already serialized | Good. |
| `GET /inventory/products/{asset_id}` | Product detail | Explicit `response_model=AssetResponse`; returns same intentional projection. | Already serialized | Good; confirm sharing list/detail schema remains appropriate if detail gains fields later. |
| `POST /inventory/orders/inbound` | Record inbound stock | Already has explicit `AssetEntryResponse`; includes movement fields, actor UUID, nested asset. | Already serialized | Kept current contract; nested asset is a deliberate projection and actor UUID identifies movement creator. Reassess if UI no longer needs attribution. |
| `POST /inventory/orders/outbound` | Record outbound stock | Already has explicit `AssetExitResponse`; includes movement fields, actor UUID, nested asset. | Already serialized | Kept current contract; outbound type/assignee describe the movement and nested asset is an explicit projection. |
| `GET /inventory/orders` | Inventory movement history (`lib/inventory.ts`) | Already has a typed union response model and hand-built order projections. | Already serialized | Uses inbound/outbound history schemas with a minimal nested asset `{name,sku}`. Omits unused redundant `asset_id`, `office`, category, stock, and supplier/exit metadata not rendered in this list. Actor UUID and movement fields remain. |
| `ANY supported method /{path:path}` (not in OpenAPI) | Unknown-route fallback | Hand-built `{error: "Not found"}` response; hidden from OpenAPI. | Not serialized | No ORM data; response is an error envelope and deliberately remains excluded from route schema. Consider documenting common error envelopes separately. |

## Findings

**Current implementation status:** Auth/user/profile routes are now serialized via explicit response models; inventory remains explicitly serialized. The as-is classifications in the matrix are historical and must not be read as current defects. Registration no longer accepts arbitrary role assignment.

1. **No endpoint currently returns a raw ORM entity directly.** All 18 data operations now declare response models; inventory routes construct Pydantic response objects and user/profile routes return model-derived values filtered through FastAPI.
2. **No user password or password hash is present in `UserResponse`.** The login route returns only token metadata and a small user projection. Password reset/change routes return generic messages. Keep these properties protected by response-model tests.
3. **The greatest as-is contract gap was the user/auth surface:** before implementation, those routes had no route-level response schema. Explicit route response models now enforce and document their success shapes.
4. **List projections were checked against the backoffice consumer.** `GET /inventory/products` exposes `id,name,sku,category,office,current_stock`. The history page renders order type, row ID, asset name/SKU, quantity, timestamp, and actor UUID. On inspection, `OrderTypeBadge` does not read inbound supplier or outbound exit type/assignee; those fields are validated by `lib/inventory.ts` but not displayed in history. The history DTO also carries `asset_id`, `office`, and nested asset category/office/current stock beyond that table’s visible reads. These fields remain compatible and intentional for API consumers, but strict minimum-payload conformance is **not fully verified**; follow-up could define a dedicated list item projection after checking external consumers. The authenticated backoffice does not call `GET /users` (no usage found), so the necessary fields for that list have no confirmed UI consumer; user-list minimization remains **open**. `/auth/me` frontend uses id/email/role/is_active and profile name/phone/address; the explicit response provides these plus `created_at` and profile identifiers/timestamps where applicable.
5. **Input contracts are explicit and strict.** Auth/user/profile handlers use typed request models with `extra="forbid"`; inventory writes also use strict schemas. Registration excludes `role` entirely.
6. **Common error contracts are documented.** Local data routes declare shared `APIErrorResponse` schemas for 400/401/403/404/409/422/500. The not-found fallback and framework-native error responses remain control/error paths; runtime validation responses may use FastAPI?s native validation envelope.

## Remaining follow-up

- **Remaining minimization follow-up:** inspect all consumers beyond this backoffice for movement history and user-list routes before shrinking fields. Current DTOs are explicit and exclude internal ORM-only columns, but some list fields are not read by the visible history UI and `/users` has no backoffice caller.
- For the external Talent Pipeline API, confirm its authoritative server-side OpenAPI/schema before changing client assumptions; no server implementation is present in this repository.
- Maintain regression tests asserting sensitive fields (`password`, `hashed_password`, reset tokens) never appear, strict inputs reject unapproved fields, and generated OpenAPI documents each endpoint's success and common error responses.
- Existing port-8002 processes serve a spec inconsistent with current source; validate/deploy the intended current revision there separately. Do not terminate shared listeners without identifying their owner and approval.
