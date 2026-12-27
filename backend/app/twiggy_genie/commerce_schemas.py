"""Typed REST representations for the shared commerce services."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class DishView(BaseModel):
    id: str
    name: str
    diet_class: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    allergens: list[str]
    spice_level: int = Field(ge=0, le=5)
    price: Decimal
    prep_minutes: int
    rating: Decimal | None
    eligible: bool
    restrictions: list[Literal["diet", "allergen"]]


class RestaurantSearchResult(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str | None
    description: str | None
    rating: Decimal | None
    price_band: int | None
    is_open: bool
    open_hours: str | None
    eta_minutes: int
    matching_dishes: list[DishView]


class RestaurantMenu(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str | None
    description: str | None
    rating: Decimal | None
    price_band: int | None
    is_open: bool
    open_hours: str | None
    dishes: list[DishView]


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal
    diet_class: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    allergens: list[str]
    spice_level: int
    prep_minutes: int


class CartView(BaseModel):
    id: UUID | None
    version: int
    restaurant_id: str | None
    restaurant_name: str | None
    is_open: bool | None
    items: list[CartLine]
    subtotal: Decimal
    total: Decimal


class CartItemInput(BaseModel):
    dish_id: str = Field(min_length=1, max_length=8)
    quantity: int = Field(ge=1, le=99)


class CartQuantityInput(BaseModel):
    quantity: int = Field(ge=1, le=99)


class OrderPreview(BaseModel):
    confirmation_id: str
    expires_at: datetime
    additional_confirmation_required: bool
    restaurant: dict[str, str]
    items: list[CartLine]
    subtotal: Decimal
    total: Decimal
    eta_minutes: int
    address_snapshot: str


class HighValueConfirmationResponse(BaseModel):
    high_value_confirmation_id: str
    expires_at: datetime


class OrderItemView(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class OrderStatusEvent(BaseModel):
    from_status: str | None
    to_status: str
    created_at: datetime


class OrderView(BaseModel):
    id: UUID
    status: Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]
    restaurant_id: str
    restaurant_name: str
    address_snapshot: str
    subtotal: Decimal
    total: Decimal
    eta_minutes: int
    created_at: datetime
    items: list[OrderItemView]
    status_history: list[OrderStatusEvent]


class OrderHistoryItem(BaseModel):
    id: UUID
    status: Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]
    restaurant_name: str
    total: Decimal
    eta_minutes: int
    created_at: datetime


class PlaceOrderInput(BaseModel):
    confirmation_id: str = Field(min_length=40, max_length=128)
    high_value_confirmation_id: str | None = Field(default=None, min_length=40, max_length=128)
