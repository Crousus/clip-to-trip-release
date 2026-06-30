"""
Tier 1 + Tier 2 statistical analyses for the restructured Evaluation chapter.

Reads:
  - corpus_summary.json (corpus_stats.py output)
  - ta/summary.json     (TripAdvisor comparison output)
  - summary.json        (Google Maps cross-platform comparison output)

Computes:
  Tier 1
    - Funnel-derived per-stage rates with Wilson 95% CIs
    - Per-country end-to-end yield (raw + unique-place)
    - Distinct TripAdvisor top-60 entries matched by mainstream CTT destinations
  Tier 2
    - Chi-square test on category x country
    - Jensen-Shannon divergence: Clip-to-Trip vs TripAdvisor categories per city
    - Two-proportion z-test on Seoul vs Rome social-exclusivity
    - Lorenz curve + Gini coefficient on videos-per-place per country
    - Top-K (10/20/50) concentration on the videos-per-place distribution
    - Bootstrap CIs on every reported proportion (Wilson form, exact for proportions)

Outputs human-readable text + a JSON blob to results/eval_stats.json.

Run from base conda env:
    cd /home/johannes/projects/thesis-paper/planning
    python eval_stats.py
"""

from __future__ import annotations

from collections import Counter
import json
import math
import re
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from scipy import stats

DATA_DIR = Path("/home/johannes/projects/thesis/travel-buddy-clean/tripadvisor_comparison/results")
TA_COUNTRY_ITALY_REF_PATH = Path(
    "/home/johannes/projects/thesis/travel-buddy-clean/tripadvisor_comparison/data/ta_country_italy_direct.json"
)
CORPUS_PATH = DATA_DIR / "corpus_summary.json"
TA_PATH = DATA_DIR / "ta" / "summary.json"
GMAPS_PATH = DATA_DIR / "gm" / "summary.json"
SANITIZED_TA_SUMMARY_PATH = Path(__file__).parent / "ta_ctt_rejected_rematch_summary.json"
SANITIZED_TA_MATCHES_PATH = Path(__file__).parent / "ta_ctt_sanitized_matches_rescued.json"
AGENT_TA_MATCHES_PATH = Path(__file__).parent / "ta_ctt_sanitized_matches_agent_lenient.json"
AGENT_TA_STRICT_MATCHES_PATH = Path(__file__).parent / "ta_ctt_sanitized_matches_agent_strict.json"
AGENT_TA_VERDICTS_PATH = Path(__file__).parent / "ta_match_agent_verdicts_full.json"
AGENT_TA_CLEANING_SUMMARY_PATH = Path(__file__).parent / "ta_match_agent_cleaning_summary.json"
HUMAN_TA_VALIDATION_PATH = Path(__file__).parent / "ta_match_human_validation_subset.json"
CITIES = ("seoul", "rome", "zurich")
# City → its country counterpart in the dual-scope corpus, for JS divergence.
CITY_TO_COUNTRY = {"seoul": "korea", "rome": "italy", "zurich": "switzerland"}
OUT_PATH = Path(__file__).parent / "eval_stats.json"
MANUAL_VALIDATION_DIR = Path("/home/johannes/projects/classify/planning")
MANUAL_VALIDATION_DATASETS = ("italy", "rome", "seoul", "switzerland", "zurich")

# Tier thresholds. Mainstream = matched within the first two TA result pages
# (30 entries per page); niche = matched anywhere deeper in the collected
# reference; social-exclusive = no match in the collected reference at all.
# Sensitivity cutoffs correspond to one, two, and three TA result pages.
MAINSTREAM_RANK_THRESHOLD = 60
TIER_SENSITIVITY_CUTOFFS = (30, 60, 90)
TIER_SENSITIVITY_LABELS = {30: "page1", 60: "page2", 90: "page3"}

COUNTRIES = ("korea", "italy", "switzerland", "seoul", "rome", "zurich")
COUNTRY_LABEL = {
    "korea":       "Korea",
    "italy":       "Italy",
    "switzerland": "Switzerland",
    "seoul":       "Seoul",
    "rome":        "Rome",
    "zurich":      "Zurich",
}
CATEGORIES = [
    "Cultural Experience", "Entertainment", "Nature", "Food",
    "Shopping", "Cafe", "Nightlife", "Accommodation",
]

# ---------------------------------------------------------------------------
# Statistical helpers
# ---------------------------------------------------------------------------

def wilson_ci(k: int, n: int, alpha: float = 0.05) -> Tuple[float, float, float]:
    """Return (point, lower, upper) Wilson 95% CI for k successes in n trials."""
    if n == 0:
        return (0.0, 0.0, 0.0)
    if k > n:
        # Data inconsistency: e.g. stale download manifest but newer Mongo
        # analyses (Switzerland top-up of 2026-05-02). Clamp and warn so the
        # rest of the report still runs; the downstream metric is meaningless
        # for the affected stage and should be ignored.
        print(f"  [warn] wilson_ci: k={k} > n={n}, clamping k to n (manifest likely stale)")
        k = n
    z = stats.norm.ppf(1 - alpha / 2)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    halfwidth = (z / denom) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (p, max(0.0, centre - halfwidth), min(1.0, centre + halfwidth))


def fmt_pct_ci(k: int, n: int) -> str:
    p, lo, hi = wilson_ci(k, n)
    return f"{100*p:.1f}% (95% CI: {100*lo:.1f}-{100*hi:.1f}%, n={n})"


def two_prop_z_test(k1: int, n1: int, k2: int, n2: int) -> Dict[str, float]:
    """Two-proportion z-test (pooled)."""
    p1, p2 = k1 / n1, k2 / n2
    p_pool = (k1 + k2) / (n1 + n2)
    se = math.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    if se == 0:
        return {"diff": p1 - p2, "z": float("inf"), "p_value": 0.0}
    z = (p1 - p2) / se
    p_value = 2 * (1 - stats.norm.cdf(abs(z)))
    # CI for difference (unpooled SE)
    se_diff = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    return {
        "p1": p1, "p2": p2, "diff": p1 - p2,
        "ci95_lo": (p1 - p2) - 1.96 * se_diff,
        "ci95_hi": (p1 - p2) + 1.96 * se_diff,
        "z": z, "p_value": p_value,
    }


def js_divergence(p: np.ndarray, q: np.ndarray) -> float:
    """Jensen-Shannon divergence (base-2 logs, range 0..1)."""
    p = np.asarray(p, dtype=float)
    q = np.asarray(q, dtype=float)
    p = p / p.sum() if p.sum() > 0 else p
    q = q / q.sum() if q.sum() > 0 else q
    m = 0.5 * (p + q)

    def kl(a, b):
        mask = a > 0
        return float(np.sum(a[mask] * np.log2(a[mask] / b[mask])))

    return 0.5 * kl(p, m) + 0.5 * kl(q, m)


def gini(values: List[int]) -> float:
    """Gini coefficient on a list of nonnegative values (e.g. videos-per-place counts)."""
    if not values:
        return 0.0
    arr = np.array(sorted(values), dtype=float)
    n = arr.size
    cum = np.cumsum(arr)
    if cum[-1] == 0:
        return 0.0
    return float((n + 1 - 2 * np.sum(cum) / cum[-1]) / n)


def lorenz_points(values: List[int]) -> Tuple[np.ndarray, np.ndarray]:
    """Return cumulative population fraction (x) and cumulative share (y)."""
    arr = np.array(sorted(values), dtype=float)
    n = arr.size
    if n == 0 or arr.sum() == 0:
        return np.array([0, 1]), np.array([0, 1])
    cum = np.insert(np.cumsum(arr) / arr.sum(), 0, 0.0)
    pop = np.linspace(0, 1, n + 1)
    return pop, cum


def expand_distribution(dist: Dict[str, int]) -> List[int]:
    """Convert {'1': 153, '2': 25, ...} into a flat list of values [1,1,...,2,2,...]."""
    out: List[int] = []
    for k, n in dist.items():
        out.extend([int(k)] * int(n))
    return out


def top_k_concentration(dist: Dict[str, int], ks=(10, 20, 50)) -> Dict[int, float]:
    """For a videos-per-place distribution, what % of total *video records* sit on the top-K places?"""
    counts = expand_distribution(dist)
    counts.sort(reverse=True)
    total_records = sum(counts)
    out: Dict[int, float] = {}
    if total_records == 0:
        return {k: 0.0 for k in ks}
    for k in ks:
        out[k] = sum(counts[:k]) / total_records
    return out


def bootstrap_proportion_ci(k: int, n: int, B: int = 5000, seed: int = 42) -> Tuple[float, float]:
    """Nonparametric bootstrap 95% CI on a proportion."""
    if n == 0:
        return (0.0, 0.0)
    rng = np.random.default_rng(seed)
    sample = rng.binomial(n, k / n, size=B) / n
    return float(np.percentile(sample, 2.5)), float(np.percentile(sample, 97.5))


def ctc_destination_denominator(summary: dict) -> int:
    """Return the CTT comparison denominator, preferring destination counts.

    New compare.py summaries emit `total_ctc_destinations`; older summaries
    used `total_ctc_places`. Keep the fallback so existing result files and
    Typst JSON paths continue to work while the prose can describe `ctt_n` as
    destinations.
    """
    n = summary.get("total_ctc_destinations", summary.get("total_ctc_places"))
    if n is None:
        raise KeyError("comparison summary missing total_ctc_destinations/total_ctc_places")
    return int(n)


# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------

def load_all() -> Tuple[dict, dict, dict]:
    with CORPUS_PATH.open() as fh:
        corpus = json.load(fh)
    with TA_PATH.open() as fh:
        ta = json.load(fh)
    with GMAPS_PATH.open() as fh:
        gmaps = json.load(fh)
    return corpus, ta, gmaps


# ---------------------------------------------------------------------------
# Tier 1
# ---------------------------------------------------------------------------

def funnel_rates(corpus: dict) -> Dict[str, dict]:
    """For each dataset: per-stage retention rates with Wilson CIs.

    `downloaded_total` / `downloaded_success` may be None when the dataset
    has no completed stage-1 records in `pipeline_jobs` (e.g. datasets
    created via rename or that pre-date pipeline tracking — currently
    Switzerland and Rome). Manifest-derived rates are emitted as None
    in that case so the chapter can flag them as not-applicable.
    """
    out: Dict[str, dict] = {}
    for country in COUNTRIES:
        f = corpus["funnel"][country]
        ucnt = corpus["deduplication"][country]["unique_place_ids"]
        n_total = f["downloaded_total"]
        n_succ = f["downloaded_success"]
        n_anal = f["analyzed_by_gemini"]
        n_raw = f["raw_place_docs"]
        n_rel = f["relevant_place_docs"]
        n_ver = f["verified_places"]

        rates = {
            # Mongo-derived (always available)
            "extracted_to_relevant": wilson_ci(n_rel, n_raw),
            "relevant_to_verified":  wilson_ci(n_ver, n_rel),
            "relevant_to_unique":    wilson_ci(ucnt, n_rel),
        }
        # Manifest-derived (skip when pipeline_jobs has no record)
        if n_succ is not None and n_succ > 0:
            rates["uploaded_to_analyzed"] = wilson_ci(n_anal, n_succ)
        else:
            rates["uploaded_to_analyzed"] = None
        if n_total is not None and n_total > 0:
            rates["raw_yield_per_video"]    = wilson_ci(n_ver, n_total)
            rates["unique_yield_per_video"] = wilson_ci(ucnt, n_total)
        else:
            rates["raw_yield_per_video"]    = None
            rates["unique_yield_per_video"] = None

        out[country] = {
            "stages": {
                "downloaded_total": n_total,
                "downloaded_success": n_succ,
                "analyzed_by_gemini": n_anal,
                "raw_place_docs": n_raw,
                "relevant_place_docs": n_rel,
                "verified_places": n_ver,
                "unique_verified_places": ucnt,
            },
            "rates": rates,
        }
    return out


def load_sanitized_ta_ctt() -> Tuple[dict, dict]:
    """Load reviewed TA-CTT match artifacts, if present.

    These files are derived from the raw TA comparison. They remove obvious
    proximity/fuzzy false positives and add strict second-pass rematches for
    rejected rows where a better TA candidate exists.
    """
    matches_path = AGENT_TA_MATCHES_PATH if AGENT_TA_MATCHES_PATH.exists() else SANITIZED_TA_MATCHES_PATH
    if not (SANITIZED_TA_SUMMARY_PATH.exists() and matches_path.exists()):
        return {}, {}
    with SANITIZED_TA_SUMMARY_PATH.open() as fh:
        summary = json.load(fh)
    with matches_path.open() as fh:
        matches = json.load(fh)
    return summary.get("datasets", summary), matches


def match_audit() -> dict:
    """Full agent match verdicts plus human validation subset, when available."""
    if not AGENT_TA_VERDICTS_PATH.exists():
        return {}
    with AGENT_TA_VERDICTS_PATH.open() as fh:
        verdict_doc = json.load(fh)
    rows = verdict_doc.get("matches", [])
    counts = Counter(row.get("agent_verdict") for row in rows)

    cleaning = {}
    if AGENT_TA_CLEANING_SUMMARY_PATH.exists():
        with AGENT_TA_CLEANING_SUMMARY_PATH.open() as fh:
            cleaning = json.load(fh)

    if HUMAN_TA_VALIDATION_PATH.exists():
        with HUMAN_TA_VALIDATION_PATH.open() as fh:
            human_doc = json.load(fh)
        human = [
            row for row in human_doc.get("sample", [])
            if row.get("human_verdict") is not None
        ]
        human_counts = Counter(row.get("human_verdict") for row in human)
        human_agent_agreement = sum(
            1 for row in human
            if row.get("agent_verdict") == row.get("human_verdict")
        )
    else:
        human = [row for row in rows if row.get("human_validation_verdict") is not None]
        human_counts = Counter(row.get("human_validation_verdict") for row in human)
        human_agent_agreement = sum(
            1 for row in human
            if row.get("agent_verdict") == row.get("human_validation_verdict")
        )
    validation = {
        "labelled_n": len(human),
        "counts": dict(human_counts),
    }
    den = human_counts["correct"] + human_counts["partial"] + human_counts["wrong"]
    if den:
        # Named to avoid colliding with the "strict" geocoding gate: exact =
        # human-correct only; correct-or-partial = human-correct plus partial.
        validation["exact_precision"] = _manual_validation_rate(human_counts["correct"], den)
        validation["correct_or_partial_precision"] = _manual_validation_rate(
            human_counts["correct"] + human_counts["partial"], den
        )
    validation["agent_human_exact_agreement_n"] = human_agent_agreement
    validation["agent_human_exact_agreement_pct"] = (
        round(100 * validation["agent_human_exact_agreement_n"] / len(human), 1)
        if human else 0.0
    )

    rematch_n = sum(1 for row in rows if row.get("better_ta_rematch"))

    return {
        "mode": "full_agent_verdicts_with_human_validation_subset",
        "dedup_key": ["dataset", "ctt_name", "ta_name"],
        "population_size": int(verdict_doc.get("meta", {}).get("population_size", len(rows))),
        "better_ta_rematch_n": int(rematch_n),
        "agent_verdict_counts": dict(counts),
        "agent_correct_or_partial": int(counts["correct"] + counts["partial"]),
        "agent_wrong": int(counts["wrong"]),
        "agent_unsure": int(counts["unsure"]),
        "cleaning": cleaning,
        "human_validation": validation,
    }


def tier1_distinct_ta_top60(ta: dict, sanitized_matches: dict | None = None) -> Dict[str, dict]:
    """How many distinct TA top-60 entries do mainstream CTT destinations map onto?

    Approximation: assume each TA city rank uniquely identifies a TA entry, so
    distinct ranks <= 60 in `rankings_of_matched` ≈ distinct TA top-60 entries.
    With destination-level compare.py output these are destination counts; for
    legacy summaries the field names are retained for compatibility.
    """
    out: Dict[str, dict] = {}
    for city in CITIES:
        if city not in ta:
            continue
        if sanitized_matches and city in sanitized_matches:
            ranks = [
                int(rank)
                for row in sanitized_matches[city]
                for rank in [row.get("ta_rank") or row.get("ranking")]
                if rank is not None
            ]
        else:
            ranks = ta[city]["rankings_of_matched"]
        # Filter: rank not None and within the mainstream cutoff
        top60 = [r for r in ranks if r is not None and r <= MAINSTREAM_RANK_THRESHOLD]
        distinct = sorted(set(top60))
        n_destinations = len(top60)
        n_distinct = len(distinct)
        out[city] = {
            "mainstream_records": n_destinations,
            "mainstream_destinations": n_destinations,
            "distinct_top60_entries": n_distinct,
            "avg_records_per_entry": (n_destinations / n_distinct) if n_distinct else 0,
            "avg_destinations_per_entry": (n_destinations / n_distinct) if n_distinct else 0,
            "distinct_rank_values_top60": distinct,
            "concentration_table": _destinations_per_entry(top60),
        }
    return out


def _destinations_per_entry(ranks_top60: List[int]) -> Dict[int, int]:
    """Histogram of how many CTT destinations collapse onto each unique mainstream rank."""
    from collections import Counter
    return dict(Counter(ranks_top60).most_common())


# ---------------------------------------------------------------------------
# Tier 2
# ---------------------------------------------------------------------------

def chi_square_categories(corpus: dict) -> dict:
    """χ² test of independence on category × country contingency table."""
    table = []
    for c in COUNTRIES:
        row = [corpus["categories"][c]["counts"].get(cat, 0) for cat in CATEGORIES]
        table.append(row)
    arr = np.array(table)
    chi2, p, dof, _expected = stats.chi2_contingency(arr)
    n = arr.sum()
    # Cramér's V
    k = min(arr.shape) - 1
    cramers_v = math.sqrt(chi2 / (n * k))
    return {
        "table": {COUNTRIES[i]: {CATEGORIES[j]: int(arr[i, j]) for j in range(len(CATEGORIES))} for i in range(len(COUNTRIES))},
        "chi2": float(chi2),
        "p_value": float(p),
        "df": int(dof),
        "cramers_v": float(cramers_v),
        "n": int(n),
    }


def js_per_city(corpus: dict, ta: dict) -> Dict[str, dict]:
    """Jensen-Shannon divergence Clip-to-Trip vs TripAdvisor category profiles per city.

    Note: TA category counts include an 'Other' bucket for un-mappable subcategories.
    We compute JS on the 8 CTC categories only, dropping the 'Other' bucket from
    the TA side and renormalising — same approach the chapter uses informally.
    """
    out: Dict[str, dict] = {}
    for city in CITIES:
        if city not in ta:
            continue
        country = CITY_TO_COUNTRY[city]
        ctc = np.array([corpus["categories"][country]["counts"].get(c, 0) for c in CATEGORIES], dtype=float)
        ta_counts_full = ta[city]["ta_category_counts"]
        ta_vec = np.array([ta_counts_full.get(c, 0) for c in CATEGORIES], dtype=float)
        ta_other = ta_counts_full.get("Other", 0)
        out[city] = {
            "ctc_distribution": {c: float(ctc[i] / ctc.sum()) for i, c in enumerate(CATEGORIES)},
            "ta_distribution":  {c: float(ta_vec[i] / ta_vec.sum()) if ta_vec.sum() > 0 else 0.0 for i, c in enumerate(CATEGORIES)},
            "js_divergence_bits": js_divergence(ctc, ta_vec),
            "ctc_total": int(ctc.sum()),
            "ta_mappable": int(ta_vec.sum()),
            "ta_other_unmapped": int(ta_other),
        }
    return out


def social_exclusivity_test(ta: dict, sanitized_summary: dict | None = None,
                            sanitized_matches: dict | None = None) -> dict:
    """Two-proportion test on Seoul vs Rome social-exclusivity rates."""
    if (sanitized_summary and sanitized_matches
            and {"seoul", "rome"} <= set(sanitized_summary)
            and {"seoul", "rome"} <= set(sanitized_matches)):
        def _se(ds: str) -> Tuple[int, int]:
            stored = sanitized_summary[ds]["working_rescued_tier_counts_current_rank"]
            n = sum(int(v) for v in stored.values())
            return _recompute_tier_counts(sanitized_matches[ds], n)["social_exclusive"], n
        seoul, seoul_n = _se("seoul")
        rome, rome_n = _se("rome")
    else:
        seoul = ta["seoul"]["tier_counts"]["social_exclusive"]
        seoul_n = ctc_destination_denominator(ta["seoul"])
        rome = ta["rome"]["tier_counts"]["social_exclusive"]
        rome_n = ctc_destination_denominator(ta["rome"])
    test = two_prop_z_test(seoul, seoul_n, rome, rome_n)
    test["seoul_pct"] = 100 * seoul / seoul_n
    test["rome_pct"] = 100 * rome / rome_n
    test["seoul_ci95"] = tuple(100 * x for x in wilson_ci(seoul, seoul_n)[1:])
    test["rome_ci95"] = tuple(100 * x for x in wilson_ci(rome, rome_n)[1:])
    return test


def gini_and_lorenz(corpus: dict) -> Dict[str, dict]:
    """Gini coefficient + top-K concentration on videos-per-place per country."""
    out: Dict[str, dict] = {}
    for c in COUNTRIES:
        dist = corpus["multiplicity"][c]["videos_per_place"]["distribution"]
        flat = expand_distribution(dist)
        out[c] = {
            "n_unique_places": len(flat),
            "n_video_records": int(sum(flat)),
            "gini": gini(flat),
            "top_k_concentration": top_k_concentration(dist),
        }
    return out


def cross_platform_comparison(ta: dict, gmaps: dict) -> dict:
    """Side-by-side TA vs Google Maps social-exclusivity, with two-prop tests."""
    out: Dict[str, dict] = {}
    for city in CITIES:
        if city not in ta or city not in gmaps:
            continue
        ta_c = ta[city]
        gm = gmaps[city]
        ta_n = ctc_destination_denominator(ta_c)
        gm_n = ctc_destination_denominator(gm)
        out[city] = {
            "ta": {
                "social_exclusive_pct": 100 * ta_c["tier_counts"]["social_exclusive"] / ta_n,
                "n": ta_n,
                "ref_set_size": ta_c["total_ta_entries"],
            },
            "gmaps": {
                "social_exclusive_pct": 100 * gm["tier_counts"]["social_exclusive"] / gm_n,
                "n": gm_n,
                "ref_set_size": gm["total_ta_entries"],
            },
        }
    return out


def cost_tier_concentration(corpus: dict) -> dict:
    """Validation note: how many places per country with $$$? Currently the chapter
    flags Switzerland's 20.5% as 3x the others. Verify and add CI."""
    out: Dict[str, dict] = {}
    for c in COUNTRIES:
        cost = corpus["cost_tiers"][c]
        n = sum(cost["counts"].values())
        k = cost["counts"].get("$$$", 0)
        out[c] = {"k": k, "n": n, "share_pct": 100 * k / n if n else 0.0,
                  "ci95": tuple(100 * x for x in wilson_ci(k, n)[1:])}
    return out


def _manual_validation_rate(k: int, n: int) -> Dict[str, float]:
    """Return a Typst-friendly Wilson CI block in percentage units."""
    p, lo, hi = wilson_ci(k, n)
    return {
        "pct": round(100 * p, 1),
        "ci_lo": round(100 * lo, 1),
        "ci_hi": round(100 * hi, 1),
        "n": int(k),
        "denom": int(n),
    }


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def manual_geocoding_validation() -> dict:
    """Manual validation labels for strict-verified geocoding outputs.

    Labels are joined against the fixed manifest by (dataset, _id). This is
    more stable than relying on the `sampled` flag because several JSONL files
    also contain extra context labels from the same videos.
    """
    manifest_path = MANUAL_VALIDATION_DIR / "geocoding_precision_sample.json"
    labels_dir = MANUAL_VALIDATION_DIR / "geocoding_precision_labels"
    meta_dir = MANUAL_VALIDATION_DIR / "geocoding_precision_video_meta"

    if not manifest_path.exists():
        return {"datasets": {}, "pooled": {}}

    manifest = json.loads(manifest_path.read_text())
    manifest_ids = {
        (row["dataset"], row["_id"])
        for row in manifest
        if row.get("dataset") in MANUAL_VALIDATION_DATASETS
    }

    datasets: dict[str, dict] = {}
    pooled_counts: Counter = Counter()
    pooled_missed = 0
    pooled_videos: set[tuple[str, str]] = set()
    pooled_labelled = 0

    for dataset in MANUAL_VALIDATION_DATASETS:
        rows = [
            row for row in _read_jsonl(labels_dir / f"{dataset}.jsonl")
            if (row.get("dataset"), row.get("_id")) in manifest_ids
        ]
        counts = Counter(row.get("verdict") for row in rows)
        missed = sum(
            int(row.get("missing_count", 0))
            for row in _read_jsonl(meta_dir / f"{dataset}.jsonl")
        )
        videos = {
            str(row.get("video_id"))
            for row in rows
            if row.get("video_id") is not None
        }
        correct = int(counts.get("correct", 0))
        wrong = int(counts.get("wrong", 0))
        partial = int(counts.get("partial", 0))
        unsure = int(counts.get("unsure", 0))
        precision_denom = correct + wrong + partial
        recall_denom = correct + missed

        datasets[dataset] = {
            "video_n": len(videos),
            "labelled_n": len(rows),
            "correct": correct,
            "wrong": wrong,
            "partial": partial,
            "unsure": unsure,
            "missed": int(missed),
            "precision": _manual_validation_rate(correct, precision_denom),
            "recall_proxy": _manual_validation_rate(correct, recall_denom),
        }

        pooled_counts.update(counts)
        pooled_missed += missed
        pooled_videos.update((dataset, video_id) for video_id in videos)
        pooled_labelled += len(rows)

    correct = int(pooled_counts.get("correct", 0))
    wrong = int(pooled_counts.get("wrong", 0))
    partial = int(pooled_counts.get("partial", 0))
    unsure = int(pooled_counts.get("unsure", 0))
    precision_denom = correct + wrong + partial
    recall_denom = correct + pooled_missed

    return {
        "datasets": datasets,
        "pooled": {
            "video_n": len(pooled_videos),
            "labelled_n": pooled_labelled,
            "correct": correct,
            "wrong": wrong,
            "partial": partial,
            "unsure": unsure,
            "missed": int(pooled_missed),
            "precision": _manual_validation_rate(correct, precision_denom),
            "recall_proxy": _manual_validation_rate(correct, recall_denom),
        },
    }


# Datasets that carry a manual-validation sample (Korea excluded: Korean-language).
LABELLED_VALIDATION_DATASETS = ("italy", "rome", "seoul", "switzerland", "zurich")


def _corpus_weighted_precision(chapter_payload: dict) -> dict:
    """Precision weighted by each labelled dataset's strict-verified corpus size.

    Within each dataset the sample is uniform over videos (all records labelled),
    so the per-dataset precision is unbiased. Weighting those by ``verified_n``
    estimates the precision of a random strict-verified record across the five
    labelled datasets, rather than over-weighting record-dense datasets as a raw
    record pool does. Stratified normal-approximation 95% CI.
    """
    rows = []
    for ds in LABELLED_VALIDATION_DATASETS:
        mv = chapter_payload["manual_validation"]["datasets"].get(ds)
        block = chapter_payload.get(ds)
        if not mv or not block:
            continue
        n = mv["correct"] + mv["wrong"] + mv["partial"]
        if n == 0:
            continue
        rows.append((mv["correct"] / n, n, block["verified_n"]))
    total_w = sum(vn for _, _, vn in rows)
    if total_w == 0:
        return {}
    pw = sum(pr * vn for pr, _, vn in rows) / total_w
    var = sum((vn / total_w) ** 2 * (pr * (1 - pr) / n) for pr, n, vn in rows)
    se = math.sqrt(var)
    return {
        "pct": 100 * pw,
        "ci_lo": 100 * (pw - 1.96 * se),
        "ci_hi": 100 * (pw + 1.96 * se),
        "weight_denom": int(total_w),
    }


# ---------------------------------------------------------------------------
# Chapter-driven nested schema
# ---------------------------------------------------------------------------
#
# Every numeric token in evaluation_new.typ is sourced from this nested form
# via a stable dotted path (e.g. `s.korea.verified_rate.pct`). Each
# percentage-with-CI is emitted as {pct, ci_lo, ci_hi}; each count-with-share
# as {pct, n}. Bare numbers (Gini, mean, raw counts) stay scalar.

OFFICIAL_CATEGORIES = [
    "Cultural Experience", "Entertainment", "Nature", "Food",
    "Shopping", "Cafe", "Nightlife", "Accommodation",
]

# The chapter renders "Cafe" as "Café"; both spellings are used. The key in
# the schema mirrors corpus_summary's key ("Cafe") and the chapter template
# is responsible for the diacritic in display.
CATEGORY_KEYS = {
    "Cultural Experience": "cultural_experience",
    "Entertainment":       "entertainment",
    "Nature":              "nature",
    "Food":                "food",
    "Shopping":            "shopping",
    "Cafe":                "cafe",
    "Nightlife":           "nightlife",
    "Accommodation":       "accommodation",
}

# Major-city locality buckets per country (must mirror locality_geo.py output).
LOCALITY_BUCKETS = {
    "korea":       ["Seoul", "Busan", "Jeju", "Other"],
    "italy":       ["Florence", "Milan", "Rome", "Venice", "Other"],
    "switzerland": ["Interlaken", "Zurich", "Lucerne", "Geneva", "Bern", "Other"],
}


def _pct_ci(k: int, n: int) -> Dict[str, float]:
    """Return {pct, ci_lo, ci_hi} in percentage units, rounded to 1 dp."""
    p, lo, hi = wilson_ci(k, n)
    return {
        "pct":   round(100 * p, 1),
        "ci_lo": round(100 * lo, 1),
        "ci_hi": round(100 * hi, 1),
    }


def _count_share(count: int, total: int, decimals: int = 1) -> Dict[str, float]:
    """Return {pct, n}. Total can be 0 (returns pct=0)."""
    pct = round(100 * count / total, decimals) if total else 0.0
    return {"pct": pct, "n": int(count)}


def _recompute_tier_counts(rows: list[dict], ctt_n: int,
                           cutoff: int = MAINSTREAM_RANK_THRESHOLD) -> Dict[str, int]:
    """Tier counts from reviewed match rows: mainstream = rank <= cutoff,
    niche = matched deeper, social-exclusive = unmatched (ctt_n - matched)."""
    ranks = [r for row in rows for r in [_safe_rank(row)] if r is not None]
    mainstream = len([r for r in ranks if r <= cutoff])
    return {
        "mainstream": mainstream,
        "niche": len(ranks) - mainstream,
        "social_exclusive": ctt_n - len(ranks),
    }


def _safe_rank(row: dict) -> int | None:
    rank = row.get("ta_rank") or row.get("ranking") or row.get("original_ta_rank")
    if rank is None:
        return None
    try:
        return int(rank)
    except (TypeError, ValueError):
        return None


# Categories the TA *attractions* reference does not list, so CTT records in
# them cannot match by construction. Excluded from the like-with-like
# distinctiveness sensitivity check.
NON_ATTRACTION_CATEGORY_KEYS = ("food", "cafe", "accommodation")


def _comparable_social_exclusive(categories_8cat: dict, rows: list[dict]) -> dict:
    """Social-exclusive share restricted to attraction-comparable categories.

    The TA attractions reference lists no food, cafe, or accommodation entries,
    so CTT records in those categories are social-exclusive by construction.
    Restricting both numerator and denominator to the remaining categories
    gives a like-with-like distinctiveness figure. Computed on the
    category-labelled subset (destinations whose category is outside the
    canonical eight cannot be category-restricted and are omitted), using the
    same exact-match category logic as the corpus counts."""
    comparable_keys = [
        CATEGORY_KEYS[name] for name in OFFICIAL_CATEGORIES
        if CATEGORY_KEYS[name] not in NON_ATTRACTION_CATEGORY_KEYS
    ]
    comparable_set = set(comparable_keys)
    total = sum(categories_8cat[k]["n"] for k in comparable_keys)
    matched_ids = {
        row.get("ctt_id")
        for row in rows
        if _safe_rank(row) is not None
        and CATEGORY_KEYS.get(row.get("ctt_category")) in comparable_set
    }
    matched = len(matched_ids)
    se = total - matched
    return {
        "pct": round(100 * se / total, 1) if total else 0.0,
        "n": se,
        "denom": total,
        "matched_n": matched,
        "excluded_categories": list(NON_ATTRACTION_CATEGORY_KEYS),
    }


def _rank_coverage(rows: list[dict], ta_ref_n: int) -> dict:
    unique_ranks = {rank for row in rows for rank in [_safe_rank(row)] if rank is not None}
    cutoff = MAINSTREAM_RANK_THRESHOLD
    beyond_out_of = max(0, ta_ref_n - cutoff)
    top60_n = len([rank for rank in unique_ranks if rank <= cutoff])
    beyond60_n = len([rank for rank in unique_ranks if rank > cutoff])
    all_n = len(unique_ranks)
    return {
        "ta_top60_covered": {
            "n": top60_n,
            "out_of": cutoff,
            "pct": round(100 * top60_n / cutoff, 1),
        },
        "ta_beyond60_covered": {
            "n": beyond60_n,
            "out_of": beyond_out_of,
            "pct": round(100 * beyond60_n / beyond_out_of, 1) if beyond_out_of else 0.0,
        },
        "ta_all_covered": {
            "n": all_n,
            "out_of": ta_ref_n,
            "pct": round(100 * all_n / ta_ref_n, 1) if ta_ref_n else 0.0,
        },
    }


def _sanitized_tier_block(dataset: str, base: dict, summary: dict,
                          matches: dict, with_ci: bool,
                          provenance: dict | None = None) -> dict:
    reviewed = summary[dataset]
    stored_counts = {
        key: int(value)
        for key, value in reviewed["working_rescued_tier_counts_current_rank"].items()
    }
    # The legacy summary is now used only to recover the CTT destination
    # denominator (the sum of its stored tier counts). Tiers are recomputed
    # from the final reviewed match rows; provenance comes from the agent
    # cleaning summary, not the legacy rescued-rematch summary.
    ctt_n = sum(stored_counts.values())
    counts = _recompute_tier_counts(matches.get(dataset, []), ctt_n)
    ta_ref_n = int(base.get("ta_ref_n", 0))
    pct_fn = _pct_ci if with_ci else _count_share
    tier_block = {
        **base,
        "ctt_n": ctt_n,
        "ctt_destination_n": ctt_n,
        "ctt_destinations_n": ctt_n,
        "mainstream": pct_fn(counts["mainstream"], ctt_n),
        "niche": pct_fn(counts["niche"], ctt_n),
        "social_exclusive": pct_fn(counts["social_exclusive"], ctt_n),
        **_rank_coverage(matches.get(dataset, []), ta_ref_n),
        "match_sanitization": (provenance or {}).get(dataset, {}),
    }
    return tier_block


def _rank_vs_mentions(matches: dict) -> dict:
    out: Dict[str, dict] = {}
    for dataset, rows in matches.items():
        xs: list[float] = []
        ys: list[float] = []
        for row in rows:
            rank = _safe_rank(row)
            mentions = row.get("ctt_mention_count")
            if rank is None or mentions is None:
                continue
            xs.append(float(rank))
            ys.append(float(mentions))
        if len(xs) < 2:
            r = 0.0
        else:
            r = float(np.corrcoef(np.array(xs), np.array(ys))[0, 1])
        # Spearman rank correlation: the rank axis is ordinal and the mention
        # counts are skewed (log y-axis), so a monotonic measure is the
        # defensible statistic. Pearson kept for audit only; the figure and
        # caption report Spearman.
        if len(xs) < 3:
            rho, rho_p = 0.0, 1.0
        else:
            sp = stats.spearmanr(np.array(xs), np.array(ys))
            rho, rho_p = float(sp.statistic), float(sp.pvalue)
        out[dataset] = {
            "matched_n": len(xs),
            "pearson_r": round(r, 2),
            "pearson_r_3dp": round(r, 3),
            "spearman_r": round(rho, 2),
            "spearman_r_3dp": round(rho, 3),
            "spearman_p": round(rho_p, 4),
        }
    return out


def _tier_sensitivity(summary: dict, matches: dict) -> dict:
    """Mainstream share at one/two/three TA result pages (30 entries per page).

    Under the matched-anywhere tier scheme the social-exclusive share is
    cutoff-independent; only the mainstream/niche split moves with the cutoff.
    """
    out: Dict[str, dict] = {}
    max_shift = 0.0
    base_label = TIER_SENSITIVITY_LABELS[MAINSTREAM_RANK_THRESHOLD]
    for dataset, rows in matches.items():
        if dataset not in summary:
            continue
        stored = summary[dataset]["working_rescued_tier_counts_current_rank"]
        ctt_n = sum(int(v) for v in stored.values())
        block: Dict[str, dict] = {}
        for cutoff in TIER_SENSITIVITY_CUTOFFS:
            counts = _recompute_tier_counts(rows, ctt_n, cutoff=cutoff)
            block[TIER_SENSITIVITY_LABELS[cutoff]] = {
                "cutoff": cutoff,
                "mainstream": _count_share(counts["mainstream"], ctt_n),
                "niche": _count_share(counts["niche"], ctt_n),
            }
        base_pct = block[base_label]["mainstream"]["pct"]
        for label, vals in block.items():
            max_shift = max(max_shift, abs(vals["mainstream"]["pct"] - base_pct))
        out[dataset] = block
    out["max_mainstream_shift_pp"] = round(max_shift, 1)
    return out


def _build_match_provenance(cleaning: dict, verdict_doc: dict) -> dict:
    """Per-dataset match-cleaning provenance from the agent cleaning summary.

    Replaces the legacy rescued-rematch provenance. Final verdict counts and
    rematch counts are derived per dataset from the reviewed verdict rows.
    """
    per_ds_verdicts: Dict[str, Counter] = {}
    per_ds_rematch: Counter = Counter()
    for row in verdict_doc.get("matches", []):
        ds = row.get("dataset", "")
        per_ds_verdicts.setdefault(ds, Counter())[row.get("agent_verdict")] += 1
        if row.get("better_ta_rematch"):
            per_ds_rematch[ds] += 1

    artifacts = {
        "verdict_file": cleaning.get("verdict_file"),
        "primary_file": cleaning.get("lenient_file"),
        "unsure_excluded_file": cleaning.get("strict_file"),
    }
    out: Dict[str, dict] = {}
    for ds in cleaning.get("dataset_source_rows", {}):
        out[ds] = {
            "source": "agent_full_review",
            "review_population": "unique (dataset, ctt_name, ta_name) accepted matches",
            "source_rows": int(cleaning["dataset_source_rows"][ds]),
            "primary_retained_rows": int(cleaning["dataset_lenient_rows"][ds]),
            "unsure_excluded_retained_rows": int(cleaning["dataset_strict_rows"][ds]),
            "rows_dropped_primary": int(cleaning["dataset_rows_dropped_lenient"][ds]),
            "rows_dropped_unsure_excluded": int(cleaning["dataset_rows_dropped_strict"][ds]),
            "final_unique_verdict_counts": dict(per_ds_verdicts.get(ds, Counter())),
            "better_ta_rematch_n": int(per_ds_rematch.get(ds, 0)),
            "source_artifacts": artifacts,
        }
    return out


def _match_cleaning_sensitivity(summary: dict, primary: dict,
                                unsure_excluded: dict) -> dict:
    """Primary (drops agent-wrong) vs unsure-excluded tier shares per dataset.

    A robustness check separate from the rank-cutoff sensitivity. The primary
    policy stays canonical; this only bounds how far the headline shares move
    when the 16 unsure matches are also dropped.
    """
    def top60_cov(rows: list[dict]) -> dict:
        ranks = {r for row in rows for r in [_safe_rank(row)] if r is not None}
        n = len([r for r in ranks if r <= MAINSTREAM_RANK_THRESHOLD])
        return {"n": n, "out_of": MAINSTREAM_RANK_THRESHOLD,
                "pct": round(100 * n / MAINSTREAM_RANK_THRESHOLD, 1)}

    out: Dict[str, dict] = {}
    max_shift = 0.0
    for ds in summary:
        if ds not in primary:
            continue
        stored = summary[ds]["working_rescued_tier_counts_current_rank"]
        ctt_n = sum(int(v) for v in stored.values())
        p = _recompute_tier_counts(primary.get(ds, []), ctt_n)
        u = _recompute_tier_counts(unsure_excluded.get(ds, []), ctt_n)
        block = {
            "ctt_n": ctt_n,
            "primary": {
                "mainstream": _count_share(p["mainstream"], ctt_n),
                "niche": _count_share(p["niche"], ctt_n),
                "social_exclusive": _count_share(p["social_exclusive"], ctt_n),
                "ta_top60_covered": top60_cov(primary.get(ds, [])),
            },
            "unsure_excluded": {
                "mainstream": _count_share(u["mainstream"], ctt_n),
                "niche": _count_share(u["niche"], ctt_n),
                "social_exclusive": _count_share(u["social_exclusive"], ctt_n),
                "ta_top60_covered": top60_cov(unsure_excluded.get(ds, [])),
            },
        }
        block["social_exclusive_pp_change"] = round(
            block["unsure_excluded"]["social_exclusive"]["pct"]
            - block["primary"]["social_exclusive"]["pct"], 1)
        for tier in ("mainstream", "niche", "social_exclusive"):
            max_shift = max(max_shift, abs(
                block["unsure_excluded"][tier]["pct"]
                - block["primary"][tier]["pct"]))
        out[ds] = block
    out["max_abs_shift_pp"] = round(max_shift, 1)
    return out


def _apply_sanitized_ta_ctt(chapter_payload: dict, sanitized_summary: dict,
                            sanitized_matches: dict) -> None:
    if not sanitized_summary or not sanitized_matches:
        return

    # Final provenance + cleaning sensitivity are derived from the agent
    # cleaning summary, the reviewed verdict rows, and the unsure-excluded
    # match set. Fail loudly during the final thesis run if they are missing.
    cleaning = json.load(AGENT_TA_CLEANING_SUMMARY_PATH.open())
    verdict_doc = json.load(AGENT_TA_VERDICTS_PATH.open())
    unsure_excluded_matches = json.load(AGENT_TA_STRICT_MATCHES_PATH.open())
    provenance = _build_match_provenance(cleaning, verdict_doc)

    for city in CITIES:
        if city in sanitized_summary and city in chapter_payload and "ta_tiers" in chapter_payload[city]:
            chapter_payload[city]["ta_tiers"] = _sanitized_tier_block(
                city,
                chapter_payload[city]["ta_tiers"],
                sanitized_summary,
                sanitized_matches,
                with_ci=False,
                provenance=provenance,
            )
            chapter_payload[city]["ta_tiers"]["comparable_social_exclusive"] = (
                _comparable_social_exclusive(
                    chapter_payload[city]["categories_8cat"],
                    sanitized_matches[city],
                )
            )
            cross_platform_city = chapter_payload.get("cross_platform", {}).get(city)
            if cross_platform_city is not None:
                tiers = chapter_payload[city]["ta_tiers"]
                cross_platform_city["ta_social_exclusive_pct"] = tiers["social_exclusive"]["pct"]
                cross_platform_city["ta_social_exclusive_n"] = tiers["social_exclusive"]["n"]
                cross_platform_city["ta_n"] = tiers["ctt_n"]
                cross_platform_city["ta_destination_n"] = tiers["ctt_n"]
                cross_platform_city["ta_destinations_n"] = tiers["ctt_n"]
                cross_platform_city["ta_ref_n"] = tiers["ta_ref_n"]

    country_direct = chapter_payload.get("country_direct", {})
    for country in ("korea", "italy", "switzerland"):
        if country in sanitized_summary and country in country_direct:
            country_direct[country] = _sanitized_tier_block(
                country,
                country_direct[country],
                sanitized_summary,
                sanitized_matches,
                # Match the city tier table: report pct % (n), not a binomial
                # CI. The corpus is enumerated, not sampled, so a Wilson
                # interval would imply sampling uncertainty that does not apply;
                # the rank-cutoff sensitivity carries the uncertainty argument.
                with_ci=False,
                provenance=provenance,
            )
            country_direct[country]["comparable_social_exclusive"] = (
                _comparable_social_exclusive(
                    chapter_payload[country]["categories_8cat"],
                    sanitized_matches[country],
                )
            )
    chapter_payload["country_union"] = country_direct
    chapter_payload["rank_vs_mentions"] = _rank_vs_mentions(sanitized_matches)
    chapter_payload["tier_sensitivity"] = _tier_sensitivity(sanitized_summary, sanitized_matches)
    chapter_payload["match_cleaning_sensitivity"] = _match_cleaning_sensitivity(
        sanitized_summary, sanitized_matches, unsure_excluded_matches)


def _build_dataset_block(country: str, corpus: dict, funnel: dict,
                         gini_out: dict, cost: dict,
                         ta_city: dict | None,
                         gm_city: dict | None,
                         kakao_uplift: dict | None) -> dict:
    """Per-dataset block. Some keys (ta_tiers, gm_social_exclusive, ta_categories,
    geocoder_breakdown) are only populated for the datasets where they apply."""
    stages = funnel[country]["stages"]
    rates = funnel[country]["rates"]

    relevant_n = stages["relevant_place_docs"]
    raw_n = stages["raw_place_docs"]
    verified_n = stages["verified_places"]
    unique_n = stages["unique_verified_places"]
    analyzed_n = stages["analyzed_by_gemini"]
    video_outcomes = corpus["video_outcomes"][country]
    outcome_keys = (
        "no_output",
        "irrelevant_or_outside",
        "relevant_no_verified",
        "strict_verified",
    )
    if video_outcomes["analyzed_videos"] != analyzed_n:
        raise ValueError(
            f"{country}: video-outcome denominator "
            f"{video_outcomes['analyzed_videos']} != analysed count {analyzed_n}"
        )
    if sum(video_outcomes[key] for key in outcome_keys) != analyzed_n:
        raise ValueError(f"{country}: video outcomes do not sum to {analyzed_n}")

    block: dict = {
        "raw_n":         raw_n,
        "relevant_n":    relevant_n,
        "verified_n":    verified_n,
        "unique_places": unique_n,
        "records":       verified_n,       # synonym used by Lorenz/Gini section
        "analyzed_n":    analyzed_n,
        "relevance_rate":     _pct_ci(relevant_n, raw_n),
        "verified_rate":      _pct_ci(verified_n, relevant_n),
        "unique_per_relevant": _pct_ci(unique_n, relevant_n),
        "video_outcomes": {
            "analyzed_n": analyzed_n,
            **{
                key: _count_share(video_outcomes[key], analyzed_n)
                for key in outcome_keys
            },
        },
    }

    # Category mix (8 official categories), using the *all*-category denominator
    # at country scope (matches the country table at corpus_summary.json/`pcts`)
    # and the 8-cat denominator at city scope (matches the city-scope prose).
    cats_counts = corpus["categories"][country]["counts"]
    total_all = sum(cats_counts.values())
    total_8 = sum(cats_counts.get(c, 0) for c in OFFICIAL_CATEGORIES)
    block["category_total_all"] = total_all
    block["category_total_8cat"] = total_8
    block["categories"] = {
        CATEGORY_KEYS[c]: _count_share(cats_counts.get(c, 0), total_all)
        for c in OFFICIAL_CATEGORIES
    }
    # 8-cat re-normalised view (used by the city-scope category-comparison prose
    # so that food/cafe/etc. shares add to 100 % after the chapter dropped the
    # tail categories).
    block["categories_8cat"] = {
        CATEGORY_KEYS[c]: _count_share(cats_counts.get(c, 0), total_8)
        for c in OFFICIAL_CATEGORIES
    }

    # Cost-tier premium share with CI.
    cost_info = cost[country]
    block["cost_premium"] = {
        "pct":   round(cost_info["share_pct"], 1),
        "ci_lo": round(cost_info["ci95"][0], 1),
        "ci_hi": round(cost_info["ci95"][1], 1),
        "n":     cost_info["k"],
        "denom": cost_info["n"],
    }

    # Gini + top-K concentration.
    g = gini_out[country]
    block["gini"] = round(g["gini"], 3)
    tk = g["top_k_concentration"]
    block["top10_share"] = round(100 * tk[10], 1)
    block["top20_share"] = round(100 * tk[20], 1)
    block["top50_share"] = round(100 * tk[50], 1)

    # Multiplicity stats (per-video and per-place).
    mult = corpus["multiplicity"][country]
    ppv_stats = mult["places_per_video"]["stats"]
    vpp_stats = mult["videos_per_place"]["stats"]
    block["places_per_video_mean"] = round(ppv_stats["mean"], 2)
    block["places_per_video_median"] = ppv_stats["median"]
    block["places_per_video_max"] = ppv_stats["max"]
    block["videos_per_place_mean"] = round(vpp_stats["mean"], 2)
    block["videos_per_place_max"] = vpp_stats["max"]

    # videos_per_place histogram → bucket shares used by the prose
    # (modal-1 share, "10 or more videos" tail share, etc.).
    vpp_dist_raw = mult["videos_per_place"]["distribution"]
    # corpus_summary writes this as either a dict {"1": n, ...} or a list of
    # [k, v] pairs; normalise.
    if isinstance(vpp_dist_raw, dict):
        vpp_dist = {int(k): int(v) for k, v in vpp_dist_raw.items()}
    else:
        vpp_dist = {int(k): int(v) for k, v in vpp_dist_raw}
    total_unique = sum(vpp_dist.values())
    mode_1_n = vpp_dist.get(1, 0)
    tail_n = sum(v for k, v in vpp_dist.items() if k >= 10)
    block["videos_per_place_mode_1"] = _count_share(mode_1_n, total_unique)
    block["videos_per_place_10plus"] = _count_share(tail_n, total_unique)

    # TripAdvisor city-scope tier classification (city datasets only).
    if ta_city is not None:
        ctt_n = ctc_destination_denominator(ta_city)
        tier_counts = ta_city["tier_counts"]
        ta_ref_n_city = ta_city["total_ta_entries"]
        city_ranks = set(ta_city.get("rankings_of_matched", []))
        city_top60_n   = len([r for r in city_ranks if r <= MAINSTREAM_RANK_THRESHOLD])
        city_beyond60_n = len([r for r in city_ranks if r > MAINSTREAM_RANK_THRESHOLD])
        city_all_n     = len(city_ranks)
        block["ta_tiers"] = {
            "ctt_n":                  ctt_n,
            "ctt_destination_n":      ctt_n,
            "ctt_destinations_n":     ctt_n,
            "ctt_denominator_unit":   ta_city.get("unit", "destination"),
            "ta_ref_n":               ta_ref_n_city,
            "mainstream":       _count_share(tier_counts["mainstream"], ctt_n),
            "niche":            _count_share(tier_counts["niche"], ctt_n),
            "social_exclusive": _count_share(tier_counts["social_exclusive"], ctt_n),
            # TA perspective
            "ta_top60_covered":   {"n": city_top60_n,   "out_of": MAINSTREAM_RANK_THRESHOLD, "pct": round(100 * city_top60_n / MAINSTREAM_RANK_THRESHOLD, 1)},
            "ta_beyond60_covered": {"n": city_beyond60_n, "out_of": max(0, ta_ref_n_city - MAINSTREAM_RANK_THRESHOLD), "pct": round(100 * city_beyond60_n / (ta_ref_n_city - MAINSTREAM_RANK_THRESHOLD), 1) if ta_ref_n_city > MAINSTREAM_RANK_THRESHOLD else 0.0},
            "ta_all_covered":    {"n": city_all_n,     "out_of": ta_ref_n_city,  "pct": round(100 * city_all_n / ta_ref_n_city, 1) if ta_ref_n_city else 0},
        }
        # TA reference category distribution (renormalised after dropping
        # the 'Other' bucket — same approach the chapter uses).
        ta_cats = dict(ta_city.get("ta_category_counts", {}))
        ta_other_n = int(ta_cats.pop("Other", 0))
        ta_cats_total = sum(ta_cats.values())
        ta_total_with_other = ta_cats_total + ta_other_n
        block["ta_categories"] = {
            "denom":      ta_cats_total,
            "other_n":    ta_other_n,
            "other_pct":  round(100 * ta_other_n / ta_total_with_other, 1)
                          if ta_total_with_other else 0.0,
            "categories": {
                CATEGORY_KEYS[c]: _count_share(int(ta_cats.get(c, 0)), ta_cats_total)
                for c in OFFICIAL_CATEGORIES
            },
        }

    # Google Maps city-scope social-exclusive (city datasets only).
    if gm_city is not None:
        ctt_n = ctc_destination_denominator(gm_city)
        block["gm_social_exclusive"] = {
            "pct":                  round(100 * gm_city["tier_counts"]["social_exclusive"] / ctt_n, 1),
            "n":                    int(gm_city["tier_counts"]["social_exclusive"]),
            "ref_n":                gm_city["total_ta_entries"],
            "ctt_n":                ctt_n,
            "ctt_destination_n":    ctt_n,
            "ctt_destinations_n":   ctt_n,
            "ctt_denominator_unit": gm_city.get("unit", "destination"),
        }

    # Korea-only: Kakao vs Google geocoder breakdown.
    if kakao_uplift is not None:
        block["geocoder_breakdown"] = {
            "kakao_n":     int(kakao_uplift["kakao"]),
            "kakao_pct":   round(kakao_uplift["kakao_pct"], 1),
            "google_n":    int(kakao_uplift["google"]),
            "google_pct":  round(100 - kakao_uplift["kakao_pct"], 1),
            "total":       int(kakao_uplift["total_verified"]),
        }

    return block


def _build_rank_vs_mentions_country(ta_country: dict) -> dict:
    """Pearson r between TA national rank and CTT mention count for matched destinations.

    Uses the same pipeline as the figure: country-scope matching, all matched
    pairs regardless of rank. Imports compare.py from the tripadvisor_comparison
    project.
    """
    import sys as _sys
    _cmp_path = str(Path("/home/johannes/projects/thesis/travel-buddy-clean/tripadvisor_comparison"))
    if _cmp_path not in _sys.path:
        _sys.path.insert(0, _cmp_path)
    try:
        from compare import load_clip_to_trip, load_reference, match_places_ta
    except ImportError:
        return {}

    ENV      = Path("/home/johannes/projects/thesis/travel-buddy-clean/config.env")
    DATA_DIR_CMP = Path("/home/johannes/projects/thesis/travel-buddy-clean/tripadvisor_comparison/data")
    out: Dict[str, dict] = {}
    for country in ("korea", "italy", "switzerland"):
        try:
            ctc     = load_clip_to_trip(ENV, country, scope="country")
            ta_ref  = load_reference(DATA_DIR_CMP / f"ta_country_{country}.json", scope="country")
            matched = match_places_ta(ctc, ta_ref)
            pairs   = [
                (p["ta_ranking"], p.get("mention_count", 1))
                for p in matched
                if p.get("ta_ranking") is not None
            ]
            xs = np.array([x for x, _ in pairs], dtype=float)
            ys = np.array([y for _, y in pairs], dtype=float)
            if len(pairs) < 2:
                r = 0.0
            else:
                r = float(np.corrcoef(xs, ys)[0, 1])
            if len(pairs) < 3:
                rho, rho_p = 0.0, 1.0
            else:
                sp = stats.spearmanr(xs, ys)
                rho, rho_p = float(sp.statistic), float(sp.pvalue)
            out[country] = {
                "matched_n":    len(pairs),
                "pearson_r":    round(r, 2),
                "pearson_r_3dp": round(r, 3),
                "spearman_r":    round(rho, 2),
                "spearman_r_3dp": round(rho, 3),
                "spearman_p":    round(rho_p, 4),
            }
        except Exception as exc:
            print(f"  [warn] rank_vs_mentions_country {country}: {exc}")
    return out


def _build_country_direct(ta_country: dict, locality: dict) -> dict:
    """Country-direct TA reference tier shares, TA-perspective coverage, and locality breakdown."""
    out: Dict[str, dict] = {}
    LABEL_TO_KEY = {"Korea": "korea", "Italy": "italy", "Switzerland": "switzerland"}
    for label, country_key in LABEL_TO_KEY.items():
        sub = ta_country.get(country_key, {})
        ctt_n = ctc_destination_denominator(sub)
        ta_ref_n = sub.get("total_ta_entries") or 0
        tier_counts = sub.get("tier_counts", {})

        # TA-perspective: how much of TA's ranked list does CTT cover?
        ranks = sub.get("rankings_of_matched", [])
        unique_ranks = set(ranks)
        top60_n    = len([r for r in unique_ranks if r <= MAINSTREAM_RANK_THRESHOLD])
        beyond60_n = len([r for r in unique_ranks if r > MAINSTREAM_RANK_THRESHOLD])
        all_n      = len(unique_ranks)

        country_block = {
            "ctt_n":                ctt_n,
            "ctt_destination_n":    ctt_n,
            "ctt_destinations_n":   ctt_n,
            "ctt_denominator_unit": sub.get("unit", "destination"),
            "ta_ref_n":             ta_ref_n,
            # CTT perspective (pct % (n), consistent with the city tier table;
            # the sanitized override in _apply_sanitized_ta_ctt also uses
            # _count_share, so this matches the final emitted format).
            "mainstream":       _count_share(int(tier_counts.get("mainstream", 0)), ctt_n),
            "niche":            _count_share(int(tier_counts.get("niche", 0)), ctt_n),
            "social_exclusive": _count_share(int(tier_counts.get("social_exclusive", 0)), ctt_n),
            # TA perspective
            "ta_top60_covered":    {"n": top60_n,    "out_of": MAINSTREAM_RANK_THRESHOLD, "pct": round(100 * top60_n / MAINSTREAM_RANK_THRESHOLD, 1)},
            "ta_beyond60_covered": {"n": beyond60_n, "out_of": max(0, ta_ref_n - MAINSTREAM_RANK_THRESHOLD), "pct": round(100 * beyond60_n / (ta_ref_n - MAINSTREAM_RANK_THRESHOLD), 1) if ta_ref_n > MAINSTREAM_RANK_THRESHOLD else 0.0},
            "ta_all_covered":      {"n": all_n,      "out_of": ta_ref_n,  "pct": round(100 * all_n / ta_ref_n, 1) if ta_ref_n else 0},
        }
        # Locality breakdown
        loc_info = locality["countries"].get(label, {})
        loc_total = loc_info.get("n", ctt_n)
        country_block["locality_total"] = loc_total
        country_block["locality"] = {}
        for name in LOCALITY_BUCKETS.get(country_key, []):
            n = int(loc_info.get("counts", {}).get(name, 0))
            country_block["locality"][name.lower()] = _count_share(n, loc_total)
        out[country_key] = country_block
    return out


# Keep old name as alias so any other callers don't break.
_build_country_union = _build_country_direct


def _build_italy_ref_cities() -> dict:
    """City representation inside the national Italy TA reference.

    Parses the trailing "<postal> <City> Italy" of each reference address and
    counts entries per city, overall and within the mainstream top-60 cutoff.
    Backs the Rome-as-city-counterpart rationale in the dataset-selection
    section. Regions (Sicily, Sardinia) are excluded from the runner-up city.
    """
    if not TA_COUNTRY_ITALY_REF_PATH.exists():
        return {}
    with TA_COUNTRY_ITALY_REF_PATH.open() as fh:
        places = json.load(fh).get("places", [])

    def city_of(p: dict) -> str | None:
        m = re.search(r"(?:\d{5}\s+)?([A-Za-zÀ-ÿ'\. ]+?)\s+Italy\s*$",
                      p.get("address") or "")
        return m.group(1).strip() if m else None

    REGIONS = {"Sicily", "Sardinia"}

    def block(subset: list[dict], out_of: int) -> dict:
        counts = Counter(c for c in (city_of(p) for p in subset) if c)
        rome = counts.get("Rome", 0) + counts.get("Roma", 0)
        cities_only = {k: v for k, v in counts.items()
                       if k not in REGIONS | {"Rome", "Roma"}}
        runner_name, runner_n = max(cities_only.items(), key=lambda kv: kv[1],
                                    default=("", 0))
        return {
            "rome_n": rome,
            "out_of": out_of,
            "pct": round(100 * rome / out_of, 1) if out_of else 0.0,
            "runner_up_city": runner_name,
            "runner_up_n": runner_n,
        }

    top60 = [p for p in places
             if (p.get("ta_rank") or 10**9) <= MAINSTREAM_RANK_THRESHOLD]
    return {
        "top60": block(top60, MAINSTREAM_RANK_THRESHOLD),
        "all": block(places, len(places)),
    }


def _build_cross_platform(ta: dict, gmaps: dict) -> dict:
    """City-scope TA + GM social-exclusive comparison."""
    out: Dict[str, dict] = {}
    for city in CITIES:
        if city not in ta or city not in gmaps:
            continue
        ta_c = ta[city]
        gm_c = gmaps[city]
        ta_n = ctc_destination_denominator(ta_c)
        gm_n = ctc_destination_denominator(gm_c)
        out[city] = {
            "ta_social_exclusive_pct": round(100 * ta_c["tier_counts"]["social_exclusive"] / ta_n, 1),
            "ta_ref_n":                ta_c["total_ta_entries"],
            "ta_n":                    ta_n,
            "ta_destination_n":        ta_n,
            "ta_destinations_n":       ta_n,
            "ta_denominator_unit":     ta_c.get("unit", "destination"),
            "ta_social_exclusive_n":   int(ta_c["tier_counts"]["social_exclusive"]),
            "gm_social_exclusive_pct": round(100 * gm_c["tier_counts"]["social_exclusive"] / gm_n, 1),
            "gm_ref_n":                gm_c["total_ta_entries"],
            "gm_n":                    gm_n,
            "gm_destination_n":        gm_n,
            "gm_destinations_n":       gm_n,
            "gm_denominator_unit":     gm_c.get("unit", "destination"),
            "gm_social_exclusive_n":   int(gm_c["tier_counts"]["social_exclusive"]),
        }
    return out


def _build_chi_square_block(chi: dict) -> dict:
    """Compact chi-square block for the chapter prose."""
    return {
        "chi2":      round(chi["chi2"], 1),
        "df":        chi["df"],
        "p_value":   chi["p_value"],
        "cramers_v": round(chi["cramers_v"], 3),
        "n":         chi["n"],
    }


def build_chapter_schema(corpus: dict, ta: dict, gmaps: dict,
                         funnel: dict, chi: dict, gini_out: dict,
                         cost: dict, xp: dict) -> dict:
    """Compose the nested per-dataset + cross-cutting payload."""
    # Optional inputs from disk.
    kakao_uplift = corpus.get("kakao_uplift")

    # Country-union reference (separate JSON).
    ta_country_path = DATA_DIR / "ta_country" / "summary.json"
    if ta_country_path.exists():
        with ta_country_path.open() as fh:
            ta_country = json.load(fh)
    else:
        ta_country = {}

    # Locality (planning sibling file).
    locality_path = Path(__file__).parent / "locality_geo.json"
    if locality_path.exists():
        with locality_path.open() as fh:
            locality = json.load(fh)
    else:
        locality = {"countries": {}}

    # Per-dataset blocks.
    blocks: Dict[str, dict] = {}
    for country in COUNTRIES:
        ta_city = ta.get(country) if country in CITIES else None
        gm_city = gmaps.get(country) if country in CITIES else None
        kk = kakao_uplift if country == "korea" else None
        blocks[country] = _build_dataset_block(
            country=country, corpus=corpus, funnel=funnel,
            gini_out=gini_out, cost=cost,
            ta_city=ta_city, gm_city=gm_city, kakao_uplift=kk,
        )

    country_direct = _build_country_direct(ta_country, locality)

    # Country-scope rank-vs-mentions Pearson r (matches the figure in the chapter).
    rank_vs_mentions_country = _build_rank_vs_mentions_country(ta_country)

    chapter_payload = {
        **blocks,
        "chi_square":               _build_chi_square_block(chi),
        "country_direct":           country_direct,
        "country_union":            country_direct,   # backwards-compat alias
        "italy_ref_cities":         _build_italy_ref_cities(),
        "cross_platform":           _build_cross_platform(ta, gmaps),
        "manual_validation":        manual_geocoding_validation(),
        "match_audit":              match_audit(),
        "rank_vs_mentions_country": rank_vs_mentions_country,
    }
    sanitized_summary, sanitized_matches = load_sanitized_ta_ctt()
    _apply_sanitized_ta_ctt(chapter_payload, sanitized_summary, sanitized_matches)
    cw = _corpus_weighted_precision(chapter_payload)
    if cw:
        chapter_payload["manual_validation"]["pooled"]["corpus_weighted"] = cw
    return chapter_payload


# ---------------------------------------------------------------------------
# Pretty print
# ---------------------------------------------------------------------------

def main():
    corpus, ta, gmaps = load_all()
    sanitized_summary, sanitized_matches = load_sanitized_ta_ctt()

    print("=" * 70)
    print("TIER 1 — FUNNEL-DERIVED YIELD AND ACCURACY (with Wilson 95% CIs)")
    print("=" * 70)
    funnel = funnel_rates(corpus)
    for c in COUNTRIES:
        print(f"\n[{COUNTRY_LABEL[c]}]")
        s = funnel[c]["stages"]
        print(f"  Stages: dl_total={s['downloaded_total']}, "
              f"dl_succ={s['downloaded_success']}, "
              f"analyzed={s['analyzed_by_gemini']}, "
              f"raw={s['raw_place_docs']}, "
              f"relevant={s['relevant_place_docs']}, "
              f"verified={s['verified_places']}, "
              f"unique_verified={s['unique_verified_places']}")
        for stage_name, val in funnel[c]["rates"].items():
            if val is None:
                print(f"  {stage_name:<26}    n/a   (no pipeline_jobs records)")
            else:
                p, lo, hi = val
                print(f"  {stage_name:<26} {100*p:6.1f}%   (95% CI: {100*lo:5.1f}-{100*hi:5.1f}%)")

    print("\n" + "=" * 70)
    print("TIER 1 — MANUAL GEOCODING VALIDATION")
    print("=" * 70)
    manual = manual_geocoding_validation()
    for dataset, info in manual["datasets"].items():
        precision = info["precision"]
        recall = info["recall_proxy"]
        print(f"\n[{dataset.title()}]")
        print(f"  Videos / labelled records: {info['video_n']} / {info['labelled_n']}")
        print(f"  Correct / wrong / partial / unsure: "
              f"{info['correct']} / {info['wrong']} / {info['partial']} / {info['unsure']}")
        print(f"  Precision: {precision['pct']:.1f}% "
              f"({precision['n']}/{precision['denom']}; "
              f"95% CI: {precision['ci_lo']:.1f}-{precision['ci_hi']:.1f}%)")
        print(f"  Recall proxy: {recall['pct']:.1f}% "
              f"({recall['n']}/{recall['denom']}; "
              f"95% CI: {recall['ci_lo']:.1f}-{recall['ci_hi']:.1f}%)")
    pooled = manual["pooled"]
    precision = pooled["precision"]
    recall = pooled["recall_proxy"]
    print(f"\n[Pooled] videos={pooled['video_n']}, labelled={pooled['labelled_n']}")
    print(f"  Precision: {precision['pct']:.1f}% "
          f"({precision['n']}/{precision['denom']}; "
          f"95% CI: {precision['ci_lo']:.1f}-{precision['ci_hi']:.1f}%)")
    print(f"  Recall proxy: {recall['pct']:.1f}% "
          f"({recall['n']}/{recall['denom']}; "
          f"95% CI: {recall['ci_lo']:.1f}-{recall['ci_hi']:.1f}%)")

    print("\n" + "=" * 70)
    print("TIER 1 — DISTINCT TRIPADVISOR TOP-60 ENTRIES")
    print("=" * 70)
    distinct = tier1_distinct_ta_top60(ta, sanitized_matches)
    for city, info in distinct.items():
        print(f"\n[{city.title()}]")
        print(f"  Mainstream destinations: {info['mainstream_destinations']}")
        print(f"  Distinct TA top-60 entries: {info['distinct_top60_entries']}")
        print(f"  Avg destinations per distinct top-60 entry: {info['avg_destinations_per_entry']:.1f}")
        if info["concentration_table"]:
            top_clusters = sorted(info["concentration_table"].items(), key=lambda kv: -kv[1])[:5]
            print(f"  Most-clustered ranks (top 5): {top_clusters}")

    print("\n" + "=" * 70)
    print("TIER 2 — CHI-SQUARE: CATEGORY × COUNTRY")
    print("=" * 70)
    chi = chi_square_categories(corpus)
    print(f"  χ² = {chi['chi2']:.1f}, df = {chi['df']}, "
          f"p = {chi['p_value']:.3e}, Cramér's V = {chi['cramers_v']:.3f}, n = {chi['n']}")
    print(f"  Interpretation: V≥0.25 = strong association; V≥0.5 = very strong.")

    print("\n" + "=" * 70)
    print("TIER 2 — JENSEN-SHANNON DIVERGENCE: CTC vs TRIPADVISOR (per city)")
    print("=" * 70)
    js = js_per_city(corpus, ta)
    for city, info in js.items():
        print(f"\n[{city.title()}]")
        print(f"  JS divergence (bits, 0..1):  {info['js_divergence_bits']:.3f}")
        print(f"  CTC total category items (mappable): {info['ctc_total']}")
        print(f"  TA mappable / unmappable:    {info['ta_mappable']} / {info['ta_other_unmapped']}")
        print(f"  Top-3 CTC categories: ", end="")
        top_ctc = sorted(info["ctc_distribution"].items(), key=lambda kv: -kv[1])[:3]
        print(", ".join(f"{c} {100*p:.0f}%" for c, p in top_ctc))
        print(f"  Top-3 TA categories:  ", end="")
        top_ta = sorted(info["ta_distribution"].items(), key=lambda kv: -kv[1])[:3]
        print(", ".join(f"{c} {100*p:.0f}%" for c, p in top_ta))

    print("\n" + "=" * 70)
    print("TIER 2 — TWO-PROPORTION TEST: SEOUL vs ROME SOCIAL-EXCLUSIVITY")
    print("=" * 70)
    se = social_exclusivity_test(ta, sanitized_summary, sanitized_matches)
    print(f"  Seoul: {se['seoul_pct']:.1f}% (95% CI: {se['seoul_ci95'][0]:.1f}-{se['seoul_ci95'][1]:.1f}%)")
    print(f"  Rome:  {se['rome_pct']:.1f}% (95% CI: {se['rome_ci95'][0]:.1f}-{se['rome_ci95'][1]:.1f}%)")
    print(f"  Difference: {100*se['diff']:.1f} pp (95% CI: {100*se['ci95_lo']:.1f}-{100*se['ci95_hi']:.1f} pp)")
    print(f"  z = {se['z']:.2f}, p = {se['p_value']:.3e}")

    print("\n" + "=" * 70)
    print("TIER 2 — GINI + TOP-K CONCENTRATION (videos-per-place per country)")
    print("=" * 70)
    gini_out = gini_and_lorenz(corpus)
    for c in COUNTRIES:
        info = gini_out[c]
        print(f"\n[{COUNTRY_LABEL[c]}]")
        print(f"  Unique places: {info['n_unique_places']}, "
              f"video records: {info['n_video_records']}, "
              f"Gini = {info['gini']:.3f}")
        print(f"  Top-K records share: " + ", ".join(
            f"top-{k}: {100*v:.1f}%" for k, v in info["top_k_concentration"].items()
        ))

    print("\n" + "=" * 70)
    print("CROSS-PLATFORM COMPARISON (TA vs Google Maps)")
    print("=" * 70)
    xp = cross_platform_comparison(ta, gmaps)
    for city, info in xp.items():
        ta_print = info["ta"]
        if city in sanitized_summary and city in sanitized_matches:
            stored = sanitized_summary[city]["working_rescued_tier_counts_current_rank"]
            ctt_n = sum(int(v) for v in stored.values())
            counts = _recompute_tier_counts(sanitized_matches[city], ctt_n)
            ta_print = {
                "social_exclusive_pct": round(100 * counts["social_exclusive"] / ctt_n, 1),
                "ref_set_size": ta[city]["total_ta_entries"],
                "n": ctt_n,
            }
        print(f"\n[{city.title()}]")
        print(f"  TA  social-excl: {ta_print['social_exclusive_pct']:5.1f}%   "
              f"(ref n={ta_print['ref_set_size']}, ctt destination n={ta_print['n']})")
        print(f"  GM  social-excl: {info['gmaps']['social_exclusive_pct']:5.1f}%   "
              f"(ref n={info['gmaps']['ref_set_size']}, ctt destination n={info['gmaps']['n']})")

    print("\n" + "=" * 70)
    print("BONUS — SWITZERLAND $$$ COST-TIER CONCENTRATION (with CIs)")
    print("=" * 70)
    cost = cost_tier_concentration(corpus)
    for c in COUNTRIES:
        info = cost[c]
        print(f"  {COUNTRY_LABEL[c]:<14} $$$ share: {info['share_pct']:5.1f}%  "
              f"(95% CI: {info['ci95'][0]:4.1f}-{info['ci95'][1]:4.1f}%, "
              f"k={info['k']}, n={info['n']})")

    # Build the chapter-driven nested schema (per-dataset blocks + cross-cutting
    # buckets). Every numeric token used in evaluation_new.typ is reachable from
    # this nested form via a stable dotted path.
    chapter_payload = build_chapter_schema(
        corpus=corpus, ta=ta, gmaps=gmaps,
        funnel=funnel, chi=chi, gini_out=gini_out,
        cost=cost, xp=xp,
    )

    # Persist everything. The new `chapter_payload` keys (per-dataset blocks +
    # `chi_square`, `country_union`, `cross_platform`) are what `evaluation_new.typ`
    # reads via Typst's `json()`. The original tier1/tier2 blocks are kept so
    # other tooling that consumed the old schema still works.
    payload = {
        # ---- Chapter-driven nested schema (consumed by evaluation_new.typ) ----
        **chapter_payload,
        # ---- Legacy flat schema (kept for tooling that already consumed it) --
        "tier1": {
            "funnel_rates": {c: {
                "stages": funnel[c]["stages"],
                "rates_with_ci95": {k: (list(v) if v is not None else None)
                                    for k, v in funnel[c]["rates"].items()},
            } for c in COUNTRIES},
            "distinct_ta_top60": distinct,
        },
        "tier2": {
            "chi_square_categories": chi,
            "js_divergence_per_city": js,
            "social_exclusivity_test": se,
            "gini_top_k": gini_out,
        },
        "match_audit_legacy": match_audit(),
        "cross_platform_legacy": xp,
        "cost_tier_concentration": cost,
    }
    with OUT_PATH.open("w") as fh:
        json.dump(payload, fh, indent=2, default=str)
    print(f"\nWrote machine-readable results → {OUT_PATH}")


if __name__ == "__main__":
    main()
