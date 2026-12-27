# Deployment preparation: Vercel, Render, and Supabase

## Selected route

The selected $0 hosting route is Vercel Hobby for the Next.js frontend, Render Free for the FastAPI/MCP service, and Supabase Free for PostgreSQL, with Cloudflare Workers AI on Workers Free for hosted Genie inference. The owner confirmed this contest project is acceptable for Vercel Hobby use and approved sending real Genie conversations/profile details to Cloudflare. This configuration is prepared but not deployed or verified against hosted accounts. Free tiers can pause, sleep, impose quotas, or change their terms and limits. See the links under [Current limitations](#current-limitations).

The project owner creates the accounts and services. Never put database passwords, OAuth secrets, or model tokens in Git or chat. Enter secrets in the corresponding provider dashboard.

## 1. Create the Supabase database and seed the catalogue

1. Create a Supabase Free project and keep its database password private.
2. In the Supabase dashboard's **Connect** panel, copy a PostgreSQL connection string. Prefer a direct connection for the long-running Render service if its network supports IPv6; otherwise use the **Session pooler** string. Do not use the transaction pooler for this service without validating SQLAlchemy/Alembic compatibility. Supabase documents the connection modes and their network constraints in [Connect to Postgres](https://supabase.com/docs/guides/database/connecting-to-postgres).
3. Use the connection string only in a local PowerShell process environment. Its SQLAlchemy URL must use the `postgresql+psycopg://` scheme. Do not save it to a tracked file or paste it into a command that will enter shell history.
4. From the repository root, run the existing migrations and seed script against that database. This uses the repository's already-installed Python environment and local ignored dataset files:

   ```powershell
   $env:DATABASE_URL = Read-Host 'Supabase PostgreSQL URL (postgresql+psycopg://...)'
   & .\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
   & .\.venv\Scripts\python.exe backend\scripts\seed_database.py
   Remove-Item Env:DATABASE_URL
   ```

   The script defaults to `data/local/dataset/twiggy_genie_v1`, which is intentionally not committed. It upserts the catalogue and checks imported row counts. It does not delete existing restaurants or dishes that are absent from a later source file. Verify the command's reported counts against the local dataset review. Do not expose the database URL in terminal screenshots or logs.

## 2. Deploy the backend and MCP endpoint to Render

1. In Render, create a Blueprint from this repository and select the root `render.yaml`.
2. Before the first deployment, fill in the prompted environment variables in Render's dashboard:
   - `DATABASE_URL`: the same Supabase URL used for seeding, with the `postgresql+psycopg://` scheme.
   - `OAUTH_ISSUER`: the final public HTTPS origin of this Render service, with no trailing slash, for example `https://<service>.onrender.com`.
   - `MCP_RESOURCE_URL`: that exact origin plus `/mcp`.
   - `CLOUDFLARE_ACCOUNT_ID`: your Cloudflare account ID.
   - `CLOUDFLARE_API_TOKEN`: a server-side API token scoped to Workers AI. Create it in Cloudflare and enter it only in the Render dashboard. Never put it in Git, a frontend variable, or chat.
3. Render Free does not support a pre-deploy command. The start command therefore runs Alembic migrations before Uvicorn on each start. The migration command must succeed before the service starts.
4. Once deployed, check `https://<service>.onrender.com/health/ready` and expect `{"status":"ready"}`. Then verify `POST /api/eval/token` and authenticated MCP initialization/tool discovery over the public `/mcp` URL before sending that URL to any evaluator.

The status simulator runs in the API process. Keep one Render instance; multiple instances would run independent in-process simulators and the current rate limits are also process-local.

## 3. Deploy the frontend to Vercel

1. Import the repository into Vercel and set the project **Root Directory** to `frontend`.
2. Add `TWIGGY_BACKEND_URL` as a server-side environment variable, set to the Render origin without a trailing slash. Do not prefix it with `NEXT_PUBLIC_`; the existing catch-all API route uses it server-side and forwards `/api/*` requests, cookies, and streaming responses.
3. Deploy, then verify login, profile, chat streaming, and cart requests in the browser. The same-origin proxy avoids exposing a separate browser API origin. Independently verify MCP using the direct Render `/mcp` origin.

## Genie model and privacy decision

The hosted backend cannot reach the development computer's Ollama service. The owner approved sending real Genie conversations and profile details to Cloudflare Workers AI on 2026-12-27. The Blueprint therefore selects `cloudflare-workers-ai`; the API token remains server-side in Render and the adapter does not silently fall back to Ollama. The pinned Gemma 4 26B model is documented by Cloudflare as supporting function calling and zero data retention. [Model details](https://developers.cloudflare.com/ai/models/%40cf/google/gemma-4-26b-a4b-it/).

Keep the Cloudflare account on **Workers Free** and do not enable Workers Paid or prepaid AI Gateway credits. Cloudflare currently provides 10,000 Neurons/day at no charge on Free; when the daily allowance is exhausted, requests fail until it resets. The Paid plan can bill over the free allowance. Check usage in the dashboard. [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/), [quota errors](https://developers.cloudflare.com/workers-ai/platform/errors/).

Before deploying real user traffic, rerun the existing synthetic two-call probe after creating a fresh scoped token, then exercise a small approved intent subset with fictional/evaluator accounts. Review tool traces, latency, quota usage, and account plan. Do not run the full 40-intent suite against Workers AI without checking the current Neuron balance; that suite previously used much more model latency locally and could consume the daily free allowance.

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
