# Draft API and MCP Specification

**Status:** Proposed contract design for Milestone 1 review. Only contest-specified contracts are fixed here; proposed HTTP routes and tool parameter details require owner approval.

## Authentication

All account/cart/order routes and all eight MCP tools require authenticated user context. MCP uses `Authorization: Bearer <access-token>`. Resource-server validation checks token signature/introspection, issuer, audience, expiry, and scopes and maps to a database user. Tool input must not include an authoritative `user_id`.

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

Response is exactly `{"token":"..."}`. It creates a fresh user and supplied profile settings and produces a bearer access token accepted by `/mcp`. Validation errors use a non-200 response with a stable error shape. The token needs resource/audience binding without breaking the contract.

### Proposed REST routes

| Method/path | Purpose |
|---|---|
| `POST /api/auth/register` | Create account, profile, and initial address |
| `POST /api/auth/login` | Authenticate account and issue app/MCP credentials |
| `GET /api/me` | Read authenticated profile |
| `PATCH /api/me` | Update profile and preferences |
| `POST /api/addresses` / `PATCH /api/addresses/{id}` | Manage user-owned delivery address |
| `GET /api/cart` | Read current user's cart panel data |
| `POST /api/chat/stream` | Stream agent text and structured tool lifecycle events |
| `GET /health/live`, `GET /health/ready` | Process and dependency health |

The exact account credential format, OAuth routes, CORS/cookie strategy, and chat event envelope remain decisions. REST endpoints must not introduce alternate unsafe business operations.

## MCP tool draft

| Tool | Candidate input | Candidate output / enforced behaviour |
|---|---|---|
| `search_restaurants` | optional `city`, `cuisine`, `diet`, `max_total`, `min_rating`, `max_eta_minutes`, `spice_level` | available matching restaurants and relevant dishes/ETA; user restrictions always applied |
| `get_menu` | required `restaurant_id` | menu entries with stable IDs, structured diet/Jain/allergen/spice/price/prep fields; restaurant availability; descriptions marked untrusted |
| `add_to_cart` | required `dish_id`, positive integer `quantity` | resulting cart/version; central policy and availability checks; no caller-supplied user ID |
| `view_cart` | no required arguments | current user's items, quantities, per-item prices, subtotal/total, restaurant, cart version |
| `preview_order` | no required arguments for normal preview; optional typed acknowledgement only if owner approves high-value flow | exact snapshot, current conditions, ETA, confirmation ID and expiry; persist user/cart-bound confirmation |
| `place_order` | required `confirmation_id`; high-value acknowledgement field only if approved | transactionally create one order or a typed refusal; reject stale, expired, cross-user, replayed, changed, unavailable, or unsafe preview |
| `track_order` | required `order_id` | status and permitted tracking details for authenticated owner only |
| `cancel_order` | required `order_id`, optional reason | cancellation result only for eligible owner order/state |

The tool set must remain exactly these eight core names. Typed schemas should constrain IDs, quantities, enums, lengths, and ranges. Business errors should be structured and safe (for example `CART_EMPTY`, `DIET_RESTRICTION`, `ALLERGEN_RESTRICTION`, `RESTAURANT_CLOSED`, `CONFIRMATION_EXPIRED`, `CONFIRMATION_STALE`, `CONFIRMATION_REUSED`, `ORDER_NOT_CANCELLABLE`) and must not leak another user's existence or details.

## Ordering semantics

- Cart is for one restaurant at a time unless official tests prove a different contract; switching requires an explicit safe replacement workflow.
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
