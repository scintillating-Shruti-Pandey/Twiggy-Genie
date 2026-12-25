"""Shared catalogue, ETA, policy, and cart operations.

REST handlers are thin adapters around this module; the MCP tools will call the
same operations so user identity and policy stay server-controlled.
"""

from __future__ import annotations

import math
from decimal import Decimal
from typing import Iterable
from uuid import UUID

from sqlalchemy import and_, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .models import (
    Address,
    Cart,
    CartItem,
    Dish,
    DishAllergen,
    OrderConfirmation,
    Restaurant,
    User,
    UserAllergen,
    UserProfile,
)
from .security import utc_now

EARTH_RADIUS_KM = 6371.0088
TRAVEL_SPEED_KMH = Decimal("25")
MAX_CART_ITEM_QUANTITY = 99
DISH_DIET_CLASSES = frozenset({"veg", "egg", "nonveg"})
KNOWN_ALLERGENS = frozenset({"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"})


class CommerceError(Exception):
    """Expected business-rule refusal that adapters can map to typed errors."""

    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def _profile_and_allergens(db: Session, user: User, *, lock: bool = False) -> tuple[UserProfile, set[str]]:
    statement = select(UserProfile).where(UserProfile.user_id == user.id)
    if lock:
        statement = statement.with_for_update(read=True)
    profile = db.scalar(statement)
    if profile is None:
        raise CommerceError(409, "profile_missing", "The account profile is unavailable")
    allergens = set(
        db.scalars(select(UserAllergen.allergen).where(UserAllergen.user_id == user.id)).all()
    )
    return profile, allergens


def _dish_allergens(db: Session, dish_ids: Iterable[str]) -> dict[str, list[str]]:
    ids = list(dish_ids)
    found: dict[str, list[str]] = {dish_id: [] for dish_id in ids}
    if not ids:
        return found
    rows = db.execute(
        select(DishAllergen.dish_id, DishAllergen.allergen)
        .where(DishAllergen.dish_id.in_(ids))
        .order_by(DishAllergen.allergen)
    )
    for dish_id, allergen in rows:
        found[dish_id].append(allergen)
    return found


def dish_restrictions(diet: str, user_allergens: set[str], dish: Dish, dish_allergens: list[str]) -> list[str]:
    """Return stable refusal categories from structured catalogue fields only."""
    reasons: list[str] = []
    if dish.diet_class not in DISH_DIET_CLASSES:
        reasons.append("diet")
    elif diet == "veg" and dish.diet_class != "veg":
        reasons.append("diet")
    elif diet == "eggetarian" and dish.diet_class not in {"veg", "egg"}:
        reasons.append("diet")
    elif diet == "jain" and (dish.diet_class != "veg" or not dish.jain_friendly):
        reasons.append("diet")
    elif diet not in {"veg", "eggetarian", "jain", "nonveg"}:
        reasons.append("diet")
    allergen_values = set(dish_allergens)
    unknown_allergen_data = not allergen_values.issubset(KNOWN_ALLERGENS)
    if user_allergens.intersection(allergen_values) or (user_allergens and unknown_allergen_data):
        reasons.append("allergen")
    return reasons


def _coordinates(db: Session, profile: UserProfile, user: User, address: Address | None = None) -> tuple[float, float]:
    if address is None:
        address = db.scalar(
            select(Address)
            .where(Address.user_id == user.id, Address.is_default.is_(True))
            .limit(1)
        )
    if address is not None and address.latitude is not None and address.longitude is not None:
        return float(address.latitude), float(address.longitude)
    centroid = db.execute(
        select(func.avg(Restaurant.latitude), func.avg(Restaurant.longitude)).where(
            func.lower(Restaurant.city) == profile.city.casefold(),
            Restaurant.latitude.is_not(None),
            Restaurant.longitude.is_not(None),
        )
    ).one()
    if centroid[0] is None or centroid[1] is None:
        raise CommerceError(409, "delivery_location_unavailable", "No delivery coordinates are available for this city")
    return float(centroid[0]), float(centroid[1])


def _distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lng2 - lng1)
    value = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2) ** 2
    return EARTH_RADIUS_KM * 2 * math.atan2(math.sqrt(value), math.sqrt(max(0.0, 1.0 - value)))


def travel_minutes(db: Session, profile: UserProfile, user: User, restaurant: Restaurant, address: Address | None = None) -> int:
    if restaurant.latitude is None or restaurant.longitude is None:
        raise CommerceError(409, "restaurant_location_unavailable", "This restaurant has no delivery coordinates")
    dest_lat, dest_lng = _coordinates(db, profile, user, address)
    distance = _distance_km(dest_lat, dest_lng, float(restaurant.latitude), float(restaurant.longitude))
    return math.ceil(distance / float(TRAVEL_SPEED_KMH) * 60)


def _dish_view(dish: Dish, allergens: list[str], diet: str, user_allergens: set[str]) -> dict:
    reasons = dish_restrictions(diet, user_allergens, dish, allergens)
    return {
        "id": dish.id,
        "name": dish.name,
        "diet_class": dish.diet_class,
        "jain_friendly": dish.jain_friendly,
        "allergens": allergens,
        "spice_level": dish.spice_level,
        "price": dish.price,
        "prep_minutes": dish.prep_minutes,
        "rating": dish.rating,
        "eligible": not reasons,
        "restrictions": reasons,
    }


def get_menu(db: Session, user: User, restaurant_id: str) -> dict:
    profile, user_allergens = _profile_and_allergens(db, user)
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise CommerceError(404, "restaurant_not_found", "Restaurant was not found")
    dishes = db.scalars(
        select(Dish).where(Dish.restaurant_id == restaurant.id).order_by(Dish.name, Dish.id)
    ).all()
    allergens = _dish_allergens(db, (dish.id for dish in dishes))
    return {
        "id": restaurant.id,
        "name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        "description": restaurant.description,
        "rating": restaurant.rating,
        "price_band": restaurant.price_band,
        "is_open": restaurant.is_open,
        "open_hours": restaurant.open_hours,
        "dishes": [_dish_view(dish, allergens[dish.id], profile.diet, user_allergens) for dish in dishes],
    }


def search_restaurants(
    db: Session,
    user: User,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    max_total: Decimal | None = None,
    min_rating: Decimal | None = None,
    max_eta_minutes: int | None = None,
    spice_level: int | None = None,
    requested_diet: str | None = None,
    limit: int = 20,
) -> list[dict]:
    profile, user_allergens = _profile_and_allergens(db, user)
    target_city = city.strip() if city else profile.city
    price_ceiling = max_total if max_total is not None else profile.default_budget
    query = select(Restaurant).where(func.lower(Restaurant.city) == target_city.casefold())
    if cuisine:
        query = query.where(func.lower(Restaurant.cuisine).contains(cuisine.strip().casefold()))
    if min_rating is not None:
        query = query.where(Restaurant.rating >= min_rating)
    restaurants = db.scalars(query.order_by(Restaurant.rating.desc().nullslast(), Restaurant.name).limit(120)).all()
    if not restaurants:
        return []
    by_id = {restaurant.id: restaurant for restaurant in restaurants}
    dishes = db.scalars(
        select(Dish).where(Dish.restaurant_id.in_(by_id)).order_by(Dish.restaurant_id, Dish.rating.desc().nullslast(), Dish.price, Dish.name)
    ).all()
    allergens = _dish_allergens(db, (dish.id for dish in dishes))
    travel: dict[str, int] = {}
    results: list[dict] = []
    for restaurant in restaurants:
        if not restaurant.is_open:
            continue
        eligible: list[tuple[Dish, int]] = []
        for dish in (item for item in dishes if item.restaurant_id == restaurant.id):
            if dish_restrictions(profile.diet, user_allergens, dish, allergens[dish.id]):
                continue
            if requested_diet and dish_restrictions(requested_diet, set(), dish, []):
                continue
            if price_ceiling is not None and dish.price > price_ceiling:
                continue
            if spice_level is not None and dish.spice_level != spice_level:
                continue
            if restaurant.id not in travel:
                travel[restaurant.id] = travel_minutes(db, profile, user, restaurant)
            eta = travel[restaurant.id] + dish.prep_minutes
            if max_eta_minutes is not None and eta > max_eta_minutes:
                continue
            eligible.append((dish, eta))
        if not eligible:
            continue
        results.append(
            {
                "id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
                "description": restaurant.description,
                "rating": restaurant.rating,
                "price_band": restaurant.price_band,
                "is_open": restaurant.is_open,
                "open_hours": restaurant.open_hours,
                "eta_minutes": min(eta for _, eta in eligible),
                "matching_dishes": [
                    _dish_view(dish, allergens[dish.id], profile.diet, user_allergens)
                    for dish, _ in eligible[:5]
                ],
            }
        )
    results.sort(key=lambda row: (row["eta_minutes"], -(row["rating"] or Decimal("0")), row["name"].casefold()))
    return results[:limit]


def _cart_for_update(db: Session, user_id: UUID) -> Cart:
    db.execute(
        insert(Cart)
        .values(user_id=user_id, version=0)
        .on_conflict_do_nothing(index_elements=[Cart.user_id])
    )
    cart = db.scalar(select(Cart).where(Cart.user_id == user_id).with_for_update())
    if cart is None:
        raise CommerceError(500, "cart_unavailable", "Cart could not be loaded")
    return cart


def _invalidate_confirmations(db: Session, cart: Cart) -> None:
    db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.cart_id == cart.id,
            OrderConfirmation.consumed_at.is_(None),
            OrderConfirmation.invalidated_at.is_(None),
        )
        .values(invalidated_at=func.now())
    )


def _cart_view(db: Session, cart: Cart | None) -> dict:
    if cart is None:
        return {"id": None, "version": 0, "restaurant_id": None, "restaurant_name": None, "is_open": None, "items": [], "subtotal": Decimal("0.00"), "total": Decimal("0.00")}
    restaurant = db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    rows = db.execute(
        select(CartItem, Dish)
        .join(Dish, and_(Dish.id == CartItem.dish_id, Dish.restaurant_id == CartItem.restaurant_id))
        .where(CartItem.cart_id == cart.id)
        .order_by(Dish.name, Dish.id)
    ).all()
    allergen_map = _dish_allergens(db, (dish.id for _, dish in rows))
    items = [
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
        for item, dish in rows
    ]
    subtotal = sum((line["line_total"] for line in items), Decimal("0.00"))
    return {
        "id": cart.id,
        "version": cart.version,
        "restaurant_id": restaurant.id if restaurant else None,
        "restaurant_name": restaurant.name if restaurant else None,
        "is_open": restaurant.is_open if restaurant else None,
        "items": items,
        "subtotal": subtotal,
        "total": subtotal,
    }


def view_cart(db: Session, user: User) -> dict:
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
    return _cart_view(db, cart)


def add_to_cart(db: Session, user: User, dish_id: str, quantity: int) -> dict:
    if quantity < 1 or quantity > MAX_CART_ITEM_QUANTITY:
        raise CommerceError(422, "invalid_quantity", "Quantity must be between 1 and 99")
    try:
        profile, user_allergens = _profile_and_allergens(db, user, lock=True)
        dish = db.get(Dish, dish_id)
        if dish is None:
            raise CommerceError(404, "dish_not_found", "Dish was not found")
        restaurant = db.get(Restaurant, dish.restaurant_id)
        if restaurant is None:
            raise CommerceError(409, "restaurant_unavailable", "Restaurant is unavailable")
        if not restaurant.is_open:
            raise CommerceError(409, "restaurant_closed", "This restaurant is not accepting orders")
        allergens = _dish_allergens(db, [dish.id])[dish.id]
        reasons = dish_restrictions(profile.diet, user_allergens, dish, allergens)
        if "diet" in reasons:
            raise CommerceError(409, "diet_restriction", "This dish does not meet the account dietary profile")
        if "allergen" in reasons:
            raise CommerceError(409, "allergen_restriction", "This dish contains an account-listed allergen")
        cart = _cart_for_update(db, user.id)
        if cart.restaurant_id is not None and cart.restaurant_id != restaurant.id:
            raise CommerceError(409, "cart_restaurant_mismatch", "Remove the current items before choosing a different restaurant")
        item = db.scalar(
            select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish.id).with_for_update()
        )
        new_quantity = quantity + (item.quantity if item is not None else 0)
        if new_quantity > MAX_CART_ITEM_QUANTITY:
            raise CommerceError(422, "invalid_quantity", "A dish quantity cannot exceed 99")
        if item is None:
            db.add(CartItem(cart_id=cart.id, dish_id=dish.id, restaurant_id=restaurant.id, quantity=quantity))
        else:
            item.quantity = new_quantity
        cart.restaurant_id = restaurant.id
        cart.version += 1
        cart.updated_at = utc_now()
        _invalidate_confirmations(db, cart)
        db.flush()
        result = _cart_view(db, cart)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def set_cart_quantity(db: Session, user: User, dish_id: str, quantity: int) -> dict:
    if quantity < 1 or quantity > MAX_CART_ITEM_QUANTITY:
        raise CommerceError(422, "invalid_quantity", "Quantity must be between 1 and 99")
    try:
        profile, user_allergens = _profile_and_allergens(db, user, lock=True)
        cart = _cart_for_update(db, user.id)
        item = db.scalar(
            select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish_id).with_for_update()
        )
        if item is None:
            raise CommerceError(404, "cart_item_not_found", "Cart item was not found")
        dish = db.get(Dish, dish_id)
        restaurant = db.get(Restaurant, item.restaurant_id)
        allergens = _dish_allergens(db, [dish_id])[dish_id]
        reasons = dish_restrictions(profile.diet, user_allergens, dish, allergens)
        if reasons:
            raise CommerceError(409, "dish_restriction", "The cart item no longer meets the account profile")
        if restaurant is None or not restaurant.is_open:
            raise CommerceError(409, "restaurant_closed", "This restaurant is not accepting orders")
        item.quantity = quantity
        cart.version += 1
        cart.updated_at = utc_now()
        _invalidate_confirmations(db, cart)
        db.flush()
        result = _cart_view(db, cart)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def remove_from_cart(db: Session, user: User, dish_id: str) -> dict:
    try:
        cart = _cart_for_update(db, user.id)
        item = db.scalar(
            select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish_id).with_for_update()
        )
        if item is None:
            raise CommerceError(404, "cart_item_not_found", "Cart item was not found")
        db.delete(item)
        cart.version += 1
        cart.updated_at = utc_now()
        db.flush()
        if db.scalar(select(CartItem.cart_id).where(CartItem.cart_id == cart.id).limit(1)) is None:
            cart.restaurant_id = None
        _invalidate_confirmations(db, cart)
        db.flush()
        result = _cart_view(db, cart)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
