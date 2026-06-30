#!/usr/bin/env python3
"""Build review packets for wrong/partial CTT-to-TA matches.

The packet uses the enriched Maps assignment as the CTT-side place, then
suggests nearby and name-similar TA entries from the same reference list.
It does not change any verdict files.
"""

from __future__ import annotations

import json
import math
import re
from difflib import SequenceMatcher
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TA_DATA = ROOT.parent / "thesis" / "travel-buddy-clean" / "tripadvisor_comparison" / "data"
VERDICTS = ROOT / "planning" / "ta_match_agent_verdicts_full.json"
OUT_DIR = ROOT / "planning" / "better_ta_match_review"

TA_FILES = {
    "seoul": TA_DATA / "ta_places_seoul.json",
    "rome": TA_DATA / "ta_places_rome.json",
    "zurich": TA_DATA / "ta_places_zurich.json",
    "korea": TA_DATA / "ta_country_korea_direct.json",
    "italy": TA_DATA / "ta_country_italy_direct.json",
    "switzerland": TA_DATA / "ta_country_switzerland_direct.json",
}

GROUPS = {
    "italy": ["italy"],
    "seoul": ["seoul"],
    "zurich_switzerland": ["zurich", "switzerland"],
    "rome_korea": ["rome", "korea"],
}


def norm(s: str | None) -> str:
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9가-힣]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def name_score(a: str | None, b: str | None) -> float:
    aa, bb = norm(a), norm(b)
    if not aa or not bb:
        return 0.0
    seq = SequenceMatcher(None, aa, bb).ratio()
    at, bt = set(aa.split()), set(bb.split())
    jac = len(at & bt) / len(at | bt) if at and bt else 0.0
    containment = max(
        len(at & bt) / len(at) if at else 0.0,
        len(at & bt) / len(bt) if bt else 0.0,
    )
    return round(100 * max(seq, jac, containment), 1)


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def load_ta(dataset: str) -> list[dict]:
    doc = json.loads(TA_FILES[dataset].read_text())
    return doc["places"] if isinstance(doc, dict) else doc


def assigned_points(row: dict) -> list[dict]:
    points = []
    for place in row.get("assigned_maps_places") or []:
        lat = place.get("assigned_maps_lat")
        lng = place.get("assigned_maps_lng")
        if lat is not None and lng is not None:
            points.append(place)
    return points


def candidate_entries(row: dict, ta_rows: list[dict]) -> list[dict]:
    names = [row.get("ctt_name"), row.get("assigned_maps_place"), row.get("assigned_maps_address")]
    points = assigned_points(row)
    out = []
    for ta in ta_rows:
        distances = []
        for pt in points:
            distances.append(haversine(
                float(pt["assigned_maps_lat"]),
                float(pt["assigned_maps_lng"]),
                float(ta["latitude"]),
                float(ta["longitude"]),
            ))
        best_distance = min(distances) if distances else None
        best_name = max(name_score(n, ta.get("name")) for n in names)
        if (
            best_name >= 45
            or (best_distance is not None and best_distance <= 300)
            or ta.get("ta_location_id") == row.get("ta_id")
        ):
            out.append({
                "ta_id": ta.get("ta_location_id"),
                "name": ta.get("name"),
                "rank": ta.get("ta_rank"),
                "address": ta.get("address"),
                "category": ta.get("ctc_category"),
                "distance_m": round(best_distance, 1) if best_distance is not None else None,
                "name_score": best_name,
                "current_match": ta.get("ta_location_id") == row.get("ta_id"),
                "web_url": ta.get("web_url"),
            })
    out.sort(key=lambda c: (
        0 if c["current_match"] else 1,
        c["distance_m"] if c["distance_m"] is not None else 1e12,
        -c["name_score"],
        c["rank"] or 999999,
    ))
    current = [c for c in out if c["current_match"]]
    rest = [c for c in out if not c["current_match"]]
    # Keep the current match visible, plus a compact set of nearby/name-similar alternatives.
    return (current[:1] + rest[:12])[:13]


def compact_row(row: dict, ta_rows: list[dict]) -> dict:
    return {
        "index": row.get("index"),
        "dataset": row.get("dataset"),
        "scope": row.get("scope"),
        "agent_verdict": row.get("agent_verdict"),
        "agent_reason": row.get("agent_reason"),
        "ctt_name_raw": row.get("ctt_name"),
        "ctt_category": row.get("ctt_category"),
        "assigned_maps_place": row.get("assigned_maps_place"),
        "assigned_maps_address": row.get("assigned_maps_address"),
        "assigned_maps_place_ids": row.get("assigned_maps_place_ids"),
        "assigned_maps_places": row.get("assigned_maps_places"),
        "current_ta": {
            "ta_id": row.get("ta_id"),
            "name": row.get("ta_name"),
            "category": row.get("ta_category"),
            "method": row.get("method"),
            "distance_m": row.get("distance_m"),
            "fuzzy": row.get("fuzzy"),
            "rank_tier": row.get("current_rank_tier"),
        },
        "candidate_ta_entries": candidate_entries(row, ta_rows),
        "review_fields": {
            "better_match": None,
            "recommended_ta_id": None,
            "recommended_ta_name": None,
            "recommended_verdict": None,
            "reason": None,
        },
    }


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    rows = json.loads(VERDICTS.read_text())["matches"]
    targets = [r for r in rows if r.get("agent_verdict") in {"wrong", "partial"}]
    ta_cache = {dataset: load_ta(dataset) for dataset in TA_FILES}
    packets = [compact_row(row, ta_cache[row["dataset"]]) for row in targets]
    (OUT_DIR / "all_wrong_partial_candidates.json").write_text(
        json.dumps({"rows": packets}, ensure_ascii=False, indent=2) + "\n"
    )
    for group, datasets in GROUPS.items():
        selected = [p for p in packets if p["dataset"] in datasets]
        (OUT_DIR / f"{group}.json").write_text(
            json.dumps({"datasets": datasets, "rows": selected}, ensure_ascii=False, indent=2) + "\n"
        )
    summary = {
        "total": len(packets),
        "groups": {group: len([p for p in packets if p["dataset"] in datasets]) for group, datasets in GROUPS.items()},
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
