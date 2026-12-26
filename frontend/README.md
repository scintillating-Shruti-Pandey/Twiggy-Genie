# Twiggy Genie frontend

The frontend is a Next.js App Router application with TypeScript. Browser API requests use the same-origin `/api/*` route handler, which forwards the session cookie and streams chat responses from FastAPI without buffering.

## Local development

The repository root Python environment and PostgreSQL database must already be configured. Start the FastAPI app at `http://127.0.0.1:8000`, then from this directory:

```powershell
Copy-Item .env.example .env.local
npm.cmd run dev
```

The backend target is server-only configuration. Do not rename it to a `NEXT_PUBLIC_*` variable or put an MCP token in the browser.

## Checks

```powershell
npm.cmd run lint
npm.cmd run build
```

The design tokens and review requirements are documented in the repository-root `FRONTEND_DESIGN.md`. See the root `README.md` for backend setup and project status.
