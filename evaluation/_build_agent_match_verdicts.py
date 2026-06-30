#!/usr/bin/env python3
"""Build full-population agent verdicts for TA-CTT accepted matches.

This keeps agent labels separate from human validation labels. The full verdict
pass is allowed to cover all 753 unique matches; human labels remain a subset
used for validation/calibration.
"""

from __future__ import annotations

from collections import Counter
from datetime import date
import json
from pathlib import Path


FULL_REVIEW = Path("ta_match_validation_full.json")
PRESCREEN = Path("ta_match_full_prescreen_flags.json")
OUT = Path("ta_match_agent_verdicts_full.json")


def main() -> None:
    full = json.load(FULL_REVIEW.open())
    flags = {row["index"]: row for row in json.load(PRESCREEN.open())}
    rows = []
    for row in full["matches"]:
        flag = flags.get(row["index"])
        agent_verdict = flag["verdict"] if flag else "correct"
        agent_reason = flag["reason"] if flag else "No prescreen risk flag; treated as same place or acceptable feature/parent match."
        rows.append(
            {
                "index": row["index"],
                "dataset": row["dataset"],
                "scope": row.get("scope"),
                "ctt_name": row.get("ctt_name"),
                "ctt_category": row.get("ctt_category"),
                "ta_name": row.get("ta_name"),
                "ta_category": row.get("ta_category"),
                "ta_id": row.get("ta_id"),
                "method": row.get("method"),
                "distance_m": row.get("distance_m"),
                "fuzzy": row.get("fuzzy"),
                "risk_score": row.get("risk_score"),
                "risk_reasons": row.get("risk_reasons", []),
                "sanitize_decision": row.get("sanitize_decision"),
                "current_rank_tier": row.get("current_rank_tier"),
                "listing_rank_tier": row.get("listing_rank_tier"),
                "source_row_count": row.get("source_row_count", 1),
                "source_ctt_ids": row.get("source_ctt_ids", []),
                "agent_verdict": agent_verdict,
                "agent_reason": agent_reason,
                "human_validation_verdict": row.get("verdict"),
            }
        )

    counts = Counter(row["agent_verdict"] for row in rows)
    human = [row for row in rows if row.get("human_validation_verdict") is not None]
    conflicts = [
        row
        for row in human
        if row["human_validation_verdict"] != row["agent_verdict"]
    ]
    out = {
        "meta": {
            "created": str(date.today()),
            "purpose": (
                "Agent-produced full-spectrum verdicts for all unique accepted "
                "TA-CTT matches. Human labels are retained only as validation data."
            ),
            "source_file": str(FULL_REVIEW),
            "prescreen_file": str(PRESCREEN),
            "population": "unique (dataset, ctt_name, ta_name) accepted matches",
            "population_size": len(rows),
            "verdict_counts": dict(counts),
            "human_validation_count": len(human),
            "human_agent_conflict_count": len(conflicts),
            "verdict_codes": full["meta"]["verdict_codes"],
            "rule": full["meta"]["rule"],
        },
        "matches": rows,
        "human_agent_conflicts": [
            {
                "index": row["index"],
                "dataset": row["dataset"],
                "ctt_name": row["ctt_name"],
                "ta_name": row["ta_name"],
                "human_validation_verdict": row["human_validation_verdict"],
                "agent_verdict": row["agent_verdict"],
                "agent_reason": row["agent_reason"],
            }
            for row in conflicts
        ],
    }
    with OUT.open("w") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print(f"wrote {OUT}")
    print(f"agent verdicts: {dict(counts)}")
    print(f"human validation labels available: {len(human)}")
    print(f"human/agent conflicts: {len(conflicts)}")
    for row in conflicts:
        print(
            f"  {row['index']}: human={row['human_validation_verdict']} "
            f"agent={row['agent_verdict']} | {row['ctt_name']} -> {row['ta_name']}"
        )


if __name__ == "__main__":
    main()
