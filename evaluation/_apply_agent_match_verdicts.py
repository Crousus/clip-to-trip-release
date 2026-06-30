#!/usr/bin/env python3
"""Apply full-population agent TA-CTT verdicts to accepted match rows.

Outputs:
  - ta_ctt_sanitized_matches_agent_lenient.json: drops agent wrong only
  - ta_ctt_sanitized_matches_agent_strict.json: drops agent wrong and unsure
  - ta_match_agent_cleaning_summary.json: counts and row-level effects
"""

from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TA_DATA = ROOT.parent / "thesis" / "travel-buddy-clean" / "tripadvisor_comparison" / "data"

SOURCE = HERE / "ta_ctt_sanitized_matches_rescued.json"
VERDICTS = HERE / "ta_match_agent_verdicts_full.json"
LENIENT_OUT = HERE / "ta_ctt_sanitized_matches_agent_lenient.json"
STRICT_OUT = HERE / "ta_ctt_sanitized_matches_agent_strict.json"
SUMMARY_OUT = HERE / "ta_match_agent_cleaning_summary.json"

TA_FILES = {
    "seoul": TA_DATA / "ta_places_seoul.json",
    "rome": TA_DATA / "ta_places_rome.json",
    "zurich": TA_DATA / "ta_places_zurich.json",
    "korea": TA_DATA / "ta_country_korea_direct.json",
    "italy": TA_DATA / "ta_country_italy_direct.json",
    "switzerland": TA_DATA / "ta_country_switzerland_direct.json",
}


def key(row: dict) -> tuple[str, str, str]:
    return (row.get("dataset", ""), row.get("ctt_name", ""), row.get("ta_name", ""))


def load_ta_refs() -> dict[str, dict[str, dict]]:
    refs = {}
    for dataset, path in TA_FILES.items():
        doc = json.load(path.open())
        rows = doc["places"] if isinstance(doc, dict) else doc
        refs[dataset] = {str(row.get("ta_location_id")): row for row in rows}
    return refs


def rank_tier(rank: int | None) -> str:
    if rank is None:
        return "social_exclusive"
    return "mainstream" if int(rank) <= 60 else "niche"


def rematch_key(row: dict) -> tuple[str, str, str] | None:
    rematch = row.get("better_ta_rematch") or {}
    previous = rematch.get("previous_ta_name")
    if not previous:
        return None
    return (row.get("dataset", ""), row.get("ctt_name", ""), previous)


def annotate_row(row: dict, verdict: dict, ta_refs: dict[str, dict[str, dict]]) -> dict:
    annotated = dict(row)
    rematch = verdict.get("better_ta_rematch")
    if rematch:
        old = {
            "ta_id": annotated.get("ta_id"),
            "ta_name": annotated.get("ta_name"),
            "ta_category": annotated.get("ta_category"),
            "ta_rank": annotated.get("ta_rank"),
            "ranking": annotated.get("ranking"),
            "distance_m": annotated.get("distance_m"),
            "fuzzy": annotated.get("fuzzy"),
            "method": annotated.get("method"),
        }
        ta_id = str(verdict.get("ta_id") or rematch.get("recommended_ta_id"))
        ta = ta_refs.get(row.get("dataset", ""), {}).get(ta_id, {})
        annotated["original_ta_match"] = old
        annotated["ta_id"] = ta_id
        annotated["ta_name"] = ta.get("name") or verdict.get("ta_name")
        annotated["ta_category"] = ta.get("ctc_category") or annotated.get("ta_category")
        annotated["ta_rank"] = ta.get("ta_rank")
        annotated["ranking"] = ta.get("ranking") or ta.get("ta_rank")
        annotated["web_url"] = ta.get("web_url")
        annotated["current_rank_tier"] = rank_tier(ta.get("ta_rank"))
        annotated["listing_rank_tier"] = rank_tier(ta.get("ranking") or ta.get("ta_rank"))
        annotated["method"] = "better_ta_rematch"
        annotated["distance_m"] = None
        annotated["fuzzy"] = None
        annotated["better_ta_rematch"] = rematch
    annotated["agent_match_verdict"] = verdict["agent_verdict"]
    annotated["agent_match_reason"] = verdict["agent_reason"]
    return annotated


def main() -> None:
    source = json.load(SOURCE.open())
    verdict_doc = json.load(VERDICTS.open())
    ta_refs = load_ta_refs()
    verdicts = {}
    for row in verdict_doc["matches"]:
        verdicts[(row["dataset"], row["ctt_name"], row["ta_name"])] = row
        previous_key = rematch_key(row)
        if previous_key is not None:
            verdicts[previous_key] = row
    missing = []
    lenient = defaultdict(list)
    strict = defaultdict(list)
    source_counts = Counter()
    lenient_counts = Counter()
    strict_counts = Counter()
    verdict_row_counts = Counter()
    verdict_unique_counts = Counter(row["agent_verdict"] for row in verdict_doc["matches"])

    for dataset, rows in source.items():
        for row in rows:
            source_counts[dataset] += 1
            verdict = verdicts.get(key(row))
            if verdict is None:
                missing.append(key(row))
                continue
            label = verdict["agent_verdict"]
            verdict_row_counts[label] += 1
            annotated = annotate_row(row, verdict, ta_refs)
            if label != "wrong":
                lenient[dataset].append(annotated)
                lenient_counts[dataset] += 1
            if label not in {"wrong", "unsure"}:
                strict[dataset].append(annotated)
                strict_counts[dataset] += 1

    if missing:
        raise SystemExit(f"missing verdicts for {len(missing)} source rows")

    with LENIENT_OUT.open("w") as fh:
        json.dump({dataset: lenient[dataset] for dataset in source}, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    with STRICT_OUT.open("w") as fh:
        json.dump({dataset: strict[dataset] for dataset in source}, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    summary = {
        "source_file": SOURCE.name,
        "verdict_file": VERDICTS.name,
        "lenient_file": LENIENT_OUT.name,
        "strict_file": STRICT_OUT.name,
        "definition": {
            "lenient": "drops agent wrong matches only; keeps correct, partial, and unsure",
            "strict": "drops agent wrong and unsure matches; keeps correct and partial",
        },
        "unique_verdict_counts": dict(verdict_unique_counts),
        "source_row_verdict_counts": dict(verdict_row_counts),
        "dataset_source_rows": dict(source_counts),
        "dataset_lenient_rows": dict(lenient_counts),
        "dataset_strict_rows": dict(strict_counts),
        "dataset_rows_dropped_lenient": {
            dataset: source_counts[dataset] - lenient_counts[dataset]
            for dataset in source_counts
        },
        "dataset_rows_dropped_strict": {
            dataset: source_counts[dataset] - strict_counts[dataset]
            for dataset in source_counts
        },
    }
    with SUMMARY_OUT.open("w") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print(f"wrote {LENIENT_OUT}")
    print(f"wrote {STRICT_OUT}")
    print(f"wrote {SUMMARY_OUT}")
    print("unique verdict counts:", dict(verdict_unique_counts))
    print("source row verdict counts:", dict(verdict_row_counts))
    print("rows dropped lenient:", summary["dataset_rows_dropped_lenient"])
    print("rows dropped strict:", summary["dataset_rows_dropped_strict"])


if __name__ == "__main__":
    main()
