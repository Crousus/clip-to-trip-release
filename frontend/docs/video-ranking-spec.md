# Video ranking spec (per-dataset "good before trash" ordering)

**Status:** implemented 2026-06-14 — scores computed and frozen for Seoul +
Rome, and the app feed serves them (`lib/server-database.ts` →
`findRelevantPlaces().sort({ rank_score: -1 })`). Goal is a coarse ordering:
surface the better videos ahead of weak ones within a single city dataset. Not
an exact ranking; no weight tuning or sensitivity analysis required.

## Scope and constraints

- Ordering is **per dataset (per city)** only. Never compare scores across
  cities: Seoul's median view count (~59k) is ~20x Rome's (~2.9k), so any
  cross-city raw/log comparison is meaningless. The study runs one city per
  session anyway.
- Computed **once and frozen** into MongoDB, so the feed and the study's
  baseline YouTube playlist read a stable order. Re-runnable / idempotent.
- Prerequisite (done): popularity stats backfilled for both study cities.
  Rome `view/like/comment` 100% present; Seoul backfilled via the YouTube
  Data API to 505/509 (99.2%) of places-bearing videos.

## The score

For each video in a city, two components, each a **within-city percentile
rank** in [0,1]. Percentile rank is invariant to monotonic transforms, so it
absorbs the heavy tails with no log step and needs no tuning.

- **Appeal** = mean of available {views percentile, like-rate percentile},
  where like-rate = `like_count / view_count`. The rate term stops a single
  viral clip from dominating and keeps the order from simply reproducing a
  popularity chart. If likes are hidden (null), Appeal = views percentile only.
- **Substance** = percentile of the video's **verified-place count** =
  number of its places with `location_enrichment.verified == true`. This is
  the "useful for planning" axis. Well-populated (Rome 1687, Seoul 1394
  verified places; up to 20 places/video, median 1).

`rank_score = 0.5 * Appeal + 0.5 * Substance`

Equal weights, trivially adjustable. No soft floor needed: zero verified
places => Substance 0 => sinks; missing stats => low Appeal => sinks. That is
the "trash last" behaviour, for free.

### Null / edge handling

- Missing `view_count` (dead/private video): views percentile = bottom.
- Missing `like_count` (hidden): drop like-rate, Appeal = views percentile.
- Video with no places: verified-place count = 0 => Substance bottom.
- Ties: average-rank percentile.

## Storage (frozen)

A one-off idempotent Python script (`compute_video_rank.py`, part of the
pipeline's admin tooling) computes per city and writes:

- onto each `video_analyses_<city>` doc: `rank_score`, `appeal_score`,
  `substance_score`, `verified_place_count`, `rank_version`, `rank_computed_at`.
- **denormalised** onto each `places_<city>` doc: `rank_score` (= its source
  video's score), so the read path can sort places without a join.

Cities for the study: `places_seoul` / `video_analyses_seoul`,
`places_rome` / `video_analyses_rome`.

## Consumption

- **App feed** (travel-recommendation-app): `/api/recommendations` and
  `/api/recommendations/minimal` sort returned places by `rank_score`
  descending. The `/inspire` feed groups places by `source_video_id` in
  first-seen order, so a rank-sorted payload yields videos in rank order with
  no UI change. Verify the selection store preserves array order.
- **Baseline YouTube playlist** (study): build the playlist by inserting
  videos in `rank_score` descending order. Identical order in both study
  conditions, so video order cannot become a confound. Freeze with the study
  materials.

## Out of scope

- Personalisation / per-user ranking.
- Live recompute on read.
- Cross-city or global ranking.
