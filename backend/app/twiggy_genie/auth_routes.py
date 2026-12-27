"""Account, profile, address, and evaluator bootstrap-token routes."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .commerce import KNOWN_ALLERGENS
from .db import get_db_session
from .models import Address, OAuthAccessToken, OAuthClient, Restaurant, User, UserAllergen, UserProfile, WebSession
from .rate_limit import allow_attempt
from .schemas import AddressInput, AddressPatch, AddressResponse, EvalTokenRequest, LoginRequest, ProfilePatch, RegisterRequest
from .security import (
    ACCESS_TOKEN_SECONDS,
    MCP_SCOPE,
    SESSION_COOKIE,
    clear_session_cookie,
    create_web_session,
    get_current_user,
    hash_secret,
    new_secret,
    password_hasher,
    set_session_cookie,
    utc_now,
    verify_password,
)
from .settings import mcp_resource_url

router = APIRouter(prefix="/api", tags=["authentication and profiles"])
EVALUATOR_CLIENT_ID = "twiggy-evaluator"


def validate_allergens(values: list[str]) -> list[str]:
    normalized = list(dict.fromkeys(value.strip().lower() for value in values))
    unknown = sorted(set(normalized) - KNOWN_ALLERGENS)
    if unknown:
        raise HTTPException(status_code=422, detail={"code": "unknown_allergen", "values": unknown})
    return normalized


def catalogue_city(db: Session, value: str) -> str:
    city = db.scalar(
        select(Restaurant.city)
        .where(func.lower(Restaurant.city) == value.strip().lower())
        .limit(1)
    )
    if city is None:
        raise HTTPException(
            status_code=422,
            detail={"code": "unknown_city", "message": "City is not present in the contest catalogue"},
        )
    return city


def public_user(db: Session, user: User) -> dict[str, Any]:
    profile = db.get(UserProfile, user.id)
    if profile is None:
        raise RuntimeError("User profile is missing")
    allergens = db.scalars(
        select(UserAllergen.allergen).where(UserAllergen.user_id == user.id).order_by(UserAllergen.allergen)
    ).all()
    addresses = db.scalars(
        select(Address).where(Address.user_id == user.id).order_by(Address.is_default.desc(), Address.id)
    ).all()
    return {
        "id": str(user.id),
        "email": user.email,
        "profile": {
            "diet": profile.diet,
            "allergens": allergens,
            "city": profile.city,
            "budget": profile.default_budget,
        },
        "addresses": [AddressResponse.model_validate(address).model_dump(mode="json") for address in addresses],
    }


def add_initial_address(db: Session, user_id: UUID, address: AddressInput) -> None:
    db.add(
        Address(
            user_id=user_id,
            label=address.label,
            address_text=address.address_text.strip(),
            city=address.city.strip(),
            latitude=address.latitude,
            longitude=address.longitude,
            is_default=True,
        )
    )


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(request: Request, payload: RegisterRequest, response: Response, db: Session = Depends(get_db_session)):
    ip = request.client.host if request.client else "unknown"
    if not allow_attempt(f"register:{ip}", limit=20, window_seconds=600):
        raise HTTPException(status_code=429, detail={"code": "rate_limited", "message": "Too many registration attempts"}, headers={"Retry-After": "600"})
    allergens = validate_allergens(payload.allergens)
    user = User(email=payload.email, password_hash=password_hasher().hash(payload.password))
    raw_session = new_secret()
    try:
        with db.begin():
            city = catalogue_city(db, payload.city)
            if db.scalar(select(User.id).where(User.email == payload.email)) is not None:
                raise HTTPException(status_code=409, detail={"code": "email_unavailable", "message": "Email is already registered"})
            db.add(user)
            db.flush()
            db.add(
                UserProfile(
                    user_id=user.id,
                    diet=payload.diet,
                    city=city,
                    default_budget=payload.budget,
                )
            )
            # UserAllergen references user_profiles, so persist the profile first.
            db.flush()
            db.add_all(UserAllergen(user_id=user.id, allergen=value) for value in allergens)
            if payload.initial_address is not None:
                add_initial_address(db, user.id, payload.initial_address)
            db.add(
                WebSession(
                    session_hash=hash_secret(raw_session),
                    user_id=user.id,
                    expires_at=utc_now() + timedelta(seconds=7 * 24 * 60 * 60),
                )
            )
        set_session_cookie(response, raw_session)
        return {"user": public_user(db, user)}
    except IntegrityError as exc:
        db.rollback()
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint == "users_email_key":
            raise HTTPException(status_code=409, detail={"code": "email_unavailable", "message": "Email is already registered"}) from exc
        raise


@router.post("/auth/login")
def login(request: Request, payload: LoginRequest, response: Response, db: Session = Depends(get_db_session)):
    ip = request.client.host if request.client else "unknown"
    if not allow_attempt(f"login:{ip}", limit=10, window_seconds=300):
        raise HTTPException(status_code=429, detail={"code": "rate_limited", "message": "Too many login attempts"}, headers={"Retry-After": "300"})
    user = db.scalar(select(User).where(User.email == payload.email))
    password_ok = verify_password(payload.password, user.password_hash if user else None)
    valid = bool(user and user.is_active and password_ok)
    if not valid:
        raise HTTPException(status_code=401, detail={"code": "invalid_credentials", "message": "Email or password is incorrect"})
    raw_session = new_secret()
    db.add(
        WebSession(
            session_hash=hash_secret(raw_session),
            user_id=user.id,
            expires_at=utc_now() + timedelta(seconds=7 * 24 * 60 * 60),
        )
    )
    db.commit()
    set_session_cookie(response, raw_session)
    return {"user": public_user(db, user)}


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: Session = Depends(get_db_session), user: User = Depends(get_current_user)):
    raw = request.cookies.get(SESSION_COOKIE)
    if raw:
        session = db.scalar(
            select(WebSession).where(WebSession.session_hash == hash_secret(raw), WebSession.user_id == user.id)
        )
        if session is not None and session.revoked_at is None:
            session.revoked_at = utc_now()
            db.commit()
    clear_session_cookie(response)
    return None


@router.post("/eval/token")
def evaluator_token(request: Request, payload: EvalTokenRequest, db: Session = Depends(get_db_session)) -> dict[str, str]:
    ip = request.client.host if request.client else "unknown"
    if not allow_attempt(f"eval:{ip}", limit=120, window_seconds=60):
        raise HTTPException(status_code=429, detail={"code": "rate_limited", "message": "Too many evaluation-token requests"}, headers={"Retry-After": "60"})
    allergens = validate_allergens(payload.allergens)
    city = catalogue_city(db, payload.city)

    user = User()
    raw_token = new_secret()
    now = utc_now()
    db.add(user)
    db.flush()
    db.add(UserProfile(user_id=user.id, diet=payload.diet, city=city, default_budget=payload.budget))
    db.flush()
    db.add_all(UserAllergen(user_id=user.id, allergen=value) for value in allergens)
    client_metadata = {
        "client_name": "Twiggy evaluation bootstrap",
        "grant_types": ["evaluation_token"],
        "token_endpoint_auth_method": "none",
    }
    db.execute(
        insert(OAuthClient)
        .values(id=EVALUATOR_CLIENT_ID, client_name="Twiggy evaluation bootstrap", metadata_json=client_metadata)
        .on_conflict_do_nothing(index_elements=[OAuthClient.id])
    )
    db.add(
        OAuthAccessToken(
            token_hash=hash_secret(raw_token),
            client_id=EVALUATOR_CLIENT_ID,
            user_id=user.id,
            audience=mcp_resource_url(),
            scopes=MCP_SCOPE,
            expires_at=now + timedelta(seconds=ACCESS_TOKEN_SECONDS),
        )
    )
    db.commit()
    return {"token": raw_token}


@router.get("/me")
def read_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db_session)):
    return public_user(db, user)


@router.patch("/me")
def update_profile(payload: ProfilePatch, user: User = Depends(get_current_user), db: Session = Depends(get_db_session)):
    changes = payload.model_dump(exclude_unset=True)
    if "allergens" in changes and changes["allergens"] is not None:
        changes["allergens"] = validate_allergens(changes["allergens"])
    if "city" in changes and changes["city"] is not None:
        changes["city"] = catalogue_city(db, changes["city"])
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id).with_for_update())
    if profile is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    for field in ("diet", "city", "budget"):
        if field in changes:
            setattr(profile, "default_budget" if field == "budget" else field, changes[field])
    if "allergens" in changes and changes["allergens"] is not None:
        db.execute(delete(UserAllergen).where(UserAllergen.user_id == user.id))
        db.add_all(UserAllergen(user_id=user.id, allergen=value) for value in changes["allergens"])
    db.commit()
    db.refresh(user)
    return public_user(db, user)


@router.get("/addresses", response_model=list[AddressResponse])
def list_addresses(user: User = Depends(get_current_user), db: Session = Depends(get_db_session)):
    return db.scalars(select(Address).where(Address.user_id == user.id).order_by(Address.is_default.desc(), Address.id)).all()


@router.post("/addresses", response_model=AddressResponse, status_code=status.HTTP_201_CREATED)
def create_address(payload: AddressInput, user: User = Depends(get_current_user), db: Session = Depends(get_db_session)):
    has_default = db.scalar(select(Address.id).where(Address.user_id == user.id, Address.is_default.is_(True)).limit(1)) is not None
    address = Address(
        user_id=user.id,
        label=payload.label,
        address_text=payload.address_text.strip(),
        city=payload.city.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        is_default=payload.is_default or not has_default,
    )
    if address.is_default:
        db.execute(update(Address).where(Address.user_id == user.id, Address.is_default.is_(True)).values(is_default=False))
    db.add(address)
    db.commit()
    return address


@router.patch("/addresses/{address_id}", response_model=AddressResponse)
def update_address(
    address_id: UUID,
    payload: AddressPatch,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    changes = payload.model_dump(exclude_unset=True)
    address = db.scalar(select(Address).where(Address.id == address_id, Address.user_id == user.id).with_for_update())
    if address is None:
        raise HTTPException(status_code=404, detail="Address not found")
    if changes.get("is_default") is True:
        db.execute(update(Address).where(Address.user_id == user.id, Address.id != address_id, Address.is_default.is_(True)).values(is_default=False))
    for field, value in changes.items():
        setattr(address, field, value.strip() if isinstance(value, str) and field in {"city", "address_text"} else value)
    db.commit()
    return address
