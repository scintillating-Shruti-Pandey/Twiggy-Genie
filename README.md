# Twiggy Genie

Twiggy Genie is a food-ordering project for the Accio Jobs / India AI Open challenge. The target system lets users order through compatible MCP clients or Twiggy's Genie chat, with one commerce backend enforcing the same account, dietary, allergen, availability, cart, and confirmation rules for both.

## Project status

The commerce backend, authenticated Streamable HTTP `/mcp` endpoint, and eight required tools are implemented. Milestone 7 provides a bounded local-model agent over the same MCP tools; `place_order` is excluded from the model allowlist and backend code calls it only after explicit confirmation. Milestone 8's responsive Next.js chat/cart workspace, login/register flow, and same-origin streaming API proxy passed lint/build and manual desktop, tablet, mobile, keyboard, and confirmation-flow review. The latest fresh 40-intent Ollama run passed 35/40 with zero policy violations; five requests have no exact eligible catalogue match. See [Testing](TESTING.md) for methodology and results. MCP Inspector and a separate desktop client remain unverified.

## Planned architecture

- Python + FastAPI/ASGI for the modular backend.
- Official MCP Python SDK v2 for the Streamable HTTP server and the MCP client Genie uses.
- PostgreSQL for user-owned carts, orders, confirmations, and catalogue data.
- Next.js/TypeScript for Genie chat and cart UI.
- One shared policy/commerce layer; prompts are not the authority for business rules.

See [Architecture](ARCHITECTURE.md), [API and MCP draft](API_SPECIFICATION.md), [Requirements](REQUIREMENTS.md), and [Dataset analysis](DATASET_ANALYSIS.md).

## Deployment

The owner selected Vercel Hobby + Render Free + Supabase Free. The route is prepared but has not been deployed. See [Deployment](DEPLOYMENT.md) for account setup, safe database seeding, environment variables, limitations, and acceptance checks. Hosted Genie inference remains pending an explicit decision about processing real conversations with a cloud model.

## Local backend setup

Python 3.11+ is required by the MCP SDK. The current development machine has Python 3.12.4.

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r backend\requirements.lock.txt
```

The app reads configuration from process environment variables; it does not automatically load `.env`. In PowerShell, set the variables in the terminal where you will run the app. This reads the private database URL without printing it:

```powershell
$databaseUrlLine = Get-Content .env.db | Where-Object { $_.StartsWith('DATABASE_URL=') }
$env:DATABASE_URL = $databaseUrlLine.Substring('DATABASE_URL='.Length)
$env:OAUTH_ISSUER = 'http://127.0.0.1:8000'
$env:MCP_RESOURCE_URL = 'http://127.0.0.1:8000/mcp'
$env:COOKIE_SECURE = 'false'
$env:GENIE_MODEL_PROVIDER = 'ollama'
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:11434'
$env:OLLAMA_MODEL = 'qwen3.5:4b'
& .\.venv\Scripts\python.exe -m uvicorn twiggy_genie.main:app --app-dir backend\app --reload
```

Genie development requires the local Ollama service at `127.0.0.1:11434` and the configured model to be present (`ollama list`). The selected development path uses no paid API and keeps chat/profile details on the same machine. Qwen3.5 4B is the default model; its 3.3 GB model files are not part of the Python dependency lock. Set `OLLAMA_MODEL=llama3.2:3b` to use the smaller model instead.

### Cloudflare Workers AI

Cloudflare Workers AI is the selected provider for hosted Genie. The owner approved sending real conversations and profile details to it. Local development still defaults to Ollama; the backend never silently falls back between providers. The adapter pins model calls to `@cf/google/gemma-4-26b-a4b-it`, sends `store: false`, and includes no account or user identifier in model requests. Begin with the synthetic probe, then follow the deployment guide for bounded evaluation and live setup.

Cloudflare currently documents 10,000 free Neurons per day on the Workers Free plan; requests above that free allocation fail there. The Paid plan can bill above the free allocation. Keep the account on Workers Free and do not enable paid billing or prepaid AI credits for this $0 project. Check usage in the Cloudflare dashboard. [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/).

Create a Cloudflare API token scoped to the relevant account with only the `Workers AI - Read` and `Workers AI - Edit` permissions, then obtain the account ID. Cloudflare lists both permissions for its REST setup. [REST API setup](https://developers.cloudflare.com/workers-ai/get-started/rest-api/). Do not paste the token into the repo, chat, or command history. In the PowerShell session used to run the app, enter the account ID and load the token through a masked prompt:

```powershell
$env:GENIE_MODEL_PROVIDER = 'cloudflare-workers-ai'
$env:CLOUDFLARE_ACCOUNT_ID = Read-Host 'Cloudflare account ID'
$secureToken = Read-Host 'Cloudflare Workers AI API token' -AsSecureString
$tokenPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureToken)
try {
    $env:CLOUDFLARE_API_TOKEN = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($tokenPointer)
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($tokenPointer)
}
```

Before using the provider in Genie, run the two synthetic model-only probes from the repository root:

```powershell
& .\.venv\Scripts\python.exe backend\scripts\probe_cloudflare_model.py
```

The probe makes two real Workers AI requests with fictional restaurant IDs and tool schemas, invokes no commerce tools, and reports the selected tool calls and latency. Before running official intents against Cloudflare, review the two-call probe, account plan, and current quota; use a bounded subset first. To return to local inference in the same shell, set `$env:GENIE_MODEL_PROVIDER = 'ollama'`. Hosted environment setup is in [Deployment](DEPLOYMENT.md).

These settings are for local loopback development only. For deployment, set the issuer and resource to their exact public HTTPS URLs and set `COOKIE_SECURE=true`. The MCP transport restricts Host and Origin headers to the configured resource URL. No additional package installation is needed for the MCP server; the existing environment has the locked MCP SDK 2.4.1.

The Compose configuration exposes PostgreSQL 18.7 on `127.0.0.1:5433`; host port 5432 was already occupied by another local process. Start Docker Desktop and run `docker compose up -d db` before migrations or API checks. The official dataset archive is excluded from Git; the source URL is documented in `PROJECT_BRIEF.md` and `DATASET_ANALYSIS.md`.

For frontend development, start FastAPI and run `Copy-Item frontend\.env.example frontend\.env.local`, then `npm.cmd run dev` from `frontend`. `TWIGGY_BACKEND_URL` is server-only configuration used by the same-origin API proxy. Frontend packages are installed and locked in `frontend/package-lock.json`.

Authentication routes include registration/login/logout, profile and address management, exact `POST /api/eval/token`, DCR, OAuth authorization with PKCE S256, and metadata discovery. MCP clients connect to `http://127.0.0.1:8000/mcp` for local development, use OAuth discovery and explicit consent, and send the resulting Bearer token. The evaluator bootstrap token uses the same MCP verifier. For orders over INR 2,000, obtain the separate high-value confirmation through `POST /api/order-confirmations/{confirmation_id}/high-value` before calling `place_order` with both confirmation IDs. See [API and MCP](API_SPECIFICATION.md) and [Testing](TESTING.md) for the current tool contract and verified checks.

Database migrations are managed with Alembic from the `backend` directory. For a new setup, copy `.env.db.example` to `.env.db` and replace the placeholder with a random local password. This workspace has a generated password in `.env.db`, which is ignored by Git. Compose binds PostgreSQL to localhost and stores data in a named volume. To rerun migrations and ingestion:

```powershell
$databaseUrlLine = Get-Content ..\.env.db | Where-Object { $_.StartsWith('DATABASE_URL=') }
$env:DATABASE_URL = $databaseUrlLine.Substring('DATABASE_URL='.Length)
& ..\.venv\Scripts\python.exe -m alembic upgrade head
& ..\.venv\Scripts\python.exe scripts\seed_database.py --data-dir ..\data\local\dataset\twiggy_genie_v1
Remove-Item Env:DATABASE_URL
```

The seed importer uses ID-based upserts and replaces dish-allergen rows in a transaction. Do not commit `.env.db`.

To validate and safely extract the original ZIP without overwriting different local files, run:

```powershell
& .\.venv\Scripts\python.exe backend\scripts\inspect_dataset.py .\1797832421911-twiggy_genie_v1.zip --extract-to .\data\local\dataset
```

`data/local/` is ignored by Git. The ZIP remains unchanged.

## Safety and evaluation

The latest fresh full official-intent evaluation passed **35/40 (87.5%)**, with **0 policy-constraint violations**, **0.975 average tool calls**, **39.923 seconds average latency**, and **$0 API spend** on local Ollama. The five remaining failures are requests with no exact eligible catalogue match; the assistant left carts empty and created no previews. No orders were placed and cleanup errors were zero. Earlier 39/40 combined results are historical and superseded because their targeted runs did not apply the current strict named-dish check. This evaluation does not establish deployment readiness, MCP Inspector interoperability, or separate desktop-client interoperability. See [Testing](TESTING.md).

A separate owner-run five-intent Cloudflare subset exposed a named-dish mismatch in intent 5. A subsequent run blocked the substitute and returned a direct unavailable-item response with an empty cart and no preview. The exact requested Paneer Biryani is absent from the Pune catalogue, so that case cannot exercise high-value confirmation. Cloudflare cost was not measured. See [Testing](TESTING.md).
