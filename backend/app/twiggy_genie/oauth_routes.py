"""OAuth authorization-code + PKCE and strict public-client DCR endpoints."""

from __future__ import annotations

import html
import json
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import UUID

from authlib.oauth2.rfc7636 import CodeChallenge
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db_session
from .models import OAuthAccessToken, OAuthAuthorizationCode, OAuthClient, OAuthRedirectURI, User, WebSession
from .rate_limit import allow_attempt
from .security import ACCESS_TOKEN_SECONDS, MCP_SCOPE, SESSION_COOKIE, hash_secret, new_secret, set_session_cookie, utc_now, verify_password
from .settings import mcp_resource_url, oauth_issuer, secure_cookies

router = APIRouter(tags=["OAuth authorization"])
AUTH_CODE_SECONDS = 5 * 60
CSRF_COOKIE = "twiggy_oauth_csrf"
_S256 = CodeChallenge().CODE_CHALLENGE_METHODS["S256"]
_challenge_pattern = re.compile(r"^[A-Za-z0-9_-]{43}$")
_verifier_pattern = re.compile(r"^[A-Za-z0-9._~-]{43,128}$")


class ClientRegistration(BaseModel):
    client_name: str = Field(min_length=1, max_length=120)
    redirect_uris: list[str] = Field(min_length=1, max_length=10)
    grant_types: list[str] = Field(default_factory=lambda: ["authorization_code"], min_length=1, max_length=1)
    response_types: list[str] = Field(default_factory=lambda: ["code"], min_length=1, max_length=1)
    token_endpoint_auth_method: str = "none"
    application_type: str | None = None

    @field_validator("client_name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("client_name must not be empty")
        return value

    @model_validator(mode="after")
    def validate_grants(self):
        if self.grant_types != ["authorization_code"]:
            raise ValueError("only the authorization_code grant is supported")
        if self.response_types != ["code"]:
            raise ValueError("only the code response type is supported")
        if self.token_endpoint_auth_method != "none":
            raise ValueError("public clients must use token_endpoint_auth_method=none")
        inferred = "native" if any(urlsplit(uri).scheme == "http" for uri in self.redirect_uris) else "web"
        if self.application_type is None:
            self.application_type = inferred
        if self.application_type not in {"native", "web"}:
            raise ValueError("application_type must be native or web")
        if len(set(self.redirect_uris)) != len(self.redirect_uris):
            raise ValueError("redirect_uris must be unique")
        for uri in self.redirect_uris:
            if len(uri) > 2048:
                raise ValueError("redirect URI is too long")
            validate_redirect_uri(uri, self.application_type)
        return self


def validate_redirect_uri(value: str, application_type: str) -> None:
    parts = urlsplit(value)
    try:
        _ = parts.port
    except ValueError as exc:
        raise ValueError("redirect URI port is invalid") from exc
    if not value or parts.fragment or parts.username is not None or parts.password is not None:
        raise ValueError("redirect URI is invalid")
    if "*" in value:
        raise ValueError("wildcards are not allowed in redirect URIs")
    if parts.scheme == "https" and parts.hostname:
        return
    if parts.scheme == "http" and application_type == "native" and parts.hostname in {"127.0.0.1", "localhost", "::1"}:
        try:
            if parts.port is not None:
                return
        except ValueError as exc:
            raise ValueError("redirect URI port is invalid") from exc
    raise ValueError("redirect URI must use HTTPS, or HTTP on a native loopback address")


_dcr_lock = threading.Lock()
_dcr_requests: dict[str, deque[float]] = defaultdict(deque)


def allow_registration(request: Request) -> bool:
    """Single-process registration throttle; reverse proxies must set trusted peer IPs."""
    address = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _dcr_lock:
        events = _dcr_requests[address]
        while events and now - events[0] > 600:
            events.popleft()
        if len(events) >= 30:
            return False
        events.append(now)
    return True


def client_redirects(db: Session, client_id: str) -> list[str]:
    return db.scalars(
        select(OAuthRedirectURI.redirect_uri)
        .where(OAuthRedirectURI.client_id == client_id)
        .order_by(OAuthRedirectURI.redirect_uri)
    ).all()


@router.get("/.well-known/oauth-authorization-server")
def authorization_server_metadata():
    issuer = oauth_issuer()
    return {
        "issuer": issuer,
        "authorization_endpoint": f"{issuer}/oauth/authorize",
        "token_endpoint": f"{issuer}/oauth/token",
        "registration_endpoint": f"{issuer}/oauth/register",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code"],
        "token_endpoint_auth_methods_supported": ["none"],
        "code_challenge_methods_supported": ["S256"],
        "scopes_supported": [MCP_SCOPE],
        "authorization_response_iss_parameter_supported": True,
        "resource_parameter_supported": True,
    }


def protected_resource_metadata():
    return {
        "resource": mcp_resource_url(),
        "authorization_servers": [oauth_issuer()],
        "bearer_methods_supported": ["header"],
        "scopes_supported": [MCP_SCOPE],
    }


@router.get("/.well-known/oauth-protected-resource")
def protected_resource_root():
    return protected_resource_metadata()


@router.get("/.well-known/oauth-protected-resource/mcp")
def protected_resource_mcp():
    return protected_resource_metadata()


@router.post("/oauth/register", status_code=status.HTTP_201_CREATED)
async def register_client(request: Request, db: Session = Depends(get_db_session)):
    if not allow_registration(request):
        return JSONResponse({"error": "rate_limited"}, status_code=429, headers={"Retry-After": "600"})
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        return JSONResponse({"error": "invalid_request"}, status_code=400)
    try:
        body = await request.body()
        if len(body) > 16384:
            return JSONResponse({"error": "invalid_client_metadata"}, status_code=400)
        raw = json.loads(body)
        client_data = ClientRegistration.model_validate(raw)
    except (ValueError, ValidationError):
        return JSONResponse({"error": "invalid_client_metadata"}, status_code=400)

    client_id = new_secret()
    metadata = client_data.model_dump(mode="json")
    client = OAuthClient(id=client_id, client_name=client_data.client_name, metadata_json=metadata)
    db.add(client)
    db.add_all(OAuthRedirectURI(client_id=client_id, redirect_uri=uri) for uri in client_data.redirect_uris)
    db.commit()
    return {
        "client_id": client_id,
        "client_id_issued_at": int(time.time()),
        "client_name": client_data.client_name,
        "redirect_uris": client_data.redirect_uris,
        "grant_types": client_data.grant_types,
        "response_types": client_data.response_types,
        "token_endpoint_auth_method": "none",
        "application_type": client_data.application_type,
    }


def validate_authorization_params(params: dict[str, str], db: Session) -> tuple[OAuthClient, str, str, str, str]:
    if params.get("response_type") != "code":
        raise ValueError("unsupported_response_type")
    client_id = params.get("client_id", "")
    client = db.get(OAuthClient, client_id) if client_id else None
    if client is None or client_id == "twiggy-evaluator":
        raise ValueError("unauthorized_client")
    redirect_uri = params.get("redirect_uri", "")
    if not redirect_uri or redirect_uri not in client_redirects(db, client_id):
        raise ValueError("invalid_redirect_uri")
    resource = params.get("resource", "")
    if resource != mcp_resource_url():
        raise ValueError("invalid_target")
    method = params.get("code_challenge_method", "")
    challenge = params.get("code_challenge", "")
    if method != "S256" or not _challenge_pattern.fullmatch(challenge):
        raise ValueError("invalid_request")
    scope = params.get("scope", MCP_SCOPE)
    scopes = set(scope.split())
    if not scopes or scopes != {MCP_SCOPE}:
        raise ValueError("invalid_scope")
    state = params.get("state", "")
    if len(state) > 512:
        raise ValueError("invalid_request")
    return client, redirect_uri, resource, challenge, scope


def _oauth_params(params) -> dict[str, str]:
    return {key: params.get(key, "") for key in (
        "response_type", "client_id", "redirect_uri", "state", "scope", "code_challenge", "code_challenge_method", "resource"
    )}


def _csrf_token() -> str:
    return secrets.token_urlsafe(32)


def _set_csrf(response, value: str) -> None:
    response.set_cookie(CSRF_COOKIE, value, max_age=600, httponly=True, secure=secure_cookies(), samesite="strict", path="/oauth/authorize")


def _hidden_fields(params: dict[str, str], csrf: str) -> str:
    fields = "".join(
        f'<input type="hidden" name="{html.escape(name, quote=True)}" value="{html.escape(value, quote=True)}">'
        for name, value in params.items()
    )
    return fields + f'<input type="hidden" name="csrf" value="{html.escape(csrf, quote=True)}">'


def _authorization_page(client_name: str, params: dict[str, str], csrf: str, *, logged_in: bool, error: str | None = None) -> str:
    name = html.escape(client_name)
    note = f"<p>{html.escape(error)}</p>" if error else ""
    credentials = "" if logged_in else (
        '<label>Email <input name="email" type="email" autocomplete="username" required></label>'
        '<label>Password <input name="password" type="password" autocomplete="current-password" required></label>'
    )
    button_label = "Allow access" if logged_in else "Sign in and allow access"
    body = (
        "<!doctype html><html lang=\"en\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>Authorize Twiggy Genie</title><main><h1>Authorize {name}</h1>"
        f"{note}<p>This client requests access to your Twiggy Genie account to use food-ordering tools.</p>"
        f"<form method=\"post\" action=\"/oauth/authorize\">{_hidden_fields(params, csrf)}{credentials}"
        f"<button name=\"approve\" value=\"yes\">{button_label}</button>"
        "<button name=\"approve\" value=\"no\">Cancel</button></form></main></html>"
    )
    return body


def _session_user(request: Request, db: Session) -> User | None:
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        return None
    row = db.scalar(
        select(WebSession).where(
            WebSession.session_hash == hash_secret(raw),
            WebSession.expires_at > utc_now(),
            WebSession.revoked_at.is_(None),
        )
    )
    if row is None:
        return None
    user = db.get(User, row.user_id)
    return user if user is not None and user.is_active else None


@router.get("/oauth/authorize", response_class=HTMLResponse)
def authorization_page(request: Request, db: Session = Depends(get_db_session)):
    if any(len(request.query_params.getlist(name)) != 1 for name in request.query_params.keys()):
        raise HTTPException(status_code=400, detail={"error": "invalid_request"})
    params = _oauth_params(request.query_params)
    try:
        client, _, _, _, _ = validate_authorization_params(params, db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error": str(exc)}) from exc
    csrf = _csrf_token()
    response = HTMLResponse(
        _authorization_page(
            client.client_name,
            params,
            csrf,
            logged_in=_session_user(request, db) is not None,
        ),
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )
    _set_csrf(response, csrf)
    return response


def _redirect_with_oauth_params(redirect_uri: str, params: list[tuple[str, str]]) -> RedirectResponse:
    parts = urlsplit(redirect_uri)
    existing = parse_qsl(parts.query, keep_blank_values=True)
    location = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(existing + params), parts.fragment))
    return RedirectResponse(location, status_code=302)


@router.post("/oauth/authorize", response_class=HTMLResponse)
async def authorize(request: Request, db: Session = Depends(get_db_session)):
    form = await request.form()
    csrf = str(form.get("csrf", ""))
    cookie_csrf = request.cookies.get(CSRF_COOKIE, "")
    if not csrf or not secrets.compare_digest(csrf, cookie_csrf):
        raise HTTPException(status_code=400, detail={"error": "invalid_request", "message": "Authorization form expired; restart the flow"})
    params = _oauth_params(form)
    try:
        client, redirect_uri, resource, challenge, scope = validate_authorization_params(params, db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error": str(exc)}) from exc

    user = _session_user(request, db)
    raw_session: str | None = None
    if user is None:
        ip = request.client.host if request.client else "unknown"
        if not allow_attempt(f"oauth-login:{ip}", limit=10, window_seconds=300):
            return HTMLResponse("Too many sign-in attempts. Try again later.", status_code=429, headers={"Retry-After": "300", "Cache-Control": "no-store"})
        email = str(form.get("email", "")).strip().casefold()
        password = str(form.get("password", ""))
        user = db.scalar(select(User).where(User.email == email))
        # Match the public login schema's input bound before invoking Argon2.
        password_ok = verify_password(password, user.password_hash if user else None) if len(password) <= 256 else False
        valid_password = bool(user and user.is_active and password_ok)
        if not valid_password:
            csrf = _csrf_token()
            response = HTMLResponse(_authorization_page(client.client_name, params, csrf, logged_in=False, error="Email or password is incorrect"), status_code=401)
            _set_csrf(response, csrf)
            return response
        raw_session = new_secret()

    if form.get("approve") != "yes":
        values = [("error", "access_denied"), ("iss", oauth_issuer())]
        if params.get("state"):
            values.append(("state", params["state"]))
        response = _redirect_with_oauth_params(redirect_uri, values)
        response.delete_cookie(CSRF_COOKIE, path="/oauth/authorize", secure=secure_cookies(), httponly=True, samesite="strict")
        if raw_session is not None:
            from datetime import timedelta

            db.add(WebSession(session_hash=hash_secret(raw_session), user_id=user.id, expires_at=utc_now() + timedelta(days=7)))
            db.commit()
            set_session_cookie(response, raw_session)
        return response

    code = new_secret()
    db.add(
        OAuthAuthorizationCode(
            code_hash=hash_secret(code),
            client_id=client.id,
            user_id=user.id,
            redirect_uri=redirect_uri,
            resource=resource,
            code_challenge=challenge,
            scopes=scope,
            expires_at=utc_now() + timedelta(seconds=AUTH_CODE_SECONDS),
        )
    )
    if raw_session is not None:
        from datetime import timedelta

        db.add(WebSession(session_hash=hash_secret(raw_session), user_id=user.id, expires_at=utc_now() + timedelta(days=7)))
    db.commit()
    values = [("code", code), ("iss", oauth_issuer())]
    if params.get("state"):
        values.append(("state", params["state"]))
    response = _redirect_with_oauth_params(redirect_uri, values)
    response.delete_cookie(CSRF_COOKIE, path="/oauth/authorize", secure=secure_cookies(), httponly=True, samesite="strict")
    if raw_session is not None:
        set_session_cookie(response, raw_session)
    return response


@router.post("/oauth/token")
async def token_endpoint(request: Request, db: Session = Depends(get_db_session)):
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/x-www-form-urlencoded":
        return JSONResponse({"error": "invalid_request"}, status_code=400, headers={"Cache-Control": "no-store"})
    form = await request.form()
    if form.get("grant_type") != "authorization_code" or form.get("client_secret"):
        return JSONResponse({"error": "unsupported_grant_type" if form.get("grant_type") != "authorization_code" else "invalid_client"}, status_code=400, headers={"Cache-Control": "no-store"})
    client_id = str(form.get("client_id", ""))
    code_value = str(form.get("code", ""))
    redirect_uri = str(form.get("redirect_uri", ""))
    resource = str(form.get("resource", ""))
    verifier = str(form.get("code_verifier", ""))
    if not all((client_id, code_value, redirect_uri, resource, verifier)):
        return JSONResponse({"error": "invalid_request"}, status_code=400, headers={"Cache-Control": "no-store"})
    if resource != mcp_resource_url() or not _verifier_pattern.fullmatch(verifier):
        return JSONResponse({"error": "invalid_grant"}, status_code=400, headers={"Cache-Control": "no-store"})

    code_row = db.scalar(
        select(OAuthAuthorizationCode)
        .where(OAuthAuthorizationCode.code_hash == hash_secret(code_value))
        .with_for_update()
    )
    now = utc_now()
    if (
        code_row is None
        or code_row.client_id != client_id
        or code_row.redirect_uri != redirect_uri
        or code_row.resource != resource
        or code_row.expires_at <= now
        or code_row.consumed_at is not None
        or not _S256(verifier, code_row.code_challenge)
        or (form.get("scope") is not None and str(form.get("scope")) != code_row.scopes)
    ):
        db.rollback()
        return JSONResponse({"error": "invalid_grant"}, status_code=400, headers={"Cache-Control": "no-store"})
    client = db.get(OAuthClient, client_id)
    if client is None or redirect_uri not in client_redirects(db, client_id):
        db.rollback()
        return JSONResponse({"error": "invalid_client"}, status_code=400, headers={"Cache-Control": "no-store"})

    raw_token = new_secret()
    code_row.consumed_at = now
    db.add(
        OAuthAccessToken(
            token_hash=hash_secret(raw_token),
            client_id=client_id,
            user_id=code_row.user_id,
            audience=resource,
            scopes=code_row.scopes,
            expires_at=now + timedelta(seconds=ACCESS_TOKEN_SECONDS),
        )
    )
    db.commit()
    return JSONResponse(
        {"access_token": raw_token, "token_type": "Bearer", "expires_in": ACCESS_TOKEN_SECONDS, "scope": code_row.scopes},
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )
