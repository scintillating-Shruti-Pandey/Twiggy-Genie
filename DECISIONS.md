# Decision Log

Decisions marked **Proposed** are recommendations for owner review, not authorization to implement. Decisions are recorded only after owner approval or after a reversible technical choice is made within an approved design.

## D1 — One commerce policy and source of truth

- **Status:** Approved by owner on 2026-12-23.
- **Decision:** REST, MCP, and Genie orchestration call the same commerce services and central policy layer. Genie reaches commerce through an MCP client using the same tool server.
- **Reason:** Preserves the required shared tool contract and ensures external clients receive the same backend restrictions.
- **Trade-off:** Internal MCP round trip adds overhead and more protocol wiring, but makes the “Genie uses the same MCP tools” claim directly true and testable.

## D2 — Candidate stack

- **Status:** Approved by owner on 2026-12-23.
- **Recommendation:** Python 3.11+, FastAPI/ASGI, official MCP Python SDK v2, PostgreSQL, and Next.js/TypeScript for the web client. Keep the application as a modular monolith initially. Use a small bounded tool-calling orchestration with an explicit provider adapter; do not adopt LangGraph or another stateful framework unless requirements demonstrate a need.
- **Why:** The MCP Python SDK supports Streamable HTTP, clients and servers, typed schemas, and embedding in ASGI/FastAPI; one backend language simplifies policy and dataset ingestion. PostgreSQL supports relational constraints and transactions needed for confirmation and order placement. Next.js supports React UI and streaming delivery.
- **Alternatives considered:** Node/TypeScript end to end with official MCP TypeScript SDK and Vercel AI SDK; FastAPI plus a separate Node agent; MongoDB.
- **Trade-off:** Python agent/model integration may require a custom adapter; Next.js duplicates language across frontend/backend; managed hosting/provider choices remain unverified.

### Technology comparison

| Choice | Strengths for this project | Costs / risks | Recommendation |
|---|---|---|---|
| Python + FastAPI + MCP Python SDK | Existing owner preference; one language for API, policy, ingestion, and MCP; SDK provides typed tool schemas, HTTP server/client, and FastAPI/Starlette integration. | Python/Node ecosystem split with Next.js; provider tool-call APIs differ; async correctness requires discipline. | Approved. |
| TypeScript + Fastify/Express/Nest + MCP TypeScript SDK | Single language across Next and backend; current official SDK offers HTTP MCP and middleware/runtime adapters; Vercel AI SDK offers provider abstraction, tool calls, and streaming. | TS server/runtime adds framework choices; current AI SDK major requires Node 22+ and ESM; agent and commerce would be tightly aligned to TS ecosystem. | Strong alternative if owner prefers end-to-end TS. |
| Separate Python API plus TypeScript agent/backend | Lets AI SDK directly host streaming chat while Python owns commerce. | Two backend runtimes and duplicated auth/validation seams; can make Genie tool reuse harder. | Not recommended initially. |
| PostgreSQL | Relational joins, foreign keys, unique constraints, and transaction semantics fit user isolation, carts, order snapshots, and one-use confirmation. | Schema/migrations need care; hosting must support durable DB and acceptable connections. | Preferred. |
| MongoDB | Flexible documents and JSON-like catalogue representation. | Catalogue shape is already structured; cross-entity ownership and atomic order/confirmation invariants require extra application logic/transaction design. | Not preferred for this dataset. |
| Full agent framework (LangGraph, etc.) | Can model durable, branching workflows and stateful agents. | Additional abstractions and dependencies for a bounded ordering flow with explicit application-controlled confirmation. | Defer until demonstrated need. |
| Small bounded tool-calling orchestration | Easy to inspect and explain; fixed MCP tool allowlist, step cap, and explicit gates. | Provider-specific integration or adapter work; must implement conversation persistence and streaming deliberately. | Preferred initially. |

Official sources reviewed: [FastAPI async guidance](https://fastapi.tiangolo.com/async/); [official MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk); [SDK ASGI integration](https://py.sdk.modelcontextprotocol.io/run/asgi/); [official MCP TypeScript SDK](https://github.com/modelcontextprotocol/typescript-sdk); [Vercel AI SDK](https://vercel.com/docs/ai-sdk); [PostgreSQL transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html); [PostgreSQL constraints](https://www.postgresql.org/docs/current/ddl-constraints.html). Documentation was checked on 2026-12-23. This is not a benchmark or compatibility test.

## D3 — PostgreSQL over MongoDB

- **Status:** Approved by owner on 2026-12-23.
- **Decision:** Prefer PostgreSQL because user ownership, cart items, order snapshots, confirmation consumption, constraints, and atomic state transitions are relational. MongoDB can support transactions, but adds little value for this structured dataset and makes referential rules less direct.
- **Evidence:** PostgreSQL documents row-level transaction isolation and unique constraints; use short transactions and explicit locking/conditional updates for one-use confirmations. The exact transaction design must be tested.

## D4 — MCP HTTP authorization

- **Status:** Approved by owner on 2026-12-23.
- **Context:** The contest mandates per-user Bearer tokens and the fixed `/api/eval/token` contract. Current MCP HTTP guidance says protected servers should conform to OAuth 2.1 and requires protected-resource metadata. The SDK is the resource server/verifier; it does not implement the authorization server.
- **Recommendation:** Use a first-party authorization server in the same application with authorization-code + PKCE for public MCP clients, protected-resource and authorization-server discovery, and audience-bound short-lived access tokens. `/api/eval/token` creates the required fresh user and mints the same access-token format accepted by the MCP resource server. Keep the evaluator route as a contest bootstrap that cannot choose arbitrary users or scopes. Genie uses an internal authenticated client and does not expose secrets to the browser.
- **Trade-off:** More implementation and security review than a simple password-login JWT endpoint. It offers a clearer route to real MCP client interoperability and avoids a separate weak auth path. Do not claim OAuth compatibility until discovery and authorization-code flow are verified in a real client.
- **Owner approval:** First-party OAuth design with PKCE and evaluator bootstrap token approved. The initial server implementation uses opaque, database-backed access tokens, authorization code + PKCE S256, and public-client DCR.
- **Client registration decision:** implement DCR only for the first interoperability pass; do not fetch Client ID Metadata Documents. Reject wildcards and fragments, require exact HTTPS or native-loopback redirect URIs, disable implicit/password/client-credentials/refresh grants, issue no client secrets, and rate-limit registration. This keeps compatibility with clients that use DCR while avoiding remote metadata fetch and its SSRF surface. Current MCP guidance deprecates DCR but still permits it; add CIMD only when a target client requires it and after designing safe fetch controls.
- **Token/session lifetimes:** evaluator and OAuth access tokens expire after one hour; authorization codes after five minutes; web sessions after seven days. All are stored as hashes, except passwords which use Argon2.
- **Operational limitation:** login, registration, evaluator-token, and DCR rate limits are process-local. A shared reverse-proxy or distributed limiter is required before multi-instance deployment.
- **MCP implementation:** installed MCP SDK 2.4.1 `MCPServer` is configured as authenticated stateless Streamable HTTP at `/mcp`. The token verifier checks the database-backed opaque token, account activity, exact resource audience, expiry, revocation, and required scope. DNS-rebinding Host/Origin checks use the configured resource URL. The official Python SDK client verified initialization, discovery, structured output, and tool calls; a desktop client and Inspector remain unverified.
- **Genie internal MCP client:** migration `0003_genie_agent` registers a fixed first-party client ID. For each agent session the backend mints a random five-minute user-bound access token with the existing MCP audience and scope, passes it only to its MCP client, then revokes it on close. The browser never receives this token.
- **Sources:** [MCP authorization specification](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization); [Python SDK authorization overview](https://py.sdk.modelcontextprotocol.io/run/authorization/); [MCP security best practices](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices).

## D5 — Model provider and agent runtime

- **Status:** Provider-neutral design approved; local development path selected on 2026-12-26; cloud inference remains deferred.
- **Recommendation:** Keep provider/model selection explicit in configuration; define a small provider adapter and bounded orchestration. Use a conventional tool-calling API/SDK, stream user-visible output, cap tool steps, and keep confirmation state in backend/UI code. No silent provider fallback.
- **Trade-off:** An abstraction costs maintenance and can hide provider-specific features; a single provider is simpler but adds lock-in and cost/availability risk. Compare candidate providers using actual budget, tool-calling, streaming, data-retention, geographic, and free-credit constraints before selecting.
- **Evidence:** [Vercel AI SDK](https://vercel.com/docs/ai-sdk) documents provider abstraction, tool calling and streaming as one TS option, but it does not settle the Python-provider choice. No model benchmark has been performed. Local Ollama was selected for development; cloud inference remains open.
- **Implementation direction:** The backend has a direct Ollama adapter and bounded loop over tools discovered from the real MCP server. Conversation and confirmation state remain in backend code. There is no silent provider fallback. When a user makes a deictic item/restaurant reference without prior tool context (for example, “the one I liked”), a deterministic pre-tool gate asks which item they mean instead of letting the model guess or call a commerce tool. One live ambiguous-reference case passed with no tool invocation; broader ambiguity coverage remains a follow-up.

### M7 provider research (2026-12-26; local development path selected)

- The owner set a $0 testing ceiling and mentioned Google Gemini free tier. Google's AI Studio pricing page says free-tier prompts and responses are used to improve Google products; its terms say human reviewers may process this content and instruct users not to submit personal, sensitive, or confidential information. This makes the unpaid tier unsuitable for real-user conversations containing dietary/allergen details.
- The owner delegated the choice of the best feasible $0 path for the contest. Local Ollama is selected for development because it keeps profile and conversation data on the development machine. `llama3.2:3b` is installed (2.0 GB) and completed an authenticated MCP search call, but its first free-form response hallucinated catalogue data. The agent now unwraps the SDK structured-result envelope and formats commerce replies from MCP fields only.
- Qwen3.5 4B is selected and configured as the local default (3.3 GB). A synthetic local API check emitted the expected `search_restaurants` schema call in about 67 seconds; a second request with Ollama `think:false` emitted the same structured call in about 96 seconds. These are schema smoke checks, not a benchmark or a live MCP check, and show that CPU inference is slow on this machine.
- A post-grounding live chat run against local PostgreSQL passed two turns: a natural-language request invoked `search_restaurants`, and a follow-up referring to the first restaurant invoked `get_menu`. Both responses were grounded in the actual structured MCP results, and the temporary user/conversation were removed. This is one basic contextual-reference check, not broad multi-turn reliability or a safety benchmark. Ambiguity, prompt injection, and confirmation paths remain unverified.
- This selects the local development model/path only. It does not select a cloud inference or deployment provider. Gemini free remains unsuitable for real-user conversations under the current terms summarized above.
- This selects the local development model/path only. It does not select a cloud inference or deployment provider. Gemini free remains unsuitable for real-user conversations under the current terms summarized above.

## D6 — Frontend choice

- **Status:** Approved by owner on 2026-12-23.
- **Recommendation:** Next.js/React with TypeScript. The page is interactive chat/cart UI; Next.js provides app routing and streaming-capable server/client components. Could use plain React/Vite for less framework surface, but then chat backend and routing need separate decisions.
- **Evidence:** [Next.js App Router](https://nextjs.org/docs/app) and [deployment requirements](https://nextjs.org/docs/app/guides/deploying-to-platforms) describe its routing model and requirement for an unbuffered streaming-capable deployment for streaming behaviour. No host is selected.

## D7 — ETA, availability, and policy semantics

- **Status:** Approved by owner on 2026-12-23; implemented in shared commerce/order services and manually route-checked.
- **ETA proposal:** Use Haversine distance between restaurant and saved address coordinates. Convert distance using a documented fixed assumption of 25 km/h, round travel minutes up, then add dish preparation minutes. For evaluation profiles with no address, derive a deterministic default point from that city's restaurant-coordinate centroid. This is an estimate, not live traffic. Store address coordinates for normal accounts; no geocoding provider/dependency initially.
- **Availability proposal:** `is_open=false` always blocks orders. Treat the dataset `is_open` flag as authoritative for this contest seed and show `open_hours` as catalogue information; there is no dataset timestamp to establish whether the flag is a clock-aware snapshot.
- **Diet proposal:** `veg` allows only `veg`; `eggetarian` allows `veg` and `egg`; `nonveg` permits all dataset classes; `jain` requires `jain_friendly=true`. Dataset cross-tab confirms every Jain-friendly record is `veg` (768), with no egg/nonveg overlap.
- **Allergen proposal:** Block a dish whenever its structured allergen list overlaps the user's profile. An empty list means “no allergen listed by this dataset”, not certified allergen-free; do not make that claim. If the source field is missing, malformed, or unparseable during ingestion, reject the dish for users with allergen restrictions.
- **Spice proposal:** Preserve source integers 0–5 and use them as given; do not shift the scale. Treat 0 as the lowest recorded level, not proof of no spicy ingredients.
- **Owner approval:** The ETA, availability, diet, allergen, and spice proposals above are approved for implementation.

## D8 — Data model and confirmation

- **Status:** Approved by owner; schema, order confirmation, placement, tracking/cancellation, and status progression are implemented and manually route-checked. Genie normal and high-value two-step confirmation endpoints also passed live checks with temporary data. One concurrent replay check passed; broader stress testing remains outstanding.
- **Recommendation:** Normalized PostgreSQL tables for users/profile/address, restaurant/dish, cart/cart item, order/order item, confirmation, and status history. Confirmation secret stored hashed; user/cart-bound; expiry; single-use; conditional atomic consumption and order creation.
- **Trade-off:** More tables than a document store, but constraints and auditability match the critical invariants.
- **Proposed cancellation rule:** Allow cancellation in `PLACED` and `ACCEPTED`; reject starting with `PREPARING`. Keep cancellation as a terminal status recorded in history; no refund behaviour is implied.
- **Proposed high-value rule:** Preview creates a normal confirmation bound to exact cart. If total exceeds ₹2,000, mark `additional_confirmation_required`; a second authenticated confirmation action creates a separate short-lived, one-use high-value authorization. `place_order` requires both IDs and atomically consumes them. For Genie, the second action follows an explicit UI confirmation; for external clients, document the second authenticated step. A model-supplied boolean does not satisfy the requirement.
- **Owner approval:** Cancel only while `PLACED` or `ACCEPTED`; use separate high-value confirmation bound to the unchanged preview; the extra authenticated REST route is approved. Database constraints and transaction details still require implementation review.
- **Schema proposal:** normalized profile/user allergens and dish allergens; source IDs retained as unique keys; one active cart per user; same-restaurant cart items protected by composite constraints; immutable order snapshots; opaque OAuth access-token hashes, one-use PKCE authorization codes, and revocable sessions.
- **TTL:** normal preview confirmation 10 minutes; high-value confirmation 5 minutes. These application policy defaults are not externally mandated durations.
- **Implementation detail:** cart edits, high-value confirmation, and placement lock the cart before confirmation rows. Placement rechecks profile, address, catalogue prices, dietary/allergen fields, availability, and cart version inside the transaction. Manual stale/expired/cross-user checks and one simultaneous replay test passed; broader race stress testing remains outstanding.
- **Genie application flow:** the model-facing MCP allowlist excludes `place_order`. For ordinary totals, the authenticated app confirmation endpoint places the order via MCP. Above INR 2,000, the first app confirmation mints the additional high-value authorization and the second app action places the order via MCP using both IDs. Normal and high-value endpoint paths were exercised successfully; the generated-preview-to-frontend UX remains unverified because the frontend is not implemented.

## D9 — Deployment

- **Status:** Open; owner decision required after provider research.
- **Recommendation:** Container-portable frontend and backend plus managed PostgreSQL; keep app services independently deployable if hosting requires it. Verify public HTTPS MCP, streaming without response buffering, persistent database, background simulator reliability, free-tier quotas, cold starts, and secrets before selecting.
- **No provider selected:** Current platform pricing/limits change and should be compared only after owner chooses budget/account constraints.

## D10 — Ordinary profile budget semantics

- **Status:** Confirmed by owner on 2026-12-25.
- **Decision:** The profile budget remains a search preference that caps candidate dish unit prices. It is not a hard cap on cart or order total. The separate hard additional-confirmation threshold remains strictly above INR 2,000 and is evaluated against the actual cart total.
- **Reason:** Keep a normal discovery preference distinct from the required high-value safety confirmation. The backend still revalidates the high-value step during placement.
