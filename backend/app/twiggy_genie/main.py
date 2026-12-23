"""ASGI application entry point for the Twiggy Genie backend."""

from fastapi import FastAPI

app = FastAPI(
    title="Twiggy Genie",
    version="0.1.0",
    description="Food ordering over a shared commerce API and MCP server.",
)


@app.get("/health/live", tags=["health"])
async def health_live() -> dict[str, str]:
    """Report that the application process is responding."""
    return {"status": "ok"}
