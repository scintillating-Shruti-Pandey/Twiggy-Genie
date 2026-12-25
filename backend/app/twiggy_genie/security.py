"""Opaque sessions and bearer-token authentication shared by REST and MCP."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from fastapi import Depends, HTTPException, Request, status
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db_session
from .models import OAuthAccessToken, User, WebSession
from .settings import mcp_resource_url, oauth_issuer, secure_cookies

SESSION_COOKIE = "twiggy_session"
SESSION_SECONDS = 7 * 24 * 60 * 60
ACCESS_TOKEN_SECONDS = 60 * 60
MCP_SCOPE = "mcp"


@lru_cache(maxsize=1)
def password_hasher() -> PasswordHash:
    return PasswordHash.recommended()


def hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_secret() -> str:
    return secrets.token_urlsafe(32)


@lru_cache(maxsize=1)
def _dummy_password_hash() -> str:
    return password_hasher().hash(new_secret())


def verify_password(password: str, stored_hash: str | None) -> bool:
    """Verify credentials with comparable password-hash work for unknown users."""
    candidate = stored_hash or _dummy_password_hash()
    try:
        valid = password_hasher().verify(password, candidate)
    except Exception:
        return False
    return bool(stored_hash and valid)


def set_session_cookie(response, raw_session: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        raw_session,
        max_age=SESSION_SECONDS,
        httponly=True,
        secure=secure_cookies(),
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response) -> None:
    response.delete_cookie(
        SESSION_COOKIE,
        httponly=True,
        secure=secure_cookies(),
        samesite="lax",
        path="/",
    )


def create_web_session(db: Session, user_id) -> str:
    raw = new_secret()
    db.add(
        WebSession(
            session_hash=hash_secret(raw),
            user_id=user_id,
            expires_at=utc_now() + timedelta(seconds=SESSION_SECONDS),
        )
    )
    return raw


def get_current_user(
    request: Request,
    db: Session = Depends(get_db_session),
) -> User:
    authorization = request.headers.get("authorization", "")
    if authorization:
        scheme, _, raw = authorization.partition(" ")
        if scheme.lower() != "bearer" or not raw:
            raise HTTPException(status_code=401, detail="Invalid bearer credentials")
        token = db.scalar(
            select(OAuthAccessToken).where(
                OAuthAccessToken.token_hash == hash_secret(raw),
                OAuthAccessToken.audience == mcp_resource_url(),
                OAuthAccessToken.expires_at > utc_now(),
                OAuthAccessToken.revoked_at.is_(None),
            )
        )
        if token is None:
            raise HTTPException(status_code=401, detail="Invalid or expired access token")
        if MCP_SCOPE not in token.scopes.split():
            raise HTTPException(status_code=403, detail="Insufficient scope")
        user = db.get(User, token.user_id)
        if user is not None and user.is_active:
            return user
        raise HTTPException(status_code=401, detail="Account is unavailable")

    raw_session = request.cookies.get(SESSION_COOKIE)
    if raw_session:
        web_session = db.scalar(
            select(WebSession).where(
                WebSession.session_hash == hash_secret(raw_session),
                WebSession.expires_at > utc_now(),
                WebSession.revoked_at.is_(None),
            )
        )
        if web_session is not None:
            user = db.get(User, web_session.user_id)
            if user is not None and user.is_active:
                return user
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
        headers={
            "WWW-Authenticate": (
                f'Bearer resource_metadata="{oauth_issuer()}/.well-known/oauth-protected-resource", '
                f'scope="{MCP_SCOPE}"'
            )
        },
    )
