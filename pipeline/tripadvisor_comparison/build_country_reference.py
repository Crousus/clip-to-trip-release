"""
Build country-level TripAdvisor reference sets by unioning top-N city scrapes.

For each country, reads top-N (default 50) places from each constituent city's
`ta_places_<city>.json`, dedupes by `ta_location_id` (keeping the one with the
better TA city-rank when a place appears in multiple city scrapes — uncommon
since TA locations are tied to a single city), sorts the union by
`prominence_score` (rating × log10(reviews+1) — already computed in the city
scrape), re-assigns a country-level `ranking`, and writes:

    data/ta_country_korea.json
    data/ta_country_italy.json
    data/ta_country_switzerland.json

Each place keeps its full per-city schema plus:
    source_city  — which city scrape it came from (e.g. "seoul", "busan")
    city_rank    — the rank it had within that city's scrape
    ranking      — re-assigned country-level rank (1 = highest prominence)

Note this is evaluation infrastructure, not pipeline data. The country
datasets in MongoDB (`places_korea`, `places_italy`, `places_switzerland`)
are independently sourced via Stage 1 — not derived from city scrapes.
See `planning/dataset_decisions.md` for the architectural principle.

Usage:
    python build_country_reference.py --country korea
    python build_country_reference.py --country italy --top-n 50
    python build_country_reference.py --all

Prerequisite: run `ta_scraper.py --city <city>` for each city listed in
`COUNTRY_CITIES` before invoking this script.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# Major cities per country. Must match (a subset of) the keys in
# ta_scraper.py CITY_QUERIES, and each must have been scraped already.
COUNTRY_CITIES = {
    "korea":       ["seoul", "busan", "jeju"],
    "italy":       ["rome", "florence", "venice", "milan"],
    "switzerland": ["zurich", "bern", "interlaken", "lucerne", "geneva"],
}


def build_country_reference(
    country: str,
    top_n: int,
    data_dir: Path,
) -> dict:
    """Union top-N TA places per city for one country. Returns the wrapped
    output dict (caller writes to disk)."""
    if country not in COUNTRY_CITIES:
        raise ValueError(
            f"Unknown country: {country!r}. Known: {sorted(COUNTRY_CITIES)}"
        )

    cities = COUNTRY_CITIES[country]
    by_id: dict[str, dict] = {}  # ta_location_id → tagged place
    city_breakdown: dict[str, int] = {}
    missing: list[str] = []

    for city in cities:
        path = data_dir / f"ta_places_{city}.json"
        if not path.exists():
            print(f"  [WARN] missing {path.name}; skipping {city}")
            missing.append(city)
            city_breakdown[city] = 0
            continue

        with path.open(encoding="utf-8") as f:
            city_places = json.load(f)

        topn = city_places[:top_n]
        city_breakdown[city] = len(topn)
        print(f"  {city:<12s} → {len(topn):>3d} places (top-{top_n})")

        for p in topn:
            lid = p.get("ta_location_id")
            if not lid:
                continue
            tagged = dict(p)
            tagged["source_city"] = city
            tagged["city_rank"] = p.get("ranking")

            # If a duplicate appears across cities, keep the one with the
            # better TA in-city rank (lower is better; None → worst).
            if lid in by_id:
                old_rank = by_id[lid].get("ta_rank") or 10**9
                new_rank = tagged.get("ta_rank") or 10**9
                if new_rank < old_rank:
                    by_id[lid] = tagged
            else:
                by_id[lid] = tagged

    # Sort by prominence (city-agnostic) and re-rank.
    places = sorted(
        by_id.values(),
        key=lambda p: p.get("prominence_score") or 0.0,
        reverse=True,
    )
    for rank, p in enumerate(places, start=1):
        p["ranking"] = rank

    total_in = sum(city_breakdown.values())
    return {
        "country": country,
        "places": places,
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source": "tripadvisor_content_api",
            "top_n_per_city": top_n,
            "cities": cities,
            "missing_cities": missing,
            "city_breakdown": city_breakdown,
            "total_input": total_in,
            "total_unique": len(places),
            "duplicates_removed": total_in - len(places),
        },
    }


def write_output(payload: dict, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Union per-city TA scrapes into country-level reference sets."
    )
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--country", choices=sorted(COUNTRY_CITIES))
    g.add_argument("--all", action="store_true", help="Build for all known countries.")
    parser.add_argument("--top-n", type=int, default=50,
                        help="Top-N per city before union (default: 50).")
    parser.add_argument("--data-dir", type=Path,
                        default=Path(__file__).parent / "data",
                        help="Directory holding ta_places_<city>.json inputs and ta_country_<country>.json outputs.")
    args = parser.parse_args()

    countries = sorted(COUNTRY_CITIES) if args.all else [args.country]

    for country in countries:
        print(f"\n=== {country.upper()} ===")
        payload = build_country_reference(country, args.top_n, args.data_dir)

        out_path = args.data_dir / f"ta_country_{country}.json"
        write_output(payload, out_path)

        meta = payload["metadata"]
        print(
            f"  union: {meta['total_unique']} unique "
            f"(from {meta['total_input']} input; "
            f"{meta['duplicates_removed']} dedup'd)"
        )
        print(f"  → {out_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
