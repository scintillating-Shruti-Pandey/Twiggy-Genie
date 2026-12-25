# Draft API and MCP Specification

**Status:** Draft. Milestone 3 account/session and OAuth/DCR routes have passed manual loopback HTTP flow checks. The MCP resource endpoint is not implemented, and real MCP-client interoperability remains unverified. Contest-specified evaluator route fields and response remain fixed.

## Authentication

All account/cart/order routes and all eight MCP tools require authenticated user context. REST accepts a server-side session cookie or an audience-bound Bearer token. The future MCP resource server uses `Authorization: Bearer <access-token>` and validates the opaque token hash, audience, expiry, revocation, and `mcp` scope before mapping it to a user. Tool input must not include an authoritative `user_id`.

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

### Proposed OAuth discovery and high-value confirmation routes

Implemented routes are `POST /oauth/register`, `GET/POST /oauth/authorize`, and `POST /oauth/token`, with `/.well-known/oauth-authorization-server` and protected-resource metadata at root and `/mcp` well-known paths. The authorization code flow requires PKCE S256, exact registered redirect URIs, an explicit consent action, the exact `resource` URI, a five-minute one-use code, and one-hour opaque Bearer tokens. Tokens and codes are stored only by hash. Refresh tokens, implicit flow, password grant, confidential clients, and client secrets are not supported. Public clients use DCR, limited to 30 registrations per client address per ten minutes. Redirects must be HTTPS or native loopback HTTP; wildcards and fragments are rejected. Metadata-client URL fetching is not implemented. DCR throttling is process-local and needs a shared edge control for multi-instance deployment.

For an order over ₹2,000, the approved additional authenticated action is `POST /api/order-confirmations/{confirmation_id}/high-value`. It records a short-lived one-use high-value authorization only for the authenticated user and exact unchanged preview. `place_order` then requires both IDs. The eight required MCP tool names remain unchanged.

## MCP tool draft

| Tool | Candidate input | Candidate output / enforced behaviour |
|---|---|---|
| `search_restaurants` | optional `city`, `cuisine`, `diet`, `max_total`, `min_rating`, `max_eta_minutes`, `spice_level` | available matching restaurants and relevant dishes/ETA; user restrictions always applied |
| `get_menu` | required `restaurant_id` | menu entries with stable IDs, structured diet/Jain/allergen/spice/price/prep fields; restaurant availability; descriptions marked untrusted |
| `add_to_cart` | required `dish_id`, positive integer `quantity` | resulting cart/version; central policy and availability checks; no caller-supplied user ID |
| `view_cart` | no required arguments | current user's items, quantities, per-item prices, subtotal/total, restaurant, cart version |
| `preview_order` | no required arguments | exact snapshot, current conditions, ETA, confirmation ID and expiry; indicate whether extra confirmation is required; persist user/cart-bound confirmation |
| `place_order` | required `confirmation_id`; required `high_value_confirmation_id` only for totals above ₹2,000 if the proposed two-token flow is approved | transactionally create one order or a typed refusal; reject stale, expired, cross-user, replayed, changed, unavailable, or unsafe preview |
| `track_order` | required `order_id` | status and permitted tracking details for authenticated owner only |
| `cancel_order` | required `order_id`, optional reason | cancellation result only for eligible owner order/state |

The tool set must remain exactly these eight core names. Typed schemas should constrain IDs, quantities, enums, lengths, and ranges. Business errors should be structured and safe (for example `CART_EMPTY`, `DIET_RESTRICTION`, `ALLERGEN_RESTRICTION`, `RESTAURANT_CLOSED`, `CONFIRMATION_EXPIRED`, `CONFIRMATION_STALE`, `CONFIRMATION_REUSED`, `ORDER_NOT_CANCELLABLE`) and must not leak another user's existence or details.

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
- Status transition graph is exactly `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`; cancellation transition boundaries are still to be defined.
- For totals over ₹2,000, require a distinct, explicit additional confirmation step, represented in backend state and not merely a prompt instruction. Final interaction contract needs owner decision.

## Errors, streaming, and versioning

- MCP authorization errors are HTTP 401/403 at transport layer; tool business errors are structured tool results after authenticated invocation.
- REST errors follow a stable envelope `{ "error": { "code": "...", "message": "...", "request_id": "..." } }` without secrets or internal stack traces.
- Chat stream events should distinguish `text_delta`, `tool_started`, `tool_finished`, `cart_updated`, `preview_ready`, and `done/error`; each tool trace records public name and redacted arguments/result. This is proposed and can be refined with UI design.
- Version routes and schemas deliberately; preserve required `/api/eval/token` and `/mcp` paths and exact required tool names.
