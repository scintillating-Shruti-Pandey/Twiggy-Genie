# Development Plan

## Milestone 0 — Complete

Requirement extraction, ZIP schema and integrity checks, injection discovery, evaluator contract checklist, and initial risks are documented in `PROJECT_BRIEF.md`, `DATASET_ANALYSIS.md`, `REQUIREMENTS.md`, and `RISKS.md`.

## Milestone 1 — Architecture and technology decisions (current)

### Deliverables prepared for review

- `ARCHITECTURE.md`: components, flows, data model, security boundaries, and deployment shape.
- `API_SPECIFICATION.md`: fixed evaluator contract and proposed REST/MCP schemas.
- `DECISIONS.md`: stack/architecture options and owner decision list.
- `DEVELOPMENT_PLAN.md`: this milestone sequence and acceptance criteria.

### Owner decisions still needed

1. Select MCP authorization approach that supports current OAuth discovery guidance while preserving `/api/eval/token`.
2. Select agent/provider direction after stating account, cost, data privacy, or model preferences.
3. Approve high-value order confirmation protocol and ETA/address assumptions.
4. Approve availability, egg/Jain/allergen, and spice-zero policy interpretations.
5. Select deployment after current platform verification against budget and streaming/database requirements.

Approved on 2026-12-23: Python 3.11+ + FastAPI/ASGI + official MCP Python SDK v2 + PostgreSQL + Next.js/TypeScript, with one modular backend and one shared commerce policy/service layer. This records an architectural choice, not installed package versions or verified runtime compatibility.

### Acceptance criteria

- Owner approves stack and significant safety/security semantics.
- API/MCP contracts, schema, transaction boundaries, auth flow, policy matrix, ETA, availability and lifecycle are unambiguous enough to implement and test.
- Deployment topology is plausible within verified account and cost constraints; unresolved decisions are explicit.

## Milestone 2 — Project foundation and data ingestion

Only after Milestone 1 approval: create repository layout, environment/dependency lock, configuration, migrations/database connection, safe reproducible ingestion and schema validation; preserve source ZIP and stable IDs; test relational integrity and seeded counts. Do not add the app features all at once.

## Milestone 3 — Authentication and profiles

Implement registration/login, evaluator token contract, profile/address, MCP authentication and ownership isolation. Test exact request/response contract and cross-user access denial.

## Milestone 4 — Commerce API

Implement restaurant/menu search, ETA, carts, totals, availability, order snapshots and lifecycle.

## Milestone 5 — Business rules and security

Implement centralized diet/allergen/budget/availability checks, confirmation persistence and transactional replay/race protection, audit-safe errors and adversarial cases.

## Milestone 6 — MCP server

Expose and verify the eight exact tools over Streamable HTTP; test auth discovery, initialization, tool discovery/invocation, schemas, structured results, and Inspector/compatible client behaviour.

## Milestone 7 — Genie agent

Use the real MCP client and tools, add multi-turn state and clarification handling, bounded model tool loop, explicit preview/affirmation gate, streaming and trace instrumentation.

## Milestone 8 — Frontend

Build the reviewed cohesive chat/cart/order UI with accessible interactions and responsive layout. Follow Part 15/15A and record manual design review.

## Milestone 9 — Evaluation

Run at least 25 (target all 40) actual intents end to end; measure success, constraints, tool calls, latency, cost; run adversarial coverage, report actual failures and methodology.

## Milestone 10 — Optional feature decision

Only after mandatory path is reliable, compare and select bonuses by score, time, and reliability.

## Milestone 11 — Deployment and final verification

Deploy, configure secrets, verify database persistence, public HTTPS MCP, stream behaviour, external client usage, and operational health. Document actual deployment and limitations.

## Milestone 12 — Walkthrough

Prepare the owner to explain architecture, protocol, confirmation invariants, policy, one actual evaluation failure, and observed remediation.

## Change control

No Git initialization, install, deployment, or source-code implementation is included in this milestone. The owner controls Git staging/commit/push. Do not claim work beyond documented and verified evidence.
