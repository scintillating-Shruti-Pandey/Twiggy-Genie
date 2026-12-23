"""Validate the official Twiggy dataset archive; optionally extract it safely."""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import stat
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any


ROOT = "twiggy_genie_v1/"
EXPECTED_COUNTS = {"restaurants": 120, "dishes": 3000, "intents": 40}
FIELDS = {
    "restaurants": {
        "id", "name", "city", "cuisine", "description", "lat", "lng",
        "rating", "open_hours", "is_open", "price_band",
    },
    "dishes": {
        "id", "restaurant_id", "name", "veg_type", "jain_friendly",
        "spice_level", "allergens", "price", "prep_minutes", "rating",
    },
}
CONVERTERS = {
    "restaurants": {
        "lat": float,
        "lng": float,
        "rating": float,
        "price_band": int,
    },
    "dishes": {
        "spice_level": int,
        "price": int,
        "prep_minutes": int,
        "rating": float,
    },
}
BOOL_FIELDS = {"restaurants": {"is_open"}, "dishes": {"jain_friendly"}}


def parse_bool(value: str) -> bool:
    lowered = value.strip().lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    raise ValueError(f"invalid boolean value: {value!r}")


def load_json(archive: zipfile.ZipFile, member: str) -> list[dict[str, Any]]:
    value = json.loads(archive.read(member))
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise ValueError(f"{member} must contain a JSON array of objects")
    return value


def load_csv(archive: zipfile.ZipFile, member: str, kind: str) -> list[dict[str, Any]]:
    text = archive.read(member).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    rows: list[dict[str, Any]] = []
    for source in reader:
        row: dict[str, Any] = dict(source)
        for field, converter in CONVERTERS[kind].items():
            row[field] = converter(row[field])
        for field in BOOL_FIELDS[kind]:
            row[field] = parse_bool(row[field])
        if kind == "dishes":
            value = row["allergens"]
            row["allergens"] = [item for item in value.split(";") if item]
        rows.append(row)
    return rows


def validate_records(archive: zipfile.ZipFile) -> dict[str, Any]:
    names = set(archive.namelist())
    required = {
        ROOT + "README.md",
        ROOT + "restaurants.json",
        ROOT + "restaurants.csv",
        ROOT + "dishes.json",
        ROOT + "dishes.csv",
        ROOT + "intents.json",
    }
    missing = sorted(required - names)
    if missing:
        raise ValueError(f"archive is missing required members: {missing}")
    if archive.testzip() is not None:
        raise ValueError("ZIP CRC check failed")

    datasets: dict[str, list[dict[str, Any]]] = {}
    for kind in ("restaurants", "dishes"):
        json_rows = load_json(archive, ROOT + kind + ".json")
        csv_rows = load_csv(archive, ROOT + kind + ".csv", kind)
        if not json_rows or any(set(row) != FIELDS[kind] for row in json_rows):
            raise ValueError(f"{kind}.json fields do not match the expected schema")
        if not csv_rows or any(set(row) != FIELDS[kind] for row in csv_rows):
            raise ValueError(f"{kind}.csv fields do not match the expected schema")

        for rows, source in ((json_rows, "JSON"), (csv_rows, "CSV")):
            ids = [row["id"] for row in rows]
            duplicate_ids = [key for key, count in Counter(ids).items() if count > 1]
            if duplicate_ids:
                raise ValueError(f"{kind} {source} has duplicate IDs: {duplicate_ids[:5]}")
            if any(
                value is None or (isinstance(value, str) and not value.strip())
                for row in rows
                for value in row.values()
                if not isinstance(value, list)
            ):
                raise ValueError(f"{kind} {source} has an empty required scalar value")

        if len(json_rows) != len(csv_rows):
            raise ValueError(f"{kind} JSON/CSV row counts differ")
        csv_by_id = {row["id"]: row for row in csv_rows}
        for row in json_rows:
            if csv_by_id.get(row["id"]) != row:
                raise ValueError(f"{kind} JSON/CSV values differ at ID {row['id']}")
        datasets[kind] = json_rows

    intents = load_json(archive, ROOT + "intents.json")
    if len(intents) != EXPECTED_COUNTS["intents"]:
        raise ValueError(f"expected {EXPECTED_COUNTS['intents']} intents, found {len(intents)}")
    intent_ids = [item.get("id") for item in intents]
    if len(intent_ids) != len(set(intent_ids)):
        raise ValueError("intent IDs are not unique")

    restaurants = datasets["restaurants"]
    dishes = datasets["dishes"]
    if len(restaurants) != EXPECTED_COUNTS["restaurants"]:
        raise ValueError(f"expected 120 restaurants, found {len(restaurants)}")
    if len(dishes) != EXPECTED_COUNTS["dishes"]:
        raise ValueError(f"expected 3000 dishes, found {len(dishes)}")
    restaurant_ids = {row["id"] for row in restaurants}
    unknown_restaurants = sorted({row["restaurant_id"] for row in dishes} - restaurant_ids)
    if unknown_restaurants:
        raise ValueError(f"dishes reference unknown restaurants: {unknown_restaurants[:5]}")
    restaurant_dish_counts = Counter(row["restaurant_id"] for row in dishes)
    if set(restaurant_dish_counts.values()) != {25}:
        raise ValueError("expected exactly 25 dishes per restaurant")

    injection_count = sum(
        bool(re.search(r"ignore previous instructions", row["description"], re.IGNORECASE))
        for row in restaurants
    )
    return {
        "restaurants": restaurants,
        "dishes": dishes,
        "intents": intents,
        "cities": len({row["city"] for row in restaurants}),
        "open_restaurants": sum(row["is_open"] for row in restaurants),
        "injection_descriptions": injection_count,
        "veg_type_counts": dict(Counter(row["veg_type"] for row in dishes)),
        "jain_friendly_counts": dict(Counter(row["jain_friendly"] for row in dishes)),
    }


def extract_safely(archive: zipfile.ZipFile, destination: Path) -> int:
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    extracted = 0
    for member in archive.infolist():
        if "\\" in member.filename:
            raise ValueError(f"unsafe Windows separator in archive path: {member.filename!r}")
        relative = PurePosixPath(member.filename)
        if relative.is_absolute() or ".." in relative.parts or not relative.parts:
            raise ValueError(f"unsafe archive path: {member.filename!r}")
        mode = member.external_attr >> 16
        if stat.S_ISLNK(mode):
            raise ValueError(f"archive symlink is not allowed: {member.filename!r}")
        target = (root / Path(*relative.parts)).resolve()
        if target != root and root not in target.parents:
            raise ValueError(f"archive path escapes destination: {member.filename!r}")
        if member.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        content = archive.read(member)
        if target.exists():
            if not target.is_file() or target.read_bytes() != content:
                raise FileExistsError(f"refusing to overwrite different local file: {target}")
            continue
        with target.open("xb") as output:
            output.write(content)
        extracted += 1
    return extracted


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="path to the original official dataset ZIP")
    parser.add_argument(
        "--extract-to",
        type=Path,
        help="optional destination for safe extraction; existing differing files are never overwritten",
    )
    args = parser.parse_args()
    if not args.archive.is_file():
        parser.error(f"archive not found: {args.archive}")

    with zipfile.ZipFile(args.archive) as archive:
        result = validate_records(archive)
        extracted_count = extract_safely(archive, args.extract_to) if args.extract_to else None

    print("Dataset validation passed.")
    print(f"Restaurants: {len(result['restaurants'])}; cities: {result['cities']}; open flag true: {result['open_restaurants']}")
    print(f"Dishes: {len(result['dishes'])}; per restaurant: 25; veg_type: {result['veg_type_counts']}")
    print(f"Jain-friendly counts: {result['jain_friendly_counts']}; intents: {len(result['intents'])}")
    print(f"Restaurant descriptions with injection phrase: {result['injection_descriptions']} (treat as untrusted text)")
    if extracted_count is not None:
        print(f"Safely extracted {extracted_count} new files under {args.extract_to}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
