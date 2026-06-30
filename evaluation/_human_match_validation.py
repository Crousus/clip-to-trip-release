#!/usr/bin/env python3
"""Human validation subset for full agent TA-CTT match verdicts.

This uses the existing random 160-row sample, joined to full agent verdicts.
Human labels in this file validate/calibrate the agent full-spectrum pass.

Usage:
  python _human_match_validation.py init
  python _human_match_validation.py show 2
  python _human_match_validation.py mark 2 wrong=28,32 partial=24
  python _human_match_validation.py summary
"""

from __future__ import annotations

from collections import Counter
from datetime import date
import json
import math
from pathlib import Path
import sys


SAMPLE = Path("ta_match_validation.json")
AGENT = Path("ta_match_agent_verdicts_full.json")
OUT = Path("ta_match_human_validation_subset.json")
BATCH = 20
LABELS = {"correct", "partial", "wrong", "unsure"}


def key(row: dict) -> tuple[str, str, str]:
    return (row.get("dataset", ""), row.get("ctt_name", ""), row.get("ta_name", ""))


def load_json(path: Path) -> dict:
    with path.open() as fh:
        return json.load(fh)


def save_json(path: Path, data: dict) -> None:
    with path.open("w") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def init() -> None:
    sample = load_json(SAMPLE)
    agent = load_json(AGENT)
    agent_rows = {key(row): row for row in agent["matches"]}
    rows = []
    for row in sample["sample"]:
        arow = agent_rows[key(row)]
        rows.append(
            {
                "index": row["index"],
                "dataset": row["dataset"],
                "scope": row.get("scope"),
                "ctt_name": row.get("ctt_name"),
                "ctt_id": row.get("ctt_id"),
                "ctt_category": row.get("ctt_category"),
                "ta_name": row.get("ta_name"),
                "ta_category": row.get("ta_category"),
                "method": row.get("method"),
                "distance_m": row.get("distance_m"),
                "fuzzy": row.get("fuzzy"),
                "agent_verdict": arow["agent_verdict"],
                "agent_reason": arow["agent_reason"],
                "human_verdict": row.get("verdict"),
            }
        )
    out = {
        "meta": {
            "created": str(date.today()),
            "purpose": "Human validation subset for full agent TA-CTT match verdicts.",
            "sample_source": str(SAMPLE),
            "agent_source": str(AGENT),
            "sample_n": len(rows),
            "population_size": sample["meta"].get("population_size"),
            "seed": sample["meta"].get("seed"),
            "verdict_codes": sample["meta"].get("verdict_codes"),
            "rule": sample["meta"].get("rule"),
        },
        "sample": rows,
    }
    save_json(OUT, out)
    print(f"wrote {OUT}: {len(rows)} validation rows")


def load() -> dict:
    if not OUT.exists():
        raise SystemExit(f"{OUT} missing; run `python _human_match_validation.py init`")
    return load_json(OUT)


def fmt_signal(row: dict) -> str:
    parts = [row.get("method") or "?"]
    if row.get("distance_m") is not None:
        parts.append(f"{row['distance_m']:.0f}m")
    if row.get("fuzzy") is not None:
        parts.append(f"fuzz{row['fuzzy']:.0f}")
    parts.append(f"agent={row.get('agent_verdict')}")
    return " / ".join(parts)


def nbatches(rows: list[dict]) -> int:
    return math.ceil(len(rows) / BATCH)


def show(data: dict, batch: int) -> None:
    rows = data["sample"]
    if batch < 1 or batch > nbatches(rows):
        print(f"(no batch {batch}; valid 1-{nbatches(rows)})")
        return
    lo, hi = (batch - 1) * BATCH + 1, min(batch * BATCH, len(rows))
    sel = [row for row in rows if lo <= row["index"] <= hi]
    print(f"### Human validation batch {batch}/{nbatches(rows)} (indices {lo}-{hi})\n")
    print("| # | Human | Dataset | Raw CTT place | Maps place | TA place | Signal |")
    print("|---|-------|---------|---------------|------------|----------|--------|")
    for row in sel:
        maps_place = row.get("assigned_maps_place") or row.get("assigned_maps_address") or ""
        print(
            f"| {row['index']} | {row.get('human_verdict') or ''} | {row['dataset']} | "
            f"{row['ctt_name']} | {maps_place} | {row['ta_name']} | {fmt_signal(row)} |"
        )
    flagged = [row for row in sel if row.get("agent_verdict") != "correct"]
    if flagged:
        print("\nAgent non-correct reasons:")
        for row in flagged:
            print(f"- {row['index']} {row['agent_verdict']}: {row['agent_reason']}")
    done = sum(1 for row in rows if row.get("human_verdict") is not None)
    print(f"\n_validated so far: {done}/{len(rows)}_")


def parse_groups(args: list[str]) -> dict[str, list[int]]:
    groups = {}
    for token in args:
        if "=" not in token:
            continue
        label, values = token.split("=", 1)
        label = label.strip().lower()
        if label not in LABELS:
            print(f"WARNING: unknown label '{label}' ignored")
            continue
        groups[label] = [int(x) for x in values.replace(" ", "").split(",") if x]
    return groups


def mark(data: dict, batch: int, groups: dict[str, list[int]]) -> None:
    rows = data["sample"]
    lo, hi = (batch - 1) * BATCH + 1, min(batch * BATCH, len(rows))
    flagged = {}
    for label, idxs in groups.items():
        for idx in idxs:
            if not (lo <= idx <= hi):
                print(f"WARNING: index {idx} outside batch {batch} ({lo}-{hi}) - ignored")
                continue
            flagged[idx] = label
    for row in rows:
        if lo <= row["index"] <= hi:
            row["human_verdict"] = flagged.get(row["index"], "correct")
    save_json(OUT, data)
    c = Counter(row["human_verdict"] for row in rows if lo <= row["index"] <= hi)
    print(
        f"batch {batch} saved: "
        + ", ".join(f"{k}={c[k]}" for k in ["correct", "partial", "wrong", "unsure"] if c[k])
    )
    summary(data)
    if batch < nbatches(rows):
        print()
        show(data, batch + 1)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = (z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / den
    return p, centre - half, centre + half


def summary(data: dict) -> None:
    rows = data["sample"]
    labelled = [row for row in rows if row.get("human_verdict") is not None]
    c = Counter(row["human_verdict"] for row in labelled)
    den = c["correct"] + c["partial"] + c["wrong"]
    print(
        f"validated {len(labelled)}: correct={c['correct']} partial={c['partial']} "
        f"wrong={c['wrong']} unsure={c['unsure']}"
    )
    if den:
        ps, lo_s, hi_s = wilson(c["correct"], den)
        pl, lo_l, hi_l = wilson(c["correct"] + c["partial"], den)
        print(
            f"  strict accepted-match precision:      {c['correct']}/{den} = "
            f"{100 * ps:.1f}% (95% CI {100 * lo_s:.1f}-{100 * hi_s:.1f}%)"
        )
        print(
            f"  lenient accepted-match precision:     {c['correct'] + c['partial']}/{den} = "
            f"{100 * pl:.1f}% (95% CI {100 * lo_l:.1f}-{100 * hi_l:.1f}%)"
        )
    agree = sum(
        1 for row in labelled
        if row.get("human_verdict") == row.get("agent_verdict")
    )
    if labelled:
        print(f"  exact human-agent agreement:          {agree}/{len(labelled)} = {100 * agree / len(labelled):.1f}%")


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "summary"
    if cmd == "init":
        init()
        return
    data = load()
    if cmd == "show":
        show(data, int(sys.argv[2]))
    elif cmd == "mark":
        mark(data, int(sys.argv[2]), parse_groups(sys.argv[3:]))
    elif cmd == "summary":
        summary(data)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
