"""Build the geocoding-precision sample manifest.

Picks 30 verified-place-containing videos per dataset from the
first-N-successful-videos universe, then emits one manifest row per
verified-strict place in those videos. Switching the unit of randomness
from places to videos lets the labeller see a full extraction at once
and keeps the per-precision-trial sample correlated only within (not
across) videos — cluster-correct the CI in the chapter.

Bias: any video whose places already appear in the labels/ JSONLs is
included first, so prior labelling work survives a manifest rebuild.

Re-running over an existing manifest is a no-op: datasets already
present are skipped, so the manifest can be grown dataset-by-dataset
without disturbing labels on disk.

Run:  python sample_manifest.py
Output: planning/geocoding_precision_sample.json
"""

from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

# Re-use the thesis loaders so sampling stays consistent with the chapter.
THESIS_PATH = Path(__file__).resolve().parents[1] / "pipeline" / "tripadvisor_comparison"
sys.path.insert(0, str(THESIS_PATH))

from corpus_stats import (  # type: ignore  # noqa: E402
    DATASET_KEYS,
    MAX_VIDEOS_PER_DATASET,
    cap_to_first_n_videos,
    connect,
    is_verified_strict,
    load_places,
    load_video_analyses,
)

ENV_PATH = Path(__file__).resolve().parents[1] / "pipeline" / "config.env"
PROJECT_DIR = Path(__file__).parent
MANIFEST_PATH = PROJECT_DIR / "planning" / "geocoding_precision_sample.json"
LABELS_DIR = PROJECT_DIR / "planning" / "geocoding_precision_labels"
VIDEOS_PER_DATASET = 30
SEED = 42


def _labelled_ids_for(dataset: str) -> set[str]:
    path = LABELS_DIR / f"{dataset}.jsonl"
    if not path.exists():
        return set()
    out: set[str] = set()
    for line in path.read_text().splitlines():
        s = line.strip()
        if not s:
            continue
        out.add(json.loads(s)["_id"])
    return out


def main() -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    existing: list[dict] = []
    if MANIFEST_PATH.exists():
        existing = json.loads(MANIFEST_PATH.read_text())
    have_datasets = {row["dataset"] for row in existing}

    client, db = connect(ENV_PATH)
    try:
        new_rows: list[dict] = []
        for key in DATASET_KEYS:
            if key in have_datasets:
                print(f"[skip]   {key}: already in manifest "
                      f"({sum(1 for r in existing if r['dataset'] == key)} rows)")
                continue
            analyses = load_video_analyses(db, key)
            places = load_places(db, key)
            _, capped_places, _ = cap_to_first_n_videos(
                analyses, places, MAX_VIDEOS_PER_DATASET,
            )
            verified = [p for p in capped_places if is_verified_strict(p)]
            by_video: dict[str, list[dict]] = defaultdict(list)
            for p in verified:
                vid = p.get("source_video_id")
                if vid:
                    by_video[vid].append(p)

            labelled = _labelled_ids_for(key)
            must_include = sorted({
                vid for vid, ps in by_video.items()
                if any(str(p["_id"]) in labelled for p in ps)
            })
            pool = sorted(set(by_video) - set(must_include))
            random.Random(SEED).shuffle(pool)
            need = max(0, VIDEOS_PER_DATASET - len(must_include))
            chosen = must_include + pool[:need]

            picked = 0
            for vid in chosen:
                for p in by_video[vid]:
                    new_rows.append({"dataset": key, "_id": str(p["_id"])})
                    picked += 1
            print(f"[sample] {key}: {len(chosen)} videos "
                  f"({len(must_include)} reused via labels, "
                  f"{len(chosen) - len(must_include)} fresh) "
                  f"-> {picked} verified places "
                  f"(pool: {len(by_video)} videos)")
    finally:
        client.close()

    if not new_rows:
        print(f"\nManifest already complete: {len(existing)} rows at {MANIFEST_PATH}")
        return

    combined = existing + new_rows
    MANIFEST_PATH.write_text(json.dumps(combined, indent=2) + "\n")
    print(f"\nWrote {len(combined)} rows ({len(new_rows)} new) to {MANIFEST_PATH}")


if __name__ == "__main__":
    main()
