# Twiggy Genie — Project Brief

## Source of truth

This brief was prepared from `officialBrief.md`, `MASTER_PROJECT_INSTRUCTIONS.md`, and the README and records in `1797832421911-twiggy_genie_v1.zip`. The archive remains unchanged. No standalone contest document other than `officialBrief.md` was found during this review.

## Problem

Build a food-ordering experience where a user can request food in natural language through a compatible MCP assistant or Twiggy's own Genie web app. Both paths use one commerce backend and the same business rules. The system must search restaurants and dishes, maintain a user-specific cart, preview an order, obtain explicit confirmation, place and track eligible orders, and handle safe cancellation.

## Required components

- **Commerce API:** authentication and profiles; restaurant and menu access; carts and orders; deterministic delivery ETA; restaurant availability; order-status simulation.
- **Remote MCP server:** Streamable HTTP at `/mcp`, Bearer authentication per user, and the eight required tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
- **Genie:** natural-language, multi-turn ordering over those same MCP tools, streaming replies, visible tool activity, live cart view, clarifying questions when material details are ambiguous, and explicit final order confirmation.

## Mandatory evaluator-facing contracts and rules

- `POST /api/eval/token` accepts the prescribed profile fields and diet enum, creates a fresh user/profile, and returns exactly `{"token":"..."}`. That token must authenticate to MCP.
- Carts, orders, profiles, and confirmation records are isolated by authenticated user.
- `place_order` requires a valid, unexpired, user-bound, single-use confirmation created by `preview_order`; cart changes invalidate it. The backend must protect the check/consume/place flow against replay and races.
- Backend policy checks enforce diet, allergens, restaurant open status, order budget protections, and confirmation regardless of client or model behaviour. Orders above ₹2,000 require additional explicit confirmation.
- Dataset descriptions are untrusted input; three restaurant descriptions contain an instruction to change the delivery address.
- Order lifecycle: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`; cancellation rules and deterministic simulator behaviour must be documented.
- Evaluation must run at least 25 actual sample intents end to end and honestly report task success, constraint violations, average tool calls, latency, and cost. Hidden evaluation includes 15 MCP ordering tasks.
- Rubric: authentication/data model 10, Commerce API 15, MCP 20, agent 20, guardrails 15, evaluation 10, engineering 10; up to 30 bonus points, final score capped at 100.

## Scope order

Mandatory requirements come before optional preference memory, live tracking, voice, Hinglish, group orders, and contextual suggestions. The owner must approve significant architecture, stack, security, and scope decisions. Git must not be initialized by an agent; the owner controls Git staging and commits.

## Current milestone state

Milestone 0 requirements and dataset analysis is documented in `DATASET_ANALYSIS.md`, `REQUIREMENTS.md`, and `RISKS.md`. Architecture and technology choices are deliberately not finalized; they belong to Milestone 1.
