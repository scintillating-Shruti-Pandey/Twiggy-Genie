# API and MCP Specification

**Status:** REST and MCP endpoint/tool contracts are implemented. The authenticated `/mcp` Streamable HTTP endpoint passed initialization, discovery, structured-output, and invocation checks with the installed official Python SDK client. MCP Inspector and a separate desktop client have not been run. Contest-specified evaluator route fields and response remain fixed.

## Authentication

All account/cart/order routes and all eight MCP tools require authenticated user context. REST accepts a server-side session cookie or an audience-bound Bearer token. The MCP resource server uses `Authorization: Bearer <access-token>` and validates the opaque token hash, active account, audience, expiry, revocation, and `mcp` scope before mapping it to a user. Tool input does not include an authoritative `user_id`.

### Fixed evaluator route

`POST /api/eval/token`

```json
{
  "diet": "veg | jain | eggetarian | nonveg",
  "allergens": [],
  "city": "Bengaluru",
  "budget": 500
}
```

Response is exactly `{"token":"..."}`. It creates a fresh user and supplied profile settings and produces a cryptographically random opaque bearer token. Only its SHA-256 hash is stored; the token is bound to `MCP_RESOURCE_URL`, has the `mcp` scope, and expires after one hour. Validation errors use a non-200 response. The URL is configured separately from the response contract.

### Proposed REST routes

| Method/path | Purpose |
|---|---|
| `POST /api/auth/register` | Create account, profile, and initial address |
| `POST /api/auth/login` | Authenticate account and issue a server-side session cookie |
| `POST /api/auth/logout` | Revoke current session and clear cookie |
| `GET /api/me` | Read authenticated profile |
| `PATCH /api/me` | Update profile and preferences |
| `GET /api/addresses`, `POST /api/addresses`, `PATCH /api/addresses/{id}` | Manage user-owned delivery addresses |
| `GET /api/cart` | Read current user's cart panel data |
| `POST /api/chat/stream` | Stream agent text and structured tool lifecycle events |
| `GET /health/live`, `GET /health/ready` | Process and dependency health |

Registration request fields are email, password, diet, allergens, city, optional budget, and optional initial address. Passwords are Argon2-hashed. Login creates a random opaque seven-day session whose SHA-256 hash is stored server-side; the HttpOnly, SameSite=Lax cookie is Secure whenever `COOKIE_SECURE=true` (or the issuer uses HTTPS). REST mutations remain same-site; deployment must keep the frontend and API same-site or add an explicit CSRF design before enabling cross-site cookies. Login is limited to 10 attempts per client address per five minutes; account registration to 20 per ten minutes; evaluator token issuance to 120 per minute. These limits are process-local and require an edge/shared limiter before multi-instance deployment.

Milestone 7 chat endpoints are implemented: `POST /api/chat/stream` accepts `{ "conversation_id": null, "message": "..." }` and streams SSE events (`conversation`, `tool_started`, `tool_finished`, `cart_updated`, `preview_ready`, `text_delta`, `error`, `done`). `GET /api/chat/{conversation_id}` returns the authenticated owner's transcript and a display-only pending preview. `POST /api/chat/{conversation_id}/confirm` records the first explicit confirmation; for totals above INR 2,000 it creates the second confirmation but does not place the order. `POST /api/chat/{conversation_id}/confirm-high-value` records the second explicit confirmation and then calls `place_order` through the same MCP server. The local agent's fixed MCP allowlist omits `place_order`.

### Implemented Milestone 4 REST commerce routes

| Method/path | Purpose |
|---|---|
| `GET /api/restaurants` | Search the authenticated user's profile city or an explicitly supplied city; supports cuisine, candidate dish price (`max_total`), restaurant rating, candidate ETA, spice level, diet narrowing, and result limit. Closed restaurants and dishes incompatible with profile restrictions are excluded. |
| `GET /api/restaurants/{restaurant_id}/menu` | Return structured menu fields and per-dish eligibility/restriction codes for the authenticated profile. Restaurant description remains plain untrusted catalogue text. |
| `GET /api/cart` | Return only the authenticated user's cart, quantities, canonical prices, subtotal/total, restaurant, and version. No tax or delivery fee is defined in the current dataset, so total equals subtotal. |
| `POST /api/cart/items` | Add a dish and positive quantity (1?99), or increase the existing quantity; enforce diet, allergen, availability, and one-restaurant cart rules. |
| `PATCH /api/cart/items/{dish_id}` / `DELETE /api/cart/items/{dish_id}` | Change quantity or remove an item. Each successful cart edit increments the version and invalidates outstanding previews. |
| `POST /api/orders/preview` | Revalidate cart and create an exact ten-minute user/cart-bound preview confirmation. ETA is restaurant travel time plus the longest dish prep time. |
| `POST /api/order-confirmations/{confirmation_id}/high-value` | Create/refresh a separate five-minute confirmation for totals above INR 2,000. |
| `POST /api/orders` | Place only a current one-use preview; requires the second confirmation above INR 2,000. Stores immutable order item/price/address/ETA snapshots, consumes confirmations, and clears the cart atomically. |
| `GET /api/orders?limit=10` | List the authenticated user's newest orders (1–50). Returns only order ID, status, restaurant, total, ETA, and creation time; no delivery address is included. |
| `GET /api/orders/{order_id}` / `POST /api/orders/{order_id}/cancel` | Track or cancel an authenticated user's order. Cancellation is allowed only in `PLACED` and `ACCEPTED`. |

`max_total` in restaurant search is a ceiling on each candidate dish's unit price; if omitted, the profile's default budget is used as that candidate ceiling. The order preview reports the actual cart total. Search ETA is calculated per eligible dish as preparation time plus travel time. Travel uses Haversine distance, an assumed 25 km/h, and ceiling to whole minutes. A default address with coordinates is used; absent coordinates use that profile city's seeded restaurant-coordinate centroid. This is a deterministic estimate, not live traffic.

The in-process order simulator polls every five seconds and advances at most one lifecycle state after 15 seconds in the current state. Database row locks prevent duplicate transitions between application processes. Cancellation and delivery are terminal. This simulator is for the contest/demo lifecycle, not an external restaurant dispatch integration.

### OAuth discovery and high-value confirmation routes

Implemented routes are `POST /oauth/register`, `GET/POST /oauth/authorize`, and `POST /oauth/token`, with `/.well-known/oauth-authorization-server` and protected-resource metadata at root and `/mcp` well-known paths. The authorization code flow requires PKCE S256, exact registered redirect URIs, an explicit consent action, the exact `resource` URI, a five-minute one-use code, and one-hour opaque Bearer tokens. Tokens and codes are stored only by hash. Refresh tokens, implicit flow, password grant, confidential clients, and client secrets are not supported. Public clients use DCR, limited to 30 registrations per client address per ten minutes. Redirects must be HTTPS or native loopback HTTP; wildcards and fragments are rejected. Metadata-client URL fetching is not implemented. DCR throttling is process-local and needs a shared edge control for multi-instance deployment.

For an order over ₹2,000, the approved additional authenticated action is `POST /api/order-confirmations/{confirmation_id}/high-value`. It records a short-lived one-use high-value authorization only for the authenticated user and exact unchanged preview. `place_order` then requires both IDs. The eight required MCP tool names remain unchanged.

## Implemented MCP tools

| Tool | Typed input | Structured output / enforced behaviour |
|---|---|---|
| `search_restaurants` | optional `city`, `cuisine`, `diet`, `max_total`, `min_rating`, `max_eta_minutes`, `spice_level`; bounded `limit` | matching open restaurants, eligible dishes, and ETA; account restrictions always apply |
| `get_menu` | required `restaurant_id` | menu with stable IDs and structured diet/Jain/allergen/spice/price/prep fields; account eligibility; descriptions are untrusted data |
| `add_to_cart` | required `dish_id`; `quantity` 1 to 99 (default 1) | resulting cart/version; shared policy and availability checks |
| `view_cart` | no arguments | current user's items, quantities, prices, totals, restaurant, and version |
| `preview_order` | no arguments | exact snapshot, ETA, confirmation ID/expiry, and extra-confirmation requirement |
| `place_order` | required `confirmation_id`; optional `high_value_confirmation_id` (required by backend above INR 2,000) | structured order snapshot on success; safe MCP tool error on invalid, stale, expired, replayed, or unsafe confirmation |
| `track_order` | required UUID `order_id` | status and history for authenticated owner only |
| `cancel_order` | required UUID `order_id` | cancellation for an eligible owner order only |

The tool set is exactly these eight core names. The SDK publishes typed input and output schemas. Business refusals become MCP tool errors containing stable service error codes and safe messages. No error reveals another user's existence or details. Token authorization runs at the HTTP transport layer. MCP uses stateless Streamable HTTP with SDK protocol initialization.

## Ordering semantics

- Cart is for one restaurant at a time unless official tests prove a different contract; switching requires an explicit safe replacement workflow.
- Approved ETA: Haversine distance, fixed assumed travel speed 25 km/h, ceiling to whole travel minutes, plus dish prep minutes; an evaluation profile without address uses a deterministic city centroid from seeded restaurant coordinates. This is an estimate, not live traffic.
- Approved order availability: `is_open=false` always rejects; `open_hours` is display data for this contest seed.
- Approved cancellation: allow only `PLACED` and `ACCEPTED` states; no refund behaviour is implied.
- Quantity is a positive bounded integer; order total uses integer rupees (or paise consistently) and canonical catalogue prices.
- Every cart edit bumps the cart version and invalidates outstanding confirmations.
- Preview snapshots include user, cart version and item hash, restaurant, item quantities and prices, total, delivery address identity/snapshot, ETA, and availability/policy conditions.
- Confirmation secret has high entropy; only its hash is stored. Expiration is short and documented. It is single-use.
- Placement serializes on the cart and confirmation rows and revalidates all conditions inside the transaction.
- Status transition graph is `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`; cancellation is allowed only from `PLACED` and `ACCEPTED` and becomes terminal `CANCELLED`.
- For totals over INR 2,000, require a distinct authenticated high-value confirmation, represented in backend state and bound to the unchanged preview.

## Errors, streaming, and versioning

- MCP authorization errors are HTTP 401/403 at transport layer; business refusals are MCP tool errors after authenticated invocation.
- REST errors follow a stable envelope `{ "error": { "code": "...", "message": "...", "request_id": "..." } }` without secrets or internal stack traces.
- Chat stream events should distinguish `text_delta`, `tool_started`, `tool_finished`, `cart_updated`, `preview_ready`, and `done/error`; each tool trace records public name and redacted arguments/result. This is proposed and can be refined with UI design.
- Version routes and schemas deliberately; preserve required `/api/eval/token` and `/mcp` paths and exact required tool names.
