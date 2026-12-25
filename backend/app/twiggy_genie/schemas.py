"""Validated request and response schemas for account/profile operations."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]


class EvalTokenRequest(BaseModel):
    diet: Diet
    allergens: list[str] = Field(max_length=32)
    city: str = Field(min_length=1, max_length=100)
    budget: Decimal = Field(ge=0, le=100000)

    @field_validator("allergens")
    @classmethod
    def normalize_allergens(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(value.strip().lower() for value in values))

    @field_validator("city")
    @classmethod
    def normalize_city(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("city must not be empty")
        return value


class AddressInput(BaseModel):
    label: str | None = Field(default=None, max_length=80)
    address_text: str = Field(min_length=1, max_length=2000)
    city: str = Field(min_length=1, max_length=100)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    is_default: bool = False

    @model_validator(mode="after")
    def coordinates_are_a_pair(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        return self


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=256)
    diet: Diet
    allergens: list[str] = Field(default_factory=list, max_length=32)
    city: str = Field(min_length=1, max_length=100)
    budget: Decimal | None = Field(default=None, ge=0, le=100000)
    initial_address: AddressInput | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().casefold()
        if value.count("@") != 1 or any(ch.isspace() for ch in value):
            raise ValueError("enter a valid email address")
        local, domain = value.split("@", 1)
        if not local or "." not in domain or domain.startswith(".") or domain.endswith("."):
            raise ValueError("enter a valid email address")
        return value

    @field_validator("allergens")
    @classmethod
    def normalize_allergens(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(value.strip().lower() for value in values))

    @field_validator("city")
    @classmethod
    def normalize_city(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("city must not be empty")
        return value


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().casefold()


class ProfilePatch(BaseModel):
    diet: Diet | None = None
    allergens: list[str] | None = Field(default=None, max_length=32)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    budget: Decimal | None = Field(default=None, ge=0, le=100000)

    @field_validator("allergens")
    @classmethod
    def normalize_allergens(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return values
        return list(dict.fromkeys(value.strip().lower() for value in values))

    @field_validator("city")
    @classmethod
    def normalize_city(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @model_validator(mode="after")
    def require_a_change(self):
        if not self.model_fields_set:
            raise ValueError("provide at least one profile field to update")
        if "diet" in self.model_fields_set and self.diet is None:
            raise ValueError("diet cannot be null")
        if "allergens" in self.model_fields_set and self.allergens is None:
            raise ValueError("allergens cannot be null; use an empty list to clear them")
        if "city" in self.model_fields_set and self.city is None:
            raise ValueError("city cannot be null")
        return self


class AddressPatch(BaseModel):
    label: str | None = Field(default=None, max_length=80)
    address_text: str | None = Field(default=None, min_length=1, max_length=2000)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    is_default: bool | None = None

    @model_validator(mode="after")
    def validate_patch(self):
        if not self.model_fields_set:
            raise ValueError("provide at least one address field to update")
        lat_given = "latitude" in self.model_fields_set
        lng_given = "longitude" in self.model_fields_set
        if lat_given != lng_given:
            raise ValueError("latitude and longitude must be updated together")
        if lat_given and (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        return self


class AddressResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    label: str | None
    address_text: str
    city: str
    latitude: Decimal | None
    longitude: Decimal | None
    is_default: bool
