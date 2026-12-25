# Twiggy Genie

Twiggy Genie is a food-ordering project for the Accio Jobs / India AI Open challenge. The target system lets users order through compatible MCP clients or Twiggy's Genie chat, with one commerce backend enforcing the same account, dietary, allergen, availability, cart, and confirmation rules for both.

## Project status

Milestones 0-2 are complete. Milestone 3 account/session and OAuth routes are implemented and have passed manual loopback HTTP flow checks. The `/mcp` endpoint/tools, commerce operations, agent, and frontend are not implemented yet. OAuth interoperability with a real MCP client and evaluation results are not available.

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
& .\.venv\Scripts\python.exe -m uvicorn twiggy_genie.main:app --app-dir backend\app --reload
```

These settings are for local loopback development only. For deployment, set the issuer and resource to their exact public HTTPS URLs and set `COOKIE_SECURE=true`. No additional package installation is needed for the current Milestone 3 code; it uses the already installed backend dependencies.

Local PostgreSQL 18.7 is running on `127.0.0.1:5433`; host port 5432 was already occupied by another local process. The official dataset archive is excluded from Git; the source URL is documented in `PROJECT_BRIEF.md` and `DATASET_ANALYSIS.md`.

Authentication routes include registration/login/logout, profile and address management, exact `POST /api/eval/token`, DCR, OAuth authorization with PKCE S256, and metadata discovery. The MCP resource endpoint and tool server are not implemented yet. OAuth flows passed manual loopback HTTP checks for consent, PKCE, and replay/expiry handling; they have not been verified with MCP Inspector or another real MCP client. See [Testing](TESTING.md) for actual checks.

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

The implementation will be considered complete only after backend-enforced safety, the exact evaluator token contract, all eight MCP tools, real-client MCP verification, the required confirmation flow, and at least 25 official intents are implemented and measured. This repository currently makes no security, deployment, or evaluation-success claims.
