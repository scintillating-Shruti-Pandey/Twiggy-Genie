"""ASGI application entry point for the Twiggy Genie backend."""

import asyncio
from contextlib import asynccontextmanager
from http import HTTPStatus

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .auth_routes import router as auth_router
from .chat_routes import router as chat_router
from .commerce_routes import router as commerce_router
from .db import make_engine
from .order_routes import router as order_router
from .order_simulator import run_order_simulator
from .mcp_server import create_mcp_server, transport_security_settings
from .oauth_routes import router as oauth_router

mcp_server = create_mcp_server()
mcp_transport_security, mcp_host = transport_security_settings()
mcp_http_app = mcp_server.streamable_http_app(
    streamable_http_path="/mcp",
    stateless_http=True,
    transport_security=mcp_transport_security,
    host=mcp_host,
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp_server.session_manager.run():
        simulator = asyncio.create_task(run_order_simulator(), name="twiggy-order-status-simulator")
        try:
            yield
        finally:
            simulator.cancel()
            try:
                await simulator
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title="Twiggy Genie",
    version="0.1.0",
    description="Food ordering over a shared commerce API and MCP server.",
    lifespan=lifespan,
)
app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(commerce_router)
app.include_router(order_router)
app.include_router(oauth_router)


@app.get("/health/live", tags=["health"])
async def health_live() -> dict[str, str]:
    """Report that the application process is responding."""
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
def health_ready() -> dict[str, str]:
    """Report readiness only when the configured PostgreSQL database responds."""
    try:
        with make_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail={"code": "database_unavailable", "message": "Database is not ready"}) from exc
    return {"status": "ready"}


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "invalid_request", "message": "Request validation failed"}},
    )


@app.exception_handler(HTTPException)
async def http_error_handler(request: Request, exc: HTTPException):
    if request.url.path.startswith("/oauth/"):
        detail = exc.detail if isinstance(exc.detail, dict) else {"error": "invalid_request"}
        return JSONResponse(status_code=exc.status_code, content=detail, headers=exc.headers)
    if isinstance(exc.detail, dict):
        code = str(exc.detail.get("code", "request_failed"))
        message = str(exc.detail.get("message", "Request could not be completed"))
    else:
        try:
            code = HTTPStatus(exc.status_code).name.lower()
        except ValueError:
            code = "request_failed"
        message = str(exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": code, "message": message}},
        headers=exc.headers,
    )


# Keep the catch-all MCP ASGI mount last so application routes remain reachable.
app.mount("/", mcp_http_app, name="mcp")
