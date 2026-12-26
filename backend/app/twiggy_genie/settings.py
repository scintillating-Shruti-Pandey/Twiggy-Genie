"""Small environment-backed settings used by authentication routes."""

from __future__ import annotations

import os
from urllib.parse import urlsplit


def oauth_issuer() -> str:
    """Canonical issuer URL, without a trailing slash."""
    value = os.getenv("OAUTH_ISSUER", "http://127.0.0.1:8000").rstrip("/")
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
    value = os.getenv("OLLAMA_MODEL", "llama3.2:3b").strip()
    if not value or len(value) > 120:
        raise RuntimeError("OLLAMA_MODEL must name a configured local model")
    return value
