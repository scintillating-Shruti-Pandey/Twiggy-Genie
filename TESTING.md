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
- MCP Inspector and real MCP client interoperability were not tested; `/mcp` is not implemented yet.
- Multi-process rate limiting, production HTTPS/proxy settings, and deployment behavior were not tested.


## Milestone 4 commerce checks

Live loopback HTTP checks against the seeded PostgreSQL catalogue passed for restaurant search/open filtering/ETA, structured menu eligibility, empty cart, safe add and repeated quantity updates, allergen rejection, closed-restaurant rejection, mixed-restaurant rejection, quantity change, final-item removal, and cart version progression.

Order checks passed for a preview above INR 2,000, refusal without the extra confirmation, separate high-value authorization, order placement with item/price snapshot, replay rejection, owner tracking/history, deterministic status advancement after 15 seconds, cancellation in an allowed state, and rejection of a second cancellation. Further checks rejected cross-user confirmation use and order tracking, rejected expired previews, and confirmed cart edits make prior previews stale. A post-lock-change normal-value order smoke check also passed. Temporary evaluator accounts and resulting orders were removed.

The test harnesses were inline and ephemeral; only this result record was added. No automated test suite was installed or added. The background scheduler loop itself was not observed over a full wall-clock transition; its deterministic advancement function was checked with a controlled timestamp.
