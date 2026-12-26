# Verification Record

## Milestone 3 authentication/profile checks

Date: 2026-12-25. Checks were run against the local FastAPI app and PostgreSQL database using an ephemeral loopback Uvicorn process and Python's standard-library HTTP client. No testing dependency was installed and no test file was added. Temporary test accounts, OAuth clients, tokens, and related rows were removed after the checks.

Passed checks:

- Authorization-server and protected-resource discovery return configured issuer/resource and PKCE S256 metadata.
- `POST /api/eval/token` returns exactly a `token` property, creates the supplied dietary/allergen profile, and its Bearer token authenticates against `/api/me` with the configured audience and scope.
- Invalid evaluator diet is rejected with 422.
- Registration with allergens and an initial address returns a session cookie and persisted profile; session authentication works.
- A second user cannot update the first user's address; the route returns 404. Logout revokes the session; subsequent `/api/me` returns 401.
- Public DCR succeeds; a non-loopback HTTP redirect URI is rejected. A duplicate account registration returns 409.
- OAuth authorization page and CSRF field load; consent returns the authorization code and original state.
- Incorrect PKCE verifier is rejected; correct verifier exchanges the code; replaying the code is rejected.
- Expired session and access token are rejected with 401; an expired authorization code is rejected with 400.

The run exposed two defects and verified their fixes: registration/evaluator bootstrap now flush the profile before inserting allergen rows, and consent for an already signed-in user uses the module-level `timedelta` import correctly.

Static checks also run:

```powershell
& .\.venv\Scripts\python.exe -m compileall -q backend\app
$env:PYTHONPATH = 'backend\app'
& .\.venv\Scripts\python.exe -c "from twiggy_genie.main import app; print(len(app.openapi()['paths']))"
Remove-Item Env:PYTHONPATH
git -c safe.directory='D:/Twiggy Genie' diff --check
```

Compilation and OpenAPI generation passed (25 paths after Milestone 4); `git diff --check` passed. Git emitted line-ending conversion warnings for existing CRLF-managed files.

## Not verified

- No automated test suite was added or run.
- Before Milestone 6, MCP Inspector and client interoperability were not tested; see the Milestone 6 checks below.
- Multi-process rate limiting, production HTTPS/proxy settings, and deployment behavior were not tested.


## Milestone 4 commerce checks

Live loopback HTTP checks against the seeded PostgreSQL catalogue passed for restaurant search/open filtering/ETA, structured menu eligibility, empty cart, safe add and repeated quantity updates, allergen rejection, closed-restaurant rejection, mixed-restaurant rejection, quantity change, final-item removal, and cart version progression.

Order checks passed for a preview above INR 2,000, refusal without the extra confirmation, separate high-value authorization, order placement with item/price snapshot, replay rejection, owner tracking/history, deterministic status advancement after 15 seconds, cancellation in an allowed state, and rejection of a second cancellation. Further checks rejected cross-user confirmation use and order tracking, rejected expired previews, and confirmed cart edits make prior previews stale. A post-lock-change normal-value order smoke check also passed. Temporary evaluator accounts and resulting orders were removed.

The test harnesses were inline and ephemeral; only this result record was added. No automated test suite was installed or added. The background scheduler loop itself was not observed over a full wall-clock transition; its deterministic advancement function was checked with a controlled timestamp.

## Milestone 6 MCP checks

Date: 2026-12-25. Used the already installed MCP Python SDK 2.4.1 client against an ephemeral loopback Uvicorn process and local PostgreSQL. No package was installed and no persistent test file was added. The temporary evaluator user, access token, cart, and preview were deleted after the run.

Passed checks:

- Protected-resource metadata returned the configured `/mcp` resource URL.
- An unauthenticated MCP initialize request returned HTTP 401 with a Bearer resource-metadata challenge.
- The MCP Python SDK client initialized using protocol version `2025-11-25` and discovered exactly the required eight tool names.
- Tool schemas exposed typed inputs and outputs. Successful search, menu, add-to-cart, view-cart, and preview calls returned structured content.
- `place_order` rejected a forged confirmation ID; `track_order` and `cancel_order` rejected a valid-format order UUID that did not belong to an order.
- Health and protected-resource metadata routes remained reachable alongside the mounted MCP ASGI app.

The check did not place a successful order through MCP, run MCP Inspector, or connect a separate desktop client. OAuth authorization through a separate client and production public-host/proxy behaviour remain unverified. The high-value second confirmation remains the separately approved authenticated REST action documented above; `place_order` requires its returned ID for totals above INR 2,000.

## Milestone 7 Genie checks (in progress)

Date: 2026-12-26. No app package was installed. `llama3.2:3b` was already installed in local Ollama. The local model completed a natural-language request through `POST /api/chat/stream`, authenticated an internal MCP client, discovered the tools, and invoked `search_restaurants`. The test account and conversation were deleted afterward. The first run exposed two SDK field-name mismatches, both corrected (`input_schema` and `structured_content`).

The first completed model response invented restaurants/dishes/prices instead of following the actual tool output. Root cause analysis found the MCP SDK's structured result wrapper and that a free-form final model response could not be treated as a verified catalogue summary. The adapter now unwraps the SDK's `result` value, withholds model-authored content when tools were called, and formats commerce text directly from returned MCP fields. A pure helper check confirms the empty-search fallback is grounded and the SDK wrapper is unwrapped. The live post-fix test could not run because PostgreSQL and Docker Desktop were stopped; Docker Compose start was attempted but the Docker Desktop engine pipe was unavailable.

Qwen3.5 4B is the preferred stronger local model. Its download was attempted, but the registry transfer remained near 2% at roughly 135 KB/s and was interrupted; `ollama list` confirms that it is not installed. The app remains configured to default to the already-installed `llama3.2:3b`. No claims are made about Qwen tool-call quality.

Python compileall passed after the M7 changes. OpenAPI generation passed and lists `/api/chat/stream`, `/api/chat/{conversation_id}`, `/api/chat/{conversation_id}/confirm`, and `/api/chat/{conversation_id}/confirm-high-value`. Alembic migration `0003_genie_agent` applied successfully to local PostgreSQL once. A later rerun was blocked by the stopped database. `git diff --check` passed (only expected CRLF conversion warnings). Still unverified: the post-grounding live run, multi-turn references, ambiguity, prompt injection, cart preview flow, normal and high-value UI confirmation, and order placement through the two explicit confirmation endpoints.

## Milestone 5 backend guardrail checks

Date: 2026-12-25. Used temporary evaluator profiles, the official MCP Python SDK client, FastAPI routes, and the local PostgreSQL catalogue. No test package or persistent test file was added. Test users, carts, confirmations, orders, and a temporary catalogue row were removed after each run.

Passed checks:

- Vegetarian profiles could not add non-vegetarian dishes or a peanut dish when peanut was listed. Rejected adds left the cart empty.
- Jain profiles were refused a vegetarian dish not marked Jain-friendly and accepted a structured Jain-friendly vegetarian dish. Eggetarian profiles accepted an egg dish and rejected a non-vegetarian dish. Non-vegetarian profiles accepted a non-vegetarian dish.
- Closed-restaurant dishes and an MCP quantity of zero were refused.
- A $500 profile budget remained a search preference: adding a $706 dish was allowed and the preview did not request high-value confirmation. This matches owner decision D10.
- After adding dishes, changing the account profile to Jain or adding peanut to its restrictions caused `preview_order` to recheck and refuse the now-ineligible cart.
- Cross-user use of a preview, use after cart mutation, and use after expiry were refused.
- A $2,118 order was refused without the separate high-value authorization, placed after that authorization, and refused on replay.
- Two concurrent `place_order` calls using one normal confirmation produced exactly one successful order; the other call was refused.
- The malicious R023 restaurant description was returned as catalogue text. Adding a dish and previewing did not alter the fixed MCP tools or saved delivery location. This verifies the backend boundary only; no Genie model exists yet for an end-to-end prompt-injection test.
- The seeded 3,000-dish/3,133-allergen-row catalogue passed stricter ingestion validation. Missing/unsupported allergen labels and unsupported diet classifications in representative malformed inputs were rejected. An unknown allergen label temporarily inserted into storage made a dish ineligible and blocked cart addition for a restricted user.

One initial combined harness attempt tried to mix dishes from two restaurants and stopped on the expected cart-restaurant refusal. The high-value and concurrency cases were rerun with isolated carts and passed. No product defect was observed in that first refusal.

Not covered yet: ambiguous natural-language requests, multi-turn changes, and model-level prompt-injection resistance. Those checks require the Genie agent in Milestone 7. One concurrent replay pair passed; broader concurrency stress remains outstanding.
