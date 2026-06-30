#!/usr/bin/env python3
"""Correct full agent verdicts where assigned Maps place resolves the match."""

from __future__ import annotations

import json
from pathlib import Path


AGENT = Path("ta_match_agent_verdicts_full.json")

# These rows were originally judged from the raw extracted CTT label. After
# joining the assigned Maps place, the TA place matches the enriched place.
CORRECTIONS = {
    57: "Assigned Maps place is Yeouido Hangang Park, matching the TA place.",
    425: "Assigned Maps place is Bujeon Market, matching the TA place.",
    506: "Assigned Maps place is Castel Sant'Angelo, matching the TA place.",
    525: "Assigned Maps place is Duomo di Milano, matching the TA place.",
    568: "Assigned Maps place is Piazza del Duomo, matching the TA place.",
    676: "Assigned Maps place is Piazza San Marco, matching the TA place.",
    701: "Assigned Maps place is Grossmünster, matching the TA place.",
}


def main() -> None:
    data = json.load(AGENT.open())
    changed = []
    for row in data["matches"]:
        reason = CORRECTIONS.get(row["index"])
        if reason is None:
            continue
        before = row["agent_verdict"]
        row["agent_verdict"] = "correct"
        row["agent_reason"] = reason
        row["maps_based_verdict_correction"] = {
            "from": before,
            "to": "correct",
            "reason": reason,
        }
        changed.append((row["index"], before, row["ctt_name"], row["assigned_maps_place"], row["ta_name"]))

    data["meta"]["maps_based_corrections"] = {
        "count": len(changed),
        "indices": sorted(CORRECTIONS),
    }
    with AGENT.open("w") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print(f"updated {AGENT}; corrections={len(changed)}")
    for idx, before, raw, maps_place, ta in changed:
        print(f"  {idx}: {before}->correct | raw={raw} | maps={maps_place} | ta={ta}")


if __name__ == "__main__":
    main()
