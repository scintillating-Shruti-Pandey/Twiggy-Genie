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
| Python + FastAPI + MCP Python SDK | Existing owner preference; one language for API, policy, ingestion, and MCP; SDK provides typed tool schemas, HTTP server/client, and FastAPI/Starlette integration. | Python/Node ecosystem split with Next.js; provider tool-call APIs differ; async correctness requires discipline. | Preferred pending owner approval. |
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

- **Status:** Open; owner decision required.
- **Context:** Contest mandates per-user Bearer token and fixed `/api/eval/token` contract. Current MCP HTTP authorization guidance describes OAuth 2.1 access tokens and requires protected-resource metadata for servers supporting authorization. The Python SDK describes the MCP server as OAuth resource server and expects a trusted issuer.
- **Recommendation:** Implement standards-based resource-server validation and discovery for public external clients, while ensuring the exact evaluator bootstrap endpoint issues a token accepted by the same verifier and bound to the MCP audience. Decide whether to build a small OAuth authorization server or use an existing provider. Avoid a second weaker auth path at `/mcp`.
- **Trade-off:** More work and setup than a custom shared-secret/JWT-only demo. The evaluator's fixed bootstrap route must coexist with compliant public-client discovery.
- **Approval needed:** Choose build/host OAuth authorization versus a documented evaluator Bearer compatibility mode, if technically accepted by the contest.
- **Sources:** [MCP authorization specification](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization); [Python SDK authorization overview](https://py.sdk.modelcontextprotocol.io/run/authorization/); [MCP security best practices](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices).

## D5 — Model provider and agent runtime

- **Status:** Open; owner decision required.
- **Recommendation:** Keep provider/model selection explicit in configuration; define a small provider adapter and bounded orchestration. Use a conventional tool-calling API/SDK, stream user-visible output, cap tool steps, and keep confirmation state in backend/UI code. No silent provider fallback.
- **Trade-off:** An abstraction costs maintenance and can hide provider-specific features; a single provider is simpler but adds lock-in and cost/availability risk. Compare candidate providers using actual budget, tool-calling, streaming, data-retention, geographic, and free-credit constraints before selecting.
- **Evidence:** [Vercel AI SDK](https://vercel.com/docs/ai-sdk) documents provider abstraction, tool calling and streaming as one TS option, but it does not settle the Python-provider choice. No model benchmark was performed and no provider has been selected.

## D6 — Frontend choice

- **Status:** Approved by owner on 2026-12-23.
- **Recommendation:** Next.js/React with TypeScript. The page is interactive chat/cart UI; Next.js provides app routing and streaming-capable server/client components. Could use plain React/Vite for less framework surface, but then chat backend and routing need separate decisions.
- **Evidence:** [Next.js App Router](https://nextjs.org/docs/app) and [deployment requirements](https://nextjs.org/docs/app/guides/deploying-to-platforms) describe its routing model and requirement for an unbuffered streaming-capable deployment for streaming behaviour. No host is selected.

## D7 — ETA, availability, and policy semantics

- **Status:** Open; owner decisions required.
- **ETA:** Haversine distance from restaurant coordinates to saved user coordinates, with a deterministic documented conversion to minutes plus dataset `prep_minutes`; no real-world accuracy claim. Need decide address coordinate source and speed/rounding.
- **Availability:** Treat `is_open=false` as unavailable. Need decide whether `open_hours` should be evaluated in India local time as well, and how to reconcile static flag.
- **Diet:** Enforce `veg_type` as structured data; treat egg as not vegetarian and eligible for eggetarian. Enforce Jain only when `jain_friendly=true`. Confirm this interpretation.
- **Allergens:** Block listed allergen matches. Empty list means no allergen listed in source, not proven absence; decide whether that suffices for evaluator ordering or should block when user has any allergen (conservative but may reject most choices).
- **Spice:** Preserve 0–5 values; assume 0 means zero/mild only if confirmed by owner or contest author.

## D8 — Data model and confirmation

- **Status:** Proposed; details subject to schema review.
- **Recommendation:** Normalized PostgreSQL tables for users/profile/address, restaurant/dish, cart/cart item, order/order item, confirmation, and status history. Confirmation secret stored hashed; user/cart-bound; expiry; single-use; conditional atomic consumption and order creation.
- **Trade-off:** More tables than a document store, but constraints and auditability match the critical invariants.

## D9 — Deployment

- **Status:** Open; owner decision required after provider research.
- **Recommendation:** Container-portable frontend and backend plus managed PostgreSQL; keep app services independently deployable if hosting requires it. Verify public HTTPS MCP, streaming without response buffering, persistent database, background simulator reliability, free-tier quotas, cold starts, and secrets before selecting.
- **No provider selected:** Current platform pricing/limits change and should be compared only after owner chooses budget/account constraints.
