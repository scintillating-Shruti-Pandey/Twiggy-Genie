# Twiggy Genie

Twiggy Genie is a food-ordering project for the Accio Jobs / India AI Open challenge. The target system lets users order through compatible MCP clients or Twiggy's Genie chat, with one commerce backend enforcing the same account, dietary, allergen, availability, cart, and confirmation rules for both.

## Project status

The foundation and dataset ingestion milestone is complete. The backend has a minimal FastAPI process and liveness route, SQLAlchemy metadata, two Alembic migrations, and a PostgreSQL seed importer. Commerce operations, authentication, OAuth authorization, MCP tools, agent, and frontend are not implemented yet. No evaluation results are available.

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
& .\.venv\Scripts\python.exe -m uvicorn twiggy_genie.main:app --app-dir backend\app --reload
```

The current minimal route is `GET /health/live`. Local PostgreSQL 18.7 is running on `127.0.0.1:5433`; host port 5432 was already occupied by another local process. The official dataset archive is excluded from Git; the source URL is documented in `PROJECT_BRIEF.md` and `DATASET_ANALYSIS.md`.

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

The implementation will be considered complete only after backend-enforced safety, the exact evaluator token contract, all eight MCP tools, real-client MCP verification, the required confirmation flow, and at least 25 official intents are implemented and measured. This repository currently makes no compatibility, security, deployment, or evaluation-success claims.
