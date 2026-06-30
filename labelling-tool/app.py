"""Geocoding-precision labelling server.

FastAPI app serving a single-page Alpine.js frontend that walks the labeller
through `planning/geocoding_precision_sample.json` one VIDEO at a time. Each
video screen shows all extracted places from that video; the sampled ones
(those in the manifest) are flagged. The labeller verdicts each place and
optionally records a `missing_count` per video.

Per-place verdicts → `planning/geocoding_precision_labels/<dataset>.jsonl`.
Per-video meta    → `planning/geocoding_precision_video_meta/<dataset>.jsonl`.

State is reconstructed from those JSONL files at startup; the files are the
source of truth, so manual edits work and the manifest can be extended without
breaking existing labels.

Run:  uvicorn app:app --port 8765
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from bson import ObjectId
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from pymongo import MongoClient

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

ROOT = Path(__file__).parent
# Path to the pipeline's config.env (for MONGODB_URI). Defaults to the sibling
# `pipeline/` module in this repository; override with PIPELINE_CONFIG_ENV.
ENV_PATH = Path(os.getenv("PIPELINE_CONFIG_ENV", str(ROOT.parent / "pipeline" / "config.env")))
MANIFEST_PATH = ROOT / "planning" / "geocoding_precision_sample.json"
LABELS_DIR = ROOT / "planning" / "geocoding_precision_labels"
VIDEO_META_DIR = ROOT / "planning" / "geocoding_precision_video_meta"
STATIC_DIR = ROOT / "static"
DIST_DIR = STATIC_DIR / "dist"  # Vite build output
LABELLER = "johannes"

# S3-compatible serving endpoint for locally-stored video copies. When a
# YouTube video has been deleted or is region-locked, the labeller can toggle to
# the locally-uploaded copy at this URL pattern. Set both via the environment.
S3_SERVING_ENDPOINT = os.getenv("S3_SERVING_ENDPOINT", "http://localhost:8333").rstrip("/")
S3_SERVING_BUCKET = os.getenv("S3_SERVING_BUCKET_NAME", "your-gcs-bucket-name")

DATASET_TO_COLLECTIONS = {
    "korea":       ("places_korea_v2",    "video_analyses_korea_v2"),
    "italy":       ("places_italy",       "video_analyses_italy"),
    "switzerland": ("places_switzerland", "video_analyses_switzerland"),
    "seoul":       ("places_seoul",       "video_analyses_seoul"),
    "rome":        ("places_rome",        "video_analyses_rome"),
    "zurich":      ("places_zurich",      "video_analyses_zurich"),
}

# ---------------------------------------------------------------------------
# Mongo
# ---------------------------------------------------------------------------

load_dotenv(ENV_PATH)
MONGO_URI = os.getenv("MONGODB_URI")
MONGO_DB = os.getenv("MONGO_DATABASE", "travel_buddy")
if not MONGO_URI:
    raise RuntimeError(f"MONGODB_URI not set in {ENV_PATH}")
client = MongoClient(MONGO_URI)
db = client[MONGO_DB]

# ---------------------------------------------------------------------------
# Manifest + per-video index
# ---------------------------------------------------------------------------

if not MANIFEST_PATH.exists():
    raise RuntimeError(
        f"Manifest not found at {MANIFEST_PATH}. Run `python sample_manifest.py` first."
    )
MANIFEST: list[dict] = json.loads(MANIFEST_PATH.read_text())
LABELS_DIR.mkdir(parents=True, exist_ok=True)
VIDEO_META_DIR.mkdir(parents=True, exist_ok=True)

# Set of sampled (dataset, place_id) for fast `sampled` flagging.
SAMPLED_IDS: set[tuple[str, str]] = {
    (row["dataset"], row["_id"]) for row in MANIFEST
}


def _video_id_for_place(dataset: str, place_id: str) -> str | None:
    """Look up source_video_id for a sampled place — needed once at startup
    to build VIDEO_LIST. Cached results live in VIDEO_LIST."""
    places_coll = DATASET_TO_COLLECTIONS[dataset][0]
    p = db[places_coll].find_one(
        {"_id": ObjectId(place_id)}, {"source_video_id": 1}
    )
    return (p or {}).get("source_video_id")


def _build_video_list() -> tuple[list[dict], dict[tuple[str, str], list[str]]]:
    """Build VIDEO_LIST and SAMPLED_BY_VIDEO from MANIFEST.

    Returns:
      videos: ordered list of {dataset, video_id, sampled_count} (one per
              video that has at least one sampled place, in first-appearance
              order in the manifest).
      sampled_by_video: {(dataset, video_id): [place_id, ...]} — the sampled
              place ids that belong to each video. Used by _video_done.
    """
    seen: dict[tuple[str, str], int] = {}
    videos: list[dict] = []
    sampled_by_video: dict[tuple[str, str], list[str]] = {}
    for row in MANIFEST:
        vid = _video_id_for_place(row["dataset"], row["_id"])
        if vid is None:
            continue
        key = (row["dataset"], vid)
        if key in seen:
            videos[seen[key]]["sampled_count"] += 1
        else:
            seen[key] = len(videos)
            videos.append({"dataset": row["dataset"], "video_id": vid, "sampled_count": 1})
        sampled_by_video.setdefault(key, []).append(row["_id"])
    return videos, sampled_by_video


print("[startup] building video list…")
VIDEO_LIST, SAMPLED_BY_VIDEO = _build_video_list()
print(f"[startup] {len(VIDEO_LIST)} videos across {len(MANIFEST)} sampled places")

# Per-dataset write locks (one per dataset key) for both labels and video_meta
# files. Separate locks per file would be finer-grained but the contention here
# is zero (single labeller).
_write_locks: dict[str, threading.Lock] = {
    key: threading.Lock() for key in DATASET_TO_COLLECTIONS
}

# ---------------------------------------------------------------------------
# Labels + video-meta file I/O
# ---------------------------------------------------------------------------

def _labels_path(dataset: str) -> Path:
    return LABELS_DIR / f"{dataset}.jsonl"


def _video_meta_path(dataset: str) -> Path:
    return VIDEO_META_DIR / f"{dataset}.jsonl"


def load_labelled() -> dict[tuple[str, str], dict]:
    """{(dataset, place_id): row} from all label JSONLs."""
    out: dict[tuple[str, str], dict] = {}
    for dataset in DATASET_TO_COLLECTIONS:
        path = _labels_path(dataset)
        if not path.exists():
            continue
        with path.open() as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                out[(row["dataset"], row["_id"])] = row
    return out


def load_video_meta() -> dict[tuple[str, str], dict]:
    """{(dataset, video_id): row} from all video-meta JSONLs."""
    out: dict[tuple[str, str], dict] = {}
    for dataset in DATASET_TO_COLLECTIONS:
        path = _video_meta_path(dataset)
        if not path.exists():
            continue
        with path.open() as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                out[(row["dataset"], row["video_id"])] = row
    return out


def _atomic_rewrite_jsonl(
    path: Path,
    dataset: str,
    new_row: dict,
    key_fields: tuple[str, ...],
) -> None:
    """Append `new_row` to `path`, replacing any prior row that matches on
    `key_fields` (e.g. ("dataset", "_id")). Atomic via tmp+rename, fsync'd.

    Uses the per-dataset write lock so concurrent posts can't interleave.
    """
    with _write_locks[dataset]:
        kept: list[str] = []
        if path.exists():
            with path.open() as f:
                for line in f:
                    s = line.strip()
                    if not s:
                        continue
                    try:
                        existing = json.loads(s)
                    except json.JSONDecodeError:
                        kept.append(s)
                        continue
                    if all(existing.get(k) == new_row.get(k) for k in key_fields):
                        continue  # drop prior row, will append new one
                    kept.append(s)
        kept.append(json.dumps(new_row, ensure_ascii=False))
        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w") as f:
            f.write("\n".join(kept) + "\n")
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(path)

# ---------------------------------------------------------------------------
# Mongo hydration
# ---------------------------------------------------------------------------

def fetch_place(dataset: str, place_doc: dict) -> dict:
    """Project a Mongo place doc into the labeller's flat shape."""
    enrich = place_doc.get("location_enrichment") or {}
    geom = enrich.get("geometry") or {}
    return {
        "dataset": dataset,
        "_id": str(place_doc["_id"]),
        "main_subject": place_doc.get("main_subject"),
        "category": place_doc.get("category"),
        "detailed_description": place_doc.get("detailed_description"),
        "location_text": place_doc.get("location"),
        "ocr_text": place_doc.get("ocr_text"),
        "mood": place_doc.get("mood"),
        "geocoded_address": enrich.get("original"),
        "lat": geom.get("lat"),
        "lng": geom.get("lng"),
        "place_id": enrich.get("google_place_id") or enrich.get("place_id"),
        "source": enrich.get("source"),
        "confidence": enrich.get("confidence"),
        "sampled": (dataset, str(place_doc["_id"])) in SAMPLED_IDS,
        "has_geometry": geom.get("lat") is not None and geom.get("lng") is not None,
    }


def fetch_video(dataset: str, video_id: str) -> dict:
    """All extracted places for the video, plus video metadata."""
    places_coll, videos_coll = DATASET_TO_COLLECTIONS[dataset]
    places = list(db[places_coll].find({"source_video_id": video_id}))
    video_doc = db[videos_coll].find_one({"video_id": video_id}) or {}
    url = video_doc.get("url") or f"https://www.youtube.com/watch?v={video_id}"
    # Path pattern matches the Stage 1 uploader's layout:
    # `video_original/<country>/<video_id>.mp4`. The HEAD won't be probed
    # here — the frontend tries to load it on demand; if it 404s the <video>
    # element shows an error and the labeller can mark the record unsure.
    local_url = (
        f"{S3_SERVING_ENDPOINT}/{S3_SERVING_BUCKET}"
        f"/video_original/{dataset}/{video_id}.mp4"
    )
    return {
        "dataset": dataset,
        "video_id": video_id,
        "video_url": url,
        "local_video_url": local_url,
        "video_title": video_doc.get("video_title"),
        "duration": video_doc.get("duration"),
        "places": [fetch_place(dataset, p) for p in places],
    }

# ---------------------------------------------------------------------------
# Aggregate state
# ---------------------------------------------------------------------------

def _video_done(
    entry: dict, labelled: dict[tuple[str, str], dict],
) -> bool:
    """A video is 'done' when all of its SAMPLED places have a verdict.
    Missing-count is optional and does not gate done-ness."""
    place_ids = SAMPLED_BY_VIDEO.get((entry["dataset"], entry["video_id"]), [])
    return all((entry["dataset"], pid) in labelled for pid in place_ids)


def _aggregate_state() -> dict:
    labelled = load_labelled()
    video_meta = load_video_meta()

    # Per-dataset counters: place-level + video-level.
    ds: dict[str, dict] = {
        k: {
            "total": 0,           # sampled places
            "correct": 0, "wrong": 0, "unsure": 0, "partial": 0, "labelled": 0,
            "videos_total": 0,
            "videos_done": 0,
            "video_indices": [],  # global VIDEO_LIST indices for this dataset
            "next_video_index": None,
        }
        for k in DATASET_TO_COLLECTIONS
    }
    for row in MANIFEST:
        ds[row["dataset"]]["total"] += 1
    for (dataset, _id), row in labelled.items():
        bucket = ds.get(dataset)
        if bucket is None:
            continue
        v = row.get("verdict")
        if v in ("correct", "wrong", "unsure", "partial"):
            bucket[v] += 1
        bucket["labelled"] += 1
    for i, entry in enumerate(VIDEO_LIST):
        bucket = ds[entry["dataset"]]
        bucket["videos_total"] += 1
        bucket["video_indices"].append(i)
        if _video_done(entry, labelled):
            bucket["videos_done"] += 1
        elif bucket["next_video_index"] is None:
            bucket["next_video_index"] = i

    global_next = None
    for i, entry in enumerate(VIDEO_LIST):
        if not _video_done(entry, labelled):
            global_next = i
            break

    return {
        "videos_total": len(VIDEO_LIST),
        "videos_done": sum(1 for e in VIDEO_LIST if _video_done(e, labelled)),
        "places_total_sampled": len(MANIFEST),
        "places_labelled": len(labelled),
        "next_video_index": global_next,
        "datasets": ds,
        "labeller": LABELLER,
    }

# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

app = FastAPI()


class Verdict(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    dataset: str
    place_id: str = Field(alias="_id")
    verdict: str  # "correct" | "wrong" | "unsure"
    note: str = ""


class VideoMeta(BaseModel):
    dataset: str
    video_id: str
    missing_count: int | None = None
    note: str = ""


@app.get("/api/state")
def api_state() -> dict:
    return _aggregate_state()


@app.get("/api/video/{idx}")
def api_video(idx: int) -> dict:
    if idx < 0 or idx >= len(VIDEO_LIST):
        raise HTTPException(404, f"index {idx} out of range (0..{len(VIDEO_LIST) - 1})")
    entry = VIDEO_LIST[idx]
    video = fetch_video(entry["dataset"], entry["video_id"])
    labelled = load_labelled()
    video_meta = load_video_meta()
    # Annotate each place with its existing verdict + note.
    for p in video["places"]:
        existing = labelled.get((entry["dataset"], p["_id"]))
        p["existing_verdict"] = existing.get("verdict") if existing else None
        p["existing_note"] = existing.get("note", "") if existing else ""
    meta_row = video_meta.get((entry["dataset"], entry["video_id"])) or {}
    video["missing_count"] = meta_row.get("missing_count")
    video["video_note"] = meta_row.get("note", "")
    video["index"] = idx
    video["total"] = len(VIDEO_LIST)
    video["sampled_count"] = entry["sampled_count"]
    video["done"] = _video_done(entry, labelled)
    return video


@app.post("/api/verdict")
def api_verdict(v: Verdict) -> dict:
    if v.verdict not in ("correct", "wrong", "unsure", "partial"):
        raise HTTPException(
            400,
            f"verdict must be correct|wrong|unsure|partial, got {v.verdict!r}",
        )
    if v.dataset not in DATASET_TO_COLLECTIONS:
        raise HTTPException(400, f"unknown dataset {v.dataset!r}")

    # Re-hydrate from Mongo so the stored row carries lat/lng + main_subject
    # at label time (immutable snapshot — survives any later re-enrichment).
    places_coll = DATASET_TO_COLLECTIONS[v.dataset][0]
    place_doc = db[places_coll].find_one({"_id": ObjectId(v.place_id)})
    if place_doc is None:
        raise HTTPException(404, f"place {v.place_id} not found in {places_coll}")
    enrich = place_doc.get("location_enrichment") or {}
    geom = enrich.get("geometry") or {}
    row = {
        "dataset": v.dataset,
        "_id": v.place_id,
        "video_id": place_doc.get("source_video_id"),
        "main_subject": place_doc.get("main_subject"),
        "lat": geom.get("lat"),
        "lng": geom.get("lng"),
        "verdict": v.verdict,
        "note": v.note,
        "sampled": (v.dataset, v.place_id) in SAMPLED_IDS,
        "labelled_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "labeller": LABELLER,
    }
    _atomic_rewrite_jsonl(
        _labels_path(v.dataset), v.dataset, row, key_fields=("dataset", "_id"),
    )
    return {"ok": True, "state": _aggregate_state()}


@app.post("/api/video-meta")
def api_video_meta(m: VideoMeta) -> dict:
    if m.dataset not in DATASET_TO_COLLECTIONS:
        raise HTTPException(400, f"unknown dataset {m.dataset!r}")
    if m.missing_count is not None and m.missing_count < 0:
        raise HTTPException(400, "missing_count must be >= 0")
    row = {
        "dataset": m.dataset,
        "video_id": m.video_id,
        "missing_count": m.missing_count,
        "note": m.note,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "labeller": LABELLER,
    }
    _atomic_rewrite_jsonl(
        _video_meta_path(m.dataset), m.dataset, row,
        key_fields=("dataset", "video_id"),
    )
    return {"ok": True, "state": _aggregate_state()}


# ---------------------------------------------------------------------------
# Static
# ---------------------------------------------------------------------------

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index() -> FileResponse:
    html = DIST_DIR / "index.html"
    if not html.exists():
        raise HTTPException(
            503,
            "Frontend not built. Run `npm install && npm run build` (or `npm run dev` "
            "and open http://localhost:5173/ for HMR).",
        )
    return FileResponse(html)
