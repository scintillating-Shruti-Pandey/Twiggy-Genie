"""Authenticated REST adapters for shared catalogue and cart operations."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from . import commerce
from .commerce_schemas import CartItemInput, CartQuantityInput, CartView, RestaurantMenu, RestaurantSearchResult
from .db import get_db_session
from .models import User
from .security import get_current_user

router = APIRouter(prefix="/api", tags=["catalogue and cart"])


def _raise_http(error: commerce.CommerceError) -> None:
    raise HTTPException(
        status_code=error.status_code,
        detail={"code": error.code, "message": error.message},
    ) from error


@router.get("/restaurants", response_model=list[RestaurantSearchResult])
def restaurants(
    city: str | None = Query(default=None, min_length=1, max_length=100),
    cuisine: str | None = Query(default=None, min_length=1, max_length=120),
    max_total: Decimal | None = Query(default=None, ge=0, le=100000),
    min_rating: Decimal | None = Query(default=None, ge=0, le=5),
    max_eta_minutes: int | None = Query(default=None, ge=0, le=360),
    spice_level: int | None = Query(default=None, ge=0, le=5),
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] | None = None,
    limit: int = Query(default=20, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    try:
        return commerce.search_restaurants(
            db,
            user,
            city=city,
            cuisine=cuisine,
            max_total=max_total,
            min_rating=min_rating,
            max_eta_minutes=max_eta_minutes,
            spice_level=spice_level,
            requested_diet=diet,
            limit=limit,
        )
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.get("/restaurants/{restaurant_id}/menu", response_model=RestaurantMenu)
def menu(
    restaurant_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    try:
        return commerce.get_menu(db, user, restaurant_id)
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.get("/cart", response_model=CartView)
def view_cart(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    return commerce.view_cart(db, user)


@router.post("/cart/items", response_model=CartView)
def add_cart_item(
    payload: CartItemInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    try:
        return commerce.add_to_cart(db, user, payload.dish_id, payload.quantity)
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.patch("/cart/items/{dish_id}", response_model=CartView)
def change_cart_quantity(
    dish_id: str,
    payload: CartQuantityInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    try:
        return commerce.set_cart_quantity(db, user, dish_id, payload.quantity)
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.delete("/cart/items/{dish_id}", response_model=CartView)
def delete_cart_item(
    dish_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    try:
        return commerce.remove_from_cart(db, user, dish_id)
    except commerce.CommerceError as exc:
        _raise_http(exc)
