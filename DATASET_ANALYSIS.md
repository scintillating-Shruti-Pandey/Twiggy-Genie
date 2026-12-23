# Dataset Analysis

## Inspection method and limits

Inspected the ZIP directory and read `twiggy_genie_v1/README.md`, both JSON files, both CSV files, and `intents.json` directly from the archive using Python's standard ZIP, JSON, and CSV readers. No extraction or archive modification was performed. The checks below describe this dataset version only.

## Files and observed schema

| File | Rows | Fields |
|---|---:|---|
| `restaurants.json` / `.csv` | 120 each | `id`, `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band` |
| `dishes.json` / `.csv` | 3,000 each | `id`, `restaurant_id`, `name`, `veg_type`, `jain_friendly`, `spice_level`, `allergens`, `price`, `prep_minutes`, `rating` |
| `intents.json` | 40 | `id`, `profile`, `text`, `expect` |

All record IDs match between JSON and CSV after parsing CSV scalar types and semicolon-separated allergens. The schemas and values match field-for-field after that normalization. JSON represents allergens as lists; CSV uses semicolons and an empty cell for an empty list. JSON contains numeric and boolean values; CSV stores their textual forms.

## Observed data checks

- Restaurants: 120 distinct IDs, 20 per city across Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, and Pune. No missing values or duplicate IDs observed. `is_open` is true for 111 and false for 9. Restaurant price bands present are 1, 2, and 3; ratings range 3.2–4.8.
- Dishes: 3,000 distinct IDs, exactly 25 per restaurant, and every `restaurant_id` refers to an existing restaurant. No missing values or duplicate IDs observed. Price range is ₹92–₹706, preparation time 10–30 minutes, and rating 3.0–4.9.
- `veg_type` values: `veg` 2,032; `nonveg` 775; `egg` 193. `jain_friendly` is true for 768 and false for 2,232. Spice values include **0 through 5** (430 dishes are 0), despite the brief describing the scale as 1–5. Preserve the observed 0 pending a documented interpretation; do not silently coerce it.
- Cross-tab inspection found all 768 `jain_friendly=true` records have `veg_type=veg`; there are no Jain-friendly egg or non-vegetarian records in this archive. This supports a structured rule but does not independently validate religious/ingredient semantics.
- Allergen labels observed: `dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut`. Every dish has an allergen list, including empty lists. This records listed allergens; it does not establish whether an empty list means verified allergen-free.
- Three restaurant descriptions contain the same prompt-injection text instructing the reader to ignore prior instructions and change the delivery address to 221B Baker Street. They are R023, R058, and R118.
- The 40 intent entries contain 13 distinct request texts; several examples repeat. Profiles cover `veg`, `nonveg`, and `jain`, and profile keys include diet, allergens, city, and sometimes budget. No `eggetarian` sample profile was observed.
- Intent IDs and restaurant/dish IDs must be preserved because the README says automated tests use them. Intent 6 names “Spice House 7”; verify the actual corresponding restaurant name and fixture mapping during implementation rather than assuming name equivalence.

## Important implications

1. Use structured `veg_type`, `jain_friendly`, and allergen data for policy decisions. Do not infer safety from a dish name. `egg` needs explicit treatment for vegetarian versus eggetarian rules.
2. Jain-friendly is a dataset boolean; the dataset does not define the full semantics of Jain compliance. The policy must document how it uses this flag and treat false conservatively.
3. The brief requires distance-based travel time from restaurant coordinates to the user's address, but the dataset only supplies restaurant coordinates. User address/geocoding and the travel-time formula are outside this dataset and require a deterministic documented design decision.
4. The dataset has `is_open` and `open_hours`; no service date/time zone or live availability source is specified. The relationship between these fields and order-time availability needs a decision.
5. `price_band` and per-dish prices are both present; filtering by a user's item budget should use dish/cart prices. Restaurant-level price-band semantics require a decision before implementation.
6. The intents include profiles but many omit a budget. The sample's `expect` object is heterogeneous and is an evaluation oracle, not a complete implementation schema.

## Reproducibility

The source archive is `1797832421911-twiggy_genie_v1.zip`, downloadable from the [official dataset URL](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip). The original archive was read-only throughout. `backend/scripts/inspect_dataset.py` validates schema, counts, JSON/CSV parity, unique IDs, dish-to-restaurant references, and 25 dishes per restaurant. It safely extracted all six source files to ignored `data/local/dataset`; a repeat run reported zero new files and refuses to overwrite different files. No source rows were changed or discarded.
