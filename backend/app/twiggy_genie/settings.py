"""Small environment-backed settings used by authentication routes."""

from __future__ import annotations

import os
import re
from urllib.parse import urlsplit


def oauth_issuer() -> str:
    """Canonical issuer URL, without a trailing slash."""
    default = os.getenv("RENDER_EXTERNAL_URL", "http://127.0.0.1:8000")
    value = os.getenv("OAUTH_ISSUER", default).rstrip("/")
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or not parts.netloc or parts.query or parts.fragment:
        raise RuntimeError("OAUTH_ISSUER must be an absolute HTTP(S) URL without query or fragment")
    if parts.scheme != "https" and parts.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("OAUTH_ISSUER must use HTTPS outside loopback development")
    return value


def mcp_resource_url() -> str:
    """Exact resource URI audience used by bearer tokens."""
    value = os.getenv("MCP_RESOURCE_URL", f"{oauth_issuer()}/mcp").rstrip("/")
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or not parts.netloc or parts.query or parts.fragment:
        raise RuntimeError("MCP_RESOURCE_URL must be an absolute HTTP(S) URL without query or fragment")
    if parts.scheme != "https" and parts.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("MCP_RESOURCE_URL must use HTTPS outside loopback development")
    return value


def secure_cookies() -> bool:
    """Return whether session and CSRF cookies require HTTPS."""
    configured = os.getenv("COOKIE_SECURE")
    if configured is not None:
        return configured.strip().lower() in {"1", "true", "yes"}
    return urlsplit(oauth_issuer()).scheme == "https"


def ollama_base_url() -> str:
    """Keep the first-party model adapter on loopback; never forward chat data remotely."""
    value = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    parts = urlsplit(value)
    if (
        parts.scheme != "http"
        or parts.hostname not in {"localhost", "127.0.0.1", "::1"}
        or parts.username is not None
        or parts.password is not None
        or parts.path not in {"", "/"}
        or parts.query
        or parts.fragment
    ):
        raise RuntimeError("OLLAMA_BASE_URL must be a loopback HTTP origin")
    return value


def ollama_model() -> str:
    value = os.getenv("OLLAMA_MODEL", "qwen3.5:4b").strip()
    if not value or len(value) > 120:
        raise RuntimeError("OLLAMA_MODEL must name a configured local model")
    return value


def genie_model_provider() -> str:
    """Select one explicit model provider; never fall back between providers."""
    value = os.getenv("GENIE_MODEL_PROVIDER", "ollama").strip().lower()
    if value not in {"ollama", "cloudflare-workers-ai"}:
        raise RuntimeError("GENIE_MODEL_PROVIDER must be ollama or cloudflare-workers-ai")
    return value


def cloudflare_account_id() -> str:
    """Return a validated Cloudflare account ID without exposing credentials."""
    value = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    if not re.fullmatch(r"[0-9a-fA-F]{32}", value):
        raise RuntimeError("CLOUDFLARE_ACCOUNT_ID must be a 32-character hexadecimal account ID")
    return value


def cloudflare_api_token() -> str:
    """Return the Workers AI API token only to the server-side provider adapter."""
    value = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    if not value or len(value) > 512 or any(char.isspace() for char in value):
        raise RuntimeError("CLOUDFLARE_API_TOKEN must be set to a valid API token")
    return value


def cloudflare_model() -> str:
    """Pin the prototype to its reviewed function-calling model."""
    return "@cf/google/gemma-4-26b-a4b-it"
