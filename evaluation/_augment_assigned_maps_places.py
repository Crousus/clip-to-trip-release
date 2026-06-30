#!/usr/bin/env python3
"""Add assigned Maps place fields to the human TA-match validation subset."""

from __future__ import annotations

import json
import os
from pathlib import Path

from bson import ObjectId
from pymongo import MongoClient


ROOT = Path(__file__).parent
PROJECT = Path("/home/johannes/projects/thesis/travel-buddy-clean")
ENV = PROJECT / "gemini_analyzer" / ".env"
GMAPS_DATA = PROJECT / "tripadvisor_comparison" / "data"
SAMPLE = ROOT / "ta_match_validation.json"
SUBSET = ROOT / "ta_match_human_validation_subset.json"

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


def main() -> None:
    subset = json.load(SUBSET.open())
    sample = json.load(SAMPLE.open())
    sample_by_index = {row["index"]: row for row in sample["sample"]}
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

    ids_by_dataset: dict[str, list[ObjectId]] = {}
    for row in subset["sample"]:
        source = sample_by_index[row["index"]]
        row["ctt_id"] = source.get("ctt_id")
        if row.get("ctt_id"):
            ids_by_dataset.setdefault(row["dataset"], []).append(ObjectId(row["ctt_id"]))

    docs = {}
    for dataset, ids in ids_by_dataset.items():
        collection = DATASET_TO_COLLECTION[dataset]
        for doc in db[collection].find({"_id": {"$in": ids}}):
            docs[str(doc["_id"])] = doc

    missing = []
    for row in subset["sample"]:
        doc = docs.get(row.get("ctt_id"))
        if not doc:
            missing.append(row.get("ctt_id"))
            continue
        enrichment = doc.get("location_enrichment") or {}
        pid = enrichment.get("google_place_id") or enrichment.get("place_id")
        ref = gmaps.get(pid, {}) if pid else {}
        geometry = enrichment.get("geometry") or {}
        row["raw_ctt_subject"] = doc.get("main_subject") or row.get("ctt_name")
        row["assigned_maps_place"] = ref.get("name") or doc.get("location") or enrichment.get("original")
        row["assigned_maps_address"] = ref.get("address") or doc.get("location") or enrichment.get("original")
        row["assigned_maps_place_id"] = pid
        row["assigned_maps_source"] = enrichment.get("source")
        row["assigned_maps_lat"] = geometry.get("lat")
        row["assigned_maps_lng"] = geometry.get("lng")

    subset["meta"]["assigned_maps_fields"] = {
        "source": "Mongo location_enrichment joined by ctt_id; name resolved from local Google Maps reference by place id",
        "missing_count": len(missing),
    }
    with SUBSET.open("w") as fh:
        json.dump(subset, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(f"updated {SUBSET}")
    print(f"rows with missing Mongo docs: {len(missing)}")


if __name__ == "__main__":
    main()
