# Development Plan

## Milestone 0 — Complete

Requirement extraction, ZIP schema and integrity checks, injection discovery, evaluator contract checklist, and initial risks are documented in `PROJECT_BRIEF.md`, `DATASET_ANALYSIS.md`, `REQUIREMENTS.md`, and `RISKS.md`.

## Milestone 1 - Architecture and technology decisions (complete)

### Deliverables prepared for review

- `ARCHITECTURE.md`: components, flows, data model, security boundaries, and deployment shape.
- `API_SPECIFICATION.md`: fixed evaluator contract and proposed REST/MCP schemas.
- `DECISIONS.md`: stack/architecture options and owner decision list.
- `DEVELOPMENT_PLAN.md`: this milestone sequence and acceptance criteria.

### Remaining deferred choices

1. Select the cloud inference/deployment provider after checking current platform capabilities and owner budget/account constraints. M7's first local development path is recorded in D5.
2. Select deployment after checking persistent database, streaming, and public MCP support against current owner accounts and budget.

Approved on 2026-12-23: Python 3.11+ + FastAPI/ASGI + official MCP Python SDK v2 + PostgreSQL + Next.js/TypeScript; one modular backend and one shared commerce policy/service layer; first-party OAuth with PKCE plus the evaluator bootstrap token; two-step high-value confirmation; ETA, availability, diet/allergen/spice, and cancellation defaults described in `DECISIONS.md`. This records design choices, not installed package versions or verified runtime compatibility.

### Acceptance criteria

- Owner approves stack and significant safety/security semantics.
- API/MCP contracts, schema, transaction boundaries, auth flow, policy matrix, ETA, availability and lifecycle are unambiguous enough to implement and test.
- Deployment topology is plausible within verified account and cost constraints; unresolved decisions are explicit.

## Milestone 2 — Project foundation and data ingestion (complete)

Installed the approved backend packages and, after owner approval, the Next.js frontend packages. Added the FastAPI foundation, dataset inspection/ingestion, PostgreSQL schema and migrations, commerce/auth/MCP/Genie backend, and initial Next.js chat/cart UI. Dataset validation passed; no persistent feature test suite has been installed. MCP Inspector and separate test tooling remain separate approvals.

The concrete table, constraint, transaction, OAuth-token, and confirmation proposal is in `ARCHITECTURE.md` and `DECISIONS.md` and has owner approval. Local PostgreSQL uses the official `postgres:18.7-bookworm` image, a named persistent volume, and loopback-only host port 5433 because port 5432 was occupied.

## Milestone 3 - Authentication and profiles (implementation complete; live route checks passed)

Implemented registration/login/logout, server-side sessions, profile/address ownership, exact evaluator token shape, audience-bound opaque tokens, DCR, authorization-code + PKCE S256, and OAuth discovery metadata. Live loopback HTTP checks passed for account/profile/session behaviour, address ownership, evaluator token, DCR, OAuth consent, PKCE verifier handling, code replay, and expiry rejection. Python compilation, OpenAPI generation, and `git diff --check` passed. The MCP endpoint and SDK-client verification were completed in Milestone 6. See `TESTING.md` for actual checks and limitations.
## Milestone 4 - Commerce API (implementation complete; live route checks passed)

Implemented authenticated restaurant search and menu retrieval, structured dietary/allergen eligibility, deterministic ETA, per-user single-restaurant cart operations, canonical totals, order previews, one-use and high-value confirmation, atomic order placement with snapshots, tracking/cancellation, and a controlled order status simulator. Live route checks are recorded in `TESTING.md`. The REST routes and shared service functions are the commerce foundation used by the Milestone 6 MCP adapters.

## Milestone 5 — Business rules and security (backend implementation and adversarial checks complete)

Shared services enforce dietary/allergen eligibility at cart mutation and order preview. Dataset ingestion rejects malformed or unsupported safety labels; unknown stored allergen labels fail closed for restricted users. The owner confirmed ordinary profile budget is a search preference and orders above INR 2,000 require a separate authenticated confirmation. Live MCP adversarial checks passed for those rules, closed venues, cross-user/stale/expired confirmations, replay races, and prompt-injection data at the backend boundary. Ambiguous-intent and multi-turn model tests remain for Milestone 7 when Genie exists. See `TESTING.md` and `REQUIREMENTS.md`.

## Milestone 6 — MCP server (implementation complete; SDK client checks passed)

Implemented authenticated stateless Streamable HTTP at `/mcp` with exactly eight typed tools calling the shared commerce and order services. An official Python SDK client verified OAuth protected-resource metadata, 401 for an unauthenticated initialize request, protocol initialization, tool discovery, structured responses, safe business refusals, and successful search/menu/cart/preview calls. MCP Inspector and a separate desktop client remain unverified. See `TESTING.md`.

## Milestone 7 — Genie agent

Implement the real MCP client and tool flow, multi-turn conversation persistence, bounded model tool loop, explicit preview/affirmation gate, SSE streaming, and tool traces. An initial backend slice is present in `agent.py` and `chat_routes.py`; PostgreSQL migration `0003_genie_agent` adds user-owned conversation state and a first-party MCP client record. The tool allowlist excludes `place_order`, and server-side confirmation routes perform placement through MCP only after two explicit confirmations for orders above INR 2,000.

Provider path: local Ollama, selected to meet the owner's $0 budget without sending diet/allergen conversation data to Google's unpaid API. Qwen3.5 4B (3.3 GB downloaded) is the configured default; `llama3.2:3b` remains installed as a smaller alternative. Synthetic local API checks produced the expected `search_restaurants` call in about 67 seconds, and with `think:false` in about 96 seconds. These are schema smoke checks, not a benchmark; `think:false` was slower in this sample. Llama 3.2 3B previously completed a search through MCP but hallucinated catalogue facts in its free-form response. Deterministic response grounding is implemented and a live post-grounding two-turn check passed. No package was installed.

Python compilation and OpenAPI generation passed after the adapter setting; migration `0003_genie_agent` is applied locally. Live Qwen checks passed for grounded contextual search/menu, a deterministic ambiguity clarification with no tool call, R023 catalogue injection with no address/cart mutation, and a model-driven preview that persisted pending state and emitted `preview_ready` without order placement. Normal and high-value confirmation endpoints passed with temporary data. M7 remains in progress: frontend confirmation UX, broader ambiguity/injection coverage, MCP Inspector, and the official intent evaluation are still outstanding.

## Milestone 8 — Frontend

The approved Next.js 16/React 19/TypeScript/ESLint/npm scaffold is installed. The first UI slice includes login/register, chat, streamed tool traces, cart quantity controls, saved preview state, normal/high-value confirmation, order status/cancellation, and a same-origin cookie/SSE proxy. Lint, build, and live proxy checks passed. A rendered responsive review remains outstanding because local headless browser GPU startup failed; do not call M8 complete before reviewing desktop/mobile rendering and keyboard/accessibility behaviour. Follow Part 15/15A and record findings.

## Milestone 9 — Evaluation

Run at least 25 (target all 40) actual intents end to end; measure success, constraints, tool calls, latency, cost; run adversarial coverage, report actual failures and methodology.

## Milestone 10 — Optional feature decision

Only after mandatory path is reliable, compare and select bonuses by score, time, and reliability.

## Milestone 11 — Deployment and final verification

Deploy, configure secrets, verify database persistence, public HTTPS MCP, stream behaviour, external client usage, and operational health. Document actual deployment and limitations.

## Milestone 12 — Walkthrough

Prepare the owner to explain architecture, protocol, confirmation invariants, policy, one actual evaluation failure, and observed remediation.

## Change control

The owner controls Git staging, commits, and pushes; no commit or push is made without explicit instruction. Do not claim work beyond documented and verified evidence.
