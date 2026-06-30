#!/usr/bin/env python3
"""Re-derive metadata for ta_match_agent_verdicts_full.json from its final rows.

The verdict rows are final (638/66/33/16, 61 applied rematches), but the meta
block still carried pre-rematch verdict counts and the old 20-row human pilot
count. This script recomputes the metadata from the rows and from the completed
160-row human validation subset, asserts the documented invariants, and rewrites
the file. It never edits row-level data, so no agent verdict can be relabelled.

Run:  python3 _refresh_verdict_metadata.py
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERDICTS = HERE / "ta_match_agent_verdicts_full.json"
HUMAN = HERE / "ta_match_human_validation_subset.json"

VERDICT_ORDER = ["correct", "partial", "wrong", "unsure"]


def main() -> None:
    doc = json.load(VERDICTS.open())
    rows = doc["matches"]
    meta = doc["meta"]

    # --- derive from the final rows ---
    counts = Counter(r["agent_verdict"] for r in rows)
    verdict_counts = {k: counts[k] for k in VERDICT_ORDER if counts.get(k)}
    population_size = len(rows)
    changed_rows = sum(1 for r in rows if r.get("better_ta_rematch"))

    # --- derive human validation from the completed subset artifact ---
    human = json.load(HUMAN.open())
    sample = human["sample"]
    human_count = len(sample)
    agreement = sum(1 for r in sample if r["human_verdict"] == r["agent_verdict"])
    conflicts = human_count - agreement

    # --- write back into meta, preserving key order ---
    meta["population_size"] = population_size
    meta["verdict_counts"] = verdict_counts
    meta["human_validation_count"] = human_count
    meta["human_validation_file"] = HUMAN.name
    meta["human_agent_exact_agreement"] = agreement
    meta["human_agent_conflict_count"] = conflicts
    meta["human_validation_note"] = (
        "human_validation_count and agreement come from the completed 160-row "
        "subset in human_validation_file; per-row human_validation_verdict below "
        "retains an earlier 20-row pilot for provenance only."
    )
    meta.setdefault("better_ta_rematch_applied", {})["changed_rows"] = changed_rows

    # --- invariants (handoff section 6.1) ---
    assert population_size == 753, population_size
    assert sum(verdict_counts.values()) == 753, verdict_counts
    assert verdict_counts == {k: v for k, v in counts.items() if v}, (verdict_counts, dict(counts))
    assert human_count == 160, human_count
    assert changed_rows == 61, changed_rows

    with VERDICTS.open("w") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print("== refreshed meta ==")
    print("population_size           :", population_size)
    print("verdict_counts            :", verdict_counts, "sum", sum(verdict_counts.values()))
    print("better_ta_rematch changed :", changed_rows)
    print("human_validation_count    :", human_count)
    print("human_agent_agreement     :", f"{agreement}/{human_count} = {agreement/human_count*100:.1f}%")
    print("human_agent_conflict_count:", conflicts)
    print("\nall invariants passed.")


if __name__ == "__main__":
    main()
