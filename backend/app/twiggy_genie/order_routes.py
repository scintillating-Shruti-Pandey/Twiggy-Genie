"""Authenticated REST adapters for preview, placement, and order tracking."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from . import commerce
from . import orders
from .commerce_schemas import HighValueConfirmationResponse, OrderHistoryItem, OrderPreview, OrderView, PlaceOrderInput
from .db import get_db_session
from .models import User
from .security import get_current_user

router = APIRouter(prefix="/api", tags=["orders"])


def _raise_http(error: commerce.CommerceError) -> None:
    raise HTTPException(status_code=error.status_code, detail={"code": error.code, "message": error.message}) from error


@router.post("/orders/preview", response_model=OrderPreview)
def preview_order(user: User = Depends(get_current_user), db: Session = Depends(get_db_session)):
    try:
        return orders.preview_order(db, user)
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.post("/order-confirmations/{confirmation_id}/high-value", response_model=HighValueConfirmationResponse)
def confirm_high_value(
    confirmation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    try:
        return orders.confirm_high_value(db, user, confirmation_id)
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.post("/orders", response_model=OrderView, status_code=201)
def place_order(
    payload: PlaceOrderInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    try:
        return orders.place_order(db, user, payload.confirmation_id, payload.high_value_confirmation_id)
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.get("/orders", response_model=list[OrderHistoryItem])
def list_orders(
    limit: int = Query(default=10, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    return orders.list_orders(db, user, limit=limit)


@router.get("/orders/{order_id}", response_model=OrderView)
def track_order(
    order_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    try:
        return orders.track_order(db, user, order_id)
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.post("/orders/{order_id}/cancel", response_model=OrderView)
def cancel_order(
    order_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    try:
        return orders.cancel_order(db, user, order_id)
    except commerce.CommerceError as exc:
        _raise_http(exc)
