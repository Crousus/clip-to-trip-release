"""
TripAdvisor Content API scraper for Clip-to-Trip comparison study.

Uses the official TripAdvisor Content API (not scraping) to collect top-ranked
attractions and restaurants for Seoul and Rome. Parallels the Google Maps
scraper (scraper.py) in interface and output schema.

API overview:
  - searchforlocations → returns up to 10 location_ids per query
  - getlocationdetails  → full details per location_id including
                          ranking_data.ranking (official TA rank in city)

Budget note: 5,000 requests/month quota.
  ~15 search queries × 2 cities = 30 calls
  ~130 unique IDs × 2 cities = ~260 detail calls
  Total: ~290 calls per full run.

Usage:
    python ta_scraper.py --city seoul  --output data/ta_places_seoul.json
    python ta_scraper.py --city rome   --output data/ta_places_rome.json
    python ta_scraper.py --city zurich --output data/ta_places_zurich.json
    python ta_scraper.py --city seoul --limit 30 --output data/ta_test_seoul.json

Requires: TRIPADVISOR_API_KEY in .env (same directory) or ../config.env
"""

import argparse
import json
import math
import os
import socket
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

# Force IPv4 — TripAdvisor API key whitelist is IPv4-only
_orig_create_connection = socket.create_connection

def _ipv4_create_connection(address, *args, **kwargs):
    host, port = address
    ipv4 = socket.getaddrinfo(host, port, socket.AF_INET)[0][4]
    return _orig_create_connection(ipv4, *args, **kwargs)

socket.create_connection = _ipv4_create_connection

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

_here = Path(__file__).parent
load_dotenv(_here / ".env")
load_dotenv(_here.parent / "config.env")

TA_API_KEY = os.getenv("TRIPADVISOR_API_KEY", "")

TA_BASE = "https://api.content.tripadvisor.com/api/v1/location"

# City-centre coordinates for nearby search fallback
CITY_CENTRES = {
    # Primary city scopes
    "seoul":      "37.5665,126.9780",
    "rome":       "41.9028,12.4964",
    "zurich":     "47.3769,8.5417",
    # Country-reference auxiliary cities (S4) — scraper fixtures, not pipeline datasets
    "busan":      "35.1796,129.0756",
    "jeju":       "33.4996,126.5312",
    "florence":   "43.7696,11.2558",
    "venice":     "45.4408,12.3155",
    "milan":      "45.4642,9.1900",
    "bern":       "46.9480,7.4474",
    "interlaken": "46.6863,7.8632",
    "lucerne":    "47.0502,8.3093",
    "geneva":     "46.2044,6.1432",
}

# Search queries per city (attractions + restaurants/cafes combined)
# Each query returns up to 10 results; deduplication removes repeats.
CITY_QUERIES = {
    "seoul": [
        # Attractions
        ("things to do in Seoul Korea",           "attractions"),
        ("museums Seoul Korea",                   "attractions"),
        ("parks gardens Seoul Korea",             "attractions"),
        ("historical sites landmarks Seoul",      "attractions"),
        ("temples palaces Seoul Korea",           "attractions"),
        ("shopping markets Seoul Korea",          "attractions"),
        ("entertainment Seoul Korea",             "attractions"),
        ("art galleries cultural Seoul",          "attractions"),
        # Food / cafe / nightlife
        ("best restaurants Seoul Korea",          "restaurants"),
        ("cafes coffee Seoul Korea",              "restaurants"),
        ("Korean food street food Seoul",         "restaurants"),
        ("fine dining Seoul Korea",               "restaurants"),
        ("dessert bakery cafes Seoul",            "restaurants"),
        ("bars pubs nightlife Seoul Korea",       "restaurants"),
        ("night markets Seoul Korea",             "restaurants"),
    ],
    "rome": [
        # Attractions
        ("things to do in Rome Italy",            "attractions"),
        ("museums Rome Italy",                    "attractions"),
        ("ancient ruins landmarks Rome",          "attractions"),
        ("churches basilicas Rome Italy",         "attractions"),
        ("parks gardens Rome Italy",              "attractions"),
        ("galleries art Rome Italy",              "attractions"),
        ("piazza squares Rome Italy",             "attractions"),
        ("tours experiences Rome Italy",          "attractions"),
        # Food / cafe / nightlife
        ("best restaurants Rome Italy",           "restaurants"),
        ("cafes coffee bars Rome Italy",          "restaurants"),
        ("Italian food trattoria Rome",           "restaurants"),
        ("fine dining Rome Italy",                "restaurants"),
        ("gelato dessert Rome Italy",             "restaurants"),
        ("wine bars aperitivo Rome Italy",        "restaurants"),
        ("street food Rome Italy",                "restaurants"),
    ],
    "zurich": [
        # Attractions
        ("things to do in Zurich Switzerland",    "attractions"),
        ("museums Zurich Switzerland",            "attractions"),
        ("historical sites landmarks Zurich",     "attractions"),
        ("churches cathedrals Zurich Switzerland","attractions"),
        ("parks gardens Zurich Switzerland",      "attractions"),
        ("art galleries Zurich Switzerland",      "attractions"),
        ("old town Altstadt Zurich",              "attractions"),
        ("lake Zurich viewpoints",                "attractions"),
        # Food / cafe / nightlife
        ("best restaurants Zurich Switzerland",   "restaurants"),
        ("cafes coffee bars Zurich Switzerland",  "restaurants"),
        ("Swiss food fondue raclette Zurich",     "restaurants"),
        ("fine dining Zurich Switzerland",        "restaurants"),
        ("chocolate dessert Zurich Switzerland",  "restaurants"),
        ("wine bars beer Zurich Switzerland",     "restaurants"),
        ("street food Zurich Switzerland",        "restaurants"),
    ],
    # --- Country-reference auxiliary cities (S4) ----------------------------
    # These produce JSON reference fixtures only; `build_country_reference.py`
    # will union top-N per city into per-country reference sets. They are NOT
    # pipeline datasets. Templates follow the per-country shape used by the
    # primary city scope above (KR ← Seoul template, IT ← Rome, CH ← Zurich).
    "busan": [
        ("things to do in Busan Korea",           "attractions"),
        ("museums Busan Korea",                   "attractions"),
        ("parks gardens Busan Korea",             "attractions"),
        ("historical sites landmarks Busan",      "attractions"),
        ("temples Busan Korea",                   "attractions"),
        ("shopping markets Busan Korea",          "attractions"),
        ("beaches Busan Korea",                   "attractions"),
        ("art galleries cultural Busan",          "attractions"),
        ("best restaurants Busan Korea",          "restaurants"),
        ("cafes coffee Busan Korea",              "restaurants"),
        ("Korean food seafood Busan",             "restaurants"),
        ("fine dining Busan Korea",               "restaurants"),
        ("dessert bakery cafes Busan",            "restaurants"),
        ("bars pubs nightlife Busan Korea",       "restaurants"),
        ("night markets Busan Korea",             "restaurants"),
    ],
    "jeju": [
        ("things to do in Jeju Korea",            "attractions"),
        ("museums Jeju Korea",                    "attractions"),
        ("nature parks Jeju Korea",               "attractions"),
        ("historical sites landmarks Jeju",       "attractions"),
        ("waterfalls scenic Jeju",                "attractions"),
        ("beaches Jeju Korea",                    "attractions"),
        ("volcanic Hallasan Jeju",                "attractions"),
        ("art galleries cultural Jeju",           "attractions"),
        ("best restaurants Jeju Korea",           "restaurants"),
        ("cafes coffee Jeju Korea",               "restaurants"),
        ("Korean food seafood Jeju",              "restaurants"),
        ("fine dining Jeju Korea",                "restaurants"),
        ("dessert bakery cafes Jeju",             "restaurants"),
        ("bars pubs nightlife Jeju Korea",        "restaurants"),
        ("street food Jeju Korea",                "restaurants"),
    ],
    "florence": [
        ("things to do in Florence Italy",        "attractions"),
        ("museums Florence Italy",                "attractions"),
        ("Renaissance landmarks Florence",        "attractions"),
        ("churches basilicas Florence Italy",     "attractions"),
        ("parks gardens Florence Italy",          "attractions"),
        ("galleries art Florence Italy",          "attractions"),
        ("piazza squares Florence Italy",         "attractions"),
        ("tours experiences Florence Italy",      "attractions"),
        ("best restaurants Florence Italy",       "restaurants"),
        ("cafes coffee bars Florence Italy",      "restaurants"),
        ("Italian food trattoria Tuscan Florence","restaurants"),
        ("fine dining Florence Italy",            "restaurants"),
        ("gelato dessert Florence Italy",         "restaurants"),
        ("wine bars aperitivo Florence Italy",    "restaurants"),
        ("street food Florence Italy",            "restaurants"),
    ],
    "venice": [
        ("things to do in Venice Italy",          "attractions"),
        ("museums Venice Italy",                  "attractions"),
        ("canals gondolas landmarks Venice",      "attractions"),
        ("churches basilicas Venice Italy",       "attractions"),
        ("islands Murano Burano Venice",          "attractions"),
        ("galleries art Biennale Venice",         "attractions"),
        ("piazza squares Venice Italy",           "attractions"),
        ("tours experiences Venice Italy",        "attractions"),
        ("best restaurants Venice Italy",         "restaurants"),
        ("cafes coffee bars Venice Italy",        "restaurants"),
        ("Italian food cicchetti Venice",         "restaurants"),
        ("fine dining Venice Italy",              "restaurants"),
        ("gelato dessert Venice Italy",           "restaurants"),
        ("wine bars bacaro Venice Italy",         "restaurants"),
        ("street food Venice Italy",              "restaurants"),
    ],
    "milan": [
        ("things to do in Milan Italy",           "attractions"),
        ("museums Milan Italy",                   "attractions"),
        ("Duomo cathedral landmarks Milan",       "attractions"),
        ("churches Milan Italy",                  "attractions"),
        ("parks gardens Milan Italy",             "attractions"),
        ("galleries art Milan Italy",             "attractions"),
        ("shopping fashion Quadrilatero Milan",   "attractions"),
        ("tours experiences Milan Italy",         "attractions"),
        ("best restaurants Milan Italy",          "restaurants"),
        ("cafes coffee bars Milan Italy",         "restaurants"),
        ("Italian food risotto cotoletta Milan",  "restaurants"),
        ("fine dining Milan Italy",               "restaurants"),
        ("gelato dessert Milan Italy",            "restaurants"),
        ("aperitivo Navigli Milan",               "restaurants"),
        ("street food Milan Italy",               "restaurants"),
    ],
    "bern": [
        ("things to do in Bern Switzerland",      "attractions"),
        ("museums Bern Switzerland",              "attractions"),
        ("historical sites landmarks Bern",       "attractions"),
        ("churches cathedrals Bern Switzerland",  "attractions"),
        ("parks gardens Bern Switzerland",        "attractions"),
        ("art galleries Bern Switzerland",        "attractions"),
        ("old town Altstadt Bern",                "attractions"),
        ("Aare river viewpoints Bern",            "attractions"),
        ("best restaurants Bern Switzerland",     "restaurants"),
        ("cafes coffee bars Bern Switzerland",    "restaurants"),
        ("Swiss food fondue raclette Bern",       "restaurants"),
        ("fine dining Bern Switzerland",          "restaurants"),
        ("chocolate dessert Bern Switzerland",    "restaurants"),
        ("wine bars beer Bern Switzerland",       "restaurants"),
        ("street food Bern Switzerland",          "restaurants"),
    ],
    "interlaken": [
        ("things to do in Interlaken Switzerland","attractions"),
        ("museums Interlaken Switzerland",        "attractions"),
        ("mountains hiking Jungfraujoch Interlaken","attractions"),
        ("adventure sports paragliding Interlaken","attractions"),
        ("waterfalls Interlaken Switzerland",     "attractions"),
        ("art galleries Interlaken Switzerland",  "attractions"),
        ("old town Interlaken",                   "attractions"),
        ("lakes Thun Brienz viewpoints",          "attractions"),
        ("best restaurants Interlaken Switzerland","restaurants"),
        ("cafes coffee bars Interlaken Switzerland","restaurants"),
        ("Swiss food fondue raclette Interlaken", "restaurants"),
        ("fine dining Interlaken Switzerland",    "restaurants"),
        ("chocolate dessert Interlaken Switzerland","restaurants"),
        ("wine bars beer Interlaken Switzerland", "restaurants"),
        ("street food Interlaken Switzerland",    "restaurants"),
    ],
    "lucerne": [
        ("things to do in Lucerne Switzerland",   "attractions"),
        ("museums Lucerne Switzerland",           "attractions"),
        ("historical sites Chapel Bridge Lucerne","attractions"),
        ("churches cathedrals Lucerne Switzerland","attractions"),
        ("parks gardens Lucerne Switzerland",     "attractions"),
        ("art galleries Lucerne Switzerland",     "attractions"),
        ("old town Altstadt Lucerne",             "attractions"),
        ("lake Lucerne Pilatus Rigi viewpoints",  "attractions"),
        ("best restaurants Lucerne Switzerland",  "restaurants"),
        ("cafes coffee bars Lucerne Switzerland", "restaurants"),
        ("Swiss food fondue raclette Lucerne",    "restaurants"),
        ("fine dining Lucerne Switzerland",       "restaurants"),
        ("chocolate dessert Lucerne Switzerland", "restaurants"),
        ("wine bars beer Lucerne Switzerland",    "restaurants"),
        ("street food Lucerne Switzerland",       "restaurants"),
    ],
    "geneva": [
        ("things to do in Geneva Switzerland",    "attractions"),
        ("museums Geneva Switzerland",            "attractions"),
        ("historical sites landmarks Geneva",     "attractions"),
        ("churches cathedrals Geneva Switzerland","attractions"),
        ("parks gardens Geneva Switzerland",      "attractions"),
        ("art galleries Geneva Switzerland",      "attractions"),
        ("old town Geneva",                       "attractions"),
        ("Lake Geneva Jet d'Eau viewpoints",      "attractions"),
        ("best restaurants Geneva Switzerland",   "restaurants"),
        ("cafes coffee bars Geneva Switzerland",  "restaurants"),
        ("Swiss food fondue raclette Geneva",     "restaurants"),
        ("fine dining Geneva Switzerland",        "restaurants"),
        ("chocolate dessert Geneva Switzerland",  "restaurants"),
        ("wine bars beer Geneva Switzerland",     "restaurants"),
        ("street food Geneva Switzerland",        "restaurants"),
    ],
}

# TripAdvisor subcategory / category → Clip-to-Trip category
# Checked against TA category taxonomy for attractions and restaurants.
TA_CATEGORY_TO_CTC: dict[str, str] = {
    # Attractions
    "sights & landmarks":             "Cultural Experience",
    "historic sites":                 "Cultural Experience",
    "monuments & statues":            "Cultural Experience",
    "museums":                        "Cultural Experience",
    "art museums":                    "Cultural Experience",
    "specialty museums":              "Cultural Experience",
    "art galleries":                  "Cultural Experience",
    "religious & spiritual sites":    "Cultural Experience",
    "churches & cathedrals":          "Cultural Experience",
    "sacred & religious sites":       "Cultural Experience",
    "architectural buildings":        "Cultural Experience",
    "cultural & theme tours":         "Cultural Experience",
    "palaces":                        "Cultural Experience",
    "castles":                        "Cultural Experience",
    "ruins":                          "Cultural Experience",
    "ancient ruins":                  "Cultural Experience",
    "parks":                          "Nature",
    "gardens":                        "Nature",
    "nature & wildlife areas":        "Nature",
    "forests":                        "Nature",
    "mountains":                      "Nature",
    "beaches":                        "Nature",
    "waterfalls":                     "Nature",
    "scenic walking areas":           "Nature",
    "shopping":                       "Shopping",
    "flea & street markets":          "Shopping",
    "malls & shopping centers":       "Shopping",
    "fashion":                        "Shopping",
    "factory outlets":                "Shopping",
    "nightlife":                      "Nightlife",
    "bars & clubs":                   "Nightlife",
    "lounges":                        "Nightlife",
    "comedy clubs":                   "Nightlife",
    "casinos & gambling":             "Nightlife",
    "fun & games":                    "Entertainment",
    "amusement & theme parks":        "Entertainment",
    "water parks":                    "Entertainment",
    "theaters & concerts":            "Entertainment",
    "spas & wellness":                "Entertainment",
    # Restaurants
    "restaurants":                    "Food",
    "restaurant":                     "Food",
    "food":                           "Food",
    "cafes & coffee shops":           "Cafe",
    "cafe":                           "Cafe",
    "coffee & tea":                   "Cafe",
    "bakeries":                       "Cafe",
    "dessert":                        "Cafe",
    "desserts":                       "Cafe",
    "ice cream":                      "Cafe",
    "bars":                           "Nightlife",
    "bar":                            "Nightlife",
    "pubs":                           "Nightlife",
    "pub":                            "Nightlife",
    "wine bars":                      "Nightlife",
    "beer bars":                      "Nightlife",
}


def _ctc_category(location_details: dict) -> str:
    """Map TripAdvisor category/subcategory fields to CTC category."""
    # Check subcategory first (more specific)
    for sub in location_details.get("subcategory", []):
        name = sub.get("name", "").lower()
        mapped = TA_CATEGORY_TO_CTC.get(name)
        if mapped:
            return mapped

    # Fall back to top-level category
    cat_name = location_details.get("category", {}).get("name", "").lower()
    mapped = TA_CATEGORY_TO_CTC.get(cat_name)
    if mapped:
        return mapped

    # Last resort: groups array
    for group in location_details.get("groups", []):
        for cat in group.get("categories", []):
            name = cat.get("name", "").lower()
            mapped = TA_CATEGORY_TO_CTC.get(name)
            if mapped:
                return mapped

    return "Other"


# ---------------------------------------------------------------------------
# API calls
# ---------------------------------------------------------------------------

def _get(path: str, params: dict) -> dict:
    """GET wrapper with API key injection and error handling."""
    params["key"] = TA_API_KEY
    params["language"] = "en"
    resp = requests.get(path, params=params, timeout=15)
    resp.raise_for_status()
    return resp.json()


def search_locations(query: str, category: str) -> list[dict]:
    """Call Location Search and return list of {location_id, name, address_obj}."""
    data = _get(
        f"{TA_BASE}/search",
        {"searchQuery": query, "category": category},
    )
    return data.get("data", [])


def get_location_details(location_id: int | str) -> dict | None:
    """Fetch full details for a single location_id. Returns None on error."""
    try:
        return _get(f"{TA_BASE}/{location_id}/details", {"currency": "USD"})
    except requests.HTTPError as exc:
        print(f"    [WARN] details {location_id}: HTTP {exc.response.status_code}")
        return None
    except Exception as exc:
        print(f"    [WARN] details {location_id}: {exc}")
        return None


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def parse_details(raw: dict) -> dict:
    """Normalise a TripAdvisor location details response to comparison schema."""
    location_id = raw.get("location_id", "")
    name = raw.get("name", "")
    address = raw.get("address_obj", {}).get("address_string", "")
    lat = raw.get("latitude")
    lng = raw.get("longitude")
    # Convert str → float if API returns strings (it does)
    if isinstance(lat, str):
        lat = float(lat) if lat else None
    if isinstance(lng, str):
        lng = float(lng) if lng else None

    rating_raw = raw.get("rating")
    rating = float(rating_raw) if rating_raw else None

    num_reviews_raw = raw.get("num_reviews", "0")
    review_count = int(num_reviews_raw) if num_reviews_raw else 0

    price_level = raw.get("price_level", "")  # "$", "$$", etc. — already CTC-compatible

    # Ranking data — may be absent for some locations
    ranking_data = raw.get("ranking_data", {})
    ta_rank = None
    ta_rank_out_of = None
    if ranking_data:
        rank_str = ranking_data.get("ranking")
        out_str = ranking_data.get("ranking_out_of")
        ta_rank = int(rank_str) if rank_str else None
        ta_rank_out_of = int(out_str) if out_str else None

    description = raw.get("description", "")
    web_url = raw.get("web_url", "")

    ctc_category = _ctc_category(raw)

    # Prominence score (same formula as Google Maps scraper for comparability)
    prominence = round(
        (rating or 0) * math.log10(max(review_count, 1) + 1), 3
    )

    return {
        "ta_location_id": str(location_id),
        "name": name,
        "address": address,
        "latitude": lat,
        "longitude": lng,
        "rating": rating,
        "review_count": review_count,
        "price_tier": price_level or "Unknown",
        "ta_rank": ta_rank,
        "ta_rank_out_of": ta_rank_out_of,
        "ctc_category": ctc_category,
        "description": description,
        "web_url": web_url,
        "prominence_score": prominence,
        "source": "tripadvisor_content_api",
    }


# ---------------------------------------------------------------------------
# Main collection routine
# ---------------------------------------------------------------------------

def collect_city(city: str, limit: int | None = None) -> list[dict]:
    if not TA_API_KEY:
        raise ValueError("TRIPADVISOR_API_KEY not set in .env or config.env")

    queries = CITY_QUERIES[city]
    seen_ids: set[str] = set()
    location_ids: list[str] = []

    # --- Phase 1: search all queries to collect unique location_ids ---
    print(f"\nPhase 1: collecting location IDs via search ({len(queries)} queries)…")
    for i, (query, category) in enumerate(queries):
        print(f"  [{i+1}/{len(queries)}] {category}: {query}")
        try:
            results = search_locations(query, category)
            new = 0
            for entry in results:
                lid = str(entry.get("location_id", ""))
                if lid and lid not in seen_ids:
                    seen_ids.add(lid)
                    location_ids.append(lid)
                    new += 1
            print(f"    → {len(results)} results, {new} new IDs (total: {len(location_ids)})")
        except Exception as exc:
            print(f"    [ERROR] {exc}")
        time.sleep(0.2)

    if limit:
        location_ids = location_ids[:limit]

    # --- Phase 2: fetch details for each location_id ---
    print(f"\nPhase 2: fetching details for {len(location_ids)} locations…")
    places: list[dict] = []
    for i, lid in enumerate(location_ids):
        print(f"  [{i+1}/{len(location_ids)}] {lid}", end="\r")
        raw = get_location_details(lid)
        if raw:
            places.append(parse_details(raw))
        time.sleep(0.2)  # gentle — API allows 50 req/s, but quota is 5000/month

    print(f"\n  → {len(places)} places with details")

    # --- Phase 3: sort and rank ---
    # Prefer official TA rank; fall back to prominence-score position.
    has_rank = [p for p in places if p["ta_rank"] is not None]
    no_rank  = [p for p in places if p["ta_rank"] is None]

    has_rank.sort(key=lambda p: p["ta_rank"])
    no_rank.sort(key=lambda p: p["prominence_score"], reverse=True)

    ordered = has_rank + no_rank
    for rank, place in enumerate(ordered, start=1):
        place["ranking"] = rank  # unified rank field for compare.py

    return ordered


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Collect TripAdvisor Content API data for Clip-to-Trip comparison"
    )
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
    parser.add_argument("--limit", type=int, default=None,
                        help="Cap location IDs after search phase (for testing)")
    args = parser.parse_args()

    output_path = args.output or (
        Path(__file__).parent / f"data/ta_places_{args.city}.json"
    )

    print(f"\n{'='*60}")
    print(f"Collecting TripAdvisor places: {args.city.upper()}")
    print(f"{'='*60}")

    places = collect_city(args.city, args.limit)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(places, f, ensure_ascii=False, indent=2)

    print(f"\n{'='*60}")
    print(f"Total places collected:  {len(places)}")
    print(f"With coordinates:        {sum(1 for p in places if p['latitude'])}")
    print(f"With official TA rank:   {sum(1 for p in places if p['ta_rank'])}")

    cat_counts: dict[str, int] = {}
    for p in places:
        cat_counts[p["ctc_category"]] = cat_counts.get(p["ctc_category"], 0) + 1
    print("\nCategory breakdown:")
    for cat, count in sorted(cat_counts.items(), key=lambda x: -x[1]):
        print(f"  {cat:<25} {count}")

    print(f"\nSaved to {output_path}")


if __name__ == "__main__":
    main()
