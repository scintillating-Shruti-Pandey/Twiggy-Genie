# Deployment preparation: Vercel, Render, and Supabase

## Selected route

The selected $0 hosting route is Vercel Hobby for the Next.js frontend, Render Free for the FastAPI/MCP service, and Supabase Free for PostgreSQL, with Cloudflare Workers AI on Workers Free for hosted Genie inference. The owner confirmed this contest project is acceptable for Vercel Hobby use and approved sending real Genie conversations/profile details to Cloudflare. Supabase has been provisioned, migrated, and seeded with 120 restaurants, 3,000 dishes, and 3,133 dish-allergen rows. Render and Vercel are not deployed or verified. Free tiers can pause, sleep, impose quotas, or change their terms and limits. See the links under [Current limitations](#current-limitations).

The project owner creates the accounts and services. Never put database passwords, OAuth secrets, or model tokens in Git or chat. Enter secrets in the corresponding provider dashboard.

## 1. Create the Supabase database and seed the catalogue

1. Create a Supabase Free project and keep its database password private.
2. In the Supabase dashboard's **Connect** panel, copy a PostgreSQL connection string. Prefer a direct connection for the long-running Render service if its network supports IPv6; otherwise use the **Session pooler** string. Do not use the transaction pooler for this service without validating SQLAlchemy/Alembic compatibility. Supabase documents the connection modes and their network constraints in [Connect to Postgres](https://supabase.com/docs/guides/database/connecting-to-postgres).
3. Use the **Session pooler** connection string for this deployment. The Render instance attempted Supabase's direct IPv6 endpoint and failed with `Network is unreachable`; Supabase's shared Session pooler supports IPv4. Use the host, port, and username exactly as shown by Supabase (the Session pooler uses port `5432`). Replace `[YOUR-DATABASE-PASSWORD]` with the current password, percent-encoding any reserved characters in the password, then convert the prefix from `postgresql://` to `postgresql+psycopg://` for the project's driver. Keep the URL only in a local PowerShell process environment; do not save it to a tracked file or paste it into a command that enters shell history. Supabase documents the modes and password encoding in its [connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres).
4. From the repository root, run the existing migrations and seed script against that database. The secure prompt masks the URL while you type. This uses the repository's existing Python environment and local ignored dataset files:

   ```powershell
   $secureDbUrl = Read-Host 'Supabase PostgreSQL URL (postgresql+psycopg://...)' -AsSecureString
   $dbUrlPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureDbUrl)
   try {
       $env:DATABASE_URL = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($dbUrlPointer)
       Push-Location backend
       try {
           & ..\.venv\Scripts\python.exe -m alembic upgrade head
           if ($LASTEXITCODE -ne 0) { throw 'Database migration failed; stop here and inspect the error.' }
       } finally {
           Pop-Location
       }
       & .\.venv\Scripts\python.exe backend\scripts\seed_database.py
       if ($LASTEXITCODE -ne 0) { throw 'Dataset seeding failed; inspect the error before deploying.' }
   } finally {
       if ($dbUrlPointer -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($dbUrlPointer) }
       Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
       Remove-Variable secureDbUrl, dbUrlPointer -ErrorAction SilentlyContinue
   }
   ```

   The script defaults to `data/local/dataset/twiggy_genie_v1`, which is intentionally not committed. It upserts the catalogue and checks imported row counts. It does not delete existing restaurants or dishes that are absent from a later source file. Verify the command's reported counts against the local dataset review. Do not expose the database URL in terminal screenshots or logs.

## 2. Deploy the backend and MCP endpoint to Render

1. In Render, create a Blueprint from this repository and select the root `render.yaml`.
2. Before the first deployment, fill in the prompted environment variables in Render's dashboard:
   - `DATABASE_URL`: the Supabase Session pooler URL (port 5432) with the `postgresql+psycopg://` scheme. Do not use the direct `db.<project-ref>.supabase.co` URL for this Render service; Render cannot reach its IPv6 address.
   - `CLOUDFLARE_ACCOUNT_ID`: your Cloudflare account ID.
   - `CLOUDFLARE_API_TOKEN`: a server-side API token scoped to Workers AI. Create it in Cloudflare and enter it only in the Render dashboard. Never put it in Git, a frontend variable, or chat.
   The app derives `OAUTH_ISSUER` and `MCP_RESOURCE_URL` from Render's `RENDER_EXTERNAL_URL` automatically. If you later attach a custom domain, set `OAUTH_ISSUER` to its HTTPS origin and `MCP_RESOURCE_URL` to that origin plus `/mcp` in Render's dashboard.
3. Render Free does not support a pre-deploy command. The start command therefore runs Alembic migrations before Uvicorn on each start. The migration command must succeed before the service starts.
4. The owner deployed this service at `https://twiggy-genie-api-lbz8.onrender.com`; `/health/ready` returned `{"status":"ready"}`. Verify `POST /api/eval/token` and authenticated MCP initialization/tool discovery over the public `/mcp` URL before sending that URL to any evaluator.

The status simulator runs in the API process. Keep one Render instance; multiple instances would run independent in-process simulators and the current rate limits are also process-local.

## 3. Deploy the frontend to Vercel

1. Import the repository into Vercel and set the project **Root Directory** to `frontend`.
2. Add `TWIGGY_BACKEND_URL` as a server-side environment variable, set to `https://twiggy-genie-api-lbz8.onrender.com` without a trailing slash. Do not prefix it with `NEXT_PUBLIC_`; the existing catch-all API route uses it server-side and forwards `/api/*` requests, cookies, and streaming responses.
3. The owner reports Vercel Ready at `https://twiggy-genie-rose-omega.vercel.app`. Verify login, profile, chat streaming, and cart requests in the browser. The same-origin proxy avoids exposing a separate browser API origin. Independently verify MCP using the direct Render `/mcp` origin.

## Genie model and privacy decision

The hosted backend cannot reach the development computer's Ollama service. The owner approved sending real Genie conversations and profile details to Cloudflare Workers AI on 2026-12-27. The Blueprint therefore selects `cloudflare-workers-ai`; the API token remains server-side in Render and the adapter does not silently fall back to Ollama. The pinned Gemma 4 26B model is documented by Cloudflare as supporting function calling and zero data retention. [Model details](https://developers.cloudflare.com/ai/models/%40cf/google/gemma-4-26b-a4b-it/).

Keep the Cloudflare account on **Workers Free** and do not enable Workers Paid or prepaid AI Gateway credits. Cloudflare currently provides 10,000 Neurons/day at no charge on Free; when the daily allowance is exhausted, requests fail until it resets. The Paid plan can bill over the free allowance. Check usage in the dashboard. [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/), [quota errors](https://developers.cloudflare.com/workers-ai/platform/errors/).

The owner reran the synthetic two-call probe with a fresh scoped token; both search and menu tool-selection cases passed. Before opening real user traffic, verify the account is still on Workers Free and check the current Neuron quota, then exercise a small intent subset with fictional/evaluator accounts. Review tool traces, latency, quota usage, and account plan. Do not run the full 40-intent suite against Workers AI without checking the current Neuron balance; it could consume the daily free allowance.

## Current limitations

- [Render Free](https://render.com/docs/free) services sleep when idle, have ephemeral filesystems, and are intended for testing/hobby use. The API can have a cold start. Supabase must hold all persistent database data.
- [Supabase Free](https://supabase.com/pricing) currently lists a 500 MB database allowance and may pause inactive projects. The database size and pause behaviour need checking in the live dashboard.
- [Vercel Hobby terms](https://vercel.com/legal/terms) say Hobby is only for personal or non-commercial use. The owner has confirmed this project's Hobby use is acceptable.
- Cloudflare Workers AI has a free daily allowance, then requires a paid plan to continue; keep the account on Workers Free so over-quota inference fails instead of billing. The project does not add billing controls inside the app.
- Deployment, public MCP compatibility, persistence after restart, Vercel streaming, OAuth metadata, and real Genie inference remain unverified until a deployment is actually made.

## Acceptance checks before sharing URLs

- `/health/ready` responds only when the hosted database is reachable.
- Migrations complete and the seeded catalogue has the verified local row counts.
- `POST /api/eval/token` returns a usable Bearer token.
- Public Streamable HTTP MCP initialization, tool discovery, and authenticated invocation work in MCP Inspector and another compatible client.
- User isolation, restrictions, and order-confirmation rules still hold through the public service.
- Browser login and same-origin streaming proxy work from the Vercel origin.
- Supabase data persists across Render sleep/restart and a new deployment.
- Genie uses the explicitly approved Workers AI path; the API token stays in Render and is absent from the frontend bundle and repository.

## Browser issue and source remediation

The owner-provided Vercel screenshot shows a chat request reaching the backend/MCP but failing: the model supplied `vegetarian` instead of the exact MCP diet enum `veg`, and a later search failed because the account profile city `Ayodhya` has no seeded restaurant coordinates. This confirms the request path is reachable but does not establish a successful search or complete streaming behaviour.

Source remediation is now in the working tree: profile cities are validated against seeded restaurant cities; signup uses the six catalogue cities; and Genie normalizes clear diet aliases before calling the unchanged MCP contract. Deploy the updated source to both services, then create a new account with a supported delivery city such as Bengaluru and retry a restaurant search. Existing profile data is not automatically rewritten. No application tests were run for this remediation.

The next owner-provided screenshot showed the Genie response listing three examples for eight search results, a bulk-add request spanning restaurants, and difficulty reaching the composer during streaming. The working tree now shows up to eight restaurant/dish options with a count, keeps the composer outside the message list's scroll area, and asks the user to pick one restaurant for a multi-restaurant bulk-add request. These updates are not live until redeployed and have not yet been application-tested.

The owner then replied with “tadka express” and the UI showed a generic failed-turn notice. The exact cause is unknown from the screenshot. Genie now resolves unique restaurant names from the preceding search result and uses `get_menu` over MCP directly for that follow-up. This source change is not yet deployed or tested.

The latest screenshot confirms that one Jeera Rice was successfully added to the Tadka Express 33 cart at INR 231. The following “show me all from tadka express” request failed, and a retry was rejected while the conversation lease was active. Source now matches a restaurant name inside a sentence, returns all eligible menu dishes through `get_menu`, and prevents duplicate chat sends from the same page. The cart now has a Review order button that calls MCP `preview_order`. Deploy and verify this path; the preview must still receive explicit confirmation before placement, and totals above INR 2,000 need a second confirmation.

The owner then requested Paneer Butter Masala and saw a generic add-tool error. Local dataset rows for that restaurant mark the Paneer Butter Masala variants vegetarian and Jain-friendly, but the screenshot does not show the attempted dish ID or backend refusal code, and hosted rows have not been queried. Genie now distinguishes “show” from “add”, selects only an exact eligible menu dish, and exposes structured add errors in its reply. Verify the actual tool arguments and refusal reason after deployment; do not weaken the backend Jain checks.
