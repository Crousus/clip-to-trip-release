#!/usr/bin/env python3
"""Consolidate subagent reviews for better TA matches.

This script validates the per-group review files and writes a proposed
correction artifact. It does not modify the main verdict or sanitized-match
files.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REVIEW_DIR = ROOT / "planning" / "better_ta_match_review"
SOURCE = ROOT / "planning" / "ta_match_agent_verdicts_full.json"
OUT = REVIEW_DIR / "proposed_better_ta_corrections.json"

REVIEW_FILES = [
    REVIEW_DIR / "review_italy.json",
    REVIEW_DIR / "review_seoul.json",
    REVIEW_DIR / "review_zurich_switzerland.json",
    REVIEW_DIR / "review_rome_korea.json",
]


def main() -> None:
    source = json.loads(SOURCE.read_text())["matches"]
    source_by_index = {row["index"]: row for row in source}
    rows = []
    missing_files = [str(path) for path in REVIEW_FILES if not path.exists()]
    errors = []
    for path in REVIEW_FILES:
        if not path.exists():
            continue
        doc = json.loads(path.read_text())
        for row in doc.get("rows", []):
            idx = row.get("index")
            src = source_by_index.get(idx)
            if src is None:
                errors.append(f"{path.name}: unknown index {idx}")
                continue
            if src.get("dataset") != row.get("dataset"):
                errors.append(f"{path.name}: dataset mismatch at index {idx}")
            if src.get("agent_verdict") != row.get("current_verdict"):
                errors.append(f"{path.name}: verdict mismatch at index {idx}")
            rows.append({
                "index": idx,
                "dataset": row.get("dataset"),
                "ctt_name": src.get("ctt_name"),
                "assigned_maps_place": src.get("assigned_maps_place"),
                "current_ta_id": src.get("ta_id"),
                "current_ta_name": src.get("ta_name"),
                "current_verdict": src.get("agent_verdict"),
                "better_match": bool(row.get("better_match")),
                "recommended_ta_id": row.get("recommended_ta_id"),
                "recommended_ta_name": row.get("recommended_ta_name"),
                "recommended_verdict": row.get("recommended_verdict"),
                "reason": row.get("reason"),
            })

    counts = Counter(row["recommended_verdict"] for row in rows)
    better_counts = Counter(row["dataset"] for row in rows if row["better_match"])
    summary = {
        "reviewed_rows": len(rows),
        "missing_files": missing_files,
        "errors": errors,
        "recommended_verdict_counts": dict(counts),
        "better_match_counts_by_dataset": dict(better_counts),
    }
    doc = {"summary": summary, "rows": sorted(rows, key=lambda r: (r["dataset"], r["index"]))}
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    if missing_files or errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
