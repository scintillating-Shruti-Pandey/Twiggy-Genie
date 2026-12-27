# Deployment preparation: Vercel, Render, and Supabase

## Selected route

The selected $0 hosting candidate is Vercel Hobby for the Next.js frontend, Render Free for the FastAPI/MCP service, and Supabase Free for PostgreSQL. This configuration is prepared but not deployed or verified against hosted accounts. Free tiers can pause, sleep, impose quotas, or change their terms and limits. Vercel Hobby is restricted to personal or non-commercial use; confirm that this contest project qualifies before deploying there. See the links under [Current limitations](#current-limitations).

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
3. Render Free does not support a pre-deploy command. The start command therefore runs Alembic migrations before Uvicorn on each start. The migration command must succeed before the service starts.
4. Once deployed, check `https://<service>.onrender.com/health/ready` and expect `{"status":"ready"}`. Then verify `POST /api/eval/token` and authenticated MCP initialization/tool discovery over the public `/mcp` URL before sending that URL to any evaluator.

The status simulator runs in the API process. Keep one Render instance; multiple instances would run independent in-process simulators and the current rate limits are also process-local.

## 3. Deploy the frontend to Vercel

1. Import the repository into Vercel and set the project **Root Directory** to `frontend`.
2. Add `TWIGGY_BACKEND_URL` as a server-side environment variable, set to the Render origin without a trailing slash. Do not prefix it with `NEXT_PUBLIC_`; the existing catch-all API route uses it server-side and forwards `/api/*` requests, cookies, and streaming responses.
3. Deploy, then verify login, profile, chat streaming, and cart requests in the browser. The same-origin proxy avoids exposing a separate browser API origin. Independently verify MCP using the direct Render `/mcp` origin.

## Genie model status and privacy decision

The hosted backend cannot reach the development computer's Ollama service. This Blueprint deliberately leaves model-provider variables unset; the application default is local Ollama, so hosted Genie chat is not ready until a reachable inference provider is selected and configured. No real user conversation should be sent to Cloudflare Workers AI based only on the previous synthetic-data test approval. The owner must explicitly approve that data flow before it is enabled. Do not deploy the public chat as operational until the chosen model path has been configured and tested.

## Current limitations

- [Render Free](https://render.com/docs/free) services sleep when idle, have ephemeral filesystems, and are intended for testing/hobby use. The API can have a cold start. Supabase must hold all persistent database data.
- [Supabase Free](https://supabase.com/pricing) currently lists a 500 MB database allowance and may pause inactive projects. The database size and pause behaviour need checking in the live dashboard.
- [Vercel Hobby terms](https://vercel.com/legal/terms) say Hobby is only for personal or non-commercial use. Confirm contest eligibility before creating the deployment.
- Cloudflare Workers AI usage is metered beyond its free allocation. This deployment does not enable it. If later approved, confirm account plan, quota, and no-overage behaviour first.
- Deployment, public MCP compatibility, persistence after restart, Vercel streaming, OAuth metadata, and real Genie inference remain unverified until a deployment is actually made.

## Acceptance checks before sharing URLs

- `/health/ready` responds only when the hosted database is reachable.
- Migrations complete and the seeded catalogue has the verified local row counts.
- `POST /api/eval/token` returns a usable Bearer token.
- Public Streamable HTTP MCP initialization, tool discovery, and authenticated invocation work in MCP Inspector and another compatible client.
- User isolation, restrictions, and order-confirmation rules still hold through the public service.
- Browser login and same-origin streaming proxy work from the Vercel origin.
- Supabase data persists across Render sleep/restart and a new deployment.
- Genie uses only an explicitly approved model path; no API token is in the frontend bundle or repository.
