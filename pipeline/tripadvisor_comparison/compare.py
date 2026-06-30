"""
Clip-to-Trip vs. Google Maps Places comparison analysis.

Reads Google Maps Places data (from scraper.py) and live MongoDB Clip-to-Trip
data, deduplicates CTT mentions to destinations, matches destinations using a
three-pass strategy, computes comparison metrics, and generates 4 figures for
the thesis evaluation chapter.

Note: Originally designed for TripAdvisor but pivoted to Google Maps Places API
because TripAdvisor blocks headless browsers (Cloudflare JS challenge). Google
Maps is a stronger baseline: exact place_id matching, official API, and
Clip-to-Trip already stores google_place_id for every verified place.

Usage:
    python compare.py \
        --gm-seoul data/places_seoul.json \
        --gm-rome  data/places_rome.json \
        --env      ../config.env \
        --output   results/
"""

import argparse
from copy import deepcopy
import json
import math
import os
import re
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
from dotenv import load_dotenv
from pymongo import MongoClient
from rapidfuzz import fuzz

from corpus_stats import (
    cap_to_first_n_videos,
    is_verified_strict,
    load_places,
    load_video_analyses,
)

# Match the cap used by corpus_stats.py so this script reports on the same
# population that feeds the chapter's verification table and funnel.
MAX_VIDEOS_PER_DATASET = 500

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

# Thesis colour palette (matches dark-blue scheme from the Typst template)
COLORS = {
    "mainstream": "#1a3a5c",      # dark blue
    "niche": "#2e6da4",           # medium blue
    "social_exclusive": "#7fb3d6", # light blue
    "clip_to_trip": "#1a3a5c",
    "tripadvisor": "#e04020",     # TripAdvisor red-orange
}

# Three-tier thresholds. Mainstream = first two TA result pages (30 entries
# per page). Niche = matched anywhere deeper in the collected reference.
# Social-exclusive = no match in the collected reference at all.
MAINSTREAM_RANK_THRESHOLD = 60

# Country-scope dataset_id mapping. The country corpora live in MongoDB
# collections that don't always match the country key used in the CLI:
# Korea is stored under `places_korea_v2` (legacy `places_korea` is excluded
# from the dual-scope evaluation). See planning/dataset_decisions.md.
COUNTRY_TO_COLLECTION = {
    "korea": "korea_v2",
    "italy": "italy",
    "switzerland": "switzerland",
}

# Matching thresholds
COORD_PROXIMITY_M = 150  # metres
FUZZY_SCORE_THRESHOLD = 85

# Category mapping: TripAdvisor tags → Clip-to-Trip categories
TA_TO_CTC_CATEGORY = {
    "sights & landmarks": "Cultural Experience",
    "historic sites": "Cultural Experience",
    "religious sites": "Cultural Experience",
    "monuments & statues": "Cultural Experience",
    "museums": "Cultural Experience",
    "art galleries": "Cultural Experience",
    "cultural & ethnic shows": "Cultural Experience",
    "nature & parks": "Nature",
    "scenic walking areas": "Nature",
    "mountains": "Nature",
    "beaches": "Nature",
    "waterfalls": "Nature",
    "cafes & coffee shops": "Cafe",
    "coffee & tea": "Cafe",
    "dessert": "Cafe",
    "bakeries": "Cafe",
    "restaurants": "Food",
    "food": "Food",
    "asian": "Food",
    "italian": "Food",
    "korean": "Food",
    "seafood": "Food",
    "shopping": "Shopping",
    "markets": "Shopping",
    "malls & shopping centers": "Shopping",
    "nightlife": "Nightlife",
    "bars & clubs": "Nightlife",
    "nightclubs": "Nightlife",
    "spas": "Entertainment",
    "entertainment": "Entertainment",
    "fun & games": "Entertainment",
    "theme & amusement parks": "Entertainment",
    "casinos & gambling": "Entertainment",
    "hotels": "Accommodation",
    "b&bs and inns": "Accommodation",
}

ALL_CTC_CATEGORIES = [
    "Food", "Cafe", "Shopping", "Cultural Experience",
    "Nature", "Nightlife", "Entertainment", "Accommodation",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return distance in metres between two lat/lng points."""
    R = 6_371_000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def normalise_name(name: str) -> str:
    """Lowercase, strip punctuation, remove common articles."""
    name = name.lower()
    name = re.sub(r"[^\w\s]", "", name)
    name = re.sub(r"\b(the|a|an|of|in|at|de|la|le|les|il|lo|gli|i)\b", "", name)
    return re.sub(r"\s+", " ", name).strip()


def _destination_key(place: dict) -> tuple:
    """Build the destination-level deduplication key for a CTT place mention."""
    enrichment = place.get("location_enrichment", {}) or {}
    place_id = enrichment.get("place_id")
    if place_id:
        return ("place_id", str(place_id))

    google_place_id = enrichment.get("google_place_id")
    if google_place_id:
        return ("google_place_id", str(google_place_id))

    geom = enrichment.get("geometry", {}) or {}
    lat = geom.get("lat")
    lng = geom.get("lng")
    subject = normalise_name(place.get("main_subject", ""))
    if lat is not None and lng is not None:
        return ("coords_subject", round(float(lat), 5), round(float(lng), 5), subject)

    return ("subject", subject, str(place.get("_id", "")))


def _source_video_id(place: dict) -> str | None:
    """Return the source video identifier used by CTT place documents."""
    video_id = place.get("source_video_id") or place.get("video_id")
    return str(video_id) if video_id else None


def deduplicate_ctc_destinations(places: list[dict]) -> list[dict]:
    """Collapse strict-verified CTT place mentions to destination-level records."""
    grouped: dict[tuple, dict] = {}

    for place in places:
        key = _destination_key(place)
        if key not in grouped:
            representative = deepcopy(place)
            representative["destination_dedup_key"] = key
            representative["mention_count"] = 0
            representative["mention_source_video_ids"] = []
            grouped[key] = representative

        representative = grouped[key]
        representative["mention_count"] += 1

        video_id = _source_video_id(place)
        if video_id and video_id not in representative["mention_source_video_ids"]:
            representative["mention_source_video_ids"].append(video_id)

    return list(grouped.values())


def ta_categories_to_ctc(ta_categories: list[str]) -> str:
    """Map a list of TripAdvisor category strings to a single CTC category."""
    for cat in ta_categories:
        mapped = TA_TO_CTC_CATEGORY.get(cat.lower().strip())
        if mapped:
            return mapped
    return "Other"


# ---------------------------------------------------------------------------
# MongoDB loading
# ---------------------------------------------------------------------------

def load_clip_to_trip(env_path: Path, key: str, scope: str = "city") -> list[dict]:
    """Load strict-verified Clip-to-Trip destinations, capped to the first 500 videos.

    Applies the same two filters that `corpus_stats.py` applies to the funnel:
      1. Cap each dataset to the first `MAX_VIDEOS_PER_DATASET` successful
         videos (deduplicated by `video_id`, ordered by `created_at` ASC).
      2. Strict-verified rule: `confidence == "high"` AND geometry exists.

    Without the cap, datasets whose pre-cap pool exceeds 500 (Rome 1,037;
    Switzerland country 718; Italy country 517) produce more strict-verified
    records here than in the chapter's verification table, which caused the
    Rome 991 vs 1,730 mismatch in earlier outputs. The cap aligns this
    script's outputs with `corpus_summary.json`.

    Collection lookup is delegated to `corpus_stats.load_places` /
    `load_video_analyses`, which consult `DATASET_BY_KEY` and handle the
    korea→korea_v2 rename and analogous edge cases consistently with the
    rest of the funnel pipeline.
    """
    load_dotenv(Path(__file__).parent / ".env")  # local .env first
    load_dotenv(env_path)                         # fallback to pipeline config.env
    uri = os.getenv("MONGODB_URI")
    db_name = os.getenv("MONGO_DATABASE", "travel_buddy")
    client = MongoClient(uri)
    db = client[db_name]

    analyses = load_video_analyses(db, key)
    all_places = load_places(db, key)
    client.close()

    _, capped_places, dropped = cap_to_first_n_videos(
        analyses, all_places, MAX_VIDEOS_PER_DATASET
    )
    mention_docs = [p for p in capped_places if is_verified_strict(p)]
    docs = deduplicate_ctc_destinations(mention_docs)

    print(
        f"Loaded {len(docs)} strict-verified Clip-to-Trip destinations "
        f"from {len(mention_docs)} place mentions for {key} "
        f"({scope}; capped to {MAX_VIDEOS_PER_DATASET} videos, "
        f"{dropped} video(s) dropped, {len(capped_places)} pre-strict)"
    )
    return docs


def load_reference(path: Path, scope: str) -> list[dict]:
    """Read a TA reference file. City-scope files are flat lists; country-scope
    files are envelopes `{country, places, metadata}` produced by
    `build_country_reference.py`."""
    with open(path) as f:
        data = json.load(f)
    if scope == "country" and isinstance(data, dict):
        return data.get("places", [])
    return data


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------

def match_places(
    ctc_places: list[dict], ta_places: list[dict]
) -> list[dict]:
    """
    Match Clip-to-Trip destinations against Google Maps reference data using exact
    google_place_id lookup.
    """
    gm_by_place_id = {e["google_place_id"]: e for e in ta_places if e.get("google_place_id")}

    results = []
    for ctc in ctc_places:
        enrichment = ctc.get("location_enrichment", {})
        ctc_google_id = enrichment.get("google_place_id") if enrichment else None

        match = None
        match_method = None

        if ctc_google_id and ctc_google_id in gm_by_place_id:
            match = gm_by_place_id[ctc_google_id]
            match_method = "place_id"

        ranking = match["ranking"] if match else None
        if ranking is None:
            tier = "social_exclusive"
        elif ranking <= MAINSTREAM_RANK_THRESHOLD:
            tier = "mainstream"
        else:
            tier = "niche"

        results.append({
            **ctc,
            "ta_match": match,
            "ta_ranking": ranking,
            "match_method": match_method,
            "tier": tier,
        })

    return results


def match_places_ta(
    ctc_places: list[dict], ta_places: list[dict]
) -> list[dict]:
    """
    Match Clip-to-Trip destinations against TripAdvisor Content API data.

    TripAdvisor places have no google_place_id, so matching uses:
      Pass 1 — coordinate proximity (haversine ≤ 150 m)
      Pass 2 — fuzzy name (token_sort_ratio ≥ 85) for places without coords

    Uses the official ta_rank for tier classification.
    """
    ta_with_coords = [
        (p, float(p["latitude"]), float(p["longitude"]))
        for p in ta_places
        if p.get("latitude") and p.get("longitude")
    ]
    ta_with_names = [(p, normalise_name(p["name"])) for p in ta_places]

    results = []
    for ctc in ctc_places:
        enrichment = ctc.get("location_enrichment", {}) or {}
        geom = enrichment.get("geometry", {}) or {}
        ctc_lat = geom.get("lat")
        ctc_lng = geom.get("lng")
        ctc_name = normalise_name(ctc.get("main_subject", ""))

        match = None
        match_method = None

        # Pass 1: coordinate proximity
        if ctc_lat and ctc_lng:
            best_dist = float("inf")
            best_place = None
            for ta_place, ta_lat, ta_lng in ta_with_coords:
                dist = haversine_m(ctc_lat, ctc_lng, ta_lat, ta_lng)
                if dist < best_dist:
                    best_dist = dist
                    best_place = ta_place
            if best_dist <= COORD_PROXIMITY_M:
                match = best_place
                match_method = "proximity"

        # Pass 2: fuzzy name fallback
        if match is None and ctc_name:
            best_score = 0
            best_place = None
            for ta_place, ta_norm in ta_with_names:
                score = fuzz.token_sort_ratio(ctc_name, ta_norm)
                if score > best_score:
                    best_score = score
                    best_place = ta_place
            if best_score >= FUZZY_SCORE_THRESHOLD:
                match = best_place
                match_method = "fuzzy"

        # Use official TA rank for tier (ta_rank is set for all TA API results)
        ta_rank = match.get("ta_rank") if match else None
        ranking = match["ranking"] if match else None
        rank_for_tier = ta_rank if ta_rank is not None else ranking

        if rank_for_tier is None:
            tier = "social_exclusive"
        elif rank_for_tier <= MAINSTREAM_RANK_THRESHOLD:
            tier = "mainstream"
        else:
            tier = "niche"

        results.append({
            **ctc,
            "ta_match": match,
            "ta_ranking": rank_for_tier,
            "match_method": match_method,
            "tier": tier,
        })

    return results


# ---------------------------------------------------------------------------
# Metrics computation
# ---------------------------------------------------------------------------

def compute_metrics(
    matched_by_city: dict[str, list[dict]],
    ref_by_city: dict[str, list[dict]],
) -> dict:
    """Compute all comparison metrics for an arbitrary set of cities.

    matched_by_city: city -> list of CTC destination docs annotated with tier/match
    ref_by_city:     city -> list of reference (TA or GM) entries
    """
    metrics = {}

    for city in matched_by_city:
        matched = matched_by_city[city]
        ta_data = ref_by_city[city]
        total = len(matched)
        total_mentions = sum(p.get("mention_count", 1) for p in matched)
        tiers = {"mainstream": 0, "niche": 0, "social_exclusive": 0}
        for p in matched:
            tiers[p["tier"]] += 1

        # Category distribution: Clip-to-Trip
        ctc_cats = {}
        for p in matched:
            cat = p.get("category", "Other")
            ctc_cats[cat] = ctc_cats.get(cat, 0) + 1

        # Category distribution: Google Maps (already mapped to CTC categories by scraper)
        ta_cats = {}
        for gm in ta_data:
            cat = gm.get("ctc_category", "Other")
            ta_cats[cat] = ta_cats.get(cat, 0) + 1

        # TripAdvisor rankings of matched destinations
        rankings_of_matched = [
            p["ta_ranking"] for p in matched if p["ta_ranking"] is not None
        ]

        # Cost tier cross-tab (matched only)
        cost_crosstab = {}
        for p in matched:
            if p["ta_match"] is None:
                continue
            ctc_cost = p.get("estimated_cost", "Unknown")
            gm_price = p["ta_match"].get("price_tier") or "Unknown"
            key = (ctc_cost, gm_price)
            cost_crosstab[key] = cost_crosstab.get(key, 0) + 1

        metrics[city] = {
            "unit": "destination",
            "total_ctc_destinations": total,
            "total_ctc_places": total,
            "total_ctc_mentions": total_mentions,
            "total_ta_entries": len(ta_data),
            "tier_counts": tiers,
            "tier_pcts": {k: round(v / total * 100, 1) if total else 0 for k, v in tiers.items()},
            "ctc_category_counts": ctc_cats,
            "ta_category_counts": ta_cats,
            "rankings_of_matched": rankings_of_matched,
            "cost_crosstab": {str(k): v for k, v in cost_crosstab.items()},
            "match_method_counts": {
                m: sum(1 for p in matched if p["match_method"] == m)
                for m in ["place_id", "proximity", "fuzzy", None]
            },
        }

    return metrics


# ---------------------------------------------------------------------------
# Figure generation
# ---------------------------------------------------------------------------

def save_fig(fig, name: str, output_dir: Path) -> None:
    path = output_dir / name
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved: {path}")


def fig1_tier_classification(metrics: dict, output_dir: Path, ref_label: str = "TripAdvisor",
                              cities: list[str] | None = None) -> None:
    """Stacked bar chart: three-tier breakdown per city."""
    cities = cities if cities is not None else list(metrics.keys())
    labels = [f"Mainstream\n({ref_label} top-60)", f"Present but niche\n({ref_label} rank > 60)", f"Social-exclusive\n(no {ref_label} match)"]
    colors = [COLORS["mainstream"], COLORS["niche"], COLORS["social_exclusive"]]

    fig, ax = plt.subplots(figsize=(8, 5))
    x = np.arange(len(cities))
    width = 0.5

    bottoms = np.zeros(len(cities))
    bars = []
    for tier_key, label, color in zip(
        ["mainstream", "niche", "social_exclusive"], labels, colors
    ):
        vals = [metrics[c]["tier_pcts"][tier_key] for c in cities]
        b = ax.bar(x, vals, width, bottom=bottoms, color=color, label=label)
        bars.append(b)
        # Add percentage labels inside bars
        for i, (v, bot) in enumerate(zip(vals, bottoms)):
            if v >= 5:
                ax.text(i, bot + v / 2, f"{v:.0f}%", ha="center", va="center",
                        fontsize=10, color="white", fontweight="bold")
        bottoms += np.array(vals)

    ax.set_xticks(x)
    ax.set_xticklabels([c.capitalize() for c in cities], fontsize=12)
    ax.set_ylabel("% of Clip-to-Trip destinations", fontsize=11)
    ax.set_title(f"Figure 1: Clip-to-Trip Destination Novelty vs. {ref_label} Top-200", fontsize=12, pad=12)
    ax.legend(loc="upper right", fontsize=9)
    ax.set_ylim(0, 105)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    save_fig(fig, "ta_fig_1_tier_classification.png", output_dir)


def fig2_category_distribution(metrics: dict, output_dir: Path, ref_label: str = "TripAdvisor",
                                cities: list[str] | None = None) -> None:
    """Side-by-side % bar chart: category distribution comparison."""
    cities = cities if cities is not None else list(metrics.keys())
    fig, axes = plt.subplots(1, len(cities), figsize=(7 * len(cities), 5), sharey=False, squeeze=False)
    axes = axes.flatten()

    for ax, city in zip(axes, cities):
        ctc_counts = metrics[city]["ctc_category_counts"]
        ta_counts = metrics[city]["ta_category_counts"]

        cats = ALL_CTC_CATEGORIES
        ctc_total = sum(ctc_counts.values()) or 1
        ta_total = sum(ta_counts.values()) or 1
        ctc_pcts = [ctc_counts.get(c, 0) / ctc_total * 100 for c in cats]
        ta_pcts = [ta_counts.get(c, 0) / ta_total * 100 for c in cats]

        x = np.arange(len(cats))
        w = 0.38
        ax.bar(x - w / 2, ctc_pcts, w, label="Clip-to-Trip", color=COLORS["clip_to_trip"])
        ax.bar(x + w / 2, ta_pcts, w, label=ref_label, color=COLORS["tripadvisor"], alpha=0.85)

        ax.set_xticks(x)
        ax.set_xticklabels(cats, rotation=40, ha="right", fontsize=9)
        ax.set_ylabel("% of destinations", fontsize=10)
        ax.set_title(city.capitalize(), fontsize=12)
        ax.legend(fontsize=9)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    fig.suptitle(f"Figure 2: Category Distribution — Clip-to-Trip vs. {ref_label}", fontsize=12, y=1.02)
    fig.tight_layout()
    save_fig(fig, "ta_fig_2_category_distribution.png", output_dir)


def fig3_rank_histogram(metrics: dict, output_dir: Path, ref_label: str = "TripAdvisor",
                         cities: list[str] | None = None) -> None:
    """Histogram: reference platform rankings of matched Clip-to-Trip destinations."""
    cities = cities if cities is not None else list(metrics.keys())
    fig, axes = plt.subplots(1, len(cities), figsize=(6 * len(cities), 4), sharey=False, squeeze=False)
    axes = axes.flatten()

    bins = [1, 10, 25, 50, 100, 150, 200, 250]

    for ax, city in zip(axes, cities):
        rankings = metrics[city]["rankings_of_matched"]
        if rankings:
            ax.hist(rankings, bins=bins, color=COLORS["clip_to_trip"], edgecolor="white", linewidth=0.8)
            ax.axvline(x=50, color="red", linestyle="--", linewidth=1, label="Top-50 threshold")
        else:
            ax.text(0.5, 0.5, "No matched destinations", ha="center", va="center", transform=ax.transAxes)

        ax.set_xlabel(f"{ref_label} ranking", fontsize=10)
        ax.set_ylabel("Count of Clip-to-Trip destinations", fontsize=10)
        ax.set_title(city.capitalize(), fontsize=12)
        ax.legend(fontsize=9)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    fig.suptitle(f"Figure 3: {ref_label} Ranking of Matched Clip-to-Trip Destinations", fontsize=12, y=1.02)
    fig.tight_layout()
    save_fig(fig, "ta_fig_3_rank_histogram.png", output_dir)


def fig4_cost_tier_heatmap(metrics: dict, output_dir: Path,
                            cities: list[str] | None = None) -> None:
    """Heatmap: Clip-to-Trip estimated_cost vs. TripAdvisor price tier (matched destinations)."""
    cities = cities if cities is not None else list(metrics.keys())
    ctc_tiers = ["Free", "$", "$$", "$$$"]
    ta_tiers = ["$", "$$", "$$$", "$$$$", "Unknown"]
    # Escaped labels for matplotlib ($ triggers math mode)
    ctc_labels = ["Free", r"\$", r"\$\$", r"\$\$\$"]
    ta_labels  = [r"\$", r"\$\$", r"\$\$\$", r"\$\$\$\$", "Unknown"]

    fig, axes = plt.subplots(1, len(cities), figsize=(6 * len(cities), 4), squeeze=False)
    axes = axes.flatten()

    for ax, city in zip(axes, cities):
        matrix = np.zeros((len(ctc_tiers), len(ta_tiers)), dtype=int)
        crosstab = metrics[city]["cost_crosstab"]

        for k_str, count in crosstab.items():
            # k_str looks like "('$$', '$$')"
            try:
                k = eval(k_str)  # noqa: S307  (safe: we control the data)
                ctc_c, ta_c = k
                if ctc_c in ctc_tiers and ta_c in ta_tiers:
                    i = ctc_tiers.index(ctc_c)
                    j = ta_tiers.index(ta_c)
                    matrix[i, j] = count
            except Exception:
                pass

        im = ax.imshow(matrix, aspect="auto", cmap="Blues")
        ax.set_xticks(range(len(ta_tiers)))
        ax.set_xticklabels(ta_labels, fontsize=9)
        ax.set_yticks(range(len(ctc_tiers)))
        ax.set_yticklabels(ctc_labels, fontsize=9)
        ax.set_xlabel("TripAdvisor price tier", fontsize=10)
        ax.set_ylabel("Clip-to-Trip estimated cost", fontsize=10)
        ax.set_title(city.capitalize(), fontsize=12)

        for i in range(len(ctc_tiers)):
            for j in range(len(ta_tiers)):
                val = matrix[i, j]
                if val > 0:
                    ax.text(j, i, str(val), ha="center", va="center",
                            fontsize=9, color="white" if val > matrix.max() * 0.5 else "black")

        plt.colorbar(im, ax=ax, shrink=0.8)

    fig.suptitle("Figure 4: Cost Tier Alignment (Matched Destinations Only)", fontsize=12, y=1.02)
    fig.tight_layout()
    save_fig(fig, "ta_fig_4_cost_tier_heatmap.png", output_dir)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Compare Clip-to-Trip with reference platform data")
    parser.add_argument("--scope",     choices=["city", "country"], default="city",
                        help="Evaluation scope (default: city). Country scope loads "
                             "country corpora and the ta_country_<key>.json envelope; "
                             "GM is skipped because no GM country reference exists.")
    parser.add_argument("--cities",    type=str, default=None,
                        help="Comma-separated keys. Defaults to seoul,rome,zurich for "
                             "city scope and korea,italy,switzerland for country scope.")
    parser.add_argument("--data-dir",  type=Path, default=Path(__file__).parent / "data",
                        help="Directory holding reference JSON files (default: ./data)")
    parser.add_argument("--no-ta",     action="store_true", help="Skip TripAdvisor comparison")
    parser.add_argument("--no-gm",     action="store_true", help="Skip Google Maps comparison")
    parser.add_argument("--no-figures", action="store_true",
                        help="Skip figure generation (summary.json only)")
    parser.add_argument("--env",       type=Path, default=Path(__file__).parent.parent / "config.env")
    parser.add_argument("--output",    type=Path, default=Path(__file__).parent / "results")
    args = parser.parse_args()

    if args.cities is None:
        cities = ["seoul", "rome", "zurich"] if args.scope == "city" else ["korea", "italy", "switzerland"]
    else:
        cities = [c.strip() for c in args.cities.split(",") if c.strip()]
    if not cities:
        parser.error("No keys specified")

    # Load Clip-to-Trip from MongoDB (shared for both modes)
    ctc_by_city = {key: load_clip_to_trip(args.env, key, args.scope) for key in cities}

    def _ref_path(prefix, key):
        # In country scope only the TA country-union files exist; the prefix is
        # ignored and we read ta_country_<key>.json directly.
        if args.scope == "country":
            return args.data_dir / f"ta_country_{key}.json"
        return args.data_dir / f"{prefix}_{key}.json"

    def _run(ref_prefix, match_fn, ref_label, out_subdir):
        ref_by_city = {}
        missing = []
        for city in cities:
            p = _ref_path(ref_prefix, city)
            if not p.exists():
                missing.append(city)
                continue
            ref_by_city[city] = load_reference(p, args.scope)
            print(f"  {city}: {len(ref_by_city[city])} {ref_label} entries  ({p.name})")
        if missing:
            print(f"  [skip] {ref_label} reference missing for: {missing}")
        if not ref_by_city:
            print(f"  No {ref_label} references found — skipping {ref_label} comparison.")
            return None

        active_cities = list(ref_by_city.keys())
        matched_by_city = {}
        for city in active_cities:
            print(f"\nMatching {city} vs {ref_label}...")
            matched_by_city[city] = match_fn(ctc_by_city[city], ref_by_city[city])
            for tier in ("mainstream", "niche", "social_exclusive"):
                n = sum(1 for p in matched_by_city[city] if p["tier"] == tier)
                print(f"  {tier:<18} {n}")

        metrics = compute_metrics(matched_by_city, ref_by_city)

        out_dir = args.output / out_subdir
        out_dir.mkdir(parents=True, exist_ok=True)
        with open(out_dir / "summary.json", "w") as f:
            json.dump(metrics, f, indent=2)
        print(f"\nSaved summary to {out_dir}/summary.json")

        if not args.no_figures:
            figures_dir = out_dir / "figures"
            figures_dir.mkdir(parents=True, exist_ok=True)
            print("Generating figures...")
            fig1_tier_classification(metrics, figures_dir, ref_label, active_cities)
            fig2_category_distribution(metrics, figures_dir, ref_label, active_cities)
            fig3_rank_histogram(metrics, figures_dir, ref_label, active_cities)
            fig4_cost_tier_heatmap(metrics, figures_dir, active_cities)
            print(f"\nFigures: {figures_dir}")

        print("\n" + "=" * 60)
        print(f"THESIS SUMMARY — vs. {ref_label} ({args.scope} scope)")
        print("=" * 60)
        for city in active_cities:
            m = metrics[city]
            print(f"\n{city.upper()}")
            print(f"  Clip-to-Trip strict-verified destinations: {m['total_ctc_destinations']}")
            print(f"  Clip-to-Trip strict-verified mentions: {m['total_ctc_mentions']}")
            print(f"  {ref_label} entries:  {m['total_ta_entries']}")
            print(f"  Mainstream (top-60):  {m['tier_pcts']['mainstream']:.1f}%  ({m['tier_counts']['mainstream']})")
            print(f"  Niche (rank > 60):    {m['tier_pcts']['niche']:.1f}%  ({m['tier_counts']['niche']})")
            print(f"  Social-exclusive:     {m['tier_pcts']['social_exclusive']:.1f}%  ({m['tier_counts']['social_exclusive']})")

        return metrics

    ta_subdir = "ta_country" if args.scope == "country" else "ta"
    gm_subdir = "gm_country" if args.scope == "country" else "gm"

    if not args.no_ta:
        print("\n=== TripAdvisor comparison ===")
        _run("ta_places", match_places_ta, "TripAdvisor", ta_subdir)

    # No GM country-union reference exists; skip GM in country scope.
    if not args.no_gm and args.scope == "city":
        print("\n=== Google Maps comparison ===")
        _run("places", match_places, "Google Maps", gm_subdir)


if __name__ == "__main__":
    main()
