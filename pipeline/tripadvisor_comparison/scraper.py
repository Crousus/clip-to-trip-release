"""
Google Maps Places scraper for Clip-to-Trip comparison study.

Originally designed for TripAdvisor, pivoted to Google Maps Places API because
TripAdvisor is protected by Cloudflare JS challenge (headless browsers fully blocked).
Google Maps is a stronger baseline for the thesis comparison:
  - Clip-to-Trip already stores google_place_id → exact matching (no fuzzy needed)
  - Official API: reproducible, no ToS issues, citable in thesis
  - Google Maps is the world's most-used travel planning tool

Uses the Google Maps Places API (New) textSearch to collect prominent tourist
attractions and restaurants for Seoul and Rome, scored by:
    prominence = rating × log10(user_ratings_total + 1)

Usage:
    python scraper.py --city seoul  --output data/places_seoul.json
    python scraper.py --city rome   --output data/places_rome.json
    python scraper.py --city zurich --output data/places_zurich.json
    python scraper.py --city seoul --limit 50 --output data/test_seoul.json

Requires: GOOGLE_API_KEY_PLACES in ../config.env
"""

import argparse
import json
import math
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

# Load local .env first; fall back to parent pipeline config.env
_here = Path(__file__).parent
load_dotenv(_here / ".env")
load_dotenv(_here.parent / "config.env")  # fallback, does not override already-set vars
API_KEY = os.getenv("GOOGLE_API_KEY_PLACES", "")

PLACES_TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"

# Search queries per city — covers both landmark/cultural and food/cafe content
# to match Clip-to-Trip's category distribution (which is heavy on food/cafe)
CITY_QUERIES = {
    "seoul": [
        "top tourist attractions in Seoul Korea",
        "best restaurants in Seoul Korea",
        "best cafes coffee shops in Seoul Korea",
        "popular markets shopping Seoul Korea",
        "nature parks hiking Seoul Korea",
        "cultural sites museums Seoul Korea",
        "nightlife bars Seoul Korea",
    ],
    "rome": [
        "top tourist attractions in Rome Italy",
        "best restaurants in Rome Italy",
        "best cafes coffee shops in Rome Italy",
        "popular markets shopping Rome Italy",
        "nature parks gardens Rome Italy",
        "cultural sites museums Rome Italy",
        "nightlife bars Rome Italy",
    ],
    "zurich": [
        "top tourist attractions in Zurich Switzerland",
        "best restaurants in Zurich Switzerland",
        "best cafes coffee shops in Zurich Switzerland",
        "popular markets shopping Zurich Switzerland",
        "nature parks gardens Zurich Switzerland",
        "cultural sites museums Zurich Switzerland",
        "nightlife bars Zurich Switzerland",
    ],
    # --- Country-reference auxiliary cities (S4) ----------------------------
    # Output JSONs feed `build_country_reference.py` which unions top-N per
    # city into per-country reference sets. These cities are NOT pipeline
    # datasets — they exist only as scraper fixtures.
    "busan": [
        "top tourist attractions in Busan Korea",
        "best restaurants in Busan Korea",
        "best cafes coffee shops in Busan Korea",
        "popular markets shopping Busan Korea",
        "nature parks gardens Busan Korea",
        "cultural sites museums Busan Korea",
        "nightlife bars Busan Korea",
    ],
    "jeju": [
        "top tourist attractions in Jeju Korea",
        "best restaurants in Jeju Korea",
        "best cafes coffee shops in Jeju Korea",
        "popular markets shopping Jeju Korea",
        "nature parks gardens Jeju Korea",
        "cultural sites museums Jeju Korea",
        "nightlife bars Jeju Korea",
    ],
    "florence": [
        "top tourist attractions in Florence Italy",
        "best restaurants in Florence Italy",
        "best cafes coffee shops in Florence Italy",
        "popular markets shopping Florence Italy",
        "nature parks gardens Florence Italy",
        "cultural sites museums Florence Italy",
        "nightlife bars Florence Italy",
    ],
    "venice": [
        "top tourist attractions in Venice Italy",
        "best restaurants in Venice Italy",
        "best cafes coffee shops in Venice Italy",
        "popular markets shopping Venice Italy",
        "nature parks gardens Venice Italy",
        "cultural sites museums Venice Italy",
        "nightlife bars Venice Italy",
    ],
    "milan": [
        "top tourist attractions in Milan Italy",
        "best restaurants in Milan Italy",
        "best cafes coffee shops in Milan Italy",
        "popular markets shopping Milan Italy",
        "nature parks gardens Milan Italy",
        "cultural sites museums Milan Italy",
        "nightlife bars Milan Italy",
    ],
    "bern": [
        "top tourist attractions in Bern Switzerland",
        "best restaurants in Bern Switzerland",
        "best cafes coffee shops in Bern Switzerland",
        "popular markets shopping Bern Switzerland",
        "nature parks gardens Bern Switzerland",
        "cultural sites museums Bern Switzerland",
        "nightlife bars Bern Switzerland",
    ],
    "interlaken": [
        "top tourist attractions in Interlaken Switzerland",
        "best restaurants in Interlaken Switzerland",
        "best cafes coffee shops in Interlaken Switzerland",
        "popular markets shopping Interlaken Switzerland",
        "nature parks gardens Interlaken Switzerland",
        "cultural sites museums Interlaken Switzerland",
        "nightlife bars Interlaken Switzerland",
    ],
    "lucerne": [
        "top tourist attractions in Lucerne Switzerland",
        "best restaurants in Lucerne Switzerland",
        "best cafes coffee shops in Lucerne Switzerland",
        "popular markets shopping Lucerne Switzerland",
        "nature parks gardens Lucerne Switzerland",
        "cultural sites museums Lucerne Switzerland",
        "nightlife bars Lucerne Switzerland",
    ],
    "geneva": [
        "top tourist attractions in Geneva Switzerland",
        "best restaurants in Geneva Switzerland",
        "best cafes coffee shops in Geneva Switzerland",
        "popular markets shopping Geneva Switzerland",
        "nature parks gardens Geneva Switzerland",
        "cultural sites museums Geneva Switzerland",
        "nightlife bars Geneva Switzerland",
    ],
}

# Fields to request from the Places API (New)
FIELD_MASK = ",".join([
    "places.id",
    "places.displayName",
    "places.formattedAddress",
    "places.location",
    "places.rating",
    "places.userRatingCount",
    "places.priceLevel",
    "places.types",
    "places.primaryType",
    "places.primaryTypeDisplayName",
    "places.editorialSummary",
    "places.regularOpeningHours",
    "places.websiteUri",
    "places.googleMapsUri",
])

# Google Maps place types → Clip-to-Trip categories
GMAPS_TYPE_TO_CTC = {
    "restaurant": "Food",
    "food": "Food",
    "meal_takeaway": "Food",
    "meal_delivery": "Food",
    "cafe": "Cafe",
    "coffee_shop": "Cafe",
    "bakery": "Cafe",
    "dessert_restaurant": "Cafe",
    "dessert_shop": "Cafe",
    "tea_house": "Cafe",
    "shopping_mall": "Shopping",
    "store": "Shopping",
    "market": "Shopping",
    "clothing_store": "Shopping",
    "department_store": "Shopping",
    "tourist_attraction": "Cultural Experience",
    "museum": "Cultural Experience",
    "art_gallery": "Cultural Experience",
    "historical_landmark": "Cultural Experience",
    "cultural_center": "Cultural Experience",
    "place_of_worship": "Cultural Experience",
    "heritage_building": "Cultural Experience",
    "temple": "Cultural Experience",
    "palace": "Cultural Experience",
    "park": "Nature",
    "national_park": "Nature",
    "botanical_garden": "Nature",
    "beach": "Nature",
    "mountain": "Nature",
    "hiking_area": "Nature",
    "night_club": "Nightlife",
    "bar": "Nightlife",
    "pub": "Nightlife",
    "comedy_club": "Entertainment",
    "amusement_park": "Entertainment",
    "movie_theater": "Entertainment",
    "performing_arts_theater": "Entertainment",
    "spa": "Entertainment",
    "lodging": "Accommodation",
    "hotel": "Accommodation",
}

# Google Maps price level mapping → Clip-to-Trip estimated_cost
PRICE_LEVEL_MAP = {
    "PRICE_LEVEL_FREE": "Free",
    "PRICE_LEVEL_INEXPENSIVE": "$",
    "PRICE_LEVEL_MODERATE": "$$",
    "PRICE_LEVEL_EXPENSIVE": "$$$",
    "PRICE_LEVEL_VERY_EXPENSIVE": "$$$",
}


# ---------------------------------------------------------------------------
# API calls
# ---------------------------------------------------------------------------

def text_search(query: str, max_results: int = 20) -> list[dict]:
    """Call Places API (New) textSearch and return raw place list."""
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": API_KEY,
        "X-Goog-FieldMask": FIELD_MASK,
    }
    body = {
        "textQuery": query,
        "maxResultCount": min(max_results, 20),  # API max per page is 20
        "languageCode": "en",
    }
    resp = requests.post(PLACES_TEXT_SEARCH_URL, headers=headers, json=body, timeout=15)
    resp.raise_for_status()
    return resp.json().get("places", [])


def parse_place(raw: dict) -> dict:
    """Normalise a raw Places API result into the comparison schema."""
    place_id = raw.get("id", "")
    name = raw.get("displayName", {}).get("text", "")
    address = raw.get("formattedAddress", "")
    loc = raw.get("location", {})
    lat = loc.get("latitude")
    lng = loc.get("longitude")
    rating = raw.get("rating")
    review_count = raw.get("userRatingCount", 0)
    price_raw = raw.get("priceLevel", "")
    price_tier = PRICE_LEVEL_MAP.get(price_raw, "Unknown")
    types = raw.get("types", [])
    primary_type = raw.get("primaryType", "")
    primary_type_display = raw.get("primaryTypeDisplayName", {}).get("text", primary_type)
    description = raw.get("editorialSummary", {}).get("text", "")
    website = raw.get("websiteUri", "")
    maps_uri = raw.get("googleMapsUri", "")

    # Map to Clip-to-Trip category
    ctc_category = "Other"
    for t in [primary_type] + types:
        mapped = GMAPS_TYPE_TO_CTC.get(t.lower())
        if mapped:
            ctc_category = mapped
            break

    # Prominence score: rating × log10(reviews+1)
    prominence = round(
        (rating or 0) * math.log10(max(review_count, 1) + 1), 3
    )

    return {
        "google_place_id": place_id,
        "name": name,
        "address": address,
        "latitude": lat,
        "longitude": lng,
        "rating": rating,
        "review_count": review_count,
        "price_tier": price_tier,
        "primary_type": primary_type_display,
        "types": types,
        "ctc_category": ctc_category,
        "description": description,
        "website": website,
        "maps_uri": maps_uri,
        "prominence_score": prominence,
        "source": "google_maps_places_api",
    }


# ---------------------------------------------------------------------------
# Main collection routine
# ---------------------------------------------------------------------------

def collect_city(city: str, limit: int | None = None) -> list[dict]:
    if not API_KEY:
        raise ValueError("GOOGLE_API_KEY_PLACES not set in config.env")

    queries = CITY_QUERIES[city]
    all_places: dict[str, dict] = {}  # keyed by google_place_id for deduplication

    for i, query in enumerate(queries):
        print(f"  [{i+1}/{len(queries)}] Query: {query}")
        try:
            results = text_search(query, max_results=20)
            new = 0
            for raw in results:
                place = parse_place(raw)
                pid = place["google_place_id"]
                if pid and pid not in all_places:
                    all_places[pid] = place
                    new += 1
            print(f"    → {len(results)} results, {new} new unique places")
        except Exception as e:
            print(f"    [ERROR] {e}")

        time.sleep(0.3)  # gentle rate limiting

    # Sort by prominence score descending
    places = sorted(all_places.values(), key=lambda p: p["prominence_score"], reverse=True)

    # Assign ranking (1 = most prominent)
    for rank, place in enumerate(places, start=1):
        place["ranking"] = rank

    if limit:
        places = places[:limit]

    return places


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Collect Google Maps Places for Clip-to-Trip comparison")
    parser.add_argument(
        "--city",
        choices=[
            "seoul", "rome", "zurich",                      # primary city scopes
            "busan", "jeju",                                # KR country-reference aux
            "florence", "venice", "milan",                  # IT country-reference aux
            "bern", "interlaken", "lucerne", "geneva",      # CH country-reference aux
        ],
        required=True,
    )
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=None, help="Cap total places (for testing)")
    args = parser.parse_args()

    output_path = args.output or (
        Path(__file__).parent / f"data/places_{args.city}.json"
    )

    print(f"\n{'='*60}")
    print(f"Collecting Google Maps Places: {args.city.upper()}")
    print(f"{'='*60}\n")

    places = collect_city(args.city, args.limit)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(places, f, ensure_ascii=False, indent=2)

    print(f"\n{'='*60}")
    print(f"Total unique places: {len(places)}")
    print(f"With coordinates:    {sum(1 for p in places if p['latitude'])}")
    cat_counts = {}
    for p in places:
        cat_counts[p["ctc_category"]] = cat_counts.get(p["ctc_category"], 0) + 1
    for cat, count in sorted(cat_counts.items(), key=lambda x: -x[1]):
        print(f"  {cat:<25} {count}")
    print(f"\nSaved to {output_path}")


if __name__ == "__main__":
    main()
