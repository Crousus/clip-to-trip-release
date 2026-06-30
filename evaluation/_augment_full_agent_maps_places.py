#!/usr/bin/env python3
"""Add assigned Maps place fields to full TA-match agent verdicts."""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path

from bson import ObjectId
from pymongo import MongoClient


ROOT = Path(__file__).parent
PROJECT = Path("/home/johannes/projects/thesis/travel-buddy-clean")
ENV = PROJECT / "gemini_analyzer" / ".env"
GMAPS_DATA = PROJECT / "tripadvisor_comparison" / "data"
AGENT = ROOT / "ta_match_agent_verdicts_full.json"

DATASET_TO_COLLECTION = {
    "korea": "places_korea_v2",
    "italy": "places_italy",
    "switzerland": "places_switzerland",
    "seoul": "places_seoul",
    "rome": "places_rome",
    "zurich": "places_zurich",
}


def read_env(path: Path) -> dict[str, str]:
    env = {}
    for line in path.read_text().splitlines():
        line = line.strip().strip("\r")
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key] = value.strip().strip('"').strip("'")
    return env


def load_gmaps_index() -> dict[str, dict]:
    by_id = {}
    for path in GMAPS_DATA.glob("places_*.json"):
        try:
            rows = json.load(path.open())
        except Exception:
            continue
        if not isinstance(rows, list):
            continue
        for row in rows:
            pid = row.get("google_place_id") or row.get("place_id") or row.get("id")
            if pid and pid not in by_id:
                by_id[pid] = {
                    "name": row.get("name"),
                    "address": row.get("address") or row.get("formatted_address"),
                    "source_file": path.name,
                }
    return by_id


def assigned_from_doc(doc: dict, gmaps: dict[str, dict]) -> dict:
    enrichment = doc.get("location_enrichment") or {}
    pid = enrichment.get("google_place_id") or enrichment.get("place_id")
    ref = gmaps.get(pid, {}) if pid else {}
    geometry = enrichment.get("geometry") or {}
    return {
        "ctt_id": str(doc["_id"]),
        "raw_ctt_subject": doc.get("main_subject"),
        "assigned_maps_place": ref.get("name") or doc.get("location") or enrichment.get("original"),
        "assigned_maps_address": ref.get("address") or doc.get("location") or enrichment.get("original"),
        "assigned_maps_place_id": pid,
        "assigned_maps_source": enrichment.get("source"),
        "assigned_maps_lat": geometry.get("lat"),
        "assigned_maps_lng": geometry.get("lng"),
    }


def main() -> None:
    data = json.load(AGENT.open())
    gmaps = load_gmaps_index()
    env = read_env(ENV)
    client = MongoClient(
        host=env["MONGO_HOST"],
        port=int(env.get("MONGO_PORT", "27017")),
        username=env["MONGO_USERNAME"],
        password=env["MONGO_PASSWORD"],
        authSource="admin",
    )
    db = client[env["MONGO_DATABASE"]]

    ids_by_dataset: dict[str, set[ObjectId]] = defaultdict(set)
    for row in data["matches"]:
        for ctt_id in row.get("source_ctt_ids", []):
            ids_by_dataset[row["dataset"]].add(ObjectId(ctt_id))

    docs = {}
    for dataset, ids in ids_by_dataset.items():
        collection = DATASET_TO_COLLECTION[dataset]
        for doc in db[collection].find({"_id": {"$in": list(ids)}}):
            docs[str(doc["_id"])] = doc

    missing = []
    for row in data["matches"]:
        assigned = []
        for ctt_id in row.get("source_ctt_ids", []):
            doc = docs.get(ctt_id)
            if doc:
                assigned.append(assigned_from_doc(doc, gmaps))
            else:
                missing.append(ctt_id)
        row["assigned_maps_places"] = assigned
        names = sorted({a.get("assigned_maps_place") for a in assigned if a.get("assigned_maps_place")})
        addresses = sorted({a.get("assigned_maps_address") for a in assigned if a.get("assigned_maps_address")})
        ids = sorted({a.get("assigned_maps_place_id") for a in assigned if a.get("assigned_maps_place_id")})
        row["assigned_maps_place"] = "; ".join(names)
        row["assigned_maps_address"] = "; ".join(addresses)
        row["assigned_maps_place_ids"] = ids

    data["meta"]["assigned_maps_fields"] = {
        "source": "Mongo location_enrichment joined by source_ctt_ids; names resolved from local Google Maps reference by place id",
        "missing_count": len(missing),
    }
    with AGENT.open("w") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(f"updated {AGENT}")
    print(f"rows: {len(data['matches'])}; missing Mongo docs: {len(missing)}")


if __name__ == "__main__":
    main()
