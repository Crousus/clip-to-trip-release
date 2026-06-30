#!/usr/bin/env python3
"""Full-population review helper for TA-CTT accepted matches.

Verdicts: correct | partial | wrong | unsure

Usage:
  python _full_match_review.py init
  python _full_match_review.py show 1
  python _full_match_review.py mark 1 wrong=3,4 partial=20
  python _full_match_review.py summary
  python _full_match_review.py export-slices
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
import json
import math
from pathlib import Path
import sys


SOURCE = Path("ta_ctt_sanitized_matches_rescued.json")
SAMPLE = Path("ta_match_validation.json")
FULL = Path("ta_match_validation_full.json")
SLICE_DIR = Path("full_match_review_slices")
BATCH = 25
LABELS = {"correct", "partial", "wrong", "unsure"}
DATASET_ORDER = ("seoul", "rome", "zurich", "korea", "italy", "switzerland")


def match_key(row: dict) -> tuple[str, str, str]:
    return (row.get("dataset", ""), row.get("ctt_name", ""), row.get("ta_name", ""))


def load_json(path: Path) -> dict:
    with path.open() as fh:
        return json.load(fh)


def save_json(path: Path, data: dict) -> None:
    with path.open("w") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def init() -> None:
    source = load_json(SOURCE)
    sample_verdicts = {}
    if SAMPLE.exists():
        sample = load_json(SAMPLE)
        for row in sample.get("sample", []):
            if row.get("verdict") is not None:
                sample_verdicts[match_key(row)] = row["verdict"]

    grouped = {}
    source_rows_by_key = defaultdict(list)
    for dataset in DATASET_ORDER:
        for row in source.get(dataset, []):
            key = match_key(row)
            source_rows_by_key[key].append(row)
            if key not in grouped:
                keep = {
                    "dataset": row.get("dataset"),
                    "scope": row.get("scope"),
                    "ctt_name": row.get("ctt_name"),
                    "ctt_category": row.get("ctt_category"),
                    "ta_name": row.get("ta_name"),
                    "ta_category": row.get("ta_category"),
                    "ta_id": row.get("ta_id"),
                    "method": row.get("method"),
                    "distance_m": row.get("distance_m"),
                    "fuzzy": row.get("fuzzy"),
                    "ranking": row.get("ranking"),
                    "ta_rank": row.get("ta_rank"),
                    "ctt_mention_count": row.get("ctt_mention_count"),
                    "risk_score": row.get("risk_score"),
                    "risk_reasons": row.get("risk_reasons", []),
                    "sanitize_decision": row.get("sanitize_decision"),
                    "sanitize_reasons": row.get("sanitize_reasons", []),
                    "current_rank_tier": row.get("current_rank_tier"),
                    "listing_rank_tier": row.get("listing_rank_tier"),
                    "source_row_count": 0,
                    "source_ctt_ids": [],
                    "verdict": sample_verdicts.get(key),
                    "prescreen_verdict": None,
                    "prescreen_reason": None,
                    "reviewer_note": None,
                }
                grouped[key] = keep

    rows = list(grouped.values())
    rows.sort(
        key=lambda r: (
            DATASET_ORDER.index(r["dataset"]),
            str(r.get("ctt_name") or "").casefold(),
            str(r.get("ta_name") or "").casefold(),
        )
    )
    for i, row in enumerate(rows, 1):
        key = match_key(row)
        src = source_rows_by_key[key]
        row["index"] = i
        row["source_row_count"] = len(src)
        row["source_ctt_ids"] = sorted({r.get("ctt_id") for r in src if r.get("ctt_id")})

    out = {
        "meta": {
            "created": str(date.today()),
            "purpose": "Full human validation of LLM-judge TA-CTT accepted matches.",
            "source_file": str(SOURCE),
            "population": "unique (dataset, ctt_name, ta_name) accepted matches",
            "population_size": len(rows),
            "source_row_count": sum(len(v) for v in source.values()),
            "dedup_key": ["dataset", "ctt_name", "ta_name"],
            "batch_size": BATCH,
            "carried_over_sample_verdicts": sum(1 for r in rows if r["verdict"] is not None),
            "verdict_codes": {
                "correct": "same real-world place",
                "partial": "overlapping / feature-of, not identical",
                "wrong": "judge false positive (different place)",
                "unsure": "cannot tell",
                "null": "not yet human reviewed",
            },
            "rule": (
                "A specific feature OF a landmark counts as correct; a different "
                "business co-located in the same complex counts as wrong; ambiguous "
                "part-of overlaps are partial."
            ),
        },
        "matches": rows,
    }
    save_json(FULL, out)
    print(
        f"created {FULL}: {len(rows)} unique matches from "
        f"{out['meta']['source_row_count']} source rows; "
        f"carried over {out['meta']['carried_over_sample_verdicts']} sample verdicts"
    )


def load_full() -> dict:
    if not FULL.exists():
        raise SystemExit(f"{FULL} missing; run `python _full_match_review.py init` first")
    return load_json(FULL)


def fmt_signal(row: dict) -> str:
    parts = [row.get("method") or "?"]
    if row.get("distance_m") is not None:
        parts.append(f"{row['distance_m']:.0f}m")
    if row.get("fuzzy") is not None:
        parts.append(f"fuzz{row['fuzzy']:.0f}")
    if row.get("risk_score") is not None:
        parts.append(f"risk{row['risk_score']}")
    if row.get("source_row_count", 1) > 1:
        parts.append(f"rows{row['source_row_count']}")
    return " / ".join(parts)


def nbatches(rows: list[dict]) -> int:
    return math.ceil(len(rows) / BATCH)


def show(data: dict, batch: int) -> None:
    rows = data["matches"]
    if batch < 1 or batch > nbatches(rows):
        print(f"(no batch {batch}; valid 1-{nbatches(rows)})")
        return
    lo, hi = (batch - 1) * BATCH + 1, min(batch * BATCH, len(rows))
    sel = [r for r in rows if lo <= r["index"] <= hi]
    print(f"### Full batch {batch}/{nbatches(rows)}  (indices {lo}-{hi})\n")
    print("| # | Verdict | Dataset | CTT place | TA place | Signal |")
    print("|---|---------|---------|-----------|----------|--------|")
    for r in sel:
        verdict = r.get("verdict") or ""
        print(
            f"| {r['index']} | {verdict} | {r['dataset']} | {r['ctt_name']} | "
            f"{r['ta_name']} | {fmt_signal(r)} |"
        )
    done = sum(1 for r in rows if r.get("verdict") is not None)
    print(f"\n_reviewed so far: {done}/{len(rows)}_")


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
    rows = data["matches"]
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
            row["verdict"] = flagged.get(row["index"], "correct")
    save_json(FULL, data)
    c = Counter(r["verdict"] for r in rows if lo <= r["index"] <= hi)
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
    rows = data["matches"]
    reviewed = [r for r in rows if r.get("verdict") is not None]
    c = Counter(r["verdict"] for r in reviewed)
    print(
        f"reviewed {len(reviewed)}: correct={c['correct']} partial={c['partial']} "
        f"wrong={c['wrong']} unsure={c['unsure']}"
    )
    den = c["correct"] + c["partial"] + c["wrong"]
    if den:
        ps, lo_s, hi_s = wilson(c["correct"], den)
        pl, lo_l, hi_l = wilson(c["correct"] + c["partial"], den)
        print(
            f"  strict precision (correct only):      {c['correct']}/{den} = "
            f"{100 * ps:.1f}%  (95% CI {100 * lo_s:.1f}-{100 * hi_s:.1f}%)"
        )
        print(
            f"  lenient precision (correct+partial):  {c['correct'] + c['partial']}/{den} = "
            f"{100 * pl:.1f}%  (95% CI {100 * lo_l:.1f}-{100 * hi_l:.1f}%)"
        )
    print("by dataset:")
    for dataset in DATASET_ORDER:
        ds_rows = [r for r in reviewed if r["dataset"] == dataset]
        ds_c = Counter(r["verdict"] for r in ds_rows)
        total = sum(1 for r in rows if r["dataset"] == dataset)
        print(
            f"  {dataset}: {len(ds_rows)}/{total} reviewed, "
            f"correct={ds_c['correct']} partial={ds_c['partial']} "
            f"wrong={ds_c['wrong']} unsure={ds_c['unsure']}"
        )


def export_slices(data: dict) -> None:
    SLICE_DIR.mkdir(exist_ok=True)
    fields = [
        "index",
        "dataset",
        "ctt_name",
        "ctt_category",
        "ta_name",
        "ta_category",
        "method",
        "distance_m",
        "fuzzy",
        "risk_score",
        "risk_reasons",
        "sanitize_decision",
        "source_row_count",
    ]
    for dataset in DATASET_ORDER:
        rows = [{k: r.get(k) for k in fields} for r in data["matches"] if r["dataset"] == dataset]
        path = SLICE_DIR / f"{dataset}.json"
        save_json(path, {"dataset": dataset, "matches": rows})
        print(f"wrote {path} ({len(rows)} matches)")


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "summary"
    if cmd == "init":
        init()
        return
    data = load_full()
    if cmd == "show":
        show(data, int(sys.argv[2]))
    elif cmd == "mark":
        mark(data, int(sys.argv[2]), parse_groups(sys.argv[3:]))
    elif cmd == "summary":
        summary(data)
    elif cmd == "export-slices":
        export_slices(data)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
