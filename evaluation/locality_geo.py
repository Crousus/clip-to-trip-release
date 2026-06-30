"""
Geographic distribution of country-corpus places across major cities, by
radius-from-city-center test (no reverse-geocoding API call).

For each country corpus, every strict-verified place is assigned to its
nearest major-city center if the haversine distance is <= RADIUS_KM,
otherwise "Other" (places outside the major-city catchments — rural
attractions, smaller towns, scenic locations away from a metro).

The major-city set per country matches the cities used to build the
country-union TripAdvisor reference (build_country_reference.py
COUNTRY_CITIES). The 25 km default radius is below the closest major-city
pair (Bern <-> Interlaken, ~45 km), so no zone overlaps; it captures the
metropolitan area without bleeding into the next major city.

This is read-only. Pass --json to dump a sidecar file alongside the
printed table; otherwise it just prints.

Run:
    cd /home/johannes/projects/thesis-paper/planning
    python locality_geo.py [--radius-km 25] [--json locality_geo.json]
"""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient


CONFIG_ENV = Path("/home/johannes/projects/thesis/travel-buddy-clean/config.env")

# Country -> list of (display_name, lat, lng). Centers are city-hall /
# downtown coordinates (Wikipedia).
COUNTRY_CITIES: dict[str, list[tuple[str, float, float]]] = {
    "Korea": [
        ("Seoul", 37.5665, 126.9780),
        ("Busan", 35.1796, 129.0756),
        ("Jeju",  33.4996, 126.5312),
    ],
    "Italy": [
        ("Rome",     41.9028, 12.4964),
        ("Florence", 43.7696, 11.2558),
        ("Venice",   45.4408, 12.3155),
        ("Milan",    45.4642,  9.1900),
    ],
    "Switzerland": [
        ("Zurich",     47.3769, 8.5417),
        ("Bern",       46.9481, 7.4474),
        ("Interlaken", 46.6863, 7.8632),
        ("Lucerne",    47.0502, 8.3093),
        ("Geneva",     46.2044, 6.1432),
    ],
}

COUNTRY_TO_COLLECTION = {
    "Korea":       "places_korea_v2",
    "Italy":       "places_italy",
    "Switzerland": "places_switzerland",
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6_371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def assign_locality(lat: float, lng: float, cities: list[tuple[str, float, float]],
                    radius_km: float) -> str:
    best = None
    best_d = float("inf")
    for name, clat, clng in cities:
        d = haversine_km(lat, lng, clat, clng)
        if d < best_d:
            best_d = d
            best = name
    if best_d <= radius_km:
        return best
    return "Other"


def connect():
    load_dotenv(CONFIG_ENV)
    uri = os.getenv("MONGODB_URI")
    db_name = os.getenv("MONGO_DATABASE", "travel_buddy")
    return MongoClient(uri)[db_name]


def analyse(radius_km: float) -> dict:
    db = connect()
    out: dict = {"radius_km": radius_km, "countries": {}}

    for country, cities in COUNTRY_CITIES.items():
        col_name = COUNTRY_TO_COLLECTION[country]
        col = db[col_name]
        cursor = col.find(
            {
                "location_enrichment.confidence": "high",
                "location_enrichment.geometry.lat": {"$exists": True},
            },
            {"location_enrichment.geometry.lat": 1, "location_enrichment.geometry.lng": 1},
        )
        counts: dict[str, int] = {n: 0 for (n, _, _) in cities}
        counts["Other"] = 0
        n = 0
        for doc in cursor:
            geom = (doc.get("location_enrichment") or {}).get("geometry") or {}
            lat, lng = geom.get("lat"), geom.get("lng")
            if lat is None or lng is None:
                continue
            label = assign_locality(float(lat), float(lng), cities, radius_km)
            counts[label] = counts.get(label, 0) + 1
            n += 1
        out["countries"][country] = {"n": n, "counts": counts, "collection": col_name}
    return out


def print_table(report: dict) -> None:
    radius = report["radius_km"]
    print(f"\nGeographic distribution of country corpora — {radius:g} km radius around major-city centers\n")
    for country, payload in report["countries"].items():
        n = payload["n"]
        print(f"{country}  (n = {n})")
        rows = sorted(payload["counts"].items(), key=lambda kv: kv[1], reverse=True)
        for name, k in rows:
            pct = 100 * k / n if n else 0.0
            print(f"  {name:<14s} {k:>5d}   {pct:5.1f} %")
        print()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--radius-km", type=float, default=25.0,
                        help="Radius (km) to bucket a place to its nearest major-city. Default 25.")
    parser.add_argument("--json", type=Path, default=None,
                        help="Write report to this JSON file in addition to printing it.")
    args = parser.parse_args()

    report = analyse(args.radius_km)
    print_table(report)

    if args.json:
        args.json.write_text(json.dumps(report, indent=2))
        print(f"Wrote {args.json}")


if __name__ == "__main__":
    main()
