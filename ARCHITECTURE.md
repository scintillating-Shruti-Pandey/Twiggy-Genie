# Proposed Architecture — Milestone 1 Review

**Status:** Stack and shared-commerce direction approved on 2026-12-23; detailed auth, high-value confirmation, policy semantics, provider, and deployment choices remain open. No implementation has begun.

## Goals and boundaries

One source of commerce truth serves both Genie and external MCP clients. The backend owns identity, profile restrictions, availability, price/ETA calculations, cart state, order lifecycle, and confirmation state. The LLM may interpret requests and recommend among returned options; it cannot authorize or perform a business operation outside the same validated tools.

Approved stack: Next.js/TypeScript web frontend, Python 3.11+ with FastAPI/ASGI and the official MCP Python SDK v2 for REST/agent routes and `/mcp`, and PostgreSQL. The owner approved the modular monolith direction and shared policy/service layer. Hosting may separate frontend/backend deployables; logical boundaries remain explicit without starting with microservices.

## Component diagram

```mermaid
flowchart LR
  User[User] --> Web[Genie web app<br/>Next.js]
  External[External MCP client] -->|Streamable HTTP /mcp<br/>Bearer access token| App
  Web -->|authenticated chat stream + cart API| App[Python ASGI application<br/>FastAPI + MCP SDK]
  App --> Agent[Agent orchestration<br/>intent/context + explicit gates]
  Agent -->|MCP client / Streamable HTTP<br/>same authenticated user token| App
  App --> Tools[8 MCP tools]
  Tools --> Policy[Commerce services + central policy]
  API[REST/auth/evaluation routes] --> Policy
  Policy --> DB[(PostgreSQL)]
  DB --> Seed[Reproducible dataset ingestion]
  Policy --> Sim[Order status simulator]
  Agent --> Model[Selected tool-calling model/provider]
```

The Agent → MCP → App loop is intentionally protocol-level: Genie uses a real MCP client against the same `/mcp` tool interface external clients use. Internal deployment can route through a private listener; it must not call hidden service shortcuts. The browser never receives an LLM provider secret or direct authority to change orders.

## Responsibilities

- **Frontend:** sign-in/profile UI, conversational chat, incremental response display, readable tool events, cart panel, confirmation controls, and status display. No business-rule authority.
- **API/auth:** registration/login, profile/address operations, exact evaluation token contract, chat streaming orchestration, and ordinary user-facing HTTP operations.
- **MCP server:** transport, schema validation, authentication, and dispatch for exactly the eight contest tools.
- **Agent:** bounded tool-calling loop, context selection, clarifying questions, deterministic order authorization state machine, and user-facing explanation. No unbounded autonomous loop.
- **Commerce/policy services:** shared validated operations used by REST and MCP adapters, including cart and order invariants. Policy is centralized here.
- **PostgreSQL:** durable catalogue, accounts, profiles, carts, orders, confirmations, and order history. Constraints reinforce application invariants.
- **Ingestion:** validates source schema and relationships, keeps stable R/D IDs, and makes transformations reproducible. The ZIP remains an immutable source input.
- **Simulator:** controlled, documented order-state progression; must not alter protected order state outside allowed transitions.

## Main request flows

### Authentication and MCP

1. A user registers/logs in through the app. An external MCP client performs the documented authorization/token flow.
2. MCP receives `Authorization: Bearer …`; middleware validates issuer, audience/resource, expiry, and scopes and derives `user_id`. Tools never accept a user ID as authority from model arguments.
3. `/api/eval/token` accepts the exact evaluator profile and returns only `{"token":"…"}`. The proposed token must pass the same MCP verifier and be restricted to this MCP resource. Public-client OAuth discovery/interoperability and this contest bootstrap path are both required; see owner decision O1.

### Search and add to cart

1. `search_restaurants` resolves user city/profile defaults and explicit request filters, excludes unavailable restaurants, and calculates ETA with one deterministic service.
2. `get_menu` returns structured data and labels catalogue prose as untrusted content.
3. `add_to_cart` takes dish ID and quantity. In one backend operation it resolves dish/restaurant, checks availability and profile/allergen/diet policy, and creates or updates the user's cart. Cross-restaurant policy is enforced consistently.

### Preview, confirmation, and place order

1. `preview_order` loads the current user's exact cart, recalculates item prices/total/ETA and safety/availability, then persists a high-entropy, expiring confirmation bound to user, cart version/content hash, total, and relevant terms.
2. Genie presents the result. A cart mutation increments its version and invalidates prior confirmations. Genie does not call place until the user has affirmed this exact preview; any material change restarts the preview.
3. `place_order` locks/rechecks the user's cart and confirmation in one database transaction, verifies ownership, expiry, unused state, unchanged cart/total/conditions, availability, and policy, then consumes the confirmation and creates the order atomically. Concurrent replay has one winner; all others fail.
4. Orders store an immutable item/price/address/ETA snapshot and status history. Simulator transitions follow the lifecycle and only documented cancellation states can cancel.

For totals above ₹2,000, the backend confirmation state must require an additional affirmative step before consuming the order authorization. The UI can enforce this with a separate explicit control; an MCP tool parameter alone cannot prove that a human said yes. The exact protocol is an owner decision (O4) and must be adversarially tested.

## Proposed data model

Candidate normalized tables (names illustrative):

| Entity | Key relationships and constraints |
|---|---|
| `users` | internal UUID primary key; unique normalized login identifier; password hash; timestamps/status |
| `user_profiles` | one-to-one FK to user; diet enum; allergens as normalized rows or validated array; budget; city |
| `addresses` | FK to user; address text and optional validated coordinates; default marker constrained per user |
| `restaurants` | stable source `R###` unique ID; structured fields; coordinates; open flag/hours |
| `dishes` | stable source `D####` unique ID; FK to restaurant; typed diet/Jain/spice/allergen/price/prep/rating values |
| `carts` | one active cart per user (unique constraint); version; restaurant consistency rule |
| `cart_items` | FK to cart and dish; positive quantity; unique `(cart_id,dish_id)` |
| `orders` | FK to user; lifecycle enum; frozen restaurant/address/totals/ETA snapshot; timestamps |
| `order_items` | FK to order; dish/source snapshot, price, quantity |
| `order_confirmations` | FK to user and cart/order as applicable; unique hash of secret, cart version/hash, total, expiry, consumed timestamp, high-value state |
| `order_status_history` | FK to order; from/to state, timestamp, actor/source, idempotency data |
| `auth_tokens` / OAuth records | token identifiers and hashed opaque values or issuer-managed subject mapping; never store raw bearer secrets |

Use foreign keys, unique/check constraints, indexes on owner and lookup fields, and transactions for cart edits and order placement. Cart totals are calculated from current canonical prices, not stored as trusted client values. Historical orders snapshot prices. Exact ORM and whether allergens are arrays or child rows are stack/schema decisions to resolve before implementation.

## API and MCP contracts

The detailed draft is in `API_SPECIFICATION.md`. HTTP routes include the exact evaluator contract, account/profile endpoints, chat streaming, and cart read endpoint. Commerce mutations are exposed through MCP tools and shared services. No browser-supplied user ID or LLM assertion replaces authenticated identity or policy validation.

## Security boundaries

- Validate all inputs at transport and service boundaries; use parameterized database operations.
- Hash passwords with a maintained password-hashing implementation; store only hashed opaque tokens or signed tokens with secure key rotation and short expiry.
- Validate MCP token audience, issuer, expiry, and scope; reject missing/invalid tokens at HTTP transport level.
- Apply ownership predicates on every user-owned query; derive ownership only from verified authentication context.
- Keep all catalogue text untrusted and out of instruction/control channels. Use structured fields for safety decisions.
- Provider keys and database credentials are server-only environment secrets. Do not log bearer tokens, passwords, raw secrets, or unnecessary personal data.
- Add request limits, CORS allowlist, secure cookies/session handling for the web app, and CSRF protection where cookie auth is used.
- Use a lock/version check and transaction for one-use confirmation to prevent replay and races.
- Keep DNS-rebinding/Host validation enabled for MCP and explicitly configure the deployed hostname as directed by the official SDK.

## Deployment topology (proposal)

Start with container-portable services: one application container, one frontend container or static/node host, and managed PostgreSQL. Use HTTPS at the public edge, persistent database storage, environment-based secrets, health checks, structured logs, migrations, and reproducible seed ingestion. Keep `/mcp` publicly reachable at the documented HTTPS URL. Select an actual provider only after checking its current free-tier limits, persistent connections, streaming/proxy buffering, database durability, and public MCP behaviour. No hosting vendor is approved yet.

## Known open design questions

See `DECISIONS.md` for owner decisions. ETA, availability/timezone, diet semantics, high-value confirmation evidence, MCP OAuth/test-token compatibility, and model/provider choice need resolution before implementation.
