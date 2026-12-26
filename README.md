# Twiggy Genie

Twiggy Genie is a food-ordering project for the Accio Jobs / India AI Open challenge. The target system lets users order through compatible MCP clients or Twiggy's Genie chat, with one commerce backend enforcing the same account, dietary, allergen, availability, cart, and confirmation rules for both.

## Project status

The commerce backend, authenticated Streamable HTTP `/mcp` endpoint, and eight required tools are implemented. Milestone 7's current backend agent slice has live checks for grounded search/menu, ambiguity clarification, the R023 catalogue-injection case, model-driven preview, and normal/high-value confirmation. The model can use seven MCP tools; `place_order` is excluded and is called by backend code only after explicit confirmation. Milestone 8 has an initial Next.js chat/cart workspace, login/register flow, and same-origin streaming API proxy. The page builds and its proxy passed cookie and SSE checks; rendered responsive review and frontend confirmation UX remain in progress. MCP Inspector, a separate desktop client, and official intent evaluation have not been run.

## Planned architecture

- Python + FastAPI/ASGI for the modular backend.
- Official MCP Python SDK v2 for the Streamable HTTP server and the MCP client Genie uses.
- PostgreSQL for user-owned carts, orders, confirmations, and catalogue data.
- Next.js/TypeScript for Genie chat and cart UI.
- One shared policy/commerce layer; prompts are not the authority for business rules.

See [Architecture](ARCHITECTURE.md), [API and MCP draft](API_SPECIFICATION.md), [Requirements](REQUIREMENTS.md), and [Dataset analysis](DATASET_ANALYSIS.md).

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
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:11434'
$env:OLLAMA_MODEL = 'qwen3.5:4b'
& .\.venv\Scripts\python.exe -m uvicorn twiggy_genie.main:app --app-dir backend\app --reload
```

Genie development requires the local Ollama service at `127.0.0.1:11434` and the configured model to be present (`ollama list`). The selected development path uses no paid API and keeps chat/profile details on the same machine. Qwen3.5 4B is the default model; its 3.3 GB model files are not part of the Python dependency lock. Set `OLLAMA_MODEL=llama3.2:3b` to use the smaller model instead.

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

The implementation will be considered complete only after backend-enforced safety, the exact evaluator token contract, the eight MCP tools, a compatible-client check, the required confirmation flow, and at least 25 official intents are implemented and measured. Current checks are recorded in [Testing](TESTING.md); no contest task-success or cost results are claimed.
