"""
Corpus statistics for the "Dataset Overview and Characterisation" section
of the Clip-to-Trip evaluation chapter.

Reads data from MongoDB + download manifests, computes pipeline funnel,
geocoder uplift, deduplication rates, category/cost/time distributions,
extraction multiplicity, and (optionally) geographic concentration via the
Google Places API.

Usage:
    python corpus_stats.py --env ../config.env --output results/
    python corpus_stats.py --env ../config.env --output results/ --geo
"""

import argparse
import json
import os
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
from dotenv import load_dotenv
from pymongo import MongoClient

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

# Paired-hue palette: each country and its dominant-city scope share a hue
# at different lightness, so the dual-scope structure is visually obvious
# in any chart that plots multiple datasets on the same axis. Must match
# planning/eval_figures.py COLORS so figures render consistently.
COLORS = {
    "korea":       "#1f78b4",  # dark blue
    "seoul":       "#a6cee3",  # light blue
    "italy":       "#e6550d",  # dark orange
    "rome":        "#fdbf6f",  # light orange
    "switzerland": "#6a3d9a",  # dark purple
    "zurich":      "#cab2d6",  # light purple
}

# All six datasets the chapter reports on. Per chapter convention the new
# Korean dataset (Mongo id "korea-2", places_korea_v2) is rendered as just
# "Korea". The legacy Mongo "korea" / "places_korea" dataset is excluded.
#
# Tuple shape: (key, label, color, places_collection, analyses_collection,
#               pipeline_jobs_dataset_id, scope)
DATASETS = [
    ("korea",       "Korea",        COLORS["korea"],       "places_korea_v2",    "video_analyses_korea_v2",    "korea-2",     "country"),
    ("italy",       "Italy",        COLORS["italy"],       "places_italy",       "video_analyses_italy",       "italy",       "country"),
    ("switzerland", "Switzerland",  COLORS["switzerland"], "places_switzerland", "video_analyses_switzerland", "switzerland", "country"),
    ("seoul",       "Seoul",        COLORS["seoul"],       "places_seoul",       "video_analyses_seoul",       "seoul",       "city"),
    ("rome",        "Rome",         COLORS["rome"],        "places_rome",        "video_analyses_rome",        "rome",        "city"),
    ("zurich",      "Zurich",       COLORS["zurich"],      "places_zurich",      "video_analyses_zurich",      "zurich",      "city"),
]
DATASET_BY_KEY = {d[0]: d for d in DATASETS}
DATASET_KEYS = [d[0] for d in DATASETS]

# Cap each dataset to its first N analysed videos (ordered by `created_at`
# ascending) so funnel + distribution numbers are comparable across datasets.
# 500 is the intended ingestion budget; pre-cap counts vary (Korea/Seoul/
# Zurich = 500, Italy = 517, Switzerland = 718, Rome = 1,037).
MAX_VIDEOS_PER_DATASET = 500

# Cost tier normalisation
COST_BUCKETS = ["Free", "$", "$$", "$$$", "Mixed/Other"]

def normalise_cost(raw: str) -> str:
    if not raw:
        return "Mixed/Other"
    r = raw.strip()
    if r in ("Free", "$", "$$", "$$$"):
        return r
    if r.lower() in ("n/a", ""):
        return "Mixed/Other"
    return "Mixed/Other"


# Visiting-time normalisation
TIME_BUCKETS = ["Morning", "Daytime", "Evening", "Night", "Anytime", "Other"]

def normalise_time(raw: str) -> str:
    if not raw:
        return "Other"
    r = raw.lower().strip()
    if r in ("n/a", ""):
        return "Other"
    if "anytime" in r or r == "any":
        return "Anytime"
    if "morning" in r or "sunrise" in r or "breakfast" in r or "lunch" in r or "lunchtime" in r:
        return "Morning"
    if "daytime" in r or ("day" in r and "weekday" not in r) or "afternoon" in r:
        return "Daytime"
    if "evening" in r or "sunset" in r or "dinner" in r:
        return "Evening"
    if "night" in r or "nightlife" in r or "overnight" in r:
        return "Night"
    return "Other"


# ---------------------------------------------------------------------------
# MongoDB helpers
# ---------------------------------------------------------------------------

def connect(env_path: Path):
    load_dotenv(Path(__file__).parent / ".env")
    load_dotenv(env_path)
    uri = os.getenv("MONGODB_URI")
    db_name = os.getenv("MONGO_DATABASE", "travel_buddy")
    client = MongoClient(uri)
    return client, client[db_name]


def load_places(db, key: str) -> list[dict]:
    return list(db[DATASET_BY_KEY[key][3]].find({}))


def load_video_analyses(db, key: str) -> list[dict]:
    return list(db[DATASET_BY_KEY[key][4]].find({}))


def cap_to_first_n_videos(analyses: list[dict], places: list[dict],
                          n: int) -> tuple[list[dict], list[dict], int]:
    """Cap a dataset to its first `n` SUCCESSFUL unique videos by `created_at` ASC.

    Returns (capped_analyses, capped_places, dropped_unique_video_count).
    Steps:
      1. Deduplicate analyses by `video_id`, preferring the successful
         attempt (any `success in (True, "True")`); ties broken by most
         recent `created_at`. (Some collections — notably Switzerland's
         Nov 2025 batch — contain retry duplicates where each retry was
         inserted as a new doc instead of updating the existing one.)
      2. Drop unsuccessful videos entirely.
      3. Sort the surviving successful list by `created_at` ASC.
      4. Take the first `n`.
      5. Filter places to those whose `source_video_id` is kept.
    Records with no `video_id` are excluded entirely.
    """
    by_vid: dict = {}
    for a in analyses:
        vid = a.get("video_id")
        if not vid:
            continue
        prev = by_vid.get(vid)
        if prev is None:
            by_vid[vid] = a
            continue
        a_ok    = a.get("success")    in (True, "True")
        prev_ok = prev.get("success") in (True, "True")
        if a_ok and not prev_ok:
            by_vid[vid] = a
        elif a_ok == prev_ok:
            a_t    = a.get("created_at")
            prev_t = prev.get("created_at")
            if a_t is not None and (prev_t is None or a_t > prev_t):
                by_vid[vid] = a

    successful = [a for a in by_vid.values()
                  if a.get("success") in (True, "True")]
    sorted_a = sorted(
        successful,
        key=lambda a: (a.get("created_at") is None, a.get("created_at"), str(a.get("_id"))),
    )
    if len(sorted_a) <= n:
        kept = sorted_a
        dropped = 0
    else:
        kept = sorted_a[:n]
        dropped = len(sorted_a) - n
    kept_ids = {a.get("video_id") for a in kept}
    capped_places = [p for p in places if p.get("source_video_id") in kept_ids]
    return kept, capped_places, dropped


def query_download_counts(db, key: str) -> dict | None:
    """Aggregate download counts from completed `pipeline_jobs.stages` where
    `stage == 1` (download) for the dataset's pipeline_jobs id.

    Returns None when no completed stage-1 records exist (e.g. the dataset
    was created via rename or pre-dates pipeline_jobs tracking). Datasets
    that received top-up ingestions show multiple completed runs; counts
    from all such runs are summed.
    """
    pipeline_id = DATASET_BY_KEY[key][5]
    cur = db["pipeline_jobs"].find({
        "dataset_id": pipeline_id,
        "stages.stage": 1,
        "status": "completed",
    })
    total = succ = fail = 0
    runs = 0
    for j in cur:
        for s in j.get("stages", []):
            if s.get("stage") != 1 or s.get("status") != "completed":
                continue
            t = s.get("items_total") or 0
            if t == 0:
                continue
            total += t
            succ += s.get("items_processed") or 0
            fail += s.get("items_failed") or 0
            runs += 1
    if runs == 0:
        return None
    return {
        "downloaded_total": total,
        "downloaded_success": succ,
        "downloaded_failed": fail,
        "runs_aggregated": runs,
    }


# ---------------------------------------------------------------------------
# Metric computations
# ---------------------------------------------------------------------------

def is_verified_strict(place: dict) -> bool:
    """Deterministic, model-agnostic 'verified' rule.

    The legacy `location_enrichment.verified` field was set by an LLM whose
    prompt and model changed between the Nov 2025 and May 2026 ingestions, so
    the field is not cross-batch comparable. This rule depends only on what
    the geocoder writes deterministically, and is reproducible from raw data
    without re-enrichment.

    Rule: confidence == "high" AND location_enrichment.geometry exists.
    """
    enr = place.get("location_enrichment") or {}
    if enr.get("confidence") != "high":
        return False
    geom = enr.get("geometry") or {}
    return geom.get("lat") is not None and geom.get("lng") is not None


def normalise_destination_name(place: dict) -> str:
    """Normalise the extracted subject/name for coordinate fallback keys."""
    raw = (
        place.get("main_subject")
        or place.get("subject")
        or place.get("name")
        or place.get("place_name")
        or ""
    )
    return re.sub(r"\s+", " ", str(raw).strip().lower())


def destination_dedup_key(place: dict) -> tuple | None:
    """Return the destination-level dedup key for a strict-verified record.

    Key priority follows the comparison plan:
      1. location_enrichment.place_id
      2. location_enrichment.google_place_id
      3. rounded coordinates plus normalized subject/name
    """
    enr = place.get("location_enrichment") or {}
    place_id = enr.get("place_id")
    if place_id:
        return ("place_id", str(place_id))

    google_place_id = enr.get("google_place_id")
    if google_place_id:
        return ("google_place_id", str(google_place_id))

    geom = enr.get("geometry") or {}
    lat = geom.get("lat")
    lng = geom.get("lng")
    name = normalise_destination_name(place)
    if lat is None or lng is None or not name:
        return None

    try:
        return ("coords_name", round(float(lat), 5), round(float(lng), 5), name)
    except (TypeError, ValueError):
        return None


def dedup_verified_destinations(places: list[dict]) -> list[dict]:
    """Deduplicate strict-verified mention records into destination records.

    The first record for a destination is kept as the representative. A
    `mention_count` field is added to that representative so downstream
    consumers can still inspect creator-attention concentration.
    """
    reps: dict[tuple, dict] = {}
    for place in places:
        if not is_verified_strict(place):
            continue
        key = destination_dedup_key(place)
        if key is None:
            key = ("record_id", str(place.get("_id") or id(place)))

        if key not in reps:
            rep = dict(place)
            rep["mention_count"] = 0
            reps[key] = rep
        reps[key]["mention_count"] += 1
    return list(reps.values())


def compute_funnel(analyses: list[dict], places: list[dict],
                   download_counts: dict | None) -> dict:
    """Funnel for one dataset.

    `download_counts` is from `query_download_counts()` and may be None
    when no pipeline_jobs records exist. In that case downloaded_* fields
    are emitted as None and downstream rate code must handle the absence.
    """
    analyzed = len(analyses)
    raw_docs = len(places)
    relevant = sum(1 for p in places if p.get("is_relevant", True))
    verified = sum(1 for p in places if is_verified_strict(p))
    return {
        "downloaded_total":   (download_counts or {}).get("downloaded_total"),
        "downloaded_success": (download_counts or {}).get("downloaded_success"),
        "downloaded_failed":  (download_counts or {}).get("downloaded_failed"),
        "download_runs_aggregated": (download_counts or {}).get("runs_aggregated", 0),
        "analyzed_by_gemini": analyzed,
        "raw_place_docs": raw_docs,
        "relevant_place_docs": relevant,
        "verified_places": verified,
    }


def compute_video_outcomes(analyses: list[dict], places: list[dict]) -> dict:
    """Classify each capped, successfully analysed video by its best outcome.

    The four outcomes are mutually exclusive and exhaustive. Relevance is a
    record-level model output, so a video counts as relevant when at least one
    returned record is both relevant and in-country. Current records use
    `is_in_country`; older records use the equivalent `is_korea` field.
    """
    video_ids = []
    for analysis in analyses:
        video_id = analysis.get("video_id")
        if not video_id:
            raise ValueError("Video-outcome input contains an analysis without a video ID")
        video_ids.append(video_id)
    if len(video_ids) != len(set(video_ids)):
        raise ValueError("Video-outcome input contains duplicate video IDs")

    kept_ids = set(video_ids)
    by_video: defaultdict[str, list[dict]] = defaultdict(list)
    for place in places:
        video_id = place.get("source_video_id")
        if video_id in kept_ids:
            by_video[video_id].append(place)

    counts: Counter = Counter()
    for video_id in video_ids:
        records = by_video.get(video_id, [])
        if not records:
            counts["no_output"] += 1
            continue

        relevant_records = []
        for place in records:
            relevant = place.get("is_relevant")
            in_country = place.get("is_in_country")
            if in_country is None:
                in_country = place.get("is_korea")
            if relevant is None or in_country is None:
                raise ValueError(
                    f"Missing relevance/country flag for place {place.get('_id')} "
                    f"from video {video_id}"
                )
            if relevant is True and in_country is True:
                relevant_records.append(place)

        if not relevant_records:
            counts["irrelevant_or_outside"] += 1
        elif any(is_verified_strict(place) for place in relevant_records):
            counts["strict_verified"] += 1
        else:
            counts["relevant_no_verified"] += 1

    outcome_keys = (
        "no_output",
        "irrelevant_or_outside",
        "relevant_no_verified",
        "strict_verified",
    )
    classified = sum(counts[key] for key in outcome_keys)
    if classified != len(video_ids):
        raise ValueError(
            f"Video outcomes do not sum to analysed videos: "
            f"{classified} != {len(video_ids)}"
        )

    return {
        "analyzed_videos": len(video_ids),
        **{key: counts[key] for key in outcome_keys},
    }


def compute_kakao_uplift(places: list[dict]) -> dict:
    verified = [p for p in places if is_verified_strict(p)]
    kakao = sum(1 for p in verified if (p.get("location_enrichment") or {}).get("source") == "kakao")
    google = sum(1 for p in verified if (p.get("location_enrichment") or {}).get("source") == "google")
    total = len(verified)
    return {
        "kakao": kakao,
        "google": google,
        "total_verified": total,
        "kakao_pct": round(100 * kakao / total, 1) if total else 0,
    }


def compute_deduplication(places: list[dict]) -> dict:
    verified = [p for p in places if is_verified_strict(p)]
    total = len(verified)
    unique = len(dedup_verified_destinations(places))
    return {
        "total_verified": total,
        "unique_place_ids": unique,
        "dedup_rate_pct": round(100 * unique / total, 1) if total else 0,
    }


def compute_categories(places: list[dict]) -> dict:
    destinations = dedup_verified_destinations(places)
    counts = Counter(p.get("category", "Other") for p in destinations)
    total = sum(counts.values())
    return {
        "counts": dict(counts.most_common()),
        "pcts": {k: round(100 * v / total, 1) for k, v in counts.items()} if total else {},
    }


def compute_cost_tiers(places: list[dict]) -> dict:
    destinations = dedup_verified_destinations(places)
    buckets: Counter = Counter()
    for p in destinations:
        buckets[normalise_cost(p.get("estimated_cost", ""))] += 1
    total = sum(buckets.values())
    return {
        "counts": {b: buckets.get(b, 0) for b in COST_BUCKETS},
        "pcts": {b: round(100 * buckets.get(b, 0) / total, 1) for b in COST_BUCKETS} if total else {},
    }


def compute_visiting_time(places: list[dict]) -> dict:
    verified = [p for p in places if is_verified_strict(p)]
    buckets: Counter = Counter()
    for p in verified:
        buckets[normalise_time(p.get("recommended_time", ""))] += 1
    total = sum(buckets.values())
    return {
        "counts": {b: buckets.get(b, 0) for b in TIME_BUCKETS},
        "pcts": {b: round(100 * buckets.get(b, 0) / total, 1) for b in TIME_BUCKETS} if total else {},
    }


def compute_multiplicity(places: list[dict]) -> dict:
    verified = [p for p in places if is_verified_strict(p)]

    # Places per video
    by_video: Counter = Counter(p.get("source_video_id") for p in verified)
    ppv = list(by_video.values())
    ppv_dist = dict(sorted(Counter(ppv).items()))

    # Videos per unique place
    by_place: Counter = Counter(
        (p.get("location_enrichment") or {}).get("place_id")
        for p in verified
        if (p.get("location_enrichment") or {}).get("place_id")
    )
    vpp = list(by_place.values())
    vpp_dist = dict(sorted(Counter(vpp).items()))

    def stats(vals):
        if not vals:
            return {"mean": 0, "median": 0, "max": 0}
        return {
            "mean": round(statistics.mean(vals), 2),
            "median": round(statistics.median(vals), 2),
            "max": max(vals),
        }

    return {
        "places_per_video": {"distribution": ppv_dist, "stats": stats(ppv)},
        "videos_per_place": {"distribution": vpp_dist, "stats": stats(vpp)},
    }


# ---------------------------------------------------------------------------
# Geographic concentration (optional, requires Google Places API)
# ---------------------------------------------------------------------------

def compute_geo_concentration(places: list[dict], api_key: str, cache_path: Path, top_n: int = 10) -> list[dict]:
    import time
    try:
        import requests
    except ImportError:
        print("  [geo] requests not installed — skipping geographic concentration")
        return []

    # Load cache
    cache: dict = {}
    if cache_path.exists():
        with open(cache_path) as fh:
            cache = json.load(fh)

    verified = [p for p in places if is_verified_strict(p)]
    district_counter: Counter = Counter()

    for p in verified:
        enr = p.get("location_enrichment") or {}
        gid = enr.get("google_place_id")
        lat = (enr.get("geometry") or {}).get("lat")
        lng = (enr.get("geometry") or {}).get("lng")

        district = None
        cache_key = gid or f"{lat},{lng}"

        if cache_key in cache:
            district = cache[cache_key]
        elif lat and lng:
            # Reverse geocode via Google Geocoding API
            url = "https://maps.googleapis.com/maps/api/geocode/json"
            params = {"latlng": f"{lat},{lng}", "key": api_key, "result_type": "sublocality|locality"}
            try:
                resp = requests.get(url, params=params, timeout=10)
                data = resp.json()
                if data.get("results"):
                    components = data["results"][0].get("address_components", [])
                    for comp in components:
                        types = comp.get("types", [])
                        if "sublocality_level_1" in types or "sublocality" in types:
                            district = comp["long_name"]
                            break
                    if not district:
                        for comp in components:
                            if "locality" in comp.get("types", []):
                                district = comp["long_name"]
                                break
            except Exception as e:
                print(f"  [geo] API error for {cache_key}: {e}")
            cache[cache_key] = district
            time.sleep(0.05)  # rate limit

        if district:
            district_counter[district] += 1

    # Save updated cache
    with open(cache_path, "w") as fh:
        json.dump(cache, fh, ensure_ascii=False, indent=2)

    return [{"district": d, "count": c} for d, c in district_counter.most_common(top_n)]


# ---------------------------------------------------------------------------
# Figure generation
# ---------------------------------------------------------------------------

plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "text.usetex": False})


# (key, label, color) tuples in the order figures should render them.
# Driven off DATASETS so the figures pick up new datasets automatically.
COUNTRIES = [(d[0], d[1], d[2]) for d in DATASETS]


def _bar_group(ax, datasets: list, labels: list, colors: list):
    n = len(datasets)
    x = np.arange(len(labels))
    w = 0.8 / n
    for i, (vals, label, color) in enumerate(zip(datasets, [c[1] for c in COUNTRIES], colors)):
        ax.bar(x + (i - n / 2 + 0.5) * w, vals, w, color=color, label=label)


def fig_category(cats: dict, out_path: Path):
    all_cats = ["Cultural Experience", "Entertainment", "Nature", "Food", "Shopping", "Cafe", "Nightlife", "Accommodation"]
    pct_sets = []
    for key, label, color in COUNTRIES:
        if key not in cats:
            continue
        vals = [cats[key]["counts"].get(c, 0) for c in all_cats]
        total = sum(vals)
        pct_sets.append(([100 * v / total for v in vals] if total else vals, label, color))

    x = np.arange(len(all_cats))
    n = len(pct_sets)
    w = 0.8 / n
    fig, ax = plt.subplots(figsize=(10, 4.5))
    for i, (pcts, label, color) in enumerate(pct_sets):
        n_label = cats[[c[0] for c in COUNTRIES][i]]["counts"]
        total_n = sum(n_label.values())
        ax.bar(x + (i - n / 2 + 0.5) * w, pcts, w, color=color, label=f"{label} (n={total_n:,})")
    ax.set_xticks(x)
    ax.set_xticklabels(all_cats, rotation=25, ha="right")
    ax.set_ylabel("Share of verified places (%)")
    ax.legend()
    ax.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.0f%%"))
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"  Saved {out_path.name}")


def fig_cost_tier(cost: dict, out_path: Path):
    buckets = COST_BUCKETS
    bucket_labels = ["Free", "Low", "Mid", "High", "Mixed"]
    x = np.arange(len(buckets))
    n = len(COUNTRIES)
    w = 0.8 / n
    fig, ax = plt.subplots(figsize=(8, 4))
    for i, (key, label, color) in enumerate(COUNTRIES):
        if key not in cost:
            continue
        pcts = [cost[key]["pcts"].get(b, 0) for b in buckets]
        ax.bar(x + (i - n / 2 + 0.5) * w, pcts, w, color=color, label=label)
    ax.set_xticks(x)
    ax.set_xticklabels(bucket_labels)
    ax.set_ylabel("Share of verified places (%)")
    ax.legend()
    ax.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.0f%%"))
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"  Saved {out_path.name}")


def fig_visiting_time(vtime: dict, out_path: Path):
    buckets = TIME_BUCKETS
    x = np.arange(len(buckets))
    n = len(COUNTRIES)
    w = 0.8 / n
    fig, ax = plt.subplots(figsize=(8, 4))
    for i, (key, label, color) in enumerate(COUNTRIES):
        if key not in vtime:
            continue
        pcts = [vtime[key]["pcts"].get(b, 0) for b in buckets]
        ax.bar(x + (i - n / 2 + 0.5) * w, pcts, w, color=color, label=label)
    ax.set_xticks(x)
    ax.set_xticklabels(buckets)
    ax.set_ylabel("Share of verified places (%)")
    ax.legend()
    ax.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.0f%%"))
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"  Saved {out_path.name}")


def fig_places_per_video(mult: dict, out_path: Path):
    n = len(COUNTRIES)
    fig, axes = plt.subplots(1, n, figsize=(5 * n, 4), sharey=False)
    for ax, (key, label, color) in zip(axes, COUNTRIES):
        if key not in mult:
            continue
        dist = mult[key]["places_per_video"]["distribution"]
        xs = list(dist.keys())
        ys = list(dist.values())
        ax.bar(xs, ys, color=color, width=0.7)
        s = mult[key]["places_per_video"]["stats"]
        ax.set_title(f"{label}\n(mean={s['mean']}, median={s['median']})")
        ax.set_xlabel("Places extracted per video")
        ax.set_ylabel("Number of videos")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"  Saved {out_path.name}")


def fig_videos_per_place(mult: dict, out_path: Path):
    n = len(COUNTRIES)
    fig, axes = plt.subplots(1, n, figsize=(5 * n, 4), sharey=False)
    for ax, (key, label, color) in zip(axes, COUNTRIES):
        if key not in mult:
            continue
        dist = mult[key]["videos_per_place"]["distribution"]
        capped: Counter = Counter()
        for k, v in dist.items():
            capped[min(k, 15)] += v
        xs = sorted(capped.keys())
        ys = [capped[x] for x in xs]
        xlabels = [str(x) if x < 15 else "15+" for x in xs]
        ax.bar(range(len(xs)), ys, color=color, width=0.7)
        ax.set_xticks(range(len(xs)))
        ax.set_xticklabels(xlabels)
        s = mult[key]["videos_per_place"]["stats"]
        ax.set_title(f"{label}\n(mean={s['mean']}, median={s['median']})")
        ax.set_xlabel("Videos per unique place")
        ax.set_ylabel("Number of unique places")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"  Saved {out_path.name}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", default="../config.env", help="Path to config.env")
    parser.add_argument("--output", default="results/", help="Output directory")
    parser.add_argument("--geo", action="store_true", help="Compute geographic concentration (needs Google API)")
    args = parser.parse_args()

    out_dir = Path(args.output)
    fig_dir = out_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)

    print("Connecting to MongoDB…")
    client, db = connect(Path(args.env))

    print("Loading data…")
    data: dict[str, dict] = {}
    for k in DATASET_KEYS:
        print(f"  {k}: places + analyses + pipeline_jobs")
        data[k] = {
            "places":   load_places(db, k),
            "analyses": load_video_analyses(db, k),
            "downloads": query_download_counts(db, k),
        }
    client.close()

    print(f"Capping each dataset to first {MAX_VIDEOS_PER_DATASET} analysed videos…")
    for k in DATASET_KEYS:
        a_full, p_full = data[k]["analyses"], data[k]["places"]
        capped_a, capped_p, dropped = cap_to_first_n_videos(
            a_full, p_full, MAX_VIDEOS_PER_DATASET
        )
        if dropped:
            print(f"  {k}: {len(a_full)} → {len(capped_a)} analyses ({dropped} dropped); "
                  f"places {len(p_full)} → {len(capped_p)}")
        data[k]["analyses"] = capped_a
        data[k]["places"]   = capped_p

    print("Computing metrics…")
    result = {
        "funnel":         {k: compute_funnel(data[k]["analyses"], data[k]["places"], data[k]["downloads"]) for k in DATASET_KEYS},
        "video_outcomes": {k: compute_video_outcomes(data[k]["analyses"], data[k]["places"]) for k in DATASET_KEYS},
        "kakao_uplift":   compute_kakao_uplift(data["korea"]["places"]),
        "deduplication":  {k: compute_deduplication(data[k]["places"]) for k in DATASET_KEYS},
        "categories":     {k: compute_categories(data[k]["places"]) for k in DATASET_KEYS},
        "cost_tiers":     {k: compute_cost_tiers(data[k]["places"]) for k in DATASET_KEYS},
        "visiting_time":  {k: compute_visiting_time(data[k]["places"]) for k in DATASET_KEYS},
        "multiplicity":   {k: compute_multiplicity(data[k]["places"]) for k in DATASET_KEYS},
        "geo_concentration": {k: [] for k in DATASET_KEYS},
    }

    if args.geo:
        api_key = os.getenv("GOOGLE_MAPS_API_KEY", "")
        if not api_key:
            print("  [geo] GOOGLE_MAPS_API_KEY not set — skipping")
        else:
            cache_path = out_dir / "geo_cache.json"
            for k in DATASET_KEYS:
                print(f"  Computing {k} geographic concentration…")
                result["geo_concentration"][k] = compute_geo_concentration(
                    data[k]["places"], api_key, cache_path
                )

    # Save JSON
    summary_path = out_dir / "corpus_summary.json"
    with open(summary_path, "w") as fh:
        json.dump(result, fh, indent=2)
    print(f"\nSaved summary → {summary_path}")

    # Generate figures
    print("\nGenerating figures…")
    fig_category(result["categories"], fig_dir / "corpus_fig_1_category_by_country.png")
    fig_cost_tier(result["cost_tiers"], fig_dir / "corpus_fig_2_cost_tier.png")
    fig_visiting_time(result["visiting_time"], fig_dir / "corpus_fig_3_visiting_time.png")
    fig_places_per_video(result["multiplicity"], fig_dir / "corpus_fig_4_places_per_video.png")
    fig_videos_per_place(result["multiplicity"], fig_dir / "corpus_fig_5_videos_per_place.png")

    # Print human-readable summary
    print("\n" + "=" * 60)
    print("PIPELINE FUNNEL")
    print("=" * 60)
    for k in DATASET_KEYS:
        label = DATASET_BY_KEY[k][1]
        f = result["funnel"][k]
        print(f"\n  {label} ({k})")
        if f["downloaded_total"] is not None:
            print(f"    Downloaded (total/success):  {f['downloaded_total']} / {f['downloaded_success']}"
                  f"  (sum across {f['download_runs_aggregated']} completed stage-1 runs)")
        else:
            print(f"    Downloaded:                  n/a (no pipeline_jobs records)")
        print(f"    Analyzed by Gemini:          {f['analyzed_by_gemini']}")
        print(f"    Raw place docs:              {f['raw_place_docs']}")
        print(f"    Relevant (is_relevant=True): {f['relevant_place_docs']}")
        print(f"    Verified (strict):           {f['verified_places']}")

    ku = result["kakao_uplift"]
    print(f"\n  Kakao uplift (Korea verified): {ku['kakao']}/{ku['total_verified']} = {ku['kakao_pct']}%")

    print("\n" + "=" * 60)
    print("DEDUPLICATION")
    print("=" * 60)
    for k in DATASET_KEYS:
        d = result["deduplication"][k]
        print(f"  {DATASET_BY_KEY[k][1]:<14} {d['unique_place_ids']:>5} unique / {d['total_verified']:>5} verified"
              f" = {d['dedup_rate_pct']:>5}% unique")

    print("\n" + "=" * 60)
    print("CATEGORIES (strict-verified, %)")
    print("=" * 60)
    for k in DATASET_KEYS:
        print(f"\n  {DATASET_BY_KEY[k][1]} ({k})")
        for cat, pct in sorted(result["categories"][k]["pcts"].items(), key=lambda x: -x[1]):
            count = result["categories"][k]["counts"].get(cat, 0)
            print(f"    {cat:<25} {pct:>5.1f}%  (n={count})")

    print("\n" + "=" * 60)
    print("COST TIERS (strict-verified, %)")
    print("=" * 60)
    for k in DATASET_KEYS:
        print(f"\n  {DATASET_BY_KEY[k][1]} ({k})")
        for b in COST_BUCKETS:
            pct = result["cost_tiers"][k]["pcts"].get(b, 0)
            count = result["cost_tiers"][k]["counts"].get(b, 0)
            print(f"    {b:<12} {pct:>5.1f}%  (n={count})")

    print("\n" + "=" * 60)
    print("VISITING TIME (strict-verified, normalised, %)")
    print("=" * 60)
    for k in DATASET_KEYS:
        print(f"\n  {DATASET_BY_KEY[k][1]} ({k})")
        for b in TIME_BUCKETS:
            pct = result["visiting_time"][k]["pcts"].get(b, 0)
            count = result["visiting_time"][k]["counts"].get(b, 0)
            print(f"    {b:<12} {pct:>5.1f}%  (n={count})")

    print("\n" + "=" * 60)
    print("EXTRACTION MULTIPLICITY")
    print("=" * 60)
    for k in DATASET_KEYS:
        m = result["multiplicity"][k]
        ppv = m["places_per_video"]["stats"]
        vpp = m["videos_per_place"]["stats"]
        print(f"\n  {DATASET_BY_KEY[k][1]} ({k})")
        print(f"    Places per video:  mean={ppv['mean']}, median={ppv['median']}, max={ppv['max']}")
        print(f"    Videos per place:  mean={vpp['mean']}, median={vpp['median']}, max={vpp['max']}")

    if args.geo:
        print("\n" + "=" * 60)
        print("GEOGRAPHIC CONCENTRATION (top 10)")
        print("=" * 60)
        for k in DATASET_KEYS:
            print(f"\n  {DATASET_BY_KEY[k][1]} ({k})")
            for i, entry in enumerate(result["geo_concentration"][k], 1):
                print(f"    {i:>2}. {entry['district']:<30} {entry['count']}")


if __name__ == "__main__":
    main()
