#!/usr/bin/env python3
"""Apply approved better TA match corrections to verdict artifacts.

This updates the full agent verdict file, then regenerates lenient/strict
sanitized match files through the existing apply script.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VERDICTS = ROOT / "planning" / "ta_match_agent_verdicts_full.json"
PROPOSALS = ROOT / "planning" / "better_ta_match_review" / "proposed_better_ta_corrections.json"
APPLY_SCRIPT = ROOT / "planning" / "_apply_agent_match_verdicts.py"
TA_DATA = ROOT.parent / "thesis" / "travel-buddy-clean" / "tripadvisor_comparison" / "data"

TA_FILES = {
    "seoul": TA_DATA / "ta_places_seoul.json",
    "rome": TA_DATA / "ta_places_rome.json",
    "zurich": TA_DATA / "ta_places_zurich.json",
    "korea": TA_DATA / "ta_country_korea_direct.json",
    "italy": TA_DATA / "ta_country_italy_direct.json",
    "switzerland": TA_DATA / "ta_country_switzerland_direct.json",
}


def load_ta_refs() -> dict[str, dict[str, dict]]:
    refs = {}
    for dataset, path in TA_FILES.items():
        doc = json.loads(path.read_text())
        rows = doc["places"] if isinstance(doc, dict) else doc
        refs[dataset] = {str(row.get("ta_location_id")): row for row in rows}
    return refs


def rank_tier(rank: int | None) -> str:
    if rank is None:
        return "social_exclusive"
    return "mainstream" if int(rank) <= 60 else "niche"


def main() -> None:
    verdict_doc = json.loads(VERDICTS.read_text())
    proposal_doc = json.loads(PROPOSALS.read_text())
    ta_refs = load_ta_refs()
    by_index = {row["index"]: row for row in verdict_doc["matches"]}
    approved = [row for row in proposal_doc["rows"] if row.get("better_match")]

    changes = []
    for row in approved:
        target = by_index[row["index"]]
        existing_rematch = target.get("better_ta_rematch") or {}
        old = {
            "ta_id": existing_rematch.get("previous_ta_id", target.get("ta_id")),
            "ta_name": existing_rematch.get("previous_ta_name", target.get("ta_name")),
            "agent_verdict": existing_rematch.get("previous_agent_verdict", target.get("agent_verdict")),
            "agent_reason": target.get("agent_reason"),
        }
        target["ta_id"] = row.get("recommended_ta_id")
        target["ta_name"] = row.get("recommended_ta_name")
        ta = ta_refs.get(row["dataset"], {}).get(str(row.get("recommended_ta_id")), {})
        if ta:
            target["ta_category"] = ta.get("ctc_category")
            target["ta_rank"] = ta.get("ta_rank")
            target["ranking"] = ta.get("ranking") or ta.get("ta_rank")
            target["web_url"] = ta.get("web_url")
            target["current_rank_tier"] = rank_tier(ta.get("ta_rank"))
            target["listing_rank_tier"] = rank_tier(ta.get("ranking") or ta.get("ta_rank"))
        target["agent_verdict"] = row.get("recommended_verdict")
        target["agent_reason"] = "Better TA rematch review: " + (row.get("reason") or "")
        target["method"] = "better_ta_rematch"
        target["better_ta_rematch"] = {
            "previous_ta_id": old["ta_id"],
            "previous_ta_name": old["ta_name"],
            "previous_agent_verdict": old["agent_verdict"],
            "recommended_ta_id": row.get("recommended_ta_id"),
            "recommended_ta_name": row.get("recommended_ta_name"),
            "approved": True,
        }
        changes.append({
            "index": row["index"],
            "dataset": row["dataset"],
            "ctt_name": row.get("ctt_name"),
            "assigned_maps_place": row.get("assigned_maps_place"),
            "old": old,
            "new": {
                "ta_id": target.get("ta_id"),
                "ta_name": target.get("ta_name"),
                "agent_verdict": target.get("agent_verdict"),
            },
        })

    meta = verdict_doc.setdefault("meta", {})
    meta["better_ta_rematch_applied"] = {
        "proposal_file": str(PROPOSALS.relative_to(ROOT)),
        "changed_rows": len(changes),
    }
    verdict_doc["better_ta_rematch_changes"] = changes
    VERDICTS.write_text(json.dumps(verdict_doc, ensure_ascii=False, indent=2) + "\n")

    subprocess.run(["python3", str(APPLY_SCRIPT)], cwd=ROOT, check=True)

    print(json.dumps({
        "changed_rows": len(changes),
        "verdict_file": str(VERDICTS.relative_to(ROOT)),
    }, indent=2))


if __name__ == "__main__":
    main()
