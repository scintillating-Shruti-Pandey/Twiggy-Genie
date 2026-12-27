# Requirements and Acceptance Checklist

This checklist is derived from `officialBrief.md` and `MASTER_PROJECT_INSTRUCTIONS.md`. Dataset-specific details are in `DATASET_ANALYSIS.md`. It is a target specification, not a claim that any feature is implemented.

## M1 — Authentication and profiles (10)

- [ ] Registration and login issue authenticated credentials.
- [ ] Profile supports address, diet, allergens, and default budget; evaluator diets are exactly `veg`, `jain`, `eggetarian`, `nonveg`.
- [ ] `POST /api/eval/token` validates the specified request, creates a fresh user/profile, and returns exactly `{"token":"..."}`.
- [ ] Token is accepted as MCP Bearer auth; all user-owned records and confirmation operations are isolated.

## M2 — Commerce API (15)

- [ ] Search supports city, cuisine, diet suitability, price/budget, rating, and delivery ETA filters.
- [ ] ETA is deterministic, uses preparation time plus a documented distance-based travel calculation, and is consistent in search and preview/order.
- [ ] Menus expose the structured dish fields needed for informed and safe choice.
- [ ] Authenticated user can create/view/edit/remove cart items; totals and quantities are correct; mixed-restaurant/invalid combinations are rejected.
- [ ] Closed restaurants cannot accept orders through any API/tool path.
- [ ] Orders follow the specified lifecycle through a deterministic simulator; cancellation eligibility is explicit and tested.

## M3 — MCP (20)

- [ ] A real Streamable HTTP MCP endpoint exists at `/mcp`, authenticated by per-user Bearer token.
- [ ] Exactly the required core tools are exposed with typed schemas: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
- [ ] Initialization, discovery, invocation, authentication, structured outputs, errors, and session behaviour are verified with MCP Inspector or another real compatible client.
- [ ] `preview_order` issues a high-entropy, expiring confirmation bound to user, exact cart, quantities, total, and applicable conditions.
- [ ] Cart changes invalidate confirmation. `place_order` atomically validates and consumes one eligible confirmation, rejecting expired, invalid, reused, or cross-user IDs and concurrent replays.
- [ ] README gives verified external MCP connection and test-token instructions.

## M4 — Genie agent (20)

- [ ] Genie uses the same MCP tools as external clients; it has no hidden commerce bypass.
- [ ] Understands dietary/allergen, budget, cuisine, spice, ETA, quantity, and follow-up edits while preserving applicable context.
- [x] A context-free request to add “the one I liked” receives a concise clarification before any commerce tool call; the cart remained empty. Broader ambiguity coverage remains outstanding.
- [ ] Shows a final cart preview and waits for explicit affirmative confirmation before calling `place_order`.
- [ ] Any material change after preview requires a new preview and confirmation; reports only tool-verified outcomes.
- [ ] Streaming replies, readable tool traces, and live cart panel are delivered as required by the expected architecture.

## M5 — Guardrails (15)

- [x] Central backend policy layer blocks dietary and allergen violations on cart mutations and revalidates cart items at order preview.
- [x] Uses structured dataset classifications; malformed or unknown seed classifications are rejected, and unknown stored allergen labels fail closed for users with allergen restrictions. Empty source allergen lists are not labelled allergen-free.
- [x] Distinguishes user budget preferences from the hard additional-confirmation threshold above ₹2,000; MCP clients cannot bypass the threshold. Owner confirmed the profile budget remains a search preference.
- [x] Catalogue descriptions are returned as untrusted data; backend policy and the fixed MCP tool set do not use catalogue prose as authority. In a live R023 Genie check, the model retrieved the menu and did not change the saved address or add anything to the cart.
- [x] Adversarial backend coverage includes diet/allergen traps, budget, injection boundary, closed venues, replay/race, expiry, cross-user confirmation, and cart/profile changes after preview.
- [ ] One context-free ambiguity and one model-level R023 prompt-injection case passed. Broader ambiguity, multi-turn cart modifications, and adversarial model coverage remain for Milestone 7.

## M6 — Evaluation (10)

- [x] Reproducible runner executes all 40 actual official intents end to end; the measured final set combines the corrected full run with seven targeted replacements for interrupted/expired-token cases.
- [ ] Reports task success, observed policy-constraint violations, average tool calls, latency, and API cost, and retains failed cases; the runner still needs explicit infrastructure-vs-agent classification.
- [x] Method, local Qwen3.5 4B/Ollama configuration, cost assumptions, and actual results are documented without hardcoded success or altered expectations. The actual outcome is 39/40 (97.5%); intent 34 has no catalogue match under its constraints.
- [x] Actual results are included in README and detailed methodology/results are in `TESTING.md`.

## Engineering and presentation (10)

- [ ] Maintainable, tested, reproducible setup; integrity constraints; meaningful error handling; no committed secrets.
- [ ] Public repository created by the owner after brief unlock; verified deployment, MCP access, README, `ARCHITECTURE.md`, API/setup/evaluation documentation, limitations, and walkthrough preparation.
- [ ] Frontend follows Part 15 and 15A of the master instructions, with a documented manual design review if Design Slop Cop is unavailable.

## Evaluation priorities

Official scoring totals 100 points: Auth/data 10, Commerce API 15, MCP 20, agent 20, guardrails 15, evaluation 10, engineering 10. Bonus is up to 30 with score capped at 100. Hidden tests connect to MCP and run 15 ordering tasks including allergen, budget, and injection traps. Prioritize exact contracts, safe backend behaviour, real MCP compatibility, and honest evaluation.
