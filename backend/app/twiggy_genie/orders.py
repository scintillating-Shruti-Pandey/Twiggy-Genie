"""Confirmation-bound order placement and controlled status lifecycle."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .commerce import (
    CommerceError,
    _cart_for_update,
    _dish_allergens,
    _invalidate_confirmations,
    _profile_and_allergens,
    dish_restrictions,
    travel_minutes,
)
from .models import (
    Address,
    Cart,
    CartItem,
    Dish,
    HighValueConfirmation,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusHistory,
    Restaurant,
    User,
)
from .security import hash_secret, new_secret, utc_now

PREVIEW_SECONDS = 10 * 60
HIGH_VALUE_SECONDS = 5 * 60
HIGH_VALUE_THRESHOLD = Decimal("2000")
STATUS_STEP_SECONDS = 15
STATUS_SEQUENCE = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")


def _current_snapshot(db: Session, user: User, cart: Cart) -> dict:
    profile, user_allergens = _profile_and_allergens(db, user, lock=True)
    if cart.restaurant_id is None:
        raise CommerceError(409, "cart_empty", "Add an item before previewing an order")
    restaurant = db.scalar(
        select(Restaurant).where(Restaurant.id == cart.restaurant_id).with_for_update(read=True)
    )
    if restaurant is None or not restaurant.is_open:
        raise CommerceError(409, "restaurant_closed", "This restaurant is not accepting orders")
    statement = (
        select(CartItem, Dish)
        .join(Dish, (Dish.id == CartItem.dish_id) & (Dish.restaurant_id == CartItem.restaurant_id))
        .where(CartItem.cart_id == cart.id)
        .order_by(Dish.id)
        .with_for_update(read=True, of=Dish)
    )
    rows = db.execute(statement).all()
    if not rows:
        raise CommerceError(409, "cart_empty", "Add an item before previewing an order")
    allergen_map = _dish_allergens(db, (dish.id for _, dish in rows))
    items = []
    for item, dish in rows:
        restrictions = dish_restrictions(profile.diet, user_allergens, dish, allergen_map[dish.id])
        if restrictions:
            code = "allergen_restriction" if "allergen" in restrictions else "diet_restriction"
            raise CommerceError(409, code, "A cart item does not meet the account restrictions")
        items.append(
            {
                "dish_id": dish.id,
                "name": dish.name,
                "quantity": item.quantity,
                "unit_price": dish.price,
                "line_total": dish.price * item.quantity,
                "diet_class": dish.diet_class,
                "jain_friendly": dish.jain_friendly,
                "allergens": allergen_map[dish.id],
                "spice_level": dish.spice_level,
                "prep_minutes": dish.prep_minutes,
            }
        )
    subtotal = sum((item["line_total"] for item in items), Decimal("0.00"))
    address = db.scalar(
        select(Address)
        .where(Address.user_id == user.id, Address.is_default.is_(True))
        .with_for_update(read=True)
        .limit(1)
    )
    eta = travel_minutes(db, profile, user, restaurant, address) + max(item["prep_minutes"] for item in items)
    if address is None:
        address_snapshot = f"{profile.city} (dataset coordinate centroid; no street address supplied)"
        address_identity = None
    else:
        address_snapshot = f"{address.address_text}, {address.city}"
        address_identity = str(address.id)
    canonical = {
        "user_id": str(user.id),
        "cart_id": str(cart.id),
        "cart_version": cart.version,
        "diet": profile.diet,
        "allergens": sorted(user_allergens),
        "restaurant_id": restaurant.id,
        "items": [
            [
                item["dish_id"],
                item["quantity"],
                str(item["unit_price"]),
                str(item["line_total"]),
                item["diet_class"],
                item["jain_friendly"],
                sorted(item["allergens"]),
                item["spice_level"],
            ]
            for item in items
        ],
        "subtotal": str(subtotal),
        "total": str(subtotal),
        "eta_minutes": eta,
        "address_id": address_identity,
        "address_snapshot": address_snapshot,
        "restaurant_open": restaurant.is_open,
    }
    digest = hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {
        "restaurant": restaurant,
        "items": items,
        "subtotal": subtotal,
        "total": subtotal,
        "eta_minutes": eta,
        "address_snapshot": address_snapshot,
        "cart_hash": digest,
    }


def _preview_for_user(db: Session, raw_id: str, user_id: UUID) -> OrderConfirmation | None:
    return db.scalar(
        select(OrderConfirmation)
        .where(OrderConfirmation.token_hash == hash_secret(raw_id), OrderConfirmation.user_id == user_id)
    )


def _lock_preview_and_cart(db: Session, raw_id: str, user_id: UUID) -> tuple[OrderConfirmation | None, Cart | None]:
    """Lock cart before preview to match cart-edit and placement lock order."""
    hint = _preview_for_user(db, raw_id, user_id)
    if hint is None:
        return None, None
    cart = db.scalar(
        select(Cart)
        .where(Cart.id == hint.cart_id, Cart.user_id == user_id)
        .with_for_update()
    )
    if cart is None:
        return None, None
    confirmation = db.scalar(
        select(OrderConfirmation)
        .where(OrderConfirmation.id == hint.id, OrderConfirmation.user_id == user_id)
        .with_for_update()
    )
    return confirmation, cart


def preview_order(db: Session, user: User) -> dict:
    try:
        cart = _cart_for_update(db, user.id)
        snapshot = _current_snapshot(db, user, cart)
        raw_id = new_secret()
        now = utc_now()
        confirmation = OrderConfirmation(
            user_id=user.id,
            cart_id=cart.id,
            token_hash=hash_secret(raw_id),
            cart_version=cart.version,
            cart_hash=snapshot["cart_hash"],
            total=snapshot["total"],
            additional_confirmation_required=snapshot["total"] > HIGH_VALUE_THRESHOLD,
            expires_at=now + timedelta(seconds=PREVIEW_SECONDS),
        )
        db.add(confirmation)
        db.flush()
        result = {
            "confirmation_id": raw_id,
            "expires_at": confirmation.expires_at,
            "additional_confirmation_required": confirmation.additional_confirmation_required,
            "restaurant": {
                "id": snapshot["restaurant"].id,
                "name": snapshot["restaurant"].name,
            },
            "items": snapshot["items"],
            "subtotal": snapshot["subtotal"],
            "total": snapshot["total"],
            "eta_minutes": snapshot["eta_minutes"],
            "address_snapshot": snapshot["address_snapshot"],
        }
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def confirm_high_value(db: Session, user: User, raw_confirmation_id: str) -> dict:
    try:
        confirmation, cart = _lock_preview_and_cart(db, raw_confirmation_id, user.id)
        now = utc_now()
        if confirmation is None or confirmation.expires_at <= now or confirmation.invalidated_at is not None or confirmation.consumed_at is not None:
            raise CommerceError(409, "confirmation_invalid", "Order preview is invalid or expired")
        if cart is None or cart.version != confirmation.cart_version:
            raise CommerceError(409, "confirmation_stale", "Cart changed after the order preview")
        snapshot = _current_snapshot(db, user, cart)
        if snapshot["cart_hash"] != confirmation.cart_hash or snapshot["total"] != confirmation.total:
            raise CommerceError(409, "confirmation_stale", "Order conditions changed after the preview")
        if snapshot["total"] <= HIGH_VALUE_THRESHOLD:
            raise CommerceError(409, "high_value_confirmation_not_required", "This order does not require additional confirmation")
        raw_high_value = new_secret()
        high_value = db.scalar(
            select(HighValueConfirmation)
            .where(HighValueConfirmation.preview_id == confirmation.id)
            .with_for_update()
        )
        if high_value is None:
            high_value = HighValueConfirmation(
                preview_id=confirmation.id,
                user_id=user.id,
                token_hash=hash_secret(raw_high_value),
                expires_at=now + timedelta(seconds=HIGH_VALUE_SECONDS),
            )
            db.add(high_value)
        elif high_value.consumed_at is not None:
            raise CommerceError(409, "high_value_confirmation_reused", "Additional confirmation was already used")
        else:
            high_value.token_hash = hash_secret(raw_high_value)
            high_value.expires_at = now + timedelta(seconds=HIGH_VALUE_SECONDS)
        db.commit()
        return {"high_value_confirmation_id": raw_high_value, "expires_at": high_value.expires_at}
    except Exception:
        db.rollback()
        raise


def _order_result(db: Session, order: Order) -> dict:
    items = db.scalars(
        select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.id)
    ).all()
    history = db.scalars(
        select(OrderStatusHistory).where(OrderStatusHistory.order_id == order.id).order_by(OrderStatusHistory.created_at, OrderStatusHistory.id)
    ).all()
    return {
        "id": order.id,
        "status": order.status,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant_name,
        "address_snapshot": order.address_snapshot,
        "subtotal": order.subtotal,
        "total": order.total,
        "eta_minutes": order.eta_minutes,
        "created_at": order.created_at,
        "items": [
            {"dish_id": item.source_dish_id, "name": item.dish_name, "quantity": item.quantity, "unit_price": item.unit_price, "line_total": item.line_total}
            for item in items
        ],
        "status_history": [
            {"from_status": entry.from_status, "to_status": entry.to_status, "created_at": entry.created_at}
            for entry in history
        ],
    }


def place_order(db: Session, user: User, raw_confirmation_id: str, raw_high_value_id: str | None = None) -> dict:
    try:
        confirmation, cart = _lock_preview_and_cart(db, raw_confirmation_id, user.id)
        if confirmation is None:
            raise CommerceError(409, "confirmation_invalid", "Order preview is invalid")
        if cart is None:
            raise CommerceError(409, "confirmation_invalid", "Order preview is invalid")
        now = utc_now()
        if confirmation.expires_at <= now:
            raise CommerceError(409, "confirmation_expired", "Order preview expired")
        if confirmation.consumed_at is not None:
            raise CommerceError(409, "confirmation_reused", "Order preview was already used")
        if confirmation.invalidated_at is not None or cart.version != confirmation.cart_version:
            raise CommerceError(409, "confirmation_stale", "Cart changed after the order preview")
        snapshot = _current_snapshot(db, user, cart)
        if snapshot["cart_hash"] != confirmation.cart_hash or snapshot["total"] != confirmation.total:
            raise CommerceError(409, "confirmation_stale", "Order conditions changed after the preview")
        high_value: HighValueConfirmation | None = None
        if snapshot["total"] > HIGH_VALUE_THRESHOLD:
            if not raw_high_value_id:
                raise CommerceError(409, "high_value_confirmation_required", "This order requires separate additional confirmation")
            high_value = db.scalar(
                select(HighValueConfirmation)
                .where(
                    HighValueConfirmation.token_hash == hash_secret(raw_high_value_id),
                    HighValueConfirmation.preview_id == confirmation.id,
                    HighValueConfirmation.user_id == user.id,
                )
                .with_for_update()
            )
            if high_value is None or high_value.expires_at <= now:
                raise CommerceError(409, "high_value_confirmation_invalid", "Additional confirmation is invalid or expired")
            if high_value.consumed_at is not None:
                raise CommerceError(409, "high_value_confirmation_reused", "Additional confirmation was already used")
        elif raw_high_value_id:
            raise CommerceError(409, "high_value_confirmation_unexpected", "Additional confirmation is not valid for this order")

        order = Order(
            user_id=user.id,
            status="PLACED",
            restaurant_id=snapshot["restaurant"].id,
            restaurant_name=snapshot["restaurant"].name,
            address_snapshot=snapshot["address_snapshot"],
            subtotal=snapshot["subtotal"],
            total=snapshot["total"],
            eta_minutes=snapshot["eta_minutes"],
            created_at=now,
        )
        db.add(order)
        db.flush()
        db.add_all(
            OrderItem(
                order_id=order.id,
                source_dish_id=item["dish_id"],
                dish_name=item["name"],
                unit_price=item["unit_price"],
                quantity=item["quantity"],
                line_total=item["line_total"],
            )
            for item in snapshot["items"]
        )
        db.add(OrderStatusHistory(order_id=order.id, from_status=None, to_status="PLACED", actor="customer", created_at=now))
        confirmation.consumed_at = now
        if high_value is not None:
            high_value.consumed_at = now
        db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
        cart.restaurant_id = None
        cart.version += 1
        cart.updated_at = now
        _invalidate_confirmations(db, cart)
        db.flush()
        result = _order_result(db, order)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def track_order(db: Session, user: User, order_id: UUID) -> dict:
    order = db.scalar(select(Order).where(Order.id == order_id, Order.user_id == user.id))
    if order is None:
        raise CommerceError(404, "order_not_found", "Order was not found")
    return _order_result(db, order)


def list_orders(db: Session, user: User, *, limit: int = 10) -> list[dict]:
    """Return a small, newest-first history for the authenticated owner."""
    rows = db.scalars(
        select(Order)
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(limit)
    )
    return [
        {
            "id": order.id,
            "status": order.status,
            "restaurant_name": order.restaurant_name,
            "total": order.total,
            "eta_minutes": order.eta_minutes,
            "created_at": order.created_at,
        }
        for order in rows
    ]


def cancel_order(db: Session, user: User, order_id: UUID) -> dict:
    try:
        order = db.scalar(select(Order).where(Order.id == order_id, Order.user_id == user.id).with_for_update())
        if order is None:
            raise CommerceError(404, "order_not_found", "Order was not found")
        if order.status not in {"PLACED", "ACCEPTED"}:
            raise CommerceError(409, "order_not_cancellable", "Order can no longer be cancelled")
        previous = order.status
        now = utc_now()
        order.status = "CANCELLED"
        db.add(OrderStatusHistory(order_id=order.id, from_status=previous, to_status="CANCELLED", actor="customer", created_at=now))
        db.commit()
        return _order_result(db, order)
    except Exception:
        db.rollback()
        raise


def advance_order_status(db: Session, order_id: UUID, *, now: datetime | None = None) -> bool:
    """Advance at most one state after 15 seconds in the current state."""
    now = now or utc_now()
    try:
        order = db.scalar(select(Order).where(Order.id == order_id).with_for_update(skip_locked=True))
        if order is None or order.status in {"CANCELLED", "DELIVERED"}:
            db.rollback()
            return False
        last_change = db.scalar(
            select(func.max(OrderStatusHistory.created_at)).where(OrderStatusHistory.order_id == order.id)
        )
        if last_change is None or now - last_change < timedelta(seconds=STATUS_STEP_SECONDS):
            db.rollback()
            return False
        next_index = STATUS_SEQUENCE.index(order.status) + 1
        if next_index >= len(STATUS_SEQUENCE):
            db.rollback()
            return False
        next_status = STATUS_SEQUENCE[next_index]
        previous = order.status
        order.status = next_status
        db.add(OrderStatusHistory(order_id=order.id, from_status=previous, to_status=next_status, actor="simulator", created_at=now))
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise


def advance_due_orders(db: Session, *, now: datetime | None = None) -> int:
    now = now or utc_now()
    order_ids = db.scalars(
        select(Order.id).where(Order.status.in_(STATUS_SEQUENCE[:-1])).order_by(Order.created_at)
    ).all()
    # End the read transaction before each independently locked state update.
    db.commit()
    advanced = 0
    for order_id in order_ids:
        if advance_order_status(db, order_id, now=now):
            advanced += 1
    return advanced
