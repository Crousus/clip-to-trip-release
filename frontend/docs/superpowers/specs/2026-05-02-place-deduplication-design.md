# Place Deduplication on the Explore Page

**Date:** 2026-05-02
**Status:** Approved (pending implementation plan)

## Problem

On the explore page (`/`), the same physical place appears multiple times — once per video that features it. Each MongoDB document in `places_*` represents one (place, video) pair, so a popular cafe extracted from 5 videos shows up as 5 pins on the map and 5 cards in the sidebar. The dedup at `app/page.tsx:205-212` keys on `_id`, which is unique per document, so it does nothing for this case.

The fix should collapse duplicates on Explore but preserve the per-video richness on Inspire, where the user expects to watch every video that features a selected place.

## Goals

- One pin and one card per unique place on Explore.
- A small "featured in N videos" affordance on cards where N > 1.
- Selecting a deduplicated place for the Inspire feed expands it back to all underlying video docs, so Inspire still renders one section per video.
- No change to the API surface or to the existing progressive-loading flow.

## Non-goals

- Server-side dedup or MongoDB aggregation pipeline changes.
- Coordinate- or name-based fallback dedup for documents that lack `place_id`.
- Fixing the upstream data pipeline (the proper long-term home for deduplication).
- Showing the "N videos" badge in the map pin or in search results.
- Smart canonical-doc selection (longest description, most recent, etc.). First doc wins.
- Applying dedup to `/api/recommendations/search` or `/api/rag-search` results — search is out of scope for this iteration.

## Design

### Dedup identity

The dedup key per record is the first non-empty value of `google_place_id`, then `kakao_place_id`. Empty strings are treated as missing (so `''  ||  ''  →  no key`, not `''`).

Korea places usually have both; other countries have only `google_place_id`. Records with **neither** ID pass through as a group of one (keyed by the doc's own `_id` to guarantee uniqueness) — treated identically to a single-video place. This is deliberate: surfacing data-quality gaps as separate cards is preferable to hiding them with coordinate heuristics.

### Data shape

Introduce a derived type in `lib/types.ts`:

```ts
export interface DedupedRecommendation extends MinimalRecommendation {
  videoCount: number     // how many video docs map to this place
  videoDocIds: string[]  // every underlying minimal doc _id (for Inspire expansion)
}
```

`MinimalRecommendation` itself does not change. The deduped type is only used inside `app/page.tsx` and on the props of `RecommendationCard`.

### Where dedup happens

Inside `app/page.tsx`, replace the no-op `_id` dedup at lines 205-212 with a real group-by-place_id step. The existing `mapMinimalRecommendations` `useMemo` (`app/page.tsx:183-215`) is the single home for both filtering and dedup. Order:

1. Apply viewport filter
2. Apply category filter
3. Apply saved-only filter
4. **Group by dedup key** → emit one `DedupedRecommendation` per group, picking the first doc as canonical, accumulating `videoCount` and `videoDocIds`
5. Return both the deduped list (for map pins and cards) and the original pre-dedup filtered list (for Inspire expansion)

Filter-then-dedup means a place's card appears as long as *any* of its underlying video docs match the filters — which keeps the saved-only toggle and category checkboxes intuitive.

The `useMemo` returns an object `{ deduped, expanded }`. Downstream:

- `memoizedMapRecommendations` (`app/page.tsx:218`) maps over `deduped` — one pin per place.
- `visibleMinimalRecommendations` (`app/page.tsx:250`) slices `deduped` — one card per place.
- The "Watch videos for selected places" handler (`app/page.tsx:502-563`) reads `expanded` so Inspire receives every video doc.

### Card UI

`RecommendationCard` gains an optional `videoCount?: number` prop. When `videoCount > 1`, render a small badge in the existing metadata row (e.g., "▶ 5 videos"). When `videoCount` is `undefined` or `1`, render nothing — single-video cards stay visually unchanged.

`PreviewModal` does not surface the badge in this iteration. Easy to add later if it ever feels missing.

### Map pins

No visual change to the canvas marker. The category color and selection state are unchanged. Adding a count to the pin would clutter the map; the "N videos" affordance only lives on the card.

### Inspire flow

Today the handler iterates `mapMinimalRecommendations` and calls `setInspireSelection({ recommendations: [...] })`. After dedup, that list is one-per-place. The handler will instead iterate `expanded` (the pre-dedup filtered list, returned alongside `deduped` from the `useMemo`). No new API call, no new state, no change to `/inspire`.

User effect: selecting 10 deduped places and clicking "Watch videos" can produce 30+ video sections in Inspire — every video that features any of the 10 places. This is the implicit promise of consolidating cards on Explore.

### Cost filter interaction

The cost filter (`app/page.tsx:292-296`) runs on the *full* recommendation, fetched lazily per card. It will continue to operate on the canonical doc's `estimated_cost`. Sibling docs may have differing cost annotations from Gemini-pass variance, but using the canonical doc is consistent with the "first doc wins" rule and avoids surprising filter behavior.

## Edge cases

| Case | Handling |
|---|---|
| Record with no `place_id` | Group of one. `videoCount: 1`, `videoDocIds: [self._id]`. |
| Single-video place | Group of one. Card renders no badge. |
| Saved-only toggle | Filter runs before dedup. A place stays visible if any of its docs is saved. |
| Cost filter | Runs on canonical doc's `estimated_cost` only. |
| Search results | Not deduped in this iteration. Documented as scope cut. |
| Sibling docs not yet full-loaded when entering Inspire | Fine — Inspire uses minimal records and lazy-loads full data per video group as today. |

## Files touched

- `app/page.tsx` — replace dedup logic in the `mapMinimalRecommendations` `useMemo`; update Inspire handler to use `expanded`.
- `lib/types.ts` — add `DedupedRecommendation` interface.
- `components/recommendation-card.tsx` — accept optional `videoCount` prop; render badge when > 1.

No API, MongoDB, or pipeline changes.

## Risks

- **Data-quality gap surfaces as separate cards.** Records lacking both `google_place_id` and `kakao_place_id` will not collapse and may appear duplicated. Acceptable as a visible data-quality signal; long-term fix belongs in the pipeline.
- **Sibling-doc category/cost divergence.** Different video docs for the same place may have different `category` or `estimated_cost` from Gemini pass-to-pass variance. The canonical-doc-wins rule may show a card under "Cafe" while a sibling doc says "Food." Acceptable; rare; first doc is deterministic.
- **Search remains un-deduped.** A user searching "best ramen" may still see the same shop 3 times in results. Documented; can be revisited if it bites.
