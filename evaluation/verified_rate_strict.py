"""
Recompute the `verified` metric across all six datasets using a deterministic
rule, without writing back to MongoDB.

Rule (strict, model-agnostic):
    verified := location_enrichment.confidence == "high"
            AND location_enrichment.geometry is not None

The legacy `location_enrichment.verified` field was set by an LLM whose prompt
and model changed between the Nov 2025 and May 2026 ingestions. As a result
the field is not cross-batch comparable. The deterministic rule above is
reproducible and depends only on data the geocoder writes deterministically.

This is read-only. Pass --json to dump a sidecar file alongside the printed
table; otherwise it just prints.

Run from base conda env:
    cd /home/johannes/projects/thesis-paper/planning
    python verified_rate_strict.py [--json verified_strict.json]
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient


CONFIG_ENV = Path("/home/johannes/projects/thesis/travel-buddy-clean/config.env")

DATASETS = [
    ("Korea",       "places_korea_v2"),
    ("Italy",       "places_italy"),
    ("Switzerland", "places_switzerland"),
    ("Seoul",       "places_seoul"),
    ("Rome",        "places_rome"),
    ("Zurich",      "places_zurich"),
]


def connect():
    load_dotenv(CONFIG_ENV)
    uri = os.getenv("MONGODB_URI")
    db_name = os.getenv("MONGO_DATABASE", "travel_buddy")
    return MongoClient(uri)[db_name]


def stats_for(coll) -> dict:
    """Return per-collection counts for both legacy and strict verified rules."""
    n = coll.estimated_document_count()
    n_legacy = coll.count_documents({"location_enrichment.verified": True})
    n_high = coll.count_documents({"location_enrichment.confidence": "high"})
    n_med = coll.count_documents({"location_enrichment.confidence": "medium"})
    n_low = coll.count_documents({"location_enrichment.confidence": "low"})
    n_strict = coll.count_documents({
        "location_enrichment.confidence": "high",
        "location_enrichment.geometry.lat": {"$exists": True},
    })
    n_high_or_med = coll.count_documents({
        "location_enrichment.confidence": {"$in": ["high", "medium"]},
        "location_enrichment.geometry.lat": {"$exists": True},
    })
    return {
        "total_places": n,
        "legacy_verified": n_legacy,
        "strict_verified": n_strict,           # high + has geometry
        "strict_or_medium": n_high_or_med,     # alt: high|medium + has geometry
        "confidence_breakdown": {
            "high": n_high, "medium": n_med, "low": n_low,
            "missing": n - n_high - n_med - n_low,
        },
    }


def fmt_pct(k: int, n: int) -> str:
    return f"{100*k/n:5.1f}%" if n else "  n/a"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path, default=None,
                    help="Optional path to write a JSON snapshot.")
    args = ap.parse_args()

    db = connect()

    rows = []
    for label, coll_name in DATASETS:
        s = stats_for(db[coll_name])
        s["dataset"] = label
        s["collection"] = coll_name
        rows.append(s)

    # Print table
    print()
    print(f"{'Dataset':<14} {'n':>6}  "
          f"{'legacy %':>9}  {'strict %':>9}  {'strict|med %':>13}  "
          f"{'high':>5}  {'med':>4}  {'low':>4}  {'none':>5}")
    print("-" * 96)
    for r in rows:
        n = r["total_places"]
        cb = r["confidence_breakdown"]
        print(f"{r['dataset']:<14} {n:>6}  "
              f"{fmt_pct(r['legacy_verified'], n):>9}  "
              f"{fmt_pct(r['strict_verified'], n):>9}  "
              f"{fmt_pct(r['strict_or_medium'], n):>13}  "
              f"{cb['high']:>5}  {cb['medium']:>4}  {cb['low']:>4}  {cb['missing']:>5}")
    print()
    print("Rule: strict = (confidence == 'high') AND (geometry exists)")
    print("      strict|med = (confidence in {'high','medium'}) AND (geometry exists)")
    print("      legacy = the LLM-set location_enrichment.verified flag (NOT comparable across batches)")

    if args.json:
        args.json.write_text(json.dumps({
            "rule": ("verified_strict := confidence == 'high' "
                     "AND location_enrichment.geometry is not None"),
            "rule_alt": ("verified_strict_or_medium := confidence in {'high','medium'} "
                        "AND location_enrichment.geometry is not None"),
            "datasets": rows,
        }, indent=2))
        print(f"\nWrote {args.json}")


if __name__ == "__main__":
    main()
