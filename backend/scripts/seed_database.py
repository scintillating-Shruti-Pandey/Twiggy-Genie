"""Import the inspected JSON catalogue into the local PostgreSQL database."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from twiggy_genie.commerce import DISH_DIET_CLASSES, KNOWN_ALLERGENS
from twiggy_genie.db import make_engine
from twiggy_genie.models import Dish, DishAllergen, Restaurant


def load_rows(path: Path, required: set[str]) -> list[dict[str, Any]]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise ValueError(f"{path.name} must contain a JSON array of objects")
    for row_number, row in enumerate(value, start=1):
        missing = required - row.keys()
        if missing:
            raise ValueError(f"{path.name} row {row_number} missing fields: {sorted(missing)}")
    return value


def decimal_value(value: Any, field: str, row_id: str) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except Exception as exc:
        raise ValueError(f"{field} is not numeric for {row_id}") from exc


def chunks(rows: list[dict[str, Any]], size: int = 500):
    for start in range(0, len(rows), size):
        yield rows[start : start + size]


def prepare_restaurants(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for row in rows:
        rid = row["id"]
        result.append(
            {
                "id": rid,
                "name": row["name"],
                "city": row["city"],
                "cuisine": row.get("cuisine"),
                # Preserve catalogue prose as untrusted source data.
                "description": row.get("description"),
                "latitude": decimal_value(row.get("lat"), "lat", rid),
                "longitude": decimal_value(row.get("lng"), "lng", rid),
                "rating": decimal_value(row.get("rating"), "rating", rid),
                "open_hours": row.get("open_hours"),
                "is_open": row["is_open"],
                "price_band": row.get("price_band"),
            }
        )
    return result


def prepare_dishes(rows: list[dict[str, Any]], restaurant_ids: set[str]):
    dishes = []
    allergens = []
    seen_ids: set[str] = set()
    for row in rows:
        did = row["id"]
        rid = row["restaurant_id"]
        if did in seen_ids:
            raise ValueError(f"duplicate dish id {did}")
        seen_ids.add(did)
        if rid not in restaurant_ids:
            raise ValueError(f"dish {did} references missing restaurant {rid}")
        labels = row.get("allergens")
        if not isinstance(labels, list) or not all(isinstance(label, str) for label in labels):
            raise ValueError(f"dish {did} has an invalid allergens field")
        unknown_allergens = set(labels) - KNOWN_ALLERGENS
        if unknown_allergens:
            raise ValueError(f"dish {did} has unsupported allergen labels: {sorted(unknown_allergens)}")
        diet_class = row["veg_type"]
        if not isinstance(diet_class, str) or diet_class not in DISH_DIET_CLASSES:
            raise ValueError(f"dish {did} has an unsupported dietary classification")
        dishes.append(
            {
                "id": did,
                "restaurant_id": rid,
                "name": row["name"],
                "description": None,
                "diet_class": diet_class,
                "jain_friendly": row["jain_friendly"],
                "spice_level": row["spice_level"],
                "price": decimal_value(row["price"], "price", did),
                "prep_minutes": row["prep_minutes"],
                "rating": decimal_value(row.get("rating"), "rating", did),
            }
        )
        allergens.extend({"dish_id": did, "allergen": label} for label in dict.fromkeys(labels))
    return dishes, allergens


def seed(data_dir: Path) -> tuple[int, int, int]:
    restaurant_rows = load_rows(
        data_dir / "restaurants.json",
        {"id", "name", "city", "cuisine", "description", "lat", "lng", "rating", "open_hours", "is_open", "price_band"},
    )
    dish_rows = load_rows(
        data_dir / "dishes.json",
        {"id", "restaurant_id", "name", "veg_type", "jain_friendly", "spice_level", "allergens", "price", "prep_minutes", "rating"},
    )
    restaurants = prepare_restaurants(restaurant_rows)
    restaurant_ids = {row["id"] for row in restaurants}
    if len(restaurant_ids) != len(restaurants):
        raise ValueError("duplicate restaurant ids")
    dishes, allergens = prepare_dishes(dish_rows, restaurant_ids)

    engine = make_engine()
    try:
        with engine.begin() as connection:
            for batch in chunks(restaurants):
                stmt = insert(Restaurant).values(batch)
                stmt = stmt.on_conflict_do_update(
                    index_elements=[Restaurant.id],
                    set_={key: getattr(stmt.excluded, key) for key in batch[0] if key != "id"},
                )
                connection.execute(stmt)
            for batch in chunks(dishes):
                stmt = insert(Dish).values(batch)
                stmt = stmt.on_conflict_do_update(
                    index_elements=[Dish.id],
                    set_={key: getattr(stmt.excluded, key) for key in batch[0] if key != "id"},
                )
                connection.execute(stmt)
            connection.execute(delete(DishAllergen))
            for batch in chunks(allergens):
                connection.execute(insert(DishAllergen).values(batch).on_conflict_do_nothing())

            db_restaurants = connection.scalar(select(func.count()).select_from(Restaurant))
            db_dishes = connection.scalar(select(func.count()).select_from(Dish))
            db_allergens = connection.scalar(select(func.count()).select_from(DishAllergen))
            if db_restaurants < len(restaurants) or db_dishes < len(dishes) or db_allergens != len(allergens):
                raise RuntimeError("post-import row counts do not match the imported source")
        return len(restaurants), len(dishes), len(allergens)
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data/local/dataset/twiggy_genie_v1"),
        help="directory containing the validated restaurants.json and dishes.json",
    )
    args = parser.parse_args()
    restaurants, dishes, allergens = seed(args.data_dir)
    print(f"Seeded {restaurants} restaurants, {dishes} dishes, and {allergens} dish-allergen rows.")


if __name__ == "__main__":
    main()
