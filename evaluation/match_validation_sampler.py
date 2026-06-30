"""
Stratified 50-pair sampler over the candidate rows produced by
match_validation_sample.py. Writes planning/match_validation_sample.json
ready for hand labelling.

Strata (target counts):
  proximity-matched (25 total)
    - 8 in <50 m
    - 8 in 50-100 m
    - 9 in 100-150 m
  fuzzy-matched (10 total)
    - 3 in 85-90
    - 3 in 91-95
    - 4 in 96-100
  near-miss unmatched (15 total)
    - distance 150-300 m  OR  fuzzy 70-84 (and rule = no match)

For matched strata we try to draw evenly across the three cities
(seoul/rome/zurich) within each bucket.
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path

CITIES = ["seoul", "rome", "zurich"]
CAND_PATH = Path("/home/johannes/projects/thesis-paper/planning/match_validation_candidates.json")
OUT_PATH = Path("/home/johannes/projects/thesis-paper/planning/match_validation_sample.json")

random.seed(42)


def load() -> list[dict]:
    return json.loads(CAND_PATH.read_text())


def proximity_bucket(d: float) -> str:
    if d < 50:
        return "p<50"
    if d < 100:
        return "p50-100"
    if d <= 150:
        return "p100-150"
    return "out"


def fuzzy_bucket(s: float) -> str:
    if 85 <= s <= 90:
        return "f85-90"
    if 91 <= s <= 95:
        return "f91-95"
    if 96 <= s <= 100:
        return "f96-100"
    return "out"


def near_miss_bucket(row: dict) -> str | None:
    """For unmatched rows: classify if either condition is in the near-miss zone."""
    if row["match_method"] is not None:
        return None
    d = row["best_dist_m"]
    s = row["best_fuzzy_score"]
    in_dist = d is not None and 150 < d <= 300
    in_fuzz = s is not None and 70 <= s < 85
    if in_dist and in_fuzz:
        return "nm_both"
    if in_dist:
        return "nm_dist"
    if in_fuzz:
        return "nm_fuzz"
    return None


def stratified_pick(rows: list[dict], target_per_city: dict[str, int]) -> list[dict]:
    """Pick n rows trying to balance across cities (with seeded shuffle)."""
    by_city = defaultdict(list)
    for r in rows:
        by_city[r["city"]].append(r)
    for c in by_city:
        random.shuffle(by_city[c])
    chosen: list[dict] = []
    for city, want in target_per_city.items():
        chosen.extend(by_city[city][:want])
    needed = sum(target_per_city.values())
    if len(chosen) < needed:
        leftover = [
            r for c in by_city
            for r in by_city[c][target_per_city.get(c, 0):]
        ]
        random.shuffle(leftover)
        chosen.extend(leftover[: needed - len(chosen)])
    return chosen[:needed]


def main():
    rows = load()
    # Index per stratum
    prox_buckets = {"p<50": [], "p50-100": [], "p100-150": []}
    fuzz_buckets = {"f85-90": [], "f91-95": [], "f96-100": []}
    near_miss = {"nm_dist": [], "nm_fuzz": [], "nm_both": []}

    for r in rows:
        if r["match_method"] == "proximity":
            b = proximity_bucket(r["best_dist_m"])
            if b in prox_buckets:
                prox_buckets[b].append(r)
        elif r["match_method"] == "fuzzy":
            b = fuzzy_bucket(r["best_fuzzy_score"])
            if b in fuzz_buckets:
                fuzz_buckets[b].append(r)
        else:
            nb = near_miss_bucket(r)
            if nb is not None:
                near_miss[nb].append(r)

    print("Bucket sizes:")
    for b, lst in {**prox_buckets, **fuzz_buckets, **near_miss}.items():
        per_city = {c: sum(1 for r in lst if r["city"] == c) for c in CITIES}
        print(f"  {b}: total={len(lst)} {per_city}")

    sample = []

    # Proximity strata: 8/8/9 split, ~3 per city per bucket
    prox_targets = {
        "p<50":   {"seoul": 3, "rome": 3, "zurich": 2},   # 8
        "p50-100": {"seoul": 3, "rome": 3, "zurich": 2},  # 8
        "p100-150": {"seoul": 3, "rome": 3, "zurich": 3}, # 9
    }
    for b, tgt in prox_targets.items():
        chosen = stratified_pick(prox_buckets[b], tgt)
        for r in chosen:
            r2 = dict(r); r2["stratum"] = b
            sample.append(r2)

    # Fuzzy strata. NOTE: empirically the corpus has 6 rows in 85-90
    # (all Seoul), 0 rows in 91-95, and 72 rows in 96-100 (Seoul + Zurich
    # only — Rome has zero fuzzy matches at all). We rebalance targets
    # accordingly so we still hit ~10 fuzzy pairs total.
    fuzz_targets = {
        "f85-90": {"seoul": 4, "rome": 0, "zurich": 0},   # all 4 of 6 Seoul rows
        "f91-95": {"seoul": 0, "rome": 0, "zurich": 0},   # bucket empty
        "f96-100": {"seoul": 4, "rome": 0, "zurich": 2},  # 6
    }
    for b, tgt in fuzz_targets.items():
        chosen = stratified_pick(fuzz_buckets[b], tgt)
        for r in chosen:
            r2 = dict(r); r2["stratum"] = b
            sample.append(r2)

    # Near-miss unmatched: 15 total, prefer mix of dist/fuzz/both
    # Combine all near-miss rows and stratify by city ~5 each, biasing
    # toward representative spread of dist vs fuzz.
    all_nm = []
    for nb, lst in near_miss.items():
        for r in lst:
            r2 = dict(r); r2["stratum"] = nb
            all_nm.append(r2)
    # Shuffle and try to keep ~5 per city
    random.shuffle(all_nm)
    nm_chosen = []
    per_city_count = {c: 0 for c in CITIES}
    target_per_city = {"seoul": 5, "rome": 5, "zurich": 5}
    # First pass: respect per-city targets
    for r in all_nm:
        c = r["city"]
        if per_city_count[c] < target_per_city[c]:
            nm_chosen.append(r)
            per_city_count[c] += 1
        if len(nm_chosen) >= 15:
            break
    # If short, top up arbitrarily
    if len(nm_chosen) < 15:
        chosen_ids = {r["ctt_id"] for r in nm_chosen}
        for r in all_nm:
            if r["ctt_id"] in chosen_ids:
                continue
            nm_chosen.append(r)
            if len(nm_chosen) >= 15:
                break
    sample.extend(nm_chosen[:15])

    OUT_PATH.write_text(json.dumps(sample, indent=2, default=str))
    print(f"\nWrote {len(sample)} sampled pairs to {OUT_PATH}")

    # Stratum tallies in final sample
    tally = defaultdict(int)
    for r in sample:
        tally[r["stratum"]] += 1
    print("Final sample stratum tally:")
    for k, v in tally.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
