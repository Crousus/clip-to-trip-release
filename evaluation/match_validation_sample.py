"""
Sample CTT/TA pair candidates for §4.3 matching-threshold validation.

For each CTT place in {seoul, rome, zurich}, compute:
  - best proximity TA candidate (min haversine distance)
  - best fuzzy TA candidate (max token_sort_ratio on normalised names)

We record the best-proximity pair AND the best-fuzzy pair as separate
records when the rule produces a verdict, then later stratify-sample for
the 50-pair labelling exercise.

Output: planning/match_validation_candidates.json (one row per CTT place).

The script READS only — no writes to MongoDB or to travel-buddy-clean.
"""

from __future__ import annotations

import json
import os
import random
import sys
from pathlib import Path

# Make the travel-buddy-clean modules importable.
TBC_ROOT = Path("/home/johannes/projects/thesis/travel-buddy-clean")
sys.path.insert(0, str(TBC_ROOT / "tripadvisor_comparison"))

from dotenv import load_dotenv  # noqa: E402
from pymongo import MongoClient  # noqa: E402
from rapidfuzz import fuzz  # noqa: E402

from compare import (  # noqa: E402
    COORD_PROXIMITY_M,
    FUZZY_SCORE_THRESHOLD,
    MAX_VIDEOS_PER_DATASET,
    haversine_m,
    load_reference,
    normalise_name,
)
from corpus_stats import (  # noqa: E402
    cap_to_first_n_videos,
    is_verified_strict,
    load_places,
    load_video_analyses,
)


CITIES = ["seoul", "rome", "zurich"]
DATA_DIR = TBC_ROOT / "tripadvisor_comparison" / "data"
ENV_PATH = TBC_ROOT / "config.env"
LOCAL_ENV = TBC_ROOT / "tripadvisor_comparison" / ".env"
OUT = Path("/home/johannes/projects/thesis-paper/planning/match_validation_candidates.json")

random.seed(42)


def connect():
    load_dotenv(LOCAL_ENV)
    load_dotenv(ENV_PATH)
    uri = os.getenv("MONGODB_URI")
    db_name = os.getenv("MONGO_DATABASE", "travel_buddy")
    return MongoClient(uri), db_name


def load_ctt(db, key: str) -> list[dict]:
    analyses = load_video_analyses(db, key)
    all_places = load_places(db, key)
    _, capped, dropped = cap_to_first_n_videos(
        analyses, all_places, MAX_VIDEOS_PER_DATASET
    )
    docs = [p for p in capped if is_verified_strict(p)]
    print(f"  {key}: {len(docs)} strict-verified CTT places "
          f"(capped to {MAX_VIDEOS_PER_DATASET} videos, {dropped} dropped)")
    return docs


def best_candidates(ctt_place: dict, ta_with_coords, ta_with_names):
    """Return best-proximity and best-fuzzy candidate dicts (or None)."""
    enrichment = ctt_place.get("location_enrichment", {}) or {}
    geom = enrichment.get("geometry", {}) or {}
    ctt_lat = geom.get("lat")
    ctt_lng = geom.get("lng")
    ctt_name_raw = ctt_place.get("main_subject", "") or ""
    ctt_name_norm = normalise_name(ctt_name_raw)

    best_dist = float("inf")
    best_dist_place = None
    if ctt_lat is not None and ctt_lng is not None:
        for ta_place, ta_lat, ta_lng in ta_with_coords:
            d = haversine_m(ctt_lat, ctt_lng, ta_lat, ta_lng)
            if d < best_dist:
                best_dist = d
                best_dist_place = ta_place

    best_score = -1.0
    best_score_place = None
    if ctt_name_norm:
        for ta_place, ta_norm in ta_with_names:
            s = fuzz.token_sort_ratio(ctt_name_norm, ta_norm)
            if s > best_score:
                best_score = s
                best_score_place = ta_place

    return {
        "best_dist_m": best_dist if best_dist != float("inf") else None,
        "best_dist_ta": best_dist_place,
        "best_fuzzy_score": best_score if best_score >= 0 else None,
        "best_fuzzy_ta": best_score_place,
        "ctt_lat": ctt_lat,
        "ctt_lng": ctt_lng,
        "ctt_name": ctt_name_raw,
    }


def determine_method(best_dist_m, best_fuzzy_score):
    """Reproduce the two-pass rule from compare.match_places_ta."""
    if best_dist_m is not None and best_dist_m <= COORD_PROXIMITY_M:
        return "proximity"
    if best_fuzzy_score is not None and best_fuzzy_score >= FUZZY_SCORE_THRESHOLD:
        return "fuzzy"
    return None


def build_records(city: str, ctt_places: list[dict], ta_places: list[dict]):
    """One record per CTT place; both candidates always recorded."""
    ta_with_coords = [
        (p, float(p["latitude"]), float(p["longitude"]))
        for p in ta_places
        if p.get("latitude") and p.get("longitude")
    ]
    ta_with_names = [(p, normalise_name(p.get("name", ""))) for p in ta_places]

    rows = []
    for ctt in ctt_places:
        cand = best_candidates(ctt, ta_with_coords, ta_with_names)
        method = determine_method(cand["best_dist_m"], cand["best_fuzzy_score"])
        # The pair the rule actually committed to:
        if method == "proximity":
            picked_ta = cand["best_dist_ta"]
        elif method == "fuzzy":
            picked_ta = cand["best_fuzzy_ta"]
        else:
            picked_ta = None
        rows.append({
            "city": city,
            "ctt_id": str(ctt.get("_id")),
            "ctt_name": cand["ctt_name"],
            "ctt_lat": cand["ctt_lat"],
            "ctt_lng": cand["ctt_lng"],
            "best_dist_m": cand["best_dist_m"],
            "best_dist_ta_name": (cand["best_dist_ta"] or {}).get("name"),
            "best_dist_ta_id": (cand["best_dist_ta"] or {}).get("ta_location_id"),
            "best_fuzzy_score": cand["best_fuzzy_score"],
            "best_fuzzy_ta_name": (cand["best_fuzzy_ta"] or {}).get("name"),
            "best_fuzzy_ta_id": (cand["best_fuzzy_ta"] or {}).get("ta_location_id"),
            "match_method": method,  # proximity / fuzzy / None
            "picked_ta_name": (picked_ta or {}).get("name"),
            "picked_ta_id": (picked_ta or {}).get("ta_location_id"),
        })
    return rows


def main() -> None:
    client, db_name = connect()
    db = client[db_name]
    print(f"connected to {db_name}")

    all_rows: list[dict] = []
    for city in CITIES:
        print(f"\n[{city}] loading data...")
        ctt = load_ctt(db, city)
        ta_path = DATA_DIR / f"ta_places_{city}.json"
        ta = load_reference(ta_path, scope="city")
        print(f"  {city}: {len(ta)} TA reference entries")
        rows = build_records(city, ctt, ta)
        all_rows.extend(rows)
    client.close()

    OUT.write_text(json.dumps(all_rows, indent=2, default=str))
    print(f"\nWrote {len(all_rows)} candidate rows to {OUT}")

    # Quick stratum tally
    n_prox = sum(1 for r in all_rows if r["match_method"] == "proximity")
    n_fuzz = sum(1 for r in all_rows if r["match_method"] == "fuzzy")
    n_none = sum(1 for r in all_rows if r["match_method"] is None)
    n_near_miss = sum(
        1 for r in all_rows
        if r["match_method"] is None
        and (
            (r["best_dist_m"] is not None and 150 < r["best_dist_m"] <= 300)
            or (r["best_fuzzy_score"] is not None and 70 <= r["best_fuzzy_score"] < 85)
        )
    )
    print(f"\nStratum tallies (whole corpus, all 3 cities):")
    print(f"  proximity-matched:  {n_prox}")
    print(f"  fuzzy-matched:      {n_fuzz}")
    print(f"  unmatched (any):    {n_none}")
    print(f"  near-miss subset:   {n_near_miss}")


if __name__ == "__main__":
    main()
